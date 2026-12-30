---
name: shadow-gcp-cli
description: Safe GCP VM, BigQuery, Vertex AI, GCS and runtime readback workflow for SHADOW with exclusive VM-owner deployment gates.
---

# SHADOW GCP CLI

Use this skill for GCP status checks, VM/Cloud SQL/BigQuery/GCS/Vertex readback, and owner-authorized GCP operations.

## Guardrails
- Default to read-only. Starting/stopping VMs, writing buckets, deploying binaries, restarting services or changing IAM/credentials needs explicit owner/VM-operator authorization.
- VM release builds are exclusive to the GCP operator / assigned VM owner.
- Never run mainnet transactions or reset DB/graph/corpus/evidence.
- Never print service-account keys or tokens.

## Read Workflow
1. Resolve project, zone, VM and target resources from `config/gcp-targets.json`, `config/environments.json`, Workboard, or owner message.
2. Read instance state and disk/RAM/service health.
3. Bind process readback to binary SHA via `/proc/<pid>/exe` where possible.
4. For BigQuery/GCS, verify manifest, schema, row count, hash and consumer readback.

## Deployment Gate
Before any deploy:
- exact commit or artifact snapshot,
- clean or deliberately snapshotted worktree,
- backup and rollback path,
- local and VM-native tests,
- narrow service restart list,
- post-deploy metrics and logs.

## Acceptance
- Status, build, deploy, and runtime readback are separate.
- A bucket/table exists check is not a consumer proof.
- Unavailable/IAM/billing/IAP errors are blockers, not reasons to bypass controls.
