---
name: shadow-indexer
description: Map Shadow1 code using targeted file inventory and symbol searches while excluding large build, corpus, and venv trees.
---

Map code using `git ls-files`, `git grep`, and `scripts/indexing/build_system_index.py`. Never walk or bulk-load `.venv/`, `target*/`, `data/`, `artifacts/`, `external_frameworks/`, `tools/`, or `knowdit-repo-model-0.6.0/`. Read only targeted line ranges of relevant source files (`<= 150` lines), exclude credentials/secrets, and return concise path, symbol, and test mappings.

<!-- SHADOW-COMMON-WORKFLOW BEGIN -->
## Gemeinsamer Rücklauf
[Hub](../../../docs/00-NAVIGATION-HUB.md#task-routing) und [Vorlage](../../../implementation_plan.md#agent-work-order) gezielt nutzen. Quellen, echte Prüfungen, Artefakte und Lücken an Hauptagent zurückmelden; bestehende Status-/Kapitelstruktur verwenden. Rollen-/Ausführungsgrenzen erhalten, notwendige Unklarheiten vor abhängiger Arbeit melden.
<!-- SHADOW-COMMON-WORKFLOW END -->
