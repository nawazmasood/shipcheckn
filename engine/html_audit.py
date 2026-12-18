"""HTML and content audit (FR-08): placeholders, empty controls, missing alt."""
from __future__ import annotations

import re
from typing import List

from bs4 import BeautifulSoup, Comment

from models.enums import Category, Severity
from models.schemas import Issue, make_issue

LOREM = re.compile(r"lorem ipsum|dolor sit amet|consectetur adipiscing", re.I)
MARKER = re.compile(r"\b(TODO|FIXME)\b[:\s]*(.{0,60})")


def run_html_audit(url: str, html: str) -> List[Issue]:
    soup = BeautifulSoup(html or "", "html.parser")
    issues: List[Issue] = []

    for t in soup(["script", "style", "noscript"]):
        t.decompose()
    text = soup.get_text(" ", strip=True)

    m = LOREM.search(text)
    if m:
        s = max(0, m.start() - 20)
        issues.append(make_issue(
            title="Lorem ipsum placeholder text", description="Placeholder text from a template is still visible on the page.",
            category=Category.SEO_CONTENT, severity=Severity.MEDIUM, rule_id="content.lorem_ipsum", source="html", key="lorem",
            page_url=url, observed=text[s:s + 100], expected="Real content",
            recommendation="Replace all placeholder text with real copy."))
    for mm in MARKER.finditer(text):
        issues.append(make_issue(
            title=f"{mm.group(1)} marker left on the page", description="An unfinished-work marker is visible to visitors.",
            category=Category.SEO_CONTENT, severity=Severity.LOW, rule_id=f"content.{mm.group(1).lower()}_marker",
            source="html", key=mm.group(2)[:40], page_url=url, observed=mm.group(0)[:100],
            recommendation="Finish the work and remove the marker."))
    for c in soup.find_all(string=lambda s: isinstance(s, Comment)):
        pass  # HTML comments are not user-visible; intentionally ignored

    for b in soup.find_all("button"):
        if not b.get_text(strip=True) and not b.get("aria-label") and not b.get("title") and not b.find("img", alt=True):
            idx = f"button#{b['id']}" if b.get("id") else "button"
            issues.append(make_issue(
                title="Empty button", description="A button has no text or accessible name.", category=Category.SEO_CONTENT,
                severity=Severity.MEDIUM, rule_id="html.empty_button", source="html", key=str(b)[:80], page_url=url,
                selector=idx, observed=str(b)[:120], recommendation="Add visible text or an aria-label to the button."))
    for a in soup.find_all("a"):
        if not a.get_text(strip=True) and not a.get("aria-label") and not a.find("img", alt=lambda v: bool(v)):
            href = str(a.get("href", ""))
            issues.append(make_issue(
                title="Empty link", description="A link has no text or accessible name.", category=Category.SEO_CONTENT,
                severity=Severity.MEDIUM, rule_id="html.empty_link", source="html", key=href, page_url=url,
                selector=f"a[href='{href[:60]}']", observed=str(a)[:120], recommendation="Add descriptive link text or an aria-label."))
    for im in soup.find_all("img"):
        if im.get("alt") is None:
            src = str(im.get("src", ""))
            issues.append(make_issue(
                title="Image missing alt attribute", description="Screen readers cannot describe this image and SEO value is lost.",
                category=Category.SEO_CONTENT, severity=Severity.MEDIUM, rule_id="html.missing_alt", source="html", key=src,
                page_url=url, selector=f"img[src='{src[:60]}']", observed=src, expected="alt attribute (empty alt only for decorative images)",
                recommendation='Add a meaningful alt="..." (or alt="" for purely decorative images).'))
    return issues
