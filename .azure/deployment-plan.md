# Azure Deployment Plan

> **Status:** Planning; architecture selection, plan approval, and execution gates remain open.

Generated: 2026-09-29

## 1. Project Overview

**Goal:** Make the existing versioned, cited defensive Sui Move corpus available to the gmx Foundry project `ersi-resource/ersi` through its existing Foundry IQ knowledge base. `ich`-tenant projects are outside this direct identity path.

**Path:** Modify existing project.

## 2. Requirements

| Attribute | Value |
|-----------|-------|
| Classification | Development pilot |
| Scale | Small development pilot; exact agent count and tenants to onboard are open |
| Budget | USD 250-500/month user-selected ceiling; actual offer pricing and variable retrieval/model/network costs must be validated |
| Target subscription | gmx.de: `056f0c00-cda9-4805-8226-ac436a76af0c`, tenant `83c3f29f-5b04-4327-bf02-f08b08827d8d`; CLI reports this as default |
| Auth status | CLI user `ersin-basar@gmx.de`; scoped ARM metadata queries now succeed after re-login |
| Resource group | Cosmos `ers` and Search `12333` are both in `shadow` |
| Location | Existing Cosmos `ers` in Sweden Central and Search `12333` in Central US; cross-region data processing needs explicit residency approval |
| Foundry project | Proposed consumer is `ersi-resource/ersi` in `shadow`, Sweden Central; it has a system-assigned identity |
| Data boundary | Curated, cited defensive summaries only; user confirmed this boundary. Per-record source/license and cloud approval gates remain required |

## 3. Components Detected

| Component | Type | Technology | Path / status |
|-----------|------|------------|---------------|
| Audit workflow | Python package / local CLI | Python 3.12+, MAF, Azure SDKs | `src/sui_audit_workflow/` |
| Defensive corpus | Local records | Closed JSON Schema; five records pending human review | `data/knowledge/seed/` |
| Cosmos importer | Local CLI component | Entra ID, create-only Cosmos writes, dry-run default | `src/sui_audit_workflow/knowledge_store.py` |
| Search / Foundry IQ setup | Local CLI component | Azure AI Search REST API, dry-run default | `src/sui_audit_workflow/search_pipeline.py` |
| Cosmos DB | Existing account `ers` in `shadow` | NoSQL, Serverless, Sweden Central; `security-knowledge/defensive-records` exists | Reuse; Search indexer has processed one item; contents not read |
| Azure AI Search | Existing service `12333` in `shadow` | Standard/S1, Central US, 1 replica × 1 partition, SystemAssigned identity | Existing index and Foundry IQ knowledge objects are present |
| Foundry project | Existing project | `ersi-resource/ersi`, `shadow`, Sweden Central, SystemAssigned identity | Project identity already has Search Index Data Reader; RemoteTool KB connection not found |
| AZD / IaC | Not configured | AZD 1.34.0 is installed; no `azure.yaml` or `infra/` exists | Generate only after plan approval |

### Tenant Inventory Addendum

- Current gmx inventory after re-login: Cosmos `ers` is NoSQL Serverless in Sweden Central; Search `12333` is Standard in Central US. Both are in `shadow`. Cosmos/Search public access is enabled; Cosmos has no IP/VNet rules and local auth enabled. Search has a SystemAssigned identity. These settings do not establish effective network reachability.
- `ich` subscription `1188...`: Foundry account `ich-2367-resource`, projects `ich-2367` and `saq` in `rg-ich-2367`; Foundry account `sd12` in `shadow`; APIM BasicV2 services `asadsa` and `sdsdas` in `rg-ich-2367`; Bot Service `asddf3` (F0) in `shadow`. No Cosmos or Search resource; `Microsoft.DocumentDB` and `Microsoft.Search` are `NotRegistered`; policy assignment listing returned no rows.
- `ich` subscription `cf554...`: Foundry accounts `aaasds`, `asds`, `hhh1`, project `hhh1/ersin` in `shadow`; VM `asss`, VNet `vnet-swedencentral-1`, NSG `asss-nsg`, public IP `asss-ip`, NIC `asss191`, SSH public key `asss_key`, and OS disk in resource group `SHADOW`.
- `ich` subscription `a6a...`: Foundry account `sh` in `shadow`.
- No Cosmos or Search resources appeared in the returned `ich` inventories. No Neo4j resource appeared; obtain its exact resource ID and subscription. It may be an unlisted Marketplace SaaS resource.
- Earlier cross-tenant Resource Graph failed with `AADSTS530035`; after user re-authentication, scoped gmx ARM queries succeeded. No data, keys, Cosmos records, or graph contents were read.
- Existing Search objects: index `sui-defensive-index`; data source `sui-cosmos-defensive-ds`; indexer `sui-cosmos-defensive-indexer`; knowledge source `sui-defensive-knowledge-source`; knowledge base `sui-move-security`. Its Cosmos query filters for `review.status='approved'` and `approved_for_cloud=true`. Latest indexer run reports success, 1 item processed, 0 failed; total corpus and item contents were not enumerated.
- Existing identities/roles: Search principal `8a46cc57-1626-46d4-8e79-e2431e219c0a` has Cosmos Account Reader and Cosmos Built-in Data Reader at account, database, and container scopes. Foundry project `ersi-resource/ersi` principal `413ddd36-df23-47b1-ab6d-6f26741c2555` has Search Index Data Reader at Search service scope. Redundant broader Cosmos reader scopes are present; do not change them without approval.
- Foundry project connections currently show AppInsights only; no RemoteTool/Foundry-IQ connection is present. No model deployments are listed on account `ersi-resource`.

## 4. Recipe Selection

**Selected for eventual preparation:** AZD (Bicep).

**Rationale:** The user explicitly requested AZD and directed use of the active gmx subscription. Cosmos, Search, the Search-side indexer/knowledge objects, and one Foundry project already exist. The only proposed cloud change is a Foundry project RemoteTool connection to the existing KB. No `azd up`, `azd provision`, or cloud writes have been run.

## 5. Architecture

**Decision:** Reuse Cosmos `ers`, Search `12333`, and Foundry project `ersi-resource/ersi` in the active gmx subscription. Search and Cosmos already contain the defensive KB objects and the Search indexer is configured. Cosmos is in Sweden Central and Search is in Central US; do not trigger indexing or retrieval until the user explicitly approves this cross-region flow. `ich`-tenant projects cannot use this KB through their managed identities; a separate bridge is outside this plan.

### Service Mapping

| Component | Azure Service | SKU / decision |
|-----------|---------------|----------------|
| Canonical data plane | Existing gmx subscription `056f...`, resource group `shadow` | Active CLI default; scoped ARM access restored after user re-authentication |
| Cosmos DB | Existing Cosmos `ers` | NoSQL Serverless, Sweden Central; keep API; free tier is unavailable for this existing account |
| Retrieval index | Existing Azure AI Search `12333` | Standard/S1, Central US, 1 replica × 1 partition; published estimate about USD 245.28/month before variable retrieval/model charges |
| Foundry IQ | Existing KB `sui-move-security` in Search `12333` | Project `ersi-resource/ersi` has Search Index Data Reader; add only the missing RemoteTool connection with `knowledge_base_retrieve` allowed |
| Foundry project connection | `RemoteTool` to `https://12333.search.windows.net/knowledgebases/sui-move-security/mcp?api-version=2026-08-01-preview` | One project connection proposed via ARM API `2025-10-01-preview`; Preview feature; use project MI and allow only `knowledge_base_retrieve` |
| Compute | No Azure VM/VMSS proposed | gmx inventory has 0 VMs; Jetson Orin Nano remains local host | No cloud VM required for Cosmos/Search/Foundry; Move validation remains local/offline and currently gated |
| Neo4j/custom graph | Undecided | Exact resource not identified; Gremlin indexer is Preview; require a measured graph-only need |
| Model deployment | None exists under `ersi-resource` | Agent invocation needs a separately operator-selected model deployment; refresh quota and cost first |

**Budget note:** the existing S1 Search estimate of USD 245.28/month consumes nearly all of the USD 250 lower bound before Foundry agentic retrieval, model usage, network transfer, or taxes. Confirm actual agreement pricing and set a budget alert; do not assume that model/request quotas are free credits.

### Tenant Boundary

Microsoft documentation states that Azure managed identities do not currently support cross-directory scenarios. The existing gmx Cosmos/Search resources cannot be wired to an `ich` Foundry project by simply assigning its managed identity. This plan serves gmx Foundry project `ersi-resource/ersi` only. Supporting `ich` agents requires a separately designed and approved cross-tenant retrieval bridge or a same-tenant copy; it is not included here. Search agentic retrieval and Foundry `RemoteTool` connection APIs are Preview features and require explicit acceptance.

### Identity and Data Controls

- Search `12333` already has a SystemAssigned identity with Cosmos Account Reader and Cosmos DB Built-in Data Reader. The data-reader role is redundantly assigned at account, database, and container scope; review least privilege, but do not alter assignments without separate approval.
- Foundry project `ersi-resource/ersi` already has Search Index Data Reader at Search service scope; no additional role assignment is proposed.
- Cosmos import remains dry-run by default and create-only. No record may be uploaded until the record is schema-valid, source/license-reviewed, human-approved, and `approved_for_cloud=true`.
- The five local seed records remain pending and blocked. The existing indexer's latest successful run processed one item with zero failures; its identity/source/content and total indexed set were not inspected. DeFiHackLabs PoCs, raw vulnerability archives, attack recipes, exploit combinations, target-derived material, secrets, and unreviewed full repositories are excluded.
- One seed's local cloud-approval flag conflicted with the source register and was corrected back to pending after the Search run. The already indexed item may therefore be stale or may be another approved record; do not connect an agent, rerun/reset the indexer, or delete data until the data owner approves metadata-only reconciliation and the item's provenance is verified.
- No source documents, Cosmos records, keys, or graph contents were read as part of this planning review.
- Do not grant agents broad access to all resources/tools. Retrieval sharing is limited to the approved knowledge base and read-only `knowledge_base_retrieve`.

### Supporting Services

No new Key Vault, Blob, App Insights, Log Analytics, Function, or container host is proposed for this pilot. Add only if a demonstrated requirement and approved budget justify it.

## 6. Provisioning Limit Checklist

| Resource Type | Number to Deploy | Total After Deployment | Limit / Quota | Notes |
|---------------|------------------|------------------------|---------------|-------|
| `Microsoft.Search/searchServices` | 0 new; reuse `12333` | 1 existing Standard/S1 service in `shadow`, Central US | Service quota not relevant to proposed reuse; existing object limits apply | SystemAssigned identity exists; service is 1 replica × 1 partition |
| `Microsoft.DocumentDB/databaseAccounts` | 0 new; reuse `ers` | 1 existing NoSQL Serverless account, Sweden Central | Cosmos quota API unsupported in prior check | Existing account is not eligible for Cosmos free tier |
| `Microsoft.Compute/virtualMachines` | 0 | 0 in gmx subscription | No VM quota check needed | No Azure VM requested/needed for the current managed-service path; local Jetson remains outside Azure |
| Search data-plane objects | 0 new proposed; reuse existing five | Index, data source, indexer, knowledge source, knowledge base already exist | Existing Standard service object limits apply | Latest indexer run processed 1 item, 0 failed; no corpus contents queried |
| Managed identity / RBAC | 0 new assignments proposed | Search MI and Foundry project MI already exist with required roles | Not a resource quota check | Cosmos Data Reader has redundant broader scopes; any role change needs explicit approval |
| Foundry accounts/projects | 0 new | Five existing projects in gmx tenant; `ersi` proposed | No model deployments listed for parent account | Model deployment is separately required before agent invocation; none planned yet |
| Neo4j / Marketplace SaaS | 0 | Not identified in returned ARM inventory | Unknown | Need exact resource ID and owner; no access planned |

**Capacity status:** Existing services and five Search/Foundry-IQ objects are present; no new service quota is needed for reuse. `Microsoft.Quota` is unregistered, but no new service is proposed. Knowledge indexing/retrieval remains blocked on approval of the Sweden Central-to-Central US flow; Search object metadata and aggregate indexer status were read without querying documents.

## 7. Execution Checklist

### Phase 1: Planning
- [x] Analyze workspace and existing local integration code.
- [x] Confirm project classification as Development pilot.
- [x] Identify both Entra tenants and four enabled subscription IDs.
- [x] Read-only inventory the three `ich` subscriptions and record Foundry resources/resource groups.
- [x] Confirm current Azure CLI default is gmx subscription `056f...`; scoped ARM metadata access now succeeds after re-authentication.
- [x] Select AZD (Bicep) as requested.
- [x] Review official Cosmos/Search/Foundry IQ/model quota and pricing documentation.
- [x] Record USD 250-500/month planning ceiling.
- [ ] Identify exact Neo4j resource/subscription and owner.
- [x] Follow latest user instruction to plan against the active gmx subscription.
- [x] Re-authenticate gmx ARM access; inventory Cosmos, Search, Foundry, and existing project identities.
- [x] Identify existing index, indexer, data source, Knowledge Source, and Knowledge Base; check metadata-only indexer status.
- [x] Verify existing Search-to-Cosmos reader roles and Foundry-to-Search Index Data Reader role.
- [x] Verify there are no Azure VMs in the active gmx subscription; do not add one without a specific, approved workload.
- [ ] Approve Sweden Central Cosmos to Central US Search/Foundry data flow before triggering any new indexer run or agent retrieval.
- [ ] Reconcile the one already indexed item against the now-pending local DXD record using owner-approved metadata-only review; determine whether it is stale or a different approved record.
- [ ] Confirm Foundry project `ersi-resource/ersi` and explicitly approve creating its missing RemoteTool connection to the existing KB.
- [ ] Decide whether the redundant Cosmos Data Reader role assignments should be narrowed; no role change without approval.
- [ ] Select/deploy a model separately if Foundry agent invocation is in scope; no model deployment currently exists.
- [ ] Approve final plan before IaC or cloud changes.

### Phase 2: Execution (only after plan approval)
- [ ] Prepare AZD and Bicep files for only the approved resource changes.
- [ ] Keep the existing Cosmos API and account; do not add a Gremlin account or custom MCP.
- [ ] Configure least-privilege managed identities and roles only after separate approval.
- [ ] Upload only individually approved defensive records; current seed records remain blocked.
- [ ] Run the required infrastructure validation and obtain the required validation handoff before deployment.

## 8. Validation Proof

No infrastructure validation, resource mutation, model call, new data upload, or deployment has run in this session. Read-only gmx ARM/Search metadata queries succeeded after re-authentication. The existing indexer reports one approved/cloud-filtered item processed; contents were not read. Direct `ich` Foundry managed-identity access is unsupported across tenants. No Foundry RemoteTool connection or model deployment exists. Local schema/tests and synthetic retrieval evaluation remain required. Target-package build/test is out of scope; no authorized target package is present.

## 9. Files to Generate After Approval

| File | Purpose | Status |
|------|---------|--------|
| `.azure/deployment-plan.md` | Source of truth for approved deployment plan | Planning; gmx access/data-flow/project gates open |
| `azure.yaml` | AZD project configuration | Not generated |
| `infra/main.bicep` | Approved Search/IAM infrastructure only | Not generated |

## 10. Next Steps

1. Approve or reject the Sweden Central-to-Central US data-flow and use of the existing KB/indexer.
2. Approve the Foundry `RemoteTool` connection for `ersi-resource/ersi`; decide separately whether model deployment is in scope.
3. Approve this plan before creating the connection or changing Cosmos reader-role scopes; no new Cosmos/Search service is planned.
