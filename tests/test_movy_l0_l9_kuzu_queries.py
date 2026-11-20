"""Real Kùzu 0.11.3 regression tests for scripts/shadow_movy_l0_l9_engine.py (L0-L9 L2 graph & W1-W10)."""

from __future__ import annotations

import gzip
import json
import os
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
    PACKAGE_SEARCH_PATHS,
    PINNED_CHECKPOINT,
    normalize_cap_type,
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
        assert len(w11["hits"]) <= 50

        # Verify Gate B dual-witness filter produces > 0 candidates on vulnerable fixture
        arith_findings = MoveArithmeticPreFilter.audit_package(pkg_v1)
        assert len(arith_findings) > 0
        gate_b = DualWitnessBayesFilter.filter_candidates(w_res, arith_findings)
        assert len(gate_b) > 0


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
