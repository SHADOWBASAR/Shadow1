"""Fictitious temperatures only; no production exports or databases."""

import json
from pathlib import Path
import subprocess
import sys

from edge_memory.offline_timeseries_parity import compare_exports, main


SCRIPT = Path(__file__).resolve().parents[1] / "edge_memory" / "offline_timeseries_parity.py"


def export(tmp_path, name, records):
    path = tmp_path / name
    path.write_text("".join(json.dumps(row) + "\n" for row in records), encoding="utf-8")
    return path


def reading(value=21.5, **overrides):
    return {"id": "fictional-kitchen", "revision": "r1", "timestamp": "2026-01-02T03:04:05Z",
            "value": value, **overrides}


def test_order_independent_identity_revision_timestamp_and_values(tmp_path):
    records = [reading(), reading(19, revision="r2"), reading(23, timestamp="2026-01-03T03:04:05Z")]
    left = export(tmp_path, "left.jsonl", records)
    right = export(tmp_path, "right.jsonl", list(reversed(records)))
    summary = compare_exports(left, right)
    assert summary.equal and summary.matched == 3
    assert main([str(left), str(right)]) == 0
    changed = export(tmp_path, "changed.jsonl", [reading(21.6), *records[1:]])
    summary = compare_exports(left, changed)
    assert not summary.equal and summary.unequal == 1 and summary.matched == 2


def test_null_missing_invalid_and_boolean_never_alias(tmp_path):
    null = export(tmp_path, "null.jsonl", [reading(None)])
    assert compare_exports(null, null).equal
    for index, row in enumerate(({"id": "fictional-kitchen", "revision": "r1",
                                  "timestamp": "2026-01-02T03:04:05Z"},
                                 reading("unknown"), reading(True), reading(float("nan")),
                                 reading(float("inf")))):
        other = export(tmp_path, f"invalid{index}.jsonl", [row])
        summary = compare_exports(null, other)
        assert not summary.equal and summary.unequal == 1
        assert summary.right_invalid == 1 and summary.matched == 0
        assert not compare_exports(other, other).equal


def test_duplicates_and_unmatched_aggregate_counts(tmp_path):
    left = export(tmp_path, "left.jsonl", [reading(), reading(), reading(18, revision="r2")])
    right = export(tmp_path, "right.jsonl", [reading(), reading(25, revision="r3")])
    summary = compare_exports(left, right)
    assert (summary.left_records, summary.right_records, summary.left_duplicates) == (3, 2, 1)
    assert (summary.matched, summary.unequal, summary.left_only, summary.right_only) == (0, 1, 1, 1)
    assert not summary.equal


def test_malformed_json_and_identity_are_invalid_even_if_both_sides_have_them(tmp_path):
    bad = tmp_path / "bad.jsonl"
    bad.write_text('{oops\n' + json.dumps(reading(id="")) + "\n" + json.dumps(reading()) + "\n",
                   encoding="utf-8")
    summary = compare_exports(bad, bad)
    assert summary.matched == 1 and summary.left_invalid == summary.right_invalid == 2
    assert not summary.equal


def test_cli_exit_codes_and_no_content_leak(tmp_path, capsys):
    left = export(tmp_path, "left.jsonl", [reading()])
    right = export(tmp_path, "right.jsonl", [reading(24)])
    assert main([str(left), str(right)]) == 1
    output = capsys.readouterr().out
    assert json.loads(output)["unequal"] == 1
    assert "fictional-kitchen" not in output and "21.5" not in output
    assert main([str(left), str(tmp_path / "absent.jsonl")]) == 2
    assert capsys.readouterr().out.strip() == '{"error": "cannot_read_export"}'
    result = subprocess.run([sys.executable, str(SCRIPT), str(left), str(right)],
                            capture_output=True, text=True, check=False)
    assert result.returncode == 1 and json.loads(result.stdout)["equal"] is False
