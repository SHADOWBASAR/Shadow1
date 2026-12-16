---
name: shadow-sui-audit-workflow
description: End-to-end defensive Sui/Move audit workflow with query-first context, Movy/Prover/PARALLAX execution, E1/E2/E3 separation, UCB1, Leontief, and write-back discipline.
---

# SHADOW Sui Audit Workflow

Use this skill for Sui/Move defensive audits, prover tasks, PARALLAX fork replay, telemetry, UCB1/Leontief prioritization, and evidence write-back.

## Workflow
1. **Context/query first:** search local Git, Workboard, docs, Elastic/knowledge tools when available. Record source revision.
2. **Target binding:** package digest, module/function, checkpoint, object IDs, Move source/bytecode and test fixture must match.
3. **Framework execution:** Movy, Sui build/test/prover, Z3/cvc5, Skry, Knowdit, MoveScanner, Revela, PARALLAX, and CVLM only when available and authorized.
4. **Evidence discipline:** E1 = candidate/hint; E2 = at least two independent witness families plus patched negative control; E3 = defensive bounty-grade mainnet checkpoint replay with measured effect, patched control and reviewer sign-off.
5. **Feedback:** only verified gates may update reward, write findings, or change next decision. E1 priors remain bounded and reward 0.

## Safety Rules
- No mainnet/public transactions.
- No DB/graph/evidence reset.
- No credentials or gateway/ACL changes.
- No production deployment without the VM owner, backup, rollback and readback.
- No false-positive downgrade unless contradicted by independent evidence.

## Readback Chain
For each finding or candidate report:
`source -> caller -> input -> processing -> output -> writer -> reader -> next decision`.

## Acceptance
- A command line alone is insufficient; include exit code, input digest, output artifact, and consumer.
- Skipped/unavailable is neither pass nor proof.
- `full_loop_accepted` stays false unless the current repository contract's E2/E3 requirements are met.
