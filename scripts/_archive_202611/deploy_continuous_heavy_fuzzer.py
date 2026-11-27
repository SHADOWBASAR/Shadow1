import sys
sys.stdout.reconfigure(encoding='utf-8')
import paramiko
import time

GCP_KEY = "C:\\Users\\User\\.ssh\\google_compute_engine"
VM1_IP = "35.242.243.240"

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
key = paramiko.RSAKey.from_private_key_file(GCP_KEY)
ssh.connect(VM1_IP, username="User", pkey=key, timeout=10.0)

script_content = """#!/bin/bash
set -e

mkdir -p /mnt/disks/shadow-data/belobog_runs/heavy_continuous
mkdir -p /mnt/disks/shadow-data/logs
mkdir -p /mnt/disks/shadow-data/sui_fork_data

# 1. Ensure sui-fork daemon is running
if ! pgrep -f "sui-fork start" > /dev/null; then
    echo "[*] Launching sui-fork daemon on port 9002..."
    nohup /usr/local/bin/sui-fork start \
        --checkpoint 339738000 \
        --data-dir /mnt/disks/shadow-data/sui_fork_data \
        --rpc-addr 127.0.0.1:9002 \
        > /mnt/disks/shadow-data/logs/sui_fork.log 2>&1 &
    sleep 3
else
    echo "[*] sui-fork daemon is already active."
fi

# 2. Stop any old belobog fuzz instances
pkill -f "belobog fuzz" 2>/dev/null || true
sleep 1

# 3. Launch 24h continuous heavy Belobog fuzzer on Move packages
echo "[*] Launching 24-hour continuous heavy Belobog fuzzer (Coverage 65536, Multi-Strategy)..."
nohup /usr/local/bin/belobog fuzz \
    --attacker 0xa773c4c5ef0b74150638fcfe8b0cd1bb3bbf6f1af963715168ad909bbaf2eddb \
    --output /mnt/disks/shadow-data/belobog_runs/heavy_continuous \
    --rpc http://127.0.0.1:9000 \
    --debug-code-coverage 65536 \
    --debug-eval-metrics \
    --debug-eval-metrics-cycles 5 \
    --time-limit 86400 \
    source \
    --folder /mnt/disks/shadow-data/Shadow1/packages/navi_prime_mock \
    > /mnt/disks/shadow-data/logs/belobog_heavy_continuous.log 2>&1 &

FUZZ_PID=$!
echo "[*] Belobog heavy fuzzer daemon started with PID: $FUZZ_PID"
"""

# Upload script
sftp = ssh.open_sftp()
with sftp.file("/mnt/disks/shadow-data/launch_heavy_fuzzer_daemon.sh", "w") as f:
    f.write(script_content)
sftp.close()

stdin, stdout, stderr = ssh.exec_command("chmod +x /mnt/disks/shadow-data/launch_heavy_fuzzer_daemon.sh && /mnt/disks/shadow-data/launch_heavy_fuzzer_daemon.sh")
print("=== DEPLOYMENT OUTPUT ===")
print(stdout.read().decode('utf-8', errors='replace'))
print(stderr.read().decode('utf-8', errors='replace'))

time.sleep(5)

# Verify status
verify_cmd = """
echo "=== ACTIVE PROCESSES ==="
ps aux | grep -v grep | grep -E "belobog|sui|fork"

echo "=== MEMORY & CPU ==="
free -h
top -b -n 1 | head -n 15

echo "=== LOG OUTPUT ==="
tail -n 25 /mnt/disks/shadow-data/logs/belobog_heavy_continuous.log 2>/dev/null || true
"""

stdin, stdout, stderr = ssh.exec_command(verify_cmd)
print("=== VERIFICATION OUTPUT ===")
print(stdout.read().decode('utf-8', errors='replace'))

ssh.close()

