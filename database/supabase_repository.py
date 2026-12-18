"""Supabase persistence over the PostgREST/Storage HTTP APIs (no extra dependency).

One row per scan in `scans` (report stored as jsonb); screenshots go to a public Storage bucket."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

import httpx

import config
from models.schemas import ScanReport

TIMEOUT = 20


def _base() -> str:
    """Project root URL. Tolerates a pasted '/rest/v1' (or '/rest/v1/') suffix and stray whitespace/quotes."""
    url = config.SUPABASE_URL.strip().strip("\"'").rstrip("/")
    for suffix in ("/rest/v1", "/storage/v1"):
        if url.endswith(suffix):
            url = url[: -len(suffix)].rstrip("/")
    return url


def _headers(extra: Optional[dict] = None) -> dict:
    h = {"apikey": config.SUPABASE_KEY, "Authorization": f"Bearer {config.SUPABASE_KEY}"}
    h.update(extra or {})
    return h


def _upload_screenshots(report: ScanReport) -> Dict[str, str]:
    urls: Dict[str, str] = {}
    for vp, path in report.screenshots.items():
        if path.startswith("http"):
            urls[vp] = path
            continue
        urls[vp] = path  # fall back to the local path if the upload fails
        try:
            name = f"{report.scan_id}_{vp}.png"
            r = httpx.post(f"{_base()}/storage/v1/object/{config.SUPABASE_BUCKET}/{name}", content=Path(path).read_bytes(),
                           headers=_headers({"Content-Type": "image/png", "x-upsert": "true"}), timeout=30)
            if r.status_code in (200, 201):
                urls[vp] = f"{_base()}/storage/v1/object/public/{config.SUPABASE_BUCKET}/{name}"
        except Exception:
            pass
    return urls


def save_report(r: ScanReport, path=None) -> None:
    stored = r.model_copy(update={"screenshots": _upload_screenshots(r)})
    row = {"scan_id": r.scan_id, "target_url": r.target_url, "created_at": r.created_at.isoformat(),
           "scan_status": r.scan_status, "overall_score": r.overall_score, "verdict": r.verdict,
           "report": json.loads(stored.model_dump_json())}
    resp = httpx.post(f"{_base()}/rest/v1/scans?on_conflict=scan_id", json=row, timeout=TIMEOUT,
                      headers=_headers({"Content-Type": "application/json", "Prefer": "resolution=merge-duplicates,return=minimal"}))
    resp.raise_for_status()


def _select(params: dict) -> list:
    r = httpx.get(f"{_base()}/rest/v1/scans", params=params, headers=_headers(), timeout=TIMEOUT)
    r.raise_for_status()
    return r.json()


def get_report(scan_id: str, path=None) -> Optional[ScanReport]:
    rows = _select({"scan_id": f"eq.{scan_id}", "select": "report", "limit": "1"})
    return ScanReport.model_validate(rows[0]["report"]) if rows else None


def get_previous_report(target_url: str, before_created_at: datetime, path=None) -> Optional[ScanReport]:
    rows = _select({"target_url": f"eq.{target_url}", "created_at": f"lt.{before_created_at.isoformat()}",
                    "scan_status": "neq.failed", "order": "created_at.desc", "limit": "1", "select": "report"})
    return ScanReport.model_validate(rows[0]["report"]) if rows else None


def list_recent(limit: int = 20, path=None) -> List[dict]:
    return _select({"select": "scan_id,target_url,created_at,scan_status,overall_score,verdict",
                    "order": "created_at.desc", "limit": str(limit)})
