"""
Auto-detect the format, delimiter, and encoding of incoming healthcare CSV files.

Classifies files into one of the known epaAC / clinical data formats and
returns a DetectionResult with everything needed to read the file into a
DataFrame.
"""
from __future__ import annotations

import base64
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from backend.models.schemas import FormatType

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
_ENCODINGS_TO_TRY = ("utf-8", "latin-1", "cp1252")

_SAP_HEADER_RE = re.compile(r"^[A-Z]{2,6}\d{4}$")
_IID_CODE_RE = re.compile(r"E\d_I_\d{3}")

# Minimum ratio of Base64-decodable headers to consider the file BASE64-encoded
_BASE64_MIN_RATIO = 0.6

# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------


@dataclass
class DetectionResult:
    """Holds every piece of information detected about a CSV file."""
    format_type: FormatType
    delimiter: str
    encoding: str
    headers: list[str] = field(default_factory=list)
    confidence: float = 0.0


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _detect_encoding(file_path: str) -> str:
    """Return the first encoding that can decode the whole file without error."""
    raw = Path(file_path).read_bytes()
    for enc in _ENCODINGS_TO_TRY:
        try:
            raw.decode(enc)
            return enc
        except (UnicodeDecodeError, ValueError):
            continue
    # Fallback – latin-1 always succeeds for any byte sequence
    return "latin-1"


def _read_first_lines(file_path: str, encoding: str, n: int = 5) -> list[str]:
    """Read the first *n* lines of a file with the given encoding."""
    lines: list[str] = []
    with open(file_path, encoding=encoding, errors="replace") as fh:
        for _ in range(n):
            line = fh.readline()
            if not line:
                break
            lines.append(line.rstrip("\n").rstrip("\r"))
    return lines


def _detect_delimiter(lines: list[str]) -> str:
    """Count semicolons vs commas in the first lines and pick the winner."""
    total_semi = sum(line.count(";") for line in lines)
    total_comma = sum(line.count(",") for line in lines)
    return ";" if total_semi >= total_comma else ","


def _is_valid_base64(s: str) -> bool:
    """Return True if *s* looks like a valid Base64 token (at least 4 chars)."""
    if len(s) < 2:
        return False
    # Base64 alphabet: A-Za-z0-9+/= (we also allow padding)
    if not re.fullmatch(r"[A-Za-z0-9+/=]+", s):
        return False
    try:
        decoded = base64.b64decode(s, validate=True)
        # Reject if the decoded bytes are not printable-ish
        # (we expect human-readable column names after decode)
        decoded.decode("utf-8")
        return True
    except Exception:
        return False


def _decode_base64_header(header: str) -> str:
    """Decode a single Base64-encoded header, returning the original on failure."""
    try:
        return base64.b64decode(header, validate=True).decode("utf-8")
    except Exception:
        return header


# ---------------------------------------------------------------------------
# Format classification
# ---------------------------------------------------------------------------


def _classify_format(
    headers: list[str],
    lines: list[str],
    delimiter: str,
) -> tuple[FormatType, float, list[str]]:
    """
    Determine the format type from headers and content.

    Returns (format_type, confidence, final_headers).
    The final_headers may differ from input if Base64 decoding is applied.
    """
    upper_headers = [h.strip().upper() for h in headers]

    # ── FORMAT_LONG_PIVOT: contains SID and SID_value ──────────────────
    if "SID" in upper_headers and "SID_VALUE" in upper_headers:
        return FormatType.LONG_PIVOT, 0.95, headers

    # ── FORMAT_SAP: majority of headers match the SAP pattern ──────────
    sap_matches = sum(1 for h in headers if _SAP_HEADER_RE.match(h.strip()))
    if sap_matches >= 3 and sap_matches / max(len(headers), 1) > 0.10:
        # Also check for characteristic SAP identifiers
        has_patfal = any(h.strip().upper().startswith("PATFAL") for h in headers)
        has_mandt = any(h.strip().upper() == "MANDT" for h in headers)
        if has_patfal or has_mandt or sap_matches / max(len(headers), 1) > 0.30:
            return FormatType.SAP, 0.90, headers

    # ── FORMAT_IID_TWO_ROW: second row contains IID codes ─────────────
    if len(lines) >= 2:
        second_row_fields = lines[1].split(delimiter)
        iid_matches = sum(
            1 for f in second_row_fields if _IID_CODE_RE.search(f.strip())
        )
        if iid_matches >= 3 and iid_matches / max(len(second_row_fields), 1) > 0.10:
            # Use the IID row as the real column names
            iid_headers = [f.strip() for f in second_row_fields]
            return FormatType.IID_TWO_ROW, 0.90, iid_headers

    # ── FORMAT_BASE64: headers are Base64-encoded strings ─────────────
    if len(headers) >= 3:
        b64_count = sum(1 for h in headers if _is_valid_base64(h.strip()))
        ratio = b64_count / len(headers)
        if ratio >= _BASE64_MIN_RATIO:
            decoded_headers = [_decode_base64_header(h.strip()) for h in headers]
            return FormatType.BASE64, 0.85, decoded_headers

    # ── FORMAT_WIDE_DESCRIPTIVE: fallback ─────────────────────────────
    return FormatType.WIDE_DESCRIPTIVE, 0.70, headers


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def detect_format(file_path: str) -> DetectionResult:
    """
    Detect the format, delimiter, encoding, and headers of a healthcare CSV.

    Parameters
    ----------
    file_path : str
        Path to the CSV file on disk.

    Returns
    -------
    DetectionResult
        Dataclass containing format_type, delimiter, encoding, headers, and
        a confidence score (0..1).
    """
    encoding = _detect_encoding(file_path)
    lines = _read_first_lines(file_path, encoding, n=5)

    if not lines:
        logger.warning("File is empty: %s", file_path)
        return DetectionResult(
            format_type=FormatType.UNKNOWN,
            delimiter=",",
            encoding=encoding,
            headers=[],
            confidence=0.0,
        )

    delimiter = _detect_delimiter(lines)
    raw_headers = [h.strip() for h in lines[0].split(delimiter)]
    format_type, confidence, final_headers = _classify_format(
        raw_headers, lines, delimiter,
    )

    logger.info(
        "Detected format=%s  delimiter=%r  encoding=%s  cols=%d  confidence=%.2f  file=%s",
        format_type.value,
        delimiter,
        encoding,
        len(final_headers),
        confidence,
        file_path,
    )

    return DetectionResult(
        format_type=format_type,
        delimiter=delimiter,
        encoding=encoding,
        headers=final_headers,
        confidence=confidence,
    )


def read_file_to_dataframe(
    file_path: str,
    result: DetectionResult,
) -> pd.DataFrame:
    """
    Read a CSV file into a pandas DataFrame using the settings from a
    DetectionResult.

    Parameters
    ----------
    file_path : str
        Path to the CSV file.
    result : DetectionResult
        The output of :func:`detect_format` for the same file.

    Returns
    -------
    pd.DataFrame
    """
    common_kwargs: dict = dict(
        filepath_or_buffer=file_path,
        sep=result.delimiter,
        encoding=result.encoding,
        on_bad_lines="warn",
        dtype=str,
    )

    if result.format_type == FormatType.IID_TWO_ROW:
        # Row 0 = descriptive names, row 1 = IID codes (used as columns).
        # Skip the descriptive header and the IID header row, then assign
        # the IID codes as column names.
        df = pd.read_csv(
            **common_kwargs,
            header=None,
            skiprows=2,
        )
        # Trim columns to match the IID header length (files may have
        # trailing delimiters producing an extra empty column).
        iid_headers = result.headers
        if len(df.columns) > len(iid_headers):
            df = df.iloc[:, : len(iid_headers)]
        elif len(df.columns) < len(iid_headers):
            iid_headers = iid_headers[: len(df.columns)]
        df.columns = iid_headers
        return df

    if result.format_type == FormatType.BASE64:
        # The on-disk headers are Base64-encoded.  Read with the raw
        # header row, then replace column names with decoded values.
        df = pd.read_csv(**common_kwargs, header=0)
        # Build a rename mapping from raw -> decoded
        raw_headers_on_disk = list(df.columns)
        rename_map = {}
        for raw_col in raw_headers_on_disk:
            decoded = _decode_base64_header(raw_col.strip())
            if decoded != raw_col.strip():
                rename_map[raw_col] = decoded
        if rename_map:
            df.rename(columns=rename_map, inplace=True)
        return df

    # All other formats: straightforward read with first row as header
    df = pd.read_csv(**common_kwargs, header=0)
    return df
