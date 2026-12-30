#!/usr/bin/env python3
"""Honest Certora CVLM (`cvl-move-proto`) AST/Rule Parser & Prover Wrapper.

Parses real `cvlm::manifest::{rule,no_abort_rule,summary,ghost,target}` declarations,
`#[rule]` attributes, `cvlm_assert*` / `cvlm_assume*` calls, and `cvl-move-proto`
summary libraries, while refusing to fabricate formal verification verdicts when
`certoraSuiProver` / `certoraRun` or `CERTORAKEY` is unavailable.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CVLM_CANDIDATES = (
    os.environ.get("SHADOW_CVLM_ROOT", ""),
    "/mnt/disks/shadow-data/upstream_frameworks/cvl-move-proto",
    str(REPO_ROOT / "external_frameworks" / "cvl-move-proto"),
    str(REPO_ROOT / "external_frameworks" / "certora"),
)
EXCLUDED_DIRS = {"build", "target", ".git", "node_modules"}


def _allowed_local_roots() -> tuple[Path, ...]:
    roots = [REPO_ROOT.resolve(), Path.cwd().resolve(), Path(tempfile.gettempdir()).resolve()]
    for key in ("SHADOW_ALLOWED_LOCAL_ROOTS", "SHADOW_DATA_ROOT", "SHADOW_MOVE_TARGETS_DIR", "SHADOW_CVLM_ROOT"):
        raw = os.environ.get(key, "").strip()
        if raw:
            roots.extend(Path(item).resolve() for item in raw.split(os.pathsep) if item.strip())
    roots.append(Path("/mnt/disks/shadow-data/upstream_frameworks").resolve())
    return tuple(roots)


def _resolve_allowed_path(raw: str | Path, *, allowed_roots: tuple[Path, ...] | None = None) -> Path:
    """Resolve a caller path and reject traversal outside explicit SHADOW roots (S8707)."""
    resolved = Path(raw).resolve()
    roots = allowed_roots or _allowed_local_roots()
    if not any(resolved == root or resolved.is_relative_to(root) for root in roots):
        raise ValueError(f"Path outside allowed SHADOW roots rejected: {resolved}")
    return resolved

RE_MODULE = re.compile(r"^\s*module\s+([A-Za-z0-9_@]+::[A-Za-z0-9_]+)\s*[;{]", re.M)
RE_FUN = re.compile(r"^\s*(?:public(?:\([^)]*\))?\s+)?(?:entry\s+)?fun\s+([A-Za-z_][A-Za-z0-9_]*)", re.M)
RE_RULE_ATTR = re.compile(r"#\[\s*rule\s*\]\s*(?:public(?:\([^)]*\))?\s+)?fun\s+([A-Za-z_][A-Za-z0-9_]*)")
RE_MANIFEST_RULE = re.compile(r'(?:cvlm::manifest::)?(no_abort_rule|rule)\s*\(\s*b"([^"]+)"\s*\)')
RE_MANIFEST_SUMMARY = re.compile(
    r'(?:cvlm::manifest::)?summary\s*\(\s*b"([^"]+)"\s*,\s*([^,]+?)\s*,\s*b"([^"]+)"\s*,\s*b"([^"]+)"\s*\)'
)
RE_MANIFEST_GHOST = re.compile(r'(?:cvlm::manifest::)?ghost\s*\(\s*b"([^"]+)"\s*\)')
RE_MANIFEST_TARGET = re.compile(
    r'(?:cvlm::manifest::)?target\s*\(\s*([^,]+?)\s*,\s*b"([^"]+)"\s*,\s*b"([^"]+)"\s*\)'
)
RE_ASSERT_CALL = re.compile(
    r"(?:cvlm::asserts::)?(cvlm_assert_msg|cvlm_assert|cvlm_satisfy_msg|cvlm_satisfy)\s*!?\s*\("
)
RE_ASSUME_CALL = re.compile(r"(?:cvlm::asserts::)?cvlm_assume(?:_msg)?\s*\(")
RE_GHOST_OP = re.compile(r"(?:cvlm::ghost::)?(ghost_read|ghost_write|ghost_destroy)\b")


def _atomic_write_json(path: Path, payload: Any) -> None:
    path = _resolve_allowed_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent,
            prefix=f".{path.name}.", suffix=".tmp", delete=False,
        ) as handle:
            tmp = Path(handle.name)
            json.dump(payload, handle, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def find_cvlm_root(explicit: str | None = None) -> Path | None:
    """Locate the `cvl-move-proto` Move library root."""
    candidates = [explicit] if explicit else []
    candidates.extend(DEFAULT_CVLM_CANDIDATES)
    for raw in candidates:
        if not raw:
            continue
        try:
            candidate = _resolve_allowed_path(raw)
        except ValueError:
            if explicit:
                raise
            continue
        if (candidate / "cvlm" / "Move.toml").is_file():
            return candidate
    return None


def inspect_cvlm_proto(cvlm_root: Path | None) -> tuple[list[str], list[str], int]:
    """Return core cvlm modules, summary modules, and summary declarations count."""
    if cvlm_root is None:
        return [], [], 0
    core_dir = cvlm_root / "cvlm" / "sources"
    summaries_dir = cvlm_root / "certora_sui_summaries" / "sources"
    core_modules = sorted(p.name for p in core_dir.glob("*.move")) if core_dir.is_dir() else []
    summary_modules = sorted(p.name for p in summaries_dir.glob("*.move")) if summaries_dir.is_dir() else []
    summary_decls = 0
    if summaries_dir.is_dir():
        for sf in summaries_dir.glob("*.move"):
            text = sf.read_text(encoding="utf-8", errors="ignore")
            summary_decls += len(RE_MANIFEST_SUMMARY.findall(text))
    return core_modules, summary_modules, summary_decls


def collect_move_files(package_dir: Path) -> list[Path]:
    """Collect Move source files inside a package while skipping build/target artifacts."""
    if not package_dir.is_dir():
        return []
    files: list[Path] = []
    for root, dirs, names in os.walk(package_dir):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDED_DIRS)
        for name in sorted(names):
            if name.endswith(".move"):
                files.append(Path(root) / name)
    return files


def _line_number(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def parse_cvlm_package(package_dir: Path) -> dict[str, Any]:
    """Extract CVLM rules, manifests, ghosts, targets, and assertions from Move sources."""
    move_files = collect_move_files(package_dir)
    parsed_rules: list[dict[str, Any]] = []
    parsed_summaries: list[dict[str, Any]] = []
    parsed_ghosts: list[dict[str, Any]] = []
    parsed_targets: list[dict[str, Any]] = []
    assert_sites: list[dict[str, Any]] = []
    assume_sites_count = 0
    ghost_ops_count = 0

    for mf in move_files:
        text = mf.read_text(encoding="utf-8", errors="ignore")
        rel = os.path.relpath(mf, package_dir)
        mod_match = RE_MODULE.search(text)
        module_name = mod_match.group(1) if mod_match else mf.stem
        uses_cvlm_manifest = "cvlm::manifest" in text

        if uses_cvlm_manifest:
            for match in RE_MANIFEST_RULE.finditer(text):
                parsed_rules.append(
                    {
                        "file": rel,
                        "line": _line_number(text, match.start()),
                        "module": module_name,
                        "rule_name": match.group(2),
                        "kind": f"manifest_{match.group(1)}",
                    }
                )
            for match in RE_MANIFEST_SUMMARY.finditer(text):
                parsed_summaries.append(
                    {
                        "file": rel,
                        "line": _line_number(text, match.start()),
                        "module": module_name,
                        "summary_fn": match.group(1),
                        "target": f"{match.group(2).strip()}::{match.group(3)}::{match.group(4)}",
                    }
                )
            for match in RE_MANIFEST_GHOST.finditer(text):
                parsed_ghosts.append(
                    {
                        "file": rel,
                        "line": _line_number(text, match.start()),
                        "module": module_name,
                        "ghost_fn": match.group(1),
                    }
                )
            for match in RE_MANIFEST_TARGET.finditer(text):
                parsed_targets.append(
                    {
                        "file": rel,
                        "line": _line_number(text, match.start()),
                        "module": module_name,
                        "target": f"{match.group(1).strip()}::{match.group(2)}::{match.group(3)}",
                    }
                )

        for match in RE_RULE_ATTR.finditer(text):
            parsed_rules.append(
                {
                    "file": rel,
                    "line": _line_number(text, match.start()),
                    "module": module_name,
                    "rule_name": match.group(1),
                    "kind": "rule_attribute",
                }
            )

        for match in RE_ASSERT_CALL.finditer(text):
            assert_sites.append(
                {
                    "file": rel,
                    "line": _line_number(text, match.start()),
                    "module": module_name,
                    "kind": match.group(1),
                }
            )

        assume_sites_count += len(RE_ASSUME_CALL.findall(text))
        ghost_ops_count += len(RE_GHOST_OP.findall(text))

    return {
        "move_files": move_files,
        "parsed_rules": parsed_rules,
        "parsed_summaries": parsed_summaries,
        "parsed_ghosts": parsed_ghosts,
        "parsed_targets": parsed_targets,
        "assert_sites": assert_sites,
        "assume_sites_count": assume_sites_count,
        "ghost_ops_count": ghost_ops_count,
    }


def find_real_certora_prover() -> str | None:
    """Locate an authentic `certoraSuiProver` / `certoraRun` binary (never this wrapper)."""
    self_resolved = Path(__file__).resolve()
    candidates = [
        os.environ.get("SHADOW_CERTORA_BIN", ""),
        shutil.which("certoraSuiProver") or "",
        shutil.which("certoraRun") or "",
        shutil.which("certoraSuiProver.exe") or "",
        shutil.which("certoraRun.exe") or "",
        "/usr/local/bin/certoraSuiProver",
        "/usr/local/bin/certoraRun",
    ]
    for raw in candidates:
        if not raw:
            continue
        p = Path(raw)
        if not p.is_file() or not os.access(p, os.X_OK):
            continue
        try:
            if p.resolve() == self_resolved:
                continue
        except OSError:
            pass
        return str(p)
    return None


def run_verify(args: argparse.Namespace) -> int:
    """Parse CVLM specs and either fail honestly (127/2) or invoke `certoraSuiProver`."""
    output_json = _resolve_allowed_path(args.output_json) if args.output_json else None
    package_dir = _resolve_allowed_path(args.package)
    if not package_dir.is_dir():
        err_payload = {
            "framework": "certora_cvlm_proto",
            "wrapper": "scripts/cvlm_honest_wrapper.py",
            "status": "PACKAGE_NOT_FOUND",
            "verified": False,
            "package": str(package_dir),
            "exit_code": 2,
        }
        if output_json:
            _atomic_write_json(output_json, err_payload)
        print(json.dumps(err_payload, indent=2))
        return 2

    cvlm_root = find_cvlm_root(args.cvlm_root)
    core_modules, summary_modules, summary_decls = inspect_cvlm_proto(cvlm_root)
    parsed = parse_cvlm_package(package_dir)

    parsed_rules = parsed["parsed_rules"]
    matched_rules = (
        [r for r in parsed_rules if args.rule in r["rule_name"] or args.rule in r["module"]]
        if args.rule
        else parsed_rules
    )

    prover_bin = find_real_certora_prover()
    certora_key_present = bool(os.environ.get("CERTORAKEY", "").strip())
    missing_requirements: list[str] = []
    if not prover_bin:
        missing_requirements.append("certoraSuiProver / certoraRun binary not installed")
    if not certora_key_present:
        missing_requirements.append("CERTORAKEY environment variable not set")

    payload: dict[str, Any] = {
        "framework": "certora_cvlm_proto",
        "wrapper": "scripts/cvlm_honest_wrapper.py",
        "status": "BLOCKED_BY_MISSING_CERTORA_PROVER",
        "verified": False,
        "execution_mode": "AST_AND_MANIFEST_PARSE_ONLY",
        "prover_backend_installed": bool(prover_bin),
        "prover_binary_path": prover_bin,
        "certora_key_present": certora_key_present,
        "missing_requirements": missing_requirements,
        "package": str(package_dir),
        "move_toml_present": (package_dir / "Move.toml").is_file(),
        "rule_filter": args.rule,
        "move_sources_count": len(parsed["move_files"]),
        "cvlm_proto_root": str(cvlm_root) if cvlm_root else None,
        "cvlm_core_modules_count": len(core_modules),
        "certora_sui_summaries_count": len(summary_modules),
        "certora_sui_summary_decls_count": summary_decls,
        "cvlm_core_modules": core_modules,
        "certora_sui_summaries": summary_modules,
        "parsed_rules_count": len(parsed_rules),
        "matched_rules_count": len(matched_rules),
        "parsed_rules": parsed_rules,
        "matched_rules": matched_rules,
        "parsed_summaries": parsed["parsed_summaries"],
        "parsed_ghosts": parsed["parsed_ghosts"],
        "parsed_targets": parsed["parsed_targets"],
        "assert_sites_count": len(parsed["assert_sites"]),
        "assert_sites": parsed["assert_sites"],
        "assume_sites_count": parsed["assume_sites_count"],
        "ghost_ops_count": parsed["ghost_ops_count"],
        "exit_code": 127,
    }

    if missing_requirements:
        if output_json:
            _atomic_write_json(output_json, payload)
        print(json.dumps(payload, indent=2))
        print(
            f"BLOCKED_BY_MISSING_CERTORA_PROVER: {'; '.join(missing_requirements)} "
            f"(parsed_rules={len(parsed_rules)}, assert_sites={len(parsed['assert_sites'])})",
            file=sys.stderr,
        )
        return 127

    cmd = [prover_bin]
    if args.rule:
        cmd.extend(["--rule", args.rule])
    try:
        proc = subprocess.run(cmd, cwd=str(package_dir), capture_output=True, text=True, timeout=120)
        payload["status"] = "EXECUTED_CERTORA_PROVER" if proc.returncode == 0 else "CERTORA_PROVER_FAILED"
        payload["execution_mode"] = "CERTORA_CLOUD_PROVER"
        payload["exit_code"] = proc.returncode
        payload["prover_stdout"] = proc.stdout
        payload["prover_stderr"] = proc.stderr
        exit_rc = proc.returncode
    except (OSError, subprocess.TimeoutExpired) as exc:
        payload["status"] = f"CERTORA_EXEC_ERROR({exc.__class__.__name__})"
        payload["execution_mode"] = "CERTORA_CLOUD_PROVER"
        payload["exit_code"] = 124 if isinstance(exc, subprocess.TimeoutExpired) else 127
        payload["prover_stdout"] = ""
        payload["prover_stderr"] = str(exc)
        exit_rc = payload["exit_code"]
    if output_json:
        _atomic_write_json(output_json, payload)
    print(json.dumps(payload, indent=2))
    return exit_rc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cvlm",
        description="Project SHADOW Honest Certora CVLM (`cvl-move-proto`) Parser & Prover Wrapper",
    )
    parser.add_argument("--version", action="store_true", help="Print wrapper and prover availability status")
    sub = parser.add_subparsers(dest="cmd")

    vp = sub.add_parser("verify", help="Parse CVLM rules and invoke certoraSuiProver if available")
    vp.add_argument("package_pos", nargs="?", default=None, help="Move package directory (optional positional)")
    vp.add_argument("--package", default=None, help="Move package directory (defaults to CWD)")
    vp.add_argument("--rule", default=None, help="Optional rule name/module filter")
    vp.add_argument("--output-json", default=None, help="Optional path to write JSON output atomically")
    vp.add_argument("--cvlm-root", default=None, help="Optional path to cvl-move-proto checkout")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.version:
        prover_bin = find_real_certora_prover()
        has_key = bool(os.environ.get("CERTORAKEY", "").strip())
        print(
            f"cvlm-honest-wrapper 1.0.0 "
            f"(certoraSuiProver={prover_bin or 'MISSING'}, CERTORAKEY={'SET' if has_key else 'UNSET'})"
        )
        return 0
    if args.cmd != "verify":
        parser.print_help()
        return 0
    if not args.package:
        args.package = args.package_pos or os.getcwd()
    return run_verify(args)


if __name__ == "__main__":
    raise SystemExit(main())
