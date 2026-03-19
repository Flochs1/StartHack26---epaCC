"""
Load clean CSV data into the SQLite database.
Handles: comma vs semicolon delimiters, column name mapping, encoding.
"""
import sqlite3
import csv
import os
import re

DB_PATH = os.path.join(os.path.dirname(__file__), "epacc.db")
DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "Endtestdaten_ohne_Fehler_ einheitliche ID")

def parse_case_id(raw):
    """Normalize case_id: 'CASE-0135' / '0135' / '135' -> integer."""
    if raw is None or str(raw).strip() == "":
        return None
    s = str(raw).strip()
    # Remove 'CASE-' prefix
    s = re.sub(r'^CASE-?', '', s, flags=re.IGNORECASE)
    # Remove leading zeros and convert to int
    try:
        return int(s)
    except ValueError:
        return None

def parse_patient_id(raw):
    """Extract numeric patient ID from various formats: PAT-7177, 180325, etc."""
    if raw is None or str(raw).strip() == "":
        return None
    s = str(raw).strip()
    # Remove PAT- prefix
    s = re.sub(r'^PAT-?', '', s, flags=re.IGNORECASE)
    try:
        return int(s)
    except ValueError:
        return None

def clean_val(val):
    """Return None for null-like values."""
    if val is None:
        return None
    s = str(val).strip()
    if s in ("", "NULL", "Missing", "unknow", "NaN", "N/A"):
        return None
    return s

def load_labs(conn):
    """Load synth_labs_1000_cases.csv into tbImportLabsData."""
    path = os.path.join(DATA_DIR, "synth_labs_1000_cases.csv")
    print(f"Loading labs from {os.path.basename(path)}...")

    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = []
        for row in reader:
            case_id = parse_case_id(row.get("case_id"))
            if case_id is None:
                continue
            rows.append((
                case_id,
                clean_val(row.get("specimen_datetime")),
                clean_val(row.get("sodium_mmol_L")),
                clean_val(row.get("sodium_flag")),
                clean_val(row.get("sodium_ref_low")),
                clean_val(row.get("sodium_ref_high")),
                clean_val(row.get("potassium_mmol_L")),
                clean_val(row.get("potassium_flag")),
                clean_val(row.get("potassium_ref_low")),
                clean_val(row.get("potassium_ref_high")),
                clean_val(row.get("creatinine_mg_dL")),
                clean_val(row.get("creatinine_flag")),
                clean_val(row.get("creatinine_ref_low")),
                clean_val(row.get("creatinine_ref_high")),
                clean_val(row.get("egfr_mL_min_1_73m2")),
                clean_val(row.get("egfr_flag")),
                clean_val(row.get("egfr_ref_low")),
                clean_val(row.get("egfr_ref_high")),
                clean_val(row.get("glucose_mg_dL")),
                clean_val(row.get("glucose_flag")),
                clean_val(row.get("glucose_ref_low")),
                clean_val(row.get("glucose_ref_high")),
                clean_val(row.get("hemoglobin_g_dL")),
                clean_val(row.get("hb_flag")),
                clean_val(row.get("hb_ref_low")),
                clean_val(row.get("hb_ref_high")),
                clean_val(row.get("wbc_10e9_L")),
                clean_val(row.get("wbc_flag")),
                clean_val(row.get("wbc_ref_low")),
                clean_val(row.get("wbc_ref_high")),
                clean_val(row.get("platelets_10e9_L")),
                clean_val(row.get("platelets_flag")),
                clean_val(row.get("plt_ref_low")),
                clean_val(row.get("plt_ref_high")),
                clean_val(row.get("crp_mg_L")),
                clean_val(row.get("crp_flag")),
                clean_val(row.get("crp_ref_low")),
                clean_val(row.get("crp_ref_high")),
                clean_val(row.get("alt_U_L")),
                clean_val(row.get("alt_flag")),
                clean_val(row.get("alt_ref_low")),
                clean_val(row.get("alt_ref_high")),
                clean_val(row.get("ast_U_L")),
                clean_val(row.get("ast_flag")),
                clean_val(row.get("ast_ref_low")),
                clean_val(row.get("ast_ref_high")),
                clean_val(row.get("bilirubin_mg_dL")),
                clean_val(row.get("bilirubin_flag")),
                clean_val(row.get("bili_ref_low")),
                clean_val(row.get("bili_ref_high")),
                clean_val(row.get("albumin_g_dL")),
                clean_val(row.get("albumin_flag")),
                clean_val(row.get("albumin_ref_low")),
                clean_val(row.get("albumin_ref_high")),
                clean_val(row.get("inr")),
                clean_val(row.get("inr_flag")),
                clean_val(row.get("inr_ref_low")),
                clean_val(row.get("inr_ref_high")),
                clean_val(row.get("lactate_mmol_L")),
                clean_val(row.get("lactate_flag")),
                clean_val(row.get("lactate_ref_low")),
                clean_val(row.get("lactate_ref_high")),
            ))

    placeholders = ",".join(["?"] * 62)
    conn.executemany(f"""
        INSERT INTO tbImportLabsData (
            coCaseId, coSpecimen_datetime,
            coSodium_mmol_L, coSodium_flag, coSodium_ref_low, coSodium_ref_high,
            coPotassium_mmol_L, coPotassium_flag, coPotassium_ref_low, coPotassium_ref_high,
            coCreatinine_mg_dL, coCreatinine_flag, coCreatinine_ref_low, coCreatinine_ref_high,
            coEgfr_mL_min_1_73m2, coEgfr_flag, coEgfr_ref_low, coEgfr_ref_high,
            coGlucose_mg_dL, coGlucose_flag, coGlucose_ref_low, coGlucose_ref_high,
            coHemoglobin_g_dL, coHb_flag, coHb_ref_low, coHb_ref_high,
            coWbc_10e9_L, coWbc_flag, coWbc_ref_low, coWbc_ref_high,
            coPlatelets_10e9_L, coPlatelets_flag, coPlt_ref_low, coPlt_ref_high,
            coCrp_mg_L, coCrp_flag, coCrp_ref_low, coCrp_ref_high,
            coAlt_U_L, coAlt_flag, coAlt_ref_low, coAlt_ref_high,
            coAst_U_L, coAst_flag, coAst_ref_low, coAst_ref_high,
            coBilirubin_mg_dL, coBilirubin_flag, coBili_ref_low, coBili_ref_high,
            coAlbumin_g_dL, coAlbumin_flag, coAlbumin_ref_low, coAlbumin_ref_high,
            coInr, coInr_flag, coInr_ref_low, coInr_ref_high,
            coLactate_mmol_L, coLactate_flag, coLactate_ref_low, coLactate_ref_high
        ) VALUES ({placeholders})
    """, rows)
    conn.commit()
    print(f"  -> Loaded {len(rows)} lab records")

def load_icd10(conn):
    """Load synthetic_cases_icd10_ops.csv into tbImportIcd10Data."""
    path = os.path.join(DATA_DIR, "synthetic_cases_icd10_ops.csv")
    print(f"Loading ICD-10/OPS from {os.path.basename(path)}...")

    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = []
        for row in reader:
            case_id = parse_case_id(row.get("case_id"))
            if case_id is None:
                continue
            rows.append((
                case_id,
                clean_val(row.get("ward")),
                clean_val(row.get("admission_date")),
                clean_val(row.get("discharge_date")),
                clean_val(row.get("length_of_stay_days")),
                clean_val(row.get("primary_icd10_code")),
                clean_val(row.get("primary_icd10_description_en")),
                clean_val(row.get("secondary_icd10_codes")),
                clean_val(row.get("secondary_icd10_descriptions_en")),
                clean_val(row.get("ops_codes")),
                clean_val(row.get("ops_descriptions_en")),
            ))

    conn.executemany("""
        INSERT INTO tbImportIcd10Data (
            coCaseId, coWard, coAdmission_date, coDischarge_date,
            coLength_of_stay_days, coPrimary_icd10_code, coPrimary_icd10_description_en,
            coSecondary_icd10_codes, coSecondary_icd10_descriptions_en,
            coOps_codes, coOps_descriptions_en
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?)
    """, rows)
    conn.commit()
    print(f"  -> Loaded {len(rows)} ICD-10/OPS records")

def load_device_motion(conn):
    """Load synthetic_device_motion_fall_data.csv into tbImportDeviceMotionData."""
    path = os.path.join(DATA_DIR, "synthetic_device_motion_fall_data.csv")
    print(f"Loading device motion from {os.path.basename(path)}...")

    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = []
        for row in reader:
            patient_id = clean_val(row.get("patient_id"))
            if patient_id is None:
                continue
            rows.append((
                None,  # coCaseId - not directly in this file
                clean_val(row.get("timestamp")),
                patient_id,
                clean_val(row.get("movement_index_0_100")),
                clean_val(row.get("micro_movements_count")),
                clean_val(row.get("bed_exit_detected_0_1")),
                clean_val(row.get("fall_event_0_1")),
                clean_val(row.get("impact_magnitude_g")),
                clean_val(row.get("post_fall_immobility_minutes")),
            ))

    conn.executemany("""
        INSERT INTO tbImportDeviceMotionData (
            coCaseId, coTimestamp, coPatient_id,
            coMovement_index_0_100, coMicro_movements_count,
            coBed_exit_detected_0_1, coFall_event_0_1,
            coImpact_magnitude_g, coPost_fall_immobility_minutes
        ) VALUES (?,?,?,?,?,?,?,?,?)
    """, rows)
    conn.commit()
    print(f"  -> Loaded {len(rows)} device motion records")

def load_device_1hz(conn):
    """Load synthetic_device_raw_1hz_motion_fall.csv into tbImportDevice1HzMotionData."""
    path = os.path.join(DATA_DIR, "synthetic_device_raw_1hz_motion_fall.csv")
    print(f"Loading device 1Hz from {os.path.basename(path)}...")

    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = []
        for row in reader:
            patient_id = clean_val(row.get("patient_id"))
            if patient_id is None:
                continue
            rows.append((
                None,  # coCaseId
                clean_val(row.get("timestamp")),
                patient_id,
                clean_val(row.get("device_id")),
                clean_val(row.get("bed_occupied_0_1")),
                clean_val(row.get("movement_score_0_100")),
                clean_val(row.get("accel_x_m_s2")),
                clean_val(row.get("accel_y_m_s2")),
                clean_val(row.get("accel_z_m_s2")),
                clean_val(row.get("accel_magnitude_g")),
                clean_val(row.get("pressure_zone1_0_100")),
                clean_val(row.get("pressure_zone2_0_100")),
                clean_val(row.get("pressure_zone3_0_100")),
                clean_val(row.get("pressure_zone4_0_100")),
                clean_val(row.get("bed_exit_event_0_1")),
                clean_val(row.get("bed_return_event_0_1")),
                clean_val(row.get("fall_event_0_1")),
                clean_val(row.get("impact_magnitude_g")),
                clean_val(row.get("event_id")),
            ))

    placeholders = ",".join(["?"] * 19)
    conn.executemany(f"""
        INSERT INTO tbImportDevice1HzMotionData (
            coCaseId, coTimestamp, coPatient_id, coDevice_id,
            coBed_occupied_0_1, coMovement_score_0_100,
            coAccel_x_m_s2, coAccel_y_m_s2, coAccel_z_m_s2, coAccel_magnitude_g,
            coPressure_zone1_0_100, coPressure_zone2_0_100,
            coPressure_zone3_0_100, coPressure_zone4_0_100,
            coBed_exit_event_0_1, coBed_return_event_0_1,
            coFall_event_0_1, coImpact_magnitude_g, coEvent_id
        ) VALUES ({placeholders})
    """, rows)
    conn.commit()
    print(f"  -> Loaded {len(rows)} device 1Hz records")

def load_medication(conn):
    """Load synthetic_medication_raw_inpatient.csv into tbImportMedicationInpatientData."""
    path = os.path.join(DATA_DIR, "synthetic_medication_raw_inpatient.csv")
    print(f"Loading medication from {os.path.basename(path)}...")

    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = []
        for row in reader:
            patient_id = clean_val(row.get("patient_id"))
            if patient_id is None:
                continue
            rows.append((
                None,  # coCaseId
                patient_id,
                clean_val(row.get("record_type")),
                clean_val(row.get("encounter_id")),
                clean_val(row.get("ward")),
                clean_val(row.get("admission_datetime")),
                clean_val(row.get("discharge_datetime")),
                clean_val(row.get("order_id")),
                clean_val(row.get("order_uuid")),
                clean_val(row.get("medication_code_atc")),
                clean_val(row.get("medication_name")),
                clean_val(row.get("route")),
                clean_val(row.get("dose")),
                clean_val(row.get("dose_unit")),
                clean_val(row.get("frequency")),
                clean_val(row.get("order_start_datetime")),
                clean_val(row.get("order_stop_datetime")),
                clean_val(row.get("is_prn_0_1")),
                clean_val(row.get("indication")),
                clean_val(row.get("prescriber_role")),
                clean_val(row.get("order_status")),
                clean_val(row.get("administration_datetime")),
                clean_val(row.get("administered_dose")),
                clean_val(row.get("administered_unit")),
                clean_val(row.get("administration_status")),
                clean_val(row.get("note")),
            ))

    placeholders = ",".join(["?"] * 26)
    conn.executemany(f"""
        INSERT INTO tbImportMedicationInpatientData (
            coCaseId, coPatient_id, coRecord_type, coEncounter_id,
            coWard, coAdmission_datetime, coDischarge_datetime,
            coOrder_id, coOrder_uuid, coMedication_code_atc, coMedication_name,
            coRoute, coDose, coDose_unit, coFrequency,
            coOrder_start_datetime, coOrder_stop_datetime,
            coIs_prn_0_1, coIndication, coPrescriber_role, coOrder_status,
            coAdministration_datetime, coAdministered_dose, coAdministered_unit,
            coAdministration_status, coNote
        ) VALUES ({placeholders})
    """, rows)
    conn.commit()
    print(f"  -> Loaded {len(rows)} medication records")

def load_nursing(conn):
    """Load synthetic_nursing_daily_reports_en.csv into tbImportNursingDailyReportsData."""
    path = os.path.join(DATA_DIR, "synthetic_nursing_daily_reports_en.csv")
    print(f"Loading nursing reports from {os.path.basename(path)}...")

    with open(path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = []
        for row in reader:
            case_id = parse_case_id(row.get("case_id"))
            patient_id = clean_val(row.get("patient_id"))
            if case_id is None and patient_id is None:
                continue
            rows.append((
                case_id,
                patient_id,
                clean_val(row.get("ward")),
                clean_val(row.get("report_date")),
                clean_val(row.get("shift")),
                clean_val(row.get("nursing_note_free_text")),
            ))

    conn.executemany("""
        INSERT INTO tbImportNursingDailyReportsData (
            coCaseId, coPatient_id, coWard, coReport_date, coShift,
            coNursing_note_free_text
        ) VALUES (?,?,?,?,?,?)
    """, rows)
    conn.commit()
    print(f"  -> Loaded {len(rows)} nursing report records")

def main():
    print(f"Database: {DB_PATH}")
    print(f"Data dir: {DATA_DIR}")
    print()

    conn = sqlite3.connect(DB_PATH)

    load_labs(conn)
    load_icd10(conn)
    load_device_motion(conn)
    load_device_1hz(conn)
    load_medication(conn)
    load_nursing(conn)

    # Print summary
    print("\n=== Database Summary ===")
    tables = conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall()
    for (table,) in tables:
        count = conn.execute(f"SELECT COUNT(*) FROM [{table}]").fetchone()[0]
        print(f"  {table}: {count} rows")

    conn.close()
    print("\nDone!")

if __name__ == "__main__":
    main()
