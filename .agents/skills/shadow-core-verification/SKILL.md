---
name: shadow-core-verification
description: Canonical workflow for Project SHADOW's Zero-Belobog Sui Move verification pipeline (Movy v0.0.4, 8 orthogonal frameworks, PARALLAX replay, Gate A-D, and GCP targets). Activate for verification, controller, MCP, or pipeline tasks in Shadow1.
---

# Project SHADOW Verification & Execution Workflow

1. **Authoritative Targets & Contracts:**
   - Cloud target, VM, and buckets: [`config/gcp-targets.json`](file:///C:/Users/User/Desktop/Shadow1/config/gcp-targets.json) (`shadow-511912`, `europe-west3`, VM `shadow-control`).
   - 35 Rust packages and I/O contracts: [`config/system-contracts.json`](file:///C:/Users/User/Desktop/Shadow1/config/system-contracts.json).
   - Multi-agent coordination & current state: [`AGENTS.md`](file:///C:/Users/User/Desktop/Shadow1/AGENTS.md), [`docs/progress.json`](file:///C:/Users/User/Desktop/Shadow1/docs/progress.json), [`docs/00-AGENT-COMMUNICATION.md`](file:///C:/Users/User/Desktop/Shadow1/docs/00-AGENT-COMMUNICATION.md).
2. **Zero-Belobog Execution Mesh:**
   - Active fuzzing, trace, static analysis, and replay use **Movy v0.0.4** (`movy sui fuzz`, `movy sui test`, `movy sui fuzz-one --trace`, `movy sui replay-seed --trace`, `movy analysis ...`) — never run `movy` with `-f` on active output directories.
   - Orthogonal verifiers: `sui-prover` + Boogie, `cvc5` + `Z3` (`QF_BV`), `Revela`, `MoveScanner`, `Skry`, `Knowdit`, `Certora cvlm` (only when `certoraSuiProver` is installed), and `PARALLAX` (`:9002`, `:9005` for Stage-3 fork replay).
3. **Closed Loop & Gates (`Gate A -> Gate B -> Gate D -> Gate C`):**
   - `Gate A` separates `CALIBRATION_HARNESS` / mocks from `PRODUCTION_MAINNET_DEFI`.
   - Every confirmed finding requires causal dual-tool confirmation from independent families (`Gate B >= 93.46%`), non-tripped circuit breaker (`Gate D`), and real fork extraction (`Gate C > $100`) without static markdown-20 (`Rule 9`) or 1-byte lockfile shortcuts.
4. **Local Python & MCP Interpreter:**
   - Always use `.venv\Scripts\python.exe` (`kuzu`, `z3`, `pandas`, `neo4j`, `mcp`, `pytest`).
   - Heavy Rust builds and live worker verification run on `shadow-control` via IAP SSH (`--tunnel-through-iap`).

<!-- SHADOW-COMMON-WORKFLOW BEGIN -->
## Gemeinsamer Rücklauf
[Hub](../../../docs/00-NAVIGATION-HUB.md#task-routing) und [Vorlage](../../../implementation_plan.md#agent-work-order) gezielt nutzen. Quellen, echte Prüfungen, Artefakte und Lücken an Hauptagent zurückmelden; bestehende Status-/Kapitelstruktur verwenden. Rollen-/Ausführungsgrenzen erhalten, notwendige Unklarheiten vor abhängiger Arbeit melden.
<!-- SHADOW-COMMON-WORKFLOW END -->
