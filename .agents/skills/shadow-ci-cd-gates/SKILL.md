---
name: shadow-ci-cd-gates
description: Read and coordinate GitHub Actions, GitLab CI, Azure DevOps, SonarQube, and CodeRabbit gates for SHADOW without bypassing evidence or deployment protections.
---

# SHADOW CI/CD Gates

Use this skill for CI, PR, merge-readiness, SonarQube, CodeRabbit, GitLab, GitHub Actions, and Azure DevOps status checks.

## Guardrails
- Read before acting. Triggering workflows, merging, cancelling jobs, changing branch protection, or publishing releases needs an explicit owner-authorized task.
- A green CI job is not E2/E3 evidence and not a deployment readback.
- A CodeRabbit or review comment is advisory unless the repository contract says otherwise.
- Never expose tokens. Prefer configured CLIs/MCPs. Do not use raw curl with secrets in command history when a safer tool exists.

## Standard Checks
1. Identify exact commit/branch/PR/MR.
2. Read GitHub Actions, GitLab pipeline, SonarQube quality gate, CodeRabbit status, and Azure DevOps build status for the same revision.
3. Report pass/fail/pending/skipped separately. Skipped is not passed.
4. If a provider is unavailable, report the missing auth/tool separately.

## Gate Semantics
- `OK/SUCCESS/PASSED`: permits the next review step only when revision and job are correct.
- `FAILED/ERROR/CANCELLED`: blocks release until fixed or explicitly waived by owner.
- `PENDING/SKIPPED/UNAVAILABLE`: not an approval.

## Deployment Boundary
Deployment requires: source commit, clean or deliberately snapshotted worktree, backup/rollback plan, VM owner, targeted tests, service-specific restart scope, and readback.

## Acceptance
- Exact revision and run URLs/IDs.
- No branch/PR/release mutation unless specifically requested and permitted.
- CI status never substitutes for runtime readback.
