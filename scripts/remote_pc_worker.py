#!/usr/bin/env python3
"""Project SHADOW: Remote Execution & Diagnostics Bridge for Ubuntu PC (192.168.178.41)."""

from __future__ import annotations

import sys
import paramiko

PC_IP = "192.168.178.41"
PC_USER = "ff"
PC_PASS = "123"

def run_remote_pc_command(command: str, timeout: int = 45) -> tuple[int, str, str]:
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        ssh.connect(
            PC_IP,
            port=22,
            username=PC_USER,
            password=PC_PASS,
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
        return -1, "", f"SSH Connection Error to {PC_IP}: {type(e).__name__} {e}"

if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--file":
        with open(sys.argv[2], "r", encoding="utf-8") as f:
            cmd = f.read()
    elif len(sys.argv) > 1:
        cmd = " ".join(sys.argv[1:])
    else:
        cmd = "uname -a; free -h; df -h /; which neo4j java python3 rustc cargo docker git"
    print(f"Executing on {PC_USER}@{PC_IP}...")
    code, out, err = run_remote_pc_command(cmd)
    print(f"Exit code: {code}")
    if out:
        print("STDOUT:\n" + out)
    if err:
        print("STDERR:\n" + err)
