"""Offline receipt parity for one archived controller decision, not a next-arm replay."""

import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest


REFERENCE = Path(__file__).resolve().parents[1] / "artifacts" / "ref-run-2026-11-17"


@pytest.mark.parametrize("snapshot", ["ctrl_before", "ctrl_after"])
def test_recorded_selection_and_outcome_match_persisted_ucb_receipt(snapshot):
    telemetry = REFERENCE / snapshot / "telem"
    # Each capture contains exactly one completed decision. Never join across
    # captures on mission_id alone: both use the same mission and arm.
    event, = map(json.loads, (telemetry / "execution_events.jsonl").read_text(encoding="utf-8").splitlines())
    receipt, = map(json.loads, (telemetry / "ucb1_bi_telemetry.jsonl").read_text(encoding="utf-8").splitlines())

    assert event["execution_status"] == "Completed"
    assert event["mission_id"] == receipt["mission_id"]
    assert event["arm"] == receipt["arm_name"]
    lag = datetime.fromisoformat(receipt["timestamp_utc"]) - datetime.fromisoformat(event["timestamp"])
    assert timedelta(0) <= lag < timedelta(milliseconds=1)
    assert event["duration_ms"] == receipt["duration_ms"]
    assert event["reward"] == receipt["measured_reward"] == 0.634
    assert round(event["coverage_estimate"] * 10_000) == receipt["coverage_delta_bps"]
    assert event["witness_present"] is False
    assert receipt["witness_status"] == "CLEAN_EXECUTION"
