"""Pydantic models for API requests/responses and internal data structures."""
from __future__ import annotations
from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


# ── Enums ──────────────────────────────────────────────────────────────────

class FormatType(str, Enum):
    WIDE_DESCRIPTIVE = "FORMAT_WIDE_DESCRIPTIVE"
    LONG_PIVOT = "FORMAT_LONG_PIVOT"
    SAP = "FORMAT_SAP"
    IID_TWO_ROW = "FORMAT_IID_TWO_ROW"
    BASE64 = "FORMAT_BASE64"
    UNKNOWN = "FORMAT_UNKNOWN"


class JobStatus(str, Enum):
    PENDING = "pending"
    DETECTING = "detecting"
    NORMALIZING = "normalizing"
    MAPPING = "mapping"
    VALIDATING = "validating"
    LOADING = "loading"
    COMPLETED = "completed"
    COMPLETED_WITH_ERRORS = "completed_with_errors"
    FAILED = "failed"
    AWAITING_REVIEW = "awaiting_review"


class ErrorSeverity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class ErrorCode(str, Enum):
    ERROR_MISSING_MANDATORY = "ERROR_MISSING_MANDATORY"
    ERROR_INVALID_DATE = "ERROR_INVALID_DATE"
    ERROR_CORRUPTED_NUMERIC = "ERROR_CORRUPTED_NUMERIC"
    ERROR_NEGATIVE_VALUE = "ERROR_NEGATIVE_VALUE"
    ERROR_INVALID_FLAG = "ERROR_INVALID_FLAG"
    ERROR_OUT_OF_REF_RANGE = "ERROR_OUT_OF_REF_RANGE"
    ERROR_DATE_INVERSION = "ERROR_DATE_INVERSION"
    WARN_OUTLIER_IQR = "WARN_OUTLIER_IQR"
    WARN_COLUMN_MAPPING = "WARN_COLUMN_MAPPING"
    WARN_ID_FORMAT_VARIANT = "WARN_ID_FORMAT_VARIANT"
    WARN_FUTURE_DATE = "WARN_FUTURE_DATE"
    WARN_UNREALISTIC_VALUE = "WARN_UNREALISTIC_VALUE"
    INFO_DUPLICATE_RESOLVED = "INFO_DUPLICATE_RESOLVED"
    INFO_NULL_SUBSTITUTED = "INFO_NULL_SUBSTITUTED"
    INFO_DATE_NORMALIZED = "INFO_DATE_NORMALIZED"


# ── Column Metadata (sent to LLM — no patient data) ──────────────────────

class ColumnMeta(BaseModel):
    name: str
    inferred_type: str  # "numeric", "string", "datetime", "boolean"
    sample_format: str  # structural description, not actual values
    non_null_count: int = 0
    unique_count: int = 0


# ── Mapping Result ────────────────────────────────────────────────────────

class ColumnMapping(BaseModel):
    source_column: str
    target_table: str
    target_column: str
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = ""
    status: str = "pending"  # "auto_committed", "pending_review", "rejected"


class MappingRule(BaseModel):
    schema_fingerprint: str
    mappings: list[ColumnMapping]
    confirmed_by: str = "auto"
    confirmed_at: Optional[str] = None
    import_count: int = 0


# ── Import Job ────────────────────────────────────────────────────────────

class ImportJob(BaseModel):
    job_id: str
    filename: str
    facility_id: str = "default"
    status: JobStatus = JobStatus.PENDING
    detected_format: Optional[FormatType] = None
    target_table: Optional[str] = None
    rows_total: int = 0
    rows_loaded: int = 0
    rows_rejected: int = 0
    errors_count: int = 0
    warnings_count: int = 0
    created_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
    completed_at: Optional[str] = None
    error_message: Optional[str] = None


# ── Quality Event ─────────────────────────────────────────────────────────

class QualityEvent(BaseModel):
    id: Optional[int] = None
    job_id: str
    source_file: str
    target_table: str
    target_column: str
    row_index: int
    error_code: str
    severity: str
    current_value: Optional[str] = None  # sanitized, non-PII representation
    suggested_fix: Optional[str] = None
    resolved: bool = False
    created_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


# ── API Response Models ───────────────────────────────────────────────────

class ImportResponse(BaseModel):
    job_id: str
    status: JobStatus
    message: str


class QualitySummary(BaseModel):
    table_name: str
    total_rows: int
    clean_rows: int
    error_rows: int
    warning_rows: int
    completeness_pct: float
    error_breakdown: dict[str, int] = {}


class CorrectionItem(BaseModel):
    id: int
    job_id: str
    source_column: str
    target_table: str
    target_column: str
    confidence: float
    sample_format: str
    rows_held: int
    rationale: str = ""


class HealthResponse(BaseModel):
    status: str = "ok"
    database: str = "connected"
    llm_provider: str = ""
    version: str = "1.0.0"
