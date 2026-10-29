import unittest
from src.sui_audit_workflow.property_spec import (
    PropertySpec,
    StateBinding,
    TransitionScope,
    CompilerStatus,
    DualGraph,
    DualGraphElement,
    AssertionStatus,
    TemporalAccumulationTracker,
    TemporalZoomLevel,
    HiddenAttackPattern,
    NormalizedAuditResult,
    ExecutionStatus,
    PropertyStatus,
)


class TestCanonicalPropertySpec(unittest.TestCase):
    def test_property_spec_4_artifact_compilation(self):
        spec = PropertySpec(
            property_id="PROP-DOM-CETUS-002",
            intent="checked_shlw must abort when high bits overflow before shift",
            target_versions=["v1"],
            state_bindings={"pool": StateBinding(object_id="0xcetus_pool", object_type="Pool")},
            preconditions=["val > 0", "shift == 64"],
            transition_scope=TransitionScope.TRANSACTION_BLOCK,
            observation="post_val >= pre_val",
        )
        compiled = spec.compile_all()
        self.assertEqual(compiled["property_id"], "PROP-DOM-CETUS-002")
        artifacts = compiled["artifacts"]
        self.assertEqual(artifacts["belobog_oracle"]["compiler_status"], "SUPPORTED")
        self.assertIn("shadow_oracles", artifacts["belobog_oracle"]["harness_code"])
        self.assertEqual(artifacts["sui_prover_spec"]["compiler_status"], "SUPPORTED")
        self.assertIn("spec_", artifacts["sui_prover_spec"]["msl_code"])
        self.assertIn("#[ext(spec(prove", artifacts["sui_prover_spec"]["msl_code"])
        self.assertIn("cvlm_assert!", artifacts["certora_cvlm_rule"]["cvlm_code"])
        self.assertEqual(artifacts["regression_test"]["compiler_status"], "SUPPORTED")
        self.assertIn("#[test]", artifacts["regression_test"]["test_code"])
        self.assertEqual(artifacts["parallax_replay"]["compiler_status"], "SUPPORTED")

    def test_dual_graph_and_upgrade_delta(self):
        graph = DualGraph()
        node = DualGraphElement(
            id="0xnavi_v1",
            element_type="Package",
            graph_plane="PROTOCOL_GRAPH",
            assertion_status=AssertionStatus.EXTRACTED,
        )
        graph.add_protocol_node(node)
        graph.add_protocol_edge("0xnavi_v1", "0xmarket", "EXPOSES_MODULE")

        # Inkrementelles Upgrade
        stales = graph.apply_package_upgrade("0xnavi_v1", "0xnavi_v2")
        self.assertEqual(stales, 1)
        self.assertEqual(graph.protocol_edges[0]["assertion_status"], AssertionStatus.STALE.value)

    def test_temporal_accumulation_net_extraction(self):
        tracker = TemporalAccumulationTracker(
            temporal_window=TemporalZoomLevel.SHORT_TERM_CHECKPOINTS,
            window_id="CKPT-100-110",
        )
        tracker.record_step(delta_v=1_000_000, gas=50_000, fee=25_000, rounding_dust=120_000)
        self.assertEqual(tracker.net_accumulated_extraction_mist, 925_000)
        self.assertIn(HiddenAttackPattern.MICRO_DRAIN, tracker.detected_patterns)

    def test_normalized_result_ground_truth_gate(self):
        valid = NormalizedAuditResult(
            job_id="JOB-101",
            property_id="PROP-DOM-001",
            execution_status=ExecutionStatus.COMPLETED,
            property_status=PropertyStatus.VIOLATION_CANDIDATE,
            evaluated_tool="Belobog",
            target_protocol="NAVI_Prime",
            target_module="pool",
            counterexample_witness={"pre": 100, "post": 10},
            dual_tool_confirmation=True,
            secondary_tool="PARALLAX",
        )
        self.assertTrue(valid.passes_ground_truth_gate())

        # Axiom 4: Ungültig bei identischem Zweit-Tool
        invalid_same_tool = NormalizedAuditResult(
            job_id="JOB-102",
            property_id="PROP-DOM-001",
            execution_status=ExecutionStatus.COMPLETED,
            property_status=PropertyStatus.VIOLATION_CANDIDATE,
            evaluated_tool="Z3_SMT",
            target_protocol="NAVI_Prime",
            target_module="pool",
            counterexample_witness={"pre": 100, "post": 10},
            dual_tool_confirmation=True,
            secondary_tool="Z3_SMT",  # IDENTISCHES TOOL!
        )
        self.assertFalse(invalid_same_tool.passes_ground_truth_gate())

    def test_generate_finding_dedup_hash(self):
        from src.sui_audit_workflow.property_spec import generate_finding_dedup_hash
        hash1 = generate_finding_dedup_hash(
            "https://github.com/solodit/reports/blob/main/Cetus.md",
            "Cetus checked_shlw High Bits Overflow"
        )
        hash2 = generate_finding_dedup_hash(
            "https://github.com/solodit/reports/blob/main/cetus.md ",
            "Cetus checked_shlw High Bits Overflow!"
        )
        self.assertEqual(hash1, hash2)
        self.assertEqual(len(hash1), 64)


if __name__ == "__main__":
    unittest.main()

