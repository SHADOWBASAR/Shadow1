"""PKG-72 Regression Suite: 6-Worker/17-Protocol/12-Pyth Parity, Score-Key Normalization,
DualGraph + Kuzu Writeback Drain, Revela->CPG, Contagion PTB Seeds & AntiFpGate Triage."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from edge_memory.sync_unified_multi_graph import (
    drain_ipc_kuzu_writeback_edges_to_kuzu,
    emit_cross_protocol_ptb_seeds_from_contagion,
    load_and_merge_persisted_dual_graph,
    sync_all_stores,
)
from scripts import movy_dual_solver_sync_orchestrator as orch
from src.sui_audit_workflow.anti_fp_gate import AntiFpGate


def _executor_matches_ident(selector_clean: str, pkg_hex: str, mod_name: str, fn_name: str) -> bool:
    """Mirror external_frameworks/movy/crates/movy-fuzz/src/executor.rs::function_selector_matches_ident."""
    parts = [p.strip().lower() for p in selector_clean.split("::") if p.strip()]
    ident_pkg = pkg_hex.lower().removeprefix("0x").lstrip("0")
    ident_mod = mod_name.lower()
    ident_fn = fn_name.lower()
    if len(parts) == 3:
        sel_pkg = parts[0].removeprefix("0x").lstrip("0")
        return parts[1] == ident_mod and parts[2] == ident_fn and sel_pkg == ident_pkg
    if len(parts) == 2:
        return parts[0] == ident_mod and parts[1] == ident_fn
    if len(parts) == 1:
        return parts[0] == ident_fn
    return False


def test_pkg72_12_pyth_feeds_17_protocols_and_score_key_normalization(tmp_path: Path) -> None:
    """Verify 12/12 verified Pyth feeds, sui_x_oracle_rules + 17/17 control emission, and >80% key match."""
    assert len(orch.VERIFIED_PYTH_PRICE_INFO_OBJECTS) == 12
    assert orch.DEFAULT_SAFE_MOVY_WORKERS == 6
    assert "sui_x_oracle_rules" in orch.TARGET_CONTROL_PROFILES

    ipc_dir = tmp_path / "ipc"
    runs_dir = tmp_path / "movy_runs"
    ipc_dir.mkdir(parents=True)
    (ipc_dir / "kuzu_l2_w1_w10_index.json").write_text('{"entries": []}', encoding="utf-8")

    # Seed realistic fuzz_meta.json + noisy existing control with foreign 0x and non-hex protocol prefixes
    af_pkg = orch.AFTERMATH_CORE_PACKAGE_ID
    af_fns = [
        f"{af_pkg}::pool::swap",
        f"{af_pkg}::pool::deposit",
        f"{af_pkg}::pool::withdraw",
        f"{af_pkg}::swap::swap_exact_in",
        f"{af_pkg}::router::route_trade",
    ]
    af_meta_dir = runs_dir / "aftermath" / "output_latest"
    af_meta_dir.mkdir(parents=True)
    (af_meta_dir / "fuzz_meta.json").write_text(
        json.dumps({"target_functions": af_fns}),
        encoding="utf-8",
    )
    (ipc_dir / "movy_control_aftermath.json").write_text(
        json.dumps({
            "function_scores": {
                "aftermath::pool::swap": 940,
                "aftermath::swap::swap_exact_in/910": 910,
                f"{orch.CETUS_CLMM_PACKAGE_ID}::pool::flash_swap": 990,  # foreign pkg -> must be dropped
                "stale_mod::audit_target": 915,  # synthetic suffix -> must be dropped
            }
        }),
        encoding="utf-8",
    )

    # Seed verified on-chain Pyth telemetry file so generate_target_movy_controls stays offline-deterministic
    (ipc_dir / "pyth_feed_telemetry.json").write_text(
        json.dumps({
            "status": "ONCHAIN_PYTH_PRICE_INFO",
            "onchain_object_id": orch.VERIFIED_PYTH_PRICE_INFO_OBJECTS["SUI_USD"],
            "price_info_object_id": orch.VERIFIED_PYTH_PRICE_INFO_OBJECTS["SUI_USD"],
            "price_info_objects": dict(orch.VERIFIED_PYTH_PRICE_INFO_OBJECTS),
            "feed_ids": list(orch.PYTH_CANONICAL_FEED_IDS.values()),
            "observed_price_usd": 3.42,
            "freshness_epoch_ms": 1793923544000,
            "epoch_ms": 1793923544000,
            "checkpoint": 341905794,
            "hermes_ready_only": False,
            "price_valid": True,
        }),
        encoding="utf-8",
    )

    written = orch.generate_target_movy_controls(
        ipc_dir=str(ipc_dir),
        movy_runs_dir=str(runs_dir),
        solver_witnesses_path=str(tmp_path / "no_witnesses.json"),
    )

    # All 12 MOVY_TARGETS + all 17 canonical protocols must be generated
    expected_12_movy = [
        "cetus_clmm",
        "navi_prime",
        "deepbook",
        "scallop_protocol",
        "suilend",
        "x_oracle",
        "sui_x_oracle_rules",
        "turbos_bucket_aftermath",
        "triplet1_cetus_navi_deepbook",
        "triplet2_scallop_suilend_xoracle",
        "w9_clmm_hydrated",
        "w10_orderbook_hydrated",
    ]
    for tgt in expected_12_movy + list(orch.CANONICAL_17_MOVY_PROTOCOLS.keys()):
        assert tgt in written, f"Missing movy_control_{tgt}.json"
        ctrl = json.loads(Path(written[tgt]).read_text(encoding="utf-8"))
        assert ctrl.get("function_scores"), f"Empty function_scores for {tgt}"
        assert ctrl.get("kuzu_index_complete") is True
        assert ctrl.get("pyth_feed_telemetry", {}).get("price_info_objects")
        assert len(ctrl["pyth_feed_telemetry"]["price_info_objects"]) == 12

    # Check Aftermath score-key normalization matches >80% of provided keys against fuzz_meta.json
    af_ctrl = json.loads(Path(written["aftermath"]).read_text(encoding="utf-8"))
    af_scores = af_ctrl["function_scores"]
    assert all(not k.startswith(orch.CETUS_CLMM_PACKAGE_ID.lower()) for k in af_scores)
    assert all(not k.startswith("aftermath::") for k in af_scores)
    matched = 0
    for key in af_scores:
        if any(
            _executor_matches_ident(key, *full_fn.split("::"))
            for full_fn in af_fns
        ):
            matched += 1
    match_ratio = matched / max(1, len(af_scores))
    assert match_ratio >= 0.80, f"Expected >=80% score key match ratio, got {match_ratio:.2%}: {af_scores}"


def test_pkg72_dual_graph_merge_preserves_rust_execution_edges(tmp_path: Path) -> None:
    """Verify refresh_live_leontief_sbf_and_arrow_to_ipc preserves Rust dual_graph_state.json live nodes/edges."""
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir(parents=True)
    ipc_dir.mkdir(parents=True)

    rust_dual_graph = {
        "protocol_nodes": {
            "LIVE_PROTO_CETUS_POOL": {
                "id": "LIVE_PROTO_CETUS_POOL",
                "label": "cetus_clmm::pool::flash_swap",
                "graph_plane": "PROTOCOL_GRAPH",
                "assertion_status": "Confirmed",
                "source_ref": "cetus_clmm",
                "observed_at": 1793923544,
                "package_digest": orch.CETUS_CLMM_PACKAGE_ID,
                "evidence_refs": ["run_pkg72_1"],
                "properties": {"protocol": "Cetus_CLMM"},
            }
        },
        "execution_nodes": {
            "LIVE_EXEC_KRIYA_SWAP": {
                "id": "LIVE_EXEC_KRIYA_SWAP",
                "label": "kriya::spot_dex::swap_token_x",
                "graph_plane": "EXECUTION_GRAPH",
                "assertion_status": "Confirmed",
                "source_ref": "kriya",
                "observed_at": 1793923545,
                "package_digest": orch.KRIYA_CLMM_PACKAGE_ID,
                "evidence_refs": ["run_pkg72_2"],
                "properties": {"protocol": "Kriya_CLMM"},
            }
        },
        "protocol_edges": [],
        "execution_edges": [
            {
                "id": "LIVE_EDGE_CETUS_TO_KRIYA",
                "source_id": "LIVE_PROTO_CETUS_POOL",
                "target_id": "LIVE_EXEC_KRIYA_SWAP",
                "relation": "CROSS_PROTOCOL_FLASH_FLOW",
                "assertion_status": "Confirmed",
                "weight": 0.42,
                "created_at": 1793923545,
            }
        ],
    }
    (mem_dir / "dual_graph_state.json").write_text(json.dumps(rust_dual_graph), encoding="utf-8")

    nodes, edges, stats = load_and_merge_persisted_dual_graph(mem_dir)
    node_ids = {n["node_id"] for n in nodes}
    edge_ids = {e["edge_id"] for e in edges}
    assert stats["graph_load_state"] == "persisted_dual_graph_merged"
    assert stats["canonical_anchor_nodes"] >= 174
    assert stats["persisted_live_nodes"] == 2
    assert stats["persisted_live_edges"] == 1
    assert "LIVE_PROTO_CETUS_POOL" in node_ids
    assert "LIVE_EXEC_KRIYA_SWAP" in node_ids
    assert "LIVE_EDGE_CETUS_TO_KRIYA" in edge_ids
    live_edge = next(e for e in edges if e["edge_id"] == "LIVE_EDGE_CETUS_TO_KRIYA")
    assert live_edge.get("weight") == 0.42

    res = orch.refresh_live_leontief_sbf_and_arrow_to_ipc(ipc_dir=ipc_dir, memory_dir=mem_dir)
    assert res["ok"] is True
    assert res["dual_graph_merge"]["persisted_live_edges"] == 1
    assert (ipc_dir / "leontief_atlas_priors.sbf").is_file()
    assert (ipc_dir / "leontief_atlas_priors.arrow").is_file()


def test_pkg72_kuzu_writeback_drain_revela_cpg_and_contagion_ptb_seeds(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SHADOW_ENABLE_LEGACY_KUZU_WRITES", "1")
    # Capacity fail-closed is covered by test_v24_engine_capacity_lifecycle;
    # isolate this legacy ingest regression from the host's remaining free disk.
    monkeypatch.setattr(
        "scripts.shadow_movy_l0_l9_engine._preflight_kuzu_cpg_disk_capacity",
        lambda _path: {"ok": True, "status": "OK"},
    )
    """Verify ipc_kuzu_writeback_edges drain, Revela->Kuzu CPG ingest, and contagion PTB seeds."""
    mem_dir = tmp_path / "memory"
    ipc_dir = tmp_path / "ipc"
    mem_dir.mkdir(parents=True)
    ipc_dir.mkdir(parents=True)

    # 1. Populate pending ipc_kuzu_writeback_edges matching Rust STRICT DDL
    bus_path = ipc_dir / "shadow_ipc_bus.sqlite3"
    conn = sqlite3.connect(str(bus_path), uri=False)
    try:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS ipc_kuzu_writeback_edges (
                edge_id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id TEXT NOT NULL,
                edge_type TEXT NOT NULL CHECK (edge_type IN ('TARGETS','TESTS_PROPERTY','SUPPORTS','REFUTES','DOCUMENTS')),
                src_node_id TEXT NOT NULL,
                dst_node_id TEXT NOT NULL,
                package_digest TEXT NOT NULL,
                disposition TEXT NOT NULL CHECK (disposition IN ('E1_CANDIDATE','E2_WITNESS','E3_VERIFIED','UNPROVEN','FALSIFIED')),
                consumed_by_kuzu INTEGER NOT NULL DEFAULT 0 CHECK (consumed_by_kuzu IN (0,1)),
                created_at_ms INTEGER NOT NULL
            ) STRICT"""
        )
        conn.executemany(
            """INSERT INTO ipc_kuzu_writeback_edges
               (job_id, edge_type, src_node_id, dst_node_id, package_digest, disposition, consumed_by_kuzu, created_at_ms)
               VALUES (?, ?, ?, ?, ?, ?, 0, 1793923544000)""",
            [
                ("job_1", "SUPPORTS", "kriya::spot_dex::swap_token_x", "PROP_TYPE_CONV", orch.KRIYA_CLMM_PACKAGE_ID, "E2_WITNESS"),
                ("job_2", "REFUTES", "navi_prime::string_tools::u64_to_string", "PROP_PREC", orch.NAVI_CORE_PACKAGE_ID, "FALSIFIED"),
                ("job_3", "TESTS_PROPERTY", "cetus_clmm::pool::flash_swap", "PROP_INV", orch.CETUS_CLMM_PACKAGE_ID, "UNPROVEN"),
            ],
        )
        conn.commit()
    finally:
        conn.close()

    drain_res = drain_ipc_kuzu_writeback_edges_to_kuzu(
        memory_dir=mem_dir,
        ipc_dir=ipc_dir,
        kuzu_cpg_db_path=mem_dir / "kuzu_cpg.db",
    )
    assert drain_res["ok"] is True
    assert drain_res["drained_count"] == 3
    assert drain_res["kuzu_links"]["edges_written"]["SUPPORTS"] == 1
    assert drain_res["kuzu_links"]["edges_written"]["REFUTES"] == 1
    assert drain_res["kuzu_links"]["unproven_non_refuting"] == 1
    assert (ipc_dir / "kuzu_cpg_projection.arrow").is_file()
    assert (ipc_dir / "kuzu_l2_w1_w10.arrow").is_file()

    # Confirm all 3 rows marked consumed_by_kuzu=1
    conn_chk = sqlite3.connect(str(bus_path), uri=False)
    try:
        remaining = conn_chk.execute(
            "SELECT COUNT(*) FROM ipc_kuzu_writeback_edges WHERE consumed_by_kuzu = 0"
        ).fetchone()[0]
    finally:
        conn_chk.close()
    assert remaining == 0

    # 2. Persist Revela decompiled .move and ingest via KuzuCpgEngine + W1..W10
    rev_dir = orch._resolve_validated_revela_output_dir(ipc_dir)
    sample_move = """module kriya::spot_dex {
        public entry fun swap_token_x(amount_in: u64): u64 {
            let out = amount_in;
            out
        }
    }"""
    saved_move = orch._persist_revela_decompiled_move(rev_dir, "/fake/spot_dex.mv", sample_move, 0)
    assert saved_move is not None and saved_move.is_file()
    rev_ingest = orch.ingest_revela_decompiled_into_kuzu_cpg(
        revela_dir=rev_dir,
        memory_dir=mem_dir,
        ipc_dir=ipc_dir,
        kuzu_cpg_db_path=mem_dir / "kuzu_cpg.db",
    )
    assert rev_ingest["ok"] is True
    assert rev_ingest["move_files"] == 1
    assert rev_ingest["w1_w10_queries_executed"] >= 1

    # 3. Emit cross-protocol PTB seeds from Leontief contagion pairs
    orch.refresh_live_leontief_sbf_and_arrow_to_ipc(ipc_dir=ipc_dir, memory_dir=mem_dir)
    ptb_res = emit_cross_protocol_ptb_seeds_from_contagion(
        ipc_dir=ipc_dir,
        memory_dir=mem_dir,
        checkpoint=341905794,
        max_seeds=6,
    )
    assert ptb_res["ok"] is True
    assert ptb_res["emitted_count"] >= 1
    assert ptb_res["sqlite_inserted"] >= 1
    # Re-emitting with same contagion pairs must deduplicate via deterministic seed_sha (excluding created_at_ms)
    ptb_res_2 = emit_cross_protocol_ptb_seeds_from_contagion(
        ipc_dir=ipc_dir,
        memory_dir=mem_dir,
        checkpoint=341905794,
        max_seeds=6,
    )
    assert ptb_res_2["ok"] is True
    assert ptb_res_2["sqlite_inserted"] == 0


def test_pkg72_antifp_string_tools_filter_cognition_and_parity_decoupling(tmp_path: Path) -> None:
    """Verify AntiFpGate blocks string_tools PrecisionLoss FPs, preserves Kriya TypeConversion, and decouples Tier-C."""
    gate = AntiFpGate()
    # Benign string formatting PrecisionLoss FP (Azure 413/424 class) must be rejected even with 2 solvers
    fp_res = gate.evaluate_candidate({
        "finding_id": "FP-STR-1",
        "target_function": "0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca::string_tools::u64_to_string",
        "root_cause_ast_sink": "PrecisionLoss in string_tools::u64_to_string",
        "oracle_triggered": "PrecisionLoss",
        "primary_solver_family": "MovyFuzzer",
        "secondary_solver_family": "Z3Smt",
        "delta_accum_net": 0.0,
        "non_vacuous_state": "CONFIRMED_NON_VACUOUS",
        "patched_control_executed": True,
        "patched_control": "ZERO_LOSS_PASS",
    })
    assert fp_res.passed is False
    assert fp_res.is_true_positive is False
    assert any("PrecisionLossOracle stdlib/utility" in r for r in fp_res.rejection_reasons)
    assert orch._is_benign_utility_precision_loss_crash("PrecisionLoss", "string_tools::u64_to_hexstring", "") is True
    assert orch._is_benign_utility_precision_loss_crash("TypeConversion", "spot_dex::swap_token_x", "") is False

    # Verify stale local-only Kriya args.json is detected and routed to hydrated on-chain 0xa0eba10b...
    kriya_out = tmp_path / "kriya_runs" / "kriya" / "output_latest"
    kriya_out.mkdir(parents=True)
    (kriya_out / "args.json").write_text(
        json.dumps({"locals": ["/srv/shadow/ref/move_targets/kriya"], "onchains": None, "checkpoint": None}),
        encoding="utf-8",
    )
    assert orch.detect_stale_local_only_args_json(kriya_out) is True
    kriya_mt = tmp_path / "move_targets" / "kriya"
    kriya_mt.mkdir(parents=True)
    (kriya_mt / "Move.toml").write_text('[package]\nname = "kriya"\n', encoding="utf-8")
    cmds = orch.build_rotating_17_plus_triplet_commands(
        movy_runs_dir=str(tmp_path / "kriya_runs"),
        move_targets_dir=str(tmp_path / "move_targets"),
    )
    assert "output_hydrated" in cmds["kriya"]
    assert orch.KRIYA_CLMM_PACKAGE_ID in cmds["kriya"]
    assert "--checkpoint" in cmds["kriya"]
    assert "--install-dir" in cmds["kriya"]

    # Verify triplet3 Kriya spot_dex::swap_token_x TypeConversion crash is routed to ipc_validation_queue
    # while string_tools PrecisionLoss FP is skipped
    vq_ipc = tmp_path / "vq_ipc"
    vq_ipc.mkdir(parents=True)
    vq_res = orch.enqueue_real_crash_candidates_to_validation_queue(
        [
            {
                "protocol": "navi_prime",
                "module": "string_tools",
                "function": "u64_to_string",
                "detector": "PrecisionLoss",
                "summary": "PrecisionLoss in string_tools::u64_to_string",
                "canonical_finding_key": "fp_str_key_1",
            },
            {
                "protocol": "triplet3_kriya_flowx_bluefin",
                "module": "spot_dex",
                "function": "swap_token_x",
                "detector": "TypeConversion",
                "summary": f"TypeConversion in {orch.KRIYA_CLMM_PACKAGE_ID}::spot_dex::swap_token_x",
                "canonical_finding_key": "kriya_tc_key_1",
            },
        ],
        ipc_dir=vq_ipc,
    )
    assert vq_res["ok"] is True
    assert vq_res["skipped_fp"] == 1
    assert vq_res["inserted"] == 1
    vq_conn = sqlite3.connect(str(vq_ipc / "shadow_ipc_bus.sqlite3"), uri=False)
    try:
        row = vq_conn.execute(
            "SELECT target_protocol, target_module, target_function, package_digest, primary_tool, status, evidence_tier FROM ipc_validation_queue"
        ).fetchone()
        ddl_sql = vq_conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='ipc_validation_queue'"
        ).fetchone()[0]
    finally:
        vq_conn.close()
    assert row == (
        "triplet3_kriya_flowx_bluefin",
        "spot_dex",
        "swap_token_x",
        orch.KRIYA_CLMM_PACKAGE_ID.lower(),
        "Movy",
        "PENDING",
        "E1",
    )
    assert "STRICT" in ddl_sql.upper()

    # Run cognition + AntiFpGate triage cycle over synthetic crash JSONs + Skry violations
    ipc_dir = tmp_path / "ipc"
    mem_dir = tmp_path / "memory"
    runs_dir = tmp_path / "movy_runs"
    (runs_dir / "navi_prime" / "output_latest" / "crashes").mkdir(parents=True)
    (runs_dir / "triplet3_kriya_flowx_bluefin" / "output_latest" / "crashes").mkdir(parents=True)
    ipc_dir.mkdir(parents=True)
    mem_dir.mkdir(parents=True)

    (runs_dir / "navi_prime" / "output_latest" / "crashes" / "fp1.json").write_text(
        json.dumps({
            "display": "PrecisionLoss in string_tools::u64_to_string",
            "outcome": {"findings": [{"oracle": "PrecisionLoss", "extra": "string_tools::u64_to_string"}]},
        }),
        encoding="utf-8",
    )
    (runs_dir / "triplet3_kriya_flowx_bluefin" / "output_latest" / "crashes" / "real1.json").write_text(
        json.dumps({
            "display": "TypeConversion in spot_dex::swap_token_x",
            "outcome": {"findings": [{"oracle": "TypeConversion", "extra": "spot_dex::swap_token_x"}]},
        }),
        encoding="utf-8",
    )

    cog_res = orch.run_pkg72_cognition_and_antifp_cycle(
        ipc_dir=ipc_dir,
        memory_dir=mem_dir,
        movy_runs_dir=runs_dir,
        force_sync_all_stores=False,
    )
    assert cog_res["ok"] is True
    assert cog_res["triage"]["atlas_4maps_identity_checked"] == 17
    assert cog_res["triage"]["atlas_4maps_identity_violations"] == 0
    assert cog_res["triage"]["utility_precision_loss_blocked"] == 1
    assert (ipc_dir / "antifp_triage_summary.json").is_file()

    # Verify sync_all_stores(enable_parity_stores=False) cleanly skips Tier-C without resetting stores
    cat_path = Path(__file__).resolve().parents[1] / "data" / "knowledge" / "advanced_domain_catalog.json"
    sync_res = sync_all_stores(
        memory_dir=mem_dir,
        catalog_path=cat_path,
        enable_parity_stores=False,
    )
    assert sync_res["arcadedb"]["status"] == "SKIPPED_TIER_C_PARITY_DISABLED"
    # PKG-148 Track 05: LadybugDB is the post-Kuzu PRIMARY store and is no longer
    # Tier-C parity-gated (UNAVAILABLE when the optional ladybug runtime is absent).
    assert sync_res["ladybugdb"]["status"] in {"EMBEDDED_SYNCED", "UNAVAILABLE"}
    assert "cognee_ecl" in sync_res
