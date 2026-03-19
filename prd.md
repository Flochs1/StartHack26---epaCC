# Product Requirements Document
## epaCC — Smart Health Data Mapping
**Version:** 1.0  
**Date:** 2026-03-19  
**Status:** Draft — Hackathon Submission  
**Authors:** Team [Name]  
**Stakeholders:** Birgit Sippel (CEO) · Dr. Madlen Fiebig (Head of Products & Science) · Andreas Scherzinger (CTO) · Lewis Koua (Data Engineer) · Michael Roth (Software Developer / UI/UX) · Lena Frischen (Data Scientist)

---

## Table of Contents

1. [Executive Summary](#1-executive-summary)
2. [Problem Definition](#2-problem-definition)
3. [Goals & Non-Goals](#3-goals--non-goals)
4. [Users & Personas](#4-users--personas)
5. [Functional Requirements](#5-functional-requirements)
6. [Non-Functional Requirements](#6-non-functional-requirements)
7. [System Architecture](#7-system-architecture)
8. [Data Model](#8-data-model)
9. [Pipeline Specification](#9-pipeline-specification)
10. [LLM Integration Policy](#10-llm-integration-policy)
11. [Dashboard & UI Requirements](#11-dashboard--ui-requirements)
12. [Error Taxonomy & Detection Rules](#12-error-taxonomy--detection-rules)
13. [Security & Compliance](#13-security--compliance)
14. [Constraints & Assumptions](#14-constraints--assumptions)
15. [Milestones & Delivery](#15-milestones--delivery)
16. [Success Metrics](#16-success-metrics)
17. [Open Questions & Risks](#17-open-questions--risks)

---

## 1. Executive Summary

ePA-CC GmbH operates an evidence-based care assessment platform used by **1,400+ healthcare institutions** and **630,000+ active users** across the DACH region. Every institution generates clinical data daily — assessments, lab results, diagnoses, medication records, sensor readings, and nursing notes — but no two institutions store or export this data in the same format.

Today, harmonizing these sources into a unified database requires manual engineering work for every new data supplier. This does not scale. It blocks analytics, slows product development, and leaves most of the data inaccessible for operational or predictive use.

This PRD specifies **Smart Health Data Mapping**: an intelligent, on-premises-deployable ETL application that automatically ingests healthcare data from any supported source format, maps columns to a unified target schema using an LLM (on column metadata only — no patient data), detects and flags data quality errors, and surfaces everything through a real-time monitoring dashboard with a manual correction interface.

The system targets a **1–2% efficiency gain** across the DACH healthcare market — worth **€800 million to €1.6 billion in annual savings** at market scale — and directly enables ePA-CC's roadmap toward a digital twin of care situations across its customer base.

---

## 2. Problem Definition

### 2.1 Current State

Healthcare data at ePA-CC's customer institutions arrives in at minimum six structural families:

| Source type | Structural challenge |
|---|---|
| Hospital Information Systems (HIS) | Proprietary column naming conventions, often SAP-derived codes |
| Lab software exports | Inconsistent analyte names (`Na`, `Natrium`, `sodium_mmol_L`), varying reference range formats |
| Excel manual exports | No schema enforcement, version drift between exports, merged header cells |
| epaAC assessment exports | Five distinct export formats for identical semantic content (long pivot, SAP wide, IID-coded, Excel, Base64-encoded) |
| IoT / sensor devices | High-frequency time-series data with device-specific field naming |
| Free-text nursing documentation | Entirely unstructured; requires NLP to extract any structured signal |

In the current workflow, a data engineer must manually inspect each new source, write a bespoke mapping script, validate it against the target schema, and repeat this for every institution onboarded. Estimated time per new source: **8–40 hours**. With 1,400 institutions and multiple export formats each, this represents an untenable ongoing maintenance burden.

### 2.2 Root Cause

The problem is not that the data is bad — it is that the same clinical concepts are expressed in structurally incompatible ways across systems that were never designed to interoperate. There is no single industry standard for how a hospital exports its nursing assessment data. This is a structural property of the DACH healthcare IT market and will not change on its own.

### 2.3 Consequence of Inaction

Without harmonization:
- Analytics and model training require source-specific preprocessing per institution, making cross-institution comparisons unreliable.
- Product features that depend on a unified data foundation (predictive risk scores, benchmarking, digital twin of care) cannot be built.
- Each new customer onboarding carries a hidden data engineering cost that grows linearly with the customer base.
- The 5% of inpatient cases that incur avoidable complications (each costing €3,000–5,000 in additional care) remain invisible to prevention systems that could otherwise flag them.

---

## 3. Goals & Non-Goals

### 3.1 Goals

**G1 — Automated format detection:** The system must identify the structural format of any supported input file (CSV, XLSX, long-pivot, SAP-coded, IID-coded, Base64-encoded) without human configuration.

**G2 — Intelligent column mapping:** The system must map source columns to target schema columns automatically, using an LLM operating on column metadata only. No patient data leaves the local network.

**G3 — Confidence-gated loading:** Mappings with confidence ≥ 0.85 are auto-committed. Mappings below this threshold are held for human review before any data is written to the database.

**G4 — Adaptive data quality validation:** The system must detect all error categories listed in Section 12 without hardcoded per-column rules. Validation strategies must adapt to the column's data type, embedded reference metadata, and the statistical distribution of the current import batch.

**G5 — Rule caching:** Confirmed mappings are persisted as reusable rule files. Subsequent imports from the same source schema bypass the LLM call entirely.

**G6 — Cross-clinic identity resolution:** Patients appearing across multiple clinics with different local ID formats must be scoped to a consistent global identity without merging across clinic boundaries.

**G7 — Interactive dashboard:** A web-based dashboard must display data provenance, quality metrics, anomaly alerts, and a correction queue in real time.

**G8 — On-premises deployability:** The complete system — including an LLM inference capability — must run within an institution's own infrastructure with no mandatory external API calls.

**G9 — Unified SQLite target schema:** All harmonized data must load into the 8-table schema defined in `DB/CreateImportTables_sqlite.sql`, which is compatible with epaSOLUTIONS.

### 3.2 Non-Goals

**NG1 — Real-time streaming ingestion:** The current scope is batch import (file-based). Event-driven or streaming ingestion from live HIS systems is out of scope for v1.

**NG2 — Schema evolution / migration:** The system maps to the existing target schema. Adding new tables or columns to the target schema requires a separate engineering effort and is out of scope.

**NG3 — De-identification / anonymization:** The system assumes input data has already been anonymized or is being processed within a legally permissible environment. De-identification is not performed by this system.

**NG4 — Cross-institution patient merging:** The cross-clinic resolution (Section 9 of README) scopes patients by `facility_id`. Merging patient identities across different institutions (e.g. recognizing that Patient A at Hospital 1 is the same person as Patient B at Hospital 2) is out of scope.

**NG5 — Analytics and reporting beyond quality monitoring:** The dashboard shows data quality and provenance. Downstream clinical analytics, risk scoring, and reporting are separate products that consume the unified database.

**NG6 — Natural language querying of the database:** Users interact with data through the structured dashboard UI, not through free-text queries against the database.

---

## 4. Users & Personas

### 4.1 Primary Persona — Data Engineer (Lewis)

**Role:** Data Engineer at ePA-CC  
**Technical level:** High  
**Primary task:** Onboarding new institution data sources, monitoring import health, resolving mapping failures  
**Pain point today:** Writes bespoke ETL scripts for every new source; spends most of his time on structural mapping rather than analytics  
**What success looks like:** A new CSV lands in the ingest folder, format is detected automatically, 90%+ of columns map with confidence ≥ 0.85, and the dashboard shows zero unresolved errors  

### 4.2 Secondary Persona — Data Scientist (Lena)

**Role:** Data Scientist at ePA-CC  
**Technical level:** Medium-high (statistics, ML; less systems engineering)  
**Primary task:** Consuming harmonized data for model training; identifying data quality issues that affect model reliability  
**Pain point today:** Spends 60–70% of project time on data cleaning because upstream harmonization is inconsistent  
**What success looks like:** Queries `tbImportLabsData` and gets clean, normalized records with quality flags already applied; outliers are pre-labeled, not hidden  

### 4.3 Tertiary Persona — Head of Products (Dr. Madlen)

**Role:** Head of Products & Science  
**Technical level:** Low (domain expert, not an engineer)  
**Primary task:** Understanding the completeness and reliability of the data foundation for product planning  
**What success looks like:** Opens the dashboard and sees a clear, single-screen summary of import health across all active institutions — no SQL, no scripts  

### 4.4 Out-of-Scope User

Clinical staff (nurses, physicians) are **not** users of this system. The dashboard is an internal engineering and analytics tool. Clinical-facing interfaces are downstream products that consume the unified database.

---

## 5. Functional Requirements

Requirements are tagged `MUS` (must have), `SHO` (should have), or `COL` (could have / nice to have).

### 5.1 Ingestion

| ID | Priority | Requirement |
|---|---|---|
| F-ING-01 | MUS | Accept file uploads via REST API endpoint (`POST /import`). Supported formats: `.csv`, `.xlsx`. |
| F-ING-02 | MUS | Accept files via local watched folder (configurable path). Any file dropped into the folder triggers an import job. |
| F-ING-03 | MUS | Detect file delimiter automatically (comma, semicolon). Reject files where delimiter detection is ambiguous and flag in dashboard. |
| F-ING-04 | MUS | Detect encoding (UTF-8, Latin-1, Windows-1252). Recode to UTF-8 before processing. |
| F-ING-05 | SHO | Support multi-file batch imports: a folder of CSVs from one institution processed as a single import job. |
| F-ING-06 | COL | Support PDF ingestion for structured form extraction (discharge letters, assessment forms). |

### 5.2 Format Detection

| ID | Priority | Requirement |
|---|---|---|
| F-FMT-01 | MUS | Detect `FORMAT_LONG_PIVOT` (Data-1 style): columns include `SID` and `SID_value` or equivalent long-format markers. |
| F-FMT-02 | MUS | Detect `FORMAT_SAP`: headers match regex `[A-Z]{2,6}\d{4}` or known SAP field names (`PATFAL`, `MANDT`). |
| F-FMT-03 | MUS | Detect `FORMAT_IID_TWO_ROW`: second row of the file contains IID-pattern codes (`[A-Z]\d_I_\d{3}`). |
| F-FMT-04 | MUS | Detect `FORMAT_BASE64`: headers are valid Base64 strings. Decode and re-detect (one recursion level). |
| F-FMT-05 | MUS | Default to `FORMAT_WIDE_DESCRIPTIVE` and route to LLM mapping when no specific format is detected. |
| F-FMT-06 | SHO | Log detected format + confidence in the import audit trail. |

### 5.3 Normalization

| ID | Priority | Requirement |
|---|---|---|
| F-NRM-01 | MUS | Normalize `case_id`: strip `CASE-`, `CASE_`, leading zeros; cast to integer. Rows with null or unnormalizable `case_id` are dropped and logged. |
| F-NRM-02 | MUS | Normalize `patient_id`: same logic as `case_id`. Rows with null `patient_id` are dropped and logged. |
| F-NRM-03 | MUS | Detect and replace null-equivalent strings: `NULL`, `Missing`, `unknow`, `NaN`, `N/A`, whitespace-only → `NULL`. Case-insensitive match. |
| F-NRM-04 | MUS | Unify date formats: parse using ranked parser list (ISO 8601, European, US readable, US slash, compact integer, underscore-separated). Store as ISO 8601 UTC. |
| F-NRM-05 | MUS | Clean corrupted numeric values: strip non-numeric characters (except `.` and `-`), attempt cast, flag failures as `ERROR_CORRUPTED_NUMERIC`. |
| F-NRM-06 | MUS | Handle epaAC Data-1 pivot: group by case keys, pivot `SID→SID_value` using `IID-SID-ITEM.csv`. Last row wins on duplicates. |
| F-NRM-07 | SHO | Normalize IID codes: strip underscores from `E2_I_226` style to produce `E2I226`. |

### 5.4 LLM Mapping

| ID | Priority | Requirement |
|---|---|---|
| F-MAP-01 | MUS | Send only column names, inferred data types, and sample format patterns to the LLM. No patient data values. |
| F-MAP-02 | MUS | Return a confidence score (0.0–1.0) for every proposed column mapping. |
| F-MAP-03 | MUS | Auto-commit mappings with confidence ≥ 0.85. |
| F-MAP-04 | MUS | Route mappings with confidence 0.60–0.84 to the dashboard review queue. Do not load rows until reviewed. |
| F-MAP-05 | MUS | Discard and flag mappings with confidence < 0.60. Block row load. |
| F-MAP-06 | MUS | Cache confirmed mappings as JSON rule files keyed by source schema fingerprint (SHA-256 of sorted column name list). |
| F-MAP-07 | MUS | On subsequent import of same schema fingerprint, skip LLM call and apply cached rules directly. |
| F-MAP-08 | MUS | Support Ollama as a drop-in LLM provider via `config.yaml` toggle. Identical request/response interface. |
| F-MAP-09 | SHO | Re-use partial rule cache: if 80%+ of columns match a cached schema, apply cached rules for matching columns and only query LLM for new/changed columns. |
| F-MAP-10 | COL | Display LLM mapping rationale (brief justification) alongside confidence score in the correction queue UI. |

### 5.5 Validation

| ID | Priority | Requirement |
|---|---|---|
| F-VAL-01 | MUS | For numeric lab columns: use embedded `*_ref_low` / `*_ref_high` as the valid range where present. Flag values outside range as `ERROR_OUT_OF_REF_RANGE`. |
| F-VAL-02 | MUS | For numeric lab columns without reference ranges: compute IQR on the import batch. Flag values beyond `Q1 - 3×IQR` or `Q3 + 3×IQR` as `WARN_OUTLIER_IQR`. |
| F-VAL-03 | MUS | Flag all negative numeric values in lab analyte columns as `ERROR_NEGATIVE_VALUE`. |
| F-VAL-04 | MUS | Validate lab flag columns against allowlist `{L, H, ""}`. Any other value → `ERROR_INVALID_FLAG`. Strip trailing whitespace before comparison. |
| F-VAL-05 | MUS | Validate date fields: reject impossible calendar values (month > 12, day = 0, year < 1900 or > 2099) as `ERROR_INVALID_DATE`. |
| F-VAL-06 | MUS | Extract dominant ID pattern via regex from first 20 valid values per ID column. Flag deviants as `WARN_ID_FORMAT_VARIANT`. |
| F-VAL-07 | SHO | Apply domain sanity bounds: `length_of_stay` 0–365, `age_years` 0–130, `*_0_100` scale fields 0–100. |
| F-VAL-08 | SHO | Flag future admission dates (`admission_datetime` > today) as `WARN_FUTURE_DATE`. |
| F-VAL-09 | COL | Cross-field consistency check: `discharge_datetime` ≥ `admission_datetime`. Flag inversions as `ERROR_DATE_INVERSION`. |

### 5.6 Loading

| ID | Priority | Requirement |
|---|---|---|
| F-LOD-01 | MUS | Load validated rows into the appropriate target table in `epacc.db` via incremental upsert (insert or replace on PK). |
| F-LOD-02 | MUS | Scope patient and case identities by `facility_id`. Generate `global_patient_id = hash(facility_id + ":" + normalized_local_patient_id)`. |
| F-LOD-03 | MUS | Preserve `local_patient_id` and `facility_id` in `tbCaseData` for audit. |
| F-LOD-04 | MUS | Log every load operation with: source file, target table, rows attempted, rows loaded, rows rejected, timestamp. |
| F-LOD-05 | SHO | Support transactional rollback: if >10% of rows in a batch fail validation, roll back the entire import and flag it for review rather than partial-loading. |

---

## 6. Non-Functional Requirements

### 6.1 Performance

| ID | Requirement |
|---|---|
| NF-PERF-01 | Process a 1,000-row CSV (e.g. `synth_labs_1000_cases.csv`) end-to-end (detect → normalize → map → validate → load) in under 30 seconds on standard developer hardware (8-core CPU, 16 GB RAM). |
| NF-PERF-02 | Process a 24,000-row hourly sensor CSV in under 2 minutes. |
| NF-PERF-03 | Process a 108,000-row 1Hz sensor CSV in under 10 minutes. |
| NF-PERF-04 | Dashboard must display import summary and quality charts within 2 seconds of page load for up to 1 million loaded rows. |
| NF-PERF-05 | LLM mapping call (column names only, ≤ 300 columns) must complete in under 10 seconds over a standard broadband connection (Claude API) or under 30 seconds on local hardware (Ollama). |

### 6.2 Reliability

| ID | Requirement |
|---|---|
| NF-REL-01 | An import failure (parsing error, LLM timeout, DB write error) must not corrupt previously loaded data. The system must fail gracefully with a logged error and no partial state. |
| NF-REL-02 | The rule cache must be append-only. No approved mapping rule may be silently overwritten. Conflicts must be flagged for human resolution. |
| NF-REL-03 | The system must tolerate missing optional columns in source files without failing the import. Only missing mandatory columns (`case_id`, `patient_id`) cause row rejection. |

### 6.3 Security & Data Residency

| ID | Requirement |
|---|---|
| NF-SEC-01 | No patient data values (clinical measurements, patient IDs, free text) may be transmitted outside the local network at any point in the pipeline. |
| NF-SEC-02 | LLM API calls must contain only: column names, inferred data types, sample format patterns (e.g. "values like CASE-0135"), and target schema metadata. This constraint is enforced in code, not by policy. |
| NF-SEC-03 | The application must run without internet access when configured with `llm.provider: ollama`. |
| NF-SEC-04 | All database files must be stored at a configurable local path. No cloud storage dependencies. |
| NF-SEC-05 | API endpoints must require authentication (Bearer token or equivalent) in production deployment. |

### 6.4 Maintainability

| ID | Requirement |
|---|---|
| NF-MNT-01 | Each pipeline stage (detect, normalize, map, validate, load) must be independently testable with a unit test suite. |
| NF-MNT-02 | Adding a new source format must require changes to only the detector module and, if needed, a new parser — not changes to the mapper, validator, or loader. |
| NF-MNT-03 | The mapping rule cache must be human-readable JSON so an engineer can inspect, audit, or manually correct any cached rule. |
| NF-MNT-04 | The system must log all import events in structured JSON (not plaintext) to support log aggregation. |

### 6.5 Portability

| ID | Requirement |
|---|---|
| NF-PRT-01 | The backend must run on Linux (x86-64) and macOS (Apple Silicon) without modification. |
| NF-PRT-02 | The entire stack must be deployable via `docker-compose up` with no additional configuration beyond an API key (if using Claude) or a local Ollama model. |
| NF-PRT-03 | The SQLite database must be the only required persistence layer. No Postgres, Redis, or other external services required for core operation. |

---

## 7. System Architecture

### 7.1 Components

```
┌──────────────────────────────────────────────────────────────┐
│  Ingestion Layer                                             │
│  REST API (FastAPI) · Watched folder daemon                  │
└────────────────────────────┬─────────────────────────────────┘
                             │ raw files
                             ▼
┌──────────────────────────────────────────────────────────────┐
│  Pipeline Engine (Python)                                    │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐  │
│  │  Detector    │→ │  Normalizer  │→ │  Mapper          │  │
│  │  (format)    │  │  (clean/IDs) │  │  (LLM / cache)   │  │
│  └──────────────┘  └──────────────┘  └────────┬─────────┘  │
│                                               │             │
│                                               ▼             │
│                                   ┌──────────────────────┐  │
│                                   │  Validator           │  │
│                                   │  (adaptive QA rules) │  │
│                                   └──────────┬───────────┘  │
│                                              │              │
│                                              ▼              │
│                                   ┌──────────────────────┐  │
│                                   │  Loader              │  │
│                                   │  (SQLite upsert)     │  │
│                                   └──────────────────────┘  │
└──────────────────────────────────────────────────────────────┘
         │ metadata only (column names)           │ SQL writes
         ▼                                        ▼
┌─────────────────┐                    ┌─────────────────────┐
│  LLM Service    │                    │  epacc.db (SQLite)  │
│  Claude API     │                    │  8-table schema     │
│  or             │                    └─────────────────────┘
│  Ollama (local) │                             │
└─────────────────┘                             │
                                                ▼
                              ┌───────────────────────────────┐
                              │  Dashboard (Next.js)          │
                              │  Quality · Provenance         │
                              │  Anomalies · Correction Queue │
                              └───────────────────────────────┘
```

### 7.2 API Endpoints

| Method | Path | Description |
|---|---|---|
| `POST` | `/import` | Upload a file for import. Accepts `multipart/form-data`. Optional `facility_id` and `target_table` overrides. |
| `GET` | `/imports` | List all import jobs with status, row counts, and error summary. |
| `GET` | `/imports/{job_id}` | Detailed status for a single import job. |
| `GET` | `/quality` | Aggregate quality metrics across all tables. |
| `GET` | `/corrections` | Pending mapping corrections (confidence < 0.85). |
| `POST` | `/corrections/{id}/approve` | Approve a mapping, write rule to cache, load held rows. |
| `POST` | `/corrections/{id}/reject` | Reject a mapping, discard held rows. |
| `POST` | `/corrections/{id}/override` | Override target column, approve, write rule, load. |
| `GET` | `/rules` | List all cached mapping rules. |
| `DELETE` | `/rules/{fingerprint}` | Delete a rule cache entry (forces LLM re-mapping on next import). |
| `GET` | `/health` | Service health check. |

---

## 8. Data Model

The target schema is defined in full in the README (`DB/CreateImportTables_sqlite.sql`). The following summarises the logical relationships:

```
tbCaseData                    ← central anchor
  └── tbImportAcData          (FK: coCaseId)
  └── tbImportLabsData        (FK: coCaseId)
  └── tbImportIcd10Data       (FK: coCaseId)
  └── tbImportNursingDailyReportsData  (FK: coCaseId)
  └── tbImportMedicationInpatientData  (FK: coPatientId — no case anchor)
  └── tbImportDeviceMotionData         (FK: coPatientId — no case anchor)
  └── tbImportDevice1HzMotionData      (FK: coPatientId — no case anchor)
```

**Key design decisions:**

Device and medication tables link via `coPatientId` rather than `coCaseId` because sensor monitoring and medication records often span multiple care episodes for the same patient and are not always tied to a specific inpatient case number.

`tbImportAcData` contains 200+ coded columns (`coE0I001`–`coE0I999`, `coE2I001`–`coE2I999`) because the epaAC instrument has a large item set. Rather than normalizing these into a long-format sub-table, they are stored wide for compatibility with the existing epaSOLUTIONS query pattern.

---

## 9. Pipeline Specification

### 9.1 Stage 1 — Format Detection

**Input:** Raw file bytes  
**Output:** Format enum + parser config  
**SLA:** < 500 ms  

Detection proceeds via a decision tree (full logic in README Section 5). The system must never require a human to specify the format manually on initial import.

### 9.2 Stage 2 — Normalization & Cleaning

**Input:** Raw DataFrame (post-parse)  
**Output:** Cleaned DataFrame with standardized IDs, dates, and null markers  
**SLA:** < 5 seconds per 10,000 rows  

All normalization is deterministic and rule-based. No LLM is involved in this stage.

**Critical path for epaAC Data-1 (long pivot):**
1. Load file → 5 columns (`FallID`, `PID`, `SID`, `SID_value`, metadata)
2. Load `IID-SID-ITEM.csv` → dict `{SID_code: IID_code}`
3. Map `SID` → IID code in each row
4. `df.pivot_table(index=[case_keys], columns="IID_code", values="SID_value", aggfunc="last")`
5. Flatten column names → target column names
6. Pass to Stage 3 for column-level mapping

### 9.3 Stage 3 — LLM Mapping

**Input:** List of `{column_name, inferred_type, sample_format}` objects + target schema  
**Output:** List of `{source_column, target_table, target_column, confidence}` objects  
**SLA:** < 10 seconds (Claude API) / < 30 seconds (Ollama)  

Before calling the LLM, compute `schema_fingerprint = sha256(sorted(column_names).join(","))`. Check the rule cache. If a matching entry exists with all columns confirmed, skip LLM and apply cached rules directly.

### 9.4 Stage 4 — Adaptive Validation

**Input:** Mapped DataFrame  
**Output:** DataFrame with `quality_flag` and `error_code` columns appended; rows split into `CLEAN` and `FLAGGED` subsets  
**SLA:** < 3 seconds per 10,000 rows  

Validation is adaptive: rules are derived from data characteristics (embedded reference ranges, IQR, regex patterns) rather than hardcoded per-column thresholds. See Section 12 for the complete error taxonomy.

### 9.5 Stage 5 — Load

**Input:** `CLEAN` subset DataFrame  
**Output:** Rows written to SQLite target table  
**SLA:** < 2 seconds per 1,000 rows  

Uses `INSERT OR REPLACE` (upsert) on the surrogate PK. If the batch failure rate exceeds 10%, the transaction is rolled back in full and the job status is set to `FAILED_BATCH_THRESHOLD`.

---

## 10. LLM Integration Policy

This section is a binding policy constraint, not guidance. Any implementation that violates these rules is non-compliant.

### 10.1 What may be sent to the LLM

- Column names from source files
- Inferred data types (`numeric`, `string`, `datetime`, `boolean`)
- Sample format patterns, expressed as structural descriptions only: e.g. "values like CASE-0135, 0135, 135" or "values in range 120–155". Actual patient values must not appear verbatim.
- Target schema: table names, column names, data types
- Error descriptions for correction queue context (e.g. "column Na could not be mapped with confidence > 0.85")

### 10.2 What must never be sent to the LLM

- Any actual patient data value (lab results, vital signs, diagnosis codes tied to a patient, medication records)
- Patient identifiers (patient_id, case_id, encounter_id)
- Free-text nursing notes
- Device sensor readings
- Any field that could identify an individual patient even indirectly

### 10.3 Enforcement

This constraint is enforced at the code level, not by policy. The `mapper.py` module accepts only a `List[ColumnMeta]` object — a typed structure that physically cannot contain row-level data. The DataFrame itself is never passed to the mapper. Code review must verify this boundary is not bypassed.

### 10.4 On-premises fallback

When `llm.provider` is set to `ollama` in `config.yaml`, all inference runs on a locally-deployed model. No network call is made. The Ollama interface is API-compatible with the Claude client wrapper so no other code changes are required.

Recommended local models by use case:

| Model | Size | Use case |
|---|---|---|
| `mistral:7b` | 4 GB | General column-name mapping, adequate for most sources |
| `llama3:8b` | 5 GB | Better reasoning for ambiguous SAP codes |
| `phi3:mini` | 2 GB | Fast, lower accuracy — suitable for rule-cache-heavy deployments |

---

## 11. Dashboard & UI Requirements

### 11.1 Layout

The dashboard is a single-page application with a persistent left navigation and a main content area. Navigation items:

- **Overview** — summary stats, recent imports, active alerts
- **Sources** — per-source import history and format breakdown
- **Quality** — completeness and error breakdown by table and column
- **Anomalies** — flagged rows and error detail
- **Corrections** — mapping review queue
- **Rules** — cached mapping rules management

### 11.2 Overview panel

Must display at a glance, without scrolling:

| Metric | Display format |
|---|---|
| Total files imported (all time) | Large numeric |
| Successful mappings | Large numeric + green indicator |
| Mapping alerts (pending corrections) | Large numeric + amber indicator |
| Quality errors (unresolved) | Large numeric + red indicator |
| Last import timestamp | Relative time ("3 minutes ago") |

### 11.3 Sources panel

- Treemap visualization: imported rows by source category (Labs, AC Assessments, Medication, Nursing Reports, Sensor, Diagnoses). Area proportional to row count. Clickable to drill down.
- Table below treemap: one row per import job. Columns: filename, detected format, mapping strategy, rows loaded, rows rejected, import time, status badge.

### 11.4 Quality panel

- Horizontal stacked bar chart per data type. Three segments: clean rows (green), incorrect values (amber), missing values (red). Percentages labeled.
- Clicking a bar expands a per-column breakdown table showing count of each error code per column.
- Overall data completeness score (0–100%) displayed prominently. Defined as: `(non-null mandatory fields / total mandatory field slots) × 100`.

### 11.5 Anomalies panel

- Filterable table: source file, table, column, error code, current value representation (non-PII), suggested correction, timestamp.
- Filter controls: error code multiselect, source file, date range, table name.
- Bulk actions: mark as reviewed, export filtered set to CSV.

### 11.6 Corrections panel

The manual correction queue for low-confidence mappings (confidence < 0.85). This is the highest-priority panel for the data engineer persona.

Each queue item shows:
- Source column name
- Proposed target table + column
- Confidence score (numeric + color band: amber 0.60–0.84, red < 0.60)
- Sample format description (non-PII)
- Row count held pending this correction

Actions per item:
- **Approve** — write rule to cache, load held rows, remove from queue
- **Reject** — discard held rows, log rejection, remove from queue
- **Override** — dropdown to select a different target column, then approve

The queue must show a count badge in the navigation when non-empty.

### 11.7 Rules panel

Read-only view of the rule cache. Columns: schema fingerprint (truncated), source column, target column, confidence, confirmed by (auto/user), confirmed at, import count (how many imports have used this rule).

Actions: delete a rule (forces re-mapping on next import). Deletion requires confirmation dialog.

### 11.8 Alert feed

A persistent alert banner or slide-in notification for:
- Import completed with errors (links to Anomalies panel)
- New items in correction queue (links to Corrections panel)
- Import failed (shows error summary inline)

---

## 12. Error Taxonomy & Detection Rules

All errors produce a structured `quality_event` record logged to the database alongside the affected row reference. The dashboard reads from this log.

| Error code | Severity | Category | Detection rule |
|---|---|---|---|
| `ERROR_MISSING_MANDATORY` | Critical | Completeness | `case_id` or `patient_id` is null or null-equivalent. Row is dropped. |
| `ERROR_INVALID_DATE` | High | Format | Date fails all 6 parsers, or parsed value is calendar-impossible (month > 12, day = 0). |
| `ERROR_CORRUPTED_NUMERIC` | High | Format | After stripping non-numeric chars, cast to float fails. |
| `ERROR_NEGATIVE_VALUE` | High | Clinical | Numeric lab value < 0. Biologically impossible for all analytes in scope. |
| `ERROR_INVALID_FLAG` | High | Format | Lab flag column value not in `{L, H, ""}` after whitespace strip. |
| `ERROR_OUT_OF_REF_RANGE` | Medium | Clinical | Numeric value outside embedded `*_ref_low` / `*_ref_high` bounds. |
| `ERROR_DATE_INVERSION` | Medium | Logical | `discharge_datetime` < `admission_datetime`. |
| `WARN_OUTLIER_IQR` | Medium | Statistical | Value beyond `Q1 - 3×IQR` or `Q3 + 3×IQR` (no ref ranges available). |
| `WARN_COLUMN_MAPPING` | Medium | Mapping | LLM confidence 0.60–0.84. Row held pending review. |
| `WARN_ID_FORMAT_VARIANT` | Low | Format | ID value does not match dominant regex pattern for that column. |
| `WARN_FUTURE_DATE` | Low | Clinical | `admission_datetime` or `specimen_datetime` is in the future. |
| `WARN_UNREALISTIC_VALUE` | Low | Clinical | `length_of_stay` > 365, `age_years` > 130, or scale field outside 0–100. |
| `INFO_DUPLICATE_RESOLVED` | Info | Dedup | Duplicate row found in long-format epaAC data. Last row kept per (FallID, SID). |
| `INFO_NULL_SUBSTITUTED` | Info | Cleaning | Null-equivalent string replaced with NULL. |
| `INFO_DATE_NORMALIZED` | Info | Cleaning | Date parsed from non-ISO format and stored as ISO 8601 UTC. |

---

## 13. Security & Compliance

### 13.1 Data Protection

The system processes healthcare data that may be subject to GDPR (EU), DSGVO (Germany), and cantonal health data regulations (Switzerland). The following design choices enforce data protection:

- **Local processing first:** The pipeline runs entirely within the institution's infrastructure. Data does not move to external systems.
- **LLM boundary enforcement:** Only column metadata is sent to external LLM APIs. This is structurally enforced, not policy-enforced (see Section 10.3).
- **No persistent raw data copy:** Source files are processed and then either archived in a configurable local folder or deleted, according to the institution's retention policy. The system does not retain a shadow copy.
- **Audit log:** Every import event, every mapping decision, every correction, and every load operation is logged with a timestamp and user identifier. Logs are append-only.

### 13.2 Access Control

- The API must support Bearer token authentication. In production, integrate with the institution's identity provider.
- The dashboard must support role-based access: `viewer` (read-only), `engineer` (approve/reject corrections), `admin` (delete rules, rollback imports).
- Default deployment has authentication disabled for local development only. Any network-exposed deployment must enable authentication.

### 13.3 Cryptographic Integrity

- Rule cache files are SHA-256 fingerprinted. Any modification to a rule file that changes its fingerprint triggers a warning on next load and requires re-confirmation.
- Import audit logs are append-only; past entries must not be modifiable.

---

## 14. Constraints & Assumptions

### Constraints

**C1 — Target schema is fixed.** The 8-table SQLite schema defined in `DB/CreateImportTables_sqlite.sql` is the authoritative target. This system must map to it, not replace or extend it.

**C2 — On-premises requirement is non-negotiable.** No architecture that requires a persistent cloud service for core functionality will be accepted. The LLM call is optional infrastructure; the pipeline must function in mapping-rule-only mode if the LLM is unavailable.

**C3 — No new dependencies on the epaSOLUTIONS product.** The unified database must remain compatible with the existing epaSOLUTIONS query interface. The import tables may not be renamed or restructured.

**C4 — Hackathon timeline.** The working prototype must be demonstrable within the hackathon window. Full production hardening (auth, HA, performance at 1M+ rows) is a post-hackathon milestone.

### Assumptions

**A1 —** Input data has already been exported from source systems and is available as files. The system does not connect to live HIS systems or databases.

**A2 —** `IID-SID-ITEM.csv` is provided and accurate. The pivot strategy for Data-1 depends on this file.

**A3 —** The epaAC instrument's item set is stable within the hackathon scope. New IID codes introduced after schema freeze are out of scope.

**A4 —** Anthropic's Claude API is accessible for development. Ollama is available as a fallback and must be tested before final submission.

**A5 —** Source data has been anonymized prior to submission. The system is not responsible for verifying anonymization quality.

---

## 15. Milestones & Delivery

| Milestone | Deliverable | Target |
|---|---|---|
| M1 — Core pipeline | Detect + normalize + load for comma-CSV synthetic data (labs, ICD-10, medication, sensors) | Hour 8 |
| M2 — epaAC formats | Format detection and parsing for all 5 epaAC formats including pivot and Base64 | Hour 16 |
| M3 — LLM mapping | Column mapping engine with confidence model and rule cache | Hour 20 |
| M4 — Validation | Full adaptive validation suite against `Endtestdaten_mit_Fehlern_*` | Hour 24 |
| M5 — Dashboard | Next.js dashboard with overview, quality, and corrections panels | Hour 30 |
| M6 — Ollama fallback | Local model deployment tested end-to-end | Hour 34 |
| M7 — Integration | Full pipeline running on all provided datasets; error detection rate measured against clean test set | Hour 38 |
| M8 — Presentation | PowerPoint deck, demo script, architecture diagram | Hour 40 |

### Final deliverables

- [ ] Working application (backend + frontend) runnable via `docker-compose up`
- [ ] Code repository with all source files, documented and organized per directory structure in README
- [ ] PowerPoint presentation covering: problem, solution concept, architecture, business impact, demo walkthrough, roadmap
- [ ] This PRD
- [ ] Error detection report: run against `Endtestdaten_mit_Fehlern_*`, compare with `Endtestdaten_ohne_Fehler_*`, report recall and precision per error code

---

## 16. Success Metrics

These metrics are measurable against the provided test datasets during the hackathon.

| Metric | Target | Measurement |
|---|---|---|
| Column mapping accuracy | ≥ 90% of columns mapped correctly (matching clean test set) | Compare mapped column assignments against ground truth |
| Auto-commit rate | ≥ 75% of mappings reach confidence ≥ 0.85 without human intervention | Count auto-committed vs queued corrections |
| Error detection recall | ≥ 85% of injected errors in `mit_Fehlern` set detected and flagged | Compare flagged rows against known error list |
| Error detection precision | ≤ 15% false positive rate (clean rows incorrectly flagged) | Run validation against `ohne_Fehler` set |
| Import throughput | 1,000-row CSV processed in < 30 seconds end-to-end | Timed run |
| Dashboard load time | Overview panel loads in < 2 seconds | Browser DevTools |
| Rule cache hit rate | Second import of same source: 0 LLM calls | Pipeline log inspection |
| On-premises compliance | Zero patient data values in LLM API request logs | Log audit |

---

## 17. Open Questions & Risks

### Open Questions

| ID | Question | Owner | Impact if unresolved |
|---|---|---|---|
| OQ-01 | Does `IID-SID-ITEM.csv` contain a complete SAP→IID mapping for Data-2, or only IID→item metadata? | Lewis Koua | If incomplete, SAP column mapping requires full LLM resolution with no lookup fallback |
| OQ-02 | Is the `coPatientId` column in `tbCaseData` a string or integer in practice? The schema shows `datetime`, which appears to be a typo in the original DDL. | Andreas Scherzinger | Type mismatch causes FK failures on device table joins |
| OQ-03 | For multi-clinic imports, does `facility_id` come from a config file, a folder name convention, or a field in the source data? | Lewis Koua | Cannot implement cross-clinic scoping without a reliable source of facility identity |
| OQ-04 | Should nursing free text be stored and indexed for search, or stored as an opaque blob? | Dr. Madlen Fiebig | Affects storage design and whether a full-text index is needed |
| OQ-05 | What is the expected behavior when a source file contains columns that have no plausible match in the target schema? (Discard silently? Flag? Create a staging overflow table?) | Andreas Scherzinger | Affects how unmappable columns are handled |

### Risks

| ID | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| R-01 | LLM mapping accuracy is insufficient for SAP-coded headers (highly domain-specific, opaque codes) | Medium | High | Build a SAP→IID lookup dictionary from `IID-SID-ITEM.csv` first; use LLM only for codes not in the lookup |
| R-02 | Ollama local model accuracy is significantly lower than Claude API for ambiguous column names | Medium | Medium | Test both on the same column set before submission; document accuracy delta; recommend Claude API for first-time source onboarding |
| R-03 | The pivot for Data-1 produces more columns than `tbImportAcData` has available slots | Low | High | Pre-check: count unique SID codes in Data-1 against available coE*I* columns in schema |
| R-04 | The `*_ref_low` / `*_ref_high` columns in the lab CSV are empty for most rows | Medium | Low | IQR fallback handles this case; no blocking risk |
| R-05 | Dashboard performance degrades with 100,000+ quality events in the anomaly log | Low | Medium | Paginate anomaly table; add indexed `quality_event` table with timestamp and error_code columns |
| R-06 | GDPR compliance concern if Anthropic retains API request logs containing column names that could be considered PHI (e.g. a column named with a patient name) | Low | High | Scrub column names before LLM call: if a column name matches a known PII pattern (e.g. contains "name", "birth", "ssn"), replace with a generic label before sending |

---

*ePA-CC GmbH · Bernhard May Str. 58, Haus J · 65203 Wiesbaden, Germany · www.epa-cc.de*  
*Document status: Living document — update as design decisions are made during hackathon*