---
name: shadow-role-skill-and-mcp-dispatch
description: Coordinator and specialist routing table mapping every SHADOW OpenClaw role (Frameworks, Ladybug/Graphs, Azure/DevTest Labs/DevOps, Indexer, Evidence Reviewer) to its exact Claude-Code-grade Master Skills, native skills_search/skills_read queries, and live MCP servers.
---

# SHADOW Role -> Skill -> MCP Dispatch Guide (Native `skills_search` + `tool_search`)

Every OpenClaw agent (`shadow-coordinator` and all 25 specialists) has native **`skills_search({ query, limit })`**, **`skills_read({ name, relativePath? })`**, and **`tool_search`** enabled across the full `45,000`-char global skill catalog (`skills.limits.maxSkillsPromptChars = 45000`). **Always search & load the role's Master Skill BEFORE writing code, editing configs, or running VM/Azure/CI operations!**

## 1. Coordinator & Specialist Routing Matrix

| Task Domain | Target Agent(s) | Mandatory `skills_search` / `skills_read` Targets | Live MCP Servers to Use |
| :--- | :--- | :--- | :--- |
| **Frameworks, Rust 28 Crates, Movy, PARALLAX gRPC, SMT, Prover, IPC Bus** | `shadow-framework-engineer`, `shadow-fw-movy`, `shadow-fw-sui-prover`, `shadow-fw-skyr`, `shadow-fw-knowdit`, `shadow-worker-rust-py`, `shadow-worker-move-chain` | `shadow-frameworks-grpc-bus-master` (+ `references/bus-and-grpc-contracts.md`), `sui-prover` (21 KB native + `spec-reference.md`), `predict-audit` (25 KB Sui Move audit), `shadow-movy-fuzzer`, `shadow-parallax-ptb`, `shadow-prover-smt`, `shadow-revela-decompiler`, `shadow-scanner-skry-knowdit` | `sui-shadow-audit-local` (20 tools), `context7` (library/API docs), `sonarqube` (code quality) |
| **LadybugDB v0.24, AST/CFG/CPG/W1-W11, Sophia III, Cognee, HelixDB, PUMA, Graphnosis, Neo4j L3, Leontief/UCB1** | `shadow-knowledge-engineer`, `shadow-db-neo4j`, `shadow-fw-leontief-atlas`, `shadow-fw-ucb1`, `shadow-db-elastic`, `shadow-db-kusto` | `shadow-ladybug-cognitive-graphs-master`, `shadow-leontief-atlas`, `shadow-sui-audit-workflow`, `neo4j-*` (30 Neo4j skills), `azure-kusto`, `shadow-elastic-knowledge` | `neo4j-openclaw-ro` (read-only Bolt `:17687`), `sui-shadow-audit-local`, `shadow1-development-search` (Elastic/Foundry IQ/Cosmos), `azure-mcp-ro` (`kusto`, `cosmos`) |
| **Azure VMs (`.47`/`.17`), DevTest Labs, DevOps, Multi-CI, CodeRabbit (Paid), SonarQube, Grafana Cloud, OTLP, Jetson (`.36`)** | `shadow-azure-devops`, `shadow-gcp-operator`, `shadow-lead-deploy`, `shadow-lead-prod`, `shadow-worker-ci-release`, `shadow-worker-jetson-vm` | `shadow-ci-quality-devops-clis-master` (+ `references/mcp-and-cli-command-cookbook.md`), `shadow-azure-ops-devtest-devops-master`, `shadow-devtest-otlp-grafana`, `code-review`, `coderabbit-secure`, `autofix`, `github`, `azure-compute`, `azure-diagnostics`, `azure-validate`, `azure-kusto`, `azure-quotas`, `microsoft-foundry`, `sonar-quality-gate`, `sonar-list-issues`, `grafana-cloud-mcp-tools`, `devops` | `azure-mcp-ro` (71 tools), `azure-mcp-build`, **`azure-devops`** (44 tools, `basarers/shadow`), **`coderabbit`** (Paid Remote MCP), **`sonarqube-cloud`** (Remote MCP) + `sonarqube`, `shadow1-devops-status`, `gitlab` (OAuth active), `github-remote`, `grafana-cloud` |
| **Codebase AST Index, Wiring Maps, SSOT Sync** | `shadow-indexer`, `shadow-lead-dev` | `shadow-indexer`, `shadow1-development-context`, `shadow-frameworks-grpc-bus-master` | `sui-shadow-audit-local` (`query_worktree_ast_and_crate_index`), `shadow1-development-search` |
| **Independent Read-Only Verification, Anti-FP Gate A-D, E1/E2/E3 Acceptance** | `shadow-evidence-reviewer`, `shadow-lead-research`, `shadow-research-cyber` | `shadow-evidence-reviewer`, `shadow-ci-quality-devops-clis-master`, `shadow-frameworks-grpc-bus-master`, `predict-audit`, `code-review`, `coderabbit-secure`, `shadow-sonarqube-coderabbit` | `sui-shadow-audit-local`, `sonarqube-cloud` / `sonarqube`, `coderabbit`, `shadow1-devops-status`, `neo4j-openclaw-ro` |

## 2. Standard Dispatch Prompt Checklist (For `shadow-coordinator`)
Every subagent task prompt MUST specify:
1. `task_id` & exact `cwd` (`C:/Users/User/Desktop/Shadow1-openclaw-wt` on `feat/openclaw-sync`, never `main`).
2. **Disjoint writable files** (`1` writer per file/DB/service; read-only for reviewers).
3. **Mandatory skill call**: `"First call skills_read(name='<master-skill>') and follow its exact interfaces, buses, and guards."`
4. **Interface contract**: `Source -> Caller -> Bus -> Output -> Reader -> Next Decision`.
5. **Real verification commands**: exact `pytest` / `cargo test` / `gitops_guard.py check-protection` / readback command — no completion claim without real exit codes and file diffs!
