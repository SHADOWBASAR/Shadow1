"""Worktree index refresh must not touch a shared Codex catalog when opted out."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "worktree_ast_refresh", ROOT / "scripts/indexing/build_worktree_ast_and_wiring_index.py"
)
assert SPEC is not None and SPEC.loader is not None
indexer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(indexer)


def test_full_catalog_export_can_skip_external_codex_write(tmp_path: Path) -> None:
    source = tmp_path / "source.py"
    source.write_text("def example():\n    return 1\n", encoding="utf-8")
    external = tmp_path / "existing_external.json"
    external.write_text("leave unchanged\n", encoding="utf-8")
    full = tmp_path / "full.json"
    stats = indexer.export_codex_and_full_symbol_catalogs(
        repo_root=tmp_path,
        commit_hex="a" * 40,
        symbols_catalog=[{"sym": "example", "kind": "fn", "path": "source.py", "line": 1}],
        schemas_meta=[],
        configs_meta=[],
        worktrees_meta=[],
        full_out_path=full,
        codex_out_path=None,
    )
    payload = json.loads(full.read_text(encoding="utf-8"))
    assert payload["commit"] == "a" * 40
    assert payload["symbols"][0]["sha256"]
    assert stats["codex_symbols_exported"] == 1
    assert external.read_text(encoding="utf-8") == "leave unchanged\n"


def test_python_class_method_is_lookupable_with_real_line(tmp_path: Path) -> None:
    source = tmp_path / "source.py"
    source.write_text("class Engine:\n    def populate_ast_cfg_cpg_from_sources(self):\n        pass\n", encoding="utf-8")
    metadata = indexer.scan_python_file(source, tmp_path)
    assert ("populate_ast_cfg_cpg_from_sources", "method", 2) in metadata["_all_symbols"]


def test_refreshed_index_binds_current_head_and_clean_inputs() -> None:
    payload = json.loads(indexer.OUT_JSON.read_text(encoding="utf-8"))
    source_commit = payload["source_revision"]["commit"]
    assert len(source_commit) == 40
    # A tracked generated index is built before its own commit. Requiring the
    # embedded revision to equal HEAD would be circular and fail after every
    # ordinary commit, even when the underlying indexed source is unchanged.
    assert subprocess.run(
        ["git", "-C", str(ROOT), "merge-base", "--is-ancestor", source_commit, "HEAD"],
        check=False,
    ).returncode == 0
    assert isinstance(payload["source_revision"]["worktree_dirty"], bool)
    assert len(payload["symbols_catalog"]) == payload["counts"]["symbols_catalog_entries"]
    assert len(payload["call_edges"]) == payload["counts"]["call_edges_entries"]
    cpg_method = [
        row for row in payload["symbols_catalog"]
        if row["sym"] == "populate_ast_cfg_cpg_from_sources"
        and row["path"] == "edge_memory/kuzu_cpg_engine.py"
    ]
    assert len(cpg_method) == 1
    assert cpg_method[0]["kind"] == "method"
    assert cpg_method[0]["line"] > 0
