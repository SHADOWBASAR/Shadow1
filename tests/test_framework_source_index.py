"""Focused tests for opt-in curated framework source indexing.

These tests build throwaway git repositories in temporary directories. They only
exercise ``scripts.indexing.build_system_index``; the real Movy checkout is never
touched or executed.
"""
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.indexing import build_system_index as bsi  # noqa: E402


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def init_repo(root: Path) -> None:
    git(root, "init", "-q")
    git(root, "config", "user.email", "t@example.invalid")
    git(root, "config", "user.name", "test")


class FrameworkSourceIndexTests(unittest.TestCase):
    def make_framework_repo(self, root: Path) -> None:
        """Create a fake framework checkout with source plus exclusions."""
        fw = root / "external_frameworks" / "movy"
        (fw / "crates" / "movy").mkdir(parents=True)
        (fw / "crates" / "movy-replay").mkdir(parents=True)
        (fw / "target").mkdir(parents=True)
        (fw / ".git").mkdir(parents=True)
        (fw / "crates" / "movy" / "Cargo.toml").write_text(
            '[package]\nname = "movy"\nversion = "0.0.4"\n', encoding="utf-8")
        (fw / "crates" / "movy-replay" / "Cargo.toml").write_text(
            '[package]\nname = "movy-replay"\nversion = "0.0.1"\n', encoding="utf-8")
        (fw / "crates" / "movy" / "main.rs").write_text(
            "pub struct Runner { n: u32 }\nfn helper() {}\n", encoding="utf-8")
        (fw / "crates" / "movy-replay" / "tracer.rs").write_text(
            "pub enum Step { A, B }\nmod inner {}\n", encoding="utf-8")
        # Must never be recorded.
        (fw / "target" / "junk.rs").write_text("fn leaked() {}\n", encoding="utf-8")
        (fw / ".git" / "config").write_text("secret\n", encoding="utf-8")
        (fw / ".env").write_text("TOKEN=abc\n", encoding="utf-8")
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "framework")
        # Untracked-but-nonignored source, plus an ingested data payload.
        (fw / "crates" / "movy" / "extra.rs").write_text("fn untracked_fn() {}\n", encoding="utf-8")
        (fw / "data").mkdir()
        (fw / "data" / "corpus.json").write_text("{}", encoding="utf-8")

    def test_framework_source_is_not_indexed_by_default(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo(root)
            self.make_framework_repo(root)
            summary = bsi.build(root, root / "out")
            self.assertEqual(summary["framework_sources"], [])
            self.assertEqual(summary["framework_source_symbols"], 0)
            # The payload exclusion still hides the whole vendor tree by default.
            self.assertFalse(any(r.get("indexed_content") for r in _read(root / "out" / "files.jsonl")
                                 if "external_frameworks" in r["path"]))

    def test_opt_in_indexes_symbols_hashes_and_packages(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo(root)
            self.make_framework_repo(root)
            summary = bsi.build(root, root / "out", ["external_frameworks/movy"])
            fw = summary["framework_sources"][0]
            names = {p["name"] for p in fw["cargo_packages"]}
            self.assertEqual(names, {"movy", "movy-replay"})
            files = {r["path"]: r for r in _read(root / "out" / "framework-files.jsonl")}
            main = files["external_frameworks/movy/crates/movy/main.rs"]
            self.assertEqual(main["package"], "movy")
            self.assertTrue(main["tracked"])
            self.assertTrue(main["sha256"])
            extra = files["external_frameworks/movy/crates/movy/extra.rs"]
            self.assertFalse(extra["tracked"], "untracked provenance must be recorded")
            symbols = {r["name"] for r in _read(root / "out" / "framework-symbols.jsonl")}
            self.assertLessEqual({"Runner", "helper", "Step", "inner", "untracked_fn"}, symbols)
            parsers = {r["parser"] for r in _read(root / "out" / "framework-symbols.jsonl")}
            self.assertEqual(parsers, {"rust_lexical"})

    def test_opt_in_still_excludes_payloads_and_secrets(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo(root)
            self.make_framework_repo(root)
            bsi.build(root, root / "out", ["external_frameworks/movy"])
            recorded = [r["path"] for r in _read(root / "out" / "framework-files.jsonl")]
            for forbidden in ("target/junk.rs", ".git/config", ".env", "data/corpus.json"):
                self.assertFalse(any(forbidden in p for p in recorded), forbidden)

    def test_rejects_path_escape_and_payload_root(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo(root)
            (root / "inside").mkdir()
            outside = Path(tmp).parent / (Path(tmp).name + "_outside")
            with self.assertRaises(ValueError):
                bsi.resolve_framework_dir(root, "../" + outside.name)
            (root / "data").mkdir()
            with self.assertRaises(ValueError):
                bsi.resolve_framework_dir(root, "data")

    def test_cargo_members_are_parsed_not_guessed_from_comments(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "Cargo.toml").write_text(
                '# [package]\n[workspace]\nname = "not_a_package"\n', encoding="utf-8")
            (root / "data").mkdir()
            (root / "data" / "Cargo.toml").write_text(
                '[package]\nname = "payload"\n', encoding="utf-8")
            self.assertEqual(bsi.cargo_packages(root), [])

    def test_rejects_symlink(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root.parent / (root.name + "_outside")
            link = root / "linked"
            try:
                link.symlink_to(outside, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("symlinks unavailable on this platform")
            with self.assertRaises(ValueError):
                bsi.resolve_framework_dir(root, "linked")

    def test_cli_default_is_backward_compatible_and_opt_in_validates(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            init_repo(root)
            self.make_framework_repo(root)
            out = root / "out"
            with argv(["--root", str(root), "--out", str(out)]):
                self.assertEqual(bsi.main(), 0)
            self.assertEqual(json.loads((out / "summary.json").read_text(encoding="utf-8"))["framework_sources"], [])
            # A missing opt-in path fails loudly instead of silently skipping.
            with argv(["--root", str(root), "--out", str(out), "--framework-source", "external_frameworks/absent"]):
                with self.assertRaises(SystemExit) as ctx:
                    bsi.main()
                self.assertEqual(ctx.exception.code, 2)


def _read(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


from contextlib import contextmanager  # noqa: E402


@contextmanager
def argv(args):
    """Drive main() in-process without leaking sys.argv."""
    old = sys.argv
    sys.argv = ["build_system_index.py", *args]
    try:
        yield
    finally:
        sys.argv = old


if __name__ == "__main__":
    unittest.main()
