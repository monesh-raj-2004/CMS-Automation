"""
CMS PFS Relative Value (PPRRVU) Automation — Downloader
Downloads ZIP files and extracts the target PPRRVU nonQPP Excel file.
"""
import os
import re
import zipfile
import requests

from config import DOWNLOADS_DIR, REQUEST_HEADERS, REQUEST_TIMEOUT


def ensure_downloads_dir():
    """Create downloads staging directory if it doesn't exist."""
    os.makedirs(DOWNLOADS_DIR, exist_ok=True)


def download_zip(url: str, filename: str = None) -> str:
    """
    Download a ZIP file from CMS.
    Returns: local path to the downloaded file.
    """
    ensure_downloads_dir()

    if filename is None:
        filename = url.split("/")[-1]

    local_path = os.path.join(DOWNLOADS_DIR, filename)

    print(f"    Downloading: {filename}")
    response = requests.get(
        url, headers=REQUEST_HEADERS, timeout=REQUEST_TIMEOUT, stream=True
    )
    response.raise_for_status()

    with open(local_path, "wb") as f:
        for chunk in response.iter_content(chunk_size=8192):
            f.write(chunk)

    size_mb = os.path.getsize(local_path) / (1024 * 1024)
    print(f"    [OK] Downloaded: {size_mb:.1f} MB")
    return local_path


def extract_nonqpp_excel(zip_path: str) -> str | None:
    """
    Extract the PPRRVU *nonQPP* (or *nonQP*) Excel file from the ZIP.
    Returns: path to extracted Excel, or None if not found.
    """
    print(f"    Searching for nonQPP Excel in ZIP...")

    with zipfile.ZipFile(zip_path, "r") as zf:
        members = zf.namelist()
        print(f"    ZIP contents ({len(members)} files):")
        for m in members:
            print(f"      - {m}")

        # Find the nonQPP Excel file
        # Pattern: PPRRVU*nonQP* with .xlsx extension
        target = None
        for member in members:
            upper = member.upper()
            if (
                "PPRRVU" in upper
                and "NONQP" in upper
                and upper.endswith(".XLSX")
            ):
                target = member
                break

        # Broader fallback: any PPRRVU Excel
        if target is None:
            for member in members:
                upper = member.upper()
                if "PPRRVU" in upper and (
                    upper.endswith(".XLSX") or upper.endswith(".XLS")
                ):
                    target = member
                    break

        # Even broader fallback: any nonQP Excel
        if target is None:
            for member in members:
                upper = member.upper()
                if "NONQP" in upper and (
                    upper.endswith(".XLSX") or upper.endswith(".XLS")
                ):
                    target = member
                    break

        if target is None:
            print("    [ERROR] No nonQPP Excel file found in ZIP")
            # List what Excel files ARE in the ZIP
            excel_files = [m for m in members if m.upper().endswith((".XLSX", ".XLS"))]
            if excel_files:
                print("    Available Excel files:")
                for ef in excel_files:
                    print(f"      - {ef}")
            return None

        # Extract the target file
        extract_dir = os.path.dirname(zip_path)
        zf.extract(target, extract_dir)
        extracted_path = os.path.join(extract_dir, target)
        print(f"    [OK] Extracted: {target}")
        return extracted_path


def cleanup_downloads():
    """Remove all files in the downloads staging directory."""
    import shutil
    if os.path.exists(DOWNLOADS_DIR):
        shutil.rmtree(DOWNLOADS_DIR)
        print("  [OK] Cleaned up downloads directory")
