---
name: cosmos-memory-state-ops
description: Verify the existing shared Azure Cosmos DB NoSQL summary store and distinguish it from Microsoft Foundry agent lifecycle state.
---

- For the summary store, use only `COSMOS_ENDPOINT`, `COSMOS_DATABASE` and `COSMOS_CONTAINER` from the selected environment. Do not use a default database, create resources or treat a Foundry project connection as a second memory backend.
- Check variable presence without revealing values. With explicit live-read authorization, use the configured data-plane identity to verify the selected existing container and exactly `/agent_env` as partition key. On a mismatch, stop; do not provision a replacement.
- Keep OpenClaw memory and Cognee/local graphs authoritative. Do not export session transcripts, graph contents, credentials or raw evidence; only explicitly reviewed, bounded defensive summaries belong in the sync path.
- Cloud access and Foundry lifecycle operations are separate; dry-run first. Existing memory, containers, role assignments and credentials require separate authorization for changes.
