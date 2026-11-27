import sqlite3
import json

conn = sqlite3.connect('data/memory/asi_arch_memory.db')
c = conn.cursor()

print("=== LIVE ANALYSIS ===")
c.execute("SELECT count(DISTINCT affected_target) FROM verified_findings_v4 WHERE finding_id LIKE 'LIVE%'")
print("LIVE distinct targets count:", c.fetchone()[0])
c.execute("SELECT DISTINCT protocol, affected_target, defect_class, severity, tvl_risk_usd FROM verified_findings_v4 WHERE finding_id LIKE 'LIVE%'")
live_rows = c.fetchall()
print(f"Total LIVE distinct (protocol, target, defect, sev, tvl): {len(live_rows)}")
for r in live_rows[:10]:
    print(" ", r)

print("\n=== DOM ANALYSIS ===")
c.execute("SELECT count(DISTINCT affected_target) FROM verified_findings_v4 WHERE finding_id LIKE 'DOM%'")
print("DOM distinct targets count:", c.fetchone()[0])
c.execute("SELECT DISTINCT protocol, affected_target, defect_class, severity, tvl_risk_usd FROM verified_findings_v4 WHERE finding_id LIKE 'DOM%'")
dom_rows = c.fetchall()
print(f"Total DOM distinct: {len(dom_rows)}")
for r in dom_rows[:15]:
    print(" ", r)

print("\n=== REAL ANALYSIS ===")
c.execute("SELECT count(DISTINCT affected_target) FROM verified_findings_v4 WHERE finding_id LIKE 'REAL%'")
print("REAL distinct targets count:", c.fetchone()[0])
c.execute("SELECT count(DISTINCT protocol || '::' || affected_target || '::' || defect_class) FROM verified_findings_v4 WHERE finding_id LIKE 'REAL%'")
print("REAL distinct (protocol, target, defect):", c.fetchone()[0])
c.execute("SELECT DISTINCT protocol, defect_class, count(*) FROM verified_findings_v4 WHERE finding_id LIKE 'REAL%' GROUP BY protocol, defect_class")
for r in c.fetchall():
    print(" ", r)

print("\n=== POC ANALYSIS ===")
c.execute("SELECT count(DISTINCT affected_target) FROM verified_findings_v4 WHERE finding_id LIKE 'POC%'")
print("POC distinct targets count:", c.fetchone()[0])
c.execute("SELECT DISTINCT protocol, defect_class, count(*) FROM verified_findings_v4 WHERE finding_id LIKE 'POC%' GROUP BY protocol, defect_class")
for r in c.fetchall():
    print(" ", r)

conn.close()
