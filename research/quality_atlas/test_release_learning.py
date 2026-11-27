"""Black-box CLI contract tests with synthetic documentation examples only."""

import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from research.quality_atlas.release_learning import (
    FixedShareDiscountedHedgeCalibrator,
    InputError,
    _atomic_write_bytes,
)


SCRIPT = Path(__file__).resolve().with_name("release_learning.py")


class ReleaseLearningSnapshotTests(unittest.TestCase):
    def test_failed_publish_preserves_previous_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "documentation_snapshot"
            _atomic_write_bytes(target, b"reference generation 1")

            with patch(
                "research.quality_atlas.release_learning.os.replace",
                side_effect=OSError("simulated interruption"),
            ):
                with self.assertRaisesRegex(OSError, "simulated interruption"):
                    _atomic_write_bytes(target, b"reference generation 2")

            self.assertEqual(target.read_bytes(), b"reference generation 1")
            self.assertEqual(list(target.parent.iterdir()), [target])


class ReleaseLearningWeightFloorTests(unittest.TestCase):
    def test_floor_survives_concentrated_documentation_forecasts(self):
        calibrator = FixedShareDiscountedHedgeCalibrator(
            alpha_share=0.0, gamma=1.0, w_min=0.05, eta=100.0
        )
        weights = calibrator.update([1.0, 0.0, 0.0], 1, label_time=1, tick=2)

        self.assertAlmostEqual(math.fsum(weights), 1.0)
        self.assertGreaterEqual(min(weights), 0.05)
        self.assertAlmostEqual(max(weights), 0.9)

    def test_invalid_floor_above_uniform_rejected(self):
        with self.assertRaises(InputError):
            FixedShareDiscountedHedgeCalibrator(w_min=0.34)


def event(identifier, t, signals, label_time, y):
    return {"id": identifier, "t": t, "signals": signals,
            "label_time": label_time, "y": y}


class ReleaseLearningCliTests(unittest.TestCase):
    def run_cli(self, events):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "synthetic_ui_docs.json"
            source.write_text(json.dumps(events), encoding="utf-8")
            return subprocess.run([sys.executable, "-B", str(SCRIPT), str(source)],
                                  capture_output=True, text=True, timeout=10)

    def result(self, events):
        completed = self.run_cli(events)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        output = json.loads(completed.stdout)
        self.assertEqual(set(output), {"brier_equal", "brier_adaptive", "n", "forecasts"})
        self.assertEqual(output["n"], len(events))
        self.assertEqual(len(output["forecasts"]), len(events))
        for row in output["forecasts"]:
            self.assertEqual(set(row), {"id", "t", "equal", "adaptive", "weights"})
            self.assertEqual(len(row["weights"]), 3)
            self.assertAlmostEqual(sum(row["weights"]), 1.0)
            for weight in row["weights"]:
                self.assertGreaterEqual(weight, 0.0)
        return output

    @staticmethod
    def by_id(output):
        return {row["id"]: row for row in output["forecasts"]}

    def test_initial_weights_and_equal_forecast(self):
        output = self.result([event("ui-docs-first", 1, [0.2, 0.5, 0.8], 3, 1)])
        row = output["forecasts"][0]
        self.assertEqual((row["id"], row["t"]), ("ui-docs-first", 1))
        for weight in row["weights"]:
            self.assertAlmostEqual(weight, 1 / 3)
        self.assertAlmostEqual(row["equal"], 0.5)
        self.assertAlmostEqual(row["adaptive"], 0.5)

    def test_labels_at_or_after_forecast_time_cannot_leak(self):
        target = event("ui-docs-target", 5, [0.1, 0.4, 0.9], 9, 0)
        baseline = self.by_id(self.result([target]))["ui-docs-target"]
        for label_time in (5, 8):
            earlier = event("ui-docs-unripe", 1, [1.0, 0.0, 0.0], label_time, 1)
            prediction = self.by_id(self.result([earlier, target]))["ui-docs-target"]
            for field in ("equal", "adaptive", "weights"):
                self.assertEqual(prediction[field], baseline[field], field)

    def test_mature_label_can_change_later_weights(self):
        trained = event("ui-docs-trained", 1, [1.0, 0.0, 0.0], 2, 1)
        target = event("ui-docs-later", 4, [1.0, 0.0, 0.0], 6, 1)
        before = self.by_id(self.result([target]))["ui-docs-later"]
        after = self.by_id(self.result([trained, target]))["ui-docs-later"]
        self.assertNotEqual(after["weights"], before["weights"])
        self.assertGreater(after["weights"][0], after["weights"][1])
        self.assertGreater(after["adaptive"], before["adaptive"])

    def test_simultaneous_events_order_is_immaterial(self):
        first = event("ui-docs-a", 2, [1.0, 0.0, 0.0], 4, 1)
        second = event("ui-docs-b", 2, [0.0, 1.0, 0.0], 4, 0)
        later = event("ui-docs-c", 5, [0.3, 0.6, 0.9], 8, 1)
        forward = self.result([first, second, later])
        reverse = self.result([second, first, later])
        self.assertEqual(self.by_id(forward), self.by_id(reverse))
        self.assertEqual(forward["brier_equal"], reverse["brier_equal"])
        self.assertEqual(forward["brier_adaptive"], reverse["brier_adaptive"])

    def test_brier_is_mean_squared_error_of_emitted_forecasts(self):
        events = [event("ui-docs-yes", 1, [0.0, 0.5, 1.0], 3, 1),
                  event("ui-docs-no", 2, [0.0, 0.0, 1.0], 4, 0)]
        output = self.result(events)
        rows = self.by_id(output)
        for key in ("equal", "adaptive"):
            expected = sum((rows[item["id"]][key] - item["y"]) ** 2
                           for item in events) / len(events)
            self.assertAlmostEqual(output["brier_" + key], expected)
        self.assertAlmostEqual(output["brier_equal"], (0.25 + 1 / 9) / 2)

    def test_input_requires_strictly_later_labels(self):
        for label_time in (0, 1):
            with self.subTest(label_time=label_time):
                completed = self.run_cli([event("ui-docs-invalid-time", 1,
                                                [0.2, 0.5, 0.8], label_time, 1)])
                self.assertNotEqual(completed.returncode, 0)
                self.assertEqual(completed.stdout, "")

    def test_out_of_range_or_nonfinite_probabilities_are_rejected(self):
        for invalid in (-0.01, 1.01, "0.5", None, float("nan"), float("inf")):
            with self.subTest(invalid=invalid):
                completed = self.run_cli([event("ui-docs-invalid", 1,
                                                [invalid, 0.5, 0.5], 2, 1)])
                self.assertNotEqual(completed.returncode, 0)
                self.assertEqual(completed.stdout, "")


if __name__ == "__main__":
    unittest.main()
