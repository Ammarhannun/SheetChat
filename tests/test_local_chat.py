"""Offline integration tests. No real models or network are used by these tests."""

import base64
import copy
import json
from urllib.error import URLError

import pytest

from data_explorer.contracts import AnalysisPlan, ConversationDecision, PlannerInfo
from data_explorer.errors import PlanError
from data_explorer.planners.local_chat import LocalChat
from desktop_server import DesktopApplication


class FakeModel:
    info = PlannerInfo(provider="ollama-local", model="test-local")

    def __init__(self):
        self.calls = []
        self.decision = ConversationDecision(kind="message", message="Hello!", plan=None)

    def reply(self, context, history, request):
        self.calls.append(copy.deepcopy((context, history, request)))
        return self.decision


@pytest.fixture
def chat(tmp_path):
    model = FakeModel()
    app = DesktopApplication(tmp_path, model=model)
    session = app.post("/api/session/create", {"title": "Maths"})
    return app, model, session


def upload(app, session, filename="exams.csv", raw=b"Section,Score\nBlue,60\nBlue,80\nRed,100\n"):
    return app.post(
        "/api/session/upload",
        {
            "session_id": session["id"],
            "filename": filename,
            "content": base64.b64encode(raw).decode(),
        },
    )


def ask(app, session, request="Hello", **settings):
    return app.post(
        "/api/session/question", {"session_id": session["id"], "request": request, **settings}
    )


def proposal(model, dataset):
    plan = dataset["suggestions"][0]["plan"]
    model.decision = ConversationDecision(
        kind="plan", message="Review the average score.", plan=plan
    )
    return plan


def test_chat_without_files_persists_and_followups_get_history(chat, tmp_path):
    app, model, session = chat
    first = ask(app, session)
    assert first["message"] == "Hello!" and first["plan"] is None
    ask(app, session, "What can I ask you?")
    context, history, request = model.calls[-1]
    assert context["files"] == [] and len(history) == 1
    assert history[0]["request"] == "Hello" and request == "What can I ask you?"
    reopened = DesktopApplication(tmp_path).sessions.load(session["id"])
    assert len(reopened["conversation"]) == 2 and app.history() == []


def test_context_has_verified_separate_file_statistics(chat):
    app, model, session = chat
    upload(app, session)
    upload(app, session, "other.csv", b"Section,Score\nBlue,90\nRed,100\n")
    ask(app, session, "Explain both files")
    files = model.calls[-1][0]["files"]
    assert len(files) == 2
    assert files[0]["verified_overview"]["columns"][1]["average"] == 80
    assert files[1]["verified_overview"]["columns"][1]["average"] == 95
    assert len(app.sessions.load(session["id"])["files"]) == 2  # No silent merge.
    assert app.history() == []


def test_overview_finding_handoff_and_explanation_use_server_evidence(chat):
    app, model, session = chat
    raw = b"Class,Score\nBlue,60\nBlue,65\nBlue,70\nRed,80\nRed,85\nRed,90\n"
    dataset = upload(app, session, raw=raw)["datasets"][0]
    destination = {"session_id": session["id"], "dataset_id": dataset["profile"]["dataset_id"]}
    model.explain_findings = lambda findings: {
        "group": {
            "reading": f"Compared {findings[0]['used_rows']} rows.",
            "question": "How were the groups compared?",
        }
    }
    explanation = app.post("/api/session/insight-explanations", destination)
    assert explanation["explanations"]["group"]["reading"] == "Compared 6 rows."
    assert app.history() == []
    assert app.sessions.load(session["id"])["conversation"] == []
    ask(
        app,
        session,
        "Explain the finding",
        dataset_id=destination["dataset_id"],
        finding_id="group",
        overview_finding={"used_rows": 6000},
    )
    assert model.calls[-1][0]["overview_finding"]["used_rows"] == 6
    assert model.calls[-1][0]["overview_finding"]["end"]["value"] == pytest.approx(85)
    other = app.post("/api/session/create", {})
    with pytest.raises(PlanError, match="belongs to this session"):
        app.post("/api/session/insight-explanations", {**destination, "session_id": other["id"]})


def test_proposal_requires_confirmation_and_records_real_planner(chat):
    app, model, session = chat
    data = upload(app, session)["datasets"][0]
    plan = proposal(model, data)
    answer = ask(app, session, "Average score")
    assert app.history() == []
    preview = app.post(
        "/api/prepare",
        {
            "session_id": session["id"],
            "dataset_id": data["profile"]["dataset_id"],
            "plan": plan,
            "request": "Average score",
            "conversation_id": answer["conversation_id"],
        },
    )
    assert app.history() == []
    result = app.post("/api/confirm", {"token": preview["token"]})
    assert result["record"]["planner"] == model.info.model_dump()
    assert result["conversation"][0]["run_id"] == result["record"]["run_id"]
    ask(app, session, "Explain that answer")
    assert model.calls[-1][0]["saved_calculations"][0]["rows"] == result["rows"]


def test_changed_plan_is_manual_not_falsely_model_authored(chat):
    app, model, session = chat
    data = upload(app, session)["datasets"][0]
    plan = proposal(model, data)
    answer = ask(app, session, "Average score")
    preview = app.post(
        "/api/prepare",
        {
            "session_id": session["id"],
            "dataset_id": data["profile"]["dataset_id"],
            "plan": {**plan, "metric": "sum"},
            "request": "Average score",
            "conversation_id": answer["conversation_id"],
            "planner": {"provider": "forged", "model": "forged"},
        },
    )
    result = app.post("/api/confirm", {"token": preview["token"]})
    assert result["record"]["planner"] == {"provider": "manual", "model": "none"}


def test_model_cannot_access_another_sessions_dataset(chat):
    app, model, session = chat
    other = app.post("/api/session/create", {})
    data = upload(app, other)["datasets"][0]
    proposal(model, data)
    with pytest.raises(PlanError, match="belongs to this session"):
        ask(app, session, "Average")
    assert app.history() == [] and app.sessions.load(session["id"])["conversation"] == []


def test_overview_filters_are_enforced_and_conflicts_rejected(chat):
    app, model, session = chat
    data = upload(app, session)["datasets"][0]
    plan = proposal(model, data)
    condition = {"column": "Section", "operator": "eq", "value": "Blue"}
    context = {**plan, "filters": [condition]}
    answer = ask(app, session, "Average score", context_plan=context)
    assert answer["plan"]["filters"] == [condition]
    model.decision = model.decision.model_copy(
        update={
            "plan": AnalysisPlan.model_validate(
                {**plan, "filters": [{**condition, "value": "Red"}]}
            )
        }
    )
    with pytest.raises(PlanError, match="changes the selected Section"):
        ask(app, session, "Use Red", context_plan=context)


def test_workspace_save_during_inference_is_preserved(chat):
    app, model, session = chat
    original = model.reply

    def reply(context, history, request):
        app.post(
            "/api/session/update", {"session_id": session["id"], "workspace": {"input": "draft"}}
        )
        return original(context, history, request)

    model.reply = reply
    ask(app, session)
    saved = app.sessions.load(session["id"])
    assert saved["workspace"]["input"] == "draft" and len(saved["conversation"]) == 1


def test_invalid_model_plan_is_repaired_once_without_execution(chat):
    app, model, session = chat
    data = upload(app, session)["datasets"][0]
    plan = proposal(model, data)
    valid = model.decision
    invalid = valid.model_copy(
        update={
            "plan": AnalysisPlan.model_validate(
                {**plan, "filters": [{"column": "Score", "operator": "eq", "value": "Score"}]}
            )
        }
    )
    original = model.reply

    def reply(context, history, request):
        original(context, history, request)
        return invalid if len(model.calls) == 1 else valid

    model.reply = reply
    answer = ask(app, session, "Average score by Section")
    assert answer["plan"] == plan and len(model.calls) == 2
    assert "numeric value" in model.calls[-1][0]["validation_feedback"]["error"]
    assert len(answer["conversation"]) == 1 and app.history() == []


def test_cloud_alias_rejected_and_no_chat_call(monkeypatch):
    model = LocalChat()
    paths = []

    def request(path, body=None, timeout=3):
        paths.append(path)
        if path == "/api/tags":
            return {"models": [{"name": model.info.model}]}
        return {"remote_host": "https://cloud.invalid", "details": {"format": "gguf"}}

    monkeypatch.setattr(model, "request", request)
    with pytest.raises(PlanError, match="cloud model"):
        model.reply({}, [], "Hello")
    assert "/api/chat" not in paths


def test_chat_transport_contains_schema_and_real_history(monkeypatch):
    model = LocalChat()
    calls = []
    monkeypatch.setattr(model, "status", lambda: {"connected": True})

    def request(path, body=None, timeout=3):
        calls.append((path, body))
        return {
            "message": {"content": json.dumps({"kind": "message", "message": "Hi!", "plan": None})}
        }

    monkeypatch.setattr(model, "request", request)
    result = model.reply(
        {"files": []}, [{"request": "My name is Sam", "reply": "Hi Sam"}], "My name?"
    )
    path, body = calls[0]
    assert result.message == "Hi!" and path == "/api/chat"
    assert body["model"] == "qwen2.5:3b" and body["stream"] is False
    assert body["messages"][1]["content"] == "My name is Sam"
    assert body["messages"][-1]["content"] == "My name?"
    assert body["format"]["additionalProperties"] is False


def test_disconnected_runtime_has_honest_error_and_no_fallback(monkeypatch):
    model = LocalChat()

    def offline(*args, **kwargs):
        raise URLError("offline")

    monkeypatch.setattr(model.http, "open", offline)
    assert model.status()["connected"] is False
    with pytest.raises(PlanError, match="local AI is not responding"):
        model.reply({}, [], "Hi")
