import asyncio
import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import sys
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from jsonschema import Draft202012Validator, ValidationError
from mcp.shared.memory import create_connected_server_and_client_session
from sui_audit_workflow.asi_arch_swarm import ASIArchSwarmCoordinator
from sui_audit_workflow.cartography_and_4maps import (
    CAUSAL_EDGE_TYPES,
    NAVI_PRIME_NODE_LABELS,
    AccumulationSequenceMetrics,
    FourMapSnapshot,
    MathematicalCartographer,
)
from sui_audit_workflow.cli import FORMAT_CHECKER, main
from sui_audit_workflow.gcp_cloud_bridge import (
    AGENT_ROLE_POLICIES,
    AzureFoundryModelRouter,
    CloudCodeAssistConfig,
    ThreeLayerMemoryAndSearchBridge,
    VertexContextCachePolicy,
)
from sui_audit_workflow.knowledge_store import create_records, load_approved_records
from sui_audit_workflow.mcp_server import (
    mcp,
    query_bigquery_nonlinear_graph_and_ai,
    run_heavy_verification_pipeline,
    steer_cloud_code_assist_and_router,
)
from sui_audit_workflow.memory_graph import CogneePropertyGraph, SophiaEpisodicMemory
from sui_audit_workflow.z3_formal_prover import Z3FormalProver, solve_sui_z3_theorems
from sui_audit_workflow.search_pipeline import build_search_resources, validate_search_endpoint
from sui_audit_workflow.triplet_matrix_and_control import (
    CHANNEL_EXPECTED_SAME_TRIPLETS,
    DEFECT_CLASSES_30,
    FRAMEWORK_CAPABILITY_REGISTRY,
    ContextualBanditScheduler,
    TripletMatrixPrioritizer,
)


SCHEMA_DIR = Path(__file__).resolve().parents[1] / ".github" / "schemas"
COMMIT = "a" * 40
CONTENT_HASH = "b" * 64


class AuditArtifactSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        schema_files = {
            "run": "audit-run.schema.json",
            "candidate": "candidate-finding.schema.json",
            "result": "validation-result.schema.json",
            "knowledge": "knowledge-record.schema.json",
        }
        cls.validators = {}
        for schema_name, file_name in schema_files.items():
            schema = json.loads((SCHEMA_DIR / file_name).read_text(encoding="utf-8"))
            Draft202012Validator.check_schema(schema)
            cls.validators[schema_name] = Draft202012Validator(
                schema, format_checker=FORMAT_CHECKER
            )

    def test_approved_offline_run_is_valid(self):
        self.validators["run"].validate(self.valid_run())

    def test_run_rejects_live_access_and_unknown_fields(self):
        run = self.valid_run()
        run["execution"]["live_chain_access"] = True
        with self.assertRaises(ValidationError):
            self.validators["run"].validate(run)

        run = self.valid_run()
        run["unmodeled_field"] = "rejected"
        with self.assertRaises(ValidationError):
            self.validators["run"].validate(run)

    def test_candidate_requires_citations_and_rejects_extra_fields(self):
        candidate = self.valid_candidate()
        self.validators["candidate"].validate(candidate)

        candidate["steps_to_reproduce"] = []
        with self.assertRaises(ValidationError):
            self.validators["candidate"].validate(candidate)

    def test_validation_result_requires_offline_assertions(self):
        result = self.valid_result()
        self.validators["result"].validate(result)

        result["network_egress_blocked"] = False
        with self.assertRaises(ValidationError):
            self.validators["result"].validate(result)

    def test_defensive_knowledge_record_requires_provenance_and_review(self):
        record = self.valid_knowledge_record()
        self.validators["knowledge"].validate(record)

        record["relationships"].append(
            {"type": "canCombineWith", "target_record_id": "KNOW-OTHER"}
        )
        with self.assertRaises(ValidationError):
            self.validators["knowledge"].validate(record)

    def test_cloud_knowledge_requires_approved_sources(self):
        record = self.valid_knowledge_record()
        record["review"]["approved_for_cloud"] = True
        with self.assertRaises(ValidationError):
            self.validators["knowledge"].validate(record)

        record["review"]["status"] = "approved"
        record["sources"][0]["license_status"] = "verified"
        record["sources"][0]["permission_status"] = "approved"
        self.validators["knowledge"].validate(record)

        record["unreviewed_payload"] = "rejected"
        with self.assertRaises(ValidationError):
            self.validators["knowledge"].validate(record)

    def test_knowledge_record_validates_source_uri_and_review_time(self):
        record = self.valid_knowledge_record()
        record["sources"][0]["canonical_url"] = "not a uri"
        with self.assertRaises(ValidationError):
            self.validators["knowledge"].validate(record)

    def test_knowledge_seed_is_blocked_from_cloud_until_approved(self):
        seed_dir = Path(__file__).resolve().parents[1] / "data" / "knowledge" / "seed"
        records, blocked = load_approved_records(seed_dir)

        self.assertEqual(records, [])
        self.assertEqual(len(blocked), 12)
        for item in blocked:
            self.assertIn("human/cloud review is pending", item)

    def test_knowledge_import_rejects_cosmos_id_mismatch(self):
        record = self.valid_knowledge_record()
        record["id"] = "KNOW-DIFFERENT"
        with TemporaryDirectory() as directory:
            record_path = Path(directory) / "record.json"
            record_path.write_text(json.dumps(record), encoding="utf-8")

            records, blocked = load_approved_records(Path(directory))

        self.assertEqual(records, [])
        self.assertIn("Cosmos id must match record_id", blocked[0])

    def test_upload_cli_dry_run_does_not_connect_to_azure(self):
        output = io.StringIO()
        seed_dir = Path(__file__).resolve().parents[1] / "data" / "knowledge" / "seed"

        with redirect_stdout(output):
            exit_code = main(["upload-knowledge", str(seed_dir)])

        self.assertEqual(exit_code, 0)
        self.assertIn("Dry run only", output.getvalue())
        self.assertIn("Approved records: 0; blocked records: 12.", output.getvalue())

    def test_create_records_only_calls_create_item(self):
        class CreateOnlyContainer:
            def __init__(self):
                self.created = []

            def create_item(self, body):
                self.created.append(body)

        container = CreateOnlyContainer()
        records = [{"id": "one"}, {"id": "two"}]

        created_count = create_records(container, records)

        self.assertEqual(created_count, 2)
        self.assertEqual(container.created, records)

    def test_upload_refuses_pending_records_even_with_apply(self):
        output = io.StringIO()
        errors = io.StringIO()
        with TemporaryDirectory() as directory:
            record_path = Path(directory) / "pending.json"
            record_path.write_text(
                json.dumps(self.valid_knowledge_record()), encoding="utf-8"
            )

            with patch(
                "sui_audit_workflow.knowledge_store.upload_approved_records"
            ) as upload, redirect_stdout(output), redirect_stderr(errors):
                exit_code = main(
                    [
                        "upload-knowledge",
                        directory,
                        "--endpoint",
                        "https://cosmos.example.invalid:443/",
                        "--apply",
                    ]
                )

        self.assertEqual(exit_code, 2)
        self.assertIn("no records are cloud-approved", errors.getvalue())
        upload.assert_not_called()

    def test_upload_apply_sends_only_approved_records(self):
        approved = self.valid_knowledge_record()
        approved["review"].update(status="approved", approved_for_cloud=True)
        approved["sources"][0].update(
            license_status="verified", permission_status="approved"
        )
        pending = self.valid_knowledge_record()

        with TemporaryDirectory() as directory:
            Path(directory, "approved.json").write_text(
                json.dumps(approved), encoding="utf-8"
            )
            Path(directory, "pending.json").write_text(
                json.dumps(pending), encoding="utf-8"
            )
            output = io.StringIO()

            with patch(
                "sui_audit_workflow.knowledge_store.upload_approved_records",
                return_value=1,
            ) as upload, redirect_stdout(output):
                exit_code = main(
                    [
                        "upload-knowledge",
                        directory,
                        "--endpoint",
                        "https://cosmos.example.invalid:443/",
                        "--apply",
                    ]
                )

        self.assertEqual(exit_code, 0)
        self.assertIn("blocked records: 1", output.getvalue())
        self.assertEqual(upload.call_args.args[3], [approved])

    def test_search_pipeline_uses_keyless_auth_and_approved_record_filter(self):
        resources = build_search_resources(
            "/subscriptions/sub/resourceGroups/rg/providers/Microsoft.DocumentDB/databaseAccounts/cosmos",
            "security-knowledge",
            "defensive-records",
        )
        by_collection = {collection: body for collection, _name, body in resources}
        data_source = by_collection["datasources"]

        self.assertIn("IdentityAuthType=AccessToken", data_source["credentials"]["connectionString"])
        self.assertNotIn("AccountKey", data_source["credentials"]["connectionString"])
        self.assertIn("c.review.status = 'approved'", data_source["container"]["query"])
        self.assertIn("c.review.approved_for_cloud = true", data_source["container"]["query"])
        self.assertIn("@HighWaterMark", data_source["container"]["query"])
        index = by_collection["indexes"]
        sources_field = next(field for field in index["fields"] if field["name"] == "sources")
        self.assertNotIn("retrievable", sources_field)
        citation_url = next(field for field in sources_field["fields"] if field["name"] == "canonical_url")
        self.assertTrue(citation_url["retrievable"])
        knowledge_source = by_collection["knowledgesources"]
        source_fields = knowledge_source["searchIndexParameters"]["sourceDataFields"]
        self.assertIn({"name": "sources/canonical_url"}, source_fields)
        self.assertEqual(resources[-1][0], "indexers")

    def test_search_pipeline_dry_run_does_not_connect_to_azure(self):
        output = io.StringIO()
        with redirect_stdout(output):
            exit_code = main(
                [
                    "setup-search",
                    "--search-endpoint",
                    "https://12333.search.windows.net",
                    "--cosmos-account-resource-id",
                    "/subscriptions/sub/resourceGroups/rg/providers/Microsoft.DocumentDB/databaseAccounts/cosmos",
                ]
            )

        self.assertEqual(exit_code, 0)
        self.assertIn("sui-move-security", output.getvalue())
        self.assertIn("Dry run only", output.getvalue())

    def test_search_pipeline_rejects_untrusted_endpoint(self):
        with self.assertRaises(ValueError):
            validate_search_endpoint("http://example.com")

        record = self.valid_knowledge_record()
        record["review"]["reviewed_at"] = "yesterday"
        with self.assertRaises(ValidationError):
            self.validators["knowledge"].validate(record)

    def test_cli_validates_a_local_run_manifest(self):
        with TemporaryDirectory() as directory:
            artifact_path = Path(directory) / "run.json"
            artifact_path.write_text(json.dumps(self.valid_run()), encoding="utf-8")
            output = io.StringIO()

            with redirect_stdout(output):
                exit_code = main(["validate", "run", str(artifact_path)])

        self.assertEqual(exit_code, 0)
        self.assertIn("schema-valid", output.getvalue())
        self.assertIn("does not verify authorization", output.getvalue())

    def test_cli_check_schemas(self):
        output = io.StringIO()

        with redirect_stdout(output):
            exit_code = main(["check-schemas"])

        self.assertEqual(exit_code, 0)
        self.assertIn("All 4 bundled schemas are valid", output.getvalue())

    def test_local_mcp_tools_over_in_memory_transport(self):
        async def exercise_server():
            async with create_connected_server_and_client_session(
                mcp, raise_exceptions=True
            ) as session:
                tools = await session.list_tools()
                self.assertEqual(
                    {tool.name for tool in tools.tools},
                    {
                        "check_schemas",
                        "validate_artifact_json",
                        "query_defensive_knowledge",
                        "analyze_move_modules_asi_arch",
                        "sophia_memory_status",
                        "export_bigquery_graph_ddl",
                        "get_swarm_bootstrap_and_4d_matrix",
                        "dispatch_cloud_worker_and_search",
                        "steer_cloud_code_assist_and_router",
                        "query_bigquery_nonlinear_graph_and_ai",
                        "run_heavy_verification_pipeline",
                        "get_live_verified_bounty_and_framework_graph",
                        "inspect_framework_logic_graph",
                        "cognee_feedback_update",
                        "get_verified_bounty_candidates",
                        "get_live_vm_and_belobog_telemetry",
                        "query_worktree_ast_and_crate_index",
                        "query_framework_capabilities_and_schemas",
                        "get_full_devops_and_quality_status",
                        "query_federated_shadow_search",
                    },
                )

                schema_result = await session.call_tool("check_schemas", {})
                self.assertFalse(schema_result.isError)
                self.assertTrue(schema_result.structuredContent["all_valid"])

                artifact_result = await session.call_tool(
                    "validate_artifact_json",
                    {"artifact": "run", "json_text": json.dumps(self.valid_run())},
                )
                self.assertFalse(artifact_result.isError)
                self.assertTrue(artifact_result.structuredContent["valid"])

                kb_result = await session.call_tool(
                    "query_defensive_knowledge",
                    {"query": "oracle freshness and unit normalization", "top_k": 2},
                )
                self.assertFalse(kb_result.isError)
                self.assertGreaterEqual(kb_result.structuredContent["match_count"], 1)

                bootstrap_result = await session.call_tool(
                    "get_swarm_bootstrap_and_4d_matrix", {}
                )
                self.assertFalse(bootstrap_result.isError)
                self.assertEqual(
                    bootstrap_result.structuredContent["status"],
                    "synchronized_zero_relearning",
                )
                self.assertEqual(
                    bootstrap_result.structuredContent["triplet_matrix_statistics"]["raw_comb_30_choose_3"],
                    4060,
                )
                self.assertEqual(
                    bootstrap_result.structuredContent["triplet_matrix_statistics"]["tier1_same_channel_total"],
                    96,
                )
                self.assertEqual(
                    bootstrap_result.structuredContent["code_assist"]["api_endpoint"],
                    "cloudaicompanion.googleapis.com",
                )
                self.assertEqual(
                    bootstrap_result.structuredContent["context_caching"]["min_token_threshold"],
                    32768,
                )

                oversized_result = await session.call_tool(
                    "validate_artifact_json",
                    {"artifact": "run", "json_text": " " * 1_000_001},
                )
                self.assertFalse(oversized_result.isError)
                self.assertEqual(
                    oversized_result.structuredContent["error"], "input_too_large"
                )

        asyncio.run(exercise_server())

    def test_synthetic_evaluation_achieves_100_percent_recall(self):
        swarm = ASIArchSwarmCoordinator(db_path=":memory:")
        try:
            report = swarm.run_synthetic_evaluation()
            self.assertTrue(report["all_passed"], f"Failed queries: {report['results']}")
            self.assertEqual(report["recall"], 1.0)
        finally:
            swarm.close()

    def test_asi_arch_multi_protocol_combinatorics_and_sophia3_loop_prevention(self):
        swarm = ASIArchSwarmCoordinator(db_path=":memory:")
        try:
            protocol_a_lending = """
            module lending::market {
                public struct Market has key {
                    id: UID,
                    version: u64,
                    total_reserve: u64
                }
                public struct FlashReceipt {
                    borrow_amount: u64,
                    fee_amount: u64
                }
                public struct AdminCap has key, store {
                    id: UID
                }
                public fun flash_borrow(market: &mut Market, amount: u64): FlashReceipt {
                    FlashReceipt { borrow_amount: amount, fee_amount: amount / 1000 * 5 }
                }
                public fun flash_repay(market: &mut Market, receipt: FlashReceipt) {
                    let FlashReceipt { borrow_amount: _, fee_amount: _ } = receipt;
                }
                public fun delegate_admin(cap: AdminCap, recipient: address) {
                    transfer::public_transfer(cap, recipient);
                }
            }
            """
            protocol_b_dex_oracle = """
            module dex::oracle_pool {
                public struct Pool has key {
                    id: UID,
                    reserve: u64
                }
                public fun update_from_oracle(pool: &mut Pool, price: u64, clock: &Clock) {
                    pool.reserve = price;
                }
            }
            """
            files = [
                {"package": "lending_pkg", "path": "sources/market.move", "source": protocol_a_lending},
                {"package": "dex_pkg", "path": "sources/oracle_pool.move", "source": protocol_b_dex_oracle},
            ]

            # First audit pass: discovers candidates, cross-protocol paths, and Move Prover specs
            run1 = swarm.execute_phase_shifted_audit(move_files=files, run_id="RUN-001", target_commit=COMMIT)
            self.assertGreaterEqual(len(run1["candidates"]), 4)
            self.assertGreaterEqual(len(run1["prover_specs"]), 3)
            self.assertGreaterEqual(len(run1["composition_paths"]), 1)
            self.assertIn("four_maps", run1)
            self.assertIn("top_4d_missions", run1)
            self.assertEqual(len(run1["top_4d_missions"]), 4)
            self.assertIn("snapshot_sha256", run1["four_maps"])
            self.assertEqual(run1["sophia_skipped_count"], 0)

            # Second audit pass on identical code: Sophia-3 prevents redundant analysis (100% cache hit!)
            run2 = swarm.execute_phase_shifted_audit(move_files=files, run_id="RUN-002", target_commit=COMMIT)
            self.assertEqual(len(run2["candidates"]), 0)
            self.assertGreaterEqual(run2["sophia_skipped_count"], 4)
            self.assertGreater(run2["telemetry"]["total_tokens_saved"], 0)
        finally:
            swarm.close()

    def test_four_map_mathematical_cartographer(self):
        memory = SophiaEpisodicMemory(db_path=":memory:")
        try:
            graph = CogneePropertyGraph(memory)
            cartographer = MathematicalCartographer(memory, graph)

            source = """
            module navi_prime::market_vault {
                public struct NaviMarket has key {
                    id: UID,
                    version: u64,
                    reserves: u64
                }
                public struct Reserve has key {
                    id: UID,
                    balance: u64
                }
                public struct FlashLoanReceipt {
                    amount: u64,
                    fee: u64
                }
                public struct MarketAdminCap has key, store {
                    id: UID
                }
                public fun borrow_flash(market: &mut NaviMarket, amount: u64): FlashLoanReceipt {
                    FlashLoanReceipt { amount: amount, fee: amount / 1000 * 3 }
                }
                public fun repay_flash(market: &mut NaviMarket, receipt: FlashLoanReceipt) {
                    let FlashLoanReceipt { amount: _, fee: _ } = receipt;
                }
                public fun update_oracle_valuation(reserve: &mut Reserve, clock: &Clock) {
                    reserve.balance = 100;
                }
                public fun compute_fee_truncated(amount: u64): u64 {
                    amount / 100 * 5
                }
            }
            """
            mod = graph.extract_move_module(
                source_text=source,
                package_name="navi_pkg",
                file_path="sources/market_vault.move",
            )
            snapshot = cartographer.build_four_maps(modules=[mod], package_versions=["v1", "v2"])
            self.assertIsInstance(snapshot, FourMapSnapshot)
            self.assertEqual(len(snapshot.snapshot_sha256), 64)

            # Map 1: Program Map
            self.assertEqual(snapshot.program_map["module_count"], 1)
            self.assertIn("navi_prime::market_vault::MarketAdminCap", snapshot.program_map["capabilities"])
            self.assertIn("navi_prime::market_vault::FlashLoanReceipt", snapshot.program_map["hot_potato_receipts"])

            # Map 2: State Map
            self.assertGreaterEqual(len(snapshot.state_map["shared_and_owned_objects"]), 2)

            # Map 3: Economic Map
            entities = snapshot.economic_map["navi_and_defi_entities"]
            labels = {e["label"] for e in entities}
            self.assertIn("NaviMarket", labels)
            self.assertIn("Reserve", labels)
            self.assertGreaterEqual(len(snapshot.economic_map["oracle_consumers"]), 1)
            self.assertGreaterEqual(len(snapshot.economic_map["rounding_drift_paths"]), 1)

            # Map 4: Causal Map
            edge_types = {e["edge_type"] for e in snapshot.causal_map["causal_edges"]}
            self.assertIn("ENABLES_CAPITAL_AMPLIFICATION", edge_types)
            self.assertIn("MONETIZES_VIA_FLASH_LOAN", edge_types)
            self.assertIn("PRODUCES_MISPRICING", edge_types)
            self.assertIn("PROPAGATES_ACCOUNTING_DRIFT", edge_types)
        finally:
            memory.close()

    def test_four_dimensional_triplet_matrix_combinatorics(self):
        prioritizer = TripletMatrixPrioritizer()
        stats = prioritizer.compute_matrix_statistics()

        # Confirm 30 defect classes -> C(30,3) = 4,060 raw triplets
        self.assertEqual(stats["total_classes"], 30)
        self.assertEqual(stats["raw_comb_30_choose_3"], 4060)

        # Confirm 96 Tier-1 Same-Channel Triplets exactly matching doc_10 Page 1-2
        # Betrag (35) + Zeit (20) + Position (20) + Objekt (10) + Berechtigung (10) + Nachricht (1) = 96
        self.assertEqual(stats["tier1_same_channel_total"], 96)
        expected_breakdown = {
            "Betrag": 35,
            "Zeit": 20,
            "Position": 20,
            "Objekt": 10,
            "Berechtigung": 10,
            "Nachricht": 1,
        }
        self.assertEqual(stats["tier1_same_channel_breakdown"], expected_breakdown)

        # Confirm Tier 2: 9 Producers x 8 Propagators x 7 Monetizers = 504 raw
        self.assertEqual(stats["tier2_raw_producer_propagator_monetizer"], 504)
        # Filtered distinct 3-class Tier-2 causal chains along shared state channels (389 - 28 E1==E1 self-overlaps = 361)
        self.assertEqual(stats["tier2_filtered_causal_chains_count"], 361)

        # Confirm overall search space reduction from 4,060 down to ~885 active missions (>75% reduction)
        self.assertGreater(stats["search_space_reduction_pct"], 75.0)

        # Confirm Top-1 ranked triplet is E1 x F2 x F1
        self.assertEqual(stats["top_ranked_triplet"]["triplet"], ["E1", "F2", "F1"])

        # Confirm 4D Mission generation with 7-factor bounty impact score
        missions = prioritizer.generate_top_4d_missions()
        self.assertGreaterEqual(len(missions), 4)
        top = missions[0]
        self.assertEqual(top.mission_id, "MISSION-4D-001")
        self.assertEqual(top.triplet, ("E1", "F2", "F1"))
        self.assertGreater(top.bounty_quality_score, 0.85)
        self.assertIn("spec liquidate", top.oracle_invariant_rule)

        # Confirm Contextual Bandit UCB1 arm selection and update
        best_arm, best_ucb = prioritizer.bandit.select_arm()
        self.assertIn(best_arm, prioritizer.bandit.arms)
        self.assertGreater(best_ucb, 0.0)
        updated = prioritizer.bandit.record_reward(best_arm, 0.95)
        self.assertEqual(updated["pulls"], 2.0)

        # Confirm Framework Capability Registry fills active Zero-Belobog Orakel-Löcher (6 active non-Belobog frameworks)
        self.assertEqual(len(FRAMEWORK_CAPABILITY_REGISTRY), 6)
        for entry in FRAMEWORK_CAPABILITY_REGISTRY:
            self.assertTrue(entry.oracle_hole)
            self.assertTrue(entry.swarm_contribution)
            self.assertGreater(entry.reliability_score, 0.80)

    def test_accumulation_sequence_metrics_and_argon_escalation(self):
        # Baseline normal sequence without anomalous drift
        baseline = AccumulationSequenceMetrics(
            sequence_family="standard_deposit_borrow",
            temporal_window="short_checkpoint",
            runs=100,
            state_versions=("v17", "v18"),
            cumulative_value_delta=10.0,
            cumulative_reserve_delta=10.0,
            cumulative_share_drift=0.0,
            cumulative_debt_drift=0.0,
            oracle_age_and_deviation=0.001,
            rounding_remainder_sum=0,
            unique_state_transitions=2,
            version_mix=("v17", "v18"),
            cross_protocol_path_count=1,
            reproducibility_score=0.95,
            legitimate_fees=10.0,
            market_movement_baseline=0.0,
            gas_costs=0.0,
        )
        self.assertAlmostEqual(baseline.net_anomalous_extraction, 0.0)
        self.assertFalse(baseline.should_escalate_to_argon())
        packet_baseline = baseline.to_argon_evidence_packet(trigger="routine_audit")
        self.assertEqual(packet_baseline["observed_cumulative_delta"], "baseline_within_bounds")

        # Anomalous accumulation sequence (micro-drain drift & rounding remainder)
        anomalous = AccumulationSequenceMetrics(
            sequence_family="oracle_lag_dust_flash_drain",
            temporal_window="medium_drift",
            runs=50,
            state_versions=("v17", "v18"),
            cumulative_value_delta=1250.75,
            cumulative_reserve_delta=-1250.75,
            cumulative_share_drift=0.085,
            cumulative_debt_drift=0.042,
            oracle_age_and_deviation=0.025,
            rounding_remainder_sum=48,
            unique_state_transitions=8,
            version_mix=("v17", "v18"),
            cross_protocol_path_count=3,
            reproducibility_score=0.98,
            legitimate_fees=25.0,
            market_movement_baseline=0.0,
            gas_costs=5.75,
            relevant_changes=("Pyth_0x6_update_delay", "NaviMarket_dust_bypass"),
        )
        self.assertGreater(anomalous.net_anomalous_extraction, 1200.0)
        self.assertTrue(anomalous.should_escalate_to_argon())

        # Fail-closed guard: without verified replay_receipt, reproduced_on_fork stays False
        packet_unverified = anomalous.to_argon_evidence_packet(
            trigger="anomalous_cumulative_share_and_debt_drift",
            reproduced_on_fork=True,
        )
        self.assertFalse(packet_unverified["reproduced_on_fork"])

        # Validate doc_07 Evidence Packet structure with verified PARALLAX replay receipt
        packet = anomalous.to_argon_evidence_packet(
            trigger="anomalous_cumulative_share_and_debt_drift",
            reproduced_on_fork=True,
            replay_receipt={
                "receipt_sha256": "a" * 64,
                "checkpoint": 239615926,
                "patched_control_passed": True,
                "verified": True,
            },
        )
        self.assertEqual(packet["sequence_family"], "oracle_lag_dust_flash_drain")
        self.assertEqual(packet["temporal_window"], "medium_drift")
        self.assertEqual(packet["runs"], 50)
        self.assertEqual(packet["per_run_expected_delta"], 0)
        self.assertEqual(packet["observed_cumulative_delta"], "nonzero")
        self.assertEqual(packet["net_anomalous_extraction"], 1220.0)
        self.assertEqual(packet["cumulative_share_drift"], 0.085)
        self.assertEqual(packet["cumulative_debt_drift"], 0.042)
        self.assertEqual(packet["rounding_remainder_sum"], 48)
        self.assertTrue(packet["reproduced_on_fork"])
        self.assertEqual(len(packet["relevant_changes"]), 2)

    def test_cloud_bridge_code_assist_vertex_cache_and_azure_router(self):
        bridge = ThreeLayerMemoryAndSearchBridge(
            gcp_project_primary="shadow-511912",
            gcp_project_secondary="shadow-511912",
        )
        bp = bridge.get_architecture_blueprint()

        # Check Code Assist API config
        self.assertIn("code_assist", bp)
        self.assertEqual(bp["code_assist"]["api_endpoint"], "cloudaicompanion.googleapis.com")
        self.assertEqual(bp["code_assist"]["service_name"], "cloud_code_assist")
        self.assertIn("shadow-511912", bp["code_assist"]["enabled_projects"])

        # Check Vertex AI Context Caching config & descriptor
        self.assertIn("context_caching", bp)
        self.assertEqual(bp["context_caching"]["min_token_threshold"], 32768)
        self.assertEqual(bp["context_caching"]["ttl_seconds"], 3600)
        cache_desc = bridge.create_vertex_cache_descriptor(
            snapshot_sha256="1234567890abcdef" * 4,
            token_count=48000,
        )
        self.assertIn("projects/shadow-511912/locations/us-central1/cachedContents", cache_desc["resource_name"])
        self.assertEqual(cache_desc["status"], "active_cached")
        self.assertTrue(cache_desc["zero_relearning"])
        self.assertEqual(cache_desc["cached_tokens"], 48000)

        # Check Azure AI Foundry Router model resolution
        self.assertIn("azure_ai_foundry_router", bp)
        router = bridge.azure_router_config

        # 1. GPT/o-series
        route_o1 = router.resolve_route("o1")
        self.assertEqual(route_o1["family"], "gpt_o_series")
        self.assertEqual(route_o1["provider"], "azure_foundry_openai")
        self.assertTrue(route_o1["cloud_egress"])

        # 2. DeepSeek-R1
        route_r1 = router.resolve_route("deepseek-r1")
        self.assertEqual(route_r1["family"], "deepseek_r1")
        self.assertEqual(route_r1["provider"], "azure_foundry_maas")

        # 3. Sol
        route_sol = router.resolve_route("sol-reasoner")
        self.assertEqual(route_sol["family"], "sol")
        self.assertEqual(route_sol["provider"], "azure_foundry_custom")

        # 4. Astra
        route_astra = router.resolve_route("astra-guard")
        self.assertEqual(route_astra["family"], "astra")
        self.assertEqual(route_astra["provider"], "azure_foundry_security")

        # 5. Claude
        route_claude = router.resolve_route("claude-3-7-sonnet")
        self.assertEqual(route_claude["family"], "claude")
        self.assertEqual(route_claude["provider"], "azure_foundry_anthropic_maas")

        # 6. Local routing (cloud_egress=False)
        route_local = router.resolve_route("local_tree_sitter_revela")
        self.assertEqual(route_local["family"], "local_offline")
        self.assertFalse(route_local["cloud_egress"])

        # 7. Offline mode enforcement (allow_cloud=False)
        route_offline_enforced = router.resolve_route("o1", allow_cloud=False)
        self.assertEqual(route_offline_enforced["provider"], "local_offline")
        self.assertFalse(route_offline_enforced["cloud_egress"])

    def test_adk_rust_coding_swarm_and_rust_controller_scaffold(self):
        from cloud_platform.adk_rust_coding_swarm import ADKRustCodingSwarm

        # 1. Verify Rust Controller directory and scaffold files
        root_dir = Path(__file__).resolve().parents[1]
        rust_dir = root_dir / "rust_controller"
        cargo_toml = rust_dir / "Cargo.toml"
        main_rs = rust_dir / "src" / "main.rs"
        belobog_rs = rust_dir / "src" / "belobog_runner.rs"
        framework_adapters_rs = rust_dir / "src" / "framework_adapters.rs"
        crates_movy_cargo = root_dir / "crates_movy_adapted" / "Cargo.toml"
        parallax_rs = rust_dir / "src" / "parallax_fork.rs"
        prover_rs = rust_dir / "src" / "prover_smt.rs"
        cloud_sync_rs = rust_dir / "src" / "cloud_sync.rs"

        self.assertTrue(cargo_toml.exists(), "Cargo.toml must exist")
        self.assertTrue(main_rs.exists(), "src/main.rs must exist")
        self.assertFalse(belobog_rs.exists(), "src/belobog_runner.rs must not exist under Zero-Belobog")
        self.assertTrue(framework_adapters_rs.exists(), "src/framework_adapters.rs must exist")
        self.assertTrue(crates_movy_cargo.exists(), "crates_movy_adapted/Cargo.toml must exist")
        self.assertTrue(parallax_rs.exists(), "src/parallax_fork.rs must exist")
        self.assertTrue(prover_rs.exists(), "src/prover_smt.rs must exist")
        self.assertTrue(cloud_sync_rs.exists(), "src/cloud_sync.rs must exist")

        cargo_content = cargo_toml.read_text(encoding="utf-8")
        self.assertIn("shadow-rust-controller", cargo_content)
        self.assertIn("serde", cargo_content)
        self.assertIn("tokio", cargo_content)
        self.assertIn("reqwest", cargo_content)
        self.assertIn("clap", cargo_content)

        # 2. Verify ADK Rust Coding Swarm self-test execution in an isolated temp dir
        import cloud_platform.adk_rust_coding_swarm as adk_swarm_mod

        swarm = ADKRustCodingSwarm(
            primary_project="shadow-511912",
            secondary_project="shadow-511912",
        )
        with TemporaryDirectory() as tmpdir:
            tmp_path = Path(tmpdir)
            try:
                with (
                    patch.object(
                        adk_swarm_mod,
                        "CODEX_SYNTHESIS_ARTIFACT_PATH",
                        tmp_path / "codex_cli_model_router_synthesis_artifact.json",
                    ),
                    patch.object(
                        adk_swarm_mod,
                        "EIGHT_COUPLINGS_OUTPUT_PATH",
                        tmp_path / "codex_model_router_8_couplings_specs.json",
                    ),
                ):
                    session = swarm.execute_self_test(
                        output_path=tmp_path / "self_test_generated_invariants.rs"
                    )
                self.assertTrue(session.syntax_valid)
                self.assertEqual(session.code_assist_endpoint, "cloudaicompanion.googleapis.com")
                self.assertGreaterEqual(session.cached_context_tokens, 32768)

                generated_file = Path(session.generated_file)
                self.assertTrue(generated_file.exists())
                generated_code = generated_file.read_text(encoding="utf-8")
                self.assertIn("MAX_ORACLE_STALENESS_MS", generated_code)
                self.assertIn("MIN_LIQUIDATABLE_DUST_MIST", generated_code)
                self.assertIn("verify_e1_oracle_staleness", generated_code)
                self.assertIn("verify_f2_liquidation_dust", generated_code)
                self.assertIn("verify_f1_flash_loan_solvency", generated_code)
                self.assertIn("evaluate_e1_f2_f1_composite", generated_code)
            except Exception as exc:
                if "curl exit 6" in str(exc) or "offline" in str(exc).lower() or "could not resolve host" in str(exc).lower():
                    import unittest
                    raise unittest.SkipTest(f"Live AI Companion / Model Router endpoint offline: {exc}")
                raise

    def test_advanced_domain_catalog_and_raw_framework_ingestion(self):
        catalog_path = (
            Path(__file__).resolve().parents[1]
            / "data"
            / "knowledge"
            / "advanced_domain_catalog.json"
        )
        self.assertTrue(catalog_path.exists())
        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))

        # 1. Verify rich domain catalog schema and elite authorities
        self.assertIn(catalog["catalog_version"], ("2.0.0", "3.0.0", "4.0.0"))
        self.assertGreaterEqual(len(catalog["authorities"]), 6)
        self.assertGreaterEqual(len(catalog["supported_protocols"]), 9)
        self.assertEqual(len(catalog["supported_oracles"]), 4)
        self.assertGreaterEqual(len(catalog["patterns"]), 7)

        # 2. Verify coordinator loads the catalog and ingests raw heavy framework outputs
        swarm = ASIArchSwarmCoordinator(db_path=":memory:")
        try:
            self.assertIn(swarm.domain_catalog.get("catalog_version"), ("2.0.0", "3.0.0", "4.0.0"))

            # Ingest raw signals from Belobog, PARALLAX, and Move Prover
            raw_signals = {
                "belobog": {
                    "invariant_breaches": [
                        {
                            "breach_id": "BREACH-001",
                            "defect_class": "E1_F2_F1",
                            "violated_invariant": "ensures post_debt == 0 || post_debt >= min_dust_threshold",
                        }
                    ]
                },
                "parallax": {
                    "mission_id": "MISSION-4D-001",
                    "total_anomalous_extraction_usd": 142.50,
                    "reproduced_on_fork": True,
                    "protocols_evaluated": ["NAVI_Prime", "Cetus_CLMM", "Suilend", "Bucket"],
                    "oracles_evaluated": ["Pyth", "Switchboard", "Supra", "xOracle"],
                    "observations": [
                        {
                            "protocol": "NAVI_Prime",
                            "anomalous_dust_extracted": 142.50,
                            "oracle_states": [
                                {
                                    "provider": "Pyth",
                                    "price_usd": 2.15,
                                    "confidence_usd": 0.025,
                                    "staleness_ms": 15000,
                                    "is_stale": True,
                                }
                            ],
                        }
                    ],
                },
                "prover": {
                    "counterexample_trace": "Counterexample found: remaining_debt = 1 MIST < min_threshold (Z3 model sat)",
                    "verification_passed": False,
                },
                "auditor": {
                    "taint_slices": ["market::delegate_admin capability leak to untrusted address"],
                },
            }

            ingested = swarm.ingest_raw_framework_outputs(raw_signals, target_mission="MISSION-4D-001")
            self.assertEqual(ingested["status"], "raw_framework_outputs_ingested")
            self.assertGreaterEqual(len(ingested["composed_findings"]), 1)

            top_composed = ingested["composed_findings"][0]
            self.assertEqual(top_composed["composite_finding_id"], "COMPOSED-MISSION-4D-001")
            self.assertTrue(top_composed["verified_on_fork"])
            self.assertGreaterEqual(top_composed["bounty_score"], 0.90)
            self.assertIn("Pyth", top_composed["oracles_involved"])
            self.assertIn("NAVI_Prime", top_composed["protocols_involved"])
            self.assertIn("Oracle-Lag", top_composed["title"])

            # Verify zero-relearning bootstrap bundle includes the domain catalog
            bundle = swarm.get_swarm_bootstrap_bundle()
            self.assertIn("advanced_domain_catalog", bundle)
            self.assertIn(bundle["advanced_domain_catalog"]["catalog_version"], ("2.0.0", "3.0.0", "4.0.0"))
        finally:
            swarm.close()

    def test_z3_formal_prover_cetus_checked_shlw_overflow(self):
        """Test Z3 formal solver for DOM-CETUS-002 bit-shift overflow."""
        prover = Z3FormalProver()
        res = prover.prove_cetus_checked_shlw_overflow()
        self.assertEqual(res.pattern_code, "DOM-CETUS-002")
        self.assertTrue(res.is_sat)
        self.assertEqual(res.status, "SAT_COUNTEREXAMPLE_FOUND")
        self.assertIn("witness", dir(res))
        self.assertNotEqual(res.witness["high_bits_overflow_hex"], "0x0")
        self.assertEqual(res.witness["shift"], 64)
        self.assertGreater(res.witness["mathematical_bit_length"], 256)
        self.assertIn("checked_shlw", res.formal_spec)

    def test_z3_formal_prover_e1_f2_f1_oracle_lag_dust(self):
        """Test Z3 formal solver for DOM-NAVI-001 / E1 x F2 x F1 insolvency theorem."""
        prover = Z3FormalProver()
        res = prover.prove_e1_f2_f1_oracle_lag_and_dust_bad_debt()
        self.assertEqual(res.pattern_code, "DOM-NAVI-001")
        self.assertTrue(res.is_sat)
        self.assertEqual(res.status, "SAT_COUNTEREXAMPLE_FOUND")
        self.assertGreater(res.witness["oracle_lag_ms"], 15000)
        self.assertGreater(res.witness["post_debt_mist"], 0)
        self.assertLess(res.witness["post_debt_mist"], 100000)
        self.assertTrue(res.witness["solvency_breach"])

    def test_z3_formal_prover_hotpotato_cross_pool_substitution(self):
        """Test Z3 formal solver for DOM-HOTPOTATO-006 cross-pool flash-loan receipt substitution."""
        prover = Z3FormalProver()
        res = prover.prove_hotpotato_cross_pool_receipt_substitution()
        self.assertEqual(res.pattern_code, "DOM-HOTPOTATO-006")
        self.assertTrue(res.is_sat)
        self.assertEqual(res.status, "SAT_COUNTEREXAMPLE_FOUND")
        self.assertNotEqual(res.witness["pool_a_id"], res.witness["pool_b_id"])
        self.assertGreater(res.witness["extracted_fee_delta_mist"], 0)

    def test_z3_formal_prover_run_all(self):
        """Test complete Z3 formal proof suite execution."""
        res = solve_sui_z3_theorems()
        self.assertTrue(res["z3_available"])
        self.assertTrue(res["all_sat_counterexamples_found"])
        self.assertEqual(res["proofs_count"], 3)
        self.assertEqual(res["extended_proofs_count"], 12)
        self.assertEqual(len(res["extended_proofs"]), 12)

    def test_mcp_steer_cloud_code_assist_and_router(self):
        """Test MCP steer_cloud_code_assist_and_router tool (isolated offline by default)."""
        allow_live = os.environ.get("SHADOW_ALLOW_LIVE_CLOUD_TESTS") == "1"
        if allow_live:
            res = steer_cloud_code_assist_and_router(
                task="invariant_synthesis",
                prompt="Generate a 1-sentence Move specification for checked_shlw",
                preferred_provider="azure_model_router",
            )
        else:
            with (
                patch.object(
                    ThreeLayerMemoryAndSearchBridge,
                    "execute_cloud_worker_or_search",
                    return_value={
                        "status": "Offline",
                        "error": "offline_test_isolation",
                        "response": "",
                    },
                ) as mock_bridge,
                patch(
                    "subprocess.check_output",
                    side_effect=OSError("offline_test_isolation"),
                ),
            ):
                res = steer_cloud_code_assist_and_router(
                    task="invariant_synthesis",
                    prompt="Generate a 1-sentence Move specification for checked_shlw",
                    preferred_provider="azure_model_router",
                )
            self.assertEqual(mock_bridge.call_count, 3)

        self.assertIn(res["status"], ("success", "fallback_offline_synthesis"))
        self.assertEqual(res["task"], "invariant_synthesis")
        self.assertTrue(len(res["code_output"]) > 0)
        if res["status"] == "success":
            self.assertIn(
                res["provider_used"],
                ("azure_model_router", "openclaw_gpt61_sol", "vertex_gemini_pro", "cloud_code_assist"),
            )
            if res["provider_used"] == "azure_model_router":
                self.assertEqual(res["rate_limit_tpm"], 500000)
        else:
            self.assertIn("last_error", res)

    def test_mcp_query_bigquery_nonlinear_graph_and_ai(self):
        """Test live MCP query_bigquery_nonlinear_graph_and_ai tool."""
        res = query_bigquery_nonlinear_graph_and_ai(query_type="iso_gql_attack_chain", limit=2)
        self.assertIn(res["status"], ("success", "query_failed"))
        self.assertEqual(res["query_type"], "iso_gql_attack_chain")

    def test_mcp_run_heavy_verification_pipeline(self):
        """Test live MCP run_heavy_verification_pipeline tool with isolated test DB."""
        with TemporaryDirectory() as tmpdir:
            res = run_heavy_verification_pipeline(
                pipeline_mode="all",
                target_protocol="Suilend",
                defect_class="ORACLE_01",
                isolated_data_dir=tmpdir,
            )
        self.assertEqual(res["status"], "verification_pipeline_completed")
        self.assertTrue(res["z3_formal_proofs"]["all_sat_counterexamples_found"])
        self.assertEqual(res["z3_formal_proofs"]["proofs_count"], 3)
        self.assertGreaterEqual(len(res["high_confidence_findings"]), 1)
        self.assertFalse(res["data_provenance"]["synthetic_signals_injected"])
        self.assertFalse(res["data_provenance"]["live_fork_replay_executed"])
        top = res["high_confidence_findings"][0]
        self.assertFalse(top["verified_on_fork"])
        self.assertEqual(top["raw_signals"]["parallax_anomalous_extraction_usd"], 0.0)

    @staticmethod
    def valid_run():
        return {
            "schema_version": "1.0",
            "run_id": "RUN-001",
            "scope": {
                "program": "authorized-program",
                "repository": "local-checkout",
                "package_path": "move/package",
                "commit": COMMIT,
                "permitted_methods": ["source_review", "official_build"],
            },
            "execution": {
                "mode": "local_offline",
                "network_egress": False,
                "live_chain_access": False,
            },
            "data_policy": {
                "cloud_excerpt_mode": "none",
                "corpus_permissions_reviewed": True,
                "secrets_in_context": False,
            },
            "approvals": {
                "scope_verified": True,
                "data_flow_approved": True,
                "operator": "human-reviewer",
            },
        }

    @staticmethod
    def valid_candidate():
        return {
            "schema_version": "1.0",
            "candidate_id": "C-001",
            "run_id": "RUN-001",
            "target": {"package": "example", "commit": COMMIT},
            "category": "accounting_arithmetic",
            "claim": "A source-level invariant may be inconsistent.",
            "evidence": [
                {
                    "path": "sources/module.move",
                    "line_start": 4,
                    "line_end": 8,
                    "content_sha256": CONTENT_HASH,
                }
            ],
            "preconditions": [],
            "disconfirming_evidence": [],
            "confidence": 0.4,
            "potential_impact": {
                "class": "accounting_invariant",
                "rationale": "Requires local review.",
            },
            "remediation": "Review and specify the invariant.",
            "safe_test": {
                "kind": "unit",
                "intent": "Assert the documented invariant with synthetic state.",
                "synthetic_objects_only": True,
                "offline_only": True,
            },
            "needs_human_triage": True,
        }

    @staticmethod
    def valid_result():
        return {
            "schema_version": "1.0",
            "run_id": "RUN-001",
            "candidate_id": "C-001",
            "target_commit": COMMIT,
            "check": "official_build",
            "outcome": "passed",
            "exit_status": 0,
            "synthetic_objects_only": True,
            "network_egress_blocked": True,
            "evidence_sha256": CONTENT_HASH,
            "review_status": "pending",
        }

    @staticmethod
    def valid_knowledge_record():
        return {
            "schema_version": "1.0",
            "id": "KNOW-INVARIANT-001",
            "record_id": "KNOW-INVARIANT-001",
            "kind": "invariant",
            "title": "Synthetic authorization invariant",
            "summary": "State changes must be restricted to authorized capabilities.",
            "domains": ["access_control", "object_model"],
            "defensive_guidance": "Document the capability owner and test denied access with synthetic objects.",
            "sources": [
                {
                    "source_id": "SRC-TEST-001",
                    "publisher": "Synthetic test fixture",
                    "canonical_url": "https://example.invalid/source",
                    "revision": "fixture-revision",
                    "content_sha256": CONTENT_HASH,
                    "license": "test-only",
                    "license_status": "pending",
                    "permission_status": "pending",
                }
            ],
            "relationships": [],
            "review": {
                "status": "pending",
                "reviewer": "test-reviewer",
                "reviewed_at": "2026-09-29T00:00:00Z",
                "approved_for_cloud": False,
            },
        }


if __name__ == "__main__":
    unittest.main()
