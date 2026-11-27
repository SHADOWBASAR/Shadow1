"""Unit and regression tests for `scripts/ops/sync_swarm_and_architecture_memory.py`
Track B: Memory Capsule, Azure Cosmos/Foundry Sync, Swarm Backup, and Wiki Portal.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ops import sync_swarm_and_architecture_memory as sync_mem


def test_build_capsule_structure_and_line_constraint(tmp_path: Path) -> None:
    target_capsule = tmp_path / "test_capsule.json"
    res = sync_mem.build_capsule(output_path=target_capsule, latest_board_seq=334)
    assert res["status"] == "SUCCESS"
    assert target_capsule.exists()

    content = target_capsule.read_text(encoding="utf-8")
    lines = content.splitlines()
    assert len(lines) < 140, f"Capsule has {len(lines)} lines; must be < 140"

    data = json.loads(content)
    assert data["schema_version"] == "2026-11-27"
    assert data["capsule_type"] == "SHADOW_COMPACT_MEMORY_CAPSULE_O1"

    # Core sections
    assert "system_identity" in data
    assert data["system_identity"]["doctrine"] == "Zero-Belobog"
    assert data["system_identity"]["lead_architect"] == "Carbon"

    assert "governance_and_protection" in data
    assert "F-27 / F-28" in data["governance_and_protection"]["swarm_protection_laws"]

    assert "worktrees" in data
    assert "active_desktop" in data["worktrees"]
    assert "main_worktree" in data["worktrees"]
    assert "pkg28c_uebergabe" in data["worktrees"]

    assert "cloud_and_hardware_topology" in data
    cloud = data["cloud_and_hardware_topology"]
    assert cloud["azure_heavy_vm"]["ip"] == "40.90.237.97"
    assert cloud["gcp_control_vm"]["name"] == "shadow-control"
    assert cloud["azure_cosmos_memory"]["account"] == "shadow-memory-cosmos"
    assert cloud["azure_foundry_iq_search"]["service"] == "shadow-memory-search"

    assert "swarm_roster_summary" in data
    assert data["swarm_roster_summary"]["total_roster_members"] == 63
    assert data["swarm_roster_summary"]["latest_board_seq"] == 334

    assert "index_and_navigation_pointers" in data
    assert data["index_and_navigation_pointers"]["master_index_json"] == "docs/00-MASTER-INDEX.json"


def test_live_memory_capsule_in_repo_is_valid() -> None:
    capsule_path = REPO_ROOT / "docs" / "memory" / "SWARM_AND_ARCHITECTURE_CAPSULE.json"
    assert capsule_path.exists(), "SWARM_AND_ARCHITECTURE_CAPSULE.json was not created"
    text = capsule_path.read_text(encoding="utf-8")
    assert len(text.splitlines()) < 140
    data = json.loads(text)
    assert data["schema_version"] == "2026-11-27"
    assert data["governance_and_protection"]["current_gates"]["core_loop_accepted"] is True
    tracks = " ".join(data["swarm_roster_summary"]["active_working_tracks"])
    assert "PHASE0-5-PKG44-53-VERIFIED-PASS" not in tracks
    assert data["swarm_roster_summary"]["latest_board_seq"] > 37
    assert "0c5ec553-" not in data["swarm_roster_summary"]["active_conversation_swarm"]


def test_backup_swarm_execution(tmp_path: Path) -> None:
    dummy_brain = tmp_path / "brain"
    swarm_dir = dummy_brain / ".system_generated" / "swarm"
    swarm_dir.mkdir(parents=True, exist_ok=True)
    (swarm_dir / "board.jsonl").write_text('{"seq": 1, "agent": "coordinator", "text": "init"}\n', encoding="utf-8")
    (swarm_dir / "members.json").write_text('{"coordinator": {"state": "working"}}\n', encoding="utf-8")
    (swarm_dir / "plan.json").write_text('{"steps": []}\n', encoding="utf-8")
    (swarm_dir / "swarm.json").write_text('{"title": "test"}\n', encoding="utf-8")

    out_backup = tmp_path / "backup_out"
    res = sync_mem.backup_swarm(brain_dir=dummy_brain, output_backup_dir=out_backup)
    assert res["status"] == "SUCCESS"
    assert out_backup.exists()

    manifest_file = out_backup / "BACKUP_MANIFEST.json"
    assert manifest_file.exists()
    manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    files = {m["file"] for m in manifest}
    assert "board.jsonl" in files
    assert "members.json" in files
    assert "plan.json" in files
    assert "swarm.json" in files
    assert "git_worktrees.txt" in files
    assert "git_status_porcelain.txt" in files


def test_chunk_markdown_file_and_hash(tmp_path: Path) -> None:
    sample_md = tmp_path / "sample.md"
    sample_md.write_text(
        "# Title 1\n\nParagraph 1 describing system.\n\nParagraph 2 with more details.\n\n"
        "## Subtitle 2\n\nParagraph 3 in section 2.\n",
        encoding="utf-8",
    )
    chunks = sync_mem.chunk_markdown_file(sample_md, "sample.md", "master_section", max_chunk_chars=100)
    assert len(chunks) >= 2
    for c in chunks:
        assert "id" in c
        assert "chunkId" in c
        assert c["project"] == "shadow"
        assert c["artifact_type"] == "master_section"
        assert "contentHash" in c
        assert len(c["contentHash"]) == 64


def test_export_jsonl_chunks_produces_valid_output(tmp_path: Path) -> None:
    out_jsonl = tmp_path / "chunks.jsonl"
    res = sync_mem.export_jsonl_chunks(output_path=out_jsonl)
    assert res["status"] == "SUCCESS"
    assert out_jsonl.exists()
    assert res["chunk_count"] > 0

    lines = [l.strip() for l in out_jsonl.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert len(lines) == res["chunk_count"]

    first = json.loads(lines[0])
    assert first["project"] == "shadow"
    assert first["artifact_type"] in ["master_section", "architecture_plan", "swarm_decision"]
    assert "content" in first
    assert "contentHash" in first


def test_sync_cosmos_and_foundry_iq_dry_run() -> None:
    sample_chunks = [
        {
            "id": "abc12345",
            "chunkId": "test::1",
            "project": "shadow",
            "artifact_type": "master_section",
            "title": "Test Section",
            "source": "test.md",
            "content": "Sample content for testing.",
            "contentHash": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
        }
    ]
    res_cosmos = sync_mem.sync_cosmos(chunks=sample_chunks, dry_run=True)
    assert res_cosmos["status"] == "DRY_RUN_SUCCESS"
    assert res_cosmos["chunks_to_upsert"] == 1
    assert res_cosmos["database"] == "agent-memory"
    assert res_cosmos["container"] == "plan_chunks"

    res_search = sync_mem.sync_foundry_iq(chunks=sample_chunks, dry_run=True)
    assert res_search["status"] == "DRY_RUN_SUCCESS"
    assert res_search["chunks_to_index"] == 1
    assert res_search["index_name"] == "shadow-plan"
    assert res_search["dimensions"] == 1536
    assert res_search["embedding_endpoint"] == "https://shadow1-resource.cognitiveservices.azure.com"


def test_cosmos_four_container_routing_and_ast_pilots(tmp_path: Path) -> None:
    assert sync_mem.FOUNDRY_OPENAI_ENDPOINT == "https://shadow1-resource.cognitiveservices.azure.com"
    chunks = [
        {"id": "1", "chunkId": "c1", "project": "shadow", "artifact_type": "master_section", "title": "t", "source": "s", "content": "x", "contentHash": "h"},
        {"id": "2", "chunkId": "c2", "project": "shadow", "artifact_type": "swarm_decision", "title": "t", "source": "s", "content": "x", "contentHash": "h"},
        {"id": "3", "chunkId": "c3", "project": "shadow", "artifact_type": "progress_ledger", "title": "t", "source": "s", "content": "x", "contentHash": "h"},
        {"id": "4", "chunkId": "c4", "agentId": "dept5-cloud-27", "artifact_type": "worker_session", "title": "t", "source": "s", "content": "x", "contentHash": "h"},
    ]
    res = sync_mem.sync_cosmos(chunks=chunks, dry_run=True)
    assert res["containers_routed"] == {"plan_chunks": 1, "decisions": 1, "progress": 1, "sessions": 1}
    assert res["partition_keys"] == {
        "plan_chunks": "/project",
        "decisions": "/project",
        "progress": "/project",
        "sessions": "/agentId",
    }

    ast_chunks = sync_mem.chunk_worktree_ast_index()
    assert len(ast_chunks) > 0
    assert any(c["artifact_type"] == "research_pilot" for c in ast_chunks)

    large_batch = [
        {"id": str(i), "chunkId": f"b::{i}", "title": "t", "source": "s", "content": "x", "contentHash": "h"}
        for i in range(205)
    ]
    batch_res = sync_mem.sync_foundry_iq(chunks=large_batch, dry_run=True)
    assert batch_res["batches_planned"] == 3
    assert batch_res["dimensions"] == 1536


def test_build_wiki_portal_structure() -> None:
    wiki_path = REPO_ROOT / "docs" / "wiki" / "00-SHADOW-Architecture-and-Swarm-Wiki.md"
    assert wiki_path.exists(), "Wiki portal file was not created"
    text = wiki_path.read_text(encoding="utf-8")

    assert "# 🛡️ Project SHADOW — Architecture, Governance & Swarm Wiki Portal" in text
    assert "https://dev.azure.com/shadowbug/shadow/_wiki" in text
    assert "1. System-Vision, Evolution & Leitgedanke" in text
    assert "2. Die 4-Maps / Atlas & Semantische Kartographie" in text
    assert "3. 5 Wissensklassen & Die EDSS-Erkenntniskette" in text
    assert "4. Mathematische Modelle & Adaptive Entscheidungslogik" in text
    assert "5. 8 Orthogonale Verifikations-Frameworks & Sovereign Movy Core" in text
    assert "6. Multi-Graph & Multi-Store Speicherarchitektur" in text
    assert "7. Cloud- & Hardware-Topologie (4 Tiers)" in text
    assert "8. Schwarm-Governance, Rollen & Schutzgesetze (F-27 / F-28)" in text
    assert "9. Master-Architekturplan Index & Roadmap (PKG-28C .. PKG-36)" in text
    assert "Standard_E8ds_v4" in text
    assert "40.90.237.97" in text
    assert "shadow-memory-cosmos" in text
    assert "shadow-memory-search" in text


def test_cli_execution_all_dry_run() -> None:
    script_path = REPO_ROOT / "scripts" / "ops" / "sync_swarm_and_architecture_memory.py"
    proc = subprocess.run(
        [sys.executable, str(script_path), "--all", "--dry-run"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0
    data = json.loads(proc.stdout)
    assert data["backup_swarm"]["status"] == "SUCCESS"
    assert data["build_capsule"]["status"] == "SUCCESS"
    assert data["export_jsonl_chunks"]["status"] == "SUCCESS"
    assert data["sync_cosmos"]["status"] == "DRY_RUN_SUCCESS"
    assert data["sync_foundry_iq"]["status"] == "DRY_RUN_SUCCESS"
    assert data["build_wiki"]["status"] == "SUCCESS"
