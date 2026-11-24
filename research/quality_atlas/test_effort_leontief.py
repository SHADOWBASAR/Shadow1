"""Synthetic, label-blind checks for the Leontief effort scenario."""

import math
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from effort_leontief import AtlasError, solve, validate_cases


def reference():
    # Handbook 4h direct; example 1h direct; 0.5 example-hours per handbook-hour;
    # 0.25 translation-hours per example-hour. Translation has no direct effort.
    components = [
        {"id": "handbook", "direct_hours": 4.0, "revision_ref": "book@a1",
         "source": "https://example.org/h", "observed_at": "2026-11-23"},
        {"id": "example", "direct_hours": 1.0, "revision_ref": "book@a1",
         "source": "https://example.org/e", "observed_at": "2026-11-23"},
        {"id": "translation", "direct_hours": 0.0, "revision_ref": "book@a1",
         "source": "https://example.org/t", "observed_at": "2026-11-23"},
    ]
    coefficients = [
        {"target": "example", "origin": "handbook", "effort_per_hours": 0.5,
         "unit": "h/h", "revision_ref": "book@a1", "source": "https://example.org/c1"},
        {"target": "translation", "origin": "example", "effort_per_hours": 0.25,
         "unit": "h/h", "revision_ref": "book@a1", "source": "https://example.org/c2"},
    ]
    return components, coefficients


class EffortLeontiefTests(unittest.TestCase):
    def test_dated_scenario_across_fresh_processes(self):
        folder = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'scenario.json'
            path.write_bytes((folder / 'effort_scenarios.json').read_bytes())
            def run(day):
                return subprocess.run([sys.executable, '-B', str(folder / 'effort_leontief.py'),
                                       str(path), '--as-of', day], capture_output=True, text=True, check=False)
            def translation(day):
                proc = run(day)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                data = json.loads(proc.stdout)
                self.assertEqual(data['as_of'], day)
                return next(r for r in data['rows'] if r['id'] == 'translation')
            early = translation('2026-11-23')
            late = translation('2026-11-24')
            self.assertEqual(early['total_hours'], 0)
            self.assertEqual((late['first_order_hours'], late['second_order_hours'], late['total_hours']), (.25, .5, .75))
            self.assertEqual(translation('2026-11-23'), early)
            bad = json.loads(path.read_text()); del bad['coefficients'][1]['observed_at']
            path.write_text(json.dumps(bad)); self.assertEqual(run('2026-11-23').returncode, 2)

    def test_reference_case_total_and_orders(self):
        components, coefficients = reference()
        result = solve(components, coefficients)
        rows = {row["id"]: row for row in result["rows"]}
        self.assertAlmostEqual(rows["handbook"]["total_hours"], 4.0)
        self.assertAlmostEqual(rows["example"]["indirect_hours"], 2.0)
        self.assertAlmostEqual(rows["example"]["total_hours"], 3.0)
        self.assertAlmostEqual(rows["translation"]["total_hours"], 0.75)
        # 0.25 h from direct example effort, 0.5 h through the handbook.
        self.assertAlmostEqual(rows["translation"]["first_order_hours"], 0.25)
        self.assertAlmostEqual(rows["translation"]["second_order_hours"], 0.5)
        self.assertTrue(result["scenario_only"])
        self.assertLess(result["residual_max"], 1e-9)

    def test_isolated_component_has_no_manufactured_effort(self):
        components = [{"id": "solo", "direct_hours": 2.0, "revision_ref": "solo@1",
                       "source": "https://example.org/s", "observed_at": "2026-11-23"}]
        result = solve(components, [])
        self.assertAlmostEqual(result["rows"][0]["indirect_hours"], 0.0)
        self.assertAlmostEqual(result["rows"][0]["total_hours"], 2.0)

    def test_unstable_and_invalid_inputs_fail_closed(self):
        components = [
            {"id": "a", "direct_hours": 1.0, "revision_ref": "a@1", "source": "https://example.org/a", "observed_at": "2026-11-23"},
            {"id": "b", "direct_hours": 1.0, "revision_ref": "b@1", "source": "https://example.org/b", "observed_at": "2026-11-23"},
        ]
        unstable = [{"target": "a", "origin": "b", "effort_per_hours": 1.0, "unit": "h/h", "revision_ref": "a@1", "source": "https://example.org/c"},
                    {"target": "b", "origin": "a", "effort_per_hours": 1.0, "unit": "h/h", "revision_ref": "a@1", "source": "https://example.org/c"}]
        with self.assertRaises(AtlasError):
            solve(components, unstable)
        with self.assertRaises(AtlasError):
            validate_cases({"components": [{"id": "a", "direct_hours": -1.0, "revision_ref": "a@1",
                                            "source": "https://x", "observed_at": "2026-11-23"}],
                            "coefficients": []})
        with self.assertRaises(AtlasError):
            validate_cases({"components": [{"id": "a", "direct_hours": 1.0, "revision_ref": "a@1",
                                            "source": "https://x", "observed_at": "2026-11-23"}],
                            "coefficients": [{"target": "a", "origin": "a", "effort_per_hours": 0.1,
                                              "unit": "hours", "revision_ref": "a@1",
                                              "source": "https://example.org/c"}]})
        with self.assertRaises(AtlasError):
            solve(components, [{"target": "a", "origin": "missing", "effort_per_hours": 0.1,
                                "unit": "h/h", "revision_ref": "a@1", "source": "https://example.org/c"}])

    def test_deterministic(self):
        components, coefficients = reference()
        first = solve(components, coefficients)
        second = solve(components, coefficients)
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main()