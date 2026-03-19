-- ============================================================
-- epaCC Healthcare Data - SQLite Schema
-- Converted from SQL Server (CreateImportTables.sql)
-- ============================================================

-- Drop tables if they exist (for re-runs)
DROP TABLE IF EXISTS tbCaseData;
DROP TABLE IF EXISTS tbImportAcData;
DROP TABLE IF EXISTS tbImportLabsData;
DROP TABLE IF EXISTS tbImportIcd10Data;
DROP TABLE IF EXISTS tbImportDeviceMotionData;
DROP TABLE IF EXISTS tbImportDevice1HzMotionData;
DROP TABLE IF EXISTS tbImportMedicationInpatientData;
DROP TABLE IF EXISTS tbImportNursingDailyReportsData;

-- ============================================================
-- 1. tbCaseData - Patient demographics and case information
-- ============================================================
CREATE TABLE tbCaseData (
    coId                INTEGER PRIMARY KEY AUTOINCREMENT,
    coE2I222            INTEGER,        -- Case number (FallNr)
    coPatientId         INTEGER,        -- Patient ID
    coE2I223            TEXT,           -- Admission date
    coE2I228            TEXT,           -- Discharge date
    coLastname          TEXT,
    coFirstname         TEXT,
    coGender            TEXT,
    coDateOfBirth       TEXT,
    coAgeYears          INTEGER,
    coTypeOfStay        TEXT,
    coIcd               TEXT,
    coDrgName           TEXT,
    coRecliningType     TEXT,
    coState             TEXT
);

-- ============================================================
-- 2. tbImportAcData - epaAC Assessment Data (200+ coded fields)
--    E0I* = base assessment items, E2I* = extended items
-- ============================================================
CREATE TABLE tbImportAcData (
    coId                INTEGER PRIMARY KEY AUTOINCREMENT,
    coCaseId            INTEGER,

    -- E0I base assessment fields
    coE0I001            INTEGER,    -- Assessment type
    coE0I002            INTEGER,    -- Care form before admission
    coE0I003            INTEGER,    -- Foreign language
    coE0I004            INTEGER,    -- Unintentional weight loss
    coE0I005            REAL,       -- BMI
    coE0I007            INTEGER,
    coE0I008            INTEGER,    -- Known diabetes mellitus
    coE0I009            INTEGER,    -- Mobility aids
    coE0I010            INTEGER,
    coE0I011            INTEGER,    -- Nutrition aids
    coE0I012            INTEGER,    -- Hearing aids
    coE0I013            INTEGER,    -- Vision aids
    coE0I014            INTEGER,    -- Body weight
    coE0I015            INTEGER,    -- Body height
    coE0I021            INTEGER,    -- Age
    coE0I043            INTEGER,    -- Braden scale score
    coE0I070            INTEGER,
    coE0I074            INTEGER,    -- Food amount before admission
    coE0I075            INTEGER,    -- SPI (risk score)
    coE0I076            INTEGER,    -- Braden scale category
    coE0I077            INTEGER,
    coE0I078            INTEGER,
    coE0I079            INTEGER,    -- Long-term ventilation
    coE0I081            INTEGER,    -- Pneumonia risk
    coE0I082            INTEGER,    -- NRS malnutrition risk
    coE0I083            INTEGER,    -- Post-discharge care risk
    coE0I0116           INTEGER,
    coE0I0122           INTEGER,
    coE0I0134           INTEGER,
    coE0I0141           INTEGER,    -- Care level
    coE0I0150           INTEGER,    -- Neurocognitive assessment
    coE0I0163           INTEGER,    -- Prostheses/Ortheses
    coE0I0168           INTEGER,    -- Personal care aids
    coE0I0173           INTEGER,    -- Dressing aids
    coE0I0178           INTEGER,    -- Excretion aids
    coE0I0190           INTEGER,    -- Speaking aids
    coE0I0241           INTEGER,    -- NRS score
    coE0I0262           INTEGER,    -- Decubitus risk expert
    coE0I0266           INTEGER,    -- Decubitus risk further indicators
    coE0I0270           INTEGER,
    coE0I0276           INTEGER,
    coE0I0004           TEXT,       -- Free text
    coE0I0071           INTEGER,    -- Foreign language caregiver
    coE0I0077           INTEGER,
    coE0I0081           INTEGER,    -- BMI percentile

    -- E2I extended assessment fields
    coE2I001            INTEGER,    -- Position change in lying
    coE2I002            INTEGER,
    coE2I003            INTEGER,    -- Sitting position
    coE2I004            INTEGER,    -- Transfer
    coE2I005            INTEGER,    -- Locomotion
    coE2I006            INTEGER,
    coE2I007            INTEGER,
    coE2I008            INTEGER,    -- Fatigue
    coE2I009            INTEGER,    -- Upper body care
    coE2I010            INTEGER,    -- Lower body care
    coE2I011            INTEGER,    -- Oral status
    coE2I012            INTEGER,    -- Dressing upper body
    coE2I013            INTEGER,    -- Eating
    coE2I014            INTEGER,    -- Food amount (oral)
    coE2I015            INTEGER,    -- Drinking
    coE2I017            INTEGER,    -- Drinking amount
    coE2I018            INTEGER,
    coE2I019            INTEGER,
    coE2I020            INTEGER,
    coE2I021            INTEGER,
    coE2I022            INTEGER,    -- Nausea
    coE2I023            INTEGER,
    coE2I024            INTEGER,    -- Urination perform
    coE2I025            INTEGER,    -- Urination control
    coE2I026            INTEGER,    -- Stool perform
    coE2I027            INTEGER,    -- Stool control
    coE2I028            INTEGER,
    coE2I029            INTEGER,    -- Urinary drainage
    coE2I030            INTEGER,
    coE2I031            INTEGER,    -- Skin moisture
    coE2I032            INTEGER,    -- Consciousness/Vigilance
    coE2I033            INTEGER,    -- Orientation
    coE2I034            INTEGER,
    coE2I035            INTEGER,
    coE2I036            INTEGER,
    coE2I037            INTEGER,
    coE2I038            INTEGER,
    coE2I039            INTEGER,
    coE2I040            INTEGER,
    coE2I041            INTEGER,    -- Sleep
    coE2I042            INTEGER,    -- Sleep-wake rhythm
    coE2I043            INTEGER,    -- Breathing impaired
    coE2I044            INTEGER,    -- Chronic respiratory disease
    coE2I045            INTEGER,    -- Ventilation > 24h
    coE2I046            INTEGER,
    coE2I047            INTEGER,
    coE2I048            INTEGER,    -- Sensory perception
    coE2I049            INTEGER,
    coE2I050            INTEGER,    -- Chronic pain
    coE2I051            INTEGER,
    coE2I052            INTEGER,    -- Wounds/pathological skin changes
    coE2I053            INTEGER,
    coE2I054            INTEGER,    -- Everyday competence
    coE2I055            INTEGER,    -- Artificial nutrition
    coE2I056            INTEGER,
    coE2I057            INTEGER,    -- Swallowing disorders
    coE2I058            INTEGER,    -- Tube feeding
    coE2I059            INTEGER,    -- Fluid ratio
    coE2I060            INTEGER,    -- Energy/nutrient needs
    coE2I061            INTEGER,
    coE2I062            INTEGER,
    coE2I063            INTEGER,    -- Communication
    coE2I064            INTEGER,    -- Self-initiated activities
    coE2I065            INTEGER,    -- Challenging behavior
    coE2I066            INTEGER,    -- Pain intensity
    coE2I067            INTEGER,    -- Fluid supplementation
    coE2I068            INTEGER,    -- Tracheostoma
    coE2I069            INTEGER,    -- Attention
    coE2I070            INTEGER,    -- Sadness
    coE2I071            INTEGER,    -- Anxiety
    coE2I072            INTEGER,
    coE2I073            INTEGER,    -- Dressing lower body
    coE2I074            INTEGER,
    coE2I075            INTEGER,    -- Stair climbing
    coE2I076            INTEGER,    -- Self-care capability
    coE2I077            INTEGER,    -- Household management
    coE2I078            INTEGER,    -- Outside activities
    coE2I079            INTEGER,    -- Coping ability
    coE2I080            INTEGER,    -- Memory
    coE2I081            INTEGER,    -- Decision making
    coE2I082            INTEGER,    -- Information processing
    coE2I083            INTEGER,    -- Leisure activities
    coE2I084            INTEGER,
    coE2I085            INTEGER,
    coE2I086            INTEGER,
    coE2I087            INTEGER,    -- Foot status
    coE2I088            INTEGER,    -- Depression assessment
    coE2I089            TEXT,       -- Free text movement
    coE2I090            TEXT,       -- Free text personal care
    coE2I091            TEXT,       -- Free text decubitus/wounds
    coE2I092            TEXT,       -- Free text excretion
    coE2I093            TEXT,       -- Free text cognition
    coE2I095            INTEGER,    -- Continence profile
    coE2I094            TEXT,       -- Free text nutrition
    coE2I096            TEXT,       -- Free text communication
    coE2I097            TEXT,       -- Free text sleep
    coE2I098            TEXT,       -- Free text body functions
    coE2I099            TEXT,       -- Free text decubitus
    coE2I100            TEXT,       -- Free text risk
    coE2I101            TEXT,       -- Free text pneumonia
    coE2I102            INTEGER,
    coE2I103            INTEGER,
    coE2I104            INTEGER,
    coE2I105            INTEGER,
    coE2I106            INTEGER,
    coE2I107            INTEGER,
    coE2I108            INTEGER,
    coE2I109            INTEGER,
    coE2I110            INTEGER,
    coE2I111            INTEGER,
    coE2I112            INTEGER,
    coE2I113            INTEGER,
    coE2I114            INTEGER,
    coE2I115            INTEGER,
    coE2I116            INTEGER,
    coE2I117            INTEGER,
    coE2I118            INTEGER,
    coE2I119            INTEGER,
    coE2I121            INTEGER,
    coE2I122            INTEGER,
    coE2I123            INTEGER,
    coE2I124            INTEGER,
    coE2I125            INTEGER,
    coE2I126            INTEGER,
    coE2I127            INTEGER,
    coE2I128            INTEGER,
    coE2I129            INTEGER,
    coE2I130            INTEGER,
    coE2I131            INTEGER,
    coE2I132            INTEGER,
    coE2I133            INTEGER,
    coE2I134            INTEGER,
    coE2I135            INTEGER,
    coE2I136            INTEGER,    -- Stool changes
    coE2I137            INTEGER,
    coE2I138            INTEGER,
    coE2I139            INTEGER,
    coE2I140            INTEGER,
    coE2I141            INTEGER,
    coE2I142            INTEGER,
    coE2I143            INTEGER,
    coE2I144            INTEGER,
    coE2I145            INTEGER,
    coE2I146            INTEGER,
    coE2I147            INTEGER,
    coE2I148            INTEGER,
    coE2I150            INTEGER,
    coE2I151            INTEGER,
    coE2I152            INTEGER,
    coE2I154            INTEGER,
    coE2I155            INTEGER,
    coE2I156            INTEGER,
    coE2I157            INTEGER,
    coE2I158            INTEGER,
    coE2I159            INTEGER,
    coE2I160            INTEGER,
    coE2I161            INTEGER,
    coE2I162            INTEGER,
    coE2I163            INTEGER,    -- Fall history
    coE2I164            INTEGER,    -- Current fall event
    coE2I165            INTEGER,    -- Fall risk
    coE2I166            INTEGER,    -- Decubitus location
    coE2I167            INTEGER,    -- Position change lying
    coE2I168            INTEGER,    -- Sitting position
    coE2I169            INTEGER,    -- Transfer
    coE2I170            INTEGER,
    coE2I171            INTEGER,    -- Care level requested
    coE2I172            INTEGER,    -- Fluid ratio
    coE2I173            INTEGER,    -- BMI influencing factors
    coE2I178            INTEGER,
    coE2I179            INTEGER,
    coE2I217            INTEGER,
    coE2I218            INTEGER,
    coE2I220            INTEGER,    -- Decubitus risk expert
    coE2I221            INTEGER,
    coE2I222            INTEGER,    -- Case number (FallNr)
    coE2I223            TEXT,       -- Admission date
    coE2I224            INTEGER,    -- Admission time
    coE2I225            TEXT NOT NULL, -- Assessment date
    coE2I226            INTEGER,    -- Assessment ID per case
    coE2I227            INTEGER,    -- Assessment time
    coE2I228            TEXT,       -- Discharge date
    coE2I229            INTEGER,    -- Discharge time
    coE2I230            TEXT,       -- Department
    coE2I231            TEXT,       -- Instrument version
    coE2I232            TEXT,       -- Ward

    -- E2I2xxx extended fields
    coE2I2000           INTEGER,
    coE2I2013           INTEGER,
    coE2I2022           INTEGER,
    coE2I2029           INTEGER,
    coE2I2033           INTEGER,
    coE2I2092           INTEGER,
    coE2I2099           INTEGER,
    coE2I2126           INTEGER,
    coE2I2134           INTEGER,
    coE2I2148           INTEGER,
    coE2I2154           INTEGER,
    coE2I2157           INTEGER,
    coE2I2165           INTEGER,
    coE2I2170           INTEGER,
    coE2I2175           INTEGER,
    coE2I2180           INTEGER,
    coE2I2188           INTEGER,
    coE2I2191           INTEGER,
    coE2I2195           INTEGER,
    coE2I2199           INTEGER,
    coE2I2203           INTEGER,
    coE2I2207           INTEGER,
    coE2I2211           INTEGER,
    coE2I2216           INTEGER,
    coE2I2222           INTEGER,
    coE2I2256           INTEGER,
    coE2I2267           INTEGER,
    coE2I2279           INTEGER,

    -- Derived/summary fields
    coMaxDekuGrad       INTEGER,    -- Maximum decubitus grade
    coDekubitusWertTotal INTEGER,   -- Decubitus total score
    coLastAssessment    INTEGER,    -- Is last assessment flag
    coE3I0889           TEXT,       -- Case ID alpha (string form)
    coCaseIdAlpha       TEXT        -- Case ID in alphanumeric format
);

-- ============================================================
-- 3. tbImportLabsData - Laboratory Results
-- ============================================================
CREATE TABLE tbImportLabsData (
    coId                    INTEGER PRIMARY KEY AUTOINCREMENT,
    coCaseId                INTEGER,
    coSpecimen_datetime     TEXT,
    coSodium_mmol_L         TEXT,
    coSodium_flag           TEXT,
    coSodium_ref_low        TEXT,
    coSodium_ref_high       TEXT,
    coPotassium_mmol_L      TEXT,
    coPotassium_flag        TEXT,
    coPotassium_ref_low     TEXT,
    coPotassium_ref_high    TEXT,
    coCreatinine_mg_dL      TEXT,
    coCreatinine_flag       TEXT,
    coCreatinine_ref_low    TEXT,
    coCreatinine_ref_high   TEXT,
    coEgfr_mL_min_1_73m2   TEXT,
    coEgfr_flag             TEXT,
    coEgfr_ref_low          TEXT,
    coEgfr_ref_high         TEXT,
    coGlucose_mg_dL         TEXT,
    coGlucose_flag          TEXT,
    coGlucose_ref_low       TEXT,
    coGlucose_ref_high      TEXT,
    coHemoglobin_g_dL       TEXT,
    coHb_flag               TEXT,
    coHb_ref_low            TEXT,
    coHb_ref_high           TEXT,
    coWbc_10e9_L            TEXT,
    coWbc_flag              TEXT,
    coWbc_ref_low           TEXT,
    coWbc_ref_high          TEXT,
    coPlatelets_10e9_L      TEXT,
    coPlatelets_flag        TEXT,
    coPlt_ref_low           TEXT,
    coPlt_ref_high          TEXT,
    coCrp_mg_L              TEXT,
    coCrp_flag              TEXT,
    coCrp_ref_low           TEXT,
    coCrp_ref_high          TEXT,
    coAlt_U_L               TEXT,
    coAlt_flag              TEXT,
    coAlt_ref_low           TEXT,
    coAlt_ref_high          TEXT,
    coAst_U_L               TEXT,
    coAst_flag              TEXT,
    coAst_ref_low           TEXT,
    coAst_ref_high          TEXT,
    coBilirubin_mg_dL       TEXT,
    coBilirubin_flag        TEXT,
    coBili_ref_low          TEXT,
    coBili_ref_high         TEXT,
    coAlbumin_g_dL          TEXT,
    coAlbumin_flag          TEXT,
    coAlbumin_ref_low       TEXT,
    coAlbumin_ref_high      TEXT,
    coInr                   TEXT,
    coInr_flag              TEXT,
    coInr_ref_low           TEXT,
    coInr_ref_high          TEXT,
    coLactate_mmol_L        TEXT,
    coLactate_flag          TEXT,
    coLactate_ref_low       TEXT,
    coLactate_ref_high      TEXT
);

-- ============================================================
-- 4. tbImportIcd10Data - ICD-10 Diagnoses & OPS Procedures
-- ============================================================
CREATE TABLE tbImportIcd10Data (
    coId                                INTEGER PRIMARY KEY AUTOINCREMENT,
    coCaseId                            INTEGER,
    coWard                              TEXT,
    coAdmission_date                    TEXT,
    coDischarge_date                    TEXT,
    coLength_of_stay_days               TEXT,
    coPrimary_icd10_code                TEXT,
    coPrimary_icd10_description_en      TEXT,
    coSecondary_icd10_codes             TEXT,
    coSecondary_icd10_descriptions_en   TEXT,
    coOps_codes                         TEXT,
    coOps_descriptions_en               TEXT
);

-- ============================================================
-- 5. tbImportDeviceMotionData - Hourly Motion/Fall Sensor Data
-- ============================================================
CREATE TABLE tbImportDeviceMotionData (
    coId                            INTEGER PRIMARY KEY AUTOINCREMENT,
    coCaseId                        INTEGER,
    coTimestamp                     TEXT,
    coPatient_id                    TEXT,
    coMovement_index_0_100          TEXT,
    coMicro_movements_count         TEXT,
    coBed_exit_detected_0_1         TEXT,
    coFall_event_0_1                TEXT,
    coImpact_magnitude_g            TEXT,
    coPost_fall_immobility_minutes  TEXT
);

-- ============================================================
-- 6. tbImportDevice1HzMotionData - Raw 1Hz Sensor Data
-- ============================================================
CREATE TABLE tbImportDevice1HzMotionData (
    coId                    INTEGER PRIMARY KEY AUTOINCREMENT,
    coCaseId                INTEGER,
    coTimestamp              TEXT,
    coPatient_id            TEXT,
    coDevice_id             TEXT,
    coBed_occupied_0_1      TEXT,
    coMovement_score_0_100  TEXT,
    coAccel_x_m_s2          TEXT,
    coAccel_y_m_s2          TEXT,
    coAccel_z_m_s2          TEXT,
    coAccel_magnitude_g     TEXT,
    coPressure_zone1_0_100  TEXT,
    coPressure_zone2_0_100  TEXT,
    coPressure_zone3_0_100  TEXT,
    coPressure_zone4_0_100  TEXT,
    coBed_exit_event_0_1    TEXT,
    coBed_return_event_0_1  TEXT,
    coFall_event_0_1        TEXT,
    coImpact_magnitude_g    TEXT,
    coEvent_id              TEXT
);

-- ============================================================
-- 7. tbImportMedicationInpatientData - Medication Orders & Admins
-- ============================================================
CREATE TABLE tbImportMedicationInpatientData (
    coId                    INTEGER PRIMARY KEY AUTOINCREMENT,
    coCaseId                INTEGER,
    coPatient_id            TEXT,
    coRecord_type           TEXT,
    coEncounter_id          TEXT,
    coWard                  TEXT,
    coAdmission_datetime    TEXT,
    coDischarge_datetime    TEXT,
    coOrder_id              TEXT,
    coOrder_uuid            TEXT,
    coMedication_code_atc   TEXT,
    coMedication_name       TEXT,
    coRoute                 TEXT,
    coDose                  TEXT,
    coDose_unit             TEXT,
    coFrequency             TEXT,
    coOrder_start_datetime  TEXT,
    coOrder_stop_datetime   TEXT,
    coIs_prn_0_1            TEXT,
    coIndication            TEXT,
    coPrescriber_role       TEXT,
    coOrder_status          TEXT,
    coAdministration_datetime TEXT,
    coAdministered_dose     TEXT,
    coAdministered_unit     TEXT,
    coAdministration_status TEXT,
    coNote                  TEXT
);

-- ============================================================
-- 8. tbImportNursingDailyReportsData - Nursing Free-Text Reports
-- ============================================================
CREATE TABLE tbImportNursingDailyReportsData (
    coId                        INTEGER PRIMARY KEY AUTOINCREMENT,
    coCaseId                    INTEGER,
    coPatient_id                TEXT,
    coWard                      TEXT,
    coReport_date               TEXT,
    coShift                     TEXT,
    coNursing_note_free_text    TEXT
);

-- ============================================================
-- Indexes for common query patterns
-- ============================================================
CREATE INDEX idx_acdata_caseid ON tbImportAcData(coCaseId);
CREATE INDEX idx_labs_caseid ON tbImportLabsData(coCaseId);
CREATE INDEX idx_icd10_caseid ON tbImportIcd10Data(coCaseId);
CREATE INDEX idx_device_caseid ON tbImportDeviceMotionData(coCaseId);
CREATE INDEX idx_device_patient ON tbImportDeviceMotionData(coPatient_id);
CREATE INDEX idx_device1hz_caseid ON tbImportDevice1HzMotionData(coCaseId);
CREATE INDEX idx_device1hz_patient ON tbImportDevice1HzMotionData(coPatient_id);
CREATE INDEX idx_medication_caseid ON tbImportMedicationInpatientData(coCaseId);
CREATE INDEX idx_medication_patient ON tbImportMedicationInpatientData(coPatient_id);
CREATE INDEX idx_nursing_caseid ON tbImportNursingDailyReportsData(coCaseId);
CREATE INDEX idx_casedata_patient ON tbCaseData(coPatientId);
