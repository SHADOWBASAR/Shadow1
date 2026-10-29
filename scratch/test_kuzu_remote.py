import paramiko

client = paramiko.SSHClient()
client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
client.connect('192.168.178.36', username='or', password='Sila2018')

test_script = """
import kuzu
import shutil
import os

db_path = "/home/or/shadow1/data/memory/test_kuzu_db"
if os.path.exists(db_path):
    if os.path.isdir(db_path):
        shutil.rmtree(db_path)
    else:
        os.remove(db_path)

db = kuzu.Database(db_path)
conn = kuzu.Connection(db)
res = conn.execute("RETURN 'KUZU_OK' AS msg;")
print("Result:", res.get_next())
"""

sftp = client.open_sftp()
with sftp.file('/home/or/shadow1/test_kuzu.py', 'w') as f:
    f.write(test_script)
sftp.close()

stdin, stdout, stderr = client.exec_command("/home/or/shadow1/.venv/bin/python /home/or/shadow1/test_kuzu.py")
print("STDOUT:", stdout.read().decode())
print("STDERR:", stderr.read().decode())
client.close()
