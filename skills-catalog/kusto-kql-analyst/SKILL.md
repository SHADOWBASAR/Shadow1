---
name: kusto-kql-analyst
description: Query SHADOW telemetry with bounded read-only KQL against the authorized environment.
---

# Kusto telemetry

OpenClaw role: `shadow-db-kusto`. Resolve the registered cluster/database and environment, use the configured read identity and discover the `kusto_adx` / `kusto_query` read tool when available.

- Use the minimum UTC window and tables needed to answer the question. Filter by timestamp and the exact run, operation or correlation ID. Project only required fields and use `summarize`, `take` or `top` to bound output.
- Query example after validating the table and timestamp columns: `Telemetry | where Timestamp between (startUtc .. endUtc) | summarize Events=count() by bin(Timestamp, 5m)`. Bind `startUtc` and `endUtc` as datetimes through the available query parameter interface.
- Kusto is read-only in every environment. Do not send management commands, ingestion, export or retention operations, or cross-cluster/database queries outside the approved scope.
- For reproducibility include the environment, database/table, UTC time window, query or sanitized query reference, and any request ID. Distinguish an empty result from a failed, partial or unavailable query.
