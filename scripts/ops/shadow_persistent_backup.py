#!/usr/bin/env python3
import os
import sys
import time
import json
import sqlite3
import subprocess
import shutil
from pathlib import Path

def main():
    t0 = time.time()
    iso_time = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    print(f"[{iso_time}] Starting shadow persistent backup...")

    local_backup_dir = Path("/srv/shadow/prod/backups/live_state_mirror")
    local_shm_dir = local_backup_dir / "shm_shadow_ipc"
    local_mem_dir = local_backup_dir / "data_memory"

    local_shm_dir.mkdir(parents=True, exist_ok=True)
    local_mem_dir.mkdir(parents=True, exist_ok=True)

    # 1. SQLite WAL-safe backup of shadow_ipc_bus.sqlite3
    ipc_bus_src = "/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3"
    ipc_bus_dst = str(local_shm_dir / "shadow_ipc_bus.sqlite3")
    if os.path.exists(ipc_bus_src):
        try:
            src_conn = sqlite3.connect(f"file:{ipc_bus_src}?mode=ro", uri=True)
            dst_conn = sqlite3.connect(ipc_bus_dst)
            src_conn.backup(dst_conn)
            dst_conn.close()
            src_conn.close()
            print(f"[OK] WAL-safe backup of {ipc_bus_src} -> {ipc_bus_dst} ({os.path.getsize(ipc_bus_dst)} bytes)")
        except Exception as e:
            print(f"[WARN] Failed sqlite backup of ipc_bus: {e}")

    # 2. SQLite WAL-safe backup of asi_arch_memory.db
    for mem_src in ["/srv/shadow/prod/data/memory/asi_arch_memory.db", "/opt/shadow/current/data/memory/asi_arch_memory.db"]:
        if os.path.exists(mem_src):
            mem_dst = str(local_mem_dir / "asi_arch_memory.db")
            try:
                src_conn = sqlite3.connect(f"file:{mem_src}?mode=ro", uri=True)
                dst_conn = sqlite3.connect(mem_dst)
                src_conn.backup(dst_conn)
                dst_conn.close()
                src_conn.close()
                print(f"[OK] WAL-safe backup of {mem_src} -> {mem_dst} ({os.path.getsize(mem_dst)} bytes)")
                break
            except Exception as e:
                print(f"[WARN] Failed sqlite backup of {mem_src}: {e}")

    # 3. Rsync volatile /dev/shm/shadow_ipc/ into local mirror (excluding raw sqlite WAL files)
    rsync_cmd = [
        "rsync", "-av", "--delete",
        "--exclude=shadow_ipc_bus.sqlite3*",
        "/dev/shm/shadow_ipc/",
        str(local_shm_dir) + "/"
    ]
    res = subprocess.run(rsync_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        print(f"[WARN] Local rsync returned {res.returncode}: {res.stderr[:200]}")
    else:
        print("[OK] Local /dev/shm/shadow_ipc/ rsync to persistent disk complete")

    # 4. Optional remote mirror (configured via SHADOW_BACKUP_REMOTE_TARGET & SHADOW_BACKUP_SSH_KEY)
    node2_target = os.environ.get("SHADOW_BACKUP_REMOTE_TARGET", "").strip()
    ssh_key = os.environ.get("SHADOW_BACKUP_SSH_KEY", "").strip() or os.path.expanduser("~/.ssh/id_ed25519")
    remote_status = "LOCAL_ONLY"
    ssh_opts = ""
    if node2_target:
        key_opt = f"-i {ssh_key} " if os.path.exists(ssh_key) else ""
        ssh_opts = f"ssh {key_opt}-o BatchMode=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10"
        remote_rsync_cmd = [
            "rsync", "-avz", "--delete",
            "-e", ssh_opts,
            str(local_backup_dir) + "/",
            node2_target
        ]
        res_remote = subprocess.run(remote_rsync_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if res_remote.returncode != 0:
            print(f"[WARN] Remote rsync to {node2_target} failed (local backup preserved): {res_remote.stderr[:300]}")
            remote_status = f"REMOTE_WARN_RC_{res_remote.returncode}"
            if os.environ.get("SHADOW_BACKUP_STRICT_REMOTE", "").strip() == "1":
                sys.exit(res_remote.returncode)
        else:
            print(f"[OK] Remote mirror to {node2_target} complete")
            remote_status = "REMOTE_SYNCED"
    else:
        print("[INFO] SHADOW_BACKUP_REMOTE_TARGET not set; graceful local-only backup complete")

    # 5. Inventory & Manifest
    total_files = 0
    total_bytes = 0
    for root, _, files in os.walk(local_backup_dir):
        for f in files:
            fp = os.path.join(root, f)
            total_files += 1
            total_bytes += os.path.getsize(fp)

    elapsed = round(time.time() - t0, 2)
    manifest = {
        "timestamp_utc": iso_time,
        "elapsed_sec": elapsed,
        "total_files": total_files,
        "total_bytes": total_bytes,
        "total_mb": round(total_bytes / (1024 * 1024), 2),
        "status": "SUCCESS",
        "remote_status": remote_status,
        "node1_mirror_path": str(local_backup_dir),
        "node2_mirror_target": node2_target or None
    }
    manifest_path = local_backup_dir / "backup_manifest.json"
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)

    # Sync manifest to remote mirror if configured and synced
    if node2_target and remote_status == "REMOTE_SYNCED":
        subprocess.run(["rsync", "-avz", "-e", ssh_opts, str(manifest_path), node2_target], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    print(f"[SUCCESS] Persistent backup completed in {elapsed}s: {total_files} files, {manifest['total_mb']} MB ({remote_status})")
    return 0

if __name__ == "__main__":
    sys.exit(main())
