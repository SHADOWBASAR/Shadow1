"""Offline evaluation of supplied probabilistic forecasts; never generates forecasts."""
from __future__ import annotations

from datetime import datetime
import json
import math
from pathlib import Path
from typing import Any


def _time(value: Any, field: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an ISO-8601 timestamp")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"invalid timestamp: {field}") from exc
    if result.tzinfo is None or result.utcoffset() is None:
        raise ValueError(f"{field} must include timezone")
    return result


def _loss(rows: list[dict[str, Any]], pfn) -> tuple[float, float, list[dict[str, Any]]]:
    eps = 1e-15
    bs, ll, bins = 0.0, 0.0, [{"count": 0, "p_sum": 0.0, "y_sum": 0} for _ in range(10)]
    for r in rows:
        p = min(1 - eps, max(eps, pfn(r["probability"])))
        y = r["label"]
        bs += (p - y) ** 2
        ll -= y * math.log(p) + (1 - y) * math.log1p(-p)
        b = min(9, int(p * 10))
        bins[b]["count"] += 1
        bins[b]["p_sum"] += p
        bins[b]["y_sum"] += y
    n = len(rows)
    ece = sum(x["count"] * abs(x["p_sum"] / x["count"] - x["y_sum"] / x["count"])
              for x in bins if x["count"]) / n
    return bs / n, ll / n, [{"bin": i, "count": x["count"], "mean_probability": x["p_sum"] / x["count"] if x["count"] else None,
                            "prevalence": x["y_sum"] / x["count"] if x["count"] else None} for i, x in enumerate(bins)] + [{"ece": ece}]


def evaluate_records(records: Any, dataset_as_of: str) -> dict[str, Any]:
    as_of = _time(dataset_as_of, "dataset_as_of")
    if not isinstance(records, list):
        raise ValueError("records must be a JSON array")
    ids: set[str] = set()
    parsed = []
    for raw in records:
        if not isinstance(raw, dict) or set(raw) != {"id", "probability", "label", "feature_as_of", "forecast_at", "label_end", "label_available_at"}:
            raise ValueError("record has unsupported or missing fields")
        rid, p, y = raw["id"], raw["probability"], raw["label"]
        if not isinstance(rid, str) or not rid or rid in ids:
            raise ValueError("record IDs must be unique nonempty strings")
        ids.add(rid)
        if isinstance(p, bool) or not isinstance(p, (float, int)) or not math.isfinite(p) or not 0 <= p <= 1:
            raise ValueError("probability must be finite and in [0,1]")
        if type(y) is not int or y not in (0, 1):
            raise ValueError("label must be integer 0 or 1")
        ts = {k: _time(raw[k], k) for k in ("feature_as_of", "forecast_at", "label_end", "label_available_at")}
        if not ts["feature_as_of"] <= ts["forecast_at"] < ts["label_end"] <= ts["label_available_at"]:
            raise ValueError("timestamps violate feature/forecast/label chronology")
        if ts["label_available_at"] <= as_of:
            parsed.append({**raw, **ts})
    parsed.sort(key=lambda r: (r["forecast_at"], r["id"]))
    if len(parsed) < 3:
        raise ValueError("need at least three mature labeled records")
    # Chronological thirds; purge outcomes that were not yet known at the next split boundary.
    a, b = len(parsed) // 3, (2 * len(parsed)) // 3
    train0, cal0, test0 = parsed[:a], parsed[a:b], parsed[b:]
    if not train0 or not cal0 or not test0:
        raise ValueError("empty chronological split")
    cal_start, test_start = cal0[0]["forecast_at"], test0[0]["forecast_at"]
    train = [r for r in train0 if r["label_available_at"] <= cal_start]
    cal = [r for r in cal0 if r["label_available_at"] <= test_start]
    test = test0
    if not train or not cal or not test:
        raise ValueError("temporal purging produced an empty split")
    prevalence = sum(r["label"] for r in train) / len(train)
    scores = {}
    for name, split in (("train", train), ("calibration", cal), ("test", test)):
        baseline = _loss(split, lambda _: prevalence)
        supplied = _loss(split, lambda p: p)
        scores[name] = {"n": len(split), "prevalence": sum(r["label"] for r in split) / len(split),
                        "base_rate_baseline": {"brier": baseline[0], "log_loss": baseline[1]},
                        "supplied_forecasts": {"brier": supplied[0], "log_loss": supplied[1], "bins": supplied[2][:-1], "ece": supplied[2][-1]["ece"]}}
    return {"status": "evaluated_uncalibrated", "forecast_generation": "none",
            "temperature_scaling": "not_implemented", "dataset_as_of": as_of.isoformat(),
            "small_sample_warning": len(test) < 30, "train_base_rate": prevalence, "splits": scores}


def evaluate_file(path: str | Path) -> dict[str, Any]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or set(data) != {"dataset_as_of", "records"}:
        raise ValueError("dataset must contain exactly dataset_as_of and records")
    return evaluate_records(data["records"], data["dataset_as_of"])
