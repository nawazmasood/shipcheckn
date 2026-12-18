"""Issue normalisation: dedupe by fingerprint, order by severity, assign stable ids (FR-09)."""
from __future__ import annotations

from typing import List

from models.enums import SEVERITY_ORDER
from models.schemas import Issue


def normalize(issues: List[Issue]) -> List[Issue]:
    merged: dict[str, Issue] = {}
    for it in issues:
        existing = merged.get(it.fingerprint)
        if existing is None:
            merged[it.fingerprint] = it
        else:
            if SEVERITY_ORDER.index(it.severity) < SEVERITY_ORDER.index(existing.severity):
                existing.severity = it.severity
            for ev in it.evidence:
                if ev not in existing.evidence:
                    existing.evidence.append(ev)
    out = sorted(merged.values(), key=lambda i: (SEVERITY_ORDER.index(i.severity), i.category.value, i.title))
    for n, it in enumerate(out, 1):
        it.issue_id = f"ISS-{n:03d}"
    return out
