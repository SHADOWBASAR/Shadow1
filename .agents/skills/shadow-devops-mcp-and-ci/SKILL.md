---
name: shadow-devops-mcp-and-ci
description: Read-only GitHub, GitLab, SonarQube, CodeRabbit, Azure DevOps and Shadow1 Git diagnostics for OpenClaw and the Antigravity App.
---

# SHADOW DevOps MCP & CI Diagnostics

Use this skill for branch- and PR-aware CI checks across GitHub Actions, GitLab (`89017262`), SonarQube (`SHADOWBASAR_Shadow1`), CodeRabbit, and Azure DevOps (`shadowfuck/shadow`, pipeline 1). Read [the shared tool map](../../../config/shadow1-development-context.json) for the actual client registration and verified source scope.

## Canonical Workflow
1. Call `shadow1_git_context` to read the shared Shadow1 checkout from either app. The private OpenClaw workspace and the repository have different paths. Use `git -C C:/Users/User/Desktop/Shadow1` for direct local Git reads.
2. Call `shadow1_ci_overview` for current GitHub Actions, GitLab pipeline, SonarQube gate, CodeRabbit review and Azure DevOps status. For a different branch or pull request, query that exact ref with the authorized CLI. Each result keeps its source and revision.
3. Use `shadow1_build_status` for Azure DevOps runner allocation and build evidence. For source locations, use `shadow1_code_lookup` or a targeted Git read.
4. Report the exact commit, branch, run or review identifier and the observed result. A missing runner prevents the jobs from starting. A review comment is not an approval. Follow the repository's existing checks when a push or package closure is authorized.
