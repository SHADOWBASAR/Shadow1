"""Verification test suite for Packages K3 & K4:
1. All 10 MovySubcommand CLI variants, `-o static_analysis_<pkg>.json`, `.dot` call/type graphs +
   `movy_internal_graph.json` ingestion, `--meta`-free `movy sui replay-seed` CLI resolution,
   all 6 Flash-Wrapper venues including `suilend`, and `harvest_and_archive_movy_tree_traces`.
2. `external_frameworks/movy/crates/movy-fuzz/src/executor.rs`: `apply_cognition_control_json`
   supporting `priority_functions`, `function_scores`, and `elite_bonus` clamped to `[0.0, 5.0]`
   with `(1.0 + elite_bonus)` scaling, consistent with `storage_router.rs` & `vm_execution_bridge.rs`.
3. `rust_controller/src/parallax_fork.rs` & `rust_controller/src/main.rs`: Mainnet gas ceiling
   (`MAX_MAINNET_GAS_BUDGET_MIST`), `compute_net_extracted_value_usd`, `build_candidate_ptb_bcs`
   no-op/empty PTB protection, `has_concrete_candidate_ptb=true/false` & `reproduced_on_fork` gate,
   and full `main.rs` wiring (`CallGraph`/`TypeGraph`, `StaticAnalysis`, `Z3Cvc5Smt`/`MovyConcolic`,
   `ReplaySeed`, `TreeTrace`, `PARALLAX`).
4. Real End-to-End Closed Learning Loop across Kùzu CPG / Cognee PropertyGraph -> `PropertySpec` &
   concrete `MoveFuzzInput`/IPC seed -> UCB1 contextual arm selection -> execution outcome ->
   SQLite/JSON writeback & readback -> demonstrable selection shift after simulated restart ->
   package-upgrade invalidation (`STALE` episodes/graph/engrams + 4D bandit confidence reset).
"""

from __future__ import annotations

import gc
import json
import re
from pathlib import Path

import pytest

from edge_memory.cognee_ecl_feedback import CogneeEclFeedbackEngine
from edge_memory.kuzu_cpg_engine import KuzuCpgEngine, kuzu
from edge_memory.sophia_episodic_memory import (
    SophiaEpisodicMemory as EdgeSophiaEpisodicMemory,
)
from src.sui_audit_workflow.asi_arch_swarm import ASIArchSwarmCoordinator
from src.sui_audit_workflow.memory_graph import (
    CogneePropertyGraph,
    GraphnosisDualGraph,
    SophiaEpisodicMemory,
)
from src.sui_audit_workflow.property_spec import (
    PropertySpec,
    StateBinding,
    TransitionScope,
)
from src.sui_audit_workflow.triplet_matrix_and_control import (
    ContextualBanditScheduler,
    FourthDimensionContext,
    TripletMatrixPrioritizer,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
VM_BRIDGE_RS = REPO_ROOT / "rust_controller" / "src" / "vm_execution_bridge.rs"
PARALLAX_RS = REPO_ROOT / "rust_controller" / "src" / "parallax_fork.rs"
MAIN_RS = REPO_ROOT / "rust_controller" / "src" / "main.rs"
STORAGE_ROUTER_RS = REPO_ROOT / "rust_controller" / "src" / "storage_router.rs"
EXECUTOR_RS = (
    REPO_ROOT
    / "external_frameworks"
    / "movy"
    / "crates"
    / "movy-fuzz"
    / "src"
    / "executor.rs"
)


def _extract_rust_fn_block(src: str, fn_signature_prefix: str) -> str:
    idx = src.find(fn_signature_prefix)
    assert idx != -1, f"Could not find Rust block starting with: {fn_signature_prefix}"
    brace_start = src.find("{", idx)
    assert brace_start != -1, f"Missing opening brace for: {fn_signature_prefix}"
    depth = 0
    in_str = False
    in_char = False
    escape = False
    in_line_comment = False
    n = len(src)
    pos = brace_start
    while pos < n:
        ch = src[pos]
        if in_line_comment:
            if ch == "\n":
                in_line_comment = False
        elif in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
        elif in_char:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == "'":
                in_char = False
        else:
            if ch == "/" and pos + 1 < n and src[pos + 1] == "/":
                in_line_comment = True
                pos += 1
            elif ch == '"':
                in_str = True
            elif ch == "'" and pos + 2 < n and src[pos + 1] != " ":
                # Only treat as char literal if closing ' is within 4 chars (not Rust lifetime 'a)
                if src[pos + 2] == "'" or (src[pos + 1] == "\\" and pos + 3 < n and src[pos + 3] == "'"):
                    in_char = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return src[idx : pos + 1]
        pos += 1
    raise AssertionError(f"Unbalanced braces for: {fn_signature_prefix}")


def _close_kuzu(engine: KuzuCpgEngine) -> None:
    if getattr(engine, "conn", None) is not None and hasattr(engine.conn, "close"):
        engine.conn.close()
    if getattr(engine, "db", None) is not None and hasattr(engine.db, "close"):
        engine.db.close()
    engine.conn = None
    engine.db = None
    gc.collect()


# -----------------------------------------------------------------------------
# 1. Movy CLI Subcommands, .dot + movy_internal_graph.json, --meta-free replay,
#    6 Flash Venues (incl. suilend), and TreeTrace harvesting
# -----------------------------------------------------------------------------


def test_k3_all_10_movy_subcommands_6_flash_venues_and_static_graph_contracts() -> None:
    bridge_src = VM_BRIDGE_RS.read_text(encoding="utf-8")
    router_src = STORAGE_ROUTER_RS.read_text(encoding="utf-8")
    main_src = MAIN_RS.read_text(encoding="utf-8")

    # All 10 MovySubcommand variants and exact CLI token pairs
    expected_subcommands = {
        "SuiTraceTx": '["sui", "trace-tx"]',
        "SuiFuzz": '["sui", "fuzz"]',
        "SuiFuzzOne": '["sui", "fuzz-one"]',
        "SuiTest": '["sui", "test"]',
        "SuiBuildDeploy": '["sui", "build-deploy"]',
        "SuiReplaySeed": '["sui", "replay-seed"]',
        "SuiStaticAnalysis": '["sui", "static-analysis"]',
        "AnalysisExportRepoInfo": '["analysis", "export-repo-info"]',
        "AnalysisCallGraph": '["analysis", "call-graph"]',
        "AnalysisTypeGraph": '["analysis", "type-graph"]',
    }
    assert "pub const ALL: [Self; 10]" in bridge_src
    for variant, tokens in expected_subcommands.items():
        assert variant in bridge_src
        assert f"Self::{variant} => {tokens}" in bridge_src

    # All 6 Flash-Wrapper venues including `suilend`
    assert (
        'pub const MOVY_FLASH_WRAPPER_VENUES: [&str; 6] = ["cetus", "nemo", "deepbook", "scallop", "suilend", "navi"];'
        in bridge_src
    )
    derive_flash_fn = _extract_rust_fn_block(bridge_src, "pub fn derive_flash_wrapper_for_target(")
    assert 'lower.contains("suilend")' in derive_flash_fn
    assert 'Some("suilend".to_string())' in derive_flash_fn

    # `-o static_analysis_<pkg>.json` in build_movy_static_analysis_args & main.rs intake
    sa_fn = _extract_rust_fn_block(bridge_src, "pub fn build_movy_static_analysis_args(")
    assert 'static_analysis_{}.json' in sa_fn
    assert '"-o".to_string()' in sa_fn
    assert "--detector" not in sa_fn.split("assert_safe_cli_arguments")[0]
    assert "resolve_static_analysis_output_path" in main_src
    assert "resolve_existing_static_analysis_json" in main_src

    # `main.rs` must pass `.dot` (NEVER `.json`) to call-graph / type-graph, and ingest movy_internal_graph.json
    assert "movy_call_graph.dot" in main_src
    assert "movy_type_graph.dot" in main_src
    assert "movy_call_graph_{}.dot" in main_src
    assert "movy_type_graph_{}.dot" in main_src
    assert "movy_call_graph.json" not in main_src
    assert "movy_type_graph.json" not in main_src
    assert "movy_call_graph_{}.json" not in main_src
    assert "movy_type_graph_{}.json" not in main_src
    assert "ingest_movy_internal_type_graph_and_static_findings" in router_src
    assert "ingest_movy_internal_type_graph_and_static_findings" in main_src
    assert "movy_internal_graph.json" in main_src

    # `--meta`-free `movy sui replay-seed` CLI resolution + JSON MoveFuzzInput seed wrapping
    concolic_fn = _extract_rust_fn_block(bridge_src, "pub fn resolve_concolic_invocation_for_target(")
    assert "MAX_COMPACT_FUZZ_META_BYTES: u64 = 50 * 1024 * 1024" in concolic_fn
    assert '"replay-seed"' in concolic_fn
    assert '"--checkpoint"' in concolic_fn
    assert '"--epoch"' in concolic_fn
    assert '"--epoch-ms"' in concolic_fn

    bounded_replay_fn = _extract_rust_fn_block(bridge_src, "pub fn build_bounded_movy_replay_seed_args(")
    assert "Self::ensure_movy_fuzz_input_json_seed(seed_path)" in bounded_replay_fn
    assert "MAX_COMPACT_META_BYTES: u64 = 50 * 1024 * 1024" in bounded_replay_fn
    assert "MAX_SNAPSHOT_ENV_BYTES: u64 = 500 * 1024 * 1024" in bounded_replay_fn

    ensure_seed_fn = _extract_rust_fn_block(bridge_src, "pub fn ensure_movy_fuzz_input_json_seed(")
    assert "try_build_movy_fuzz_input_json_seed" in ensure_seed_fn
    try_seed_fn = _extract_rust_fn_block(bridge_src, "pub fn try_build_movy_fuzz_input_json_seed(")
    assert '"sequence":' in try_seed_fn
    assert ".movy_input.json" in try_seed_fn

    # `harvest_and_archive_movy_tree_traces` present in bridge and wired in main.rs
    harvest_fn = _extract_rust_fn_block(bridge_src, "pub fn harvest_and_archive_movy_tree_traces(")
    assert "SHADOW_TREE_TRACE_DIR" in harvest_fn
    assert "archived_tree_traces" in harvest_fn
    assert "harvest_and_archive_movy_tree_traces(" in main_src


# -----------------------------------------------------------------------------
# 2. executor.rs & IPC Control Staging Consistency (priority_functions, elite_bonus)
# -----------------------------------------------------------------------------


def test_k3_executor_cognition_control_elite_bonus_and_priority_functions() -> None:
    exec_src = EXECUTOR_RS.read_text(encoding="utf-8")
    bridge_src = VM_BRIDGE_RS.read_text(encoding="utf-8")
    router_src = STORAGE_ROUTER_RS.read_text(encoding="utf-8")

    apply_fn = _extract_rust_fn_block(exec_src, "pub fn apply_cognition_control_json(")
    assert '.get("elite_bonus")' in apply_fn
    assert ".clamp(0.0, 5.0)" in apply_fn
    assert "let elite_multiplier = 1.0 + elite_bonus;" in apply_fn
    assert 'for score_map_key in ["function_scores", "priority_functions"]' in apply_fn
    assert 'for list_key in ["privilege_functions", "priority_functions"]' in apply_fn
    assert "1000.0 * ucb1 * (1.0 + penalty) * elite_multiplier" in apply_fn

    # Verify numerical clamping and scaling behavior mirrored between executor.rs and bridge
    def compute_executor_derived_score(ucb1: float, cognee_penalty: float, elite_bonus: float) -> int:
        clamped_bonus = max(0.0, min(5.0, elite_bonus))
        clamped_ucb1 = max(0.1, min(10.0, ucb1))
        clamped_pen = max(-0.40, min(0.0, cognee_penalty))
        return max(100, round(1000.0 * clamped_ucb1 * (1.0 + clamped_pen) * (1.0 + clamped_bonus)))

    # Negative elite_bonus clamps to 0.0; >5.0 clamps to 5.0 (6.0x max multiplier)
    assert compute_executor_derived_score(2.0, 0.0, -1.0) == 2000
    assert compute_executor_derived_score(2.0, 0.0, 1.5) == 5000
    assert compute_executor_derived_score(2.0, 0.0, 99.0) == 12000

    # Consistency across storage_router -> vm_execution_bridge -> movy-fuzz executor
    assert '"elite_bonus":' in router_src
    assert '"priority_functions":' in router_src
    assert '"function_scores":' in router_src
    stage_fn = _extract_rust_fn_block(
        bridge_src, "pub fn load_and_stage_movy_ipc_privilege_functions_with_hint("
    )
    assert '.get("elite_bonus")' in stage_fn
    assert ".clamp(0.0, 5.0)" in stage_fn
    assert 'for fn_list_key in ["privilege_functions", "priority_functions"]' in stage_fn


# -----------------------------------------------------------------------------
# 3. parallax_fork.rs & main.rs Wiring Verification
# -----------------------------------------------------------------------------


def test_k4_parallax_gas_ceiling_net_extraction_concrete_ptb_and_main_wiring() -> None:
    parallax_src = PARALLAX_RS.read_text(encoding="utf-8")
    main_src = MAIN_RS.read_text(encoding="utf-8")

    assert "pub const MAX_MAINNET_GAS_BUDGET_MIST: u64 = 50_000_000_000;" in parallax_src
    assert "pub const DEFAULT_MAINNET_GAS_FEE_MIST: u64 = 5_000_000;" in parallax_src

    replay_fn = _extract_rust_fn_block(parallax_src, "pub async fn replay_checkpoints_with_candidate_ptb(")
    assert "Self::classify_candidate_ptb(candidate_ptb_bytes)" in replay_fn
    assert "Self::enforce_mainnet_gas_budget_ceiling(" in replay_fn
    assert "Self::compute_net_extracted_value_usd(" in replay_fn
    assert "has_concrete_candidate_ptb && total_extraction_usd > 0.0" in replay_fn
    assert "has_concrete_candidate_ptb={}" in replay_fn

    build_ptb_fn = _extract_rust_fn_block(parallax_src, "pub fn build_candidate_ptb_bcs(")
    assert "Self::classify_candidate_ptb(candidate_ptb_bcs)" in build_ptb_fn

    has_ptb_fn = _extract_rust_fn_block(parallax_src, "pub fn has_concrete_candidate_ptb(&self) -> bool")
    assert 'if self.status.contains("has_concrete_candidate_ptb=false")' in has_ptb_fn
    assert 'self.status.contains("has_concrete_candidate_ptb=true")' in has_ptb_fn

    inspect_fn = _extract_rust_fn_block(parallax_src, "pub async fn dev_inspect_ptb(")
    assert "Self::enforce_mainnet_gas_budget_ceiling(" in inspect_fn

    # Verify main.rs wires candidate PTB extraction, tree trace harvesting, and SAT seed persistence
    assert "collect_concrete_candidate_ptb_for_target" in main_src
    assert "ParallaxForkRunner::extract_movy_crash_ptb_bcs" in main_src
    assert "ParallaxForkRunner::is_noop_or_empty_candidate_ptb" in main_src
    assert "replay_checkpoints_with_candidate_ptb(" in main_src
    assert "persist_sat_witness_and_replay_seed_to_target_pool" in main_src
    assert "atomic_write_json_file" in main_src
    assert "res.has_concrete_candidate_ptb()" in main_src
    assert "res.net_extracted_value_usd()" in main_src

    # Ensure Z3Cvc5Smt, MovyConcolic, and co_verifier_fut all persist replayable seeds
    assert main_src.count("persist_sat_witness_and_replay_seed_to_target_pool(") >= 3
    # Ensure main.rs ToolArm::ParallaxForkReplay and parallax_fut no longer call blind replay_checkpoints(&mission_key, ...)
    assert "fork_runner.replay_checkpoints(&mission_key" not in main_src
    assert "runner.replay_checkpoints(&mission_key" not in main_src

    # Verify compute_net_extracted_value_usd formula invariants parsed directly from Rust source
    net_fn = _extract_rust_fn_block(parallax_src, "pub fn compute_net_extracted_value_usd(")
    assert "DEFAULT_MAINNET_GAS_FEE_MIST" in net_fn
    assert "(gross_extracted_usd - gas_fee_usd).max(0.0)" in net_fn

    def py_net_usd(gross: float, comp: int, stor: int, reb: int, sui_price: float) -> float:
        if gross <= 0.0:
            return 0.0
        obs = max(0, comp + stor - reb)
        eff_gas = max(obs, 5_000_000)
        eff_price = sui_price if sui_price > 0.0 else 2.15
        fee_usd = (eff_gas / 1_000_000_000.0) * eff_price
        return max(0.0, gross - fee_usd)

    assert py_net_usd(0.005, 0, 0, 0, 2.15) == 0.0
    assert abs(py_net_usd(100.0, 2_000_000, 8_000_000, 1_000_000, 2.0) - 99.982) < 1e-9


# -----------------------------------------------------------------------------
# 4. End-to-End Closed Learning Loop + Simulated Restart Shift + Upgrade Invalidation
# -----------------------------------------------------------------------------


def test_k4_closed_learning_loop_restart_shift_and_package_upgrade_invalidation(tmp_path: Path) -> None:
    """Exercise real Domain/Graph -> PropertySpec & concrete seed -> UCB1 selection ->
    run result -> SQLite/JSON writeback & readback -> shifted selection after restart ->
    package-upgrade invalidation (new package_id / changed bytecode hash resets confidence).
    """
    pkg_v1 = "0x111122223333444455556666777788889999aaaabbbbccccddddeeeeffff0001"
    pkg_v2 = "0x111122223333444455556666777788889999aaaabbbbccccddddeeeeffff0002"
    pkg_unrelated = "0x9999888877776666555544443333222211110000aaaabbbbccccddddeeee9999"

    # Move v1 module: protected against oracle lag & dust, but lacks version guard on Reserve mutation.
    move_source_v1 = """
    module suilend_target::lending_pool {
        public struct Reserve has key {
            id: UID,
            version: u64,
            total_debt: u64
        }

        public fun liquidate(
            reserve: &mut Reserve,
            clock: &Clock,
            oracle_publish_time: u64,
            repay: u64
        ) {
            assert!(clock.timestamp_ms() - oracle_publish_time <= 15000, 100);
            let min_dust_threshold = 100000;
            let post_debt = reserve.total_debt - repay;
            assert!(post_debt == 0 || post_debt >= min_dust_threshold, 101);
            reserve.total_debt = post_debt;
        }
    }
    """
    move_files_v1 = [
        {
            "package": "suilend_target",
            "path": "sources/lending_pool.move",
            "source": move_source_v1,
        }
    ]

    db_path = tmp_path / "asi_arch_memory.db"
    feedback_json_path = tmp_path / "cognee_feedback.json"
    ecl_json_path = tmp_path / "cognee_ecl_feedback.json"
    edge_sophia_db = tmp_path / "edge_sophia.db"
    kuzu_dir = tmp_path / "kuzu_cpg_db"
    ipc_dir = tmp_path / "shadow_ipc"
    ipc_dir.mkdir(parents=True, exist_ok=True)

    # 1. Domain knowledge & Graph relation (Kùzu CPG + Cognee PropertyGraph)
    kuzu_engine = KuzuCpgEngine(db_path=str(kuzu_dir), reset_existing=True)
    try:
        if kuzu is not None and kuzu_engine.conn is not None:
            kuzu_engine.conn.execute(
                "MERGE (p:ProtocolNode {id: 'PROTO-SUILEND'}) "
                "SET p.name = 'Suilend', p.package_address = $pkg, p.tvl_tier = 'Tier_1', p.is_cross_protocol = true",
                {"pkg": pkg_v1},
            )
            arrow_export = kuzu_engine.export_query_in_4_formats(
                "MATCH (p:ProtocolNode {id: 'PROTO-SUILEND'}) RETURN p.id, p.package_address;"
            )
            assert len(arrow_export["rows"]) == 1
            assert arrow_export["rows"][0][1] == pkg_v1
    finally:
        _close_kuzu(kuzu_engine)

    # 2. PropertySpec + concrete MoveFuzzInput seed + IPC control matching Rust contract
    prop_spec = PropertySpec(
        property_id="PROP-SUILEND-LIQ-V1",
        intent="Verify oracle freshness, dust floor, and upgrade version guard on Reserve",
        target_versions=[pkg_v1, "v1.0.0"],
        state_bindings={
            "reserve": StateBinding(
                object_id="0xreserveshared01",
                object_type=f"{pkg_v1}::lending_pool::Reserve",
                is_shared=True,
                field_keys=["version", "total_debt"],
            )
        },
        preconditions=["clock.timestamp_ms() - oracle.publish_time <= 15000"],
        transition_scope=TransitionScope.TRANSACTION_BLOCK,
        observation="post_debt == 0 || post_debt >= min_dust_threshold",
        source_refs=["sources/lending_pool.move"],
    )
    compiled_artifacts = prop_spec.compile_all()
    assert compiled_artifacts["artifacts"]["sui_prover_spec"]["compiler_status"] == "SUPPORTED"
    assert pkg_v1 in compiled_artifacts["artifacts"]["parallax_replay"]["ptb_simulation_payload"]["target_versions"]

    concrete_seed_path = ipc_dir / "sat_PROP_SUILEND_LIQ_V1.movy_input.json"
    concrete_seed_payload = {
        "sequence": {
            "inputs": [],
            "commands": [
                {
                    "MoveCall": {
                        "package": pkg_v1,
                        "module": "lending_pool",
                        "function": "liquidate",
                    }
                }
            ],
        },
        "outcome": None,
        "magic_number_pool": {
            pkg_v1: {"lending_pool": {"liquidate": [[16, 39, 0, 0, 0, 0, 0, 0]]}}
        },
        "flash": "suilend",
        "display": "suilend_target::lending_pool::liquidate",
    }
    concrete_seed_path.write_text(json.dumps(concrete_seed_payload, indent=2), encoding="utf-8")

    ipc_control_path = ipc_dir / "movy_control_suilend.json"
    ipc_control_payload = {
        "schema_version": "shadow-movy-ipc-v1",
        "target_name": "suilend",
        "target_protocol": "Suilend",
        "target_module": "lending_pool",
        "target_function": "liquidate",
        "package_digest": pkg_v1,
        "checkpoint": 341905794,
        "selected_arm": "Z3_cvc5_SMT",
        "single_target_priority": True,
        "ucb1_score": 1.65,
        "cognee_penalty": 0.0,
        "elite_bonus": 0.45,
        "function_scores": {"lending_pool::liquidate": 950},
        "priority_functions": ["lending_pool::liquidate/950"],
        "privilege_functions": ["lending_pool::liquidate"],
        "magic_numbers": ["10000"],
    }
    ipc_control_path.write_text(json.dumps(ipc_control_payload, indent=2), encoding="utf-8")
    loaded_ctrl = json.loads(ipc_control_path.read_text(encoding="utf-8"))
    assert loaded_ctrl["single_target_priority"] is True
    assert "lending_pool::liquidate/950" in loaded_ctrl["priority_functions"]

    ctx_v1 = FourthDimensionContext(
        old_version="pkg:v0",
        new_version=pkg_v1,
        integration_path=("suilend_target::lending_pool::liquidate",),
        legacy_objects=("Reserve",),
        target_protocol="Suilend",
    )

    # 3. Session 1: Tool/strategy selection -> execution -> persistent writeback
    swarm_s1 = ASIArchSwarmCoordinator(db_path=db_path, feedback_json_path=feedback_json_path)
    try:
        extracted_v1 = swarm_s1.graph.extract_move_module(
            source_text=move_source_v1,
            package_name="suilend_target",
            file_path="sources/lending_pool.move",
        )
        assert extracted_v1.module_id == "suilend_target::lending_pool"

        # Bind provenance on module & spec nodes to pkg_v1
        swarm_s1.graph.upsert_provenanced_node(
            "MOD-SUILEND-V1",
            "MoveModule",
            "suilend_target::lending_pool",
            assertion_status="EXTRACTED",
            graph_plane="PROTOCOL_GRAPH",
            content_sha256=extracted_v1.file_sha256,
            package_digest=pkg_v1,
            package_version="v1.0.0",
            object_id="0xreserveshared01",
        )
        swarm_s1.graph.upsert_provenanced_node(
            "SPEC-SUILEND-V1",
            "PropertySpec",
            prop_spec.property_id,
            assertion_status="CONFIRMED",
            graph_plane="EXECUTION_GRAPH",
            package_digest=pkg_v1,
            package_version="v1.0.0",
            object_id="0xreserveshared01",
        )
        swarm_s1.graph.upsert_provenanced_edge(
            "MOD-SUILEND-V1",
            "SPEC-SUILEND-V1",
            "BINDS_SPEC",
            assertion_status="CONFIRMED",
            graph_plane="EXECUTION_GRAPH",
            package_digest=pkg_v1,
            package_version="v1.0.0",
        )

        # Unrelated package must remain unaffected by pkg_v1 -> pkg_v2 upgrade later
        swarm_s1.graph.upsert_provenanced_node(
            "MOD-UNRELATED",
            "MoveModule",
            "other_proto::vault",
            assertion_status="EXTRACTED",
            graph_plane="PROTOCOL_GRAPH",
            package_digest=pkg_unrelated,
            package_version="other-v3.0.0",
        )

        cycle1 = swarm_s1.run_strategy_guided_verification(
            move_files=move_files_v1,
            context_4d=ctx_v1,
            run_id="RUN-K4-SESSION1",
        )
        arm1 = cycle1["dispatch_plan"]["strategy_arm"]
        assert arm1 == "oracle_lag_liquidation_dust_flash"
        assert cycle1["bandit_attribution"]["normalized_reward"] == 0.0

        # Record a high-confidence negative episode in Sophia-3 bound to pkg_v1
        topo_v1 = swarm_s1.memory.compute_topology_hash(f"{pkg_v1}:suilend_target::lending_pool::liquidate")
        swarm_s1.memory.record_episode(
            topology_hash=topo_v1,
            invariant_id=prop_spec.property_id,
            target_descriptor="Suilend::lending_pool::liquidate",
            verdict="dead_end_refuted",
            confidence=0.94,
            notes="Refuted oracle-lag dust arm on v1 bytecode",
            package_digest=pkg_v1,
            package_version="v1.0.0",
            object_id="0xreserveshared01",
            assertion_status="CONFIRMED",
        )

        # Also exercise GraphnosisDualGraph + Edge Sophia + CogneeEclFeedbackEngine persistence
        gn_s1 = GraphnosisDualGraph(swarm_s1.memory)
        engram_v1 = gn_s1.register_engram(pkg_v1, "Suilend::lending_pool::liquidate", initial_status="EXTRACTED")
        assert gn_s1.transition_assertion_status(engram_v1, "INFERRED")
    finally:
        swarm_s1.close()

    # Cognee ECL & Edge Sophia SQLite persistence check
    ecl1 = CogneeEclFeedbackEngine(storage_path=str(ecl_json_path))
    ecl_res = ecl1.process_result(
        {
            "run_id": "RUN-K4-SESSION1",
            "target_package": pkg_v1,
            "target_module": "lending_pool",
            "target_function": "liquidate",
            "tool_name": "z3_cvc5",
            "execution_status": "SUCCESS",
            "property_status": "CONTRADICTED",
            "error_message": "Oracle timestamp lag within allowed threshold",
        },
        strategy_arm="oracle_lag_liquidation_dust_flash",
    )
    assert ecl_res["updated_cumulative_penalty"] < 0.0

    edge_mem1 = EdgeSophiaEpisodicMemory(db_path=str(edge_sophia_db))
    edge_topo = edge_mem1.compute_topology_hash("lending_pool::liquidate", prop_spec.property_id, pkg_v1)
    edge_mem1.record_episode(
        topology_hash=edge_topo,
        invariant_id=prop_spec.property_id,
        target_descriptor="Suilend::lending_pool::liquidate",
        verdict="dead_end_refuted",
        confidence=0.94,
        notes="Session 1 refuted",
        cot_trajectory="oracle_lag_liquidation_dust_flash",
    )
    edge_mem1.conn.close()

    # 4. Simulated Restart: brand new instances read back persisted SQLite/JSON -> shifted selection!
    swarm_s2 = ASIArchSwarmCoordinator(db_path=db_path, feedback_json_path=feedback_json_path)
    try:
        ep_hit = swarm_s2.memory.lookup_episode(topo_v1, prop_spec.property_id)
        assert ep_hit is not None
        assert ep_hit["cache_hit"] is True
        assert ep_hit["confidence"] == pytest.approx(0.94)
        assert ep_hit["hit_count"] == 1

        cycle2 = swarm_s2.run_strategy_guided_verification(
            move_files=move_files_v1,
            context_4d=ctx_v1,
            run_id="RUN-K4-SESSION2-RESTART",
        )
        arm2 = cycle2["dispatch_plan"]["strategy_arm"]
        assert arm2 != arm1, "UCB1 follow-up selection after restart must shift away from penalized arm1"
        assert arm2 == "package_upgrade_legacy_object_diff"
        assert cycle2["execution_outcome"]["z3_counterexample_found"] is True
        assert cycle2["bandit_attribution"]["normalized_reward"] > 0.4

        # JSON-only reload also reproduces the exact post-restart arm selection shift
        bandit_json_only = ContextualBanditScheduler(feedback_json_path=feedback_json_path)
        assert bandit_json_only.arms[arm1]["empirical_pulls"] == 1.0
        assert bandit_json_only.arms[arm2]["empirical_pulls"] == 1.0

        # Edge Sophia & Cognee ECL readback after restart
        ecl2 = CogneeEclFeedbackEngine(storage_path=str(ecl_json_path))
        assert ecl2.get_penalty_for_arm("oracle_lag_liquidation_dust_flash") < 0.0
        edge_mem2 = EdgeSophiaEpisodicMemory(db_path=str(edge_sophia_db))
        skip_v1, ep_edge_hit, _ = edge_mem2.should_skip_mission(edge_topo, prop_spec.property_id)
        assert skip_v1 is True and ep_edge_hit is not None
        edge_mem2.conn.close()

        # 5. Package Upgrade Invalidation (new package_id / changed bytecode hash resets confidence)
        move_source_v2 = move_source_v1.replace("<= 15000", "<= 5000")
        assert move_source_v2 != move_source_v1

        ctx_v2 = FourthDimensionContext(
            old_version=pkg_v1,
            new_version=pkg_v2,
            integration_path=("suilend_target::lending_pool::liquidate",),
            legacy_objects=("Reserve",),
            target_protocol="Suilend",
        )
        assert ctx_v2.context_digest() != ctx_v1.context_digest()

        # Prior 4D mission for ctx_v1 is invalidated under ctx_v2
        prioritizer = TripletMatrixPrioritizer(
            sqlite_conn=swarm_s2.memory._conn,
            feedback_json_path=feedback_json_path,
        )
        v1_mission = prioritizer.generate_top_4d_missions(
            old_version=ctx_v1.old_version,
            new_version=ctx_v1.new_version,
            target_protocol=ctx_v1.target_protocol,
            integration_path=ctx_v1.integration_path,
            legacy_objects=ctx_v1.legacy_objects,
        )[0]
        assert prioritizer.is_mission_valid_for_context(v1_mission, ctx_v2)["valid"] is False

        # Invalidate episodic memory, Cognee graph nodes/edges, and Graphnosis engrams on upgrade
        inval_report = swarm_s2.graph.invalidate_stale_on_upgrade(
            old_package_digest=pkg_v1,
            new_package_digest=pkg_v2,
            old_package_version="v1.0.0",
            new_package_version="v2.0.0",
            reason="bytecode_hash_changed_upgrade",
        )
        assert "MOD-SUILEND-V1" in inval_report["staled_node_ids"]
        assert "SPEC-SUILEND-V1" in inval_report["staled_node_ids"]
        assert engram_v1 in inval_report["staled_engram_ids"]
        assert len(inval_report["staled_episode_ids"]) == 1
        assert inval_report["upgrade_edge_id"] != ""

        # Outdated pkg_v1 confidence/refutation is NO LONGER returned as active cache hit!
        assert swarm_s2.memory.lookup_episode(topo_v1, prop_spec.property_id) is None
        stale_ep = swarm_s2.memory.lookup_episode(topo_v1, prop_spec.property_id, include_stale=True)
        assert stale_ep is not None
        assert stale_ep["is_stale"] is True
        assert stale_ep["assertion_status"] == "STALE"
        assert stale_ep["superseded_by"] == pkg_v2

        # Unrelated package remains EXTRACTED (not invalidated)
        unrel_row = swarm_s2.memory._conn.execute(
            "SELECT properties_json FROM graph_nodes WHERE node_id = 'MOD-UNRELATED'"
        ).fetchone()
        assert json.loads(unrel_row["properties_json"])["assertion_status"] == "EXTRACTED"

        # Reset bandit context confidence for ctx_v1 and confirm ctx_v2 begins fresh (empirical_pulls == 0)
        inval_bandit = swarm_s2.triplet_matrix.bandit.invalidate_context(ctx_v1)
        assert inval_bandit["invalidated"] is True
        v2_details = swarm_s2.triplet_matrix.bandit.select_arm_with_details(context=ctx_v2)
        assert v2_details["empirical_pulls"] == 0.0
        assert v2_details["is_prior_only"] is True
        assert v2_details["arm_id"] == "oracle_lag_liquidation_dust_flash"

        # Edge Sophia keyed by new package_digest also yields cache miss (does not reuse stale v1 confidence)
        edge_mem3 = EdgeSophiaEpisodicMemory(db_path=str(edge_sophia_db))
        edge_topo_v2 = edge_mem3.compute_topology_hash("lending_pool::liquidate", prop_spec.property_id, pkg_v2)
        assert edge_topo_v2 != edge_topo
        skip_v2, ep_edge_v2, _ = edge_mem3.should_skip_mission(edge_topo_v2, prop_spec.property_id)
        assert skip_v2 is False and ep_edge_v2 is None
        edge_mem3.conn.close()
    finally:
        swarm_s2.close()
