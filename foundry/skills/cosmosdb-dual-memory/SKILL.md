---
name: cosmosdb-dual-memory
description: Read-only MCP and dry-run CLI access to curated Azure Cosmos DB memory for SHADOW dev/staging/prod partitions.
---

# Cosmos DB dual memory adapter

Use `scripts/cosmos_memory_mcp.py` for SHADOW curated memory records stored in an **existing Azure Cosmos DB for NoSQL** container. The adapter is provider-independent at the MCP surface and does not provision cloud resources.

## Safety contract

- Environment variables are the only cloud configuration:
  - `COSMOS_ENDPOINT`
  - `COSMOS_DATABASE`
  - `COSMOS_CONTAINER`
- Authentication defaults to `DefaultAzureCredential`.
- Key fallback is disabled unless both `COSMOS_ENABLE_KEY_FALLBACK=1` and `COSMOS_KEY` are set. The adapter never prints credential values.
- Container partition key is `/agent_env`; records must use `agent_env` of `dev`, `staging`, or `prod`.
- MCP stdio is **read-only**: health/list/read tools only. There is no remote MCP write tool.
- CLI writes are dry-run/read-only by default. Actual writes require `write-curated --allow-write --execute` and are rejected for `prod`. Inserts cannot overwrite an existing record ID.
- Only explicitly reviewed/curated defensive facts, session summaries and swarm states are accepted. Facts are limited to `E1` or `E2`; the adapter rejects grade mismatches and never upgrades or changes grades. Review and authorization must occur before invoking the adapter; a JSON approval label is not proof of review.
- Do not export raw transcripts, workboard dumps, graphs, arbitrary payloads, exploit instructions, or attack workflow content.

## Local validation commands

```bash
python scripts/cosmos_memory_mcp.py health
python scripts/cosmos_memory_mcp.py write-curated reviewed_record.json
python scripts/cosmos_memory_mcp.py write-curated reviewed_record.json --allow-write
```

The first command and dry-run write validations do not contact Cosmos. `list`, `read`, and `write-curated --allow-write --execute` require the Cosmos SDK, a configured existing container, and valid Azure credentials.

## MCP command

```bash
python scripts/cosmos_memory_mcp.py
```

Exposed tools:

- `cosmos_memory_health` — non-secret local configuration summary, no cloud contact.
- `cosmos_list_memory(agent_env, limit)` — bounded read from one `/agent_env` partition.
- `cosmos_read_memory(record_id, agent_env)` — read one curated record from one `/agent_env` partition.

## Schema

Records must validate against `foundry/cosmos/cosmos-memory-schema.json`. Required high-level fields include `id`, `schema_version`, `agent_env`, `record_type`, `summary`, `provenance`, `evidence_grade`, `facts`, and `review`.
