"""Regression tests for scripts/indexing/render_ai_ignores.py (single AI-index allowlist)."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "render_ai_ignores", REPO_ROOT / "scripts" / "indexing" / "render_ai_ignores.py"
)
rai = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
sys.modules[SPEC.name] = rai  # dataclasses resolve their module via sys.modules
SPEC.loader.exec_module(rai)


CONFIG = {
    "schema_version": 1,
    "include_root_files": True,
    "include_dirs": ["src", "rust_controller", "docs", "data/knowledge"],
    "exclude_dirs": ["data/knowledge/kuzu_store"],
    "exclude_dir_names": ["target", "__pycache__"],
    "exclude_dir_name_prefixes": ["target_"],
    "exclude_dir_name_suffixes": [".egg-info"],
    "exclude_file_globs": [".env", "*.key", "*.zip", "*.db", "*.gz"],
    "outputs": [".aiexclude", ".geminiignore"],
}


def _touch(root: Path, rel: str, content: str = "x") -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content, encoding="utf-8")


class RenderAiIgnoresTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        _touch(self.root, "config/index_allowlist.json", json.dumps(CONFIG))
        for rel in (
            "AGENTS.md",
            ".env",
            "src/pkg/mod.py",
            "src/pkg.egg-info/PKG-INFO",
            "rust_controller/src/main.rs",
            "rust_controller/tests/unit.rs",
            "rust_controller/target/debug/huge.rlib",
            "rust_controller/target_dept2/x.o",
            "docs/plan.md",
            "docs/old/backup.tar.gz",
            "data/knowledge/taxonomy.json",
            "data/knowledge/kuzu_store/db_file",
            "data/memory/kuzu.db",
            "data/movy_runs/run1.json",
            "data/loose_catalog.json",
            "artifacts/old_copy/src/pkg/mod.py",
            "tests/test_top.py",
            ".github/schemas/chat.json",
            "ArCHitektur DIAGrAMME/a.md",
        ):
            _touch(self.root, rel)
        self.allow = rai.load_allowlist(self.root / "config" / "index_allowlist.json")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_deny_list_hides_everything_not_allowed_and_anchors_to_root(self) -> None:
        dirs, files = rai.denied_paths(self.root, self.allow)
        for expected in (
            "artifacts",
            "tests",
            ".github",
            "config",
            "data/memory",
            "data/movy_runs",
            "ArCHitektur DIAGrAMME",
            "data/knowledge/kuzu_store",
        ):
            self.assertIn(expected, dirs)
        self.assertIn("data/loose_catalog.json", files)
        for allowed in ("src", "rust_controller", "docs", "data/knowledge", "data"):
            self.assertNotIn(allowed, dirs)
        rendered = rai.render(self.root, self.allow).splitlines()
        self.assertIn("/tests/", rendered)
        self.assertNotIn("tests/", rendered)
        self.assertIn("/data/loose_catalog.json", rendered)

    def test_manifest_contains_only_allowed_source_including_nested_tests(self) -> None:
        paths = {f["path"] for f in rai.build_manifest(self.root, self.allow)["files"]}
        self.assertEqual(
            paths,
            {
                "AGENTS.md",
                "src/pkg/mod.py",
                "rust_controller/src/main.rs",
                "rust_controller/tests/unit.rs",
                "docs/plan.md",
                "data/knowledge/taxonomy.json",
            },
        )
        for forbidden in (
            ".env",
            "artifacts/old_copy/src/pkg/mod.py",
            "tests/test_top.py",
            ".github/schemas/chat.json",
            "rust_controller/target/debug/huge.rlib",
            "docs/old/backup.tar.gz",
            "data/knowledge/kuzu_store/db_file",
            "data/memory/kuzu.db",
        ):
            self.assertNotIn(forbidden, paths)

    def test_write_then_check_is_clean_and_drift_is_detected(self) -> None:
        self.assertNotEqual(rai.check(self.root, self.allow), [])
        self.assertEqual(rai.main(["--root", str(self.root), "--write"]), 0)
        self.assertEqual(rai.check(self.root, self.allow), [])
        text = (self.root / ".aiexclude").read_text(encoding="utf-8")
        self.assertNotIn("!", "".join(ln for ln in text.splitlines() if not ln.startswith("#")))
        # A new top-level folder must become drift until regenerated.
        _touch(self.root, "new_unplanned_folder/file.md")
        problems = rai.check(self.root, self.allow)
        self.assertTrue(any("/new_unplanned_folder/" in p for p in problems))
        self.assertEqual(rai.main(["--root", str(self.root), "--check"]), 1)

    def test_check_rejects_sneaky_hand_edits_and_stale_allowlist_hash(self) -> None:
        rai.main(["--root", str(self.root), "--write"])
        for sneaky in ("src/\n", "/docs/\n", "src/**\n", "!keep.txt\n"):
            p = self.root / ".geminiignore"
            orig = p.read_text(encoding="utf-8")
            p.write_text(orig + sneaky, encoding="utf-8")
            problems = rai.check(self.root, self.allow)
            self.assertTrue(problems, f"expected check() to reject {sneaky!r}")
            p.write_text(orig, encoding="utf-8")

        # Editing config without re-running --write must trigger hash drift.
        updated = dict(CONFIG, exclude_file_globs=[".env", "*.zip"])
        (self.root / "config" / "index_allowlist.json").write_text(
            json.dumps(updated), encoding="utf-8"
        )
        new_allow = rai.load_allowlist(self.root / "config" / "index_allowlist.json")
        problems = rai.check(self.root, new_allow)
        self.assertTrue(any("Allowlist-Hash veraltet" in pr for pr in problems))

    def test_junction_or_symlink_inside_allowed_dir_is_not_traversed(self) -> None:
        with tempfile.TemporaryDirectory() as outside_dir:
            outside = Path(outside_dir)
            _touch(outside, "secret.txt", "TOP_SECRET")
            link_path = self.root / "docs" / "linked_outside"
            created = False
            if os.name == "nt":
                res = subprocess.run(
                    ["cmd", "/c", "mklink", "/J", str(link_path), str(outside)],
                    capture_output=True,
                )
                created = res.returncode == 0
            else:
                os.symlink(outside, link_path, target_is_directory=True)
                created = True
            self.assertTrue(created, "failed to create test junction/symlink")
            paths = {f["path"] for f in rai.build_manifest(self.root, self.allow)["files"]}
            self.assertFalse(any("linked_outside" in p for p in paths))

    @unittest.skipUnless(os.name == "nt", "Windows case-insensitivity check")
    def test_windows_case_insensitive_exclusions(self) -> None:
        _touch(self.root, "docs/SECRET.KEY", "x")
        _touch(self.root, "docs/TARGET/out.txt", "x")
        paths = {f["path"] for f in rai.build_manifest(self.root, self.allow)["files"]}
        self.assertNotIn("docs/SECRET.KEY", paths)
        self.assertNotIn("docs/TARGET/out.txt", paths)

    def test_config_validation_rejects_bad_paths_patterns_and_nesting(self) -> None:
        bad_configs = [
            dict(CONFIG, exclude_dirs=["artifacts/x"]),
            dict(CONFIG, include_dirs=["docs", "docs/sub"]),
            dict(CONFIG, include_dirs=["/abs/path"]),
            dict(CONFIG, include_dirs=["."]),
            dict(CONFIG, include_dirs=["docs/./sub"]),
            dict(CONFIG, include_dirs=["C:rel_drive"]),
            dict(CONFIG, exclude_file_globs=["!important.log"]),
            dict(CONFIG, exclude_file_globs=["*.tmp\n!hack"]),
            dict(CONFIG, exclude_dir_names=["a/b"]),
        ]
        for idx, cfg_data in enumerate(bad_configs):
            cfg = self.root / f"bad_{idx}.json"
            cfg.write_text(json.dumps(cfg_data), encoding="utf-8")
            with self.assertRaises(ValueError, msg=f"bad_configs[{idx}] should fail"):
                rai.load_allowlist(cfg)

    def test_default_stdout_is_utf8_lf_and_byte_identical_to_written_file(self) -> None:
        _touch(self.root, "Geheim_日本語/note.txt")
        rai.main(["--root", str(self.root), "--write"])
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "indexing" / "render_ai_ignores.py"),
             "--root", str(self.root)],
            capture_output=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", errors="replace"))
        self.assertEqual(proc.stdout, (self.root / ".aiexclude").read_bytes())

    def test_repo_allowlist_is_valid_and_covers_requested_scope(self) -> None:
        allow = rai.load_allowlist(REPO_ROOT / "config" / "index_allowlist.json")
        for required in (
            "adapters",
            "agents",
            "config",
            "crates",
            "crates_movy_adapted",
            "data/knowledge",
            "data/knowledge_stores",
            "docs",
            "edge_memory",
            "external_frameworks",
            "research",
            "rust_controller",
            "schemas",
            "scripts",
            "src",
        ):
            self.assertIn(required, allow.include_dirs)
        self.assertIn("external_frameworks/belobog", allow.exclude_dirs)
        self.assertIn("scripts/_archive_202611", allow.exclude_dirs)
        self.assertTrue(allow.include_root_files)
        self.assertNotIn("artifacts", allow.include_dirs)
        self.assertNotIn("archive", allow.include_dirs)
        self.assertIn(".env", allow.exclude_file_globs)


if __name__ == "__main__":
    unittest.main()
