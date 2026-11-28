"""Regression tests for PKG-60 (Stage 13 / Slot 13A): SonarQube 0-Issues & SCA hardening.

Covers all 16 PR #3 SonarQube findings plus SCA exclusion & package.json cleanup:
1. python:S3516 (BLOCKER) in scripts/monitoring/shadow_dataflow_analytics.py (_read_duckpgq_counts)
2. python:S8786 (MAJOR) in scripts/ops/hydrate_domain_knowledge_and_kuzu_w.py (_extract_capability_token)
3. python:S8786 (MAJOR x2) in scripts/ops/install_and_sync_sui_protocols.py (compute_revela_v1_v2_skew_diff)
4. python:S8786 (MAJOR) & python:S1313 (MINOR '::add') in edge_memory/kuzu_cpg_engine.py
5. python:S1313 (MINOR) across 6 scripts resolved via config/environments.json + env vars + 'df::add' fix
6. sonar.sca.exclusions in sonar-project.properties & removal of fs@0.0.1-security from sui-lending-protocol/package.json
"""

from __future__ import annotations

import ast
import json
import re
import sqlite3
import sys
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from edge_memory import kuzu_cpg_engine
from scripts import shadow_pc_node
from scripts import sync_to_jetson
from scripts.monitoring import shadow_dataflow_analytics as analytics
from scripts.ops import hydrate_domain_knowledge_and_kuzu_w as hydrate_mod
from scripts.ops import install_and_sync_sui_protocols as installer

_NON_LOOPBACK_IPV4_RE = re.compile(r"\b(?!127\.0\.0\.1\b|0\.0\.0\.0\b)(?:\d{1,3}\.){3}\d{1,3}\b")


def _load_env_host(plane_key: str) -> str:
    data = json.loads((REPO_ROOT / "config" / "environments.json").read_text(encoding="utf-8"))
    raw = str((data.get("planes") or {}).get(plane_key, {}).get("host") or "").strip()
    m = re.search(r"(?:\d{1,3}\.){3}\d{1,3}", raw)
    assert m is not None, f"Expected IPv4 in config/environments.json plane {plane_key}"
    return m.group(0)


def test_s3516_read_duckpgq_counts_returns_distinct_values_and_single_exit(tmp_path: Path) -> None:
    # Missing / absent -> (0, 0)
    assert analytics._read_duckpgq_counts({}) == (0, 0)
    assert analytics._read_duckpgq_counts({"duckdb_pgq": {"present": False, "path": None}}) == (0, 0)

    # Real SQLite CSR mirror -> exact (nodes, edges)
    db_path = tmp_path / "shadow_pgq_csr.sqlite3"
    conn = sqlite3.connect(str(db_path))
    conn.execute("CREATE TABLE pgq_nodes (node_id TEXT PRIMARY KEY)")
    conn.execute("CREATE TABLE pgq_edges (edge_id TEXT PRIMARY KEY)")
    conn.executemany("INSERT INTO pgq_nodes VALUES (?)", [("n1",), ("n2",), ("n3",)])
    conn.executemany("INSERT INTO pgq_edges VALUES (?)", [("e1",), ("e2",)])
    conn.commit()
    conn.close()

    assert analytics._read_duckpgq_counts({"duckdb_pgq": {"present": True, "path": str(db_path)}}) == (3, 2)

    # Corrupt SQLite file -> fail-soft (0, 0)
    corrupt = tmp_path / "corrupt.sqlite3"
    corrupt.write_bytes(b"not-a-sqlite-file")
    assert analytics._read_duckpgq_counts({"duckdb_pgq": {"present": True, "path": str(corrupt)}}) == (0, 0)

    # AST invariant: each count helper has a single Return node so S3516 cannot fire
    tree = ast.parse((REPO_ROOT / "scripts" / "monitoring" / "shadow_dataflow_analytics.py").read_text(encoding="utf-8"))
    for fn_name in ("_read_duckpgq_counts", "_count_sqlite_pgq_tables", "_count_duckdb_pgq_tables"):
        fn_node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == fn_name)
        returns = [n for n in ast.walk(fn_node) if isinstance(n, ast.Return)]
        assert len(returns) == 1, f"{fn_name} should have a single exit point, found {len(returns)}"


def test_s8786_hydrate_capability_token_accuracy_and_linear_time() -> None:
    assert hydrate_mod._extract_capability_token("admin: &AdminCap, ctx: &mut TxContext") == "AdminCap"
    assert hydrate_mod._extract_capability_token("owner_arg: &PoolOwner, amount: u64") == "PoolOwner"
    assert hydrate_mod._extract_capability_token("signer: &VaultAuth") == "VaultAuth"
    assert hydrate_mod._extract_capability_token("x: &FooCapBar, y: u64") is None
    assert hydrate_mod._extract_capability_token("ctx: &mut TxContext") is None

    # Pathological input that caused quadratic backtracking on ([A-Za-z0-9_]*(?:Cap|Admin|Owner|Auth))\b
    pathological = ("a" * 50_000) + "!"
    t0 = time.perf_counter()
    assert hydrate_mod._extract_capability_token(pathological) is None
    elapsed = time.perf_counter() - t0
    assert elapsed < 0.25, f"Expected linear O(N) scan, took {elapsed:.3f}s"


def test_s8786_revela_v1_v2_skew_diff_accuracy_and_linear_time() -> None:
    v1_src = """
    module demo::vault {
        struct Marker has drop;
        struct Vault<T> has key, store {
            id: UID,
            balance: u64,
        }
        public fun deposit<T>(v: &mut Vault<T>, amt: u64) {}
        public(package) entry fun admin_sweep(v: &mut Vault<u64>) {}
        entry fun legacy_exit(v: &mut Vault<u64>) {}
    }
    """
    v2_src = """
    module demo::vault {
        struct Marker has drop;
        struct Vault<T> has key, store {
            id: UID,
            balance: u64,
            paused: bool,
        }
        public fun deposit<T>(v: &mut Vault<T>, amt: u64, fee: u64) {}
        public(package) entry fun admin_sweep(v: &mut Vault<u64>) {}
        public entry fun emergency_pause(v: &mut Vault<u64>) {}
    }
    """
    diff = installer.compute_revela_v1_v2_skew_diff(v1_src, v2_src)
    assert diff["has_version_skew"] is True
    assert diff["added_public_fns"] == ["emergency_pause"]
    assert diff["removed_public_fns"] == ["legacy_exit"]
    assert diff["signature_drift_fns"] == ["deposit"]
    assert diff["struct_layout_drift"] == ["Vault"]

    # Pathological backtracking payloads for both fn and struct parsers
    evil = ("public " + " " * 15_000 + "fun f" + " " * 15_000 + "\n") + ("struct Foo " + "x" * 15_000 + "\n")
    t0 = time.perf_counter()
    evil_diff = installer.compute_revela_v1_v2_skew_diff(evil, evil)
    elapsed = time.perf_counter() - t0
    assert evil_diff["has_version_skew"] is False
    assert elapsed < 0.5, f"Expected linear O(N) parse, took {elapsed:.3f}s"


def test_s8786_and_s1313_kuzu_cpg_dot_parser_and_mut_sink(tmp_path: Path) -> None:
    dot_file = tmp_path / "callgraph.dot"
    dot_file.write_text(
        'digraph G {\n'
        '  n0 [label="pool::swap"];\n'
        '  n1 [label="oracle::get_price"];\n'
        '  n0 -> n1 [label="price_check"];\n'
        '  "pkg::a-1" -> "pkg::b-2";\n'
        '  ' + ("-" * 40_000) + '\n'
        '}\n',
        encoding="utf-8",
    )
    t0 = time.perf_counter()
    items = kuzu_cpg_engine._load_movy_analysis_items(dot_file)
    elapsed = time.perf_counter() - t0
    assert elapsed < 0.3, f"Expected linear DOT parse, took {elapsed:.3f}s"
    assert len(items) == 1
    calls = items[0]["calls"]
    assert calls[0] == {"caller": "pool::swap", "callee": "oracle::get_price", "call_site": "price_check"}
    assert calls[1] == {"caller": "pkg::a-1", "callee": "pkg::b-2", "call_site": "callgraph"}

    # Ensure zero literal "::add" IPv6 false-positive string remains in kuzu_cpg_engine.py
    cpg_src = (REPO_ROOT / "edge_memory" / "kuzu_cpg_engine.py").read_text(encoding="utf-8")
    assert '"::add"' not in cpg_src
    assert "'::add'" not in cpg_src


def test_s1313_zero_hardcoded_ips_and_env_resolution(monkeypatch: pytest.MonkeyPatch) -> None:
    ip_files = [
        REPO_ROOT / "scripts" / "shadow_pc_node.py",
        REPO_ROOT / "scripts" / "ops" / "sync_swarm_and_architecture_memory.py",
        REPO_ROOT / "scripts" / "monitoring" / "shadow_runtime_snapshot.py",
        REPO_ROOT / "scripts" / "sync_pc_jetson_memory.py",
        REPO_ROOT / "scripts" / "sync_to_jetson.py",
        REPO_ROOT / "scripts" / "shadow_movy_l0_l9_engine.py",
    ]
    for fpath in ip_files:
        text = fpath.read_text(encoding="utf-8")
        assert _NON_LOOPBACK_IPV4_RE.findall(text) == [], f"Found hardcoded IPv4 in {fpath}"
        assert '"df::add"' not in text and "'df::add'" not in text, f"Found literal df::add in {fpath}"

    # Verify runtime resolution reads config/environments.json & honors env overrides
    monkeypatch.delenv("SHADOW_PC_HOST", raising=False)
    monkeypatch.delenv("LAN_PC_HOST", raising=False)
    assert shadow_pc_node._resolve_lan_pc_host() == _load_env_host("LAN_PC_NEO4J")
    monkeypatch.setenv("SHADOW_PC_HOST", "pc-override.local")
    assert shadow_pc_node._resolve_lan_pc_host() == "pc-override.local"

    monkeypatch.delenv("SHADOW_JETSON_HOST", raising=False)
    assert sync_to_jetson._resolve_jetson_host() == _load_env_host("EDGE_JETSON_GPU")
    monkeypatch.setenv("SHADOW_JETSON_HOST", "jetson-override.local")
    assert sync_to_jetson._resolve_jetson_host() == "jetson-override.local"


def test_sonar_sca_exclusions_and_malicious_fs_dep_removed() -> None:
    props = (REPO_ROOT / "sonar-project.properties").read_text(encoding="utf-8")
    sca_line = next((ln for ln in props.splitlines() if ln.startswith("sonar.sca.exclusions=")), "")
    for required in (
        "external_frameworks/belobog/**",
        "external_frameworks/sui-lending-protocol/**",
        "external_frameworks/deepbookv3/**",
        "artifacts/**",
    ):
        assert required in sca_line

    pkg_json_path = REPO_ROOT / "external_frameworks" / "sui-lending-protocol" / "package.json"
    pkg_data = json.loads(pkg_json_path.read_text(encoding="utf-8"))
    deps = pkg_data.get("dependencies") or {}
    assert "fs" not in deps
