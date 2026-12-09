import os
import sys
import sqlite3
import json

def inspect_sqlite():
    db_path = "data/memory/trajectories.sqlite"
    print(f"=== Inspecting SQLite: {db_path} ===")
    if not os.path.exists(db_path):
        print(f"File not found: {db_path}")
        return
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = [r[0] for r in cur.fetchall()]
    print(f"Tables found: {tables}")
    for t in tables:
        cur.execute(f"SELECT COUNT(*) FROM {t}")
        cnt = cur.fetchone()[0]
        cur.execute(f"PRAGMA table_info({t});")
        cols = [col[1] for col in cur.fetchall()]
        print(f"  Table: {t} | Rows: {cnt} | Columns: {cols}")
        cur.execute(f"SELECT * FROM {t} LIMIT 3")
        rows = cur.fetchall()
        for idx, row in enumerate(rows):
            print(f"    Sample {idx+1}: {row}")
    conn.close()

def inspect_cognee():
    path = "data/memory/cognee_feedback.json"
    if not os.path.exists(path) and os.path.exists("data/memory/cognee_memory.json.legacy_20261030"):
        path = "data/memory/cognee_memory.json.legacy_20261030"
    print(f"\n=== Inspecting Cognee Memory: {path} ===")
    if not os.path.exists(path):
        print(f"File not found: {path}")
        return
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    print(json.dumps(data, indent=2))

def inspect_kuzu():
    print(f"\n=== Inspecting Kuzu CPG ===")
    # Check if kuzu is installed
    try:
        import kuzu
        print(f"Kùzu version: {kuzu.__version__}")
        
        # Test connecting to data/memory/kuzu_cpg.db or data/memory/kuzu_cpg
        targets = ["data/memory/kuzu_cpg.db", "data/memory/kuzu_cpg", "data/memory/kuzu_db"]
        for target in targets:
            if os.path.exists(target):
                print(f"\nAttempting connection to {target}:")
                try:
                    db = kuzu.Database(target)
                    conn = kuzu.Connection(db)
                    # List node tables
                    res = conn.execute("CALL show_tables() RETURN *;")
                    while res.has_next():
                        print("  Table:", res.get_next())
                except Exception as e:
                    print(f"  Error opening {target}: {e}")
    except ImportError:
        print("kuzu package is not installed in current python environment.")

if __name__ == "__main__":
    inspect_sqlite()
    inspect_cognee()
    inspect_kuzu()
