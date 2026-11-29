import pandas as pd
import pytest

from data_explorer.contracts import Filter
from data_explorer.data import load_csv
from data_explorer.engine import execute
from data_explorer.errors import PlanError


@pytest.mark.parametrize(
    ("metric", "expected"),
    [
        ("mean", [15, 30]),
        ("sum", [30, 60]),
        ("count_rows", [2, 2]),
    ],
)
def test_independent_september_reference_answers(dataset, september_mean, metric, expected):
    plan = september_mean.model_copy(
        update={
            "metric": metric,
            "measure": None if metric == "count_rows" else "Measurement",
        }
    )
    result = execute(dataset, plan)
    assert result.table["group"].tolist() == ["A", "B"]
    assert result.table["value"].tolist() == expected
    assert result.rows_after_filter == 4


def test_missing_values_and_missing_groups_are_explicit(september_mean):
    source = load_csv(b"Site,Measurement\nA,10\nA,\nB,\n,20\n")
    plan = september_mean.model_copy(
        update={"dataset_id": source.profile.dataset_id, "filters": []}
    )
    result = execute(source, plan)
    assert result.table.loc[0, "value"] == 10
    assert result.table.loc[0, "row_count"] == 2
    assert result.table.loc[0, "valid_count"] == 1
    assert pd.isna(result.table.loc[1, "value"])
    assert pd.isna(result.table.loc[2, "group"])
    assert result.table.loc[2, "value"] == 20
    summed = execute(source, plan.model_copy(update={"metric": "sum"}))
    assert pd.isna(summed.table.loc[1, "value"])
    assert result.warnings


def test_empty_filter_returns_no_fabricated_zero(dataset, september_mean):
    plan = september_mean.model_copy(
        update={
            "filters": [Filter(column="Site", operator="eq", value="missing")],
        }
    )
    result = execute(dataset, plan)
    assert result.table.empty
    assert result.rows_after_filter == 0
    assert result.warnings


@pytest.mark.parametrize(
    "update",
    [
        {"dataset_id": "0" * 64},
        {"measure": "Unknown"},
        {"measure": "Site"},
        {"group_by": "Unknown"},
        {"metric": "count_rows", "measure": "Measurement"},
        {"filters": [Filter(column="Date", operator="gte", value="2026-02-31")]},
        {"filters": [Filter(column="Measurement", operator="eq", value="nan")]},
        {"filters": [Filter(column="Site", operator="gte", value="A")]},
    ],
)
def test_invalid_semantic_plans_are_rejected(dataset, september_mean, update):
    with pytest.raises(PlanError):
        execute(dataset, september_mean.model_copy(update=update))


def test_aggregate_all_rows_and_preserve_source(dataset, september_mean):
    original = dataset.frame.copy(deep=True)
    result = execute(dataset, september_mean.model_copy(update={"group_by": None}))
    assert result.table["value"].tolist() == [22.5]
    pd.testing.assert_frame_equal(dataset.frame, original)
