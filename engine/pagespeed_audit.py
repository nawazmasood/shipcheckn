"""Google PageSpeed Insights API as a hosted Lighthouse (works where Node/Lighthouse is unavailable).

Google fetches the page itself, so only publicly reachable URLs can be tested."""
from __future__ import annotations

from typing import Any, Dict, List, Tuple
from urllib.parse import urlparse

import httpx

import config
from engine.lighthouse_audit import parse_lighthouse
from engine.url_validator import is_private_host
from models.schemas import Issue

PSI_ENDPOINT = "https://www.googleapis.com/pagespeedonline/v5/runPagespeed"


def run_pagespeed_audit(url: str) -> Tuple[Dict[str, Any], List[Issue]]:
    host = urlparse(url).hostname or ""
    if is_private_host(host):
        raise RuntimeError("PageSpeed Insights can only test publicly reachable URLs (not localhost/private addresses).")
    params = [("url", url), ("strategy", "mobile")] + [("category", c) for c in ("performance", "accessibility", "best-practices", "seo")]
    if config.PAGESPEED_API_KEY:
        params.append(("key", config.PAGESPEED_API_KEY))
    r = httpx.get(PSI_ENDPOINT, params=params, timeout=config.PSI_TIMEOUT_S)
    if r.status_code == 429:
        raise RuntimeError("PageSpeed Insights quota exceeded. Set PAGESPEED_API_KEY (free) to get a higher quota.")
    if r.status_code != 200:
        try:
            msg = r.json().get("error", {}).get("message", "")
        except Exception:
            msg = r.text
        raise RuntimeError(f"PageSpeed Insights error {r.status_code}: {msg[:200]}")
    lhr = r.json().get("lighthouseResult")
    if not lhr:
        raise RuntimeError("PageSpeed Insights returned no Lighthouse result.")
    return parse_lighthouse(lhr, url)
