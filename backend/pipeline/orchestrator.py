"""Pipeline orchestrator — ties detect → normalize → map → validate → load."""
import uuid
import os
import traceback
from datetime import datetime

import pandas as pd
import yaml

from backend.models.database import get_conn, get_table_columns, get_all_target_tables, init_db
from backend.models.schemas import (
    ImportJob, JobStatus, FormatType, QualityEvent, ErrorSeverity, ErrorCode,
)
from backend.pipeline.detector import detect_format, read_file_to_dataframe
from backend.pipeline.normalizer import normalize_dataframe
from backend.pipeline.validator import validate_dataframe
from backend.pipeline.loader import load_dataframe, log_quality_events, update_job_status
from backend.pipeline.mapper import map_columns, infer_column_meta, compute_fingerprint


def load_config() -> dict:
    config_path = os.path.join(os.path.dirname(__file__), "..", "config", "config.yaml")
    with open(config_path) as f:
        return yaml.safe_load(f)


async def run_pipeline(
    file_path: str,
    facility_id: str = "default",
    target_table_override: str | None = None,
) -> ImportJob:
    """Execute the full import pipeline for a single file."""
    config = load_config()
    job_id = str(uuid.uuid4())[:8]
    filename = os.path.basename(file_path)
    now = datetime.utcnow().isoformat()

    job = ImportJob(
        job_id=job_id,
        filename=filename,
        facility_id=facility_id,
        status=JobStatus.PENDING,
        created_at=now,
    )

    # Register job in DB
    with get_conn() as conn:
        conn.execute(
            """INSERT INTO tbImportJobs
               (job_id, filename, facility_id, status, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (job_id, filename, facility_id, job.status.value, now),
        )

    all_quality_events: list[dict] = []

    try:
        # ── Stage 1: Detect ──────────────────────────────────────────
        job.status = JobStatus.DETECTING
        _update_status(job)

        detection = detect_format(file_path)
        job.detected_format = FormatType(detection.format_type)

        # ── Stage 2: Read + Normalize ────────────────────────────────
        job.status = JobStatus.NORMALIZING
        _update_status(job)

        df = read_file_to_dataframe(file_path, detection)
        job.rows_total = len(df)

        df, norm_events = normalize_dataframe(df, detection.format_type)
        all_quality_events.extend(_events_to_dicts(norm_events, job_id, filename))

        # ── Stage 3: Map columns ─────────────────────────────────────
        job.status = JobStatus.MAPPING
        _update_status(job)

        target_table = target_table_override
        if not target_table:
            target_table = await _auto_detect_target_table(df, detection, config)
        job.target_table = target_table

        if target_table:
            # Map source columns to target columns
            target_schema = {target_table: get_table_columns(target_table)}
            col_metas = infer_column_meta(df)
            fingerprint = compute_fingerprint([c.name for c in col_metas])

            mapping_result = await map_columns(
                col_metas, target_schema, config, fingerprint
            )

            # Rename DataFrame columns according to mapping
            rename_map = {}
            pending_corrections = []
            for m in mapping_result.mappings:
                if m.status == "auto_committed":
                    rename_map[m.source_column] = m.target_column
                elif m.status == "pending_review":
                    # Still rename but flag for review
                    rename_map[m.source_column] = m.target_column
                    pending_corrections.append(m)

            df = df.rename(columns=rename_map)

            # Store pending corrections
            if pending_corrections:
                _store_pending_corrections(pending_corrections, job_id, filename, now)
                if not target_table_override:
                    job.status = JobStatus.AWAITING_REVIEW

        # ── Stage 4: Validate ────────────────────────────────────────
        job.status = JobStatus.VALIDATING
        _update_status(job)

        if target_table:
            val_events = validate_dataframe(df, target_table, job_id, filename)
            all_quality_events.extend(_events_to_dicts(val_events, job_id, filename))

        # ── Stage 5: Load ────────────────────────────────────────────
        job.status = JobStatus.LOADING
        _update_status(job)

        if target_table:
            threshold = config.get("pipeline", {}).get("batch_failure_threshold", 0.10)
            load_result = load_dataframe(
                df, target_table, job_id, all_quality_events, threshold
            )
            job.rows_loaded = load_result.rows_loaded
            job.rows_rejected = load_result.rows_rejected

            if not load_result.success:
                job.status = JobStatus.FAILED
                job.error_message = load_result.error_message
            elif job.rows_rejected > 0:
                job.status = JobStatus.COMPLETED_WITH_ERRORS
            else:
                job.status = JobStatus.COMPLETED
        else:
            job.status = JobStatus.FAILED
            job.error_message = "Could not determine target table"

        # Count errors/warnings
        job.errors_count = sum(
            1 for e in all_quality_events
            if e.get("severity") in ("critical", "high")
        )
        job.warnings_count = sum(
            1 for e in all_quality_events
            if e.get("severity") in ("medium", "low")
        )

    except Exception as e:
        job.status = JobStatus.FAILED
        job.error_message = f"{type(e).__name__}: {str(e)}"
        traceback.print_exc()

    # ── Finalize ─────────────────────────────────────────────────────
    job.completed_at = datetime.utcnow().isoformat()

    # Persist quality events
    with get_conn() as conn:
        log_quality_events(all_quality_events, conn)

    update_job_status(
        job_id, job.status.value,
        job.rows_total, job.rows_loaded, job.rows_rejected,
        job.errors_count, job.warnings_count,
        job.error_message,
    )

    return job


async def _auto_detect_target_table(
    df: pd.DataFrame, detection, config: dict
) -> str | None:
    """Guess which target table this data belongs to based on columns."""
    cols_lower = {c.lower() for c in df.columns}

    # Lab data indicators
    lab_indicators = {"sodium", "potassium", "creatinine", "hemoglobin", "glucose",
                      "na", "k", "hb", "crp", "alt", "ast", "wbc", "inr",
                      "sodium_mmol_l", "crp_mg_l"}
    if len(cols_lower & lab_indicators) >= 3:
        return "tbImportLabsData"

    # ICD-10 indicators
    icd_indicators = {"icd10", "icd", "primary_icd10_code", "ops_codes", "ops",
                      "icd10_haupt", "primary_icd10"}
    if any(ind in c for c in cols_lower for ind in icd_indicators):
        return "tbImportIcd10Data"

    # Device motion indicators
    device_indicators = {"movement_index_0_100", "micro_movements_count",
                         "fall_event_0_1", "bed_exit_detected_0_1",
                         "accel_x_m_s2", "pressure_zone1_0_100"}
    if len(cols_lower & device_indicators) >= 2:
        if "device_id" in cols_lower or "accel_x_m_s2" in cols_lower:
            return "tbImportDevice1HzMotionData"
        return "tbImportDeviceMotionData"

    # Medication indicators
    med_indicators = {"medication_name", "medication_code_atc", "record_type",
                      "order_id", "dose", "route", "medikament", "atc_code",
                      "rec_type"}
    if len(cols_lower & med_indicators) >= 2:
        return "tbImportMedicationInpatientData"

    # Nursing indicators
    nursing_indicators = {"nursing_note_free_text", "nursingnote", "shift",
                          "report_date"}
    if len(cols_lower & nursing_indicators) >= 2:
        return "tbImportNursingDailyReportsData"

    # epaAC assessment data (IID codes)
    iid_pattern_count = sum(1 for c in df.columns if c.startswith(("E0_I_", "E2_I_", "coE0I", "coE2I")))
    if iid_pattern_count >= 5:
        return "tbImportAcData"

    # SAP format
    if detection.format_type == FormatType.SAP.value:
        return "tbImportAcData"

    # Long pivot
    if detection.format_type == FormatType.LONG_PIVOT.value:
        return "tbImportAcData"

    return None


def _update_status(job: ImportJob):
    """Quick status update in DB."""
    with get_conn() as conn:
        conn.execute(
            "UPDATE tbImportJobs SET status=?, detected_format=?, target_table=? WHERE job_id=?",
            (job.status.value, job.detected_format.value if job.detected_format else None,
             job.target_table, job.job_id),
        )


def _events_to_dicts(events: list, job_id: str, filename: str) -> list[dict]:
    """Convert QualityEvent-like objects to dicts for bulk insert."""
    result = []
    for e in events:
        if isinstance(e, dict):
            e.setdefault("job_id", job_id)
            e.setdefault("source_file", filename)
            result.append(e)
        else:
            d = e.model_dump() if hasattr(e, "model_dump") else e.__dict__
            d.setdefault("job_id", job_id)
            d.setdefault("source_file", filename)
            result.append(d)
    return result


def _store_pending_corrections(corrections, job_id, filename, now):
    """Insert pending corrections into the DB for the review queue."""
    with get_conn() as conn:
        for m in corrections:
            conn.execute(
                """INSERT INTO tbPendingCorrections
                   (job_id, source_column, target_table, target_column,
                    confidence, sample_format, rationale, status, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?)""",
                (job_id, m.source_column, m.target_table, m.target_column,
                 m.confidence, m.sample_format if hasattr(m, "sample_format") else "",
                 m.rationale, now),
            )
