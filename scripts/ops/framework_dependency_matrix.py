#!/usr/bin/env python3
"""Declarative SHADOW framework dependency and dataflow matrix.

This module deliberately performs no framework execution, transactions, database
writes, or acceptance promotion.  It records source/binary *probe inputs* and
keeps declared wiring separate from executed/readback evidence.
"""
from __future__ import annotations

import argparse
import copy
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from typing import Any, Callable, Iterable

SCHEMA_VERSION = "pkg157.framework-dependency-matrix.v1"
REPO_ROOT = Path(__file__).resolve().parents[2]

# source_paths are evidence inputs, not claims that an upstream repository is
# vendored.  Runtime-only tools intentionally have an empty source_paths list.
FRAMEWORK_DECLARATIONS: tuple[dict[str, Any], ...] = (
    {
        "name": "sui",
        "kind": "runtime_cli",
        "binaries": ("sui",),
        "source_paths": (),
        "depends_on": (),
        "capabilities": ("move-build", "move-test", "local-fork"),
        "probe": {"args": ("--version",), "readiness_only": True},
    },
    {
        "name": "parallax",
        "kind": "fork_verifier",
        "binaries": ("sui-fork-real",),
        "source_paths": ("scripts/ops/verify_e2_ptb_on_parallax_9005.py",),
        "depends_on": ("sui",),
        "capabilities": ("local-rpc-9002", "e2-ptb-verify-9005", "patched-control-9006", "ptb-differential"),
        "probe": {"args": ("--help",), "readiness_only": True},
    },
    {
        "name": "movy",
        "kind": "rust_cli",
        "binaries": ("movy",),
        "source_paths": (
            "external_frameworks/movy",
            "external_frameworks/movy/crates/movy",
            "external_frameworks/movy/crates/movy-analysis",
            "external_frameworks/movy/crates/movy-aptos",
            "external_frameworks/movy/crates/movy-fork-tests",
            "external_frameworks/movy/crates/movy-fuzz",
            "external_frameworks/movy/crates/movy-replay",
            "external_frameworks/movy/crates/movy-static-analysis",
            "external_frameworks/movy/crates/movy-sui",
            "external_frameworks/movy/crates/movy-sui-stds",
            "external_frameworks/movy/crates/movy-types",
        ),
        "depends_on": ("sui", "parallax"),
        "capabilities": ("fuzz", "fuzz-one", "treetracer", "replay-seed", "ptb"),
        "probe": {"args": ("--help",), "readiness_only": True},
    },
    {
        "name": "movy_static_analysis",
        "kind": "rust_cli_role",
        "binaries": ("movy",),
        "source_paths": ("external_frameworks/movy", "scripts/ops/movy_repo_info_graph_adapter.py"),
        "depends_on": ("movy",),
        "capabilities": ("static-analysis", "export-repo-info", "call-graph", "type-graph"),
        "probe": {"args": ("analysis", "--help"), "readiness_only": True},
    },
    {
        "name": "movy_fuzz",
        "kind": "rust_cli_role",
        "binaries": ("movy",),
        "source_paths": ("external_frameworks/movy", "scripts/movy_dual_solver_sync_orchestrator.py"),
        "depends_on": ("movy", "parallax"),
        "capabilities": ("multi-worker-fuzz", "concolic", "seed-feedback"),
        "probe": {"args": ("sui", "fuzz", "--help"), "readiness_only": True},
    },
    {
        "name": "movy_adapters",
        "kind": "rust_adapter_crates",
        "binaries": (),
        "source_paths": (
            "crates_movy_adapted/movy_adapter_dof",
            "crates_movy_adapted/movy_adapter_flash",
            "crates_movy_adapted/movy_adapter_graph",
            "crates_movy_adapted/movy_adapter_oracles",
            "crates_movy_adapted/movy_adapter_orchestrator",
            "crates_movy_adapted/movy_adapter_sequence",
            "crates_movy_adapted/movy_adapter_smt",
        ),
        "depends_on": ("movy",),
        "capabilities": ("rust-controller-movy-glue", "smt-model-to-bcs", "w2-version-skew-wiring"),
        "probe": {"args": (), "readiness_only": True},
    },
    {
        "name": "revela",
        "kind": "decompiler",
        "binaries": ("revela",),
        # Real location: the Revela bridge lives in scripts/, not scripts/ops/
        # (PKG-159 evidence finding; scripts/ops/revela_*.py does not exist).
        "source_paths": ("scripts/revela_onchain_decompiler_bridge.py",),
        "depends_on": ("sui",),
        "capabilities": ("bytecode-decompile", "upgrades-to-edges"),
        "probe": {"args": ("--help",), "readiness_only": True},
    },
    {
        "name": "skry",
        "kind": "static_analyzer",
        "binaries": ("skry",),
        "source_paths": ("scripts/ops/run_full_system_audit_6graphs_leontief_11frameworks.py",),
        "depends_on": ("sui",),
        "capabilities": ("takes-cap", "writes-shared", "datalog-cpg"),
        "probe": {"args": ("--help",), "readiness_only": True},
    },
    {
        "name": "move-scanner",
        "kind": "static_analyzer",
        "binaries": ("move-scanner",),
        "source_paths": ("scripts/ops/run_full_system_audit_6graphs_leontief_11frameworks.py",),
        "depends_on": ("sui",),
        "capabilities": ("cfg", "dataflow", "call-graph", "detectors"),
        "probe": {"args": ("--help",), "readiness_only": True},
    },
    {
        "name": "knowdit",
        "kind": "python_graph_engine",
        "binaries": ("knowdit-parser",),
        "source_paths": ("scripts/knowdit_rex_ityfuzz_graph_engine.py",),
        "python_modules": ("scripts.knowdit_rex_ityfuzz_graph_engine",),
        "depends_on": ("sui",),
        "capabilities": ("repo-model", "defect-classes", "function-graph"),
        # Honest component statuses from the engine source (PKG-159):
        # ItyFuzz cannot parse Sui Move v6/v7 bytecode and no snapshot is
        # fabricated; ReX static Sophia/Cognee DB writes stay disabled
        # (read-only package graph analysis only).
        "component_status": {
            "ityfuzz": "UNSUPPORTED_MOVE_V6_V7_BYTECODE",
            "rex": "READ_ONLY_STATIC_DB_WRITE_DISABLED",
        },
        "probe": {"args": ("--help",), "readiness_only": True},
    },
    {
        "name": "boogie",
        "kind": "formal_backend",
        "binaries": ("boogie",),
        "source_paths": ("scripts/ops/run_sui_prover_verified_specs.py",),
        "depends_on": ("z3",),
        "capabilities": ("boogie-vc", "move-spec-backend"),
        "probe": {"args": ("/version",), "readiness_only": True},
    },
    {
        "name": "sui-prover",
        "kind": "formal_verifier",
        "binaries": ("sui-prover",),
        "source_paths": ("external_frameworks/sui-prover", "scripts/ops/run_sui_prover_verified_specs.py"),
        "depends_on": ("boogie", "z3"),
        "capabilities": ("move-2024-specs", "verified-specs", "counterexamples"),
        "probe": {"args": ("--version",), "readiness_only": True},
    },
    {
        "name": "certora-cvlm",
        "kind": "formal_verifier",
        "binaries": ("certoraSuiProver",),
        "source_paths": (
            "external_frameworks/cvl-move-proto/cvlm/Move.toml",
            "external_frameworks/cvl-move-proto/certora_sui_summaries/Move.toml",
            "scripts/cvlm_honest_wrapper.py",
        ),
        "depends_on": ("sui",),
        "capabilities": ("cvlm-rules", "move-spec-verification"),
        "probe": {"args": ("--version",), "readiness_only": True},
    },
    {
        "name": "z3",
        "kind": "smt_solver",
        "binaries": ("z3",),
        "source_paths": ("scripts/real_dual_solver_smt_racer.py",),
        "depends_on": (),
        "capabilities": ("qf-bv-256", "sat-witness"),
        "probe": {"args": ("--version",), "readiness_only": True},
    },
    {
        "name": "cvc5",
        "kind": "smt_solver",
        "binaries": ("cvc5",),
        "source_paths": ("scripts/real_dual_solver_smt_racer.py",),
        "depends_on": (),
        "capabilities": ("qf-bv-256", "independent-witness"),
        "probe": {"args": ("--version",), "readiness_only": True},
    },
    {
        "name": "bitwuzla",
        "kind": "smt_solver",
        "binaries": ("bitwuzla",),
        "source_paths": ("scripts/real_dual_solver_smt_racer.py",),
        "depends_on": (),
        "capabilities": ("qf-bv-256", "third-witness"),
        "probe": {"args": ("--version",), "readiness_only": True},
    },
    {
        "name": "rust_controller",
        "kind": "rust_service",
        "binaries": ("shadow-rust-controller",),
        "source_paths": ("rust_controller/src/main.rs",),
        "depends_on": ("movy", "sui-prover"),
        # Role corrected in PKG-159: the Rust controller runs the canonical
        # Discounted-UCB1 audit queue (scheduler_mmode.rs, gamma=0.95,
        # LeontiefSparseUcb1Queue with QueueGeneration/QueueReaderReceipt);
        # event-reset UCB ranking is the Python sui_audit_workflow role.
        "capabilities": ("validation-gate", "scheduler", "discounted-ucb1"),
        "probe": {"args": ("--help",), "readiness_only": True},
    },
    {
        "name": "python_feedback",
        "kind": "python_service",
        "binaries": (),
        "source_paths": ("scripts/ops/shadow_graph_feedback_loop.py",),
        "python_modules": ("scripts.ops.shadow_graph_feedback_loop",),
        "depends_on": ("movy", "revela", "skry", "move-scanner", "sui-prover"),
        "capabilities": ("normalized-execution-result", "reader-receipts", "next-combination"),
        "probe": {"args": (), "readiness_only": True},
    },
    {
        "name": "ladybug",
        "kind": "graph_store",
        "binaries": (),
        "source_paths": ("edge_memory/ladybug_graph_engine.py",),
        "python_modules": ("ladybug",),
        "depends_on": ("python_feedback",),
        "capabilities": ("cpg", "dual-graph", "w1-w10-arrow"),
        "probe": {"args": (), "readiness_only": True},
    },
    {
        "name": "leontief_ucb",
        "kind": "math_feedback",
        "binaries": (),
        "source_paths": ("src/sui_audit_workflow/unified_math_prob_core.py",),
        "python_modules": ("src.sui_audit_workflow.unified_math_prob_core",),
        "depends_on": ("ladybug", "python_feedback"),
        # Role corrected in PKG-159: event-reset UCB ranking is implemented in
        # Python (scheduler.py rank_targets_with_leontief_and_event_reset_ucb;
        # unified_math_prob_core event_reset_ucb mode); the discounted UCB1
        # audit queue is the Rust scheduler_mmode.rs role.
        "capabilities": ("sparse-leontief", "adjoint", "event-reset-ucb"),
        "probe": {"args": (), "readiness_only": True},
    },
    {
        "name": "jetson_edge",
        "kind": "edge_node_worker",
        "binaries": (),
        # Real Jetson wiring lives in scripts/ops plus the cloud_platform
        # bridge (PKG-159 evidence finding "Jetson scripts/ops").
        "source_paths": (
            "scripts/ops/run_jetson_cuda_leontief_worker.py",
            "scripts/ops/run_jetson_29k_cpg_warp_leontief.py",
            "scripts/ops/sync_jetson_leontief_cross_node.py",
            "cloud_platform/jetson_and_vm_edge_bridge.py",
        ),
        "depends_on": ("leontief_ucb",),
        "capabilities": ("cross-node-leontief-priors", "staged-artifact-hash-validation", "writer-locked-blend"),
        "probe": {"args": (), "readiness_only": True},
    },
)
FRAMEWORKS = FRAMEWORK_DECLARATIONS

DATAFLOW_LINKS: tuple[dict[str, str], ...] = (
    {"from": "movy", "to": "python_feedback", "channel": "NormalizedExecutionResult/Arrow-IPC"},
    {"from": "movy_static_analysis", "to": "ladybug", "channel": "CPG/AST/CFG edges"},
    {"from": "revela", "to": "ladybug", "channel": "UPGRADES_TO"},
    {"from": "skry", "to": "ladybug", "channel": "takes_cap/writes_shared"},
    {"from": "move-scanner", "to": "ladybug", "channel": "detector/graph findings"},
    {"from": "sui-prover", "to": "python_feedback", "channel": "verified-spec/E1 events"},
    {"from": "parallax", "to": "python_feedback", "channel": "same-checkpoint PTB receipts"},
    {"from": "python_feedback", "to": "ladybug", "channel": "writer->reader receipts"},
    {"from": "ladybug", "to": "leontief_ucb", "channel": "protocol/pool/oracle edges"},
    {"from": "leontief_ucb", "to": "movy", "channel": "next fuzz/prover combination"},
    {"from": "leontief_ucb", "to": "rust_controller", "channel": "priority/validation queue"},
    {"from": "rust_controller", "to": "python_feedback", "channel": "execution observations"},
    {"from": "jetson_edge", "to": "leontief_ucb", "channel": "staged cross-node Leontief priors (hash-validated) -> writer-locked blend into leontief_atlas_priors"},
)


def _module_present(module: str, *, repo_root: str | Path | None = None) -> bool:
    """Check module files without importing the module or its parent packages."""
    parts = [part for part in module.split(".") if part]
    if not parts:
        return False
    roots = [Path(repo_root or REPO_ROOT)]
    roots.extend(Path(entry) for entry in sys.path if entry)
    for base in roots:
        try:
            if not base.is_dir():
                continue
            candidate = base.joinpath(*parts)
            if candidate.with_suffix(".py").is_file() or (candidate / "__init__.py").is_file():
                return True
        except OSError:
            continue
    return False


def build_framework_dependency_matrix(
    repo_root: str | Path | None = None,
    *,
    which: Callable[[str], str | None] | None = None,
    module_present: Callable[[str], bool] | None = None,
) -> dict[str, Any]:
    """Build a read-only matrix; never invoke a binary or import a framework."""
    root = Path(repo_root or REPO_ROOT).resolve()
    resolver = which or shutil.which
    module_probe = module_present or (lambda name: _module_present(name, repo_root=root))
    entries: list[dict[str, Any]] = []
    for declaration in FRAMEWORK_DECLARATIONS:
        item = copy.deepcopy(declaration)
        source_checks = [
            {"path": relative, "present": (root / relative).exists()}
            for relative in item.get("source_paths", ())
        ]
        binary_checks = []
        for name in item.get("binaries", ()):
            resolved = resolver(name)
            binary_checks.append({"name": name, "path": resolved, "present": bool(resolved)})
        module_checks = [
            {"name": name, "present": bool(module_probe(name))}
            for name in item.get("python_modules", ())
        ]
        item["source_checks"] = source_checks
        item["binary_checks"] = binary_checks
        item["python_module_checks"] = module_checks
        item["runtime_probe"] = {
            "executed": False,
            "readiness_only": True,
            "status": "PATH_PROBE_ONLY",
            "note": "No binary was executed and no runtime acceptance is inferred.",
        }
        missing_sources = [row["path"] for row in source_checks if not row["present"]]
        missing_binaries = [row["name"] for row in binary_checks if not row["present"]]
        missing_modules = [row["name"] for row in module_checks if not row["present"]]
        item["missing_inputs"] = {
            "sources": missing_sources,
            "binaries": missing_binaries,
            "python_modules": missing_modules,
        }
        item["status"] = (
            "READY_FOR_BOUNDED_PROBE"
            if not missing_sources and not missing_binaries and not missing_modules
            else "DECLARED_WITH_MISSING_INPUTS"
        )
        entries.append(item)
    return {
        "schema_version": SCHEMA_VERSION,
        "repo_root": str(root),
        "frameworks": entries,
        "dataflow_links": [dict(link) for link in DATAFLOW_LINKS],
        "acceptance": {
            "declared": True,
            "built": False,
            "executed": False,
            "readback": False,
            "independent_accepted": False,
            "E1": 0,
            "E2": 0,
            "E3": 0,
            "full_loop_accepted": False,
        },
        "mainnet_transactions": 0,
        "database_resets": 0,
    }


def validate_matrix(matrix: dict[str, Any]) -> list[str]:
    """Return schema/closure errors; availability is intentionally not an error."""
    errors: list[str] = []
    if matrix.get("schema_version") != SCHEMA_VERSION:
        errors.append("schema_version mismatch")
    rows = matrix.get("frameworks")
    if not isinstance(rows, list) or not rows:
        return errors + ["frameworks must be a non-empty list"]
    names = [row.get("name") for row in rows if isinstance(row, dict)]
    if len(names) != len(set(names)):
        errors.append("duplicate framework name")
    known = set(names)
    for row in rows:
        name = row.get("name", "<unknown>")
        for dep in row.get("depends_on", ()):
            if dep not in known:
                errors.append(f"{name}: unknown dependency {dep}")
        if row.get("runtime_probe", {}).get("executed") is not False:
            errors.append(f"{name}: runtime probe must remain unexecuted")
    for link in matrix.get("dataflow_links", ()):
        for key in ("from", "to"):
            if link.get(key) not in known:
                errors.append(f"dataflow link references unknown {key}={link.get(key)}")
    acceptance = matrix.get("acceptance", {})
    if acceptance.get("full_loop_accepted") is not False:
        errors.append("full_loop_accepted must remain false")
    if matrix.get("mainnet_transactions") != 0 or matrix.get("database_resets") != 0:
        errors.append("mutation counters must remain zero")
    return errors


def write_matrix(matrix: dict[str, Any], destination: str | Path) -> Path:
    path = Path(destination).expanduser().resolve()
    if path == path.parent:
        raise ValueError("refusing filesystem root output")
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(matrix, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_name, path)
    except Exception:
        try:
            os.close(descriptor)
        except OSError:
            pass
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise
    return path


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", default=str(REPO_ROOT))
    parser.add_argument("--output-json", help="optional atomic JSON destination")
    parser.add_argument("--check", action="store_true", help="validate schema and dependency closure")
    parser.add_argument("--require-available", action="store_true", help="fail when any declared input is missing")
    parser.add_argument(
        "--require-sources",
        action="store_true",
        help="fail (exit 3) when a declared source path is missing; binary availability stays a separate report",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    matrix = build_framework_dependency_matrix(args.repo_root)
    errors = validate_matrix(matrix)
    if args.require_available:
        errors.extend(
            f"{row['name']}: missing inputs {row['missing_inputs']}"
            for row in matrix["frameworks"]
            if row["status"] != "READY_FOR_BOUNDED_PROBE"
        )
    # Declared-source existence is a wiring contract and is deliberately kept
    # separate from binary availability (PKG-159): a missing declared source is
    # a declaration bug (exit 3), while a missing binary is environment
    # readiness (exit 1 under --require-available) and never the other way
    # round. The real existence check runs over the repository working tree.
    source_errors = [
        f"{row['name']}: missing declared source {path}"
        for row in matrix["frameworks"]
        for path in row["missing_inputs"]["sources"]
    ]
    if args.require_sources:
        errors.extend(source_errors)
    missing_binaries = sorted({
        name
        for row in matrix["frameworks"]
        for name in row["missing_inputs"]["binaries"]
    })
    missing_modules = sorted({
        name
        for row in matrix["frameworks"]
        for name in row["missing_inputs"]["python_modules"]
    })
    declared_sources = sum(len(row.get("source_checks", ())) for row in matrix["frameworks"])
    if args.output_json:
        write_matrix(matrix, args.output_json)
    if args.check or not args.output_json:
        print(json.dumps(matrix if not errors else {"errors": errors}, indent=2, sort_keys=True))
    print(
        "FRAMEWORK_MATRIX_INPUTS sources_declared={} sources_missing={} "
        "binaries_missing={} python_modules_missing={}".format(
            declared_sources, len(source_errors), missing_binaries, missing_modules
        )
    )
    if source_errors and args.require_sources:
        for error in source_errors:
            print(f"FRAMEWORK_MATRIX_SOURCE_MISSING {error}")
        return 3
    if errors:
        return 2 if not args.require_available else 1
    print(f"FRAMEWORK_MATRIX_OK frameworks={len(matrix['frameworks'])} links={len(matrix['dataflow_links'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
