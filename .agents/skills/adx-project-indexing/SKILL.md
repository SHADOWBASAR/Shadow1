---
name: adx-project-indexing
description: Build, deploy, ingest, or verify the SHADOW Azure Data Explorer project index with typed schemas, queued ingestion, exact RunId readback, and explicit owner gates.
---

# SHADOW ADX project indexing

Use this skill for ADX/Kusto project indexing, full-text/vector search, AST/symbol/call-edge indexing, deployment handoff, and RunId readback.

## Loaded integrations

- Project MCP config: `.agents/mcp_config.json` contains `azureMcpServer` via `npx -y @azure/mcp@latest server start`; no credentials are stored there.
- VS Code MCP config: `.vscode/mcp.json` already contains the same server.
- OpenClaw: use `azureMcpRo` for inventory/schema/query reads. `azureMcpBuild` is only for separately authorized management operations.
- CLI fallback: `az kusto ...` for reads and `az deployment group ...` only for an authorized deployment actor.
- Companion skills: `azure-kusto` for KQL patterns and `shadow-azure-devops-cli` for the mutation gate. `azure-validate`/`azure-deploy` require their own plan workflow; never overwrite the unrelated root `.azure/deployment-plan.md`.

Skills provide instructions, not permissions. Every agent retains its own role, tool, and environment restrictions.

## Prepared artifacts

- `bicep/adx_project_index.bicep`
- `bicep/adx_project_index.parameters.json`
- `schemas/adx_project_index.schema.json`
- `config/kusto/adx_project_index_schema.kql` — management script for an authorized ADX admin only
- `config/kusto/adx_project_index_readonly.kql` — seven bounded read-only query blocks
- `scripts/indexing/index_shadow_to_adx.py`
- `scripts/indexing/requirements-adx.txt`
- `tests/test_adx_project_indexer.py`
- `docs/reports/2026-12-26-adx-project-index-live-inventory-and-deployment.md`

The indexer reuses `scripts/indexing/index_shadow_to_elasticsearch.py` and the static `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json`. Do not open project databases or graph engines for this workflow.

## Verified local baseline

On 2026-12-26 the package passed eight tests and `az bicep build --stdout`. The full dry-run produced 11,669 ProjectDocuments, 7,115 ProjectSymbols, 105 ProjectCallEdges, 21 ProjectDataflows, and 13 ProjectBlastRadius rows with no JSONL export. Re-run tests and dry-run after any source or contract change.

## Target resolution before every live attempt

Read `config/environments.json` and re-run live inventory. The last confirmed primary scope was:

- Subscription: `40b755f7-9d78-42f0-aff7-fd39635569ae`
- Tenant: `5cd29503-39bf-4549-bef4-eef6846a4dbb`
- Resource group: `shad2333`
- Region: `eastus`
- Database: `shadow_project_index`

On 2026-12-26, `kusto_cluster_list` returned no ADX clusters in this subscription. This is historical evidence, not a substitute for a fresh check.

## Role gate

### Read-only actor

Stop before provisioning, schema management, role assignment, dependency changes on shared hosts, or ingestion. Produce/test local artifacts and return the exact handoff. Never claim a live cluster, table, ingestion, or query result.

### Authorized deployment actor

Require all of the following before mutation:

1. Explicit owner authorization for the selected SKU/capacity and network exposure.
2. A disjoint coordinator claim for the deployment and any file/host writes.
3. Exact subscription/resource group/database and a fresh empty or intended existing-resource inventory.
4. Backup/rollback and stop conditions. Do not delete newly created resources automatically; deletion requires separate owner approval.
5. Expected readback: cluster/database/table schema, exact RunId counts in all six tables, and bounded KQL queries.

Stop on authentication/authorization failure, unexpected existing resources, unapproved SKU, schema mismatch, deployment failure, or readback mismatch.

## Authorized execution sequence

1. Select SKU. Default in parameters is `Dev(No SLA)_Standard_E2a_v4`, Basic, capacity 1, AutoStop true. Production requires an explicit Standard SKU/capacity decision.
2. Deploy from the repository root:

   ```powershell
   az deployment group create `
     --subscription "40b755f7-9d78-42f0-aff7-fd39635569ae" `
     --resource-group "shad2333" `
     --template-file "bicep/adx_project_index.bicep" `
     --parameters "bicep/adx_project_index.parameters.json"
   ```

3. Record `clusterUri`, `ingestionUri`, `databaseName`, and `clusterPrincipalId` from actual outputs.
4. An authorized ADX admin applies `config/kusto/adx_project_index_schema.kql` and assigns Database Ingestor to the writer identity and Database Viewer to the reader identity. No secrets in source or chat.
5. Install live dependencies only on the authorized host: `python -m pip install -r scripts/indexing/requirements-adx.txt`.
6. Re-run `python -m pytest tests/test_adx_project_indexer.py -q` and the no-export dry-run.
7. Run the exporter with `--push --verify`, the real URIs, and a bounded readback timeout. `QUEUED` is not success; only exact counts are `VERIFIED`.
8. Update environment/data cards only from actual readback. An index build is not runtime, E2, E3, or full-loop acceptance.

## Query contract

Use `config/kusto/adx_project_index_readonly.kql` for run status, text search, native `series_cosine_similarity`, symbols, call edges, dataflows, and blast radius. Bind an explicit UTC window and parameters, execute one block at a time, and keep the fixed row limit. Do not execute the management schema through a read-only MCP tool.
