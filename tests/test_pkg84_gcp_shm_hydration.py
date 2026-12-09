"""Offline unit tests for PKG-84 GCP boot SHM hydration script."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
HYDRATE_SCRIPT = REPO_ROOT / "scripts" / "cloud_migration" / "gcp_boot_shm_hydrate.sh"

EXPECTED_SNAPSHOT_FILES = ("env.bin", "fuzz_meta.json")
EXPECTED_IPC_ARTIFACTS = (
    "kuzu_l2_w1_w10.arrow",
    "kuzu_l2_w1_w10_index.json",
    "kuzu_cpg_projection.arrow",
    "leontief_atlas_priors.arrow",
    "leontief_atlas_priors.sbf",
    "leontief_atlas_priors.json",
)


def _find_working_bash() -> str | None:
    candidates: list[str] = []
    if os.name == "nt":
        git_bash = Path(r"C:\Program Files\Git\bin\bash.exe")
        if git_bash.is_file():
            candidates.append(str(git_bash))
    which_bash = shutil.which("bash")
    if which_bash and which_bash not in candidates:
        candidates.append(which_bash)

    for cand in candidates:
        try:
            res = subprocess.run(
                [cand, "-c", "echo ok"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if res.returncode == 0 and res.stdout.strip() == "ok":
                return cand
        except OSError:
            continue
    return None


def test_script_uses_lf_and_atomic_tmp_mv() -> None:
    raw = HYDRATE_SCRIPT.read_bytes()
    assert b"\r\n" not in raw, "Shell script must use LF line endings for Linux systemd."

    text = raw.decode("utf-8")
    assert "atomic_stage_file()" in text
    assert '.tmp.$$' in text
    assert 'mv -f "${tmp}" "${dst}"' in text
    assert 'cmp -s "${src}" "${dst}"' in text
    for artifact in EXPECTED_IPC_ARTIFACTS:
        assert artifact in text
    for snap in EXPECTED_SNAPSHOT_FILES:
        assert snap in text


def test_script_never_deletes_kuzu_lock_or_wal() -> None:
    text = HYDRATE_SCRIPT.read_text(encoding="utf-8")
    rm_lines = [line.strip() for line in text.splitlines() if re.search(r"\brm\b", line)]
    assert rm_lines == ['rm -f "${tmp}"'], f"Unexpected rm usage: {rm_lines}"
    assert "orchestrator_is_active" in text


def test_hydration_stages_atomically_preserves_locks_and_is_idempotent(tmp_path: Path) -> None:
    bash_bin = _find_working_bash()
    if bash_bin is None:
        pytest.skip("No working bash executable available on host")

    persist_root = tmp_path / "srv" / "shadow" / "prod"
    fallback_dir = persist_root / "movy_runs" / "deepbook" / "output_latest"
    persist_snap_dir = persist_root / "hydrated_master_snapshot"
    persist_mem_dir = persist_root / "data" / "memory"
    shm_snap_dir = tmp_path / "shm" / "shadow" / "hydrated_master_snapshot"
    shm_ipc_dir = tmp_path / "shm" / "shadow_ipc"

    fallback_dir.mkdir(parents=True)
    persist_mem_dir.mkdir(parents=True)

    for fname in EXPECTED_SNAPSHOT_FILES:
        (fallback_dir / fname).write_bytes(f"snapshot:{fname}".encode("utf-8"))

    for art in EXPECTED_IPC_ARTIFACTS:
        (persist_mem_dir / art).write_bytes(f"ipc:{art}".encode("utf-8"))

    lock_file = persist_mem_dir / "kuzu_db.lock"
    wal_file = persist_mem_dir / "kuzu_db.wal"
    lock_file.write_bytes(b"lock-sentinel")
    wal_file.write_bytes(b"wal-sentinel")

    env = os.environ.copy()
    env.update(
        {
            "SHADOW_PERSIST_ROOT": str(persist_root),
            "SHADOW_PERSIST_SNAPSHOT_DIR": str(persist_snap_dir),
            "SHADOW_FALLBACK_SNAPSHOT_DIR": str(fallback_dir),
            "SHADOW_PERSIST_MEMORY_DIR": str(persist_mem_dir),
            "SHADOW_SHM_SNAPSHOT_DIR": str(shm_snap_dir),
            "SHADOW_IPC_DIR": str(shm_ipc_dir),
            "SHADOW_REPO_DIR": str(tmp_path / "nonexistent_repo"),
        }
    )

    first = subprocess.run(
        [bash_bin, str(HYDRATE_SCRIPT)],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert first.returncode == 0, first.stderr

    for fname in EXPECTED_SNAPSHOT_FILES:
        assert (persist_snap_dir / fname).read_bytes() == f"snapshot:{fname}".encode("utf-8")
        assert (shm_snap_dir / fname).read_bytes() == f"snapshot:{fname}".encode("utf-8")

    for art in EXPECTED_IPC_ARTIFACTS:
        assert (shm_ipc_dir / art).read_bytes() == f"ipc:{art}".encode("utf-8")

    leftover_tmps = list(shm_ipc_dir.glob("*.tmp.*")) + list(shm_snap_dir.glob("*.tmp.*"))
    assert leftover_tmps == []
    assert lock_file.read_bytes() == b"lock-sentinel"
    assert wal_file.read_bytes() == b"wal-sentinel"

    # Second run must be idempotent (mtimes preserved when content is identical)
    first_mtime = (shm_ipc_dir / "kuzu_cpg_projection.arrow").stat().st_mtime_ns
    second = subprocess.run(
        [bash_bin, str(HYDRATE_SCRIPT)],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert second.returncode == 0, second.stderr
    second_mtime = (shm_ipc_dir / "kuzu_cpg_projection.arrow").stat().st_mtime_ns
    assert second_mtime == first_mtime
