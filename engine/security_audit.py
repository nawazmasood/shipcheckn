"""Passive security audit (FR-06). No exploitation. Secret values are masked and never leave this module."""
from __future__ import annotations

import re
from typing import Dict, List, Tuple
from urllib.parse import urlparse

from bs4 import BeautifulSoup

import config
from engine.http_utils import safe_request
from engine.url_validator import is_private_host
from models.enums import Category, Severity
from models.schemas import Issue, make_issue

SECRET_PATTERNS = {
    "AWS access key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "OpenAI/Stripe-style secret key": re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}"),
    "GitHub token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"),
    "Google API key": re.compile(r"AIza[0-9A-Za-z_\-]{35}"),
    "Private key block": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "Hard-coded secret assignment": re.compile(r"(?i)\b(?:api[_-]?key|secret|password|passwd|token)\b\s*[:=]\s*['\"][A-Za-z0-9_\-/+=]{12,}['\"]"),
}

HEADER_RULES: List[Tuple[str, str, Severity, str]] = [
    ("content-security-policy", "Content-Security-Policy", Severity.MEDIUM,
     "Add a Content-Security-Policy header that restricts where scripts and other resources may load from."),
    ("x-content-type-options", "X-Content-Type-Options", Severity.LOW, "Add the header `X-Content-Type-Options: nosniff`."),
    ("referrer-policy", "Referrer-Policy", Severity.LOW, "Add a header such as `Referrer-Policy: strict-origin-when-cross-origin`."),
    ("permissions-policy", "Permissions-Policy", Severity.LOW, "Add a Permissions-Policy header disabling features you do not use (camera, microphone, geolocation)."),
]


def mask(value: str) -> str:
    return value[:4] + "*" * 6 if len(value) > 4 else "****"


def scan_text_for_secrets(text: str) -> List[Tuple[str, str]]:
    found = []
    for label, rx in SECRET_PATTERNS.items():
        for m in rx.finditer(text):
            found.append((label, mask(m.group(0))))
    return found


def audit_headers_and_html(url: str, headers: Dict[str, str], html: str, skip_https_checks: bool = False) -> List[Issue]:
    issues: List[Issue] = []
    h = {k.lower(): v for k, v in headers.items()}
    scheme = urlparse(url).scheme

    if scheme != "https" and not skip_https_checks:
        issues.append(make_issue(
            title="Site is not served over HTTPS", description="The page was loaded over plain HTTP, so traffic can be read or modified in transit.",
            category=Category.SECURITY_LINKS, severity=Severity.HIGH, rule_id="security.no_https", source="security",
            key="https", page_url=url, observed=url, expected="https://",
            recommendation="Enable HTTPS (free certificates via Let's Encrypt or your host) and redirect HTTP to HTTPS."))
    if scheme == "https" and "strict-transport-security" not in h:
        issues.append(make_issue(
            title="Missing Strict-Transport-Security (HSTS) header", description="Browsers are not told to always use HTTPS for this site.",
            category=Category.SECURITY_LINKS, severity=Severity.MEDIUM, rule_id="security.missing_hsts", source="security",
            key="hsts", page_url=url, expected="Strict-Transport-Security: max-age=31536000",
            recommendation="Add `Strict-Transport-Security: max-age=31536000; includeSubDomains`."))
    for hdr, label, sev, rec in HEADER_RULES:
        if hdr not in h:
            issues.append(make_issue(
                title=f"Missing {label} header", description=f"The response does not include the {label} security header.",
                category=Category.SECURITY_LINKS, severity=sev, rule_id=f"security.missing_{hdr.replace('-', '_')}",
                source="security", key=hdr, page_url=url, expected=f"{label} header present", recommendation=rec))
    csp = h.get("content-security-policy", "")
    if "x-frame-options" not in h and "frame-ancestors" not in csp:
        issues.append(make_issue(
            title="No clickjacking protection", description="Neither X-Frame-Options nor CSP frame-ancestors is set, so the page can be embedded in a malicious frame.",
            category=Category.SECURITY_LINKS, severity=Severity.LOW, rule_id="security.missing_frame_protection",
            source="security", key="frame", page_url=url, expected="X-Frame-Options or CSP frame-ancestors",
            recommendation="Add `X-Frame-Options: DENY` or `Content-Security-Policy: frame-ancestors 'self'`."))

    soup = BeautifulSoup(html or "", "html.parser")
    if scheme == "https":
        mixed = [t for t in soup.find_all(["img", "script", "link", "iframe", "audio", "video", "source"])
                 if str(t.get("src") or t.get("href") or "").startswith("http://")]
        for t in mixed[:5]:
            ref = str(t.get("src") or t.get("href"))
            issues.append(make_issue(
                title="Mixed content", description=f"An HTTPS page loads an insecure resource: {ref[:100]}",
                category=Category.SECURITY_LINKS, severity=Severity.HIGH, rule_id="security.mixed_content",
                source="security", key=ref, page_url=url, selector=t.name, observed=ref, expected="https:// resource",
                recommendation="Load every resource over https://."))
    for a in soup.find_all("a", target="_blank"):
        rel = " ".join(a.get("rel", [])) if isinstance(a.get("rel"), list) else str(a.get("rel") or "")
        if "noopener" not in rel and "noreferrer" not in rel:
            href = str(a.get("href", ""))
            issues.append(make_issue(
                title='Link with target="_blank" lacks rel="noopener"', description="The opened page may get limited access to window.opener (modern browsers mitigate this).",
                category=Category.SECURITY_LINKS, severity=Severity.LOW, rule_id="security.unsafe_target_blank",
                source="security", key=href, page_url=url, selector=f"a[href='{href[:60]}']", observed=href,
                recommendation='Add rel="noopener noreferrer" to links that use target="_blank".'))
    return issues


def audit_credentials(url: str, html: str, script_urls: List[str]) -> List[Issue]:
    """Suspected exposure only. Evidence holds the masked value and label, never the raw secret."""
    issues: List[Issue] = []
    sources = [(url, html or "")]
    host = urlparse(url).netloc
    for s in [u for u in script_urls if urlparse(u).netloc == host][: config.MAX_SCRIPTS_SCANNED]:
        r = safe_request(s, "GET", max_bytes=config.MAX_RESPONSE_BYTES)
        if r.ok and r.status == 200:
            sources.append((s, r.body.decode("utf-8", "ignore")))
    for src_url, text in sources:
        for label, masked in scan_text_for_secrets(text):
            issues.append(make_issue(
                title="Suspected exposed credential", description=f"A value that looks like a {label} appears in a publicly served file. This is a suspected exposure, not a verified credential.",
                category=Category.SECURITY_LINKS, severity=Severity.CRITICAL, rule_id="security.exposed_credential",
                source="security", key=f"{label}|{src_url}", page_url=src_url, observed=f"{label}: {masked}",
                recommendation="Remove the secret from client-side code, rotate it immediately, and load secrets server-side from environment variables."))
    return issues


def run_security_audit(url: str, headers: Dict[str, str], html: str, script_urls: List[str]) -> List[Issue]:
    host = urlparse(url).hostname or ""
    issues = audit_headers_and_html(url, headers, html, skip_https_checks=is_private_host(host))
    issues += audit_credentials(url, html, script_urls)
    return issues
