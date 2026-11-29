"""The only layer allowed to perform analytical operations."""

import csv
import io
import math
import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

from data_explorer.contracts import AnalysisPlan, Filter, PlanChange
from data_explorer.data import DATE_PATTERN, MAX_COLUMNS, MAX_ROWS, Dataset, load_csv
from data_explorer.errors import PlanError


@dataclass
class Execution:
    table: pd.DataFrame
    rows_before: int
    rows_after_filter: int
    warnings: list[str]


def combine_sources(sources: list[Dataset], method: str, key: str | None = None):
    """Materialise an explicit, bounded composition without changing v1 plan semantics.

    Original CSV strings are copied, never float-rounded. Stacking adds a source
    label for file comparisons. Linking is an exact-text, one-to-one inner join;
    ambiguous keys and missing keys are refused. The caller must show this recipe
    and obtain confirmation before publishing the new, independently hashed source.
    """
    if not 2 <= len(sources) <= 10:
        raise PlanError("Choose between two and ten files to combine.")
    if len({s.profile.dataset_id for s in sources}) != len(sources):
        raise PlanError("Choose different files; the same source cannot be counted twice.")
    if len({s.profile.filename for s in sources}) != len(sources):
        raise PlanError(
            "These files have the same name. Give them different names before combining."
        )
    tables = []
    for source in sources:
        reader = csv.reader(io.StringIO(source.raw.decode("utf-8-sig")))
        headers = next(reader)
        tables.append((headers, [r for r in reader if r]))
    warnings = []
    if method == "stack":
        signature = {c.name: c.kind for c in sources[0].profile.columns}
        if any({c.name: c.kind for c in s.profile.columns} != signature for s in sources[1:]):
            raise PlanError(
                "To put rows together, every file needs matching column names and types."
            )
        label = "Source file"
        while label in signature:
            label += " (original)"
        headers = tables[0][0] + [label]
        if sum(len(rows) for _, rows in tables) > MAX_ROWS:
            raise PlanError(f"Combined files must stay within {MAX_ROWS:,} rows.")
        rows = []
        for source, (names, items) in zip(sources, tables, strict=True):
            order = [names.index(name) for name in headers[:-1]]
            rows.extend([[item[i] for i in order] + [source.profile.filename] for item in items])
        explanation = (
            f"Put {len(sources)} files one after another, keeping all {len(rows):,} rows. "
            f"The new '{label}' column records where each row came from. "
            "Repeated records across different files are kept; overlapping files may double-count."
        )
        warnings.append("Only combine files whose measurements use the same units and meaning.")
    elif method == "link":
        if len(sources) != 2 or not key or any(key not in names for names, _ in tables):
            raise PlanError("To link, choose two files and a column present in both.")
        kinds = [next(c.kind for c in s.profile.columns if c.name == key) for s in sources]
        if kinds[0] != kinds[1]:
            raise PlanError("The linking column must have the same type in both files.")
        indexed = []
        for names, items in tables:
            index = names.index(key)
            keys = [row[index] for row in items]
            if any(not value.strip() for value in keys) or len(set(keys)) != len(keys):
                raise PlanError(
                    "The linking column must have one non-empty, unique value per row in each file."
                )
            indexed.append(dict(zip(keys, items, strict=True)))
        overlap = (set(tables[0][0]) & set(tables[1][0])) - {key}
        headers = [key]
        mappings = []
        for source, (names, _) in zip(sources, tables, strict=True):
            indexes = [i for i, name in enumerate(names) if name != key]
            headers.extend(
                f"{source.profile.filename}: {names[i]}" if names[i] in overlap else names[i]
                for i in indexes
            )
            mappings.append(indexes)
        if len(set(headers)) != len(headers):
            raise PlanError("Linking creates duplicate column names. Rename those columns first.")
        rows = [
            [value] + [left[i] for i in mappings[0]] + [indexed[1][value][i] for i in mappings[1]]
            for value, left in indexed[0].items()
            if value in indexed[1]
        ]
        if not rows:
            raise PlanError("No linking values match exactly between these files.")
        unmatched = [len(index) - len(rows) for index in indexed]
        explanation = (
            f"Link one row from each file where '{key}' matches exactly as written. "
            f"Keep {len(rows):,} matched rows. Leave out {unmatched[0]:,} rows from the first file "
            f"and {unmatched[1]:,} from the second. Original files stay unchanged."
        )
        warnings.append("Exact matches only: for example, '001' and '1' are different keys.")
        label = None
    else:
        raise PlanError("Choose put rows together or link matching rows.")
    if len(headers) > MAX_COLUMNS:
        raise PlanError(f"Combined files must stay within {MAX_COLUMNS} columns.")
    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    dataset = load_csv(output.getvalue().encode(), "Combined files.csv")
    return dataset, {
        "method": method,
        "key": key,
        "source_column": label,
        "explanation": explanation,
        "warnings": warnings,
        "source_ids": [s.profile.dataset_id for s in sources],
        "filenames": [s.profile.filename for s in sources],
    }


def filter_value(dataset: Dataset, condition: Filter):
    column = next((c for c in dataset.profile.columns if c.name == condition.column), None)
    if column is None:
        raise PlanError(f"Column '{condition.column}' does not exist.")
    if column.kind == "number":
        try:
            value = float(condition.value)
        except ValueError as exc:
            raise PlanError(f"Filter '{column.name}' needs a numeric value.") from exc
        if not math.isfinite(value):
            raise PlanError("Numeric filters must contain finite values.")
        return value
    if column.kind == "date":
        if not re.fullmatch(DATE_PATTERN, condition.value):
            raise PlanError("Date filters must use YYYY-MM-DD.")
        try:
            return pd.to_datetime(condition.value, format="%Y-%m-%d", errors="raise")
        except (ValueError, OverflowError) as exc:
            raise PlanError("The filter contains an invalid date.") from exc
    if condition.operator != "eq":
        raise PlanError("Text columns currently support equality filters only.")
    return condition.value


def validate_plan(dataset: Dataset, plan: AnalysisPlan) -> None:
    if plan.dataset_id != dataset.profile.dataset_id:
        raise PlanError("This plan belongs to another dataset. Prepare a new preview.")
    columns = {c.name: c.kind for c in dataset.profile.columns}
    if plan.group_by is not None and plan.group_by not in columns:
        raise PlanError(f"Grouping column '{plan.group_by}' does not exist.")
    if plan.metric == "count_rows":
        if plan.measure is not None:
            raise PlanError("Row count must not specify a measurement column.")
    elif plan.measure is None or columns.get(plan.measure) != "number":
        raise PlanError("Mean and sum require an existing numeric measurement column.")
    if len(plan.filters) > 10:
        raise PlanError("Use at most ten filters per analysis.")
    for condition in plan.filters:
        filter_value(dataset, condition)


def column_role(name: str, kind: str) -> str:
    """Conservative display defaults, not a claim about business meaning."""
    separated = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", name)
    words = re.sub(r"[^a-z0-9]+", " ", separated.lower()).strip().split()
    if any(word in {"id", "identifier", "code", "postcode", "zip"} for word in words):
        return "identifier"
    if kind == "number" and (
        "year" in words
        or " ".join(words)
        in {
            "grade",
            "grade level",
            "year",
            "level",
            "class",
            "section",
            "month",
            "day",
        }
    ):
        return "label"
    return {"number": "measurement", "text": "category", "date": "date"}[kind]


def selected_frame(dataset: Dataset, plan: AnalysisPlan):
    """Read-only row selection for interactive exploration, using v1 conditions."""
    validate_plan(dataset, plan)
    frame = dataset.frame
    for condition in plan.filters:
        values = frame[condition.column]
        target = filter_value(dataset, condition)
        keep = (
            values.eq(target)
            if condition.operator == "eq"
            else values.ge(target)
            if condition.operator == "gte"
            else values.lt(target)
        )
        frame = frame.loc[keep.fillna(False)]
    return frame


def numeric_overview(values):
    """Bounded summaries; no non-finite number can reach JSON/UI."""
    valid = values.dropna().to_numpy(dtype=float)
    summary = {
        "valid": len(valid),
        "minimum": None,
        "maximum": None,
        "average": None,
        "distribution": [],
        "note": "",
    }
    if not len(valid):
        return summary
    low, high = float(valid.min()), float(valid.max())
    summary.update(minimum=low, maximum=high)
    # Dividing before summing keeps the mean finite even when a total would overflow.
    with np.errstate(over="ignore", invalid="ignore", under="ignore"):
        average = float(np.sum(valid / len(valid)))
    if math.isfinite(average):
        summary["average"] = average
    else:
        summary["note"] = "The average exceeds the supported numeric range."
    if low == high:
        summary["distribution"] = [
            {
                "label": f"{low:.8g}",
                "value": len(valid),
                "filters": [{"operator": "eq", "value": repr(low)}],
            }
        ]
        return summary
    with np.errstate(over="ignore", invalid="ignore"):
        edges = np.linspace(low, high, min(6, len(valid)) + 1)
    if not np.isfinite(edges).all() or not np.all(np.diff(edges) > 0):
        summary["note"] += " A distribution is unavailable at this numeric precision."
        return summary
    counts, _ = np.histogram(valid, bins=edges)
    for i, count in enumerate(counts):
        lower, upper = float(edges[i]), float(edges[i + 1])
        filters = [{"operator": "gte", "value": repr(lower)}]
        if i < len(counts) - 1:
            filters.append({"operator": "lt", "value": repr(upper)})
        summary["distribution"].append(
            {"label": f"{lower:.8g}–{upper:.8g}", "value": int(count), "filters": filters}
        )
    return summary


FINDING_MIN_ROWS = 3


def finding_series(values, key):
    """Average the non-empty values for each category or calendar period."""
    valid = values.dropna()
    scale = float(valid.abs().max())
    if not scale:
        return None
    scaled = values / scale
    spread = float(scaled.std(ddof=0))
    if not spread:
        return None
    grouped = scaled.groupby(key, observed=True).agg(["mean", "count"])
    eligible = grouped.loc[grouped["count"] >= FINDING_MIN_ROWS]
    return scale, spread, grouped, eligible


def finding_label(label):
    """Show whole-number group labels as written, e.g. Grade 9 rather than 9.0."""
    if isinstance(label, float) and label.is_integer():
        return str(int(label))
    return str(label)


def finding_row(label, value, count, scale):
    # Inputs were scaled to [-1, 1]; keep rounding at that boundary finite.
    return {
        "group": finding_label(label),
        "value": float(np.clip(value, -1, 1)) * scale,
        "count": int(count),
    }


def date_periods(dates):
    """Choose a calendar scale with room for a readable chart, including gaps."""
    valid = dates.dropna()
    if valid.nunique() < 3:
        return
    for freq, interval in (("D", "day"), ("W-SUN", "week"), ("M", "month"), ("Y", "year")):
        first, last = valid.min().to_period(freq), valid.max().to_period(freq)
        span = last.ordinal - first.ordinal + 1
        if 3 <= span <= 24:
            key = dates.dt.to_period(freq)
            if (key.value_counts() >= FINDING_MIN_ROWS).sum() >= 3:
                yield key, interval


def overview_findings(dataset, columns):
    """Select one descriptive comparison and one time change from the full file."""
    frame = dataset.frame
    measures = [c["name"] for c in columns if c["role"] == "measurement" and c["distinct"] > 1][:8]
    groups = [
        c["name"] for c in columns if c["role"] in {"category", "label"} and 2 <= c["distinct"] <= 8
    ]
    groups.sort(key=lambda name: not name.startswith("Source file"))
    keys = [("group", name, frame[name], None) for name in groups[:6]]
    for column in [c for c in columns if c["kind"] == "date"][:3]:
        name = column["name"]
        for key, interval in date_periods(frame[name]):
            keys.append(("time", name, key, interval))
    best = {}
    for kind, name, key, interval in keys:
        for measure in measures:
            result = finding_series(frame[measure], key)
            if result is None:
                continue
            scale, spread, grouped, eligible = result
            if len(eligible) < (3 if kind == "time" else 2):
                continue
            if kind == "group":
                visible = eligible.sort_values("mean", kind="stable")
                chart = visible
            else:
                visible = eligible
                periods = pd.period_range(grouped.index[0], grouped.index[-1])
                if len(eligible) * 3 < len(periods) * 2:
                    continue
                chart = grouped.reindex(periods, fill_value=0)
            change = abs(visible["mean"].iloc[-1] - visible["mean"].iloc[0])
            score = change / spread
            if score < 0.5 or (kind in best and score <= best[kind][0]):
                continue
            rows = [
                finding_row(
                    str(label).split("/", 1)[0] if kind == "time" else label, mean, n, scale
                )
                if n >= FINDING_MIN_ROWS
                else {"group": str(label).split("/", 1)[0], "value": None, "count": int(n)}
                for label, (mean, n) in chart.iterrows()
            ]
            shown = [row for row in rows if row["value"] is not None]
            if shown[0]["value"] == shown[-1]["value"]:
                continue
            best[kind] = (
                score,
                {
                    "id": kind,
                    "measure": measure,
                    "dimension": name,
                    "interval": interval,
                    "rows": rows,
                    "start": shown[0],
                    "end": shown[-1],
                    "direction": "higher" if shown[-1]["value"] > shown[0]["value"] else "lower",
                    "used_rows": sum(row["count"] for row in shown),
                    "source_rows": len(frame),
                    "minimum_per_group": FINDING_MIN_ROWS,
                },
            )
    return [best[kind][1] for kind in ("group", "time") if kind in best]


def overview_profile(dataset: Dataset):
    """User-authorised automatic, read-only statistics over every source row.

    This ephemeral overview never creates a saved analysis or changes v1 records.
    Identifier/label inferences are visible, overridable defaults for exploration.
    """
    columns = []
    for column in dataset.profile.columns:
        values = dataset.frame[column.name]
        role = column_role(column.name, column.kind)
        item = {
            **column.model_dump(),
            "role": role,
            "distinct": int(values.nunique()),
            "valid": int(values.notna().sum()),
        }
        if role == "measurement":
            item.update(numeric_overview(values))
        elif column.kind == "date" and item["valid"]:
            item.update(
                start=values.min().strftime("%Y-%m-%d"), end=values.max().strftime("%Y-%m-%d")
            )
        elif role != "identifier":
            item["categories"] = [
                {"group": None if pd.isna(value) else str(value), "value": int(count)}
                for value, count in values.value_counts(dropna=False).head(6).items()
            ]
        columns.append(item)
    measure = next((c["name"] for c in columns if c["role"] == "measurement"), None)
    groups = [
        c
        for c in columns
        if c["role"] in {"category", "label"}
        and 1 < c["distinct"] <= 20
        and c["distinct"] < dataset.profile.rows
    ]
    groups.sort(key=lambda c: not c["name"].startswith("Source file"))
    group = groups[0]["name"] if groups else None
    plan = AnalysisPlan(
        schema_version="1",
        dataset_id=dataset.profile.dataset_id,
        filters=[],
        metric="mean" if measure else "count_rows",
        measure=measure,
        group_by=group,
        chart="bar" if group else "table",
    )
    try:
        with np.errstate(over="ignore", invalid="ignore"):
            result = execute(dataset, plan)
        rows = json_records(result.table)
        warning = None
    except PlanError as exc:
        rows, warning = [], str(exc)
    return {
        "version": "overview-v1",
        "columns": columns,
        "duplicate_rows": int(dataset.frame.duplicated().sum()),
        "default_plan": plan.model_dump(),
        "default_rows": rows,
        "warning": warning,
        "findings": overview_findings(dataset, columns),
    }


def json_records(frame):
    # Native floats retain their exact identity, including adjacent numeric groups.
    # This read-only view does not change the historical v1 result CSV format.
    def scalar(value):
        if pd.isna(value):
            return None
        if hasattr(value, "isoformat"):
            return value.isoformat()
        return value.item() if isinstance(value, np.generic) else value

    return [
        {name: scalar(value) for name, value in row.items()}
        for row in frame.to_dict(orient="records")
    ]


def explore_overview(dataset: Dataset, plan: AnalysisPlan, compare_measure=None):
    """Execute an explicit interactive view without publishing a saved bundle."""
    frame = selected_frame(dataset, plan)
    result = execute(dataset, plan)
    summary = numeric_overview(frame[plan.measure]) if plan.measure else None
    comparison = None
    if compare_measure:
        if plan.metric == "count_rows":
            raise PlanError("Choose an average or total to compare number columns.")
        other = plan.model_copy(update={"measure": compare_measure})
        compared = execute(dataset, other)
        comparison = {
            "measure": compare_measure,
            "rows": json_records(compared.table),
            "warnings": compared.warnings,
        }
    return {
        "rows": json_records(result.table),
        "matched_rows": len(frame),
        "source_rows": dataset.profile.rows,
        "summary": summary,
        "warnings": result.warnings,
        "comparison": comparison,
        "sample": json_records(frame.head(100)),
        "plan": plan.model_dump(),
    }


def describe_plan(plan: AnalysisPlan) -> str:
    metric = {"mean": "Mean", "sum": "Sum", "count_rows": "Row count"}[plan.metric]
    target = f" of {plan.measure}" if plan.measure else ""
    grouping = f", grouped by {plan.group_by}" if plan.group_by else ", across all matching rows"
    symbols = {"eq": "=", "gte": "≥", "lt": "<"}
    filters = " AND ".join(f"{f.column} {symbols[f.operator]} {f.value}" for f in plan.filters)
    return f"{metric}{target}{grouping}. Filters: {filters or 'none'}."


def execute(dataset: Dataset, plan: AnalysisPlan) -> Execution:
    validate_plan(dataset, plan)
    frame = dataset.frame.copy()
    for condition in plan.filters:
        series = frame[condition.column]
        value = filter_value(dataset, condition)
        if condition.operator == "eq":
            keep = series.eq(value)
        elif condition.operator == "gte":
            keep = series.ge(value)
        else:
            keep = series.lt(value)
        frame = frame.loc[keep.fillna(False)]
    warnings = []
    records = []
    if frame.empty:
        warnings.append("No rows matched the filters; no statistic was calculated.")
    groups = (
        frame.groupby(plan.group_by, dropna=False, sort=True) if plan.group_by else [(None, frame)]
    )
    if not frame.empty:
        for key, group in groups:
            if plan.metric == "count_rows":
                value = len(group)
                valid = len(group)
            else:
                values = group[plan.measure]
                valid = int(values.notna().sum())
                value = values.mean() if plan.metric == "mean" else values.sum(min_count=1)
                if valid < len(group):
                    warnings.append("Missing measurements were excluded; inspect valid_count.")
                if valid == 0:
                    warnings.append(
                        "At least one group has no valid measurements; its value is blank."
                    )
            if pd.notna(value) and not np.isfinite(float(value)):
                raise PlanError("The calculation overflowed. Reduce the numeric range.")
            record = {"value": value, "row_count": len(group), "valid_count": valid}
            if plan.group_by:
                record = {"group": key, **record}
            records.append(record)
    columns = (["group"] if plan.group_by else []) + ["value", "row_count", "valid_count"]
    return Execution(
        table=pd.DataFrame(records, columns=columns),
        rows_before=len(dataset.frame),
        rows_after_filter=len(frame),
        warnings=list(dict.fromkeys(warnings)),
    )


def result_bytes(table: pd.DataFrame) -> bytes:
    return table.to_csv(index=False, lineterminator="\n", float_format="%.15g").encode("utf-8")


def plan_changes(before: AnalysisPlan, after: AnalysisPlan) -> list[PlanChange]:
    """Describe exact setting changes without executing either plan."""
    changes = []
    labels = {
        "dataset_id": "Source",
        "metric": "Statistic",
        "measure": "Measurement",
        "group_by": "Grouping",
        "chart": "View",
    }
    for field, label in labels.items():
        old, new = getattr(before, field), getattr(after, field)
        if old != new:
            changes.append(
                PlanChange(setting=label, before=str(old or "None"), after=str(new or "None"))
            )
    symbols = {"eq": "=", "gte": "≥", "lt": "<"}
    for index in range(max(len(before.filters), len(after.filters))):
        old = before.filters[index] if index < len(before.filters) else None
        new = after.filters[index] if index < len(after.filters) else None
        if old != new:

            def label(condition):
                if condition is None:
                    return "Not present"
                return f"{condition.column} {symbols[condition.operator]} {condition.value}"

            changes.append(
                PlanChange(setting=f"Filter {index + 1}", before=label(old), after=label(new))
            )
    return changes


@dataclass
class Comparison:
    changes: list[PlanChange]
    differences: pd.DataFrame | None
    explanation: str


def compare_results(
    left_plan: AnalysisPlan,
    right_plan: AnalysisPlan,
    left: pd.DataFrame,
    right: pd.DataFrame,
) -> Comparison:
    """Compare saved outputs; never execute a new analysis or infer units."""
    if left_plan.dataset_id != right_plan.dataset_id:
        raise PlanError(
            "Direct comparison requires the same source bytes. "
            "Select two runs from the same dataset."
        )
    changes = plan_changes(left_plan, right_plan)
    if (left_plan.metric, left_plan.measure, left_plan.group_by) != (
        right_plan.metric,
        right_plan.measure,
        right_plan.group_by,
    ):
        return Comparison(
            changes,
            None,
            "Numeric differences are unavailable: statistic, measurement and grouping must match.",
        )
    # The identical source column has identical unit semantics. No external unit is inferred.
    a, b = left.copy(), right.copy()
    if not left_plan.group_by:
        a.insert(0, "group", "All matching rows")
        b.insert(0, "group", "All matching rows")
    joined = a.merge(b, on="group", how="outer", suffixes=("_A", "_B"), indicator=True)
    with np.errstate(over="ignore", invalid="ignore"):
        joined["difference_B_minus_A"] = joined["value_B"] - joined["value_A"]
    if not all(math.isfinite(float(v)) for v in joined["difference_B_minus_A"].dropna()):
        return Comparison(
            changes,
            None,
            "Numeric differences exceed the finite numeric range. "
            "Inspect the original saved values instead.",
        )
    joined["availability"] = joined.pop("_merge").map(
        {"left_only": "Only in A", "right_only": "Only in B", "both": "Both runs"}
    )
    joined["group"] = joined["group"].astype("string")
    unit = (
        "rows"
        if left_plan.metric == "count_rows"
        else "the unchanged source measurement units (not separately recorded)"
    )
    return Comparison(
        changes,
        joined,
        f"Differences are B − A in {unit}. "
        "Missing results stay blank; no percentage change is inferred.",
    )
