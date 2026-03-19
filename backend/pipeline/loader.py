"""Load validated DataFrames into the SQLite database with quality tracking."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime

import pandas as pd

from backend.models.database import get_conn, get_table_columns

logger = logging.getLogger(__name__)


# ── Result Container ────────────────────────────────────────────────────────

@dataclass
class LoadResult:
    rows_attempted: int
    rows_loaded: int
    rows_rejected: int
    success: bool
    error_message: str | None = None


# ── Quality-event helpers ───────────────────────────────────────────────────

_CRITICAL_ERROR_CODES = frozenset({"ERROR_MISSING_MANDATORY"})


def _is_critical(event: dict) -> bool:
    """Return True if a quality event has CRITICAL severity."""
    return (
        event.get("severity", "").lower() == "critical"
        or event.get("error_code") in _CRITICAL_ERROR_CODES
    )


# ── Public API ──────────────────────────────────────────────────────────────

def log_quality_events(events: list, conn) -> None:
    """Bulk-insert quality events into tbQualityEvents.

    Each element of *events* must be a dict (or dict-like object) with keys
    matching the tbQualityEvents columns: job_id, source_file, target_table,
    target_column, row_index, error_code, severity, current_value,
    suggested_fix, created_at.
    """
    if not events:
        return

    insert_sql = """
        INSERT INTO tbQualityEvents
            (job_id, source_file, target_table, target_column, row_index,
             error_code, severity, current_value, suggested_fix, resolved, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
    """

    rows = []
    for ev in events:
        # Support both plain dicts and Pydantic-like objects with .dict()
        if hasattr(ev, "dict"):
            ev = ev.dict()
        elif hasattr(ev, "model_dump"):
            ev = ev.model_dump()

        rows.append((
            ev.get("job_id", ""),
            ev.get("source_file", ""),
            ev.get("target_table", ""),
            ev.get("target_column", ""),
            ev.get("row_index", 0),
            ev.get("error_code", ""),
            ev.get("severity", ""),
            ev.get("current_value"),
            ev.get("suggested_fix"),
            ev.get("created_at", datetime.utcnow().isoformat()),
        ))

    conn.executemany(insert_sql, rows)
    logger.info("Logged %d quality events to tbQualityEvents.", len(rows))


def update_job_status(
    job_id: str,
    status: str,
    rows_total: int,
    rows_loaded: int,
    rows_rejected: int,
    errors_count: int,
    warnings_count: int,
    error_message: str | None = None,
) -> None:
    """Update the tbImportJobs row for *job_id* with final load statistics."""
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE tbImportJobs
            SET status         = ?,
                rows_total     = ?,
                rows_loaded    = ?,
                rows_rejected  = ?,
                errors_count   = ?,
                warnings_count = ?,
                completed_at   = ?,
                error_message  = ?
            WHERE job_id = ?
            """,
            (
                status,
                rows_total,
                rows_loaded,
                rows_rejected,
                errors_count,
                warnings_count,
                datetime.utcnow().isoformat(),
                error_message,
                job_id,
            ),
        )
    logger.info(
        "Job %s updated: status=%s loaded=%d rejected=%d",
        job_id, status, rows_loaded, rows_rejected,
    )


def load_dataframe(
    df: pd.DataFrame,
    target_table: str,
    job_id: str,
    quality_events: list,
    batch_failure_threshold: float = 0.10,
) -> LoadResult:
    """Load a validated DataFrame into *target_table*.

    Parameters
    ----------
    df:
        The DataFrame whose rows will be inserted.
    target_table:
        SQLite table name (e.g. ``"tbInpatientCases"``).
    job_id:
        Unique import-job identifier used for tracking.
    quality_events:
        List of quality-event dicts produced by the validation stage.
        Events with ``error_code == "ERROR_MISSING_MANDATORY"`` (CRITICAL
        severity) cause the corresponding rows to be rejected.
    batch_failure_threshold:
        Maximum acceptable ratio of rejected rows.  If the rejection rate
        exceeds this value the entire batch is rolled back and a failure
        result is returned.  Defaults to ``0.10`` (10 %).

    Returns
    -------
    LoadResult
        Outcome summary including counts and success flag.
    """
    rows_attempted = len(df)

    if rows_attempted == 0:
        logger.warning("load_dataframe called with an empty DataFrame.")
        return LoadResult(
            rows_attempted=0,
            rows_loaded=0,
            rows_rejected=0,
            success=True,
        )

    # ── 1. Resolve target columns ───────────────────────────────────────
    table_columns = get_table_columns(target_table)
    if not table_columns:
        msg = f"Target table '{target_table}' does not exist or has no columns."
        logger.error(msg)
        _finalize_job(job_id, "failed", rows_attempted, 0, 0,
                      quality_events, msg)
        return LoadResult(
            rows_attempted=rows_attempted,
            rows_loaded=0,
            rows_rejected=0,
            success=False,
            error_message=msg,
        )

    target_col_names = list(table_columns.keys())

    # Columns present in both the DataFrame and the target table.
    common_columns = [c for c in target_col_names if c in df.columns]
    # Columns in the target table but missing from the DataFrame — filled
    # with NULL during insert.
    missing_columns = [c for c in target_col_names if c not in df.columns]

    if missing_columns:
        logger.info(
            "Columns in '%s' not present in DataFrame (will be NULL): %s",
            target_table, missing_columns,
        )

    skipped_columns = [c for c in df.columns if c not in table_columns]
    if skipped_columns:
        logger.info(
            "DataFrame columns not in '%s' (skipped): %s",
            target_table, skipped_columns,
        )

    # ── 2. Identify rejected rows (CRITICAL events) ────────────────────
    critical_row_indices: set[int] = set()
    for ev in quality_events:
        ev_dict = ev
        if hasattr(ev, "dict"):
            ev_dict = ev.dict()
        elif hasattr(ev, "model_dump"):
            ev_dict = ev.model_dump()

        if _is_critical(ev_dict):
            critical_row_indices.add(ev_dict.get("row_index", -1))

    # Restrict to indices that actually exist in the DataFrame.
    critical_row_indices &= set(df.index)

    rows_rejected = len(critical_row_indices)
    rows_clean = rows_attempted - rows_rejected

    # ── 3. Batch-failure check ──────────────────────────────────────────
    rejection_rate = rows_rejected / rows_attempted if rows_attempted else 0.0

    if rejection_rate > batch_failure_threshold:
        msg = (
            f"Rejection rate {rejection_rate:.1%} exceeds threshold "
            f"{batch_failure_threshold:.1%} — batch rolled back."
        )
        logger.error(msg)
        _finalize_job(job_id, "failed", rows_attempted, 0, rows_rejected,
                      quality_events, msg)
        return LoadResult(
            rows_attempted=rows_attempted,
            rows_loaded=0,
            rows_rejected=rows_rejected,
            success=False,
            error_message=msg,
        )

    # ── 4. Build the clean DataFrame and insert ─────────────────────────
    clean_df = df.drop(index=list(critical_row_indices))

    # Ensure the DataFrame has every target column (add missing ones as NULL).
    for col in missing_columns:
        clean_df[col] = None

    # Use only target-table columns, in table order.
    insert_df = clean_df[target_col_names]

    # Build INSERT OR REPLACE statement.
    placeholders = ", ".join(["?"] * len(target_col_names))
    col_list = ", ".join([f"[{c}]" for c in target_col_names])
    insert_sql = (
        f"INSERT OR REPLACE INTO [{target_table}] ({col_list}) "
        f"VALUES ({placeholders})"
    )

    rows_loaded = 0
    try:
        with get_conn() as conn:
            # Log quality events inside the same transaction so they are
            # atomically committed (or rolled back) with the data.
            log_quality_events(quality_events, conn)

            # Insert rows.  We convert each row to a tuple of Python-native
            # values so that sqlite3 receives clean types.
            batch = [
                tuple(
                    None if pd.isna(v) else v
                    for v in row
                )
                for row in insert_df.itertuples(index=False, name=None)
            ]
            conn.executemany(insert_sql, batch)
            rows_loaded = len(batch)

    except Exception as exc:
        msg = f"Database error during load: {exc}"
        logger.exception(msg)
        _finalize_job(job_id, "failed", rows_attempted, 0, rows_rejected,
                      quality_events=[], error_message=msg)
        return LoadResult(
            rows_attempted=rows_attempted,
            rows_loaded=0,
            rows_rejected=rows_rejected,
            success=False,
            error_message=msg,
        )

    # ── 5. Finalize the import job ──────────────────────────────────────
    status = "completed" if rows_rejected == 0 else "completed_with_errors"
    _finalize_job(job_id, status, rows_attempted, rows_loaded, rows_rejected,
                  quality_events)

    logger.info(
        "Load complete for job %s: %d/%d rows loaded, %d rejected.",
        job_id, rows_loaded, rows_attempted, rows_rejected,
    )

    return LoadResult(
        rows_attempted=rows_attempted,
        rows_loaded=rows_loaded,
        rows_rejected=rows_rejected,
        success=True,
    )


# ── Internal helpers ────────────────────────────────────────────────────────

def _finalize_job(
    job_id: str,
    status: str,
    rows_total: int,
    rows_loaded: int,
    rows_rejected: int,
    quality_events: list | None = None,
    error_message: str | None = None,
) -> None:
    """Compute error/warning counts and update the job record."""
    quality_events = quality_events or []

    errors_count = 0
    warnings_count = 0
    for ev in quality_events:
        ev_dict = ev
        if hasattr(ev, "dict"):
            ev_dict = ev.dict()
        elif hasattr(ev, "model_dump"):
            ev_dict = ev.model_dump()

        severity = ev_dict.get("severity", "").lower()
        code = ev_dict.get("error_code", "")
        if severity == "critical" or code in _CRITICAL_ERROR_CODES:
            errors_count += 1
        elif severity in {"high", "medium"}:
            errors_count += 1
        elif severity in {"low", "info"}:
            warnings_count += 1
        elif code.startswith("WARN_"):
            warnings_count += 1
        else:
            errors_count += 1

    update_job_status(
        job_id=job_id,
        status=status,
        rows_total=rows_total,
        rows_loaded=rows_loaded,
        rows_rejected=rows_rejected,
        errors_count=errors_count,
        warnings_count=warnings_count,
        error_message=error_message,
    )
