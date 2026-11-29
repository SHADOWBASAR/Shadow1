"""PKG-70: a Kuzu L2 COMPLETE summary is not a full, coherent index.

Only synthetic IPC JSON under tmp_path is read; no graph database is opened.
"""

import json

import pytest

from scripts.monitoring.shadow_prometheus_exporter import _complete_kuzu_l2_index


CORPUS_A = "a" * 64
CORPUS_B = "b" * 64


def _write_json(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")


@pytest.fixture
def synthetic_ipc(tmp_path):
    ipc = tmp_path / "shadow_ipc"
    ipc.mkdir()
    index = {
        "schema_version": 2,
        "corpus_sha256": CORPUS_A,
        "stats": {"index_complete": True, "query_pages_truncated": []},
        "by_target": {"pool::swap": {"hints": ["W1"]}},
        "by_module": {"pool": {"hints": ["W1"]}},
        "entries": [{"module": "pool", "function": "swap", "hints": ["W1"]}],
    }
    summary = {
        "index_status": "COMPLETE",
        "kuzu_index_complete": True,
        "full_index_file": "kuzu_l2_w1_w10_index.json",
        "corpus_sha256": CORPUS_A,
    }
    _write_json(ipc / "kuzu_l2_w1_w10_index.json", index)
    _write_json(ipc / "kuzu_l2_summary.json", summary)
    return ipc


def test_matching_full_index_and_summary_are_accepted(synthetic_ipc):
    assert _complete_kuzu_l2_index(synthetic_ipc) == 1


@pytest.mark.parametrize("mismatched_file", ["kuzu_l2_summary.json", "kuzu_l2_w1_w10_index.json"])
def test_different_corpus_generations_are_rejected(synthetic_ipc, mismatched_file):
    path = synthetic_ipc / mismatched_file
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["corpus_sha256"] = CORPUS_B
    _write_json(path, payload)
    assert _complete_kuzu_l2_index(synthetic_ipc) == 0


def test_complete_summary_without_full_index_is_rejected(synthetic_ipc):
    (synthetic_ipc / "kuzu_l2_w1_w10_index.json").unlink()
    assert _complete_kuzu_l2_index(synthetic_ipc) == 0
