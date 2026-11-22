"""Isolated defensive reconciliation tests; no production DB is opened."""

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.sync_desktop_ro_objects_and_bq_backup import (  # noqa: E402
    EVIDENCE,
    SOURCE,
    build_offline_bq_vector_seed_manifest,
    merge_harvested_mainnet_objects,
)


def _save(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def test_additive_idempotent_and_mock_belobog_filter(tmp_path: Path) -> None:
    real = "0x" + "a" * 64
    pkg = "0x" + "b" * 64
    fake = "0x" + "c" * 64
    oracle = "0x" + "d" * 64
    registry = tmp_path / "registry.json"
    harvested = tmp_path / "harvested.json"
    targets = tmp_path / "targets.txt"
    existing = {"name": "original", "object_id": "0x6", "version": 1}
    _save(registry, {"network": "sui-mainnet", "packages": [], "shared_objects": [existing],
                     "total_packages": 0, "total_shared_objects": 1})
    _save(harvested, {
        "target_packages": [["Real Protocol", pkg.upper().replace("0X", "0x")],
                            ["Mock Protocol", fake], ["Belobog", "0x" + "e" * 64]],
        "root_objects": [["Real Market", real], ["Oracle State", oracle],
                         ["Test Pool", fake], ["Missing Root", "0x" + "f" * 64]],
        "objects": [
            {"address": real, "version": 3, "asMoveObject": {"contents": {"type": {"repr": pkg + "::market::Market"}}}},
            {"address": oracle, "version": 4, "asMoveObject": {"contents": {"type": {"repr": pkg + "::oracle::State"}}}},
            {"address": fake, "version": 5, "asMoveObject": {"contents": {"type": {"repr": pkg + "::mock::Pool"}}}},
        ],
    })
    targets.write_text(f"{real} | Version: 3 | {pkg}::market::Market\n"
                       f"{oracle} | Version: 4 | {pkg}::oracle::State\n"
                       f"{fake} | Version: 5 | {pkg}::mock::Pool\n", encoding="utf-8")
    before = registry.read_bytes()
    preview = merge_harvested_mainnet_objects(registry, harvested, targets)
    assert preview["added"] == {"packages": 1, "shared_objects": 2, "oracles": 1}
    assert registry.read_bytes() == before
    assert merge_harvested_mainnet_objects(registry, harvested, targets, dry_run=False)["added"] == preview["added"]
    after = registry.read_bytes()
    data = json.loads(after)
    assert data["shared_objects"][0] == existing
    assert all(x["source"] == SOURCE and x["evidence_tier"] == "E1_OFFLINE_REGISTRY_PRIOR"
               for x in data["packages"] + data["shared_objects"][1:])
    assert all(x["is_consensus_shared"] is False for x in data["shared_objects"][1:])
    assert merge_harvested_mainnet_objects(registry, harvested, targets, dry_run=False)["added"] == dict.fromkeys(preview["added"], 0)
    assert registry.read_bytes() == after


def test_missing_inputs_do_not_change_registry(tmp_path: Path) -> None:
    registry = tmp_path / "registry.json"
    _save(registry, {"network": "sui-mainnet", "packages": [], "shared_objects": []})
    before = registry.read_bytes()
    outcome = merge_harvested_mainnet_objects(registry, tmp_path / "no.json", tmp_path / "no.txt", dry_run=False)
    assert len(outcome["missing_sources"]) == 2
    assert registry.read_bytes() == before


def test_manifest_canonical_additional_and_e1_guard(tmp_path: Path) -> None:
    folder = tmp_path / "bigquery"
    folder.mkdir()
    canonical = folder / "dataset__table.json"
    _save(canonical, [{"id": 1}, {"id": 2}])
    extra = folder / "more.json"
    _save(extra, [{"id": 3}])
    sha = hashlib.sha256(canonical.read_bytes()).hexdigest()
    _save(tmp_path / "MANIFEST.json", {"bigquery": {
        "dataset.table": {"file": canonical.name, "rows_exported": 2, "sha256": sha},
        "dataset.failed": {"rows_exported": 0, "error": "not exported"},
    }})
    output = tmp_path / "seed.json"
    result = build_offline_bq_vector_seed_manifest(folder, output)
    assert result["evidence_tier"] == EVIDENCE
    assert result["ingestion_performed"] is False
    assert result["canonical_declared"] == 2
    assert result["canonical_present"] == 1
    assert result["canonical_missing"] == ["dataset.failed"]
    assert result["additional_files"] == 1
    assert result["total_rows"] == 3
    assert result["canonical_mismatches"] == []
    assert all(f["provenance"]["evidence_tier"] == EVIDENCE for f in result["files"])
    assert result["files"][0]["manifest_match"] is True
    first = output.read_bytes()
    assert build_offline_bq_vector_seed_manifest(folder, output) == result
    assert output.read_bytes() == first
    canonical.write_text('[{"id": 1}]', encoding="utf-8")
    mismatched = build_offline_bq_vector_seed_manifest(folder, output)
    assert mismatched["canonical_mismatches"] == ["dataset.table"]
    assert mismatched["evidence_tier"] == EVIDENCE


def test_manifest_rejects_non_row_json(tmp_path: Path) -> None:
    folder = tmp_path / "bigquery"
    folder.mkdir()
    _save(tmp_path / "MANIFEST.json", {"bigquery": {}})
    _save(folder / "bad.json", {"rows": []})
    with pytest.raises(ValueError, match="array of row objects"):
        build_offline_bq_vector_seed_manifest(folder, tmp_path / "seed.json")


def test_real_registry_is_valid_and_additions_are_not_mocked() -> None:
    data = json.loads((ROOT / "data/knowledge/sui_mainnet_live_registry.json").read_text(encoding="utf-8"))
    assert data["network"] == "sui-mainnet"
    assert data["total_packages"] == len(data["packages"])
    assert data["total_shared_objects"] == len(data["shared_objects"])
    for section, key in (("packages", "package_id"), ("shared_objects", "object_id")):
        added = [x for x in data[section] if x.get("source") == SOURCE]
        ids = [int(x[key], 16) for x in data[section]]
        assert len(ids) == len(set(ids))
        assert all(x["evidence_tier"] == "E1_OFFLINE_REGISTRY_PRIOR" for x in added)
        assert all(not any(bad in json.dumps(x).lower() for bad in ("mock", "belobog", "testnet")) for x in added)


def test_real_offline_manifest_is_only_e1_and_reconciles_backup() -> None:
    path = ROOT / "data/knowledge/sui_mainnet_offline_bq_vector_seed_manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    assert manifest["evidence_tier"] == EVIDENCE
    assert manifest["ingestion_performed"] is False
    assert (manifest["canonical_declared"], manifest["canonical_present"],
            manifest["additional_files"], manifest["total_files"], manifest["total_rows"]) == (97, 94, 20, 114, 74652)
    assert manifest["canonical_mismatches"] == []
    assert sum(row["row_count"] for row in manifest["files"] if row["classification"] == "canonical") == 57180
    assert all(row["provenance"]["evidence_tier"] == EVIDENCE for row in manifest["files"])
