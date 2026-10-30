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
echo "=== FINDING BELOBOG SOURCE ==="
find /home/User /mnt/disks/shadow-data -name "build.rs" 2>/dev/null

echo "=== TESTING BELOBOG ADDRESSES ONE BY ONE ==="
for ADDR in \
  "0x0000000000000000000000000000000000000000000000000000000000000002" \
  "0xa029a1b15277876a3e214d021c17ee10787d5598696ee247657d47fc9ec05a76" \
  "0x000000000000000000000000000000000000000000000000000000000000dee9" \
  "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf" \
  "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb"
do
  echo "Testing address $ADDR:"
  RUST_BACKTRACE=1 /usr/local/bin/belobog fuzz --attacker 0xa773c4c5ef0b74150638fcfe8b0cd1bb3bbf6f1af963715168ad909bbaf2eddb --output /tmp/test_fuzz --rpc http://127.0.0.1:9000 --time-limit 2 onchain --ptb-objects --checkpoint 339738000 --address $ADDR 2>&1 | head -n 10
  rm -rf /tmp/test_fuzz
done
"""

stdin, stdout, stderr = ssh.exec_command(cmd)
print(stdout.read().decode('utf-8', errors='replace'))
ssh.close()

