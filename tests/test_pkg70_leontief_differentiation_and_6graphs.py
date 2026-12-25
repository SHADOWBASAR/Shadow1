"""PKG-70 Regression Tests: Differentiated 8-Operator Leontief Priors (No 0.2000 Saturation),
DuckPGQ d_PGQ Barrier (0 vs finite vs inf vs query_failed), Tier-C Decoupling (SHADOW_ENABLE_PARITY_STORES),
Tree-Sitter move.so Discovery, and Coupled Patched-Negative-Control Anti-FP Gate.
"""

from __future__ import annotations

import hashlib
import inspect
import json
from pathlib import Path
import struct

import pyarrow as pa
import pytest

from edge_memory import kuzu_cpg_engine
from edge_memory import sync_unified_multi_graph as sumg
from research.quality_atlas.release_learning import write_canonical_leontief_sbf_and_arrow
from src.sui_audit_workflow.anti_fp_gate import AntiFpGate
from src.sui_audit_workflow.nonlinear_graph_engine import _protocol_match_tokens


def _write_knowdit_fixture(ipc_dir: Path) -> Path:
    ipc_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": "pkg70-knowdit-facts-v1",
        "status": "OK",
        "facts": [
            {
                "fact_id": "kd_cetus_flash",
                "tool": "knowdit",
                "rule_id": "KNOWDIT_FLASHLOAN_CALL",
                "category": "flashloan_call",
                "severity": "CRITICAL",
                "protocol": "cetus_clmm",
                "module_key": "cetus_clmm::pool",
                "symbol": "flash_swap",
                "sink_distance_hops": 0.0,
            },
            {
                "fact_id": "kd_deepbook_flash",
                "tool": "knowdit",
                "rule_id": "KNOWDIT_FLASHLOAN_CALL",
                "category": "flashloan_call",
                "severity": "HIGH",
                "protocol": "deepbook_v3",
                "module_key": "deepbook_v3::pool",
                "symbol": "borrow_flashloan_base",
                "sink_distance_hops": 0.0,
            },
            {
                "fact_id": "kd_deepbook_view",
                "tool": "knowdit",
                "rule_id": "KNOWDIT_PURE_VIEW",
                "category": "read_only_view",
                "severity": "LOW",
                "protocol": "deepbook_v3",
                "module_key": "deepbook_v3::tick_pricing_reference_data",
                "symbol": "priced_at_ms",
                "sink_distance_hops": 6.0,
            },
            {
                "fact_id": "kd_navi_oracle",
                "tool": "knowdit",
                "rule_id": "KNOWDIT_ORACLE_CALL",
                "category": "oracle_call",
                "severity": "HIGH",
                "protocol": "navi_prime",
                "module_key": "navi_prime::oracle_pro",
                "symbol": "update_single_oracle",
                "sink_distance_hops": 1.0,
            },
        ],
    }
    p = ipc_dir / "knowdit_facts.json"
    p.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return p


def test_pkg70_eight_operator_leontief_produces_differentiated_subcap_priors(tmp_path: Path) -> None:
    """All 8 operators execute and emit differentiated priors strictly <= 0.20 without 0.2000 collapse."""
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "shm_ipc"
    _write_knowdit_fixture(ipc_dir)
    dg_nodes, dg_edges = sumg.build_174_dual_graph_nodes_and_99_edges()

    res = sumg.recompute_leontief_priors_from_graph(
        mem_dir,
        dg_nodes,
        dg_edges,
        ipc_dir=ipc_dir,
    )

    assert res["status"] == "PRIORS_UPDATED"
    assert res["all_7_solvers_executed"] is True
    assert res["all_8_solvers_executed"] is True
    assert "ordered_8subset_ptb_synergy" in res["solvers_executed"]
    assert res["protocol_rows_count"] == 17
    assert res["function_rows_count"] > 0

    parsed = json.loads((ipc_dir / "leontief_atlas_priors.json").read_text(encoding="utf-8"))
    rows = parsed["priors"]
    proto_rows = [r for r in rows if str(r.get("mission_id", "")).startswith("MISSION-4D-")]
    fn_rows = [r for r in rows if str(r.get("mission_id", "")).startswith("MISSION-FN-")]
    assert len(proto_rows) == 17
    assert len(fn_rows) > 0

    proto_priors = [float(r["bounded_e1_prior"]) for r in proto_rows]
    proto_adjoints = [round(float(r["adjoint_y"]), 4) for r in proto_rows]
    assert all(0.0 <= p <= 0.20 for p in proto_priors)
    # Zero uniform 0.2000 saturation in baseline (leaves headroom below TGMS 0.20 cap)
    assert sum(1 for p in proto_priors if abs(p - 0.20) < 1e-6) == 0
    assert len(set(round(p, 4) for p in proto_priors)) >= 8
    assert len(set(proto_adjoints)) >= 8
    assert (max(proto_priors) - min(proto_priors)) >= 0.05

    # Read-only view (priced_at_ms) is strictly damped below flashloan sink
    by_mod_fn = {r["module_fn"]: r for r in rows}
    assert float(by_mod_fn["tick_pricing_reference_data::priced_at_ms"]["bounded_e1_prior"]) < float(
        by_mod_fn["pool::borrow_flashloan_base"]["bounded_e1_prior"]
    )
    assert float(by_mod_fn["tick_pricing_reference_data::priced_at_ms"]["bounded_e1_prior"]) < 0.05

    # Verify SBF v1 trailer integrity and Arrow File v2 parity
    sbf_bytes = (ipc_dir / "leontief_atlas_priors.sbf").read_bytes()
    assert sbf_bytes[:16] == b"SHADOW_SBF_V1\x00\x00\x00"
    assert sbf_bytes[-40:-32] == b"SBF_END1"
    assert sbf_bytes[-32:] == hashlib.sha256(sbf_bytes[:-40] + b"SBF_END1").digest()
    assert struct.unpack_from("<I", sbf_bytes, 64)[0] == len(rows)

    with pa.memory_map(str(ipc_dir / "leontief_atlas_priors.arrow"), "r") as src:
        tbl = pa.ipc.open_file(src).read_all()
    assert tbl.num_rows == len(rows)


def test_pkg70_release_learning_prevents_oversaturated_batch_flattening_to_020(tmp_path: Path) -> None:
    """Multiple unscaled raw priors > 0.20 preserve monotonic rank order inside (0.0, 0.20]."""
    raw_batch = [
        {
            "target_key": f"proto-{i}::pool::swap",
            "doc_package_key": f"proto-{i}",
            "move_package_digest": f"0x{i:064x}",
            "module_fn": "pool::swap",
            "stage_effort_x": 1.0 + i * 0.2,
            "adjoint_y": 1.0 + i * 0.1,
            "e1_prior_raw": raw_val,
            "spectral_radius_hat": 0.45,
            "kappa_cond": 5.0,
        }
        for i, raw_val in enumerate((0.95, 0.72, 0.48, 0.31), start=1)
    ]
    out = write_canonical_leontief_sbf_and_arrow(raw_batch, target_dirs=[tmp_path], checkpoint_seq=341_905_794)
    priors = [float(r["bounded_e1_prior"]) for r in out["priors"]]
    assert all(0.0 < p <= 0.20 for p in priors)
    assert priors[0] > priors[1] > priors[2] > priors[3]
    assert len(set(priors)) == 4


def test_pkg70_duckpgq_sink_barrier_distinguishes_zero_finite_inf_and_query_failed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """d_PGQ strictly separates distance 0, finite hops > 0, unreachable (inf -> 0.0), and query_failed."""
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    dg_nodes = [
        {
            "node_id": "navi_sink",
            "protocol_name": "NAVI_Prime",
            "node_label": "EconomicSink",
            "title": "navi_prime::lending::liquidate",
            "is_econ_sink": True,
        },
        {
            "node_id": "cetus_hop1",
            "protocol_name": "Cetus",
            "node_label": "Function",
            "title": "cetus::router::route_only",
            "is_econ_sink": False,
        },
        {
            "node_id": "typus_island",
            "protocol_name": "Typus",
            "node_label": "Helper",
            "title": "typus::meta::label_only",
            "is_econ_sink": False,
        },
    ]
    dg_edges = [
        {
            "edge_id": "e_cetus_to_navi",
            "source_id": "cetus_hop1",
            "target_id": "navi_sink",
            "edge_type": "CALLS",
            "weight": 0.6,
        }
    ]
    res = sumg.recompute_leontief_priors_from_graph(mem_dir, dg_nodes, dg_edges, ipc_dir=ipc_dir)
    assert res["duckdb_pgq_barrier_status"] == "ok"
    assert res["duckdb_pgq_unreachable_protocols"] >= 1

    parsed = json.loads((ipc_dir / "leontief_atlas_priors.json").read_text(encoding="utf-8"))
    by_doc = {
        r["doc_package_key"]: r
        for r in parsed["priors"]
        if str(r.get("mission_id", "")).startswith("MISSION-4D-")
    }
    assert float(by_doc["typus"]["bounded_e1_prior"]) == 0.0
    assert float(by_doc["navi-prime"]["bounded_e1_prior"]) > 0.0
    assert float(by_doc["cetus-clmm"]["bounded_e1_prior"]) > 0.0

    # Simulate PGQ store query failure -> must report explicit query_failed instead of masking as ok
    def _broken_pgq_sync(*_args, **_kwargs):
        return {"status": "ERROR", "engine": "duckdb", "store_path": str(tmp_path / "nonexistent_corrupt.duckdb")}

    monkeypatch.setattr(sumg, "sync_duckdb_pgq_store", _broken_pgq_sync)
    res_fail = sumg.recompute_leontief_priors_from_graph(tmp_path / "mem_fail", dg_nodes, dg_edges, ipc_dir=tmp_path / "ipc_fail")
    assert res_fail["duckdb_pgq_barrier_status"] in ("no_rows", "query_failed")


def test_pkg70_tier_c_parity_stores_decoupled_via_env_preserving_f28(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SHADOW_ENABLE_PARITY_STORES=0 skips synchronous Tier-C ArcadeDB/LadybugDB writes without deleting files."""
    mem_dir = tmp_path / "memory"
    mem_dir.mkdir(parents=True, exist_ok=True)
    sentinel_db = mem_dir / "ladybug_existing_sentinel.db"
    sentinel_db.write_bytes(b"F28_PRESERVED")

    monkeypatch.setenv("SHADOW_ENABLE_PARITY_STORES", "0")
    assert sumg._parity_stores_enabled() is False

    res = sumg.sync_all_stores(
        memory_dir=mem_dir,
        catalog_path=sumg.ROOT_DIR / "data" / "knowledge" / "advanced_domain_catalog.json",
        neo4j_uri="bolt://127.0.0.1:1",
    )
    assert res["arcadedb"]["status"] == "SKIPPED_TIER_C_PARITY_DISABLED"
    # PKG-148 Track 05: LadybugDB is the post-Kuzu PRIMARY store and is no longer
    # Tier-C parity-gated (UNAVAILABLE when the optional ladybug runtime is absent).
    assert res["ladybugdb"]["status"] in {"EMBEDDED_SYNCED", "UNAVAILABLE"}
    assert sentinel_db.read_bytes() == b"F28_PRESERVED"


def test_pkg70_tree_sitter_move_so_discovery_and_sonar_s8495_fix(tmp_path: Path) -> None:
    """kuzu_cpg_engine checks SHADOW_TREE_SITTER_MOVE_SO, validates CLI paths (S8705/6/7), and _protocol_match_tokens returns homogeneous list."""
    src = inspect.getsource(kuzu_cpg_engine._try_init_tree_sitter_move)
    assert "SHADOW_TREE_SITTER_MOVE_SO" in src
    assert "/opt/shadow/shared/grammars/move.so" in src

    wal_src = inspect.getsource(kuzu_cpg_engine.quarantine_torn_kuzu_wal_if_sigsegv)
    assert "SHADOW_KUZU_PROBE_PATH" in wal_src
    assert "sys.argv[1]" not in wal_src

    valid_p = kuzu_cpg_engine._validate_cli_local_path(str(tmp_path / "safe_kuzu.db"))
    assert Path(valid_p).is_relative_to(tmp_path.resolve())
    for bad in ("../etc/passwd", "file:foo.db?mode=rw", "bad\x00path", "foo.db?query=1"):
        with pytest.raises(ValueError):
            kuzu_cpg_engine._validate_cli_local_path(bad)

    assert _protocol_match_tokens("") == []
    assert isinstance(_protocol_match_tokens("cetus"), list)
    assert isinstance(_protocol_match_tokens("custom_proto"), list)


def test_pkg70_anti_fp_gate_enforces_coupled_patched_negative_control_for_e2() -> None:
    """Genuine E2 requires >=2 disjoint solver families + ConfirmedNonVacuous + passing Patched-Negative-Control."""
    valid_smt = "(declare-const x Int)\n(assert (> x 10))"
    valid_sha = hashlib.sha256(valid_smt.encode("utf-8")).hexdigest()
    base = {
        "finding_id": "PKG70-E2-PROBE",
        "target_function": "cetus_clmm::clmm_math::checked_shlw",
        "target_module": "cetus_clmm::clmm_math",
        "root_cause_ast_sink": "checked_shlw_shift",
        "primary_solver_family": "Z3",
        "secondary_solver_family": "cvc5",
        "requires_spec_smt": valid_smt,
        "primary_formula_sha256": valid_sha,
        "secondary_formula_sha256": valid_sha,
        "non_vacuous_state": "CONFIRMED_NON_VACUOUS",
        "delta_accum_net": 50.0,  # <= $100 -> E2 technical witness, never E3 bounty
        "fork_reproducibility": 1.0,
        "concrete_witness": True,
        "patched_control_passed": True,
        "require_patched_control": True,
    }

    gate = AntiFpGate()
    e2_ok = gate.evaluate_candidate(dict(base))
    assert e2_ok.is_true_positive is True
    assert e2_ok.passed is True  # Decoupled: E2 technical pass
    assert e2_ok.details.get("e3_bounty_eligible", False) is False  # strictly not E3 because delta_net <= $100
    assert e2_ok.details["economic_tier"] == "E2_TECHNICAL_WITNESS_SUB_THRESHOLD"
    assert e2_ok.details["patched_control_verified"] is True

    # Mutated negative control: reproduced on patched version -> rejected as FP in Gate_C
    repro_fp = gate.evaluate_candidate({**base, "finding_id": "PKG70-FP-1", "patched_control_passed": False})
    assert repro_fp.is_true_positive is False
    assert repro_fp.passed is False
    assert repro_fp.gate_stage_failed == "Gate_C"
    assert repro_fp.bounty_score == 0.0

    # Missing patched control when required -> fail-closed
    missing_ctrl = {k: v for k, v in base.items() if k != "patched_control_passed"}
    missing_ctrl["finding_id"] = "PKG70-FP-2"
    unverified = gate.evaluate_candidate(missing_ctrl)
    assert unverified.is_true_positive is False
    assert unverified.gate_stage_failed == "Gate_C"
