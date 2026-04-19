"""Quick check of anesthesia data in database."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from database import init_db, get_anes_stats, get_processing_history

init_db()

stats = get_anes_stats()
print("Anesthesia Stats:")
for k, v in stats.items():
    print(f"  {k}: {v}")

print()
history = get_processing_history("anesthesia")
print(f"Anesthesia Processing History ({len(history)} records):")
for h in history:
    label = h.get("rvu_label", "?")
    year = h.get("year", "?")
    inserted = h.get("rows_inserted", 0)
    skipped = h.get("rows_skipped", 0)
    print(f"  {label} - Year {year} - {inserted} inserted, {skipped} skipped")

print()
# Also show a sample of anesthesia data
from database import get_all_anes_data
rows, total = get_all_anes_data(page=1, per_page=5)
print(f"Sample Anesthesia Data (5 of {total}):")
for r in rows:
    print(f"  {r['CONTRACTOR']} | {r['LOCALITY']} | {r['LOCALITY_NAME']} | {r['WORK_GPCI']} | {r['ANES_CF']}")
