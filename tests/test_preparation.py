from datetime import date

import pytest

from data_explorer.contracts import AnalysisPlan
from data_explorer.data import digest, load_csv
from data_explorer.engine import execute
from data_explorer.errors import DataError
from data_explorer.preparation import prepare_air_quality

HEADER = "year,month,day,hour,station,PM2.5\n"


def source(tmp_path, rows, name="station.csv"):
    path = tmp_path / name
    path.write_text(HEADER + rows, encoding="utf-8")
    return path


def test_preparation_retains_hourly_values_and_explicit_missingness(tmp_path):
    path = source(tmp_path, "2016,9,1,1,A,NA\n2016,9,1,0,A,10\n2016,10,1,0,A,99\n")
    original = path.read_bytes()
    raw, manifest = prepare_air_quality([path], date(2016, 9, 1), date(2016, 10, 1))
    assert path.read_bytes() == original
    assert raw == b"Date,Station,Hour,PM25_ug_m3\n2016-09-01,A,0,10\n2016-09-01,A,1,\n"
    assert manifest["output"]["sha256"] == digest(raw)
    assert manifest["inputs"][0]["sha256"] == digest(original)
    assert manifest["output"]["missing_pm25"] == 1
    dataset = load_csv(raw)
    plan = AnalysisPlan(
        schema_version="1",
        dataset_id=dataset.profile.dataset_id,
        filters=[],
        group_by="Station",
        metric="mean",
        measure="PM25_ug_m3",
        chart="bar",
    )
    result = execute(dataset, plan).table.iloc[0]
    assert result["value"] == 10 and result["row_count"] == 2 and result["valid_count"] == 1


def test_source_order_does_not_change_prepared_output(tmp_path):
    a = source(tmp_path, "2016,9,1,0,A,10\n", "a.csv")
    b = source(tmp_path, "2016,9,1,0,B,20\n", "b.csv")
    first, _ = prepare_air_quality([a, b], date(2016, 9, 1), date(2016, 10, 1))
    second, _ = prepare_air_quality([b, a], date(2016, 9, 1), date(2016, 10, 1))
    assert first == second


@pytest.mark.parametrize(
    "row",
    [
        "2016,2,31,0,A,10\n",
        "2016,9,1,24,A,10\n",
        "2016,9,1,0,,10\n",
        "2016,9,1,0,A,nan\n",
        "2016,9,1,0,A,wrong\n",
        "2016,9,1,0,A\n",
    ],
)
def test_invalid_source_data_is_rejected(tmp_path, row):
    path = source(tmp_path, row)
    with pytest.raises(DataError):
        prepare_air_quality([path], date(2016, 1, 1), date(2017, 1, 1))


def test_duplicate_hourly_reading_is_not_silently_double_counted(tmp_path):
    path = source(tmp_path, "2016,9,1,0,A,10\n2016,9,1,0,A,10\n")
    with pytest.raises(DataError, match="Duplicate"):
        prepare_air_quality([path], date(2016, 9, 1), date(2016, 10, 1))


def test_empty_selection_and_all_missing_measurements_are_actionable(tmp_path):
    path = source(tmp_path, "2016,9,1,0,A,NA\n")
    with pytest.raises(DataError, match="No readings"):
        prepare_air_quality([path], date(2016, 10, 1), date(2016, 11, 1))
    with pytest.raises(DataError, match="at least one"):
        prepare_air_quality([path], date(2016, 9, 1), date(2016, 10, 1))


def test_station_selection_and_exclusive_date_boundary(tmp_path):
    path = source(tmp_path, "2016,9,1,0,A,10\n2016,9,1,0,B,20\n2016,9,2,0,A,30\n")
    raw, _ = prepare_air_quality([path], date(2016, 9, 1), date(2016, 9, 2), {"A"})
    assert raw.count(b"\n") == 2
    assert b",A,0,10" in raw and b",B," not in raw


def test_repeated_source_path_is_rejected(tmp_path):
    path = source(tmp_path, "2016,9,1,0,A,10\n")
    with pytest.raises(DataError, match="once"):
        prepare_air_quality([path, path], date(2016, 9, 1), date(2016, 10, 1))
