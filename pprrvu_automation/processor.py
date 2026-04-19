"""
CMS PFS Relative Value (PPRRVU) Automation — Processor
Parses PPRRVU Excel files, selects columns, and manages deduplication.
"""
import os
from datetime import datetime

import pandas as pd

from config import SELECTED_COLUMNS
from database import (
    init_db,
    is_already_processed,
    mark_processed,
    bulk_insert_new_records,
)
from scraper import get_rvu_subpage_links, get_zip_download_url
from downloader import download_zip, extract_nonqpp_excel, cleanup_downloads


def parse_excel(filepath: str) -> pd.DataFrame | None:
    """
    Read the PPRRVU nonQPP Excel file and select the 5 target columns.
    Returns: DataFrame with columns [HCPCS, MOD, MP_RVU, CONV_FACTOR, STATUS_CODE].
    """
    print(f"    Parsing Excel: {os.path.basename(filepath)}")

    try:
        # Load initially with no headers to find the header row
        df_full = pd.read_excel(filepath, sheet_name=0, engine="openpyxl", header=None)
        
        # Find the row that contains 'HCPCS'
        header_idx = 0
        for i, row in df_full.iterrows():
            row_values = [str(val).strip().upper() for val in row.values]
            if "HCPCS" in row_values or "CPTHCPCS" in row_values or "CPT/HCPCS" in row_values:
                header_idx = i
                break
        
        # Reload with the correct header index
        df = pd.read_excel(filepath, sheet_name=0, engine="openpyxl", skiprows=header_idx)
    except Exception as e:
        print(f"    [ERROR] Error reading Excel: {e}")
        return None

    # Normalize column names (strip whitespace, uppercase, and handle common variations)
    new_cols = []
    for c in df.columns:
        name = str(c).strip().upper()
        if name in ("CPTHCPCS", "CPT/HCPCS"): name = "HCPCS"
        if name in ("MODIFIER",): name = "MOD"
        if name in ("MALPRACTICE RVU", "MALPRACTICE_RVU"): name = "MP_RVU"
        if name in ("CONVERSION FACTOR",): name = "CONV_FACTOR"
        if name in ("STATUS CODE",): name = "STATUS_CODE"
        new_cols.append(name)
    df.columns = new_cols
    # print(f"    Columns found: {list(df.columns)}")

    # Check which selected columns exist
    available = [c for c in SELECTED_COLUMNS if c in df.columns]
    missing = [c for c in SELECTED_COLUMNS if c not in df.columns]

    if missing:
        print(f"    [WARN] Missing columns: {missing}")

    if not available:
        print(f"    [ERROR] None of the target columns found. Skipping.")
        return None

    # Select only target columns
    df = df[available].copy()

    # Convert all columns to string for consistent dedup comparisons
    for col in df.columns:
        df[col] = df[col].astype(str).str.strip()
        # Replace 'nan' strings with empty string
        df[col] = df[col].replace("nan", "")

    # Remove rows where HCPCS is empty (header/footer junk)
    if "HCPCS" in df.columns:
        df = df[df["HCPCS"].str.len() > 0]

    # Fill missing columns with empty string
    for col in SELECTED_COLUMNS:
        if col not in df.columns:
            df[col] = ""

    # Deduplicate within the file itself
    before = len(df)
    df = df.drop_duplicates(subset=SELECTED_COLUMNS, keep="first")
    after = len(df)
    if before > after:
        print(f"    Removed {before - after} within-file duplicates")

    print(f"    [OK] Parsed {len(df)} rows")
    return df


def run_pipeline() -> dict:
    """
    Main pipeline orchestration:
    1. Init DB
    2. Scrape main page for RVU subpage links
    3. For each: scrape ZIP URL → check tracker → download → extract → parse → dedup → insert
    4. Cleanup
    Returns: summary dict
    """
    start_time = datetime.now()

    print()
    print("=" * 65)
    print(f"CMS PPRRVU Pipeline — {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 65)
    print()

    # Step 1: Initialize database
    print("[Step 1] Initializing database...")
    init_db()

    # Step 2: Discover RVU subpage links
    print("\n[Step 2] Discovering RVU files from CMS...")
    rvu_links = get_rvu_subpage_links()

    if not rvu_links:
        print("  [ERROR] No RVU links found. Exiting.")
        return {"status": "error", "message": "No RVU links found on CMS"}

    # Step 3: Check which files are new
    pending = []
    for link in rvu_links:
        if is_already_processed(link["label"]):
            print(f"  [DONE]    {link['label']:10s}  {link['year']} {link['quarter']}")
        else:
            print(f"  [PENDING] {link['label']:10s}  {link['year']} {link['quarter']}")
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
        print(f"[{idx}/{len(pending)}] {link['label']} ({link['year']} {link['quarter']})")
        print("-" * 65)

        try:
            # 4a: Get ZIP download URL from subpage
            zip_url = get_zip_download_url(link["url"])
            if not zip_url:
                print(f"  [ERROR] Could not find ZIP download link. Skipping.")
                results.append({
                    "label": link["label"],
                    "status": "error",
                    "message": "No ZIP URL found",
                })
                continue

            # 4b: Download ZIP
            zip_filename = zip_url.split("/")[-1]
            zip_path = download_zip(zip_url, zip_filename)

            # 4c: Extract nonQPP Excel
            excel_path = extract_nonqpp_excel(zip_path)
            if not excel_path:
                print(f"  [ERROR] nonQPP Excel not found in ZIP. Skipping.")
                results.append({
                    "label": link["label"],
                    "status": "error",
                    "message": "nonQPP Excel not in ZIP",
                })
                continue

            # 4d: Parse Excel
            df = parse_excel(excel_path)
            if df is None or df.empty:
                print(f"  [ERROR] No valid data in Excel. Skipping.")
                results.append({
                    "label": link["label"],
                    "status": "error",
                    "message": "No data in Excel",
                })
                continue

            # 4e: Prepare records
            records = []
            for _, row in df.iterrows():
                rec = {col: row[col] for col in SELECTED_COLUMNS}
                rec["source_year"] = link["year"]
                rec["source_quarter"] = link["quarter"]
                rec["source_file"] = os.path.basename(excel_path)
                records.append(rec)

            # 4f: Deduplicate and insert
            print(f"    Deduplicating against database...")
            total, inserted, skipped = bulk_insert_new_records(records)

            print(f"    Total rows in file : {total:,}")
            print(f"    New records inserted: {inserted:,}")
            print(f"    Duplicates skipped : {skipped:,}")

            # 4g: Mark as processed
            mark_processed(
                filename=zip_filename,
                rvu_label=link["label"],
                year=link["year"],
                quarter=link["quarter"],
                zip_url=zip_url,
                rows_total=total,
                rows_inserted=inserted,
                rows_skipped=skipped,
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

    # Step 5: Cleanup
    # print("  [OK] Cleaned up downloads directory")
    # cleanup_downloads()

    # Summary
    duration = datetime.now() - start_time
    total_inserted = sum(r.get("inserted", 0) for r in results)
    successful = sum(1 for r in results if r["status"] == "success")
    failed = sum(1 for r in results if r["status"] == "error")

    print()
    print("=" * 65)
    print(f"PIPELINE COMPLETE — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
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
