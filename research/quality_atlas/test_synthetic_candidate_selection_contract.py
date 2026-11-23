"""Offline contract prototype: synthetic effort + knowledge priors cannot become UCB rewards.

This is an isolated, deterministic reader test, not a production caller or a
mainnet target selector. Run via unittest discovery in research/quality_atlas.
"""

import copy
import math
import unittest

from effort_leontief import AtlasError, solve, validate_cases


class SyntheticCandidateContract(unittest.TestCase):
    """A proposed pure adapter accepts only local candidate IDs and scalar priors."""

    @staticmethod
    def select(payload, candidates, knowledge):
        # Deliberately no ToolArm, reward, execution target, witness or DB input.
        if type(payload) is not dict or set(payload) != {"components", "coefficients"}:
            raise AtlasError("scenario schema mismatch")
        components, coefficients = validate_cases(payload)
        if type(candidates) is not tuple or not candidates or len(set(candidates)) != len(candidates):
            raise AtlasError("candidates must be unique nonempty tuple")
        ids = {item["id"] for item in components}
        if set(candidates) != ids or any(type(name) is not str or not name for name in candidates):
            raise AtlasError("candidates must exactly match scenario components")
        if type(knowledge) is not dict or set(knowledge) != ids:
            raise AtlasError("knowledge prior must cover exactly the same components")
        for name, value in knowledge.items():
            if type(value) not in (int, float) or not (0.0 <= value <= 1.0):
                raise AtlasError("knowledge prior outside [0,1]")
            if not math.isfinite(value):
                raise AtlasError("nonfinite knowledge prior")
        result = solve(components, coefficients)
        if result["scenario_only"] is not True:
            raise AtlasError("not an offline scenario")
        totals = {row["id"]: row["total_hours"] for row in result["rows"]}
        # Knowledge is a bounded assumption, effort is a nonzero-cost divisor;
        # ties use the stable ID, not caller ordering. This never writes UCB state.
        return min(candidates, key=lambda name: (-(knowledge[name] / (1.0 + totals[name])), name))

    @staticmethod
    def fixture():
        components = [
            {"id": name, "direct_hours": hours, "revision_ref": "synthetic@1",
             "source": "https://example.org/local", "observed_at": "2026-11-23"}
            for name, hours in (("a", 1.0), ("b", 2.0))
        ]
        return {"components": components, "coefficients": []}

    def test_knowledge_changes_choice_but_not_any_reward_or_arm(self):
        payload = self.fixture()
        before = copy.deepcopy(payload)
        self.assertEqual(self.select(payload, ("a", "b"), {"a": .2, "b": .9}), "b")
        self.assertEqual(self.select(payload, ("b", "a"), {"a": .9, "b": .2}), "a")
        self.assertEqual(payload, before)

    def test_equal_score_tie_deterministic_and_zero_edge(self):
        payload = self.fixture()
        self.assertEqual(self.select(payload, ("b", "a"), {"a": .5, "b": .75}), "a")
        self.assertEqual(self.select(payload, ("a", "b"), {"a": .5, "b": .75}), "a")

    def test_missing_stale_extraneous_and_nonfinite_fail_closed(self):
        payload = self.fixture()
        for prior in ({"a": .5}, {"a": .5, "b": .5, "c": 1.0},
                      {"a": .5, "b": float("nan")}, {"a": .5, "b": float("inf")},
                      {"a": .5, "b": -0.1}, {"a": .5, "b": True}):
            with self.subTest(prior=prior), self.assertRaises(AtlasError):
                self.select(payload, ("a", "b"), prior)
        with self.assertRaises(AtlasError):
            self.select(payload, ("a", "missing"), {"a": .5, "b": .5})
        with self.assertRaises(AtlasError):
            self.select(payload, ("a", "b"), {"a": .5, "b": .5, "target": .7})

    def test_unstable_coupling_and_unapproved_fields_fail_closed(self):
        payload = self.fixture()
        payload["coefficients"] = [
            {"target": "a", "origin": "a", "effort_per_hours": 1.0,
             "unit": "h/h", "revision_ref": "synthetic@1", "source": "https://example.org/local"}
        ]
        with self.assertRaises(AtlasError):
            self.select(payload, ("a", "b"), {"a": .5, "b": .5})
        payload = self.fixture()
        payload["reward"] = 1.0
        with self.assertRaises(AtlasError):
            self.select(payload, ("a", "b"), {"a": .5, "b": .5})


if __name__ == "__main__":
    unittest.main()
