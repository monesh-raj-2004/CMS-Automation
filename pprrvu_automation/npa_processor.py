"""
CMS National Payment Amount File — Processor
Downloads PFREV ZIPs, extracts nested ZIPs, parses the comma-delimited
text files using column names from the PDF data dictionary, and loads to DB.
"""
import os
import csv
import zipfile
from datetime import datetime

from config import NPA_COLUMNS, NPA_DISPLAY_COLUMNS
from database import (
    init_db,
    is_already_processed,
    mark_processed,
    bulk_insert_npa_records,
)
from npa_scraper import get_npa_subpage_links, get_npa_zip_download_url
from downloader import download_zip


def extract_npa_txt(zip_path: str) -> str | None:
    """
    Extract the NPA text file from a PFREV ZIP.
    These ZIPs contain nested ZIPs (_nonQP.zip and _QP.zip).
    We extract the _nonQP inner ZIP, then find the .txt data file inside.
    Returns: path to extracted .txt file, or None if not found.
    """
    print(f"    Extracting NPA data from ZIP...")
    extract_base = os.path.dirname(zip_path)
    zip_name = os.path.splitext(os.path.basename(zip_path))[0]
    outer_dir = os.path.join(extract_base, f"{zip_name}_outer")

    try:
        # Step 1: Extract outer ZIP
        with zipfile.ZipFile(zip_path, "r") as zf:
            members = zf.namelist()
            print(f"    Outer ZIP contents ({len(members)} files):")
            for m in members:
                print(f"      - {m}")
            zf.extractall(outer_dir)

        # Step 2: Find inner _nonQP.zip (or any inner .zip)
        inner_zip = None
        for root, dirs, files in os.walk(outer_dir):
            for f in files:
                upper = f.upper()
                if upper.endswith(".ZIP") and "NONQP" in upper:
                    inner_zip = os.path.join(root, f)
                    break
            if inner_zip:
                break

        # Fallback: any .zip that's not the outer one
        if inner_zip is None:
            for root, dirs, files in os.walk(outer_dir):
                for f in files:
                    if f.upper().endswith(".ZIP"):
                        inner_zip = os.path.join(root, f)
                        break
                if inner_zip:
                    break

        if inner_zip is None:
            # Maybe the outer ZIP directly contains the .txt file
            for root, dirs, files in os.walk(outer_dir):
                for f in files:
                    if f.upper().endswith(".TXT") and not f.startswith("."):
                        txt_path = os.path.join(root, f)
                        print(f"    [OK] Found TXT directly: {f}")
                        return txt_path
            print("    [ERROR] No inner ZIP or TXT found")
            return None

        print(f"    Inner ZIP: {os.path.basename(inner_zip)}")

        # Step 3: Extract inner ZIP
        inner_dir = os.path.join(extract_base, f"{zip_name}_inner")
        with zipfile.ZipFile(inner_zip, "r") as zf2:
            members2 = zf2.namelist()
            print(f"    Inner ZIP contents ({len(members2)} files):")
            for m in members2:
                print(f"      - {m}")
            zf2.extractall(inner_dir)

        # Step 4: Find the .txt data file
        for f in os.listdir(inner_dir):
            if f.upper().endswith(".TXT") and not f.startswith("."):
                txt_path = os.path.join(inner_dir, f)
                print(f"    [OK] Extracted TXT: {f}")
                return txt_path

        print("    [ERROR] No TXT file found in inner ZIP")
        return None

    except Exception as e:
        print(f"    [ERROR] Extraction failed: {e}")
        return None


def parse_npa_txt(filepath: str) -> list[dict] | None:
    """
    Parse the NPA comma-delimited text file.
    Each line has 16 quoted, comma-separated fields with no header row.
    Returns: list of dicts with NPA_DISPLAY_COLUMNS keys.
    """
    print(f"    Parsing NPA text file: {os.path.basename(filepath)}")

    try:
        records = []
        skipped_lines = 0

        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            reader = csv.reader(f)
            for line_num, row in enumerate(reader):
                # Skip trailer record (starts with "TRL")
                if len(row) < 10:
                    skipped_lines += 1
                    continue

                # Check for trailer
                first_val = row[0].strip() if row else ""
                if "TRL" in first_val.upper():
                    skipped_lines += 1
                    continue

                # Map columns by position
                rec = {}
                for i, col_name in enumerate(NPA_COLUMNS):
                    if i < len(row):
                        rec[col_name] = row[i].strip()
                    else:
                        rec[col_name] = ""

                # Only keep display columns for storage
                display_rec = {col: rec.get(col, "") for col in NPA_DISPLAY_COLUMNS}

                # Skip rows with empty HCPCS
                if not display_rec.get("HCPCS"):
                    skipped_lines += 1
                    continue

                records.append(display_rec)

        if skipped_lines > 0:
            print(f"    Skipped {skipped_lines} non-data lines")

        # Deduplicate within file
        before = len(records)
        seen = set()
        unique_records = []
        for rec in records:
            key = tuple(rec[c] for c in NPA_DISPLAY_COLUMNS)
            if key not in seen:
                seen.add(key)
                unique_records.append(rec)
        after = len(unique_records)
        if before > after:
            print(f"    Removed {before - after} within-file duplicates")

        print(f"    [OK] Parsed {len(unique_records)} rows")
        return unique_records

    except Exception as e:
        print(f"    [ERROR] Error parsing TXT: {e}")
        import traceback
        traceback.print_exc()
        return None


def run_npa_pipeline() -> dict:
    """
    NPA pipeline orchestration:
    1. Init DB
    2. Scrape NPA page for PFREV subpage links
    3. For each: scrape ZIP URL → check tracker → download → extract → parse → dedup → insert
    4. Cleanup
    Returns: summary dict
    """
    start_time = datetime.now()

    print()
    print("=" * 65)
    print(f"CMS NPA Pipeline — {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 65)
    print()

    # Step 1: Initialize database
    print("[Step 1] Initializing database...")
    init_db()

    # Step 2: Discover PFREV subpage links
    print("\n[Step 2] Discovering NPA files from CMS...")
    npa_links = get_npa_subpage_links()

    if not npa_links:
        print("  [ERROR] No NPA links found. Exiting.")
        return {"status": "error", "message": "No NPA links found on CMS"}

    # Step 3: Check which files are new
    pending = []
    for link in npa_links:
        if is_already_processed(link["label"]):
            print(f"  [DONE]    {link['label']:12s}  {link['year']} {link['quarter']}")
        else:
            print(f"  [PENDING] {link['label']:12s}  {link['year']} {link['quarter']}")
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
            zip_url = get_npa_zip_download_url(link["url"])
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

            # 4c: Extract TXT from nested ZIPs
            txt_path = extract_npa_txt(zip_path)
            if not txt_path:
                print(f"  [ERROR] TXT file not found in ZIP. Skipping.")
                results.append({
                    "label": link["label"],
                    "status": "error",
                    "message": "TXT not in ZIP",
                })
                continue

            # 4d: Parse TXT
            records = parse_npa_txt(txt_path)
            if not records:
                print(f"  [ERROR] No valid data in TXT. Skipping.")
                results.append({
                    "label": link["label"],
                    "status": "error",
                    "message": "No data in TXT",
                })
                continue

            # 4e: Add source metadata
            for rec in records:
                rec["source_year"] = link["year"]
                rec["source_quarter"] = link["quarter"]
                rec["source_file"] = os.path.basename(txt_path)

            # 4f: Deduplicate and insert
            print(f"    Deduplicating against database...")
            total, inserted, skipped = bulk_insert_npa_records(records)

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
                source_type="npa",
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
    print(f"NPA PIPELINE COMPLETE — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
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
