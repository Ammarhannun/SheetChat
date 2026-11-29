from pathlib import Path

from streamlit.testing.v1 import AppTest

from data_explorer.storage import FileRunStore

APP = Path(__file__).resolve().parents[2] / "app.py"


def app_for(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_EXPLORER_DATA_DIR", str(tmp_path / "runs"))
    return AppTest.from_file(str(APP), default_timeout=20).run()


def test_ui_requires_confirmation_and_records_reference_result(monkeypatch, tmp_path):
    app = app_for(monkeypatch, tmp_path)
    store = FileRunStore(tmp_path / "runs")
    assert not app.exception
    assert store.list_runs() == []
    app.button(key="preview").click().run()
    assert not app.exception
    assert "September" in app.text_area(key="question").value
    assert store.list_runs() == []
    app.button(key="confirm").click().run()
    assert not app.exception
    runs = store.list_runs()
    assert len(runs) == 1
    assert store.result(runs[0].run_id)["value"].tolist() == [15, 30]
    app.button(key="replay").click().run()
    assert not app.exception
    assert len(store.list_runs()) == 2


def test_editing_question_invalidates_old_confirmation(monkeypatch, tmp_path):
    app = app_for(monkeypatch, tmp_path)
    app.button(key="preview").click().run()
    assert app.button(key="confirm")
    app.text_area(key="question").set_value("Something else").run()
    assert not app.exception
    assert not any(button.key == "confirm" for button in app.button)
    assert FileRunStore(tmp_path / "runs").list_runs() == []


def test_manual_builder_runs_without_model(monkeypatch, tmp_path):
    app = app_for(monkeypatch, tmp_path)
    app.radio(key="mode").set_value("Choose settings").run()
    app.selectbox(key="grouping").select("Site").run()
    app.button(key="preview").click().run()
    assert not app.exception
    app.button(key="confirm").click().run()
    assert not app.exception
    store = FileRunStore(tmp_path / "runs")
    run = store.list_runs()[0]
    assert run.planner.provider == "manual"
    assert store.result(run.run_id)["value"].tolist() == [25, 50]


def test_switching_source_invalidates_preview(monkeypatch, tmp_path):
    app = app_for(monkeypatch, tmp_path)
    app.button(key="preview").click().run()
    app.radio(key="source").set_value("Upload CSV").run()
    assert not app.exception
    assert not any(button.key == "confirm" for button in app.button)


def test_hosted_sessions_keep_separate_histories(monkeypatch, tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("ui")
    monkeypatch.setenv("DATA_EXPLORER_STORAGE_MODE", "session")
    first = app_for(monkeypatch, tmp_path)
    first_id = first.session_state["_storage_session_id"]
    first.button(key="preview").click().run()
    first.button(key="confirm").click().run()
    assert not first.exception
    first_store = FileRunStore(tmp_path / "runs" / "sessions" / first_id)
    assert len(first_store.list_runs()) == 1
    assert first.session_state["_storage_session_id"] == first_id
    second = app_for(monkeypatch, tmp_path)
    assert not second.exception
    assert second.session_state["_storage_session_id"] != first_id
    assert not any(item.key == "history_selection" for item in second.selectbox)
    assert any("How this result was produced" == item.label for item in first.expander)


def test_invalid_storage_mode_shows_configuration_error(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_EXPLORER_STORAGE_MODE", "unknown")
    app = app_for(monkeypatch, tmp_path)
    assert not app.exception
    assert any("STORAGE_MODE" in item.value for item in app.error)


def test_course_gateway_selector_shows_configuration_without_calling_model(monkeypatch, tmp_path):
    monkeypatch.delenv("COMP3110_API_KEY", raising=False)
    app = app_for(monkeypatch, tmp_path)
    app.selectbox(key="provider").select("course_gateway").run()
    assert not app.exception
    captions = " ".join(caption.value for caption in app.caption)
    assert "COMP3110_MODEL_BASE_URL" in captions
    assert "course credentials" in captions
    assert FileRunStore(tmp_path / "runs").list_runs() == []
