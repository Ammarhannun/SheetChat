"""Read-only full-file statistics and exact selection transfer to Conversation."""

import base64
import json

import pytest

from data_explorer.contracts import AnalysisPlan
from data_explorer.data import load_csv
from data_explorer.engine import explore_overview, overview_profile
from data_explorer.errors import PlanError
from desktop_server import DesktopApplication

RAW = (
    b"StudentID,GradeLevel,Section,Score,Assignment,Date\n"
    b"1,9,Blue,60,64,2026-11-01\n2,9,Blue,80,84,2026-11-02\n"
    b"3,10,Red,,90,2026-11-03\n4,10,Red,90,94,2026-11-04\n"
    b"5,11,Green,100,100,2026-11-05\n6,11,Green,70,74,2026-11-06\n"
)


def workspace(tmp_path):
    app = DesktopApplication(tmp_path)
    s = app.post("/api/session/create", {"title": "Grades"})
    s = app.post(
        "/api/session/upload",
        {
            "session_id": s["id"],
            "filename": "grades.csv",
            "content": base64.b64encode(RAW).decode(),
        },
    )
    return app, s, s["datasets"][0]


def test_overview_uses_measurements_and_preserves_missing_value_mean():
    source = load_csv(RAW, "grades.csv")
    profile = overview_profile(source)
    columns = {c["name"]: c for c in profile["columns"]}
    assert columns["StudentID"]["role"] == "identifier"
    assert columns["GradeLevel"]["role"] == "label"
    assert "average" not in columns["StudentID"] and "average" not in columns["GradeLevel"]
    assert columns["Score"]["average"] == 80
    assert columns["Score"]["valid"] == 5 and columns["Score"]["missing"] == 1
    assert (columns["Score"]["minimum"], columns["Score"]["maximum"]) == (60, 100)
    assert columns["Date"]["start"] == "2026-11-01"
    assert columns["Date"]["end"] == "2026-11-06"
    assert profile["default_plan"]["measure"] == "Score"
    assert {r["group"]: r["value"] for r in profile["default_rows"]} == {9: 70, 10: 90, 11: 85}
    json.dumps(profile, allow_nan=False)


def test_duplicate_rows_are_counted_and_not_silently_dropped():
    source = load_csv(RAW + RAW.splitlines(keepends=True)[-1], "grades.csv")
    profile = overview_profile(source)
    assert profile["duplicate_rows"] == 1
    score = next(c for c in profile["columns"] if c["name"] == "Score")
    assert score["valid"] == 6
    assert score["average"] == pytest.approx(470 / 6)


def test_each_distribution_bin_selects_exactly_its_count():
    source = load_csv(RAW)
    score = next(c for c in overview_profile(source)["columns"] if c["name"] == "Score")
    total = 0
    for bucket in score["distribution"]:
        plan = AnalysisPlan.model_validate(
            {
                "schema_version": "1",
                "dataset_id": source.profile.dataset_id,
                "metric": "count_rows",
                "measure": None,
                "group_by": None,
                "chart": "table",
                "filters": [{"column": "Score", **f} for f in bucket["filters"]],
            }
        )
        assert explore_overview(source, plan)["matched_rows"] == bucket["value"]
        total += bucket["value"]
    assert total == 5


def test_full_file_statistics_are_not_calculated_from_preview_rows():
    raw = b"Score\n" + b"100\n" * 100 + b"300\n" * 100
    source = load_csv(raw)
    profile = overview_profile(source)
    assert profile["columns"][0]["average"] == 200
    result = explore_overview(source, AnalysisPlan.model_validate(profile["default_plan"]))
    assert result["rows"][0]["value"] == 200
    assert result["matched_rows"] == 200 and len(result["sample"]) == 100


def test_findings_compare_groups_and_leave_gaps_for_sparse_periods():
    raw = (
        b"Site,SensorID,Reading,Date\n"
        b"East,1,10,2026-01-01\nEast,2,10,2026-01-01\nEast,3,10,2026-01-01\n"
        b"Small,4,45,2026-01-02\nEast,5,20,2026-01-03\nWest,6,20,2026-01-03\n"
        b"West,7,20,2026-01-03\nWest,8,30,2026-01-04\nWest,9,30,2026-01-04\n"
        b"West,10,30,2026-01-04\nWest,11,,2026-01-04\n"
    )
    profile = overview_profile(load_csv(raw))
    group, trend = profile["findings"]
    assert group["measure"] == "Reading" and group["dimension"] == "Site"
    assert group["used_rows"] == trend["used_rows"] == 9
    assert [row["group"] for row in group["rows"]] == ["East", "West"]
    assert group["end"]["value"] == pytest.approx(26)
    assert trend["interval"] == "day"
    assert trend["rows"][1] == {"group": "2026-01-02", "value": None, "count": 1}
    assert trend["start"]["value"] == pytest.approx(10)
    assert trend["end"]["value"] == pytest.approx(30)
    json.dumps(profile, allow_nan=False)


def test_no_findings_for_flat_measurements_or_labels_alone():
    raw = b"Grade,StudentID,Score\n9,1,50\n9,2,50\n9,3,50\n10,4,50\n10,5,50\n10,6,50\n"
    assert overview_profile(load_csv(raw))["findings"] == []


def test_interactive_filter_comparison_and_profile_never_save_answers(tmp_path):
    app, s, d = workspace(tmp_path)
    plan = {
        **d["overview"]["default_plan"],
        "group_by": "Section",
        "filters": [{"column": "Section", "operator": "eq", "value": "Blue"}],
    }
    result = app.post(
        "/api/session/explore",
        {
            "session_id": s["id"],
            "dataset_id": d["profile"]["dataset_id"],
            "plan": plan,
            "compare_measure": "Assignment",
        },
    )
    assert result["matched_rows"] == 2 and result["rows"][0]["value"] == 70
    assert result["comparison"]["rows"][0]["value"] == 74
    assert {row["StudentID"] for row in result["sample"]} == {1, 2}
    assert app.history() == [] and app.sessions.load(s["id"])["run_ids"] == []
    assert app.sessions.source(s, d["profile"]["dataset_id"]).raw == RAW
    other = app.post("/api/session/create", {"title": "Another session"})
    with pytest.raises(PlanError, match="belongs to this session"):
        app.post(
            "/api/session/explore",
            {"session_id": other["id"], "dataset_id": d["profile"]["dataset_id"], "plan": plan},
        )


def test_conversation_inherits_exact_selection_and_selected_measure(tmp_path):
    app, s, d = workspace(tmp_path)
    context = {
        **d["overview"]["default_plan"],
        "measure": "Assignment",
        "filters": [{"column": "Section", "operator": "eq", "value": "Blue"}],
    }
    answer = app.post(
        "/api/session/question",
        {
            "session_id": s["id"],
            "dataset_id": d["profile"]["dataset_id"],
            "request": "average",
            "context_plan": context,
        },
    )
    assert answer["plan"]["measure"] == "Assignment"
    assert answer["plan"]["filters"] == context["filters"]
    prepared = app.post(
        "/api/prepare",
        {
            "session_id": s["id"],
            "dataset_id": d["profile"]["dataset_id"],
            "request": "Average assignment for selected rows",
            "plan": answer["plan"],
        },
    )
    assert app.history() == []
    saved = app.post("/api/confirm", {"token": prepared["token"]})
    assert saved["rows"][0]["value"] == 74
    with pytest.raises(PlanError, match="changes the selected Section"):
        app.post(
            "/api/session/question",
            {
                "session_id": s["id"],
                "dataset_id": d["profile"]["dataset_id"],
                "request": "average score in Red",
                "context_plan": context,
            },
        )


def test_overview_state_and_legacy_report_are_preserved_independently(tmp_path):
    app, s, d = workspace(tmp_path)
    state = {
        "navigationVersion": 2,
        "view": "overview",
        "overview": {
            "mode": "advanced",
            "datasetId": d["profile"]["dataset_id"],
            "plan": d["overview"]["default_plan"],
        },
    }
    app.post("/api/session/update", {"session_id": s["id"], "workspace": state})
    again = DesktopApplication(tmp_path)
    reopened = again.session_payload(again.sessions.load(s["id"]))
    assert reopened["workspace"] == state
    assert reopened["report"] == s["report"]
    assert reopened["datasets"][0]["overview"]["columns"][3]["average"] == 80


def test_empty_text_only_constant_and_extreme_files_have_finite_profiles():
    for raw in [
        b"Name,Empty\nBlue,\nRed,\n",
        b"Score\n0\n0\n",
        b"Score\n1e308\n1e308\n",
        b"Value\n-1e308\n1e308\n",
        b"Score\n1.12345678901\n1.12345678902\n",
    ]:
        profile = overview_profile(load_csv(raw))
        json.dumps(profile, allow_nan=False)
    constant = overview_profile(load_csv(b"Score\n0\n0\n"))
    assert constant["columns"][0]["distribution"][0]["value"] == 2


def test_adjacent_numeric_group_identity_survives_chart_selection():
    source = load_csv(b"Key,Value\n1.12345678901,10\n1.12345678902,20\n")
    plan = AnalysisPlan.model_validate(
        {
            "schema_version": "1",
            "dataset_id": source.profile.dataset_id,
            "filters": [],
            "metric": "mean",
            "measure": "Value",
            "group_by": "Key",
            "chart": "bar",
        }
    )
    result = json.loads(json.dumps(explore_overview(source, plan), allow_nan=False))
    assert len({r["group"] for r in result["rows"]}) == 2
    for row in result["rows"]:
        next_plan = AnalysisPlan.model_validate(
            {
                **plan.model_dump(),
                "filters": [{"column": "Key", "operator": "eq", "value": str(row["group"])}],
            }
        )
        selected = explore_overview(source, next_plan)
        assert selected["matched_rows"] == 1 and selected["rows"][0]["value"] == row["value"]


def test_identifier_only_defaults_offer_counts_and_never_invent_an_average(tmp_path):
    from session_workspace import suggestions

    source = load_csv(b"StudentID,GradeLevel\n1,9\n2,10\n")
    choices = suggestions(source)
    assert all(choice["plan"]["metric"] == "count_rows" for choice in choices)
    app = DesktopApplication(tmp_path)
    with pytest.raises(PlanError, match="measurement column"):
        app.question(source, "average")
    assert app.history() == []


def test_secondary_measure_missing_values_are_visible(tmp_path):
    app, s, d = workspace(tmp_path)
    plan = {**d["overview"]["default_plan"], "measure": "Assignment"}
    result = app.post(
        "/api/session/explore",
        {
            "session_id": s["id"],
            "dataset_id": d["profile"]["dataset_id"],
            "plan": plan,
            "compare_measure": "Score",
        },
    )
    assert result["warnings"] == []
    assert result["comparison"]["warnings"]
    assert sum(row["valid_count"] for row in result["comparison"]["rows"]) == 5
    unchanged = app.session_payload(app.sessions.load(s["id"]))["datasets"][0]["overview"]
    assert next(c for c in unchanged["columns"] if c["name"] == "Score")["average"] == 80


def test_conversation_comparison_keeps_both_reviewed_files(tmp_path):
    app, s, d = workspace(tmp_path)
    s = app.post(
        "/api/session/upload",
        {
            "session_id": s["id"],
            "filename": "second.csv",
            "content": base64.b64encode(RAW.replace(b"60,64", b"70,64")).decode(),
        },
    )
    ids = [f["profile"]["dataset_id"] for f in s["datasets"]]
    checked = app.post(
        "/api/session/combine-preview",
        {"session_id": s["id"], "dataset_ids": ids, "method": "stack"},
    )
    combined = app.post(
        "/api/session/combine-confirm", {"session_id": s["id"], "token": checked["token"]}
    )
    answer = app.post(
        "/api/session/question",
        {
            "session_id": s["id"],
            "dataset_id": combined["dataset_id"],
            "request": "Compare average Score between grades.csv and second.csv",
        },
    )
    assert answer["plan"]["group_by"] == "Source file"
    assert not answer["plan"]["filters"]
    result = app.post(
        "/api/session/explore",
        {"session_id": s["id"], "dataset_id": combined["dataset_id"], "plan": answer["plan"]},
    )
    assert {row["group"]: row["value"] for row in result["rows"]} == {
        "grades.csv": 80,
        "second.csv": 82,
    }
    assert app.history() == []
    grouped = app.post(
        "/api/session/question",
        {
            "session_id": s["id"],
            "dataset_id": combined["dataset_id"],
            "request": "Compare average Score by Section",
        },
    )
    assert grouped["plan"]["group_by"] == "Section"


def test_pooled_multi_file_question_does_not_drop_a_named_file(tmp_path):
    app, s, d = workspace(tmp_path)
    s = app.post(
        "/api/session/upload",
        {
            "session_id": s["id"],
            "filename": "second.csv",
            "content": base64.b64encode(RAW.replace(b"60,64", b"70,64")).decode(),
        },
    )
    checked = app.post(
        "/api/session/combine-preview",
        {
            "session_id": s["id"],
            "method": "stack",
            "dataset_ids": [f["profile"]["dataset_id"] for f in s["datasets"]],
        },
    )
    combined = app.post(
        "/api/session/combine-confirm", {"session_id": s["id"], "token": checked["token"]}
    )
    answer = app.post(
        "/api/session/question",
        {
            "session_id": s["id"],
            "dataset_id": combined["dataset_id"],
            "request": "Average Score overall in grades.csv and second.csv",
        },
    )
    assert answer["plan"]["group_by"] is None and answer["plan"]["filters"] == []
    result = app.post(
        "/api/session/explore",
        {"session_id": s["id"], "dataset_id": combined["dataset_id"], "plan": answer["plan"]},
    )
    assert result["rows"][0]["value"] == 81 and result["matched_rows"] == 12


def test_whole_number_label_groups_are_shown_as_written():
    raw = b"GradeLevel,Score\n9,50\n9,52\n9,54\n10,80\n10,82\n10,84\n"
    (group,) = overview_profile(load_csv(raw))["findings"]
    assert group["dimension"] == "GradeLevel"
    assert [row["group"] for row in group["rows"]] == ["9", "10"]
    assert (group["start"]["group"], group["end"]["group"]) == ("9", "10")
