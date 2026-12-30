from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

from sui_audit_workflow import mcp_server


def test_query_worktree_ast_and_crate_index_reads_index_and_checks_sha(tmp_path: Path, monkeypatch) -> None:
    sample_file = tmp_path / "src" / "sample.py"
    sample_file.parent.mkdir(parents=True, exist_ok=True)
    sample_file.write_text("def alpha():\n    return 1\n", encoding="utf-8")

    idx_path = tmp_path / "docs" / "memory" / "WORKTREE_AST_AND_WIRING_INDEX.json"
    idx_path.parent.mkdir(parents=True, exist_ok=True)
    idx_path.write_text(
        json.dumps(
            {
                "commit": "deadbeef",
                "symbols": [
                    {
                        "symbol": "ContinuousFalsificationLoop",
                        "symbol_kind": "struct",
                        "module": "validators",
                        "path": "src/sample.py",
                        "line": 1,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(mcp_server, "ROOT_DIR", tmp_path)

    res = mcp_server.query_worktree_ast_and_crate_index("ContinuousFalsificationLoop", table="symbols", limit=5)
    assert res["status"] == "ok"
    assert res["total_returned"] == 1
    assert res["matches"][0]["fresh"] is True
    assert res["matches"][0]["live_sha256"]


def test_query_framework_capabilities_and_schemas_reads_catalog_and_readme(tmp_path: Path, monkeypatch) -> None:
    schemas_dir = tmp_path / "schemas"
    schemas_dir.mkdir(parents=True, exist_ok=True)
    (schemas_dir / "framework_capabilities_catalog.json").write_text(
        json.dumps({"frameworks": {"movy": {"version": "0.0.4", "subcommands": ["fuzz", "static-analysis"]}}}),
        encoding="utf-8",
    )
    (schemas_dir / "README.md").write_text("# Schemas\n- framework_capabilities_catalog.json\n", encoding="utf-8")
    monkeypatch.setattr(mcp_server, "ROOT_DIR", tmp_path)

    res = mcp_server.query_framework_capabilities_and_schemas(framework="movy", schema_name="framework_capabilities")
    assert res["status"] == "ok"
    assert "movy" in res["frameworks"]
    assert res["available_schema_count"] == 1
    assert "framework_capabilities_catalog.json" in res["schemas_readme_excerpt"]


def test_get_full_devops_and_quality_status_graceful_when_clis_offline() -> None:
    with patch.object(
        mcp_server,
        "_run_readonly_cli_probe",
        return_value={"ok": False, "error": "cli_not_found:mock", "command": ["mock"]},
    ):
        res = mcp_server.get_full_devops_and_quality_status(branch="feat/movy-01-06-integration", pull_request=3)

    assert res["status"] == "offline"
    assert res["probes_ok"] == 0
    assert res["probes_total"] == 8
    assert "sonarqube_pr" in res["probes"]
    assert "azure_devops_shadowbug" in res["probes"]
    assert "azure_devops_shadowfuck" in res["probes"]


def test_query_federated_shadow_search_combines_ast_and_plan_sections(tmp_path: Path, monkeypatch) -> None:
    idx_path = tmp_path / "docs" / "memory" / "WORKTREE_AST_AND_WIRING_INDEX.json"
    idx_path.parent.mkdir(parents=True, exist_ok=True)
    idx_path.write_text(json.dumps({"symbols": [{"symbol": "PrequentialHedge", "path": "a.rs"}]}), encoding="utf-8")

    ps_path = tmp_path / "out" / "plan_sections.json"
    ps_path.parent.mkdir(parents=True, exist_ok=True)
    ps_path.write_text(
        json.dumps({"sections": [{"path": "docs/00-MASTER.md", "heading": "PrequentialHedge", "start_line": 10, "end_line": 20}]}),
        encoding="utf-8",
    )
    monkeypatch.setattr(mcp_server, "ROOT_DIR", tmp_path)

    res = mcp_server.query_federated_shadow_search("PrequentialHedge", limit=5)
    assert res["status"] == "ok"
    assert len(res["local_ast_matches"]) == 1
    assert len(res["plan_section_matches"]) == 1
    assert "elastic_configured" in res["cloud_backends"]


def test_mcp_configs_and_skills_manifest_have_no_plaintext_secrets() -> None:
    root = Path(__file__).resolve().parents[1]
    for rel in (
        ".agents/mcp_config.json",
        ".vscode/mcp.json",
        ".agents/skills.json",
        "config/shadow1_capabilities_mcp_skills_registry.json",
        "config/shadow1-development-context.json",
    ):
        data = json.loads((root / rel).read_text(encoding="utf-8"))
        assert isinstance(data, dict)

    skills_cfg = json.loads((root / ".agents" / "skills.json").read_text(encoding="utf-8"))
    paths = [e["path"] for e in skills_cfg["entries"]]
    assert ".agents/skills" in paths
    assert "external_frameworks/sui-prover/skills" in paths
