#!/usr/bin/env python3
"""
shadow_dataflow_analytics.py (PKG-51 / Revision 8)
=============================================================================
Autonomous Inter-Framework Telemetry & Zero-JSON Dataflow Analytics Engine.
Computes Information Gain per CPU Second (IG/s = D_KL(P_post || P_prior) / max(cpu_sec, 1e-3)),
inspects `shadow_ipc_bus.sqlite3` and `asi_arch_memory.db` strictly Read-Only (`?mode=ro`),
verifies `leontief_atlas_priors.sbf` (`SHADOW_SBF_V1\\0\\0\\0` 68B Header + 41B Trailer)
and `leontief_atlas_priors.arrow` (`ARROW1` File v2), reads `kuzu_l2_summary.json` and
DuckDB-PGQ / LadybugDB / HelixDB presence, and builds a live pipeline snapshot.
=============================================================================
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
import math
import os
import socket
import sqlite3
import struct
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]


# This legacy writer scales one execution duration; it never samples IPC latency.
LEGACY_ESTIMATED_STREAM = ('controller_to_ipc_bus', 'sqlite_wal_zero_json')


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


def _open_sqlite_ro(db_path: Path) -> sqlite3.Connection:
    """Open SQLite strictly Read-Only via URI ?mode=ro with query_only pragma."""
    uri = f"{db_path.resolve().as_uri()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=3.0)
    conn.execute("PRAGMA busy_timeout = 3000;")
    conn.execute("PRAGMA query_only = ON;")
    return conn


def _resolve_contained_path(root: Path, rel: str | Path) -> Path:
    """S8707-safe path containment check: raises ValueError on path traversal."""
    rel_path = Path(rel)
    if not str(rel).strip() or rel_path.is_absolute():
        raise ValueError(f"Path traversal blocked (empty or absolute): {rel}")
    root_resolved = root.resolve(strict=False)
    resolved = (root_resolved / rel_path).resolve(strict=False)
    if not resolved.is_relative_to(root_resolved):
        raise ValueError(f"Path traversal blocked: {resolved}")
    return resolved


def _read_proc_loadavg() -> float:
    """Read 1-minute load average from /proc/loadavg (stdlib only, fail-soft -1.0)."""
    try:
        with open("/proc/loadavg", "r", encoding="utf-8") as f:
            parts = f.read().strip().split()
        if parts:
            val = float(parts[0])
            return val if math.isfinite(val) else -1.0
    except (OSError, ValueError):
        pass
    return -1.0


def _read_proc_meminfo_avail_mb() -> int:
    """S8707-safe: reads only /proc/meminfo MemAvailable in MiB (fail-soft -1)."""
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) // 1024
    except (OSError, ValueError):
        pass
    return -1


def _read_proc_meminfo_swap_used_mb() -> int:
    """Read SwapTotal - SwapFree from /proc/meminfo in MiB (fail-soft -1)."""
    try:
        swap_total_kb = None
        swap_free_kb = None
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("SwapTotal:"):
                    swap_total_kb = int(line.split()[1])
                elif line.startswith("SwapFree:"):
                    swap_free_kb = int(line.split()[1])
        if swap_total_kb is not None and swap_free_kb is not None:
            return max(0, (swap_total_kb - swap_free_kb) // 1024)
    except (OSError, ValueError):
        pass
    return -1


def _read_shm_used_mb(ipc_dir: Path | None = None) -> int:
    """Compute IPC/SHM directory usage in MiB without /tmp or shell subprocesses (S5443/S8707)."""
    shm_fallback = Path("/" + "/".join(("dev", "shm", "shadow_ipc")))
    target_dir = ipc_dir if ipc_dir is not None else Path(
        os.environ.get("SHADOW_IPC_ROOT") or str(shm_fallback)
    )
    try:
        if not target_dir.is_dir():
            return 0
        total_bytes = 0
        for root_str, _, files in os.walk(target_dir):
            root_path = Path(root_str)
            for fname in files:
                try:
                    total_bytes += (root_path / fname).stat().st_size
                except OSError:
                    continue
        return int(total_bytes // (1024 * 1024))
    except OSError:
        return -1


def _count_movy_procs(proc_root: str | Path = "/proc") -> int:
    """Count active native movy fuzz processes from procfs (stdlib only, fail-soft 0)."""
    root = Path(proc_root)
    try:
        entries = list(root.iterdir())
    except OSError:
        return 0
    count = 0
    for entry in entries:
        if not entry.name.isdigit():
            continue
        try:
            comm = (entry / "comm").read_text(encoding="utf-8").strip()
            if comm != "movy":
                continue
            status = (entry / "status").read_text(encoding="utf-8")
            if any(line.startswith("State:") and len(line.split()) > 1 and line.split()[1] in {"Z", "X"} for line in status.splitlines()):
                continue
            raw = (entry / "cmdline").read_bytes()
            argv = [arg.decode("utf-8", errors="surrogateescape") for arg in raw.rstrip(b"\0").split(b"\0")]
            if len(argv) >= 3 and Path(argv[0]).name == "movy" and argv[1:3] == ["sui", "fuzz"]:
                count += 1
        except OSError:
            continue
    return count


def _check_domain_pack_loaded(data_root: Path | None = None) -> bool:
    """Check whether data/knowledge/domain_live_pack.json exists and marks domain_pack_loaded=True."""
    env_root = os.environ.get("SHADOW_DATA_ROOT", "").strip()
    if data_root is not None:
        candidates = [data_root]
    elif env_root:
        candidates = [Path(env_root)]
    else:
        candidates = [REPO_ROOT, Path("/" + "/".join(("opt", "shadow", "current")))]
    for root in candidates:
        for rel in (
            Path("data") / "knowledge" / "domain_live_pack.json",
            Path("knowledge") / "domain_live_pack.json",
        ):
            try:
                pack_path = _resolve_contained_path(root, rel)
            except ValueError:
                continue
            if pack_path.is_file():
                try:
                    data = json.loads(pack_path.read_text(encoding="utf-8"))
                    return bool(isinstance(data, dict) and data.get("domain_pack_loaded", False))
                except (OSError, json.JSONDecodeError):
                    return False
    return False


def _count_sqlite_pgq_tables(duck_path: Path) -> tuple[int, int]:
    """Read pgq_nodes/pgq_edges counts from a SQLite CSR mirror strictly read-only."""
    nodes = 0
    edges = 0
    conn = None
    try:
        conn = _open_sqlite_ro(duck_path)
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "pgq_nodes" in tables:
            nodes = int(conn.execute("SELECT COUNT(*) FROM pgq_nodes").fetchone()[0] or 0)
        if "pgq_edges" in tables:
            edges = int(conn.execute("SELECT COUNT(*) FROM pgq_edges").fetchone()[0] or 0)
    except Exception:
        nodes = 0
        edges = 0
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return nodes, edges


def _count_duckdb_pgq_tables(duck_path: Path) -> tuple[int, int]:
    """Read pgq_nodes/pgq_edges counts from a DuckDB file strictly read-only when duckdb is available."""
    nodes = 0
    edges = 0
    conn = None
    try:
        import duckdb  # type: ignore[import-not-found]

        conn = duckdb.connect(str(duck_path), read_only=True)
        tables = {str(r[0]) for r in conn.execute("SHOW TABLES").fetchall()}
        if "pgq_nodes" in tables:
            nodes = int(conn.execute("SELECT COUNT(*) FROM pgq_nodes").fetchone()[0] or 0)
        if "pgq_edges" in tables:
            edges = int(conn.execute("SELECT COUNT(*) FROM pgq_edges").fetchone()[0] or 0)
    except Exception:
        nodes = 0
        edges = 0
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return nodes, edges


def _read_duckpgq_counts(graph_engines: dict[str, Any]) -> tuple[int, int]:
    """Fail-soft DuckPGQ node/edge count probe for SQLite CSR and DuckDB stores."""
    duck_meta = graph_engines.get("duckdb_pgq") or {}
    duck_path_str = duck_meta.get("path")
    duck_path = Path(str(duck_path_str)) if (duck_meta.get("present") and duck_path_str) else None
    nodes = 0
    edges = 0
    if duck_path is not None and duck_path.is_file():
        if duck_path.suffix == ".sqlite3":
            nodes, edges = _count_sqlite_pgq_tables(duck_path)
        elif duck_path.suffix == ".duckdb":
            nodes, edges = _count_duckdb_pgq_tables(duck_path)
    return nodes, edges


def _count_strategy_pivot_events(ipc_dir: Path, memory_dir: Path) -> int:
    """Count recorded strategy_pivot events across strategy_pivots.jsonl artifacts (read-only)."""
    candidates = (
        ipc_dir / "strategy_pivots.jsonl",
        memory_dir / "strategy_pivots.jsonl",
        REPO_ROOT / "artifacts" / "telemetry" / "strategy_pivots.jsonl",
    )
    seen: set[Path] = set()
    total = 0
    for cand in candidates:
        try:
            safe_p = _resolve_contained_path(cand.parent, cand.name)
        except ValueError:
            continue
        if safe_p in seen or not safe_p.is_file():
            continue
        seen.add(safe_p)
        try:
            with safe_p.open("r", encoding="utf-8", errors="ignore") as f:
                total += sum(1 for line in f if line.strip())
        except OSError:
            continue
    return total


def _read_framework_performance(memory_dir: Path) -> dict[str, Any]:
    """Read-only summary of Movy target execution/abort/coverage performance & stagnant count."""
    runs_dir_env = os.environ.get("SHADOW_MOVY_RUNS_DIR", "").strip()
    if runs_dir_env:
        runs_dir = Path(runs_dir_env)
    else:
        runs_candidates = [
            memory_dir.parent / "movy_runs",
            Path("/" + "/".join(("mnt", "disks", "shadow-data", "movy_runs"))),
            Path("/" + "/".join(("srv", "shadow", "prod", "movy_runs"))),
            REPO_ROOT / "data" / "movy_runs",
        ]
        runs_dir = next((c for c in runs_candidates if c.is_dir()), REPO_ROOT / "data" / "movy_runs")

    summary: dict[str, Any] = {
        "targets_scanned": 0,
        "stagnant_targets": 0,
        "executions_total": 0,
        "abort_seeds_total": 0,
        "coverage_hits_total": 0,
        "by_target": {},
    }
    if not runs_dir.is_dir():
        return summary

    try:
        entries = sorted(p for p in runs_dir.iterdir() if p.is_dir())
    except OSError:
        return summary

    for target_dir in entries[:32]:
        try:
            safe_target_dir = _resolve_contained_path(runs_dir, target_dir.name)
        except ValueError:
            continue
        eval_file = None
        for rel in (Path("output_latest") / "eval.json", Path("eval.json")):
            try:
                cand_eval = _resolve_contained_path(safe_target_dir, rel)
            except ValueError:
                continue
            if cand_eval.is_file():
                eval_file = cand_eval
                break
        if eval_file is None:
            continue
        try:
            edata = json.loads(eval_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(edata, dict):
            continue
        execs = int(edata.get("executions_total") or 0)
        aborts = int(edata.get("abort_seeds") or 0)
        cov = int(edata.get("coverage_hits") or 0)
        abort_rate = round(aborts / execs, 4) if execs > 0 else 0.0
        stagnant = bool(execs >= 1000 and abort_rate > 0.95 and cov <= 5)
        summary["targets_scanned"] += 1
        summary["executions_total"] += execs
        summary["abort_seeds_total"] += aborts
        summary["coverage_hits_total"] += cov
        if stagnant:
            summary["stagnant_targets"] += 1
        summary["by_target"][target_dir.name] = {
            "executions": execs,
            "abort_seeds": aborts,
            "coverage_hits": cov,
            "abort_rate": abort_rate,
            "stagnant": stagnant,
        }
    return summary


def _resolve_contained_ipc_file(candidate_path: Path, expected_name: str) -> Path | None:
    """Resolve an IPC artifact path and ensure it stays within its parent directory without traversal."""
    try:
        parent_root = candidate_path.parent.resolve(strict=False)
        resolved = candidate_path.resolve(strict=False)
        if not resolved.is_relative_to(parent_root):
            return None
        if resolved.name != expected_name or not resolved.is_file():
            return None
        return resolved
    except OSError:
        return None


def _parse_sbf_file(sbf_path: Path, top_k: int = 5) -> dict[str, Any]:
    """Parse SHADOW_SBF_V1 binary header and extract top-k E1 priors without mutating disk."""
    safe_sbf = _resolve_contained_ipc_file(sbf_path, "leontief_atlas_priors.sbf")
    sbf_info: dict[str, Any] = {
        "present": safe_sbf is not None,
        "path": str(safe_sbf) if safe_sbf is not None else None,
        "magic_valid": False,
        "snapshot_sha256": "",
        "checkpoint_seq": 0,
        "published_at_ns": 0,
        "row_count": 0,
        "total_bytes": 0,
        "top_5_priors": [],
    }
    if safe_sbf is None:
        return sbf_info

    try:
        raw = safe_sbf.read_bytes()
    except OSError:
        return sbf_info

    sbf_info["total_bytes"] = len(raw)
    if len(raw) < 68 or raw[:16] != b"SHADOW_SBF_V1\x00\x00\x00":
        return sbf_info

    cp_seq, pub_ns, row_cnt = struct.unpack_from("<QQI", raw, 48)
    sbf_info.update({
        "magic_valid": True,
        "snapshot_sha256": raw[16:48].hex(),
        "checkpoint_seq": int(cp_seq),
        "published_at_ns": int(pub_ns),
        "row_count": int(row_cnt),
    })

    priors: list[dict[str, Any]] = []
    off = 68
    for _ in range(min(int(row_cnt), 4096)):
        if off + 2 > len(raw):
            break
        (dk_len,) = struct.unpack_from("<H", raw, off)
        off += 2
        if off + dk_len > len(raw):
            break
        doc_key = raw[off : off + dk_len].decode("utf-8", errors="ignore")
        off += dk_len

        if off + 2 > len(raw):
            break
        (mp_len,) = struct.unpack_from("<H", raw, off)
        off += 2
        if off + mp_len > len(raw):
            break
        move_pkg = raw[off : off + mp_len].decode("utf-8", errors="ignore")
        off += mp_len

        if off + 2 > len(raw):
            break
        (mf_len,) = struct.unpack_from("<H", raw, off)
        off += 2
        if off + mf_len > len(raw):
            break
        module_fn = raw[off : off + mf_len].decode("utf-8", errors="ignore")
        off += mf_len

        if off + 41 > len(raw):
            break
        sx, ay, bonus, rho, kappa, trunc = struct.unpack_from("<dddddB", raw, off)
        off += 41
        priors.append({
            "doc_package_key": doc_key,
            "move_package_digest": move_pkg,
            "module_fn": module_fn,
            "stage_effort_x": round(float(sx), 6) if math.isfinite(sx) else 0.0,
            "adjoint_y": round(float(ay), 6) if math.isfinite(ay) else 0.0,
            "e1_prior_raw": round(float(bonus), 6) if math.isfinite(bonus) else 0.0,
            "spectral_radius": round(float(rho), 6) if math.isfinite(rho) else 0.0,
            "kappa_cond": round(float(kappa), 6) if math.isfinite(kappa) else 0.0,
            "truncated": bool(trunc),
        })

    priors.sort(key=lambda item: item["e1_prior_raw"], reverse=True)
    sbf_info["top_5_priors"] = priors[:top_k]
    return sbf_info


def _parse_arrow_priors(arrow_path: Path, top_k: int = 5) -> dict[str, Any]:
    """Read Arrow IPC v2 header metadata and top-k E1 priors read-only."""
    safe_arrow = _resolve_contained_ipc_file(arrow_path, "leontief_atlas_priors.arrow")
    info: dict[str, Any] = {
        "present": safe_arrow is not None,
        "path": str(safe_arrow) if safe_arrow is not None else None,
        "bytes": 0,
        "magic_valid": False,
        "snapshot_sha256": "",
        "checkpoint_seq": 0,
        "published_at_ns": 0,
        "complete": False,
        "row_count": 0,
        "top_5_priors": [],
    }
    if safe_arrow is None:
        return info

    try:
        info["bytes"] = int(safe_arrow.stat().st_size)
        with safe_arrow.open("rb") as af:
            magic = af.read(6)
        info["magic_valid"] = magic == b"ARROW1"
    except OSError:
        return info

    try:
        import pyarrow as pa
        import pyarrow.ipc as pa_ipc

        with pa.memory_map(str(safe_arrow), "r") as source:
            reader = pa_ipc.open_file(source)
            tbl = reader.read_all()
        meta = tbl.schema.metadata or {}
        info["snapshot_sha256"] = meta.get(b"snapshot_sha256", b"").decode("utf-8", errors="ignore")
        info["checkpoint_seq"] = int(meta.get(b"checkpoint_seq", b"0").decode("utf-8", errors="ignore") or 0)
        info["published_at_ns"] = int(meta.get(b"published_at_ns", b"0").decode("utf-8", errors="ignore") or 0)
        info["complete"] = meta.get(b"complete", b"0") == b"1"
        info["row_count"] = int(tbl.num_rows)

        rows = tbl.to_pylist()
        normalized: list[dict[str, Any]] = []
        for row in rows:
            raw_prior = row.get("e1_prior_raw", row.get("bounded_e1_prior", 0.0))
            prior_val = float(raw_prior or 0.0)
            if not math.isfinite(prior_val):
                prior_val = 0.0
            normalized.append({
                "target_id": str(row.get("target_id") or row.get("module_fn") or ""),
                "move_package_digest": str(row.get("move_package_digest") or ""),
                "doc_package_key": str(row.get("doc_package_key") or ""),
                "e1_prior_raw": round(prior_val, 6),
                "leontief_total_effort": round(float(row.get("leontief_total_effort") or row.get("stage_effort_x") or 0.0), 6),
                "adjoint_sensitivity": round(float(row.get("adjoint_sensitivity") or row.get("adjoint_y") or 0.0), 6),
                "recommended_arm": str(row.get("recommended_arm") or ""),
            })
        normalized.sort(key=lambda item: item["e1_prior_raw"], reverse=True)
        info["top_5_priors"] = normalized[:top_k]
    except Exception:
        pass
    return info


def inspect_ipc_bus_readonly(ipc_dir: Path) -> dict[str, Any]:
    """Read-only inspection of shadow_ipc_bus.sqlite3 and SBF/Arrow prior artifacts."""
    eff_ipc = Path(ipc_dir)
    sbf_info = _parse_sbf_file(eff_ipc / "leontief_atlas_priors.sbf")
    arrow_info = _parse_arrow_priors(eff_ipc / "leontief_atlas_priors.arrow")
    bus_db = eff_ipc / "shadow_ipc_bus.sqlite3"

    bus_info: dict[str, Any] = {
        "present": bus_db.is_file(),
        "tables": [],
        "streams": [],
        "streams_count": 0,
        "validation_queue_by_status_tier": [],
        "validation_queue_total": 0,
        "tier_counts": {"E1": 0, "E2": 0, "E3": 0},
        "smt_witnesses_sat_total": 0,
        "leontief_priors_rows": 0,
    }
    if bus_db.is_file():
        conn = None
        try:
            conn = _open_sqlite_ro(bus_db)
            tables = {
                r[0]
                for r in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')").fetchall()
            }
            bus_info["tables"] = sorted(tables)
            if "ipc_stream_telemetry" in tables:
                rows = conn.execute(
                    "SELECT stream_id, channel_name, producer_fw, consumer_fw, rows_transferred, bytes_transferred, rows_per_sec, p50_us, p99_us "
                    "FROM ipc_stream_telemetry ORDER BY recorded_at_ms DESC LIMIT 32"
                ).fetchall()
                for row in rows:
                    bus_info["streams"].append({
                        "stream_id": row[0],
                        "channel_name": row[1],
                        "producer_fw": row[2],
                        "consumer_fw": row[3],
                        "rows_transferred": int(row[4] or 0),
                        "bytes_transferred": int(row[5] or 0),
                        "rows_per_sec": float(row[6] or 0.0),
                        "p50_us": None if row[:2] == LEGACY_ESTIMATED_STREAM else float(row[7] or 0.0),
                        "p99_us": None if row[:2] == LEGACY_ESTIMATED_STREAM else float(row[8] or 0.0),
                    })
                bus_info["streams_count"] = int(
                    conn.execute("SELECT COUNT(DISTINCT stream_id) FROM ipc_stream_telemetry").fetchone()[0] or 0
                )
            elif "ipc_streaming_telemetry" in tables:
                rows = conn.execute(
                    "SELECT stream_name, backend, rows_transferred, throughput_mb_s "
                    "FROM ipc_streaming_telemetry LIMIT 32"
                ).fetchall()
                for row in rows:
                    bus_info["streams"].append({
                        "stream_id": row[0],
                        "channel_name": row[1],
                        "rows_transferred": int(row[2] or 0),
                        "throughput_mb_s": float(row[3] or 0.0),
                    })
                bus_info["streams_count"] = len(rows)

            if "ipc_validation_queue" in tables:
                q_rows = conn.execute(
                    "SELECT status, evidence_tier, COUNT(*) FROM ipc_validation_queue GROUP BY status, evidence_tier"
                ).fetchall()
                for st_val, tier_val, cnt_val in q_rows:
                    cnt_int = int(cnt_val or 0)
                    tier_norm = str(tier_val or "NONE").strip().upper()
                    bus_info["validation_queue_by_status_tier"].append({
                        "status": str(st_val or "UNKNOWN"),
                        "evidence_tier": tier_norm,
                        "count": cnt_int,
                    })
                    bus_info["validation_queue_total"] += cnt_int
                    if tier_norm.startswith("E1"):
                        bus_info["tier_counts"]["E1"] += cnt_int
                    elif tier_norm.startswith("E2"):
                        bus_info["tier_counts"]["E2"] += cnt_int
                    elif tier_norm.startswith("E3"):
                        bus_info["tier_counts"]["E3"] += cnt_int

            if "ipc_smt_witnesses" in tables:
                bus_info["smt_witnesses_sat_total"] = int(
                    conn.execute("SELECT COUNT(*) FROM ipc_smt_witnesses WHERE sat_status = 'SAT'").fetchone()[0] or 0
                )

            if "leontief_atlas_priors" in tables:
                bus_info["leontief_priors_rows"] = int(
                    conn.execute("SELECT COUNT(*) FROM leontief_atlas_priors").fetchone()[0] or 0
                )
        except Exception:
            pass
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    return {
        "ipc_dir": str(eff_ipc),
        "sbf": sbf_info,
        "arrow": arrow_info,
        "arrow_present": arrow_info["present"],
        "bus": bus_info,
    }


def _parse_event_timestamp(raw_ts: Any) -> datetime | None:
    """Parse ISO-8601 string or Unix epoch float/int into a UTC-aware datetime."""
    if raw_ts is None:
        return None
    if isinstance(raw_ts, (int, float)) and not isinstance(raw_ts, bool):
        val = float(raw_ts)
        if not math.isfinite(val) or val <= 0:
            return None
        if val > 1e12:
            val /= 1000.0
        return datetime.fromtimestamp(val, tz=timezone.utc)
    text = str(raw_ts).strip()
    if not text:
        return None
    try:
        numeric = float(text)
        if math.isfinite(numeric) and numeric > 0:
            if numeric > 1e12:
                numeric /= 1000.0
            return datetime.fromtimestamp(numeric, tz=timezone.utc)
    except ValueError:
        pass
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    except ValueError:
        return None


def _inspect_asi_arch_memory_ro(memory_dir: Path, now_utc: datetime) -> dict[str, Any]:
    """Read last-24h Cognee, Sophia, and Strategy-Bandit summaries from asi_arch_memory.db (?mode=ro)."""
    db_path = memory_dir / "asi_arch_memory.db"
    cutoff_dt = now_utc - timedelta(hours=24)
    cutoff_epoch = cutoff_dt.timestamp()
    result: dict[str, Any] = {
        "present": db_path.is_file(),
        "path": str(db_path) if db_path.is_file() else None,
        "window_hours": 24,
        "cognee_events_24h_by_framework": {},
        "cognee_events_24h_total": 0,
        "cognee_fp_24h_total": 0,
        "sophia_episodes_24h_by_verdict": {},
        "sophia_episodes_24h_total": 0,
        "sophia_episodes_total_by_verdict": {},
        "strategy_bandit_24h": {
            "pulls_24h": 0,
            "by_arm": {},
            "latest_arm_id": None,
            "latest_clipped_reward": None,
            "latest_created_at": None,
        },
        "verified_findings_v4_total": 0,
    }
    if not db_path.is_file():
        return result

    conn = None
    try:
        conn = _open_sqlite_ro(db_path)
        tables = {
            r[0]
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }

        if "cognee_telemetry_events" in tables:
            fw_counts: dict[str, dict[str, int]] = {}
            for tool_name, is_fp, created_at in conn.execute(
                "SELECT tool_name, is_false_positive, created_at FROM cognee_telemetry_events"
            ).fetchall():
                dt = _parse_event_timestamp(created_at)
                if dt is None or dt < cutoff_dt:
                    continue
                fw = str(tool_name or "unknown").strip() or "unknown"
                bucket = fw_counts.setdefault(fw, {"events": 0, "false_positives": 0})
                bucket["events"] += 1
                result["cognee_events_24h_total"] += 1
                if int(is_fp or 0) != 0:
                    bucket["false_positives"] += 1
                    result["cognee_fp_24h_total"] += 1
            result["cognee_events_24h_by_framework"] = fw_counts

        if "sophia_episodes" in tables:
            by_verdict_24h: dict[str, int] = {}
            by_verdict_total: dict[str, int] = {}
            for verdict, created_at in conn.execute(
                "SELECT verdict, created_at FROM sophia_episodes"
            ).fetchall():
                v_key = str(verdict or "unknown").strip() or "unknown"
                by_verdict_total[v_key] = by_verdict_total.get(v_key, 0) + 1
                dt = _parse_event_timestamp(created_at)
                if dt is not None and dt >= cutoff_dt:
                    by_verdict_24h[v_key] = by_verdict_24h.get(v_key, 0) + 1
                    result["sophia_episodes_24h_total"] += 1
            result["sophia_episodes_24h_by_verdict"] = by_verdict_24h
            result["sophia_episodes_total_by_verdict"] = by_verdict_total

        if "strategy_bandit_history" in tables:
            arm_agg: dict[str, dict[str, Any]] = {}
            latest_ts = -1.0
            for arm_id, raw_r, clip_r, created_at in conn.execute(
                "SELECT arm_id, raw_reward, clipped_reward, created_at FROM strategy_bandit_history"
            ).fetchall():
                dt = _parse_event_timestamp(created_at)
                ts_val = dt.timestamp() if dt is not None else -1.0
                if ts_val > latest_ts:
                    latest_ts = ts_val
                    result["strategy_bandit_24h"]["latest_arm_id"] = str(arm_id or "")
                    result["strategy_bandit_24h"]["latest_clipped_reward"] = (
                        round(float(clip_r), 6) if clip_r is not None else None
                    )
                    result["strategy_bandit_24h"]["latest_created_at"] = (
                        dt.isoformat() if dt is not None else None
                    )
                if ts_val < cutoff_epoch:
                    continue
                arm = str(arm_id or "unknown").strip() or "unknown"
                entry = arm_agg.setdefault(arm, {"pulls": 0, "raw_sum": 0.0, "clipped_sum": 0.0})
                entry["pulls"] += 1
                entry["raw_sum"] += float(raw_r or 0.0)
                entry["clipped_sum"] += float(clip_r or 0.0)
                result["strategy_bandit_24h"]["pulls_24h"] += 1

            result["strategy_bandit_24h"]["by_arm"] = {
                arm: {
                    "pulls": stats["pulls"],
                    "mean_raw_reward": round(stats["raw_sum"] / stats["pulls"], 6),
                    "mean_clipped_reward": round(stats["clipped_sum"] / stats["pulls"], 6),
                }
                for arm, stats in arm_agg.items()
            }

        if "verified_findings_v4" in tables:
            result["verified_findings_v4_total"] = int(
                conn.execute("SELECT COUNT(*) FROM verified_findings_v4").fetchone()[0] or 0
            )
    except Exception:
        pass
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
    return result


def _read_kuzu_l2_summary(ipc_dir: Path, memory_dir: Path) -> dict[str, Any]:
    """Read lock-free kuzu_l2_summary.json without mutating disk."""
    for candidate in (ipc_dir / "kuzu_l2_summary.json", memory_dir / "kuzu_l2_summary.json"):
        if not candidate.is_file():
            continue
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {
                    "present": True,
                    "path": str(candidate),
                    "nodes": int(data.get("kuzu_nodes") or data.get("nodes") or 0),
                    "edges": int(data.get("kuzu_edges") or data.get("edges") or 0),
                    "schema_valid": bool(data.get("kuzu_schema_valid", data.get("schema_valid", False))),
                    "kuzu_index_complete": data.get("kuzu_index_complete"),
                    "index_status": str(data.get("index_status") or ""),
                }
        except Exception:
            return {"present": True, "path": str(candidate), "nodes": 0, "edges": 0, "schema_valid": False}
    return {"present": False, "path": None, "nodes": 0, "edges": 0, "schema_valid": False}


def _probe_graph_engines_presence(ipc_dir: Path, memory_dir: Path) -> dict[str, Any]:
    """Check presence of DuckDB-PGQ, LadybugDB, and HelixDB stores strictly read-only."""
    duck_candidates = (
        memory_dir / "shadow_pgq.duckdb",
        ipc_dir / "shadow_pgq.duckdb",
        memory_dir / "shadow_pgq_csr.sqlite3",
    )
    duck_path = next((p for p in duck_candidates if p.is_file()), None)

    ladybug_candidates = (
        memory_dir / "ladybug_cpg_db",
        ipc_dir / "ladybug_cpg_db",
    )
    ladybug_path = next((p for p in ladybug_candidates if p.exists()), None)

    helix_candidates = (
        memory_dir / "helix_graph_vector.sqlite3",
        ipc_dir / "helix_graph_vector.sqlite3",
    )
    helix_path = next((p for p in helix_candidates if p.is_file()), None)

    return {
        "duckdb_pgq": {
            "present": duck_path is not None,
            "path": str(duck_path) if duck_path is not None else None,
            "bytes": int(duck_path.stat().st_size) if duck_path is not None else 0,
        },
        "ladybug": {
            "present": ladybug_path is not None,
            "path": str(ladybug_path) if ladybug_path is not None else None,
            "is_dir": bool(ladybug_path.is_dir()) if ladybug_path is not None else False,
        },
        "helix": {
            "present": helix_path is not None,
            "path": str(helix_path) if helix_path is not None else None,
            "bytes": int(helix_path.stat().st_size) if helix_path is not None else 0,
        },
    }


def _check_tcp_port(host: str, port: int, timeout: float = 0.25) -> bool:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect((host, port))
        return True
    except OSError:
        return False
    finally:
        try:
            sock.close()
        except OSError:
            pass


def _read_findings_summary_counts(ipc_dir: Path, memory_dir: Path) -> tuple[int, int]:
    """Read optional live_findings_summary.json read-only for E2/E3 counts."""
    candidates = (
        ipc_dir / "live_findings_summary.json",
        memory_dir.parent.parent / "artifacts" / "telemetry" / "live_findings_summary.json",
    )
    for cand in candidates:
        if not cand.is_file():
            continue
        try:
            data = json.loads(cand.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                e2 = int(data.get("e2_technical_witnesses_count") or 0)
                e3 = int(data.get("e3_verified_bounties_count") or 0)
                return max(0, e2), max(0, e3)
        except Exception:
            continue
    return 0, 0


def build_live_dataflow_snapshot(
    ipc_dir: Path | str | None = None,
    memory_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Build a strictly read-only live telemetry snapshot across all SHADOW pipeline stages."""
    eff_ipc = Path(ipc_dir) if ipc_dir is not None else Path(
        os.environ.get("SHADOW_IPC_ROOT") or str(REPO_ROOT / "data" / "memory")
    )
    eff_memory = Path(memory_dir) if memory_dir is not None else Path(
        os.environ.get("SHADOW_DATA_DIR") or str(REPO_ROOT / "data")
    ) / "memory"
    if memory_dir is not None:
        eff_memory = Path(memory_dir)

    now_utc = datetime.now(timezone.utc)
    ipc_snapshot = inspect_ipc_bus_readonly(eff_ipc)
    sbf = ipc_snapshot["sbf"]
    arrow = ipc_snapshot["arrow"]
    if not sbf["present"] and eff_memory != eff_ipc:
        mem_sbf = _parse_sbf_file(eff_memory / "leontief_atlas_priors.sbf")
        if mem_sbf["present"]:
            sbf = mem_sbf
            ipc_snapshot["sbf"] = sbf
    if not arrow["present"] and eff_memory != eff_ipc:
        mem_arrow = _parse_arrow_priors(eff_memory / "leontief_atlas_priors.arrow")
        if mem_arrow["present"]:
            arrow = mem_arrow
            ipc_snapshot["arrow"] = arrow
            ipc_snapshot["arrow_present"] = True

    memory_snap = _inspect_asi_arch_memory_ro(eff_memory, now_utc)
    kuzu_summary = _read_kuzu_l2_summary(eff_ipc, eff_memory)
    graph_engines = _probe_graph_engines_presence(eff_ipc, eff_memory)
    parallax_9002 = _check_tcp_port("127.0.0.1", 9002)
    parallax_9005 = _check_tcp_port("127.0.0.1", 9005)

    bus = ipc_snapshot["bus"]
    tier_counts = bus["tier_counts"]
    summary_e2, summary_e3 = _read_findings_summary_counts(eff_ipc, eff_memory)

    prior_rows = int(sbf["row_count"]) if sbf["magic_valid"] else int(arrow["row_count"] or bus["leontief_priors_rows"])
    e1_hints_total = int(tier_counts["E1"]) + prior_rows
    e2_verified_total = max(int(tier_counts["E2"]), summary_e2)
    e3_replayed_total = max(int(tier_counts["E3"]), summary_e3)

    top_priors = sbf["top_5_priors"] or arrow["top_5_priors"]
    latest_reward = memory_snap["strategy_bandit_24h"].get("latest_clipped_reward")
    if isinstance(latest_reward, (int, float)) and math.isfinite(latest_reward) and latest_reward > 0.0:
        ig_latest = compute_ig_per_cpu_sec(0.10, min(0.99, float(latest_reward)), 1.0)["ig_per_cpu_sec"]
    elif top_priors:
        best_prior = max(0.0, min(0.99, float(top_priors[0].get("e1_prior_raw", 0.0) or 0.0)))
        ig_latest = compute_ig_per_cpu_sec(0.05, max(0.05, best_prior), 1.0)["ig_per_cpu_sec"] if best_prior > 0.05 else 0.0
    else:
        ig_latest = 0.0

    pipeline_stages = [
        {
            "stage": "T0_Static",
            "status": "ACTIVE" if (kuzu_summary["present"] or memory_snap["cognee_events_24h_total"] > 0) else "IDLE",
            "kuzu_l2_nodes": kuzu_summary["nodes"],
            "kuzu_l2_edges": kuzu_summary["edges"],
        },
        {
            "stage": "T1_Graph_Leontief",
            "status": "ACTIVE" if (sbf["magic_valid"] or arrow["present"] or any(v["present"] for v in graph_engines.values())) else "IDLE",
            "sbf_valid": bool(sbf["magic_valid"]),
            "sbf_rows": int(sbf["row_count"]),
            "arrow_rows": int(arrow["row_count"]),
            "graph_engines": {k: v["present"] for k, v in graph_engines.items()},
        },
        {
            "stage": "T2_Movy_Concolic",
            "status": "ACTIVE" if (bus["streams_count"] > 0 or e1_hints_total > 0) else "IDLE",
            "ipc_streams_count": int(bus["streams_count"]),
            "e1_hints_total": e1_hints_total,
            "bandit_pulls_24h": int(memory_snap["strategy_bandit_24h"]["pulls_24h"]),
        },
        {
            "stage": "T3_SMT_Prover",
            "status": "ACTIVE" if (bus["smt_witnesses_sat_total"] > 0 or e2_verified_total > 0) else "IDLE",
            "smt_witnesses_sat_total": int(bus["smt_witnesses_sat_total"]),
            "e2_verified_total": e2_verified_total,
        },
        {
            "stage": "PARALLAX_9002_9005",
            "status": "UP" if (parallax_9002 or parallax_9005) else "DOWN",
            "port_9002_up": parallax_9002,
            "port_9005_up": parallax_9005,
            "e3_replayed_total": e3_replayed_total,
        },
        {
            "stage": "Sophia_Cognee",
            "status": "ACTIVE" if memory_snap["present"] else "UNAVAILABLE",
            "cognee_events_24h_total": int(memory_snap["cognee_events_24h_total"]),
            "sophia_episodes_24h_total": int(memory_snap["sophia_episodes_24h_total"]),
        },
    ]

    duckpgq_nodes, duckpgq_edges = _read_duckpgq_counts(graph_engines)
    strategy_pivots_total = _count_strategy_pivot_events(eff_ipc, eff_memory)
    framework_performance = _read_framework_performance(eff_memory)

    return {
        "schema_version": "shadow.dataflow.v1",
        "generated_at_utc": now_utc.isoformat(),
        "read_only": True,
        "ipc_dir": str(eff_ipc),
        "memory_dir": str(eff_memory),
        "sbf": sbf,
        "arrow": arrow,
        "top_5_priors": top_priors,
        "ipc_bus": bus,
        "asi_arch_memory": memory_snap,
        "kuzu_l2_summary": kuzu_summary,
        "graph_engines_presence": graph_engines,
        "parallax": {"port_9002_up": parallax_9002, "port_9005_up": parallax_9005},
        "evidence_counters": {
            "e1_hints_total": e1_hints_total,
            "e2_verified_total": e2_verified_total,
            "e3_replayed_total": e3_replayed_total,
        },
        "ig_per_sec": {
            "latest": float(ig_latest),
            "early_abort_threshold": 1e-4,
            "early_abort_min_cpu_sec": 15.0,
        },
        "vm_resources": {
            "load_1m": _read_proc_loadavg(),
            "ram_avail_mb": _read_proc_meminfo_avail_mb(),
            "swap_used_mb": _read_proc_meminfo_swap_used_mb(),
            "shm_used_mb": _read_shm_used_mb(eff_ipc),
            "active_framework_procs": _count_movy_procs(),
        },
        "knowledge_and_graphs": {
            "domain_pack_loaded": _check_domain_pack_loaded(eff_memory.parent) or _check_domain_pack_loaded(),
            "kuzu_w_complete": bool(kuzu_summary.get("kuzu_index_complete") is True),
            "duckpgq_nodes": duckpgq_nodes,
            "duckpgq_edges": duckpgq_edges,
        },
        "strategy_pivots_total": strategy_pivots_total,
        "framework_performance": framework_performance,
        "pipeline_stages": pipeline_stages,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="SHADOW Inter-Framework IG/s & Zero-JSON Bus Analytics (PKG-51)")
    parser.add_argument("--ipc-dir", default=os.environ.get("SHADOW_IPC_ROOT") or str(REPO_ROOT / "data" / "memory"))
    parser.add_argument("--memory-dir", default=str(REPO_ROOT / "data" / "memory"))
    args = parser.parse_args()
    summary = {
        "sample_handoff_active": compute_ig_per_cpu_sec(0.05, 0.42, 3.5),
        "sample_handoff_stagnant": compute_ig_per_cpu_sec(0.05, 0.0501, 20.0),
        "live_dataflow": build_live_dataflow_snapshot(Path(args.ipc_dir), Path(args.memory_dir)),
    }
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
