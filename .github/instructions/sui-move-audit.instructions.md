---
name: Sui Move Audit Instructions
description: Use when reviewing authorized Sui Move packages, Move modules, object ownership, PTBs, DeFi accounting, or local security tests.
applyTo: "**/*.move,**/Move.toml,.github/schemas/*.json"
---

# Sui Move review checklist

- Begin with the declared scope and the pinned target revision. Read package manifests and the relevant caller/callee paths before drawing conclusions.
- Treat historical pattern catalogs and audit reports as leads, not proof. Before using a source, verify its canonical publisher, immutable revision, license/permission, and Sui/Move relevance; do not repeat coverage counts unless verified for that revision.
- Review Sui object ownership and abilities, capability/witness exposure, shared-object access and sequencing, PTB composition, dynamic-field access, package upgrades, and cross-module accounting.
- For DeFi code, trace units and rounding through deposits, borrows, repayments, liquidations, fees, oracle freshness, caps, and residual balances. Keep protocol-specific rules separate; never assume one protocol's close factor or oracle rules apply to another.
- Distinguish the Move bytecode verifier's language/resource-safety guarantees from application-level economic and authorization invariants.
- Label each issue as confirmed, likely, or hypothesis. A scanner/pattern hit is not confirmation. Cite code and reachable call paths; record missing evidence.
- **Schema boundary:** `.github/schemas/*.json` (`candidate-finding.schema.json`, `audit-run.schema.json`, `validation-result.schema.json`) govern **external offline disclosure packets** only and are closed schemas: do not add unsupported fields such as `pattern_matched`, `historical_similarity`, or `needs_sandbox_validation`; include verified context only in the schema's supported evidence, claim, preconditions, and disconfirming-evidence fields. Active internal V13 runtime contracts on GCP `shadow-control` are governed separately by `config/system-contracts.json`.
- Use only the schema's bounded impact classes and explain the rationale qualitatively. Do not estimate payout, profit, or real-world funds at risk. Confidence is a triage aid, not proof.
- Propose local regression tests using synthetic objects and bounded values. Do not create asset-draining PoCs, real addresses, live transactions, or scripts targeting deployed contracts.
- A test plan is not authorization to run it. Require explicit human approval, a pinned authorized package revision, an allowlisted local test, synthetic state, and independently verified network denial. Do not assume a fork, `latest` checkpoint, or named sandbox is safe or available.
- When a local test exposes a defect, preserve the smallest failing case and suggest the least invasive fix. Do not alter target code unless the user explicitly requests a patch.
