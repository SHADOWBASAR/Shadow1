import sys
sys.stdout.reconfigure(encoding='utf-8')
import paramiko

GCP_KEY = "C:\\Users\\User\\.ssh\\google_compute_engine"
VM1_IP = "35.242.243.240"

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
key = paramiko.RSAKey.from_private_key_file(GCP_KEY)
ssh.connect(VM1_IP, username="User", pkey=key, timeout=10.0)

cmd = """
echo "=== PACKAGES DIR ==="
ls -la /mnt/disks/shadow-data/packages

echo "=== SOURCE SUBCOMMAND HELP ==="
/usr/local/bin/belobog fuzz source --help
"""

stdin, stdout, stderr = ssh.exec_command(cmd)
print(stdout.read().decode('utf-8', errors='replace'))
ssh.close()

