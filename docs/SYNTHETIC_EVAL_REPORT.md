# Synthetic Evaluation & ASI-Arch Readiness Report

- **Total Queries**: 8
- **Passed Queries**: 8
- **Citation Recall**: 100.0%
- **ASI-Arch Composite Fitness Score F(c)**: 0.6488
- **Persistent Graph Nodes**: 12
- **Persistent Graph Edges**: 6

## Per-Query Citation Verification

| Query ID | Query | Expected Citations | Retrieved Citations | Status |
|---|---|---|---|---|
| `Q-001` | What should be checked when a capability controls privileged mutation? | `KNOW-SUI-CAPABILITY-PROVENANCE-001, KNOW-SUI-SHARED-AUTH-001` | `KNOW-SUI-CAPABILITY-PROVENANCE-001, KNOW-SUI-SHARED-AUTH-001` | **PASS** |
| `Q-002` | How do programmable transaction blocks affect state invariants? | `KNOW-SUI-PTB-INVARIANT-001` | `KNOW-SUI-PTB-INVARIANT-001, KNOW-SUI-DEFI-ACCOUNTING-001` | **PASS** |
| `Q-003` | What is the defensive approach for oracle freshness and unit normalization? | `KNOW-SUI-ORACLE-INTEGRITY-001` | `KNOW-SUI-ORACLE-INTEGRITY-001, KNOW-SUI-ACCOUNTING-ARITHMETIC-001` | **PASS** |
| `Q-004` | Which checks keep arithmetic and rounding explicit in accounting logic? | `KNOW-SUI-ACCOUNTING-ARITHMETIC-001` | `KNOW-SUI-ACCOUNTING-ARITHMETIC-001, KNOW-SUI-DEFI-ACCOUNTING-001` | **PASS** |
| `Q-005` | When should indexer results be treated as derived rather than authoritative? | `KNOW-SUI-INDEXING-CONSISTENCY-001` | `KNOW-SUI-INDEXING-CONSISTENCY-001, KNOW-SUI-PTB-INVARIANT-001` | **PASS** |
| `Q-006` | What should be tested for bridge or message replay safety? | `KNOW-SUI-BRIDGE-MESSAGING-001` | `KNOW-SUI-BRIDGE-MESSAGING-001, KNOW-SUI-CAPABILITY-PROVENANCE-001` | **PASS** |
| `Q-007` | What are the key dimensions of protocol-version-specific limits? | `KNOW-SUI-PROTOCOL-LIMITS-001` | `KNOW-SUI-PROTOCOL-LIMITS-001, KNOW-SUI-DEFI-ACCOUNTING-001` | **PASS** |
| `Q-008` | How should DeFi accounting be treated across different protocols? | `KNOW-SUI-DEFI-ACCOUNTING-001` | `KNOW-SUI-DEFI-ACCOUNTING-001, KNOW-SUI-ACCOUNTING-ARITHMETIC-001` | **PASS** |
