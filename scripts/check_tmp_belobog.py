import paramiko

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
key = paramiko.RSAKey.from_private_key_file(r"C:\Users\User\.ssh\google_compute_engine")
ssh.connect("35.242.243.240", username="User", pkey=key, timeout=10)

cmd = """
ls -la /tmp/belobog* 2>/dev/null || true
ls -la /tmp/movy* 2>/dev/null || true
cat /tmp/belobog_diag_out/config.json 2>/dev/null || true
"""

stdin, stdout, stderr = ssh.exec_command(cmd)
print(stdout.read().decode())
ssh.close()

