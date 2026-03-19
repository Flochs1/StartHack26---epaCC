"""Adaptive data-quality validation for already-normalised healthcare data.

This module inspects a pandas DataFrame, infers the semantic role of each
column from its name and dtype, and produces a list of ``QualityEvent``
objects describing every data-quality issue it finds.  The original data is
never modified.

Validation rules
-----------------
F-VAL-01  Reference-range check (lab values with paired *_ref_low / *_ref_high)
F-VAL-02  IQR-based outlier detection (numeric columns without ref ranges)
F-VAL-03  Negative lab values
F-VAL-04  Invalid lab flags (must be L, H, or empty)
F-VAL-05  Invalid dates (month > 12, day == 0, year < 1900 or > 2099)
F-VAL-06  ID-format variants (dominant regex pattern from first 20 valid values)
F-VAL-07  Domain sanity bounds (length_of_stay, age_years, *_0_100 scales)
F-VAL-08  Future dates (admission_datetime, specimen_datetime > today)
F-VAL-09  Date inversions (discharge_datetime < admission_datetime)
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, date
from typing import Optional

import numpy as np
import pandas as pd

from backend.models.schemas import ErrorCode, ErrorSeverity, QualityEvent

# ---------------------------------------------------------------------------
# Column-role detection
# ---------------------------------------------------------------------------

# Patterns are evaluated in order; first match wins.
_ROLE_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("ref_low",     re.compile(r"(ref_low|_low$)", re.IGNORECASE)),
    ("ref_high",    re.compile(r"(ref_high|_high$)", re.IGNORECASE)),
    ("lab_flag",    re.compile(r"_flag$", re.IGNORECASE)),
    ("scale_0_100", re.compile(r"_0_100", re.IGNORECASE)),
    ("date",        re.compile(r"(datetime|_date$|_dat$|date$)", re.IGNORECASE)),
    ("id",          re.compile(r"(^id$|_id$|^case_id|^patient_id|^encounter_id|^order_id|^order_uuid)", re.IGNORECASE)),
]

_DOMAIN_BOUNDS: dict[str, tuple[float, float]] = {
    "length_of_stay": (0, 365),
    "length_of_stay_days": (0, 365),
    "age_years": (0, 130),
    "age": (0, 130),
}

_FUTURE_DATE_COLUMNS = re.compile(
    r"(admission_datetime|specimen_datetime|admission_date)", re.IGNORECASE,
)

_DISCHARGE_COL = re.compile(r"discharge_(datetime|date)", re.IGNORECASE)
_ADMISSION_COL = re.compile(r"admission_(datetime|date)", re.IGNORECASE)


def detect_column_roles(df: pd.DataFrame, target_table: str) -> dict[str, str]:
    """Map every column to a semantic role.

    Returns a dict ``{column_name: role}`` where *role* is one of:

    * ``"ref_low"``  / ``"ref_high"`` -- reference-range bounds
    * ``"lab_flag"``                  -- lab flag (L / H / empty)
    * ``"lab_value"``                 -- numeric lab analyte column
    * ``"scale_0_100"``               -- 0-100 scale field
    * ``"date"``                      -- date / datetime column
    * ``"id"``                        -- identifier column
    * ``"domain_bounded"``            -- column with known sanity bounds
    * ``"numeric"``                   -- other numeric column
    * ``"other"``                     -- everything else
    """
    roles: dict[str, str] = {}

    # First pass: assign roles via regex patterns
    for col in df.columns:
        assigned = False
        for role, pattern in _ROLE_PATTERNS:
            if pattern.search(col):
                roles[col] = role
                assigned = True
                break
        if not assigned:
            # Check domain-bounded columns
            col_lower = col.lower().strip()
            if col_lower in _DOMAIN_BOUNDS:
                roles[col] = "domain_bounded"
            elif pd.api.types.is_numeric_dtype(df[col]):
                roles[col] = "numeric"
            elif pd.api.types.is_datetime64_any_dtype(df[col]):
                roles[col] = "date"
            else:
                roles[col] = "other"

    # Second pass: promote "numeric" columns that sit next to ref_low/ref_high
    # pairs to "lab_value".  A lab value column's base name (minus any unit
    # suffix) should appear as a prefix of a corresponding *_ref_low column.
    ref_low_cols = {c for c, r in roles.items() if r == "ref_low"}
    ref_high_cols = {c for c, r in roles.items() if r == "ref_high"}

    # Build a set of lab base-names by stripping the ref suffix
    lab_bases: set[str] = set()
    for rc in ref_low_cols:
        base = re.sub(r"[_]?ref[_]?low$", "", rc, flags=re.IGNORECASE)
        if base:
            lab_bases.add(base.lower().rstrip("_"))
    for rc in ref_high_cols:
        base = re.sub(r"[_]?ref[_]?high$", "", rc, flags=re.IGNORECASE)
        if base:
            lab_bases.add(base.lower().rstrip("_"))

    for col, role in list(roles.items()):
        if role == "numeric":
            col_lower = col.lower()
            # Check if this numeric col could be a lab value by seeing if any
            # lab_base is a prefix of the column name (ignoring unit suffixes).
            for base in lab_bases:
                if col_lower.startswith(base) or col_lower == base:
                    roles[col] = "lab_value"
                    break

    return roles


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _severity_for_code(code: ErrorCode) -> str:
    """Return the appropriate severity level for a given error code."""
    if code.value.startswith("ERROR_"):
        return ErrorSeverity.HIGH.value
    if code.value.startswith("WARN_"):
        return ErrorSeverity.MEDIUM.value
    return ErrorSeverity.LOW.value


def _make_event(
    job_id: str,
    source_file: str,
    target_table: str,
    target_column: str,
    row_index: int,
    error_code: ErrorCode,
    current_value: Optional[str] = None,
    suggested_fix: Optional[str] = None,
) -> QualityEvent:
    return QualityEvent(
        job_id=job_id,
        source_file=source_file,
        target_table=target_table,
        target_column=target_column,
        row_index=int(row_index),
        error_code=error_code.value,
        severity=_severity_for_code(error_code),
        current_value=str(current_value) if current_value is not None else None,
        suggested_fix=suggested_fix,
    )


def _safe_str(val) -> str:
    """Convert a value to a sanitised string for event logging."""
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return "<null>"
    return str(val)


def _find_ref_pair(col: str, roles: dict[str, str]) -> tuple[Optional[str], Optional[str]]:
    """Given a lab_value column, find its matching ref_low and ref_high cols."""
    col_lower = col.lower()
    ref_low_col: Optional[str] = None
    ref_high_col: Optional[str] = None
    for c, role in roles.items():
        c_lower = c.lower()
        if role == "ref_low":
            base = re.sub(r"[_]?ref[_]?low$", "", c_lower).rstrip("_")
            if base and col_lower.startswith(base):
                ref_low_col = c
        elif role == "ref_high":
            base = re.sub(r"[_]?ref[_]?high$", "", c_lower).rstrip("_")
            if base and col_lower.startswith(base):
                ref_high_col = c
    return ref_low_col, ref_high_col


def _dominant_pattern(values: pd.Series, sample_size: int = 20) -> Optional[re.Pattern]:
    """Derive the dominant regex pattern from the first *sample_size* valid values.

    The heuristic replaces runs of digits with ``\\d+``, runs of uppercase
    letters with ``[A-Z]+``, and keeps literal separators.  The most frequent
    resulting template is compiled and returned.
    """
    valid = values.dropna().astype(str).head(sample_size)
    if valid.empty:
        return None

    templates: list[str] = []
    for v in valid:
        t = re.sub(r"[0-9]+", r"\\d+", v)
        t = re.sub(r"[A-Z]+", r"[A-Z]+", t)
        t = re.sub(r"[a-z]+", r"[a-z]+", t)
        templates.append(t)

    counter = Counter(templates)
    dominant_template, _ = counter.most_common(1)[0]
    try:
        return re.compile(f"^{dominant_template}$")
    except re.error:
        return None


def _parse_date_components(val) -> Optional[tuple[int, int, int]]:
    """Try to extract (year, month, day) from a value.

    Handles ``datetime``, ``pd.Timestamp``, ``date``, and common string
    formats.
    """
    if pd.isna(val):
        return None
    if isinstance(val, (pd.Timestamp, datetime)):
        return val.year, val.month, val.day
    if isinstance(val, date):
        return val.year, val.month, val.day
    # Try parsing common string formats
    s = str(val).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d.%m.%Y %H:%M", "%d.%m.%Y"):
        try:
            dt = datetime.strptime(s, fmt)
            return dt.year, dt.month, dt.day
        except ValueError:
            continue
    return None


# ---------------------------------------------------------------------------
# Individual validation rules
# ---------------------------------------------------------------------------

def _val_01_reference_range(
    df: pd.DataFrame,
    roles: dict[str, str],
    job_id: str,
    source_file: str,
    target_table: str,
) -> list[QualityEvent]:
    """F-VAL-01: flag lab values outside their reference range."""
    events: list[QualityEvent] = []
    lab_cols = [c for c, r in roles.items() if r == "lab_value"]

    for col in lab_cols:
        ref_low_col, ref_high_col = _find_ref_pair(col, roles)
        if ref_low_col is None or ref_high_col is None:
            continue

        series = pd.to_numeric(df[col], errors="coerce")
        low = pd.to_numeric(df[ref_low_col], errors="coerce")
        high = pd.to_numeric(df[ref_high_col], errors="coerce")

        mask = series.notna() & low.notna() & high.notna()
        out_of_range = mask & ((series < low) | (series > high))

        for idx in df.index[out_of_range]:
            events.append(
                _make_event(
                    job_id, source_file, target_table, col, idx,
                    ErrorCode.ERROR_OUT_OF_REF_RANGE,
                    current_value=_safe_str(df.at[idx, col]),
                    suggested_fix=(
                        f"Value {df.at[idx, col]} outside reference range "
                        f"[{df.at[idx, ref_low_col]}, {df.at[idx, ref_high_col]}]"
                    ),
                )
            )
    return events


def _val_02_iqr_outlier(
    df: pd.DataFrame,
    roles: dict[str, str],
    job_id: str,
    source_file: str,
    target_table: str,
) -> list[QualityEvent]:
    """F-VAL-02: IQR outlier detection for numeric columns without ref ranges."""
    events: list[QualityEvent] = []

    # Collect lab_value columns that *do* have ref ranges
    lab_with_ref: set[str] = set()
    for c, r in roles.items():
        if r == "lab_value":
            rl, rh = _find_ref_pair(c, roles)
            if rl is not None and rh is not None:
                lab_with_ref.add(c)

    # Target: numeric and lab_value columns WITHOUT reference ranges
    candidate_cols = [
        c for c, r in roles.items()
        if r in ("numeric", "lab_value") and c not in lab_with_ref
    ]

    for col in candidate_cols:
        series = pd.to_numeric(df[col], errors="coerce").dropna()
        if len(series) < 4:
            continue

        q1 = series.quantile(0.25)
        q3 = series.quantile(0.75)
        iqr = q3 - q1
        if iqr == 0:
            continue

        lower_bound = q1 - 3 * iqr
        upper_bound = q3 + 3 * iqr

        full_series = pd.to_numeric(df[col], errors="coerce")
        outliers = full_series.notna() & ((full_series < lower_bound) | (full_series > upper_bound))

        for idx in df.index[outliers]:
            events.append(
                _make_event(
                    job_id, source_file, target_table, col, idx,
                    ErrorCode.WARN_OUTLIER_IQR,
                    current_value=_safe_str(df.at[idx, col]),
                    suggested_fix=(
                        f"Value {df.at[idx, col]} is an outlier "
                        f"(IQR bounds [{lower_bound:.2f}, {upper_bound:.2f}])"
                    ),
                )
            )
    return events


def _val_03_negative_lab(
    df: pd.DataFrame,
    roles: dict[str, str],
    job_id: str,
    source_file: str,
    target_table: str,
) -> list[QualityEvent]:
    """F-VAL-03: negative values in lab analyte columns."""
    events: list[QualityEvent] = []
    lab_cols = [c for c, r in roles.items() if r == "lab_value"]

    for col in lab_cols:
        series = pd.to_numeric(df[col], errors="coerce")
        negatives = series.notna() & (series < 0)

        for idx in df.index[negatives]:
            events.append(
                _make_event(
                    job_id, source_file, target_table, col, idx,
                    ErrorCode.ERROR_NEGATIVE_VALUE,
                    current_value=_safe_str(df.at[idx, col]),
                    suggested_fix="Lab values must be non-negative",
                )
            )
    return events


def _val_04_invalid_flag(
    df: pd.DataFrame,
    roles: dict[str, str],
    job_id: str,
    source_file: str,
    target_table: str,
) -> list[QualityEvent]:
    """F-VAL-04: lab flags must be L, H, or empty."""
    events: list[QualityEvent] = []
    valid_flags = {"L", "H", ""}
    flag_cols = [c for c, r in roles.items() if r == "lab_flag"]

    for col in flag_cols:
        for idx in df.index:
            raw = df.at[idx, col]
            if pd.isna(raw):
                continue
            cleaned = str(raw).rstrip(" \t")
            if cleaned not in valid_flags:
                events.append(
                    _make_event(
                        job_id, source_file, target_table, col, idx,
                        ErrorCode.ERROR_INVALID_FLAG,
                        current_value=_safe_str(raw),
                        suggested_fix=f"Flag must be 'L', 'H', or empty; got '{cleaned}'",
                    )
                )
    return events


def _val_05_invalid_date(
    df: pd.DataFrame,
    roles: dict[str, str],
    job_id: str,
    source_file: str,
    target_table: str,
) -> list[QualityEvent]:
    """F-VAL-05: detect structurally invalid dates."""
    events: list[QualityEvent] = []
    date_cols = [c for c, r in roles.items() if r == "date"]

    for col in date_cols:
        for idx in df.index:
            val = df.at[idx, col]
            if pd.isna(val):
                continue
            components = _parse_date_components(val)
            if components is None:
                continue
            year, month, day = components

            problems: list[str] = []
            if month > 12 or month < 1:
                problems.append(f"month={month}")
            if day == 0:
                problems.append("day=0")
            if year < 1900 or year > 2099:
                problems.append(f"year={year}")

            if problems:
                events.append(
                    _make_event(
                        job_id, source_file, target_table, col, idx,
                        ErrorCode.ERROR_INVALID_DATE,
                        current_value=_safe_str(val),
                        suggested_fix=f"Invalid date component(s): {', '.join(problems)}",
                    )
                )
    return events


def _val_06_id_format(
    df: pd.DataFrame,
    roles: dict[str, str],
    job_id: str,
    source_file: str,
    target_table: str,
) -> list[QualityEvent]:
    """F-VAL-06: flag ID values that deviate from the dominant format."""
    events: list[QualityEvent] = []
    id_cols = [c for c, r in roles.items() if r == "id"]

    for col in id_cols:
        series = df[col].dropna().astype(str)
        if series.empty:
            continue
        pattern = _dominant_pattern(series)
        if pattern is None:
            continue

        for idx in df.index:
            val = df.at[idx, col]
            if pd.isna(val):
                continue
            if not pattern.match(str(val)):
                events.append(
                    _make_event(
                        job_id, source_file, target_table, col, idx,
                        ErrorCode.WARN_ID_FORMAT_VARIANT,
                        current_value=_safe_str(val),
                        suggested_fix=(
                            f"Value does not match dominant ID pattern "
                            f"'{pattern.pattern}'"
                        ),
                    )
                )
    return events


def _val_07_domain_bounds(
    df: pd.DataFrame,
    roles: dict[str, str],
    job_id: str,
    source_file: str,
    target_table: str,
) -> list[QualityEvent]:
    """F-VAL-07: sanity bounds for domain-specific columns."""
    events: list[QualityEvent] = []

    for col in df.columns:
        col_lower = col.lower().strip()

        # Check static domain bounds
        bounds: Optional[tuple[float, float]] = _DOMAIN_BOUNDS.get(col_lower)

        # Check *_0_100 scale columns
        if bounds is None and roles.get(col) == "scale_0_100":
            bounds = (0, 100)

        if bounds is None:
            continue

        lo, hi = bounds
        series = pd.to_numeric(df[col], errors="coerce")
        out = series.notna() & ((series < lo) | (series > hi))

        for idx in df.index[out]:
            events.append(
                _make_event(
                    job_id, source_file, target_table, col, idx,
                    ErrorCode.WARN_UNREALISTIC_VALUE,
                    current_value=_safe_str(df.at[idx, col]),
                    suggested_fix=f"Expected value in [{lo}, {hi}]",
                )
            )
    return events


def _val_08_future_dates(
    df: pd.DataFrame,
    roles: dict[str, str],
    job_id: str,
    source_file: str,
    target_table: str,
) -> list[QualityEvent]:
    """F-VAL-08: flag admission / specimen dates in the future."""
    events: list[QualityEvent] = []
    today = pd.Timestamp(date.today())

    for col in df.columns:
        if not _FUTURE_DATE_COLUMNS.search(col):
            continue

        dt_series = pd.to_datetime(df[col], errors="coerce")
        future = dt_series.notna() & (dt_series > today)

        for idx in df.index[future]:
            events.append(
                _make_event(
                    job_id, source_file, target_table, col, idx,
                    ErrorCode.WARN_FUTURE_DATE,
                    current_value=_safe_str(df.at[idx, col]),
                    suggested_fix=f"Date is in the future (today={today.date()})",
                )
            )
    return events


def _val_09_date_inversion(
    df: pd.DataFrame,
    roles: dict[str, str],
    job_id: str,
    source_file: str,
    target_table: str,
) -> list[QualityEvent]:
    """F-VAL-09: discharge datetime before admission datetime."""
    events: list[QualityEvent] = []

    # Find admission and discharge column pairs
    admit_cols = [c for c in df.columns if _ADMISSION_COL.search(c)]
    discharge_cols = [c for c in df.columns if _DISCHARGE_COL.search(c)]

    for admit_col in admit_cols:
        # Try to match the most fitting discharge column (same suffix style)
        admit_suffix = re.sub(r"admission", "", admit_col, flags=re.IGNORECASE)
        best_discharge: Optional[str] = None
        for dc in discharge_cols:
            dc_suffix = re.sub(r"discharge", "", dc, flags=re.IGNORECASE)
            if dc_suffix.lower() == admit_suffix.lower():
                best_discharge = dc
                break
        if best_discharge is None and discharge_cols:
            best_discharge = discharge_cols[0]
        if best_discharge is None:
            continue

        admit_dt = pd.to_datetime(df[admit_col], errors="coerce")
        discharge_dt = pd.to_datetime(df[best_discharge], errors="coerce")

        mask = admit_dt.notna() & discharge_dt.notna() & (discharge_dt < admit_dt)

        for idx in df.index[mask]:
            events.append(
                _make_event(
                    job_id, source_file, target_table, best_discharge, idx,
                    ErrorCode.ERROR_DATE_INVERSION,
                    current_value=_safe_str(df.at[idx, best_discharge]),
                    suggested_fix=(
                        f"Discharge ({df.at[idx, best_discharge]}) is before "
                        f"admission ({df.at[idx, admit_col]})"
                    ),
                )
            )
    return events


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def validate_dataframe(
    df: pd.DataFrame,
    target_table: str,
    job_id: str,
    source_file: str,
) -> list[QualityEvent]:
    """Run all validation rules on *df* and return quality events.

    Parameters
    ----------
    df : pd.DataFrame
        The already-normalised data to validate.
    target_table : str
        Name of the target database table.
    job_id : str
        Unique import-job identifier.
    source_file : str
        Original filename that was ingested.

    Returns
    -------
    list[QualityEvent]
        One event per detected data-quality issue. The list may be empty if
        all data passes validation.
    """
    if df.empty:
        return []

    roles = detect_column_roles(df, target_table)
    common = (df, roles, job_id, source_file, target_table)

    events: list[QualityEvent] = []
    events.extend(_val_01_reference_range(*common))
    events.extend(_val_02_iqr_outlier(*common))
    events.extend(_val_03_negative_lab(*common))
    events.extend(_val_04_invalid_flag(*common))
    events.extend(_val_05_invalid_date(*common))
    events.extend(_val_06_id_format(*common))
    events.extend(_val_07_domain_bounds(*common))
    events.extend(_val_08_future_dates(*common))
    events.extend(_val_09_date_inversion(*common))

    return events
