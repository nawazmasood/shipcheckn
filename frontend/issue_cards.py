import html

import streamlit as st

from models.enums import CATEGORY_LABELS, SEVERITY_ORDER, Severity

ICON = {Severity.CRITICAL: "🟣", Severity.HIGH: "🔴", Severity.MEDIUM: "🟠", Severity.LOW: "🟡", Severity.INFO: "🔵"}


def _text(value: str, rtl: bool):
    if rtl:
        st.markdown(f"<div dir='rtl' style='text-align:right;font-size:1.05rem'>{html.escape(value)}</div>", unsafe_allow_html=True)
    else:
        st.write(value)


def render_issue_list(issues, key_prefix: str = "i"):
    if not issues:
        st.success("No issues found in this selection.")
        return
    sev_opts = [s for s in SEVERITY_ORDER if any(i.severity == s for i in issues)]
    cat_opts = sorted({i.category for i in issues}, key=lambda c: c.value)
    c1, c2 = st.columns(2)
    sev_sel = c1.multiselect("Severity", sev_opts, default=sev_opts, format_func=lambda s: s.value.title(), key=f"{key_prefix}_sev")
    cat_sel = c2.multiselect("Category", cat_opts, default=cat_opts, format_func=lambda c: CATEGORY_LABELS[c], key=f"{key_prefix}_cat")
    shown = [i for i in issues if i.severity in sev_sel and i.category in cat_sel]
    st.caption(f"Showing {len(shown)} of {len(issues)} issues")
    for n, i in enumerate(shown):
        with st.expander(f"{ICON[i.severity]} {i.severity.value.upper()} · {i.title}"):
            ex = i.explanation
            rtl = bool(ex and ex.language == "ur")
            if ex:
                st.markdown("**What's wrong**"); _text(ex.explanation, rtl)
                st.markdown("**Why it matters**"); _text(ex.why_it_matters, rtl)
                st.markdown("**Recommended fix**"); _text(ex.recommended_fix, rtl)
                st.caption(f"Explanation by: {ex.generated_by}")
            else:
                st.write(i.description)
            if i.evidence:
                with st.container(border=True):
                    st.markdown("**Evidence**")
                    for e in i.evidence[:3]:
                        bits = [f"{k}: `{v}`" for k, v in (("selector", e.selector), ("viewport", e.viewport),
                                ("observed", e.observed_value), ("expected", e.expected_value)) if v]
                        st.markdown(" · ".join(bits) or e.details or "—")
            if i.documentation_sources:
                st.caption("Guidance sources: " + "; ".join(i.documentation_sources))
            if i.fix_prompt:
                st.markdown("**Fix prompt for Cursor / Claude Code** (use the copy icon):")
                st.code(i.fix_prompt, language="markdown")
