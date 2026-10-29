# GEMINI.md: Project SHADOW Workspace Context & Directives
**Project SHADOW — Autonomous Sui Move Bug Bounty & Formal Verification Engine**  
**Version:** 2026-10-29  
**GCP Context:** `shadow-9cd16` (Primary) / `shadow-511912` (Fallback)  
**Azure Context:** `056f0c00-cda9-4805-8226-ac436a76af0c` (`ersi-resource/ersi`)  

---

## Workspace Quick Navigation

> [!IMPORTANT]
> **PRIMARY TECHNICAL SPECIFICATIONS (MANDATORY READING FOR ALL AGENTS):**
> 1. [docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md](file:///C:/Users/User/Desktop/Shadow1/docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md) — Comprehensive technical specification of all 10 analysis frameworks (Belobog, Movy, Sui Move Prover, Boogie, Z3/cvc5, Certora cvlm, Revela, PARALLAX, Skry/tree-sitter, Sui gRPC EDSS) with exact CLI invocations, tuning flags, AST/bytecode transforms, IPC schemas, and 5 knowledge store mappings.
> 2. [docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md](file:///C:/Users/User/Desktop/Shadow1/docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md) — Real Sui & Move Vulnerability Databases (v2.0 Master): Real exploit post-mortems (Cetus $223M, Nemo $2M, Sui Bridge, NAVI Prime, Typus, Bucket, DeepBook), 9 Sui security taxonomy classes, 30 Move defect classes, 6 touch channels, Triplet Prioritization ($E \times F \times C$, Rank #1 $E1 \times F2 \times F1$), UCB1 contextual bandit, 68 domain catalog patterns, and 6-stage BigQuery Cyber Lake ingestion pipeline.

- **Central Navigation Hub**: [00-NAVIGATION-HUB.md](file:///C:/Users/User/Desktop/Shadow1/00-NAVIGATION-HUB.md)
- **Machine-Readable Worktree Index**: [WORKTREE_INDEX.json](file:///C:/Users/User/Desktop/Shadow1/WORKTREE_INDEX.json)
- **Chat Handover & Progress Ledger**: [docs/05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md](file:///C:/Users/User/Desktop/Shadow1/docs/05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md)
- **Master Architecture Plan (23 Sections)**: [00-MASTER-ARCHITECTURE-PLAN.md](file:///C:/Users/User/Desktop/Shadow1/00-MASTER-ARCHITECTURE-PLAN.md)
- **Additional Technical Specifications**:
  - [docs/02_ADK_RAG_AND_FOUNDRY_IQ_MEMORY_ARCHITECTURE.md](file:///C:/Users/User/Desktop/Shadow1/docs/02_ADK_RAG_AND_FOUNDRY_IQ_MEMORY_ARCHITECTURE.md) (Multi-Tier Storage & Graph Memory)
  - [docs/04_ANTIGRAVITY_TUNNELING_SIDECAR_AND_MCP_BRIDGE.md](file:///C:/Users/User/Desktop/Shadow1/docs/04_ANTIGRAVITY_TUNNELING_SIDECAR_AND_MCP_BRIDGE.md) (Tunneling & Sidecars)
  - [docs/OPENCLAW_VS_CODEX_CLI_ARCHITECTURE.md](file:///C:/Users/User/Desktop/Shadow1/docs/OPENCLAW_VS_CODEX_CLI_ARCHITECTURE.md) (OpenClaw + Codex CLI Hybrid Setup)

---

## Core Operational Directives

1. **Role**: Lead Architect & Chief Scientist (Argon). Evaluates 15-line compressed evidence packets, supervises verification campaigns, enforces dual-framework falsification.
2. **Compute Strategy**:
   - Local PC (16 GB RAM): Control-Plane only. AST walks, local SQLite (Sophia III), Kùzu graph queries.
   - Cloud Run (GCP europe-west3): Heavy Fuzzing (Belobog, Movy) & Prover (Z3, Boogie).
   - Azure AI Foundry (`ersi-resource/ersi`): 500k TPM Tier for `GPT-6.1 Sol`, `Astra`, `DeepSeek-R1`.
3. **Execution Division**:
   - **OpenClaw**: 24/7 background gateway daemon, Sui gRPC streaming, Telegram alert channel, MCP server export.
   - **Codex CLI**: Dedicated in-repo code/spec generation worker running in isolated Git worktrees (`.git/worktrees/`) with OS-level sandboxing (`--sandbox workspace-write`).
   - **Google ADK Swarm**: Cloud Run microservice orchestrating parallel container verification jobs.
4. **Active MCP Servers in Antigravity**:
   - `sui-shadow-audit-local` (Python FastMCP with 12 defensive audit tools)
   - `azure-mcp-server` (Azure CLI / Cloud Services)
   - `github-mcp-server` (GitHub PR, Issues, Code Search)
   - `datacloud_spanner_remote` & `datacloud_bigquery_remote` (Google Cloud Data Plane)
   - `gdk` & `gemini-api-docs` (Official Developer Knowledge)
