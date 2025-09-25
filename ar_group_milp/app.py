import io
from pathlib import Path

import pandas as pd
import streamlit as st

from model import build_model, solve_model


st.set_page_config(page_title="Team Selection MILP (Harsh/Soft)", layout="wide")
st.title("Harsh/Soft Selection with Team Capacities")

# Dark theme and hover/highlight styles
st.markdown(
    """
    <style>
    :root {
      --bg: #0f172a;         /* slate-900 */
      --panel: #111827;      /* gray-900 */
      --text: #e5e7eb;       /* gray-200 */
      --hover: #1f2937;      /* gray-800 */
      --blue-dark: #1e3a8a;  /* blue-900 */
      --gray-dark: #374151;  /* gray-700 */
    }
    [data-testid="stAppViewContainer"] { background: var(--bg); color: var(--text); }
    [data-testid="stSidebar"] { background: var(--panel); color: var(--text); }
    .stMarkdown, .stText, .stDataFrame, .stSelectbox, .stNumberInput, label, span, p, h1, h2, h3, h4, h5 {
      color: var(--text) !important;
    }
    .table-hover tbody tr:hover { background-color: var(--hover) !important; }
    [data-testid="stMetricValue"], [data-testid="stMetricDelta"], [data-testid="stMetricLabel"] { color: var(--text) !important; }
    </style>
    """,
    unsafe_allow_html=True,
)


def load_default_data() -> pd.DataFrame:
    here = Path(__file__).resolve().parent
    path = here / "data" / "sample_invoices.csv"
    return pd.read_csv(path)


with st.sidebar:
    st.header("Inputs")
    uploaded = st.file_uploader(
        "Upload CSV with columns: invoice_id, money, response_days, team_name",
        type=["csv"],
    )
    time_limit_sec = st.number_input(
        "Time limit (seconds)",
        min_value=0,
        max_value=3600,
        value=0,
        step=5,
        help="Optional solver time limit."
    )
    run_opt = st.button("Run optimization")


# Load data
if uploaded is not None:
    try:
        df = pd.read_csv(uploaded)
    except Exception as e:
        st.error(f"Failed to read CSV: {e}")
        st.stop()
else:
    df = load_default_data()

st.subheader("Invoice Data Preview")
preview_style = (
    df.style
    .set_table_attributes('class="table-hover"')
    .set_table_styles([
        {"selector": "th", "props": [("color", "var(--text)"), ("background-color", "var(--panel)")]},
        {"selector": "td", "props": [("color", "var(--text)")]},
    ])
)
st.write(preview_style)

# Per-team forget_time editor
st.subheader("Per-team settings")
teams = sorted(df["team_name"].astype(str).unique().tolist()) if not df.empty else []
ft_default = pd.DataFrame({
    "team_name": teams,
    "forget_time": [0.0] * len(teams),
    "cap_harsh": [1] * len(teams),
    "cap_soft": [1] * len(teams),
})
team_settings_df = st.data_editor(
    ft_default,
    use_container_width=True,
    num_rows="fixed",
    column_config={
        "forget_time": st.column_config.NumberColumn(help="Urgency window (days) for this team"),
        "cap_harsh": st.column_config.NumberColumn(help="Max harsh requests this team can handle"),
        "cap_soft": st.column_config.NumberColumn(help="Max soft requests this team can handle"),
    },
)


if run_opt:
    # Build mapping from editor
    try:
        ft_map = dict(zip(team_settings_df["team_name"].astype(str), team_settings_df["forget_time"].astype(float)))
    except Exception:
        ft_map = {}
    try:
        cap_harsh_map = dict(zip(team_settings_df["team_name"].astype(str), team_settings_df["cap_harsh"].astype(int)))
    except Exception:
        cap_harsh_map = {}
    try:
        cap_soft_map = dict(zip(team_settings_df["team_name"].astype(str), team_settings_df["cap_soft"].astype(int)))
    except Exception:
        cap_soft_map = {}

    with st.spinner("Building model..."):
        try:
            model, meta = build_model(
                df,
                params={
                    "forget_time_by_team": ft_map,
                    "cap_harsh_by_team": cap_harsh_map,
                    "cap_soft_by_team": cap_soft_map,
                },
            )
        except Exception as e:
            st.error(f"Failed to build model: {e}")
            st.stop()

    with st.spinner("Solving MILP..."):
        result = solve_model(model, time_limit_sec=int(time_limit_sec) if time_limit_sec else None)

    if result.get("status") in ("no_solver", "solve_error"):
        st.error(result.get("message", "Solver failure"))
        st.stop()

    st.success("Optimization completed")
    obj_value = result.get("obj_value")
    selected_df: pd.DataFrame = result["selected_df"]

    # KPIs
    st.subheader("KPI Summary")
    teams = selected_df["team_name"].nunique()
    selected = int(selected_df["selected"].sum())
    kpi_cols = st.columns(5)
    kpi_cols[0].metric(label="Objective (sum scores)", value=f"{obj_value:.4f}" if obj_value is not None else "—")
    kpi_cols[1].metric(label="Teams", value=str(teams))
    kpi_cols[2].metric(label="Selected", value=str(selected))
    kpi_cols[3].metric(label="Harsh", value=str(int(result.get("selected_harsh", 0))))
    kpi_cols[4].metric(label="Soft", value=str(int(result.get("selected_soft", 0))))

    st.subheader("Selected Invoices")
    sel_only = selected_df[selected_df["selected"]].reset_index(drop=True)
    # Neutral styling on dark background
    styled_sel = (
        sel_only.style
        .set_table_attributes('class="table-hover"')
        .set_table_styles([
            {"selector": "th", "props": [("color", "var(--text)"), ("background-color", "var(--panel)")]},
            {"selector": "td", "props": [("color", "var(--text)")]},
        ])
        .format({"score": "{:.4f}"})
    )
    st.write(styled_sel)

    st.subheader("All Invoices with Scores and Action")
    styled_all = (
        selected_df.style
        .set_table_attributes('class="table-hover"')
        .set_table_styles([
            {"selector": "th", "props": [("color", "var(--text)"), ("background-color", "var(--panel)")]},
            {"selector": "td", "props": [("color", "var(--text)")]},
        ])
        .format({"score": "{:.4f}"})
    )
    st.write(styled_all)

    # Download plan
    csv_buf = io.StringIO()
    selected_df.to_csv(csv_buf, index=False)
    st.download_button(
        label="Download selection.csv",
        data=csv_buf.getvalue(),
        file_name="selection.csv",
        mime="text/csv",
    )

    with st.expander("How it works"):
        st.markdown(
            "- Constraint: At most one action (harsh/soft) per invoice."
        )
        st.markdown("- Constraints per team:")
        st.markdown("  - Σ harsh ≤ cap_harsh (from the table above)")
        st.markdown("  - Σ soft ≤ cap_soft (from the table above)")
        st.markdown("- Priority: We first maximize the total score of harsh actions; keeping that optimal, we then maximize the total score of soft actions. This ensures highest-scoring items go to harsh first, then soft fills remaining capacity.")
        st.markdown(
            "- Objective: maximize sum over invoices of (money/response_days) multiplied by (1 + urgency)."
        )
        st.markdown(
            "- Urgency: per-team forget_time (days) entered above; if an invoice's response_days ≤ its team's forget_time, its score is boosted proportionally; otherwise no boost."
        )
        st.caption("Harsh and Soft currently have the same score; constraints decide which one gets chosen.")

    with st.expander("Solver status"):
        st.write({k: result.get(k) for k in ["status", "termination", "obj_value"]})
