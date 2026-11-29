from pathlib import Path
from unittest.mock import Mock

import pytest
from streamlit.testing.v1 import AppTest

from data_explorer.storage import FileRunStore

APP = Path(__file__).resolve().parents[2] / "app.py"


def setup(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_EXPLORER_DATA_DIR", str(tmp_path / "runs"))
    app = AppTest.from_file(str(APP), default_timeout=20).run()
    return app, FileRunStore(tmp_path / "runs")


def has_confirm(app):
    return any(button.key == "confirm" for button in app.button)


@pytest.mark.parametrize(
    "kind,key,value",
    [
        ("selectbox", "metric", "sum"),
        ("selectbox", "grouping", None),
        ("selectbox", "chart", "table"),
        ("selectbox", "filter_column_0", "Site"),
        ("selectbox", "filter_op_0", "lt"),
        ("text_input", "filter_value_0", "2026-09-02"),
        ("number_input", "filter_count", 1),
        ("selectbox", "provider", "openai"),
    ],
)
def test_every_relevant_edit_clears_confirmation(monkeypatch, tmp_path, kind, key, value):
    app, store = setup(monkeypatch, tmp_path)
    app.button(key="preview").click().run()
    assert has_confirm(app)
    getattr(app, kind)(key=key).set_value(value).run()
    assert not app.exception
    assert not has_confirm(app)
    assert store.list_runs() == []


def test_measurement_edit_requires_new_preview(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "data_explorer.ui.sidebar.SAMPLE_CSV",
        b"Date,Site,Measurement,Other\n2026-09-01,A,10,100\n2026-09-02,B,20,200\n",
    )
    app, store = setup(monkeypatch, tmp_path)
    app.button(key="preview").click().run()
    app.selectbox(key="measure").set_value("Other").run()
    assert not has_confirm(app)
    app.button(key="refresh_preview").click().run()
    app.button(key="confirm").click().run()
    assert not app.exception
    assert store.result(store.list_runs()[0].run_id)["value"].tolist() == [100, 200]
    assert store.list_runs()[0].planner.provider == "user-edited:demo"


def test_three_filters_and_invalid_dates_are_gated(monkeypatch, tmp_path):
    app, store = setup(monkeypatch, tmp_path)
    app.button(key="preview").click().run()
    app.text_input(key="filter_value_0").set_value("2026-02-30").run()
    app.button(key="refresh_preview").click().run()
    assert not has_confirm(app)
    assert any("invalid date" in error.value for error in app.error)
    app.text_input(key="filter_value_0").set_value("2026-09-01").run()
    app.number_input(key="filter_count").set_value(3).run()
    app.selectbox(key="filter_column_2").set_value("Site").run()
    assert app.selectbox(key="filter_op_2").options == ["Equals"]
    app.text_input(key="filter_value_2").set_value("A").run()
    app.button(key="refresh_preview").click().run()
    assert store.list_runs() == []
    app.button(key="confirm").click().run()
    assert not app.exception
    result = store.result(store.list_runs()[0].run_id)
    assert result["value"].tolist() == [15]
    assert result["row_count"].tolist() == [2]


def test_duplicate_navigation_compare_and_replay_are_independent(monkeypatch, tmp_path):
    app, store = setup(monkeypatch, tmp_path)
    app.button(key="preview").click().run()
    app.button(key="confirm").click().run()
    first = store.list_runs()[0]
    original = store.load(first.run_id)[1]
    app.button(key="duplicate").click().run()
    assert not has_confirm(app)
    assert len(store.list_runs()) == 1
    app.text_area(key="question").set_value("October means").run()
    app.text_input(key="filter_value_0").set_value("2026-10-01").run()
    app.text_input(key="filter_value_1").set_value("2026-11-01").run()
    app.button(key="preview").click().run()
    app.radio(key="page").set_value("Compare analyses").run()
    app.radio(key="page").set_value("Workspace").run()
    assert not app.exception
    assert app.text_area(key="question").value == "October means"
    assert app.text_input(key="filter_value_0").value == "2026-10-01"
    assert app.text_input(key="filter_value_1").value == "2026-11-01"
    assert has_confirm(app)
    app.button(key="confirm").click().run()
    assert not app.exception
    assert len(store.list_runs()) == 2
    app.radio(key="page").set_value("Compare analyses").run()
    assert not app.exception
    assert any("Numeric difference" in item.value for item in app.markdown)
    assert store.load(first.run_id)[1] == original
    app.selectbox(key="history_selection").set_value(first.run_id).run()
    app.button(key="replay").click().run()
    assert not app.exception
    replay = store.list_runs()[0]
    assert replay.replay_of == first.run_id
    assert replay.result_sha256 == first.result_sha256


def test_unconfigured_provider_has_no_fallback_or_saved_output(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    app, store = setup(monkeypatch, tmp_path)
    app.selectbox(key="provider").set_value("openai").run()
    app.button(key="preview").click().run()
    assert not app.exception
    assert any("OPENAI_API_KEY" in error.value for error in app.error)
    assert not has_confirm(app)
    assert not store.list_runs()


def test_model_plan_is_editable_without_a_second_inference(monkeypatch, tmp_path):
    from data_explorer.contracts import PlannerInfo
    from data_explorer.planners.demo import DemoPlanner

    provider = Mock()
    provider.info = PlannerInfo(provider="test-model", model="mock-only")
    provider.propose.side_effect = DemoPlanner().propose
    monkeypatch.setattr("data_explorer.ui.app.create_planner", lambda key: provider)
    app, store = setup(monkeypatch, tmp_path)
    app.button(key="preview").click().run()
    app.selectbox(key="metric").set_value("sum").run()
    app.button(key="refresh_preview").click().run()
    app.button(key="confirm").click().run()
    assert not app.exception
    assert provider.propose.call_count == 1
    assert store.result(store.list_runs()[0].run_id)["value"].tolist() == [30, 60]


def test_starting_questions_use_real_columns_and_bounds(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "data_explorer.ui.sidebar.SAMPLE_CSV",
        b"When,Place,Reading\n2026-01-01,A,2\n2026-01-20,A,8\n",
    )
    app, store = setup(monkeypatch, tmp_path)
    app.button(key="starter_2").click().run()
    assert app.text_input(key="filter_value_0").value == "2026-01-14"
    assert app.text_input(key="filter_value_1").value == "2026-01-21"
    app.button(key="preview").click().run()
    app.button(key="confirm").click().run()
    assert not app.exception
    run = store.list_runs()[0]
    assert run.planner.provider == "template"
    assert store.result(run.run_id)["value"].tolist() == [8]


def test_code_reload_preserves_draft_but_requires_new_preview(monkeypatch, tmp_path):
    from pydantic import create_model

    app, store = setup(monkeypatch, tmp_path)
    app.button(key="preview").click().run()
    PreviousPlannerInfo = create_model("PlannerInfo", provider=(str, ...), model=(str, ...))
    app.session_state["draft_planner"] = PreviousPlannerInfo(provider="demo", model="fixed")
    app.run()
    assert not app.exception
    assert not has_confirm(app)
    assert app.text_input(key="filter_value_0").value == "2026-09-01"
    app.button(key="refresh_preview").click().run()
    app.button(key="confirm").click().run()
    assert not app.exception
    assert store.result(store.list_runs()[0].run_id)["value"].tolist() == [15, 30]
