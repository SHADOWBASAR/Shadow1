---
name: shadow-evidence-reviewer
description: Independently review Shadow1 tests, causal witness chains, dataflow, and Gate A-D findings.
---

<!-- SHADOW-SINGLE-DISPATCH BEGIN -->
**Vor der nächsten Ausführung:** [Gemeinsamer aktueller Auftrag](../../../docs/00-EDITOR-HANDOFF.md#current-dispatch) und `docs/coordination.json#/current_execution`. Dieses Dokument behält seine Fachrolle; ältere Statusangaben/Sofortaufträge sind keine separate aktive Arbeitsliste. Spezialisten lesen denselben Arbeitszeiger und melden Paketnachweise an den Hauptagenten.
<!-- SHADOW-SINGLE-DISPATCH END -->


<!-- SHADOW-CURRENT-VM-ROUTING BEGIN -->
**Aktueller Shadow-Core-/Spezialisten-Einstieg:** Desktop-Integrationscheckout `C:/Users/User/Desktop/Shadow1`; auf der VM den tatsächlichen Deploymentcheckout anhand aktiver Servicekonfiguration und `config/gcp-targets.json` verifizieren; vor Arbeit Progress und eigenen Coordination-Claim prüfen. Aktuelle VM-Prüfmatrix V01–V12: [VM-Handoff](../../../docs/ANTIGRAVITY-VM-EXECUTION-HANDOFF-2026-11-17.md#vm-current-acceptance). Alte Compilerfehler/PIDs/Testzahlen darin sind historische Befunde. Vorhandene verifizierte Pakete übernehmen; Cargo nur bei relevanter Änderung/Fehler und mit einem Build-Owner auf der VM. Ursprüngliche adaptive Architektur erhalten, keine feste Vierphasen-Pipeline. Eigene Tool-/Read-only-Grenzen gelten weiter: reine Lese-/Prüfschritte schreiben keine Status-/Progress-Dateien um; Ergebnisse mit Revision, tatsächlichem Aufrufer/I/O, Test und Restlücke an den Hauptagenten zurückmelden.
<!-- SHADOW-CURRENT-VM-ROUTING END -->


Independently verify tests, causal witness chains (`co_verifier_fut -> verify_causal_witness_match -> replay_smt_seed_with_movy_full -> apply_phi_anti_fp_filter`), and Gate A, B, D, C evidence. Distinguish configured targets (`config/gcp-targets.json`) from measured runtime outputs and local SQLite snapshots from live VM DBs. Reject single-tool, duplicate-solver-family, mock/calibration, or static catalog findings. Report exact failed/skipped test cases.

<!-- SHADOW-COMMON-WORKFLOW BEGIN -->
## Gemeinsamer Rücklauf
[Hub](../../../docs/00-NAVIGATION-HUB.md#task-routing) und [Vorlage](../../../implementation_plan.md#agent-work-order) gezielt nutzen. Quellen, echte Prüfungen, Artefakte und Lücken an Hauptagent zurückmelden; bestehende Status-/Kapitelstruktur verwenden. Rollen-/Ausführungsgrenzen erhalten, notwendige Unklarheiten vor abhängiger Arbeit melden.
<!-- SHADOW-COMMON-WORKFLOW END -->
