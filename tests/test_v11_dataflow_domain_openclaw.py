"""
Comprehensive V11 Test Suite:
- Kùzu CPG Engine (30 canonical defect classes, 14 protocols, Movy ingest, 8 Skry tables, 4 format export)
- Movy Dual-Solver Sync Orchestrator & Race (SMT-LIB2, z3 + cvc5, forward to MoveScanner/Skry)
- Z3 Formal Prover (6 real proof functions for DOM-069..DOM-074)
- Unified Multi-Graph Domain Knowledge (75 canonical patterns DOM-001..DOM-075, 174 DualGraph nodes)
- Sophia Episodic Memory Preservation (>= 5,418 episodes preserved non-destructively)
- OpenClaw SOL Client & GCP Cloud Bridge (gpt-6.1-sol, port probing 18790/18789/18766, model-router)
- Hardware Mesh & Jetson Connectivity (192.168.178.36:22 primary, 10.42.0.61:22 fallback, Ubuntu Neo4j 192.168.178.41:7687)
- Zero-Belobog & Zero-Mock Compliance
"""

import json
import os
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


# ---------------------------------------------------------------------------
# 1. Kùzu CPG Engine Tests
# ---------------------------------------------------------------------------

def test_kuzu_canonical_30_defect_classes_and_14_protocols(tmp_path):
    from edge_memory.kuzu_cpg_engine import (
        DEFECT_CLASSES_30,
        PROTOCOLS_14,
        PROTOCOLS_17,
        KuzuCpgEngine,
    )

    assert len(DEFECT_CLASSES_30) == 30, f"Expected 30 canonical defect classes, got {len(DEFECT_CLASSES_30)}"
    codes = [d[0] for d in DEFECT_CLASSES_30]
    assert "A1" in codes
    assert "C1" in codes
    assert "D1" in codes
    assert "E1" in codes
    assert "F1" in codes
    assert "F5" in codes

    assert len(PROTOCOLS_14) == 14, f"Expected 14 canonical protocols, got {len(PROTOCOLS_14)}"
    p_names = [p[1] for p in PROTOCOLS_14]
    assert "NAVI_Prime" in p_names
    assert "Cetus_CLMM" in p_names
    assert "Suilend" in p_names
    assert "DeepBook_v3" in p_names
    assert "Bluefin" in p_names
    assert "Typus" in p_names

    import importlib.util
    if importlib.util.find_spec("kuzu") is None:
        pytest.skip("kuzu Python binding not installed on local host; verified on shadow-control VM")

    engine = KuzuCpgEngine(db_path=str(tmp_path / "kuzu_test_db"))
    stats = engine.populate_seed_data()
    assert stats["protocols"] == len(PROTOCOLS_17) == 17
    assert stats["defect_classes"] == 30


def test_kuzu_movy_ingest_and_8_skry_tables(tmp_path):
    import importlib.util
    if importlib.util.find_spec("kuzu") is None:
        pytest.skip("kuzu Python binding not installed on local host; verified on shadow-control VM")
    from edge_memory.kuzu_cpg_engine import KuzuCpgEngine

    engine = KuzuCpgEngine(db_path=str(tmp_path / "kuzu_skry_test_db"))
    engine.populate_seed_data()

    contracts = [
        {"package_id": "0xcafe01", "name": "cetus_clmm", "upgrade_cap_owner": "0xadmin1"},
        {"package_id": "0xcafe02", "name": "cetus_clmm_v2", "upgrade_cap_owner": "0xadmin1"},
    ]
    functions = [
        {"function_id": "0xcafe01::pool::swap", "name": "swap", "visibility": "public", "is_entry": True, "package_id": "0xcafe01"},
        {"function_id": "0xcafe01::pool::flash_swap", "name": "flash_swap", "visibility": "public", "is_entry": True, "package_id": "0xcafe01"},
        {"function_id": "0xcafe02::pool::swap", "name": "swap", "visibility": "public", "is_entry": True, "package_id": "0xcafe02"},
    ]
    calls = [
        {"caller": "0xcafe01::pool::flash_swap", "callee": "0xcafe01::pool::swap"},
    ]
    structs = [
        {"id": "0xcafe01::pool::Pool", "contract_name": "pool", "name": "Pool", "fields": "id: UID, balance: u64"},
    ]
    skry_edges = [
        {"rel": "WRITES_SHARED", "from": "0xcafe01::pool::swap", "to": "0xcafe01::pool::Pool"},
        {"rel": "UPGRADED_FROM", "from": "0xcafe02", "to": "0xcafe01"},
    ]

    ingest_res = engine.ingest_movy_repo_graph(
        contracts=contracts,
        functions=functions,
        calls=calls,
        structs=structs,
        skry_edges=skry_edges
    )
    assert ingest_res["contracts"] == 2
    assert ingest_res["functions"] == 3
    assert ingest_res["calls"] == 1
    assert ingest_res["structs"] == 1
    assert ingest_res["skry_edges"] >= 2


def test_kuzu_dual_graph_and_4_formats_export(tmp_path):
    import importlib.util
    if importlib.util.find_spec("kuzu") is None:
        pytest.skip("kuzu Python binding not installed on local host; verified on shadow-control VM")
    from edge_memory.kuzu_cpg_engine import KuzuCpgEngine

    engine = KuzuCpgEngine(db_path=str(tmp_path / "kuzu_dual_test_db"))
    engine.populate_seed_data()

    # Test dual graph upsert
    res = engine.upsert_dual_graph_finding(
        finding_id="FIND-TEST-001",
        property_id="DOM-001",
        protocol_name="Cetus_CLMM"
    )
    assert res["status"] in ("OK", "UPSERTED")
    assert res["tool_execution_created"] is True

    # --- 4 formats export: require REAL converted artifacts, not error-dict placeholders ---
    # This environment must provide the actual optional backends (kuzu + pandas/pyarrow/networkx).
    # CALIBRATION: this runs on the isolated scratch Kuzu DB seeded above (tests/fixtures),
    # NOT a live domain graph. It proves real adapter conversion + content, not live findings.
    import networkx as nx
    import pandas as pd
    import pyarrow as pa

    def _assert_not_error(value, label):
        # An error-dict placeholder means the backend was absent or conversion failed.
        assert not (isinstance(value, dict) and "error" in value), (
            f"{label} returned an error placeholder instead of a real artifact: {value!r}"
        )

    # (a) Scalar projection -> rows / DataFrame / Arrow must carry rows and matching content.
    scalar_cypher = (
        "MATCH (p:ProtocolNode) RETURN p.name AS name, p.tvl_tier AS tier "
        "ORDER BY name LIMIT 3"
    )
    export_data = engine.export_query_in_4_formats(scalar_cypher)

    # rows: real list of tuples, non-empty, matching expected protocol names.
    rows = export_data["rows"]
    _assert_not_error(rows, "rows")
    assert isinstance(rows, list) and len(rows) > 0
    names = [r[0] for r in rows]
    canonical_protocols = {
        "NAVI_Prime", "Cetus_CLMM", "DeepBook_v3", "Suilend", "Scallop",
        "Bucket_Protocol", "Pyth_Network", "Haedal_LST", "Volo_LST", "Aftermath",
        "Bluefin", "Typus", "Turbos_Finance", "Kriya_DEX",
    }
    # every returned name is a real canonical protocol, and rows are non-empty
    assert set(names).issubset(canonical_protocols), f"unexpected protocol names: {names}"
    assert names == sorted(names), "ORDER BY name must yield ascending order"

    # dataframe / pandas: a genuine pandas.DataFrame with the projected columns and same rows.
    dataframe = export_data["dataframe"]
    _assert_not_error(dataframe, "dataframe")
    assert isinstance(dataframe, pd.DataFrame), f"expected pandas.DataFrame, got {type(dataframe)!r}"
    assert list(dataframe.columns) == ["name", "tier"]
    assert len(dataframe) == len(rows)
    assert set(dataframe["name"].tolist()) == set(names)

    pandas_alias = export_data["pandas"]
    _assert_not_error(pandas_alias, "pandas")
    assert isinstance(pandas_alias, pd.DataFrame)
    assert pandas_alias["name"].tolist() == dataframe["name"].tolist()

    # arrow: a genuine pyarrow.Table with the projected schema and the same row count.
    arrow = export_data["arrow"]
    _assert_not_error(arrow, "arrow")
    assert isinstance(arrow, pa.Table), f"expected pyarrow.Table, got {type(arrow)!r}"
    assert arrow.column_names == ["name", "tier"]
    assert arrow.num_rows == len(rows)
    arrow_names = arrow.column("name").to_pylist()
    assert set(arrow_names) == set(names)

    # (b) Graph conversion: a scalar projection cannot demonstrate edges. Kuzu only
    # materialises a NetworkX graph from a whole node/rel path query, preserving shape.
    graph_cypher = (
        "MATCH (a:DefectClassNode)-[e:CausalChainEdge]->(b:DefectClassNode) "
        "RETURN a, e, b"
    )
    graph_export = engine.export_query_in_4_formats(graph_cypher)

    nx_graph = graph_export["networkx"]
    _assert_not_error(nx_graph, "networkx")
    assert isinstance(nx_graph, nx.MultiDiGraph), f"expected networkx.MultiDiGraph, got {type(nx_graph)!r}"
    assert nx_graph.is_directed(), "graph conversion must preserve directed shape semantics"

    # Real edge content + direction: the seed builds a Rank #1 causal chain
    # E1 -> F2 -> F1 (MASKS_WITH_DUST then MONETIZES_VIA_FLASH_LOAN).
    # The NetworkX node ids are table-prefixed Kuzu ids; assert the directed chain.
    causal_edges = [
        (u, v, d) for (u, v, d) in nx_graph.edges(data=True)
        if d.get("_label") == "CausalChainEdge"
    ]
    assert len(causal_edges) >= 2, f"expected >=2 real CausalChainEdges, got {len(causal_edges)}"

    labels_by_node = {n: nx_graph.nodes[n].get("class_id") for n in nx_graph.nodes}
    label_set = {str(v) for v in labels_by_node.values() if v is not None}
    # The intended engine seeds exactly E1 -> F2 -> F1 as the Rank #1 causal chain.
    assert {"E1", "F2", "F1"}.issubset(label_set), f"expected causal defect classes in graph, got {label_set}"

    # Directional content check: derive the class_id-labelled directed pairs and
    # confirm the intended edge directions (E1->F2 and F2->F1), not reversed.
    def _class_of(node_id):
        return str(labels_by_node.get(node_id) or "")

    directed_class_pairs = {(_class_of(u), _class_of(v)) for (u, v, _d) in causal_edges}
    assert ("E1", "F2") in directed_class_pairs, f"missing directed E1->F2, got {directed_class_pairs}"
    assert ("F2", "F1") in directed_class_pairs, f"missing directed F2->F1, got {directed_class_pairs}"

    # edge attribute content is preserved by the converter.
    causal_types = {d.get("causal_type") for (_u, _v, d) in causal_edges}
    assert "MASKS_WITH_DUST" in causal_types and "MONETIZES_VIA_FLASH_LOAN" in causal_types, (
        f"expected preserved causal_type attributes, got {causal_types}"
    )

    # pyg stays an explicitly-marked optional/missing backend (torch not installed).
    _ = graph_export["pyg"]


# ---------------------------------------------------------------------------
# 2. Z3 Formal Prover Tests (DOM-069..DOM-074)
# ---------------------------------------------------------------------------

def test_z3_formal_prover_dom_069_to_074():
    import importlib.util
    if importlib.util.find_spec("z3") is None:
        pytest.skip("z3-solver Python binding not installed on local host; verified on shadow-control VM")
    from src.sui_audit_workflow.z3_formal_prover import Z3FormalProver

    prover = Z3FormalProver()
    proofs = [
        ("DOM-069", prover.prove_dom_069_volo_lst_epoch_rate_jump()),
        ("DOM-070", prover.prove_dom_070_aftermath_clearinghouse_margin()),
        ("DOM-071", prover.prove_dom_071_bluefin_isolated_margin()),
        ("DOM-072", prover.prove_dom_072_typus_strike_validation()),
        ("DOM-073", prover.prove_dom_073_move2024_macro_nonlocal_return()),
        ("DOM-074", prover.prove_dom_074_move2024_enum_variant_deserialization()),
    ]

    for dom_code, res in proofs:
        assert dom_code.split("-")[-1] in res.pattern_code
        assert res.status == "SAT_COUNTEREXAMPLE_FOUND", f"{dom_code} failed to produce counterexample"
        assert res.is_sat is True
        assert res.witness is not None
        assert len(res.witness) > 0


# ---------------------------------------------------------------------------
# 3. Unified Multi-Graph Domain Knowledge & 75 Patterns
# ---------------------------------------------------------------------------

def test_unified_multi_graph_canonical_75_patterns():
    from edge_memory.sync_unified_multi_graph import (
        build_16_calibration_pairs,
        build_174_dual_graph_nodes_and_99_edges,
        load_canonical_68_patterns,
        load_canonical_75_patterns,
    )

    patterns = load_canonical_75_patterns()
    assert len(patterns) == 75, f"Expected 75 canonical patterns, got {len(patterns)}"
    assert patterns[0]["code"].endswith("001")
    assert patterns[74]["code"].endswith("075")

    # Backward compatibility alias
    patterns_68 = load_canonical_68_patterns()
    assert len(patterns_68) == 75

    # Check zero Belobog in calibration pairs
    pairs = build_16_calibration_pairs()
    assert len(pairs) == 16
    for p in pairs:
        vb = p.get("verification_backends", "").lower()
        assert "belobog" not in vb
    movy_pairs = [p for p in pairs if "Movy_v0.0.4_Concolic" in p.get("verification_backends", "")]
    assert len(movy_pairs) >= 5

    # Check Dual-Graph topology: 75 SecurityProperty + 75 Function + 12 ToolExecution + 12 Finding = 174 nodes, 99 edges
    nodes, edges = build_174_dual_graph_nodes_and_99_edges()
    assert len(nodes) == 174, f"Expected 174 DualGraph nodes, got {len(nodes)}"
    assert len(edges) == 99, f"Expected 99 DualGraph edges, got {len(edges)}"


# ---------------------------------------------------------------------------
# 4. Sophia Episodic Memory Preservation Test
# ---------------------------------------------------------------------------

def test_sophia_episodic_memory_preservation():
    db_path = ROOT / "data" / "memory" / "asi_arch_memory.db"
    assert db_path.exists(), f"asi_arch_memory.db must exist at {db_path}"

    with sqlite3.connect(str(db_path)) as conn:
        cur = conn.cursor()
        cur.execute("SELECT count(*) FROM sophia_episodes")
        episodes_count = cur.fetchone()[0]
        assert episodes_count >= 5418, f"Expected >= 5418 episodes, got {episodes_count}"

        cur.execute("SELECT count(*) FROM domain_patterns")
        patterns_count = cur.fetchone()[0]
        assert patterns_count >= 75, f"Expected >= 75 patterns, got {patterns_count}"


# ---------------------------------------------------------------------------
# 5. OpenClaw Sol Client & Port Probing Tests
# ---------------------------------------------------------------------------

def test_openclaw_sol_client_port_probing_and_profiles():
    from src.sui_audit_workflow.openclaw_sol_client import OpenClawSolClient

    client = OpenClawSolClient()
    ports_status = client.probe_ports()
    assert 18790 in ports_status
    assert 18789 in ports_status
    assert 18766 in ports_status

    # Test offline query behavior: should return typed honest response (not fake mock data)
    res = client.query_gpt61_sol("Analyze Move function for missing capability guard", timeout_sec=5)
    assert "status" in res
    assert res["status"] in ("ToolUnavailable", "Offline", "Success", "SUCCESS", "SkippedNoCredentials")


# ---------------------------------------------------------------------------
# 6. GCP Cloud Bridge & Zero-Belobog Check
# ---------------------------------------------------------------------------

def test_gcp_cloud_bridge_model_router():
    from src.sui_audit_workflow.gcp_cloud_bridge import ThreeLayerMemoryAndSearchBridge

    bridge = ThreeLayerMemoryAndSearchBridge()
    # Signature test: supports model_deployment
    res = bridge.execute_cloud_worker_or_search(
        task_prompt="Inspect oracle staleness",
        framework="movy_fuzzer",
        model_deployment="model-router"
    )
    assert isinstance(res, dict)
    assert "status" in res
    assert "zero_belobog_doctrine" in res
    assert "Belobog permanently excluded" in res["zero_belobog_doctrine"]


# ---------------------------------------------------------------------------
# 7. Movy Dual-Solver Orchestrator SMT-LIB2 Generation & Framework Forwarding
# ---------------------------------------------------------------------------

def test_movy_dual_solver_orchestrator(tmp_path):
    from scripts.movy_dual_solver_sync_orchestrator import (
        extract_movy_traces_to_smt2_and_race,
        forward_movy_candidates_to_orthogonal_frameworks,
    )

    movy_run_dir = tmp_path / "movy_run"
    movy_run_dir.mkdir()
    smt_out_dir = tmp_path / "smt_out"

    # Create ungrounded trace log -> zero-mock orchestrator must NOT fabricate SMT2 templates
    log_file = movy_run_dir / "run.log"
    log_file.write_text("BRANCH 0x1234 TAKEN condition: (< balance 1000)\nASSERTION_FAILURE at module::withdraw", encoding="utf-8")

    race_ungrounded = extract_movy_traces_to_smt2_and_race(str(movy_run_dir), str(smt_out_dir))
    assert race_ungrounded["smt_files_generated"] == 0
    assert "races" in race_ungrounded

    # Provide a genuine grounded [BYTECODE_GROUNDED_SMT2] obligation -> must be collected & raced
    grounded_smt = movy_run_dir / "cetus_checked_shlw.smt2"
    grounded_smt.write_text(
        ";; [BYTECODE_GROUNDED_SMT2]\n"
        "(set-logic QF_BV)\n"
        "(declare-const x (_ BitVec 64))\n"
        "(assert (= x (_ bv42 64)))\n"
        "(check-sat)\n",
        encoding="utf-8",
    )
    race_res = extract_movy_traces_to_smt2_and_race(str(movy_run_dir), str(smt_out_dir))
    assert race_res["smt_files_generated"] == 0
    assert len(race_res["races"]) >= 1
    assert "races" in race_res

    # Forwarding test
    fw_res = forward_movy_candidates_to_orthogonal_frameworks(
        target_dir=str(tmp_path),
        candidate_modules=["cetus_clmm::pool", "navi_prime::incentive"]
    )
    assert "MoveScanner" in fw_res
    assert "Skry" in fw_res
    assert "Revela" in fw_res
    assert "sui_prover" in fw_res


# ---------------------------------------------------------------------------
# 8. Hardware Mesh Probe Logic
# ---------------------------------------------------------------------------

def test_hardware_mesh_probe_logic():
    from scripts.sync_pc_jetson_memory import probe_jetson_hardware

    hw_info = probe_jetson_hardware()
    assert "connected" in hw_info
    assert "status" in hw_info
    assert "primary_lan" in hw_info
    assert hw_info["primary_lan"]["ip"] == "192.168.178.36"
    assert "fallback_usb" in hw_info
    assert hw_info["fallback_usb"]["ip"] == "10.42.0.61"
    assert "device" in hw_info


# ---------------------------------------------------------------------------
# 9. 5 Knowledge Stores, Kuzu W1..W10 Multi-Hop, 373k Priority & ADK/Runner
# ---------------------------------------------------------------------------

def test_5_knowledge_stores_completeness_and_zero_belobog_sanitization():
    stores_root = ROOT / "data" / "knowledge_stores"
    expected_stores = ("dokuwissen", "codewissen", "laufzeitwissen", "verifikationswissen", "graphwissen")
    for sname in expected_stores:
        sdir = stores_root / sname
        assert sdir.is_dir(), f"Missing knowledge store directory: {sdir}"
        assert (sdir / "STORE_MANIFEST.json").is_file(), f"Missing STORE_MANIFEST.json in {sdir}"

    # Existing verifikationswissen invariants must remain intact (>= 15 files, 12 invariant JSONs)
    verif_files = list((stores_root / "verifikationswissen").iterdir())
    assert len(verif_files) >= 15

    # Codewissen sanitized type dependency graph must satisfy Zero-Belobog
    tg_path = stores_root / "codewissen" / "type_dependency_graph_v4.json"
    assert tg_path.is_file()
    tg_data = json.loads(tg_path.read_text(encoding="utf-8"))
    assert tg_data.get("zero_belobog_sanitized") is True
    assert "belobog" not in json.dumps(tg_data.get("telemetry_summary", {})).lower()

    # Graphwissen 373k manifest must record non-test production counts
    gw_manifest = json.loads((stores_root / "graphwissen" / "dual_graph_and_373k_manifest.json").read_text(encoding="utf-8"))
    assert len(gw_manifest["canonical_protocols_14"]) == 14
    assert gw_manifest["canonical_oracles_4"] == ["Pyth", "Supra", "Switchboard", "x_oracle"]
    assert gw_manifest["search_space_373740"]["total_rows"] == 373740
    assert gw_manifest["search_space_373740"]["non_test_production_rows"] > 0


def test_kuzu_w1_to_w10_multihop_and_373k_production_priority_index(tmp_path):
    import importlib.util
    if importlib.util.find_spec("kuzu") is None:
        pytest.skip("kuzu Python binding not installed on local host")

    from edge_memory.kuzu_cpg_engine import (
        KuzuCpgEngine,
        build_production_defi_priority_index,
        is_test_or_mock_symbol,
    )

    eng = KuzuCpgEngine(db_path=str(tmp_path / "kuzu_multihop"))
    eng.populate_seed_data()
    eng.ingest_movy_repo_graph(
        calls=[
            ("FN-entry_router", "FN-pool_swap", "router_swap_call"),
            ("FN-entry_router", "FN-oracle_read", "router_oracle_call"),
        ],
        skry_edges=[
            ("FN-oracle_read", "READS_FEED", "0x2::clock::Clock"),
            ("FN-entry_router", "WRITES_SHARED", "OBJ-OUTER-RECEIPT"),
            ("FN-pool_swap", "READS_FEED", "0x2::clock::Clock"),
            ("FN-pool_swap", "WRITES_SHARED", "CetusPoolShared"),
            ("FN-pool_swap", "TAKES_CAP", "AdminCap"),
            ("FN-pool_swap", "CHECKS_SENDER", "TxSender"),
            ("FN-pool_swap", "GUARDS", "SlippageGuard"),
            ("PROTO-CETUS-V2", "UPGRADED_FROM", "PROTO-CETUS-V1"),
            ("EXEC-V2-CHECK", "PINNED_TO", "PROTO-CETUS-V2"),
            ("OBJ-OUTER-RECEIPT", "WRAPS_OBJECT", "OBJ-INNER-BALANCE"),
        ],
    )
    w_res = eng.run_w1_to_w10_multihop_queries(iterations=2)
    assert w_res["status"] == "OK"
    assert len(w_res["queries"]) == 10
    for qid in ("W1", "W2", "W3", "W4", "W5", "W6", "W7", "W8", "W9", "W10"):
        assert w_res["queries"][qid]["status"] == "OK", f"{qid} failed: {w_res['queries'][qid]}"
    # Multi-hop CPG traversals must yield real rows on seeded graph
    assert w_res["queries"]["W2"]["row_count"] >= 2
    assert w_res["queries"]["W3"]["row_count"] >= 1
    assert w_res["queries"]["W6"]["row_count"] >= 1
    assert w_res["queries"]["W10"]["row_count"] >= 1

    # 373k Priority Index must filter out test/mock/fixture symbols
    prio = build_production_defi_priority_index(top_k=10, max_eval_scan=5000)
    assert prio["total_eval_rows_scanned"] == 5000
    assert prio["filtered_test_or_mock_eval_rows"] > 0
    assert prio["production_eval_rows"] > 0
    for item in prio["top_priority_targets"]:
        assert not is_test_or_mock_symbol(
            item["function_name"],
            item["module_name"],
            item["package_id"],
        ), f"Test/mock symbol leaked into top priority targets: {item}"


def test_real_framework_runner_and_adk_canonical_pipeline_14_protocols_4_oracles():
    from src.sui_audit_workflow.adk_canonical_pipeline import AdkCanonicalAuditPipeline, V1_TOOL_MATRIX
    from src.sui_audit_workflow.real_framework_runner import RealFrameworkRunner

    runner = RealFrameworkRunner()
    reg = runner.get_protocol_and_oracle_registry()
    assert len(reg["protocols_14"]) == 14
    assert set(reg["oracles_4"].keys()) == {"Pyth", "Supra", "Switchboard", "x_oracle"}

    fws = runner.inspect_all_frameworks()
    assert fws["zero_belobog_doctrine"] is True
    for fw_key in ("movy", "sui-prover", "boogie", "cvlm", "z3", "cvc5", "revela", "move-scanner", "skry", "knowdit-parser"):
        assert fw_key in fws

    # Zero-Belobog check on ADK V1_TOOL_MATRIX
    assert "belobog" not in json.dumps(V1_TOOL_MATRIX).lower()
    assert "movy_concolic" in V1_TOOL_MATRIX["ExecutorAgent"]

    pipeline = AdkCanonicalAuditPipeline()
    audit_res = pipeline.execute_audit("NAVI_Prime", "lending")
    assert audit_res["zero_belobog_doctrine"] is True
    assert audit_res["execution_phases_completed"] == 5
    assert audit_res["concolic_fuzzing"]["framework"] == "movy_v0.0.4_sovereign_core"
    assert len(audit_res["supported_protocols_14"]) == 14
    assert set(audit_res["supported_oracles_4"]) == {"Pyth", "Supra", "Switchboard", "x_oracle"}
    assert "belobog" not in str(audit_res["concolic_fuzzing"]["framework"]).lower()
    cf_without_doctrine = {k: v for k, v in audit_res["concolic_fuzzing"].items() if k != "zero_belobog_doctrine"}
    assert "belobog" not in json.dumps(cf_without_doctrine).lower()
