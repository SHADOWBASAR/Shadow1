#!/usr/bin/env python3
"""Live Graph Analytics & Dynamic Node/Edge Mutator (PKG-63 / Slot 14B).

Ingests live IPC artifacts (`sheaf_tension_hotspots.json`, `leontief_atlas_priors.{sbf,arrow,json}`,
`skry_movescanner_gate_status.json` / Knowdit facts, and `oracles/shadow_oracle_*.move`),
idempotently merges additive nodes & edges across:
  1. Neo4j (`bolt://localhost:7687` or configured `NEO4J_URI` with env auth),
  2. ArcadeDB (`http://localhost:2480/api/v1/command/<db>` HTTP OpenCypher with env auth),
  3. Local SQLite DuckPGQ Mirror (`duckpgq_graph.sqlite3`, additive `pgq_vertices` & `pgq_edges`),
computes four in-memory CSR/adjacency graph analytics passes:
  1. `compute_katz_leontief_centrality`
  2. `find_shortest_flash_oracle_attack_paths`
  3. `compute_contagion_components_and_bridges`
  4. `compute_defect_knn_transfer_candidates`
and atomically writes `<ipc_dir>/graph_analytics_summary.json`.

Dual-Graph contract (PKG-148 Track 05): the canonical `dual_graph_projection_stream.arrow`
(ProtocolGraph x Execution planes) is written atomically and exclusively by
`edge_memory/sync_unified_multi_graph.py` (ERR-BUS-01 separation). This module keeps its
live-graph label space strictly separate from the DualGraphNode planes and never writes
any protected dual-graph/CPG Arrow artifact.
"""

from __future__ import annotations

import argparse
import base64
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import socket
import sqlite3
import struct
import sys
import tempfile
import time
from typing import Any, Callable, Sequence
import urllib.error
import urllib.parse
import urllib.request

import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

SCHEMA_VERSION = "pkg63-live-graph-analytics-v1"
UTF8_ENCODING = "utf-8"

NODE_PROTOCOL_MODULE = "ProtocolModuleNode"
NODE_RECOMBINED_ORACLE = "RecombinedOracleNode"
NODE_STATIC_FACT = "StaticDatalogFactNode"

EDGE_SHEAF_TENSION = "SHEAF_TENSION"
EDGE_LEONTIEF_CONTAGION = "LEONTIEF_CONTAGION"
EDGE_GUARDS_MODULE = "GUARDS_MODULE"
EDGE_FLAGS_MODULE = "FLAGS_MODULE"

DEFAULT_NEO4J_URI = "bolt://localhost:7687"
DEFAULT_ARCADEDB_URL = "http://localhost:2480"

# ERR-BUS-01 single-writer contract (PKG-148 Track 05): these Arrow artifacts have
# dedicated atomic single writers (sync_unified_multi_graph.py for the dual-graph stream
# and the Kuzu CPG projection; the LadybugDB CPG single writer for lbug_cpg_projection).
# This module must never create, write, or clobber any of them.
_DUAL_GRAPH_PROTECTED_ARROW_OUTPUTS = frozenset({
    "dual_graph_projection_stream.arrow",
    "kuzu_cpg_projection.arrow",
    "lbug_cpg_projection.arrow",
})
DEFAULT_ARCADEDB_DB = "shadow_multigraph"
DEFAULT_PGQ_SQLITE_NAME = "duckpgq_graph.sqlite3"
SUMMARY_FILENAME = "graph_analytics_summary.json"
SBF_MAGIC_HEADER = b"SHADOW_SBF_V1\x00\x00\x00"

STATUS_SYNCED = "SYNCED"
STATUS_UNAVAILABLE = "UNAVAILABLE"
STATUS_AUTH_NOT_CONFIGURED = "AUTH_NOT_CONFIGURED"
STATUS_SKIPPED_EMPTY = "SKIPPED_EMPTY"

EVIDENCE_UNPROVEN = "UNPROVEN"
EVIDENCE_VERIFIED_E2 = "VERIFIED_E2"
EVIDENCE_GROUP_1 = "GROUP_1"

_VERIFIED_TIERS = frozenset({
    EVIDENCE_VERIFIED_E2,
    "E2_TECHNICAL",
    "E2_VERIFIED",
    "VERIFIED_UNPATCHED_ZERO_DAY",
    "VERIFIED_ZERO_DAY",
    EVIDENCE_GROUP_1,
})

_CANONICAL_PROTOCOL_ANCHORS: dict[str, str] = {
    "cetus": "cetus_clmm::pool",
    "cetus_clmm": "cetus_clmm::pool",
    "cetus-clmm": "cetus_clmm::pool",
    "navi": "navi_prime::lending",
    "navi_prime": "navi_prime::lending",
    "navi-prime": "navi_prime::lending",
    "scallop": "scallop_protocol::market",
    "scallop_protocol": "scallop_protocol::market",
    "suilend": "suilend::lending_market",
    "deepbook": "deepbook::pool",
    "deepbook_v3": "deepbook::pool",
    "deepbook-v3": "deepbook::pool",
    "pyth": "x_oracle::price_info",
    "pyth_oracle": "x_oracle::price_info",
    "pyth-network": "x_oracle::price_info",
    "x_oracle": "x_oracle::price_info",
    "sui_x_oracle_rules": "x_oracle::price_info",
    "wormhole": "wormhole_bridge::state",
    "wormhole_bridge": "wormhole_bridge::state",
    "wormhole-bridge": "wormhole_bridge::state",
    "turbos": "turbos::pool",
    "turbos-finance": "turbos::pool",
    "turbos_bucket_aftermath": "turbos::pool",
    "aftermath": "aftermath::pool",
    "bucket": "bucket::buck",
    "bucket-protocol": "bucket::buck",
    "kriya": "kriya::spot_dex",
    "kriya-dex": "kriya::spot_dex",
    "haedal": "haedal::staking",
    "haedal-lst": "haedal::staking",
    "volo": "volo::stake_pool",
    "volo-lst": "volo::stake_pool",
    "nemo": "nemo::market",
    "nemo-yield": "nemo::market",
    "typus": "typus::vault",
    "bluefin": "bluefin::perpetuals",
    "flowx": "flowx::pool",
    "flowx-clmm": "flowx::pool",
}

_CANONICAL_PROTOCOL_COUPLINGS: tuple[tuple[str, str], ...] = (
    ("x_oracle::price_info", "navi_prime::lending"),
    ("x_oracle::price_info", "scallop_protocol::market"),
    ("x_oracle::price_info", "suilend::lending_market"),
    ("x_oracle::price_info", "bucket::buck"),
    ("deepbook::pool", "cetus_clmm::pool"),
    ("cetus_clmm::pool", "x_oracle::price_info"),
    ("cetus_clmm::pool", "navi_prime::lending"),
    ("cetus_clmm::pool", "turbos::pool"),
    ("scallop_protocol::market", "suilend::lending_market"),
    ("scallop_protocol::market", "navi_prime::lending"),
    ("haedal::staking", "navi_prime::lending"),
    ("volo::stake_pool", "scallop_protocol::market"),
    ("wormhole_bridge::state", "x_oracle::price_info"),
    ("aftermath::pool", "deepbook::pool"),
    ("nemo::market", "suilend::lending_market"),
    ("typus::vault", "cetus_clmm::pool"),
    ("kriya::spot_dex", "deepbook::pool"),
    ("flowx::pool", "cetus_clmm::pool"),
    ("bluefin::perpetuals", "x_oracle::price_info"),
)

_CANONICAL_GROUP1_ANCHORS: tuple[str, ...] = (
    "cetus_clmm::pool",
    "scallop_protocol::market",
    "navi_prime::lending",
    "typus::vault",
    "nemo::market",
    "haedal::staking",
    "aftermath::pool",
)

_CROSS_PROTOCOL_HUB_TOKENS: tuple[str, ...] = (
    "x_oracle",
    "pyth",
    "deepbook",
    "cetus",
)

_FLASH_LOAN_TOKENS: tuple[str, ...] = (
    "flash",
    "deepbook",
    "cetus",
    "scallop",
    "hot_potato",
    "borrow_flash",
)

_ORACLE_SHEAF_TOKENS: tuple[str, ...] = (
    "oracle",
    "pyth",
    "x_oracle",
    "price",
    "sheaf",
    "supra",
    "switchboard",
)

_POOL_LENDING_TOKENS: tuple[str, ...] = (
    "pool",
    "lending",
    "market",
    "reserve",
    "vault",
    "borrow",
    "liquidat",
    "navi",
    "suilend",
    "scallop",
    "bucket",
    "aftermath",
    "typus",
    "nemo",
)

_DEFECT_CLASS_VOCAB: tuple[str, ...] = (
    "A1", "A2", "A3", "A4", "A5",
    "B1", "B2", "B3", "B4", "B5",
    "C1", "C2", "C3", "C4", "C5",
    "D1", "D2", "D3", "D4", "D5",
    "E1", "E2", "E3", "E4", "E5",
    "F1", "F2", "F3", "F4", "F5",
)

_INTERFACE_KIND_VOCAB: tuple[str, ...] = (
    "Decimals",
    "FlashLoan-Receipt",
    "Oracle-Timestamp",
    "Version-Skew",
)


@dataclass
class LiveGraphPayload:
    """In-memory snapshot of live nodes, edges, and verified seeds for a single pass."""

    protocol_modules: dict[str, dict[str, Any]] = field(default_factory=dict)
    recombined_oracles: list[dict[str, Any]] = field(default_factory=list)
    static_facts: list[dict[str, Any]] = field(default_factory=list)
    sheaf_edges: list[dict[str, Any]] = field(default_factory=list)
    leontief_edges: list[dict[str, Any]] = field(default_factory=list)
    guards_edges: list[dict[str, Any]] = field(default_factory=list)
    flags_edges: list[dict[str, Any]] = field(default_factory=list)
    verified_seed_modules: dict[str, str] = field(default_factory=dict)
    sources_loaded: dict[str, int] = field(default_factory=dict)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return default
    return parsed if math.isfinite(parsed) else default


def _normalize_slug_token(raw: str) -> str:
    cleaned = str(raw or "").strip().lower().replace("-", "_")
    out_chars = [ch if (ch.isalnum() or ch in ("_", ":")) else "_" for ch in cleaned]
    return "".join(out_chars).strip("_")


def _extract_protocol_from_module_key(module_key: str) -> str:
    text = str(module_key or "").strip()
    if "::" in text:
        return text.split("::", 1)[0].strip().lower()
    return _normalize_slug_token(text) or "unknown"


def _canonicalize_module_key(raw_key: str, module_fn: str = "") -> str:
    raw = str(raw_key or "").strip()
    if "::" in raw:
        parts = [p.strip() for p in raw.split("::") if p.strip()]
        if len(parts) >= 2:
            prefix_norm = _normalize_slug_token(parts[0])
            anchor = _CANONICAL_PROTOCOL_ANCHORS.get(prefix_norm)
            if anchor and len(parts) == 2 and parts[1].lower() in ("core", "module"):
                return anchor
            return f"{prefix_norm}::{parts[1].lower()}"
    norm = _normalize_slug_token(raw)
    if norm in _CANONICAL_PROTOCOL_ANCHORS:
        return _CANONICAL_PROTOCOL_ANCHORS[norm]
    if module_fn:
        mod_part = str(module_fn).split("::", 1)[0].strip().lower()
        if mod_part:
            return f"{norm or 'protocol'}::{mod_part}"
    return f"{norm or 'protocol'}::core"


def _resolve_validated_dir(
    raw_dir: str | Path | None,
    *,
    fallback_dir: Path | None = None,
    create: bool = False,
) -> Path:
    candidate_raw = raw_dir if raw_dir is not None else fallback_dir
    text = str(candidate_raw or "").strip()
    if not text or "\x00" in text:
        raise ValueError("Directory path must be non-empty and free of null bytes")
    raw_path = Path(text)
    if ".." in raw_path.parts:
        raise ValueError(f"Path traversal blocked: {text}")
    resolved = raw_path.resolve()
    if resolved == resolved.parent:
        raise ValueError(f"Refusing filesystem root directory: {resolved}")
    if create:
        resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def _resolve_child_file(root: Path, filename: str) -> Path:
    if not filename or os.path.basename(filename) != filename or ".." in filename or "\x00" in filename:
        raise ValueError(f"Invalid child filename: {filename!r}")
    candidate = (root / filename).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"Child file escapes directory root: {candidate}") from exc
    return candidate


def _atomic_write_json(target_path: Path, payload: dict[str, Any]) -> None:
    if target_path.name in _DUAL_GRAPH_PROTECTED_ARROW_OUTPUTS:
        raise ValueError(
            "refusing to write protected dual-graph/CPG Arrow artifact "
            f"(ERR-BUS-01 single-writer contract): {target_path.name}"
        )
    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding=UTF8_ENCODING,
            dir=target_path.parent,
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            json.dump(payload, handle, indent=2, allow_nan=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target_path)
        tmp_path = None
    finally:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)


def _read_json_file(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding=UTF8_ENCODING))
    except (OSError, json.JSONDecodeError):
        return None


def _load_environments_config(repo_root: Path) -> dict[str, Any]:
    cfg_path = repo_root / "config" / "environments.json"
    parsed = _read_json_file(cfg_path)
    return parsed if isinstance(parsed, dict) else {}


def _extract_host_from_descriptor(raw_host: str) -> str:
    text = str(raw_host or "").strip()
    if not text:
        return ""
    if " " in text:
        text = text.split(" ", 1)[0].strip()
    if "@" in text:
        text = text.rsplit("@", 1)[-1].strip()
    return text.strip("()")


def _resolve_neo4j_endpoint(repo_root: Path, explicit_uri: str | None = None) -> dict[str, Any]:
    uri = (
        explicit_uri
        or os.environ.get("NEO4J_URI")
        or os.environ.get("SHADOW_NEO4J_URI")
    )
    if not uri and os.environ.get("SHADOW_USE_LAN_NEO4J") == "1":
        env_cfg = _load_environments_config(repo_root)
        lan_node = (env_cfg.get("planes") or {}).get("LAN_PC_NEO4J") or {}
        lan_host = _extract_host_from_descriptor(str(lan_node.get("host") or ""))
        if lan_host:
            uri = f"bolt://{lan_host}:7687"
    if not uri:
        uri = DEFAULT_NEO4J_URI
    user = os.environ.get("NEO4J_USER") or os.environ.get("SHADOW_NEO4J_USER") or "neo4j"
    secret = os.environ.get("NEO4J_PASSWORD") or os.environ.get("SHADOW_NEO4J_PASSWORD")
    auth_none = os.environ.get("NEO4J_AUTH_NONE") == "1"
    return {
        "uri": str(uri).strip(),
        "user": str(user).strip(),
        "secret": secret,
        "auth_none": auth_none,
    }


def _resolve_arcadedb_endpoint(
    explicit_url: str | None = None,
    explicit_db: str | None = None,
) -> dict[str, Any]:
    http_url = (
        explicit_url
        or os.environ.get("SHADOW_ARCADEDB_HTTP_URL")
        or os.environ.get("ARCADEDB_HTTP_URL")
        or DEFAULT_ARCADEDB_URL
    ).rstrip("/")
    database = (
        explicit_db
        or os.environ.get("SHADOW_ARCADEDB_DB")
        or os.environ.get("ARCADEDB_DB")
        or DEFAULT_ARCADEDB_DB
    )
    user = (
        os.environ.get("SHADOW_ARCADEDB_USER")
        or os.environ.get("ARCADEDB_USER")
        or "root"
    )
    secret = (
        os.environ.get("SHADOW_ARCADEDB_PASSWORD")
        or os.environ.get("ARCADEDB_PASSWORD")
    )
    backend_pref = str(os.environ.get("SHADOW_GRAPH_BACKEND") or "").strip().lower()
    return {
        "http_url": http_url,
        "database": str(database).strip(),
        "user": str(user).strip(),
        "secret": secret,
        "explicitly_selected": backend_pref == "arcadedb",
    }


_TCP_PROBE_CACHE: dict[tuple[str, int], tuple[bool, float]] = {}
_TCP_PROBE_CACHE_TTL_S = 60.0


def _is_tcp_port_open(host: str, port: int, timeout_s: float = 0.15) -> bool:
    """Fast-fail TCP reachability probe (<200ms) with per-pass circuit-breaker cache for offline LAN peers."""
    if not host or port <= 0:
        return False
    eff_timeout = min(0.18, max(0.02, float(timeout_s)))
    key = (str(host).strip().lower(), int(port))
    now_mono = time.monotonic()
    cached = _TCP_PROBE_CACHE.get(key)
    if cached is not None and (now_mono - cached[1]) < _TCP_PROBE_CACHE_TTL_S:
        return cached[0]
    try:
        with socket.create_connection((host, int(port)), timeout=eff_timeout):
            _TCP_PROBE_CACHE[key] = (True, now_mono)
            return True
    except OSError:
        _TCP_PROBE_CACHE[key] = (False, now_mono)
        return False


def _ensure_module_node(
    modules: dict[str, dict[str, Any]],
    module_key: str,
    *,
    protocol: str | None = None,
) -> dict[str, Any]:
    key = str(module_key).strip()
    existing = modules.get(key)
    if existing is not None:
        return existing
    node = {
        "module_key": key,
        "protocol": protocol or _extract_protocol_from_module_key(key),
        "stage_effort_x": 0.0,
        "adjoint_y": 0.0,
        "e1_prior_raw": 0.0,
        "package_digest": "",
        "hdc_hv64_hex": "",
        "defect_classes": [],
        "interface_kinds": [],
        "evidence_tier": EVIDENCE_UNPROVEN,
        "evidence_origin": "live_ipc",
        "static_flag_count": 0,
        "oracle_guard_count": 0,
    }
    modules[key] = node
    return node


def _append_unique(items: list[str], value: str) -> None:
    cleaned = str(value or "").strip()
    if cleaned and cleaned not in items:
        items.append(cleaned)


def _read_sheaf_tension_hotspots(ipc_root: Path) -> list[dict[str, Any]]:
    path = _resolve_child_file(ipc_root, "sheaf_tension_hotspots.json")
    parsed = _read_json_file(path)
    if isinstance(parsed, list):
        raw_items = parsed
    elif isinstance(parsed, dict):
        raw_items = parsed.get("hotspots") or parsed.get("edges") or []
    else:
        return []

    records: list[dict[str, Any]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        src = str(item.get("source_module") or item.get("source") or "").strip()
        dst = str(item.get("target_module") or item.get("target") or "").strip()
        if not src or not dst:
            continue
        defects = [
            str(dc).strip().upper()
            for dc in (item.get("recommended_defect_classes") or [])
            if str(dc).strip()
        ]
        records.append({
            "source_module": _canonicalize_module_key(src),
            "target_module": _canonicalize_module_key(dst),
            "interface_kind": str(item.get("interface_kind") or "Decimals").strip(),
            "tension_score": max(0.0, _safe_float(item.get("tension_score"), 0.0)),
            "adjoint_sensitivity": max(0.0, _safe_float(item.get("adjoint_sensitivity"), 0.0)),
            "recommended_defect_classes": defects,
        })
    return records


def _read_u16_utf8(data: bytes, offset: int) -> dict[str, Any] | None:
    if offset + 2 > len(data):
        return None
    (field_len,) = struct.unpack_from("<H", data, offset)
    end = offset + 2 + field_len
    if end > len(data):
        return None
    value = data[offset + 2 : end].decode(UTF8_ENCODING, errors="ignore").strip()
    return {"value": value, "next_offset": end}


def _parse_sbf_prior_records(sbf_path: Path) -> list[dict[str, Any]]:
    if not sbf_path.is_file():
        return []
    try:
        data = sbf_path.read_bytes()
    except OSError:
        return []
    if len(data) < 68 or data[:16] != SBF_MAGIC_HEADER:
        return []
    _cp, _pub_ns, count = struct.unpack_from("<QQI", data, 48)
    off = 68
    records: list[dict[str, Any]] = []
    for _ in range(min(count, 4096)):
        dk = _read_u16_utf8(data, off)
        if dk is None:
            break
        mp = _read_u16_utf8(data, int(dk["next_offset"]))
        if mp is None:
            break
        mf = _read_u16_utf8(data, int(mp["next_offset"]))
        if mf is None or int(mf["next_offset"]) + 41 > len(data):
            break
        off = int(mf["next_offset"])
        stage_x, adjoint_y, e1_bonus, _rho, _kappa, _trunc = struct.unpack_from("<dddddB", data, off)
        off += 41
        records.append({
            "doc_package_key": str(dk["value"]) or str(mp["value"]),
            "move_package_digest": str(mp["value"]),
            "module_fn": str(mf["value"]),
            "stage_effort_x": max(0.0, _safe_float(stage_x)),
            "adjoint_y": max(0.0, _safe_float(adjoint_y)),
            "e1_prior_raw": max(0.0, _safe_float(e1_bonus)),
            "hdc_hv64_hex": "",
        })
    return records


def _parse_arrow_prior_records(arrow_path: Path) -> list[dict[str, Any]]:
    if not arrow_path.is_file():
        return []
    try:
        import pyarrow as pa  # type: ignore

        with pa.memory_map(str(arrow_path), "r") as source:
            table = pa.ipc.open_file(source).read_all()
        rows = table.to_pylist()
    except (ImportError, OSError, RuntimeError, ValueError):
        return []

    records: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        records.append({
            "doc_package_key": str(row.get("doc_package_key") or row.get("protocol_slug") or "").strip(),
            "move_package_digest": str(row.get("move_package_digest") or "").strip(),
            "module_fn": str(row.get("module_fn") or "").strip(),
            "stage_effort_x": max(0.0, _safe_float(row.get("stage_effort_x", row.get("primal_effort")))),
            "adjoint_y": max(0.0, _safe_float(row.get("adjoint_y", row.get("adjoint_leverage")))),
            "e1_prior_raw": max(
                0.0,
                _safe_float(row.get("e1_prior_raw", row.get("bounded_e1_prior", row.get("e1_prior_bonus")))),
            ),
            "hdc_hv64_hex": str(row.get("hdc_hv64_hex") or "").strip(),
        })
    return records


def _parse_json_prior_records(json_path: Path) -> list[dict[str, Any]]:
    parsed = _read_json_file(json_path)
    if isinstance(parsed, list):
        raw_rows = parsed
    elif isinstance(parsed, dict):
        raw_rows = parsed.get("priors") or parsed.get("records") or []
    else:
        return []

    records: list[dict[str, Any]] = []
    for row in raw_rows:
        if not isinstance(row, dict):
            continue
        records.append({
            "doc_package_key": str(row.get("doc_package_key") or row.get("protocol_slug") or "").strip(),
            "move_package_digest": str(row.get("move_package_digest") or "").strip(),
            "module_fn": str(row.get("module_fn") or "").strip(),
            "stage_effort_x": max(0.0, _safe_float(row.get("stage_effort_x", row.get("primal_effort")))),
            "adjoint_y": max(0.0, _safe_float(row.get("adjoint_y", row.get("adjoint_leverage")))),
            "e1_prior_raw": max(
                0.0,
                _safe_float(row.get("e1_prior_raw", row.get("bounded_e1_prior", row.get("e1_prior_bonus")))),
            ),
            "hdc_hv64_hex": str(row.get("hdc_hv64_hex") or "").strip(),
        })
    return records


def _read_leontief_priors(
    ipc_root: Path,
    data_root: Path | None,
    repo_root: Path,
) -> list[dict[str, Any]]:
    search_dirs: list[Path] = [ipc_root]
    if data_root is not None:
        search_dirs.append(data_root / "memory")
        search_dirs.append(data_root)
    search_dirs.append(repo_root / "data" / "memory")

    # Binary-first order per architecture contract (.sbf -> .arrow -> .json), enriching HDC hex from json if available
    primary_records: list[dict[str, Any]] = []
    hdc_by_key: dict[str, str] = {}

    for directory in search_dirs:
        json_cand = directory / "leontief_atlas_priors.json"
        if json_cand.is_file():
            for rec in _parse_json_prior_records(json_cand):
                dk = _normalize_slug_token(rec.get("doc_package_key", ""))
                hv = rec.get("hdc_hv64_hex", "")
                if dk and hv and dk not in hdc_by_key:
                    hdc_by_key[dk] = hv

    for directory in search_dirs:
        for ext, parser in (
            (".sbf", _parse_sbf_prior_records),
            (".arrow", _parse_arrow_prior_records),
            (".json", _parse_json_prior_records),
        ):
            cand = directory / f"leontief_atlas_priors{ext}"
            if cand.is_file():
                parsed = parser(cand)
                if parsed:
                    primary_records = parsed
                    break
        if primary_records:
            break

    for rec in primary_records:
        if not rec.get("hdc_hv64_hex"):
            dk = _normalize_slug_token(rec.get("doc_package_key", ""))
            if dk in hdc_by_key:
                rec["hdc_hv64_hex"] = hdc_by_key[dk]
    return primary_records


def _normalize_fact_record(raw: dict[str, Any], default_tool: str) -> dict[str, Any] | None:
    tool = str(raw.get("tool") or raw.get("analyzer") or default_tool).strip().lower()
    rule_id = str(raw.get("rule_id") or raw.get("detector") or raw.get("kind") or "STATIC_FACT").strip()
    severity = str(raw.get("severity") or "MEDIUM").strip().upper()
    raw_mod = str(
        raw.get("module_key")
        or raw.get("target_module")
        or raw.get("module")
        or raw.get("target")
        or ""
    ).strip()
    if not raw_mod:
        return None
    raw_proto = str(raw.get("protocol") or "").strip()
    if raw_mod.lower().startswith("0x") and "::" in raw_mod and raw_proto:
        mod_tail = raw_mod.split("::", 1)[1].strip()
        raw_mod = f"{raw_proto}::{mod_tail}"
    module_key = _canonicalize_module_key(raw_mod)
    explicit_id = str(raw.get("fact_id") or raw.get("id") or "").strip()
    if explicit_id:
        fact_id = explicit_id
    else:
        digest = hashlib.sha256(f"{tool}|{rule_id}|{module_key}|{severity}".encode(UTF8_ENCODING)).hexdigest()[:16]
        fact_id = f"fact_{tool}_{digest}"
    defect_classes = [
        str(dc).strip().upper()
        for dc in (raw.get("defect_classes") or [])
        if str(dc).strip()
    ]
    rec: dict[str, Any] = {
        "fact_id": fact_id,
        "tool": tool,
        "rule_id": rule_id,
        "severity": severity,
        "module_key": module_key,
    }
    category = str(raw.get("category") or "").strip()
    if category:
        rec["category"] = category
    symbol = str(raw.get("symbol") or "").strip()
    if symbol:
        rec["symbol"] = symbol
    if defect_classes:
        rec["defect_classes"] = defect_classes
    return rec


def _extract_target_summary_facts(
    targets: dict[str, Any],
    detailed_pairs: set[tuple[str, str]] | None = None,
) -> list[dict[str, Any]]:
    facts: list[dict[str, Any]] = []
    covered = detailed_pairs or set()
    specs = (
        ("skry_violations", "skry", "SKRY_DATALOG_VIOLATION"),
        ("move_scanner_findings", "move_scanner", "MOVESCANNER_FINDING"),
        ("knowdit_facts", "knowdit", "KNOWDIT_STATIC_FACT"),
    )
    for target_name, tinfo in targets.items():
        if not isinstance(tinfo, dict):
            continue
        mod_key = _canonicalize_module_key(str(tinfo.get("module_key") or target_name))
        for count_key, tool_name, rule_name in specs:
            if (tool_name, mod_key) in covered:
                continue
            cnt = int(_safe_float(tinfo.get(count_key), 0.0))
            if cnt <= 0:
                continue
            norm = _normalize_fact_record(
                {
                    "tool": tool_name,
                    "rule_id": f"{rule_name}_{cnt}",
                    "severity": "HIGH" if cnt >= 2 else "MEDIUM",
                    "module_key": mod_key,
                },
                tool_name,
            )
            if norm is not None:
                facts.append(norm)
    return facts


def _extract_facts_from_gate_payload(
    parsed: Any,
    default_tool: str,
    existing_pairs: set[tuple[str, str]] | None = None,
) -> list[dict[str, Any]]:
    facts: list[dict[str, Any]] = []
    if isinstance(parsed, list):
        for item in parsed:
            if isinstance(item, dict):
                norm = _normalize_fact_record(item, default_tool)
                if norm is not None:
                    facts.append(norm)
        return facts

    if not isinstance(parsed, dict):
        return facts

    detailed_pairs: set[tuple[str, str]] = set(existing_pairs or ())
    for list_key, tool_hint in (
        ("facts", default_tool),
        ("findings", default_tool),
        ("violations", "skry"),
        ("knowdit_facts", "knowdit"),
        ("move_scanner_findings", "move_scanner"),
    ):
        entries = parsed.get(list_key)
        if not isinstance(entries, list):
            continue
        for entry in entries:
            if isinstance(entry, dict):
                norm = _normalize_fact_record(entry, tool_hint)
                if norm is not None:
                    facts.append(norm)
                    detailed_pairs.add((norm["tool"], norm["module_key"]))

    packages = parsed.get("packages")
    if isinstance(packages, list):
        for pkg in packages:
            if not isinstance(pkg, dict):
                continue
            pkg_facts = pkg.get("facts")
            if not isinstance(pkg_facts, list):
                continue
            for entry in pkg_facts:
                if isinstance(entry, dict):
                    norm = _normalize_fact_record(entry, default_tool)
                    if norm is not None:
                        facts.append(norm)
                        detailed_pairs.add((norm["tool"], norm["module_key"]))

    targets = parsed.get("targets")
    if isinstance(targets, dict):
        facts.extend(_extract_target_summary_facts(targets, detailed_pairs=detailed_pairs))
    return facts


def _read_static_datalog_facts(ipc_root: Path) -> list[dict[str, Any]]:
    facts: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    covered_pairs: set[tuple[str, str]] = set()
    candidate_files = (
        ("knowdit_facts.json", "knowdit"),
        ("knowdit_static_facts.json", "knowdit"),
        ("skry_movescanner_gate_status.json", "skry"),
    )
    for filename, default_tool in candidate_files:
        parsed = _read_json_file(_resolve_child_file(ipc_root, filename))
        if parsed is None:
            continue
        for rec in _extract_facts_from_gate_payload(parsed, default_tool, existing_pairs=covered_pairs):
            if rec["fact_id"] not in seen_ids:
                seen_ids.add(rec["fact_id"])
                covered_pairs.add((rec["tool"], rec["module_key"]))
                facts.append(rec)
    return facts


def _infer_oracle_tier_and_targets(slug: str, source_text: str) -> dict[str, Any]:
    tier = "T1_SAME_CHANNEL"
    guarded_modules: list[str] = []

    for line in source_text.splitlines()[:80]:
        upper_line = line.upper()
        if "T3_CROSS_PROTOCOL" in upper_line or "TIER_3" in upper_line or "TIER 3" in upper_line:
            tier = "T3_CROSS_PROTOCOL_FLASH_PTB"
        elif "T2_CROSS_CHANNEL" in upper_line or "TIER_2" in upper_line or "TIER 2" in upper_line:
            tier = "T2_CROSS_CHANNEL"
        stripped = line.strip()
        if stripped.startswith("use ") and "::" in stripped:
            use_body = stripped[4:].split(";", 1)[0].strip()
            parts = [p.strip() for p in use_body.split("::") if p.strip()]
            if len(parts) >= 2 and parts[0].lower() not in ("std", "sui", "shadow_oracle"):
                _append_unique(guarded_modules, _canonicalize_module_key(f"{parts[0]}::{parts[1]}"))

    slug_low = slug.lower()
    for token, anchor in _CANONICAL_PROTOCOL_ANCHORS.items():
        if token in slug_low:
            _append_unique(guarded_modules, anchor)

    if not guarded_modules:
        _append_unique(guarded_modules, _canonicalize_module_key(slug))
    return {"tier": tier, "guarded_modules": guarded_modules}


def _read_recombined_oracles(ipc_root: Path) -> list[dict[str, Any]]:
    oracles_dir = ipc_root / "oracles"
    if not oracles_dir.is_dir():
        return []
    oracles: list[dict[str, Any]] = []
    prefix = "shadow_oracle_"
    suffix = ".move"
    for entry in sorted(oracles_dir.iterdir(), key=lambda p: p.name):
        if not entry.is_file():
            continue
        name = entry.name
        if not (name.startswith(prefix) and name.endswith(suffix)):
            continue
        slug = name[len(prefix) : -len(suffix)].strip()
        if not slug:
            continue
        try:
            content = entry.read_text(encoding=UTF8_ENCODING, errors="ignore")
        except OSError:
            content = ""
        inferred = _infer_oracle_tier_and_targets(slug, content)
        oracles.append({
            "slug": slug,
            "tier": inferred["tier"],
            "source_file": name,
            "guarded_modules": inferred["guarded_modules"],
        })
    return oracles


def _collect_anchors_matching_hint(raw_hint: str, seeds: dict[str, str]) -> None:
    lower_hint = raw_hint.lower()
    for token, anchor in _CANONICAL_PROTOCOL_ANCHORS.items():
        if token in lower_hint:
            seeds[anchor] = EVIDENCE_VERIFIED_E2


def _collect_ledger_verified_seeds(ledger_path: Path, seeds: dict[str, str]) -> None:
    if not ledger_path.is_file():
        return
    try:
        lines = ledger_path.read_text(encoding=UTF8_ENCODING, errors="ignore").splitlines()
    except OSError:
        return
    for line in lines:
        line_s = line.strip()
        if not line_s:
            continue
        try:
            rec = json.loads(line_s)
        except json.JSONDecodeError:
            continue
        if not isinstance(rec, dict):
            continue
        tier = str(rec.get("evidence_tier") or "").strip().upper()
        if tier in _VERIFIED_TIERS:
            hint = f"{rec.get('protocol', '')} {rec.get('module', '')} {rec.get('function', '')}"
            _collect_anchors_matching_hint(hint, seeds)


def _collect_bounty_verified_seeds(bounties_path: Path, seeds: dict[str, str]) -> None:
    bounties_parsed = _read_json_file(bounties_path)
    if not isinstance(bounties_parsed, dict):
        return
    for entry in bounties_parsed.get("bounties") or []:
        if not isinstance(entry, dict):
            continue
        vstat = str(entry.get("verification_status") or "").strip().upper()
        if vstat not in _VERIFIED_TIERS:
            continue
        proto_text = " ".join(str(p or "") for p in (entry.get("protocols") or []))
        mod_text = str(entry.get("target_module") or "")
        _collect_anchors_matching_hint(f"{proto_text} {mod_text}", seeds)


def _load_verified_e2_seed_modules(
    ipc_root: Path,
    data_root: Path | None,
    repo_root: Path,
    protocol_modules: dict[str, dict[str, Any]],
) -> dict[str, str]:
    seeds: dict[str, str] = {}
    search_dirs: list[Path] = [ipc_root]
    if data_root is not None:
        search_dirs.append(data_root / "memory")
        search_dirs.append(data_root)
    search_dirs.append(repo_root / "data" / "memory")

    for directory in search_dirs:
        _collect_ledger_verified_seeds(directory / "verified_findings_ledger.jsonl", seeds)
        _collect_bounty_verified_seeds(directory / "latest_verified_bounties.json", seeds)

    # Also scan historical Group-1 Move security findings (strictly tagged EVIDENCE_GROUP_1, never VERIFIED_E2)
    bq_dirs = [
        repo_root / "data" / "cloud_results_backup" / "bigquery",
    ]
    if data_root is not None:
        bq_dirs.insert(0, data_root / "cloud_results_backup" / "bigquery")
    for fixed_bq in ("/srv/shadow/prod/data/cloud_results_backup/bigquery", "/srv/shadow/ref/data/cloud_results_backup/bigquery"):
        fp = Path(fixed_bq)
        if fp.is_dir():
            bq_dirs.append(fp)
    for bq_dir in bq_dirs:
        for fname in ("shadow_asi_arch__domain_group1_move_findings.json", "domain_group1_move_findings.json"):
            g1_file = bq_dir / fname
            if not g1_file.is_file():
                continue
            g1_rows = _read_json_file(g1_file)
            if isinstance(g1_rows, list):
                for item in g1_rows[:256]:
                    if not isinstance(item, dict):
                        continue
                    proto_h = str(item.get("protocol") or item.get("project") or item.get("target_protocol") or "")
                    mod_h = str(item.get("module") or item.get("module_name") or "")
                    hint = f"{proto_h} {mod_h}".lower()
                    for token, anchor in _CANONICAL_PROTOCOL_ANCHORS.items():
                        if token in hint and anchor not in seeds:
                            seeds[anchor] = EVIDENCE_GROUP_1
                break

    for mod_key, node in protocol_modules.items():
        if str(node.get("evidence_tier", "")).upper() in _VERIFIED_TIERS:
            seeds[mod_key] = str(node["evidence_tier"]).upper()

    if not any(mk in protocol_modules for mk in seeds):
        for anchor in _CANONICAL_GROUP1_ANCHORS:
            if anchor in protocol_modules:
                seeds[anchor] = EVIDENCE_GROUP_1

    return seeds


def _attach_leontief_contagion_edges(
    payload: LiveGraphPayload,
    prior_modules: list[str],
) -> None:
    seen_pairs: set[tuple[str, str]] = set()
    module_set = set(payload.protocol_modules.keys())

    for src_mod, dst_mod in _CANONICAL_PROTOCOL_COUPLINGS:
        if src_mod in module_set and dst_mod in module_set and src_mod != dst_mod:
            src_node = payload.protocol_modules[src_mod]
            dst_node = payload.protocol_modules[dst_mod]
            if (
                src_node["stage_effort_x"] > 0.0
                or dst_node["stage_effort_x"] > 0.0
                or src_node["e1_prior_raw"] > 0.0
                or dst_node["e1_prior_raw"] > 0.0
            ):
                pair = (src_mod, dst_mod)
                if pair not in seen_pairs:
                    seen_pairs.add(pair)
                    payload.leontief_edges.append({
                        "source_module": src_mod,
                        "target_module": dst_mod,
                        "stage_effort_x": round(max(src_node["stage_effort_x"], dst_node["stage_effort_x"]), 6),
                        "adjoint_y": round(max(src_node["adjoint_y"], dst_node["adjoint_y"]), 6),
                        "e1_prior_raw": round(max(src_node["e1_prior_raw"], dst_node["e1_prior_raw"]), 6),
                    })

    if not payload.leontief_edges and len(prior_modules) >= 2:
        ranked = sorted(
            prior_modules,
            key=lambda mk: (
                -payload.protocol_modules[mk]["stage_effort_x"],
                -payload.protocol_modules[mk]["e1_prior_raw"],
                mk,
            ),
        )
        hub = ranked[0]
        hub_node = payload.protocol_modules[hub]
        for other in ranked[1:]:
            pair = (hub, other)
            if pair in seen_pairs or hub == other:
                continue
            seen_pairs.add(pair)
            other_node = payload.protocol_modules[other]
            payload.leontief_edges.append({
                "source_module": hub,
                "target_module": other,
                "stage_effort_x": round(max(hub_node["stage_effort_x"], other_node["stage_effort_x"]), 6),
                "adjoint_y": round(max(hub_node["adjoint_y"], other_node["adjoint_y"]), 6),
                "e1_prior_raw": round(max(hub_node["e1_prior_raw"], other_node["e1_prior_raw"]), 6),
            })


def build_live_graph_payload(
    ipc_root: Path,
    data_root: Path | None = None,
    repo_root: Path | None = None,
) -> LiveGraphPayload:
    """Assemble live graph nodes, edges, and verified seeds from IPC + Leontief artifacts."""
    eff_repo = repo_root or REPO_ROOT
    payload = LiveGraphPayload()

    hotspots = _read_sheaf_tension_hotspots(ipc_root)
    for hs in hotspots:
        src_node = _ensure_module_node(payload.protocol_modules, hs["source_module"])
        dst_node = _ensure_module_node(payload.protocol_modules, hs["target_module"])
        _append_unique(src_node["interface_kinds"], hs["interface_kind"])
        _append_unique(dst_node["interface_kinds"], hs["interface_kind"])
        for dc in hs["recommended_defect_classes"]:
            _append_unique(src_node["defect_classes"], dc)
            _append_unique(dst_node["defect_classes"], dc)
        payload.sheaf_edges.append(hs)

    priors = _read_leontief_priors(ipc_root, data_root, eff_repo)
    prior_modules: list[str] = []
    for rec in priors:
        raw_key = rec.get("doc_package_key") or rec.get("move_package_digest") or "protocol"
        mod_key = _canonicalize_module_key(raw_key, rec.get("module_fn", ""))
        node = _ensure_module_node(payload.protocol_modules, mod_key)
        node["stage_effort_x"] = max(node["stage_effort_x"], rec["stage_effort_x"])
        node["adjoint_y"] = max(node["adjoint_y"], rec["adjoint_y"])
        node["e1_prior_raw"] = max(node["e1_prior_raw"], rec["e1_prior_raw"])
        if rec.get("move_package_digest"):
            node["package_digest"] = rec["move_package_digest"]
        if rec.get("hdc_hv64_hex"):
            node["hdc_hv64_hex"] = rec["hdc_hv64_hex"]
        if mod_key not in prior_modules:
            prior_modules.append(mod_key)

    _attach_leontief_contagion_edges(payload, prior_modules)

    facts = _read_static_datalog_facts(ipc_root)
    for fact in facts:
        mod_node = _ensure_module_node(payload.protocol_modules, fact["module_key"])
        mod_node["static_flag_count"] += 1
        for dc in fact.get("defect_classes") or ():
            _append_unique(mod_node["defect_classes"], dc)
        payload.static_facts.append(fact)
        payload.flags_edges.append({
            "fact_id": fact["fact_id"],
            "module_key": fact["module_key"],
            "tool": fact["tool"],
            "severity": fact["severity"],
        })

    oracles = _read_recombined_oracles(ipc_root)
    for orc in oracles:
        payload.recombined_oracles.append({
            "slug": orc["slug"],
            "tier": orc["tier"],
            "source_file": orc["source_file"],
        })
        for mod_key in orc["guarded_modules"]:
            mod_node = _ensure_module_node(payload.protocol_modules, mod_key)
            mod_node["oracle_guard_count"] += 1
            payload.guards_edges.append({
                "slug": orc["slug"],
                "module_key": mod_key,
                "tier": orc["tier"],
            })

    verified_seeds = _load_verified_e2_seed_modules(ipc_root, data_root, eff_repo, payload.protocol_modules)
    for mod_key, tier in verified_seeds.items():
        if mod_key in payload.protocol_modules:
            payload.protocol_modules[mod_key]["evidence_tier"] = tier
            payload.protocol_modules[mod_key]["evidence_origin"] = (
                "verified_ledger" if tier == EVIDENCE_VERIFIED_E2 else "canonical_group1_anchor"
            )
    payload.verified_seed_modules = {
        mk: tier for mk, tier in verified_seeds.items() if mk in payload.protocol_modules
    }
    payload.sources_loaded = {
        "sheaf_hotspots": len(hotspots),
        "leontief_priors": len(priors),
        "static_datalog_facts": len(facts),
        "recombined_oracles": len(oracles),
    }
    return payload


def _build_cypher_merge_batches(payload: LiveGraphPayload, updated_at: str) -> dict[str, list[dict[str, Any]]]:
    module_rows = [
        {
            "module_key": mk,
            "protocol": node["protocol"],
            "stage_effort_x": float(node["stage_effort_x"]),
            "adjoint_y": float(node["adjoint_y"]),
            "e1_prior_raw": float(node["e1_prior_raw"]),
            "evidence_tier": str(node["evidence_tier"]),
            "updated_at": updated_at,
        }
        for mk, node in sorted(payload.protocol_modules.items())
    ]
    oracle_rows = [
        {
            "slug": orc["slug"],
            "tier": orc["tier"],
            "source_file": orc["source_file"],
            "updated_at": updated_at,
        }
        for orc in payload.recombined_oracles
    ]
    fact_rows = [
        {
            "fact_id": fact["fact_id"],
            "tool": fact["tool"],
            "rule_id": fact["rule_id"],
            "severity": fact["severity"],
            "updated_at": updated_at,
        }
        for fact in payload.static_facts
    ]
    return {
        "modules": module_rows,
        "oracles": oracle_rows,
        "facts": fact_rows,
        "sheaf_edges": list(payload.sheaf_edges),
        "leontief_edges": list(payload.leontief_edges),
        "guards_edges": list(payload.guards_edges),
        "flags_edges": list(payload.flags_edges),
    }


_CYPHER_NODE_QUERIES: tuple[tuple[str, str], ...] = (
    (
        "modules",
        "UNWIND $rows AS row "
        f"MERGE (m:{NODE_PROTOCOL_MODULE} {{module_key: row.module_key}}) "
        "SET m.protocol = row.protocol, m.stage_effort_x = row.stage_effort_x, "
        "m.adjoint_y = row.adjoint_y, m.e1_prior_raw = row.e1_prior_raw, "
        "m.evidence_tier = row.evidence_tier, m.updated_at = row.updated_at "
        "RETURN count(m) AS merged",
    ),
    (
        "oracles",
        "UNWIND $rows AS row "
        f"MERGE (o:{NODE_RECOMBINED_ORACLE} {{slug: row.slug}}) "
        "SET o.tier = row.tier, o.source_file = row.source_file, o.updated_at = row.updated_at "
        "RETURN count(o) AS merged",
    ),
    (
        "facts",
        "UNWIND $rows AS row "
        f"MERGE (f:{NODE_STATIC_FACT} {{fact_id: row.fact_id}}) "
        "SET f.tool = row.tool, f.rule_id = row.rule_id, "
        "f.severity = row.severity, f.updated_at = row.updated_at "
        "RETURN count(f) AS merged",
    ),
)

_CYPHER_EDGE_QUERIES: tuple[tuple[str, str], ...] = (
    (
        "sheaf_edges",
        "UNWIND $rows AS row "
        f"MATCH (u:{NODE_PROTOCOL_MODULE} {{module_key: row.source_module}}) "
        f"MATCH (v:{NODE_PROTOCOL_MODULE} {{module_key: row.target_module}}) "
        f"MERGE (u)-[r:{EDGE_SHEAF_TENSION} {{interface_kind: row.interface_kind}}]->(v) "
        "SET r.tension_score = row.tension_score, r.adjoint_sensitivity = row.adjoint_sensitivity "
        "RETURN count(r) AS merged",
    ),
    (
        "leontief_edges",
        "UNWIND $rows AS row "
        f"MATCH (u:{NODE_PROTOCOL_MODULE} {{module_key: row.source_module}}) "
        f"MATCH (v:{NODE_PROTOCOL_MODULE} {{module_key: row.target_module}}) "
        f"MERGE (u)-[r:{EDGE_LEONTIEF_CONTAGION}]->(v) "
        "SET r.stage_effort_x = row.stage_effort_x, r.adjoint_y = row.adjoint_y, "
        "r.e1_prior_raw = row.e1_prior_raw "
        "RETURN count(r) AS merged",
    ),
    (
        "guards_edges",
        "UNWIND $rows AS row "
        f"MATCH (o:{NODE_RECOMBINED_ORACLE} {{slug: row.slug}}) "
        f"MATCH (m:{NODE_PROTOCOL_MODULE} {{module_key: row.module_key}}) "
        f"MERGE (o)-[r:{EDGE_GUARDS_MODULE}]->(m) "
        "SET r.tier = row.tier "
        "RETURN count(r) AS merged",
    ),
    (
        "flags_edges",
        "UNWIND $rows AS row "
        f"MATCH (f:{NODE_STATIC_FACT} {{fact_id: row.fact_id}}) "
        f"MATCH (m:{NODE_PROTOCOL_MODULE} {{module_key: row.module_key}}) "
        f"MERGE (f)-[r:{EDGE_FLAGS_MODULE}]->(m) "
        "SET r.tool = row.tool, r.severity = row.severity "
        "RETURN count(r) AS merged",
    ),
)

_ARCADEDB_ADDITIVE_DDL: tuple[str, ...] = (
    f"CREATE VERTEX TYPE {NODE_PROTOCOL_MODULE} IF NOT EXISTS",
    f"CREATE VERTEX TYPE {NODE_RECOMBINED_ORACLE} IF NOT EXISTS",
    f"CREATE VERTEX TYPE {NODE_STATIC_FACT} IF NOT EXISTS",
    f"CREATE EDGE TYPE {EDGE_SHEAF_TENSION} IF NOT EXISTS",
    f"CREATE EDGE TYPE {EDGE_LEONTIEF_CONTAGION} IF NOT EXISTS",
    f"CREATE EDGE TYPE {EDGE_GUARDS_MODULE} IF NOT EXISTS",
    f"CREATE EDGE TYPE {EDGE_FLAGS_MODULE} IF NOT EXISTS",
)


def _extract_merged_count(result_obj: Any, fallback_count: int) -> int:
    if result_obj is None:
        return fallback_count
    if hasattr(result_obj, "single"):
        rec = result_obj.single()
        if rec is not None:
            try:
                return int(rec["merged"])
            except (KeyError, TypeError, ValueError):
                return fallback_count
    if isinstance(result_obj, dict):
        rows = result_obj.get("result")
        if isinstance(rows, list) and rows and isinstance(rows[0], dict) and "merged" in rows[0]:
            try:
                return int(rows[0]["merged"])
            except (TypeError, ValueError):
                return fallback_count
    return fallback_count


def sync_live_graph_to_neo4j(
    payload: LiveGraphPayload,
    *,
    repo_root: Path = REPO_ROOT,
    driver_factory: Callable[..., Any] | None = None,
    uri: str | None = None,
    enable_live_probe: bool = True,
) -> dict[str, Any]:
    """Idempotently MERGE live nodes and edges into Neo4j via parameterized UNWIND batches."""
    endpoint = _resolve_neo4j_endpoint(repo_root, explicit_uri=uri)
    updated_at = _utc_now_iso()
    batches = _build_cypher_merge_batches(payload, updated_at)
    total_input = sum(len(v) for v in batches.values())
    if total_input == 0:
        return {
            "status": STATUS_SKIPPED_EMPTY,
            "uri": endpoint["uri"],
            "nodes_merged": 0,
            "edges_merged": 0,
        }

    if driver_factory is None:
        if not endpoint["auth_none"] and endpoint["secret"] is None:
            return {
                "status": STATUS_AUTH_NOT_CONFIGURED,
                "uri": endpoint["uri"],
                "nodes_merged": 0,
                "edges_merged": 0,
            }
        parsed_uri = urllib.parse.urlparse(endpoint["uri"])
        if enable_live_probe and not _is_tcp_port_open(parsed_uri.hostname or "localhost", parsed_uri.port or 7687):
            return {
                "status": STATUS_UNAVAILABLE,
                "uri": endpoint["uri"],
                "nodes_merged": 0,
                "edges_merged": 0,
            }
        try:
            from neo4j import GraphDatabase  # type: ignore

            driver_factory = GraphDatabase.driver
        except ImportError:
            return {
                "status": STATUS_UNAVAILABLE,
                "uri": endpoint["uri"],
                "nodes_merged": 0,
                "edges_merged": 0,
                "error": "neo4j driver not installed",
            }

    auth_arg = None if endpoint["auth_none"] else (endpoint["user"], endpoint["secret"])
    nodes_merged = 0
    edges_merged = 0
    driver = None
    try:
        driver = driver_factory(endpoint["uri"], auth=auth_arg, connection_timeout=3.0)
        with driver.session() as session:
            for key, cypher in _CYPHER_NODE_QUERIES:
                rows = batches[key]
                if rows:
                    res = session.run(cypher, {"rows": rows})
                    nodes_merged += _extract_merged_count(res, len(rows))
            for key, cypher in _CYPHER_EDGE_QUERIES:
                rows = batches[key]
                if rows:
                    res = session.run(cypher, {"rows": rows})
                    edges_merged += _extract_merged_count(res, len(rows))
        return {
            "status": STATUS_SYNCED,
            "uri": endpoint["uri"],
            "nodes_merged": nodes_merged,
            "edges_merged": edges_merged,
        }
    except (OSError, RuntimeError, ValueError, TypeError) as exc:
        return {
            "status": STATUS_UNAVAILABLE,
            "uri": endpoint["uri"],
            "nodes_merged": nodes_merged,
            "edges_merged": edges_merged,
            "error": str(exc),
        }
    finally:
        if driver is not None and hasattr(driver, "close"):
            try:
                driver.close()
            except OSError as close_exc:
                _ = close_exc


def _arcadedb_http_post(
    http_url: str,
    path: str,
    body: dict[str, Any],
    *,
    user: str,
    secret: str | None,
    timeout_s: float = 4.0,
) -> dict[str, Any]:
    url = f"{http_url}{path}"
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
    }
    if user and secret is not None:
        raw_creds = f"{user}:{secret}".encode(UTF8_ENCODING)
        headers["Authorization"] = f"Basic {base64.b64encode(raw_creds).decode('ascii')}"
    data_bytes = json.dumps(body, allow_nan=False).encode(UTF8_ENCODING)
    req = urllib.request.Request(url, data=data_bytes, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        text = resp.read().decode(UTF8_ENCODING, errors="replace").strip()
        return json.loads(text) if text else {"status": "OK", "http_status": resp.status}


def _check_arcadedb_offline_status(
    endpoint: dict[str, Any],
    enable_live_probe: bool,
) -> str | None:
    parsed_url = urllib.parse.urlparse(endpoint["http_url"])
    port_open = (
        _is_tcp_port_open(parsed_url.hostname or "localhost", parsed_url.port or 2480)
        if enable_live_probe
        else False
    )
    if not endpoint["explicitly_selected"] and not port_open:
        return STATUS_UNAVAILABLE
    if endpoint["secret"] is None:
        return STATUS_AUTH_NOT_CONFIGURED
    if not port_open:
        return STATUS_UNAVAILABLE
    return None


def _parse_arcadedb_semver(version_str: str | None) -> tuple[int, int, int] | None:
    if not version_str:
        return None
    import re as _re

    m = _re.search(r"(\d+)\.(\d+)\.(\d+)", str(version_str))
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2)), int(m.group(3)))


def _is_loopback_http_url(url: str) -> bool:
    import urllib.parse as _urlparse

    parsed = _urlparse.urlparse(str(url or "").strip())
    host = (parsed.hostname or "").strip().lower()
    return host in {"127.0.0.1", "localhost", "::1"}


def _evaluate_arcadedb_security_guard(
    http_url: str,
    *,
    server_version: str | None = None,
    allow_non_loopback: bool = False,
    neo4j_active: bool = False,
    node_role: str | None = None,
) -> str | None:
    """Enforce Rule 30 ArcadeDB CVE hardening (>= 26.10.1, loopback-only, no Neo4j/Jetson co-residency)."""
    role = (node_role or os.environ.get("SHADOW_NODE_ROLE", "")).strip().lower()
    if role == "jetson":
        return "BLOCKED_ARCADEDB_JETSON_RAM_GUARD"
    if not allow_non_loopback and not _is_loopback_http_url(http_url):
        return "BLOCKED_ARCADEDB_NON_LOOPBACK"
    if neo4j_active or os.environ.get("SHADOW_ARCADEDB_FORBID_WITH_NEO4J", "0").strip() == "1":
        return "BLOCKED_ARCADEDB_NEO4J_CORESIDENCY"
    parsed_ver = _parse_arcadedb_semver(server_version or os.environ.get("SHADOW_ARCADEDB_VERSION"))
    if parsed_ver is None or parsed_ver < (26, 10, 1):
        return "BLOCKED_ARCADEDB_CVE_VERSION"
    return None


def sync_live_graph_to_arcadedb(
    payload: LiveGraphPayload,
    *,
    transport: Callable[[str, str, dict[str, Any] | None], dict[str, Any]] | None = None,
    http_url: str | None = None,
    database: str | None = None,
    enable_live_probe: bool = True,
    server_version: str | None = None,
    allow_non_loopback: bool = False,
    neo4j_active: bool = False,
    node_role: str | None = None,
) -> dict[str, Any]:
    """Idempotently MERGE live nodes and edges into ArcadeDB via HTTP `/api/v1/command/<db>` OpenCypher."""
    endpoint = _resolve_arcadedb_endpoint(explicit_url=http_url, explicit_db=database)
    guard_status = _evaluate_arcadedb_security_guard(
        endpoint["http_url"],
        server_version=server_version,
        allow_non_loopback=allow_non_loopback,
        neo4j_active=neo4j_active,
        node_role=node_role,
    )
    if guard_status is not None:
        return {
            "status": guard_status,
            "http_url": endpoint["http_url"],
            "database": endpoint["database"],
            "nodes_merged": 0,
            "edges_merged": 0,
        }
    updated_at = _utc_now_iso()
    batches = _build_cypher_merge_batches(payload, updated_at)
    total_input = sum(len(v) for v in batches.values())
    if total_input == 0:
        return {
            "status": STATUS_SKIPPED_EMPTY,
            "http_url": endpoint["http_url"],
            "database": endpoint["database"],
            "nodes_merged": 0,
            "edges_merged": 0,
        }

    if transport is None:
        offline_status = _check_arcadedb_offline_status(endpoint, enable_live_probe)
        if offline_status is not None:
            return {
                "status": offline_status,
                "http_url": endpoint["http_url"],
                "database": endpoint["database"],
                "nodes_merged": 0,
                "edges_merged": 0,
            }

    cmd_path = f"/api/v1/command/{endpoint['database']}"

    def _dispatch(body: dict[str, Any]) -> dict[str, Any]:
        if transport is not None:
            return transport("POST", cmd_path, body)
        return _arcadedb_http_post(
            endpoint["http_url"],
            cmd_path,
            body,
            user=endpoint["user"],
            secret=endpoint["secret"],
        )

    nodes_merged = 0
    edges_merged = 0
    try:
        for ddl in _ARCADEDB_ADDITIVE_DDL:
            _dispatch({"language": "sql", "command": ddl})
        for key, cypher in _CYPHER_NODE_QUERIES:
            rows = batches[key]
            if rows:
                resp = _dispatch({"language": "cypher", "command": cypher, "params": {"rows": rows}})
                nodes_merged += _extract_merged_count(resp, len(rows))
        for key, cypher in _CYPHER_EDGE_QUERIES:
            rows = batches[key]
            if rows:
                resp = _dispatch({"language": "cypher", "command": cypher, "params": {"rows": rows}})
                edges_merged += _extract_merged_count(resp, len(rows))
        return {
            "status": STATUS_SYNCED,
            "http_url": endpoint["http_url"],
            "database": endpoint["database"],
            "nodes_merged": nodes_merged,
            "edges_merged": edges_merged,
        }
    except (urllib.error.URLError, OSError, RuntimeError, ValueError, TypeError, json.JSONDecodeError) as exc:
        return {
            "status": STATUS_UNAVAILABLE,
            "http_url": endpoint["http_url"],
            "database": endpoint["database"],
            "nodes_merged": nodes_merged,
            "edges_merged": edges_merged,
            "error": str(exc),
        }


def sync_live_graph_to_duckpgq_sqlite(
    payload: LiveGraphPayload,
    sqlite_path: Path,
) -> dict[str, Any]:
    """Additively upsert `pgq_vertices` & `pgq_edges` into `duckpgq_graph.sqlite3` via INSERT OR REPLACE."""
    sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    updated_at = _utc_now_iso()

    vertex_rows: list[tuple[str, str, str, str, str, str]] = []
    for mk, node in sorted(payload.protocol_modules.items()):
        vertex_rows.append((
            f"mod::{mk}",
            NODE_PROTOCOL_MODULE,
            str(node["protocol"]),
            mk,
            json.dumps(node, sort_keys=True),
            updated_at,
        ))
    for orc in payload.recombined_oracles:
        vertex_rows.append((
            f"orc::{orc['slug']}",
            NODE_RECOMBINED_ORACLE,
            "shadow_oracle",
            orc["slug"],
            json.dumps(orc, sort_keys=True),
            updated_at,
        ))
    for fact in payload.static_facts:
        vertex_rows.append((
            f"fact::{fact['fact_id']}",
            NODE_STATIC_FACT,
            str(fact["tool"]),
            fact["module_key"],
            json.dumps(fact, sort_keys=True),
            updated_at,
        ))

    edge_rows: list[tuple[str, str, str, str, float, str, str]] = []
    for edge in payload.sheaf_edges:
        eid = f"sheaf|{edge['source_module']}|{edge['target_module']}|{edge['interface_kind']}"
        weight = max(1e-6, float(edge["tension_score"]) * (1.0 + float(edge["adjoint_sensitivity"])))
        edge_rows.append((
            eid,
            f"mod::{edge['source_module']}",
            f"mod::{edge['target_module']}",
            EDGE_SHEAF_TENSION,
            round(weight, 6),
            json.dumps(edge, sort_keys=True),
            updated_at,
        ))
    for edge in payload.leontief_edges:
        eid = f"leontief|{edge['source_module']}|{edge['target_module']}"
        weight = max(1e-6, float(edge["stage_effort_x"]) * max(float(edge["adjoint_y"]), 0.1) + float(edge["e1_prior_raw"]))
        edge_rows.append((
            eid,
            f"mod::{edge['source_module']}",
            f"mod::{edge['target_module']}",
            EDGE_LEONTIEF_CONTAGION,
            round(weight, 6),
            json.dumps(edge, sort_keys=True),
            updated_at,
        ))
    for edge in payload.guards_edges:
        eid = f"guards|{edge['slug']}|{edge['module_key']}"
        edge_rows.append((
            eid,
            f"orc::{edge['slug']}",
            f"mod::{edge['module_key']}",
            EDGE_GUARDS_MODULE,
            1.0,
            json.dumps(edge, sort_keys=True),
            updated_at,
        ))
    for edge in payload.flags_edges:
        eid = f"flags|{edge['fact_id']}|{edge['module_key']}"
        edge_rows.append((
            eid,
            f"fact::{edge['fact_id']}",
            f"mod::{edge['module_key']}",
            EDGE_FLAGS_MODULE,
            1.0,
            json.dumps(edge, sort_keys=True),
            updated_at,
        ))

    conn = sqlite3.connect(str(sqlite_path), timeout=5.0)
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        conn.execute("PRAGMA wal_autocheckpoint=0;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS pgq_vertices (
                vertex_id TEXT PRIMARY KEY,
                node_label TEXT NOT NULL,
                protocol TEXT NOT NULL,
                module_key TEXT NOT NULL,
                properties_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            ) STRICT;
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS pgq_edges (
                edge_id TEXT PRIMARY KEY,
                src_id TEXT NOT NULL,
                dst_id TEXT NOT NULL,
                edge_type TEXT NOT NULL,
                weight REAL NOT NULL,
                properties_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            ) STRICT;
            """
        )
        with conn:
            if vertex_rows:
                conn.executemany(
                    "INSERT OR REPLACE INTO pgq_vertices VALUES (?, ?, ?, ?, ?, ?)",
                    vertex_rows,
                )
            if edge_rows:
                conn.executemany(
                    "INSERT OR REPLACE INTO pgq_edges VALUES (?, ?, ?, ?, ?, ?, ?)",
                    edge_rows,
                )
        total_vertices = int(conn.execute("SELECT COUNT(*) FROM pgq_vertices").fetchone()[0])
        total_edges = int(conn.execute("SELECT COUNT(*) FROM pgq_edges").fetchone()[0])
    finally:
        conn.close()

    return {
        "status": STATUS_SYNCED,
        "sqlite_path": str(sqlite_path),
        "vertices_merged": len(vertex_rows),
        "edges_merged": len(edge_rows),
        "total_vertices": total_vertices,
        "total_edges": total_edges,
    }


def _collect_analytics_edges(payload: LiveGraphPayload) -> list[dict[str, Any]]:
    unified: list[dict[str, Any]] = []
    for edge in payload.sheaf_edges:
        weight = max(0.05, float(edge["tension_score"]) * (1.0 + float(edge["adjoint_sensitivity"])))
        unified.append({
            "source": edge["source_module"],
            "target": edge["target_module"],
            "edge_type": EDGE_SHEAF_TENSION,
            "interface_kind": edge["interface_kind"],
            "weight": round(weight, 6),
        })
    for edge in payload.leontief_edges:
        weight = max(0.05, float(edge["stage_effort_x"]) * max(float(edge["adjoint_y"]), 0.1) + float(edge["e1_prior_raw"]))
        unified.append({
            "source": edge["source_module"],
            "target": edge["target_module"],
            "edge_type": EDGE_LEONTIEF_CONTAGION,
            "interface_kind": "Leontief-Contagion",
            "weight": round(weight, 6),
        })
    return unified


def _normalize_node_list(nodes: Sequence[str] | dict[str, Any], edges: Sequence[dict[str, Any]]) -> list[str]:
    node_set: set[str] = set()
    if isinstance(nodes, dict):
        node_set.update(str(k) for k in nodes.keys())
    else:
        node_set.update(str(n) for n in nodes)
    for edge in edges:
        src = str(edge.get("source") or edge.get("source_module") or "").strip()
        dst = str(edge.get("target") or edge.get("target_module") or "").strip()
        if src:
            node_set.add(src)
        if dst:
            node_set.add(dst)
    return sorted(node_set)


def _edge_endpoints_and_weight(edge: dict[str, Any]) -> dict[str, Any]:
    src = str(edge.get("source") or edge.get("source_module") or "").strip()
    dst = str(edge.get("target") or edge.get("target_module") or "").strip()
    raw_weight = edge.get("weight")
    if raw_weight is None:
        raw_weight = edge.get("tension_score", edge.get("stage_effort_x", 1.0))
    weight = max(0.0, _safe_float(raw_weight, 1.0))
    return {
        "source": src,
        "target": dst,
        "weight": weight,
        "edge_type": str(edge.get("edge_type") or EDGE_SHEAF_TENSION).strip(),
        "interface_kind": str(edge.get("interface_kind") or "").strip(),
    }


def _estimate_spectral_radius(matrix: np.ndarray) -> float:
    n = matrix.shape[0]
    if n == 0 or not np.any(matrix):
        return 0.0
    if n <= 256:
        eigvals = np.linalg.eigvals(matrix)
        return float(np.max(np.abs(eigvals))) if eigvals.size else 0.0
    vec = np.ones(n, dtype=np.float64) / math.sqrt(n)
    radius = 0.0
    for _ in range(120):
        nxt = matrix @ vec
        norm = float(np.linalg.norm(nxt, ord=2))
        if norm <= 1e-15:
            return 0.0
        vec = nxt / norm
        radius = norm
    return radius


def compute_katz_leontief_centrality(
    nodes: Sequence[str] | dict[str, Any],
    edges: Sequence[dict[str, Any]],
    *,
    damping_factor: float = 0.85,
    top_k: int = 15,
) -> dict[str, Any]:
    """Compute Katz-Leontief centrality: `(I - alpha * A^T)^(-1) * e` with `alpha = 0.85 / max(1.0, rho(A) + 0.1)`."""
    labels = _normalize_node_list(nodes, edges)
    n = len(labels)
    if n == 0:
        return {
            "alpha": float(damping_factor),
            "spectral_radius": 0.0,
            "residual_linf": 0.0,
            "scores": {},
            "top_katz_nodes": [],
        }

    idx_of = {label: i for i, label in enumerate(labels)}
    adj = np.zeros((n, n), dtype=np.float64)
    for raw_edge in edges:
        parsed = _edge_endpoints_and_weight(raw_edge)
        src, dst, weight = parsed["source"], parsed["target"], parsed["weight"]
        if src in idx_of and dst in idx_of and weight > 0.0:
            adj[idx_of[src], idx_of[dst]] += weight

    rho = _estimate_spectral_radius(adj)
    eff_damping = min(max(float(damping_factor), 0.05), 0.99)
    alpha = eff_damping / max(1.0, rho + 0.1)
    system = np.eye(n, dtype=np.float64) - alpha * adj.T
    rhs = np.ones(n, dtype=np.float64)
    centrality = np.linalg.solve(system, rhs)
    residual = system @ centrality - rhs
    residual_linf = float(np.max(np.abs(residual))) if residual.size else 0.0

    scores = {labels[i]: round(float(centrality[i]), 6) for i in range(n)}
    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    top_nodes = [
        {
            "rank": rank,
            "module_key": mod_key,
            "protocol": _extract_protocol_from_module_key(mod_key),
            "katz_score": score,
        }
        for rank, (mod_key, score) in enumerate(ranked[: max(1, int(top_k))], start=1)
    ]
    return {
        "alpha": round(alpha, 8),
        "spectral_radius": round(rho, 8),
        "residual_linf": residual_linf,
        "scores": scores,
        "top_katz_nodes": top_nodes,
    }


def _has_any_token(text: str, tokens: tuple[str, ...]) -> bool:
    lower = text.lower()
    return any(tok in lower for tok in tokens)


def _classify_attack_roles(
    labels: list[str],
    edges: Sequence[dict[str, Any]],
) -> dict[str, set[str]]:
    flash_sources: set[str] = set()
    oracle_nodes: set[str] = set()
    pool_sinks: set[str] = set()

    for label in labels:
        if _has_any_token(label, _FLASH_LOAN_TOKENS):
            flash_sources.add(label)
        if _has_any_token(label, _ORACLE_SHEAF_TOKENS):
            oracle_nodes.add(label)
        if _has_any_token(label, _POOL_LENDING_TOKENS):
            pool_sinks.add(label)

    for raw_edge in edges:
        parsed = _edge_endpoints_and_weight(raw_edge)
        src, dst = parsed["source"], parsed["target"]
        iface_low = parsed["interface_kind"].lower()
        etype_low = parsed["edge_type"].lower()
        if "flash" in iface_low or "flash" in etype_low:
            if src:
                flash_sources.add(src)
        if "oracle" in iface_low or "oracle" in etype_low:
            if src:
                oracle_nodes.add(src)
            if dst:
                oracle_nodes.add(dst)

    return {
        "flash_sources": flash_sources,
        "oracle_nodes": oracle_nodes,
        "pool_sinks": pool_sinks,
    }


def _bfs_attack_paths_from_source(
    source: str,
    adj: dict[str, list[dict[str, Any]]],
    oracle_nodes: set[str],
    pool_sinks: set[str],
    eff_max_hops: int,
    seen_pairs: set[tuple[str, str]],
) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    source_is_oracle = source in oracle_nodes
    queue: deque[dict[str, Any]] = deque([
        {
            "node": source,
            "seen_oracle": source_is_oracle,
            "path": [source],
            "edge_types": [],
            "waypoints": [source] if source_is_oracle else [],
            "weight_sum": 0.0,
        }
    ])
    visited_states: set[tuple[str, bool]] = {(source, source_is_oracle)}

    while queue:
        state = queue.popleft()
        if len(state["path"]) - 1 >= eff_max_hops:
            continue
        for edge in adj.get(state["node"], ()):
            nxt = edge["target"]
            if nxt in state["path"]:
                continue
            sheaf_or_oracle = (
                edge["edge_type"] == EDGE_SHEAF_TENSION
                or _has_any_token(edge["interface_kind"], _ORACLE_SHEAF_TOKENS)
            )
            nxt_oracle = bool(state["seen_oracle"] or (nxt in oracle_nodes) or sheaf_or_oracle)
            nxt_path = state["path"] + [nxt]
            nxt_etypes = state["edge_types"] + [edge["edge_type"]]
            nxt_waypoints = list(state["waypoints"])
            if (nxt in oracle_nodes or sheaf_or_oracle) and nxt not in nxt_waypoints:
                nxt_waypoints.append(nxt)
            nxt_weight = state["weight_sum"] + float(edge["weight"])
            hops = len(nxt_path) - 1

            if hops >= 2 and nxt_oracle and nxt in pool_sinks and (source, nxt) not in seen_pairs:
                seen_pairs.add((source, nxt))
                found.append({
                    "source": source,
                    "target": nxt,
                    "hop_count": hops,
                    "path": nxt_path,
                    "edge_types": nxt_etypes,
                    "sheaf_oracle_waypoints": nxt_waypoints,
                    "path_risk_score": round(nxt_weight / max(1, hops), 6),
                })

            state_key = (nxt, nxt_oracle)
            if state_key not in visited_states and hops < eff_max_hops:
                visited_states.add(state_key)
                queue.append({
                    "node": nxt,
                    "seen_oracle": nxt_oracle,
                    "path": nxt_path,
                    "edge_types": nxt_etypes,
                    "waypoints": nxt_waypoints,
                    "weight_sum": nxt_weight,
                })
    return found


def find_shortest_flash_oracle_attack_paths(
    nodes: Sequence[str] | dict[str, Any],
    edges: Sequence[dict[str, Any]],
    *,
    max_hops: int = 5,
    max_paths: int = 20,
) -> list[dict[str, Any]]:
    """Find shortest multi-hop attack paths (`FlashLoan -> Sheaf/Oracle -> Pool/Lending`) via BFS (`ANY SHORTEST`)."""
    labels = _normalize_node_list(nodes, edges)
    if not labels or not edges:
        return []

    adj: dict[str, list[dict[str, Any]]] = {label: [] for label in labels}
    for raw_edge in edges:
        parsed = _edge_endpoints_and_weight(raw_edge)
        if parsed["source"] in adj and parsed["target"] in adj and parsed["source"] != parsed["target"]:
            adj[parsed["source"]].append(parsed)
    for key in adj:
        adj[key].sort(key=lambda e: (-e["weight"], e["target"]))

    roles = _classify_attack_roles(labels, edges)
    eff_max_hops = max(2, int(max_hops))
    found_paths: list[dict[str, Any]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for source in sorted(roles["flash_sources"]):
        found_paths.extend(
            _bfs_attack_paths_from_source(
                source,
                adj,
                roles["oracle_nodes"],
                roles["pool_sinks"],
                eff_max_hops,
                seen_pairs,
            )
        )

    found_paths.sort(key=lambda item: (item["hop_count"], -item["path_risk_score"], item["source"], item["target"]))
    return found_paths[: max(1, int(max_paths))]


def _compute_wcc_components(labels: list[str], undirected: dict[str, list[str]]) -> list[dict[str, Any]]:
    visited: set[str] = set()
    components: list[dict[str, Any]] = []
    for start in labels:
        if start in visited:
            continue
        comp_nodes: list[str] = []
        queue: deque[str] = deque([start])
        visited.add(start)
        while queue:
            curr = queue.popleft()
            comp_nodes.append(curr)
            for nb in undirected[curr]:
                if nb not in visited:
                    visited.add(nb)
                    queue.append(nb)
        comp_nodes.sort()
        components.append({
            "component_id": f"WCC-{len(components) + 1:03d}",
            "size": len(comp_nodes),
            "nodes": comp_nodes,
        })
    components.sort(key=lambda c: (-c["size"], c["nodes"][0]))
    return components


def _tarjan_visit_component(
    start: str,
    undirected: dict[str, list[str]],
    disc: dict[str, int],
    low: dict[str, int],
    parent: dict[str, str | None],
    articulations: set[str],
    bridges: set[tuple[str, str]],
    timer: int,
) -> int:
    disc[start] = timer
    low[start] = timer
    timer += 1
    parent[start] = None
    root_children = 0
    stack: list[list[Any]] = [[start, 0]]

    while stack:
        frame = stack[-1]
        u = str(frame[0])
        idx = int(frame[1])
        neighbors = undirected[u]
        if idx < len(neighbors):
            v = neighbors[idx]
            frame[1] = idx + 1
            if v not in disc:
                parent[v] = u
                if u == start:
                    root_children += 1
                disc[v] = timer
                low[v] = timer
                timer += 1
                stack.append([v, 0])
            elif v != parent[u]:
                low[u] = min(low[u], disc[v])
        else:
            stack.pop()
            p = parent[u]
            if p is not None:
                low[p] = min(low[p], low[u])
                if low[u] > disc[p]:
                    bridges.add((p, u) if p < u else (u, p))
                if p != start and low[u] >= disc[p]:
                    articulations.add(p)

    if root_children >= 2:
        articulations.add(start)
    return timer


def _tarjan_bridges_and_articulations(
    labels: list[str],
    undirected: dict[str, list[str]],
) -> dict[str, Any]:
    disc: dict[str, int] = {}
    low: dict[str, int] = {}
    parent: dict[str, str | None] = {}
    articulations: set[str] = set()
    bridges: set[tuple[str, str]] = set()
    timer = 0

    for start in labels:
        if start not in disc:
            timer = _tarjan_visit_component(
                start,
                undirected,
                disc,
                low,
                parent,
                articulations,
                bridges,
                timer,
            )

    return {
        "bridges": [{"source": u, "target": v} for u, v in sorted(bridges)],
        "articulation_points": sorted(articulations),
    }


def compute_contagion_components_and_bridges(
    nodes: Sequence[str] | dict[str, Any],
    edges: Sequence[dict[str, Any]],
    *,
    top_k: int = 15,
) -> dict[str, Any]:
    """Compute Weakly Connected Components (WCC), Tarjan bridges, articulation points, and Cross-Protocol Hub scores."""
    labels = _normalize_node_list(nodes, edges)
    if not labels:
        return {
            "wcc_count": 0,
            "largest_wcc_size": 0,
            "components": [],
            "bridges": [],
            "articulation_points": [],
            "bridge_hubs": [],
        }

    neighbor_sets: dict[str, set[str]] = {label: set() for label in labels}
    for raw_edge in edges:
        parsed = _edge_endpoints_and_weight(raw_edge)
        src, dst = parsed["source"], parsed["target"]
        if src in neighbor_sets and dst in neighbor_sets and src != dst:
            neighbor_sets[src].add(dst)
            neighbor_sets[dst].add(src)
    undirected = {label: sorted(nbs) for label, nbs in neighbor_sets.items()}

    components = _compute_wcc_components(labels, undirected)
    tarjan = _tarjan_bridges_and_articulations(labels, undirected)
    articulation_set = set(tarjan["articulation_points"])

    incident_bridges: dict[str, int] = {label: 0 for label in labels}
    for br in tarjan["bridges"]:
        incident_bridges[br["source"]] += 1
        incident_bridges[br["target"]] += 1

    max_degree = max((len(nbs) for nbs in undirected.values()), default=1) or 1
    hubs: list[dict[str, Any]] = []
    for label in labels:
        proto = _extract_protocol_from_module_key(label)
        nbs = undirected[label]
        distinct_nb_protos = {
            _extract_protocol_from_module_key(nb)
            for nb in nbs
            if _extract_protocol_from_module_key(nb) != proto
        }
        is_art = label in articulation_set
        br_cnt = incident_bridges[label]
        deg_norm = len(nbs) / float(max_degree)
        hub_bonus = 0.25 if (_has_any_token(label, _CROSS_PROTOCOL_HUB_TOKENS) and distinct_nb_protos) else 0.0
        score = (
            (1.5 if is_art else 0.0)
            + 0.75 * br_cnt
            + 0.45 * len(distinct_nb_protos)
            + 0.60 * deg_norm
            + hub_bonus
        )
        hubs.append({
            "module_key": label,
            "protocol": proto,
            "degree": len(nbs),
            "is_articulation_point": is_art,
            "incident_bridges": br_cnt,
            "cross_protocol_neighbors": len(distinct_nb_protos),
            "bridge_articulation_score": round(score, 6),
        })

    hubs.sort(key=lambda item: (-item["bridge_articulation_score"], -item["degree"], item["module_key"]))
    return {
        "wcc_count": len(components),
        "largest_wcc_size": components[0]["size"] if components else 0,
        "components": components,
        "bridges": tarjan["bridges"],
        "articulation_points": tarjan["articulation_points"],
        "bridge_hubs": hubs[: max(1, int(top_k))],
    }


def _hex_to_bit_bins(hdc_hex: str, num_bins: int = 16) -> list[float]:
    cleaned = str(hdc_hex or "").strip()
    if len(cleaned) < 2:
        return [0.0] * num_bins
    try:
        raw_bytes = bytes.fromhex(cleaned[: min(len(cleaned) - (len(cleaned) % 2), 256)])
    except ValueError:
        return [0.0] * num_bins
    if not raw_bytes:
        return [0.0] * num_bins
    bins = [0.0] * num_bins
    counts = [0] * num_bins
    for idx, byte_val in enumerate(raw_bytes):
        b = idx % num_bins
        bins[b] += bin(byte_val).count("1") / 8.0
        counts[b] += 1
    return [bins[i] / counts[i] if counts[i] else 0.0 for i in range(num_bins)]


def _build_module_feature_vector(
    mod_key: str,
    meta: dict[str, Any],
    stats: dict[str, float],
) -> np.ndarray:
    iface_set = {str(x) for x in meta.get("interface_kinds") or ()}
    defect_set = {str(x).upper() for x in meta.get("defect_classes") or ()}

    numeric = [
        min(max(_safe_float(meta.get("stage_effort_x")), 0.0), 5.0),
        min(max(_safe_float(meta.get("adjoint_y")), 0.0), 5.0) / 2.0,
        min(max(_safe_float(meta.get("e1_prior_raw")), 0.0), 1.0) * 3.0,
        min(max(stats["max_tension"], 0.0), 5.0),
        min(stats["out_degree"], 10.0) / 10.0,
        min(stats["in_degree"], 10.0) / 10.0,
        1.0 if _has_any_token(mod_key, _ORACLE_SHEAF_TOKENS) else 0.0,
        1.0 if _has_any_token(mod_key, _FLASH_LOAN_TOKENS) else 0.0,
        1.0 if _has_any_token(mod_key, _POOL_LENDING_TOKENS) else 0.0,
        1.0 if int(_safe_float(meta.get("static_flag_count"))) > 0 else 0.0,
        1.0 if int(_safe_float(meta.get("oracle_guard_count"))) > 0 else 0.0,
    ]
    iface_vec = [1.0 if kind in iface_set else 0.0 for kind in _INTERFACE_KIND_VOCAB]
    defect_vec = [1.0 if dc in defect_set else 0.0 for dc in _DEFECT_CLASS_VOCAB]
    hdc_bins = _hex_to_bit_bins(str(meta.get("hdc_hv64_hex") or ""), num_bins=16)
    return np.asarray(numeric + iface_vec + defect_vec + hdc_bins, dtype=np.float64)


def _shortest_undirected_distances(
    seeds: set[str],
    undirected: dict[str, set[str]],
) -> dict[str, int]:
    dist: dict[str, int] = {seed: 0 for seed in seeds if seed in undirected}
    queue: deque[str] = deque(sorted(dist.keys()))
    while queue:
        curr = queue.popleft()
        nxt_d = dist[curr] + 1
        for nb in sorted(undirected.get(curr, ())):
            if nb not in dist:
                dist[nb] = nxt_d
                queue.append(nb)
    return dist


def _resolve_verified_seed_tiers(
    node_meta: dict[str, dict[str, Any]],
    verified_modules: dict[str, str] | Sequence[str] | None,
) -> dict[str, str]:
    seed_tiers: dict[str, str] = {}
    if isinstance(verified_modules, dict):
        for mk, tier in verified_modules.items():
            if mk in node_meta:
                seed_tiers[mk] = str(tier).upper()
    elif verified_modules is not None:
        for mk in verified_modules:
            if mk in node_meta:
                seed_tiers[str(mk)] = EVIDENCE_VERIFIED_E2

    for mk, meta in node_meta.items():
        tier = str(meta.get("evidence_tier") or "").upper()
        if tier in _VERIFIED_TIERS and mk not in seed_tiers:
            seed_tiers[mk] = tier
    return seed_tiers


def _score_knn_candidate(
    target: str,
    node_meta: dict[str, dict[str, Any]],
    vectors: dict[str, np.ndarray],
    norms: dict[str, float],
    seed_tiers: dict[str, str],
    distances: dict[str, int],
    eff_k: int,
) -> dict[str, Any] | None:
    t_norm = norms[target]
    if t_norm <= 1e-12:
        return None
    t_vec = vectors[target]
    scored_seeds: list[dict[str, Any]] = []
    for seed_mk, seed_tier in sorted(seed_tiers.items()):
        s_norm = norms[seed_mk]
        if s_norm <= 1e-12:
            continue
        cosine = float(np.dot(t_vec, vectors[seed_mk]) / (t_norm * s_norm))
        scored_seeds.append({
            "seed_module": seed_mk,
            "cosine_similarity": round(max(0.0, min(1.0, cosine)), 6),
            "evidence_tier": seed_tier,
        })
    scored_seeds.sort(key=lambda item: (-item["cosine_similarity"], item["seed_module"]))
    nearest = scored_seeds[:eff_k]
    if not nearest:
        return None

    mean_cosine = sum(item["cosine_similarity"] for item in nearest) / float(len(nearest))
    graph_dist = distances.get(target)
    is_neighbor = graph_dist == 1
    neighbor_boost = 0.08 if is_neighbor else (0.03 if graph_dist == 2 else 0.0)
    suggested_defects: list[str] = []
    for item in nearest:
        for dc in node_meta[item["seed_module"]].get("defect_classes") or ():
            _append_unique(suggested_defects, dc)

    return {
        "target_module": target,
        "protocol": str(node_meta[target].get("protocol") or _extract_protocol_from_module_key(target)),
        "knn_transfer_score": round(min(1.0, mean_cosine + neighbor_boost), 6),
        "mean_cosine_similarity": round(mean_cosine, 6),
        "graph_distance": graph_dist,
        "is_graph_neighbor": is_neighbor,
        "nearest_verified_seeds": nearest,
        "suggested_defect_classes": suggested_defects[:6],
    }


def compute_defect_knn_transfer_candidates(
    nodes: dict[str, dict[str, Any]] | Sequence[str],
    edges: Sequence[dict[str, Any]],
    *,
    verified_modules: dict[str, str] | Sequence[str] | None = None,
    k: int = 5,
    top_k: int = 64,
) -> list[dict[str, Any]]:
    """Rank unproven modules via Feature/Bitvector Cosine-kNN transfer from known VERIFIED_E2 / Group-1 modules."""
    labels = _normalize_node_list(nodes, edges)
    if not labels:
        return []

    node_meta: dict[str, dict[str, Any]] = {}
    for label in labels:
        if isinstance(nodes, dict) and isinstance(nodes.get(label), dict):
            node_meta[label] = dict(nodes[label])
        else:
            node_meta[label] = {"module_key": label, "protocol": _extract_protocol_from_module_key(label)}

    undirected: dict[str, set[str]] = {label: set() for label in labels}
    edge_stats: dict[str, dict[str, float]] = {
        label: {"in_degree": 0.0, "out_degree": 0.0, "max_tension": 0.0}
        for label in labels
    }
    for raw_edge in edges:
        parsed = _edge_endpoints_and_weight(raw_edge)
        src, dst, weight = parsed["source"], parsed["target"], parsed["weight"]
        if src in undirected and dst in undirected and src != dst:
            undirected[src].add(dst)
            undirected[dst].add(src)
            edge_stats[src]["out_degree"] += 1.0
            edge_stats[dst]["in_degree"] += 1.0
            edge_stats[src]["max_tension"] = max(edge_stats[src]["max_tension"], weight)
            edge_stats[dst]["max_tension"] = max(edge_stats[dst]["max_tension"], weight)
            if parsed["interface_kind"]:
                node_meta[src].setdefault("interface_kinds", [])
                node_meta[dst].setdefault("interface_kinds", [])
                _append_unique(node_meta[src]["interface_kinds"], parsed["interface_kind"])
                _append_unique(node_meta[dst]["interface_kinds"], parsed["interface_kind"])

    seed_tiers = _resolve_verified_seed_tiers(node_meta, verified_modules)
    if not seed_tiers:
        return []

    vectors = {mk: _build_module_feature_vector(mk, node_meta[mk], edge_stats[mk]) for mk in labels}
    norms = {mk: float(np.linalg.norm(vec, ord=2)) for mk, vec in vectors.items()}
    distances = _shortest_undirected_distances(set(seed_tiers.keys()), undirected)

    eff_k = max(1, int(k))
    candidates: list[dict[str, Any]] = []
    for target in labels:
        if target in seed_tiers:
            continue
        scored = _score_knn_candidate(target, node_meta, vectors, norms, seed_tiers, distances, eff_k)
        if scored is not None:
            candidates.append(scored)

    candidates.sort(
        key=lambda item: (
            0 if item["is_graph_neighbor"] else 1,
            -item["knn_transfer_score"],
            item["target_module"],
        )
    )
    return candidates[: max(1, int(top_k))]


def _resolve_pgq_sqlite_path(ipc_root: Path, data_root: Path | None) -> Path:
    if data_root is not None:
        mem_dir = data_root / "memory"
        target_dir = mem_dir if mem_dir.is_dir() else data_root
        return _resolve_child_file(target_dir, DEFAULT_PGQ_SQLITE_NAME)
    return _resolve_child_file(ipc_root, DEFAULT_PGQ_SQLITE_NAME)


def run_live_graph_analytics_and_mutation_pass(
    ipc_dir: str | Path | None = None,
    data_root: str | Path | None = None,
    *,
    neo4j_driver_factory: Callable[..., Any] | None = None,
    neo4j_uri: str | None = None,
    arcadedb_transport: Callable[[str, str, dict[str, Any] | None], dict[str, Any]] | None = None,
    arcadedb_url: str | None = None,
    arcadedb_db: str | None = None,
    arcadedb_server_version: str | None = None,
    enable_live_probes: bool = True,
) -> dict[str, Any]:
    """Execute one complete PKG-63 live graph mutation + 4-algorithm analytics pass and write atomic summary JSON."""
    resolved_data_root = (
        _resolve_validated_dir(data_root, create=False)
        if data_root is not None
        else None
    )
    fallback_ipc = (
        os.environ.get("SHADOW_IPC_DIR")
        or os.environ.get("SHADOW_IPC_ROOT")
        or (str(resolved_data_root / "shm_ipc") if resolved_data_root is not None else str(REPO_ROOT / "data" / "shm_ipc"))
    )
    ipc_root = _resolve_validated_dir(ipc_dir, fallback_dir=Path(fallback_ipc), create=True)

    payload = build_live_graph_payload(ipc_root, data_root=resolved_data_root, repo_root=REPO_ROOT)
    pgq_sqlite_path = _resolve_pgq_sqlite_path(ipc_root, resolved_data_root)

    neo4j_res = sync_live_graph_to_neo4j(
        payload,
        repo_root=REPO_ROOT,
        driver_factory=neo4j_driver_factory,
        uri=neo4j_uri,
        enable_live_probe=enable_live_probes,
    )
    arcadedb_res = sync_live_graph_to_arcadedb(
        payload,
        transport=arcadedb_transport,
        http_url=arcadedb_url,
        database=arcadedb_db,
        server_version=arcadedb_server_version,
        enable_live_probe=enable_live_probes,
    )
    pgq_res = sync_live_graph_to_duckpgq_sqlite(payload, pgq_sqlite_path)

    analytics_edges = _collect_analytics_edges(payload)
    katz_res = compute_katz_leontief_centrality(payload.protocol_modules, analytics_edges)
    attack_paths = find_shortest_flash_oracle_attack_paths(payload.protocol_modules, analytics_edges)
    comp_res = compute_contagion_components_and_bridges(payload.protocol_modules, analytics_edges)
    knn_targets = compute_defect_knn_transfer_candidates(
        payload.protocol_modules,
        analytics_edges,
        verified_modules=payload.verified_seed_modules,
    )

    summary_path = _resolve_child_file(ipc_root, SUMMARY_FILENAME)
    total_nodes = (
        len(payload.protocol_modules)
        + len(payload.recombined_oracles)
        + len(payload.static_facts)
    )
    total_edges = (
        len(payload.sheaf_edges)
        + len(payload.leontief_edges)
        + len(payload.guards_edges)
        + len(payload.flags_edges)
    )
    summary: dict[str, Any] = {
        "ok": True,
        "schema_version": SCHEMA_VERSION,
        "generated_at": _utc_now_iso(),
        "ipc_dir": str(ipc_root),
        "summary_path": str(summary_path),
        "pgq_sqlite_path": str(pgq_sqlite_path),
        "sources_loaded": payload.sources_loaded,
        "graph_counts": {
            "protocol_modules": len(payload.protocol_modules),
            "recombined_oracles": len(payload.recombined_oracles),
            "static_datalog_facts": len(payload.static_facts),
            "total_nodes": total_nodes,
            "total_edges": total_edges,
            "edge_type_counts": {
                EDGE_SHEAF_TENSION: len(payload.sheaf_edges),
                EDGE_LEONTIEF_CONTAGION: len(payload.leontief_edges),
                EDGE_GUARDS_MODULE: len(payload.guards_edges),
                EDGE_FLAGS_MODULE: len(payload.flags_edges),
            },
        },
        "neo4j_status": neo4j_res["status"],
        "neo4j_nodes_merged": int(neo4j_res["nodes_merged"]),
        "neo4j_edges_merged": int(neo4j_res["edges_merged"]),
        "arcadedb_status": arcadedb_res["status"],
        "arcadedb_nodes_merged": int(arcadedb_res["nodes_merged"]),
        "arcadedb_edges_merged": int(arcadedb_res["edges_merged"]),
        "pgq_vertices_merged": int(pgq_res["vertices_merged"]),
        "pgq_edges_merged": int(pgq_res["edges_merged"]),
        "pgq_total_vertices": int(pgq_res["total_vertices"]),
        "pgq_total_edges": int(pgq_res["total_edges"]),
        "katz_metrics": {
            "alpha": katz_res["alpha"],
            "spectral_radius": katz_res["spectral_radius"],
            "residual_linf": katz_res["residual_linf"],
        },
        "top_katz_nodes": katz_res["top_katz_nodes"],
        "shortest_attack_paths": attack_paths,
        "wcc_count": int(comp_res["wcc_count"]),
        "largest_wcc_size": int(comp_res["largest_wcc_size"]),
        "bridges_count": len(comp_res["bridges"]),
        "articulation_points": comp_res["articulation_points"],
        "bridge_hubs": comp_res["bridge_hubs"],
        "knn_transfer_targets": knn_targets,
    }
    _atomic_write_json(summary_path, summary)
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run SHADOW PKG-63 live graph analytics and dynamic node/edge mutation pass.",
    )
    parser.add_argument(
        "--ipc-dir",
        dest="ipc_dir",
        default=None,
        help="IPC directory containing sheaf_tension_hotspots.json, oracles/, and static gate files.",
    )
    parser.add_argument(
        "--data-root",
        dest="data_root",
        default=None,
        help="Optional data root containing memory/leontief_atlas_priors.* and duckpgq_graph.sqlite3.",
    )
    parser.add_argument(
        "--no-live-probes",
        action="store_true",
        help="Skip live TCP port probes for Neo4j and ArcadeDB.",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)
    summary = run_live_graph_analytics_and_mutation_pass(
        ipc_dir=args.ipc_dir,
        data_root=args.data_root,
        enable_live_probes=not args.no_live_probes,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


# ============================================================================
# PKG162 ALGEBRA-C: Jetson cuSPARSE-compatible sparse sheaf Laplacian artifact.
# Pure in-memory serialization / digest / verification helpers. No project
# database is opened here, and NO productive activation happens before the
# Gate-B acceptance: every artifact is born blocked_pending_gate_b.
# ============================================================================

SHEAF_ARTIFACT_SCHEMA_VERSION = "pkg162-algebra-c-sheaf-artifact-v1"
JETSON_CUDA_RUNTIME_VERSION = "13.2"
_SHEAF_ARTIFACT_ATOL = 1e-10


def _sheaf_artifact_header(shape, nnz, generation_id, provenance, rhs_len, expected_len, reference_cap):
    return {
        "schema_version": SHEAF_ARTIFACT_SCHEMA_VERSION,
        "generation_id": str(generation_id),
        "provenance": str(provenance),
        "shape": [int(shape[0]), int(shape[1])],
        "nnz": int(nnz),
        "cusparse": {
            "library": "cusparse",
            "layout": "csr",
            "row_offsets_dtype": "int32",
            "col_indices_dtype": "int32",
            "values_dtype": "float64",
            "byte_order": "little",
            "cuda_runtime": JETSON_CUDA_RUNTIME_VERSION,
        },
        "reference": {
            "rhs_dtype": "float64",
            "rhs_len": int(rhs_len),
            "expected_len": int(expected_len),
            "reference_cap": int(reference_cap),
        },
    }


def build_jetson_cusparse_sheaf_artifact(
    laplacian_result,
    generation_id,
    provenance,
    *,
    sample_rhs=None,
    reference_cap: int = 16,
) -> dict:
    """Serialize a sparse sheaf Laplacian as a Jetson cuSPARSE CSR artifact.

    The artifact carries little-endian int32 row offsets / int32 column
    indices / float64 values (the cuSPARSE CSR generic layout for CUDA 13.2
    on Jetson), a deterministic canonical byte blob, its SHA-256 digest and
    an embedded CPU reference matvec so a Jetson readback can be verified
    against the CPU reference. The artifact is generated BLOCKED: productive
    activation before Gate-B acceptance is explicitly refused.
    """
    import scipy.sparse as sp

    laplacian = (laplacian_result or {}).get("laplacian_operator")
    if laplacian is None or not sp.issparse(laplacian):
        raise ValueError("laplacian_result must carry a sparse 'laplacian_operator'")
    canonical = laplacian.tocsr()
    canonical.sum_duplicates()
    canonical.sort_indices()
    rows_n, cols_n = int(canonical.shape[0]), int(canonical.shape[1])
    if sample_rhs is None:
        rhs = np.sin(0.7 * np.arange(cols_n, dtype=np.float64)) * 0.5
    else:
        rhs = np.asarray(sample_rhs, dtype=np.float64).ravel()
    if rhs.size != cols_n:
        raise ValueError("sample_rhs must match the Laplacian column count")
    expected = np.asarray(canonical @ rhs, dtype=np.float64)
    header = _sheaf_artifact_header(
        (rows_n, cols_n), canonical.nnz, generation_id, provenance,
        rhs.size, expected.size, reference_cap,
    )
    row_offsets = np.asarray(canonical.indptr, dtype="<i4").tobytes()
    col_indices = np.asarray(canonical.indices, dtype="<i4").tobytes()
    values = np.asarray(canonical.data, dtype="<f8").tobytes()
    rhs_bytes = np.asarray(rhs, dtype="<f8").tobytes()
    expected_bytes = expected.astype("<f8", copy=False).tobytes()
    blob = (
        json.dumps(header, sort_keys=True, separators=(",", ":")).encode(UTF8_ENCODING)
        + b"\n"
        + row_offsets
        + col_indices
        + values
        + rhs_bytes
        + expected_bytes
    )
    return {
        "schema_version": SHEAF_ARTIFACT_SCHEMA_VERSION,
        "generation_id": str(generation_id),
        "provenance": str(provenance),
        "shape": [rows_n, cols_n],
        "nnz": int(canonical.nnz),
        "cusparse": header["cusparse"],
        "row_offsets": row_offsets,
        "col_indices": col_indices,
        "values": values,
        "reference_rhs": rhs_bytes,
        "reference_expected": expected_bytes,
        "header": header,
        "digest": hashlib.sha256(blob).hexdigest(),
        "serialized": blob,
        "activation_status": "blocked_pending_gate_b",
        "productive_activation": False,
        "cpu_reference_matvec": {
            "rhs": rhs[:reference_cap].tolist(),
            "expected": expected[:reference_cap].tolist(),
        },
    }


def serialize_jetson_sheaf_artifact(artifact) -> bytes:
    """Rebuild the canonical deterministic blob from an artifact dict."""
    blob = (
        json.dumps(artifact["header"], sort_keys=True, separators=(",", ":")).encode(UTF8_ENCODING)
        + b"\n"
        + artifact["row_offsets"]
        + artifact["col_indices"]
        + artifact["values"]
        + artifact["reference_rhs"]
        + artifact["reference_expected"]
    )
    return blob


def write_jetson_sheaf_artifact(target_path, artifact) -> None:
    """Atomically write the canonical artifact blob (bytes, not JSON)."""
    target = Path(target_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    blob = serialize_jetson_sheaf_artifact(artifact)
    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), prefix=".sheaf_artifact_")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(blob)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, str(target))
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def _parse_jetson_sheaf_blob(blob: bytes):
    newline = blob.index(b"\n")
    header = json.loads(blob[:newline].decode(UTF8_ENCODING))
    if not isinstance(header, dict):
        raise ValueError("sheaf artifact header must be a JSON object")
    if header.get("schema_version") != SHEAF_ARTIFACT_SCHEMA_VERSION:
        raise ValueError("unsupported sheaf artifact schema_version")
    cusparse = header.get("cusparse")
    if not isinstance(cusparse, dict):
        raise ValueError("sheaf artifact header is missing the cuSPARSE object")
    if (
        cusparse.get("layout") != "csr"
        or cusparse.get("row_offsets_dtype") != "int32"
        or cusparse.get("col_indices_dtype") != "int32"
        or cusparse.get("values_dtype") != "float64"
        or cusparse.get("byte_order") != "little"
    ):
        raise ValueError("artifact is not in the cuSPARSE CSR int32/float64 little-endian layout")
    shape = header.get("shape")
    if not isinstance(shape, (list, tuple)) or len(shape) != 2:
        raise ValueError("sheaf artifact shape must contain exactly two dimensions")

    def _dimension(value, name: str) -> int:
        # JSON booleans are Python ints too; neither booleans nor lossy float
        # coercions are valid structural dimensions.
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"sheaf artifact {name} must be a non-negative integer")
        return value

    rows_n = _dimension(shape[0], "row count")
    cols_n = _dimension(shape[1], "column count")
    nnz = _dimension(header.get("nnz"), "nnz")
    reference = header.get("reference")
    if not isinstance(reference, dict):
        raise ValueError("sheaf artifact header is missing the reference object")
    rhs_len = _dimension(reference.get("rhs_len"), "reference rhs_len")
    expected_len = _dimension(reference.get("expected_len"), "reference expected_len")
    if rhs_len != cols_n or expected_len != rows_n:
        raise ValueError("reference vector lengths do not match the matrix shape")
    offset = newline + 1
    offsets_end = offset + (rows_n + 1) * 4
    indices_end = offsets_end + nnz * 4
    values_end = indices_end + nnz * 8
    rhs_end = values_end + rhs_len * 8
    expected_end = rhs_end + expected_len * 8
    if len(blob) != expected_end:
        raise ValueError("artifact blob length does not match its header")
    row_offsets = np.frombuffer(blob, dtype="<i4", count=rows_n + 1, offset=offset).copy()
    col_indices = np.frombuffer(blob, dtype="<i4", count=nnz, offset=offsets_end).copy()
    values = np.frombuffer(blob, dtype="<f8", count=nnz, offset=indices_end).copy()
    rhs = np.frombuffer(blob, dtype="<f8", count=rhs_len, offset=values_end).copy()
    expected = np.frombuffer(blob, dtype="<f8", count=expected_len, offset=rhs_end).copy()
    return header, row_offsets, col_indices, values, rhs, expected


def verify_jetson_cusparse_sheaf_artifact(blob: bytes, expected_digest=None, *, atol=_SHEAF_ARTIFACT_ATOL) -> dict:
    """Verify an artifact blob: digest, cuSPARSE layout and CPU reference.

    This is the CPU-side readback reference: the SAME bytes are handed to
    cuSPARSE on Jetson (CUDA 13.2) and its matvec must reproduce the
    embedded reference. Verification never activates anything.
    """
    digest = hashlib.sha256(blob).hexdigest()
    digest_matches = None if expected_digest is None else bool(digest == expected_digest)
    header, laplacian, matvec_matches = {}, None, False
    parse_error = None
    if digest_matches is False:
        # A digest mismatch is an authentication failure: do not parse attacker-
        # controlled offsets and NEVER execute a matvec on those bytes.
        parse_error = "digest mismatch; CSR parsing and matvec skipped"
    else:
        try:
            from scipy.sparse import csr_matrix

            header, row_offsets, col_indices, values, rhs, expected = _parse_jetson_sheaf_blob(blob)
            rows_n, cols_n = header["shape"]
            laplacian = csr_matrix(
                (values, col_indices, row_offsets), shape=(rows_n, cols_n)
            )
            # Validate every CSR invariant (including indptr bounds/monotonicity
            # and column-index bounds) before the first arithmetic operation.
            laplacian.check_format(full_check=True)
            laplacian.sum_duplicates()
            recomputed = np.asarray(laplacian @ rhs, dtype=np.float64)
            matvec_matches = bool(
                recomputed.shape == expected.shape
                and (
                    recomputed.size == 0
                    or float(np.max(np.abs(recomputed - expected))) <= atol
                )
            )
        except (
            ValueError,
            TypeError,
            KeyError,
            IndexError,
            OverflowError,
            UnicodeDecodeError,
            json.JSONDecodeError,
        ) as exc:
            header, laplacian, matvec_matches = {}, None, False
            parse_error = str(exc)
    return {
        "digest": digest,
        "digest_matches": digest_matches,
        "schema_matches": bool(header.get("schema_version") == SHEAF_ARTIFACT_SCHEMA_VERSION),
        "cusparse_layout": (header.get("cusparse") or {}),
        "shape": header.get("shape"),
        "nnz": header.get("nnz"),
        "matvec_matches": matvec_matches,
        "parse_error": parse_error,
        "valid": bool(
            (digest_matches is not False)
            and matvec_matches
            and header.get("schema_version") == SHEAF_ARTIFACT_SCHEMA_VERSION
        ),
        "reconstructed_laplacian": laplacian,
        "activation_status": "blocked_pending_gate_b",
        "productive_activation": False,
    }


def compare_jetson_sheaf_readback(blob: bytes, jetson_matvec, *, atol=_SHEAF_ARTIFACT_ATOL) -> dict:
    """Compare a Jetson-side cuSPARSE matvec against the CPU reference.

    Honest pass/fail only; this never flips the artifact activation status.
    """
    header, _row_offsets, _col_indices, _values, _rhs, expected = _parse_jetson_sheaf_blob(blob)
    observed = np.asarray(jetson_matvec, dtype=np.float64).ravel()
    shapes_match = observed.shape == expected.shape
    # PKG163-EDGE-REVIEW-FIX (5): handle EMPTY reference vectors BEFORE the
    # max calculation -- np.max over a zero-size array raises ValueError.
    # A 0-row Laplacian artifact legitimately embeds an empty reference
    # (the header contract allows rows_n == 0), and the vacuous comparison
    # then matches exactly like verify_jetson_cusparse_sheaf_artifact
    # (recomputed.size == 0 -> match); max_abs_diff is the honest vacuous 0.0.
    if shapes_match and expected.size == 0:
        matches = True
        max_abs_diff = 0.0
    elif shapes_match:
        max_abs_diff = float(np.max(np.abs(observed - expected)))
        matches = bool(max_abs_diff <= atol)
    else:
        matches = False
        max_abs_diff = None
    return {
        "generation_id": header.get("generation_id"),
        "expected_len": int(expected.size),
        "observed_len": int(observed.size),
        "matches": matches,
        "max_abs_diff": max_abs_diff,
        "atol": float(atol),
        "jetson_readback": "pass" if matches else "fail",
        "activation_status": "blocked_pending_gate_b",
        "productive_activation": False,
    }
