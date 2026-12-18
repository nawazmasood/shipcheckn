"""URL validation and SSRF protection (FR-01, section 11.1).

NOTE: application-level DNS checks cannot fully stop DNS rebinding. For deployment, also
restrict egress at the network level (see README).
"""
from __future__ import annotations

import ipaddress
import socket
from dataclasses import dataclass
from functools import lru_cache
from typing import Optional
from urllib.parse import urlparse

import config


@dataclass
class ValidationResult:
    ok: bool
    reason: str = ""
    url: str = ""


def _allow_private() -> bool:
    return config.ALLOW_PRIVATE


def _ip_is_public(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_global  # False for private, loopback, link-local, reserved, multicast...


def resolve_host(host: str) -> list[str]:
    infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    return sorted({i[4][0] for i in infos})


def is_private_host(host: str) -> bool:
    """True when host is localhost / resolves to a non-public address (used to skip HTTPS checks)."""
    try:
        return any(not _ip_is_public(ip) for ip in resolve_host(host))
    except Exception:
        return False


def validate_url(url: str) -> ValidationResult:
    url = (url or "").strip()
    if not url:
        return ValidationResult(False, "Please enter a URL.")
    if "://" not in url:
        url = "https://" + url
    try:
        p = urlparse(url)
    except Exception:
        return ValidationResult(False, "The URL could not be parsed.")
    if p.scheme not in ("http", "https"):
        return ValidationResult(False, "Only http:// and https:// URLs are allowed.")
    if not p.hostname:
        return ValidationResult(False, "The URL has no hostname.")
    if p.username or p.password:
        return ValidationResult(False, "URLs with embedded credentials are not allowed.")
    try:
        port = p.port or (443 if p.scheme == "https" else 80)
    except ValueError:
        return ValidationResult(False, "The URL has an invalid port.")
    if not _allow_private() and port not in config.ALLOWED_PORTS:
        return ValidationResult(False, f"Port {port} is not allowed.")
    try:
        ips = resolve_host(p.hostname)
    except Exception:
        return ValidationResult(False, "The hostname could not be resolved (DNS failure).")
    if not _allow_private():
        bad = [ip for ip in ips if not _ip_is_public(ip)]
        if bad:
            return ValidationResult(False, "Localhost, private and reserved network addresses are blocked.")
    return ValidationResult(True, "", url)


@lru_cache(maxsize=512)
def _cached_host_ok(host: str, allow_private: bool) -> bool:
    try:
        ips = resolve_host(host)
    except Exception:
        return False
    return allow_private or all(_ip_is_public(ip) for ip in ips)


def is_safe_request_url(url: str) -> bool:
    """Used for every browser sub-request, redirect hop and link check."""
    try:
        p = urlparse(url)
    except Exception:
        return False
    if p.scheme in ("data", "blob", "about"):
        return True
    if p.scheme not in ("http", "https") or not p.hostname:
        return False
    return _cached_host_ok(p.hostname, _allow_private())
