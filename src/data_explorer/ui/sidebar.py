from pathlib import Path

import streamlit as st

from data_explorer.data import load_csv
from data_explorer.errors import ExplorerError
from data_explorer.samples import SAMPLE_CSV
from data_explorer.ui.actions import duplicate_run, open_run, replay_run, source_changed

PUBLIC_DATA = (
    Path(__file__).resolve().parents[3] / ".local-data/datasets/beijing-september-2016.csv"
)


def render_sidebar(service, storage_mode):
    dataset = None
    with st.sidebar:
        st.markdown("### ◈ Data Explorer")
        st.caption("YOUR RESEARCH WORKSPACE")
        st.divider()
        st.markdown("#### Dataset")
        sources = ["Example dataset", "Upload CSV"]
        if PUBLIC_DATA.is_file():
            sources.append("Prepared public dataset")
        if "saved_source" in st.session_state:
            sources.append("Saved source")
        source = st.radio("Data source", sources, key="source", on_change=source_changed)
        raw = None
        if source == "Upload CSV":
            upload = st.file_uploader(
                "Choose a CSV",
                type=["csv"],
                key="upload",
                on_change=source_changed,
            )
            if upload is not None:
                raw, name = upload.getvalue(), upload.name
        elif source == "Prepared public dataset":
            raw, name = PUBLIC_DATA.read_bytes(), PUBLIC_DATA.name
            st.caption("UCI Beijing air quality · September 2016 · 2 stations. PM2.5 in µg/m³.")
        elif source == "Saved source":
            raw, name = st.session_state["saved_source"]
        else:
            raw, name = SAMPLE_CSV, "measurements.csv"
            st.caption("Synthetic example · fixed reference answers.")
        if raw is not None:
            try:
                dataset = load_csv(raw, name)
            except ExplorerError as exc:
                source_changed()
                st.error(str(exc))
        if dataset is not None:
            if st.session_state.get("dataset_id") != dataset.profile.dataset_id:
                source_changed()
                st.session_state["dataset_id"] = dataset.profile.dataset_id
            st.caption(dataset.profile.filename)
            a, b = st.columns(2)
            a.metric("Rows", f"{dataset.profile.rows:,}")
            b.metric("Columns", len(dataset.profile.columns))
            st.caption(
                f"{sum(c.missing for c in dataset.profile.columns):,} missing cells · "
                f"source {dataset.profile.dataset_id[:10]}"
            )
            with st.expander("Data profile"):
                st.dataframe([c.model_dump() for c in dataset.profile.columns], hide_index=True)
                st.caption(
                    "Blank cells are missing; mixed-type and zero-prefixed columns stay text."
                )
        st.divider()
        st.markdown("#### Saved analyses")
        runs = service.store.list_runs()
        if runs:
            by_id = {run.run_id: run for run in runs}
            selected = st.selectbox(
                "Saved run",
                list(by_id),
                key="history_selection",
                format_func=lambda value: f"{by_id[value].request[:48]} · {value[:8]}",
            )
            st.caption(f"{by_id[selected].created_at[:19]} UTC · {len(runs)} saved runs")
            st.button(
                "Open result",
                key="open_run",
                on_click=open_run,
                args=(selected,),
                width="stretch",
            )
            st.button(
                "Duplicate & edit",
                key="duplicate",
                on_click=duplicate_run,
                args=(service, selected),
                width="stretch",
            )
            st.button(
                "Replay saved analysis",
                key="replay",
                on_click=replay_run,
                args=(service, selected),
                width="stretch",
            )
        else:
            st.caption("Your confirmed analyses will appear here. Previews are never saved.")
        st.divider()
        st.caption(
            "Session history · export before leaving. New browser sessions start empty."
            if storage_mode == "session"
            else "Local workspace · saved on this device."
        )
    return dataset
