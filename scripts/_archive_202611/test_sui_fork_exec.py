import sys
sys.stdout.reconfigure(encoding='utf-8')
import paramiko

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
key = paramiko.RSAKey.from_private_key_file(r"C:\Users\User\.ssh\google_compute_engine")
ssh.connect("35.242.243.240", username="User", pkey=key, timeout=10)

test_cmd = """
echo "=== TESTING SUI-FORK START (5 SECONDS) ==="
timeout 5 /usr/local/bin/sui-fork start --checkpoint 339738000 --data-dir /mnt/disks/shadow-data/sui_fork_data --rpc-addr 127.0.0.1:9002 2>&1 || true
"""

stdin, stdout, stderr = ssh.exec_command(test_cmd)
print(stdout.read().decode('utf-8', errors='replace'))
ssh.close()

