import sqlite3
import json

db_path = "data/memory/asi_arch_memory.db"
conn = sqlite3.connect(db_path)
c = conn.cursor()

# Get column names of verified_findings_v4
c.execute("PRAGMA table_info(verified_findings_v4)")
cols = [r[1] for r in c.fetchall()]
print("Columns in verified_findings_v4:", cols)

# Total count
c.execute("SELECT count(*) FROM verified_findings_v4")
print("Total rows:", c.fetchone()[0])

# Prefix breakdown
c.execute("SELECT substr(finding_id, 1, instr(finding_id, '-') - 1) as pfx, count(*) FROM verified_findings_v4 GROUP BY pfx")
print("Prefixes:", c.fetchall())

# Distinct (protocol, affected_target, defect_class)
c.execute("SELECT count(DISTINCT protocol || '::' || affected_target || '::' || defect_class) FROM verified_findings_v4")
print("Distinct protocol::target::defect:", c.fetchone()[0])

# Sample of each prefix
for pfx in ['POC', 'REAL', 'LIVE', 'DOM']:
    c.execute(f"SELECT finding_id, protocol, affected_target, defect_class, severity, tvl_risk_usd, gate_status FROM verified_findings_v4 WHERE finding_id LIKE '{pfx}%' LIMIT 3")
    print(f"\nSample {pfx}:")
    for row in c.fetchall():
        print(" ", row)

# Check calibration pairs
c.execute("SELECT calibration_id, protocol_name, title, patched_package_digest, verification_status FROM calibration_pairs")
calibs = c.fetchall()
print(f"\nCalibration pairs count: {len(calibs)}")
for cal in calibs:
    print(" ", cal)

# Also inspect gate_status distribution across all rows
c.execute("SELECT gate_status, count(*) FROM verified_findings_v4 GROUP BY gate_status")
print("\nGate status distribution:")
for row in c.fetchall():
    print(" ", row)

# Inspect severity distribution across all rows
c.execute("SELECT severity, count(*) FROM verified_findings_v4 GROUP BY severity")
print("\nSeverity distribution:")
for row in c.fetchall():
    print(" ", row)

conn.close()
