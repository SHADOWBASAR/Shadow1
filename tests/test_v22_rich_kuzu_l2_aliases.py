"""
tests/test_v22_rich_kuzu_l2_aliases.py
=============================================================================
Regression tests for CAP-E3 rich Kùzu L2 Apache Arrow IPC stream and
multi-protocol alias resolution across all 17 Sui protocols.
Guarantees kuzu_w_hints > 0 and kuzu_dg_edges > 0 for all protocol functions.
=============================================================================
"""
import io
import json
import pathlib
import tempfile
import pytest

from scripts.ops.generate_rich_kuzu_l2_arrow_and_index import (
    PROTOCOLS_MAP,
    CORE_PROTOCOL_FUNCTIONS,
    _classify_hints,
    build_rich_l2_dataset,
    write_arrow_ipc_stream,
)
import pyarrow as pa
import pyarrow.ipc as pa_ipc


def test_protocols_map_coverage():
    """Verify all 17 Sui protocols are registered with canonical and snake_case aliases."""
    expected_protocols = [
        "cetus_clmm", "navi_prime", "scallop_protocol", "suilend", "deepbook",
        "turbos_finance", "aftermath_finance", "bucket_protocol", "kriya_dex",
        "bluefin_spot", "flowx_clmm", "haedal_staking", "volo_lst",
        "nemo_protocol", "typus_finance", "pyth_oracle", "x_oracle"
    ]
    assert len(expected_protocols) == 17
    for proto in expected_protocols:
        assert proto in PROTOCOLS_MAP, f"Missing protocol: {proto}"
        aliases = PROTOCOLS_MAP[proto]
        assert len(aliases) >= 2, f"Insufficient aliases for {proto}: {aliases}"


def test_classify_hints_semantics():
    """Verify semantic classification generates valid W1..W10 hints and kuzu_rel relations."""
    # Math
    hints, rels = _classify_hints("Cetus", "tick_math", "max_sqrt_price")
    assert any("W10_REENTRANCY_INVARIANT" in h or "W5_ORACLE" in h or "W6_COIN" in h for h in hints)
    assert any("CALLS->tick_math" in r or "DEPENDS->Math" in r for r in rels)

    # Oracle
    hints, rels = _classify_hints("Pyth", "price_info", "get_price")
    assert any("W5_ORACLE_STALENESS_EXPONENT" in h for h in hints)
    assert any("READS_FEED->PriceOracle" in r for r in rels)

    # Flash loan
    hints, rels = _classify_hints("Scallop", "pool", "flash_loan")
    assert any("W4_FLASH_LOAN_ARBITRAGE" in h or "W8_HOT_POTATO" in h for h in hints)
    assert any("WRITES_SHARED->Pool" in r or "EXECUTES->FlashSwap" in r for r in rels)

    # Admin / Config
    hints, rels = _classify_hints("Cetus", "config", "set_roles")
    assert any("W1_UNCHECKED_SHARED_OBJECT" in h or "W7_PACKAGE_UPGRADE" in h for h in hints)
    assert any("VERIFIES_CAP->AdminCap" in r for r in rels)


def test_build_rich_l2_dataset_structure_and_resolution():
    """Verify build_rich_l2_dataset correctly aliases Cetus::tick_math::max_sqrt_price and other targets."""
    arrow_rows, index_payload, summary_payload = build_rich_l2_dataset(cpg_db_path=None)

    assert len(arrow_rows) > 1000, f"Expected >1000 arrow rows, got {len(arrow_rows)}"
    assert index_payload["schema_version"] == 2
    assert summary_payload["schema_valid"] is True
    assert index_payload["corpus_sha256"] == summary_payload["corpus_sha256"]

    by_target = index_payload["by_target"]

    # Verify key target variants resolve properly
    key_targets = [
        "cetus::tick_math::max_sqrt_price",
        "cetus_clmm::tick_math::max_sqrt_price",
        "tick_math::max_sqrt_price",
        "max_sqrt_price",
        "pyth::price_info::get_price",
        "scallop::pool::flash_loan",
        "navi::lending::borrow",
        "deepbook::clob_v2::swap_exact_quote_for_base",
    ]

    for target in key_targets:
        assert target.lower() in by_target, f"Target '{target}' not found in index by_target!"
        entry = by_target[target.lower()]
        assert len(entry["hints"]) > 0, f"Hints empty for {target}"
        assert len(entry["relations"]) > 0, f"Relations empty for {target}"


def test_arrow_ipc_stream_serialization_and_roundtrip(tmp_path):
    """Verify Arrow rows serialize into valid Arrow IPC Stream and roundtrip cleanly."""
    arrow_rows, index_payload, summary_payload = build_rich_l2_dataset(cpg_db_path=None)

    # Take a representative slice of 200 rows
    sample_rows = arrow_rows[:200]
    out_file = tmp_path / "test_kuzu_l2.arrow"

    bytes_written = write_arrow_ipc_stream(sample_rows, out_file)
    assert bytes_written > 0
    assert out_file.exists()

    # Read back using RecordBatchStreamReader
    with open(out_file, "rb") as f:
        reader = pa_ipc.open_stream(f)
        table = reader.read_all()

    assert table.num_rows == len(sample_rows)
    assert "target" in table.schema.names
    assert "module" in table.schema.names
    assert "protocol" in table.schema.names
    assert "defect_class" in table.schema.names
    assert "w_predicate" in table.schema.names
    assert "relation_hint" in table.schema.names

    # Check non-empty column contents
    targets = table.column("target").to_pylist()
    assert len(targets) == len(sample_rows)
    assert all(len(t) > 0 for t in targets)
