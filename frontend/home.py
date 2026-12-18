import streamlit as st

PERF = {"Auto (local Lighthouse, else PageSpeed Insights)": "auto", "Local Lighthouse (needs Node)": "lighthouse",
        "PageSpeed Insights (Google, public URLs only)": "pagespeed", "Skip performance": "off"}


def render_home(default_url: str = ""):
    st.title("🚢 ShipCheck")
    st.caption("Test. Understand. Fix. Ship.")
    url = st.text_input("Website URL", value=default_url, placeholder="https://your-site.com")
    c1, c2, c3 = st.columns(3)
    language = c1.radio("Explanation language", ["English", "اردو (Urdu)"], horizontal=True)
    perf = c2.selectbox("Performance engine", list(PERF))
    use_ai = c3.checkbox("AI explanations (Groq / Ollama)", value=True)
    auth = st.checkbox("I own this website or have permission to test it.")
    go = st.button("Start scan", type="primary", disabled=not (url and auth))
    return {"go": go, "url": url, "language": "ur" if language.startswith("ا") else "en",
            "performance": PERF[perf], "use_ai": use_ai, "auth": auth}
