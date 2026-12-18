"""SQLite persistence (FR-15)."""
from __future__ import annotations

import json
from datetime import datetime
from typing import List, Optional

from database.db import connect
from models.schemas import (AgentExplanation, CategoryScore, Evidence, Issue, ScanReport, TestCoverage)


def save_report(r: ScanReport, path=None) -> None:
    with connect(path) as con:
        con.execute("DELETE FROM scans WHERE scan_id=?", (r.scan_id,))
        con.execute(
            "INSERT INTO scans VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (r.scan_id, r.target_url, r.created_at.isoformat(), r.scan_status, r.language, r.overall_score, r.verdict,
             r.tested_weight_percent, json.dumps([c.model_dump(mode="json") for c in r.category_scores]),
             json.dumps([c.model_dump(mode="json") for c in r.coverage]), json.dumps(r.performance_metrics)))
        for i in r.issues:
            con.execute(
                "INSERT INTO issues (scan_id,issue_id,fingerprint,title,description,category,severity,rule_id,evidence,"
                "recommendation,documentation_sources,fix_prompt,explanation) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (r.scan_id, i.issue_id, i.fingerprint, i.title, i.description, i.category.value, i.severity.value, i.rule_id,
                 json.dumps([e.model_dump() for e in i.evidence]), i.recommendation, json.dumps(i.documentation_sources),
                 i.fix_prompt, i.explanation.model_dump_json() if i.explanation else None))
        for vp, p in r.screenshots.items():
            con.execute("INSERT INTO screenshots (scan_id,viewport,path) VALUES (?,?,?)", (r.scan_id, vp, p))


def _row_to_report(con, row) -> ScanReport:
    sid = row["scan_id"]
    issues = []
    for ir in con.execute("SELECT * FROM issues WHERE scan_id=? ORDER BY id", (sid,)):
        issues.append(Issue(
            issue_id=ir["issue_id"], fingerprint=ir["fingerprint"], title=ir["title"], description=ir["description"],
            category=ir["category"], severity=ir["severity"], rule_id=ir["rule_id"],
            evidence=[Evidence(**e) for e in json.loads(ir["evidence"] or "[]")], recommendation=ir["recommendation"] or "",
            documentation_sources=json.loads(ir["documentation_sources"] or "[]"), fix_prompt=ir["fix_prompt"],
            explanation=AgentExplanation.model_validate_json(ir["explanation"]) if ir["explanation"] else None))
    shots = {s["viewport"]: s["path"] for s in con.execute("SELECT viewport,path FROM screenshots WHERE scan_id=?", (sid,))}
    return ScanReport(
        scan_id=sid, target_url=row["target_url"], created_at=datetime.fromisoformat(row["created_at"]),
        scan_status=row["scan_status"], language=row["language"] or "en", overall_score=row["overall_score"],
        verdict=row["verdict"] or "Incomplete", tested_weight_percent=row["tested_weight_percent"] or 0.0,
        category_scores=[CategoryScore(**c) for c in json.loads(row["category_scores"] or "[]")],
        coverage=[TestCoverage(**c) for c in json.loads(row["coverage"] or "[]")],
        performance_metrics=json.loads(row["performance_metrics"] or "{}"), issues=issues, screenshots=shots)


def get_report(scan_id: str, path=None) -> Optional[ScanReport]:
    with connect(path) as con:
        row = con.execute("SELECT * FROM scans WHERE scan_id=?", (scan_id,)).fetchone()
        return _row_to_report(con, row) if row else None


def get_previous_report(target_url: str, before_created_at: datetime, path=None) -> Optional[ScanReport]:
    with connect(path) as con:
        row = con.execute(
            "SELECT * FROM scans WHERE target_url=? AND created_at<? AND scan_status!='failed' ORDER BY created_at DESC LIMIT 1",
            (target_url, before_created_at.isoformat())).fetchone()
        return _row_to_report(con, row) if row else None


def list_recent(limit: int = 20, path=None) -> List[dict]:
    with connect(path) as con:
        return [dict(r) for r in con.execute(
            "SELECT scan_id,target_url,created_at,scan_status,overall_score,verdict FROM scans ORDER BY created_at DESC LIMIT ?", (limit,))]
