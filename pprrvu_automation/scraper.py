"""
CMS PFS Relative Value (PPRRVU) Automation — Web Scraper
Scrapes the CMS website for RVU subpage links and ZIP download URLs.
"""
import re
import requests
from bs4 import BeautifulSoup

from config import (
    CMS_BASE_URL,
    CMS_PFS_RVU_URL,
    TARGET_YEARS,
    QUARTER_MAP,
    REQUEST_HEADERS,
    REQUEST_TIMEOUT,
)


def get_rvu_subpage_links() -> list[dict]:
    """
    Scrape the main PFS Relative Value Files page.
    Returns list of dicts with RVU subpage info for TARGET_YEARS:
      {
        "label": "RVU26A",
        "url": "https://www.cms.gov/medicare/.../rvu26a",
        "year": 2026,
        "quarter": "Q1"
      }
    """
    print("  Scraping CMS main page for RVU links...")
    response = requests.get(
        CMS_PFS_RVU_URL, headers=REQUEST_HEADERS, timeout=REQUEST_TIMEOUT
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    links = []

    for tag in soup.find_all("a", href=True):
        text = tag.get_text(strip=True).upper()

        # Match patterns like RVU26A, RVU25B, RVU24C, RVU24AR, etc.
        # Updated to allow trailing text (e.g. "RVU26A - Updated 12/29/2025")
        match = re.match(r"^RVU(\d{2})([A-D]R?\d?)", text)
        if not match:
            continue

        year_short = match.group(1)
        suffix = match.group(2)
        year = 2000 + int(year_short)

        # Filter to target years
        if year not in TARGET_YEARS:
            continue

        # Map suffix to quarter
        quarter = QUARTER_MAP.get(suffix, QUARTER_MAP.get(suffix[0], f"?{suffix}"))

        href = tag["href"]
        if not href.startswith("http"):
            href = CMS_BASE_URL + href

        links.append({
            "label": text,
            "url": href,
            "year": year,
            "quarter": quarter,
        })

    # Sort by year desc, then quarter
    q_order = {"Q1": 1, "Q2": 2, "Q3": 3, "Q4": 4}
    links.sort(
        key=lambda x: (x["year"], q_order.get(x["quarter"], 99)),
        reverse=False,
    )

    # Deduplicate (same label may appear in navigation menus)
    seen = set()
    unique_links = []
    for link in links:
        if link["label"] not in seen:
            seen.add(link["label"])
            unique_links.append(link)

    print(f"  Found {len(unique_links)} RVU subpage(s) for years {TARGET_YEARS}")
    for link in unique_links:
        print(f"    {link['label']:10s}  {link['year']} {link['quarter']}")

    return unique_links


def get_zip_download_url(subpage_url: str) -> str | None:
    """
    Scrape an RVU subpage (e.g. /rvu26a) to find the actual ZIP download URL.
    The Downloads section contains a link like:
      https://www.cms.gov/files/zip/rvu26a-updated-12-29-2025.zip
    """
    print(f"  Scraping subpage for ZIP link: {subpage_url}")
    try:
        response = requests.get(
            subpage_url, headers=REQUEST_HEADERS, timeout=REQUEST_TIMEOUT
        )
        response.raise_for_status()

        soup = BeautifulSoup(response.text, "html.parser")

        # Look for links containing '/files/zip/' in href
        for tag in soup.find_all("a", href=True):
            href = tag["href"]
            if "/files/zip/" in href.lower() and href.lower().endswith(".zip"):
                if not href.startswith("http"):
                    href = CMS_BASE_URL + href
                print(f"    [OK] ZIP URL: {href}")
                return href

        # Fallback: look for any .zip link
        for tag in soup.find_all("a", href=True):
            href = tag["href"]
            if href.lower().endswith(".zip"):
                if not href.startswith("http"):
                    href = CMS_BASE_URL + href
                print(f"    [OK] ZIP URL (fallback): {href}")
                return href

        print("    [ERROR] No ZIP download link found on subpage")
        return None

    except requests.RequestException as e:
        print(f"    [ERROR] Error scraping subpage: {e}")
        return None
