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

mkdir -p /mnt/disks/shadow-data/belobog_runs/heavy_multitarget
mkdir -p /mnt/disks/shadow-data/sui_fork_data
mkdir -p /mnt/disks/shadow-data/logs

# 1. Start local sui-fork daemon if not already running on port 9002
if ! pgrep -f "sui-fork start" > /dev/null; then
    echo "[*] Starting sui-fork on port 9002..."
    nohup /usr/local/bin/sui-fork start \\
        --checkpoint 339738000 \\
        --data-dir /mnt/disks/shadow-data/sui_fork_data \\
        --rpc-addr 127.0.0.1:9002 \\
        > /mnt/disks/shadow-data/logs/sui_fork.log 2>&1 &
    sleep 3
else
    echo "[*] sui-fork is already running."
fi

# 2. Kill any stale short belobog runs
pkill -f "belobog fuzz" 2>/dev/null || true
sleep 2

# 3. Clean prior heavy output directory to avoid stale lock
rm -rf /mnt/disks/shadow-data/belobog_runs/heavy_multitarget/*

# 4. Launch 24-hour continuous heavy multi-target Belobog fuzzer on NAVI, Scallop, Cetus, DeepBook
echo "[*] Launching 24-hour continuous heavy Belobog fuzzer (DeFi Multi-Target, PTB Superposition)..."
nohup /usr/local/bin/belobog fuzz \\
    --attacker 0xa773c4c5ef0b74150638fcfe8b0cd1bb3bbf6f1af963715168ad909bbaf2eddb \\
    --output /mnt/disks/shadow-data/belobog_runs/heavy_multitarget \\
    --rpc http://127.0.0.1:9000 \\
    --debug-code-coverage 65536 \\
    --debug-eval-metrics \\
    --debug-eval-metrics-cycles 5 \\
    --time-limit 86400 \\
    onchain \\
    --ptb-objects \\
    --checkpoint 339738000 \\
    --address 0xa029a1b15277876a3e214d021c17ee10787d5598696ee247657d47fc9ec05a76 \\
    --address 0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf \\
    --address 0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb \\
    --address 0x000000000000000000000000000000000000000000000000000000000000dee9 \\
    > /mnt/disks/shadow-data/logs/belobog_heavy_multitarget.log 2>&1 &

echo "[*] Heavy fuzzer launched with PID $!"
"""

# Upload script
sftp = ssh.open_sftp()
with sftp.file("/mnt/disks/shadow-data/launch_heavy_suite.sh", "w") as f:
    f.write(script_content)
sftp.close()

stdin, stdout, stderr = ssh.exec_command("chmod +x /mnt/disks/shadow-data/launch_heavy_suite.sh && /mnt/disks/shadow-data/launch_heavy_suite.sh")
print("=== DEPLOYMENT OUTPUT ===")
print(stdout.read().decode('utf-8', errors='replace'))
print(stderr.read().decode('utf-8', errors='replace'))

time.sleep(6)

# Verify status
verify_cmd = """
echo "=== ACTIVE PROCESSES ==="
ps aux | grep -v grep | grep -E "belobog|sui|fork"

echo "=== MEMORY UTILIZATION ==="
free -h

echo "=== LOG HEAD / TAIL ==="
head -n 25 /mnt/disks/shadow-data/logs/belobog_heavy_multitarget.log 2>/dev/null || true
tail -n 25 /mnt/disks/shadow-data/logs/belobog_heavy_multitarget.log 2>/dev/null || true
"""

stdin, stdout, stderr = ssh.exec_command(verify_cmd)
print("=== VERIFICATION OUTPUT ===")
print(stdout.read().decode('utf-8', errors='replace'))

ssh.close()
