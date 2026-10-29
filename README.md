# Project SHADOW: Sui Move Autonomous Formal Verification & Bug Bounty Engine
**Offizielles Hauptverzeichnis & System-Index**  
**GCP Projekte:** `shadow-9cd16` (Primary Active) / `shadow-511912` (Secondary Fallback)  
**Azure AI Foundry:** Subscription `056f0c00-cda9-4805-8226-ac436a76af0c` (`ersi-resource/ersi`, Sweden Central / Central US)  
**Lokaler Workspace:** `C:\Users\User\Desktop\Shadow1`  
**Letzte Aktualisierung:** 2026-10-29

---

## 1. Über Project SHADOW

**Project SHADOW** ist eine hybride, autonome Sicherheits-, Analyse- und Verifikations-Engine für Sui Move Smart Contracts und DeFi-Protokolle (u.a. NAVI Prime, Cetus CLMM, Suilend, DeepBook v3, Bucket Protocol, Scallop). 

Das System verbindet modernste KI-Agenten mit 10 mathematisch exakten Analyse- und Verifikationsframeworks:
- **Strategische Schwarm-Führung**: Antigravity Chief Scientist (*Argon* / Gemini 3.1 Pro / GPT-6.1 Sol).
- **24/7 Monitoring & Gateway**: OpenClaw Node.js Daemon (Omnichannel Telegram/Discord, Cron-Triggers, MCP-Server).
- **Chirurgischer In-Repo Code-Worker**: OpenAI Codex CLI (`@openai/codex`) in isolierten Git-Worktrees.
- **Deterministischer High-Performance Ausführungskern**: `rust_controller` (Z3 SMT FFI, Belobog Runner, Parallax Sui-Fork Replayer).
- **Serverlose Cloud-Fuzzing- & Solver-Cluster**: Google Cloud Run & Cloud Build (`europe-west3`) zur vollständigen Entlastung des lokalen 16 GB Laptops.
- **Enterprise Reasoning & Memory**: Azure AI Foundry (500k TPM Tier für GPT-6.1 Sol / Astra) + Google Vertex AI Context Caching (32k+ Token, 85% Ersparnis).

---

## 2. Zentrale Einstiegspunkte & Navigation

> [!IMPORTANT]
> **VIP / PRIMÄRE TECHNISCHE REFERENZEN FÜR ALLE AGENTEN & ENTWICKLER:**
> - **[docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md](file:///C:/Users/User/Desktop/Shadow1/docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md)**: Vollständige technische Spezifikation aller 10 Frameworks (Belobog, Movy, Sui Prover, Z3/cvc5, Certora cvlm, Revela, PARALLAX, Skry, Sui gRPC EDSS, Multi-Protocol Engine) inkl. CLI-Flags, Tuning-Matrizen und IPC-Schemas.
> - **[docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md](file:///C:/Users/User/Desktop/Shadow1/docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md)**: Reale Sui & Move Vulnerability-Datenbanken (v2.0 Master): Alle realen Exploits (Cetus $223M, Nemo $2M, Sui Bridge, NAVI Prime, Typus, Bucket, DeepBook), 9 Sui-Sicherheitsklassen, 30 Move-Defektklassen, 6 Kanäle, Triplet-Matrix ($E \times F \times C$), UCB1 Bandit, 68 Domänen-Muster & 6-Stage BigQuery Cyber Lake.

| Datei | Beschreibung & Zweck |
| :--- | :--- |
| **[00-NAVIGATION-HUB.md](file:///C:/Users/User/Desktop/Shadow1/00-NAVIGATION-HUB.md)** | **Der primäre Einstiegspunkt für alle KIs und Menschen.** Enthält vollständige Quellcode-Links, Sequenzdiagramme und Arbeitsabläufe. |
| **[docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md](file:///C:/Users/User/Desktop/Shadow1/docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md)** | **Technische 10-Framework-Bibel & Rust-Controller-Spezifikation**: Exakte CLI-Syntax, AST/Bytecode-Pfade, JSON-Schemas & 5 Wissensspeicher. |
| **[docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md](file:///C:/Users/User/Desktop/Shadow1/docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md)** | **Reale Schwachstellen- & Invarianten-Bibel**: 68 Domänenmuster, 30 Move-Defektklassen, Triplet-Matrix ($E \times F \times C$), 9 Taxonomieklassen & 6-Stage Cyber Lake. |
| **[WORKTREE_INDEX.json](file:///C:/Users/User/Desktop/Shadow1/WORKTREE_INDEX.json)** | **Maschinenlesbarer AST- & Modulbaum** des gesamten Repositories mit Status (`DONE`/`PARTIAL`/`PLANNED`) und Datenfluss-Zielen. |
| **[00-MASTER-ARCHITECTURE-PLAN.md](file:///C:/Users/User/Desktop/Shadow1/00-MASTER-ARCHITECTURE-PLAN.md)** | Der 23 Kapitel umfassende Master-Architekturplan (inkl. Sektion 22 für alle 10 Frameworks und Sektion 23 für Unified Storage & Memory). |
| **[docs/05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md](file:///C:/Users/User/Desktop/Shadow1/docs/05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md)** | Lückenloser Übergabe- und Fortschritts-Ledger aus der Lead-Architekt-Sitzung. |
| **[GEMINI.md](file:///C:/Users/User/Desktop/Shadow1/GEMINI.md)** | Direkte Direktiven & Kontext für Gemini CLI und Antigravity IDE beim Workspace-Start. |
| **[.agents/rules/00-shadow-workspace-brain.md](file:///C:/Users/User/Desktop/Shadow1/.agents/rules/00-shadow-workspace-brain.md)** | Automatisch geladene Workspace-Rule für Antigravity IDE mit den 4 Goldenen Regeln. |

---

## 3. Vollständiges Dokumentations-Verzeichnis (`docs/`)

### 3.1 Technische Kern-Spezifikationen
- **[01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md](file:///C:/Users/User/Desktop/Shadow1/docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md)**: Spezifikation aller 10 Frameworks (Belobog, Movy, Sui Prover, Z3/cvc5, Certora cvlm, Revela, PARALLAX, Skry, Sui gRPC EDSS, Multi-Protocol Aggregator) und Rust-IPC.
- **[02_ADK_RAG_AND_FOUNDRY_IQ_MEMORY_ARCHITECTURE.md](file:///C:/Users/User/Desktop/Shadow1/docs/02_ADK_RAG_AND_FOUNDRY_IQ_MEMORY_ARCHITECTURE.md)**: Duale persistente Memory-Architektur (Google ADK RAG, Vertex Context Cache, Azure Foundry IQ, Cosmos DB Memory Store).
- **[03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md](file:///C:/Users/User/Desktop/Shadow1/docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md)**: Reale Schwachstellendatenbanken (v2.0 Master): Alle realen Exploits, 9 Sui-Sicherheitsklassen, 30 Move-Defektklassen, 6 Kanäle, Triplet-Matrix ($E \times F \times C$), UCB1 Bandit, 68 Domänen-Muster, Solodit API, Sui Foundation Audits, HackenProof $500k Bug Bounty & 6-Stage BigQuery Cyber Lake.
- **[04_ANTIGRAVITY_TUNNELING_SIDECAR_AND_MCP_BRIDGE.md](file:///C:/Users/User/Desktop/Shadow1/docs/04_ANTIGRAVITY_TUNNELING_SIDECAR_AND_MCP_BRIDGE.md)**: Tunneling- & Remote-Control-Architektur (`agy remote-control`, VS Code `code-tunnel`, Sidecars).
- **[OPENCLAW_VS_CODEX_CLI_ARCHITECTURE.md](file:///C:/Users/User/Desktop/Shadow1/docs/OPENCLAW_VS_CODEX_CLI_ARCHITECTURE.md)**: Vergleich & Hybrid-Setup (OpenClaw als 24/7 Gateway + Codex CLI als isolierter Git-Worktree Code-Worker).

### 3.2 Cloud-, Azure- & Wissens-Dokumentation
- **[AZURE_APPROVAL_MATRIX.md](file:///C:/Users/User/Desktop/Shadow1/docs/AZURE_APPROVAL_MATRIX.md)**: Gating- und Sicherheitsmatrix für Azure-Ressourcen.
- **[AZURE_PLATFORM_TODO.md](file:///C:/Users/User/Desktop/Shadow1/docs/AZURE_PLATFORM_TODO.md)**: Azure-First Backlog, Quota-Snapshots und Tenant-Kontexte.
- **[CANONICAL_BQ_GRAPH_ADK_V1.md](file:///C:/Users/User/Desktop/Shadow1/docs/CANONICAL_BQ_GRAPH_ADK_V1.md)**: BigQuery Canonical 12-Node Context Graph DDL & ISO GQL Queries.
- **[DOMAIN_KNOWLEDGE_CATALOG.md](file:///C:/Users/User/Desktop/Shadow1/docs/DOMAIN_KNOWLEDGE_CATALOG.md)**: 54 Elite Sui Move Sicherheits- und Invarianten-Muster (DOM-001 bis DOM-054).
- **[FOUNDRY_IQ_TARGET_STATE.md](file:///C:/Users/User/Desktop/Shadow1/docs/FOUNDRY_IQ_TARGET_STATE.md)**: Zielzustand der Foundry IQ Integration in Azure AI Search.
- **[FREE_TIER_RESEARCH.md](file:///C:/Users/User/Desktop/Shadow1/docs/FREE_TIER_RESEARCH.md)**: Kosten-Optimierung & Free-Tier Strategien für Spanner, BigQuery und Cosmos DB.
- **[GCLOUD_STUDIO_UND_ADK_PROMPTS.md](file:///C:/Users/User/Desktop/Shadow1/docs/GCLOUD_STUDIO_UND_ADK_PROMPTS.md)**: System-Prompts für Google AI Studio und ADK Swarm.
- **[GEMINI_ENTERPRISE_CLOUD_CODE_FIX_UND_TERRAFORM.md](file:///C:/Users/User/Desktop/Shadow1/docs/GEMINI_ENTERPRISE_CLOUD_CODE_FIX_UND_TERRAFORM.md)**: Cloud Code Companion & Terraform Setup.
- **[RESEARCH_AND_ARCHITECTURE.md](file:///C:/Users/User/Desktop/Shadow1/docs/RESEARCH_AND_ARCHITECTURE.md)**: Fundamentale Forschungsdokumentation und mathematische Grundlagen.
- **[VM_TOPOLOGIE_BELOBOG_AZURE_GCP_SSH_VPC.md](file:///C:/Users/User/Desktop/Shadow1/docs/VM_TOPOLOGIE_BELOBOG_AZURE_GCP_SSH_VPC.md)**: Hardware-, Netzwerk- und VM-Topologie.

### 3.3 Ablauf- & Implementierungs-Pläne
- **[ANLEITUNG_UND_MASTER_ROADMAP.md](file:///C:/Users/User/Desktop/Shadow1/docs/ANLEITUNG_UND_MASTER_ROADMAP.md)**: Stufen-Roadmap von L0 bis L6.
- **[IMPLEMENTATION_TODO.md](file:///C:/Users/User/Desktop/Shadow1/docs/IMPLEMENTATION_TODO.md)**: Detaillierte Implementierungs-Checklisten.
- **[IMPLEMENTATION_STATUS.md](file:///C:/Users/User/Desktop/Shadow1/docs/IMPLEMENTATION_STATUS.md)** & **[IMPLEMENTATION_NEXT_STEPS.md](file:///C:/Users/User/Desktop/Shadow1/docs/IMPLEMENTATION_NEXT_STEPS.md)**: Meilensteine und Statusberichte.
- **[OFFICIAL_SUI_SOURCE_REGISTRY.md](file:///C:/Users/User/Desktop/Shadow1/docs/OFFICIAL_SUI_SOURCE_REGISTRY.md)**: Verzeichnis aller offiziellen Sui Protokoll-Repositories.
- **[SYNTHETIC_EVAL_PROTOCOL.md](file:///C:/Users/User/Desktop/Shadow1/docs/SYNTHETIC_EVAL_PROTOCOL.md)** & **[SYNTHETIC_EVAL_REPORT.md](file:///C:/Users/User/Desktop/Shadow1/docs/SYNTHETIC_EVAL_REPORT.md)**: Synthetische Evaluierungsprotokolle für Invarianztests.

---

## 4. Quellcode-Verzeichnisstruktur

```
C:\Users\User\Desktop\Shadow1
├── rust_controller/              # High-Performance Rust Kernel
│   ├── Cargo.toml                # Dependencies (z3, tonic, serde, tokio)
│   └── src/
│       ├── main.rs               # CLI Orchestrator
│       ├── lib.rs                # Public Crate API
│       ├── generated_invariants.rs # Auto-synthetisierte E1xF2xF1 Invarianten
│       ├── belobog_runner.rs     # Belobog / Movy Concolic Fuzzing Runner
│       ├── prover_smt.rs         # Z3 / cvc5 SMT-LIB2 BitVector Treiber
│       ├── parallax_fork.rs      # Sui Mainnet Checkpoint Simulator
│       ├── multi_protocol_aggregator.rs # Multi-Hop DeFi State Aggregator
│       └── cloud_sync.rs         # Telemetrie- & Artifact-Uploader
│
├── src/sui_audit_workflow/       # Python ADK Workflow & Swarm Engine
│   ├── adk_canonical_pipeline.py # 10-Stufen Haupt-Workflow
│   ├── asi_arch_swarm.py         # 8-Rollen Multi-Agenten Controller
│   ├── cartography_and_4maps.py  # 4-Karten Graph (Program, State, Economic, Causal)
│   ├── combinatorics_engine.py   # Kombinatorischer Triplet Generator
│   ├── framework_execution_matrix.py # Capability Dispatcher
│   ├── gcp_cloud_bridge.py       # ADC, Vertex Cache & Azure Foundry Router
│   ├── knowledge_store.py        # 5 Getrennte Wissensspeicher
│   ├── mcp_server.py             # FastMCP Server (12 defensive Tools)
│   ├── memory_graph.py           # Kùzu Graphnosis Engine
│   ├── z3_formal_prover.py       # Python Z3 Solver Interface
│   └── anti_false_positive_validator.py # Falsifikator & Skeptiker
│
├── cloud_platform/               # Cloud Run, Microservices & Ingest Pipelines
│   ├── adk_openclaw_swarm_config.yaml # Master Swarm & Hardware Konfiguration
│   ├── adk_rust_coding_swarm.py  # Autonomer Rust & Move Invariant Synthesizer
│   ├── adk_swarm_app/            # FastAPI Cloud Run Microservice
│   │   └── main.py               # Live /adk/research-and-verify Endpunkt
│   ├── deploy_canonical_12node_graph.py # BigQuery Property Graph Deployer
│   ├── bulk_corpus_bigquery_and_vertex_ingest.py # Multi-Source RAG Ingest
│   ├── live_online_cyber_lake_ingest.py # Live Sui Mainnet Harvester
│   └── vuln_intelligence_lake_ingest.py # Cyber Lake Schwachstellen Ingest
│
├── packages/                     # Move Pakete & Test Targets
│   ├── navi_prime_defensive_audit/ # Live NAVI Prime Lending Audit Suite
│   └── navi_prime_mock/          # Lokales Test Mocking Paket
│
├── external_frameworks/          # Integrierte Externe Frameworks
│   ├── sui-prover/               # Asymptotic Sui Move Prover mit Boogie & Z3
│   └── sui-lending-protocol/     # Suilend Smart Contracts & Testnet Harness
│
└── data/                         # Lokale Caches & Wissensdatenbanken
    ├── knowledge/                # 54 Domain Patterns & Framework Capabilities
    └── memory/                   # Sophia III SQLite Trajektorien
```

---

## 5. Schnellstart & Wichtigste Befehle

### 5.1 Lokale Invarianten-Prüfung ausführen
```powershell
cargo run --manifest-path rust_controller/Cargo.toml -- --check-invariants
```

### 5.2 Autonome Code-Synthese in Git-Worktree (Codex CLI)
```powershell
git worktree add -b feat/invariants ..\Shadow1-worktree
cd ..\Shadow1-worktree
codex exec --sandbox workspace-write --approval-mode auto "Synthetisiere E1-F2-F1 Invarianten in generated_invariants.rs"
cargo check --manifest-path rust_controller/Cargo.toml
```

### 5.3 OpenClaw 24/7 Gateway steuern
```powershell
openclaw gateway start
openclaw gateway status
openclaw mcp serve --port 18790
```

### 5.4 Cloud Run Swarm Verifikation starten
```powershell
gcloud run jobs execute shadow-adk-verifier --project=shadow-9cd16 --region=europe-west3
```

---

*Für alle weiteren Details und operative Workflows konsultiere stets den [00-NAVIGATION-HUB.md](file:///C:/Users/User/Desktop/Shadow1/00-NAVIGATION-HUB.md).*
