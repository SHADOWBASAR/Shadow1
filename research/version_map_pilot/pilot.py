"""Deterministic, synthetic-only version-map demonstration (standard library)."""

from __future__ import annotations

import json
from pathlib import Path

DATA = Path(__file__).with_name("cases.json")


def parse_version(value: str) -> tuple[int, ...]:
    """Only dotted unsigned integer components; never guess version order."""
    if not isinstance(value, str) or not value or any(
        not piece.isascii() or not piece.isdecimal() for piece in value.split(".")
    ):
        raise ValueError(f"invalid synthetic version: {value!r}")
    return tuple(int(piece) for piece in value.split("."))


def evaluate(cases: list[dict], records: list[dict], aware: bool) -> dict:
    counts = dict(TP=0, FP=0, FN=0, TN=0)
    comparisons = 0
    decisions = []
    for case in cases:
        prediction = False
        version = parse_version(case["version"]) if aware else None
        for record in records:
            comparisons += 1  # one metadata row inspected, including misses
            if record["family"] != case["family"]:
                continue
            if not aware or (
                parse_version(record["first_affected"]) <= version
                and version < parse_version(record["first_fixed"])
            ):
                prediction = True
                break
        gold = case["gold_affected"]
        if type(gold) is not bool:
            raise ValueError("gold_affected must be an explicit boolean")
        bucket = "TP" if prediction and gold else "FP" if prediction else "FN" if gold else "TN"
        counts[bucket] += 1
        decisions.append({"case_id": case["id"], "gold_affected": gold, "predicted_affected": prediction, "bucket": bucket})
    tp, fp, fn = counts["TP"], counts["FP"], counts["FN"]
    return {
        "counts": counts,
        "precision": tp / (tp + fp) if tp + fp else 0.0,
        "recall": tp / (tp + fn) if tp + fn else 0.0,
        "metadata_rows_inspected": comparisons,
        "decisions": decisions,
    }


def main() -> None:
    corpus = json.loads(DATA.read_text(encoding="utf-8"))
    print(json.dumps({
        "dataset": "synthetic-ui-docs-v1",
        "interval_semantics": "first_affected <= version < first_fixed",
        "case_count": len(corpus["cases"]),
        "versionsblind": evaluate(corpus["cases"], corpus["records"], aware=False),
        "versionsbewusst": evaluate(corpus["cases"], corpus["records"], aware=True),
    }, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
