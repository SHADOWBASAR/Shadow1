import paramiko

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ssh.connect('192.168.178.36', port=22, username='or', password='Sila2018', timeout=10)

py_cmd = """python3 - << 'EOF'
import sqlite3
con = sqlite3.connect('/home/or/shadow1/data/memory/asi_arch_memory.db')
cur = con.cursor()
tables = cur.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()
print("Tables in asi_arch_memory.db on Jetson:", tables)
for t in tables:
    name = t[0]
    cnt = cur.execute(f"SELECT count(*) FROM {name};").fetchone()[0]
    print(f"  {name}: {cnt} rows")
EOF
"""

stdin, stdout, stderr = ssh.exec_command(py_cmd)
print(stdout.read().decode())
print("STDERR:", stderr.read().decode())

ssh.close()

