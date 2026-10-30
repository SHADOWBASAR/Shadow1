import subprocess
import json
import sys

def run_ssh(cmd_str):
    ssh_cmd = [
        'ssh',
        '-i', r'C:\Users\User\.ssh\google_compute_engine',
        '-o', 'StrictHostKeyChecking=no',
        'appuser@35.242.243.240',
        cmd_str
    ]
    p = subprocess.run(ssh_cmd, capture_output=True, text=True, timeout=30)
    return p.stdout, p.stderr

def main():
    print("=== VM MEMORY & LOAD ===")
    out, err = run_ssh("free -h && uptime")
    print(out)
    if err:
        print("ERR:", err)

    print("=== VM ACTIVE PROCESSES ===")
    out, err = run_ssh("ps aux | grep -E 'belobog|sui|movy|cargo|rustc' | grep -v grep | head -n 30")
    print(out)

    print("=== SUI NODE STATUS ===")
    out, err = run_ssh("curl -s -X POST http://127.0.0.1:9000 -H 'Content-Type: application/json' -d '{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"sui_getLatestCheckpointSequenceNumber\",\"params\":[]}'")
    print("Latest checkpoint:", out)

    print("=== BELOBOG HELP / CONFIG ===")
    out, err = run_ssh("/usr/local/bin/belobog --help | head -n 25")
    print(out)

if __name__ == '__main__':
    main()
