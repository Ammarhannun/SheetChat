"""Session transitions; all saved-run operations go through the service."""

import streamlit as st

from data_explorer.contracts import PlannerInfo
from data_explorer.errors import ExplorerError
from data_explorer.ui.editor import install_draft, reset_draft


def source_changed() -> None:
    reset_draft()
    st.session_state.pop("current_run", None)


def choose_example() -> None:
    st.session_state["question"] = st.session_state["example"]
    reset_draft()


def use_starter(item) -> None:
    st.session_state["question"] = item.question
    st.session_state["mode"] = "Choose settings"
    install_draft(item.plan, PlannerInfo(provider="template", model="none"))


def duplicate_run(service, run_id) -> None:
    try:
        source, prepared = service.reopen(run_id)
        st.session_state["saved_source"] = (source.raw, source.profile.filename)
        st.session_state["source"] = "Saved source"
        st.session_state["dataset_id"] = source.profile.dataset_id
        st.session_state["question"] = prepared.request
        st.session_state["mode"] = "Choose settings"
        st.session_state["page"] = "Workspace"
        install_draft(prepared.plan, prepared.planner)
        st.session_state["duplicate_of"] = run_id
        st.session_state["current_run"] = run_id
        st.session_state["notice"] = (
            "Independent draft opened. Edit, preview and confirm to save a new run."
        )
    except ExplorerError as exc:
        st.session_state["error_notice"] = str(exc)


def open_run(run_id) -> None:
    st.session_state["current_run"] = run_id
    st.session_state["page"] = "Workspace"


def replay_run(service, run_id) -> None:
    try:
        record = service.replay(run_id)
        st.session_state["current_run"] = record.run_id
        st.session_state["page"] = "Workspace"
        st.session_state["notice"] = "Replay verified: identical result bytes, with no model call."
    except ExplorerError as exc:
        st.session_state["error_notice"] = str(exc)
