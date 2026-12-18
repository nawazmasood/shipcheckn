"""Playwright browser audit (FR-02): multi-viewport rendering, overflow, console errors, screenshots."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

import config
from engine.url_validator import is_safe_request_url
from models.enums import Category, Severity
from models.schemas import Issue, make_issue

OVERFLOW_JS = """() => {
  const iw = window.innerWidth;
  const de = document.documentElement;
  const sel = (el) => {
    let s = el.tagName.toLowerCase();
    if (el.id) s += '#' + el.id;
    else if (el.classList && el.classList.length) s += '.' + Array.from(el.classList).slice(0,2).join('.');
    return s;
  };
  const culprits = [];
  for (const el of document.body.querySelectorAll('*')) {
    const r = el.getBoundingClientRect();
    if (r.width > 0 && r.right > iw + 1) { culprits.push(sel(el) + ' (right edge ' + Math.round(r.right) + 'px)'); if (culprits.length >= 5) break; }
  }
  return { scrollWidth: de.scrollWidth, innerWidth: iw, scrollHeight: de.scrollHeight, culprits };
}"""

EXTRACT_JS = """() => ({
  links: Array.from(document.querySelectorAll('a')).map(a => ({
    href: a.getAttribute('href'), resolved: a.href, text: (a.textContent || '').trim().slice(0, 80),
    target: a.getAttribute('target'), rel: a.getAttribute('rel')
  })),
  images: Array.from(document.querySelectorAll('img')).map(i => ({
    src: i.getAttribute('src'), resolved: i.currentSrc || i.src, alt: i.getAttribute('alt'),
    broken: i.complete && i.naturalWidth === 0
  })),
  scripts: Array.from(document.querySelectorAll('script[src]')).map(s => s.src)
})"""


@dataclass
class BrowserResult:
    final_url: str = ""
    title: str = ""
    status: Optional[int] = None
    headers: Dict[str, str] = field(default_factory=dict)
    html: str = ""
    links: List[dict] = field(default_factory=list)
    images: List[dict] = field(default_factory=list)
    scripts: List[str] = field(default_factory=list)
    screenshots: Dict[str, str] = field(default_factory=dict)
    page_dimensions: Dict[str, Any] = field(default_factory=dict)
    issues: List[Issue] = field(default_factory=list)
    checks_completed: int = 0
    checks_failed: int = 0


def run_browser_audit(url: str, scan_id: str, viewports: List[str]) -> BrowserResult:
    from playwright.sync_api import sync_playwright  # imported lazily so other modules work without it

    res = BrowserResult(final_url=url)
    config.SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True, args=config.BROWSER_ARGS, executable_path=config.CHROME_EXECUTABLE)
        try:
            for name in viewports:
                vp = config.VIEWPORTS[name]
                ctx = browser.new_context(viewport=vp, is_mobile=(name == "mobile"),
                                          has_touch=(name == "mobile"), device_scale_factor=1)
                ctx.set_default_timeout(config.NAV_TIMEOUT_MS)
                page = ctx.new_page()
                console_errors: List[str] = []
                page_errors: List[str] = []
                failed: List[str] = []

                def handle(route):
                    if is_safe_request_url(route.request.url):
                        route.continue_()
                    else:
                        failed.append(f"[blocked by SSRF policy] {route.request.url}")
                        route.abort()

                page.route("**/*", handle)
                page.on("console", lambda m, c=console_errors: c.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e, p=page_errors: p.append(str(e)))
                page.on("requestfailed", lambda r, f=failed: f.append(f"{r.url} ({r.failure})"))
                try:
                    resp = page.goto(url, wait_until="load", timeout=config.NAV_TIMEOUT_MS)
                    page.wait_for_timeout(500)
                except Exception as e:
                    res.checks_failed += 1
                    ctx.close()
                    if name == viewports[0]:
                        raise RuntimeError(f"Could not load page: {e}") from e
                    continue

                if name == viewports[0] or not res.html:
                    res.final_url = page.url
                    res.title = page.title()
                    res.status = resp.status if resp else None
                    res.headers = {k.lower(): v for k, v in (resp.all_headers().items() if resp else [])}
                    res.html = page.content()
                    extracted = page.evaluate(EXTRACT_JS)
                    res.links, res.images, res.scripts = extracted["links"], extracted["images"], extracted["scripts"]

                dims = page.evaluate(OVERFLOW_JS)
                res.page_dimensions[name] = dims
                shot = config.SCREENSHOT_DIR / f"{scan_id}_{name}.png"
                page.screenshot(path=str(shot), full_page=False)
                res.screenshots[name] = str(shot)
                res.checks_completed += 1

                # --- findings -------------------------------------------------------
                if dims["scrollWidth"] > dims["innerWidth"] + 1:
                    res.issues.append(make_issue(
                        title=f"Horizontal overflow on {name}",
                        description=(f"The page is {dims['scrollWidth']}px wide but the {name} viewport is only "
                                     f"{dims['innerWidth']}px, so users must scroll sideways."),
                        category=Category.MOBILE_UX,
                        severity=Severity.HIGH if name == "mobile" else Severity.MEDIUM,
                        rule_id="mobile.horizontal_overflow", source="playwright", key=name,
                        page_url=res.final_url, viewport=name, selector=(dims["culprits"][0] if dims["culprits"] else None),
                        observed=f"scrollWidth={dims['scrollWidth']}px", expected=f"<= {dims['innerWidth']}px",
                        details="; ".join(dims["culprits"]),
                        recommendation="Use fluid widths (max-width:100%, %, flex/grid), avoid fixed pixel widths wider than the viewport, and wrap wide tables/code in an overflow-x:auto container.",
                    ))
                for msg in console_errors[:5]:
                    res.issues.append(make_issue(
                        title="JavaScript console error", description=f"The browser logged an error: {msg[:160]}",
                        category=Category.SECURITY_LINKS, severity=Severity.MEDIUM, rule_id="browser.console_error",
                        source="playwright", key=msg[:80], page_url=res.final_url, viewport=name, observed=msg,
                        recommendation="Open DevTools > Console, reproduce the error and fix the failing script or resource.",
                    ))
                for msg in page_errors[:5]:
                    res.issues.append(make_issue(
                        title="Uncaught JavaScript exception", description=f"An uncaught exception occurred: {msg[:160]}",
                        category=Category.SECURITY_LINKS, severity=Severity.HIGH, rule_id="browser.uncaught_exception",
                        source="playwright", key=msg[:80], page_url=res.final_url, viewport=name, observed=msg,
                        recommendation="Fix the thrown error; wrap risky code in try/catch and verify the script loads correctly.",
                    ))
                for msg in failed[:8]:
                    if "image" in msg.lower():
                        continue  # image failures are reported by the link/image audit
                    res.issues.append(make_issue(
                        title="Failed network request", description=f"A resource request failed: {msg[:160]}",
                        category=Category.SECURITY_LINKS, severity=Severity.LOW, rule_id="browser.failed_request",
                        source="playwright", key=msg.split(" ")[0][:120], page_url=res.final_url, viewport=name, observed=msg,
                        recommendation="Check that the resource URL is correct and reachable.",
                    ))
                ctx.close()

            if res.status and res.status >= 400:
                res.issues.append(make_issue(
                    title=f"Page returned HTTP {res.status}", description=f"The submitted page responded with HTTP {res.status}.",
                    category=Category.SECURITY_LINKS, severity=Severity.CRITICAL, rule_id="browser.http_error",
                    source="playwright", key="main", page_url=res.final_url, observed=str(res.status), expected="200",
                    recommendation="Make sure the page URL exists and the server returns 200.",
                ))
        finally:
            browser.close()
    return res
