"""Azure-first environment & path resolvers for Project SHADOW (`scripts/*` & `src/sui_audit_workflow/*`).

Prioritizes explicit `SHADOW_*` environment overrides, then canonical Azure directories
(`/srv/shadow/prod`, `/srv/shadow/ref/move_targets`, `/usr/local/bin`), then local repo checkouts.
"""

from __future__ import annotations

import os
from pathlib import Path

DEFAULT_PROJECT_ROOT = Path(__file__).resolve().parents[2]
AZURE_DATA_ROOT = "/srv/shadow/prod"
AZURE_MOVE_TARGETS_DIR = "/srv/shadow/ref/move_targets"
AZURE_BIN_DIR = "/usr/local/bin"
AZURE_RELEASE_ROOT = "/opt/shadow/current"
AZURE_STAGE_ROOT = "/mnt/shadow-stage/Shadow1"


def resolve_repo_root(candidate_root: str | Path | None = None, *, marker_rel: str = "") -> Path:
    """Resolve active repository root (`SHADOW_REPO_ROOT` -> local candidate -> Azure current/stage)."""
    env_repo = os.environ.get("SHADOW_REPO_ROOT", "").strip()
    if env_repo and Path(env_repo).is_dir():
        return Path(env_repo)
    cand = Path(candidate_root) if candidate_root is not None else DEFAULT_PROJECT_ROOT
    if marker_rel:
        if (cand / marker_rel).exists():
            return cand
        for fallback in (Path(AZURE_RELEASE_ROOT), Path(AZURE_STAGE_ROOT)):
            if (fallback / marker_rel).exists():
                return fallback
    return cand


def resolve_data_root(repo_root: str | Path | None = None) -> str:
    """Resolve persistent SHADOW data root (`SHADOW_DATA_ROOT` -> `/srv/shadow/prod` -> `<repo>/data`)."""
    env_root = (os.environ.get("SHADOW_DATA_ROOT") or os.environ.get("SHADOW_BASE_DIR") or "").strip()
    if env_root and os.path.isdir(env_root):
        return env_root
    if os.path.isdir(AZURE_DATA_ROOT):
        return AZURE_DATA_ROOT
    root = Path(repo_root) if repo_root is not None else DEFAULT_PROJECT_ROOT
    return str(root / "data")


def is_azure_or_vm_host(repo_root: str | Path | None = None) -> bool:
    """Return True when running on an Azure/VM runtime with configured data root."""
    env_root = (os.environ.get("SHADOW_DATA_ROOT") or os.environ.get("SHADOW_BASE_DIR") or "").strip()
    if env_root and os.path.isdir(env_root):
        return True
    if os.path.isdir(AZURE_DATA_ROOT):
        return True
    if repo_root is not None and os.path.isdir(os.path.join(str(repo_root), "_vm_flag")):
        return True
    return False


def resolve_move_targets_dir(repo_root: str | Path | None = None) -> str:
    """Resolve hydrated Move targets directory (`SHADOW_MOVE_TARGETS_DIR` -> `/srv/shadow/ref/move_targets` -> `<repo>/move_targets`)."""
    env_dir = os.environ.get("SHADOW_MOVE_TARGETS_DIR", "").strip()
    if env_dir:
        return env_dir
    if os.path.isdir(AZURE_MOVE_TARGETS_DIR):
        return AZURE_MOVE_TARGETS_DIR
    root = Path(repo_root) if repo_root is not None else DEFAULT_PROJECT_ROOT
    local_mt = root / "move_targets"
    if local_mt.is_dir():
        return str(local_mt)
    return os.path.join(resolve_data_root(root), "move_targets")


def resolve_bin_dir(repo_root: str | Path | None = None) -> str:
    """Resolve primary SHADOW binary directory (`SHADOW_BIN_DIR` -> `SHADOW_BIN_ROOT` -> `/usr/local/bin`)."""
    for key in ("SHADOW_BIN_DIR", "SHADOW_BIN_ROOT"):
        val = os.environ.get(key, "").strip()
        if val:
            return val
    if os.path.isdir(AZURE_BIN_DIR):
        return AZURE_BIN_DIR
    root = Path(repo_root) if repo_root is not None else DEFAULT_PROJECT_ROOT
    return os.path.join(resolve_data_root(root), "bin")


def resolve_movy_runs_dir(repo_root: str | Path | None = None) -> str:
    """Resolve `movy_runs` working directory (`SHADOW_MOVY_RUNS_DIR` -> `<data_root>/movy_runs`)."""
    env_runs = os.environ.get("SHADOW_MOVY_RUNS_DIR", "").strip()
    if env_runs:
        return env_runs
    return os.path.join(resolve_data_root(repo_root), "movy_runs")


def resolve_memory_store_path(filename: str, repo_root: str | Path | None = None) -> Path:
    """Resolve an existing memory DB/artifact path across `<data_root>/data/memory`, `<data_root>/memory`, and `<repo>/data/memory`."""
    root = Path(repo_root) if repo_root is not None else DEFAULT_PROJECT_ROOT
    data_root = Path(resolve_data_root(root))
    candidates = [
        data_root / "data" / "memory" / filename,
        data_root / filename,
        root / "data" / "memory" / filename,
    ]
    for cand in candidates:
        try:
            if cand.exists():
                return cand
        except OSError:
            continue
    return root / "data" / "memory" / filename
