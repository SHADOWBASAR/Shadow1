# Gemeinsamer Arbeitsstand für VS Code, Copilot, Antigravity und Codex

**Verbindliche Umsetzung:** [Implementierungsplan](../implementation_plan.md) → [Anforderungs-/Nachweismatrix](implementation-traceability.json) → [Master §37](00-MASTER-ARCHITECTURE-PLAN.md#37-verbindlicher-abgleich-mit-dem-aktuellen-implementierungsplan). [Befundindex](discovery-evidence-index.json). Vor einer neuen Aktion den offenen Übergang nachschlagen.

Stand: 13. November 2026. GitHub-main ist der gemeinsame Integrationszweig. `implementation_plan.md` bleibt Implementierungsgrundlage; docs/00-MASTER-ARCHITECTURE-PLAN.md das Architekturgrundbuch.

## Zuerst lesen

1. docs/progress.json und docs/system-context.json.
2. docs/00-RECOVERY-PRIORITY.md sowie den beanspruchten Strang in docs/coordination.json.
3. config/gcp-targets.json und nur die relevanten Symbole/Planabschnitte.

## Aktuelle Quellen und Runtime

Letzter Fatma-VM-Stand ist die Runtime-Wiederherstellungsquelle. Git29/30.10 und Vault07.11 erklären historische Steuerung. Zielbetrieb: Proton shadow-511912/shadow-control per IAP. Keine zweite VM erzeugen. Copilot besitzt W1; neue Erkenntnisse zu Quelldelta und BigQuery-Datasetzuordnung stehen in Reports. Movy verwendet eigene Loader/Snapshots; externe Belobog-Forkports/Shim sind keine Voraussetzung.

## Tatsächlich ausgeführt

[Framework-Batch](reports/live-framework-batch-2026-11-13/README.md): zwei native Movy-Kampagnen abgeschlossen; NAVI22276, Scallop2516 Ausführungen, je0Objectives. Native Prover-Kalibrierung: defekte checked_shlw-Prüfungen widerlegt, sichere Referenz bestanden. Native Graphausgabe und separater Kuzu-Roundtrip28Funktionen27Calls; rows/Pandas/Arrow/NetworkX geprüft, PyG-Abhängigkeit fehlt. Messreihen shadow_recovery_* auf9090/9101; feste/ratenfloor-Metriken entfernt. Letzte-Heartbeat-Raten sind keine aktuelle Dauerlaufrate.

## Priorisierte Verbindungslücke

[Historischer Controllervergleich](reports/historical-controller-framework-map-2026-11-13.json): heutiger Desktopmain wählt UCB-Arm, ruft aber direkt Prover auf. Nov7-Dispatcher wiederherstellen und tatsächlichen Runneroutput bis Gate/Storage weiterreichen; konstante Rewards durch gemessene Ergebnisse ersetzen. Keine Aktivierung alter Generatoren als Ersatz für tatsächliche Framework-Ergebnisse.

[Graphkontinuität](reports/graph-continuity-audit-2026-11-13.json): importierte BigQuery-Datasets enthalten Graph/Missionen, kanonische Projektion unvollständig. Zentrale Datasetbindung verwenden; keine Daten überschreiben. [Kuzu-/Rust-Abgleich](reports/kuzu-rust-backend-audit-2026-11-13.json): konkrete Kuzu-Anbindung inPython, Rustgraph-Crates bisher hauptsächlich Modelle. Produktionsstores nicht resetten.

## Arbeitskopien sicher aktualisieren

Im vorhandenen Checkout zuerst `git status --short --branch`, dann `git fetch origin`. Bei sauberem main `git pull --ff-only origin main`. Bei lokalen Änderungen oder abweichendem Branch erst Änderungen zuordnen und bewahren; kein reset/clean/pauschaler Merge. Neue Arbeit von aktuellem main ableiten, einen Writer pro Pfad behalten. Ein offener Editor aktualisiert seinen KI-Chatkontext nicht automatisch: diesen Einstieg erneut laden.

## Geprüfte Veröffentlichung

[Cloud-CI43505072695](https://github.com/SHADOWBASAR/Shadow1/actions/runs/43505072695) ist auf Code-/Dokurevision8d93252 erfolgreich. [Fatma/Ziel-Abgleich](reports/source-target-runtime-delta-2026-11-13.json): acht geprüfte Dateien, RepositoryHEAD und MovySourcecommit identisch; Speicherdelta wegen WAL nicht als vollständig konsistent festgestellt.

## Grok: vollständiger gemeinsamer Projektzugriff

Aktueller Code, externe Frameworkquellen, Crates, Adapter, Plan und Berichte liegen auf main. [Wiedergefundene Referenzquellen und Kopierbelege](recovery-evidence/README.md) sind nun ebenfalls versioniert; das Manifest verknüpft Originale und veröffentlichte Kopien per SHA256. Historischen Code nicht ungeprüft ausführen. Repository ist PRIVATE: Grok benötigt autorisierten Repositoryzugriff; kein Schlüssel wird dafür in Dokumente geschrieben und die Sichtbarkeit wurde nicht geändert.
