"""Streamlit orchestration; providers plan and core services execute."""

import os
import uuid
from pathlib import Path

import streamlit as st

from data_explorer.contracts import PlannerInfo
from data_explorer.engine import describe_plan
from data_explorer.errors import ExplorerError
from data_explorer.planners.demo import EXAMPLES
from data_explorer.planners.registry import create_planner, planner_options
from data_explorer.service import AnalysisService, prepare
from data_explorer.storage import FileRunStore
from data_explorer.ui.actions import choose_example, use_starter
from data_explorer.ui.components import render_comparison, render_run
from data_explorer.ui.editor import (
    clear_pending,
    default_plan,
    edit_plan,
    install_draft,
    render_changes,
    reset_draft,
    restore_contracts_after_reload,
)
from data_explorer.ui.sidebar import render_sidebar
from data_explorer.ui.style import apply_style
from data_explorer.ui.suggestions import starting_questions
from data_explorer.workspace import storage_root


def render_question(dataset):
    for key, value in st.session_state.get("question_controls", {}).items():
        st.session_state.setdefault(key, value)
    with st.container(border=True, key="question_panel"):
        st.markdown("### 1 · Your question")
        st.session_state.setdefault("question", EXAMPLES[0])
        st.text_area(
            "Your question",
            key="question",
            max_chars=2000,
            on_change=clear_pending,
            height=110,
        )
        mode = st.radio(
            "Create an analysis",
            ["Ask a question", "Choose settings"],
            key="mode",
            horizontal=True,
            on_change=reset_draft,
        )
        with st.expander("Dataset-aware starting questions"):
            st.caption("Explicit templates using your columns. These make no model call.")
            for i, item in enumerate(starting_questions(dataset)):
                st.button(
                    item.question,
                    key=f"starter_{i}",
                    on_click=use_starter,
                    args=(item,),
                    width="stretch",
                )
        if mode == "Ask a question":
            options = {option.key: option for option in planner_options()}
            with st.expander("Planner & advanced configuration"):
                provider = st.selectbox(
                    "Planner",
                    list(options),
                    key="provider",
                    format_func=lambda key: options[key].label,
                    on_change=reset_draft,
                )
                st.caption(options[provider].notice)
                if provider == "demo":
                    st.selectbox(
                        "Example questions",
                        EXAMPLES,
                        key="example",
                        on_change=choose_example,
                    )
                elif provider == "course_gateway":
                    st.caption(
                        "Set COMP3110_MODEL_BASE_URL, COMP3110_API_KEY and optionally "
                        "COMP3110_MODEL_NAME before starting the app. "
                        "Restart after changing configuration."
                    )
                else:
                    st.caption(
                        "Configure OPENAI_API_KEY and DATA_EXPLORER_MODEL "
                        "in the local .env, then restart."
                    )
            st.caption(options[provider].notice)
            if st.button("Prepare preview", type="primary", key="preview", width="stretch"):
                reset_draft()
                try:
                    planner = create_planner(provider)
                    with st.spinner("Preparing a proposed method…"):
                        decision = planner.propose(st.session_state["question"], dataset.profile)
                    if decision.status == "ready":
                        install_draft(decision.plan, planner.info)
                        st.session_state["pending"] = prepare(
                            dataset,
                            decision.plan,
                            st.session_state["question"],
                            planner.info,
                        )
                    else:
                        st.info(decision.message)
                except ExplorerError as exc:
                    st.error(str(exc))
    st.session_state["question_controls"] = {
        key: st.session_state[key]
        for key in ("question", "mode", "provider", "example")
        if key in st.session_state
    }
    return mode


def render_editor(dataset, service, mode):
    if mode == "Choose settings" and "draft" not in st.session_state:
        install_draft(default_plan(dataset), PlannerInfo(provider="manual", model="none"))
    if "draft" not in st.session_state:
        return
    with st.container(border=True, key="method_panel"):
        st.markdown("### 2 · Review the method")
        if "duplicate_of" in st.session_state:
            st.caption(f"Draft from {st.session_state['duplicate_of'][:8]} · original preserved")
        plan = edit_plan(dataset)
        changes = render_changes(plan)
        st.write(describe_plan(plan))
        st.caption(
            "Mean/sum exclude missing measurements; all-missing groups stay blank. "
            "Missing grouping keys are retained. Filters combine with AND."
        )
        pending = st.session_state.get("pending")
        if pending is not None and (
            pending.plan != plan or pending.request != st.session_state["question"]
        ):
            clear_pending()
            pending = None
        if pending is None:
            st.info("Review these settings, then prepare a fresh preview before confirming.")
            label = "Prepare preview" if mode == "Choose settings" else "Update preview"
            key = "preview" if mode == "Choose settings" else "refresh_preview"
            if st.button(label, type="primary", key=key, width="stretch"):
                try:
                    info = st.session_state["draft_planner"]
                    if changes and info.provider not in ("manual", "template"):
                        info = PlannerInfo(
                            provider=f"user-edited:{info.provider}",
                            model=info.model,
                        )
                    st.session_state["pending"] = prepare(
                        dataset,
                        plan,
                        st.session_state["question"],
                        info,
                    )
                    st.rerun()
                except ExplorerError as exc:
                    st.error(str(exc))
        else:
            st.success("Preview ready · confirm the settings shown above.")
            with st.expander("Advanced · exact proposed settings"):
                st.json(pending.plan.model_dump())
            if st.button("Confirm and run", type="primary", key="confirm", width="stretch"):
                try:
                    with st.spinner("Calculating and saving the confirmed analysis…"):
                        record = service.confirm(dataset, pending)
                    st.session_state["current_run"] = record.run_id
                    clear_pending()
                    st.session_state["notice"] = (
                        "Analysis saved. Its source, settings and result are ready to replay."
                    )
                    st.rerun()
                except ExplorerError as exc:
                    st.error(str(exc))


def main() -> None:
    st.set_page_config(
        page_title="Data Explorer · Research workspace",
        page_icon="◈",
        layout="wide",
    )
    restore_contracts_after_reload()
    apply_style()
    st.html('<p class="workspace-eyebrow">COMP3110 / RESEARCH WORKSPACE</p>')
    st.title("AI-Assisted Data Explorer")
    st.html(
        '<p class="workspace-subtitle">Ask a question. Review the method. Keep the evidence.</p>'
    )
    storage_mode = os.getenv("DATA_EXPLORER_STORAGE_MODE", "local")
    st.session_state.setdefault("_storage_session_id", uuid.uuid4().hex)
    try:
        root = storage_root(
            Path(os.getenv("DATA_EXPLORER_DATA_DIR", ".local-data")),
            storage_mode,
            st.session_state["_storage_session_id"],
        )
    except ExplorerError as exc:
        st.error(str(exc))
        st.stop()
    service = AnalysisService(FileRunStore(root))
    dataset = render_sidebar(service, storage_mode)
    page = st.radio("View", ["Workspace", "Compare analyses"], horizontal=True, key="page")
    if "notice" in st.session_state:
        st.success(st.session_state.pop("notice"))
    if "error_notice" in st.session_state:
        st.error(st.session_state.pop("error_notice"))
    if page == "Compare analyses":
        try:
            render_comparison(service)
        except ExplorerError as exc:
            st.error(str(exc))
        return
    if dataset is None:
        st.info(
            "Choose a CSV in the sidebar to begin. You can also open or compare saved analyses."
        )
        if st.session_state.get("current_run"):
            try:
                render_run(service.store, st.session_state["current_run"], "current")
            except ExplorerError as exc:
                st.error(str(exc))
        return
    controls, results = st.columns([1, 1.65], gap="large")
    with controls:
        mode = render_question(dataset)
        render_editor(dataset, service, mode)
    with results:
        with st.container(border=True, key="result_panel"):
            run_id = st.session_state.get("current_run")
            if run_id:
                try:
                    if st.session_state.get("draft") != service.store.plan(run_id):
                        st.info(
                            "Showing the saved result. Draft edits take effect after confirmation."
                        )
                    render_run(service.store, run_id, "current")
                except ExplorerError as exc:
                    st.error(str(exc))
            else:
                st.markdown("### Your results workspace")
                st.write(
                    "Your chart, results and processing history appear here after confirmation."
                )
                st.info(
                    "Start with a question or a dataset-aware template, "
                    "review its method, then confirm and run."
                )
                st.caption("Nothing is calculated or saved while you edit a preview.")
                st.markdown("#### A look at your source")
                st.dataframe(dataset.frame.head(8), hide_index=True, width="stretch")
        with st.expander("Explore source data"):
            st.dataframe(dataset.frame.head(100), hide_index=True, width="stretch")
            st.caption("First 100 source rows. Full input is preserved in every confirmed run.")
