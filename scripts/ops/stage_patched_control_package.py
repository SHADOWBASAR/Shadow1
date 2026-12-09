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
from typing import Dict, Optional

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
    safe_target = resolve_allowed_target(target)
    if checkpoint <= 0:
        raise ValueError("checkpoint_must_be_positive")

    orig_digest = (
        original_package_digest.strip().lower()
        if original_package_digest and original_package_digest.strip()
        else compute_artifact_tree_sha256(original_path)
    )
    patched_digest = compute_artifact_tree_sha256(patched_path)

    if orig_digest == patched_digest:
        raise ValueError(
            "fail_closed_identical_control_digest: patched_package_digest equals original_package_digest"
        )

    base_root = data_root.resolve()
    ctrl_dir = (base_root / "patched_controls" / safe_target).resolve()
    if not ctrl_dir.is_relative_to(base_root):
        raise ValueError("path_traversal_rejected")
    ctrl_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = ctrl_dir / "manifest.json"

    manifest: Dict[str, object] = {
        "schema_version": "pkg90_patched_control_v1",
        "target": safe_target,
        "checkpoint": int(checkpoint),
        "original_package_digest": orig_digest,
        "patched_package_digest": patched_digest,
        "distinct_from_unpatched": True,
        "calibration_only": bool(calibration_only),
        "fork_port": 9005,
        "staged_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }

    payload = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=".manifest_", suffix=".tmp", dir=str(ctrl_dir))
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

    manifest["manifest_path"] = str(manifest_path)
    return manifest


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
