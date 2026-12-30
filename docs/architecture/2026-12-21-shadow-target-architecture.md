# SHADOW Zielarchitektur-Delta (`2026-12-21`)

> **Zweck:** Kompakte, eigenständige Delta-Referenz zwischen dem verifizierten Live-Stand (`HEAD 8cb7805c` + `PKG-140`, Branch `feat/movy-01-06-integration`, `v27.3`) und dem modularen Ziel-Regelwerk unter `.agents/rules/00..40`. Bestehende Master-Dokumente (`docs/00-MASTER-ARCHITECTURE-PLAN.md`, `implementation_plan.md`, `shadow1_full_architecture_master_plan.md`) bleiben unberührt.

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
| Monolithen (`> 1.000` LOC) | `kuzu_cache.rs` (`1.463` LOC) in `PKG-139` zerlegt (`mod.rs` `684`, `arrow_ipc.rs` `635`, `tests.rs` `129`); übrige Dateien `> 1.000` LOC folgen iterativ | Strangler-Fig-Zerlegung auf `250–400` LOC/Submodul; Duplikate zurück in `28` geschützte Crates | Teilweise umgesetzt (`kuzu_cache` abgeschlossen) |
| Tokio-/Sonar-Hygiene | `clippy.toml` angelegt; `prover_smt.rs` Async-Test auf `tokio::fs` umgestellt (`PKG-139`) | `0` blockierendes Sync-I/O in `async fn` (`tokio::fs`, `tokio::process::Command`, `spawn_blocking`, dedizierter `rusqlite`-Thread); kein `let _ =` auf `Result` | Laufend für verbleibende Module |
| Schema-SSOT & Test-Runner | `schemars 1.2.3` → `schemas/scheduler_event_reset_ucb.schema.json` (Draft `2020-12`); `ci.yml` nutzt `cargo-nextest` + `cargo test --doc` + `cargo-machete` (`PKG-138/139`) | `schemars 1.0+` SSOT → `schemas/`; `cargo-nextest` + `cargo test --doc` + `cargo-machete` | **Erfüllt** |
| Zero-JSON-IPC | Arrow-IPC-Streams & SQLite-Bus aktiv; `memfd` & `rusqlite` noch `0` Treffer in `rust_controller/Cargo.toml` | Arrow IPC v2 via Write-Temp + atomares POSIX-`rename()` (oder `memfd` gegen `SIGBUS`) + Safe-Rust `rusqlite` WAL (`0` Python-Subprozesse aus Rust) | Folge-PKG: `rusqlite` & `memfd`/atomic-rename absichern |

---

## 3. Python, Multi-Plattform-`uv` & Azure/Cosmos (`.agents/rules/20-python-azure-cosmos-and-uv.md`)

| Thema | Live-Stand (`b3659fdb`) | Zielzustand | Offenes Umsetzungs-Delta |
| :--- | :--- | :--- | :--- |
| Multi-Plattform-`uv` | `pyproject.toml` + `uv.lock` (`269` Pakete, `ladybug>=0.24.0,<1`, `explicit = true` PyTorch-Indizes `pytorch-cpu` + `pytorch-jetson-cu132`) (`PKG-139`) | `pyproject.toml` + `uv.lock` mit `explicit = true` für Windows CPU, Azure `x86_64` CPU & Jetson `aarch64 sm_87` CUDA `13.2` | **Erfüllt** |
| Azure Auth & Cosmos | `src/sui_audit_workflow/azure_auth_factory.py` live (`0` aktives `DefaultAzureCredential()`, harte Timeouts & 4-Container-Routing) (`PKG-134`) | Explizite Singleton-Factory (`ManagedIdentityCredential` VM / `AzureCliCredential(process_timeout=20)` lokal / OIDC CI) + Singleton `CosmosClient` | **Erfüllt** |
| Foundry-Embeddings | `shadow1-resource.cognitiveservices.azure.com` & 1536-d Batching in `sync_swarm_and_architecture_memory.py` bereits aktiv; `.openai.azure.com` nur noch in `_archive_202611/` | Durchgängig `cognitiveservices.azure.com` + vollständiges 100er-Batching (kein `docs[:100]`) | Weitgehend erfüllt; Archiv isoliert lassen |
| Windows-CLI, Shell & Sonar | `SHADOW_IPC_ROOT` (`25` Dateien), `math.isclose` (`10`), `_sanitize_local_dir` (`1`); kein `enable_broker_on_windows=false`, kein `check-jsonschema`, kein `start_new_session` in `scripts/`/`src/` | Non-Interactive-Env + `start_new_session=True`/`os.killpg` + Pydantic v2 + `check-jsonschema` + Sonar `S8701–S8707`/`S5443`/`S1244` + volle Aktivierung von `research/*` & `offline_timeseries_parity.py` | Folge-PKG: Helper-Härtung & CI-Check |

---

## 4. Post-Kùzu-Graphen, Deterministische Priorisierung, Telemetrie & Edge (`.agents/rules/30-graphs-math-telemetry-and-edge.md`)

| Thema | Live-Stand (`b3659fdb`) | Zielzustand | Offenes Umsetzungs-Delta |
| :--- | :--- | :--- | :--- |
| Post-Kùzu Graph-Routing | `LadybugDB 0.24.0` primär in Python & Rust (`shm_arrow_lbug`, `ladybug_cpg_v27.lbug`), `ArcadeDB >= 26.10.1` CVE-Guard, `DuckPGQ` Read-Only (`PKG-136/139`) | `lbug` (`v0.24+`) als L2-Nachfolger, `HelixDB`, `FalkorDB`, `ArcadeDB >= 26.10.1`, `Neo4j Aura`, `DuckPGQ` Read-Only, `BigQuery` Cold-Path | **Erfüllt** (Legacy-`kuzu`-Shim bleibt für `8` Alt-Skripte) |
| Deterministische Math | 5 Leontief-Guards, Fixed-Share Hedge, **Event-Reset UCB** (`crates/scheduler` + `scheduler.py`), `[first_affected, first_fixed)` & E1-Prior-Cap (`PKG-136`) | Zusätzlich `Event-Reset UCB`, 3-Zeiten-Vertrag, `[first_affected, first_fixed)`, E1-Prior-Cap (`0` Pulls / `0.0` Reward) | **Erfüllt** |
| Kusto / OTLP / Grafana | `scripts/monitoring/shadow_otlp_acceptance_exporter.py` + `bicep/telemetry.bicep` (`ShadowAcceptance_CL` + DCE) + `config/grafana_cloud_free_scrape.yaml` (`60 s`) (`PKG-140`) | Direct OTLP (GA) mit getrennten `HeartbeatAge`/`DataAge`/`ApplyLag` (`null` offline); Monitor Pipeline nur Non-Prod; Grafana Cloud Free `60 s` | Code/IaC **erfüllt** (Live-Endpoint optional) |
| Jetson Orin Nano (`7,31 GiB`) | `sm_87` CUDA `13.2` Mode-0-Offload produktiv aktiv | Mode 0 (`3,05 GiB`) Standard; Mode 1 nur Mixed `W4A16`/`W8A16` + CUDA `13.2` Green Contexts + `QK-Restore` + Lizenz-Gate (`ncslv1` vs. `Apache-2.0`) | Folge-PKG bei Mode-1-Aktivierung |

---

## 5. Gehärtete MCP-Server, CI Auto-Sync, MAF `1.26+` & DevTest Labs (`.agents/rules/40-mcp-ci-maf-and-sandboxes.md`)

| Thema | Live-Stand (`b3659fdb`) | Zielzustand | Offenes Umsetzungs-Delta |
| :--- | :--- | :--- | :--- |
| OWASP-2026 MCP-Härtung | `.vscode/mcp.json` & Skills vorhanden; keine erzwungene Version-/Tool-Scope-Matrix | GitHub MCP `v2.4.1` `/readonly` + `X-MCP-Tools` (`3–10`), Azure MCP `v3` `--read-only` + Namespace-Filter, ADO MCP granulare OAuth-Scopes (nie `Ado.Mcp.Tools`), Community-MCPs containerisiert | Folge-PKG: MCP-Config-Audit |
| 5-Haupt-JSON Auto-Sync & CI | `lefthook.yml`, `schemas/ssot_5_main_jsons.schema.json`, `scripts/ci/validate_5_main_jsons.py`, `.github/workflows/ssot-5json-autosync.yml` + 100 % 40-char SHAs (`PKG-138/139`) | `lefthook` + `check-jsonschema` + Workflow mit `GITHUB_TOKEN` + `[skip ci]` + Actor-Guard + 100 % 40-char Action-SHAs | **Erfüllt** |
| MAF & Sandboxes | `src/sui_audit_workflow/maf_cosmos_telemetry.py` (`CosmosCheckpointStorage` + OTel-GenAI-Spans, `0` `MemoryContextProvider`), `bicep/modules/devtest-lab-sandbox.bicep` (Auto-Shutdown + Cap `2`), `scripts/ops/shadow_24h_soak_verifier.py` (`PKG-140`) | MAF Python `1.26+` + `CosmosCheckpointStore` + OTel-GenAI-Spans; Azure DevTest Labs mit Auto-Shutdown; 24h-Soak | Code/Bicep **erfüllt** (DevTest Lab noch nicht live provisioniert; 24h-Soak fortlaufend) |
