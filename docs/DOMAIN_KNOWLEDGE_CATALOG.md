# Sui Move Defensive Knowledge and Framework Catalog

Status: 2026-09-29. This is a source map for a defensive knowledge base, not a claim that every source has been imported or that every listed rule is independently validated. Cloud ingestion remains gated. Records must be paraphrased, cited, pinned, hash-verified, human-reviewed, and explicitly cleared for the intended data flow.

## Domain Coverage

| Domain | Defensive knowledge to curate | Primary source candidates | Status |
|---|---|---|---|
| Move language and abilities | `key`, `store`, `copy`, `drop`; resource lifecycle; type safety; abort behavior; verifier guarantees vs application invariants | [Sui Move Concepts](https://docs.sui.io/concepts/sui-move-concepts); Sui framework sources | Official Sui concepts page verified; immutable revision/hash and cloud permission still need recording. |
| Object model and ownership | Object IDs/UIDs, owned/shared/immutable/wrapped objects, object versions, input ownership, dynamic fields, object deletion | [Sui Object Model](https://docs.sui.io/concepts/object-model); Panther Sui patterns at the pinned revision in `data/knowledge/seed/SOURCES.md` | Official concepts page verified; current seed has one pending summary. Avoid unverified numeric runtime-limit claims. |
| Access control and capabilities | Capability issuance, abilities, transfer/lifecycle, caller identity from `TxContext`, authorization at state mutation boundaries | Pinned DXD access-control pattern; Panther Sui patterns | DXD pinned MIT license verified; cloud permission and content review pending. Panther license file not found at pin. |
| Package upgrades and dependencies | Upgrade authority/policy, package immutability, dependency linkage, object-version migration, old package compatibility | [Sui Move Concepts](https://docs.sui.io/concepts/sui-move-concepts); Panther Sui patterns; DXD upgrade guidance | Primary concepts identified; exact docs revision/hash and protocol-specific applicability review remain open. |
| Arithmetic and accounting | Units, integer bounds, conversion/rounding direction, fee ordering, balance/supply conservation, solvency and share-price invariants | Move language/framework docs; DXD Move Prover examples; Panther DeFi math/lending patterns | High-priority coverage gap: curate with synthetic examples and independently review each formula. |
| Oracle integrity | Feed identity, freshness, decimals/exponents, sign/bounds, depeg assumptions, fallback/circuit-breaker policy, observation consistency | Panther `defi/defi-oracle.md` at pinned revision; DXD oracle integration guidance | Local summary exists. Panther license status pending; exact provider-specific behavior must be checked against official provider docs. |
| DeFi accounting | AMM and order-book math, lending collateral/debt, vault shares, staking exchange rates, caps, liquidation eligibility, fee accounting | Panther DeFi patterns; DXD DeFi checklists | Candidate guidance only; never carry over a protocol's economic assumptions to another protocol without source analysis. |
| PTB composability | Command order, shared-object state after each call, object/result ownership, hot-potato completion, atomicity and per-transaction invariants | [Sui PTB Concepts](https://docs.sui.io/concepts/transactions/prog-txn-blocks); Panther Sui patterns | Official PTB page verified; use synthetic unit tests and version-appropriate node-level checks only after local approval. |
| Bridge and messaging | Message origin/authentication, replay prevention, sequence/nonce handling, destination domain, mint/burn consistency, failure recovery | Sui bridge documentation and pinned bridge/audit references to be identified | Open source-mapping gap. Do not ingest chain transaction traces or target-specific exploit narratives. |
| Events, indexers, and data consistency | Event vs authoritative state, event identity, indexer lag, replay/idempotency, checkpoint ordering, stale caches | Sui events/transaction documentation; local project architecture | Official page revision/hash and applicability matrix remain open. Treat off-chain projections as derived data, not authority. |
| Testing and formal verification | Move unit/property tests, Move Prover specifications, synthetic state, offline dependency pinning, proof/test limitations | Sui CLI and Move Prover docs; DXD prover examples; local test contracts | Sui CLI 1.80.1 is installed; target compatibility and source-level proof coverage require per-target review. No target package is present. |
| Protocol limits and availability | Object and transaction size/count bounds, dynamic-field access budgets, shared-object contention and resumability | [Sui Object Model and Limits](https://docs.sui.io/concepts/object-model); versioned `sui-protocol-config` source | Official limits page verified; numeric limits are protocol-version/config dependent and must not be copied as timeless constants. |

## Framework Inventory

| Framework/source | Purpose and fit | Provenance/licensing | Decision |
|---|---|---|---|
| Official Sui CLI / Move compiler and test runner | Compile packages and run local Move tests; the acceptance baseline for authorized packages | Installed CLI `1.80.1-671ba71e69c7`; official release archive was checksum-verified. Target/toolchain match is still required. | Use only for an authorized pinned local package with offline dependencies and verified no-egress isolation. |
| Move Prover | Formal verification against explicit Move specifications | Official documentation and version compatibility must be pinned per target. | Use for stated invariants; not a general-purpose vulnerability scanner. |
| Panther Audits Move Auditor | Sui/Aptos checklist and candidate-generation skill; not a standalone verified analyzer or MCP server | Commit `21610f0db7982dc991b356e09d38e06e149f7331`; README claims MIT, but a license file was not located at that revision. Source hashes are in the seed records. | Local candidate source only; license/content review pending. No raw prompts, PoCs, attack paths, severity claims, or model instructions are imported. |
| DXD Labs Sui/Move audit kit | Secure patterns, checklists, YAML vulnerability metadata, and Move Prover examples | Commit `d47f66fc967153fb9f9d6dd6312122db40ee2d61`; MIT license verified. README pins Sui CLI 1.64.2. | Curate selected paraphrased defensive guidance; exclude vulnerable code, test vectors, real-target details, testnet references, and raw DB imports. |
| Sui Move Ontological Framework | Research ontology and design-pattern seed, not an analyzer | Apache-2.0 at the previously reviewed v1.0 revision; recheck the exact artifact before use. | Candidate for ontology vocabulary only after artifact/hash review. |
| Skry | Experimental static-analysis/LLM candidate generator | Apache-2.0 reported in prior research; no release and no cloud/model mode approved. | Defer execution; consider static/read-only ideas only after a pinned-source review. |
| Third-party `sui-prover` | Boogie/Z3-backed verification framework | No published release in prior review; exact commit/license/dependency review still open. | Defer; distinguish from the official Move Prover. |
| SunWeb3Sec DeFiHackLabs | EVM/Solidity incident reproductions using Foundry | Apache-2.0; inspected repository revision `1dee165a8760240238590a2a3f46ceec8810c534`; README describes 875 incidents and includes executable PoC material. | Excluded from the Sui corpus. Do not import its PoCs, transaction recipes, or loss/profit data. A future sanitized, chain-agnostic lesson would require separate relevance and human review. |
| Public audit reports (MoveBit, Zellic, OtterSec, others) | Potential source of historical root causes and mitigations | Per-report ownership, reuse rights, pin, and content hash have not been reviewed. | Metadata-only leads until report-specific reuse permission and Sui applicability are verified; no bulk scraping. |
| NVD and GitHub Advisory Database | General vulnerability/advisory metadata; often not Move/Sui-specific | Dataset terms, license, source version, and Move relevance require source-specific review. | Search/index candidates only; not a Sui domain corpus until curated and attributed. |

## Current Local Seed

Five concise defensive summaries are staged under [`data/knowledge/seed/`](../data/knowledge/seed/SOURCES.md): shared-object authorization, PTB invariant boundaries, package-upgrade invariants, oracle data integrity, and capability provenance. Each has a pinned source path and SHA-256; all five pass the closed knowledge-record schema. They remain `review.status=pending` and `approved_for_cloud=false`.

## Ingestion Rules

- “All sources” is not a permissible ingestion unit. Review each source and each record; exclude unknown or incompatible rights.
- Do not upload complete repositories, public incident databases, vulnerable examples, executable tests, PoCs, transaction sequences, private audit reports, secrets, or user-specific target material.
- Official Sui documentation pages are canonical conceptual references, but the pages have not yet been pinned to immutable revisions and content hashes for this corpus. Use only original concise summaries until those records are completed.

Local gap summary:

- Official-doc provenance is still incomplete for most Sui concept pages.
- The current seed corpus is narrow and intentionally pending cloud review.
- Panther remains license-pending at the pinned revision; keep it as a local-only candidate until that is resolved.
- A synthetic local evaluation corpus and fixed query set are still missing.
- A local synthetic evaluation set now exists under `data/eval/`, but it still needs execution against the current seed corpus and future provenance-reviewed sources.
- Cosmos account `ers` is NoSQL Serverless in Sweden Central and contains `security-knowledge/defensive-records`. Existing Search `12333` is Standard/S1 in Central US; its indexer, Search index, knowledge source, and knowledge base `sui-move-security` exist. The latest run processed one source item under approved/cloud-approved filters, but a local seed had conflicting cloud-approval metadata and was reverted to pending. The indexed item may be stale or a different approved record; contents were not read. Do not trigger another indexer run or connect an agent until owner-approved metadata-only reconciliation, cross-region flow approval, and the remaining source gates pass.
- Keep the ontology/versioned relationship graph in local version control first. The available Cosmos account is not Gremlin; do not change API type or create a Gremlin account without a demonstrated need and a separate approved design.

Immediate safe follow-up work:

- Pin revision/hash/license metadata for the remaining official Sui sources.
- Expand the defensive corpus with missing domains using synthetic, non-executable summaries only.
- Add a local query/evaluation set to support offline validation.
- Run the synthetic evaluation set only against local, pending records until cloud approval exists.
