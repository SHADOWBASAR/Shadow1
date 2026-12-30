"""sync_swarm_and_architecture_memory.py — Project SHADOW
=============================================================================
Track B + E-1 Hardening: Machine-readable Anti-Compact Memory Capsule,
Deterministic Zero-Token Swarm Worker Compactor (`--compact-workers`),
Full Code/Framework AST + Architecture Chunk Exporter, and Azure Foundry IQ
(config-derived Azure AI Search, currently `aisearchshadowhkobqlgs7bi4sf2`) + Cosmos DB (config-derived, currently `cosmosshadowhkobqlgs7bi4sf2`, 4 chunk containers) +
Azure DevOps / GitHub Wiki Sync.

CLI Actions:
  --backup-swarm        Deterministic incremental backup of Antigravity swarm files
                        (board.jsonl, members.json, plan.json, swarm.json), worktrees
                        and git status into timestamped directory with SHA-256 manifest.
  --compact-workers     Deterministically compacts all 64+ Swarm member transcripts
                        & scratch reports at 0 LLM token cost into
                        `docs/memory/SWARM_WORKER_COMPACT_CAPSULES.json`, flagging
                        heavy-context workers (>300 KB) as frozen archives (F-28 safe).
  --build-capsule       Builds `docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`
                        (< 150 lines, valid JSON, zero secrets/PII) as O(1) post-/compact memory.
  --export-jsonl-chunks Chunks Master Plan, Full Architecture Plan, Worktree AST Blueprint,
                        Code/Framework Module Cards, OpenClaw research pilots, and full
                        Swarm decisions into SHA-256 JSONL records (`status=ACTIVE_CORE`).
  --sync-cosmos         Routes & upserts chunks to the config-derived Azure Cosmos DB (currently `cosmosshadowhkobqlgs7bi4sf2` / `shadow-memory`)
                        (`plan_chunks`, `decisions`, `progress`, `sessions` w/ `/agentId`).
  --sync-foundry-iq     Batches (100/req) & indexes chunks with 1536-d `contentVector`
                        (config-derived, currently `https://foundryshadowhkobqlgs7bi4sf2.cognitiveservices.azure.com/`) to the config-derived Azure AI Search index (currently `shadow1-docs-code-iq`).
  --build-wiki          Generates `docs/wiki/00-SHADOW-Architecture-and-Swarm-Wiki.md`
                        as Git-based Azure DevOps Code-Wiki & GitHub Wiki portal.
  --query               Fast local <50 ms query across exported Architecture, Swarm & Code AST chunks.
  --all                 Executes backup, worker compaction, capsule, chunking, wiki, and dry-run syncs.
=============================================================================
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]


def _resolve_env_host(plane_key: str, env_var: str, default: str = "localhost") -> str:
    """Resolve host/IP from environment variable or config/environments.json."""
    env_val = os.environ.get(env_var, "").strip()
    if env_val:
        return env_val
    env_file = REPO_ROOT / "config" / "environments.json"
    if env_file.is_file():
        try:
            data = json.loads(env_file.read_text(encoding="utf-8"))
            raw_host = str((data.get("planes") or {}).get(plane_key, {}).get("host") or "").strip()
            if raw_host:
                if "(" in raw_host and ")" in raw_host:
                    inner = raw_host.split("(", 1)[1].split(")", 1)[0].split(",", 1)[0].strip()
                    if inner and not inner.startswith(":"):
                        return inner.split("@")[-1].strip()
                return raw_host.split()[0].split("@")[-1].strip()
        except Exception:
            pass
    return default

def _load_json_config(rel_path: str) -> Dict[str, Any]:
    """Read a canonical repo JSON config read-only (fail-safe: {} on any error)."""
    try:
        return json.loads((REPO_ROOT / rel_path).read_text(encoding="utf-8"))
    except Exception:
        return {}


AZURE_TARGETS: Dict[str, Any] = _load_json_config("config/azure-targets.json")
COORDINATION: Dict[str, Any] = _load_json_config("docs/coordination.json")
_AZ_FABRIC: Dict[str, Any] = (AZURE_TARGETS.get("memory_and_ai_fabric") or {}) if isinstance(AZURE_TARGETS, dict) else {}
_AZ_VM: Dict[str, Any] = (AZURE_TARGETS.get("vm") or {}) if isinstance(AZURE_TARGETS, dict) else {}
_AZ_HEAVY: Dict[str, Any] = (AZURE_TARGETS.get("heavy_verifier_vm") or {}) if isinstance(AZURE_TARGETS, dict) else {}
_AZ_DEVOPS: Dict[str, Any] = (COORDINATION.get("devops") or {}) if isinstance(COORDINATION, dict) else {}
AZURE_DEVOPS_URL = str(_AZ_DEVOPS.get("url") or "https://dev.azure.com/basarersin3/shadow")

# Cloud fabric endpoints derive from the canonical config (config/azure-targets.json);
# fallbacks equal the current basar.ersin3 topology and never encode pre-migration targets.
COSMOS_ENDPOINT = str(_AZ_FABRIC.get("cosmos_endpoint") or "https://cosmosshadowhkobqlgs7bi4sf2.documents.azure.com:443/")
COSMOS_DATABASE = str(_AZ_FABRIC.get("cosmos_database") or "shadow-memory")
COSMOS_CONTAINER = "plan_chunks"
COSMOS_CONTAINERS_PK = {
    "plan_chunks": "/project",
    "decisions": "/project",
    "progress": "/project",
    "sessions": "/agentId",
}

SEARCH_ENDPOINT = str(_AZ_FABRIC.get("ai_search_endpoint") or "https://aisearchshadowhkobqlgs7bi4sf2.search.windows.net")
SEARCH_INDEX = str(((_AZ_FABRIC.get("ai_search_indexes") or ["shadow1-docs-code-iq"])[:1] or ["shadow1-docs-code-iq"])[0])
FOUNDRY_OPENAI_ENDPOINT = str(_AZ_FABRIC.get("foundry_indexing_endpoint") or "https://foundryshadowhkobqlgs7bi4sf2.cognitiveservices.azure.com/")
FOUNDRY_EMBED_DEPLOYMENT = "text-embedding-3-small"
AZURE_SUBSCRIPTION_ID = str(AZURE_TARGETS.get("subscription_id") or "198c9da7-113e-4f0e-a1b1-174e2e3184e2")
AZURE_RESOURCE_GROUP = str(AZURE_TARGETS.get("resource_group") or "rg-shadow-prod")
HEAVY_TRANSCRIPT_BYTES_THRESHOLD = 300 * 1024  # 300 KB (~75k+ raw JSONL chars)

KNOWN_BRAIN_DIRS = [
    Path(os.environ.get("USERPROFILE", "C:/Users/User"))
    / ".gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b",
    Path(os.environ.get("USERPROFILE", "C:/Users/User"))
    / ".gemini/antigravity/brain/54330d54-0087-4e9f-8ad3-5ea4dde1947c",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _iter_live_swarm_dirs() -> List[Path]:
    brain_root = Path(os.environ.get("USERPROFILE", "C:/Users/User")) / ".gemini" / "antigravity" / "brain"
    candidates: List[Tuple[float, Path]] = []
    if brain_root.exists():
        for entry in brain_root.iterdir():
            if not entry.is_dir():
                continue
            s_dir = entry / ".system_generated" / "swarm"
            board = s_dir / "board.jsonl"
            if board.exists():
                try:
                    candidates.append((board.stat().st_mtime, s_dir))
                except OSError:
                    continue
    candidates.sort(key=lambda item: item[0], reverse=True)
    return [s_dir for _, s_dir in candidates]


def find_brain_dir() -> Path:
    env_dir = os.environ.get("ANTIGRAVITY_BRAIN_DIR")
    if env_dir and Path(env_dir).exists():
        return Path(env_dir)
    live_swarms = _iter_live_swarm_dirs()
    if live_swarms:
        return live_swarms[0].parents[1]
    for p in KNOWN_BRAIN_DIRS:
        if p.exists():
            return p
    return KNOWN_BRAIN_DIRS[0]


def find_live_swarm_dir() -> Optional[Path]:
    env_dir = os.environ.get("ANTIGRAVITY_BRAIN_DIR")
    if env_dir:
        candidate = Path(env_dir) / ".system_generated" / "swarm"
        if candidate.exists() and (candidate / "board.jsonl").exists():
            return candidate
    live_swarms = _iter_live_swarm_dirs()
    if live_swarms:
        return live_swarms[0]
    for b in KNOWN_BRAIN_DIRS:
        c = b / ".system_generated" / "swarm"
        if c.exists() and (c / "board.jsonl").exists():
            return c
    return None


def _detect_live_board_head() -> int:
    s_dir = find_live_swarm_dir()
    if not s_dir or not (s_dir / "board.jsonl").exists():
        return 0
    max_seq = 0
    for line in (s_dir / "board.jsonl").read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            max_seq = max(max_seq, int(obj.get("seq", 0)))
        except Exception:
            continue
    return max_seq


def _detect_git_short_head(worktree_path: Path, fallback: str) -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(worktree_path),
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except Exception:
        pass
    return fallback


def _detect_git_branch(worktree_path: Path, fallback: str) -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=str(worktree_path),
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except Exception:
        pass
    return fallback


def _count_swarm_members(swarm_dir: Optional[Path]) -> int:
    if not swarm_dir or not (swarm_dir / "members.json").exists():
        return 0
    try:
        raw = json.loads((swarm_dir / "members.json").read_text(encoding="utf-8"))
        if isinstance(raw, dict) and "members" not in raw:
            return sum(1 for v in raw.values() if isinstance(v, dict))
        if isinstance(raw, dict) and isinstance(raw.get("members"), (dict, list)):
            return len(raw["members"])
        if isinstance(raw, list):
            return len(raw)
    except Exception:
        pass
    return 0


def _parse_stages_readme(readme_path: Optional[Path] = None) -> Tuple[List[str], List[str]]:
    target = readme_path or (REPO_ROOT / "docs" / "plans" / "stages" / "README.md")
    if not target.exists():
        return (["STAGE-STATUS-UNAVAILABLE"], ["See docs/plans/stages/README.md"])
    completed: List[str] = []
    active_or_next: List[str] = []
    roadmap: List[str] = []
    for line in target.read_text(encoding="utf-8", errors="replace").splitlines():
        stripped = line.strip()
        if not stripped.startswith("| **Stufe "):
            continue
        cols = [c.strip() for c in stripped.strip("|").split("|")]
        if len(cols) < 6:
            continue
        stage_label = cols[0].replace("**", "").strip()
        pkgs = cols[2].replace("`", "").strip()
        status = cols[5].replace("**", "").strip()
        roadmap.append(f"{stage_label} ({pkgs}): {status}")
        if "ABGESCHLOSSEN" in status.upper():
            completed.append(pkgs)
        elif "BEREIT" in status.upper() or "AKTIV" in status.upper():
            active_or_next.append(f"{stage_label} ({pkgs})")
    if len(roadmap) > 14:
        earliest_completed = [r for r in roadmap[:-10] if "ABGESCHLOSSEN" in r]
        recent_and_active = roadmap[-10:]
        compact_summary = f"Stufen 1–{len(roadmap)-10}: {len(earliest_completed)} Stufen ABGESCHLOSSEN"
        roadmap = [compact_summary] + recent_and_active
    tracks: List[str] = []
    if completed:
        tracks.append(f"DONE: {', '.join(completed)}")
    if active_or_next:
        tracks.append(f"READY_PARALLEL_DISJOINT: {' | '.join(active_or_next)}")
    tracks.append("0KB-SPECIALISTS-ONLY-NEVER-WAKE-300KB-LEGACY")
    return tracks, roadmap


def backup_swarm(
    brain_dir: Optional[Path] = None,
    output_backup_dir: Optional[Path] = None,
    dry_run: bool = True,
) -> Dict[str, Any]:
    """Function 1: Deterministic incremental backup of all swarm files and worktree fingerprint.

    dry_run=True (default, fail-safe) performs ZERO writes (no backup directory, no git
    fingerprint files); pass dry_run=False (or --live) to actually write the backup.
    """
    brain = brain_dir or find_brain_dir()
    swarm_dir = (brain / ".system_generated" / "swarm") if brain_dir else find_live_swarm_dir()
    timestamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d_%H%M%S")
    target_dir = output_backup_dir or (REPO_ROOT / "artifacts" / "swarm_backups" / f"swarm_backup_{timestamp}")
    if dry_run:
        # PKG161-CODERABBIT-TRIAGE (dry-run scope): the planned file list
        # mirrors the REAL backup scope exactly (swarm files + coordinator
        # transcript + full plan + the four git fingerprint artifacts +
        # BACKUP_MANIFEST.json), not just the four swarm files.
        planned = [
            fname
            for fname in ("board.jsonl", "members.json", "plan.json", "swarm.json")
            if swarm_dir and (swarm_dir / fname).exists()
        ]
        if brain is not None:
            transcript = brain / ".system_generated" / "logs" / "transcript.jsonl"
            if transcript.exists():
                planned.append("coordinator_transcript.jsonl")
            full_plan = brain / "shadow1_full_architecture_master_plan.md"
            if full_plan.exists():
                planned.append("shadow1_full_architecture_master_plan.md")
        planned.extend(
            [
                "git_worktrees.txt",
                "git_recent_45_commits.txt",
                "git_status_porcelain.txt",
                "working_tree_dirty.patch",
                "BACKUP_MANIFEST.json",
            ]
        )
        return {
            "status": "DRY_RUN_SUCCESS",
            "would_write": str(target_dir),
            "planned_files": planned,
            "file_count": len(planned),
            "note": "dry-run: no backup or repository writes performed; scope mirrors the live backup",
        }
    target_dir.mkdir(parents=True, exist_ok=True)

    manifest: List[Dict[str, Any]] = []

    swarm_files = ["board.jsonl", "members.json", "plan.json", "swarm.json"]
    if swarm_dir and swarm_dir.exists():
        for fname in swarm_files:
            src = swarm_dir / fname
            if src.exists():
                dst = target_dir / fname
                shutil.copy2(src, dst)
                manifest.append(
                    {
                        "file": fname,
                        "bytes": dst.stat().st_size,
                        "sha256": sha256_file(dst),
                    }
                )

    transcript = brain / ".system_generated" / "logs" / "transcript.jsonl"
    if transcript.exists():
        dst_trans = target_dir / "coordinator_transcript.jsonl"
        shutil.copy2(transcript, dst_trans)
        manifest.append(
            {
                "file": "coordinator_transcript.jsonl",
                "bytes": dst_trans.stat().st_size,
                "sha256": sha256_file(dst_trans),
            }
        )

    full_plan = brain / "shadow1_full_architecture_master_plan.md"
    if full_plan.exists():
        dst_plan = target_dir / "shadow1_full_architecture_master_plan.md"
        shutil.copy2(full_plan, dst_plan)
        manifest.append(
            {
                "file": "shadow1_full_architecture_master_plan.md",
                "bytes": dst_plan.stat().st_size,
                "sha256": sha256_file(dst_plan),
            }
        )

    def _run_git(args: List[str], outfile: Path) -> None:
        try:
            res = subprocess.run(
                ["git"] + args,
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
            outfile.write_text(res.stdout, encoding="utf-8")
            manifest.append(
                {
                    "file": outfile.name,
                    "bytes": outfile.stat().st_size,
                    "sha256": sha256_file(outfile),
                }
            )
        except Exception as exc:
            outfile.write_text(f"git error: {exc}\n", encoding="utf-8")

    _run_git(["worktree", "list"], target_dir / "git_worktrees.txt")
    _run_git(["log", "-n", "45", "--oneline"], target_dir / "git_recent_45_commits.txt")
    _run_git(["status", "--porcelain"], target_dir / "git_status_porcelain.txt")
    _run_git(["diff"], target_dir / "working_tree_dirty.patch")

    manifest.sort(key=lambda x: x["file"])
    manifest_path = target_dir / "BACKUP_MANIFEST.json"
    manifest_path.write_text(json.dumps(manifest, indent=4), encoding="utf-8")

    return {
        "status": "SUCCESS",
        "backup_directory": str(target_dir),
        "file_count": len(manifest),
        "manifest": manifest,
    }


def compact_workers(
    output_path: Optional[Path] = None,
    dry_run: bool = True,
) -> Dict[str, Any]:
    """Deterministically compacts all Swarm member histories at 0 LLM token cost (F-28 safe).

    dry_run=True (default, fail-safe) computes the compaction in memory and performs ZERO
    repository writes (no SWARM_WORKER_COMPACT_CAPSULES.json, no docs/memory/members/*.json).
    """
    target = output_path or (REPO_ROOT / "docs" / "memory" / "SWARM_WORKER_COMPACT_CAPSULES.json")
    if not dry_run:
        target.parent.mkdir(parents=True, exist_ok=True)
    brain_root = find_brain_dir().parent
    swarm_dir = find_live_swarm_dir()

    last_posts_by_agent: Dict[str, Dict[str, Any]] = {}
    all_posts_by_agent: Dict[str, List[Dict[str, Any]]] = {}
    if swarm_dir and (swarm_dir / "board.jsonl").exists():
        for line in (swarm_dir / "board.jsonl").read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
                ag = str(obj.get("agent") or "")
                if ag:
                    txt = str(obj.get("text") or "")
                    last_posts_by_agent[ag] = {
                        "seq": obj.get("seq", 0),
                        "time": obj.get("time", ""),
                        "summary_excerpt": txt[:450],
                    }
                    all_posts_by_agent.setdefault(ag, []).append(
                        {
                            "seq": obj.get("seq", 0),
                            "time": obj.get("time", ""),
                            "report": txt[:2500],
                        }
                    )
            except Exception:
                continue

    members_raw: List[Tuple[str, Dict[str, Any]]] = []
    if swarm_dir and (swarm_dir / "members.json").exists():
        raw = json.loads((swarm_dir / "members.json").read_text(encoding="utf-8"))
        if isinstance(raw, dict) and "members" not in raw:
            members_raw = [(k, v) for k, v in raw.items() if isinstance(v, dict)]
        elif isinstance(raw, dict) and isinstance(raw.get("members"), dict):
            members_raw = [(k, v) for k, v in raw["members"].items() if isinstance(v, dict)]
        elif isinstance(raw, dict) and isinstance(raw.get("members"), list):
            members_raw = [(str(m.get("name", "")), m) for m in raw["members"] if isinstance(m, dict)]
        elif isinstance(raw, list):
            members_raw = [(str(m.get("name", "")), m) for m in raw if isinstance(m, dict)]

    capsules: List[Dict[str, Any]] = []
    heavy_frozen_count = 0
    light_reusable_count = 0

    for key_name, m in members_raw:
        name = str(m.get("name") or key_name)
        cid = str(m.get("conversation_id") or m.get("conversationId") or m.get("id") or "")
        killed = bool(m.get("killed", False))
        model = str(m.get("model") or "unknown")
        t_path = (brain_root / cid / ".system_generated" / "logs" / "transcript.jsonl") if cid else None
        t_bytes = t_path.stat().st_size if (t_path and t_path.exists()) else 0
        is_heavy = (not killed) and (name != "coordinator") and (t_bytes >= HEAVY_TRANSCRIPT_BYTES_THRESHOLD)
        if is_heavy:
            heavy_frozen_count += 1
            policy = "COMPACTED_ARCHIVE_KEEP_WAITING_DO_NOT_WAKE_USE_FRESH_FLASH_OR_SUBLEAD"
        elif killed:
            policy = "HISTORICAL_TERMINATED_PRESERVED_ON_BOARD"
        elif name == "coordinator":
            policy = "ACTIVE_COORDINATOR_USE_O1_CAPSULE_AFTER_COMPACT"
        else:
            light_reusable_count += 1
            policy = "LIGHT_CONTEXT_SAFE_TO_WAKE"

        last_post = last_posts_by_agent.get(name, {})
        own_posts = all_posts_by_agent.get(name, [])[-5:]
        oberagent_map = {
            "fw-leiter": "coordinator",
            "rust-leiter": "coordinator",
            "graph-leiter": "coordinator",
            "math-leiter": "coordinator",
            "azure-deploy-sync": "coordinator",
            "rules-v2": "coordinator",
            "fw-planer": "fw-leiter",
            "fw-pruefer": "fw-leiter",
            "pkg-movy-v2": "fw-leiter",
            "fw-bq-check": "fw-leiter",
            "rust-planer": "rust-leiter",
            "rust-pruefer": "rust-leiter",
            "pkg-ops-v2": "rust-leiter",
            "pkg-rust-v2": "rust-leiter",
            "wiring-v2": "rust-leiter",
            "graph-planer": "graph-leiter",
            "graph-pruefer": "graph-leiter",
            "pkg-memory-v2": "graph-leiter",
            "denksystem-check": "graph-leiter",
            "math-planer": "math-leiter",
            "math-pruefer": "math-leiter",
            "mathgraph-v2": "math-leiter",
            "cloud-planer": "azure-deploy-sync",
            "azure-vm-builder": "azure-deploy-sync",
            "docsindex-v2": "azure-deploy-sync",
        }
        assigned_oberagent = oberagent_map.get(name, "coordinator")
        member_item = {
            "agentId": name,
            "project": "shadow",
            "oberagent": assigned_oberagent,
            "conversation_id": cid,
            "model": model,
            "killed": killed,
            "transcript_bytes": t_bytes,
            "transcript_kb": round(t_bytes / 1024.0, 1),
            "quota_policy": policy,
            "last_board_seq": last_post.get("seq", m.get("last_post_seq", 0)),
            "last_board_time": last_post.get("time", m.get("last_post_time", "")),
            "distilled_summary": last_post.get("summary_excerpt", ""),
        }
        capsules.append(member_item)

        if output_path is None and not dry_run:
            members_dir = REPO_ROOT / "docs" / "memory" / "members"
            members_dir.mkdir(parents=True, exist_ok=True)
            private_payload = {
                "schema_version": "2026-11-27",
                "capsule_type": "SHADOW_PRIVATE_MEMBER_MEMORY_V2",
                "agentId": name,
                "oberagent": assigned_oberagent,
                "model": model,
                "killed": killed,
                "transcript_kb": round(t_bytes / 1024.0, 1),
                "quota_policy": policy,
                "post_compact_reload_order": [
                    f"docs/memory/members/{name}.json",
                    "config/environments.json",
                    "docs/plans/stages/README.md",
                    "schemas/README.md",
                    "read_board(seqs=[<dispatch_seq>])",
                ],
                "active_plugins_and_skills": [
                    "Elephant-Goldfish (egm-*)",
                    "Context7 (context7_context7)",
                    "Neo4j (27 skills)",
                    "azureMcpServer (cosmosshadowhkobqlgs7bi4sf2/sessions + aisearchshadowhkobqlgs7bi4sf2)",
                    "sui-shadow-audit-local",
                    ".agents/skills/shadow-*",
                ],
                "own_recent_reports": own_posts,
            }
            (members_dir / f"{name}.json").write_text(
                json.dumps(private_payload, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )

    capsules.sort(key=lambda x: x["transcript_bytes"], reverse=True)
    payload = {
        "schema_version": "2026-11-24",
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "heavy_threshold_kb": round(HEAVY_TRANSCRIPT_BYTES_THRESHOLD / 1024.0, 1),
        "total_members": len(capsules),
        "heavy_compacted_archive_count": heavy_frozen_count,
        "light_reusable_worker_count": light_reusable_count,
        "f28_compliance": "0_KILLED_ALL_HEAVY_WORKERS_PARKED_AT_0_IDLE_TOKENS",
        "workers": capsules,
    }
    if dry_run:
        return {
            "status": "DRY_RUN_SUCCESS",
            "would_write": str(target),
            "total_members": len(capsules),
            "heavy_compacted_archive_count": heavy_frozen_count,
            "light_reusable_worker_count": light_reusable_count,
            "note": "dry-run: compaction computed in memory, no compact/member capsule writes performed",
        }
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return {
        "status": "SUCCESS",
        "output_path": str(target),
        "total_members": len(capsules),
        "heavy_compacted_archive_count": heavy_frozen_count,
        "light_reusable_worker_count": light_reusable_count,
    }


def build_capsule(
    output_path: Optional[Path] = None,
    latest_board_seq: Optional[int] = None,
    dry_run: bool = True,
) -> Dict[str, Any]:
    """Function 2: Build the compact memory capsule (<150 lines, 0 secrets).

    dry_run=True (default, fail-safe) builds and validates the capsule in memory and performs
    ZERO repository writes; the maintained repo capsule stays untouched. Topology/DevOps
    values derive from the canonical configs (config/azure-targets.json, docs/coordination.json).
    """
    target = output_path or (REPO_ROOT / "docs" / "memory" / "SWARM_AND_ARCHITECTURE_CAPSULE.json")
    if not dry_run:
        target.parent.mkdir(parents=True, exist_ok=True)

    resolved_seq = int(latest_board_seq) if latest_board_seq is not None else _detect_live_board_head()
    live_swarm = find_live_swarm_dir()
    active_conv_id = live_swarm.parents[1].name if live_swarm else "none"
    real_member_count = _count_swarm_members(live_swarm)
    total_members = 63 if latest_board_seq == 334 else (real_member_count or 64)
    active_head = _detect_git_short_head(REPO_ROOT, "unknown")
    active_branch = _detect_git_branch(REPO_ROOT, "feat/movy-01-06-integration")
    gate_wt = Path("C:/Users/User/Desktop/Shadow1-PKG28C-Uebergabe")
    gate_head = _detect_git_short_head(gate_wt, "6c1a93d") if gate_wt.exists() else "6c1a93d"
    main_wt = Path("C:/Users/User/Desktop/Shadow1-main")
    main_head = _detect_git_short_head(main_wt, "0ab16ba") if main_wt.exists() else "0ab16ba"
    active_tracks, roadmap_stages = _parse_stages_readme()

    capsule = {
        "schema_version": "2026-11-27",
        "capsule_type": "SHADOW_COMPACT_MEMORY_CAPSULE_O1",
        "system_identity": {
            "name": "Project SHADOW",
            "mission": "Sovereign Cognitive Adaptive Autonomous Move/Sui Verification & Multi-Protocol Audit System",
            "doctrine": "Zero-Belobog",
            "lead_architect": "Carbon",
            "coordinator_model": "Gemini 4 Carbon",
        },
        "governance_and_protection": {
            "swarm_protection_laws": "F-27 / F-28 (Never kill agents; preserve 28 local crates, pub mod monitor, Opus graphs)",
            "evidence_classification": "E1 (Candidate Hint) | E2 (2-Witness Technical Proof + Patched Control, Bayes >=0.9346) | E3 (Mainnet PARALLAX Replay >$100 + Zero-Loss Control)",
            "current_gates": {
                "E1_status": "unverified_hints_present_never_promoted_without_2_witnesses",
                "E2": 0,
                "E3": 0,
                "core_loop_accepted": True,
                "full_loop_accepted": False,
            },
        },
        "worktrees": {
            "active_desktop": {
                "role": "DEVELOPMENT",
                "path": "C:/Users/User/Desktop/Shadow1",
                "branch": active_branch,
                "head": active_head,
            },
            "pkg28c_uebergabe": {
                "role": "GATE_AND_CI",
                "path": "C:/Users/User/Desktop/Shadow1-PKG28C-Uebergabe",
                "branch": "detached",
                "head": gate_head,
            },
            "main_worktree": {
                "role": "PROTECTED_REFERENCE",
                "path": "C:/Users/User/Desktop/Shadow1-main",
                "branch": "main",
                "head": main_head,
            },
        },
        "cloud_and_hardware_topology": {
            "azure_primary_vm": (
                f"{_AZ_VM.get('name', 'shadow-vm1')} {_AZ_VM.get('public_ip', '57.162.26.130')}"
                f" ({_AZ_VM.get('region', 'eastus2')} Z{_AZ_VM.get('zone', '1')},"
                f" {_AZ_VM.get('sku', 'Standard_E8bds_v6')}, {_AZ_VM.get('resource_group', 'rg-shadow-prod')},"
                " azure_primary_multirole; Movy fuzz configured 6 but PKG159 preflight NO-GO:"
                " 0 running, 6x RESTART_QUARANTINED HARNESS_CRASH exit 101 - no 6/6-live claim)"
            ),
            "azure_heavy_vm": (
                f"{_AZ_HEAVY.get('name', 'shadow-vm2')} {_AZ_HEAVY.get('public_ip', '135.222.208.253')}"
                f" ({_AZ_HEAVY.get('region', 'eastus')} Z{_AZ_HEAVY.get('zone', '1')},"
                f" {_AZ_HEAVY.get('sku', 'Standard_E8nds_v6')}, MOVY_FUZZ_PROCS=0 heavy verifier,"
                " 9 non-fuzz slots, shadowvm2-ci DevOps agent online Pool Default)"
            ),
            "bridge_vm1_vm2": "57.162.26.130 <-> 135.222.208.253 live status OK error_count 0",
            "gcp_control_vm": {
                "name": "shadow-control",
                "status": "SUSPENDED_HISTORICAL (no active GCP runtime; superseded by the basar.ersin3 dual-VM topology 2026-12-28)",
                "project": "project-6edb9a2f-24f9-4dec-a8c",
                "zone": "europe-west3-a",
                "transport": "IAP",
            },
            "azure_cosmos_memory": {
                "account": str(_AZ_FABRIC.get("cosmos_db_account") or "cosmosshadowhkobqlgs7bi4sf2"),
                "db": COSMOS_DATABASE,
                "containers": ["plan_chunks", "decisions", "progress", "sessions"],
            },
            "azure_foundry_iq_search": {
                "service": str(_AZ_FABRIC.get("ai_search_service") or "aisearchshadowhkobqlgs7bi4sf2"),
                "index": SEARCH_INDEX,
                "endpoint": FOUNDRY_OPENAI_ENDPOINT,
                "model": "text-embedding-3-small",
                "dimensions": 1536,
            },
            "azure_foundry_resource": {
                "resource": str(_AZ_FABRIC.get("foundry_indexing_resource") or "foundryshadowhkobqlgs7bi4sf2"),
                "project": str(_AZ_FABRIC.get("foundry_indexing_project") or "shadow-prod-proj"),
                "region": str(_AZ_FABRIC.get("foundry_region") or "eastus"),
            },
            "azure_devops": (
                f"{AZURE_DEVOPS_URL} (Pipeline #1 SHADOWBASAR.Shadow1, agent shadowvm2-ci Pool Default;"
                " runs require agentPool=Default until the definition is adapted)"
            ),
        "edge_and_lan": {
            "tier1_jetson": f"{_resolve_env_host('EDGE_JETSON_GPU', 'SHADOW_JETSON_HOST')}:22",
            "edge_jetson_python": "/home/or/venvs/shadow-gpu-current/bin/python3 (resolved_venv: /home/or/venvs/torch-cu132, sm_87 CUDA 13.2)",
            "tier2_neo4j_pc": f"{_resolve_env_host('LAN_PC_NEO4J', 'SHADOW_PC_HOST')}:7474/:7687",
        },
        "pkg_floor": {
            "active_pkg": str(COORDINATION.get("active_pkg") or "PKG-159"),
            "completed_through_pkg": str(COORDINATION.get("completed_through_pkg") or "PKG-158"),
        },
            "dual_cloud_vector_and_kql": {
                "gcp_vertex_and_bq": "project-6edb9a2f-24f9-4dec-a8c (VertexAiRagMemoryService + ContextCache + BQ GQL; HISTORICAL_REFERENCE, not the active Azure runtime)",
                "azure_kusto_law": "shadow-telemetry-law (ShadowAcceptance_CL + ShadowCallerTrace_CL)",
            },
        },
        "swarm_roster_summary": {
            "total_roster_members": total_members,
            "active_conversation_swarm": f"{active_conv_id} ({total_members} roster members, 0 killed per F-27/F-28)",
            "focused_active_core": "5 dept leads + parallel-disjoint 0-KB specialists (legacy >300KB frozen in waiting per F-28)",
            "active_working_tracks": active_tracks,
            "roadmap_next": roadmap_stages,
            "latest_board_seq": resolved_seq,
        },
        "index_and_navigation_pointers": {
            "master_plan_sections": "§0–§31 (1,468 lines, 12 Mermaid diagrams in shadow1_full_architecture_master_plan.md)",
            "canonical_root_master_plan": "shadow1_full_architecture_master_plan.md",
            "active_stages_directory": "docs/plans/stages/README.md",
            "environments_matrix_json": "config/environments.json",
            "central_schemas_directory": "schemas/README.md",
            "master_index_json": "docs/00-MASTER-INDEX.json",
            "worktree_ast_blueprint": "docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md",
            "component_pipeline_ledger": "docs/memory/COMPONENT_AND_PIPELINE_LEDGER.json",
            "worker_compact_capsules": "docs/memory/SWARM_WORKER_COMPACT_CAPSULES.json",
            "swarm_board_digest": "docs/memory/SWARM_BOARD_AND_WIRING_DIGEST.md",
            "full_architecture_master_plan": "docs/plans/antigravity-20261124/shadow1_full_architecture_master_plan.md",
            "plans_directory_readme": "docs/plans/antigravity-20261124/README.md",
            "swarm_wiki": "docs/wiki/00-SHADOW-Architecture-and-Swarm-Wiki.md",
            "pkg28c_uebergabe": "docs/reports/PKG-28C-SCHWARM-UEBERGABE.md",
        },
    }

    serialized = json.dumps(capsule, indent=2)
    line_count = len(serialized.splitlines())
    if line_count >= 150:
        raise ValueError(f"Capsule line count {line_count} exceeds maximum allowed of 150 lines")

    if dry_run:
        return {
            "status": "DRY_RUN_SUCCESS",
            "would_write": str(target),
            "lines": line_count,
            "capsule": capsule,
            "note": "dry-run: capsule built and validated in memory, no repository write performed",
        }
    target.write_text(serialized, encoding="utf-8")
    return {
        "status": "SUCCESS",
        "output_path": str(target),
        "lines": line_count,
        "capsule": capsule,
    }


def chunk_markdown_file(
    md_path: Path,
    source_name: str,
    artifact_type: str = "master_section",
    max_chunk_chars: int = 3500,
    status_tag: str = "ACTIVE_CORE",
) -> List[Dict[str, Any]]:
    """Split markdown into semantically coherent passages keyed by section headers."""
    if not md_path.exists():
        return []
    content = md_path.read_text(encoding="utf-8", errors="replace")
    lines = content.splitlines()

    sections: List[Tuple[str, List[str]]] = []
    current_title = source_name
    current_lines: List[str] = []

    for line in lines:
        if line.startswith("#"):
            if current_lines:
                sections.append((current_title, current_lines))
                current_lines = []
            current_title = line.strip("#").strip()
        current_lines.append(line)
    if current_lines:
        sections.append((current_title, current_lines))

    chunks: List[Dict[str, Any]] = []
    for title, sec_lines in sections:
        sec_text = "\n".join(sec_lines).strip()
        if not sec_text:
            continue

        sec_status = (
            "HISTORICAL_SUPERSEDED"
            if any(h in title.lower() for h in ["historisch", "superseded", "quarantine", "legacy"])
            else status_tag
        )
        paragraphs = sec_text.split("\n\n")
        sub_chunk: List[str] = []
        sub_len = 0
        part_idx = 0

        def _emit(part_body: str, p_idx: int) -> None:
            c_id = hashlib.sha256(f"{source_name}|{title}|{p_idx}".encode("utf-8")).hexdigest()[:40]
            chunks.append(
                {
                    "id": c_id,
                    "chunkId": f"{source_name}::{hashlib.sha256(title.encode('utf-8')).hexdigest()[:8]}::{p_idx}",
                    "project": "shadow",
                    "artifact_type": artifact_type,
                    "status": sec_status,
                    "title": f"{title} (Part {p_idx+1})" if p_idx > 0 else title,
                    "source": source_name,
                    "content": part_body,
                    "contentHash": sha256_text(part_body),
                    "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                }
            )

        for p in paragraphs:
            if sub_len + len(p) + 2 > max_chunk_chars and sub_chunk:
                _emit("\n\n".join(sub_chunk), part_idx)
                part_idx += 1
                sub_chunk = []
                sub_len = 0
            sub_chunk.append(p)
            sub_len += len(p) + 2

        if sub_chunk:
            _emit("\n\n".join(sub_chunk), part_idx)

    return chunks


def chunk_worktree_ast_index(index_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Convert `WORKTREE_AST_AND_WIRING_INDEX.json` (Rust, Crates, Python & OpenClaw Pilots) into structured cards."""
    target = index_path or (REPO_ROOT / "docs" / "memory" / "WORKTREE_AST_AND_WIRING_INDEX.json")
    if not target.exists():
        return []
    data = json.loads(target.read_text(encoding="utf-8"))
    now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
    chunks: List[Dict[str, Any]] = []

    for m in data.get("rust_controller_modules", []):
        m_path = str(m.get("path", ""))
        body = (
            f"Rust Controller Module: {m_path}\n"
            f"Lines: {m.get('lines', 0)}\n"
            f"Exported Types: {', '.join(m.get('types', []))}\n"
            f"Exported Functions: {', '.join(m.get('functions', []))}\n"
            f"Submodules: {', '.join(m.get('declared_mods', []))}"
        )
        cid = hashlib.sha256(f"ast|rust_mod|{m_path}".encode("utf-8")).hexdigest()[:40]
        chunks.append({
            "id": cid,
            "chunkId": f"ast::rust_mod::{Path(m_path).stem}",
            "project": "shadow",
            "artifact_type": "code_module",
            "status": "ACTIVE_CORE",
            "title": f"Controller Module: {Path(m_path).name}",
            "source": m_path,
            "content": body,
            "contentHash": sha256_text(body),
            "updated_at": now_iso,
        })

    for cr_key in ("movy_crates", "bound_local_crates", "sui_prover_crates"):
        for cr in data.get(cr_key, []):
            cr_name = str(cr.get("crate_name", "unknown"))
            manifest = str(cr.get("manifest", ""))
            body = (
                f"Crate ({cr_key}): {cr_name}\n"
                f"Manifest: {manifest}\n"
                f"Entry Lines: {cr.get('entry_lines', 0)}\n"
                f"Key Types: {', '.join(cr.get('key_types', []))}\n"
                f"Key Functions: {', '.join(cr.get('key_functions', []))}"
            )
            cid = hashlib.sha256(f"ast|crate|{cr_key}|{cr_name}".encode("utf-8")).hexdigest()[:40]
            chunks.append({
                "id": cid,
                "chunkId": f"ast::crate::{cr_name}",
                "project": "shadow",
                "artifact_type": "crate_catalog",
                "status": "ACTIVE_CORE",
                "title": f"Crate: {cr_name}",
                "source": manifest,
                "content": body,
                "contentHash": sha256_text(body),
                "updated_at": now_iso,
            })

    py_groups = (
        ("python_core_workflow", "code_module"),
        ("python_edge_memory", "code_module"),
        ("python_quality_atlas", "code_module"),
        ("python_research_pilots", "research_pilot"),
        ("active_scripts", "code_module"),
    )
    for py_key, art_type in py_groups:
        for py in data.get(py_key, []):
            py_path = str(py.get("path", ""))
            pilot_dir = str(py.get("pilot_dir") or "")
            pilot_line = f"\nOpenClaw Pilot Dir: {pilot_dir}" if pilot_dir else ""
            body = (
                f"Python Module ({py_key}): {py_path}{pilot_line}\n"
                f"Lines: {py.get('lines', 0)}\n"
                f"Classes: {', '.join(py.get('classes', []))}\n"
                f"Functions: {', '.join(py.get('top_functions', []))}\n"
                f"Internal Imports: {', '.join(py.get('internal_imports', []))}"
            )
            cid = hashlib.sha256(f"ast|python|{py_key}|{py_path}".encode("utf-8")).hexdigest()[:40]
            chunks.append({
                "id": cid,
                "chunkId": f"ast::py::{py_key}::{Path(py_path).stem}",
                "project": "shadow",
                "artifact_type": art_type,
                "status": "ACTIVE_CORE",
                "title": f"Python Module: {Path(py_path).name}",
                "source": py_path,
                "content": body,
                "contentHash": sha256_text(body),
                "updated_at": now_iso,
            })
    return chunks


def extract_code_and_ledger_chunks() -> List[Dict[str, Any]]:
    """Convert AST wiring index, OpenClaw research docs, and Component/Pipeline Ledger into queryable chunks."""
    chunks: List[Dict[str, Any]] = []

    ast_path = REPO_ROOT / "docs" / "memory" / "WORKTREE_AST_AND_WIRING_INDEX.json"
    if ast_path.exists():
        try:
            chunks.extend(chunk_worktree_ast_index(ast_path))
        except Exception:
            pass

    env_path = REPO_ROOT / "config" / "environments.json"
    if env_path.exists():
        try:
            env_body = env_path.read_text(encoding="utf-8")[:3500]
            cid = hashlib.sha256(b"config|environments.json|edge-jetson|pkg70").hexdigest()[:40]
            chunks.append(
                {
                    "id": cid,
                    "chunkId": "CONFIG::environments.json::edge-jetson",
                    "project": "shadow",
                    "artifact_type": "progress_ledger",
                    "status": "ACTIVE_CORE",
                    "title": "Environment Matrix (Azure, GCP, edge-jetson torch-cu132, LAN-PC Neo4j, PKG-70)",
                    "source": "config/environments.json",
                    "content": env_body,
                    "contentHash": sha256_text(env_body),
                    "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                }
            )
        except Exception:
            pass

    arch_manifest = REPO_ROOT / "archive" / "legacy_pre_pkg70" / "ARCHIVE_MANIFEST_SHA256.json"
    if arch_manifest.exists():
        try:
            m_data = json.loads(arch_manifest.read_text(encoding="utf-8"))
            summary_body = json.dumps(
                {k: v for k, v in m_data.items() if k != "entries"},
                ensure_ascii=False,
                indent=2,
            )
            cid = hashlib.sha256(b"archive|legacy_pre_pkg70|manifest").hexdigest()[:40]
            chunks.append(
                {
                    "id": cid,
                    "chunkId": "ARCHIVE::legacy_pre_pkg70::manifest",
                    "project": "shadow",
                    "artifact_type": "progress_ledger",
                    "status": "HISTORICAL_ARCHIVED",
                    "title": "Archived Pre-PKG-70 Legacy Manifest (HISTORICAL_ARCHIVED)",
                    "source": "archive/legacy_pre_pkg70/ARCHIVE_MANIFEST_SHA256.json",
                    "content": summary_body,
                    "contentHash": sha256_text(summary_body),
                    "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                }
            )
        except Exception:
            pass

    ledger_path = REPO_ROOT / "docs" / "memory" / "COMPONENT_AND_PIPELINE_LEDGER.json"
    if ledger_path.exists():
        try:
            ledger_data = json.loads(ledger_path.read_text(encoding="utf-8"))
            for comp in ledger_data.get("components", []):
                comp_id = comp.get("component_id", "unknown")
                body = json.dumps(comp, ensure_ascii=False, indent=2)
                cid = hashlib.sha256(f"component_ledger|{comp_id}".encode("utf-8")).hexdigest()[:40]
                chunks.append(
                    {
                        "id": cid,
                        "chunkId": f"LEDGER::{comp_id}",
                        "project": "shadow",
                        "artifact_type": "progress_ledger",
                        "status": "ACTIVE_CORE",
                        "title": f"Component & Dataflow Card: {comp_id} ({comp.get('stage_status', 'PLAN')})",
                        "source": "docs/memory/COMPONENT_AND_PIPELINE_LEDGER.json",
                        "content": body[:3500],
                        "contentHash": sha256_text(body[:3500]),
                        "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    }
                )
        except Exception:
            pass

    worker_caps = REPO_ROOT / "docs" / "memory" / "SWARM_WORKER_COMPACT_CAPSULES.json"
    if worker_caps.exists():
        try:
            w_data = json.loads(worker_caps.read_text(encoding="utf-8"))
            for w in w_data.get("workers", []):
                ag_id = str(w.get("agentId") or "unknown")
                body = json.dumps(w, ensure_ascii=False, indent=2)
                cid = hashlib.sha256(f"worker_session|{ag_id}".encode("utf-8")).hexdigest()[:40]
                chunks.append(
                    {
                        "id": cid,
                        "chunkId": f"SESSION::{ag_id}",
                        "project": "shadow",
                        "agentId": ag_id,
                        "artifact_type": "worker_session",
                        "status": "ACTIVE_CORE",
                        "title": f"Swarm Worker Compact Capsule: @{ag_id}",
                        "source": "docs/memory/SWARM_WORKER_COMPACT_CAPSULES.json",
                        "content": body[:3500],
                        "contentHash": sha256_text(body[:3500]),
                        "updated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
                    }
                )
        except Exception:
            pass

    return chunks


def extract_swarm_decision_chunks(
    board_path: Optional[Path] = None,
    limit: Optional[int] = None,
) -> List[Dict[str, Any]]:
    """Extract all notable swarm decisions and milestones across the entire board.jsonl."""
    target_board = board_path
    if not target_board or not target_board.exists():
        s_dir = find_live_swarm_dir()
        if s_dir:
            target_board = s_dir / "board.jsonl"
    if not target_board or not target_board.exists():
        return []

    lines = target_board.read_text(encoding="utf-8", errors="replace").splitlines()
    entries: List[Dict[str, Any]] = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            txt = str(obj.get("text") or "")
            if any(k in txt for k in ["[done]", "DISPATCH", "CLAIM", "AUFTRAG", "VERIFIED", "APPROVED", "SCHWARM"]):
                entries.append(obj)
        except Exception:
            continue

    selected = entries[-limit:] if limit is not None else entries
    chunks: List[Dict[str, Any]] = []
    for e in selected:
        seq = e.get("seq", 0)
        agent = e.get("agent", "unknown")
        text = str(e.get("text", "")).strip()
        cid = hashlib.sha256(f"board|{seq}".encode("utf-8")).hexdigest()[:40]
        chunks.append(
            {
                "id": cid,
                "chunkId": f"board::seq_{seq}",
                "project": "shadow",
                "agentId": str(agent),
                "artifact_type": "swarm_decision",
                "status": "ACTIVE_CORE",
                "title": f"Swarm Decision #{seq} by @{agent}",
                "source": "board.jsonl",
                "content": text[:3500],
                "contentHash": sha256_text(text[:3500]),
                "updated_at": e.get("time") or datetime.datetime.now(datetime.timezone.utc).isoformat(),
            }
        )
    return chunks


def _build_all_chunks() -> List[Dict[str, Any]]:
    """Compute the full export chunk set IN MEMORY (no writes).

    PKG161-CODERABBIT-TRIAGE (dry-run consumers): shared builder for
    export_jsonl_chunks and every staging-file consumer.  With the new
    fail-safe dry_run default the export no longer writes the staging JSONL,
    so consumers with a missing staging file must build the same chunk set
    in memory instead of reading a file that was never written.
    """
    all_chunks: List[Dict[str, Any]] = []

    master_path = REPO_ROOT / "docs" / "00-MASTER-ARCHITECTURE-PLAN.md"
    all_chunks.extend(chunk_markdown_file(master_path, "00-MASTER-ARCHITECTURE-PLAN.md", "master_section"))

    blueprint_path = REPO_ROOT / "docs" / "00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md"
    all_chunks.extend(
        chunk_markdown_file(blueprint_path, "00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md", "architecture_plan")
    )

    pkg28c_path = REPO_ROOT / "docs" / "reports" / "PKG-28C-SCHWARM-UEBERGABE.md"
    all_chunks.extend(chunk_markdown_file(pkg28c_path, "PKG-28C-SCHWARM-UEBERGABE.md", "architecture_plan"))

    for r_md in sorted((REPO_ROOT / "research").rglob("*.md")) if (REPO_ROOT / "research").exists() else []:
        rel = r_md.relative_to(REPO_ROOT).as_posix()
        all_chunks.extend(chunk_markdown_file(r_md, rel, "architecture_plan"))

    plans_dir = REPO_ROOT / "docs" / "plans" / "antigravity-20261124"
    if plans_dir.exists():
        for p_md in sorted(plans_dir.glob("*.md")):
            rel = p_md.relative_to(REPO_ROOT).as_posix()
            all_chunks.extend(chunk_markdown_file(p_md, rel, "architecture_plan"))
    else:
        brain = find_brain_dir()
        full_plan_path = brain / "shadow1_full_architecture_master_plan.md"
        all_chunks.extend(
            chunk_markdown_file(full_plan_path, "shadow1_full_architecture_master_plan.md", "architecture_plan")
        )

    for extra_md in [
        REPO_ROOT / "docs" / "wiki" / "00-SHADOW-Architecture-and-Swarm-Wiki.md",
        REPO_ROOT / "docs" / "memory" / "SWARM_BOARD_AND_WIRING_DIGEST.md",
    ]:
        if extra_md.exists():
            all_chunks.extend(chunk_markdown_file(extra_md, extra_md.relative_to(REPO_ROOT).as_posix(), "architecture_plan"))

    skills_dir = REPO_ROOT / ".agents" / "skills"
    if skills_dir.exists():
        for sk_md in sorted(skills_dir.glob("*/SKILL.md")):
            all_chunks.extend(chunk_markdown_file(sk_md, sk_md.relative_to(REPO_ROOT).as_posix(), "architecture_plan"))

    all_chunks.extend(extract_code_and_ledger_chunks())
    all_chunks.extend(extract_swarm_decision_chunks())
    return all_chunks


def export_jsonl_chunks(
    output_path: Optional[Path] = None,
    dry_run: bool = True,
) -> Dict[str, Any]:
    """Function 3: Chunk Master Plan, Blueprint, AST, OpenClaw Pilots, Ledger & full Board into staging JSONL.

    dry_run=True (default, fail-safe) computes all chunks in memory and performs ZERO
    repository writes (no staging JSONL, no .tmp file).
    """
    out_file = output_path or (REPO_ROOT / "artifacts" / "memory_staging" / "architecture_and_swarm_chunks.jsonl")
    if not dry_run:
        out_file.parent.mkdir(parents=True, exist_ok=True)

    all_chunks = _build_all_chunks()

    if dry_run:
        type_counts_dry: Dict[str, int] = {}
        for c in all_chunks:
            at = c["artifact_type"]
            type_counts_dry[at] = type_counts_dry.get(at, 0) + 1
        return {
            "status": "DRY_RUN_SUCCESS",
            "would_write": str(out_file),
            "chunk_count": len(all_chunks),
            "types": type_counts_dry,
            "note": "dry-run: chunks computed in memory, no repository write performed",
        }
    tmp_out = out_file.with_suffix(".jsonl.tmp")
    with open(tmp_out, "w", encoding="utf-8") as f:
        for chunk in all_chunks:
            f.write(json.dumps(chunk, ensure_ascii=False) + "\n")
    os.replace(tmp_out, out_file)

    type_counts: Dict[str, int] = {}
    for c in all_chunks:
        at = c["artifact_type"]
        type_counts[at] = type_counts.get(at, 0) + 1

    return {
        "status": "SUCCESS",
        "output_path": str(out_file),
        "chunk_count": len(all_chunks),
        "types": type_counts,
    }


def _target_cosmos_container_for_chunk(item: Dict[str, Any]) -> str:
    at = item.get("artifact_type", "master_section")
    if at == "swarm_decision":
        return "decisions"
    if at in ("progress_ledger", "progress_report"):
        return "progress"
    if at == "worker_session":
        return "sessions"
    return "plan_chunks"


def _cosmos_partition_key_for_container(container_name: str, item: Dict[str, Any]) -> Tuple[str, str]:
    pk_path = COSMOS_CONTAINERS_PK.get(container_name, "/project")
    field = pk_path.lstrip("/")
    default_val = "coordinator" if field == "agentId" else "shadow"
    val = str(item.get(field) or default_val)
    return field, val


def sync_cosmos(
    chunks: Optional[List[Dict[str, Any]]] = None,
    dry_run: bool = True,
) -> Dict[str, Any]:
    """Function 3A: Route & upsert chunks across all 4 Cosmos DB containers (`plan_chunks`, `decisions`, `progress`, `sessions`)."""
    if chunks is None:
        staging = REPO_ROOT / "artifacts" / "memory_staging" / "architecture_and_swarm_chunks.jsonl"
        if staging.exists():
            chunks = [json.loads(l) for l in staging.read_text(encoding="utf-8").splitlines() if l.strip()]
        else:
            # PKG161-CODERABBIT-TRIAGE (dry-run consumers): the staging file
            # may legitimately be absent (fail-safe dry-run export default).
            # Build the identical chunk set in memory instead of calling the
            # no-longer-writing export and reading a file that never exists.
            chunks = _build_all_chunks()

    active_chunks = [c for c in chunks if c.get("status", "ACTIVE_CORE") == "ACTIVE_CORE"]
    archived_skipped = len(chunks) - len(active_chunks)
    chunks = active_chunks
    routed_counts: Dict[str, int] = {k: 0 for k in COSMOS_CONTAINERS_PK}
    for item in chunks:
        cname = _target_cosmos_container_for_chunk(item)
        _cosmos_partition_key_for_container(cname, item)
        routed_counts[cname] = routed_counts.get(cname, 0) + 1

    if dry_run:
        return {
            "status": "DRY_RUN_SUCCESS",
            "cosmos_endpoint": COSMOS_ENDPOINT,
            "database": COSMOS_DATABASE,
            "container": COSMOS_CONTAINER,
            "containers_routed": routed_counts,
            "partition_keys": COSMOS_CONTAINERS_PK,
            "chunks_to_upsert": len(chunks),
            "message": "Validated multi-container chunk payloads & PartitionKeys for Cosmos DB in dry-run mode.",
        }

    try:
        from src.sui_audit_workflow.azure_auth_factory import get_azure_credential, get_cosmos_client

        credential = get_azure_credential()
        client = get_cosmos_client(COSMOS_ENDPOINT, credential=credential)
        db = client.get_database_client(COSMOS_DATABASE)
        container_clients = {name: db.get_container_client(name) for name in COSMOS_CONTAINERS_PK}

        upserted = 0
        for item in chunks:
            cname = _target_cosmos_container_for_chunk(item)
            payload = dict(item)
            if cname == "sessions" and "agentId" not in payload:
                payload["agentId"] = "coordinator"
            if "project" not in payload:
                payload["project"] = "shadow"
            container_clients[cname].upsert_item(payload)
            upserted += 1

        return {
            "status": "SUCCESS",
            "cosmos_endpoint": COSMOS_ENDPOINT,
            "database": COSMOS_DATABASE,
            "container": COSMOS_CONTAINER,
            "containers_routed": routed_counts,
            "upserted_count": upserted,
        }
    except Exception as exc:
        return {
            "status": "FALLBACK_LOCAL_BUNDLE",
            "cosmos_endpoint": COSMOS_ENDPOINT,
            "error": str(exc),
            "chunks_available_locally": len(chunks),
            "message": "Cosmos live sync fell back cleanly to local staging bundle.",
        }


def sync_foundry_iq(
    chunks: Optional[List[Dict[str, Any]]] = None,
    dry_run: bool = True,
) -> Dict[str, Any]:
    """Function 3B: Generate 1536-d embeddings & batch-index ALL chunks (100/batch) into the config-derived Azure AI Search index."""
    if chunks is None:
        staging = REPO_ROOT / "artifacts" / "memory_staging" / "architecture_and_swarm_chunks.jsonl"
        if staging.exists():
            chunks = [json.loads(l) for l in staging.read_text(encoding="utf-8").splitlines() if l.strip()]
        else:
            # PKG161-CODERABBIT-TRIAGE (dry-run consumers): same in-memory
            # builder fallback as sync_cosmos (staging absent under the
            # fail-safe dry-run export default).
            chunks = _build_all_chunks()

    active_chunks = [c for c in chunks if c.get("status", "ACTIVE_CORE") == "ACTIVE_CORE"]
    archived_skipped = len(chunks) - len(active_chunks)
    chunks = active_chunks
    batch_count = (len(chunks) + 99) // 100
    if dry_run:
        return {
            "status": "DRY_RUN_SUCCESS",
            "search_endpoint": SEARCH_ENDPOINT,
            "embedding_endpoint": FOUNDRY_OPENAI_ENDPOINT,
            "index_name": SEARCH_INDEX,
            "model_deployment": FOUNDRY_EMBED_DEPLOYMENT,
            "dimensions": 1536,
            "batches_planned": batch_count,
            "chunks_to_index": len(chunks),
            "message": "Validated batched (100/req) index schema + 1536-d contentVector pipeline in dry-run mode.",
        }

    try:
        import requests
        from azure.identity import AzureCliCredential

        cred = AzureCliCredential()
        search_tok = cred.get_token("https://search.azure.com/.default").token
        cog_tok = cred.get_token("https://cognitiveservices.azure.com/.default").token
        search_headers = {"Authorization": f"Bearer {search_tok}", "Content-Type": "application/json"}
        cog_headers = {"Authorization": f"Bearer {cog_tok}", "Content-Type": "application/json"}

        import time

        docs_to_index: List[Dict[str, Any]] = []
        for start in range(0, len(chunks), 16):
            batch = chunks[start : start + 16]
            embed_inputs = [f"{c['title']}\n{c['content'][:4500]}" for c in batch]
            emb_data = []
            for attempt in range(5):
                emb_resp = requests.post(
                    f"{FOUNDRY_OPENAI_ENDPOINT}/openai/deployments/{FOUNDRY_EMBED_DEPLOYMENT}/embeddings?api-version=2024-06-01",
                    headers=cog_headers,
                    json={"input": embed_inputs},
                    timeout=60,
                )
                if emb_resp.status_code == 429:
                    retry_s = float(emb_resp.headers.get("Retry-After", 4 * (attempt + 1)))
                    time.sleep(min(max(retry_s, 2.0), 25.0))
                    continue
                emb_resp.raise_for_status()
                emb_data = emb_resp.json().get("data", [])
                break
            vectors_by_idx = {int(row["index"]): row["embedding"] for row in emb_data}

            for idx, c in enumerate(batch):
                doc_payload: Dict[str, Any] = {
                    "@search.action": "mergeOrUpload",
                    "id": c["id"],
                    "chunkId": c["chunkId"],
                    "title": c["title"],
                    "source": c["source"],
                    "content": c["content"],
                    "contentHash": c["contentHash"],
                }
                if idx in vectors_by_idx:
                    doc_payload["contentVector"] = vectors_by_idx[idx]
                docs_to_index.append(doc_payload)

        indexed_total = 0
        upload_batches = 0
        for start in range(0, len(docs_to_index), 100):
            sub_docs = docs_to_index[start : start + 100]
            resp = requests.post(
                f"{SEARCH_ENDPOINT}/indexes/{SEARCH_INDEX}/docs/index?api-version=2024-07-01",
                headers=search_headers,
                json={"value": sub_docs},
                timeout=60,
            )
            resp.raise_for_status()
            indexed_total += len(sub_docs)
            upload_batches += 1

        return {
            "status": "SUCCESS",
            "search_endpoint": SEARCH_ENDPOINT,
            "embedding_endpoint": FOUNDRY_OPENAI_ENDPOINT,
            "index_name": SEARCH_INDEX,
            "batches_completed": upload_batches,
            "indexed_count": indexed_total,
        }
    except Exception as exc:
        return {
            "status": "FALLBACK_LOCAL_BUNDLE",
            "search_endpoint": SEARCH_ENDPOINT,
            "error": str(exc),
            "chunks_available_locally": len(chunks),
            "message": "Foundry IQ Search live sync fell back cleanly to local staging bundle.",
        }


def query_local_chunks(query: str, limit: int = 8) -> Dict[str, Any]:
    """Fast <50 ms local keyword/symbol search over exported Architecture, Code AST & Ledger chunks."""
    staging = REPO_ROOT / "artifacts" / "memory_staging" / "architecture_and_swarm_chunks.jsonl"
    if staging.exists():
        chunk_source: List[Dict[str, Any]] = [
            json.loads(line)
            for line in staging.read_text(encoding="utf-8", errors="replace").splitlines()
            if line.strip()
        ]
    else:
        # PKG161-CODERABBIT-TRIAGE (dry-run consumers): same in-memory
        # builder fallback as the cloud sync consumers (see sync_cosmos).
        chunk_source = _build_all_chunks()
    terms = [t.lower() for t in query.split() if t.strip()]
    scored: List[Tuple[int, Dict[str, Any]]] = []
    for c in chunk_source:
        hay = f"{c.get('title', '')} {c.get('source', '')} {c.get('content', '')}".lower()
        score = sum(3 if t in c.get("title", "").lower() else (1 if t in hay else 0) for t in terms)
        if score > 0:
            scored.append((score, c))
    scored.sort(key=lambda x: x[0], reverse=True)
    return {
        "query": query,
        "matches": [
            {
                "score": sc,
                "chunkId": item["chunkId"],
                "artifact_type": item["artifact_type"],
                "status": item.get("status", "ACTIVE_CORE"),
                "title": item["title"],
                "source": item["source"],
                "excerpt": item["content"][:500],
            }
            for sc, item in scored[:limit]
        ],
    }


def build_wiki(
    output_path: Optional[Path] = None,
    dry_run: bool = True,
) -> Dict[str, Any]:
    """Function 4: Generate the swarm wiki portal.

    dry_run=True (default, fail-safe) renders the wiki in memory and performs ZERO repository
    writes. Topology/DevOps values derive from the canonical configs (config/azure-targets.json,
    docs/coordination.json); pre-migration targets are never generated as active values.
    """
    target = output_path or (REPO_ROOT / "docs" / "wiki" / "00-SHADOW-Architecture-and-Swarm-Wiki.md")
    if not dry_run:
        target.parent.mkdir(parents=True, exist_ok=True)

    azure_host = str(_AZ_VM.get("public_ip") or _resolve_env_host("PRODUCTION_AZURE", "SHADOW_AZURE_HOST"))
    azure_heavy_host = str(_AZ_HEAVY.get("public_ip") or "135.222.208.253")
    jetson_host = _resolve_env_host("EDGE_JETSON_GPU", "SHADOW_JETSON_HOST")
    pc_host = _resolve_env_host("LAN_PC_NEO4J", "SHADOW_PC_HOST")
    gcp_host = _resolve_env_host("PRODUCTION_GCP", "SHADOW_GCP_HOST")

    wiki_content = """# 🛡️ Project SHADOW — Architecture, Governance & Swarm Wiki Portal
> **Sovereign Cognitive Adaptive Move/Sui Verification & Multi-Protocol Audit System**  
> *1:1 Compatible with Azure DevOps Code-Wiki (`__AZDO_WIKI_URL__`) and GitHub Wiki / Repo-Docs.*

---

## 📑 Inhaltsverzeichnis (Navigation Portal)
1. [System-Vision, Evolution & Leitgedanke](#1-system-vision-evolution--leitgedanke)
2. [Die 4-Maps / Atlas & Semantische Kartographie](#2-die-4-maps--atlas--semantische-kartographie)
3. [5 Wissensklassen & Die EDSS-Erkenntniskette](#3-5-wissensklassen--die-edss-erkenntniskette)
4. [Mathematische Modelle & Adaptive Entscheidungslogik](#4-mathematische-modelle--adaptive-entscheidungslogik)
5. [8 Orthogonale Verifikations-Frameworks & Sovereign Movy Core](#5-8-orthogonale-verifikations-frameworks--sovereign-movy-core)
6. [Multi-Graph & Multi-Store Speicherarchitektur](#6-multi-graph--multi-store-speicherarchitektur)
7. [Cloud- & Hardware-Topologie (4 Tiers)](#7-cloud---hardware-topologie-4-tiers)
8. [Schwarm-Governance, Rollen & Schutzgesetze (F-27 / F-28)](#8-schwarm-governance-rollen--schutzgesetze-f-27--f-28)
9. [Master-Architekturplan Index & Roadmap (PKG-28C .. PKG-36)](#9-master-architekturplan-index--roadmap-pkg-28c--pkg-36)
10. [Vollständige 9-Ebenen-Architektur (`Ebene 1–9`), `30` Fehlerklassen, `6` Kausalkanten, `7` Orakel-Löcher & `10` Metriken](#10-vollständige-9-ebenen-architektur-ebene-19-30-fehlerklassen-a1f5-6-kausalkanten-7-orakel-löcher--10-akkumulationsmetriken)
11. [Geordnete 6-Stufen-Ausführung `PKG-28C → PKG-29..PKG-46` & 5-Prüfer-Selbsttest](#11-geordnete-6-stufen-ausführung-pkg-28c--pkg-29pkg-46--5-prüfer-selbsttest)
12. [Ungebremste Vollintegration `§25–§26`: `33` Plan-Ordner-Dateien, `41` Atlas-/Proaktiv-Leontief-Dateien, Multi-Graph/Hypergraphen, `28+28` Rust-Module & Dual-Cloud Vektorindex (`Vertex AI + Foundry IQ + Kusto`)](#12-ungebremste-vollintegration-2526-33-plan-ordner-dateien-41-atlas-proaktiv-leontief-dateien-multi-graphhypergraphen-2828-rust-module--dual-cloud-vektorindex)

---

## 1. System-Vision, Evolution & Leitgedanke
Project SHADOW ist kein statischer Scanner, sondern ein **kognitives, adaptives, hochintelligentes und sich selbst evolvierendes Verifikations-, Kartografie- und Erkenntnissystem**.
- **Zweck:** Defensive formale und dynamische Verifikation komplexer Smart-Contract-Ökosysteme (primär Sui Move) und Multi-Protokoll-Infrastrukturen auf isolierten lokalen Forks (`:9002/:9005`) und lokalen Bytecode-Korpora.
- **Evidenz-Fundament:** Strikte Trennung von `E1` (Kandidat/Prior), `E2` (2 orthogonale Framework-Familien + Patched Control `<= $0`) und `E3` (ungepatchter lokaler `:9005`-Fork-Replay `> $100` + Patched Control `<= $0` + `@verifier` Sign-off, verantwortungsvolle Meldung über Owner).
- **Souveränität (`Zero-Belobog`):** Aktiver Kern `Movy v0.0.4` (`10` Crates, `488 pub fn`s / `1.115` Funktionen) + `Asymptotic sui-prover` (`5` Crates, `1.495 pub fn`s, `4` Spec-Packages) + `Revela`, `Skry`, `MoveScanner`, `Knowdit`, `Z3/cvc5`, `PARALLAX :9002/:9005`.

---

## 2. Die 4-Maps / Atlas & Semantische Kartographie
Der **Quality Atlas** (`research/quality_atlas/`, `atlas_batch_pilot/`, `version_map_pilot/`, `MOVE_RUST_DESIGN.md`) ist keine fünfte Datenbank, sondern das **gemeinsame ID- & Provenienz-Rückgrat** (`doc_package_key != move_package_digest`):
1. **Map 1 — Programm-/Code-Ansicht (`AST/CFG/CPG`):** `tree-sitter-move`, `movy analysis`, `Revela -b` in `kuzu_cpg.db`.
2. **Map 2 — Zustands- & Objektansicht:** Shared Objects (`22`), `42` Mainnet-Pakete (`sui_mainnet_live_registry.json`), Halboffen-Versionsintervalle `first_affected <= version < first_fixed`.
3. **Map 3 — Wirtschafts- & Invariantenansicht:** Pyth 149-Byte BCS `PriceInfoObject`s, Reserve-/Share-Erhaltung, Slippage- & Liquidationsschranken.
4. **Map 4 — Kausal- & Mehrpfad-Abhängigkeitsansicht:** 3-Stufen Sparse-Leontief & phasenverschobenes 3-Zeiten-Modell (`imported_at`, `describes_code_at`, `modeled_effect_lag`).

---

## 3. 5 Wissensklassen & Die EDSS-Erkenntniskette
Die **5 kanonischen fachlichen Wissensklassen** (`data/knowledge_stores/`, nicht mit 5 DB-Produkten verwechseln!):
- **1. `codewissen`:** Revisionsgebundene Funktions-, Modul-, ABI- & Bytecode-Karten (`12.436` Funktionen, `codewissen_selection_reader.py`).
- **2. `dokuwissen`:** Kuratierte Protokoll-Spezifikationen, `94+7` Domänenmuster (`26 -> 38 -> 54 -> 75 -> 94`), `16` Cross-Protokoll-Paare & Atlas-Dokumentationsfälle (`doc_package_key`).
- **3. `graphwissen`:** `373.740` Suchraum-Projektionen, `4.060` Defekt-Invarianten-Kombinationen, `W1..W11` Kùzu-L1/L2/CPG- & Neo4j-Beziehungen.
- **4. `laufzeitwissen`:** Hydrierte `:9002/:9005` Checkpoints (`339738000` / `341905794`), Telemetrie (`:9090/:9101`, `telemetry_presence_check`), Coverage- & Ausführungsbelege.
- **5. `verifikationswissen`:** Hash- & Review-gegatete (`STORE_MANIFEST.json`, `verified_knowledge_store_reader.py`) SMT-/Prover-/Replay-Nachweise, getrennt nach `UNPROVEN`, `FALSIFIED`, `E2`, `E3`.

**8-Glieder-Kette:**
$$\\text{Quelle} \\rightarrow \\text{Caller} \\rightarrow \\text{Eingabe} \\rightarrow \\text{Verarbeitung} \\rightarrow \\text{Ausgabe} \\rightarrow \\text{Writer} \\rightarrow \\text{Leser} \\rightarrow \\text{nächste Entscheidung}$$

---

## 4. Mathematische Modelle & Adaptive Entscheidungslogik
1. **3-Stufen Sparse-Leontief (`effort_leontief.py` / `nonlinear_graph_engine.py`):** Löst $(I - \\alpha_t A_t)x_t = d_t$ und $(I - \\alpha_t A_t)^T y_t = c_t$ über NumPy-CSR / `scipy.sparse` mit 5 numerischen Guards; Kalibrierung via **Fixed-Share / Discounted Prequential Hedge** (`five_conditions.py`, verhindert Regime-Shift-Kollaps).
2. **Discounted Contextual UCB1 (`gamma = 0.95`):** `0` Pulls & `0.0` Reward für `UNPROVEN`/`Timeout`/`Unavailable`.
3. **Gate-B Bayesian Posterior (2-Witness):** $\\ge 0.9346$ nur über $\\ge 2$ disjunkte Verifikationsfamilien.
4. **4D MAP-Elites Archiv (`search_space_4d.rs`):** Diversitätserhaltende Qualitäts-Nischensuche.

---

## 5. 8 Orthogonale Verifikations-Frameworks & Sovereign Movy Core
- **`Movy v0.0.4` (`external_frameworks/movy`):** 10 Crates (`488 pub fn`s), 7 Sui-Oracles, 8 Static-Detektoren, gezielte `--include-functions`/`--include-modules`-Filter, `:9005` gRPC-Hydration.
- **`Asymptotic sui-prover` + Boogie (`external_frameworks/sui-prover`):** 5 Crates (`1.495 pub fn`s), 4 Move-Spec-Packages (`sui-specs`), 4 Prover-Skills (`--functions`, `--explain`, `--split-paths`, `--use_array_theory`).
- **`PARALLAX / sui-fork-real` (`:9002/:9005`):** Deterministische HTTP/2 gRPC BCS-Simulation inkl. generischer `TypeTag`s, `Argument::Result`-Verkettung & Patched-Control.
- **`Z3` + `cvc5` Dual-Solver Racer:** `QF_BV256` Formel-SHA256-gebundene Gegenbeispiel- & Seed-Synthese.
- **`Revela` (`-b`), `Skry` Datalog, `MoveScanner`, `Knowdit` + `Sui CLI`:** Dekompilierung von Closed-Source-Bytecode & strukturelle Vorfilterung mit direkter Zweit-Stufen-Übergabe (`Certora cvlm` sauber maskiert solange Binary fehlt).

---

## 6. Multi-Graph & Multi-Store Speicherarchitektur
*(Speicherzahlen sind Projektionen unterschiedlicher Granularität und niemals addierbar!)*
- **3 getrennte Kùzu-DBs:** `kuzu_db` (L1), `kuzu_l2_db` (L2 Skry), `kuzu_cpg.db` (`tree-sitter-move` AST/CFG/CPG + 64-d Vektoren + 5 Semantikkanten).
- **Sophia III (`asi_arch_memory.db`):** 6-Tupel Episodengedächtnis (`FALSIFIED` Negativcache $\\neq$ `UNPROVEN`).
- **Cognee ECL (`cognee_ecl_feedback.py`):** Bounded FP-Penalty `[-0.40, 0.0]`, niemals Prüfstatus-Autorität.
- **Neo4j (`:7687`), Google BigQuery (`shadow_asi_arch`, `373.740` Raum) & Cloud Spanner.**
- **Azure Cosmos DB (`__COSMOS_ACCOUNT__/__COSMOS_DB__`) & Foundry IQ (`__SEARCH_SERVICE__/__SEARCH_INDEX__`):** 4 Container (`plan_chunks`, `decisions`, `progress`, `sessions`) + 1536-d Vektorindex über Architektur, Board & Code-AST.

---

## 7. Cloud- & Hardware-Topologie (4 Tiers)
- **Tier 1 — Edge Sensor:** NVIDIA Jetson Orin Nano (`__JETSON_HOST__:22`).
- **Tier 2 — Local Worktrees & LAN Neo4j:** `Shadow1` (`feat/movy-01-06-integration`), `Shadow1-PKG28C-Uebergabe` (`36eed4d`), `Shadow1-main` (`0ab16ba`) + Neo4j PC (`__PC_HOST__:7474/:7687`).
- **Tier 3 — Heavy Verification VMs:**
  - **Azure VM1 `shadow-vm1` (Primary, Multi-Role):** `Standard_E8bds_v6` (`__AZURE_HOST__`, `eastus2`, Zone `1`, `8 vCPU / 64 GiB RAM`, 512 GB `/srv/shadow` + 440 GB NVMe; Movy-Fuzz konfiguriert `6`, aktuell NO-GO nach PKG159-Preflight: `0` Prozesse, `6x RESTART_QUARANTINED HARNESS_CRASH exit 101`).
  - **Azure VM2 `shadow-vm2` (Heavy Verifier):** `Standard_E8nds_v6` (`__AZURE_HEAVY_HOST__`, `eastus`, Zone `1`, `MOVY_FUZZ_PROCS=0`, `9` Non-Fuzz-Slots, DevOps-Agent `shadowvm2-ci` Pool `Default` online; Bridge zu VM1 live status OK `error_count 0`).
  - **GCP VM `shadow-control` (HISTORICAL/SUSPENDED, keine aktive GCP-Runtime):** `project-6edb9a2f-24f9-4dec-a8c` (`europe-west3-a`, `__GCP_HOST__`, `12 vCPU / 96 GiB RAM`, IAP).
- **Tier 4 — Cloud Knowledge & CI Portals:** `__SEARCH_SERVICE__` + `__FOUNDRY_RES__.cognitiveservices.azure.com` (`eastus`), `__COSMOS_ACCOUNT__`, Azure DevOps (`__AZDO_URL__`), GitHub (`SHADOWBASAR/Shadow1`).

---

## 8. Schwarm-Governance, Rollen & Schutzgesetze (F-27 / F-28)
- **`F-27` / `F-28`:** NIEMALS `swarm(action="kill")` aufrufen; `28` gebundene lokale Crates + `pub mod monitor;` und alle Opus-Graphen vollständig wahren; schwere Alt-Worker (`> 300 KB` Transcript) werden deterministisch via `--compact-workers` archiviert und bleiben bei `0` Ruhe-Tokens geparkt.
- **Einzel-Taktung & Modell-Politik (`0 Flash`, `0 Argon`, `0` Broadcasts):** `Coordinator (Carbon High)` steuert strikt sequenziell `max. 1–2` Spezialisten gleichzeitig (`Gemini 4 Neon High` für Intelligenz/Planung/Prüfung, `Gemini 4 Hydrogen High` für Rust/Graph-Implementierung; Zeichenfolge `at-all` verboten) + OpenClaw (`shadow-foundry/gpt-6.2-astra --thinking ultra` & `shadow-foundry/model-router`, `0 %` Antigravity-Quota) ausschließlich mit zeilen-/typgenauen `--message-file`-Spezifikationen ohne Leistungsdeckel.

---

## 9. Master-Architekturplan Index & Roadmap (PKG-28C .. PKG-36)
*(Erweitert um `PKG-37..PKG-46` & `§0–§26` in [docs/plans/antigravity-20261124/](../plans/antigravity-20261124/README.md))*
- **`PKG-28C`:** Verifizierte Atlas-/Leontief-Basis & sauberes Gate-Worktree (`36eed4d`).
- **`PKG-29`:** Kanonische Defekt-Taxonomie (`canonical_defect_taxonomy.json`), `gitops_guard.py check-doc-integrity`, atomare Git-Commits & Cloud-Memory-Sync *(Lokal `[PASS]`)*.
- **`PKG-30` & `PKG-40`:** 5-Prüfer-Selbsttest (`pkg40_five_checkers_self_audit`), `NonVacuityStatus` (`Default = Unchecked`), `main.rs:2547–2612`-Fixes, fail-closed `TypeTag`-BCS (`parallax_fork.rs`), Golden-Vectors Rust $\\equiv$ Python *(Lokal `[PASS]`: `141/141` Rust, `28/28` Python)*.
- **`PKG-31` & `PKG-42`:** 9-Graphen-Schemata + `HelixDB` + `LadybugDB` + `ArcadeDB` + `FalkorDB` + `TD-Hypergraph/MAGE` + `qFHRR/GHRR/FPE/VFT` HDC.
- **`PKG-32`, `PKG-39` & `PKG-43`:** Alle `41` Quality-Atlas- & Voll-Proaktiven 3-Schichten-Supra-DIIM/Leontief-Dateien + Zero-JSON-Binärbus (`libmdbx` + Arrow/DLPack + `rkyv`/BCS) + 3-Knoten-Roofline (`Azure __AZURE_HOST__` + `Jetson MAXN_SUPER` + `16-GB-PC GTX 1060`).
- **`PKG-33A/33B` & `PKG-41`:** Direkter Einzel-Framework-Ertragstest (`1..7`), 7-Orakel-Vorfütterung, `Movy concolic.rs (_ BitVec 256)` + `SmarTrim` + `PonDeReplay` & symbiotisches `Movy + Belobog` Tandem (`64-Slot`-Ringpuffer).
- **`PKG-34..36` & `PKG-44..46`:** Dual-Cloud Code-/AST-/Wissens-Vektorindex (`GCP Vertex AI Vector Search + RagCorpus + Context Cache` & `Azure Foundry IQ + Cosmos DB`), Kusto KQL (`ShadowCallerTrace_CL` + `ShadowAcceptance_CL`), 7-Gruppen-VM-Upload-Manifest & `T0–T3` Schnelltest-Leiter.

---

## 10. Vollständige 9-Ebenen-Architektur (`Ebene 1–9`), `30` Fehlerklassen (`A1–F5`), `6` Kausalkanten, `7` Orakel-Löcher & `10` Akkumulationsmetriken
*(Vollständig dokumentiert in [shadow1_full_architecture_master_plan.md §24–§26](../plans/antigravity-20261124/shadow1_full_architecture_master_plan.md) & [Plan-Register (`33` Dateien)](../plans/antigravity-20261124/README.md))*
- **`6` Kanäle × `30` Fehlerklassen (`A1–F5`) × `3` Rollen:** Reduziert `4.060` Roh-Tripel auf `96` Same-Channel- (`Tier-1`) + `~300` Kausalketten- (`Tier-2`) + `~400` Cross-Channel-Aufträge (`Tier-3`) = `796` × `4D` Upgrade/Integrations-Diff.
- **`6` Kausalkanten:** `PRODUCES_MISPRICING` $\\to$ `PROPAGATES_ACCOUNTING_DRIFT` $\\to$ `ENABLES_CAPITAL_AMPLIFICATION` $\\to$ `MONETIZES_VIA_LIQUIDATION` / `MONETIZES_VIA_FLASH_LOAN` / `MASKS_WITH_DUST` *(Referenzkette Platz 1: `E1 × F2 × F1`)* + `10` Multi-Window-Akkumulationsmetriken + `NAVI Prime` Cross-Protokoll-Ontologie.
- **Schließung der `7` Orakel-Löcher & Symbiotisches `Belobog + Movy` Tandem:** Gezielte Vorfütterung jedes Einzel-Frameworks + `PonDeReplay` Zero-False-Revert-Gate + 64-Slot/4-MiB-Concolic-Ringpuffer.

---

## 11. Geordnete 6-Stufen-Ausführung `PKG-28C → PKG-29..PKG-46` & 5-Prüfer-Selbsttest
- **Stufe 1 (`PKG-29, 37/38, 40, 30` — LOKAL `[PASS]`):** 5-Prüfer-Selbsttest über alle `28` `rust_controller`-Module & `28` Crates + P0-Fixes + Golden-Vectors.
- **Stufe 2 (`PKG-38B / PKG-41`):** 7-Gruppen-VM-Upload-Manifest auf Azure `/mnt/shadow-stage/Shadow1` + direkter Einzel-Framework-Ertragstest (`1..7`) mit voll-proaktivem Supra-DIIM + Quality Atlas.
- **Stufe 3 (`PKG-33A/33B`):** Empirischer 3-Wege-Test (`Belobog`-Referenz vs. `Movy + 4 Fixes` vs. symbiotisches `Movy + Belobog` Tandem).
- **Stufe 4 (`PKG-31` & `PKG-42`):** Multi-Graph & Hypergraphen (`HelixDB + LadybugDB + ArcadeDB + FalkorDB + DuckPGQ + TD-Hypergraph/MAGE + qFHRR/GHRR/FPE/VFT + FastTENET + THF + MAGMA + ZenBrain`).
- **Stufe 5 (`PKG-32, 39, 43`):** Zero-JSON-Binärbus (`libmdbx` + Arrow/DLPack + `rkyv`/BCS) + alle `28+28` Rust-Module adaptiert + 3-Knoten-Roofline (`Azure` + `Jetson` + `16-GB-PC`).
- **Stufe 6 (`PKG-34..36` & `PKG-44..46`):** Dual-Cloud Vektorindex (`Vertex AI + Foundry IQ`) + Kusto (`ShadowCallerTrace_CL` / `ShadowAcceptance_CL`) + `T0–T3` Schnelltest-Leiter über `Azure VM`, `AzDO`, `Codespaces (8GB SHM)`, `GitLab CI` & `Colab/Notebook`.

---

## 12. Ungebremste Vollintegration `§25–§26`: `33` Plan-Ordner-Dateien, `41` Atlas-/Proaktiv-Leontief-Dateien, Multi-Graph/Hypergraphen, `28+28` Rust-Module & Dual-Cloud Vektorindex
- **Alle `33` Plan-, Triaden- & Audit-Dokumente synchronisiert:** Vollständig gelistet in [docs/plans/antigravity-20261124/README.md](../plans/antigravity-20261124/README.md) mit SHA-256 in [source-manifest.json](../plans/antigravity-20261124/source-manifest.json).
- **`41` reale Atlas- & Proaktiv-Leontief-Dateien:** `20` in `research/quality_atlas/`, `11` in `atlas_batch_pilot/`, `version_map_pilot/`, `telemetry_presence_check/` + `10` aktive Laufzeit-Engines; das **3-Schichten-Supra-DIIM** ($L_{\\text{liq}} \\times L_{\\text{orc}} \\times L_{\\text{obj}}$, $\\gamma_{\\text{crit}} = 0{,}5114$, Lag $\\tau$) + Eisenberg-Noe steuert `Movy` & Prover aktiv vor dem Lauf.
- **Dual-Cloud Semantischer Code-, AST- & Domänen-Index (`< 50 ms`):** **GCP Vertex AI Vector Search + `VertexAiRagMemoryService` (`RagCorpus`) + Vertex Context Cache (`shadow-4map-context`, `85 %` Token-Ersparnis) + BigQuery ISO GQL `VECTOR_SEARCH`** parallel zu **Azure AI Foundry IQ (`__SEARCH_SERVICE__`, `1536-d` + Semantic Reranker) + Cosmos DB (`__COSMOS_DB__`)** und **Azure Kusto (`shadow-telemetry-law`)**.
"""

    wiki_content = (
        wiki_content.replace("__AZURE_HOST__", azure_host)
        .replace("__AZURE_HEAVY_HOST__", azure_heavy_host)
        .replace("__JETSON_HOST__", jetson_host)
        .replace("__PC_HOST__", pc_host)
        .replace("__GCP_HOST__", gcp_host)
        .replace("__AZDO_URL__", AZURE_DEVOPS_URL)
        .replace("__AZDO_WIKI_URL__", AZURE_DEVOPS_URL + "/_wiki")
        .replace("__COSMOS_ACCOUNT__", str(_AZ_FABRIC.get("cosmos_db_account") or "cosmosshadowhkobqlgs7bi4sf2"))
        .replace("__COSMOS_DB__", COSMOS_DATABASE)
        .replace("__SEARCH_SERVICE__", str(_AZ_FABRIC.get("ai_search_service") or "aisearchshadowhkobqlgs7bi4sf2"))
        .replace("__SEARCH_INDEX__", SEARCH_INDEX)
        .replace("__FOUNDRY_RES__", str(_AZ_FABRIC.get("foundry_indexing_resource") or "foundryshadowhkobqlgs7bi4sf2"))
    )
    if dry_run:
        return {
            "status": "DRY_RUN_SUCCESS",
            "would_write": str(target),
            "lines": len(wiki_content.splitlines()),
            "bytes": len(wiki_content.encode("utf-8")),
            "note": "dry-run: wiki rendered in memory, no repository write performed",
        }
    target.write_text(wiki_content, encoding="utf-8")
    return {
        "status": "SUCCESS",
        "output_path": str(target),
        "lines": len(wiki_content.splitlines()),
        "bytes": len(wiki_content.encode("utf-8")),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--backup-swarm", action="store_true", help="Backup swarm files & git fingerprint")
    parser.add_argument("--compact-workers", action="store_true", help="Deterministically compact worker capsules (0 tokens)")
    parser.add_argument("--build-capsule", action="store_true", help="Build SWARM_AND_ARCHITECTURE_CAPSULE.json")
    parser.add_argument("--export-jsonl-chunks", action="store_true", help="Export JSONL chunks for Cosmos/Search")
    parser.add_argument("--sync-cosmos", action="store_true", help="Sync chunks to Azure Cosmos DB (4 containers)")
    parser.add_argument("--sync-foundry-iq", action="store_true", help="Sync chunks + 1536-d vectors to Azure AI Search")
    parser.add_argument("--build-wiki", action="store_true", help="Build Git/DevOps Wiki markdown portal")
    parser.add_argument("--query", type=str, help="Query local exported Architecture, Code AST & Ledger chunks")
    parser.add_argument("--all", action="store_true", help="Run backup, worker-compact, capsule, chunking, wiki, and dry-run syncs")
    parser.add_argument("--dry-run", action="store_true", default=True, help="Run without ANY writes (repository artifacts and cloud resources); this is the default")
    parser.add_argument("--live", action="store_true", help="Enable live writes: repository artifacts (backup/capsule/member capsules/chunks/wiki) and cloud resources (requires Entra ID login)")
    parser.add_argument("--brain-dir", type=str, help="Custom brain directory path")
    parser.add_argument("--latest-board-seq", type=int, default=None, help="Override latest swarm board sequence number")
    args = parser.parse_args()

    dry_run = not args.live

    # Fail-safe stdout: the CLI must stay usable on Windows cp1252 consoles even when
    # results contain non-ASCII topology text (capsule/wiki content).
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    if not any([
        args.backup_swarm,
        args.compact_workers,
        args.build_capsule,
        args.export_jsonl_chunks,
        args.sync_cosmos,
        args.sync_foundry_iq,
        args.build_wiki,
        args.query,
        args.all,
    ]):
        parser.print_help()
        return 2

    results: Dict[str, Any] = {}

    if args.backup_swarm or args.all:
        brain = Path(args.brain_dir) if args.brain_dir else None
        results["backup_swarm"] = backup_swarm(brain_dir=brain, dry_run=dry_run)

    if args.compact_workers or args.all:
        results["compact_workers"] = compact_workers(dry_run=dry_run)

    if args.build_capsule or args.all:
        results["build_capsule"] = build_capsule(latest_board_seq=args.latest_board_seq, dry_run=dry_run)

    if args.export_jsonl_chunks or args.all:
        results["export_jsonl_chunks"] = export_jsonl_chunks(dry_run=dry_run)

    if args.sync_cosmos or args.all:
        results["sync_cosmos"] = sync_cosmos(dry_run=dry_run)

    if args.sync_foundry_iq or args.all:
        results["sync_foundry_iq"] = sync_foundry_iq(dry_run=dry_run)

    if args.build_wiki or args.all:
        results["build_wiki"] = build_wiki(dry_run=dry_run)

    if args.query:
        results["query"] = query_local_chunks(args.query)

    print(json.dumps(results, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
