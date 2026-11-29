import base64
import csv
import http.client
import io
import threading
import zipfile
from collections import defaultdict
from decimal import Decimal

import pytest

from data_explorer.errors import PlanError
from desktop_server import DesktopApplication, DesktopHandler, ThreadingHTTPServer


@pytest.fixture
def desktop(tmp_path):
    return DesktopApplication(tmp_path / "runs")


def preview(desktop, plan=None):
    source = desktop.dataset_payload(desktop.example)
    return desktop.post(
        "/api/prepare",
        {
            "dataset_id": desktop.example,
            "plan": plan or source["suggestions"][0]["plan"],
            "request": "Sales by product",
        },
    )


def test_preview_is_side_effect_free_and_confirmation_is_single_use(desktop):
    prepared = preview(desktop)
    assert desktop.history() == []
    result = desktop.post("/api/confirm", {"token": prepared["token"]})
    assert result["record"]["rows_before"] == 240
    assert result["record"]["rows_after_filter"] == 240
    assert sum(r["valid_count"] for r in result["rows"]) == 238
    expected = defaultdict(Decimal)
    for row in csv.DictReader(io.StringIO(desktop.source(desktop.example).raw.decode())):
        if row["Sales"]:
            expected[row["Product"]] += Decimal(row["Sales"])
    assert {r["group"]: r["value"] for r in result["rows"]} == {
        key: float(value) for key, value in expected.items()
    }
    assert len(desktop.history()) == 1
    with pytest.raises(PlanError, match="fresh preview"):
        desktop.post("/api/confirm", {"token": prepared["token"]})


def test_confirmation_requires_preparation(desktop):
    with pytest.raises(PlanError):
        desktop.post("/api/confirm", {"token": "not-a-preview"})
    assert desktop.history() == []


def test_replacing_source_cannot_reuse_another_files_plan(desktop):
    original = desktop.dataset_payload(desktop.example)["suggestions"][0]["plan"]
    other = desktop.add_dataset(b"Product,Sales\nA,12\n", "other.csv")
    with pytest.raises(PlanError, match="another dataset"):
        desktop.post("/api/prepare", {"dataset_id": other, "plan": original})
    assert desktop.history() == []


def test_duplicate_replay_export_and_comparison_use_real_saved_artifacts(desktop):
    first = desktop.post("/api/confirm", {"token": preview(desktop)["token"]})
    identifier = first["record"]["run_id"]
    draft = desktop.post("/api/duplicate", {"run_id": identifier})
    assert len(desktop.history()) == 1
    assert draft["plan"] == first["plan"]
    second = desktop.post("/api/replay", {"run_id": identifier})
    assert second["record"]["result_sha256"] == first["record"]["result_sha256"]
    assert second["record"]["replay_of"] == identifier
    comparison = desktop.post(
        "/api/compare", {"left": identifier, "right": second["record"]["run_id"]}
    )
    assert all(row["difference_B_minus_A"] == 0 for row in comparison["differences"])
    with zipfile.ZipFile(io.BytesIO(desktop.service.store.export(identifier))) as bundle:
        assert bundle.read("source.csv") == desktop.source(desktop.example).raw
        assert "recipe.txt" in bundle.namelist()


def test_unsupported_questions_are_honest_and_never_execute(desktop):
    with pytest.raises(PlanError, match="No AI model is connected"):
        desktop.post(
            "/api/question", {"dataset_id": desktop.example, "request": "Predict next month"}
        )
    assert desktop.history() == []


def test_upload_preserves_original_csv_bytes(desktop):
    raw = b"Site,Value\r\n001,10\r\n002,20\r\n"
    payload = desktop.post(
        "/api/datasets", {"filename": "mine.csv", "content": base64.b64encode(raw).decode()}
    )
    source = desktop.source(payload["profile"]["dataset_id"])
    assert source.raw == raw
    assert payload["rows"][0]["Site"] == "001"


def test_numeric_group_comparison_refuses_known_original_serialization_bug(desktop):
    source = desktop.add_dataset(b"Key,Value\n1,10\n2,20\n", "numeric.csv")
    plan = desktop.dataset_payload(source)["suggestions"][0]["plan"]
    plan["group_by"] = "Key"
    prepared = desktop.post("/api/prepare", {"dataset_id": source, "plan": plan})
    first = desktop.post("/api/confirm", {"token": prepared["token"]})
    second = desktop.post("/api/replay", {"run_id": first["record"]["run_id"]})
    with pytest.raises(PlanError, match="round group labels"):
        desktop.post(
            "/api/compare",
            {"left": first["record"]["run_id"], "right": second["record"]["run_id"]},
        )


def test_http_rejects_cross_origin_mutations(desktop):
    server = ThreadingHTTPServer(("127.0.0.1", 0), DesktopHandler)
    server.application = desktop
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        connection = http.client.HTTPConnection("127.0.0.1", server.server_address[1])
        connection.request("POST", "/api/confirm", b"{}", {"Content-Type": "application/json"})
        response = connection.getresponse()
        assert response.status == 403
        response.read()
        assert desktop.history() == []
        connection.close()
    finally:
        server.shutdown()
        server.server_close()


def test_example_remains_available_after_many_files_are_opened(desktop):
    for index in range(20):
        desktop.add_dataset(f"Key,Value\nA,{index}\n".encode(), f"file-{index}.csv")
    assert desktop.dataset_payload(desktop.example)["example"] is True
    assert len(desktop.datasets) == 16


def ask(desktop, request):
    return desktop.post("/api/question", {"dataset_id": desktop.example, "request": request})


def test_word_rules_propose_plans_from_the_files_own_words(desktop):
    answer = ask(desktop, "Which shop sold the most pens?")
    plan = answer["plan"]
    assert (plan["metric"], plan["measure"], plan["group_by"]) == ("sum", "Units", "Store")
    assert plan["filters"] == [{"column": "Product", "operator": "eq", "value": "Pen"}]
    assert answer["matched_by"] == "word rules"
    dated = ask(desktop, "average sales by product in November")["plan"]
    assert dated["metric"] == "mean" and dated["group_by"] == "Product"
    assert [f["value"] for f in dated["filters"]] == ["2026-11-01", "2026-12-01"]
    assert desktop.history() == []


def test_word_rules_refuse_what_v1_plans_cannot_do(desktop):
    with pytest.raises(PlanError, match="can’t do medians"):
        ask(desktop, "What is the median sales?")
    with pytest.raises(PlanError, match="No AI model is connected"):
        ask(desktop, "hello there")
    assert desktop.history() == []


def test_confirm_still_joins_session_when_its_chat_message_is_missing(tmp_path):
    app = DesktopApplication(tmp_path)
    session = app.post("/api/session/create", {"title": "Sales"})
    session = app.post("/api/session/example", {"session_id": session["id"]})
    source = session["datasets"][0]
    prepared = app.post(
        "/api/prepare",
        {
            "session_id": session["id"],
            "dataset_id": source["profile"]["dataset_id"],
            "plan": source["suggestions"][0]["plan"],
            "request": "Sales by product",
        },
    )
    dataset, analysis, sid, _ = app.previews[prepared["token"]]
    app.previews[prepared["token"]] = (dataset, analysis, sid, "f" * 32)
    result = app.post("/api/confirm", {"token": prepared["token"]})
    assert result["record"]["run_id"] in app.sessions.load(session["id"])["run_ids"]
