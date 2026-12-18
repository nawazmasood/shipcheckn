import sqlite3
from contextlib import contextmanager

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS scans (
  scan_id TEXT PRIMARY KEY, target_url TEXT NOT NULL, created_at TEXT NOT NULL, scan_status TEXT NOT NULL,
  language TEXT, overall_score REAL, verdict TEXT, tested_weight_percent REAL,
  category_scores TEXT, coverage TEXT, performance_metrics TEXT
);
CREATE TABLE IF NOT EXISTS issues (
  id INTEGER PRIMARY KEY AUTOINCREMENT, scan_id TEXT NOT NULL REFERENCES scans(scan_id) ON DELETE CASCADE,
  issue_id TEXT, fingerprint TEXT NOT NULL, title TEXT, description TEXT, category TEXT, severity TEXT, rule_id TEXT,
  evidence TEXT, recommendation TEXT, documentation_sources TEXT, fix_prompt TEXT, explanation TEXT
);
CREATE TABLE IF NOT EXISTS screenshots (
  id INTEGER PRIMARY KEY AUTOINCREMENT, scan_id TEXT NOT NULL REFERENCES scans(scan_id) ON DELETE CASCADE,
  viewport TEXT, path TEXT
);
CREATE INDEX IF NOT EXISTS idx_scans_url ON scans(target_url, created_at);
CREATE INDEX IF NOT EXISTS idx_issues_scan ON issues(scan_id);
CREATE INDEX IF NOT EXISTS idx_issues_fp ON issues(fingerprint);
"""


@contextmanager
def connect(path=None):
    p = path or config.DB_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    try:
        con.executescript(SCHEMA)
        yield con
        con.commit()
    finally:
        con.close()
