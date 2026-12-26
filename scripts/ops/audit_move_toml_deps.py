#!/usr/bin/env python3
"""Audit Move.toml dependencies for all 21 Movy targets without mutating sources.

The source tree is only read. With --build, the complete target root is copied
to a temporary directory first and every sui move build runs there; absolute or
root-escaping local dependencies are rejected before a build. No transaction is
submitted and no file below /srv/shadow/ref is overwritten.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import tomllib
from typing import Any, Callable, Mapping, Sequence

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.movy_dual_solver_sync_orchestrator import ALL_21_MOVY_OBJECT_TARGETS

DEFAULT_MOVE_TARGETS_ROOT = Path("/srv/shadow/ref/move_targets")
MAX_MOVE_TOML_BYTES = 4 * 1024 * 1024
MAX_BUILD_OUTPUT_CHARS = 2000
PROTOCOL_TARGETS = tuple(ALL_21_MOVY_OBJECT_TARGETS)
if len(PROTOCOL_TARGETS) != 21 or len(set(PROTOCOL_TARGETS)) != 21:
    raise RuntimeError("The Move.toml audit requires exactly 21 distinct Movy targets")


def resolve_move_targets_root() -> Path:
    configured = os.environ.get("SHADOW_MOVE_TARGETS_DIR", "").strip()
    return Path(configured) if configured else DEFAULT_MOVE_TARGETS_ROOT


def _resolve_sui_binary(sui_binary: str | None) -> str | None:
    """Resolve path-like inputs before runner cwd changes; names use PATH."""
    configured = (sui_binary or "sui").strip()
    if not configured:
        return None
    if "/" in configured or "\\" in configured:
        return str(Path(configured).expanduser().resolve())
    resolved = shutil.which(configured)
    return str(Path(resolved).resolve()) if resolved else None


def _bounded_output(value: object) -> str:
    return str(value or "")[-MAX_BUILD_OUTPUT_CHARS:]


def _sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _issue(issues: list[str], code: str) -> None:
    if code not in issues:
        issues.append(code)


class UnsafeSymlinkError(ValueError):
    """Raised when a source symlink cannot be represented safely in temp."""

    def __init__(self, issues: Sequence[str]) -> None:
        self.issues = tuple(issues)
        super().__init__(";".join(self.issues))


def _is_link(path: Path) -> bool:
    if path.is_symlink():
        return True
    if os.name == "nt":
        try:
            attributes = os.lstat(path).st_file_attributes
            return bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))
        except OSError:
            return False
    return False


def _path_label(path: Path, boundary: Path) -> str:
    try:
        return path.relative_to(boundary).as_posix()
    except (OSError, ValueError):
        return str(path)


def _validate_symlink(path: Path, boundary: Path, issues: list[str]) -> None:
    if not _is_link(path):
        return
    label = _path_label(path, boundary)
    try:
        target = Path(os.readlink(path))
        resolved = path.resolve()
    except (OSError, RuntimeError, ValueError):
        _issue(issues, f"symlink_unresolvable:{label}")
        return
    if target.is_absolute():
        _issue(issues, f"absolute_symlink:{label}")
    try:
        inside_root = resolved.is_relative_to(boundary)
    except (OSError, ValueError):
        inside_root = False
    if not inside_root:
        _issue(issues, f"symlink_outside_root:{label}")


def _validate_package_symlinks(package_dir: Path, boundary: Path, issues: list[str]) -> None:
    """Reject absolute/root-escaping links without following directory links."""
    _validate_symlink(package_dir, boundary, issues)

    def onerror(exc: OSError) -> None:
        _issue(issues, f"symlink_scan_failed:{type(exc).__name__}")

    try:
        for current, dirnames, filenames in os.walk(
            package_dir, followlinks=False, onerror=onerror
        ):
            for name in sorted(dirnames + filenames):
                _validate_symlink(Path(current) / name, boundary, issues)
    except (OSError, RuntimeError) as exc:
        _issue(issues, f"symlink_scan_failed:{type(exc).__name__}")


def inspect_move_toml(package_dir: Path, root: Path | None = None) -> dict[str, Any]:
    """Read and recursively validate local dependencies without leaving root."""
    package_dir = Path(package_dir)
    boundary = Path(root).resolve() if root is not None else package_dir.parent.resolve()
    manifest = package_dir / "Move.toml"
    result: dict[str, Any] = {
        "package_dir": str(package_dir),
        "move_toml": str(manifest),
        "status": "blocked",
        "issues": [],
        "dependencies": {},
        "local_dependencies": [],
        "source_move_toml_sha256": None,
        "build_safe": False,
    }
    issues: list[str] = result["issues"]
    visited: set[Path] = set()

    def visit(current_package: Path, chain: tuple[str, ...], *, is_root: bool = False) -> None:
        dependency_name = chain[-1] if chain else "root"
        try:
            resolved_package = current_package.resolve()
            if not resolved_package.is_relative_to(boundary):
                if is_root:
                    _issue(issues, "package_outside_move_targets_root")
                return
        except (OSError, RuntimeError, ValueError):
            code = "package_path_unresolvable" if is_root else f"local_dependency_unresolvable:{dependency_name}"
            _issue(issues, code)
            return
        if resolved_package in visited:
            return
        visited.add(resolved_package)
        _validate_package_symlinks(current_package, boundary, issues)
        current_manifest = current_package / "Move.toml"
        if not current_package.is_dir():
            code = "package_directory_missing" if is_root else f"local_dependency_missing:{dependency_name}"
            _issue(issues, code)
            return
        if not current_manifest.is_file():
            code = "move_toml_missing" if is_root else f"local_dependency_move_toml_missing:{dependency_name}"
            _issue(issues, code)
            return
        try:
            if current_manifest.stat().st_size > MAX_MOVE_TOML_BYTES:
                code = "move_toml_too_large" if is_root else f"move_toml_too_large:{dependency_name}"
                _issue(issues, code)
                return
            raw = current_manifest.read_bytes()
            if is_root:
                result["source_move_toml_sha256"] = _sha256(raw)
            document = tomllib.loads(raw.decode("utf-8"))
        except (OSError, UnicodeError, tomllib.TOMLDecodeError) as exc:
            code = "move_toml_unreadable" if is_root else f"move_toml_unreadable:{dependency_name}"
            _issue(issues, f"{code}:{type(exc).__name__}")
            return
        if not isinstance(document.get("package"), Mapping):
            code = "package_section_missing" if is_root else f"dependency_package_section_missing:{dependency_name}"
            _issue(issues, code)
        dependencies = document.get("dependencies", {})
        if not isinstance(dependencies, Mapping):
            code = "dependencies_not_a_table" if is_root else f"dependencies_not_a_table:{dependency_name}"
            _issue(issues, code)
            return
        if is_root:
            result["dependencies"] = {
                str(name): dict(spec) if isinstance(spec, Mapping) else spec
                for name, spec in dependencies.items()
            }
        for raw_name, spec in sorted(dependencies.items(), key=lambda item: str(item[0])):
            name = str(raw_name)
            if not isinstance(spec, Mapping):
                _issue(issues, f"dependency_not_a_table:{name}")
                continue
            local = spec.get("local", spec.get("path"))
            if local is None:
                continue
            if not isinstance(local, str) or not local.strip():
                _issue(issues, f"local_dependency_invalid:{name}")
                continue
            raw_path = Path(local.strip())
            configured_path = raw_path if raw_path.is_absolute() else current_package / raw_path
            _validate_symlink(configured_path, boundary, issues)
            try:
                resolved = configured_path.resolve()
            except (OSError, RuntimeError, ValueError):
                _issue(issues, f"local_dependency_unresolvable:{name}")
                continue
            try:
                inside_root = resolved.is_relative_to(boundary)
            except (OSError, ValueError):
                inside_root = False
            exists = resolved.is_dir()
            move_toml_present = (resolved / "Move.toml").is_file() if exists else False
            result["local_dependencies"].append({
                "name": name,
                "configured": local,
                "resolved": str(resolved),
                "absolute": raw_path.is_absolute(),
                "exists": exists,
                "move_toml_present": move_toml_present,
                "declared_by": str(current_package),
                "dependency_chain": list(chain + (name,)),
            })
            if raw_path.is_absolute():
                _issue(issues, f"absolute_local_dependency:{name}")
            if not inside_root:
                _issue(issues, f"local_dependency_outside_root:{name}")
            if not exists:
                _issue(issues, f"local_dependency_missing:{name}")
            elif not move_toml_present:
                _issue(issues, f"local_dependency_move_toml_missing:{name}")
            if raw_path.is_absolute() or not inside_root or not exists or not move_toml_present:
                continue
            visit(resolved, chain + (name,))

    visit(package_dir, (), is_root=True)
    result["build_safe"] = not issues
    result["status"] = "ok" if not issues else "blocked"
    return result


def _copy_source_tree_to_temp(source_root: Path, temporary_root: Path) -> None:
    """Copy only safe relative symlinks and exclude generated VCS/build data."""
    boundary = source_root.resolve()
    issues: list[str] = []
    _validate_package_symlinks(source_root, boundary, issues)
    if issues:
        raise UnsafeSymlinkError(issues)
    shutil.copytree(
        source_root,
        temporary_root,
        symlinks=True,
        ignore=shutil.ignore_patterns(".git", "build", "__pycache__"),
        dirs_exist_ok=True,
    )


def audit_move_toml_deps(
    move_targets_root: str | Path | None = None,
    *,
    build: bool = False,
    sui_binary: str | None = None,
    timeout_s: float = 120.0,
    runner: Callable[..., Any] = subprocess.run,
) -> dict[str, Any]:
    """Audit all 21 targets; optionally build only temporary source copies."""
    source_root = Path(move_targets_root or resolve_move_targets_root()).resolve()
    results: dict[str, dict[str, Any]] = {}
    for target in PROTOCOL_TARGETS:
        results[target] = inspect_move_toml(source_root / target, source_root)

    resolved_sui = _resolve_sui_binary(sui_binary)
    if build and not resolved_sui:
        for result in results.values():
            if result["build_safe"]:
                result["build"] = {"status": "blocked", "reason": "sui_not_found", "temp_copy": True}
                _issue(result["issues"], "sui_not_found")
                result["status"] = "blocked"
    elif build and any(result["build_safe"] for result in results.values()):
        try:
            with tempfile.TemporaryDirectory(prefix="shadow-move-toml-audit-") as temp_dir:
                temp_base = Path(temp_dir).resolve()
                temp_root = temp_base / "move_targets"
                _copy_source_tree_to_temp(source_root, temp_root)
                resolved_temp_root = temp_root.resolve()
                if not resolved_temp_root.is_relative_to(temp_base):
                    raise OSError("temporary_build_root_escapes_temp_base")
                for target, result in results.items():
                    if not result["build_safe"]:
                        result["build"] = {"status": "skipped", "reason": "manifest_blocked", "temp_copy": True}
                        continue
                    try:
                        temp_package = (temp_root / target).resolve()
                        if not temp_package.is_relative_to(resolved_temp_root) or not temp_package.is_dir():
                            raise ValueError("temporary_build_package_outside_root")
                    except (OSError, RuntimeError, ValueError):
                        result["build"] = {
                            "status": "blocked",
                            "reason": "unsafe_temp_build_path",
                            "temp_copy": True,
                        }
                        _issue(result["issues"], "unsafe_temp_build_path")
                        result["status"] = "blocked"
                        continue
                    command = [str(resolved_sui), "move", "build", "--path", str(temp_package)]
                    build_result: dict[str, Any] = {
                        "status": "blocked",
                        "temp_copy": True,
                        "command": command,
                    }
                    try:
                        completed = runner(
                            command,
                            cwd=str(temp_package),
                            capture_output=True,
                            text=True,
                            timeout=float(timeout_s),
                        )
                        exit_code = int(completed.returncode)
                        build_result["exit_code"] = exit_code
                        build_result["stdout_tail"] = _bounded_output(completed.stdout)
                        build_result["stderr_tail"] = _bounded_output(completed.stderr)
                        build_result["status"] = "passed" if exit_code == 0 else "failed"
                    except (OSError, subprocess.SubprocessError, ValueError) as exc:
                        build_result["status"] = "failed"
                        build_result["error"] = type(exc).__name__
                    result["build"] = build_result
                    if build_result["status"] != "passed":
                        _issue(result["issues"], "temp_build_failed")
                        result["status"] = "blocked"
        except UnsafeSymlinkError as exc:
            for result in results.values():
                if result["build_safe"]:
                    result["build"] = {
                        "status": "blocked",
                        "reason": "unsafe_symlink",
                        "issues": list(exc.issues),
                        "temp_copy": True,
                    }
                    for code in exc.issues:
                        _issue(result["issues"], code)
                    result["status"] = "blocked"
        except (OSError, shutil.Error) as exc:
            for result in results.values():
                if result["build_safe"]:
                    result["build"] = {
                        "status": "failed",
                        "reason": f"temporary_copy_failed:{type(exc).__name__}",
                        "temp_copy": True,
                    }
                    _issue(result["issues"], "temporary_copy_failed")
                    result["status"] = "blocked"

    source_unchanged = True
    for target, result in results.items():
        before = result.get("source_move_toml_sha256")
        if not before:
            continue
        try:
            after = _sha256((source_root / target / "Move.toml").read_bytes())
        except OSError:
            after = None
        result["source_unchanged"] = after == before
        source_unchanged = source_unchanged and after == before

    blocked = [target for target, result in results.items() if result["status"] != "ok"]
    build_passed = sum(1 for result in results.values() if (result.get("build") or {}).get("status") == "passed")
    return {
        "schema_version": "pkg155_move_toml_deps_audit_v1",
        "move_targets_root": str(source_root),
        "protocols_total": len(PROTOCOL_TARGETS),
        "protocols": results,
        "ok_count": len(PROTOCOL_TARGETS) - len(blocked),
        "blocked_count": len(blocked),
        "blocked_targets": blocked,
        "build_requested": bool(build),
        "build_passed_count": build_passed,
        "source_readonly": True,
        "source_unchanged": source_unchanged,
        "temporary_builds_only": True,
        "mainnet_transaction_count": 0,
        "ok": not blocked and source_unchanged,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--move-targets-root", type=Path, default=resolve_move_targets_root())
    parser.add_argument("--build", action="store_true", help="Build all safe manifests in a temporary copy.")
    parser.add_argument("--sui-binary", default=None)
    parser.add_argument("--timeout", type=float, default=120.0, help="Per-package build timeout in seconds.")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.timeout <= 0:
        raise SystemExit("--timeout must be positive")
    report = audit_move_toml_deps(
        args.move_targets_root,
        build=args.build,
        sui_binary=args.sui_binary,
        timeout_s=args.timeout,
    )
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
