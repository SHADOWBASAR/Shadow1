---
name: shadow-revela-decompiler
description: Activate when decompiling on-chain Sui Move .mv bytecode with Revela, analyzing closed-source packages, or detecting V1->V2 upgrade version-skew defects.
---

# SHADOW `Revela` Bytecode Decompiler & Upgrade-Skew (`W2_VERSION_SKEW`) Skill

## Workflow (`COMBO-1`: Closed-Source Bytecode -> AST/CFG/CPG -> Upgrade Diff -> Verification)
1. **Digest-Addressed Decompilation (`adapters/decompiler` & `vm_execution_bridge.rs:5401`):**
   - Command: `revela -b <module.mv>` writing deterministically into `<cache>/decompiled/<package_digest>/<module>.move`.
   - Essential for closed-source / bytecode-only packages (`navi_prime`, `turbos`, `aftermath`, `supra`, upgraded mainnet v2+ packages).
2. **Half-Open Version Interval & Upgrade Skew (`research/version_map_pilot/pilot.py` & `dual_graph.rs:437-485`):**
   - Separate `package_family` vs. `package_revision` vs. `shared_object_version`.
   - Apply OSV half-open interval semantics `first_affected <= version < first_fixed` (`Precision = 1.0`, `0` false positives).
   - Run `dual_graph::diff_cross_package_upgrade(v1_modules, v2_modules)` to detect legacy V1 entrypoints mutating Shared Objects without V2 `checked_package_version` guards.
3. **Mandatory Same-Cycle Promotion (`main.rs:2476-2492`):**
   - Standalone decompilation is `E1` structural triage ONLY. Automatically feed reconstructed Move AST/functions into `kuzu_cpg.db`, `sui-prover --functions <fn>`, and `movy sui fuzz --include-functions <fn>` within the same cycle.
