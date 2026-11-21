---
name: shadow-indexer
description: Map Shadow1 code using targeted file inventory and symbol searches while excluding large build, corpus, and venv trees.
---

<!-- SHADOW-SINGLE-DISPATCH BEGIN -->
**Baseline & Auftrag (`EXECUTION-FIRST-20261121`):**
- **Baseline:** [Master §49](../../../docs/00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121) (verifiziert 21.11.2026; keine erneuten Gesamt-Audits — nur gezielt nach Lücken für das aktuelle `PKG-xx` suchen).
- **Einziger Auftragszeiger:** `docs/coordination.json#/current_execution` ([Aktueller Dispatch](../../../docs/00-EDITOR-HANDOFF.md#current-dispatch), [Hub `#task-routing`](../../../docs/00-NAVIGATION-HUB.md#task-routing)).
<!-- SHADOW-SINGLE-DISPATCH END -->

<!-- SHADOW-CURRENT-VM-ROUTING BEGIN -->
**Worktrees & Read-Only-Grenze:**
- **Worktrees:** `C:/Users/User/Desktop/Shadow1` (`feat/movy-01-06-integration`) und `C:/Users/User/Desktop/Shadow1-main` (`main`).
- **Strikte Indexer-Grenze:** Read-Only — niemals Repo-Code, Configs oder Status-/Progress-Dateien (`docs/progress.json`, `docs/coordination.json`, `docs/00-PROGRESS.md`) schreiben; keine DB-/VM-Mutationen.
<!-- SHADOW-CURRENT-VM-ROUTING END -->

Map code using `git ls-files`, `git grep`, and `scripts/indexing/build_system_index.py`. Never walk or bulk-load `.venv/`, `target*/`, `data/`, `artifacts/`, `external_frameworks/`, `tools/`, or `knowdit-repo-model-0.6.0/`. Read only targeted line ranges of relevant source files (`<= 150` lines), exclude credentials/secrets, and return concise path, symbol, caller-to-reader, and test mappings.

<!-- SHADOW-COMMON-WORKFLOW BEGIN -->
## Gemeinsamer Rücklauf
Kompakte Pfad-/Symbol-/Caller-Zuordnung (mit Worktree/HEAD und Zeilenbereichen) für das angefragte `PKG-xx` an den Coordinator/Auftraggeber zurückmelden.
<!-- SHADOW-COMMON-WORKFLOW END -->
