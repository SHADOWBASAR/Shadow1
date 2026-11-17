import sqlite3
import json
from collections import Counter

conn = sqlite3.connect('data/memory/asi_arch_memory.db')
cursor = conn.cursor()

# 1. Total count
cursor.execute("SELECT count(*) FROM verified_findings_v4")
total_rows = cursor.fetchone()[0]

# 2. Distinct finding_id
cursor.execute("SELECT count(DISTINCT finding_id) FROM verified_findings_v4")
distinct_findings = cursor.fetchone()[0]

# 3. Distribution of finding_ids
cursor.execute("SELECT finding_id, count(*) as c FROM verified_findings_v4 GROUP BY finding_id ORDER BY c DESC LIMIT 20")
top_repeated = cursor.fetchall()

# 4. Calibration pairs
cursor.execute("SELECT * FROM calibration_pairs")
calib_pairs = cursor.fetchall()

# 5. Distinct target tuples (protocol, affected_target, defect_class)
cursor.execute("SELECT count(DISTINCT protocol || '::' || affected_target || '::' || defect_class) FROM verified_findings_v4")
distinct_tuples = cursor.fetchone()[0]

# 6. Check finding_id patterns (DOM-*, CALIB-*, etc.)
cursor.execute("SELECT finding_id, protocol, affected_target, defect_class, severity, gate_status, bounty_estimate_usd FROM verified_findings_v4")
all_rows = cursor.fetchall()

prefix_counts = Counter()
for r in all_rows:
    fid = r[0]
    prefix = fid.split('-')[0]
    prefix_counts[prefix] += 1

print(f"Total rows in verified_findings_v4: {total_rows}")
print(f"Distinct finding_ids: {distinct_findings}")
print(f"Distinct target tuples (protocol::target::defect): {distinct_tuples}")
print(f"Prefix counts: {dict(prefix_counts)}")
print(f"\nCalibration pairs count: {len(calib_pairs)}")
for cp in calib_pairs[:5]:
    print("  ", cp)

print("\nTop repeated finding_ids:")
for fid, c in top_repeated[:10]:
    print(f"  {fid}: {c} times")

# Let's see unique finding_ids
cursor.execute("SELECT DISTINCT finding_id, protocol, affected_target, defect_class FROM verified_findings_v4")
unique_finding_records = cursor.fetchall()
print(f"\nTotal unique finding records: {len(unique_finding_records)}")

# Let's inspect calibration findings
calib_findings = [r for r in unique_finding_records if 'CALIB' in r[0] or 'CALIBRATION' in r[0] or 'checked_shlw' in r[2]]
print(f"Calibration / Historical benchmark findings: {len(calib_findings)}")
for cf in calib_findings:
    print("  Calib:", cf)

# Check docs/20 catalog patterns or balance::join patterns
cursor.execute("SELECT DISTINCT finding_id, protocol, affected_target, defect_class FROM verified_findings_v4 WHERE affected_target LIKE '%balance%' OR affected_target LIKE '%join%'")
balance_join_matches = cursor.fetchall()
print(f"\nBalance::join matches: {len(balance_join_matches)}")
for bj in balance_join_matches[:5]:
    print("  Balance join:", bj)
