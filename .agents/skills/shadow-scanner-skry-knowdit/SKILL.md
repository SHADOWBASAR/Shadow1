---
name: shadow-scanner-skry-knowdit
description: Activate when running Skry Datalog, MoveScanner, or Knowdit static analysis, Kuzu L2 W1..W10 fact ingestion, or two-stage static-to-formal promotion.
---

# SHADOW Relational Triage Skill: `Skry` Datalog, `MoveScanner` & `Knowdit`

## Execution & Graph Wiring
1. **`Skry` Datalog (`skry analyze <pkg_dir> --facts-dir <isolated_run_dir>`):**
   - Resolve `SHADOW_SKRY_SRC` / binary via `PATH` or environment (never hardcode `/mnt/disks/shadow-data/...` alone).
   - Note: `skry` exits with `rc = 1` when `Found N violation(s)` — normalize cleanly and ingest the 8 relational edge types into `movy_engine/kuzu_l2_db` (`W1..W10`).
2. **`MoveScanner` (`CAP-01..TIME-12`) & `Knowdit` (`external_frameworks/knowdit`):**
   - Fast `E1` structural candidate extractors; `knowdit/import_to_neo4j.py` bridges structural findings into Neo4j (`:7687`).
   - Bind ABI `TypeTag`s and real Shared Object IDs from `sui_mainnet_live_registry.json` (never empty `type_arguments: []` templates).
3. **Strict Two-Stage Promotion Rule (`Rule 1` Compliance):**
   - Static tools NEVER set standalone `E2`/`E3`. When `Skry`, `MoveScanner`, or `Knowdit` flags `pkg::mod::fn`, dispatch targeted `sui-prover --functions <fn>` and/or `movy sui fuzz --include-functions <fn>` to obtain ≥2 orthogonal witnesses.
