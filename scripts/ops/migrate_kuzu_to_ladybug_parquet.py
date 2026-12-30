#!/usr/bin/env python3
"""F-28 non-destructive KuzuDB (0.11.3) -> LadybugDB (0.24.0) Parquet migration.

CRITICAL: ``kuzu`` and ``ladybug`` MUST NEVER be imported in the same Python
process because of pybind11 C++ global ``Database`` symbol collisions. This
script strictly isolates Kuzu read-only EXPORT and LadybugDB IMPORT into
separate child processes (POSIX ``start_new_session=True`` + process-group kill
on timeout per Rule 20) and verifies:
  1. Source Kuzu file SHA-256 is byte-for-byte unchanged (F-28).
  2. 100% node/rel table count parity between Kuzu export and LadybugDB import.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict


def _sha256_path(path: Path) -> str:
    """Compute deterministic SHA-256 for a file or sorted directory tree."""
    h = hashlib.sha256()
    if path.is_file():
        with path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()
    if path.is_dir():
        for f in sorted(p for p in path.rglob("*") if p.is_file()):
            rel = f.relative_to(path).as_posix()
            h.update(rel.encode("utf-8"))
            with f.open("rb") as fh:
                for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                    h.update(chunk)
        return h.hexdigest()
    raise FileNotFoundError(f"Source path not found: {path}")


def _run_isolated(cmd: list[str], timeout_s: int = 300) -> subprocess.CompletedProcess[str]:
    kwargs: Dict[str, Any] = {
        "stdout": subprocess.PIPE,
        "stderr": subprocess.PIPE,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
    }
    if os.name == "posix":
        kwargs["start_new_session"] = True
    proc = subprocess.Popen(cmd, **kwargs)
    try:
        out, err = proc.communicate(timeout=timeout_s)
        return subprocess.CompletedProcess(cmd, proc.returncode, out, err)
    except subprocess.TimeoutExpired:
        if os.name == "posix":
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except OSError:
                proc.kill()
        else:
            proc.kill()
        out, err = proc.communicate()
        raise TimeoutError(f"Isolated subprocess timed out after {timeout_s}s: stderr={err[:300]}")


_KUZU_EXPORT_WORKER = r"""
import json, pathlib, shutil, sys
import kuzu

src = pathlib.Path(sys.argv[1])
staging = pathlib.Path(sys.argv[2])
staging.parent.mkdir(parents=True, exist_ok=True)
if staging.exists():
    # Kuzu EXPORT DATABASE requires the target directory not to exist yet
    if staging.is_dir():
        shutil.rmtree(staging)
    else:
        staging.unlink()
db = kuzu.Database(str(src), read_only=True)
conn = kuzu.Connection(db)
manifest = {"node_tables": {}, "rel_tables": {}, "kuzu_version": getattr(kuzu, "__version__", "unknown")}
try:
    res = conn.execute("CALL show_tables() RETURN *;")
    tables = []
    while res.has_next():
        row = res.get_next()
        # show_tables returns (id, name, type, ...)
        tname = str(row[1])
        ttype = str(row[2]).upper()
        tables.append((tname, ttype))
    res.close()
    for tname, ttype in tables:
        if ttype == "NODE":
            cres = conn.execute(f"MATCH (n:`{tname}`) RETURN count(n)")
            manifest["node_tables"][tname] = int(cres.get_next()[0])
            cres.close()
        elif ttype == "REL":
            cres = conn.execute(f"MATCH ()-[r:`{tname}`]->() RETURN count(r)")
            manifest["rel_tables"][tname] = int(cres.get_next()[0])
            cres.close()
    staging_posix = staging.as_posix()
    conn.execute(f"EXPORT DATABASE '{staging_posix}' (format='parquet');")
finally:
    conn.close()
    db.close()
print("SHADOW_JSON:" + json.dumps(manifest))
"""

_LADYBUG_IMPORT_WORKER = r"""
import json, pathlib, sys
mod = None
mod_name = ""
for cand in ("ladybug", "real_ladybug"):
    try:
        mod = __import__(cand)
        mod_name = cand
        break
    except ImportError:
        continue
if mod is None:
    print("SHADOW_JSON:" + json.dumps({"error": "ladybug_not_installed"}))
    sys.exit(2)

staging = pathlib.Path(sys.argv[1])
target = pathlib.Path(sys.argv[2])
target.parent.mkdir(parents=True, exist_ok=True)
if target.exists():
    print("SHADOW_JSON:" + json.dumps({"error": f"target_exists_refusing_overwrite:{target}"}))
    sys.exit(3)

db = mod.Database(str(target))
conn = mod.Connection(db)
vector_status = "UNCHECKED"
manifest = {
    "ladybug_module": mod_name,
    "ladybug_version": getattr(mod, "__version__", "unknown"),
    "node_tables": {},
    "rel_tables": {},
}
try:
    try:
        conn.execute("INSTALL vector;")
        conn.execute("LOAD vector;")
        vector_status = "LOADED"
    except Exception as vexc:
        vector_status = f"UNAVAILABLE:{type(vexc).__name__}"
    staging_posix = staging.as_posix()
    conn.execute(f"IMPORT DATABASE '{staging_posix}';")
    res = conn.execute("CALL show_tables() RETURN *;")
    tables = []
    while res.has_next():
        row = res.get_next()
        tables.append((str(row[1]), str(row[2]).upper()))
    res.close()
    for tname, ttype in tables:
        if ttype == "NODE":
            cres = conn.execute(f"MATCH (n:`{tname}`) RETURN count(n)")
            manifest["node_tables"][tname] = int(cres.get_next()[0])
            cres.close()
        elif ttype == "REL":
            cres = conn.execute(f"MATCH ()-[r:`{tname}`]->() RETURN count(r)")
            manifest["rel_tables"][tname] = int(cres.get_next()[0])
            cres.close()
finally:
    conn.close()
    db.close()
manifest["vector_status"] = vector_status
print("SHADOW_JSON:" + json.dumps(manifest))
"""


def _extract_shadow_json(stdout: str) -> Dict[str, Any]:
    for line in reversed(stdout.splitlines()):
        if line.startswith("SHADOW_JSON:"):
            return json.loads(line[len("SHADOW_JSON:") :])
    raise ValueError(f"Missing SHADOW_JSON marker in worker output: {stdout[-400:]}")


def _adapt_schema_cypher_for_ladybug(staging_dir: Path) -> list[str]:
    """Adapt minor Kuzu 0.11.3 Cypher export quirks without mutating Kuzu source."""
    notes: list[str] = []
    schema_file = staging_dir / "schema.cypher"
    if schema_file.exists():
        orig = schema_file.read_text(encoding="utf-8")
        adapted = orig
        # Preserve original as backup inside staging
        backup = staging_dir / "schema.kuzu_orig.cypher"
        if not backup.exists():
            backup.write_text(orig, encoding="utf-8")
        # Normalize Windows backslashes in path literals inside copy.cypher
        copy_file = staging_dir / "copy.cypher"
        if copy_file.exists():
            copy_orig = copy_file.read_text(encoding="utf-8")
            copy_norm = re.sub(r"\\(?=[A-Za-z0-9_.\-/])", "/", copy_orig)
            if copy_norm != copy_orig:
                (staging_dir / "copy.kuzu_orig.cypher").write_text(copy_orig, encoding="utf-8")
                copy_file.write_text(copy_norm, encoding="utf-8")
                notes.append("normalized_windows_paths_in_copy_cypher")
        if adapted != orig:
            schema_file.write_text(adapted, encoding="utf-8")
            notes.append("adapted_schema_cypher")
    return notes


def migrate_kuzu_to_ladybug(
    source_kuzu: Path,
    target_lbug: Path,
    staging_dir: Path,
    *,
    python_exe: str = sys.executable,
    receipt_out: Path | None = None,
    dry_run: bool = False,
    timeout_s: int = 300,
) -> Dict[str, Any]:
    """Execute non-destructive Parquet migration from KuzuDB to LadybugDB 0.24.0."""
    src = Path(source_kuzu).resolve()
    dst = Path(target_lbug).resolve()
    stg = Path(staging_dir).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Source Kuzu DB does not exist: {src}")

    sha_before = _sha256_path(src)
    receipt: Dict[str, Any] = {
        "schema_version": "pkg136-v1",
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source_kuzu": str(src),
        "source_sha256_before": sha_before,
        "target_lbug": str(dst),
        "staging_dir": str(stg),
        "dry_run": dry_run,
        "status": "PENDING",
    }
    if dry_run:
        receipt["status"] = "DRY_RUN_READY"
        if receipt_out:
            receipt_out.parent.mkdir(parents=True, exist_ok=True)
            receipt_out.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        return receipt

    # Step 1: Isolated Kuzu read-only Parquet export
    exp_proc = _run_isolated([python_exe, "-c", _KUZU_EXPORT_WORKER, str(src), str(stg)], timeout_s=timeout_s)
    if exp_proc.returncode != 0:
        receipt["status"] = "EXPORT_FAILED"
        receipt["export_returncode"] = exp_proc.returncode
        receipt["export_stderr"] = exp_proc.stderr[-800:]
        if receipt_out:
            receipt_out.parent.mkdir(parents=True, exist_ok=True)
            receipt_out.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        return receipt
    export_manifest = _extract_shadow_json(exp_proc.stdout)
    receipt["export_manifest"] = export_manifest

    # Step 2: Schema normalization inside staging
    receipt["schema_adapter_notes"] = _adapt_schema_cypher_for_ladybug(stg)

    # Step 3: Isolated LadybugDB import
    imp_proc = _run_isolated([python_exe, "-c", _LADYBUG_IMPORT_WORKER, str(stg), str(dst)], timeout_s=timeout_s)
    if imp_proc.returncode != 0:
        receipt["status"] = "IMPORT_FAILED"
        receipt["import_returncode"] = imp_proc.returncode
        receipt["import_stderr"] = imp_proc.stderr[-800:]
        receipt["import_stdout_tail"] = imp_proc.stdout[-400:]
        if receipt_out:
            receipt_out.parent.mkdir(parents=True, exist_ok=True)
            receipt_out.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
        return receipt
    import_manifest = _extract_shadow_json(imp_proc.stdout)
    receipt["import_manifest"] = import_manifest

    # Step 4: Verify F-28 zero source mutation + 100% count parity
    sha_after = _sha256_path(src)
    receipt["source_sha256_after"] = sha_after
    receipt["f28_source_unchanged"] = sha_before == sha_after

    node_match = export_manifest.get("node_tables", {}) == import_manifest.get("node_tables", {})
    rel_match = export_manifest.get("rel_tables", {}) == import_manifest.get("rel_tables", {})
    receipt["node_parity"] = node_match
    receipt["rel_parity"] = rel_match
    receipt["status"] = "MIGRATED_PARITY_OK" if (receipt["f28_source_unchanged"] and node_match and rel_match) else "PARITY_MISMATCH"

    if receipt_out:
        receipt_out.parent.mkdir(parents=True, exist_ok=True)
        receipt_out.write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    return receipt


def main() -> int:
    parser = argparse.ArgumentParser(description="F-28 non-destructive Kuzu -> LadybugDB 0.24.0 Parquet migrator")
    parser.add_argument("--source-kuzu", type=Path, required=True)
    parser.add_argument("--target-lbug", type=Path, required=True)
    parser.add_argument("--staging-dir", type=Path, required=True)
    parser.add_argument("--receipt-out", type=Path, default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--timeout-s", type=int, default=300)
    args = parser.parse_args()

    receipt = migrate_kuzu_to_ladybug(
        args.source_kuzu,
        args.target_lbug,
        args.staging_dir,
        receipt_out=args.receipt_out,
        dry_run=args.dry_run,
        timeout_s=args.timeout_s,
    )
    print(json.dumps(receipt, indent=2))
    return 0 if receipt["status"] in ("MIGRATED_PARITY_OK", "DRY_RUN_READY") else 1


if __name__ == "__main__":
    sys.exit(main())
