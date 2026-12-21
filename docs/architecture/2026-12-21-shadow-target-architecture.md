# SHADOW Zielarchitektur-Delta (`2026-12-21`)

> **Zweck:** Kompakte, eigenständige Delta-Referenz zwischen dem verifizierten Live-Stand (`HEAD b3659fdb`, Branch `feat/movy-01-06-integration`, `PKG-133` / `v26.1`) und dem modularen Ziel-Regelwerk unter `.agents/rules/00..40`. Bestehende Master-Dokumente (`docs/00-MASTER-ARCHITECTURE-PLAN.md`, `implementation_plan.md`, `shadow1_full_architecture_master_plan.md`) bleiben unberührt.

---

## 1. Kern-Governance & Modell-Hygiene (`.agents/rules/00-shadow-core-governance.md`)

| Thema | Live-Stand (`b3659fdb`) | Zielzustand (`2026-12-21`) | Offenes Umsetzungs-Delta |
| :--- | :--- | :--- | :--- |
| `F-27`/`F-28` | `28` lokale Crates + `pub mod monitor;` grün (`gitops_guard.py check-protection` Exit `0`) | Unverändert verpflichtend | Bereits erfüllt; dauerhaft über Guard erzwingen |
| Live-Repo-First & PKG-Floor | `docs/coordination.json` Header zeigt noch `PKG-130`/`332c5330` vs. real `HEAD b3659fdb` (`PKG-133`) | Immer zuerst `git rev-parse HEAD` / `git status -sb`; monotoner PKG-Floor | Regel aktiv; Hauptchat-SSOT-Sync im regulären Paket-Abschluss |
| Modell- & Kosten-Hygiene | `AGENTS.md` ohne `Gemini Helium`-Ablösung & ohne HTTP-400-/PDF-Guard; historische `Argon`-Treffer in Alt-Docs | `0 Argon`, `Gemini Helium` (GA 18.12.2026, `$1,50/$7,50`), HTTP-400-Guard (`thinking_level: none` nur Helium), PDF `content_layers: ["page_text"]`, Bounded Loops (`max_steps <= 20`, max. `2` CI-Repair-Runden) | Regel aktiv; Legacy-Model-Strings bei Folge-Edits bereinigen |
| Mess- & Verifikationssemantik | `measured_zero`, `content_digest` & `UNCHECKED` partiell implementiert | Durchgängig `content_digest != run_id`, `missing != measured_zero`, dreiwertige Non-Vacuity (`PASS/FAIL/UNCHECKED`), Read-Only `@verifier` (`< 60` Zeilen), 3-Stufen-Hierarchie | Regel aktiv; schrittweise auf alle neuen/berührten Pipelines ausweiten |

---

## 2. Rust-Modularisierung & Zero-JSON-IPC (`.agents/rules/10-rust-modularization-and-ipc.md`)

| Thema | Live-Stand (`b3659fdb`) | Zielzustand | Offenes Umsetzungs-Delta |
| :--- | :--- | :--- | :--- |
| Monolithen (`> 1.000` LOC) | `18` Dateien `> 1.000` LOC in `rust_controller/src/` (u.a. `main.rs` `11.830`, `vm_execution_bridge.rs` `10.151`, `storage_router.rs` `7.799`, `invariant_synthesizer.rs` `5.237`, `parallax_fork.rs` `4.758`, `mission_filter.rs` `4.361`) | Strangler-Fig-Zerlegung auf `250–400` LOC/Submodul; Duplikate zurück in `28` geschützte Crates | Folge-PKGs auf disjunkten Worktrees |
| Tokio-/Sonar-Hygiene | `std::fs::` in `17` Dateien & `std::process::Command` in `3` Dateien in `rust_controller/src/` | `0` blockierendes Sync-I/O in `async fn` (`tokio::fs`, `tokio::process::Command`, `spawn_blocking`, dedizierter `rusqlite`-Thread); kein `let _ =` auf `Result` | Folge-PKG: Async-I/O-Migration + `clippy.toml` anlegen |
| Schema-SSOT & Test-Runner | `.config/nextest.toml` vorhanden; `schemas/*.json` handgepflegt (Draft `2020-12`); `ci.yml` nutzt `cargo test` | `schemars 1.0+` SSOT → `schemas/`; `cargo-nextest` + `cargo test --doc` + `cargo-machete` | Folge-PKG: `schemars` + `ci.yml`-Umstellung |
| Zero-JSON-IPC | Arrow-IPC-Streams & SQLite-Bus aktiv; `memfd` & `rusqlite` noch `0` Treffer in `rust_controller/Cargo.toml` | Arrow IPC v2 via Write-Temp + atomares POSIX-`rename()` (oder `memfd` gegen `SIGBUS`) + Safe-Rust `rusqlite` WAL (`0` Python-Subprozesse aus Rust) | Folge-PKG: `rusqlite` & `memfd`/atomic-rename absichern |

---

## 3. Python, Multi-Plattform-`uv` & Azure/Cosmos (`.agents/rules/20-python-azure-cosmos-and-uv.md`)

| Thema | Live-Stand (`b3659fdb`) | Zielzustand | Offenes Umsetzungs-Delta |
| :--- | :--- | :--- | :--- |
| Multi-Plattform-`uv` | `pyproject.toml` vorhanden, aber kein `uv.lock` und keine `explicit = true` PyTorch-Indizes | `pyproject.toml` + `uv.lock` mit `explicit = true` für Windows CPU, Azure `x86_64` CPU & Jetson `aarch64 sm_87` CUDA `13.2` | Folge-PKG: `uv`-Migration & Lockfile |
| Azure Auth & Cosmos | Blankes `DefaultAzureCredential()` in `5` Skripten (u.a. `cosmos_memory_mcp.py`, `sync_swarm_and_architecture_memory.py`); `0× ManagedIdentityCredential`; `CosmosClient` ohne harte Timeouts | Explizite Singleton-Factory (`ManagedIdentityCredential` VM / `AzureCliCredential(process_timeout=20)` lokal / OIDC CI) + Singleton `CosmosClient` (`connection_timeout=10`, `read_timeout=15.0`, `timeout=30`, `retry_total=3`, `retry_backoff_max=10`, `retry_write=0`, 4-Container-Routing) | Folge-PKG: zentrale Auth-/Cosmos-Factory einführen |
| Foundry-Embeddings | `shadow1-resource.cognitiveservices.azure.com` & 1536-d Batching in `sync_swarm_and_architecture_memory.py` bereits aktiv; `.openai.azure.com` nur noch in `_archive_202611/` | Durchgängig `cognitiveservices.azure.com` + vollständiges 100er-Batching (kein `docs[:100]`) | Weitgehend erfüllt; Archiv isoliert lassen |
| Windows-CLI, Shell & Sonar | `SHADOW_IPC_ROOT` (`25` Dateien), `math.isclose` (`10`), `_sanitize_local_dir` (`1`); kein `enable_broker_on_windows=false`, kein `check-jsonschema`, kein `start_new_session` in `scripts/`/`src/` | Non-Interactive-Env + `start_new_session=True`/`os.killpg` + Pydantic v2 + `check-jsonschema` + Sonar `S8701–S8707`/`S5443`/`S1244` + volle Aktivierung von `research/*` & `offline_timeseries_parity.py` | Folge-PKG: Helper-Härtung & CI-Check |

---

## 4. Post-Kùzu-Graphen, Deterministische Priorisierung, Telemetrie & Edge (`.agents/rules/30-graphs-math-telemetry-and-edge.md`)

| Thema | Live-Stand (`b3659fdb`) | Zielzustand | Offenes Umsetzungs-Delta |
| :--- | :--- | :--- | :--- |
| Post-Kùzu Graph-Routing | `LadybugDB`, `HelixDB`, `ArcadeDB`, `DuckPGQ`, `FalkorDB` im Code/Docs genannt; `pyproject.toml` pinnt noch `kuzu>=0.11,<1` (`lbug`: `0` Treffer) | `lbug` (`v0.24+`) als L2-Nachfolger, `HelixDB`, `FalkorDB`, `ArcadeDB >= 26.10.1` (CVE-gehärtet, nie neben Neo4j, nie auf Jetson), `Neo4j Aura` OAuth MCP Read-Only + Serverless GDS, `DuckPGQ` Read-Only, `BigQuery` Cold-Path | Folge-PKG: `lbug`-Integration & ArcadeDB-Version-Guard |
| Deterministische Math | 5 Leontief-Guards (`effort_leontief.py`) & Fixed-Share Hedge (`release_learning.py`) bereits implementiert | Zusätzlich `Event-Reset UCB` (`0` Treffer bisher), 3-Zeiten-Vertrag (`imported_at`/`describes_code_at`/`modeled_effect_lag`), `[first_affected, first_fixed)`, E1-Prior-Cap (`0` Pulls / `0.0` Reward) | Folge-PKG: Event-Reset UCB in `scheduler.py` / `scheduler.rs` |
| Kusto / OTLP / Grafana | `ShadowAcceptance_CL` & OTLP-Referenz im Prometheus-Exporter vorhanden | Direct OTLP (GA) mit getrennten `HeartbeatAge`/`DataAge`/`ApplyLag` (`null` offline); Monitor Pipeline nur Non-Prod; Grafana Cloud Free `60 s` | Folge-PKG: OTLP-Exporter-Schema prüfen |
| Jetson Orin Nano (`7,31 GiB`) | `sm_87` CUDA `13.2` Mode-0-Offload produktiv aktiv | Mode 0 (`3,05 GiB`) Standard; Mode 1 nur Mixed `W4A16`/`W8A16` + CUDA `13.2` Green Contexts + `QK-Restore` + Lizenz-Gate (`ncslv1` vs. `Apache-2.0`) | Folge-PKG bei Mode-1-Aktivierung |

---

## 5. Gehärtete MCP-Server, CI Auto-Sync, MAF `1.26+` & DevTest Labs (`.agents/rules/40-mcp-ci-maf-and-sandboxes.md`)

| Thema | Live-Stand (`b3659fdb`) | Zielzustand | Offenes Umsetzungs-Delta |
| :--- | :--- | :--- | :--- |
| OWASP-2026 MCP-Härtung | `.vscode/mcp.json` & Skills vorhanden; keine erzwungene Version-/Tool-Scope-Matrix | GitHub MCP `v2.4.1` `/readonly` + `X-MCP-Tools` (`3–10`), Azure MCP `v3` `--read-only` + Namespace-Filter, ADO MCP granulare OAuth-Scopes (nie `Ado.Mcp.Tools`), Community-MCPs containerisiert | Folge-PKG: MCP-Config-Audit |
| 5-Haupt-JSON Auto-Sync & CI | `ci.yml` pinnt nur `sonarqube-scan-action` per SHA; kein `lefthook.yml`, kein schleifenfreier Auto-Sync-Workflow | `lefthook` + `check-jsonschema` + Workflow mit `GITHUB_TOKEN` + `[skip ci]` + Actor-Guard + 100 % 40-char Action-SHAs | Folge-PKG: `lefthook.yml` & CI-SHA-Pinning |
| MAF & Sandboxes | `pyproject.toml` pinnt `agent-framework>=1.19.0,<2`; `CosmosCheckpointStore` & DevTest Labs noch `0` Code-Treffer | MAF Python `1.26+` + `CosmosCheckpointStore` + OTel-GenAI-Spans (kein `MemoryContextProvider`); Azure DevTest Labs mit Auto-Shutdown für E2E-Tests | Folge-PKG: MAF-Upgrade & DevTest-Lab-Provisioning |
