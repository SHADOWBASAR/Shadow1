# Azure Approval Matrix

Status: 2026-10-01

This matrix separates future Azure actions into approval gates.

## Gate A: Data flow

- Cosmos Sweden Central → Search Central US
- Required before any indexer rerun or KB retrieval

## Gate B: Foundry connectivity

- RemoteTool KB connection for `ersi-resource/ersi`
- Required before Foundry Agent Service retrieval

## Gate C: Model deployment

- One explicit model deployment for the Foundry project
- Required before agent invocation

## Gate D: Permission scope

- Review redundant Cosmos reader scopes
- Approve any RBAC narrowing or changes separately

## Gate E: Resource mutation

- AZD/Bicep writes only after all above gates pass
