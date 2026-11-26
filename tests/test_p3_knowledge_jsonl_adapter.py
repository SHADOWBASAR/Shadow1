import json

import pytest

from edge_memory.cognee_ecl_pipeline import KnowledgeJsonlAdapter


SOURCE = {
    "source_path": "data/knowledge_stores/codewissen/canonical_module_nodes_bulk.jsonl",
    "source_digest": "sha256:fixture-digest",
    "source_revision": "fixture-rev-1",
    "node_type": "ModuleNode",
}


def encode(record):
    return json.dumps(record)


def test_normalizes_node_with_source_id_digest_and_revision():
    rows = KnowledgeJsonlAdapter.normalize_jsonl(
        encode({"node_id": "MOD_1", "module_name": "m", "package_id": "pkg"}),
        **SOURCE,
    )

    assert len(rows) == 1
    row = rows[0]
    assert row.node_id == "MOD_1"
    assert row.node_type == "ModuleNode"
    assert row.properties == {"module_name": "m", "package_id": "pkg"}
    assert row.source_path == SOURCE["source_path"]
    assert row.source_digest == SOURCE["source_digest"]
    assert row.source_revision == SOURCE["source_revision"]


def test_rejects_malformed_record():
    with pytest.raises(ValueError, match="malformed JSONL"):
        KnowledgeJsonlAdapter.normalize_jsonl("{not-json", **SOURCE)


def test_identical_duplicate_node_is_idempotent():
    record = encode({"node_id": "MOD_1", "module_name": "m"})
    rows = KnowledgeJsonlAdapter.normalize_jsonl("\n".join([record, record]), **SOURCE)
    assert len(rows) == 1
    assert rows[0].node_id == "MOD_1"


def test_unknown_relationship_type_is_rejected_not_inferred():
    with pytest.raises(ValueError, match="unknown node/edge type"):
        KnowledgeJsonlAdapter.normalize_jsonl(
            encode({"node_id": "REL_1", "type": "unknown", "source": "MOD_1", "target": "FN_1"}),
            **SOURCE,
        )


def test_unknown_external_relation_field_is_preserved_as_property_only():
    rows = KnowledgeJsonlAdapter.normalize_jsonl(
        encode({"node_id": "MOD_1", "module_name": "m", "related_edge_type": "unknown"}),
        **SOURCE,
    )
    assert rows[0].properties["related_edge_type"] == "unknown"
    assert not hasattr(rows[0], "edges")


def test_missing_source_digest_is_rejected():
    with pytest.raises(ValueError, match="source_path, source_digest and source_revision"):
        KnowledgeJsonlAdapter.normalize_jsonl(
            encode({"node_id": "MOD_1"}),
            source_path=SOURCE["source_path"],
            source_digest="",
            source_revision=SOURCE["source_revision"],
            node_type=SOURCE["node_type"],
        )
