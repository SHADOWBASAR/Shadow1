from pathlib import Path

from edge_memory.kuzu_cpg_engine import KuzuCpgEngine


MOVE_SOURCE = """
module demo::vault {
    use sui::tx_context::TxContext;

    public struct Pool has key { id: UID, balance: u64 }
    public struct AdminCap has key { id: UID }

    public fun checked_amount(amount: u64): u64 {
        assert!(amount > 0, 42);
        amount + 1
    }

    public entry fun deposit(pool: &mut Pool, amount: u64, cap: &AdminCap, ctx: &mut TxContext) {
        let checked = checked_amount(amount);
        if (checked > 10) {
            pool.balance = pool.balance + checked;
        } else {
            pool.balance = pool.balance + 1;
        };
    }
}
"""


def _dir_size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def test_repeated_ast_cfg_cpg_ingestion_skips_unchanged_sources_and_stabilizes_size(tmp_path: Path) -> None:
    pkg = tmp_path / "demo_pkg"
    src = pkg / "sources"
    src.mkdir(parents=True)
    (pkg / "Move.toml").write_text('[package]\nname = "demo"\nversion = "0.1.0"\n', encoding="utf-8")
    (src / "vault.move").write_text(MOVE_SOURCE, encoding="utf-8")

    db = tmp_path / "kuzu_cpg.db"
    with KuzuCpgEngine(db_path=str(db), max_db_size_mb=128, reset_existing=False) as eng:
        first = eng.populate_ast_cfg_cpg_from_sources([pkg])
        first_size = _dir_size(db)
        second = eng.populate_ast_cfg_cpg_from_sources([pkg])
        second_size = _dir_size(db)
        third = eng.populate_ast_cfg_cpg_from_sources([pkg])
        third_size = _dir_size(db)

    assert first["ingestion_state"]["status"] == "updated"
    assert second["ingestion_state"]["status"] == "unchanged_skip"
    assert third["ingestion_state"]["status"] == "unchanged_skip"
    assert second["ingestion_state"]["write_operations_skipped"] is True
    assert third["ingestion_state"]["write_operations_skipped"] is True
    assert second["parser_backend"] == "unchanged_digest_skip"
    assert third["parser_backend"] == "unchanged_digest_skip"
    assert second["cpg_vectors"] == 0
    assert third["cpg_vectors"] == 0
    assert second["persisted_node_counts"] == first["persisted_node_counts"]
    assert third["persisted_node_counts"] == first["persisted_node_counts"]
    assert second["persisted_rel_counts"] == first["persisted_rel_counts"]
    assert third["persisted_rel_counts"] == first["persisted_rel_counts"]
    assert second["ingestion_state"]["source_digest"] == first["ingestion_state"]["source_digest"]
    assert third["ingestion_state"]["source_digest"] == first["ingestion_state"]["source_digest"]
    assert third_size == second_size
    assert second_size <= first_size + 8192
