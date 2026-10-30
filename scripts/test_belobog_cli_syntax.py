import sys
sys.stdout.reconfigure(encoding='utf-8')
import paramiko

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
key = paramiko.RSAKey.from_private_key_file(r"C:\Users\User\.ssh\google_compute_engine")
ssh.connect("35.242.243.240", username="User", pkey=key, timeout=10)

launch_cmd = """
echo "=== TESTING BELOBOG CLI INVOCATION ==="
/usr/local/bin/belobog fuzz \
    --attacker 0xa773c4c5ef0b74150638fcfe8b0cd1bb3bbf6f1af963715168ad909bbaf2eddb \
    --output /mnt/disks/shadow-data/belobog_runs/heavy_run \
    --cache-db /mnt/disks/shadow-data/db \
    --rpc http://127.0.0.1:9000 \
    --debug-code-coverage 65536 \
    --debug-eval-metrics \
    --debug-eval-metrics-cycles 10 \
    --time-limit 15 \
    onchain \
    --ptb-objects \
    --address 0x0000000000000000000000000000000000000000000000000000000000000002 \
    --address 0xa029a1b15277876a3e214d021c17ee10787d5598696ee247657d47fc9ec05a76 2>&1 | head -n 30
"""

stdin, stdout, stderr = ssh.exec_command(launch_cmd)
print(stdout.read().decode('utf-8', errors='replace'))
print(stderr.read().decode('utf-8', errors='replace'))

ssh.close()

