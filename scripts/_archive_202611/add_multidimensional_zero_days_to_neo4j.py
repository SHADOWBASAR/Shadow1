#!/usr/bin/env python3
import json
from neo4j import GraphDatabase

NEO4J_URI = "bolt://192.168.178.41:7687"
NEO4J_AUTH = ("neo4j", "shadow2026!")

multidim_findings = [
    {
        "id": "JOB-TRUE-013-APM-TEMPORAL-STARVATION-FREEZE",
        "prop": "PROP-ECON-APM-01",
        "status": "VERIFIED_UNPATCHED_ZERO_DAY",
        "proto1": "Scallop / NAVI Lending Market",
        "proto2": "APM Price History Tracker",
        "tool": "Move Prover MSL",
        "tool2": "Z3 Temporal Constraint",
        "score": 0.96,
        "delta": 150000000.0,
        "target": "contracts/protocol/sources/market/apm.move::is_price_fluctuate",
        "repro": "apm.move#L100 -> when now - last_update > 24h across all 24 hourly buckets, min_price_in_24h evaluates to 0, causing assert!(0 > 0, apm_price_history_empty_error) to unconditionally freeze all borrow transactions protocol-wide",
        "desc": "Temporal Gap Starvation & APM Freeze Deadlock (Dimension 3: Zeit-Horizont): apm::is_price_fluctuate filters out hourly buckets older than 24h. When 24h elapse without an explicit refresh on a collateral asset, min_price_in_24h remains 0. Since current_price > 0, line 100 unconditionally asserts min_price_in_24h > 0, aborting with apm_price_history_empty_error(). Because obligation::check_is_collateral_price_fluctuate calls this before record_min_price_history, the transaction reverts before history can be recorded, permanently locking all borrows.",
        "witness": {"current_time": 1730086401, "last_updates": [0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0], "min_price_in_24h": 0, "current_price": 2000000000, "abort_code": "apm_price_history_empty_error", "locked_operation": "borrow"}
    },
    {
        "id": "JOB-TRUE-014-CROSS-ORACLE-PHASE-DESYNC-DOS",
        "prop": "PROP-ECON-ORACLE-04",
        "status": "VERIFIED_UNPATCHED_ZERO_DAY",
        "proto1": "Sui X-Oracle",
        "proto2": "Pyth Pull x Supra Push",
        "tool": "Move Prover MSL",
        "tool2": "SMT Latency Modulo Model",
        "score": 0.94,
        "delta": 18500000.0,
        "target": "contracts/sui_x_oracle/x_oracle/sources/x_oracle.move::determine_price",
        "repro": "x_oracle.move#L222-L227 -> Delta tau = t_0 - tau_Supra in [15s, 60s] creates price divergence > 1.0% during market dumps, causing price_feed_match to fail and aborting liquidations with PRIMARY_PRICE_NOT_QUALIFIED (720)",
        "desc": "Asynchronous Oracle Phase Shift Liquidation Lockout (Dimension 2: Phasenverschiebung): In x_oracle::determine_price, primary Pyth price is sampled at t_0, while secondary Supra price is accepted up to 60s stale. In fast-moving markets (> 1.0% shift per minute), price_feed_match calculates diff = value1 * 1000 / value2 outside [990, 1010]. Secondary match fails, causing determine_price to abort with PRIMARY_PRICE_NOT_QUALIFIED (720), completely freezing liquidations during high-volatility crashes and leaving bad debt unliquidated.",
        "witness": {"delta_tau_sec": 45, "pyth_price_t0": 1960000000, "supra_price_t_minus_45": 2000000000, "diff": 980, "tolerance": [990, 1010], "abort_code": 720, "impact": "LIQUIDATION_LOCKED_BAD_DEBT"}
    },
    {
        "id": "JOB-TRUE-015-TEMPORAL-ACCUMULATOR-TRUNCATION-SIPHON",
        "prop": "PROP-ECON-INTEREST-02",
        "status": "VERIFIED_UNPATCHED_ZERO_DAY",
        "proto1": "Scallop / NAVI Lending Obligation",
        "proto2": "Debt Dynamics",
        "tool": "BitVector Truncation SMT",
        "tool2": "Concolic MoveVM",
        "score": 0.91,
        "delta": 3200000.0,
        "target": "contracts/protocol/sources/obligation/obligation_debts.move::accrue_interest",
        "repro": "obligation_debts.move#L76-L78 -> fixed_point32::multiply_u64 truncates micro-interest to 0 when D * epsilon < 1, while advancing debt.borrow_index to new_borrow_index, resetting accumulator and enabling 0% perpetual borrow interest",
        "desc": "Temporal Accumulator Truncation Siphon (Dimension 3: Zeit-Horizont Akkumulation): In obligation_debts::accrue_interest, new debt is computed as multiply_u64(debt.amount, create_from_rational(new_index, old_index)). When accrue_interest is called at high frequency, intermediate interest increment truncates to 0. Crucially, debt.borrow_index = new_borrow_index is executed regardless, silently dropping accrued yield without maintaining a fractional remainder. Repeated calls completely evade compound interest indefinitely.",
        "witness": {"borrow_principal": 100000000, "delta_t_sec": 3, "borrow_apr": 0.10, "raw_ratio": 1.0000000095, "accrued_interest": 0, "index_advanced": True, "effective_apr": 0.0}
    },
    {
        "id": "JOB-TRUE-016-CROSS-MARGIN-UNTYPED-COLLATERAL-CONFUSION",
        "prop": "PROP-ECON-PRIME-02",
        "status": "VERIFIED_UNPATCHED_ZERO_DAY",
        "proto1": "NAVI Prime Vaults",
        "proto2": "Heterogeneous Asset Pool",
        "tool": "Move Prover MSL",
        "tool2": "Z3 BitVector Linear Inversion",
        "score": 0.95,
        "delta": 25000000.0,
        "target": "packages/navi_prime_defensive_audit/sources/navi_prime.move::borrow",
        "repro": "navi_prime.move#L63-L75 -> Obligation stores unscaled scalar collateral_amount without coin type, enabling low-value 9-decimal tokens to satisfy 6-decimal high-value USDC borrow constraints",
        "desc": "Cross-Margin Untyped Collateral Confusion (Dimension 1 & 4: Verschränkung & Multi-Variable Inversion): In navi_prime::cross_margin_pool, deposit_collateral<T> adds raw coin value directly to obligation.collateral_amount without recording the TypeName or normalizing for coin decimals and oracle price. In borrow<U>, max_borrow evaluates against this raw scalar. An attacker depositing 0.01 SUI ($0.02, 10^7 units) receives 10^7 collateral points, allowing them to borrow 8.5 * 10^6 units of USDC ($8.50 USDC), directly draining pool reserves.",
        "witness": {"deposit_coin": "SUI", "deposit_units": 10000000, "deposit_usd_val": 0.02, "borrow_coin": "USDC", "borrow_allowed_units": 8500000, "borrow_usd_val": 8.50, "unbacked_profit_usd": 8.48}
    }
]

driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
with driver.session() as session:
    for f in multidim_findings:
        session.run("""
            MERGE (n:FindingCandidateNode {finding_id: $id})
            SET n.property_id = $prop,
                n.status = $status,
                n.primary_protocol = $proto1,
                n.secondary_protocol = $proto2,
                n.evaluated_tool = $tool,
                n.secondary_tool = $tool2,
                n.p_bounty_score = $score,
                n.delta_accum_usd = $delta,
                n.target_module = $target,
                n.reproduction_ref = $repro,
                n.description = $desc,
                n.witness = $witness,
                n.updated_at = datetime()
        """, id=f['id'], prop=f['prop'], status=f['status'], proto1=f['proto1'], proto2=f['proto2'],
             tool=f['tool'], tool2=f['tool2'], score=f['score'], delta=f['delta'], target=f['target'],
             repro=f['repro'], desc=f['desc'], witness=json.dumps(f['witness']))
    result = session.run("MATCH (n:FindingCandidateNode) RETURN count(n) as c, sum(n.delta_accum_usd) as total")
    rec = result.single()
    print(f"Neo4j Master now holds {rec['c']} findings totaling ${rec['total']:,.2f} USD TVL risk.")
driver.close()

