"""Loopback-only interface adapter for the original Data Explorer services.

No hosted planner is called by this interface. All calculations remain in engine.py.
The original Streamlit entry point is retained alongside the new interface.
"""

import argparse
import base64
import binascii
import io
import json
import mimetypes
import re
import secrets
import threading
import webbrowser
import zipfile
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from pydantic import ValidationError

from data_explorer.contracts import AnalysisPlan, DatasetProfile, PlannerInfo
from data_explorer.data import MAX_BYTES, load_csv
from data_explorer.engine import combine_sources, explore_overview, overview_profile, validate_plan
from data_explorer.errors import ExplorerError, PlanError
from data_explorer.planners.demo import DemoPlanner
from data_explorer.planners.local_chat import LocalChat
from data_explorer.service import AnalysisService, prepare
from data_explorer.storage import FileRunStore
from local_rules import interpret
from session_workspace import SessionStore, now, report_html, suggestions

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "interface/dist/client"


def records(frame):
    return json.loads(frame.to_json(orient="records", date_format="iso"))


def default_measure(dataset):
    numbers = [c.name for c in dataset.profile.columns if c.kind == "number"]
    return next(
        (name for name in ("Sales", "Measurement", "PM25_ug_m3") if name in numbers),
        numbers[0] if numbers else None,
    )


def templates(dataset):
    columns = dataset.profile.columns
    groups = [c.name for c in columns if c.kind == "text"]
    measure = default_measure(dataset)
    group = groups[0] if groups else None
    suffix = f" by {group.lower()}" if group else " across all rows"
    choices = (
        [("sum", "Total", "Add up the values"), ("mean", "Average", "Find the typical value")]
        if measure
        else []
    )
    choices.append(("count_rows", "Count rows", "Count every matching record"))
    result = []
    for metric, label, detail in choices:
        title = (
            f"{label} {measure.lower()}{suffix}"
            if metric != "count_rows"
            else f"Count records{suffix}"
        )
        plan = AnalysisPlan(
            schema_version="1",
            dataset_id=dataset.profile.dataset_id,
            filters=[],
            group_by=group,
            metric=metric,
            measure=measure if metric != "count_rows" else None,
            chart="bar" if group else "table",
        )
        result.append({"title": title, "detail": detail, "plan": plan.model_dump()})
    # Extra starting points from the file's own columns. The first suggestions are
    # unchanged so existing callers keep the same default plan.
    extras = []
    if measure and group:
        extras.append(
            (
                f"Total {measure.lower()} overall",
                "One number for the whole file",
                {"group_by": None, "metric": "sum", "measure": measure, "chart": "table"},
            )
        )
    if measure and len(groups) > 1:
        extras.append(
            (
                f"Total {measure.lower()} by {groups[1].lower()}",
                f"Compare each {groups[1].lower()}",
                {"group_by": groups[1], "metric": "sum", "measure": measure, "chart": "bar"},
            )
        )
    for title, detail, settings in extras:
        plan = AnalysisPlan(
            schema_version="1", dataset_id=dataset.profile.dataset_id, filters=[], **settings
        )
        result.append({"title": title, "detail": detail, "plan": plan.model_dump()})
    return result


class DesktopApplication:
    def __init__(self, storage, model=None):
        self.service = AnalysisService(FileRunStore(Path(storage)))
        self.datasets = OrderedDict()
        self.previews = OrderedDict()
        self.lock = threading.RLock()
        self.model = model
        self.sessions = SessionStore(storage)
        self.sessions.migrate(self.service.store)
        self.combinations = OrderedDict()
        self.overviews = OrderedDict()
        self.finding_explanations = OrderedDict()
        self.explanation_lock = threading.Lock()
        self.example = self.add_dataset(
            (ROOT / "examples/sales.csv").read_bytes(), "Sales sample.csv", example=True
        )

    def add_dataset(self, raw, filename, example=False):
        dataset = load_csv(raw, filename)
        identifier = dataset.profile.dataset_id
        example = example or self.datasets.get(identifier, (None, False))[1]
        self.datasets[identifier] = (dataset, example)
        self.datasets.move_to_end(identifier)
        while len(self.datasets) > 16:
            oldest = next(key for key, (_, is_example) in self.datasets.items() if not is_example)
            del self.datasets[oldest]
        return identifier

    def source(self, identifier):
        if identifier not in self.datasets:
            raise PlanError("This file is no longer open. Open it again to continue.")
        return self.datasets[identifier][0]

    def dataset_payload(self, identifier, dataset=None):
        dataset = dataset or self.source(identifier)
        dates = {}
        for column in dataset.profile.columns:
            if column.kind == "date":
                dates[column.name] = {
                    "start": dataset.frame[column.name].min().strftime("%Y-%m-%d"),
                    "end": dataset.frame[column.name].max().strftime("%Y-%m-%d"),
                }
        # Choices for Guided "only where <column> is <value>" conditions.
        values = {}
        for column in dataset.profile.columns:
            if column.kind == "text":
                unique = dataset.frame[column.name].dropna().unique()
                if 0 < len(unique) <= 200:
                    values[column.name] = sorted(str(value) for value in unique)
        return {
            "profile": dataset.profile.model_dump(),
            "rows": records(dataset.frame.head(100)),
            "values": values,
            "suggestions": templates(dataset),
            "dates": dates,
            "example": self.datasets.get(identifier, (None, False))[1],
        }

    def history(self):
        return [record.model_dump() for record in self.service.store.list_runs()]

    def run_payload(self, identifier, session=None):
        if session is not None and identifier not in session["run_ids"]:
            raise PlanError("This answer belongs to another session.")
        record, files = self.service.store.load(identifier)
        plan = self.service.store.plan(identifier)
        table = self.service.store.result(identifier)
        return {
            "record": record.model_dump(),
            "plan": plan.model_dump(),
            "columns": list(table.columns),
            "rows": records(table),
            "recipe": self.service.store.recipe(identifier),
            "source_columns": DatasetProfile.model_validate_json(
                files["profile.json"]
            ).model_dump()["columns"],
            "origin": next(
                (f.get("origin") for f in session["files"] if f["id"] == record.source_sha256), None
            )
            if session
            else None,
        }

    def source_overview(self, source):
        identifier = source.profile.dataset_id
        if identifier not in self.overviews:
            self.overviews[identifier] = overview_profile(source)
        self.overviews.move_to_end(identifier)
        while len(self.overviews) > 32:
            self.overviews.popitem(last=False)
        return self.overviews[identifier]

    def session_payload(self, session):
        files = []
        for entry in session["files"]:
            if entry.get("archived"):
                continue
            source = self.sessions.source(session, entry["id"])
            payload = self.dataset_payload(entry["id"], source)
            payload["suggestions"] = suggestions(source, session["goal"])
            payload["overview"] = self.source_overview(source)
            files.append({**payload, "origin": entry.get("origin")})
        runs = [
            self.service.store.load(identifier)[0].model_dump() for identifier in session["run_ids"]
        ]
        return {**session, "datasets": files, "runs": runs}

    def session_post(self, route, body):
        if route == "/api/session/create":
            return self.session_payload(self.sessions.create(body.get("title", "Untitled session")))
        session = self.sessions.load(body["session_id"])
        if route == "/api/session/update":
            updated = self.sessions.update(session, body)
            return {"session": updated, "sessions": self.sessions.list()}
        if route == "/api/session/explore":
            source = self.sessions.source(session, body["dataset_id"])
            plan = AnalysisPlan.model_validate(body["plan"])
            return explore_overview(source, plan, body.get("compare_measure"))
        if route in ("/api/session/upload", "/api/session/example"):
            if route.endswith("example"):
                source = self.source(self.example)
            else:
                try:
                    raw = base64.b64decode(body["content"], validate=True)
                except (binascii.Error, TypeError) as exc:
                    raise PlanError("Choose a readable UTF-8 CSV.") from exc
                filename = str(body.get("filename", "upload.csv"))
                if not filename.lower().endswith(".csv"):
                    raise PlanError("This version opens CSV files. Export your Excel sheet as CSV.")
                source = load_csv(raw, filename)
            self.sessions.add_source(session, source)
            return self.session_payload(self.sessions.save(session))
        if route == "/api/session/file":
            identifier = body["dataset_id"]
            self.sessions.source(session, identifier, include_archived=True)
            entry = next(f for f in session["files"] if f["id"] == identifier)
            entry["archived"] = bool(body.get("archived", True))
            # Tickets against a changed session file set must never execute.
            self.previews = OrderedDict(
                (k, v) for k, v in self.previews.items() if v[2] != session["id"]
            )
            return self.session_payload(self.sessions.save(session))
        if route == "/api/session/combine-preview":
            ids = body["dataset_ids"]
            if not isinstance(ids, list):
                raise PlanError("Choose the files to combine.")
            source, origin = combine_sources(
                [self.sessions.source(session, i) for i in ids],
                body.get("method", "stack"),
                body.get("key"),
            )
            token = secrets.token_hex(24)
            self.combinations[token] = (session["id"], source, origin)
            while len(self.combinations) > 16:
                self.combinations.popitem(last=False)
            payload = self.dataset_payload(source.profile.dataset_id, source)
            return {"token": token, "origin": origin, "dataset": payload}
        if route == "/api/session/combine-confirm":
            token = body.get("token")
            if token not in self.combinations or self.combinations[token][0] != session["id"]:
                raise PlanError("Review the file combination again before confirming.")
            _, source, origin = self.combinations[token]
            for identifier in origin["source_ids"]:
                self.sessions.source(session, identifier)
            self.sessions.add_source(session, source, origin)
            self.sessions.save(session)
            del self.combinations[token]
            return {
                "dataset_id": source.profile.dataset_id,
                "session": self.session_payload(session),
            }
        if route == "/api/session/question":
            request = str(body.get("request", "")).strip()
            if not 1 <= len(request) <= 2000:
                raise PlanError("Enter a question of 1–2,000 characters.")
            active = [f for f in session["files"] if not f.get("archived")]
            if not active:
                raise PlanError("Add a CSV to this session first.")
            identifier = body.get("dataset_id")
            if not identifier:
                matches = [
                    f
                    for f in active
                    if any(
                        re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", request, re.I)
                        for name in (f["filename"], Path(f["filename"]).stem)
                    )
                ]
                if len(matches) == 1:
                    identifier = matches[0]["id"]
                elif len(active) == 1:
                    identifier = active[0]["id"]
                else:
                    return {
                        "clarification": "Which files should I use for this question?",
                        "choices": [{"id": f["id"], "title": f["filename"]} for f in active],
                        "request": request,
                    }
            dataset = self.sessions.source(session, identifier)
            context = (
                AnalysisPlan.model_validate(body["context_plan"])
                if body.get("context_plan")
                else None
            )
            if context:
                validate_plan(dataset, context)
            origin = next(
                (f.get("origin") for f in session["files"] if f["id"] == identifier), None
            )
            named_files = (
                sum(
                    any(
                        re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", request, re.I)
                        for name in (filename, Path(filename).stem)
                    )
                    for filename in origin["filenames"]
                )
                if origin
                else 0
            )
            comparing_files = bool(
                origin
                and origin.get("method") == "stack"
                and (
                    re.search(
                        r"\b(?:by|each|per)\s+(?:source\s+)?files?\b|\bcompare\s+(?:the\s+)?files?\b",
                        request,
                        re.I,
                    )
                    or named_files >= 2
                    and re.search(r"\b(compare|between|versus|vs)\b", request, re.I)
                )
            )
            planning_request = request
            if comparing_files or named_files >= 2:
                # Filenames identify comparison groups, not equality filters. Keeping
                # both as filters would silently select only one of the files.
                for filename in origin["filenames"]:
                    planning_request = re.sub(
                        re.escape(filename), " ", planning_request, flags=re.I
                    )
            answer = self.question(dataset, planning_request, context.measure if context else None)
            if comparing_files:
                proposed = AnalysisPlan.model_validate(answer["plan"])
                if proposed.group_by not in (None, origin["source_column"]):
                    raise PlanError(
                        "Compare by one column at a time. Compare by file, "
                        "or select a section/category first in Advanced Overview."
                    )
                proposed = proposed.model_copy(
                    update={"group_by": origin["source_column"], "chart": "bar"}
                )
                validate_plan(dataset, proposed)
                answer["plan"] = proposed.model_dump()
                answer["notes"] = [
                    *answer.get("notes", []),
                    "Each source file is compared separately using the Source file column.",
                ]
            if context:
                proposed = AnalysisPlan.model_validate(answer["plan"])
                for old in context.filters:
                    for new in proposed.filters:
                        if (
                            old.column == new.column
                            and old.operator == new.operator == "eq"
                            and old.value != new.value
                        ):
                            raise PlanError(
                                f"This question changes the selected {old.column}. "
                                "Clear the selection first, or ask about the selected rows."
                            )
                merged = list(context.filters)
                merged.extend(f for f in proposed.filters if f not in merged)
                proposed = proposed.model_copy(update={"filters": merged})
                validate_plan(dataset, proposed)
                answer["plan"] = proposed.model_dump()
                answer["notes"] = [
                    *answer.get("notes", []),
                    "The filters selected in Overview are included in this calculation.",
                ]
            return {**answer, "dataset_id": identifier}
        raise PlanError("That session action is not available.")

    def explain_overview_findings(self, body):
        with self.lock:
            session = self.sessions.load(body["session_id"])
            identifier = body["dataset_id"]
            source = self.sessions.source(session, identifier)
            findings = self.source_overview(source)["findings"]
        if self.model is None or not findings:
            return {"explanations": {}}
        # Do not hold the workspace lock during local model inference.
        with self.explanation_lock:
            if identifier not in self.finding_explanations:
                try:
                    explanations = self.model.explain_findings(findings)
                except PlanError:
                    return {"explanations": {}}
                if not explanations:
                    return {"explanations": {}}
                self.finding_explanations[identifier] = explanations
            self.finding_explanations.move_to_end(identifier)
            while len(self.finding_explanations) > 32:
                self.finding_explanations.popitem(last=False)
            return {"explanations": self.finding_explanations[identifier]}

    def conversation(self, body):
        request = str(body.get("request", "")).strip()
        if not 1 <= len(request) <= 2000:
            raise PlanError("Enter a question of 1–2,000 characters.")
        with self.lock:
            session = self.sessions.load(body["session_id"])
            identifier = body.get("dataset_id")
            if identifier:
                self.sessions.source(session, identifier)
            context_plan = (
                AnalysisPlan.model_validate(body["context_plan"])
                if body.get("context_plan")
                else None
            )
            if context_plan:
                validate_plan(self.sessions.source(session, context_plan.dataset_id), context_plan)
                if identifier and identifier != context_plan.dataset_id:
                    raise PlanError("Clear the Overview selection before changing files.")
                identifier = context_plan.dataset_id
            payload = self.session_payload(session)
            finding = None
            if body.get("finding_id"):
                finding = next(
                    (
                        item
                        for data in payload["datasets"]
                        if data["profile"]["dataset_id"] == identifier
                        for item in data["overview"]["findings"]
                        if item["id"] == body["finding_id"]
                    ),
                    None,
                )
                if finding is None:
                    raise PlanError("Open the finding from Overview again.")
            files = []
            budget = 26000
            for data in sorted(
                payload["datasets"], key=lambda d: d["profile"]["dataset_id"] != identifier
            ):
                overview = data["overview"]
                detail = {
                    "profile": data["profile"],
                    "origin": data["origin"],
                    "verified_overview": {
                        "columns": [
                            {k: v for k, v in c.items() if k not in ("distribution", "categories")}
                            for c in overview["columns"]
                        ],
                        "duplicate_rows": overview["duplicate_rows"],
                    },
                    "category_examples": {k: v[:8] for k, v in data["values"].items()},
                }
                size = len(json.dumps(detail))
                if size > budget:
                    detail = {
                        "dataset_id": data["profile"]["dataset_id"],
                        "filename": data["profile"]["filename"],
                        "detail": "Select this file for details; context budget reached.",
                    }
                else:
                    budget -= size
                files.append(detail)
            saved = []
            for run_id in session["run_ids"][-4:]:
                run = self.run_payload(run_id, session)
                saved.append(
                    {
                        "question": run["record"]["request"],
                        "plan": run["plan"],
                        "rows": run["rows"][:20],
                        "result_rows": len(run["rows"]),
                        "warnings": run["record"]["warnings"],
                    }
                )
            history = session.get("conversation", [])
            context = {
                "session_name": session["title"],
                "goal": session["goal"],
                "selected_dataset_id": identifier,
                "overview_selection": context_plan.model_dump() if context_plan else None,
                "files": files,
                "saved_calculations": saved,
                "last_proposed_plan": next(
                    (e["plan"] for e in reversed(history) if e.get("plan")), None
                ),
            }
            if finding is not None:
                # Keep numeric evidence grounded in the active session, not in browser input.
                summary = {k: v for k, v in finding.items() if k != "rows"}
                rows = finding["rows"]
                context["overview_finding"] = {
                    **summary,
                    **({"rows": rows} if len(json.dumps(rows)) < 6000 else {}),
                }
        # Inference must not block workspace saves or model-status requests.
        for attempt in range(2):
            decision = self.model.reply(context, history, request)
            with self.lock:
                session = self.sessions.load(session["id"])
                try:
                    plan = self.checked_chat_plan(session, decision.plan, identifier, context_plan)
                except PlanError as exc:
                    if attempt:
                        raise
                    context["validation_feedback"] = {
                        "invalid_plan": decision.plan.model_dump() if decision.plan else None,
                        "error": str(exc),
                    }
                    continue  # Release the workspace lock before one local repair attempt.
                exchange = {
                    "id": secrets.token_hex(16),
                    "created_at": now(),
                    "request": request,
                    "reply": decision.message,
                    "plan": plan.model_dump() if plan else None,
                    "planner": self.model.info.model_dump(),
                    "run_id": None,
                }
                session.setdefault("conversation", []).append(exchange)
                self.sessions.save(session)
                return {
                    "message": decision.message,
                    "plan": exchange["plan"],
                    "conversation_id": exchange["id"],
                    "conversation": session["conversation"],
                    "notes": ["The filters selected in Overview are included."]
                    if context_plan
                    else [],
                }

    def checked_chat_plan(self, session, plan, identifier, context_plan):
        if plan is None:
            return None
        source = self.sessions.source(session, plan.dataset_id)
        if identifier and plan.dataset_id != identifier:
            raise PlanError("The model selected another file. Select that file and ask again.")
        if context_plan:
            for old in context_plan.filters:
                if any(
                    f.column == old.column
                    and f.operator == old.operator == "eq"
                    and f.value != old.value
                    for f in plan.filters
                ):
                    raise PlanError(
                        f"This question changes the selected {old.column}. "
                        "Clear the Overview selection first."
                    )
            plan = plan.model_copy(
                update={
                    "filters": context_plan.filters
                    + [f for f in plan.filters if f not in context_plan.filters]
                }
            )
        validate_plan(source, plan)
        return plan

    def question(self, dataset, request, selected_measure=None):
        normalized = request.lower().rstrip(".?!")
        for suggestion in suggestions(dataset) + templates(dataset):
            if normalized == suggestion["title"].lower():
                return {"plan": suggestion["plan"], "request": request}
        decision = DemoPlanner().propose(request, dataset.profile)
        if decision.status == "ready":
            return {"plan": decision.plan.model_dump(), "request": request}
        payload = self.dataset_payload(dataset.profile.dataset_id, dataset)
        try:
            matched = interpret(
                request,
                dataset,
                payload["values"],
                selected_measure or suggestions(dataset)[0]["plan"]["measure"],
                payload["dates"],
            )
            if matched["plan"]["metric"] == "count_rows" and re.search(
                r"\b(average|mean|avg)\b", request, re.I
            ):
                raise PlanError(
                    "Choose a measurement column in Calculation controls to average. "
                    "This file's number columns were treated as labels or identifiers. "
                    "You can also ask for record counts."
                )
        except ValueError as exc:
            kind = exc.args[0] if exc.args else None
            message = (
                (
                    f"No AI model is connected, so this version can’t do {kind}. "
                    "It can add up, average or count, split by a column, "
                    "for chosen values or dates. "
                    "No data was sent out."
                )
                if kind
                else (
                    "No AI model is connected in this local build. Choose a suggested question "
                    "or use Advanced to set up this calculation yourself. No data was sent out."
                )
            )
            raise PlanError(message) from exc
        return {**matched, "request": request, "matched_by": "word rules"}

    def post(self, route, body):
        if route == "/api/session/question" and self.model is not None:
            return self.conversation(body)
        if route == "/api/session/insight-explanations":
            return self.explain_overview_findings(body)
        with self.lock:
            if route.startswith("/api/session/"):
                return self.session_post(route, body)
            if route == "/api/datasets":
                try:
                    raw = base64.b64decode(body["content"], validate=True)
                except (binascii.Error, TypeError) as exc:
                    raise PlanError("The file could not be read. Choose a UTF-8 CSV.") from exc
                filename = str(body.get("filename", "upload.csv"))
                if not filename.lower().endswith(".csv"):
                    raise PlanError("This version opens CSV files. Export your Excel sheet as CSV.")
                identifier = self.add_dataset(raw, filename)
                return self.dataset_payload(identifier)
            if route == "/api/question":
                dataset = self.source(body["dataset_id"])
                request = str(body.get("request", "")).strip()
                if not request or len(request) > 2000:
                    raise PlanError("Enter a question of 1–2,000 characters.")
                normalized = request.lower().rstrip(".?!")
                for suggestion in templates(dataset):
                    if normalized == suggestion["title"].lower():
                        return {"plan": suggestion["plan"], "request": request}
                decision = DemoPlanner().propose(request, dataset.profile)
                if decision.status == "ready":
                    return {"plan": decision.plan.model_dump(), "request": request}
                # Fixed word rules (not AI) propose a plan the person must confirm.
                payload = self.dataset_payload(dataset.profile.dataset_id)
                try:
                    matched = interpret(
                        request,
                        dataset,
                        payload["values"],
                        default_measure(dataset),
                        payload["dates"],
                    )
                except ValueError as exc:
                    kind = exc.args[0] if exc.args else None
                    raise PlanError(
                        (
                            f"No AI model is connected, so this version can’t do {kind}. "
                            "It can add up, average or count, split by a column, "
                            "for chosen values or dates. No data was sent out."
                        )
                        if kind
                        else (
                            "No AI model is connected in this local build. Choose a suggested "
                            "question or use Advanced to set up this calculation yourself. "
                            "No data was sent out."
                        )
                    ) from exc
                return {**matched, "request": request, "matched_by": "word rules"}
            if route == "/api/prepare":
                sid = body.get("session_id")
                session = self.sessions.load(sid) if sid else None
                dataset = (
                    self.sessions.source(session, body["dataset_id"])
                    if session
                    else self.source(body["dataset_id"])
                )
                plan = AnalysisPlan.model_validate(body["plan"])
                request = str(body.get("request", "My analysis"))[:2000]
                exchange = (
                    next(
                        (
                            e
                            for e in session.get("conversation", [])
                            if e["id"] == body.get("conversation_id")
                        ),
                        None,
                    )
                    if session
                    else None
                )
                # Editing a proposed method makes it a manual method. Provenance is
                # derived from server-saved messages, never a browser-supplied provider.
                planner = PlannerInfo(provider="manual", model="none")
                conversation_id = None
                if (
                    exchange
                    and exchange["plan"] == plan.model_dump()
                    and exchange["request"] == request
                ):
                    planner = PlannerInfo.model_validate(exchange["planner"])
                    conversation_id = exchange["id"]
                prepared = prepare(dataset, plan, request, planner)
                token = secrets.token_hex(24)
                self.previews[token] = (dataset, prepared, sid, conversation_id)
                while len(self.previews) > 64:
                    self.previews.popitem(last=False)
                return {"token": token, "summary": prepared.summary, "plan": plan.model_dump()}
            if route == "/api/confirm":
                token = body.get("token", "")
                if token not in self.previews:
                    raise PlanError("Prepare a fresh preview before confirming this analysis.")
                dataset, prepared, sid, conversation_id = self.previews[token]
                session = self.sessions.load(sid) if sid else None
                if session:
                    self.sessions.source(session, dataset.profile.dataset_id)
                record = self.service.confirm(dataset, prepared)
                del self.previews[token]
                if session:
                    # A missing message must not stop the saved answer joining its session.
                    exchange = next(
                        (
                            e
                            for e in session.get("conversation", [])
                            if conversation_id and e["id"] == conversation_id
                        ),
                        None,
                    )
                    if exchange is not None:
                        exchange["run_id"] = record.run_id
                    session = self.sessions.attach_run(session, record.run_id)
                result = self.run_payload(record.run_id, session)
                if session:
                    result["conversation"] = session.get("conversation", [])
                return result
            if route == "/api/duplicate":
                source, prepared = self.service.reopen(body["run_id"])
                identifier = self.add_dataset(source.raw, source.profile.filename)
                return {
                    "dataset": self.dataset_payload(identifier),
                    "plan": prepared.plan.model_dump(),
                    "request": prepared.request,
                }
            if route == "/api/replay":
                session = self.sessions.load(body["session_id"]) if body.get("session_id") else None
                if session and body["run_id"] not in session["run_ids"]:
                    raise PlanError("This answer belongs to another session.")
                record = self.service.replay(body["run_id"])
                if session:
                    session = self.sessions.attach_run(session, record.run_id)
                return self.run_payload(record.run_id, session)
            if route == "/api/compare":
                # The original v1 CSV format can lose numeric grouping identity.
                # Refuse that known unsafe case without changing persisted schemas.
                source, prepared = self.service.reopen(body["left"])
                grouping = next(
                    (c for c in source.profile.columns if c.name == prepared.plan.group_by), None
                )
                if grouping is not None and grouping.kind == "number":
                    raise PlanError(
                        "Comparisons grouped by numbers are unavailable because the original "
                        "saved format can round group labels. Choose text groups or no grouping."
                    )
                comparison = self.service.compare(body["left"], body["right"])
                return {
                    "changes": [change.model_dump() for change in comparison.changes],
                    "explanation": comparison.explanation,
                    "differences": records(comparison.differences)
                    if comparison.differences is not None
                    else None,
                }
            raise PlanError("That action is not available.")


class DesktopHandler(BaseHTTPRequestHandler):
    server_version = "DataExplorerLocal/1"

    def send_bytes(self, payload, content_type, status=200, filename=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(payload)

    def json(self, body, status=200):
        self.send_bytes(json.dumps(body, allow_nan=False).encode(), "application/json", status)

    def do_POST(self):
        port = self.server.server_address[1]
        if self.headers.get("Host") not in {
            f"{host}:{p}" for host in ("127.0.0.1", "localhost") for p in (port, 4173)
        }:
            self.json({"error": "Use the loopback address shown by the local launcher."}, 403)
            return
        origins = {
            f"http://{host}:{p}" for host in ("127.0.0.1", "localhost") for p in (port, 4173)
        }
        if (
            self.headers.get("X-Data-Explorer") != "local-interface"
            or self.headers.get("Origin", f"http://127.0.0.1:{port}") not in origins
            or self.headers.get("Content-Type", "").split(";")[0] != "application/json"
        ):
            self.json({"error": "Open this action from the local Data Explorer interface."}, 403)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= (MAX_BYTES * 4 // 3 + 65536):
                raise PlanError("Choose a CSV no larger than 5 MiB.")
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise PlanError("This request is invalid. Refresh the page and try again.")
            result = self.server.application.post(urlparse(self.path).path, body)
            self.json(result)
        except (ExplorerError, ValidationError, ValueError, KeyError, TypeError) as exc:
            message = (
                str(exc)
                if isinstance(exc, ExplorerError)
                else "Check the selected file and calculation settings."
            )
            self.json({"error": message}, 400)
        except OSError:
            self.json(
                {"error": "The local file could not be read or saved. Check storage permissions."},
                500,
            )

    def do_GET(self):
        port = self.server.server_address[1]
        if self.headers.get("Host") not in {
            f"{host}:{p}" for host in ("127.0.0.1", "localhost") for p in (port, 4173)
        }:
            self.json({"error": "Use the loopback address shown by the local launcher."}, 403)
            return
        parsed = urlparse(self.path)
        route = parsed.path
        app = self.server.application
        try:
            if route == "/api/model":
                self.json(
                    app.model.status()
                    if app.model
                    else {"connected": False, "model": None, "message": "No local model configured"}
                )
                return
            if route == "/api/bootstrap":
                self.json(
                    {
                        "dataset": app.dataset_payload(app.example),
                        "runs": app.history(),
                        "sessions": app.sessions.list(),
                    }
                )
                return
            if route == "/api/sessions":
                self.json(app.sessions.list())
                return
            if route.startswith("/api/sessions/"):
                parts = route.split("/")
                with app.lock:
                    session = app.sessions.load(parts[3])
                    if len(parts) == 4:
                        self.json(app.session_payload(session))
                    elif len(parts) == 6 and parts[4] == "runs":
                        self.json(app.run_payload(parts[5], session))
                    elif len(parts) == 5 and parts[4] == "report":
                        payloads = {
                            i["run_id"]: app.run_payload(i["run_id"], session)
                            for i in session["report"]["items"]
                        }
                        self.send_bytes(
                            report_html(session, payloads),
                            "text/html; charset=utf-8",
                            filename=f"session-report-{session['id'][:8]}.html",
                        )
                    else:
                        raise PlanError("That session view is not available.")
                return
            if route == "/api/runs":
                self.json(app.history())
                return
            if route.startswith("/api/runs/"):
                parts = route.split("/")
                identifier = parts[3]
                if len(parts) == 5 and parts[4] == "download":
                    kind = parse_qs(parsed.query).get("kind", ["result"])[0]
                    sid = parse_qs(parsed.query).get("session_id", [None])[0]
                    session = app.sessions.load(sid) if sid else None
                    if session and identifier not in session["run_ids"]:
                        raise PlanError("This answer belongs to another session.")
                    store = app.service.store
                    if kind == "bundle":
                        raw = store.export(identifier)
                        origin = (
                            app.run_payload(identifier, session).get("origin") if session else None
                        )
                        if origin:
                            output = io.BytesIO(raw)
                            with zipfile.ZipFile(output, "a", zipfile.ZIP_DEFLATED) as archive:
                                archive.writestr("combination.json", json.dumps(origin, indent=2))
                                for index, source_id in enumerate(origin["source_ids"], 1):
                                    source = app.sessions.source(
                                        session, source_id, include_archived=True
                                    )
                                    archive.writestr(
                                        f"originals/{index:02d}-{source.profile.filename}",
                                        source.raw,
                                    )
                            raw = output.getvalue()
                        self.send_bytes(
                            raw,
                            "application/zip",
                            filename=f"analysis-{identifier[:8]}.zip",
                        )
                    elif kind == "recipe":
                        self.send_bytes(
                            store.recipe(identifier).encode(),
                            "text/plain; charset=utf-8",
                            filename=f"recipe-{identifier[:8]}.txt",
                        )
                    elif kind == "result":
                        _, files = store.load(identifier)
                        self.send_bytes(
                            files["result.csv"],
                            "text/csv; charset=utf-8",
                            filename=f"result-{identifier[:8]}.csv",
                        )
                    else:
                        raise PlanError("Choose a result, recipe or complete bundle.")
                else:
                    self.json(app.run_payload(identifier))
                return
            if route.startswith("/api/"):
                self.json({"error": "That endpoint is not available."}, 404)
                return
            path = (STATIC / route.lstrip("/")).resolve()
            if not path.is_relative_to(STATIC.resolve()):
                self.send_error(404)
                return
            if route == "/" or not path.is_file():
                path = STATIC / "index.html"
            if not path.exists():
                self.json(
                    {"error": "Build the interface first with npm run build in interface/."}, 503
                )
                return
            self.send_bytes(
                path.read_bytes(), mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            )
        except (ExplorerError, ValueError, KeyError) as exc:
            self.json({"error": str(exc)}, 400)
        except OSError:
            self.json({"error": "The local file could not be read."}, 500)


def main():
    parser = argparse.ArgumentParser(description="Run the redesigned local Data Explorer.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open-browser", action="store_true")
    parser.add_argument("--data-dir", type=Path, default=ROOT / ".local-data/desktop")
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        parser.error("Choose a port between 1024 and 65535.")
    server = ThreadingHTTPServer(("127.0.0.1", args.port), DesktopHandler)
    model = LocalChat()
    model.start_if_needed()
    server.application = DesktopApplication(args.data_dir, model=model)
    print(f"Data Explorer is running at http://127.0.0.1:{args.port}", flush=True)
    print("Local AI uses Ollama on 127.0.0.1:11434. Files and conversations stay here.", flush=True)
    if args.open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(f"http://127.0.0.1:{args.port}")).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
