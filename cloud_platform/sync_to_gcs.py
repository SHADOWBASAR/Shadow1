"""Synchronize curated SHADOW architecture & bootstrap docs to the configured GCS artifacts bucket."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Dict, List, Optional, Tuple


REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GCP_TARGETS_PATH = REPO_ROOT / "config" / "gcp-targets.json"
DEFAULT_PROJECT_ID = "shadow-511912"
DEFAULT_ARTIFACTS_BUCKET = "shadow-511912-import-513712-asi-arch-artifacts"

SYNC_SPECS: List[Tuple[str, str]] = [
    ("README.md", "docs/README.md"),
    ("docs/00-NAVIGATION-HUB.md", "docs/00-NAVIGATION-HUB.md"),
    ("docs/00-NAVIGATION-HUB.md", "bootstrap/00-NAVIGATION-HUB.md"),
    ("WORKTREE_INDEX.json", "docs/WORKTREE_INDEX.json"),
    ("WORKTREE_INDEX.json", "bootstrap/WORKTREE_INDEX.json"),
    ("docs/00-MASTER-ARCHITECTURE-PLAN.md", "docs/00-MASTER-ARCHITECTURE-PLAN.md"),
    ("docs/00-MASTER-ARCHITECTURE-PLAN.md", "bootstrap/00-MASTER-ARCHITECTURE-PLAN.md"),
    ("GEMINI.md", "docs/GEMINI.md"),
    ("AGENTS.md", "docs/AGENTS.md"),
    ("docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md", "docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md"),
    ("docs/02_ADK_RAG_AND_FOUNDRY_IQ_MEMORY_ARCHITECTURE.md", "docs/02_ADK_RAG_AND_FOUNDRY_IQ_MEMORY_ARCHITECTURE.md"),
    ("docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md", "docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md"),
    ("docs/04_ANTIGRAVITY_TUNNELING_SIDECAR_AND_MCP_BRIDGE.md", "docs/04_ANTIGRAVITY_TUNNELING_SIDECAR_AND_MCP_BRIDGE.md"),
    ("docs/05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md", "docs/05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md"),
    ("docs/OPENCLAW_VS_CODEX_CLI_ARCHITECTURE.md", "docs/OPENCLAW_VS_CODEX_CLI_ARCHITECTURE.md"),
    ("cloud_platform/UNIVERSAL_SWARM_REGISTRY.json", "docs/UNIVERSAL_SWARM_REGISTRY.json"),
    ("cloud_platform/UNIVERSAL_SWARM_REGISTRY.json", "bootstrap/UNIVERSAL_SWARM_REGISTRY.json"),
]


def _strip_gs_prefix(bucket_uri: str) -> str:
    cleaned = str(bucket_uri or "").strip()
    if cleaned.startswith("gs://"):
        cleaned = cleaned[5:]
    return cleaned.strip("/")


def resolve_gcs_sync_config(
    gcp_targets_path: Optional[Path] = None,
    project_override: Optional[str] = None,
    bucket_override: Optional[str] = None,
) -> Dict[str, str]:
    """Resolve canonical project_id and artifacts bucket from config/gcp-targets.json."""
    cfg_path = Path(gcp_targets_path) if gcp_targets_path is not None else DEFAULT_GCP_TARGETS_PATH
    project_id = DEFAULT_PROJECT_ID
    bucket_name = DEFAULT_ARTIFACTS_BUCKET

    if cfg_path.is_file():
        data = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
        runtime = data.get("runtime") if isinstance(data.get("runtime"), dict) else {}
        buckets = data.get("buckets") if isinstance(data.get("buckets"), dict) else {}
        cost_cutover = data.get("cost_cutover") if isinstance(data.get("cost_cutover"), dict) else {}
        storage_project = str(cost_cutover.get("destination_project") or "").strip()
        runtime_project = str(runtime.get("project_id") or data.get("project_id") or "").strip()
        cfg_project = storage_project or runtime_project
        cfg_bucket = _strip_gs_prefix(str(buckets.get("artifacts") or ""))
        if cfg_project:
            project_id = cfg_project
        if cfg_bucket:
            bucket_name = cfg_bucket

    if project_override and project_override.strip():
        project_id = project_override.strip()
    if bucket_override and bucket_override.strip():
        bucket_name = _strip_gs_prefix(bucket_override)

    return {"project_id": project_id, "bucket_name": bucket_name}


def build_sync_manifest(repo_root: Optional[Path] = None) -> Tuple[List[Tuple[Path, str]], List[str]]:
    """Build upload pairs (local_path, gcs_dest) and report any missing local files."""
    root = Path(repo_root) if repo_root is not None else REPO_ROOT
    present: List[Tuple[Path, str]] = []
    missing: List[str] = []
    for rel_path, gcs_dest in SYNC_SPECS:
        local_path = root / rel_path
        if local_path.is_file():
            present.append((local_path, gcs_dest))
        else:
            missing.append(rel_path)
    return present, missing


def sync_artifacts(
    *,
    repo_root: Optional[Path] = None,
    gcp_targets_path: Optional[Path] = None,
    project_override: Optional[str] = None,
    bucket_override: Optional[str] = None,
    dry_run: bool = False,
    strict: bool = False,
    storage_client_factory=None,
) -> Dict[str, object]:
    """Synchronize present architecture artifacts to GCS (or simulate in dry_run)."""
    cfg = resolve_gcs_sync_config(
        gcp_targets_path=gcp_targets_path,
        project_override=project_override,
        bucket_override=bucket_override,
    )
    entries, missing = build_sync_manifest(repo_root=repo_root)
    if strict and missing:
        raise FileNotFoundError(f"Missing sync artifacts: {', '.join(missing)}")

    uploaded: List[Dict[str, object]] = []
    if dry_run:
        for local_path, gcs_dest in entries:
            uploaded.append({
                "local_path": str(local_path),
                "gcs_uri": f"gs://{cfg['bucket_name']}/{gcs_dest}",
                "bytes": local_path.stat().st_size,
                "dry_run": True,
            })
        return {
            "project_id": cfg["project_id"],
            "bucket_name": cfg["bucket_name"],
            "dry_run": True,
            "uploaded_count": len(uploaded),
            "missing_files": missing,
            "uploaded": uploaded,
        }

    if storage_client_factory is None:
        from google.cloud import storage  # lazy import so dry-run/tests work without GCS SDK

        client = storage.Client(project=cfg["project_id"])
    else:
        client = storage_client_factory(project=cfg["project_id"])

    bucket = client.bucket(cfg["bucket_name"])
    for local_path, gcs_dest in entries:
        blob = bucket.blob(gcs_dest)
        blob.upload_from_filename(str(local_path))
        size = blob.size if getattr(blob, "size", None) is not None else local_path.stat().st_size
        uploaded.append({
            "local_path": str(local_path),
            "gcs_uri": f"gs://{cfg['bucket_name']}/{gcs_dest}",
            "bytes": int(size),
            "dry_run": False,
        })

    return {
        "project_id": cfg["project_id"],
        "bucket_name": cfg["bucket_name"],
        "dry_run": False,
        "uploaded_count": len(uploaded),
        "missing_files": missing,
        "uploaded": uploaded,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Resolve targets and manifest without uploading")
    parser.add_argument("--strict", action="store_true", help="Fail if any expected artifact is missing locally")
    parser.add_argument("--project", default=None, help="Override GCP project ID")
    parser.add_argument("--bucket", default=None, help="Override GCS artifacts bucket name or gs:// URI")
    args = parser.parse_args(argv)

    summary = sync_artifacts(
        project_override=args.project,
        bucket_override=args.bucket,
        dry_run=args.dry_run,
        strict=args.strict,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
