"""Retest Analyst (Agent 4). Pure comparison on stable fingerprints; nothing is invented (FR-16)."""
from __future__ import annotations

from models.enums import SEVERITY_ORDER
from models.schemas import RetestComparison, ScanReport


def compare_reports(prev: ScanReport, cur: ScanReport) -> RetestComparison:
    p = {i.fingerprint: i for i in prev.issues}
    c = {i.fingerprint: i for i in cur.issues}
    resolved = [p[f] for f in p if f not in c]
    persisting = [c[f] for f in c if f in p]
    regressed = [c[f] for f in c if f not in p]
    for f in c:  # same issue but worse severity counts as a regression too
        if f in p and SEVERITY_ORDER.index(c[f].severity) < SEVERITY_ORDER.index(p[f].severity):
            regressed.append(c[f])
    diff = None if prev.overall_score is None or cur.overall_score is None else round(cur.overall_score - prev.overall_score, 1)
    pc = {s.category.value: s.score for s in prev.category_scores}
    cc = {s.category.value: s.score for s in cur.category_scores}
    cat_diff = {k: (None if pc.get(k) is None or cc.get(k) is None else round(cc[k] - pc[k], 1)) for k in cc}
    if diff is None:
        head = "Scores are not directly comparable because one scan was incomplete."
    elif diff > 0:
        head = f"Score improved by {diff} points ({prev.overall_score} to {cur.overall_score})."
    elif diff < 0:
        head = f"Score dropped by {abs(diff)} points ({prev.overall_score} to {cur.overall_score})."
    else:
        head = f"Score is unchanged at {cur.overall_score}."
    summary = f"{head} {len(resolved)} issue(s) resolved, {len(persisting)} persisting, {len(regressed)} new or worsened."
    return RetestComparison(previous_scan_id=prev.scan_id, current_scan_id=cur.scan_id, previous_score=prev.overall_score,
                            current_score=cur.overall_score, score_difference=diff, category_differences=cat_diff,
                            resolved_issues=resolved, persisting_issues=persisting, regressed_issues=regressed, summary=summary)
