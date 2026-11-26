"""Isolated, deterministic offline fixture for handbook-release inclusion forecasts.

The binary gold labels are used *constructively* to simulate symmetric source
probabilities (0.9 for y=1, 0.1 for y=0; the opposite source reverses them).
This is a demonstration fixture, NOT label-blind training, measured source
skill, external validation, or a prediction about real documentation releases.
The only learned weights are those computed by release_learning.evaluate from
strictly previously delivered labels, and are reset for each condition.
Independent of release_scenarios.json and its 24 constructed cases.

Run from any directory: python -B research/quality_atlas/five_conditions.py
"""

import json
from pathlib import Path
import sys
import unittest

# Import the existing implementation both when run as a script and as a module.
try:
    from . import release_learning
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import release_learning


N = 40
SHORT_DELAY = 1
LONG_DELAY = 8
HIGH = 0.9
LOW = 0.1
# Alternation avoids a prevalence drift between phases; the same y in all runs.
LABELS = tuple((index % 2) for index in range(N))
CONDITIONS = (
    ("stable_short", False, SHORT_DELAY, False),
    ("stable_long", False, LONG_DELAY, False),
    ("switch_short", True, SHORT_DELAY, False),
    ("switch_long", True, LONG_DELAY, False),
    ("identical_signals", False, SHORT_DELAY, True),
)


def cases_for(*, switch=False, delay=SHORT_DELAY, identical=False):
    """Fix labels/strength/ticks; vary only switch, feedback lag or identity.

    Channels 0/1 are complements, channel 2 is neutral. Swapping channels 0/1
    at the midpoint changes which source is reliable without changing signal
    magnitudes. Identical-signal control replaces all channels with the same
    neutral forecast while retaining the stable/short timeline and labels.
    """
    if type(delay) is not int or delay < 1:
        raise ValueError("delay must be a positive integer")
    cases = []
    for index, y in enumerate(LABELS):
        accurate = HIGH if y else LOW
        inaccurate = LOW if y else HIGH
        signals = [accurate, inaccurate, 0.5]
        if switch and index >= N // 2:
            signals[0], signals[1] = signals[1], signals[0]
        if identical:
            signals = [0.5, 0.5, 0.5]
        t = index + 1
        cases.append({"id": index + 1, "t": t, "signals": signals,
                      "label_time": t + delay, "y": y})
    return cases


def run():
    """Each evaluate call starts with fresh cumulative losses and weights."""
    results = {}
    for name, switch, delay, identical in CONDITIONS:
        outcome = release_learning.evaluate(cases_for(
            switch=switch, delay=delay, identical=identical))
        results[name] = {key: outcome[key] for key in ("n", "brier_equal", "brier_adaptive")}
    return results


class DesignTests(unittest.TestCase):
    def test_factorial_pairs_and_label_isolation(self):
        fixtures = {name: cases_for(switch=switch, delay=delay, identical=identical)
                    for name, switch, delay, identical in CONDITIONS}
        self.assertEqual(len(CONDITIONS), 5)
        self.assertEqual(len(fixtures), 5)
        for cases in fixtures.values():
            self.assertEqual(len(cases), N)
            self.assertEqual([case["y"] for case in cases], list(LABELS))
            self.assertEqual([case["t"] for case in cases], list(range(1, N + 1)))
            release_learning.validate(cases)
        for base, changed in (("stable_short", "stable_long"),
                              ("switch_short", "switch_long")):
            self.assertEqual([dict(case, label_time=0) for case in fixtures[base]],
                             [dict(case, label_time=0) for case in fixtures[changed]])
        for base, changed in (("stable_short", "switch_short"),
                              ("stable_long", "switch_long")):
            for index, (before, after) in enumerate(zip(fixtures[base], fixtures[changed])):
                self.assertEqual(dict(before, signals=[]), dict(after, signals=[]))
                expected = before["signals"] if index < N // 2 else [
                    before["signals"][1], before["signals"][0], before["signals"][2]]
                self.assertEqual(after["signals"], expected)
        for before, control in zip(fixtures["stable_short"], fixtures["identical_signals"]):
            self.assertEqual(dict(before, signals=[]), dict(control, signals=[]))
            self.assertEqual(control["signals"], [0.5] * 3)
        self.assertEqual(fixtures["stable_short"][0]["signals"], [LOW, HIGH, 0.5])
        self.assertEqual(fixtures["stable_short"][1]["signals"], [HIGH, LOW, 0.5])

    def test_fresh_weights_causal_delay_and_control(self):
        results = run()
        self.assertEqual(list(results), [condition[0] for condition in CONDITIONS])
        for name, switch, delay, identical in CONDITIONS:
            cases = cases_for(switch=switch, delay=delay, identical=identical)
            forecasts = release_learning.evaluate(cases)["forecasts"]
            self.assertEqual(forecasts[0]["weights"], [1 / 3] * 3)
            # label_time == tick must never enter the current forecast.
            for i in range(min(delay + 1, N)):
                self.assertEqual(forecasts[i]["weights"], [1 / 3] * 3)
            self.assertEqual(results[name]["n"], N)
        self.assertEqual(run(), results)
        self.assertEqual(results["identical_signals"]["brier_equal"], 0.25)
        self.assertAlmostEqual(results["identical_signals"]["brier_adaptive"], 0.25)
        for name in results:
            self.assertAlmostEqual(results[name]["brier_equal"], 0.25)


if __name__ == "__main__":
    if "--test" in sys.argv:
        unittest.main(argv=[sys.argv[0]])
    else:
        if len(sys.argv) != 1:
            raise SystemExit("usage: five_conditions.py [--test]")
        print(json.dumps(run(), ensure_ascii=False, allow_nan=False, separators=(",", ":")))
