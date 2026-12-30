---
name: shadow-azure-devops-cli
description: Safe Azure, Azure DevOps, Cosmos, Foundry, Storage and VM command workflow for SHADOW with owner gates and no credential leakage.
---

# SHADOW Azure DevOps CLI

Use this skill for Azure VM, Azure DevOps, Cosmos DB, Foundry/IQ, Storage and Azure CLI readback or owner-authorized operations.

## Guardrails
- Default to read-only. Login, VM start/stop, disk attach/format, pipeline trigger, resource creation, key rotation or config write require explicit authorization.
- Use existing authenticated context. Never print secrets, tenant/client secrets, storage keys or tokens.
- Azure archive/runtime state is separate from GCP production and desktop Git.

## Read Workflow
1. Confirm subscription/resource group/VM name from repo config or owner message.
2. Read VM power state, current release symlink, service status, process hashes and logs.
3. Read Azure DevOps pipeline/build status for exact repository revision.
4. Read Cosmos/Foundry/Search names and schema only when configured.

## Mutation Gate
Before mutation: exact resource, owner, backup/rollback, expected readback, and stop condition. For deployments: artifact SHA, service list, restart scope, and post-deploy health checks.

## Common Read Commands
- `az vm show/list` for status.
- `az pipelines runs show/list` or DevOps REST for build evidence.
- `az cosmosdb show` and container schema reads for memory state.
- Foundry/IQ endpoint and index readback without content export unless authorized.

## Acceptance
- Report resource IDs and observed state, not assumed names.
- Distinguish deallocated archive, running controller, and build host.
- No status promotion from Azure status alone.
