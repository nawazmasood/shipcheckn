"""Lighthouse CLI audit (FR-04). Performance score is kept separate from ShipCheck's readiness score."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from typing import Any, Dict, List, Tuple

import config
from models.enums import Category, Severity
from models.schemas import Issue, make_issue

# metric -> (audit id, unit, medium threshold, high threshold, label)
METRICS = {
    "lcp_ms": ("largest-contentful-paint", 2500, 4000, "Largest Contentful Paint"),
    "cls": ("cumulative-layout-shift", 0.1, 0.25, "Cumulative Layout Shift"),
    "tbt_ms": ("total-blocking-time", 200, 600, "Total Blocking Time"),
    "fcp_ms": ("first-contentful-paint", 1800, 3000, "First Contentful Paint"),
    "speed_index_ms": ("speed-index", 3400, 5800, "Speed Index"),
}


def parse_lighthouse(lhr: Dict[str, Any], page_url: str) -> Tuple[Dict[str, Any], List[Issue]]:
    cats = lhr.get("categories", {})
    audits = lhr.get("audits", {})
    metrics: Dict[str, Any] = {}
    for k in ("performance", "accessibility", "best-practices", "seo"):
        s = cats.get(k, {}).get("score")
        metrics[f"lh_{k.replace('-', '_')}_score"] = None if s is None else round(s * 100)
    for key, (audit_id, _m, _h, _label) in METRICS.items():
        metrics[key] = audits.get(audit_id, {}).get("numericValue")

    issues: List[Issue] = []
    perf = metrics.get("lh_performance_score")
    if perf is not None and perf < 90:
        issues.append(make_issue(
            title=f"Lighthouse performance score is {perf}/100",
            description="Lighthouse rates the page's loading performance below the 'good' threshold of 90.",
            category=Category.PERFORMANCE, severity=Severity.HIGH if perf < 50 else Severity.MEDIUM,
            rule_id="performance.lh_score", source="lighthouse", key="score", page_url=page_url,
            observed=f"{perf}/100", expected=">= 90",
            recommendation="Work through Lighthouse's opportunities: compress images, defer JavaScript, reduce render-blocking resources."))
    for key, (audit_id, med, high, label) in METRICS.items():
        v = metrics.get(key)
        if v is None:
            continue
        sev = Severity.HIGH if v > high else Severity.MEDIUM if v > med else None
        if key in ("fcp_ms", "speed_index_ms") and sev == Severity.HIGH:
            sev = Severity.MEDIUM
        if sev is None:
            continue
        unit = "" if key == "cls" else " ms"
        issues.append(make_issue(
            title=f"Poor {label}", description=f"{label} is {v:.2f}{unit}; target is under {med}{unit}.",
            category=Category.PERFORMANCE, severity=sev, rule_id=f"performance.{key}", source="lighthouse", key=key,
            page_url=page_url, observed=f"{v:.2f}{unit}", expected=f"< {med}{unit}",
            details=audits.get(audit_id, {}).get("description", "")[:300],
            recommendation=f"Improve {label}: optimise images and fonts, reduce JavaScript and avoid layout shifts."))
    return metrics, issues


def _find_chrome() -> str | None:
    if config.CHROME_EXECUTABLE:
        return config.CHROME_EXECUTABLE
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            p = pw.chromium.executable_path
            return p if p and os.path.exists(p) else None
    except Exception:
        return None


def run_lighthouse_audit(url: str) -> Tuple[Dict[str, Any], List[Issue]]:
    npx = shutil.which("npx")
    lh = shutil.which("lighthouse")
    local = config.BASE_DIR / "node_modules" / ".bin" / ("lighthouse.cmd" if os.name == "nt" else "lighthouse")
    if local.exists():
        cmd = [str(local)]
    elif lh:
        cmd = [lh]
    elif npx:
        cmd = [npx, "--no-install", "lighthouse"]
    else:
        raise FileNotFoundError("Lighthouse not found. Run `npm install` in the project folder (Node.js required).")
    env = dict(os.environ)
    chrome = _find_chrome()
    if chrome:
        env["CHROME_PATH"] = chrome
    with tempfile.TemporaryDirectory() as tmp:
        out = os.path.join(tmp, "lh.json")
        args = cmd + [url, "--output=json", f"--output-path={out}", "--quiet",
                      "--only-categories=performance,accessibility,best-practices,seo",
                      "--chrome-flags=--headless=new --no-sandbox --disable-gpu"]
        proc = subprocess.run(args, capture_output=True, text=True, timeout=config.LIGHTHOUSE_TIMEOUT_S, env=env,
                              cwd=str(config.BASE_DIR))
        if proc.returncode != 0 or not os.path.exists(out):
            raise RuntimeError(f"Lighthouse failed: {(proc.stderr or proc.stdout)[-300:]}")
        with open(out, encoding="utf-8") as f:
            lhr = json.load(f)
    return parse_lighthouse(lhr, url)


def lighthouse_available() -> bool:
    local = config.BASE_DIR / "node_modules" / ".bin" / ("lighthouse.cmd" if os.name == "nt" else "lighthouse")
    return bool(local.exists() or shutil.which("lighthouse") or shutil.which("npx"))
