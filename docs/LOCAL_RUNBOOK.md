# Local Runbook

Status: 2026-10-01

This runbook defines the immediate local-only execution path.

## Step 1: Evaluate the corpus

- Read `data/eval/queries.json`.
- Match each query against the local seed corpus.
- Verify the expected record IDs and domains.
- Log any missing coverage.

## Step 2: Expand the corpus

- For each missing topic, create one short defensive seed.
- Keep the new record pending and cloud-blocked.
- Add a source placeholder if provenance is not yet pinned.

## Step 3: Keep docs aligned

- Update the implementation and provenance docs.
- Do not change Azure resources.
- Do not widen permissions.
