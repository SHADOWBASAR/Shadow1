#!/usr/bin/env python3
"""Sync updated rust_controller and edge modules to Jetson Orin Nano (192.168.178.36)."""

from __future__ import annotations

import os
from pathlib import Path
import paramiko

JETSON_IP = "192.168.178.36"
JETSON_USER = "or"
JETSON_PASS = "Sila2018"
LOCAL_SRC = Path("rust_controller/src")
REMOTE_SRC = "/home/or/shadow1/rust_controller/src"

def sync_rust_src():
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(JETSON_IP, port=22, username=JETSON_USER, password=JETSON_PASS, timeout=15)
    sftp = ssh.open_sftp()

    print(f"Syncing local {LOCAL_SRC} -> {JETSON_USER}@{JETSON_IP}:{REMOTE_SRC}...")
    for root, dirs, files in os.walk(LOCAL_SRC):
        for f in files:
            if f.endswith(".rs"):
                local_file = Path(root) / f
                remote_file = f"{REMOTE_SRC}/{f}"
                print(f"  Uploading {f}...")
                sftp.put(str(local_file), remote_file)

    sftp.close()
    print("Files uploaded. Re-building shadow-rust-controller in release mode on Jetson...")
    cmd = "export PATH=\"$HOME/.cargo/bin:$PATH\"; cd /home/or/shadow1/rust_controller && cargo build --release"
    stdin, stdout, stderr = ssh.exec_command(cmd)
    exit_code = stdout.channel.recv_exit_status()
    out = stdout.read().decode("utf-8", errors="ignore")
    err = stderr.read().decode("utf-8", errors="ignore")
    print(f"Cargo build exit code: {exit_code}")
    if out:
        print(out)
    if err:
        print(err)

    if exit_code == 0:
        print("Running native shadow-rust-controller daemon (iteration 1, dry-run) on Jetson...")
        daemon_cmd = "/home/or/shadow1/rust_controller/target/release/shadow-rust-controller daemon --iterations 1 --dry-run"
        stdin, stdout, stderr = ssh.exec_command(daemon_cmd)
        d_code = stdout.channel.recv_exit_status()
        print(f"Daemon exit code on Jetson: {d_code}")
        print(stdout.read().decode("utf-8", errors="ignore"))

    ssh.close()

if __name__ == "__main__":
    sync_rust_src()
