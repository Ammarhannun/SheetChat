"""Render verified artifacts. No inference or dataset execution occurs here."""

import math
from html import escape

import plotly.express as px
import streamlit as st

from data_explorer.engine import describe_plan
from data_explorer.provenance import processing_steps
from data_explorer.service import AnalysisService
from data_explorer.storage import FileRunStore


def render_run(
    store: FileRunStore,
    run_id: str,
    key: str,
    compact: bool = False,
    y_range: list[float] | None = None,
) -> None:
    record, files = store.load(run_id)
    plan = store.plan(run_id)
    table = store.result(run_id)
    st.subheader("Analysis result" if not compact else f"Run {run_id[:8]}")
    st.write(describe_plan(plan))
    st.caption(
        f"{record.source_filename} · {record.created_at[:19]} UTC · "
        f"{record.planner.provider} · {run_id[:8]}"
    )
    first, second, third = st.columns(3)
    first.metric("Included rows", f"{record.rows_after_filter:,}")
    second.metric("Source rows", f"{record.rows_before:,}")
    third.metric("Result groups", len(table))
    if record.replay_of:
        st.success(
            f"Verified replay of {record.replay_of[:8]} · identical result bytes · no model call"
        )
    for warning in record.warnings:
        st.warning(warning)
    if table.empty:
        st.info(
            "No rows matched. Duplicate this analysis and adjust its filters "
            "to explore a different selection."
        )
    elif plan.chart == "bar" and "group" in table:
        display = table.head(50).copy()
        display["group"] = display["group"].fillna("(missing group)").astype(str)
        chart = px.bar(
            display,
            x="group",
            y="value",
            text_auto=".4g",
            hover_data=["row_count", "valid_count"],
            labels={
                "group": plan.group_by or "Group",
                "value": f"{plan.metric} · {plan.measure or 'rows'}",
            },
            color_discrete_sequence=["#128779"],
        )
        chart.update_layout(
            margin=dict(l=10, r=20, t=35, b=10),
            height=310 if compact else 370,
            paper_bgcolor="white",
            plot_bgcolor="white",
            font=dict(color="#28443e"),
            showlegend=False,
        )
        chart.update_traces(textposition="outside", cliponaxis=False, width=0.48)
        chart.update_yaxes(rangemode="tozero", gridcolor="#edf2f0", zerolinecolor="#dce5e2")
        if y_range is not None:
            chart.update_yaxes(range=y_range)
        st.plotly_chart(chart, width="stretch", key=f"{key}_chart")
        if len(table) > 50:
            st.caption("Chart shows the first 50 groups; table and exports include every group.")
    st.dataframe(table, hide_index=True, width="stretch")
    st.caption(
        "row_count = matching rows · valid_count = measurements used. "
        "Mean/sum exclude missing measurements; row counts include every matching row."
    )
    if not compact:
        st.markdown("#### Processing history")
        steps = processing_steps(record, plan, len(table))
        for column, step in zip(st.columns(4), steps, strict=True):
            with column:
                st.html(
                    f'<div class="history-step"><small>{escape(step.title)}</small>'
                    f"<strong>{escape(step.value)}</strong><p>{escape(step.detail)}</p></div>"
                )
        st.caption(
            "Source → filters → calculation → result. Counts come from the saved execution. "
            "Missing filter values are excluded; missing grouping keys are retained."
        )
        first, second, third = st.columns(3)
        first.download_button(
            "Result CSV",
            files["result.csv"],
            f"result-{run_id[:8]}.csv",
            "text/csv",
            key=f"{key}_csv",
            width="stretch",
        )
        second.download_button(
            "Analysis recipe",
            store.recipe(run_id),
            f"recipe-{run_id[:8]}.txt",
            "text/plain",
            key=f"{key}_recipe",
            width="stretch",
        )
        third.download_button(
            "Complete bundle",
            store.export(run_id),
            f"analysis-{run_id[:8]}.zip",
            "application/zip",
            key=f"{key}_bundle",
            width="stretch",
        )
        st.caption(
            "Complete bundles include the original CSV, settings, results and execution record."
        )
        with st.expander("How this result was produced"):
            st.text(store.recipe(run_id))
        with st.expander("Advanced · exact settings and execution record"):
            st.json(plan.model_dump())
            st.json(record.model_dump())


def render_comparison(service: AnalysisService) -> None:
    st.subheader("Compare saved analyses")
    st.write("Inspect two confirmed runs, their settings and compatible result differences.")
    runs = service.store.list_runs()
    if len(runs) < 2:
        st.info(
            "Confirm two analyses from the same dataset to compare them here. "
            "Duplicate a saved plan to get started."
        )
        return
    by_id = {run.run_id: run for run in runs}

    def label(identifier):
        return (
            f"{by_id[identifier].created_at[:16]} UTC · "
            f"{by_id[identifier].request[:70]} · {identifier[:8]}"
        )

    a, b = st.columns(2)
    left = a.selectbox("Analysis A", list(by_id), index=1, format_func=label, key="compare_a")
    compatible_sources = [
        run.run_id
        for run in runs
        if run.source_sha256 == by_id[left].source_sha256 and run.run_id != left
    ]
    if not compatible_sources:
        st.info(
            "No second run has matching source bytes. Duplicate analysis A and confirm a revision."
        )
        return
    right = b.selectbox("Analysis B", compatible_sources, format_func=label, key="compare_b")
    comparison = service.compare(left, right)
    with st.container(border=True, key="comparison_settings"):
        st.markdown("#### Changed settings · A → B")
        if comparison.changes:
            st.dataframe(
                [
                    {"Setting": c.setting, "Analysis A": c.before, "Analysis B": c.after}
                    for c in comparison.changes
                ],
                hide_index=True,
                width="stretch",
            )
        else:
            st.info("Both runs use the same settings.")
        st.caption("Matching source verified by SHA-256. Original saved analyses remain unchanged.")
    y_range = None
    if comparison.differences is not None:
        # Shared display scale only; values are the already verified saved results.
        values = [
            float(value)
            for field in ("value_A", "value_B")
            for value in comparison.differences[field].dropna()
        ]
        if values:
            low, high = min(0.0, min(values)), max(0.0, max(values))
            padding = max(max(abs(high), abs(low)) * 0.15, 1e-9)
            bottom, top = (low - padding if low < 0 else 0), high + padding
            y_range = [
                bottom if math.isfinite(bottom) else low,
                top if math.isfinite(top) else high,
            ]
        st.caption("Compatible charts use the same vertical scale.")
    for col, identifier, key in zip(
        st.columns(2),
        (left, right),
        ("compare_left", "compare_right"),
        strict=True,
    ):
        with col, st.container(border=True, key=key):
            render_run(service.store, identifier, key, compact=True, y_range=y_range)
    with st.container(border=True, key="comparison_difference"):
        st.markdown("#### Numeric difference · B − A")
        st.info(comparison.explanation)
        if comparison.differences is not None:
            st.dataframe(comparison.differences, hide_index=True, width="stretch")
