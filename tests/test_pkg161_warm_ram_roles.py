"""PKG-161 STAGE-B: warm-RAM long-lived Movy roles, event-only rotation, and the
hard model_specs_quarantine exclusion from prover discovery/execution.

Contract sources (masterplan 2026-12-28 22:18 + live ps 22:15):
- NO hardcoded timer rotation: SHADOW_WORKER_ROTATION_SECS=1800/14400 never kills a
  worker; the 30-45+ GiB warm RocksCachedStore/LibAFL corpus in RSS survives.
- Process changes ONLY on real AntiLoop/Sophia events (hypothesis falsified or
  exhausted) via falsified_recombinations.json / movy_rotation_events.json.
- Live in-memory control updates (ipc_movy_control, 50-cycle hook in sui_fuzz.rs)
  never trigger a respawn: worker identity is argv/anchor-based, not control-based.
- VM1 = all 10 Movy subcommands, long-lived; VM2 = 0x Movy (covered by pkg160 suite).
- model_specs_quarantine is never executed by the prover (vm_execution_bridge.rs
  chokepoint gate); only real target_bound Move-2024 specs in prover_specs/ run.
- CLI flag discipline (defect_cluster_flag_profile handover, UCB-Writer-owned):
  --object-mapping only ever on movy sui test; the 4-step Pyth/Hermes prefix
  belongs to the PARALLAX PTB builder only.

No 6/6 or live-VM claim is made here (E2=0, E3=0, full_loop_accepted=false).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

import scripts.movy_dual_solver_sync_orchestrator as orch

import os
import threading
import time

REPO_ROOT = Path(__file__).resolve().parents[1]
ORCH_SRC = Path(orch.__file__).read_text(encoding="utf-8")
BRIDGE_SRC = (REPO_ROOT / "rust_controller" / "src" / "vm_execution_bridge.rs").read_text(
    encoding="utf-8", errors="ignore"
)


def _vm1_branch() -> str:
    m = re.search(
        r'elif node_role == "gcp_primary_multirole":(.*?)\n    elif node_role == "gcp_secondary_hybrid":',
        ORCH_SRC, re.S,
    )
    assert m, "VM1 branch not found"
    return m.group(1)


def _rotation_branch() -> str:
    m = re.search(r"elif rotation_enabled:(.*?)\n    else:\n        monitored_items = list\(TARGET_COMMANDS", ORCH_SRC, re.S)
    assert m, "generic rotation branch not found"
    return m.group(1)


# ---------------------------------------------------------------------------
# 1) No timer/cursor/etime kills - warm-RAM workers stay alive
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("rotation_secs", [1800, 14400])
def test_no_timer_kill_at_1800_or_14400(rotation_secs):
    """SHADOW_WORKER_ROTATION_SECS (1800 / 14400) must NEVER be a kill condition:
    neither the VM1 branch nor the generic rotation branch may gate a recycle on
    etime/rotation_interval_secs."""
    for branch in (_vm1_branch(), _rotation_branch()):
        assert "_gracefully_recycle_worker(" in branch  # graceful recycle exists ...
        # ... but ONLY event-gated: no etime/rotation-interval kill condition
        assert "etime_secs >=" not in branch, "timer-based kill condition still present"
        assert "rotation_interval_secs}}s" not in branch
        # the recycle reason is the real event, not a timer slice
        assert "event=antiloop_or_sophia" in branch


def test_warm_ram_worker_survives_without_event(tmp_path, monkeypatch):
    """A running fuzz worker is recycled ONLY when its target matches a real event;
    with no events, _target_matches_rotation_event is False for every target
    (the inline loop continues - the warm worker stays alive)."""
    monkeypatch.setattr(orch, "SHM_IPP" if False else "SHM_IPC", str(tmp_path))
    assert orch._movy_event_rotation_targets(str(tmp_path)) == {}
    for target in ("cetus_clmm", "deepbook", "triplet1_cetus_navi_deepbook"):
        assert orch._target_matches_rotation_event(target, set()) is False


def test_rlimit_as_zero_disables_any_artificial_ram_cap():
    """RLIMIT_AS_GB=0 (explicit opt-out) yields NO address-space cap; the warm
    30-45+ GiB store is never artificially capped."""
    assert orch._effective_worker_rlimit_as_gb(0.0, 28.0) == 0.0
    assert orch._effective_worker_rlimit_as_gb(0.0, 45.0) == 0.0


def test_worker_env_pins_stable_rocks_cache_dir(tmp_path, monkeypatch):
    """SHADOW_MOVY_ROCKS_CACHE_DIR (read by movy sui_fuzz.rs:627 / replay.rs:95) is
    passed through per target so the warm RocksCachedStore dir survives restarts;
    an operator override always wins."""
    monkeypatch.delenv("SHADOW_MOVY_ROCKS_CACHE_DIR", raising=False)
    monkeypatch.setattr(orch, "MOVY_RUNS", tmp_path.as_posix())
    env = orch.build_movy_worker_env({"PATH": "/x"}, target="cetus_clmm")
    assert env["SHADOW_MOVY_ROCKS_CACHE_DIR"].endswith("/cetus_clmm/rocks_cache")
    monkeypatch.setenv("SHADOW_MOVY_ROCKS_CACHE_DIR", "/srv/shadow/prod/rocks_global")
    env2 = orch.build_movy_worker_env({"PATH": "/x"}, target="cetus_clmm")
    assert env2["SHADOW_MOVY_ROCKS_CACHE_DIR"] == "/srv/shadow/prod/rocks_global"


# ---------------------------------------------------------------------------
# 2) Event-based rotation (AntiLoop / Sophia)
# ---------------------------------------------------------------------------

def test_event_rotation_reads_falsified_and_explicit_events(tmp_path, monkeypatch):
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    # falsified recombination (hypothesis falsified)
    (tmp_path / "falsified_recombinations.json").write_text(
        json.dumps({"falsified_slugs": ["triplet2_scallop_suilend_xoracle"]}),
        encoding="utf-8",
    )
    # explicit rotation event (hypothesis exhausted)
    (tmp_path / "movy_rotation_events.json").write_text(
        json.dumps({"events": [
            {"target": "kriya", "reason": "antiloop_exhausted", "epoch": 1},
        ]}),
        encoding="utf-8",
    )
    events = orch._movy_event_rotation_targets(str(tmp_path))
    assert events == {"triplet2_scallop_suilend_xoracle": 0, "kriya": 1}
    assert orch._target_matches_rotation_event("triplet2_scallop_suilend_xoracle", events)
    assert orch._target_matches_rotation_event("KRIYA", events)  # case-insensitive
    assert not orch._target_matches_rotation_event("deepbook", events)


def test_live_control_updates_never_trigger_respawn():
    """Live in-memory weight/seed updates arrive via ipc_movy_control /
    movy_control_<target>.json and movy own 50-cycle hook (sui_fuzz.rs) - the
    orchestrator must never respawn on control changes: worker identity matching
    is argv/anchor/output-dir based and ignores control files entirely."""
    identity_source = re.search(
        r"def _movy_process_anchor_matches.*?(?=\ndef )", ORCH_SRC, re.S
    )
    assert identity_source, "anchor matcher not found"
    assert "movy_control" not in identity_source.group(0)
    # the launch-argv builder reads movy_control_<target>.json ONLY to apply rotated
    # StrategyPivotGuard flags to a NEWLY spawned argv; it never feeds the running-
    # worker identity/anchor matching (no respawn on control updates)
    launch_builder = ORCH_SRC.split("def build_worker_launch_argv", 1)[1].split("\ndef ", 1)[0]
    assert "movy_control_" in launch_builder  # pivot flags for new spawns (documented)
    assert "_movy_process_anchor_matches" not in launch_builder


# ---------------------------------------------------------------------------
# 3) VM1 all-10-subcommands long-lived + VM2 0 Movy (regression anchors)
# ---------------------------------------------------------------------------

def test_vm1_branch_keeps_all_fixes():
    branch = _vm1_branch()
    for anchor in (
        "rank_and_rotate_movy_targets(",      # scored rotation planning
        "_normalize_vm1_worker_budgets(",     # honest budget clamps
        "_rotate_non_fuzz_pool_items(",       # nonfuzz rotator
        "_movy_event_rotation_targets(",      # event-only rotation
    ):
        assert anchor in branch, anchor


def test_vm2_zero_movy_unchanged():
    m = re.search(r'elif node_role == "azure_heavy_verifier":(.*?)\n    elif fuzz_limit == 0:', ORCH_SRC, re.S)
    assert m
    assert "monitored_items = []" in m.group(1)


# ---------------------------------------------------------------------------
# 4) model_specs_quarantine hard exclusion from prover execution
# ---------------------------------------------------------------------------

def test_quarantine_gate_at_prover_chokepoint():
    """vm_execution_bridge.rs: the single chokepoint run_sui_prover_cli_with_options
    refuses ANY quarantine package_path or companion BEFORE resolving/executing -
    typed skip result (exit_code 0 + QUARANTINE_EXCLUDED), never exit(2)/panic."""
    assert "pub fn path_is_quarantined_model_spec" in BRIDGE_SRC
    gate = re.search(
        r"pub async fn run_sui_prover_cli_with_options\(.*?\n    \}",
        BRIDGE_SRC, re.S,
    )
    assert gate, "chokepoint fn not found"
    body = gate.group(0)
    assert "path_is_quarantined_model_spec(package_path)" in body
    assert "QUARANTINE_EXCLUDED" in body
    # the gate precedes any spawn/resolve work
    assert body.index("path_is_quarantined_model_spec") < body.index("compute_package_source_sha256")
    # quarantined specs are still GENERATED (quarantine stays a sink) but never run
    assert "model_specs_quarantine" in BRIDGE_SRC.split("pub fn path_is_quarantined_model_spec", 1)[0]


def test_rust_quarantine_tests_exist_for_native_rebuild():
    """The native VM rebuild (Coordinator) runs these focused Rust tests - the
    Python side only asserts their presence and shape here (no local cargo)."""
    for anchor in (
        "fn test_pkg161_quarantine_model_specs_detected_and_refused",
        "fn test_pkg161_prover_never_executes_quarantine_paths",
        "#[tokio::test]",
    ):
        assert anchor in BRIDGE_SRC, anchor


# ---------------------------------------------------------------------------
# 5) CLI flag discipline (defect_cluster_flag_profile handover, UCB-Writer file)
# ---------------------------------------------------------------------------

def test_object_mapping_only_on_sui_test():
    """--object-mapping is attached ONLY inside the movy sui test builders
    (extended role commands); it never leaks into fuzz/fuzz-one/replay/trace.
    Documented handover to the UCB-Writer (unified_math_prob_core.py is NOT
    modified by this package): the 4-step Pyth/Hermes prefix belongs to the
    PARALLAX PTB builder only (0 exit=2 CLI errors)."""
    before, after = ORCH_SRC.split("def build_extended_movy_role_commands", 1)
    extended = after.split("\ndef ", 1)[0]
    # --object-mapping appears only within the extended (sui test) builder
    assert "--object-mapping" in extended
    assert "--object-mapping" not in before


# ---------------------------------------------------------------------------
# PKG-161-REVIEW-PRODUCTION-BLOCKERS: honest Thompson gate, strict event
# validation, recursive quarantine exclusion
# ---------------------------------------------------------------------------

def test_thompson_old_synthetic_callable_never_used():
    """The former select_parallel_worker_arms_thompson path with synthetic
    alpha=1+score / beta=1 priors is REMOVED: neither the callable nor the
    synthetic prior construction may appear in the orchestrator."""
    assert "select_parallel_worker_arms_thompson" not in ORCH_SRC
    assert '"alpha": 1.0 +' not in ORCH_SRC
    # the production path goes through the persistent-state gate instead
    assert "resolve_thompson_worker_mode" in ORCH_SRC
    assert "select_persistent_worker_arms" in ORCH_SRC


def test_thompson_gate_closed_without_valid_state(tmp_path, monkeypatch):
    """SHADOW_ENABLE_THOMPSON_WORKERS=1 with NO valid persistent bandit state:
    the gate closes fail-closed, the deterministic UCB slice stays in place
    (same active targets as with the flag off), and the rotation meta records
    the honest gate reason â€” no synthetic posterior, no crash."""
    monkeypatch.setattr(orch, "SHM_IPC", tmp_path.as_posix())
    monkeypatch.setenv("SHADOW_ENABLE_THOMPSON_WORKERS", "1")
    monkeypatch.delenv("SHADOW_THOMPSON_BANDIT_STATE", raising=False)
    monkeypatch.delenv("SHADOW_THOMPSON_SEED", raising=False)
    pool = {f"proto_{i}": f"movy sui fuzz -o {tmp_path.as_posix()}/o{i} --time-limit 60" for i in range(8)}
    state = tmp_path / "rot.json"
    slice_on, meta_on = orch.rank_and_rotate_movy_targets(
        pool, ipc_dir=tmp_path.as_posix(), max_workers=3, state_path=state,
        now_ts=1000.0, rotation_interval_secs=3600,
    )
    assert meta_on["thompson_selection"] == []
    assert meta_on["thompson_gate"]["enabled"] is False
    assert meta_on["thompson_gate"]["reason"], "gate must record the honest reason"
    assert len(slice_on) == 3
    # identical deterministic slice with the flag OFF (no state = no difference)
    state2 = tmp_path / "rot2.json"
    monkeypatch.delenv("SHADOW_ENABLE_THOMPSON_WORKERS", raising=False)
    slice_off, meta_off = orch.rank_and_rotate_movy_targets(
        pool, ipc_dir=tmp_path.as_posix(), max_workers=3, state_path=state2,
        now_ts=1000.0, rotation_interval_secs=3600,
    )
    assert [t for t, _ in slice_on] == [t for t, _ in slice_off]
    assert meta_off["thompson_gate"]["enabled"] is False


def test_thompson_uses_real_persistent_state_when_valid(tmp_path, monkeypatch):
    """With a REAL persistent bandit state (verified execution outcomes via the
    EventResetUcbBandit API), the gate opens and select_persistent_worker_arms
    runs with the arms' REAL alpha/beta posteriors â€” proven by the gate meta
    and a non-empty selection drawn from the pool."""
    pytest.importorskip("src.sui_audit_workflow.scheduler")
    from src.sui_audit_workflow.scheduler import EventResetUcbBandit

    state_file = tmp_path / "persistent_bandit_state.json"
    bandit = EventResetUcbBandit(state_path=state_file)
    bandit.register_arm("proto_0")
    bandit.register_arm("proto_1")
    # REAL verified execution outcomes: only verified commits update the
    # thompson_alpha/thompson_beta posteriors (scheduler.py contract)
    bandit.commit_execution_reward("proto_0", 0.8, "assign-a1", outcome_verified=True)
    bandit.commit_execution_reward("proto_1", 0.2, "assign-a2", outcome_verified=True)
    bandit.save_state()  # real persistent state with verified outcomes

    monkeypatch.setattr(orch, "SHM_IPC", tmp_path.as_posix())
    monkeypatch.setenv("SHADOW_ENABLE_THOMPSON_WORKERS", "1")
    monkeypatch.setenv("SHADOW_THOMPSON_BANDIT_STATE", str(state_file))
    pool = {f"proto_{i}": f"movy sui fuzz -o {tmp_path.as_posix()}/o{i} --time-limit 60" for i in range(4)}
    slice_sel, meta_sel = orch.rank_and_rotate_movy_targets(
        pool, ipc_dir=tmp_path.as_posix(), max_workers=2, state_path=tmp_path / "rot.json",
        now_ts=1000.0, rotation_interval_secs=3600,
    )
    gate = meta_sel["thompson_gate"]
    assert gate["enabled"] is True, f"valid state must open the gate: {gate}"
    # real posterior sampling ran: selection entries carry REAL arm stats
    assert meta_sel["thompson_selection"], "enabled gate must select via posteriors"
    arms = {e["arm_id"] for e in meta_sel["thompson_selection"]}
    assert arms <= set(pool)


def test_event_rotation_strict_negative_cases(tmp_path, monkeypatch):
    """PKG-161-REVIEW: arbitrary strings, generic/short targets, wrong reasons,
    missing epochs, stale epochs and empty hypothesis ids NEVER rotate a worker."""
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    bad_entries = [
        "cetus_clmm",                                   # bare string: never rotates
        {"target": "cetus_clmm"},                      # missing reason + epoch
        {"target": "cetus_clmm", "reason": "timer_expired", "epoch": 1},   # wrong reason
        {"target": "cetus_clmm", "reason": "hypothesis_falsified"},        # missing epoch
        {"target": "cetus_clmm", "reason": "hypothesis_falsified", "epoch": 0},  # invalid epoch
        {"target": "all", "reason": "hypothesis_falsified", "epoch": 1},   # generic target
        {"target": "a", "reason": "hypothesis_falsified", "epoch": 1},     # too short
        {"target": "fuzz", "reason": "antiloop_exhausted", "epoch": 1},    # generic worker class
        {"target": "cetus_clmm", "reason": "hypothesis_falsified", "epoch": 1, "hypothesis_id": ""},  # empty hypothesis
        {"target": "*proto*", "reason": "hypothesis_falsified", "epoch": 1},  # wildcard-ish junk
    ]
    (tmp_path / "movy_rotation_events.json").write_text(
        json.dumps({"events": bad_entries}), encoding="utf-8"
    )
    events = orch._movy_event_rotation_targets(str(tmp_path))
    assert events == {}, f"no negative case may rotate, got {events}"
    # valid entry DOES rotate
    (tmp_path / "movy_rotation_events.json").write_text(
        json.dumps({"events": [
            {"target": "cetus_clmm", "reason": "hypothesis_falsified", "epoch": 2,
             "hypothesis_id": "H-42"},
        ]}), encoding="utf-8",
    )
    events_ok = orch._movy_event_rotation_targets(str(tmp_path))
    assert events_ok == {"cetus_clmm": 2}
    # stale epoch loses against the newest: only the CURRENT hypothesis rotates
    (tmp_path / "movy_rotation_events.json").write_text(
        json.dumps({"events": [
            {"target": "cetus_clmm", "reason": "hypothesis_falsified", "epoch": 5},
            {"target": "cetus_clmm", "reason": "hypothesis_falsified", "epoch": 2},  # stale
        ]}), encoding="utf-8",
    )
    assert orch._movy_event_rotation_targets(str(tmp_path)) == {"cetus_clmm": 5}


def test_event_rotation_exact_match_no_substring(tmp_path, monkeypatch):
    """Matching is EXACT (or explicit alias table) â€” never bidirectional
    substring: 'deep' events must not rotate 'deepbook' workers."""
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    (tmp_path / "movy_rotation_events.json").write_text(
        json.dumps({"events": [{"target": "deep", "reason": "antiloop_exhausted", "epoch": 1}]}),
        encoding="utf-8",
    )
    events = orch._movy_event_rotation_targets(str(tmp_path))
    assert not orch._target_matches_rotation_event("deepbook", events)
    assert not orch._target_matches_rotation_event("deep", set())  # empty set: never
    assert orch._target_matches_rotation_event("deep", events)     # exact works


def test_event_writer_side_marked_open():
    """The Sophia/exhausted event WRITER is not implemented by this package â€”
    the reader contract is ready, the writer side stays explicitly OPEN (never
    claimed as done)."""
    assert "OPEN" in orch._movy_event_rotation_targets.__doc__


def test_quarantine_recursive_exclusion_in_bridge():
    """Recursive quarantine protection in vm_execution_bridge.rs: (1) discovery
    prunes model_specs_quarantine at the root AND at every traversal level,
    (2) the subpackage spawn loop re-checks path_is_quarantined_model_spec
    before EVERY exec call (typed skip, no spawn, no exit 2), (3) exec itself
    refuses quarantine dirs as the last line of defense."""
    # discovery: root check + per-level prune
    disc = BRIDGE_SRC.split("pub fn discover_subpackages_with_move_toml", 1)[1].split("pub fn ", 1)[0]
    assert "path_is_quarantined_model_spec(root)" in disc
    assert "path_is_quarantined_model_spec(&p)" in disc
    # spawn loop: re-check before every exec call
    multi = BRIDGE_SRC.split("if subpackages.len() > 1 {", 1)[1].split("let target_dir =", 1)[0]
    assert "QUARANTINE_EXCLUDED_SUBPACKAGE" in multi
    assert multi.index("path_is_quarantined_model_spec(&sub)") < multi.index("exec_sui_prover_dir_with_options(&sub")
    # exec: last line of defense
    exec_fn = BRIDGE_SRC.split("async fn exec_sui_prover_dir_with_options", 1)[1].split("async fn ", 1)[0]
    assert "path_is_quarantined_model_spec(resolved_dir)" in exec_fn
    # Rust negative test for the native rebuild
    assert "fn test_pkg161_discovery_never_yields_nested_quarantine_packages" in BRIDGE_SRC


# ---------------------------------------------------------------------------
# PKG-161-CODERABBIT: event dedup, orphan-lock recovery, bounded mutex
# ---------------------------------------------------------------------------

def test_rotation_event_processed_marker_dedups(tmp_path, monkeypatch):
    """An event already acted on (target+epoch in the processed file) must not
    re-fire: the replacement worker of the same target is never recycled again
    by a stale event entry. A NEWER epoch for the same target re-arms it."""
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    (tmp_path / "movy_rotation_events.json").write_text(
        json.dumps({"events": [{"target": "kriya", "reason": "antiloop_exhausted", "epoch": 3}]}),
        encoding="utf-8",
    )
    assert orch._movy_event_rotation_targets(str(tmp_path)) == {"kriya": 3}
    orch._mark_rotation_event_processed("kriya", 3, str(tmp_path))
    # processed => the same (target, epoch) no longer rotates
    assert orch._movy_event_rotation_targets(str(tmp_path)) == {}
    # a NEWER epoch for the same target re-arms the event (current hypothesis)
    (tmp_path / "movy_rotation_events.json").write_text(
        json.dumps({"events": [{"target": "kriya", "reason": "antiloop_exhausted", "epoch": 4}]}),
        encoding="utf-8",
    )
    assert orch._movy_event_rotation_targets(str(tmp_path)) == {"kriya": 4}


def test_cold_lock_recovers_orphan_corrupt_lock_file(tmp_path, monkeypatch):
    """A claimant crash between exclusive-create and json.dump leaves an empty/
    corrupt lock file; the next claimant must recover it (remove under the
    recovery mutex and re-claim) instead of wedging into a permanent timeout."""
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    lock_path, _ = orch._cold_hydration_lock_paths(str(tmp_path))
    Path(lock_path).write_bytes(b"")  # orphaned: exists, but no valid owner JSON
    with orch.cold_hydration_lock(str(tmp_path), purpose="orphan_recovery", timeout_secs=5) as receipt:
        current = json.loads(Path(lock_path).read_text(encoding="utf-8"))
        assert current["owner_nonce"] == receipt["owner_nonce"]
    assert not os.path.isfile(lock_path)


def test_cold_hydration_mutex_wait_is_bounded(tmp_path, monkeypatch):
    """The recovery mutex acquisition is BOUNDED: while another holder keeps the
    mutex, a claimant with a short budget fails closed within that budget (the
    900s promise is never bypassed by an indefinite blocking wait)."""
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    lock_path, _ = orch._cold_hydration_lock_paths(str(tmp_path))
    release = threading.Event()

    def _holder():
        with orch._cold_hydration_recovery_mutex(lock_path, timeout_secs=5.0):
            release.wait(3.0)

    t = threading.Thread(target=_holder)
    t.start()
    time.sleep(0.3)  # holder owns the mutex
    started = time.monotonic()
    with pytest.raises(OSError):
        with orch._cold_hydration_recovery_mutex(lock_path, timeout_secs=0.5):
            raise AssertionError("must not acquire while held")
    waited = time.monotonic() - started
    assert waited < 2.5, f"bounded wait exceeded the budget: {waited:.2f}s"
    release.set()
    t.join(timeout=5.0)


def test_quarantine_check_covers_canonical_symlink_target():
    """Rust source contract (native rebuild runs the real test): the quarantine
    check canonicalizes existing paths so a symlink with an innocuous name that
    points INTO a model_specs_quarantine tree is refused too; the lexical check
    stays for not-yet-existing paths."""
    m = re.search(
        r"pub fn path_is_quarantined_model_spec.*?\n    \}",
        BRIDGE_SRC, re.S,
    )
    assert m, "quarantine check not found"
    body = m.group(0)
    assert "canonicalize()" in body
    assert "model_specs_quarantine" in body  # lexical check retained


def test_ladybug_worker_lock_root_derived_from_db_path():
    """Both ladybug writer ops (ingest_skry, sync_ladybug_graph) must derive the
    lock root from the DB PATH (per-store lock) â€” never from the caller's
    ipc_root, which split one store across two independent lock trees."""
    m = re.search(
        r'_LADYBUG_SUBPROC_WORKER_CODE = r"""(.*?)"""',
        Path(orch.__file__).read_text(encoding="utf-8"), re.S,
    )
    assert m, "embedded worker code not found"
    worker = m.group(1)
    assert "lock_root = Path(db_path).parent" in worker
    assert 'payload.get("ipc_root") or Path(db_path).parent' not in worker


def test_gql_injection_respects_fork_and_offline_modes(tmp_path, monkeypatch):
    """GQL injection applies the SAME conditions as the builders: no flag for a
    gRPC-only fork RPC, none for a warm offline snapshot, none under the
    builder-level kill switch SHADOW_DISABLE_GRAPHQL_DEPLOYMENT."""
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path))
    monkeypatch.delenv("SHADOW_MOVY_DISABLE_GQL_INJECTION", raising=False)
    base = (
        "/usr/local/bin/movy sui fuzz --exclude-modules 0x91::string_tools "
        "--flash-wrapper deepbook -r {rpc} -o {out} --time-limit 180"
    )
    # 1) gRPC-only local fork RPC: no injection
    argv = orch.build_worker_launch_argv(
        "deepbook", base.format(rpc="http://127.0.0.1:9002", out=str(tmp_path / "o")), ipc_dir=str(tmp_path)
    )
    assert "--graphql-deployment" not in argv
    # 2) builder-level kill switch: no injection even on a public RPC
    monkeypatch.setenv("SHADOW_DISABLE_GRAPHQL_DEPLOYMENT", "1")
    argv2 = orch.build_worker_launch_argv(
        "deepbook", base.format(rpc="http://rpc.prod.example:9000", out=str(tmp_path / "o")), ipc_dir=str(tmp_path)
    )
    assert "--graphql-deployment" not in argv2
    monkeypatch.delenv("SHADOW_DISABLE_GRAPHQL_DEPLOYMENT", raising=False)
    # 3) fully warm offline snapshot: no injection (offline mode preserved)
    monkeypatch.setenv("SHADOW_MOVY_OFFLINE_WARM_MODE", "1")
    warm = (tmp_path / "warm").as_posix()
    (Path(warm)).mkdir()
    (Path(warm) / "env.bin").write_bytes(b"w" * (65_536 + 1))
    (Path(warm) / "fuzz_meta.json").write_text(
        json.dumps({"checkpoint": orch.MAINNET_LATEST_CHECKPOINT}), encoding="utf-8"
    )
    argv3 = orch.build_worker_launch_argv(
        "deepbook", base.format(rpc="http://rpc.prod.example:9000", out=warm), ipc_dir=str(tmp_path)
    )
    assert "--graphql-deployment" not in argv3
    # 4) control: a public RPC WITHOUT warm snapshot still gets the flag
    monkeypatch.delenv("SHADOW_MOVY_OFFLINE_WARM_MODE", raising=False)
    argv4 = orch.build_worker_launch_argv(
        "deepbook", base.format(rpc="http://rpc.prod.example:9000", out=str(tmp_path / "o")), ipc_dir=str(tmp_path)
    )
    assert argv4.count("--graphql-deployment") == 1


def test_spawn_gate_enforces_class_budgets_source_contract():
    """Source contract: the spawn gate enforces per-class budgets against
    RUNNING workers (CLASS_BUDGET_FULL) in addition to the global budget."""
    m = re.search(
        r"class_gate_reason = None(.*?)THROTTLED_RESOURCE_BUDGET",
        Path(orch.__file__).read_text(encoding="utf-8"), re.S,
    )
    assert m, "class budget gate not found"
    gate = m.group(1)
    assert "running_of_class" in gate
    assert "CLASS_BUDGET_FULL_" in gate or "CLASS_BUDGET_FULL" in Path(orch.__file__).read_text(encoding="utf-8")


def test_running_workers_outside_plan_are_adopted_source_contract():
    """Source contract: warm workers outside the active slice stay monitored
    (ADOPTED_OUT_OF_PLAN) â€” the plan only decides new spawns."""
    src = Path(orch.__file__).read_text(encoding="utf-8")
    assert "ADOPTED_OUT_OF_PLAN" in src
    adoption = re.search(
        r"monitor ALL running workers.*?monitored_items\.append\(\(run_target, adopted_cmd\)\)",
        src, re.S,
    )
    assert adoption, "adoption block not found"