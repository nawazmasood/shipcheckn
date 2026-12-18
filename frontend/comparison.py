import streamlit as st

from ai.retest_analyst import compare_reports
from frontend.issue_cards import render_issue_list
from models.enums import CATEGORY_LABELS, Category


def render_comparison(prev, cur):
    cmp = compare_reports(prev, cur)
    st.subheader("Retest comparison")
    c1, c2, c3 = st.columns(3)
    c1.metric("Previous score", "—" if cmp.previous_score is None else cmp.previous_score)
    c2.metric("Current score", "—" if cmp.current_score is None else cmp.current_score,
              delta=cmp.score_difference)
    c3.metric("Issues resolved", len(cmp.resolved_issues))
    st.info(cmp.summary)
    rows = [{"Category": CATEGORY_LABELS[Category(k)], "Change": ("—" if v is None else f"{v:+}")} for k, v in cmp.category_differences.items()]
    st.dataframe(rows, hide_index=True, width="stretch")
    t1, t2, t3 = st.tabs([f"✅ Resolved ({len(cmp.resolved_issues)})", f"⏳ Persisting ({len(cmp.persisting_issues)})",
                          f"⚠️ Regressed ({len(cmp.regressed_issues)})"])
    with t1:
        for i in cmp.resolved_issues:
            st.markdown(f"- ~~{i.title}~~ ({i.severity.value})")
        if not cmp.resolved_issues:
            st.caption("Nothing resolved yet.")
    with t2:
        render_issue_list(cmp.persisting_issues, "cmp_p")
    with t3:
        render_issue_list(cmp.regressed_issues, "cmp_r")
