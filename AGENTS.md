# AGENTS.md: Project SHADOW Lead Directives & Multi-Agent Standard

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


<!-- SHADOW-AGENT-ROUTING BEGIN -->
## Gemeinsamer Einstieg und Haupt-/Unteragenten
[Hub](docs/00-NAVIGATION-HUB.md#task-routing) und Handoff nutzen; Commit/Dirty-Status sowie nur eigenen Progress-/Coordination-Strang prüfen. Master§48 ist Architektur, Plan§31.9 Umsetzung. Keine pauschale Volllektüre und keine neue Regel-/Berichtsserie.

Hauptagent hält Überblick/Abhängigkeiten/Claims und delegiert nach [Vorlage](implementation_plan.md#agent-work-order). Unteragenten melden Quellen, Caller/I/O, echte Prüfungen, Artefakte und Lücken. Notwendige Rückfragen/Vertragsänderungen an Hauptagent, keine Routinebestätigung. Read-only-Rollen liefern Ergänzungen mit Zielanker. Hauptagent prüft Diff/Nachweise und ergänzt bestehende Kapitel/Progress. Historie, Planung und aktuelle Ausführung trennen; Scope-/Gate-Grenzen erhalten.

Keine Modellaufrufe zum unveränderten Status alle20–30Sekunden. Hostseitig begrenzt warten, Modell nur bei relevantem Ereignis; keine Überwachung nach Turn-Ende behaupten. Wiki/Foundry/Gemini nur mit Quellenrevision, Berechtigung und Frischeprüfung; Anbindung zuerst nachweisen.

Verbindliche [Worktree-/Varianten-/Wiki-Abnahme](implementation_plan.md#worktree-experiments): aktuellenHEAD/Dirty/Claims prüfen, fremdeArbeit erhalten, keinepauschalenAltworktree-Merges. Hauptagent vergibt Test-/Fehlerlog-Aufträge, prüft echteArtefakte und erweitertbestehendeKapitel/Progress; mehrereVarianten nur mitVergleichsbudget undklarerAbnahme.

BeiLoop-/Frameworkarbeit [CognitiveVertrag06](implementation_plan.md#cognitive-phase-contracts) und [AbnahmeC06A–F](implementation_plan.md#cognitive-acceptance-06) nutzen. Wissens-/Graphabruf mussPlan/Eingabebeeinflussen, echterRunPersistenz/Folgeauswahl; Katalog-/SeedReview,Targetversion undProvenienzbewahren.

**Korrektur Original06:** Erkenntnis/Ausführung/Vertrauen und Graph-/Gedächtnisvermittlung adaptiv umsetzen. Vier Cognitive-Namen waren eine abgeleitete Ansicht, keine Pflichtarchitektur. Deterministische Abfragen und Recall zuerst, Flash/Argon bei konkreter Lücke; Plan31.10.2. Keine zusätzlichen Modellläufe allein wegen Phasennamen.
<!-- SHADOW-AGENT-ROUTING END -->


Verbindliche gemeinsame Arbeitsregel für alle Agenten und Worktrees im Repository `Shadow1`. Aktuelle Messwerte, Laufstände und Abnahmen stehen ausschließlich in [docs/progress.json](file:///C:/Users/User/Desktop/Shadow1/docs/progress.json), [aktueller Auftrag](docs/coordination.json) und datierten Berichten unter `docs/reports/` — niemals fest in Regeln.

---

## 1. Gemeinsame Steuerung, Eigentümer & Projektzuordnung

1. **Kommunikationskanal:** Vor Code- oder Infrastrukturänderungen und nach Subagenten-Ergebnissen [docs/00-AGENT-COMMUNICATION.md](file:///C:/Users/User/Desktop/Shadow1/docs/00-AGENT-COMMUNICATION.md) prüfen. Während aktiver Wartephasen begrenzte hostseitige Änderungsabfragen nutzen; keine Modellaufrufe ohne relevante Änderung und keine autonome Überwachung nach Turn-Ende behaupten.
2. **Aktive Cloud-/VM-Ziele:** Ausschließlich aus [config/gcp-targets.json](file:///C:/Users/User/Desktop/Shadow1/config/gcp-targets.json) (`shadow-511912`, `europe-west3`, VM `shadow-control`, IAP-SSH). Veraltete Projekt-IDs (`shadow-9cd16-513712`, `shadow-9cd16`) und historische Fatma-/Recovery-Endpunkte nicht als aktive Produktivziele verwenden.
3. **Eigentümer & Claims:** Migration, Cloudkopien, Abschaltung und Kostenabschluss liegen bei GitHub Copilot (`W1`). Codex koordiniert und besitzt Index/CI sowie ausdrücklich geclaimte Pfade. Before-Write Claims in [docs/coordination.json](file:///C:/Users/User/Desktop/Shadow1/docs/coordination.json) abgleichen; fremde Änderungen bewahren.
4. **Wissensgrundlage & Planerhalt:** [docs/00-MASTER-ARCHITECTURE-PLAN.md](file:///C:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md) bleibt Architekturgrundbuch, [implementation_plan.md](file:///C:/Users/User/Desktop/Shadow1/implementation_plan.md) enthält den Umsetzungsplan, [config/system-contracts.json](file:///C:/Users/User/Desktop/Shadow1/config/system-contracts.json) beschreibt Schnittstellen und Pakete, und [docs/00-EDITOR-HANDOFF.md](file:///C:/Users/User/Desktop/Shadow1/docs/00-EDITOR-HANDOFF.md) dient als Einstieg.
5. **Gezielte Dokumentation ohne Lese-Overhead:** `docs/progress.json`, `docs/coordination.json`, `docs/00-PROGRESS.md`, `docs/00-EDITOR-HANDOFF.md` oder `implementation_plan.md` **nur** bei nachgewiesenem Paket-, Code- oder Statusfortschritt fortschreiben — **niemals** nach bloßen Lese-, Diagnose- oder Zwischenschritten und ohne neue JSON-/MD-Berichtsserie pro Schritt.

---

## 2. Architektur nach Quelle und Entwicklungsstand
Die ursprüngliche Multi-Tier-Steuerung und spätere Erweiterungen getrennt erfassen: [Master§48](docs/00-MASTER-ARCHITECTURE-PLAN.md#architecture-routing), [Plan§31.9.3](implementation_plan.md#source-recovery). SMT/Prover sind Werkzeugrollen,4D eine zu definierende Modellbezeichnung, KuzuCPG nicht automatisch der spätere L2-Layer. Keine festen Modul-/Cratezahlen, Toolversionen oder global verpflichtenden Solver-/Suchkonstellationen aus diesen Regeln ableiten. Vollständigen Funktionsumfang aus konkretem Code/Vertrag ermitteln.

## 3. Ausführung und Nachweise
- Aktive Ausführung bleibt Zero-Belobog; Movy und weitere Frameworks gemäß tatsächlicher Verfügbarkeit und Vertrag. Unverfügbare Tools ehrlich ausweisen.
- Heavy Builds/Frameworkläufe auf dem konfigurierten Worker; keine historischen Hosts ungeprüft ansprechen. Movy nicht mit force-removal auf aktiven Outputordnern starten.
- Bestehende Gate-/Autorisierungsgrenzen und unabhängige Evidenzprüfung erhalten: [Verträge](config/system-contracts.json), [Abnahmeplan](implementation_plan.md#combination-tests). Keine statischen Kandidaten, künstlichen Messwerte oder Kalibrierfälle als aktuelle produktive Funde melden. Zwei Solver sind nicht automatisch unabhängige wirtschaftliche Zeugen.
- Callback, Graph-/Memory-Roundtrip und Rückwirkung der Erfahrung belegen; kein adapted-first-Zwang. Aktuelle Ausführung, historische Quelle und geplante Integration getrennt dokumentieren.

## 4. Verbindliche Übergabe-, Evidenz-, Speicher- & Sicherungsregeln (V13-Ergänzung)
Maßgebliche V13-Korrekturanker: [V13 Audit-Korrekturen](implementation_plan.md#v13-audit-corrections-20261119) und [Audit-Baseline 2026-11-19](docs/00-EDITOR-HANDOFF.md#audit-20261119-verified-baseline). Keine Ersatzpläne und kein Neustart abgeschlossener Pakete.

1. **Vier Ausführungsbefunde strikt trennen:** Native lokale Move-VM-Ausführung (z. B. Movy auf `env.bin`), synthetische Test-/Kalibrierverträge (`*_defensive_audit`, `*_for_testing`), vorgefertigte statische Mock-Antworten und ein fehlender/defekter gRPC-/Fork-Transport sind vier verschiedene Sachverhalte und dürfen niemals vermischt werden.
2. **8-Glieder-Übergabenachweis statt isolierter Einzelbefunde:** Prozessgesundheit (`NRestarts=0`), Lesbarkeit einer DB, `exit=0`, `SAT` oder Knotenzahlen beweisen keine kooperative Intelligenz. Relevante Verbindungen müssen durchgängig belegt werden: `Quelle -> tatsächlicher Aufrufer -> Eingabe -> Verarbeitung -> Ausgabe -> zuständiger Writer -> tatsächlicher Leser -> Wirkung auf die nächste Entscheidung`.
3. **Adaptive Werkzeugwahl ohne Pflichtkette & ohne Triplet-Zwang:** Keine starre serielle Reihenfolge aller Frameworks (`Revela -> … -> PARALLAX`); der Controller wählt nach Aufgabe, Datenlage, Verfügbarkeit und Budget. Mehrprotokoll-Wissenskorrelation und tatsächlich ausgeführte protokollübergreifende PTB-Sequenzen (mit `Result`-Objektübergabe) getrennt abnehmen; Einzel-, Zwei- und N-Protokoll-Kombinationen zulassen (`DefectTriple3D` ≠ 3-Protokoll-Kampagne).
4. **Speicher, Wissen & Erfahrung sauber trennen:** Jede Kùzu-Datenbank einzeln führen (gleich benannte Tabellen/IDs nie gleichsetzen); 5 fachliche Wissensklassen (`Doku`, `Code`, `Laufzeit`, `Verifikation`, `Graph`) nie mit Datenbankprodukten gleichsetzen; Neo4j-Befundknoten an reale Artefaktpfade binden; `Graphnosis`/`PUMA`/KI-Kontextpakete nur über tatsächliche Aufrufer + Wirkung bewerten. Keine positiven Bandit-Rewards für `NotApplicable`, `MODEL_TEMPLATE_UNGROUNDED`, Timeouts oder `ToolUnavailable`; doppelte Zustellungen idempotent halten (keine doppelten Cognee-Strafen); getrennte Discount-/Decay-Parameter nicht blind vereinheitlichen; Sophia-Negativcache an das volle 6-Tupel-`MissionKey` inkl. Upgrade-Invalidierung binden.
5. **Technische Verifikation, wirtschaftliche Grenze & Systemabnahme trennen:** Technische Reproduktion (`E2`) nicht mit der wirtschaftlichen `\$100`-Priorisierung (`E3`) vermischen (keine Unterdrückung gültiger `<=\$100`-Fehler als False Positives). Kern-Systemabnahme (`core_loop_accepted`, nachweisbar über positive + gepatchte negative Referenz und die 10 isolierten Abnahmeszenarien) getrennt von einer neuen Produktions-Fundbestätigung (`E3`) führen.
6. **Sicherung, Telemetrie & Topologie vor Eingriffen:** Vor jeder produktiven Mutation (Code, Binary, DB, WAL, Service, Cleanup) konsistente Sicherung (inkl. Graph-/SQLite-Strategie) und isolierten Restore-Test auf Kopie belegen; niemals Live-`rsync` als atomaren Gesamtsnapshot und niemals `/dev/shm` oder `fast restore` als vollständiges Heap-Abbild behandeln. Fehlende Telemetrie-/Probe-Werte als `unknown`/`NaN` statt `0` ausweisen; Severity-Blindspots in Log-Pipelines vermeiden. Vor jeder Auslagerung auf PC/Jetson/Cloud reale gemessene RAM-/CPU-/Architektur-/Latenzwerte prüfen (`x86_64` vs. `aarch64`, Loopback vs. WAN-RTT).
