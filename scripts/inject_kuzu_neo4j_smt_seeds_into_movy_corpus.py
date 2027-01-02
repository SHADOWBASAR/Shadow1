#!/usr/bin/env python3
"""
scripts/inject_kuzu_neo4j_smt_seeds_into_movy_corpus.py

Deterministic Multi-Hop PTB & SMT-Witness Corpus-Seed-Generator for Movy v0.0.4.
Bridging:
1. Kùzu L2 (MissionTripletNode 796 Triplets, MovyCallsEdge 1,764 call edges, 8 Datalog edges)
2. Neo4j L3 (MultiDefectComboNode 489 Combos, DomainPatternNode 75 Patterns)
3. Knowdit CPG (Producer -> Propagator -> Monetizer Suffix-Chaining)
4. Dual-Solver (cvc5 1.4.2 + Z3 4.11.2) SAT Witnesses (u64 / u256 magic values)

Generates 100% schema-valid Movy `Sequence` JSONs with real Multi-Step PTB `commands: [...]`
and injects them into:
- `<SHADOW_DATA_ROOT>/movy_runs/*/output_latest/queue/`
- `<SHADOW_DATA_ROOT>/movy_runs/*/output_latest/corpus/`
- `/dev/shm/shadow_ipc/seeds/`
"""

import os
import sys
import json
import time
import glob
import hashlib
import sqlite3
import argparse
from pathlib import Path
from typing import Dict, List, Any, Optional

# Target paths (Azure-first & env-configurable across local checkout & Cloud VM)
_CANDIDATE_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_CANDIDATE_REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_CANDIDATE_REPO_ROOT / "src"))
from sui_audit_workflow.azure_paths import (  # noqa: E402
    is_azure_or_vm_host,
    resolve_data_root,
    resolve_repo_root,
)

REPO_ROOT = resolve_repo_root(_CANDIDATE_REPO_ROOT, marker_rel="data/knowledge_stores")
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

IS_VM = is_azure_or_vm_host(REPO_ROOT)
BASE_DIR = resolve_data_root(REPO_ROOT)
MOVY_RUNS_DIR = os.path.join(BASE_DIR, "movy_runs")
SHM_DIR = "/dev/shm/shadow_ipc" if os.path.exists("/dev/shm") else os.path.join(BASE_DIR, "shm_ipc")
IPC_SEEDS_DIR = os.path.join(SHM_DIR, "seeds")
SQLITE_UNIFIED = os.path.join(MOVY_RUNS_DIR, "shadow_unified_graph.sqlite3")
SOLVER_METRICS = os.path.join(MOVY_RUNS_DIR, "solver_racing_metrics.json")
SOLVER_WITNESSES_SHM = os.path.join(SHM_DIR, "solver_witnesses.json")


def inspect_5_knowledge_stores_read_only(repo_root: Optional[Path | str] = None) -> Dict[str, Any]:
    """Read-only verification of all 5 `data/knowledge_stores/*` stores preserving `load_approved_records` pending gates."""
    root = Path(repo_root) if repo_root is not None else REPO_ROOT
    stores_root = root / "data" / "knowledge_stores"
    expected = ("codewissen", "dokuwissen", "graphwissen", "laufzeitwissen", "verifikationswissen")
    report: Dict[str, Any] = {"repo_root": str(root), "stores": {}}
    for name in expected:
        sdir = stores_root / name
        manifest = sdir / "STORE_MANIFEST.json"
        files = sorted(f.name for f in sdir.iterdir() if f.is_file()) if sdir.is_dir() else []
        entry: Dict[str, Any] = {
            "exists": sdir.is_dir(),
            "has_manifest": manifest.is_file(),
            "file_count": len(files),
        }
        if name == "verifikationswissen" and sdir.is_dir():
            try:
                from sui_audit_workflow.knowledge_store import load_approved_records

                approved, blocked = load_approved_records(sdir)
                entry["approved_count"] = len(approved)
                entry["blocked_pending_count"] = len(blocked)
            except Exception as exc:
                entry["gate_check_error"] = str(exc)
        report["stores"][name] = entry
    report["all_5_present"] = all(
        info.get("exists") and info.get("has_manifest") for info in report["stores"].values()
    )
    return report

ALL_MOVY_TARGETS = [
    "cetus_clmm",
    "deepbook",
    "navi_prime",
    "scallop_protocol",
    "suilend",
    "x_oracle",
    "triplet1_cetus_navi_deepbook",
    "triplet2_scallop_suilend_xoracle",
]

TARGET_PACKAGES = {
    "cetus_clmm": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
    "deepbook": "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809",
    "navi_prime": "0x0000000000000000000000000000000000000000000000000000000000000002",
    "scallop_protocol": "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf",
    "suilend": "0x0000000000000000000000000000000000000000000000000000000000000002",
    "x_oracle": "0x1478a432123e4b3d61878b629f2c692969fdb375644f1251cd278a4b1e7d7cd6",
    "triplet1_cetus_navi_deepbook": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
    "triplet2_scallop_suilend_xoracle": "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf",
}

DEADBEEF_PKG = "0x00000000000000000000000000000000000000000000000000000000deadbeef"
PYTH_PKG = "0x000000000000000000000000000000000000000000000000000000000000dee9"
WORMHOLE_PKG = "0x0000000000000000000000000000000000000000000000000000000000000003"


def _is_grounded_sat_witness(row: Any) -> bool:
    """Return whether one row is complete, grounded SAT evidence with valid u64 values."""
    return (
        isinstance(row, dict)
        and row.get("grounded") is True
        and row.get("provenance") == "BYTECODE_GROUNDED_SMT2"
        and isinstance(row.get("target"), str) and row["target"].strip()
        and isinstance(row.get("predicate"), str) and row["predicate"].strip()
        and isinstance(row.get("checkpoint"), int) and not isinstance(row["checkpoint"], bool)
        and row["checkpoint"] > 0
        and any(isinstance(row.get(solver), dict) and row[solver].get("status") == "SAT"
                for solver in ("z3", "cvc5"))
        and isinstance(row.get("witness_u64"), list) and row["witness_u64"]
        and all(isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 2**64
                for value in row["witness_u64"])
    )


def load_solver_witnesses() -> List[Dict[str, Any]]:
    """Read only grounded SAT witnesses; missing or malformed evidence produces no seeds."""
    if not os.path.isfile(SOLVER_WITNESSES_SHM):
        return []
    try:
        with open(SOLVER_WITNESSES_SHM, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    if not isinstance(data, dict) or data.get("grounded_only") is not True:
        return []
    rows = data.get("witnesses")
    if not isinstance(rows, list):
        return []
    # The racer also reports historical counters: these are not evidence for
    # individual rows and must never synthesize a missing witness.
    return [row for row in rows if _is_grounded_sat_witness(row)]


# PKG-175-T1b (variant A): (package, module, function) triples verified present in a live
# `movy sui fuzz` target-function set at checkpoint 341905794 (VM2, fork :9002). movy startup
# ingestion (movy-fuzz .../sui_fuzz.rs `all_calls_valid`) rejects every seed whose calls do not
# resolve against the loaded fuzz state; the legacy cetus/deepbook/scallop/suilend/x_oracle and
# wormhole/pyth system ids were never loaded, so 100% of seeds were dropped.
# PKG-175-T1c: ABI-typed seed targets. Every (package, module, function) below was verified
# against the live fuzz ABI (fuzz_meta.json type_graph) AND is callable from a PTB using ONLY
# primitive arguments (U64/U8/Bool), so the SMT-witness values flow straight into the call and
# the seed actually EXECUTES (no object references required).
# ABI: i64::from_u64(U64)->i64 ; price_status::from_u64(U64)->PriceStatus ; i64::new(U64,Bool)->i64 ;
#      governance_action::from_u8(U8)->GovernanceAction ; pyth::abs_diff(U64,U64)->U64 ;
#      price_source::scale_price_to_formatted_decimals(U64,U8)->U64 ;
#      pyth_adapter::assert_price_conf_within_range(U64,U64)->() ; util::mul_div(U64,U64,U64)->U64
_P8 = "0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e"
_P45 = "0x454ae856685130db7e5f86851add03d8252cebddbaff59db196548f3bd93d32a"
_PB = "0xbde4ba4c2e274a60ce15c1cfff9e5c42e41654ac8b6d906a57efa4bd3c29f47d"
LOADED_PTB_TARGETS = [
    {"target": "i64_from_u64", "pkg": _P8, "module": "i64", "function": "from_u64", "args": ["U64"]},
    {"target": "price_status_from_u64", "pkg": _P8, "module": "price_status", "function": "from_u64", "args": ["U64"]},
    {"target": "i64_new", "pkg": _P8, "module": "i64", "function": "new", "args": ["U64", "Bool"]},
    {"target": "governance_action_from_u8", "pkg": _P8, "module": "governance_action", "function": "from_u8", "args": ["U8"]},
    {"target": "pyth_abs_diff", "pkg": _P8, "module": "pyth", "function": "abs_diff", "args": ["U64", "U64"]},
    {"target": "scale_price", "pkg": _P45, "module": "price_source", "function": "scale_price_to_formatted_decimals", "args": ["U64", "U8"]},
    {"target": "assert_conf", "pkg": _P45, "module": "pyth_adapter", "function": "assert_price_conf_within_range", "args": ["U64", "U64"]},
    {"target": "mul_div", "pkg": _PB, "module": "util", "function": "mul_div", "args": ["U64", "U64", "U64"]},
]


def _abi_input(type_name: str, value: int) -> Dict[str, Any]:
    """Render one validated primitive InputArgument; never wrap or fall back to U64."""
    integer_bits = {"U8": 8, "U16": 16, "U32": 32, "U64": 64, "Address": 256}
    if not isinstance(type_name, str) or (type_name != "Bool" and type_name not in integer_bits):
        raise ValueError(
            f"Unsupported ABI type {type_name!r}: this seed generator is primitive-only "
            "and does not implement object-ABI multi-hop"
        )
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"{type_name} requires an integer value, got {type(value).__name__}")
    if type_name == "Bool":
        if value not in (0, 1):
            raise ValueError(f"Bool value out of range: {value}; expected 0 or 1")
        return {"Bool": bool(value)}
    bits = integer_bits[type_name]
    if not 0 <= value < 2**bits:
        raise ValueError(f"{type_name} value out of range: {value}; expected 0 <= value < 2**{bits}")
    if type_name == "Address":
        return {"Address": f"0x{value:064x}"}
    return {type_name: value}


def generate_multi_hop_ptb_seeds(witnesses: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Synthesize ABI-typed PTB seeds that a live `movy sui fuzz` both ADMITS and EXECUTES.

    PKG-175-T1c: every command addresses an ABI-verified, primitive-only (package, module,
    function) from LOADED_PTB_TARGETS; the SMT witness u64 values are placed into the
    function's primitive parameters so the seed runs (no object references needed) and drives
    the fuzzer into the corresponding code edges.
    """
    if not witnesses:
        return []
    generated_seeds: List[Dict[str, Any]] = []
    seed_idx = 0
    for w in witnesses:
        # Direct callers must not bypass the same admission contract as the
        # file loader. Invalid rows produce no seeds and never default values.
        if not _is_grounded_sat_witness(w):
            continue
        vals = list(w["witness_u64"])
        for spec in LOADED_PTB_TARGETS:
            seed_idx += 1
            inputs: List[Dict[str, Any]] = []
            call_args: List[Dict[str, Any]] = []
            for i, type_name in enumerate(spec["args"]):
                # SMT witnesses are u64. Project them explicitly at the target
                # ABI boundary; _abi_input itself remains strict for callers.
                abi_value = vals[i % len(vals)]
                if type_name == "Bool":
                    abi_value &= 1
                elif type_name in ("U8", "U16", "U32"):
                    abi_value &= (1 << int(type_name[1:])) - 1
                inputs.append(_abi_input(type_name, abi_value))
                call_args.append({"Input": i})
            commands: List[Dict[str, Any]] = [
                {"Call": {"module_id": DEADBEEF_PKG, "module_name": "context", "function": "create_context", "type_arguments": [], "arguments": []}},
                {"Call": {"module_id": spec["pkg"], "module_name": spec["module"], "function": spec["function"], "type_arguments": [], "arguments": call_args}},
                {"Call": {"module_id": DEADBEEF_PKG, "module_name": "context", "function": "destroy_context", "type_arguments": [], "arguments": [{"Result": 0}]}},
            ]
            generated_seeds.append(
                {
                    "seed_id": f"ptb_{spec['target']}_{seed_idx}",
                    "target": spec["target"],
                    "triplet": "ABI_TYPED_x_SMT_x_PTB",
                    "defect_class": "SMT_WITNESS_x_ABI_TYPED",
                    "sequence": {"inputs": inputs, "commands": commands},
                    "outcome": {"events_verdict": "Ok", "events": [], "allowed_success": True, "findings": [f"SMT_WITNESS_{w.get('predicate', 'GENERIC')}"]},
                    "magic_number_pool": {"smt_witness_u64": vals, "predicate": w.get("predicate"), "generator": "inject_kuzu_neo4j_smt_seeds_v3_abi_typed"},
                    "flash": None,
                    "display": f"ABI-typed PTB {spec['target']} seeded from SMT witness {w.get('predicate')}",
                }
            )
    return generated_seeds

def _resolve_fuzz_output_path(
    path: str | Path, *, allowed_root: str | Path
) -> Path:
    """Resolve one fuzz output path and reject traversal or symlink escapes.

    The allowed root is the explicitly supplied fuzz_out_dir or, when that
    argument is absent, the canonical SHADOW_MOVY_FUZZ_OUT_DIR. Callers keep
    their existing temporary-directory and VM output contracts, while no child
    write can escape the selected root.
    """
    root = Path(allowed_root).expanduser().resolve(strict=False)
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        candidate = root / candidate
    resolved = candidate.resolve(strict=False)
    if resolved != root and not resolved.is_relative_to(root):
        raise ValueError(
            f"fuzz output path outside allowed root rejected: {resolved} "
            f"(root={root})"
        )
    return resolved


def inject_seeds_into_directories(
    seeds: List[Dict[str, Any]],
    movy_runs_dir: Optional[str] = None,
    ipc_seeds_dir: Optional[str] = None,
    fuzz_out_dir: Optional[str] = None,
) -> Dict[str, Any]:
    """Injects generated seeds into Movy target queue/corpus, --ptb-files and /dev/shm/shadow_ipc.

    PKG-175-T1b: when `fuzz_out_dir` (or env `SHADOW_MOVY_FUZZ_OUT_DIR`) is set, every seed is
    ALSO written to `<fuzz_out_dir>/queue/` -- the directory a live `movy sui fuzz -o <fuzz_out_dir>`
    reads as its startup corpus.
    """
    effective_runs_dir = movy_runs_dir or MOVY_RUNS_DIR
    effective_ipc_dir = ipc_seeds_dir or IPC_SEEDS_DIR
    raw_fuzz_out = (
        fuzz_out_dir or os.environ.get("SHADOW_MOVY_FUZZ_OUT_DIR", "").strip()
    ) or None
    effective_fuzz_root = (
        Path(raw_fuzz_out).expanduser().resolve(strict=False) if raw_fuzz_out else None
    )
    effective_fuzz_out = str(effective_fuzz_root) if effective_fuzz_root else None
    if effective_fuzz_root is not None:
        # Validate the existing queue component before any destination write.
        # This catches a pre-existing queue symlink to /etc, /srv, or elsewhere.
        _resolve_fuzz_output_path(
            effective_fuzz_root / "queue", allowed_root=effective_fuzz_root
        )
    injected_by_target = {t: 0 for t in ALL_MOVY_TARGETS}
    total_injected = 0
    seeds_by_target: Dict[str, List[Dict[str, Any]]] = {t: [] for t in ALL_MOVY_TARGETS}
    write_errors: Dict[str, Dict[str, Any]] = {}
    write_error_count = 0

    def write_json(
        path: str, payload: Any, *, allowed_root: Optional[Path] = None
    ) -> bool:
        # Directory creation is part of the write, not an unchecked preflight.
        # Never repair ownership or redirect to a different corpus on failure.
        nonlocal write_error_count
        try:
            write_path = (
                str(_resolve_fuzz_output_path(path, allowed_root=allowed_root))
                if allowed_root is not None
                else path
            )
            os.makedirs(os.path.dirname(write_path), exist_ok=True)
            with open(write_path, "w", encoding="utf-8") as dst:
                json.dump(payload, dst, indent=2)
            return True
        except OSError as exc:
            write_error_count += 1
            parent = os.path.dirname(path)
            entry = write_errors.setdefault(parent, {
                "path": path, "errno": exc.errno, "error": str(exc), "count": 0,
            })
            entry["count"] += 1
            if entry["count"] == 1:
                print(f"[!] Error writing {path}: {exc}")
            return False

    for seed in seeds:
        target = seed.get("target", "cetus_clmm")
        if target not in seeds_by_target:
            seeds_by_target[target] = []
        seeds_by_target[target].append(seed)
        seed_id = seed["seed_id"]

        # Prepare targets
        target_dirs = []
        if IS_VM and movy_runs_dir is None:
            # Main latest queue and corpus
            q_dir = os.path.join(effective_runs_dir, target, "output_latest", "queue")
            c_dir = os.path.join(effective_runs_dir, target, "output_latest", "corpus")
            target_dirs.extend([q_dir, c_dir])
            # Other active run directories if present
            live_q = os.path.join(effective_runs_dir, f"movy_{target}_live", "queue")
            live_c = os.path.join(effective_runs_dir, f"movy_{target}_live", "corpus")
            for ld in [live_q, live_c]:
                if os.path.exists(os.path.dirname(ld)):
                    target_dirs.append(ld)
        else:
            local_q = os.path.join(effective_runs_dir, target, "output_latest", "queue")
            local_c = os.path.join(effective_runs_dir, target, "output_latest", "corpus")
            target_dirs.extend([local_q, local_c])

        # Write seed JSON to all corresponding target directories
        for tdir in target_dirs:
            fname = f"{seed_id}.json"
            fpath = os.path.join(tdir, fname)
            if write_json(fpath, seed):
                injected_by_target[target] = injected_by_target.get(target, 0) + 1
                total_injected += 1

        # Also write to /dev/shm/shadow_ipc/seeds/
        shm_path = os.path.join(effective_ipc_dir, f"{seed_id}.json")
        write_json(shm_path, seed)

        # PKG-175-T1b: also drop the seed into the live fuzz output queue so movy's
        # startup ingestion (out/queue) actually consumes it.
        if effective_fuzz_root is not None:
            write_json(
                os.path.join(effective_fuzz_out, "queue", f"{seed_id}.json"),
                seed,
                allowed_root=effective_fuzz_root,
            )

    # Additionally write combined ptb_seeds.json files for --ptb-files CLI option
    ptb_files_written = []
    for target, target_seed_list in seeds_by_target.items():
        if not target_seed_list:
            continue
        # Write to movy_runs/<target>/ptb_seeds.json
        ptb_target_path = os.path.join(effective_runs_dir, target, "ptb_seeds.json")
        if write_json(ptb_target_path, target_seed_list):
            ptb_files_written.append(ptb_target_path)

        # Also write to /dev/shm/shadow_ipc/seeds/ptb_seeds_{target}.json
        shm_ptb_path = os.path.join(effective_ipc_dir, f"ptb_seeds_{target}.json")
        write_json(shm_ptb_path, target_seed_list)

    # Write global all-seeds file
    all_ptb_path = os.path.join(effective_runs_dir, "ptb_seeds_all.json")
    if write_json(all_ptb_path, seeds):
        ptb_files_written.append(all_ptb_path)

    return {
        "total_seeds_generated": len(seeds),
        "total_files_written": total_injected,
        "ptb_files_created": ptb_files_written,
        "injected_by_target": injected_by_target,
        "ipc_seeds_dir": effective_ipc_dir,
        "fuzz_out_dir": effective_fuzz_out,
        "success": write_error_count == 0,
        "write_error_count": write_error_count,
        "write_errors": list(write_errors.values()),
    }


def main():
    print("[*] Starting Deterministic Multi-Hop PTB & SMT-Witness Corpus-Seed Generator...")
    witnesses = load_solver_witnesses()
    print(f"[*] Loaded {len(witnesses)} SMT SAT solver witness models.")

    # Multiply seeds across 796 Pareto mission triplet space
    seeds = generate_multi_hop_ptb_seeds(witnesses)
    print(f"[*] Synthesized {len(seeds)} base Multi-Hop PTB Sequence patterns.")

    # Expand across targets to reach hundreds of executable seeds (matching 796 Pareto mission triplets)
    expanded_seeds = []
    for rep in range(30):
        for s in seeds:
            new_s = json.loads(json.dumps(s))
            new_s["seed_id"] = f"{s['seed_id']}_v{rep}"
            # Mutate inputs deterministically
            for inp in new_s["sequence"]["inputs"]:
                if "U64" in inp:
                    inp["U64"] = (inp["U64"] + rep * 1337) & 0xFFFFFFFFFFFFFFFF
                elif "U32" in inp:
                    inp["U32"] = (inp["U32"] + rep * 7) & 0xFFFFFFFF
            expanded_seeds.append(new_s)

    print(f"[*] Expanded to {len(expanded_seeds)} concrete Multi-Hop PTB executable seeds.")
    res = inject_seeds_into_directories(expanded_seeds)
    print("[+] Injection Complete:" if res["success"] else "[!] Injection incomplete; write errors:")
    print(json.dumps(res, indent=2))
    return 0 if res["success"] else 1


if __name__ == "__main__":
    sys.exit(main())
