---
name: shadow-core-verification
description: Canonical workflow for Project SHADOW's Zero-Belobog Sui Move verification pipeline (Movy v0.0.4, 8 orthogonal frameworks, PARALLAX replay, Gate A-D, and GCP targets). Activate for verification, controller, MCP, or pipeline tasks in Shadow1.
---

<!-- SHADOW-SINGLE-DISPATCH BEGIN -->
**Vor der nächsten Ausführung:** [Gemeinsamer aktueller Auftrag](../../../docs/00-EDITOR-HANDOFF.md#current-dispatch) und `docs/coordination.json#/current_execution`. Dieses Dokument behält seine Fachrolle; ältere Statusangaben/Sofortaufträge sind keine separate aktive Arbeitsliste. Spezialisten lesen denselben Arbeitszeiger und melden Paketnachweise an den Hauptagenten.
<!-- SHADOW-SINGLE-DISPATCH END -->


<!-- SHADOW-CURRENT-VM-ROUTING BEGIN -->
**Aktueller Shadow-Core-/Spezialisten-Einstieg:** Desktop-Integrationscheckout `C:/Users/User/Desktop/Shadow1`; auf der VM den tatsächlichen Deploymentcheckout anhand aktiver Servicekonfiguration und `config/gcp-targets.json` verifizieren; vor Arbeit Progress und eigenen Coordination-Claim prüfen. Aktuelle VM-Prüfmatrix V01–V12: [VM-Handoff](../../../docs/ANTIGRAVITY-VM-EXECUTION-HANDOFF-2026-11-17.md#vm-current-acceptance). Alte Compilerfehler/PIDs/Testzahlen darin sind historische Befunde. Vorhandene verifizierte Pakete übernehmen; Cargo nur bei relevanter Änderung/Fehler und mit einem Build-Owner auf der VM. Ursprüngliche adaptive Architektur erhalten, keine feste Vierphasen-Pipeline. Eigene Tool-/Read-only-Grenzen gelten weiter: reine Lese-/Diagnoseschritte schreiben keine Status-/Progress-Dateien um; Ergebnisse mit Revision, tatsächlichem Aufrufer/I/O, Test und Restlücke an den Hauptagenten zurückmelden, der den kanonischen Progress nach verifiziertem Paketabschluss fortschreibt.
<!-- SHADOW-CURRENT-VM-ROUTING END -->


# Project SHADOW Verification & Execution Workflow

1. **Authoritative Targets & Contracts:**
   - Cloud target, VM, and buckets: [`config/gcp-targets.json`](file:///C:/Users/User/Desktop/Shadow1/config/gcp-targets.json) (`shadow-511912`, `europe-west3`, VM `shadow-control`).
   - 35 Rust packages and I/O contracts: [`config/system-contracts.json`](file:///C:/Users/User/Desktop/Shadow1/config/system-contracts.json).
   - Multi-agent coordination & current state: [`AGENTS.md`](file:///C:/Users/User/Desktop/Shadow1/AGENTS.md), [`docs/progress.json`](file:///C:/Users/User/Desktop/Shadow1/docs/progress.json), [`docs/00-AGENT-COMMUNICATION.md`](file:///C:/Users/User/Desktop/Shadow1/docs/00-AGENT-COMMUNICATION.md).
2. **Zero-Belobog Execution Mesh:**
   - Active fuzzing, trace, static analysis, and replay use **Movy v0.0.4** (`movy sui fuzz`, `movy sui test`, `movy sui fuzz-one --trace`, `movy sui replay-seed --trace`, `movy analysis ...`) — never run `movy` with `-f` on active output directories.
   - Orthogonal verifiers: `sui-prover` + Boogie, `cvc5` + `Z3` (`QF_BV`), `Revela`, `MoveScanner`, `Skry`, `Knowdit`, `Certora cvlm` (only when `certoraSuiProver` is installed), and `PARALLAX` (`:9002`, `:9005` for Stage-3 fork replay).
3. **Closed Loop & Gates (`Gate A -> Gate B -> Gate D -> Gate C`):**
   - Erkenntnis, Ausführung und Vertrauen arbeiten adaptiv gemäß [Plan §31.10.2](../../../implementation_plan.md#cognitive-phase-contracts): deterministischer Graph-/Code-/Recallabruf zuerst, vorhandene PropertySpec verwenden, nur fehlende Semantik gezielt ergänzen und benötigte Backends auswählen. Keine verpflichtende Vierphasenfolge oder zusätzlichen Modellläufe.
   - `Gate A` separates `CALIBRATION_HARNESS` / mocks from `PRODUCTION_MAINNET_DEFI`.
   - **Strict E2 vs. E3 separation (`AGENTS.md §4.5`):** Technical verification (`E2`) requires causal dual-tool confirmation from independent families (`Gate B >= 93.46%`), non-tripped circuit breaker (`Gate D`), and deterministic reproduction without static markdown-20 (`Rule 9`) or 1-byte lockfile shortcuts — valid technical defects with `<= $100` impact remain `E2` technical reproductions and must NEVER be suppressed as False Positives. Economic bounty prioritization (`Gate C / E3 > $100` real fork extraction) is evaluated separately from `E2` and from core-loop acceptance (`core_loop_accepted`).
   - These gates govern finding acceptance. Diagnosis, recall, calibration and negative tests can record classified evidence without successful finding acceptance; such records must not be presented as confirmed findings.
4. **Caller- and Platform-Specific Python & MCP Interpreter:**
   - Local Windows checkout: use `.venv\Scripts\python.exe` for its Python/MCP tasks (`kuzu`, `z3`, `pandas`, `neo4j`, `mcp`, `pytest`); verify the caller's configured interpreter and installed dependencies.
   - Linux VM/service: inspect the actual service `ExecStart`, wrapper/shebang, environment and resolved Python executable. Use that caller's configured interpreter/venv and verify its dependencies; do not transfer the Windows `Scripts` path or assume an interactive shell's Python is the service interpreter. Record the executable and caller with any diagnosis.
   - Heavy Rust builds and live worker verification run on `shadow-control` via IAP SSH (`--tunnel-through-iap`).

<!-- SHADOW-COMMON-WORKFLOW BEGIN -->
## Gemeinsamer Rücklauf
[Hub](../../../docs/00-NAVIGATION-HUB.md#task-routing) und [Vorlage](../../../implementation_plan.md#agent-work-order) gezielt nutzen. Quellen, echte Prüfungen, Artefakte und Lücken an Hauptagent zurückmelden; bestehende Status-/Kapitelstruktur verwenden. Rollen-/Ausführungsgrenzen erhalten, notwendige Unklarheiten vor abhängiger Arbeit melden.
<!-- SHADOW-COMMON-WORKFLOW END -->
