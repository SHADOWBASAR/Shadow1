#!/usr/bin/env python3
"""Build the PKG-148 SHADOW framework function map with a real Move AST.

The canonical index stays read-only input. No full scan, DB/Graph/VM
mutation, Movy execution, installation, or runtime acceptance is performed.
PKG-148 upgrades the Tree-sitter section from STRUCTURAL_ONLY to a real
``tree_sitter.Language`` parse of real Move modules whenever a usable
backend exists (Linux container or the Primary grammar object); otherwise
the honest unavailable status is reported. Import success alone never
claims a parse, and no count is ever invented.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import Any, Iterable, Mapping

ROOT = Path(__file__).resolve().parents[2]
INDEX_DEFAULT = ROOT / "docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json"
JSON_DEFAULT = ROOT / "docs/reports/2026-12-24-pkg148-tree-sitter-move.json"
MD_DEFAULT = ROOT / "docs/reports/2026-12-24-pkg148-tree-sitter-move.md"
# Compatibility names used by the existing B-side tests and callers.
DEFAULT_INDEX = INDEX_DEFAULT
DEFAULT_JSON = JSON_DEFAULT
DEFAULT_MD = MD_DEFAULT
TASK_ID = "PKG-148-TREE-SITTER-MOVE-AST-20261224"
MAP_SCHEMA_VERSION = "pkg148-framework-function-map-v2"

try:  # package import (pytest) and direct script execution both stay supported
    from scripts.indexing import move_tree_sitter_probe as _move_tree_sitter_probe
except ImportError:  # direct execution: python scripts/indexing/build_framework_function_map.py
    sys.path.insert(0, str(ROOT))
    from scripts.indexing import move_tree_sitter_probe as _move_tree_sitter_probe
# Immutable historical package boundary recorded in docs/progress.json.  A
# remote-tracking ref is not a package boundary: after a push it points at
# HEAD and would incorrectly hide the PKG-145/146 reader changes.
PACKAGE_DIFF_BASE = "27336f97de2a271ed0f68443ba980331e0e21a4d"
# Immutable PKG-147 boundary (Azure-only runtime and oracle delivery) used as
# committed-diff base while PKG-147/PKG-148 subjects sit at HEAD.
PKG148_DIFF_BASE = "92a676315d2381f561f59a7a18a404b909fe327e"
CATEGORIES = ["movy_v0_0_4", "bus_ipc", "graph_stores", "rust_modules", "python_modules", "tree_sitter", "per_package_reader"]
MOVY = [
    ("sui", "TraceTx", "trace-tx"), ("sui", "Fuzz", "fuzz"),
    ("sui", "FuzzOne", "fuzz-one"), ("sui", "Test", "test"),
    ("sui", "BuildDeploy", "build-deploy"), ("sui", "ReplaySeed", "replay-seed"),
    ("sui", "StaticAnalysis", "static-analysis"),
    ("analysis", "ExportRepoInfo", "export-repo-info"),
    ("analysis", "CallGraph", "call-graph"), ("analysis", "TypeGraph", "type-graph"),
]
BUILDERS = {
    "sui fuzz": [("rust_controller/src/vm_execution_bridge.rs", "build_movy_cmd_args"), ("rust_controller/src/framework_adapters.rs", "build_movy_autonomous_cli_args")],
    "sui static-analysis": [("rust_controller/src/vm_execution_bridge.rs", "build_movy_static_analysis_args"), ("scripts/ops/movy_full_subcommand_pipeline.py", "build_subcommand_args_static_analysis")],
    "sui replay-seed": [("rust_controller/src/vm_execution_bridge.rs", "build_movy_replay_seed_args"), ("scripts/ops/movy_full_subcommand_pipeline.py", "build_subcommand_args_replay_seed")],
    "sui fuzz-one": [("rust_controller/src/vm_execution_bridge.rs", "build_movy_cmd_args"), ("scripts/ops/movy_full_subcommand_pipeline.py", "build_subcommand_args_fuzz_one")],
    "sui trace-tx": [("rust_controller/src/vm_execution_bridge.rs", "build_movy_cmd_args"), ("rust_controller/src/vm_execution_bridge.rs", "build_movy_trace_tx_args"), ("scripts/ops/movy_full_subcommand_pipeline.py", "build_subcommand_args_trace_tx")],
    "sui test": [("rust_controller/src/vm_execution_bridge.rs", "build_movy_cmd_args"), ("scripts/ops/movy_full_subcommand_pipeline.py", "build_subcommand_args_sui_test")],
    "sui build-deploy": [("rust_controller/src/vm_execution_bridge.rs", "build_movy_cmd_args"), ("scripts/ops/movy_full_subcommand_pipeline.py", "build_subcommand_args_build_deploy")],
    "analysis export-repo-info": [("rust_controller/src/vm_execution_bridge.rs", "build_movy_analysis_export_repo_info_args"), ("scripts/ops/movy_full_subcommand_pipeline.py", "build_subcommand_args_export_repo_info")],
    "analysis call-graph": [("rust_controller/src/vm_execution_bridge.rs", "build_movy_analysis_call_graph_args"), ("rust_controller/src/vm_execution_bridge.rs", "build_movy_graph_analysis_args"), ("scripts/ops/movy_full_subcommand_pipeline.py", "build_subcommand_args_graph")],
    "analysis type-graph": [("rust_controller/src/vm_execution_bridge.rs", "build_movy_analysis_type_graph_args"), ("rust_controller/src/vm_execution_bridge.rs", "build_movy_graph_analysis_args"), ("scripts/ops/movy_full_subcommand_pipeline.py", "build_subcommand_args_graph")],
}
CALLERS = {
    "sui fuzz": [("scripts/movy_dual_solver_sync_orchestrator.py", "build_multi_role_movy_commands")],
    "sui static-analysis": [("rust_controller/src/vm_execution_bridge.rs", "run_movy_static_analysis"), ("scripts/ops/movy_full_subcommand_pipeline.py", "run_cycle")],
    "sui replay-seed": [("rust_controller/src/prover_smt.rs", "replay_smt_seed_with_movy"), ("scripts/ops/movy_full_subcommand_pipeline.py", "run_cycle")],
    "sui fuzz-one": [("rust_controller/src/vm_execution_bridge.rs", "run_movy_fuzz_one"), ("scripts/ops/movy_full_subcommand_pipeline.py", "run_cycle")],
    "sui trace-tx": [("rust_controller/src/vm_execution_bridge.rs", "run_movy_trace_tx"), ("scripts/ops/movy_full_subcommand_pipeline.py", "run_cycle")],
    "sui test": [("scripts/movy_dual_solver_sync_orchestrator.py", "build_extended_movy_role_commands"), ("scripts/ops/movy_full_subcommand_pipeline.py", "run_cycle")],
    "sui build-deploy": [("rust_controller/src/vm_execution_bridge.rs", "run_movy_build_deploy"), ("scripts/ops/movy_full_subcommand_pipeline.py", "run_cycle")],
    "analysis export-repo-info": [("rust_controller/src/vm_execution_bridge.rs", "run_movy_analysis_export_repo_info"), ("scripts/movy_dual_solver_sync_orchestrator.py", "build_azure_heavy_non_fuzz_movy_commands"), ("scripts/ops/movy_full_subcommand_pipeline.py", "run_cycle")],
    "analysis call-graph": [("rust_controller/src/vm_execution_bridge.rs", "run_movy_analysis_call_graph"), ("scripts/movy_dual_solver_sync_orchestrator.py", "build_extended_movy_role_commands"), ("scripts/ops/movy_full_subcommand_pipeline.py", "run_cycle")],
    "analysis type-graph": [("rust_controller/src/vm_execution_bridge.rs", "run_movy_analysis_type_graph"), ("scripts/movy_dual_solver_sync_orchestrator.py", "build_extended_movy_role_commands"), ("scripts/ops/movy_full_subcommand_pipeline.py", "run_cycle")],
}
IMPLEMENTATIONS = {
    "sui fuzz": ("external_frameworks/movy/crates/movy/src/sui/fuzz.rs", "run"),
    "sui static-analysis": ("external_frameworks/movy/crates/movy/src/sui/static_analysis.rs", "run"),
    "sui replay-seed": ("external_frameworks/movy/crates/movy/src/sui/replay.rs", "run"),
    "sui fuzz-one": ("external_frameworks/movy/crates/movy/src/sui/fuzz_one.rs", "run"),
    "sui trace-tx": ("external_frameworks/movy/crates/movy/src/sui/trace.rs", "run"),
    "sui test": ("external_frameworks/movy/crates/movy/src/sui/test.rs", "run"),
    "sui build-deploy": ("external_frameworks/movy/crates/movy/src/sui/deploy.rs", "run"),
    "analysis export-repo-info": ("external_frameworks/movy/crates/movy/src/analysis/export_repo_info.rs", "run"),
    "analysis call-graph": ("external_frameworks/movy/crates/movy/src/analysis/call_graph.rs", "run"),
    "analysis type-graph": ("external_frameworks/movy/crates/movy/src/analysis/type_graph.rs", "run"),
}
EFFECTS = {
    "sui fuzz": ["Movy fuzz/oracle output; no runtime result inferred"],
    "sui static-analysis": ["ipc_validation_queue", "static_kuzu_facts.jsonl"],
    "sui replay-seed": ["MoveVM replay trace", "grounded SMT feedback path"],
    "sui fuzz-one": ["fuzz-one trace/oracle summary", "fuzz_meta.json snapshot (atomic JSON, not Arrow) when emitted"],
    "sui trace-tx": ["transaction trace output"],
    "sui test": ["machine-output test report when requested"],
    "sui build-deploy": ["local/offline verification only; zero mainnet transaction"],
    "analysis export-repo-info": ["movy_analysis.sqlite3 / repo_info.sqlite3", "five graph-reader tables"],
    "analysis call-graph": ["DOT call-graph output", "Movy graph adapter input"],
    "analysis type-graph": ["DOT type-graph output", "Movy graph adapter input"],
}

# Explicit functional landmarks; all symbols are resolved in symbols_catalog.
MODULES = [
    ("rust_controller/src/vm_execution_bridge.rs", "rust", "Movy CLI and Tree-sitter bridge", ["build_movy_cmd_args", "build_movy_replay_seed_args", "build_movy_static_analysis_args", "build_tree_sitter_ast_args", "parse_tree_sitter_sexp", "run_tree_sitter_ast", "run_movy_analysis_export_repo_info"]),
    ("rust_controller/src/storage_router/mod.rs", "rust", "IPC root resolution, bus path, Movy->Kuzu ingestion, IPC control", ["effective_ipc_bus_db_path", "ingest_movy_sqlite_to_kuzu", "write_movy_ipc_control", "resolve_shadow_ipc_root"]),
    ("rust_controller/src/storage_router/sqlite_bus.rs", "rust", "SQLite WAL bus writer, validation queue and Helix read-only queries", ["enqueue_validation_job", "query_helix_graph_vector_readonly"]),
    ("rust_controller/src/storage_router/ladybug_ipc.rs", "rust", "Ladybug IPC CPG persistence and Kuzu Cypher reader", ["persist_cpg_ast_nodes", "query_kuzu_cypher"]),
    ("rust_controller/src/storage_router/neo4j_ro.rs", "rust", "Neo4j read-only Cypher bridge", ["query_neo4j_cypher"]),
    ("rust_controller/src/prover_smt.rs", "rust", "Prover and dual-solver SMT", ["verify_package", "race_solvers_smt2", "verify_spec", "replay_smt_seed_with_movy", "generate_bcs_seed_from_smt_model"]),
    ("rust_controller/src/dual_graph.rs", "rust", "DualGraph and Movy graph ingestion", ["ingest_kuzu_hints_as_protocol_edges", "ingest_movy_adapter_graph", "diff_cross_package_upgrade"]),
    ("rust_controller/src/bandit_policy.rs", "rust", "Leontief priors and UCB guardrails", ["leontief_arm_prior", "snapshot_grounded_leontief_arm_prior", "validate_and_cap_leontief_e1_prior", "evaluate_bandit_outcome", "enforce_ucb1_invariant_guardrails"]),
    ("rust_controller/src/mission_filter/mod.rs", "rust", "Leontief prior/generation loading (fail-closed) and mission selection", ["parse_leontief_atlas_priors_arrow_ipc", "load_leontief_atlas_priors_and_generation"]),
    ("rust_controller/src/mission_filter/leontief_match.rs", "rust", "Seed-to-prior Leontief matching", ["match_leontief_prior_for_seed"]),
    ("rust_controller/src/mission_filter/hotspots.rs", "rust", "Live Movy hotspot collection", ["collect_live_movy_hotspots"]),
    ("rust_controller/src/mission_filter/cpg_boost.rs", "rust", "Katz centrality CPG boosts", ["parse_katz_nodes"]),
    ("rust_controller/src/scheduler_mmode.rs", "rust", "Discounted-UCB1 audit queue over Leontief priors (gamma=0.95; QueueGeneration + QueueReaderReceipt)", ["LeontiefSparseUcb1Queue", "QueueGeneration", "QueueReaderReceipt", "solve_sparse_leontief_contagion", "priority_score"]),
    ("rust_controller/src/parallax_fork.rs", "rust", "PARALLAX gRPC replay and controls", ["replay_checkpoints", "replay_checkpoints_with_candidate_ptb", "evaluate_movy_json_seed_payload"]),
    ("rust_controller/src/framework_adapters.rs", "rust", "Framework and Movy adapter builders", ["build_movy_cli_args", "build_movy_autonomous_cli_args", "build_sui_prover_cli_args"]),
    ("rust_controller/src/main.rs", "rust", "Controller callers and evidence gates", ["aggregate_framework_validation", "evaluate_gate_bc_cross_crate_hooks", "evaluate_finding_with_validation_gate"]),
    ("external_frameworks/movy/crates/movy/src/main.rs", "rust", "Movy v0.0.4 CLI root", ["main_entry", "main"]),
    ("external_frameworks/movy/crates/movy/src/sui/mod.rs", "rust", "Movy sui clap dispatch", ["SuiSubcommand", "SuiArgs", "run"]),
    ("external_frameworks/movy/crates/movy/src/sui/fuzz.rs", "rust", "Movy sui fuzz implementation", ["run", "SuiFuzzArgs"]),
    ("external_frameworks/movy/crates/movy/src/sui/static_analysis.rs", "rust", "Movy static-analysis implementation", ["run", "collect_static_analysis_grpc_ids"]),
    ("external_frameworks/movy/crates/movy/src/sui/replay.rs", "rust", "Movy replay-seed implementation", ["run", "SuiReplaySeedArgs"]),
    ("external_frameworks/movy/crates/movy/src/sui/fuzz_one.rs", "rust", "Movy fuzz-one implementation", ["run", "SuiFuzzOneArgs"]),
    ("external_frameworks/movy/crates/movy/src/sui/trace.rs", "rust", "Movy trace-tx implementation", ["run", "SuiTraceArgs"]),
    ("external_frameworks/movy/crates/movy/src/sui/test.rs", "rust", "Movy sui test implementation", ["run", "SuiTestArgs"]),
    ("external_frameworks/movy/crates/movy/src/sui/deploy.rs", "rust", "Movy build-deploy implementation", ["run", "SuiBuildDeployArgs"]),
    ("external_frameworks/movy/crates/movy/src/analysis/export_repo_info.rs", "rust", "Per-package repo-info exporter", ["run", "ExportRepoInfoArgs"]),
    ("external_frameworks/movy/crates/movy/src/analysis/call_graph.rs", "rust", "Movy call-graph implementation", ["run", "CallGraphArgs"]),
    ("external_frameworks/movy/crates/movy/src/analysis/type_graph.rs", "rust", "Movy type-graph implementation", ["run", "TypeGraphArgs"]),
    ("external_frameworks/movy/crates/movy-analysis/src/export_package_structure.rs", "rust", "Per-package structure and call-graph walk", ["PackageWalk", "from_package_root", "from_call_graph", "from_repo_database"]),
    ("external_frameworks/sui-prover/crates/move-model/src/lib.rs", "rust", "Sui prover model construction", ["run_model_builder", "run_model_builder_with_options", "run_bytecode_model_builder", "run_spec_checker"]),
    ("external_frameworks/sui-prover/crates/move-prover-boogie-backend/src/generator.rs", "rust", "Boogie prover generation and verification", ["run_boogie_gen", "run_move_prover_with_model", "run_prover", "generate_boogie", "verify_boogie"]),
    ("external_frameworks/sui-prover/crates/move-stackless-bytecode/src/lib.rs", "rust", "Prover stackless bytecode analyses", ["print_targets_for_test", "print_targets_for_test_with_flags"]),
    ("edge_memory/kuzu_cpg_engine.py", "python", "CPG, Tree-sitter probe and structural fallback", ["_try_init_tree_sitter_move", "compute_move_cpg_feature_vector", "read_verified_five_store_domain_vectors", "validate_store_provenance_readback", "main_cli"]),
    ("edge_memory/ladybug_graph_engine.py", "python", "LadybugDB L2 and Arrow writer/reader", ["import_ladybug_module", "LadybugGraphEngine", "query_active_nodes_for_version", "query_similar_cpg_nodes", "export_l2_arrow_ipc"]),
    ("edge_memory/sync_unified_multi_graph.py", "python", "Multi-graph sync and graph projections", ["sync_all_stores", "sync_ladybug_store", "sync_helixdb_store", "sync_duckdb_pgq_store", "query_duckpgq_any_shortest_paths", "publish_arrow_ipc_streams_and_telemetry"]),
    ("edge_memory/live_graph_analytics_and_sheaf_mutator.py", "python", "Live graph analytics and DuckPGQ mirror", ["build_live_graph_payload", "sync_live_graph_to_neo4j", "sync_live_graph_to_duckpgq_sqlite", "compute_katz_leontief_centrality"]),
    ("edge_memory/graphnosis_engine.py", "python", "Graphnosis .gai engram reader/writer", ["GraphnosisEngine", "add_node", "add_edge", "trigger_upgrade_cascade", "save_engram", "load_engram"]),
    ("src/sui_audit_workflow/nonlinear_graph_engine.py", "python", "Sparse Leontief, sheaf and graph math", ["solve_sparse_leontief_and_adjoint", "solve_three_layer_supra_diim", "solve_eisenberg_noe_clearing", "write_canonical_leontief_sbf_and_arrow", "synthesize_30_class_leontief_ucb1_priors"]),
    ("src/sui_audit_workflow/scheduler.py", "python", "Event-reset UCB and Leontief ranking", ["compute_measured_reward", "compute_two_witness_posterior", "compute_defensive_leontief_prior", "rank_targets_with_leontief_and_event_reset_ucb"]),
    ("research/quality_atlas/effort_leontief.py", "python", "Quality Atlas Leontief pilot", ["validate_cases", "build_system", "solve", "solve_primal_and_adjoint", "solve_coupled_sheaf_leontief_step"]),
    ("research/quality_atlas/release_learning.py", "python", "Fixed-share Hedge and Leontief/UCB priors", ["evaluate_fixed_share", "write_canonical_leontief_sbf_and_arrow", "export_live_leontief_atlas_priors", "synthesize_30_class_leontief_ucb1_priors"]),
    ("scripts/ops/movy_full_subcommand_pipeline.py", "python", "All non-fuzz Movy subcommand builders and callers", ["build_subcommand_args_static_analysis", "build_subcommand_args_export_repo_info", "build_subcommand_args_replay_seed", "build_subcommand_args_fuzz_one", "build_subcommand_args_sui_test", "build_subcommand_args_build_deploy", "build_subcommand_args_trace_tx", "build_subcommand_args_graph", "run_cycle"]),
    ("scripts/ops/movy_repo_info_graph_adapter.py", "python", "Read-only per-package graph-reader adapter", ["read_repo_info_graph_facts", "GraphFacts", "RepoInfoSchemaError"]),
    ("scripts/revela_onchain_decompiler_bridge.py", "python", "Revela on-chain bytecode decompiler bridge (UPGRADES_TO edges, Kuzu CPG ingest, Leontief priors)", ["decompile_bytecode_file", "decompile_17_protocols", "ingest_decompiled_to_kuzu_cpg", "compute_and_export_leontief_priors", "run_closed_loop_pipeline"]),
    ("scripts/movy_dual_solver_sync_orchestrator.py", "python", "Movy role commands and graph synchronization", ["build_extended_movy_role_commands", "build_azure_heavy_non_fuzz_movy_commands", "build_multi_role_movy_commands", "sync_movy_graphs_to_neo4j_and_kuzu"]),
    ("scripts/ops/cross_framework_orchestration_bridge.py", "python", "Cross-framework Ladybug and IPC writer", ["run_cross_framework_bridge", "_collect_movy_and_bus"]),
    ("scripts/monitoring/shadow_prometheus_exporter.py", "python", "Prometheus exporter :9101 and read-only probes", ["get_movy_stats", "get_ucb1_arm_metrics", "probe_neo4j_metrics", "run_server"]),
]


READER_FUNCTIONS = [
    "export_repo_info_db_path", "_discover_movy_analysis_db_paths",
    "_discover_per_package_repo_info_paths", "select_freshest_graph_sqlite_path",
    "discover_harvest_artifacts", "_refresh_movy_analysis_db_paths",
    "evaluate_bandit_outcome", "append_ucb_combination_feedback",
]
READER_REFS = [
    ("scripts/ops/movy_full_subcommand_pipeline.py", "export_repo_info_db_path"),
    ("scripts/monitoring/shadow_closed_loop_and_telemetry_engine.py", "_discover_movy_analysis_db_paths"),
    ("scripts/ops/cross_framework_orchestration_bridge.py", "_discover_movy_analysis_db_paths"),
    ("scripts/movy_dual_solver_sync_orchestrator.py", "_discover_per_package_repo_info_paths"),
    ("scripts/movy_dual_solver_sync_orchestrator.py", "select_freshest_graph_sqlite_path"),
    ("scripts/shadow_movy_l0_l9_engine.py", "discover_harvest_artifacts"),
    ("scripts/monitoring/shadow_closed_loop_and_telemetry_engine.py", "_refresh_movy_analysis_db_paths"),
    ("rust_controller/src/bandit_policy.rs", "evaluate_bandit_outcome"),
    ("rust_controller/src/main.rs", "append_ucb_combination_feedback"),
]
MODULE_TERMS = {
    "movy": ("movy", "fuzz", "concolic", "replay"),
    "prover": ("prover", "boogie", "smt", "z3"),
    "graphs": ("graph", "kuzu", "ladybug", "neo4j", "graphnosis", "helix"),
    "leontief_ucb": ("leontief", "ucb", "bandit", "scheduler"),
    "reader_wiring": ("reader", "storage_router", "vm_execution_bridge", "cross_framework", "orchestrator", "telemetry"),
    "static_frameworks": ("revela", "skry", "knowdit", "movescanner", "tree_sitter"),
}


def module_map(raw: Mapping[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Group existing symbols, without scanning source files or inventing counts."""
    result: dict[str, list[dict[str, Any]]] = {}
    symbols = list(raw.get("symbols_catalog", []) or [])
    for group, terms in MODULE_TERMS.items():
        rows = []
        for row in symbols:
            haystack = " ".join(str(row.get(key, "")) for key in ("sym", "crate_or_pkg", "path", "layer")).lower()
            if any(term in haystack for term in terms):
                rows.append({key: row.get(key) for key in ("sym", "kind", "crate_or_pkg", "path", "line", "status")})
        result[group] = rows[:48]
    return result


def reader_function_refs(index: Symbols) -> list[dict[str, Any]]:
    return refs(index, READER_REFS)


def bus_summary(index: Symbols, bus: Mapping[str, Any]) -> list[dict[str, Any]]:
    sqlite_path = (bus.get("sqlite_bus") or {}).get("path_or_endpoint", "/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3")
    return [
        {"name": "shadow_ipc_bus.sqlite3", "path_or_endpoint": sqlite_path, "role": "SQLite WAL validation queue and witness bus (Rust writer -> Python/Rust readers)", "source_refs": refs(index, [("rust_controller/src/storage_router/mod.rs", "effective_ipc_bus_db_path")])},
        {"name": "ipc_validation_queue", "path_or_endpoint": bus["ipc_validation_queue"]["path"], "role": "PENDING/CLAIMED/UNPROVEN/VERIFIED_E2 lifecycle; not an E2 proof by itself", "source_refs": bus["ipc_validation_queue"]["writers"]},
        {"name": "arrow_ipc_streams", "path_or_endpoint": "/dev/shm/shadow_ipc/*.arrow", "role": "Zero-copy graph, prior and feedback transport; not direct DB counts", "source_refs": refs(index, [("edge_memory/sync_unified_multi_graph.py", "publish_arrow_ipc_streams_and_telemetry")])},
        {"name": "shm_vs_persistent_ipc", "path_or_endpoint": "/dev/shm/shadow_ipc <-> /srv/shadow/prod/ipc", "role": "Separate volatile SHM and persistent SSD IPC roots", "source_refs": [bus["ipc_root"]["resolver"]]},
        {"name": "parallax_grpc", "path_or_endpoint": "127.0.0.1:9002, 127.0.0.1:9005 and 127.0.0.1:9006", "role": "Unpatched (:9002), E2 PTB verification (:9005, GetObject/SimulateTransaction) and patched-negative control (:9006) local Sui fork endpoints", "source_refs": refs(index, [("rust_controller/src/parallax_fork.rs", "replay_checkpoints"), ("rust_controller/src/parallax_fork.rs", "replay_checkpoints_with_candidate_ptb"), ("scripts/ops/verify_e2_ptb_on_parallax_9005.py", "main")])},
        {"name": "prometheus_exporter", "path_or_endpoint": "0.0.0.0:9101", "role": "Read-only telemetry endpoint; missing is not measured_zero", "source_refs": refs(index, [("scripts/monitoring/shadow_prometheus_exporter.py", "run_server")])},
        {"name": "closed_loop_receipts", "path_or_endpoint": "NormalizedExecutionResult -> ClosedLoopReceipt -> next UCB decision", "role": "Effect evidence, never inferred from process names", "source_refs": refs(index, [("rust_controller/src/main.rs", "append_ucb_combination_feedback"), ("rust_controller/src/bandit_policy.rs", "evaluate_bandit_outcome")])},
    ]


def graph_summary(index: Symbols, raw: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Keep B's eleven store/stream keys while retaining source-bound roles."""
    rows = {row.get("channel_id"): row for row in (raw.get("dataflow_and_schemas", []) or [])}
    specs = [
        ("ladybug_cpg_v27.lbug", "LadybugDB", "L2/CPG", ["data/memory/ladybug_cpg_v27.lbug"], "Ladybug CPG persistence; additive writer and safe reader roles", [("edge_memory/ladybug_graph_engine.py", "LadybugGraphEngine")], [("edge_memory/ladybug_graph_engine.py", "query_active_nodes_for_version")], None),
        ("kuzu_cpg.db", "Kùzu CPG", "CPG", ["movy_engine/kuzu_cpg.db"], "Kùzu CPG persistence; Arrow projection is not the DB itself", [("edge_memory/kuzu_cpg_engine.py", "main_cli")], [("edge_memory/kuzu_cpg_engine.py", "validate_store_provenance_readback")], "kuzu_cpg_db"),
        ("kuzu_l2_w1_w10.arrow", "Kùzu L2", "L2 Arrow", ["/dev/shm/shadow_ipc/kuzu_l2_w1_w10.arrow"], "Kùzu L2 Arrow stream and legacy cache fallback", [("edge_memory/sync_unified_multi_graph.py", "publish_arrow_ipc_streams_and_telemetry")], [("rust_controller/src/kuzu_cache/mod.rs", "KuzuHintCache")], "arrow_kuzu_l2_w1_w10"),
        ("lbug_l2_w1_w10.arrow", "LadybugDB L2", "L2 Arrow", ["/dev/shm/shadow_ipc/lbug_l2_w1_w10.arrow"], "Ladybug L2 Arrow stream preferred by the Rust cache", [("edge_memory/ladybug_graph_engine.py", "export_l2_arrow_ipc")], [("rust_controller/src/kuzu_cache/mod.rs", "KuzuHintCache")], None),
        ("graphnosis.gai", "Graphnosis", "engram", ["data/memory/graphnosis.gai"], "Graphnosis semantic assertion/engram graph", [("edge_memory/graphnosis_engine.py", "save_engram")], [("edge_memory/graphnosis_engine.py", "load_engram")], None),
        ("neo4j", "Neo4j", "L3", ["bolt://192.168.178.41:7687", "http://192.168.178.41:7474"], "Neo4j read-only endpoint; auth failures stay unchecked", [("edge_memory/sync_unified_multi_graph.py", "sync_all_stores")], [("rust_controller/src/storage_router/neo4j_ro.rs", "query_neo4j_cypher")], "neo4j_tier2_dual_graph"),
        ("helix_graph_vector.sqlite3", "HelixDB", "graph/vector", ["data/memory/helix_graph_vector.sqlite3"], "Helix vector/graph sidecar with explicit read-only reader", [("edge_memory/sync_unified_multi_graph.py", "sync_helixdb_store")], [("rust_controller/src/storage_router/sqlite_bus.rs", "query_helix_graph_vector_readonly")], None),
        ("shadow_pgq.duckdb", "DuckPGQ", "analytical", ["data/memory/shadow_pgq.duckdb"], "DuckPGQ read-only analytical sink", [("edge_memory/sync_unified_multi_graph.py", "sync_duckdb_pgq_store")], [("edge_memory/sync_unified_multi_graph.py", "query_duckpgq_any_shortest_paths")], None),
        ("dual_graph_projection_stream.arrow", "DualGraph", "projection", ["/dev/shm/shadow_ipc/dual_graph_projection_stream.arrow"], "Dual protocol/execution graph projection", [("edge_memory/sync_unified_multi_graph.py", "publish_arrow_ipc_streams_and_telemetry")], [("rust_controller/src/storage_router/ladybug_ipc.rs", "persist_cpg_ast_nodes")], None),
        ("leontief_atlas_priors.arrow", "Leontief/Sheaf", "prior transport", ["/dev/shm/shadow_ipc/leontief_atlas_priors.arrow"], "Leontief/Sheaf prior transport; scenario/prior evidence only; the Rust Discounted-UCB1 audit queue (scheduler_mmode.rs, LeontiefSparseUcb1Queue) consumes priors+generation via mission_filter", [("research/quality_atlas/release_learning.py", "export_live_leontief_atlas_priors")], [("rust_controller/src/mission_filter/mod.rs", "parse_leontief_atlas_priors_arrow_ipc"), ("rust_controller/src/mission_filter/mod.rs", "load_leontief_atlas_priors_and_generation"), ("rust_controller/src/scheduler_mmode.rs", "priority_score")], "arrow_leontief_atlas_priors"),
        ("ucb_combination_feedback.arrow", "UCB", "feedback transport", ["/dev/shm/shadow_ipc/ucb_combination_feedback.arrow", "/dev/shm/shadow_ipc/ipc_ucb_combination_feedback.csv"], "Rust appends ipc_ucb_combination_feedback.csv (main.rs::append_ucb_combination_feedback, fail-closed classes); Python validates one complete CSV generation and atomically publishes this Arrow with per-row source_generation_sha256 (Generation binding) + source_format=CSV; the published Arrow readback (reader receipt) feeds 30-class coupling -> next fuzz/prover combination (next-arm); no positive reward inferred from unavailable execution", [("edge_memory/sync_unified_multi_graph.py", "_collect_adaptive_30class_protocol_coupling")], [("edge_memory/sync_unified_multi_graph.py", "publish_arrow_ipc_streams_and_telemetry"), ("rust_controller/src/bandit_policy.rs", "evaluate_bandit_outcome")], "arrow_ucb_combination_feedback"),
    ]
    result = []
    for name, display, layer, paths, role, writers, readers, flow_id in specs:
        result.append({"name": name, "display_name": display, "layer": layer, "path_or_endpoint": paths[0], "paths": paths, "role": role, "writers": refs(index, writers), "readers": refs(index, readers), "dataflow_contract": rows.get(flow_id), "direct_db_counts": None, "count_evidence": "NOT_COLLECTED: sidecar/Arrow/monitoring values are not direct DB counts", "runtime_probe": "NOT_PERFORMED", "source": "symbols_catalog + dataflow_and_schemas/targeted_source_contract"})
    return result


def finalize_probe(result: dict[str, Any]) -> dict[str, Any]:
    """Keep the historical contract; backend=tree_sitter_move now needs a real parse."""
    parsed = result.get("parse_attempted") is True and bool(result.get("parsed_sources"))
    loadable = result.get("parser_configured") is True
    control = result.get("negative_control")
    control_error = (
        _move_tree_sitter_probe._negative_control_error(control)
        if parsed or control is not None
        else None
    )
    if control_error:
        errors = result.setdefault("errors", [])
        if control_error not in errors:
            errors.append(control_error)
    result["parse_attempted"] = result.get("parse_attempted") is True
    result["fake_parse"] = False
    result["available"] = loadable
    result["backend"] = "tree_sitter_move" if parsed else "STRUCTURAL_ONLY_NOT_TREE_SITTER"
    result["selected_backend"] = classify_tree_sitter(result)
    result.setdefault("backend_status", "TREE_SITTER_MOVE_REAL_PARSE" if parsed else ("TREE_SITTER_MOVE_LOADABLE_NO_PARSE" if loadable else "FALLBACK"))
    if parsed:
        problems = [str(error) for error in (result.get("errors") or []) if str(error).strip()]
        if result.get("has_error"):
            totals = result.get("totals") or {}
            problems.append("parsed with ERROR nodes: " + str(totals.get("error_nodes")))
        # A partially successful batch is not a fully successful parse: retain
        # each source/read/parse failure instead of erasing it with error=None.
        result["error"] = "; ".join(problems) if problems else None
        result["status"] = "REAL_PARSE_WITH_ERRORS" if problems else "REAL_PARSE_OK"
    else:
        combined = "; ".join(result.get("errors", [])) or "; ".join(result.get("unavailable_reasons", [])) or "Move grammar unavailable or not loadable in this environment"
        result["error"] = combined
    result["probe"] = (
        "real parser.parse() of repository Move modules in the reporting process"
        if parsed
        else ("grammar load only; no source parse claimed" if loadable else "backend unavailable in this environment; structural fallback remains in effect")
    )
    result.setdefault("fallback", {"parser_backend": "structural_move_revela_ast_cfg", "indexing_method": "Python ast plus Rust regex; no Tree-sitter parse inferred", "note": "the structural fallback stays the canonical index method; the PKG-148 parse is additive static evidence"})
    return result


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def git(root: Path, *args: str) -> str:
    try:
        result = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15, check=False)
        return result.stdout.strip() if result.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def kebab(name: str) -> str:
    return re.sub(r"(?<!^)(?=[A-Z])", "-", name).lower()


def enum_commands(text: str, enum_name: str, family: str, path: str) -> list[dict[str, str]]:
    match = re.search(r"pub\s+enum\s+" + re.escape(enum_name) + r"\s*\{(?P<body>.*?)\n\}", text, re.S)
    if not match:
        return []
    result, pending = [], None
    for line in match.group("body").splitlines():
        clap = re.search(r'clap\s*\(\s*name\s*=\s*"([^"]+)"', line)
        if clap:
            pending = clap.group(1)
            continue
        variant = re.match(r"\s*([A-Z][A-Za-z0-9]*)\s*\(", line)
        if variant:
            name = variant.group(1)
            token = pending or kebab(name)
            pending = None
            result.append({"family": family, "variant": name, "token": token, "command": family + " " + token, "definition_path": path})
    return result


def discover_movy_subcommands(root: Path) -> list[dict[str, str]]:
    found = []
    for family, relative, enum_name in (("sui", "external_frameworks/movy/crates/movy/src/sui/mod.rs", "SuiSubcommand"), ("analysis", "external_frameworks/movy/crates/movy/src/analysis/mod.rs", "AnalysisSubcommand")):
        path = root / relative
        if path.is_file():
            found.extend(enum_commands(read_text(path), enum_name, family, relative))
    if found:
        return found
    return [{"family": family, "variant": variant, "token": token, "command": family + " " + token, "definition_path": "external_frameworks/movy/crates/movy/src", "discovery": "canonical_contract_fallback"} for family, variant, token in MOVY]


class Symbols:
    def __init__(self, entries: Iterable[Mapping[str, Any]]):
        self.by_path: dict[str, list[dict[str, Any]]] = {}
        for entry in entries:
            self.by_path.setdefault(str(entry.get("path", "")), []).append(dict(entry))
        for values in self.by_path.values():
            values.sort(key=lambda item: (int(item.get("line") or 0), str(item.get("sym", ""))))

    def ref(self, path: str, name: str) -> dict[str, Any]:
        lookup = name.rsplit("::", 1)[-1]
        candidates = [entry for entry in self.by_path.get(path, []) if entry.get("sym") == lookup]
        if candidates:
            entry = candidates[0]
            return {"path": path, "symbol": name, "line": entry.get("line"), "kind": entry.get("kind"), "status": entry.get("status"), "indexed": True, "source": "symbols_catalog"}
        return {"path": path, "symbol": name, "line": None, "kind": None, "status": None, "indexed": False, "source": "targeted_source_contract"}

    def refs(self, path: str, names: Iterable[str]) -> list[dict[str, Any]]:
        return [self.ref(path, name) for name in names]


def refs(index: Symbols, pairs: Iterable[tuple[str, str]]) -> list[dict[str, Any]]:
    result, seen = [], set()
    for path, name in pairs:
        if (path, name) not in seen:
            result.append(index.ref(path, name))
            seen.add((path, name))
    return result


def fmt_ref(ref: Mapping[str, Any]) -> str:
    location = str(ref.get("path") or "") + (":" + str(ref["line"]) if ref.get("line") else "")
    suffix = "" if ref.get("indexed") else " [Quellvertrag, nicht im Index]"
    return location + " " + str(ref.get("symbol") or "") + suffix


def fmt_refs(values: Iterable[Mapping[str, Any]], limit: int = 5) -> str:
    result = [fmt_ref(value) for value in list(values)[:limit]]
    return "<br>".join(result) if result else "—"


def module_status(raw: Mapping[str, Any], path: str) -> str | None:
    for key in ("rust_controller_modules", "python_core_workflow", "python_edge_memory", "python_quality_atlas", "python_research_pilots", "active_scripts"):
        for record in raw.get(key, []) or []:
            if isinstance(record, Mapping) and record.get("path") == path:
                return record.get("status")
    return None


def module_entry(index: Symbols, raw: Mapping[str, Any], spec: tuple) -> dict[str, Any]:
    path, language, role, names = spec
    all_symbols = index.by_path.get(path, [])
    return {"path": path, "language": language, "role": role, "status": module_status(raw, path) or (all_symbols[0].get("status") if all_symbols else "SOURCE_CONTRACT_ONLY"), "functions": index.refs(path, names), "symbol_count_in_index": len(all_symbols), "source": "symbols_catalog" if all_symbols else "targeted_source_path_only", "runtime_execution": "NOT_EXECUTED"}


def dataflow_edges(rows: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    return [{"channel_id": row.get("channel_id"), "writer": row.get("writer"), "readers": list(row.get("readers") or []), "effect": row.get("schema_contract", row.get("effect")), "path_or_endpoint": row.get("path_or_endpoint"), "source": row.get("source", "dataflow_and_schemas"), "status": row.get("status")} for row in rows]


def build_movy(index: Symbols, raw: Mapping[str, Any], root: Path) -> dict[str, Any]:
    edges = list(raw.get("call_edges", []) or [])
    commands = []
    for item in discover_movy_subcommands(root):
        command = item["command"]
        matching = [edge for edge in edges if command in str(edge.get("mechanism", ""))]
        implementation = IMPLEMENTATIONS.get(command)
        commands.append({"command": command, "family": item["family"], "variant": item["variant"], "cli_definition": {"path": item["definition_path"], "enum": "SuiSubcommand" if item["family"] == "sui" else "AnalysisSubcommand", "variant": item["variant"], "discovery": item.get("discovery", "movy_clap_enum")}, "aliases": [], "builders": refs(index, BUILDERS.get(command, [("rust_controller/src/vm_execution_bridge.rs", "build_movy_cmd_args")])), "callers": refs(index, CALLERS.get(command, [])), "implementation": refs(index, [implementation] if implementation else []), "effects": EFFECTS.get(command, ["source-level CLI effect only"]), "call_edge_ids": [edge.get("id") for edge in matching], "call_edge_status": sorted({str(edge.get("status")) for edge in matching}), "runtime_execution": "NOT_EXECUTED"})
    for command in commands:
        command["name"] = command["command"]
        command["builder_or_caller"] = fmt_refs(command["builders"], 1)
    return {"version": "0.0.4", "subcommand_count": len(commands), "subcommands": commands, "cli_root": refs(index, [("external_frameworks/movy/crates/movy/src/main.rs", "main_entry"), ("external_frameworks/movy/crates/movy/src/main.rs", "MovySubcommand")]), "no_invented_aliases": True, "source_scope": "Movy clap enums + symbols_catalog + call_edges; no Movy execution"}


def build_bus(index: Symbols, raw: Mapping[str, Any]) -> dict[str, Any]:
    rows = list(raw.get("dataflow_and_schemas", []) or [])
    kinds = {"ipc_sqlite_wal", "ipc_arrow_v2", "ipc_shm_file", "grpc_port", "metrics_port", "reserved_free_port"}
    ipc_rows = [row for row in rows if row.get("kind") in kinds]
    arrow_rows = [row for row in ipc_rows if row.get("kind") == "ipc_arrow_v2"]
    grpc_rows = [row for row in ipc_rows if row.get("kind") == "grpc_port"]
    queue = {"path": "/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3::ipc_validation_queue", "persistent_root_alternative": "/srv/shadow/prod/ipc/shadow_ipc_bus.sqlite3::ipc_validation_queue", "writers": refs(index, [("rust_controller/src/storage_router/sqlite_bus.rs", "enqueue_validation_job"), ("scripts/ops/movy_full_subcommand_pipeline.py", "enqueue_movy_static_findings_to_bus"), ("scripts/ops/cross_framework_orchestration_bridge.py", "run_cross_framework_bridge")]), "readers": refs(index, [("rust_controller/src/main.rs", "evaluate_finding_with_validation_gate"), ("scripts/monitoring/shadow_prometheus_exporter.py", "get_movy_stats"), ("scripts/movy_dual_solver_sync_orchestrator.py", "schedule_pending_second_solver_checks")]), "effect": "PENDING/E1 validation work and read-only telemetry; no automatic E2/E3 promotion", "source": "dataflow_and_schemas + targeted symbols_catalog references"}
    persistent = {"path": "/srv/shadow/prod/ipc", "shm_path": "/dev/shm/shadow_ipc", "resolver": index.ref("rust_controller/src/kuzu_cache/mod.rs", "resolve_shadow_ipc_root"), "precedence": ["SHADOW_IPC_DIR", "SHADOW_IPC_ROOT", "/srv/shadow/prod/ipc (if directory exists)", "/dev/shm/shadow_ipc"], "persistent_vs_volatile": "The production path is persistent; /dev/shm is shared-memory transport. They are not interchangeable evidence stores.", "existence_probe": "NOT_PERFORMED"}
    extra_arrow = [
        {"channel_id": "arrow_ladybug_l2_w1_w10", "kind": "ipc_arrow_v2", "path_or_endpoint": "/dev/shm/shadow_ipc/lbug_l2_w1_w10.arrow", "writer": "edge_memory/ladybug_graph_engine.py::export_l2_arrow_ipc", "readers": ["rust_controller/src/kuzu_cache/mod.rs::KuzuHintCache"], "effect": "LadybugDB L2 W1..W10 hints preferred by lock-free Rust cache; legacy Kuzu Arrow remains fallback", "source": "targeted_source_contract"},
        {"channel_id": "arrow_dual_graph_projection", "kind": "ipc_arrow_v2", "path_or_endpoint": "/dev/shm/shadow_ipc/dual_graph_projection_stream.arrow", "writer": "edge_memory/sync_unified_multi_graph.py::publish_arrow_ipc_streams_and_telemetry", "readers": ["rust_controller/src/kuzu_cache/mod.rs", "rust_controller/src/storage_router/mod.rs"], "effect": "DualGraph projection transport; not a direct graph-database count", "source": "targeted_source_contract"},
    ]
    relevant_edges = [edge for edge in (raw.get("call_edges", []) or []) if any(token in json.dumps(edge, ensure_ascii=False).lower() for token in ("ipc", "arrow", "sqlite", "grpc", "9002", "9005", "9006", "9101"))]
    return {"ipc_root": persistent, "sqlite_bus": next((row for row in ipc_rows if row.get("channel_id") == "shm_sqlite_ipc_bus"), None), "ipc_validation_queue": queue, "arrow_streams": arrow_rows + extra_arrow, "grpc_endpoints": grpc_rows, "exporter_9101": next((row for row in ipc_rows if row.get("channel_id") == "port_prometheus_9090_9101"), None), "writer_reader_effect": dataflow_edges([row for row in ipc_rows if row.get("readers")]) + dataflow_edges(extra_arrow), "call_edges": relevant_edges, "source_scope": "dataflow_and_schemas and call_edges copied from canonical index; extra paths marked targeted_source_contract"}


def build_graphs(index: Symbols, raw: Mapping[str, Any]) -> list[dict[str, Any]]:
    rows = {row.get("channel_id"): row for row in (raw.get("dataflow_and_schemas", []) or [])}
    specs = [
        ("LadybugDB", "ladybug", "L2 / CPG vector projection", ["data/memory/ladybug_cpg_v27.lbug", "/dev/shm/shadow_ipc/lbug_l2_w1_w10.arrow"], [("edge_memory/ladybug_graph_engine.py", "export_l2_arrow_ipc"), ("scripts/ops/cross_framework_orchestration_bridge.py", "run_cross_framework_bridge"), ("scripts/ops/monotonic_bus_and_lbug_sync.py", "merge_ladybug_delta_jsonl")], [("edge_memory/ladybug_graph_engine.py", "query_active_nodes_for_version"), ("edge_memory/ladybug_graph_engine.py", "query_similar_cpg_nodes"), ("scripts/monitoring/shadow_dataflow_analytics.py", "_probe_graph_engines_presence")], "Embedded LadybugDB 0.24.0 L2 multi-graph; additive MERGE and Arrow projection for Rust readers", None),
        ("Kùzu L1", "kuzu", "L1", ["data/memory/kuzu_db"], [("edge_memory/sync_unified_multi_graph.py", "sync_all_stores")], [("src/sui_audit_workflow/memory_graph.py", "MemoryGraph"), ("rust_controller/src/storage_router/ladybug_ipc.rs", "query_kuzu_cypher")], "L1 mission/domain/dual-graph store; separate from L2 and CPG", "kuzu_l1_db"),
        ("Kùzu L2", "kuzu", "L2", ["movy_engine/kuzu_l2_db"], [("scripts/shadow_movy_l0_l9_engine.py", "KuzuL2Graph")], [("scripts/shadow_movy_l0_l9_engine.py", "KuzuL2Graph"), ("rust_controller/src/kuzu_cache/mod.rs", "KuzuHintCache")], "L2 structural facts; Ladybug Arrow preferred by newer cache, legacy Kuzu Arrow fallback", "kuzu_l2_db"),
        ("Kùzu CPG", "kuzu", "CPG / AST-CFG", ["movy_engine/kuzu_cpg.db"], [("edge_memory/kuzu_cpg_engine.py", "main_cli"), ("rust_controller/src/storage_router/ladybug_ipc.rs", "persist_cpg_ast_nodes")], [("edge_memory/kuzu_cpg_engine.py", "validate_store_provenance_readback"), ("scripts/monitoring/import_native_movy_graph.py", "run")], "AST/CFG/CPG and semantic links; Tree-sitter enrichment optional, not assumed", "kuzu_cpg_db"),
        ("Neo4j", "neo4j", "L3 dual graph", ["bolt://192.168.178.41:7687", "http://192.168.178.41:7474"], [("edge_memory/sync_unified_multi_graph.py", "sync_all_stores"), ("edge_memory/live_graph_analytics_and_sheaf_mutator.py", "sync_live_graph_to_neo4j")], [("rust_controller/src/storage_router/neo4j_ro.rs", "query_neo4j_cypher"), ("scripts/monitoring/shadow_prometheus_exporter.py", "probe_neo4j_metrics")], "Cross-protocol dual-graph projection; endpoint is source configuration, not a live probe", "neo4j_tier2_dual_graph"),
        ("Graphnosis", "graphnosis", "assertion/engram graph", ["data/memory/graphnosis.gai", "/dev/shm/shadow_ipc/graphnosis.gai"], [("edge_memory/graphnosis_engine.py", "save_engram"), ("edge_memory/sync_unified_multi_graph.py", "sync_all_stores")], [("edge_memory/graphnosis_engine.py", "load_engram"), ("edge_memory/graphnosis_engine.py", "trigger_upgrade_cascade"), ("scripts/ops/shadow_multi_graph_feedback_daemon.py", "_sync_graphnosis")], "Zero-embedding assertion/engram store with upgrade invalidation; .gai is not a relational DB count", None),
        ("HelixDB", "helix", "graph + vector/HDC", ["data/memory/helix_graph_vector.sqlite3", "http://127.0.0.1:6969"], [("edge_memory/sync_unified_multi_graph.py", "sync_helixdb_store")], [("edge_memory/sync_unified_multi_graph.py", "verify_helixdb_hybrid_vector_to_graph_gate"), ("rust_controller/src/storage_router/sqlite_bus.rs", "query_helix_graph_vector_readonly")], "Helix graph/vector hybrid gate; Rust query explicitly lock-free read-only and fail-open when unavailable", None),
        ("DuckPGQ", "duckpgq", "analytical CSR/PGQ", ["data/memory/shadow_pgq.duckdb", "data/memory/duckpgq_graph.sqlite3"], [("edge_memory/sync_unified_multi_graph.py", "sync_duckdb_pgq_store"), ("edge_memory/live_graph_analytics_and_sheaf_mutator.py", "sync_live_graph_to_duckpgq_sqlite")], [("edge_memory/sync_unified_multi_graph.py", "query_duckpgq_any_shortest_paths"), ("scripts/ops/shadow_multi_graph_feedback_daemon.py", "_query_duckdb_pgq_readonly")], "DuckDB/DuckPGQ analytical shortest-path and CSR projection; read-only mode is a separate guard", None),
    ]
    result = []
    for name, backend, layer, paths, writers, readers, role, dataflow_id in specs:
        result.append({"name": name, "backend": backend, "layer": layer, "paths": paths, "writers": refs(index, writers), "readers": refs(index, readers), "role": role, "dataflow_contract": rows.get(dataflow_id), "direct_db_counts": None, "count_evidence": "NOT_COLLECTED: sidecar, Arrow, schema or monitoring numbers are not direct database counts", "runtime_probe": "NOT_PERFORMED", "source": "dataflow_and_schemas where present; otherwise symbols_catalog/targeted_source_contract"})
    return result


def build_reader(index: Symbols, checkout: Mapping[str, Any]) -> dict[str, Any]:
    reader_paths = ("movy_repo_info_graph_adapter", "export_package_structure", "export_repo_info", "movy_dual_solver_sync_orchestrator", "movy_full_subcommand_pipeline", "shadow_closed_loop_and_telemetry_engine", "cross_framework_orchestration_bridge", "shadow_movy_l0_l9_engine")
    relevant = [path for path in checkout.get("diff_paths", []) if any(token in path for token in reader_paths)]
    return {"present_in_current_diff": bool(relevant), "current_diff_paths": relevant, "exporter": refs(index, [("external_frameworks/movy/crates/movy-analysis/src/export_package_structure.rs", "PackageWalk"), ("external_frameworks/movy/crates/movy-analysis/src/export_package_structure.rs", "from_package_root"), ("external_frameworks/movy/crates/movy/src/analysis/export_repo_info.rs", "run")]), "reader": refs(index, [("scripts/ops/movy_repo_info_graph_adapter.py", "read_repo_info_graph_facts")]), "caller": refs(index, [("scripts/movy_dual_solver_sync_orchestrator.py", "sync_movy_graphs_to_neo4j_and_kuzu")]), "reader_functions": READER_FUNCTIONS, "reader_function_refs": reader_function_refs(index), "paths": ["movy_analysis.sqlite3", "repo_info.sqlite3", "contract/function/function_call/move_struct/contract_functions"], "effect": "One package walk writes the graph-reader snapshot; Python adapter reads one SQLite snapshot with URI mode=ro and query_only, without opening a live graph store", "diff_note": "No new per-package reader change is present in the current diff" if not relevant else "Per-package reader paths occur in current diff; index-missing new functions remain line-less diff references"}


def classify_tree_sitter(probe: Mapping[str, Any]) -> str:
    return "tree_sitter_move" if probe.get("parse_attempted") is True else "structural_python_ast_regex_fallback"


def probe_tree_sitter_backend(repo_root: Path = ROOT, *, parse: bool = True, sources: Iterable[str | Path] | None = None) -> dict[str, Any]:
    """PKG-148: delegate to the real Move Tree-sitter probe module.

    The probe parses real Move modules when a backend exists and otherwise
    reports the honest unavailable status with explicit reasons; an import
    success alone never claims a parse.
    """
    return finalize_probe(_move_tree_sitter_probe.probe(Path(repo_root), parse=parse, sources=sources))


def _pkg_subject_prefixes(numbers: tuple[str, ...]) -> tuple[str, ...]:
    kinds = ("feat", "chore", "test", "fix", "docs")
    return tuple(kind + "(pkg-" + number for number in numbers for kind in kinds)


def checkout_observation(root: Path) -> dict[str, Any]:
    status = git(root, "status", "--short")
    head_subject = git(root, "log", "-1", "--format=%s")
    committed_diff = ""
    diff_base = "worktree+index"
    if head_subject.startswith(("feat(pkg-145", "chore(pkg-145", "test(pkg-145", "fix(pkg-145", "docs(pkg-145", "feat(pkg-146", "chore(pkg-146", "test(pkg-146", "fix(pkg-146", "docs(pkg-146")):
        # Use the immutable package boundary rather than origin/HEAD.  The
        # latter is empty immediately after the permitted remote push.
        if git(root, "rev-parse", "--verify", PACKAGE_DIFF_BASE + "^{commit}"):
            committed_diff = git(root, "diff", "--name-only", PACKAGE_DIFF_BASE + "..HEAD")
            diff_base = PACKAGE_DIFF_BASE
        else:
            committed_diff = git(root, "diff", "--name-only", "origin/feat/movy-01-06-integration..HEAD")
            diff_base = "origin/feat/movy-01-06-integration"
    elif head_subject.startswith(_pkg_subject_prefixes(("147", "148"))):
        # Same immutable-boundary principle for the PKG-147/PKG-148 era.
        if git(root, "rev-parse", "--verify", PKG148_DIFF_BASE + "^{commit}"):
            committed_diff = git(root, "diff", "--name-only", PKG148_DIFF_BASE + "..HEAD")
            diff_base = PKG148_DIFF_BASE
        else:
            committed_diff = git(root, "diff", "--name-only", "origin/feat/movy-01-06-integration..HEAD")
            diff_base = "origin/feat/movy-01-06-integration"
    paths = sorted({line for line in (git(root, "diff", "--name-only").splitlines() + git(root, "diff", "--cached", "--name-only").splitlines() + committed_diff.splitlines()) if line.strip()})
    return {"head": git(root, "rev-parse", "HEAD") or "UNKNOWN", "branch": git(root, "branch", "--show-current") or "UNKNOWN", "dirty": bool(status), "diff_base": diff_base, "diff_paths": paths, "observation": "read-only checkout observation; not a runtime acceptance"}


def build_function_map(repo_root: str | Path = ROOT, index_path: str | Path | None = None, *, index_data: Mapping[str, Any] | None = None, probe: Mapping[str, Any] | None = None, verification: Mapping[str, Any] | None = None, evidence_environment: Mapping[str, Any] | None = None) -> dict[str, Any]:
    root = Path(repo_root).resolve()
    source_path = Path(index_path) if index_path is not None else root / "docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json"
    if not source_path.is_absolute():
        source_path = root / source_path
    raw: Mapping[str, Any] = index_data if index_data is not None else json.loads(read_text(source_path))
    symbols = Symbols(raw.get("symbols_catalog", []) or [])
    checkout = checkout_observation(root)
    revision = dict(raw.get("source_revision", {}) or {})
    revision.update({"index_schema_version": raw.get("schema_version"), "index_path": str(source_path), "index_sha256": sha256(source_path) if source_path.is_file() else None, "index_counts": dict(raw.get("counts", {}) or {}), "canonical_index_rebuilt": False, "second_full_scan": False, "checkout_head_observed": checkout["head"]})
    revision["index_differs_from_checkout_head"] = bool(revision.get("commit") and revision.get("commit") != checkout["head"])
    ts = finalize_probe(dict(probe) if probe is not None else probe_tree_sitter_backend(root))
    # pkg145/146 reader compatibility aliases over the richer PKG-148 probe result
    ts["move_grammar_importable"] = bool((ts.get("pypi_tree_sitter_move") or {}).get("importable"))
    ts["move_grammar_loadable"] = ts.get("parser_configured") is True
    ts["grammar_source"] = (ts.get("grammar") or {}).get("path")
    ts["source_functions"] = refs(symbols, [("edge_memory/kuzu_cpg_engine.py", "_try_init_tree_sitter_move"), ("rust_controller/src/vm_execution_bridge.rs", "build_tree_sitter_ast_args"), ("rust_controller/src/vm_execution_bridge.rs", "parse_tree_sitter_sexp"), ("rust_controller/src/vm_execution_bridge.rs", "run_tree_sitter_ast")])
    ts["runtime_acceptance"] = "NOT_PERFORMED"
    if evidence_environment is not None:
        ts["evidence_environment"] = dict(evidence_environment)
    if probe is not None:
        # The injected probe is backend evidence collected elsewhere (see
        # evidence_environment); the generation host still reports its own
        # honest probe result side by side and never inherits the claim.
        ts["host_generation_probe"] = finalize_probe(probe_tree_sitter_backend(root))
    modules = [module_entry(symbols, raw, spec) for spec in MODULES]
    rust = [module for module in modules if module["language"] == "rust"]
    python = [module for module in modules if module["language"] == "python"]
    movy = build_movy(symbols, raw, root)
    bus = build_bus(symbols, raw)
    reader = build_reader(symbols, checkout)
    generated = now()
    call_edges = list(raw.get("call_edges", []) or [])
    dataflows = list(raw.get("dataflow_and_schemas", []) or [])
    runtime = {"status": "NOT_PERFORMED", "E2": 0, "E3": 0, "full_loop_accepted": False, "note": "Source/AST map only; no current VM, DB, E2/E3 or bug-bounty acceptance receipt."}
    report = {
        "task_id": TASK_ID, "schema_version": MAP_SCHEMA_VERSION, "generated_at": generated, "generated_at_utc": generated, "categories": CATEGORIES,
        "source_revision": revision, "index_counts": dict(raw.get("counts", {}) or {}), "checkout_observation": checkout,
        "tree_sitter_backend": ts, "tree_sitter_backend_name": ts["backend"], "tree_sitter": ts,
        "movy": movy, "movy_v0_0_4": movy, "movy_subcommands": movy["subcommands"],
        "bus_ipc": bus, "bus_interfaces": bus_summary(symbols, bus),
        "graph_stores": graph_summary(symbols, raw), "graph_store_details": build_graphs(symbols, raw),
        "modules": {"rust": rust, "python": python}, "rust_modules": rust, "python_modules": python,
        "reader_functions": READER_FUNCTIONS, "reader_function_refs": reader_function_refs(symbols), "module_map": module_map(raw),
        "per_package_reader": reader,
        "infrastructure": {
            "azure_replacement_vm": [path for path in ("bicep/pkg146_replacement_vm.bicep", "bicep/pkg146_replacement_vm.json") if (root / path).is_file()],
            "scope": "Additive PKG-146 Azure replacement infrastructure; source presence is not a deployment or runtime acceptance",
            "runtime_acceptance": "NOT_PERFORMED",
        },
        "call_edge_summary": {"count": len(call_edges), "sample": call_edges[:24]},
        "dataflow_summary": {"count": len(dataflows), "sample": dataflows[:24]},
        "wiring": {"call_edges": call_edges, "dataflows": dataflows, "source": "canonical WORKTREE_AST_AND_WIRING_INDEX.json"},
        "runtime_acceptance": runtime,
        "live_evidence": {"runtime_acceptance_performed": False, "e2": 0, "e3": 0, "full_loop_accepted": False, "index_is_not_live_proof": True, "vm_db_graph_service_mutations": "NONE", "mainnet_transactions": 0, "note": "The PKG-148 Tree-sitter Move parse of real Move modules is genuine static-analysis evidence (AST counts from parser.parse()); it is not a runtime acceptance. No VM, DB, graph or service mutation, no Movy execution and no mainnet transaction is claimed by this generation run; grammar origin and verification stay bound to the selected file in the tree-sitter block."},
        "limits": ["Projection of existing AST/wiring index; no second full scan and no replacement of canonical index.", "Source revision, checkout observation and live evidence are separate fields.", "No direct database counts inferred from sidecars, Arrow streams, schemas or monitoring snapshots.", "No E2/E3 promotion and no runtime acceptance claimed.", "PKG-148 Move AST parse is static analysis evidence only; E2/E3 and full_loop_accepted stay untouched.", "Injected backend evidence carries evidence_environment provenance; the generation host reports its own probe result side by side."],
    }
    if verification is not None:
        report["pkg148_verification"] = dict(verification)
    return report


def table(headers: Iterable[str], rows: Iterable[Iterable[str]]) -> str:
    headers = list(headers)
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(cell).replace("|", "\\|").replace("\n", " ") for cell in row) + " |")
    return "\n".join(lines)


def render_markdown(data: Mapping[str, Any]) -> str:
    source, checkout, ts = data["source_revision"], data["checkout_observation"], data["tree_sitter"]
    grammar = ts.get("grammar") or {}
    lines = [
        "# PKG-148 — SHADOW Framework-Funktionslandkarte mit echtem Move-AST", "",
        "**Task:** " + data["task_id"], "**Erzeugt:** " + data["generated_at"],
        "**Art:** Projektion des vorhandenen AST-/Wiring-Index, kein erneuter Vollscan; PKG-148 ergänzt einen echten Tree-sitter-Move-Parse als statische Evidenz.", "",
        "## Scope und Evidenztrennung", "",
        "- Kanonischer Index: " + str(source.get("index_path")) + " (SHA-256 " + str(source.get("index_sha256")) + ").",
        "- source_revision.commit: " + str(source.get("commit")) + "; Index-Schema " + str(source.get("index_schema_version")) + ".",
        "- Beobachteter Checkout-HEAD: " + str(checkout.get("head")) + " (" + str(checkout.get("branch")) + ", dirty=" + str(checkout.get("dirty")) + "). Index und Checkout werden nicht gleichgesetzt: " + str(source.get("index_differs_from_checkout_head")) + ".",
        "- Die " + str(data["index_counts"].get("symbols_catalog_entries", "unbekannt")) + " Symbol-, " + str(data["index_counts"].get("call_edges_entries", "unbekannt")) + " Call-Edge- und " + str(data["index_counts"].get("dataflow_and_schemas_entries", "unbekannt")) + " Dataflow-Einträge des Index bleiben die Quelle; der kanonische Index wurde nicht ersetzt.",
        "- **Keine Laufzeitabnahme:** keine VM-/DB-/Graph-/Service-Mutation, keine Movy-Ausführung und keine Mainnet-Transaktion. E2/E3 werden nicht hochgestuft; full_loop_accepted=false.",
        "- PKG-146-Infrastruktur: " + ", ".join(data.get("infrastructure", {}).get("azure_replacement_vm", [])) + "; nur additive Quellpräsenz, kein Deploy- oder Runtime-Beweis.",
        "- Dies ist ausdrücklich **keine L0/L9-only-Ansicht**: CLI-Definitionen, konkrete Funktionen mit Pfaden/Zeilen, Schnittstellen, Writer→Reader→Effect-Kanten und Modulrollen werden separat ausgewiesen.", "",
        "## Mermaid-Übersicht", "", "~~~mermaid", "flowchart LR",
        "  CLI[Movy v0.0.4 CLI] --> Bridge[VmExecutionBridge und Movy Pipeline]",
        "  Bridge --> Bus[SQLite WAL Bus und ipc_validation_queue]",
        "  Bridge --> Arrow[Arrow IPC unter /dev/shm/shadow_ipc]",
        "  Bus --> Rust[Rust Controller und UCB/Leontief]",
        "  Arrow --> Graph[LadybugDB und Kùzu L2/CPG]",
        "  Graph --> Other[DuckPGQ Neo4j HelixDB Graphnosis]",
        "  Rust --> Metrics[Prometheus Exporter :9101]",
        "  Fork[gRPC :9002 und :9006] --> Bridge", "~~~", "",
        "Die Pfeile beschreiben Quell- und Schnittstellenwiring aus dem Index, nicht einen in diesem Lauf gemessenen Datenfluss.", "",
        "## 1. Movy Subcommands — Movy v0.0.4, tatsächlich belegt", "",
        "Die Kommandos stammen aus SuiSubcommand und AnalysisSubcommand; aliases=[] ist absichtlich leer. Builder und Caller sind Quellverweise, keine Ausführungsbehauptung.", "",
    ]
    rows = []
    for command in data["movy"]["subcommands"]:
        rows.append([command["command"], command["cli_definition"]["path"] + " " + command["variant"], fmt_refs(command["builders"], 4), fmt_refs(command["callers"], 3), "<br>".join(command["effects"])])
    lines += [table(["Kommando", "CLI-Definition", "Builder", "Caller", "Wirkung/Output"], rows), "", "## 2. IPC Bus und IPC-Schnittstellen", ""]
    bus = data["bus_ipc"]
    ipc_root = bus["ipc_root"]
    lines += [
        "- Persistenter Root: " + ipc_root["path"] + "; flüchtiger Shared-Memory-Root: " + ipc_root["shm_path"] + ". Auflösung: " + " → ".join(ipc_root["precedence"]) + ". Existenzprobe: **nicht durchgeführt**.",
        "- SQLite-Bus: " + str((bus.get("sqlite_bus") or {}).get("path_or_endpoint", "/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3")) + "; Validierungsqueue: " + bus["ipc_validation_queue"]["path"] + ".",
        "- Writer→Reader→Effect ist aus dataflow_and_schemas projiziert; Sidecar- oder Telemetriezahlen werden nicht als Direkt-DB-Counts verwendet.", "",
    ]
    rows = []
    for edge in bus["writer_reader_effect"]:
        rows.append([str(edge.get("channel_id")), str(edge.get("path_or_endpoint")), str(edge.get("writer")), "<br>".join(edge.get("readers") or []), str(edge.get("effect"))])
    queue = bus["ipc_validation_queue"]
    rows.append(["ipc_validation_queue", queue["path"], fmt_refs(queue["writers"], 3), fmt_refs(queue["readers"], 3), queue["effect"]])
    lines += [table(["Kanal", "Pfad/Endpunkt", "Writer", "Reader", "Effect/Schema"], rows), "", "### gRPC und Exporter", ""]
    for endpoint in bus["grpc_endpoints"]:
        lines.append("- " + str(endpoint.get("path_or_endpoint")) + ": " + str(endpoint.get("schema_contract")) + " Writer: " + str(endpoint.get("writer")) + "; Reader: " + ", ".join(endpoint.get("readers") or []) + ".")
    exporter = bus.get("exporter_9101") or {}
    lines.append("- Exporter " + str(exporter.get("path_or_endpoint", "127.0.0.1:9101")) + ": Writer " + str(exporter.get("writer", "scripts/monitoring/shadow_prometheus_exporter.py")) + "; Reader: " + ", ".join(exporter.get("readers") or []) + "; fehlende Telemetrie ist nicht measured_zero.")
    lines += ["", "## 3. LadybugDB / CPG / L2 / Kùzu / Neo4j / Graphnosis / Helix / DuckPGQ", "", "Alle Einträge haben direct_db_counts=null; der Bericht erhebt keine Direkt-DB-Zählung und führt keine DB-Sonde aus.", ""]
    rows = []
    for graph in data["graph_stores"]:
        rows.append([graph["name"] + " (" + graph["layer"] + ")", "<br>".join(graph["paths"]), fmt_refs(graph["writers"], 3), fmt_refs(graph["readers"], 3), graph["role"]])
    lines += [table(["Backend/Schicht", "Pfad/Endpunkt", "Writer", "Reader", "Rolle"], rows), "", "## 4. Rust- und Python-Modullandkarte", "", "Die Funktionen sind aus symbols_catalog aufgelöst. Fehlende Zeilen werden als nicht indexierte Quellverträge markiert, nicht erfunden.", ""]
    for language, title in (("rust", "Rust"), ("python", "Python")):
        lines += ["### " + title, ""]
        rows = []
        for module in data["modules"][language]:
            rows.append([module["path"], module["role"], str(module["symbol_count_in_index"]), fmt_refs(module["functions"], 7)])
        lines += [table(["Modul/Pfad", "Funktionsrolle", "Index-Symbole", "Konkrete Funktionen/Pfade"], rows), ""]
    reader = data["per_package_reader"]
    lines += [
        "## 5. Per-package Reader / Export-repo-info", "",
        "- Im aktuellen Diff vorhanden: **" + str(reader["present_in_current_diff"]) + "** (" + reader["diff_note"] + ").",
        "- Exporter: " + fmt_refs(reader["exporter"], 4),
        "- Read-only Reader: " + fmt_refs(reader["reader"], 2) + "; Caller: " + fmt_refs(reader["caller"], 2) + ".",
        "- Wirkung: " + reader["effect"] + ".", "",
        "## 6. Tree-sitter-Backend — echter Move-AST-Nachweis", "",
        "- tree_sitter importierbar: **" + str(ts.get("tree_sitter_importable")) + "** (Version " + str(ts.get("tree_sitter_version", "unbekannt")) + "); Parser konfiguriert: **" + str(ts.get("parser_configured")) + "**; parse_attempted=**" + str(ts.get("parse_attempted")) + "**; fake_parse=**" + str(ts.get("fake_parse")) + "**.",
        "- Ausgewähltes Backend: **" + str(ts.get("backend")) + "** (" + str(ts.get("backend_status")) + "); classify: " + str(ts.get("selected_backend")) + ".",
        "- Grammatik: " + str(grammar.get("path")) + "; SHA-256 **" + str(grammar.get("sha256")) + "**; Format " + str(grammar.get("format")) + ". Quelle/Verifikation: " + str(grammar.get("source_hint") or "keine geladene Grammatik; keine Remote-Herkunft behauptet") + ".",
        "- Sprachkonstruktion: tree_sitter.Language über **" + str(ts.get("language_construction")) + "**. PyPI-Binding tree_sitter_move ist reine Statusevidenz (invalid ELF), nie Grammatikquelle.",
    ]
    if ts.get("parse_attempted") and ts.get("parsed_sources"):
        parse_rows = []
        for entry in ts["parsed_sources"]:
            parse_rows.append([str(entry.get("rel_path")), str(entry.get("source_bytes")), str(entry.get("node_count")), str(entry.get("error_node_count")), str(entry.get("missing_node_count")), str(entry.get("function_count")), str(entry.get("call_count")), str(entry.get("has_error"))])
        totals = ts.get("totals") or {}
        control = ts.get("negative_control") or {}
        lines += [
            "Echte Parse-Ergebnisse aus parser.parse() im meldenden Prozess (keine erfundenen Zahlen):", "",
            table(["Move-Quelle", "Bytes", "AST-Knoten", "ERROR", "Missing", "Funktionen", "Calls", "has_error"], parse_rows), "",
            "- Summen: " + str(totals.get("sources")) + " Quellen, " + str(totals.get("nodes")) + " AST-Knoten, " + str(totals.get("error_nodes")) + " ERROR-Knoten, " + str(totals.get("missing_nodes")) + " Missing-Knoten, " + str(totals.get("functions")) + " Funktionen, " + str(totals.get("calls")) + " Calls; has_error gesamt=" + str(ts.get("has_error")) + ".",
            "- Negativkontrolle mit ungültigem Move-Snippet: has_error=" + str(control.get("has_error")) + ", ERROR-Knoten=" + str(control.get("error_node_count")) + ", ok=" + str(control.get("ok")) + ".",
        ]
        sample = ts["parsed_sources"][0]
        fn_rows = [[str(f.get("name")), str(f.get("kind")), str(f.get("start_line_1based")), str(f.get("end_line_1based"))] for f in (sample.get("functions") or [])[:8]]
        lines += ["Beispiel-Symbole aus " + str(sample.get("rel_path")) + " (Datei:Zeile-gebunden):", "", table(["Funktion", "Knotentyp", "Startzeile", "Endzeile"], fn_rows), ""]
    else:
        lines += [
            "In dieser Umgebung wurde kein Parse durchgeführt: **" + str(ts.get("backend")) + "**.",
            "Ehrliche Gründe: " + "; ".join(ts.get("unavailable_reasons") or ["unbekannt"]) + ".",
            "Der strukturelle Fallback bleibt wirksam; es wird kein Tree-sitter-Erfolg behauptet.", "",
        ]
    probe_errors = [str(error) for error in (ts.get("errors") or []) if str(error).strip()]
    if ts.get("error"):
        lines += ["- Fehlerstatus des Tree-sitter-Blocks: " + str(ts.get("error")) + "."]
    if probe_errors:
        lines += ["Datei-/Backend-Fehler ohne Verwerfen einzelner Move-Dateien:", ""]
        lines += ["- " + error for error in probe_errors]
        lines += [""]
    host_probe = ts.get("host_generation_probe")
    if host_probe is not None:
        host_reasons = "; ".join(host_probe.get("unavailable_reasons") or [])
        lines += ["- Generierungshost-Probe (getrennt ausgewiesen): backend=" + str(host_probe.get("backend")) + ", parse_attempted=" + str(host_probe.get("parse_attempted")) + (", Gründe: " + host_reasons if host_reasons else "") + "."]
    evidence = ts.get("evidence_environment")
    if evidence:
        lines += ["- Evidenz-Umgebung des Tree-sitter-Blocks: " + json.dumps(evidence, ensure_ascii=False) + "."]
    lines += [
        "- Der strukturelle Fallback bleibt structural_move_revela_ast_cfg im CPG-Code; der kanonische Index verwendet Python-ast und Rust-Regex. Der PKG-148-Parse ist additive Evidenz, kein Ersatz und keine Laufzeitabnahme (E2/E3=0, full_loop_accepted=false).",
        "- Quellfunktionen: " + fmt_refs(ts.get("source_functions", []), 4) + ".", "",
    ]
    verification = data.get("pkg148_verification") or {}
    if verification:
        lines += ["## 7. PKG-148-Verifikationsläufe", ""]
        run_rows = []
        for run in verification.get("runs", []):
            run_rows.append([str(run.get("environment")), str(run.get("command")), str(run.get("exit_code")), str(run.get("result"))])
        lines += [table(["Umgebung", "Kommando", "Exit-Code", "Ergebnis"], run_rows), ""]
        for note in verification.get("notes", []):
            lines += ["- " + str(note)]
        lines += [""]
    lines += ["## " + ("8" if verification else "7") + ". Grenzen", ""]
    lines.extend("- " + limit for limit in data["limits"])
    lines += ["", "**Ergebnis:** DONE als statische Funktions-/Schnittstellenlandkarte; keine E2/E3- oder Live-Abnahme.", ""]
    return "\n".join(lines)


def write_reports(data: Mapping[str, Any], json_path: str | Path = JSON_DEFAULT, md_path: str | Path = MD_DEFAULT) -> tuple[Path, Path]:
    json_target, md_target = Path(json_path), Path(md_path)
    json_target.parent.mkdir(parents=True, exist_ok=True)
    md_target.parent.mkdir(parents=True, exist_ok=True)
    json_target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_target.write_text(render_markdown(data), encoding="utf-8")
    return json_target, md_target


def build_report(index_path: Path = DEFAULT_INDEX) -> dict[str, Any]:
    """B-compatible entry point retaining the detailed A projection."""
    return build_function_map(index_path=index_path)


def write_report(report: Mapping[str, Any], json_path: Path = DEFAULT_JSON, md_path: Path = DEFAULT_MD) -> None:
    write_reports(report, json_path, md_path)


def _probe_tree_sitter() -> dict[str, Any]:
    return probe_tree_sitter_backend()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=ROOT)
    parser.add_argument("--index", type=Path, default=None, help="Existing canonical index; never rebuilt")
    parser.add_argument("--output-json", "--json-out", dest="output_json", type=Path, default=JSON_DEFAULT)
    parser.add_argument("--output-md", "--md-out", dest="output_md", type=Path, default=MD_DEFAULT)
    parser.add_argument("--probe-json", dest="probe_json", type=Path, default=None, help="PKG-148 probe result JSON collected in a backend-capable environment; embedded as provenance-labelled tree-sitter evidence")
    parser.add_argument("--verification-json", dest="verification_json", type=Path, default=None, help="PKG-148 verification run evidence embedded into the report")
    args = parser.parse_args(argv)
    probe_value: Mapping[str, Any] | None = None
    evidence_environment: dict[str, Any] | None = None
    if args.probe_json is not None:
        # Read the probe JSON exactly once, as bytes: json.loads and the
        # SHA-256 provenance digest must describe the same immutable byte
        # snapshot, so neither a second file read nor a lossy text decode
        # (errors="replace") can diverge from the parsed evidence.
        probe_bytes = args.probe_json.read_bytes()
        payload = json.loads(probe_bytes)
        environment = payload.get("environment") if isinstance(payload, dict) else None
        probe_value = payload.get("probe") if isinstance(payload, dict) and isinstance(payload.get("probe"), dict) else payload
        evidence_environment = dict(environment) if isinstance(environment, dict) else {}
        # Provenance computed from the actual input is authoritative.  The
        # optional environment description must not be able to replace it.
        evidence_environment.update({"mode": "injected-probe-json", "source_file": str(args.probe_json), "source_sha256": hashlib.sha256(probe_bytes).hexdigest()})
    verification = json.loads(read_text(args.verification_json)) if args.verification_json is not None else None
    data = build_function_map(args.repo_root, args.index, probe=probe_value, verification=verification, evidence_environment=evidence_environment)
    json_target, md_target = write_reports(data, args.output_json, args.output_md)
    print(json.dumps({"task_id": TASK_ID, "status": "DONE", "tree_sitter_backend": data["tree_sitter_backend"], "movy_subcommands": len(data["movy_subcommands"]), "bus_interfaces": len(data["bus_interfaces"]), "graph_stores": len(data["graph_stores"]), "runtime_acceptance": data["runtime_acceptance"], "report_paths": [str(json_target), str(md_target)]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
