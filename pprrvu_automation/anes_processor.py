"""
CMS Anesthesiologists Center — Processor
Parses Anesthesia Conversion Factor Excel files, selects columns,
and manages deduplication.
"""
import os
import re
from datetime import datetime

import pandas as pd

from config import ANES_SELECTED_COLUMNS, ANES_COLUMN_MAP
from database import (
    init_db,
    is_already_processed,
    mark_processed,
    bulk_insert_anes_records,
)
from anes_scraper import get_anes_zip_links
from downloader import download_zip, cleanup_downloads

import zipfile


def extract_anes_excel(zip_path: str) -> str | None:
    """
    Extract the Anesthesia Conversion Factors Excel file from the ZIP.
    Returns: path to extracted Excel, or None if not found.
    """
    print(f"    Searching for Anesthesia Excel in ZIP...")

    with zipfile.ZipFile(zip_path, "r") as zf:
        members = zf.namelist()
        print(f"    ZIP contents ({len(members)} files):")
        for m in members:
            print(f"      - {m}")

        # Find the XLSX file (skip __MACOSX junk)
        target = None
        for member in members:
            if member.startswith("__MACOSX"):
                continue
            if member.upper().endswith(".XLSX"):
                target = member
                break

        # Fallback: try .xls
        if target is None:
            for member in members:
                if member.startswith("__MACOSX"):
                    continue
                if member.upper().endswith(".XLS"):
                    target = member
                    break

        if target is None:
            print("    [ERROR] No Excel file found in ZIP")
            return None

        extract_dir = os.path.dirname(zip_path)
        zf.extract(target, extract_dir)
        extracted_path = os.path.join(extract_dir, target)
        print(f"    [OK] Extracted: {target}")
        return extracted_path


def parse_anes_excel(filepath: str, year: int) -> pd.DataFrame | None:
    """
    Read the Anesthesia Conversion Factors Excel and select target columns:
    A=Contractor, B=Locality, C=Locality Name, D=Work GPCI, G=Non-Qualifying APM Anes CF
    Returns: DataFrame with columns [CONTRACTOR, LOCALITY, LOCALITY_NAME, WORK_GPCI, ANES_CF]
    """
    print(f"    Parsing Anesthesia Excel: {os.path.basename(filepath)}")

    try:
        # Load with no headers to find the header row
        df_full = pd.read_excel(filepath, sheet_name=0, engine="openpyxl", header=None)

        # Find the header row (contains "Contractor" or "Locality")
        header_idx = 0
        for i, row in df_full.iterrows():
            row_values = [str(val).strip() for val in row.values]
            if any("Contractor" in v for v in row_values) or any("contractor" in v.lower() for v in row_values):
                header_idx = i
                break

        # Reload with correct header
        df = pd.read_excel(filepath, sheet_name=0, engine="openpyxl", skiprows=header_idx)

    except Exception as e:
        print(f"    [ERROR] Error reading Excel: {e}")
        return None

    # Print raw columns for debugging
    print(f"    Raw columns: {list(df.columns)}")

    # Map columns using position-based approach
    # Columns are: A=Contractor, B=Locality, C=Locality Name, D=Work GPCI, E=PE GPCI, F=MP GPCI, G=Anes CF
    if len(df.columns) >= 7:
        # Use position-based column selection
        col_a = df.columns[0]  # Contractor
        col_b = df.columns[1]  # Locality
        col_c = df.columns[2]  # Locality Name
        col_d = df.columns[3]  # Work GPCI
        col_g = df.columns[6]  # Non-Qualifying APM National Anes CF

        df_selected = df[[col_a, col_b, col_c, col_d, col_g]].copy()
        df_selected.columns = ANES_SELECTED_COLUMNS
    else:
        print(f"    [ERROR] Expected at least 7 columns, found {len(df.columns)}")
        return None

    # Convert all columns to string for consistent storage
    for col in df_selected.columns:
        df_selected[col] = df_selected[col].astype(str).str.strip()
        df_selected[col] = df_selected[col].replace("nan", "")

    # Remove rows where LOCALITY_NAME is empty (header/footer junk)
    df_selected = df_selected[df_selected["LOCALITY_NAME"].str.len() > 0]

    # Remove rows where CONTRACTOR is empty or not numeric-ish
    df_selected = df_selected[df_selected["CONTRACTOR"].str.len() > 0]

    # Deduplicate within file
    before = len(df_selected)
    df_selected = df_selected.drop_duplicates(subset=ANES_SELECTED_COLUMNS, keep="first")
    after = len(df_selected)
    if before > after:
        print(f"    Removed {before - after} within-file duplicates")

    print(f"    [OK] Parsed {len(df_selected)} rows")
    return df_selected


def run_anes_pipeline() -> dict:
    """
    Anesthesia pipeline orchestration:
    1. Init DB
    2. Scrape Anesthesiologists Center for ZIP links
    3. For each: check tracker → download → extract → parse → dedup → insert
    4. Cleanup
    Returns: summary dict
    """
    start_time = datetime.now()

    print()
    print("=" * 65)
    print(f"CMS Anesthesia Pipeline — {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 65)
    print()

    # Step 1: Initialize database
    print("[Step 1] Initializing database...")
    init_db()

    # Step 2: Discover ZIP links
    print("\n[Step 2] Discovering Anesthesia files from CMS...")
    anes_links = get_anes_zip_links()

    if not anes_links:
        print("  [ERROR] No Anesthesia links found. Exiting.")
        return {"status": "error", "message": "No Anesthesia links found on CMS"}

    # Step 3: Check which files are new
    pending = []
    for link in anes_links:
        if is_already_processed(link["label"]):
            print(f"  [DONE]    {link['label']:10s}  {link['year']}")
        else:
            print(f"  [PENDING] {link['label']:10s}  {link['year']}")
            pending.append(link)

    if not pending:
        print("\n  All files already processed. Nothing to do.")
        return {
            "status": "success",
            "message": "No new files to process",
            "files_processed": 0,
            "total_inserted": 0,
            "duration": str(datetime.now() - start_time),
        }

    print(f"\n  Pending files: {len(pending)}")

    # Step 4: Process each pending file
    results = []

    for idx, link in enumerate(pending, 1):
        print()
        print("-" * 65)
        print(f"[{idx}/{len(pending)}] {link['label']} ({link['year']})")
        print("-" * 65)

        try:
            # 4a: Download ZIP directly (no subpage scraping needed)
            zip_url = link["url"]
            zip_filename = zip_url.split("/")[-1]
            zip_path = download_zip(zip_url, zip_filename)

            # 4b: Extract Excel
            excel_path = extract_anes_excel(zip_path)
            if not excel_path:
                print(f"  [ERROR] Excel not found in ZIP. Skipping.")
                results.append({
                    "label": link["label"],
                    "status": "error",
                    "message": "Excel not in ZIP",
                })
                continue

            # 4c: Parse Excel
            df = parse_anes_excel(excel_path, link["year"])
            if df is None or df.empty:
                print(f"  [ERROR] No valid data in Excel. Skipping.")
                results.append({
                    "label": link["label"],
                    "status": "error",
                    "message": "No data in Excel",
                })
                continue

            # 4d: Prepare records
            records = []
            for _, row in df.iterrows():
                rec = {col: row[col] for col in ANES_SELECTED_COLUMNS}
                rec["source_year"] = link["year"]
                rec["source_file"] = os.path.basename(excel_path)
                records.append(rec)

            # 4e: Deduplicate and insert
            print(f"    Deduplicating against database...")
            total, inserted, skipped = bulk_insert_anes_records(records)

            print(f"    Total rows in file : {total:,}")
            print(f"    New records inserted: {inserted:,}")
            print(f"    Duplicates skipped : {skipped:,}")

            # 4f: Mark as processed
            mark_processed(
                filename=zip_filename,
                rvu_label=link["label"],
                year=link["year"],
                quarter="Annual",
                zip_url=zip_url,
                rows_total=total,
                rows_inserted=inserted,
                rows_skipped=skipped,
                source_type="anesthesia",
            )

            print(f"    [OK] Marked as processed: {link['label']}")

            results.append({
                "label": link["label"],
                "status": "success",
                "total": total,
                "inserted": inserted,
                "skipped": skipped,
            })

        except Exception as e:
            print(f"  [ERROR] ERROR: {e}")
            import traceback
            traceback.print_exc()
            results.append({
                "label": link["label"],
                "status": "error",
                "message": str(e),
            })

    # Summary
    duration = datetime.now() - start_time
    total_inserted = sum(r.get("inserted", 0) for r in results)
    successful = sum(1 for r in results if r["status"] == "success")
    failed = sum(1 for r in results if r["status"] == "error")

    print()
    print("=" * 65)
    print(f"ANESTHESIA PIPELINE COMPLETE — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 65)
    print(f"  Duration        : {duration}")
    print(f"  Files processed : {successful} ok, {failed} failed")
    print(f"  Total inserted  : {total_inserted:,} rows")
    print("=" * 65)

    return {
        "status": "success",
        "files_processed": successful,
        "files_failed": failed,
        "total_inserted": total_inserted,
        "duration": str(duration),
        "details": results,
    }
