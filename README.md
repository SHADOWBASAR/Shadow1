# HAKI Sui Shadow Audit

A separate, defensive workspace for reviewing Sui Move code that is explicitly in scope for a bug-bounty program or owned by the operator. It is derived from the read-only principles of `haki-sui-shadow`, but it is not a copy of the arbitrage runtime and contains no transaction executor.

## Safety contract

- Audit only a local checkout of an explicitly authorized target. Record the program scope, repository URL, pinned commit, and permitted testing methods before analysis.
- Keep target analysis local and offline by default. Do not access live networks, submit transactions, sign/sponsor, move assets, or create liquidation sequences. A bounded parallel read-only review may run only after a human approves a manifest for an explicitly authorized, pinned local revision. Importing a pinned, checksummed snapshot is separate from fetching it; any fetch needs separate explicit approval and read-only credentials.
- Reproduce a suspected defect only with synthetic test objects in the local Sui test framework or a locally controlled sandbox. Never produce a drain script or a reusable exploit against a deployed target.
- Stop when authorization or scope is unclear. Human reviewers own severity, report submission, and disclosure.
- Never place credentials, private keys, API keys, signed transactions, or user secrets in source, prompts, findings, or Foundry requests.

## Workflow

1. **Scope:** identify the authorized package and pin the exact source revision.
2. **Build and baseline:** use the Sui toolchain documented for that project; run `sui move build` and `sui move test` from the package directory. This workspace itself is a harness, not a Move package.
3. **Review:** use the read-only `Sui Audit Planner` and `Sui Move Reviewer` agents. After scope approval, independent review branches may inspect only the same pinned local revision. Treat Skry and Move Auditor as candidate generators/checklists, not proof systems.
4. **Validate locally:** ask `Sui Local Validator` to run only local tests/builds. Add a minimal regression test with synthetic assets for a confirmed issue. The validator never fetches snapshots or makes network calls.
5. **Report:** document affected code, preconditions, evidence, bounded impact, fix, regression-test result, confidence, and the bounty program's disclosure rules. A human reviews and submits; the workspace never submits automatically.

## AI and compute

Select an approved Microsoft Foundry model in the VS Code model picker. The custom agents below leave `model` unset so the operator chooses the model; no API key or endpoint is checked into this repository. Keep model context small and send only the minimum authorized code needed for a review.

The operator reports an approved 8xA100 allocation and budget. The endpoint, region, quota, model license, network policy, and serving cost still need environment verification. If enabled, use it only for separately evaluated model inference or batch evaluation, not Sui Move build/test execution. It is not configured or provisioned by this workspace. Benchmark one approved model path before adding parallel model calls.

## Implementation contracts

- Approved run manifests, candidate findings, and local validation results use the closed JSON Schemas in [`.github/schemas/`](.github/schemas/).
- Azure orchestration and retrieval are optional control-plane services. They receive only minimum, permission-approved excerpts; they never receive secrets or an unredacted full target repository by default.
- A Sui state snapshot must be pinned and checksummed before offline import. A command that fetches `latest` from a network is not offline.
- Offline execution does not itself establish bounty authorization or legal compliance. Scope, program rules, and disclosure remain human responsibilities.

## Current setup facts

- The source HAKI Shadow repository has no `Move.toml` package; it is a Rust/TypeScript read-only Shadow system. This new workspace therefore does not claim to audit HAKI's own Move contracts.
- The current host is a Jetson Orin Nano (aarch64) with Python 3.12.3, Node.js 26.8.1, Rust/Cargo, Azure CLI 2.90.0, and azd 1.34.0.
- The project `.venv` has MAF, Foundry hosting, Cosmos checkpoint, Azure SDK, MCP SDK 1.28.1, and test dependencies installed. `pip check`, MAF/Azure imports, ten schema/MCP tests, the local MCP in-memory test, and an actual stdio handshake pass.
- Sui CLI `1.80.1-671ba71e69c7` is installed at `/home/or/.local/share/sui/mainnet-v1.80.1/sui` from the official Ubuntu-aarch64 release archive after SHA-256 verification. Only the `sui` binary was extracted; no client, wallet, network, or active environment was configured. No target `Move.toml` is present, so no Move build/test was run. Docker and Podman remain absent.
- The Azure CLI exposes four subscriptions across the `ersin-basar@gmx.de` and `ich@ersin1985.onmicrosoft.com` tenants. The documented gmx.de subscription was queried explicitly with its matching tenant; the original ich default context was restored afterward. See [`docs/AZURE_PLATFORM_TODO.md`](docs/AZURE_PLATFORM_TODO.md) for the quota/resource snapshot and unresolved model-usage discrepancy.
- Read-only Azure CLI inventory found Cosmos account `ers` in resource group `shadow`, Sweden Central, API kind `GlobalDocumentDB` with `EnableServerless` and no Gremlin capability. Its account metadata reports public network access enabled, no IP/VNet rules, and local auth enabled. The empty serverless `security-knowledge` database and `defensive-records` container are now provisioned; no role assignments, account keys, or document data were changed/read.
- The same subscription contains one Standard Azure AI Search service in Central US and five Foundry/AIServices projects. The Search service is public-network enabled and has no system-assigned identity. Region, network, data-residency, and identity review are required before ingestion. No Search indexer, Foundry IQ knowledge base, or Foundry agent connection was configured.
- The Jetson profile excludes the optional `agent-dev-cli` debug extra because it requires `agent-framework-core<1.3`, conflicting with the required MAF 1.19 stack. Azure MCP is configured read-only but its server/tools were not available in the active Copilot session; Azure CLI was used for the metadata-only inventory.
- Framework evidence and integration choices are in [`docs/RESEARCH_AND_ARCHITECTURE.md`](docs/RESEARCH_AND_ARCHITECTURE.md).

## VS Code

Recommended extensions are listed in `.vscode/extensions.json`. Use Copilot Chat Agent mode and invoke the narrowest relevant custom agent. `.vscode/mcp.json` contains a sandboxed, no-network local validator MCP; `.vscode/settings.json` limits Azure MCP to read-only Search/Cosmos/documentation/Foundry namespaces. No Foundry project or cloud connection was configured; secrets stay in VS Code secret storage.
