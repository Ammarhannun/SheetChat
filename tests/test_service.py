import io
import zipfile

import pytest

from data_explorer.contracts import PlannerInfo
from data_explorer.data import load_csv
from data_explorer.errors import PlanError, StorageError
from data_explorer.service import AnalysisService, prepare
from data_explorer.storage import BUNDLE_FILES, FileRunStore


def test_preview_confirm_replay_and_portable_export(tmp_path, dataset, september_mean):
    store = FileRunStore(tmp_path / "runs")
    service = AnalysisService(store)
    preview = prepare(
        dataset, september_mean, "September averages", PlannerInfo(provider="test", model="none")
    )
    assert store.list_runs() == []
    run = service.confirm(dataset, preview)
    assert store.result(run.run_id)["value"].tolist() == [15, 30]
    replay = service.replay(run.run_id)
    assert replay.replay_of == run.run_id
    assert replay.result_sha256 == run.result_sha256
    assert replay.planner.provider == "replay"
    with zipfile.ZipFile(io.BytesIO(store.export(run.run_id))) as archive:
        assert set(archive.namelist()) == {*BUNDLE_FILES, "recipe.txt"}
        assert archive.read("source.csv") == dataset.raw


def test_reject_preview_for_replaced_dataset(tmp_path, dataset, september_mean):
    preview = prepare(
        dataset, september_mean, "request", PlannerInfo(provider="test", model="none")
    )
    changed = load_csv(dataset.raw.replace(b",10\n", b",11\n"))
    with pytest.raises(PlanError, match="another dataset"):
        AnalysisService(FileRunStore(tmp_path)).confirm(changed, preview)


def test_display_frame_mutation_cannot_change_recorded_calculation(
    tmp_path, dataset, september_mean
):
    preview = prepare(
        dataset, september_mean, "request", PlannerInfo(provider="test", model="none")
    )
    dataset.frame.loc[0, "Measurement"] = 999
    store = FileRunStore(tmp_path)
    run = AnalysisService(store).confirm(dataset, preview)
    assert store.result(run.run_id)["value"].tolist() == [15, 30]


@pytest.mark.parametrize("filename", ["source.csv", "plan.json", "profile.json", "result.csv"])
def test_tampered_run_is_rejected(tmp_path, dataset, september_mean, filename):
    store = FileRunStore(tmp_path)
    service = AnalysisService(store)
    run = service.confirm(
        dataset,
        prepare(
            dataset,
            september_mean,
            "request",
            PlannerInfo(provider="test", model="none"),
        ),
    )
    (tmp_path / run.run_id / filename).write_bytes(b"changed")
    with pytest.raises(StorageError, match="changed"):
        service.replay(run.run_id)


def test_run_ids_cannot_escape_storage(tmp_path):
    with pytest.raises(StorageError, match="identifier"):
        FileRunStore(tmp_path).load("../secret")


def test_transient_file_lock_does_not_lose_confirmed_run(
    monkeypatch, tmp_path, dataset, september_mean
):
    import os
    from unittest.mock import Mock

    real_replace = os.replace
    attempts = []

    def briefly_locked(source, destination):
        attempts.append(source)
        if len(attempts) == 1:
            raise PermissionError("Simulated temporary file lock")
        return real_replace(source, destination)

    monkeypatch.setattr("data_explorer.storage.os.replace", briefly_locked)
    monkeypatch.setattr("data_explorer.storage.time.sleep", Mock())
    store = FileRunStore(tmp_path)
    run = AnalysisService(store).confirm(
        dataset,
        prepare(
            dataset,
            september_mean,
            "request",
            PlannerInfo(provider="test", model="none"),
        ),
    )
    assert store.result(run.run_id)["value"].tolist() == [15, 30]
    assert len(store.list_runs()) == 1


def test_persistent_save_failure_never_appears_as_completed(
    monkeypatch, tmp_path, dataset, september_mean
):
    from unittest.mock import Mock

    monkeypatch.setattr(
        "data_explorer.storage.os.replace", Mock(side_effect=PermissionError("locked"))
    )
    monkeypatch.setattr("data_explorer.storage.time.sleep", Mock())
    store = FileRunStore(tmp_path)
    with pytest.raises(StorageError, match="could not be saved"):
        AnalysisService(store).confirm(
            dataset,
            prepare(
                dataset,
                september_mean,
                "request",
                PlannerInfo(provider="test", model="none"),
            ),
        )
    assert store.list_runs() == []


def test_long_windows_path_has_actionable_message(monkeypatch, tmp_path, dataset, september_mean):
    from unittest.mock import Mock

    error = OSError("The filename is too long")
    error.winerror = 206
    monkeypatch.setattr("data_explorer.storage.os.replace", Mock(side_effect=error))
    store = FileRunStore(tmp_path)
    with pytest.raises(StorageError, match="shorter folder"):
        AnalysisService(store).confirm(
            dataset,
            prepare(dataset, september_mean, "request", PlannerInfo(provider="test", model="none")),
        )
    assert store.list_runs() == []
