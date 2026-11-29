"""Small visual layer; standard Streamlit controls remain accessible."""

import streamlit as st


def apply_style() -> None:
    st.html("""
    <style>
    .stApp { background: #f5f7f7; }
    .block-container { padding-top: 2rem; padding-bottom: 3rem; max-width: 1600px; }
    h1 { font-size: 2.6rem !important; letter-spacing: -0.055em; font-weight: 700 !important; }
    h2, h3 { letter-spacing: -0.025em; }
    [data-testid="stSidebar"] { background: #edf2f1; border-right: 1px solid #dce5e2; }
    [data-testid="stVerticalBlockBorderWrapper"] > div { border-radius: 14px; }
    .st-key-question_panel, .st-key-method_panel, .st-key-result_panel,
    .st-key-comparison_settings, .st-key-comparison_difference,
    .st-key-compare_left, .st-key-compare_right { background: white; border-radius:14px; }
    [data-testid="stMetricValue"] { font-size: 1.6rem; }
    .stButton > button { border-radius: 8px; }
    .workspace-eyebrow { color:#0b766e; font-size: .75rem; font-weight:700;
        letter-spacing:.14em; margin:0 0 .35rem; }
    .workspace-subtitle { color:#59706c; margin-top:-.35rem; margin-bottom:1.6rem; }
    .history-step { background:#fff; border:1px solid #dce5e2; border-top:3px solid #16877c;
        padding:16px; border-radius:10px; min-height:160px; overflow-wrap:anywhere; }
    .history-step small { color:#59706c; font-size:.75rem; }
    .history-step strong { display:block; font-size:1.15rem; margin:9px 0; color:#173e38; }
    .history-step p { color:#59706c; font-size:.8rem; line-height:1.5; margin:0; }
    </style>
    """)
