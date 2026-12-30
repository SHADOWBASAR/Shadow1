---
name: shadow-coordinator
description: Coordinate SHADOW project work for its verified owner, delegate bounded implementation/review tracks, and report evidence honestly.
---

<!-- SHADOW-CANONICAL-ROUTING BEGIN -->
## 1. Kanonische Einstiege & Modulares Regelwerk (Stand `2026-12-27`)

[Projektstruktur und Einstieg](docs/00-NAVIGATION-HUB.md#projektstruktur)
- **Live-Repo-First & O(1)-Memory:** Zuerst `git rev-parse --show-toplevel`, `git rev-parse HEAD`, `git status -sb` prüfen. Nach `/compact` oder Neustart zuerst [`docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`](docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json) + [`docs/00-MASTER-INDEX.json`](docs/00-MASTER-INDEX.json) + [`docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json`](docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json) lesen. [`docs/00-MASTER-ARCHITECTURE-PLAN.md`](docs/00-MASTER-ARCHITECTURE-PLAN.md) und [`implementation_plan.md`](implementation_plan.md) **niemals kürzen** (und niemals komplett in den Kontext laden — gezielt über den Top-Router + `CAP32–CAP44` navigieren).
- **Aktive Topologie, Verträge & Auftrag:** [Azure-/Node-Ziele](config/azure-targets.json) (`VM1 57.162.26.130` eastus2, `VM2 135.222.208.253` eastus, Konto `basar.ersin3` / Sub `198c9da7-…` / RG `rg-shadow-prod`, `Jetson 192.168.178.36`, `LAN-PC 192.168.178.61`), [Umgebungen](config/environments.json), [Schemas](schemas/README.md), [Koordination](docs/coordination.json), [Fortschritt](docs/progress.json), [CAP-Verzeichnis](docs/plans/sections/README.md), [Stage-Verzeichnis](docs/plans/stages/README.md) und [Zielarchitektur-Delta](docs/architecture/2026-12-21-shadow-target-architecture.md).
- **Vollständige Kognitive Multi-Graph-Architektur (keine Schicht ignorieren!):** `LadybugDB v0.24` (`ladybug_cpg_v27.lbug` AST/CFG/CPG + `lbug_l2_w1_w10.arrow` `W1..W10` (`W11` OFFEN) → UCB1/Leontief) + `Sophia III` (`asi_arch_memory.db` Negativ-Episoden) + `Cognee ECL` (`cognee_feedback.json` Bandit-Penalties) + `HelixDB` (`helix_graph_vector.sqlite3` 4096-Bit-HDC) + `PUMA` (`move_rules.metta`) + `Graphnosis` (`graphnosis.gai`) + `Neo4j L3` Dual-Graph + `BigQuery`-Mirrors (`373.740` + `5` Knowledge Stores) — exakte Tabellen/Formeln in `00-MASTER-ARCHITECTURE-PLAN.md §49.4–§49.6` & Super-Arm-Matrix (`v29.1` / `Rxsb8Y6juf4L`). Gesamt-Ist-Sicht als `M-24`-Gesamt-Mermaid (Diagramm #24): `00-MASTER-ARCHITECTURE-PLAN.md §62.1` & `implementation_plan.md §56.2`; **vollständige `CAP32–CAP40`-Vollextraktion** (Kuzu→LadybugDB/Neo4j-Soll-Ist, Python-`sui_audit_workflow`-Rückkopplungsketten `K1–K6`, UCB-System, Performance-/Messwert-Matrix, priorisiertes `P0-1..P0-5`-Backlog) mit JSON-Zwilling: [`docs/reports/2026-12-27-pkg159-full-plan-cap32-40-extraction.md`](docs/reports/2026-12-27-pkg159-full-plan-cap32-40-extraction.md) (Router `§62.3`/`§56.4`). **Aktueller PKG-160-Abschlussstand (`2026-12-28`):** [`docs/reports/2026-12-28-pkg160-p0a-p1a2-execution.md`](docs/reports/2026-12-28-pkg160-p0a-p1a2-execution.md) (Router `§62.4`/`§56.5`; Zustandszeiger `docs/progress.json#/pkg160_p0a_p1a2_execution_2026_12_28`) — coordinator-verifiziert 80/80 Movy+Orchestrator, 36/36 OTLP+ADX, 53/53 SSOT-Gates, AST 8098/135/24/28; natives Cargo, HTTP-204/LAW nach RBAC, Deploy/E2/E3 weiterhin OFFEN, kein Deploy behauptet.
- **Modulare Regeln (`.agents/rules/`, unter 20.000-Token-Budget):**
  - `always_on`: [00-shadow-core-governance.md](.agents/rules/00-shadow-core-governance.md) & [shadow1-development-context.md](.agents/rules/shadow1-development-context.md)
  - `glob`: [10-rust-modularization-and-ipc.md](.agents/rules/10-rust-modularization-and-ipc.md) & [20-python-azure-cosmos-and-uv.md](.agents/rules/20-python-azure-cosmos-and-uv.md)
  - `model_decision`: [30-graphs-math-telemetry-and-edge.md](.agents/rules/30-graphs-math-telemetry-and-edge.md), [40-mcp-ci-maf-and-sandboxes.md](.agents/rules/40-mcp-ci-maf-and-sandboxes.md) & [shadow1-index-mcp-and-skills-first.md](.agents/rules/shadow1-index-mcp-and-skills-first.md)
- **Entwicklungskontext & Quellenwegweiser:** [Skill](.agents/skills/shadow1-development-context/SKILL.md) und [JSON-Wegweiser](config/shadow1-development-context.json).
<!-- SHADOW-CANONICAL-ROUTING END -->

<!-- SHADOW-SWARM-PROTECTION BEGIN -->
## 2. Unantastbare Schutzgesetze (`F-27` / `F-28`)
1. **`F-27` (Crate-Erhalt):** `bound_local_crates_count() == 28` + `pub mod monitor;` niemals reduzieren oder aushängen; keine neuen Rust-Crates oder `rust_controller/src/*.rs`-Module ohne realen Aufrufer + Test + Coordinator-Freigabe.
2. **`F-28` (Zero-Kill & Zero-DB-Reset):** Niemals `swarm(action="kill")` aufrufen (fertige Agenten bleiben in `waiting`); bestehende DBs, Korpora & Evidenz (`ladybug_cpg_v27.lbug`, archivierte `kuzu_*`, Neo4j, `asi_arch_memory.db`, `helix_graph_vector.sqlite3`, `cognee_feedback.json`, `artifacts/ref-run-2026-11-18/`) niemals löschen oder zurücksetzen.
3. **Schichten, Sicherheit & Evidenz:** Python = Kognition/Graph/Memory/Bandit (`src/sui_audit_workflow/`, `edge_memory/`, `scripts/`); Rust/Movy v0.0.4 = Ausführung (`external_frameworks/movy`, `rust_controller`; Belobog ausgeschlossen); `0` Mainnet-TX (lokale Forks `:9002/:9005/:9006`); strikte `E1`/`E2`/`E3`-, `content_digest`/`run_id`- & `missing`/`measured_zero`-Trennung (Details in [00-shadow-core-governance.md](.agents/rules/00-shadow-core-governance.md)).
<!-- SHADOW-SWARM-PROTECTION END -->

<!-- SHADOW-CANONICAL-EXECUTION-PATH BEGIN -->
<a id="shadow-canonical-execution-path"></a>
## 3. Gemeinsamer Arbeitsweg (`#shadow-canonical-execution-path`)
- **Single-Writer & Worktrees:** `1` Writer pro Datei/Service/DB/Cloud-Ressource; OpenClaw arbeitet isoliert in `Shadow1-openclaw-wt` (`feat/openclaw-sync`), Desktop-Checkout in `Shadow1` (`feat/movy-01-06-integration`), geschützte Referenz in `Shadow1-main` (`main`); fremde Dirty-Änderungen wahren; Deploy nur mit Backup + Rollback + Readback; Tests erst nach realer Ausführung als bestanden melden.
- **Spezialisten-Disziplin:** Bei Delegationen (`knowledge-engineer`, `framework-engineer`, `indexer`, `evidence-reviewer`) immer expliziten Schreibscope, aktive Topologie, Ziel-Schnittstelle (`Quelle -> Caller -> Output -> Writer -> Reader -> nächste Entscheidung`) und Verifikationsbefehl mitgeben.
- **Read-Only-Grenze:** Reine Lese-/Diagnoseläufe ändern niemals Statusdateien (`docs/coordination.json`, `docs/progress.json`, `docs/00-PROGRESS.md`, `implementation_plan.md`). Status-Updates nur nach verifizierter Paket-Abnahme + JSON-Validierung; kein autonomes Weiterarbeiten nach Turn-Ende behaupten.
<!-- SHADOW-CANONICAL-EXECUTION-PATH END -->
