import pandas as pd
import pytest

from data_explorer.contracts import AnalysisPlan, Filter, PlannerInfo
from data_explorer.data import load_csv
from data_explorer.errors import PlanError, StorageError
from data_explorer.provenance import processing_steps
from data_explorer.service import AnalysisService, prepare
from data_explorer.storage import FileRunStore


def save(service, dataset, plan):
    return service.confirm(
        dataset,
        prepare(dataset, plan, "Comparison test", PlannerInfo(provider="test", model="none")),
    )


def test_duplicate_compare_and_replay_preserve_original(tmp_path, dataset, september_mean):
    service = AnalysisService(FileRunStore(tmp_path))
    first = save(service, dataset, september_mean)
    before = service.store.load(first.run_id)[1]
    source, draft = service.reopen(first.run_id)
    assert len(service.store.list_runs()) == 1
    draft.plan.filters = [
        Filter(column="Date", operator="gte", value="2026-10-01"),
        Filter(column="Date", operator="lt", value="2026-11-01"),
    ]
    second = service.confirm(source, draft)
    comparison = service.compare(first.run_id, second.run_id)
    assert comparison.differences["difference_B_minus_A"].tolist() == [20, 40]
    assert [change.setting for change in comparison.changes] == ["Filter 1", "Filter 2"]
    assert len(service.store.list_runs()) == 2  # comparison itself saves nothing
    replay = service.replay(first.run_id)
    assert replay.result_sha256 == first.result_sha256
    assert service.store.load(first.run_id)[1] == before
    assert draft.plan.filters[0].value == "2026-10-01"


@pytest.mark.parametrize(
    "change",
    [
        {"metric": "sum"},
        {"measure": None, "metric": "count_rows"},
        {"group_by": None},
    ],
)
def test_incompatible_settings_have_no_numeric_difference(
    tmp_path,
    dataset,
    september_mean,
    change,
):
    service = AnalysisService(FileRunStore(tmp_path))
    a = save(service, dataset, september_mean)
    b = save(service, dataset, september_mean.model_copy(update=change))
    comparison = service.compare(a.run_id, b.run_id)
    assert comparison.differences is None
    assert comparison.changes


def test_different_source_bytes_are_rejected(tmp_path, dataset, september_mean):
    service = AnalysisService(FileRunStore(tmp_path))
    a = save(service, dataset, september_mean)
    other = load_csv(dataset.raw + b"\n", "same-data-different-bytes.csv")
    plan = september_mean.model_copy(update={"dataset_id": other.profile.dataset_id})
    b = save(service, other, plan)
    with pytest.raises(PlanError, match="same source bytes"):
        service.compare(a.run_id, b.run_id)


def test_missing_groups_literals_and_absent_results_are_not_zero(tmp_path):
    dataset = load_csv(b"Group,Value\nNA,2\nNA,4\nnull,6\n,8\nempty,\n")
    plan = AnalysisPlan(
        schema_version="1",
        dataset_id=dataset.profile.dataset_id,
        filters=[],
        group_by="Group",
        metric="mean",
        measure="Value",
        chart="table",
    )
    service = AnalysisService(FileRunStore(tmp_path))
    a = save(service, dataset, plan)
    b = save(
        service,
        dataset,
        plan.model_copy(
            update={
                "filters": [Filter(column="Group", operator="eq", value="NA")],
            }
        ),
    )
    comparison = service.compare(a.run_id, b.run_id)
    rows = comparison.differences
    assert len(rows) == 4
    assert rows.loc[rows.group.eq("NA"), "difference_B_minus_A"].item() == 0
    assert rows.loc[rows.group.eq("null"), "difference_B_minus_A"].isna().all()
    assert rows.loc[rows.group.eq("empty"), "value_A"].isna().all()
    assert rows.group.isna().sum() == 1
    assert rows.loc[rows.group.isna(), "availability"].item() == "Only in A"


def test_ungrouped_empty_and_count_comparison(tmp_path, dataset, september_mean):
    service = AnalysisService(FileRunStore(tmp_path))
    plan = september_mean.model_copy(
        update={
            "metric": "count_rows",
            "measure": None,
            "group_by": None,
        }
    )
    a = save(service, dataset, plan)
    b = save(
        service,
        dataset,
        plan.model_copy(
            update={
                "filters": [Filter(column="Date", operator="gte", value="2030-01-01")],
            }
        ),
    )
    result = service.compare(a.run_id, b.run_id)
    assert "in rows" in result.explanation
    assert pd.isna(result.differences["difference_B_minus_A"].item())
    assert result.differences["availability"].item() == "Only in A"


def test_corrupted_artifacts_cannot_be_duplicated_or_compared(tmp_path, dataset, september_mean):
    service = AnalysisService(FileRunStore(tmp_path))
    a = save(service, dataset, september_mean)
    b = save(service, dataset, september_mean)
    (tmp_path / a.run_id / "plan.json").write_bytes(b"changed")
    with pytest.raises(StorageError):
        service.reopen(a.run_id)
    with pytest.raises(StorageError):
        service.compare(a.run_id, b.run_id)


def test_processing_history_has_only_recorded_overall_counts(tmp_path, dataset, september_mean):
    service = AnalysisService(FileRunStore(tmp_path))
    run = save(service, dataset, september_mean)
    steps = processing_steps(run, september_mean, 2)
    assert [step.value for step in steps] == ["8 rows", "4 rows kept", "Mean", "2 result groups"]
    assert "Per-filter counts were not recorded" in steps[1].detail


def test_measurement_mismatch_and_chart_only_changes(tmp_path):
    dataset = load_csv(b"Group,First,Second\nA,2,20\nB,4,40\n")
    plan = AnalysisPlan(
        schema_version="1",
        dataset_id=dataset.profile.dataset_id,
        filters=[],
        group_by="Group",
        metric="mean",
        measure="First",
        chart="bar",
    )
    service = AnalysisService(FileRunStore(tmp_path))
    a = save(service, dataset, plan)
    b = save(service, dataset, plan.model_copy(update={"measure": "Second"}))
    assert service.compare(a.run_id, b.run_id).differences is None
    c = save(service, dataset, plan.model_copy(update={"chart": "table"}))
    assert service.compare(a.run_id, c.run_id).differences["difference_B_minus_A"].tolist() == [
        0,
        0,
    ]


def test_difference_overflow_is_explicitly_unavailable(tmp_path):
    dataset = load_csv(b"Period,Value\nA,-1e308\nB,1e308\n")
    plan = AnalysisPlan(
        schema_version="1",
        dataset_id=dataset.profile.dataset_id,
        filters=[Filter(column="Period", operator="eq", value="A")],
        group_by=None,
        metric="mean",
        measure="Value",
        chart="table",
    )
    service = AnalysisService(FileRunStore(tmp_path))
    a = save(service, dataset, plan)
    b = save(
        service,
        dataset,
        plan.model_copy(
            update={
                "filters": [Filter(column="Period", operator="eq", value="B")],
            }
        ),
    )
    result = service.compare(a.run_id, b.run_id)
    assert result.differences is None
    assert "finite numeric range" in result.explanation
