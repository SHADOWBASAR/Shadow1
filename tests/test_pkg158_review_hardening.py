"""PKG-158 CodeRabbit follow-up regression tests (isolated fixtures only)."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from edge_memory import ladybug_graph_engine as lge
from scripts.ops import generate_rich_kuzu_l2_arrow_and_index as rich
from scripts.ops import shadow_control_channel_bridge as bridge

ROOT = Path(__file__).resolve().parents[1]


def _rust_schema() -> str:
    return (
        bridge.RUST_SCHEMA_CONST_START
        + "\n"
        + bridge.CONTROL_DDL
        + ";\n"
        + bridge.OBSERVATION_DDL
        + ";\n"
        + bridge.RUST_SCHEMA_CONST_END
    )


def test_forbidden_sql_tokens_ignore_case_comments_and_literals():
    sql = (
        "delete from ipc_movy_control; DROP /* comment */ TABLE old;\n"
        "-- DROP TABLE ignored\n"
        "/* DELETE FROM ignored */ 'DROP TABLE string_literal'"
    )
    assert set(bridge._forbidden_schema_operations(sql)) == {"DELETE FROM", "DROP TABLE"}
    assert bridge._forbidden_schema_operations(
        "-- DELETE FROM x\n/* DROP TABLE y */ 'ALTER TABLE z'"
    ) == []


def test_contract_rejects_missing_strict_and_table_constraints(tmp_path: Path):
    good = tmp_path / "good.rs"
    good.write_text(_rust_schema(), encoding="utf-8")
    assert bridge.verify_rust_control_contract(good)["ok"] is True

    no_strict = tmp_path / "no-strict.rs"
    no_strict.write_text(_rust_schema().replace(") STRICT", ")"), encoding="utf-8")
    report = bridge.verify_rust_control_contract(no_strict)
    assert report["ok"] is False
    assert any("option drift" in error for error in report["errors"])

    extra_constraint = tmp_path / "extra-constraint.rs"
    extra_constraint.write_text(
        _rust_schema().replace(") STRICT", ", CONSTRAINT extra UNIQUE(target_name)) STRICT", 1),
        encoding="utf-8",
    )
    report = bridge.verify_rust_control_contract(extra_constraint)
    assert report["ok"] is False
    assert any("constraint drift" in error for error in report["errors"])


def test_l2_publication_fails_closed_when_selected_cpg_is_unreadable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        rich,
        "build_rich_l2_dataset",
        lambda _path: ([], {"by_target": {}}, {"source_backend": "missing", "graph_read_fallback": "not_opened"}),
    )
    out_dir = tmp_path / "out"
    mirror_dir = tmp_path / "mirror"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "generate_rich_kuzu_l2_arrow_and_index.py",
            "--cpg-db",
            str(tmp_path / "selected.lbug"),
            "--out-dir",
            str(out_dir),
            "--mirror-dir",
            str(mirror_dir),
        ],
    )
    rc = rich.main()
    assert rc == 2
    assert not out_dir.exists()
    assert not mirror_dir.exists()


def test_commented_old_table_definition_is_not_selected():
    sql = "/* CREATE TABLE IF NOT EXISTS ipc_movy_control (checkpoint TEXT); */\n" + bridge.CONTROL_DDL
    statement = bridge._extract_create_table(sql, "ipc_movy_control")
    assert statement is not None
    assert "checkpoint            INTEGER NOT NULL" in statement
    assert "checkpoint TEXT" not in statement


def test_ddl_accepts_newline_before_opening_parenthesis():
    sql = "CREATE TABLE IF NOT EXISTS ipc_movy_control\n(" + bridge.CONTROL_DDL.split("(", 1)[1]
    assert bridge._extract_create_table(sql, "ipc_movy_control") is not None


def test_commented_rust_schema_copy_is_ignored(tmp_path: Path):
    commented = tmp_path / "commented.rs"
    commented.write_text("// SHADOW_IPC_BUS_SCHEMA_SQL: &str = r#\"\n" + _rust_schema(), encoding="utf-8")
    assert bridge.verify_rust_control_contract(commented)["ok"] is True
    changed = tmp_path / "changed.rs"
    changed.write_text(
        "// SHADOW_IPC_BUS_SCHEMA_SQL: &str = r#\"\n"
        + _rust_schema().replace("checkpoint            INTEGER NOT NULL", "checkpoint            TEXT NOT NULL"),
        encoding="utf-8",
    )
    assert bridge.verify_rust_control_contract(changed)["ok"] is False


def test_relative_cpg_override_and_mirror_use_configured_memory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    configured = tmp_path / "configured-memory"
    configured.mkdir()
    monkeypatch.setenv("SHADOW_MEMORY_DIR", str(configured))
    monkeypatch.setenv("SHADOW_LADYBUG_CPG_DB_PATH", "custom.lbug")
    assert rich.resolve_default_cpg_db_path() == configured / "custom.lbug"
    assert lge.resolve_dedicated_cpg_store_path(configured) == configured / "custom.lbug"
    assert rich.resolve_default_mirror_dir() == configured


def test_explicit_data_root_does_not_fall_back_to_production(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    data_root = tmp_path / "staging"
    monkeypatch.setenv("SHADOW_DATA_ROOT", str(data_root))
    monkeypatch.setattr(rich, "CANONICAL_VM_CPG_STORE", tmp_path / "production.lbug")
    (tmp_path / "production.lbug").write_bytes(b"production")
    assert rich.resolve_configured_memory_dir() == data_root / "memory"
    assert rich.resolve_default_cpg_db_path() is None
    assert rich.resolve_default_mirror_dir() is None


def test_overwatch_memory_resolver_honors_explicit_ci_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from scripts.ops import shadow_overwatch_status as overwatch

    monkeypatch.setenv("SHADOW_MEMORY_DIR", str(tmp_path / "isolated-memory"))
    assert overwatch._resolve_overwatch_memory_dir(tmp_path) == tmp_path / "isolated-memory"


def test_home_directory_is_expanded_before_path_selection(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("SHADOW_MEMORY_DIR", "~/memory")
    monkeypatch.setenv("SHADOW_LADYBUG_CPG_DB_PATH", "~/graphs/cpg.lbug")
    assert rich.resolve_configured_memory_dir() == Path.home() / "memory"
    assert rich.resolve_default_cpg_db_path() == Path.home() / "graphs" / "cpg.lbug"
    assert lge.resolve_dedicated_cpg_store_path() == Path.home() / "graphs" / "cpg.lbug"


def test_graphnosis_existing_engram_is_preserved(tmp_path: Path):
    from edge_memory.graphnosis_engine import GraphnosisEngine

    source = (ROOT / "edge_memory" / "sync_unified_multi_graph.py").read_text(encoding="utf-8")
    assert "os.remove(gai_path)" not in source
    path = tmp_path / "graphnosis.gai"
    engine = GraphnosisEngine(file_path=str(path))
    engine.add_node(node_id="KEEP-1", kind="Package", label="keep", properties={"source": "fixture"})
    engine.save_engram()
    engine.add_node(node_id="NEW-1", kind="Module", label="new", properties={})
    engine.add_edge(source_id="NEW-1", target_id="KEEP-1", relation="CALLS")
    engine.add_edge(source_id="NEW-1", target_id="KEEP-1", relation="CALLS")
    engine.save_engram()
    reopened = GraphnosisEngine(file_path=str(path))
    assert "KEEP-1" in reopened.nodes
    assert "NEW-1" in reopened.nodes
    assert len(reopened.edges) == 1
    assert len(reopened.outgoing_edges["NEW-1"]) == 1


def test_graph_identity_and_sink_kind_real_writer_reader(tmp_path: Path):
    db_path = tmp_path / "identity.lbug"
    worker = r'''
import json, sys
from edge_memory.ladybug_graph_engine import LadybugGraphEngine

path = sys.argv[1]
e = LadybugGraphEngine(path, max_num_threads=2)
try:
    for node_id in ("A1", "A2"):
        e.upsert_ast_node({"node_id": node_id, "module_id": "demo::vault", "function_name": "withdraw", "ast_kind": "local", "code_text": "x", "line_number": 1, "content_digest": "d1"})
    for block_id in ("B1", "B2"):
        e.upsert_cfg_block({"block_id": block_id, "module_id": "demo::vault", "function_name": "withdraw", "block_kind": "entry", "condition_expr": "", "block_index": 0, "content_digest": "d1"})
    for cpg_id in ("C1", "C2"):
        e.upsert_cpg_node({"cpg_id": cpg_id, "protocol_name": "demo", "module_id": "demo::vault", "function_name": "withdraw", "content_digest": "d1"})
    e.link_data_dep("A1", "A2", var_name="x", dep_kind="read")
    e.link_data_dep("A1", "A2", var_name="y", dep_kind="write")
    e.link_cfg_next("B1", "B2", branch_kind="cond_true", guard_expr="x > 0")
    e.link_cfg_next("B1", "B2", branch_kind="cond_false", guard_expr="x <= 0")
    e.link_taint_reaches("C1", "C2", sink_kind="user_input")
    e.link_taint_reaches("C1", "C2", sink_kind="")
    e.link_taint_reaches("C1", "C2", sink_kind="other", historical_migration=True)
finally:
    e.close()
r = LadybugGraphEngine(path, read_only=True, buffer_pool_mb=128, max_num_threads=1)
try:
    counts = r.count_summary()
    edges = r.read_graph_depth_edges()
finally:
    r.close()
print("@@RESULT@@" + json.dumps({"counts": counts, "edges": edges}))
'''
    proc = subprocess.run(
        [sys.executable, "-c", worker, str(db_path)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=240,
    )
    assert proc.returncode == 0, proc.stderr
    payload = json.loads(proc.stdout.split("@@RESULT@@", 1)[1])
    counts = payload["counts"]
    assert counts["rel:DATA_DEP"] == 2
    assert counts["rel:CFG_NEXT"] == 2
    assert counts["rel:TAINT_REACHES"] == 1
    assert payload["edges"]["DATA_DEP"][0]["var_name"] == "x"
    assert payload["edges"]["DATA_DEP"][1]["var_name"] == "y"
    assert payload["edges"]["CFG_NEXT"][0]["branch_kind"] == "cond_true"
    assert payload["edges"]["CFG_NEXT"][1]["branch_kind"] == "cond_false"
    assert payload["edges"]["TAINT_REACHES"][0]["sink_kind"] == "user_input"
