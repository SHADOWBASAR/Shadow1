"""PKG-20B regression tests:
1. Kùzu 64-dim Move AST/CFG/CPG/defect feature vectors (`CpgVectorNode`) + cosine similarity + live boost
2. Kùzu Fail-Closed (`COMPLETE` vs `WITHDRAWN_FAIL_CLOSED`, strict summary vs full-index separation)
3. Structured Pyth feed telemetry (`AUTH_REQUIRED_401`, `ONCHAIN_CHECKPOINT_341905794`, `HERMES_VERIFIED_VAA`)
4. Adaptive `shadow_oracle_<target>.move` invariant family rotation when `execs >= 10000 && crashes == 0`
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _write_sample_move_pkg(pkg_dir: Path, name: str, module_name: str, body: str) -> Path:
    src_dir = pkg_dir / "sources"
    src_dir.mkdir(parents=True, exist_ok=True)
    (pkg_dir / "Move.toml").write_text(
        f'[package]\nname = "{name}"\nversion = "0.0.1"\nedition = "2024.beta"\n',
        encoding="utf-8",
    )
    move_file = src_dir / f"{module_name}.move"
    move_file.write_text(body, encoding="utf-8")
    return pkg_dir


def test_pkg20_cpg_vectors_64dim_and_cosine_similarity_live_boost(tmp_path: Path) -> None:
    pytest.importorskip("kuzu")
    from edge_memory.kuzu_cpg_engine import (
        CPG_VECTOR_DIM,
        KuzuCpgEngine,
        compute_move_cpg_feature_vector,
    )
    from scripts.shadow_movy_l0_l9_engine import MovyOfflineEngine

    pkg_dir = _write_sample_move_pkg(
        tmp_path / "cetus_clmm",
        "cetus_clmm",
        "clmm_math",
        """
module cetus_clmm::clmm_math {
    public entry fun checked_shlw_swap(pool: &mut Pool, amount: u64, sqrt_price: u128): u128 {
        let shifted = (sqrt_price << 64) / (amount as u128);
        assert!(shifted > 0, 1);
        shifted
    }

    public fun helper_ping(val: u64): u64 {
        val + 1
    }
}
""",
    )

    # 1. Verify KuzuCpgEngine persists CpgVectorNode (FLOAT[64]) for CpgNodes & seed FunctionNode/DomainPatternNode
    cpg_db = tmp_path / "kuzu_cpg.db"
    eng = KuzuCpgEngine(db_path=str(cpg_db), reset_existing=True, read_only=False)
    try:
        res = eng.populate_ast_cfg_cpg_from_sources([str(pkg_dir)])
        assert res["status"] == "OK"
        assert res["cpg_vectors"] >= 2
        assert res["persisted_node_counts"]["CpgVectorNode"] >= 2

        q_rounding = compute_move_cpg_feature_vector(
            function_name="checked_shlw",
            target_name="cetus_clmm",
            code_text="checked_shlw bitshift rounding sqrt_price &mut Pool / <<",
            defect_tags="A1,B1,rounding,bitshift",
            taint_count=2,
            shared_writes_count=1,
            is_entry=True,
        )
        assert len(q_rounding) == CPG_VECTOR_DIM
        hits = eng.query_similar_cpg_functions(q_rounding, top_k=5)
        assert hits, "Expected cosine similarity hits from CpgVectorNode"
        assert hits[0]["function_name"] == "checked_shlw_swap"
        assert 0.35 <= hits[0]["similarity"] <= 1.0001
    finally:
        eng.close()

    l1_db = tmp_path / "kuzu_l1.db"
    l1_eng = KuzuCpgEngine(db_path=str(l1_db), reset_existing=True, read_only=False)
    try:
        seed_stats = l1_eng.populate_seed_data()
        assert seed_stats["cpg_vectors"] > 0
        q_oracle = compute_move_cpg_feature_vector(
            function_name="liquidate",
            target_name="suilend",
            code_text="oracle pyth price staleness liquidate collateral",
            defect_tags="E1,B4,oracle",
        )
        seed_hits = l1_eng.query_similar_cpg_functions(
            q_oracle, top_k=5, node_kinds=("DomainPatternNode", "FunctionNode")
        )
        assert seed_hits
        assert any(h["node_kind"] == "DomainPatternNode" for h in seed_hits)
    finally:
        l1_eng.close()

    # 2. Verify live Writer -> Kuzu Vectorstore -> Reader -> Next Decision (function_scores + movy_control)
    engine = MovyOfflineEngine(
        workdir=str(tmp_path / "work"),
        kuzu_db_path=str(tmp_path / "l2_db"),
        kuzu_cpg_db_path=str(tmp_path / "live_cpg.db"),
        shm_dir=str(tmp_path / "ipc"),
        search_paths=[str(tmp_path)],
        run_movy_campaigns=False,
    )
    engine.discover_packages()
    report = engine.execute_full_cycle()
    status_data = json.loads(Path(engine.movy_status_json).read_text(encoding="utf-8"))
    assert status_data["status"] == "ONLINE"
    assert status_data["index_status"] == "COMPLETE"
    non_triplet = report["autonomous_non_triplet"]
    assert non_triplet["kuzu_cpg_sync"]["cpg_vector_hits_count"] > 0

    ctrl_path = Path(engine.shm_dir) / "movy_control_cetus_clmm.json"
    assert ctrl_path.is_file()
    ctrl = json.loads(ctrl_path.read_text(encoding="utf-8"))
    assert ctrl["cpg_vector_boost_factor"] > 1.0
    assert len(ctrl["kuzu_vector_similarity_matches"]) > 0
    assert any("checked_shlw_swap" in k for k in ctrl["function_scores"])


def test_pkg20_kuzu_fail_closed_index_status_separation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from scripts.shadow_movy_l0_l9_engine import MovyOfflineEngine

    engine = MovyOfflineEngine(
        workdir=str(tmp_path / "work"),
        kuzu_db_path=str(tmp_path / "l2_db"),
        kuzu_cpg_db_path=str(tmp_path / "cpg.db"),
        shm_dir=str(tmp_path / "ipc"),
        search_paths=[],
        run_movy_campaigns=False,
    )
    # 1. Healthy COMPLETE publish
    healthy_rep = {
        "corpus_sha256": "abc123",
        "kuzu_schema_valid": True,
        "query_errors": {},
        "w_queries": {},
        "w1_w10_counts": {},
        "kuzu_edge_breakdown": {},
        "gate_b_verified_candidates": [],
        "gate_d_circuit_breaker": {"status": "CLOSED", "is_tripped": False, "telemetry_available": True},
    }

    def fake_publish_ok(w_q, digest):
        Path(engine.kuzu_w1_w10_index_json).write_text(
            json.dumps({"schema_version": 2, "corpus_sha256": digest, "stats": {"index_complete": True}}),
            encoding="utf-8",
        )

    monkeypatch.setattr(engine, "_publish_complete_index", fake_publish_ok)
    engine.export_ipc_telemetry(healthy_rep, 10, 20, 5, 1, 0, publish_index=True, publish_summary=True)
    ok_status = json.loads(Path(engine.movy_status_json).read_text(encoding="utf-8"))
    ok_summary = json.loads(Path(engine.kuzu_summary_json).read_text(encoding="utf-8"))
    assert ok_status["status"] == "ONLINE"
    assert ok_status["kuzu_index_complete"] is True
    assert ok_status["index_status"] == "COMPLETE"
    assert ok_status["summary_file"] == "kuzu_l2_summary.json"
    assert ok_status["full_index_file"] == "kuzu_l2_w1_w10_index.json"
    assert ok_status["full_index_present"] is True
    assert ok_summary["index_status"] == "COMPLETE"

    # 2. Fail-closed when _publish_complete_index writes nothing or fails: NEVER ONLINE when kuzu_index_complete == False
    monkeypatch.setattr(
        engine,
        "_publish_complete_index",
        lambda *_a, **_kw: (_ for _ in ()).throw(RuntimeError("index write failed")),
    )
    engine.export_ipc_telemetry(healthy_rep, 10, 20, 5, 1, 0, publish_index=True, publish_summary=True)
    fail_status = json.loads(Path(engine.movy_status_json).read_text(encoding="utf-8"))
    fail_summary = json.loads(Path(engine.kuzu_summary_json).read_text(encoding="utf-8"))
    assert fail_status["kuzu_index_complete"] is False
    assert fail_status["status"] == "DEGRADED"
    assert fail_status["status"] != "ONLINE"
    assert fail_status["index_status"] == "WITHDRAWN_FAIL_CLOSED"
    assert fail_status["full_index_present"] is False
    assert fail_summary["index_status"] == "WITHDRAWN_FAIL_CLOSED"
    assert not Path(engine.kuzu_w1_w10_index_json).exists()


def test_pkg20_pyth_feed_telemetry_all_three_states_and_no_placeholder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from scripts.movy_dual_solver_sync_orchestrator import (
        PYTH_CANONICAL_FEED_IDS,
        generate_target_movy_controls,
        resolve_real_pyth_vaa_with_telemetry,
    )

    ipc_dir = tmp_path / "ipc"
    ipc_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.delenv("SHADOW_PYTH_VAA_HEX", raising=False)
    monkeypatch.delenv("PYTH_API_KEY", raising=False)
    monkeypatch.delenv("SHADOW_PYTH_HERMES_HTTP_STATUS", raising=False)

    # State 1: No Hermes VAA and no local object => fail closed; no checkpoint-only price.
    from scripts import pyth_price_info_reader as reader
    import urllib.error

    def deny_hermes(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 401, "denied", {}, None)

    monkeypatch.setattr("urllib.request.urlopen", deny_hermes)
    monkeypatch.setattr(
        reader, "get_price_info_object_grpc",
        lambda *_args: (_ for _ in ()).throw(OSError("offline")),
    )
    dummy_ctrl = ipc_dir / "movy_control_suilend.json"
    dummy_ctrl.write_text(
        json.dumps({"target_name": "suilend", "pyth_vaa_prefix": "504e415501000000"}),
        encoding="utf-8",
    )
    written = generate_target_movy_controls(
        ipc_dir=str(ipc_dir),
        movy_runs_dir=str(tmp_path / "runs"),
        solver_witnesses_path=str(tmp_path / "wit.json"),
    )
    suilend_ctrl = json.loads(Path(written["suilend"]).read_text(encoding="utf-8"))
    assert "pyth_vaa_prefix" not in suilend_ctrl
    tel1 = suilend_ctrl["pyth_feed_telemetry"]
    assert tel1["status"] == "AUTH_REQUIRED_401"
    assert tel1["hermes_ready_only"] is True
    assert tel1["vaa_verified"] is False
    assert tel1["price_valid"] is False
    assert tel1["placeholder_detected"] is True
    assert tel1["placeholder_rejected"] is True
    assert tel1["checkpoint"] == 341905794
    assert tel1["epoch_ms"] > 0
    assert tel1["feed_ids"] == PYTH_CANONICAL_FEED_IDS
    shm_tel = json.loads((ipc_dir / "pyth_feed_telemetry.json").read_text(encoding="utf-8"))
    assert shm_tel["status"] == "AUTH_REQUIRED_401"

    # State 2: AUTH_REQUIRED_401
    monkeypatch.setenv("SHADOW_PYTH_HERMES_HTTP_STATUS", "401")
    vaa_401, tel_401 = resolve_real_pyth_vaa_with_telemetry(ipc_dir=str(ipc_dir), checkpoint=341905794)
    assert vaa_401 is None
    assert tel_401["status"] == "AUTH_REQUIRED_401"
    assert tel_401["hermes_ready_only"] is True
    assert tel_401["vaa_verified"] is False
    assert tel_401["price_valid"] is False
    assert tel_401["http_status"] == 401
    monkeypatch.delenv("SHADOW_PYTH_HERMES_HTTP_STATUS", raising=False)

    # State 3: HERMES_VERIFIED_VAA
    real_vaa_hex = "ab" * 96
    monkeypatch.setenv("SHADOW_PYTH_VAA_HEX", real_vaa_hex)
    written_vaa = generate_target_movy_controls(
        ipc_dir=str(ipc_dir),
        movy_runs_dir=str(tmp_path / "runs"),
        solver_witnesses_path=str(tmp_path / "wit.json"),
    )
    suilend_vaa_ctrl = json.loads(Path(written_vaa["suilend"]).read_text(encoding="utf-8"))
    assert suilend_vaa_ctrl["pyth_vaa_prefix"] == real_vaa_hex
    tel3 = suilend_vaa_ctrl["pyth_feed_telemetry"]
    assert tel3["status"] == "HERMES_VERIFIED_VAA"
    assert tel3["hermes_ready_only"] is False
    assert tel3["vaa_verified"] is True
    assert tel3["price_valid"] is True


def test_pkg20_adaptive_oracle_mutation_on_zero_crashes(tmp_path: Path) -> None:
    from scripts.shadow_movy_l0_l9_engine import MovyOfflineEngine

    runs_dir = tmp_path / "movy_runs"
    suilend_eval_dir = runs_dir / "suilend" / "output_latest"
    suilend_eval_dir.mkdir(parents=True, exist_ok=True)
    (suilend_eval_dir / "eval.json").write_text(
        json.dumps({"execs": 12500, "crashes": 0}),
        encoding="utf-8",
    )
    cetus_eval_dir = runs_dir / "cetus_clmm" / "output_latest"
    cetus_eval_dir.mkdir(parents=True, exist_ok=True)
    (cetus_eval_dir / "eval.json").write_text(
        json.dumps({"execs": 25000, "crashes": 2}),
        encoding="utf-8",
    )

    engine = MovyOfflineEngine(
        workdir=str(tmp_path / "work"),
        kuzu_db_path=str(tmp_path / "l2_db"),
        kuzu_cpg_db_path=str(tmp_path / "cpg.db"),
        shm_dir=str(tmp_path / "ipc"),
        search_paths=[],
        run_movy_campaigns=False,
        movy_runs_dir=str(runs_dir),
    )

    synthesis = {
        "by_target": {
            "suilend": {
                "protocol": "Suilend",
                "target_module": "lending_market",
                "target_function": "borrow",
                "package_id": "0xf95b",
                "invariants": [],
            },
            "cetus_clmm": {
                "protocol": "Cetus",
                "target_module": "pool",
                "target_function": "swap",
                "package_id": "0x1eab",
                "invariants": [],
            },
        }
    }
    puma = {"loaded_metta_rules": []}

    # Cycle 1: suilend execs=12500, crashes=0 -> gen 1 (oracle_staleness); cetus crashes=2 -> gen 0
    pub1 = engine.publish_autonomous_pool_artifacts(synthesis, puma)
    suilend_move_1 = Path(pub1["oracle_files"]["suilend"]).read_text(encoding="utf-8")
    suilend_ctrl_1 = json.loads(Path(pub1["control_files"]["suilend"]).read_text(encoding="utf-8"))
    cetus_ctrl_1 = json.loads(Path(pub1["control_files"]["cetus_clmm"]).read_text(encoding="utf-8"))

    assert suilend_ctrl_1["oracle_mutation_generation"] == 1
    assert suilend_ctrl_1["oracle_invariant_family"] == "oracle_staleness"
    assert "assert_mutated_oracle_staleness_gen_1" in suilend_move_1
    assert "generation=1 family=oracle_staleness" in suilend_move_1
    assert cetus_ctrl_1["oracle_mutation_generation"] == 0
    assert cetus_ctrl_1["oracle_invariant_family"] == "arithmetic_rounding"

    # Cycle 2: suilend still execs >= 10000 & crashes == 0 -> rotates to gen 2 (flash_loan_solvency)
    (suilend_eval_dir / "eval.json").write_text(
        json.dumps({"execs": 25000, "crashes": 0}),
        encoding="utf-8",
    )
    pub2 = engine.publish_autonomous_pool_artifacts(synthesis, puma)
    suilend_move_2 = Path(pub2["oracle_files"]["suilend"]).read_text(encoding="utf-8")
    suilend_ctrl_2 = json.loads(Path(pub2["control_files"]["suilend"]).read_text(encoding="utf-8"))
    assert suilend_ctrl_2["oracle_mutation_generation"] == 2
    assert suilend_ctrl_2["oracle_invariant_family"] == "flash_loan_solvency"
    assert "assert_mutated_flash_solvency_gen_2" in suilend_move_2
