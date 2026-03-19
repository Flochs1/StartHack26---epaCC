"""
Normalizer module for healthcare data cleaning and standardization.

Handles all error types found in incoming CSV data:
- Null equivalents (NULL, Missing, unknow, N/A, NaN, whitespace-only)
- Corrupted numerics (trailing garbage chars like 1.12ss, 5@, 0#)
- Inconsistent date formats (ISO, European, US readable, compact, underscore, etc.)
- Varied case/patient ID formats (CASE-0135, case_0135, PAT-7177, patientnr0095, etc.)
- IID code normalization (E2_I_226 -> E2I226)
- Impossible dates (month > 12, day = 0, 00/00/0000, 99.99.9999)
- German comma decimals (23,7 -> 23.7)

All normalizations create QualityEvent records for traceability.
No rows are dropped here -- flagging only. Row dropping happens at the loader stage.
"""

from __future__ import annotations

import math
import re
from datetime import datetime
from typing import Any, Optional

import pandas as pd

from backend.models.schemas import ErrorCode, ErrorSeverity, QualityEvent


# ---------------------------------------------------------------------------
# Null-equivalent patterns (case-insensitive)
# ---------------------------------------------------------------------------

_NULL_EQUIVALENTS = {
    "null", "missing", "unknow", "unknown", "nan", "n/a", "na",
    "none", "nil", "-", "--", "---",
}


def replace_null_equivalents(value: Any) -> Any | None:
    """Replace common null-equivalent strings with None.

    Matches (case-insensitive): NULL, Missing, unknow, unknown, NaN, N/A, NA,
    None, nil, whitespace-only strings, and dash placeholders.
    """
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if not isinstance(value, str):
        return value
    stripped = value.strip()
    if stripped == "" or stripped.lower() in _NULL_EQUIVALENTS:
        return None
    return value


# ---------------------------------------------------------------------------
# Case ID normalization
# ---------------------------------------------------------------------------

_CASE_PREFIX_RE = re.compile(
    r"^[Cc][Aa][Ss][Ee][\-_\s]*0*",   # CASE-, case_, CASE , etc. + leading zeros
)

_TRAILING_GARBAGE_RE = re.compile(r"[\-_]?\d{2}$")  # e.g. -01, -02 suffix on case IDs


def normalize_case_id(value: Any) -> int | None:
    """Normalize a case ID to a plain integer.

    Handles formats:
        CASE-0135-01  -> 135
        CASE_0022     -> 22
        case-0078     -> 78
        C_0001        -> 1
        99            -> 99
        CASE-0014-01# -> 14
        n/a           -> None

    Strips prefixes, leading zeros, and trailing encounter suffixes (-01, -02).
    """
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and math.isnan(value):
            return None
        return int(value)

    s = str(value).strip()
    if not s:
        return None

    # Check for null equivalents first
    if s.lower() in _NULL_EQUIVALENTS:
        return None

    # Strip garbage characters from the whole string
    s = re.sub(r"[^\w\-]", "", s)

    # Strip common prefixes: CASE-, case_, C_, etc.
    s = re.sub(r"^[Cc](?:[Aa][Ss][Ee])?[\-_\s]*", "", s)

    # Strip leading zeros
    s = s.lstrip("0")

    if not s:
        return None

    # Try to extract the first numeric group (the case number)
    m = re.search(r"(\d+)", s)
    if m:
        return int(m.group(1))

    return None


# ---------------------------------------------------------------------------
# Patient ID normalization
# ---------------------------------------------------------------------------

_PAT_PREFIX_RE = re.compile(
    r"^(?:pat(?:ient)?(?:nr|_id)?|PAT)[\-_\s]*0*",
    re.IGNORECASE,
)


def normalize_patient_id(value: Any) -> str | None:
    """Normalize a patient ID to just the numeric part as a string.

    Handles formats:
        PAT-7177      -> "7177"
        patientnr0095 -> "95"
        PAT_0056      -> "56"
        pat-00078     -> "78"
        PAT-0018      -> "18"
        PAT_0013      -> "13"  (with trailing space)
        000135        -> "135"
        000054%       -> "54"
        n/a           -> None
        NULL          -> None
        <empty>       -> None
        missing       -> None
        206205        -> "206205"
        180325        -> "180325"

    Returns the bare numeric string with leading zeros stripped, or None.
    """
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and math.isnan(value):
            return None
        return str(int(value))

    s = str(value).strip()
    if not s:
        return None

    # Check for null equivalents
    if s.lower() in _NULL_EQUIVALENTS:
        return None

    # Strip garbage characters (%, #, @, etc.) but keep alphanumerics, -, _
    s_clean = re.sub(r"[^A-Za-z0-9\-_]", "", s)

    # Strip known prefixes
    s_clean = _PAT_PREFIX_RE.sub("", s_clean)

    # Strip any remaining leading zeros
    s_clean = s_clean.lstrip("0")

    if not s_clean:
        return None

    # Extract numeric part
    m = re.search(r"(\d+)", s_clean)
    if m:
        return m.group(1)

    return None


# ---------------------------------------------------------------------------
# Date parsing
# ---------------------------------------------------------------------------

_DATE_FORMATS = [
    # ISO 8601
    "%Y-%m-%d",
    # European dot-separated
    "%d.%m.%Y",
    # US readable with abbreviated month
    "%d-%b-%Y",       # 29-Jan-2025
    "%b %d %Y",       # Mar 02 2025, Jan 31 2026
    "%d %b %Y",       # 02 Mar 2025 (alternate order)
    # Year-month-day with abbreviated month
    "%Y-%b-%d",       # 2025-Feb-02, 2025-May-08, 2026-Jan-30
    # US slash format
    "%m/%d/%Y",       # 07/13/2025, 12/19/2025
    # Period-separated year-first
    "%Y.%m.%d",       # 2025.08.19
    # Slash year-first
    "%Y/%m/%d",       # 2025/05/18
    # Month-name day-year
    "%b %d, %Y",      # Jan 31, 2026
    # Datetime with time component (strip time before matching)
    "%Y-%m-%d %H:%M:%S",
]


def _try_parse_compact_int(s: str) -> datetime | None:
    """Parse compact integer dates like 20260119, 20250601."""
    if not re.match(r"^\d{8}$", s):
        return None
    try:
        return datetime.strptime(s, "%Y%m%d")
    except ValueError:
        return None


def _try_parse_underscore(s: str) -> datetime | None:
    """Parse underscore-separated dates like 29_11_2025, 01_01_2026, 16_01_2026."""
    m = re.match(r"^(\d{1,2})_(\d{1,2})_(\d{4})$", s)
    if not m:
        return None
    day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        return datetime(year, month, day)
    except ValueError:
        return None


def _is_impossible_date(dt: datetime) -> bool:
    """Reject dates with year < 1900 or > 2099."""
    return dt.year < 1900 or dt.year > 2099


def _is_sentinel_date(s: str) -> bool:
    """Detect sentinel/placeholder dates like 00/00/0000, 99.99.9999."""
    cleaned = re.sub(r"[\.\/\-_]", "", s)
    if cleaned in ("00000000", "99999999"):
        return True
    return False


def parse_date(value: Any) -> str | None:
    """Parse a date string in various formats and return ISO 8601 (YYYY-MM-DD).

    Supported formats:
        - ISO 8601: 2025-06-12
        - European: 29.10.2025, 08.07.2025
        - US readable: 08-Jul-2025, Mar 02 2025
        - Compact integer: 20260119
        - Underscore-separated: 29_11_2025, 01_01_2026, 16_01_2026
        - Slash variants: 05-Jan-2026, 2026-Feb-02
        - German slash: 07/13/2025
        - Period-separated with year first: 2025.08.19

    Returns ISO 8601 string or None if unparseable / impossible.
    """
    if value is None:
        return None

    if isinstance(value, datetime):
        if _is_impossible_date(value):
            return None
        return value.strftime("%Y-%m-%d")

    if isinstance(value, (int, float)):
        if isinstance(value, float) and math.isnan(value):
            return None
        # Compact integer date like 20260119
        s = str(int(value))
        result = _try_parse_compact_int(s)
        if result and not _is_impossible_date(result):
            return result.strftime("%Y-%m-%d")
        return None

    s = str(value).strip()
    if not s:
        return None

    # Check for null equivalents
    if s.lower() in _NULL_EQUIVALENTS:
        return None

    # Strip trailing garbage characters (but keep date-relevant chars)
    s = re.sub(r"[#@$%^&*!ßäöü]+$", "", s).strip()
    # Also strip leading garbage
    s = re.sub(r"^[#@$%^&*!ßäöü]+", "", s).strip()

    if not s:
        return None

    # Detect sentinel dates
    if _is_sentinel_date(s):
        return None

    # Try compact integer first (before other formats might misinterpret)
    result = _try_parse_compact_int(s)
    if result:
        if _is_impossible_date(result):
            return None
        return result.strftime("%Y-%m-%d")

    # Try underscore-separated
    result = _try_parse_underscore(s)
    if result:
        if _is_impossible_date(result):
            return None
        return result.strftime("%Y-%m-%d")

    # Try standard datetime formats
    for fmt in _DATE_FORMATS:
        try:
            dt = datetime.strptime(s, fmt)
            if _is_impossible_date(dt):
                return None
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue

    # Try handling datetime strings with time component (e.g. "2025-07-08 12:00:00@")
    # by stripping time after a space
    if " " in s:
        date_part = s.split(" ")[0].strip()
        date_result = parse_date(date_part)
        if date_result:
            return date_result

        # Also try combining first two parts for "Mar 02 2025" style
        # (already handled above, but just in case of extra spaces)

    return None


# ---------------------------------------------------------------------------
# Numeric cleaning
# ---------------------------------------------------------------------------

def clean_numeric(value: Any) -> float | None:
    """Clean a numeric value by stripping garbage characters.

    Handles:
        - German comma decimals: 23,7 -> 23.7
        - Trailing garbage: 1.12ss -> 1.12, 11.42ae -> 11.42, 5@ -> 5.0, 0# -> 0.0
        - Leading/trailing whitespace
        - Null equivalents -> None
        - Already numeric types pass through

    Returns float or None if not parseable.
    """
    if value is None:
        return None

    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value

    if isinstance(value, int):
        return float(value)

    s = str(value).strip()
    if not s:
        return None

    # Check for null equivalents
    if s.lower() in _NULL_EQUIVALENTS:
        return None

    # Replace German comma decimal with period (only if there's exactly one comma
    # and no period, to distinguish from thousands separators)
    if "," in s and "." not in s:
        s = s.replace(",", ".")

    # Strip non-numeric chars except period, minus, plus
    # Strategy: keep the numeric prefix (including negative sign)
    # Find the longest valid numeric prefix
    m = re.match(r"^([+-]?\d*\.?\d+)", s)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            pass

    # Fallback: strip all non-numeric characters except . and -
    cleaned = re.sub(r"[^\d.\-]", "", s)
    if cleaned and cleaned not in (".", "-", "-."):
        try:
            return float(cleaned)
        except ValueError:
            pass

    return None


# ---------------------------------------------------------------------------
# IID code normalization
# ---------------------------------------------------------------------------

def normalize_iid_code(code: str) -> str:
    """Normalize an IID code by stripping underscores and extracting the primary code.

    Examples:
        E2_I_226                              -> E2I226
        E2_I_222 (E3_I_0889)(STRING)          -> E2I222
        E0_I_003 (E0_I_0298)(STRING)          -> E0I003
        E2_I_052 (E3_I_0196)(STRING)_1        -> E2I052
    """
    if not code:
        return code

    s = code.strip()

    # Extract the first IID code (before any space, parenthesis, etc.)
    # Pattern: letter(s) + digit(s) + _I_ + digit(s)
    m = re.match(r"([A-Za-z]\d+)_([A-Za-z])_(\d+)", s)
    if m:
        return f"{m.group(1)}{m.group(2)}{m.group(3)}"

    # If no underscore pattern found, just strip underscores from first token
    first_token = s.split(" ")[0].split("(")[0].strip()
    return first_token.replace("_", "")


# ---------------------------------------------------------------------------
# Quality event helpers
# ---------------------------------------------------------------------------

def _make_event(
    job_id: str,
    source_file: str,
    target_table: str,
    target_column: str,
    row_index: int,
    error_code: ErrorCode,
    severity: ErrorSeverity,
    current_value: Any = None,
    suggested_fix: Any = None,
) -> QualityEvent:
    """Create a QualityEvent with sanitized string values."""
    return QualityEvent(
        job_id=job_id,
        source_file=source_file,
        target_table=target_table,
        target_column=target_column,
        row_index=row_index,
        error_code=error_code.value,
        severity=severity.value,
        current_value=str(current_value)[:200] if current_value is not None else None,
        suggested_fix=str(suggested_fix)[:200] if suggested_fix is not None else None,
    )


# ---------------------------------------------------------------------------
# Column classification helpers
# ---------------------------------------------------------------------------

_DATE_COLUMN_PATTERNS = re.compile(
    r"(dat|date|datum|zeit|time|aufnahme|entlass|start|stop|spec)"
    r"|(_dt$)|(_dt_)",
    re.IGNORECASE,
)

_NUMERIC_COLUMN_PATTERNS = re.compile(
    r"(age|alter|dosis|dose|tage|days|gewicht|weight|groesse|height|"
    r"bmi|index|count|magnitude|minutes|movement|micro|"
    r"sodium|potassium|creat|egfr|gluc|hemo|wbc|plt|platelet|"
    r"crp|alt_|ast_|bili|albumin|inr|lactat|"
    r"_low$|_high$|_ref_|_mmol|_mg|_g_|_U_L|_10e9|"
    r"na_low|na_high|k_low|k_high|"
    r"Na$|^K$|Creat$|eGFR$|Gluc$|Hb$|WBC$|PLT$|CRP$|ALT$|AST$|Bili$|Alb$|INR$|Lact$|"
    r"verweildauer|ref_low|ref_high|spi|ssi|sfi|"
    r"pov|hev|wbv|cpv|asv|sov|egv|alv|biv|inv|lav|crv|glv|plv|abv|"
    r"pol|poh|hel|heh|wbl|wbh|cpl|cph|asl|ash|sol|soh|egl|egh|all|alh|bil|bih|inl|inh|lal|lah|crl|crh|gll|glh|pll|plh|abl|abh)",
    re.IGNORECASE,
)

_ID_COLUMN_PATTERNS = re.compile(
    r"(case_?id|fall_?nr|pat_?id|patient_?id|enc_?id|order_?id|uuid|pid)",
    re.IGNORECASE,
)

_CASE_ID_PATTERNS = re.compile(
    r"(case_?id|fall_?nr|^cas$)",
    re.IGNORECASE,
)

_PATIENT_ID_PATTERNS = re.compile(
    r"(pat_?id|patient_?id|^pid$|^pat$)",
    re.IGNORECASE,
)


def _is_date_column(col_name: str) -> bool:
    return bool(_DATE_COLUMN_PATTERNS.search(col_name))


def _is_numeric_column(col_name: str) -> bool:
    return bool(_NUMERIC_COLUMN_PATTERNS.search(col_name))


def _is_case_id_column(col_name: str) -> bool:
    return bool(_CASE_ID_PATTERNS.search(col_name))


def _is_patient_id_column(col_name: str) -> bool:
    return bool(_PATIENT_ID_PATTERNS.search(col_name))


# ---------------------------------------------------------------------------
# Main normalization entry point
# ---------------------------------------------------------------------------

def normalize_dataframe(
    df: pd.DataFrame,
    detected_format: str,
    job_id: str = "",
    source_file: str = "",
    target_table: str = "",
) -> tuple[pd.DataFrame, list[QualityEvent]]:
    """Apply all normalizations to a DataFrame and collect quality events.

    This is the main entry point for the normalization pipeline. It processes
    every cell in the DataFrame according to its column type:

    1. Replace null equivalents in ALL columns
    2. Normalize case ID columns
    3. Normalize patient ID columns
    4. Parse and normalize date columns
    5. Clean numeric columns
    6. Normalize IID codes (for IID_TWO_ROW format)

    Parameters
    ----------
    df : pd.DataFrame
        The raw input DataFrame.
    detected_format : str
        The format identifier (e.g., "FORMAT_WIDE_DESCRIPTIVE").
    job_id : str
        The import job ID for event tracking.
    source_file : str
        The source filename for event tracking.
    target_table : str
        The target table name for event tracking.

    Returns
    -------
    tuple[pd.DataFrame, list[QualityEvent]]
        The normalized DataFrame and a list of quality events generated
        during normalization.

    Notes
    -----
    This function never drops rows. Rows with issues are flagged via
    QualityEvent records. Row dropping is handled at the loader stage.
    """
    events: list[QualityEvent] = []
    result = df.copy()

    for col in result.columns:
        col_str = str(col)

        # ── Phase 1: Null equivalents ────────────────────────────────
        for idx in result.index:
            original = result.at[idx, col]
            cleaned = replace_null_equivalents(original)

            if cleaned is None and original is not None:
                # Check if this was a real null equivalent (not already None/NaN)
                is_already_null = isinstance(original, float) and math.isnan(original)
                if not is_already_null:
                    result.at[idx, col] = None
                    events.append(_make_event(
                        job_id=job_id,
                        source_file=source_file,
                        target_table=target_table,
                        target_column=col_str,
                        row_index=int(idx),
                        error_code=ErrorCode.INFO_NULL_SUBSTITUTED,
                        severity=ErrorSeverity.INFO,
                        current_value=original,
                        suggested_fix="NULL",
                    ))
                else:
                    result.at[idx, col] = None

        # ── Phase 2: Case ID columns ────────────────────────────────
        if _is_case_id_column(col_str):
            for idx in result.index:
                original = result.at[idx, col]
                if original is None:
                    continue
                normalized = normalize_case_id(original)
                if normalized is None:
                    events.append(_make_event(
                        job_id=job_id,
                        source_file=source_file,
                        target_table=target_table,
                        target_column=col_str,
                        row_index=int(idx),
                        error_code=ErrorCode.ERROR_MISSING_MANDATORY,
                        severity=ErrorSeverity.HIGH,
                        current_value=original,
                        suggested_fix=None,
                    ))
                    result.at[idx, col] = None
                elif str(normalized) != str(original).strip():
                    events.append(_make_event(
                        job_id=job_id,
                        source_file=source_file,
                        target_table=target_table,
                        target_column=col_str,
                        row_index=int(idx),
                        error_code=ErrorCode.WARN_ID_FORMAT_VARIANT,
                        severity=ErrorSeverity.LOW,
                        current_value=original,
                        suggested_fix=str(normalized),
                    ))
                    result.at[idx, col] = normalized

        # ── Phase 3: Patient ID columns ─────────────────────────────
        elif _is_patient_id_column(col_str):
            for idx in result.index:
                original = result.at[idx, col]
                if original is None:
                    continue
                normalized = normalize_patient_id(original)
                if normalized is None:
                    events.append(_make_event(
                        job_id=job_id,
                        source_file=source_file,
                        target_table=target_table,
                        target_column=col_str,
                        row_index=int(idx),
                        error_code=ErrorCode.ERROR_MISSING_MANDATORY,
                        severity=ErrorSeverity.HIGH,
                        current_value=original,
                        suggested_fix=None,
                    ))
                    result.at[idx, col] = None
                elif normalized != str(original).strip():
                    events.append(_make_event(
                        job_id=job_id,
                        source_file=source_file,
                        target_table=target_table,
                        target_column=col_str,
                        row_index=int(idx),
                        error_code=ErrorCode.WARN_ID_FORMAT_VARIANT,
                        severity=ErrorSeverity.LOW,
                        current_value=original,
                        suggested_fix=normalized,
                    ))
                    result.at[idx, col] = normalized

        # ── Phase 4: Date columns ───────────────────────────────────
        elif _is_date_column(col_str):
            for idx in result.index:
                original = result.at[idx, col]
                if original is None:
                    continue
                parsed = parse_date(original)
                if parsed is None:
                    events.append(_make_event(
                        job_id=job_id,
                        source_file=source_file,
                        target_table=target_table,
                        target_column=col_str,
                        row_index=int(idx),
                        error_code=ErrorCode.ERROR_INVALID_DATE,
                        severity=ErrorSeverity.MEDIUM,
                        current_value=original,
                        suggested_fix=None,
                    ))
                    result.at[idx, col] = None
                elif parsed != str(original).strip():
                    events.append(_make_event(
                        job_id=job_id,
                        source_file=source_file,
                        target_table=target_table,
                        target_column=col_str,
                        row_index=int(idx),
                        error_code=ErrorCode.INFO_DATE_NORMALIZED,
                        severity=ErrorSeverity.INFO,
                        current_value=original,
                        suggested_fix=parsed,
                    ))
                    result.at[idx, col] = parsed

        # ── Phase 5: Numeric columns ────────────────────────────────
        elif _is_numeric_column(col_str):
            for idx in result.index:
                original = result.at[idx, col]
                if original is None:
                    continue
                cleaned = clean_numeric(original)
                if cleaned is None:
                    events.append(_make_event(
                        job_id=job_id,
                        source_file=source_file,
                        target_table=target_table,
                        target_column=col_str,
                        row_index=int(idx),
                        error_code=ErrorCode.ERROR_CORRUPTED_NUMERIC,
                        severity=ErrorSeverity.MEDIUM,
                        current_value=original,
                        suggested_fix=None,
                    ))
                    result.at[idx, col] = None
                else:
                    original_str = str(original).strip()
                    # Detect if cleaning was needed (garbage chars were stripped)
                    try:
                        float(original_str)
                        is_clean = True
                    except (ValueError, TypeError):
                        is_clean = False

                    if not is_clean:
                        # Check for German comma (a normalizable case, not corruption)
                        is_german_comma = (
                            "," in original_str
                            and "." not in original_str
                        )
                        try:
                            float(original_str.replace(",", "."))
                            is_just_comma = True
                        except (ValueError, TypeError):
                            is_just_comma = False

                        if is_german_comma and is_just_comma:
                            # German comma is a valid locale-specific format,
                            # not corruption -- log at INFO level.
                            events.append(_make_event(
                                job_id=job_id,
                                source_file=source_file,
                                target_table=target_table,
                                target_column=col_str,
                                row_index=int(idx),
                                error_code=ErrorCode.ERROR_CORRUPTED_NUMERIC,
                                severity=ErrorSeverity.INFO,
                                current_value=original,
                                suggested_fix=str(cleaned),
                            ))
                        else:
                            events.append(_make_event(
                                job_id=job_id,
                                source_file=source_file,
                                target_table=target_table,
                                target_column=col_str,
                                row_index=int(idx),
                                error_code=ErrorCode.ERROR_CORRUPTED_NUMERIC,
                                severity=ErrorSeverity.MEDIUM,
                                current_value=original,
                                suggested_fix=str(cleaned),
                            ))
                    result.at[idx, col] = cleaned

                    # Check for negative values in columns that should not be negative
                    if cleaned < 0:
                        events.append(_make_event(
                            job_id=job_id,
                            source_file=source_file,
                            target_table=target_table,
                            target_column=col_str,
                            row_index=int(idx),
                            error_code=ErrorCode.ERROR_NEGATIVE_VALUE,
                            severity=ErrorSeverity.MEDIUM,
                            current_value=str(cleaned),
                            suggested_fix=None,
                        ))

    # ── Phase 6: IID code normalization (for IID_TWO_ROW format) ────
    if detected_format == "FORMAT_IID_TWO_ROW":
        # In IID two-row format, the second row contains IID codes as column
        # values. Normalize them in place.
        for col in result.columns:
            col_str = str(col)
            # Check if the column header itself looks like an IID code
            if re.match(r"^[A-Za-z]\d+_[A-Za-z]_\d+", col_str):
                normalized_col = normalize_iid_code(col_str)
                if normalized_col != col_str:
                    result.rename(columns={col: normalized_col}, inplace=True)

    return result, events
