"""SEO audit (FR-07)."""
from __future__ import annotations

from typing import List

from bs4 import BeautifulSoup

from models.enums import Category, Severity
from models.schemas import Issue, make_issue


def _issue(url, title, desc, sev, rule, rec, cat=Category.SEO_CONTENT, observed=None, expected=None, selector=None):
    return make_issue(title=title, description=desc, category=cat, severity=sev, rule_id=rule, source="seo",
                      key=rule, page_url=url, observed=observed, expected=expected, selector=selector, recommendation=rec)


def run_seo_audit(url: str, html: str) -> List[Issue]:
    soup = BeautifulSoup(html or "", "html.parser")
    out: List[Issue] = []

    title = soup.title.get_text(strip=True) if soup.title else ""
    if not title:
        out.append(_issue(url, "Missing page title", "The page has no <title>, so search results and browser tabs show no meaningful name.",
                          Severity.HIGH, "seo.missing_title", "Add a unique, descriptive <title> of 30-60 characters.", selector="head > title"))
    elif title.lower() in ("untitled", "document", "home", "index") or len(title) < 10:
        out.append(_issue(url, "Weak page title", f"The title '{title}' is too short or generic.", Severity.MEDIUM,
                          "seo.weak_title", "Write a descriptive title (30-60 characters) that includes the page topic and brand.",
                          observed=title, selector="head > title"))
    elif len(title) > 70:
        out.append(_issue(url, "Page title too long", f"The title is {len(title)} characters and may be truncated.", Severity.LOW,
                          "seo.long_title", "Shorten the title to about 60 characters.", observed=title))

    md = soup.find("meta", attrs={"name": "description"})
    desc = (md.get("content") or "").strip() if md else ""
    if not desc:
        out.append(_issue(url, "Missing meta description", "No meta description, so search engines will pick arbitrary text for the snippet.",
                          Severity.MEDIUM, "seo.missing_meta_description", 'Add <meta name="description" content="..."> with 70-160 characters.',
                          selector="meta[name=description]"))
    if not soup.find("link", rel="canonical"):
        out.append(_issue(url, "Missing canonical URL", "No canonical link, which can cause duplicate-content issues.", Severity.LOW,
                          "seo.missing_canonical", 'Add <link rel="canonical" href="https://your-site/page">.', selector="link[rel=canonical]"))
    if not soup.find("meta", attrs={"name": "viewport"}):
        out.append(_issue(url, "Missing viewport meta tag", "Without a viewport tag mobile browsers render the page zoomed out.", Severity.HIGH,
                          "mobile.missing_viewport", 'Add <meta name="viewport" content="width=device-width, initial-scale=1">.',
                          cat=Category.MOBILE_UX, selector="meta[name=viewport]"))
    if not soup.find("meta", property="og:title"):
        out.append(_issue(url, "Missing Open Graph metadata", "Shared links will not show a proper title/image preview.", Severity.LOW,
                          "seo.missing_open_graph", "Add og:title, og:description and og:image meta tags.", selector="meta[property='og:title']"))
    html_tag = soup.find("html")
    if html_tag is not None and not html_tag.get("lang"):
        out.append(_issue(url, "Missing lang attribute on <html>", "The document language is not declared.", Severity.LOW,
                          "seo.missing_lang", 'Add lang="en" (or your language) to the <html> element.', selector="html"))

    h1s = soup.find_all("h1")
    if not h1s:
        out.append(_issue(url, "No H1 heading", "The page has no <h1>, which describes the main topic to users and search engines.",
                          Severity.MEDIUM, "seo.missing_h1", "Add exactly one <h1> describing the page.", selector="h1"))
    elif len(h1s) > 1:
        out.append(_issue(url, "Multiple H1 headings", f"The page has {len(h1s)} <h1> elements.", Severity.LOW,
                          "seo.multiple_h1", "Keep a single <h1> and use <h2>-<h6> for sub-sections.", observed=str(len(h1s)), selector="h1"))
    levels = [int(h.name[1]) for h in soup.find_all(["h1", "h2", "h3", "h4", "h5", "h6"])]
    for prev, cur in zip(levels, levels[1:]):
        if cur > prev + 1:
            out.append(_issue(url, "Skipped heading level", f"Heading jumps from h{prev} to h{cur}.", Severity.LOW,
                              "seo.heading_hierarchy", "Do not skip heading levels (h2 -> h3, not h2 -> h4).", observed=f"h{prev} -> h{cur}"))
            break
    return out
