"""Isolated S1 1-Movy+1-Formal scratch canary; never starts the shared orchestrator.

A receipt from this local adapter is NOT a remote/Azure acknowledgement or E2 evidence.
Only a separately claimed guest writer may use --execute after inspecting the live CLI.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import urlsplit

SHA = re.compile(r"[0-9a-f]{64}\Z")
HEX = re.compile(r"0x[0-9a-fA-F]{2,64}\Z")
NAME = re.compile(r"[a-z][a-z0-9_]{0,63}\Z")
REV = re.compile(r"[0-9a-f]{40}\Z")
SCHEMA = "shadow.secondary.s1.v1"
MAX_BYTES = 1_048_576


class GateError(ValueError):
    """Input, provenance or receipt gate failed (never a positive verdict)."""


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha(value: str) -> str:
    if not isinstance(value, str) or not SHA.fullmatch(value):
        raise GateError("expected SHA-256 hex digest")
    return value


def _path(raw: str, root: Path, *, existing: bool = False) -> Path:
    if not isinstance(raw, str) or not raw or any(c in raw for c in "\r\n\x00"):
        raise GateError("invalid path")
    path = Path(raw).resolve(strict=existing)
    if not path.is_relative_to(root):
        raise GateError("path escapes isolated scratch root")
    if existing and not path.is_file():
        raise GateError("expected regular file")
    return path


def _bytes(path: Path) -> bytes:
    if path.stat().st_size > MAX_BYTES:
        raise GateError("oversize input")
    return path.read_bytes()


def _single_token(raw: str, pattern: re.Pattern, label: str) -> str:
    if not isinstance(raw, str) or not pattern.fullmatch(raw):
        raise GateError(f"invalid {label}")
    return raw


def _int(raw: object, label: str, minimum: int = 1) -> int:
    if type(raw) is not int or raw < minimum:
        raise GateError(f"invalid {label}")
    return raw


def _safe_rpc(raw: str) -> str:
    parsed = urlsplit(raw)
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
        raise GateError("invalid RPC URL")
    if parsed.path not in ("", "/") or parsed.query or parsed.fragment or re.search(r"[^A-Za-z0-9.:-]", parsed.netloc):
        raise GateError("unsafe RPC URL")
    return raw


def _binary(raw: str, expected_sha: str) -> Path:
    path = Path(raw)
    if not path.is_absolute() or not path.is_file() or path.is_symlink():
        raise GateError("binary must be an existing absolute regular non-symlink path")
    if _digest(path.read_bytes()) != _sha(expected_sha):
        raise GateError("binary digest mismatch")
    return path


def plan(spec: dict, scratch: Path) -> dict:
    """Validate a fixed-size target and build argv arrays; no shell or shared paths."""
    scratch = scratch.resolve(strict=True)
    if not scratch.is_dir() or scratch.is_symlink():
        raise GateError("scratch root missing")
    if spec.get("schema_version") != SCHEMA or spec.get("node_role") != "gcp_secondary_hybrid":
        raise GateError("wrong schema/node role")
    target = _single_token(spec.get("target"), NAME, "target")
    package = _single_token(spec.get("package_id"), HEX, "package ID").lower()
    checkpoint = _int(spec.get("checkpoint"), "checkpoint")
    generation = _int(spec.get("generation"), "generation")
    revision = _single_token(spec.get("source_revision"), REV, "source revision")
    seed = _path(spec.get("seed_path"), scratch, existing=True)
    move_file = _path(spec.get("move_file"), scratch, existing=True)
    smt_file = _path(spec.get("smt_file"), scratch, existing=True)
    output = _path(spec.get("output_dir"), scratch)
    receipt = _path(spec.get("receipt_path"), scratch)
    if len({seed, move_file, smt_file, output, receipt}) != 5 or any(
        output == p or output in p.parents or p in output.parents for p in (seed, move_file, smt_file, receipt)
    ):
        raise GateError("colliding input/output/receipt paths")
    if output.exists() or receipt.exists() or receipt.parent != scratch or output.parent != scratch:
        raise GateError("output/receipt must be fresh direct children of scratch")
    if move_file.suffix != ".move" or smt_file.suffix != ".smt2" or seed.suffix not in (".json", ".bin"):
        raise GateError("incompatible input suffix")
    source = _bytes(move_file)
    if not re.search(rb"\bmodule\s+" + re.escape(package.encode()) + rb"::", source, re.I):
        raise GateError("Move module does not bind package ID")
    smt = _bytes(smt_file)
    if b"[BYTECODE_GROUNDED_SMT2]" not in smt or b"(check-sat)" not in smt or b"(assert " not in smt:
        raise GateError("SMT source is not grounded and non-vacuous")
    binding = re.compile(rb"^;; S1 target=" + re.escape(target.encode()) + rb" package="
                         + re.escape(package.encode()) + rb" checkpoint=" + str(checkpoint).encode() + rb"\r?$", re.M)
    if not binding.search(smt):
        raise GateError("SMT source identity mismatch")
    seed_data = _bytes(seed)
    rng_seed = None
    if seed.suffix == ".json":
        try:
            seed_record = json.loads(seed_data)
        except (ValueError, UnicodeDecodeError) as exc:
            raise GateError("invalid seed JSON") from exc
        if not isinstance(seed_record, dict) or not isinstance(seed_record.get("package_id"), str) or seed_record["package_id"].lower() != package or seed_record.get("checkpoint") != checkpoint or seed_record.get("target") != target:
            raise GateError("seed identity mismatch")
        rng_seed = _int(seed_record.get("rng_seed"), "Movy numeric RNG seed")
        if rng_seed >= 2**64:
            raise GateError("Movy RNG seed exceeds u64")
    else:
        raise GateError("Movy fuzz takes numeric RNG seed, not a .bin seed path")
    for field, data in (("seed_sha256", seed_data), ("move_sha256", source), ("smt_sha256", smt)):
        if _sha(spec.get(field)) != _digest(data):
            raise GateError(f"{field} mismatch")
    movy = _binary(spec.get("movy_binary"), spec.get("movy_sha256"))
    z3 = _binary(spec.get("formal_binary"), spec.get("formal_sha256"))
    if movy == z3 or z3.name.lower() not in ("z3", "z3.exe"):
        raise GateError("formal binary must be attested Z3")
    duration = _int(spec.get("time_limit_secs"), "time limit")
    if duration > 300:
        raise GateError("time limit exceeds S1 budget")
    rpc = _safe_rpc(spec.get("rpc_url"))
    job_identity = {"schema_version": SCHEMA, "target": target, "package_id": package,
                    "checkpoint": checkpoint, "generation": generation, "source_revision": revision,
                    "seed_sha256": _digest(seed_data), "move_sha256": _digest(source),
                    "smt_sha256": _digest(smt), "movy_sha256": _digest(movy.read_bytes()),
                    "formal_sha256": _digest(z3.read_bytes())}
    job_id = _digest(json.dumps(job_identity, sort_keys=True, separators=(",", ":")).encode())
    argv = [[str(movy), "sui", "fuzz", "-r", rpc, "--checkpoint", str(checkpoint),
             "--onchains", package, "--seed", str(rng_seed), "-o", str(output),
             "--time-limit", str(duration)], [str(z3), "-smt2", str(smt_file)]]
    return {"identity": job_identity, "job_id": job_id, "argv": argv,
            "output_dir": str(output), "receipt_path": str(receipt), "scratch": str(scratch)}


def _load(path: Path) -> dict:
    data = json.loads(_bytes(path))
    if not isinstance(data, dict):
        raise GateError("receipt is not an object")
    return data


def validate_receipt(planned: dict, receipt: dict, *, min_generation: int = 1,
                     expected_fork: str = "unpatched", max_age_seconds: int = 1800,
                     now: int | None = None) -> bool:
    """Accept only same-job, fresh local evidence, NEVER mark Azure ACK or E2."""
    identity = planned["identity"]
    if receipt.get("schema_version") != SCHEMA or receipt.get("job_id") != planned["job_id"]:
        raise GateError("receipt schema/job mismatch")
    if any(receipt.get(k) != v for k, v in identity.items()):
        raise GateError("receipt identity mismatch")
    if identity["generation"] < min_generation or receipt.get("generation") != identity["generation"]:
        raise GateError("stale or mixed generation")
    stamp = receipt.get("timestamp_utc")
    moment = int(time.time()) if now is None else now
    if type(stamp) is not int or not (0 <= moment - stamp <= max_age_seconds):
        raise GateError("missing/stale/future receipt")
    if receipt.get("fork_role") != expected_fork or expected_fork != "unpatched":
        raise GateError("same-fork or missing unpatched provenance")
    if receipt.get("azure_ack") is not False or receipt.get("evidence_tier") != "E1_LOCAL":
        raise GateError("local rsync is not Azure acknowledgement")
    if receipt.get("movy_exit") != 0 or receipt.get("formal_exit") != 0:
        raise GateError("nonzero tool exit")
    if type(receipt.get("verified_targets")) is not int or receipt["verified_targets"] <= 0:
        raise GateError("empty formal target set")
    if receipt.get("formal_verdict") not in ("sat", "unsat") or not receipt.get("formal_stdout_sha256"):
        raise GateError("empty/mock formal verdict")
    _sha(receipt["formal_stdout_sha256"])
    if receipt.get("formal_stdout_sha256") != _digest((receipt["formal_verdict"] + "\n").encode()):
        raise GateError("formal output digest/verdict mismatch")
    _sha(receipt.get("movy_stdout_sha256"))
    return True


def execute(planned: dict, *, enabled: bool = False) -> dict:
    """Opt-in scratch only; serial calls prevent an accidental 4-role fleet."""
    if not enabled:
        raise GateError("execution requires explicit --execute and guest-owner isolation gate")
    # Revalidate inputs/binary hashes immediately before execution; planned argv is not authority.
    output, receipt_path = Path(planned["output_dir"]), Path(planned["receipt_path"])
    if output.exists() or receipt_path.exists():
        raise GateError("job already exists: refuse overwrite/replay")
    for binary, digest in zip((planned["argv"][0][0], planned["argv"][1][0]),
                              (planned["identity"]["movy_sha256"], planned["identity"]["formal_sha256"])):
        _binary(binary, digest)
    output.mkdir(parents=True, exist_ok=False)
    env = dict(os.environ, MOVY_FORCE_REMOVAL="false", MOVY_FORCE_REMOVAl="false")
    runs = []
    for index, argv in enumerate(planned["argv"]):
        proc = subprocess.run(argv, shell=False, capture_output=True, timeout=330,
                              cwd=planned["scratch"], env=env, check=False)
        runs.append(proc)
        if proc.returncode != 0:
            raise GateError(f"tool {index} exited {proc.returncode}; no receipt written")
    formal_stdout = runs[1].stdout.strip()
    if not runs[0].stdout and not any(output.iterdir()):
        raise GateError("Movy produced neither stdout nor output")
    if runs[1].stdout not in (b"sat\n", b"unsat\n") or formal_stdout not in (b"sat", b"unsat"):
        raise GateError("Z3 did not return a single real verdict")
    # Z3 SAT/UNSAT on a grounded input is an E1-local solver observation only.
    receipt = dict(planned["identity"], job_id=planned["job_id"],
                   timestamp_utc=int(time.time()), fork_role="unpatched", azure_ack=False,
                   evidence_tier="E1_LOCAL", movy_exit=0, formal_exit=0,
                   verified_targets=1, formal_verdict=formal_stdout.decode(),
                   formal_stdout_sha256=_digest(runs[1].stdout),
                   movy_stdout_sha256=_digest(runs[0].stdout))
    validate_receipt(planned, receipt)
    payload = json.dumps(receipt, sort_keys=True).encode() + b"\n"
    # Atomic create, no overwrite; parent must be a pre-existing scratch directory.
    if not receipt_path.parent.is_dir() or receipt_path.parent.is_symlink():
        raise GateError("receipt parent must be isolated existing directory")
    fd = os.open(receipt_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
    return receipt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True, help="JSON job spec inside isolated scratch root")
    parser.add_argument("--scratch", required=True, help="existing isolated scratch root")
    parser.add_argument("--execute", action="store_true", help="opt-in local scratch execution; never remote")
    args = parser.parse_args(argv)
    try:
        scratch = Path(args.scratch).resolve(strict=True)
        spec = _load(_path(args.spec, scratch, existing=True))
        planned = plan(spec, scratch)
        if args.execute:
            execute(planned, enabled=True)
        print(json.dumps({"job_id": planned["job_id"], "mode": "scratch_executed" if args.execute else "dry_run",
                          "argv": planned["argv"], "azure_ack": False, "evidence_tier": "NONE" if not args.execute else "E1_LOCAL"}))
        return 0
    except (GateError, OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print(f"S1_GATE_BLOCKED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
