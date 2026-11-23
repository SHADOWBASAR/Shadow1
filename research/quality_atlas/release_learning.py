"""Offline, prequential learning for a harmless handbook-release inclusion forecast.

Each case provides three fixed, human-interpretable probability channels in order:
(1) editorial readiness, (2) documentation integration, (3) release timing.
The caller, not this experiment, supplies these probabilities and delayed labels.
No signal is fitted or inferred from the labels. At forecast tick t, only labels
with label_time < t are available; simultaneous forecasts share the same history.
For each channel Hedge uses cumulative squared loss with learning rate 1.
An empty input has n=0, forecasts=[], and null Brier scores.
"""

import argparse
import json
import math
from pathlib import Path


CHANNELS = ("editorial readiness", "documentation integration", "release timing")


class InputError(ValueError):
    """The local case file does not satisfy the offline experiment contract."""


def _tick(value):
    return type(value) is int


def _probability(value):
    return type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 1


def validate(cases):
    """Validate the entire corpus before computing any prediction or score."""
    if not isinstance(cases, list):
        raise InputError("input must be a JSON array of cases")
    ids = set()
    for index, case in enumerate(cases):
        prefix = f"case {index}"
        if not isinstance(case, dict) or set(case) != {"id", "t", "signals", "label_time", "y"}:
            raise InputError(f"{prefix}: expected exactly id,t,signals,label_time,y")
        identifier = case["id"]
        if type(identifier) not in (str, int) or isinstance(identifier, str) and not identifier:
            raise InputError(f"{prefix}: id must be a nonempty string or integer")
        # JSON boolean values are not integer identifiers; distinguish strings from integers.
        id_key = (type(identifier), identifier)
        if id_key in ids:
            raise InputError(f"{prefix}: duplicate id")
        ids.add(id_key)
        t, label_time = case["t"], case["label_time"]
        if not _tick(t) or not _tick(label_time) or label_time <= t:
            raise InputError(f"{prefix}: t and label_time must be integer ticks with label_time > t")
        signals = case["signals"]
        if not isinstance(signals, list) or len(signals) != len(CHANNELS) or not all(map(_probability, signals)):
            raise InputError(f"{prefix}: signals must contain three finite probabilities in [0,1]")
        if type(case["y"]) is not int or case["y"] not in (0, 1):
            raise InputError(f"{prefix}: y must be 0 or 1")


def evaluate(cases):
    """Chronological forecasts; label delivery is strictly earlier than the tick."""
    validate(cases)
    # Preserve input order in output; sorting by tick only controls when knowledge arrives.
    ordered = sorted(enumerate(cases), key=lambda item: item[1]["t"])
    labels = sorted(cases, key=lambda case: case["label_time"])
    losses = [0.0] * len(CHANNELS)
    next_label = 0
    forecasts = [None] * len(cases)
    equal_errors = []
    adaptive_errors = []
    for index, case in ordered:
        tick = case["t"]
        while next_label < len(labels) and labels[next_label]["label_time"] < tick:
            known = labels[next_label]
            for channel, probability in enumerate(known["signals"]):
                losses[channel] += (probability - known["y"]) ** 2
            next_label += 1
        # Subtract the minimum exponent to avoid underflow even for long histories.
        minimum = min(losses)
        scores = [math.exp(-(loss - minimum)) for loss in losses]
        denominator = sum(scores)
        weights = [score / denominator for score in scores]
        equal = sum(case["signals"]) / len(CHANNELS)
        adaptive = sum(weight * probability for weight, probability in zip(weights, case["signals"]))
        forecasts[index] = {"id": case["id"], "t": tick, "equal": equal,
                            "adaptive": adaptive, "weights": weights}
        equal_errors.append((equal - case["y"]) ** 2)
        adaptive_errors.append((adaptive - case["y"]) ** 2)
    n = len(cases)
    return {"brier_equal": math.fsum(equal_errors) / n if n else None,
            "brier_adaptive": math.fsum(adaptive_errors) / n if n else None,
            "n": n, "forecasts": forecasts}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", metavar="INPUT", type=Path)
    args = parser.parse_args(argv)
    try:
        with args.input.open(encoding="utf-8") as stream:
            # Reject duplicate JSON keys instead of silently accepting the last one.
            def unique_pairs(pairs):
                result = {}
                for key, value in pairs:
                    if key in result:
                        raise InputError(f"duplicate JSON key: {key}")
                    result[key] = value
                return result

            cases = json.load(stream, object_pairs_hook=unique_pairs,
                              parse_constant=lambda value: (_ for _ in ()).throw(
                                  InputError(f"non-finite JSON constant: {value}")))
        result = evaluate(cases)
    except (OSError, UnicodeError, ValueError) as exc:
        parser.exit(2, f"release_learning: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
