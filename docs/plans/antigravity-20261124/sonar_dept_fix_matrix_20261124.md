# SHADOW1 — SonarQube Cloud (`SHADOWBASAR_Shadow1`) & Oberagenten-Fix-Matrix (`Abt. 1–5`)

> [!IMPORTANT]
> **Quelle & Live-Abnahme-Stand (`24.11.2026, 23:53 MEZ`):**
> - **SonarQube Cloud Projekt:** `SHADOWBASAR_Shadow1` (Org `shadowbasar`, Region `eu`, Analysis-ID `ebe6beec-09f8-4f28-b664-f04bed25c05c`, `269.260` NCLOC).
> - **GitLab CI (`antifalse-group/Shadow1`):** Pipeline `#3110906835` (`#8`) auf `ci/graph-parity-24945f0f` -> `success`.
> - **Swarm-Board-Synthese:** `#444` (`@fw-leiter` `PKG-33` `6/6 ok`), `#446` (`@rust-leiter` `PKG-30/39` `103+16+44 ok`), `#447` (`Carbon` Gesamtsynthese).
> - **Ausführungsregel (`AGENTS.md` / `GEMINI.md`):** Strikt sequenziell über die **5 Abteilungs-Oberagenten** nach Abschluss des parallelen Codex-Cloud-Laufs; **kein** ungefiltertes `read_board(limit=50)` beim Aufwachen (`docs/memory/members/<name>.json` + `seqs=[...]` + Plugins!).

## 1. Gesamtübersicht nach Abteilungen (`BLOCKER` / `HIGH` / `MEDIUM`)

| Abteilung | Zuständiger Oberagent | `BLOCKER` | `HIGH` | `MEDIUM` | Primärer Fokus |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **Abt. 1 (Frameworks & Oracles)** | `@fw-leiter` | **1** | **72** | 41 | Tokio-`async` I/O (`movy`, `vm_execution_bridge`, `prover_smt`), `knowdit` CLI-Guard, Linux-`blst`-Build |
| **Abt. 2 (Rust Controller & `28+8` Crates)** | `@rust-leiter` | **0** | **23** | 0 | Tokio-`async` I/O (`main.rs`, `storage_router.rs`, `monitor.rs`) + 2 offene P0-Restpunkte aus `#446` |
| **Abt. 3 (Multi-Graph & Edge-Memory)** | `@graph-leiter` | **4** | **6** | 11 | **`4x BLOCKER` `python:S930`** (`init_jetson_edge.py:222-224` `TypeError`) + Pfad-Guards |
| **Abt. 4 (Supra-DIIM Leontief & Atlas `41` Dateien)** | `@math-leiter` | **0** | **0** | 3 | `0 BLOCKER / 0 HIGH` auf Baseline; `MEDIUM`-Feinhärtung + GitLab Graph-Parity-Abgleich |
| **Abt. 5 (Cloud, IaC, CI, Ops & Secret-Hygiene)** | `@azure-deploy-sync` | **16** | **288** | 102 | API-Key-Rotation/Redaktion (`S6334`), Exporter-XSS (`S5131`), `/tmp`-Härtung (`S5443`), `sonar.exclusions` |
| **Archiv- & Dritt-Testdaten (`sonar.exclusions`)** | `@azure-deploy-sync` | **7** | **76** | 47 | `artifacts/**` & `external_frameworks/deepbookv3/**` aus aktivem Quality Gate ausklammern |

## 2. Abteilung 1 — Frameworks, Oracles, PARALLAX & Prover-Bridge (`@fw-leiter` -> `@fw-pruefer` / `@pkg-movy-v2`)

- **Offen aus Board `#444` (`PKG-33`):** Nativer Linux-Build & Test von `external_frameworks/movy` (`common.rs`/`env.rs`, `blst v0.3.16` mit `gcc`) auf Azure `40.90.237.97` + Read-Only-Gegenprobe der 5 `PKG-33`-Dateien durch `@fw-pruefer`.
- **Haupt-Sonar-Muster:** `rust:S7493` (blockierende `std::fs`-Aufrufe in `async fn` in `movy/src/sui/{fuzz.rs, fuzz_one.rs, prepare.rs, static_analysis.rs}`, `vm_execution_bridge.rs`, `prover_smt.rs`), `rust:S7487` (blockierendes `std::process::Command` in `async fn` in `vm_execution_bridge.rs`, `prover_smt.rs`), `pythonsecurity:S8701` (`external_frameworks/knowdit/import_to_neo4j.py:16` CLI-Argument-Sanitizing) sowie GitHub-Actions SHA-Pinning (`githubactions:S7637`).

### 2.1 Alle `BLOCKER`- & `HIGH`-Befunde (73 Einträge)

| Stufe | Regel | Datei | Zeilen | MQR-Impact | Befund |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `BLOCKER` | `pythonsecurity:S8701` | `external_frameworks/knowdit/import_to_neo4j.py` | `16` | `BLOCKER (SECURITY)` | Command Injection via faulty LLM-supplied CLI arguments in import_to_neo4j.run_command() |
| `HIGH` | `rust:S7493` | `external_frameworks/movy/crates/movy/src/sui/fuzz.rs` | `247, 248, 279, 288, 302, 309, 343, 344, 189, 194, 208, 209` | `HIGH (RELIABILITY)` | Use an asynchronous file API instead of this blocking file operation, or move it to `spawn_blocking`. |
| `HIGH` | `rust:S7493` | `external_frameworks/movy/crates/movy/src/sui/prepare.rs` | `248, 248` | `HIGH (RELIABILITY)` | Use an asynchronous file API instead of this blocking file operation, or move it to `spawn_blocking`. |
| `HIGH` | `rust:S7493` | `rust_controller/src/vm_execution_bridge.rs` | `2296, 3772, 2129, 2132, 2172, 3545, 3546, 3566` | `HIGH (RELIABILITY)` | Use an asynchronous file API instead of this blocking file operation, or move it to `spawn_blocking`. |
| `HIGH` | `rust:S7493` | `external_frameworks/belobog/crates/belobog-fork/src/dump.rs` | `65, 67, 76, 77` | `HIGH (RELIABILITY)` | Use an asynchronous file API instead of this blocking file operation, or move it to `spawn_blocking`. |
| `HIGH` | `rust:S7493` | `external_frameworks/belobog/crates/belobog-fork/src/fork.rs` | `113` | `HIGH (RELIABILITY)` | Use an asynchronous file API instead of this blocking file operation, or move it to `spawn_blocking`. |
| `HIGH` | `pythonsecurity:S8707` | `external_frameworks/knowdit/import_to_neo4j.py` | `248, 261` | `HIGH (SECURITY)` | Path Traversal via faulty LLM-supplied CLI arguments in import_to_neo4j.main() |
| `HIGH` | `githubactions:S7637` | `external_frameworks/movy/.github/workflows/docker.yaml` | `19, 23, 30, 37, 44` | `HIGH (SECURITY)` | Use full commit SHA hash for this dependency. |
| `HIGH` | `githubactions:S7637` | `external_frameworks/movy/.github/workflows/release.yaml` | `99, 106, 186` | `HIGH (SECURITY)` | Use full commit SHA hash for this dependency. |
| `HIGH` | `githubactions:S7637` | `external_frameworks/movy/.github/workflows/test.yaml` | `38` | `HIGH (SECURITY)` | Use full commit SHA hash for this dependency. |
| `HIGH` | `rust:S7493` | `external_frameworks/movy/crates/movy/src/sui/fuzz_one.rs` | `87` | `HIGH (RELIABILITY)` | Use an asynchronous file API instead of this blocking file operation, or move it to `spawn_blocking`. |
| `HIGH` | `rust:S7493` | `external_frameworks/movy/crates/movy/src/sui/static_analysis.rs` | `92, 94` | `HIGH (RELIABILITY)` | Use an asynchronous file API instead of this blocking file operation, or move it to `spawn_blocking`. |
| `HIGH` | `rust:S7487` | `rust_controller/src/vm_execution_bridge.rs` | `2570, 1349, 2443, 2504, 3458` | `HIGH (RELIABILITY)` | Use an asynchronous process API instead of this blocking `std::process::Command` call, or move it to `spawn_blocking`. |
| `HIGH` | `rust:S7487` | `rust_controller/src/prover_smt.rs` | `296, 299` | `HIGH (RELIABILITY)` | Use an asynchronous process API instead of this blocking `std::process::Command` call, or move it to `spawn_blocking`. |
| `HIGH` | `rust:S7493` | `rust_controller/src/prover_smt.rs` | `607, 621, 626` | `HIGH (RELIABILITY)` | Use an asynchronous file API instead of this blocking file operation, or move it to `spawn_blocking`. |
| `HIGH` | `githubactions:S7637` | `external_frameworks/sui-prover/.github/workflows/claude-code-review.yml` | `36` | `HIGH (SECURITY)` | Use full commit SHA hash for this dependency. |
| `HIGH` | `githubactions:S7637` | `external_frameworks/sui-prover/.github/workflows/claude.yml` | `35` | `HIGH (SECURITY)` | Use full commit SHA hash for this dependency. |
| `HIGH` | `githubactions:S7637` | `external_frameworks/sui-prover/.github/workflows/code-quality-check.yml` | `11, 15` | `HIGH (SECURITY)` | Use full commit SHA hash for this dependency. |
| `HIGH` | `githubactions:S7637` | `external_frameworks/sui-prover/.github/workflows/sui-prover.yml` | `33, 35, 131, 133, 175, 177, 339` | `HIGH (SECURITY)` | Use full commit SHA hash for this dependency. |
| `HIGH` | `docker:S8482` | `external_frameworks/sui-prover/crates/lambda-boogie-handler/Dockerfile` | `29, 32` | `HIGH (SECURITY)` | Avoid executing downloaded artifacts directly without verification. |
| `HIGH` | `docker:S8482` | `external_frameworks/sui-prover/crates/lambda-boogie-handler/Dockerfile.aws` | `25` | `HIGH (SECURITY)` | Avoid executing downloaded artifacts directly without verification. |
| `HIGH` | `docker:S8482` | `external_frameworks/sui-prover/crates/lambda-boogie-handler/Dockerfile.boogie-runner` | `25` | `HIGH (SECURITY)` | Avoid executing downloaded artifacts directly without verification. |
| `HIGH` | `rust:S7493` | `external_frameworks/sui-prover/crates/move-prover-boogie-backend/src/boogie_backend/boogie_wrapper.rs` | `387` | `HIGH (RELIABILITY)` | Use an asynchronous file API instead of this blocking file operation, or move it to `spawn_blocking`. |
| `HIGH` | `rust:S7493` | `external_frameworks/sui-prover/crates/move-prover-boogie-backend/src/generator.rs` | `141, 174, 810` | `HIGH (RELIABILITY)` | Use an asynchronous file API instead of this blocking file operation, or move it to `spawn_blocking`. |
| `HIGH` | `rust:S7493` | `external_frameworks/sui-prover/crates/sui-prover/src/llm_explain.rs` | `49, 55` | `HIGH (RELIABILITY)` | Use an asynchronous file API instead of this blocking file operation, or move it to `spawn_blocking`. |

### 2.2 Wichtigste `MEDIUM`-Cluster (41 gesamt, Top-Dateien)

| Regel | Datei | Anzahl | Beispiel-Zeile & Hinweis |
| :--- | :--- | :---: | :--- |
| `typescript:S9383` | `external_frameworks/sui-lending-protocol/testnet-data-setup/open-obligation.ts` | 5 | Zeile `12`: Promises must be awaited, end with a call to .catch, end with a call to .then with a rejection handler or be exp... |
| `docker:S6506` | `external_frameworks/sui-prover/crates/lambda-boogie-handler/Dockerfile` | 4 | Zeile `32`: Not enforcing HTTPS here might allow for redirections to insecure websites. Make sure it is safe here. |
| `shell:S6506` | `external_frameworks/sui-prover/scripts/prover_setup.sh` | 4 | Zeile `83`: Not enforcing HTTPS here might allow for redirections to insecure websites. Make sure it is safe here. |
| `docker:S6506` | `external_frameworks/sui-prover/crates/lambda-boogie-handler/Dockerfile.aws` | 3 | Zeile `28`: Not enforcing HTTPS here might allow for redirections to insecure websites. Make sure it is safe here. |
| `docker:S6506` | `external_frameworks/sui-prover/crates/lambda-boogie-handler/Dockerfile.boogie-runner` | 2 | Zeile `25`: Not enforcing HTTPS here might allow for redirections to insecure websites. Make sure it is safe here. |
| `docker:S8549` | `external_frameworks/belobog/Dockerfile` | 1 | Zeile `10`: Using dependencies without locking resolved versions is security-sensitive. |
| `docker:S8549` | `external_frameworks/movy/Dockerfile` | 1 | Zeile `16`: Using dependencies without locking resolved versions is security-sensitive. |
| `rust:S7453` | `external_frameworks/movy/crates/movy-sui/src/cheats/backend.rs` | 1 | Zeile `74`: Do not return a mutable reference derived from an immutable input. |
| `typescript:S3699` | `external_frameworks/sui-lending-protocol/contracts/sui_x_oracle/oracle-price.ts` | 1 | Zeile `64`: Remove this use of the output from "getSwitchboardOnDemandAggregator"; "getSwitchboardOnDemandAggregator" doesn'... |
| `typescript:S9383` | `external_frameworks/sui-lending-protocol/contracts/sui_x_oracle/price-test.ts` | 1 | Zeile `19`: Promises must be awaited, end with a call to .catch, end with a call to .then with a rejection handler or be exp... |
| `typescript:S9383` | `external_frameworks/sui-lending-protocol/mainnet-data-setup/add-borrow-referral-witness.ts` | 1 | Zeile `14`: Promises must be awaited, end with a call to .catch, end with a call to .then with a rejection handler or be exp... |
| `typescript:S9383` | `external_frameworks/sui-lending-protocol/mainnet-data-setup/add-circuit-breaker-whitelist.ts` | 1 | Zeile `22`: Promises must be awaited, end with a call to .catch, end with a call to .then with a rejection handler or be exp... |
| `typescript:S9383` | `external_frameworks/sui-lending-protocol/mainnet-data-setup/add-decimal-from-currency.ts` | 1 | Zeile `36`: Promises must be awaited, end with a call to .catch, end with a call to .then with a rejection handler or be exp... |
| `typescript:S9383` | `external_frameworks/sui-lending-protocol/mainnet-data-setup/add-lock-key.ts` | 1 | Zeile `12`: Promises must be awaited, end with a call to .catch, end with a call to .then with a rejection handler or be exp... |
| `typescript:S9383` | `external_frameworks/sui-lending-protocol/mainnet-data-setup/add-new-pool.ts` | 1 | Zeile `59`: Promises must be awaited, end with a call to .catch, end with a call to .then with a rejection handler or be exp... |

## 3. Abteilung 2 — Rust Controller (`48,6k LOC`) & `28+8` Gebundene Crates (`@rust-leiter` -> `@rust-pruefer` / `@pkg-rust-v2` / `@wiring-v2`)

- **Offen aus Board `#446` (`PKG-30`/`PKG-39`):** (a) Tautologie `if res.verification_passed || !res.verification_passed` in `rust_controller/src/main.rs` (`record_smt_witness` -> `non_vacuous_state`) bereinigen; (b) Alt-Aufrufer in `rust_controller/tests/v14_zero_mock_and_ucb_regressions.rs` auf das 6. Argument (`catalog_prior`) von `select_arm_contextual_scored_with_mask` ziehen; (c) Read-Only-Prüferabnahme & Azure-Linux-Build.
- **Haupt-Sonar-Muster:** `rust:S7493` (blockierendes `std::fs` in Tokio-`async`-Pfaden von `main.rs` und `storage_router.rs` -> `tokio::fs` / `tokio::task::spawn_blocking`) sowie `rust:S7487` (blockierendes `std::process::Command` in `storage_router.rs`, `monitor.rs` und Integrationstests -> `tokio::process::Command` / `spawn_blocking`). Schutzgesetz `F-27`/`F-28` (`bound_local_crates_count() == 28` + `pub mod monitor;`) bleibt strikt gewahrt.

### 3.1 Alle `BLOCKER`- & `HIGH`-Befunde (23 Einträge)

| Stufe | Regel | Datei | Zeilen | MQR-Impact | Befund |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `HIGH` | `rust:S7487` | `rust_controller/tests/c06_cognitive_loop.rs` | `592` | `HIGH (RELIABILITY)` | Use an asynchronous process API instead of this blocking `std::process::Command` call, or move it to `spawn_blocking`. |
| `HIGH` | `rust:S7493` | `rust_controller/src/main.rs` | `1583, 2026, 2030, 2035, 2370, 2397, 3325, 1615, 2047, 2051, 2056` | `HIGH (RELIABILITY)` | Use an asynchronous file API instead of this blocking file operation, or move it to `spawn_blocking`. |
| `HIGH` | `rust:S7487` | `rust_controller/src/storage_router.rs` | `878, 1197, 1477` | `HIGH (RELIABILITY)` | Use an asynchronous process API instead of this blocking `std::process::Command` call, or move it to `spawn_blocking`. |
| `HIGH` | `rust:S7493` | `rust_controller/src/storage_router.rs` | `1392, 1398, 1226, 1389, 1520, 1540` | `HIGH (RELIABILITY)` | Use an asynchronous file API instead of this blocking file operation, or move it to `spawn_blocking`. |
| `HIGH` | `rust:S7487` | `rust_controller/src/monitor.rs` | `131` | `HIGH (RELIABILITY)` | Use an asynchronous process API instead of this blocking `std::process::Command` call, or move it to `spawn_blocking`. |
| `HIGH` | `rust:S7493` | `rust_controller/src/cloud_sync.rs` | `135` | `HIGH (RELIABILITY)` | Use an asynchronous file API instead of this blocking file operation, or move it to `spawn_blocking`. |

## 4. Abteilung 3 — Multi-Graph (`Kùzu/ArcadeDB/HelixDB/LadybugDB/Neo4j`) & Edge-Memory (`@graph-leiter` -> `@graph-pruefer` / `@pkg-memory-v2`)

- **P0 Laufzeit-Blocker (`4x BLOCKER python:S930`):** In `edge_memory/init_jetson_edge.py:222–224` werden die Keyword-Argumente `tvl_tier`, `package_id`, `state_object` und `max_staleness_ms` an eine Funktion übergeben, deren Signatur diese Parameter nicht akzeptiert (`TypeError` zur Laufzeit) -> Signatur und Aufrufer abgleichen + Regressionstest ergänzen.
- **Pfad-Validierung (`pythonsecurity:S8707`):** Kanonische Root-Prüfung (`Path.resolve().is_relative_to(...)`) in `edge_memory/jetson_shadow_daemon.py` und `edge_memory/sync_unified_multi_graph.py`.

### 4.1 Alle `BLOCKER`- & `HIGH`-Befunde (10 Einträge)

| Stufe | Regel | Datei | Zeilen | MQR-Impact | Befund |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `BLOCKER` | `python:S930` | `edge_memory/init_jetson_edge.py` | `222` | `BLOCKER (RELIABILITY)` | Remove this unexpected named argument 'tvl_tier'. |
| `BLOCKER` | `python:S930` | `edge_memory/init_jetson_edge.py` | `224` | `BLOCKER (RELIABILITY)` | Remove this unexpected named argument 'package_id'. |
| `BLOCKER` | `python:S930` | `edge_memory/init_jetson_edge.py` | `224` | `BLOCKER (RELIABILITY)` | Remove this unexpected named argument 'state_object'. |
| `BLOCKER` | `python:S930` | `edge_memory/init_jetson_edge.py` | `224` | `BLOCKER (RELIABILITY)` | Remove this unexpected named argument 'max_staleness_ms'. |
| `HIGH` | `pythonsecurity:S8707` | `edge_memory/jetson_shadow_daemon.py` | `63` | `HIGH (SECURITY)` | Path Traversal via faulty LLM-supplied CLI arguments in jetson_shadow_daemon._resolve_gcp_targets() |
| `HIGH` | `pythonsecurity:S8707` | `edge_memory/sync_unified_multi_graph.py` | `118` | `HIGH (SECURITY)` | Path Traversal via faulty LLM-supplied CLI arguments in sync_unified_multi_graph.load_canonical_75_patterns() |
| `HIGH` | `pythonsecurity:S8707` | `edge_memory/jetson_shadow_daemon.py` | `293` | `HIGH (SECURITY)` | Path Traversal via faulty LLM-supplied CLI arguments in jetson_shadow_daemon.main() |
| `HIGH` | `pythonsecurity:S8707` | `edge_memory/sync_unified_multi_graph.py` | `673, 864` | `HIGH (SECURITY)` | Path Traversal via faulty LLM-supplied CLI arguments in sync_unified_multi_graph.sync_all_stores() |
| `HIGH` | `pythonsecurity:S8707` | `src/sui_audit_workflow/cli.py` | `127` | `HIGH (SECURITY)` | Path Traversal via faulty LLM-supplied CLI arguments in cli._validate_artifact() |

### 4.2 Wichtigste `MEDIUM`-Cluster (11 gesamt, Top-Dateien)

| Regel | Datei | Anzahl | Beispiel-Zeile & Hinweis |
| :--- | :--- | :---: | :--- |
| `python:S8786` | `src/sui_audit_workflow/real_framework_runner.py` | 4 | Zeile `234`: Simplify this regular expression to reduce its runtime, as it has super-linear performance due to backtracking. |
| `python:S8786` | `src/sui_audit_workflow/memory_graph.py` | 3 | Zeile `516`: Simplify this regular expression to reduce its runtime, as it has super-linear performance due to backtracking. |
| `python:S2068` | `edge_memory/kuzu_cpg_engine.py` | 1 | Zeile `2038`: "password" detected here, review this potentially hard-coded credential. |
| `python:S2068` | `edge_memory/sync_unified_multi_graph.py` | 1 | Zeile `671`: "password" detected here, review this potentially hard-coded credential. |
| `pythonsecurity:S8706` | `edge_memory/sync_unified_multi_graph.py` | 1 | Zeile `927`: Connection String Injection via faulty LLM-supplied CLI arguments in sync_unified_multi_graph.sync_all_stores() |
| `pythonsecurity:S6549` | `src/sui_audit_workflow/real_framework_runner.py` | 1 | Zeile `302`: Filesystem Oracle via file content in RealFrameworkRunner.parse_package_directory() |

## 5. Abteilung 4 — Proaktives Supra-DIIM Leontief & Quality Atlas (`41` Dateien, `@math-leiter` -> `@math-pruefer` / `@mathgraph-v2`)

- **Status in SonarQube (`main`-Baseline):** `0 BLOCKER` und `0 HIGH`-Issues in den `41` produktiven Quality-Atlas- und Leontief-Modulen; unten stehen die `MEDIUM`-Qualitätshinweise zur gezielten Härtung neben dem GitLab-Parity-Branch `ci/graph-parity-24945f0f` (`Pipeline #3110906835 success`).
- **Architektur-Invariante:** `multi_protocol_aggregator.rs` (`2.491` LOC) und `search_space_4d.rs` (`1.924` LOC) arbeiten komplementär zusammen (niemals ersetzen oder kürzen).

### 5.1 `BLOCKER`- & `HIGH`-Befunde

- **Keine (`0 BLOCKER`, `0 HIGH`)** im produktiven Dateibereich dieser Abteilung.

### 5.2 Wichtigste `MEDIUM`-Cluster (3 gesamt, Top-Dateien)

| Regel | Datei | Anzahl | Beispiel-Zeile & Hinweis |
| :--- | :--- | :---: | :--- |
| `python:S1244` | `src/sui_audit_workflow/triplet_matrix_and_control.py` | 3 | Zeile `718`: Do not perform equality checks with floating point values. |

## 6. Abteilung 5 — Dual-Cloud, CI/GitLab/GitHub, Secret-Hygiene & Ops-Skripte (`@azure-deploy-sync` -> `@cloud-planer` / `@docsindex-v2`)

- **P0 Secret- & Security-Blocker:** (a) Google-API-Key-Fund `secrets:S6334` in `data/cloud_results_backup/bigquery/shadow_asi_arch__master_architecture_plan_store.json:78` prüfen/rotieren und aus Backup-JSON tilgen; (b) Reflected-XSS-Sink `pythonsecurity:S5131` in `scripts/monitoring/shadow_prometheus_exporter.py:871` escapen (`html.escape` / strikter `Content-Type: text/plain`); (c) Path-Traversal-Guards (`pythonsecurity:S2083` / `S8707`) und sichere Temp-Verzeichnisse (`tempfile.mkdtemp` / `SHADOW_IPC_ROOT` statt hartem `/tmp`, `python:S5443`) in `src/sui_audit_workflow/gcp_cloud_bridge.py` & `scripts/**`; (d) IaC-Härtung in `bicep/modules/foundry-model-router.bicep:25` (`S6329`) und `terraform/main.tf:75,82` (`S6302`).
- **SonarQube Scope-Schärfung (`sonar-project.properties`):** Ausschluss von Archiv-/Dritt-Testdaten (`sonar.exclusions=artifacts/**,external_frameworks/deepbookv3/**,data/cloud_results_backup/**`), damit das SonarQube-Quality-Gate zu 100 % den produktiven SHADOW-Code bewertet.

### 6.1 Alle `BLOCKER`- & `HIGH`-Befunde (304 Einträge)

| Stufe | Regel | Datei | Zeilen | MQR-Impact | Befund |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `BLOCKER` | `pythonsecurity:S2083` | `scripts/cloud_migration/compute_cutover_20261114.py` | `44` | `BLOCKER (SECURITY)` | Path Traversal via file content in compute_cutover_20261114.save() |
| `BLOCKER` | `pythonsecurity:S5131` | `scripts/monitoring/shadow_prometheus_exporter.py` | `871` | `BLOCKER (SECURITY)` | Reflected XSS via file content in MetricsHandler.do_GET() |
| `BLOCKER` | `pythonsecurity:S2083` | `scripts/cloud_migration/compute_cutover_20261113.py` | `44` | `BLOCKER (SECURITY)` | Path Traversal via file content in compute_cutover_20261113.save() |
| `BLOCKER` | `pythonsecurity:S2083` | `scripts/cloud_migration/spanner_restore_511912.py` | `27` | `BLOCKER (SECURITY)` | Path Traversal via file content in spanner_restore_511912.dump() |
| `BLOCKER` | `pythonsecurity:S2083` | `scripts/cloud_migration/spanner_reverse_20261113.py` | `26` | `BLOCKER (SECURITY)` | Path Traversal via file content in spanner_reverse_20261113.dump() |
| `BLOCKER` | `python:S3516` | `scripts/ci_progress_report.py` | `12` | `BLOCKER (MAINTAINABILITY)` | Refactor this method to not always return the same value. |
| `BLOCKER` | `secrets:S6334` | `data/cloud_results_backup/bigquery/shadow_asi_arch__master_architecture_plan_store.json` | `78` | `BLOCKER (SECURITY)` | Make sure this Google API Key is either secured or revoked, changed, and removed from the code. |
| `BLOCKER` | `pythonsecurity:S2083` | `cloud_platform/adk_rust_coding_swarm.py` | `711` | `BLOCKER (SECURITY)` | Path Traversal via file content in ADKRustCodingSwarm.run_codex_cli_model_router_synthesis() |
| `BLOCKER` | `azureresourcemanager:S6329` | `bicep/modules/foundry-model-router.bicep` | `25` | `BLOCKER (SECURITY)` | Make sure allowing public network access is safe here. |
| `BLOCKER` | `python:S8392` | `cloud_platform/adk_swarm_app/main.py` | `637` | `BLOCKER (SECURITY)` | Avoid binding the application to all network interfaces. |
| `BLOCKER` | `pythonsecurity:S2083` | `cloud_platform/append_section_18.py` | `84` | `BLOCKER (SECURITY)` | Path Traversal via file content |
| `BLOCKER` | `pythonsecurity:S2083` | `cloud_platform/append_section_19.py` | `63` | `BLOCKER (SECURITY)` | Path Traversal via file content |
| `BLOCKER` | `pythonsecurity:S2083` | `cloud_platform/append_section_20.py` | `51` | `BLOCKER (SECURITY)` | Path Traversal via file content |
| `BLOCKER` | `pythonsecurity:S2083` | `cloud_platform/deploy_to_shadow_9cd16.py` | `12` | `BLOCKER (SECURITY)` | Path Traversal via file content |
| `BLOCKER` | `terraform:S6302` | `terraform/main.tf` | `75, 82` | `BLOCKER (SECURITY)` | Make sure it is safe to grant that member full access. |
| `HIGH` | `python:S5443` | `scripts/movy_dual_solver_sync_orchestrator.py` | `1690, 1692, 162, 162, 162, 296, 297, 60, 60` | `HIGH (SECURITY)` | Make sure publicly writable directories are used safely here. |
| `HIGH` | `pythonsecurity:S8707` | `scripts/cvlm_honest_wrapper.py` | `56` | `HIGH (SECURITY)` | Path Traversal via faulty LLM-supplied CLI arguments in cvlm_honest_wrapper._atomic_write_json() |
| `HIGH` | `python:S5443` | `scripts/knowdit_rex_ityfuzz_graph_engine.py` | `43, 43, 44, 44, 519` | `HIGH (SECURITY)` | Make sure publicly writable directories are used safely here. |
| `HIGH` | `python:S5443` | `scripts/monitoring/shadow_prometheus_exporter.py` | `36, 36, 38, 38` | `HIGH (SECURITY)` | Make sure publicly writable directories are used safely here. |
| `HIGH` | `python:S5443` | `scripts/real_dual_solver_smt_racer.py` | `27, 27` | `HIGH (SECURITY)` | Make sure publicly writable directories are used safely here. |
| `HIGH` | `pythonsecurity:S8705` | `scripts/release/build_release_manifest.py` | `54` | `HIGH (SECURITY)` | Command Argument Injection via faulty LLM-supplied CLI arguments in build_release_manifest.git() |
| `HIGH` | `pythonsecurity:S8707` | `scripts/release/build_release_manifest.py` | `184, 185` | `HIGH (SECURITY)` | Path Traversal via faulty LLM-supplied CLI arguments in build_release_manifest.main() |
| `HIGH` | `python:S5443` | `scripts/ops/shadow_ops_auto_error_watchdog.py` | `16` | `HIGH (SECURITY)` | Make sure publicly writable directories are used safely here. |
| `HIGH` | `pythonsecurity:S8707` | `scripts/knowdit_rex_ityfuzz_graph_engine.py` | `85` | `HIGH (SECURITY)` | Path Traversal via faulty LLM-supplied CLI arguments in knowdit_rex_ityfuzz_graph_engine._atomic_write_json() |
| `HIGH` | `python:S5443` | `src/sui_audit_workflow/gcp_cloud_bridge.py` | `69` | `HIGH (SECURITY)` | Make sure publicly writable directories are used safely here. |
| `HIGH` | `pythonsecurity:S8707` | `cloud_platform/adk_rust_coding_swarm.py` | `1223` | `HIGH (SECURITY)` | Path Traversal via faulty LLM-supplied CLI arguments in ADKRustCodingSwarm.execute_self_test() |
| `HIGH` | `python:S6903` | `scripts/generate_final_dedup_report.py` | `454` | `HIGH (RELIABILITY)` | Don't use `datetime.datetime.utcnow` to create this datetime object. |
| `HIGH` | `python:S5443` | `scripts/inject_kuzu_neo4j_smt_seeds_into_movy_corpus.py` | `48, 48` | `HIGH (SECURITY)` | Make sure publicly writable directories are used safely here. |
| `HIGH` | `shell:S7688` | `scripts/monitoring/install_and_configure_cloud_ops_agent.sh` | `32, 38` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `python:S5443` | `scripts/monitoring/shadow_closed_loop_and_telemetry_engine.py` | `24, 237, 237, 892` | `HIGH (SECURITY)` | Make sure publicly writable directories are used safely here. |
| `HIGH` | `python:S5443` | `scripts/phase11_remote_batch_executor.py` | `316, 316` | `HIGH (SECURITY)` | Make sure publicly writable directories are used safely here. |
| `HIGH` | `shell:S7688` | `scripts/phase6_test_runner.sh` | `16, 24, 68, 92, 98` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `python:S5443` | `scripts/shadow_movy_l0_l9_engine.py` | `41` | `HIGH (SECURITY)` | Make sure publicly writable directories are used safely here. |
| `HIGH` | `python:S5443` | `scripts/sui_rpc_shim.py` | `19` | `HIGH (SECURITY)` | Make sure publicly writable directories are used safely here. |
| `HIGH` | `pythonsecurity:S8707` | `scripts/monitoring/import_native_movy_graph.py` | `59` | `HIGH (SECURITY)` | Path Traversal via faulty LLM-supplied CLI arguments |
| `HIGH` | `pythonsecurity:S8707` | `scripts/monitoring/inspect_sqlite_graph.py` | `27` | `HIGH (SECURITY)` | Path Traversal via faulty LLM-supplied CLI arguments |
| `HIGH` | `pythonsecurity:S8707` | `scripts/monitoring/patch_legacy_exporter.py` | `7, 32` | `HIGH (SECURITY)` | Path Traversal via command-line argument |
| `HIGH` | `pythonsecurity:S8707` | `scripts/monitoring/summarize_recovery_campaigns.py` | `54, 56` | `HIGH (SECURITY)` | Path Traversal via faulty LLM-supplied CLI arguments |
| `HIGH` | `pythonsecurity:S8707` | `scripts/monitoring/check_framework_metrics.py` | `71` | `HIGH (SECURITY)` | Path Traversal via faulty LLM-supplied CLI arguments in check_framework_metrics.main() |
| `HIGH` | `githubactions:S7637` | `.github/workflows/ci.yml` | `128, 92, 112` | `HIGH (SECURITY)` | Use full commit SHA hash for this dependency. |
| `HIGH` | `python:S4790` | `scripts/cloud_migration/gcs_archive_metadata_511912_20261113.py` | `32` | `HIGH (SECURITY)` | Make sure that hashing data is safe here. |
| `HIGH` | `python:S4790` | `scripts/cloud_migration/gcs_preserve_softdeleted_511912_20261113.py` | `46` | `HIGH (SECURITY)` | Make sure that hashing data is safe here. |
| `HIGH` | `python:S4790` | `scripts/cloud_migration/gcs_stage_missing_20261113.py` | `41` | `HIGH (SECURITY)` | Make sure that hashing data is safe here. |
| `HIGH` | `pythonsecurity:S8707` | `scripts/cloud_migration/spanner_reverse_20261113.py` | `26` | `HIGH (SECURITY)` | Path Traversal via faulty LLM-supplied CLI arguments in spanner_reverse_20261113.dump() |
| `HIGH` | `pythonsecurity:S8707` | `scripts/foundry_chat.py` | `21, 22` | `HIGH (SECURITY)` | Path Traversal via command-line argument in foundry_chat.main() |
| `HIGH` | `python:S4790` | `scripts/index_plan_to_search.py` | `110` | `HIGH (SECURITY)` | Make sure that hashing data is safe here. |
| `HIGH` | `shell:S7688` | `scripts/install_frameworks.sh` | `36, 53, 24` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `python:S4790` | `scripts/ingest_plan_to_cosmos.py` | `68` | `HIGH (SECURITY)` | Make sure that hashing data is safe here. |
| `HIGH` | `python:S5443` | `scripts/export_all_cloud_and_local_results.py` | `145, 146, 147, 148` | `HIGH (SECURITY)` | Make sure publicly writable directories are used safely here. |
| `HIGH` | `python:S5443` | `scripts/export_all_cloud_and_local_results_v2.py` | `211, 212, 213, 214` | `HIGH (SECURITY)` | Make sure publicly writable directories are used safely here. |
| `HIGH` | `python:S5443` | `scripts/multi_framework_prover_orchestrator.py` | `374, 374` | `HIGH (SECURITY)` | Make sure publicly writable directories are used safely here. |
| `HIGH` | `python:S5443` | `scripts/sync_controller_to_vms.py` | `41` | `HIGH (SECURITY)` | Make sure publicly writable directories are used safely here. |
| `HIGH` | `shell:S7688` | `scripts/transfer_vm1_to_vm2.sh` | `13, 13` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `pythonsecurity:S8707` | `scripts/foundry_subagent_router.py` | `135` | `HIGH (SECURITY)` | Path Traversal via faulty LLM-supplied CLI arguments in foundry_subagent_router.audit_rust_controller_modules() |
| `HIGH` | `pythonsecurity:S8707` | `scripts/foundry_subagent_router.py` | `156` | `HIGH (SECURITY)` | Path Traversal via faulty LLM-supplied CLI arguments in foundry_subagent_router.main() |
| `HIGH` | `pythonsecurity:S8707` | `scripts/remote_pc_worker.py` | `70` | `HIGH (SECURITY)` | Path Traversal via command-line argument |
| `HIGH` | `docker:S6470` | `cloud_platform/Dockerfile.heavy_sui_worker` | `34` | `HIGH (SECURITY)` | Copying recursively might inadvertently add sensitive data to the container. Make sure it is safe here. |
| `HIGH` | `docker:S6470` | `cloud_platform/adk_swarm_app/Dockerfile` | `13` | `HIGH (SECURITY)` | Copying recursively might inadvertently add sensitive data to the container. Make sure it is safe here. |
| `HIGH` | `python:S5527` | `cloud_platform/probe_sui_endpoints.py` | `5` | `HIGH (SECURITY)` | Enable server hostname verification on this SSL/TLS connection. |
| `HIGH` | `python:S4830` | `cloud_platform/probe_sui_endpoints.py` | `7` | `HIGH (SECURITY)` | Enable server certificate validation on this SSL/TLS connection. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/azure-app-onboard/scaffold/scripts/scaffold-conformance.sh` | `19, 20, 45, 55, 57, 65, 102, 102, 110, 113, 124, 124, 127, 127, 129, 139, 139, 145, 149, 154, 173, 173, 179, 185, 189, 193, 193, 201, 210, 210, 212, 216, 219, 225` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/azure-deploy/references/recipes/azd/scripts/apply-migrations.sh` | `33` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/azure-deploy/references/recipes/azd/scripts/grant-and-migrate.sh` | `32, 45` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/azure-diagnostics/scripts/aks-baseline.sh` | `38, 44, 55, 56, 59, 79, 114, 127, 145` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/azure-diagnostics/scripts/appservice-diagnostics.sh` | `28, 37, 47, 47, 48, 48, 49, 49, 51, 51, 57` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/azure-diagnostics/scripts/containerapp-diagnostics.sh` | `28, 37, 47, 47, 48, 48, 49, 49, 51, 51, 57` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/azure-diagnostics/scripts/pod-evidence.sh` | `47, 118, 124, 133, 139, 142, 150, 157, 162` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/azure-diagnostics/scripts/test-messaging-connectivity.sh` | `29, 44, 56, 77, 80, 83, 92, 114, 148, 148, 148, 155, 157, 162, 181, 186` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/azure-prepare/references/services/sql-database/scripts/grant-sql-access.sh` | `28, 41, 72` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/azure-quotas/scripts/check-quota.sh` | `28, 36` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/azure-validate/references/recipes/azd/scripts/set-aspire-aca-env.sh` | `25, 41, 59, 73, 79` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/azure-validate/references/recipes/scripts/validate-deployment.sh` | `41, 51, 69, 69, 73, 73, 77, 77, 84, 87, 93, 136, 151, 166, 179` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/azure-validate/references/recipes/terraform/scripts/validate-terraform.sh` | `64, 82, 89, 121, 123, 136, 164, 168, 172` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/azure-validate/references/scripts/scan-aspire-functions-secrets.sh` | `28, 46, 69, 87` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/azure-validate/references/scripts/workflow.sh` | `29, 35, 48, 53, 61, 64, 70` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/microsoft-foundry/foundry-agent/create/scripts/check-copilot-app-entry.sh` | `31, 34, 43, 50, 64, 77, 77, 90, 102, 102, 110, 122` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/microsoft-foundry/foundry-agent/create/scripts/resolve-project-id.sh` | `22, 48, 51, 56, 61, 66, 71, 76, 90, 91, 91, 133, 136, 140, 141, 144, 165, 168, 219, 230` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/microsoft-foundry/foundry-agent/create/scripts/verify-environment.sh` | `25, 45, 45, 73, 81, 93, 98, 98, 106, 115, 121, 133, 141, 159` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/microsoft-foundry/foundry-agent/toolbox/scripts/get-catalog-inputs.sh` | `65, 76, 92` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/microsoft-foundry/models/deploy-model/capacity/scripts/discover_and_rank.sh` | `48` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/microsoft-foundry/models/deploy-model/capacity/scripts/query_capacity.sh` | `23, 33, 47, 66, 68` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/microsoft-foundry/models/deploy-model/scripts/generate_deployment_url.sh` | `67, 67, 67, 68, 68` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/python-appservice-deploy/scripts/generate-app-name.sh` | `31, 45` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |
| `HIGH` | `shell:S7688` | `.agents/skills_disabled/python-appservice-deploy/scripts/retry-az-create.sh` | `51` | `HIGH (RELIABILITY)` | Use '[[' instead of '[' for conditional tests. The '[[' construct is safer and more feature-rich. |

### 6.2 Wichtigste `MEDIUM`-Cluster (102 gesamt, Top-Dateien)

| Regel | Datei | Anzahl | Beispiel-Zeile & Hinweis |
| :--- | :--- | :---: | :--- |
| `python:S8519` | `cloud_platform/verify_e2e_dataflow.py` | 19 | Zeile `37`: Replace "list(...)[0]" with "next(iter(...))" to avoid materializing the entire iterable. |
| `shell:S6506` | `scripts/vm_install_frameworks.sh` | 4 | Zeile `12`: Not enforcing HTTPS here might allow for redirections to insecure websites. Make sure it is safe here. |
| `azureresourcemanager:S6378` | `bicep/foundry-memory.bicep` | 4 | Zeile `31`: Omitting the "identity" block disables Azure Managed Identities. Make sure it is safe here. |
| `python:S8786` | `scripts/multi_framework_prover_orchestrator.py` | 4 | Zeile `208`: Simplify this regular expression to reduce its runtime, as it has super-linear performance due to backtracking. |
| `python:S8786` | `scripts/shadow_movy_l0_l9_engine.py` | 3 | Zeile `158`: Simplify this regular expression to reduce its runtime, as it has super-linear performance due to backtracking. |
| `python:S8786` | `scripts/cvlm_honest_wrapper.py` | 3 | Zeile `36`: Simplify this regular expression to reduce its runtime, as it has super-linear performance due to backtracking. |
| `python:S8786` | `scripts/knowdit_rex_ityfuzz_graph_engine.py` | 3 | Zeile `53`: Simplify this regular expression to reduce its runtime, as it has super-linear performance due to backtracking. |
| `azureresourcemanager:S6378` | `bicep/modules/vm-verification-cluster.bicep` | 3 | Zeile `70`: Omitting the "identity" block disables Azure Managed Identities. Make sure it is safe here. |
| `azureresourcemanager:S6388` | `bicep/modules/vm-verification-cluster.bicep` | 3 | Zeile `100`: Omitting "encryptionSettings.enabled", "managedDisk.diskEncryptionSet.id" and "managedDisk.securityProfile.diskE... |
| `terraform:S6378` | `terraform/main.tf` | 3 | Zeile `457`: Omitting the "identity" block disables Azure Managed Identities. Make sure it is safe here. |
| `githubactions:S8541` | `.github/workflows/ci.yml` | 2 | Zeile `44`: Omitting "--only-binary :all:" can lead to the execution of setup scripts. Make sure it is safe here. |
| `githubactions:S8544` | `.github/workflows/ci.yml` | 2 | Zeile `44`: Using dependencies without locking resolved versions is security-sensitive. |
| `azurepipelines:S8541` | `azure-pipelines.yml` | 2 | Zeile `145`: Omitting "--only-binary :all:" can lead to the execution of setup scripts. Make sure it is safe here. |
| `azurepipelines:S8544` | `azure-pipelines.yml` | 2 | Zeile `145`: Using dependencies without locking resolved versions is security-sensitive. |
| `pythonsecurity:S6549` | `cloud_platform/vm_agent_worker.py` | 2 | Zeile `1057`: Filesystem Oracle via file content in ShadowVmAgentWorker._inspect_mission_move_package() |

## 7. Empfohlene `sonar-project.properties` für saubere Produktions-Messung (Abt. 5)

```properties
sonar.projectKey=SHADOWBASAR_Shadow1
sonar.organization=shadowbasar
sonar.sources=rust_controller/src,crates,crates_movy_adapted,adapters,agents,external_frameworks/movy/crates,src/sui_audit_workflow,edge_memory,research,scripts,bicep,terraform
sonar.tests=rust_controller/tests,tests
sonar.exclusions=artifacts/**,external_frameworks/deepbookv3/**,data/cloud_results_backup/**,**/target/**,**/target_dept*/**
```

## 8. Verbindliches Abarbeitungsprotokoll nach Ende des Codex-Cloud-Laufs

1. **Abgleich Codex-Cloud vs. Lokal (`PKG-30..33`):** Ergebnisse des Codex-Cloud-Laufs und von GitLab `ci/graph-parity-24945f0f` mit den lokalen Änderungen abgleichen.
2. **Sequenzielle Dispatches an die 5 Oberagenten (`1` Oberagent gleichzeitig, `0` `read_board(limit=50)`):**
   - Zuerst `@graph-leiter` (`4x BLOCKER` `init_jetson_edge.py:222-224` + Pfad-Guards) & `@azure-deploy-sync` (`S6334` Backup-Bereinigung, `S5131` Exporter-XSS, `sonar-project.properties`),
   - danach `@rust-leiter` (2 offene P0-Punkte aus `#446` + `S7493`/`S7487` Async-Wrapping in `main.rs`/`storage_router.rs`/`monitor.rs`),
   - danach `@fw-leiter` (`S7493`/`S7487` in `movy`/`vm_execution_bridge`/`prover_smt` + `knowdit` `S8701` + Linux-Build auf Azure `40.90.237.97`),
   - abschließend Gegenprüfung per `egm-codebase-details`, `sonar.exe quality-gate status -p SHADOWBASAR_Shadow1 --format json` und `CodeRabbit`.
