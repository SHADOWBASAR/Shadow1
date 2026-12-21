---
trigger: model_decision
description: O(1)-Index-, MCP- und Skill-First-Routing für Shadow1-AST-, Framework-Katalog- und DevOps-Abfragen.
---

# Shadow1 Index, MCP, and Skills First

1. **O(1) Index Before Full-File Scans:** Query `query_worktree_ast_and_crate_index`, `query_framework_capabilities_and_schemas`, or `query_federated_shadow_search` (via `sui-shadow-audit-local`) before grepping large trees or loading multi-thousand-line plans.
2. **Verify Framework Flags Against Catalog:** Before modifying any CLI call for `movy`, `revela`, `move-scanner`, `knowdit`, `skry`, `sui-prover`, `boogie`, or `sui-fork-real`, check `schemas/framework_capabilities_catalog.json` and `.agents/skills/shadow-deep-framework-research/SKILL.md`.
3. **Unified DevOps Gate:** Use `get_full_devops_and_quality_status` and `.agents/skills/shadow-devops-mcp-and-ci/SKILL.md` for branch/PR checks across GitHub, GitLab, SonarQube, CodeRabbit, and Azure DevOps.
4. **Zero Plaintext Secrets & F-27/F-28:** Never store plaintext tokens in `.agents/mcp_config.json`, `.vscode/mcp.json`, or registries; preserve all `28` bound crates + `pub mod monitor;` and existing skills.
5. **Cross-Reference:** See `.agents/rules/shadow1-development-context.md` and `config/shadow1_capabilities_mcp_skills_registry.json`.
