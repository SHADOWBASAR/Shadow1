"""PKG-174: canonical Move AST/CFG/CPG extraction reaches the main Ladybug sync.

The extractor tests are source-only and need neither the native Ladybug DLL nor a
Kùzu/Ladybug database.  Empty and failing extraction are checked at the caller
boundary: no empty replacement CPG payload is handed to the main sync.
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

from edge_memory import kuzu_cpg_engine as cpg_engine
from scripts import movy_dual_solver_sync_orchestrator as orch


_CPG_PAYLOAD_KEYS = (
    "cpg_nodes",
    "ast_nodes",
    "cfg_blocks",
    "taint_flows",
    "ast_child_edges",
    "cfg_next_edges",
    "data_dep_edges",
    "calls_cpg_edges",
    "acquires_edges",
    "taint_reaches_edges",
)


def _write_move_source(targets_root: Path) -> Path:
    source = targets_root / "demo" / "sources" / "vault.move"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text(
        """module demo::vault {
    public entry fun withdraw(pool: &mut Pool, amount: u64) {
        let price = oracle::read();
        let adjusted = amount + price;
        if (adjusted > amount) {
            transfer::public_transfer(pool, amount);
        };
    }
}
""",
        encoding="utf-8",
    )
    return source


def _stub_pass_collaborators(monkeypatch, tmp_path: Path, sync_impl) -> list[str]:
    """Keep run_single_pass deterministic; only CPG extraction stays real."""
    scan_target_dirs: list[str] = []
    monkeypatch.setattr(orch, "BASE_DIR", str(tmp_path))
    monkeypatch.setattr(orch, "SHM_IPC", str(tmp_path / "ipc"))
    monkeypatch.setattr(orch, "STATUS_EXPORT_PATH", str(tmp_path / "status.json"))
    monkeypatch.setattr(orch, "TARGET_COMMANDS", {})
    monkeypatch.setattr(orch, "log", Mock())
    monkeypatch.setattr(orch, "resolve_shadow_node_role", lambda: "azure_heavy_verifier")
    monkeypatch.setattr(orch, "should_run_master_env_hydration_tick", lambda *args: False)
    monkeypatch.setattr(orch, "stage_persistent_shm_cache", Mock())
    monkeypatch.setattr(orch, "check_and_monitor_processes", lambda: {})
    monkeypatch.setattr(orch, "sync_movy_graphs_to_neo4j_and_kuzu", sync_impl)
    monkeypatch.setattr(orch, "inject_smt_witnesses_into_ipc_and_queues", lambda: {})
    monkeypatch.setattr(orch, "generate_target_movy_objects", Mock())
    monkeypatch.setattr(orch, "generate_target_movy_controls", Mock())
    monkeypatch.setattr(orch, "materialize_autocombo_and_elite_ptb_seeds", Mock())
    monkeypatch.setattr(orch, "publish_sheaf_hotspots_and_373k_batch", lambda active_targets: {})
    monkeypatch.setattr(orch, "refresh_live_leontief_sbf_and_arrow_to_ipc", lambda **kwargs: {})
    monkeypatch.setattr(orch, "_run_pkg72_closed_loop_hooks", lambda *args: {})
    monkeypatch.setattr(
        orch,
        "publish_e1_candidates_from_knowdit_and_domain",
        lambda **kwargs: {"status": "OK", "inserted": 0, "pending": 0, "patterns": 0},
    )
    monkeypatch.setattr(orch, "run_parallel_orthogonal_scans", lambda: {})
    monkeypatch.setattr(orch, "consolidate_all_crashes_and_pocs", lambda: {})
    monkeypatch.setattr(orch, "collect_movy_execution_metrics", lambda: {})
    monkeypatch.setattr(
        orch,
        "export_full_status",
        lambda proc_status, graph_status, *args, **kwargs: {"graph_status": graph_status},
    )

    def scan_all_move_targets_to_ipc(**kwargs):
        scan_target_dirs.append(kwargs["move_targets_dir"])
        return {"ok": True}

    monkeypatch.setitem(
        sys.modules,
        "scripts.knowdit_rex_ityfuzz_graph_engine",
        SimpleNamespace(scan_all_move_targets_to_ipc=scan_all_move_targets_to_ipc),
    )
    monkeypatch.setitem(
        sys.modules,
        "edge_memory.live_graph_analytics_and_sheaf_mutator",
        SimpleNamespace(run_live_graph_analytics_and_mutation_pass=lambda **kwargs: {"ok": True}),
    )
    return scan_target_dirs


def _log_text() -> str:
    return "\n".join(str(call.args[0]) for call in orch.log.call_args_list if call.args)


def test_real_extractor_produces_ast_cfg_dataflow_and_taint(tmp_path: Path) -> None:
    targets_root = tmp_path / "targets"
    source = _write_move_source(targets_root)

    move_files = cpg_engine._discover_move_files_for_cpg(str(targets_root))
    bundle = cpg_engine._extract_ast_cfg_cpg_bundle(move_files=move_files)

    assert move_files == [source.resolve()]
    for key in ("ast_nodes", "cfg_blocks", "taint_flows", "cfg_next_edges", "data_dep_edges"):
        assert bundle[key], f"real extractor returned no {key}"


def test_run_single_pass_passes_real_cpg_bundle_and_resolves_targets_once(
    monkeypatch, tmp_path: Path
) -> None:
    targets_root = tmp_path / "targets"
    source = _write_move_source(targets_root)
    resolver = Mock(return_value=str(targets_root))
    monkeypatch.setattr(orch, "resolve_move_targets_dir", resolver)

    real_discover = cpg_engine._discover_move_files_for_cpg
    real_extract = cpg_engine._extract_ast_cfg_cpg_bundle
    discover_calls = []
    extract_calls = []

    def discover_spy(package_dirs, **kwargs):
        discovered = real_discover(package_dirs, **kwargs)
        discover_calls.append({"package_dirs": package_dirs, "kwargs": kwargs, "files": discovered})
        return discovered

    def extract_spy(move_files, *args, **kwargs):
        bundle = real_extract(move_files, *args, **kwargs)
        extract_calls.append({"move_files": move_files, "bundle": bundle})
        return bundle

    monkeypatch.setattr(cpg_engine, "_discover_move_files_for_cpg", discover_spy)
    monkeypatch.setattr(cpg_engine, "_extract_ast_cfg_cpg_bundle", extract_spy)
    sync_calls = []

    def sync_spy(*args, **kwargs):
        sync_calls.append({"args": args, "kwargs": kwargs})
        return {"status": "OK"}

    scan_target_dirs = _stub_pass_collaborators(monkeypatch, tmp_path, sync_spy)
    report = orch.run_single_pass()

    assert report["graph_status"] == {"status": "OK"}
    assert resolver.call_count == 1
    assert len(discover_calls) == 1
    assert discover_calls[0]["package_dirs"] == str(targets_root)
    assert discover_calls[0]["files"] == [source.resolve()]
    assert len(extract_calls) == 1
    assert extract_calls[0]["move_files"] == [source.resolve()]
    assert len(sync_calls) == 1
    assert sync_calls[0]["args"] == ()
    assert set(sync_calls[0]["kwargs"]) == {"cpg_bundle"}
    handed_off = sync_calls[0]["kwargs"]["cpg_bundle"]
    assert handed_off is extract_calls[0]["bundle"]
    assert any(handed_off.get(key) for key in _CPG_PAYLOAD_KEYS)
    assert handed_off["cfg_next_edges"]
    assert handed_off["data_dep_edges"]
    assert scan_target_dirs == [str(targets_root)]


def test_run_single_pass_no_move_files_skips_empty_cpg_handoff(
    monkeypatch, tmp_path: Path
) -> None:
    targets_root = tmp_path / "empty_targets"
    targets_root.mkdir()
    resolver = Mock(return_value=str(targets_root))
    monkeypatch.setattr(orch, "resolve_move_targets_dir", resolver)
    extractor = Mock()
    monkeypatch.setattr(cpg_engine, "_extract_ast_cfg_cpg_bundle", extractor)
    existing_graph = {"AstNode": 7, "CfgBlock": 5, "CFG_NEXT": 4}
    sync_calls = []

    def sync_spy(*args, **kwargs):
        sync_calls.append({"args": args, "kwargs": kwargs})
        return {"status": "SKIPPED"}

    _stub_pass_collaborators(monkeypatch, tmp_path, sync_spy)
    report = orch.run_single_pass()

    assert report["graph_status"] == {"status": "SKIPPED"}
    assert resolver.call_count == 1
    extractor.assert_not_called()
    assert len(sync_calls) == 1
    assert "cpg_bundle" not in sync_calls[0]["kwargs"]
    assert existing_graph == {"AstNode": 7, "CfgBlock": 5, "CFG_NEXT": 4}
    assert "NO_MOVE_FILES" in _log_text()
    assert "preserving existing graph" in _log_text()


def test_run_single_pass_empty_extractor_output_skips_cpg_handoff(
    monkeypatch, tmp_path: Path
) -> None:
    targets_root = tmp_path / "targets"
    _write_move_source(targets_root)
    monkeypatch.setattr(orch, "resolve_move_targets_dir", Mock(return_value=str(targets_root)))
    monkeypatch.setattr(
        cpg_engine,
        "_extract_ast_cfg_cpg_bundle",
        Mock(return_value={"parser_backend": "test", **{key: {} for key in _CPG_PAYLOAD_KEYS}}),
    )
    sync_calls = []

    def sync_spy(*args, **kwargs):
        sync_calls.append(kwargs)
        return {"status": "OK"}

    _stub_pass_collaborators(monkeypatch, tmp_path, sync_spy)
    orch.run_single_pass()

    assert sync_calls == [{}]
    assert "EMPTY_EXTRACTION" in _log_text()


def test_run_single_pass_extractor_error_is_visible_and_preserves_graph(
    monkeypatch, tmp_path: Path
) -> None:
    targets_root = tmp_path / "targets"
    _write_move_source(targets_root)
    monkeypatch.setattr(orch, "resolve_move_targets_dir", Mock(return_value=str(targets_root)))
    monkeypatch.setattr(
        cpg_engine,
        "_extract_ast_cfg_cpg_bundle",
        Mock(side_effect=RuntimeError("extractor boom")),
    )
    existing_graph = {"AstNode": 11, "TaintFlow": 3, "DATA_DEP": 8}
    sync_calls = []

    def sync_spy(*args, **kwargs):
        sync_calls.append(kwargs)
        return {"status": "OK"}

    _stub_pass_collaborators(monkeypatch, tmp_path, sync_spy)
    report = orch.run_single_pass()

    assert report["graph_status"] == {"status": "OK"}
    assert sync_calls == [{}]
    assert existing_graph == {"AstNode": 11, "TaintFlow": 3, "DATA_DEP": 8}
    assert "EXTRACTION_FAILED:RuntimeError" in _log_text()
    assert "extractor boom" in _log_text()
    assert "preserving existing graph" in _log_text()
