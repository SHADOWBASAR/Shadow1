#!/usr/bin/env python3
"""Sync updated rust_controller and edge modules to Jetson Orin Nano (192.168.178.36)."""

from __future__ import annotations

import os
from pathlib import Path

JETSON_IP = os.getenv("SHADOW_JETSON_HOST", "192.168.178.36")
JETSON_USER = os.getenv("SHADOW_JETSON_USER", "or")
LOCAL_SRC = Path("rust_controller/src")
REMOTE_SRC = os.getenv("SHADOW_JETSON_REMOTE_SRC", "/home/or/shadow1/rust_controller/src")


def _resolve_jetson_ssh_auth() -> dict:
    """Resolve Jetson SSH credentials fail-closed (SSH key or explicit env var; never hardcoded)."""
    key_path = os.getenv("SHADOW_JETSON_SSH_KEY")
    if key_path:
        p = Path(key_path).expanduser()
        if not p.is_file():
            raise RuntimeError(f"Configured SHADOW_JETSON_SSH_KEY does not exist: {p}")
        return {"key_filename": str(p), "look_for_keys": False, "allow_agent": False}

    default_keys = [
        Path.home() / ".ssh" / "id_ed25519",
        Path.home() / ".ssh" / "id_rsa",
    ]
    for cand in default_keys:
        if cand.is_file():
            return {"key_filename": str(cand), "look_for_keys": True, "allow_agent": True}

    env_pass = os.getenv("SHADOW_JETSON_PASSWORD")
    if env_pass:
        return {"password": env_pass, "look_for_keys": False, "allow_agent": False}

    raise RuntimeError(
        "Refusing to connect to Jetson without SSH key (~/.ssh/id_ed25519, SHADOW_JETSON_SSH_KEY) "
        "or explicit SHADOW_JETSON_PASSWORD environment variable."
    )


def sync_rust_src():
    import paramiko

    ssh = paramiko.SSHClient()
    ssh.load_system_host_keys()
    user_known_hosts = Path.home() / ".ssh" / "known_hosts"
    if user_known_hosts.is_file():
        ssh.load_host_keys(str(user_known_hosts))
    ssh.set_missing_host_key_policy(paramiko.RejectPolicy())
    auth_kwargs = _resolve_jetson_ssh_auth()
    ssh.connect(JETSON_IP, port=22, username=JETSON_USER, timeout=15, **auth_kwargs)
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
