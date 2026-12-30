"""Unit tests for WP-7 / PKG-132: bridge sync exclusions & SQLite union merge."""

from __future__ import annotations

import shutil
import sqlite3
import subprocess
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / "scripts" / "ops" / "shadow_vm_bridge_sync.sh"

SCHEMA_SQL = """
CREATE TABLE ipc_smt_witnesses (
    witness_id            TEXT PRIMARY KEY,
    property_id           TEXT NOT NULL,
    target_module         TEXT NOT NULL,
    target_function       TEXT NOT NULL,
    package_digest        TEXT NOT NULL,
    formula_sha256        TEXT NOT NULL,
    source_sha256         TEXT NOT NULL DEFAULT '',
    bytecode_grounded     INTEGER NOT NULL CHECK (bytecode_grounded IN (0,1)),
    non_vacuous_state     TEXT NOT NULL CHECK (non_vacuous_state IN ('CONFIRMED_NON_VACUOUS','VACUOUS','UNCHECKED')),
    solver_family         TEXT NOT NULL CHECK (solver_family IN ('z3','cvc5')),
    sat_status            TEXT NOT NULL CHECK (sat_status IN ('SAT','UNSAT','UNKNOWN','TIMEOUT','ERROR')),
    witness_bcs           BLOB,
    rlimit_units          INTEGER NOT NULL DEFAULT 0,
    duration_ms           INTEGER NOT NULL DEFAULT 0,
    created_at_ms         INTEGER NOT NULL
) STRICT;

CREATE TABLE ipc_validation_queue (
    queue_id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id                   TEXT NOT NULL UNIQUE,
    property_id              TEXT NOT NULL,
    target_protocol          TEXT NOT NULL,
    target_module            TEXT NOT NULL,
    target_function          TEXT NOT NULL,
    package_digest           TEXT NOT NULL,
    checkpoint               INTEGER NOT NULL,
    primary_tool             TEXT NOT NULL,
    primary_family           TEXT NOT NULL,
    secondary_tool           TEXT,
    secondary_family         TEXT,
    witness_families_mask    INTEGER NOT NULL DEFAULT 0,
    non_vacuous_verified     INTEGER NOT NULL DEFAULT 0 CHECK (non_vacuous_verified IN (0,1)),
    bcs_tx_v1                BLOB,
    type_tags_bcs            BLOB,
    patched_control_tx_bcs   BLOB,
    status                   TEXT NOT NULL CHECK (status IN ('PENDING','CLAIMED','VERIFIED_E2','VERIFIED_E3','UNPROVEN','FALSIFIED','TIMEOUT','TOOL_UNAVAILABLE')),
    patched_control_executed INTEGER NOT NULL DEFAULT 0 CHECK (patched_control_executed IN (0,1)),
    patched_control          TEXT NOT NULL DEFAULT 'NOT_RUN' CHECK (patched_control IN ('NOT_RUN','ZERO_LOSS_PASS','REPRODUCED_FP','ERROR')),
    evidence_tier            TEXT NOT NULL DEFAULT 'E1' CHECK (evidence_tier IN ('E1','E2','E3','NONE')),
    net_delta_usd            REAL NOT NULL DEFAULT 0.0,
    patched_profit_usd       REAL,
    bayes_confidence         REAL NOT NULL DEFAULT 0.0,
    verifier_signoff         INTEGER NOT NULL DEFAULT 0 CHECK (verifier_signoff IN (0,1)),
    claimed_by               TEXT,
    lease_until_ms           INTEGER,
    created_at_ms            INTEGER NOT NULL,
    updated_at_ms            INTEGER NOT NULL
) STRICT;
"""


def _init_bus(path: Path, jobs: list[tuple[str, str]], witnesses: list[str]) -> None:
    con = sqlite3.connect(str(path))
    con.executescript(SCHEMA_SQL)
    for job_id, tool in jobs:
        con.execute(
            """
            INSERT INTO ipc_validation_queue (
                job_id, property_id, target_protocol, target_module, target_function,
                package_digest, checkpoint, primary_tool, primary_family,
                status, evidence_tier, created_at_ms, updated_at_ms
            ) VALUES (?, 'P1', 'suilend', 'reserve', 'deposit', '0x1', 341905794, ?, 'STATIC', 'PENDING', 'E1', 1000, 1000)
            """,
            (job_id, tool),
        )
    for wid in witnesses:
        con.execute(
            """
            INSERT INTO ipc_smt_witnesses (
                witness_id, property_id, target_module, target_function, package_digest,
                formula_sha256, bytecode_grounded, non_vacuous_state, solver_family,
                sat_status, created_at_ms
            ) VALUES (?, 'P1', 'reserve', 'deposit', '0x1', 'abc', 1, 'CONFIRMED_NON_VACUOUS', 'z3', 'SAT', 1000)
            """,
            (wid,),
        )
    con.commit()
    con.close()


def _merge_in_python(target: Path, peer: Path) -> None:
    """Execute the exact SQLite ATTACH union-merge logic embedded in shadow_vm_bridge_sync.sh."""
    tables = {
        "ipc_validation_queue": {"queue_id"},
        "ipc_smt_witnesses": set(),
    }
    con = sqlite3.connect(str(target), timeout=30.0)
    try:
        con.execute("PRAGMA busy_timeout=15000;")
        con.execute("ATTACH DATABASE ? AS peer", (str(peer),))
        for tbl, excl in tables.items():
            mc = [r[1] for r in con.execute(f"PRAGMA main.table_info({tbl})").fetchall()]
            pc = [r[1] for r in con.execute(f"PRAGMA peer.table_info({tbl})").fetchall()]
            shared = [c for c in mc if c in pc and c not in excl]
            csql = ", ".join(f'"{c}"' for c in shared)
            con.execute(f"INSERT OR IGNORE INTO main.{tbl} ({csql}) SELECT {csql} FROM peer.{tbl}")
        con.commit()
        con.execute("DETACH DATABASE peer")
    finally:
        con.close()


def test_bridge_script_excludes_multi_writer_files_and_uses_backup():
    text = SCRIPT_PATH.read_text(encoding="utf-8")
    assert "--exclude=shadow_ipc_bus.sqlite3" in text
    assert "--exclude=shadow_ipc_bus.sqlite3-wal" in text
    assert "--exclude=shadow_ipc_bus.sqlite3-shm" in text
    assert "--exclude=kuzu_l2_w1_w10.arrow" in text
    assert "--exclude=static_kuzu_facts.jsonl" in text
    assert ".backup" in text
    assert "INSERT OR IGNORE INTO main." in text
    assert "static_kuzu_facts.vm2.jsonl" in text
    assert "flock -n" in text
    bash_candidates = [
        r"C:\Program Files\Git\bin\bash.exe",
        shutil.which("bash") or "",
    ]
    bash = next((b for b in bash_candidates if b and Path(b).is_file()), None)
    if bash and "system32\\bash" not in bash.lower():
        proc = subprocess.run([bash, "-n", str(SCRIPT_PATH)], capture_output=True, text=True)
        assert proc.returncode == 0, proc.stderr


def test_sqlite_union_merge_preserves_both_sides_without_queue_id_collision(tmp_path: Path):
    vm1_db = tmp_path / "vm1.sqlite3"
    vm2_db = tmp_path / "vm2.sqlite3"
    # Both start with queue_id=1 for DIFFERENT job_ids -> must not collide!
    _init_bus(vm1_db, [("JOB-EXEC-VM1-1", "Movy"), ("SHARED-1", "Movy")], ["W-VM1-1", "W-SHARED"])
    _init_bus(vm2_db, [("STATIC-Skry-1", "Skry"), ("SHARED-1", "Skry")], ["W-VM2-1", "W-SHARED"])

    # Bidirectional merge twice (idempotency check)
    for _ in range(2):
        _merge_in_python(vm1_db, vm2_db)
        _merge_in_python(vm2_db, vm1_db)

    for db in (vm1_db, vm2_db):
        con = sqlite3.connect(str(db))
        assert con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        jobs = sorted(r[0] for r in con.execute("SELECT job_id FROM ipc_validation_queue").fetchall())
        wits = sorted(r[0] for r in con.execute("SELECT witness_id FROM ipc_smt_witnesses").fetchall())
        con.close()
        assert jobs == ["JOB-EXEC-VM1-1", "SHARED-1", "STATIC-Skry-1"]
        assert wits == ["W-SHARED", "W-VM1-1", "W-VM2-1"]
