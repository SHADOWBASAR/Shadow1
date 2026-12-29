"""PKG-162 ranker integration PREPARATION tests (no productive activation).

The observation->ranker bridge in edge_memory.sync_unified_multi_graph is
PREPARED but OFF by default (SHADOW_ENABLE_OBSERVATION_RANKER=1 activates it
only for these isolated tests / after coordinator review).  These tests prove
the prepared integration end-to-end on tmp stores: live pool_arms from the
persistent command-map state, target provenance from ipc_movy_control,
persistent seen_keys/UCB1 snapshot (restart-safe, retry without double
apply), full non-APPLIED accounting, and the default-OFF regression.

E2=0/E3=0/full_loop_accepted=false; tmp_path only (F-28).
"""

from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import edge_memory.sync_unified_multi_graph as sumg  # noqa: E402
from src.sui_audit_workflow.scheduler import (  # noqa: E402
    EventResetUcbBandit,
    ToolArm,
    load_persistent_bandit_state,
)

BUS_NAME = "shadow_ipc_bus.sqlite3"
UCB_STATE_NAME = "persistent_bandit_state.json"


def _write_observation(ipc_dir: Path, source: Path, *, run_id: str, reward: str,
                       delta: float, target: str = "cetus_clmm") -> None:
    """Same honest projection as the pkg161 suite (own copy so this module
    stays independent of that module's ladybug prerequisite guard)."""
    import hashlib
    import time

    res = sumg.project_framework_observation_arrow_wal(
        ipc_dir,
        {
            "run_id": run_id,
            "framework_id": "Movy_Concolic",
            "target_slug": target,
            "module_fn": "pool::swap",
            "defect_class": "oracle_lag",
            "reward_class": reward,
            "observed_delta": delta,
            "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            "observed_at_ms": int(time.time() * 1000),
        },
        source_path=source,
    )
    assert res["status"] == "OBSERVATION_PROJECTED", res


def _bus_with_control_row(ipc: Path, *, target: str = "cetus_clmm",
                          package_digest: str = "d" * 64, checkpoint: int = 341905794) -> None:
    con = sqlite3.connect(str(ipc / BUS_NAME))
    try:
        con.execute(
            "CREATE TABLE IF NOT EXISTS ipc_movy_control (target_name TEXT PRIMARY KEY,"
            " checkpoint INTEGER NOT NULL, package_digest TEXT NOT NULL) STRICT"
        )
        con.execute(
            "INSERT OR REPLACE INTO ipc_movy_control VALUES (?,?,?)",
            (target, checkpoint, package_digest),
        )
        con.commit()
    finally:
        con.close()


def _seed_pool_arm(ipc: Path, arm_id: str = "Skry_TreeSitter_CPG") -> None:
    # register the arm in the persistent orchestrator state (the live command
    # map) via the CANONICAL register_arm owner path -- an ungrounded replay
    # deliberately does NOT register an arm (fail-closed), so the pool seed
    # must use the registration API exactly like the planner does.
    bandit = EventResetUcbBandit(state_path=str(ipc / UCB_STATE_NAME))
    bandit.register_arm(arm_id, package_digest="")
    bandit.save_state(str(ipc / UCB_STATE_NAME))


def test_ranker_bridge_applies_with_live_pool_and_provenance(tmp_path, monkeypatch):
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem = tmp_path / "mem"
    mem.mkdir()
    source = tmp_path / "skry_obs.py"
    source.write_text("# skry observation output\n", encoding="utf-8")
    # framework_id = the LIVE arm/command name the Rust writer records
    _write_observation(ipc, source, run_id="run-skry-1", reward="CLASS2_COVERAGE",
                       delta=16.0, target="cetus_clmm")
    # rewrite the framework_id to the real command-map arm name
    con = sqlite3.connect(str(ipc / BUS_NAME))
    try:
        con.execute("UPDATE ipc_framework_observations SET framework_id=? WHERE run_id=?",
                    ("Skry_TreeSitter_CPG", "run-skry-1"))
        con.commit()
    finally:
        con.close()
    _bus_with_control_row(ipc)
    _seed_pool_arm(ipc, "Skry_TreeSitter_CPG")

    monkeypatch.setenv("SHADOW_ENABLE_OBSERVATION_RANKER", "1")
    res = sumg.process_framework_observation_event(
        ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-skry-1"
    )
    assert res["status"] in ("PROCESSED", "REPROCESSED")
    ranker = res["reward_forwarding"]["ranker"]
    assert ranker["status"] == "APPLIED"
    assert ranker["arm"] == "Skry_TreeSitter_CPG"
    assert ranker["reward"] == 0.1375  # 0.10 + 0.15 * (16/64)
    # LIVE inputs proven in the accounting
    assert ranker["pool_arms_count"] >= 1
    assert ranker["target_provenance"]["note"] == "live target provenance row"
    assert ranker["target_provenance"]["current_package_digest"] == "d" * 64
    # the UCB1 snapshot + applied_run_ids are persisted restart-safe
    state = load_persistent_bandit_state(ipc / UCB_STATE_NAME)
    snap = state["ucb1_scheduler_snapshot"]
    assert "run-skry-1" in snap["applied_run_ids"]
    assert snap["arms"]["Skry_TreeSitter_CPG"]["pulls"] == 1

    # crash/retry safety: reprocessing the same run_id never double-applies
    retry = sumg.process_framework_observation_event(
        ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-skry-1"
    )
    assert retry["status"] == "DUPLICATE"

    fresh = EventResetUcbBandit(state_path=str(ipc / UCB_STATE_NAME))
    assert fresh.ucb1_scheduler_snapshot["arms"]["Skry_TreeSitter_CPG"]["pulls"] == 1


def test_ranker_bridge_accounts_every_non_applied_verdict(tmp_path, monkeypatch):
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem = tmp_path / "mem"
    mem.mkdir()
    source = tmp_path / "movy_obs.py"
    source.write_text("# movy observation output\n", encoding="utf-8")
    # generic "movy" WITHOUT real subtool provenance -> UNRESOLVED (accounted)
    _write_observation(ipc, source, run_id="run-movy-1", reward="CLASS2_COVERAGE", delta=8.0)
    con = sqlite3.connect(str(ipc / BUS_NAME))
    try:
        con.execute("UPDATE ipc_framework_observations SET framework_id=? WHERE run_id=?",
                    ("movy", "run-movy-1"))
        con.commit()
    finally:
        con.close()
    _seed_pool_arm(ipc, "Movy_Concolic")

    monkeypatch.setenv("SHADOW_ENABLE_OBSERVATION_RANKER", "1")
    res = sumg.process_framework_observation_event(
        ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-movy-1"
    )
    assert res["status"] in ("PROCESSED", "REPROCESSED")
    ranker = res["reward_forwarding"]["ranker"]
    # NEGATIVE guard: no subtool provenance -> no reward, honest verdict
    assert ranker["status"] == "UNRESOLVED_MOVY_SUBTOOL"
    assert ranker["reward"] == 0.0
    # no scheduler snapshot was written (nothing applied)
    state = load_persistent_bandit_state(ipc / UCB_STATE_NAME)
    assert "run-movy-1" not in (state["ucb1_scheduler_snapshot"].get("applied_run_ids") or [])


def test_ranker_bridge_default_off_changes_nothing(tmp_path, monkeypatch):
    """Default-OFF regression: without the explicit env flag the observation
    chain runs exactly as before -- no ranker accounting key appears."""
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem = tmp_path / "mem"
    mem.mkdir()
    source = tmp_path / "off_obs.py"
    source.write_text("# default off observation\n", encoding="utf-8")
    _write_observation(ipc, source, run_id="run-off-1", reward="CLASS2_COVERAGE", delta=0.5)
    _seed_pool_arm(ipc, "Movy_Concolic")

    monkeypatch.delenv("SHADOW_ENABLE_OBSERVATION_RANKER", raising=False)
    res = sumg.process_framework_observation_event(
        ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-off-1"
    )
    assert res["status"] in ("PROCESSED", "REPROCESSED")
    assert "ranker" not in res["reward_forwarding"]
    state = load_persistent_bandit_state(ipc / UCB_STATE_NAME)
    assert not state.get("ucb1_scheduler_snapshot", {}).get("applied_run_ids")
