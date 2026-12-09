import paramiko

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
key = paramiko.RSAKey.from_private_key_file(r"C:\Users\User\.ssh\google_compute_engine")
ssh.connect("35.242.243.240", username="User", pkey=key, timeout=10)

cmd = """
echo "=== SUI-FORK START HELP ==="
/usr/local/bin/sui-fork start --help 2>&1

echo "=== CHECK PREVIOUS SYSTEMD SERVICES OR SCRIPTS ==="
systemctl list-unit-files | grep -E "sui|belobog|shadow" 2>/dev/null || true

echo "=== CHECK /etc/systemd/system/ ==="
ls -la /etc/systemd/system/ | grep -E "sui|belobog|shadow" 2>/dev/null || true
"""

stdin, stdout, stderr = ssh.exec_command(cmd)
print(stdout.read().decode())
ssh.close()

