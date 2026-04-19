"""
CMS National Payment Amount File — Scraper
Scrapes the NPA page for PFREV subpage links and ZIP download URLs.
"""
import re
import requests
from bs4 import BeautifulSoup

from config import (
    CMS_BASE_URL,
    CMS_NPA_URL,
    TARGET_YEARS,
    QUARTER_MAP,
    REQUEST_HEADERS,
    REQUEST_TIMEOUT,
)


def get_npa_subpage_links() -> list[dict]:
    """
    Scrape the National Payment Amount File page for PFREV subpage links.
    Returns list of dicts:
      {
        "label": "PFREV26A",
        "url": "https://www.cms.gov/medicare/.../pfrev26a",
        "year": 2026,
        "quarter": "Q1"
      }
    """
    print("  Scraping CMS NPA page for PFREV links...")
    response = requests.get(
        CMS_NPA_URL, headers=REQUEST_HEADERS, timeout=REQUEST_TIMEOUT
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    links = []

    for tag in soup.find_all("a", href=True):
        text = tag.get_text(strip=True).upper()

        # Match patterns like PFREV26A, PFREV25B, PFREV24C, etc.
        match = re.match(r"^PFREV(\d{2})([A-D]R?\d?)", text)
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
            "label": text.split()[0],  # Take just "PFREV26A" part
            "url": href,
            "year": year,
            "quarter": quarter,
        })

    # Sort by year, then quarter
    q_order = {"Q1": 1, "Q2": 2, "Q3": 3, "Q4": 4}
    links.sort(
        key=lambda x: (x["year"], q_order.get(x["quarter"], 99)),
        reverse=False,
    )

    # Deduplicate
    seen = set()
    unique_links = []
    for link in links:
        if link["label"] not in seen:
            seen.add(link["label"])
            unique_links.append(link)

    print(f"  Found {len(unique_links)} NPA subpage(s) for years {TARGET_YEARS}")
    for link in unique_links:
        print(f"    {link['label']:12s}  {link['year']} {link['quarter']}")

    return unique_links


def get_npa_zip_download_url(subpage_url: str) -> str | None:
    """
    Scrape a PFREV subpage to find the actual ZIP download URL.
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

        # Fallback: any .zip link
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
