---
name: azure-devops-ops
description: Inspect SHADOW Boards, repositories, pipeline evidence, and Wiki synchronization in Azure DevOps.
---

# Azure DevOps operations

OpenClaw role: `shadow-azure-devops`. Resolve the SHADOW organization/project (`shadowbug/shadow`), repo, intended environment and revision through the repository navigation hub and active configuration. Discover the configured Azure DevOps tool and confirm its target before using it.

- Boards: read the work item, state, acceptance criteria and links. Match the item to the current package and report its ID.
- Repos: resolve the branch or PR to a commit and inspect the targeted diff plus review/policy state. Confirm branch and SHA locally when the linked worktree is available.
- Pipelines: find the run for that SHA and definition. Read stage attempts, test results and artifact receipts. Return the run ID, source SHA and stage outcome. Report missing stages or unavailable artifacts directly.
- Wiki sync: locate the canonical versioned page, compare its source revision and intended section with the published Wiki page, and report drift. For an explicitly authorized non-production update, use the existing Wiki workflow and re-read the resulting page and revision.
- Read by default. An explicitly authorized non-production change must stay within the work item, repo or pipeline scope and be followed by a readback. Production is read-only. Keep credentials and arbitrary log payloads out of summaries.
