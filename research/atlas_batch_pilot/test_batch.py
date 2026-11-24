import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "quality_atlas_20261123_v1" if (HERE.parent / "quality_atlas_20261123_v1" / "atlas.py").exists() else HERE.parent / "quality_atlas"))
import atlas
import batch


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(atlas.__file__).with_name("public_cases.json")

    def test_cli_output_exactly_matches_repeated_original(self):
        a, b = io.StringIO(), io.StringIO()
        argv = [str(self.path), "--about", "sui-pr-27375", "--as-of", "2026-11-23"]
        with redirect_stdout(a):
            for _ in range(3):
                atlas.main(argv)
        with redirect_stdout(b):
            batch.main(argv + ["--repeat", "3"])
        self.assertEqual(hashlib.sha256(a.getvalue().encode()).hexdigest(), hashlib.sha256(b.getvalue().encode()).hexdigest())
        self.assertEqual(a.getvalue(), b.getvalue())

    def test_no_cross_invocation_stale_result(self):
        data = json.loads(self.path.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fixture.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            first = batch.run(path)[0]
            data["nodes"][0]["label"] += " changed"
            path.write_text(json.dumps(data), encoding="utf-8")
            second = batch.run(path)[0]
            self.assertNotEqual(first, second)
            self.assertEqual(second, json.dumps(atlas.select(data), ensure_ascii=False, separators=(",", ":")))

    def test_invalid_input_not_cached_and_repeat_rejected(self):
        with self.assertRaises(ValueError):
            batch.run(self.path, repeat=0)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "invalid.json"
            path.write_text('{"nodes":[],"edges":[{}]}', encoding="utf-8")
            with self.assertRaises(atlas.AtlasError):
                batch.run(path, repeat=3)


if __name__ == "__main__":
    unittest.main()
