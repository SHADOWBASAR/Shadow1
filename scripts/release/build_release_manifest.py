"""Build bounded release provenance; never executes builds, tests, or deployments.

Usage: python scripts/release/build_release_manifest.py --root . --base-commit HEAD
       --inputs release-inputs.json --output artifacts/release.json

Inputs are JSON: include (explicit relative file paths), cargo {lockfiles,
features, toolchain_records}, python {requirements, interpreter_identity_records},
evidence [{path, sha256, content_digest, result, exit_code}], and dispositions
{path: {decision: "needed"|"intentionally_unchanged", reason, working_sha256,
base_sha256, staging_sha256}}. known_differences optionally lists additional
included paths requiring disposition. A staging manifest has files {path:
{sha256, bytes}}. Identity records are supplied files; no interpreter is invoked.

release_ready means the supplied provenance contract is complete. Evidence is
hash-bound caller-supplied testimony, never independent proof of passing tests
or authorization to deploy. Digests omit time, machine paths and output path.
"""

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def safe_path(root, name):
    if not isinstance(name, str) or "\\" in name or ":" in name:
        raise ValueError("expected a relative POSIX path: %r" % name)
    path = PurePosixPath(name)
    if path.is_absolute() or not path.parts or any(p in ("..", ".git") for p in path.parts) or path.as_posix() != name:
        raise ValueError("unsafe path: %r" % name)
    candidate = root.joinpath(*path.parts)
    cursor = root
    for part in path.parts:
        cursor = cursor / part
        if cursor.is_symlink() or (hasattr(cursor, "is_junction") and cursor.is_junction()):
            raise ValueError("symlink/junction rejected: " + name)
    if not candidate.resolve().is_relative_to(root):
        raise ValueError("outside tree: " + name)
    return candidate


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], check=True, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, shell=False).stdout


def safe_commitish(value):
    """Reject option/revision injection while retaining normal commit-ish names.

    Leading underscores are valid Git reference characters (e.g. the `_release`
    branch), so the allowlist permits them; a leading `-` (option/argument
    injection) stays rejected and `--end-of-options` plus `^{commit}` exact
    revision resolution remain enforced at the call site. The pattern is a flat
    character class with a single quantifier: linear-time, no backtracking
    blow-up (SonarQube pythonsecurity:S8705 remediation note).
    """
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._/@~^+{}-]*", value):
        raise ValueError("unsafe base commit-ish")
    return value


def build_manifest(root, base_commit, inputs, staging=None):
    root = Path(root).resolve(strict=True)
    if git(root, "rev-parse", "--show-toplevel").decode().strip().replace("\\", "/").lower() != root.as_posix().lower():
        raise ValueError("root must be repository top level")
    base = git(root, "rev-parse", "--verify", "--end-of-options", safe_commitish(base_commit) + "^{commit}").decode().strip()
    head = git(root, "rev-parse", "HEAD").decode().strip()
    errors = []
    include = inputs.get("include", [])
    if not isinstance(include, list) or not include or len(include) != len(set(include)):
        raise ValueError("include must be a nonempty unique explicit path list")
    records = {}
    for name in sorted(include):
        path = safe_path(root, name)
        try:
            data = path.read_bytes()
        except (OSError, ValueError) as exc:
            errors.append("missing/unreadable input %s: %s" % (name, exc))
            data = None
        # ls-tree distinguishes missing blobs from Git command failures.
        tree = git(root, "ls-tree", base, "--", ":(literal)" + name).decode().strip()
        original = None
        blob_id = None
        if tree:
            metadata = tree.split("\t", 1)[0].split()
            if metadata[0] not in ("100644", "100755") or metadata[1] != "blob":
                raise ValueError("base is not a regular file: " + name)
            blob_id = metadata[2]
            original = git(root, "cat-file", "blob", blob_id)
        records[name] = {"working_sha256": digest(data) if data is not None else None,
                         "bytes": len(data) if data is not None else None,
                         "base_sha256": digest(original) if original is not None else None,
                         "base_blob": blob_id,
                         "changed_from_base": data != original}
    content_digest = digest(canonical({"files": {p: r["working_sha256"] for p, r in records.items()},
                                       "cargo": inputs.get("cargo", {}), "python": inputs.get("python", {})}))
    patch_digest = digest(canonical({"base_commit": base, "files": records}))

    def required_paths(group, key):
        values = group.get(key, [])
        if not isinstance(values, list) or not values:
            errors.append("missing input category: " + key)
            return
        for value in values:
            if value not in records or records[value]["working_sha256"] is None:
                errors.append("required %s not included/readable: %s" % (key, value))

    cargo = inputs.get("cargo", {})
    python = inputs.get("python", {})
    for key in ("lockfiles", "toolchain_records"):
        required_paths(cargo, key)
    for key in ("requirements", "interpreter_identity_records"):
        required_paths(python, key)
    features = cargo.get("features")
    if not isinstance(features, dict) or not features:
        errors.append("cargo.features requires explicit manifest -> feature-list records")
    else:
        for name, value in features.items():
            if name not in records or not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                errors.append("invalid Cargo feature record: " + name)

    staged = staging.get("files", {}) if staging is not None else {}
    if staging is not None and (not isinstance(staged, dict) or not staged):
        errors.append("staging files missing")
    staging_comparison = {}
    for name, frozen in sorted(staged.items()):
        safe_path(root, name)
        if not isinstance(frozen, dict) or not re.fullmatch(r"[0-9a-f]{64}", str(frozen.get("sha256", ""))):
            errors.append("invalid staging hash: " + name)
            continue
        current = records.get(name)
        if type(frozen.get("bytes")) is not int or frozen["bytes"] < 0:
            errors.append("missing/invalid/stale staging size: " + name)
        changed = current is None or current["working_sha256"] != frozen["sha256"]
        staging_comparison[name] = {"staging_sha256": frozen["sha256"], "changed_after_staging": changed}
        if current is None or (type(frozen.get("bytes")) is int
                               and current["working_sha256"] == frozen["sha256"]
                               and current["bytes"] != frozen["bytes"]):
            errors.append("staged file omitted or has size mismatch: " + name)
    known = inputs.get("known_differences", [])
    if not isinstance(known, list):
        raise ValueError("known_differences must be a list")
    differences = {p for p, r in records.items() if r["changed_from_base"]}
    differences.update(p for p, r in staging_comparison.items() if r["changed_after_staging"])
    differences.update(known)
    dispositions = inputs.get("dispositions", {})
    for name in sorted(differences):
        item = dispositions.get(name, {})
        record = records.get(name)
        expected = {"working_sha256": record["working_sha256"] if record else None,
                    "base_sha256": record["base_sha256"] if record else None,
                    "staging_sha256": staging_comparison.get(name, {}).get("staging_sha256")}
        if (record is None or item.get("decision") not in ("needed", "intentionally_unchanged")
                or not isinstance(item.get("reason"), str) or not item["reason"].strip()
                or any(k not in item or item[k] != v for k, v in expected.items())):
            errors.append("missing/invalid/stale disposition: " + name)
    evidence_records = []
    evidence = inputs.get("evidence", [])
    if not isinstance(evidence, list) or not evidence:
        errors.append("missing evidence references")
        evidence = []
    for item in evidence:
        path = safe_path(root, item.get("path"))
        actual = digest(path.read_bytes()) if path.is_file() else None
        valid = (actual is not None and actual == item.get("sha256")
                 and item.get("content_digest") == content_digest
                 and item.get("result") == "passed" and type(item.get("exit_code")) is int
                 and item["exit_code"] == 0)
        evidence_records.append({**item, "observed_sha256": actual, "reference_valid": valid})
        if not valid:
            errors.append("invalid evidence reference: " + str(item.get("path")))
    return {"schema_version": 1, "base_commit": base, "head_commit": head,
            "files": records, "content_digest": content_digest, "patch_digest": patch_digest,
            "input_contract_digest": digest(canonical(inputs)),
            "staging_manifest_digest": digest(canonical(staging)) if staging is not None else None,
            "cargo": cargo, "python": python, "staging_comparison": staging_comparison,
            "known_differences": sorted(differences), "dispositions": dispositions,
            "evidence": evidence_records, "evidence_independently_verified": False,
            "release_ready": not errors, "readiness_scope": "provenance completeness only; no test or deploy approval",
            "errors": sorted(errors)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--base-commit", required=True)
    parser.add_argument("--inputs", required=True, type=Path)
    parser.add_argument("--staging-manifest", type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        inputs = json.loads(args.inputs.read_text(encoding="utf-8-sig"))
        staging = json.loads(args.staging_manifest.read_text(encoding="utf-8-sig")) if args.staging_manifest else None
        result = build_manifest(args.root, args.base_commit, inputs, staging)
        # Exclusive create: never overwrite source, evidence, or a frozen manifest.
        with args.output.open("x", encoding="utf-8", newline="\n") as output:
            output.write(json.dumps(result, indent=2, sort_keys=True) + "\n")
        print(json.dumps({"release_ready": result["release_ready"], "content_digest": result["content_digest"], "errors": result["errors"]}))
        return 0 if result["release_ready"] else 1
    except (ValueError, OSError, subprocess.CalledProcessError, TypeError, AttributeError) as exc:
        print("manifest error: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
