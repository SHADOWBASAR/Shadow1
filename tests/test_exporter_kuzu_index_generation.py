"""Kuzu index gauge must reflect the actual coherent SHM generation."""
import json

import pytest

from scripts.monitoring.shadow_prometheus_exporter import get_consumer_pipeline_metrics


CORPUS = "f12e0bf" + "0" * 57


def _metrics(ipc_dir):
    return get_consumer_pipeline_metrics(
        ipc_dir=ipc_dir, movy_dir=ipc_dir / "runs", targets=[],
        status_path=ipc_dir / "movy_l0_l9_status.json", delta_log_paths=[],
    )


def _write(path, data):
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def coherent_pair(tmp_path):
    ipc = tmp_path / "ipc"
    ipc.mkdir()
    _write(ipc / "kuzu_l2_w1_w10_index.json", {
        "corpus_sha256": CORPUS,
        "stats": {"index_complete": True, "query_pages_truncated": []},
        "by_target": {"pool::swap": {"hints": ["W1"]}},
        "by_module": {"pool": {"hints": ["W1"]}},
        "entries": [{"module": "pool", "function": "swap", "hints": ["W1"]}],
    })
    _write(ipc / "kuzu_l2_summary.json", {"corpus_sha256": CORPUS, "index_status": "COMPLETE"})
    _write(ipc / "movy_l0_l9_status.json", {
        "index_status": "WITHDRAWN_FAIL_CLOSED", "kuzu_index_complete": False,
        "cpg_vector_table_status": {"present": True}, "bq_corpus_vectors_persisted": 42,
    })
    return ipc


def test_coherent_complete_pair_independent_of_stale_status(coherent_pair):
    metrics = _metrics(coherent_pair)
    assert metrics["kuzu_l2_index_complete"] == 1
    assert metrics["kuzu_cpg_vector_table_present"] == 1
    assert metrics["kuzu_cpg_bq_vectors_persisted"] == 42


def test_missing_index_with_complete_summary_and_status_is_zero(coherent_pair):
    (coherent_pair / "kuzu_l2_w1_w10_index.json").unlink()
    _write(coherent_pair / "movy_l0_l9_status.json", {
        "index_status": "COMPLETE", "kuzu_index_complete": True,
        "cpg_vector_table_status": {"present": True},
    })
    assert _metrics(coherent_pair)["kuzu_l2_index_complete"] == 0
    assert _metrics(coherent_pair)["kuzu_cpg_vector_table_present"] == 1


def test_mismatched_summary_hash_is_zero(coherent_pair):
    _write(coherent_pair / "kuzu_l2_summary.json", {"corpus_sha256": "a" * 64})
    assert _metrics(coherent_pair)["kuzu_l2_index_complete"] == 0


def test_truncated_pages_are_zero(coherent_pair):
    path = coherent_pair / "kuzu_l2_w1_w10_index.json"
    index = json.loads(path.read_text(encoding="utf-8"))
    index["stats"]["query_pages_truncated"] = ["W1"]
    _write(path, index)
    assert _metrics(coherent_pair)["kuzu_l2_index_complete"] == 0


@pytest.mark.parametrize("mutation", [
    lambda index: index["stats"].update(index_complete=False),
    lambda index: index["stats"].pop("query_pages_truncated"),
    lambda index: index.pop("by_target"),
    lambda index: index.update(by_module=[]),
    lambda index: index.update(entries={}),
])
def test_incomplete_or_missing_projection_is_zero(coherent_pair, mutation):
    path = coherent_pair / "kuzu_l2_w1_w10_index.json"
    index = json.loads(path.read_text(encoding="utf-8"))
    mutation(index)
    _write(path, index)
    assert _metrics(coherent_pair)["kuzu_l2_index_complete"] == 0


def test_stale_status_only_without_summary_or_index_is_zero(tmp_path):
    _write(tmp_path / "movy_l0_l9_status.json", {
        "index_status": "COMPLETE", "kuzu_index_complete": True,
        "cpg_vector_table_status": {"present": True},
    })
    metrics = _metrics(tmp_path)
    assert metrics["kuzu_l2_index_complete"] == 0
    assert metrics["kuzu_cpg_vector_table_present"] == 1
