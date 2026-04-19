"""
CMS Anesthesiologists Center — Scraper
Scrapes the CMS Anesthesiologists Center page for ZIP download URLs.
"""
import re
import requests
from bs4 import BeautifulSoup

from config import (
    CMS_BASE_URL,
    CMS_ANES_CENTER_URL,
    TARGET_YEARS,
    REQUEST_HEADERS,
    REQUEST_TIMEOUT,
)


def get_anes_zip_links() -> list[dict]:
    """
    Scrape the Anesthesiologists Center page for ZIP download links.
    Returns list of dicts with anesthesia file info:
      {
        "label": "ANES2026",
        "url": "https://www.cms.gov/files/zip/2026-anesthesia-conversion-factors.zip",
        "year": 2026,
      }
    """
    print("  Scraping CMS Anesthesiologists Center for ZIP links...")
    response = requests.get(
        CMS_ANES_CENTER_URL, headers=REQUEST_HEADERS, timeout=REQUEST_TIMEOUT
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")
    links = []

    for tag in soup.find_all("a", href=True):
        href = tag["href"]
        text = tag.get_text(strip=True)

        # Match direct ZIP links for anesthesia conversion factors
        if "anesthesia" in href.lower() and href.lower().endswith(".zip"):
            if not href.startswith("http"):
                href = CMS_BASE_URL + href

            # Extract year from URL or text
            year = None
            # Try URL first: e.g., /2026-anesthesia-conversion-factors.zip
            url_match = re.search(r"(\d{4})-anesthesia", href)
            if url_match:
                year = int(url_match.group(1))
            else:
                # Try text: e.g., "2026 Anesthesia Conversion Factors (ZIP)"
                text_match = re.search(r"(\d{4})", text)
                if text_match:
                    year = int(text_match.group(1))

            if year and year in TARGET_YEARS:
                # Only include conversion factor files (not base unit files)
                if "conversion" in href.lower() or "conversion" in text.lower() or "base" not in href.lower():
                    label = f"ANES{year}"
                    links.append({
                        "label": label,
                        "url": href,
                        "year": year,
                    })

    # Deduplicate
    seen = set()
    unique_links = []
    for link in links:
        if link["label"] not in seen:
            seen.add(link["label"])
            unique_links.append(link)

    # Sort by year
    unique_links.sort(key=lambda x: x["year"])

    print(f"  Found {len(unique_links)} Anesthesia ZIP(s) for years {TARGET_YEARS}")
    for link in unique_links:
        print(f"    {link['label']:10s}  {link['year']}")

    return unique_links
