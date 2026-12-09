#!/usr/bin/env python3
"""Project SHADOW: Remote Execution & Diagnostics Bridge for Jetson Orin Nano (192.168.178.36)."""

from __future__ import annotations

import sys
import paramiko

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

JETSON_IP = "192.168.178.36"
JETSON_USER = "or"
JETSON_PASS = "Sila2018"

def upload_to_remote_jetson(local_path: str, remote_path: str) -> bool:
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        ssh.connect(
            JETSON_IP,
            port=22,
            username=JETSON_USER,
            password=JETSON_PASS,
            timeout=30,
        )
        sftp = ssh.open_sftp()
        sftp.put(local_path, remote_path)
        sftp.close()
        ssh.close()
        return True
    except Exception as e:
        print(f"SFTP Error: {e}", file=sys.stderr)
        return False

def run_remote_jetson_command(command: str, timeout: int = 45) -> tuple[int, str, str]:
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        ssh.connect(
            JETSON_IP,
            port=22,
            username=JETSON_USER,
            password=JETSON_PASS,
            timeout=timeout,
            banner_timeout=timeout,
            auth_timeout=timeout,
        )
        stdin, stdout, stderr = ssh.exec_command(command)
        exit_code = stdout.channel.recv_exit_status()
        out = stdout.read().decode("utf-8", errors="ignore")
        err = stderr.read().decode("utf-8", errors="ignore")
        ssh.close()
        return exit_code, out, err
    except Exception as e:
        return -1, "", f"SSH Connection Error to {JETSON_IP}: {type(e).__name__} {e}"

if __name__ == "__main__":
    if len(sys.argv) > 3 and sys.argv[1] == "--upload":
        ok = upload_to_remote_jetson(sys.argv[2], sys.argv[3])
        if ok:
            print(f"Uploaded {sys.argv[2]} -> {JETSON_USER}@{JETSON_IP}:{sys.argv[3]}")
            sys.exit(0)
        else:
            print("Upload failed", file=sys.stderr)
            sys.exit(1)
    cmd = sys.argv[1] if len(sys.argv) > 1 else "uname -a; free -h; ls -la /home/or/shadow1"
    print(f"Executing on {JETSON_USER}@{JETSON_IP}...")
    code, out, err = run_remote_jetson_command(cmd)
    print(f"Exit code: {code}")
    if out:
        print("STDOUT:\n" + out)
    if err:
        print("STDERR:\n" + err)

