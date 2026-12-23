"""Real Kùzu 0.11.3 regression tests for scripts/shadow_movy_l0_l9_engine.py (L0-L9 L2 graph & W1-W10)."""

from __future__ import annotations

import gzip
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import kuzu
import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from edge_memory.kuzu_cpg_engine import build_production_defi_priority_index, precision_loss_oracle_utility_fp
from scripts.shadow_movy_l0_l9_engine import (
    DualWitnessBayesFilter,
    EXPECTED_L2_REL_SCHEMAS,
    KuzuL2Graph,
    LOCAL_RPC,
    MoveArithmeticPreFilter,
    MoveAstParser,
    MovePackageInfo,
    MovyOfflineEngine,
    KUZU_INDEX_MAX_BYTES,
    KUZU_INDEX_MAX_TARGETS,
    PACKAGE_SEARCH_PATHS,
    PINNED_CHECKPOINT,
    normalize_cap_type,
)
from tests.test_movy_repo_info_graph_adapter import fixture_db
from scripts.ops.movy_full_subcommand_pipeline import (
    export_repo_info_db_path,
    parse_args as parse_movy_pipeline_args,
)

ALL_W_KEYS = (
    "W1_UNCHECKED_SHARED_OBJECT",
    "W2_VERSION_SKEW",
    "W3_ROUNDING_FARM",
    "W4_LAG_WINDOW_BREAKER",
    "W5_SHARE_INFLATION",
    "W6_CAPABILITY_LEAK",
    "W7_SPONSORED_TX_ASSUMPTION",
    "W8_TYPE_CONFUSION",
    "W9_DYNAMIC_FIELD_COLLISION",
    "W10_OBJECT_WRAPPING_UNVERIFIED",
)


@pytest.mark.parametrize(
    ("signal", "digest", "expected", "reason"),
    [
        ({"source_kind": "PrecisionLossOracle", "source_digest": "abc", "confidence": 0.2}, "abc", True, "unlocated_low_confidence_utility_hint"),
        ({"source_kind": "PrecisionLossOracle", "source_digest": "abc", "confidence": 0.9}, "abc", False, "useful_or_grounded_hint_preserved"),
        ({"source_kind": "PrecisionLossOracle", "source_digest": "abc", "confidence": 0.1, "function_id": "fn-1"}, "abc", False, "useful_or_grounded_hint_preserved"),
        ({"source_kind": "PrecisionLossOracle", "source_digest": "old", "confidence": 0.1}, "new", False, "source_digest_mismatch_preserved"),
        ({"source_kind": "PrecisionLossOracle", "confidence": 0.1}, "abc", False, "source_digest_invalid_type_preserved"),
        ({"source_kind": "PrecisionLossOracle", "source_digest": "abc", "confidence": float("nan")}, "abc", False, "confidence_out_of_range_preserved"),
        ({"source_kind": "PrecisionLossOracle", "source_digest": "abc", "confidence": 0.1, "native_replay": True}, "abc", False, "confirmed_or_replayed_signal_preserved"),
        ({"source_kind": "unrelated", "detector": "PrecisionLossOracle", "source_digest": "abc", "confidence": 0.1}, "abc", False, "not_precision_loss_oracle"),
        ({"source_kind": "PrecisionLossOracle", "detector": "other", "source_digest": "abc", "confidence": 0.1}, "abc", False, "detector_source_mismatch_preserved"),
        ({"source_kind": "PrecisionLossOracle", "source_digest": 12, "confidence": 0.1}, "abc", False, "source_digest_invalid_type_preserved"),
        ({"source_kind": "PrecisionLossOracle", "source_digest": "abc", "confidence": "0.1"}, "abc", False, "confidence_missing_or_invalid_preserved"),
        ({"source_kind": "PrecisionLossOracle", "source_digest": "abc", "confidence": True}, "abc", False, "confidence_missing_or_invalid_preserved"),
        ({"source_kind": "PrecisionLossOracle", "source_digest": "abc", "confidence": 0.75}, "abc", False, "useful_or_grounded_hint_preserved"),
        ({"source_kind": "PrecisionLossOracle", "source_digest": "abc", "confidence": 0.1, "function_id": "   "}, "abc", True, "unlocated_low_confidence_utility_hint"),
        ({"source_kind": "", "source": "PrecisionLossOracle", "confidence": 0.1, "source_digest": "abc"}, "abc", False, "not_precision_loss_oracle"),
        ({"source_kind": "PrecisionLossOracle", "source": "", "confidence": 0.1, "source_digest": "abc"}, "abc", False, "source_alias_mismatch_preserved"),
        ({"source_kind": "PrecisionLossOracle", "detector": "", "oracle": "PrecisionLossOracle", "confidence": 0.1, "source_digest": "abc"}, "abc", False, "detector_source_mismatch_preserved"),
        ({"source_kind": "PrecisionLossOracle", "detector": "PrecisionLossOracle", "oracle": "", "confidence": 0.1, "source_digest": "abc"}, "abc", False, "detector_alias_mismatch_preserved"),
        ({"source_kind": "PrecisionLossOracle", "source_digest": "", "package_digest": "abc", "confidence": 0.1}, "abc", False, "source_digest_mismatch_preserved"),
        ({"source_kind": "static_scanner", "confidence": 0.1}, "abc", False, "not_precision_loss_oracle"),
    ],
)
def test_precision_loss_oracle_utility_fp_is_provenance_bound_and_non_destructive(signal, digest, expected, reason):
    assert precision_loss_oracle_utility_fp(signal, source_digest=digest) == (expected, reason)


def test_precision_loss_oracle_utility_fp_keeps_unknown_digest_for_review():
    assert precision_loss_oracle_utility_fp(
        {"source_kind": "PrecisionLossOracle", "confidence": 0.1}
    ) == (False, "source_digest_unavailable_preserved")


def test_precision_loss_oracle_utility_fp_requires_detector_and_source_agreement():
    assert precision_loss_oracle_utility_fp(
        {"source_kind": "precision-loss-oracle", "detector": "PrecisionLossOracle", "source_digest": "abc", "confidence": 0.1},
        source_digest="abc",
    ) == (True, "unlocated_low_confidence_utility_hint")


def test_priority_index_fixture_demotes_matching_digest_hint_and_preserves_candidate(tmp_path: Path):
    eval_path = tmp_path / "eval.jsonl.gz"
    function_path = tmp_path / "functions.jsonl"
    module_path = tmp_path / "modules.jsonl"
    module_path.write_text(
        json.dumps({"node_id": "MOD-1", "module_name": "cetus_clmm", "package_id": "0xabc"}) + "\n",
        encoding="utf-8",
    )
    functions = [
        {"node_id": "FN-1", "module_id": "MOD-1", "function_name": "swap_plain", "visibility": "public", "is_entry": True},
        {"node_id": "FN-2", "module_id": "MOD-1", "function_name": "swap_hint", "visibility": "public", "is_entry": True},
    ]
    function_path.write_text("".join(json.dumps(row) + "\n" for row in functions), encoding="utf-8")
    rows = [
        {"eval_vector_id": "EV-1", "function_node_id": "FN-1", "module_id": "MOD-1", "function_name": "swap_plain", "severity": "HIGH", "priority_weight": 1.0},
        {"eval_vector_id": "EV-2", "function_node_id": "FN-2", "module_id": "MOD-1", "function_name": "swap_hint", "severity": "HIGH", "priority_weight": 1.0,
         "code_fingerprint": "pkg-abc", "precision_loss_oracle_hint": {"source_kind": "PrecisionLossOracle", "source_digest": "pkg-abc", "confidence": 0.1}},
    ]
    with gzip.open(eval_path, "wt", encoding="utf-8") as f:
        f.write("".join(json.dumps(row) + "\n" for row in rows))

    index = build_production_defi_priority_index(
        eval_space_path=eval_path,
        function_nodes_path=function_path,
        module_nodes_path=module_path,
        top_k=10,
    )
    by_id = {row["function_node_id"]: row for row in index["top_priority_targets"]}
    assert index["precision_loss_oracle_utility_hints_demoted"] == 1
    assert by_id["FN-1"]["priority_score"] == pytest.approx(by_id["FN-2"]["priority_score"] + 0.25)
    assert by_id["FN-2"]["precision_loss_oracle_utility_demoted"] is True
    assert by_id["FN-2"]["precision_loss_oracle_utility_reason"] == "unlocated_low_confidence_utility_hint"
    assert by_id["FN-2"]["eval_vector_id"] == "EV-2"  # candidate and evidence remain present
    assert index["production_eval_rows"] == 2


VULNERABLE_MOVE_V1 = """
module defi::vulnerable_core {
    public struct Pool has key {
        id: UID,
        reserve_a: u64,
        reserve_b: u64,
        total_shares: u64,
    }

    public struct AdminCap has key, store {
        id: UID,
    }

    public struct ProtocolFeeCollectCap has key, store {
        id: UID,
    }

    // W1 (unchecked shared write), W2 (no version guard on v1), W3 (WAD scale vs default/Q64), P8 (shift overflow)
    public fun swap_wad(pool: &mut Pool, amount: u64, shift: u8): u64 {
        let scaled = amount * 1000000000000000000;
        let shifted = scaled << shift;
        pool.reserve_a = pool.reserve_a + shifted;
        shifted
    }

    // W3 partner (same rounding_dir='trunc', Q64 scale_factor=2^64 tests INT64 encoding)
    public fun swap_q64(pool: &mut Pool, cap: &AdminCap, amount: u64): u64 {
        let q = amount * 18446744073709551616;
        pool.reserve_b = pool.reserve_b + q;
        q
    }

    // Tests RAY scale_factor=10^27 INT64 encoding + same PK CapObject with &ProtocolFeeCollectCap vs value
    public fun collect_fee_ref(pool: &mut Pool, cap: &ProtocolFeeCollectCap, amount: u64): u64 {
        let ray_val = amount * 1000000000000000000000000000;
        ray_val
    }

    // W4 (reads oracle feed without max_age/staleness guard)
    public fun oracle_borrow(pool: &mut Pool, price_feed: &PriceFeed, amount: u64): u64 {
        let price = pyth::get_price(price_feed);
        (price / 1000000) * amount
    }

    // W5 (mints shares without virtual offset / MINIMUM_LIQUIDITY) + P5 (LP share inflation -> Gate B)
    public fun deposit_shares(pool: &mut Pool, amount: u64): u64 {
        let shares = amount;
        pool.total_shares = pool.total_shares + shares;
        shares
    }

    // W6 (capability passed by value stored in shared df without owner check; same PK as AdminCap & &AdminCap)
    public fun leak_admin_cap(pool: &mut Pool, cap: AdminCap) {
        df::add(&mut pool.id, b"leaked_cap", cap);
    }

    // Same PK ProtocolFeeCollectCap passed by value (reproduces Bug 2 duplicate PK on &Cap vs Cap)
    public fun consume_fee_cap(pool: &mut Pool, cap: ProtocolFeeCollectCap) {
        df::add(&mut pool.id, b"fee_cap", cap);
    }

    // W7 (checks sender + uses gas sponsor without validating tx effects)
    public fun sponsored_claim(ctx: &TxContext): u64 {
        assert!(tx_context::sender(ctx) != @0x0, 0);
        let _sponsor = tx_context::sponsor(ctx);
        1
    }

    // W8 (uses type_name::get without binding to pool/coin_type/asset_type)
    public fun unpinned_generic<T>(amount: u64): u64 {
        let _t = type_name::get<T>();
        amount
    }

    // W9 (writes_shared with user-controlled df::add key and no DomainPrefix/Tag)
    public fun add_user_field(pool: &mut Pool, user_key: vector<u8>, value: u64) {
        df::add(&mut pool.id, user_key, value);
    }

    // W10 (unwrap without asserting inner object id or package)
    public fun unwrap_unverified(receipt: Receipt): u64 {
        unwrap(receipt)
    }
}
"""


SAFE_PATCHED_MOVE_V1 = """
module defi::safe_core {
    public struct Pool has key {
        id: UID,
        reserve_a: u64,
        total_shares: u64,
        virtual_offset_shares: u64,
        admin: address,
    }

    public struct AdminCap has key, store {
        id: UID,
    }

    // Guarded by &AdminCap + sender check + assert_version + fixed scale + MINIMUM_LIQUIDITY + DomainPrefix
    public fun deposit_shares(
        pool: &mut Pool,
        _cap: &AdminCap,
        amount: u64,
        ctx: &TxContext,
    ): u64 {
        assert_version(pool);
        assert!(tx_context::sender(ctx) == pool.admin, 0);
        let shares = amount + MINIMUM_LIQUIDITY;
        pool.total_shares = pool.total_shares + shares;
        shares
    }

    public fun safe_oracle_read(
        pool: &mut Pool,
        _cap: &AdminCap,
        price_feed: &PriceFeed,
        ctx: &TxContext,
    ): u64 {
        assert_version(pool);
        assert!(tx_context::sender(ctx) == pool.admin, 0);
        let price = pyth::get_price_no_older_than(price_feed, 5000);
        price
    }

    public fun safe_sponsored_claim(ctx: &TxContext): u64 {
        assert!(tx_context::sender(ctx) != @0x0, 0);
        let _sponsor = tx_context::sponsor(ctx);
        validate_effects(ctx);
        1
    }

    public fun safe_pinned_type<T>(
        pool: &mut Pool,
        _cap: &AdminCap,
        ctx: &TxContext,
    ): bool {
        assert_version(pool);
        assert!(tx_context::sender(ctx) == pool.admin, 0);
        let tn = type_name::get<T>();
        tn == pool.coin_type
    }

    public fun safe_domain_field(
        pool: &mut Pool,
        _cap: &AdminCap,
        key: vector<u8>,
        val: u64,
        ctx: &TxContext,
    ) {
        assert_version(pool);
        assert!(tx_context::sender(ctx) == pool.admin, 0);
        df::add(&mut pool.id, DomainPrefix { key }, val);
    }

    public fun safe_unwrap(receipt: Receipt, expected_id: ID): u64 {
        assert!(receipt.id == expected_id, 0);
        unwrap(receipt)
    }
}
"""


def _build_package_from_source(
    tmp_path: Path, pkg_name: str, move_src: str, version: int = 1, upgraded_from: str | None = None
) -> MovePackageInfo:
    pkg_dir = tmp_path / pkg_name
    src_dir = pkg_dir / "sources"
    src_dir.mkdir(parents=True, exist_ok=True)
    (pkg_dir / "Move.toml").write_text(f'[package]\nname = "{pkg_name}"\n', encoding="utf-8")
    move_file = src_dir / "core.move"
    move_file.write_text(move_src, encoding="utf-8")

    structs, funcs = MoveAstParser.parse_file(str(move_file), pkg_name)
    pinfo = MovePackageInfo(
        name=pkg_name,
        root_path=str(pkg_dir),
        version=version,
        upgraded_from=upgraded_from,
    )
    pinfo.structs.update(structs)
    for fn in funcs:
        pinfo.modules.setdefault(fn.module, []).append(fn)
    return pinfo


def test_clean_schema_creation_and_idempotent_reinit(tmp_path: Path) -> None:
    """1. Clean schema creation + idempotent re-init on real Kùzu 0.11.3 produces 0 errors."""
    db_path = tmp_path / "movy_engine" / "kuzu_l2_db"

    with KuzuL2Graph(db_path=str(db_path)) as g1:
        assert g1.ensure_open(read_only=False) is True
        assert g1.schema_valid is True
        assert g1.schema_errors == []
        assert g1.last_populate_errors == []
        nodes, edges = g1.get_counts()
        assert (nodes, edges) == (0, 0)

    # Idempotent reopen in RW mode + RO mode
    with KuzuL2Graph(db_path=str(db_path)) as g2:
        assert g2.ensure_open(read_only=False) is True
        assert g2.schema_valid is True
        assert g2.schema_errors == []
        assert g2.last_populate_errors == []

    with KuzuL2Graph(db_path=str(db_path)) as g3:
        assert g3.ensure_open(read_only=True) is True
        assert g3.read_only is True
        assert g3.schema_valid is True
        assert g3.schema_errors == []


def test_populate_cap_pk_dedup_oracles_and_w1_w10_vulnerable_hits(tmp_path: Path) -> None:
    """2 & 3 (vulnerable): 0 populate errors, 0 CapObject PK duplicates, reads_feed > 0, ALL W1-W10 hit with 0 errors."""
    pkg_v1 = _build_package_from_source(tmp_path, "defi_vuln_v1", VULNERABLE_MOVE_V1, version=1)
    pkg_v2 = _build_package_from_source(
        tmp_path,
        "defi_vuln_v2",
        "module defi::v2_stub { public fun noop() {} }",
        version=2,
        upgraded_from="defi_vuln_v1",
    )

    assert normalize_cap_type("&ProtocolFeeCollectCap") == "ProtocolFeeCollectCap"
    assert normalize_cap_type("&mut AdminCap") == "AdminCap"
    assert normalize_cap_type("AdminCap") == "AdminCap"

    db_path = tmp_path / "kuzu_l2_vuln"
    with KuzuL2Graph(db_path=str(db_path)) as g:
        assert g.ensure_open(read_only=False) is True
        assert g.schema_valid is True

        # First populate
        g.populate([pkg_v1, pkg_v2])
        assert g.last_populate_errors == [], f"Unexpected populate errors: {g.last_populate_errors}"

        nodes_1, edges_1 = g.get_counts()
        breakdown_1 = g.get_edge_breakdown()
        assert nodes_1 > 0
        assert edges_1 == sum(breakdown_1.values())
        assert breakdown_1["reads_feed"] > 0
        assert breakdown_1["writes_shared"] > 0
        assert breakdown_1["takes_cap"] > 0
        assert breakdown_1["checks_sender"] > 0
        assert breakdown_1["pinned_to"] > 0
        assert breakdown_1["wraps_object"] > 0
        assert breakdown_1["upgraded_from"] == 1
        assert breakdown_1["CONTAINS"] >= 11

        # Second idempotent populate (must yield 0 errors and identical counts, 0 duplicate PKs)
        g.populate([pkg_v1, pkg_v2])
        assert g.last_populate_errors == []
        nodes_2, edges_2 = g.get_counts()
        assert (nodes_2, edges_2) == (nodes_1, edges_1)

        # Verify ALL 10 queries W1..W10 execute with 0 errors and real hits
        w_res = g.run_queries_w1_w10()
        assert w_res["query_errors"] == {}, f"Unexpected W1-W10 query errors: {w_res['query_errors']}"
        for wk in ALL_W_KEYS:
            assert wk in w_res
            assert w_res[wk]["error"] is None
            assert w_res[wk]["hit_count"] > 0, f"Expected vulnerable hit for {wk}, got {w_res[wk]}"
        w11 = w_res["W11_PUBLIC_PACKAGE_ENTRY"]
        assert w11["error"] is None
        assert w11["evidence_class"] == "static_structural_hint"
        assert w11["hit_count"] > 0
        assert len(w11["hits"]) == w11["hit_count"]

        # Verify Gate B dual-witness filter produces > 0 candidates on vulnerable fixture
        arith_findings = MoveArithmeticPreFilter.audit_package(pkg_v1)
        assert len(arith_findings) > 0
        gate_b = DualWitnessBayesFilter.filter_candidates(w_res, arith_findings)
        assert len(gate_b) > 0


def test_more_than_fifty_w2_w11_rows_reach_target_index_and_gate_b(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The full target-specific L2 result, not an arbitrary first-page sample, feeds SHM/Gate B."""
    monkeypatch.setattr("scripts.shadow_movy_l0_l9_engine.KUZU_QUERY_PAGE_ROWS", 50)
    old = _build_package_from_source(
        tmp_path,
        "many_old",
        "module defi::many {\n"
        + "\n".join(
            f"public fun swap_{i:03d}(pool: &mut Pool) {{ pool.reserve_a = pool.reserve_a + 1; }}"
            for i in reversed(range(61))
        )
        + "\n}",
    )
    new = _build_package_from_source(
        tmp_path, "many_new", "module defi::new { public fun noop() {} }",
        version=2, upgraded_from="many_old",
    )
    with KuzuL2Graph(db_path=str(tmp_path / "many_l2")) as graph:
        assert graph.ensure_open(read_only=False)
        graph.populate([old, new])
        assert graph.last_populate_errors == []
        first = graph.run_queries_w1_w10()
        second = graph.run_queries_w1_w10()
        assert first["query_errors"] == second["query_errors"] == {}
        for key in ("W2_VERSION_SKEW", "W11_PUBLIC_PACKAGE_ENTRY"):
            assert first[key]["error"] is None
            assert first[key]["hit_count"] >= 61
            assert len(first[key]["hits"]) == 50
            assert first[key]["hits_truncated"] is True
            assert first[key]["hits"] == second[key]["hits"] == sorted(first[key]["hits"])
        assert first["W11_PUBLIC_PACKAGE_ENTRY"]["evidence_class"] == "static_structural_hint"

        engine = MovyOfflineEngine(
            workdir=str(tmp_path / "work"),
            kuzu_db_path=str(tmp_path / "many_l2"),
            shm_dir=str(tmp_path / "ipc"),
            search_paths=[],
            run_movy_campaigns=False,
        )
        target_id = f"many_old::many::swap_060"
        assert DualWitnessBayesFilter.filter_candidates(
            first, [{"target": target_id, "rule": "P8"}]
        ) == []
        candidates = DualWitnessBayesFilter.filter_candidates(
            first, [{"target": target_id, "rule": "P8"}], graph=graph
        )
        assert any(c["target"] == target_id and c["witness_1_graph_path"] == "W2_VERSION_SKEW" for c in candidates)
        assert all(c["independent_witnesses"] is False and c["meets_gate_b"] is False for c in candidates)
        # A bounded hit page without an authoritative continuation is incomplete;
        # Gate B must fail closed rather than infer absence from omitted hits.
        incomplete = {key: dict(value) for key, value in first.items() if isinstance(value, dict)}
        incomplete["W2_VERSION_SKEW"]["query_complete"] = False
        assert DualWitnessBayesFilter.filter_candidates(
            incomplete, [{"target": target_id, "rule": "P8"}], graph=None
        ) == []
    # Closing the writer before the read-only projection is required by Kuzu.
    index = engine._build_w1_w10_index_payload(first, "fixture-digest")
    assert index["stats"]["index_complete"] is True
    assert len(json.dumps(index, indent=2).encode()) <= KUZU_INDEX_MAX_BYTES
    assert any("swap_060" in str(entry) and "W2_VERSION_SKEW" in str(entry)
               for entry in index["entries"])



def test_large_query_stream_bounded_report_full_late_target_and_overflow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Hundreds of real Kuzu rows: pages stay small; full index or explicit overflow."""
    monkeypatch.setattr("scripts.shadow_movy_l0_l9_engine.KUZU_QUERY_PAGE_ROWS", 50)
    count = 401
    old = _build_package_from_source(
        tmp_path, "stress_old", "module defi::stress {\n" + "\n".join(
            f"public fun swap_{i:04d}(pool: &mut Pool) {{ pool.reserve_a = pool.reserve_a + 1; }}"
            for i in reversed(range(count))
        ) + "\n}",
    )
    new = _build_package_from_source(
        tmp_path, "stress_new", "module defi::new { public fun noop() {} }",
        version=2, upgraded_from="stress_old",
    )
    db_path = tmp_path / "stress_l2"
    with KuzuL2Graph(db_path=str(db_path)) as graph:
        assert graph.ensure_open(read_only=False)
        graph.populate([old, new])
        assert graph.last_populate_errors == []
        result = graph.run_queries_w1_w10()
        assert result["query_errors"] == {}
        for qid in ("W1_UNCHECKED_SHARED_OBJECT", "W2_VERSION_SKEW", "W11_PUBLIC_PACKAGE_ENTRY"):
            assert result[qid]["hit_count"] >= count
            assert result[qid]["hits_truncated"] is True
            assert len(result[qid]["hits"]) == result[qid]["hits_page_size"] == 50
        assert len(json.dumps(result).encode("utf-8")) < 70_000
        target = f"stress_old::stress::swap_{count - 1:04d}"
        assert not any(target == row[0] for row in result["W2_VERSION_SKEW"]["hits"])
        candidates = DualWitnessBayesFilter.filter_candidates(
            result, [{"target": target, "rule": "P8"}], graph=graph
        )
        assert any(c["target"] == target and c["witness_1_graph_path"] == "W2_VERSION_SKEW"
                   for c in candidates)

    engine = MovyOfflineEngine(
        workdir=str(tmp_path / "work"), kuzu_db_path=str(db_path),
        shm_dir=str(tmp_path / "ipc"), search_paths=[], run_movy_campaigns=False,
    )
    index = engine._build_w1_w10_index_payload(result, "stress-digest")
    assert index["stats"]["total_hits"] >= count
    assert index["stats"]["targets_indexed"] >= count
    assert len(index["entries"]) <= KUZU_INDEX_MAX_TARGETS
    assert len(json.dumps(index, indent=2).encode("utf-8")) <= KUZU_INDEX_MAX_BYTES
    assert any(entry["target"] == target for entry in index["entries"])

    engine._publish_complete_index(result, "stress-digest")
    index_file = Path(engine.kuzu_w1_w10_index_json)
    assert index_file.exists()
    import scripts.shadow_movy_l0_l9_engine as producer
    monkeypatch.setattr(producer, "KUZU_INDEX_MAX_BYTES", 60_000)
    with pytest.raises(ValueError, match="overflow"):
        engine._publish_complete_index(result, "stress-digest")
    assert not index_file.exists(), "stale complete index must be removed on overflow"


@pytest.mark.parametrize("failure", ["overflow", "query_error", "index_write", "summary_write"])
def test_ipc_failure_withdraws_stale_index_and_never_claims_completeness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str,
) -> None:
    """All files are isolated tmp IPC; a prior corpus must never masquerade as current."""
    engine = MovyOfflineEngine(
        workdir=str(tmp_path / "work"), kuzu_db_path=str(tmp_path / "unused_db"),
        shm_dir=str(tmp_path / "ipc"), search_paths=[], run_movy_campaigns=False,
    )
    index_path = Path(engine.kuzu_w1_w10_index_json)
    summary_path = Path(engine.kuzu_summary_json)
    index_path.write_text(json.dumps({"corpus_sha256": "old", "stats": {"index_complete": True}}))
    summary_path.write_text(json.dumps({"corpus_sha256": "old", "kuzu_index_complete": True}))
    report = {
        "corpus_sha256": "new", "kuzu_schema_valid": True,
        "w_queries": {"query_errors": {}},
        "gate_d_circuit_breaker": {"status": "UNKNOWN", "is_tripped": False},
    }
    if failure == "query_error":
        report["w_queries"]["query_errors"] = {"W2": "read-only failure"}
    elif failure == "overflow":
        monkeypatch.setattr(engine, "_build_w1_w10_index_payload",
                            lambda *_: (_ for _ in ()).throw(ValueError("overflow")))
    else:
        monkeypatch.setattr(engine, "_build_w1_w10_index_payload",
                            lambda *_: {"corpus_sha256": "new", "stats": {"index_complete": True}})
        original_write = engine._atomic_write_json
        failing_path = index_path if failure == "index_write" else summary_path

        def fail_selected(path, payload):
            if Path(path) == failing_path:
                raise OSError("injected atomic write failure")
            original_write(path, payload)

        monkeypatch.setattr(engine, "_atomic_write_json", fail_selected)

    if failure == "summary_write":
        with pytest.raises(OSError, match="injected"):
            engine.export_ipc_telemetry(report, 0, 0, 0, 0, 0)
        assert not summary_path.exists()
        status = json.loads(Path(engine.movy_status_json).read_text())
        assert status["status"] == "DEGRADED"
        assert status["kuzu_index_complete"] is False
    else:
        engine.export_ipc_telemetry(report, 0, 0, 0, 0, 0)
        published = json.loads(summary_path.read_text())
        assert published["corpus_sha256"] == "new"
        assert published["kuzu_index_complete"] is False
        assert published["kuzu_index_error"]
        status = json.loads(Path(engine.movy_status_json).read_text())
        assert status["status"] == "DEGRADED"
        assert status["kuzu_index_complete"] is False
    assert not index_path.exists()


@pytest.mark.parametrize("declared_count", [0, 1, 2])
def test_gate_b_rejects_untruncated_but_incomplete_w_query(declared_count: int) -> None:
    result = {"hits": [["late_target", "new", "old", "pool"]],
              "hit_count": declared_count, "hits_truncated": False,
              "error": None, "cypher": "MATCH (f:Function) RETURN f.id;"}
    partial = {key: dict(result) for key in (
        "W1_UNCHECKED_SHARED_OBJECT", "W2_VERSION_SKEW", "W3_ROUNDING_FARM",
        "W4_LAG_WINDOW_BREAKER", "W5_SHARE_INFLATION", "W6_CAPABILITY_LEAK",
        "W7_SPONSORED_TX_ASSUMPTION", "W8_TYPE_CONFUSION",
        "W9_DYNAMIC_FIELD_COLLISION", "W10_OBJECT_WRAPPING_UNVERIFIED",
        "W11_PUBLIC_PACKAGE_ENTRY",
    )}
    findings = [{"target": "late_target", "rule": "P8"}]
    assert DualWitnessBayesFilter.filter_candidates(partial, findings) == []


def test_idle_recovery_failure_invalidates_previous_complete_index_and_status(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    engine = MovyOfflineEngine(
        workdir=str(tmp_path / "work"), kuzu_db_path=str(tmp_path / "l2"),
        shm_dir=str(tmp_path / "ipc"), search_paths=[], run_movy_campaigns=False,
    )
    current_digest, _move_files, _artifacts = engine.compute_corpus_sha256([])
    engine._save_state({"corpus_sha256": current_digest, "schema_valid": True})
    Path(engine.kuzu_summary_json).write_text(json.dumps({"corpus_sha256": current_digest, "kuzu_index_complete": True}))
    Path(engine.kuzu_w1_w10_index_json).write_text(json.dumps({"schema_version": 2, "corpus_sha256": current_digest, "stats": {"index_complete": True}}))
    monkeypatch.setattr(engine, "_read_only_snapshot_from_live_db", lambda: (_ for _ in ()).throw(RuntimeError("injected RO error")))
    result = engine.execute_full_cycle()
    assert result["status"] == "DEGRADED"
    assert result["kuzu_index_complete"] is False
    assert not Path(engine.kuzu_w1_w10_index_json).exists()
    assert not Path(engine.kuzu_summary_json).exists()
    status = json.loads(Path(engine.movy_status_json).read_text(encoding="utf-8"))
    assert status["status"] == "DEGRADED"
    assert status["kuzu_index_complete"] is False



def test_w1_w10_and_gate_b_clean_on_safe_patched_fixture(tmp_path: Path) -> None:
    """3 (safe/patched) & 5: All W1-W10 return [] with query_errors == {} and Gate B == 0 on patched fixture."""
    pkg_safe_v1 = _build_package_from_source(tmp_path, "defi_safe_v1", SAFE_PATCHED_MOVE_V1, version=1)
    pkg_safe_v2 = _build_package_from_source(
        tmp_path,
        "defi_safe_v2",
        "module defi::safe_v2 { public fun noop() {} }",
        version=2,
        upgraded_from="defi_safe_v1",
    )

    db_path = tmp_path / "kuzu_l2_safe"
    with KuzuL2Graph(db_path=str(db_path)) as g:
        assert g.ensure_open(read_only=False) is True
        g.populate([pkg_safe_v1, pkg_safe_v2])
        assert g.last_populate_errors == []

        breakdown = g.get_edge_breakdown()
        assert breakdown["reads_feed"] > 0
        assert breakdown["writes_shared"] > 0
        assert breakdown["guards"] > 0
        assert breakdown["takes_cap"] > 0
        assert breakdown["checks_sender"] > 0
        assert breakdown["pinned_to"] > 0
        assert breakdown["wraps_object"] > 0
        assert breakdown["upgraded_from"] == 1

        w_res = g.run_queries_w1_w10()
        assert w_res["query_errors"] == {}
        for wk in ALL_W_KEYS:
            assert w_res[wk]["error"] is None
            assert w_res[wk]["hit_count"] == 0, f"Expected 0 hits for safe fixture on {wk}, got {w_res[wk]}"
            assert w_res[wk]["hits"] == []
        # W11 is a syntax/visibility index, not a vulnerability signal.
        assert w_res["W11_PUBLIC_PACKAGE_ENTRY"]["error"] is None
        assert w_res["W11_PUBLIC_PACKAGE_ENTRY"]["evidence_class"] == "static_structural_hint"

        arith_findings = MoveArithmeticPreFilter.audit_package(pkg_safe_v1)
        gate_b = DualWitnessBayesFilter.filter_candidates(w_res, arith_findings)
        assert len(gate_b) == 0


def test_schema_drift_detection_on_legacy_kuzu_cpg_collision(tmp_path: Path, capsys) -> None:
    """4. Opening against legacy kuzu_cpg.db-style colliding REL tables detects drift explicitly instead of silent 0 hits."""
    legacy_db_path = tmp_path / "colliding_kuzu_l2_db"

    # Build a legacy kuzu_cpg.db-style database with uppercase colliding REL tables & legacy edges
    db = kuzu.Database(str(legacy_db_path))
    conn = kuzu.Connection(db)
    try:
        conn.execute("CREATE NODE TABLE FunctionNode(id STRING, PRIMARY KEY(id));")
        conn.execute("CREATE NODE TABLE SharedObjectNode(id STRING, PRIMARY KEY(id));")
        conn.execute("CREATE NODE TABLE ProtocolNode(id STRING, PRIMARY KEY(id));")
        conn.execute("CREATE NODE TABLE ExecutionNode(id STRING, PRIMARY KEY(id));")
        conn.execute(
            "CREATE REL TABLE WRITES_SHARED(FROM FunctionNode TO SharedObjectNode, source_revision STRING, package_digest STRING);"
        )
        conn.execute(
            "CREATE REL TABLE READS_FEED(FROM FunctionNode TO SharedObjectNode, source_revision STRING, package_digest STRING);"
        )
        conn.execute(
            "CREATE REL TABLE GUARDS(FROM FunctionNode TO FunctionNode, source_revision STRING, package_digest STRING);"
        )
        conn.execute(
            "CREATE REL TABLE UPGRADED_FROM(FROM ProtocolNode TO ProtocolNode, source_revision STRING, package_digest STRING);"
        )
        conn.execute(
            "CREATE REL TABLE PINNED_TO(FROM ExecutionNode TO ProtocolNode, source_revision STRING, package_digest STRING);"
        )
        conn.execute(
            "CREATE REL TABLE TAKES_CAP(FROM FunctionNode TO SharedObjectNode, source_revision STRING, package_digest STRING);"
        )
        conn.execute(
            "CREATE REL TABLE CHECKS_SENDER(FROM FunctionNode TO FunctionNode, source_revision STRING, package_digest STRING);"
        )
        conn.execute(
            "CREATE REL TABLE WRAPS_OBJECT(FROM SharedObjectNode TO SharedObjectNode, source_revision STRING, package_digest STRING);"
        )
        # Insert real legacy edges so we can verify get_counts() does NOT falsely add them as L2 edges
        conn.execute("CREATE (:FunctionNode {id: 'legacy_fn_1'});")
        conn.execute("CREATE (:SharedObjectNode {id: 'legacy_obj_1'});")
        conn.execute(
            "MATCH (f:FunctionNode {id: 'legacy_fn_1'}), (o:SharedObjectNode {id: 'legacy_obj_1'}) "
            "CREATE (f)-[:WRITES_SHARED {source_revision: 'rev1', package_digest: 'dig1'}]->(o);"
        )
        conn.execute(
            "MATCH (f:FunctionNode {id: 'legacy_fn_1'}), (o:SharedObjectNode {id: 'legacy_obj_1'}) "
            "CREATE (f)-[:READS_FEED {source_revision: 'rev1', package_digest: 'dig1'}]->(o);"
        )
    finally:
        conn.close()
        db.close()

    pkg_v1 = _build_package_from_source(tmp_path, "defi_vuln_v1", VULNERABLE_MOVE_V1, version=1)

    with KuzuL2Graph(db_path=str(legacy_db_path)) as g:
        assert g.ensure_open(read_only=False) is True
        assert g.schema_valid is False
        assert len(g.schema_errors) >= 8
        assert any("WRITES_SHARED" in err for err in g.schema_errors)
        assert any("df_key_type" in err for err in g.schema_errors)

        # Must refuse silent 0-edge populate corruption
        g.populate([pkg_v1])
        assert any("schema_drift" in err for err in g.last_populate_errors)

        # Must NOT silently count legacy kuzu_cpg edges as L2 edges
        _nodes, l2_edges = g.get_counts()
        assert l2_edges == 0
        assert g.get_edge_breakdown() == {k: 0 for k in EXPECTED_L2_REL_SCHEMAS}

        # Must report explicit SchemaDriftError in query_errors for all W1-W10 queries
        w_res = g.run_queries_w1_w10()
        assert len(w_res["query_errors"]) == 10
        for wk in ALL_W_KEYS:
            assert wk in w_res["query_errors"]
            assert "SchemaDriftError" in w_res["query_errors"][wk]
            assert w_res[wk]["error"] is not None

        captured = capsys.readouterr()
        assert "Schema Drift ERROR" in captured.err


def test_full_engine_cycle_ipc_telemetry_and_target_filtering(tmp_path: Path) -> None:
    """5 & Bug 4: End-to-end MovyOfflineEngine cycle writes accurate kuzu_l2_summary.json & filters *_defensive_audit."""
    targets_root = tmp_path / "move_targets"
    _build_package_from_source(targets_root, "prod_vuln_v1", VULNERABLE_MOVE_V1, version=1)
    _build_package_from_source(
        targets_root,
        "prod_vuln_v2",
        "module defi::prod_v2 { public fun noop() {} }",
        version=2,
    )
    _build_package_from_source(targets_root, "navi_prime_defensive_audit", SAFE_PATCHED_MOVE_V1, version=1)

    workdir = tmp_path / "movy_engine"
    shm_dir = tmp_path / "shadow_ipc"

    # Default discovery must skip *_defensive_audit
    engine = MovyOfflineEngine(
        workdir=str(workdir),
        shm_dir=str(shm_dir),
        search_paths=[str(targets_root)],
        include_defensive_audit=False,
        run_movy_campaigns=False,
    )
    discovered = [os.path.basename(p) for p in engine.discover_packages()]
    assert "prod_vuln_v1" in discovered
    assert "prod_vuln_v2" in discovered
    assert "navi_prime_defensive_audit" not in discovered

    # Explicit test flag includes *_defensive_audit
    discovered_with_audit = [
        os.path.basename(p) for p in engine.discover_packages(include_defensive_audit=True)
    ]
    assert "navi_prime_defensive_audit" in discovered_with_audit

    # Execute full cycle on vulnerable production packages
    report = engine.execute_full_cycle()
    assert report["kuzu_schema_valid"] is True
    assert report["kuzu_schema_errors"] == []
    assert report["kuzu_populate_errors_count"] == 0
    assert report["query_errors"] == {}
    assert len(report["gate_b_verified_candidates"]) > 0
    assert report["kuzu_edge_breakdown"]["reads_feed"] > 0
    assert report["kuzu_edges"] == sum(report["kuzu_edge_breakdown"].values())

    kuzu_summary = json.loads((shm_dir / "kuzu_l2_summary.json").read_text(encoding="utf-8"))
    assert kuzu_summary["schema_valid"] is True
    assert kuzu_summary["query_errors"] == {}
    assert kuzu_summary["edges"] == report["kuzu_edges"]
    assert kuzu_summary["edge_counts"]["reads_feed"] > 0
    for wk in ALL_W_KEYS:
        assert kuzu_summary["w1_w10_breakdown"][wk] > 0

    status_summary = json.loads((shm_dir / "movy_l0_l9_status.json").read_text(encoding="utf-8"))
    assert status_summary["status"] == "ONLINE"
    assert status_summary["kuzu_query_errors_count"] == 0
    assert status_summary["gate_b_verified_count"] == len(report["gate_b_verified_candidates"])
    assert status_summary["gate_b_bayes_precision"] is None
    assert status_summary["gate_d_status"] == "UNKNOWN_NO_LIVE_PROBE"
    assert status_summary["gate_d_telemetry_available"] is False

    # Verify lock-free W1-W10 JSON index published cleanly (Rust kuzu_cache.rs contract)
    w_index_path = shm_dir / "kuzu_l2_w1_w10_index.json"
    assert w_index_path.is_file()
    w_index = json.loads(w_index_path.read_text(encoding="utf-8"))
    assert w_index["corpus_sha256"] == report["corpus_sha256"]
    assert isinstance(w_index["db_mtime"], float)
    assert "vulnerable_core::swap_wad" in w_index["by_target"]
    assert "swap_wad" in w_index["by_target"]
    assert len(w_index["by_target"]["vulnerable_core::swap_wad"]["hints"]) >= 1
    assert len(w_index["by_target"]["swap_wad"]["findings"]) >= 1

    # Verify staging DB & WAL artifacts cleaned up (0 idle locks / 0 .wal leftovers)
    assert not (workdir / "kuzu_l2_db.staging").exists()
    assert not (workdir / "kuzu_l2_db.wal").exists()
    assert (workdir / "kuzu_l2_state.json").is_file()


def test_hash_delta_gated_idle_skip_ro_index_recovery_and_zero_mocks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Paket B: Unchanged corpus skips MoveAstParser & RW populate; missing SHM index recovers RO; zero mocks."""
    from scripts.shadow_movy_l0_l9_engine import GateDCircuitBreakerMonitor

    targets_root = tmp_path / "move_targets"
    _build_package_from_source(targets_root, "prod_vuln_v1", VULNERABLE_MOVE_V1, version=1)
    _build_package_from_source(
        targets_root,
        "prod_vuln_v2",
        "module defi::prod_v2 { public fun noop() {} }",
        version=2,
    )

    # Create mockable native Movy bytecode graph artifacts for zero-redundancy harvesting
    harvest_dir = tmp_path / "movy_runs" / "cetus" / "output_latest"
    harvest_dir.mkdir(parents=True, exist_ok=True)
    internal_graph_json = harvest_dir / "movy_internal_graph.json"
    internal_graph_json.write_text(
        json.dumps({
            "package": "harvested_bytecode_pkg",
            "shared_objects": [{"name": "HarvestedPool"}],
            "cap_objects": [{"name": "HarvestedAdminCap"}],
            "functions": [{"module": "router", "name": "swap_harvested", "visibility": "public"}],
        }),
        encoding="utf-8",
    )
    sa_json = harvest_dir / "static_analysis.json"
    sa_json.write_text(
        json.dumps({"detectors": {"precision_loss": [{"fn": "swap_harvested"}]}}),
        encoding="utf-8",
    )

    workdir = tmp_path / "movy_engine"
    shm_dir = tmp_path / "shadow_ipc"

    engine = MovyOfflineEngine(
        workdir=str(workdir),
        ipc_dir=str(shm_dir),
        search_paths=[str(targets_root)],
        include_defensive_audit=False,
        run_movy_campaigns=False,
        harvest_artifact_paths=[str(internal_graph_json), str(sa_json)],
    )

    # Cycle 1: builds via atomic staging-swap + harvests bytecode graph
    rep1 = engine.execute_full_cycle()
    assert rep1["ingest_skipped_unchanged"] is False
    assert rep1["harvest_stats"]["artifacts_scanned"] == 2
    assert rep1["harvest_stats"]["internal_graph_functions"] == 1
    assert rep1["harvested_static_detectors_count"] == 1

    # Verify Gate B same-source echo honesty & zero hardcoded L2 defaults
    for cand in rep1["gate_b_verified_candidates"]:
        assert cand["same_source_echo"] is True
        assert cand["independent_witnesses"] is False
        assert cand["bayes_precision"] is None
        assert cand["meets_gate_b"] is False

    # Verify Gate D honest no-probe behavior vs live probe behavior
    cb = GateDCircuitBreakerMonitor()
    no_probe = cb.evaluate_state()
    assert no_probe["status"] == "UNKNOWN_NO_LIVE_PROBE"
    assert no_probe["telemetry_available"] is False
    assert no_probe["is_tripped"] is False
    assert no_probe["metrics"] == {}

    live_tripped = cb.evaluate_state({"measured_tvl_drop_bps": 650})
    assert live_tripped["status"] == "CIRCUIT_BREAKER_ACTIVE"
    assert live_tripped["telemetry_available"] is True
    assert live_tripped["is_tripped"] is True

    # Verify zero synthetic L2 defaults (breaker_cap == 0, tau_keeper == 0, staleness == 0 when absent)
    with KuzuL2Graph(db_path=str(workdir / "kuzu_l2_db")) as ro_g:
        assert ro_g.ensure_open(read_only=True) is True
        _c, rows_so = ro_g._fetch_all("MATCH (o:SharedObject) RETURN o.breaker_cap;")
        assert all(int(r[0]) == 0 for r in rows_so)
        _c, rows_ora = ro_g._fetch_all("MATCH (o:Oracle) RETURN o.tau_keeper, o.staleness_window_ms;")
        assert all(int(r[0]) == 0 and int(r[1]) == 0 for r in rows_ora)

    # Cycle 2 (unchanged corpus): MUST skip MoveAstParser AND RW populate()
    monkeypatch.setattr(MoveAstParser, "parse_file", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("MoveAstParser should be skipped on unchanged hash")))
    monkeypatch.setattr(KuzuL2Graph, "populate", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("RW populate() should be skipped on unchanged hash")))

    # Delete SHM index to prove RO recovery without RW lock
    (shm_dir / "kuzu_l2_w1_w10_index.json").unlink()
    rep2 = engine.execute_full_cycle()
    assert rep2["ingest_skipped_unchanged"] is True
    assert rep2["corpus_sha256"] == rep1["corpus_sha256"]
    assert (shm_dir / "kuzu_l2_w1_w10_index.json").is_file()
    assert (shm_dir / "kuzu_l2_summary.json").is_file()


def test_env_configurable_rpc_checkpoint_and_clean_search_paths() -> None:
    """Bug 4: RPC & checkpoint defaults + env configurability + no hardcoded duplicate defensive_audit paths."""
    assert LOCAL_RPC == os.environ.get("SHADOW_PARALLAX_RPC", "http://127.0.0.1:9005")
    assert PINNED_CHECKPOINT == int(os.environ.get("SHADOW_PINNED_CHECKPOINT", "341905794"))
    assert len(PACKAGE_SEARCH_PATHS) == len(set(PACKAGE_SEARCH_PATHS)), "Duplicate entries in PACKAGE_SEARCH_PATHS"
    assert not any("navi_prime_defensive_audit" in p for p in PACKAGE_SEARCH_PATHS)

    # Verify env override in clean subprocess
    env = os.environ.copy()
    env["SHADOW_PARALLAX_RPC"] = "http://127.0.0.1:9999"
    env["SHADOW_PINNED_CHECKPOINT"] = "350000123"
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import json, scripts.shadow_movy_l0_l9_engine as m; "
                "print(json.dumps({'rpc': m.LOCAL_RPC, 'fork': m.SUI_FORK_RPC, 'cp': m.PINNED_CHECKPOINT}))"
            ),
        ],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    parsed = json.loads(proc.stdout.strip())
    assert parsed == {
        "rpc": "http://127.0.0.1:9999",
        "fork": "http://127.0.0.1:9999",
        "cp": 350000123,
    }


def test_pkg04_gate_b_bayes_threshold_09346_and_orthogonal_witness(tmp_path: Path) -> None:
    """PKG-04 (F-10): Gate B threshold >= 0.9346 matches round(0.934615..., 4) == 0.9346 when orthogonal witness exists."""
    pkg_v1 = _build_package_from_source(tmp_path, "gate_b_pkg_v1", VULNERABLE_MOVE_V1, version=1)
    db_path = tmp_path / "kuzu_gate_b"
    with KuzuL2Graph(db_path=str(db_path)) as g:
        assert g.ensure_open(read_only=False) is True
        g.populate([pkg_v1])
        w_res = g.run_queries_w1_w10()

    arith_findings = MoveArithmeticPreFilter.audit_package(pkg_v1)
    assert len(arith_findings) > 0
    assert round(DualWitnessBayesFilter.calculate_precision(), 4) == 0.9346

    # 1. Default same-source AST echo: independent_witnesses=False, meets_gate_b=False
    echo_cands = DualWitnessBayesFilter.filter_candidates(w_res, arith_findings, independent_witness=False)
    assert len(echo_cands) > 0
    assert all(
        c["same_source_echo"] is True
        and c["independent_witnesses"] is False
        and c["bayes_precision"] is None
        and c["meets_gate_b"] is False
        for c in echo_cands
    )

    # 2. Explicit independent_witness=True: precision == 0.9346 >= 0.9346 -> meets_gate_b=True
    indep_cands = DualWitnessBayesFilter.filter_candidates(w_res, arith_findings, independent_witness=True)
    assert len(indep_cands) > 0
    assert all(
        c["same_source_echo"] is False
        and c["independent_witnesses"] is True
        and c["bayes_precision"] == 0.9346
        and c["meets_gate_b"] is True
        for c in indep_cands
    )

    # 3. Per-candidate orthogonal verifier witness (e.g. SMT / Movy / Prover / Skry / Revela) on a specific candidate
    tagged_findings = [dict(mf) for mf in arith_findings]
    upgraded_target = tagged_findings[0]["target"]
    tagged_findings[0]["orthogonal_witness"] = "Z3_CVC5_SMT"
    mixed_cands = DualWitnessBayesFilter.filter_candidates(w_res, tagged_findings, independent_witness=False)
    matched_orth = [c for c in mixed_cands if c["target"] == upgraded_target and c["details"].get("orthogonal_witness") == "Z3_CVC5_SMT"]
    unmatched_echo = [c for c in mixed_cands if not c["details"].get("orthogonal_witness")]
    assert len(matched_orth) > 0
    assert all(
        c["independent_witnesses"] is True
        and c["same_source_echo"] is False
        and c["bayes_precision"] == 0.9346
        and c["meets_gate_b"] is True
        for c in matched_orth
    )
    assert all(c["independent_witnesses"] is False and c["meets_gate_b"] is False for c in unmatched_echo)


def test_pkg04_scheduler_gamma_095_penalize_arm_no_pull_increment_and_cognee_negative_penalty() -> None:
    """PKG-04 (F-11, F-12, F-13): gamma=0.95 unified, penalize_arm adjusts penalty_offset without pulls+=1, Cognee in [-0.40, -0.15]."""
    from src.sui_audit_workflow.memory_graph import CogneeFeedbackEngine, SophiaEpisodicMemory
    from src.sui_audit_workflow.scheduler import ToolArm, Ucb1Bandit
    from src.sui_audit_workflow.triplet_matrix_and_control import ContextualBanditScheduler

    bandit = Ucb1Bandit()
    ctx_bandit = ContextualBanditScheduler()
    assert bandit.gamma == pytest.approx(0.95)
    assert ctx_bandit.gamma == pytest.approx(0.95)

    for arm in ToolArm:
        bandit.update_reward(arm, 0.5)
    steps_before = bandit.total_steps
    pulls_before = bandit.arms[ToolArm.Z3_CVC5_SMT].pulls
    score_before = bandit.get_arm_ucb_score(ToolArm.Z3_CVC5_SMT)

    offset_1 = bandit.penalize_arm(ToolArm.Z3_CVC5_SMT, 0.15)
    assert offset_1 == pytest.approx(-0.15)
    assert bandit.total_steps == steps_before
    assert bandit.arms[ToolArm.Z3_CVC5_SMT].pulls == pulls_before
    assert bandit.get_arm_ucb_score(ToolArm.Z3_CVC5_SMT) == pytest.approx(score_before - 0.15)

    # Clamping to [-0.40, 0.0] without pull increment
    offset_2 = bandit.penalize_arm(ToolArm.Z3_CVC5_SMT, 0.95)
    assert offset_2 == pytest.approx(-0.40)
    assert bandit.total_steps == steps_before
    assert bandit.arms[ToolArm.Z3_CVC5_SMT].pulls == pulls_before

    # Cognee FP penalty normalized to negative [-0.40, -0.15] convention
    mem = SophiaEpisodicMemory(db_path=":memory:")
    cognee = CogneeFeedbackEngine(mem)
    r1 = cognee.load_ucb1_penalty_and_rules("PAT-NEG-01", is_false_positive=True, exec_id="EX-1")
    r2 = cognee.load_ucb1_penalty_and_rules("PAT-NEG-01", is_false_positive=True, exec_id="EX-2")
    r3 = cognee.load_ucb1_penalty_and_rules("PAT-NEG-01", is_false_positive=True, exec_id="EX-3")
    assert r1.status == "WATCHLIST" and r1.ucb1_penalty == pytest.approx(-0.15)
    assert r2.status == "WATCHLIST" and r2.ucb1_penalty == pytest.approx(-0.30)
    assert r3.status == "DEMOTED_IN_BANDIT" and r3.ucb1_penalty == pytest.approx(-0.40)
    assert -0.40 <= r1.ucb1_penalty <= -0.15
    assert -0.40 <= r2.ucb1_penalty <= -0.15
    assert -0.40 <= r3.ucb1_penalty <= -0.15


def test_pkg05_monetizer_ids_contains_f5_synchronized_with_diagram() -> None:
    """PKG-05 Part A (F-14): MONETIZER_IDS contains 'F5' instead of 'E1', matching DIAGRAM_MONETIZER_IDS_7."""
    from src.sui_audit_workflow.triplet_matrix_and_control import DIAGRAM_MONETIZER_IDS_7, MONETIZER_IDS, PRODUCER_IDS

    assert "F5" in MONETIZER_IDS
    assert "E1" not in MONETIZER_IDS
    assert MONETIZER_IDS == DIAGRAM_MONETIZER_IDS_7
    assert set(PRODUCER_IDS).isdisjoint(set(MONETIZER_IDS))


def test_pkg06_move_lock_and_module_stem_overlap_populate_upgraded_from_w2_and_graphnosis_cascade(tmp_path: Path) -> None:
    """PKG-06 (F-05): Move.lock/Move.toml & module-stem overlap populate upgraded_from, fire W2_VERSION_SKEW, and trigger Graphnosis cascade."""
    from edge_memory.graphnosis_engine import AssertionStatus, GraphnosisEngine
    from scripts.shadow_movy_l0_l9_engine import resolve_package_upgrades

    # 1. Pair connected via Move.lock original-published-id / latest-published-id (without *_v1 / *_v2 naming)
    pkg_old = _build_package_from_source(tmp_path, "cetus_pool_origin", VULNERABLE_MOVE_V1, version=1)
    (Path(pkg_old.root_path) / "Move.toml").write_text(
        '[package]\nname = "cetus_pool_origin"\npublished-at = "0x1111aaaa"\n',
        encoding="utf-8",
    )
    pkg_new = _build_package_from_source(
        tmp_path,
        "cetus_pool_upgraded",
        "module defi::vulnerable_core { public fun noop_after_upgrade() {} }",
        version=1,
        upgraded_from=None,
    )
    (Path(pkg_new.root_path) / "Move.lock").write_text(
        '[move]\nversion = 3\n\n[env.mainnet]\noriginal-published-id = "0x1111aaaa"\n'
        'latest-published-id = "0x2222bbbb"\npublished-version = "2"\n',
        encoding="utf-8",
    )

    # 2. Pair connected purely via module-stem overlap + version skew (without Move.lock IDs or *_v1/*_v2 suffix)
    pkg_stem_old = _build_package_from_source(tmp_path, "navi_lending_base", VULNERABLE_MOVE_V1, version=1)
    pkg_stem_new = _build_package_from_source(
        tmp_path,
        "navi_lending_next",
        "module defi::vulnerable_core { public fun next_entry() {} }",
        version=2,
        upgraded_from=None,
    )

    resolved = resolve_package_upgrades([pkg_old, pkg_new, pkg_stem_old, pkg_stem_new])
    assert pkg_new.upgraded_from == "cetus_pool_origin"
    assert pkg_new.version == 2
    assert pkg_stem_new.upgraded_from == "navi_lending_base"
    assert ("cetus_pool_upgraded", "cetus_pool_origin") in resolved
    assert ("navi_lending_next", "navi_lending_base") in resolved

    # Prepare GraphnosisEngine with an active CONFIRMED assertion on cetus_pool_origin
    gai_engine = GraphnosisEngine(file_path=str(tmp_path / "graphnosis.gai"))
    gai_engine.add_node("cetus_pool_origin", kind="Package", label="cetus_pool_origin")
    gai_engine.create_assertion(
        assertion_id="ASSERT-V1-POOL",
        subject_node_id="cetus_pool_origin",
        invariant_rule="reserve_a * reserve_b >= k",
        initial_status=AssertionStatus.CONFIRMED,
    )

    db_path = tmp_path / "kuzu_l2_pkg06"
    with KuzuL2Graph(db_path=str(db_path), graphnosis_engine=gai_engine) as g:
        assert g.ensure_open(read_only=False) is True
        g.populate([pkg_old, pkg_new, pkg_stem_old, pkg_stem_new])
        assert g.last_populate_errors == []
        breakdown = g.get_edge_breakdown()
        assert breakdown["upgraded_from"] == 2

        w_res = g.run_queries_w1_w10()
        assert w_res["query_errors"] == {}
        assert w_res["W2_VERSION_SKEW"]["error"] is None
        assert w_res["W2_VERSION_SKEW"]["hit_count"] > 0
        w2_new_pkgs = {row[1] for row in w_res["W2_VERSION_SKEW"]["hits"]}
        assert "cetus_pool_upgraded" in w2_new_pkgs
        assert "navi_lending_next" in w2_new_pkgs

        # Verify GraphnosisEngine.trigger_upgrade_cascade fired and invalidated V1 assertion to STALE
        assert any(
            c["old_package"] == "cetus_pool_origin" and c["new_package"] == "cetus_pool_upgraded" and c["stale_count"] == 1
            for c in g.last_upgrade_cascades
        )
        assert gai_engine.assertions["ASSERT-V1-POOL"].status == AssertionStatus.STALE


def test_harvest_discovers_per_package_sqlite_read_only_and_deduplicates(tmp_path: Path, capsys) -> None:
    workdir = tmp_path / "work"
    data_dir = workdir / "data"
    export_dir = data_dir / "memory" / "movy_analysis"
    export_dir.mkdir(parents=True)
    canonical = data_dir / "movy_analysis.sqlite3"
    alpha = export_dir / "alpha-0123456789ab.sqlite3"
    beta = export_dir / "beta-fedcba987654.sqlite3"

    def create_repo_info_db(path: Path, package: str) -> None:
        with sqlite3.connect(path) as con:
            con.execute("CREATE TABLE function (name TEXT, args TEXT, relative_file_path TEXT)")
            con.execute(
                "INSERT INTO function VALUES (?, ?, ?)",
                (f"{package}::core::fn_{package}", "", f"{package}/sources/core.move"),
            )

    create_repo_info_db(canonical, "canonical")
    for writer_path in (alpha, beta):
        fixture_db(export_dir).rename(writer_path)
    before = {path: path.read_bytes() for path in (canonical, alpha, beta)}
    orphan_wal = Path(f"{export_dir / 'orphan.sqlite3'}-wal")
    orphan_shm = Path(f"{export_dir / 'orphan.sqlite3'}-shm")
    orphan_wal.write_bytes(b"orphan wal")
    orphan_shm.write_bytes(b"orphan shm")
    directory_db = export_dir / "directory.sqlite3"
    directory_db.mkdir()
    symlink = export_dir / "link.sqlite3"
    try:
        symlink.symlink_to(alpha)
    except OSError:
        symlink = None

    engine = MovyOfflineEngine(
        workdir=str(workdir),
        shm_dir=str(tmp_path / "ipc"),
        search_paths=[],
        run_movy_campaigns=False,
        harvest_artifact_paths=[str(alpha)],
    )
    artifacts = engine.discover_harvest_artifacts()
    expected = sorted(os.path.abspath(str(path)) for path in (canonical, alpha, beta))
    assert artifacts == expected
    assert len(artifacts) == len(set(artifacts)) == 3
    assert orphan_wal.as_posix() not in {Path(path).as_posix() for path in artifacts}
    assert orphan_shm.as_posix() not in {Path(path).as_posix() for path in artifacts}
    assert str(directory_db) not in artifacts
    if symlink is not None:
        assert str(symlink) not in artifacts

    harvested = engine.harvest_movy_bytecode_graphs()
    assert harvested["stats"]["artifacts_scanned"] == 3
    assert harvested["stats"]["sqlite_functions"] == 5
    assert harvested["stats"]["sqlite_structs"] == 2
    assert harvested["stats"]["sqlite_errors"] == []
    assert capsys.readouterr().err == ""
    alpha_digest = alpha.stem.rsplit("-", 1)[1]
    beta_digest = beta.stem.rsplit("-", 1)[1]
    alpha_ids = [
        fn.id
        for package in harvested["packages_by_name"].values()
        for functions in package.modules.values()
        for fn in functions
        if f"@{alpha_digest}::" in fn.id
    ]
    beta_ids = [
        fn.id
        for package in harvested["packages_by_name"].values()
        for functions in package.modules.values()
        for fn in functions
        if f"@{beta_digest}::" in fn.id
    ]
    assert len(alpha_ids) == len(set(alpha_ids)) == 2
    assert len(beta_ids) == len(set(beta_ids)) == 2
    assert all(not fn_id.startswith(f"{alpha.stem}__") for fn_id in alpha_ids)
    assert all(not fn_id.startswith(f"{beta.stem}__") for fn_id in beta_ids)
    assert {path: path.read_bytes() for path in before} == before


def test_harvest_discovery_uses_producer_memory_dir_and_analysis_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SHADOW_MOVY_ANALYSIS_DIR", raising=False)
    monkeypatch.delenv("SHADOW_MEMORY_DIR", raising=False)
    memory_dir = tmp_path / "service-memory"
    package_dir = tmp_path / "source" / "math"
    package_dir.mkdir(parents=True)
    args = parse_movy_pipeline_args(["--role", "vm2_analysis", "--memory-dir", str(memory_dir)])
    produced_db = export_repo_info_db_path(Path(args.memory_dir), package_dir)
    produced_db.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(produced_db) as con:
        con.execute("CREATE TABLE function (name TEXT, args TEXT, relative_file_path TEXT)")

    engine = MovyOfflineEngine(
        workdir=str(tmp_path / "isolated" / "engine"),
        shm_dir=str(tmp_path / "ipc"),
        search_paths=[],
        run_movy_campaigns=False,
        memory_dir=args.memory_dir,
        harvest_artifact_paths=[str(produced_db)],
    )
    assert engine.discover_harvest_artifacts() == [str(produced_db.resolve())]

    override_dir = tmp_path / "explicit-analysis-override"
    override_dir.mkdir()
    override_db = override_dir / "override-abcdef123456.sqlite3"
    with sqlite3.connect(override_db) as con:
        con.execute("CREATE TABLE function (name TEXT, args TEXT, relative_file_path TEXT)")
    symlink = override_dir / "link.sqlite3"
    try:
        symlink.symlink_to(override_db)
    except OSError:
        symlink = None
    monkeypatch.setenv("SHADOW_MOVY_ANALYSIS_DIR", str(override_dir))
    override_engine = MovyOfflineEngine(
        workdir=str(tmp_path / "other" / "engine"),
        shm_dir=str(tmp_path / "other-ipc"),
        search_paths=[],
        run_movy_campaigns=False,
    )
    assert override_engine.discover_harvest_artifacts() == [str(override_db.resolve())]
    if symlink is not None:
        assert str(symlink) not in override_engine.discover_harvest_artifacts()


def test_sqlite_ast_merge_merges_stubs_and_separates_same_basename_sources(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SHADOW_MOVY_ANALYSIS_DIR", raising=False)
    monkeypatch.delenv("SHADOW_MEMORY_DIR", raising=False)
    memory_dir = tmp_path / "producer-memory"
    package_specs = (
        (tmp_path / "source-a" / "math", "0xaaa"),
        (tmp_path / "source-b" / "math", "0xbbb"),
    )
    artifact_stems = []
    for package_dir, address in package_specs:
        sources = package_dir / "sources"
        sources.mkdir(parents=True)
        (package_dir / "Move.toml").write_text(
            f'[package]\nname = "math"\nversion = "1.0.0"\npublished-at = "{address}"\n',
            encoding="utf-8",
        )
        (sources / "fixed.move").write_text(
            "module math::fixed { public fun mul(amount: u64): u64 { amount } }\n",
            encoding="utf-8",
        )
        db_path = export_repo_info_db_path(memory_dir, package_dir)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        artifact_stems.append(db_path.stem)
        with sqlite3.connect(db_path) as con:
            con.execute("CREATE TABLE contract (id INTEGER, name TEXT, relative_file_path TEXT)")
            con.execute("CREATE TABLE function (name TEXT, args TEXT, relative_file_path TEXT)")
            con.execute(
                "INSERT INTO contract VALUES (?, ?, ?)",
                (1, f"{address}::fixed", "math/sources/fixed.move"),
            )
            con.execute(
                "INSERT INTO function VALUES (?, ?, ?)",
                ("math::fixed::mul", "amount: u64", "math/sources/fixed.move"),
            )

    args = parse_movy_pipeline_args(["--role", "vm2_analysis", "--memory-dir", str(memory_dir)])
    engine = MovyOfflineEngine(
        workdir=str(tmp_path / "engine"),
        shm_dir=str(tmp_path / "merge-ipc"),
        search_paths=[str(package_dir.parent) for package_dir, _ in package_specs],
        run_movy_campaigns=False,
        memory_dir=args.memory_dir,
    )
    report = engine.execute_full_cycle()

    assert report["kuzu_schema_valid"] is True
    assert report["query_errors"] == {}
    assert report["packages_scanned"] == 2
    assert report["harvest_stats"]["artifacts_scanned"] == 2
    assert report["harvest_stats"]["sqlite_functions"] == 2
    expected = {f"math@{address}" for _, address in package_specs}
    assert {package.name for package in engine.packages} == expected
    all_ids = []
    for package in engine.packages:
        functions = package.modules["fixed"]
        assert len(functions) == 1, "SQLite stub must be replaced, not duplicated"
        function = functions[0]
        assert function.id == f"{package.name}::fixed::mul"
        assert function.pkg == package.name
        assert function.raw_body == "{ amount }"
        assert function.line_no == 1
        assert function.params == [("amount", "u64")]
        assert function.return_type == "u64"
        assert all(stem not in function.id for stem in artifact_stems)
        assert "__math" not in function.id
        all_ids.append(function.id)
    assert len(all_ids) == len(set(all_ids)) == 2


def test_global_identity_collision_and_address_qualified_sqlite_merge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SHADOW_MOVY_ANALYSIS_DIR", raising=False)
    monkeypatch.delenv("SHADOW_MEMORY_DIR", raising=False)
    memory_dir = tmp_path / "collision-memory"
    package_specs = (
        (tmp_path / "a" / "protocol", "0x1", "0x123"),
        (tmp_path / "b" / "protocol", "0x2", "protocol"),
        (tmp_path / "c" / "protocol@0x1", "0x3", "protocol@0x1"),
    )
    package_paths = []
    for package_dir, published_at, raw_package in package_specs:
        package_paths.append(str(package_dir))
        sources = package_dir / "sources"
        sources.mkdir(parents=True)
        (package_dir / "Move.toml").write_text(
            f'[package]\nname = "protocol"\npublished-at = "{published_at}"\n',
            encoding="utf-8",
        )
        (sources / "pool.move").write_text(
            "module pool::pool { public fun swap(amount: u64): u64 { amount } }\n",
            encoding="utf-8",
        )
        db_path = export_repo_info_db_path(memory_dir, package_dir)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(db_path) as con:
            con.execute("CREATE TABLE contract (id INTEGER, name TEXT, relative_file_path TEXT)")
            con.execute("CREATE TABLE function (name TEXT, args TEXT, relative_file_path TEXT)")
            con.execute(
                "INSERT INTO contract VALUES (?, ?, ?)",
                (1, "0x123::pool", ""),
            )
            con.execute(
                "INSERT INTO function VALUES (?, ?, ?)",
                (f"{raw_package}::pool::swap", "amount: u64", f"{package_dir.name}/sources/pool.move"),
            )

    context = MovyOfflineEngine._package_identity_context(package_paths)
    identities = list(context["identity_by_path"].values())
    assert len(identities) == len(set(identities)) == 3
    path_a = os.path.normcase(os.path.realpath(os.path.abspath(package_specs[0][0])))
    path_b = os.path.normcase(os.path.realpath(os.path.abspath(package_specs[1][0])))
    path_c = os.path.normcase(os.path.realpath(os.path.abspath(package_specs[2][0])))
    identity_a = context["identity_by_path"][path_a]
    identity_c = context["identity_by_path"][path_c]
    assert identity_a.startswith("protocol@0x1@")
    assert identity_c.startswith("protocol@0x1@")
    assert identity_a != identity_c
    assert context["identity_by_path"][path_b] == "protocol@0x2"
    assert identity_a.rsplit("@", 1)[1] == export_repo_info_db_path(
        memory_dir, package_specs[0][0]
    ).stem.rsplit("-", 1)[1]
    assert identity_c.rsplit("@", 1)[1] == export_repo_info_db_path(
        memory_dir, package_specs[2][0]
    ).stem.rsplit("-", 1)[1]

    engine = MovyOfflineEngine(
        workdir=str(tmp_path / "collision-engine"),
        shm_dir=str(tmp_path / "collision-ipc"),
        search_paths=[str(package_dir.parent) for package_dir, _, _ in package_specs],
        run_movy_campaigns=False,
        memory_dir=str(memory_dir),
    )
    report = engine.execute_full_cycle()
    assert report["kuzu_schema_valid"] is True
    assert report["query_errors"] == {}
    assert report["harvest_stats"]["sqlite_functions"] == 3
    assert {package.name for package in engine.packages} == set(identities)
    assert "0x123" not in {package.name for package in engine.packages}
    function_ids = []
    for package in engine.packages:
        functions = package.modules["pool"]
        assert len(functions) == 1
        function = functions[0]
        assert function.id == f"{package.name}::pool::swap"
        assert function.raw_body == "{ amount }"
        assert function.line_no == 1
        function_ids.append(function.id)
    assert len(function_ids) == len(set(function_ids)) == 3


def test_package_identity_collision_after_path_digest_fails_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import scripts.shadow_movy_l0_l9_engine as producer

    package_paths = []
    for parent in ("a", "b"):
        package_dir = tmp_path / parent / "protocol"
        package_dir.mkdir(parents=True)
        (package_dir / "Move.toml").write_text(
            '[package]\nname = "protocol"\npublished-at = "0x1"\n', encoding="utf-8"
        )
        package_paths.append(str(package_dir))

    class ConstantDigest:
        def __init__(self, _payload):
            pass

        def hexdigest(self):
            return "ab" * 32

    monkeypatch.setattr(producer.hashlib, "sha256", ConstantDigest)
    with pytest.raises(ValueError, match="Package identity collision"):
        producer.MovyOfflineEngine._package_identity_context(package_paths)


def test_mock_sqlite_package_is_rejected_before_artifact_digest_suffix(tmp_path: Path) -> None:
    export_dir = tmp_path / "movy_analysis"
    export_dir.mkdir()
    db_path = export_dir / "demo_mock-abcdef123456.sqlite3"
    with sqlite3.connect(db_path) as con:
        con.execute("CREATE TABLE contract (id INTEGER, name TEXT, relative_file_path TEXT)")
        con.execute("CREATE TABLE function (name TEXT, args TEXT, relative_file_path TEXT)")
        con.execute("CREATE TABLE move_struct (contract_id INTEGER, name TEXT, fields TEXT)")
        con.execute(
            "INSERT INTO contract VALUES (?, ?, ?)",
            (1, "demo_mock::pool", "demo_mock/sources/pool.move"),
        )
        con.execute(
            "INSERT INTO function VALUES (?, ?, ?)",
            ("demo_mock::pool::swap", "", "demo_mock/sources/pool.move"),
        )
        con.execute("INSERT INTO move_struct VALUES (?, ?, ?)", (1, "Pool", "[]"))

    engine = MovyOfflineEngine(
        workdir=str(tmp_path / "mock-engine"),
        shm_dir=str(tmp_path / "mock-ipc"),
        search_paths=[],
        run_movy_campaigns=False,
    )
    harvested = engine.harvest_movy_bytecode_graphs([str(db_path)], [])
    assert harvested["packages_by_name"] == {}
    assert harvested["stats"]["sqlite_functions"] == 0
    assert harvested["stats"]["sqlite_structs"] == 0
    assert harvested["stats"]["sqlite_errors"] == []


def test_corpus_hash_tracks_only_stable_package_identity_metadata_changes(tmp_path: Path) -> None:
    package_dir = tmp_path / "metadata-package"
    sources = package_dir / "sources"
    sources.mkdir(parents=True)
    move_toml = package_dir / "Move.toml"
    move_toml.write_text(
        '[package]\nname = "pool"\npublished-at = "0x1"\noriginal-published-id = "0x0"\n',
        encoding="utf-8",
    )
    (sources / "pool.move").write_text(
        "module pool::pool { public fun swap(amount: u64): u64 { amount } }\n",
        encoding="utf-8",
    )
    engine = MovyOfflineEngine(
        workdir=str(tmp_path / "metadata-engine"),
        shm_dir=str(tmp_path / "metadata-ipc"),
        search_paths=[],
        run_movy_campaigns=False,
    )

    first, _, _ = engine.compute_corpus_sha256([str(package_dir)], artifact_paths=[])
    unchanged, _, _ = engine.compute_corpus_sha256([str(package_dir)], artifact_paths=[])
    assert unchanged == first

    original_stat = move_toml.stat()
    move_toml.write_text(
        move_toml.read_text(encoding="utf-8").replace('published-at = "0x1"', 'published-at = "0x2"'),
        encoding="utf-8",
    )
    os.utime(move_toml, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
    published_changed, _, _ = engine.compute_corpus_sha256([str(package_dir)], artifact_paths=[])
    assert published_changed != first

    changed_stat = move_toml.stat()
    move_toml.write_text(
        move_toml.read_text(encoding="utf-8").replace(
            'original-published-id = "0x0"', 'original-published-id = "0x9"'
        ),
        encoding="utf-8",
    )
    os.utime(move_toml, ns=(changed_stat.st_atime_ns, changed_stat.st_mtime_ns))
    original_changed, _, _ = engine.compute_corpus_sha256([str(package_dir)], artifact_paths=[])
    assert original_changed != published_changed
    repeated, _, _ = engine.compute_corpus_sha256([str(package_dir)], artifact_paths=[])
    assert repeated == original_changed


def test_harvest_binds_functions_to_contract_address_and_dependency_provenance(tmp_path: Path) -> None:
    """Own, external-address and dependency rows must not share the local package ID."""
    package_dir = tmp_path / "source" / "math"
    (package_dir / "sources").mkdir(parents=True)
    (package_dir / "Move.toml").write_text(
        '[package]\nname = "math"\npublished-at = "0xaaa"\n', encoding="utf-8"
    )
    db_path = export_repo_info_db_path(tmp_path / "producer-memory", package_dir)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as con:
        con.execute("CREATE TABLE contract (id INTEGER, name TEXT, relative_file_path TEXT)")
        con.execute("CREATE TABLE function (id INTEGER, name TEXT, args TEXT, relative_file_path TEXT)")
        con.execute("CREATE TABLE move_struct (contract_id INTEGER, name TEXT, fields TEXT)")
        con.execute("CREATE TABLE contract_functions (contract_id INTEGER, function_id INTEGER)")
        con.executemany(
            "INSERT INTO contract VALUES (?, ?, ?)",
            [
                (1, "0xaaa::fixed", "math/sources/fixed.move"),
                (2, "0xbbb::external", "math/sources/external.move"),
                (3, "0xccc::dep", "math/dependencies/dep/sources/dep.move"),
            ],
        )
        con.executemany(
            "INSERT INTO function VALUES (?, ?, ?, ?)",
            [
                (10, "mul", "amount: u64", "math/sources/fixed.move"),
                (11, "helper", "", "math/sources/external.move"),
                (12, "dep_helper", "", "math/dependencies/dep/sources/dep.move"),
            ],
        )
        con.executemany(
            "INSERT INTO contract_functions VALUES (?, ?)", [(1, 10), (2, 11), (3, 12)]
        )
        con.executemany(
            "INSERT INTO move_struct VALUES (?, ?, ?)",
            [(1, "LocalPool", "[]"), (2, "ExternalPool", "[]"), (3, "DepPool", "[]")],
        )
    before = db_path.read_bytes()
    engine = MovyOfflineEngine(
        workdir=str(tmp_path / "engine"), shm_dir=str(tmp_path / "ipc"),
        search_paths=[], run_movy_campaigns=False,
    )
    harvested = engine.harvest_movy_bytecode_graphs([str(db_path)], [str(package_dir)])
    packages = harvested["packages_by_name"]
    assert harvested["stats"]["sqlite_errors"] == []
    assert harvested["stats"]["sqlite_functions"] == 3
    assert harvested["stats"]["sqlite_structs"] == 3
    assert set(packages) == {"math", "external@0xbbb", "dep@0xccc"}
    assert all(not name.startswith("0x") for name in packages)
    assert packages["math"].modules["fixed"][0].id == "math::fixed::mul"
    assert packages["external@0xbbb"].modules["external"][0].id == "external@0xbbb::external::helper"
    assert packages["dep@0xccc"].modules["dep"][0].id == "dep@0xccc::dep::dep_helper"
    assert set(packages["math"].structs) == {"LocalPool"}
    assert set(packages["external@0xbbb"].structs) == {"ExternalPool"}
    assert set(packages["dep@0xccc"].structs) == {"DepPool"}
    assert db_path.read_bytes() == before

