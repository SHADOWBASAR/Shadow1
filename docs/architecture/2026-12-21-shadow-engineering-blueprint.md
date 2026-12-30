# SHADOW Engineering Blueprint (`2026-12-21`, v27.0)

> **Scope:** Compact, lossless architectural reference complementing [2026-12-21-shadow-target-architecture.md](2026-12-21-shadow-target-architecture.md) and `.agents/rules/00..40-*.md`. Strictly defensive vulnerability auditing, formal invariant verification, offline patched-control confirmation (`0` Mainnet TX).

## 1. Rust Modularization & Zero-JSON IPC (`.agents/rules/10`)
- **`F-27` Preservation:** `bound_local_crates_count() == 28` + `pub mod monitor;` in `rust_controller/src/lib.rs` remain mandatory.
- **Strangler-Fig Target:** Decompose `18` `rust_controller/src/` files `> 1,000 LOC` incrementally into `250–400 LOC` submodules; consolidate duplicates back into the `28` crates.
- **Tokio Async Hygiene (`S7487` / `S7493`):** Avoid blocking `std::fs` / `std::process::Command` in `async fn`; prefer `tokio::fs`, `tokio::process::Command`, `spawn_blocking`, and dedicated `rusqlite` WAL writer threads.
- **Zero-JSON IPC Hot-Path:** Lock-free Apache Arrow IPC v2 (`Write-Temp + fsync + atomic POSIX rename` or `memfd`), preferring `lbug_l2_w1_w10.arrow` with seamless fallback to `kuzu_l2_w1_w10.arrow`.
- **Toolchain & Schema SSOT:** `schemars 1.0+` -> `schemas/` Draft `2020-12`, `cargo-nextest`, `cargo test --doc`, `cargo-machete`.

## 2. Python, Multi-Platform `uv` & Azure/Cosmos Singleton (`.agents/rules/20`)
- **Explicit Azure Auth Factory:** [`src/sui_audit_workflow/azure_auth_factory.py`](../../src/sui_audit_workflow/azure_auth_factory.py) replaces bare `DefaultAzureCredential()` with explicit `ManagedIdentityCredential` (VM), `WorkloadIdentityCredential` (OIDC CI), or `AzureCliCredential(process_timeout=20)` (local). Windows WAM hang mitigation: `az config set core.enable_broker_on_windows=false`.
- **Singleton `CosmosClient` Guards:** `connection_timeout=10`, `read_timeout=15.0`, `timeout=30`, `retry_total=3`, `retry_backoff_max=10`, `retry_write=0`, strictly routed across `plan_chunks`, `decisions`, `progress`, `sessions`.
- **Subprocess & Lock Hygiene:** Private `0o700` `.locks/` under `$SHADOW_IPC_ROOT` (Sonar `S5443`), POSIX `start_new_session=True` + `os.killpg` on timeout.
- **Multi-Platform `uv`:** `pyproject.toml` + `uv.lock` with `explicit = true` PyTorch indices (Windows CPU, Azure `x86_64` CPU, Jetson `aarch64 sm_87` CUDA `13.2`).

## 3. Post-Kùzu Multi-Graph Stack (`.agents/rules/30`)
- **F-28 Preservation:** Existing `kuzu_*` archives (`0.11.3`, archived `2025-10-10`) are never deleted or modified.
- **Primary L2 Embedded Successor:** **LadybugDB `0.24.0`** (`import ladybug`, MIT, CSR + WCOJ + NaviX Disk-HNSW + Multi-Writer `#308`), migrated non-destructively via isolated Parquet `EXPORT DATABASE` / `IMPORT DATABASE` subprocesses (preventing `pybind11` C++ `Database` symbol collision).
- **Complementary Graph Roles:**
  - `HelixDB`: Tier-A Rust graph + vector + BM25 + 4096-bit HDC dedup.
  - `DuckPGQ`: Strictly Read-Only (`rowid`-CSR segfault prevention).
  - `ArcadeDB >= 26.10.1`: Fail-closed CVE guard (`CVE-2026-114059`, `75841`, `75842`, `76225`), loopback-only (`127.0.0.1`), Groovy/JS disabled, never co-resident with Neo4j, never on 8 GB Jetson.
  - `FalkorDB`: Optional GraphBLAS scratchpad.
  - `Neo4j / Aura`: L3 Master + Read-Only OAuth MCP + Serverless GDS.
  - `BigQuery`: Cold-path lake only.

## 4. OWASP-2026 MCP, CI Auto-Sync, MAF `1.26+`, Telemetry & DevTest Labs (`.agents/rules/40`)
- **MCP Hardening:** Version-pinned, least-privilege (`GitHub MCP v2.4.1 /readonly`, `Azure MCP v3 --read-only`, granular ADO OAuth scopes, zero plaintext tokens).
- **Loop-Free 5-JSON Auto-Sync:** `lefthook` + `check-jsonschema` (Draft `2020-12`), `GITHUB_TOKEN`, `[skip ci]`, actor guard (`github.actor != 'github-actions[bot]'`), 40-char pinned Action SHAs.
- **MAF `1.26+`:** `CosmosCheckpointStore` + OTel-GenAI-Spans; zero `MemoryContextProvider` (deprecated `2026-12-31`).
- **OTLP / Kusto:** Direct OTLP (GA) -> `shadow-telemetry-law` `ShadowAcceptance_CL` with separate `HeartbeatAge`, `DataAge`, `ApplyLag` (`null` offline); Grafana Cloud Free `60 s` scrape.
- **Disposable E2E:** Azure DevTest Labs with enforced Auto-Shutdown policies.
