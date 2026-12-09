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
echo "=== BASH HISTORY SEARCH FOR BELOBOG ==="
cat /home/User/.bash_history | grep -i "belobog" | tail -n 30

echo "=== CHECKING PREVIOUS SCRIPTS IN /mnt/disks/shadow-data ==="
ls -la /mnt/disks/shadow-data/*.sh 2>/dev/null
cat /mnt/disks/shadow-data/run_*.sh 2>/dev/null | head -n 30
"""

stdin, stdout, stderr = ssh.exec_command(cmd)
print(stdout.read().decode('utf-8', errors='replace'))
ssh.close()

