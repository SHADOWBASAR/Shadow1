"""PKG-136 regression tests: LadybugDB 0.24.0 L2 engine, F-28 Parquet migration, ArcadeDB CVE guard & Event-Reset UCB."""

from __future__ import annotations

import hashlib
import pathlib
import subprocess
import sys

import pytest

from edge_memory.ladybug_graph_engine import (
    CANONICAL_DATALOG_EDGES,
    LADYBUG_VECTOR_DIM_CPG,
    LadybugGraphEngine,
    import_ladybug_module,
)
from edge_memory.live_graph_analytics_and_sheaf_mutator import (
    LiveGraphPayload,
    _evaluate_arcadedb_security_guard,
    sync_live_graph_to_arcadedb,
)
from research.quality_atlas.atlas import AtlasError
from scripts.ops.migrate_kuzu_to_ladybug_parquet import migrate_kuzu_to_ladybug
from src.sui_audit_workflow.scheduler import (
    EventResetUcbBandit,
    ToolArm,
    Ucb1Bandit,
    rank_targets_with_leontief_and_event_reset_ucb,
)


def _sha256_path(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    if path.is_file():
        h.update(path.read_bytes())
        return h.hexdigest()
    for f in sorted(p for p in path.rglob("*") if p.is_file()):
        h.update(f.relative_to(path).as_posix().encode("utf-8"))
        h.update(f.read_bytes())
    return h.hexdigest()


def test_ladybug_v27_schema_tritemporal_vector_wcoj_and_arrow(tmp_path: pathlib.Path):
    db_path = tmp_path / "ladybug_cpg_v27.lbug"
    ipc_root = tmp_path / "ipc"

    mod, mod_name = import_ladybug_module()
    assert mod_name == "ladybug"
    assert getattr(mod, "__version__", "").startswith("0.24")

    with LadybugGraphEngine(db_path, buffer_pool_mb=64, max_num_threads=2) as eng:
        assert len(CANONICAL_DATALOG_EDGES) == 8

        # 4-Maps: Program, State, Economic, CPG
        eng.upsert_program_node(
            {
                "node_id": "fn::navi::borrow::v1",
                "package_key": "navi_lending",
                "move_package_digest": "dig_v1",
                "module_id": "navi::lending",
                "function_name": "borrow",
                "abilities": ["key", "store"],
                "imported_at": "2026-12-21T14:00:00Z",
                "describes_code_at": "2026-12-01T00:00:00Z",
                "modeled_effect_lag": 4,
                "first_affected": 1,
                "first_fixed": 3,
                "content_digest": "dig_v1",
            }
        )
        eng.upsert_program_node(
            {
                "node_id": "fn::navi::borrow::v2",
                "package_key": "navi_lending",
                "move_package_digest": "dig_v2",
                "module_id": "navi::lending",
                "function_name": "borrow",
                "abilities": ["key", "store"],
                "imported_at": "2026-12-21T14:05:00Z",
                "describes_code_at": "2026-12-20T00:00:00Z",
                "modeled_effect_lag": 0,
                "first_affected": 3,
                "first_fixed": -1,
                "content_digest": "dig_v2",
            }
        )
        eng.upsert_state_object_node(
            {"object_id": "0xstorage", "protocol": "navi", "version": 341905794, "is_shared": True}
        )
        eng.upsert_economic_node(
            {"econ_id": "feed::pyth::sui", "econ_kind": "OracleFeed", "protocol": "pyth", "oracle_family": "pyth"}
        )
        eng.upsert_economic_node(
            {"econ_id": "prop::navi::pool", "econ_kind": "Reserve", "protocol": "navi"}
        )
        eng.upsert_economic_node(
            {"econ_id": "mon::cetus::swap", "econ_kind": "LiquidityPool", "protocol": "cetus"}
        )
        eng.link_writes_shared("fn::navi::borrow::v1", "0xstorage", "rev1", "dig_v1")
        eng.link_reads_feed("fn::navi::borrow::v1", "feed::pyth::sui", "pyth", "dig_v1")
        eng.link_econ_flow("PRODUCER_TO_PROPAGATOR", "feed::pyth::sui", "prop::navi::pool", 3.4)
        eng.link_econ_flow("PROPAGATOR_TO_MONETIZER", "prop::navi::pool", "mon::cetus::swap", 4.25)

        # CPG vectors for vector search (NaviX or honest exact cosine fallback)
        v_target = [0.0] * LADYBUG_VECTOR_DIM_CPG
        v_target[0] = 1.0
        v_other = [0.0] * LADYBUG_VECTOR_DIM_CPG
        v_other[1] = 1.0
        eng.upsert_cpg_node(
            {
                "cpg_id": "cpg::navi::borrow",
                "protocol": "navi",
                "module_id": "navi::lending",
                "function_name": "borrow",
                "defect_tags": "oracle_staleness",
                "cpg_vec_64": v_target,
                "content_digest": "dig_v1",
            }
        )
        eng.upsert_cpg_node(
            {
                "cpg_id": "cpg::cetus::swap",
                "protocol": "cetus",
                "module_id": "cetus::pool",
                "function_name": "swap",
                "defect_tags": "rounding",
                "cpg_vec_64": v_other,
                "content_digest": "dig_c1",
            }
        )

        # Half-open version interval [first_affected, first_fixed)
        active_v2 = eng.query_active_nodes_for_version("navi_lending", 2)
        assert [r["node_id"] for r in active_v2] == ["fn::navi::borrow::v1"]
        active_v3 = eng.query_active_nodes_for_version("navi_lending", 3)
        assert [r["node_id"] for r in active_v3] == ["fn::navi::borrow::v2"]

        # Upgrade invalidation marks old digest STALE
        stale_count = eng.mark_stale_on_upgrade("dig_v1", "dig_v2")
        assert stale_count == 1

        # WCOJ multi-hop patterns
        cycles = eng.query_wcoj_oracle_shared_cycles(limit=20)
        kinds = {c["kind"] for c in cycles}
        assert "oracle_to_shared_write" in kinds
        assert "producer_propagator_monetizer_chain" in kinds

        # Vector similarity search (always returns honest backend tag)
        sim = eng.query_similar_cpg_nodes(v_target, top_k=2)
        # PKG-150 (a318afbf) added LadybugDB's native array cosine similarity
        # as a third honest backend tag; the tag still names the real engine.
        assert sim["vector_backend"] in (
            "navix_hnsw",
            "exact_cosine_fallback",
            "ladybug_array_cosine_similarity",
        )
        assert sim["results"][0]["cpg_id"] == "cpg::navi::borrow"

        # Atomic Zero-JSON Arrow IPC v2 export + legacy mirror
        pub = eng.export_l2_arrow_ipc(ipc_root)
        assert pub["status"] == "PUBLISHED"
        assert pub["rows"] >= 3
        assert (ipc_root / "lbug_l2_w1_w10.arrow").is_file()
        assert (ipc_root / "kuzu_l2_w1_w10.arrow").is_file()
        assert (ipc_root / ".locks").is_dir()


def test_f28_parquet_migration_isolated_subprocesses(tmp_path: pathlib.Path):
    """Create a tiny Kuzu DB in an isolated subprocess, migrate to LadybugDB, verify F-28 & parity."""
    kuzu_src = tmp_path / "src_kuzu.db"
    lbug_dst = tmp_path / "dst_v27.lbug"
    staging = tmp_path / "parquet_staging"

    create_code = r"""
import pathlib, sys, kuzu
p = pathlib.Path(sys.argv[1])
db = kuzu.Database(str(p))
conn = kuzu.Connection(db)
conn.execute("CREATE NODE TABLE Mod(id STRING, name STRING, PRIMARY KEY(id));")
conn.execute("CREATE REL TABLE Calls(FROM Mod TO Mod, weight INT64);")
conn.execute("CREATE (:Mod {id: 'a', name: 'oracle'}), (:Mod {id: 'b', name: 'lending'});")
conn.execute("MATCH (x:Mod {id: 'a'}), (y:Mod {id: 'b'}) CREATE (x)-[:Calls {weight: 7}]->(y);")
conn.close()
db.close()
"""
    proc = subprocess.run([sys.executable, "-c", create_code, str(kuzu_src)], capture_output=True, text=True)
    if proc.returncode != 0:
        pytest.skip(f"kuzu unavailable in test env: {proc.stderr[:200]}")

    sha_before = _sha256_path(kuzu_src)
    receipt = migrate_kuzu_to_ladybug(
        kuzu_src,
        lbug_dst,
        staging,
        python_exe=sys.executable,
        receipt_out=tmp_path / "receipt.json",
    )
    assert receipt["status"] == "MIGRATED_PARITY_OK", receipt
    assert receipt["f28_source_unchanged"] is True
    assert receipt["node_parity"] is True
    assert receipt["rel_parity"] is True
    assert _sha256_path(kuzu_src) == sha_before


def test_arcadedb_rule30_security_guards():
    assert _evaluate_arcadedb_security_guard("http://127.0.0.1:2480", server_version="26.10.0") == "BLOCKED_ARCADEDB_CVE_VERSION"
    assert _evaluate_arcadedb_security_guard("http://127.0.0.1:2480", server_version=None) == "BLOCKED_ARCADEDB_CVE_VERSION"
    assert _evaluate_arcadedb_security_guard("http://10.0.0.5:2480", server_version="26.10.1") == "BLOCKED_ARCADEDB_NON_LOOPBACK"
    assert _evaluate_arcadedb_security_guard("http://127.0.0.1:2480", server_version="26.10.1", node_role="jetson") == "BLOCKED_ARCADEDB_JETSON_RAM_GUARD"
    assert _evaluate_arcadedb_security_guard("http://127.0.0.1:2480", server_version="26.10.1", neo4j_active=True) == "BLOCKED_ARCADEDB_NEO4J_CORESIDENCY"
    assert _evaluate_arcadedb_security_guard("http://127.0.0.1:2480", server_version="26.10.1") is None

    empty_payload = LiveGraphPayload(
        sources_loaded=[],
        protocol_modules={},
        recombined_oracles=[],
        static_facts=[],
        sheaf_edges=[],
        leontief_edges=[],
        guards_edges=[],
        flags_edges=[],
        verified_seed_modules=set(),
    )
    blocked = sync_live_graph_to_arcadedb(empty_payload, http_url="http://127.0.0.1:2480", server_version="26.9.0")
    assert blocked["status"] == "BLOCKED_ARCADEDB_CVE_VERSION"


def test_event_reset_ucb_and_defensive_leontief_prior():
    # Stable 3-node matrix (A[target, source]): oracle -> lending -> dex
    matrix = [
        [0.0, 0.0, 0.0],
        [0.4, 0.0, 0.0],
        [0.1, 0.3, 0.0],
    ]
    direct = [0.2, 0.5, 0.3]
    ids = ["pyth_oracle", "navi_lending", "cetus_dex"]
    bandit = EventResetUcbBandit(exploration_c=1.0)
    res = rank_targets_with_leontief_and_event_reset_ucb(matrix, direct, ids, bandit=bandit)
    assert res["guards"]["radius_bound"] < 1.0
    # Zero synthetic pulls/rewards before grounded execution
    for row in res["ranked"]:
        assert row["raw_pulls"] == 0
        assert row["total_reward"] == 0.0
        assert row["e1_prior_clamped"] <= 0.20

    # Supercritical matrix (rho >= 1) MUST fail closed via the 5 Leontief guards
    unstable = [
        [0.0, 1.1],
        [1.1, 0.0],
    ]
    with pytest.raises(AtlasError):
        rank_targets_with_leontief_and_event_reset_ucb(unstable, [0.5, 0.5], ["a", "b"])

    # Regime reset triggers only on digest change
    bandit.record_grounded_step("pyth_oracle", 0.9)
    assert bandit.apply_event_soft_reset("pyth_oracle", old_digest="v1", new_digest="v1") is False
    assert bandit.apply_event_soft_reset("pyth_oracle", old_digest="v1", new_digest="v2") is True
    assert abs(bandit.arms["pyth_oracle"].pulls - 0.8) < 1e-12

    # Sanity: EventResetUcbBandit avoids continuous decay vs Discounted Ucb1Bandit
    disc = Ucb1Bandit(exploration_c=1.0, gamma=0.95)
    disc.update_reward(ToolArm.MOVY_FUZZER, 0.9)
    disc.update_reward(ToolArm.Z3_CVC5_SMT, 0.1)
    assert disc.arms[ToolArm.MOVY_FUZZER].discounted_pulls < 1.0
