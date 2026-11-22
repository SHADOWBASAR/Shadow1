"""Regression tests for scripts/release/gitops_guard.py using isolated Git repos."""

from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "gitops_guard", REPO_ROOT / "scripts" / "release" / "gitops_guard.py"
)
guard = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(guard)


def _sample_cargo_toml(crate_count: int) -> str:
    lines = ['[package]', 'name = "shadow-rust-controller"', 'version = "0.1.0"', '', '[dependencies]']
    for idx in range(crate_count):
        lines.append(f'local_crate_{idx} = {{ path = "../crates/c{idx}" }}')
    return "\n".join(lines) + "\n"


def _sample_lib_rs(crate_count: int, include_monitor: bool = True) -> str:
    monitor_line = "pub mod monitor;\n" if include_monitor else "// removed\n"
    return (
        f"{monitor_line}"
        f"pub fn bound_local_crates_count() -> usize {{\n    {crate_count}\n}}\n"
    )


class GitOpsGuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self._git("init", "-q")
        self._git("config", "user.email", "gitops-test@example.invalid")
        self._git("config", "user.name", "GitOps Test")
        self._git("config", "core.autocrlf", "false")

        self._write("rust_controller/Cargo.toml", _sample_cargo_toml(28))
        self._write("rust_controller/src/lib.rs", _sample_lib_rs(28, include_monitor=True))
        self._write("data/memory/cognee_memory.json", '{"ok": true}\n')
        self._write(
            "docs/coordination.json",
            json.dumps(
                {"current_execution": {"owner": "shadow-coordinator", "full_loop_accepted": False}},
                indent=2,
            )
            + "\n",
        )
        self._write("docs/progress.json", '{"status": "ok"}\n')
        self._write("app.py", "def run():\n    return 1\n")
        self._git("add", ".")
        self._git("commit", "-qm", "initial")

    def _git(self, *args: str) -> bytes:
        return subprocess.run(
            ["git", "-C", str(self.root), *args],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ).stdout

    def _write(self, rel: str, text: str) -> None:
        target = self.root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")

    def test_empty_staged_index_fails_closed(self):
        res = guard.check_staged(self.root)
        self.assertFalse(res["ok"])
        self.assertIn("empty_staged_index", res["errors"])

    def test_explicit_allowlist_passes_and_blocks_outside_claim(self):
        self._write("app.py", "def run():\n    return 2\n")
        self._git("add", "app.py")

        ok_res = guard.check_staged(self.root, allowed_paths=["app.py"])
        self.assertTrue(ok_res["ok"], ok_res)

        blocked_res = guard.check_staged(self.root, allowed_paths=["other.py"])
        self.assertFalse(blocked_res["ok"])
        self.assertIn("outside_allowed_claim:app.py", blocked_res["errors"])

    def test_forbidden_db_legacy_and_memory_deletion_blocked(self):
        self._write("data/memory/asi_arch_memory.db", "sqlite-bytes")
        self._write("data/memory/sync.jsonl.legacy_quarantine", "legacy")
        self._write("artifacts/ref-run-2026-11-18/extra.json", "{}")
        (self.root / "data/memory/cognee_memory.json").unlink()
        self._git(
            "add",
            "data/memory/asi_arch_memory.db",
            "data/memory/sync.jsonl.legacy_quarantine",
            "artifacts/ref-run-2026-11-18/extra.json",
            "data/memory/cognee_memory.json",
        )
        res = guard.check_staged(self.root)
        self.assertFalse(res["ok"])
        joined = "\n".join(res["errors"])
        self.assertIn("forbidden_suffix:.db:data/memory/asi_arch_memory.db", joined)
        self.assertIn("forbidden_legacy_backup:data/memory/sync.jsonl.legacy_quarantine", joined)
        self.assertIn("forbidden_prefix:artifacts/ref-run-2026-11-18/", joined)
        self.assertIn("forbidden_delete_memory_asset:data/memory/cognee_memory.json", joined)

    def test_f27_f28_blocks_crate_reduction_or_monitor_removal(self):
        self._write("rust_controller/Cargo.toml", _sample_cargo_toml(20))
        self._write("rust_controller/src/lib.rs", _sample_lib_rs(20, include_monitor=False))
        self._git("add", "rust_controller/Cargo.toml", "rust_controller/src/lib.rs")

        res = guard.check_staged(self.root)
        self.assertFalse(res["ok"])
        self.assertIn("f27_local_crates_mismatch:expected=28,found=20", res["errors"])
        self.assertIn("f27_missing_pub_mod_monitor", res["errors"])
        self.assertIn("f27_bound_local_crates_count_mismatch:expected=28,found=20", res["errors"])

    def test_invalid_coordination_json_and_secret_leak_blocked(self):
        self._write("docs/coordination.json", '{"current_execution": {"owner": "rogue-agent"}}\n')
        self._write("app.py", 'KEY = "suiprivkey1qpzry9x8gf2tvdw0s3jn54khce6mua7l"\n')
        self._git("add", "docs/coordination.json", "app.py")

        res = guard.check_staged(self.root)
        self.assertFalse(res["ok"])
        self.assertTrue(any(e.startswith("invalid_coordination_owner:") for e in res["errors"]), res["errors"])
        self.assertIn("potential_secret_leak:sui_private_key:app.py", res["errors"])

    def test_sync_manifest_roundtrip_and_tamper_detection(self):
        base = self._git("rev-parse", "HEAD").decode().strip()
        self._write("app.py", "def run():\n    return 42\n")
        self._write("new_mod.py", "VALUE = 7\n")
        self._git("add", "app.py", "new_mod.py")
        self._git("commit", "-qm", "update")
        head = self._git("rev-parse", "HEAD").decode().strip()

        manifest = guard.build_sync_manifest(self.root, f"{base}..{head}")
        self.assertEqual(sorted(manifest["files"].keys()), ["app.py", "new_mod.py"])

        # Mirror synced files into a separate target directory (simulating VM Shadow1)
        with tempfile.TemporaryDirectory() as vm_tmp:
            vm_dir = Path(vm_tmp)
            (vm_dir / "app.py").write_text("def run():\n    return 42\n", encoding="utf-8", newline="\n")
            (vm_dir / "new_mod.py").write_text("VALUE = 7\n", encoding="utf-8", newline="\n")

            ok = guard.verify_sync_manifest(vm_dir, manifest)
            self.assertTrue(ok["ok"], ok)
            self.assertEqual(ok["matched_files"], 2)

            # Mutate one file on target -> fail-closed SHA-256 mismatch
            (vm_dir / "app.py").write_text("def run():\n    return 99\n", encoding="utf-8", newline="\n")
            bad = guard.verify_sync_manifest(vm_dir, manifest)
            self.assertFalse(bad["ok"])
            self.assertTrue(any(e.startswith("sha256_mismatch:app.py:") for e in bad["errors"]))

            # Tamper manifest digest -> fail-closed
            tampered = copy.deepcopy(manifest)
            tampered["manifest_digest"] = "0" * 64
            bad_digest = guard.verify_sync_manifest(vm_dir, tampered)
            self.assertFalse(bad_digest["ok"])
            self.assertIn("manifest_digest_mismatch", bad_digest["errors"])

    def test_live_shadow1_repo_passes_f27_f28_protection_check(self):
        res = guard.check_protection(REPO_ROOT)
        self.assertTrue(res["ok"], res)


if __name__ == "__main__":
    unittest.main()
