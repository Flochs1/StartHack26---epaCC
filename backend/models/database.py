"""Database connection manager and metadata tables for import tracking."""
import sqlite3
import os
from contextlib import contextmanager

_db_path: str | None = None


def init_db(path: str):
    """Initialize the database path and create metadata tables."""
    global _db_path
    _db_path = os.path.abspath(path)
    with get_conn() as conn:
        conn.executescript(_META_SCHEMA)


@contextmanager
def get_conn():
    """Yield a SQLite connection with WAL mode for concurrent reads."""
    conn = sqlite3.connect(_db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_table_columns(table_name: str) -> dict[str, str]:
    """Return {column_name: data_type} for a table."""
    with get_conn() as conn:
        rows = conn.execute(f"PRAGMA table_info([{table_name}])").fetchall()
    return {row["name"]: row["type"] for row in rows}


def get_all_target_tables() -> list[str]:
    """Return names of all import target tables (tb* prefix)."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'tb%' ORDER BY name"
        ).fetchall()
    return [r["name"] for r in rows]


def get_table_row_count(table_name: str) -> int:
    with get_conn() as conn:
        return conn.execute(f"SELECT COUNT(*) AS c FROM [{table_name}]").fetchone()["c"]


_META_SCHEMA = """
-- Import jobs tracking
CREATE TABLE IF NOT EXISTS tbImportJobs (
    job_id          TEXT PRIMARY KEY,
    filename        TEXT NOT NULL,
    facility_id     TEXT DEFAULT 'default',
    status          TEXT DEFAULT 'pending',
    detected_format TEXT,
    target_table    TEXT,
    rows_total      INTEGER DEFAULT 0,
    rows_loaded     INTEGER DEFAULT 0,
    rows_rejected   INTEGER DEFAULT 0,
    errors_count    INTEGER DEFAULT 0,
    warnings_count  INTEGER DEFAULT 0,
    created_at      TEXT NOT NULL,
    completed_at    TEXT,
    error_message   TEXT
);

-- Quality events log
CREATE TABLE IF NOT EXISTS tbQualityEvents (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id          TEXT NOT NULL,
    source_file     TEXT NOT NULL,
    target_table    TEXT NOT NULL,
    target_column   TEXT NOT NULL,
    row_index       INTEGER NOT NULL,
    error_code      TEXT NOT NULL,
    severity        TEXT NOT NULL,
    current_value   TEXT,
    suggested_fix   TEXT,
    resolved        INTEGER DEFAULT 0,
    created_at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_qe_job ON tbQualityEvents(job_id);
CREATE INDEX IF NOT EXISTS idx_qe_error ON tbQualityEvents(error_code);
CREATE INDEX IF NOT EXISTS idx_qe_table ON tbQualityEvents(target_table);
CREATE INDEX IF NOT EXISTS idx_qe_severity ON tbQualityEvents(severity);

-- Pending corrections (low-confidence mappings)
CREATE TABLE IF NOT EXISTS tbPendingCorrections (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id          TEXT NOT NULL,
    source_column   TEXT NOT NULL,
    target_table    TEXT NOT NULL,
    target_column   TEXT NOT NULL,
    confidence      REAL NOT NULL,
    sample_format   TEXT,
    rows_held       INTEGER DEFAULT 0,
    rationale       TEXT,
    status          TEXT DEFAULT 'pending',
    created_at      TEXT NOT NULL,
    resolved_at     TEXT
);

CREATE INDEX IF NOT EXISTS idx_pc_status ON tbPendingCorrections(status);
"""
