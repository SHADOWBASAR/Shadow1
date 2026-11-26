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
    def test_regression_compiler_rejects_literal_true_observations(self):
        for observation in ("true", "( true )", "((true))", "TRUE", ""):
            with self.subTest(observation=observation):
                spec = PropertySpec(
                    property_id="PROP-NONVACUOUS",
                    intent="Do not assert a constant",
                    target_versions=["v1"],
                    state_bindings={},
                    preconditions=[],
                    transition_scope=TransitionScope.TRANSACTION_BLOCK,
                    observation=observation,
                )
                with self.assertRaisesRegex(ValueError, "non-vacuous"):
                    spec.compile_move_regression_test()
        valid = PropertySpec(
            property_id="PROP-NONVACUOUS",
            intent="Check bound state",
            target_versions=["v1"],
            state_bindings={},
            preconditions=[],
            transition_scope=TransitionScope.TRANSACTION_BLOCK,
            observation="post_val >= pre_val",
        )
        self.assertIn("assert!(post_val >= pre_val, 2001)", valid.compile_move_regression_test()["test_code"])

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
        self.assertNotIn("belobog_oracle", artifacts)
        self.assertEqual(artifacts["movy_oracle"]["compiler_status"], "SUPPORTED")
        self.assertIn("shadow_movy_oracles", artifacts["movy_oracle"]["harness_code"])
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

    def test_16_crate_workspace_6_adapters_6_agents_and_zwei_welten_sync(self):
        import json
        from pathlib import Path

        root = Path(__file__).resolve().parents[1]
        self.assertTrue((root / "Cargo.toml").exists())

        expected_crates = [
            "domain",
            "campaign-controller",
            "capability-registry",
            "scheduler",
            "graph-model",
            "graph-store",
            "graph-projection",
            "property-model",
            "property-backends",
            "search-planner",
            "context-builder",
            "model-router",
            "evidence-store",
            "validators",
            "replay",
            "observability",
        ]
        for crate_name in expected_crates:
            self.assertTrue((root / "crates" / crate_name / "Cargo.toml").exists(), f"Missing crate {crate_name}")
            self.assertTrue((root / "crates" / crate_name / "src" / "lib.rs").exists(), f"Missing lib.rs for {crate_name}")

        expected_adapters = [
            "sui-prover",
            "sui-compiler",
            "sui-simulation",
            "decompiler",
            "rust-fuzz",
        ]
        root_cargo = (root / "Cargo.toml").read_text(encoding="utf-8")
        ctrl_cargo = (root / "rust_controller" / "Cargo.toml").read_text(encoding="utf-8")
        self.assertNotIn(
            '"adapters/belobog"',
            root_cargo,
            "adapters/belobog must NOT be registered as an active workspace member in Cargo.toml under Zero-Belobog doctrine (historical directory on disk may remain archived)",
        )
        self.assertNotIn(
            "adapters/belobog",
            ctrl_cargo,
            "adapters/belobog must NOT be an active dependency of rust_controller/Cargo.toml under Zero-Belobog doctrine",
        )
        for adapter_name in expected_adapters:
            self.assertTrue((root / "adapters" / adapter_name / "Cargo.toml").exists(), f"Missing adapter {adapter_name}")
            self.assertTrue((root / "adapters" / adapter_name / "src" / "lib.rs").exists(), f"Missing lib.rs for {adapter_name}")

        expected_movy_adapted_crates = [
            "movy_adapter_dof",
            "movy_adapter_flash",
            "movy_adapter_graph",
            "movy_adapter_oracles",
            "movy_adapter_orchestrator",
            "movy_adapter_sequence",
            "movy_adapter_smt",
        ]
        self.assertTrue((root / "crates_movy_adapted" / "Cargo.toml").exists(), "Missing crates_movy_adapted/Cargo.toml")
        for movy_crate in expected_movy_adapted_crates:
            self.assertTrue((root / "crates_movy_adapted" / movy_crate / "Cargo.toml").exists(), f"Missing crates_movy_adapted/{movy_crate}/Cargo.toml")

        expected_agents = [
            "domain-curator",
            "planner",
            "specification-author",
            "framework-specialist",
            "skeptic",
            "maintenance",
        ]
        for agent_name in expected_agents:
            self.assertTrue((root / "agents" / agent_name / "Cargo.toml").exists(), f"Missing agent {agent_name}")
            self.assertTrue((root / "agents" / agent_name / "src" / "lib.rs").exists(), f"Missing lib.rs for {agent_name}")
            self.assertTrue((root / "agents" / agent_name / "AGENT.md").exists(), f"Missing AGENT.md for {agent_name}")

        expected_gh_agents = [
            "discovery.agent.md",
            "combination-planner.agent.md",
            "validator-planner.agent.md",
            "report.agent.md",
            "prioritizer.agent.md",
            "evidence.agent.md",
        ]
        for gh_agent in expected_gh_agents:
            self.assertTrue((root / ".github" / "agents" / gh_agent).exists(), f"Missing .github/agents/{gh_agent}")

        self.assertTrue((root / ".github" / "instructions" / "move-security.instructions.md").exists())

        expected_azure_agents = [
            "lead-orchestrator.yaml",
            "discovery-agent.yaml",
            "combination-planner.yaml",
            "validator-planner.yaml",
            "report-agent.yaml",
        ]
        for az_agent in expected_azure_agents:
            self.assertTrue((root / "azure" / "agent-definitions" / az_agent).exists(), f"Missing azure/agent-definitions/{az_agent}")

        wt_file = root / "WORKTREE_INDEX.json"
        wt = json.loads(wt_file.read_text(encoding="utf-8"))
        if "modules" not in wt and "historical_index" in wt:
            wt = json.loads((root / wt["historical_index"]).read_text(encoding="utf-8"))
        if "modules" in wt:
            mod07 = next(m for m in wt["modules"] if m["module_id"] == "MOD-07-RUST-WORKSPACE-16-CRATES")
            self.assertEqual(mod07["status"], "DONE")
            sub_files = {s["file"]: s["status"] for s in mod07["subcomponents"]}
            for crate_name in expected_crates:
                self.assertEqual(sub_files.get(f"crates/{crate_name}"), "DONE")
            for adapter_name in expected_adapters:
                self.assertEqual(sub_files.get(f"adapters/{adapter_name}"), "DONE")
            for agent_name in expected_agents:
                self.assertEqual(sub_files.get(f"agents/{agent_name}"), "DONE")

        reg = json.loads((root / "UNIVERSAL_SWARM_REGISTRY.json").read_text(encoding="utf-8"))
        ws_reg = reg["rust_workspace_16_crates_6_adapters_6_agents"]
        self.assertEqual(ws_reg["status"], "DONE")
        self.assertEqual(len(ws_reg["crates_16"]), 16)
        self.assertEqual(len(ws_reg["adapters_6"]), 6)
        self.assertEqual(len(ws_reg["agents_6"]), 6)


if __name__ == "__main__":
    unittest.main()

