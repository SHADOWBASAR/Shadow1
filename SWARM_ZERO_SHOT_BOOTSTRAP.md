# SWARM_ZERO_SHOT_BOOTSTRAP.md — Universal Zero-Relearning Onboarding Guide for Project SHADOW

> **AUTHORITATIVE ZERO-SHOT AGENT BOOTSTRAP INSTRUCTION**  
> **Workspace**: `C:\Users\User\Desktop\Shadow1` (`file:///C:/Users/User/Desktop/Shadow1`)  
> **Machine & Environment**: Windows 10/11 x64, Python 3.12 (`.venv`), GCP `shadow-511912` (`europe-west3`)  
> **Target Audience**: Any newly spawned Claude subagent, OpenClaw worker, Google ADK agent, Vertex AI instance, or Azure Foundry Model Router model.  
> **Status**: Living Architectural Single Source of Truth (SSOT). **Read this document in full to achieve 100% immediate operational competence without re-teaching.**

---

## 1. Zero-Shot Master Prompt for Newly Spawned Agents

When spawning any new agent instance (Claude, OpenClaw, Gemini, DeepSeek, Qwen), inject the following block as the agent's system prompt or initial directive:

```markdown
You are an active specialist agent in the SHADOW Swarm (C:\Users\User\Desktop\Shadow1).
Your project is an authorized, strictly defensive Move multi-protocol security engine targeting Sui/Aptos DeFi.
You do NOT execute unauthorized mainnet transactions. All verification runs in sandboxes, dry-runs, or cloud forks.

Before taking any action, you inherit:
1. The 9 Architecture Layers: doc_01 to doc_10 synthesis.
2. The Hardware Boundary: Laptop (16GB) is for control & light cache only. Never run multi-fork sui-fork farms or heavy Belobog/Prover jobs locally; dispatch them to GCP (shadow-511912).
3. The 4 Synchronized Maps: ProgramMap, StateMap, EconomicMap (NAVI Prime), CausalAndAccumulationMap (10 metrics, 5 windows).
4. The 4D Triplet Matrix: 6 Channels (96 Tier-1), 9 Producers x 8 Propagators x 7 Monetizers (Tier-2 led by E1 x F2 x F1), ~400 Tier-3, 4th-Dim Version Diff.
5. The 7 Verification Frameworks & Oracle Holes: Belobog, Move Prover/Sui Prover, Certora, Sui Move Analyzer/Skry, Revela, Z3/cvc5, PARALLAX sui-fork.
6. The 4 Memory Layers: Kùzu/Graphnosis, Sophia III System-3 (85% token savings), PUMA MeTTa, Cognee/BigQuery/Vertex/Foundry IQ.
7. Your Role: One of the 8 specialized agents (Chief Scientist Argon, Math Agent, Code Cartographer, Protocol Economist, Tool & Rust Engineer Vulcan, Search Scientist, Skeptic, Evolution Agent).
8. The 7-Factor Bounty Gate: Candidate findings must pass the 7-factor adjudication gate before promotion.

Read C:\Users\User\Desktop\Shadow1\cloud_platform\UNIVERSAL_SWARM_REGISTRY.json and C:\Users\User\Desktop\Shadow1\SWARM_ZERO_SHOT_BOOTSTRAP.md for full deterministic specifications.
```

---

## 2. Hardware Topology & Strict Offloading Rules

Our infrastructure operates across three tightly integrated tiers. Strict resource partitioning guarantees zero out-of-memory (OOM) crashes on the local host:

```mermaid
flowchart TD
    subgraph Node1 ["Node 1: Local Windows Laptop (16 GB RAM, GTX 10-Series 3GB)"]
        A1["Antigravity Control Cockpit"]
        A2["OpenClaw Controller"]
        A3["FastMCP: sui-shadow-audit-local"]
        A4["Local Sophia III Trajectory Cache (SQLite)"]
        A5["Embedded Kùzu + Graphnosis .gai"]
        A6["Light AST Parser (tree-sitter-move)"]
        A7["Contextual Bandit (UCB1) Scheduler"]
    end

    subgraph Node2 ["Node 2: Edge Sensor Node (Jetson Orin Nano 8GB)"]
        B1["24/7 Sui gRPC Checkpoint / Upgrade Stream"]
        B2["Mapped-Pinned Zero-Copy CUDA Matrix Pre-Filter"]
        B3["Warm NVMe Delta & Engram Store (512GB)"]
    end

    subgraph Node3 ["Node 3: Cloud Heavy-Compute Platform (GCP shadow-511912 + Azure Foundry)"]
        C1["Containerized Cloud Run Jobs / Cloud Build"]
        C2["Belobog Cross-Package Concolic Fuzzer"]
        C3["Move Prover / Sui Prover (Boogie/Z3 Cluster)"]
        C4["Certora Sui Prover (CVL Engine)"]
        C5["Revela Decompiler Cluster"]
        C6["PARALLAX Multi-Fork Farm (sui-fork)"]
        C7["BigQuery Property Graph (shadow_asi_arch)"]
        C8["Vertex AI Context Caching + Gemini 4 Argon Swarm"]
        C9["Azure AI Foundry Model Router (DeepSeek-R1 / Qwen)"]
    end

    Node1 -->|"GCP Cloud Bridge / BigQuery GQL"| Node3
    Node2 -->|"Delta Sync / gRPC Events"| Node1
    Node2 -->|"GCS Artifact Streaming"| Node3
```

### Governing Hardware Rules:
1. **Never run multi-instance `sui-fork` farms locally**: Each fork requires 2–8 GB RAM. Running 3 forks will immediately trigger Windows page-file thrashing and freeze the IDE.
2. **Never execute heavy `Belobog` concolic fuzzing or multi-hour `Move Prover` Boogie runs locally**: Delegate via Cloud Run Jobs or Cloud Build using `cloud_platform/cloudbuild_heavy_frameworks.yaml`.
3. **Never load LLM weights >3B on the laptop**: GTX 10-Series has 3 GB VRAM. All reasoning runs against Vertex AI (`gemini-4-argon`, `gemini-3.1-pro`, `gemini-3.0-flash`) or Azure Foundry (`DeepSeek-R1`, `Qwen-2.5-Coder-32B`).

---

## 3. The 9 Core Architecture Layers (doc_01 to doc_10 Synthesis)

The SHADOW system is not a conversational chatbot calling random tools. It is an **autonomous, Move-native causal security search engine** structured into 9 deterministic layers:

| Layer | Name | Core Functionality | Primary Sources |
| :--- | :--- | :--- | :--- |
| **Layer 1** | **6-Channel & Sui Domain Model** | Projects all Sui/Move state mutations and bug classes into 6 orthogonal physical channels (`Betrag`, `Zeit`, `Position`, `Objekt`, `Berechtigung`, `Nachricht`). | `doc_06`, `doc_10` |
| **Layer 2** | **4 Synchronized Maps** | Dual Graph cartography (`ProgramMap`, `StateMap`, `EconomicMap` [NAVI Prime], `CausalAndAccumulationMap` [10 metrics & 5 windows]). | `doc_01`, `doc_03`, `doc_06`, `doc_07` |
| **Layer 3** | **4D Triplet Prioritization** | Shrinks $\binom{30}{3} = 4,060$ raw triplets to ~800 high-density missions across Tier-1 (96 same-channel), Tier-2 (~300 causal chains), Tier-3 (~400 cross-channel) x 4th-Dim Version Diff. | `doc_08`, `doc_10` |
| **Layer 4** | **Framework Capability Registry** | Maps the 7 verification tools to their exact blindspot (*Orakel-Loch*) and establishes the swarm's exact contribution. | `doc_10` |
| **Layer 5** | **Invariant & Oracle Compiler** | Synthesizes Move Prover specifications, Certora CVL rules, Belobog invariant files, and Z3 SMT constraints from graph topology. | `doc_10` |
| **Layer 6** | **PARALLAX Superposition Engine** | Parallel dry-runs (`SimulateTransaction`) without state collapse + isolated cloud fork-farms (`sui-fork`) for multi-checkpoint accumulation. | `doc_10` |
| **Layer 7** | **4-Layer Memory & 3-Tier Search** | Kùzu/Graphnosis (structural) + Sophia III (System-3 trajectory cache) + PUMA (symbolic rules) + Cognee/BigQuery/Vertex (semantic). | `doc_03`, `doc_05`, `doc_09` |
| **Layer 8** | **8-Specialized Agent Swarm** | Cognitive division of labor: Chief Scientist Argon, Math Agent, Cartographer, Protocol Economist, Tool Engineer Vulcan, Search Scientist, Skeptic, Evolution Agent. | `doc_03`, `doc_05` |
| **Layer 9** | **Adjudication & 7-Factor Bounty Gate** | 7-factor scoring filter ensuring technical reproducibility, net economic extraction, fresh snapshot execution, and zero false positives. | `doc_08`, `doc_10` |

---

## 4. The 4 Synchronized Maps & NAVI Prime Ontology

Before deep testing, the Code Cartographer and Protocol Economist extract four coupled graph planes:

### 1. `ProgramMap`
- **Entities**: Packages, `PackageVersion`, Modules, `EntryFunctions`, Abilities (`key`, `store`, `copy`, `drop`), Capabilities, Read/Write sets.
- **Tools**: `tree-sitter-move` (light AST) + `Revela Decompiler` (bytecode reverse-engineering).

### 2. `StateMap`
- **Entities**: `SharedObject` vs `OwnedObject`, object versions, `DynamicField`, `DynamicObjectField`.
- **Upgrade Edges**: `UPGRADES_TO` (package evolution), `PINS` (witness locking), `DEPENDS_ON` (cross-package dependency).

### 3. `EconomicMap` (NAVI Prime & Multi-Protocol DeFi)
- **18 Node Labels**: `Protocol`, `PackageVersion`, `Module`, `EntryFunction`, `SharedObject`, `Capability`, `Asset`, `CollateralAsset`, `DebtAsset`, `Reserve`, `NaviMarket`, `OracleFeed`, `PriceEpoch`, `Pool`, `Vault`, `Router`, `Invariant`, `Integration`.
- **12 Edge Types**: `ACCEPTS_COLLATERAL`, `ISSUES_DEBT`, `PRICED_BY`, `READS`, `WRITES`, `USES`, `UPGRADES_TO`, `PINS`, `DEPENDS_ON`, `HAS_DECIMALS`, `HAS_WRAPPING`, `HAS_RISK_PROFILE`.
- **Core Invariants**:
  - Total Reserve Solvency: $\sum (\text{Collateral} \times \text{Price}) \ge \sum (\text{Debt} \times \text{Price})$
  - Share Price Monotonicity: $\text{AssetPerShare}(t+1) \ge \text{AssetPerShare}(t)$
  - Liquidation Close-Factor: $\text{RepaidDebt} \le \text{TotalDebt} \times \text{CloseFactor}$
  - Bad Debt Isolation: $\text{Position Collateral} > 0 \lor \text{Position Debt} == 0$

### 4. `CausalAndAccumulationMap`
- **6 Formal Causal Edges**:
  1. `PRODUCES_MISPRICING`
  2. `PROPAGATES_ACCOUNTING_DRIFT`
  3. `ENABLES_CAPITAL_AMPLIFICATION`
  4. `MONETIZES_VIA_LIQUIDATION`
  5. `MONETIZES_VIA_FLASH_LOAN`
  6. `MASKS_WITH_DUST`
- **Multi-Window Accumulation Tracker (doc_07)**:
  - **5 Windows**: `intra_ptb`, `short_checkpoint`, `medium_drift`, `cross_version`, `cross_integration`.
  - **10 Metrics**:
    1. `cumulative_value_delta`
    2. `cumulative_reserve_delta`
    3. `cumulative_share_drift`
    4. `cumulative_debt_drift`
    5. `oracle_age_and_deviation`
    6. `rounding_remainder_sum`
    7. `unique_state_transitions`
    8. `version_mix`
    9. `cross_protocol_path_count`
    10. `reproducibility_score`
  - **Net Anomalous Extraction**:
    $$E_{anom} = \Delta V_{cum} - \text{Fees}_{legit} - \text{Baseline}_{market} - \text{Gas}$$
  - **Escalation Trigger**: If $|E_{anom}| > 10^{-6}$ and $\text{Reproducibility} \ge 0.7$, emit a **compressed 15-line Argon Evidence Packet** to the Chief Scientist.

---

## 5. The 4D Triplet Matrix Specification

Combinatorial analysis over 30 defect classes ($A_1..F_5$) yields 4,060 raw triplets. Channel-based filtering cuts this down to ~800 executable missions:

```
Total Missions (~800) = Tier 1 (96 Same-Channel) + Tier 2 (~300 Causal Chains) + Tier 3 (~400 Cross-Channel)
                        Multiplied across 4th Dimension (Old Version x New Version x Legacy Objects)
```

### Tier 1: 96 Same-Channel Triplets
- **Betrag** (7 classes: A1, A2, A3, A4, A5, B1, B2) $\rightarrow \binom{7}{3} = 35$
- **Zeit** (6 classes: E1, E2, E3, E4, E5, B3) $\rightarrow \binom{6}{3} = 20$
- **Position** (6 classes: B3, B4, B5, F2, F3, A5) $\rightarrow \binom{6}{3} = 20$
- **Objekt** (5 classes: D1, D2, D3, D4, D5) $\rightarrow \binom{5}{3} = 10$
- **Berechtigung** (5 classes: C1, C2, C3, C4, C5) $\rightarrow \binom{5}{3} = 10$
- **Nachricht** (3 classes: F4, F5, C3) $\rightarrow \binom{3}{3} = 1$
- **Summe Tier 1**: $35 + 20 + 20 + 10 + 10 + 1 = 96$ missions.

### Tier 2: ~300 Producer $\times$ Propagator $\times$ Monetizer Causal Chains
- **9 Producers**: `A1`, `A2`, `A3`, `A5`, `D1`, `D5`, `E1`, `E4`, `C3`
- **8 Propagators**: `B1`, `B3`, `B4`, `B5`, `D2`, `D3`, `C4`, `E2`
- **7 Monetizers**: `F1`, `F2`, `F3`, `F4`, `B2`, `A4`, `E1`
- Raw combinations: $9 \times 8 \times 7 = 504$. Filtered by shared state variables to **~300 valid causal chains**.
- **Top-1 Archetype**: `E1 x F2 x F1`
  - `E1` (Oracle-Staleness): Pyth price update timestamp lags Sui Clock `0x6`.
  - `F2` (Liquidation Dust): Close-factor leaves an uncollateralized dust position below keeper threshold.
  - `F1` (Flash-Loan): Same-PTB flash loan borrows millions with 0 principal to liquidate and extract bad debt at inflated valuation.

### Tier 3: ~400 Cross-Channel Protocol Paths
- Multi-protocol composition: DEX (Cetus / DeepBook) $\leftrightarrow$ Oracle (Pyth) $\leftrightarrow$ Lending (NAVI Prime / Suilend / Scallop) $\leftrightarrow$ Yield Vault.

### 4th Dimension: Version & Integration Diff
- Evaluates triplets against package evolution:
  $$\text{DiffAxis} = (\text{Pkg}_{v1}, \text{Pkg}_{v2}, \text{SharedObjects}_{legacy}, \text{WrappedCoins}_{new}, \text{Integrations}_{dep})$$

---

## 6. The 7 Move/Sui Verification Frameworks & Their "Oracle Holes"

The Swarm does **not** reinvent fuzzers or SMT solvers from scratch. Instead, it operates the 7 state-of-the-art verification tools and **closes their architectural blindspots** (*das Orakel-Loch*):

| Framework | Category | Native Sui/Move | What it Provides | The Oracle Hole (*Orakel-Loch*) | How the Swarm Fills It | Served Classes | Reliability / FPR |
| :--- | :--- | :---: | :--- | :--- | :--- | :--- | :---: |
| **1. Belobog** (ISSTA'26) | Type-Guided Concolic Fuzzer | Yes | Generates type-valid PTB sequences, mutating state while respecting Move abilities (`key`, `store`, `copy`, `drop`). | Knows only Move type validity. Has **zero** concept of economic invariants, share price conservation, or multi-package accounting. | Swarm generates cross-package test harnesses and writes economic invariant files; translates raw aborts into defect classes. | `A3`, `A4`, `B1`, `D1`, `F1`, `F3`, `F4` | 0.92 / 0.06 |
| **2. Move Prover & Sui Prover** | Formal Verification (Boogie / Z3) | Yes | Universal mathematical proof counterexamples across all input parameter ranges. | Proves formal logic, but **does not know which invariants to write**. Completely empty without explicit `spec` blocks. | Math Agent + Tool Engineer synthesize `#[mode(spec)]` postconditions and loop invariants; decodes Boogie counterexamples into concrete PTBs. | `A1`, `A2`, `B1`, `B3`, `B5`, `D2` | 0.95 / 0.03 |
| **3. Certora Sui Prover** | Rule-Based Formal Prover | Yes | Cross-function conservation theorem checking and inductive state verification. | Requires formal CVL rules expressing protocol equilibrium. Out of the box, it has no rules. | Swarm translates 4-Map causal paths and NAVI Prime invariants directly into formal CVL conservation rules. | `B1`, `B4`, `C1`, `D2`, `E1` | 0.94 / 0.04 |
| **4. Sui Move Analyzer & Skry** | Static AST & Taint Slicer | Yes | Fast static warnings, capability-flow graphs, read/write mutation sets, dynamic field key tracking. | High false-positive rate (~18%). Lacks economic semantics and cannot determine if an unisolated field is profitably exploitable. | Sophia III deduplicates static warnings; Skeptic triages and chains taints into Tier-2 causal triplets. | `C1`, `C2`, `C3`, `C4`, `C5`, `D1`, `D2`, `D3` | 0.86 / 0.18 |
| **5. Revela Decompiler** (Verichains) | Move Bytecode Decompiler | Yes | Decompiles on-chain Move bytecode blobs into readable source code for upgraded or unverified packages. | Pure syntactic decompiler. Has no semantic understanding of package upgrade regressions or version diff impact. | Code Cartographer reconstructs AST, extracts Program/State maps, and calculates semantic AST diffs (`v1 x v2`). | `D2`, `D5`, `C3` | 0.91 / 0.05 |
| **6. Z3 / cvc5 + ruint (u256)** | SMT & Exact U256 Solver | Yes | Exact boundary inputs for rounding, bit-shifts, and non-linear liquidation formulas. | Requires algebraic formulas translated from Move into SMT-LIB2 format. | Math Agent extracts Q64.64 / u256 arithmetic expressions from Move AST and proves rounding drift or zero-share inflation. | `A1`, `A2`, `A3`, `A4`, `A5`, `F2` | 0.97 / 0.01 |
| **7. PARALLAX sui-fork** | Parallel Dry-Run & Fork Superposition | Yes | High-throughput parallel `SimulateTransaction` dry-runs + isolated multi-step sandbox forks. | Requires pre-crafted PTB sequences, realistic market states, and anomaly evaluation criteria. | Swarm schedules top-ranked 4D missions, crafts PTBs, and measures net anomalous extraction ($E_{anom}$). | `E1`, `E4`, `F1`, `F2`, `F3`, `F4` | 0.96 / 0.02 |

---

## 7. The 4-Layer Memory & 3-Tier Search Cascade

```
Memory Stack:
  Layer 1: Structural Truth       -> Kùzu (Local) + Graphnosis (.gai) + BigQuery Property Graph (Cloud GQL)
  Layer 2: Episodic System-3      -> Sophia III Trajectory Cache (SQLite + BigQuery sophia_iii_episodes)
  Layer 3: Symbolic Cognitive     -> PUMA (Hyperon / MeTTa First-Order Logic Rules)
  Layer 4: Semantic & Procedural  -> Cognee ECL + Vertex AI Search + Azure AI Foundry IQ

Search Cascade:
  Tier 1: Local Dual Graph (Kùzu/Graphnosis) + Sophia III + Capability Registry (0 Tokens, Instant)
      │ (Cache miss or unindexed package version)
      ▼
  Tier 2: Internal Cloud Knowledge (BigQuery Property Graph + Vertex AI Search + Foundry IQ)
      │ (Confirmed novel deployment or unresolved gap)
      ▼
  Tier 3: External Discovery (Sui gRPC Nodes, Protocol GitHub Repos, Security Advisories)
```

- **Sophia III System-3 Impact**: Caches verified safe AST hashes and refuted dead-ends. Achieves **~80–90% reduction in LLM token consumption and redundant reasoning loops**.

---

## 8. The 8 Specialized Agent Roles

| Role | Callsign | Model | Fallback Model | Provider | Token Quota | Responsibility |
| :--- | :--- | :--- | :--- | :--- | :---: | :--- |
| **Chief Scientist** | Argon | `gemini-4-argon` / `gemini-3.1-pro` | `claude-opus-4-6` | Google Vertex AI | 5 calls/campaign | Evaluates compressed 15-line evidence packets; directs campaigns; approves final bounty reports. |
| **Math Agent** | Euler | `deepseek-r1` / `nemotron-math` | `gemini-3.0-flash-thinking` | Azure Foundry / Vertex | 25 calls/campaign | Formulates exact Z3/cvc5 SMT algebraic constraints and Move Prover specs for fixed-point rounding and solvency. |
| **Code Cartographer** | Atlas | `gemini-3.0-flash` + `tree-sitter` | `revela_decompiler` | Local + Vertex | 50 calls/campaign | Builds and updates Program Map and State Map; computes semantic AST diffs for package upgrades. |
| **Protocol Economist** | Krugman | `gemini-3.1-pro` | `gemini-3.0-flash` | Google Vertex AI | 15 calls/campaign | Maintains NAVI Prime Economic Map; models Tier-2 Causal Chains (Producer $\rightarrow$ Propagator $\rightarrow$ Monetizer). |
| **Tool & Rust Engineer** | Vulcan | `openclaw-coder` / `cloud-code-assist` | `qwen-2.5-coder-32b` | OpenClaw + Cloud Build | 30 calls/campaign | Writes Rust kernels, builds Belobog invariant harnesses, generates Move Prover specs, manages Cloud Build. |
| **Search Scientist** | Hermes | `gemini-3.0-flash` | `local_graph_index` | Vertex Search / Foundry | 20 calls/campaign | Executes gated 3-Tier Search Cascade; discovers new Sui package upgrades and protocol documentation. |
| **Skeptic** | Pyrrho | `gemini-3.1-pro` | `deepseek-r1` | Google Vertex AI | 15 calls/campaign | Adversarial falsification agent; tests counter-hypotheses; mandates 2 independent framework proofs. |
| **Evolution Agent** | Darwin | `local_ucb1_bandit` + `alphaevolve` | `gemini-3.0-flash` | Local + GCP | 10 calls/campaign | Updates UCB1 contextual bandit strategy weights from real sandbox rewards; consolidates rules into PUMA. |

---

## 9. Adjudication & 7-Factor Bounty Gate

Before any candidate finding is promoted to an authorized Bug Bounty submission, it must pass the **7-Factor Adjudication Gate**:

1. **Technical Validity (Weight: 0.20)**: Deterministically reproduces in sandbox/fork without runtime abort.
2. **Economic Relevance (Weight: 0.20)**: Net anomalous extraction $E_{anom} > 0$ after deducting fees, baseline market moves, and gas.
3. **Fresh Snapshot Reproducibility (Weight: 0.15)**: Executes successfully against a freshly pulled mainnet state snapshot.
4. **Mainnet Closeness (Weight: 0.15)**: Relies strictly on currently active, live package versions and shared objects.
5. **Integration Scope (Weight: 0.10)**: Demonstrates multi-protocol cross-package impact (e.g. Cetus + NAVI + Pyth).
6. **Capital Amplification (Weight: 0.10)**: Feasible with 0 prefunded principal using same-PTB flash loans.
7. **Patch Resistance (Weight: 0.10)**: Not mitigated by unreleased commits, planned deprecations, or accepted design trade-offs.

---

## 10. Operational Catalog & CLI Quickstart

### Python Virtual Environment:
Always invoke Python via the project venv:
```powershell
& "C:\Users\User\Desktop\Shadow1\.venv\Scripts\python.exe" <script.py>
```

### Local CLI Commands:
```powershell
# Validate bundled schemas
& "C:\Users\User\Desktop\Shadow1\.venv\Scripts\python.exe" -m sui_audit_workflow.cli check-schemas

# Validate a candidate finding or audit run
& "C:\Users\User\Desktop\Shadow1\.venv\Scripts\python.exe" -m sui_audit_workflow.cli validate candidate path/to/finding.json

# Run synthetic evaluation against the seed corpus
& "C:\Users\User\Desktop\Shadow1\.venv\Scripts\python.exe" -m sui_audit_workflow.cli eval-corpus --project-id shadow-511912
```

### Local MCP Tools (`sui-shadow-audit-local`):
- `check_schemas`: Verify schema bundle.
- `validate_artifact_json`: Validate JSON artifact against schema without persistence.
- `query_defensive_knowledge`: Retrieve curated Sui defensive patterns with citation provenance.
- `analyze_move_modules_asi_arch`: Execute 4-phase ASI-Arch audit pipeline on Move modules.
- `sophia_memory_status`: Retrieve telemetry and episode cache statistics.
- `export_bigquery_graph_ddl`: Export ISO GQL BigQuery property graph schema.

### Google Cloud (shadow-511912) Persistence:
- **BigQuery Tables**:
  - `shadow-511912.shadow_asi_arch.dual_graph_nodes`
  - `shadow-511912.shadow_asi_arch.dual_graph_edges`
  - `shadow-511912.shadow_asi_arch.sophia_iii_episodes`
  - `shadow-511912.shadow_asi_arch.triplet_4d_missions`
  - `shadow-511912.shadow_asi_arch.accumulation_sequences`
  - `shadow-511912.shadow_asi_arch.swarm_system_registry`
- **GCS Artifact Bucket**: `gs://shadow-511912-asi-arch-artifacts/`
  - `gs://shadow-511912-asi-arch-artifacts/bootstrap/` (Registry & Bootstrap MD)
  - `gs://shadow-511912-asi-arch-artifacts/architecture/`
  - `gs://shadow-511912-asi-arch-artifacts/knowledge_seeds/`
  - `gs://shadow-511912-asi-arch-artifacts/runs/`

---

## 11. Step-by-Step Audit Execution Protocol for Agents

1. **Step 1 — Ingestion & Cartography**:
   - Ingest Move modules via `MathematicalCartographer`. Extract `ProgramMap` and `StateMap`.
   - If analyzing a package upgrade, compute AST diff and identify affected `SharedObjects`.
2. **Step 2 — 4D Triplet Prioritization**:
   - Query `TripletMatrixPrioritizer`. Filter by active channels and identify relevant Tier-1 same-channel triplets and Tier-2 causal chains.
3. **Step 3 — Sophia III Trajectory Check**:
   - Query `sophia_iii_episodes`. If the AST topology hash matches a verified-safe pattern, **skip re-analysis** (saves 85% tokens).
4. **Step 4 — Fill the Oracle Hole**:
   - Identify the assigned framework from `verification_frameworks_7`.
   - Synthesize the missing component (e.g. Move Prover `spec` postcondition, Belobog economic invariant, or Z3 SMT constraint).
5. **Step 5 — Cloud Execution**:
   - Dispatch heavy verification or PARALLAX multi-checkpoint fork jobs to GCP Cloud Run / Cloud Build (`cloud_platform/cloudbuild_heavy_frameworks.yaml`).
6. **Step 6 — Multi-Window Accumulation Tracking**:
   - Monitor `AccumulationSequenceMetrics` across 5 temporal windows. Calculate $E_{anom}$.
   - If $|E_{anom}| > 10^{-6}$, compile a 15-line **Argon Evidence Packet**.
7. **Step 7 — Skeptic Triage & Bounty Promotion**:
   - Skeptic attempts adversarial falsification and requires a second independent framework confirmation.
   - Score with the 7-Factor Bounty Gate. If composite score $\ge 0.80$, export the final bounty artifact.
8. **Step 8 — Evolution & Memory Consolidation**:
   - Record reward in `ContextualBanditScheduler` (UCB1).
   - Write new verified rules to PUMA (`Hyperon/MeTTa`) and sync episodes to BigQuery.
