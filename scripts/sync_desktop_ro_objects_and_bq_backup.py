"""Defensive, local-only reconciliation of read-only Sui objects and offline BQ exports.

No network calls, DB handles, or vector ingestion: the manifest is an E1 prior only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

ID_RE = re.compile(r"0x[0-9a-fA-F]{1,64}\Z")
BLOCKED_RE = re.compile(r"mock|test(?:net|ing)?|belobog|dummy|fixture|simulat|synthetic", re.I)
TXT_RE = re.compile(r"^(0x[0-9a-fA-F]{1,64})\s*\|\s*Version:\s*(\d+)\s*\|\s*(\S.*)$")
SOURCE = "shadow_scp_ro_registry"
EVIDENCE = "E1_OFFLINE_BQ_PRIOR"


def _id(value: Any) -> str | None:
    if not isinstance(value, str) or not ID_RE.fullmatch(value.strip()):
        return None
    return "0x" + value.strip()[2:].lower().zfill(64)


def _safe(*values: Any) -> bool:
    return all(isinstance(value, str) and not BLOCKED_RE.search(value) for value in values)


REPO_ROOT = Path(__file__).resolve().parents[1]


def _safe_local_path(raw_path: str | Path, allow_home_ro: bool = False) -> Path:
    if ".." in Path(raw_path).parts:
        raise ValueError("Parent traversal not allowed")
    real = os.path.realpath(os.path.expanduser(os.fspath(raw_path)))
    repo_root = os.path.realpath(str(REPO_ROOT))
    tmp_root = os.path.realpath(tempfile.gettempdir())
    home_ro = os.path.realpath(str(Path.home() / "Desktop" / "shadow_scp_ro"))
    in_repo = real == repo_root or real.startswith(repo_root + os.sep)
    in_tmp = real == tmp_root or real.startswith(tmp_root + os.sep)
    in_home_ro = allow_home_ro and (real == home_ro or real.startswith(home_ro + os.sep))
    if not (in_repo or in_tmp or in_home_ro):
        raise ValueError(f"Refusing path outside workspace/sandbox roots: {real}")
    return Path(real)


def _json(path: Path) -> Any:
    return json.loads(_safe_local_path(path, allow_home_ro=True).read_text(encoding="utf-8-sig"))


def merge_harvested_mainnet_objects(
    registry_path: str | Path,
    harvested_json_path: str | Path,
    target_list_path: str | Path,
    dry_run: bool = True,
) -> dict[str, Any]:
    """Add only corroborated, typed root objects and labelled package IDs.

    Dynamic fields and roots absent from harvested objects are never promoted to
    shared objects; oracle roots are identified separately by their root label.
    Existing records are preserved byte-for-byte within the JSON structure.
    """
    registry_path = _safe_local_path(registry_path)
    harvested_json_path = _safe_local_path(harvested_json_path, allow_home_ro=True)
    target_list_path = _safe_local_path(target_list_path, allow_home_ro=True)
    registry = _json(registry_path)
    if registry.get("network") != "sui-mainnet":
        raise ValueError("Registry must declare sui-mainnet")
    if not all(isinstance(registry.get(key), list) for key in ("packages", "shared_objects")):
        raise ValueError("Invalid registry collections")
    counts = {"packages": 0, "shared_objects": 0, "oracles": 0}
    missing = [str(p) for p in (harvested_json_path, target_list_path) if not p.is_file()]
    if missing:
        return {"dry_run": dry_run, "missing_sources": missing, "added": counts}

    harvested = _json(harvested_json_path)
    if not isinstance(harvested, dict):
        raise ValueError("Invalid harvested JSON")
    # TXT supplies a second, independent record of object ID, version and type.
    txt_objects: dict[str, tuple[int, str]] = {}
    for line in target_list_path.read_text(encoding="utf-8-sig").splitlines():
        match = TXT_RE.fullmatch(line.strip())
        if match and (key := _id(match[1])) and _safe(match[3]):
            txt_objects[key] = (int(match[2]), match[3])

    package_ids = {_id(x.get("package_id")) for x in registry["packages"] if isinstance(x, dict)}
    object_ids = {_id(x.get("object_id")) for x in registry["shared_objects"] if isinstance(x, dict)}
    for item in harvested.get("target_packages", []):
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            continue
        name, raw_id = item
        package_id = _id(raw_id)
        if not package_id or not _safe(name) or package_id in package_ids:
            continue
        protocol = re.sub(r"[^a-zA-Z0-9]+", "_", name).strip("_")
        registry["packages"].append({
            "protocol": protocol,
            "package_id": package_id,
            "channel": "Berechtigung",
            "source": SOURCE,
            "evidence_tier": "E1_OFFLINE_REGISTRY_PRIOR",
        })
        package_ids.add(package_id)
        counts["packages"] += 1

    objects: dict[str, tuple[int, str]] = {}
    for entry in harvested.get("objects", []):
        if not isinstance(entry, dict) or not (key := _id(entry.get("address"))):
            continue
        obj_type = entry.get("asMoveObject", {}).get("contents", {}).get("type", {}).get("repr")
        version = entry.get("version")
        if (isinstance(version, int) and version > 0 and isinstance(obj_type, str)
                and _safe(obj_type) and not obj_type.lower().startswith("dynamic_field")):
            objects[key] = (version, obj_type)
    for item in harvested.get("root_objects", []):
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            continue
        name, raw_id = item
        key = _id(raw_id)
        if not key or key in object_ids or not _safe(name) or key not in objects or key not in txt_objects:
            continue
        version, obj_type = objects[key]
        txt_version, txt_type = txt_objects[key]
        if version != txt_version or obj_type != txt_type or not _safe(obj_type):
            continue
        oracle = "oracle" in name.lower() or "pyth" in name.lower() or "supra" in name.lower()
        protocol = obj_type.split("::", 1)[0]
        registry["shared_objects"].append({
            "name": name,
            "protocol": protocol,
            "object_id": key,
            "type_tag": obj_type,
            "version": version,
            # A Move object and its type do not by themselves prove consensus sharing.
            "is_consensus_shared": False,
            "channel": "Zeit" if oracle else "Position",
            "econ_type": "ORACLE_OBJECT" if oracle else "ROOT_OBJECT",
            "source": SOURCE,
            "evidence_tier": "E1_OFFLINE_REGISTRY_PRIOR",
        })
        object_ids.add(key)
        counts["shared_objects"] += 1
        counts["oracles"] += int(oracle)

    if not dry_run and (counts["packages"] or counts["shared_objects"]):
        registry["total_packages"] = len(registry["packages"])
        registry["total_shared_objects"] = len(registry["shared_objects"])
        real_reg = os.path.realpath(os.fspath(registry_path))
        repo_base = os.path.realpath(str(REPO_ROOT))
        tmp_base = os.path.realpath(tempfile.gettempdir())
        if not (real_reg.startswith(repo_base + os.sep) or real_reg.startswith(tmp_base + os.sep)):
            raise ValueError("Refusing registry write outside workspace/temp roots")
        with open(real_reg, "w", encoding="utf-8") as reg_out:
            reg_out.write(json.dumps(registry, ensure_ascii=False, indent=2) + "\n")
    return {"dry_run": dry_run, "missing_sources": [], "added": counts}


def build_offline_bq_vector_seed_manifest(
    bq_backup_dir: str | Path, output_manifest_path: str | Path,
) -> dict[str, Any]:
    """Inventory verified JSON arrays without opening Kuzu or assigning E2/E3 status."""
    bq_backup_dir = _safe_local_path(bq_backup_dir)
    output_manifest_path = _safe_local_path(output_manifest_path)
    source_manifest = _json(bq_backup_dir.parent / "MANIFEST.json")
    canonical = source_manifest["bigquery"]
    if not isinstance(canonical, dict):
        raise ValueError("Invalid canonical BQ manifest")
    by_file = {entry["file"]: name for name, entry in canonical.items() if isinstance(entry, dict) and entry.get("file")}
    expected_absent = {
        f"{name.replace('.', '__')}.json": name
        for name, entry in canonical.items()
        if isinstance(entry, dict) and not entry.get("file")
    }
    files: list[dict[str, Any]] = []
    for path in sorted(bq_backup_dir.glob("*.json")):
        raw = path.read_bytes()
        rows = json.loads(raw.decode("utf-8-sig"))
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError(f"Expected JSON array of row objects: {path.name}")
        name = by_file.get(path.name)
        failed_export = expected_absent.get(path.name)
        entry: dict[str, Any] = {
            "file": path.name,
            "classification": "canonical" if name else "additional",
            "row_count": len(rows),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "provenance": {"source": "data/cloud_results_backup/bigquery", "evidence_tier": EVIDENCE},
        }
        if failed_export:
            entry["related_failed_export"] = failed_export
        if name:
            entry["table"] = name
            reference = canonical[name]
            entry["manifest_rows_exported"] = reference["rows_exported"]
            entry["manifest_match"] = (entry["row_count"] == reference["rows_exported"]
                                       and entry["sha256"] == reference["sha256"])
        files.append(entry)
    present = {entry["table"] for entry in files if entry["classification"] == "canonical"}
    missing = sorted(set(canonical) - present)
    result = {
        "schema_version": 1,
        "evidence_tier": EVIDENCE,
        "consumer": "edge_memory/kuzu_cpg_engine.py::ingest_bigquery_and_corpus_vectors",
        "ingestion_performed": False,
        "canonical_declared": len(canonical),
        "canonical_present": len(present),
        "canonical_missing": missing,
        "canonical_mismatches": [x["table"] for x in files if x["classification"] == "canonical" and not x["manifest_match"]],
        "additional_files": len(files) - len(present),
        "total_files": len(files),
        "total_rows": sum(x["row_count"] for x in files),
        "files": files,
    }
    output_manifest_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Default: inspect only; never write the registry")
    mode.add_argument("--apply-registry", action="store_true", help="Add corroborated IDs to the local registry")
    parser.add_argument("--registry", type=Path, default=Path("data/knowledge/sui_mainnet_live_registry.json"))
    parser.add_argument("--desktop-registry", type=Path, default=Path.home() / "Desktop/shadow_scp_ro/registry")
    parser.add_argument("--bq-backup-dir", type=Path, default=Path("data/cloud_results_backup/bigquery"))
    parser.add_argument("--output-manifest", type=Path, default=None,
                        help="Optional manifest output; omit to keep the default dry-run write-free")
    args = parser.parse_args()
    summary = merge_harvested_mainnet_objects(
        args.registry, args.desktop_registry / "harvested_mainnet_objects.json",
        args.desktop_registry / "movy_target_objects_list.txt", dry_run=not args.apply_registry,
    )
    if args.output_manifest is not None:
        manifest = build_offline_bq_vector_seed_manifest(args.bq_backup_dir, args.output_manifest)
        summary["bq_manifest"] = {k: manifest[k] for k in (
            "canonical_declared", "canonical_present", "additional_files", "total_files", "total_rows", "canonical_mismatches")}
    else:
        # Default CLI is strictly read-only: report no seed file as delivered.
        summary["bq_manifest"] = {"generated": False, "reason": "pass --output-manifest to write an E1 seed"}
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
