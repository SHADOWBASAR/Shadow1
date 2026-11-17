import sqlite3
import json

conn = sqlite3.connect('data/memory/asi_arch_memory.db')
cursor = conn.cursor()

# 1. Inspect all DOM- entries
cursor.execute("SELECT finding_id, protocol, affected_target, defect_class, severity, tvl_risk_usd, bounty_estimate_usd, gate_status FROM verified_findings_v4 WHERE finding_id LIKE 'DOM%'")
dom_rows = cursor.fetchall()
print(f"Total DOM- rows: {len(dom_rows)}")

# Let's inspect calibration pairs
cursor.execute("SELECT calibration_id, protocol_name, pattern_code, title, patched_package_digest FROM calibration_pairs")
calibs = cursor.fetchall()
print(f"\nCalibration pairs ({len(calibs)}):")
calib_dict = {}
for c in calibs:
    print(f"  {c[0]}: {c[1]} - {c[2]} - {c[3]}")
    calib_dict[c[2]] = c

# Check how many DOM rows match calibration pairs
dom_calib_matches = []
dom_production = []

for r in dom_rows:
    fid = r[0]
    matched = False
    for pat_code, calib in calib_dict.items():
        if pat_code in fid or fid in pat_code:
            dom_calib_matches.append((r, calib))
            matched = True
            break
    if not matched:
        dom_production.append(r)

print(f"\nDOM matching calibration benchmarks: {len(dom_calib_matches)}")
for r, c in dom_calib_matches:
    print(f"  Calib match: {r[0]} ({r[1]}) -> {c[0]} ({c[3]})")

print(f"\nDOM production candidates remaining: {len(dom_production)}")
for r in dom_production[:15]:
    print(f"  Prod: {r[0]} | {r[1]} | {r[2]} | {r[3]} | ${r[5]:,.0f}")
