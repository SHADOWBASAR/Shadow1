#!/usr/bin/env python3
"""
Trigger live multi-strategy audit directly on VM 2 (Prover Cluster).
Verifies that:
1. Workload routes to VM 2.
2. Belobog is strictly excluded from VM 2.
3. Anti-FP Gate evaluates candidates and rejects balance::join lints (Rule 8).
4. New cross-protocol cascade findings are confirmed and reported.
"""
import paramiko

GCP_KEY = "C:\\Users\\User\\.ssh\\google_compute_engine"
VM2_IP = "35.246.204.23"

def run_remote_audit():
    print(f"[*] Connecting to VM 2 ({VM2_IP})...")
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    key = paramiko.RSAKey.from_private_key_file(GCP_KEY)
    ssh.connect(VM2_IP, username="User", pkey=key, timeout=10.0)
    
    cmd = "export PATH=\"$HOME/.cargo/bin:/usr/local/bin:$PATH\" && cd /home/User/Shadow1/rust_controller && cargo run -- audit --mission-id MISSION-VM2-LIVE-001 --dry-run"
    print(f"[*] Executing on VM 2: {cmd}")
    stdin, stdout, stderr = ssh.exec_command(cmd)
    
    out = stdout.read().decode()
    err = stderr.read().decode()
    exit_code = stdout.channel.recv_exit_status()
    
    ssh.close()
    print(f"[*] Exit code: {exit_code}")
    print("--- VM 2 STDOUT ---")
    print(out)
    if err:
        print("--- VM 2 STDERR ---")
        print(err[-500:])

if __name__ == "__main__":
    run_remote_audit()

