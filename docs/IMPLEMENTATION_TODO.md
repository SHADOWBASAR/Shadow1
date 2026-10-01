# Implementation Roadmap

Status date: 2026-09-29. This roadmap continues the exported Azure-native architecture chat and the workspace research. It is a staged plan, not authorization to access a target or provision Azure resources.

## Latest Target Direction

The newest user instruction supersedes the earlier `ich`-tenant target: plan against active gmx.de subscription `056f0c00-cda9-4805-8226-ac436a76af0c`, reusing Cosmos `ers`, Search `12333`, and Foundry project `ersi-resource/ersi`. After the user re-authenticated, scoped ARM access succeeded. Cosmos is in Sweden Central and Search is in Central US, so any new indexer run or retrieval remains gated on data-flow approval. The `ich`-tenant agents cannot directly access gmx through managed identity.

## Architecture Update: Cross-Tenant Knowledge Plane

The latest operator instruction supersedes the earlier `ich` target: use gmx subscription `056f0c00-cda9-4805-8226-ac436a76af0c`, reusing Cosmos `ers`, Search `12333`, and Foundry project `ersi-resource/ersi`. ARM access now succeeds after re-authentication; no resource changes were made. The reported Neo4j resource ID remains unknown.

Read-only ARM inventory succeeded for the three `ich` subscriptions and, after re-authentication, the gmx subscription. Microsoft documents that managed identities do not support cross-directory access, so gmx resources cannot be connected directly to `ich` Foundry projects using their managed identities. The current plan serves gmx Foundry `ersi-resource/ersi` only; `ich` access requires a separately designed, approved bridge. Cosmos is in Sweden Central and Search is in Central US, so indexing remains gated on approval of that cross-region flow. See [the Azure platform backlog](AZURE_PLATFORM_TODO.md) and [the current deployment plan](../.azure/deployment-plan.md).

The user selected a USD 250-500/month development ceiling. Do not assume a general 100,000-request free allowance: Foundry model limits are quota-specific. Cosmos free tier does not apply to the existing Serverless account; Search Free lacks outbound managed identity for the planned keyless indexer. Gremlin and exploit data remain excluded.

## Guardrails

- Only review a local Sui Move package that has an explicitly authorized bounty scope, pinned repository revision, and allowed methods.
- Keep source analysis and validation offline by default. Import only a user-supplied, checksummed snapshot; fetching chain state requires separate approval and read-only credentials.
- Validation uses synthetic objects and local tests. Do not build asset-draining PoCs, exploit-generation chains, signing/submission, liquidation automation, or automated bounty submission.
- Human approval is required before any target run, cloud data flow, Azure deployment, or report disclosure.
- Foundry receives only minimum authorized, redacted excerpts. Never send secrets, keys, signatures, full repositories, or full chat exports.

## Verified Baseline

- [x] Confirmed host: Jetson Orin Nano, Linux aarch64, Python 3.12.3.
- [x] Installed project venv dependencies: MAF 1.19, Foundry hosting, Cosmos checkpoint adapter, Azure SDKs, JSON Schema, and tests.
- [x] Pinned MCP SDK to `mcp==1.28.1`; v2.2.0 conflicts with Foundry Hosting's `mcp<2` requirement.
- [x] Implemented and stdio-tested a local MCP server with only schema checking and bounded artifact validation; VS Code config denies writes and network.
- [x] `pip check`, imports for MAF/Foundry/Cosmos/Identity/Search, and ten schema/MCP tests pass.
- [x] Configured workspace Azure MCP allowlist: `search`, `cosmos`, `documentation`, `foundry`, `foundryextensions`; `readOnly=true`. Workspace `serverMode` is `all` so individual tools can be exposed.
- [x] Confirmed Azure MCP and GitHub Copilot for Azure extensions are installed. Azure CLI was used after MCP discovery returned no tools. The Cosmos database/container were initially provisioned empty; current live RBAC and Search metadata are recorded under Phase 7A below.
- [ ] Start/restart Azure MCP in VS Code and verify the five allowlisted read-only namespaces' individual tools appear in Copilot Chat. On 2026-09-29 the process was absent, and the attempted Azure Cosmos MCP discovery returned `The tool cosmos was not found`; this session cannot inspect Azure resources. Sui custom agents intentionally have narrower tool lists.
- [ ] Keep the existing global GitHub MCP configuration unchanged; review its write-capable tools before enabling it for audit runs.

## Phase 1: Authorization and Target Pinning

- [ ] Record program name, scope URL, allowed targets, permitted methods, disclosure rules, and expiration.
- [ ] Identify the exact local Move package, repository revision, package path, and Sui CLI/toolchain version.
- [ ] Create a human-reviewed run manifest; reject missing scope, unpinned revisions, or unapproved cloud excerpts.
- [ ] Confirm source/license permissions for every document and historical incident used in retrieval.

**Gate:** no target review or package install until the target revision and toolchain are pinned.

## Phase 2: Jetson Local Validation Environment

- [x] Install the official Sui `mainnet-v1.80.1` Ubuntu-aarch64 CLI archive after checksum verification; extract only `/home/or/.local/share/sui/mainnet-v1.80.1/sui` and verify `sui 1.80.1-671ba71e69c7`.
- [ ] Confirm that this CLI build matches the authorized target's required revision before running package commands. No Sui client configuration or wallet was created.
- [x] Leave the archive's `sui-fork` and other binaries unextracted; fork/snapshot behavior has not been approved or validated.
- [ ] Build an approved dependency cache; fail closed if `sui move build` or tests would fetch dependencies.
- [ ] Establish an isolated worker with outbound network denied and resource/time limits; verify enforcement independently. Docker/Podman are absent on this host, and no alternative isolation has yet been verified.
- [ ] Run official `sui move build` and `sui move test` only in the authorized local package after the manifest is approved.
- [ ] Add minimal synthetic-state regression/property tests for confirmed issues; record command, revision, output hash, and reviewer status.

**Current blocker:** no authorized target `Move.toml`/commit, offline dependency cache, or independently verified no-egress sandbox is available. The CLI is installed, but no target build/test has been run.

## Phase 3: Review and Validation Frameworks

- [ ] Use the official Move compiler/tests as the acceptance baseline.
- [ ] Evaluate Skry and Panther Move Auditor as optional candidate/checklist generators. Pin source and license; verify every result against source and tests.
- [ ] Evaluate Sui Prover only for explicitly written invariants and a pinned compatible toolchain.
- [ ] Consider Movy only after verifying a canonical repository, release, license, offline behavior, and synthetic-state support.
- [ ] Keep general offensive tool fleets and auto-exploit pipelines excluded.
- [ ] Reassess the optional `agent-dev-cli` inspector when its `agent-framework-core` requirement supports MAF 1.19; current `<1.3` conflicts. It is intentionally excluded from the Jetson profile.

**Unverified names from the chat:** exact GitHub repository searches for “A1 Sui Move fuzzing”, “REX Sui Move fuzzing”, and “A1 Agentic Exploit Generator” returned no repositories. Do not install a similarly named Docker image. Reconsider only with a canonical owner/repository, immutable tag or digest, source, license, provenance, and a reviewed offline sandbox. The claimed exploit-generation/compiler-feedback behavior is out of scope regardless.

## Phase 4: Sui Security Knowledge Coverage

Build a versioned, cited, license-reviewed corpus of root causes and invariants, not executable exploit recipes. Every entry records source URL, publisher, date/revision, content hash, license/permission, affected Sui version, confidence, and human verification status.

Use the [domain knowledge and framework catalog](DOMAIN_KNOWLEDGE_CATALOG.md) as the source map. It separates verified facts, candidate sources, unresolved license/revision work, and excluded corpora.

- [ ] Move semantics and object lifecycle: abilities, UID/object ownership, shared objects, dynamic fields, capabilities, transfer rules, package initialization and upgrades.
- [ ] Access control and governance: capability reachability, role transitions, upgrade authority, pause/emergency controls, and migration invariants.
- [ ] Arithmetic/accounting: overflow/underflow, rounding direction, decimal conversion, fee ordering, conservation, share/supply and solvency invariants.
- [ ] Oracle correctness: source authorization, freshness/staleness, confidence bounds, decimal normalization, fallback behavior, update ordering, and synthetic manipulation cases.
- [ ] DeFi accounting domains: AMM/order-book price and liquidity math, vault shares, lending collateral/debt accrual, liquidation eligibility/caps, staking/LST mint-redeem exchange rates, and bridge/message replay validation.
- [ ] PTB/composability: call ordering, shared-object versioning, atomicity assumptions, resource/capability reuse, and cross-package type/asset identity.
- [ ] Data/integration correctness: events vs authoritative state, indexer lag, checkpoint/replay consistency, duplicate messages, and stale caches.
- [ ] For each domain, record expected invariants, disconfirming evidence, safe synthetic tests, common false positives, and remediation patterns.

**Gate:** model-generated hypotheses are never promoted to findings without source evidence, reachability, local regression tests, and human triage.

## Phase 5: Local MAF Workflow

- [ ] Implement explicit phases: intake/scope gate, deterministic source map, bounded read-only review, cited candidate merge, human triage, allowlisted local validation, report draft.
- [ ] Keep reviewers read/search-only; make the validator a separate local worker with a fixed command allowlist and independently enforced network denial.
- [ ] Bound fan-out, retries, time, tokens, tool calls, and cancellation. Persist idempotency keys and resumable workflow status.
- [ ] Store only workflow checkpoints and approved metadata; never serialize credentials or arbitrary shell/tool instructions.
- [ ] Add tests for missing authorization, unsafe data flow, cancellation, restart/idempotency, duplicate findings, and fail-closed validation.
- [ ] Keep AI model calls disabled until the user selects a Foundry model and approves a minimal data-flow test.

## Phase 6: MCP Operations

- [x] Azure MCP extension present; workspace configuration limits exposed namespaces and sets read-only mode.
- [x] Local `suiAuditLocal` server is configured in `.vscode/mcp.json` with sandboxing, no writes, no network, and only two local validation tools.
- [ ] Restart the Azure MCP server in VS Code, confirm it is running, and inspect the actual exposed tool list.
- [ ] Verify `search` and `cosmos` tools cannot mutate resources under the effective read-only configuration.
- [ ] Add only explicitly approved services/tools; do not enable all namespaces or broad shell/deploy operations.
- [ ] Review GitHub MCP write scopes separately; do not autostart it as part of Azure MCP setup.
- [ ] Record MCP server/extension version, enabled namespaces, auth owner, endpoints, data classification, and network policy.

## Phase 7: Azure Reference Architecture (Plan Only)

No Azure resources are provisioned by this roadmap. Once a subscription, region, data boundary, and budget are explicitly selected, prepare IaC and a `what-if` for human review.

Track the implementation in the [Azure platform backlog](AZURE_PLATFORM_TODO.md). Cosmos database/container and Search index/knowledge-base objects exist; the latest indexer run processed one item. A local seed's cloud-approval flag conflicted with the source register and was corrected to pending, so the existing indexed item may be stale or a different approved record. Do not connect agents, rerun the indexer, or delete data until owner-approved metadata-only reconciliation establishes provenance.

- **Foundry / MAF:** orchestration/control plane for bounded workflows after code and privacy tests exist. Hosted agents do not run Sui builds/fuzzing. Model choice stays operator-controlled.
- **Cosmos DB:** the selected gmx.de subscription already contains Cosmos account `ers`, API kind `GlobalDocumentDB`, Serverless, in Sweden Central; it is NoSQL and has no Gremlin capability. Preserve that API and workload. Use the generally available Cosmos DB for NoSQL Search indexer as a candidate only after corpus and data-flow approval; do not create a Gremlin account to match the original diagram.
- **Azure AI Search:** Standard/S1 service `12333` exists in Central US (1×1), with SystemAssigned identity and an existing defensive index/Knowledge Base. Search costs about USD 245.28/month by published estimate before retrieval/model costs. The Cosmos DB for NoSQL indexer is generally available; the separate Gremlin indexer is Preview and does not apply to this account. Cosmos NoSQL indexing creates searchable documents, not graph traversals.
- **Azure VM:** no VM exists in the active gmx subscription. The current managed-service KB architecture needs no VM; Move build/test remains on the Jetson/local isolated worker. Do not create a cloud VM without a distinct workload, data-flow approval, and quota/cost plan.
- **Foundry IQ:** create a knowledge source over a compatible existing Search index, add it to a knowledge base, and connect Foundry Agent Service using its built-in MCP endpoint with only `knowledge_base_retrieve` allowlisted. Do not build a custom GraphRAG MCP server for normal retrieval.
- **Cosmos Gremlin graph model (only if selected):** approved node labels: protocol, package/module, asset, oracle, invariant, defensive root-cause pattern, source, and sanitized incident summary. Approved edges require provenance and may include `forked-from`, `uses-module`, `shares-asset`, `depends-on-oracle`, `violates-invariant-of`, `applies-to`, and `supported-by`. Exclude exploit-code, transaction-step, `canCombineWith`, profit, and submission data. Choose partition keys and graph IDs from actual traversals and tenancy; do not cargo-cult `/partitionKey`.
- **MCP:** Foundry IQ's native MCP retrieval path is preferred. Add a separate graph traversal MCP only for a demonstrated graph-only query, with fixed parameterized read-only traversal templates, bounded depth/results/time, identity-based auth where supported, prompt-injection defenses, and tool allowlisting. Never take arbitrary Gremlin text from an agent. Foundry documents Azure Functions hosting, but its MCP guidance notes key-based auth and that private Function hosting is not internally validated; private MCP's tested hosting route is Azure Container Apps.
- **Blob Storage:** immutable, content-addressed source excerpts, approved snapshots, evidence bundles, and evaluation artifacts, separated by source and output permissions.
- **Identity/network:** managed identities, least-privilege RBAC, private endpoints/VNet where supported, explicit outbound allowlists, Key Vault for secrets, no credentials in repo/MCP prompts. Search `12333` already has a system-assigned identity and Cosmos Account Reader plus Cosmos Built-in Data Reader; those data-reader roles are redundantly assigned at account, database, and container scopes. Foundry project `ersi-resource/ersi` already has Search Index Data Reader. Do not alter these roles without approval. Cosmos and Search report public network access enabled; Cosmos has no IP/VNet rules and local auth is enabled. Review effective ACLs, cross-region transfer/residency, and cost before further indexing. Do not alter these settings without approval.
- **Compute:** Jetson or a separately isolated CPU worker for pinned Move build/tests. Azure Batch is not approved for Belobog or target fuzzing. Microsoft Batch can scale pools to zero, but allocated idle nodes remain compute capacity; zero-node autoscaling/deallocation, job-specific pool cleanup, quota, regional SKU availability, and cost ceilings must be explicitly verified before any approved bounded job. A100 is only for separately benchmarked model inference, never assumed to speed up Move compilation.
- **Operations:** Application Insights/OpenTelemetry, run-correlated audit logs, cost ceilings, retention/region policy, alerts for unexpected egress, and tested deletion/retention controls.
- **Deployment order:** approve scope/data residency/cost -> validate quota and region -> generate Bicep/Terraform -> run static validation and `what-if` -> human approval -> provision -> least-privilege smoke test -> review logs/cost -> stop/cleanup decision.

### Phase 7A: Existing Account and Service Discovery (Read-Only)

- [ ] Restart Azure MCP in VS Code and confirm its effective tool list and read-only state. If unavailable, stop and report the access gap; do not silently switch to a write-capable path.
- [x] Checked the active session's tool registry for Azure resource, Cosmos, Search, Foundry, and quota MCP tools; none were available. Azure CLI was used for read-only metadata and quota checks instead.
- [x] Checked the Cosmos DB extension connection list; it reports zero open Query Editors. The empty container was created with Azure CLI; no data-plane connection is active.
- [x] Read-only Azure CLI inventory: Cosmos account `ers`, resource group `shadow`, subscription `056f0c00-cda9-4805-8226-ac436a76af0c`, tenant `83c3f29f-5b04-4327-bf02-f08b08827d8d` (active identity `ersin-basar@gmx.de`); `GlobalDocumentDB`, `EnableServerless`, Sweden Central, no Gremlin capability. `publicNetworkAccess=Enabled`, no IP/VNet rules, `disableLocalAuth=false`. No database documents, container contents, keys, or graph contents were read.
- [x] Follow-up check found no prior SQL database and created serverless database `security-knowledge` and container `defensive-records` with `/record_id` partitioning, no TTL, and no fixed RU allocation. At that initial snapshot it was empty; a later Search indexer run processed one item, without content inspection.
- [x] Initial Cosmos SQL role-assignment inventory was empty. Current post-login inventory now shows Search MI Cosmos Account Reader and Built-in Data Reader at account, database, and container scopes. Do not modify these roles without approval; the redundant broad Data Reader scopes need least-privilege review.
- [x] Rechecked the gmx subscription after user re-authentication: Cosmos `ers` remains NoSQL/Serverless in Sweden Central; Search `12333` is Standard in Central US with public access and a SystemAssigned identity. Five Foundry projects are present. The region crossing remains gated on approval.
- [x] For planning only, identify `ers` plus Foundry project `ersi-resource/ersi` in Sweden Central as the best co-located pilot candidate. This is not a resource selection or deployment; Search `12333` remains in Central US and is excluded from the pilot until cross-region residency is approved or an EU Search target is chosen.
- [x] Inventoried the three other signed-in `ich@...` subscriptions: Foundry accounts are in Sweden Central, no Cosmos accounts were returned, and a metadata search found no `nj4` resource in any of the four visible subscriptions. The intended `nj4` resource/subscription still needs an exact identifier from its owner.
- [x] Checked Foundry model quota across discovered Foundry regions using the documented `az rest` usage endpoint after confirming the token tenant. Generic `az quota` returns `BadRequest` for `Microsoft.CognitiveServices`.
- [x] GPT-5 mini reports `0/500` in target Sweden Central, Germany West Central, and West US 3. GPT-5.4 mini Data Zone reports `200/200` in target Sweden Central, North Europe, and Germany West Central, and `0/200` in West US 3. GPT-5.6 variants report `0/0` in checked target regions. The three `ich@...` subscriptions report GPT-5 mini `0/500` and GPT-5.4 mini Data Zone `0/200` in Sweden Central.
- [x] ARM enumeration returned no model-deployment resources in the four subscriptions. This conflicts with the target quota API's `200/200` GPT-5.4 mini rows; exact units and cause remain unresolved. Do not delete or change deployments based on this discrepancy.
- [x] Restored the CLI default to the `ich@...` subscription after the prior inventory. The current implementation switched back to the gmx.de owner context; no role assignments, model deployments, or document data have been changed.
- [x] Read-only inventory found Search Standard service `12333` in Central US (1 replica/partition, public access enabled, SystemAssigned identity) and five Foundry/AIServices projects. Cosmos/Search region mismatch needs residency, transfer-cost, and latency review.
- [ ] Review effective Cosmos firewall/VNet rules and role assignments using the owner tenant; do not read keys or documents during this review.
- [x] Distinguished the separate `ich@ersin1985.onmicrosoft.com` identity in tenant `b77a2903-5fc0-447d-ae77-01631be6de88`. An earlier request against the gmx.de subscription used this wrong issuer and returned `AADSTS530035`; explicitly selecting the matching gmx.de context succeeded. Do not use tenant-wide elevated access to bridge identity boundaries.
- [ ] Check `Microsoft.ContainerService` registration only in the subscription that will host the intended Agent Service resource. Do not register providers until that deployment is approved; the prior `NotRegistered` check was against a different subscription.
- [x] Inspected existing Search/Foundry resource metadata and regions. Proposed gmx consumer is `ersi-resource/ersi` in Sweden Central. Search contains the defensive index/data source/indexer/knowledge source/knowledge base; the Foundry project has Search Index Data Reader but no RemoteTool KB connection. No model deployment is listed. Data-region approval is still required.
- [ ] Decide whether graph traversals are a real requirement. If not demonstrated by representative queries, keep the version-controlled graph manifest and skip Gremlin provisioning.
- [ ] For the discovered NoSQL account, test the GA Cosmos DB for NoSQL indexer on a small, approved defensive-only container. Validate `_ts` change tracking, any soft-delete policy, field mappings, citation/provenance, indexer lag, and update/deletion round-trip. Do not configure a Gremlin indexer for this account.

**Gate:** no reads of customer graph contents, data ingestion, role assignments, service creation, or deployment until the account owner approves the precise resources, purpose, data classification, region, budget, and identity changes.

### Phase 7B: Defensive Corpus and Retrieval Proof

- [ ] Inventory candidate sources individually: canonical URL/revision, publisher, license/permission, Sui/Move relevance, content hash, and update policy. Exclude unknown-license sources.
- [x] Initial source check: `DXD-LABS/dxd-audit-kit-smartcontract` exists at pinned commit `d47f66fc967153fb9f9d6dd6312122db40ee2d61` with MIT LICENSE and Sui/Move YAML content. Its README pins Sui CLI 1.64.2; check compatibility with installed CLI 1.80.1 and review each referenced subsource before use.
- [ ] Curate only selected safe patterns, root-cause summaries, and remediation from DxD. Exclude raw vulnerable Move samples, executable test vectors, real-project reproduction details, and testnet transaction references. Do not ingest the full repository or raw vulnerability database into Azure.
- [ ] Curate to defensive root causes, invariants, remediation, and sanitized incident summaries. Remove executable PoCs, attack sequences, exploit-combination instructions, and profit/submission material before cloud transfer.
- [x] Add `.github/schemas/knowledge-record.schema.json` with stable IDs, defensive domains/relationships, source revision/hash/license/permission provenance, reviewer status, and an explicit cloud-approval gate; register it with the local CLI/MCP validators. Tests reject unknown fields, exploit-combination relations, and cloud approval without approved provenance. Schema validity does not replace semantic review.
- [x] Create five local defensive seed summaries in `data/knowledge/seed/` with pinned source URLs and SHA-256 values; all five pass local schema validation. Every entry remains human-review pending and explicitly blocked from cloud ingestion.
- [x] Create the seed source register: DxD's pinned MIT license is verified; Panther's MIT claim is present in its README but a license file was not located at the pin; DeFiHackLabs is Apache-2.0 but EVM/PoC-focused and excluded from the Sui seed.
- [x] Map the 11 defensive knowledge domains to official references or named candidate sources in `docs/DOMAIN_KNOWLEDGE_CATALOG.md`; unresolved revision, license, and domain-applicability checks remain explicit.
- [x] Implement `upload-knowledge` with dry-run default, schema/cloud-review gates, Azure CLI Entra auth, and create-only writes. Fourteen tests pass; dry-run blocks all five pending records without contacting Azure.
- [x] Implement a Cosmos importer with schema/approval enforcement, Azure CLI credentials, dry-run default, and create-only writes. All five seeds remain blocked because their human/cloud review is pending.
- [ ] Build a small synthetic/sample corpus and fixed query/evaluation set locally. Record expected citations and negative queries before connecting Azure services.
- [ ] If the Gremlin indexer is approved, test vertices and edges as separate inputs/index projections; prove update and deletion behavior, indexer lag, and exact citation/provenance round-trip.
- [ ] Create the Search index and a search-index knowledge source only after index criteria are checked. Create the knowledge base using a currently supported API version and explicitly label every Preview dependency.
- [ ] Connect the Foundry project to the knowledge base MCP endpoint, allow only `knowledge_base_retrieve`, and use Entra ID/managed identity with least privilege. Confirm model/data-flow approval before a query is sent.
- [ ] Test positive/negative retrieval, citations, source filters, permissions, prompt-injection documents, stale/deleted records, timeouts, and fallback-to-unknown behavior.
- [ ] Benchmark against a fixed no-graph/hybrid-search baseline. Record raw per-query Recall@k/precision, citation correctness, token counts, p50/p95 latency, RU, Search/LLM cost, refresh lag, and failure rate. Do not claim vendor-independent token savings without a reproducible rerun.

**Gate:** no production agent or broad corpus until data-flow review, license review, retrieval/citation tests, identity review, cost estimate, and Preview risk acceptance pass.

### Phase 7D: Optional Batch Compute (Not Approved)

- [ ] Do not create a Batch account, pool, or job for Belobog. Its public Zenodo record is GPL-2.0-only and includes a 2.2-GB prebuilt artifact archive; only MD5 checksums are listed and the archive/image has not been inspected.
- [ ] If a future, explicitly authorized use is proposed, require a pinned target commit and bounty scope, immutable source/image provenance, cryptographic SHA-256, license review, independent image inspection, synthetic-only test intent, enforced no-egress network policy, node/task/time/cost caps, and human approval before preparing Batch IaC.
- [ ] Use an autoscale-to-zero or job-scoped pool with deletion after completion; do not describe Batch as billing only while a task runs. VM, storage, and networking charges and allocated idle nodes must be included in an estimate.

**Gate:** the current workspace has no authorized target package, pinned target revision, independently verified egress-denial environment, or Batch budget/region approval. No Batch provisioning or fuzzing job is permitted at this stage.

### Phase 7C: Optional Graph Traversal MCP

- [ ] Add only if the benchmark shows queries that require live graph traversal rather than indexed retrieval.
- [ ] Implement a separate stateless MCP service with a fixed read-only tool allowlist and input schemas; no raw query field, write tool, shell, or general network fetch.
- [ ] Enforce parameter validation, traversal depth/result/time limits, rate limits, caller authorization, audit records, and prompt-injection handling; return source IDs/citations with every result.
- [ ] Verify the selected hosting path supports the required private networking and Entra identity. Prefer the Foundry-native knowledge-base tool otherwise; do not assume the Functions key-based endpoint satisfies the private/identity requirement.
- [ ] Test tool schemas, authorization denial, bounded results, query injection, timeout behavior, duplicate calls, and no-write behavior using synthetic graph data.

**Gate:** separate explicit approval for the endpoint, network exposure, identity/RBAC, and cloud deployment is required before hosting or connecting the MCP server.

## Phase 8: Evidence and Human Disclosure

- [ ] Candidate report: affected source/lines, preconditions, evidence hashes, disconfirming evidence, confidence, invariant, remediation, and safe test intent.
- [ ] Validation report: exact pinned revision/toolchain/command, synthetic-only assertion, independently verified network denial, result hash, and reviewer.
- [ ] Human verifies bounty scope, severity, impact, and disclosure instructions. A human submits; this system never submits automatically.

## Deferred / Excluded

- No A1/REX exploit generator, profit ranking, transaction construction/submission, signing, liquidation automation, or bounty auto-submission.
- No live Mainnet/Testnet access or fetching `latest` state; a pinned snapshot import remains a separate human-approved offline gate.
- No automatic Azure provisioning, model deployment, A100 allocation, MCP write access, or use of the full chat export as a retrieval corpus.
- An earlier Cosmos inventory attempt used the wrong tenant and returned `AADSTS530035`. A later explicit read-only query in the resource-owning gmx.de tenant succeeded; no Cosmos database documents, graph contents, or keys were read.
- No Belobog archive/image was downloaded or run. Its Zenodo record is tracked as an unreviewed candidate only.

## Evidence Matrix (2026-09-29)

| Candidate | Primary-source evidence | Platform / license / maturity | Decision |
|---|---|---|---|
| Sui CLI + Move tests | [Sui install docs](https://docs.sui.io/guides/developer/getting-started/sui-install), [Move tests/build docs](https://docs.sui.io/guides/developer/first-app/move-test), and official [mainnet-v1.80.1 release](https://github.com/MystenLabs/sui/releases/tag/mainnet-v1.80.1). The Mainnet tag object is `782577ca…`; Mainnet and Testnet publish the same ARM64 archive digest `d257b82dbc7f84f84fa95f1aaae413b72813ffe728ccb5c1012e714929262f20`. The installed binary reports `sui 1.80.1-671ba71e69c7`, matching the shared asset build suffix. | Official CLI; Ubuntu ARM64 archive; `sui move build` may fetch dependencies; `sui move test` is the local test baseline. | Installed versioned, with no client/wallet/network configuration. Use for a target only after its required version and offline dependencies are approved. |
| `suiup` | [MystenLabs/suiup v0.0.14](https://github.com/MystenLabs/suiup/releases/tag/v0.0.14) publishes `suiup-Linux-musl-arm64.tar.gz`, SHA-256 `9e5f211342014b45fd221188002f2acf97da96aa262095af3373de62c40272c6`. Its README supports pinned Sui versions and says installer ARM64 support does not guarantee every managed binary supports that architecture. v0.0.14 says `sui-fork` support was removed. | Official MystenLabs version manager; Apache-2.0; ARM64 installer release. Downloads selected tool releases from GitHub. | Optional version manager; direct pinned Sui release is simpler for this one-time install. Do not use it to add an unverified fork. |
| Skry | [nowarp/skry](https://github.com/nowarp/skry) describes static analysis plus LLM classification and cross-module taint analysis; it focuses on access control, governance, and centralization issues. The README labels it an experimental proof of concept and exposes `manual`, API, and Claude CLI modes. | Python; Apache-2.0; no releases; proof of concept; model/API mode adds a separate data-flow boundary. | Defer install. Consider only manual/static checks after source pin and isolation; no model mode until AI approval. |
| Panther Move Auditor | [pantheraudits/move-auditor](https://github.com/pantheraudits/move-auditor) is version 3.12.0 in its README, MIT, with Sui/Aptos and DeFi checklists. It is distributed as a Codex/Claude skill, not an MCP server or standalone verified analyzer; its README says humans reproduce and triage candidates. GitHub currently shows no published release assets. | Agent skill/checklist; MIT; self-published benchmark and coverage claims; no standalone executable release. | Use as a reviewed pattern/checklist source only. Do not copy prompts that request exploit construction; retain evidence and human-validation gates. |
| Sui Prover | [asymptotic-code/sui-prover](https://github.com/asymptotic-code/sui-prover) is a Boogie/Z3-backed formal verifier. Its docs require a separate specification package and run `sui-prover --path ./specs`; current repository has active commits but no GitHub release. | Rust/Move/Boogie; no published GitHub release; requires explicit, compatible specs and toolchain. | Best optional formal gate for written invariants after target pinning; not a generic vulnerability scanner. Build only from a pinned commit and verify license/dependencies first. |
| Sui Move Ontological Framework | [Giatzis/Sui-Move-Ontological-Framework v.1.0](https://github.com/Giatzis/Sui-Move-Ontological-Framework/releases/tag/v.1.0) (commit `7dfb731…`, Apache-2.0) contains an OWL model, four secure design patterns, DCR graphs, and validation codebases identified as September 2025. Repository README calls it a research framework. | Research artifact; one contributor, no stars at review time; the ontology/pattern data are not a running static analyzer. | Use as a versioned domain-corpus seed after license/provenance and artifact review. Do not claim coverage or integrate it as an autonomous verifier. |
| V2E | [jwzhang-zzz/V2E](https://github.com/jwzhang-zzz/V2E) describes itself as a preliminary EVM exploit-generation/execution framework, with ityfuzz and PoC generation modules; documented vulnerability classes are Solidity/EVM-specific. No release is published. | Rust/Solidity/Python; EVM-focused; exploit generation and execution are explicit. | Excluded. Do not clone, build, pull images, or run it in this Sui defensive harness. Only abstract non-executable evaluation concepts may be considered. |
| VulnSage | [arXiv:2604.05130](https://arxiv.org/abs/2604.05130) describes a multi-agent automated exploit-generation framework; [arXiv:2503.17885](https://arxiv.org/abs/2503.17885) uses the same name for C/C++ zero-shot vulnerability detection. Exact GitHub search did not identify a canonical Sui Move implementation. | Name collision across different research; neither source establishes Sui Move support or the chat's claimed 146 Sui zero-days. | Do not integrate exploit generation. Treat the 146 claim as unverified; transfer only high-level, non-executable evaluation ideas if separately reviewed. |
| MCP Python SDK | Official [modelcontextprotocol/python-sdk v1.28.1](https://pypi.org/project/mcp/1.28.1/) is MIT, Python 3.10+, and provides `FastMCP`, stdio, and in-memory test transport. It is the SDK maintenance line. SDK v2.2.0 is newer but conflicts with `agent-framework-foundry-hosting==1.0.0b260918`, which requires `mcp<2`. | Official SDK; MIT; v1.28.1 is compatible with the pinned Foundry Hosting stack. | Pin `mcp==1.28.1` in this environment; re-evaluate v2 only when Foundry Hosting removes the `<2` constraint. |
| Azure MCP Server | [Microsoft overview](https://learn.microsoft.com/en-us/azure/developer/azure-mcp-server/overview) says tools use Entra ID/RBAC and capabilities follow permissions. The installed VS Code extension exposes `azureMcp.readOnly`, `enabledServices`, and `serverMode`. | Workspace configuration allowlists five namespaces and is read-only. No Azure MCP resource tools were available through this session's tool registry. Azure CLI metadata-only access to the explicit gmx.de target succeeded; the earlier wrong-issuer failure is not a current access blocker. | Restart/refresh Azure MCP in VS Code and inspect its effective read-only tools; do not widen to all Azure namespaces or treat CLI access as proof of MCP authorization. |
| Azure AI Search | [Microsoft overview](https://learn.microsoft.com/en-us/azure/search/search-what-is-azure-search) documents classic index-first retrieval and hybrid full-text/vector search; agentic retrieval has a separate knowledge-base/LLM path. | Managed Azure service; query/index capabilities have service/region/sku costs. | Start with classic hybrid indexes and citations. Do not add agentic retrieval/model planning to the pre-AI phase. |
| Azure Cosmos DB | Microsoft [Python SDK best practices](https://learn.microsoft.com/en-us/azure/cosmos-db/nosql/best-practice-python) recommends singleton clients, async clients for async services, and retry/diagnostic practices. | Managed Azure NoSQL; partitioning, throughput, and storage affect cost and query patterns. | Use only for small structured workflow/checkpoint metadata after measuring access patterns. Use Blob for large corpora/artifacts. |
| Microsoft Agent Framework / Functions / Batch | [Agent Framework releases](https://github.com/microsoft/agent-framework/releases) include Python 1.19.0; official docs describe sequential, concurrent, handoff, group-chat and Magentic patterns. [Functions pricing](https://azure.microsoft.com/en-us/pricing/details/functions/) gives Consumption 1M executions + 400,000 GB-s monthly per subscription for paid Consumption subscriptions, with storage/networking separate. [Batch autoscale](https://learn.microsoft.com/en-us/azure/batch/batch-automatic-scaling) supports target zero; [nodes/pools](https://learn.microsoft.com/en-us/azure/batch/nodes-and-pools) describe pool lifetime and job-scoped cleanup. | Python project already pins Agent Framework >=1.19,<2. Functions and Batch are not deployed. Idle allocated Batch nodes are not equivalent to task-only billing. | Keep explicit, human-gated workflow orchestration. Functions ETL is not needed until approved sources/data flow exist. Batch only for a separately approved safe workload; never Belobog in current setup. |
| Cosmos Gremlin indexer + Foundry IQ | Microsoft documents the [Gremlin indexer](https://learn.microsoft.com/en-us/azure/search/search-how-to-index-cosmosdb-gremlin) as Preview with registration; default `g.V()` indexes vertices and `g.E()` can index edges separately. [Search-index knowledge sources](https://learn.microsoft.com/en-us/azure/search/agentic-knowledge-source-how-to-search-index) can wrap an existing index. [Foundry IQ connection](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/foundry-iq-connect) uses the built-in MCP `knowledge_base_retrieve` tool. | Requires a compatible Cosmos Gremlin account, Azure AI Search and Foundry resources, matching regions/permissions, and Preview acceptance for the Gremlin indexer path. Availability and account fit were not inspected. | Candidate architecture only. First identify the existing Cosmos API read-only; prove vertex/edge mapping, index criteria, citations, identity, refresh/deletion, region, cost and quality on a small approved corpus. No custom GraphRAG MCP for ordinary KB retrieval. |
| Foundry MCP / Azure Functions MCP | [Foundry MCP guidance](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/model-context-protocol) recommends tool allowlists and approval for high-risk calls; its private MCP guidance identifies Azure Container Apps as the tested route. [Azure Functions MCP bindings](https://learn.microsoft.com/en-us/azure/azure-functions/functions-bindings-mcp) support remote MCP hosting, with transport and auth constraints. | Foundry KB has a built-in retrieval MCP endpoint. Custom graph tools add a distinct endpoint, identity, authorization, and network boundary. | Use built-in `knowledge_base_retrieve` first. Only add a strictly read-only, bounded traversal tool if a measured use case requires it; check current auth/network support and preview status before deployment. |
| DxD-Labs Sui/Move audit kit | [DXD-LABS/dxd-audit-kit-smartcontract](https://github.com/DXD-LABS/dxd-audit-kit-smartcontract/tree/d47f66fc967153fb9f9d6dd6312122db40ee2d61) at commit `d47f66fc967153fb9f9d6dd6312122db40ee2d61`; pinned LICENSE is MIT. README and `vuln-db/README.md` describe Move/Sui checklists, patterns, YAML writeups, Prover examples, and tests; README pins Sui CLI 1.64.2. | Public repository; self-reported coverage and audit examples not independently validated; one visible contributor on inspected page. | Candidate for selected local, curated defensive records only. Check CLI compatibility and every included subsource's provenance/license. Exclude executable samples, test vectors and testnet references from cloud corpus. |
| Belobog Move fuzzing artifact | [Zenodo v1](https://zenodo.org/records/21062917), DOI `10.5281/zenodo.21062917`, published 2026-06-30. Record describes Sui/Aptos experiments and provides source archive (25.9 MB) plus prebuilt reproduction archive (2.2 GB); license is GPL-2.0-only; listed checksums are MD5. | Artifact exists, but contents, Docker image digest/signature, dependencies, network behavior, and no-egress property have not been independently inspected. | Do not download, execute, or submit to Azure Batch in this workspace. Reconsider only after separate scope approval, archive/image review, SHA-256 pinning, license review, synthetic-only intent, and independently enforced network isolation. |
| Movy / GAEV / TracExp / EvoPoC | Exact GitHub repository searches for [Movy Sui Move](https://github.com/search?q=Movy+Move+Sui&type=repositories), [GAEV](https://github.com/search?q=GAEV+Sui+Move&type=repositories), [TracExp](https://github.com/search?q=TracExp+Sui+Move&type=repositories), and [EvoPoC](https://github.com/search?q=EvoPoC+Sui+Move&type=repositories) returned zero repositories. | No canonical Sui Move source/version/license identified from these exact names. | Unverified; no install or benchmark claims. Ask for canonical repository/paper if one is known. |
| KASS / DXD / Cecuro | Exact GitHub searches for [KASS Sui Move fuzzing](https://github.com/search?q=KASS+Sui+Move+fuzzing&type=repositories), [DXD smart-contract security](https://github.com/search?q=DXD+smart+contract+security&type=repositories), and [Cecuro security framework](https://github.com/search?q=Cecuro+security+framework&type=repositories) returned no matching repositories. | Ambiguous names; no canonical source, version, or license established. | Unverified; do not install or repeat the chat's claimed scores. Request exact paper/repository if the user has it. |
| A1 / REX exploit generator | Exact [A1 Agentic Exploit Generator](https://github.com/search?q=%22A1+Agentic+Exploit+Generator%22&type=repositories) and [REX Sui Move fuzzing](https://github.com/search?q=REX+Sui+Move+fuzzing&type=repositories) repository searches returned zero. Docker Hub searches are generic/noisy and do not establish a canonical image or owner. | No verifiable canonical project, release, license, or image digest. The chat describes exploit generation/profit ranking/compiler-feedback. | Excluded from this defensive harness. Do not pull/run an ambiguous image. The described exploit-generation/profit workflow is outside this tool's safety contract. |
| Galene / Sui fork | The exact [fuzzland/galene](https://github.com/fuzzland/galene) URL returned 404 and a [GitHub repo search](https://github.com/search?q=Galene+Sui+snapshot&type=repositories) returned zero. [fuzzland/ityfuzz-sui-fork](https://github.com/fuzzland/ityfuzz-sui-fork) exists but has no release, description, or evidence of current snapshot-fidelity guarantees. | Candidate fork source is old/unclear; license files list Apache-2.0 and CC-BY-4.0; not a verified local Mainnet-state emulator. | Do not treat as an approved sandbox. Prefer local package tests; separately review any proposed fork, pinned snapshot, offline/no-egress behavior, and license. |

**Evidence rule:** a repository or documentation claim is not a verified capability. Pin versions and hashes, reproduce local installation/build/tests, inspect licenses and network behavior, and record false-positive/coverage limitations before an optional tool enters a run.