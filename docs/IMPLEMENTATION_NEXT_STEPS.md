# Implementation Next Steps

Status: 2026-09-30

This file turns the current architecture notes into an actionable, local-first implementation list. It does not grant Azure mutation or cloud retrieval approval.

## Already in place

- Defensive schema set under `.github/schemas/`
- Five local seed records, pending and cloud-blocked
- Cosmos `ers` and Search `12333` discovered in the active gmx subscription
- Foundry project `ersi-resource/ersi` discovered with Search Index Data Reader
- Local MCP server with schema validation and bounded artifact checks

## Immediate local tasks

1. Extend the local seed corpus with the missing defensive domains.
2. Keep all new seed records pending and cloud-blocked.
3. Create a small synthetic query/evaluation set for offline retrieval testing.
4. Add explicit provenance placeholders for official Sui docs that still need revision/hash capture.
5. Keep documentation aligned with the current no-mutation, approval-gated posture.

## Azure-gated tasks

1. Approve Cosmos Sweden Central → Search Central US data flow.
2. Approve the Foundry KB RemoteTool connection.
3. Approve or reject a model deployment for the Foundry project.
4. Decide whether the existing broad Cosmos reader scopes should be narrowed.
5. Only after approval, prepare AZD/Bicep changes for the specific selected resources.

## Never do in this workspace

- Do not add exploit-generation tooling.
- Do not connect to live targets or submit transactions.
- Do not upload unreviewed repositories, PoCs, or secrets.
- Do not widen Azure permissions without owner approval.
