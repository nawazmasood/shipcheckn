"""Orchestrates all audit engines, isolates failures and builds the report (sections 7.2-7.3)."""
from __future__ import annotations

import traceback
from typing import Callable, List, Optional
from urllib.parse import urldefrag, urlparse

import config
from ai.orchestrator import enrich_issues
from engine.accessibility_audit import run_accessibility_audit
from engine.browser_audit import BrowserResult, run_browser_audit
from engine.html_audit import run_html_audit
from engine.lighthouse_audit import lighthouse_available, run_lighthouse_audit
from engine.pagespeed_audit import run_pagespeed_audit
from engine.link_audit import run_link_audit
from engine.security_audit import run_security_audit
from engine.seo_audit import run_seo_audit
from engine.url_validator import is_private_host, validate_url
from models.schemas import Issue, ScanConfig, ScanReport, TestCoverage
from scoring.normalizer import normalize
from scoring.scoring_engine import calculate_scores, verdict

Progress = Callable[[str, int, str], None]  # stage, percent, message


def normalize_url(url: str) -> str:
    url = urldefrag(url.strip())[0]
    return url


def run_scan(cfg: ScanConfig, progress: Optional[Progress] = None) -> ScanReport:
    def emit(stage: str, pct: int, msg: str = "") -> None:
        if progress:
            progress(stage, pct, msg)

    if not cfg.authorization_confirmed:
        raise PermissionError("You must confirm you own or have permission to test this website.")
    emit("validate", 2, "Validating URL")
    v = validate_url(cfg.target_url)
    if not v.ok:
        raise ValueError(v.reason)
    url = normalize_url(v.url)

    issues: List[Issue] = []
    coverage: List[TestCoverage] = []
    metrics: dict = {}
    screenshots: dict = {}
    browser: Optional[BrowserResult] = None

    def record(engine: str, ok: bool, checks: int = 1, failed: int = 0, err: str = "") -> None:
        coverage.append(TestCoverage(engine_name=engine, execution_status="completed" if ok else "failed",
                                     completed_checks=checks, failed_checks=failed, error_message=err or None))

    # 1. Browser ------------------------------------------------------------------
    emit("browser", 8, "Opening page in Chromium (mobile + desktop)")
    try:
        browser = run_browser_audit(url, cfg.scan_id, cfg.viewports)
        issues += browser.issues
        screenshots = browser.screenshots
        metrics["page_dimensions"] = browser.page_dimensions
        record("browser", True, browser.checks_completed, browser.checks_failed)
    except Exception as e:
        record("browser", False, err=str(e)[:300])

    # 2. Links & images -----------------------------------------------------------
    emit("links", 25, "Checking links and images")
    if browser:
        try:
            li, checked, failed = run_link_audit(browser.final_url, browser.links, browser.images)
            issues += li
            record("links", True, checked, failed)
        except Exception as e:
            record("links", False, err=str(e)[:300])
    else:
        record("links", False, err="Skipped: page could not be loaded")

    # 3. HTML + SEO + security (static analysis of the rendered DOM) ------------------
    emit("static", 40, "Analysing HTML, SEO and security headers")
    if browser:
        for name, fn in (("seo", lambda: run_seo_audit(browser.final_url, browser.html)),
                         ("html", lambda: run_html_audit(browser.final_url, browser.html)),
                         ("security", lambda: run_security_audit(browser.final_url, browser.headers, browser.html, browser.scripts))):
            try:
                issues += fn()
                record(name, True, 1)
            except Exception as e:
                record(name, False, err=str(e)[:300])
    else:
        for name in ("seo", "html", "security"):
            record(name, False, err="Skipped: page could not be loaded")

    # 4. Accessibility ------------------------------------------------------------
    emit("accessibility", 52, "Running axe-core accessibility audit")
    try:
        issues += run_accessibility_audit(url)
        record("accessibility", True)
    except Exception as e:
        record("accessibility", False, err=str(e)[:300])

    # 5. Performance (local Lighthouse or Google PageSpeed Insights) -------------------
    engine = cfg.performance_engine
    if engine == "auto":
        if lighthouse_available():
            engine = "lighthouse"
        elif not is_private_host(urlparse(url).hostname or ""):
            engine = "pagespeed"
        else:
            engine = "off"
    if engine in ("lighthouse", "pagespeed"):
        label = "Lighthouse" if engine == "lighthouse" else "PageSpeed Insights"
        emit("performance", 62, f"Running {label} (this can take 30-90s)")
        try:
            lh_metrics, lh_issues = run_lighthouse_audit(url) if engine == "lighthouse" else run_pagespeed_audit(url)
            lh_metrics["performance_source"] = label
            metrics.update(lh_metrics)
            issues += lh_issues
            record("lighthouse", True)  # scoring treats both sources as the performance engine
        except Exception as e:
            record("lighthouse", False, err=f"{label}: {str(e)[:280]}")
    else:
        coverage.append(TestCoverage(engine_name="lighthouse", execution_status="skipped",
                                     error_message="Performance testing skipped or no engine available"))

    # 6. Normalise + score ----------------------------------------------------------
    emit("scoring", 78, "Normalising findings and calculating score")
    issues = normalize(issues)
    cat_scores, overall, tested_pct = calculate_scores(issues, coverage)

    # 7. RAG + AI -----------------------------------------------------------------
    emit("ai", 82, "Retrieving guidance and generating explanations")
    try:
        stats = enrich_issues(issues, cfg.language, cfg.use_ai, progress=lambda m: emit("ai", 88, m))
        metrics["ai"] = stats
    except Exception:
        traceback.print_exc()
        metrics["ai"] = {"error": "enrichment failed; deterministic fallbacks only"}

    failed_engines = [c for c in coverage if c.execution_status == "failed"]
    status = "failed" if browser is None and overall is None else "partial" if failed_engines else "completed"
    report = ScanReport(scan_id=cfg.scan_id, target_url=url, scan_status=status, language=cfg.language, overall_score=overall,
                        verdict=verdict(overall), tested_weight_percent=tested_pct, category_scores=cat_scores, issues=issues,
                        coverage=coverage, screenshots=screenshots, performance_metrics=metrics)
    emit("save", 96, "Saving report")
    try:
        from database.store import save_report
        save_report(report)
    except Exception as e:  # never lose a finished scan because storage failed
        report.performance_metrics["storage_error"] = str(e)[:200]
    emit("done", 100, "Scan complete")
    return report
