"""Fail-closed, read-only projection of reviewed SHADOW knowledge-store records.

A manifest hash only proves local byte integrity. It does NOT approve a record,
confer cloud permissions, or promote it to a verifier witness. Unreviewed records
remain unavailable as decision priors. No DB/graph/files are written here.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


class KnowledgeStoreUnavailable(ValueError):
    """Store or record provenance failed admission."""


def load_verified_records(store: Path, *, max_files: int = 2048) -> dict[str, Any]:
    store = Path(store)
    manifest_path = store / "STORE_MANIFEST.json"
    if not store.is_dir() or store.is_symlink() or not manifest_path.is_file() or manifest_path.is_symlink():
        raise KnowledgeStoreUnavailable("store or manifest unavailable")
    manifest = json.loads(manifest_path.read_bytes())
    rows = manifest.get("files")
    if not isinstance(rows, list) or type(manifest.get("file_count")) is not int or not 0 < len(rows) <= max_files:
        raise KnowledgeStoreUnavailable("manifest files unavailable")
    if manifest["file_count"] != len(rows):
        raise KnowledgeStoreUnavailable("manifest count mismatch")
    names: set[str] = set()
    record_ids: set[str] = set()
    admitted: list[dict[str, Any]] = []
    pending: list[str] = []
    for entry in rows:
        if not isinstance(entry, dict) or set(entry) != {"filename", "size_bytes", "sha256"}:
            raise KnowledgeStoreUnavailable("malformed manifest record")
        name = entry["filename"]
        if (not isinstance(name, str) or not name.endswith(".json") or
                name == "STORE_MANIFEST.json" or Path(name).name != name or name in names):
            raise KnowledgeStoreUnavailable("invalid or duplicate filename")
        names.add(name)
        path = store / name
        if not path.is_file() or path.is_symlink():
            raise KnowledgeStoreUnavailable("manifested record missing or linked")
        raw = path.read_bytes()
        if (type(entry["size_bytes"]) is not int or entry["size_bytes"] != len(raw) or
                not isinstance(entry["sha256"], str) or
                hashlib.sha256(raw).hexdigest() != entry["sha256"]):
            raise KnowledgeStoreUnavailable("manifested record differs")
        record = json.loads(raw)
        record_id = record.get("record_id") if isinstance(record, dict) else None
        if not isinstance(record_id, str) or not record_id.strip() or record_id in record_ids:
            raise KnowledgeStoreUnavailable("invalid or duplicate record id")
        record_ids.add(record_id)
        review = record.get("review") if isinstance(record, dict) else None
        if not isinstance(review, dict) or review.get("status") != "approved":
            pending.append(name)
            continue
        if review.get("approved_for_cloud") is not True:
            pending.append(name)
            continue
        sources = record.get("sources")
        if (not isinstance(sources, list) or not sources or
                not all(isinstance(src, dict) and src.get("permission_status") == "verified"
                        and src.get("license_status") == "verified" and
                        isinstance(src.get("revision"), str) and src["revision"] for src in sources)):
            pending.append(name)
            continue
        admitted.append({"record_id": record_id, "filename": name,
                         "sha256": entry["sha256"], "tier": "E1_REVIEWED_PRIOR"})
    return {"store_name": manifest.get("store_name"),
            "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
            "records_admitted": admitted, "records_withheld": sorted(pending),
            "evidence_tier": "E1_PRIOR", "reward": 0.0}
