from __future__ import annotations

import copy
import importlib.util
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = REPO_ROOT / "scripts" / "indexing" / "index_shadow_to_adx.py"
SPEC = importlib.util.spec_from_file_location("shadow_adx_indexer", MODULE_PATH)
assert SPEC and SPEC.loader
adx = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(adx)


def test_contract_and_rendered_schema_cover_all_tables() -> None:
    contract = adx.load_contract(REPO_ROOT)
    assert set(contract["tables"]) == set(adx.ALL_TABLES)
    script = adx.render_management_script(contract)

    for table in adx.ALL_TABLES:
        columns = adx.table_columns(contract, table)
        names = [column["name"] for column in columns]
        assert len(names) == len(set(names))
        assert contract["tables"][table]["mapping"].endswith("Json")
        assert f".create-merge table {table} " in script
        assert f".create-or-alter table {table} ingestion json mapping" in script
        match = re.search(
            rf"\.create-or-alter table {table} ingestion json mapping '\S+' (\".*\")",
            script,
        )
        assert match
        mapping = json.loads(json.loads(match.group(1)))
        assert [item["column"] for item in mapping] == names
        assert [item["Properties"]["path"] for item in mapping] == [f"$.{name}" for name in names]

    assert script.count(".create-merge table") == len(adx.ALL_TABLES)
    assert ".drop " not in script
    assert ".ingest " not in script
    generated = REPO_ROOT / "config" / "kusto" / "adx_project_index_schema.kql"
    assert generated.read_text(encoding="utf-8") == script


def test_document_mapping_preserves_symbols_and_extra_fields() -> None:
    doc = {
        "_id": "doc-1",
        "doc_type": "rust_symbol",
        "commit": "a" * 40,
        "path": "crates/example/src/lib.rs",
        "line": 42,
        "crate_name": "example",
        "module_path": "example::lib",
        "symbol_name": "run",
        "symbol_kind": "fn",
        "symbol_names": ["run", "helper"],
        "text": "pub fn run()",
        "embedding": [0.1, 0.2],
        "custom_field": {"kept": True},
    }
    row = adx.map_document(doc, "Shadow1", False)
    assert row["DocumentId"] == "doc-1"
    assert row["SourceUri"] == "crates/example/src/lib.rs#L42"
    assert row["SymbolNames"] == ["run", "helper"]
    assert row["Extra"] == {"custom_field": {"kept": True}}
    assert "_id" not in row
    assert row["SourceDirty"] is False


def test_ast_rows_cover_symbols_edges_dataflows_and_blast_radius(tmp_path: Path) -> None:
    ast = {
        "source_revision": {"commit": "b" * 40, "worktree_dirty": False},
        "symbols_catalog": [
            {
                "sym": "run",
                "kind": "pub_fn",
                "layer": "rust_controller",
                "crate_or_pkg": "core",
                "path": "rust_controller/src/lib.rs",
                "line": 7,
                "status": "[NATIV-KERN]",
            }
        ],
        "call_edges": [
            {
                "id": "edge-1",
                "caller": "a.rs",
                "callee": "b.rs::run",
                "edge_type": "rust_cli_spawn",
                "mechanism": "run",
                "status": "active",
                "notes": "test",
            }
        ],
        "dataflow_and_schemas": [
            {
                "channel_id": "bus",
                "kind": "jsonl",
                "path_or_endpoint": "/tmp/bus.jsonl",
                "writer": "writer.py",
                "readers": ["reader.py"],
                "schema_contract": "v1",
                "status": "active",
                "protection_rule": "read-only",
            }
        ],
        "blast_radius_view": [
            {
                "target": "lib.rs",
                "layer": "rust",
                "direct_callers": ["main.rs"],
                "downstream_consumers": ["controller"],
                "protected_invariants": ["pub mod monitor;"],
                "acceptance_tests": ["pytest"],
                "status": "active",
            }
        ],
    }
    path = tmp_path / "ast.json"
    path.write_text(json.dumps(ast), encoding="utf-8")
    rows = adx.build_ast_rows(path, "Shadow1", "unknown", True)
    assert {table: len(items) for table, items in rows.items()} == {
        "ProjectSymbols": 1,
        "ProjectCallEdges": 1,
        "ProjectDataflows": 1,
        "ProjectBlastRadius": 1,
    }
    assert rows["ProjectSymbols"][0]["CommitSha"] == "b" * 40
    assert rows["ProjectSymbols"][0]["SourceDirty"] is False
    assert rows["ProjectCallEdges"][0]["EdgeId"] == "edge-1"
    assert rows["ProjectDataflows"][0]["Readers"] == ["reader.py"]
    assert rows["ProjectBlastRadius"][0]["ProtectedInvariants"] == ["pub mod monitor;"]
    again = adx.build_ast_rows(path, "Shadow1", "unknown", True)
    assert rows["ProjectSymbols"][0]["SymbolId"] == again["ProjectSymbols"][0]["SymbolId"]


def test_run_metadata_is_deterministic_and_jsonl_is_bounded(tmp_path: Path) -> None:
    rows = {
        "ProjectDocuments": [
            {
                "DocumentId": "doc-1",
                "CommitSha": "a" * 40,
                "Repository": "Shadow1",
                "SourceDirty": False,
                "Text": "example",
            }
        ]
    }
    first = copy.deepcopy(rows)
    second = copy.deepcopy(rows)
    digest1 = adx.add_run_metadata(first, "run-1", "2026-12-26T00:00:00Z", "a" * 40, False, "Shadow1")
    digest2 = adx.add_run_metadata(second, "run-1", "2026-12-26T00:00:00Z", "a" * 40, False, "Shadow1")
    assert digest1 == digest2
    assert first["ProjectDocuments"][0]["RunId"] == "run-1"
    assert first["ProjectDocuments"][0]["ContentDigest"] == digest1

    info = adx.write_jsonl(tmp_path / "ProjectDocuments.jsonl", first["ProjectDocuments"])
    assert info["rows"] == 1
    assert len(info["sha256"]) == 64
    persisted = json.loads((tmp_path / "ProjectDocuments.jsonl").read_text(encoding="utf-8"))
    assert persisted["DocumentId"] == "doc-1"


def test_queue_files_uses_mappings_and_skips_empty_files(tmp_path: Path) -> None:
    contract = adx.load_contract(REPO_ROOT)
    for table in adx.ALL_TABLES:
        content = '{"RunId":"run-1"}\n' if table == "ProjectDocuments" else ""
        (tmp_path / f"{table}.jsonl").write_text(content, encoding="utf-8")

    calls = []

    class FakeClient:
        def ingest_from_file(self, path, properties):
            calls.append((Path(path).name, properties))

    def properties_factory(database, table, mapping):
        return {"database": database, "table": table, "mapping": mapping}

    queued = adx.queue_files(FakeClient(), "shadow_project_index", tmp_path, contract, properties_factory)
    assert len(calls) == 1
    assert calls[0][0] == "ProjectDocuments.jsonl"
    assert calls[0][1]["mapping"] == "ProjectDocumentsJson"
    statuses = {item["table"]: item["status"] for item in queued}
    assert statuses["ProjectDocuments"] == "QUEUED"
    assert statuses["ProjectSymbols"] == "EMPTY_SKIPPED"


def test_readback_success_timeout_and_safe_run_id() -> None:
    queries = []

    class FakeClient:
        def __init__(self, count):
            self.count = count

        def execute_query(self, database, query):
            queries.append((database, query))
            return SimpleNamespace(primary_results=[SimpleNamespace(rows=[[self.count]])])

    expected = {"ProjectDocuments": 2}
    verified = adx.verify_counts(FakeClient(2), "db", "run-1", expected, 0, 0)
    assert verified["status"] == "VERIFIED"
    timeout = adx.verify_counts(FakeClient(1), "db", "run-1", expected, 0, 0)
    assert timeout["status"] == "TIMEOUT"
    assert timeout["mismatches"]["ProjectDocuments"] == {"expected": 2, "observed": 1}

    adx.verify_counts(FakeClient(0), "db", "run'quoted", {"ProjectDocuments": 1}, 0, 0)
    assert "run''quoted" in queries[-1][1]
    assert all("take 1" in query for _, query in queries)


def test_cli_dry_run_on_minimal_repo_writes_all_contract_files(tmp_path: Path, capsys) -> None:
    (tmp_path / "schemas").mkdir()
    (tmp_path / "docs" / "memory").mkdir(parents=True)
    contract = json.loads((REPO_ROOT / "schemas" / "adx_project_index.schema.json").read_text(encoding="utf-8"))
    (tmp_path / "schemas" / "adx_project_index.schema.json").write_text(json.dumps(contract), encoding="utf-8")
    (tmp_path / "docs" / "example.md").write_text("# Example\n\nRun the controller.\n", encoding="utf-8")
    ast = {
        "source_revision": {"commit": "c" * 40, "worktree_dirty": False},
        "symbols_catalog": [
            {
                "sym": "run",
                "kind": "pub_fn",
                "layer": "rust_controller",
                "crate_or_pkg": "core",
                "path": "rust_controller/src/lib.rs",
                "line": 7,
                "status": "active",
            }
        ],
        "call_edges": [],
        "dataflow_and_schemas": [],
        "blast_radius_view": [],
    }
    (tmp_path / "docs" / "memory" / "WORKTREE_AST_AND_WIRING_INDEX.json").write_text(json.dumps(ast), encoding="utf-8")

    out_dir = tmp_path / "out"
    exit_code = adx.main([
        "--repo-root",
        str(tmp_path),
        "--dry-run",
        "--dims",
        "8",
        "--run-id",
        "test-run",
        "--out-dir",
        str(out_dir),
    ])
    assert exit_code == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "DRY_RUN"
    assert result["counts"]["ProjectDocuments"] >= 1
    assert result["counts"]["ProjectSymbols"] == 1
    for table in adx.ALL_TABLES:
        assert (out_dir / f"{table}.jsonl").is_file()
    run_row = json.loads((out_dir / "IndexRuns.jsonl").read_text(encoding="utf-8"))
    assert run_row["RunId"] == "test-run"
    assert run_row["DryRun"] is True


def test_cli_rejects_invalid_live_modes(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="mutually exclusive"):
        adx.main(["--repo-root", str(tmp_path), "--dry-run", "--push"])
    with pytest.raises(SystemExit, match="ingest-uri"):
        adx.main(["--repo-root", str(tmp_path), "--push"])
    with pytest.raises(SystemExit, match="requires --push"):
        adx.main(["--repo-root", str(tmp_path), "--verify"])
