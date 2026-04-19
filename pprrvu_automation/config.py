"""
CMS PFS Relative Value (PPRRVU) Automation — Configuration
"""
import os

# ── CMS Website ──────────────────────────────────────────────────────────────
CMS_BASE_URL = "https://www.cms.gov"
CMS_PFS_RVU_URL = (
    "https://www.cms.gov/medicare/payment/fee-schedules/"
    "physician/pfs-relative-value-files"
)
CMS_ANES_CENTER_URL = (
    "https://www.cms.gov/medicare/payment/fee-schedules/"
    "physician/anesthesiologists-center"
)
CMS_NPA_URL = (
    "https://www.cms.gov/medicare/payment/fee-schedules/"
    "physician/national-payment-amount-file"
)

# ── Target Years (recent years only) ─────────────────────────────────────────
TARGET_YEARS = [2024, 2025, 2026]

# ── Columns to extract from the PPRRVU nonQPP Excel file ─────────────────────
SELECTED_COLUMNS = [
    "HCPCS",
    "MOD",
    "MP_RVU",
    "CONV_FACTOR",
    "STATUS_CODE",
]

# ── Columns to extract from the Anesthesia Conversion Factors Excel file ─────
ANES_SELECTED_COLUMNS = [
    "CONTRACTOR",
    "LOCALITY",
    "LOCALITY_NAME",
    "WORK_GPCI",
    "ANES_CF",
]

# ── Column name mapping for Anesthesia files (raw → normalized) ───────────────
ANES_COLUMN_MAP = {
    "Contractor": "CONTRACTOR",
    "Locality": "LOCALITY",
    "Locality Name": "LOCALITY_NAME",
    "2026 Work GPCI": "WORK_GPCI",
    "2025 Work GPCI": "WORK_GPCI",
    "2024 Work GPCI": "WORK_GPCI",
    "2023 Work GPCI": "WORK_GPCI",
    "2022 Work GPCI": "WORK_GPCI",
}

# ── Column names for National Payment Amount text files (from PDF layout) ─────
NPA_COLUMNS = [
    "YEAR",
    "CARRIER",
    "LOCALITY",
    "HCPCS",
    "MODIFIER",
    "NON_FACILITY_FEE",
    "FACILITY_FEE",
    "FILLER1",
    "PCTC_INDICATOR",
    "STATUS_CODE",
    "MULTI_SURG_IND",
    "THERAPY_RED_NON_FAC",
    "THERAPY_RED_FAC",
    "OPPS_INDICATOR",
    "OPPS_NON_FAC_FEE",
    "OPPS_FAC_FEE",
]

# Display columns for NPA (subset shown on dashboard)
NPA_DISPLAY_COLUMNS = [
    "YEAR",
    "CARRIER",
    "LOCALITY",
    "HCPCS",
    "MODIFIER",
    "NON_FACILITY_FEE",
    "FACILITY_FEE",
    "STATUS_CODE",
]

# ── Paths ─────────────────────────────────────────────────────────────────────
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(PROJECT_DIR, "cms_pprrvu.db")
DOWNLOADS_DIR = os.path.join(PROJECT_DIR, "downloads")

# ── Quarter mapping ──────────────────────────────────────────────────────────
QUARTER_MAP = {
    "A": "Q1",
    "B": "Q2",
    "C": "Q3",
    "D": "Q4",
    "AR": "Q1R",  # Revised Q1
}

QUARTER_MONTH_MAP = {
    "Q1": "Jan",
    "Q2": "Apr",
    "Q3": "Jul",
    "Q4": "Oct",
}

# ── HTTP settings ─────────────────────────────────────────────────────────────
REQUEST_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}
REQUEST_TIMEOUT = 60
