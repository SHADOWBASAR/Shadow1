"""Verification test suite for Packages K1 (F01-F04) & K2 (F05-F07):
- 180x Kùzu CSR -> Apache Arrow Zero-Copy Bridge (`export_query_in_4_formats`)
- Safe Torn-WAL Quarantine Recovery (`quarantine_torn_kuzu_wal_if_sigsegv`) without deleting `kuzu_db`
- All 8 Native Movy Static Bytecode Detectors (`MovyStaticDetector`, G02)
- `movy_internal_graph.json` (`MoveTypeGraph`, G01) & `static_analysis_<target>.json` (`OracleFinding`, G02) ingestion
- Unified Cognition Control & Single-Target Mission/Hint Staging without forced Triplet requirement (G03, G04)
"""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

from edge_memory.kuzu_cpg_engine import (
    KuzuCpgEngine,
    inspect_kuzu_db_schema_and_counts,
    kuzu,
    quarantine_torn_kuzu_wal_if_sigsegv,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
STORAGE_ROUTER_RS = REPO_ROOT / "rust_controller" / "src" / "storage_router.rs"
FRAMEWORK_ADAPTERS_RS = REPO_ROOT / "rust_controller" / "src" / "framework_adapters.rs"
SEARCH_SPACE_4D_RS = REPO_ROOT / "rust_controller" / "src" / "search_space_4d.rs"


def test_kuzu_export_query_in_4_formats_and_storage_router_bridge(tmp_path: Path) -> None:
    """Verify KuzuCpgEngine.export_query_in_4_formats returns rows/arrow/dataframe/networkx and storage_router.rs calls it."""
    router_src = STORAGE_ROUTER_RS.read_text(encoding="utf-8")
    assert 'if hasattr(engine, "export_query_in_4_formats"):' in router_src
    assert 'res = engine.export_query_in_4_formats(r"""{}""")' in router_src
    assert 'elif hasattr(engine, "export_subgraph"):' in router_src

    db_path = tmp_path / "kuzu_arrow_test_db"
    engine = KuzuCpgEngine(db_path=str(db_path), reset_existing=True)
    try:
        if kuzu is not None and engine.conn is not None:
            for pid, pname in [
                ("PROTO-CETUS", "Cetus_CLMM"),
                ("PROTO-NAVI", "NAVI_Prime"),
                ("PROTO-DEEPBOOK", "DeepBook_v3"),
                ("PROTO-SUILEND", "Suilend"),
            ]:
                engine.conn.execute(
                    "MERGE (p:ProtocolNode {id: $id}) "
                    "SET p.name = $name, p.package_address = '0x1eab', p.tvl_tier = 'Tier_1', p.is_cross_protocol = true",
                    {"id": pid, "name": pname},
                )
            exported = engine.export_query_in_4_formats(
                "MATCH (p:ProtocolNode) RETURN p.id, p.name ORDER BY p.id LIMIT 4;"
            )
            assert "rows" in exported
            assert "arrow" in exported
            assert "dataframe" in exported
            assert "networkx" in exported
            assert isinstance(exported["rows"], list)
            assert len(exported["rows"]) == 4
            assert exported["columns"] == ["p.id", "p.name"]
        else:
            exported = engine.export_query_in_4_formats("MATCH (p:ProtocolNode) RETURN p.id;")
            assert set(exported.keys()) >= {"rows", "arrow", "dataframe", "networkx"}
    finally:
        engine.close()


def test_quarantine_torn_kuzu_wal_if_sigsegv_preserves_db_and_recovers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Simulate a torn .wal causing subprocess SIGSEGV (-11) and verify safe quarantine without deleting kuzu_db."""
    monkeypatch.delenv("SHADOW_KUZU_WAL_PROBED", raising=False)

    db_path = tmp_path / "kuzu_db"
    if kuzu is not None:
        eng = KuzuCpgEngine(db_path=str(db_path), reset_existing=True)
        for pid, pname in [("PROTO-CETUS", "Cetus_CLMM"), ("PROTO-NAVI", "NAVI_Prime")]:
            eng.conn.execute(
                "MERGE (p:ProtocolNode {id: $id}) "
                "SET p.name = $name, p.package_address = '0x1eab', p.tvl_tier = 'Tier_1', p.is_cross_protocol = true",
                {"id": pid, "name": pname},
            )
        eng.close()
    else:
        db_path.write_bytes(b"KUZU_MAIN_DB_PAYLOAD_INTACT")

    assert db_path.exists()
    original_db_bytes = db_path.read_bytes() if db_path.is_file() else b"DIR_DB"

    wal_path = Path(f"{db_path}.wal")
    torn_wal_bytes = b"\xde\xad\xbe\xef" * 1523 + b"\x00"
    wal_path.write_bytes(torn_wal_bytes)
    assert wal_path.exists() and wal_path.stat().st_size == 6093

    probe_calls = []

    def fake_subprocess_run(cmd, *args, **kwargs):
        probe_calls.append((cmd, kwargs.get("env", {}).get("SHADOW_KUZU_WAL_PROBED")))
        # While torn .wal is still at wal_path, simulate native C++ WAL replay SIGSEGV (-11)
        if wal_path.exists():
            return SimpleNamespace(returncode=-11, stdout="", stderr="SIGSEGV in WAL replay")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    report = quarantine_torn_kuzu_wal_if_sigsegv(db_path)
    assert report["wal_present"] is True
    assert report["probed"] is True
    assert report["probe_returncode"] == -11
    assert report["quarantined"] is True
    assert report["reverified"] is True
    assert report["reverified_returncode"] == 0
    assert len(probe_calls) == 2
    assert all(flag == "1" for _, flag in probe_calls)

    # Main kuzu_db must NEVER be deleted or truncated
    assert db_path.exists()
    if db_path.is_file():
        assert db_path.read_bytes() == original_db_bytes

    # Torn .wal is moved aside to .wal.quarantined_<ts> with all forensic bytes intact
    assert not wal_path.exists()
    quarantined_wal = Path(report["quarantined_wal_path"])
    assert quarantined_wal.exists()
    assert ".wal.quarantined_" in quarantined_wal.name
    assert quarantined_wal.read_bytes() == torn_wal_bytes

    # Subsequent read-only inspection succeeds cleanly
    if kuzu is not None:
        ro_info = inspect_kuzu_db_schema_and_counts(db_path)
        assert ro_info["status"] == "read_only_verified"
        assert ro_info["counts"].get("ProtocolNode", 0) >= 2


def test_quarantine_torn_kuzu_wal_env_guard_and_healthy_wal_noop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify SHADOW_KUZU_WAL_PROBED=1 prevents recursion and a healthy .wal (RC=0) is never quarantined."""
    db_path = tmp_path / "kuzu_db_healthy"
    db_path.write_bytes(b"HEALTHY_DB")
    wal_path = Path(f"{db_path}.wal")
    wal_path.write_bytes(b"VALID_WAL_BYTES")

    # 1. Recursion guard active -> no subprocess spawned
    monkeypatch.setenv("SHADOW_KUZU_WAL_PROBED", "1")
    guarded = quarantine_torn_kuzu_wal_if_sigsegv(db_path)
    assert guarded.get("skipped_env_guard") is True
    assert guarded["quarantined"] is False
    assert wal_path.exists()

    # 2. Healthy WAL returning RC=0 -> not quarantined
    monkeypatch.delenv("SHADOW_KUZU_WAL_PROBED", raising=False)
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(returncode=0, stdout="", stderr=""),
    )
    healthy = quarantine_torn_kuzu_wal_if_sigsegv(db_path)
    assert healthy["probed"] is True
    assert healthy["probe_returncode"] == 0
    assert healthy["quarantined"] is False
    assert wal_path.exists()


def test_quarantine_torn_kuzu_wal_windows_status_access_violation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify Windows STATUS_ACCESS_VIOLATION (0xC0000005 = 3221225477) triggers quarantine."""
    monkeypatch.delenv("SHADOW_KUZU_WAL_PROBED", raising=False)
    monkeypatch.setattr(os, "name", "nt")
    db_path = tmp_path / "kuzu_db_win"
    db_path.write_bytes(b"WIN_DB_INTACT")
    wal_path = Path(f"{db_path}.wal")
    wal_path.write_bytes(b"TORN_WIN_WAL")

    def fake_subprocess_run(cmd, *args, **kwargs):
        if wal_path.exists():
            return SimpleNamespace(returncode=3221225477, stdout="", stderr="STATUS_ACCESS_VIOLATION")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)
    report = quarantine_torn_kuzu_wal_if_sigsegv(db_path)
    assert report["wal_present"] is True
    assert report["probed"] is True
    assert report["probe_returncode"] == 3221225477
    assert report["quarantined"] is True
    assert report["reverified"] is True
    assert not wal_path.exists()
    assert Path(report["quarantined_wal_path"]).read_bytes() == b"TORN_WIN_WAL"


def test_all_8_movy_static_detectors_in_framework_adapters() -> None:
    """Verify all 8 native Movy static bytecode detectors (G02) are registered in framework_adapters.rs."""
    src = FRAMEWORK_ADAPTERS_RS.read_text(encoding="utf-8")
    expected_variants = [
        ("BoolJudgement", "bool_judgement::analyze", "bool-judgement"),
        ("InfiniteLoop", "infinite_loop::analyze", "infinite-loop"),
        ("PrecisionLoss", "precision_loss::analyze", "precision-loss"),
        ("TypeConversion", "type_conversion::analyze", "type-conversion"),
        ("UncheckedReturn", "unchecked_return::analyze", "unchecked-return"),
        ("UnusedConst", "unused_const::analyze", "unused-const"),
        ("UnusedPrivateFun", "unused_private_fun::analyze", "unused-private-fun"),
        ("UnusedStruct", "unused_struct::analyze", "unused-struct"),
    ]
    assert "pub const ALL: [MovyStaticDetector; 8]" in src
    assert "pub fn all() -> &'static [MovyStaticDetector]" in src
    for variant, symbol, cli_name in expected_variants:
        assert f"MovyStaticDetector::{variant}" in src
        assert f'"{symbol}"' in src
        assert f'"{cli_name}"' in src


def test_storage_router_ingests_internal_type_graph_and_unifies_ipc_control() -> None:
    """Verify G01/G02/G03/G04 contracts in storage_router.rs."""
    src = STORAGE_ROUTER_RS.read_text(encoding="utf-8")
    assert "pub fn ingest_movy_internal_type_graph_and_static_findings(" in src
    assert "Refusing to parse Graphviz .dot file as MoveTypeGraph JSON" in src

    required_ipc_keys = [
        '"elite_bonus":',
        '"priority_functions":',
        '"disabled_mutators":',
        '"function_scores":',
        '"privilege_functions":',
        '"ucb1_score":',
        '"cognee_penalty":',
        '"magic_numbers":',
        '"targets":',
        '"ptb_commands":',
        '"kuzu_hints":',
        '"single_target_priority": true',
    ]
    for key in required_ipc_keys:
        assert key in src, f"Missing unified IPC control key in storage_router.rs: {key}"


def test_search_space_4d_stages_mission_and_hints_without_forced_triplets() -> None:
    """Verify G04 mission/hint staging and single-target priority without forced triplet1/triplet2 in search_space_4d.rs."""
    src = SEARCH_SPACE_4D_RS.read_text(encoding="utf-8")
    assert "pub fn new_single_property_mission(" in src
    assert "pub fn is_single_target_mission(&self) -> bool" in src
    assert "pub fn normalize_single_target_name(" in src
    assert "pub fn stage_mission_ipc_control(" in src
    assert 'Self::stage_mission_ipc_control(seed, "Movy_Fuzzer", &effective_hints)' in src
    assert 'Self::stage_mission_ipc_control(seed, "Movy_Concolic", &effective_hints)' in src
    assert '"wormhole::parse_and_verify"' in src
    assert '"pyth::create_price_infos_hot_potato"' in src
    assert '"pyth::update_single_price_feed"' in src
    assert '"pyth::destroy"' in src
