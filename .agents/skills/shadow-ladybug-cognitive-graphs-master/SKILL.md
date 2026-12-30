---
name: shadow-ladybug-cognitive-graphs-master
description: Comprehensive operational manual for LadybugDB v0.24 (lbug AST/CFG/CPG/W1-W11/NaviX HNSW), the full 8-layer SHADOW Cognitive Multi-Graph Ring (Sophia III, Cognee ECL, HelixDB 4096-bit HDC, PUMA MeTTa, Graphnosis, Neo4j L3, BigQuery/Kusto/Cosmos/Foundry IQ/Elastic), Sparse-Leontief + Discounted-UCB1 + 4D/10D MAP-Elites closed-loop feedback, and canonical VM memory paths.
---

# SHADOW LadybugDB v0.24 & Cognitive Multi-Graph Master Skill

Use this skill for ANY work involving **LadybugDB v0.24**, **AST/CFG/CPG/W1–W11 graphs**, **Sophia III**, **Cognee ECL**, **HelixDB**, **PUMA**, **Graphnosis**, **Neo4j L3**, **Domain Knowledge (`373.740` cells / `796` triplets / `5` stores)**, or **Leontief / UCB1 / MAP-Elites closed-loop steering**.

## 1. Hard Protection Rules (`F-28` & Process Isolation)
1. **ZERO DB Resets (`F-28`):** NEVER delete, truncate, or reset `ladybug_cpg_v27.lbug`, archived `kuzu_db` / `kuzu_cpg.db` / `kuzu_l2_db`, `asi_arch_memory.db`, `helix_graph_vector.sqlite3`, `cognee_feedback.json`, `graphnosis.gai`, or Neo4j L3. All migrations MUST be **additive and idempotent**.
2. **HARD pybind11 Isolation Guard (`ladybug` vs `kuzu`):** `edge_memory/ladybug_graph_engine.py` refuses to import `ladybug` in any Python process that already imported `kuzu`. ALWAYS isolate LadybugDB reads/writes in a dedicated subprocess (the exact pattern in `scripts/ops/shadow_graph_feedback_loop.py`) and import legacy Kuzu modules lazily only in separate processes.
3. **Canonical VM Memory Path (STOP THE SPLIT!):** On VM1 (`172.191.172.47`) and VM2 (`20.121.136.17`), ALL live memory/graph stores MUST resolve to **`/srv/shadow/prod/data/memory/`** — NEVER write divergent copies into `/opt/shadow/current/data/memory/`.
4. **Null & Identity Semantics:** Strictly separate `content_digest` from `run_id`, and `missing` (`null`/offline) from `measured_zero` (`0`).

## 2. LadybugDB v0.24 (`lbug`, MIT) — Active L2 Hot-Path Architecture
- **Engine:** `edge_memory/ladybug_graph_engine.py` (`LadybugGraphEngine`, NaviX HNSW vector index `FLOAT[64]` CPG + `FLOAT[1536]` semantic with cosine fallback).
- **Artifacts:** `ladybug_cpg_v27.lbug` (persistent DB) + atomic Zero-JSON Apache Arrow IPC v2 stream `lbug_l2_w1_w10.arrow` + `kuzu_l2_w1_w10_index.json` (read lock-free by `rust_controller/src/kuzu_cache.rs`).
- **Complete Schema (`edge_memory/ladybug_graph_engine.py:60-110`):**
  - **Core 4-Maps & Dual-Graph Nodes:** `ProgramNode`, `StateObjectNode`, `EconomicNode`, `CpgNode`, `SecurityProperty`, `ExecutionRunNode`, `DefectClass30`, `DualGraphNode`, `L2WTargetNode`, `MigrationReceiptNode`.
  - **AST/CFG/CPG Parity Nodes (PKG-145):** `AstNode`, `CfgBlock`, `TaintFlow`.
  - **8 Canonical Datalog CPG Edges (`A[target, source]`):** `WRITES_SHARED`, `READS_FEED`, `GUARDS`, `UPGRADED_FROM`, `PINNED_TO`, `TAKES_CAP`, `CHECKS_SENDER`, `WRAPS_OBJECT`.
  - **5 Extended Flow Edges:** `CALLS_CPG`, `TAINT_REACHES`, `PRODUCER_TO_PROPAGATOR`, `PROPAGATOR_TO_MONETIZER`, `TESTS_PROPERTY`.
  - **7 AST/CFG/CPG Edges:** `AST_CHILD`, `CFG_NEXT`, `DATA_DEP`, `CPG_CALLS`, `CPG_ACQUIRES`, `TAINT_SOURCE_OF`, `TAINT_SINKS_INTO`.
- **Tritemporal 3-Times Contract:** Every fact tracks `(imported_at, describes_code_at, modeled_effect_lag)` and half-open validity `[first_affected, first_fixed)` with automatic `STALE` cascade on V1->V2 upgrades.
- **PROVEN LIVE PRODUCTION GAPS TO CLOSE (Verified 2026-12-27 on VM1 `298k` nodes & VM2 `927k` nodes):**
  1. `AstNode` (`919k`) and `AST_CHILD` (`919k`) populate on VM2, **BUT `CFG_NEXT=0`, `DATA_DEP=0`, `TAINT_SOURCE_OF=0`, `TAINT_SINKS_INTO=0`, `UPGRADED_FROM=0`**!
  2. Cognitive bridge tables (`VerifiedBounty`, `SophiaEpisode`, `CogneeFeedbackNode`, `MovyFunctionNode`) are currently `0` in `ladybug_cpg_v27.lbug` — directly causing thin **`W2_VERSION_SKEW`** (`33–44`) and **`W9`** (`0–10`) Arrow rows!
  3. **Fix Path:** Feed `move-scanner` CFG/dataflow, `Skry` `TAKES_CAP`/`WRITES_SHARED`, `Revela` V1->V2 `UPGRADED_FROM`, and `movy analysis export-repo-info` (`scripts/ops/movy_repo_info_graph_adapter.py`) through `LadybugGraphEngine` with verified Writer->Reader->Effect receipts (`MigrationReceiptNode` checked on a fresh read-only connection).

## 3. Complete 8-Layer Cognitive Multi-Graph Ring (NEVER Ignore Any Layer!)
Every store MUST feed BACK into framework/controller decisions — passive write-only graphs are forbidden!

| Layer / Store | Physical File / Endpoint | Primary Writer Module | Primary Consumer & Feedback Effect | MCP / Verification Tool |
| :--- | :--- | :--- | :--- | :--- |
| **1. LadybugDB v0.24 L2 CPG** | `/srv/shadow/prod/data/memory/ladybug_cpg_v27.lbug` + `lbug_l2_w1_w10.arrow` | `edge_memory/ladybug_graph_engine.py`, `scripts/ops/shadow_graph_feedback_loop.py` | `rust_controller/src/kuzu_cache.rs` + `unified_math_prob_core.py` -> steers `W1..W11` targets into Movy/Prover/PARALLAX | `sui-shadow-audit-local` (`inspect_framework_logic_graph`) |
| **2. Sophia III Episodic Memory** | `data/memory/asi_arch_memory.db` (`sophia_episodes`, `verified_findings_v4`, `domain_patterns`, `calibration_pairs`, `multi_defect_combinations`) | `edge_memory/sophia_episodic_memory.py` | `rust_controller/src/mission_filter.rs` -> prunes repeated negative episodes (invalidated automatically on package `content_digest` upgrade!) | `sui-shadow-audit-local` (`sophia_memory_status`) |
| **3. Cognee ECL False-Positive Feedback** | `data/memory/cognee_feedback.json` + LAN-PC Docker `127.0.0.1:18011` | `edge_memory/cognee_ecl_feedback.py`, `edge_memory/cognee_ecl_pipeline.py` | `rust_controller/src/bandit_policy.rs` (`[-0.40, -0.15]` UCB1 penalty delta + harness repair rules; `decay=0.95`) | `sui-shadow-audit-local` (`cognee_feedback_update`) |
| **4. HelixDB 4096-Bit HDC Vector Graph** | `data/memory/helix_graph_vector.sqlite3` | `edge_memory/sync_unified_multi_graph.py` | `rust_controller/src/storage_router.rs` -> fast structural similarity & novelty scoring (`S_novel`) for unseen Move patterns | Direct read-only SQLite + `storage_router.rs` tests |
| **5. PUMA Symbolic Move Rules** | `edge_memory/move_rules.metta` (`74` lines Hyperon S-expressions) | `edge_memory/puma_symbolic_engine.py` | `rust_controller/src/invariant_synthesizer.rs` -> derives symbolic preconditions & `QF_BV256` invariants | `edge_memory/puma_symbolic_engine.py` |
| **6. Graphnosis 7-State Lifecycle** | `data/memory/graphnosis.gai` | `edge_memory/graphnosis_engine.py` | `EXTRACTED -> INFERRED -> TESTED -> CONFIRMED / CONTRADICTED / STALE`; `trigger_upgrade_cascade` invalidates stale proofs on V1->V2 upgrade | `edge_memory/graphnosis_engine.py` |
| **7. Neo4j L3 Dual-Graph** | LAN-PC Docker `bolt://127.0.0.1:17687` (Plane 1 ProtocolGraph vs Plane 2 ExecutionGraph) | `edge_memory/sync_unified_multi_graph.py` | `DualGraphCypher::self_sorting_auto_combo_cypher` (`rust_controller/src/dual_graph.rs`) -> cross-protocol PTB coupling partners & `DualGraphEdge` export for Leontief | **`neo4j-openclaw-ro` MCP** (`get-schema`, `read-cypher`, read-only DPAPI) |
| **8. Domain Corpus & Cloud Mirrors** | `data/knowledge/advanced_domain_catalog.json` (`94` DOM-*), `20` PropertySpecs, `16` CALIB pairs, `489` Combos, `796` Triplets, `data/corpus/function_defect_eval_space_373740.jsonl.gz` (`373.740` cells), `data/knowledge_stores/*` (`5` stores) + Elastic / Cosmos / Foundry IQ / Kusto | `scripts/indexing/index_shadow_to_adx.py`, `edge_memory/sync_unified_multi_graph.py` | Supplies structural priors (NEVER hard blind filters!) to 4D/10D MAP-Elites + Leontief demand vector `d` | **`shadow1-development-search` MCP** (Elastic/Foundry IQ/Cosmos), **`azure-mcp-ro` MCP** (`kusto`, `cosmos`, `search`), `sui-shadow-audit-local` (`query_defensive_knowledge`) |

## 4. Closed-Loop Math: Sparse-Leontief + Discounted-UCB1 + CAP34 Op1 Steering (`t -> t+1`)
1. **Primal & Adjoint Sparse-Leontief (`src/sui_audit_workflow/unified_math_prob_core.py`, Jetson FP64 `edge_memory/run_jetson_cuda_leontief_worker.py`):**
   - Solve $(I - \alpha A)x = d$ (primal sink contagion risk) and $(I - \alpha A^\top)y = c$ (adjoint leverage sensitivity) with spectral guard $\rho(\alpha A) < 1$ and FP64 residual checks (`< 1e-12`).
   - Fast rank-$k$ upgrade/shock sensitivity via Sherman–Morrison–Woodbury (fallback to full CSR solve when inner condition number exceeds $\kappa_{\max}$).
   - Multi-hop amplification paths without Neumann divergence via exact $h$-hop Max-Plus / Tropical Semiring (`(max, +)`).
2. **Discounted-UCB1 + 15% Exploration Reserve + Novelty (`S_novel`):**
   - `gamma = 0.95` (root scheduler / Cognee decay), `0.98` (controller reward discount — distinct parameter roles, never silently unify!).
   - Minimum `15%` exploration pulls reserved for unvisited cells in the `373.740`-cell defect space (`search_space_4d.rs`, `scheduler_mmode.rs`) to prevent mode-collapse on historical bugs.
   - **Strict Anti-Fabrication:** `reward_policy = zero` for `UNPROVEN` / `Timeout` / `Error` / `Unavailable` runs (`observed_delta = 0.0`).
3. **CAP34 Op1 Steering Law -> Next Framework Combination (`scripts/ops/shadow_graph_feedback_loop.py`):**
   - **High Adjoint Leverage (`y`)** -> route to **Formal-Triple / Privilege Arm** (`sui-prover` + `Triple-SMT` + `Skry` `TAKES_CAP`).
   - **High Primal Sink Risk (`x`)** -> route to **Oracle-PTB / Cross-Protocol Arm** (`Movy --include-functions --flash-wrapper` + `PARALLAX :9002/:9006` differential replay).
   - Publish generation-bound assignments into `ipc/shadow_ipc_bus.sqlite3` (`ipc_movy_control`) and verify readback via `reader_receipts` (`sequences_differ == true`).

## 5. Fast Verification Commands
```bash
# Run full non-destructive Arrow -> Ladybug -> Leontief/UCB -> SQLite feedback cycle test
python scripts/ops/shadow_graph_feedback_loop.py --help
# Check AST & wiring index for any graph/math caller (O(1), ~3.5 ms)
python scripts/indexing/build_worktree_ast_and_wiring_index.py --query ladybug --table call_edges --limit 10 --json
```
