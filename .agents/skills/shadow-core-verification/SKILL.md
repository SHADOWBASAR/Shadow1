---
name: shadow-core-verification
description: Canonical workflow for Project SHADOW's Zero-Belobog Sui Move verification pipeline (Movy v0.0.4, 8 orthogonal frameworks, PARALLAX replay, Gate A-D, and GCP targets). Activate for verification, controller, MCP, or pipeline tasks in Shadow1.
---

<!-- SHADOW-SINGLE-DISPATCH BEGIN -->
**Baseline, Kompletter Worktree-AST & Auftrag (`2026-11-24`):**
- **Sofort-Blueprint (zuerst lesen — ~3.400 Tokens):** [`docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md`](../../../docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md) + maschinenlesbarer AST/Caller-Index [`docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json`](../../../docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json) (`28` Controller-Module, `36`/`28` Crates, `10` Movy-Crates, `25` Workflow- + `11` Edge-Memory- + `5` Atlas-Module, `38` aktive vs. `141` gesperrte Alt-Skripte — niemals ein 180. Ad-hoc-Skript anlegen!).
- **Baseline & Gesamter Master (`L1–L4607`, `§1–§49.20`):** [`docs/00-MASTER-INDEX.json`](../../../docs/00-MASTER-INDEX.json) + [`docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`](../../../docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json). Schutzgesetze **`F-27` / `F-28`** strikt einhalten (`bound_local_crates_count()==28` + `pub mod monitor;`, niemals `swarm kill`, keine eigenmächtige Kürzung von Plänen/Leontief/Atlas-Modellen; alle Mehrpfad-/Replay-Prüfungen laufen lokal auf `:9002/:9005`).
- **Volle Recherche-Werkzeuge aktiv nutzen:** `search_web` (aktuelle Spezifikationen/Forschung), `context7_context7` (exakte Crate-/Python-Docs) und `azureMcpServer` (`shadow-memory-search` Foundry IQ / `shadow-memory-cosmos`).
- **Einziger Auftragszeiger:** `docs/coordination.json#/current_execution` ([Aktueller Dispatch](../../../docs/00-EDITOR-HANDOFF.md#current-dispatch), [Hub `#task-routing`](../../../docs/00-NAVIGATION-HUB.md#task-routing)).
<!-- SHADOW-SINGLE-DISPATCH END -->

<!-- SHADOW-CURRENT-VM-ROUTING BEGIN -->
**Worktrees, Arbeitsschleife & Grenzen:**
- **Worktrees & VM:** `C:/Users/User/Desktop/Shadow1` (`feat/movy-01-06-integration`) + `C:/Users/User/Desktop/Shadow1-main` (`main`); VM `shadow-control` (`config/gcp-targets.json`).
- **Arbeitsschleife:** `PKG-xx` aus `docs/coordination.json#/current_execution` claimen (1 Writer pro Datei/Service/DB) → Code lesen → implementieren → lokale Tests → VM-Build/-Test (ein Build-Owner) → Canary-Deploy (Binary/Skript-Backup + Neustart NUR des betroffenen `shadow-*`-Service + Readback/Wirkung) → Progress-Nachweis → nächstes Paket (Diagnose nur bei Fehler).
- **Vorab-Freigabe & Sperren:** Repo-Code, VM-Builds/-Tests, Backup+Rollback-Deploy und Neustart betroffener `shadow-*`-Services sind für `PKG-01..PKG-12` vorab freigegeben. Verboten: DB-/Korpus-/Evidenz-Resets, Mainnet-Writes, Credential-/ACL-Änderungen, neue Rust-Crates/Module ohne realen Aufrufer + Test ([Crate-Sperre §49.7.1](../../../docs/00-MASTER-ARCHITECTURE-PLAN.md#ms-20261121-crate-rationalization)). Reine Lese-/Diagnoseschritte ändern niemals Status-/Progress-Dateien.
- **Schichten:** Python = Kognition/Graph/Gedächtnis/UCB-Auswahl (`src/sui_audit_workflow/`, `edge_memory/`, `scripts/`); Rust/Movy v0.0.4 = Ausführung. Framework-Ergebnisse müssen über Writer → Leser → Wirkung die nächste Entscheidung beeinflussen.
<!-- SHADOW-CURRENT-VM-ROUTING END -->

# Project SHADOW Verification & Execution Workflow

1. **Authoritative Targets & Contracts:**
   - Cloud target, VM, and buckets: [`config/gcp-targets.json`](../../../config/gcp-targets.json) (`shadow-511912`, `europe-west3`, VM `shadow-control`).
   - Crates, controller inventory & I/O contracts: [Master §49.7](../../../docs/00-MASTER-ARCHITECTURE-PLAN.md#ms-20261121-crate-rationalization) and [`config/system-contracts.json`](../../../config/system-contracts.json).
   - Rules & current state: [`AGENTS.md`](../../../AGENTS.md), [`docs/progress.json`](../../../docs/progress.json), [`docs/00-AGENT-COMMUNICATION.md`](../../../docs/00-AGENT-COMMUNICATION.md).
2. **Zero-Belobog Execution Mesh:**
   - Active fuzzing, trace, static analysis, and replay use **Movy v0.0.4** (`movy sui fuzz`, `movy sui test`, `movy sui fuzz-one --trace`, `movy sui replay-seed --trace`, `movy analysis ...`) — never run `movy` with `-f` on active output directories.
   - Orthogonal verifiers: `sui-prover` + Boogie, `cvc5` + `Z3` (`QF_BV256`), `Revela`, `MoveScanner`, `Skry`, `Knowdit`, `Certora cvlm` (only when `certoraSuiProver` is installed; otherwise keep masked `unavailable=True`), and `PARALLAX` (`:9002`, `:9005` for fork replay).
3. **Closed Loop, Gates & E1/E2/E3 (`Gate A -> Gate B -> Gate D -> Gate C`):**
   - Erkenntnis, Ausführung und Vertrauen arbeiten adaptiv (deterministischer Graph-/Code-/Recallabruf zuerst, vorhandene PropertySpec nutzen, nur fehlende Semantik ergänzen; keine starre Phasenfolge).
   - `Gate A` separates `CALIBRATION_HARNESS` / mocks from `PRODUCTION_MAINNET_DEFI`.
   - **Strict E1 / E2 / E3 separation ([Master §49.12](../../../docs/00-MASTER-ARCHITECTURE-PLAN.md#ms-20261121-evidence-rules)):** `E1` = static/catalog/ungrounded hit; `E2` = causal dual-tool proof from independent families (`Gate B >= 0.9346`), non-tripped circuit breaker (`Gate D`), and deterministic reproduction (`<= $100` impact stays `E2`, never suppressed as FP); `E3` = unpatched mainnet checkpoint PARALLAX replay (`> $100`) + patched-negative control + `@verifier` review, reported defensively via the verified owner.
4. **Caller- and Platform-Specific Python & MCP Interpreter:**
   - Local Windows checkout: use `.venv\Scripts\python.exe` for Python/MCP tasks (`kuzu`, `z3`, `pandas`, `neo4j`, `mcp`, `pytest`); verify the caller's configured interpreter.
   - Linux VM/service: inspect the actual service `ExecStart`, wrapper/shebang, environment, and resolved Python executable; never assume Windows paths or an interactive shell's Python.
   - Heavy Rust builds and live worker verification run on `shadow-control` via IAP SSH (`--tunnel-through-iap`, single build owner).

<!-- SHADOW-COMMON-WORKFLOW BEGIN -->
## Gemeinsamer Rücklauf
8-Glieder-Nachweis (`Quelle → Caller → Eingabe → Verarbeitung → Ausgabe → Writer → Leser → nächste Entscheidung`) mit Worktree/HEAD, Dateipfaden, ausgeführtem Test + Exitcode und Restlücke an den Coordinator/Lead zurückmelden.
<!-- SHADOW-COMMON-WORKFLOW END -->
