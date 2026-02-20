"""SQLite database for caching scored issues."""

from __future__ import annotations

import sqlite3

from src.config import DATA_DIR, DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS issues (
    id INTEGER PRIMARY KEY,
    status TEXT,
    summary TEXT,
    description TEXT,
    lat REAL,
    lng REAL,
    address TEXT,
    created_at TEXT,
    updated_at TEXT,
    closed_at TEXT,
    acknowledged_at TEXT,
    request_type TEXT,
    department TEXT,
    html_url TEXT,
    comment_count INTEGER DEFAULT 0,
    reporter_id INTEGER,
    reporter_name TEXT
);

CREATE TABLE IF NOT EXISTS comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scf_id INTEGER,
    issue_id INTEGER NOT NULL,
    comment TEXT DEFAULT '',
    created_at TEXT,
    updated_at TEXT,
    commenter_id INTEGER,
    commenter_name TEXT,
    commenter_role TEXT,
    is_auto_generated INTEGER DEFAULT 0,
    FOREIGN KEY (issue_id) REFERENCES issues(id)
);

CREATE INDEX IF NOT EXISTS idx_comments_issue_id ON comments(issue_id);

CREATE TABLE IF NOT EXISTS issue_sentiment (
    issue_id INTEGER PRIMARY KEY,
    interaction_label TEXT,
    interaction_confidence REAL,
    interaction_reasoning TEXT,
    outcome_label TEXT,
    outcome_confidence REAL,
    outcome_reasoning TEXT,
    scored_by TEXT,
    scored_at TEXT,
    FOREIGN KEY (issue_id) REFERENCES issues(id)
);
"""


def get_db() -> sqlite3.Connection:
    """Get a database connection with WAL mode and foreign keys enabled."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """Initialize the database schema."""
    conn = get_db()
    conn.executescript(SCHEMA)
    conn.close()
