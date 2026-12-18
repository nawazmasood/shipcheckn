from datetime import datetime, timedelta, timezone

import pytest

import config
from ai.fix_generator import build_fix_prompt
from ai.issue_interpreter import _safe_payload, fallback_explanation
from ai.retest_analyst import compare_reports
from database import report_repository as repo
from engine.accessibility_audit import parse_axe
from engine.html_audit import run_html_audit
from engine.lighthouse_audit import parse_lighthouse
from engine.security_audit import audit_credentials, audit_headers_and_html, scan_text_for_secrets
from engine.seo_audit import run_seo_audit
from engine.url_validator import validate_url
from models.enums import Category, Severity
from models.schemas import ScanReport, TestCoverage, make_issue
from rag.retrieval import Retriever
from scoring.normalizer import normalize
from scoring.scoring_engine import calculate_scores, verdict


def mk(sev=Severity.HIGH, cat=Category.SEO_CONTENT, rule="x.rule", key="k", title="t"):
    return make_issue(title=title, description="d", category=cat, severity=sev, rule_id=rule, source="test", key=key,
                      recommendation="fix it")


def cov(*done, failed=()):
    return [TestCoverage(engine_name=e, execution_status="completed") for e in done] + \
           [TestCoverage(engine_name=e, execution_status="failed") for e in failed]


ALL = ["browser", "links", "seo", "html", "security", "accessibility", "lighthouse"]


# ---------------- URL validation / SSRF ----------------
@pytest.mark.parametrize("url", ["ftp://example.com", "http://localhost", "http://127.0.0.1", "http://10.0.0.5/admin",
                                 "http://169.254.169.254/latest/meta-data", "http://[::1]/", "http://192.168.1.1",
                                 "https://user:pw@example.com", "javascript:alert(1)", "", "http://example.com:22"])
def test_unsafe_urls_rejected(url, monkeypatch):
    monkeypatch.setattr(config, "ALLOW_PRIVATE", False)
    assert not validate_url(url).ok


def test_public_ip_allowed(monkeypatch):
    monkeypatch.setattr(config, "ALLOW_PRIVATE", False)
    assert validate_url("https://8.8.8.8/").ok


def test_private_allowed_only_in_demo_mode(monkeypatch):
    monkeypatch.setattr(config, "ALLOW_PRIVATE", True)
    assert validate_url("http://127.0.0.1:8000").ok


# ---------------- scoring ----------------
def test_perfect_score_when_all_tested():
    cats, overall, pct = calculate_scores([], cov(*ALL))
    assert overall == 100 and pct == 100 and verdict(overall) == "Ship It!"


def test_deductions_and_clamp():
    issues = [mk(Severity.CRITICAL, Category.SEO_CONTENT, key=str(n)) for n in range(15)]
    cats, overall, _ = calculate_scores(issues, cov(*ALL))
    seo = next(c for c in cats if c.category == Category.SEO_CONTENT)
    assert seo.score == 0 and overall == 80.0


def test_weights_and_severities():
    issues = [mk(Severity.HIGH, Category.MOBILE_UX), mk(Severity.MEDIUM, Category.MOBILE_UX, key="b"),
              mk(Severity.LOW, Category.MOBILE_UX, key="c"), mk(Severity.INFO, Category.MOBILE_UX, key="d")]
    cats, _, _ = calculate_scores(issues, cov(*ALL))
    assert next(c for c in cats if c.category == Category.MOBILE_UX).score == 92.5


def test_failed_engine_never_gets_full_marks():
    cats, overall, pct = calculate_scores([], cov(*[e for e in ALL if e != "lighthouse"], failed=["lighthouse"]))
    perf = next(c for c in cats if c.category == Category.PERFORMANCE)
    assert perf.score is None and not perf.tested
    assert pct == 80.0 and overall == 100.0  # computed from tested categories only, coverage disclosed


def test_partial_category_capped():
    cats, _, _ = calculate_scores([], cov("browser", "links", "seo", "html", "accessibility", "lighthouse", failed=["security"]))
    sec = next(c for c in cats if c.category == Category.SECURITY_LINKS)
    assert sec.coverage_status == "partial" and sec.score == 89.0


def test_nothing_tested():
    _, overall, pct = calculate_scores([], [])
    assert overall is None and pct == 0 and verdict(None) == "Incomplete"


@pytest.mark.parametrize("s,v", [(95, "Ship It!"), (90, "Ship It!"), (80, "Almost Ready"), (75, "Almost Ready"), (74.9, "Needs Fixes")])
def test_verdict_thresholds(s, v):
    assert verdict(s) == v


# ---------------- normalizer ----------------
def test_dedupe_keeps_highest_severity_and_assigns_ids():
    out = normalize([mk(Severity.LOW, key="a"), mk(Severity.CRITICAL, key="a"), mk(Severity.MEDIUM, key="b")])
    assert len(out) == 2 and out[0].severity == Severity.CRITICAL and out[0].issue_id == "ISS-001"
    assert len(out[0].evidence) == 1 or len(out[0].evidence) == 2


def test_fingerprint_stable():
    assert mk(key="same").fingerprint == mk(key="same").fingerprint != mk(key="other").fingerprint


# ---------------- audits on static HTML ----------------
BAD_HTML = """<html><head><title>Untitled</title></head><body><h1>A</h1><h1>B</h1><h4>x</h4>
<p>Lorem ipsum dolor sit amet</p><p>TODO: add pricing</p><img src="/a.png"><button></button><a href="/x"></a>
<a href="http://o.com" target="_blank">o</a><script>var x = 1; // TODO in script must be ignored</script></body></html>"""


def test_seo_findings():
    ids = {i.rule_id for i in run_seo_audit("https://x.com", BAD_HTML)}
    assert {"seo.weak_title", "seo.missing_meta_description", "seo.missing_canonical", "mobile.missing_viewport",
            "seo.multiple_h1", "seo.heading_hierarchy", "seo.missing_lang"} <= ids


def test_seo_clean_page():
    good = ('<html lang="en"><head><title>A good descriptive page title</title><meta name="description" content="x">'
            '<link rel="canonical" href="/"><meta name="viewport" content="width=device-width"><meta property="og:title" content="t">'
            '</head><body><h1>Hi</h1><h2>Sub</h2></body></html>')
    assert run_seo_audit("https://x.com", good) == []


def test_html_findings():
    ids = [i.rule_id for i in run_html_audit("https://x.com", BAD_HTML)]
    for r in ("content.lorem_ipsum", "content.todo_marker", "html.empty_button", "html.empty_link", "html.missing_alt"):
        assert r in ids
    assert ids.count("content.todo_marker") == 1  # script text ignored


def test_security_headers_and_mixed_content():
    html = '<img src="http://cdn.x/a.png"><a href="https://o.com" target="_blank">o</a>'
    ids = {i.rule_id for i in audit_headers_and_html("https://x.com", {}, html)}
    assert {"security.missing_hsts", "security.missing_content_security_policy", "security.mixed_content",
            "security.unsafe_target_blank", "security.missing_frame_protection"} <= ids
    full = {"Strict-Transport-Security": "max-age=1", "Content-Security-Policy": "default-src 'self'", "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer", "Permissions-Policy": "camera=()", "X-Frame-Options": "DENY"}
    assert audit_headers_and_html("https://x.com", full, "<p>ok</p>") == []


def test_http_flagged_unless_private():
    assert any(i.rule_id == "security.no_https" for i in audit_headers_and_html("http://x.com", {}, ""))
    assert not any(i.rule_id == "security.no_https" for i in audit_headers_and_html("http://x.com", {}, "", skip_https_checks=True))


def test_secrets_masked_and_never_in_issue_text():
    raw = "AKIAABCDEFGHIJKLMNOP"
    html = f'<script>const k = "{raw}"; const p = {{ api_key: "supersecretvalue12345" }}</script>'
    found = scan_text_for_secrets(html)
    assert found and all(raw not in m and "supersecretvalue12345" not in m for _, m in found)
    issues = audit_credentials("https://x.com", html, [])
    blob = " ".join(i.model_dump_json() for i in issues)
    assert issues and raw not in blob and "supersecretvalue12345" not in blob
    assert all(i.severity == Severity.CRITICAL for i in issues)
    # the LLM payload for credential findings carries no evidence at all
    assert _safe_payload(issues[0])["evidence"] == []


def test_parse_axe():
    axe = {"violations": [{"id": "color-contrast", "impact": "serious", "help": "Elements must have sufficient color contrast",
                           "description": "d", "helpUrl": "https://x", "nodes": [{"target": [".muted"], "html": "<p>", "failureSummary": "f"}]}]}
    i = parse_axe(axe, "https://x.com")[0]
    assert i.severity == Severity.HIGH and i.category == Category.ACCESSIBILITY and i.evidence[0].selector == ".muted"


def test_parse_lighthouse_handles_missing_metrics():
    lhr = {"categories": {"performance": {"score": 0.4}}, "audits": {"largest-contentful-paint": {"numericValue": 5000}}}
    metrics, issues = parse_lighthouse(lhr, "https://x.com")
    assert metrics["lh_performance_score"] == 40 and metrics["cls"] is None
    assert {i.rule_id for i in issues} == {"performance.lh_score", "performance.lcp_ms"}


# ---------------- RAG / AI fallbacks ----------------
def test_keyword_retrieval_is_category_filtered():
    r = Retriever(embed_fn=None)
    ch = r.retrieve(mk(cat=Category.MOBILE_UX, title="Horizontal overflow on mobile"), k=3)
    assert ch and all(c.category == "responsive_design" for c in ch) and "overflow" in ch[0].title.lower()


def test_fix_prompt_and_fallback_explanations():
    i = mk(Severity.HIGH, Category.MOBILE_UX, title="Horizontal overflow")
    p = build_fix_prompt(i, ["guide"])
    assert "Do NOT assume file paths" in p and "Verification" in p and "Horizontal overflow" in p
    assert fallback_explanation(i, "ur").language == "ur"
    assert fallback_explanation(i, "en").generated_by == "fallback"


# ---------------- database + retest ----------------
def _report(sid, url, score, issues, t):
    return ScanReport(scan_id=sid, target_url=url, created_at=t, overall_score=score, verdict=verdict(score), issues=issues,
                      coverage=cov(*ALL), screenshots={"mobile": "/tmp/m.png"}, performance_metrics={"lh_performance_score": 80})


def test_db_roundtrip_and_previous(tmp_path):
    db = tmp_path / "t.db"
    t0 = datetime.now(timezone.utc)
    a = normalize([mk(Severity.HIGH, key="a"), mk(Severity.LOW, key="b")])
    b = normalize([mk(Severity.LOW, key="b"), mk(Severity.MEDIUM, key="c")])
    repo.save_report(_report("s1", "https://x.com", 80, a, t0), db)
    repo.save_report(_report("s2", "https://x.com", 90, b, t0 + timedelta(minutes=5)), db)
    got = repo.get_report("s1", db)
    assert got.overall_score == 80 and len(got.issues) == 2 and got.screenshots == {"mobile": "/tmp/m.png"}
    assert got.issues[0].severity == Severity.HIGH and got.coverage[0].engine_name == "browser"
    prev = repo.get_previous_report("https://x.com", t0 + timedelta(minutes=5), db)
    assert prev.scan_id == "s1"
    assert repo.get_previous_report("https://x.com", t0, db) is None
    assert [r["scan_id"] for r in repo.list_recent(5, db)] == ["s2", "s1"]


def test_retest_comparison():
    t0 = datetime.now(timezone.utc)
    prev = _report("s1", "u", 80, normalize([mk(Severity.HIGH, key="a"), mk(Severity.LOW, key="b")]), t0)
    cur = _report("s2", "u", 90, normalize([mk(Severity.LOW, key="b"), mk(Severity.MEDIUM, key="c")]), t0)
    c = compare_reports(prev, cur)
    assert [i.fingerprint for i in c.resolved_issues] == [mk(key="a").fingerprint]
    assert len(c.persisting_issues) == 1 and len(c.regressed_issues) == 1
    assert c.score_difference == 10 and "improved" in c.summary
