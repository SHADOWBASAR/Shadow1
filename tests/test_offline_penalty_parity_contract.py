import json
import sqlite3
from contextlib import closing

import pytest

from edge_memory.sync_unified_multi_graph import verify_multi_graph_parity


@pytest.mark.parametrize(
    'db_rows, snapshot, status, parity',
    [
        (None, {}, 'UNAVAILABLE', None),
        (None, {'sample': -0.25}, 'UNAVAILABLE', None),
        ([], {}, 'PARITY', True),
        ([('sample', -0.25)], {'sample': -0.25}, 'PARITY', True),
        ([('sample', -0.25)], {'sample': -0.375}, 'MISMATCH', False),
    ],
)
def test_offline_penalty_parity(tmp_path, db_rows, snapshot, status, parity):
    db = tmp_path / 'asi_arch_memory.db'
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute('CREATE TABLE graph_nodes (id INTEGER)')
        if db_rows is not None:
            conn.execute('CREATE TABLE cognee_arm_penalties '
                         '(strategy_arm TEXT PRIMARY KEY, cumulative_penalty REAL)')
            conn.executemany('INSERT INTO cognee_arm_penalties VALUES (?, ?)', db_rows)
    feedback = tmp_path / 'cognee_feedback.json'
    feedback.write_text(json.dumps({'strategy_penalties': snapshot}), encoding='utf-8')
    result = verify_multi_graph_parity(tmp_path)
    assert result['status'] == status
    assert result['parity'] is parity
    counts = result['sqlite_counts']
    assert counts['graph_nodes'] == 0
    if db_rows is None:
        assert 'cognee_arm_penalties' not in counts
    else:
        assert counts['cognee_arm_penalties'] == len(db_rows)


@pytest.mark.parametrize('snapshot', [
    '{"strategy_penalties":{"sample":-0.5,"sample":0}}',
    '{"strategy_penalties":{"sample":false}}',
    '{"strategy_penalties":{"sample":-1e999}}',
    '{"strategy_penalties":{"sample":0},"total_insights_count":NaN}',
    '{"strategy_penalties":{"sample":0},"consecutive_contradictions":{"sample":-1}}',
])
def test_invalid_snapshots_do_not_confirm_parity(tmp_path, snapshot):
    with closing(sqlite3.connect(tmp_path / 'asi_arch_memory.db')) as conn, conn:
        conn.execute('CREATE TABLE cognee_arm_penalties (strategy_arm TEXT, cumulative_penalty REAL)')
        conn.execute('INSERT INTO cognee_arm_penalties VALUES (?, ?)', ('sample', 0))
    (tmp_path / 'cognee_feedback.json').write_text(snapshot, encoding='utf-8')
    result = verify_multi_graph_parity(tmp_path)
    assert (result['status'], result['parity']) == ('READ_ERROR', None)
