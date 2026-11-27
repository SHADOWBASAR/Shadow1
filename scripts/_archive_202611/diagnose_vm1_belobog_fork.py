import paramiko

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
key = paramiko.RSAKey.from_private_key_file(r"C:\Users\User\.ssh\google_compute_engine")
ssh.connect("35.242.243.240", username="User", pkey=key, timeout=10)

cmd = """
echo "=== BINARIES ==="
which sui sui-node sui-test-validator sui-fork belobog 2>/dev/null || true
ls -la /usr/local/bin/

echo "=== RPC SHIM PORT 9000 HEALTH ==="
curl -s -X POST http://127.0.0.1:9000 -H "Content-Type: application/json" -d '{"jsonrpc":"2.0","id":1,"method":"sui_getLatestCheckpointSequenceNumber","params":[]}'
echo ""

echo "=== BELOBOG HELP ==="
/usr/local/bin/belobog --help 2>&1 | head -n 35

echo "=== SUI BINARIES ==="
which sui 2>&1
sui --version 2>&1 || true

echo "=== SUI RPC SHIM SERVICE OR SCRIPT ==="
head -n 30 /usr/local/bin/sui_rpc_shim.py 2>/dev/null || true
"""

stdin, stdout, stderr = ssh.exec_command(cmd)
print(stdout.read().decode())
ssh.close()

