import sqlite3

for db_path in ['c:/Users/User/Desktop/Shadow1/data/memory/asi_arch_memory.db', 'c:/Users/User/Desktop/Shadow1/data/memory/sophia_anti_loop.db']:
    print(f"=== {db_path} ===")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM sophia_episodes")
    rows = cursor.fetchall()
    for r in rows:
        print(r)
    conn.close()
