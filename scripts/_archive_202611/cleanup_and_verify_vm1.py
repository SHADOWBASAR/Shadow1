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
pkill -9 -f "grep -rn" 2>/dev/null || true
echo "=== ACTIVE PROCESSES ==="
ps aux | grep -v grep | grep -E "belobog|sui-fork|shim"
echo "=== SYSTEM LOAD & MEMORY ==="
top -b -n 1 | head -n 14
free -h
"""

stdin, stdout, stderr = ssh.exec_command(cmd)
print(stdout.read().decode('utf-8', errors='replace'))
ssh.close()

