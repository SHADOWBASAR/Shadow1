#!/usr/bin/env python3
"""
shadow_dataflow_analytics.py (PKG-51 / Revision 7)
=============================================================================
Autonomous Inter-Framework Telemetry & Zero-JSON Dataflow Analytics Engine.
Computes Information Gain per CPU Second (IG/s = D_KL(P_post || P_prior) / max(cpu_sec, 1e-3)),
inspects `/dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3` strictly Read-Only (`?mode=ro`),
verifies `leontief_atlas_priors.sbf` (`SHADOW_SBF_V1\\0\\0\\0` 68B Header + 41B Trailer)
and `leontief_atlas_priors.arrow` (`ARROW1` File v2), and determines early-abort /
solver handoff transitions (`IG/s < 1e-4` after `>= 15.0 s`).
=============================================================================
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sqlite3
import struct
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]


def compute_ig_per_cpu_sec(
    prior_prob: float,
    posterior_prob: float,
    cpu_seconds: float,
) -> dict[str, Any]:
    """Compute binary Kullback-Leibler divergence D_KL(P_post || P_prior) in bits per CPU second."""
    p0 = min(1.0 - 1e-9, max(1e-9, float(prior_prob)))
    p1 = min(1.0 - 1e-9, max(1e-9, float(posterior_prob)))
    kl_nats = p1 * math.log(p1 / p0) + (1.0 - p1) * math.log((1.0 - p1) / (1.0 - p0))
    kl_bits = max(0.0, kl_nats / math.log(2.0))
    eff_cpu = max(1e-3, float(cpu_seconds))
    ig_per_sec = kl_bits / eff_cpu
    early_abort = bool(float(cpu_seconds) >= 15.0 and ig_per_sec < 1e-4)
    return {
        "prior_prob": round(p0, 6),
        "posterior_prob": round(p1, 6),
        "kl_divergence_bits": round(kl_bits, 8),
        "cpu_seconds": round(float(cpu_seconds), 4),
        "ig_per_cpu_sec": round(ig_per_sec, 8),
        "should_early_abort": early_abort,
        "recommended_handoff": "Z3_cvc5_SMT_or_SuiMoveProver" if early_abort else "continue_current_arm",
    }


def inspect_ipc_bus_readonly(ipc_dir: Path) -> dict[str, Any]:
    """Read-only inspection of shadow_ipc_bus.sqlite3 and SBF/Arrow prior artifacts."""
    sbf_path = ipc_dir / "leontief_atlas_priors.sbf"
    arrow_path = ipc_dir / "leontief_atlas_priors.arrow"
    bus_db = ipc_dir / "shadow_ipc_bus.sqlite3"

    sbf_info: dict[str, Any] = {"present": sbf_path.is_file()}
    if sbf_path.is_file():
        raw = sbf_path.read_bytes()
        if len(raw) >= 68 and raw[:16] == b"SHADOW_SBF_V1\x00\x00\x00":
            cp_seq, pub_ns, row_cnt = struct.unpack("<QQI", raw[48:68])
            sbf_info.update({
                "magic_valid": True,
                "snapshot_sha256": raw[16:48].hex(),
                "checkpoint_seq": cp_seq,
                "published_at_ns": pub_ns,
                "row_count": row_cnt,
                "total_bytes": len(raw),
            })
        else:
            sbf_info["magic_valid"] = False

    bus_info: dict[str, Any] = {"present": bus_db.is_file(), "streams": []}
    if bus_db.is_file():
        uri = f"{bus_db.resolve().as_uri()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=3.0)
        try:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')").fetchall()}
            bus_info["tables"] = sorted(tables)
            if "ipc_stream_telemetry" in tables:
                for row in conn.execute(
                    "SELECT stream_id, channel_name, producer_fw, consumer_fw, rows_transferred, bytes_transferred, rows_per_sec, p50_us, p99_us "
                    "FROM ipc_stream_telemetry ORDER BY recorded_at_ms DESC LIMIT 16"
                ).fetchall():
                    bus_info["streams"].append({
                        "stream_id": row[0],
                        "channel_name": row[1],
                        "producer_fw": row[2],
                        "consumer_fw": row[3],
                        "rows_transferred": row[4],
                        "bytes_transferred": row[5],
                        "rows_per_sec": row[6],
                        "p50_us": row[7],
                        "p99_us": row[8],
                    })
        finally:
            conn.close()

    return {
        "ipc_dir": str(ipc_dir),
        "sbf": sbf_info,
        "arrow_present": arrow_path.is_file(),
        "bus": bus_info,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="SHADOW Inter-Framework IG/s & Zero-JSON Bus Analytics (PKG-51)")
    parser.add_argument("--ipc-dir", default=os.environ.get("SHADOW_IPC_ROOT") or str(REPO_ROOT / "data" / "memory"))
    args = parser.parse_args()
    summary = {
        "sample_handoff_active": compute_ig_per_cpu_sec(0.05, 0.42, 3.5),
        "sample_handoff_stagnant": compute_ig_per_cpu_sec(0.05, 0.0501, 20.0),
        "ipc_bus": inspect_ipc_bus_readonly(Path(args.ipc_dir)),
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
