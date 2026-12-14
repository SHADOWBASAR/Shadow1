---
name: shadow-devops-mcp-and-ci
description: Read-only DevOps, CI, SonarQube, CodeRabbit, and O(1) Worktree Index diagnostics via sui-shadow-audit-local MCP tools and CLI gates.
---

# SHADOW DevOps MCP & CI Diagnostics

Use this skill for branch- and PR-aware CI/Quality checks across GitHub Actions, GitLab (`89017262`), SonarQube (`SHADOWBASAR_Shadow1`), CodeRabbit, and Azure DevOps (`shadowbug/shadow` & `shadowfuck/shadow`).

## Canonical Workflow
1. **O(1) Local Index First:** Call `query_worktree_ast_and_crate_index` or `query_federated_shadow_search` from `sui-shadow-audit-local` before running broad repo scans.
2. **Branch & PR DevOps Overview:** Call `get_full_devops_and_quality_status(branch="feat/movy-01-06-integration", pull_request=3)` to collect structured live status from `gh`, `glab`, `sonar`, and `az` (degrades gracefully if any CLI is offline).
3. **Protection & Guardrails (`F-27`/`F-28`):** Always run `python scripts/release/gitops_guard.py check-protection` and `sonar analyze secrets` before pushing or closing a package.
4. **Honest Reporting:** Report exact commit SHA, branch, PR number, run ID, and distinguish passing gates from offline/unverified CLIs.
