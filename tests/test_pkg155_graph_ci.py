"""PKG-155 graph CI regressions using isolated native Kuzu fixtures.

The success paths in this module use real embedded Kuzu databases below
pytest's temporary directory.  The small catalog doubles only exercise the
classifier's fail-closed boundary; they are not used as graph/live evidence.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from edge_memory.kuzu_cpg_engine import KuzuCpgEngine, detect_kuzu_schema_tag
from scripts.shadow_movy_l0_l9_engine import (
    KuzuL2Graph,
    MoveAstParser,
    MovePackageInfo,
    MovyOfflineEngine,
)


class _CatalogResult:
    def __init__(self, rows, columns=("id", "name", "type")) -> None:
        self._rows = [list(row) for row in rows]
        self._columns = list(columns)
        self._index = 0
        self.closed = False

    def get_column_names(self):
        return list(self._columns)

    def has_next(self) -> bool:
        return self._index < len(self._rows)

    def get_next(self):
        row = self._rows[self._index]
        self._index += 1
        return row

    def close(self) -> None:
        self.closed = True


class _CatalogConnection:
    def __init__(self, rows, columns=("id", "name", "type")) -> None:
        self.result = _CatalogResult(rows, columns)

    def execute(self, query):
        assert query == "CALL SHOW_TABLES() RETURN *;"
        return self.result


def _rows(names, kinds=None):
    kinds = kinds or {}
    return [(index, name, kinds.get(name, "NODE")) for index, name in enumerate(names)]


def test_schema_tag_requires_complete_native_catalog_and_closes_result() -> None:
    l1_names = ("FunctionNode", "ProtocolNode", "DualGraphNode", "MissionTripletNode")
    connection = _CatalogConnection(_rows(l1_names))
    assert detect_kuzu_schema_tag(connection) == "l1_cpg"
    assert connection.result.closed is True

    # A partially initialized database is not an L1 success, even when one
    # familiar anchor table is present.
    assert detect_kuzu_schema_tag(_CatalogConnection(_rows(l1_names[:1]))) == "unknown"
    assert detect_kuzu_schema_tag(
        _CatalogConnection(_rows(l1_names, {"DualGraphNode": "REL"}))
    ) == "unknown"

    l2_names = ("Function", "SharedObject", "Package", "Oracle")
    assert detect_kuzu_schema_tag(_CatalogConnection(_rows(l2_names))) == "l2_movy"
    assert detect_kuzu_schema_tag(_CatalogConnection(_rows(l2_names[:3]))) == "unknown"
    assert detect_kuzu_schema_tag(None) == "unknown"

    # Older Ladybug/proxy adapters expose only these two columns.  The old
    # positional fallback read the type as the table name and returned
    # ``unknown`` even for a fully initialized L1 graph.
    legacy_rows = [[name, "NODE"] for name in l1_names]
    assert detect_kuzu_schema_tag(
        _CatalogConnection(legacy_rows, columns=("table_name", "table_type"))
    ) == "l1_cpg"


def _real_package(tmp_path: Path) -> MovePackageInfo:
    package_dir = tmp_path / "move_targets" / "navi_prime"
    source_dir = package_dir / "sources"
    source_dir.mkdir(parents=True)
    (package_dir / "Move.toml").write_text(
        '[package]\nname = "navi_prime"\n', encoding="utf-8"
    )
    source = """
    module navi_prime::lending {
        public struct Storage has key {
            id: UID,
            reserve: u64,
        }
        public fun liquidation_call(storage: &mut Storage, price_feed: &PriceFeed, amount: u64): u64 {
            let price = pyth::get_price(price_feed);
            let seized = (price / 1000000) * amount;
            storage.reserve = storage.reserve + seized;
            seized
        }
    }
    """
    source_file = source_dir / "lending.move"
    source_file.write_text(source, encoding="utf-8")
    structs, functions = MoveAstParser.parse_file(str(source_file), "navi_prime")
    package = MovePackageInfo(name="navi_prime", root_path=str(package_dir))
    package.structs.update(structs)
    for function in functions:
        package.modules.setdefault(function.module, []).append(function)
    return package


def test_real_kuzu_staging_swap_persists_schema_counts_and_queries(tmp_path: Path) -> None:
    package = _real_package(tmp_path)
    engine = MovyOfflineEngine(
        workdir=str(tmp_path / "engine"),
        shm_dir=str(tmp_path / "ipc"),
        search_paths=[],
        run_movy_campaigns=False,
    )
    try:
        (
            nodes,
            edges,
            breakdown,
            schema_valid,
            schema_errors,
            populate_errors,
            queries,
        ) = engine._populate_via_staging_swap([package])
        assert schema_valid is True, schema_errors
        assert populate_errors == []
        assert nodes > 0
        assert edges > 0
        assert sum(breakdown.values()) == edges
        assert queries.get("query_errors", {}) == {}

        # Reopen the published file, not the staging handle: this catches a
        # swap that merely retained in-memory counts or deleted a needed WAL.
        with KuzuL2Graph(db_path=engine.kuzu_db_path) as published:
            assert published.ensure_open(read_only=True) is True
            assert published.schema_valid is True, published.schema_errors
            assert published.get_counts() == (nodes, edges)
            assert published.get_edge_breakdown() == breakdown
    finally:
        engine.kuzu_graph.close()


def test_real_kuzu_staging_checkpoint_failure_cannot_publish_empty_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = _real_package(tmp_path)
    engine = MovyOfflineEngine(
        workdir=str(tmp_path / "engine"),
        shm_dir=str(tmp_path / "ipc"),
        search_paths=[],
        run_movy_campaigns=False,
    )
    import scripts.shadow_movy_l0_l9_engine as module

    class _CheckpointFailureGraph(KuzuL2Graph):
        def checkpoint(self) -> None:
            raise RuntimeError("injected-checkpoint-failure")

    monkeypatch.setattr(module, "KuzuL2Graph", _CheckpointFailureGraph)
    try:
        result = engine._populate_via_staging_swap([package])
        assert result[3] is False
        assert result[6].get("query_errors")
        assert not Path(engine.kuzu_db_path).exists()
    finally:
        engine.kuzu_graph.close()


def test_real_kuzu_l1_schema_tag_after_ddl_initialization(tmp_path: Path) -> None:
    with KuzuCpgEngine(db_path=str(tmp_path / "l1"), max_db_size_mb=64) as engine:
        assert engine.conn is not None
        assert detect_kuzu_schema_tag(engine.conn) == "l1_cpg"


def test_staging_read_only_fallback_is_unavailable_not_an_empty_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine = MovyOfflineEngine(
        workdir=str(tmp_path / "engine"),
        shm_dir=str(tmp_path / "ipc"),
        search_paths=[],
        run_movy_campaigns=False,
    )
    import scripts.shadow_movy_l0_l9_engine as module

    class _ReadOnlyFallbackGraph(KuzuL2Graph):
        def ensure_open(self, read_only: bool = False) -> bool:
            self.read_only = True
            self.is_ready = True
            self.schema_valid = False
            self.schema_errors = ["injected read-only fallback"]
            return True

    monkeypatch.setattr(module, "KuzuL2Graph", _ReadOnlyFallbackGraph)
    try:
        result = engine._populate_via_staging_swap([_real_package(tmp_path)])
        assert result[3] is False
        assert "read-only fallback" in result[6]["query_errors"]["_database"]
        assert not Path(engine.kuzu_db_path).exists()
    finally:
        engine.kuzu_graph.close()
