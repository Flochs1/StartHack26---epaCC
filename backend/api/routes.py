"""FastAPI routes for the epaCC API."""
import os
import json
import shutil
from datetime import datetime

from fastapi import APIRouter, UploadFile, File, Form, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse

from backend.models.database import get_conn, get_all_target_tables, get_table_row_count, get_table_columns
from backend.models.schemas import ImportResponse, HealthResponse, JobStatus
from backend.pipeline.orchestrator import run_pipeline, load_config

router = APIRouter()


# ── Health ─────────────────────────────────────────────────────────────────

@router.get("/health", response_model=HealthResponse)
async def health():
    config = load_config()
    return HealthResponse(
        status="ok",
        database="connected",
        llm_provider=config.get("llm", {}).get("provider", "unknown"),
    )


# ── Import ─────────────────────────────────────────────────────────────────

@router.post("/import", response_model=ImportResponse)
async def import_file(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    facility_id: str = Form("default"),
    target_table: str = Form(None),
):
    """Upload a file for import processing."""
    config = load_config()
    upload_dir = os.path.join(os.path.dirname(__file__), "..", config["pipeline"]["upload_dir"])
    os.makedirs(upload_dir, exist_ok=True)

    # Save uploaded file
    file_path = os.path.join(upload_dir, file.filename)
    with open(file_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    # Run pipeline in background
    async def _run():
        await run_pipeline(file_path, facility_id, target_table or None)

    background_tasks.add_task(_run)

    return ImportResponse(
        job_id="processing",
        status=JobStatus.PENDING,
        message=f"File '{file.filename}' accepted for import",
    )


@router.post("/import/path")
async def import_from_path(
    background_tasks: BackgroundTasks,
    file_path: str = Form(...),
    facility_id: str = Form("default"),
    target_table: str = Form(None),
):
    """Import a file from a local path (for watched folder / CLI usage)."""
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail=f"File not found: {file_path}")

    async def _run():
        await run_pipeline(file_path, facility_id, target_table or None)

    background_tasks.add_task(_run)

    return {"message": f"Import started for {os.path.basename(file_path)}"}


# ── Import Jobs ────────────────────────────────────────────────────────────

@router.get("/imports")
async def list_imports(limit: int = 50, offset: int = 0):
    """List all import jobs."""
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT * FROM tbImportJobs
               ORDER BY created_at DESC LIMIT ? OFFSET ?""",
            (limit, offset),
        ).fetchall()
        total = conn.execute("SELECT COUNT(*) AS c FROM tbImportJobs").fetchone()["c"]
    return {"total": total, "imports": [dict(r) for r in rows]}


@router.get("/imports/{job_id}")
async def get_import(job_id: str):
    """Get details for a single import job."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM tbImportJobs WHERE job_id = ?", (job_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Job not found")

        events = conn.execute(
            """SELECT error_code, severity, COUNT(*) AS cnt
               FROM tbQualityEvents WHERE job_id = ?
               GROUP BY error_code, severity ORDER BY cnt DESC""",
            (job_id,),
        ).fetchall()

    return {
        "job": dict(row),
        "error_summary": [dict(e) for e in events],
    }


# ── Quality ────────────────────────────────────────────────────────────────

@router.get("/quality")
async def quality_overview():
    """Aggregate quality metrics across all tables."""
    tables = get_all_target_tables()
    result = []

    with get_conn() as conn:
        for table in tables:
            if table.startswith("tb") and table not in ("tbImportJobs", "tbQualityEvents", "tbPendingCorrections"):
                total = get_table_row_count(table)

                # Count errors per table
                error_rows = conn.execute(
                    """SELECT COUNT(DISTINCT row_index) FROM tbQualityEvents
                       WHERE target_table = ? AND severity IN ('critical', 'high')""",
                    (table,),
                ).fetchone()[0]

                warning_rows = conn.execute(
                    """SELECT COUNT(DISTINCT row_index) FROM tbQualityEvents
                       WHERE target_table = ? AND severity IN ('medium', 'low')""",
                    (table,),
                ).fetchone()[0]

                clean = max(0, total - error_rows - warning_rows)
                completeness = (clean / total * 100) if total > 0 else 100.0

                # Error breakdown
                breakdown = conn.execute(
                    """SELECT error_code, COUNT(*) AS cnt FROM tbQualityEvents
                       WHERE target_table = ? GROUP BY error_code ORDER BY cnt DESC""",
                    (table,),
                ).fetchall()

                result.append({
                    "table_name": table,
                    "total_rows": total,
                    "clean_rows": clean,
                    "error_rows": error_rows,
                    "warning_rows": warning_rows,
                    "completeness_pct": round(completeness, 1),
                    "error_breakdown": {r["error_code"]: r["cnt"] for r in breakdown},
                })

    return {"tables": result}


@router.get("/quality/{table_name}")
async def quality_detail(table_name: str):
    """Per-column quality breakdown for a specific table."""
    with get_conn() as conn:
        columns = get_table_columns(table_name)
        details = []
        for col_name in columns:
            events = conn.execute(
                """SELECT error_code, COUNT(*) AS cnt FROM tbQualityEvents
                   WHERE target_table = ? AND target_column = ?
                   GROUP BY error_code ORDER BY cnt DESC""",
                (table_name, col_name),
            ).fetchall()
            if events:
                details.append({
                    "column": col_name,
                    "errors": {r["error_code"]: r["cnt"] for r in events},
                })

    return {"table": table_name, "columns": details}


# ── Anomalies ──────────────────────────────────────────────────────────────

@router.get("/anomalies")
async def list_anomalies(
    error_code: str = None,
    table: str = None,
    severity: str = None,
    resolved: bool = None,
    limit: int = 100,
    offset: int = 0,
):
    """List quality events / anomalies with filters."""
    query = "SELECT * FROM tbQualityEvents WHERE 1=1"
    params = []

    if error_code:
        query += " AND error_code = ?"
        params.append(error_code)
    if table:
        query += " AND target_table = ?"
        params.append(table)
    if severity:
        query += " AND severity = ?"
        params.append(severity)
    if resolved is not None:
        query += " AND resolved = ?"
        params.append(1 if resolved else 0)

    count_query = query.replace("SELECT *", "SELECT COUNT(*) AS c")

    query += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
    params_with_limit = params + [limit, offset]

    with get_conn() as conn:
        total = conn.execute(count_query, params).fetchone()["c"]
        rows = conn.execute(query, params_with_limit).fetchall()

    return {"total": total, "anomalies": [dict(r) for r in rows]}


@router.post("/anomalies/{event_id}/resolve")
async def resolve_anomaly(event_id: int):
    """Mark an anomaly as resolved."""
    with get_conn() as conn:
        conn.execute(
            "UPDATE tbQualityEvents SET resolved = 1 WHERE id = ?", (event_id,)
        )
    return {"message": "Anomaly resolved"}


# ── Corrections ────────────────────────────────────────────────────────────

@router.get("/corrections")
async def list_corrections(status: str = "pending"):
    """List pending mapping corrections."""
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM tbPendingCorrections WHERE status = ? ORDER BY created_at DESC",
            (status,),
        ).fetchall()
    return {"corrections": [dict(r) for r in rows]}


@router.post("/corrections/{correction_id}/approve")
async def approve_correction(correction_id: int):
    """Approve a mapping correction, write to rule cache, load held rows."""
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM tbPendingCorrections WHERE id = ?", (correction_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Correction not found")

        conn.execute(
            """UPDATE tbPendingCorrections
               SET status = 'approved', resolved_at = ?
               WHERE id = ?""",
            (datetime.utcnow().isoformat(), correction_id),
        )

    return {"message": "Correction approved", "mapping": dict(row)}


@router.post("/corrections/{correction_id}/reject")
async def reject_correction(correction_id: int):
    """Reject a mapping correction, discard held rows."""
    with get_conn() as conn:
        conn.execute(
            """UPDATE tbPendingCorrections
               SET status = 'rejected', resolved_at = ?
               WHERE id = ?""",
            (datetime.utcnow().isoformat(), correction_id),
        )
    return {"message": "Correction rejected"}


@router.post("/corrections/{correction_id}/override")
async def override_correction(correction_id: int, target_column: str = Form(...)):
    """Override target column for a correction, then approve."""
    with get_conn() as conn:
        conn.execute(
            """UPDATE tbPendingCorrections
               SET target_column = ?, status = 'approved', resolved_at = ?
               WHERE id = ?""",
            (target_column, datetime.utcnow().isoformat(), correction_id),
        )
    return {"message": f"Correction overridden to {target_column} and approved"}


# ── Rules ──────────────────────────────────────────────────────────────────

@router.get("/rules")
async def list_rules():
    """List all cached mapping rules."""
    config = load_config()
    rules_dir = os.path.join(os.path.dirname(__file__), "..", config["pipeline"]["rules_dir"])

    rules = []
    if os.path.exists(rules_dir):
        for fname in os.listdir(rules_dir):
            if fname.endswith(".json"):
                fpath = os.path.join(rules_dir, fname)
                with open(fpath) as f:
                    rule = json.load(f)
                rules.append(rule)

    return {"rules": rules}


@router.delete("/rules/{fingerprint}")
async def delete_rule(fingerprint: str):
    """Delete a cached rule (forces LLM re-mapping on next import)."""
    config = load_config()
    rules_dir = os.path.join(os.path.dirname(__file__), "..", config["pipeline"]["rules_dir"])
    fpath = os.path.join(rules_dir, f"{fingerprint}.json")

    if not os.path.exists(fpath):
        raise HTTPException(status_code=404, detail="Rule not found")

    os.remove(fpath)
    return {"message": f"Rule {fingerprint[:12]}... deleted"}


# ── Dashboard Data ─────────────────────────────────────────────────────────

@router.get("/dashboard/overview")
async def dashboard_overview():
    """Overview panel data: KPIs and recent imports."""
    with get_conn() as conn:
        total_imports = conn.execute("SELECT COUNT(*) AS c FROM tbImportJobs").fetchone()["c"]
        successful = conn.execute(
            "SELECT COUNT(*) AS c FROM tbImportJobs WHERE status = 'completed'"
        ).fetchone()["c"]
        pending_corrections = conn.execute(
            "SELECT COUNT(*) AS c FROM tbPendingCorrections WHERE status = 'pending'"
        ).fetchone()["c"]
        unresolved_errors = conn.execute(
            "SELECT COUNT(*) AS c FROM tbQualityEvents WHERE resolved = 0 AND severity IN ('critical', 'high')"
        ).fetchone()["c"]
        last_import = conn.execute(
            "SELECT created_at FROM tbImportJobs ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
        recent_imports = conn.execute(
            "SELECT * FROM tbImportJobs ORDER BY created_at DESC LIMIT 10"
        ).fetchall()

        # Row counts per table
        tables = get_all_target_tables()
        table_counts = {}
        for t in tables:
            if t not in ("tbImportJobs", "tbQualityEvents", "tbPendingCorrections"):
                table_counts[t] = get_table_row_count(t)

    return {
        "total_imports": total_imports,
        "successful_imports": successful,
        "pending_corrections": pending_corrections,
        "unresolved_errors": unresolved_errors,
        "last_import_at": last_import["created_at"] if last_import else None,
        "recent_imports": [dict(r) for r in recent_imports],
        "table_row_counts": table_counts,
    }


@router.get("/dashboard/sources")
async def dashboard_sources():
    """Sources panel data: imports grouped by detected format and target table."""
    with get_conn() as conn:
        by_format = conn.execute(
            """SELECT detected_format, COUNT(*) AS cnt,
                      SUM(rows_loaded) AS total_loaded,
                      SUM(rows_rejected) AS total_rejected
               FROM tbImportJobs GROUP BY detected_format"""
        ).fetchall()

        by_table = conn.execute(
            """SELECT target_table, COUNT(*) AS cnt,
                      SUM(rows_loaded) AS total_loaded
               FROM tbImportJobs WHERE target_table IS NOT NULL
               GROUP BY target_table"""
        ).fetchall()

    return {
        "by_format": [dict(r) for r in by_format],
        "by_table": [dict(r) for r in by_table],
    }
