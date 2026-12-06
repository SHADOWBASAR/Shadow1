"""Local, production-store-free regression for manifest integrity and canonical dedup."""
import json
from pathlib import Path

from src.sui_audit_workflow.defensive_math_and_antifp_guard import compute_canonical_finding_key_sha256
from src.sui_audit_workflow.knowledge_store import (
    _load_5_knowledge_stores,
    load_unified_vulnerability_knowledge,
    match_vulnerability_knowledge_for_target,
)

ROOT = Path(__file__).resolve().parents[1]


def test_real_manifest_payloads_and_canonical_finding_key_dedup():
    stores = _load_5_knowledge_stores(ROOT)
    assert len(stores) == 5
    assert sum(store["sha256_checked_files"] for store in stores.values()) == 24
    for store in stores.values():
        assert store["sha256_verified"], store
    for dirname in stores:
        directory = ROOT / "data" / "knowledge_stores" / dirname
        manifest = json.loads((directory / "STORE_MANIFEST.json").read_text(encoding="utf-8"))
        for entry in manifest["files"]:
            file = directory / entry["filename"]
            if file.suffix == ".json":
                json.loads(file.read_text(encoding="utf-8"))
            elif file.suffix == ".jsonl":
                with file.open(encoding="utf-8") as stream:
                    for line in stream:
                        if line.strip():
                            json.loads(line)
            else:
                assert file.suffix == ".sql" and file.read_text(encoding="utf-8").strip()
    key = compute_canonical_finding_key_sha256("A1", "a" * 64, "property", "swap", "pool")
    assert key == compute_canonical_finding_key_sha256("A1", "A" * 64, "property", "swap", "pool")
    assert key != compute_canonical_finding_key_sha256("A1", "a" * 64, "property", "withdraw", "pool")
    assert len({key, key}) == 1


def test_manifest_tamper_fails_closed_and_changes_reader_decision(tmp_path):
    # Copy only manifests and payloads into disposable pytest directory.
    import shutil
    shutil.copytree(ROOT / "data" / "knowledge_stores", tmp_path / "data" / "knowledge_stores")
    before = _load_5_knowledge_stores(tmp_path)
    assert all(s["sha256_verified"] for s in before.values())
    victim = tmp_path / "data" / "knowledge_stores" / "graphwissen" / "dual_graph_and_373k_manifest.json"
    victim.write_text(victim.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    after = _load_5_knowledge_stores(tmp_path)
    assert not after["graphwissen"]["sha256_verified"]
    assert after["graphwissen"]["sha256_mismatches"] == ["size_mismatch:dual_graph_and_373k_manifest.json"]
    knowledge = load_unified_vulnerability_knowledge(ROOT, use_cache=False)
    assert match_vulnerability_knowledge_for_target(knowledge, "cetus_clmm")["knowledge_stores_active"] == 5
    knowledge["knowledge_stores_5"] = after
    assert match_vulnerability_knowledge_for_target(knowledge, "cetus_clmm")["knowledge_stores_active"] == 4
