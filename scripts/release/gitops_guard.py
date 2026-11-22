"""GitOps pre-commit, Swarm-protection (F-27/F-28), and VM-sync parity guard.

Read-only verification utility for Project SHADOW repositories:
- `check-staged`: fail-closed validation of the staged Git index (`git diff --cached`)
  against explicit allow-lists, protected DB/artifact blocklists, F-27/F-28 crate &
  monitor invariants, JSON/YAML validity, and secret-leak patterns.
- `check-protection`: standalone check of F-27/F-28 (`28` local crates + `pub mod monitor;`)
  and control-doc JSON integrity on a checkout.
- `sync-manifest`: deterministic SHA-256 manifest for a commit range (`base..head`)
  suitable for Desktop -> VM (`shadow-control`) parity verification.
- `verify-sync`: fail-closed SHA-256 file-for-file verification of a target directory
  against a generated sync manifest.

Never mutates Git state, databases, or remote resources.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
from typing import Any

try:
    import yaml  # type: ignore
except ImportError:  # pragma: no cover - optional dependency fallback
    yaml = None


EXPECTED_BOUND_LOCAL_CRATES = 28

FORBIDDEN_STAGED_PREFIXES = (
    "artifacts/ref-run-2026-11-18/",
    "skills/",
    ".openclaw",
)

FORBIDDEN_STAGED_SUFFIXES = (
    ".db",
    ".db-wal",
    ".db-shm",
    ".wal",
    ".pem",
    ".key",
    ".p12",
    ".pfx",
)

FORBIDDEN_EXACT_NAMES = (
    ".env",
    "openclaw.json",
)

PROTECTED_NO_DELETE_PREFIXES = (
    "data/memory/",
)

PROTECTED_NO_DELETE_EXACT = (
    "docs/00-MASTER-ARCHITECTURE-PLAN.md",
    "AGENTS.md",
    "GEMINI.md",
)

SECRET_PATTERNS = (
    ("sui_private_key", re.compile(r"\bsuiprivkey1[0-9a-z]{20,}\b")),
    ("pem_private_key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("github_pat", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{25,}\b")),
)

LOCAL_CRATE_PATH_RE = re.compile(
    r'^\s*[A-Za-z0-9_-]+\s*=\s*\{[^}]*\bpath\s*=\s*"\.\./(?:crates|crates_movy_adapted|adapters)/[^"]+"',
    re.MULTILINE,
)
PUB_MOD_MONITOR_RE = re.compile(r"^\s*pub\s+mod\s+monitor\s*;", re.MULTILINE)
BOUND_CRATES_COUNT_RE = re.compile(
    r"pub\s+(?:const\s+)?fn\s+bound_local_crates_count\s*\(\s*\)\s*->\s*usize\s*\{\s*(\d+)\s*\}",
    re.MULTILINE,
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def normalize_rel_posix(name: str) -> str:
    if not isinstance(name, str) or not name or "\\" in name or ":" in name:
        raise ValueError(f"expected relative POSIX path, got: {name!r}")
    p = PurePosixPath(name)
    if p.is_absolute() or not p.parts or any(part in ("..", ".git") for part in p.parts) or p.as_posix() != name:
        raise ValueError(f"unsafe relative path: {name!r}")
    return p.as_posix()


def safe_resolve_under(root: Path, rel_posix: str) -> Path:
    clean = normalize_rel_posix(rel_posix)
    root_resolved = root.resolve(strict=True)
    candidate = root_resolved.joinpath(*PurePosixPath(clean).parts)
    cursor = root_resolved
    for part in PurePosixPath(clean).parts:
        cursor = cursor / part
        if cursor.is_symlink() or (hasattr(cursor, "is_junction") and cursor.is_junction()):
            raise ValueError(f"symlink/junction rejected: {clean}")
    if not candidate.resolve(strict=False).is_relative_to(root_resolved):
        raise ValueError(f"path escapes root: {clean}")
    return candidate


def run_git(root: Path, *args: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ).stdout


def get_staged_entries(root: Path) -> list[tuple[str, str]]:
    """Return sorted list of (status_code, posix_path) from `git diff --cached`."""
    raw = run_git(root, "diff", "--cached", "--name-status", "-z")
    if not raw:
        return []
    tokens = [tok.decode("utf-8", errors="replace") for tok in raw.split(b"\x00") if tok]
    entries: list[tuple[str, str]] = []
    idx = 0
    while idx < len(tokens):
        status = tokens[idx]
        idx += 1
        if status.startswith(("R", "C")):
            if idx + 1 >= len(tokens):
                break
            _old_path = tokens[idx]
            new_path = tokens[idx + 1]
            idx += 2
            entries.append((status[0], new_path))
        else:
            if idx >= len(tokens):
                break
            path = tokens[idx]
            idx += 1
            entries.append((status[0], path))
    return sorted(entries, key=lambda item: (item[1], item[0]))


def read_staged_blob(root: Path, rel_posix: str) -> bytes:
    return run_git(root, "show", f":{rel_posix}")


def is_forbidden_staged_path(rel_posix: str, status: str) -> str | None:
    lower = rel_posix.lower()
    basename = PurePosixPath(rel_posix).name.lower()

    if basename in FORBIDDEN_EXACT_NAMES:
        return f"forbidden_exact_file:{rel_posix}"
    for prefix in FORBIDDEN_STAGED_PREFIXES:
        if lower.startswith(prefix.lower()):
            return f"forbidden_prefix:{prefix}:{rel_posix}"
    if lower.startswith("data/memory/") and ".legacy_" in basename:
        return f"forbidden_legacy_backup:{rel_posix}"
    if lower.startswith("data/memory/kuzu_"):
        return f"forbidden_kuzu_db_path:{rel_posix}"
    for suffix in FORBIDDEN_STAGED_SUFFIXES:
        if lower.endswith(suffix):
            return f"forbidden_suffix:{suffix}:{rel_posix}"
    if status == "D":
        if rel_posix in PROTECTED_NO_DELETE_EXACT:
            return f"forbidden_delete_protected_doc:{rel_posix}"
        for prefix in PROTECTED_NO_DELETE_PREFIXES:
            if lower.startswith(prefix):
                return f"forbidden_delete_memory_asset:{rel_posix}"
    return None


def validate_f27_f28_text(
    cargo_toml_text: str | None,
    lib_rs_text: str | None,
    expected_crates: int = EXPECTED_BOUND_LOCAL_CRATES,
) -> list[str]:
    """Verify F-27/F-28 Swarm Protection invariants on rust_controller Cargo.toml & lib.rs."""
    errors: list[str] = []
    if cargo_toml_text is not None:
        local_crates = LOCAL_CRATE_PATH_RE.findall(cargo_toml_text)
        if len(local_crates) != expected_crates:
            errors.append(
                f"f27_local_crates_mismatch:expected={expected_crates},found={len(local_crates)}"
            )
    if lib_rs_text is not None:
        if not PUB_MOD_MONITOR_RE.search(lib_rs_text):
            errors.append("f27_missing_pub_mod_monitor")
        match = BOUND_CRATES_COUNT_RE.search(lib_rs_text)
        if not match:
            errors.append("f27_missing_bound_local_crates_count_fn")
        else:
            count = int(match.group(1))
            if count != expected_crates:
                errors.append(
                    f"f27_bound_local_crates_count_mismatch:expected={expected_crates},found={count}"
                )
    return errors


def validate_control_json(rel_posix: str, raw_bytes: bytes) -> list[str]:
    errors: list[str] = []
    try:
        parsed = json.loads(raw_bytes.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return [f"invalid_json:{rel_posix}:{exc}"]

    if rel_posix == "docs/coordination.json":
        if not isinstance(parsed, dict):
            return ["invalid_coordination_json:root_not_object"]
        cur = parsed.get("current_execution")
        if not isinstance(cur, dict):
            errors.append("invalid_coordination_json:missing_current_execution")
        else:
            owner = cur.get("owner")
            if owner != "shadow-coordinator":
                errors.append(f"invalid_coordination_owner:expected=shadow-coordinator,found={owner!r}")
            if "full_loop_accepted" in cur and not isinstance(cur["full_loop_accepted"], bool):
                errors.append("invalid_coordination_json:full_loop_accepted_not_bool")
    return errors


def validate_yaml_bytes(rel_posix: str, raw_bytes: bytes) -> list[str]:
    if yaml is None:
        return []
    try:
        loaded = yaml.safe_load(raw_bytes.decode("utf-8-sig"))
    except Exception as exc:
        return [f"invalid_yaml:{rel_posix}:{exc}"]
    if loaded is None:
        return [f"empty_yaml:{rel_posix}"]
    return []


def scan_added_diff_for_secrets(root: Path, rel_posix: str) -> list[str]:
    """Scan staged added lines of `rel_posix` for accidental secret material."""
    raw = run_git(root, "diff", "--cached", "--unified=0", "--", f":(literal){rel_posix}")
    text = raw.decode("utf-8", errors="replace")
    findings: list[str] = []
    for line in text.splitlines():
        if not line.startswith("+") or line.startswith("+++"):
            continue
        added = line[1:]
        lower = added.lower()
        if any(marker in lower for marker in ("redacted", "example", "dummy", "placeholder", "fake_")):
            continue
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(added):
                findings.append(f"potential_secret_leak:{label}:{rel_posix}")
    return sorted(set(findings))


def check_staged(
    root: Path,
    allowed_paths: list[str] | None = None,
    enforce_f27_on_touch: bool = True,
) -> dict[str, Any]:
    root = Path(root).resolve(strict=True)
    entries = get_staged_entries(root)
    errors: list[str] = []
    warnings: list[str] = []

    if not entries:
        errors.append("empty_staged_index")

    normalized_allow: set[str] | None = None
    if allowed_paths is not None:
        normalized_allow = {normalize_rel_posix(p) for p in allowed_paths}

    staged_map = {path: status for status, path in entries}

    for status, path in entries:
        reason = is_forbidden_staged_path(path, status)
        if reason:
            errors.append(reason)
        if normalized_allow is not None and path not in normalized_allow:
            errors.append(f"outside_allowed_claim:{path}")
        if status != "D":
            blob = read_staged_blob(root, path)
            if path.endswith(".json"):
                errors.extend(validate_control_json(path, blob))
            elif path.endswith((".yaml", ".yml")):
                errors.extend(validate_yaml_bytes(path, blob))
            errors.extend(scan_added_diff_for_secrets(root, path))

    if enforce_f27_on_touch and (
        "rust_controller/Cargo.toml" in staged_map or "rust_controller/src/lib.rs" in staged_map
    ):
        cargo_text = None
        lib_text = None
        if "rust_controller/Cargo.toml" in staged_map and staged_map["rust_controller/Cargo.toml"] != "D":
            cargo_text = read_staged_blob(root, "rust_controller/Cargo.toml").decode("utf-8", errors="replace")
        elif (root / "rust_controller/Cargo.toml").is_file():
            cargo_text = (root / "rust_controller/Cargo.toml").read_text(encoding="utf-8", errors="replace")
        if "rust_controller/src/lib.rs" in staged_map and staged_map["rust_controller/src/lib.rs"] != "D":
            lib_text = read_staged_blob(root, "rust_controller/src/lib.rs").decode("utf-8", errors="replace")
        elif (root / "rust_controller/src/lib.rs").is_file():
            lib_text = (root / "rust_controller/src/lib.rs").read_text(encoding="utf-8", errors="replace")
        errors.extend(validate_f27_f28_text(cargo_text, lib_text))

    return {
        "ok": not errors,
        "staged_count": len(entries),
        "staged_files": [{"status": s, "path": p} for s, p in entries],
        "errors": sorted(set(errors)),
        "warnings": sorted(set(warnings)),
    }


def check_protection(root: Path, expected_crates: int = EXPECTED_BOUND_LOCAL_CRATES) -> dict[str, Any]:
    root = Path(root).resolve(strict=True)
    errors: list[str] = []

    cargo_path = root / "rust_controller/Cargo.toml"
    lib_path = root / "rust_controller/src/lib.rs"
    cargo_text = cargo_path.read_text(encoding="utf-8", errors="replace") if cargo_path.is_file() else None
    lib_text = lib_path.read_text(encoding="utf-8", errors="replace") if lib_path.is_file() else None
    if cargo_text is None:
        errors.append("missing_file:rust_controller/Cargo.toml")
    if lib_text is None:
        errors.append("missing_file:rust_controller/src/lib.rs")
    errors.extend(validate_f27_f28_text(cargo_text, lib_text, expected_crates=expected_crates))

    for ctrl_json in ("docs/coordination.json", "docs/progress.json"):
        p = root / ctrl_json
        if p.is_file():
            errors.extend(validate_control_json(ctrl_json, p.read_bytes()))

    return {
        "ok": not errors,
        "expected_bound_local_crates": expected_crates,
        "errors": sorted(set(errors)),
    }


def build_sync_manifest(root: Path, commit_range: str) -> dict[str, Any]:
    """Build a deterministic SHA-256 sync manifest for `base..head`."""
    root = Path(root).resolve(strict=True)
    if ".." not in commit_range:
        raise ValueError("commit_range must be in '<base>..<head>' form")
    base_ref, head_ref = commit_range.split("..", 1)
    base_sha = run_git(root, "rev-parse", "--verify", "--end-of-options", f"{base_ref}^{{commit}}").decode().strip()
    head_sha = run_git(root, "rev-parse", "--verify", "--end-of-options", f"{head_ref}^{{commit}}").decode().strip()

    raw = run_git(root, "diff", "--name-status", "-z", f"{base_sha}..{head_sha}")
    tokens = [tok.decode("utf-8", errors="replace") for tok in raw.split(b"\x00") if tok]
    files: dict[str, dict[str, Any]] = {}
    deleted: list[str] = []

    idx = 0
    while idx < len(tokens):
        status = tokens[idx]
        idx += 1
        if status.startswith(("R", "C")):
            old_path, new_path = tokens[idx], tokens[idx + 1]
            idx += 2
            if status.startswith("R"):
                deleted.append(normalize_rel_posix(old_path))
            clean_new = normalize_rel_posix(new_path)
            blob = run_git(root, "show", f"{head_sha}:{clean_new}")
            files[clean_new] = {"sha256": sha256_bytes(blob), "bytes": len(blob), "status": status[0]}
        else:
            clean = normalize_rel_posix(tokens[idx])
            idx += 1
            if status.startswith("D"):
                deleted.append(clean)
            else:
                blob = run_git(root, "show", f"{head_sha}:{clean}")
                files[clean] = {"sha256": sha256_bytes(blob), "bytes": len(blob), "status": status[0]}

    payload = {
        "schema_version": 1,
        "base_commit": base_sha,
        "head_commit": head_sha,
        "files": {k: files[k] for k in sorted(files)},
        "deleted": sorted(set(deleted)),
    }
    payload["manifest_digest"] = sha256_bytes(canonical_json_bytes(payload))
    return payload


def verify_sync_manifest(target_root: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    """Fail-closed verification of a target checkout directory against a sync manifest."""
    target_root = Path(target_root).resolve(strict=True)
    errors: list[str] = []
    matched = 0

    expected_body = {
        "schema_version": manifest.get("schema_version"),
        "base_commit": manifest.get("base_commit"),
        "head_commit": manifest.get("head_commit"),
        "files": manifest.get("files", {}),
        "deleted": manifest.get("deleted", []),
    }
    recomputed_digest = sha256_bytes(canonical_json_bytes(expected_body))
    if manifest.get("manifest_digest") != recomputed_digest:
        errors.append("manifest_digest_mismatch")

    files = manifest.get("files", {})
    if not isinstance(files, dict):
        errors.append("invalid_manifest_files")
        files = {}

    for rel_posix, meta in sorted(files.items()):
        try:
            target_path = safe_resolve_under(target_root, rel_posix)
        except ValueError as exc:
            errors.append(f"unsafe_manifest_path:{rel_posix}:{exc}")
            continue
        if not target_path.is_file():
            errors.append(f"missing_target_file:{rel_posix}")
            continue
        actual_bytes = target_path.read_bytes()
        actual_sha = sha256_bytes(actual_bytes)
        if actual_sha != meta.get("sha256") or len(actual_bytes) != meta.get("bytes"):
            errors.append(
                f"sha256_mismatch:{rel_posix}:expected={meta.get('sha256')},actual={actual_sha}"
            )
        else:
            matched += 1

    for rel_posix in sorted(manifest.get("deleted", [])):
        try:
            target_path = safe_resolve_under(target_root, rel_posix)
        except ValueError as exc:
            errors.append(f"unsafe_deleted_path:{rel_posix}:{exc}")
            continue
        if target_path.exists():
            errors.append(f"stale_deleted_file_still_present:{rel_posix}")

    return {
        "ok": not errors,
        "checked_files": len(files),
        "matched_files": matched,
        "checked_deleted": len(manifest.get("deleted", [])),
        "errors": sorted(set(errors)),
    }


def _parse_allow_args(allow: list[str] | None, allow_file: Path | None) -> list[str] | None:
    paths: list[str] = []
    if allow:
        paths.extend(allow)
    if allow_file is not None:
        for line in allow_file.read_text(encoding="utf-8-sig").splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                paths.append(stripped)
    return paths if (allow is not None or allow_file is not None) else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_staged = sub.add_parser("check-staged", help="Validate staged Git index (fail-closed)")
    p_staged.add_argument("--root", type=Path, default=Path("."))
    p_staged.add_argument("--allow", action="append", default=None, help="Explicitly allowed relative POSIX path")
    p_staged.add_argument("--allow-file", type=Path, default=None, help="File listing allowed paths (one per line)")

    p_prot = sub.add_parser("check-protection", help="Validate F-27/F-28 28-crate + monitor & JSON invariants")
    p_prot.add_argument("--root", type=Path, default=Path("."))
    p_prot.add_argument("--expected-crates", type=int, default=EXPECTED_BOUND_LOCAL_CRATES)

    p_sync = sub.add_parser("sync-manifest", help="Generate deterministic SHA-256 sync manifest for base..head")
    p_sync.add_argument("--root", type=Path, default=Path("."))
    p_sync.add_argument("--range", required=True, dest="commit_range")
    p_sync.add_argument("--output", type=Path, default=None)

    p_verify = sub.add_parser("verify-sync", help="Verify target checkout parity against sync manifest")
    p_verify.add_argument("--target-root", type=Path, required=True)
    p_verify.add_argument("--manifest", type=Path, required=True)

    args = parser.parse_args(argv)
    try:
        if args.cmd == "check-staged":
            allow = _parse_allow_args(args.allow, args.allow_file)
            res = check_staged(args.root, allowed_paths=allow)
            print(json.dumps(res, indent=2, sort_keys=True))
            return 0 if res["ok"] else 1
        if args.cmd == "check-protection":
            res = check_protection(args.root, expected_crates=args.expected_crates)
            print(json.dumps(res, indent=2, sort_keys=True))
            return 0 if res["ok"] else 1
        if args.cmd == "sync-manifest":
            manifest = build_sync_manifest(args.root, args.commit_range)
            rendered = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
            if args.output is not None:
                with args.output.open("x", encoding="utf-8", newline="\n") as fh:
                    fh.write(rendered)
            else:
                print(rendered, end="")
            return 0
        if args.cmd == "verify-sync":
            manifest = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
            res = verify_sync_manifest(args.target_root, manifest)
            print(json.dumps(res, indent=2, sort_keys=True))
            return 0 if res["ok"] else 1
    except (ValueError, OSError, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        print(f"gitops_guard error: {exc}", file=sys.stderr)
        return 2
    return 2


if __name__ == "__main__":
    sys.exit(main())
