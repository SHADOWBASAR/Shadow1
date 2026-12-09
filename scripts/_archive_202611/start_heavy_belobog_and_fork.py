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

# Check directory structure
setup_cmds = """
mkdir -p /mnt/disks/shadow-data/belobog_runs/heavy_run
mkdir -p /mnt/disks/shadow-data/sui_fork_data
mkdir -p /mnt/disks/shadow-data/logs

# Check if sui_rpc_shim is active
systemctl status sui-rpc-shim.service --no-pager | head -n 10
"""

stdin, stdout, stderr = ssh.exec_command(setup_cmds)
print("=== SETUP CHECK ===")
print(stdout.read().decode('utf-8', errors='replace'))

# Check how belobog onchain runs with cache-db
test_fuzz = """
# Run a background heavy fuzzing worker if not already running
if ! pgrep -f "belobog fuzz" > /dev/null; then
    echo "Starting heavy Belobog fuzzing session in background..."
    nohup /usr/local/bin/belobog fuzz onchain \
        --attacker 0xa773c4c5ef0b74150638fcfe8b0cd1bb3bbf6f1af963715168ad909bbaf2eddb \
        --output /mnt/disks/shadow-data/belobog_runs/heavy_run \
        --cache-db /mnt/disks/shadow-data/db \
        --rpc http://127.0.0.1:9000 \
        --debug-code-coverage 65536 \
        --debug-eval-metrics \
        --debug-eval-metrics-cycles 10 \
        --ptb-objects \
        --address 0x0000000000000000000000000000000000000000000000000000000000000002 \
        --address 0xa029a1b15277876a3e214d021c17ee10787d5598696ee247657d47fc9ec05a76 \
        > /mnt/disks/shadow-data/logs/belobog_heavy.log 2>&1 &
    sleep 3
else
    echo "Belobog is already running."
fi

# Check active processes and memory
ps aux | grep -E "belobog|sui|python" | grep -v grep
free -h
"""

stdin, stdout, stderr = ssh.exec_command(test_fuzz)
print("=== LAUNCH & MEMORY STATUS ===")
print(stdout.read().decode('utf-8', errors='replace'))
print(stderr.read().decode('utf-8', errors='replace'))

ssh.close()
