from pathlib import Path

import pytest

from data_explorer.contracts import PlannerInfo
from data_explorer.errors import StorageError
from data_explorer.service import AnalysisService, prepare
from data_explorer.storage import FileRunStore
from data_explorer.workspace import storage_root


def test_local_mode_preserves_existing_workspace(tmp_path):
    assert storage_root(tmp_path, "local", "unused") == tmp_path.resolve()


@pytest.mark.parametrize("identifier", ["../other", "", "A" * 32, "a" * 31, "/tmp/other"])
def test_session_namespace_rejects_paths_and_invalid_ids(tmp_path, identifier):
    with pytest.raises(StorageError, match="identifier"):
        storage_root(tmp_path, "session", identifier)


def test_invalid_mode_fails_instead_of_using_shared_history(tmp_path):
    with pytest.raises(StorageError, match="local or session"):
        storage_root(tmp_path, "sesion", "a" * 32)


def test_sessions_cannot_list_load_or_replay_each_others_runs(
    tmp_path_factory, dataset, september_mean
):
    tmp_path = tmp_path_factory.mktemp("s")
    first = FileRunStore(storage_root(tmp_path, "session", "a" * 32))
    second = FileRunStore(storage_root(tmp_path, "session", "b" * 32))
    preview = prepare(
        dataset, september_mean, "request", PlannerInfo(provider="test", model="none")
    )
    run = AnalysisService(first).confirm(dataset, preview)
    assert len(first.list_runs()) == 1
    assert second.list_runs() == []
    with pytest.raises(StorageError):
        second.load(run.run_id)
    with pytest.raises(StorageError):
        AnalysisService(second).replay(run.run_id)


@pytest.mark.parametrize("mode", ["local", "session"])
def test_home_relative_storage_stays_under_user_home(tmp_path, monkeypatch, mode):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    expected = tmp_path / "private-runs"
    if mode == "session":
        expected = expected / "sessions" / ("a" * 32)
    assert storage_root(Path("~/private-runs"), mode, "a" * 32) == expected.resolve()
