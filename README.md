# Project SHADOW: Sui Move Autonomous Formal Verification & Bug Bounty Engine

**Vollständiger Arbeitsvertrag:** [Architektur und Capability-Abnahmen](implementation_plan.md#complete-architecture-contract); maschinenlesbar `config/system-contracts.json#/architecture_acceptance_contract`. Vor Paketstart Caller, konkrete Umgebung, gewählte Capability-IDs und erwarteten Nachweis benennen; Hauptagent prüft den Rücklauf.


<!-- SHADOW-SINGLE-DISPATCH BEGIN -->
**Vor der nächsten Ausführung:** [Gemeinsamer aktueller Auftrag](docs/00-EDITOR-HANDOFF.md#current-dispatch) und `docs/coordination.json#/current_execution`. Dieses Dokument behält seine Fachrolle; ältere Statusangaben/Sofortaufträge sind keine separate aktive Arbeitsliste. Spezialisten lesen denselben Arbeitszeiger und melden Paketnachweise an den Hauptagenten.
<!-- SHADOW-SINGLE-DISPATCH END -->


<!-- SHADOW-CURRENT-VM-ROUTING BEGIN -->
**Aktueller Shadow-Core-/Spezialisten-Einstieg:** Desktop-Integrationscheckout `C:/Users/User/Desktop/Shadow1`; auf der VM den tatsächlichen Deploymentcheckout anhand aktiver Servicekonfiguration und config/gcp-targets.json verifizieren; vor Arbeit Progress und eigenen Coordination-Claim prüfen. Aktuelle VM-Prüfmatrix V01–V12: [VM-Handoff](docs/ANTIGRAVITY-VM-EXECUTION-HANDOFF-2026-11-17.md#vm-current-acceptance). Alte Compilerfehler/PIDs/Testzahlen darin sind historische Befunde. Vorhandene verifizierte Pakete übernehmen; Cargo nur bei relevanter Änderung/Fehler und mit einem Build-Owner. Ursprüngliche adaptive Architektur erhalten, keine feste Vierphasen-Pipeline. Eigene Tool-/Read-only-Grenzen gelten weiter. Ergebnisse mit Revision, tatsächlichem Aufrufer/I/O, Test und Restlücke in bestehendem Progress an Lead zurückmelden.
<!-- SHADOW-CURRENT-VM-ROUTING END -->


<!-- SHADOW-README-ROUTING BEGIN -->
## Architektur, Wiederherstellung und gemeinsamer Einstieg
SHADOW verbindet Domänenwissen/Recall, Invariantenplanung, native Framework-Ausführung und persistentes Feedback zur nächsten Auswahl. Rust-Controller, Root-Crates, Python/MCP und externe Frameworks gehören zusammen. Jetson, PC und Worker hatten unterschiedliche Rollen; historische Berichte beschreiben mehrere Konstellationen. Wiederherstellung und heutige Movy-Integration werden je Verbindung geprüft.

1. [Hub: Aufgabe finden](docs/00-NAVIGATION-HUB.md#task-routing).
2. [Master§48: Architektur/Quellen](docs/00-MASTER-ARCHITECTURE-PLAN.md#architecture-routing).
3. [Plan§31.9: Auftrag, Schnittstellen, Tests und Plattformen](implementation_plan.md#integration-contract).
4. [Progress](docs/progress.json), [Claims](docs/coordination.json), [Kommunikation](docs/00-AGENT-COMMUNICATION.md#agent-protocol).

Neue Chats laden [Handoff](docs/00-EDITOR-HANDOFF.md) und passende Quellabschnitte. Unteragenten verwenden die [Vorlage](implementation_plan.md#agent-work-order); Hauptagent prüft und integriert Ergebnisse. Ältere Leistungszahlen/Topologien/Diagramme unten sind Architektur-/Historieninhalt, kein heutiger Betriebsnachweis. Aktuelle Läufe benötigen datierte Evidenz/Progress. Wiki und Wissensindizes sind versionierte Projektionen, keine zweite Planung.

**V14-Recovery und stufenweise Prüfplanung:** [Plan §31.16](implementation_plan.md#v14-plan-review-and-recovery-integration-20261119). **Artefakte und Beweisgrenzen:** [artifacts/README.md](artifacts/README.md). Der Desktop enthält zusätzliche Archive, Gemini-Forschung, PDF-Extraktionen und Chatnotizen; diese werden zunächst als historische Quelleninventare behandelt und weder automatisch zusammengeführt noch hochgeladen.

**Gesamtsystem-/Archivabgleich:** [Cross-source architecture & recovery gap map](docs/reports/full-system-architecture-gap-and-recovery-map-2026-11-19.json) ergänzt V13/V14 um Git-Historie, Desktop-Archive, Speicher-/Cloud-Projektionen, Agenten-Governance und optionale neuronale Memory-Experimente – mit zeitlichen und evidenzbezogenen Grenzen.
**Entwicklungsstände:** Ursprüngliche Multi-Tier-Steuerung zuerst; SMT/Prover als Werkzeugrolle, historische4D-Bezeichnung und späterer KuzuL2-Layer getrennt zuordnen. Keine spätere Komponente als pauschale Voraussetzung des früheren Betriebs behandeln. Details: Implementierungsplan§31.9.3a.

Die Backup-README nennt [01: Framework-/Rust-Spezifikation](docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md), [02: Agenten-Memory/RAG](docs/02_ADK_RAG_AND_FOUNDRY_IQ_MEMORY_ARCHITECTURE.md) und [03: Domänenwissen/Kombinatorik](docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md) als technische Grundlagen. Gezielt passende Abschnitte verwenden; historische Befehle/Targets und Toolzählungen vor heutiger Nutzung prüfen. Vier Karten Program/State/Economic/Causal sind gesondert zu rekonstruieren.

Historische Wiederherstellung: [Dokument21](docs/21_SYSTEM_OPERATIONS_DISASTER_RECOVERY_AND_RESYNC_GUIDE.md#recovery-source-scope) erfasst100GB Daten-SSD,30GB VM1-Boot und35GB VM2-Boot sowie getrennte Spiegel. [DR-Prüfplan](implementation_plan.md#disaster-recovery-tests) statt Rückschluss aus der späteren großenVM verwenden.

**Wissensarchitektur:** Fünf fachliche Stores (Doku/Code/Laufzeit/Verifikation/Graph) werden über Storage-Router und mehrere Backends verbunden; sie sind keine L1/L2-Zählung. Failover, Mirroring und persistentes Cognee/Sophia-Feedback sind eigenständige Abnahmen: Master§48.2b / Plan§31.9.3d.

**Aktueller Prüfvorrang:** [Cloudarchiv/SteuerungsverbindungenCA1–CA4](implementation_plan.md#cloud-archive-priority): Missionrouting, fünfWissensspeicher, Graphschema und ehrlicheTelemetrie.97Archivdateien lokal vorhanden; vor neuen Plattformen tatsächliche Verbindungen prüfen. Das ist ein datierter Befund, keine aktuelle Betriebsfreigabe.

**AdaptiveMissionen:** Vorhandene30Klassen, Multi-Tier-Priorisierung, Versions-/Integrationskontext und fünfStrategie-UCB-Arme sind systemweiteVerträge; vorhandenePythonsteuerung weiterverfolgen. [PrüfungTB1–TB5](implementation_plan.md#triplet-bandit-contract), keine neue alternativeSuche voraussetzen.

[Quellen->CyberLake->fünfStores->Steuerung](implementation_plan.md#feed-lake-contract) und [saubereWorktrees/vergleichbareTestvarianten/Wiki](implementation_plan.md#worktree-experiments) sind verbindlichePrüfwege. VorhandeneDokumente ergänzen; realeRuns/Fehlerlogs mitCommit undArtefakt zurückmelden. NochgeplantePlattformanbindungen nichtalsaktiv ausweisen.

[Dok06Gesamtintegration](implementation_plan.md#cognitive-loop-06) und [Domänenwissen/JSONSeeds](implementation_plan.md#knowledge-seed-acceptance) verbinden die quellgemäßen Verantwortlichkeiten und Rückwege. VorhandeneKatalogeundImplementierungennutzen,Artefakt-/Gate-/Modellversionentrennen, realenRücklaufabnehmen.

**Korrektur Original06:** Erkenntnis/Ausführung/Vertrauen und Graph-/Gedächtnisvermittlung adaptiv umsetzen. Vier Cognitive-Namen waren eine abgeleitete Ansicht, keine Pflichtarchitektur. Deterministische Abfragen und Recall zuerst, Flash/Argon bei konkreter Lücke; Plan31.10.2. Keine zusätzlichen Modellläufe allein wegen Phasennamen.
<!-- SHADOW-README-ROUTING END -->


Aktueller gemeinsamer Stand für VS Code, Copilot, Antigravity und Codex: [Editor-Übergabe](docs/00-EDITOR-HANDOFF.md).

## Aktueller Arbeitsstand und gemeinsame Ausführung

Der Architekturtext beschreibt Ziele und historische Stände. Aktuell geprüfte Ergebnisse stehen in [docs/progress.json](docs/progress.json) und [docs/00-PROGRESS.md](docs/00-PROGRESS.md). Gemeinsame Aufgaben: [docs/coordination.json](docs/coordination.json), Ablauf: [docs/00-EXECUTION-AND-COORDINATION.md](docs/00-EXECUTION-AND-COORDINATION.md). Projekt-/Konten-/Bucket-Zuordnungen werden aus [config/gcp-targets.json](config/gcp-targets.json) gelesen.

Migration und Kostenabschluss: GitHub Copilot. Koordination/Index/CI: Codex. Aktiver Ausführungskern ist Movy; PARALLAX-Spezialfork, cvc5/Z3, Graphen und sämtliche Rust-Workspaces sind im Schnittstellenregister enthalten. Noch nicht belegte Laufzeitfunktionen gelten nicht als fertig.


**Offizielles Hauptverzeichnis & System-Index**
**Projektzuordnung:** `config/gcp-targets.json` | **Aktueller Arbeitszeiger:** `docs/coordination.json#/current_execution` | **Status:** `docs/progress.json`
**Architekturstatus:** historische Blueprints und aktuelle Betriebsnachweise strikt trennen; gültige Basis und offene V14-Prüfphasen siehe [Plan §31.16](implementation_plan.md#v14-plan-review-and-recovery-integration-20261119). Aktuell installierte VM-Binaries sind nicht automatisch die laufenden Prozesse; siehe datierten Progress.
**Kognitionszyklus:** Adaptive Verantwortlichkeiten Erkenntnis/Ausführung/Vertrauen mit Graph- und Gedächtnisvermittlung ([Plan §31.10](implementation_plan.md#cognitive-phase-contracts)).
**Letzter Strukturabgleich:** 2026-11-19 (ohne Runtime-Abnahme)

---

## 1. Einleitung

### 1.1 Leitgedanke
Project SHADOW realisiert eine autonome, mathematisch fundierte Sicherheits-, Analyse- und Verifikations-Engine für Sui Move Smart Contracts und DeFi-Protokolle. Der Leitgedanke ist die vollständige Elimination manueller Heuristiken und unbewiesener Hypothesen durch die formale Kopplung deterministischer Programmverifikation (SMT-Löser, Datalog-Fakten, MSL-Spezifikationen) mit zustandsbehaftetem Concolic Fuzzing und adaptiven Wissensgraphen.

### 1.2 Zweck
Zweck des Systems ist die kontinuierliche, vollautomatische Identifikation, Isolierung, Falsifikation und PoC-Synthese von kritischen Zero-Day-Schwachstellen, logischen Invarianten-Brüchen, Flashloan-Arbitrage-Kaskaden und Rundungs-/Tick-Desynchronisationen in produktiven Sui DeFi-Protokollen (u. a. Cetus CLMM, NAVI Prime, Scallop, Suilend, DeepBook v3, Bluefin, Turbos). Jeder bestätigte Fund muss einen realen Exploit-Pfad aufweisen und strengen mathematischen Vertrauensgrenzen genügen.

### 1.3 Kontext
Project SHADOW operiert über eine integrierte Multi-Tier-Infrastruktur:
- **L1 RAM-Disk & Episodic Memory:** `/dev/shm` Zero-Copy Ringbuffer, Sophia III SQLite und Graphnosis (`.gai`); aktuelle Latenz, Speicherbedarf und Tokenwirkung benötigen datierte Messungen.
- **L2 Embedded CPG / CFG Engine:** KùzuDB v0.11.3 (450 MB Buffer Pool, `< 5 ms` Cypher-Latenz, **180.5x Multi-Hop Speedup** vs. Neo4j, **8 deterministische Datalog-Kantentypen**).
- **L3 Master Graph & ECL:** Neo4j 5.26.32 (`bolt://127.0.0.1:7687`, 373.740 Nodes) gekoppelt mit Cognee ECL (Extract-Cognify-Load Feedback Engine zur UCB1-Bandit-Anpassung).
- **Cloud Spanner Enterprise Graph:** Zielkonfiguration über `config/gcp-targets.json` (`shadow-511912`), Instanz `shadow1`, Property Graph `ShadowUnifiedGraph`.
- **BigQuery AI Planetary Lake:** Zielprojekt `shadow-511912` (`europe-west3`), Datasets gemäß `config/gcp-targets.json` / `docs/progress.json`.
- **Mainnet Fork Transport:** PARALLAX / `sui-fork-real` reine HTTP/2 Tonic gRPC Ports `:9002` (Checkpoint 339738000) und `:9005` (Checkpoint 341905794) sowie Pyth Hermes Pull-Oracle Integration.

### 1.4 Kernaussagen
1. **Zero-Belobog Doktrin:** Die aktive Ausführungsrichtlinie schließt Belobog aus (`wir nutzen belobog nicht mehr, wir lassen belobog erstmal raus`). Die gesamte aktive Ausführung erfolgt über **Movy v0.0.4 Sovereign Core (20 Crates & alle CLI-Subcommands)** und **8 orthogonale Verifikationsframeworks**.
2. **Adaptiver Closed-Loop:** Signal, deterministischer Graph-/Code-/Recallabruf, vorhandene oder gezielt ergänzte PropertySpec, benötigte Backends und evidenzgebundenes Feedback verbinden Erkenntnis, Ausführung und Vertrauen. Übergaben richten sich nach Trigger und Ergebnis; Modellaufrufe erfolgen bei konkreter semantischer Lücke. Tatsächliche Rückwege zu Scheduler und Speichern brauchen Caller-/I/O-Nachweise ([Plan §31.10](implementation_plan.md#cognitive-phase-contracts)).
3. **4-Stufen Anti-False-Positive Pipeline:** Die Akzeptanz eines Findings verlangt `Gate A` (Target Isolation) $\to$ `Gate B` (Bayesian Two-Witness Precision $\ge 93,46\%$) $\to$ `Gate D` (Circuit Breaker & Anti-Loop) $\to$ `Gate C` (PARALLAX Fork Net Extraction $> \$100$). Diagnose, Recall und Negativtests benötigen keine erfolgreiche Finding-Akzeptanz; ihre Ergebnisse bleiben entsprechend klassifiziert und sind keine bestätigten Findings.
4. **Pyth Hermes 4-Step Pull-Oracle PTB Prefix:** Vor jedem DeFi-Aufruf wird die kanonische Sequenz `parse_and_verify` $\to$ `create_price_infos_hot_potato` $\to$ `update_single_price_feed` $\to$ `destroy` injiziert, um `ENOT_FRESH`-Abbrüche zu verhindern.
5. **Zero-Copy Memory Mapping:** Snapshots (`env.bin`, 2.0 GB `checkpoint_full`) werden via `memmap2` im RAM gehalten, deren tatsächliche Eignung und Lock-Verhalten je Backend geprüft werden müssen.

### 1.5 Zusammenhängende Dokumente
- [00-NAVIGATION-HUB.md](file:///C:/Users/User/Desktop/Shadow1/00-NAVIGATION-HUB.md): Der primäre Einstiegspunkt für Entwickler und Agenten mit Systemkarten und Quellcode-Links.
- [AGENTS.md](file:///C:/Users/User/Desktop/Shadow1/AGENTS.md): Leitdirektiven, Rollendefinitionen und Verhaltensregeln für den Multi-Agenten-Verbund.
- [GEMINI.md](file:///C:/Users/User/Desktop/Shadow1/GEMINI.md): Spezifische Anweisungen und Kontextanker für Gemini CLI und Antigravity IDE.
- [CLAUDE.md](file:///C:/Users/User/Desktop/Shadow1/CLAUDE.md): Arbeitsrichtlinien für Claude und ausführende Subagenten.
- [.agents/skills/](file:///C:/Users/User/Desktop/Shadow1/.agents/skills): Aktive Workspace-Skills (`shadow-core-verification`, `shadow-framework-engineer`, `shadow-evidence-reviewer`, `shadow-indexer`).
- [docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md](file:///C:/Users/User/Desktop/Shadow1/docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md): Technische Spezifikation aller Verifikationsframeworks und IPC-Schnittstellen.
- [docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md](file:///C:/Users/User/Desktop/Shadow1/docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md): Reale Sui Move Schwachstellendatenbank (MVD v3.0, 30 Defektklassen und versionierter Domänenkatalog; [Katalogabgleich §31.10.8](implementation_plan.md#knowledge-seed-acceptance)).
- [docs/graph docs und chainszugänge immer prüfen/report_graphs_spanner_pipelines.md](file:///C:/Users/User/Desktop/Shadow1/docs/graph%20docs%20und%20chainszug%C3%A4nge%20immer%20pr%C3%BCfen/report_graphs_spanner_pipelines.md): Forensischer Bestandsbericht über Spanner, BigQuery, Kùzu L2 und Master-VM Telemetrie.
- [docs/graph docs und chainszugänge immer prüfen/COMPLETE_CRATES_PARALLAX_PYTH_AND_PIPELINE_DEBUG_PLAN.md](file:///C:/Users/User/Desktop/Shadow1/docs/graph%20docs%20und%20chainszug%C3%A4nge%20immer%20pr%C3%BCfen/COMPLETE_CRATES_PARALLAX_PYTH_AND_PIPELINE_DEBUG_PLAN.md): Detailplan für Rust-Crates, gRPC, Checkpoints und Pyth Pull-Oracle.

---

## 2. Paragraphen-Strukturbaum (Line-Calibrated)

| Paragraph | Zeilenbereich | Thema & Kernaussage |
| :--- | :---: | :--- |
| **§1.0** | `Zeilen 1–25` | **Metadaten & Projektstatus:** GCP-Projekt, Doktrin & Workspace-Identität. |
| **§1.1–1.5**| `Zeilen 27–75` | **Einleitung:** Leitgedanke, Zweck, Kontext, Kernaussagen & Zusammenhängende Dokumente. |
| **§2.0** | `Zeilen 77–100` | **Paragraphen-Strukturbaum:** Zeilenkalibrierte Navigations-Matrix des Hauptdokuments. |
| **§3.0** | `Zeilen 102–155` | **Das Verifikations-Ökosystem:** Movy Sovereign Core + 8 orthogonale Frameworks. |
| **§4.0** | `Abschnitt 4` | **Der Kognitionszyklus:** Adaptive Verantwortlichkeiten und evidenzgebundener Rücklauf. |
| **§5.0** | `Zeilen 207–245` | **Anti-FP Pipeline & Mathematische Modelle:** Gate A..D, Bayes $\ge 93,46\%$, Discounted UCB1. |
| **§6.0** | `Zeilen 247–290` | **Multi-Tier Speicher- & Graph-Architektur:** L1..L3, Cloud Spanner & BigQuery AI. |
| **§7.0** | `Zeilen 292–330` | **Pyth Hermes Pull-Oracle & PARALLAX Fork:** 4-Stufen PTB Prefix & gRPC v2. |
| **§8.0** | `Zeilen 332–375` | **Quellcode-Verzeichnisstruktur & Rust Workspace:** Crates, Controller & Module. |
| **§9.0** | `Zeilen 377–415` | **Schnellstart & Ausführungsbefehle:** Lokale Triage, Fork-Tests & Telemetrie. |

---

## 3. Das Verifikations-Ökosystem (Movy Sovereign Core + 8 Frameworks)

Die Verifikation stützt sich auf Movy v0.0.4 als sovereignen Ausführungskern, ergänzt um 8 unabhängige Analyse- und Beweissysteme:

1. **Movy v0.0.4 Sovereign Core (`/usr/local/bin/movy` + `crates_movy_adapted/`):**
   - 20 native interne Crates + 7 Erweiterungsadapter (`movy_adapter_flash`, `movy_adapter_sequence`, `movy_adapter_dof`, `movy_adapter_smt`, `movy_adapter_oracles`, `movy_adapter_graph`, `movy_adapter_orchestrator`).
   - Volle CLI-Funktionalität: `movy sui fuzz`, `movy sui test`, `movy sui fuzz-one --trace`, `movy sui replay-seed --trace`, `movy sui static-analysis`, `movy analysis export-repo-info`, `call-graph`, `type-graph`.
   - Direkte PTB PoC-Validierung mit Net Extraction $> \$100$ und Zero-Abort Garantie.
2. **Asymptotic `sui-prover` v1.5.3 + Boogie v3.5.8:**
   - Bytecode-Verifikation mit MSL-Spezifikationen (`#[ext(spec(prove))]`), Invarianten- und Abort-Bedingungen.
3. **Certora `cvlm` (`cvl-move-proto`):**
   - Übersetzung von Move-Bytecode in formale Horn-Clauses und Invarianten-Zufriedenheitsbäume.
4. **Dual-Solver 256-Bit `QF_BV` SMT Racer (`cvc5 1.4.2` + `Z3 4.11.2/4.13.4`):**
   - Löst Pfadbedingungen aus Movy TreeTracer mit ~10 Hz; Theorie-Simplifikations-Guard verhindert cvc5-Abbrüche.
5. **`Revela` Decompiler:**
   - Rekonstruiert High-Level AST und Stackless CFGs aus Raw Bytecode für $V_1 \to V_n$ Upgrade-Analysen.
6. **`MoveScanner`:**
   - Statische Template-Erkennung für 12 kanonische Sicherheitsmuster (`CAP-01..TIME-12`).
7. **`Skry` Datalog:**
   - Extrahiert über 1.420 relationale Bytecode-Fakten und speist die 8 deterministischen strukturellen Kantentypen in Kùzu L2 ein.
8. **`Knowdit` / ReX / ItyFuzz:**
   - Semantische Wissensgraphen und zustandsbehaftetes Multi-Contract Suffix-Chaining.
9. **`PARALLAX / sui-fork-real`:**
   - Reine HTTP/2 Tonic gRPC Ports `:9002` (CP 339738000) und `:9005` (CP 341905794) mit hydratisiertem State.

---

## 4. Der adaptive geschlossene Kognitionszyklus

Erkenntnis, Ausführung und Vertrauen sind Verantwortlichkeiten gemäß [Plan §31.10.2](implementation_plan.md#cognitive-phase-contracts). Graphen und Gedächtnis vermitteln zwischen ihnen. Die früheren vier Cognitive-Namen sind eine abgeleitete Arbeitsansicht und erzwingen weder eine Reihenfolge noch zusätzliche Modell- oder Frameworkläufe. Vorhandene Spezifikationen und deterministischen Recall zuerst nutzen; nur fehlende Semantik gezielt ergänzen. Die Grafik zeigt Übergaben, keinen seriellen Pflichtlauf.

```mermaid
flowchart TD
    Signal["Signal / Widerspruch / Upgrade / Stagnation"] --> Recall["Deterministischer Graph-, Code- und Recallabruf"]
    Recall --> Erkenntnis["Erkenntnis: Hypothese und vorhandene PropertySpec"]
    Erkenntnis -->|"Semantische Lücke: gezielte Ergänzung"| Modell["Geeigneter KI-Worker; bei Bedarf Eskalation"]
    Modell --> Erkenntnis
    Erkenntnis -->|"Benötigter Verifikationsauftrag"| Ausfuehrung["Ausführung: ausgewählte Movy-/Analyse-/Prover-/Replay-Backends"]
    Ausfuehrung --> Vertrauen["Vertrauen: Herkunft, Version, Annahmen und Gegenbelege"]
    Vertrauen -->|"Finding-Akzeptanz"| Gates["Gate A -> B >= 93.46% -> D -> C > $100"]
    Vertrauen -->|"Diagnose / Negativtest / offenes Ergebnis"| Feedback["Klassifizierte Evidenz in Graph, Erfahrung und Strategie"]
    Gates --> Feedback
    Feedback --> Recall
```

---

## 5. Anti-False-Positive Pipeline & Mathematische Modelle

### 5.1 Die 4 Validierungs-Gates
- **Gate A (Target Isolation):** Quarantäniert Mock-, Canary- und Testpakete (`packages/*_mock`). Blockiert nicht-sicherheitsrelevante Compiler-Lints.
- **Gate B (Bayesian Two-Witness Precision):** Verlangt zwei mathematisch unabhängige Zeugen (z. B. Movy PTB Trace + Skry/cvc5 SAT-Beweis).
  $$P(V \mid E_1 \land E_2) = \frac{0{,}15 \cdot 0{,}81}{0{,}15 \cdot 0{,}81 + 0{,}85 \cdot 0{,}01} = \mathbf{93{,}4615\%} \ge 93{,}46\%$$
- **Gate D (Live Circuit Breaker & Anti-Loop):** Überwacht den Invariantendrift $I_{\text{drift}} = \sum_k |v_k^{(t)} - v_k^{(t-1)}|$. Stagnation über 3 Zyklen erzwingt eine Neugewichtung im Scheduler.
- **Gate C (PARALLAX Fork Execution):** Dispatched die PTB auf `:9002`/`:9005` mit Net Extraction Delta $E_{\text{anom}} = \Delta \text{Balance} - \text{GasCost} > \$100{,}00$ und Status `SUCCESS`.

### 5.2 Discounted UCB1 Scheduler ($\gamma = 0{,}95$)
Dynamische Zuweisung der Verifikationsarme unter Zeitabzinsung und $15\%$ Explorationsreserve ($\epsilon_{\text{explore}} = 0{,}15$):
$$N_a(\gamma, t) = \sum_{s=1}^t \gamma^{t-s}\mathbb{I}(A_s = a), \qquad \bar{X}_a(\gamma, t) = \frac{1}{N_a(\gamma, t)}\sum_{s=1}^t \gamma^{t-s} R_s \mathbb{I}(A_s = a)$$
Cognee ECL bestraft Falsch-Positive mit einer direkten Reduktion $\Delta \text{UCB1} \in [-0{,}15, -0{,}40]$.

---

## 6. Multi-Tier Speicher- & Graph-Architektur

1. **L1 RAM / SQLite / `.gai`:** `/dev/shm` IPC, Sophia III SQLite (`< 0.2 ms`), Graphnosis `.gai` Dual-Graph Engramme (`< 120 MB` RAM).
2. **L2 Embedded CPG / CFG:** KùzuDB v0.11.3 mit CSR-Spaltenspeicherung, **180.5x Multi-Hop Speedup**, **8 Datalog-Kantentypen** (`writes_shared`, `reads_feed`, `guards`, `upgraded_from`, `pinned_to`, `takes_cap`, `checks_sender`, `wraps_object`).
3. **L3 Master Graph:** Neo4j 5.26.32 (`:7687`, 373.740 Nodes) + Cognee ECL UCB1 Feedback.
4. **Cloud Spanner:** Instanz `shadow1`, Property Graph `ShadowUnifiedGraph` (gemäß `config/gcp-targets.json`).
5. **BigQuery AI:** Projekt `shadow-511912`, Dataset gemäß `config/gcp-targets.json` (`docs/progress.json` für aktuelle Zeilenzahlen).

---

## 7. Pyth Hermes Pull-Oracle & PARALLAX Fork

### 7.1 Das 4-Stufen Pull-Oracle Prefix
Sui erfordert frische Preis-Updates im selben PTB:
1. `wormhole::vaa::parse_and_verify(&wormhole_state, vaa_bytes, &clock)`
2. `pyth::pyth::create_price_infos_hot_potato(&pyth_state, verified_vaas, &clock)`
3. `pyth::pyth::update_single_price_feed(&pyth_state, price_info_hot_potato, &mut price_info_object, fee_coin, &clock)`
4. `pyth::price_info::destroy(price_info_hot_potato)`

### 7.2 Verifizierte Mainnet Adressen
- **Pyth Package:** `0x04442ec1e516bc471675184913642532130c3033b5a3a293b16a5069799b78ab`
- **Pyth State:** `0x1f9310238ee9298fb703c3419030b35b22bb1cc37113e3bb5007b29eb24415bc`
- **Wormhole State:** `0xaeab97f96cf9877fb288301533135f1b2714774155d2b173895637742fa662cf`
- **Clock Object:** `0x0000000000000000000000000000000000000000000000000000000000000006`

---

## 8. Quellcode-Verzeichnisstruktur

```
C:\Users\User\Desktop\Shadow1
├── rust_controller/              # High-Performance Controller
│   ├── Cargo.toml                # Dependencies (z3, tonic, prost, memmap2)
│   └── src/
│       ├── main.rs               # Orchestrator & UCB1 Dispatch Loop
│       ├── parallax_fork.rs      # HTTP/2 Tonic gRPC (:9002/:9005) Client
│       ├── framework_adapters.rs # Adapter für Movy, Prover, cvlm, SMT
│       ├── property_spec.rs      # 7-Artefakt PropertySpec Compiler
│       └── storage_router.rs     # Multi-Tier Sync (L1->L3, Spanner, BQ)
│
├── crates_movy_adapted/          # 7 Spezialisierte Movy-Adapter
│   ├── movy_adapter_flash/       # 5 Flashloan-Venues & Pyth Hermes Prefix
│   ├── movy_adapter_sequence/    # PTB Sequenz- & Hot-Potato Mutatoren
│   ├── movy_adapter_smt/         # cvc5 / Z3 256-Bit QF_BV SMT Racer
│   └── movy_adapter_graph/       # KùzuDB L2 CPG Traversierung
│
├── crates/                       # Root Workspace Crates
│   ├── campaign-controller/      # 9-Zustands Markov-System
│   ├── property-backends/        # VmExecutionCascadePipeline
│   └── validators/               # AntiFp5StageGateReport (7 Regeln)
│
├── agents/                       # Autonome KI-Agenten
│   ├── domain-curator/           # MVD v3.0 & versionierter Domänenkatalog
│   ├── framework-specialist/     # Tool-Output & Vacuous Proof Diagnose
│   ├── maintenance/              # Harness-Reparatur & STALE Kaskaden
│   ├── planner/                  # 4D Triplet Kampagnen-Planer
│   ├── skeptic/                  # Adversarial Zweit-Zeuge & Anti-FP Falsifikator
│   └── specification-author/     # MSL Specs & Movy Invarianten-Harness
│
└── docs/                         # Vollständige Architektur-Dokumentation
    ├── 00-NAVIGATION-HUB.md      # Primäre Navigationszentrale
    └── graph docs und chainszugänge immer prüfen/ # Neue kanonische Berichte
```

---

## 9. Schnellstart & Wichtigste Befehle

### 9.0 Azure DevOps: begrenzte CI-Basis

Die lokale `azure-pipelines.yml` kompiliert den Root-Workspace ohne den
Belobog-Adapter sowie den separaten Rust-Controller. Sie führt ausgewählte
Graph-, synthetische Controller- und Python-Schema-Tests aus; sie testet weder alle Controller-Module
noch externe Frameworks. Der Clippy-Schritt ist derzeit nur ein Hinweis.
Movy-Adapter im Verzeichnis `crates_movy_adapted` sind noch nicht Bestandteil
der Pipeline.

Die Report-Stufe veröffentlicht die einzelnen Rust-, Python- und
Infrastruktur-Stufenergebnisse als `stage-summary`-Artefakt. Sie schreibt
nicht nach Cosmos DB und berechnet keinen Fortschritt oder Regressionsstatus.
Pipeline und Artefakt müssen in Azure DevOps nach Bereitstellung noch
verifiziert werden.

Die nachfolgenden historischen Befehle sind keine Freigabe zur Ausführung:
Zieltests benötigen insbesondere einen autorisierten, gepinnten Scope,
menschliche Freigabe und unabhängig verifizierte Netzisolation. Keine
Live-Mainnet- oder öffentlichen Testnet-Zugriffe ausführen.

### 9.1 Lokale Invarianten-Prüfung & Status
```powershell
cargo check --manifest-path rust_controller/Cargo.toml
cargo test --manifest-path rust_controller/Cargo.toml
```

### 9.2 Movy v0.0.4 Sovereign Fuzzing
```powershell
movy sui fuzz -l packages/cetus_clmm -r quicknode,none,https://fullnode.mainnet.sui.io:443 -g --graphql-deployment https://graphql.mainnet.sui.io/graphql --checkpoint 341905794 --epoch 1304 --epoch-ms 1730500000000 --onchains --objects
```

### 9.3 PoC Seed Replay mit TreeTracer Trace
```powershell
movy sui replay-seed --trace --seed-file /mnt/disks/shadow-data/movy_runs/cetus/crashes/seed_001.bin
```

---

## 10. Aktueller Betriebszustand & Navigation
- **Aktueller Status & Berichte:** Maßgebliche laufende Werte und Teststände liegen in [`docs/progress.json`](file:///C:/Users/User/Desktop/Shadow1/docs/progress.json), [`docs/00-EDITOR-HANDOFF.md`](file:///C:/Users/User/Desktop/Shadow1/docs/00-EDITOR-HANDOFF.md) und den datierten Berichten unter `docs/reports/`.
- **Workspace-Skills:** Selektive Skills unter `.agents/skills/` (`shadow-core-verification`, `shadow-framework-engineer`, `shadow-evidence-reviewer`, `shadow-indexer`) sowie `.agents/skills.json`.

*Für alle operativen Workflows und Verweise konsultiere [00-NAVIGATION-HUB.md](file:///C:/Users/User/Desktop/Shadow1/00-NAVIGATION-HUB.md).*
