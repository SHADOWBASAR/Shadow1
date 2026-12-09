"""Regression tests for GCP Adaptive Strategy Switch, RamGuard, and CrashTriageQueue (OpenClaw Brief B)."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.movy_dual_solver_sync_orchestrator import (
    CrashTriageQueue,
    build_worker_launch_argv,
    can_spawn_movy_worker,
    check_system_resource_budget,
)
from scripts.shadow_movy_l0_l9_engine import (
    MovyOfflineEngine,
    RamGuard,
    StrategyPivotGuard,
)


def test_strategy_pivot_triggers_at_threshold(tmp_path: Path):
    guard = StrategyPivotGuard()
    # Scallop-style stagnation: 44,345 execs, 99.8% abort rate, 1 coverage hit
    assert guard.should_pivot(executions=44345, abort_rate=0.998, coverage_hits=1) is True
    assert guard.should_pivot(executions=1000, abort_rate=0.951, coverage_hits=5) is True

    # Deterministic rotation through all 4 strategies
    labels = [guard.get_next_strategy(i)["label"] for i in range(4)]
    assert labels == [
        "fn-filter-swap-borrow",
        "fn-filter-no-admin",
        "trace-init",
        "z3-seed-inject",
    ]
    assert guard.get_next_strategy(4)["label"] == "fn-filter-swap-borrow"

    # Integration with MovyOfflineEngine + eval.json + IPC emission
    runs_dir = tmp_path / "movy_runs"
    out_dir = runs_dir / "scallop_protocol" / "output_latest"
    out_dir.mkdir(parents=True)
    (out_dir / "eval.json").write_text(
        json.dumps({"executions_total": 44345, "abort_seeds": 44260, "coverage_hits": 1}),
        encoding="utf-8",
    )
    ipc_dir = tmp_path / "shm_ipc"
    engine = MovyOfflineEngine(
        workdir=str(tmp_path / "workdir"),
        ipc_dir=str(ipc_dir),
        movy_runs_dir=str(runs_dir),
        run_movy_campaigns=False,
    )
    res = engine.evaluate_and_apply_strategy_pivot("scallop_protocol")
    assert res["pivoted"] is True
    assert res["strategy_pivot_count"] == 1
    assert res["active_strategy_label"] == "fn-filter-swap-borrow"
    assert res["active_strategy_flags"] == ["--include-functions", "swap,borrow,flash"]

    pivot_log = ipc_dir / "strategy_pivots.jsonl"
    assert pivot_log.is_file()
    rows = [json.loads(line) for line in pivot_log.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 1
    assert rows[0]["type"] == "strategy_pivot"
    assert rows[0]["target"] == "scallop_protocol"
    assert rows[0]["new_strategy"] == "fn-filter-swap-borrow"

    # S8707 Path traversal must be blocked
    with pytest.raises(ValueError, match="Path traversal blocked"):
        StrategyPivotGuard._resolve_contained_ipc_path(str(ipc_dir), "../escape.jsonl")


def test_strategy_pivot_does_not_trigger_below_threshold():
    guard = StrategyPivotGuard()
    assert guard.should_pivot(executions=999, abort_rate=0.99, coverage_hits=1) is False
    assert guard.should_pivot(executions=5000, abort_rate=0.95, coverage_hits=1) is False
    assert guard.should_pivot(executions=5000, abort_rate=0.80, coverage_hits=0) is False
    assert guard.should_pivot(executions=5000, abort_rate=0.99, coverage_hits=6) is False


def test_ram_guard_blocks_above_cap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("SHADOW_MAX_MOVY_WORKERS", raising=False)
    monkeypatch.delenv("SHADOW_MIN_RAM_MB", raising=False)
    guard = RamGuard()

    healthy_meminfo = tmp_path / "meminfo_ok"
    healthy_meminfo.write_text("MemTotal:       65536000 kB\nMemAvailable:   32768000 kB\n", encoding="utf-8")
    allowed, reason = guard.can_spawn_worker(6, meminfo_path=str(healthy_meminfo))
    assert allowed is False
    assert "worker_cap" in reason

    low_meminfo = tmp_path / "meminfo_low"
    low_meminfo.write_text("MemTotal:       65536000 kB\nMemAvailable:    4096000 kB\n", encoding="utf-8")
    allowed_low, reason_low = guard.can_spawn_worker(2, meminfo_path=str(low_meminfo))
    assert allowed_low is False
    assert "ram_pressure" in reason_low

    budget = check_system_resource_budget(meminfo_path=str(low_meminfo))
    assert budget["ram_avail_mb"] == 4000
    assert budget["within_budget"] is False


def test_ram_guard_allows_below_cap(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("SHADOW_MAX_MOVY_WORKERS", raising=False)
    monkeypatch.delenv("SHADOW_MIN_RAM_MB", raising=False)
    guard = RamGuard()

    healthy_meminfo = tmp_path / "meminfo_ok"
    healthy_meminfo.write_text("MemTotal:       65536000 kB\nMemAvailable:   24576000 kB\n", encoding="utf-8")
    allowed, reason = guard.can_spawn_worker(5, meminfo_path=str(healthy_meminfo))
    assert allowed is True
    assert reason == "ok"

    orch_allowed, orch_reason = can_spawn_movy_worker(5, meminfo_path=str(healthy_meminfo))
    assert orch_allowed is True
    assert orch_reason == "ok"


def test_crash_dedup_removes_duplicates(tmp_path: Path):
    crashes_a = tmp_path / "cetus" / "crashes"
    crashes_b = tmp_path / "deepbook" / "crashes"
    crashes_a.mkdir(parents=True)
    crashes_b.mkdir(parents=True)

    # Identical .crash bytes -> deduplicated to 1
    (crashes_a / "id_001.crash").write_bytes(b"ABORT_LOC=pool::swap|ORACLE=Solvency|BCS=01020304")
    (crashes_a / "id_002.crash").write_bytes(b"ABORT_LOC=pool::swap|ORACLE=Solvency|BCS=01020304")
    (crashes_a / "id_003.crash").write_bytes(b"ABORT_LOC=pool::flash|ORACLE=HotPotato|BCS=99887766")

    # Identical structured JSON crash payloads -> deduplicated to 1
    json_payload = {
        "sequence": {"commands": [{"Call": {"module": "book", "function": "match"}}]},
        "outcome": {"findings": [{"oracle": "PrecisionLossOracle", "extra": {"line": 42}}]},
    }
    (crashes_b / "c1.json").write_text(json.dumps(json_payload), encoding="utf-8")
    (crashes_b / "c2.json").write_text(json.dumps(json_payload), encoding="utf-8")

    queue = CrashTriageQueue()
    unique = queue.deduplicate_crashes([str(crashes_a), str(crashes_b)])
    assert len(unique) == 3
    assert all(item["evidence_tier"] == "E1_CANDIDATE" for item in unique)

    ipc_dir = tmp_path / "ipc"
    enq = queue.enqueue_top_candidates(unique, ipc_root=str(ipc_dir))
    assert enq["enqueued_count"] == 3
    assert enq["evidence_tier"] == "E1_CANDIDATE"
    # Re-enqueueing same candidates is idempotent
    enq2 = queue.enqueue_top_candidates(unique, ipc_root=str(ipc_dir))
    assert enq2["enqueued_count"] == 0


def test_e2_requires_two_solver_families(tmp_path: Path):
    db_path = tmp_path / "asi_arch_memory.db"
    queue = CrashTriageQueue()

    # 1 family -> ValueError
    with pytest.raises(ValueError, match="2 independent solver families"):
        queue.record_e2_verified("abc123def456", ["z3"], str(db_path))

    # Same family duplicated -> still 1 unique family -> ValueError
    with pytest.raises(ValueError, match="2 independent solver families"):
        queue.record_e2_verified("abc123def456", ["z3", "Z3"], str(db_path))

    # Missing patched negative control -> ValueError
    with pytest.raises(ValueError, match="patched negative control"):
        queue.record_e2_verified(
            "abc123def456",
            ["z3", "cvc5"],
            str(db_path),
            patched_negative_control_passed=False,
        )

    # Valid E2: 2 independent solver families + patched negative control
    rec = queue.record_e2_verified("abc123def456", ["z3", "cvc5"], str(db_path))
    assert rec["pattern_code"] == "E2_VERIFIED"
    assert rec["solver_family"] == "cvc5+z3"

    # Strict cognee_telemetry_events schema check: NO 'framework' column!
    with sqlite3.connect(str(db_path)) as conn:
        cols = [row[1] for row in conn.execute("PRAGMA table_info(cognee_telemetry_events)").fetchall()]
        assert cols == [
            "event_id",
            "exec_id",
            "tool_name",
            "solver_family",
            "property_id",
            "pattern_code",
            "execution_status",
            "property_status",
            "is_false_positive",
            "harness_fix",
            "created_at",
        ]
        assert "framework" not in cols
        row_count = conn.execute("SELECT COUNT(*) FROM cognee_telemetry_events").fetchone()[0]
        assert row_count == 1


def test_triage_queue_does_not_reset_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import shutil

    def _forbid_rmtree(*_args, **_kwargs):
        raise AssertionError("shutil.rmtree must NEVER be called!")

    monkeypatch.setattr(shutil, "rmtree", _forbid_rmtree)

    db_path = tmp_path / "existing.db"
    with sqlite3.connect(str(db_path)) as conn:
        CrashTriageQueue._ensure_cognee_table(conn)
        conn.execute(
            """
            INSERT INTO cognee_telemetry_events
               (event_id, exec_id, tool_name, solver_family, property_id, pattern_code,
                execution_status, property_status, is_false_positive, harness_fix, created_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """,
            ("preexisting-1", "exec-0", "sui_prover", "boogie", "P0", "EXISTING", "CONFIRMED", "VERIFIED", 0, "", 1000),
        )
        conn.commit()

    queue = CrashTriageQueue()
    queue.record_e2_verified("dedup9999", ["z3", "boogie"], str(db_path))

    # E3 must also refuse ungrounded / sub-$100 / unverified promotions
    with pytest.raises(ValueError, match="> \\$100"):
        queue.record_e3_replayed(
            "dedup9999",
            str(db_path),
            checkpoint_replay_ok=True,
            net_extraction_usd=50.0,
            patched_control_passed=True,
            verifier_reported=True,
        )

    with sqlite3.connect(str(db_path)) as conn:
        rows = conn.execute("SELECT event_id, pattern_code FROM cognee_telemetry_events ORDER BY created_at").fetchall()
        assert len(rows) == 2
        assert rows[0] == ("preexisting-1", "EXISTING")
        assert rows[1][1] == "E2_VERIFIED"


def test_build_worker_launch_argv_applies_strategy_pivot_flags(tmp_path: Path):
    ipc_dir = tmp_path / "ipc"
    ipc_dir.mkdir(parents=True)
    (ipc_dir / "movy_control_scallop_protocol.json").write_text(
        json.dumps({"active_strategy_flags": ["--include-functions", "swap,borrow,flash"]}),
        encoding="utf-8",
    )
    argv = build_worker_launch_argv(
        "scallop_protocol",
        "/usr/local/bin/movy sui fuzz -o /tmp_out/scallop_protocol/output_latest --time-limit 86400",
        ipc_dir=str(ipc_dir),
    )
    assert "--include-functions" in argv
    idx = argv.index("--include-functions")
    assert argv[idx + 1] == "swap,borrow,flash"
