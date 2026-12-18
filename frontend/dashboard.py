import os

import streamlit as st

from frontend.issue_cards import render_issue_list
from models.enums import CATEGORY_LABELS, Severity

VERDICT_ICON = {"Ship It!": "🟢", "Almost Ready": "🟡", "Needs Fixes": "🔴", "Incomplete": "⚪"}


def render_dashboard(report):
    st.subheader(f"Report for {report.target_url}")
    st.caption(f"Scan {report.scan_id} · {report.created_at:%Y-%m-%d %H:%M} UTC · status: {report.scan_status}")

    crit = [i for i in report.issues if i.severity == Severity.CRITICAL]
    if crit:
        st.error(f"🟣 {len(crit)} critical issue(s) found — fix these regardless of the overall score: "
                 + "; ".join(i.title for i in crit))
    if report.scan_status != "completed":
        st.warning("This is a partial report. Some engines failed, so untested areas are not scored. See Test coverage below.")

    c1, c2 = st.columns([1, 2])
    with c1:
        score = "—" if report.overall_score is None else f"{report.overall_score:g}/100"
        st.metric("Readiness score", score)
        st.markdown(f"### {VERDICT_ICON.get(report.verdict, '')} {report.verdict}")
        st.caption(f"Based on {report.tested_weight_percent:g}% of the scoring weight actually tested.")
    with c2:
        cols = st.columns(len(report.category_scores))
        for col, cs in zip(cols, report.category_scores):
            label = CATEGORY_LABELS[cs.category]
            col.metric(label, "n/a" if cs.score is None else f"{cs.score:g}")
            col.caption(f"{cs.issues_count} issue(s) · {cs.coverage_status.replace('_', ' ')}")

    t_issues, t_shots, t_lh, t_cov = st.tabs(["Issues", "Screenshots", "Lighthouse", "Test coverage"])
    with t_issues:
        render_issue_list(report.issues, "main")
    with t_shots:
        cols = st.columns(max(len(report.screenshots), 1))
        for col, (vp, path) in zip(cols, report.screenshots.items()):
            if path.startswith("http") or os.path.exists(path):
                col.image(path, caption=vp.title(), width="stretch")
        if not report.screenshots:
            st.info("No screenshots were captured.")
    with t_lh:
        m = report.performance_metrics
        lh = {k: v for k, v in m.items() if k.startswith("lh_")}
        if lh:
            st.caption(f"Source: {m.get('performance_source', 'Lighthouse')}. These scores are for reference and are separate from the ShipCheck readiness score.")
            cols = st.columns(len(lh))
            for col, (k, v) in zip(cols, lh.items()):
                col.metric(k[3:].replace("_", " ").replace(" score", "").title(), v)
            cols = st.columns(5)
            for col, (k, label, unit) in zip(cols, [("lcp_ms", "LCP", "ms"), ("cls", "CLS", ""), ("tbt_ms", "TBT", "ms"),
                                                    ("fcp_ms", "FCP", "ms"), ("speed_index_ms", "Speed Index", "ms")]):
                v = m.get(k)
                col.metric(label, "—" if v is None else f"{v:.2f}".rstrip("0").rstrip(".") + (f" {unit}" if unit else ""))
        else:
            st.info("Lighthouse metrics are not available for this scan.")
    with t_cov:
        st.dataframe([{"Engine": c.engine_name, "Status": c.execution_status, "Checks": c.completed_checks,
                       "Failed": c.failed_checks, "Error": c.error_message or ""} for c in report.coverage],
                     hide_index=True, width="stretch")
        ai = report.performance_metrics.get("ai", {})
        if ai:
            st.caption(f"AI provider: {ai.get('provider') or 'none (deterministic fallback text)'}"
                       f" · explained by AI: {ai.get('ai_explained', 0)} · retrieval mode: {ai.get('rag_mode', 'n/a')}")
        if report.performance_metrics.get("storage_error"):
            st.warning("Report could not be saved: " + report.performance_metrics["storage_error"])
        st.caption("Automated accessibility results are not a WCAG certification.")
