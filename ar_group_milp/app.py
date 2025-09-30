import io
from pathlib import Path

import pandas as pd
import streamlit as st

from model import build_model, solve_model
from notify import send_requests_via_gas
from config import load_config
from templates import render_request
import zipfile
import base64
import streamlit.components.v1 as components
from datetime import datetime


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

    # Generate a single text file with all requests
    st.subheader("Generate All Requests Text")
    st.caption("Creates all_requests.txt with every filled request separated by (----------------)")
    cfg = load_config()
    
    def make_all_requests_text(df_all: pd.DataFrame, org: str) -> str:
        parts = []
        for _, row in df_all.iterrows():
            if not bool(row.get("selected", False)):
                continue
            action = str(row.get("action", "")).lower()
            if action not in ("harsh", "soft"):
                continue
            invoice_id = str(row.get("invoice_id", "")).strip()
            team_name = str(row.get("team_name", "")).strip()
            money = float(row.get("money", 0.0)) if row.get("money") is not None else None
            response_days = float(row.get("response_days", 0.0)) if row.get("response_days") is not None else None
            body = render_request(
                tone=action,
                team_name=team_name,
                invoice_id=invoice_id,
                org=org,
                money=money,
                response_days=response_days,
            )
            parts.append(body.strip())
        if not parts:
            return "(No selected requests)\n"
        sep = "\n(----------------)\n\n"
        return sep.join(parts) + "\n"

    org = cfg.get("ORG_NAME", "Operations")
    text_blob = make_all_requests_text(selected_df, org)
    st.download_button(
        label="Download all_requests.txt",
        data=text_blob,
        file_name="all_requests.txt",
        mime="text/plain",
    )
    def sanitize(s: str) -> str:
        return "".join(ch if ch.isalnum() or ch in ("-", "_", ".") else "_" for ch in (s or ""))

    def make_combined_zip(df_all: pd.DataFrame, org: str) -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            for _, row in df_all.iterrows():
                if not bool(row.get("selected", False)):
                    continue
                action = str(row.get("action", "")).lower()
                if action not in ("harsh", "soft"):
                    continue
                invoice_id = str(row.get("invoice_id", "")).strip()
                team_name = str(row.get("team_name", "")).strip()
                money = float(row.get("money", 0.0)) if row.get("money") is not None else None
                response_days = float(row.get("response_days", 0.0)) if row.get("response_days") is not None else None
                body = render_request(
                    tone=action,
                    team_name=team_name,
                    invoice_id=invoice_id,
                    org=org,
                    money=money,
                    response_days=response_days,
                )
                suffix = "Harsh" if action == "harsh" else "Soft"
                fname = f"{sanitize(invoice_id)}_{sanitize(team_name)}_{suffix}.txt"
                folder = "Harsh" if action == "harsh" else "Soft"
                arcname = f"{folder}/{fname}"
                zf.writestr(arcname, body)
        buf.seek(0)
        return buf.getvalue()

    if False and st.button("Build Requests ZIP"):
        # Build a single combined ZIP with Harsh/Soft folders and auto-download
        org = cfg.get("ORG_NAME", "Operations")
        combined_zip = make_combined_zip(selected_df, org)
        date_str = datetime.now().strftime("%Y%m%d")
        zip_name = f"{sanitize(org)}_requests_{date_str}.zip"
        b64_zip = base64.b64encode(combined_zip).decode()
        auto_html = f"""
        <a id='combined_zip' href='data:application/zip;base64,{b64_zip}' download='{zip_name}' style='display:none'></a>
        <script>document.getElementById('combined_zip').click();</script>
        """
        components.html(auto_html, height=0)
        # Fallback visible button
        st.download_button(
            label=f"Download {zip_name}",
            data=combined_zip,
            file_name=zip_name,
            mime="application/zip",
        )
        # The legacy per-type ZIP UI is disabled below
        if False:
            harsh_zip = make_zip_for_action(selected_df, "harsh")
        soft_zip = make_zip_for_action(selected_df, "soft")

        # Show individual download buttons (fallback and clarity)
        c1, c2 = st.columns(2)
        with c1:
            st.download_button(
                label="Download harsh_requests.zip",
                data=harsh_zip,
                file_name="harsh_requests.zip",
                mime="application/zip",
            )
        with c2:
            st.download_button(
                label="Download soft_requests.zip",
                data=soft_zip,
                file_name="soft_requests.zip",
                mime="application/zip",
            )

        # Auto-trigger both downloads immediately
        b64_harsh = base64.b64encode(harsh_zip).decode()
        b64_soft = base64.b64encode(soft_zip).decode()
        auto_html = f"""
        <div>
          <a id='harsh' href='data:application/zip;base64,{b64_harsh}' download='harsh_requests.zip' style='display:none'></a>
          <a id='soft' href='data:application/zip;base64,{b64_soft}' download='soft_requests.zip' style='display:none'></a>
          <script>
            document.getElementById("harsh").click();
            setTimeout('document.getElementById("soft").click()', 300);
          </script>
        </div>
        """
        components.html(auto_html, height=0)

        # Also show a manual "Download both" button for fallback
        html = f"""
        <div style='margin-top:8px'>
          <a id='harsh' href='data:application/zip;base64,{b64_harsh}' download='harsh_requests.zip' style='display:none'></a>
          <a id='soft' href='data:application/zip;base64,{b64_soft}' download='soft_requests.zip' style='display:none'></a>
          <button id='dlboth' style='padding:6px 10px; background:#2563eb; color:white; border:none; border-radius:4px; cursor:pointer;'
            onclick='document.getElementById("harsh").click(); setTimeout("document.getElementById(\\"soft\\").click()", 300);'>
            Download both ZIPs
          </button>
        </div>
        """
        components.html(html, height=60)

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

    st.subheader("Email Automation (GAS)")
    st.markdown(
        "Provide your deployed Google Apps Script Web App URL. The app will send an individual email per selected invoice to team_name@gmail.com using a clear built-in template (no LLM). See gas/README.md for setup."
    )
    # Reload cfg in case env input is updated by user; safe and cheap.
    cfg = load_config()
    gas_url = st.text_input("GAS Web App URL", value=cfg.get("GAS_WEB_APP_URL", ""))
    org_name = st.text_input("Organization name (for email signature)", value=cfg.get("ORG_NAME", "Operations"))
    if st.button("Send Harsh/Soft requests via GAS"):
        with st.spinner("Sending requests via GAS..."):
            res = send_requests_via_gas(
                selected_df,
                gas_web_app_url=gas_url,
                org=org_name,
            )
        if res.get("ok"):
            st.success("GAS accepted the request. Check the GAS response below.")
        else:
            st.error(f"Failed to send via GAS: {res}")
        st.code(str(res))
        st.markdown("- Emails include invoice ID, amount, and target response days.")
        st.caption("Harsh uses a firm tone; Soft uses a polite tone.")

    with st.expander("Solver status"):
        st.write({k: result.get(k) for k in ["status", "termination", "obj_value"]})
