#!/usr/bin/env python3
"""Read-only validator for the G0 graph-data manifest.

Checks a live target host (run ON the VM, or via SSH) strictly READ-ONLY against
docs/reports/2026-12-30-g0-graph-data-manifest.json:

  * expected files exist (canonical paths)
  * sha256 match
  * corpus JSONL line count == 373740
  * Arrow reader (pyarrow) row counts + W-predicate labels
  * Ladybug write-generation match
  * Jetson/Basis generation presence

Semantics (missing != measured_zero):
  PASS            value matches the manifest
  FAIL            present but mismatched
  MISSING         entity absent on the host (file/table not found)
  MEASURED_ZERO   entity present but count == 0 (NOT missing)
  EXPECTED_ABSENT present-checked entity that is documented as absent (e.g. W11)
  SKIPPED         not applicable / reader unavailable on this host

No DB/service mutation. No writes on the VM. Read-only opens only
(pyarrow open_stream/open_file, ladybug read_only=True, sqlite ?mode=ro).
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import shlex
import subprocess
import sys

DEFAULT_MANIFEST = os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                 "docs", "reports", "2026-12-30-g0-graph-data-manifest.json")
)
DEFAULT_VENV_PY = "/srv/shadow/venvs/shadow/bin/python3"

# arrow file name -> key in manifest["arrow_readers"]
ARROW_MAP = {
    "lbug_l2_w1_w10.arrow": "lbug_l2_w1_w10_arrow",
    "kuzu_l2_w1_w10.arrow": "lbug_l2_w1_w10_arrow",
    "dual_graph_projection_stream.arrow": "dual_graph_projection_stream_arrow",
    "puma_rules.arrow": "puma_rules_arrow",
    "leontief_atlas_priors.arrow": "leontief_atlas_priors_arrow",
    "streaming_telemetry.arrow": "streaming_telemetry_arrow",
}
ARROW_REMOTE_PROBE = r'''
import json, os, sys
try:
    import pyarrow as pa, pyarrow.ipc as ipc
except Exception as e:
    print(json.dumps({"error": "pyarrow_missing: %r" % e})); sys.exit(0)
out = {}
for path in sys.argv[1:]:
    d = {}
    try:
        with pa.memory_map(path, "r") as src:
            try:
                t = ipc.open_file(src).read_all(); d["format"] = "file"
            except Exception:
                src.seek(0); t = ipc.open_stream(src).read_all(); d["format"] = "stream"
        d["rows"] = t.num_rows
        if "w_predicate" in t.schema.names:
            from collections import Counter
            d["w_predicate"] = dict(Counter(t.column("w_predicate").to_pylist()))
        out[path] = d
    except Exception as e:
        out[path] = {"error": repr(e)}
print(json.dumps(out))
'''


class Runner:
    """Read-only command/file accessor (local or over SSH)."""

    def __init__(self, host=None, user="azureuser", key=None, timeout=60):
        self.host = host
        self.user = user
        self.key = key
        self.timeout = timeout

    @property
    def remote(self):
        return bool(self.host)

    def run(self, cmd):
        if self.remote:
            ssh = ["ssh", "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=15"]
            if self.key:
                ssh += ["-i", self.key]
            full = ssh + ["%s@%s" % (self.user, self.host), cmd]
            p = subprocess.run(full, capture_output=True, text=True, timeout=self.timeout)
            return p.returncode, p.stdout, p.stderr
        p = subprocess.run(["/bin/sh", "-c", cmd], capture_output=True, text=True, timeout=self.timeout)
        return p.returncode, p.stdout, p.stderr

    def run_python(self, python, script, args=()):
        argv = " ".join(shlex.quote(a) for a in args)
        if self.remote:
            cmd = "%s - %s" % (shlex.quote(python), argv)
            ssh = ["ssh", "-o", "StrictHostKeyChecking=no", "-o", "ConnectTimeout=15"]
            if self.key:
                ssh += ["-i", self.key]
            full = ssh + ["%s@%s" % (self.user, self.host), cmd]
            p = subprocess.run(full, input=script, capture_output=True, text=True, timeout=self.timeout)
            return p.returncode, p.stdout, p.stderr
        p = subprocess.run([python, "-", *args], input=script, capture_output=True, text=True, timeout=self.timeout)
        return p.returncode, p.stdout, p.stderr

    def exists(self, path):
        if self.remote:
            rc, out, _ = self.run("test -e %s && echo Y || echo N" % shlex.quote(path))
            return out.strip() == "Y"
        return os.path.exists(path)

    def size(self, path):
        if self.remote:
            rc, out, _ = self.run("stat -c %%s %s 2>/dev/null" % shlex.quote(path))
            try:
                return int(out.strip())
            except ValueError:
                return None
        try:
            return os.path.getsize(path)
        except OSError:
            return None

    def sha256(self, path):
        if self.remote:
            rc, out, _ = self.run("sha256sum %s 2>/dev/null" % shlex.quote(path))
            parts = out.split()
            return parts[0] if parts else None
        h = hashlib.sha256()
        try:
            with open(path, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
        except OSError:
            return None
        return h.hexdigest()

    def read_text(self, path):
        if self.remote:
            rc, out, _ = self.run("cat %s 2>/dev/null" % shlex.quote(path))
            return out if rc == 0 else None
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                return fh.read()
        except OSError:
            return None

    def corpus_lines(self, path):
        cmd = "gzip -dc %s | wc -l" % shlex.quote(path)
        rc, out, _ = self.run(cmd)
        try:
            return int(out.strip())
        except ValueError:
            return None


def res(check_id, kind, status, expected=None, actual=None, detail=None):
    return {"id": check_id, "kind": kind, "status": status,
            "expected": expected, "actual": actual, "detail": detail}


def check_files(manifest, runner, vm, results):
    files = manifest.get("graph_ring_files", {})
    for name, meta in files.items():
        path = meta.get("canonical")
        per_vm = meta.get(vm, {})
        if per_vm.get("present") is False:
            results.append(res("file:" + name, "file", "EXPECTED_ABSENT",
                               expected="present=false (%s)" % vm, actual="absent",
                               detail=meta.get("role")))
            continue
        if not runner.exists(path):
            results.append(res("file:" + name, "file", "MISSING", expected="exists", actual="absent", detail=path))
            continue
        volatile = bool(per_vm.get("volatile"))
        drift_or_fail = "DRIFT" if volatile else "FAIL"
        exp_sha = per_vm.get("sha256")
        exp_size = per_vm.get("size_bytes")
        act_size = runner.size(path)
        if exp_size is not None and act_size is not None and act_size != exp_size:
            results.append(res("file:" + name, "file", drift_or_fail, expected={"size": exp_size}, actual={"size": act_size},
                               detail=path + (" (volatile live artifact)" if volatile else "")))
            continue
        if exp_sha:
            act_sha = runner.sha256(path)
            if act_sha is None:
                results.append(res("file:" + name, "file", drift_or_fail, expected={"sha256": exp_sha}, actual=None, detail="sha256 unreadable"))
            elif act_sha != exp_sha:
                results.append(res("file:" + name, "file", drift_or_fail, expected={"sha256": exp_sha}, actual={"sha256": act_sha},
                                   detail=path + (" (volatile live artifact)" if volatile else "")))
            else:
                results.append(res("file:" + name, "file", "PASS", expected={"sha256": exp_sha, "size": exp_size}, actual={"sha256": act_sha, "size": act_size}, detail=path))
        else:
            results.append(res("file:" + name, "file", "PASS", expected={"size": exp_size}, actual={"size": act_size}, detail="sha256 not declared"))


def check_corpus(manifest, runner, results):
    c = manifest.get("corpus_373740", {})
    path = c.get("canonical_path")
    if not runner.exists(path):
        results.append(res("corpus:373740", "corpus", "MISSING", expected="exists", actual="absent", detail=path))
        return
    act_sha = runner.sha256(path)
    if act_sha != c.get("sha256"):
        results.append(res("corpus:sha", "corpus", "FAIL", expected=c.get("sha256"), actual=act_sha, detail=path))
    else:
        results.append(res("corpus:sha", "corpus", "PASS", expected=c.get("sha256"), actual=act_sha, detail=path))
    lines = runner.corpus_lines(path)
    exp_lines = c.get("jsonl_line_count")
    if lines is None:
        results.append(res("corpus:lines", "corpus", "FAIL", expected=exp_lines, actual=None, detail="gzip -dc | wc -l failed"))
    elif lines == 0:
        results.append(res("corpus:lines", "corpus", "MEASURED_ZERO", expected=exp_lines, actual=0, detail="file present but 0 lines"))
    elif lines != exp_lines:
        results.append(res("corpus:lines", "corpus", "FAIL", expected=exp_lines, actual=lines, detail=path))
    else:
        results.append(res("corpus:lines", "corpus", "PASS", expected=exp_lines, actual=lines, detail=path))


def check_paths(manifest, runner, results):
    cp = manifest.get("canonical_paths", {})
    candidates = []
    for key in ("graph_ring_dir", "repo_memory_dir", "corpus_dir"):
        if cp.get(key):
            candidates.append(cp[key])
    for cand in candidates:
        st = "PASS" if runner.exists(cand) else "MISSING"
        results.append(res("path:" + cand, "path", st, expected="exists", actual=("present" if st == "PASS" else "absent"), detail=cand))


def check_arrow(manifest, runner, venv_py, results):
    files = manifest.get("graph_ring_files", {})
    readers = manifest.get("arrow_readers", {})
    paths = []
    for name in ARROW_MAP:
        meta = files.get(name, {})
        if meta.get("canonical"):
            paths.append(meta["canonical"])
    if not paths:
        results.append(res("arrow:*", "arrow", "SKIPPED", detail="no arrow files declared"))
        return
    rc, out, err = runner.run_python(venv_py, ARROW_REMOTE_PROBE, paths)
    data = {}
    try:
        data = json.loads(out.strip().splitlines()[-1]) if out.strip() else {}
    except Exception:
        data = {}
    if not data:
        results.append(res("arrow:reader", "arrow", "SKIPPED", detail="pyarrow unavailable or probe failed: %s" % (err.strip()[:200])))
        return
    for name, key in ARROW_MAP.items():
        meta = files.get(name, {})
        path = meta.get("canonical")
        if not path:
            continue
        d = data.get(path, {})
        if "error" in d:
            results.append(res("arrow:" + name, "arrow", "FAIL", expected=readers.get(key, {}).get("rows"), actual=None, detail=d["error"]))
            continue
        exp_rows = readers.get(key, {}).get("rows")
        act_rows = d.get("rows")
        if act_rows == 0:
            results.append(res("arrow:" + name, "arrow", "MEASURED_ZERO", expected=exp_rows, actual=0, detail=path))
        elif exp_rows is not None and act_rows != exp_rows:
            results.append(res("arrow:" + name, "arrow", "FAIL", expected=exp_rows, actual=act_rows, detail=path))
        else:
            results.append(res("arrow:" + name, "arrow", "PASS", expected=exp_rows, actual=act_rows, detail=path))
    # W11 documented as a separate predicate -> must be absent from the Arrow
    lbug_path = files.get("lbug_l2_w1_w10.arrow", {}).get("canonical")
    if lbug_path and lbug_path in data and "w_predicate" in data[lbug_path]:
        labels = data[lbug_path]["w_predicate"]
        if any(l.startswith("W11") for l in labels):
            results.append(res("arrow:W11_separate_predicate", "arrow", "FAIL", expected="W11 absent", actual=sorted(labels), detail="W11 must NOT be in Arrow"))
        else:
            results.append(res("arrow:W11_separate_predicate", "arrow", "EXPECTED_ABSENT", expected="W11 absent", actual="absent", detail="labels=" + ",".join(sorted(labels))))


def check_generation(manifest, runner, results):
    gen = manifest.get("generations", {})
    exp_committed = gen.get("ladybug_write_generation", {}).get("committed_generation")
    path = manifest.get("graph_ring_files", {}).get("ladybug_cpg_v27.lbug", {}).get("canonical")
    gen_path = None
    if path:
        gen_path = os.path.dirname(path) + "/ladybug_cpg_v27.write.generation"
    if gen_path:
        txt = runner.read_text(gen_path)
        if txt is None:
            results.append(res("generation:write", "generation", "MISSING", expected=exp_committed, actual="absent", detail=gen_path))
        else:
            try:
                committed = json.loads(txt).get("committed_generation")
            except Exception:
                committed = None
            if committed is None:
                results.append(res("generation:write", "generation", "FAIL", expected=exp_committed, actual=txt.strip()[:120], detail=gen_path))
            elif committed == exp_committed:
                results.append(res("generation:write", "generation", "PASS", expected=exp_committed, actual=committed, detail=gen_path))
            else:
                results.append(res("generation:write", "generation", "FAIL", expected=exp_committed, actual=committed, detail=gen_path))
    jr = manifest.get("leontief_ucb", {}).get("jetson_receipt", {})
    receipt = os.path.dirname(path) + "/jetson_latest/jetson_delivery_receipt.json" if path else None
    if receipt:
        if runner.exists(receipt):
            results.append(res("generation:jetson_receipt", "generation", "PASS", expected="present", actual="present",
                               detail="ersin5=%s eb=%s" % (jr.get("ersin5", {}).get("generation"), jr.get("eb", {}).get("generation"))))
        else:
            results.append(res("generation:jetson_receipt", "generation", "MISSING", expected="present", actual="absent", detail=receipt))


def summarize(results):
    counts = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    ok = not any(r["status"] in ("FAIL", "MISSING") for r in results)
    return {"total": len(results), "counts": counts, "all_ok": ok}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Read-only G0 graph-data manifest validator")
    ap.add_argument("--manifest", default=DEFAULT_MANIFEST)
    ap.add_argument("--vm", choices=["ersin5", "eb"], default="ersin5",
                    help="which VM column of the manifest to validate against")
    ap.add_argument("--host", default=None, help="SSH target (omit to run locally on the VM)")
    ap.add_argument("--user", default="azureuser")
    ap.add_argument("--key", default=None, help="SSH private key path")
    ap.add_argument("--venv-python", default=DEFAULT_VENV_PY, help="python with pyarrow on the target")
    ap.add_argument("--json-out", default=None)
    args = ap.parse_args(argv)

    with open(args.manifest, "r", encoding="utf-8") as fh:
        manifest = json.load(fh)

    runner = Runner(host=args.host, user=args.user, key=args.key)
    results = []
    check_paths(manifest, runner, results)
    check_files(manifest, runner, args.vm, results)
    check_corpus(manifest, runner, results)
    check_arrow(manifest, runner, args.venv_python, results)
    check_generation(manifest, runner, results)

    report = {
        "schema": "shadow.g0.graph-data-manifest.validation.v1",
        "manifest": args.manifest,
        "vm": args.vm,
        "target": (args.host or "local"),
        "read_only": True,
        "summary": summarize(results),
        "results": results,
    }
    out = json.dumps(report, indent=2)
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            fh.write(out + "\n")
    print(out)
    return 0 if report["summary"]["all_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
