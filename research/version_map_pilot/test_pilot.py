"""Offline unittest suite: python -m unittest discover -s research/version_map_pilot -p test_pilot.py"""

import json
import unittest
from pathlib import Path

from pilot import evaluate, parse_version

CORPUS = json.loads(Path(__file__).with_name("cases.json").read_text(encoding="utf-8"))


class PilotTests(unittest.TestCase):
    def test_gold_is_explicit_and_unique(self):
        self.assertEqual(len(CORPUS["cases"]), 10)
        self.assertEqual(len({c["id"] for c in CORPUS["cases"]}), 10)
        self.assertTrue(all(type(c["gold_affected"]) is bool for c in CORPUS["cases"]))

    def test_boundary_fix_and_unknown_family(self):
        decisions = {d["case_id"]: d for d in evaluate(CORPUS["cases"], CORPUS["records"], True)["decisions"]}
        self.assertTrue(decisions["docs-lower-bound"]["predicted_affected"])
        self.assertFalse(decisions["docs-fixed-bound"]["predicted_affected"])
        self.assertFalse(decisions["ui-fixed-bound"]["predicted_affected"])
        self.assertFalse(decisions["unknown-family"]["predicted_affected"])
        self.assertEqual(decisions["unknown-family"]["bucket"], "TN")

    def test_metrics_and_work(self):
        blind = evaluate(CORPUS["cases"], CORPUS["records"], False)
        aware = evaluate(CORPUS["cases"], CORPUS["records"], True)
        self.assertEqual(blind["counts"], dict(TP=4, FP=5, FN=0, TN=1))
        self.assertEqual(aware["counts"], dict(TP=4, FP=0, FN=0, TN=6))
        self.assertEqual(blind["precision"], 4 / 9)
        self.assertEqual(aware["precision"], 1.0)
        self.assertEqual(blind["recall"], aware["recall"])
        self.assertEqual((blind["metadata_rows_inspected"], aware["metadata_rows_inspected"]), (15, 18))

    def test_numeric_order_and_invalid_versions(self):
        self.assertLess(parse_version("2.9"), parse_version("2.10"))
        for value in ("", "2..1", "2.x", "2.-1", " 2.1", "2.1 "):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_version(value)


if __name__ == "__main__":
    unittest.main()
