"""
CMS PFS Relative Value (PPRRVU) Automation — Database Operations
SQLite-based storage for PPRRVU, Anesthesia, and NPA data, plus processing tracker.
"""
import sqlite3
from datetime import datetime
from contextlib import contextmanager

from config import DB_PATH, SELECTED_COLUMNS, ANES_SELECTED_COLUMNS, NPA_DISPLAY_COLUMNS


# ── Connection helper ─────────────────────────────────────────────────────────

@contextmanager
def get_db():
    """Context manager for SQLite connections."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ── Table initialization ─────────────────────────────────────────────────────

def init_db():
    """Create tables if they don't exist."""
    with get_db() as conn:
        # Main PPRRVU data table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS pprrvu_data (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                HCPCS         TEXT,
                MOD           TEXT,
                MP_RVU        TEXT,
                CONV_FACTOR   TEXT,
                STATUS_CODE   TEXT,
                source_year   INTEGER,
                source_quarter TEXT,
                source_file   TEXT,
                ingested_at   TEXT
            )
        """)

        # Create index for fast dedup lookups
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_pprrvu_dedup
            ON pprrvu_data (HCPCS, MOD, MP_RVU, CONV_FACTOR, STATUS_CODE)
        """)

        # Anesthesia Conversion Factors data table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS anesthesia_data (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                CONTRACTOR    TEXT,
                LOCALITY      TEXT,
                LOCALITY_NAME TEXT,
                WORK_GPCI     TEXT,
                ANES_CF       TEXT,
                source_year   INTEGER,
                source_file   TEXT,
                ingested_at   TEXT
            )
        """)

        # Create index for fast dedup lookups on anesthesia data
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_anes_dedup
            ON anesthesia_data (CONTRACTOR, LOCALITY, LOCALITY_NAME, WORK_GPCI, ANES_CF)
        """)

        # Processing tracker table (shared by both pipelines)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS processed_files (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                filename      TEXT UNIQUE,
                rvu_label     TEXT,
                year          INTEGER,
                quarter       TEXT,
                zip_url       TEXT,
                rows_total    INTEGER DEFAULT 0,
                rows_inserted INTEGER DEFAULT 0,
                rows_skipped  INTEGER DEFAULT 0,
                source_type   TEXT DEFAULT 'pprrvu',
                processed_at  TEXT
            )
        """)

        # Add source_type column if it doesn't exist (migration for existing DBs)
        try:
            conn.execute("ALTER TABLE processed_files ADD COLUMN source_type TEXT DEFAULT 'pprrvu'")
        except sqlite3.OperationalError:
            pass  # Column already exists

        # National Payment Amount data table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS npa_data (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                YEAR            TEXT,
                CARRIER         TEXT,
                LOCALITY        TEXT,
                HCPCS           TEXT,
                MODIFIER        TEXT,
                NON_FACILITY_FEE TEXT,
                FACILITY_FEE    TEXT,
                STATUS_CODE     TEXT,
                source_year     INTEGER,
                source_quarter  TEXT,
                source_file     TEXT,
                ingested_at     TEXT
            )
        """)

        # Index for NPA dedup
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_npa_dedup
            ON npa_data (YEAR, CARRIER, LOCALITY, HCPCS, MODIFIER, NON_FACILITY_FEE, FACILITY_FEE)
        """)

    print("  [OK] Database initialized")


# ── Tracker operations ────────────────────────────────────────────────────────

def is_already_processed(rvu_label: str) -> bool:
    """Check if an RVU/ANES file has already been processed."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT COUNT(*) as cnt FROM processed_files WHERE rvu_label = ?",
            (rvu_label,),
        ).fetchone()
        return row["cnt"] > 0


def mark_processed(
    filename: str,
    rvu_label: str,
    year: int,
    quarter: str,
    zip_url: str,
    rows_total: int,
    rows_inserted: int,
    rows_skipped: int,
    source_type: str = "pprrvu",
):
    """Record a processed file in the tracker."""
    with get_db() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO processed_files
                (filename, rvu_label, year, quarter, zip_url,
                 rows_total, rows_inserted, rows_skipped, source_type, processed_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                filename,
                rvu_label,
                year,
                quarter,
                zip_url,
                rows_total,
                rows_inserted,
                rows_skipped,
                source_type,
                datetime.now().isoformat(),
            ),
        )


# ── PPRRVU Data operations ───────────────────────────────────────────────────

def insert_new_records(records: list[dict]) -> tuple[int, int, int]:
    """
    Insert records that don't already exist (dedup on all 5 columns).
    Returns: (total, inserted, skipped)
    """
    total = len(records)
    inserted = 0
    skipped = 0

    with get_db() as conn:
        for rec in records:
            existing = conn.execute(
                """
                SELECT COUNT(*) as cnt FROM pprrvu_data
                WHERE HCPCS = ? AND MOD = ? AND MP_RVU = ?
                  AND CONV_FACTOR = ? AND STATUS_CODE = ?
                """,
                (
                    rec["HCPCS"],
                    rec["MOD"],
                    rec["MP_RVU"],
                    rec["CONV_FACTOR"],
                    rec["STATUS_CODE"],
                ),
            ).fetchone()

            if existing["cnt"] > 0:
                skipped += 1
            else:
                conn.execute(
                    """
                    INSERT INTO pprrvu_data
                        (HCPCS, MOD, MP_RVU, CONV_FACTOR, STATUS_CODE,
                         source_year, source_quarter, source_file, ingested_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        rec["HCPCS"],
                        rec["MOD"],
                        rec["MP_RVU"],
                        rec["CONV_FACTOR"],
                        rec["STATUS_CODE"],
                        rec["source_year"],
                        rec["source_quarter"],
                        rec["source_file"],
                        datetime.now().isoformat(),
                    ),
                )
                inserted += 1

    return total, inserted, skipped


def bulk_insert_new_records(records: list[dict]) -> tuple[int, int, int]:
    """
    Optimized bulk insert with batch dedup check.
    Returns: (total, inserted, skipped)
    """
    total = len(records)
    if total == 0:
        return 0, 0, 0

    inserted = 0
    skipped = 0

    with get_db() as conn:
        existing_rows = set()
        cursor = conn.execute(
            "SELECT HCPCS, MOD, MP_RVU, CONV_FACTOR, STATUS_CODE FROM pprrvu_data"
        )
        for row in cursor:
            existing_rows.add(
                (row["HCPCS"], row["MOD"], row["MP_RVU"],
                 row["CONV_FACTOR"], row["STATUS_CODE"])
            )

        new_records = []
        for rec in records:
            key = (
                rec["HCPCS"],
                rec["MOD"],
                rec["MP_RVU"],
                rec["CONV_FACTOR"],
                rec["STATUS_CODE"],
            )
            if key in existing_rows:
                skipped += 1
            else:
                new_records.append(rec)
                existing_rows.add(key)
                inserted += 1

        if new_records:
            conn.executemany(
                """
                INSERT INTO pprrvu_data
                    (HCPCS, MOD, MP_RVU, CONV_FACTOR, STATUS_CODE,
                     source_year, source_quarter, source_file, ingested_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        r["HCPCS"], r["MOD"], r["MP_RVU"],
                        r["CONV_FACTOR"], r["STATUS_CODE"],
                        r["source_year"], r["source_quarter"],
                        r["source_file"], datetime.now().isoformat(),
                    )
                    for r in new_records
                ],
            )

    return total, inserted, skipped


# ── Anesthesia Data operations ───────────────────────────────────────────────

def bulk_insert_anes_records(records: list[dict]) -> tuple[int, int, int]:
    """
    Bulk insert anesthesia records with dedup.
    Returns: (total, inserted, skipped)
    """
    total = len(records)
    if total == 0:
        return 0, 0, 0

    inserted = 0
    skipped = 0

    with get_db() as conn:
        existing_rows = set()
        cursor = conn.execute(
            "SELECT CONTRACTOR, LOCALITY, LOCALITY_NAME, WORK_GPCI, ANES_CF FROM anesthesia_data"
        )
        for row in cursor:
            existing_rows.add(
                (row["CONTRACTOR"], row["LOCALITY"], row["LOCALITY_NAME"],
                 row["WORK_GPCI"], row["ANES_CF"])
            )

        new_records = []
        for rec in records:
            key = (
                rec["CONTRACTOR"],
                rec["LOCALITY"],
                rec["LOCALITY_NAME"],
                rec["WORK_GPCI"],
                rec["ANES_CF"],
            )
            if key in existing_rows:
                skipped += 1
            else:
                new_records.append(rec)
                existing_rows.add(key)
                inserted += 1

        if new_records:
            conn.executemany(
                """
                INSERT INTO anesthesia_data
                    (CONTRACTOR, LOCALITY, LOCALITY_NAME, WORK_GPCI, ANES_CF,
                     source_year, source_file, ingested_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        r["CONTRACTOR"], r["LOCALITY"], r["LOCALITY_NAME"],
                        r["WORK_GPCI"], r["ANES_CF"],
                        r["source_year"], r["source_file"],
                        datetime.now().isoformat(),
                    )
                    for r in new_records
                ],
            )

    return total, inserted, skipped


# ── Read queries (PPRRVU) ─────────────────────────────────────────────────────

def get_all_data(
    page: int = 1,
    per_page: int = 50,
    year: int = None,
    quarter: str = None,
    status_code: str = None,
    search: str = None,
) -> tuple[list[dict], int]:
    """
    Paginated data retrieval with optional filters.
    Returns: (rows, total_count)
    """
    with get_db() as conn:
        conditions = []
        params = []

        if year:
            conditions.append("source_year = ?")
            params.append(year)
        if quarter:
            conditions.append("source_quarter = ?")
            params.append(quarter)
        if status_code:
            conditions.append("STATUS_CODE = ?")
            params.append(status_code)
        if search:
            conditions.append("HCPCS LIKE ?")
            params.append(f"%{search}%")

        where = ""
        if conditions:
            where = "WHERE " + " AND ".join(conditions)

        count_row = conn.execute(
            f"SELECT COUNT(*) as cnt FROM pprrvu_data {where}", params
        ).fetchone()
        total = count_row["cnt"]

        offset = (page - 1) * per_page
        rows = conn.execute(
            f"""
            SELECT HCPCS, MOD, MP_RVU, CONV_FACTOR, STATUS_CODE,
                   source_year, source_quarter, source_file, ingested_at
            FROM pprrvu_data
            {where}
            ORDER BY source_year DESC, source_quarter DESC, HCPCS ASC
            LIMIT ? OFFSET ?
            """,
            params + [per_page, offset],
        ).fetchall()

        return [dict(r) for r in rows], total


# ── Read queries (Anesthesia) ─────────────────────────────────────────────────

def get_all_anes_data(
    page: int = 1,
    per_page: int = 50,
    year: int = None,
    search: str = None,
) -> tuple[list[dict], int]:
    """
    Paginated anesthesia data retrieval with optional filters.
    Returns: (rows, total_count)
    """
    with get_db() as conn:
        conditions = []
        params = []

        if year:
            conditions.append("source_year = ?")
            params.append(year)
        if search:
            conditions.append("(LOCALITY_NAME LIKE ? OR CONTRACTOR LIKE ?)")
            params.append(f"%{search}%")
            params.append(f"%{search}%")

        where = ""
        if conditions:
            where = "WHERE " + " AND ".join(conditions)

        count_row = conn.execute(
            f"SELECT COUNT(*) as cnt FROM anesthesia_data {where}", params
        ).fetchone()
        total = count_row["cnt"]

        offset = (page - 1) * per_page
        rows = conn.execute(
            f"""
            SELECT CONTRACTOR, LOCALITY, LOCALITY_NAME, WORK_GPCI, ANES_CF,
                   source_year, source_file, ingested_at
            FROM anesthesia_data
            {where}
            ORDER BY source_year DESC, LOCALITY_NAME ASC
            LIMIT ? OFFSET ?
            """,
            params + [per_page, offset],
        ).fetchall()

        return [dict(r) for r in rows], total


# ── Stats ─────────────────────────────────────────────────────────────────────

def get_stats() -> dict:
    """Summary statistics for PPRRVU data."""
    with get_db() as conn:
        row = conn.execute("""
            SELECT
                COUNT(*) as total_records,
                COUNT(DISTINCT HCPCS) as unique_hcpcs,
                COUNT(DISTINCT source_year) as years_covered,
                COUNT(DISTINCT source_year || '-' || source_quarter) as quarters_loaded,
                MIN(source_year) as min_year,
                MAX(source_year) as max_year
            FROM pprrvu_data
        """).fetchone()

        status_rows = conn.execute("""
            SELECT STATUS_CODE, COUNT(*) as cnt
            FROM pprrvu_data
            GROUP BY STATUS_CODE
            ORDER BY cnt DESC
        """).fetchall()

        return {
            "total_records": row["total_records"],
            "unique_hcpcs": row["unique_hcpcs"],
            "years_covered": row["years_covered"],
            "quarters_loaded": row["quarters_loaded"],
            "min_year": row["min_year"],
            "max_year": row["max_year"],
            "status_distribution": [dict(r) for r in status_rows],
        }


def get_anes_stats() -> dict:
    """Summary statistics for Anesthesia data."""
    with get_db() as conn:
        row = conn.execute("""
            SELECT
                COUNT(*) as total_records,
                COUNT(DISTINCT LOCALITY_NAME) as unique_localities,
                COUNT(DISTINCT source_year) as years_covered,
                MIN(source_year) as min_year,
                MAX(source_year) as max_year
            FROM anesthesia_data
        """).fetchone()

        return {
            "total_records": row["total_records"],
            "unique_localities": row["unique_localities"],
            "years_covered": row["years_covered"],
            "min_year": row["min_year"],
            "max_year": row["max_year"],
        }


def get_processing_history(source_type: str = None) -> list[dict]:
    """Get all processing history records, optionally filtered by source type."""
    with get_db() as conn:
        if source_type:
            rows = conn.execute("""
                SELECT rvu_label, year, quarter, filename,
                       rows_total, rows_inserted, rows_skipped, source_type, processed_at
                FROM processed_files
                WHERE source_type = ?
                ORDER BY processed_at DESC
            """, (source_type,)).fetchall()
        else:
            rows = conn.execute("""
                SELECT rvu_label, year, quarter, filename,
                       rows_total, rows_inserted, rows_skipped, source_type, processed_at
                FROM processed_files
                ORDER BY processed_at DESC
            """).fetchall()
        return [dict(r) for r in rows]


def get_available_filters() -> dict:
    """Get available filter values for PPRRVU."""
    with get_db() as conn:
        years = conn.execute(
            "SELECT DISTINCT source_year FROM pprrvu_data ORDER BY source_year DESC"
        ).fetchall()
        quarters = conn.execute(
            "SELECT DISTINCT source_quarter FROM pprrvu_data ORDER BY source_quarter"
        ).fetchall()
        statuses = conn.execute(
            "SELECT DISTINCT STATUS_CODE FROM pprrvu_data ORDER BY STATUS_CODE"
        ).fetchall()

        return {
            "years": [r["source_year"] for r in years],
            "quarters": [r["source_quarter"] for r in quarters],
            "status_codes": [r["STATUS_CODE"] for r in statuses],
        }


def get_anes_available_filters() -> dict:
    """Get available filter values for Anesthesia data."""
    with get_db() as conn:
        years = conn.execute(
            "SELECT DISTINCT source_year FROM anesthesia_data ORDER BY source_year DESC"
        ).fetchall()

        return {
            "years": [r["source_year"] for r in years],
        }


# ── NPA Data operations ───────────────────────────────────────────────────────

def bulk_insert_npa_records(records: list[dict]) -> tuple[int, int, int]:
    """
    Bulk insert NPA records with dedup on key columns.
    Returns: (total, inserted, skipped)
    """
    total = len(records)
    if total == 0:
        return 0, 0, 0

    inserted = 0
    skipped = 0

    with get_db() as conn:
        existing_rows = set()
        cursor = conn.execute(
            "SELECT YEAR, CARRIER, LOCALITY, HCPCS, MODIFIER, NON_FACILITY_FEE, FACILITY_FEE FROM npa_data"
        )
        for row in cursor:
            existing_rows.add(
                (row["YEAR"], row["CARRIER"], row["LOCALITY"],
                 row["HCPCS"], row["MODIFIER"], row["NON_FACILITY_FEE"], row["FACILITY_FEE"])
            )

        new_records = []
        for rec in records:
            key = (
                rec["YEAR"], rec["CARRIER"], rec["LOCALITY"],
                rec["HCPCS"], rec["MODIFIER"], rec["NON_FACILITY_FEE"], rec["FACILITY_FEE"],
            )
            if key in existing_rows:
                skipped += 1
            else:
                new_records.append(rec)
                existing_rows.add(key)
                inserted += 1

        if new_records:
            conn.executemany(
                """
                INSERT INTO npa_data
                    (YEAR, CARRIER, LOCALITY, HCPCS, MODIFIER,
                     NON_FACILITY_FEE, FACILITY_FEE, STATUS_CODE,
                     source_year, source_quarter, source_file, ingested_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        r["YEAR"], r["CARRIER"], r["LOCALITY"],
                        r["HCPCS"], r["MODIFIER"],
                        r["NON_FACILITY_FEE"], r["FACILITY_FEE"],
                        r["STATUS_CODE"],
                        r["source_year"], r["source_quarter"],
                        r["source_file"], datetime.now().isoformat(),
                    )
                    for r in new_records
                ],
            )

    return total, inserted, skipped


def get_all_npa_data(
    page: int = 1,
    per_page: int = 50,
    year: int = None,
    quarter: str = None,
    search: str = None,
) -> tuple[list[dict], int]:
    """
    Paginated NPA data retrieval with optional filters.
    Returns: (rows, total_count)
    """
    with get_db() as conn:
        conditions = []
        params = []

        if year:
            conditions.append("source_year = ?")
            params.append(year)
        if quarter:
            conditions.append("source_quarter = ?")
            params.append(quarter)
        if search:
            conditions.append("(HCPCS LIKE ? OR CARRIER LIKE ?)")
            params.append(f"%{search}%")
            params.append(f"%{search}%")

        where = ""
        if conditions:
            where = "WHERE " + " AND ".join(conditions)

        count_row = conn.execute(
            f"SELECT COUNT(*) as cnt FROM npa_data {where}", params
        ).fetchone()
        total = count_row["cnt"]

        offset = (page - 1) * per_page
        rows = conn.execute(
            f"""
            SELECT YEAR, CARRIER, LOCALITY, HCPCS, MODIFIER,
                   NON_FACILITY_FEE, FACILITY_FEE, STATUS_CODE,
                   source_year, source_quarter, source_file, ingested_at
            FROM npa_data
            {where}
            ORDER BY source_year DESC, source_quarter DESC, HCPCS ASC
            LIMIT ? OFFSET ?
            """,
            params + [per_page, offset],
        ).fetchall()

        return [dict(r) for r in rows], total


def get_npa_stats() -> dict:
    """Summary statistics for NPA data."""
    with get_db() as conn:
        row = conn.execute("""
            SELECT
                COUNT(*) as total_records,
                COUNT(DISTINCT HCPCS) as unique_hcpcs,
                COUNT(DISTINCT source_year) as years_covered,
                COUNT(DISTINCT source_year || '-' || source_quarter) as quarters_loaded,
                MIN(source_year) as min_year,
                MAX(source_year) as max_year
            FROM npa_data
        """).fetchone()

        return {
            "total_records": row["total_records"],
            "unique_hcpcs": row["unique_hcpcs"],
            "years_covered": row["years_covered"],
            "quarters_loaded": row["quarters_loaded"],
            "min_year": row["min_year"],
            "max_year": row["max_year"],
        }


def get_npa_available_filters() -> dict:
    """Get available filter values for NPA data."""
    with get_db() as conn:
        years = conn.execute(
            "SELECT DISTINCT source_year FROM npa_data ORDER BY source_year DESC"
        ).fetchall()
        quarters = conn.execute(
            "SELECT DISTINCT source_quarter FROM npa_data ORDER BY source_quarter"
        ).fetchall()

        return {
            "years": [r["source_year"] for r in years],
            "quarters": [r["source_quarter"] for r in quarters],
        }
