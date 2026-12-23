from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from scripts.indexing import build_framework_function_map as framework_map


def test_framework_map_covers_all_framework_categories() -> None:
    report = framework_map.build_report()
    assert len(report["movy_subcommands"]) == 10
    assert len(report["bus_interfaces"]) == 7
    assert len(report["graph_stores"]) == 11
    assert {row["name"] for row in report["movy_subcommands"]} == {
        "sui fuzz",
        "sui static-analysis",
        "sui replay-seed",
        "sui fuzz-one",
        "sui trace-tx",
        "sui test",
        "sui build-deploy",
        "analysis export-repo-info",
        "analysis call-graph",
        "analysis type-graph",
    }
    assert {row["name"] for row in report["bus_interfaces"]} >= {
        "shadow_ipc_bus.sqlite3",
        "ipc_validation_queue",
        "arrow_ipc_streams",
        "parallax_grpc",
        "prometheus_exporter",
    }
    assert {row["name"] for row in report["graph_stores"]} >= {
        "ladybug_cpg_v27.lbug",
        "kuzu_cpg.db",
        "graphnosis.gai",
        "neo4j",
        "dual_graph_projection_stream.arrow",
        "leontief_atlas_priors.arrow",
        "kuzu_l2_w1_w10.arrow",
        "lbug_l2_w1_w10.arrow",
        "helix_graph_vector.sqlite3",
        "shadow_pgq.duckdb",
        "ucb_combination_feedback.arrow",
    }
    for row in report["movy_subcommands"]:
        assert row["aliases"] == []
        assert row["builders"] and row["callers"] and row["implementation"]
        assert row["cli_definition"]["path"]
    for row in report["bus_interfaces"]:
        assert row["source_refs"]
    for group in ("movy", "graphs", "leontief_ucb", "reader_wiring", "static_frameworks"):
        assert report["module_map"][group], group
    assert "select_freshest_graph_sqlite_path" in report["reader_functions"]
    assert "_discover_per_package_repo_info_paths" in report["reader_functions"]
    assert "evaluate_bandit_outcome" in report["reader_functions"]
    assert "append_ucb_combination_feedback" in report["reader_functions"]


def test_tree_sitter_status_is_explicit_and_honest() -> None:
    backend = framework_map._probe_tree_sitter()
    assert isinstance(backend["available"], bool)
    assert backend["parse_attempted"] is False
    assert backend["fake_parse"] is False
    if backend["available"]:
        assert backend["backend"] == "tree_sitter_move"
        assert "no source parse" in backend["probe"]
    else:
        assert backend["backend"] == "STRUCTURAL_ONLY_NOT_TREE_SITTER"
        assert backend["error"]


def test_report_is_not_l0_only_and_has_source_revision() -> None:
    report = framework_map.build_report()
    assert report["source_revision"]["commit"]
    assert report["generated_at_utc"]
    assert report["index_counts"]["symbols_catalog_entries"] == 7032
    assert report["call_edge_summary"]["count"] == 105
    assert report["dataflow_summary"]["count"] == 21
    assert len(report["graph_stores"]) >= 8
    assert len(report["bus_interfaces"]) >= 5
    assert len(report["reader_functions"]) >= 6
    assert report["call_edge_summary"]["count"] > 0
    assert report["dataflow_summary"]["count"] > 0
    assert report["runtime_acceptance"]["status"] == "NOT_PERFORMED"
    assert report["runtime_acceptance"]["E2"] == 0
    assert report["runtime_acceptance"]["E3"] == 0
    assert report["runtime_acceptance"]["full_loop_accepted"] is False
    assert report["live_evidence"]["runtime_acceptance_performed"] is False
    assert report["source_revision"]["second_full_scan"] is False
    assert report["source_revision"]["canonical_index_rebuilt"] is False


def test_detailed_source_refs_and_diff_reader_are_bound() -> None:
    report = framework_map.build_report()
    by_name = {row["symbol"]: row for row in report["reader_function_refs"]}
    assert set(framework_map.READER_FUNCTIONS) == set(report["reader_functions"])
    assert by_name["select_freshest_graph_sqlite_path"]["indexed"] is True
    assert by_name["evaluate_bandit_outcome"]["indexed"] is True
    assert by_name["append_ucb_combination_feedback"]["indexed"] is True
    # These functions are verified in the current diff but absent from the older index.
    assert by_name["export_repo_info_db_path"]["indexed"] is False
    assert by_name["_discover_per_package_repo_info_paths"]["indexed"] is False
    assert by_name["_refresh_movy_analysis_db_paths"]["indexed"] is False
    assert report["per_package_reader"]["present_in_current_diff"] is True
    tree_refs = {row["symbol"]: row for row in report["tree_sitter"]["source_functions"]}
    assert tree_refs["_try_init_tree_sitter_move"]["indexed"] is True
    assert tree_refs["build_tree_sitter_ast_args"]["indexed"] is True
    assert tree_refs["parse_tree_sitter_sexp"]["indexed"] is True
    assert tree_refs["run_tree_sitter_ast"]["indexed"] is True


def test_writer_reader_effect_and_no_sidecar_db_counts() -> None:
    report = framework_map.build_report()
    for row in report["bus_ipc"]["writer_reader_effect"]:
        assert row["writer"]
        assert row["readers"]
        assert row["effect"]
    for row in report["graph_stores"]:
        assert row["direct_db_counts"] is None
        assert row["writers"] and row["readers"]
        assert row["paths"]
    assert report["bus_ipc"]["ipc_root"]["path"] == "/srv/shadow/prod/ipc"
    assert report["bus_ipc"]["ipc_root"]["shm_path"] == "/dev/shm/shadow_ipc"
    assert "ipc_validation_queue" in report["bus_ipc"]["ipc_validation_queue"]["path"]


def test_write_report_creates_json_and_mermaid_markdown(tmp_path: Path) -> None:
    report = framework_map.build_report()
    json_path = tmp_path / "map.json"
    md_path = tmp_path / "map.md"
    framework_map.write_report(report, json_path, md_path)
    loaded = json.loads(json_path.read_text(encoding="utf-8"))
    assert loaded["source_revision"] == report["source_revision"]
    markdown = md_path.read_text(encoding="utf-8")
    assert "~~~mermaid" in markdown
    assert "Movy Subcommands" in markdown
    assert "Ladybug" in markdown
    assert "IPC Bus" in markdown
    assert "Tree-sitter-Backend" in markdown


def test_generator_main_writes_both_outputs(tmp_path: Path) -> None:
    json_path = tmp_path / "generated.json"
    md_path = tmp_path / "generated.md"
    script = Path(framework_map.__file__).resolve()
    result = subprocess.run(
        [sys.executable, str(script), "--json-out", str(json_path), "--md-out", str(md_path)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert json_path.is_file() and md_path.is_file()
    summary = json.loads(result.stdout)
    assert summary["movy_subcommands"] == 10
    assert summary["bus_interfaces"] == 7
    assert summary["graph_stores"] == 11
    assert summary["runtime_acceptance"]["status"] == "NOT_PERFORMED"
    assert summary["runtime_acceptance"]["E2"] == 0
    assert summary["runtime_acceptance"]["E3"] == 0
    assert summary["tree_sitter_backend"]["backend"] in {
        "tree_sitter_move",
        "STRUCTURAL_ONLY_NOT_TREE_SITTER",
    }
