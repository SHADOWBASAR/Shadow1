#!/usr/bin/env python3
"""Run real Move-2024 sui-prover specs and emit honest activation evidence.

The script deliberately separates readiness from proof:
* --version/binary probes never increment verified counters.
* Only packages containing real Move-2024 spec(prove) annotations are run.
* Quarantine, calibration, mock, and generated model-spec packages are rejected.
* A verified counter is emitted only for a clean, non-vacuous prover result.

No remote execution is performed. VM inventory/version checks can be done
separately with read-only SSH probes; this program executes only local binaries.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SPEC_ROOTS = (
    REPO_ROOT / "external_frameworks" / "sui-prover" / "prover-core-libs" / "specs",
    REPO_ROOT / "external_frameworks" / "sui-prover" / "packages",
)
EXPECTED_BOOGIE_VERSION = "3.5.8"
MOVE_MAGIC = b"\xa1\x1c\xeb\x0b"
DEFAULT_HYDRATION_TARGETS = (
    "aftermath",
    "bluefin",
    "bucket",
    "cetus_clmm",
    "deepbook",
    "flowx",
)

_EXCLUDED_COMPONENTS = {
    "quarantine",
    "model_specs_quarantine",
    "mock",
    "mocks",
    "mock_specs",
    "defensive_audit",
    "isolated_markets",
    "calibration",
    "calibration_harness",
    "patched_controls",
    "testdata",
    "test_data",
    "tests",
}
_EXCLUDED_TEXT_MARKERS = (
    "CALIBRATION_ONLY",
    "CALIBRATION_HARNESS",
    "MODEL_SPEC_BOUND_TO_TARGET_DIGEST",
    "SHADOW_MODEL_SPEC",
    "MOCK_SPEC",
)

# Matches both #[spec(prove)] and Move-2024
# #[mode(spec), ext(spec(prove, target = ...))]. Anchoring at '#' avoids
# counting examples in comments as executable specifications.
_PROVE_RE = re.compile(
    r"^[ \t]*#\s*\[\s*"
    r"(?:mode\s*\(\s*spec\s*\)\s*,\s*)?"
    r"(?:ext\s*\(\s*)?spec\s*\(\s*prove\b",
    re.MULTILINE,
)
_MODULE_RE = re.compile(r"\bmodule\s+([A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_][A-Za-z0-9_]*)?)")
_FUN_RE = re.compile(r"\bfun\s+([A-Za-z_][A-Za-z0-9_]*)")
_TARGET_RE = re.compile(
    r"\btarget\s*=\s*([A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_][A-Za-z0-9_]*){1,2})"
)
_EDITION_RE = re.compile(r"\bedition\s*=\s*[\"']([^\"']+)[\"']")
_ANSI_RE = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")


@dataclass(frozen=True)
class SpecDefinition:
    spec_id: str
    function: str
    target: str | None
    source_path: str
    line: int
    source_sha256: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "spec_id": self.spec_id,
            "function": self.function,
            "target": self.target,
            "source_path": self.source_path,
            "line": self.line,
            "source_sha256": self.source_sha256,
        }


@dataclass(frozen=True)
class SpecPackage:
    path: Path
    manifest: Path
    edition: str
    specs: tuple[SpecDefinition, ...]
    manifest_sha256: str
    source_sha256: str
    provenance: str

    @property
    def annotated_specs_count(self) -> int:
        return len(self.specs)

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": str(self.path),
            "manifest": str(self.manifest),
            "edition": self.edition,
            "provenance": self.provenance,
            "annotated_specs_count": self.annotated_specs_count,
            "manifest_sha256": self.manifest_sha256,
            "source_sha256": self.source_sha256,
            "specs": [spec.as_dict() for spec in self.specs],
        }


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _path_excluded(path: Path) -> bool:
    components = {part.lower() for part in path.parts}
    if components & _EXCLUDED_COMPONENTS:
        return True
    lowered = str(path).lower()
    return any(marker in lowered for marker in ("model_specs_quarantine", "navi_prime_mock"))


def _source_digest(sources: Sequence[Path], root: Path) -> str:
    digest = hashlib.sha256()
    for source in sorted(sources):
        try:
            relative = source.relative_to(root).as_posix()
        except ValueError:
            relative = source.name
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(source.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _parse_spec_definitions(sources: Sequence[Path], root: Path) -> tuple[SpecDefinition, ...]:
    definitions: list[SpecDefinition] = []
    for source in sorted(sources):
        raw = source.read_bytes()
        text = raw.decode("utf-8", errors="replace")
        source_hash = _sha256(raw)
        for match in _PROVE_RE.finditer(text):
            window = text[match.start() : match.start() + 1800]
            function_match = _FUN_RE.search(window)
            if function_match is None:
                continue
            function = function_match.group(1)
            attribute_window = window[: function_match.start()]
            target_match = _TARGET_RE.search(attribute_window)
            target = target_match.group(1) if target_match else None
            preceding = text[: match.start()]
            modules = list(_MODULE_RE.finditer(preceding))
            module = modules[-1].group(1) if modules else source.stem
            spec_id = target or f"{module}::{function}"
            definitions.append(
                SpecDefinition(
                    spec_id=spec_id,
                    function=function,
                    target=target,
                    source_path=str(source),
                    line=text.count("\n", 0, match.start()) + 1,
                    source_sha256=source_hash,
                )
            )
    return tuple(definitions)


def load_spec_package(package_path: str | Path, *, require_prove: bool = True) -> SpecPackage:
    """Load one real Move-2024 spec package or raise a provenance error."""
    path = Path(package_path).expanduser().resolve()
    if _path_excluded(path):
        raise ValueError(f"EXCLUDED_SPEC_PROVENANCE:{path}")
    manifest = path / "Move.toml"
    if not manifest.is_file():
        raise ValueError(f"MISSING_MOVE_MANIFEST:{path}")
    manifest_bytes = manifest.read_bytes()
    manifest_text = manifest_bytes.decode("utf-8", errors="replace")
    if any(marker in manifest_text for marker in _EXCLUDED_TEXT_MARKERS):
        raise ValueError(f"EXCLUDED_SPEC_MANIFEST:{path}")
    edition_match = _EDITION_RE.search(manifest_text)
    edition = edition_match.group(1) if edition_match else ""
    if not edition.startswith("2024"):
        raise ValueError(f"NOT_MOVE_2024_SPEC:{path}")
    sources = sorted(path.glob("sources/*.move"))
    if not sources:
        raise ValueError(f"NO_SPEC_SOURCES:{path}")
    for source in sources:
        body = source.read_text(encoding="utf-8", errors="replace")
        if any(marker in body for marker in _EXCLUDED_TEXT_MARKERS):
            raise ValueError(f"EXCLUDED_SPEC_SOURCE:{source}")
    specs = _parse_spec_definitions(sources, path)
    if require_prove and not specs:
        raise ValueError(f"NO_PROVE_SPECS:{path}")
    provenance = (
        "TARGET_BOUND_COMPANION_SPEC"
        if "[TARGET_BOUND_COMPANION_SPEC]" in manifest_text
        else "REAL_MOVE2024_SPEC"
    )
    return SpecPackage(
        path=path,
        manifest=manifest,
        edition=edition,
        specs=specs,
        manifest_sha256=_sha256(manifest_bytes),
        source_sha256=_source_digest(sources, path),
        provenance=provenance,
    )


def discover_spec_inventory(
    roots: Iterable[str | Path] | str | Path | None = None,
    *,
    include_unproven: bool = False,
) -> dict[str, Any]:
    """Return accepted real packages plus explicit rejection reasons."""
    if roots is None:
        root_list = list(DEFAULT_SPEC_ROOTS)
    elif isinstance(roots, (str, Path)):
        root_list = [roots]
    else:
        root_list = list(roots)
    manifests: list[Path] = []
    for raw_root in root_list:
        root = Path(raw_root).expanduser()
        if root.is_file() and root.name == "Move.toml":
            manifests.append(root)
        elif (root / "Move.toml").is_file():
            manifests.append(root / "Move.toml")
        elif root.is_dir():
            manifests.extend(sorted(root.rglob("Move.toml")))
    packages: list[SpecPackage] = []
    rejected: list[dict[str, str]] = []
    seen: set[str] = set()
    for manifest in sorted(set(manifests), key=lambda item: str(item).lower()):
        key = str(manifest.resolve())
        if key in seen:
            continue
        seen.add(key)
        try:
            package = load_spec_package(manifest.parent, require_prove=not include_unproven)
        except (OSError, ValueError) as exc:
            rejected.append({"path": str(manifest.parent), "reason": str(exc)})
            continue
        packages.append(package)
    return {
        "packages": packages,
        "rejected": rejected,
        "roots": [str(Path(root).expanduser()) for root in root_list],
    }


def discover_spec_packages(
    roots: Iterable[str | Path] | str | Path | None = None,
    *,
    include_unproven: bool = False,
) -> list[SpecPackage]:
    """Discover only packages eligible for a real proof run."""
    return discover_spec_inventory(roots, include_unproven=include_unproven)["packages"]


def select_real_spec_packages(
    roots: Iterable[str | Path] | str | Path | None = None,
) -> list[Path]:
    """Path convenience API for operational callers."""
    return [package.path for package in discover_spec_packages(roots)]


def resolve_binary(binary: str | Path) -> str | None:
    raw = str(binary).strip()
    if not raw:
        return None
    candidate = Path(raw).expanduser()
    if candidate.is_file():
        return str(candidate.resolve())
    return shutil.which(raw)


def probe_binary(
    binary: str | Path,
    *,
    version_args: Sequence[str] = ("--version",),
    timeout: float = 10.0,
) -> dict[str, Any]:
    """Read-only readiness probe; this function never returns proof counters."""
    resolved = resolve_binary(binary)
    result: dict[str, Any] = {
        "requested": str(binary),
        "path": resolved,
        "available": False,
        "status": "UNAVAILABLE",
        "version": None,
        "probe_args": list(version_args),
        "readiness_only": True,
        "exit_code": None,
    }
    if resolved is None:
        result["error"] = "BINARY_NOT_FOUND"
        return result
    try:
        completed = subprocess.run(
            [resolved, *version_args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        result.update(status="TIMEOUT", error="VERSION_PROBE_TIMEOUT")
        return result
    except OSError as exc:
        result.update(status="UNAVAILABLE", error=f"{type(exc).__name__}:{exc}")
        return result
    stdout = completed.stdout or ""
    stderr = completed.stderr or ""
    combined = "\n".join(part for part in (stdout.strip(), stderr.strip()) if part)
    result["exit_code"] = completed.returncode
    result["stdout_tail"] = stdout[-1000:]
    result["stderr_tail"] = stderr[-1000:]
    if completed.returncode != 0:
        result.update(status="ERROR", error="VERSION_PROBE_EXIT")
        return result
    version_line = next((line.strip() for line in combined.splitlines() if line.strip()), "")
    result.update(
        available=True,
        status="OK",
        version=version_line or None,
        version_text=combined[-4000:],
    )
    if not version_line:
        result.update(available=False, status="ERROR", error="EMPTY_VERSION_OUTPUT")
    return result


def _normalise_version(text: str | None) -> str | None:
    if not text:
        return None
    match = re.search(r"(?<!\d)(\d+\.\d+\.\d+(?:\.\d+)?)(?!\d)", text)
    if not match:
        return None
    value = match.group(1)
    if value.count(".") == 3 and value.endswith(".0"):
        value = value[:-2]
    return value


def probe_toolchain(
    prover_bin: str | Path = "sui-prover",
    boogie_bin: str | Path = "boogie",
    z3_bin: str | Path = "z3",
    *,
    expected_boogie: str = EXPECTED_BOOGIE_VERSION,
    timeout: float = 10.0,
) -> dict[str, Any]:
    prover = probe_binary(prover_bin, version_args=("--version",), timeout=timeout)
    # Boogie uses /version; --version is an unknown switch on the deployed CLI.
    boogie = probe_binary(boogie_bin, version_args=("/version",), timeout=timeout)
    z3 = probe_binary(z3_bin, version_args=("--version",), timeout=timeout)
    observed = _normalise_version(boogie.get("version"))
    expected = _normalise_version(expected_boogie)
    compatible = observed is not None and observed == expected
    contract_status = "OK" if compatible else ("VERSION_MISMATCH" if observed else "UNAVAILABLE")
    return {
        "prover": prover,
        "boogie": boogie,
        "z3": z3,
        "boogie_contract": {
            "expected_version": expected_boogie,
            "observed_version": observed,
            "compatible": compatible,
            "status": contract_status,
            "probe": "boogie /version",
        },
    }


def _named_count(text: str, name: str) -> int | None:
    # Accept both line-oriented telemetry and JSON-ish adapter output.
    matches = re.findall(rf"(?im)^\s*[\"']?{re.escape(name)}[\"']?\s*[:=]\s*(\d+)", text)
    return int(matches[-1]) if matches else None


def _boogie_counts(text: str) -> tuple[int, int]:
    verified: list[int] = []
    errors: list[int] = []
    for line in text.splitlines():
        lower = line.lower()
        if "finished with" not in lower or "verified" not in lower:
            continue
        verified_match = re.search(r"(\d+)\s+verified\b", lower)
        error_match = re.search(r"(\d+)\s+errors?\b", lower)
        if verified_match:
            verified.append(int(verified_match.group(1)))
            errors.append(int(error_match.group(1)) if error_match else 0)
    # A package can print per-procedure and final summaries. Taking the
    # largest single summary avoids adding the same VC twice.
    return (max(verified), max(errors)) if verified else (0, 0)


def parse_prover_output(
    exit_code: int,
    stdout: str,
    stderr: str = "",
    *,
    annotated_specs_count: int | None = None,
) -> dict[str, Any]:
    """Parse real sui-prover/Boogie output without inventing a proof.

    verified_targets is the measured clean-run target count. Partial counts
    from a failed run are retained as observed_verified_targets but never
    promoted to verified_specs or a service proof event.
    """
    combined = _ANSI_RE.sub("", f"{stdout or ''}\n{stderr or ''}")
    lower = combined.lower()
    build_markers = (
        "failed to build move modules",
        "unbound module",
        "unbound type",
        "failed to resolve dependencies",
        "failed to persist temporary file",
        "invalid cross-device link",
        "permission denied",
        "toolunavailable",
        "unexpected argument",
        "could not find move.toml",
        "no such file or directory",
    )
    build_error = any(marker in lower for marker in build_markers)
    counterexample = not build_error and (
        "error: prover::ensures does not hold" in lower
        or "error: prover::ensures_does_not_hold" in lower
        or "postcondition might not hold" in lower
        or "assertion might not hold" in lower
        or "exiting with verification errors" in lower
        or "✗" in combined
        or "❌" in combined
        or "?O" in combined
        or ("counterexample" in lower and "0 counterexamples" not in lower)
    )
    vacuity_word = "vacuous" in lower or "vacuity" in lower
    vacuous = vacuity_word and not any(
        marker in lower for marker in ("non-vacuous", "non vacuous", "0 vacuous", "vacuity check passed", "no vacuous")
    )
    no_specs = "no specifications found" in lower or "no specs found" in lower
    pass_lines = [
        line.strip()
        for line in combined.splitlines()
        if re.match(r"^\s*(?:✓|✔|✅|☑|o\.|o\.)\s*", line)
    ]
    pass_ids: list[str] = []
    for line in pass_lines:
        cleaned = re.sub(r"^\s*(?:✓|✔|✅|☑|o\.|o\.)\s*", "", line).strip()
        if cleaned and cleaned not in pass_ids:
            pass_ids.append(cleaned)
    boogie_verified, boogie_errors = _boogie_counts(combined)
    explicit_targets = _named_count(combined, "verified_targets")
    explicit_specs = _named_count(combined, "verified_specs")
    explicit_vc = _named_count(combined, "boogie_vc_count")
    if explicit_vc is None:
        explicit_vc = _named_count(combined, "vc_count")

    if no_specs or build_error:
        observed = 0
    elif explicit_targets is not None:
        observed = explicit_targets
    elif pass_lines:
        observed = len(pass_ids) if pass_ids else len(pass_lines)
    elif boogie_verified:
        observed = boogie_verified
    elif (
        exit_code == 0
        and not counterexample
        and not vacuous
        and any(marker in lower for marker in ("verification successful", "verification succeeded", "verified successfully"))
        and annotated_specs_count != 0
    ):
        # Upstream's generic success line is evidence for one run only when a
        # real selected spec exists; binary existence alone never reaches here.
        observed = 1
    else:
        observed = 0
    capped = False
    if annotated_specs_count is not None and observed > max(0, annotated_specs_count):
        observed = max(0, annotated_specs_count)
        capped = True
    failed_targets = max(boogie_errors, 1 if counterexample else 0)
    compilation_failed = build_error or (exit_code != 0 and not counterexample)
    verification_passed = (
        exit_code == 0
        and not build_error
        and not counterexample
        and not vacuous
        and not no_specs
        and observed > 0
    )
    verified_specs = observed if verification_passed else 0
    if verification_passed and explicit_specs is not None:
        verified_specs = min(explicit_specs, observed) if observed else 0
    tool_error = bool(
        build_error
        or vacuous
        or (exit_code != 0 and not counterexample)
        or (exit_code == 0 and not combined.strip() and not no_specs)
    )
    if no_specs:
        status = "NO_SPECS"
    elif counterexample:
        status = "COUNTEREXAMPLE"
    elif verification_passed:
        status = "VERIFIED"
    elif tool_error:
        status = "TOOL_ERROR"
    else:
        status = "NO_PROOF"
    return {
        "status": status,
        "exit_code": int(exit_code),
        "annotated_specs_count": annotated_specs_count,
        "observed_verified_targets": int(observed),
        "verified_targets": int(observed if verification_passed else 0),
        "verified_specs": int(verified_specs),
        "failed_targets": int(failed_targets),
        "boogie_vc_count": int(explicit_vc if explicit_vc is not None else max(boogie_verified + boogie_errors, observed)),
        "vacuous_requires_check": bool(vacuous),
        "verification_passed": bool(verification_passed),
        "counterexample_detected": bool(counterexample),
        "compilation_failed": bool(compilation_failed),
        "tool_error": tool_error,
        "count_capped": capped,
        "verified_spec_ids": pass_ids if verification_passed else [],
        "raw_output_sha256": _sha256(combined.encode("utf-8", errors="replace")),
        "stdout_tail": (stdout or "")[-4000:],
        "stderr_tail": (stderr or "")[-4000:],
    }


def _coerce_package(package: SpecPackage | str | Path) -> SpecPackage:
    return package if isinstance(package, SpecPackage) else load_spec_package(package)


def run_prover(
    package: SpecPackage | str | Path,
    *,
    prover_bin: str | Path = "sui-prover",
    boogie_bin: str | Path | None = None,
    z3_bin: str | Path | None = None,
    timeout: int = 45,
    install_dir: str | Path | None = None,
    extra_args: Sequence[str] = (),
) -> dict[str, Any]:
    """Execute the real local CLI once, with no success fallback."""
    pkg = _coerce_package(package)
    base: dict[str, Any] = {
        "package_path": str(pkg.path),
        "package_source_sha256": pkg.source_sha256,
        "annotated_specs_count": pkg.annotated_specs_count,
        "spec_ids": [spec.spec_id for spec in pkg.specs],
        "command_line": [],
        "duration_ms": 0,
    }
    resolved_prover = resolve_binary(prover_bin)
    if resolved_prover is None:
        return {**base, **parse_prover_output(127, "", "sui-prover binary not found", annotated_specs_count=pkg.annotated_specs_count), "status": "UNAVAILABLE", "tool_error": False, "error": "PROVER_BINARY_NOT_FOUND"}
    resolved_boogie = resolve_binary(boogie_bin) if boogie_bin else None
    if boogie_bin and resolved_boogie is None:
        return {**base, **parse_prover_output(127, "", "boogie binary not found", annotated_specs_count=pkg.annotated_specs_count), "status": "UNAVAILABLE", "tool_error": False, "error": "BOOGIE_BINARY_NOT_FOUND"}
    resolved_z3 = resolve_binary(z3_bin) if z3_bin else None
    if z3_bin and resolved_z3 is None:
        return {**base, **parse_prover_output(127, "", "z3 binary not found", annotated_specs_count=pkg.annotated_specs_count), "status": "UNAVAILABLE", "tool_error": False, "error": "Z3_BINARY_NOT_FOUND"}
    timeout = max(1, int(timeout))
    args = [
        resolved_prover,
        "--skip-fetch-latest-git-deps",
        "-t",
        str(timeout),
        "-p",
        str(pkg.path),
        "--skip-fun-no-abort",
        "--use_array_theory",
    ]
    if install_dir is not None:
        install = Path(install_dir).expanduser().resolve()
        install.mkdir(parents=True, exist_ok=True)
        args.extend(["--install-dir", str(install)])
    # LLM explanation and cloud execution are intentionally not implicit.
    forbidden = {"--explain", "--cloud", "--force", "--fetch-deps-only"}
    if any(arg in forbidden for arg in extra_args):
        return {**base, **parse_prover_output(2, "", "unsafe or non-deterministic prover argument", annotated_specs_count=pkg.annotated_specs_count), "status": "TOOL_ERROR", "tool_error": True, "error": "UNSUPPORTED_ACTIVATION_ARGUMENT"}
    args.extend(str(arg) for arg in extra_args)
    env = os.environ.copy()
    if resolved_boogie:
        env["BOOGIE_EXE"] = resolved_boogie
    if resolved_z3:
        env["Z3_EXE"] = resolved_z3
    if Path("/usr/share/dotnet").is_dir() and not env.get("DOTNET_ROOT"):
        env["DOTNET_ROOT"] = "/usr/share/dotnet"
    started = time.monotonic()
    try:
        completed = subprocess.run(
            args,
            cwd=str(pkg.path),
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout + 5,
            check=False,
        )
        stdout, stderr, exit_code = completed.stdout or "", completed.stderr or "", completed.returncode
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout if isinstance(exc.stdout, str) else (exc.stdout or b"").decode("utf-8", errors="replace")
        stderr = exc.stderr if isinstance(exc.stderr, str) else (exc.stderr or b"").decode("utf-8", errors="replace")
        report = parse_prover_output(124, stdout, stderr, annotated_specs_count=pkg.annotated_specs_count)
        report.update(status="TIMEOUT", timeout=True, tool_error=False, error="PROVER_TIMEOUT")
        return {**base, **report, "command_line": args, "duration_ms": int((time.monotonic() - started) * 1000)}
    except OSError as exc:
        report = parse_prover_output(127, "", str(exc), annotated_specs_count=pkg.annotated_specs_count)
        report.update(status="UNAVAILABLE", tool_error=False, error=f"{type(exc).__name__}:{exc}")
        return {**base, **report, "command_line": args, "duration_ms": int((time.monotonic() - started) * 1000)}
    report = parse_prover_output(exit_code, stdout, stderr, annotated_specs_count=pkg.annotated_specs_count)
    return {
        **base,
        **report,
        "command_line": args,
        "duration_ms": int((time.monotonic() - started) * 1000),
        "timeout": False,
    }


def _bytecode_version(path: Path) -> int | None:
    try:
        with path.open("rb") as stream:
            header = stream.read(8)
    except OSError:
        return None
    if len(header) < 8 or header[:4] != MOVE_MAGIC:
        return None
    return int.from_bytes(header[4:8], "little", signed=False)


def inspect_move_v7_hydration(
    targets_root: str | Path,
    *,
    target_names: Sequence[str] | None = None,
    ipc_root: str | Path | None = None,
    expected_targets: int = 6,
) -> dict[str, Any]:
    """Read-only six-target v7 hydration inventory; never disassembles/writes."""
    root = Path(targets_root).expanduser()
    if target_names is None:
        names = [name for name in DEFAULT_HYDRATION_TARGETS if (root / name).is_dir()]
        if not names and root.is_dir():
            names = [
                item.name
                for item in sorted(root.iterdir(), key=lambda p: p.name.lower())
                if item.is_dir() and (item / "Move.toml").is_file() and not _path_excluded(item)
            ][:expected_targets]
    else:
        names = list(target_names)
    ipc = Path(ipc_root).expanduser() if ipc_root else None
    rows: list[dict[str, Any]] = []
    for name in names:
        target = root / name
        manifest = target / "Move.toml"
        mv_files = sorted(target.rglob("*.mv")) if target.is_dir() else []
        versions: dict[str, int] = {}
        v7_files: list[Path] = []
        invalid = 0
        for mv in mv_files:
            version = _bytecode_version(mv)
            key = str(version) if version is not None else "invalid"
            versions[key] = versions.get(key, 0) + 1
            if version == 7:
                v7_files.append(mv)
            elif version is None:
                invalid += 1
        asm_dirs = [target / "disassembled_v7"]
        if ipc is not None:
            asm_dirs.append(ipc / "disassembled_v7" / name)
        asm_files: list[Path] = []
        for directory in asm_dirs:
            if directory.is_dir():
                for path in directory.rglob("*.asm"):
                    try:
                        if path.is_file() and path.stat().st_size > 0:
                            asm_files.append(path)
                    except OSError:
                        continue
        asm_files = list(set(asm_files))
        asm_count = len(asm_files)
        hydrated_modules = sum(
            any(
                mv.stem in asm.name or mv.name in asm.name
                for asm in asm_files
            )
            for mv in v7_files
        )
        if not manifest.is_file():
            status = "MISSING_MANIFEST"
        elif not v7_files:
            status = "NOT_REQUIRED"
        elif hydrated_modules == len(v7_files):
            status = "HYDRATED"
        elif hydrated_modules:
            status = "PARTIAL"
        else:
            status = "MISSING"
        rows.append({
            "target": name,
            "path": str(target),
            "manifest": manifest.is_file(),
            "source_files": len(list(target.glob("sources/*.move"))) if target.is_dir() else 0,
            "bytecode_modules": len(mv_files),
            "bytecode_versions": versions,
            "invalid_bytecode": invalid,
            "v7_modules": len(v7_files),
            "disassembled_v7_files": asm_count,
            "hydrated_v7_modules": hydrated_modules,
            "status": status,
            "hydrated": status == "HYDRATED",
            "coverage_ok": status in {"HYDRATED", "NOT_REQUIRED"},
        })
    ok = len(rows) == expected_targets and all(row["coverage_ok"] and not row["invalid_bytecode"] for row in rows)
    return {
        "status": "OK" if ok else "DEGRADED",
        "ok": ok,
        "expected_targets": expected_targets,
        "target_count": len(rows),
        "hydrated_targets": sum(row["status"] == "HYDRATED" for row in rows),
        "not_required_targets": sum(row["status"] == "NOT_REQUIRED" for row in rows),
        "v7_targets": sum(row["v7_modules"] > 0 for row in rows),
        "v7_modules": sum(row["v7_modules"] for row in rows),
        "disassembled_v7_files": sum(row["disassembled_v7_files"] for row in rows),
        "targets": rows,
        "read_only": True,
    }


def _git_revision() -> str:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    return completed.stdout.strip() if completed.returncode == 0 and completed.stdout.strip() else "unknown"


def build_execution_event(package: SpecPackage, report: dict[str, Any], *, revision: str = "unknown") -> dict[str, Any]:
    """Build an E1 event only from a clean real proof, never from readiness."""
    if report.get("status") != "VERIFIED" or not report.get("verification_passed"):
        raise ValueError("EXECUTION_EVENT_REQUIRES_CLEAN_PROOF")
    verified = int(report.get("verified_specs") or 0)
    if verified <= 0 or report.get("tool_error") or report.get("vacuous_requires_check"):
        raise ValueError("EXECUTION_EVENT_REQUIRES_NON_VACUOUS_VERIFIED_SPEC")
    identity = f"{package.path}|{package.source_sha256}|{report.get('raw_output_sha256')}|{revision}"
    job_id = "PKG157-" + _sha256(identity.encode("utf-8"))[:24]
    return {
        "job_id": job_id,
        "mission_id": "PKG157-N5-PROVER-ACTIVATION",
        "arm": "Sui_Move_Prover",
        "package_path": str(package.path),
        "module_id": package.specs[0].spec_id if package.specs else "unknown",
        "execution_status": "Completed",
        "exit_code": 0,
        "process_exit_code": 0,
        "formal_verdict": "Verified",
        "spec_provenance": package.provenance,
        "instructions_executed": 0,
        "verified_targets": int(report["verified_targets"]),
        "verified_specs": verified,
        "duration_ms": int(report.get("duration_ms") or 0),
        "witness_present": False,
        "counterexample": None,
        "coverage_estimate": 0.0,
        "reward": 0.0,
        "is_exploration": False,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "raw_output_sha256": report["raw_output_sha256"],
        "source_revision": revision,
        "source_sha256": package.source_sha256,
        "evidence_tier": "E1",
        "e2_accepted": False,
        "e3_accepted": False,
    }


def append_execution_events(path: str | Path, events: Sequence[dict[str, Any]]) -> int:
    """Append only prevalidated real events; no event is fabricated on failure."""
    if not events:
        return 0
    destination = Path(path).expanduser()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("a", encoding="utf-8") as stream:
        for event in events:
            if event.get("arm") != "Sui_Move_Prover" or event.get("formal_verdict") != "Verified":
                raise ValueError("INVALID_PROVER_EVENT")
            if (
                type(event.get("verified_specs")) is not int
                or type(event.get("verified_targets")) is not int
                or event["verified_specs"] <= 0
                or event["verified_targets"] <= 0
            ):
                raise ValueError("EMPTY_PROVER_EVENT")
            stream.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    return len(events)


def run_activation(
    *,
    spec_roots: Iterable[str | Path] | str | Path | None = None,
    packages: Sequence[SpecPackage | str | Path] | None = None,
    prover_bin: str | Path = "sui-prover",
    boogie_bin: str | Path = "boogie",
    z3_bin: str | Path = "z3",
    expected_boogie: str = EXPECTED_BOOGIE_VERSION,
    timeout: int = 45,
    install_dir: str | Path | None = None,
    extra_args: Sequence[str] = (),
    execute: bool = True,
    targets_root: str | Path | None = None,
    target_names: Sequence[str] | None = None,
    ipc_root: str | Path | None = None,
    events_out: str | Path | None = None,
) -> dict[str, Any]:
    revision = _git_revision()
    inventory = discover_spec_inventory(spec_roots) if packages is None else {"packages": [_coerce_package(p) for p in packages], "rejected": [], "roots": []}
    selected: list[SpecPackage] = inventory["packages"]
    toolchain = probe_toolchain(prover_bin, boogie_bin, z3_bin, expected_boogie=expected_boogie)
    reports: list[dict[str, Any]] = []
    if execute:
        for package in selected:
            reports.append(run_prover(
                package,
                prover_bin=prover_bin,
                boogie_bin=boogie_bin,
                z3_bin=z3_bin,
                timeout=timeout,
                install_dir=install_dir,
                extra_args=extra_args,
            ))
    hydration = (
        inspect_move_v7_hydration(targets_root, target_names=target_names, ipc_root=ipc_root)
        if targets_root is not None
        else {"status": "NOT_RUN", "ok": False, "expected_targets": 6, "target_count": 0, "targets": [], "read_only": True}
    )
    clean = [report for report in reports if report.get("verification_passed") and report.get("status") == "VERIFIED"]
    verified_targets = sum(int(report.get("verified_targets") or 0) for report in clean)
    verified_specs = sum(int(report.get("verified_specs") or 0) for report in clean)
    tool_errors = sum(bool(report.get("tool_error")) for report in reports)
    timeouts = sum(report.get("status") == "TIMEOUT" for report in reports)
    events: list[dict[str, Any]] = []
    for package, report in zip(selected, reports):
        if report in clean:
            events.append(build_execution_event(package, report, revision=revision))
    if events_out is not None:
        append_execution_events(events_out, events)
    boogie_ok = bool(toolchain["boogie_contract"]["compatible"])
    service_green = bool(verified_specs > 0 and tool_errors == 0 and timeouts == 0 and boogie_ok and hydration.get("ok"))
    if not selected:
        status = "BLOCKED"
    elif not execute:
        status = "PROBE_ONLY" if toolchain["prover"]["available"] else "UNAVAILABLE"
    elif service_green:
        status = "OK"
    elif not reports or all(report.get("status") == "UNAVAILABLE" for report in reports):
        status = "UNAVAILABLE"
    else:
        status = "DEGRADED"
    evidence = []
    for package, report in zip(selected, reports):
        if report in clean:
            evidence.append({
                "package_path": str(package.path),
                "source_sha256": package.source_sha256,
                "spec_ids": report.get("verified_spec_ids") or [spec.spec_id for spec in package.specs],
                "raw_output_sha256": report.get("raw_output_sha256"),
                "command_line": report.get("command_line"),
            })
    return {
        "status": status,
        "service_green": service_green,
        "tool": "Sui_Move_Prover",
        "source_revision": revision,
        "spec_selection": {
            "roots": inventory["roots"],
            "packages": [package.as_dict() for package in selected],
            "rejected": inventory["rejected"],
            "real_move2024_only": True,
            "quarantine_or_mock_selected": False,
        },
        "toolchain": toolchain,
        "reports": reports,
        "verified_targets": verified_targets,
        "verified_specs": verified_specs,
        "observed_verified_targets": sum(int(report.get("observed_verified_targets") or 0) for report in reports),
        "tool_errors": int(tool_errors),
        "timeouts": int(timeouts),
        "move_v7_hydration": hydration,
        "execution_events": events,
        "evidence": {"E1": evidence, "E2": [], "E3": 0},
        "full_loop_accepted": False,
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec-root", action="append", help="real Move-2024 spec root/package; repeatable")
    parser.add_argument("--prover-bin", default=os.environ.get("SHADOW_SUI_PROVER_BIN", "sui-prover"))
    parser.add_argument("--boogie-bin", default=os.environ.get("BOOGIE_EXE", "boogie"))
    parser.add_argument("--z3-bin", default=os.environ.get("Z3_EXE", "z3"))
    parser.add_argument("--expected-boogie-version", default=EXPECTED_BOOGIE_VERSION)
    parser.add_argument("--timeout", type=int, default=45)
    parser.add_argument("--function", action="append", help="bound real spec function filter; repeatable")
    parser.add_argument("--module", action="append", help="bound real spec module filter; repeatable")
    parser.add_argument("--install-dir", help="local isolated build directory")
    parser.add_argument("--probe-only", action="store_true", help="only readiness/spec/hydration probes; never execute prover")
    parser.add_argument("--targets-root", help="read-only Move target root for six-target v7 inventory")
    parser.add_argument("--ipc-root", help="read-only IPC root for disassembled_v7 inventory")
    parser.add_argument("--hydration-target", action="append", help="target name; repeatable, defaults to six canonical targets")
    parser.add_argument("--events-out", help="optional local execution_events.jsonl output for clean real proofs")
    parser.add_argument("--output-json", help="optional local JSON report path")
    args = parser.parse_args(argv)
    try:
        report = run_activation(
            spec_roots=args.spec_root,
            prover_bin=args.prover_bin,
            boogie_bin=args.boogie_bin,
            z3_bin=args.z3_bin,
            expected_boogie=args.expected_boogie_version,
            timeout=args.timeout,
            install_dir=args.install_dir,
            extra_args=tuple(
                item
                for function in (args.function or [])
                for item in ("--functions", function)
            ) + tuple(
                item
                for module in (args.module or [])
                for item in ("--modules", module)
            ),
            execute=not args.probe_only,
            targets_root=args.targets_root,
            target_names=args.hydration_target,
            ipc_root=args.ipc_root,
            events_out=args.events_out,
        )
        encoded = json.dumps(report, ensure_ascii=False, sort_keys=True, indent=2)
        if args.output_json:
            output = Path(args.output_json).expanduser()
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(encoded + "\n", encoding="utf-8")
        print(encoded)
        return 0 if report["status"] in {"OK", "PROBE_ONLY"} else 2
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        failure = {
            "status": "ERROR",
            "service_green": False,
            "verified_targets": 0,
            "verified_specs": 0,
            "tool_errors": 1,
            "error": f"{type(exc).__name__}:{exc}",
            "full_loop_accepted": False,
        }
        print(json.dumps(failure, ensure_ascii=False, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
