"""PKG163 Algebra A/C production-wiring tests.

All stores and outputs are isolated tmp_path fixtures. No project database,
service, timer, chain transaction or productive activation is used.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import numpy as np
import pytest

import scripts.ops.cross_framework_orchestration_bridge as bridge
import scripts.ops.run_jetson_cuda_leontief_worker as worker
import scripts.ops.shadow_multi_graph_feedback_daemon as daemon
import src.sui_audit_workflow.unified_math_prob_core as math_core
from edge_memory.live_graph_analytics_and_sheaf_mutator import (
    verify_jetson_cusparse_sheaf_artifact,
)
from research.quality_atlas.release_learning import (
    compute_leontief_generation_id,
    write_canonical_leontief_sbf_and_arrow,
)
from src.sui_audit_workflow import petri_closure_engine as petri
from src.sui_audit_workflow.math_models import MarkovChainModel

CHECKPOINT = 341_905_794
COIN = "0xa::coin::Coin"
RECEIPT = "0xa::flash::Receipt"
ASH = "0xa::burn::Ash"
ADMIN = "0xa::auth::AdminCap"
DIGEST = "0x" + "1" * 64
SNAPSHOT = hashlib.sha256(b"pkg163-explicit-sheaf-fixture").hexdigest()


def _fn(name, effects, *, caps=(), hot=(), entry_public=True):
    return {
        "name": name,
        "entry_public": entry_public,
        "effects": [{"type": place, "delta": delta} for place, delta in effects],
        "required_caps": list(caps),
        "hot_potato_types": list(hot),
    }


def _document(*, guarded=False):
    functions = [
        _fn("withdraw", [(COIN, 1)], caps=[ADMIN] if guarded else []),
    ]
    return {
        "schema_version": "pkg163-petri-closure-input-v1",
        "signature_sets": [{
            "signature_id": "guarded" if guarded else "unguarded",
            "package_digest": DIGEST,
            "checkpoint": CHECKPOINT,
            "target_protocol": "fixture-vault",
            "target_module": "vault",
            "target_function": "withdraw",
            "target_type": COIN,
            "functions": functions,
            "steps": 2,
            "timeout_ms": 2000,
        }],
    }


def _bus(path: Path) -> None:
    con = sqlite3.connect(path)
    try:
        con.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE ipc_validation_queue (
            queue_id INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id TEXT NOT NULL UNIQUE,
            property_id TEXT NOT NULL,
            target_protocol TEXT NOT NULL,
            target_module TEXT NOT NULL,
            target_function TEXT NOT NULL,
            package_digest TEXT NOT NULL,
            checkpoint INTEGER NOT NULL,
            primary_tool TEXT NOT NULL,
            primary_family TEXT NOT NULL,
            secondary_tool TEXT,
            secondary_family TEXT,
            status TEXT NOT NULL,
            evidence_tier TEXT NOT NULL,
            bayes_confidence REAL NOT NULL,
            created_at_ms INTEGER NOT NULL,
            updated_at_ms INTEGER NOT NULL
        ) STRICT;
        CREATE TABLE ipc_smt_witnesses (
            witness_id TEXT PRIMARY KEY,
            target TEXT,
            verdict TEXT
        ) STRICT;
        """)
        con.commit()
    finally:
        con.close()


def test_qflia_contract_sequence_caps_and_hot_potato():
    unguarded = petri.z3_qflia_attack_sequence(
        _document()["signature_sets"][0]["functions"], COIN, steps=1
    )
    assert unguarded["verdict"] == "SOLUTION_FOUND"
    assert unguarded["sequence"] == ["withdraw"]
    assert unguarded["replay_verified"] is True
    mixed = _document()["signature_sets"][0]["functions"] + [
        _fn("guarded_but_unused", [(COIN, 1)], caps=[ADMIN])
    ]
    assert petri.z3_qflia_attack_sequence(mixed, COIN, steps=1)["sequence"] == ["withdraw"]

    guarded = petri.z3_qflia_attack_sequence(
        _document(guarded=True)["signature_sets"][0]["functions"], COIN, steps=1
    )
    assert guarded["verdict"] == "BOUNDED_NO_SOLUTION"

    flash = [
        _fn("borrow", [(COIN, 1), (RECEIPT, 1)], hot=[RECEIPT]),
        _fn("repay_receipt_only", [(RECEIPT, -1)], hot=[RECEIPT]),
    ]
    evasion = petri.z3_qflia_attack_sequence(flash, COIN, steps=2)
    assert evasion["verdict"] == "SOLUTION_FOUND"
    assert len(evasion["sequence"]) == 2
    assert evasion["final_marking"][RECEIPT] == 0

    burn = [_fn("burn", [(COIN, -1), (ASH, 1)])]
    assert petri.z3_qflia_attack_sequence(
        burn, ASH, {COIN: 1}, steps=2, target_min=1
    )["verdict"] == "SOLUTION_FOUND"
    # A second burn cannot be funded by one object; two Ash are unreachable.
    no_target = petri.z3_qflia_attack_sequence(
        burn, ASH, {COIN: 1}, steps=2, target_min=2
    )
    assert no_target["verdict"] == "BOUNDED_NO_SOLUTION"


def test_p_invariants_require_counterbooked_external_flows():
    asset = "0xa::vault::Asset"
    share = "0xa::vault::Share"
    reservoir = "0xa::vault::Reservoir"
    functions = [
        _fn("mint", [(asset, -1), (share, 1)]),
        _fn("redeem", [(share, -1), (asset, 1)]),
    ]
    external = [{
        "name": "external::deposit",
        "effects": [
            {"type": reservoir, "delta": -1},
            {"type": asset, "delta": 1},
        ],
    }]
    result = petri.p_invariant_analysis(functions, external)
    assert result["complete"] is True
    assert {asset: 1, share: 1, reservoir: 1} in result["invariants"]
    naked = petri.p_invariant_analysis(functions, [{
        "name": "external::faucet",
        "effects": [{"type": asset, "delta": 1}],
    }])
    assert all(asset not in invariant for invariant in naked["invariants"])


def test_writer_existing_reader_and_next_decision(tmp_path):
    bus = tmp_path / "shadow_ipc_bus.sqlite3"
    _bus(bus)
    cursor = {}
    daemon._wait_for_validation_queue_change(bus, cursor, timeout_secs=0.0)

    document = _document()
    written = petri.publish_petri_closure_document(
        document, bus, source="pytest-daemon-writer"
    )
    assert written["enqueued"] == 1
    assert written["candidate_count"] == 1
    job_id = written["job_ids"][0]

    observed = daemon._wait_for_validation_queue_change(bus, cursor, timeout_secs=0.0)
    assert observed["new_job_ids"] == [job_id]
    assert observed["ptb_candidate_job_ids"] == [job_id]
    trigger = daemon._prepare_ptb_verifier_trigger(observed, {})
    assert trigger["ptb_candidate_job_ids"] == [job_id]
    assert trigger["ptb_trigger_tools"] == ["Triple-SMT"]

    decisions = petri.read_petri_closure_next_decisions(bus, [job_id])
    assert decisions == [{
        "job_id": job_id,
        "status": "PENDING",
        "primary_tool": "Triple-SMT",
        "evidence_tier": "E1",
        "verdict": "SOLUTION_FOUND",
        "sequence": ["withdraw"],
        "next_decision": "RUN_CANONICAL_PTB_VERIFIER",
        "object_identity_proven": False,
        "mainnet_tx_count": 0,
    }]
    repeated = petri.publish_petri_closure_document(
        document, bus, source="pytest-daemon-writer"
    )
    assert repeated["enqueued"] == 0
    assert repeated["deduped"] == 1


def test_daemon_and_bridge_adapters_use_same_queue_contract(tmp_path):
    ipc = tmp_path / "ipc"
    memory = tmp_path / "memory"
    ipc.mkdir()
    memory.mkdir()
    bus = ipc / "shadow_ipc_bus.sqlite3"
    _bus(bus)
    signature_path = ipc / "petri_closure_signatures.json"
    signature_path.write_text(json.dumps(_document()), encoding="utf-8")

    missing = daemon._run_petri_closure_queue_step(tmp_path / "empty")
    assert missing["status"] == "MISSING_INPUT"
    from_daemon = daemon._run_petri_closure_queue_step(ipc)
    assert from_daemon["enqueued"] == 1
    assert from_daemon["analyses"][0]["evidence_tier"] == "E1"

    # A separate isolated bus exercises the real bridge entry point, including
    # its status writer, without touching any project graph or database.
    bridge_ipc = tmp_path / "bridge-ipc"
    bridge_memory = tmp_path / "bridge-memory"
    bridge_ipc.mkdir()
    bridge_memory.mkdir()
    _bus(bridge_ipc / "shadow_ipc_bus.sqlite3")
    result = bridge.run_cross_framework_bridge(
        node_id="pkg163-fixture",
        ipc_dir=bridge_ipc,
        memory_dir=bridge_memory,
        repo_root=tmp_path,
        max_enqueue=0,
        petri_signatures=signature_path,
    )
    assert result["status"] == "OK"
    assert result["petri_closure"]["enqueued"] == 1
    assert result["mainnet_tx_count"] == 0
    status = json.loads((bridge_ipc / "cross_framework_bridge_status.json").read_text())
    assert status["petri_closure"]["analyses"][0]["next_decision"] == "RUN_CANONICAL_PTB_VERIFIER"


def test_sparse_sheaf_staging_uses_real_csr_and_generation(tmp_path):
    generation = compute_leontief_generation_id(SNAPSHOT, CHECKPOINT)
    receipt = worker.write_sparse_sheaf_staging(
        tmp_path,
        row_offsets=np.array([0, 1, 2], dtype=np.int32),
        col_indices=np.array([1, 0], dtype=np.int32),
        values=np.array([0.25, 0.5], dtype=np.float64),
        section_values=np.array([1.0, 3.0]),
        sample_rhs=np.array([2.0, 4.0]),
        generation_id=generation,
        snapshot_sha256=SNAPSHOT,
        checkpoint_seq=CHECKPOINT,
        canonical_export_sha256="c" * 64,
        provenance="explicit_synthetic_csr_fixture",
    )
    assert receipt["generation_id"] == generation
    assert receipt["snapshot_sha256"] == SNAPSHOT
    assert receipt["canonical_generation_bound"] is True
    assert receipt["section_energy"] == pytest.approx(3.0)
    assert receipt["shape"] == [2, 2]
    assert receipt["nnz"] == 4
    assert receipt["cuda_sheaf_readback"] == "NOT_RUN"
    assert receipt["productive_activation"] is False
    artifact = Path(receipt["artifact_path"])
    assert artifact.parent == tmp_path / "sheaf_staging"
    blob = artifact.read_bytes()
    assert hashlib.sha256(blob).hexdigest() == receipt["artifact_digest"]
    verified = verify_jetson_cusparse_sheaf_artifact(blob, receipt["artifact_digest"])
    assert verified["valid"] is True
    np.testing.assert_allclose(
        np.asarray(verified["reconstructed_laplacian"].toarray()),
        [[0.75, -0.75], [-0.75, 0.75]],
        atol=1e-12,
    )
    on_disk = json.loads((artifact.parent / "sheaf_laplacian_receipt.json").read_text())
    assert on_disk["artifact_digest"] == receipt["artifact_digest"]
    with pytest.raises(ValueError, match="generation_id does not match"):
        worker.write_sparse_sheaf_staging(
            tmp_path / "bad-generation",
            row_offsets=np.array([0, 1, 2], dtype=np.int32),
            col_indices=np.array([1, 0], dtype=np.int32),
            values=np.array([0.25, 0.5]),
            section_values=np.array([1.0, 3.0]),
            sample_rhs=np.array([2.0, 4.0]),
            generation_id="stale-generation",
            snapshot_sha256=SNAPSHOT,
            checkpoint_seq=CHECKPOINT,
            canonical_export_sha256="c" * 64,
            provenance="explicit_synthetic_csr_fixture",
        )


def _write_canonical_export(root: Path):
    root.mkdir(parents=True)
    generation = compute_leontief_generation_id(SNAPSHOT, CHECKPOINT)
    row = {
        "target_key": "navi-prime::pool::swap",
        "doc_package_key": "navi-prime",
        "move_package_digest": DIGEST,
        "module_fn": "pool::swap",
        "primal_effort": 1.0,
        "adjoint_leverage": 2.0,
        "e1_prior_raw": 0.1,
        "spectral_radius_hat": 0.5,
        "kappa_cond": 2.0,
        "checkpoint_seq": CHECKPOINT,
        "generation_id": generation,
        "imported_at": "2026-12-29T00:00:00+00:00",
        "imported_at_unix": 1_800_000_000,
    }
    write_canonical_leontief_sbf_and_arrow(
        [row],
        arrow_path=root / "leontief_atlas_priors.arrow",
        sbf_path=root / "leontief_atlas_priors.sbf",
        json_compat_path=root / "leontief_atlas_priors.json",
        checkpoint_seq=CHECKPOINT,
        snapshot_sha256=SNAPSHOT,
        generation_id=generation,
    )
    return root / "leontief_atlas_priors.arrow", generation


def test_jetson_pipeline_emits_generation_bound_sheaf(tmp_path):
    canonical, generation = _write_canonical_export(tmp_path / "canonical")
    stage = tmp_path / "stage"
    result = worker.run_jetson_leontief_pipeline(
        output_dir=stage,
        max_iters=100,
        force_cpu=True,
        canonical_export=canonical,
        checkpoint_seq=CHECKPOINT,
    )
    sheaf = result["sparse_sheaf"]
    assert sheaf["generation_id"] == generation
    assert sheaf["snapshot_sha256"] == SNAPSHOT
    assert sheaf["canonical_generation_bound"] is True
    assert sheaf["cpu_reference_valid"] is True
    assert sheaf["cuda_sheaf_readback"] == "NOT_RUN"
    assert Path(sheaf["artifact_path"]).is_file()
    assert result["telemetry"]["sparse_sheaf"]["artifact_digest"] == sheaf["artifact_digest"]


def _explicit_math_fixture():
    a = np.array([[0.0, 0.20, 0.10], [0.10, 0.0, 0.15], [0.05, 0.10, 0.0]])
    direct = np.ones(3)
    costs = np.array([1.0, 1.1, 1.2])
    model = MarkovChainModel()
    transition = np.zeros((9, 9))
    transition[:7, :7] = model.Q
    transition[:7, 7:] = model.R
    transition[7, 7] = 1.0
    transition[8, 8] = 1.0
    return {
        "a_matrix": a.tolist(),
        "direct_weights": direct.tolist(),
        "cost_vector": costs.tolist(),
        "node_ids": ["a", "b", "c"],
        "hodge": {
            "B1": [[-1.0, 0.0, -1.0], [1.0, -1.0, 0.0], [0.0, 1.0, 1.0]],
            "f_obs": [1.0, 0.25, 0.75],
        },
        "supra_diim": {
            "a_liq": a.tolist(),
            "a_orc": (0.8 * a).tolist(),
            "a_obj": (0.6 * a).tolist(),
            "shock_u": np.concatenate([direct, 0.5 * direct, 0.25 * direct]).tolist(),
        },
        "eisenberg_noe": {
            "relative_liabilities_pi": [[0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [0.5, 0.0, 0.0]],
            "external_assets_e": [10.0, 20.0, 30.0],
            "total_obligations_p_bar": [120.0, 120.0, 120.0],
        },
        "woodbury": {"u_col": [0.01] * 3, "v_row": [0.02] * 3},
        "sink_barrier": {
            "sink_distances": [0.0, 1.0, float("inf")],
            "structural_targets_mask": [False, False, True],
        },
        "hdc": {"calibration_scores": [0.0, 0.05, 0.10, 0.15]},
        "copula": {
            "prior": 0.15, "sens1": 0.90, "fpr1": 0.10,
            "sens2": 0.90, "fpr2": 0.10,
            # rho_fpr deliberately unknown: no independence override.
        },
        "eckhardt_lee": {"recalls": [0.20, 0.25, 0.30], "rho": 0.10},
        "poisson": {"rate": 0.05, "t_start": 0.0, "t_end": 10.0},
        "markov": {"transition_matrix": transition.tolist()},
        "hawkes": {"mu": 0.1, "alpha": 0.8, "beta": 1.2, "event_times": [0.0, 0.5], "t": 1.0},
        "ou": {"theta": 0.15, "mu": 1.0, "sigma": 0.05, "x0": 1.0, "time_lag_sec": 2.0},
        "kelly": {"p": 0.60, "b": 2.0},
        "bellman": {
            "states": ["S0", "S1"],
            "actions": ["audit", "wait"],
            "transition_probs": [
                {"state": "S0", "action": "audit", "next_state": "S1", "probability": 1.0},
                {"state": "S0", "action": "wait", "next_state": "S0", "probability": 1.0},
                {"state": "S1", "action": "audit", "next_state": "S1", "probability": 1.0},
                {"state": "S1", "action": "wait", "next_state": "S0", "probability": 1.0},
            ],
            "rewards": [{"state": "S0", "action": "audit", "reward": 1.0}],
        },
    }


def test_math_cycle_has_no_synthetic_default_and_never_pins_rho():
    with pytest.raises(ValueError, match="missing_measured_input:a_matrix"):
        math_core.run_unified_math_prob_cycle()
    result = math_core.run_unified_math_prob_cycle(_explicit_math_fixture())
    assert result["status"] == "SUCCESS"
    assert result["input_mode"] == "provided"
    assert result["copula"]["rho_fpr"] is None
    assert result["copula"]["rho_fpr_known"] is False
    assert result["copula"]["gate_b_passed"] is False
    assert result["copula"]["joint_fpr"] == pytest.approx(0.10)
    json.dumps(result, allow_nan=False)


def test_daemon_math_adapter_requires_explicit_measurement_artifact(tmp_path):
    with pytest.raises(ValueError, match="missing_measured_input_file"):
        daemon._load_unified_math_measured_config(tmp_path)
    path = tmp_path / "unified_math_prob_inputs.json"
    path.write_text(json.dumps(_explicit_math_fixture()).replace("Infinity", "1e999"), encoding="utf-8")
    loaded = daemon._load_unified_math_measured_config(tmp_path)
    assert loaded["input_mode"] == "daemon_measured_input_artifact"
    assert loaded["measurement_input_path"] == str(path)
    assert loaded["measurement_sha256"] == hashlib.sha256(path.read_bytes()).hexdigest()
    assert "rho_fpr" not in loaded["copula"]
