import sqlite3
from collections import Counter

conn = sqlite3.connect('data/memory/asi_arch_memory.db')
cursor = conn.cursor()

cursor.execute("SELECT gate_status, count(*) FROM verified_findings_v4 GROUP BY gate_status")
print("Gate statuses:", cursor.fetchall())

cursor.execute("SELECT severity, count(*) FROM verified_findings_v4 GROUP BY severity")
print("Severities:", cursor.fetchall())

cursor.execute("SELECT count(*) FROM verified_findings_v4 WHERE tvl_risk_usd = 0")
print("TVL == 0 count:", cursor.fetchone()[0])

cursor.execute("SELECT count(*) FROM verified_findings_v4 WHERE bounty_estimate_usd = 0")
print("Bounty == 0 count:", cursor.fetchone()[0])

cursor.execute("SELECT protocol, count(*) as c FROM verified_findings_v4 GROUP BY protocol ORDER BY c DESC LIMIT 15")
print("Top protocols:", cursor.fetchall())

cursor.execute("SELECT defect_class, count(*) as c FROM verified_findings_v4 GROUP BY defect_class ORDER BY c DESC")
print("Defect classes:", cursor.fetchall())

# Let's inspect LIVE and REAL samples
cursor.execute("SELECT * FROM verified_findings_v4 WHERE finding_id LIKE 'LIVE%' LIMIT 3")
print("\nLIVE samples:")
for r in cursor.fetchall():
    print(" ", r)

cursor.execute("SELECT * FROM verified_findings_v4 WHERE finding_id LIKE 'REAL%' LIMIT 3")
print("\nREAL samples:")
for r in cursor.fetchall():
    print(" ", r)

cursor.execute("SELECT * FROM verified_findings_v4 WHERE finding_id LIKE 'POC%' LIMIT 3")
print("\nPOC samples:")
for r in cursor.fetchall():
    print(" ", r)
