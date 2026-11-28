"""Deterministic offline tests for PKG-68 (Stage 16 / Slot 16A):
Function-granular 7-solver Leontief -> canonical SBF/Arrow dual-write,
RedHerring sink-distance barrier, HelixDB 4096-bit HDC Hybrid-Gate & DuckPGQ ANY SHORTEST parity.
"""

from __future__ import annotations

import hashlib
import inspect
import json
import math
from pathlib import Path
import struct
from typing import Any

import pyarrow as pa
import pytest

from edge_memory import sync_unified_multi_graph as sumg
from scripts import movy_dual_solver_sync_orchestrator as orch


def _seed_knowdit_facts_file(ipc_dir: Path) -> Path:
    ipc_dir.mkdir(parents=True, exist_ok=True)
    facts_payload = {
        "schema_version": "pkg66-knowdit-facts-v1",
        "status": "OK",
        "facts": [
            {
                "fact_id": "kd_cetus_flash_01",
                "tool": "knowdit",
                "rule_id": "KNOWDIT_FLASHLOAN_CALL",
                "category": "flashloan_call",
                "severity": "HIGH",
                "protocol": "cetus_clmm",
                "module_key": "cetus_clmm::pool",
                "symbol": "flash_swap,repay_flash_swap",
            },
            {
                "fact_id": "kd_navi_oracle_01",
                "tool": "knowdit",
                "rule_id": "KNOWDIT_ORACLE_CALL",
                "category": "oracle_call",
                "severity": "HIGH",
                "protocol": "navi_prime",
                "module_key": "navi_prime::oracle_pro",
                "symbol": "update_single_oracle",
            },
            {
                "fact_id": "kd_typus_mut_01",
                "tool": "knowdit",
                "rule_id": "KNOWDIT_SHARED_OBJECT_MUTATION",
                "category": "shared_object_mutation",
                "severity": "HIGH",
                "protocol": "typus",
                "module_key": "typus::vault",
                "symbol": "withdraw_settlement",
            },
            {
                "fact_id": "kd_kriya_cap_01",
                "tool": "knowdit",
                "rule_id": "KNOWDIT_CAPABILITY_ADMIN_SURFACE",
                "category": "capability_admin",
                "severity": "HIGH",
                "protocol": "kriya",
                "module_key": "kriya::spot_dex",
                "symbol": "set_fee_rate",
            },
            {
                "fact_id": "kd_ro_view_01",
                "tool": "knowdit",
                "rule_id": "KNOWDIT_PURE_VIEW",
                "category": "read_only_view",
                "severity": "LOW",
                "protocol": "cetus_clmm",
                "module_key": "cetus_clmm::metadata",
                "symbol": "get_display_label",
                "sink_distance_hops": 6.0,
            },
            {
                "fact_id": "kd_ro_view_02",
                "tool": "knowdit",
                "rule_id": "KNOWDIT_PURE_VIEW",
                "category": "read_only_view",
                "severity": "LOW",
                "protocol": "typus",
                "module_key": "typus::helper",
                "symbol": "view_version_tag",
                "sink_distance_hops": 6.0,
            },
        ],
    }
    facts_path = ipc_dir / "knowdit_facts.json"
    facts_path.write_text(json.dumps(facts_payload, indent=2), encoding="utf-8")
    return facts_path


def _parse_sbf_header_and_trailer(sbf_bytes: bytes) -> dict[str, Any]:
    assert len(sbf_bytes) >= 108
    assert sbf_bytes[:16] == b"SHADOW_SBF_V1\x00\x00\x00"
    snapshot_sha_hex = sbf_bytes[16:48].hex()
    checkpoint_seq, published_ns, row_count = struct.unpack_from("<QQI", sbf_bytes, 48)
    body = sbf_bytes[:-40]
    trailer_magic = sbf_bytes[-40:-32]
    trailer_sha = sbf_bytes[-32:]
    assert trailer_magic == b"SBF_END1"
    assert trailer_sha == hashlib.sha256(body + b"SBF_END1").digest()
    return {
        "snapshot_sha256": snapshot_sha_hex,
        "checkpoint_seq": checkpoint_seq,
        "published_ns": published_ns,
        "row_count": row_count,
    }


def test_all_7_solvers_thf_hedge_and_woodbury_timing(tmp_path: Path) -> None:
    """All 7 solvers + THF + Fixed-Share Hedge execute cleanly and report timing telemetry."""
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "shm_ipc"
    _seed_knowdit_facts_file(ipc_dir)
    dg_nodes, dg_edges = sumg.build_174_dual_graph_nodes_and_99_edges()

    res = sumg.recompute_leontief_priors_from_graph(
        mem_dir,
        dg_nodes,
        dg_edges,
        ipc_dir=ipc_dir,
    )

    assert res["status"] == "PRIORS_UPDATED"
    assert res["all_7_solvers_executed"] is True
    expected_solvers = {
        "sparse_leontief",
        "supra_diim_3layer",
        "eisenberg_noe",
        "woodbury_smw",
        "max_plus_csr",
        "three_factor_hebbian",
        "cellular_sheaf",
    }
    assert expected_solvers.issubset(set(res["solvers_executed"]))
    assert res["protocol_rows_count"] == 17
    assert res["woodbury_elapsed_ms"] >= 0.0
    assert res["full_solve_elapsed_ms"] >= 0.0
    assert len(res["hedge_weights"]) == 3
    assert math.isclose(sum(res["hedge_weights"]), 1.0, rel_tol=1e-4, abs_tol=1e-4)
    assert all(w >= 0.049999 for w in res["hedge_weights"])


def test_function_granular_rows_from_knowdit_facts_and_dg_nodes(tmp_path: Path) -> None:
    """Output retains all 17 canonical protocol rows AND adds >0 real module::fn rows from knowdit_facts.json + dg_nodes."""
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "shm_ipc"
    _seed_knowdit_facts_file(ipc_dir)
    dg_nodes, dg_edges = sumg.build_174_dual_graph_nodes_and_99_edges()

    res = sumg.recompute_leontief_priors_from_graph(
        mem_dir,
        dg_nodes,
        dg_edges,
        ipc_dir=ipc_dir,
    )

    assert res["protocol_rows_count"] == 17
    assert res["function_rows_count"] > 0
    assert res["priors_count"] == 17 + res["function_rows_count"]
    assert res["priors_count"] > 17

    parsed = json.loads((ipc_dir / "leontief_atlas_priors.json").read_text(encoding="utf-8"))
    mod_fns = {row["module_fn"] for row in parsed["priors"]}
    assert "pool::flash_swap" in mod_fns
    assert "oracle_pro::update_single_oracle" in mod_fns
    assert "vault::withdraw_settlement" in mod_fns
    assert "spot_dex::set_fee_rate" in mod_fns


def test_dual_atomic_write_memory_dir_and_ipc_dir_sbf_arrow_json(tmp_path: Path) -> None:
    """Canonical SBF v1, Arrow IPC v2, and JSON are written atomically to BOTH memory_dir and ipc_dir."""
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "shm_ipc"
    _seed_knowdit_facts_file(ipc_dir)
    dg_nodes, dg_edges = sumg.build_174_dual_graph_nodes_and_99_edges()

    res = sumg.recompute_leontief_priors_from_graph(
        mem_dir,
        dg_nodes,
        dg_edges,
        ipc_dir=ipc_dir,
    )

    for suffix in (".sbf", ".arrow", ".json"):
        mem_file = mem_dir / f"leontief_atlas_priors{suffix}"
        ipc_file = ipc_dir / f"leontief_atlas_priors{suffix}"
        assert mem_file.is_file(), f"missing {mem_file}"
        assert ipc_file.is_file(), f"missing {ipc_file}"
        assert mem_file.read_bytes() == ipc_file.read_bytes()

    sbf_meta = _parse_sbf_header_and_trailer((ipc_dir / "leontief_atlas_priors.sbf").read_bytes())
    assert sbf_meta["row_count"] == res["priors_count"]
    assert sbf_meta["snapshot_sha256"] == res["snapshot_sha256"]

    arrow_bytes = (ipc_dir / "leontief_atlas_priors.arrow").read_bytes()
    assert arrow_bytes[:6] == b"ARROW1"
    with pa.memory_map(str(ipc_dir / "leontief_atlas_priors.arrow"), "r") as source:
        tbl = pa.ipc.open_file(source).read_all()
    assert tbl.num_rows == res["priors_count"]
    assert "module_fn" in tbl.column_names
    assert "bounded_e1_prior" in tbl.column_names


def test_all_five_numerical_guards_enforced_across_all_rows(tmp_path: Path) -> None:
    """Every emitted protocol and function row satisfies all 5 numerical guards; Guard 1 rejects equal keys."""
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "shm_ipc"
    _seed_knowdit_facts_file(ipc_dir)
    dg_nodes, dg_edges = sumg.build_174_dual_graph_nodes_and_99_edges()

    sumg.recompute_leontief_priors_from_graph(mem_dir, dg_nodes, dg_edges, ipc_dir=ipc_dir)
    parsed = json.loads((ipc_dir / "leontief_atlas_priors.json").read_text(encoding="utf-8"))
    rows = parsed["priors"]
    assert len(rows) > 17

    for row in rows:
        assert row["doc_package_key"] and row["move_package_digest"]
        assert row["doc_package_key"] != row["move_package_digest"]
        assert 0.0 <= float(row["spectral_radius_hat"]) < 1.0 - 1e-10
        assert 0.0 < float(row["kappa_cond"]) <= 1e12
        assert float(row["stage_effort_x"]) >= 0.0
        assert float(row["adjoint_y"]) >= 0.0
        assert 0.0 <= float(row["bounded_e1_prior"]) <= 0.20

    with pytest.raises(ValueError, match="Guard 1"):
        sumg._enforce_five_numerical_guards({
            "doc_package_key": "0x1234",
            "move_package_digest": "0x1234",
        })


def test_red_herring_sink_distance_attenuation_on_disconnected_readonly_functions(tmp_path: Path) -> None:
    """Disconnected read-only view functions receive strictly lower prior than economic-sink mutating functions."""
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "shm_ipc"
    _seed_knowdit_facts_file(ipc_dir)

    res = sumg.recompute_leontief_priors_from_graph(
        mem_dir,
        [],
        [],
        ipc_dir=ipc_dir,
    )
    assert res["red_herring_attenuated_count"] >= 2

    parsed = json.loads((ipc_dir / "leontief_atlas_priors.json").read_text(encoding="utf-8"))
    by_mod_fn = {row["module_fn"]: row for row in parsed["priors"]}
    flash_row = by_mod_fn["pool::flash_swap"]
    ro_view_row = by_mod_fn["metadata::get_display_label"]
    typus_mut_row = by_mod_fn["vault::withdraw_settlement"]
    typus_ro_row = by_mod_fn["helper::view_version_tag"]

    assert float(ro_view_row["bounded_e1_prior"]) < float(flash_row["bounded_e1_prior"])
    assert float(typus_ro_row["bounded_e1_prior"]) < float(typus_mut_row["bounded_e1_prior"])


def test_helixdb_4096bit_hdc_hybrid_gate_and_duckpgq_any_shortest_parity(tmp_path: Path) -> None:
    """HelixDB 4096-bit HDC Hybrid-Gate requires exact directed edge; DuckPGQ ANY SHORTEST matches exact BFS hops."""
    mem_dir = tmp_path / "memory"
    mem_dir.mkdir(parents=True, exist_ok=True)
    dg_nodes = [
        {
            "node_id": "N_FLASH",
            "node_label": "Function",
            "protocol": "deepbook_v3",
            "protocol_name": "deepbook_v3",
            "channel": "Betrag_Position_Zeit",
            "title": "deepbook_v3::pool::borrow_flashloan_base",
        },
        {
            "node_id": "N_ORACLE",
            "node_label": "Function",
            "protocol": "pyth_network",
            "protocol_name": "pyth_network",
            "channel": "Zeit_Preis_Oracle",
            "title": "pyth_network::price_info::update_price_feeds",
        },
        {
            "node_id": "N_LEND_SINK",
            "node_label": "EconomicSink",
            "protocol": "navi_prime",
            "protocol_name": "navi_prime",
            "channel": "Betrag_Position_Zeit",
            "title": "navi_prime::lending::liquidate",
        },
        {
            "node_id": "N_ISOLATED",
            "node_label": "Function",
            "protocol": "typus",
            "protocol_name": "typus",
            "channel": "Betrag_Position_Zeit",
            "title": "typus::helper::view_only",
        },
    ]
    dg_edges = [
        {
            "edge_id": "E1",
            "source_id": "N_FLASH",
            "target_id": "N_ORACLE",
            "edge_type": "ORACLE_COUPLING",
            "weight": 0.75,
        },
        {
            "edge_id": "E2",
            "source_id": "N_ORACLE",
            "target_id": "N_LEND_SINK",
            "edge_type": "LIQUIDATION_SINK",
            "weight": 0.85,
        },
    ]

    sumg.sync_helixdb_store(mem_dir, dg_nodes, dg_edges, [])
    sumg.sync_duckdb_pgq_store(mem_dir, dg_nodes, dg_edges)

    # Connected query -> confirmed directed path allows Leontief weight
    gate_connected = sumg.verify_helixdb_hybrid_vector_to_graph_gate(
        mem_dir,
        query_protocol="deepbook_v3",
        query_channel="Betrag_Position_Zeit",
        query_defect_class="D1",
        target_id="N_LEND_SINK",
        top_k=4,
    )
    assert gate_connected["leontief_weight_allowed"] is True
    assert len(gate_connected["confirmed_paths"]) >= 1

    # Unreachable target -> vector similarity alone MUST NOT authorize Leontief weight
    gate_disconnected = sumg.verify_helixdb_hybrid_vector_to_graph_gate(
        mem_dir,
        query_protocol="typus",
        query_channel="Betrag_Position_Zeit",
        query_defect_class="A1",
        target_id="N_ISOLATED",
        top_k=4,
    )
    assert gate_disconnected["leontief_weight_allowed"] is False

    # DuckPGQ ANY SHORTEST exact 2-hop parity N_FLASH -> N_ORACLE -> N_LEND_SINK
    paths = sumg.query_duckpgq_any_shortest_paths(mem_dir, src_id="N_FLASH", dst_id="N_LEND_SINK", max_hops=6)
    assert len(paths) == 1
    assert paths[0]["semantics"] == "ANY_SHORTEST"
    assert paths[0]["path_length"] == 2


def test_orchestrator_refresh_live_leontief_and_run_single_pass_wiring(tmp_path: Path) -> None:
    """Orchestrator helper writes fresh SBF/Arrow to ipc_dir and is wired after scan & graph analytics in run_single_pass."""
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "shm_ipc"
    _seed_knowdit_facts_file(ipc_dir)

    res = orch.refresh_live_leontief_sbf_and_arrow_to_ipc(
        ipc_dir=ipc_dir,
        memory_dir=mem_dir,
    )
    assert res["ok"] is True
    assert res["all_7_solvers_executed"] is True
    assert res["function_rows_count"] > 0
    assert (ipc_dir / "leontief_atlas_priors.sbf").is_file()
    assert (ipc_dir / "leontief_atlas_priors.arrow").is_file()
    assert (mem_dir / "leontief_atlas_priors.sbf").is_file()
    assert (mem_dir / "leontief_atlas_priors.arrow").is_file()

    src = inspect.getsource(orch.run_single_pass)
    pos_scan = src.index("scan_all_move_targets_to_ipc")
    pos_ga = src.index("run_live_graph_analytics_and_mutation_pass")
    pos_leo = src.index("refresh_live_leontief_sbf_and_arrow_to_ipc")
    assert pos_scan < pos_ga < pos_leo


def test_pkg68_sonarqube_signature_and_path_traversal_compliance(tmp_path: Path) -> None:
    """No hardcoded temp/shm defaults in function signatures (S5443) and path traversal is blocked."""
    forbidden_prefixes = ("/" + "tmp", "/" + "dev/shm")
    for fn in (
        sumg.recompute_leontief_priors_from_graph,
        orch.refresh_live_leontief_sbf_and_arrow_to_ipc,
    ):
        sig = inspect.signature(fn)
        for param in sig.parameters.values():
            if isinstance(param.default, str):
                assert not param.default.startswith(forbidden_prefixes)

    with pytest.raises(ValueError, match="Path traversal"):
        sumg.recompute_leontief_priors_from_graph(
            tmp_path / "memory",
            [],
            [],
            ipc_dir="../escape_ipc",
        )
    with pytest.raises(ValueError, match="Invalid memory_dir"):
        orch.refresh_live_leontief_sbf_and_arrow_to_ipc(
            ipc_dir=tmp_path / "ipc",
            memory_dir="../escape_mem",
        )
