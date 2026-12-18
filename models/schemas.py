"""Shared Pydantic contracts. Every audit module must produce these models."""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from models.enums import Category, Severity


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ScanConfig(BaseModel):
    scan_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    target_url: str
    language: str = "en"  # "en" | "ur"
    viewports: List[str] = ["mobile", "desktop"]
    performance_engine: str = "auto"  # auto | lighthouse | pagespeed | off
    use_ai: bool = True
    authorization_confirmed: bool = False


class Evidence(BaseModel):
    source: str
    page_url: Optional[str] = None
    selector: Optional[str] = None
    viewport: Optional[str] = None
    observed_value: Optional[str] = None
    expected_value: Optional[str] = None
    details: Optional[str] = None


class AgentExplanation(BaseModel):
    issue_id: str
    language: str = "en"
    explanation: str
    why_it_matters: str
    recommended_fix: str
    retrieved_sources: List[str] = []
    generated_by: str = "fallback"  # "ollama" | "fallback"


class Issue(BaseModel):
    issue_id: str = ""
    fingerprint: str
    title: str
    description: str
    category: Category
    severity: Severity
    rule_id: str
    evidence: List[Evidence] = []
    recommendation: str = ""
    documentation_sources: List[str] = []
    fix_prompt: Optional[str] = None
    explanation: Optional[AgentExplanation] = None


class CategoryScore(BaseModel):
    category: Category
    score: Optional[float] = None
    weight: float
    issues_count: int = 0
    tested: bool = False
    coverage_status: str = "not_tested"  # full | partial | not_tested


class TestCoverage(BaseModel):
    __test__ = False  # not a pytest class
    engine_name: str
    execution_status: str  # completed | failed | skipped
    completed_checks: int = 0
    failed_checks: int = 0
    error_message: Optional[str] = None


class ScanReport(BaseModel):
    scan_id: str
    target_url: str
    created_at: datetime = Field(default_factory=_now)
    scan_status: str = "completed"  # completed | partial | failed
    language: str = "en"
    overall_score: Optional[float] = None
    verdict: str = "Incomplete"
    tested_weight_percent: float = 0.0
    category_scores: List[CategoryScore] = []
    issues: List[Issue] = []
    coverage: List[TestCoverage] = []
    screenshots: Dict[str, str] = {}
    performance_metrics: Dict[str, Any] = {}


class RetestComparison(BaseModel):
    previous_scan_id: str
    current_scan_id: str
    previous_score: Optional[float]
    current_score: Optional[float]
    score_difference: Optional[float]
    category_differences: Dict[str, Optional[float]] = {}
    resolved_issues: List[Issue] = []
    persisting_issues: List[Issue] = []
    regressed_issues: List[Issue] = []
    summary: str = ""


def make_fingerprint(rule_id: str, key: str = "") -> str:
    """Stable across scans: depends on the rule and the affected target, never on timings."""
    return hashlib.sha1(f"{rule_id}|{key}".encode()).hexdigest()[:16]


def make_issue(
    *,
    title: str,
    description: str,
    category: Category,
    severity: Severity,
    rule_id: str,
    source: str,
    key: str = "",
    recommendation: str = "",
    page_url: Optional[str] = None,
    selector: Optional[str] = None,
    viewport: Optional[str] = None,
    observed: Optional[str] = None,
    expected: Optional[str] = None,
    details: Optional[str] = None,
) -> Issue:
    ev = Evidence(
        source=source, page_url=page_url, selector=selector, viewport=viewport,
        observed_value=(observed[:300] if observed else observed),
        expected_value=expected, details=(details[:500] if details else details),
    )
    return Issue(
        fingerprint=make_fingerprint(rule_id, key or selector or ""),
        title=title, description=description, category=category, severity=severity,
        rule_id=rule_id, evidence=[ev], recommendation=recommendation,
    )
