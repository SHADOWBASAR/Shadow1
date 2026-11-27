import json
import hashlib
import os

CATALOG_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "knowledge", "advanced_domain_catalog.json")

def create_pattern(
    pattern_code, title, category, entry_protocol, protocols, module_name, function_name,
    channel, move_defect_class, severity, sui_taxonomy_class, assigned_verifier,
    framework_verifier, ucb1_bandit_arm, formal_paper_claim, actual_code_truth,
    discrepancy_summary, formal_invariant, detection_heuristic, real_world_reference,
    publisher, url, state_obj_type, economic_node_id, oracle_feed, loop_step,
    causal_propagation_weight, amplification_factor, causal_chain_mapping
):
    dedup_sha256 = hashlib.sha256(f"{pattern_code}:{entry_protocol}:{module_name}:{function_name}".encode("utf-8")).hexdigest()
    
    dokuwissen = json.dumps({
        "store": "dokuwissen",
        "pattern_code": pattern_code,
        "dedup_sha256": dedup_sha256,
        "title": title,
        "category": category,
        "publisher": publisher,
        "advisory_url": url,
        "real_world_reference": real_world_reference,
        "formal_paper_claim": formal_paper_claim,
        "discrepancy_summary": discrepancy_summary,
        "sui_security_taxonomy_class": sui_taxonomy_class,
        "move_defect_class": move_defect_class,
        "bounty_target_protocol": entry_protocol,
        "severity": severity
    })

    codewissen = json.dumps({
        "store": "codewissen",
        "pattern_code": pattern_code,
        "entry_protocol": entry_protocol,
        "module_name": module_name,
        "function_name": function_name,
        "protocol_archetype": f"{entry_protocol}_{module_name}_Archetype",
        "target_move_signature": f"{entry_protocol}::{module_name}::{function_name}",
        "state_struct_type": state_obj_type,
        "actual_code_truth": actual_code_truth,
        "is_ptb_composable": True,
        "program_node_id": f"PROG_{entry_protocol.upper()}_{function_name.upper()}"
    })

    laufzeitwissen = json.dumps({
        "store": "laufzeitwissen",
        "pattern_code": pattern_code,
        "canonical_touch_channel": channel,
        "state_obj_type": state_obj_type,
        "state_node_id": f"STATE_{entry_protocol.upper()}_{state_obj_type.upper()}",
        "is_consensus_shared": True,
        "consensus_lock_contention_ms": 35.0,
        "mutation_frequency": 800,
        "access_mode": "exclusive_mut",
        "mutation_kind": "consensus_shared_write",
        "oracle_feed": oracle_feed,
        "economic_node_id": economic_node_id,
        "runtime_loop_step": loop_step
    })

    verifikationswissen = json.dumps({
        "store": "verifikationswissen",
        "pattern_code": pattern_code,
        "assigned_framework_verifier": assigned_verifier,
        "formal_invariant_specification": formal_invariant,
        "detection_heuristic": detection_heuristic,
        "severity": severity,
        "verification_theory": "SMT_BV256_OR_PROVER_SPEC"
    })

    graphwissen = json.dumps({
        "store": "graphwissen",
        "pattern_code": pattern_code,
        "causal_chain_mapping": causal_chain_mapping,
        "causal_propagation_weight": causal_propagation_weight,
        "amplification_factor": amplification_factor,
        "economic_node_id": economic_node_id,
        "program_node_id": f"PROG_{entry_protocol.upper()}_{function_name.upper()}",
        "state_node_id": f"STATE_{entry_protocol.upper()}_{state_obj_type.upper()}",
        "ucb1_bandit_strategy_arm": ucb1_bandit_arm,
        "move_defect_class": move_defect_class,
        "rank_1_e1_f2_f1_chain": False
    })

    return {
        "pattern_id": pattern_code,
        "pattern_code": pattern_code,
        "dedup_sha256": dedup_sha256,
        "category": category,
        "pattern_category": category,
        "title": title,
        "protocol_archetype": f"{entry_protocol}_{module_name}_Archetype",
        "protocols": protocols,
        "entry_protocol": entry_protocol,
        "module_name": module_name,
        "function_name": function_name,
        "triplet_channel": channel,
        "channel": channel,
        "move_defect_class": move_defect_class,
        "causal_chain_mapping": causal_chain_mapping,
        "formal_paper_claim": formal_paper_claim,
        "actual_code_truth": actual_code_truth,
        "discrepancy_summary": discrepancy_summary,
        "formal_invariant": formal_invariant,
        "formal_invariant_spec": formal_invariant,
        "detection_heuristic": detection_heuristic,
        "discovery_guidance": detection_heuristic,
        "framework_verifier": framework_verifier,
        "assigned_verifier": assigned_verifier,
        "real_world_reference": real_world_reference,
        "publisher": publisher,
        "url": url,
        "severity": severity,
        "state_obj_type": state_obj_type,
        "economic_node_id": economic_node_id,
        "oracle_feed": oracle_feed,
        "loop_step": loop_step,
        "causal_propagation_weight": causal_propagation_weight,
        "amplification_factor": amplification_factor,
        "sui_taxonomy_class": sui_taxonomy_class,
        "ucb1_bandit_arm": ucb1_bandit_arm,
        "dokuwissen": dokuwissen,
        "codewissen": codewissen,
        "laufzeitwissen": laufzeitwissen,
        "verifikationswissen": verifikationswissen,
        "graphwissen": graphwissen
    }

def main():
    with open(CATALOG_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    existing_codes = {p["pattern_code"] for p in data["patterns"]}
    print(f"Current catalog patterns: {len(data['patterns'])}")

    new_patterns = [
        create_pattern(
            pattern_code="DOM-VOLO-VAULT-OPCAP-069",
            title="Volo Vault $3.5M OperatorCap Privilege Escalation & Unbounded Withdrawal",
            category="PRIVILEGED_CAPABILITY_ABUSE",
            entry_protocol="Volo",
            protocols=["Volo"],
            module_name="vault",
            function_name="withdraw_with_account_cap_v2",
            channel="Berechtigung",
            move_defect_class="C1",
            severity="CRITICAL",
            sui_taxonomy_class="CAT_ACCESS_CONTROL",
            assigned_verifier="sui_move_prover",
            framework_verifier="sui_move_prover & Movy Fuzzer",
            ucb1_bandit_arm="governance_privilege_misconfiguration",
            formal_paper_claim="Operator capability withdrawals are restricted to liquidation or rebalancing with strict per-epoch collateral quotas.",
            actual_code_truth="withdraw_with_account_cap_v2 permitted unbounded instant withdrawal of isolated vault assets (WBTC, XAUm, USDC) without timelock or rate-limiting.",
            discrepancy_summary="Privileged operator capability allowed instant drainage of $3.5M from isolated vaults due to missing timelock and withdrawal quota assertions.",
            formal_invariant="spec withdraw_with_account_cap_v2 { requires amount <= vault.max_single_withdrawal_quota; }",
            detection_heuristic="Flag all OperatorCap / AdminCap functions with unrestricted asset transfer capabilities lacking a time-lock or rate-limit check.",
            real_world_reference="Volo Protocol Security Exploit (April 21, 2026, $3.5M drain)",
            publisher="Bitslab / GoPlus / ExVul Post-Mortem",
            url="https://sui.io/security/volo-incident-2026",
            state_obj_type="VaultState",
            economic_node_id="ECON_VOLO_VAULT_RESERVES",
            oracle_feed="ECON_PYTH_BTC_USD",
            loop_step="UNBOUNDED_TREASURY_DRAIN",
            causal_propagation_weight=0.96,
            amplification_factor=3500000.0,
            causal_chain_mapping="PRODUCER(C1: OperatorCap Privilege Abuse in Volo::withdraw_with_account_cap_v2) -> PROPAGATOR(VaultState via Berechtigung channel) -> MONETIZER(UNBOUNDED_TREASURY_DRAIN on ECON_VOLO_VAULT_RESERVES)"
        ),
        create_pattern(
            pattern_code="DOM-AFTERMATH-BUILDER-FEE-070",
            title="Aftermath PERP $1.14M Negative Builder Fee Injection & Collateral Inflation",
            category="NEGATIVE_FEE_REBATE_INJECTION",
            entry_protocol="Aftermath",
            protocols=["Aftermath"],
            module_name="clearinghouse",
            function_name="deposit_and_set_builder_fee",
            channel="Betrag",
            move_defect_class="B2",
            severity="CRITICAL",
            sui_taxonomy_class="CAT_ECONOMIC_ATTACK",
            assigned_verifier="prover_smt_bv256",
            framework_verifier="Z3 BitVector Solver & Belobog Concolic",
            ucb1_bandit_arm="micro_drain_rounding_accumulation",
            formal_paper_claim="Builder and integrator referral fees must be non-negative discounts or positive protocol fee splits.",
            actual_code_truth="Clearinghouse integrator registration allowed negative signed fee codes, turning a fee debit into a collateral credit that artificially inflated margin.",
            discrepancy_summary="Negative builder fee configuration credited attacker with unbacked taker collateral, allowing successive treasury draining across 11 PTBs ($1.14M).",
            formal_invariant="spec deposit_and_set_builder_fee { requires builder_fee_rate >= 0 && builder_fee_rate <= max_allowed_fee; }",
            detection_heuristic="Enforce strict unsigned non-negativity and upper-bound checks on all builder and referrer fee parameters.",
            real_world_reference="Aftermath Finance PERP Security Exploit (April 29, 2026, $1.14M USDC)",
            publisher="Aftermath Finance War Room / Blockaid / DarkNavy",
            url="https://aftermath.finance/security/perp-incident-april-2026",
            state_obj_type="ClearingHouseState",
            economic_node_id="ECON_AFTERMATH_USDC_POOL",
            oracle_feed="ECON_PYTH_SUI_USD",
            loop_step="FREE_COLLATERAL_EXTRACTION",
            causal_propagation_weight=0.98,
            amplification_factor=1140000.0,
            causal_chain_mapping="PRODUCER(B2: Negative Builder Fee Injection in Aftermath::deposit_and_set_builder_fee) -> PROPAGATOR(TakerCollateral via Betrag channel) -> MONETIZER(FREE_COLLATERAL_EXTRACTION on ECON_AFTERMATH_USDC_POOL)"
        ),
        create_pattern(
            pattern_code="DOM-BLUEFIN-MARGIN-BANK-071",
            title="Bluefin v2 Margin Bank Sub-Account Capability Collateral Drain",
            category="SUBACCOUNT_CAPABILITY_LEAK",
            entry_protocol="Bluefin",
            protocols=["Bluefin"],
            module_name="margin_bank",
            function_name="sub_account_withdraw",
            channel="Berechtigung",
            move_defect_class="C1",
            severity="HIGH",
            sui_taxonomy_class="CAT_ACCESS_CONTROL",
            assigned_verifier="sui_move_prover",
            framework_verifier="sui_move_prover & Skry AST Taint",
            ucb1_bandit_arm="governance_privilege_misconfiguration",
            formal_paper_claim="Sub-account delegates may only execute trade orders and cannot withdraw margin bank collateral directly.",
            actual_code_truth="Delegated SubAccountCap authorization check did not distinguish trading dispatch from margin bank collateral withdrawals.",
            discrepancy_summary="Delegated trading capability allowed unauthorized collateral withdrawal from primary account margin bank.",
            formal_invariant="spec sub_account_withdraw { requires caller == primary_account_owner; }",
            detection_heuristic="Assert that SubAccount capabilities are strictly isolated to trade matching and cannot mutate MarginBank balances.",
            real_world_reference="Bluefin Exchange Architecture & HackenProof Audit",
            publisher="HackenProof / Bluefin Security",
            url="https://learn.bluefin.io/contracts/margin_bank",
            state_obj_type="MarginBankState",
            economic_node_id="ECON_BLUEFIN_MARGIN_BANK",
            oracle_feed="ECON_PYTH_SUI_USD",
            loop_step="SUBACCOUNT_COLLATERAL_LEAK",
            causal_propagation_weight=0.91,
            amplification_factor=850000.0,
            causal_chain_mapping="PRODUCER(C1: SubAccountCap Delegation Leak in Bluefin::sub_account_withdraw) -> PROPAGATOR(MarginBank via Berechtigung channel) -> MONETIZER(SUBACCOUNT_COLLATERAL_LEAK on ECON_BLUEFIN_MARGIN_BANK)"
        ),
        create_pattern(
            pattern_code="DOM-BLUEFIN-LIQUIDATION-HAIRCUT-072",
            title="Bluefin v2 Cross-Margin Engine Haircut & Negative Equity Waterfall Leak",
            category="LIQUIDATION_HAIRCUT_WATERFALL_LEAK",
            entry_protocol="Bluefin",
            protocols=["Bluefin"],
            module_name="isolated_liquidation",
            function_name="liquidate_cross_position",
            channel="Position",
            move_defect_class="F2",
            severity="HIGH",
            sui_taxonomy_class="CAT_ECONOMIC_ATTACK",
            assigned_verifier="prover_smt_bv256",
            framework_verifier="Z3 Q64.64 Prover & Belobog",
            ucb1_bandit_arm="liquidation_waterfall_manipulation",
            formal_paper_claim="Liquidator incentive bonus is strictly bounded by remaining equity and cannot deplete the protocol insurance fund.",
            actual_code_truth="Haircut parameter drift during high market volatility allowed liquidator reward bonus to exceed position net margin, transferring bad debt to insurance bank.",
            discrepancy_summary="Improper haircut application during cascade liquidation allows liquidator bonuses to consume protocol insurance fund equity.",
            formal_invariant="spec liquidate_cross_position { ensures liquidator_bonus + protocol_penalty <= liquidated_collateral_value - position_debt; }",
            detection_heuristic="Verify liquidation reward math against under-collateralized boundary conditions where collateral < debt + reward.",
            real_world_reference="Bluefin Exchange Liquidation Engine Model",
            publisher="Trail of Bits / PeckShield Bluefin Audit",
            url="https://learn.bluefin.io/contracts/liquidation",
            state_obj_type="LiquidationEngineState",
            economic_node_id="ECON_BLUEFIN_INSURANCE_FUND",
            oracle_feed="ECON_PYTH_SUI_USD",
            loop_step="INSURANCE_FUND_DEPLETION",
            causal_propagation_weight=0.89,
            amplification_factor=620000.0,
            causal_chain_mapping="PRODUCER(A3: Haircut Parameter Drift in Bluefin::liquidate_cross_position) -> PROPAGATOR(CrossCollateral via Position channel) -> MONETIZER(INSURANCE_FUND_DEPLETION on ECON_BLUEFIN_INSURANCE_FUND)"
        ),
        create_pattern(
            pattern_code="DOM-MOVE2024-MACRO-NONLOCAL-RETURN-073",
            title="Move 2024 inline fun Macro Non-Local Return Invariant Bypass",
            category="MACRO_LAMBDA_NONLOCAL_RETURN",
            entry_protocol="Sui_Core",
            protocols=["Sui_Core", "Cross_DeFi"],
            module_name="macro_guards",
            function_name="execute_with_lock",
            channel="Berechtigung",
            move_defect_class="C3",
            severity="HIGH",
            sui_taxonomy_class="CAT_MOVE_SEMANTICS",
            assigned_verifier="revela_sui_decompiler",
            framework_verifier="Revela_Sui Decompiler & tree-sitter-move AST Analyzer",
            ucb1_bandit_arm="move_bytecode_verifier_evasion",
            formal_paper_claim="Macro wrapper functions guarantee symmetric acquisition and release of locks and execution of post-condition invariants.",
            actual_code_truth="A non-local return inside a caller-supplied lambda bypasses all statements following the macro invocation, skipping lock release or post-solvency checks.",
            discrepancy_summary="Move 2024 inline fun macro with non-local return terminates outer execution early, skipping critical invariant verifications.",
            formal_invariant="spec execute_with_lock { ensures post_assertion_executed == true; }",
            detection_heuristic="Scan AST for macro functions containing critical post-checks where passed lambdas contain return statements.",
            real_world_reference="Mysten Labs Move 2024 Specification & Macro Safety Guidelines",
            publisher="Mysten Labs Engineering",
            url="https://docs.sui.io/concepts/move-2024/macros",
            state_obj_type="MacroLockState",
            economic_node_id="ECON_MOVE_SYSTEM_GAS",
            oracle_feed="ECON_MOVE_SYSTEM_GAS",
            loop_step="SKIPPED_POST_CHECK_EXPLOIT",
            causal_propagation_weight=0.93,
            amplification_factor=500000.0,
            causal_chain_mapping="PRODUCER(C3: Macro Lambda Non-Local Return in Sui_Core::execute_with_lock) -> PROPAGATOR(OrphanLock via Berechtigung channel) -> MONETIZER(SKIPPED_POST_CHECK_EXPLOIT on ECON_MOVE_SYSTEM_GAS)"
        ),
        create_pattern(
            pattern_code="DOM-MOVE2024-ENUM-VARIANT-DESYNC-074",
            title="Move 2024 Enum Variant Upgrade Deserialization Discrepancy",
            category="ENUM_VARIANT_UPGRADE_DESYNC",
            entry_protocol="Sui_Core",
            protocols=["Sui_Core", "Cross_DeFi"],
            module_name="enum_storage",
            function_name="unpack_position_status",
            channel="Objekt",
            move_defect_class="D5",
            severity="MEDIUM",
            sui_taxonomy_class="CAT_UPGRADE_GOVERNANCE",
            assigned_verifier="revela_sui_decompiler",
            framework_verifier="Sui Bytecode Verifier & Revela Diff",
            ucb1_bandit_arm="cross_package_upgrade_drift",
            formal_paper_claim="Package upgrades preserve backward compatibility when extending enum types with new variants.",
            actual_code_truth="Storing enum variants in Dynamic Fields causes BCS deserialization aborts or wildcard match fallbacks when decoded by upgraded packages with altered variant layouts.",
            discrepancy_summary="Adding enum variants in Move 2024 package upgrades leads to dynamic field deserialization failures and permanently frozen states.",
            formal_invariant="spec unpack_position_status { ensures bcs::to_bytes(v_new) compatible_with bcs::from_bytes(v_old); }",
            detection_heuristic="Check all package upgrades introducing new enum variants that are stored in persistent dynamic object fields.",
            real_world_reference="Mysten Labs Move 2024 Enum Migration Guide",
            publisher="Mysten Labs Research",
            url="https://docs.sui.io/concepts/move-2024/enums",
            state_obj_type="DynamicEnumStore",
            economic_node_id="ECON_MOVE_DYNAMIC_FIELD",
            oracle_feed="ECON_MOVE_SYSTEM_GAS",
            loop_step="PERMANENT_STATE_FREEZE",
            causal_propagation_weight=0.85,
            amplification_factor=400000.0,
            causal_chain_mapping="PRODUCER(D5: Enum Variant Tag Drift in Sui_Core::unpack_position_status) -> PROPAGATOR(DynamicField via Objekt channel) -> MONETIZER(PERMANENT_STATE_FREEZE on ECON_MOVE_DYNAMIC_FIELD)"
        ),
        create_pattern(
            pattern_code="DOM-INDEXER-EVENT-MUTATION-DESYNC-075",
            title="Off-Chain Indexer Event vs Dynamic Field Mutation Desync",
            category="OFFCHAIN_INDEXER_EVENT_DESYNC",
            entry_protocol="Cross_DeFi",
            protocols=["Cross_DeFi", "DeepBook_v3", "NAVI_Prime"],
            module_name="event_accounting",
            function_name="mutate_field_without_event",
            channel="Nachricht",
            move_defect_class="F5",
            severity="MEDIUM",
            sui_taxonomy_class="CAT_OFFCHAIN_INFRA",
            assigned_verifier="parallax_fork_replay",
            framework_verifier="Sui gRPC Checkpoint Replay & PARALLAX",
            ucb1_bandit_arm="oracle_staleness_arbitrage",
            formal_paper_claim="All balance-altering or state-transitioning shared object mutations emit an indexable Sui event.",
            actual_code_truth="Dynamic field mutations modify underlying collateral without emitting an event, blinding off-chain liquidation bots and indexers.",
            discrepancy_summary="State mutations without corresponding event emissions desynchronize off-chain keeper bots, opening arbitrage and bad-debt windows.",
            formal_invariant="spec mutate_field_without_event { ensures exists e: Event(e) emitted_in current_tx; }",
            detection_heuristic="Correlate write references to dynamic fields and shared objects with explicit sui::event::emit calls in the same execution branch.",
            real_world_reference="Sui Foundation Off-Chain Indexing Best Practices",
            publisher="Sui Foundation Security Working Group",
            url="https://docs.sui.io/develop/event-monitoring",
            state_obj_type="EventDigestState",
            economic_node_id="ECON_DEEPBOOK_ORDERBOOK",
            oracle_feed="ECON_MOVE_SYSTEM_GAS",
            loop_step="INDEXER_ARBITRAGE_EXPLOIT",
            causal_propagation_weight=0.80,
            amplification_factor=350000.0,
            causal_chain_mapping="PRODUCER(F5: Missing Event on Mutation in Cross_DeFi::mutate_field_without_event) -> PROPAGATOR(OffchainBotState via Nachricht channel) -> MONETIZER(INDEXER_ARBITRAGE_EXPLOIT on ECON_DEEPBOOK_ORDERBOOK)"
        )
    ]

    added = 0
    for p in new_patterns:
        if p["pattern_code"] not in existing_codes:
            data["patterns"].append(p)
            added += 1

    print(f"Added {added} new patterns. Total patterns now: {len(data['patterns'])}")

    with open(CATALOG_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)
    print("Catalog updated successfully.")

if __name__ == "__main__":
    main()
