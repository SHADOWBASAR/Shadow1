---
name: shadow-sonarqube-coderabbit
description: SonarQube and CodeRabbit quality-gate readback and remediation workflow for SHADOW without weakening gates.
---

# SHADOW SonarQube and CodeRabbit

Use this skill when reviewing static-analysis gates, CodeRabbit comments, SonarQube issues, quality gates, and remediation evidence.

## Guardrails
- Read first. Do not mark an issue resolved unless the fixed commit and gate readback prove it.
- Do not suppress, downgrade, or mass-resolve rules without owner approval and documented rationale.
- CodeRabbit is a review assistant; SonarQube quality gate is the merge/deploy gate when configured.
- Never expose tokens.

## Workflow
1. Identify exact project key, branch, PR/MR and commit.
2. Read quality gate status, blocker/critical/major counts, and new-code scope.
3. Map each issue to file, line, rule, and owning claim.
4. Fix only in a disjoint claim; run targeted tests and re-read the gate.
5. For CodeRabbit, answer comments with source/test evidence; do not treat a comment as proof.

## Acceptance
- Report project, branch/PR, analysis ID if available, and commit.
- Separate local lint/test results from hosted gate results.
- No deployment if required gate is failed, missing, stale, or for a different revision.
