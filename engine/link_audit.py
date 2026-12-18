"""Link and image audit (FR-03). Bounded concurrency, SSRF-safe, distinguishes unverifiable from broken."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import List, Tuple
from urllib.parse import urldefrag, urlparse

import httpx

import config
from engine.http_utils import UA, safe_request
from models.enums import Category, Severity
from models.schemas import Issue, make_issue

SKIP_SCHEMES = ("mailto:", "tel:", "javascript:", "sms:", "data:")


def _check(client: httpx.Client, url: str):
    r = safe_request(url, "HEAD", client=client)
    if r.ok and r.status in (403, 405, 501):  # many servers reject HEAD
        r = safe_request(url, "GET", client=client)
    return r


def run_link_audit(page_url: str, links: List[dict], images: List[dict]) -> Tuple[List[Issue], int, int]:
    issues: List[Issue] = []
    host = urlparse(page_url).netloc
    checked = failed = 0

    # --- candidate links ---------------------------------------------------------
    seen = {}
    for l in links:
        href = (l.get("href") or "").strip()
        if not href or href.startswith("#") or href.lower().startswith(SKIP_SCHEMES):
            continue
        resolved = urldefrag(l.get("resolved") or "")[0]
        if not resolved.startswith(("http://", "https://")):
            issues.append(make_issue(
                title="Invalid link URL", description=f"Link '{href[:80]}' is not a valid http(s) URL.",
                category=Category.SECURITY_LINKS, severity=Severity.MEDIUM, rule_id="links.invalid_url",
                source="httpx", key=href, page_url=page_url, selector=f"a[href='{href[:60]}']", observed=href,
                recommendation="Fix the href so it is a valid absolute or relative URL."))
            continue
        seen.setdefault(resolved, l)
    targets = list(seen.items())[: config.MAX_LINKS_CHECKED]

    with httpx.Client(timeout=config.HTTP_TIMEOUT_S, follow_redirects=False, headers={"User-Agent": UA}) as client:
        with ThreadPoolExecutor(max_workers=config.LINK_CONCURRENCY) as ex:
            results = list(ex.map(lambda t: (t, _check(client, t[0])), targets))
    for (url, l), r in results:
        checked += 1
        internal = urlparse(url).netloc == host
        selector = f"a[href='{(l.get('href') or '')[:60]}']"
        if r.ok and r.status and r.status < 400:
            continue
        if r.ok:  # real HTTP error
            if r.status in (401, 403, 429, 999) and not internal:
                continue  # bot protection; cannot be confirmed
            failed += 1
            issues.append(make_issue(
                title=f"Broken {'internal' if internal else 'external'} link (HTTP {r.status})",
                description=f"The link to {url} returned HTTP {r.status}.",
                category=Category.SECURITY_LINKS, severity=Severity.HIGH if internal else Severity.MEDIUM,
                rule_id="links.broken_internal" if internal else "links.broken_external",
                source="httpx", key=url, page_url=page_url, selector=selector, observed=f"HTTP {r.status}", expected="HTTP 200",
                details=f"Link text: {l.get('text')!r}",
                recommendation="Fix the destination URL, create the missing page, or remove the link."))
        elif r.blocked:
            continue
        else:  # network-level failure
            if internal:
                failed += 1
                issues.append(make_issue(
                    title="Internal link could not be reached", description=f"{url} failed: {r.error}",
                    category=Category.SECURITY_LINKS, severity=Severity.HIGH, rule_id="links.broken_internal",
                    source="httpx", key=url, page_url=page_url, selector=selector, observed=r.error,
                    recommendation="Check that the internal URL exists and the server is reachable."))
            else:  # unverified, NOT a confirmed defect (PRD FR-03)
                issues.append(make_issue(
                    title="External link could not be verified", description=f"{url} could not be reached from the scanner ({r.error}). This may be a temporary network issue, not a confirmed defect.",
                    category=Category.SECURITY_LINKS, severity=Severity.INFO, rule_id="links.unverified_external",
                    source="httpx", key=url, page_url=page_url, selector=selector, observed=r.error,
                    recommendation="Open the link manually to confirm it works."))

    # --- images ------------------------------------------------------------------
    for img in images:
        src = (img.get("src") or "").strip()
        sel = f"img[src='{src[:60]}']"
        if not src:
            failed += 1
            issues.append(make_issue(
                title="Image without a source", description="An <img> element has no src attribute.",
                category=Category.SECURITY_LINKS, severity=Severity.MEDIUM, rule_id="images.missing_src",
                source="playwright", key="empty-src", page_url=page_url, selector="img:not([src])",
                recommendation="Add a valid src or remove the element."))
        elif img.get("broken"):
            failed += 1
            issues.append(make_issue(
                title="Broken image", description=f"The image {img.get('resolved') or src} failed to load.",
                category=Category.SECURITY_LINKS, severity=Severity.HIGH, rule_id="images.broken",
                source="playwright", key=src, page_url=page_url, selector=sel, observed=img.get("resolved") or src,
                recommendation="Fix the image path, upload the missing file or remove the <img>."))
        checked += 1
    return issues, checked, failed
