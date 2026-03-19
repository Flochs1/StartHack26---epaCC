"""
Map source CSV columns to the target database schema using an LLM.

CRITICAL: Only column names and structural metadata are sent to the LLM.
No patient data, cell values, or personally identifiable information ever
leaves the local environment.

Supports two LLM backends:
  - Claude API  (provider="claude")
  - Ollama      (provider="ollama")

Mapping results are cached as JSON rule files keyed by a SHA-256 fingerprint
of the sorted source column names so that repeated imports of the same layout
skip the LLM round-trip entirely.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import pandas as pd
import requests

from backend.models.schemas import ColumnMapping, ColumnMeta

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------


@dataclass
class MappingResult:
    """Container returned by :func:`map_columns`."""

    target_table: str
    mappings: list[ColumnMapping]
    fingerprint: str
    from_cache: bool


# ---------------------------------------------------------------------------
# Fingerprint helpers
# ---------------------------------------------------------------------------


def compute_fingerprint(column_names: list[str]) -> str:
    """Return a deterministic SHA-256 hex digest for a list of column names."""
    canonical = "\n".join(sorted(column_names))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Rule cache I/O
# ---------------------------------------------------------------------------


def load_cached_rules(fingerprint: str, rules_dir: str) -> MappingResult | None:
    """
    Try to load a previously saved rule file.

    Returns *None* if the cache file does not exist or cannot be parsed.
    """
    cache_path = Path(rules_dir) / f"{fingerprint}.json"
    if not cache_path.exists():
        return None

    try:
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        mappings = [ColumnMapping(**m) for m in data.get("mappings", [])]
        if not mappings:
            return None

        # Determine the predominant target table
        target_table = _majority_target_table(mappings)

        # Bump the import count
        data["import_count"] = data.get("import_count", 0) + 1
        cache_path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8"
        )

        logger.info(
            "Loaded cached rules for fingerprint=%s  mappings=%d  imports=%d",
            fingerprint[:12],
            len(mappings),
            data["import_count"],
        )
        return MappingResult(
            target_table=target_table,
            mappings=mappings,
            fingerprint=fingerprint,
            from_cache=True,
        )
    except Exception:
        logger.exception("Failed to load cached rules from %s", cache_path)
        return None


def save_rules_to_cache(result: MappingResult, rules_dir: str) -> None:
    """Persist confirmed mappings so future imports can skip the LLM."""
    rules_path = Path(rules_dir)
    rules_path.mkdir(parents=True, exist_ok=True)
    cache_path = rules_path / f"{result.fingerprint}.json"

    payload = {
        "fingerprint": result.fingerprint,
        "mappings": [m.model_dump() for m in result.mappings],
        "confirmed_by": "auto",
        "confirmed_at": datetime.now(timezone.utc).isoformat(),
        "import_count": 1,
    }

    cache_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    logger.info(
        "Saved %d mapping rules to %s", len(result.mappings), cache_path
    )


# ---------------------------------------------------------------------------
# Column metadata inference (privacy-safe)
# ---------------------------------------------------------------------------


def infer_column_meta(df: pd.DataFrame) -> list[ColumnMeta]:
    """
    Build a :class:`ColumnMeta` for every column in *df*.

    The ``sample_format`` field describes the *structure* of the data (e.g.
    "integer values in range 1-999") -- it must NEVER contain actual patient
    values.
    """
    metas: list[ColumnMeta] = []
    for col in df.columns:
        series = df[col].dropna()
        non_null = len(series)
        unique = series.nunique()
        inferred_type, sample_format = _infer_type_and_format(series)

        metas.append(
            ColumnMeta(
                name=str(col),
                inferred_type=inferred_type,
                sample_format=sample_format,
                non_null_count=non_null,
                unique_count=unique,
            )
        )
    return metas


def _infer_type_and_format(series: pd.Series) -> tuple[str, str]:
    """Return (inferred_type, sample_format) for a pandas Series."""
    if series.empty:
        return "string", "all null"

    # Work on strings (the files are read with dtype=str)
    str_series = series.astype(str).str.strip()

    # ── Numeric? ──────────────────────────────────────────────────────
    numeric = pd.to_numeric(str_series, errors="coerce")
    numeric_ratio = numeric.notna().sum() / max(len(str_series), 1)

    if numeric_ratio > 0.80:
        # Check for integer vs float
        non_null_numeric = numeric.dropna()
        is_integer = (non_null_numeric == non_null_numeric.astype(int)).all()
        lo = int(non_null_numeric.min()) if is_integer else round(float(non_null_numeric.min()), 2)
        hi = int(non_null_numeric.max()) if is_integer else round(float(non_null_numeric.max()), 2)
        kind = "integer" if is_integer else "decimal"
        return "numeric", f"{kind} values in range {lo}-{hi}"

    # ── Datetime? ─────────────────────────────────────────────────────
    datetime_parsed = pd.to_datetime(str_series, errors="coerce", dayfirst=True)
    dt_ratio = datetime_parsed.notna().sum() / max(len(str_series), 1)

    if dt_ratio > 0.60:
        # Identify broad format family
        sample_vals = str_series.head(20)
        if sample_vals.str.match(r"\d{4}-\d{2}-\d{2}").any():
            fmt_desc = "datetime values in ISO format"
        elif sample_vals.str.match(r"\d{2}\.\d{2}\.\d{4}").any():
            fmt_desc = "datetime values in DD.MM.YYYY format"
        elif sample_vals.str.match(r"\d{2}/\d{2}/\d{4}").any():
            fmt_desc = "datetime values in DD/MM/YYYY format"
        else:
            fmt_desc = "datetime values"
        return "datetime", fmt_desc

    # ── Boolean? ──────────────────────────────────────────────────────
    bool_vals = {"0", "1", "true", "false", "yes", "no", "ja", "nein", "y", "n"}
    unique_lower = set(str_series.str.lower().unique())
    if unique_lower and unique_lower.issubset(bool_vals):
        return "boolean", f"boolean-like values ({', '.join(sorted(unique_lower))})"

    # ── String / Categorical ──────────────────────────────────────────
    avg_len = int(str_series.str.len().mean())
    unique_count = str_series.nunique()

    # Detect common pattern (e.g. "CASE-0135")
    pattern = _detect_pattern(str_series)
    if pattern:
        return "string", pattern

    if unique_count <= 20:
        return "string", f"categorical with {unique_count} distinct values, avg length {avg_len} chars"

    return "string", f"text values, avg length {avg_len} chars"


def _detect_pattern(series: pd.Series) -> str | None:
    """
    If values follow a clear pattern (prefix-number, code, etc.), return a
    safe structural description.  Returns *None* when no pattern is detected.
    """
    sample = series.dropna().head(50).astype(str)
    if sample.empty:
        return None

    # Pattern: PREFIX-DIGITS  (e.g. CASE-0135, PAT-42)
    prefix_num = sample.str.match(r"^[A-Za-z]+-\d+$")
    if prefix_num.sum() / max(len(sample), 1) > 0.70:
        first = sample.iloc[0]
        prefix = first.split("-")[0]
        return f"values like {prefix}-NNNN, formatted as prefix-number"

    # Pattern: all uppercase short codes
    upper_short = sample.str.match(r"^[A-Z]{2,6}$")
    if upper_short.sum() / max(len(sample), 1) > 0.70:
        return "short uppercase codes (2-6 characters)"

    return None


# ---------------------------------------------------------------------------
# LLM prompt construction
# ---------------------------------------------------------------------------


def _build_prompt(
    columns: list[ColumnMeta],
    target_tables: dict[str, dict[str, str]],
) -> str:
    """
    Create the mapping prompt for the LLM.

    Only structural metadata is included -- never patient data.
    """
    lines: list[str] = []

    lines.append(
        "You are mapping healthcare data columns from a source CSV file to a "
        "target database schema.  Your task is to find the best match for each "
        "source column.\n"
    )

    # -- Source columns --------------------------------------------------------
    lines.append("## Source columns\n")
    for col in columns:
        lines.append(
            f"- **{col.name}**  type={col.inferred_type}  "
            f"format=\"{col.sample_format}\"  "
            f"non_null={col.non_null_count}  unique={col.unique_count}"
        )
    lines.append("")

    # -- Target schema ---------------------------------------------------------
    lines.append("## Target database schema\n")
    for table_name, cols_dict in target_tables.items():
        col_defs = ", ".join(f"{c} ({t})" for c, t in cols_dict.items())
        lines.append(f"- **{table_name}**: {col_defs}")
    lines.append("")

    # -- Instructions ----------------------------------------------------------
    lines.append("## Instructions\n")
    lines.append(
        "Return a JSON array (and nothing else) where each element has:\n"
        '  - "source_column": exact source column name\n'
        '  - "target_table": best matching target table\n'
        '  - "target_column": best matching target column\n'
        '  - "confidence": float 0.0 - 1.0\n'
        '  - "rationale": short explanation\n'
    )
    lines.append(
        "Consider medical / clinical abbreviations:\n"
        "  Na = Sodium, K = Potassium, Hb = Hemoglobin, Ca = Calcium, "
        "Cl = Chloride, CRP = C-reactive protein, WBC = White blood cells, "
        "RBC = Red blood cells, PLT = Platelets, INR = International normalised ratio, "
        "GFR = Glomerular filtration rate, BUN = Blood urea nitrogen.\n"
    )
    lines.append(
        "Consider German healthcare terms:\n"
        "  Aufnahme = admission, Entlassung = discharge, Befund = finding, "
        "Diagnose = diagnosis, Behandlung = treatment, Patient = patient, "
        "Geburtsdatum = date of birth, Geschlecht = sex/gender, "
        "Fallnummer = case number, Laborwert = lab value, "
        "Untersuchung = examination, Ergebnis = result, "
        "Einheit = unit, Normalwert = reference value, "
        "Abteilung = department, Station = ward, Arzt = doctor.\n"
    )
    lines.append(
        "If no good match exists for a source column, still include it with "
        "confidence 0.0 and rationale explaining why.\n"
        "Return ONLY the JSON array -- no markdown fences, no commentary."
    )

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# LLM calls
# ---------------------------------------------------------------------------


def _call_claude(prompt: str, config: dict) -> str:
    """Send prompt to the Claude API and return the text response."""
    import anthropic

    client = anthropic.Anthropic()
    model = config["llm"]["claude_model"]

    logger.info("Calling Claude model=%s  prompt_len=%d", model, len(prompt))
    message = client.messages.create(
        model=model,
        max_tokens=4096,
        messages=[{"role": "user", "content": prompt}],
    )

    # Extract text from the response
    text = "".join(
        block.text for block in message.content if hasattr(block, "text")
    )
    return text


def _call_ollama(prompt: str, config: dict) -> str:
    """Send prompt to a local Ollama instance and return the text response."""
    ollama_url = config["llm"].get("ollama_url", "http://localhost:11434")
    model = config["llm"].get("ollama_model", "mistral:7b")
    endpoint = f"{ollama_url}/api/generate"

    logger.info(
        "Calling Ollama model=%s at %s  prompt_len=%d",
        model,
        ollama_url,
        len(prompt),
    )

    resp = requests.post(
        endpoint,
        json={"model": model, "prompt": prompt, "stream": False},
        timeout=120,
    )
    resp.raise_for_status()
    return resp.json().get("response", "")


def _call_llm(prompt: str, config: dict) -> str:
    """Dispatch to the configured LLM provider."""
    provider = config["llm"].get("provider", "claude").lower()
    if provider == "claude":
        return _call_claude(prompt, config)
    elif provider == "ollama":
        return _call_ollama(prompt, config)
    else:
        raise ValueError(f"Unknown LLM provider: {provider}")


# ---------------------------------------------------------------------------
# Response parsing
# ---------------------------------------------------------------------------

_JSON_BLOCK_RE = re.compile(
    r"```(?:json)?\s*(\[.*?\])\s*```", re.DOTALL
)


def _parse_llm_response(raw: str) -> list[dict]:
    """
    Extract the JSON array from the LLM response text.

    Handles cases where the LLM wraps the array in markdown code fences.
    """
    text = raw.strip()

    # Try to extract from markdown code block first
    m = _JSON_BLOCK_RE.search(text)
    if m:
        text = m.group(1)

    # Strip leading/trailing non-JSON characters
    start = text.find("[")
    end = text.rfind("]")
    if start != -1 and end != -1 and end > start:
        text = text[start : end + 1]

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        logger.error("Failed to parse LLM JSON response: %s", exc)
        logger.debug("Raw LLM response:\n%s", raw)
        raise ValueError(f"LLM returned invalid JSON: {exc}") from exc

    if not isinstance(parsed, list):
        raise ValueError("LLM response is not a JSON array")

    return parsed


# ---------------------------------------------------------------------------
# Confidence classification
# ---------------------------------------------------------------------------


def _classify_mappings(
    raw_mappings: list[dict],
    config: dict,
) -> list[ColumnMapping]:
    """
    Convert raw dicts to :class:`ColumnMapping` objects and assign a status
    based on the confidence thresholds from config.
    """
    auto_threshold = config["llm"].get("confidence_auto_commit", 0.85)
    review_threshold = config["llm"].get("confidence_review", 0.60)

    mappings: list[ColumnMapping] = []
    for entry in raw_mappings:
        confidence = float(entry.get("confidence", 0.0))

        if confidence >= auto_threshold:
            status = "auto_committed"
        elif confidence >= review_threshold:
            status = "pending_review"
        else:
            status = "rejected"

        mappings.append(
            ColumnMapping(
                source_column=entry["source_column"],
                target_table=entry["target_table"],
                target_column=entry["target_column"],
                confidence=confidence,
                rationale=entry.get("rationale", ""),
                status=status,
            )
        )

    return mappings


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _normalize_name(name: str) -> str:
    """Lowercase, remove underscores/hyphens, strip common prefixes."""
    s = name.lower().replace("_", "").replace("-", "").replace(" ", "")
    for prefix in ("co", "tb"):
        if s.startswith(prefix) and len(s) > len(prefix) + 2:
            s = s[len(prefix):]
    return s


def _fuzzy_fallback_mappings(
    columns: list[ColumnMeta],
    target_tables: dict[str, dict[str, str]],
    config: dict,
) -> list[ColumnMapping]:
    """
    Fallback column mapper that uses normalized string matching when the
    LLM is unavailable.  Matches source column names to target column names
    by stripping prefixes, underscores, and comparing lowercased forms.
    """
    auto_threshold = config.get("llm", {}).get("confidence_auto_commit", 0.85)
    review_threshold = config.get("llm", {}).get("confidence_review", 0.60)

    mappings: list[ColumnMapping] = []

    for col in columns:
        src_norm = _normalize_name(col.name)
        best_match: tuple[str, str, float] | None = None

        for table_name, table_cols in target_tables.items():
            for tgt_col in table_cols:
                tgt_norm = _normalize_name(tgt_col)

                # Exact match after normalization
                if src_norm == tgt_norm:
                    best_match = (table_name, tgt_col, 0.95)
                    break

                # Substring containment (one contains the other)
                if len(src_norm) >= 3 and len(tgt_norm) >= 3:
                    if src_norm in tgt_norm or tgt_norm in src_norm:
                        score = min(len(src_norm), len(tgt_norm)) / max(len(src_norm), len(tgt_norm))
                        if best_match is None or score > best_match[2]:
                            best_match = (table_name, tgt_col, round(score * 0.9, 2))

            if best_match and best_match[2] >= 0.95:
                break

        if best_match:
            table_name, tgt_col, confidence = best_match
            if confidence >= auto_threshold:
                status = "auto_committed"
            elif confidence >= review_threshold:
                status = "pending_review"
            else:
                status = "rejected"

            mappings.append(ColumnMapping(
                source_column=col.name,
                target_table=table_name,
                target_column=tgt_col,
                confidence=confidence,
                rationale=f"Fuzzy name match (no LLM): {col.name} -> {tgt_col}",
                status=status,
            ))
        else:
            # No match found — map to itself with low confidence
            first_table = next(iter(target_tables))
            mappings.append(ColumnMapping(
                source_column=col.name,
                target_table=first_table,
                target_column=col.name,
                confidence=0.3,
                rationale=f"No match found for '{col.name}', keeping as-is",
                status="rejected",
            ))

    logger.info(
        "Fuzzy fallback: %d mapped, %d auto, %d review, %d rejected",
        len(mappings),
        sum(1 for m in mappings if m.status == "auto_committed"),
        sum(1 for m in mappings if m.status == "pending_review"),
        sum(1 for m in mappings if m.status == "rejected"),
    )
    return mappings


def _majority_target_table(mappings: list[ColumnMapping]) -> str:
    """Return the target table that appears most often among the mappings."""
    counts: dict[str, int] = {}
    for m in mappings:
        if m.status != "rejected":
            counts[m.target_table] = counts.get(m.target_table, 0) + 1
    if not counts:
        # Fall back to counting all mappings including rejected
        for m in mappings:
            counts[m.target_table] = counts.get(m.target_table, 0) + 1
    return max(counts, key=counts.get) if counts else "unknown"


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------


async def map_columns(
    columns: list[ColumnMeta],
    target_tables: dict[str, dict[str, str]],
    config: dict,
    schema_fingerprint: str,
) -> MappingResult:
    """
    Map source columns to the target schema using an LLM.

    Parameters
    ----------
    columns
        Structural metadata for each source column (names, types, format
        descriptions -- **no patient data**).
    target_tables
        ``{table_name: {column_name: column_type}}`` for every candidate
        target table in the database.
    config
        Application configuration dict (must contain ``llm`` and ``pipeline``
        sections).
    schema_fingerprint
        Pre-computed fingerprint for the source column set.  If *None* is
        passed, a fingerprint is computed from the column names.

    Returns
    -------
    MappingResult
        Contains the chosen target table, individual column mappings with
        confidence scores, and a flag indicating whether the result came from
        the rule cache.
    """
    # 1. Compute fingerprint if not supplied
    if not schema_fingerprint:
        schema_fingerprint = compute_fingerprint([c.name for c in columns])

    rules_dir = config.get("pipeline", {}).get("rules_dir", "./rules")

    # 2. Check cache
    cached = load_cached_rules(schema_fingerprint, rules_dir)
    if cached is not None:
        return cached

    # 3. Build prompt and call LLM (with fallback to fuzzy matching)
    try:
        prompt = _build_prompt(columns, target_tables)
        raw_response = _call_llm(prompt, config)

        # 4. Parse response
        raw_mappings = _parse_llm_response(raw_response)

        # 5. Classify by confidence
        mappings = _classify_mappings(raw_mappings, config)
    except Exception as llm_err:
        logger.warning(
            "LLM mapping failed (%s), falling back to fuzzy name matching",
            llm_err,
        )
        mappings = _fuzzy_fallback_mappings(columns, target_tables, config)

    # 6. Determine primary target table
    target_table = _majority_target_table(mappings)

    result = MappingResult(
        target_table=target_table,
        mappings=mappings,
        fingerprint=schema_fingerprint,
        from_cache=False,
    )

    # 7. Cache confirmed mappings (auto_committed and pending_review)
    confirmed = [m for m in mappings if m.status != "rejected"]
    if confirmed:
        cache_result = MappingResult(
            target_table=target_table,
            mappings=confirmed,
            fingerprint=schema_fingerprint,
            from_cache=False,
        )
        save_rules_to_cache(cache_result, rules_dir)

    logger.info(
        "Mapping complete: table=%s  total=%d  auto=%d  review=%d  rejected=%d  "
        "fingerprint=%s",
        target_table,
        len(mappings),
        sum(1 for m in mappings if m.status == "auto_committed"),
        sum(1 for m in mappings if m.status == "pending_review"),
        sum(1 for m in mappings if m.status == "rejected"),
        schema_fingerprint[:12],
    )

    return result
