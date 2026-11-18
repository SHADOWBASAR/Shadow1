#!/usr/bin/env python3
"""Non-failing read-only Cognitive State & KS1-KS5 Hook for Project SHADOW."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict

KNOWLEDGE_STORES_5 = (
    "codewissen",
    "dokuwissen",
    "graphwissen",
    "laufzeitwissen",
    "verifikationswissen",
)


def resolve_repo_root() -> Path:
    env_root = os.environ.get("SHADOW_REPO_ROOT", "").strip()
    if env_root and Path(env_root).is_dir():
        return Path(env_root)
    local_root = Path(__file__).resolve().parents[2]
    if (local_root / "data" / "knowledge_stores").is_dir() or (local_root / "config").is_dir():
        return local_root
    vm_root = Path("/mnt/disks/shadow-data/Shadow1")
    if vm_root.is_dir():
        return vm_root
    return local_root


def inspect_knowledge_stores_status(repo_root: Path | None = None) -> Dict[str, Any]:
    """Read-only inventory of all 5 knowledge stores without bypassing pending review gates."""
    root = repo_root or resolve_repo_root()
    stores_root = root / "data" / "knowledge_stores"
    stores_status: Dict[str, Any] = {}
    for store_name in KNOWLEDGE_STORES_5:
        sdir = stores_root / store_name
        manifest = sdir / "STORE_MANIFEST.json"
        files = sorted(f.name for f in sdir.iterdir() if f.is_file()) if sdir.is_dir() else []
        info: Dict[str, Any] = {
            "exists": sdir.is_dir(),
            "has_manifest": manifest.is_file(),
            "file_count": len(files),
        }
        if store_name == "verifikationswissen" and sdir.is_dir():
            pending_count = 0
            approved_count = 0
            for jf in sdir.glob("*.json"):
                if jf.name == "STORE_MANIFEST.json":
                    continue
                try:
                    rec = json.loads(jf.read_text(encoding="utf-8"))
                    rev = rec.get("review") if isinstance(rec, dict) else None
                    if isinstance(rev, dict):
                        if rev.get("status") == "approved" and rev.get("approved_for_cloud"):
                            approved_count += 1
                        else:
                            pending_count += 1
                except Exception:
                    continue
            info["approved_records"] = approved_count
            info["pending_review_records"] = pending_count
        stores_status[store_name] = info
    return {
        "repo_root": str(root),
        "stores": stores_status,
        "all_5_present": all(v["exists"] and v["has_manifest"] for v in stores_status.values()),
    }


def main() -> int:
    root = resolve_repo_root()
    sys_ctx = root / "docs" / "system-context.json"
    if sys_ctx.is_file():
        try:
            data = json.loads(sys_ctx.read_text(encoding="utf-8"))
            _ = data.get("priority_directive")
        except Exception:
            pass
    gcp_cfg = root / "config" / "gcp-targets.json"
    if gcp_cfg.is_file():
        try:
            _ = json.loads(gcp_cfg.read_text(encoding="utf-8")).get("project_id")
        except Exception:
            pass
    _ = inspect_knowledge_stores_status(root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
