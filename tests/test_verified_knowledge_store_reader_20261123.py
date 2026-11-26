"""Isolated, read-only knowledge-store provenance and permission checks."""
import hashlib
import json
from pathlib import Path

import pytest

from scripts.indexing.verified_knowledge_store_reader import (
    KnowledgeStoreUnavailable,
    load_verified_records,
)

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "data/knowledge_stores/verifikationswissen"


def _scratch(tmp_path):
    copy = tmp_path / "store"
    copy.mkdir()
    manifest = {"store_name": "verifikationswissen", "file_count": 1, "files": []}
    record = {"record_id": "KNOW-1", "review": {"status": "pending", "approved_for_cloud": False},
              "sources": [{"revision": "abc", "permission_status": "pending", "license_status": "verified"}]}
    raw = json.dumps(record).encode()
    (copy / "one.json").write_bytes(raw)
    manifest["files"] = [{"filename": "one.json", "size_bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}]
    (copy / "STORE_MANIFEST.json").write_text(json.dumps(manifest))
    return copy, record, manifest


def test_current_store_is_hash_bound_but_all_pending_are_withheld():
    before = hashlib.sha256((STORE / "STORE_MANIFEST.json").read_bytes()).hexdigest()
    report = load_verified_records(STORE)
    assert report["store_name"] == "verifikationswissen"
    assert report["manifest_sha256"] == before
    assert report["records_admitted"] == []
    assert len(report["records_withheld"]) == 12
    assert report["reward"] == 0.0 and report["evidence_tier"] == "E1_PRIOR"
    assert hashlib.sha256((STORE / "STORE_MANIFEST.json").read_bytes()).hexdigest() == before


def test_pending_record_cannot_be_admitted_by_hash_only(tmp_path):
    copy, _, _ = _scratch(tmp_path)
    report = load_verified_records(copy)
    assert report["records_admitted"] == [] and report["records_withheld"] == ["one.json"]


def test_approved_record_requires_real_permission_and_source_revision(tmp_path):
    copy, record, manifest = _scratch(tmp_path)
    record["review"] = {"status": "approved", "approved_for_cloud": True}
    record["sources"][0]["permission_status"] = "verified"
    raw = json.dumps(record).encode()
    (copy / "one.json").write_bytes(raw)
    manifest["files"][0].update(size_bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
    (copy / "STORE_MANIFEST.json").write_text(json.dumps(manifest))
    report = load_verified_records(copy)
    assert report["records_admitted"] == [{"record_id": "KNOW-1", "filename": "one.json",
                                         "sha256": manifest["files"][0]["sha256"],
                                         "tier": "E1_REVIEWED_PRIOR"}]
    assert report["reward"] == 0.0


def test_tamper_rejected_without_record_or_graph_side_effect(tmp_path):
    copy, _, _ = _scratch(tmp_path)
    (copy / "one.json").write_text("{}")
    with pytest.raises(KnowledgeStoreUnavailable, match="differs"):
        load_verified_records(copy)
    assert not list(tmp_path.rglob("*.db"))


def test_same_record_id_in_two_manifested_files_is_rejected(tmp_path):
    copy, record, manifest = _scratch(tmp_path)
    raw = json.dumps(record).encode()
    (copy / "two.json").write_bytes(raw)
    manifest["files"].append({"filename": "two.json", "size_bytes": len(raw),
                              "sha256": hashlib.sha256(raw).hexdigest()})
    manifest["file_count"] = 2
    (copy / "STORE_MANIFEST.json").write_text(json.dumps(manifest))
    with pytest.raises(KnowledgeStoreUnavailable, match="duplicate record id"):
        load_verified_records(copy)
