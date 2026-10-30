#!/usr/bin/env python3
import paramiko

ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
key = paramiko.RSAKey.from_private_key_file(r"C:\Users\User\.ssh\google_compute_engine")
ssh.connect("35.242.243.240", username="User", pkey=key, timeout=10)

cmd = """
echo "=== BINARIES ==="
which sui || echo "sui: not found"
which sui-fork || echo "sui-fork: not found"
which belobog || echo "belobog: not found"

echo "=== ACTIVE PROCESSES ==="
ps aux | grep -E "sui|rpc|fork" | grep -v grep

echo "=== RPC SHIM PORT 9000 HEALTH ==="
curl -s -X POST http://127.0.0.1:9000 -H "Content-Type: application/json" -d '{"jsonrpc":"2.0","id":1,"method":"sui_getLatestCheckpointSequenceNumber","params":[]}'
"""

stdin, stdout, stderr = ssh.exec_command(cmd)
print(stdout.read().decode())
ssh.close()

