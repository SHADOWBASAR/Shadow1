#!/usr/bin/env python3
"""PKG-90: Deterministic, fail-closed staging of :9005 patched control package manifests.

Computes SHA-256 digests over a local original Move package directory/file and its
minimal patched control counterpart, enforces `patched_package_digest != original_package_digest`,
and atomically writes `<data_root>/patched_controls/<target>/manifest.json` compatible with
`rust_controller::mission_filter::resolve_distinct_patched_control_digest`.

Security / SonarQube hygiene (`S8705`/`S8707`):
- Target names are validated through a constant-returning allowlist resolver.
- Filesystem paths are strictly normalized and contained under resolved roots.
- Zero external network calls, zero Mainnet transactions, zero DB mutations.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

ALLOWED_TARGETS: Dict[str, str] = {
    "aftermath": "aftermath",
    "bluefin": "bluefin",
    "bucket": "bucket",
    "cetus_clmm": "cetus_clmm",
    "deepbook": "deepbook",
    "flowx": "flowx",
    "haedal": "haedal",
    "kriya": "kriya",
    "navi_prime": "navi_prime",
    "nemo": "nemo",
    "pyth_oracle": "pyth_oracle",
    "scallop_protocol": "scallop_protocol",
    "suilend": "suilend",
    "turbos": "turbos",
    "typus": "typus",
    "volo": "volo",
    "wormhole_bridge": "wormhole_bridge",
    "x_oracle": "x_oracle",
    "calibration_checked_shlw": "calibration_checked_shlw",
}

DEFAULT_CHECKPOINT = 341_905_794
SOURCE_SUFFIXES = frozenset({".move"})
BYTECODE_SUFFIXES = frozenset({".mv"})
ARTIFACT_SUFFIXES = SOURCE_SUFFIXES | BYTECODE_SUFFIXES | frozenset({".toml", ".json"})


def resolve_allowed_target(raw_target: str) -> str:
    key = (raw_target or "").strip().lower()
    if key not in ALLOWED_TARGETS:
        raise ValueError(f"unsupported_target:{key}")
    return ALLOWED_TARGETS[key]


def compute_artifact_tree_sha256(path: Path) -> str:
    """Deterministically hashes either a single file or all Move/bytecode files in a directory."""
    resolved = path.resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"artifact_not_found:{resolved}")
    hasher = hashlib.sha256()
    if resolved.is_file():
        hasher.update(resolved.name.encode("utf-8"))
        hasher.update(b"\x00")
        hasher.update(resolved.read_bytes())
        return "0x" + hasher.hexdigest()

    files = sorted(
        p for p in resolved.rglob("*")
        if p.is_file() and p.suffix in {".move", ".mv", ".toml", ".json"}
    )
    if not files:
        raise ValueError(f"empty_package_dir:{resolved}")
    for fp in files:
        rel = fp.relative_to(resolved).as_posix()
        hasher.update(rel.encode("utf-8"))
        hasher.update(b"\x00")
        hasher.update(fp.read_bytes())
        hasher.update(b"\n")
    return "0x" + hasher.hexdigest()


def _artifact_files(path: Path) -> dict[str, Path]:
    resolved = path.resolve()
    if not resolved.exists():
        raise FileNotFoundError(f"artifact_not_found:{resolved}")
    if resolved.is_file():
        return {resolved.name: resolved}
    files = sorted(
        p for p in resolved.rglob("*")
        if p.is_file() and p.suffix in ARTIFACT_SUFFIXES
    )
    if not files:
        raise ValueError(f"empty_package_dir:{resolved}")
    return {p.relative_to(resolved).as_posix(): p for p in files}


def compute_source_bytecode_diff(original_path: Path, patched_path: Path) -> dict[str, Any]:
    """Return content evidence for a real source/bytecode change, never a label-only diff."""
    original_files = _artifact_files(original_path)
    patched_files = _artifact_files(patched_path)
    original_hashes = {
        name: hashlib.sha256(file_path.read_bytes()).hexdigest()
        for name, file_path in original_files.items()
    }
    patched_hashes = {
        name: hashlib.sha256(file_path.read_bytes()).hexdigest()
        for name, file_path in patched_files.items()
    }
    changed = []
    for name in sorted(set(original_hashes) | set(patched_hashes)):
        before = original_hashes.get(name)
        after = patched_hashes.get(name)
        if before == after:
            continue
        suffix = Path(name).suffix
        changed.append(
            {
                "path": name,
                "kind": "source" if suffix in SOURCE_SUFFIXES else "bytecode" if suffix in BYTECODE_SUFFIXES else "metadata",
                "original_sha256": before,
                "patched_sha256": after,
            }
        )
    def _content_delta(suffixes: frozenset[str]) -> bool:
        before = sorted(
            digest for name, digest in original_hashes.items() if Path(name).suffix in suffixes
        )
        after = sorted(
            digest for name, digest in patched_hashes.items() if Path(name).suffix in suffixes
        )
        return before != after

    source_changed = _content_delta(SOURCE_SUFFIXES)
    bytecode_changed = _content_delta(BYTECODE_SUFFIXES)
    return {
        "changed_files": changed,
        "source_changed": source_changed,
        "bytecode_changed": bytecode_changed,
        "metadata_only_changed": bool(changed) and not (source_changed or bytecode_changed),
        "real_source_or_bytecode_diff": source_changed or bytecode_changed,
    }


def _control_manifest_path(data_root: Path, target: str) -> Path:
    base_root = data_root.resolve()
    ctrl_dir = (base_root / "patched_controls" / target).resolve()
    if not ctrl_dir.is_relative_to(base_root):
        raise ValueError("path_traversal_rejected")
    return ctrl_dir / "manifest.json"


def _write_control_manifest(manifest_path: Path, manifest: Mapping[str, Any]) -> None:
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(dict(manifest), indent=2, sort_keys=True) + "\n"
    fd, tmp_name = tempfile.mkstemp(
        prefix=".manifest_", suffix=".tmp", dir=str(manifest_path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, manifest_path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def _invalidate_control_manifest(
    manifest_path: Path, manifest: Mapping[str, Any]
) -> dict[str, Any]:
    """Invalidate the consumer path even when writing the blocked receipt fails.

    A stale positive manifest is moved aside atomically if the normal blocked
    manifest cannot be written. Consumers resolve only ``manifest.json`` and
    therefore cannot mistake the quarantined artifact for a current control.
    """
    try:
        _write_control_manifest(manifest_path, manifest)
        return {
            "manifest_invalidated": True,
            "manifest_invalidation_mode": "blocked_manifest",
            "consumer_fail_closed": True,
            "stale_positive_manifest_remaining": False,
        }
    except OSError as exc:
        result: dict[str, Any] = {
            "manifest_invalidated": False,
            "manifest_invalidation_mode": "failed",
            "manifest_invalidation_error": f"{type(exc).__name__}: {exc}",
            "consumer_fail_closed": False,
            "stale_positive_manifest_remaining": True,
        }

    quarantine_path = manifest_path.with_name(manifest_path.name + ".invalid")
    try:
        if manifest_path.exists():
            os.replace(manifest_path, quarantine_path)
            result.update({
                "manifest_invalidated": True,
                "manifest_invalidation_mode": "quarantined_stale_manifest",
                "stale_manifest_quarantine_path": str(quarantine_path),
            })
        else:
            result["manifest_invalidation_mode"] = "consumer_manifest_absent"
    except OSError as exc:
        result["manifest_quarantine_error"] = f"{type(exc).__name__}: {exc}"

    try:
        consumer_path_absent = not manifest_path.exists()
    except OSError as exc:
        consumer_path_absent = False
        result["manifest_consumer_check_error"] = f"{type(exc).__name__}: {exc}"
    result["consumer_fail_closed"] = consumer_path_absent
    result["stale_positive_manifest_remaining"] = not consumer_path_absent
    result["consumer_must_reject"] = not consumer_path_absent
    return result


def _artifact_identity(
    *, target: str, checkpoint: int, original_digest: str, patched_digest: str
) -> str:
    payload = "\0".join((target, str(checkpoint), original_digest, patched_digest))
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _blocked_manifest(
    *, target: str, checkpoint: int, reason: str, status: str = "blocked"
) -> dict[str, Any]:
    # Deliberately no original/patched package digest: the existing Rust reader
    # must not be able to promote a stale or dummy value to a valid control.
    return {
        "schema_version": "pkg90_patched_control_v1",
        "status": status,
        "target": target,
        "checkpoint": int(checkpoint),
        "distinct_from_unpatched": False,
        "source_or_bytecode_diff_verified": False,
        "reason": reason,
        "fork_port": 9005,
        "staged_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "mainnet_transaction_count": 0,
    }


def _stage_patched_control_manifest_impl(
    *,
    target: str,
    original_path: Path,
    patched_path: Path,
    data_root: Path,
    checkpoint: int = DEFAULT_CHECKPOINT,
    original_package_digest: Optional[str] = None,
    calibration_only: bool = False,
) -> Dict[str, object]:
    safe_target = resolve_allowed_target(target)
    if checkpoint <= 0:
        raise ValueError("checkpoint_must_be_positive")

    orig_digest = (
        original_package_digest.strip().lower()
        if original_package_digest and original_package_digest.strip()
        else compute_artifact_tree_sha256(original_path)
    )
    computed_orig_digest = compute_artifact_tree_sha256(original_path)
    patched_digest = compute_artifact_tree_sha256(patched_path)

    if computed_orig_digest == patched_digest or orig_digest == patched_digest:
        raise ValueError(
            "fail_closed_identical_control_digest: patched_package_digest equals original_package_digest"
        )
    diff_evidence = compute_source_bytecode_diff(original_path, patched_path)
    if not diff_evidence["real_source_or_bytecode_diff"]:
        raise ValueError(
            "fail_closed_no_source_or_bytecode_diff: metadata-only changes are not a patched control"
        )

    manifest_path = _control_manifest_path(data_root, safe_target)

    manifest: Dict[str, object] = {
        "schema_version": "pkg90_patched_control_v1",
        "status": "staged_and_verified",
        "target": safe_target,
        "checkpoint": int(checkpoint),
        "original_package_digest": orig_digest,
        "patched_package_digest": patched_digest,
        "original_artifact_tree_digest": computed_orig_digest,
        "patched_artifact_tree_digest": patched_digest,
        "distinct_from_unpatched": True,
        "source_or_bytecode_diff_verified": True,
        "artifact_identity": _artifact_identity(
            target=safe_target,
            checkpoint=checkpoint,
            original_digest=computed_orig_digest,
            patched_digest=patched_digest,
        ),
        "diff_evidence": diff_evidence,
        "calibration_only": bool(calibration_only),
        "fork_port": 9005,
        "staged_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }

    _write_control_manifest(manifest_path, manifest)

    manifest["manifest_path"] = str(manifest_path)
    return manifest


def stage_patched_control_manifest(
    *,
    target: str,
    original_path: Path,
    patched_path: Path,
    data_root: Path,
    checkpoint: int = DEFAULT_CHECKPOINT,
    original_package_digest: Optional[str] = None,
    calibration_only: bool = False,
) -> Dict[str, object]:
    """Stage one control and invalidate any prior positive manifest on failure."""
    safe_target = resolve_allowed_target(target)
    try:
        return _stage_patched_control_manifest_impl(
            target=safe_target,
            original_path=original_path,
            patched_path=patched_path,
            data_root=data_root,
            checkpoint=checkpoint,
            original_package_digest=original_package_digest,
            calibration_only=calibration_only,
        )
    except (OSError, ValueError) as exc:
        manifest_path = _control_manifest_path(data_root, safe_target)
        _invalidate_control_manifest(
            manifest_path,
            _blocked_manifest(
                target=safe_target,
                checkpoint=checkpoint,
                reason=str(exc),
            ),
        )
        raise


REQUIRED_CONTROL_TARGETS = ("cetus_clmm", "scallop_protocol", "suilend")


def stage_patched_control_batch(
    *,
    original_paths: Mapping[str, Path],
    patched_paths: Mapping[str, Path],
    data_root: Path,
    checkpoint: int = DEFAULT_CHECKPOINT,
) -> dict[str, Any]:
    """Stage the three required local controls with per-target fail-closed reports.

    Missing or identical pairs are reported as blocked and never receive a
    positive manifest. The caller supplies the temporary/local paths; this
    function performs no network or chain writes.
    """
    reports: dict[str, Any] = {}
    for target in REQUIRED_CONTROL_TARGETS:
        original = original_paths.get(target)
        patched = patched_paths.get(target)
        manifest_path = _control_manifest_path(data_root, target)

        def _blocked(reason: str) -> None:
            report = {
                "status": "blocked",
                "distinct_from_unpatched": False,
                "source_or_bytecode_diff_verified": False,
                "reason": reason,
                "manifest_path": str(manifest_path),
            }
            report.update(_invalidate_control_manifest(
                manifest_path,
                _blocked_manifest(target=target, checkpoint=checkpoint, reason=reason),
            ))
            reports[target] = report

        if original is None or patched is None:
            _blocked("missing_original_or_patched_control_pair")
            continue
        try:
            # Invalidate a previous positive artifact before doing any new work.
            # A crash or validation failure therefore cannot leave it current.
            _write_control_manifest(
                manifest_path,
                _blocked_manifest(
                    target=target,
                    checkpoint=checkpoint,
                    reason="batch_staging_in_progress",
                    status="staging",
                ),
            )
            staged = stage_patched_control_manifest(
                target=target,
                original_path=original,
                patched_path=patched,
                data_root=data_root,
                checkpoint=checkpoint,
            )
            if Path(str(staged["manifest_path"])).resolve() != manifest_path.resolve():
                raise ValueError("fail_closed_manifest_path_identity_mismatch")
            loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
            if not isinstance(loaded, dict):
                raise ValueError("fail_closed_manifest_not_an_object")
            original_digest = compute_artifact_tree_sha256(original)
            patched_digest = compute_artifact_tree_sha256(patched)
            expected_identity = _artifact_identity(
                target=target,
                checkpoint=checkpoint,
                original_digest=original_digest,
                patched_digest=patched_digest,
            )
            expected = {
                "schema_version": "pkg90_patched_control_v1",
                "status": "staged_and_verified",
                "target": target,
                "checkpoint": int(checkpoint),
                "original_package_digest": original_digest,
                "original_artifact_tree_digest": original_digest,
                "patched_package_digest": patched_digest,
                "patched_artifact_tree_digest": patched_digest,
                "artifact_identity": expected_identity,
            }
            if any(loaded.get(key) != value for key, value in expected.items()):
                raise ValueError("fail_closed_manifest_artifact_identity_mismatch")
            if (
                loaded.get("distinct_from_unpatched") is not True
                or loaded.get("source_or_bytecode_diff_verified") is not True
                or original_digest == patched_digest
                or not compute_source_bytecode_diff(original, patched)[
                    "real_source_or_bytecode_diff"
                ]
            ):
                raise ValueError("fail_closed_manifest_content_evidence_mismatch")
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            _blocked(str(exc))
            continue
        reports[target] = {
            "status": "staged_and_verified",
            "distinct_from_unpatched": True,
            "manifest_path": str(manifest_path),
            "original_package_digest": original_digest,
            "patched_package_digest": patched_digest,
            "artifact_identity": expected_identity,
            "source_or_bytecode_diff_verified": True,
            "consumer_fail_closed": True,
            "stale_positive_manifest_remaining": False,
        }
    all_staged = all(
        report.get("status") == "staged_and_verified" for report in reports.values()
    )
    return {
        "status": "staged_and_verified" if all_staged else "blocked",
        "targets": reports,
        "all_required_staged": all_staged,
        "consumer_fail_closed": all(
            report.get("consumer_fail_closed") is True for report in reports.values()
        ),
        "mainnet_transaction_count": 0,
    }


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Stage fail-closed :9005 patched control manifest (PKG-90).")
    parser.add_argument("--target", required=True, help="Allowlisted Sui target slug.")
    parser.add_argument("--original-path", required=True, type=Path, help="Original Move package/file.")
    parser.add_argument("--patched-path", required=True, type=Path, help="Patched control Move package/file.")
    parser.add_argument("--data-root", required=True, type=Path, help="SHADOW data root directory.")
    parser.add_argument("--checkpoint", type=int, default=DEFAULT_CHECKPOINT)
    parser.add_argument("--original-digest", default=None, help="Optional pinned 0x... unpatched digest.")
    parser.add_argument("--calibration-only", action="store_true")
    args = parser.parse_args(argv)

    result = stage_patched_control_manifest(
        target=args.target,
        original_path=args.original_path,
        patched_path=args.patched_path,
        data_root=args.data_root,
        checkpoint=args.checkpoint,
        original_package_digest=args.original_digest,
        calibration_only=args.calibration_only,
    )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
