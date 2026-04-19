# CMS Data Automation Pipeline

A full-stack automated data extraction and visualization pipeline for Centers for Medicare & Medicaid Services (CMS) physician fee and anesthesia data.

## Features

This project automatically scrapes, downloads, extracts, parses, deduplicates, and stores millions of records from three primary CMS datasets:

1. **PFS Relative Value Files (PPRRVU)**
   - Quarterly updates containing procedure codes (HCPCS), modifiers, RVUs, and conversion factors.
   - Excel to SQLite extraction with robust deduplication.
2. **Anesthesiologists Center Data**
   - Annual localized anesthesia conversion factors and work GPCIs.
   - Handles variable column positioning across different historical years.
3. **National Payment Amount (NPA) File**
   - Extract quarterly nested zip files (e.g. `_nonQP.zip`).
   - Maps comma-delimited flat files against PDF data dictionaries.

## Tech Stack

- **Backend / Scraping**: Python 3.x, `requests`, `BeautifulSoup4`, `pandas`, `PyMuPDF`
- **Database**: SQLite3
- **Web App**: Flask REST API
- **Frontend**: Vanilla Javascript, HTML5, CSS3 
- **Design System**: Custom CSS variables, modernized glassmorphism & dark UI

## Setup & Running

### Requirements
- Python 3.10+
- `pip install -r requirements.txt`

### Starting the Application

1. **Run the Dashboard**
   ```bash
   python web/app.py
   ```
2. Navigate to `http://localhost:5000` in your browser.
3. Use the web interface to trigger the scraping and data pipelines across the individual data sources. Downloaded files are staged to the `downloads/` directory and loaded data is placed into `cms_pprrvu.db`.

## Repository Structure

- `/web` - Flask web application, CSS styles, JS frontend logic, and HTML templates
- `/downloads` - Automatically generated staging area for large ZIP/Excel/TXT files
- `npa_scraper.py` / `npa_processor.py` - Logic for National Payment Amount dataset
- `anes_scraper.py` / `anes_processor.py` - Logic for Anesthesiologists dataset
- `scraper.py` / `processor.py` - Main logics for the PFS Relative value dataset
- `database.py` - SQLite schema initialization and interaction methods
