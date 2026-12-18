"""Bounded, SSRF-safe HTTP helper that revalidates every redirect hop."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Optional
from urllib.parse import urljoin

import httpx

import config
from engine.url_validator import is_safe_request_url

UA = "ShipCheck/2.0 (+website readiness audit)"


@dataclass
class FetchResult:
    ok: bool                      # request completed (any status)
    status: Optional[int] = None
    final_url: str = ""
    headers: Dict[str, str] = field(default_factory=dict)
    body: bytes = b""
    error: Optional[str] = None
    blocked: bool = False         # blocked by SSRF policy


def safe_request(url: str, method: str = "GET", max_bytes: int = 0,
                 client: Optional[httpx.Client] = None) -> FetchResult:
    own = client is None
    client = client or httpx.Client(timeout=config.HTTP_TIMEOUT_S, follow_redirects=False,
                                    headers={"User-Agent": UA})
    try:
        current = url
        for _ in range(config.MAX_REDIRECTS + 1):
            if not is_safe_request_url(current):
                return FetchResult(False, final_url=current, error="Blocked by SSRF policy", blocked=True)
            try:
                with client.stream(method, current) as r:
                    if r.is_redirect and r.headers.get("location"):
                        current = urljoin(current, r.headers["location"])
                        continue
                    body = b""
                    if max_bytes:
                        for chunk in r.iter_bytes():
                            body += chunk
                            if len(body) >= max_bytes:
                                body = body[:max_bytes]
                                break
                    return FetchResult(True, r.status_code, current, dict(r.headers), body)
            except httpx.HTTPError as e:
                return FetchResult(False, final_url=current, error=f"{type(e).__name__}: {e}"[:200])
        return FetchResult(False, final_url=current, error="Too many redirects")
    finally:
        if own:
            client.close()
