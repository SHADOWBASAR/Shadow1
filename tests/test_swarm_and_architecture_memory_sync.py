"""Unit and regression tests for `scripts/ops/sync_swarm_and_architecture_memory.py`
Track B: Memory Capsule, Azure Cosmos/Foundry Sync, Swarm Backup, and Wiki Portal.

Re-anchored 2026-12-28 (PKG159-ERSIN3-SYNC-TESTGATES):
- Current basar.ersin3 topology (shadow-vm1 57.162.26.130 / shadow-vm2 135.222.208.253,
  DevOps org basarersin3, config-derived cloud fabric) instead of pre-migration targets.
- Hard no-write proof for the CLI: `--all --dry-run` must leave a hash/mtime manifest of all
  endangered repository outputs (SSOT files, member capsules, wiki, staging chunks, backups)
  completely untouched and must not create any new artifacts.

Re-anchored 2026-12-29 (PKG162-SSOT-TEST-REANCHOR + PKG162-ERSIN5-SSOT-SYNC):
- DevOps canonical org is basarers/shadow (basarersin3 secondary mirror only); AZURE_DEVOPS_URL
  and the generated capsule/wiki derive that truth from config/azure-targets.json.
- Maintained capsule current topology anchors the basar.ersin5 Dual-VM STAGING pair
  (shadow-vm1 20.7.147.218 / shadow-vm2 20.84.49.17, vmIds ac0cda72/ffd213ef); the old
  ersin3 VMs (57.162.26.130/135.222.208.253) are stopped migration source and may only
  survive in dated historical capsule sections (runbook §6 gates, no release claim).
- Generated capsule/wiki stay config-derived: config/azure-targets.json is a foreign
  single-writer file; its VM assertions stay config-true.

Re-anchored 2026-12-29 (PKG162-ERSIN5-CONFIG-REANCHOR): config/azure-targets.json and
config/environments.json were actively migrated to ersin5 by PKG162-ERSIN5-ACTIVE-CONFIG-SYNC
(shadow-knowledge-engineer, foreign single-writer; coordinator-verified 27/27 RC0). The
config-derived capsule/wiki/cosmos/foundry assertions below now anchor the ersin5 pair
(20.7.147.218/20.84.49.17) and the chd3hcrbvel3u fabric. The generator's bridge_vm1_vm2
is a hardcoded legacy fallback string (source edits out of scope) and stays documented as-is.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ops import sync_swarm_and_architecture_memory as sync_mem


SSOT_FILES = [
    "AGENTS.md",
    "config/azure-targets.json",
    "config/environments.json",
    "config/grafana_cloud_free_scrape.yaml",
    "docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json",
    "docs/coordination.json",
    "docs/progress.json",
    "docs/00-PROGRESS.md",
    "docs/openclaw_queue.json",
    "docs/00-MASTER-INDEX.json",
    "docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json",
]
ENDANGERED_DIRS = [
    "docs/memory/members",
    "artifacts/swarm_backups",
    "artifacts/memory_staging",
]
ENDANGERED_FILES = SSOT_FILES + [
    "docs/memory/SWARM_WORKER_COMPACT_CAPSULES.json",
    "docs/wiki/00-SHADOW-Architecture-and-Swarm-Wiki.md",
    "artifacts/memory_staging/architecture_and_swarm_chunks.jsonl",
]
STALE_TOKENS = [
    "20.55.83.42",
    "20.83.33.78",
    "shadowbug",
    "shadow-memory-cosmos",
    "shadow-memory-search",
]


def _snapshot_repo_outputs() -> dict:
    """Hash + mtime manifest of every endangered repository output (files and dirs)."""
    manifest: dict = {}
    for rel in ENDANGERED_FILES:
        path = REPO_ROOT / rel
        if path.is_file():
            manifest[rel] = (hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)
    for d in ENDANGERED_DIRS:
        base = REPO_ROOT / d
        if base.is_dir():
            for path in sorted(base.rglob("*")):
                if path.is_file():
                    rel = path.relative_to(REPO_ROOT).as_posix()
                    manifest[rel] = (hashlib.sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)
    return manifest


def test_build_capsule_structure_and_line_constraint(tmp_path: Path) -> None:
    target_capsule = tmp_path / "test_capsule.json"
    before = _snapshot_repo_outputs()
    res = sync_mem.build_capsule(output_path=target_capsule, latest_board_seq=334, dry_run=False)
    assert res["status"] == "SUCCESS"
    assert target_capsule.exists()
    assert _snapshot_repo_outputs() == before, "explicit tmp output must not touch repo outputs"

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

    # Current basar.ersin3 topology (config-derived, no pre-migration targets)
    cloud = data["cloud_and_hardware_topology"]
    # PKG162-ERSIN5-CONFIG-REANCHOR: the generated capsule derives from the actively migrated
    # ersin5 config (VM pair 20.7.147.218/20.84.49.17, fabric suffix chd3hcrbvel3u).
    assert "20.7.147.218" in cloud["azure_primary_vm"]
    assert "shadow-vm1" in cloud["azure_primary_vm"]
    assert "20.84.49.17" in cloud["azure_heavy_vm"]
    assert "shadow-vm2" in cloud["azure_heavy_vm"]
    # bridge_vm1_vm2 is a hardcoded legacy generator fallback (old ersin3 pair); making it
    # config-derived is a source change outside this reanchor scope, so it stays documented.
    assert "57.162.26.130" in cloud["bridge_vm1_vm2"] and "135.222.208.253" in cloud["bridge_vm1_vm2"]
    assert cloud["gcp_control_vm"]["name"] == "shadow-control"
    assert "SUSPENDED_HISTORICAL" in cloud["gcp_control_vm"]["status"]
    assert cloud["azure_cosmos_memory"]["account"] == "cosmosshadowhkchd3hcrbvel3u"
    assert cloud["azure_cosmos_memory"]["db"] == "shadow-memory"
    assert cloud["azure_foundry_iq_search"]["service"] == "aisearchshadowhkchd3hcrbvel3u"
    assert cloud["azure_foundry_iq_search"]["index"] == "shadow1-docs-code-iq"
    # PKG162-SSOT-TEST-REANCHOR: basarers/shadow is the canonical DevOps org
    # (basarersin3 is a secondary mirror only); derived from the canonical config.
    assert "dev.azure.com/basarers/shadow" in cloud["azure_devops"]
    assert "dev.azure.com/basarersin3" not in cloud["azure_devops"]
    for token in STALE_TOKENS + ["172.191.172.47", "20.121.136.17"]:
        assert token not in content, f"stale pre-migration token in generated capsule: {token}"

    assert "swarm_roster_summary" in data
    assert data["swarm_roster_summary"]["total_roster_members"] == 63
    assert data["swarm_roster_summary"]["latest_board_seq"] == 334

    assert "index_and_navigation_pointers" in data
    assert data["index_and_navigation_pointers"]["master_index_json"] == "docs/00-MASTER-INDEX.json"


def test_build_capsule_dry_run_writes_nothing(tmp_path: Path) -> None:
    before = _snapshot_repo_outputs()
    repo_capsule = REPO_ROOT / "docs" / "memory" / "SWARM_AND_ARCHITECTURE_CAPSULE.json"
    repo_hash_before = hashlib.sha256(repo_capsule.read_bytes()).hexdigest()

    res_default = sync_mem.build_capsule(latest_board_seq=334)
    assert res_default["status"] == "DRY_RUN_SUCCESS"
    assert res_default["would_write"].endswith("SWARM_AND_ARCHITECTURE_CAPSULE.json")
    assert 0 < res_default["lines"] < 150

    explicit_tmp = tmp_path / "never_written.json"
    res_explicit = sync_mem.build_capsule(output_path=explicit_tmp, latest_board_seq=334, dry_run=True)
    assert res_explicit["status"] == "DRY_RUN_SUCCESS"
    assert not explicit_tmp.exists(), "dry_run=True must not write even an explicit output path"

    assert hashlib.sha256(repo_capsule.read_bytes()).hexdigest() == repo_hash_before
    assert _snapshot_repo_outputs() == before, "dry-run capsule build must not touch any repo output"


def test_live_memory_capsule_in_repo_is_valid() -> None:
    capsule_path = REPO_ROOT / "docs" / "memory" / "SWARM_AND_ARCHITECTURE_CAPSULE.json"
    assert capsule_path.exists(), "maintained repo capsule is missing"
    text = capsule_path.read_text(encoding="utf-8")
    data = json.loads(text)
    assert data["schema_version"] == "2026-11-27"
    assert data["governance_and_protection"]["current_gates"]["core_loop_accepted"] is True
    tracks = " ".join(data["swarm_roster_summary"]["active_working_tracks"])
    assert "PHASE0-5-PKG44-53-VERIFIED-PASS" not in tracks
    assert data["swarm_roster_summary"]["latest_board_seq"] > 37
    assert "0c5ec553-" not in data["swarm_roster_summary"]["active_conversation_swarm"]

    # Current topology anchors in the maintained capsule
    # (PKG162-ERSIN5-SSOT-SYNC 2026-12-29: basar.ersin5 STAGING pair; the old ersin3
    # VMs are stopped migration source and may only survive in dated sections.)
    cloud = data["cloud_and_hardware_topology"]
    assert cloud["azure_primary_vm"]["ip"] == "20.7.147.218"
    assert cloud["azure_primary_vm"]["vm_id"] == "ac0cda72-b870-46dc-b8dc-f4306c36faee"
    assert cloud["azure_heavy_vm"]["ip"] == "20.84.49.17"
    assert cloud["azure_heavy_vm"]["vm_id"] == "ffd213ef-2df1-4871-9e7f-d099ac2e10ba"
    assert "20.7.147.218" in cloud["bridge_vm1_vm2"] and "20.84.49.17" in cloud["bridge_vm1_vm2"]
    ersin5 = data["pkg162_ersin5_ssot_sync_2026_12_29"]
    assert "STAGING" in ersin5["application_state"]
    assert "57.162.26.130" in ersin5["stopped_ersin3_migration_source"]
    assert "stopped" in ersin5["stopped_ersin3_migration_source"]
    assert ersin5["E2"] == 0 and ersin5["E3"] == 0
    assert ersin5["full_loop_accepted"] is False
    v30_1 = cloud["active_topology_v30_1_2026_12_29"]
    assert "20.7.147.218" in v30_1["vm1_primary"] and "20.84.49.17" in v30_1["vm2_secondary"]
    assert data["active_pkg"] == "PKG-165"  # maintained capsule; PKG165-T8 reanchored 2026-12-30 (PKG-162 stays dated history)
    sync_section = data["pkg159_ersin3_worktree_sync_2026_12_28"]
    assert "NO-GO" in sync_section["devops_preflight"]
    assert sync_section["E2"] == 0 and sync_section["E3"] == 0
    assert sync_section["full_loop_accepted"] is False
    # Pre-migration IPs may only survive in dated historical sections, never in the
    # current topology keys or the PKG159 sync section.
    assert "172.191.172.47" not in json.dumps(sync_section)
    assert "20.121.136.17" not in json.dumps(sync_section)
    # PKG162-SSOT-TEST-REANCHOR: the stopped ersin3 VM IPs join the pre-migration guard.
    pre_migration_ips = ("172.191.172.47", "20.121.136.17", "57.162.26.130", "135.222.208.253")
    for key, val in cloud.items():
        blob = json.dumps(val)
        for old_ip in pre_migration_ips:
            if old_ip in blob:
                assert "2026_12_" in key, f"pre-migration IP {old_ip} in non-dated (active) cloud section: {key}"
    assert "172.191.172.47" not in json.dumps(cloud["azure_primary_vm"])
    assert "20.121.136.17" not in json.dumps(cloud["azure_heavy_vm"])
    for old_ip in ("57.162.26.130", "135.222.208.253"):
        assert old_ip not in json.dumps(cloud["azure_primary_vm"])
        assert old_ip not in json.dumps(cloud["azure_heavy_vm"])
        assert old_ip not in cloud["bridge_vm1_vm2"]
    # Stale pre-migration cloud fabric/VM tokens must not appear in any CURRENT
    # (non-dated) cloud section; dated historical snapshots keep their records.
    current_cloud_keys = [
        "azure_primary_vm", "azure_heavy_vm", "bridge_vm1_vm2", "gcp_control_vm",
        "azure_cosmos_memory", "azure_foundry_iq_search", "azure_foundry_resource",
        "azure_devops", "edge_and_lan", "pkg_floor", "active_topology_v30_0_2026_12_28",
    ]
    for key in current_cloud_keys:
        blob = json.dumps(cloud.get(key, {}))
        for token in STALE_TOKENS:
            assert token not in blob, f"stale token {token} in current cloud section: {key}"
    assert "shadowbug" not in text, "old DevOps org must not appear in the maintained capsule"


def test_active_foundry_llm_resource_matches_ssot_and_keeps_reserve_separate() -> None:
    azure = json.loads((REPO_ROOT / "config" / "azure-targets.json").read_text(encoding="utf-8"))
    environments = json.loads((REPO_ROOT / "config" / "environments.json").read_text(encoding="utf-8"))
    azure_fabric = azure["memory_and_ai_fabric"]
    primary_fabric = environments["planes"]["PRODUCTION_AZURE_PRIMARY"]["memory_and_ai_fabric"]

    assert primary_fabric["foundry_llm_resource"] == azure_fabric["foundry_llm_resource"]
    assert primary_fabric["foundry_llm_resource"] == "basarersin2-0756-resource"
    assert primary_fabric["foundry_llm_resource"] != "shado222"
    assert "shado222" in azure_fabric["foundry_llm_reserve_ersin3"]


def test_backup_swarm_execution(tmp_path: Path) -> None:
    dummy_brain = tmp_path / "brain"
    swarm_dir = dummy_brain / ".system_generated" / "swarm"
    swarm_dir.mkdir(parents=True, exist_ok=True)
    (swarm_dir / "board.jsonl").write_text('{"seq": 1, "agent": "coordinator", "text": "init"}\n', encoding="utf-8")
    (swarm_dir / "members.json").write_text('{"coordinator": {"state": "working"}}\n', encoding="utf-8")
    (swarm_dir / "plan.json").write_text('{"steps": []}\n', encoding="utf-8")
    (swarm_dir / "swarm.json").write_text('{"title": "test"}\n', encoding="utf-8")

    out_backup = tmp_path / "backup_out"
    res = sync_mem.backup_swarm(brain_dir=dummy_brain, output_backup_dir=out_backup, dry_run=False)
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


def test_backup_swarm_dry_run_writes_nothing(tmp_path: Path) -> None:
    dummy_brain = tmp_path / "brain"
    swarm_dir = dummy_brain / ".system_generated" / "swarm"
    swarm_dir.mkdir(parents=True, exist_ok=True)
    (swarm_dir / "board.jsonl").write_text('{"seq": 1, "agent": "coordinator", "text": "init"}\n', encoding="utf-8")

    before = _snapshot_repo_outputs()
    out_dir = tmp_path / "never_created_backup"
    res = sync_mem.backup_swarm(brain_dir=dummy_brain, output_backup_dir=out_dir, dry_run=True)
    assert res["status"] == "DRY_RUN_SUCCESS"
    # PKG161-CODERABBIT-TRIAGE (dry-run scope): the planned list mirrors the
    # REAL backup scope -- the present swarm files plus the git fingerprint
    # artifacts and the manifest, not just the swarm files.
    assert res["planned_files"] == [
        "board.jsonl",
        "git_worktrees.txt",
        "git_recent_45_commits.txt",
        "git_status_porcelain.txt",
        "working_tree_dirty.patch",
        "BACKUP_MANIFEST.json",
    ]
    assert not out_dir.exists(), "dry_run=True must not create the backup directory"
    assert _snapshot_repo_outputs() == before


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
    res = sync_mem.export_jsonl_chunks(output_path=out_jsonl, dry_run=False)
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


def test_export_jsonl_chunks_dry_run_writes_nothing(tmp_path: Path) -> None:
    before = _snapshot_repo_outputs()
    out_jsonl = tmp_path / "never_written.jsonl"
    res = sync_mem.export_jsonl_chunks(output_path=out_jsonl, dry_run=True)
    assert res["status"] == "DRY_RUN_SUCCESS"
    assert res["chunk_count"] > 0
    assert not out_jsonl.exists(), "dry_run=True must not write even an explicit output path"
    assert _snapshot_repo_outputs() == before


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
    assert res_cosmos["database"] == sync_mem.COSMOS_DATABASE == "shadow-memory"
    assert res_cosmos["container"] == "plan_chunks"
    assert res_cosmos["cosmos_endpoint"] == "https://cosmosshadowhkchd3hcrbvel3u.documents.azure.com:443/"

    res_search = sync_mem.sync_foundry_iq(chunks=sample_chunks, dry_run=True)
    assert res_search["status"] == "DRY_RUN_SUCCESS"
    assert res_search["chunks_to_index"] == 1
    assert res_search["index_name"] == sync_mem.SEARCH_INDEX == "shadow1-docs-code-iq"
    assert res_search["dimensions"] == 1536
    assert res_search["embedding_endpoint"] == (
        "https://foundryshadowhkchd3hcrbvel3u.cognitiveservices.azure.com/"
    )


def test_cosmos_four_container_routing_and_ast_pilots(tmp_path: Path) -> None:
    assert sync_mem.FOUNDRY_OPENAI_ENDPOINT == "https://foundryshadowhkchd3hcrbvel3u.cognitiveservices.azure.com/"
    # PKG162-SSOT-TEST-REANCHOR: canonical ADO org is basarers/shadow (basarersin3 = mirror).
    assert sync_mem.AZURE_DEVOPS_URL == "https://dev.azure.com/basarers/shadow"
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


def test_build_wiki_portal_structure(tmp_path: Path) -> None:
    wiki_path = tmp_path / "wiki.md"
    before = _snapshot_repo_outputs()
    res = sync_mem.build_wiki(output_path=wiki_path, dry_run=False)
    assert res["status"] == "SUCCESS"
    assert wiki_path.exists()
    assert _snapshot_repo_outputs() == before, "explicit tmp output must not touch repo outputs"
    text = wiki_path.read_text(encoding="utf-8")

    assert "# \U0001f6e1\ufe0f Project SHADOW \u2014 Architecture, Governance & Swarm Wiki Portal" in text
    # PKG162-SSOT-TEST-REANCHOR: canonical ADO org is basarers/shadow (basarersin3 = mirror).
    assert "https://dev.azure.com/basarers/shadow/_wiki" in text
    assert "1. System-Vision, Evolution & Leitgedanke" in text
    assert "2. Die 4-Maps / Atlas & Semantische Kartographie" in text
    assert "3. 5 Wissensklassen & Die EDSS-Erkenntniskette" in text
    assert "4. Mathematische Modelle & Adaptive Entscheidungslogik" in text
    assert "5. 8 Orthogonale Verifikations-Frameworks & Sovereign Movy Core" in text
    assert "6. Multi-Graph & Multi-Store Speicherarchitektur" in text
    assert "7. Cloud- & Hardware-Topologie (4 Tiers)" in text
    assert "8. Schwarm-Governance, Rollen & Schutzgesetze (F-27 / F-28)" in text
    assert "9. Master-Architekturplan Index & Roadmap (PKG-28C .. PKG-36)" in text
    # Current basar.ersin3 topology instead of pre-migration targets
    assert "20.7.147.218" in text
    assert "20.84.49.17" in text
    assert "shadow-vm1" in text and "shadow-vm2" in text
    assert "Standard_E8bds_v6" in text and "Standard_E8nds_v6" in text
    assert "cosmosshadowhkchd3hcrbvel3u" in text
    assert "aisearchshadowhkchd3hcrbvel3u" in text
    assert "foundryshadowhkchd3hcrbvel3u" in text
    for token in STALE_TOKENS + ["Standard_E8ds_v4", "swedencentral", "172.191.172.47", "20.121.136.17"]:
        assert token not in text, f"stale pre-migration token in generated wiki: {token}"


def test_build_wiki_dry_run_writes_nothing(tmp_path: Path) -> None:
    before = _snapshot_repo_outputs()
    repo_wiki = REPO_ROOT / "docs" / "wiki" / "00-SHADOW-Architecture-and-Swarm-Wiki.md"
    repo_wiki_hash = hashlib.sha256(repo_wiki.read_bytes()).hexdigest() if repo_wiki.exists() else None

    res = sync_mem.build_wiki()
    assert res["status"] == "DRY_RUN_SUCCESS"
    assert res["would_write"].endswith("00-SHADOW-Architecture-and-Swarm-Wiki.md")
    assert res["lines"] > 100 and res["bytes"] > 10_000

    explicit_tmp = tmp_path / "never_written_wiki.md"
    res_explicit = sync_mem.build_wiki(output_path=explicit_tmp, dry_run=True)
    assert res_explicit["status"] == "DRY_RUN_SUCCESS"
    assert not explicit_tmp.exists(), "dry_run=True must not write even an explicit output path"

    if repo_wiki_hash is not None:
        assert hashlib.sha256(repo_wiki.read_bytes()).hexdigest() == repo_wiki_hash
    assert _snapshot_repo_outputs() == before, "dry-run wiki build must not touch any repo output"


def test_cli_execution_all_dry_run_zero_repo_writes() -> None:
    """The CLI `--all --dry-run` must exit 0, report DRY_RUN_SUCCESS everywhere and
    leave a full hash/mtime manifest of endangered repository outputs untouched."""
    script_path = REPO_ROOT / "scripts" / "ops" / "sync_swarm_and_architecture_memory.py"
    before = _snapshot_repo_outputs()
    proc = subprocess.run(
        [sys.executable, str(script_path), "--all", "--dry-run"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=180,
        cwd=str(REPO_ROOT),
    )
    assert proc.returncode == 0, f"CLI failed: {proc.stderr[-2000:]}"
    data = json.loads(proc.stdout)
    for key in (
        "backup_swarm",
        "compact_workers",
        "build_capsule",
        "export_jsonl_chunks",
        "sync_cosmos",
        "sync_foundry_iq",
        "build_wiki",
    ):
        assert key in data, f"missing CLI result: {key}"
        assert data[key]["status"] == "DRY_RUN_SUCCESS", f"{key} not dry-run safe: {data[key].get('status')}"

    after = _snapshot_repo_outputs()
    changed = [k for k in before if k in after and before[k] != after[k]]
    added = [k for k in after if k not in before]
    removed = [k for k in before if k not in after]
    assert not changed, f"CLI --all --dry-run modified repo outputs: {changed}"
    assert not added, f"CLI --all --dry-run created new artifacts: {added}"
    assert not removed, f"CLI --all --dry-run removed artifacts: {removed}"
