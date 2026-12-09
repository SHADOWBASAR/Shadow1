"""Regression tests for python:S930 in init_jetson_edge.init_graphnosis and S8707 path guards."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from edge_memory import init_jetson_edge
from edge_memory.graphnosis_engine import AssertionStatus
from edge_memory.jetson_shadow_daemon import _resolve_gcp_targets, _sanitize_cli_path
from edge_memory.kuzu_cpg_engine import ORACLES_4, PROTOCOLS_14
from src.sui_audit_workflow.cli import _validate_artifact


def test_init_graphnosis_runs_in_tmp_path_without_type_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mem_dir = tmp_path / "memory"
    mem_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(init_jetson_edge, "MEMORY_DIR", mem_dir)

    graph = init_jetson_edge.init_graphnosis()

    engram_path = mem_dir / "graphnosis.gai"
    assert engram_path.is_file()

    summary = graph.get_summary()
    assert summary["total_nodes"] == len(PROTOCOLS_14) + len(ORACLES_4) + 1
    assert summary["total_assertions"] == 1

    navi_node = graph.nodes["PKG:navi_prime"]
    assert navi_node.package_version
    assert "protocol_id" in navi_node.properties
    assert "tvl_tier" in navi_node.properties

    pyth_node = graph.nodes["ORACLE:pyth"]
    assert "package_id" in pyth_node.properties
    assert "state_object" in pyth_node.properties
    assert "max_staleness_ms" in pyth_node.properties

    assertion = graph.assertions["ASST-RANK1-E1-F2-F1"]
    assert assertion.status == AssertionStatus.CONFIRMED


def test_jetson_daemon_path_traversal_guards(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="traversal"):
        _sanitize_cli_path(tmp_path / ".." / "escape")

    outside = Path(tmp_path.anchor) / "shadow_forbidden_outside_root" / "config"
    with pytest.raises(ValueError, match="outside allowed"):
        _sanitize_cli_path(outside)

    with pytest.raises(ValueError, match="traversal"):
        _resolve_gcp_targets(tmp_path / ".." / "escape")

    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "gcp-targets.json").write_text(
        json.dumps({"project_id": "shadow-511912", "region": "europe-west3"}),
        encoding="utf-8",
    )
    loaded = _resolve_gcp_targets(tmp_path)
    assert loaded["project_id"] == "shadow-511912"


def test_cli_validate_artifact_path_traversal_guards(tmp_path: Path) -> None:
    assert _validate_artifact("run", tmp_path / ".." / "escape.json") == 2

    outside = Path(tmp_path.anchor) / "shadow_forbidden_outside_root" / "run.json"
    assert _validate_artifact("run", outside) == 2

    valid_run = tmp_path / "valid_run.json"
    valid_run.write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "run_id": "RUN-S8707-001",
                "scope": {
                    "program": "shadow-local-test",
                    "repository": "local/shadow",
                    "package_path": "packages/demo",
                    "commit": "a" * 40,
                    "permitted_methods": ["static_tool_review"],
                },
                "execution": {
                    "mode": "local_offline",
                    "network_egress": False,
                    "live_chain_access": False,
                },
                "data_policy": {
                    "cloud_excerpt_mode": "none",
                    "corpus_permissions_reviewed": True,
                    "secrets_in_context": False,
                },
                "approvals": {
                    "scope_verified": True,
                    "data_flow_approved": True,
                    "operator": "dept3-graph-27",
                },
            }
        ),
        encoding="utf-8",
    )
    assert _validate_artifact("run", valid_run) == 0
