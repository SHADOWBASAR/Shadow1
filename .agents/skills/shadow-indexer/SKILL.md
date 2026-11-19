---
name: shadow-indexer
description: Map Shadow1 code using targeted file inventory and symbol searches while excluding large build, corpus, and venv trees.
---

<!-- SHADOW-SINGLE-DISPATCH BEGIN -->
**Vor der nächsten Ausführung:** [Gemeinsamer aktueller Auftrag](../../../docs/00-EDITOR-HANDOFF.md#current-dispatch) und `docs/coordination.json#/current_execution`. Dieses Dokument behält seine Fachrolle; ältere Statusangaben/Sofortaufträge sind keine separate aktive Arbeitsliste. Spezialisten lesen denselben Arbeitszeiger und melden Paketnachweise an den Hauptagenten.
<!-- SHADOW-SINGLE-DISPATCH END -->


<!-- SHADOW-CURRENT-VM-ROUTING BEGIN -->
**Aktueller Shadow-Core-/Spezialisten-Einstieg:** Desktop-Integrationscheckout `C:/Users/User/Desktop/Shadow1`; auf der VM den tatsächlichen Deploymentcheckout anhand aktiver Servicekonfiguration und `config/gcp-targets.json` verifizieren; vor Arbeit Progress und eigenen Coordination-Claim prüfen. Aktuelle VM-Prüfmatrix V01–V12: [VM-Handoff](../../../docs/ANTIGRAVITY-VM-EXECUTION-HANDOFF-2026-11-17.md#vm-current-acceptance). Alte Compilerfehler/PIDs/Testzahlen darin sind historische Befunde. Vorhandene verifizierte Pakete übernehmen; Cargo nur bei relevanter Änderung/Fehler und mit einem Build-Owner auf der VM. Ursprüngliche adaptive Architektur erhalten, keine feste Vierphasen-Pipeline. Eigene Tool-/Read-only-Grenzen gelten weiter: reine Lese-/Indexierschritte schreiben keine Status-/Progress-Dateien um; Ergebnisse mit Revision, tatsächlichem Aufrufer/I/O, Test und Restlücke an den Hauptagenten zurückmelden.
<!-- SHADOW-CURRENT-VM-ROUTING END -->


Map code using `git ls-files`, `git grep`, and `scripts/indexing/build_system_index.py`. Never walk or bulk-load `.venv/`, `target*/`, `data/`, `artifacts/`, `external_frameworks/`, `tools/`, or `knowdit-repo-model-0.6.0/`. Read only targeted line ranges of relevant source files (`<= 150` lines), exclude credentials/secrets, and return concise path, symbol, and test mappings.

<!-- SHADOW-COMMON-WORKFLOW BEGIN -->
## Gemeinsamer Rücklauf
[Hub](../../../docs/00-NAVIGATION-HUB.md#task-routing) und [Vorlage](../../../implementation_plan.md#agent-work-order) gezielt nutzen. Quellen, echte Prüfungen, Artefakte und Lücken an Hauptagent zurückmelden; bestehende Status-/Kapitelstruktur verwenden. Rollen-/Ausführungsgrenzen erhalten, notwendige Unklarheiten vor abhängiger Arbeit melden.
<!-- SHADOW-COMMON-WORKFLOW END -->
