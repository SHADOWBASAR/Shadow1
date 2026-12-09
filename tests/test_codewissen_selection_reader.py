"""Only scratch SQLite/JSONL fixtures; never read or mutate shared stores."""

import hashlib
import json

import pytest

from scripts.indexing.codewissen_selection_reader import select_static_functions
from scripts.indexing.codewissen_static_map import (
    CodewissenSqliteProjectionStore, InvalidCodewissen, map_codewissen,
)


def _write(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def _ingest(tmp_path, revision, function_name):
    store = tmp_path / "jsonl"
    store.mkdir(exist_ok=True)
    modules = store / "canonical_module_nodes_bulk.jsonl"
    functions = store / "canonical_function_nodes_bulk.jsonl"
    _write(modules, [
        {"node_id": "m:bank", "package_id": "fixture-pkg", "module_name": "bank"},
        {"node_id": "m:oracle", "package_id": "fixture-pkg", "module_name": "oracle"},
    ])
    _write(functions, [
        {"node_id": f"f:{function_name}", "module_id": "m:bank", "function_name": function_name},
        {"node_id": "f:price", "module_id": "m:oracle", "function_name": "price"},
    ])
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (modules, functions)}
    projection = map_codewissen(store, expected_sha256=hashes)
    database = tmp_path / "fixture.sqlite"
    CodewissenSqliteProjectionStore(database).ingest(projection, source_revision=revision)
    return database, hashes


def _select(database, revision, hashes, module="bank"):
    return select_static_functions(
        database, source_revision=revision, source_sha256=hashes,
        package_id="fixture-pkg", module_name=module,
    )


def test_writer_reopened_reader_changes_next_static_selection(tmp_path):
    database, old_hashes = _ingest(tmp_path, "rev-1", "withdraw")
    assert _select(database, "rev-1", old_hashes) == ("f:withdraw",)
    assert _select(database, "rev-1", old_hashes, "oracle") == ("f:price",)
    assert _select(database, "rev-1", old_hashes, "missing") == ()

    # New writer revision changes the next decision, without replacing history.
    _, new_hashes = _ingest(tmp_path, "rev-2", "deposit")
    assert old_hashes != new_hashes
    assert _select(database, "rev-2", new_hashes) == ("f:deposit",)
    assert _select(database, "rev-1", old_hashes) == ("f:withdraw",)


def test_wrong_revision_or_digest_cannot_reuse_previous_import(tmp_path):
    database, hashes = _ingest(tmp_path, "rev-1", "withdraw")
    with pytest.raises(InvalidCodewissen, match="identity not found"):
        _select(database, "rev-2", hashes)
    forged = dict(hashes)
    forged["canonical_function_nodes_bulk.jsonl"] = "0" * 64
    with pytest.raises(InvalidCodewissen, match="identity not found"):
        _select(database, "rev-1", forged)
    with pytest.raises(InvalidCodewissen, match="invalid selection identity"):
        _select(database, "rev-1", {"wrong": "0" * 64})


def test_corrupt_edge_refuses_partial_selection(tmp_path):
    import sqlite3

    database, hashes = _ingest(tmp_path, "rev-1", "withdraw")
    with sqlite3.connect(database) as db:
        db.execute("UPDATE cw_edges SET target_id='f:price' WHERE source_id='m:bank'")
    with pytest.raises(InvalidCodewissen, match="invalid projected edge"):
        _select(database, "rev-1", hashes)


def test_missing_database_never_created(tmp_path):
    missing = tmp_path / "missing.sqlite"
    with pytest.raises(InvalidCodewissen, match="missing"):
        _select(missing, "rev-1", {name: "0" * 64 for name in (
            "canonical_module_nodes_bulk.jsonl", "canonical_function_nodes_bulk.jsonl")})
    assert not missing.exists()
