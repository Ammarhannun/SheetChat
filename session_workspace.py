"""Local session metadata, source preservation and portable HTML reports.

This envelope is independent of immutable v1 calculation bundles. No network or
model is used. Source bytes are content-addressed and verified on every read.
"""

import copy
import html
import json
import os
import re
import secrets
from datetime import UTC, datetime
from pathlib import Path

from data_explorer.data import Dataset, digest, load_csv
from data_explorer.engine import column_role
from data_explorer.errors import PlanError, StorageError


def now():
    return datetime.now(UTC).isoformat()


def atomic_write(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.{secrets.token_hex(8)}.pending")
    try:
        with temporary.open("wb") as output:
            output.write(raw)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def text_value(value, limit, label):
    if not isinstance(value, str) or len(value) > limit:
        raise PlanError(f"{label} must be text of at most {limit:,} characters.")
    return value.strip()


class SessionStore:
    def __init__(self, root):
        self.root = Path(root) / ".sessions"

    def path(self, identifier):
        if not isinstance(identifier, str) or not re.fullmatch(r"[a-f0-9]{32}", identifier):
            raise PlanError("Choose a saved session.")
        return self.root / f"{identifier}.json"

    def load(self, identifier):
        try:
            data = json.loads(self.path(identifier).read_bytes())
        except (OSError, ValueError) as exc:
            raise StorageError("This session could not be opened.") from exc
        if data.get("id") != identifier or data.get("version") != 1:
            raise StorageError("This session's saved format is invalid.")
        return data

    def save(self, data):
        data = copy.deepcopy(data)
        data["updated_at"] = now()
        atomic_write(self.path(data["id"]), json.dumps(data, allow_nan=False).encode())
        return data

    def create(self, title="Untitled session"):
        title = text_value(title, 100, "Session name") or "Untitled session"
        return self.save(
            {
                "version": 1,
                "id": secrets.token_hex(16),
                "title": title,
                "created_at": now(),
                "goal": "",
                "files": [],
                "run_ids": [],
                "workspace": {},
                "conversation": [],
                "report": {"intro": "", "closing": "", "items": []},
            }
        )

    def list(self):
        sessions = []
        for path in self.root.glob("*.json"):
            if not re.fullmatch(r"[a-f0-9]{32}", path.stem):
                continue
            data = self.load(path.stem)
            sessions.append(
                {key: data[key] for key in ("id", "title", "goal", "updated_at")}
                | {
                    "file_count": sum(
                        not f.get("archived") and not f.get("origin") for f in data["files"]
                    ),
                    "answer_count": len(data["run_ids"]),
                }
            )
        return sorted(sessions, key=lambda s: s["updated_at"], reverse=True)

    def source_path(self, identifier):
        if not isinstance(identifier, str) or not re.fullmatch(r"[a-f0-9]{64}", identifier):
            raise PlanError("Choose a file in this session.")
        return self.root / "sources" / f"{identifier}.csv"

    def add_source(self, session, dataset: Dataset, origin=None):
        identifier = dataset.profile.dataset_id
        existing = next((f for f in session["files"] if f["id"] == identifier), None)
        if existing:
            existing["archived"] = False
            return existing
        if len(session["files"]) >= 30:
            raise PlanError("Keep at most 30 files in one session. Start another session for more.")
        path = self.source_path(identifier)
        if not path.exists():
            atomic_write(path, dataset.raw)
        elif digest(path.read_bytes()) != identifier:
            raise StorageError("A saved source copy has changed; it cannot be reused.")
        entry = {
            "id": identifier,
            "filename": dataset.profile.filename,
            "origin": origin,
            "archived": False,
        }
        session["files"].append(entry)
        return entry

    def source(self, session, identifier, include_archived=False):
        entry = next(
            (
                f
                for f in session["files"]
                if f["id"] == identifier and (include_archived or not f.get("archived"))
            ),
            None,
        )
        if entry is None:
            raise PlanError("Choose a file that belongs to this session.")
        try:
            raw = self.source_path(identifier).read_bytes()
        except OSError as exc:
            raise StorageError(
                "The saved copy of this file is missing. Add the original CSV again."
            ) from exc
        if digest(raw) != identifier:
            raise StorageError("The saved source copy has changed. This file cannot be trusted.")
        return load_csv(raw, entry["filename"])

    def update(self, session, body):
        if "title" in body:
            session["title"] = text_value(body["title"], 100, "Session name") or "Untitled session"
        if "goal" in body:
            session["goal"] = text_value(body["goal"], 500, "Goal")
        if "workspace" in body:
            workspace = body["workspace"]
            if not isinstance(workspace, dict) or len(json.dumps(workspace)) > 30000:
                raise PlanError("This draft is too large to save.")
            session["workspace"] = workspace
        if "report" in body:
            report = body["report"]
            if not isinstance(report, dict) or not isinstance(report.get("items"), list):
                raise PlanError("Choose findings for your report.")
            if len(report["items"]) > 20:
                raise PlanError("Choose up to 20 findings for one report.")
            seen = set()
            items = []
            for item in report["items"]:
                identifier = item.get("run_id")
                if identifier not in session["run_ids"] or identifier in seen:
                    raise PlanError(
                        "Only distinct answers from this session can be added to its report."
                    )
                seen.add(identifier)
                items.append(
                    {
                        "run_id": identifier,
                        "note": text_value(item.get("note", ""), 2000, "Finding note"),
                    }
                )
            session["report"] = {
                "items": items,
                "intro": text_value(report.get("intro", ""), 4000, "Introduction"),
                "closing": text_value(report.get("closing", ""), 4000, "Next steps"),
            }
        return self.save(session)

    def attach_run(self, session, run_id):
        if run_id not in session["run_ids"]:
            session["run_ids"].append(run_id)
        return self.save(session)

    def migrate(self, run_store):
        """Wrap existing answers once, preserving every original bundle byte."""
        marker = self.root / "legacy-imported"
        if marker.exists():
            return
        grouped = {}
        for record in reversed(run_store.list_runs()):
            grouped.setdefault(record.source_sha256, []).append(record)
        for items in grouped.values():
            # If migration was interrupted, do not create a second copy.
            existing = next(
                (
                    s
                    for s in self.list()
                    if set(r.run_id for r in items) <= set(self.load(s["id"])["run_ids"])
                ),
                None,
            )
            if existing:
                continue
            first = items[0]
            _, files = run_store.load(first.run_id)
            session = self.create(Path(first.source_filename).stem)
            self.add_source(session, load_csv(files["source.csv"], first.source_filename))
            session["run_ids"] = [r.run_id for r in items]
            self.save(session)
        atomic_write(marker, b"1\n")


def suggestions(dataset, goal=""):
    """Small, data-derived starting points, independent of the user's industry."""
    columns = dataset.profile.columns
    numbers = [
        c for c in columns if c.kind == "number" and column_role(c.name, c.kind) == "measurement"
    ]
    words = set(re.findall(r"[a-z]+", goal.lower()))
    numbers.sort(key=lambda c: -len(words & set(re.findall(r"[a-z]+", c.name.lower()))))
    groups = [
        c.name
        for c in columns
        if c.kind == "text"
        and column_role(c.name, c.kind) != "identifier"
        and 1 < dataset.frame[c.name].nunique() <= 30
        and dataset.frame[c.name].nunique() < dataset.profile.rows
    ]
    groups.sort(key=lambda name: not name.startswith("Source file"))
    group = groups[0] if groups else None
    options = []

    def add(metric, measure, split):
        label = {"sum": "Total", "mean": "Average", "count_rows": "Count records"}[metric]
        title = (
            label + (f" {measure}" if measure else "") + (f" by {split}" if split else " overall")
        )
        detail = f"Compare {split} groups" if split else "See one number for all matching rows"
        options.append(
            {
                "title": title,
                "detail": detail,
                "plan": {
                    "schema_version": "1",
                    "dataset_id": dataset.profile.dataset_id,
                    "filters": [],
                    "group_by": split,
                    "metric": metric,
                    "measure": measure,
                    "chart": "bar" if split else "table",
                },
            }
        )

    for column in numbers[:2]:
        add("mean", column.name, group)
    add("count_rows", None, group)
    if numbers:
        add("sum", numbers[0].name, None)
    if numbers and len(groups) > 1:
        add("mean", numbers[0].name, groups[1])
    return options


def report_html(session, runs):
    """Self-contained escaped HTML; all evidence comes from verified saved runs."""
    esc = lambda value: html.escape(str(value))  # noqa: E731
    sections = []
    for i, item in enumerate(session["report"]["items"], 1):
        run = runs[item["run_id"]]
        record, plan = run["record"], run["plan"]
        rows = run["rows"]
        valued = [r for r in rows if r.get("value") is not None]
        if not valued:
            finding = "No measured value is available for these settings."
        elif plan["group_by"]:
            top = max(r["value"] for r in valued)
            names = [
                str(r["group"] if r["group"] is not None else "(empty)")
                for r in valued
                if r["value"] == top
            ]
            labels = ", ".join(names[:5]) + (
                f" and {len(names) - 5} more" if len(names) > 5 else ""
            )
            finding = f"Highest result: {labels}, at {top:,.6g}."
        else:
            finding = f"The result is {valued[0]['value']:,.6g}."
        headers = run["columns"]
        metric = {"sum": "Total", "mean": "Average", "count_rows": "Rows"}[plan["metric"]]
        column_labels = {
            "group": plan["group_by"] or "Group",
            "value": f"{metric} {plan['measure']}" if plan["measure"] else metric,
            "row_count": "Matching rows",
            "valid_count": "Values used",
        }
        table = "<tr>" + "".join(f"<th>{esc(column_labels[h])}</th>" for h in headers) + "</tr>"
        chart = ""
        if plan["group_by"] and valued and all(r["value"] >= 0 for r in valued):
            maximum = max(r["value"] for r in valued) or 1
            chart = '<div class="chart" aria-label="Result chart">'
            for row in sorted(valued, key=lambda r: -r["value"])[:12]:
                label = esc(row["group"] if row["group"] is not None else "(empty)")
                chart += (
                    f'<div><span>{label}</span><meter aria-label="{label}" '
                    f'min="0" max="{maximum}" value="{row["value"]}"></meter>'
                    f"<strong>{row['value']:,.6g}</strong></div>"
                )
            chart += "</div>"
            if len(valued) > 12:
                chart += "<p>Chart shows the 12 highest values; the table gives more detail.</p>"
        for row in rows[:100]:
            table += (
                "<tr>"
                + "".join(f"<td>{esc(row[h]) if row[h] is not None else '—'}</td>" for h in headers)
                + "</tr>"
            )
        limit = f"<p>Showing 100 of {len(rows):,} result rows.</p>" if len(rows) > 100 else ""
        origin = run.get("origin")
        source = ", ".join(origin["filenames"]) if origin else record["source_filename"]
        warning = " ".join(record["warnings"] + (origin.get("warnings", []) if origin else []))
        sections.append(f"""<section><p class="eyebrow">Finding {i}</p>
<h2>{esc(record["request"])}</h2><p class="finding">{esc(finding)}</p>
<p class="note">{esc(item["note"])}</p><p>Source: {esc(source)}</p>
<p>{esc(record["summary"])}
Used {record["rows_after_filter"]:,} of {record["rows_before"]:,} rows.</p>
{f"<p>{esc(origin['explanation'])}</p>" if origin else ""}
{f'<p class="warning">{esc(warning)}</p>' if warning else ""}
{chart}<div class="table-wrap"><table>{table}</table></div>{limit}
<details><summary>Calculation evidence</summary>
<pre>{esc(run["recipe"])}</pre></details></section>""")
    title = esc(session["title"])
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>{title} — Session report</title><style>
body{{font:16px/1.6 system-ui,sans-serif;background:#fafaf7;color:#202623;margin:0}}
main{{max-width:900px;margin:auto;padding:48px 24px}}h1{{font-size:38px;line-height:1.15}}
h2{{font-size:24px}}.eyebrow{{color:#0e6b5c;font-weight:600}}section{{background:white;
border:1px solid #ddd;border-radius:14px;padding:28px;margin:28px 0;break-inside:avoid}}
.finding{{font-size:22px;font-weight:600}}.note,p{{white-space:pre-wrap}}table{{width:100%;
border-collapse:collapse}}th,td{{padding:9px;border-bottom:1px solid #ddd;text-align:left}}
.table-wrap{{overflow-x:auto}}pre{{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px}}
.chart{{margin:22px 0}}.chart>div{{display:flex;gap:16px;align-items:center;margin:10px 0}}
.chart span{{width:180px;overflow-wrap:anywhere}}meter{{flex:1;min-width:30px;height:22px}}
.warning{{color:#6d4c0d}}footer{{font-size:13px;color:#666}}@media print{{body{{background:white}}
main{{padding:0}}section{{border:0;padding:0}}details{{display:none}}}}</style><main>
<p class="eyebrow">SheetChat · Session report</p><h1>{title}</h1>
<p>{esc(session["goal"])}</p><p>{esc(session["report"]["intro"])}</p>
{"".join(sections) or "<p>No findings selected yet.</p>"}
<h2>What to investigate next</h2>
<p>{esc(session["report"]["closing"]) or "No next steps added."}</p>
<footer>Created {esc(now())}. Calculated locally from saved CSVs. These findings describe
the data and do not establish why differences occurred.
Original source files were not changed.</footer>
</main></html>""".encode()
