import paramiko

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
key = paramiko.RSAKey.from_private_key_file(r"C:\Users\User\.ssh\google_compute_engine")
ssh.connect("35.242.243.240", username="User", pkey=key, timeout=10)

cmd = """
/usr/local/bin/belobog fuzz onchain --help 2>&1
echo "=== BELOBOG FUZZ SOURCE HELP ==="
/usr/local/bin/belobog fuzz source --help 2>&1
"""

stdin, stdout, stderr = ssh.exec_command(cmd)
print(stdout.read().decode())
ssh.close()

