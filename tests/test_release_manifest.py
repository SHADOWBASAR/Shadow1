"""Release provenance tests use isolated local Git repositories; no live services."""

import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest


SPEC = importlib.util.spec_from_file_location(
    "release_manifest", Path(__file__).resolve().parents[1] / "scripts/release/build_release_manifest.py")
manifest = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(manifest)


class ReleaseManifestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.run_git("init", "-q")
        self.run_git("config", "user.email", "release-test@example.invalid")
        self.run_git("config", "user.name", "Release Test")
        self.run_git("config", "core.autocrlf", "false")
        for name in ("source.py", "Cargo.toml", "Cargo.lock", "toolchain.txt", "requirements.txt", "python-identity.json"):
            (self.root / name).write_text("initial\n", encoding="utf-8")
        self.run_git("add", ".")
        self.run_git("commit", "-qm", "fixture")
        self.inputs = {"include": ["source.py", "Cargo.toml", "Cargo.lock", "toolchain.txt", "requirements.txt", "python-identity.json"],
                       "cargo": {"lockfiles": ["Cargo.lock"], "features": {"Cargo.toml": []}, "toolchain_records": ["toolchain.txt"]},
                       "python": {"requirements": ["requirements.txt"], "interpreter_identity_records": ["python-identity.json"]}}
        self.evidence()

    def run_git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), *args], check=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout

    def build(self, staging=None):
        return manifest.build_manifest(self.root, "HEAD", self.inputs, staging)

    def evidence(self):
        (self.root / "test.log").write_bytes(b"fixture evidence: passed")
        self.inputs["evidence"] = [{"path": "test.log", "sha256": manifest.digest(b"fixture evidence: passed"),
                                    "content_digest": self.build()["content_digest"], "result": "passed", "exit_code": 0}]

    def disposition(self, result, name):
        record = result["files"][name]
        self.inputs.setdefault("dispositions", {})[name] = {
            "decision": "needed", "reason": "reviewed fixture change", "working_sha256": record["working_sha256"],
            "base_sha256": record["base_sha256"],
            "staging_sha256": result["staging_comparison"].get(name, {}).get("staging_sha256")}

    def test_dirty_source_is_bound_separately_from_commit_and_requires_disposition(self):
        before = self.build()
        self.assertTrue(before["release_ready"])
        (self.root / "source.py").write_bytes(b"changed\n")
        changed = self.build()
        self.assertEqual(before["head_commit"], changed["head_commit"])
        self.assertEqual(before["files"]["source.py"]["working_sha256"], changed["files"]["source.py"]["base_sha256"])
        self.assertNotEqual(before["content_digest"], changed["content_digest"])
        self.assertNotEqual(before["patch_digest"], changed["patch_digest"])
        self.assertFalse(changed["release_ready"])
        self.disposition(changed, "source.py")
        self.evidence()
        self.assertTrue(self.build()["release_ready"])

    def test_deterministic_digest_and_explicit_scope(self):
        first = self.build()
        (self.root / "unlisted.txt").write_text("ignored by bounded contract")
        self.inputs["include"].reverse()
        second = self.build()
        for key in ("content_digest", "patch_digest", "files"):
            self.assertEqual(first[key], second[key])

    def test_changes_after_staging_and_stale_disposition_block_readiness(self):
        frozen = {"files": {p: {"sha256": r["working_sha256"], "bytes": r["bytes"]} for p, r in self.build()["files"].items()}}
        (self.root / "source.py").write_bytes(b"changed\n\n")
        changed = self.build(frozen)
        self.assertTrue(changed["staging_comparison"]["source.py"]["changed_after_staging"])
        self.assertFalse(changed["release_ready"])
        self.disposition(changed, "source.py")
        self.evidence()
        self.assertTrue(self.build(frozen)["release_ready"])
        (self.root / "source.py").write_bytes(b"even later")
        self.evidence()
        self.assertFalse(self.build(frozen)["release_ready"])

    def test_missing_inputs_evidence_unknown_disposition_and_features_fail_closed(self):
        baseline = copy.deepcopy(self.inputs)
        mutations = [lambda: self.inputs.pop("evidence"),
                     lambda: self.inputs["python"].pop("requirements"),
                     lambda: (self.root / "Cargo.lock").unlink(),
                     lambda: self.inputs.update(known_differences=["unlisted.py"]),
                     lambda: self.inputs["evidence"][0].update(exit_code=1),
                     lambda: self.inputs["cargo"]["features"].update({"Cargo.toml": ["changed"]})]
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                self.inputs = copy.deepcopy(baseline)
                (self.root / "Cargo.lock").write_text("initial\n", encoding="utf-8")
                mutate()
                self.assertFalse(self.build()["release_ready"])

    def test_changed_evidence_is_invalid(self):
        (self.root / "test.log").write_bytes(b"rewritten")
        self.assertFalse(self.build()["release_ready"])

    def test_missing_or_wrong_staging_file_size_rejects_readiness(self):
        record = self.build()["files"]["source.py"]
        for frozen in (
            {"sha256": record["working_sha256"]},
            {"sha256": record["working_sha256"], "bytes": "4"},
            {"sha256": record["working_sha256"], "bytes": -1},
            {"sha256": record["working_sha256"], "bytes": record["bytes"] + 1},
        ):
            with self.subTest(frozen=frozen):
                result = self.build({"files": {"source.py": frozen}})
                self.assertFalse(result["release_ready"])

    def test_staged_scope_cannot_be_silently_omitted(self):
        frozen = {"files": {"omitted.py": {"sha256": "0" * 64}}}
        self.assertFalse(self.build(frozen)["release_ready"])

    def test_outside_and_metadata_paths_rejected(self):
        for name in ("../outside", "/outside", "C:/outside", ".git/config", "folder/../source.py"):
            with self.subTest(path=name), self.assertRaises(ValueError):
                manifest.safe_path(self.root, name)

    def test_symlink_rejected(self):
        link = self.root / "linked.py"
        try:
            link.symlink_to(self.root / "source.py")
        except OSError:
            self.skipTest("OS does not grant symlink creation")
        with self.assertRaises(ValueError):
            manifest.safe_path(self.root, "linked.py")

    def test_cli_requires_output_and_never_overwrites(self):
        input_path = self.root / "inputs.json"
        input_path.write_text(json.dumps(self.inputs), encoding="utf-8")
        output = self.root / "manifest.json"
        args = ["--root", str(self.root), "--base-commit", "HEAD", "--inputs", str(input_path), "--output", str(output)]
        self.assertEqual(manifest.main(args), 0)
        contents = output.read_bytes()
        self.assertEqual(manifest.main(args), 2)
        self.assertEqual(output.read_bytes(), contents)


if __name__ == "__main__":
    unittest.main()
