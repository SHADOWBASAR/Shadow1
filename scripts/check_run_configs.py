import sys
sys.stdout.reconfigure(encoding='utf-8')
import paramiko

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
key = paramiko.RSAKey.from_private_key_file(r"C:\Users\User\.ssh\google_compute_engine")
ssh.connect("35.242.243.240", username="User", pkey=key, timeout=10)

test_cmd = """
echo "=== run_onchain_verified/config.json ==="
cat /mnt/disks/shadow-data/belobog_runs/run_onchain_verified/config.json

echo "=== run_onchain_navi/config.json ==="
cat /mnt/disks/shadow-data/belobog_runs/run_onchain_navi/config.json
"""

stdin, stdout, stderr = ssh.exec_command(test_cmd)
print(stdout.read().decode('utf-8', errors='replace'))
ssh.close()

