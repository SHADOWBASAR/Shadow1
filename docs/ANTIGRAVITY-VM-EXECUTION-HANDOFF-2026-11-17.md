# Antigravity: VM-Ausführung, Integration und laufende Diagnose

<!-- SHADOW-SINGLE-DISPATCH BEGIN -->
**Vor der nächsten Ausführung:** [Gemeinsamer aktueller Auftrag](C:/Users/User/Desktop/Shadow1/docs/00-EDITOR-HANDOFF.md#current-dispatch) und `docs/coordination.json#/current_execution`. Dieses Dokument behält seine Fachrolle; ältere Statusangaben/Sofortaufträge sind keine separate aktive Arbeitsliste. Spezialisten lesen denselben Arbeitszeiger und melden Paketnachweise an den Hauptagenten.
<!-- SHADOW-SINGLE-DISPATCH END -->


> **Aktualisierung 17.11.2026 — vor Ausführung lesen:** Die alten Compilerfehler, PID 859 und Testzahlen unten sind historische Ausgangsbefunde. Aktuelle Paketstände aus `docs/coordination.json#/argon_operational_acceptance_2026_11_17` übernehmen. Geprüfte Reparaturen nicht erneut implementieren. Maßgebliche aktuelle Prüfliste: [VM-Abnahme](#vm-current-acceptance). Original06 beschreibt adaptive Erkenntnis/Ausführung/Vertrauen mit Graph/Gedächtnis; keine feste Vierphasen-Pflichtpipeline. Bereits ausgeschlossene Helfer bleiben ausgeschlossen. Eine erfolgreiche historische Testserie belegt keine aktuelle VM-Version.

Arbeitsauftrag vom 17.11.2026. Ergänzende Ausführungsübergabe zum bestehenden `implementation_plan.md` v13 einschließlich §31.6. Kein neuer Architekturplan. Statusangaben sind Momentaufnahmen; vor Eingriffen den aktuellen Stand prüfen.

## 1. Auftrag und Zuständigkeit

ARGON setzt den vorhandenen Plan auf der bestehenden VM um und koordiniert getrennte Spezialisten. Der Nutzer führt Antigravity; Codex betreut OpenClaw und die gemeinsame Übersicht. Bereits erledigte OpenClaw-Arbeit übernehmen. Vor neuen Änderungen Eigentümer, Dateipfade und laufende Jobs in `docs/coordination.json` abgleichen. W1 Migration/Kostenabschluss bleibt exklusiv bei GitHub Copilot.

Ziel ist eine reale Mission mit vollständigem Daten- und Ergebnisrücklauf: Domänenwissen und Erfahrung beeinflussen die Auswahl; native Frameworks bearbeiten versionierte reale Eingaben; fachliche Ergebnisse werden eingeordnet, gespeichert und verändern eine spätere Auswahl. Ein aktiver Dienst oder eine steigende Zahl allein erfüllt dieses Ziel nicht.

Nur `docs/progress.json`, `docs/system-context.json`, zuständige Koordinationsabschnitte und folgende aktuellen Ergebnisse zuerst lesen:

- `docs/reports/background-execution-2026-11-17.json`
- `docs/reports/paket2-integration-2026-11-17.json`
- `docs/reports/paket3-verification-2026-11-17.json`
- Relevante Planabschnitte und tatsächliche Aufrufer; nicht bei jedem Agenten den gesamten Master laden.

Projekt/Konto/VM/Zone immer aus `config/gcp-targets.json` auflösen. Zuletzt dort: `shadow-511912`, `shadow-control`, `europe-west3-a`, Protonmail-Konto, IAP. Diese Zuordnung ist keine Aufforderung zu einer Migration. Aktuelle Endpunkte aus Konfiguration; historische IPs nicht reaktivieren.

## 2. Parallel arbeiten, gemeinsame Builds kontrollieren

| Aufgabe | Eigentümer nach Claim | Grenzen und Ergebnis |
|---|---|---|
| A Build und native Movy-Integration | Framework-Spezialist | `input.rs`/`meta.rs`, Toolchain, native Metriken; exakte Pfade claimen; reproduzierbarer echter Crate-Build |
| B Steuerung und Framework-Aufrufe | Rust/Python-Spezialist | konkrete Controller-, Workflow- und MCP-Aufrufer; keine Änderungen in A; eine Mission über die tatsächlich implementierten adaptiven Aufruf- und Rücklaufverbindungen |
| C Wissen und Gedächtnis | Graph-/Knowledge-Spezialist | Schema, Nodes/Kanten, Provenienz, Persistenz und Writer; keine parallelen Produktivwriter |
| D Diagnose und unabhängige Abnahme | Ops-/Test-Spezialist | laufend lesende Überwachung; Fehler an A/B/C melden; Abnahme getrennt von Implementierungsbehauptungen |
| E CI und Cloudentwicklung | CI-Spezialist | bestehende Workflow-/Pipeline-/Devcontainer-Dateien claimen; Revision, JUnit und Artefakte übergreifend verbinden |

Zunächst maximal zwei schreibende Codepakete und eine leichtgewichtige Diagnose gleichzeitig. Weitere Jobs erst bei verfügbarer CPU/RAM/SSD und geklärten Dateiclaims. Exakte Agent-/Session-/Run-IDs, Modell, Budget, Eingangsrevision, Pfade, Testbefehl und Ergebnis speichern. Keine Namen wie Flash als ausgeführten Agenten ausgeben, solange Endpoint und tatsächliche Modellauflösung fehlen.

Agenten arbeiten auf festem Quellstand oder eindeutig gehashtem Patchbundle. Während eines Builds keine Mutationen an dessen Quellbaum. Cargo-Target-Verzeichnisse nach Toolchain/Revision isolieren. Keine konkurrierenden vollständigen Builds in denselben 42-GB-Cache. Ergebnisrückgabe kompakt; umfangreiche Logs als dauerhafte Artefakte.

## 3. Sofortige Blocker zuerst beheben

1. **Movy E0609:** Paket2 meldet `crates/movy-fuzz/src/input.rs:528`, Zugriff auf `meta.functions`, während `FuzzMetadata` dieses Feld nicht besitzt. Vor Änderung den aktuellen Diff und den Eigentümer von `input.rs` und `meta.rs` abgleichen. Fachlich passende Struktur und Semantik feststellen; kein blindes Umbenennen in `target_functions` oder Entfernen der Auswahlfunktion. Reale Metadaten laden und ausgewählte Funktionen gegen diese Eingabe prüfen.
2. **Toolchain:** Paket2 meldet bei sauberem Build `rustc 1.100.0`/`ethnum 1.5.3` E0512. Toolchain und Lockfile des erfolgreichen historischen Builds ermitteln, kompatible Kombination in isolierter Umgebung reproduzieren und anschließend versionieren. Keine globale Toolchainänderung während anderer Builds; kein pauschales Dependency-Update. Warmen Cache nicht als sauberen Reproduzierbarkeitsnachweis verwenden.
3. **Teststand übernehmen:** Gemeldet sind Controller-Library 50/50, PropertySpec-Untermenge 8/8 sowie Integration 4+14+19 bestanden. Testort, Quellhash und Befehle aus Paket2 übernehmen. Zwei isolierte Metriktests sind nur Hilfsnachweis: echte `movy-fuzz`-Tests und ein nativer Lauf fehlen noch.
4. **Python:** Paket3 meldet 29 bestanden, fünf fehlgeschlagen, einen übersprungen. Vier abhängige Tests in vorhandener VM-/CI-Pythonumgebung mit Kuzu/Z3 ausführen. Den weiteren Fehler zum vorhandenen `adapters/belobog` fachlich klären: aktive Registrierung/Aufrufer abschalten, historischen Inhalt erhalten; keinen Ordner allein zum Bestehen eines Pfadtests löschen.
5. **Controller-Bindung:** Im letzten Nachweis lief PID 859 mit älterem, gelöschtem Binary, obwohl ein neueres installiert ist. PID und Hashes neu ermitteln. Nach passenden Tests und konsistenter Zustandssicherung Missionen geordnet auslaufen lassen, Controller kontrolliert wechseln und neuen PID-/Exe-Hash sowie echten Missionslauf nachweisen. Kein Restart nur wegen `--help` oder Dry-run.

## 4. Vollständige Steuerung und Frameworks

Der aktuelle Controller umfasst 22 Rust-Dateien, davon `main.rs`, `lib.rs` und 20 deklarierte Module. Neun Dateien oder neun Ausführungsarme sind kein vollständiges Controllerinventar. Alle Module ihrem Aufrufer, Eingang, Ausgang und Laufnachweis zuordnen. Das betrifft insbesondere `multi_protocol_aggregator`, `dual_graph`, `storage_router`, `scheduler`, `scheduler_mmode`, `search_planner`, `search_space_4d`, `property_spec`, `prover_smt`, `framework_adapters`, `vm_execution_bridge`, `cluster_coordinator`, `trigger_engine`, `accumulation_engine`, `parallax_fork`, `cloud_sync`, `monitor`, `result_schema`, `validation_gate` und `generated_invariants`.

Root-Crates, Controller, native Movy-Crates und Adapter nach ihrem tatsächlichen Zweck unterscheiden. Für Python insbesondere `src/sui_audit_workflow`, Edge-Memory, MCP-Server, Dispatch, Ergebnisparser und Feedback-Aufrufer verfolgen. Rust trägt native schnelle Ausführung und passende Kernlogik; Python trägt vorhandene Orchestrierung/Integrationen, soweit implementiert. Kein pauschaler Rewrite zwischen beiden Sprachen.

Je Framework folgende Zeile in der vorhandenen Funktionsmatrix ergänzen: Checkout/Version/Patches, unterstützte reale CLI, Inputschema, Aufrufer, Outputschema, Prozessstatus, fachlicher Verdict, Timeout/Fehler, Evidenz und Toolversion. Native Hilfe des konkreten Checkouts prüfen; fehlende Flags nicht erfinden.

- **Movy:** Alle acht im Plan genannten CLI-Pfade einzeln prüfen: `sui fuzz`, `sui test`, `sui fuzz-one --trace`, `sui replay-seed --trace`, `sui static-analysis`, `analysis export-repo-info`, `analysis call-graph`, `analysis type-graph`. Schreibweise und Optionen am installierten Build bestätigen. Objekt-IDs, Signaturen, Seeds, Prefix/PTB, Trace, GraphQL-/Snapshot-Zugang und Checkpoint bis zum nativen Executor verfolgen. Movys eigener Backend-/Forkmechanismus ist separat vom PARALLAX-Replay zu dokumentieren.
- **Sui-Prover/Boogie:** Spezifikation muss das reale Zielmodul mit passenden Dependencies binden. Companion-Spec ohne Zielcode oder eine aus derselben Annahme abgeleitete Zusicherung ist kein Zielbeweis.
- **Certora/cvlm:** Tatsächlicher Prozess, Version, unterstützte Sprache und reale Eingabe; fehlende Lizenz/Installation als Blocker melden.
- **Z3/cvc5:** `sat`, `unsat`, `unknown`, Fehler, Timeout und Widerspruch testen; 256-Bit-, Rundungs- und Overflow-Semantik erhalten. Nicht unterstützte Constraints weder still entfernen noch als bestätigt behandeln.
- **Revela:** Alle vorgesehenen `.mv`-Module einzeln verarbeiten; der erste Eintrag allein ist keine Paketabdeckung. Teilfehler pro Modul ausgeben.
- **MoveScanner und Skry:** Reale Regeln/Fakten, tatsächliche Ausgabe und stabile Zuordnung zu Funktionen, Defektklassen und Kanten prüfen.
- **Knowdit/ReX/ItyFuzz:** Verfügbare tatsächliche Integration gegen Plan abgleichen; installierte Verzeichnisse oder Wrapper allein erfüllen die Abnahme nicht.
- **PARALLAX/sui-fork-real:** Nativen Replay mit ausgewiesenem Checkpoint, Seed, Zielzustand und gemessenem Effekt betreiben. Historische Belobog-Forkannahmen nicht ungeprüft auf Movy übertragen.

Aktive Ausführung bleibt Zero-Belobog. Historische Belobog-Erfahrung, Seeds und relevante Implementierungsideen bleiben Wiederherstellungsquellen. Vier ausdrücklich ausgeschlossene Helfer nicht starten: `shadow_stage3_to_5_verifier.py`, `launch_high_capacity_cluster.sh`, `launch_verified_master_cluster.py`, `belobog_to_z3_closed_loop_bridge.py`.

## 5. Domänenwissen, Nodes, Kanten und Gedächtnis

Vorhandene Schema-/Importdefinitionen weiterverwenden. Fachliche Struktur aus tatsächlichem Code exportieren: Protokoll, Paket, Modul, Funktion, Typ/Objekt, Defektklasse, Invariante, Mission, Ausführung, Evidenz und Erfahrung. Existierende Kanten nach Typ, Richtung, Schlüssel und Provenienz erfassen; keine neuen Kantennamen als vorhandenes Schema ausgeben.

Für Neo4j, Kuzu, Sophia III SQLite, Cognee und weitere tatsächlich aktive Graphadapter festhalten: Quelle, Writer, Leser, Schema-/Policyversion, Updateweg, Datenalter, Rückkanal und Ausfallverhalten. Sophia/Cognee nicht zu einem namenlosen Cache zusammenfassen. SQL, Graph und Episoden haben unterschiedliche Aufgaben. BigQuery, Spanner und benötigte KI-Projektionen erhalten Quellrevision und Evidenz-ID. CosmosDB/Foundry IQ/Gemini-Projektionen nur als aktiv führen, wenn Verbindung und Datenrücklauf nachgewiesen sind.

Abnahme mit realem, abgegrenztem Datensatz:

1. Aus Originaleingabe stabile IDs erzeugen; Import und erneuter Import ohne Duplikate.
2. Nodes, Typen, Kantenrichtungen und Provenienz über die tatsächlichen Abfragewege vergleichen. Unterschiedliche Populationsgrößen wie 12.436/12.458 nicht durch künstliche Gleichsetzung reparieren.
3. Kuzu-Ausgabeformen aus konkreter Adapter-API und Tests belegen; Ergebnisse auf dieselben IDs/Typen abgleichen.
4. Mehrstufige und Multi-Hop-Abfragen liefern nachvollziehbare Pfade bis zu Code, Invariante und Evidenz. Grenze für Tiefe, Laufzeit und Ergebnismenge ausweisen.
5. Mission aus Recall wählen, ausführen, Erfahrung persistieren; nach Neustart dieselbe Mission erneut bewerten. Gegenüber eingefrorenem Feedback muss eine messbare Auswahl-/Scoreänderung vorliegen. Graphzustände und unterschiedliche Rewards allein beweisen diese Kausalität noch nicht.
6. Upgrade/Digestwechsel invalidiert veraltete Ablehnungen. UCB/Discounted-UCB, Cognee-Offset und Circuit-Breaker auf gemeinsame Skalen und begründete Wiederaufnahme prüfen.
7. Ein fachlicher Writer pro Zustand; Failover braucht Eigentumsübernahme/Fencing oder gleichwertige Konsistenz. WAL allein beweist keine exklusive Zuständigkeit.

Jetson/Ubuntu-PC/Windows-Rollen bleiben erhalten. Für jeden Knoten tatsächliche Rolle, Erreichbarkeit, Storageverbindung und Ersatzworker ausweisen. Auf nicht verfügbare Hardware nicht warten: denselben Rollenvertrag auf ausdrücklich konfiguriertem Ersatzworker prüfen. Kein paralleles unabhängiges Sophia-/Cognee-Gedächtnis erzeugen.

## 6. Diagnose läuft während des Aufbaus

Bestehenden Google Cloud Ops Agent, vorhandenen Prometheus-Exporter und vorhandene Telemetriedienste benutzen. Diagnose beginnt vor dem ersten Eingriff mit einer Ausgangsmessung und läuft während Tests, Einbindung und kontrolliertem Wechsel weiter. Nicht zuerst eine weitere Monitoringplattform aufbauen.

Erheben: CPU/RAM/Swap/SSD und `/dev/shm`, Disk-I/O, Speicherplatz, OOM, Prozess-/Unitstatus, Neustarts, Queue-Länge, Wartezeit, laufende Missionen, Latenz p50/p95, echte Exekutionsrate, Opcode-/Coverage-/Abortzähler getrennt, Solverstatus, Timeout-/Fehlerrate, Speicherzugriffsfehler, Exportverzug und Datenalter.

Structured Logs korrelieren mindestens `run_id`, `mission_id`, Commit/Patchdigest, tatsächlichen Worker, Framework/Version, Phase, Ziel-/Checkpoint-ID, Prozessstatus, fachlichen Verdict und Evidenzpfad. Nicht verfügbare Messwerte bleiben unbekannt. Keine feste Coveragezahl oder stdout-Zeilen als ausgeführte Pfade verwenden.

Prometheus-Labels begrenzen: Framework/Phase/Status/Worker eignen sich, jede Mission oder jeder Seed erzeugt zu viele Zeitreihen. Mission-/Seed-Details in Logs/Traces. Metriknamen und Einheiten dokumentieren, Monotonie/Resetverhalten der Counter prüfen.

Ende-zu-Ende prüfen: konkrete neue Ereignis-ID im Anwendungslog erzeugen und in Cloud Logging wiederfinden; aktuellen Messpunkt im Monitoring nachweisen. Service `active` und lokale `/metrics`-Antwort beweisen keine Cloud-Ingestion. Tatsächliche verschachtelte `eval.jsonl`-Pfade und Logrotation prüfen. Bei Snapshot-JSON atomare Aktualisierung separat von append-only JSONL behandeln.

Ops-Agent meldet einen Fehler mit Eingangsrevision und reproduzierbarem Fall an den Eigentümer. Dieser korrigiert, führt den fokussierten Test aus, dann bestätigt der Prüfer die Wirkung. Fehler, Testfehler, fachlich negatives Ergebnis und bestätigter Fund bleiben unterschiedliche Kategorien.

## 7. Codespaces, GitLab, DevOps und GitHub konkret einsetzen

Ein gemeinsamer GitHub-Quellstand bleibt nachvollziehbare Integrationsbasis. Aktuelle ungesicherte Änderungen und historische Worktrees erhalten. Verwendete native Frameworkpatches müssen im sauberen Checkout verfügbar sein: versionierte Quellen oder gepinnte Quelle plus vollständig reproduzierbares Patchbundle. Ein Manifest mit Hash allein transportiert keine Patchinhalte. Keine Cloudtests gegen eine stillschweigend andere Version.

**Codespaces:** Vorhandenen Codespace verwenden, Erreichbarkeit neu prüfen; letzter Bericht meldet behobenen OAuth-Fehler. Bestehenden Devcontainer auf kompatible Rust-/Python-/Solver-Versionen und benötigte Bibliotheken bringen. Schnelle Vertrags-, Import-, Index- und Unitchecks dort reproduzierbar ausführen. Prebuilds für stabile Abhängigkeiten nutzen. Produktionsgedächtnis und schwere Fuzzkampagnen bleiben auf der VM. Codespaces ist Entwicklungsumgebung, kein automatischer Ersatz für die Pipeline.

**Azure DevOps:** Bestehende Pipeline erweitern statt zweite Architektur aufbauen. Jobs für Python/Rust/Frameworkverträge und VM-Smoke trennen; JUnit und Build-/Replayartefakte auch bei Fehler veröffentlichen. Dashboard verlinkt exakte Revision und Lauf-ID. Deployment bindet ein getestetes Binary/Containerdigest; Neucompilieren eines veränderten Quellbaums beim Deploy vermeiden. Wiki zeigt Projektdokumente und aktuelle Läufe, keine separat driftende Architektur.

**GitLab Premium:** Zuerst Projekt, Zugriff, Runner, Architektur, Kapazität und Berechtigungen mit kleinem echten Job nachweisen. Bisherige Berichte belegen keinen Runnerlauf. Danach gezielt zusätzliche Testmatrix/Child-Pipelines für native Frameworks, Graph-Roundtrips oder Replay nutzen. Gleiche GitHub-Revision über explizite SHA-Zuordnung; GitLab-Spiegel-SHA und ursprünglichen SHA getrennt dokumentieren, falls sie abweichen. Parent-Pipeline prüft alle Pflichtjobs; Fehler und fehlende Artefakte dürfen nicht als Erfolg verschwinden. Caches nach Lockfile, Plattform, Toolchain und relevanten Patches unterscheiden. Testberichte und Binärdateien sind Artefakte, keine bloßen Caches. Falls kein Runner verfügbar ist, präzisen Blocker melden und vorhandene DevOps/GitHub-Ausführung fortsetzen.

**Gemeinsame Stufen:** Quell-/Patchprüfung → schneller Index/Import/Lint → Unit-/Vertragstests → Graph-/Speicherrundlauf → reale Framework-Smokes → gepinnter Referenzlauf mit Negativkontrolle → Veröffentlichung der Evidenz → kontrollierter VM-Wechsel → Überwachung. Unabhängige Tests parallel, schwere Jobs nach Ressourcenbudget. Kein identischer Vollbuild auf drei Plattformen ohne zusätzlichen Prüfzweck.

Container bündeln kompatible Abhängigkeiten und schreibgeschützte Toolversionen. Persistente Zustände explizit als Volumes/Services anbinden. Kubernetes oder Ray erst einsetzen, wenn tatsächlicher Queue-/Scheduling-/Verteilungsbedarf und vorhandene Jobs dies rechtfertigen; ihre Einführung darf den funktionierenden Referenzlauf nicht verzögern.

## 8. Abnahme, Mathematik und Wiederherstellung

Mathematiktests umfassen 4.060×92=373.520, 12.458×30=373.740, Reduktion 4.060→796, getrennte Missions-/MAP-Elites-Typen, erlaubte Markov-Übergänge, empirische Schätzer und exakte U256-/Rundungsfälle. Priorisierungsmodell, kalibrierte Wahrscheinlichkeit und gemessener wirtschaftlicher Effekt getrennt ausweisen.

Referenzlauf: bekannter historisch verwundbarer Fall plus gepatchte Negativkontrolle mit passendem Input-/Checkpointbezug. Die tatsächlich erforderlichen adaptiven Wissens-, Ausführungs- und Evidenzübergaben dokumentieren; keine Vierphasenpflicht. Zwei SAT-Antworten oder ein MoveAbort sind keine unabhängigen wirtschaftlichen Zeugen. Gate A/B/D/C entsprechend bestehendem Plan und kalibrierter Evidenz prüfen; Replaywirkung tatsächlich messen. Nicht jedes Framework muss bei jeder Mission laufen: Routing und begründete Auslassung offenlegen, jede Fähigkeit benötigt aber eigenen Abnahmetest.

Disaster Recovery: vor schreibenden Umstellungen konsistente Backups gemäß tatsächlichem Speicherbackend, inklusive Metadaten/IDs/Policyversionen sichern; offene SQLite-WAL-Dateien nicht unkoordiniert kopieren. Wiederherstellung zunächst isoliert testen: Graphquery, Sophia-/Cognee-Recall und anschließende Mission. RPO/RTO messen und Rollbackpfad mit Binarydigest dokumentieren. Keine zweite Datenmigration; vorhandene Sicherungen und W1-Zuständigkeit respektieren.

## 9. Ergebnisse und knappe Rückmeldung

Berichte, JUnit, Logs, Inputs und Replays dauerhaft in Shadow1 oder verlinktem Artefaktspeicher. `/tmp` nur Arbeitsfläche. Bestehende `docs/00-PROGRESS.md`, `docs/progress.json`, `docs/coordination.json` fortschreiben; Master nur bei tatsächlichen Architekturänderungen ergänzen. Plan nicht ersetzen. Diese Übergabe enthält keine Bestätigung, dass Antigravity sie bereits angenommen hat.

Je Paket zurückgeben: tatsächliche Agent-/Run-ID, geänderte Pfade und Revision/Digests, ausgeführte Befehle, bestanden/fehlgeschlagen/übersprungen, Evidenzlinks, verbleibender Blocker und nächster Eigentümer. Usage aus realen API-/CLI-Daten melden; keine exakte Desktop-Chat-Tokenzahl erfinden. `full_loop_accepted` erst nach vollständigem realem Referenzlauf inklusive persistenter Feedbackwirkung setzen.

## Offizielle Referenzen für die Plattformkonfiguration

- GitHub Codespaces Devcontainer: https://docs.github.com/en/codespaces/setting-up-your-project-for-codespaces
- Codespaces Prebuilds: https://docs.github.com/en/codespaces/prebuilding-your-codespaces/configuring-prebuilds
- Azure JUnit-Veröffentlichung: https://learn.microsoft.com/en-us/azure/devops/pipelines/tasks/reference/publish-test-results-v2?view=azure-pipelines
- GitLab Downstream-/Child-Pipelines: https://docs.gitlab.com/ci/pipelines/downstream_pipelines/
- GitLab Cache: https://docs.gitlab.com/ci/caching/
- Ops-Agent-Konfiguration: https://docs.cloud.google.com/logging/docs/agent/ops-agent/configuration
- Ops-Agent-Ingestion prüfen: https://docs.cloud.google.com/logging/docs/agent/ops-agent/troubleshoot-run-ingest


## Ergebnisnachtrag 2026-11-17T01:16:51+01:00

DevOps-Anbindung erledigt: `SHADOWBASAR-GitHub`, Pipeline `shadow-ci-github` (ID2), GitHub main `/azure-pipelines.yml`, erfolgreiche Preview und unabhängiger Readback. Keine neue Verbindung parallel erstellen. Build/Deployment noch nicht gestartet. Aktueller Remote-SHA steht im Bericht `docs/reports/openclaw-devops-github-binding-2026-11-17.json`.

OpenClaw-Kontext korrigiert anhand tatsächlicher Router-Untermenge: Fenster1.000.000, gemeinsames Eingabebudget922.000. Direkte Sol/DeepSeek/Kimi-Einträge vorhanden; Sol-Werkzeuge über Responses tatsächlich geprüft. Kein Test mit einer Million gesendeter Tokens.

Kuzu/Z3-Paket: echte vier Tests und stärkere Formatprüfungen in isolierter VM-Umgebung ausgeführt. Unabhängige Sol-Prüfung meldet jedoch abweichenden aktuellen Testhash: aktuellen Quellstand erneut prüfen. Historischer Finding-Datensatz/skalare Stichprobe beweist keine Live-Graphkanten oder bestätigte Schwachstelle. Berichte `openclaw-vm-python-backends-2026-11-17.json` und `openclaw-four-format-independent-review-2026-11-17.json` beachten.


## Verbindlicher Zusatz: Vollständigkeit lokal, Git und VM vor Aktivierung

Nutzerpräzisierung: Nicht nur ausgewählte Testdateien prüfen. Für die vollständige benötigte Ausführung muss nachvollziehbar sein, was lokal, im Remote-Git und auf der VM tatsächlich vorhanden und aktiviert ist.

1. **Quellenorte festlegen:** Kanonisch `C:/Users/User/Desktop/Shadow1`, GitHub `SHADOWBASAR/Shadow1`, konfigurierte VM und dort tatsächlicher Deploymentpfad. Andere Checkouts, upstream_frameworks, historische Worktrees und Backupwurzeln separat als Quellen verzeichnen. Aktuellen Quellpfad jedes laufenden Dienstes bestimmen; Verzeichnispräsenz allein genügt nicht.
2. **Manifest je Ort:** Relativer Pfad, Dateityp, Größe, SHA256 für stabile Quelldateien, Gitstatus, Commit und Patchdigest. Erforderlichen Umfang aus Workspace-Manifests, Imports, CLI-/MCP-Aufrufern, systemd-Units und dem vorhandenen Plan ableiten. Include-/Exclude-Regeln speichern. Symlinks und deren Ziel explizit behandeln. Secrets und Credentialdateien nicht in Reports ausgeben oder als normale Gitdateien übertragen.
3. **Alle benötigten Quellbereiche:** Root-`Cargo.toml`/Lockfile und sämtliche zugehörigen Crates; kompletter `rust_controller` mit allen 20 Modulen; tatsächlich genutzte native `external_frameworks`-Checkouts mit Untermodulen/Tags und vollständigen Patches; `src/sui_audit_workflow`, MCP-Server, Python-Module und Imports; Edge-/Jetson-/PC-Steuerung; Scheduler/Mathematik/Invarianten; benötigte Schemas, Regeln, Defektklassen, Protokollkataloge, Seeds und Orchestrierungsdateien; Konfigurationen, Unit-Dateien und Startskripte.
4. **Drei getrennte Vergleiche:** Lokal→VM, Lokal→GitHub-Revision und GitHub-Revision→VM. Für jeden benötigten Pfad ausweisen: identisch, fehlt lokal, fehlt VM, fehlt im veröffentlichten Git, abweichend, historisch/ersetzt oder bewusst ausgeschlossen. Keine pauschalen Aussagen wie alles hochgeladen allein aus Dateizahlen. Neue lokale Frameworkpatches müssen auch aus einem sauberen Cloudcheckout reproduzierbar sein.
5. **Abweichungen gezielt korrigieren:** Neuere Nutzer-/Agentenänderungen erhalten; Eigentümer und Revision abgleichen, bevor eine Datei ersetzt wird. Übertragung zunächst in versionierten Stagingpfad, Hashprüfung danach, Tests gegen genau diesen Stand, erst dann kontrollierte Aktivierung. Kein pauschales bidirektionales Synchronisieren. Keine alte Sicherung über den aktuellen Quellbaum kopieren. Backupquellen dienen zur Ergänzung belegter Lücken.
6. **Knowledge/Memory getrennt prüfen:** Tatsächliche Datenorte für Sophia/Cognee, Kuzu, Neo4j, domänenspezifische Kataloge/Graphen sowie BigQuery/Spanner und benötigte Objektartefakte auflisten. Bei laufenden Datenbanken konsistente Snapshot-/Backupverfahren oder fachliche Inventare nutzen: Schema-/Datenversion, relevante Tabellen/Node-/Kantentypen, IDs, Datumsstand, Writer und Restorebezug. Hashabweichung einer aktiv beschriebenen Datenbank nicht als fehlgeschlagenen Quellupload behandeln. Keine Produktivdaten überschreiben, keine zweite Migration; W1 bleibt Copilot.
7. **Aktivierung nachweisen:** Installiertes Binary, laufender `/proc/<pid>/exe`-Hash, Quellrevision/Patchdigest, geladene Konfiguration, Python-Interpreter/Importpfad und Frameworkversionen zusammenführen. Für Controller, Python/MCP und Frameworks prüfen, dass der Dienst auf den geprüften Stand zugreift. Einen echten Missionsauftrag bis Speicherung/Feedback verfolgen.
8. **Dauerhafte Ausgabe:** `docs/reports/local-git-vm-completeness-2026-11-17.json` mit Bereichsstatus und Blockern; umfangreiche Manifeste unter einem daraus verlinkten dauerhaften Artefaktpfad. Vorhandenen gleichwertigen Bericht aktualisieren statt duplizieren. Ungeprüfte Bereiche ausdrücklich offen führen. Vollständigkeitsfreigabe nur für den dokumentierten erforderlichen Umfang und exakten Quellstand.

### Codespaces und GitLab fertig einrichten, dann wirklich prüfen

- **DevOps:** GitHub-Serviceverbindung und Pipeline2 sind inzwischen geprüft. Bestehende Verbindung nutzen. Anbindung/Preview und ausgeführter Build bleiben getrennte Zustände.
- **Codespaces:** Bereits vorhandenen Codespace und dessen Commit prüfen; Devcontainer, kompatible Toolchain, benötigte Python-/Graphabhängigkeiten, Import-/Quellindex und Verbindung zur VM aufsetzen. Mindestens einen tatsächlichen fokussierten Test mit Revision und Artefakt ausführen. Veraltete oder ungesicherte Quellen nicht als aktuelles main deklarieren.
- **GitLab:** Vorhandenes Konto/Projekt, Repositoryanbindung und Runner zuerst ermitteln. Fehlende Konfiguration gezielt herstellen. GitHub bleibt gemeinsame Integrationsbasis; Commitzuordnung explizit. Einen echten kleinen Pipelinejob und Artefaktrücklauf prüfen, dann die getrennte Framework-/Graph-Testmatrix aktivieren. Fehlende Anmeldung, Tokenrechte oder Runnerkapazität als konkreten Blocker ausweisen; Zugangsdaten bleiben außerhalb des Repositories.
- **Gemeinsame Abnahme:** Ein Manifest der getesteten Quellen, derselbe Testentrypoint und passende Artefakt-IDs verbinden lokale Entwicklung, Codespace, DevOps/GitLab und VM. Ohne diese Zuordnung keine Behauptung, alle Plattformen testen denselben aktuellen Stand.


### Aktueller Teststand nach unabhängiger Prüfung

Der zuvor offene Hashabgleich ist für das abgegrenzte Kuzu/Z3-Paket erledigt: aktueller Test `e66f87f5...`, identische lokale/VM-Snapshotquellen, 4bestanden/0Fehler/0übersprungen. Exakte getestete Quellen, JUnit und Logs sind unter `artifacts/openclaw-vm-python-backends-2026-11-17/current-source` aufbewahrt. Das ist keine vollständige Lokal/Git/VM-Bestandsprüfung und keine Live-Closed-Loop-Abnahme. GitLab-CLI installiert; eigene GitLab-OAuth-Freigabe noch ausstehend.


## Weiterarbeit nach tatsächlicher Codex-Prüfung des neuen Stands — 17.11.2026

Dieser Abschnitt aktualisiert ältere offene Punkte dieses historischen Arbeitsauftrags. Maßgeblich ist `docs/reports/codex-current-state-review-2026-11-17.json`, kein neuer Implementierungsplan. Codex hat die neuen sechs Spezialistenberichte, Progress/Context, Master, Plan31.7 und ausgewählte aktuelle Quellen geprüft. GitHub-Läufe44019884905/44019884911 und DevOps-Build10 wurden direkt erfolgreich abgefragt. Codecommit9d21b54 ist getestet; main b08042b enthält danach ausschließlich Dokumentationsänderungen. Der laufende Controller stimmt am 17.11.2026 09:37:50UTC mit beiden installierten Dateien überein. Frühere Compile-/erster-Cutover-Aufträge nicht pauschal wiederholen.

ARGON, fahre mit den bestehenden Eigentümern in folgenden begrenzten Paketen fort. Bereits fertige Arbeiten anerkennen. Erst aktuelle Claims und Quellen prüfen, dann genau zugewiesene Pfade bearbeiten. Höchstens zwei Codepakete parallel; ein unabhängiger Ops-Prüfer beobachtet. `main.rs`-Integration nur durch einen Eigentümer. Keine neue Plattformbereitstellung, pauschale Datenkopie oder Reset des VM-Checkouts.

**Paket R1 — Finale Quell-/Deploymentzuordnung:** GitHub-Code9d21b54, Docsb08042b und VM-HEADa1a0df4 mit4599 Dirty-Einträgen anhand erforderlicher Quelldateien/Patches vergleichen. Der alte Vollständigkeitsbericht zu e3134f0 ist kein finaler Abgleich. Aktive Laufzeitdaten getrennt inventarisieren. Getesteten Quellsnapshot und Hashmanifest dem tatsächlichen Binary zuordnen. Aktuell identische Binarydateien erhalten; kein unnötiger Restart. Abnahme: reproduzierbare Source→Build→Deploy→Process-Kette und präzise Restabweichungen, keine bloßen Dateizahlen.

**Paket R2 — Gate-C-Vertragsfehler:** `FullForkPtbVerifier::verify_candidate_in_full_fork` in `framework_adapters.rs` bestätigt derzeit aus übergebenem Geldwert/PTB-Anzahl und kann einen HTTP/2-Handshake als Live-Replay kennzeichnen. Der getrackte Rust-Code zeigt bislang nur Testaufrufe; daraus keine produktiven False-Positive-Funde behaupten. Trotzdem API und Tests korrigieren: Platzhalter-PTB, Offlinefall, bloß erreichbarer Port, fehlende Effects oder falscher Checkpoint dürfen keinen bestätigten Replaystatus erzeugen. Vorhandenen echten Tonic-Pfad berücksichtigen. Verifizierter Status benötigt tatsächliche Transaktion, State/Checkpoint, Effects und berechnete Auswirkungen. Fixe Feedbackwerte sind keine gemessene Evidenz.

**Paket R3 — Cloudrücklauf und Telemetriesemantik:** `cloud_sync.rs` normalisiert Bucketnamen noch nicht: `gs://...` aus Targets wird erneut mit `gs://` versehen. Mit Tests für Namen und URI beheben. Delta-Replay deduplizieren, Eingaben/Versionen filtern und erst nach bestätigter Speicherung quittieren; keine ungefilterte historische Datei streamen und danach löschen. Eine kleine Mission/Event-ID bis BigQuery/Spanner zurücklesen und Wiederholung/Ausfall prüfen. Rückspiegelung in tatsächlichen Controlleraufruf integrieren, mit dem main.rs-Eigentümer sequenzieren. Metriken richtig benennen: GraphNode+Dokumentindexzeilen sind keine Dokumentanzahl; Tabellenzeilen sind kein Beleg synchronisierter Vektoren.

**Paket R4 — Noch nicht ausführbare Frameworkfähigkeiten:** ItyFuzz UNKNOWN_VERSION an gepinnten Move-v6/v7-Eingaben reproduzieren und Kompatibilität fachlich herstellen oder die Fähigkeit ehrlich blockiert ausweisen. Certora benötigt einen tatsächlichen verfügbaren Prover/Zugang; Wrapperinstallation oder --help genügt nicht. Bereits funktionierende Movy-/Skry-/Knowdit-Anbindungen nicht erneut installieren. Targetbindung einschließlich bestehender leerer Pakete und Canary-Fallback prüfen; kein stiller Zielwechsel.

**Paket R5 — Zusammenhängende Abnahme:** Genau eine reale zielgebundene Referenzmission mit erwarteter Negativkontrolle über die tatsächlich erforderlichen adaptiven Aufruf- und Rücklaufverbindungen verfolgen. Vergleich gespeichertes Feedback gegen eingefrorenen Baselinezustand, dann Neustart/Recall und Upgrade-Invalidierung. Verschiedene Missionen oder wechselnde Scores allein sind kein Kausalitätsnachweis. GateB als kalibriert nur mit nachvollziehbarer Kalibrierung/Posterior führen; Solverübereinstimmung allein genügt nicht. Regelmäßiger MoveAbort und 0USD sind kein wirtschaftlicher Fund. Keinen neuen Fund erzwingen. Isolierte Wiederherstellung bis zur tatsächlichen Daemoniteration prüfen, Produktionspfad-Fallback verhindern und vollständigen RTO/RPO messen. Bestehende Restore-/Referenzergebnisse wiederverwenden.

**Paket R6 — Codespaces konkret abschließen:** DevOps ist bereits einsatzfähig. Beim Codespace liegt der zuletzt genauer diagnostizierte Fehler an IPv4/SSH-Key-ACL, nicht mehr pauschal am fehlenden SSH-Server. Ursprünglichen Codespace mit ungesicherter Arbeit erhalten. Gezielte Schlüssel-/Transportkorrektur und einen echten fokussierten Test auf demselben Quellstand ausführen; Available allein ist keine Abnahme. Keine Reihe ungenutzter neuer Codespaces anlegen.

Nach jedem Paket vorhandenen Paketbericht und `docs/progress.json`, `docs/00-PROGRESS.md`, `docs/coordination.json` ergänzen. `implementation_plan.md` nur um Status/Evidenz und tatsächliche Änderungen erweitern. Master nur bei Architektur-/Schnittstellenänderungen und präzisierten Beleggrenzen ergänzen. Kompakte Rückmeldung: Paket-ID, Eigentümer/Agent/Modell, Eingangsrevision, Änderungen, tatsächlicher Befehl, bestanden/fehlgeschlagen/übersprungen, Evidenzpfade, verbleibender Blocker und nächstes Paket. Alte Messungen als historische Werte erhalten. `full_loop_accepted=false` bleibt bestehen, bis die vereinbarten Ausführungs-/Feedbackabnahmen nachgewiesen sind.


<a id="vm-current-acceptance"></a>
## Aktuelle VM-Abnahme und Wiederholungsvermeidung

### 1. Laufstand und spezialisierte Zuständigkeiten
ARGON verwendet die bestehenden Claims und Spezialisten; keine neue pauschale Build-/Auditserie. Core-Skill ist Einstieg, kein separater laufender Agent. Framework-Spezialist prüft native Bindungen und Python/Rust/MCP; Knowledge-Spezialist Quellen und Writer; Ops/GCP-Spezialist ausschließlich zugewiesene VM-Prüfung; unabhängiger Reviewer bewertet Ergebnisse, ohne Code zu verändern. W1 bleibt bei Copilot. Früher blockierte Ausführung nicht über einen anderen Agenten umgehen.

Pro Prüfung: Zeitpunkt, Commit plus Dirty-Patch-Digest, tatsächlicher Pfad/Symbol, Input-ID, Output/Evidenz, PASS/FAIL/BLOCKED/UNKNOWN und Owner im vorhandenen Progress. Die folgenden Pfade stammen aus vorhandenen Artefakten und müssen live bestätigt werden; historische Snapshots nicht als aktuellen Status ausgeben.

### 2. Konkrete VM-Prüfmatrix

| Prüfschritt | Tatsächlicher Prüfpunkt | Erforderlicher Nachweis |
|---|---|---|
| V01 Ziel und Version | `config/gcp-targets.json.runtime`; tatsächlich geladene systemd-Unit, ExecStart, WorkingDirectory, Drop-ins, EnvironmentFile ohne Secrets | Richtige VM/Projekt; `/proc/<PID>/exe`-Hash gegen installierte Binary und zugehörigen Quell-/Paketdigest. Python-Skriptpfade und Interpreter ebenfalls vergleichen. Neu installiert ist nicht automatisch neu gestartet. |
| V02 Ausgeschlossene Dienste | `shadow-stage3-5-verifier.service` steht im alten Telemetrieartefakt mit `shadow_stage3_to_5_verifier.py`; außerdem die drei übrigen ausgeschlossenen Helfer aus diesem Dokument | Aktuellen Prozess und Unitpfad lesend prüfen, Widerspruch an Lead melden. Keine blinde Fortsetzung/Neustart des ausgeschlossenen Helfers; keine eigenmächtige Abschaltung fremder Jobs. |
| V03 Missionsbindung | `shadow-rust-controller.service` zeigt historisch `--package .../cetus_clmm`; `main.rs`, `search_planner`, `scheduler`, Python/MCP-Aufrufer | An kontrollierter Nicht-Cetus-Referenz verfolgen, ob Mission wirklich Paket/Modul/Funktion/Version/Objekte/Property bestimmt oder am festen Startpaket hängen bleibt. Argumentexistenz allein ist kein Fehlerbeweis. |
| V04 Vollständige Steuerung | `mcp_server.py` -> tatsächlicher Python-Workflow/`real_framework_runner.py` -> Controller/native Tools; `multi_protocol_aggregator`, `dual_graph`, `trigger_engine`, `scheduler_mmode` | Aufrufbeleg und echte Ein-/Ausgabe je benötigter Funktion; Root-Crates, Controller, native Movy-Crates und Adapter getrennt. Kein Ersatzrunner nur für einen grünen Test. Alle relevanten Module im vorhandenen Inventar berücksichtigen, nicht nur drei Adapter. |
| V05 Movy-Verträge | Installierter Checkout/Binary; die acht oben genannten CLI-Pfade | Unterstützung/Flags zuerst anhand konkreter Version prüfen. Eigene Backend-/Zustandsbeschaffung von PARALLAX trennen. Objektmapping, Checkpoint, Seed, Modul und Property bis zum tatsächlichen Executor verfolgen; kontrollierte Tests nur im zugewiesenen Scope. |
| V06 Prover und andere Frameworks | PropertySpec-Ausgabe -> Zielmodul/Dependencies -> sui-prover/Boogie; Revela pro Modul; MoveScanner/Skry Fakten; Knowdit/ReX/ItyFuzz und CVLM | Versionsgebundener echter Aufruf und parsebare Ausgabe je benötigtem Tool. Fehlende Tools ehrlich markieren. `--help` oder Verzeichnisexistenz belegt keine Verifikationsfähigkeit; keine unabhängigen Zeugen aus zwei Solvern ableiten. |
| V07 SMT-Verbrauch | Vorhandenes Artefakt: `smt_queue` 512 Dateien, jüngste ca. 4,7 Stunden alt | Zwei begrenzte zeitversetzte Zustandsproben und vorhandene Logs: welcher Producer, welcher Consumer, tatsächliche Entnahme/Antwort/Ablage, Warteschlangenalter und Timeout. Volle Queue bedeutet nicht automatisch Stillstand. Keine Queue leeren, um Fortschritt vorzutäuschen. Bereits getesteten BV256-Fix nur gegen eingesetzte Version abgleichen. |
| V08 Graphwissen | Fünf fachliche Stores, Kuzu-CPG/Graphnosis, Ubuntu-Neo4j, DualGraph und echte Abfragen | Stabile IDs, Typen/Kantenrichtung/Provenienz sowie eine konkrete Wissensantwort, die Property/Missionsauswahl verändert. Dateihash-Gleichheit belegt weder DB-Kompatibilität noch aktive Nutzung. Karten, 4D-Kontext und MAP-Deskriptoren getrennt. |
| V09 Erfahrung | Sophia/Cognee/PUMA; `storage_router`, Feedback-Aufrufer, zuständiger Writer | Ergebnis -> persistenter Write -> Readback -> isolierter Reload -> nachvollziehbare nächste Auswahl; Versionswechsel invalidiert veraltete Ablehnung. Referenzlauf mit manuell geschriebenem Feedback beweist allein nicht automatischen Produktionsrücklauf. |
| V10 Cloud-/Edge-Sync | `cluster_coordinator` -> `sync_pc_jetson_memory.py`; Caller für BQ-Export/Delta-Replay; BQ/Spanner/GCS nur laut aktueller Konfiguration | Tatsächlicher Trigger, bestätigte IDs/Quellrevision und Readback. Jetson-SSH derzeit ungeklärt, Neo4j-Test übersprungen: getrennte Blocker. Jetson-only-Skripte/Stores nicht durch leere Kopien ersetzen; keine zweite Migration. |
| V11 Telemetrie und Ressourcen | Exporter `:9101/metrics`, Prozess/Logs und tatsächliche Outputdateien; `eval.json*` konkreter Producer/Schema/Run-ID; Watchdog | Falsches CVLM-grün und unvollständige Zielzählung gegen aktuellen Stand nachprüfen. Zwei Proben von Zähler UND Dateialter/Prozessstatus korrelieren. Historische Belobog-Metrik nicht als Movy-Nachweis umetikettieren. CPU/RAM/SSD, Fehler und Kosten soweit messbar; 41-GB-Bereinigung laut neuem Paketstatus nicht erneut ausführen. |
| V12 CI und Gesamturteil | Vorhandene Codespaces-/DevOps-Läufe und eingefrorene Diffs | Getestete SHA/Patch muss dem freizugebenden Stand entsprechen. Baseline, Graph/Property und persistente Erfahrung mit kontrolliertem Positiv-/Negativfall vergleichen. Bestehende Artefakte ergänzen; unzugängliche Geräte und fehlende Tools bleiben sichtbar. |

### 3. Build-Entscheidung und nächste Übergabe
Vor jedem Cargo-Aufruf Quelländerung, betroffene Pakete, Toolchain/Lockfile/Features und bereits vorhandenen passenden Testbeleg prüfen. Bei unverändertem Paket und passendem Beleg Ergebnis wiederverwenden. Bei notwendiger Änderung nur betroffene Pakete/Tests, einen Build-Owner und kompatiblen bestehenden Cache verwenden; keinen neuen Vollbuild je Agent. Gesamtrebuild nur bei begründetem Toolchain-/ABI-/Featurewechsel oder konkretem Fehler. Keine gemeinsam mutierten Quellen während des Builds.

Aktueller Paketstand in Coordination meldet BV256 fünf Tests bestanden, FS/CA-Fixes Lead-verifiziert und Exporter/Abhängigkeits-/Speicherreparaturen auf VM angewendet; Controller Phase8b wartet laut Eintrag noch auf Release-Cutover. Diese Angaben vor Handlung frisch abgleichen. Nächste Rückmeldung: welche V-Prüfung belegt ist, erster fehlerhafter Übergang, genaue Reparaturzuständigkeit und noch benötigte Abnahme. Keine Behauptung eines vollständigen Betriebs aus bloß aktiven Diensten.
