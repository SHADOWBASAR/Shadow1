"""PKG-155 CI dependency contracts for isolated Ladybug and legacy Kuzu."""

from __future__ import annotations

from pathlib import Path
import re


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_native_graph_dependencies_are_explicit_and_ladybug_is_locked() -> None:
    requirements = (REPO_ROOT / "requirements-dev.txt").read_text(encoding="utf-8")
    lines = [line.strip() for line in requirements.splitlines() if line.strip()]
    assert "-e .[graph,mcp,test]" in lines
    assert "ladybug>=0.24.0,<1" in lines
    assert "kuzu==0.11.3" in lines

    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert pyproject.count('"ladybug>=0.24.0,<1"') >= 2
    uv_lock = (REPO_ROOT / "uv.lock").read_text(encoding="utf-8")
    assert re.search(r'\[\[package\]\]\s+name = "ladybug"\s+version = "0\.24\.0"', uv_lock)


def test_ci_isolates_ladybug_tests_without_changing_test_exclusions() -> None:
    workflow = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert 'python -c "import ladybug; assert ladybug.__version__.startswith(\'0.24.\')"' in workflow
    assert 'python -c "import kuzu; assert kuzu.__version__ == \'0.11.3\'"' in workflow
    assert "tests/test_pkg155_ci_dependencies.py" in workflow

    ladybug_step = workflow.split("- name: Run Ladybug tests in an isolated process", 1)[1].split(
        "- name: Run offline Python, graph, scheduler, and MCP tests", 1
    )[0]
    main_tests = workflow.split("- name: Run offline Python, graph, scheduler, and MCP tests", 1)[1].split(
        "- name: Publish source index and test evidence", 1
    )[0]
    ladybug_files = (
        "tests/test_pkg136_ladybug_and_event_reset_ucb.py",
        "tests/test_pkg137_cross_framework_and_zero_overwrite_sync.py",
        "tests/test_pkg150_ladybug_ast_bq.py",
    )
    for test_file in ladybug_files:
        assert test_file in ladybug_step
        assert test_file not in main_tests
    assert workflow.count('-k "') == 1
    assert (
        '-k "not test_neo4j_live_bolt_bridge and not '
        "test_sophia_episodic_memory_preservation and not "
        "test_kuzu_w1_to_w10_multihop_and_373k_production_priority_index and not "
        "test_phase4_373740_corpus_and_5_memory_ring_loaders and not "
        'test_phase4_sync_all_stores_populates_8_skry_edges_and_no_detach_delete"'
    ) in workflow
    for rust_job in ("rust-workspace:", "rust-controller:", "rust-movy-adapters:"):
        assert rust_job in workflow


def test_kuzu_cpg_engine_opens_real_connection_and_executes_query(tmp_path: Path) -> None:
    from edge_memory.kuzu_cpg_engine import KuzuCpgEngine, detect_kuzu_schema_tag

    with KuzuCpgEngine(db_path=str(tmp_path / "pkg155_ci.db"), max_db_size_mb=64) as engine:
        assert engine.conn is not None
        assert detect_kuzu_schema_tag(engine.conn) == "l1_cpg"
        rows, _ = engine.query("RETURN 42 AS answer")
        assert rows == [[42]]
