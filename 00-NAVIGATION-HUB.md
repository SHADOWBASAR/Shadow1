# 00-NAVIGATION-HUB: Zentraler Einstiegspunkt für Project SHADOW
**Sui Blockchain Autonomous Bug Bounty & Formal Verification Engine**  
**Projekt-IDs:** GCP `shadow-9cd16` (Primary) / `shadow-511912` (Fallback) | Azure `056f0c00-cda9-4805-8226-ac436a76af0c` (`ersi-resource/ersi`)  
**Lokaler Arbeitsbereich:** `C:\Users\User\Desktop\Shadow1`  
**Letzte Aktualisierung:** 2026-10-30  
**Status:** **Cluster 100% Live (Spot VM shadow-heavy-worker-spot, Jetson Orin Nano, Remote Ubuntu PC, Neo4j, BigQuery, Rust Workspace 28 Crates)**  
**Kanonischer Diagnosebericht:** [SHADOW_COMPREHENSIVE_DIAGNOSIS_AND_EXECUTION_REPORT.md](file:///C:/Users/User/.gemini/antigravity/brain/ae812c30-8405-4bc4-9b6d-4c2aab933234/SHADOW_COMPREHENSIVE_DIAGNOSIS_AND_EXECUTION_REPORT.md)

---

## 1. Zweck dieses Hubs

Dieses Dokument ist die **kanonische Single-Source-of-Truth und der zentrale Einstiegspunkt** für alle interagierenden KIs, Agenten und menschlichen Entwickler:
- **Antigravity IDE & Chief Scientist (Argon / Gemini 3.1 Pro)**
- **Azure AI Foundry Agents (GPT-6.1 Sol / Astra / DeepSeek-R1)**
- **OpenClaw 24/7 Gateway & Daemon**
- **OpenAI Codex CLI (`@openai/codex`)**
- **Google ADK Swarm Microservices**
- **Menschliche Security Engineers & Operatoren**

> [!IMPORTANT]
> **VIP / PRIMÄRE TECHNISCHE REFERENZDOKUMENTE (UNBEDINGT ZUERST KONSULTIEREN):**
> 1. **[06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md](file:///C:/Users/User/Desktop/Shadow1/docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md)**: **Das kanonische Master-Spezifikationsdokument (v3.0)**: Vollständige Integration des 3-Ebenen-Systemmodells (Erkenntnis-, Ausführungs-, Vertrauensebene), scharfe Framework-Abgrenzung (A1, Belobog vs. Movy, Sui Prover vs. Move Prover, Z3 vs. cvc5 Unabhängigkeit, Revela_Sui, Analyzer, libFuzzer), kanonisches `PropertySpec` & 4-Artefakt-Compiler (Fuzz-Orakel, MSL-Spec, Regressionstest, Replay), 6 Kartografieschichten & Dual-Graph (`Protocol Graph` vs. `Execution Graph`) mit Provenance-Tracking, temporale Akkumulations-Engine (6 verdeckte Muster, 4 Zeithorizonte, $\Delta_{\text{accum}}$) & MMODE-Solver-Stack mit MAP-Elites (5.000 Dry-Runs/s), die 4 komplementären Gedächtnisschichten (Kùzu/Graphnosis, Sophia III, PUMA MeTTa, Cognee ECL), 16-Crate Rust-Workspace mit 6 Adaptern und 5 Agenten, 10 deterministische Trigger-Klassen, normalisiertes Ergebnisschema mit 7 Freigaberegeln, 5-Varianten-Ablation sowie das mathematische Gesamtmodell (3-Stufen-Raumreduktion $4.060 \to 796 \approx 800$, 7-Stufen-Bounty-Kaskade $P(\text{Bounty}\mid E_1)=41,2\%$, Schnittstellen-Zuverlässigkeit $A_{\text{total}}=99,69\%$, absorbierende Markov-Kette $\mathbb{E}[\text{Steps}]=4,12$, $\mathbb{E}[\text{Time}]=28,4\,\text{Min}$ und inhomogener Poisson-Prozess $P(\text{High/Crit}\ge 1)=88,12\%/\text{Monat}$).
> 2. **[01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md](file:///C:/Users/User/Desktop/Shadow1/docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md)**: Vollständige technische Spezifikation aller 10 Analyse-Frameworks (Belobog, Movy, Sui Prover, Z3/cvc5, Certora cvlm, Revela, PARALLAX, Skry, Sui gRPC EDSS, Multi-Protocol Aggregator) inkl. exakter CLI-Flags, Tuning-Matrizen, AST/Bytecode-Transformationen, IPC-Schemas und Mapping auf die 5 Wissensspeicher.
> 3. **[03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md](file:///C:/Users/User/Desktop/Shadow1/docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md)**: Reale Sui & Move Vulnerability-Datenbanken (v2.0 Master): Alle realen Exploits (Cetus $223M, Nemo $2M, Sui Bridge Replay, NAVI Prime Oracle Drift, Typus $3.44M, Bucket Dust, DeepBook Orphan DOF), die 9 kanonischen Sui-Sicherheits-Taxonomieklassen, 30 Move-Defektklassen, 6 Touch Channels, Triplet-Matrix ($E \times F \times C$, Rank #1 $E1 \times F2 \times F1$), UCB1 Contextual Bandit, vollständiger Katalog aller 68 Domänen-Muster und die 6-Stage BigQuery Cyber Lake Ingestion Pipeline.
>
> Jede KI, die eine Aufgabe in diesem Repository beginnt, MUSS diese drei Dokumente und den maschinenlesbaren [WORKTREE_INDEX.json](file:///C:/Users/User/Desktop/Shadow1/WORKTREE_INDEX.json) konsultieren, bevor Code analysiert oder generiert wird!

---

## 2. Maschinenlesbarer Modul- & Worktree-Index

Der gesamte Projektzustand (Dateipfade, Rollen, Sprachen, Implementierungsstatus `DONE`/`PARTIAL`/`PLANNED` und Datenfluss-Ziele) ist direkt in folgender JSON-Datei erfasst:
- [WORKTREE_INDEX.json](file:///C:/Users/User/Desktop/Shadow1/WORKTREE_INDEX.json) *(Automatischer AST- & Abhängigkeitsbaum)*

---

## 3. Architektur- & Detail-Spezifikationen (Master-Dokumente)

| Dokument | Kerninhalt | Primäre Zielgruppe |
| :--- | :--- | :--- |
| **[10_DUAL_GRAPH_COMBINATORICS_AND_MARKOV_SYSTEM_VERIFICATION.md](file:///C:/Users/User/Desktop/Shadow1/docs/10_DUAL_GRAPH_COMBINATORICS_AND_MARKOV_SYSTEM_VERIFICATION.md)** | **Kanonische Verifikations- und Ausführungsspezifikation (`v4.0`)**: Vollständiger Dual-Graph, 373.740 Funktions-Defekt-Kombinatorik ($12.458 \times 30$), $9 \times 9$ absorbierende Markov-Kette ($T$, $N$, $\mathbb{E}[\text{Steps}]=3,53$, $P(S_8)=7,43\%/41,2\%$), Multi-Tier Hardware-Topologie (Spot VM, Windows Host, Ubuntu PC, Jetson Orin Nano), verifizierte Belobog-Crashes und Azure AI Foundry Model-Router. | Alle KIs, Lead Architect, Rust Core, DevOps |
| **[08_UNIFIED_GRAPH_STORAGE_AND_ANTIFP_BLUEPRINT.md](file:///C:/Users/User/Desktop/Shadow1/docs/08_UNIFIED_GRAPH_STORAGE_AND_ANTIFP_BLUEPRINT.md)** | **Vereinigtes Master-Graph-Modell (`v4`) & Live-Audit**: Zusammenführung von 4-Map-, 12-Node- und Dual-Graph auf `shadow-9cd16` & Neo4j 5.26+, Framework-Logik-Inspektion & Anti-FP GQL-Gate, Bereinigung der Online-Domänenquellen (Gruppen 1–3) sowie aktiver Speicher-Rückkanal (Kùzu, Graphnosis, Sophia III, PUMA, Cognee, Firestore) an Argon, Flash & `rust_controller`. | Lead Architect (Argon), Flash, Rust Core |
| **[07_CODEX_GAP_REPORT.md](file:///C:/Users/User/Desktop/Shadow1/docs/07_CODEX_GAP_REPORT.md)** | Automatisch über Azure AI Foundry `model-router` (0 Antigravity-Tokens) generierter Modul- & Gap-Prüfbericht für `rust_controller/src/`. | Argon, Codex CLI, Flash |
| **[06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md](file:///C:/Users/User/Desktop/Shadow1/docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md)** | **Kanonisches Master-Spezifikationsdokument (v3.0)**: 3-Ebenen-Systemmodell (Erkenntnis-, Ausführungs-, Vertrauensebene), Framework-Abgrenzungen, `PropertySpec` & 4-Artefakt-Compiler, 6 Kartografieschichten & Dual-Graph mit Provenance, temporale Akkumulations-Engine ($\Delta_{\text{accum}}$) & MMODE mit MAP-Elites, die 4 Gedächtnisschichten, 16 Rust-Crates / 6 Adapter / 5 Agenten, 10 Trigger-Klassen, normalisiertes Ergebnisschema, 5 Ablations-Varianten & Mathematisches Gesamtmodell (Kaskade, Markov-Kette, Poisson-Ertrag). | Alle KIs, Architekten, Rust Core Engineers |
| **[01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md](file:///C:/Users/User/Desktop/Shadow1/docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md)** | Technische Spezifikation aller 10 Frameworks (Belobog, Movy, Sui Prover, Z3/cvc5, Certora, Revela, PARALLAX, Skry, Sui gRPC, Multi-Protocol Engine) inkl. CLI/IPC-Aufrufen für `rust_controller`. | Rust Engineers, Codex CLI, Fuzzing Cluster |
| **[02_ADK_RAG_AND_FOUNDRY_IQ_MEMORY_ARCHITECTURE.md](file:///C:/Users/User/Desktop/Shadow1/docs/02_ADK_RAG_AND_FOUNDRY_IQ_MEMORY_ARCHITECTURE.md)** | Persistente RAG- & Memory-Architektur: Google ADK `VertexAiRagMemoryService`, Vertex Context Cache (`shadow-4map-context`) & Azure Foundry IQ Knowledge Base (`sui-move-security`) mit Cosmos DB. 85% Token-Ersparnis. | ADK Swarm, Antigravity Chief Scientist |
| **[03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md](file:///C:/Users/User/Desktop/Shadow1/docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md)** | Reale Sui & Move Vulnerability-Datenbanken (v2.0 Master): Alle realen Exploits (Cetus $223M, Nemo, Sui Bridge, NAVI Prime, Typus, Bucket, DeepBook), 9 Sui-Sicherheitsklassen, 30 Move-Defektklassen, 6 Kanäle, Triplet-Matrix ($E \times F \times C$), UCB1 Bandit, 68 Domänen-Muster & 6-Stage BigQuery Cyber Lake. | Security Researchers, Formal Prover, Bandit |
| **[OPENCLAW_VS_CODEX_CLI_ARCHITECTURE.md](file:///C:/Users/User/Desktop/Shadow1/docs/OPENCLAW_VS_CODEX_CLI_ARCHITECTURE.md)** | Direktvergleich & Hybrid-Architektur: OpenClaw als 24/7 Omnichannel-/Daemon-Gateway vs. OpenAI Codex CLI als isolierter Git-Worktree-Code-Worker. | Orchestrator, Antigravity IDE |
| **[04_ANTIGRAVITY_TUNNELING_SIDECAR_AND_MCP_BRIDGE.md](file:///C:/Users/User/Desktop/Shadow1/docs/04_ANTIGRAVITY_TUNNELING_SIDECAR_AND_MCP_BRIDGE.md)** | Verifizierte Tunneling-Mechanismen (`agy remote-control`, `code-tunnel.exe`, Sidecar `agentapi`), Cloud Code Assist (`cloudaicompanion.googleapis.com` auf `shadow-9cd16`) & direkte MCP-Aktivierung (`agy mcp enable`). | Antigravity Desktop, Antigravity IDE, CLI |
| **[05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md](file:///C:/Users/User/Desktop/Shadow1/docs/05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md)** | Lückenloser Übergabe- & Fortschritts-Ledger aus der Lead-Architekt-Sitzung mit exaktem DONE / PARTIAL / NEXT Status für IDE, ADK, OpenClaw und Foundry. | Alle KIs, Lead Architect, DevOps |
| **[README.md](file:///C:/Users/User/Desktop/Shadow1/README.md)** | Offizielles Hauptverzeichnis und semantisch vollständiger System-Index des gesamten Projekts. | Alle KIs und menschliche Entwickler |
| **[GEMINI.md](file:///C:/Users/User/Desktop/Shadow1/GEMINI.md)** | Globale Workspace-Direktiven und Kontext für Gemini CLI & Antigravity IDE beim Start. | Gemini CLI, Antigravity IDE |
| **[.agents/rules/00-shadow-workspace-brain.md](file:///C:/Users/User/Desktop/Shadow1/.agents/rules/00-shadow-workspace-brain.md)** | Automatisch geladene Workspace-Rule für Antigravity IDE mit den 4 Goldenen Regeln (Zero-Crash, Token-Disziplin, 3 Pfeiler). | Antigravity IDE Agenten |
| **[00-MASTER-ARCHITECTURE-PLAN.md](file:///C:/Users/User/Desktop/Shadow1/00-MASTER-ARCHITECTURE-PLAN.md)** | Der übergeordnete Master-Architekturplan von Project SHADOW (24 Sektionen inkl. Mathematisches Gesamtmodell, 10 Frameworks Spezifikation & Unified Multi-Tier Storage Memory). | Alle KIs |
| **[AZURE_APPROVAL_MATRIX.md](file:///C:/Users/User/Desktop/Shadow1/docs/AZURE_APPROVAL_MATRIX.md)** | Gating- und Sicherheitsmatrix für Azure-Ressourcen (Cosmos DB `ers`, Search `12333`, Foundry). | DevOps, Security Auditor |
| **[ANLEITUNG_UND_MASTER_ROADMAP.md](file:///C:/Users/User/Desktop/Shadow1/docs/ANLEITUNG_UND_MASTER_ROADMAP.md)** | Schritt-für-Schritt Roadmap von L0 bis L6. | Projektleitung |
| **[DOMAIN_KNOWLEDGE_CATALOG.md](file:///C:/Users/User/Desktop/Shadow1/docs/DOMAIN_KNOWLEDGE_CATALOG.md)** | 54 Elite Sui Move Sicherheits- und Invarianten-Muster (DOM-001 bis DOM-054). | Formal Prover, Skeptic |
| **[CANONICAL_BQ_GRAPH_ADK_V1.md](file:///C:/Users/User/Desktop/Shadow1/docs/CANONICAL_BQ_GRAPH_ADK_V1.md)** | BigQuery Canonical 12-Node Context Graph DDL & Query-Schnittstelle. | Graph Engineer, Cartographer |
| **[VM_TOPOLOGIE_BELOBOG_AZURE_GCP_SSH_VPC.md](file:///C:/Users/User/Desktop/Shadow1/docs/VM_TOPOLOGIE_BELOBOG_AZURE_GCP_SSH_VPC.md)** | Hardware-, Netzwerk- und VM-Topologie (Laptop -> Jetson -> Cloud Run). | Infrastructure Agent |

---

## 4. Quellcode- & Modul-Verzeichnis

### 4.1 Hochleistungs-Rust-Controller & Modulare Workspace-Architektur (`rust_controller/` & `crates/`)
- [rust_controller/Cargo.toml](file:///C:/Users/User/Desktop/Shadow1/rust_controller/Cargo.toml): Rust-Dependencies (`z3`, `tonic`, `serde`, `tokio`).
- [rust_controller/src/main.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/main.rs): CLI-Einstiegspunkt für lokale FFI- & IPC-Tests.
- [rust_controller/src/lib.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/lib.rs): Core Crate API.
- [rust_controller/src/property_spec.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs): PropertySpec Zwischenrepräsentation & 4-Artefakt-Compiler (Belobog, Sui Prover, Regressionstest, Replay).
- [rust_controller/src/dual_graph.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs): Dual-Graph (Protocol vs. Execution) mit assertion_status & Upgrade-Delta-Handling.
- [rust_controller/src/accumulation_engine.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/accumulation_engine.rs): Temporale Akkumulations-Engine (6 verdeckte Muster, 4 Zoomstufen, $\Delta_{\text{accum}}$).
- [rust_controller/src/result_schema.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/result_schema.rs): Normalisiertes Ergebnisschema mit strikter Trennung von execution_status und property_status & Ground-Truth-Gate.
- [rust_controller/src/generated_invariants.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/generated_invariants.rs): Auto-synthetisierte Invarianten für Rank #1 $E1 \times F2 \times F1$ (Oracle-Lag, Dust-Bypass, Flash-Loan).
- [rust_controller/src/belobog_runner.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/belobog_runner.rs): Subprozess-Manager für Belobog/Movy Concolic Fuzzing.
- [rust_controller/src/prover_smt.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/prover_smt.rs): Z3/cvc5 SMT-LIB2 Treiber für BitVector 256 und Q64.64 Arithmetik.
- [rust_controller/src/parallax_fork.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/parallax_fork.rs): Sui Local Fork & Checkpoint Replayer.
- [rust_controller/src/multi_protocol_aggregator.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/multi_protocol_aggregator.rs): Aggregator für NAVI Prime, Cetus, Suilend und DeepBook.
- [rust_controller/src/cloud_sync.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/cloud_sync.rs): Telemetrie & GCS/BigQuery/Cosmos Cloud-Synchronisator.
- [rust_controller/src/trigger_engine.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/trigger_engine.rs): 10 Deterministische Trigger & 6-Felder-Argon-Eskalationspaket.
- [rust_controller/src/scheduler_mmode.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler_mmode.rs): UCB1-Bandit mit 15% Exploration, 5D MAP-Elites Pareto-Archiv & 8-Zustands-Markov-Maschine.
- [rust_controller/src/search_planner.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/search_planner.rs): 3-Stufen-Graphenfilter (Reduktion von 4.060 auf 796 fokussierte Missionen ohne LLM).
- [rust_controller/src/storage_router.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs): 5 getrennte Wissensspeicher (Doku, Code, Laufzeit, Verifikation, Graph) & NEO4J_FAILOVER.
- [rust_controller/src/vm_execution_bridge.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/vm_execution_bridge.rs): Asynchroner tokio Prozess-Runner für Z3, cvc5, Belobog Docker & sui move prove.
- [rust_controller/src/framework_adapters.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/framework_adapters.rs): Framework-Adapter & Dual-Framework Falsifikations-Orchestrierung.
- **Erweiterter 16-Crate Cargo-Workspace** (gemäß [06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md](file:///C:/Users/User/Desktop/Shadow1/docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md)):
  * `crates/domain/`: Core Sui Typen, Werte, Adressen & Object-Bindings.
  * `crates/campaign-controller/`: Kampagnen-Zustandsmaschine, Phasensteuerung & Budgetierung.
  * `crates/capability-registry/`: Framework-Health-Checks, Limits & Profile der 10 Tools.
  * `crates/scheduler/`: Task-Queue mit 10 deterministischen Triggern & UCB1 Bandit.
  * `crates/graph-model/`: Typisiertes Rust-Schema für Protocol Graph & Execution Graph.
  * `crates/graph-store/`: Kùzu C-FFI, Neo4j Bolt Driver & BigQuery Property Graph Synchronisator.
  * `crates/graph-projection/`: Kompakte In-Memory Bitvektor-Projektion für Zero-Latency Graph-Traversierung.
  * `crates/property-model/`: `PropertySpec` Definition, Invarianten-Validierung & Schema.
  * `crates/property-backends/`: 4-Artefakt-Compiler (Belobog-Orakel, Sui-Prover-Spec, Test, Replay).
  * `crates/search-planner/`: 3-Stufen-Wissensgating (Lokal -> Intern/Cloud -> Extern).
  * `crates/context-builder/`: Konstruktion minimaler Token-Pakete für LLM-Worker.
  * `crates/model-router/`: Selektives Routing (Argon / Flash / lokales Modell).
  * `crates/evidence-store/`: Rkyv/Postcard serialisierte, unveränderliche Ausführungsbelege.
  * `crates/validators/`: 5-Stufen-Gate zur rigorosen Falsifikation von False Positives.
  * `crates/replay/`: Isolierte Transaktionssimulation via `SimulateTransaction` auf State-Snapshots.
  * `crates/observability/`: OpenTelemetry Tracing, Prometheus Metriken & strukturierte Logs.
- **6 Entkoppelte Adapter (`adapters/`)**: `belobog`, `sui-prover`, `sui-compiler`, `sui-simulation`, `decompiler` (`revela_sui`), `rust-fuzz`.
- **6 Spezialisierte Agenten-Module (`agents/`)**: `domain-curator`, `planner`, `specification-author`, `framework-specialist`, `skeptic`, `maintenance`.
- **Zwei-Welten GitHub Copilot & Azure Foundry Agent-Profile (`.github/agents/` & `azure/agent-definitions/`)**: `discovery.agent.md`, `combination-planner.agent.md`, `validator-planner.agent.md`, `report.agent.md`, `prioritizer.agent.md`, `evidence.agent.md` sowie `lead-orchestrator.yaml`, `discovery-agent.yaml`, `combination-planner.yaml`, `validator-planner.yaml`, `report-agent.yaml`.

### 4.2 Python ADK Workflow Engine (`src/sui_audit_workflow/`)
- [adk_canonical_pipeline.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/adk_canonical_pipeline.py): Kanonischer 10-Stufen-Workflow.
- [property_spec.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/property_spec.py): Kanonisches Python PropertySpec, 4-Artefakt-Compiler & Dual-Graph Engine.
- [asi_arch_swarm.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/asi_arch_swarm.py): 8-Rollen Multi-Agenten-Swarm.
- [cartography_and_4maps.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/cartography_and_4maps.py): 4-Karten-Verwaltung (Program, State, Economic, Causal).
- [combinatorics_engine.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/combinatorics_engine.py): Kombinatorische Triplet-Generierung ($E \times F \times C$).
- [framework_execution_matrix.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/framework_execution_matrix.py): Capability-Matrix für alle 7 Heavy Frameworks.
- [gcp_cloud_bridge.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/gcp_cloud_bridge.py): ADC, Vertex Context Caching & Azure Foundry Router.
- [knowledge_store.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/knowledge_store.py): 5 getrennte Wissensspeicher (Doku, Code, Laufzeit, Verifikation, Graph).
- [mcp_server.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/mcp_server.py): FastMCP Server mit 12 defensiven Tools.
- [memory_graph.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/memory_graph.py): Kùzu Graphnosis Speicher.
- [anti_false_positive_validator.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/anti_false_positive_validator.py): Adversarial Skeptic & Falsifizierer.

### 4.3 Cloud Platform & Microservices (`cloud_platform/`)
- [adk_openclaw_swarm_config.yaml](file:///C:/Users/User/Desktop/Shadow1/cloud_platform/adk_openclaw_swarm_config.yaml): Zentrale Konfiguration für Topologie, Memory-Layer, Search-Kaskade und Rollen.
- [adk_rust_coding_swarm.py](file:///C:/Users/User/Desktop/Shadow1/cloud_platform/adk_rust_coding_swarm.py): Autonome Invarianten-Synthese mit Cloud Code Assist.
- [adk_swarm_app/main.py](file:///C:/Users/User/Desktop/Shadow1/cloud_platform/adk_swarm_app/main.py): FastAPI Cloud Run Microservice.
- [deploy_canonical_12node_graph.py](file:///C:/Users/User/Desktop/Shadow1/cloud_platform/deploy_canonical_12node_graph.py): BigQuery Property Graph Deployer.
- [bulk_corpus_bigquery_and_vertex_ingest.py](file:///C:/Users/User/Desktop/Shadow1/cloud_platform/bulk_corpus_bigquery_and_vertex_ingest.py): Multi-Source RAG Ingestion.
- [live_online_cyber_lake_ingest.py](file:///C:/Users/User/Desktop/Shadow1/cloud_platform/live_online_cyber_lake_ingest.py): Live Sui Mainnet Harvester.

---

## 5. Arbeitsabläufe für Agenten (Operational Runbooks)

```mermaid
sequenceDiagram
    participant User as Benutzer / Chat Channel
    participant OpenClaw as OpenClaw Gateway (24/7)
    participant Argon as Antigravity Chief Scientist
    participant Codex as Codex CLI (Worktree Worker)
    participant Cloud as Cloud Run (Belobog / Z3)
    participant BQ as BigQuery / Foundry Memory

    User->>OpenClaw: Neue Protokoll-Aktualisierung / Audit-Auftrag
    OpenClaw->>Argon: Push Event & Kontext-Triplets
    Argon->>BQ: Hole 4-Map Snapshot (Vertex Cache 0 Token)
    Argon->>Codex: Starte isolierten Worktree-Task
    Codex->>Codex: Synthetisiere Rust-Invariante & spec Blöcke
    Codex-->>Argon: PR & syntaktisch geprüfter Code
    Argon->>Cloud: Starte schweren Belobog Fuzzing & Z3 Run
    Cloud-->>BQ: Schreibe Beweiszertifikat & Metriken
    Argon->>OpenClaw: Bestätigte Schwachstelle / Audit-Report
    OpenClaw->>User: Benachrichtigung via Telegram / Dashboard
```

### Workflow A: Code-Generierung & Invarianten-Synthese
1. Öffne einen dedizierten Git-Worktree: `git worktree add -b feat/invariants ..\Shadow1-worktree`
2. Führe Codex CLI non-interaktiv aus:
   ```powershell
   codex exec --sandbox workspace-write --approval-mode auto "Synthetisiere Invariante X in generated_invariants.rs"
   ```
3. Führe lokalen Compiler-Check aus: `cargo check --manifest-path rust_controller/Cargo.toml`
4. Reiche den Commit an Argon zur Freigabe ein und lösche den temporären Worktree.

### Workflow B: 24/7 Monitoring & Alerting
1. OpenClaw Gateway läuft kontinuierlich: `openclaw gateway status`
2. Eingehende gRPC-Checkpoints vom Jetson oder Sui RPC triggern bei Paket-Upgrades automatisch den Re-Audit-Workflow.
3. Alarme werden an den konfigurierten Telegram-Kanal übermittelt.

### Workflow C: Formale Verifikation & Fuzzing in der Cloud
1. Niemals schwere Fuzzer (Belobog/Movy) oder massive Z3-Läufe lokal auf dem 16 GB Laptop starten.
2. Dispatch erfolgt immer als GCP Cloud Run Job:
   ```powershell
   gcloud run jobs execute belobog-heavy-fuzzer --project=shadow-9cd16 --region=europe-west3
   ```

---

## 6. Aktueller Systemstatus

| Komponente | Umgebung | Status | Notizen |
| :--- | :--- | :--- | :--- |
| **Git Repository** | `C:\Users\User\Desktop\Shadow1` | `main` | Git 2.55.0 aktiv; Remote `origin/main` verbunden. |
| **Python Virtual Environment** | `.venv` | **Bereit** | `google-antigravity` (0.1.22), `google-adk` (2.13.0), `google-genai` (2.32.0), `anthropic` (1.17.0) installiert. |
| **Rust Controller** | `rust_controller/` | **Kompiliert** | L0 Invarianten generiert; FFI für Z3 und Belobog Runner angelegt. |
| **GCP Projekt** | `shadow-9cd16` (Primary) | **Aktiv** | BigQuery `shadow_asi_arch`, Cloud Run & Artifact Bucket einsatzbereit. |
| **GCP Projekt (Fallback)** | `shadow-511912` | **Inaktiv** | Billing deaktiviert (`BILLING_DISABLED`). |
| **Azure AI Foundry** | Subscription `056f0c00...` | **Konfiguriert** | Cosmos `ers` (Sweden Central), Search `12333` (Central US), Foundry `ersi-resource/ersi`. |
| **OpenClaw Gateway** | Port 18789 | **Spezifiziert** | Vollständiges Setup & Fallback-Ketten in `OPENCLAW_VS_CODEX_CLI_ARCHITECTURE.md`. |
| **Codex CLI** | `@openai/codex` | **Spezifiziert** | Worktree-Isolation & Azure AI Foundry Provider-Mapping dokumentiert. |

---

*Für Fragen oder Modulerweiterungen: Konsultiere den [WORKTREE_INDEX.json](file:///C:/Users/User/Desktop/Shadow1/WORKTREE_INDEX.json) oder wende dich an den Chief Scientist (Argon).*
