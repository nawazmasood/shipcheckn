"""axe-core accessibility audit (FR-05). Automated results are NOT a WCAG certification."""
from __future__ import annotations

from typing import Any, Dict, List

import config
from models.enums import Category, Severity
from models.schemas import Issue, make_issue

IMPACT_TO_SEVERITY = {"critical": Severity.CRITICAL, "serious": Severity.HIGH,
                      "moderate": Severity.MEDIUM, "minor": Severity.LOW}


def parse_axe(results: Dict[str, Any], page_url: str) -> List[Issue]:
    issues: List[Issue] = []
    for v in results.get("violations", []):
        nodes = v.get("nodes", [])
        selectors = [", ".join(n.get("target", [])) if isinstance(n.get("target"), list) else str(n.get("target")) for n in nodes]
        snippets = [n.get("html", "")[:160] for n in nodes[:3]]
        summary = (nodes[0].get("failureSummary", "") if nodes else "")[:300]
        issue = make_issue(
            title=v.get("help", v.get("id", "Accessibility violation")),
            description=f"{v.get('description', '')} ({len(nodes)} element(s) affected)",
            category=Category.ACCESSIBILITY, severity=IMPACT_TO_SEVERITY.get(v.get("impact"), Severity.MEDIUM),
            rule_id=f"a11y.{v.get('id')}", source="axe-core", key=v.get("id", ""), page_url=page_url,
            selector=selectors[0] if selectors else None, observed=" | ".join(snippets),
            details=f"{summary}\nAffected: {'; '.join(selectors[:5])}\nHelp: {v.get('helpUrl', '')}",
            recommendation=f"Fix the '{v.get('id')}' violation. See {v.get('helpUrl', 'https://dequeuniversity.com/rules/axe')}.",
        )
        issue.evidence[0].expected_value = "No axe-core violation for this rule"
        issues.append(issue)
    return issues


def run_accessibility_audit(url: str) -> List[Issue]:
    from playwright.sync_api import sync_playwright

    if not config.AXE_JS_PATH.exists():
        raise FileNotFoundError("axe-core not installed. Run `npm install` in the project folder.")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=config.BROWSER_ARGS, executable_path=config.CHROME_EXECUTABLE)
        try:
            ctx = browser.new_context(viewport=config.VIEWPORTS["desktop"])
            page = ctx.new_page()
            page.goto(url, wait_until="load", timeout=config.NAV_TIMEOUT_MS)
            page.add_script_tag(path=str(config.AXE_JS_PATH))
            results = page.evaluate("async () => await axe.run(document, {resultTypes: ['violations']})")
            ctx.close()
        finally:
            browser.close()
    return parse_axe(results, url)
