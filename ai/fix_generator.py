"""Fix Prompt Generator (Agent 3). Deterministic template so prompts are always available (FR-13)."""
from __future__ import annotations

from typing import List

from models.schemas import Issue


def build_fix_prompt(issue: Issue, guidance: List[str]) -> str:
    ev = issue.evidence[0] if issue.evidence else None
    lines = [
        f"Fix this website issue found by ShipCheck: {issue.title}",
        "",
        f"- Severity: {issue.severity.value}",
        f"- Category: {issue.category.value}",
        f"- Rule: {issue.rule_id}",
        f"- Problem: {issue.description}",
    ]
    if ev:
        if ev.page_url:
            lines.append(f"- Page: {ev.page_url}")
        if ev.viewport:
            lines.append(f"- Viewport: {ev.viewport}")
        if ev.selector:
            lines.append(f"- Affected element/selector: {ev.selector}")
        if ev.observed_value:
            lines.append(f"- Observed: {ev.observed_value}")
        if ev.expected_value:
            lines.append(f"- Expected: {ev.expected_value}")
    if guidance:
        lines += ["", "Relevant technical guidance:"] + [f"- {g}" for g in guidance[:3]]
    lines += [
        "", "Expected outcome:",
        f"- {issue.recommendation or 'The issue no longer appears when ShipCheck re-scans the page.'}",
        "", "Instructions:",
        "- Inspect the actual source code in this repository to find where this is defined. Do NOT assume file paths or invent code.",
        "- Make the smallest change that fixes the issue and avoid unrelated refactoring.",
        "", "Verification:",
        "- Reload the page (and test the mobile viewport if relevant) and confirm the problem is gone.",
        "- Re-run ShipCheck on the same URL and confirm this issue is resolved without new regressions.",
    ]
    return "\n".join(lines)
