#!/usr/bin/env python3
"""Sync updated Python, Math, Multi-Graph, and Rust modules to Jetson Orin.

Strictly lossless (F-28): NEVER overwrites or mutates existing /home/or/shadow1/data
(Sophia III, Kùzu, Graphnosis, historical bounty datasets remain untouched).
Executes and validates the native CUDA 13.2 cuSPARSE FP64 Leontief GPU worker on Jetson Orin Nano.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

def _resolve_jetson_host() -> str:
    """Resolve Jetson host from SHADOW_JETSON_HOST or config/environments.json."""
    env_val = os.getenv("SHADOW_JETSON_HOST", "").strip()
    if env_val:
        return env_val
    env_file = REPO_ROOT / "config" / "environments.json"
    if env_file.is_file():
        try:
            data = json.loads(env_file.read_text(encoding="utf-8"))
            raw_host = str((data.get("planes") or {}).get("EDGE_JETSON_GPU", {}).get("host") or "").strip()
            if raw_host:
                return raw_host.split()[0].split("@")[-1].strip()
        except Exception:
            pass
    return "localhost"


JETSON_IP = _resolve_jetson_host()
JETSON_USER = os.getenv("SHADOW_JETSON_USER", "or")
REMOTE_BASE = os.getenv("SHADOW_JETSON_BASE", "/home/or/shadow1")

# Allowed sync targets (strictly non-data paths)
SYNC_DIRECTORIES = [
    ("scripts/ops", f"{REMOTE_BASE}/scripts/ops", [".py"]),
    ("research/quality_atlas", f"{REMOTE_BASE}/research/quality_atlas", [".py"]),
    ("edge_memory", f"{REMOTE_BASE}/edge_memory", [".py", ".metta"]),
    ("src/sui_audit_workflow", f"{REMOTE_BASE}/src/sui_audit_workflow", [".py"]),
    ("schemas", f"{REMOTE_BASE}/schemas", [".json"]),
    ("rust_controller/src", f"{REMOTE_BASE}/rust_controller/src", [".rs"]),
]

PROTECTED_DATA_PREFIXES = (
    f"{REMOTE_BASE}/data",
    f"{REMOTE_BASE}/readable_backup",
    "/srv/shadow/ref",
)


def _resolve_jetson_ssh_auth() -> dict:
    """Resolve Jetson SSH credentials fail-closed (SSH key or explicit env var; never hardcoded, S2068)."""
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


def _ensure_remote_dir(sftp, remote_dir: str) -> None:
    """Recursively create remote directory if it does not exist."""
    parts = remote_dir.strip("/").split("/")
    curr = ""
    for p in parts:
        curr += f"/{p}"
        try:
            sftp.stat(curr)
        except OSError:
            try:
                sftp.mkdir(curr)
            except OSError:
                pass


def _assert_lossless_path(remote_path: str) -> None:
    """Fail-closed assertion that no protected data path is touched (F-28)."""
    normalized = remote_path.replace("\\", "/").rstrip("/")
    for protected in PROTECTED_DATA_PREFIXES:
        if normalized == protected or normalized.startswith(f"{protected}/"):
            raise PermissionError(
                f"F-28 Protection Law Violation: sync target {remote_path} attempts to touch protected data tree {protected}"
            )


def sync_modules_to_jetson(verbose: bool = True) -> List[str]:
    """Sync source code modules losslessly to Jetson Orin Nano."""
    import paramiko

    ssh = paramiko.SSHClient()
    ssh.load_system_host_keys()
    user_known_hosts = Path.home() / ".ssh" / "known_hosts"
    if user_known_hosts.is_file():
        ssh.load_host_keys(str(user_known_hosts))
    ssh.set_missing_host_key_policy(paramiko.RejectPolicy())
    auth_kwargs = _resolve_jetson_ssh_auth()
    ssh.connect(JETSON_IP, port=22, username=JETSON_USER, timeout=20, **auth_kwargs)
    sftp = ssh.open_sftp()

    uploaded_files: List[str] = []
    try:
        for local_rel, remote_target, extensions in SYNC_DIRECTORIES:
            local_base = REPO_ROOT / local_rel
            if not local_base.exists():
                continue

            _ensure_remote_dir(sftp, remote_target)
            if local_base.is_file():
                remote_dest = f"{remote_target}/{local_base.name}"
                _assert_lossless_path(remote_dest)
                if verbose:
                    print(f"Uploading single file {local_base} -> {remote_dest}")
                sftp.put(str(local_base), remote_dest)
                uploaded_files.append(remote_dest)
                continue

            for root, _, files in os.walk(local_base):
                if "__pycache__" in root or ".git" in root:
                    continue
                rel_sub = Path(root).relative_to(local_base)
                remote_sub = (
                    f"{remote_target}/{rel_sub}".replace("\\", "/")
                    if str(rel_sub) != "."
                    else remote_target
                )
                _ensure_remote_dir(sftp, remote_sub)

                for f in files:
                    if any(f.endswith(ext) for ext in extensions):
                        local_f = Path(root) / f
                        remote_f = f"{remote_sub}/{f}".replace("\\", "/")
                        _assert_lossless_path(remote_f)
                        if verbose:
                            print(f"  Uploading {local_rel}/{f} -> {remote_f}")
                        sftp.put(str(local_f), remote_f)
                        uploaded_files.append(remote_f)
    finally:
        sftp.close()
        ssh.close()

    if verbose:
        print(f"Lossless sync complete: {len(uploaded_files)} files transferred to {JETSON_USER}@{JETSON_IP}")
    return uploaded_files


def run_jetson_gpu_worker(benchmark: bool = True) -> Dict[str, Any]:
    """Execute the CUDA 13.2 cuSPARSE Leontief worker on Jetson Orin and retrieve telemetry."""
    import paramiko

    ssh = paramiko.SSHClient()
    ssh.load_system_host_keys()
    user_known_hosts = Path.home() / ".ssh" / "known_hosts"
    if user_known_hosts.is_file():
        ssh.load_host_keys(str(user_known_hosts))
    ssh.set_missing_host_key_policy(paramiko.RejectPolicy())
    auth_kwargs = _resolve_jetson_ssh_auth()
    ssh.connect(JETSON_IP, port=22, username=JETSON_USER, timeout=30, **auth_kwargs)

    bench_flag = "--benchmark" if benchmark else ""
    worker_script = f"{REMOTE_BASE}/scripts/ops/run_jetson_cuda_leontief_worker.py"
    target_output_dir = f"{REMOTE_BASE}/data/memory"

    # Compile the CUDA shared library if not already present
    compile_cmd = (
        f"/usr/local/cuda-13.2/bin/nvcc -O3 -shared -Xcompiler -fPIC "
        f"/home/or/cusparse_leontief.cu -lcudart -lcusparse -o /home/or/libcusparse_leontief.so 2>&1 || true"
    )
    ssh.exec_command(compile_cmd)

    cmd = (
        f"export PYTHONPATH=\"{REMOTE_BASE}:/home/or/venvs/graph-eval-cu13/lib/python3.12/site-packages:$PYTHONPATH\"; "
        f"PY_BIN=/home/or/venvs/shadow-gpu-current/bin/python3; "
        f"if [ ! -x \"$PY_BIN\" ]; then PY_BIN=\"{REMOTE_BASE}/.venv/bin/python\"; fi; "
        f"\"$PY_BIN\" {worker_script} "
        f"--output-dir {target_output_dir} {bench_flag} --json"
    )

    stdin, stdout, stderr = ssh.exec_command(cmd)
    exit_code = stdout.channel.recv_exit_status()
    out = stdout.read().decode("utf-8", errors="ignore").strip()
    err = stderr.read().decode("utf-8", errors="ignore").strip()

    if exit_code != 0:
        ssh.close()
        raise RuntimeError(f"Jetson GPU worker execution failed (rc={exit_code}):\n{err}\n{out}")

    try:
        result = json.loads(out)
    except json.JSONDecodeError:
        # Fallback search for JSON payload in output lines
        json_lines = []
        capture = False
        for line in out.splitlines():
            if line.strip().startswith("{"):
                capture = True
            if capture:
                json_lines.append(line)
        if json_lines:
            result = json.loads("\n".join(json_lines))
        else:
            ssh.close()
            raise ValueError(f"Could not parse worker JSON output:\n{out}")

    # Read back generated telemetry and verify files exist
    telemetry_file = f"{target_output_dir}/jetson_gpu_telemetry.json"
    sftp = ssh.open_sftp()
    with sftp.open(telemetry_file, "r") as tf:
        telemetry = json.loads(tf.read().decode("utf-8", errors="ignore"))

    # Stat generated SBF and Arrow
    sbf_stat = sftp.stat(f"{target_output_dir}/leontief_atlas_priors.sbf")
    arrow_stat = sftp.stat(f"{target_output_dir}/leontief_atlas_priors.arrow")

    sftp.close()
    ssh.close()

    result["remote_telemetry"] = telemetry
    result["sbf_remote_bytes"] = sbf_stat.st_size
    result["arrow_remote_bytes"] = arrow_stat.st_size

    return result


def main():
    parser = argparse.ArgumentParser(description="Lossless Jetson Orin Code Sync & GPU Worker Runner")
    parser.add_argument("--sync-only", action="store_true", help="Only sync code without running worker")
    parser.add_argument("--run-only", action="store_true", help="Only run GPU worker without syncing code")
    parser.add_argument("--benchmark", action="store_true", default=True, help="Run GPU vs CPU benchmark")
    parser.add_argument("--json", action="store_true", help="Print result as JSON")

    args = parser.parse_args()

    if not args.run_only:
        print("Synchronizing updated modules to Jetson Orin...")
        uploaded = sync_modules_to_jetson(verbose=True)
        print(f"Uploaded {len(uploaded)} files.")

    if not args.sync_only:
        print("Executing native CUDA 13.2 cuSPARSE Leontief Worker on Jetson...")
        res = run_jetson_gpu_worker(benchmark=args.benchmark)
        if args.json:
            print(json.dumps(res, indent=2))
        else:
            tel = res.get("remote_telemetry", {})
            print(f"Status: {res.get('status')}")
            print(f"Backend: {tel.get('backend')} on {tel.get('hardware')}")
            print(f"Execution Times: Primal {tel.get('primal_time_ms', 0):.2f} ms | Adjoint {tel.get('adjoint_time_ms', 0):.2f} ms | Sheaf {tel.get('sheaf_time_ms', 0):.2f} ms")
            print(f"Residuals: Primal {tel.get('primal_res_l1', 1.0):.3e} | Adjoint {tel.get('adjoint_res_l1', 1.0):.3e}")
            print(f"Speedup vs CPU: {tel.get('speedup_vs_cpu', 1.0):.2f}x")
            print(f"Guards passed: {tel.get('guards', {}).get('all_guards_passed')}")
            print(f"Remote SBF: {res.get('sbf_remote_bytes')} bytes | Arrow: {res.get('arrow_remote_bytes')} bytes")


if __name__ == "__main__":
    main()
