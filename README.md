<!-- SHADOW-CENTRAL-KNOWLEDGE-20261124 -->
**Zentrale Wissens-/Graphschicht und gemeinsamer Agentenzugriff:** [Implementierungsplan §31.17.15](implementation_plan.md#central-knowledge-and-development-plane-20261124) führt Neo4j/weitere Alternativen, wenig maßgebliche Speicher, Code-/Datenflussabfragen, Foundry-Suche sowie Dev/CI/Staging/Produktion zusammen. Das ist ein Architekturvertrag; aktueller Ausführungsstand bleibt bei coordination/progress.
<!-- /SHADOW-CENTRAL-KNOWLEDGE-20261124 -->

# Project SHADOW: Sui Move Autonomous Formal Verification & Bug Bounty Engine

> **SOFORT-EINSTIEG FÜR ALLE AGENTEN & ENTWICKLER (`2026-12-07`, `PKG-84..89` / `v17.0` · 4-Knoten-Verbund Azure + GCP 12-vCPU Spot + Jetson + PC):**
> - **0. Aktiver Dispatch, Umgebungen, Overwatch & Modulare `CAP32–CAP39`-Kapitel:** [AGENTS.md](file:///C:/Users/User/Desktop/Shadow1/AGENTS.md) · [GEMINI.md](file:///C:/Users/User/Desktop/Shadow1/GEMINI.md) · [docs/00-AGENT-COMMUNICATION.md](file:///C:/Users/User/Desktop/Shadow1/docs/00-AGENT-COMMUNICATION.md) · [docs/coordination.json](file:///C:/Users/User/Desktop/Shadow1/docs/coordination.json) (`#/current_execution`) · [docs/progress.json](file:///C:/Users/User/Desktop/Shadow1/docs/progress.json) · [config/environments.json](file:///C:/Users/User/Desktop/Shadow1/config/environments.json) · [scripts/ops/shadow_overwatch_status.py](file:///C:/Users/User/Desktop/Shadow1/scripts/ops/shadow_overwatch_status.py) (`--offline-ci` / `--live`) · [docs/plans/sections/README.md](file:///C:/Users/User/Desktop/Shadow1/docs/plans/sections/README.md) (`CAP32–CAP39`, inkl. [CAP39](file:///C:/Users/User/Desktop/Shadow1/docs/plans/sections/CAP39_END_TO_END_SWARM_REPAIR_4NODE_RECEIPTS.md)) · [docs/plans/stages/README.md](file:///C:/Users/User/Desktop/Shadow1/docs/plans/stages/README.md) (`STAGE-1..18`).
> - **1. Kompletter Worktree-AST, Module, Crates, alle Framework-/Sui-CLIs, Dataflow & Atlas (`41` Atlas-/Proaktiv-Leontief-Dateien):** [docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md](file:///C:/Users/User/Desktop/Shadow1/docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md) · maschinenlesbar: [docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json](file:///C:/Users/User/Desktop/Shadow1/docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json) (`28` Controller-Module, `36` Workspace-Crates / `28` direkt gebunden + `pub mod monitor`, `10` Movy-Crates [`44` SHADOW-Patches auf vollständigem Upstream `v0.0.4`], `26` Workflow- + `12` Edge-Memory- + `31` `research/*` Atlas/Leontief-Dateien).
> - **2. O(1) Post-Compact-Gedächtnis & Vollarchitektur-Pläne:** [docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json](file:///C:/Users/User/Desktop/Shadow1/docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json) · [implementation_plan.md](file:///C:/Users/User/Desktop/Shadow1/implementation_plan.md) (`Kapitel 1–39`, `0 %` Kürzung) · [docs/plans/antigravity-20261124/shadow1_full_architecture_master_plan.md](file:///C:/Users/User/Desktop/Shadow1/docs/plans/antigravity-20261124/shadow1_full_architecture_master_plan.md) (`§0–§35`, `15` Mermaid-Diagramme) · [docs/00-MASTER-INDEX.json](file:///C:/Users/User/Desktop/Shadow1/docs/00-MASTER-INDEX.json) (`L1–L4640`, `§1–§49.22`).
> - **3. 3 Worktrees, Aktiver 4-Knoten-Verbund (`13d6ef3c`) & CI (`GitHub` · `GitLab 6/6` · `SonarQube PR #3`):**
>   - `Shadow1` (`feat/movy-01-06-integration`), `Shadow1-PKG28C-Uebergabe` (Gate/CI-Worktree), `Shadow1-main` (`main`, geschützte Referenz).
>   - **Azure `40.90.237.97`** (`Standard_E8ds_v4` `64 GiB`, `/opt/shadow/current`, `ctrl 9e74c8cf...`, `sui-fork 1.85.2` `:9002/:9005` CP `341905794`, `movy` `98aff07d...`, `:9101` `checkpoint="341905794"`, `24/24` Knowledge-Stores SHA-256 OK, `[JetsonLeontiefReceipt]` `796/796`, differenzierte `movy_control_*.json` `100..999` + `function_prior_order` + `grounded_smt_files`).
>   - **GCP Spot `shadow-spot-control`** (Org `Ersin-basar-org` `432621964961`, Projekt `project-6edb9a2f-24f9-4dec-a8c`, `Ersin.basar@web.de`, `europe-west3-a`, `n2-custom-12-114688-ext` `12 vCPU / 112 GiB RAM`, `32 GiB /dev/shm`, `RemoveIPC=no` + `linger` + `shadow-shm-hydrate.service`, `5/5` Units aktiv, `ctrl ab31658a...`, `[JetsonLeontiefReceipt]` `796/796`, `[FullForkPtbVerifier] bcs_len=461 bcs_reject_reason=ok`, `24/24` Stores SHA-256 OK).
>   - **Jetson Orin `or@192.168.178.36`** (`sm_87`, CUDA `13.2`, 5m-Timer auf `cp=341905794`, `8` Leontief/Sheaf/Synergie-Operatoren auf `29.196` CPG-Knoten, `MRR = 0,9870`, atomare SHA-256-Quittung `4b2f6887...`/`40b46510...` live auf Azure + GCP).
>   - **Ubuntu PC `ff@192.168.178.41`** (Primärrolle: Heavy Formal Prover / Witness Worker `sui-prover` + Boogie + Z3 + cvc5; sekundär optionales LAN `Neo4j 5.26.0` `:7474/:7687`).
>   - **Evidenzstand (`PKG-89`):** **`E2 = 0`, `E3 = 0`, `core_loop_accepted = true`, `full_loop_accepted = false`**. Nächste Pakete ab **`PKG-90`**.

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
- **Gate C (PARALLAX Fork Execution):** Dispatched die PTB auf `:9002`/`:9005` mit Net Extraction Delta $E_{\text{anom}} = \Delta \text{Balance} - \text{GasCost} > \$100{,}00$ und Status `SUCCESS`.
- **Gate D (Live Circuit Breaker & Anti-Loop):** Überwacht den Invariantendrift $I_{\text{drift}} = \sum_k |v_k^{(t)} - v_k^{(t-1)}|$. Stagnation über 3 Zyklen erzwingt eine Neugewichtung im Scheduler.

### 5.2 Discounted UCB1 Scheduler ($\gamma = 0{,}95$), 4D MAP-Elites, Quality Atlas & Adaptives Sparse-Leontief
- **Contextual Discounted UCB1 ($\gamma = 0{,}95$, $\epsilon_{\text{explore}} = 0{,}15$):** Dynamische Zuweisung der Verifikationsarme unter Zeitabzinsung, gedämpftem Katalog-/Domänen-Prior ($\le 0{,}15 / (1 + \text{pulls})$, `0` künstliche Pulls) und strikter Trennung zwischen `UNPROVEN` (`0.0` Strafe, `0` Pulls bei fehlendem Zweitzeugen/`StructuralFallbackIncomplete`) und echt widerlegtem `FALSIFIED` (Cognee-ECL-Reduktion $\Delta \text{UCB1} \in [-0{,}40, -0{,}15]$ + Sophia-Negativcache):
  $$N_a(\gamma, t) = \sum_{s=1}^t \gamma^{t-s}\mathbb{I}(A_s = a), \qquad \bar{X}_a(\gamma, t) = \frac{1}{N_a(\gamma, t)}\sum_{s=1}^t \gamma^{t-s} R_s \mathbb{I}(A_s = a)$$
- **4D `MapElitesGrid4D` & 10D Pareto-Front (`scheduler_mmode.rs`):** Qualitäts-Diversitäts-Archiv über `(state_channel, object_depth, temporal_window, mission_bin)` gekoppelt mit dem 9-Zustands-Markov-System.
- **Quality Atlas & Evidence Cube (`research/quality_atlas/`):** Revisions- und stichtagsgebundenes (`--as-of`, 3 Zeitachsen: `imported_at`, `describes_code_at`, `modeled_effect_lag`) ID- und Provenienz-Rückgrat (`atlas.py`, `evidence_cube.py`, `effort_leontief.py`, `release_learning.py`, `five_conditions.py`).
- **Adaptives Kognitives Sparse-Leontief & Prequential Hedge (`nonlinear_graph_engine.py` + `effort_leontief.py`):** Löst $(I - \alpha_t A_t)x_t = d_t$ (Vorwärts-Exposition & Multi-Hop-Ordnungszerlegung $x_t^{(1)}, x_t^{(2)}, x_t^{(\ge 3)}$) sowie $(I - \alpha_t A_t)^T y_t = c_t$ (Upstream-Hebelwirkung) über 7 verifizierte CPG-/Upgrade-Kantentypen via NumPy-CSR Neumann-Reihe / `scipy.sparse` unter 5 numerischen Fail-Closed-Guards ($\hat{\rho} < 1 - 10^{-10}$, $\kappa \le 10^{12}$, $x \ge -10^{-9}$, Residuum $\le 10^{-9}\|d_t\|_1$) und kausalem Brier-Hedge (`label_time < t`).

---

## 6. Vollständige Multi-Tier Graph-, AST/CFG/CPG-, Wissensrückspeisungs-, Cloud- & Telemetrie-Architektur

1. **L1 RAM-IPC, Sophia III SQLite, Graphnosis & PUMA:**
   - **Lock-freier SHM-IPC-Bus (`/dev/shm/shadow_ipc/`):** Atomare JSON-Übergaben (`kuzu_l2_w1_w10_index.json`, `kuzu_cpg_live_snapshot.json`, `leontief_atlas_priors.json`, `movy_control_<target>.json`, `solver_witnesses.json`, `parallel_validation_queue`).
   - **Sophia III Episodisches SQL-Gedächtnis (`data/memory/asi_arch_memory.db`):** `sophia_episodes`, 6-Tupel `sophia_episode_provenance` (`STALE`-Invalidierung bei Paket-Upgrades), `strategy_bandit_state`/`history` und `cognee_fp_penalties`.
   - **Graphnosis (`graphnosis.gai`) & PUMA (`edge_memory/move_rules.metta`):** Dual-Graph-Engramme (`CONFIRMED`-only Invarianten-Regeln) und symbolische MeTTa-Vorprüfung.
2. **Drei strikt getrennt geführte KùzuDB-v0.11.3-Graphen (`AGENTS.md` — niemals vermischen!):**
   - **`kuzu_db` (L1 Domänen- & Missionsgraph):** `796` `MissionTripletNode`, `101` `DomainPatternNode`, `DualGraphNode`/`Edge`.
   - **`kuzu_l2_db` (L2 Struktureller Skry-Datalog-Graph):** CSR-Spaltenspeicherung, **180.5x Multi-Hop Speedup**, **8 Datalog-Kantentypen** (`writes_shared`, `reads_feed`, `guards`, `upgraded_from`, `pinned_to`, `takes_cap`, `checks_sender`, `wraps_object`) & `W1..W11`-Gewichte.
   - **`kuzu_cpg.db` (`tree-sitter-move` AST / CFG / CPG + 64-dim Vektoren + Semantischer Regelkreis):** `AstNode` (`tree-sitter-move` Syntaxbäume & Decompilat-ASTs), `CfgBlock` & `CFG_NEXT` (Kontrollfluss), `CpgNode` & `CALLS_CPG` / `TAINT_SOURCE_OF` / `TAINT_SINKS_INTO` (Code Property Graph), `CpgVectorNode` (`FLOAT[64]` strukturelle & BQ-Defekt-Embeddings) sowie die 5 semantischen Rückkopplungskanten `TARGETS`, `TESTS_PROPERTY`, `SUPPORTS`, `REFUTES`, `DOCUMENTS`.
3. **L3 Master Dual-Graph & Cognee ECL:** Neo4j 5.26 (`:7474`/`:7687`) für Cross-Protocol-Auto-Combos, Besuchs-/UCB-Tracking und Upgrade-Linien, gekoppelt mit Cognee ECL (`cognee_ecl_feedback.py` / `cognee_ecl_pipeline.py`).
4. **5 Fachliche Wissensklassen (`data/knowledge_stores/`) & Datenwissen-Rückspeisung:**
   - `codewissen` (`12.436` Funktions- & `1.206` Modulknoten, `codewissen_selection_reader.py`), `dokuwissen` (`94+7` Domänenmuster, `16` Kalibrierungspaare), `graphwissen` (`373.740` Suchraum / `796` 4D-Missionen), `laufzeitwissen` (`42` Mainnet-Pakete / `22` Shared Objects), `verifikationswissen` (`12` Hash- & Review-gegatete Seeds via `verified_knowledge_store_reader.py`). Alle Ergebnisse fließen über Gate A–D klassifiziert in Cycle $t+1$ zurück.
5. **BigQuery AI, Cloud Spanner, Azure Cosmos DB & Foundry IQ:**
   - **BigQuery (`shadow-511912.shadow_asi_arch` + Offline-Seed-Manifest `114` Dateien / `74.652` Zeilen):** 4 erweiterte Graph-TVFs (`cloud_platform/advanced_graph_functions.sql`), 4D-Missions-Priorisierung & `BqDefectSignature`-Vektor-Rückspeisung in `kuzu_cpg.db`.
   - **Cloud Spanner (`shadow1` / `ShadowUnifiedGraph`)**, **Azure Cosmos DB (`shadow-memory-cosmos` / `agent-memory`)** und **Azure AI Search / Foundry IQ (`shadow-memory-search` / `shadow-plan`, `1536`-d `text-embedding-3-small`)** + **Git/DevOps-Wiki (`docs/wiki/`)**.
6. **Live-Telemetrie & Observability (`:9090` & `:9101`):**
   - `:9090/metrics` (`scripts/monitoring/shadow_closed_loop_and_telemetry_engine.py`): Kùzu L1/L2/CPG-Snapshot-Zähler, Closed-Loop-Iterationen & Service-Gesundheit.
   - `:9101/metrics` (`scripts/monitoring/shadow_prometheus_exporter.py`): Pro-Arm UCB1-Zeitreihen, Movy-Worker-Liveness, Framework-Status (`Knowdit`, `MoveScanner`, `Skry`, `Prover`, `SMT`), Pyth-/PARALLAX-Frische & Gate-Ablehnungsgründe.
7. **Dual-Cloud Heavy Compute:** Azure `shadow-control` (`40.90.237.97`, `Standard_E8ds_v4`, 3-Schichten-Isolation `/srv/shadow/ref`, `/mnt/shadow-stage`, `/opt/shadow/current`) & GCP `shadow-control` (`34.159.252.178`, `config/gcp-targets.json`).

---

## 7. Pyth Pull-Oracle, Lokaler `:9005` 149-Byte-BCS-Reader & PARALLAX Fork

### 7.1 Dualer Pyth-Pfad (4-Stufen Pull-Oracle Prefix + Lokaler `:9005` BCS-Reader)
Sui erfordert frische Preis-Updates im selben PTB bzw. verifizierte On-Chain-`PriceInfoObject`-Provenienz auf gepinnten Checkpoints (`scripts/pyth_price_info_reader.py` liest 149-Byte-BCS-`contents` direkt per `LedgerService/GetObject` von `:9005`, `0` Dummy-VAAs):
1. `wormhole::vaa::parse_and_verify(&wormhole_state, vaa_bytes, &clock)`
2. `pyth::pyth::create_price_infos_hot_potato(&pyth_state, verified_vaas, &clock)`
3. `pyth::pyth::update_single_price_feed(&pyth_state, price_info_hot_potato, &mut price_info_object, fee_coin, &clock)`
4. `pyth::price_info::destroy(price_info_hot_potato)`

### 7.2 Verifizierte Mainnet Adressen
- **Pyth Package:** `0x04442ec1e516bc471675184913642532130c3033b5a3a293b16a5069799b78ab`
- **Pyth State:** `0x1f9310238ee9298fb703c3419030b35b22bb1cc37113e3bb5007b29eb24415bc`
- **Wormhole State:** `0xaeab97f96cf9877fb288301533135f1b2714774155d2b173895637742fa662cf`
- **Clock Shared Object (kein MovePackage!):** `0x0000000000000000000000000000000000000000000000000000000000000006`

---

## 8. Vollständige Quellcode-Verzeichnisstruktur (Rust + Python + Graphen + Atlas)

> Vollständiger maschinenlesbarer AST- & Aufrufer-Index: [`docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json`](docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json) und [`docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md`](docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md).

```
C:\Users\User\Desktop\Shadow1
├── rust_controller/                 # High-Performance Closed-Loop Supervisor (28 src/*.rs Module + 25 Test-Suiten)
│   └── src/
│       ├── main.rs                  # Closed-Loop Daemon, Audit/Sync CLI, Parallel Validation Queue & Gate-Dispatch
│       ├── lib.rs & monitor.rs      # 28-Crate-Bindungs-Invariante & OpenClaw Foundry-Only Monitor
│       ├── bandit_policy.rs         # Discounted UCB1 Reward-Klassifikation (UNPROVEN vs FALSIFIED vs E2/E3) & E1-Priors
│       ├── scheduler.rs             # Kontextueller Tool-Arm-Scheduler (gamma = 0.95, 15 % Reserve)
│       ├── scheduler_mmode.rs       # 4D MapElitesGrid4D, 9x9 Markov & 10D Pareto-Front
│       ├── mission_filter.rs        # Ziel-/Missions-Scoring (Cypher-, Vector-, Neo4j- & Leontief/Atlas-Priors)
│       ├── search_space_4d.rs       # 373.740 -> 4.060 -> 796 Suchraum & 4D-Missionen
│       ├── search_planner.rs        # Multi-Tier Such- & Eskalationsplanung
│       ├── invariant_synthesizer.rs # 94 Domain-Patterns, 16 Kalibrierungspaare, AdaptiveInvariantFamily & Graphnosis
│       ├── property_spec.rs         # 7-Artefakt PropertySpec & Non-Vacuous Move-Regressions-Compiler
│       ├── vm_execution_bridge.rs   # Native Runner-Brücke (Movy, Skry, Revela, Sui CLI, gRPC/BCS)
│       ├── framework_adapters.rs    # Normierte I/O-Adapter aller orthogonalen Verifikations-Frameworks
│       ├── prover_smt.rs            # Z3/cvc5 Dual-Solver QF_BV256, Asymptotic sui-prover & Revela (-b)
│       ├── parallax_fork.rs         # HTTP/2 Tonic sui.rpc.v2 Client (:9002/:9005 SimulateTransaction & GetObject)
│       ├── kuzu_cache.rs            # Lock-freier SHM-Index-Reader (corpus_sha256-gebunden, Fail-Closed)
│       ├── dual_graph.rs            # Cross-Package Upgrade-Diff (W2_VERSION_SKEW) & Neo4j Dual-Graph
│       ├── multi_protocol_aggregator.rs # Cross-Protocol PTB-Synthese & AccumulationTracker
│       ├── validation_gate.rs & result_schema.rs # Gate A-D, EvidenceDisposition & E1/E2/E3-Trennung
│       ├── storage_router.rs        # Single-Writer Persistenz (Sophia SQLite, Kùzu, Cognee, Neo4j, BQ/Spanner)
│       └── offline_poc_bundle.rs & cloud_sync.rs # Revisionsgebundene Beweisbündel & Cloud-Spiegelung
│
├── external_frameworks/movy/crates/ # 10 Native Movy v0.0.4 Workspace-Crates (Zero-Belobog Ausführungskern)
│   └── movy, movy-fuzz (Laws 1-4, 7 Oracles, Z3 Concolic), movy-static-analysis (8 Detektoren),
│       movy-analysis (Call/Type-Graph), movy-replay (:9005 Hydration), movy-sui, movy-types, movy-fork-tests ...
│
├── crates/ + crates_movy_adapted/ + adapters/ + agents/ # 36 Lokale Workspace-Crates (28 direkt in Controller gebunden)
│   ├── crates/                      # graph-projection, graph-store, scheduler, search-planner, validators,
│   │                                # property-backends, campaign-controller, replay, model-router
│   ├── crates_movy_adapted/         # flash, sequence, dof, smt, oracles, graph, orchestrator (7 Adapter)
│   ├── adapters/                    # sui-simulation, decompiler, sui-prover, rust-fuzz, sui-compiler (5 Adapter)
│   └── agents/                      # planner, specification-author, framework-specialist, domain-curator, skeptic, maintenance
│
├── src/sui_audit_workflow/          # Python Kognition, Mathematik & Orchestrierung (25 Module)
│   ├── nonlinear_graph_engine.py    # Sparse-Leontief (I - alpha_t A_t)x_t = d_t, Zyklen & Kaskaden-Modelle
│   ├── combinatorics_engine.py      # Multi-Defekt-Kombinatorik & 256-Bit QF_BV Invarianten-Suiten
│   ├── cartography_and_4maps.py     # Programm-, Zustands-, Wirtschafts- & Kausalkarten (4-Maps)
│   ├── scheduler.py                 # Python Strategie-UCB1 & Bayes-Gate-B-Harmonisierung
│   ├── framework_execution_matrix.py & real_framework_runner.py # 8-Framework-Profile & CLI-Runner
│   ├── defensive_math_and_antifp_guard.py & anti_fp_gate.py     # Non-Vacuity- & Anti-FP-Wächter
│   └── adk_canonical_pipeline.py, knowledge_store.py, triplet_matrix_and_control.py, openclaw_sol_client.py ...
│
├── edge_memory/                     # Multi-Graph, AST/CFG/CPG & Episodisches Gedächtnis (11 Module)
│   ├── kuzu_cpg_engine.py           # tree-sitter-move AST/CFG/CPG, 64-d CpgVectorNode, 5 Semantikkanten & Snapshot-IPC
│   ├── sophia_episodic_memory.py    # Sophia III SQLite, 6-Tupel-Provenienz & STALE Upgrade-Invalidierung
│   ├── cognee_ecl_feedback.py & cognee_ecl_pipeline.py # Cognee ECL Penalty/Feedback-Loop
│   ├── graphnosis_engine.py & puma_symbolic_engine.py  # .gai Engramme & move_rules.metta Vorprüfung
│   └── sync_unified_multi_graph.py & recovery_loop.py  # L1/L2/Neo4j/SQLite Synchronisation & WAL-Schutz
│
├── research/                        # 31 Eigenständige Quality-Atlas-, Leontief- & Pilot-Dateien (CAP34/CAP35)
│   ├── quality_atlas/               # 20 Dateien: atlas.py, effort_leontief.py, evidence_cube.py, five_conditions.py,
│   │                                # release_learning.py (LIVE SBF/Arrow-Encoder & Fixed-Share Hedge), Tests & Szenarien
│   ├── atlas_batch_pilot/           # 3 Dateien: batch.py, bench.py, test_batch.py (Vektorisierte Batch-Leontief-Solver)
│   ├── version_map_pilot/           # 5 Dateien: pilot.py, cases.json, test_pilot.py (V1->V2 Upgrade-Version-Map)
│   └── telemetry_presence_check/    # 3 Dateien: presence.py, test_presence.py (Laufzeit-Telemetrie-Prüfung)
├── docs/plans/                      # Kanonische Pläne: CAP32..CAP37 (sections/) & STAGE-1..17 (stages/)
├── scripts/                         # Aktive Betriebs-, GPU-, Monitoring-, Indexing- & Release-Engines
│   ├── shadow_movy_l0_l9_engine.py  # L0-L9 Kùzu L2/CPG Single-Writer, Vektor-Boost & Cognition-Control-Producer
│   ├── movy_dual_solver_sync_orchestrator.py # 6-Worker Movy-Supervisor (17 Protokolle + Triplets), Dual-Solver & Scanner
│   ├── ops/run_jetson_cuda_leontief_worker.py # Jetson Orin CUDA 13.2 cuSPARSE + NVIDIA Warp 1.21 Domain-Gap Worker
│   ├── shadow_pc_node.py & sync_pc_jetson_memory.py # LAN-PC Neo4j 5.26 (:7687) & Jetson-Bridge Client
│   ├── real_dual_solver_smt_racer.py & pyth_price_info_reader.py # Grounded Z3/cvc5 Racer & :9005 149B BCS Reader
│   ├── monitoring/                  # shadow_closed_loop_and_telemetry_engine.py (:9090) & shadow_prometheus_exporter.py (:9101, 17 Protokolle)
│   └── indexing/ & ops/ & release/  # AST-Indexer, S8707-geschützter Capability-Trace-Validator, Memory-Sync & gitops_guard.py
├── cloud_platform/                  # BigQuery Graph-TVFs (advanced_graph_functions.sql), ADK-App & Cloud-Sync
├── data/knowledge/ & data/knowledge_stores/ # 5 SHA-256-geprüfte Wissens-Stores (code/doku/graph/laufzeit/verifikation), 17-Protokoll-Registry
└── tests/ (80+ Pytest-Dateien) + rust_controller/tests/ (26+ Suiten inkl. pkg74 & pkg75_p0_regressions)
```

### 8.1 Vollständige 4-Node- & 17-Protokoll-Architekturkarte (`2026-12-06`)
```mermaid
flowchart LR
    JET["Jetson Orin (192.168.178.36)<br/>CUDA 13.2 cuSPARSE + NVIDIA Warp 1.21<br/>Domain-Gap Coboundary (5m Timer)"]
    PC["Ubuntu PC (ff@192.168.178.41)<br/>Neo4j 5.26 L3 (:7687/:7474)<br/>Reverse-SSH-Tunnel via Laptop"]
    LAP["Laptop Bridge (192.168.178.69)<br/>Shadow1 + Gate + CI/Sonar/GitLab"]
    AZ["Azure Heavy VM (40.90.237.97)<br/>rust_controller (28 Crates) + 6 Movy-Worker<br/>Skry / Knowdit / MoveScanner / Revela / Z3+cvc5 / sui-prover<br/>PARALLAX sui-fork-real (:9002 unpatched / :9005 patched)"]
    P17["17 Sui DeFi Protokolle<br/>Cetus, DeepBook, Scallop, NAVI, Suilend, Bucket, Pyth,<br/>Haedal, Volo, Aftermath, Bluefin, Typus, Turbos, Kriya, FlowX, Nemo, Wormhole"]

    JET -->|"SBF/Arrow + domain_gap_hypotheses.json"| LAP
    LAP -->|"SSH/IPC -> /dev/shm/shadow_ipc/jetson/"| AZ
    PC <-->|"Reverse-SSH :17687 (Owner NEO4J_PASSWORD)"| LAP
    AZ <-->|"Leontief (1802 Priors) + CPG (28762) + Gate-A..D"| P17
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

### 11.1 Rolle des Sui-Audit-MCP (suiAuditLocal)

Das lokale `suiAuditLocal`-MCP (`sui-shadow-audit-local`) validiert beschränkte JSON-Artefakte gegen `.github/schemas/*.schema.json` ausschließlich für **externe Offline-Disclosure-Pakete** (`audit-run.schema.json`, `candidate-finding.schema.json`, `validation-result.schema.json`). Es besitzt **strikt keine Shell-, Schreib- oder Netzwerk-Fähigkeiten**. Seine Ausgabe dient **ausschließlich der Datenintegritätsprüfung**, stellt **niemals einen Fund** und **niemals E1-, E2- oder E3-Evidenz** dar. Interne V13-Laufzeitverträge, Ausführungs-Events und Verifikations-Gates werden separat über [`config/system-contracts.json`](config/system-contracts.json) geregelt.

**Werkzeugwahl im Auftrag:** Rolle, benötigte Fähigkeit, konkrete Tools, Claim und Abnahme benennen. Diese Zuordnung begrenzt die Nutzung organisatorisch; sie ist keine technische ACL oder dynamische Plugin-Deaktivierung. Doppelte Speicher-/Indexwege benötigen klare Writer und gemeinsame Quell-IDs. Private Sitzungen, gemeinsamer Projektstatus und SHADOWs fachliche Kuzu-/Neo4j-/Sophia-/Cognee-Speicher bleiben getrennte Zuständigkeiten.


**Planungsstand 24.11.2026:** [Antigravity-Plan und 17 Quellen in Git](docs/plans/antigravity-20261124/README.md) · [Architekturvergleich und Schnittstellenvertrag im Implementierungsplan §31.17](implementation_plan.md#architecture-rebuild-comparison-20261124). Datierter Planungsimport; kein zusätzlicher Laufzeitstatus.
