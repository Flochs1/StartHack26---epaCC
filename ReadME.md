# epaCC — Smart Health Data Mapping
### From Raw Data to Insights · START Hack 2026

> **Challenge sponsor:** ePA-CC GmbH, Wiesbaden  
> **Stack (reference):** FastAPI · Next.js · SQLite · Claude API (Anthropic)  
> **On-premises requirement:** All patient data must remain local. LLM calls are limited to column metadata and schema context — never patient values.

---

## Table of Contents

1. [Problem Statement](#1-problem-statement)
2. [High-Level Architecture](#2-high-level-architecture)
3. [Data Sources](#3-data-sources)
4. [Database Schema](#4-database-schema)
5. [Format Detection Logic](#5-format-detection-logic)
6. [Normalization Rules](#6-normalization-rules)
7. [LLM Mapping Engine](#7-llm-mapping-engine)
8. [Adaptive Validation & Outlier Detection](#8-adaptive-validation--outlier-detection)
9. [Cross-Clinic Identity Resolution](#9-cross-clinic-identity-resolution)
10. [Known Error Types (Test Dataset)](#10-known-error-types-test-dataset)
11. [Dashboard Requirements](#11-dashboard-requirements)
12. [On-Premises Deployment & Ollama Fallback](#12-on-premises-deployment--ollama-fallback)
13. [Directory Structure](#13-directory-structure)
14. [Setup & Running](#14-setup--running)
15. [Judging Criteria](#15-judging-criteria)

---

## 1. Problem Statement

Healthcare institutions across the DACH region operate **1,400+ facilities** with **630,000+ active users** who generate clinical data daily across six categories: care assessments, diagnoses (ICD-10/OPS), laboratory results, vital signs, medication plans, and sensor/device readings.

Every clinic uses different column names, ID formats, date conventions, and data structures — sometimes for the exact same semantic content. Current harmonization is entirely manual: a data engineer hand-maps columns, writes one-off ETL scripts, then repeats the process for every new source system. This approach does not scale.

**The goal:** Build an intelligent application that ingests data from any supported source format, automatically maps columns to a unified target schema using an LLM (column metadata only — no patient data), detects and flags data quality issues, and loads clean records into a single SQLite database. A monitoring dashboard surfaces quality metrics and provides a manual correction interface for low-confidence mappings.

### Scope

| Source type | Examples | Challenge |
|---|---|---|
| Structured CSV (comma) | Lab results, ICD-10, sensor aggregates | Inconsistent column names, date formats, ID styles |
| Structured CSV (semicolon) | epaAC assessment exports | Five structurally different export formats for the same data |
| Excel (.xlsx) | epaAC-Data-4 | Wide format, IID-coded headers |
| Free text | Nursing daily reports | NLP extraction of structured fields |
| Encoded headers | epaAC-Data-5 | Base64-encoded column names |

---

## 2. High-Level Architecture

```
Data Sources (CSV, XLSX, free text)
          │
          ▼
┌─────────────────────────────────────────────┐
│  Stage 1 · Format Detection                 │
│  Detect delimiter, header row count,        │
│  encoding style (plain / Base64 / SAP /     │
│  IID-coded / long-pivot)                    │
└─────────────────────┬───────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────┐
│  Stage 2 · Normalize & Clean                │
│  case_id normalization · date unification   │
│  null-value detection · encoding fixes      │
└──────────────┬──────────────────────────────┘
               │
               │ (column names + metadata only)
               ▼
┌─────────────────────────────────────────────┐
│  Stage 3 · LLM Mapping Engine               │
│  Claude API (or Ollama local fallback)      │
│  Returns: target_column + confidence (0–1)  │
│  Low-confidence → manual correction queue   │
│  Approved mappings cached as rule files     │
└──────────────┬──────────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────────┐
│  Stage 4 · Adaptive Validation              │
│  Numeric: ref_low/high → IQR fallback       │
│  Dates: ranked parser list (6 formats)      │
│  IDs: regex pattern extracted from sample   │
│  Flags: strict allowlist {L, H, ""}         │
└──────────────┬──────────────────────────────┘
               │
               ▼
┌─────────────────────────────────────────────┐
│  Stage 5 · Load → SQLite (epacc.db)         │
│  Cross-clinic ID scoping                    │
│  Incremental upsert via case_id PK          │
└──────────────┬──────────────────────────────┘
               │
               ▼
        Dashboard (Next.js)
  Quality · Provenance · Anomalies
  Alerts · Manual Correction UI
```

---

## 3. Data Sources

### 3.1 epaAC Assessment Data (core mapping challenge)

Five structurally different exports of the **same** assessment data. Each requires a different parsing strategy before it reaches the mapping engine.

#### epaAC-Data-1.csv — Long / pivoted format

- **Delimiter:** `;`
- **Structure:** One row per assessment *item*. Each row contains: `FallID`, `PID`, `Einschätzung` (assessment type), `Aufnahme`, `Entlassung`, `Station`, `Account`, `SID`, `SID_value`.
- **Challenge:** This is long format. To produce one row per case (as required by `tbImportAcData`), you must:
  1. Group by `(FallID, PID, Einschätzung, Aufnahme, Entlassung, Station)`.
  2. Pivot `SID → SID_value` using `IID-SID-ITEM.csv` as the translation key (SID code → target column name).
  3. Handle duplicates: last row wins (ordered by row position).
- **Key lookup file:** `IID-SID-ITEM.csv` maps every SID code to an IID (`E0I001`, `E2I222`, etc.) which maps to a target DB column.

#### epaAC-Data-2.csv — SAP wide format

- **Delimiter:** `;`
- **Structure:** One row per full assessment. Column headers are SAP export codes: `EPA0001`, `PATFAL`, `MANDT`, etc. Extremely wide (hundreds of columns).
- **Challenge:** SAP codes have no semantic meaning in isolation. Mapping requires a SAP-code → IID lookup, which is derivable from `IID-SID-ITEM.csv` combined with the SAP export manifest.
- **Strategy:** Send SAP column names + a sample of their data types to the LLM. The LLM returns an IID mapping for each; cache the result as a SAP→IID rule file.

#### epaAC-Data-3.csv — IID-coded two-row header

- **Delimiter:** `;`
- **Structure:** Two header rows. Row 1: German descriptive labels. Row 2: IID codes (`E2_I_226`, `E0_I_001`, etc.). Data starts on row 3.
- **Challenge:** The separator in IID codes uses `_` instead of the DB convention of no separator (`E2I226`). Normalize: strip underscores and lowercase letters.
- **Strategy:** This is the most directly mappable format. The IID code *is* the target column name after normalization. No LLM call required for column mapping — only for ambiguous edge cases.

#### epaAC-Data-4.xlsx — Excel, IID-coded

- **Structure:** Same logical structure as Data-3 but in `.xlsx` format. Read via `openpyxl` or `pandas.read_excel`. Headers are in IID format.
- **Strategy:** Same normalization as Data-3 after loading into a DataFrame.

#### epaAC-Data-5.csv — Base64-encoded headers

- **Delimiter:** `;`
- **Structure:** Column headers are Base64-encoded strings. Data rows contain values.
- **Strategy:**
  1. Decode each column header: `base64.b64decode(header).decode('utf-8')`.
  2. After decoding, treat as one of the formats above (usually German labels or IID codes).
  3. Send decoded names to the LLM mapping engine.

### 3.2 Synthetic Clinical Data

All files are comma-delimited CSVs with English headers.

| File | Rows | Target table | Notes |
|---|---|---|---|
| `synth_labs_1000_cases.csv` | 1,005 | `tbImportLabsData` | 15 analytes + `*_flag`, `*_ref_low`, `*_ref_high` per analyte |
| `synthetic_cases_icd10_ops.csv` | 50 | `tbImportIcd10Data` | Primary + secondary ICD-10, OPS codes, ward, dates, LOS |
| `synthetic_device_motion_fall_data.csv` | 24,000 | `tbImportDeviceMotionData` | 200 patients × 5 days × 24 hourly records |
| `synthetic_device_raw_1hz_motion_fall.csv` | 108,000 | `tbImportDevice1HzMotionData` | 5 patients × 6 hours × 3,600 records/hour |
| `synthetic_medication_raw_inpatient.csv` | 14,553 | `tbImportMedicationInpatientData` | 200 encounters, 3 record types |
| `synthetic_nursing_daily_reports_en.csv` | 181 | `tbImportNursingDailyReportsData` | 50 cases, 2–5 days each, free-text English |

### 3.3 Multi-Clinic Split Data

Directory: `split_data_pat_case_altered/`

The same patients and cases are split across 4 clinic-specific subsets, each with a different `patient_id` and `case_id` naming convention:

| Clinic | patient_id format | case_id format |
|---|---|---|
| Clinic A | `patientnr0095` | `CASE-0095` |
| Clinic B | `PAT-7177` | `7177` |
| Clinic C | `PAT_0056` | `CASE0056` |
| Clinic D | `pat-00078` | `00078` |

All four represent the same underlying patient population. Without cross-clinic identity resolution, a naive import will produce 4× phantom patients in the unified database. See Section 9 for the resolution strategy.

---

## 4. Database Schema

The unified target database (`DB/epacc.db`) is SQLite. The schema is defined in `DB/CreateImportTables_sqlite.sql`. All tables use `bigint` surrogate PKs auto-incremented by SQLite.

### 4.1 tbCaseData — Central anchor table

Every import table joins here via `coCaseId` (or `coPatientId` for device tables).

| Column | Type | Description |
|---|---|---|
| `cold` | bigint | Surrogate PK |
| `coE2I222` | bigint | Case number (the primary case identifier across the epaAC system) |
| `coPatientId` | datetime | Patient identifier |
| `coDateofBr` | datetime | Date of birth |
| `coAgeYears` | nvarchar | Age in years at time of assessment |
| `colcd` | nvarchar | ICD-coded primary diagnosis (denormalized from tbImportIcd10Data for quick access) |
| `coReciiringTyp` | nvarchar | Assessment type code |
| `coState` | nvarchar | Current care state |

**Normalization note:** `coE2I222` corresponds to the `FallNr` / `FallID` in source files. It is the canonical case number after integer normalization (see Section 6.1).

### 4.2 tbImportAcData — Nursing care assessments

One row per assessment episode. Contains 200+ coded columns from the epaAC instrument.

| Column family | Description |
|---|---|
| `cold`, `coCaseId` | Surrogate PK + FK to tbCaseData |
| `coE0I001` – `coE0I999` (smallint) | Base assessment items (E0 instrument) — scored values 0–99 |
| `coE2I001` – `coE2I999` (numeric/smallint) | Extended instrument items (E2) — subset have float values |
| `coE2I222` | Case number (also stored here for direct lookup) |
| `coE2I225` | Assessment date |
| `coE2I228` | Assessment type |

**Source mapping:**  

- Data-1 → pivot on SID → fill coE*I* columns  
- Data-2 → SAP code → IID → coE*I* columns  
- Data-3/4 → IID code directly → coE*I* columns  
- Data-5 → decode Base64 → then as Data-3  

### 4.3 tbImportLabsData — Laboratory results

One row per lab specimen (one `case_id` + `specimen_datetime`).

| Column | Type | Notes |
|---|---|---|
| `coCaseId` | bigint | FK to tbCaseData |
| `coE2I22` | bigint | Case number |
| `coPatientId` | datetime | Patient ID |
| `coE2I28` | datetime | Specimen datetime |
| `coSodium_mmol_L` | numeric | Na |
| `coPotassium_mmol_L` | numeric | K |
| `coCreatinine_umol_L` | numeric | Creatinine |
| `coEgfr_ml_min` | numeric | eGFR |
| `coGlucose_mmol_L` | numeric | Glucose |
| `coHemoglobin_g_dL` | numeric | Hb |
| `coLeukocytes_10e9_L` | numeric | WBC |
| `coThrombocytes_10e9_L` | numeric | Platelets |
| `coCrp_mg_L` | numeric | C-reactive protein |
| `coAlt_U_L` | numeric | ALT (liver) |
| `coAst_U_L` | numeric | AST (liver) |
| `coBilirubin_umol_L` | numeric | Total bilirubin |
| `coAlbumin_g_L` | numeric | Albumin |
| `coInr` | numeric | INR (coagulation) |
| `coLactate_mmol_L` | numeric | Lactate |
| `co<Analyte>_flag` | nvarchar | Per-analyte flag: valid values are `L`, `H`, or empty string only |
| `co<Analyte>_ref_low` | numeric | Lower reference bound for the analyte (source-specific) |
| `co<Analyte>_ref_high` | numeric | Upper reference bound for the analyte (source-specific) |

**Adaptive outlier detection (see Section 8):** If `*_ref_low` and `*_ref_high` are present for a row, they define the valid range. Any value outside that range triggers a quality flag. If reference ranges are absent, IQR-based detection runs on the current import batch.

### 4.4 tbImportIcd10Data — Diagnoses and procedures

| Column | Type | Notes |
|---|---|---|
| `coCaseId` | bigint | FK to tbCaseData |
| `coPrimary_icd10_code` | nvarchar | e.g. `J18.0` |
| `coPrimary_icd10_description_en` | nvarchar | English label |
| `coSecondary_icd10_codes` | nvarchar | Semicolon-delimited list |
| `coSecondary_icd10_descriptions_en` | nvarchar | Corresponding labels |
| `coOps_codes` | nvarchar | Semicolon-delimited OPS procedure codes |
| `coOps_descriptions_en` | nvarchar | Corresponding labels |
| `coWard` | nvarchar | Ward at time of diagnosis |
| `coAdmission_datetime` | datetime | |
| `coDischarge_datetime` | datetime | |
| `coLength_of_stay_days` | smallint | Derived field; validate range 0–365 (flag 999 as unrealistic) |

### 4.5 tbImportNursingDailyReportsData — Free-text nursing reports

| Column | Type | Notes |
|---|---|---|
| `coCaseId` | bigint | FK to tbCaseData |
| `coE4I001` | nvarchar | Mapped structured field (if NLP extraction applied) |
| `coE4I002` | smallint | Mapped structured field |
| `coE4I007` | smallint | Mapped structured field |
| `coNursing_note_free_text` | nvarchar | Raw free text — stored as-is, never sent to external LLM |
| `coReport_date` | datetime | |
| `coShift` | nvarchar | e.g. `day`, `night`, `evening` |
| `coWard` | nvarchar | |

**NLP strategy:** Use a locally-deployed NLP model or spaCy pipeline to extract structured fields (mobility score, symptoms mentioned, interventions noted) from the free text. The raw text is stored alongside any extracted structure. Free text is **never** sent to the cloud LLM.

### 4.6 tbImportMedicationInpatientData — Medication records

One row per record. Three `record_type` values share the same table.

| Column | Present in | Notes |
|---|---|---|
| `coPatient_id` | all | Patient identifier |
| `coEncounter_id` | all | Inpatient stay ID |
| `coRecord_type` | all | `ORDER`, `CHANGE`, or `ADMIN` |
| `coOrder_id` | ORDER/CHANGE/ADMIN | Links CHANGE and ADMIN back to originating ORDER |
| `coMedication_code_atc` | ORDER/CHANGE | ATC classification code |
| `coMedication_name` | ORDER/CHANGE | Human-readable drug name |
| `coRoute` | ORDER/CHANGE | Administration route (oral, IV, etc.) |
| `coDose` | ORDER/CHANGE/ADMIN | Prescribed or administered dose |
| `coDose_unit` | ORDER/CHANGE/ADMIN | e.g. `mg`, `ml`, `IU` |
| `coFrequency` | ORDER/CHANGE | e.g. `BID`, `TID`, `QD` |
| `coOrder_start_datetime` | ORDER/CHANGE | |
| `coOrder_stop_datetime` | ORDER | |
| `coIs_prn` | ORDER | 1 = as-needed, 0 = scheduled |
| `coIndication` | ORDER | Clinical reason |
| `coPrescriber_role` | ORDER | e.g. `physician`, `nurse_practitioner` |
| `coOrder_status` | ORDER | e.g. `active`, `discontinued` |
| `coAdministration_datetime` | ADMIN | |
| `coAdministered_dose` | ADMIN | May differ from prescribed dose |
| `coAdministration_status` | ADMIN | `given`, `missed`, `held`, `refused` |
| `coNote` | ADMIN | Optional free-text administration note |

### 4.7 tbImportDeviceMotionData — Hourly motion/fall aggregates

| Column | Type | Notes |
|---|---|---|
| `coPatient_id` | nvarchar | Sensor-assigned patient ID |
| `coTimestamp` | datetime | Hourly bucket start time |
| `coMovement_index_0_100` | nvarchar | Aggregate motion intensity (0–100 scale) |
| `coMicro_movements_count` | nvarchar | Count of position micro-changes per hour |
| `coBed_exit_detected_0_1` | nvarchar | 1 if bed exit occurred during the hour |
| `coFall_event_0_1` | nvarchar | 1 if fall detected |
| `coImpact_magnitude_g` | nvarchar | Only populated on fall rows (g-force of impact) |
| `coPost_fall_immobility_minutes` | nvarchar | Only populated on fall rows |
| `coE3I001`–`coE3I004` | nvarchar | Additional coded device fields |

**Note:** `coImpact_magnitude_g` and `coPost_fall_immobility_minutes` are sparse (null except on fall rows). Treat NULL on non-fall rows as expected/valid.

### 4.8 tbImportDevice1HzMotionData — Raw 1 Hz accelerometer + mattress pressure

| Column | Type | Notes |
|---|---|---|
| `coPatient_id` | nvarchar | Patient identifier |
| `coDevice_id` | nvarchar | Physical sensor unit ID |
| `coTimestamp` | datetime | 1-second precision |
| `coBed_occupied_0_1` | smallint | 0 during bed-exit phase |
| `coMovement_score_0_100` | nvarchar | Instantaneous movement score |
| `coAccel_x_m_s2` | nvarchar | X-axis acceleration (m/s²) |
| `coAccel_y_m_s2` | nvarchar | Y-axis acceleration (m/s²) |
| `coAccel_z_m_s2` | nvarchar | Z-axis acceleration (m/s²) |
| `coAccel_magnitude_g` | nvarchar | Combined accelerometer magnitude (g) |
| `coPressure_zone1_0_100` | nvarchar | Mattress zone 1 pressure (0–100) |
| `coPressure_zone2_0_100` | nvarchar | Mattress zone 2 pressure |
| `coPressure_zone3_0_100` | nvarchar | Mattress zone 3 pressure |
| `coPressure_zone4_0_100` | nvarchar | Mattress zone 4 pressure |
| `coBed_exit_event_0_1` | smallint | Edge-triggered: 1 on the first sample of a bed-exit |
| `coBed_return_event_0_1` | smallint | Edge-triggered: 1 on the first sample of a bed-return |
| `coFall_event_0_1` | smallint | 1 on the sample containing the fall impact |
| `coImpact_magnitude_g` | nvarchar | g-force at fall moment (sparse) |
| `coEvent_id` | nvarchar | UUID assigned to a discrete event, null otherwise |

**Signal logic:**
- A **bed-exit** produces a short motion burst, then `coBed_occupied_0_1 = 0` for the absent phase.
- A **fall** produces a large `coAccel_magnitude_g` spike, followed by a prolonged immobility phase (all motion scores near zero).

---

## 5. Format Detection Logic

The pipeline must detect source format automatically before invoking the mapping engine. Apply these checks in order:

```
1. Check file extension:
   .xlsx → load with openpyxl, detect header style (IID vs descriptive)

2. Load first 5 rows as raw text:
   a. Try comma delimiter → if column count ≥ 5 and consistent → COMMA_CSV
   b. Try semicolon delimiter → if column count ≥ 5 and consistent → SEMI_CSV

3. For SEMI_CSV, check row 1 headers:
   a. All headers decodable from Base64 → FORMAT_BASE64
      (try base64.b64decode on first 3 headers; if all succeed → BASE64)
   b. Headers match pattern SAP_EXPORT_CODE (e.g. "EPA\d{4}", "PATFAL", "MANDT") → FORMAT_SAP
   c. Row 2 exists and contains IID-style codes (matches regex [A-Z]\d_I_\d{3}) → FORMAT_IID_TWO_ROW
   d. Columns are "FallID;PID;SID;SID_value" or similar → FORMAT_LONG_PIVOT
   e. Default → FORMAT_WIDE_DESCRIPTIVE (generic wide format, send headers to LLM)
```

### Format-specific parsing

| Format | Parsing action |
|---|---|
| `FORMAT_LONG_PIVOT` | Group by case keys, pivot SID→SID_value using IID-SID-ITEM.csv |
| `FORMAT_SAP` | Apply SAP→IID lookup table; send unknowns to LLM |
| `FORMAT_IID_TWO_ROW` | Use row 2 as effective header; normalize underscores (E2_I_226 → E2I226) |
| `FORMAT_BASE64` | Decode all headers, then re-detect (recurse once) |
| `FORMAT_WIDE_DESCRIPTIVE` | Send column names to LLM mapping engine |
| `.xlsx / IID` | Same as FORMAT_IID_TWO_ROW after DataFrame load |

---

## 6. Normalization Rules

### 6.1 case_id normalization

Source files represent the same case number in multiple ways. All must normalize to a plain integer:

```python
import re

def normalize_case_id(raw: str) -> int | None:
    if raw is None or str(raw).strip() == "":
        return None  # → row is dropped (mandatory field)
    # Strip known prefixes
    cleaned = re.sub(r"(?i)^case[-_]?", "", str(raw).strip())
    # Strip leading zeros
    cleaned = cleaned.lstrip("0") or "0"
    try:
        return int(cleaned)
    except ValueError:
        return None  # → row is dropped
```

Examples: `CASE-0135` → `135`, `0135` → `135`, `135` → `135`.

### 6.2 Null value detection

The following string values are treated as `NULL` in any non-mandatory column:

```
NULL · Missing · unknow · NaN · N/A · (whitespace-only)
```

**Implementation:** After loading a DataFrame, apply `df.replace(NULL_STRINGS, np.nan)` before any further processing. The list should be matched case-insensitively and with leading/trailing whitespace stripped.

Mandatory columns (`case_id`, `patient_id`) are **exempt** from null substitution — if they match a null string, drop the row entirely.

### 6.3 Date format unification

Try parsers in this priority order. Stop at the first success:

| Priority | Format | Example |
|---|---|---|
| 1 | ISO 8601 | `2025-06-12`, `2025-06-12T14:30:00` |
| 2 | European (DD.MM.YYYY) | `29.10.2025` |
| 3 | US readable (DD-Mon-YYYY) | `08-Jul-2025` |
| 4 | US slash (MM/DD/YYYY) | `07/08/2025` |
| 5 | Compact integer (YYYYMMDD) | `20260119` |
| 6 | Underscore-separated | `16_01_2026` |

After parsing, store all dates as ISO 8601 UTC strings in the database.

**Invalid dates:** Dates that fail all parsers, or that parse to a semantically impossible value (month 13, day 00, year > 2099 for clinical data), are flagged as `ERROR_INVALID_DATE` and sent to the correction queue.

### 6.4 Numeric cleaning

Before casting to float, apply:

```python
def clean_numeric(raw: str) -> float | None:
    if raw is None:
        return None
    # Strip non-numeric characters except . and -
    cleaned = re.sub(r"[^\d.\-]", "", str(raw))
    try:
        return float(cleaned)
    except ValueError:
        return None  # flag as ERROR_CORRUPTED_NUMERIC
```

This handles injected errors like `1.12ß`, `11.42ä`, `5@`, `0#`.

### 6.5 Duplicate handling

For epaAC-Data-1 (long format), duplicate rows (same FallID + SID) exist. The **last row** is authoritative (source system exports in chronological order). Sort by row index descending, then deduplicate on `(FallID, SID)` keeping first.

---

## 7. LLM Mapping Engine

### 7.1 What is and is not sent to the LLM

| ✅ Safe to send | ❌ Never send |
|---|---|
| Column names from source file | Any actual data values |
| Inferred data type (numeric, string, datetime) | Patient IDs |
| Sample format pattern (e.g. "values like CASE-0135, 0135, 135") | Lab measurements |
| Column position (index) | Free-text nursing notes |
| Target schema column names + types | Any PII |
| Error description for correction queue | Device sensor readings |

### 7.2 Mapping request format

```json
{
  "source_file": "synth_labs_1000_cases.csv",
  "source_columns": [
    {
      "name": "Na",
      "inferred_type": "numeric",
      "sample_format": "values in range 120–155"
    },
    {
      "name": "CaseID",
      "inferred_type": "string",
      "sample_format": "values like CASE-0135, 0135, 135"
    }
  ],
  "target_schema": {
    "tbImportLabsData": ["coSodium_mmol_L", "coCreatinine_umol_L", "..."],
    "tbCaseData": ["coE2I222", "coPatientId", "..."]
  }
}
```

### 7.3 Confidence model

The LLM returns a confidence score (0.0–1.0) alongside each proposed mapping:

| Confidence | Action |
|---|---|
| ≥ 0.85 | Auto-commit. Write to DB immediately. |
| 0.60–0.84 | Tentative commit. Flag in dashboard as "review recommended". |
| < 0.60 | Hold. Send to manual correction queue. Do not load until reviewed. |

### 7.4 Rule caching

Once a mapping is confirmed (auto-committed or manually approved), persist it as a JSON rule file:

```json
{
  "source_schema_fingerprint": "sha256_of_column_name_list",
  "rules": [
    {
      "source_column": "Na",
      "target_table": "tbImportLabsData",
      "target_column": "coSodium_mmol_L",
      "confidence": 0.97,
      "confirmed_by": "auto",
      "confirmed_at": "2026-03-19T10:22:00Z"
    }
  ]
}
```

On subsequent imports, compute the source schema fingerprint and check for an existing rule file. If a match exists with confidence ≥ 0.85, skip the LLM call entirely. If the fingerprint partially matches (same columns in different order), reuse confirmed rules and only call the LLM for new or changed columns.

### 7.5 Prompt construction

```python
SYSTEM_PROMPT = """
You are a healthcare data schema mapping assistant.
You will receive a list of source columns (names + metadata only, no patient data)
and a target database schema. For each source column, identify the best matching
target column and return a confidence score from 0.0 to 1.0.

Return ONLY a JSON array. No preamble, no explanation. Example:
[
  {"source": "Na", "target_table": "tbImportLabsData", "target_column": "coSodium_mmol_L", "confidence": 0.97},
  {"source": "CaseID", "target_table": "tbCaseData", "target_column": "coE2I222", "confidence": 0.91}
]
"""
```

---

## 8. Adaptive Validation & Outlier Detection

The pipeline detects errors without hardcoded per-column rules. Each strategy is adaptive: it derives its expected range or pattern from the data itself or from embedded reference metadata.

### 8.1 Numeric range validation (lab values)

**Step 1 — Use embedded reference ranges if present:**
```python
for col in analyte_columns:
    ref_low  = row[f"{col}_ref_low"]
    ref_high = row[f"{col}_ref_high"]
    if ref_low is not None and ref_high is not None:
        if not (ref_low <= row[col] <= ref_high):
            flag_error(row, col, "OUT_OF_REF_RANGE")
```

**Step 2 — Biological impossibility check:** All lab values must be ≥ 0. Negative numerics are biologically impossible for the analytes in scope. Flag `ERROR_NEGATIVE_VALUE` regardless of reference ranges.

**Step 3 — IQR fallback (no reference ranges):**
```python
Q1, Q3 = df[col].quantile([0.25, 0.75])
IQR = Q3 - Q1
lower_fence = Q1 - 3 * IQR
upper_fence = Q3 + 3 * IQR
df.loc[(df[col] < lower_fence) | (df[col] > upper_fence), "quality_flag"] = "OUTLIER_IQR"
```

### 8.2 Date validation

After date parsing (Section 6.3), apply:
- **Impossible calendar values:** month 13, day 0, year < 1900 or year > 2099 → `ERROR_INVALID_DATE`
- **Future dates in clinical context:** admission dates after today → `WARN_FUTURE_DATE`
- **Length-of-stay sanity:** `length_of_stay = 999` → `WARN_UNREALISTIC_LOS`

### 8.3 ID pattern validation

```python
def extract_pattern(sample_ids: list[str]) -> re.Pattern:
    """Derive regex from first 20 valid IDs in the column."""
    # e.g. ["PAT-0001", "PAT-0002"] → r"^PAT-\d{4}$"
    patterns = [_to_pattern(s) for s in sample_ids[:20]]
    dominant = Counter(patterns).most_common(1)[0][0]
    return re.compile(dominant)

# Flag any ID not matching the dominant pattern
df["id_error"] = ~df["patient_id"].apply(lambda x: bool(pattern.match(str(x))))
```

### 8.4 Flag value allowlist

For all `*_flag` columns in `tbImportLabsData`, enforce:
```python
VALID_FLAGS = {"L", "H", ""}

def validate_flag(raw: str) -> str | None:
    cleaned = str(raw).strip() if raw else ""
    if cleaned in VALID_FLAGS:
        return cleaned
    # Flag invalid values: "LL", "HH", "unknown", "LL\t" etc.
    return None  # → ERROR_INVALID_FLAG
```

### 8.5 Unrealistic clinical values

Hard-coded sanity checks for a small number of domain-specific fields:

| Field | Valid range | Error code |
|---|---|---|
| `length_of_stay_days` | 0–365 | `ERROR_UNREALISTIC_LOS` |
| `age_years` | 0–130 | `ERROR_UNREALISTIC_AGE` |
| `movement_index_0_100` | 0–100 | `ERROR_OUT_OF_SCALE` |
| `pressure_zone*_0_100` | 0–100 | `ERROR_OUT_OF_SCALE` |

---

## 9. Cross-Clinic Identity Resolution

The `split_data_pat_case_altered/` dataset splits the same population across 4 clinics with different ID schemes. A naive import creates phantom duplicates in the unified DB.

### Strategy: Facility-scoped namespace

Each ingested record is tagged with a `facility_id` (derived from the source folder or a clinic config file). The global patient identifier is a composite:

```
global_patient_id = hash(facility_id + ":" + normalized_local_patient_id)
```

The `tbCaseData` table stores both:
- `coPatientId` = `global_patient_id` (consistent cross-clinic key)
- `coLocalPatientId` = original local ID (preserved for audit)
- `coFacilityId` = source facility identifier

When loading data from `split_data_pat_case_altered/`, apply `case_id` normalization (Section 6.1) first, then scope by facility. The same underlying case `135` from Clinic A (`CASE-0135`) and Clinic B (`135`) are the same record only if `facility_id` also matches. Do not merge across clinics without explicit linkage evidence.

---

## 10. Known Error Types (Test Dataset)

The `Endtestdaten_mit_Fehlern_*` files contain the same data as the clean set but with injected errors. The pipeline must detect and flag all of the following:

| Error category | Examples | Detection method | Error code |
|---|---|---|---|
| Inconsistent column names | `CaseID` vs `case_id`, `Na` vs `sodium` | LLM mapping + confidence threshold | `WARN_COLUMN_MAPPING` |
| Inconsistent date formats | `2025-06-12`, `08-Jul-2025`, `29.10.2025`, `20260119`, `Mar 02 2025`, `16_01_2026` | Ranked parser list | `WARN_DATE_FORMAT_NORMALIZED` |
| Invalid dates | `15-13-2024` (month 13), `00/00/0000` | Post-parse calendar check | `ERROR_INVALID_DATE` |
| Invalid flag values | `LL`, `HH`, `unknown` | Allowlist `{L, H, ""}` | `ERROR_INVALID_FLAG` |
| Corrupted numerics | `1.12ß`, `11.42ä`, `5@`, `0#` | Regex clean + cast attempt | `ERROR_CORRUPTED_NUMERIC` |
| Negative lab values | `-3.0`, `-0.01` | Biological lower bound ≥ 0 | `ERROR_NEGATIVE_VALUE` |
| Missing mandatory fields | Empty `patient_id`, empty `case_id` | Pre-processing check | `ERROR_MISSING_MANDATORY` |
| Inconsistent ID formats | `patientnr0095` vs `PAT-7177` vs `pat-00078` | Regex pattern extraction | `WARN_ID_FORMAT_VARIANT` |
| Unrealistic values | `length_of_stay = 999`, date `23.12.2099` | Domain sanity check | `WARN_UNREALISTIC_VALUE` |
| Trailing whitespace in flags | `LL\t` | Strip + allowlist check | `ERROR_INVALID_FLAG` |
| Duplicate rows | Same `(FallID, SID)` in long-format files | Dedup by row order | `INFO_DUPLICATE_RESOLVED` |

---

## 11. Dashboard Requirements

The frontend (Next.js) must display all of the following panels:

### 11.1 Import summary

- Count of files imported (total / successful / failed)
- Count of mappings (auto-committed / pending review / rejected)
- Count of active mapping alerts
- Count of quality errors by category

### 11.2 Data sources panel

- Treemap or bar chart: imported rows by source type (Labs, AC, Medication, etc.)
- Per-source: format detected, mapping strategy used, time of last import

### 11.3 Data quality panel

- Horizontal bar chart per data type: proportion of clean rows vs rows with incorrect values vs rows with missing values
- Clickable bars that expand into a per-column error breakdown
- Overall completeness score (% of mandatory fields populated across all tables)

### 11.4 Anomaly detection panel

- Table of flagged rows: source file, column, error code, current value, suggested correction
- Filter by error code, source, date range
- Confidence score heat map for LLM-mapped columns

### 11.5 Manual correction interface

- Queue of low-confidence mappings (confidence < 0.85) awaiting review
- Each entry shows: source column name, proposed target column, confidence score, sample values (non-PII: column name patterns only)
- User actions: **Approve** (write rule, commit rows), **Reject** (discard rows), **Override** (choose different target column from dropdown)
- Approved corrections update the rule cache immediately

### 11.6 Alerts

Real-time alert feed for:
- New import with mapping errors
- Column mapping confidence below threshold
- IQR outliers exceeding 5% of import batch
- Missing mandatory fields above 1% of import batch

---

## 12. On-Premises Deployment & Ollama Fallback

### Requirement

The solution must run fully on-premises ("offline capable"). No patient data, no clinical values, and no free text may leave the institutional network.

### LLM usage boundary

The Claude API is used exclusively for **column name and schema metadata** — a payload that contains zero patient information. This is safe for cloud LLM use. However, for institutions that prohibit any outbound API calls, the system supports a local model via [Ollama](https://ollama.ai).

### Configuration

```yaml
# config.yaml
llm:
  provider: "claude"          # "claude" | "ollama"
  claude:
    model: "claude-sonnet-4-6"
    api_key_env: "ANTHROPIC_API_KEY"
  ollama:
    model: "mistral:7b"       # or llama3, phi3, etc.
    base_url: "http://localhost:11434"
  confidence_threshold_auto: 0.85
  confidence_threshold_review: 0.60
```

### Switching to Ollama

```bash
# Pull a capable local model
ollama pull mistral:7b

# Set provider in config
echo "llm:\n  provider: ollama" >> config.yaml

# Run pipeline — identical interface, no outbound calls
python pipeline.py --source ./data/synth_labs_1000_cases.csv
```

Mistral 7B achieves acceptable column-name matching accuracy for standard medical terminology. For the epaAC SAP code format (highly domain-specific), the rule cache reduces LLM dependency significantly after the first import.

### Docker compose (offline bundle)

```yaml
version: "3.9"
services:
  api:
    build: ./backend
    ports: ["8000:8000"]
    volumes:
      - ./DB:/app/DB
      - ./data:/app/data
      - ./rules:/app/rules
    environment:
      - ANTHROPIC_API_KEY=${ANTHROPIC_API_KEY}

  frontend:
    build: ./frontend
    ports: ["3000:3000"]
    depends_on: [api]

  ollama:
    image: ollama/ollama
    ports: ["11434:11434"]
    volumes:
      - ollama_data:/root/.ollama

volumes:
  ollama_data:
```

---

## 13. Directory Structure

```
epacc/
│
├── DB/
│   ├── epacc.db                           # SQLite database (21 MB)
│   ├── CreateImportTables_sqlite.sql      # SQLite schema (authoritative)
│   ├── CreateImportTables.sql             # Original SQL Server schema (reference)
│   ├── load_data.py                       # CSV loader for synthetic data
│   └── load_epaac_data.py                 # CSV loader for epaAC-Data-3
│
├── data/
│   ├── epaAC-Data-1.csv                   # Long/pivot format (;-delimited)
│   ├── epaAC-Data-2.csv                   # SAP wide format (;-delimited)
│   ├── epaAC-Data-3.csv                   # IID two-row header (;-delimited)
│   ├── epaAC-Data-4.xlsx                  # IID format as Excel
│   ├── epaAC-Data-5.csv                   # Base64-encoded headers (;-delimited)
│   ├── IID-SID-ITEM.csv                   # SID→IID lookup table
│   ├── synth_labs_1000_cases.csv
│   ├── synthetic_cases_icd10_ops.csv
│   ├── synthetic_device_motion_fall_data.csv
│   ├── synthetic_device_raw_1hz_motion_fall.csv
│   ├── synthetic_medication_raw_inpatient.csv
│   └── synthetic_nursing_daily_reports_en.csv
│
├── split_data_pat_case_altered/
│   ├── clinic_a/                          # patientnr / CASE- format
│   ├── clinic_b/                          # PAT- / plain integer format
│   ├── clinic_c/                          # PAT_ / CASE format
│   └── clinic_d/                          # pat- / leading-zero integer format
│
├── Endtestdaten_ohne_Fehler_*/            # Clean ground-truth test set
├── Endtestdaten_mit_Fehlern_*/            # Same data with injected errors
│
├── backend/
│   ├── main.py                            # FastAPI entry point
│   ├── pipeline/
│   │   ├── detector.py                    # Format detection logic
│   │   ├── normalizer.py                  # Normalization + cleaning
│   │   ├── mapper.py                      # LLM mapping engine
│   │   ├── validator.py                   # Adaptive validation
│   │   └── loader.py                      # SQLite upsert
│   ├── rules/                             # Cached mapping rule files (.json)
│   └── config.yaml
│
├── frontend/
│   ├── pages/
│   │   ├── index.tsx                      # Dashboard main
│   │   ├── sources.tsx                    # Data sources panel
│   │   ├── quality.tsx                    # Quality & completeness
│   │   └── corrections.tsx               # Manual correction queue
│   └── components/
│
├── docker-compose.yml
└── README.md                              # This file
```

---

## 14. Setup & Running

### Prerequisites

- Python 3.11+
- Node.js 20+
- Docker + Docker Compose (optional, for Ollama bundle)

### Backend

```bash
cd backend
pip install fastapi uvicorn pandas openpyxl anthropic sqlalchemy pydantic
uvicorn main:app --reload --port 8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev
# → http://localhost:3000
```

### Run a single import

```bash
# Import lab CSV
curl -X POST http://localhost:8000/import \
  -F "file=@data/synth_labs_1000_cases.csv" \
  -F "target_table=tbImportLabsData"

# Import epaAC-Data-5 (Base64 headers — auto-detected)
curl -X POST http://localhost:8000/import \
  -F "file=@data/epaAC-Data-5.csv"
```

### Run against the error test set

```bash
python pipeline.py \
  --source ./Endtestdaten_mit_Fehlern_labs.csv \
  --compare ./Endtestdaten_ohne_Fehler_labs.csv \
  --report error_detection_report.json
```

---

## 15. Judging Criteria

| Criterion | Weight | What the judges look for |
|---|---|---|
| **Viability & business applicability** | 25% | Does it work with real epaSOLUTIONS data patterns? Is the business case credible (€800M–€1.6B efficiency argument)? Is it deployable without rearchitecting the existing product? |
| **Complexity & technical sophistication** | 20% | Is the LLM integration meaningful (not just a rename tool)? Does the adaptive validation logic handle the full error taxonomy? Is the pivot/long-format transform correctly implemented? |
| **Feasibility & maturity level** | 20% | Does the prototype actually run on the provided datasets? Are the error detection rates verifiable against the clean test set? Is the on-premises requirement satisfied? |
| **Creativity & innovation** | 15% | Does it introduce anything beyond the baseline spec (e.g. cross-clinic deduplication, LLM confidence model, rule caching, Ollama fallback, NLP for nursing notes)? |
| **Design & usability** | 10% | Is the dashboard usable without training? Is the correction queue workflow intuitive? Are error alerts actionable? |
| **Presentation quality** | 10% | Clear narrative, well-structured slides, live demo of at least one end-to-end import and one manual correction. |

---

*ePA-CC GmbH · Bernhard May Str. 58, Haus J · 65203 Wiesbaden, Germany · www.epa-cc.de*