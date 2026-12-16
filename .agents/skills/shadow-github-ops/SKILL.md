---
name: shadow-github-ops
description: Safe GitHub operations for SHADOW issues, pull requests, branches, actions, releases, and repository readback.
---

# SHADOW GitHub Ops

Use this skill for GitHub repository status, PR/issue handling, workflow checks, and release coordination.

## Guardrails
- Default to read-only. Creating issues/branches/PRs, triggering workflows, merging, tagging, or publishing releases requires explicit owner authorization.
- Use configured `gh`/GitHub tools when available. Avoid raw token curl in shell history.
- Never print tokens. Do not change branch protection or secrets.
- PR bodies created for this request must preserve the required OpenClaw attribution when applicable.

## Read Checks
- `git remote -v`, current branch, ahead/behind, HEAD SHA.
- GitHub Actions run status for exact commit.
- PR/MR status, mergeability, required checks, review state.
- Issue references and release tags tied to the exact revision.

## Write Gate
Before write:
1. Confirm repo, owner, branch, base, and intended content.
2. Verify no conflicting active claim.
3. For PRs, include tests, evidence, rollback/readback if deployment related.
4. Do not merge unless gates are green or owner explicitly waives.

## Acceptance
- Return URLs/IDs and exact revision.
- Distinguish pushed commit, opened PR, merged PR, and deployed code.
- GitHub status is not VM/runtime evidence.
