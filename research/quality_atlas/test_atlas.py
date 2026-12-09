"""Black-box acceptance tests for the offline, manually curated quality atlas CLI.

Fixtures describe harmless documentation/UI corrections, not product or release claims.
Run with: python -m unittest discover -s research/quality_atlas -p test_atlas.py
"""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ATLAS = Path(__file__).with_name("atlas.py")


def node(identifier, kind):
    return {"id": identifier, "kind": kind, "label": f"UI docs: {identifier}"}


def edge(src, rel, dst, when, source="https://example.org/docs/ui-changelog"):
    return {"src": src, "rel": rel, "dst": dst, "known_at": when, "source": source}


class AtlasCLIAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.fixture = {
            "nodes": [
                node("issue-menu", "issue"),
                node("change-menu", "change"),
                node("component-menu", "component"),
                node("change-help", "change"),
                node("issue-help", "issue"),
                node("release-ui", "release"),
                node("change-unshipped", "change"),
                node("issue-unshipped", "issue"),
                node("change-future", "change"),
                node("issue-future", "issue"),
                node("node-unobserved", "component"),
            ],
            "edges": [
                edge("change-menu", "addresses", "issue-menu", "2026-01-01"),
                edge("change-menu", "touches", "component-menu", "2026-01-02"),
                edge("change-help", "touches", "component-menu", "2026-01-03"),
                edge("change-help", "addresses", "issue-help", "2026-01-04"),
                edge("change-help", "shipped_in", "release-ui", "2026-01-05"),
                edge("change-unshipped", "addresses", "issue-unshipped", "2026-01-02"),
                edge("change-future", "addresses", "issue-future", "2027-01-01"),
            ],
        }

    def invoke(self, data=None, *args):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "curated-ui-docs.json"
            path.write_text(json.dumps(self.fixture if data is None else data), encoding="utf-8")
            return subprocess.run(
                [sys.executable, str(ATLAS), str(path), *args],
                text=True,
                capture_output=True,
                timeout=10,
                check=False,
            )

    def accepted(self, data=None, *args):
        completed = self.invoke(data, *args)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stderr, "")
        result = json.loads(completed.stdout)
        self.assertEqual(set(result), {"nodes", "edges"})
        self.assertTrue(all(set(n) == {"id", "kind", "label"} for n in result["nodes"]))
        self.assertTrue(all(set(e) == {"src", "rel", "dst", "source", "known_at"} for e in result["edges"]))
        return result

    def rejected(self, data, *args):
        completed = self.invoke(data, *args)
        self.assertNotEqual(completed.returncode, 0, completed.stdout)
        self.assertEqual(completed.stdout, "", "invalid inputs must not emit a partial atlas")
        self.assertTrue(completed.stderr.strip(), "invalid input must be diagnosed")

    def test_multihop_component_connects_changes_and_issues(self):
        result = self.accepted(None, "--about", "issue-menu")
        self.assertEqual(
            {n["id"] for n in result["nodes"]},
            {"issue-menu", "change-menu", "component-menu", "change-help", "issue-help", "release-ui"},
        )
        self.assertEqual(len(result["edges"]), 5)
        self.assertEqual(result["edges"][0].keys(), self.fixture["edges"][0].keys())

    def test_shipment_requires_explicit_edge_not_shared_component_or_address(self):
        result = self.accepted(None, "--about", "issue-unshipped")
        self.assertEqual({n["id"] for n in result["nodes"]}, {"issue-unshipped", "change-unshipped"})
        self.assertEqual({e["rel"] for e in result["edges"]}, {"addresses"})
        # A connected component may contain a release, but only the explicitly
        # linked change has a shipped_in assertion; never infer it for its peer.
        component = self.accepted(None, "--about", "component-menu")
        self.assertEqual(
            {(e["src"], e["rel"], e["dst"]) for e in component["edges"] if e["rel"] == "shipped_in"},
            {("change-help", "shipped_in", "release-ui")},
        )

    def test_cutoff_filters_edges_before_multihop_traversal_and_is_inclusive(self):
        early = self.accepted(None, "--about", "issue-menu", "--as-of", "2026-01-02")
        self.assertEqual({n["id"] for n in early["nodes"]}, {"issue-menu", "change-menu", "component-menu"})
        self.assertEqual({e["known_at"] for e in early["edges"]}, {"2026-01-01", "2026-01-02"})
        boundary = self.accepted(None, "--about", "issue-menu", "--as-of", "2026-01-03")
        self.assertIn("change-help", {n["id"] for n in boundary["nodes"]})
        self.assertNotIn("issue-help", {n["id"] for n in boundary["nodes"]})
        self.assertNotIn("release-ui", {n["id"] for n in boundary["nodes"]})

    def test_cutoff_hides_future_and_unobserved_isolated_nodes_globally(self):
        result = self.accepted(None, "--as-of", "2026-01-02")
        self.assertEqual(
            {n["id"] for n in result["nodes"]},
            {"issue-menu", "change-menu", "component-menu", "change-unshipped", "issue-unshipped"},
        )
        self.assertEqual(len(result["edges"]), 3)
        absent = self.accepted(None, "--about", "change-future", "--as-of", "2026-01-02")
        self.assertEqual(absent, {"nodes": [], "edges": []})

    def test_without_cutoff_preserves_unobserved_nodes(self):
        result = self.accepted()
        self.assertIn("node-unobserved", {n["id"] for n in result["nodes"]})

    def test_duplicate_id_rejected(self):
        self.fixture["nodes"].append(node("issue-menu", "component"))
        self.rejected(self.fixture)

    def test_dangling_reference_and_wrong_endpoint_types_rejected(self):
        for bad in (
            edge("missing", "addresses", "issue-menu", "2026-01-01"),
            edge("change-menu", "touches", "missing", "2026-01-01"),
            edge("issue-menu", "addresses", "change-menu", "2026-01-01"),
            edge("change-menu", "shipped_in", "component-menu", "2026-01-01"),
            edge("change-menu", "touches", "release-ui", "2026-01-01"),
            edge("change-menu", "unknown_rel", "issue-menu", "2026-01-01"),
        ):
            with self.subTest(edge=bad):
                self.rejected({"nodes": self.fixture["nodes"], "edges": [bad]})

    def test_invalid_provenance_date_even_if_after_cutoff_rejected(self):
        for bad in ("2026-02-30", "2026-13-01", "2026-1-02", "yesterday", None):
            with self.subTest(date=bad):
                self.rejected(
                    {"nodes": self.fixture["nodes"], "edges": [edge("change-menu", "addresses", "issue-menu", bad)]},
                    "--as-of", "2025-01-01",
                )
        self.rejected(self.fixture, "--as-of", "2026-02-30")

    def test_invalid_source_rejected(self):
        for source in ("", "docs/ui", "http://example.org/docs", "https://", "https://user:pass@example.org/docs", None):
            with self.subTest(source=source):
                self.rejected({"nodes": self.fixture["nodes"], "edges": [
                    edge("change-menu", "addresses", "issue-menu", "2026-01-01", source)
                ]})


if __name__ == "__main__":
    unittest.main()
