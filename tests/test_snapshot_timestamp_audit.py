import json

import pytest

from scripts.reports.audit_snapshot_timestamps import audit


def snapshot(runs):
    return json.dumps({'timestamp_utc': '2026-11-01T12:00:00Z', 'runs': runs}).encode()


def test_envelope_time_is_not_inherited_by_runs():
    result = audit(snapshot({str(i): {} for i in range(5)}))
    assert result['run_records'] == result['runs_without_explicit_timestamp'] == 5
    assert result['distinct_run_instants'] == 0
    assert not result['multiple_run_instants_observed']


def test_equivalent_offsets_and_distinct_observations():
    runs = {'a': {'timestamp_utc': '2026-11-01T12:00:00Z'},
            'b': {'timestamp_utc': '2026-11-01T13:00:00+01:00'}}
    assert audit(snapshot(runs))['distinct_run_instants'] == 1
    runs['c'] = {'timestamp_utc': '2026-11-02T12:00:00Z'}
    assert audit(snapshot(runs))['multiple_run_instants_observed']


@pytest.mark.parametrize('runs', [[], {'x': None}, {'x': {'timestamp_utc': None}},
                                  {'x': {'timestamp_utc': '2026-11-01T12:00:00'}}])
def test_invalid_input_is_not_missing_evidence(runs):
    with pytest.raises(ValueError):
        audit(snapshot(runs))


def test_duplicate_keys_rejected():
    with pytest.raises(ValueError, match='duplicate JSON key'):
        audit(b'{"timestamp_utc":"2026-11-01T12:00:00Z","runs":{"x":{},"x":{}}}')
