from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.indexing import build_framework_function_map as framework_map


def _canonical_index_payload() -> dict:
    path = framework_map.ROOT / "docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json"
    return json.loads(path.read_text(encoding="utf-8"))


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
    assert backend["fake_parse"] is False
    assert backend["runtime_acceptance"] == "NOT_PERFORMED"
    if backend["parse_attempted"]:
        assert backend["backend"] == "tree_sitter_move"
        assert backend["backend_status"] == "TREE_SITTER_MOVE_REAL_PARSE"
        assert backend["totals"]["nodes"] > 0
        assert backend["totals"]["functions"] > 0
        assert backend["totals"]["calls"] > 0
        assert backend["negative_control"]["ok"] is True
    else:
        assert backend["backend"] == "STRUCTURAL_ONLY_NOT_TREE_SITTER"
        assert backend["error"]
        assert backend["totals"] is None
        assert backend["unavailable_reasons"]


def test_report_is_not_l0_only_and_has_source_revision() -> None:
    report = framework_map.build_report()
    index_payload = _canonical_index_payload()
    assert report["task_id"] == "PKG-148-TREE-SITTER-MOVE-AST-20261224"
    assert report["schema_version"] == "pkg148-framework-function-map-v2"
    assert report["source_revision"]["commit"] == index_payload["source_revision"]["commit"]
    assert report["generated_at_utc"]
    # The report projects the canonical index faithfully instead of pinning
    # stale hard-coded counts; both sides must match exactly.
    assert report["index_counts"] == index_payload["counts"]
    assert report["call_edge_summary"]["count"] == index_payload["counts"]["call_edges_entries"]
    assert report["dataflow_summary"]["count"] == index_payload["counts"]["dataflow_and_schemas_entries"]
    assert report["call_edge_summary"]["count"] > 0
    assert report["dataflow_summary"]["count"] > 0
    assert len(report["graph_stores"]) >= 8
    assert len(report["bus_interfaces"]) >= 5
    assert len(report["reader_functions"]) >= 6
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
    assert by_name["export_repo_info_db_path"]["indexed"] is True
    assert by_name["_discover_per_package_repo_info_paths"]["indexed"] is True
    assert by_name["_refresh_movy_analysis_db_paths"]["indexed"] is True
    reader = report["per_package_reader"]
    # Honest diff reflection instead of a stale hard-coded diff state.
    assert isinstance(reader["present_in_current_diff"], bool)
    assert reader["present_in_current_diff"] == bool(reader["current_diff_paths"])
    assert set(reader["current_diff_paths"]) <= set(report["checkout_observation"]["diff_paths"])
    tree_refs = {row["symbol"]: row for row in report["tree_sitter"]["source_functions"]}
    assert tree_refs["_try_init_tree_sitter_move"]["indexed"] is True
    assert tree_refs["build_tree_sitter_ast_args"]["indexed"] is True
    assert tree_refs["parse_tree_sitter_sexp"]["indexed"] is True
    assert tree_refs["run_tree_sitter_ast"]["indexed"] is True


def test_tree_sitter_backend_block_is_real_or_honestly_unavailable() -> None:
    report = framework_map.build_report()
    ts = report["tree_sitter_backend"]
    assert ts["fake_parse"] is False
    assert ts["runtime_acceptance"] == "NOT_PERFORMED"
    if ts["parse_attempted"]:
        assert ts["backend"] == "tree_sitter_move"
        assert ts["parsed_sources"]
        for entry in ts["parsed_sources"]:
            assert entry["node_count"] > 0
            assert entry["function_count"] > 0
            assert entry["call_count"] > 0
        assert ts["totals"]["nodes"] == sum(e["node_count"] for e in ts["parsed_sources"])
        assert (ts.get("grammar") or {}).get("sha256")
    else:
        assert ts["backend"] == "STRUCTURAL_ONLY_NOT_TREE_SITTER"
        assert ts["unavailable_reasons"]
        assert ts["parsed_sources"] == []
    # The PyPI binding is never the grammar source, whatever its import state.
    assert "site-packages" not in (str(ts.get("grammar_source")) or "")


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
    if report["tree_sitter_backend"]["parse_attempted"]:
        assert "Echte Parse-Ergebnisse" in markdown
        assert str(report["tree_sitter_backend"]["grammar"]["sha256"]) in markdown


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
    assert summary["task_id"] == "PKG-148-TREE-SITTER-MOVE-AST-20261224"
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
    if summary["tree_sitter_backend"]["backend"] == "tree_sitter_move":
        assert summary["tree_sitter_backend"]["parse_attempted"] is True
        assert summary["tree_sitter_backend"]["totals"]["nodes"] > 0


def test_default_pkg148_report_readback() -> None:
    json_path = framework_map.JSON_DEFAULT
    md_path = framework_map.MD_DEFAULT
    if not json_path.is_file() or not md_path.is_file():
        pytest.skip("PKG-148 report files not generated in this checkout yet")
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["task_id"] == framework_map.TASK_ID
    ts = data["tree_sitter_backend"]
    assert ts["fake_parse"] is False
    if ts["parse_attempted"]:
        assert ts["backend"] == "tree_sitter_move"
        assert ts["totals"]["nodes"] > 0
        assert ts["totals"]["functions"] > 0
        if ts.get("host_generation_probe") is not None:
            assert ts["evidence_environment"]
            assert ts["host_generation_probe"]["fake_parse"] is False
    else:
        assert ts["backend"] == "STRUCTURAL_ONLY_NOT_TREE_SITTER"
        assert ts["unavailable_reasons"]
    markdown = md_path.read_text(encoding="utf-8")
    assert "PKG-148" in markdown
    assert "Tree-sitter-Backend" in markdown
    assert "~~~mermaid" in markdown


def test_partial_parse_errors_and_selected_grammar_provenance_reach_error_and_markdown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source_error = "broken.move: parse failed: ValueError: synthetic review fixture"
    source_hint = (
        "explicit --grammar path; actual selected grammar: /tmp/custom-move.so; "
        "SHA-256 abc123 computed from the selected file; ctypes load verified in this process; "
        "remote SSH verification not performed by this probe"
    )
    probe = {
        "tree_sitter_importable": True,
        "tree_sitter_version": "test",
        "parser_configured": True,
        "parse_attempted": True,
        "fake_parse": False,
        "parsed_sources": [{
            "rel_path": "good.move",
            "source_bytes": 10,
            "node_count": 5,
            "error_node_count": 0,
            "missing_node_count": 0,
            "function_count": 1,
            "call_count": 1,
            "has_error": False,
            "functions": [],
            "calls": [],
        }],
        "totals": {
            "sources": 1,
            "source_bytes": 10,
            "nodes": 5,
            "error_nodes": 0,
            "missing_nodes": 0,
            "functions": 1,
            "calls": 1,
        },
        "has_error": False,
        "negative_control": {"has_error": True, "error_node_count": 1, "ok": True},
        "errors": [source_error],
        "unavailable_reasons": [],
        "grammar": {
            "path": "/tmp/custom-move.so",
            "sha256": "abc123",
            "format": "ELF64-x86_64",
            "source_hint": source_hint,
        },
        "pypi_tree_sitter_move": {"importable": False},
    }
    finalized = framework_map.finalize_probe(dict(probe))
    assert source_error in finalized["error"]
    successful = dict(probe)
    successful["errors"] = []
    assert framework_map.finalize_probe(successful)["error"] is None

    monkeypatch.setattr(
        framework_map,
        "probe_tree_sitter_backend",
        lambda *args, **kwargs: dict(probe),
    )
    report = framework_map.build_function_map(
        index_data=_canonical_index_payload(),
        probe=probe,
    )
    markdown = framework_map.render_markdown(report)
    assert source_error in report["tree_sitter"]["error"]
    assert source_error in markdown
    assert source_hint in markdown
    assert "Skry-Grammatik der Azure-Primary" not in markdown


def test_negative_control_failure_reaches_function_map_without_discarding_parse(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    probe = {
        "tree_sitter_importable": True,
        "tree_sitter_version": "test",
        "parser_configured": True,
        "parse_attempted": True,
        "fake_parse": False,
        "parsed_sources": [{
            "rel_path": "good.move",
            "source_bytes": 10,
            "node_count": 5,
            "error_node_count": 0,
            "missing_node_count": 0,
            "function_count": 1,
            "call_count": 1,
            "has_error": False,
            "functions": [],
            "calls": [],
        }],
        "totals": {
            "sources": 1,
            "source_bytes": 10,
            "nodes": 5,
            "error_nodes": 0,
            "missing_nodes": 0,
            "functions": 1,
            "calls": 1,
        },
        "has_error": False,
        "negative_control": {"has_error": False, "error_node_count": 0, "ok": False},
        "errors": [],
        "unavailable_reasons": [],
        "grammar": {"path": "/tmp/custom-move.so", "sha256": "abc123"},
        "pypi_tree_sitter_move": {"importable": False},
    }
    finalized = framework_map.finalize_probe(dict(probe))
    assert finalized["status"] == "REAL_PARSE_WITH_ERRORS"
    assert finalized["parsed_sources"] == probe["parsed_sources"]
    assert any("negative control" in error for error in finalized["errors"])
    assert "negative control" in finalized["error"]

    monkeypatch.setattr(
        framework_map,
        "probe_tree_sitter_backend",
        lambda *args, **kwargs: dict(probe),
    )
    report = framework_map.build_function_map(
        index_data=_canonical_index_payload(),
        probe=probe,
    )
    markdown = framework_map.render_markdown(report)
    assert report["tree_sitter"]["status"] == "REAL_PARSE_WITH_ERRORS"
    assert report["tree_sitter"]["parsed_sources"]
    assert "negative control" in report["tree_sitter"]["error"]
    assert "negative control" in markdown


def test_probe_environment_cannot_override_computed_evidence_provenance(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unavailable = {
        "tree_sitter_importable": False,
        "tree_sitter_version": None,
        "parser_configured": False,
        "parse_attempted": False,
        "fake_parse": False,
        "parsed_sources": [],
        "totals": None,
        "has_error": None,
        "negative_control": None,
        "errors": ["synthetic unavailable"],
        "unavailable_reasons": ["synthetic unavailable"],
        "grammar": None,
        "pypi_tree_sitter_move": {"importable": False},
    }
    probe_path = tmp_path / "probe.json"
    probe_path.write_text(
        json.dumps({
            "environment": {
                "mode": "forged-mode",
                "source_file": "forged-source.json",
                "source_sha256": "0" * 64,
                "runner": "review-fixture",
            },
            "probe": unavailable,
        }),
        encoding="utf-8",
    )
    json_path = tmp_path / "map.json"
    md_path = tmp_path / "map.md"
    monkeypatch.setattr(
        framework_map,
        "probe_tree_sitter_backend",
        lambda *args, **kwargs: dict(unavailable),
    )

    exit_code = framework_map.main([
        "--probe-json", str(probe_path),
        "--json-out", str(json_path),
        "--md-out", str(md_path),
    ])

    assert exit_code == 0
    report = json.loads(json_path.read_text(encoding="utf-8"))
    environment = report["tree_sitter_backend"]["evidence_environment"]
    assert environment["mode"] == "injected-probe-json"
    assert environment["source_file"] == str(probe_path)
    assert environment["source_sha256"] == hashlib.sha256(probe_path.read_bytes()).hexdigest()
    assert environment["runner"] == "review-fixture"


def test_set_language_abi_value_error_is_unavailable_and_function_map_still_builds(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mts = framework_map._move_tree_sitter_probe
    language = object()

    class AbiIncompatibleParser:
        def __init__(self, language=None) -> None:
            self.language = None

        def set_language(self, language) -> None:
            raise ValueError("Incompatible Language version 15. Must be between 13 and 14")

    class FakeTreeSitter:
        __version__ = "0.24.0"
        __file__ = "review-fixture-tree-sitter"
        Parser = AbiIncompatibleParser

    def fake_import(name: str):
        if name == "tree_sitter":
            return FakeTreeSitter
        raise ModuleNotFoundError(name)

    grammar = tmp_path / "move.so"
    grammar.write_bytes(b"review fixture grammar")
    candidates = [{"path": str(grammar), "exists": True, "source_hint": "review fixture"}]
    monkeypatch.setattr(mts.importlib, "import_module", fake_import)
    monkeypatch.setattr(
        mts,
        "_resolve_grammar_with_library",
        lambda *args, **kwargs: (
            grammar,
            candidates,
            [],
            (0x1234, {"library_path": str(grammar), "symbol": mts.GRAMMAR_SYMBOL}),
        ),
    )
    monkeypatch.setattr(
        mts,
        "build_language",
        lambda *args, **kwargs: (language, "review-fixture", []),
    )

    probe = mts.probe(tmp_path, pypi_check=False)

    assert probe["parse_attempted"] is False
    assert probe["parser_configured"] is False
    assert probe["fake_parse"] is False
    assert probe["parsed_sources"] == []
    assert probe["totals"] is None
    assert probe["tree_sitter_version"] == "0.24.0"
    assert "ValueError" in probe["errors"][0]
    assert "Incompatible Language version 15" in probe["unavailable_reasons"][0]
    assert "0.24.0" in probe["unavailable_reasons"][0]

    report = framework_map.build_function_map(index_data=_canonical_index_payload())
    backend = report["tree_sitter_backend"]
    assert backend["backend"] == "STRUCTURAL_ONLY_NOT_TREE_SITTER"
    assert backend["parse_attempted"] is False
    assert backend["fake_parse"] is False
    assert backend["parsed_sources"] == []
    assert backend["totals"] is None
    assert "Incompatible Language version 15" in backend["error"]


def _unavailable_probe_payload() -> dict:
    return {
        "tree_sitter_importable": False,
        "tree_sitter_version": None,
        "parser_configured": False,
        "parse_attempted": False,
        "fake_parse": False,
        "parsed_sources": [],
        "totals": None,
        "has_error": None,
        "negative_control": None,
        "errors": ["synthetic unavailable"],
        "unavailable_reasons": ["synthetic unavailable"],
        "grammar": None,
        "pypi_tree_sitter_move": {"importable": False},
    }


def test_probe_json_is_read_once_as_bytes_and_sha256_uses_those_exact_bytes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = {
        "environment": {
            "mode": "forged-mode",
            "source_file": "forged-source.json",
            "source_sha256": "0" * 64,
            "runner": "Prüfläuf-Räksmörgås",
        },
        "probe": _unavailable_probe_payload(),
    }
    probe_path = tmp_path / "probe-bytes.json"
    probe_bytes = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    probe_path.write_bytes(probe_bytes)
    json_path = tmp_path / "map.json"
    md_path = tmp_path / "map.md"

    real_read_text = framework_map.read_text
    real_sha256 = framework_map.sha256

    def guarded_read_text(path: Path) -> str:
        assert Path(path) != probe_path, "probe JSON must be read once as bytes, never through read_text"
        return real_read_text(path)

    def guarded_sha256(path: Path) -> str:
        assert Path(path) != probe_path, "probe SHA-256 must hash the single byte read, not a second file read"
        return real_sha256(path)

    monkeypatch.setattr(framework_map, "read_text", guarded_read_text)
    monkeypatch.setattr(framework_map, "sha256", guarded_sha256)
    monkeypatch.setattr(
        framework_map,
        "probe_tree_sitter_backend",
        lambda *args, **kwargs: _unavailable_probe_payload(),
    )

    exit_code = framework_map.main([
        "--probe-json", str(probe_path),
        "--json-out", str(json_path),
        "--md-out", str(md_path),
    ])

    assert exit_code == 0
    report = json.loads(json_path.read_text(encoding="utf-8"))
    environment = report["tree_sitter_backend"]["evidence_environment"]
    assert environment["mode"] == "injected-probe-json"
    assert environment["source_file"] == str(probe_path)
    # The digest describes exactly the bytes that json.loads parsed.
    assert environment["source_sha256"] == hashlib.sha256(probe_bytes).hexdigest()
    assert environment["source_sha256"] == hashlib.sha256(probe_path.read_bytes()).hexdigest()
    assert environment["runner"] == payload["environment"]["runner"]
    assert report["tree_sitter_backend"]["parse_attempted"] is False


def test_probe_json_byte_snapshot_with_bom_is_parsed_and_hashed_verbatim(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = {
        "environment": {"mode": "utf-8-sig-file", "runner": "BOM-Prüfung"},
        "probe": _unavailable_probe_payload(),
    }
    probe_path = tmp_path / "probe-bom.json"
    probe_bytes = b"\xef\xbb\xbf" + json.dumps(payload, ensure_ascii=False).encode("utf-8")
    probe_path.write_bytes(probe_bytes)
    json_path = tmp_path / "map.json"
    md_path = tmp_path / "map.md"
    monkeypatch.setattr(
        framework_map,
        "probe_tree_sitter_backend",
        lambda *args, **kwargs: _unavailable_probe_payload(),
    )

    exit_code = framework_map.main([
        "--probe-json", str(probe_path),
        "--json-out", str(json_path),
        "--md-out", str(md_path),
    ])

    assert exit_code == 0
    report = json.loads(json_path.read_text(encoding="utf-8"))
    environment = report["tree_sitter_backend"]["evidence_environment"]
    # The digest covers the exact file bytes including the UTF-8 BOM; parse
    # and digest describe one and the same immutable byte snapshot.
    assert environment["source_sha256"] == hashlib.sha256(probe_bytes).hexdigest()
    assert environment["runner"] == "BOM-Prüfung"


def test_probe_json_with_invalid_utf8_fails_loudly_instead_of_replacing_bytes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = {"environment": {"runner": "korrupt"}, "probe": _unavailable_probe_payload()}
    raw = json.dumps(payload, ensure_ascii=True).encode("utf-8")
    corrupt = raw.replace(b"korrupt", b"korru\xffpt")
    assert corrupt != raw
    assert b"korru\xffpt" in corrupt
    probe_path = tmp_path / "probe-corrupt.json"
    probe_path.write_bytes(corrupt)
    monkeypatch.setattr(
        framework_map,
        "probe_tree_sitter_backend",
        lambda *args, **kwargs: _unavailable_probe_payload(),
    )

    # The parsed evidence and the SHA-256 digest must describe the same
    # bytes: a lossy errors="replace" text decode would silently mutate the
    # evidence instead of failing loudly.
    with pytest.raises(ValueError):
        framework_map.main([
            "--probe-json", str(probe_path),
            "--json-out", str(tmp_path / "map.json"),
            "--md-out", str(tmp_path / "map.md"),
        ])
