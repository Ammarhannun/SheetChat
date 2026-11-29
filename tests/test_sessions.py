"""Session isolation, provenance, calculations and restart persistence."""

import base64

import pytest

from data_explorer.data import load_csv
from data_explorer.engine import combine_sources
from data_explorer.errors import PlanError, StorageError
from desktop_server import DesktopApplication
from session_workspace import report_html


def create(app, title="My project"):
    return app.post("/api/session/create", {"title": title})


def upload(app, session, raw, filename="marks.csv"):
    return app.post(
        "/api/session/upload",
        {
            "session_id": session["id"],
            "filename": filename,
            "content": base64.b64encode(raw).decode(),
        },
    )


def calculate(app, session, plan):
    p = app.post(
        "/api/prepare",
        {
            "session_id": session["id"],
            "dataset_id": plan["dataset_id"],
            "plan": plan,
            "request": "Average score",
        },
    )
    return app.post("/api/confirm", {"token": p["token"]})


def test_empty_sessions_and_unanalysed_sources_survive_restart(tmp_path):
    app = DesktopApplication(tmp_path)
    empty = create(app, "Empty project")
    other = upload(app, create(app, "School"), b"Section,Score\r\nA,70\r\nB,90\r\n")
    app.post(
        "/api/session/update",
        {
            "session_id": other["id"],
            "goal": "Compare classes",
            "workspace": {"input": "average score", "mode": "advanced"},
        },
    )
    again = DesktopApplication(tmp_path)
    assert len(again.sessions.list()) == 2
    assert again.sessions.load(empty["id"])["files"] == []
    restored = again.session_payload(again.sessions.load(other["id"]))
    assert restored["goal"] == "Compare classes"
    assert restored["workspace"]["input"] == "average score"
    identifier = restored["datasets"][0]["profile"]["dataset_id"]
    assert again.sessions.source(restored, identifier).raw == b"Section,Score\r\nA,70\r\nB,90\r\n"
    assert restored["runs"] == []


def test_same_file_two_sessions_keeps_names_answers_and_reports_independent(tmp_path):
    app = DesktopApplication(tmp_path)
    a = upload(app, create(app, "A"), b"Section,Score\nA,20\nB,40\n", "first.csv")
    b = upload(app, create(app, "B"), b"Section,Score\nA,20\nB,40\n", "second.csv")
    plan = a["datasets"][0]["suggestions"][0]["plan"] | {"group_by": "Section"}
    result = calculate(app, a, plan)
    assert {r["value"] for r in result["rows"]} == {20, 40}
    assert app.sessions.load(b["id"])["run_ids"] == []
    restored = app.session_payload(app.sessions.load(b["id"]))
    assert restored["datasets"][0]["profile"]["filename"] == "second.csv"
    with pytest.raises(PlanError, match="another session"):
        app.run_payload(result["record"]["run_id"], b)
    with pytest.raises(PlanError, match="this session"):
        app.post(
            "/api/session/update",
            {
                "session_id": b["id"],
                "report": {
                    "items": [{"run_id": result["record"]["run_id"]}],
                    "intro": "",
                    "closing": "",
                },
            },
        )


def test_multi_file_question_asks_instead_of_guessing(tmp_path):
    app = DesktopApplication(tmp_path)
    s = upload(app, create(app), b"Section,Score\nA,10\n", "test-one.csv")
    s = upload(app, s, b"Section,Score\nA,20\n", "test-two.csv")
    reply = app.post("/api/session/question", {"session_id": s["id"], "request": "Average score"})
    assert len(reply["choices"]) == 2 and "clarification" in reply
    selected = app.post(
        "/api/session/question", {"session_id": s["id"], "request": "average score in test-two.csv"}
    )
    assert selected["plan"]["dataset_id"] == s["datasets"][1]["profile"]["dataset_id"]
    assert app.history() == []


def test_combination_review_single_use_and_real_engine_results(tmp_path):
    app = DesktopApplication(tmp_path)
    s = upload(app, create(app), b"Section,Score\nA,10\nA,30\n", "one.csv")
    s = upload(app, s, b"Score,Section\n80,A\n100,B\n", "two.csv")
    ids = [d["profile"]["dataset_id"] for d in s["datasets"]]
    p = app.post(
        "/api/session/combine-preview",
        {"session_id": s["id"], "dataset_ids": ids, "method": "stack"},
    )
    assert len(app.sessions.load(s["id"])["files"]) == 2
    assert app.history() == []
    result = app.post("/api/session/combine-confirm", {"session_id": s["id"], "token": p["token"]})
    with pytest.raises(PlanError, match="again"):
        app.post("/api/session/combine-confirm", {"session_id": s["id"], "token": p["token"]})
    combined = next(d for d in result["session"]["datasets"] if d["origin"])
    plan = combined["suggestions"][0]["plan"]
    plan["group_by"] = combined["origin"]["source_column"]
    answer = calculate(app, result["session"], plan)
    assert {r["group"]: r["value"] for r in answer["rows"]} == {"one.csv": 20, "two.csv": 90}
    assert answer["origin"]["source_ids"] == ids
    replay = app.post("/api/replay", {"session_id": s["id"], "run_id": answer["record"]["run_id"]})
    assert replay["record"]["result_sha256"] == answer["record"]["result_sha256"]


def test_link_exact_keys_and_unmatched_rows():
    a = load_csv(b"Student,Score\n001,20\n002,40\n003,60\n", "tests.csv")
    b = load_csv(b"Student,Section\n001,A\n002,B\n004,C\n", "classes.csv")
    source, origin = combine_sources([a, b], "link", "Student")
    assert source.profile.rows == 2
    assert source.frame["Student"].tolist() == ["001", "002"]
    assert "Leave out 1 rows from the first file and 1 from the second" in origin["explanation"]
    assert a.raw == b"Student,Score\n001,20\n002,40\n003,60\n"
    ambiguous = load_csv(b"Student,Section\n001,A\n001,B\n", "bad.csv")
    with pytest.raises(PlanError, match="unique"):
        combine_sources([a, ambiguous], "link", "Student")
    with pytest.raises(PlanError, match="matching column"):
        combine_sources([a, b], "stack")
    with pytest.raises(PlanError, match="different files"):
        combine_sources([a, a], "stack")


def test_tampering_and_archiving_invalidate_execution(tmp_path):
    app = DesktopApplication(tmp_path)
    s = upload(app, create(app), b"Section,Score\nA,10\n")
    d = s["datasets"][0]
    prepared = app.post(
        "/api/prepare",
        {
            "session_id": s["id"],
            "dataset_id": d["profile"]["dataset_id"],
            "plan": d["suggestions"][0]["plan"],
        },
    )
    app.post(
        "/api/session/file",
        {"session_id": s["id"], "dataset_id": d["profile"]["dataset_id"], "archived": True},
    )
    with pytest.raises(PlanError, match="fresh preview"):
        app.post("/api/confirm", {"token": prepared["token"]})
    assert app.history() == []
    restored = app.post(
        "/api/session/file",
        {"session_id": s["id"], "dataset_id": d["profile"]["dataset_id"], "archived": False},
    )
    assert len(restored["datasets"]) == 1
    app.sessions.source_path(d["profile"]["dataset_id"]).write_bytes(b"changed")
    with pytest.raises(StorageError, match="changed"):
        app.session_payload(app.sessions.load(s["id"]))


def test_report_real_answers_escaped_notes_and_restart(tmp_path):
    app = DesktopApplication(tmp_path)
    s = upload(app, create(app, "<script>title</script>"), b"Section,Score\nA,25\nB,75\n")
    plan = s["datasets"][0]["suggestions"][0]["plan"] | {"group_by": "Section"}
    result = calculate(app, s, plan)
    rid = result["record"]["run_id"]
    app.post(
        "/api/session/update",
        {
            "session_id": s["id"],
            "report": {
                "items": [{"run_id": rid, "note": "<img src=x onerror=alert(1)>"}],
                "intro": "School review",
                "closing": "Check record counts",
            },
        },
    )
    app = DesktopApplication(tmp_path)
    session = app.sessions.load(s["id"])
    payload = app.run_payload(rid, session)
    raw = report_html(session, {rid: payload}).decode()
    assert "B, at 75" in raw and "School review" in raw
    assert "&lt;script&gt;title" in raw and "<script>" not in raw
    assert "&lt;img src=x" in raw and "<img src=x" not in raw
    assert session["report"]["items"][0]["run_id"] == rid
    assert len(app.sessions.list()) == 1


def test_legacy_migration_idempotent_preserves_bundle_bytes(tmp_path):
    app = DesktopApplication(tmp_path)
    source = app.dataset_payload(app.example)
    p = app.post(
        "/api/prepare", {"dataset_id": app.example, "plan": source["suggestions"][0]["plan"]}
    )
    result = app.post("/api/confirm", {"token": p["token"]})
    rid = result["record"]["run_id"]
    original = app.service.store.load(rid)[1]
    (app.sessions.root / "legacy-imported").unlink()
    migrated = DesktopApplication(tmp_path)
    again = DesktopApplication(tmp_path)
    assert len(again.sessions.list()) == 1
    assert migrated.service.store.load(rid)[1] == original
    assert again.sessions.load(again.sessions.list()[0]["id"])["run_ids"] == [rid]


def test_short_filename_is_not_a_match_inside_another_word(tmp_path):
    app = DesktopApplication(tmp_path)
    s = upload(app, create(app), b"Score\n10\n", "a.csv")
    s = upload(app, s, b"Score\n20\n", "b.csv")
    reply = app.post("/api/session/question", {"session_id": s["id"], "request": "average score"})
    assert "clarification" in reply


def test_http_report_and_bundle_include_verified_composite_sources(tmp_path):
    import http.client
    import io
    import threading
    import zipfile

    from desktop_server import DesktopHandler, ThreadingHTTPServer

    app = DesktopApplication(tmp_path)
    s = upload(app, create(app), b"Section,Score\nA,10\n", "one.csv")
    s = upload(app, s, b"Section,Score\nB,30\n", "two.csv")
    p = app.post(
        "/api/session/combine-preview",
        {
            "session_id": s["id"],
            "method": "stack",
            "dataset_ids": [d["profile"]["dataset_id"] for d in s["datasets"]],
        },
    )
    combined = app.post(
        "/api/session/combine-confirm", {"session_id": s["id"], "token": p["token"]}
    )
    s = combined["session"]
    d = next(d for d in s["datasets"] if d["profile"]["dataset_id"] == combined["dataset_id"])
    plan = d["suggestions"][0]["plan"] | {"group_by": "Source file"}
    result = calculate(app, s, plan)
    rid = result["record"]["run_id"]
    app.post(
        "/api/session/update",
        {
            "session_id": s["id"],
            "report": {
                "items": [{"run_id": rid, "note": "Checked"}],
                "intro": "Review",
                "closing": "Inspect counts",
            },
        },
    )
    server = ThreadingHTTPServer(("127.0.0.1", 0), DesktopHandler)
    server.application = app
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1])
        connection.request("GET", f"/api/runs/{rid}/download?kind=bundle&session_id={s['id']}")
        response = connection.getresponse()
        assert response.status == 200
        with zipfile.ZipFile(io.BytesIO(response.read())) as archive:
            assert archive.read("originals/01-one.csv") == b"Section,Score\nA,10\n"
            assert archive.read("originals/02-two.csv") == b"Section,Score\nB,30\n"
            assert "combination.json" in archive.namelist()
        connection.request("GET", f"/api/sessions/{s['id']}/report")
        response = connection.getresponse()
        assert response.status == 200
        html = response.read().decode()
        assert "Checked" in html and "Average Score" in html and "<meter" in html
        assert "https://" not in html
        connection.close()
    finally:
        server.shutdown()
        server.server_close()
