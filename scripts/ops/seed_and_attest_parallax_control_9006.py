#!/usr/bin/env python3
"""WP-4 (PKG-132): Verify object seeding & produce live gRPC GetObject attestation for PARALLAX :9002 vs :9006.

Fail-closed design:
- Never modifies sui-fork's internal `seed_manifest.json` schema.
- Compiles the staged patched Move control source (default `patched_shlw/math_u256.move`) with
  `sui move build --dump-bytecode-as-base64`, verifies `0xA11CEB0B` magic (`b"\\xa1\\x1c\\xeb\\x0b"`),
  and computes SHA-256 of the compiled bytecode.
- Queries live gRPC `GetObject` on BOTH `:9002` (unpatched mainnet checkpoint) and `:9006`
  (patched negative-control fork), hashes the live returned Move bytecode (sorted `package_modules`)
  or object `contents`, checks `0xA11CEB0B` magic on every returned module, and proves whether
  `digest_9002 != digest_9006`.
- Emits `/srv/shadow/prod/ipc/parallax_9006_patch_attestation.json` atomically.
- Never fabricates E2/E3 or `distinct_patched_state=True` when both forks return identical state.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from scripts.ops import verify_e2_ptb_on_parallax_9005 as verifier

MOVE_BYTECODE_MAGIC = b"\xa1\x1c\xeb\x0b"
DEFAULT_UNPATCHED_RPC = "127.0.0.1:9002"
DEFAULT_PATCHED_RPC = "127.0.0.1:9006"
DEFAULT_ATTESTATION_OUT = Path("/srv/shadow/prod/ipc/parallax_9006_patch_attestation.json")
DEFAULT_PATCHED_MOVE_SOURCE = Path("/srv/shadow/prod/ref_controls/patched_shlw/math_u256.move")
DEFAULT_SHARED_CATALOG = Path("/srv/shadow/prod/ipc/shared_objects_catalog.json")
DEFAULT_HYDRATION_RECEIPT = Path("/srv/shadow/prod/ipc/grpc_hydration_receipt.json")


def _normalize_endpoint(endpoint: str) -> str:
    return verifier.validate_local_endpoint(endpoint)


def _norm_object_id(oid: str) -> str | None:
    s = str(oid or "").strip()
    if not s.startswith("0x") or len(s) < 3:
        return None
    try:
        return "0x" + verifier.decode_sui_address_32(s).hex()
    except Exception:
        return None


def compile_patched_move_control(
    move_source_path: Path,
    *,
    package_name: str = "cal",
    address_alias: str = "cal",
    module_filename: str | None = None,
) -> dict[str, Any]:
    """Compile a Move control source file and return SHA-256 + `0xA11CEB0B` magic check."""
    if not move_source_path.is_file():
        return {
            "compiled": False,
            "error": f"move_source_not_found:{move_source_path}",
            "expected_patch_digest": None,
            "magic_0xa11ceb0b_ok": False,
            "module_count": 0,
        }
    src_text = move_source_path.read_text(encoding="utf-8")
    mod_file = module_filename or move_source_path.name
    with tempfile.TemporaryDirectory(prefix="shadow_wp4_cal_") as td:
        pkg_dir = Path(td)
        (pkg_dir / "sources").mkdir(parents=True, exist_ok=True)
        (pkg_dir / "Move.toml").write_text(
            f'[package]\nname = "{package_name}"\nedition = "2024.beta"\n'
            f'[addresses]\n{address_alias} = "0x0"\n',
            encoding="utf-8",
        )
        (pkg_dir / "sources" / mod_file).write_text(src_text, encoding="utf-8")
        try:
            out = subprocess.check_output(
                ["sui", "move", "build", "--dump-bytecode-as-base64"],
                cwd=td,
                stderr=subprocess.STDOUT,
                text=True,
                timeout=60,
            )
        except Exception as exc:
            return {
                "compiled": False,
                "error": f"sui_move_build_failed:{type(exc).__name__}:{exc}",
                "expected_patch_digest": None,
                "magic_0xa11ceb0b_ok": False,
                "module_count": 0,
            }
    json_line = ""
    for line in reversed(out.splitlines()):
        stripped = line.strip()
        if stripped.startswith("{") and stripped.endswith("}"):
            json_line = stripped
            break
    if not json_line:
        return {
            "compiled": False,
            "error": "missing_bytecode_json_output",
            "expected_patch_digest": None,
            "magic_0xa11ceb0b_ok": False,
            "module_count": 0,
        }
    payload = json.loads(json_line)
    raw_modules = [base64.b64decode(m) for m in payload.get("modules", [])]
    magic_ok = bool(raw_modules) and all(m[:4] == MOVE_BYTECODE_MAGIC for m in raw_modules)
    hasher = hashlib.sha256()
    for mod in raw_modules:
        hasher.update(len(mod).to_bytes(4, "little"))
        hasher.update(mod)
    return {
        "compiled": True,
        "source_path": str(move_source_path),
        "module_count": len(raw_modules),
        "total_bytes": sum(len(m) for m in raw_modules),
        "magic_0xa11ceb0b_ok": magic_ok,
        "expected_patch_digest": hasher.hexdigest(),
        "sui_package_digest_hex": bytes(payload.get("digest") or []).hex(),
    }


def collect_active_object_ids(
    catalog_paths: Sequence[Path],
    *,
    extra_ids: Sequence[str] = (),
) -> list[str]:
    """Collect deduplicated normalized Sui object IDs from catalogs, hydration receipts, and backups."""
    found: set[str] = set()
    for oid in extra_ids:
        norm = _norm_object_id(oid)
        if norm:
            found.add(norm)

    def _walk(node: Any) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if k in ("object_id", "package_id", "published_package_id") and isinstance(v, str):
                    norm = _norm_object_id(v)
                    if norm:
                        found.add(norm)
                elif k in ("addresses", "object_ids") and isinstance(v, list):
                    for item in v:
                        if isinstance(item, str):
                            norm = _norm_object_id(item)
                            if norm:
                                found.add(norm)
                else:
                    _walk(v)
        elif isinstance(node, list):
            for item in node:
                _walk(item)

    for path in catalog_paths:
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        _walk(data)
    return sorted(found)


def check_seeding_coverage(
    unpatched_client: Any,
    patched_client: Any,
    object_ids: Sequence[str],
) -> dict[str, Any]:
    """Probe `GetObject` on both forks for active protocol object IDs."""
    present_9002 = 0
    present_9006 = 0
    missing_9002: list[str] = []
    missing_9006: list[str] = []
    divergent_objects: list[dict[str, Any]] = []
    for oid in object_ids:
        o2 = unpatched_client.get_object(oid)
        o6 = patched_client.get_object(oid)
        f2 = bool(o2.get("found"))
        f6 = bool(o6.get("found"))
        if f2:
            present_9002 += 1
        else:
            missing_9002.append(oid)
        if f6:
            present_9006 += 1
        else:
            missing_9006.append(oid)
        if f2 != f6 or (f2 and f6 and o2.get("digest") != o6.get("digest")):
            divergent_objects.append(
                {
                    "object_id": oid,
                    "found_9002": f2,
                    "found_9006": f6,
                    "digest_9002": o2.get("digest"),
                    "digest_9006": o6.get("digest"),
                    "object_type_9006": o6.get("object_type"),
                }
            )
    return {
        "checked_count": len(object_ids),
        "present_9002": present_9002,
        "present_9006": present_9006,
        "missing_9002_count": len(missing_9002),
        "missing_9006_count": len(missing_9006),
        "missing_9002_sample": missing_9002[:20],
        "missing_9006_sample": missing_9006[:20],
        "divergent_objects": divergent_objects[:20],
    }


def _fork_version_guard(
    info_9002: Mapping[str, Any], info_9006: Mapping[str, Any]
) -> dict[str, Any]:
    """Require both live attestations to describe the same checkpoint/epoch."""
    def _positive_checkpoint(value: Any) -> int | None:
        if isinstance(value, bool):
            return None
        if isinstance(value, int):
            return value if value > 0 else None
        if isinstance(value, str):
            cleaned = value.strip()
            if cleaned and cleaned.isascii() and cleaned.isdigit():
                parsed = int(cleaned, 10)
                return parsed if parsed > 0 else None
        return None

    checkpoint_9002 = _positive_checkpoint(info_9002.get("checkpoint_height"))
    checkpoint_9006 = _positive_checkpoint(info_9006.get("checkpoint_height"))
    epoch_9002 = info_9002.get("epoch")
    epoch_9006 = info_9006.get("epoch")

    checkpoint_match = (
        checkpoint_9002 is not None
        and checkpoint_9006 is not None
        and checkpoint_9002 == checkpoint_9006
    )
    epoch_match = (
        epoch_9002 == epoch_9006
        if epoch_9002 is not None and epoch_9006 is not None
        else True
    )
    compatible = bool(checkpoint_match and epoch_match)
    if compatible:
        reason = "FORK_VERSION_CHECKED"
    elif not checkpoint_match:
        reason = "CHECKPOINT_MISMATCH_OR_MISSING"
    else:
        reason = "EPOCH_MISMATCH"
    return {
        "compatible": compatible,
        "checkpoint_match": bool(checkpoint_match),
        "epoch_match": bool(epoch_match),
        "checkpoint_9002": checkpoint_9002,
        "checkpoint_9006": checkpoint_9006,
        "epoch_9002": epoch_9002,
        "epoch_9006": epoch_9006,
        "reason": reason,
    }


def attest_parallax_control_pair(
    unpatched_client: Any,
    patched_client: Any,
    *,
    target_pkg_id: str,
    expected_patch_digest: str | None = None,
    patched_pkg_id: str | None = None,
    upgrade_cap_id: str | None = None,
    allow_local_checkpoint_advance: bool = False,
    max_local_checkpoint_delta: int = 16,
    object_ids: Sequence[str] = (),
    compiled_patch_info: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Perform live gRPC GetObject bytecode-digest attestation between :9002 and :9006."""
    proof = verifier.verify_live_patched_control_digest(
        unpatched_client,
        patched_client,
        target_pkg_id,
        expected_patch_digest=expected_patch_digest,
        patched_pkg_id=patched_pkg_id,
        upgrade_cap_id=upgrade_cap_id,
        allow_local_checkpoint_advance=allow_local_checkpoint_advance,
        max_local_checkpoint_delta=max_local_checkpoint_delta,
    )
    version_guard = proof.get("version_guard") or _fork_version_guard(
        unpatched_client.get_service_info(), patched_client.get_service_info()
    )
    distinct_patched_state = bool(
        proof.get("distinct_patched_state") and version_guard["compatible"]
    )

    seeding = (
        check_seeding_coverage(unpatched_client, patched_client, object_ids)
        if object_ids
        else {"checked_count": 0}
    )

    return {
        "schema_version": "wp4.parallax_9006_patch_attestation.v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "endpoint_9002": proof.get("endpoint_9002"),
        "endpoint_9006": proof.get("endpoint_9006"),
        "checkpoint_9002": version_guard["checkpoint_9002"],
        "checkpoint_9006": version_guard["checkpoint_9006"],
        "target_pkg_id": proof.get("target_pkg_id"),
        "patched_pkg_id": proof.get("patched_pkg_id"),
        "upgrade_cap_id": proof.get("upgrade_cap_id"),
        "upgrade_family_verified": bool(proof.get("upgrade_family_verified")),
        "package_bytecode_verified": bool(proof.get("package_bytecode_verified")),
        "package_version_9002": proof.get("package_version_9002"),
        "package_version_9006": proof.get("package_version_9006"),
        "cap_version_9002": proof.get("cap_version_9002"),
        "cap_version_9006": proof.get("cap_version_9006"),
        "digest_9002": proof.get("digest_9002"),
        "digest_9006": proof.get("digest_9006"),
        "expected_patch_digest": expected_patch_digest,
        "magic_0xa11ceb0b_ok": bool(proof.get("magic_0xa11ceb0b_ok")),
        "distinct_patched_state": distinct_patched_state,
        "e2_gate_eligible": bool(
            distinct_patched_state
            and version_guard.get("checkpoint_match")
            and version_guard.get("epoch_match")
        ),
        "checkpoint_delta": version_guard.get("checkpoint_delta"),
        "status": (
            "PROVEN_DISTINCT_BYTECODE"
            if distinct_patched_state
            else "UNPROVEN_VERSION_MISMATCH"
            if not version_guard["compatible"]
            else "UNPROVEN_NO_DISTINCT_STATE"
        ),
        "reason": (
            proof.get("reason")
            if distinct_patched_state or not proof.get("distinct_patched_state")
            else version_guard["reason"]
        ),
        "version_guard": version_guard,
        "execution_scope": "local_grpc_get_object_only",
        "mainnet_transaction_count": 0,
        "compiled_patch": dict(compiled_patch_info) if compiled_patch_info is not None else None,
        "seeding_coverage": seeding,
    }


def _write_json_atomic(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    os.replace(tmp_path, path)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Attest PARALLAX :9002 vs :9006 live gRPC state and seeding")
    parser.add_argument("--unpatched-rpc", default=DEFAULT_UNPATCHED_RPC)
    parser.add_argument("--patched-rpc", default=DEFAULT_PATCHED_RPC)
    parser.add_argument(
        "--target-pkg-id",
        default=verifier.SCALLOP_PROTOCOL_PACKAGE_ID,
        help="Target Move package/object ID to compare via live gRPC GetObject on :9002 vs :9006",
    )
    parser.add_argument("--expected-patch-digest", default=None)
    parser.add_argument("--patched-pkg-id", default=None, help="Optional upgraded package ID on :9006; requires --upgrade-cap-id when different")
    parser.add_argument("--upgrade-cap-id", default=None, help="UpgradeCap object binding original and upgraded package IDs")
    parser.add_argument("--allow-local-checkpoint-advance", action="store_true", help="Allow only a bounded forward checkpoint delta after a verified local UpgradeCap upgrade")
    parser.add_argument("--max-local-checkpoint-delta", type=int, default=16, help="Maximum allowed local upgrade checkpoint delta (default: 16)")
    parser.add_argument("--patched-move-source", type=Path, default=DEFAULT_PATCHED_MOVE_SOURCE)
    parser.add_argument("--catalog", type=Path, action="append", default=[])
    parser.add_argument("--json-out", type=Path, default=DEFAULT_ATTESTATION_OUT)
    parser.add_argument("--no-compile", action="store_true")
    args = parser.parse_args(argv)

    ep_9002 = _normalize_endpoint(args.unpatched_rpc)
    ep_9006 = _normalize_endpoint(args.patched_rpc)
    c_9002 = verifier.LocalParallaxGrpcClient(ep_9002)
    c_9006 = verifier.LocalParallaxGrpcClient(ep_9006)

    compiled_info: dict[str, Any] | None = None
    if not args.no_compile and args.patched_move_source.is_file():
        compiled_info = compile_patched_move_control(args.patched_move_source)

    catalogs = list(args.catalog) if args.catalog else [
        DEFAULT_SHARED_CATALOG,
        DEFAULT_HYDRATION_RECEIPT,
        Path("/srv/shadow/prod/fork_stores/cp_341905794_9006/seed_manifest.custom_backup_wp4.json"),
    ]
    probe_ids = list(verifier.default_onchain_probe_ids().values())
    obj_ids = collect_active_object_ids(catalogs, extra_ids=probe_ids)

    report = attest_parallax_control_pair(
        c_9002,
        c_9006,
        target_pkg_id=args.target_pkg_id,
        expected_patch_digest=args.expected_patch_digest,
        patched_pkg_id=args.patched_pkg_id,
        upgrade_cap_id=args.upgrade_cap_id,
        allow_local_checkpoint_advance=bool(args.allow_local_checkpoint_advance),
        max_local_checkpoint_delta=int(args.max_local_checkpoint_delta),
        object_ids=obj_ids,
        compiled_patch_info=compiled_info,
    )
    _write_json_atomic(args.json_out, report)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
