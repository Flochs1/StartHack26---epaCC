# epaCC - Smart Health Data Mapping

## Problem Statement

Healthcare institutions (1,400+ facilities, 630,000+ users) generate massive volumes of clinical data daily from heterogeneous systems: hospital information systems, lab software, Excel exports, sensor devices, and free-text nursing reports. Every clinic uses different column names, ID formats, date formats, and data conventions. Current harmonization is manual, error-prone, and unscalable.

**Goal:** Build an intelligent application that automatically maps, cleans, and harmonizes healthcare data from any source format into a unified SQL target schema — with a dashboard for monitoring quality and correcting errors.

## Architecture

- **Backend:** FastAPI (Python)
- **Frontend:** Next.js
- **Database:** SQLite (portable, offline-capable, no server needed)
- **LLM Integration:** Claude API for intelligent column name mapping (column names/metadata only — raw patient data stays local)

## Target Schema

The unified target is defined in `DB/CreateImportTables_sqlite.sql` with 8 tables:

| Table | Purpose | Key Fields |
|-------|---------|------------|
| `tbCaseData` | Patient demographics/case info | coE2I222 (case#), coPatientId, coGender, coAgeYears |
| `tbImportAcData` | Nursing assessments (200+ coded items) | coCaseId, coE0I* (base), coE2I* (extended) |
| `tbImportLabsData` | Lab results (15 analytes + flags + ref ranges) | coCaseId, coSodium_mmol_L, coCrp_mg_L, etc. |
| `tbImportIcd10Data` | ICD-10 diagnoses + OPS procedures | coCaseId, coPrimary_icd10_code, coOps_codes |
| `tbImportDeviceMotionData` | Hourly motion/fall sensor aggregates | coPatient_id, coMovement_index_0_100, coFall_event_0_1 |
| `tbImportDevice1HzMotionData` | Raw 1Hz accelerometer + mattress pressure | coPatient_id, coAccel_*, coPressure_zone* |
| `tbImportMedicationInpatientData` | Medication orders, changes, administrations | coPatient_id, coRecord_type (ORDER/CHANGE/ADMIN) |
| `tbImportNursingDailyReportsData` | Free-text nursing daily reports | coCaseId, coNursing_note_free_text |

## Data Sources & Formats

### epaAC Assessment Data (the core mapping challenge)
Five different export formats for the SAME assessment data:

| File | Delimiter | Header Style | Challenge |
|------|-----------|-------------|-----------|
| epaAC-Data-1.csv | `;` | German: FallID, PID, SID, SID_value | Pivoted SID-based rows |
| epaAC-Data-2.csv | `;` | SAP-style: EPA0001, PATFAL, MANDT | SAP export with hundreds of coded columns |
| epaAC-Data-3.csv | `;` | IID-coded: E2_I_226, E0_I_001 | Two-row header (German + IID codes), maps directly to DB |
| epaAC-Data-5.csv | `;` | Base64-encoded headers | Must decode column headers before mapping |

### Synthetic Clinical Data (comma-delimited CSVs)
- `synth_labs_1000_cases.csv` — 1,005 lab records
- `synthetic_cases_icd10_ops.csv` — 50 ICD-10/OPS cases
- `synthetic_device_motion_fall_data.csv` — 24,000 hourly motion records
- `synthetic_device_raw_1hz_motion_fall.csv` — 108,000 raw sensor records
- `synthetic_medication_raw_inpatient.csv` — 14,553 medication records
- `synthetic_nursing_daily_reports_en.csv` — 181 nursing reports

### Multi-Clinic Split Data
Same data split across 4 clinics with different patient/case ID schemes in `split_data_pat_case_altered/`.

## Data Quality Rules

### Mandatory Fields
- `case_id` and `patient_id` must be present — rows without them are dropped

### case_id Normalization
Can appear as `CASE-0135`, `0135`, or `135` — all must normalize to integer `135`

### Null Value Detection
These strings are treated as NULL: `NULL`, `Missing`, `unknow`, `NaN`, `N/A`, whitespace-only

### Error Types to Detect (from "mit Fehlern" test dataset)

| Category | Examples |
|----------|---------|
| Inconsistent column names | `CaseID` vs `case_id`, `PID` vs `patient_id`, `Na` vs `sodium_mmol_L` |
| Inconsistent date formats | `2025-06-12`, `08-Jul-2025`, `29.10.2025`, `20260119`, `Mar 02 2025`, `16_01_2026` |
| Invalid dates | `15-13-2024` (month 13), `00/00/0000` |
| Invalid flags | `LL`, `HH`, `unknown` (valid: `L`, `H`, empty) |
| Corrupted numerics | `1.12ß`, `11.42ä`, `5@`, `0#` (non-numeric chars embedded) |
| Negative lab values | `-3.0`, `-0.01` (biologically impossible) |
| Missing mandatory fields | Empty `patient_id`, empty `case_id` |
| Inconsistent ID formats | `patientnr0095` vs `PAT-7177` vs `PAT_0056` vs `pat-00078` |
| Unrealistic values | `length_of_stay = 999`, date `23.12.2099` |
| Duplicate flags with tabs | `LL\t` trailing whitespace/tab in flag fields |

## LLM Usage Policy

- **ALLOWED to send to LLM:** Column names, schema metadata, data type info, sample format patterns (e.g. "the column contains values like CASE-0135, 0135, 135"), error descriptions
- **NEVER send to LLM:** Actual patient data values, patient IDs, clinical measurements, free-text nursing notes, any PII

## Key Directories

```
DB/                          — SQLite database + schema + loaders
  epacc.db                   — The database (21MB)
  CreateImportTables_sqlite.sql — SQLite schema
  CreateImportTables.sql     — Original SQL Server schema (reference)
  load_data.py               — CSV loader for synthetic data
  load_epaac_data.py         — CSV loader for epaAC-Data-3

Endtestdaten_ohne_Fehler_*   — Clean data (ground truth)
Endtestdaten_mit_Fehlern_*   — Same data with injected errors (test set)
```

## Judging Criteria

| Criterion | Weight |
|-----------|--------|
| Viability / business applicability | 25% |
| Complexity & technical sophistication | 20% |
| Feasibility & maturity level | 20% |
| Creativity & innovation | 15% |
| Design & usability | 10% |
| Presentation quality | 10% |

## Expected Deliverables

1. Interactive dashboard showing: data origin/structure, quality/completeness, anomalies, alerts, manual correction UI
2. Automated data mapping pipeline that adapts to unknown column naming styles
3. Code repository with all sources
4. PowerPoint presentation with solution concept + business impact
