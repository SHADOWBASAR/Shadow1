#!/usr/bin/env python3
"""PKG-137: Unified Cross-Framework Collaboration Bridge (Defensive Bug-Bounty Auditing).

Connects all SHADOW orthogonal frameworks, domain knowledge stores, Jetson CUDA 13.2
Sparse-Leontief priors, Event-Reset UCB prioritization, LadybugDB 0.24.0 (`lbug`),
and the monotonic SQLite IPC validation queue WITHOUT overwriting peer files or DBs:
  - Revela (decompiled Move bytecode surfaces under `<ipc_dir>/disassembled_v7/`)
  - Skry & MoveScanner (`skry_movescanner_gate_status.json`, `movescanner_irs/`)
  - Knowdit (`knowdit_facts.json`)
  - Certora / CVLM (`external_frameworks/cvl-move-proto` via `cvlm_honest_wrapper.py`;
    honestly reports `UNAVAILABLE_HONEST_STATIC_ONLY` when binary/key absent)
  - Movy (`gcp_dynamic_movy17_runs.json`, canonical and per-package analysis DB presence)
  - sui-prover & Z3/cvc5 (`prover_specs/`, `ipc_smt_witnesses` read-only)
  - Domain Knowledge Stores (`data/knowledge_stores/`, `advanced_domain_catalog.json`)
  - Jetson Orin CUDA 13.2 priors (`jetson/leontief_atlas_priors.arrow` / JSON)

All outputs are strictly additive (`MERGE` into `ladybug_cpg_v27.lbug` under
`0o700` `.locks/ladybug_writer.lock`, `INSERT OR IGNORE` into `ipc_validation_queue`,
disjoint per-node delta JSONL `peer/ladybug_delta.<node_id>.jsonl`, and atomic
`cross_framework_bridge_status.json`). A narrowly guarded one-shot requeue revives
only legacy terminal rows without changing their evidence or witness fields.
Zero mainnet transactions.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
for _p in (str(REPO_ROOT), str(REPO_ROOT / "edge_memory"), str(REPO_ROOT / "src"), str(REPO_ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from scripts.ops.monotonic_bus_and_lbug_sync import private_flock
from src.sui_audit_workflow.scheduler import EventResetUcbBandit, compute_defensive_leontief_prior
from src.sui_audit_workflow.memory_graph import graph_sources_to_json, resolve_ladybug_first_sources


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, indent=2, ensure_ascii=False)
            fh.flush()
            with contextlib.suppress(OSError):
                os.fsync(fh.fileno())
        os.replace(str(tmp_path), str(path))
        with contextlib.suppress(OSError):
            path.chmod(0o644)
    except BaseException:
        with contextlib.suppress(OSError):
            tmp_path.unlink()
        raise


def _read_json_safe(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, json.JSONDecodeError):
        return None


def _collect_revela_targets(ipc_dir: Path) -> List[Tuple[str, str, str]]:
    """Return list of (protocol, module, fn) surfaces from Revela disassembled_v7/."""
    targets: List[Tuple[str, str, str]] = []
    dis_dir = ipc_dir / "disassembled_v7"
    if not dis_dir.is_dir():
        return targets
    files: List[Path] = []
    for pat in ("*.mv.asm", "*.move", "*.mv.disasm"):
        files.extend(dis_dir.rglob(pat))
    seen: set[Path] = set()
    for f in sorted(files):
        if f in seen:
            continue
        seen.add(f)
        rel_parts = f.relative_to(dis_dir).parts
        proto = rel_parts[0] if len(rel_parts) >= 2 else "unknown"
        mod = (
            f.name.removesuffix(".mv.asm")
            .removesuffix(".mv.disasm")
            .removesuffix(".move")
        )
        targets.append((proto, mod, "revela_surface"))
        if len(targets) >= 250:
            break
    return targets


def _collect_skry_movescanner(ipc_dir: Path) -> Dict[str, Any]:
    gate = _read_json_safe(ipc_dir / "skry_movescanner_gate_status.json")
    ir_dir = ipc_dir / "movescanner_irs"
    ir_count = sum(1 for _ in ir_dir.rglob("*")) if ir_dir.is_dir() else 0
    return {
        "gate_present": isinstance(gate, dict),
        "movescanner_ir_entries": ir_count,
        "skry_status": gate.get("skry_status") if isinstance(gate, dict) else "UNAVAILABLE",
        "movescanner_status": gate.get("movescanner_status") if isinstance(gate, dict) else "UNAVAILABLE",
    }


def _collect_knowdit_targets(ipc_dir: Path) -> Tuple[int, List[Tuple[str, str, str]]]:
    data = _read_json_safe(ipc_dir / "knowdit_facts.json")
    if not data:
        return 0, []
    facts: List[Any] = []
    if isinstance(data, list):
        facts = data
    elif isinstance(data, dict):
        for key in ("facts", "findings", "items", "entries"):
            if isinstance(data.get(key), list):
                facts = data[key]
                break
    out: List[Tuple[str, str, str]] = []
    for item in facts[:150]:
        if isinstance(item, dict):
            proto = str(item.get("protocol") or item.get("package") or "sui")
            mod = str(item.get("module") or "module")
            fn = str(item.get("function") or item.get("fn") or "entry")
            out.append((proto, mod, fn))
    return len(facts), out


def _inspect_cvlm_honest(repo_root: Path) -> Dict[str, Any]:
    """Read real CVLM (`cvl-move-proto`) declarations honestly without fabricating verdicts."""
    try:
        from scripts import cvlm_honest_wrapper as cvlm

        cvlm_root = cvlm.find_cvlm_root()
        core_mods, summary_mods, summary_decls = cvlm.inspect_cvlm_proto(cvlm_root)
        bin_present = bool(shutil.which("certoraSuiProver") or shutil.which("certoraRun"))
        key_present = bool(os.environ.get("CERTORAKEY", "").strip())
        return {
            "cvlm_root": str(cvlm_root) if cvlm_root else None,
            "core_modules_count": len(core_mods),
            "summary_modules_count": len(summary_mods),
            "summary_declarations_count": summary_decls,
            "certora_binary_status": "AVAILABLE" if (bin_present and key_present) else "UNAVAILABLE_HONEST_STATIC_ONLY",
        }
    except Exception as exc:
        return {
            "cvlm_root": None,
            "core_modules_count": 0,
            "summary_modules_count": 0,
            "summary_declarations_count": 0,
            "certora_binary_status": f"UNAVAILABLE:{type(exc).__name__}",
        }


def _discover_movy_analysis_db_paths(memory_dir: Path) -> List[Path]:
    """Discover canonical and per-package DBs for presence only; never open SQLite."""
    candidates = [memory_dir / "movy_analysis.sqlite3"]
    export_root = memory_dir / "movy_analysis"
    if export_root.is_dir():
        candidates.extend(sorted(export_root.glob("*.sqlite3"), key=lambda path: path.as_posix()))
    found: List[Path] = []
    seen = set()
    for candidate in candidates:
        if not candidate.is_file() or candidate.is_symlink():
            continue
        resolved = candidate.resolve()
        key = os.path.normcase(str(resolved))
        if key not in seen:
            seen.add(key)
            found.append(resolved)
    return found


def _collect_movy_and_bus(ipc_dir: Path, memory_dir: Path) -> Dict[str, Any]:
    dyn = _read_json_safe(ipc_dir / "gcp_dynamic_movy17_runs.json")
    bus_path = ipc_dir / "shadow_ipc_bus.sqlite3"
    q_counts: Dict[str, int] = {}
    tool_counts: Dict[str, int] = {}
    witness_count = 0
    # PKG165-T5: a bus without the validation-queue/witness tables is an
    # HONEST absent state (missing != measured zero); the sweep continues
    # instead of crashing on a pkg148-only bus (e.g. the VM2 verifier role).
    queue_table_present = False
    witness_table_present = False
    if bus_path.is_file():
        con = sqlite3.connect(f"file:{bus_path}?mode=ro", uri=True, timeout=10.0)
        try:
            tables = {
                str(row[0])
                for row in con.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table'"
                ).fetchall()
            }
            queue_table_present = "ipc_validation_queue" in tables
            witness_table_present = "ipc_smt_witnesses" in tables
            if queue_table_present:
                for st, cnt in con.execute("SELECT status, count(*) FROM ipc_validation_queue GROUP BY status").fetchall():
                    q_counts[str(st)] = int(cnt)
                for tl, cnt in con.execute("SELECT primary_tool, count(*) FROM ipc_validation_queue GROUP BY primary_tool").fetchall():
                    tool_counts[str(tl)] = int(cnt)
            if witness_table_present:
                witness_count = int(con.execute("SELECT count(*) FROM ipc_smt_witnesses").fetchone()[0])
        finally:
            con.close()
    movy_db_paths = _discover_movy_analysis_db_paths(memory_dir)
    movy_db_ok = bool(movy_db_paths)
    return {
        "movy_dynamic_runs_present": bool(dyn),
        "movy_analysis_db_present": movy_db_ok,
        "movy_analysis_db_paths": [str(path) for path in movy_db_paths],
        "queue_status_counts": q_counts,
        "queue_tool_counts": tool_counts,
        "ipc_validation_queue_table_present": queue_table_present,
        "ipc_smt_witnesses_table_present": witness_table_present,
        "smt_witness_count": witness_count,
    }


def _collect_domain_knowledge(memory_dir: Path, repo_root: Path) -> Dict[str, Any]:
    stores_dirs = [memory_dir.parent / "knowledge_stores", repo_root / "data" / "knowledge_stores"]
    stores_count = 0
    for d in stores_dirs:
        if d.is_dir():
            stores_count = max(stores_count, sum(1 for p in d.iterdir() if p.is_file()))
    cat_present = (repo_root / "data" / "knowledge" / "advanced_domain_catalog.json").is_file()
    return {"knowledge_store_files": stores_count, "advanced_domain_catalog_present": cat_present}


def _load_jetson_leontief_priors(ipc_dir: Path) -> Tuple[str, Dict[str, float]]:
    priors: Dict[str, float] = {}
    jetson_arrow = ipc_dir / "jetson" / "leontief_atlas_priors.arrow"
    if jetson_arrow.is_file():
        return "jetson_arrow_live", priors
    json_path = ipc_dir / "leontief_atlas_priors.json"
    data = _read_json_safe(json_path)
    if isinstance(data, dict):
        items = data.get("priors") or data.get("top_hotspots") or data.get("scores") or {}
        if isinstance(items, dict):
            for k, v in items.items():
                if isinstance(v, (int, float)):
                    priors[str(k)] = float(v)
        elif isinstance(items, list):
            for it in items:
                if isinstance(it, dict):
                    key = str(it.get("target") or it.get("node_id") or "")
                    val = it.get("score") or it.get("prior") or it.get("adjoint_leverage")
                    if key and isinstance(val, (int, float)):
                        priors[key] = float(val)
        return "local_leontief_json", priors
    return "UNAVAILABLE", priors


def _run_petri_closure_queue_step(
    ipc_dir: Path,
    signature_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Publish only explicit, generation-bound Petri inputs to the IPC bus;
    invalid inputs fail closed without publication or bridge abort (PKG163-CR)."""
    candidate = signature_path or Path(
        os.environ.get("SHADOW_PETRI_CLOSURE_SIGNATURES", "").strip()
        or str(Path(ipc_dir) / "petri_closure_signatures.json")
    )
    if not candidate.is_file():
        return {
            "status": "MISSING_INPUT", "input_path": str(candidate), "enqueued": 0,
            "evidence_tier": "E1", "productive_activation": False, "mainnet_tx_count": 0,
        }
    bus_path = Path(ipc_dir) / "shadow_ipc_bus.sqlite3"
    if not bus_path.is_file():
        return {
            "status": "MISSING_BUS", "input_path": str(candidate),
            "bus_path": str(bus_path), "enqueued": 0, "evidence_tier": "E1",
            "productive_activation": False, "mainnet_tx_count": 0,
        }
    try:
        from src.sui_audit_workflow.petri_closure_engine import (
            load_petri_closure_document,
            publish_petri_closure_document,
        )
    except ImportError as exc:
        # Honest unavailable state (engine module missing in the checkout):
        # nothing is published and the bridge run continues.
        return {
            "status": "ENGINE_UNAVAILABLE", "input_path": str(candidate),
            "bus_path": str(bus_path), "enqueued": 0,
            "error": f"{type(exc).__name__}: {exc}",
            "evidence_tier": "E1", "productive_activation": False,
            "mainnet_tx_count": 0,
        }

    # PKG163-CR: invalid Petri inputs fail CLOSED inside this step. The
    # engine contract (src/sui_audit_workflow/petri_closure_engine.py)
    # raises ValueError for invalid JSON/schema/signature inputs (incl.
    # json.JSONDecodeError) and RuntimeError on fail-closed solver paths
    # (z3 unavailable / model replay mismatch); its publish transaction
    # rolls back, so nothing is published. The step reports an
    # INVALID_INPUT-style status with enqueued 0 -- like MISSING_INPUT and
    # MISSING_BUS -- instead of aborting the whole bridge run; bus-side
    # OSError/sqlite3.Error likewise fail closed without publication.
    try:
        published = publish_petri_closure_document(
            load_petri_closure_document(candidate), bus_path, source="cross_framework_bridge"
        )
    except (ValueError, RuntimeError) as exc:
        return {
            "status": "INVALID_INPUT", "input_path": str(candidate),
            "bus_path": str(bus_path), "enqueued": 0,
            "error": f"{type(exc).__name__}: {exc}",
            "evidence_tier": "E1", "productive_activation": False,
            "mainnet_tx_count": 0,
        }
    except (OSError, sqlite3.Error) as exc:
        return {
            "status": "BUS_ERROR", "input_path": str(candidate),
            "bus_path": str(bus_path), "enqueued": 0,
            "error": f"{type(exc).__name__}: {exc}",
            "evidence_tier": "E1", "productive_activation": False,
            "mainnet_tx_count": 0,
        }
    published["input_path"] = str(candidate)
    published["bus_path"] = str(bus_path)
    return published


def run_cross_node_ucb_effect(**kwargs: Any) -> Dict[str, Any]:
    """Run the bounded VM1 -> VM2 -> UCB reader/effect contract.

    The implementation lives beside the Jetson transport so the same lane
    validator is used by the CLI and by this orchestration entrypoint.  All
    paths (including the target bus) are supplied by the caller; production
    defaults are never selected implicitly and no Neo4j operation is made.
    """
    from scripts.ops.sync_jetson_leontief_cross_node import (
        run_generation_bound_ucb_effect,
    )

    return run_generation_bound_ucb_effect(**kwargs)


def run_cross_framework_bridge(
    *,
    node_id: str,
    ipc_dir: Path,
    memory_dir: Path,
    repo_root: Path = REPO_ROOT,
    prover_specs_dir: Optional[Path] = None,
    max_enqueue: int = 12,
    checkpoint: int = 341905794,
    petri_signatures: Optional[Path] = None,
    grounded_eligibility: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Synthesize all orthogonal frameworks + domain knowledge into LadybugDB & IPC queue."""
    ipc_dir = Path(ipc_dir)
    memory_dir = Path(memory_dir)
    ipc_dir.mkdir(parents=True, exist_ok=True)
    peer_dir = ipc_dir / "peer"
    peer_dir.mkdir(parents=True, exist_ok=True)

    with private_flock(ipc_dir, "cross_framework_bridge.lock", blocking=False) as got_lock:
        if not got_lock:
            return {"status": "SKIPPED_LOCKED", "node_id": node_id}

        revela_targets = _collect_revela_targets(ipc_dir)
        skry_ms = _collect_skry_movescanner(ipc_dir)
        knowdit_count, knowdit_targets = _collect_knowdit_targets(ipc_dir)
        cvlm_info = _inspect_cvlm_honest(repo_root)
        movy_bus = _collect_movy_and_bus(ipc_dir, memory_dir)
        domain_info = _collect_domain_knowledge(memory_dir, repo_root)
        leontief_src, leontief_priors = _load_jetson_leontief_priors(ipc_dir)
        petri_closure = _run_petri_closure_queue_step(ipc_dir, petri_signatures)

        specs_path = prover_specs_dir or (ipc_dir.parent / "prover_specs")
        prover_specs_count = (
            sum(1 for p in specs_path.iterdir() if p.is_dir()) if specs_path.is_dir() else 0
        )

        # Combine targets by (protocol, module, fn) and track distinct orthogonal families
        family_hits: Dict[Tuple[str, str, str], set[str]] = {}
        for proto, mod, fn in revela_targets:
            family_hits.setdefault((proto, mod, fn), set()).add("revela_bytecode")
        for proto, mod, fn in knowdit_targets:
            family_hits.setdefault((proto, mod, fn), set()).add("knowdit_static")

        # Rank with defensive Sparse-Leontief + Event-Reset UCB (E1-Prior-Cap <= 0.20/(1+v), 0 synthetic pulls).
        # PKG165-T5: the persistent 4D MAP-Elites archive (10D Pareto front +
        # 15% novelty epsilon) feeds strictly bounded E1 priors into the SAME
        # registration path; elites never count as pulls and unmeasured
        # fitness dimensions stay 0.0 with explicit provenance.
        def _stable_bin(value: str, bins: int) -> int:
            return int(hashlib.sha256(value.encode("utf-8")).hexdigest()[:8], 16) % bins

        map_elites_archive = None
        map_elites_status = "DEFERRED:ARCHIVE_NOT_LOADED"
        archive_path = ipc_dir / "map_elites_archive.json"
        try:
            from src.sui_audit_workflow.map_elites_archive import MapElitesArchive, load_archive

            map_elites_archive = load_archive(archive_path)
            map_elites_status = "OK"
        except Exception as exc:
            map_elites_archive = None
            map_elites_status = f"DEFERRED:{type(exc).__name__}"

        # PKG165-T5/PKG167: the grounded eligibility sources are REAL
        # candidates themselves (prover counterexample / grounded SMT2
        # theorem) -- they enter the ranking with their evidence family so
        # the validation queue receives EXACTLY the grounded target(s).
        if grounded_eligibility is not None:
            for source in grounded_eligibility.get("sources") or ():
                if not isinstance(source, dict):
                    continue
                proto = str(source.get("protocol") or source.get("target") or "move-stdlib")
                module = str(source.get("module") or "").strip()
                function = str(source.get("function") or "").strip()
                if not module or not function:
                    continue
                family = (
                    "prover_counterexample"
                    if source.get("kind") == "prover_counterexample"
                    else "grounded_smt2_theorem"
                )
                family_hits.setdefault((proto, module, function), set()).add(family)

        bandit = EventResetUcbBandit(exploration_c=1.0)
        ranked: List[Dict[str, Any]] = []
        for (proto, mod, fn), fams in family_hits.items():
            key = f"{proto}::{mod}::{fn}"
            raw_lev = leontief_priors.get(key) or leontief_priors.get(f"{mod}::{fn}") or (0.04 * len(fams))
            me_cell: Optional[List[int]] = None
            me_elite_prior = 0.0
            me_novelty_prior = 0.0
            me_novel = False
            if map_elites_archive is not None:
                me_novel = key not in map_elites_archive.missions_4d
                # Stable behavioral niche across sweeps: (protocol, module,
                # function, family-depth). Novelty is a FITNESS objective
                # (novel_states) and ranking prior, NOT a cell dimension, so
                # repeated sweeps accumulate cell visits and decay the
                # bounded elite E1 prior exactly like the contract requires.
                me_cell = [
                    _stable_bin(proto, 16),
                    _stable_bin(mod, 16),
                    _stable_bin(fn, 16),
                    max(0, min(len(fams) - 1, 3)),
                ]
                cell_tuple = (me_cell[0], me_cell[1], me_cell[2], me_cell[3])
                cell_key = ",".join(str(i) for i in me_cell)
                me_visits = int(map_elites_archive.cell_eval_counts.get(cell_key, 0))
                me_elite_prior = map_elites_archive.e1_prior_for_cell(cell_tuple, visits=me_visits)
                me_novelty_prior = map_elites_archive.novelty_rank_prior(
                    1 if me_novel else 0, max(1, len(family_hits))
                )
            raw_lev_eff = max(float(raw_lev), float(me_elite_prior))
            prior = compute_defensive_leontief_prior(raw_lev_eff, visits=0)
            bandit.register_arm(key, package_digest=f"{proto}_cp{checkpoint}", adjoint_leverage=prior)
            ranked.append(
                {
                    "key": key,
                    "protocol": proto,
                    "module": mod,
                    "function": fn,
                    "families": sorted(fams),
                    "family_count": len(fams),
                    "e1_prior_clamped": round(prior, 6),
                    "ucb_score": round(bandit.score_arm(key), 6),
                    "map_elites_cell": me_cell,
                    "map_elites_elite_e1_prior": round(me_elite_prior, 6),
                    "map_elites_novel": me_novel,
                    "novelty_rank_prior": round(me_novelty_prior, 6),
                }
            )
        ranked.sort(key=lambda r: (r["family_count"], r["ucb_score"], r["key"]), reverse=True)

        # PKG165-T5: update the 4D grid + 10D Pareto front from the measured
        # bridge observables only (orthogonal family count, novelty per
        # mission, cross-family hops). No PTB commands, rewards or pulls are
        # invented here; unmeasured dimensions stay 0.0 with provenance.
        if map_elites_archive is not None:
            try:
                from src.sui_audit_workflow.map_elites_archive import (
                    MapElitesFitness,
                    MapElitesFitness10D,
                    ParetoTrace,
                    ParetoTrace10D,
                    save_archive,
                )

                for item in ranked:
                    cell = item["map_elites_cell"]
                    if cell is None:
                        continue
                    trace = ParetoTrace(
                        trace_id=f"XFW-ELITE-{item['key']}",
                        ptb_commands=[],
                        fitness=MapElitesFitness(
                            edge_coverage=int(item["family_count"]),
                            novel_states=1 if item["map_elites_novel"] else 0,
                            measured_dimensions=("edge_coverage", "novel_states"),
                        ),
                        scalar_score=float(item["e1_prior_clamped"]),
                        mission_id=str(item["key"]),
                    )
                    map_elites_archive.insert_candidate_4d(
                        (cell[0], cell[1], cell[2], cell[3]), trace
                    )
                    map_elites_archive.missions_4d[str(item["key"])] = [trace]
                    if int(item["family_count"]) >= 2:
                        map_elites_archive.insert_front_10d(ParetoTrace10D(
                            trace_id=f"XFW-10D-{item['key']}",
                            mission_id=str(item["key"]),
                            cross_protocol_chain="+".join(sorted(item["families"])),
                            ptb_commands=[],
                            fitness_10d=MapElitesFitness10D(
                                d1_edge_coverage=float(item["family_count"]),
                                d2_novel_states=1.0 if item["map_elites_novel"] else 0.0,
                                d7_cross_protocol_hops=1.0,
                                measured_dimensions=(
                                    "d1_edge_coverage", "d2_novel_states",
                                    "d7_cross_protocol_hops",
                                ),
                            ),
                            hypervolume_score=0.0,
                        ))
                save_archive(map_elites_archive, archive_path)
                map_elites_status = "OK"
            except Exception as exc:
                map_elites_status = f"DEFERRED:{type(exc).__name__}"
        # PKG165-T5 / PKG167-audit: bounded enqueue. When a grounded
        # eligibility set is supplied, ONLY targets with REAL grounded
        # evidence (published BYTECODE_GROUNDED_SMT2 theorems or prover
        # counterexamples) are enqueued; bare decompiler surfaces are
        # counted as ineligible and never flood the validation queue.
        ineligible_surfaces = 0
        if grounded_eligibility is not None:
            eligible_modules = set(grounded_eligibility.get("eligible_modules") or ())
            eligible_module_functions = {
                (str(pair[0]), str(pair[1]))
                for pair in (grounded_eligibility.get("eligible_module_functions") or ())
                if isinstance(pair, (list, tuple)) and len(pair) == 2
            }

            def _grounded_eligible(item: Dict[str, Any]) -> bool:
                if (str(item["module"]), str(item["function"])) in eligible_module_functions:
                    return True
                return str(item["module"]) in eligible_modules

            eligible_ranked = [item for item in ranked if _grounded_eligible(item)]
            ineligible_surfaces = len(ranked) - len(eligible_ranked)
            top_candidates = eligible_ranked[: max(0, int(max_enqueue))]
        else:
            top_candidates = ranked[: max(0, int(max_enqueue))]

        # Non-destructive additive writeback into LadybugDB + disjoint peer delta JSONL
        delta_records: List[Dict[str, Any]] = []
        now_iso = _utc_now_iso()
        for item in top_candidates:
            dig = hashlib.sha256(f"{item['key']}:{checkpoint}".encode("utf-8")).hexdigest()[:16]
            delta_records.append(
                {
                    "kind": "program_node",
                    "node_id": f"xfin::{item['protocol']}::{item['module']}::{item['function']}",
                    "module_id": f"{item['protocol']}::{item['module']}",
                    "function_name": item["function"],
                    "package_key": item["protocol"],
                    "move_package_digest": dig,
                    "abilities": [],
                    "imported_at": now_iso,
                    "describes_code_at": now_iso,
                    "modeled_effect_lag": 0,
                    "first_affected": 0,
                    "first_fixed": -1,
                    "content_digest": dig,
                    "is_stale": False,
                }
            )

        delta_path = peer_dir / f"ladybug_delta.{node_id}.jsonl"
        if delta_records:
            tmp_delta = delta_path.with_suffix(".jsonl.tmp")
            tmp_delta.write_text("\n".join(json.dumps(r) for r in delta_records) + "\n", encoding="utf-8")
            os.replace(str(tmp_delta), str(delta_path))

        lbug_status = "SKIPPED_NO_LBUG"
        lbug_merged = 0
        graph_sources = resolve_ladybug_first_sources(memory_dir, ipc_dir)
        lbug_path = Path(graph_sources["ladybug_db_path"])
        if lbug_path.exists() and delta_records and "kuzu" not in sys.modules:
            try:
                with private_flock(ipc_dir, "ladybug_writer.lock", blocking=False) as got_lb:
                    if got_lb:
                        from edge_memory.ladybug_graph_engine import LadybugGraphEngine

                        with LadybugGraphEngine(lbug_path, buffer_pool_mb=128, max_num_threads=2) as eng:
                            for rec in delta_records:
                                eng.upsert_program_node(rec)
                                lbug_merged += 1
                        lbug_status = "MERGED_OK"
                    else:
                        lbug_status = "SKIPPED_WRITER_BUSY"
            except Exception as exc:
                lbug_status = f"DEFERRED:{type(exc).__name__}"

        # Non-destructive INSERT OR IGNORE enqueue into IPC bus. Existing terminal
        # rows get exactly one legacy requeue only when updated_at_ms == created_at_ms,
        # the persisted marker used here for an as-yet-unrequeued legacy generation.
        # The requeue itself makes the timestamps diverge, and a later consumer
        # terminal update keeps them diverged, preventing an unchanged-terminal loop.
        # Further requeues require an explicitly new job_id/package-digest generation;
        # elapsed time alone is never treated as new evidence.
        # Only status, evidence_tier and updated_at_ms change; witness, reward,
        # oracle, claim, patched-control and all other history stays untouched.
        enqueued = 0
        requeued = 0
        deduped = 0
        bus_path = ipc_dir / "shadow_ipc_bus.sqlite3"
        if bus_path.is_file() and top_candidates:
            now_ms = int(time.time() * 1000)
            con = sqlite3.connect(str(bus_path), timeout=20.0)
            try:
                cols = {r[1] for r in con.execute("PRAGMA table_info(ipc_validation_queue)").fetchall()}
                if {"job_id", "target_protocol", "target_module", "target_function", "package_digest", "primary_tool", "primary_family"}.issubset(cols):
                    requeue_enabled = {
                        "status",
                        "evidence_tier",
                        "created_at_ms",
                        "updated_at_ms",
                        "claimed_by",
                        "patched_control_executed",
                    }.issubset(cols)
                    for item in top_candidates:
                        dig = hashlib.sha256(f"{item['key']}:{checkpoint}".encode("utf-8")).hexdigest()[:16]
                        job_id = f"XFW-{node_id}-{item['protocol']}-{item['module']}-{item['function']}-{dig[:8]}"
                        primary_fam = item["families"][0]
                        if primary_fam == "revela_bytecode":
                            primary_tool = "Revela"
                        elif primary_fam == "prover_counterexample":
                            primary_tool = "Sui_Move_Prover"
                        elif primary_fam == "grounded_smt2_theorem":
                            primary_tool = "Triple-SMT"
                        else:
                            primary_tool = "Knowdit"
                        cur = con.execute(
                            """INSERT OR IGNORE INTO ipc_validation_queue (
                                job_id, property_id, target_protocol, target_module, target_function,
                                package_digest, checkpoint, primary_tool, primary_family,
                                status, evidence_tier, bayes_confidence, created_at_ms, updated_at_ms
                            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', 'E1', 0.60, ?, ?)""",
                            (
                                job_id,
                                f"XFW_MULTI_{item['family_count']}",
                                item["protocol"],
                                item["module"],
                                item["function"],
                                dig,
                                int(checkpoint),
                                primary_tool,
                                primary_fam,
                                now_ms,
                                now_ms,
                            ),
                        )
                        if cur.rowcount > 0:
                            enqueued += 1
                            continue
                        if con.execute(
                            "SELECT 1 FROM ipc_validation_queue WHERE job_id = ?",
                            (job_id,),
                        ).fetchone() is None:
                            continue
                        deduped += 1
                        if not requeue_enabled:
                            continue
                        cur = con.execute(
                            """UPDATE ipc_validation_queue
                               SET status = 'PENDING', evidence_tier = 'E1',
                                   updated_at_ms = MAX(?, updated_at_ms + 1)
                               WHERE job_id = ?
                                 AND status IN ('UNPROVEN', 'FALSIFIED', 'TIMEOUT', 'TOOL_UNAVAILABLE')
                                 AND claimed_by IS NULL
                                 AND patched_control_executed = 0
                                 AND updated_at_ms = created_at_ms""",
                            (now_ms, job_id),
                        )
                        if cur.rowcount > 0:
                            requeued += 1
                    con.commit()
            finally:
                con.close()

        status_payload: Dict[str, Any] = {
            "schema_version": "pkg137-v1",
            "generated_at": now_iso,
            "node_id": node_id,
            "status": "OK",
            "defensive_only": True,
            "mainnet_tx_count": 0,
            "frameworks": {
                "revela_modules_scanned": len(revela_targets),
                "skry_movescanner": skry_ms,
                "knowdit_facts_count": knowdit_count,
                "certora_cvlm": cvlm_info,
                "movy_and_bus": movy_bus,
                "sui_prover_specs_count": prover_specs_count,
            },
            "domain_knowledge": domain_info,
            "leontief_source": leontief_src,
            "map_elites": {
                "status": map_elites_status,
                "archive_path": str(archive_path),
                **(
                    map_elites_archive.summary()
                    if map_elites_archive is not None
                    else {
                        "grid_cells_occupied": 0,
                        "pareto_front_10d_size": 0,
                        "total_evaluations": 0,
                        "novelty_epsilon_explore": 0.15,
                        "e1_prior_cap": 0.20,
                    }
                ),
                "productive_activation": False,
                "mainnet_tx_count": 0,
            },
            "petri_closure": petri_closure,
            "ladybug_status": lbug_status,
            "ladybug_merged_nodes": lbug_merged,
            "source_backend": graph_sources["source_backend"],
            "graph_sources": graph_sources_to_json(graph_sources),
            "graph_hint_policy": graph_sources["graph_hint_policy"],
            "delta_jsonl_path": str(delta_path),
            "candidates_ranked": len(ranked),
            "candidates_ineligible_surfaces": ineligible_surfaces,
            "candidates_enqueued_pending": enqueued,
            "candidates_requeued_pending": requeued,
            "candidates_deduped_existing": deduped,
            "top_candidates": top_candidates[:10],
        }
        try:
            from src.sui_audit_workflow.research_pilots_adapter import classify_telemetry_presence

            status_payload["telemetry_presence"] = classify_telemetry_presence(
                {
                    "revela_modules_scanned": len(revela_targets),
                    "knowdit_facts_count": knowdit_count,
                    "sui_prover_specs_count": prover_specs_count,
                    "ladybug_merged_nodes": lbug_merged,
                    "candidates_enqueued_pending": enqueued,
                    "candidates_requeued_pending": requeued,
                },
                (
                    "revela_modules_scanned",
                    "knowdit_facts_count",
                    "sui_prover_specs_count",
                    "ladybug_merged_nodes",
                    "candidates_enqueued_pending",
                    "candidates_requeued_pending",
                ),
            )
        except Exception as exc:
            status_payload["telemetry_presence"] = {"error": str(exc)}
        _atomic_write_json(ipc_dir / "cross_framework_bridge_status.json", status_payload)
        return status_payload


def main() -> int:
    parser = argparse.ArgumentParser(description="PKG-137 Cross-Framework Collaboration Bridge")
    parser.add_argument("--node-id", type=str, required=True)
    parser.add_argument("--ipc-dir", type=Path, default=Path("/srv/shadow/prod/ipc"))
    parser.add_argument("--memory-dir", type=Path, default=Path("/srv/shadow/prod/data/memory"))
    parser.add_argument("--prover-specs-dir", type=Path, default=None)
    parser.add_argument("--max-enqueue", type=int, default=12)
    parser.add_argument("--petri-signatures", default="", help="Digest/checkpoint-bound PKG163 Petri input JSON")
    args = parser.parse_args()

    res = run_cross_framework_bridge(
        node_id=args.node_id,
        ipc_dir=args.ipc_dir,
        memory_dir=args.memory_dir,
        prover_specs_dir=args.prover_specs_dir,
        max_enqueue=args.max_enqueue,
        petri_signatures=Path(args.petri_signatures) if args.petri_signatures else None,
    )
    print(json.dumps(res, indent=2))
    return 0 if res.get("status") in ("OK", "SKIPPED_LOCKED") else 1


if __name__ == "__main__":
    sys.exit(main())
