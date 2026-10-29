# AGENTS.md: Project SHADOW Universal Agent Context & Directives
**Project SHADOW — Autonomous Sui Move Bug Bounty & Formal Verification Engine**  
**Version:** 2026-10-29  
**GCP Context:** `shadow-9cd16` (Primary) / `shadow-511912` (Fallback)  
**Azure Context:** `056f0c00-cda9-4805-8226-ac436a76af0c` (`ersi-resource/ersi`)  

---

## Mandatory First Read (Single Entry Point)

Every AI agent (Antigravity IDE, Antigravity Desktop, OpenAI Codex CLI, OpenClaw, Google ADK Swarm, Azure AI Foundry IQ, Claude Sonnet/Opus, Gemini 3.8 Flash / Argon) MUST read these index files first before taking action:

1. **[00-NAVIGATION-HUB.md](file:///C:/Users/User/Desktop/Shadow1/00-NAVIGATION-HUB.md)** — Canonical Navigation Hub linking all specifications, memory architectures, and source modules.
2. **[WORKTREE_INDEX.json](file:///C:/Users/User/Desktop/Shadow1/WORKTREE_INDEX.json)** — Machine-readable AST & module worktree index (`DONE`, `PARTIAL`, `PLANNED`).
3. **[docs/05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md](file:///C:/Users/User/Desktop/Shadow1/docs/05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md)** — Complete Chat Handover & Progress Ledger from the Lead Architect session.
4. **[00-MASTER-ARCHITECTURE-PLAN.md](file:///C:/Users/User/Desktop/Shadow1/00-MASTER-ARCHITECTURE-PLAN.md)** — Full 23-Section Master Architecture Plan (including Section 22: All 10 Verification Frameworks & Rust Controller, and Section 23: Multi-Tier Storage & Graph Memory).
5. **[README.md](file:///C:/Users/User/Desktop/Shadow1/README.md)** — Full workspace directory and quickstart commands.

---

## Core Operational Directives

1. **Role & Token Discipline**:
   - Act as Lead Architect, Planner, and Verifier; delegate heavy file scans, web research, decompilation, and code synthesis to subagents (`Model="flash"`, Claude, Codex CLI, OpenClaw, or ADK workers).
2. **10 Verification Frameworks & Dataflow into 5 Knowledge Stores**:
   - **Belobog** (Concolic PTB Engine), **Movy** (MoveBit Fuzzer), **Sui Move Prover** (Asymptotic), **Boogie** (Verification IR), **Z3 / cvc5** (SMT-LIB2 BitVector/FP Solver), **Certora Sui Prover**, **Revela** (Bytecode Decompiler), **PARALLAX / `sui-fork`**, **Skry / `tree-sitter-move`**, **Sui gRPC / GraphQL EDSS**.
   - Full specification: [docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md](file:///C:/Users/User/Desktop/Shadow1/docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md).
3. **3-Tier Memory & Graph Architecture (Local + GCP + Azure)**:
   - **Layer 1 (Local Hot Memory)**: Sophia-3 Episodic SQLite (`data/memory/asi_arch_memory.db`), Kùzu/Graphnosis Embedded Property Graph, PUMA Symbolic Rules, 5 Separated Knowledge Stores (`DokuwissenStore`, `CodewissenStore`, `LaufzeitwissenStore`, `VerifikationswissenStore`, `GraphwissenStore`).
   - **Layer 2 (GCP Cloud Graph & RAG)**: BigQuery 64-table dataset `shadow-511912.shadow_asi_arch` (12-Node Context Graph, 4-Map Non-Linear Graph, `master_architecture_plan_store`, `ray_prover_results`), Vertex AI RAG (`VertexAiRagMemoryService`) & Context Cache (`shadow-4map-context`), GCS `gs://shadow-511912-asi-arch-artifacts`.
   - **Layer 3 (Azure Foundry IQ & Cosmos DB)**: Azure AI Search (`12333`) Foundry IQ Knowledge Base (`sui-move-security`) + Azure Cosmos DB (`ers`) Vector & Graph Memory + Foundry Model Router (`GPT-6.1 Sol`, `Astra`, `DeepSeek-R1`).
   - Full specification: [docs/02_ADK_RAG_AND_FOUNDRY_IQ_MEMORY_ARCHITECTURE.md](file:///C:/Users/User/Desktop/Shadow1/docs/02_ADK_RAG_AND_FOUNDRY_IQ_MEMORY_ARCHITECTURE.md).
4. **Real Sui/Move Vulnerability Databases**:
   - Solodit API, MoveBit, OtterSec, Zellic, Certora, HackenProof, Immunefi, DeFiHackLabs.
   - Full specification: [docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md](file:///C:/Users/User/Desktop/Shadow1/docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md).
5. **Tunneling, Sidecars & Direct MCP**:
   - Full specification: [docs/04_ANTIGRAVITY_TUNNELING_SIDECAR_AND_MCP_BRIDGE.md](file:///C:/Users/User/Desktop/Shadow1/docs/04_ANTIGRAVITY_TUNNELING_SIDECAR_AND_MCP_BRIDGE.md).
