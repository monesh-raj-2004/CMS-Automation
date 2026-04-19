import sqlite3

conn = sqlite3.connect("cms_pprrvu.db")
conn.row_factory = sqlite3.Row

print("=== DATA STATS ===")
r = conn.execute("SELECT COUNT(*) as total, COUNT(DISTINCT HCPCS) as hcpcs, COUNT(DISTINCT source_year) as years FROM pprrvu_data").fetchone()
print(f"Total records: {r['total']}")
print(f"Unique HCPCS: {r['hcpcs']}")
print(f"Years: {r['years']}")
print()

print("=== BY YEAR/QUARTER ===")
for row in conn.execute("SELECT source_year, source_quarter, COUNT(*) as cnt FROM pprrvu_data GROUP BY source_year, source_quarter ORDER BY source_year, source_quarter"):
    print(f"  {row['source_year']} {row['source_quarter']}: {row['cnt']:,} rows")
print()

print("=== PROCESSING HISTORY ===")
for row in conn.execute("SELECT rvu_label, year, quarter, rows_total, rows_inserted, rows_skipped FROM processed_files ORDER BY year, quarter"):
    print(f"  {row['rvu_label']:10s} {row['year']} {row['quarter']:4s} | total={row['rows_total']:,} inserted={row['rows_inserted']:,} skipped={row['rows_skipped']:,}")
print()

print("=== SAMPLE DATA (first 5 rows) ===")
for row in conn.execute("SELECT HCPCS, MOD, MP_RVU, CONV_FACTOR, STATUS_CODE, source_year, source_quarter FROM pprrvu_data LIMIT 5"):
    print(f"  {row['HCPCS']:8s} MOD={row['MOD']:4s} MP_RVU={row['MP_RVU']:10s} CF={row['CONV_FACTOR']:12s} STATUS={row['STATUS_CODE']}  [{row['source_year']} {row['source_quarter']}]")

conn.close()
