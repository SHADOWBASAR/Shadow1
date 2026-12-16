from datetime import datetime, timedelta, timezone

import pytest

from scripts.ops.evaluate_overwatch_forecasts import evaluate_records


def rows(labels):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    out = []
    for i, y in enumerate(labels):
        t = start + timedelta(days=i)
        out.append({"id": str(i), "probability": 0.9 if y else 0.1, "label": y,
                    "feature_as_of": (t - timedelta(hours=1)).isoformat(), "forecast_at": t.isoformat(),
                    "label_end": (t + timedelta(hours=1)).isoformat(),
                    "label_available_at": (t + timedelta(hours=2)).isoformat()})
    return out


def test_evaluates_only_mature_labels_and_reports_metrics():
    data = rows([0, 1, 0, 1, 0, 1, 0, 1, 0])
    report = evaluate_records(data, "2026-02-01T00:00:00Z")
    assert report["forecast_generation"] == "none"
    assert report["splits"]["test"]["supplied_forecasts"]["brier"] < report["splits"]["test"]["base_rate_baseline"]["brier"]
    assert report["splits"]["test"]["supplied_forecasts"]["ece"] >= 0


@pytest.mark.parametrize("change", [
    lambda r: r[1].update(id=r[0]["id"]),
    lambda r: r[1].update(probability=float("nan")),
    lambda r: r[1].update(probability=1.1),
    lambda r: r[1].update(feature_as_of="2027-01-01T00:00:00Z"),
])
def test_rejects_malformed_or_temporally_invalid_rows(change):
    data = rows([0, 1, 0, 1, 0, 1, 0, 1, 0])
    change(data)
    with pytest.raises(ValueError):
        evaluate_records(data, "2026-02-01T00:00:00Z")


def test_excludes_labels_unavailable_at_dataset_as_of():
    data = rows([0, 1, 0, 1, 0, 1, 0, 1, 0])
    data[-1]["label_available_at"] = "2027-01-01T00:00:00Z"
    report = evaluate_records(data, "2026-02-01T00:00:00Z")
    assert sum(v["n"] for v in report["splits"].values()) == 8


def test_wrong_forecasts_score_worse_than_perfect():
    data = rows([0, 1, 0, 1, 0, 1, 0, 1, 0])
    good = evaluate_records(data, "2026-02-01T00:00:00Z")
    for r in data:
        r["probability"] = 0.9 if r["label"] == 0 else 0.1
    bad = evaluate_records(data, "2026-02-01T00:00:00Z")
    assert good["splits"]["test"]["supplied_forecasts"]["brier"] < bad["splits"]["test"]["supplied_forecasts"]["brier"]
