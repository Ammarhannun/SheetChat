"""Readable recipes derived from verified execution artifacts, without model calls."""

import json

from data_explorer.contracts import AnalysisPlan, DatasetProfile, ProcessingStep, RunRecord


def quoted(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def render_recipe(record: RunRecord, plan: AnalysisPlan, profile: DatasetProfile) -> str:
    """Describe the recorded calculation; hashes are integrity checks, not signatures."""
    operators = {"eq": "equals", "gte": "is at least / on or after", "lt": "is before / less than"}
    lines = [
        "DATA EXPLORER ANALYSIS RECIPE",
        f"Run: {record.run_id}",
        f"Recorded at: {record.created_at}",
        "",
        f"Input: {quoted(record.source_filename)}",
        f"Source SHA-256: {record.source_sha256}",
        f"Parser: {profile.parser_version}; UTF-8 comma-separated CSV with a header.",
        "Blank fields are missing; literal NA/null text is retained as text.",
        "Numeric columns use finite floating-point values; ISO dates use YYYY-MM-DD.",
        "",
        "CALCULATION",
    ]
    if plan.filters:
        lines.append("Keep rows matching ALL of these conditions:")
        for condition in plan.filters:
            lines.append(
                f"  - {quoted(condition.column)} {operators[condition.operator]} "
                f"{quoted(condition.value)}"
            )
        lines.append("Rows missing a filtered value do not match that condition.")
    else:
        lines.append("Keep all input rows; no filters were applied.")
    if plan.group_by is None:
        lines.append("Use one group containing all matching rows.")
    else:
        lines.append(f"Group by {quoted(plan.group_by)}; retain missing grouping keys.")
        lines.append("Sort grouped output by the grouping key.")
    if plan.metric == "count_rows":
        lines.append("Count matching rows, including rows with missing measurements.")
    else:
        label = {"mean": "arithmetic mean", "sum": "sum"}[plan.metric]
        lines.append(f"Calculate the {label} of {quoted(plan.measure)} in each group.")
        lines.append("Exclude missing measurements; an all-missing group has a blank value.")
    lines.extend(
        [
            "An empty selection produces an empty result, not a calculated zero.",
            f"Rows in input: {record.rows_before}",
            f"Rows after filtering: {record.rows_after_filter}",
            "Result columns include row_count and valid_count for each result group.",
            f"Requested view: {plan.chart}; charts show at most 50 groups.",
            "",
            "OUTPUT AND REPLAY",
            "Output: result.csv (all result groups).",
            f"Output SHA-256: {record.result_sha256}",
            f"Plan SHA-256: {record.plan_sha256}",
            f"Profile SHA-256: {record.profile_sha256}",
            f"Planner: {quoted(record.planner.provider)} / {quoted(record.planner.model)}",
            f"Runtime: app {record.app_version}; Python {record.python_version}; "
            f"pandas {record.pandas_version}",
            "Replay reuses source.csv and plan.json without inference and compares result bytes.",
            "Reproduction applies to these saved inputs and a compatible runtime.",
            "File hashes detect changes against this manifest; the manifest is not signed.",
        ]
    )
    if record.replay_of:
        lines.append(f"Replay of run: {record.replay_of}")
    if record.warnings:
        lines.extend(["", "RECORDED WARNINGS"])
        lines.extend(f"  - {warning}" for warning in record.warnings)
    return "\n".join(lines) + "\n"


def processing_steps(
    record: RunRecord, plan: AnalysisPlan, result_groups: int
) -> list[ProcessingStep]:
    """Only recorded overall counts are available in v1 bundles."""
    return [
        ProcessingStep(
            title="01 · Source", value=f"{record.rows_before:,} rows", detail=record.source_filename
        ),
        ProcessingStep(
            title="02 · Filters",
            value=f"{record.rows_after_filter:,} rows kept",
            detail=(
                f"{len(plan.filters)} conditions combined with AND. "
                "Per-filter counts were not recorded."
            )
            if plan.filters
            else "No filters; all source rows retained.",
        ),
        ProcessingStep(
            title="03 · Calculation",
            value={"mean": "Mean", "sum": "Sum", "count_rows": "Row count"}[plan.metric],
            detail=(
                f"{plan.measure or 'All matching rows'} · grouped by {plan.group_by or 'all rows'}."
            ),
        ),
        ProcessingStep(
            title="04 · Result",
            value=f"{result_groups:,} result groups",
            detail="Per-group row_count and valid_count are saved with the result.",
        ),
    ]
