import sqlite3

conn = sqlite3.connect('c:/Users/User/Desktop/Shadow1/data/memory/sophia_anti_loop.db')
cursor = conn.cursor()
cursor.execute("SELECT name, sql FROM sqlite_master WHERE type='table';")
tables = cursor.fetchall()
for name, sql in tables:
    print(f'Table: {name}')
    cursor.execute(f'SELECT COUNT(*) FROM {name}')
    cnt = cursor.fetchone()[0]
    print(f'  Count: {cnt}')
conn.close()
