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


def _require_working_ladybug_native() -> None:
    """Honest native prerequisite guard (same contract as the pkg161 suite).

    The observation event chain runs the real LadybugDB depth worker
    subprocess; a green run requires the WORKTREE venv interpreter
    (Python 3.12, bundled _lbug).  On an interpreter whose bundled _lbug
    cannot load, the PRODUCTION code correctly fails closed with
    GRAPH_COMMIT_FAILED -- such runs SKIP here with the exact remedy instead
    of failing confusingly mid-suite (pytest exit 5 = NO_TESTS_RAN is the
    expected prerequisite signal, never a silent green).
    """
    import tempfile

    try:
        import ladybug

        probe = Path(tempfile.mkdtemp(prefix="pkg162_lbug_probe_")) / "probe.lbug"
        db = ladybug.Database(str(probe))
        db.close()
    except Exception as exc:  # pragma: no cover - environment prerequisite
        pytest.skip(
            "LadybugDB native prerequisite unavailable in this interpreter "
            f"({type(exc).__name__}: {exc}). Reproducible green run: "
            "C:/Users/User/Desktop/Shadow1-openclaw-wt/.venv/Scripts/python.exe "
            "-m pytest tests/test_pkg162_ranker_integration_prep.py -q (Python 3.12 "
            "worktree venv, bundled _lbug).",
            allow_module_level=True,
        )


_require_working_ladybug_native()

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
    # the run receipt carries the observation's OWN identity -- matching the
    # current target provenance (checkpoint + digest) exactly
    _receipt_for(ipc, "run-skry-1", checkpoint=341905794, package_digest="d" * 64)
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
    # full observation identity present (receipt) + live control row: the
    # ONLY remaining reason not to reward is the missing real subtool
    # provenance
    _bus_with_control_row(ipc)
    _receipt_for(ipc, "run-movy-1", checkpoint=341905794, package_digest="d" * 64)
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




@pytest.mark.parametrize("control_checkpoint,control_digest", [
    (None, None),      # control row missing entirely
    (0, "d" * 64),     # control row present, current generation missing (0)
    (341905795, ""),   # control row present, current digest missing
])
def test_ranker_complete_receipt_but_missing_current_anchor_blocks_reward(
    tmp_path, monkeypatch, control_checkpoint, control_digest
):
    """PKG161-ASTRA-RANKER-NO-GO NEGATIVE: a COMPLETE receipt identity alone
    is not enough -- a positive reward additionally needs the complete
    CURRENT comparison anchor.  Missing control row, missing current
    generation OR missing current digest -> accounted refusal, no pull."""
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem = tmp_path / "mem"
    mem.mkdir()
    source = tmp_path / "anchor.py"
    source.write_text("# complete receipt, broken anchor\n", encoding="utf-8")
    _write_observation(ipc, source, run_id="run-anchor-1", reward="CLASS2_COVERAGE", delta=16.0)
    con = sqlite3.connect(str(ipc / BUS_NAME))
    try:
        con.execute("UPDATE ipc_framework_observations SET framework_id=? WHERE run_id=?",
                    ("Skry_TreeSitter_CPG", "run-anchor-1"))
        con.commit()
    finally:
        con.close()
    # complete observation identity from the receipt ...
    _receipt_for(ipc, "run-anchor-1", checkpoint=341905795, package_digest="d" * 64)
    # ... but a broken/missing CURRENT anchor
    if not (control_checkpoint is None and control_digest is None):
        _bus_with_control_row(
            ipc, checkpoint=int(control_checkpoint or 0),
            package_digest=str(control_digest or ""),
        )
    _seed_pool_arm(ipc, "Skry_TreeSitter_CPG")

    monkeypatch.setenv("SHADOW_ENABLE_OBSERVATION_RANKER", "1")
    res = sumg.process_framework_observation_event(
        ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-anchor-1"
    )
    assert res["status"] in ("PROCESSED", "REPROCESSED")
    ranker = res["reward_forwarding"]["ranker"]
    # NEGATIVE: complete receipt, broken anchor -> no positive reward
    assert ranker["status"] == "CURRENT_ANCHOR_MISSING_NO_POSITIVE_REWARD"
    assert ranker["reward"] == 0.0
    state = load_persistent_bandit_state(ipc / UCB_STATE_NAME)
    assert not state.get("ucb1_scheduler_snapshot", {}).get("applied_run_ids")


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

def test_ranker_missing_identity_never_earns_positive_reward(tmp_path, monkeypatch):
    """PKG161-FINALREVIEW (3): without target provenance (generation/
    package_digest) AND without a run receipt, a positive reward class is
    refused with an accounted verdict -- never a silent drop or a reward."""
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem = tmp_path / "mem"
    mem.mkdir()
    source = tmp_path / "noid.py"
    source.write_text("# no identity observation\n", encoding="utf-8")
    _write_observation(ipc, source, run_id="run-noid-1", reward="CLASS2_COVERAGE", delta=32.0)
    _seed_pool_arm(ipc, "Movy_Concolic")
    # NEGATIVE: no ipc_movy_control row, no ipc_closed_loop_receipts row

    monkeypatch.setenv("SHADOW_ENABLE_OBSERVATION_RANKER", "1")
    res = sumg.process_framework_observation_event(
        ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-noid-1"
    )
    assert res["status"] in ("PROCESSED", "REPROCESSED")
    ranker = res["reward_forwarding"]["ranker"]
    # SEMANTIC UPDATE (coordinator-verified contract): with BOTH the run
    # receipt and the current anchor missing, the differentiated anchor
    # status is reported first -- still NO positive reward and NO pull.
    assert ranker["status"] == "CURRENT_ANCHOR_MISSING_NO_POSITIVE_REWARD"
    assert ranker["reward"] == 0.0
    assert "current_control_row" in ranker["reason"]
    state = load_persistent_bandit_state(ipc / UCB_STATE_NAME)
    assert not state.get("ucb1_scheduler_snapshot", {}).get("applied_run_ids")


def _receipt_for(ipc: Path, run_id: str, checkpoint: int,
                 package_digest: str = "d" * 64) -> None:
    """Insert a post-binding receipt with three distinct identity fields:
    checkpoint_seq (generation), package_digest (target package), and
    snapshot_sha256 (generation snapshot).  The Rust writer adds the target
    package_digest in its explicit bind/readback step; it is not an alias for
    snapshot_sha256."""
    con = sqlite3.connect(str(ipc / BUS_NAME))
    try:
        con.execute(
            "CREATE TABLE IF NOT EXISTS ipc_closed_loop_receipts (run_id TEXT PRIMARY KEY,"
            " target TEXT NOT NULL, invariant_id TEXT NOT NULL, leontief_prior REAL NOT NULL,"
            " ucb_arm TEXT NOT NULL, verifier_family TEXT NOT NULL, verdict TEXT NOT NULL,"
            " patched_control TEXT NOT NULL, next_decision TEXT NOT NULL,"
            " payload_sha256 TEXT NOT NULL, recorded_at_ms INTEGER NOT NULL,"
            " generation_id TEXT NOT NULL DEFAULT '', snapshot_sha256 TEXT NOT NULL DEFAULT '',"
            " checkpoint_seq INTEGER NOT NULL DEFAULT 0,"
            " package_digest TEXT NOT NULL DEFAULT '') STRICT"
        )
        con.execute(
            "INSERT OR REPLACE INTO ipc_closed_loop_receipts VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, "cetus_clmm", "PROP-1", 0.1, "movy", "z3", "UNPROVEN",
             "NOT_RUN", "CONTINUE", "b" * 64, 1, "gen-x", "s" * 64, checkpoint,
             package_digest),
        )
        con.commit()
    finally:
        con.close()


def test_ranker_late_v1_behind_v2_generation_is_ignored(tmp_path, monkeypatch):
    """PKG161-FINALREVIEW (3) integration: the observation's OWN generation
    (run receipt) travels to the ranker; a late V1 observation whose receipt
    generation is OLDER than the live target generation is ignored by the
    ranker contract (no reward, no reset) while the current-generation
    observation is applied."""
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem = tmp_path / "mem"
    mem.mkdir()
    v1 = tmp_path / "late_v1.py"
    v1.write_text("# late v1 output\n", encoding="utf-8")
    v2 = tmp_path / "cur_v2.py"
    v2.write_text("# current v2 output\n", encoding="utf-8")
    _write_observation(ipc, v1, run_id="run-rank-v1", reward="CLASS2_COVERAGE", delta=16.0)
    _write_observation(ipc, v2, run_id="run-rank-v2", reward="CLASS2_COVERAGE", delta=16.0)
    con = sqlite3.connect(str(ipc / BUS_NAME))
    try:
        con.execute("UPDATE ipc_framework_observations SET framework_id=? WHERE run_id=?",
                    ("Skry_TreeSitter_CPG", "run-rank-v1"))
        con.execute("UPDATE ipc_framework_observations SET framework_id=? WHERE run_id=?",
                    ("Skry_TreeSitter_CPG", "run-rank-v2"))
        con.commit()
    finally:
        con.close()
    # live target generation = 341905795 (V2) with digest d*64; the V1
    # run's receipt is bound to the OLDER generation 341905794 (and an older
    # snapshot digest e*64)
    _bus_with_control_row(ipc, checkpoint=341905795)
    _receipt_for(ipc, "run-rank-v1", 341905794, package_digest="e" * 64)
    _receipt_for(ipc, "run-rank-v2", 341905795, package_digest="d" * 64)
    _seed_pool_arm(ipc, "Skry_TreeSitter_CPG")

    monkeypatch.setenv("SHADOW_ENABLE_OBSERVATION_RANKER", "1")
    late = sumg.process_framework_observation_event(
        ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-rank-v1"
    )
    assert late["status"] in ("PROCESSED", "REPROCESSED")
    # NEGATIVE: the late V1 observation behind the V2 generation is ignored
    # by the ranker -- no reward, no scheduler pull
    assert late["reward_forwarding"]["ranker"]["status"] == "LATE_GENERATION_IGNORED"
    assert late["reward_forwarding"]["ranker"]["reward"] == 0.0
    state = load_persistent_bandit_state(ipc / UCB_STATE_NAME)
    assert not state.get("ucb1_scheduler_snapshot", {}).get("applied_run_ids")

    current = sumg.process_framework_observation_event(
        ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-rank-v2"
    )
    assert current["reward_forwarding"]["ranker"]["status"] == "APPLIED"
    assert current["reward_forwarding"]["ranker"]["reward"] == 0.1375
    state2 = load_persistent_bandit_state(ipc / UCB_STATE_NAME)
    snap = state2["ucb1_scheduler_snapshot"]
    assert "run-rank-v2" in snap["applied_run_ids"]
    assert "run-rank-v1" not in snap["applied_run_ids"]
    assert snap["arms"]["Skry_TreeSitter_CPG"]["pulls"] == 1

def test_ranker_digest_rollback_same_generation_is_ignored(tmp_path, monkeypatch):
    """PKG161-KIMI-REREVIEW NEGATIVE: a digest ROLLBACK at the SAME checkpoint
    generation (receipt digest != current package digest) must NOT earn a
    reward -- the digest comparison is a real comparison against the live
    control row, never a self-comparison."""
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem = tmp_path / "mem"
    mem.mkdir()
    source = tmp_path / "rollback.py"
    source.write_text("# digest rollback observation\n", encoding="utf-8")
    _write_observation(ipc, source, run_id="run-rollback-1", reward="CLASS2_COVERAGE", delta=16.0)
    con = sqlite3.connect(str(ipc / BUS_NAME))
    try:
        con.execute("UPDATE ipc_framework_observations SET framework_id=? WHERE run_id=?",
                    ("Skry_TreeSitter_CPG", "run-rollback-1"))
        con.commit()
    finally:
        con.close()
    # SAME checkpoint generation, but the receipt's bound digest is the OLD
    # one (c*64) while the live control row carries the NEW digest (d*64)
    _bus_with_control_row(ipc, checkpoint=341905795)
    _receipt_for(ipc, "run-rollback-1", checkpoint=341905795, package_digest="c" * 64)
    _seed_pool_arm(ipc, "Skry_TreeSitter_CPG")

    monkeypatch.setenv("SHADOW_ENABLE_OBSERVATION_RANKER", "1")
    res = sumg.process_framework_observation_event(
        ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-rollback-1"
    )
    assert res["status"] in ("PROCESSED", "REPROCESSED")
    ranker = res["reward_forwarding"]["ranker"]
    # NEGATIVE: same generation, rolled-back digest -> no reward
    assert ranker["status"] == "LATE_GENERATION_IGNORED"
    assert "obs_digest != current_package_digest" in ranker["reason"]
    assert ranker["reward"] == 0.0
    state = load_persistent_bandit_state(ipc / UCB_STATE_NAME)
    assert not state.get("ucb1_scheduler_snapshot", {}).get("applied_run_ids")


@pytest.mark.parametrize("receipt_checkpoint,receipt_package_digest", [
    (0, "d" * 64),        # receipt present, generation missing (0)
    (341905795, ""),      # receipt present, digest missing
    (341905795, "short"), # receipt present, digest malformed (not 64-hex)
])
def test_ranker_partial_identity_never_earns_positive_reward(
    tmp_path, monkeypatch, receipt_checkpoint, receipt_package_digest
):
    """PKG161-KIMI-REREVIEW NEGATIVE: a positive reward needs BOTH identity
    features from the receipt; a missing generation OR a missing/malformed
    digest is accounted and refused."""
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    mem = tmp_path / "mem"
    mem.mkdir()
    source = tmp_path / "partial.py"
    source.write_text("# partial identity observation\n", encoding="utf-8")
    _write_observation(ipc, source, run_id="run-partial-1", reward="CLASS2_COVERAGE", delta=16.0)
    con = sqlite3.connect(str(ipc / BUS_NAME))
    try:
        con.execute("UPDATE ipc_framework_observations SET framework_id=? WHERE run_id=?",
                    ("Skry_TreeSitter_CPG", "run-partial-1"))
        con.commit()
    finally:
        con.close()
    _bus_with_control_row(ipc, checkpoint=341905795)
    _receipt_for(ipc, "run-partial-1", checkpoint=receipt_checkpoint, package_digest=receipt_package_digest)
    _seed_pool_arm(ipc, "Skry_TreeSitter_CPG")

    monkeypatch.setenv("SHADOW_ENABLE_OBSERVATION_RANKER", "1")
    res = sumg.process_framework_observation_event(
        ipc / BUS_NAME, mem, ipc_dir=ipc, run_id="run-partial-1"
    )
    assert res["status"] in ("PROCESSED", "REPROCESSED")
    ranker = res["reward_forwarding"]["ranker"]
    assert ranker["status"] == "IDENTITY_MISSING_NO_POSITIVE_REWARD"
    assert ranker["reward"] == 0.0
    state = load_persistent_bandit_state(ipc / UCB_STATE_NAME)
    assert not state.get("ucb1_scheduler_snapshot", {}).get("applied_run_ids")
