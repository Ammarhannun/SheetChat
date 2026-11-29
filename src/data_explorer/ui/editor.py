"""Review controls build contracts only; calculations remain in the core."""

import streamlit as st

from data_explorer.contracts import AnalysisPlan, Filter, PlannerInfo, PreparedAnalysis
from data_explorer.data import Dataset
from data_explorer.engine import plan_changes

METRICS = {"mean": "Mean", "sum": "Sum", "count_rows": "Count rows"}
OPERATORS = {"eq": "Equals", "gte": "At least / on or after", "lt": "Less than / before"}
EDITOR_KEYS = ("metric", "measure", "grouping", "chart", "filter_count")


def clear_pending() -> None:
    st.session_state.pop("pending", None)


def reset_draft() -> None:
    clear_pending()
    for key in list(st.session_state):
        if key in (*EDITOR_KEYS, "draft", "original_plan", "draft_planner", "duplicate_of"):
            st.session_state.pop(key, None)
        elif key.startswith("filter_"):
            st.session_state.pop(key, None)


def install_draft(plan: AnalysisPlan, planner: PlannerInfo) -> None:
    reset_draft()
    st.session_state["draft"] = plan.model_copy(deep=True)
    st.session_state["original_plan"] = plan.model_copy(deep=True)
    st.session_state["draft_planner"] = planner.model_copy(deep=True)
    st.session_state.update(
        metric=plan.metric,
        measure=plan.measure,
        grouping=plan.group_by,
        chart=plan.chart,
        filter_count=len(plan.filters),
    )
    for i, condition in enumerate(plan.filters):
        st.session_state[f"filter_column_{i}"] = condition.column
        st.session_state[f"filter_op_{i}"] = condition.operator
        st.session_state[f"filter_value_{i}"] = condition.value


def default_plan(dataset: Dataset) -> AnalysisPlan:
    numeric = [c.name for c in dataset.profile.columns if c.kind == "number"]
    return AnalysisPlan(
        schema_version="1",
        dataset_id=dataset.profile.dataset_id,
        filters=[],
        group_by=None,
        metric="mean" if numeric else "count_rows",
        measure=numeric[0] if numeric else None,
        chart="bar",
    )


def edit_plan(dataset: Dataset) -> AnalysisPlan:
    # Streamlit drops hidden widget values when switching pages. Restore the current draft.
    draft = st.session_state["draft"]
    for key, value in {
        "metric": draft.metric,
        "measure": draft.measure,
        "grouping": draft.group_by,
        "chart": draft.chart,
        "filter_count": len(draft.filters),
    }.items():
        st.session_state.setdefault(key, value)
    for i, condition in enumerate(draft.filters):
        st.session_state.setdefault(f"filter_column_{i}", condition.column)
        st.session_state.setdefault(f"filter_op_{i}", condition.operator)
        st.session_state.setdefault(f"filter_value_{i}", condition.value)
    names = [c.name for c in dataset.profile.columns]
    numeric = [c.name for c in dataset.profile.columns if c.kind == "number"]
    first, second = st.columns(2)
    metric = first.selectbox(
        "Statistic",
        list(METRICS) if numeric else ["count_rows"],
        key="metric",
        format_func=METRICS.get,
        on_change=clear_pending,
    )
    if metric == "count_rows":
        measure = None
        second.caption("Counts every matching row.")
    else:
        if st.session_state.get("measure") not in numeric:
            st.session_state["measure"] = numeric[0]
        measure = second.selectbox(
            "Measurement",
            numeric,
            key="measure",
            on_change=clear_pending,
        )
    first, second = st.columns(2)
    grouping = first.selectbox(
        "Group by",
        [None, *names],
        key="grouping",
        on_change=clear_pending,
        format_func=lambda value: value or "All matching rows",
    )
    chart = second.selectbox(
        "Result view",
        ["bar", "table"],
        key="chart",
        on_change=clear_pending,
        format_func=lambda value: "Bar chart" if value == "bar" else "Table",
    )
    st.number_input(
        "Number of filters",
        min_value=0,
        max_value=10,
        step=1,
        key="filter_count",
        on_change=clear_pending,
    )
    conditions = []
    for i in range(int(st.session_state["filter_count"])):
        with st.container(border=True, key=f"filter_panel_{i}"):
            st.caption(f"FILTER {i + 1} · all conditions must match")
            column = st.selectbox(
                f"Column {i + 1}",
                names,
                key=f"filter_column_{i}",
                on_change=clear_pending,
            )
            kind = next(c.kind for c in dataset.profile.columns if c.name == column)
            operators = ["eq"] if kind == "text" else list(OPERATORS)
            if st.session_state.get(f"filter_op_{i}") not in operators:
                st.session_state[f"filter_op_{i}"] = "eq"
            operator = st.selectbox(
                f"Comparison {i + 1}",
                operators,
                key=f"filter_op_{i}",
                format_func=OPERATORS.get,
                on_change=clear_pending,
            )
            value = st.text_input(
                f"Value {i + 1}",
                key=f"filter_value_{i}",
                on_change=clear_pending,
                help="Use YYYY-MM-DD for dates; range ends are exclusive.",
            )
            conditions.append(Filter(column=column, operator=operator, value=value))
    plan = AnalysisPlan(
        schema_version="1",
        dataset_id=dataset.profile.dataset_id,
        filters=conditions,
        group_by=grouping,
        metric=metric,
        measure=measure,
        chart=chart,
    )
    st.session_state["draft"] = plan
    return plan


def render_changes(plan: AnalysisPlan) -> list:
    changes = plan_changes(st.session_state["original_plan"], plan)
    if changes:
        st.caption("CHANGES FROM THE ORIGINAL PLAN")
        for change in changes:
            st.write(f"**{change.setting}:** {change.before} → {change.after}")
    return changes


def restore_contracts_after_reload() -> None:
    """Streamlit can retain instances from before a Python module reload."""
    contracts = {
        "draft": AnalysisPlan,
        "original_plan": AnalysisPlan,
        "draft_planner": PlannerInfo,
        "pending": PreparedAnalysis,
    }
    changed = False
    for key, contract in contracts.items():
        value = st.session_state.get(key)
        if value is not None and not isinstance(value, contract):
            st.session_state[key] = contract.model_validate(value.model_dump())
            changed = True
    if changed:
        clear_pending()
        st.session_state["notice"] = (
            "Application refreshed. Your draft is preserved; prepare a new preview to confirm."
        )
