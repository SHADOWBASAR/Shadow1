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
echo "=== TESTING NAVI ONCHAIN FUZZ WITH RUST_BACKTRACE=1 ==="
RUST_BACKTRACE=1 /usr/local/bin/belobog fuzz \
    --attacker 0xa773c4c5ef0b74150638fcfe8b0cd1bb3bbf6f1af963715168ad909bbaf2eddb \
    --output /tmp/test_navi_fuzz \
    --rpc http://127.0.0.1:9000 \
    --time-limit 3 \
    onchain \
    --ptb-objects \
    --checkpoint 339738000 \
    --address 0xa029a1b15277876a3e214d021c17ee10787d5598696ee247657d47fc9ec05a76 2>&1
echo "EXIT CODE: $?"
rm -rf /tmp/test_navi_fuzz
"""

stdin, stdout, stderr = ssh.exec_command(cmd)
print(stdout.read().decode('utf-8', errors='replace'))
ssh.close()

