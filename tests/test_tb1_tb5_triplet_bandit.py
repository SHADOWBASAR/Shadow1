"""Comprehensive tests for WP-TB-TRIPLET-BANDIT (TB1-TB5).

Covers:
- TB1: 30 unique classes (A1..F5), Diagram-24 (9/8/7) vs Table-30 (13/10/7),
  Rank #1 E1/F2/F1 phase-dependent vs static roles, and primary vs historical 96 channels.
- TB2: C(30,3)=4060, real generated 96 Same-Channel with memberships, Tier-2/Tier-3
  deduplication without asserting an unverified fixed 796 count.
- TB3: 4th Dimension composite context (old_version, new_version, integration_path,
  legacy_objects), unique mission_key, invariant derivation, and invalidation on change.
- TB4: ContextualBanditScheduler UCB1 math, explicit prior vs empirical markers,
  zero-pulls exploration, [0, 1] reward clipping, context isolation, and SQLite/JSON reload.
- TB5: End-to-end UCB1 strategy -> separate framework dispatch -> isolated Move AST + Z3
  execution -> exact arm reward attribution -> persistence -> demonstrable selection shift
  after simulated restart, plus asi_arch_swarm.py callsites.
"""

from __future__ import annotations

import json
import math
import sqlite3
import tempfile
import unittest
from pathlib import Path

from sui_audit_workflow.asi_arch_swarm import ASIArchSwarmCoordinator
from sui_audit_workflow.triplet_matrix_and_control import (
    CHANNEL_EXPECTED_SAME_TRIPLETS,
    DEFECT_CLASSES_30,
    DIAGRAM_MONETIZER_IDS_7,
    DIAGRAM_OMITTED_CLASSES,
    FRAMEWORK_CAPABILITY_REGISTRY,
    HISTORICAL_EXCLUDED_FRAMEWORKS,
    MONETIZER_IDS,
    PRIMARY_CHANNEL_EXPECTED_TRIPLETS,
    PRODUCER_IDS,
    PROPAGATOR_IDS,
    STRATEGY_ARM_SPECS,
    TABLE_MONETIZER_IDS_7,
    TABLE_PRODUCER_IDS_13,
    TABLE_PROPAGATOR_IDS_10,
    ContextualBanditScheduler,
    FourthDimensionContext,
    TripletMatrixPrioritizer,
)


class TestTB1TB5TripletBandit(unittest.TestCase):
    def test_tb1_taxonomy_reconciliation_roles_channels_and_e1_f2_f1(self) -> None:
        prioritizer = TripletMatrixPrioritizer()
        recon = prioritizer.get_taxonomy_reconciliation()

        # 30 unique A1..F5 classes
        self.assertEqual(len(DEFECT_CLASSES_30), 30)
        self.assertEqual(recon["unique_class_count"], 30)
        self.assertTrue(recon["all_classes_present"])

        # Table-30 static roles: 13 Producer / 10 Propagator / 7 Monetizer (no silent rewrite)
        self.assertEqual(len(TABLE_PRODUCER_IDS_13), 13)
        self.assertEqual(len(TABLE_PROPAGATOR_IDS_10), 10)
        self.assertEqual(len(TABLE_MONETIZER_IDS_7), 7)
        self.assertEqual(recon["table_30_roles"]["Producer"], 13)
        self.assertEqual(recon["table_30_roles"]["Propagator"], 10)
        self.assertEqual(recon["table_30_roles"]["Monetizer"], 7)

        class_map = {c.class_id: c for c in DEFECT_CLASSES_30}
        self.assertEqual(class_map["F2"].causal_role, "monetizer")
        self.assertEqual(class_map["F1"].causal_role, "monetizer")
        self.assertEqual(class_map["E1"].causal_role, "producer")

        # Diagram-24 and harmonized legacy-code roles: F5 replaces the old E1 overlap.
        self.assertEqual(len(PRODUCER_IDS), 9)
        self.assertEqual(len(PROPAGATOR_IDS), 8)
        self.assertEqual(len(DIAGRAM_MONETIZER_IDS_7), 7)
        self.assertEqual(recon["diagram_24_roles"]["unique_diagram_classes"], 24)
        self.assertEqual(
            tuple(recon["diagram_24_roles"]["omitted_from_diagram"]),
            DIAGRAM_OMITTED_CLASSES,
        )
        self.assertEqual(recon["diagram_24_roles"]["legacy_code_overlap_with_producers"], [])
        self.assertEqual(MONETIZER_IDS, DIAGRAM_MONETIZER_IDS_7)
        self.assertEqual(MONETIZER_IDS[-1], "F5")

        # Zero-Belobog: historical documentation is retained, active registry excludes it.
        self.assertIn("belobog_issta26", {fw.framework_id for fw in HISTORICAL_EXCLUDED_FRAMEWORKS})
        self.assertNotIn("belobog_issta26", {fw.framework_id for fw in FRAMEWORK_CAPABILITY_REGISTRY})

        # Rank #1 E1/F2/F1 explicit phase-dependent vs static table role reconciliation
        rank1_rec = recon["rank1_e1_f2_f1_role_reconciliation"]
        self.assertEqual(tuple(rank1_rec["static_table_roles"]), ("producer", "monetizer", "monetizer"))
        self.assertEqual(tuple(rank1_rec["phase_dependent_roles"]), ("producer", "propagator", "monetizer"))

        # Primary-channel 96 vs historical 35+20+20+10+10+1=96 reconciliation
        ch96 = recon["channel_96_reconciliation"]
        self.assertEqual(ch96["primary_only_comb3_breakdown"], PRIMARY_CHANNEL_EXPECTED_TRIPLETS)
        self.assertEqual(ch96["primary_only_total"], 96)
        self.assertEqual(ch96["historical_comb3_breakdown"], CHANNEL_EXPECTED_SAME_TRIPLETS)
        self.assertEqual(ch96["historical_total"], 96)
        self.assertEqual(ch96["historical_secondary_channel_mismatches"], {"Berechtigung": ["A1"]})

    def test_tb2_tier_generator_real_96_and_deduplication_without_fixed_796(self) -> None:
        prioritizer = TripletMatrixPrioritizer()
        stats = prioritizer.compute_matrix_statistics()
        self.assertEqual(stats["raw_comb_30_choose_3"], 4060)

        # Primary-channel Tier 1: real 96 triplets with primary-channel membership proof
        cat_primary = prioritizer.generate_tier_catalog(
            tier1_mode="primary_channel",
            tier2_source="legacy_code",
            tier2_limit=None,
            tier3_limit=None,
        )
        self.assertEqual(cat_primary["raw_comb_30_choose_3"], 4060)
        self.assertEqual(cat_primary["counts"]["tier1_count"], 96)
        self.assertEqual(cat_primary["counts"]["tier1_unique_count"], 96)
        for entry in cat_primary["tier1"]:
            self.assertEqual(len(entry["triplet"]), 3)
            self.assertEqual(entry["member_primary_channels"], [entry["channel"]] * 3)

        # Historical 35+20+20+10+10+1 Tier 1: real 96 triplets with explicit membership proof
        cat_hist = prioritizer.generate_tier_catalog(
            tier1_mode="historical_35_20_20_10_10_1",
            tier2_source="legacy_code",
            tier2_limit=300,
            tier3_limit=400,
        )
        self.assertEqual(cat_hist["counts"]["tier1_count"], 96)
        self.assertEqual(cat_hist["counts"]["duplicate_count_across_tiers"], 0)
        self.assertFalse(cat_hist["counts"]["unverified_fixed_796_claimed"])

        # Measured deduplication verification: no unverified fixed 796 claim
        dedup = stats["deduplication_verification"]
        self.assertFalse(dedup["unverified_fixed_796_claimed"])
        self.assertEqual(dedup["duplicate_count_across_tiers"], 0)
        self.assertEqual(dedup["legacy_tier2_overlap_with_primary_tier1"], 12)
        self.assertEqual(dedup["legacy_tier2_deduplicated_count"], 350)
        self.assertEqual(dedup["deduplicated_tier1_plus_tier2_total"], 96 + 350)
        self.assertEqual(dedup["tier3_pure_cross_channel_deduplicated_count"], 1777)

        # Verify zero overlap across generated sets explicitly
        t1_keys = {e["canonical_key"] for e in cat_primary["tier1"]}
        t2_keys = {e["canonical_key"] for e in cat_primary["tier2"]}
        t3_keys = {e["canonical_key"] for e in cat_primary["tier3"]}
        self.assertTrue(t1_keys.isdisjoint(t2_keys))
        self.assertTrue(t1_keys.isdisjoint(t3_keys))
        self.assertTrue(t2_keys.isdisjoint(t3_keys))
        self.assertIn(tuple(sorted(("E1", "F2", "F1"))), t2_keys)

    def test_tb3_fourth_dimension_identity_invariants_and_invalidation(self) -> None:
        prioritizer = TripletMatrixPrioritizer()

        ctx_base = FourthDimensionContext(
            old_version="pkg:v17",
            new_version="pkg:v18",
            integration_path=("Pyth_Oracle_0x6", "DeepBook_FlashLoan", "NaviMarket_Liquidation"),
            legacy_objects=("NaviMarket", "Reserve"),
            target_protocol="NAVI_Prime_Composed_Cluster",
        )
        missions_base = prioritizer.generate_top_4d_missions(
            old_version=ctx_base.old_version,
            new_version=ctx_base.new_version,
            target_protocol=ctx_base.target_protocol,
            integration_path=ctx_base.integration_path,
            legacy_objects=ctx_base.legacy_objects,
        )
        m0 = missions_base[0]
        self.assertEqual(m0.mission_id, "MISSION-4D-001")
        self.assertTrue(m0.mission_key.startswith("MISSION-4D-001::"))
        self.assertIn("pkg:v17", m0.oracle_invariant_rule)
        self.assertIn("pkg:v18", m0.oracle_invariant_rule)
        self.assertIn("Pyth_Oracle_0x6 -> DeepBook_FlashLoan -> NaviMarket_Liquidation", m0.oracle_invariant_rule)
        self.assertIn("NaviMarket, Reserve", m0.oracle_invariant_rule)
        self.assertTrue(prioritizer.is_mission_valid_for_context(m0, ctx_base)["valid"])

        # Changing any of old_version, new_version, integration_path, or legacy_objects
        # must change mission_key/invalidation_key, update derived invariants, and invalidate prior mission.
        variants = [
            ("new_version", FourthDimensionContext("pkg:v17", "pkg:v19", ctx_base.integration_path, ctx_base.legacy_objects, ctx_base.target_protocol)),
            ("old_version", FourthDimensionContext("pkg:v16", "pkg:v18", ctx_base.integration_path, ctx_base.legacy_objects, ctx_base.target_protocol)),
            ("integration_path", FourthDimensionContext("pkg:v17", "pkg:v18", ("Supra_Oracle", "Cetus_Router"), ctx_base.legacy_objects, ctx_base.target_protocol)),
            ("legacy_objects", FourthDimensionContext("pkg:v17", "pkg:v18", ctx_base.integration_path, ("NaviMarket", "LegacyVault_v17"), ctx_base.target_protocol)),
        ]
        for expected_axis, ctx_changed in variants:
            changed_missions = prioritizer.generate_top_4d_missions(
                old_version=ctx_changed.old_version,
                new_version=ctx_changed.new_version,
                target_protocol=ctx_changed.target_protocol,
                integration_path=ctx_changed.integration_path,
                legacy_objects=ctx_changed.legacy_objects,
            )
            m_changed = changed_missions[0]
            self.assertNotEqual(m0.mission_key, m_changed.mission_key)
            self.assertNotEqual(m0.invalidation_key, m_changed.invalidation_key)
            self.assertNotEqual(m0.oracle_invariant_rule, m_changed.oracle_invariant_rule)
            inv_check = prioritizer.is_mission_valid_for_context(m0, ctx_changed)
            self.assertFalse(inv_check["valid"])
            self.assertIn(expected_axis, inv_check["changed_axes"])

    def test_tb4_contextual_bandit_ucb1_priors_zero_pulls_clipping_and_persistence(self) -> None:
        # 1. Explicit Priors vs Empirical distinction
        prior_bandit = ContextualBanditScheduler(use_priors=True)
        snap = prior_bandit.to_dict()
        for arm_id, prov in snap["arm_provenance"].items():
            self.assertTrue(prov["is_prior_only"])
            self.assertEqual(prov["prior_pulls"], 1.0)
            self.assertEqual(prov["empirical_pulls"], 0.0)
            self.assertIsNone(prov["empirical_mean_reward"])
            self.assertIn(arm_id, STRATEGY_ARM_SPECS)

        # Verify exact UCB1 formula: mean + c * sqrt(ln(N) / N_a)
        details = prior_bandit.select_arm_with_details()
        expected_ucb = round(0.92 + 1.414 * math.sqrt(math.log(5.0) / 1.0), 4)
        self.assertEqual(details["arm_id"], "oracle_lag_liquidation_dust_flash")
        self.assertEqual(details["ucb_score"], expected_ucb)
        self.assertEqual(details["selection_mode"], "ucb1_with_priors")

        # 2. Zero-Pulls initialization explores every unpulled arm first
        zero_bandit = ContextualBanditScheduler(use_priors=False)
        explored_order: list[str] = []
        for _ in range(5):
            det = zero_bandit.select_arm_with_details()
            self.assertEqual(det["selection_mode"], "zero_pull_exploration")
            self.assertTrue(math.isinf(det["ucb_score"]))
            explored_order.append(det["arm_id"])
            zero_bandit.record_reward(det["arm_id"], 0.5)
        self.assertEqual(len(set(explored_order)), 5)
        self.assertEqual(zero_bandit.total_pulls, 5.0)
        det_after = zero_bandit.select_arm_with_details()
        self.assertEqual(det_after["selection_mode"], "ucb1_empirical")

        # 3. [0, 1] Reward Clipping
        low_upd = zero_bandit.record_reward("micro_drain_rounding_accumulation", -4.0)
        high_upd = zero_bandit.record_reward("wrapper_decimal_collateral_desync", 7.5)
        self.assertEqual(low_upd["clipped_reward"], 0.0)
        self.assertEqual(high_upd["clipped_reward"], 1.0)

        # 4. Context isolation & invalidation
        ctx_v18 = FourthDimensionContext(old_version="pkg:v17", new_version="pkg:v18")
        ctx_v19 = FourthDimensionContext(old_version="pkg:v18", new_version="pkg:v19")
        zero_bandit.record_reward("oracle_lag_liquidation_dust_flash", 0.99, context=ctx_v18)
        self.assertEqual(zero_bandit.context_arms[ctx_v18.invalidation_key()]["oracle_lag_liquidation_dust_flash"]["empirical_pulls"], 1.0)
        self.assertNotIn(ctx_v19.invalidation_key(), zero_bandit.context_arms)
        zero_bandit.invalidate_context(ctx_v18)
        self.assertNotIn(ctx_v18.invalidation_key(), zero_bandit.context_arms)

        # 5. Persistence & reload across SQLite + Cognee feedback JSON
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            db_path = tmp_dir / "asi_arch_memory.db"
            json_path = tmp_dir / "cognee_feedback.json"
            json_path.write_text(
                json.dumps(
                    {
                        "format": "Cognee-ECL-v1",
                        "strategy_penalties": {"Movy_Fuzzer": -0.15},
                        "insights": [{"insight_id": "KEEP-EXISTING"}],
                    }
                ),
                encoding="utf-8",
            )

            b1 = ContextualBanditScheduler(use_priors=True, db_path=db_path, feedback_json_path=json_path)
            b1.record_reward(
                "oracle_lag_liquidation_dust_flash",
                0.0,
                context=ctx_v18,
                mission_key="MISSION-4D-001::test",
                provenance="empirical_isolated_execution",
            )

            # Verify JSON kept existing keys while adding strategy_bandit
            persisted_json = json.loads(json_path.read_text(encoding="utf-8"))
            self.assertEqual(persisted_json["strategy_penalties"]["Movy_Fuzzer"], -0.15)
            self.assertEqual(persisted_json["insights"][0]["insight_id"], "KEEP-EXISTING")
            self.assertIn("strategy_bandit", persisted_json)

            # Verify SQLite persisted state & history
            conn = sqlite3.connect(str(db_path))
            try:
                hist_cnt = conn.execute("SELECT COUNT(*) FROM strategy_bandit_history").fetchone()[0]
            finally:
                conn.close()
            self.assertEqual(hist_cnt, 1)

            # Simulated restart via SQLite reload and via JSON-only reload
            b_reload_sql = ContextualBanditScheduler(db_path=db_path)
            self.assertEqual(b_reload_sql.arms["oracle_lag_liquidation_dust_flash"]["empirical_pulls"], 1.0)
            next_arm_sql, _ = b_reload_sql.select_arm(context=ctx_v18)
            self.assertEqual(next_arm_sql, "package_upgrade_legacy_object_diff")

            b_reload_json = ContextualBanditScheduler(feedback_json_path=json_path)
            self.assertEqual(b_reload_json.arms["oracle_lag_liquidation_dust_flash"]["empirical_pulls"], 1.0)
            next_arm_json, _ = b_reload_json.select_arm(context=ctx_v18)
            self.assertEqual(next_arm_json, "package_upgrade_legacy_object_diff")

    def test_tb5_end_to_end_dispatch_isolated_exec_attribution_and_restart_shift(self) -> None:
        # Move package that is SAFE against oracle-lag/dust (checks staleness + dust guard),
        # but VULNERABLE to package_upgrade_legacy_object_diff (mutates versioned Reserve without check).
        move_files = [
            {
                "package": "navi_upgrade_pkg",
                "path": "sources/lending.move",
                "source": """
                module navi::lending {
                    public struct Reserve has key {
                        id: UID,
                        version: u64,
                        total_debt: u64
                    }
                    public fun liquidate_with_guards(
                        reserve: &mut Reserve,
                        clock: &Clock,
                        oracle_publish_time: u64,
                        repay: u64
                    ) {
                        assert!(clock.timestamp_ms() - oracle_publish_time <= 15000, 100);
                        let min_dust_threshold = 100000;
                        let post_debt = reserve.total_debt - repay;
                        assert!(post_debt == 0 || post_debt >= min_dust_threshold, 101);
                        reserve.total_debt = post_debt;
                    }
                }
                """,
            }
        ]
        ctx_4d = FourthDimensionContext(
            old_version="pkg:v17",
            new_version="pkg:v18",
            integration_path=("navi::lending::liquidate_with_guards",),
            legacy_objects=("Reserve",),
            target_protocol="NAVI_Prime",
        )

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            db_path = tmp_dir / "asi_arch_memory.db"
            json_path = tmp_dir / "cognee_feedback.json"

            # Session 1 (before simulated restart)
            swarm1 = ASIArchSwarmCoordinator(db_path=db_path, feedback_json_path=json_path)
            try:
                cycle1 = swarm1.run_strategy_guided_verification(
                    move_files=move_files,
                    context_4d=ctx_4d,
                    run_id="RUN-TB5-CYCLE1",
                )
            finally:
                swarm1.close()

            # Cycle 1 chose oracle_lag_liquidation_dust_flash via UCB1 prior,
            # separated strategy arm from active non-Belobog frameworks, ran AST + Z3,
            # found NO oracle-lag/dust violation -> attributed 0.0 reward strictly to that arm.
            self.assertEqual(cycle1["dispatch_plan"]["strategy_arm"], "oracle_lag_liquidation_dust_flash")
            fw_ids_1 = {fw["framework_id"] for fw in cycle1["dispatch_plan"]["framework_plan"]}
            self.assertNotIn("belobog_issta26", fw_ids_1)
            self.assertIn("z3_cvc5_smt", fw_ids_1)
            self.assertEqual(cycle1["bandit_attribution"]["strategy_arm"], "oracle_lag_liquidation_dust_flash")
            self.assertEqual(cycle1["bandit_attribution"]["normalized_reward"], 0.0)
            self.assertEqual(
                cycle1["bandit_snapshot"]["arms"]["oracle_lag_liquidation_dust_flash"]["empirical_pulls"],
                1.0,
            )
            self.assertEqual(
                cycle1["bandit_snapshot"]["arms"]["package_upgrade_legacy_object_diff"]["empirical_pulls"],
                0.0,
            )

            # Session 2 (after simulated restart from persisted SQLite + JSON)
            swarm2 = ASIArchSwarmCoordinator(db_path=db_path, feedback_json_path=json_path)
            try:
                # Next UCB1 selection demonstrably shifted away from oracle_lag_liquidation_dust_flash!
                cycle2 = swarm2.run_strategy_guided_verification(
                    move_files=move_files,
                    context_4d=ctx_4d,
                    run_id="RUN-TB5-CYCLE2",
                )
                # Also exercise execute_phase_shifted_audit & ingest_raw_framework_outputs wiring
                audit_res = swarm2.execute_phase_shifted_audit(
                    move_files=move_files,
                    run_id="RUN-TB5-PHASED",
                    old_version="pkg:v17",
                    new_version="pkg:v18",
                    legacy_objects=("Reserve",),
                    strategy_arm="package_upgrade_legacy_object_diff",
                )
                ingest_res = swarm2.ingest_raw_framework_outputs(
                    {
                        "movy": {"invariant_breaches": [{"breach_id": "B-UPG-1"}]},
                        "parallax": {"total_anomalous_extraction_usd": 250.0, "reproduced_on_fork": True},
                        "prover": {"counterexample_trace": "legacy_object_version != current_version"},
                    },
                    target_mission="MISSION-4D-002",
                    context_4d=ctx_4d,
                )
            finally:
                swarm2.close()

            self.assertEqual(cycle2["dispatch_plan"]["strategy_arm"], "package_upgrade_legacy_object_diff")
            self.assertNotIn("belobog_issta26", {fw["framework_id"] for fw in cycle2["dispatch_plan"]["framework_plan"]})
            self.assertNotEqual(
                cycle2["dispatch_plan"]["strategy_arm"],
                cycle1["dispatch_plan"]["strategy_arm"],
            )
            self.assertTrue(cycle2["execution_outcome"]["z3_counterexample_found"])
            self.assertGreater(cycle2["bandit_attribution"]["normalized_reward"], 0.4)
            self.assertEqual(
                cycle2["bandit_snapshot"]["arms"]["package_upgrade_legacy_object_diff"]["empirical_pulls"],
                1.0,
            )
            self.assertEqual(audit_res["dispatched_strategy_arm"], "package_upgrade_legacy_object_diff")
            self.assertEqual(ingest_res["bandit_attribution"]["strategy_arm"], "package_upgrade_legacy_object_diff")
            self.assertGreater(ingest_res["bandit_attribution"]["normalized_reward"], 0.8)


if __name__ == "__main__":
    unittest.main()
