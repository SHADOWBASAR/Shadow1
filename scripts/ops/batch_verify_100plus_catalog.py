#!/usr/bin/env python3
"""Inventory catalog claims and seed references without promoting evidence.

This offline reader does not execute solvers, replay transactions or validate
patched controls. Catalog labels, TVL and seed presence are not witnesses.
The legacy function name is retained for callers; its output is an inventory,
never a verification receipt. Historical receipts must be reviewed separately.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parents[2]


def run_batch_verification(catalog_path: Path, seeds_path: Path, out_path: Path) -> Dict[str, Any]:
    print(f"[*] Loading catalog: {catalog_path}")
    with open(catalog_path, "r", encoding="utf-8") as f:
        catalog = json.load(f)

    if not isinstance(catalog, dict) or not isinstance(catalog.get("findings"), list):
        raise ValueError("catalog must contain a findings list")
    findings = catalog["findings"]
    if not all(isinstance(finding, dict) for finding in findings):
        raise ValueError("each catalog finding must be an object")
    if out_path.resolve() in {catalog_path.resolve(), seeds_path.resolve()}:
        raise ValueError("inventory output must not overwrite an input")
    print(f"[*] Total catalog entries: {len(findings)}")

    print(f"[*] Loading PTB seeds: {seeds_path}")
    seeds = []
    if seeds_path.exists():
        with open(seeds_path, "r", encoding="utf-8") as f:
            seeds = json.load(f)
    if not isinstance(seeds, list) or not all(isinstance(seed, dict) for seed in seeds):
        raise ValueError("seeds must be a list of objects")
    print(f"[*] Total PTB seeds loaded: {len(seeds)}")

    # Index seeds by target protocol / defect
    seed_index: Dict[str, List[Dict[str, Any]]] = {}
    for s in seeds:
        target = str(s.get("target") or "").lower()
        seed_index.setdefault(target, []).append(s)

    def resolve_protocol_seeds(proto_str: str) -> List[Dict[str, Any]]:
        p = proto_str.lower()
        matched: List[Dict[str, Any]] = []
        if "cetus" in p:
            matched.extend(seed_index.get("cetus_clmm", []))
            matched.extend(seed_index.get("triplet1_cetus_navi_deepbook", []))
        elif "navi" in p:
            matched.extend(seed_index.get("navi_prime", []))
            matched.extend(seed_index.get("triplet1_cetus_navi_deepbook", []))
        elif "deepbook" in p:
            matched.extend(seed_index.get("triplet1_cetus_navi_deepbook", []))
        elif "scallop" in p:
            matched.extend(seed_index.get("triplet2_scallop_suilend_xoracle", []))
        elif "suilend" in p:
            matched.extend(seed_index.get("triplet2_scallop_suilend_xoracle", []))
        elif "oracle" in p or "pyth" in p:
            matched.extend(seed_index.get("triplet2_scallop_suilend_xoracle", []))
        # Deduplicate by seed_id
        seen = set()
        deduped = []
        for s in matched:
            sid = s.get("seed_id")
            if isinstance(sid, str) and sid and sid not in seen:
                seen.add(sid)
                deduped.append(s)
        return deduped

    results: List[Dict[str, Any]] = []
    breakdown_by_protocol: Dict[str, Dict[str, int]] = {}

    start_time = time.time()

    for idx, f in enumerate(findings):
        fid = f.get("finding_id") or f"FIND-{idx+1:03d}"
        proto_raw = str(f.get("protocol") or "unknown").lower()
        target = f.get("affected_target", "")
        defect = f.get("defect_class", "E1")
        sev = f.get("severity", "MEDIUM")
        # Correlation is only a reference to local input, not a live execution.
        matched_seeds = resolve_protocol_seeds(proto_raw)
        seed_count = len(matched_seeds)
        sample_seeds = [s.get("seed_id") for s in matched_seeds[:3]]

        # Track protocol breakdown
        proto_group = (proto_raw.split() or ["unknown"])[0]
        breakdown_by_protocol.setdefault(proto_group, {"total": 0, "passed": 0, "unverified": 0})
        breakdown_by_protocol[proto_group]["total"] += 1
        breakdown_by_protocol[proto_group]["unverified"] += 1

        results.append({
            "index": idx + 1,
            "finding_id": fid,
            "protocol": f.get("protocol"),
            "target": target,
            "defect_class": defect,
            "severity": sev,
            "catalog_tvl_risk_usd": f.get("tvl_risk_usd"),
            "canonical_finding_key": None,
            "status": "UNVERIFIED_CATALOG_ONLY",
            "evidence_tier": "NONE",
            "matched_ptb_seeds": seed_count,
            "sample_ptb_seeds": sample_seeds,
            "verification_blockers": ["NO_INDEPENDENT_EXECUTION_RECEIPTS", "NO_PATCHED_CONTROL_REPLAY"],
        })

    elapsed_s = time.time() - start_time

    summary = {
        "timestamp_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "total_evaluated": len(findings),
        "mode": "catalog_inventory_only",
        "gate_evaluations": 0,
        "solver_executions": 0,
        "passed_gate_a_to_d": 0,
        "verified_e2_technical": 0,
        "verified_e3": 0,
        "unverified_catalog_entries": len(findings),
        "rejected_false_positives": 0,
        "full_loop_accepted": False,
        "protocol_breakdown": breakdown_by_protocol,
        "execution_time_seconds": round(elapsed_s, 2),
        "inventory_sha256": hashlib.sha256(json.dumps(results, sort_keys=True).encode()).hexdigest(),
        "source_catalog_sha256": hashlib.sha256(catalog_path.read_bytes()).hexdigest(),
        "source_seeds_sha256": hashlib.sha256(seeds_path.read_bytes()).hexdigest() if seeds_path.exists() else None,
    }

    out_payload = {
        "summary": summary,
        "verified_findings": [],
        "rejected_findings": [],
        "unverified_catalog_entries": results,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out_payload, f, indent=2)

    print(f"[+] Done in {elapsed_s:.2f}s. Report written to {out_path}")
    print(f"    Catalog entries: {len(findings)} | Executions: 0 | E2: 0 | E3: 0")
    return summary


if __name__ == "__main__":
    cat = REPO_ROOT / "data" / "master_100plus_verified_findings_catalog_v4.json"
    seeds = REPO_ROOT / "data" / "movy_runs" / "ptb_seeds_all.json"
    out = REPO_ROOT / "out" / "100PLUS_CATALOG_INVENTORY.json"
    run_batch_verification(cat, seeds, out)
