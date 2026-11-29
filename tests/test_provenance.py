import json
from unittest.mock import Mock

import pytest

from data_explorer.contracts import PlannerInfo
from data_explorer.errors import StorageError
from data_explorer.service import AnalysisService, prepare
from data_explorer.storage import FileRunStore


def saved_run(tmp_path, dataset, plan):
    store = FileRunStore(tmp_path)
    preview = prepare(dataset, plan, "request", PlannerInfo(provider="test", model="fixture"))
    return store, AnalysisService(store).confirm(dataset, preview)


def test_recipe_records_exact_filters_counts_policy_and_hashes(tmp_path, dataset, september_mean):
    store, run = saved_run(tmp_path, dataset, september_mean)
    recipe = store.recipe(run.run_id)
    assert '"Date" is at least / on or after "2026-09-01"' in recipe
    assert '"Date" is before / less than "2026-10-01"' in recipe
    assert 'arithmetic mean of "Measurement"' in recipe
    assert 'Group by "Site"' in recipe
    assert "Rows in input: 8" in recipe
    assert "Rows after filtering: 4" in recipe
    assert run.source_sha256 in recipe and run.result_sha256 in recipe
    assert "all-missing group has a blank value" in recipe


def test_recipe_uses_plan_even_if_display_summary_is_wrong(tmp_path, dataset, september_mean):
    store, run = saved_run(tmp_path, dataset, september_mean)
    path = tmp_path / run.run_id / "manifest.json"
    manifest = json.loads(path.read_text())
    manifest["summary"] = "Incorrect description of a total"
    path.write_text(json.dumps(manifest), encoding="utf-8")
    recipe = store.recipe(run.run_id)
    assert "arithmetic mean" in recipe
    assert "Incorrect description" not in recipe


def test_row_count_recipe_and_replay_make_no_planner_call(
    monkeypatch, tmp_path, dataset, september_mean
):
    count = september_mean.model_copy(update={"metric": "count_rows", "measure": None})
    store, run = saved_run(tmp_path, dataset, count)
    planner = Mock(side_effect=AssertionError("Planner must not be called"))
    monkeypatch.setattr("data_explorer.planners.demo.DemoPlanner.propose", planner)
    assert "including rows with missing measurements" in store.recipe(run.run_id)
    replay = AnalysisService(store).replay(run.run_id)
    assert f"Replay of run: {run.run_id}" in store.recipe(replay.run_id)
    planner.assert_not_called()


def test_recipe_rejects_changed_source(tmp_path, dataset, september_mean):
    store, run = saved_run(tmp_path, dataset, september_mean)
    (tmp_path / run.run_id / "source.csv").write_bytes(b"changed")
    with pytest.raises(StorageError, match="changed"):
        store.recipe(run.run_id)
