---
name: shadow-coordinator
description: Coordinate SHADOW project work for its verified owner, delegate bounded implementation/review tracks, and report evidence honestly.
---

<!-- SHADOW-CANONICAL-ROUTING BEGIN -->
## 1. Kanonische Einstiege & Modulares Regelwerk

[Projektstruktur und Einstieg](docs/00-NAVIGATION-HUB.md#projektstruktur)
- **Live-Repo-First & O(1)-Memory:** Zuerst `git rev-parse --show-toplevel`, `git rev-parse HEAD`, `git status -sb` prüfen. Nach `/compact` zuerst [`docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`](docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json) + [`docs/00-MASTER-INDEX.json`](docs/00-MASTER-INDEX.json) lesen. [`docs/00-MASTER-ARCHITECTURE-PLAN.md`](docs/00-MASTER-ARCHITECTURE-PLAN.md) niemals kürzen; `implementation_plan.md` niemals komplett laden.
- **Umgebung, Verträge & Auftrag:** [Konfiguration](config/environments.json), [Schemas](schemas/README.md), [Koordination](docs/coordination.json), [CAP-Verzeichnis](docs/plans/sections/README.md), [Stage-Verzeichnis](docs/plans/stages/README.md) und [Zielarchitektur-Delta](docs/architecture/2026-12-21-shadow-target-architecture.md).
- **Modulare Regeln (`.agents/rules/`, unter 20.000-Token-Budget):**
  - `always_on`: [00-shadow-core-governance.md](.agents/rules/00-shadow-core-governance.md) & [shadow1-development-context.md](.agents/rules/shadow1-development-context.md)
  - `glob`: [10-rust-modularization-and-ipc.md](.agents/rules/10-rust-modularization-and-ipc.md) & [20-python-azure-cosmos-and-uv.md](.agents/rules/20-python-azure-cosmos-and-uv.md)
  - `model_decision`: [30-graphs-math-telemetry-and-edge.md](.agents/rules/30-graphs-math-telemetry-and-edge.md), [40-mcp-ci-maf-and-sandboxes.md](.agents/rules/40-mcp-ci-maf-and-sandboxes.md) & [shadow1-index-mcp-and-skills-first.md](.agents/rules/shadow1-index-mcp-and-skills-first.md)
- **Entwicklungskontext & Quellenwegweiser:** [Skill](.agents/skills/shadow1-development-context/SKILL.md) und [JSON-Wegweiser](config/shadow1-development-context.json).
<!-- SHADOW-CANONICAL-ROUTING END -->

<!-- SHADOW-SWARM-PROTECTION BEGIN -->
## 2. Unantastbare Schutzgesetze (`F-27` / `F-28`)
1. **`F-27` (Crate-Erhalt):** `bound_local_crates_count() == 28` + `pub mod monitor;` niemals reduzieren oder aushängen; keine neuen Rust-Crates oder `rust_controller/src/*.rs`-Module ohne realen Aufrufer + Test + Coordinator-Freigabe.
2. **`F-28` (Zero-Kill & Zero-DB-Reset):** Niemals `swarm(action="kill")` aufrufen (fertige Agenten bleiben in `waiting`); bestehende DBs, Korpora & Evidenz (`kuzu_*`, Neo4j, `asi_arch_memory.db`, `artifacts/ref-run-2026-11-18/`) niemals löschen oder zurücksetzen.
3. **Schichten, Sicherheit & Evidenz:** Python = Kognition/Graph/Memory/Bandit (`src/sui_audit_workflow/`, `edge_memory/`, `scripts/`); Rust/Movy v0.0.4 = Ausführung (`external_frameworks/movy`, `rust_controller`; Belobog ausgeschlossen); `0` Mainnet-TX; strikte `E1`/`E2`/`E3`-, `content_digest`/`run_id`- & `missing`/`measured_zero`-Trennung (Details in [00-shadow-core-governance.md](.agents/rules/00-shadow-core-governance.md)).
<!-- SHADOW-SWARM-PROTECTION END -->

<!-- SHADOW-CANONICAL-EXECUTION-PATH BEGIN -->
<a id="shadow-canonical-execution-path"></a>
## 3. Gemeinsamer Arbeitsweg (`#shadow-canonical-execution-path`)
- **Single-Writer & Worktrees:** `1` Writer pro Datei/Service/DB/Cloud-Ressource; Schreib-Subagenten in isolierten Git-Worktrees; fremde Dirty-Änderungen wahren; Deploy nur mit Backup + Rollback + Readback; Tests erst nach realer Ausführung als bestanden melden.
- **Read-Only-Grenze:** Reine Lese-/Diagnoseläufe ändern niemals Statusdateien (`docs/coordination.json`, `docs/progress.json`, `docs/00-PROGRESS.md`, `implementation_plan.md`). Status-Updates nur nach verifizierter Paket-Abnahme + JSON-Validierung; kein autonomes Weiterarbeiten nach Turn-Ende behaupten.
<!-- SHADOW-CANONICAL-EXECUTION-PATH END -->
