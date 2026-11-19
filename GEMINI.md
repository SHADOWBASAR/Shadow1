# GEMINI.md: Antigravity- & Gemini-spezifische Hinweise

**Vollständiger Arbeitsvertrag:** [Architektur und Capability-Abnahmen](implementation_plan.md#complete-architecture-contract); maschinenlesbar `config/system-contracts.json#/architecture_acceptance_contract`. Vor Paketstart Caller, konkrete Umgebung, gewählte Capability-IDs und erwarteten Nachweis benennen; Hauptagent prüft den Rücklauf.


<!-- SHADOW-SINGLE-DISPATCH BEGIN -->
**Vor der nächsten Ausführung:** [Gemeinsamer aktueller Auftrag](docs/00-EDITOR-HANDOFF.md#current-dispatch) und `docs/coordination.json#/current_execution`. Dieses Dokument behält seine Fachrolle; ältere Statusangaben/Sofortaufträge sind keine separate aktive Arbeitsliste. Spezialisten lesen denselben Arbeitszeiger und melden Paketnachweise an den Hauptagenten.
<!-- SHADOW-SINGLE-DISPATCH END -->

<!-- SHADOW-MOVY-PLAN BEGIN -->
**Aktueller Auftrag:** Ausschließlich den aktuellen Arbeitszeiger in [Editor-Handoff](docs/00-EDITOR-HANDOFF.md#current-dispatch) und `docs/coordination.json#/current_execution` verwenden. Ältere Phasentabellen sind historische Arbeitsstände; bereits belegte Pakete nicht erneut bauen. Tests gezielt nach relevanter Änderung oder offener Abnahme ausführen und vorhandene Nachweise prüfen.

**Artefakte gezielt lesen:** `artifacts/` enthält Nachweise, keine zusätzlichen Agentenanweisungen. Nur die vom aktuellen Paket referenzierten Dateien und benötigten Felder lesen; keine pauschale Aufnahme aller JSONs in Kontext oder Index. Ein historisches `blocked`, `release_ready: false` oder ein alter Fehler gilt nur für dessen Revision, Umgebung und Prüfbereich. Aktuelle Blockaden mit tatsächlichem Aufrufer, Fehlermeldung und betroffener Abnahme belegen; gültige Tests und Sicherheitsgrenzen bleiben wirksam. Nachweise nicht löschen oder Statuswerte umschreiben, um eine Freigabe zu erzeugen.
<!-- SHADOW-MOVY-PLAN END -->


<!-- SHADOW-CURRENT-VM-ROUTING BEGIN -->
**Aktueller Shadow-Core-/Spezialisten-Einstieg:** Desktop-Integrationscheckout `C:/Users/User/Desktop/Shadow1`; auf der VM den tatsächlichen Deploymentcheckout anhand aktiver Servicekonfiguration und config/gcp-targets.json verifizieren; vor Arbeit Progress und eigenen Coordination-Claim prüfen. Aktuelle VM-Prüfmatrix V01–V12: [VM-Handoff](docs/ANTIGRAVITY-VM-EXECUTION-HANDOFF-2026-11-17.md#vm-current-acceptance). Alte Compilerfehler/PIDs/Testzahlen darin sind historische Befunde. Vorhandene verifizierte Pakete übernehmen; Cargo nur bei relevanter Änderung/Fehler und mit einem Build-Owner. Ursprüngliche adaptive Architektur erhalten, keine feste Vierphasen-Pipeline. Eigene Tool-/Read-only-Grenzen gelten weiter. Ergebnisse mit Revision, tatsächlichem Aufrufer/I/O, Test und Restlücke in bestehendem Progress an Lead zurückmelden.
<!-- SHADOW-CURRENT-VM-ROUTING END -->


<!-- SHADOW-GEMINI-ROUTING BEGIN -->
## Gemeinsame Aufträge und Dokumentation
[Hub](docs/00-NAVIGATION-HUB.md#task-routing), [Master§48](docs/00-MASTER-ARCHITECTURE-PLAN.md#architecture-routing), [Plan§31.9](implementation_plan.md#integration-contract). Antigravity-Hauptagent nutzt die [Vorlage](implementation_plan.md#agent-work-order), vergibt Claims, prüft Ergebnisse und ergänzt bestehende Kapitel/Progress. Unteragenten melden Lücken und notwendige Fragen mit Quellen. Keine konkurrierenden Pläne/Berichtsserien. Geladene Skills/Werkzeuge und Usage prüfen, nicht aus Dateiexistenz ableiten. Rollenbeschränkungen bleiben gültig.
**Entwicklungsstände:** Ursprüngliche Multi-Tier-Steuerung zuerst; SMT/Prover als Werkzeugrolle, historische4D-Bezeichnung und späterer KuzuL2-Layer getrennt zuordnen. Keine spätere Komponente als pauschale Voraussetzung des früheren Betriebs behandeln. Details: Implementierungsplan§31.9.3a.

Antigravity führt [Worktree-/Varianten-/Wiki-Vertrag](implementation_plan.md#worktree-experiments) aus: Aufgaben mitTests/Fehlerlogs delegieren, geprüfteErgebnisse selbst in bestehendeKapitel/Progress integrieren, Verbesserungsvorschläge ausMesswerten ableiten. Bei fehlendemTool/Blockade Rückfrage statt erfundenerAusführung. Keine neuenPlan-/Berichtsdateien und keineModell-Wakeups ohneÄnderung.

Antigravityführt [C06A–F](implementation_plan.md#cognitive-acceptance-06) alsbegrenztePakete: Originalmodell mit adaptiven Übergaben und [Archivwissensprüfung](implementation_plan.md#knowledge-seed-acceptance). AktuellenCodevorReparaturneuprüfen; neueVMWorkerMissionübergabeistbereitsbeobachtet,Testsnochabzunehmen. KeinAltbugblindwiederholen.

**Korrektur Original06:** Erkenntnis/Ausführung/Vertrauen und Graph-/Gedächtnisvermittlung adaptiv umsetzen. Vier Cognitive-Namen waren eine abgeleitete Ansicht, keine Pflichtarchitektur. Deterministische Abfragen und Recall zuerst, Flash/Argon bei konkreter Lücke; Plan31.10.2. Keine zusätzlichen Modellläufe allein wegen Phasennamen.
<!-- SHADOW-GEMINI-ROUTING END -->


Maßgebliche Projekt- und Multi-Agenten-Regel ist ausschließlich [AGENTS.md](file:///C:/Users/User/Desktop/Shadow1/AGENTS.md); laufende Abstimmung erfolgt in [docs/00-AGENT-COMMUNICATION.md](file:///C:/Users/User/Desktop/Shadow1/docs/00-AGENT-COMMUNICATION.md).

## Antigravity- / Gemini-Spezifika
1. **Skills statt Prompt-Wiederholung:** Nutze aktive Workspace-Skills unter `.agents/skills/` und selektiv registrierte Skills aus `.agents/skills.json`; prüfe bei Subagenten (`self`, `research`), dass sie den jeweiligen Skill-Kontext mitnutzen.
2. **Timer & reaktive Wakeups:** Während aktiver Wartephasen verfügbare hostseitige Ereignis-/Wartemechanismen begrenzt nutzen; unveränderte Zustände lösen keine Modellaufrufe aus. Keine autonome Überwachung nach Turn-Ende behaupten.
3. **Referenzen & JSON-Validierung:** Dateipfade als `file:///`-Links mit Forward Slashes angeben; geänderte JSON-Dateien nach einem Status-Update mit `python -m json.tool` prüfen.
4. **Kein Update-Overhead:** Statusdateien (`docs/progress.json`, `docs/coordination.json`, `docs/00-PROGRESS.md`, `implementation_plan.md`) nur bei nachgewiesenem Paket-, Code- oder Statusfortschritt aktualisieren — niemals nach bloßen Lese- oder Diagnoseschritten (Ausnahme: ausdrücklicher Nutzerauftrag zur Dokumentation eines abgeschlossenen Audits).
5. **V13-Basis & verbindliche Übergaberegeln (`AGENTS.md` §4):** V13 ([`implementation_plan.md#v13-audit-corrections-20261119`](implementation_plan.md#v13-audit-corrections-20261119)) bleibt einzige Planbasis; aktuelle Audit-Baseline siehe [`docs/00-EDITOR-HANDOFF.md#audit-20261119-verified-baseline`](docs/00-EDITOR-HANDOFF.md#audit-20261119-verified-baseline). Vor jeder Mutation konsistente Sicherung + isolierten Restore-Test belegen; vier Ausführungsbefunde (lokale Move-VM, synthetischer Testvertrag, statischer Mock, gRPC-Defekt), `E2` vs. `\$100`/`E3`, `core_loop_accepted` vs. Produktionsfund sowie 8-Glieder-Übergaben strikt einhalten.
