<!-- SHADOW-CENTRAL-KNOWLEDGE-20261124 -->
**Zentrale Wissens-/Graphschicht und gemeinsamer Agentenzugriff:** [Implementierungsplan §31.17.15](implementation_plan.md#central-knowledge-and-development-plane-20261124) führt Neo4j/weitere Alternativen, wenig maßgebliche Speicher, Code-/Datenflussabfragen, Foundry-Suche sowie Dev/CI/Staging/Produktion zusammen. Das ist ein Architekturvertrag; aktueller Ausführungsstand bleibt bei coordination/progress.
<!-- /SHADOW-CENTRAL-KNOWLEDGE-20261124 -->

# Project SHADOW: Sui Move Autonomous Formal Verification & Bug Bounty Engine

## Für Agenten: Einstieg

- **Baseline:** [Master §49 (`#master-synthesis-20261121`)](docs/00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121) (verifiziert 21.11.2026). Keine erneuten Gesamt-Audits — nur den §-Teil lesen, den das aktuelle Paket benötigt; bereits verifizierte Fakten nicht neu prüfen.
- **Einziger Auftragszeiger:** `docs/coordination.json#/current_execution` (dazu [Hub `#task-routing`](docs/00-NAVIGATION-HUB.md#task-routing), [Editor-Handoff `#current-dispatch`](docs/00-EDITOR-HANDOFF.md#current-dispatch) und [AGENTS.md](AGENTS.md)).
- **Worktrees & VM:** Desktop `C:/Users/User/Desktop/Shadow1` (`feat/movy-01-06-integration`) und `C:/Users/User/Desktop/Shadow1-main` (`main`); VM `shadow-control` gemäß [config/gcp-targets.json](config/gcp-targets.json).
- **Arbeitsschleife (EXECUTION-FIRST-20261121):** Nächstes Paket `PKG-xx` aus `docs/coordination.json#/current_execution` claimen (Single-Writer) → Code lesen (Wiederverwendung vor Neubau) → implementieren → lokale Tests → auf `shadow-control` (ein Build-Owner) bauen/testen → Canary-Deploy mit Backup + Neustart NUR des betroffenen `shadow-*`-Service + Readback/Wirkung → knapper Nachweis in `docs/progress.json` → nächstes Paket. Diagnose nur bei Test-/Deploy-Fehler, begrenzt auf die betroffene Komponente.
- **Schichten & Sperren:** Python = Kognition/Graph/Gedächtnis/UCB-Auswahl (`src/sui_audit_workflow/`, `edge_memory/`, `scripts/`); Rust/Movy v0.0.4 = Ausführung (`external_frameworks/movy`, schlanker `rust_controller/`). Framework-Ergebnisse müssen über Writer → Leser → Wirkung die nächste Entscheidung beeinflussen. **Vorab-Freigabe `PKG-01..PKG-12`:** Repo-Code, VM-Builds/-Tests, Backup+Rollback-Deploy und Neustart betroffener `shadow-*`-Services. **Verboten:** DB-/Korpus-/Evidenz-Resets oder -Löschungen, Mainnet-/öffentliche Transaktionen, Credential-/Gateway-/ACL-Änderungen, neue Rust-Crates/Module ohne realen Aufrufer + Test ([Rust-Crate-Sperre §49.7.1](docs/00-MASTER-ARCHITECTURE-PLAN.md#ms-20261121-crate-rationalization)).
- **Evidenz & Referenzen:** `E1` (Hinweis), `E2` (2-Zeugen-Techniknachweis) und `E3` (ungepatchter Mainnet-Fork-Replay `> $100`) strikt trennen; defensive verantwortungsvolle Meldung; [Wiederherstellungsvertrag A–J](implementation_plan.md#restoration-evidence-contract), [UCB-/Framework-Prüfverfahren](implementation_plan.md#antigravity-bugmeldung-ucb-korrektheit--koordinierte-framework-auswahl), [artifacts/README.md](artifacts/README.md).

## Aktueller Arbeitsstand und gemeinsame Ausführung

Architektur-Baseline ist [Master §49](docs/00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121). Aktuell geprüfte Ergebnisse und Abnahmen stehen in [docs/progress.json](docs/progress.json) und [docs/00-PROGRESS.md](docs/00-PROGRESS.md); gemeinsame Pakete/Claims in [docs/coordination.json](docs/coordination.json) (Ablauf: [docs/00-EXECUTION-AND-COORDINATION.md](docs/00-EXECUTION-AND-COORDINATION.md), Cloud-/VM-Ziele: [config/gcp-targets.json](config/gcp-targets.json), Verträge: [config/system-contracts.json](config/system-contracts.json)). Migration/Kostenabschluss (W1): GitHub Copilot. Aktiver Ausführungskern ist Movy v0.0.4 (`Zero-Belobog`); noch nicht belegte Laufzeitfunktionen gelten nicht als fertig.

- **Kognitions-/Ausführungsmodell:** Adaptive Python-Kognition mit Graph-/Gedächtnisvermittlung und schlanker Rust/Movy-Ausführung ([Master §49.3](docs/00-MASTER-ARCHITECTURE-PLAN.md#ms-20261121-target-architecture)).
- **Letzter Strukturabgleich:** 2026-11-21 (Master §49 & `EXECUTION-FIRST-20261121`)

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
- [docs/00-NAVIGATION-HUB.md](file:///C:/Users/User/Desktop/Shadow1/docs/00-NAVIGATION-HUB.md): Der primäre Einstiegspunkt für Entwickler und Agenten mit Systemkarten und Quellcode-Links.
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

*Für alle operativen Workflows und Verweise konsultiere [docs/00-NAVIGATION-HUB.md](file:///C:/Users/User/Desktop/Shadow1/docs/00-NAVIGATION-HUB.md).*

<a id="tools-und-plugins-nach-aufgabe"></a>
## 11. Tools und Plugins nach Aufgabe

Arbeitsvertrag und Projektpfad stehen in [AGENTS.md](AGENTS.md#shadow-canonical-execution-path). Diese Übersicht beschreibt die am 24.11.2026 gelesenen Plugin-Manifeste und Rollen; aktiviert bedeutet weder verbunden noch fachlich abgenommen. Installation, Gateway, ACLs und Credentials werden durch diese Dokumentation nicht verändert.

| Fähigkeit / Plugin | Zweck | Verwendung |
|---|---|---|
| Lokale Datei-/Shell-/Git-/Testtools | Code lesen, disjunkt ändern, Tests und Revisionen prüfen | Basis für alle Rollen; explizites Projekt-CWD, kein Git im privaten Rollenworkspace |
| Native Sessions (`sessions_spawn` / `agents_wait`) | Begrenzte Spezialistenarbeit mit Session-/Run-Zuordnung und Ergebnisrücklauf | Coordinator; dauerhafte IDs und denselben anfragenden Sessionkontext verwenden, keine Timeout-Doppelstarts |
| `parallel` | Der gefundene Deskriptor im alten `.openclaw/extensions` beschreibt Websuche, keine Schwarm-Orchestrierung | Aktivierungsflag allein beweist nicht das Laden in der aktiven Runtime; für Recherche nur nach Verfügbarkeitsprüfung verwenden |
| `workboard` | Karten, Claims, Nachweise und Ausführungszuordnung | Coordinator und zugeordnete Worker; Karte allein startet keinen Worker; tatsächliche Board-ID abfragen |
| `memory-core`, `active-memory` | Abruf von Gedächtnisinhalten; `active-memory` ergänzt vor Antworten eine begrenzte Erinnerungssuche | Private Erinnerungen bleiben rollenbezogen; gemeinsamer Projektstatus kommt aus versionierten Quellen, keine DB-Dateien zusammenkopieren |
| `knowledge`, `memory-wiki` | Quellengebundenes Wissen beziehungsweise persistentes Wiki | Knowledge/Indexer; Quellrevision, Reviewstatus und Reader nachweisen, nicht als automatisch vollständigen Cloudspiegel behandeln |
| `microsoft-foundry`, `openai` | Modell-/Providerintegration | Nur erlaubte Foundry-Profile `model-router` und `gpt-6.2-astra`; installierter Provider beweist keinen aktuellen Modellauftrag |
| Cloud-/DevOps-MCPs, `microsoft-learn` | GCP-/Azure-/DevOps-Arbeit beziehungsweise Microsoft-Dokumentation | Nur zuständige Cloudrolle und benötigter Dienst; Konten/Ziele explizit, keine Cloudtools für rein lokale Prüfungen |
| `autoreview` | Änderungen mit dem installierten Reviewhelfer prüfen | Reviewer, gezielter Diff/Claim; Prüfer editiert nicht den geprüften Produktivcode |
| `document-extract` | Text und bei Bedarf Seitenbilder aus Anhängen extrahieren | Indexer/Knowledge bei Dokumentenarbeit; keine pauschale Vollaufnahme aller Anhänge |
| `browser`, `cua-computer` | Browser- beziehungsweise Desktopbedienung | Nur wenn API/CLI den Auftrag nicht passend abdecken; kein Standardwerkzeug für Build-/Git-/Datenbankarbeit |
| `file-transfer` | Dateien mit gekoppelten Nodes austauschen | Nur bei vorhandener Kopplung; Zielpfad, Hash und Transfergrenzen prüfen |
| `a2a`, `mcp-relay` | Agenten- beziehungsweise MCP-Verbindungen | Nur nachgewiesene Gegenstelle; keine Verbindung oder Rechte allein aus aktiviertem Plugin ableiten |
| `google`, `google-pubsub` | Google-Integration beziehungsweise ereignisbasierte Zustellung | Nur für konkret zugeordnete Google-Aufgaben; keine Gemini-Modellnutzung in OpenClaw freigegeben |
| `advisor`, `google-antigravity-cli` | Zusätzlicher Berater beziehungsweise Antigravity-CLI-Anbindung | Bei der Prüfung deaktiviert; keine aktive Funktion behaupten oder ungeprüft einschalten |

**Werkzeugwahl im Auftrag:** Rolle, benötigte Fähigkeit, konkrete Tools, Claim und Abnahme benennen. Diese Zuordnung begrenzt die Nutzung organisatorisch; sie ist keine technische ACL oder dynamische Plugin-Deaktivierung. Doppelte Speicher-/Indexwege benötigen klare Writer und gemeinsame Quell-IDs. Private Sitzungen, gemeinsamer Projektstatus und SHADOWs fachliche Kuzu-/Neo4j-/Sophia-/Cognee-Speicher bleiben getrennte Zuständigkeiten.


**Planungsstand 24.11.2026:** [Antigravity-Plan und 17 Quellen in Git](docs/plans/antigravity-20261124/README.md) · [Architekturvergleich und Schnittstellenvertrag im Implementierungsplan §31.17](implementation_plan.md#architecture-rebuild-comparison-20261124). Datierter Planungsimport; kein zusätzlicher Laufzeitstatus.
