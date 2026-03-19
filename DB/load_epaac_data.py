#!/usr/bin/env python3
"""
Load epaAC-Data-3.csv into tbImportAcData table in the epacc.db SQLite database.

The CSV uses semicolons as delimiters, cp1252 encoding, and has a two-row header:
  - Row 1: Human-readable German column names
  - Row 2: IID codes (e.g. E2_I_226) that map to DB column names

Mapping convention: E2_I_226 -> coE2I226 (strip underscores, add "co" prefix)

Special handling:
  - ZWrt_* and ZDat_* columns are skipped (target values/dates)
  - Empty IID columns are skipped
  - intRef columns are skipped
  - Columns with (STRING) suffix only map if the DB column is TEXT type
  - Sub-item columns like E0_I_009 (E0_I_0155) map to the base code only if it exists in DB
  - E2_I_222 (case number) -> coCaseId (numeric) + coCaseIdAlpha (text)
  - E2_I_225 (assessment date) is NOT NULL - rows without it are skipped
  - The parenthesized E3 reference in E2_I_222 (E3_I_0889)(STRING) -> coE3I0889
"""

import csv
import re
import sqlite3
import sys
import os


def iid_to_db_col(iid_code):
    """Convert an IID code like E2_I_226 to DB column name like coE2I226."""
    return 'co' + iid_code.replace('_', '')


def extract_base_iid(raw_iid):
    """
    Extract the base IID code from a potentially complex column name.

    Examples:
      'E2_I_226'                        -> 'E2_I_226'
      'E2_I_222 (E3_I_0889)(STRING)'    -> 'E2_I_222'
      'E0_I_009 (E0_I_0162)'            -> 'E0_I_009'
      'E2_I_166 (E3_I_0681)(STRING)_1'  -> 'E2_I_166'
      'E2_I_166_1'                      -> 'E2_I_166'
    """
    match = re.match(r'^(E\d+_I_\d+)', raw_iid)
    if match:
        return match.group(1)
    return None


def extract_e3_ref(raw_iid):
    """
    Extract E3 reference from parenthesized portion.
    E.g. 'E2_I_222 (E3_I_0889)(STRING)' -> 'E3_I_0889'
    """
    match = re.search(r'\((E3_I_\d+)\)', raw_iid)
    if match:
        return match.group(1)
    return None


def parse_value(value_str, db_type):
    """
    Parse a CSV value string into the appropriate Python type for the DB column.
    Handles German decimal comma (e.g. '23,7' -> 23.7 for REAL columns).
    Returns None for empty strings.
    """
    if value_str is None or value_str.strip() == '':
        return None

    value_str = value_str.strip()

    if db_type == 'TEXT':
        return value_str
    elif db_type == 'REAL':
        # Handle German decimal comma
        value_str = value_str.replace(',', '.')
        try:
            return float(value_str)
        except ValueError:
            return None
    elif db_type == 'INTEGER':
        # Handle German decimal comma for integers too (might have "23,0")
        value_str = value_str.replace(',', '.')
        try:
            f = float(value_str)
            return int(f)
        except ValueError:
            return None
    else:
        return value_str


def main():
    # Paths
    db_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'epacc.db')
    csv_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        'Endtestdaten_ohne_Fehler_ einheitliche ID',
        'epaAC-Data-3.csv'
    )

    print(f"Database: {db_path}")
    print(f"CSV file: {csv_path}")
    print()

    # -------------------------------------------------------------------------
    # 1. Read DB schema
    # -------------------------------------------------------------------------
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    cursor.execute("PRAGMA table_info(tbImportAcData)")
    schema_rows = cursor.fetchall()

    # Build dict: column_name -> type
    db_columns = {}
    for row in schema_rows:
        col_name = row[1]  # column name
        col_type = row[2]  # type
        db_columns[col_name] = col_type

    print(f"DB table has {len(db_columns)} columns")

    # Columns we will NOT map from CSV (auto/computed or special)
    skip_db_cols = {'coId', 'coMaxDekuGrad', 'coDekubitusWertTotal', 'coLastAssessment'}

    # -------------------------------------------------------------------------
    # 2. Read CSV headers (two-row header)
    # -------------------------------------------------------------------------
    with open(csv_path, 'r', encoding='cp1252') as f:
        reader = csv.reader(f, delimiter=';')
        header_row1 = next(reader)  # Human-readable names
        header_row2 = next(reader)  # IID codes

    print(f"CSV has {len(header_row2)} columns")
    print()

    # -------------------------------------------------------------------------
    # 3. Build column mapping: csv_col_index -> (db_col_name, db_type, description)
    # -------------------------------------------------------------------------
    # Track which CSV columns map to which DB columns
    col_mapping = {}       # csv_index -> (db_col_name, db_type)
    skipped_columns = []   # list of (csv_index, raw_iid, reason)

    # Special tracking for E2_I_222 (STRING) -> coCaseIdAlpha and coE3I0889
    case_id_string_idx = None   # CSV index for E2_I_222's STRING version
    e3_0889_idx = None          # Same index, for extracting E3_I_0889 text

    # Track which DB columns have already been mapped (to handle duplicates)
    mapped_db_cols = set()

    for csv_idx, raw_iid in enumerate(header_row2):
        raw_iid = raw_iid.strip()

        # Skip empty IID codes
        if not raw_iid:
            skipped_columns.append((csv_idx, raw_iid, 'empty IID'))
            continue

        # Skip ZWrt_* and ZDat_* columns
        if raw_iid.startswith('ZWrt_') or raw_iid.startswith('ZDat_'):
            skipped_columns.append((csv_idx, raw_iid, 'ZWrt/ZDat target column'))
            continue

        # Skip intRef columns
        if '(intRef)' in raw_iid:
            skipped_columns.append((csv_idx, raw_iid, 'internal reference'))
            continue

        # Check if this is a (STRING) column
        is_string_col = '(STRING)' in raw_iid

        # Extract the base IID code
        base_iid = extract_base_iid(raw_iid)
        if not base_iid:
            skipped_columns.append((csv_idx, raw_iid, 'could not extract base IID'))
            continue

        # Determine the target DB column name
        db_col = iid_to_db_col(base_iid)

        # Check if this is a sub-item column (has parenthesized sub-ID that is NOT E3/STRING)
        # e.g. E0_I_009 (E0_I_0162) - these are sub-items of a multi-select
        has_sub_id = bool(re.search(r'\(E[023]_I_\d+\)', raw_iid))

        # Special case: E2_I_222 (E3_I_0889)(STRING) -> coCaseIdAlpha + coE3I0889
        if base_iid == 'E2_I_222' and is_string_col:
            case_id_string_idx = csv_idx
            e3_ref = extract_e3_ref(raw_iid)
            if e3_ref:
                e3_0889_idx = csv_idx  # same column
            skipped_columns.append((csv_idx, raw_iid, 'handled specially as coCaseIdAlpha/coE3I0889'))
            continue

        # For STRING columns: only map if the DB column type is TEXT
        if is_string_col:
            if db_col in db_columns and db_columns[db_col] == 'TEXT':
                # This STRING column maps to a TEXT DB column
                pass  # proceed with mapping
            else:
                skipped_columns.append((csv_idx, raw_iid, f'STRING column but DB col {db_col} is not TEXT or does not exist'))
                continue

        # For sub-item columns (e.g., E0_I_009 (E0_I_0162)):
        # These represent individual checkbox items of a multi-select field.
        # The DB only has the base column (e.g., coE0I009).
        # We should only map the base (non-sub-item) version.
        if has_sub_id and not is_string_col:
            skipped_columns.append((csv_idx, raw_iid, f'sub-item of {base_iid}'))
            continue

        # Check if DB column exists
        if db_col not in db_columns:
            skipped_columns.append((csv_idx, raw_iid, f'DB column {db_col} does not exist'))
            continue

        # Skip auto-generated/computed columns
        if db_col in skip_db_cols:
            skipped_columns.append((csv_idx, raw_iid, f'DB column {db_col} is auto/computed'))
            continue

        # Handle duplicate mappings - first one wins (for _1/_2 suffixed columns)
        if db_col in mapped_db_cols:
            skipped_columns.append((csv_idx, raw_iid, f'DB column {db_col} already mapped'))
            continue

        # Map this CSV column to the DB column
        col_mapping[csv_idx] = (db_col, db_columns[db_col])
        mapped_db_cols.add(db_col)

    # Also handle coCaseId mapping: E2_I_222 without (STRING)
    # The non-STRING E2_I_222 maps to coE2I222 (INTEGER) for the numeric case ID
    # This should already be handled above. Let's verify.
    # coCaseId is a separate column that should also get the case number.

    print(f"Mapped {len(col_mapping)} CSV columns to DB columns")
    print(f"Skipped {len(skipped_columns)} CSV columns")
    print()

    # Print summary of mappings
    print("=== Column Mapping Summary ===")
    for csv_idx in sorted(col_mapping.keys()):
        db_col, db_type = col_mapping[csv_idx]
        print(f"  CSV[{csv_idx:3d}] {header_row2[csv_idx]:40s} -> {db_col:20s} ({db_type})")
    print()

    # Print skip reasons summary
    skip_reasons = {}
    for _, raw_iid, reason in skipped_columns:
        skip_reasons[reason] = skip_reasons.get(reason, 0) + 1
    print("=== Skip Reasons Summary ===")
    for reason, count in sorted(skip_reasons.items(), key=lambda x: -x[1]):
        print(f"  {count:3d} columns: {reason}")
    print()

    # -------------------------------------------------------------------------
    # 4. Read CSV data rows and insert into DB
    # -------------------------------------------------------------------------
    rows_loaded = 0
    rows_skipped_no_date = 0
    rows_skipped_error = 0

    with open(csv_path, 'r', encoding='cp1252') as f:
        reader = csv.reader(f, delimiter=';')
        next(reader)  # Skip header row 1
        next(reader)  # Skip header row 2

        for row_num, row in enumerate(reader, start=3):
            # Pad row if needed (some rows might have fewer columns)
            while len(row) < len(header_row2):
                row.append('')

            # ---------------------------------------------------------------
            # Check E2_I_225 (assessment date) - NOT NULL constraint
            # Find the CSV index for E2_I_225
            # ---------------------------------------------------------------
            date_value = None
            for csv_idx, (db_col, db_type) in col_mapping.items():
                if db_col == 'coE2I225':
                    date_value = row[csv_idx].strip()
                    break

            if not date_value:
                rows_skipped_no_date += 1
                continue

            # ---------------------------------------------------------------
            # Build the row data
            # ---------------------------------------------------------------
            row_data = {}

            for csv_idx, (db_col, db_type) in col_mapping.items():
                raw_val = row[csv_idx] if csv_idx < len(row) else ''
                parsed_val = parse_value(raw_val, db_type)
                row_data[db_col] = parsed_val

            # Handle case ID fields from the E2_I_222 (STRING) column.
            # The CSV only has E2_I_222 as a STRING column (no separate numeric column).
            # We need to extract the numeric part for coE2I222 and coCaseId,
            # and store the text version in coCaseIdAlpha and coE3I0889.
            if case_id_string_idx is not None:
                case_text = row[case_id_string_idx].strip() if case_id_string_idx < len(row) else ''
                if case_text:
                    # coCaseIdAlpha: store the full text value
                    row_data['coCaseIdAlpha'] = case_text
                    # coE3I0889: same text value (it's the E3 reference)
                    row_data['coE3I0889'] = case_text
                    # coE2I222 and coCaseId: extract numeric part
                    num_match = re.search(r'\d+', case_text)
                    if num_match:
                        case_num = int(num_match.group())
                        row_data['coE2I222'] = case_num
                        row_data['coCaseId'] = case_num

            # ---------------------------------------------------------------
            # Insert into DB
            # ---------------------------------------------------------------
            if row_data:
                columns = list(row_data.keys())
                placeholders = ', '.join(['?'] * len(columns))
                col_names = ', '.join(columns)
                values = [row_data[c] for c in columns]

                try:
                    cursor.execute(
                        f"INSERT INTO tbImportAcData ({col_names}) VALUES ({placeholders})",
                        values
                    )
                    rows_loaded += 1
                except sqlite3.Error as e:
                    rows_skipped_error += 1
                    print(f"  ERROR on CSV row {row_num}: {e}")
                    print(f"    Data: coE2I226={row_data.get('coE2I226')}, "
                          f"coE2I225={row_data.get('coE2I225')}, "
                          f"coCaseId={row_data.get('coCaseId')}")

    conn.commit()

    # -------------------------------------------------------------------------
    # 5. Print summary
    # -------------------------------------------------------------------------
    print("=" * 60)
    print("=== LOAD SUMMARY ===")
    print("=" * 60)
    print(f"  Rows loaded successfully:       {rows_loaded}")
    print(f"  Rows skipped (no date E2I225):  {rows_skipped_no_date}")
    print(f"  Rows skipped (DB error):        {rows_skipped_error}")
    print(f"  Total CSV data rows:            {rows_loaded + rows_skipped_no_date + rows_skipped_error}")
    print()

    # Verify
    cursor.execute("SELECT COUNT(*) FROM tbImportAcData")
    total_in_db = cursor.fetchone()[0]
    print(f"  Total rows now in tbImportAcData: {total_in_db}")

    # Show a sample row
    cursor.execute("SELECT coE2I226, coE2I222, coCaseId, coCaseIdAlpha, coE2I225, coE0I001, coE3I0889 FROM tbImportAcData LIMIT 3")
    sample_rows = cursor.fetchall()
    if sample_rows:
        print()
        print("  Sample rows (coE2I226, coE2I222, coCaseId, coCaseIdAlpha, coE2I225, coE0I001, coE3I0889):")
        for sr in sample_rows:
            print(f"    {sr}")

    conn.close()
    print()
    print("Done.")


if __name__ == '__main__':
    main()
