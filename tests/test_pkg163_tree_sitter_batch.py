from edge_memory import tree_sitter_move_ingest as tmi


class _Node:
    def __init__(self, node_type, start, end, children=()):
        self.type = node_type
        self.start_byte = start
        self.end_byte = end
        self.named_children = list(children)
        self.is_named = True
        self.is_error = False


class _Engine:
    def __init__(self):
        self.calls = []

    def _exec(self, query, params=None):
        self.calls.append((query, params or {}))
        return []


def test_tree_nodes_use_bounded_batches_with_identical_identities():
    grandchild = _Node("identifier", 4, 5)
    child = _Node("call_expression", 1, 6, [grandchild])
    root = _Node("source_file", 0, 7, [child])
    engine = _Engine()
    stats = tmi._ingest_tree_nodes(
        engine,
        root,
        b"a x(y)z",
        "pkg/sample.move",
        "d" * 64,
        {(4, 5): "canonical-grandchild"},
        100,
        target="external_frameworks",
    )
    assert stats == {"ast_nodes_merged": 2, "ast_child_edges_merged": 2, "truncated": 0}
    assert len(engine.calls) == 2
    node_query, node_params = engine.calls[0]
    edge_query, edge_params = engine.calls[1]
    node_rows = node_params["rows"]
    assert {row["node_id"] for row in node_rows} == {
        tmi._generic_ast_id("pkg/sample.move", root, target="external_frameworks"),
        tmi._generic_ast_id("pkg/sample.move", child, target="external_frameworks"),
    }
    assert all(row["content_digest"] == "d" * 64 for row in node_rows)
    assert "ON MATCH SET" in node_query
    assert "a.line_number = CASE WHEN a.line_number IS NULL" in node_query
    assert [row["pb"] for row in edge_params["rows"]] == [
        tmi._generic_ast_id("pkg/sample.move", child, target="external_frameworks"),
        "canonical-grandchild",
    ]
    assert "UNWIND $rows AS row" in edge_query
    assert "MERGE (a)-[r:AST_CHILD]->(b)" in edge_query
