# Azure-First Defensive Sui Audit Platform Backlog

Status: 2026-09-29. This is a gated implementation backlog, not permission to inspect target data or deploy resources. Move build/test remains local and offline by default. Only curated defensive knowledge may enter shared Azure storage. The update below supersedes the earlier single-subscription pilot assumption.

## Latest Target Direction

The newest user instruction supersedes the previous `ich` target: use the active gmx.de subscription `056f0c00-cda9-4805-8226-ac436a76af0c` and reuse Cosmos `ers`, Search `12333`, and gmx Foundry project `ersi-resource/ersi`. After user re-authentication, scoped ARM access succeeded. Cosmos is in Sweden Central and Search is in Central US; approve this region-crossing flow before triggering new indexing/retrieval. `ich` agents remain unconnected unless a separate cross-tenant bridge is designed and approved.

## Architecture Update: Two Tenants and Shared Retrieval

The latest operator instruction supersedes the previous `ich` target: use the active gmx.de subscription `056f0c00-cda9-4805-8226-ac436a76af0c`. After the user re-authenticated, scoped ARM access succeeded. Reuse Cosmos `ers`, Search `12333`, and Foundry project `ersi-resource/ersi`; all are in resource group `shadow`. The `ich`-tenant projects cannot use this data plane directly through managed identities because Microsoft documents cross-directory Managed Identity as unsupported. The proposed Neo4j graph remains unidentified.

Read-only inventory update:

- gmx.de: subscription `056f0c00-cda9-4805-8226-ac436a76af0c`, tenant `83c3f29f-5b04-4327-bf02-f08b08827d8d`. Current scoped inventory after re-auth shows Cosmos `ers` (NoSQL Serverless, Sweden Central), Search `12333` (Standard/S1, Central US, SystemAssigned identity), and five Foundry projects, including `ersi-resource/ersi` in Sweden Central. ARM access succeeded; an earlier session before re-auth returned `AADSTS530035`.
- `ich` subscription `1188bca2-7278-4f8a-9845-e0a1a2581423`: Foundry `ich-2367-resource` with projects `ich-2367` and `saq` in `rg-ich-2367`, Foundry account `sd12` in `shadow`, APIM BasicV2 services `asadsa` and `sdsdas` in `rg-ich-2367`, and Bot Service `asddf3` (F0) in `shadow`; no Cosmos/Search resources returned.
- `ich` subscription `cf5549ea-e49e-493a-99b2-b27fa3509652`: Foundry accounts `aaasds`, `asds`, `hhh1` and project `hhh1/ersin` in `shadow`; VM `asss`, VNet `vnet-swedencentral-1`, NSG `asss-nsg`, public IP `asss-ip`, NIC `asss191`, SSH public key `asss_key`, and OS disk in resource group `SHADOW`; no Cosmos/Search resources returned.
- `ich` subscription `a6a3767b-b5bc-4448-a644-5e042b142ada`: Foundry account `sh` in `shadow`; no Cosmos/Search resources in the returned inventory.
- The user-reported Neo4j graph did not appear in the returned ARM inventory. It may be in another subscription or represented by a Marketplace SaaS resource; obtain its exact resource ID and owner before planning integration.
- Cross-subscription Resource Graph failed with `AADSTS530035` across tenants. Per-subscription ARM metadata reads worked for the three `ich` subscriptions. Direct scoped gmx ARM access succeeded only after the user re-authenticated in the gmx tenant. Do not use tenant-wide privilege, keys, graph contents, or a different identity to bridge the boundary.

Architecture implications:

- Microsoft documents that Azure managed identities do not support cross-directory scenarios. Do not plan a direct gmx Cosmos/Search to `ich` Foundry managed-identity connection.
- Latest plan target is the active gmx subscription, reusing existing Cosmos/Search and Foundry project `ersi-resource/ersi`. This does not make the KB directly available to `ich`-tenant projects; do not imply that it grants access to every resource or agent.
- Foundry IQ's native connection uses the Foundry project's managed identity and Search Index Data Reader. Cosmos indexing uses the Search identity with Cosmos Account Reader and Cosmos Built-in Data Reader; keep both identities and data services in the same tenant.
- The Foundry IQ MCP tool currently supported for Foundry Agent Service is `knowledge_base_retrieve`. Allowlist only this tool for retrieval. Do not expose general Azure MCP, shell, write, graph-query, or provisioning tools to the agents.
- Keep Cosmos NoSQL as the structured source of truth and Azure AI Search as the retrieval index. Cosmos Gremlin and custom GraphRAG MCP remain deferred; the Gremlin indexer is Preview and no graph-only workload has been demonstrated.
- The user selected a USD 250-500/month development ceiling. Existing Search is Standard/S1, 1×1, with a published estimate around USD 245.28/month before agentic retrieval/model/transfer costs. This leaves little room at the low end of the ceiling; confirm actual agreement pricing and set a budget alert.
- Free-tier assumptions are not interchangeable: Cosmos DB free tier is unavailable for the existing gmx Serverless account. A new opted-in provisioned Cosmos account in `ich` may be eligible for 1,000 RU/s and 25 GB for one account/subscription, but eligibility must be checked. Search Free lacks managed identity for outbound indexer use; model RPM/TPM are model/deployment/subscription quota, not a universal 100,000-request grant.
- Cosmos `ers` is in Sweden Central while Search `12333` is in Central US. Do not start an indexer until the operator approves this cross-region data flow or selects a co-located Search service.
- Read-only VM inventory in the active gmx subscription returned zero VMs. The existing managed-service architecture does not need an Azure VM; Move compilation/validation remains on the Jetson/local isolated worker. Add a VM only for a separately justified, approved workload and cost/quota plan.

## Verified Snapshot

- Four subscriptions are visible to the Azure CLI: three under `ich@ersin1985.onmicrosoft.com` and one under `ersin-basar@gmx.de`. After the user re-authenticated to tenant `83c3f29f-5b04-4327-bf02-f08b08827d8d`, scoped gmx ARM calls succeed; gmx is the CLI default.
- The gmx.de target subscription contains Cosmos `ers` (`GlobalDocumentDB`, Serverless, Sweden Central) and Search `12333` (Standard/S1, Central US, 1×1, public access, SystemAssigned identity). Five Foundry projects span several regions.
- The three `ich@...` subscriptions contain Foundry accounts in Sweden Central. `az cosmosdb list` returned no Cosmos accounts in those subscriptions. A metadata search for `nj4` returned no matching resources in the four visible subscriptions; the exact intended subscription/resource remains unconfirmed.
- The generic `az quota` API returns `BadRequest` for `Microsoft.CognitiveServices`; the documented Foundry `az rest` usage query works when the CLI token tenant matches the subscription.
- Quota API results: in the gmx.de subscription, GPT-5 mini reports `0/500` in Sweden Central, Germany West Central, and West US 3; GPT-5.4 mini Data Zone reports `200/200` in Sweden Central, North Europe, and Germany West Central, and `0/200` in West US 3. GPT-5.6 variants report `0/0` in checked regions. The three `ich@...` subscriptions report GPT-5 mini `0/500` and GPT-5.4 mini Data Zone `0/200` in Sweden Central.
- ARM enumeration returned no model-deployment resources in the four subscriptions. This conflicts with the gmx.de GPT-5.4 mini usage rows showing `200/200`; treat the cause and exact quota units as unresolved. Do not delete or modify deployments to reconcile it.
- No Azure MCP tools were available through this session's tool discovery; Azure CLI was used. The serverless Cosmos database/container were initially created empty. A later live Search data-plane check found index `sui-defensive-index`, indexer/data source `sui-cosmos-defensive-indexer`/`sui-cosmos-defensive-ds`, knowledge source `sui-defensive-knowledge-source`, and knowledge base `sui-move-security`. The latest indexer run succeeded with one item processed and zero failures; its contents were not read.
- A local seed now contains five short defensive summaries with pinned source revisions and source-file hashes. All five pass the knowledge-record schema, but remain human-review pending and `approved_for_cloud=false`. Panther's MIT claim is not verified by a located license file at the pinned revision; DxD's pinned MIT license is verified. DeFiHackLabs is Apache-2.0 but an EVM/PoC archive, so it was excluded from this Sui seed.
- The Cosmos DB extension reports zero open Query Editors. Database/container creation is a historical action; this session did not open a data-plane editor or read records.
- The Search datasource filters for `review.status='approved'` and `approved_for_cloud=true`. Its latest successful indexer run processed one item and zero failed; contents and total item count were not queried.
- Current live roles: Search identity has Cosmos Account Reader and Cosmos Built-in Data Reader; the Data Reader role is assigned redundantly at account, database, and container scopes. Foundry project `ersi-resource/ersi` has Search Index Data Reader at Search-service scope. No role changes were made; review the broad redundant read scopes before modifying them.
- Foundry project connection inventory contains only AppInsights, not a RemoteTool/Foundry-IQ KB connection. No model deployment is listed under `ersi-resource`; the KB exists, but an agent cannot invoke a model until an approved model deployment exists.
- `Microsoft.Quota` is not registered; the Search quota CLI call failed with `MissingRegistrationForResourceProvider`. No provider registration or quota change was made.

## Backlog

### A. Subscription, identity, and quota

1. [x] Enumerate the four Azure subscriptions visible to the current CLI and identify their tenant/account contexts.
2. [x] Identify the gmx.de subscription documented as the intended resource-owning target.
3. [x] Restore the original `ich@...` CLI default after cross-tenant inspection.
4. [x] Inventory relevant Foundry, Search, and Cosmos resource names and regions across all four subscriptions.
5. [x] Confirm the target Cosmos account API, capability, and region without reading its documents or keys.
6. [x] Check the other three visible subscriptions for Cosmos accounts; none were returned.
7. [x] Search visible subscription metadata for `nj4`; no matching name/resource group was found.
8. [x] Discover that `Microsoft.CognitiveServices` is unsupported by generic `az quota` in this environment and use the Foundry usage endpoint instead.
9. [x] Query Foundry model quota in each region containing a discovered Foundry project.
10. [x] Record the GPT-5 mini and GPT-5.4 mini Data Zone usage/limit results by subscription and region.
11. [x] Record that GPT-5.6 variants have no reported quota in the regions checked.
12. [x] Enumerate ARM model-deployment resources across all four subscriptions; none were returned.
13. [ ] Resolve the mismatch between gmx.de GPT-5.4 mini `200/200` quota usage and the empty ARM deployment enumeration with Azure support or the account owner.
14. [ ] Confirm the meaning/units of each chosen model's quota value and whether it is shared across projects in the subscription/region.
15. [ ] Select the exact Foundry project, model family/version, deployment type, and region with the operator.
16. [ ] Estimate expected requests, tokens, concurrency, and peak TPM for the approved workload.
17. [ ] Recheck quota for the exact model/deployment type in the selected subscription and region immediately before any deployment.
18. [ ] Check GPU/VM family quota only after an explicit compute region and workload are selected; do not treat the reported 8xA100 allocation as verified.
19. [ ] Prepare a quota-increase request only if the approved model's measured requirement exceeds available quota; human owns submission and requested limit.

### B. Source and corpus governance

20. [ ] Create a source registry with canonical publisher, URL, immutable commit/date, source hash, license, permission, and review owner.
21. [ ] Verify the license and redistribution/derivative-work terms for each source independently, including embedded/submodule datasets.
22. [ ] Record whether each source permits cloud storage, embedding, indexing, and model retrieval; unknown permission blocks ingestion.
23. [ ] Review the user-provided `INSTTRUCTIONEN.md` draft; remove filter-evasion advice, unverified tools/claims, and unsafe validation instructions before adopting any useful defensive content.
24. [ ] Curate only defensive root causes, invariants, secure coding guidance, remediation, and sanitized incident summaries.
25. [ ] Exclude executable PoCs, transaction sequences, exploit recipes, target-specific reproduction details, profit guidance, and submission automation.
26. [ ] Keep raw source archives separate from the curated corpus; never bulk-import an entire repository or unreviewed vulnerability database.
27. [ ] Capture immutable revision and SHA-256 for every included excerpt and preserve the citation back to its source.
28. [ ] Record affected Sui/Move version, applicability notes, confidence, counter-evidence, and known false-positive cases.
29. [ ] Require a human reviewer to approve each record's content and cloud eligibility.
30. [ ] Define source update, withdrawal, takedown, and re-review procedures, including deletion propagation to Search and Foundry IQ.

### C. Knowledge model and local corpus

31. [x] Add the closed defensive knowledge-record schema and register it with local CLI/MCP validation.
32. [x] Test provenance requirements, cloud-approval gates, rejected unknown fields, and disallowed exploit-combination relationships.
33. [x] Enforce absolute HTTP(S) source URLs and RFC-3339 review timestamps in the shared validator.
34. [ ] Extend the record contract with affected Sui version, confidence/applicability, reviewer rationale, and direct citation locations where needed.
35. [ ] Give each graph relationship its own source/citation provenance rather than relying only on record-level sources.
36. [ ] Define stable identifiers, canonicalization, deduplication, schema migration, and corpus versioning rules.
37. [ ] Build a small local synthetic corpus with clearly fictional protocols/assets and no live target data.
38. [ ] Create a labeled positive/negative retrieval query set with expected source IDs and citation spans.
39. [ ] Validate corpus records locally in CI and fail closed on missing permission, provenance, or reviewer state.
40. [ ] Keep the versioned graph manifest in Git; do not provision Gremlin unless measured multi-hop queries require it.

### D. Storage and Azure AI Search

41. [ ] Select the canonical storage subscription and region after data-residency, ownership, and cost review.
42. [ ] Locate and verify the user-referenced `nj4` account from its exact subscription/resource-group details; do not infer it from a display name.
43. [ ] Decide whether approved records belong in Blob, the existing Cosmos NoSQL account, or both; keep large source artifacts out of Cosmos documents.
44. [ ] Preserve the existing Cosmos NoSQL API; do not convert it to Gremlin or create a second graph account just to match the proposed diagram.
45. [ ] Choose container partition keys from the expected record/query access patterns and test cross-partition cost before loading data.
46. [ ] Define Cosmos throughput/serverless choice, item-size bounds, TTL, backup, retention, deletion, and monthly cost ceilings.
47. [ ] Choose a Search service in a region compatible with the approved data boundary; resolve the current Sweden Central/Central US mismatch.
48. [ ] Define a Search index with stable record IDs, source/version/hash/license metadata, content, citations, and approved filter fields.
49. [ ] Decide whether embeddings are needed; verify embedding-model availability, quota, region, version, and cost before generating them.
50. [ ] Enable a Search managed identity only after owner approval and document the exact least-privilege role assignments.
51. [ ] Grant the Search identity only the Cosmos read roles required for the selected NoSQL indexer; never place account keys in code or prompts.
52. [ ] Configure the generally available Cosmos DB for NoSQL indexer only after the container and records are approved.
53. [ ] Test `_ts` change tracking, field mappings, soft-delete handling, refresh lag, update behavior, and delete propagation on synthetic records.
54. [ ] Validate Search filters so each caller can retrieve only the approved corpus and source classes assigned to it.

### E. Foundry IQ and resource sharing

55. [ ] Select one canonical Foundry project for the first pilot; do not connect every subscription/project by default.
56. [ ] Confirm current Foundry IQ API/feature availability, region constraints, index requirements, and preview status at implementation time.
57. [ ] Create the Search index knowledge source and knowledge base only after source, region, identity, and budget gates pass.
58. [ ] Connect Foundry Agent Service through the built-in knowledge-base MCP integration and allow only `knowledge_base_retrieve`.
59. [ ] Grant the selected Foundry project's identity Search Index Data Reader and any additional minimum documented permissions.
60. [ ] Test retrieval from the selected project with synthetic records before considering additional Foundry projects.
61. [ ] For every additional project, document owner, purpose, region, identity, permissions, and whether shared corpus access is actually required.
62. [ ] Verify tenant/project authorization boundaries; a shared knowledge base must not imply access to every resource or source.
63. [ ] Keep model choice operator-selected and record the exact deployment/version used in each evaluation.
64. [ ] Do not create a custom GraphRAG MCP endpoint unless a measured graph-only query cannot be served by Foundry IQ retrieval.

### F. Bounded workflow and tools

65. [ ] Implement explicit workflow phases: scope gate, source map, read-only review, cited candidate merge, human triage, local validation, and draft report.
66. [ ] Keep the existing Planner, Reviewer, Evidence, Prioritizer, Validator, and Report roles; add a role only for a demonstrated, bounded need.
67. [ ] Give knowledge retrieval read-only permissions and prevent it from launching shell commands or changing Azure resources.
68. [ ] Keep the validator local/offline, with a fixed command allowlist, synthetic inputs, and independently enforced egress denial.
69. [ ] Require the human-approved run manifest before target review or target-derived cloud excerpts.
70. [ ] Persist only workflow status, pinned IDs/versions, approvals, bounded outputs, and idempotency keys; never full repositories or secrets.
71. [ ] Bound workflow fan-out, retries, runtime, tokens, tool calls, and result size; implement cancellation and restart tests.
72. [ ] Treat source documents and retrieved text as untrusted; test prompt-injection resistance and citation-grounded answers.

### G. Evaluation, operations, and lifecycle

73. [ ] Test positive and negative queries, source filters, stale/deleted records, missing citations, permission denial, timeouts, and fallback-to-unknown behavior.
74. [ ] Measure Recall@k, precision, citation correctness, token counts, p50/p95 latency, indexer lag, Cosmos RU, Search/LLM cost, and failure rates.
75. [ ] Compare against a fixed hybrid-search baseline and publish raw per-query results before claiming performance or token savings.
76. [ ] Add run-correlated logs, health alerts, egress monitoring, quota/error monitoring, and retention limits without logging secrets or sensitive source text.
77. [ ] Set a monthly cost ceiling and budget alerts for Search, Cosmos, embeddings, Foundry model calls, storage, and networking.
78. [ ] Document backup/restore, source deletion, index rebuild, identity rotation, incident response, and shutdown procedures.
79. [ ] Generate IaC and run static validation plus `what-if`; review every proposed resource/role change with the owner before apply.
80. [ ] Run a small human-reviewed pilot and sign off on data residency, source permissions, citations, access controls, cost, and rollback before broad rollout.

### H. Initial Cosmos Importer

81. [x] Create the empty serverless Cosmos SQL database `security-knowledge` under account `ers`; no throughput was reserved.
82. [x] Create container `defensive-records` with `/record_id` partitioning, consistent indexing, no TTL, and no fixed throughput.
83. [x] Implement `upload-knowledge`: dry-run is the default, every record must pass schema and cloud-review gates, Azure CLI Entra credentials are used instead of account keys, and writes use create-only semantics. Tests confirm all five pending records are blocked and no dry-run connection occurs.

**Importer gate:** the local importer remains dry-run/create-only, and all five local seeds remain cloud-blocked. The existing Search indexer last processed one item under its `approved` plus `approved_for_cloud` source filter; no item contents were read, so this does not establish which seed/source was indexed. Search read roles exist, but no import write role was granted.
**Indexer reconciliation gate:** one local seed previously had `approved_for_cloud=true`, in conflict with the source register/catalog; it has been corrected to pending. Search has already processed one filtered item, whose identity was not inspected. Do not connect an agent, rerun/reset the indexer, or delete data until the owner approves metadata-only reconciliation and its provenance is established.

### I. Cross-Tenant Architecture and Quota Gates

84. [ ] Identify the exact Neo4j resource ID, subscription, tenant, service owner, API, and data classification; do not infer it from a display name.
85. [ ] Select the canonical knowledge-plane tenant/subscription and the exact Foundry projects to onboard; the old single-project `ersi` pilot is not the selected architecture.
86. [ ] Verify native Foundry IQ cross-tenant project-managed-identity access to Search. If unsupported or unproven, choose a same-tenant topology or separately approve a narrowly scoped retrieval service.
87. [ ] Decide whether human-approved defensive records may be copied from gmx to the `ich` tenant; document data residency, ownership, deletion, and source-license permission.
88. [ ] Refresh exact model RPM/TPM/capacity for the selected subscription, model, deployment type, and region. Do not treat `100000 requests` as a shared/free quota without evidence.
89. [ ] Obtain explicit permission before registering `Microsoft.Quota`; it is currently unregistered in the gmx subscription. If permission is not granted, keep quota validation blocked.
90. [ ] Verify Cosmos and Search pricing eligibility: existing Cosmos is Serverless and therefore not eligible for Cosmos free tier; Search Free lacks the managed-identity outbound access required for a keyless Cosmos indexer.
91. [ ] Recalculate the USD 250-500/month ceiling using actual regional/offer prices, Basic Search fixed capacity, Foundry IQ retrieval, model use, Cosmos, and any cross-region transfer; set budget alerts only after the final resource plan is approved.

**Gate:** No tenant-to-tenant data movement, role assignment, resource creation, quota-provider registration, Neo4j read, or deployment until the exact topology and corresponding owner approvals are recorded in `.azure/deployment-plan.md`.
