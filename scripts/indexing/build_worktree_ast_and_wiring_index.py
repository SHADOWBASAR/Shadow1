#!/usr/bin/env python3
"""Deterministic Worktree AST, 4-Table Wiring Indexer & Fast Query CLI for Project SHADOW.

Scans active Rust workspaces (`rust_controller` 28 modules, 36 local crates with 28 bound,
10 `movy` crates [488 pub fns], 5 `sui-prover` crates [1,495 pub fns]), Python core packages
(`src/sui_audit_workflow`, `edge_memory`, all 4 `research/*` pilot directories, active `scripts/`
including `scripts/reports/*`), and live protocol registry (`data/knowledge/sui_mainnet_live_registry.json`)
to produce the machine-readable 4-table index `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json`:

  1. `symbols_catalog`     — functions, pub fns, classes, types, packages with exact file:line & status
  2. `call_edges`          — Rust<->CLI<->Python<->Movy/Prover<->gRPC & internal import edges
  3. `dataflow_and_schemas`— SHM/SQLite-WAL/Arrow-v2/Ports/Kuzu/Cloud stores with Writer->Reader & markers
  4. `blast_radius_view`   — direct callers, downstream consumers, protected invariants & tests

CLI:
  python scripts/indexing/build_worktree_ast_and_wiring_index.py
      Rebuilds `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json` and prints count summary.
  python scripts/indexing/build_worktree_ast_and_wiring_index.py --query <term> [--table <t>] [--json]
      Queries the prebuilt index in < 50 ms with compact < 300-token output.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
OUT_JSON = REPO_ROOT / "docs" / "memory" / "WORKTREE_AST_AND_WIRING_INDEX.json"
OUT_FULL_SYMBOLS_JSON = REPO_ROOT / "out" / "full_shadow1_symbols_and_schemas.json"
CODEX_SYMBOLS_CATALOG_JSON = Path("C:/Users/User/.codex/cloud-tools/setup/shadow1-development-symbols.json")
SYMBOL_NAME_RE = re.compile(r"^[a-zA-Z0-9_]{1,100}$")

RUST_PUB_FN_RE = re.compile(
    r"^\s*pub(?:\([^)]*\))?\s+(?:async\s+)?(?:unsafe\s+)?(?:const\s+)?fn\s+([A-Za-z0-9_]+)",
    re.MULTILINE,
)
RUST_FN_RE = re.compile(
    r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?(?:const\s+)?fn\s+([A-Za-z0-9_]+)",
    re.MULTILINE,
)
RUST_STRUCT_RE = re.compile(
    r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:struct|enum|trait)\s+([A-Za-z0-9_]+)",
    re.MULTILINE,
)
RUST_MOD_RE = re.compile(r"^\s*(?:pub\s+)?mod\s+([A-Za-z0-9_]+)\s*;", re.MULTILINE)
CARGO_NAME_RE = re.compile(r'^\s*name\s*=\s*"([^"]+)"', re.MULTILINE)
CARGO_BOUND_PATH_RE = re.compile(
    r'^\s*[A-Za-z0-9_-]+\s*=\s*\{[^}]*\bpath\s*=\s*"\.\./((?:crates|crates_movy_adapted|adapters)/[^"]+)"',
    re.MULTILINE,
)

# Honest runtime status classification aligned with verified worktree audit (#342).
STUB_LOCAL_CRATE_DIRS = {
    "adapters/rust-fuzz",
    "crates/graph-model",
    "adapters/belobog",
    "agents/domain-curator",
    "agents/framework-specialist",
    "agents/maintenance",
    "agents/planner",
    "agents/skeptic",
    "agents/specification-author",
}
MINIMAL_LOCAL_CRATE_DIRS = {
    "crates/campaign-controller",
    "crates/capability-registry",
    "crates/evidence-store",
    "crates/graph-store",
    "crates/observability",
    "crates/replay",
    "crates_movy_adapted/movy_adapter_orchestrator",
    "adapters/sui-compiler",
}
STUB_WORKFLOW_MODULES = {
    "src/sui_audit_workflow/math_models.py",
    "src/sui_audit_workflow/protocol_analyzers.py",
    "src/sui_audit_workflow/anti_fp_gate.py",
}
PILOT_EDGE_MEMORY_FILES = {
    "edge_memory/offline_timeseries_parity.py",
}
REQUIRED_ACTIVE_REPORT_SCRIPTS = (
    "scripts/reports/audit_snapshot_timestamps.py",
    "scripts/reports/check_bq_consumer_readback.py",
    "scripts/reports/check_bq_export_subset.py",
)
ARCHIVED_SCRIPT_DIRS = {"_archive_202611"}

TABLE_NAMES = (
    "symbols_catalog",
    "call_edges",
    "dataflow_and_schemas",
    "blast_radius_view",
)


def _line_number_at(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _local_crate_status(rel_dir: str) -> str:
    if rel_dir in STUB_LOCAL_CRATE_DIRS:
        return "[? STUB]"
    if rel_dir in MINIMAL_LOCAL_CRATE_DIRS:
        return "[NATIV-KERN — MINIMAL]"
    return "[NATIV-KERN]"


def _bound_crate_dirs(repo_root: Path) -> set[str]:
    cargo_toml = repo_root / "rust_controller" / "Cargo.toml"
    if not cargo_toml.is_file():
        return set()
    txt = cargo_toml.read_text(encoding="utf-8", errors="replace")
    return {m.group(1).rstrip("/") for m in CARGO_BOUND_PATH_RE.finditer(txt)}


def scan_python_file(path: Path, repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    rel = path.relative_to(repo_root).as_posix()
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = len(text.splitlines())
    classes: list[str] = []
    functions: list[str] = []
    symbol_entries: list[tuple[str, str, int]] = []
    internal_imports: list[str] = []
    try:
        tree = ast.parse(text, filename=rel)
        for node in ast.iter_child_nodes(tree):
            if isinstance(node, ast.ClassDef):
                classes.append(node.name)
                symbol_entries.append((node.name, "class", int(getattr(node, "lineno", 1))))
                for method in node.body:
                    if isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        symbol_entries.append((method.name, "method", method.lineno))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions.append(node.name)
                symbol_entries.append((node.name, "fn", int(getattr(node, "lineno", 1))))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                if node.module.startswith(("sui_audit_workflow", "edge_memory", "scripts", "research")):
                    internal_imports.append(node.module)
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name.startswith(("sui_audit_workflow", "edge_memory", "scripts", "research")):
                        internal_imports.append(alias.name)
    except SyntaxError:
        pass
    return {
        "path": rel,
        "lines": lines,
        "classes": classes[:25],
        "top_functions": functions[:30],
        "internal_imports": sorted(set(internal_imports)),
        "_all_symbols": symbol_entries,
    }


def scan_rust_file(path: Path, repo_root: Path = REPO_ROOT) -> dict[str, Any]:
    rel = path.relative_to(repo_root).as_posix()
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = len(text.splitlines())
    fns = RUST_FN_RE.findall(text)
    pub_fns = RUST_PUB_FN_RE.findall(text)
    types = RUST_STRUCT_RE.findall(text)
    mods = RUST_MOD_RE.findall(text)
    return {
        "path": rel,
        "lines": lines,
        "types": types[:25],
        "functions": fns[:30],
        "pub_fn_count": len(pub_fns),
        "fn_count": len(fns),
        "declared_mods": mods,
    }


def _extract_rust_pub_fn_symbols(
    crate_dir: Path,
    crate_name: str,
    layer: str,
    status: str,
    repo_root: Path = REPO_ROOT,
) -> tuple[list[dict[str, Any]], int, int]:
    """Extract all pub fn symbols from `src/**/*.rs` inside a Rust crate."""
    src_root = crate_dir / "src"
    if not src_root.is_dir():
        return [], 0, 0
    records: list[dict[str, Any]] = []
    pub_fn_total = 0
    all_fn_total = 0
    for rs_path in sorted(src_root.rglob("*.rs")):
        if "target" in rs_path.parts:
            continue
        rel = rs_path.relative_to(repo_root).as_posix()
        text = rs_path.read_text(encoding="utf-8", errors="replace")
        all_fn_total += len(RUST_FN_RE.findall(text))
        for m in RUST_PUB_FN_RE.finditer(text):
            pub_fn_total += 1
            records.append(
                {
                    "sym": m.group(1),
                    "kind": "pub_fn",
                    "layer": layer,
                    "crate_or_pkg": crate_name,
                    "path": rel,
                    "line": _line_number_at(text, m.start()),
                    "status": status,
                }
            )
        for m in RUST_STRUCT_RE.finditer(text):
            line_txt = text[m.start() : text.find("\n", m.start())].lstrip()
            if "enum " in line_txt:
                skind = "enum"
            elif "trait " in line_txt:
                skind = "trait"
            else:
                skind = "struct"
            records.append(
                {
                    "sym": m.group(1),
                    "kind": skind,
                    "layer": layer,
                    "crate_or_pkg": crate_name,
                    "path": rel,
                    "line": _line_number_at(text, m.start()),
                    "status": status,
                }
            )
    return records, pub_fn_total, all_fn_total


def scan_cargo_crates(
    base_dirs: list[str],
    layer: str,
    repo_root: Path = REPO_ROOT,
    bound_dirs: set[str] | None = None,
    include_virtual_workspace: bool = False,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    crates_out: list[dict[str, Any]] = []
    symbols_out: list[dict[str, Any]] = []
    for d in base_dirs:
        root_d = repo_root / d
        if not root_d.exists():
            continue
        for toml in sorted(root_d.rglob("Cargo.toml")):
            if "target" in toml.parts:
                continue
            txt = toml.read_text(encoding="utf-8", errors="replace")
            is_virtual = "[package]" not in txt
            if is_virtual and not include_virtual_workspace:
                continue
            m = CARGO_NAME_RE.search(txt)
            pkg_name = m.group(1) if m else toml.parent.name
            rel_dir = toml.parent.relative_to(repo_root).as_posix()
            if layer == "local_crate":
                status = "[NATIV-KERN (Workspace)]" if is_virtual else _local_crate_status(rel_dir)
            elif layer == "movy":
                status = "[? STUB]" if pkg_name == "movy-aptos" else "[NATIV-KERN]"
            elif layer == "sui_prover":
                status = "[? STUB]" if pkg_name == "lambda-boogie-handler" else "[NATIV-KERN]"
            else:
                status = "[NATIV-KERN]"

            lib_rs = toml.parent / "src" / "lib.rs"
            main_rs = toml.parent / "src" / "main.rs"
            entry = lib_rs if lib_rs.exists() else (main_rs if main_rs.exists() else None)
            symbols = scan_rust_file(entry, repo_root) if entry else {"types": [], "functions": [], "lines": 0}
            crate_syms, pub_fn_cnt, all_fn_cnt = _extract_rust_pub_fn_symbols(
                toml.parent, pkg_name, layer, status, repo_root=repo_root
            )
            symbols_out.extend(crate_syms)
            entry_dict: dict[str, Any] = {
                "crate_name": pkg_name,
                "manifest": toml.relative_to(repo_root).as_posix(),
                "entry_lines": symbols.get("lines", 0),
                "pub_fn_count": pub_fn_cnt,
                "all_fn_count": all_fn_cnt,
                "status": status,
                "key_types": symbols.get("types", [])[:12],
                "key_functions": symbols.get("functions", [])[:12],
            }
            if bound_dirs is not None:
                entry_dict["bound_in_rust_controller"] = rel_dir in bound_dirs
            crates_out.append(entry_dict)
    return crates_out, symbols_out


def scan_research_pilots(repo_root: Path = REPO_ROOT) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Scan ALL directories under `research/*` (quality_atlas, atlas_batch_pilot, version_map_pilot, telemetry_presence_check)."""
    research_root = repo_root / "research"
    if not research_root.is_dir():
        return [], []
    modules_out: list[dict[str, Any]] = []
    symbols_out: list[dict[str, Any]] = []
    for subdir in sorted(p for p in research_root.iterdir() if p.is_dir() and not p.name.startswith("__")):
        pkg_name = f"research/{subdir.name}"
        for py_path in sorted(subdir.rglob("*.py")):
            if "__pycache__" in py_path.parts or py_path.name.startswith("test_"):
                continue
            info = scan_python_file(py_path, repo_root)
            all_syms = info.pop("_all_symbols", [])
            info["pilot_dir"] = pkg_name
            info["status"] = "[PILOT]"
            modules_out.append(info)
            for sym_name, sym_kind, lineno in all_syms:
                symbols_out.append(
                    {
                        "sym": sym_name,
                        "kind": sym_kind,
                        "layer": "research_pilot",
                        "crate_or_pkg": pkg_name,
                        "path": info["path"],
                        "line": lineno,
                        "status": "[PILOT]",
                    }
                )
        for doc_path in sorted(subdir.glob("*.md")):
            rel_doc = doc_path.relative_to(repo_root).as_posix()
            symbols_out.append(
                {
                    "sym": doc_path.stem,
                    "kind": "design_doc",
                    "layer": "research_pilot",
                    "crate_or_pkg": pkg_name,
                    "path": rel_doc,
                    "line": 1,
                    "status": "[PILOT]",
                }
            )
    return modules_out, symbols_out


def _build_canonical_call_edges(py_modules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build deterministic Rust<->CLI<->Python<->Movy/Prover<->gRPC + Python import call edges."""
    edges: list[dict[str, Any]] = [
        {
            "id": "edge_rc_movy_fuzz",
            "caller": "rust_controller/src/vm_execution_bridge.rs",
            "callee": "external_frameworks/movy/crates/movy/src/main.rs::sui_fuzz",
            "edge_type": "rust_cli_spawn",
            "mechanism": "movy sui fuzz --rpc 127.0.0.1:9005 --extra-sources ...",
            "status": "[NATIV-KERN]",
            "notes": "Active Zero-Belobog fuzzer execution; scope flags (--include-functions/modules) wired in PKG-33.",
        },
        {
            "id": "edge_rc_movy_static_analysis",
            "caller": "rust_controller/src/vm_execution_bridge.rs",
            "callee": "external_frameworks/movy/crates/movy-static-analysis/src/sui/common.rs",
            "edge_type": "rust_cli_spawn",
            "mechanism": "movy sui static-analysis",
            "status": "[NATIV-KERN]",
            "notes": "8 bytecode detectors; transitive closure guarded against move-model/src/model.rs:1706 panic.",
        },
        {
            "id": "edge_rc_movy_analysis_graphs",
            "caller": "rust_controller/src/vm_execution_bridge.rs",
            "callee": "external_frameworks/movy/crates/movy-analysis/src/lib.rs",
            "edge_type": "rust_cli_spawn",
            "mechanism": "movy analysis {call-graph,type-graph,export-repo-info}",
            "status": "[NATIV-KERN]",
            "notes": "Exports call/type/repo metadata consumed by storage_router.rs and movy_adapter_graph.",
        },
        {
            "id": "edge_rc_movy_trace_tx_unused",
            "caller": "rust_controller/src/vm_execution_bridge.rs::run_movy_trace_tx",
            "callee": "external_frameworks/movy/crates/movy/src/sui/trace.rs",
            "edge_type": "rust_cli_spawn",
            "mechanism": "movy sui trace-tx",
            "status": "[? STUB]",
            "notes": "Wrapper exists in vm_execution_bridge.rs with 0 runtime callers from main.rs.",
        },
        {
            "id": "edge_rc_movy_build_deploy_unused",
            "caller": "rust_controller/src/vm_execution_bridge.rs::run_movy_build_deploy",
            "callee": "external_frameworks/movy/crates/movy/src/sui/build.rs",
            "edge_type": "rust_cli_spawn",
            "mechanism": "movy sui build-deploy",
            "status": "[? STUB]",
            "notes": "Wrapper exists in vm_execution_bridge.rs with 0 runtime callers from main.rs.",
        },
        {
            "id": "edge_rc_sui_prover",
            "caller": "rust_controller/src/vm_execution_bridge.rs::run_sui_prover_cli_with_companion",
            "callee": "external_frameworks/sui-prover/crates/sui-prover/src/main.rs",
            "edge_type": "rust_cli_spawn",
            "mechanism": "sui-prover --path <pkg> [--functions --explain --split-paths --use_array_theory]",
            "status": "[NATIV-KERN]",
            "notes": "Orthogonal formal verification via Boogie/Z3; companion specs upgraded in PKG-33.",
        },
        {
            "id": "edge_rc_revela_decompiler",
            "caller": "rust_controller/src/vm_execution_bridge.rs",
            "callee": "adapters/decompiler/src/lib.rs::RevelaDecompilerAdapter",
            "edge_type": "rust_cli_spawn",
            "mechanism": "revela -b <module.mv>",
            "status": "[NATIV-KERN]",
            "notes": "Decompiles on-chain .mv bytecode for closed-source CPG and V1->V2 upgrade diffing.",
        },
        {
            "id": "edge_rc_skry_knowdit_movescanner",
            "caller": "rust_controller/src/vm_execution_bridge.rs",
            "callee": "external_frameworks/knowdit/src/main.rs",
            "edge_type": "rust_cli_spawn",
            "mechanism": "skry analyze | move-scanner | knowdit scan",
            "status": "[NATIV-KERN]",
            "notes": "Static E1 hint generators; 2-stage promotion triggers targeted Prover/Movy witness.",
        },
        {
            "id": "edge_rc_dual_solver_smt",
            "caller": "rust_controller/src/prover_smt.rs",
            "callee": "scripts/real_dual_solver_smt_racer.py",
            "edge_type": "ipc_shm_file",
            "mechanism": f"/{'/'.join(('dev', 'shm', 'shadow_ipc'))}/grounded_smt_queue/*.smt2 -> z3 + cvc5 -> solver_witnesses.json",
            "status": "[NATIV-KERN]",
            "notes": "QF_BV256 dual-solver racer with BYTECODE_GROUNDED_SMT2 + formula_sha256 binding.",
        },
        {
            "id": "edge_rc_parallax_grpc_9002",
            "caller": "rust_controller/src/parallax_fork.rs",
            "callee": "sui-fork-real@127.0.0.1:9002",
            "edge_type": "grpc_rpc",
            "mechanism": "HTTP/2 Tonic gRPC sui.rpc.v2 (Unpatched Mainnet Fork, Checkpoint 341905794)",
            "status": "[NATIV-KERN]",
            "notes": "Unpatched mainnet replay on port 9002 for E2/E3 verification.",
        },
        {
            "id": "edge_rc_parallax_grpc_9006",
            "caller": "rust_controller/src/parallax_fork.rs",
            "callee": "sui-fork-real@127.0.0.1:9006",
            "edge_type": "grpc_rpc",
            "mechanism": "HTTP/2 Tonic gRPC sui.rpc.v2 (Patched-Negative Control Fork)",
            "status": "[NATIV-KERN]",
            "notes": "Patched-negative control fork on port 9006 for coupled differential testing.",
        },
        {
            "id": "edge_pyth_reader_grpc_9002",
            "caller": "scripts/pyth_price_info_reader.py",
            "callee": "sui-fork-real@127.0.0.1:9002",
            "edge_type": "grpc_rpc",
            "mechanism": "sui.rpc.v2.LedgerService/GetObject (149B Pyth PriceInfoObject BCS)",
            "status": "[NATIV-KERN]",
            "notes": "Reads real on-chain Pyth price/conf/timestamp objects; zero dummy VAAs.",
        },
        {
            "id": "edge_movy_prepare_grpc_9002",
            "caller": "external_frameworks/movy/crates/movy-sui/src/database/env.rs",
            "callee": "sui-fork-real@127.0.0.1:9002",
            "edge_type": "grpc_rpc",
            "mechanism": "HTTP/2 gRPC object hydration + grpc_hydration_receipt.json",
            "status": "[NATIV-KERN]",
            "notes": "Hydrates live shared objects for Movy fuzzing and static-analysis closure.",
        },
        {
            "id": "edge_rc_storage_sqlite_bus",
            "caller": "rust_controller/src/storage_router.rs",
            "callee": f"/{'/'.join(('dev', 'shm', 'shadow_ipc'))}/shadow_ipc_bus.sqlite3",
            "edge_type": "ipc_sqlite_wal",
            "mechanism": "SQLite WAL bus (BEGIN IMMEDIATE, non_vacuous_verified=1, UNPROVEN!=FALSIFIED)",
            "status": "[NATIV-KERN]",
            "notes": "Zero-JSON control & validation bus between Rust controller and Python cognition.",
        },
        {
            "id": "edge_py_cognition_arrow_priors",
            "caller": "scripts/shadow_movy_l0_l9_engine.py",
            "callee": "rust_controller/src/mission_filter.rs",
            "edge_type": "ipc_arrow_v2",
            "mechanism": f"/{'/'.join(('dev', 'shm', 'shadow_ipc'))}/leontief_atlas_priors.arrow + kuzu_cpg_projection.arrow",
            "status": "[NATIV-KERN]",
            "notes": "Capped E1 priors (<= 0.20/(1+visits), 0 pulls) fed from Sparse-Leontief/Atlas & Kuzu CPG.",
        },
        {
            "id": "edge_py_orchestrator_multigraph",
            "caller": "scripts/movy_dual_solver_sync_orchestrator.py",
            "callee": "edge_memory/sync_unified_multi_graph.py",
            "edge_type": "python_import",
            "mechanism": "Multi-graph sync (Kuzu L1/L2/CPG, Sophia III, Cognee ECL, PUMA, Neo4j)",
            "status": "[NATIV-KERN]",
            "notes": "Single-writer lock protected sync across memory stores.",
        },
        {
            "id": "edge_research_pilots_to_cognition",
            "caller": "research/quality_atlas/effort_leontief.py",
            "callee": "src/sui_audit_workflow/nonlinear_graph_engine.py",
            "edge_type": "python_import",
            "mechanism": "3-stage Sparse-Leontief + Fixed-Share Hedge + Atlas ID Spine integration (PKG-32)",
            "status": "[PILOT]",
            "notes": "OpenClaw research pilots (quality_atlas, atlas_batch_pilot, version_map_pilot, telemetry_presence_check).",
        },
        {
            "id": "edge_reports_bq_readback",
            "caller": "scripts/reports/check_bq_consumer_readback.py",
            "callee": "bigquery://project-6edb9a2f-24f9-4dec-a8c.shadow_asi_arch",
            "edge_type": "cloud_api",
            "mechanism": "Read-only BQ export subset, consumer readback & snapshot timestamp parity",
            "status": "[NATIV-KERN]",
            "notes": "Active verification scripts under scripts/reports/ (never quarantine).",
        },
        {
            "id": "edge_azure_memory_sync",
            "caller": "scripts/ops/sync_swarm_and_architecture_memory.py",
            "callee": "https://shadow-memory-cosmos.documents.azure.com:443/ + https://shadow-memory-search.search.windows.net",
            "edge_type": "cloud_api",
            "mechanism": "Entra ID AAD -> Cosmos DB (agent-memory) + Foundry IQ (shadow-plan 1536-d)",
            "status": "[NATIV-KERN]",
            "notes": "Requires cognitiveservices endpoint for text-embedding-3-small & multi-container routing.",
        },
        {
            "id": "edge_stub_rust_fuzz_adapter",
            "caller": "rust_controller/src/lib.rs",
            "callee": "adapters/rust-fuzz/src/lib.rs",
            "edge_type": "rust_crate_binding",
            "mechanism": "pub use shadow_adapter_rust_fuzz as _; (F-27 linker binding only)",
            "status": "[? STUB]",
            "notes": "Protected under F-27 (28 bound crates); 0 runtime callers from main.rs.",
        },
        {
            "id": "edge_stub_graph_model_crate",
            "caller": "rust_controller/src/lib.rs",
            "callee": "crates/graph-model/src/lib.rs",
            "edge_type": "rust_crate_binding",
            "mechanism": "pub use shadow_graph_model as _; (F-27 linker binding only)",
            "status": "[? STUB]",
            "notes": "Protected under F-27 (28 bound crates); only unit-tested in dual_graph.rs, 0 main.rs callers.",
        },
        {
            "id": "edge_stub_certora_cvlm",
            "caller": "rust_controller/src/framework_adapters.rs",
            "callee": "external_frameworks/cvl-move-proto",
            "edge_type": "rust_cli_spawn",
            "mechanism": "certoraSuiProver (masked unavailable=True)",
            "status": "[? STUB]",
            "notes": "Masked at boot until Certora binary/key is provisioned; 0 pulls, 0.0 reward.",
        },
    ]

    # Add deterministic Python internal import edges from AST scan.
    seen_py_edges: set[tuple[str, str]] = set()
    for mod in py_modules:
        caller = mod["path"]
        mod_status = mod.get("status", "[NATIV-KERN]")
        for imp in mod.get("internal_imports", []):
            key = (caller, imp)
            if key in seen_py_edges:
                continue
            seen_py_edges.add(key)
            edges.append(
                {
                    "id": f"py_imp_{len(seen_py_edges):04d}",
                    "caller": caller,
                    "callee": imp,
                    "edge_type": "python_import",
                    "mechanism": f"import {imp}",
                    "status": mod_status,
                    "notes": "AST-extracted internal Python module dependency.",
                }
            )
    return edges


def _build_dataflow_and_schemas() -> list[dict[str, Any]]:
    """Canonical SHM, SQLite WAL, Arrow IPC v2, Port, Kuzu, and Cloud Store dataflow table."""
    shm_ipc = "/" + "/".join(("dev", "shm", "shadow_ipc"))
    return [
        {
            "channel_id": "shm_sqlite_ipc_bus",
            "kind": "ipc_sqlite_wal",
            "path_or_endpoint": f"{shm_ipc}/shadow_ipc_bus.sqlite3",
            "writer": "rust_controller/src/storage_router.rs & scripts/shadow_movy_l0_l9_engine.py (BEGIN IMMEDIATE)",
            "readers": [
                "rust_controller/src/main.rs",
                "rust_controller/src/mission_filter.rs",
                "scripts/monitoring/shadow_prometheus_exporter.py",
            ],
            "schema_contract": "CHECK(non_vacuous_verified=1), secondary_family IS NOT NULL, witness_families_mask, patched_control='ZERO_LOSS_PASS', UNPROVEN!=FALSIFIED",
            "status": "[NATIV-KERN]",
            "protection_rule": "Never stage .sqlite3/.sqlite3-wal/.sqlite3-shm in Git (gitops_guard.py).",
        },
        {
            "channel_id": "arrow_kuzu_l2_w1_w10",
            "kind": "ipc_arrow_v2",
            "path_or_endpoint": f"{shm_ipc}/kuzu_l2_w1_w10.arrow",
            "writer": "scripts/shadow_movy_l0_l9_engine.py",
            "readers": ["rust_controller/src/kuzu_cache.rs", "rust_controller/src/storage_router.rs"],
            "schema_contract": "Apache Arrow IPC v2 (memmap2 zero-copy), corpus_sha256-bound W1..W10 structural facts",
            "status": "[NATIV-KERN]",
            "protection_rule": "Atomic tmp+replace; never stage .arrow in Git.",
        },
        {
            "channel_id": "arrow_kuzu_cpg_projection",
            "kind": "ipc_arrow_v2",
            "path_or_endpoint": f"{shm_ipc}/kuzu_cpg_projection.arrow",
            "writer": "edge_memory/kuzu_cpg_engine.py",
            "readers": [
                "rust_controller/src/mission_filter.rs",
                "scripts/monitoring/shadow_prometheus_exporter.py",
            ],
            "schema_contract": "Apache Arrow IPC v2 (pyarrow), CPG node counts, 64-d vector boost & 5 semantic link summaries",
            "status": "[NATIV-KERN]",
            "protection_rule": "Close kuzu_l2_db BEFORE opening kuzu_cpg.db.",
        },
        {
            "channel_id": "arrow_leontief_atlas_priors",
            "kind": "ipc_arrow_v2",
            "path_or_endpoint": f"{shm_ipc}/leontief_atlas_priors.arrow",
            "writer": "research/quality_atlas/release_learning.py & scripts/shadow_movy_l0_l9_engine.py",
            "readers": [
                "rust_controller/src/mission_filter.rs",
                "rust_controller/src/bandit_policy.rs",
                "rust_controller/src/scheduler_mmode.rs",
            ],
            "schema_contract": "Sparse-Leontief x_t/y_t/x_t_ge3 + Fixed-Share Hedge weights; scenario_only=true, E1_PRIOR <= 0.20/(1+visits), 0 pulls, !move_package_digest.is_empty()",
            "status": "[PILOT]",
            "protection_rule": "doc_package_key != move_package_digest; 3 timestamps (imported_at, describes_code_at, modeled_effect_lag).",
        },
        {
            "channel_id": "arrow_movy_objects",
            "kind": "ipc_arrow_v2",
            "path_or_endpoint": f"{shm_ipc}/movy_objects_<target>.arrow",
            "writer": "crates_movy_adapted/movy_adapter_dof",
            "readers": ["external_frameworks/movy/crates/movy-fuzz"],
            "schema_contract": "Hydrated Gate-A shared objects & BCS state metadata per target",
            "status": "[NATIV-KERN]",
            "protection_rule": "Never stage .arrow in Git.",
        },
        {
            "channel_id": "arrow_tree_traces",
            "kind": "ipc_arrow_v2",
            "path_or_endpoint": f"{shm_ipc}/tree_traces_<target>.arrow",
            "writer": "external_frameworks/movy/crates/movy-replay",
            "readers": ["crates_movy_adapted/movy_adapter_oracles", "rust_controller/src/prover_smt.rs"],
            "schema_contract": "MoveVM execution traces & branch guards for InfiniteLoopOracle and SMT grounding",
            "status": "[NATIV-KERN]",
            "protection_rule": "Never stage .arrow in Git.",
        },
        {
            "channel_id": "arrow_fuzz_meta",
            "kind": "ipc_arrow_v2",
            "path_or_endpoint": f"{shm_ipc}/fuzz_meta_<target>.arrow",
            "writer": "external_frameworks/movy/crates/movy-fuzz",
            "readers": ["rust_controller/src/bandit_policy.rs", "scripts/monitoring/shadow_prometheus_exporter.py"],
            "schema_contract": "Coverage, oracle hits (7 Sui oracles), execution status (UNPROVEN != FALSIFIED)",
            "status": "[NATIV-KERN]",
            "protection_rule": "No positive UCB reward on timeout/error/unavailable.",
        },
        {
            "channel_id": "shm_grounded_smt_queue",
            "kind": "ipc_shm_file",
            "path_or_endpoint": f"{shm_ipc}/grounded_smt_queue/*.smt2",
            "writer": "rust_controller/src/prover_smt.rs & scripts/shadow_movy_l0_l9_engine.py",
            "readers": ["scripts/real_dual_solver_smt_racer.py"],
            "schema_contract": "QF_BV256 SMT2 with ;; [BYTECODE_GROUNDED_SMT2] + formula_sha256 -> solver_witnesses.json",
            "status": "[NATIV-KERN]",
            "protection_rule": "Reject ungrounded/label-only formulas in Gate B.",
        },
        {
            "channel_id": "kuzu_l1_db",
            "kind": "kuzu_db",
            "path_or_endpoint": "data/memory/kuzu_db",
            "writer": "edge_memory/sync_unified_multi_graph.py (single-writer lock)",
            "readers": ["src/sui_audit_workflow/memory_graph.py", "rust_controller/src/kuzu_cache.rs"],
            "schema_contract": "L1 MissionTriplets (796), DomainPatterns (101), DualGraph",
            "status": "[NATIV-KERN]",
            "protection_rule": "F-28 protected: 0 DB resets, never mix with L2 or CPG.",
        },
        {
            "channel_id": "kuzu_l2_db",
            "kind": "kuzu_db",
            "path_or_endpoint": "movy_engine/kuzu_l2_db",
            "writer": "scripts/shadow_movy_l0_l9_engine.py",
            "readers": ["scripts/shadow_movy_l0_l9_engine.py"],
            "schema_contract": "L2 Skry Datalog facts (8 structural edge types, W1..W11)",
            "status": "[NATIV-KERN]",
            "protection_rule": "F-28 protected; MUST call KuzuL2Graph.close() before opening kuzu_cpg.db.",
        },
        {
            "channel_id": "kuzu_cpg_db",
            "kind": "kuzu_db",
            "path_or_endpoint": "movy_engine/kuzu_cpg.db",
            "writer": "edge_memory/kuzu_cpg_engine.py",
            "readers": ["edge_memory/kuzu_cpg_engine.py", "scripts/shadow_movy_l0_l9_engine.py"],
            "schema_contract": "AST/CFG/CPG + 64-d CpgVectorNode + 5 semantic edges (TARGETS, TESTS_PROPERTY, SUPPORTS, REFUTES, DOCUMENTS)",
            "status": "[NATIV-KERN]",
            "protection_rule": "F-28 protected: 0 DB resets.",
        },
        {
            "channel_id": "sophia_sqlite_db",
            "kind": "sqlite_db",
            "path_or_endpoint": "data/memory/asi_arch_memory.db",
            "writer": "edge_memory/sophia_episodic_memory.py (sophia_sqlite.writer.lock)",
            "readers": ["edge_memory/sync_unified_multi_graph.py", "edge_memory/recovery_loop.py"],
            "schema_contract": "Sophia III episodic memory with 6-tuple non-destructive upgrade invalidation (STALE)",
            "status": "[NATIV-KERN]",
            "protection_rule": "F-28 protected; UNPROVEN never enters negative cache.",
        },
        {
            "channel_id": "port_parallax_9002",
            "kind": "grpc_port",
            "path_or_endpoint": "127.0.0.1:9002",
            "writer": "sui-fork-real (RocksDB checkpoint 341905794, unpatched)",
            "readers": ["rust_controller/src/parallax_fork.rs", "scripts/pyth_price_info_reader.py", "external_frameworks/movy/crates/movy-sui"],
            "schema_contract": "HTTP/2 Tonic gRPC sui.rpc.v2 (Unpatched Mainnet Fork)",
            "status": "[NATIV-KERN]",
            "protection_rule": "Local isolated fork only; zero mainnet writes.",
        },
        {
            "channel_id": "port_parallax_9006",
            "kind": "grpc_port",
            "path_or_endpoint": "127.0.0.1:9006",
            "writer": "sui-fork-real (RocksDB checkpoint 341905794, patched-negative control)",
            "readers": ["rust_controller/src/parallax_fork.rs"],
            "schema_contract": "HTTP/2 Tonic gRPC sui.rpc.v2 (Patched Control Fork)",
            "status": "[NATIV-KERN]",
            "protection_rule": "Local isolated patched fork only; mandatory for E2/E3 coupled controls.",
        },
        {
            "channel_id": "port_parallax_9005",
            "kind": "reserved_free_port",
            "path_or_endpoint": "127.0.0.1:9005",
            "writer": "FREE / de-conflicted",
            "readers": [],
            "schema_contract": "Reserved Free Port",
            "status": "[FREE]",
            "protection_rule": "De-conflicted from patched fork (:9006).",
        },
        {
            "channel_id": "port_prometheus_9090_9101",
            "kind": "metrics_port",
            "path_or_endpoint": "127.0.0.1:9090 & 127.0.0.1:9101",
            "writer": "scripts/monitoring/shadow_prometheus_exporter.py",
            "readers": ["scripts/monitoring/shadow_closed_loop_and_telemetry_engine.py", "rust_controller/src/monitor.rs"],
            "schema_contract": "Prometheus exposition format; missing != measured_zero (telemetry_presence_check)",
            "status": "[NATIV-KERN]",
            "protection_rule": "Never fabricate zero metrics for missing telemetry.",
        },
        {
            "channel_id": "neo4j_tier2_dual_graph",
            "kind": "neo4j_graph",
            "path_or_endpoint": "bolt://192.168.178.41:7687 (HTTP :7474)",
            "writer": "edge_memory/sync_unified_multi_graph.py",
            "readers": ["src/sui_audit_workflow/memory_graph.py", "rust_controller/src/storage_router.rs"],
            "schema_contract": "L3 Cross-Protocol Dual-Graph (6 GB budget, cores 0-1 on Tier-2 PC)",
            "status": "[NATIV-KERN]",
            "protection_rule": "F-28 protected: 0 DB resets.",
        },
        {
            "channel_id": "openclaw_gateway_18790",
            "kind": "metrics_port",
            "path_or_endpoint": "127.0.0.1:18790",
            "writer": "OpenClaw runtime (externally managed)",
            "readers": ["src/sui_audit_workflow/openclaw_sol_client.py", "crates/model-router"],
            "schema_contract": "Foundry-only model allowlist: shadow-foundry/model-router, shadow-foundry/gpt-6.2-astra",
            "status": "[NATIV-KERN]",
            "protection_rule": "F-28: Never modify OpenClaw gateway/ACL/credentials; no Gemini models in OpenClaw.",
        },
        {
            "channel_id": "azure_cosmos_agent_memory",
            "kind": "cloud_store",
            "path_or_endpoint": "https://shadow-memory-cosmos.documents.azure.com:443/ (DB: agent-memory)",
            "writer": "scripts/ops/sync_swarm_and_architecture_memory.py & scripts/ingest_plan_to_cosmos.py",
            "readers": ["azureMcpServer", "scripts/ops/sync_swarm_and_architecture_memory.py"],
            "schema_contract": "Entra-only (disableLocalAuth=true); PK /project for plan_chunks,decisions,progress; PK /agentId for sessions",
            "status": "[NATIV-KERN]",
            "protection_rule": "Additive upserts only; never delete cloud containers/items.",
        },
        {
            "channel_id": "azure_foundry_iq_search",
            "kind": "cloud_store",
            "path_or_endpoint": "https://shadow-memory-search.search.windows.net/indexes/shadow-plan",
            "writer": "scripts/ops/sync_swarm_and_architecture_memory.py",
            "readers": ["azureMcpServer", "swarm agents"],
            "schema_contract": "id,chunkId,title,source,content,contentHash,contentVector(1536-d HNSW cosine via shadow1-resource.cognitiveservices.azure.com)",
            "status": "[NATIV-KERN]",
            "protection_rule": "Free SKU 50 MB quota (2.45 MB used); batch <=100/request without truncation.",
        },
        {
            "channel_id": "gcp_bigquery_context_graph",
            "kind": "cloud_store",
            "path_or_endpoint": "bigquery://project-6edb9a2f-24f9-4dec-a8c.shadow_asi_arch",
            "writer": "cloud_platform/multi_layer_bigquery_cosmos_sync.py",
            "readers": [
                "scripts/reports/check_bq_consumer_readback.py",
                "scripts/reports/check_bq_export_subset.py",
                "edge_memory/kuzu_cpg_engine.py",
            ],
            "schema_contract": "373,740 graph rows + 6 AI Graph TVFs + offline BQ vector seed manifest (E1_OFFLINE_BQ_PRIOR)",
            "status": "[NATIV-KERN]",
            "protection_rule": "Offline prior only; never promoted to E2 without 2-witness proof.",
        },
    ]


def _build_blast_radius_view(
    py_modules: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Precompute blast radius for high-impact modules, IPC contracts, and protection anchors."""
    reverse_py: dict[str, set[str]] = {}
    for mod in py_modules:
        src = mod["path"]
        for imp in mod.get("internal_imports", []):
            reverse_py.setdefault(imp, set()).add(src)

    def _py_callers_for(module_stem: str) -> list[str]:
        matched: set[str] = set()
        for imp_key, callers in reverse_py.items():
            if imp_key == module_stem or imp_key.endswith(f".{module_stem}") or module_stem in imp_key:
                matched.update(callers)
        return sorted(matched)[:8]

    return [
        {
            "target": "rust_controller/src/lib.rs",
            "layer": "rust_controller",
            "direct_callers": ["rust_controller/src/main.rs", "rust_controller/tests/*", "scripts/release/gitops_guard.py"],
            "downstream_consumers": ["shadow-rust-controller binary", "F-27 protection check"],
            "protected_invariants": ["bound_local_crates_count() == 28", "pub mod monitor;"],
            "acceptance_tests": ["scripts/release/gitops_guard.py check-protection", "tests/test_gitops_guard.py"],
            "status": "[NATIV-KERN]",
        },
        {
            "target": "rust_controller/src/main.rs",
            "layer": "rust_controller",
            "direct_callers": ["systemd shadow-control.service", "CLI subcommands (daemon, audit, sync)"],
            "downstream_consumers": ["Gate A-D E1/E2/E3 verdicts", "live_validation_queue", "UCB1/4D MAP-Elites"],
            "protected_invariants": [
                "verify_causal_witness_match grounded-only",
                "FrameworkValidationEvidence non-default",
                "UNPROVEN != FALSIFIED",
            ],
            "acceptance_tests": ["rust_controller/tests/pkg30_gate_unblock_and_zero_json_bus.rs"],
            "status": "[NATIV-KERN]",
        },
        {
            "target": "rust_controller/src/parallax_fork.rs",
            "layer": "rust_controller",
            "direct_callers": ["rust_controller/src/main.rs", "rust_controller/src/vm_execution_bridge.rs"],
            "downstream_consumers": ["PARALLAX :9002/:9005 gRPC SimulateTransaction", "E2/E3 replay verdicts"],
            "protected_invariants": [
                "Recursive TypeTag/StructTag BCS encoding",
                "Argument::Result & NestedResult encoding",
                "strip_hooks_only before BCS",
                "Patched-negative control <= $0",
            ],
            "acceptance_tests": ["rust_controller/tests/pkg33_parallax_bcs_and_prover_bridge.rs"],
            "status": "[NATIV-KERN]",
        },
        {
            "target": "rust_controller/src/vm_execution_bridge.rs",
            "layer": "rust_controller",
            "direct_callers": ["rust_controller/src/main.rs", "rust_controller/src/prover_smt.rs"],
            "downstream_consumers": ["movy", "sui-prover", "revela", "skry", "move-scanner", "knowdit", "PARALLAX"],
            "protected_invariants": [
                "Zero-Belobog (no -f on active runs)",
                "SHADOW_{DATA,UPSTREAM,BIN,IPC}_ROOT env resolution",
                "Non-tautological sui-prover companion specs",
            ],
            "acceptance_tests": ["rust_controller/tests/pkg33_parallax_bcs_and_prover_bridge.rs"],
            "status": "[NATIV-KERN]",
        },
        {
            "target": "rust_controller/src/storage_router.rs",
            "layer": "rust_controller",
            "direct_callers": ["rust_controller/src/main.rs (66 refs)"],
            "downstream_consumers": [f"/{'/'.join(('dev', 'shm', 'shadow_ipc'))}/shadow_ipc_bus.sqlite3", "Kuzu/Sophia/Neo4j sync"],
            "protected_invariants": [
                "non_vacuous_verified = 1",
                "patched_control = 'ZERO_LOSS_PASS'",
                "UNPROVEN != FALSIFIED",
                "0 new Cargo crates (--offline --locked)",
            ],
            "acceptance_tests": ["rust_controller/tests/pkg30_gate_unblock_and_zero_json_bus.rs"],
            "status": "[NATIV-KERN]",
        },
        {
            "target": "external_frameworks/movy/crates/movy-static-analysis/src/sui/common.rs",
            "layer": "movy",
            "direct_callers": ["movy sui static-analysis", "rust_controller/src/vm_execution_bridge.rs"],
            "downstream_consumers": ["8 static-analysis detectors", "move-model/src/model.rs:1706"],
            "protected_invariants": ["Transitive immediate_dependencies closure", "No panic on incomplete closure"],
            "acceptance_tests": ["rust_controller/tests/pkg33_parallax_bcs_and_prover_bridge.rs"],
            "status": "[NATIV-KERN]",
        },
        {
            "target": "edge_memory/kuzu_cpg_engine.py",
            "layer": "python_edge_memory",
            "direct_callers": _py_callers_for("kuzu_cpg_engine") or ["scripts/shadow_movy_l0_l9_engine.py"],
            "downstream_consumers": ["movy_engine/kuzu_cpg.db", f"/{'/'.join(('dev', 'shm', 'shadow_ipc'))}/kuzu_cpg_projection.arrow", "Prometheus :9101"],
            "protected_invariants": ["F-28 0 DB resets", "Close KuzuL2Graph BEFORE opening KuzuCpgEngine", "5 semantic edge types"],
            "acceptance_tests": ["tests/test_pkg31_multigraph_arrow_and_cpg_links.py"],
            "status": "[NATIV-KERN]",
        },
        {
            "target": "src/sui_audit_workflow/nonlinear_graph_engine.py",
            "layer": "python_core_workflow",
            "direct_callers": _py_callers_for("nonlinear_graph_engine") or ["scripts/shadow_movy_l0_l9_engine.py"],
            "downstream_consumers": [f"/{'/'.join(('dev', 'shm', 'shadow_ipc'))}/leontief_atlas_priors.arrow", "rust_controller/src/mission_filter.rs"],
            "protected_invariants": [
                "A[target, source] orientation",
                "5 numerical Leontief guards (rho<1-1e-10, kappa<=1e12, res<=1e-9)",
                "Nonnegative diagonal-free THF projection",
                "Zero Neuraxon",
            ],
            "acceptance_tests": ["tests/test_pkg30_pkg32_live_leontief_atlas_and_antifp.py"],
            "status": "[NATIV-KERN]",
        },
        {
            "target": "research/quality_atlas/effort_leontief.py",
            "layer": "research_pilot",
            "direct_callers": _py_callers_for("effort_leontief") or ["research/atlas_batch_pilot/batch.py"],
            "downstream_consumers": ["src/sui_audit_workflow/nonlinear_graph_engine.py", "leontief_atlas_priors.arrow"],
            "protected_invariants": ["doc_package_key != move_package_digest", "Fixed-Share Hedge w>=0.05", "30-run OOS gate"],
            "acceptance_tests": ["research/quality_atlas/test_effort_leontief.py", "tests/test_pkg30_pkg32_live_leontief_atlas_and_antifp.py"],
            "status": "[PILOT]",
        },
        {
            "target": "scripts/shadow_movy_l0_l9_engine.py",
            "layer": "active_scripts",
            "direct_callers": ["systemd shadow-cognition", "scripts/movy_dual_solver_sync_orchestrator.py"],
            "downstream_consumers": ["shadow_ipc_bus.sqlite3", "kuzu_cpg_projection.arrow", "leontief_atlas_priors.arrow"],
            "protected_invariants": ["Single-writer Kuzu lock ordering (close L2 before CPG)", "UNPROVEN != FALSIFIED"],
            "acceptance_tests": ["tests/test_pkg31_multigraph_arrow_and_cpg_links.py"],
            "status": "[NATIV-KERN]",
        },
        {
            "target": "scripts/release/gitops_guard.py",
            "layer": "active_scripts",
            "direct_callers": ["Pre-commit / release checks", "tests/test_gitops_guard.py", "tests/test_worktree_ast_4tables_query.py"],
            "downstream_consumers": ["Git staged index gate", "Desktop->VM SHA-256 sync manifest"],
            "protected_invariants": [
                "F-27 28 bound crates + pub mod monitor;",
                "Block .db/.sqlite3/.sqlite3-wal/.sqlite3-shm/.arrow/.pem/.key staging",
                "Zero secret leaks",
            ],
            "acceptance_tests": ["tests/test_gitops_guard.py", "tests/test_worktree_ast_4tables_query.py"],
            "status": "[NATIV-KERN]",
        },
        {
            "target": "scripts/ops/sync_swarm_and_architecture_memory.py",
            "layer": "active_scripts",
            "direct_callers": [".agents/hooks.json", "Abt. 5 Cloud Sync CLI"],
            "downstream_consumers": ["shadow-memory-cosmos (agent-memory)", "shadow-memory-search (shadow-plan)", "docs/wiki/00-SHADOW-Architecture-and-Swarm-Wiki.md"],
            "protected_invariants": [
                "Cosmos sessions PK=/agentId vs plan_chunks/decisions/progress PK=/project",
                "Batch AI Search uploads <=100/call with 1536-d contentVector",
                "Use shadow1-resource.cognitiveservices.azure.com",
            ],
            "acceptance_tests": ["tests/test_worktree_ast_4tables_query.py"],
            "status": "[NATIV-KERN]",
        },
        {
            "target": f"/{'/'.join(('dev', 'shm', 'shadow_ipc'))}/shadow_ipc_bus.sqlite3",
            "layer": "ipc_sqlite_wal",
            "direct_callers": ["rust_controller/src/storage_router.rs", "scripts/shadow_movy_l0_l9_engine.py"],
            "downstream_consumers": ["rust_controller/src/main.rs", "scripts/monitoring/shadow_prometheus_exporter.py"],
            "protected_invariants": ["non_vacuous_verified=1", "secondary_family IS NOT NULL", "patched_control='ZERO_LOSS_PASS'"],
            "acceptance_tests": ["rust_controller/tests/pkg30_gate_unblock_and_zero_json_bus.rs"],
            "status": "[NATIV-KERN]",
        },
    ]


def _source_revision(repo_root: Path, output_path: Path) -> dict[str, Any]:
    git = ["git", "-C", str(repo_root)]
    paths = ["."]
    for generated in (repo_root / OUT_JSON.relative_to(REPO_ROOT), output_path):
        relative = generated.resolve().relative_to(repo_root.resolve()) if generated.resolve().is_relative_to(repo_root.resolve()) else None
        if relative is not None:
            paths.append(":(exclude,literal)" + relative.as_posix())
    try:
        commit = subprocess.check_output([*git, "rev-parse", "--verify", "HEAD"], stderr=subprocess.DEVNULL)
        status = subprocess.check_output(
            [*git, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--", *paths],
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.CalledProcessError):
        return {"commit": None, "worktree_dirty": None}
    return {"commit": commit.decode("ascii").strip(), "worktree_dirty": bool(status)}


def _scan_worktrees_metadata(repo_root: Path) -> list[dict[str, Any]]:
    """Collect 3-worktree metadata (Shadow1, Shadow1-PKG28C-Uebergabe, Shadow1-main) via git worktree list."""
    target_names = ("Shadow1", "Shadow1-PKG28C-Uebergabe", "Shadow1-main")
    entries: list[dict[str, Any]] = []
    try:
        out = subprocess.check_output(
            ["git", "-C", str(repo_root), "worktree", "list", "--porcelain"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        )
        cur: dict[str, str] = {}
        for line in out.splitlines() + [""]:
            if not line.strip():
                if cur.get("worktree"):
                    wt_path = Path(cur["worktree"])
                    if wt_path.name in target_names:
                        entries.append(
                            {
                                "name": wt_path.name,
                                "path": wt_path.as_posix(),
                                "head": cur.get("HEAD", ""),
                                "branch": cur.get("branch", "detached"),
                            }
                        )
                cur = {}
            elif " " in line:
                k, v = line.split(" ", 1)
                cur[k] = v.strip()
    except (subprocess.SubprocessError, OSError):
        pass
    return entries


def _scan_knowdit_and_cvl_and_schemas_and_configs(
    repo_root: Path,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Scan external_frameworks/{knowdit,cvl-move-proto}, schemas/*, and config/*.json."""
    extra_syms: list[dict[str, Any]] = []
    schemas_meta: list[dict[str, Any]] = []
    configs_meta: list[dict[str, Any]] = []

    knowdit_dir = repo_root / "external_frameworks" / "knowdit"
    if knowdit_dir.is_dir():
        for py_p in sorted(knowdit_dir.rglob("*.py")):
            if "__pycache__" in py_p.parts:
                continue
            info = scan_python_file(py_p, repo_root)
            for sym_name, sym_kind, lineno in info.pop("_all_symbols", []):
                extra_syms.append(
                    {
                        "sym": sym_name,
                        "kind": sym_kind,
                        "layer": "knowdit",
                        "crate_or_pkg": py_p.stem,
                        "path": info["path"],
                        "line": lineno,
                        "status": "[NATIV-KERN]",
                    }
                )

    cvl_dir = repo_root / "external_frameworks" / "cvl-move-proto"
    if cvl_dir.is_dir():
        for mv_p in sorted(cvl_dir.rglob("*.move")):
            rel = mv_p.relative_to(repo_root).as_posix()
            extra_syms.append(
                {
                    "sym": re.sub(r"[^a-zA-Z0-9_]", "_", mv_p.stem)[:100] or "cvl_spec",
                    "kind": "cvl_summary",
                    "layer": "cvl_move_proto",
                    "crate_or_pkg": "cvl-move-proto",
                    "path": rel,
                    "line": 1,
                    "status": "[PILOT]",
                }
            )

    schemas_dir = repo_root / "schemas"
    if schemas_dir.is_dir():
        for sp in sorted(schemas_dir.iterdir()):
            if not sp.is_file():
                continue
            rel = sp.relative_to(repo_root).as_posix()
            schemas_meta.append({"name": sp.name, "path": rel, "bytes": sp.stat().st_size})
            extra_syms.append(
                {
                    "sym": re.sub(r"[^a-zA-Z0-9_]", "_", sp.stem)[:100] or "schema",
                    "kind": "schema",
                    "layer": "schemas",
                    "crate_or_pkg": "schemas",
                    "path": rel,
                    "line": 1,
                    "status": "[NATIV-KERN]",
                }
            )

    config_dir = repo_root / "config"
    if config_dir.is_dir():
        for cp in sorted(config_dir.glob("*.json")):
            rel = cp.relative_to(repo_root).as_posix()
            configs_meta.append({"name": cp.name, "path": rel, "bytes": cp.stat().st_size})
            extra_syms.append(
                {
                    "sym": re.sub(r"[^a-zA-Z0-9_]", "_", cp.stem)[:100] or "config",
                    "kind": "config_json",
                    "layer": "config",
                    "crate_or_pkg": "config",
                    "path": rel,
                    "line": 1,
                    "status": "[NATIV-KERN]",
                }
            )

    return extra_syms, schemas_meta, configs_meta


def export_codex_and_full_symbol_catalogs(
    repo_root: Path,
    commit_hex: str,
    symbols_catalog: list[dict[str, Any]],
    schemas_meta: list[dict[str, Any]],
    configs_meta: list[dict[str, Any]],
    worktrees_meta: list[dict[str, Any]],
    full_out_path: Path = OUT_FULL_SYMBOLS_JSON,
    codex_out_path: Path | None = CODEX_SYMBOLS_CATALOG_JSON,
) -> dict[str, int]:
    """Export shadow1_code_lookup-compatible symbol catalog + full_shadow1_symbols_and_schemas.json."""
    sha_cache: dict[str, str] = {}
    codex_symbols: list[dict[str, Any]] = []
    seen: set[tuple[str, str, int]] = set()

    for entry in symbols_catalog:
        sym = str(entry.get("sym") or "").strip()
        if not SYMBOL_NAME_RE.fullmatch(sym):
            continue
        module = str(entry.get("crate_or_pkg") or entry.get("layer") or "shadow1").strip()[:80]
        rel_path = str(entry.get("path") or "").strip()
        line_no = int(entry.get("line") or 1)
        dedup_key = (sym, rel_path, line_no)
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        if rel_path not in sha_cache:
            fp = repo_root / rel_path
            if fp.is_file():
                sha_cache[rel_path] = hashlib.sha256(fp.read_bytes()).hexdigest()
            else:
                sha_cache[rel_path] = ""

        codex_symbols.append(
            {
                "kind": "code",
                "symbol_kind": str(entry.get("kind") or "fn"),
                "symbol": sym,
                "module": module or "shadow1",
                "line": line_no,
                "title": f"{module} {sym}".strip()[:160],
                "path": rel_path,
                "commit": commit_hex,
                "sha256": sha_cache[rel_path],
                "content_indexed": False,
            }
        )

    codex_payload = {"commit": commit_hex, "symbols": codex_symbols}
    if codex_out_path is not None:
        codex_out_path.parent.mkdir(parents=True, exist_ok=True)
        codex_out_path.write_text(json.dumps(codex_payload, ensure_ascii=False) + "\n", encoding="utf-8")

    full_payload = {
        "commit": commit_hex,
        "total_symbols": len(codex_symbols),
        "schemas": schemas_meta,
        "configs": configs_meta,
        "worktrees": worktrees_meta,
        "symbols": codex_symbols,
    }
    full_out_path.parent.mkdir(parents=True, exist_ok=True)
    full_out_path.write_text(json.dumps(full_payload, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"codex_symbols_exported": len(codex_symbols), "schemas_exported": len(schemas_meta)}


def build_index(
    repo_root: Path = REPO_ROOT,
    output_path: Path = OUT_JSON,
    *,
    export_codex: bool = True,
) -> dict[str, Any]:
    bound_dirs = _bound_crate_dirs(repo_root)
    symbols_catalog: list[dict[str, Any]] = []

    # 1. Rust Controller (28 modules)
    rust_controller_modules: list[dict[str, Any]] = []
    rc_src = repo_root / "rust_controller" / "src"
    if rc_src.is_dir():
        for p in sorted(rc_src.glob("*.rs")):
            info = scan_rust_file(p, repo_root)
            info["status"] = "[NATIV-KERN]"
            rust_controller_modules.append(info)
            rel = info["path"]
            text = p.read_text(encoding="utf-8", errors="replace")
            for m in RUST_FN_RE.finditer(text):
                line_txt = text[m.start() : text.find("\n", m.start())]
                kind = "pub_fn" if line_txt.lstrip().startswith("pub") else "fn"
                symbols_catalog.append(
                    {
                        "sym": m.group(1),
                        "kind": kind,
                        "layer": "rust_controller",
                        "crate_or_pkg": Path(rel).stem,
                        "path": rel,
                        "line": _line_number_at(text, m.start()),
                        "status": "[NATIV-KERN]",
                    }
                )
            for m in RUST_STRUCT_RE.finditer(text):
                line_txt = text[m.start() : text.find("\n", m.start())].lstrip()
                if "enum " in line_txt:
                    skind = "enum"
                elif "trait " in line_txt:
                    skind = "trait"
                else:
                    skind = "struct"
                symbols_catalog.append(
                    {
                        "sym": m.group(1),
                        "kind": skind,
                        "layer": "rust_controller",
                        "crate_or_pkg": Path(rel).stem,
                        "path": rel,
                        "line": _line_number_at(text, m.start()),
                        "status": "[NATIV-KERN]",
                    }
                )

    # 2. Local Rust crates (36 Cargo.toml across crates, crates_movy_adapted, adapters, agents)
    local_crates, local_crate_syms = scan_cargo_crates(
        ["crates", "crates_movy_adapted", "adapters", "agents"],
        layer="local_crate",
        repo_root=repo_root,
        bound_dirs=bound_dirs,
        include_virtual_workspace=True,
    )
    symbols_catalog.extend(local_crate_syms)

    # 3. Movy v0.0.4 crates (10 crates, 488 pub fns)
    movy_crates, movy_syms = scan_cargo_crates(
        ["external_frameworks/movy/crates"],
        layer="movy",
        repo_root=repo_root,
    )
    symbols_catalog.extend(movy_syms)

    # 4. Sui Prover crates (5 crates, 1,495 pub fns) + Move Spec Packages & Skills
    sui_prover_crates, sui_prover_syms = scan_cargo_crates(
        ["external_frameworks/sui-prover/crates"],
        layer="sui_prover",
        repo_root=repo_root,
    )
    symbols_catalog.extend(sui_prover_syms)
    for spec_rel in (
        "external_frameworks/sui-prover/packages/prover/Move.toml",
        "external_frameworks/sui-prover/packages/sui-prover/Move.toml",
        "external_frameworks/sui-prover/packages/sui-specs/Move.toml",
        "external_frameworks/sui-prover/prover-core-libs/specs/move-stdlib/Move.toml",
        "external_frameworks/sui-prover/skills/sui-prover/SKILL.md",
    ):
        sp = repo_root / spec_rel
        if sp.is_file():
            symbols_catalog.append(
                {
                    "sym": sp.parent.name,
                    "kind": "move_spec_pkg" if sp.name == "Move.toml" else "skill_doc",
                    "layer": "sui_prover",
                    "crate_or_pkg": "sui-prover",
                    "path": spec_rel,
                    "line": 1,
                    "status": "[NATIV-KERN]",
                }
            )

    # 5. Python core workflow (`src/sui_audit_workflow`, 25 modules)
    py_core: list[dict[str, Any]] = []
    for p in sorted((repo_root / "src" / "sui_audit_workflow").rglob("*.py")):
        if "__pycache__" in p.parts:
            continue
        info = scan_python_file(p, repo_root)
        all_syms = info.pop("_all_symbols", [])
        status = "[? STUB]" if info["path"] in STUB_WORKFLOW_MODULES else "[NATIV-KERN]"
        info["status"] = status
        py_core.append(info)
        for sym_name, sym_kind, lineno in all_syms:
            symbols_catalog.append(
                {
                    "sym": sym_name,
                    "kind": sym_kind,
                    "layer": "python_core_workflow",
                    "crate_or_pkg": Path(info["path"]).stem,
                    "path": info["path"],
                    "line": lineno,
                    "status": status,
                }
            )

    # 6. Python edge memory (`edge_memory`, 11 .py + move_rules.metta)
    py_edge_memory: list[dict[str, Any]] = []
    for p in sorted((repo_root / "edge_memory").rglob("*.py")):
        if "__pycache__" in p.parts:
            continue
        info = scan_python_file(p, repo_root)
        all_syms = info.pop("_all_symbols", [])
        status = "[PILOT]" if info["path"] in PILOT_EDGE_MEMORY_FILES else "[NATIV-KERN]"
        info["status"] = status
        py_edge_memory.append(info)
        for sym_name, sym_kind, lineno in all_syms:
            symbols_catalog.append(
                {
                    "sym": sym_name,
                    "kind": sym_kind,
                    "layer": "python_edge_memory",
                    "crate_or_pkg": Path(info["path"]).stem,
                    "path": info["path"],
                    "line": lineno,
                    "status": status,
                }
            )
    metta_path = repo_root / "edge_memory" / "move_rules.metta"
    if metta_path.is_file():
        symbols_catalog.append(
            {
                "sym": "move_rules",
                "kind": "metta_rules",
                "layer": "python_edge_memory",
                "crate_or_pkg": "puma_symbolic_engine",
                "path": "edge_memory/move_rules.metta",
                "line": 1,
                "status": "[NATIV-KERN]",
            }
        )

    # 7. ALL 4 `research/*` pilot folders (plus backward-compatible `python_quality_atlas`)
    py_research_pilots, research_syms = scan_research_pilots(repo_root)
    symbols_catalog.extend(research_syms)
    py_atlas = [m for m in py_research_pilots if m.get("pilot_dir") == "research/quality_atlas"]

    # 8. Active vs unreferenced scripts (explicitly fixing `scripts/reports/*` classification & skipping archives!)
    all_scripts = [
        p
        for p in sorted((repo_root / "scripts").rglob("*.py"))
        if "__pycache__" not in p.parts and not (set(p.parts) & ARCHIVED_SCRIPT_DIRS)
    ]
    reference_corpus = ""
    for ref_file in [
        repo_root / "docs" / "coordination.json",
        repo_root / "AGENTS.md",
        repo_root / "GEMINI.md",
        *list((repo_root / "rust_controller" / "src").glob("*.rs")),
        *list((repo_root / "tests").glob("*.py")),
    ]:
        if ref_file.is_file():
            reference_corpus += "\n" + ref_file.read_text(encoding="utf-8", errors="ignore")

    active_scripts: list[dict[str, Any]] = []
    auxiliary_scripts: list[str] = []
    active_dir_markers = ("ops/", "release/", "monitoring/", "indexing/", "reports/")
    for sp in all_scripts:
        info = scan_python_file(sp, repo_root)
        all_syms = info.pop("_all_symbols", [])
        rel_path = info["path"]
        is_active = (
            rel_path in REQUIRED_ACTIVE_REPORT_SCRIPTS
            or any(marker in rel_path for marker in active_dir_markers)
            or sp.name in reference_corpus
            or sp.stem in reference_corpus
        )
        if is_active:
            info["status"] = "[NATIV-KERN]"
            active_scripts.append(info)
            for sym_name, sym_kind, lineno in all_syms:
                symbols_catalog.append(
                    {
                        "sym": sym_name,
                        "kind": sym_kind,
                        "layer": "active_scripts",
                        "crate_or_pkg": Path(rel_path).stem,
                        "path": rel_path,
                        "line": lineno,
                        "status": "[NATIV-KERN]",
                    }
                )
        else:
            auxiliary_scripts.append(rel_path)

    # 9. Knowdit, cvl-move-proto, schemas/*, config/*.json, worktrees & live PARALLAX fork summary
    extra_syms, schemas_meta, configs_meta = _scan_knowdit_and_cvl_and_schemas_and_configs(repo_root)
    symbols_catalog.extend(extra_syms)
    worktrees_meta = _scan_worktrees_metadata(repo_root)

    reg_path = repo_root / "data" / "knowledge" / "sui_mainnet_live_registry.json"
    protocols_summary: dict[str, Any] = {"package_count": 0, "shared_object_count": 0, "sample_keys": []}
    if reg_path.is_file():
        reg = json.loads(reg_path.read_text(encoding="utf-8"))
        pkgs = reg.get("packages", {})
        objs = reg.get("shared_objects", reg.get("objects", {}))
        protocols_summary = {
            "registry_path": "data/knowledge/sui_mainnet_live_registry.json",
            "package_count": len(pkgs) if isinstance(pkgs, (dict, list)) else 0,
            "shared_object_count": len(objs) if isinstance(objs, (dict, list)) else 0,
            "sample_keys": sorted(list(pkgs.keys()))[:45] if isinstance(pkgs, dict) else [],
        }

    # 10. Assemble 4 deterministic query tables
    all_py_for_edges = py_core + py_edge_memory + py_research_pilots + active_scripts
    call_edges = _build_canonical_call_edges(all_py_for_edges)
    dataflow_and_schemas = _build_dataflow_and_schemas()
    blast_radius_view = _build_blast_radius_view(all_py_for_edges)

    movy_pub_fn_count = sum(c.get("pub_fn_count", 0) for c in movy_crates)
    sui_prover_pub_fn_count = sum(c.get("pub_fn_count", 0) for c in sui_prover_crates)
    research_dirs = sorted({m["pilot_dir"] for m in py_research_pilots})

    payload: dict[str, Any] = {
        "schema_version": "2026-11-24-4tables",
        "source_revision": _source_revision(repo_root, output_path),
        "purpose": "Deterministic 4-Table Worktree AST, Crate, Module, Dataflow & Blast-Radius Index — query via --query <term>",
        "counts": {
            "rust_controller_src_modules": len(rust_controller_modules),
            "bound_local_crates": len(local_crates),
            "bound_in_rust_controller_crates": sum(1 for c in local_crates if c.get("bound_in_rust_controller")),
            "movy_workspace_crates": len(movy_crates),
            "movy_pub_fns": movy_pub_fn_count,
            "sui_prover_workspace_crates": len(sui_prover_crates),
            "sui_prover_pub_fns": sui_prover_pub_fn_count,
            "python_sui_audit_workflow_modules": len(py_core),
            "python_edge_memory_modules": len(py_edge_memory),
            "python_quality_atlas_modules": len(py_atlas),
            "python_research_pilot_dirs": len(research_dirs),
            "python_research_pilot_modules": len(py_research_pilots),
            "active_referenced_scripts": len(active_scripts),
            "unreferenced_auxiliary_scripts_do_not_extend": len(auxiliary_scripts),
            "symbols_catalog_entries": len(symbols_catalog),
            "call_edges_entries": len(call_edges),
            "dataflow_and_schemas_entries": len(dataflow_and_schemas),
            "blast_radius_view_entries": len(blast_radius_view),
        },
        "protocols_and_live_fork": protocols_summary
        | {
            "parallax_forks": {
                "port_9002": {
                    "role": "unpatched_mainnet_fork",
                    "checkpoint": 341905794,
                    "transport": "HTTP/2 Tonic gRPC sui.rpc.v2 (GetObject BCS + SimulateTransaction BCS)",
                },
                "port_9006": {
                    "role": "patched_control_fork",
                    "checkpoint": 341905794,
                    "transport": "HTTP/2 Tonic gRPC sui.rpc.v2 (Patched-Negative Control)",
                },
                "port_9005": {
                    "role": "free_deconflicted",
                    "status": "FREE",
                },
            }
        },
        # 4 deterministic query tables (PKG-37/38)
        "symbols_catalog": symbols_catalog,
        "call_edges": call_edges,
        "dataflow_and_schemas": dataflow_and_schemas,
        "blast_radius_view": blast_radius_view,
        # Backward-compatible summary arrays
        "rust_controller_modules": rust_controller_modules,
        "bound_local_crates": local_crates,
        "movy_crates": movy_crates,
        "sui_prover_crates": sui_prover_crates,
        "python_core_workflow": py_core,
        "python_edge_memory": py_edge_memory,
        "python_quality_atlas": py_atlas,
        "python_research_pilots": py_research_pilots,
        "active_scripts": active_scripts,
        "unreferenced_auxiliary_scripts_quarantine_candidates": auxiliary_scripts,
        "schemas": schemas_meta,
        "configs": configs_meta,
        "worktrees": worktrees_meta,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(payload, separators=(",", ":"), ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    rev_commit = payload["source_revision"].get("commit") or "unknown"
    if output_path.resolve() == OUT_JSON.resolve():
        export_stats = export_codex_and_full_symbol_catalogs(
            repo_root=repo_root,
            commit_hex=rev_commit,
            symbols_catalog=symbols_catalog,
            schemas_meta=schemas_meta,
            configs_meta=configs_meta,
            worktrees_meta=worktrees_meta,
            codex_out_path=CODEX_SYMBOLS_CATALOG_JSON if export_codex else None,
        )
        payload["counts"].update(export_stats)
    return payload["counts"]


_QUERY_INDEX_CACHE: dict[
    Path,
    tuple[tuple[int, int], dict[str, list[tuple[str, str, str, dict[str, Any]]]]],
] = {}


def _compile_query_tables(data: dict[str, Any]) -> dict[str, list[tuple[str, str, str, dict[str, Any]]]]:
    """Precompute lowercase search tuples for all 4 tables for sub-millisecond queries."""
    sym_rows: list[tuple[str, str, str, dict[str, Any]]] = []
    for r in data.get("symbols_catalog", ()):
        p = r.get("sym", "").lower()
        s = f"{r.get('crate_or_pkg', '')} {r.get('path', '')} {r.get('layer', '')} {r.get('status', '')}".lower()
        sym_rows.append((p, s, f"{p} {s}", r))

    edge_rows: list[tuple[str, str, str, dict[str, Any]]] = []
    for r in data.get("call_edges", ()):
        p = f"{r.get('caller', '')} {r.get('callee', '')}".lower()
        s = f"{r.get('id', '')} {r.get('mechanism', '')} {r.get('edge_type', '')} {r.get('status', '')} {r.get('notes', '')}".lower()
        edge_rows.append((p, s, f"{p} {s}", r))

    df_rows: list[tuple[str, str, str, dict[str, Any]]] = []
    for r in data.get("dataflow_and_schemas", ()):
        p = f"{r.get('channel_id', '')} {r.get('path_or_endpoint', '')}".lower()
        readers = " ".join(r.get("readers", ()))
        s = f"{r.get('writer', '')} {readers} {r.get('schema_contract', '')} {r.get('status', '')}".lower()
        df_rows.append((p, s, f"{p} {s}", r))

    br_rows: list[tuple[str, str, str, dict[str, Any]]] = []
    for r in data.get("blast_radius_view", ()):
        p = r.get("target", "").lower()
        sec = " ".join(
            r.get("direct_callers", [])
            + r.get("downstream_consumers", [])
            + r.get("protected_invariants", [])
            + r.get("acceptance_tests", [])
        )
        s = f"{r.get('layer', '')} {sec}".lower()
        br_rows.append((p, s, f"{p} {s}", r))

    return {
        "symbols_catalog": sym_rows,
        "call_edges": edge_rows,
        "dataflow_and_schemas": df_rows,
        "blast_radius_view": br_rows,
    }


def _load_compiled_query_tables(index_path: Path) -> dict[str, list[tuple[str, str, str, dict[str, Any]]]]:
    """Load and cache precompiled query tables, invalidating automatically on (mtime_ns, size) change."""
    resolved = index_path.resolve()
    st = resolved.stat()
    sig = (st.st_mtime_ns, st.st_size)
    cached = _QUERY_INDEX_CACHE.get(resolved)
    if cached is not None and cached[0] == sig:
        return cached[1]
    data = json.loads(resolved.read_bytes())
    compiled = _compile_query_tables(data)
    _QUERY_INDEX_CACHE[resolved] = (sig, compiled)
    return compiled


if OUT_JSON.is_file():
    try:
        _load_compiled_query_tables(OUT_JSON)
    except Exception:
        pass


def _score_precomputed(tokens: list[str], full: str, p_low: str, s_low: str) -> int:
    score = 1
    if full == p_low:
        score += 100
    elif full in p_low:
        score += 40
    for tok in tokens:
        if tok == p_low:
            score += 50
        elif tok in p_low:
            score += 15
        elif tok in s_low:
            score += 5
    return score


def _search_table(
    rows: list[tuple[str, str, str, dict[str, Any]]],
    tokens: list[str],
    full: str,
) -> list[tuple[int, dict[str, Any]]]:
    scored: list[tuple[int, dict[str, Any]]] = []
    if len(tokens) == 1:
        tok = tokens[0]
        for p_low, s_low, combined, row in rows:
            if tok in combined:
                scored.append((_score_precomputed(tokens, full, p_low, s_low), row))
    else:
        for p_low, s_low, combined, row in rows:
            if all(t in combined for t in tokens):
                scored.append((_score_precomputed(tokens, full, p_low, s_low), row))
    return scored


def query_index(
    term: str,
    index_path: Path = OUT_JSON,
    table: str = "all",
    limit_per_table: int = 4,
    preloaded_index: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Fast (< 50 ms cold, < 2 ms cached) deterministic query across the 4 AST/wiring tables."""
    t0 = time.perf_counter()
    tokens = [tok for tok in re.split(r"[\s/,:]+", term.strip().lower()) if tok]
    if not tokens:
        raise ValueError("query term must not be empty")
    full = " ".join(tokens)

    compiled = (
        _compile_query_tables(preloaded_index)
        if preloaded_index is not None
        else _load_compiled_query_tables(index_path)
    )

    selected_tables = TABLE_NAMES if table == "all" else (table,)
    results: dict[str, list[dict[str, Any]]] = {}

    if "symbols_catalog" in selected_tables:
        scored = _search_table(compiled["symbols_catalog"], tokens, full)
        scored.sort(key=lambda x: (-x[0], x[1].get("path", ""), x[1].get("line", 0)))
        results["symbols_catalog"] = [r for _, r in scored[:limit_per_table]]

    if "call_edges" in selected_tables:
        scored_e = _search_table(compiled["call_edges"], tokens, full)
        scored_e.sort(key=lambda x: (-x[0], x[1].get("id", "")))
        results["call_edges"] = [r for _, r in scored_e[:limit_per_table]]

    if "dataflow_and_schemas" in selected_tables:
        scored_d = _search_table(compiled["dataflow_and_schemas"], tokens, full)
        scored_d.sort(key=lambda x: (-x[0], x[1].get("channel_id", "")))
        results["dataflow_and_schemas"] = [r for _, r in scored_d[: min(limit_per_table, 3)]]

    if "blast_radius_view" in selected_tables:
        scored_b = _search_table(compiled["blast_radius_view"], tokens, full)
        scored_b.sort(key=lambda x: (-x[0], x[1].get("target", "")))
        results["blast_radius_view"] = [r for _, r in scored_b[: min(limit_per_table, 2)]]

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    total_hits = sum(len(v) for v in results.values())
    return {
        "query": term,
        "table": table,
        "elapsed_ms": elapsed_ms,
        "total_hits": total_hits,
        "results": results,
    }


def format_compact_query_output(res: dict[str, Any], max_chars: int = 1050) -> str:
    """Render compact, balanced output strictly bounded under 300 tokens."""
    lines: list[str] = [
        f"SHADOW-AST query={res['query']!r} hits={res['total_hits']} ({res['elapsed_ms']} ms)"
    ]
    tables = res["results"]

    syms = tables.get("symbols_catalog", [])[:3]
    if syms:
        lines.append("[symbols]")
        for s in syms:
            lines.append(f"  {s['status']} {s['sym']} ({s['kind']}) {s['path']}:{s['line']}")

    edges = tables.get("call_edges", [])[:2]
    if edges:
        lines.append("[call_edges]")
        for e in edges:
            lines.append(f"  {e['status']} {e['caller']} -> {e['callee']} ({e['edge_type']})")

    dfs = tables.get("dataflow_and_schemas", [])[:2]
    if dfs:
        lines.append("[dataflow]")
        for d in dfs:
            rdr = ",".join(d.get("readers", [])[:2])
            lines.append(f"  {d['status']} {d['channel_id']} {d['path_or_endpoint']} | W:{d['writer'][:30]} -> R:{rdr[:30]}")

    brs = tables.get("blast_radius_view", [])[:2]
    if brs:
        lines.append("[blast_radius]")
        for b in brs:
            inv = "; ".join(b.get("protected_invariants", [])[:2])
            lines.append(f"  {b['status']} {b['target']} | inv: {inv[:72]}")

    # Trim complete lines from the end only if needed, never mid-token.
    out_lines: list[str] = []
    used = 0
    for line in lines:
        add = len(line) + (1 if out_lines else 0)
        if used + add > max_chars:
            break
        out_lines.append(line)
        used += add
    return "\n".join(out_lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--query", type=str, default=None, help="Fast query across the 4 AST/wiring tables (< 50 ms)")
    parser.add_argument(
        "--table",
        choices=("all", *TABLE_NAMES),
        default="all",
        help="Restrict --query to a single table",
    )
    parser.add_argument("--limit", type=int, default=4, help="Max matches per table (default: 4)")
    parser.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON output for --query")
    parser.add_argument("--index", type=Path, default=OUT_JSON, help="Path to WORKTREE_AST_AND_WIRING_INDEX.json")
    parser.add_argument("--rebuild", action="store_true", help="Rebuild index before running --query")
    parser.add_argument(
        "--no-codex-export", action="store_true",
        help="Rebuild local index and full symbol catalog without writing the external Codex catalog",
    )
    args = parser.parse_args(argv)

    idx_path = args.index.resolve()
    if args.query is not None:
        if not args.query.strip():
            return 2
        if args.rebuild or not idx_path.is_file():
            build_index(output_path=idx_path, export_codex=not args.no_codex_export)
        res = query_index(args.query, index_path=idx_path, table=args.table, limit_per_table=args.limit)
        if args.as_json:
            print(json.dumps(res, indent=2, ensure_ascii=False))
        else:
            print(format_compact_query_output(res))
    else:
        summary = build_index(output_path=idx_path, export_codex=not args.no_codex_export)
        print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
