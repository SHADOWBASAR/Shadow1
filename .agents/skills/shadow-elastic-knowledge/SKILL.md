---
name: shadow-elastic-knowledge
description: Query-first Elastic knowledge lookup and reviewed write-back workflow for SHADOW evidence, code symbols, research notes, and telemetry references.
---

# SHADOW Elastic Knowledge

Use this skill when a task needs project knowledge, vulnerability background, symbol evidence, CI findings, telemetry history, or defensive audit context from Elastic.

## Guardrails
- Query-first does **not** override `docs/coordination.json`, Workboard claims, Git history, tests, or E1/E2/E3 evidence rules.
- Never print or commit `ES_API_KEY`, endpoint secrets, credentials, or raw private search hits.
- Writes to Elastic are allowed only when the current task explicitly owns the reviewed artifact and the source revision/hash is recorded.
- Search hits are E1 context, not findings and not reward.

## Required Inputs
- `ELASTICSEARCH_URL` or `ES_ENDPOINT` from the approved runtime/config.
- `ES_API_KEY` with least-privilege read or write permissions.
- Target index/alias: prefer the configured project value; common names are `shadow-development-pilot` and `shadow1-knowledge`.

## Read Workflow
1. Resolve the current repo root and commit: `git -C C:/Users/User/Desktop/Shadow1 rev-parse HEAD`.
2. Search with task terms and semantic meaning; record query, index, hit IDs, source path, commit, and hash.
3. Open source files from the repo at the relevant revision when making claims.
4. If Elastic is unavailable, fall back to local Git/search and report the gap.

## Write-Back Workflow
Only write after review:
- `kind`: `audit_finding | code_symbol | research | agent_config | ci_config | doc | telemetry`.
- Required fields: `repo`, `path`, `commit`, `sha256`, `title`, `content`, `tags`, `source`, `observed_at`.
- E1/E2/E3 must be explicit; default to E1 or `unverified_context`.
- Bulk writes must be idempotent by stable SHA-256 ID.

## Acceptance
- At least one source-backed citation or a named search blocker.
- No secrets in logs or commits.
- No Elastic hit is promoted without local source/test/evidence confirmation.
