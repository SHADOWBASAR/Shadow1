"""GitOps pre-commit, Swarm-protection (F-27/F-28), and VM-sync parity guard.

Read-only verification utility for Project SHADOW repositories:
- `check-staged`: fail-closed validation of the staged Git index (`git diff --cached`)
  against explicit allow-lists, protected DB/artifact blocklists, F-27/F-28 crate &
  monitor invariants, JSON/YAML validity, and secret-leak patterns.
- `check-protection`: standalone check of F-27/F-28 (`28` local crates + `pub mod monitor;`)
  and control-doc JSON integrity on a checkout.
- `check-doc-integrity`: fail-closed validation of canonical defect taxonomy (30 classes,
  6 channels, 3 roles, 6 causal edges, 7 oracle holes, 10 accumulation metrics) and protected
  plan documents with architecture diagrams.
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
import os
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

EXPECTED_DEFECT_CLASSES = tuple(f"{c}{i}" for c in "ABCDEF" for i in range(1, 6))
EXPECTED_CHANNELS = ("Betrag", "Position", "Berechtigung", "Objekt", "Zeit", "Nachricht")
EXPECTED_ROLES = ("Produzent", "Propagierer", "Monetarisierer")
EXPECTED_CAUSAL_EDGES = (
    "PRODUCES_MISPRICING",
    "PROPAGATES_ACCOUNTING_DRIFT",
    "ENABLES_CAPITAL_AMPLIFICATION",
    "MONETIZES_VIA_LIQUIDATION",
    "MONETIZES_VIA_FLASH_LOAN",
    "MASKS_WITH_DUST",
)
EXPECTED_ACCUMULATION_METRICS = (
    "cumulative_value_delta",
    "cumulative_reserve_delta",
    "cumulative_share_drift",
    "cumulative_debt_drift",
    "oracle_age_and_deviation",
    "rounding_remainder_sum",
    "unique_state_transitions",
    "version_mix",
    "cross_protocol_path_count",
    "reproducibility_score",
)
EXPECTED_ORACLE_HOLE_COUNT = 7

PROTECTED_PLAN_DOCUMENTS = (
    "docs/00-MASTER-ARCHITECTURE-PLAN.md",
    "implementation_plan.md",
    "docs/plans/antigravity-20261124/shadow1_full_architecture_master_plan.md",
)
CANONICAL_TAXONOMY_PATH = "data/knowledge/canonical_defect_taxonomy.json"

FORBIDDEN_STAGED_PREFIXES = (
    "artifacts/ref-run-2026-11-18/",
    "skills/",
    ".openclaw",
)

FORBIDDEN_STAGED_SUFFIXES = (
    ".db",
    ".db-wal",
    ".db-shm",
    ".sqlite3",
    ".sqlite3-wal",
    ".sqlite3-shm",
    ".arrow",
    ".bundle",
    ".pack",
    ".idx",
    ".wal",
    ".pem",
    ".key",
    ".p12",
    ".pfx",
)

MAX_STAGED_BLOB_BYTES = 50 * 1024 * 1024
GITHUB_HARD_BLOB_LIMIT_BYTES = 100 * 1024 * 1024

FORBIDDEN_EXACT_NAMES = (
    ".env",
    "openclaw.json",
)

PROTECTED_NO_DELETE_PREFIXES = (
    "data/memory/",
)

PROTECTED_NO_DELETE_EXACT = (
    *PROTECTED_PLAN_DOCUMENTS,
    CANONICAL_TAXONOMY_PATH,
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


def _safe_local_file(candidate: Path) -> str:
    import tempfile
    if ".." in Path(candidate).parts or candidate.is_symlink():
        raise OSError(f"unsafe file path rejected: {candidate}")
    real = os.path.realpath(os.fspath(candidate))
    cwd_root = os.path.realpath(os.getcwd())
    repo_root = os.path.realpath(str(Path(__file__).resolve().parents[2]))
    tmp_root = os.path.realpath(tempfile.gettempdir())
    if not (
        real.startswith(cwd_root + os.sep)
        or real.startswith(repo_root + os.sep)
        or real.startswith(tmp_root + os.sep)
    ):
        raise OSError(f"path outside allowed workspace/temp roots: {candidate}")
    return real


_SAFE_GIT_ARG_RE = re.compile(r"\A(?::\(literal\)[A-Za-z0-9_./:@+~^{}= ()-]{1,512}|[A-Za-z0-9_./:@+~^{}=-]{1,512})\Z")
_SAFE_GIT_REF_RE = re.compile(r"\A[A-Za-z0-9_][A-Za-z0-9_./~^-]{0,127}\Z")


def run_git(root: Path, *args: str) -> bytes:
    real_root = os.path.realpath(os.fspath(root))
    if not os.path.isdir(real_root):
        raise ValueError(f"git root is not a directory: {real_root}")
    validated_args: list[str] = []
    for arg in args:
        if not _SAFE_GIT_ARG_RE.fullmatch(arg):
            raise ValueError(f"unsafe git argument rejected: {arg!r}")
        validated_args.append(arg)
    return subprocess.run(
        ["git", *validated_args],
        cwd=real_root,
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
    if lower.startswith("data/memory/kuzu_") or basename in ("kuzu_db", "test_kuzu_db"):
        return f"forbidden_kuzu_db_path:{rel_posix}"
    if "/jetson_ro_backup/" in f"/{lower}":
        return f"forbidden_backup_tree:{rel_posix}"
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


def _validate_staged_blob_size_and_content(
    root: Path,
    path: str,
    blob: bytes,
    max_blob_bytes: int,
) -> list[str]:
    errors: list[str] = []
    blob_len = len(blob)
    if blob_len > GITHUB_HARD_BLOB_LIMIT_BYTES:
        errors.append(f"github_gh001_blob_gt_100mib:{path}:bytes={blob_len}")
    if blob_len > max_blob_bytes:
        errors.append(f"staged_blob_too_large:{path}:bytes={blob_len},limit={max_blob_bytes}")
    if path.endswith(".json"):
        errors.extend(validate_control_json(path, blob))
        if path == CANONICAL_TAXONOMY_PATH:
            try:
                tax_obj = json.loads(blob.decode("utf-8-sig"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                errors.append(f"invalid_taxonomy_json:{CANONICAL_TAXONOMY_PATH}:{exc}")
            else:
                tax_errs, _ = validate_canonical_taxonomy(tax_obj)
                errors.extend(tax_errs)
    elif path.endswith((".yaml", ".yml")):
        errors.extend(validate_yaml_bytes(path, blob))
    errors.extend(scan_added_diff_for_secrets(root, path))
    return errors


def check_staged(
    root: Path,
    allowed_paths: list[str] | None = None,
    enforce_f27_on_touch: bool = True,
    max_blob_bytes: int = MAX_STAGED_BLOB_BYTES,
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
            errors.extend(_validate_staged_blob_size_and_content(root, path, blob, max_blob_bytes))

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
    if not _SAFE_GIT_REF_RE.fullmatch(base_ref) or not _SAFE_GIT_REF_RE.fullmatch(head_ref):
        raise ValueError("invalid git revision reference in commit_range")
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


def _validate_expected_set_field(
    raw_items: Any,
    expected: tuple[str, ...],
    field_key: str,
    errors: list[str],
) -> int:
    if not isinstance(raw_items, (list, tuple)) or not all(isinstance(x, str) for x in raw_items):
        errors.append(f"taxonomy_{field_key}_not_list")
        return 0
    found = set(raw_items)
    expected_set = set(expected)
    missing = expected_set - found
    extra = found - expected_set
    if missing:
        errors.append(f"taxonomy_missing_{field_key}:{','.join(sorted(missing))}")
    if extra:
        errors.append(f"taxonomy_extra_{field_key}:{','.join(sorted(extra))}")
    return len(raw_items)


def validate_canonical_taxonomy(tax_data: Any) -> tuple[list[str], dict[str, int]]:
    """Validate parsed canonical_defect_taxonomy.json contents fail-closed."""
    errors: list[str] = []
    checked_tax: dict[str, int] = {
        "channels_count": 0,
        "roles_count": 0,
        "classes_count": 0,
        "causal_edges_count": 0,
        "oracle_holes_count": 0,
        "accumulation_metrics_count": 0,
    }
    if not isinstance(tax_data, dict):
        errors.append(f"taxonomy_root_not_dict:{CANONICAL_TAXONOMY_PATH}")
        return errors, checked_tax

    checked_tax["channels_count"] = _validate_expected_set_field(
        tax_data.get("channels"), EXPECTED_CHANNELS, "channels", errors
    )
    checked_tax["roles_count"] = _validate_expected_set_field(
        tax_data.get("roles"), EXPECTED_ROLES, "roles", errors
    )

    classes = tax_data.get("classes")
    if not isinstance(classes, dict):
        errors.append("taxonomy_classes_not_dict")
    else:
        found_classes = set(classes.keys())
        expected_classes = set(EXPECTED_DEFECT_CLASSES)
        missing_classes = expected_classes - found_classes
        extra_classes = found_classes - expected_classes
        if missing_classes:
            errors.append(f"taxonomy_missing_classes:{','.join(sorted(missing_classes))}")
        if extra_classes:
            errors.append(f"taxonomy_extra_classes:{','.join(sorted(extra_classes))}")

        for cid, cinfo in classes.items():
            if not isinstance(cinfo, dict):
                errors.append(f"taxonomy_class_not_dict:{cid}")
                continue
            channel = cinfo.get("channel")
            role = cinfo.get("role")
            desc = cinfo.get("description")
            if channel not in EXPECTED_CHANNELS:
                errors.append(f"taxonomy_class_invalid_channel:{cid}:{channel}")
            if role not in EXPECTED_ROLES:
                errors.append(f"taxonomy_class_invalid_role:{cid}:{role}")
            if not isinstance(desc, str) or not desc.strip():
                errors.append(f"taxonomy_class_missing_description:{cid}")

        checked_tax["classes_count"] = len(classes)

    checked_tax["causal_edges_count"] = _validate_expected_set_field(
        tax_data.get("causal_edges"), EXPECTED_CAUSAL_EDGES, "causal_edges", errors
    )

    holes = tax_data.get("oracle_holes")
    if not isinstance(holes, list):
        errors.append("taxonomy_oracle_holes_not_list")
    else:
        if len(holes) != EXPECTED_ORACLE_HOLE_COUNT:
            errors.append(
                f"taxonomy_oracle_holes_count_mismatch:expected={EXPECTED_ORACLE_HOLE_COUNT},found={len(holes)}"
            )
        found_hole_ids: set[int] = set()
        for idx, h in enumerate(holes):
            if not isinstance(h, dict):
                errors.append(f"taxonomy_oracle_hole_not_dict:index={idx}")
                continue
            hid = h.get("id")
            if isinstance(hid, int):
                found_hole_ids.add(hid)
            if not h.get("framework") or not str(h.get("framework")).strip():
                errors.append(f"taxonomy_oracle_hole_missing_framework:index={idx}")
            if not h.get("hole") or not str(h.get("hole")).strip():
                errors.append(f"taxonomy_oracle_hole_missing_hole:index={idx}")
            if not h.get("mitigation") or not str(h.get("mitigation")).strip():
                errors.append(f"taxonomy_oracle_hole_missing_mitigation:index={idx}")
        expected_hole_ids = set(range(1, EXPECTED_ORACLE_HOLE_COUNT + 1))
        if found_hole_ids != expected_hole_ids:
            errors.append(f"taxonomy_oracle_holes_id_mismatch:{sorted(found_hole_ids)}")
        checked_tax["oracle_holes_count"] = len(holes)

    checked_tax["accumulation_metrics_count"] = _validate_expected_set_field(
        tax_data.get("accumulation_metrics"),
        EXPECTED_ACCUMULATION_METRICS,
        "accumulation_metrics",
        errors,
    )
    return errors, checked_tax


def check_doc_integrity(
    root: Path,
    baseline_bytes: Path | dict[str, int] | None = None,
) -> dict[str, Any]:
    """Fail-closed validation of canonical defect taxonomy and protected plan documents."""
    errors: list[str] = []
    root = root.resolve()

    # 1. Validate canonical defect taxonomy
    tax_path = root / CANONICAL_TAXONOMY_PATH
    checked_tax: dict[str, Any] = {
        "channels_count": 0,
        "roles_count": 0,
        "classes_count": 0,
        "causal_edges_count": 0,
        "oracle_holes_count": 0,
        "accumulation_metrics_count": 0,
    }

    if not tax_path.exists() or not tax_path.is_file():
        errors.append(f"missing_taxonomy_file:{CANONICAL_TAXONOMY_PATH}")
    else:
        try:
            tax_raw = tax_path.read_text(encoding="utf-8-sig")
            tax_data = json.loads(tax_raw)
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"invalid_taxonomy_json:{CANONICAL_TAXONOMY_PATH}:{exc}")
            tax_data = None

        if tax_data is not None:
            tax_errors, checked_tax = validate_canonical_taxonomy(tax_data)
            errors.extend(tax_errors)

    # 2. Validate protected plan documents
    checked_docs: dict[str, int] = {}
    mermaid_blocks = 0
    for doc_rel in PROTECTED_PLAN_DOCUMENTS:
        doc_path = root / doc_rel
        if not doc_path.exists() or not doc_path.is_file():
            errors.append(f"missing_protected_doc:{doc_rel}")
            continue
        try:
            content = doc_path.read_text(encoding="utf-8-sig")
            size = doc_path.stat().st_size
        except OSError as exc:
            errors.append(f"unreadable_protected_doc:{doc_rel}:{exc}")
            continue

        if not content.strip() or size == 0:
            errors.append(f"empty_protected_doc:{doc_rel}")
            continue

        checked_docs[doc_rel] = size

        if doc_rel == "docs/plans/antigravity-20261124/shadow1_full_architecture_master_plan.md":
            m_matches = re.findall(r"```mermaid\b", content)
            mermaid_blocks = len(m_matches)
            if mermaid_blocks < 4:
                errors.append(
                    f"insufficient_mermaid_blocks:{doc_rel}:expected_at_least=4,found={mermaid_blocks}"
                )
            for s in ("S1", "S2", "S3", "S4"):
                if s not in content:
                    errors.append(f"missing_architecture_section:{doc_rel}:{s}")
            for ebene in ("Ebene 1-3", "Ebene 4-6", "Ebene 7-9"):
                if ebene not in content:
                    errors.append(f"missing_architecture_layer:{doc_rel}:{ebene}")

    # 3. Optional baseline bytes shrinkage check (> 5% reduction is blocked)
    baseline_checked: dict[str, Any] = {}
    if baseline_bytes is not None:
        if isinstance(baseline_bytes, Path):
            try:
                safe_base = _safe_local_file(baseline_bytes)
                with open(safe_base, encoding="utf-8-sig") as bf:
                    base_raw = bf.read()
                base_dict = json.loads(base_raw)
            except (OSError, json.JSONDecodeError) as exc:
                errors.append(f"invalid_baseline_bytes_file:{baseline_bytes}:{exc}")
                base_dict = {}
        elif isinstance(baseline_bytes, dict):
            base_dict = baseline_bytes
        else:
            errors.append(f"invalid_baseline_bytes_type:{type(baseline_bytes).__name__}")
            base_dict = {}

        for doc_rel, base_size in base_dict.items():
            if not isinstance(base_size, (int, float)) or base_size <= 0:
                continue
            cur_size = checked_docs.get(doc_rel)
            if cur_size is None:
                doc_path = root / doc_rel
                if doc_path.exists() and doc_path.is_file():
                    cur_size = doc_path.stat().st_size
                else:
                    errors.append(f"baseline_check_missing_doc:{doc_rel}")
                    continue
            min_allowed = base_size * 0.95
            baseline_checked[doc_rel] = {
                "baseline_bytes": int(base_size),
                "current_bytes": cur_size,
                "allowed_min": min_allowed,
                "ok": cur_size >= min_allowed,
            }
            if cur_size < min_allowed:
                errors.append(
                    f"plan_shrunk_beyond_tolerance:{doc_rel}:baseline={int(base_size)},current={cur_size},allowed_min={min_allowed:.1f}"
                )

    return {
        "ok": not errors,
        "checked_taxonomy": checked_tax,
        "checked_documents": checked_docs,
        "mermaid_blocks_found": mermaid_blocks,
        "baseline_checked": baseline_checked,
        "errors": sorted(set(errors)),
    }


def _parse_allow_args(allow: list[str] | None, allow_file: Path | None) -> list[str] | None:
    paths: list[str] = []
    if allow:
        paths.extend(allow)
    if allow_file is not None:
        safe_allow = _safe_local_file(allow_file)
        with open(safe_allow, encoding="utf-8-sig") as af:
            raw_lines = af.read().splitlines()
        for line in raw_lines:
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                paths.append(stripped)
    return paths if (allow is not None or allow_file is not None) else None


def _parse_diff_tree_entries(raw: bytes) -> list[tuple[str, str, str]]:
    """Parse `git diff-tree -r --no-commit-id -z` into (status, new_blob_sha, path)."""
    if not raw:
        return []
    tokens = [tok.decode("utf-8", errors="replace") for tok in raw.split(b"\x00") if tok]
    entries: list[tuple[str, str, str]] = []
    idx = 0
    while idx + 1 < len(tokens):
        meta = tokens[idx].lstrip(":").split()
        idx += 1
        if len(meta) < 5:
            break
        new_blob = meta[3]
        status = meta[4]
        if status.startswith(("R", "C")):
            if idx + 1 >= len(tokens):
                break
            path = tokens[idx + 1]
            idx += 2
        else:
            path = tokens[idx]
            idx += 1
        entries.append((status[0], new_blob, path))
    return entries


def _batch_blob_sizes(root: Path, blob_shas: list[str]) -> dict[str, int]:
    """Read exact byte lengths of Git object SHAs via `git cat-file --batch-check`."""
    unique = sorted({sha for sha in blob_shas if sha and not set(sha) == {"0"}})
    if not unique:
        return {}
    real_root = os.path.realpath(os.fspath(root))
    payload = ("\n".join(unique) + "\n").encode("ascii")
    out = subprocess.run(
        ["git", "cat-file", "--batch-check=%(objectname) %(objecttype) %(objectsize)"],
        cwd=real_root,
        input=payload,
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ).stdout.decode("utf-8", errors="replace")
    sizes: dict[str, int] = {}
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[1] == "blob" and parts[2].isdigit():
            sizes[parts[0]] = int(parts[2])
    return sizes


def check_push_safety(
    root: Path,
    commit_range: str,
    max_blob_bytes: int = MAX_STAGED_BLOB_BYTES,
) -> dict[str, Any]:
    """Read-only push-safety audit over `base..head` (GitHub GH001 >100 MiB & forbidden artifacts)."""
    root = Path(root).resolve(strict=True)
    if ".." not in commit_range:
        raise ValueError("commit_range must be in '<base>..<head>' form")
    base_ref, head_ref = commit_range.split("..", 1)
    if not _SAFE_GIT_REF_RE.fullmatch(base_ref) or not _SAFE_GIT_REF_RE.fullmatch(head_ref):
        raise ValueError("invalid git revision reference in commit_range")
    base_sha = run_git(root, "rev-parse", "--verify", "--end-of-options", f"{base_ref}^{{commit}}").decode().strip()
    head_sha = run_git(root, "rev-parse", "--verify", "--end-of-options", f"{head_ref}^{{commit}}").decode().strip()

    rev_raw = run_git(root, "rev-list", "--reverse", f"{base_sha}..{head_sha}").decode("utf-8", errors="replace")
    commits = [c.strip() for c in rev_raw.splitlines() if c.strip()]
    errors: list[str] = []
    max_seen = 0

    for commit_sha in commits:
        short_sha = commit_sha[:8]
        raw_dt = run_git(root, "diff-tree", "-r", "--no-commit-id", "-z", commit_sha)
        dt_entries = _parse_diff_tree_entries(raw_dt)
        blob_sizes = _batch_blob_sizes(root, [sha for st, sha, _ in dt_entries if st != "D"])
        for status, blob_sha, path in dt_entries:
            reason = is_forbidden_staged_path(path, status)
            if reason:
                errors.append(f"forbidden_in_commit:{short_sha}:{reason}")
            if status != "D":
                sz = blob_sizes.get(blob_sha, 0)
                max_seen = max(max_seen, sz)
                if sz > GITHUB_HARD_BLOB_LIMIT_BYTES:
                    errors.append(f"github_gh001_blob_gt_100mib:{short_sha}:{path}:bytes={sz}")
                elif sz > max_blob_bytes:
                    errors.append(f"oversized_blob_gt_limit:{short_sha}:{path}:bytes={sz},limit={max_blob_bytes}")

    return {
        "ok": not errors,
        "base_commit": base_sha,
        "head_commit": head_sha,
        "commits_checked": len(commits),
        "max_blob_seen_bytes": max_seen,
        "errors": sorted(set(errors)),
    }


def _build_cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_staged = sub.add_parser("check-staged", help="Validate staged Git index (fail-closed)")
    p_staged.add_argument("--root", type=Path, default=Path("."))
    p_staged.add_argument("--allow", action="append", default=None, help="Explicitly allowed relative POSIX path")
    p_staged.add_argument("--allow-file", type=Path, default=None, help="File listing allowed paths (one per line)")
    p_staged.add_argument("--max-blob-bytes", type=int, default=MAX_STAGED_BLOB_BYTES)

    p_prot = sub.add_parser("check-protection", help="Validate F-27/F-28 28-crate + monitor & JSON invariants")
    p_prot.add_argument("--root", type=Path, default=Path("."))
    p_prot.add_argument("--expected-crates", type=int, default=EXPECTED_BOUND_LOCAL_CRATES)

    p_doc = sub.add_parser("check-doc-integrity", help="Validate canonical defect taxonomy and plan doc integrity")
    p_doc.add_argument("--root", type=Path, default=Path("."))
    p_doc.add_argument(
        "--baseline-bytes",
        type=Path,
        default=None,
        help="Optional JSON file mapping relative doc paths to baseline byte counts",
    )

    p_push = sub.add_parser("check-push-safety", help="Read-only push-safety audit over base..head")
    p_push.add_argument("--root", type=Path, default=Path("."))
    p_push.add_argument("--range", required=True, dest="commit_range")
    p_push.add_argument("--max-blob-bytes", type=int, default=MAX_STAGED_BLOB_BYTES)

    p_sync = sub.add_parser("sync-manifest", help="Generate deterministic SHA-256 sync manifest for base..head")
    p_sync.add_argument("--root", type=Path, default=Path("."))
    p_sync.add_argument("--range", required=True, dest="commit_range")
    p_sync.add_argument("--output", type=Path, default=None)

    p_verify = sub.add_parser("verify-sync", help="Verify target checkout parity against sync manifest")
    p_verify.add_argument("--target-root", type=Path, required=True)
    p_verify.add_argument("--manifest", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_cli_parser()
    args = parser.parse_args(argv)
    try:
        if args.cmd == "check-staged":
            allow = _parse_allow_args(args.allow, args.allow_file)
            res = check_staged(args.root, allowed_paths=allow, max_blob_bytes=args.max_blob_bytes)
            print(json.dumps(res, indent=2, sort_keys=True))
            return 0 if res["ok"] else 1
        if args.cmd == "check-protection":
            res = check_protection(args.root, expected_crates=args.expected_crates)
            print(json.dumps(res, indent=2, sort_keys=True))
            return 0 if res["ok"] else 1
        if args.cmd == "check-doc-integrity":
            res = check_doc_integrity(args.root, baseline_bytes=args.baseline_bytes)
            print(json.dumps(res, indent=2, sort_keys=True))
            return 0 if res["ok"] else 1
        if args.cmd == "check-push-safety":
            res = check_push_safety(args.root, args.commit_range, max_blob_bytes=args.max_blob_bytes)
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
