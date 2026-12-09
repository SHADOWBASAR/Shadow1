"""Offline source-coverage projection; harmless UI documentation fixtures only."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from evidence_cube import project  # noqa: E402
from atlas import AtlasError  # noqa: E402


def node(identifier, kind):
    return {"id": identifier, "kind": kind, "label": f"UI docs {identifier}"}


def edge(change, relation, target, when, source="https://example.org/ui/one"):
    return {"src": change, "rel": relation, "dst": target, "source": source, "known_at": when}


class EvidenceCubeTests(unittest.TestCase):
    def setUp(self):
        self.data = {
            "nodes": [node("c2", "change"), node("c1", "change"),
                      node("shared", "issue"), node("local", "issue"),
                      node("ui", "component"), node("r", "release"), node("isolated", "change")],
            "edges": [
                edge("c1", "addresses", "shared", "2026-01-01"),
                edge("c1", "addresses", "shared", "2026-01-01"),
                edge("c2", "addresses", "shared", "2026-01-01"),
                edge("c1", "addresses", "local", "2026-01-02", "https://example.org/ui/two"),
                edge("c1", "touches", "ui", "2026-01-02"),
                edge("c2", "touches", "ui", "2026-01-02"),
                edge("c2", "shipped_in", "r", "2026-01-03"),
            ],
        }

    def test_distinct_local_targets_urls_and_no_shared_target_inference(self):
        result = project(self.data)
        self.assertEqual([row["change_id"] for row in result["changes"]], ["c1", "c2", "isolated"])
        first, second, isolated = result["changes"]
        self.assertEqual(first["counts"], {"problems": 2, "components": 1, "releases": 0, "source_urls": 2})
        self.assertEqual(first["source_urls"], ["https://example.org/ui/one", "https://example.org/ui/two"])
        self.assertEqual(second["counts"], {"problems": 1, "components": 1, "releases": 1, "source_urls": 1})
        self.assertEqual(isolated["counts"], dict.fromkeys(first["counts"], 0))
        self.assertEqual(isolated["source_urls"], [])

    def test_as_of_uses_atlas_visibility_and_inclusive_cutoff(self):
        early = project(self.data, "2026-01-01")
        self.assertEqual([row["change_id"] for row in early["changes"]], ["c1", "c2"])
        self.assertEqual(early["changes"][0]["counts"],
                         {"problems": 1, "components": 0, "releases": 0, "source_urls": 1})
        boundary = project(self.data, "2026-01-02")
        self.assertEqual(boundary["changes"][1]["counts"]["releases"], 0)
        self.assertEqual(project(self.data, "2025-12-31"), {"as_of": "2025-12-31", "changes": []})

    def test_deterministic_for_reordered_input_and_no_rank_fields(self):
        before = project(self.data)
        reversed_data = {"nodes": self.data["nodes"][::-1], "edges": self.data["edges"][::-1]}
        self.assertEqual(json.dumps(before), json.dumps(project(reversed_data)))
        self.assertNotIn("score", json.dumps(before))
        self.assertNotIn("priority", json.dumps(before))

    def test_validation_is_delegated_to_atlas(self):
        bad = {"nodes": self.data["nodes"], "edges": self.data["edges"] +
               [edge("c1", "shipped_in", "ui", "2026-01-01")]}
        with self.assertRaises(AtlasError):
            project(bad, "2025-12-31")
        with self.assertRaises(AtlasError):
            project(self.data, "2026-02-30")

    def test_cli_determinism_and_failure_without_partial_output(self):
        script = HERE / "evidence_cube.py"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ui.json"
            path.write_text(json.dumps(self.data), encoding="utf-8")
            cmd = [sys.executable, "-B", str(script), str(path)]
            one = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            two = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            self.assertEqual(one.returncode, 0, one.stderr)
            self.assertEqual(one.stdout, two.stdout)
            self.assertEqual(json.loads(one.stdout), project(self.data))
            invalid = subprocess.run(cmd + ["--as-of", "2026-02-30"],
                                     capture_output=True, text=True, timeout=10)
            self.assertEqual(invalid.returncode, 2)
            self.assertEqual(invalid.stdout, "")
            self.assertIn("evidence_cube:", invalid.stderr)

    def test_public_cases_integration(self):
        data = json.loads((HERE / "public_cases.json").read_text(encoding="utf-8"))
        result = project(data, "2026-11-23")
        self.assertEqual(len(result["changes"]), 4)
        for row in result["changes"]:
            self.assertEqual(row["counts"],
                             {"problems": 1, "components": 1, "releases": 0, "source_urls": 1})
            self.assertEqual(len(row["source_urls"]), 1)
        self.assertEqual(project(data, "2026-11-22")["changes"], [])


if __name__ == "__main__":
    unittest.main()
