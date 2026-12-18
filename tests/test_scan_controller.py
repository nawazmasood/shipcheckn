"""End-to-end wiring of the scan controller with the browser/network engines mocked."""
import pytest

import config
from engine import scan_controller as sc
from engine.browser_audit import BrowserResult
from models.schemas import ScanConfig

HTML = '<html><head><title>Untitled</title></head><body><h1>Hi</h1><img src="/a.png"></body></html>'


@pytest.fixture
def wired(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(config, "SUPABASE_URL", ""); monkeypatch.setattr(config, "SUPABASE_KEY", "")
    monkeypatch.setattr(config, "LLM_PROVIDER", "none")
    br = BrowserResult(final_url="https://8.8.8.8/", html=HTML, status=200, checks_completed=2, screenshots={"mobile": "/tmp/m.png"})
    monkeypatch.setattr(sc, "run_browser_audit", lambda url, sid, vps: br)
    monkeypatch.setattr(sc, "run_link_audit", lambda *a: ([], 3, 0))
    monkeypatch.setattr(sc, "run_accessibility_audit", lambda url: [])
    monkeypatch.setattr(sc, "lighthouse_available", lambda: False)
    monkeypatch.setattr(sc, "run_pagespeed_audit", lambda url: ({"lh_performance_score": 95}, []))
    return sc


def cfg(**kw):
    return ScanConfig(target_url="https://8.8.8.8/", authorization_confirmed=True, use_ai=False, **kw)


def test_requires_authorization_and_safe_url(wired):
    with pytest.raises(PermissionError):
        wired.run_scan(ScanConfig(target_url="https://8.8.8.8/"))
    with pytest.raises(ValueError):
        wired.run_scan(ScanConfig(target_url="http://169.254.169.254/", authorization_confirmed=True))


def test_auto_engine_falls_back_to_pagespeed_and_saves(wired):
    events = []
    r = wired.run_scan(cfg(), progress=lambda s, p, m: events.append(p))
    assert r.performance_metrics["performance_source"] == "PageSpeed Insights"
    assert next(c for c in r.coverage if c.engine_name == "lighthouse").execution_status == "completed"
    assert r.scan_status == "completed" and r.overall_score is not None and r.tested_weight_percent == 100
    assert events[0] <= events[-1] == 100 and any(i.rule_id == "seo.weak_title" for i in r.issues)
    assert all(i.fix_prompt and i.explanation for i in r.issues)           # fallback explanations + prompts present
    from database import store
    assert store.get_report(r.scan_id).overall_score == r.overall_score    # persisted


def test_engine_failure_gives_partial_report(wired, monkeypatch):
    def boom(url): raise RuntimeError("quota")
    monkeypatch.setattr(wired, "run_pagespeed_audit", boom)
    r = wired.run_scan(cfg())
    perf = next(c for c in r.category_scores if c.category.value == "performance")
    assert r.scan_status == "partial" and perf.score is None and r.tested_weight_percent == 80.0
    assert "quota" in next(c for c in r.coverage if c.engine_name == "lighthouse").error_message


def test_browser_failure_is_reported_not_raised(wired, monkeypatch):
    def boom(*a): raise RuntimeError("Could not load page")
    monkeypatch.setattr(wired, "run_browser_audit", boom)
    r = wired.run_scan(cfg(performance_engine="off"))
    assert r.scan_status in ("partial", "failed") and r.overall_score is not None or r.scan_status == "failed"
    assert next(c for c in r.coverage if c.engine_name == "browser").execution_status == "failed"


def test_storage_failure_does_not_lose_scan(wired, monkeypatch):
    import database.store as store
    def boom(report): raise RuntimeError("db down")
    monkeypatch.setattr(store, "save_report", boom)
    r = wired.run_scan(cfg())
    assert "db down" in r.performance_metrics["storage_error"] and r.overall_score is not None


def test_performance_off_is_skipped_not_full_marks(wired):
    r = wired.run_scan(cfg(performance_engine="off"))
    assert next(c for c in r.coverage if c.engine_name == "lighthouse").execution_status == "skipped"
    assert next(c for c in r.category_scores if c.category.value == "performance").score is None
