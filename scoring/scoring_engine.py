"""Deterministic readiness scoring (FR-10). AI never touches these numbers."""
from __future__ import annotations

from typing import List, Optional, Tuple

from models.enums import Category, Severity
from models.schemas import CategoryScore, Issue, TestCoverage

WEIGHTS = {c: 20.0 for c in Category}
DEDUCTIONS = {Severity.CRITICAL: 10.0, Severity.HIGH: 5.0, Severity.MEDIUM: 2.0, Severity.LOW: 0.5, Severity.INFO: 0.0}
CATEGORY_ENGINES = {
    Category.MOBILE_UX: ["browser"],
    Category.PERFORMANCE: ["lighthouse"],
    Category.ACCESSIBILITY: ["accessibility"],
    Category.SECURITY_LINKS: ["security", "links"],
    Category.SEO_CONTENT: ["seo", "html"],
}
PARTIAL_CAP = 89.0  # a category with a failed engine can never look perfect


def verdict(score: Optional[float]) -> str:
    if score is None:
        return "Incomplete"
    return "Ship It!" if score >= 90 else "Almost Ready" if score >= 75 else "Needs Fixes"


def calculate_scores(issues: List[Issue], coverage: List[TestCoverage]) -> Tuple[List[CategoryScore], Optional[float], float]:
    status = {c.engine_name: c.execution_status for c in coverage}
    scores: List[CategoryScore] = []
    for cat in Category:
        engines = CATEGORY_ENGINES[cat]
        done = [e for e in engines if status.get(e) == "completed"]
        cat_issues = [i for i in issues if i.category == cat]
        cs = CategoryScore(category=cat, weight=WEIGHTS[cat], issues_count=len(cat_issues))
        if not done:
            cs.coverage_status = "not_tested"
        else:
            raw = 100.0 - sum(DEDUCTIONS[i.severity] for i in cat_issues)
            raw = max(0.0, min(100.0, raw))
            cs.tested = True
            cs.coverage_status = "full" if len(done) == len(engines) else "partial"
            cs.score = round(min(raw, PARTIAL_CAP) if cs.coverage_status == "partial" else raw, 1)
        scores.append(cs)
    tested = [s for s in scores if s.tested]
    total_w = sum(s.weight for s in scores)
    if not tested:
        return scores, None, 0.0
    tw = sum(s.weight for s in tested)
    overall = round(sum(s.score * s.weight for s in tested) / tw, 1)
    return scores, overall, round(tw / total_w * 100, 1)
