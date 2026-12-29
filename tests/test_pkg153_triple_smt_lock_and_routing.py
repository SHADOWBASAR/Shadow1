"""PKG-153A focused Python-only regression tests."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
from pathlib import Path
from unittest.mock import Mock

import pytest

from scripts import real_dual_solver_smt_racer as racer
from scripts import movy_dual_solver_sync_orchestrator as orchestrator
from edge_memory.tree_sitter_move_ingest import ladybug_writer_lock
from research.quality_atlas.release_learning import replay_reward_committed_events
from src.sui_audit_workflow.unified_math_prob_core import (
    defect_cluster_flag_profile,
    select_parallel_worker_arms_thompson,
)


def test_bitwuzla_optional_race_keeps_legacy_tuple_and_adds_third_result(tmp_path, monkeypatch):
    binary = tmp_path / "bitwuzla"
    binary.write_text("fixture", encoding="utf-8")
    binary.chmod(0o755)
    monkeypatch.setattr(racer, "BITWUZLA_BIN", str(binary))
    calls = []

    def fake_solver(argv, name):
        calls.append((argv, name))
        return {
            "solver": name,
            "status": "SAT",
            "elapsed_ms": 1.0,
            "returncode": 0,
            "witness_hex": ["#x" + "01" * 32],
            "witness_int": [],
            "raw_output": "sat",
        }

    monkeypatch.setattr(racer, "run_solver", fake_solver)
    legacy = racer.race_smt2("fixture.smt2", include_bitwuzla=True)
    assert len(legacy) == 2
    assert racer.LAST_THIRD_SOLVER["solver"] == "bitwuzla"
    triple = racer.race_smt2_triple("fixture.smt2")
    assert len(triple) == 3 and triple[2]["solver"] == "bitwuzla"
    assert any(name == "bitwuzla" for _argv, name in calls)


def test_grounded_race_emits_full_formula_sha256_and_bitwuzla_metadata(tmp_path, monkeypatch):
    queue = tmp_path / "grounded"
    queue.mkdir()
    smt = queue / "a.smt2"
    smt.write_text(
        ";; [BYTECODE_GROUNDED_SMT2] target=cetus_clmm module=math function=checked\n"
        "(set-logic QF_BV)\n(check-sat)\n",
        encoding="utf-8",
    )
    binary = tmp_path / "bitwuzla"
    binary.write_text("fixture", encoding="utf-8")
    binary.chmod(0o755)
    monkeypatch.setattr(racer, "BITWUZLA_BIN", str(binary))
    result = {
        "status": "SAT", "elapsed_ms": 1.0, "returncode": 0,
        "witness_hex": ["#x" + "01" * 32], "witness_int": [], "raw_output": "sat",
    }
    monkeypatch.setattr(
        racer,
        "_race_smt2_with_optional",
        lambda path, include_bitwuzla=False: (
            dict(result, solver="cvc5-test"),
            dict(result, solver="z3-test"),
            dict(result, solver="bitwuzla") if include_bitwuzla else None,
        ),
    )
    metrics = racer._empty_grounded_metrics("cvc5-test", "z3-test")
    racer.run_grounded_race_cycle(
        metrics, {},
        grounded_queue_dir=str(queue),
        shm_dir=str(tmp_path / "shm"),
        smt_dir=str(tmp_path / "legacy"),
        metrics_path=str(tmp_path / "metrics.json"),
        shm_witness_path=str(tmp_path / "witnesses.json"),
        movy_runs_dir=str(tmp_path / "runs"),
        include_bitwuzla=True,
        workers=1,
    )
    row = metrics["recent_races"][0]
    expected = hashlib.sha256(smt.read_bytes()).hexdigest()
    assert row["formula_sha256"] == expected
    assert len(row["formula_sha256"]) == 64
    assert row["smt_hash"] == expected[:16]
    assert row["bitwuzla"]["solver"] if "solver" in row["bitwuzla"] else row["bitwuzla"]["status"] == "SAT"
    assert metrics["triple_smt_enabled"] is True


def test_ladybug_lock_uses_canonical_name_and_bounded_timeout(tmp_path, monkeypatch):
    seen = []

    @contextlib.contextmanager
    def fake_flock(root, name, *, blocking):
        seen.append((root, name, blocking))
        yield False

    monkeypatch.setattr("edge_memory.tree_sitter_move_ingest.private_flock", fake_flock)
    with ladybug_writer_lock(tmp_path, timeout_secs=0.02, retry_interval_secs=0.001) as acquired:
        assert acquired is False
    assert seen and seen[0][1] == "ladybug_cpg_v27.write.lock"
    assert seen[0][2] is False


def test_ladybug_lock_releases_and_collects_after_batch(tmp_path, monkeypatch):
    @contextlib.contextmanager
    def fake_flock(root, name, *, blocking):
        yield True

    monkeypatch.setattr("edge_memory.tree_sitter_move_ingest.private_flock", fake_flock)
    collect = Mock()
    monkeypatch.setattr("edge_memory.tree_sitter_move_ingest.gc.collect", collect)
    with ladybug_writer_lock(tmp_path) as acquired:
        assert acquired is True
    collect.assert_called_once()


def test_poc_catalog_uses_data_root_not_staging(monkeypatch, tmp_path):
    monkeypatch.setenv("SHADOW_DATA_ROOT", str(tmp_path))
    assert orchestrator._resolve_poc_catalog_path() == str(
        tmp_path / "all_preserved_pocs_and_validated_findings.json"
    )
    assert "pkg148_deploy_d2461e05" not in orchestrator._resolve_poc_catalog_path()


def test_defect_cluster_matrix_covers_all_clusters_and_required_flags():
    for cluster in (*"ABCDEF", *(f"W{i}" for i in range(1, 12))):
        profile = defect_cluster_flag_profile(cluster)
        assert profile["cluster"] == cluster
        assert profile["movy_flags"]
        assert profile["sui_prover_flags"]
    assert "--include-functions" in defect_cluster_flag_profile("A1")["movy_flags"]
    assert "pyth_hermes_4step_prefix" in defect_cluster_flag_profile("W10")["parallax_ptb_synthesizer_flags"]
    assert "--pyth-vaa-prefix" not in defect_cluster_flag_profile("W10")["movy_flags"]
    assert "--no-bv-int-encoding" in defect_cluster_flag_profile("W11")["sui_prover_flags"]
    with pytest.raises(ValueError):
        defect_cluster_flag_profile("not-a-cluster")


def test_thompson_selection_is_unique_deterministic_and_ucb_led():
    candidates = [
        {"arm_id": "a", "mean": 0.2, "pulls": 2, "alpha": 2, "beta": 1},
        {"arm_id": "b", "mean": 0.4, "pulls": 1, "alpha": 3, "beta": 1},
        {"arm_id": "c", "mean": 0.1, "pulls": 4, "alpha": 1, "beta": 2},
        {"arm_id": "d", "mean": 0.3, "pulls": 3, "alpha": 2, "beta": 2},
    ]
    first = select_parallel_worker_arms_thompson(candidates, 3, rng_seed=42)
    second = select_parallel_worker_arms_thompson(candidates, 3, rng_seed=42)
    assert first == second
    assert len(first) == 3
    assert len({row["arm_id"] for row in first}) == 3
    assert first[0]["mode"] == "event_reset_ucb"
    assert first[0]["arm_id"] == "b"
    assert all(row["mode"] == "thompson_posterior_sample" for row in first[1:])


def test_rotation_thompson_opt_in_preserves_return_shape(tmp_path, monkeypatch):
    monkeypatch.setenv("SHADOW_ENABLE_THOMPSON_WORKERS", "1")
    monkeypatch.setenv("SHADOW_THOMPSON_SEED", "42")
    # PKG-161 Stage C / PKG161-REVIEW-UCB-VALIDATION: the production rotation
    # path samples Thompson posteriors ONLY from a REAL persistent bandit
    # state with verified execution outcomes (no synthetic production priors,
    # no gate weakening). The fixture therefore seeds a valid pkg161_v1 state
    # through the canonical idempotent RewardCommitted replay API - these are
    # honest fixture rewards for the three pool targets, clearly labelled as
    # test history, never production rewards.
    persistent_state = tmp_path / "persistent_bandit_state.json"
    replay_reward_committed_events(
        persistent_state,
        [
            {
                "event": "RewardCommitted",
                "arm_id": "alpha",
                "assignment_id": "pkg153-fixture-alpha-1",
                "reward": 0.8,
                "outcome_verified": True,
                "package_digest": "fixture-digest-alpha",
            },
            {
                "event": "RewardCommitted",
                "arm_id": "beta",
                "assignment_id": "pkg153-fixture-beta-1",
                "reward": 0.5,
                "outcome_verified": True,
                "package_digest": "fixture-digest-beta",
            },
            {
                "event": "RewardCommitted",
                "arm_id": "gamma",
                "assignment_id": "pkg153-fixture-gamma-1",
                "reward": 0.2,
                "outcome_verified": True,
                "package_digest": "fixture-digest-gamma",
            },
        ],
    )
    monkeypatch.setenv("SHADOW_THOMPSON_BANDIT_STATE", str(persistent_state))
    active, meta = orchestrator.rank_and_rotate_movy_targets(
        {"alpha": "cmd-a", "beta": "cmd-b", "gamma": "cmd-c"},
        ipc_dir=str(tmp_path),
        state_path=str(tmp_path / "rotation.json"),
        max_workers=2,
        now_ts=1000.0,
    )
    assert len(active) == 2
    assert len({target for target, _cmd in active}) == 2
    assert meta["thompson_selection"]
    assert meta["thompson_selection"][0]["mode"] == "event_reset_ucb"
    assert "ranked_order" in meta and "visit_counts" in meta
