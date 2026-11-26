"""C06C + KS1-KS5 + S1-S5 regression tests: Knowledge catalog/seeds, 5 stores, Dual-Graph provenance, STALE upgrades & isolated Kuzu/SQLite roundtrip."""

from __future__ import annotations

import gc
import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from edge_memory.kuzu_cpg_engine import KuzuCpgEngine
from src.sui_audit_workflow.adk_canonical_pipeline import (
    CodewissenStore,
    DokuwissenStore,
    GraphParameters,
    GraphwissenStore,
    KnowledgeIsolationManager,
    KnowledgeStoreIsolationViolation,
    LaufzeitwissenStore,
    RetrievalParameters,
    SourceClass,
    VerifikationswissenStore,
)
from src.sui_audit_workflow.asi_arch_swarm import ASIArchSwarmCoordinator
from src.sui_audit_workflow.cli import FORMAT_CHECKER
from src.sui_audit_workflow.knowledge_store import load_approved_records
from src.sui_audit_workflow.memory_graph import (
    CogneeFeedbackEngine,
    CogneePropertyGraph,
    GraphnosisDualGraph,
    Neo4jMirrorBridge,
    PumaSymbolicRuleEngine,
    SophiaEpisodicMemory,
)
from src.sui_audit_workflow.property_spec import (
    AssertionStatus,
    CompilerStatus,
    DualGraph,
    DualGraphElement,
    PropertySpec,
    StateBinding,
    TransitionScope,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
KNOWLEDGE_DIR = REPO_ROOT / "data" / "knowledge"
SEED_DIR = KNOWLEDGE_DIR / "seed"
CATALOG_PATH = KNOWLEDGE_DIR / "advanced_domain_catalog.json"
STORES_DIR = REPO_ROOT / "data" / "knowledge_stores"
KNOWLEDGE_SCHEMA_PATH = REPO_ROOT / ".github" / "schemas" / "knowledge-record.schema.json"

STORE_NAMES_5 = (
    "dokuwissen",
    "codewissen",
    "laufzeitwissen",
    "verifikationswissen",
    "graphwissen",
)


def _close_kuzu(engine: KuzuCpgEngine) -> None:
    if getattr(engine, "conn", None) is not None and hasattr(engine.conn, "close"):
        engine.conn.close()
    if getattr(engine, "db", None) is not None and hasattr(engine.db, "close"):
        engine.db.close()
    engine.conn = None
    engine.db = None
    gc.collect()


# -----------------------------------------------------------------------------
# KS1-KS2: Domain Catalog (94 Patterns) & 12 Pending JSON Seeds (Fail-Closed)
# -----------------------------------------------------------------------------


def test_ks1_advanced_domain_catalog_schema_ids_provenance_and_5_stores() -> None:
    assert CATALOG_PATH.exists()
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))

    assert catalog["catalog_version"] == "4.0.0"
    assert catalog["schema_revision"] == "7.0.0"
    assert catalog["total_patterns"] == 94
    patterns = catalog["patterns"]
    assert len(patterns) == 94

    assert len(catalog["authorities"]) == 12
    assert len(catalog["supported_protocols"]) == 12
    assert len(catalog["supported_oracles"]) == 4

    pattern_ids = [p["pattern_id"] for p in patterns]
    pattern_codes = [p["pattern_code"] for p in patterns]
    dedup_hashes = [p["dedup_sha256"] for p in patterns]
    assert len(set(pattern_ids)) == 94
    assert len(set(pattern_codes)) == 94
    assert len(set(dedup_hashes)) == 94

    for pat in patterns:
        assert pat.get("real_world_reference")
        assert pat.get("publisher")
        assert pat.get("url")
        for store_name in STORE_NAMES_5:
            payload = json.loads(pat[store_name])
            assert payload["store"] == store_name
            assert payload["pattern_code"] == pat["pattern_code"]

    store_catalog_path = STORES_DIR / "dokuwissen" / "advanced_domain_catalog.json"
    assert store_catalog_path.exists()
    store_catalog = json.loads(store_catalog_path.read_text(encoding="utf-8"))
    assert store_catalog["total_patterns"] == 94
    assert len(store_catalog["patterns"]) == 94


def test_ks2_twelve_json_seeds_blocked_fail_closed_and_local_graph_ingested(tmp_path: Path) -> None:
    schema = json.loads(KNOWLEDGE_SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema, format_checker=FORMAT_CHECKER)

    seed_files = sorted(SEED_DIR.glob("*.json"))
    assert len(seed_files) == 12

    verif_dir = STORES_DIR / "verifikationswissen"
    for seed_file in seed_files:
        raw = seed_file.read_text(encoding="utf-8")
        record = json.loads(raw)
        validator.validate(record)
        assert record["id"] == record["record_id"]
        assert record["review"]["status"] == "pending"
        assert record["review"]["approved_for_cloud"] is False
        assert len(record.get("sources", [])) >= 1

        mirror_file = verif_dir / seed_file.name
        assert mirror_file.exists()
        assert mirror_file.read_text(encoding="utf-8") == raw

    approved, blocked = load_approved_records(SEED_DIR)
    assert approved == []
    assert len(blocked) == 12
    assert all("human/cloud review is pending" in item for item in blocked)

    verif_approved, verif_blocked = load_approved_records(verif_dir)
    assert verif_approved == []
    assert len(verif_blocked) == 13

    db_path = tmp_path / "c06c_seeds.db"
    mem = SophiaEpisodicMemory(db_path=db_path)
    try:
        graph = CogneePropertyGraph(mem)
        ingested_count = graph.ingest_knowledge_seeds(SEED_DIR)
        assert ingested_count == 12
        seed_node_count = mem._conn.execute(
            "SELECT COUNT(*) FROM graph_nodes WHERE node_label LIKE 'Knowledge_%'"
        ).fetchone()[0]
        assert seed_node_count == 12
        factual_seed_edges = graph.query_edges_by_epistemic_plane(factual_only=True)
        assert len(factual_seed_edges) == 6
    finally:
        mem.close()

    reopened = SophiaEpisodicMemory(db_path=db_path)
    try:
        row = reopened._conn.execute(
            "SELECT node_id, properties_json FROM graph_nodes WHERE node_id = ?",
            ("KNOW-SUI-ORACLE-INTEGRITY-001",),
        ).fetchone()
        assert row is not None
        props = json.loads(row["properties_json"])
        assert props["review"]["status"] == "pending"
        assert props["review"]["approved_for_cloud"] is False
        assert props["assertion_status"] == "EXTRACTED"
    finally:
        reopened.close()


# -----------------------------------------------------------------------------
# C06C: Dual-Graph Epistemic Separation, PUMA Quarantine & STALE Upgrades
# -----------------------------------------------------------------------------


def test_c06c_dual_graph_separates_factual_vs_hypothesized_and_guards_calls(tmp_path: Path) -> None:
    db_path = tmp_path / "dual_graph_epistemic.db"
    mem = SophiaEpisodicMemory(db_path=db_path)
    try:
        graph = CogneePropertyGraph(mem)
        source = """
        module navi_prime::lending_pool {
            public struct Pool has key {
                id: UID,
                version: u64,
                reserves: u64
            }
            public struct FlashReceipt {
                amount: u64
            }
            public struct AdminCap has key, store {
                id: UID
            }
            public fun borrow_flash(pool: &mut Pool, amount: u64): FlashReceipt {
                FlashReceipt { amount: amount }
            }
            public fun repay_flash(pool: &mut Pool, receipt: FlashReceipt) {
                let FlashReceipt { amount: _ } = receipt;
            }
        }
        """
        extracted = graph.extract_move_module(
            source_text=source,
            package_name="navi_prime_v1",
            file_path="sources/lending_pool.move",
        )
        fn_borrow = f"FUN-{extracted.module_id}::borrow_flash"
        spec_id = graph.upsert_provenanced_node(
            "SPEC-NAVI-HP-001",
            "PropertySpec",
            "FlashReceipt linear bijection",
            assertion_status="CONFIRMED",
            graph_plane="PROTOCOL_GRAPH",
            source_ref="sources/lending_pool.move",
            package_digest=extracted.file_sha256,
            package_version="v1",
            tool_version="sui-prover-0.4",
            evidence_refs=["z3://proof-hp-001"],
        )
        graph.upsert_provenanced_edge(
            spec_id,
            fn_borrow,
            "TARGETS_SLICE",
            assertion_status="CONFIRMED",
            graph_plane="PROTOCOL_GRAPH",
            source_ref="sources/lending_pool.move",
            package_digest=extracted.file_sha256,
            package_version="v1",
            tool_version="sui-prover-0.4",
            evidence_refs=["z3://proof-hp-001"],
        )
        graph.upsert_provenanced_edge(
            fn_borrow,
            "CANDIDATE-ORACLE-LAG-001",
            "HYPOTHESIZED_EXPLOIT_PATH",
            assertion_status="HYPOTHESIZED",
            source_ref="argon_heuristic",
            package_digest=extracted.file_sha256,
            package_version="v1",
            tool_version="movy-0.0.4",
            evidence_refs=["heuristic://e1-f2-f1"],
        )
        graph.upsert_provenanced_edge(
            fn_borrow,
            "FUN-cetus::clmm::flash_swap",
            "SIMILAR_TO",
            assertion_status="HYPOTHESIZED",
            source_ref="embedding_knn",
            semantic_similarity_only=True,
        )

        # Semantic similarity must never create factual CALLS or EXTRACTED/CONFIRMED edges.
        with pytest.raises(ValueError, match="Semantic similarity"):
            graph.upsert_provenanced_edge(
                fn_borrow,
                "FUN-cetus::clmm::flash_swap",
                "CALLS",
                assertion_status="EXTRACTED",
                semantic_similarity_only=True,
            )
        with pytest.raises(ValueError, match="Semantic similarity"):
            graph.upsert_provenanced_edge(
                fn_borrow,
                "FUN-cetus::clmm::flash_swap",
                "COUPLED_WITH",
                assertion_status="CONFIRMED",
                semantic_similarity_only=True,
            )
        with pytest.raises(ValueError, match="EXECUTION_GRAPH"):
            graph.upsert_provenanced_edge(
                fn_borrow,
                "CANDIDATE-LEAK",
                "CALLS",
                assertion_status="HYPOTHESIZED",
                graph_plane="PROTOCOL_GRAPH",
            )

        factual_edges = graph.query_edges_by_epistemic_plane(factual_only=True)
        trial_edges = graph.query_edges_by_epistemic_plane(hypothesized_only=True)
        assert len(factual_edges) >= 7
        assert all(e["properties"]["assertion_status"] in {"EXTRACTED", "CONFIRMED"} for e in factual_edges)
        assert all(e["properties"]["graph_plane"] == "PROTOCOL_GRAPH" for e in factual_edges)
        assert len(trial_edges) == 2
        assert all(e["properties"]["assertion_status"] == "HYPOTHESIZED" for e in trial_edges)
        assert all(e["properties"]["graph_plane"] == "EXECUTION_GRAPH" for e in trial_edges)

        factual_neighbors = graph.query_neighbors(fn_borrow, max_hops=1, factual_only=True)
        assert all(e["properties"]["assertion_status"] in {"EXTRACTED", "CONFIRMED"} for e in factual_neighbors)
        assert not any(e["edge_type"] in {"HYPOTHESIZED_EXPLOIT_PATH", "SIMILAR_TO"} for e in factual_neighbors)

        # PUMA symbolic layer + context quarantine integration
        puma = PumaSymbolicRuleEngine()
        hp_struct = next(s for s in extracted.structs if s.name == "FlashReceipt")
        cap_struct = next(s for s in extracted.structs if s.name == "AdminCap")
        assert puma.verify_move_abilities(hp_struct.name, hp_struct.abilities, "hot_potato")["is_valid"]
        assert puma.verify_move_abilities(cap_struct.name, cap_struct.abilities, "capability")["is_valid"]
        bijection = puma.verify_hot_potato_bijection(
            issued=[hp for fn in extracted.functions for hp in fn.issues_hot_potato],
            consumed=[hp for fn in extracted.functions for hp in fn.consumes_hot_potato],
        )
        assert bijection["is_bijective"] is True

        sanitized = puma.sanitize_multi_llm_context(
            hypothesis_context={e["target_id"]: e["properties"] for e in trial_edges},
            proven_facts={e["edge_type"]: e["properties"] for e in factual_edges},
        )
        assert sanitized["quarantine_active"] is True
        assert "CANDIDATE-ORACLE-LAG-001" in sanitized["unverified_hypotheses"]
        assert sanitized["unverified_hypotheses"]["CANDIDATE-ORACLE-LAG-001"]["epistemic_status"] == "HYPOTHESIS_UNPROVEN"
        assert sanitized["proven_ground_truth"]["TARGETS_SLICE"]["epistemic_status"] == "VERIFIED_AXIOM"
    finally:
        mem.close()


def test_c06c_package_and_object_upgrade_marks_specs_oracles_proofs_and_episodes_stale(tmp_path: Path) -> None:
    db_path = tmp_path / "upgrade_stale.db"
    pkg_v1 = "0xpkg_digest_v1_aaa"
    pkg_v2 = "0xpkg_digest_v2_bbb"
    pkg_other = "0xpkg_other_ccc"
    pool_obj_id = "0xshared_pool_obj_001"

    mem = SophiaEpisodicMemory(db_path=db_path)
    try:
        graph = CogneePropertyGraph(mem)
        graphnosis = GraphnosisDualGraph(mem)

        # Keep a local seed node to confirm Knowledge_* nodes are never staled by protocol upgrades.
        graph.ingest_knowledge_seeds(SEED_DIR)

        mod_v1 = graph.upsert_provenanced_node(
            "MOD-navi::pool_v1",
            "MoveModule",
            "navi::pool",
            assertion_status="EXTRACTED",
            graph_plane="PROTOCOL_GRAPH",
            package_digest=pkg_v1,
            package_version="v1",
            object_id=pool_obj_id,
            source_ref="sources/pool.move",
        )
        spec_v1 = graph.upsert_provenanced_node(
            "SPEC-navi::solvency_v1",
            "PropertySpec",
            "Solvency Spec v1",
            assertion_status="CONFIRMED",
            graph_plane="PROTOCOL_GRAPH",
            package_digest=pkg_v1,
            package_version="v1",
            object_id=pool_obj_id,
            tool_version="sui-prover-0.4",
            evidence_refs=["proof://solvency-v1"],
        )
        oracle_v1 = graph.upsert_provenanced_node(
            "ORACLE-navi::pyth_binding_v1",
            "OracleBinding",
            "Pyth Feed Binding v1",
            assertion_status="CONFIRMED",
            graph_plane="PROTOCOL_GRAPH",
            package_digest=pkg_v1,
            package_version="v1",
            object_id=pool_obj_id,
        )
        proof_v1 = graph.upsert_provenanced_node(
            "PROOF-navi::z3_solvency_v1",
            "ProofArtifact",
            "Z3 Solvency Proof v1",
            assertion_status="CONFIRMED",
            graph_plane="PROTOCOL_GRAPH",
            package_digest=pkg_v1,
            package_version="v1",
            tool_version="z3-4.13",
            evidence_refs=["z3://unsat-v1"],
        )
        graph.upsert_provenanced_edge(
            spec_v1, mod_v1, "TARGETS_SLICE", assertion_status="CONFIRMED", package_digest=pkg_v1, package_version="v1"
        )
        graph.upsert_provenanced_edge(
            spec_v1, oracle_v1, "PRICED_BY", assertion_status="CONFIRMED", package_digest=pkg_v1, package_version="v1"
        )
        graph.upsert_provenanced_edge(
            proof_v1, spec_v1, "PROVES_SPEC", assertion_status="CONFIRMED", package_digest=pkg_v1, package_version="v1"
        )

        # Unrelated package + pre-registered v2 artifact must stay active.
        other_node = graph.upsert_provenanced_node(
            "MOD-other::dex",
            "MoveModule",
            "other::dex",
            assertion_status="EXTRACTED",
            package_digest=pkg_other,
            package_version="v1",
        )
        mod_v2 = graph.upsert_provenanced_node(
            "MOD-navi::pool_v2",
            "MoveModule",
            "navi::pool",
            assertion_status="EXTRACTED",
            package_digest=pkg_v2,
            package_version="v2",
            object_id=pool_obj_id,
        )

        engram_v1 = graphnosis.register_engram(
            package_digest=pkg_v1,
            target_id="navi::pool::liquidate",
            initial_status="EXTRACTED",
            directed_edges=[{"target": oracle_v1, "rel": "PRICED_BY"}],
            evidence_refs=["movy://trace-1"],
        )
        assert graphnosis.transition_assertion_status(engram_v1, "HYPOTHESIZED")
        assert graphnosis.transition_assertion_status(engram_v1, "TESTED")
        assert graphnosis.transition_assertion_status(engram_v1, "CONFIRMED")

        topo_hash = mem.compute_topology_hash("navi::pool::liquidate(Pool,Clock)")
        ep = mem.record_episode(
            topo_hash,
            "INV-SOLVENCY-01",
            "navi::pool::liquidate",
            "verified_safe",
            0.99,
            "Verified on v1",
            package_digest=pkg_v1,
            package_version="v1",
            object_id=pool_obj_id,
            tool_version="movy-0.0.4",
        )
        hit_before = mem.lookup_episode(topo_hash, "INV-SOLVENCY-01")
        assert hit_before is not None
        assert hit_before["cache_hit"] is True
        assert hit_before["hit_count"] == 1

        # Trigger package digest + version upgrade.
        staled_engrams = graphnosis.cascade_stale_on_upgrade(pkg_v1, pkg_v2)
        assert staled_engrams == [engram_v1]

        gai_v1 = graphnosis.export_gai_json(pkg_v1)
        assert gai_v1["engram_count"] == 1
        assert gai_v1["engrams"][0]["assertion_status"] == "STALE"

        # Default Sophia lookup must no longer treat invalidated v1 episode as a live hit.
        assert mem.lookup_episode(topo_hash, "INV-SOLVENCY-01") is None
        stale_hist = mem.lookup_episode(topo_hash, "INV-SOLVENCY-01", include_stale=True)
        assert stale_hist is not None
        assert stale_hist["episode_id"] == ep.episode_id
        assert stale_hist["assertion_status"] == "STALE"
        assert stale_hist["superseded_by"] == pkg_v2

        # Verify Spec, OracleBinding, ProofArtifact, and Module v1 became STALE, while v2, other, and seeds did not.
        for nid in (mod_v1, spec_v1, oracle_v1, proof_v1):
            row = mem._conn.execute("SELECT properties_json FROM graph_nodes WHERE node_id = ?", (nid,)).fetchone()
            props = json.loads(row["properties_json"])
            assert props["assertion_status"] == "STALE"
            assert props["superseded_by"] == pkg_v2

        for intact_id in (other_node, mod_v2, "KNOW-SUI-ORACLE-INTEGRITY-001"):
            row = mem._conn.execute("SELECT properties_json FROM graph_nodes WHERE node_id = ?", (intact_id,)).fetchone()
            assert json.loads(row["properties_json"])["assertion_status"] != "STALE"

        # Verify UPGRADES_TO provenance edge exists and stays CONFIRMED.
        upgrade_edges = [
            e
            for e in graph.query_edges_by_epistemic_plane(factual_only=True)
            if e["edge_type"] == "UPGRADES_TO"
        ]
        assert len(upgrade_edges) == 1
        assert upgrade_edges[0]["source_id"] == f"PKG-{pkg_v1}"
        assert upgrade_edges[0]["target_id"] == f"PKG-{pkg_v2}"
        assert graph.query_neighbors(spec_v1, max_hops=1, include_stale=False) == []
        assert len(graph.query_neighbors(spec_v1, max_hops=1, include_stale=True)) == 3

        # Also verify object-level / version-only upgrade invalidation.
        obj_spec = graph.upsert_provenanced_node(
            "SPEC-vault::obj_v10",
            "PropertySpec",
            "Vault Obj Spec v10",
            assertion_status="CONFIRMED",
            package_version="v10",
            object_id="0xvault_shared_obj",
        )
        obj_res = graph.invalidate_stale_on_upgrade(
            old_package_version="v10",
            new_package_version="v11",
            object_id="0xvault_shared_obj",
            reason="shared_object_migration",
        )
        assert obj_spec in obj_res["staled_node_ids"]
        assert obj_res["upgrade_edge_id"]
    finally:
        mem.close()

    # Reopen SQLite after simulated process restart: STALE invalidation persists.
    reopened = SophiaEpisodicMemory(db_path=db_path)
    try:
        assert reopened.lookup_episode(topo_hash, "INV-SOLVENCY-01") is None
        hist = reopened.lookup_episode(topo_hash, "INV-SOLVENCY-01", include_stale=True)
        assert hist is not None
        assert hist["assertion_status"] == "STALE"
    finally:
        reopened.close()


# -----------------------------------------------------------------------------
# KS3-KS5 & S1/S5: 5 Knowledge Stores + Isolated Kuzu/SQLite Restart Roundtrip
# -----------------------------------------------------------------------------


def test_five_knowledge_stores_isolation_and_ks4_pattern_to_propertyspec(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Build an isolated Kuzu DB in tmp_path so GraphwissenStore never writes to data/memory/*.
    isolated_kuzu_dir = tmp_path / "kuzu_db"
    kuzu_engine = KuzuCpgEngine(db_path=str(isolated_kuzu_dir), max_db_size_mb=128, reset_existing=False)
    try:
        assert kuzu_engine.conn is not None
        kuzu_engine.populate_seed_data(domain_catalog_path=str(CATALOG_PATH))
    finally:
        _close_kuzu(kuzu_engine)

    from src.sui_audit_workflow.real_framework_runner import RealFrameworkRunner

    def _isolated_kuzu_query(self: RealFrameworkRunner, db_path: str | None = None, iterations: int = 1) -> dict[str, Any]:
        eng = KuzuCpgEngine(db_path=str(isolated_kuzu_dir), max_db_size_mb=128, reset_existing=False, read_only=True)
        try:
            res = eng.run_w1_to_w10_multihop_queries(iterations=iterations)
            res["db_path"] = str(isolated_kuzu_dir)
            return res
        finally:
            _close_kuzu(eng)

    monkeypatch.setattr(RealFrameworkRunner, "query_kuzu_multihop_context", _isolated_kuzu_query)

    manager = KnowledgeIsolationManager()
    assert isinstance(manager.doku, DokuwissenStore)
    assert isinstance(manager.code, CodewissenStore)
    assert isinstance(manager.laufzeit, LaufzeitwissenStore)
    assert isinstance(manager.verifikation, VerifikationswissenStore)
    assert isinstance(manager.graph, GraphwissenStore)

    for store_obj, expected_name in (
        (manager.doku, "dokuwissen"),
        (manager.code, "codewissen"),
        (manager.laufzeit, "laufzeitwissen"),
        (manager.verifikation, "verifikationswissen"),
        (manager.graph, "graphwissen"),
    ):
        assert store_obj.store_dir == STORES_DIR / expected_name
        assert (store_obj.store_dir / "STORE_MANIFEST.json").exists()

    # S1 Store isolation boundary: DokuwissenStore rejects non-DOKUWISSEN RetrievalParameters.
    with pytest.raises(KnowledgeStoreIsolationViolation):
        manager.doku.query("Cetus", RetrievalParameters(source_class=SourceClass.CODEWISSEN), "PlannerAgent")
    with pytest.raises(KnowledgeStoreIsolationViolation):
        manager.route_query("unknown_store", {}, "PlannerAgent")  # type: ignore[arg-type]

    doku_hits = manager.route_query(
        SourceClass.DOKUWISSEN,
        {"query": "Cetus checked_shlw overflow", "params": RetrievalParameters(source_class=SourceClass.DOKUWISSEN, top_k=3)},
        "PlannerAgent",
    )
    assert any(hit.get("pattern_code") == "DOM-CETUS-SHLW-001" for hit in doku_hits)

    code_res = manager.route_query(
        SourceClass.CODEWISSEN,
        {"protocol": "Cetus_CLMM", "module": "clmm_math"},
        "RetrieverAgent",
    )
    assert code_res["protocol"] == "Cetus_CLMM"
    assert len(code_res["exposed_functions"]) >= 1

    laufzeit_res = manager.route_query(
        SourceClass.LAUFZEITWISSEN,
        {"tool_name": "movy_v0.0.4_sovereign_core"},
        "MemoryAgent",
    )
    assert laufzeit_res["parallax_replay"]["total_open_zerodays_verified"] >= 1

    verif_res = manager.route_query(
        SourceClass.VERIFIKATIONSWISSEN,
        {"package_id": "0x1eabed72", "module": "clmm_math"},
        "VerifierAgent",
    )
    assert len(verif_res) == 6

    graph_res = manager.route_query(
        SourceClass.GRAPHWISSEN,
        {"protocol": "NAVI_Prime", "params": GraphParameters()},
        "Orchestrator",
    )
    query_ids = {item["query_id"] for item in graph_res}
    assert "GRAPH_MANIFEST_373K" in query_ids
    assert {"W2", "W3", "W4", "W5", "W6"}.issubset(query_ids)

    # KS4: Pattern from advanced_domain_catalog.json -> PropertySpec -> compiled artifacts & DualGraph STALE.
    catalog = json.loads(CATALOG_PATH.read_text(encoding="utf-8"))
    cetus_pat = next(p for p in catalog["patterns"] if p["pattern_code"] == "DOM-CETUS-SHLW-001")
    spec = PropertySpec(
        property_id=cetus_pat["pattern_code"],
        intent=cetus_pat["discrepancy_summary"],
        target_versions=["pkg_cetus_v1"],
        state_bindings={
            "pool": StateBinding(
                object_id="0xcf994611_pool",
                object_type=cetus_pat["state_obj_type"],
                is_shared=True,
                field_keys=["liquidity", "sqrt_price"],
            )
        },
        preconditions=["shift < 256"],
        transition_scope=TransitionScope.TRANSACTION_BLOCK,
        observation=cetus_pat["formal_invariant"],
        source_refs=[cetus_pat["url"], cetus_pat["publisher"]],
        assumptions=["Sui Clock (0x6) monotonic"],
        backend_support={
            "sui_prover": CompilerStatus.SUPPORTED,
            "certora_cvlm": CompilerStatus.SUPPORTED,
            "parallax_replay": CompilerStatus.SUPPORTED,
        },
    )
    sui_spec = spec.compile_sui_prover_spec()
    cvlm_rule = spec.compile_certora_cvlm_rule()
    reg_test = spec.compile_move_regression_test()
    replay = spec.compile_parallax_replay()
    assert sui_spec["compiler_status"] == "SUPPORTED"
    assert cvlm_rule["compiler_status"] == "SUPPORTED"
    assert reg_test["compiler_status"] == "SUPPORTED"
    assert replay["ptb_simulation_payload"]["objects"] == ["0xcf994611_pool"]

    dg = DualGraph()
    dg.add_protocol_node(DualGraphElement("pkg_cetus_v1", "Package", "PROTOCOL_GRAPH", package_digest="pkg_cetus_v1"))
    dg.add_protocol_edge("pkg_cetus_v1", cetus_pat["pattern_code"], "HAS_SPEC", AssertionStatus.CONFIRMED)
    assert dg.apply_package_upgrade("pkg_cetus_v1", "pkg_cetus_v2") == 1
    assert dg.protocol_edges[0]["assertion_status"] == AssertionStatus.STALE.value


def test_c06c_isolated_kuzu_sqlite_cognee_sophia_restart_roundtrip(tmp_path: Path) -> None:
    mem_dir = tmp_path / "memory"
    kuzu_dir = mem_dir / "kuzu_db"
    sqlite_path = mem_dir / "asi_arch_memory.db"

    # Phase 1 (before restart): populate isolated Kuzu CPG + SQLite Sophia/Cognee/Graphnosis.
    kuzu1 = KuzuCpgEngine(db_path=str(kuzu_dir), max_db_size_mb=128, reset_existing=False)
    try:
        assert kuzu1.conn is not None
        stats = kuzu1.populate_seed_data(
            domain_catalog_path=str(CATALOG_PATH),
            triplets_data=[
                {
                    "mission_id": "MISSION-RANK1-E1-F2-F1",
                    "tier": "Tier_2_CausalChain",
                    "channel": "Zeit",
                    "producer": "E1",
                    "propagator": "F2",
                    "monetizer": "F1",
                    "bounty_score": 0.968,
                    "oracle_rule": "oracle_lag <= 15000ms",
                }
            ],
        )
        assert stats["domain_patterns"] == 94
        assert stats["missions"] == 1
        kuzu1.ingest_movy_repo_graph(
            calls=[("FN-entry_router", "FN-navi_liquidate", "router_shared_mutation")],
            skry_edges=[
                ("FN-navi_liquidate", "WRITES_SHARED", "NaviMarketReserve"),
                ("FN-navi_liquidate", "READS_FEED", "0x2::clock::Clock"),
                ("FN-navi_liquidate", "TAKES_CAP", "AdminCap"),
                ("PROTO-NAVI-V2", "UPGRADED_FROM", "PROTO-NAVI-V1"),
                ("EXEC-NAVI-V2", "PINNED_TO", "PROTO-NAVI-V2"),
            ],
        )
        w_before = kuzu1.run_w1_to_w10_multihop_queries(iterations=1)
        assert w_before["queries"]["W1"]["row_count"] == 1
        assert w_before["queries"]["W5"]["row_count"] >= 1
    finally:
        _close_kuzu(kuzu1)

    mem1 = SophiaEpisodicMemory(db_path=sqlite_path)
    try:
        graph1 = CogneePropertyGraph(mem1)
        feedback1 = CogneeFeedbackEngine(mem1)
        graphnosis1 = GraphnosisDualGraph(mem1)

        graph1.ingest_knowledge_seeds(SEED_DIR)
        topo_hash = mem1.compute_topology_hash("NAVI_Prime::lending::execute_liquidation")
        mem1.record_episode(
            topo_hash,
            "INV-E1-F2-F1",
            "NAVI_Prime::execute_liquidation",
            "dead_end_refuted",
            0.0,
            "Refuted under admin pause guard",
            package_digest="0xnavi_v1",
            package_version="v1",
            tool_version="movy-0.0.4",
        )
        engram_id = graphnosis1.register_engram("0xnavi_v1", "NAVI_Prime::execute_liquidation", initial_status="CONFIRMED")
        assert engram_id.startswith("GAI-")

        # 3x False Positives demote pattern in Cognee UCB1 penalty store.
        for idx in range(1, 4):
            tel = feedback1.extract_execution_telemetry(
                {
                    "exec_id": f"EXEC-FP-{idx}",
                    "tool_name": "movy_concolic",
                    "solver_family": "MOVY_SOVEREIGN",
                    "property_id": "PROP-E1-F2-F1",
                    "pattern_code": "DOM-NAVI-043",
                    "vacuous_requires_check": True,
                }
            )
            cog = feedback1.cognify_false_positive_and_harness_fix(tel)
            pen = feedback1.load_ucb1_penalty_and_rules(
                "DOM-NAVI-043",
                is_false_positive=cog["is_false_positive"],
                harness_fix=cog["harness_fix"],
                exec_id=tel["exec_id"],
                tool_name=tel["tool_name"],
                solver_family=tel["solver_family"],
                property_id=tel["property_id"],
            )
        assert pen.fp_count == 3
        assert pen.status == "DEMOTED_IN_BANDIT"
        assert pen.ucb1_penalty == pytest.approx(-0.40)
    finally:
        mem1.close()

    # Phase 2 (after simulated restart): reopen Kuzu & SQLite with reset_existing=False and verify full persistence.
    kuzu2 = KuzuCpgEngine(db_path=str(kuzu_dir), max_db_size_mb=128, reset_existing=False)
    try:
        assert kuzu2.conn is not None
        fn_rows, _ = kuzu2.query("MATCH (f:FunctionNode) RETURN count(f)")
        assert fn_rows[0][0] >= 94
        w_after = kuzu2.run_w1_to_w10_multihop_queries(iterations=1)
        assert w_after["queries"]["W1"]["row_count"] == 1
        assert w_after["queries"]["W6"]["row_count"] >= 1
    finally:
        _close_kuzu(kuzu2)

    mem2 = SophiaEpisodicMemory(db_path=sqlite_path)
    try:
        graph2 = CogneePropertyGraph(mem2)
        graphnosis2 = GraphnosisDualGraph(mem2)

        # S5: Sophia episode & Cognee demotion survive restart and influence next selection.
        cached = mem2.lookup_episode(topo_hash, "INV-E1-F2-F1")
        assert cached is not None
        assert cached["verdict"] == "dead_end_refuted"
        assert cached["cache_hit"] is True

        pen_row = mem2._conn.execute(
            "SELECT fp_count, ucb1_penalty, status FROM cognee_fp_penalties WHERE pattern_code = ?",
            ("DOM-NAVI-043",),
        ).fetchone()
        assert pen_row["fp_count"] == 3
        assert pen_row["status"] == "DEMOTED_IN_BANDIT"
        assert pen_row["ucb1_penalty"] == pytest.approx(-0.40)

        ev_count = mem2._conn.execute(
            "SELECT COUNT(*) FROM cognee_telemetry_events WHERE pattern_code = ?",
            ("DOM-NAVI-043",),
        ).fetchone()[0]
        assert ev_count == 3

        # Package upgrade after restart invalidates v1 recall & engram, reopening selection for v2.
        staled = graphnosis2.cascade_stale_on_upgrade("0xnavi_v1", "0xnavi_v2")
        assert engram_id in staled
        assert mem2.lookup_episode(topo_hash, "INV-E1-F2-F1") is None
        factual_after = graph2.query_edges_by_epistemic_plane(factual_only=True)
        assert len(factual_after) == 7
        assert any(e["edge_type"] == "UPGRADES_TO" for e in factual_after)

        # Offline Neo4j mirror fails closed without fabricating verified bounties.
        bridge = Neo4jMirrorBridge(bolt_uri="bolt://127.0.0.1:19999", memory=mem2)
        try:
            assert bridge.ping() is False
            assert bridge.verification_source_status == "offline_withheld"
            assert bridge.execute_anti_fp_cypher_gate() == []
            assert bridge.get_verified_bounties() == []
        finally:
            bridge.close()
    finally:
        mem2.close()


def test_c06c_swarm_consumer_selection_effect_and_restart_roundtrip(tmp_path: Path) -> None:
    sqlite_path = tmp_path / "swarm_c06c.db"
    feedback_path = tmp_path / "cognee_feedback.json"
    move_files = [
        {
            "package": "navi_pkg_v1",
            "path": "sources/oracle_pool.move",
            "source": """
            module navi_pkg::oracle_pool {
                public struct Pool has key {
                    id: UID,
                    reserve: u64
                }
                public fun update_from_oracle(pool: &mut Pool, price: u64, clock: &Clock) {
                    pool.reserve = price;
                }
            }
            """,
        }
    ]
    ctx_v1 = {
        "old_version": "pkg:v1",
        "new_version": "pkg:v2",
        "target_protocol": "NAVI_Prime",
        "integration_path": ["Pyth_Oracle_0x6", "navi_pkg::oracle_pool"],
        "legacy_objects": ["Pool"],
    }

    # Instance 1: verify real consumer readback of 94-pattern catalog + 12 seeds + bandit + Sophia persistence.
    swarm1 = ASIArchSwarmCoordinator(
        db_path=sqlite_path,
        feedback_json_path=feedback_path,
        bandit_use_priors=False,
    )
    try:
        assert swarm1.domain_catalog["total_patterns"] == 94
        assert len(swarm1.domain_catalog["patterns"]) == 94
        seed_hits = swarm1.search_defensive_corpus(
            "oracle timestamp freshness",
            domains_filter=["oracle_integrity"],
            top_k=2,
        )
        assert seed_hits[0]["record_id"] == "KNOW-SUI-ORACLE-INTEGRITY-001"
        assert "citations" in seed_hits[0] and len(seed_hits[0]["citations"]) >= 1

        run1 = swarm1.execute_phase_shifted_audit(
            move_files=move_files,
            run_id="RUN-C06C-1",
            target_commit="a" * 40,
        )
        assert run1["sophia_skipped_count"] == 0
        assert len(run1["candidates"]) >= 1

        first_arm, _ = swarm1.triplet_matrix.bandit.select_arm(context=ctx_v1)
        guided = swarm1.run_strategy_guided_verification(
            move_files=move_files,
            context_4d=ctx_v1,
            strategy_arm=first_arm,
            executor_fn=lambda plan, files: {
                "execution_status": "COMPLETED",
                "property_status": "NO_VIOLATION_OBSERVED",
                "findings_count": 0,
                "positive_reward": 0.0,
            },
            run_id="RUN-C06C-STRAT-1",
            target_commit="a" * 40,
        )
        assert guided["bandit_attribution"]["normalized_reward"] == 0.0
        # Pull remaining arms once so UCB scores are finite and deterministic across JSON key sort on reload.
        winning_arm = "wrapper_decimal_collateral_desync"
        for arm_id in tuple(swarm1.triplet_matrix.bandit.arms.keys()):
            if arm_id == first_arm:
                continue
            reward = 1.0 if arm_id == winning_arm else 0.0
            swarm1.triplet_matrix.bandit.record_reward(
                arm_id, reward, context=ctx_v1, mission_key="C06C-SEEDED", provenance="test_c06c"
            )
        expected_arm_before_restart, expected_ucb = swarm1.triplet_matrix.bandit.select_arm(context=ctx_v1)
        assert expected_arm_before_restart == winning_arm
    finally:
        swarm1.close()

    # Instance 2 (after restart): persisted bandit drives next arm and persisted Sophia episodes skip repeat analysis.
    swarm2 = ASIArchSwarmCoordinator(
        db_path=sqlite_path,
        feedback_json_path=feedback_path,
        bandit_use_priors=False,
    )
    try:
        reloaded_arm, reloaded_ucb = swarm2.triplet_matrix.bandit.select_arm(context=ctx_v1)
        assert reloaded_arm == expected_arm_before_restart == winning_arm
        assert reloaded_ucb == expected_ucb
        snap = swarm2.triplet_matrix.bandit.to_dict()
        assert snap["arms"][first_arm]["empirical_pulls"] >= 1.0
        assert snap["arms"][winning_arm]["empirical_reward_sum"] == 1.0

        run2 = swarm2.execute_phase_shifted_audit(
            move_files=move_files,
            run_id="RUN-C06C-2",
            target_commit="a" * 40,
        )
        assert run2["sophia_skipped_count"] >= 1
        assert run2["candidates"] == []
    finally:
        swarm2.close()
