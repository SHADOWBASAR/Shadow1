import paramiko
import json
import os

def _shadow_required_env(name):
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


ssh = paramiko.SSHClient()
ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
ssh.connect("192.168.178.36", port=22, username="or", password=_shadow_required_env('SHADOW_JETSON_PASSWORD'), timeout=10)

commands = [
    "ls -la /home/or/shadow1",
    "ls -la /home/or/shadow1/data",
    "ls -la /home/or/shadow1/data/memory 2>/dev/null",
    "find /home/or/shadow1/data -type f",
    "cat /home/or/shadow1/data/memory/latest_verified_bounties.json 2>/dev/null | head -n 30",
    "journalctl -u shadow-edge --no-pager -n 20 2>/dev/null",
    "ls -la /home/or/shadow1/rust_controller/logs 2>/dev/null || true"
]

for cmd in commands:
    print(f"\n=== CMD: {cmd} ===")
    stdin, stdout, stderr = ssh.exec_command(cmd)
    out = stdout.read().decode()
    err = stderr.read().decode()
    print(out if out.strip() else "(Empty)")
    if err.strip():
        print("STDERR:", err[:300])

ssh.close()

