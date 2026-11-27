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
echo "=== PROBING 9002 ROOT ==="
curl -s -i http://127.0.0.1:9002/

echo "=== PROBING 9002 POST JSON-RPC ==="
curl -s -i -X POST http://127.0.0.1:9002/ -H "Content-Type: application/json" -d '{"jsonrpc":"2.0","id":1,"method":"rpc.discover","params":[]}'

echo "=== SUI-FORK STATUS ==="
/usr/local/bin/sui-fork status --help
"""

stdin, stdout, stderr = ssh.exec_command(cmd)
print(stdout.read().decode('utf-8', errors='replace'))
ssh.close()

