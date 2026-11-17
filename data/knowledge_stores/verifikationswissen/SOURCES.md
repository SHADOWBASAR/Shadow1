# Defensive Seed Source Register

Review date: 2026-09-29. This register covers the five local seed records only. It is not cloud-ingestion approval.

## Included as summarized leads

### Panther Audits Move Auditor

- Repository: `https://github.com/pantheraudits/move-auditor`
- Revision: `21610f0db7982dc991b356e09d38e06e149f7331`
- Files referenced: `sui-patterns.md`; `defi/defi-oracle.md`
- SHA-256: `42ee5490f4affc64d3d0eaf35064951c19fa83fc69c728791d5e4f11feb145fc`; `67f315e62bab952e889817f900912ddabab844bd9df8f1fbadc87e372144c4a0`
- License: repository README claims MIT; a root `LICENSE` file was not located at the pinned revision during this check. License status remains pending for cloud use.
- Use: short, independently worded summaries of Sui object authorization, PTB state invariants, package upgrades, and oracle-data validation.
- Exclusions: raw patterns, prompts, PoC content, attack flows, unverified severity claims, and the repository's performance/count claims.
- Human content review and cloud permission: pending.

### DXD Labs audit kit

- Repository: `https://github.com/DXD-LABS/dxd-audit-kit-smartcontract`
- Revision: `d47f66fc967153fb9f9d6dd6312122db40ee2d61`
- File referenced: `secure-patterns/patterns/pattern_access_control.yaml`
- SHA-256: `0a72b8020a99f379f677cf34461b44e72cc42577849eece6e355faf188e37bb8`
- License: MIT license verified at the pinned revision.
- Use: one short summary of capability provenance and authorization.
- Exclusions: vulnerable samples, test vectors, live-target details, integration tests, and the full YAML vulnerability database.
- Human content review and cloud permission: pending.

## Excluded from this Sui seed

### SunWeb3Sec DeFiHackLabs

- Repository: `https://github.com/SunWeb3Sec/DeFiHackLabs`
- Revision observed: `1dee165a8760240238590a2a3f46ceec8810c534`
- License: Apache-2.0 shown by the repository.
- Scope: Solidity/EVM Foundry reproduction archive; the repository describes 875 incidents and contains executable PoCs and transaction-oriented reproduction material. It is not a Sui Move source.
- Decision: no incident code, transaction data, loss figures, or PoC-derived records copied into this seed. Reconsider only sanitized, non-executable root-cause summaries that are demonstrably relevant to Sui and separately reviewed.

## Cloud gate

Every seed record has `review.status=pending` and `review.approved_for_cloud=false`. The Panther entries also have `license_status=pending`; all sources have `permission_status=pending`. No record is eligible for Cosmos, Search, Blob, Foundry IQ, or model retrieval until a human completes source/content review and explicitly approves the data flow.

Open provenance gaps:

- Official Sui docs still need immutable revision and content-hash capture.
- Panther remains pending on license and permission review.
- Missing defensive-topic seeds remain to be added locally before any cloud review.

Safe local sequence:

1. Capture pinned source metadata for official Sui docs.
2. Add missing defensive summaries one topic at a time.
3. Keep every new seed pending and cloud-blocked until reviewed.
