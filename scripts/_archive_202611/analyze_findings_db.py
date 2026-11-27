import sqlite3
import json
import os

db_path = 'data/memory/asi_arch_memory.db'
if not os.path.exists(db_path):
    print("DB not found locally at", db_path)
    exit(1)

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
tables = [row[0] for row in cursor.fetchall()]
print("Tables:", tables)

for t in tables:
    try:
        cursor.execute(f"SELECT count(*) FROM {t}")
        cnt = cursor.fetchone()[0]
        print(f"Table {t}: {cnt} rows")
    except Exception as e:
        print(f"Table {t} error: {e}")

if 'verified_findings_v4' in tables:
    cursor.execute("PRAGMA table_info(verified_findings_v4);")
    cols = cursor.fetchall()
    print("\nColumns in verified_findings_v4:")
    for c in cols:
        print(f"  {c[1]} ({c[2]})")

    cursor.execute("SELECT * FROM verified_findings_v4 LIMIT 3;")
    rows = cursor.fetchall()
    print("\nSample rows:")
    for r in rows:
        print(r)
