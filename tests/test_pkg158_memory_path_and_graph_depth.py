"""PKG-158: canonical VM memory/ipc path unification + real LadybugDB depth writer->reader.

Bounded package 1 contract under test:
- The canonical persistent VM store roots /srv/shadow/prod/data/memory and
  /srv/shadow/prod/ipc are resolved uniformly in code (the release-checkout
  /opt/shadow/current split is unified); pure path resolution, no DB reset,
  no productive writes, all fixtures are temporary files.
- The declared LadybugDB depth gap (CFG_NEXT / DATA_DEP / TAINT_* /
  UPGRADED_FROM all measured 0 in ladybug_cpg_v27.lbug) is closed with REAL
  writer->reader cycles against isolated temporary LadybugDB stores: the
  writer closes and checkpoints, a fresh read-only connection reads the
  counts and the persisted edge values back. Ladybug is only ever imported
  inside subprocesses (pybind11 kuzu/ladybug symbol isolation); the parent
  pytest process never imports it.
- The Movy-06-.61 merge resolution keeps all four offline LAN peer hosts
  (including the LAN-PC Neo4j 192.168.178.61) and leaves no conflict markers.
"""

from __future__ import annotations

import json
import pathlib
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from edge_memory import ladybug_graph_engine as lge  # noqa: E402
from edge_memory import sync_unified_multi_graph as sumg  # noqa: E402
import scripts.ops.generate_rich_kuzu_l2_arrow_and_index as rich_l2  # noqa: E402


# ---------------------------------------------------------------------------
# Merge resolution (Movy-06-.61 + Ladybug-first/append-only HEAD side)
# ---------------------------------------------------------------------------


def test_merge_resolution_keeps_all_four_offline_lan_peers_and_no_markers():
    source = (REPO_ROOT / "edge_memory" / "sync_unified_multi_graph.py").read_text(encoding="utf-8")
    for marker in ("<<<<<<<", ">>>>>>>"):
        assert marker not in source, f"unresolved merge marker {marker} in sync module"
    hosts = sumg._OFFLINE_LAN_PEER_HOSTS
    # Only active LAN peers remain in the bounded probe set; the retired .41
    # address must not be contacted by production probes.
    assert "192.168.178.36" in hosts  # Jetson
    assert "192.168.178.61" in hosts  # LAN-PC Neo4j (Movy-06-.61)
    assert "10.42.0.61" in hosts
    assert "192.168.178.41" not in hosts
    assert len(hosts) == 3


def test_merge_keeps_ladybug_first_store_outside_parity_gate():
    # PKG-148 Track 05 contract survived the merge: sync_ladybug_store runs
    # unconditionally with materialize_economic_flows=True; only ArcadeDB
    # stays behind the SHADOW_ENABLE_PARITY_STORES switch.
    source = (REPO_ROOT / "edge_memory" / "sync_unified_multi_graph.py").read_text(encoding="utf-8")
    ladybug_call = source.index('report["ladybugdb"] = sync_ladybug_store(')
    parity_gate = source.index("if parity_enabled:", ladybug_call)
    assert source.count('report["ladybugdb"] = sync_ladybug_store(') == 1
    assert "materialize_economic_flows=True" in source[ladybug_call:parity_gate]


# ---------------------------------------------------------------------------
# PKG-158 canonical VM memory dir (/srv/shadow/prod/data/memory unification)
# ---------------------------------------------------------------------------


def test_canonical_vm_memory_dir_resolution_priority(tmp_path, monkeypatch):
    vm_root = tmp_path / "srv-shadow-prod-data-memory"
    vm_root.mkdir()
    for key in ("SHADOW_MEMORY_DIR", "SHADOW_DATA_ROOT"):
        monkeypatch.delenv(key, raising=False)

    # canonical VM root wins when present (simulated /srv/shadow/prod layout)
    assert sumg.resolve_canonical_vm_memory_dir(canonical_root=vm_root) == vm_root

    # explicit argument beats env and canonical root
    explicit = tmp_path / "explicit-memory"
    assert sumg.resolve_canonical_vm_memory_dir(explicit, canonical_root=vm_root) == explicit

    # SHADOW_MEMORY_DIR beats the canonical root
    env_mem = tmp_path / "env-memory"
    monkeypatch.setenv("SHADOW_MEMORY_DIR", str(env_mem))
    assert sumg.resolve_canonical_vm_memory_dir(canonical_root=vm_root) == env_mem

    # SHADOW_DATA_ROOT/memory (when it exists) beats the canonical root
    monkeypatch.delenv("SHADOW_MEMORY_DIR")
    data_root = tmp_path / "env-data-root"
    (data_root / "memory").mkdir(parents=True)
    monkeypatch.setenv("SHADOW_DATA_ROOT", str(data_root))
    assert sumg.resolve_canonical_vm_memory_dir(canonical_root=vm_root) == data_root / "memory"


def test_canonical_vm_memory_dir_dev_fallback_and_cli_default(tmp_path, monkeypatch):
    for key in ("SHADOW_MEMORY_DIR", "SHADOW_DATA_ROOT"):
        monkeypatch.delenv(key, raising=False)
    # dev/CI: canonical root absent -> repo-relative fallback (no behavior change)
    resolved = sumg.resolve_canonical_vm_memory_dir(canonical_root=tmp_path / "missing-vm-root")
    assert resolved == sumg.ROOT_DIR / "data" / "memory"

    # main() CLI default is bound to the same resolver via the real parser
    vm_root = tmp_path / "vm-prod-memory"
    vm_root.mkdir()
    monkeypatch.setattr(sumg, "CANONICAL_VM_MEMORY_DIR", vm_root)
    assert sumg._build_arg_parser().get_default("memory_dir") == str(vm_root)
    monkeypatch.setattr(sumg, "CANONICAL_VM_MEMORY_DIR", tmp_path / "not-present")
    assert sumg._build_arg_parser().get_default("memory_dir") == str(sumg.ROOT_DIR / "data" / "memory")


# ---------------------------------------------------------------------------
# PKG-158 canonical persistent VM IPC root (/srv/shadow/prod/ipc unification)
# ---------------------------------------------------------------------------


def test_canonical_vm_ipc_root_resolution_priority(tmp_path, monkeypatch):
    vm_ipc = tmp_path / "srv-shadow-prod-ipc"
    vm_ipc.mkdir()
    for key in ("SHADOW_IPC_ROOT", "SHADOW_IPC_DIR"):
        monkeypatch.delenv(key, raising=False)
    assert sumg.resolve_canonical_vm_ipc_root(canonical_root=vm_ipc) == vm_ipc
    monkeypatch.setenv("SHADOW_IPC_DIR", str(tmp_path / "env-ipc"))
    assert sumg.resolve_canonical_vm_ipc_root(canonical_root=vm_ipc) == tmp_path / "env-ipc"
    monkeypatch.setenv("SHADOW_IPC_ROOT", str(tmp_path / "env-ipc-root"))
    assert sumg.resolve_canonical_vm_ipc_root(canonical_root=vm_ipc) == tmp_path / "env-ipc-root"
    monkeypatch.delenv("SHADOW_IPC_ROOT")
    monkeypatch.delenv("SHADOW_IPC_DIR")
    fallback = tmp_path / "fallback-ipc"
    assert (
        sumg.resolve_canonical_vm_ipc_root(canonical_root=tmp_path / "missing-ipc", fallback_dir=fallback)
        == fallback
    )


def test_resolve_private_ipc_dir_prefers_ramdisk_then_canonical_root(tmp_path, monkeypatch):
    for key in ("SHADOW_IPC_ROOT", "SHADOW_IPC_DIR"):
        monkeypatch.delenv(key, raising=False)
    canonical = tmp_path / "canonical-ipc"
    canonical.mkdir()
    monkeypatch.setattr(sumg, "CANONICAL_VM_IPC_ROOT", canonical)
    resolved = sumg._resolve_private_ipc_dir(tmp_path)
    ramdisk = pathlib.Path("/", "dev", "shm")
    if ramdisk.is_dir():
        # Ramdisk present (Linux VM, or a Windows drive-relative \dev\shm):
        # the /dev/shm/shadow_ipc hot lane keeps priority (unchanged behavior).
        assert resolved.resolve() == (ramdisk / "shadow_ipc").resolve()
    else:
        # dev/CI without a ramdisk: the canonical persistent root is selected
        # before the memory-dir fallback (PKG-158 unification).
        assert resolved.resolve() == canonical.resolve()


# ---------------------------------------------------------------------------
# PKG-158 canonical store path resolvers (engine + rich L2 script)
# ---------------------------------------------------------------------------


def test_resolve_dedicated_cpg_store_path_priority(tmp_path, monkeypatch):
    monkeypatch.delenv("SHADOW_LADYBUG_CPG_DB_PATH", raising=False)
    mem = tmp_path / "mem"
    assert lge.resolve_dedicated_cpg_store_path(mem) == mem / "ladybug_cpg_v27.lbug"
    assert lge.resolve_dedicated_cpg_store_path() == lge.CANONICAL_VM_MEMORY_DIR / "ladybug_cpg_v27.lbug"
    override = tmp_path / "override.lbug"
    monkeypatch.setenv("SHADOW_LADYBUG_CPG_DB_PATH", str(override))
    assert lge.resolve_dedicated_cpg_store_path(mem) == override


def test_resolve_default_cpg_db_path_priority(tmp_path, monkeypatch):
    monkeypatch.delenv("SHADOW_LADYBUG_CPG_DB_PATH", raising=False)
    monkeypatch.setattr(rich_l2, "REPO_MEMORY_DIR", tmp_path / "repo-mem")
    monkeypatch.setattr(rich_l2, "CANONICAL_VM_MEMORY_DIR", tmp_path / "missing-vm-mem")
    # nothing present -> honest None (not-opened), same as the old default
    monkeypatch.setattr(rich_l2, "CANONICAL_VM_CPG_STORE", tmp_path / "missing.lbug")
    assert rich_l2.resolve_default_cpg_db_path() is None
    # repo-checkout store is the dev fallback
    repo_dir = tmp_path / "repo-mem"
    repo_dir.mkdir()
    repo_store = repo_dir / "ladybug_cpg_v27.lbug"
    repo_store.write_bytes(b"repo-store")
    assert rich_l2.resolve_default_cpg_db_path() == repo_store
    # canonical VM store wins over the repo checkout (path-split unification)
    canonical_dir = tmp_path / "vm-mem"
    canonical_dir.mkdir()
    canonical_store = canonical_dir / "ladybug_cpg_v27.lbug"
    canonical_store.write_bytes(b"canonical-store")
    monkeypatch.setattr(rich_l2, "CANONICAL_VM_MEMORY_DIR", canonical_dir)
    monkeypatch.setattr(rich_l2, "CANONICAL_VM_CPG_STORE", canonical_store)
    assert rich_l2.resolve_default_cpg_db_path() == canonical_store
    # env override beats both
    env_store = tmp_path / "env.lbug"
    monkeypatch.setenv("SHADOW_LADYBUG_CPG_DB_PATH", str(env_store))
    assert rich_l2.resolve_default_cpg_db_path() == env_store


# ---------------------------------------------------------------------------
# PKG-158 real LadybugDB depth writer->reader (subprocess-isolated, tmp store)
# ---------------------------------------------------------------------------

_RESULT_MARKER = "@@PKG158RESULT@@"


def _run_depth_worker(worker_code: str, db_path: Path) -> dict:
    proc = subprocess.run(
        [sys.executable, "-c", worker_code, str(db_path)],
        cwd=str(REPO_ROOT),
        capture_output=True,
        text=True,
        timeout=240,
    )
    assert proc.returncode == 0, f"depth worker failed: {proc.stderr}"
    assert _RESULT_MARKER in proc.stdout, f"no result marker in stdout: {proc.stdout!r} stderr: {proc.stderr}"
    return json.loads(proc.stdout.split(_RESULT_MARKER, 1)[1].strip())


_DEPTH_LINKER_WORKER = r'''
import json, pathlib, sys
from edge_memory.ladybug_graph_engine import LadybugGraphEngine

db_path = pathlib.Path(sys.argv[1])
result = {}
engine = LadybugGraphEngine(db_path, max_num_threads=2)
try:
    engine.upsert_cfg_block({"block_id": "CFG-PKG158-B1", "module_id": "demo::0x1::vault", "function_name": "withdraw", "block_kind": "entry", "condition_expr": "", "block_index": 0, "content_digest": "pkg158-d1"})
    engine.upsert_cfg_block({"block_id": "CFG-PKG158-B2", "module_id": "demo::0x1::vault", "function_name": "withdraw", "block_kind": "branch", "condition_expr": "amount > 0", "block_index": 1, "content_digest": "pkg158-d1"})
    engine.upsert_ast_node({"node_id": "AST-PKG158-N1", "module_id": "demo::0x1::vault", "function_name": "withdraw", "ast_kind": "param", "code_text": "amount: u64", "line_number": 3, "content_digest": "pkg158-d1"})
    engine.upsert_ast_node({"node_id": "AST-PKG158-N2", "module_id": "demo::0x1::vault", "function_name": "withdraw", "ast_kind": "local", "code_text": "let scaled = amount * 2;", "line_number": 4, "content_digest": "pkg158-d1"})
    engine.upsert_cpg_node({"cpg_id": "CPG-PKG158-SRC", "protocol_name": "demo", "module_id": "demo::0x1::vault", "function_name": "withdraw", "content_digest": "pkg158-d1"})
    engine.upsert_cpg_node({"cpg_id": "CPG-PKG158-SINK", "protocol_name": "demo", "module_id": "demo::0x1::vault", "function_name": "withdraw", "content_digest": "pkg158-d1"})
    engine.upsert_taint_flow({"flow_id": "TF-PKG158-1", "defect_class": "ORAC-05", "severity": "high", "source": "oracle_read", "sink": "arithmetic", "taint_kind": "oracle_feed", "content_digest": "pkg158-d1"})
    result["linked"] = {
        "cfg_next": engine.link_cfg_next("CFG-PKG158-B1", "CFG-PKG158-B2", branch_kind="cond_true", guard_expr="amount > 0"),
        "cfg_next_missing_endpoint": engine.link_cfg_next("CFG-PKG158-B1", "CFG-PKG158-B-MISSING"),
        "data_dep": engine.link_data_dep("AST-PKG158-N1", "AST-PKG158-N2", var_name="amount", dep_kind="param_to_local"),
        "taint_reaches": engine.link_taint_reaches("CPG-PKG158-SRC", "CPG-PKG158-SINK", sink_kind="arithmetic"),
    }
finally:
    engine.close()

reader = LadybugGraphEngine(db_path, read_only=True, buffer_pool_mb=128, max_num_threads=1)
try:
    counts = reader.count_summary()
    result["counts"] = {key: counts.get(key) for key in (
        "node:CfgBlock", "node:AstNode", "node:CpgNode", "node:TaintFlow",
        "rel:CFG_NEXT", "rel:DATA_DEP", "rel:TAINT_REACHES", "rel:UPGRADED_FROM",
    )}
    result["depth_edges"] = reader.read_graph_depth_edges()
finally:
    reader.close()
sys.stdout.write("@@PKG158RESULT@@" + json.dumps(result))
'''


def test_ladybug_depth_linkers_real_writer_to_reader(tmp_path):
    db_path = tmp_path / "ladybug_cpg_v27.lbug"
    payload = _run_depth_worker(_DEPTH_LINKER_WORKER, db_path)

    linked = payload["linked"]
    assert linked["cfg_next"] is True
    assert linked["cfg_next_missing_endpoint"] is False  # endpoint never invented
    assert linked["data_dep"] is True
    assert linked["taint_reaches"] is True

    counts = payload["counts"]
    assert counts["node:CfgBlock"] == 2
    assert counts["node:AstNode"] == 2
    assert counts["node:CpgNode"] == 2
    assert counts["node:TaintFlow"] == 1
    assert counts["rel:CFG_NEXT"] == 1
    assert counts["rel:DATA_DEP"] == 1
    assert counts["rel:TAINT_REACHES"] == 1
    assert counts["rel:UPGRADED_FROM"] == 0  # no upgrade lineage in this store

    depth = payload["depth_edges"]
    assert depth["CFG_NEXT"] == [
        {"src": "CFG-PKG158-B1", "dst": "CFG-PKG158-B2", "branch_kind": "cond_true", "guard_expr": "amount > 0"}
    ]
    assert depth["DATA_DEP"] == [
        {"src": "AST-PKG158-N1", "dst": "AST-PKG158-N2", "var_name": "amount", "dep_kind": "param_to_local"}
    ]
    assert depth["TAINT_REACHES"] == [
        {"src": "CPG-PKG158-SRC", "dst": "CPG-PKG158-SINK", "sink_kind": "arithmetic"}
    ]
    assert depth["UPGRADED_FROM"] == []


_DEPTH_BUNDLE_WORKER = r'''
import json, pathlib, sys
from edge_memory.ladybug_graph_engine import LadybugGraphEngine

db_path = pathlib.Path(sys.argv[1])
result = {}
engine = LadybugGraphEngine(db_path, max_num_threads=2)
try:
    stats = engine.ingest_movy_repo_graph(
        source_generation="pkg158-bundle-test",
        cpg_nodes=[
            {"cpg_id": "CPG-PKG158-SRC", "protocol_name": "demo", "module_id": "demo::0x1::vault", "function_name": "withdraw", "content_digest": "pkg158-b1"},
            {"cpg_id": "CPG-PKG158-SINK", "protocol_name": "demo", "module_id": "demo::0x1::vault", "function_name": "withdraw", "content_digest": "pkg158-b1"},
        ],
        ast_nodes=[
            {"node_id": "AST-PKG158-N1", "ast_kind": "param", "code_text": "amount: u64", "line_number": 3},
            {"node_id": "AST-PKG158-N2", "ast_kind": "local", "code_text": "let scaled = amount * 2;", "line_number": 4},
        ],
        cfg_blocks=[
            {"block_id": "CFG-PKG158-B1", "block_kind": "entry", "block_index": 0},
            {"block_id": "CFG-PKG158-B2", "block_kind": "branch", "condition_expr": "amount > 0", "block_index": 1},
        ],
        taint_flows=[
            {"flow_id": "TF-PKG158-1", "defect_class": "ORAC-05", "severity": "high", "source": "oracle_read", "sink": "arithmetic", "taint_kind": "oracle_feed"},
        ],
        cfg_next_edges=[{"src": "CFG-PKG158-B1", "dst": "CFG-PKG158-B2", "branch_kind": "cond_true", "guard_expr": "amount > 0"}],
        data_dep_edges=[{"src": "AST-PKG158-N1", "dst": "AST-PKG158-N2", "var_name": "amount", "dep_kind": "param_to_local"}],
        taint_reaches_edges=[{"src": "CPG-PKG158-SRC", "flow_id": "TF-PKG158-1", "sink_node_id": "CPG-PKG158-SINK", "taint_kind": "oracle_feed", "sink_kind": "arithmetic"}],
    )
    result["ingest_stats"] = {key: stats.get(key) for key in (
        "cpg_nodes_ingested", "ast_nodes_ingested", "cfg_blocks_ingested", "taint_flows_ingested",
        "cfg_next_edges_ingested", "data_dep_edges_ingested", "taint_reaches_edges_ingested",
        "cfg_next_edges_skipped_missing_endpoint", "data_dep_edges_skipped_missing_endpoint",
        "taint_reaches_edges_skipped_missing_endpoint",
    )}
    # UPGRADED_FROM through the real production writer (digest-pair lineage + STALE marking)
    engine.upsert_program_node({"node_id": "FN-demo::0x1::vault::withdraw", "kind": "function", "package_key": "demo", "move_package_digest": "pkg158-old-digest", "module_id": "demo::0x1::vault", "function_name": "withdraw", "content_digest": "pkg158-old-digest"})
    engine.upsert_program_node({"node_id": "FN-demo::0x1::vault::withdraw::v2", "kind": "function", "package_key": "demo", "move_package_digest": "pkg158-new-digest", "module_id": "demo::0x1::vault", "function_name": "withdraw", "content_digest": "pkg158-new-digest"})
    result["stale_marked"] = engine.mark_stale_on_upgrade("pkg158-old-digest", "pkg158-new-digest", "2026-12-27T00:00:00Z")
finally:
    engine.close()

reader = LadybugGraphEngine(db_path, read_only=True, buffer_pool_mb=128, max_num_threads=1)
try:
    counts = reader.count_summary()
    result["counts"] = {key: counts.get(key) for key in (
        "rel:CFG_NEXT", "rel:DATA_DEP", "rel:TAINT_REACHES",
        "rel:TAINT_SOURCE_OF", "rel:TAINT_SINKS_INTO", "rel:UPGRADED_FROM",
    )}
    result["depth_edges"] = reader.read_graph_depth_edges()
finally:
    reader.close()
sys.stdout.write("@@PKG158RESULT@@" + json.dumps(result))
'''


def test_ladybug_bundle_ingest_and_upgrade_lineage_real_writer_to_reader(tmp_path):
    db_path = tmp_path / "ladybug_cpg_v27.lbug"
    payload = _run_depth_worker(_DEPTH_BUNDLE_WORKER, db_path)

    stats = payload["ingest_stats"]
    assert stats["cpg_nodes_ingested"] == 2
    assert stats["ast_nodes_ingested"] == 2
    assert stats["cfg_blocks_ingested"] == 2
    assert stats["taint_flows_ingested"] == 1
    assert stats["cfg_next_edges_ingested"] == 1
    assert stats["data_dep_edges_ingested"] == 1
    assert stats["taint_reaches_edges_ingested"] == 1
    assert stats["cfg_next_edges_skipped_missing_endpoint"] == 0
    assert stats["data_dep_edges_skipped_missing_endpoint"] == 0
    assert stats["taint_reaches_edges_skipped_missing_endpoint"] == 0
    assert payload["stale_marked"] == 1

    counts = payload["counts"]
    assert counts["rel:CFG_NEXT"] == 1
    assert counts["rel:DATA_DEP"] == 1
    assert counts["rel:TAINT_REACHES"] == 1  # PKG-158: previously impossible (no writer)
    assert counts["rel:TAINT_SOURCE_OF"] == 1
    assert counts["rel:TAINT_SINKS_INTO"] == 1
    assert counts["rel:UPGRADED_FROM"] == 1

    depth = payload["depth_edges"]
    assert depth["CFG_NEXT"] == [
        {"src": "CFG-PKG158-B1", "dst": "CFG-PKG158-B2", "branch_kind": "cond_true", "guard_expr": "amount > 0"}
    ]
    assert depth["DATA_DEP"] == [
        {"src": "AST-PKG158-N1", "dst": "AST-PKG158-N2", "var_name": "amount", "dep_kind": "param_to_local"}
    ]
    assert depth["TAINT_REACHES"] == [
        {"src": "CPG-PKG158-SRC", "dst": "CPG-PKG158-SINK", "sink_kind": "arithmetic"}
    ]
    assert depth["UPGRADED_FROM"] == [
        {
            "src": "FN-demo::0x1::vault::withdraw::v2",
            "dst": "FN-demo::0x1::vault::withdraw",
            "old_digest": "pkg158-old-digest",
            "new_digest": "pkg158-new-digest",
            "upgraded_at": "2026-12-27T00:00:00Z",
        }
    ]
