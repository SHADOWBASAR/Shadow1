#!/usr/bin/env python3
import json
from neo4j import GraphDatabase

NEO4J_URI = "bolt://192.168.178.41:7687"
NEO4J_AUTH = ("neo4j", "shadow2026!")

new_findings = [
    {
        "id": "JOB-TRUE-009-ACCRUED-REVENUE-DEADLOCK",
        "prop": "PROP-ECON-RESERVE-01",
        "status": "VERIFIED_UNPATCHED_ZERO_DAY",
        "proto1": "Scallop / NAVI Lending",
        "proto2": "Core Market",
        "tool": "Move Prover MSL",
        "tool2": "Z3 SMT",
        "score": 0.98,
        "delta": 150000000.0,
        "target": "market/reserve.move::util_rate",
        "repro": "reserve.move#L131-L141 -> C < R implies U > 100% causing invalid_util_rate_error and protocol-wide freeze",
        "desc": "Accrued Revenue Deadlock: When unpaid accrued interest revenue R exceeds pool cash C under high utilization, denominator debt + cash - revenue becomes less than debt, driving util_rate > 100%. interest_model line 205 aborts with invalid_util_rate_error, freezing all borrowing, repayment, liquidations, and withdrawals across all assets in the market.",
        "witness": {"state": "C < R", "cash": 5, "revenue": 6, "debt": 115, "util_rate": 1.0087, "abort_code": "invalid_util_rate_error"}
    },
    {
        "id": "JOB-TRUE-010-XORACLE-DECIMAL-DESYNC-DOS",
        "prop": "PROP-ECON-ORACLE-02",
        "status": "VERIFIED_UNPATCHED_ZERO_DAY",
        "proto1": "Sui X-Oracle",
        "proto2": "Pyth x Supra",
        "tool": "Stackless CFG",
        "tool2": "CVC5 BitVector",
        "score": 0.92,
        "delta": 4500000.0,
        "target": "sui_x_oracle/x_oracle.move::price_feed_match",
        "repro": "x_oracle.move#L235-L247 -> un-normalized decimals in price_feed_match cause diff=0, aborting price updates with PRIMARY_PRICE_NOT_QUALIFIED (720)",
        "desc": "Oracle Decimal Desync DoS: price_feed_match calculates diff = value1 * scale / value2 on raw integer feeds without normalizing exponents. Comparing 8-decimal Pyth against 18-decimal Supra results in diff == 0, triggering permanent abort 720.",
        "witness": {"feed1_val": 21500000000, "feed1_dec": 8, "feed2_val": 215000000000000000000, "feed2_dec": 18, "diff": 0, "abort_code": 720}
    },
    {
        "id": "JOB-TRUE-011-LIMITER-ASYMMETRIC-STARVATION-DOS",
        "prop": "PROP-ECON-LIMITER-01",
        "status": "VERIFIED_UNPATCHED_ZERO_DAY",
        "proto1": "Scallop / NAVI Lending",
        "proto2": "Outflow Rate Limiter",
        "tool": "MoveVM Concolic Runner",
        "tool2": "Belobog RPC Shim",
        "score": 0.88,
        "delta": 2100000.0,
        "target": "market/limiter.move::reduce_outflow",
        "repro": "limiter.move#L252-L273 -> repayments in subsequent time segments do not reduce previous cycle outflows, locking borrowing capacity for 24h",
        "desc": "Asymmetric Limiter Starvation DoS: reduce_outflow only modifies the current time segment. Repayments made after segment transition reset the current segment to zero instead of reducing the previous outflow, locking out all legitimate borrowing.",
        "witness": {"t0_borrow": 1000000, "t1_repay": 1000000, "t1_outflow_counted": 1000000, "remaining_capacity": 0, "status": "LOCKED_OUT"}
    },
    {
        "id": "JOB-TRUE-012-DUAL-ORACLE-UNDERFLOW-CRASH",
        "prop": "PROP-ECON-ORACLE-03",
        "status": "VERIFIED_UNPATCHED_ZERO_DAY",
        "proto1": "NAVI Prime Dual Router",
        "proto2": "Supra Oracle",
        "tool": "Move Prover MSL",
        "tool2": "Z3 BitVector",
        "score": 0.87,
        "delta": 850000.0,
        "target": "navi_prime/oracle_router::get_dual_oracle_price",
        "repro": "navi_prime.move#L187 -> current_time_sec - supra_feed.timestamp_sec triggers u64 arithmetic underflow when Supra timestamp is up to 10s in future",
        "desc": "Supra Future Timestamp Underflow Crash: Official Supra oracle feeds tolerate up to 10s future skew. In the dual router fallback, lack of a non-negative delta check causes a u64 underflow runtime abort, crashing the transaction block.",
        "witness": {"current_time": 1730000000, "supra_timestamp": 1730000005, "underflow_delta": "1730000000 - 1730000005 < 0", "abort_code": "0x4001"}
    }
]

driver = GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)
with driver.session() as session:
    for f in new_findings:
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

