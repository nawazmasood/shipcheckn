"""ShipCheck - Streamlit entry point.  Run:  streamlit run app.py"""
import streamlit as st

from database import store as repo
from frontend.comparison import render_comparison
from frontend.dashboard import render_dashboard
from frontend.home import render_home
from frontend.progress import run_with_progress
from models.schemas import ScanConfig

st.set_page_config(page_title="ShipCheck", page_icon="🚢", layout="wide")

page = st.sidebar.radio("Navigate", ["New scan", "Report history"])
st.sidebar.caption("ShipCheck — Test. Understand. Fix. Ship.")
st.sidebar.caption("Storage: Supabase" if repo.backend() == "supabase" else "Storage: local SQLite (resets on cloud restarts)")


def show_report(report):
    prev = repo.get_previous_report(report.target_url, report.created_at)
    tabs = st.tabs(["Results"] + (["Retest comparison"] if prev else []))
    with tabs[0]:
        render_dashboard(report)
    if prev:
        with tabs[1]:
            render_comparison(prev, report)


if page == "New scan":
    last = st.session_state.get("report")
    form = render_home(default_url=last.target_url if last else "")
    if form["go"]:
        cfg = ScanConfig(target_url=form["url"], language=form["language"], performance_engine=form["performance"],
                         use_ai=form["use_ai"], authorization_confirmed=form["auth"])
        report, error = run_with_progress(cfg)
        if error:
            st.error(f"Scan could not start: {error}")
        else:
            st.session_state["report"] = report
            st.rerun()
    elif last:
        st.divider()
        st.info("Fixed something? Run the scan again on the same URL to see a retest comparison.")
        show_report(last)
else:
    st.title("Report history")
    recent = repo.list_recent(30)
    if not recent:
        st.info("No scans yet.")
    else:
        labels = {r["scan_id"]: f"{r['created_at'][:16]} · {r['target_url']} · {r['overall_score']}" for r in recent}
        sid = st.selectbox("Select a saved report", list(labels), format_func=labels.get)
        report = repo.get_report(sid)
        if report:
            show_report(report)
