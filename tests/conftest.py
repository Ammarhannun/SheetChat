import pytest

from data_explorer.contracts import AnalysisPlan, Filter
from data_explorer.data import load_csv
from data_explorer.samples import SAMPLE_CSV


@pytest.fixture
def dataset():
    return load_csv(SAMPLE_CSV, "measurements.csv")


@pytest.fixture
def september_mean(dataset):
    return AnalysisPlan(
        schema_version="1",
        dataset_id=dataset.profile.dataset_id,
        filters=[
            Filter(column="Date", operator="gte", value="2026-09-01"),
            Filter(column="Date", operator="lt", value="2026-10-01"),
        ],
        group_by="Site",
        metric="mean",
        measure="Measurement",
        chart="bar",
    )
