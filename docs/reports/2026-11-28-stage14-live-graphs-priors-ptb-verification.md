# Stage 14 Live-Cutover, Graph Analytics, SBF Priors, `:9005` PTB Replay & CI/SonarQube Verification (`d9b373b9`)

- **Datum:** `2026-11-28`
- **Commit:** `d9b373b9` (`d9b373b9bc36ea34734c22c93efa903ee40203a0`, Branch `feat/movy-01-06-integration`)
- **Ausführung:** `@neon-s14-cutover-28` (`gemini-4-neon-medium`, GCP + Neo4j + `:9005` PTB + CI/SonarQube) & `@hydro-s14-azure-28` (`gemini-4-hydrogen-medium`, Azure + ArcadeDB + Jetson Orin)
- **Schutzgesetze (`F-27`/`F-28`):** `0` DB-Resets, `0` Mainnet-Transaktionen, `0` `swarm(action="kill")`, `0` Passwörter/Tokens im Bericht, Ownership `User:User` auf GCP gewahrt.

---

## 1. Executive Summary

| Bereich | Ziel / Instanz | Status | Schlüssel-Evidenz |
| :--- | :--- | :--- | :--- |
| **GCP Build & Cutover** | `shadow-control` (`shadow-511912`, `europe-west3-a`) | **OK** | `Shadow1` & `Shadow1_release` auf `d9b373b9`; `cargo build --release` in `2m 08s` (`14,166,120 B`); atomarer Install + Backup; `shadow-rust-controller` & `shadow-movy-orchestrator` `active`; `sbf_e1_prior=0.1967..0.2000` live im Log |
| **GCP Neo4j & DuckPGQ** | `bolt://localhost:7687` (`shadow-neo4j`, `neo4j:5.26-community`) | **SYNCED** | `257` Knoten (`73` `ProtocolModuleNode`, `184` `RecombinedOracleNode`, `0` `StaticDatalogFactNode`) & `451` Kanten (`19` `SHEAF_TENSION`, `16` `LEONTIEF_CONTAGION`, `416` `GUARDS_MODULE`, `0` `FLAGS_MODULE`) additiv gemerged; Neo4j Gesamt: `51,031` Knoten / `54,708` Kanten |
| **GCP `:9005` PTB Replay** | `localhost:9005` (`PARALLAX` Fork) | **VERIFIED (E1/Pre-E3)** | `hydrated_shared_objects_count=18`; `1,026` Move-Dateien (`13,993` Funktionen) gescannt; `9/9` Targets auf echte On-Chain-Packages aufgelöst (`7` `bytecode_verified`, `2` `bytecode_mismatch`); `0/9` `execution_success` (`FunctionNotFound` / `InvalidUsageOfPureArg`), `e3_eligible=0` |
| **Azure Cutover & ArcadeDB** | `azureuser@40.90.237.97` (`shadow_l3_graph :2480`) | **SYNCED** | `/opt/shadow/current -> /opt/shadow/releases/d9b373b9` (Rollback: `fe5078c6`); `cargo build --release` in `1m 01s` (`14,150,712 B`); `0` `repo_export_or_revela exit=101`; `sbf_e1_prior=0.2000`; ArcadeDB `0 -> 25` Knoten / `37` Kanten |
| **Jetson Orin Sync** | `or@192.168.178.36` | **OK** | `scripts/sync_to_jetson.py --sync-only` (`89` Dateien); `shadow-jetson-leontief.timer` `active (waiting)` / `enabled`; `cuda_13_2_cusparse_fp64`, `all_guards_passed=true`, `17` Rows, `9.291 ms`, `kappa_1=2.8044` |
| **GitHub Actions CI** | Run `46164555411` (`SHADOWBASAR/Shadow1`) | **SUCCESS** | Alle 4 Jobs grün (`rust-movy-adapters`, `python`, `rust-workspace`, `rust-controller`) auf `d9b373b9bc36ea34734c22c93efa903ee40203a0` |
| **GitLab 5-Stage CI** | Pipeline `#3126952045` (`#83`) | **SUCCESS** | Grün auf `d9b373b9bc36ea34734c22c93efa903ee40203a0` (`feat/movy-01-06-integration`) |
| **SonarQube PR `#3` & SCA** | `SHADOWBASAR_Shadow1` PR `#3` | **OK / FIXED** | Quality Gate `OK` (`0` Bugs, `0` Vulnerabilities, `0` Code Smells, `total: 0` Issues); SCA `MAL-2025-21003` (`fs@0.0.1-security` in `pnpm-lock.yaml`) jetzt **`FIXED`** |

---

## 2. GCP `shadow-control` Cutover & `[CallGraphReachability]` Priors

- **Git-Stand (mit `sudo -n -u User git ...`):**
  - `/mnt/disks/shadow-data/Shadow1`: `fe5078c6 -> d9b373b9` (`data/memory/asi_arch_memory.db` unberührt erhalten, `0` Resets).
  - `/mnt/disks/shadow-data/Shadow1_release`: `fe5078c6 -> d9b373b9`.
- **Rust-Controller Release-Build & Atomarer Rollout:**
  - `cargo build --release -j 4 --manifest-path /mnt/disks/shadow-data/Shadow1/rust_controller/Cargo.toml` abgeschlossen in **`2m 08s`** (`14,166,120` Bytes).
  - Backup des Vorgänger-Binaries (`14,101,016` Bytes): `/usr/local/bin/shadow-rust-controller.bak_20261128_pre_d9b373b9`.
  - Atomarer Install nach `/usr/local/bin/shadow-rust-controller` (`install` -> `mv`).
  - Neustart & Readback: `shadow-rust-controller.service` = **`active`**, `shadow-movy-orchestrator.service` = **`active`**.
- **Verifizierte Live-Logs (`/mnt/disks/shadow-data/shadow-rust-controller.log`):**
  - `[CallGraphReachability] outer=DeepBook_v3::order_events::redeemed target=DeepBook_v3::order_events::redeemed vis=Public callable=true hops=0 atlas_eff_prior=0.0500 sbf_e1_prior=0.2000 visits=3 csr_boost=0.0000 doc_key=deepbook-v3`
  - `[CallGraphReachability] outer=wormhole::parse_and_verify target=NAVI_Prime::lending_pool::checked_shlw_safe vis=PublicPackage callable=true hops=5 atlas_eff_prior=0.0500 sbf_e1_prior=0.1967 visits=3 csr_boost=0.0000 doc_key=navi-prime`
  - Bestätigt: Die neuen SBF-Protokoll-Priors (`sbf_e1_prior=0.1967..0.2000`) werden live im Rust-Controller geladen und geloggt.

---

## 3. Live Neo4j-Einspeisung & 4 Graph-Analytikfunktionen (GCP)

Ausgeführt als `User` mit lokaler `shadow-neo4j`-Auth (`bolt://localhost:7687`):
`python3 -m edge_memory.live_graph_analytics_and_sheaf_mutator --ipc-dir /dev/shm/shadow_ipc --data-root /mnt/disks/shadow-data/Shadow1/data`

### 3.1 Exakte Neo4j Cypher-Zähler & DuckPGQ-Mirror (`duckpgq_graph.sqlite3`)

| Typ / Kategorie | Mutator Merged (`graph_analytics_summary.json`) | Neo4j Cypher Readback (`bolt://localhost:7687`) | DuckPGQ SQLite Mirror |
| :--- | :---: | :---: | :---: |
| `ProtocolModuleNode` | `73` | **`73`** | — |
| `RecombinedOracleNode` | `184` | **`184`** | — |
| `StaticDatalogFactNode` | `0` *(IPC-Quelle leer)* | **`0`** | — |
| **Merged Nodes Gesamt** | **`257`** | **`257`** *(Neo4j Total: `51,031`)* | **`257`** |
| `SHEAF_TENSION` | `19` | **`19`** | — |
| `LEONTIEF_CONTAGION` | `16` | **`16`** | — |
| `GUARDS_MODULE` | `416` | **`416`** | — |
| `FLAGS_MODULE` | `0` *(IPC-Quelle leer)* | **`0`** | — |
| **Merged Edges Gesamt** | **`451`** | **`451`** *(Neo4j Total: `54,708`)* | **`451`** |

- Status: `neo4j_status: "SYNCED"`, `ok: true`, `generated_at: "2026-11-28T16:38:26.851829+00:00"`.

### 3.2 Ergebnisse der 4 Graph-Analytikfunktionen (`/dev/shm/shadow_ipc/graph_analytics_summary.json`)

1. **Katz-Leontief Centrality** (`alpha=0.0320332`, `spectral_radius=26.43497028`, `residual_linf=8.88e-16`):
   - `#1` `navi_prime::lending` (`12.665583`)
   - `#2` `scallop_protocol::market` (`9.832543`)
   - `#3` `cetus_clmm::pool` (`9.290944`)
   - `#4` `suilend::lending_market` (`7.138701`)
   - `#5` `deepbook::pool` (`4.883179`)
2. **Shortest Flash-Oracle Attack Paths (`20` Pfade berechnet, Top 3):**
   - `scallop_protocol::market -> cetus_clmm::pool -> navi_prime::lending` (`2` Hops, `SHEAF_TENSION -> SHEAF_TENSION`, `path_risk_score=26.862502`)
   - `cetus_clmm::pool -> scallop_protocol::market -> suilend::lending_market` (`2` Hops, `SHEAF_TENSION -> SHEAF_TENSION`, `path_risk_score=19.840785`)
   - `deepbook::pool -> cetus_clmm::pool -> navi_prime::lending` (`2` Hops, `LEONTIEF_CONTAGION -> SHEAF_TENSION`, `path_risk_score=16.340692`)
3. **Tarjan WCC, Bridges & Articulation Points:**
   - `wcc_count=59`, `largest_wcc_size=15`, `bridges_count=2`, `articulation_points=["x_oracle::price_info"]`.
   - Top Bridge-Hub: **`x_oracle::price_info`** (`degree=7`, `is_articulation_point=true`, `incident_bridges=2`, `cross_protocol_neighbors=7`, `bridge_articulation_score=7.0`), gefolgt von `cetus_clmm::pool` (`4.0`), `deepbook::pool` (`2.928571`), `scallop_protocol::market` (`2.678571`).
4. **Defect kNN Transfer Candidates (`15` Targets berechnet, Top 5):**
   - `#1` `typus::vault` (`knn_transfer_score=1.0`, `mean_cosine=0.922473`, `graph_distance=1`, nächster E2-Seed: `deepbook::pool` `0.985758`, Klassen `E1/E3/B2/C1/C3/A1`)
   - `#2` `suilend::lending_market` (`0.991791`, `mean_cosine=0.911791`, Seed `deepbook::pool` `0.954679`)
   - `#3` `aftermath::pool` (`0.962337`, `mean_cosine=0.882337`, Seed `scallop_protocol::market` `0.929021`, Klassen `D1/F1/B1/D2/A1/A4`)
   - `#4` `wormhole_bridge::state` (`0.936797`, `mean_cosine=0.856797`, Seed `deepbook::pool` `0.894118`)
   - `#5` `kriya::spot_dex` (`0.924411`, `mean_cosine=0.844411`, Seed `x_oracle::price_info` `0.883114`)

---

## 4. Live `:9005` On-Chain `.mv` & Hydrated-Pool PTB Replay (`--debug`)

- **Kommando:** `verify_e2_ptb_on_parallax_9005.py --db-path /dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3 --ipc-dir /dev/shm/shadow_ipc --move-targets-dir /mnt/disks/shadow-data/move_targets --endpoint localhost:9005 --debug`
- **Hydration & ABI-Scan:** `hydrated_shared_objects_count=18`, `onchain_objects_count=10`, `scanned_files_count=1026`, `indexed_functions_count=13993`.
- **Simulations-Zusammenfassung:** `total_simulated=9`, `execution_success_count=0`, `e3_eligible_count=0` *(ehrliche Evidenz-Grenze: alle 9 Targets auf echte Mainnet-Packages aufgelöst, aber noch keine E3-Ausführung ohne weitere Object/Coin-Synthese)*.

| Target | Aufgelöstes On-Chain-Package | Resolution Source | Cmds | Status | Abort | Fehlerbeschreibung |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| `Supra::rule::set_price` | `0xca441b44...210f` | `registry_mainnet_verified_bytecode_mismatch` | 2 | `FAILURE` | `None` | `FunctionNotFound in command 1` |
| `Switchboard::rule::assert_price_not_stale` | `0x08d79f4d...e470` | `candidate_digest_verified_bytecode_mismatch` | 2 | `FAILURE` | `None` | `FunctionNotFound in command 1` |
| `Pyth::price_info::new_price_info_object` | `0x04e20ddf...ad91` | `candidate_digest_verified_bytecode_verified` | 2 | `FAILURE` | `None` | `FunctionNotFound in command 1` |
| `DeepBook_v3::clob::swap_exact_quote_for_base` | `0x0000...dee9` | `candidate_digest_verified_bytecode_verified` | 1 | `FAILURE` | `None` | `CommandArgumentError { arg_idx: 0, kind: InvalidUsageOfPureArg } in command 0` |
| `Pyth::contract_upgrade::authorize_upgrade` | `0x04e20ddf...ad91` | `candidate_digest_verified_bytecode_verified` | 2 | `FAILURE` | `None` | `CommandArgumentError { arg_idx: 1, kind: InvalidUsageOfPureArg } in command 0` |
| `DeepBook_v3::ewma::update` | `0x0e735f8c...f748` | `registry_mainnet_verified_bytecode_verified` | 1 | `FAILURE` | `None` | `CommandArgumentError { arg_idx: 0, kind: InvalidUsageOfPureArg } in command 0` |
| `withdraw_collateral::withdraw_collateral_entry` | `0xefe8b36d...fddf` | `candidate_digest_verified_bytecode_verified` | 2 | `FAILURE` | `None` | `CommandArgumentError { arg_idx: 4, kind: InvalidUsageOfPureArg } in command 1` |
| `guardian_set::set_expiration` | `0x5306f64e...fb6a` | `candidate_digest_verified_bytecode_verified` | 1 | `FAILURE` | `None` | `CommandArgumentError { arg_idx: 1, kind: InvalidUsageOfPureArg } in command 0` |
| `vaa::vaa::consume` | `0x5306f64e...fb6a` | `candidate_digest_verified_bytecode_verified` | 2 | `FAILURE` | `None` | `CommandArgumentError { arg_idx: 1, kind: InvalidUsageOfPureArg } in command 1` |

---

## 5. Azure (`40.90.237.97`) + ArcadeDB & Jetson Orin (`192.168.178.36`) (`@hydro-s14-azure-28`)

### 5.1 Azure Production Cutover & ArcadeDB (`shadow_l3_graph :2480`)

- **Release & Rollback:** `/opt/shadow/releases/d9b373b9` erstellt (`.venv`/Data-Symlinks intakt), atomarer Symlink `/opt/shadow/current -> /opt/shadow/releases/d9b373b9` (Rollback-Anker: `/opt/shadow/releases/fe5078c6`).
- **Build & Binary:** `CARGO_TARGET_DIR=/srv/shadow/build_cache/rm28-movy-target cargo build --release` in **`1m 01s`** (`14,150,712` Bytes), installiert nach `/usr/local/bin/shadow-rust-controller` (Backup `.bak.fe5078c6`).
- **Services & Logs:** `shadow-rust-controller` (PID `3057468`) & `shadow-movy-orchestrator` (PID `3057470`) = **`active (running)`**. Seit Restart: **`0`** `repo_export_or_revela exit=101`; `[CallGraphReachability]` `sbf_e1_prior=0.2000` verifiziert.
- **ArcadeDB Live-Wachstum (`shadow_l3_graph :2480`, `arcadedb_status="SYNCED"`):**
  - `ProtocolModuleNode`: `0 -> 24`
  - `RecombinedOracleNode`: `0 -> 1`
  - `StaticDatalogFactNode`: `0 -> 0`
  - `SHEAF_TENSION`: `0 -> 19`
  - `LEONTIEF_CONTAGION`: `0 -> 16`
  - `GUARDS_MODULE`: `0 -> 2`
  - `FLAGS_MODULE`: `0 -> 0`
  - DuckPGQ Mirror: `25` Vertices / `37` Edges; Katz `spectral_radius=25.14752482`, `wcc_count=10`, `largest_wcc_size=15`, `bridges_count=2`, `articulation_points=["x_oracle::price_info"]`.

### 5.2 Jetson Orin (`or@192.168.178.36`)

- **Additiver Sync:** `scripts/sync_to_jetson.py --sync-only` -> **`89` Dateien** übertragen.
- **Timer & GPU-Telemetrie (`/home/or/shadow1/data/memory/jetson_gpu_telemetry.json`):**
  - `shadow-jetson-leontief.timer` (user): **`active (waiting)`**, `enabled`.
  - Backend: `cuda_13_2_cusparse_fp64`, `all_guards_passed=true`, `row_count=17`, `total_time_ms=9.291264`, `rho_hat=0.0`, `kappa_1=2.8043725776268014`.

---

## 6. CI & SonarQube PR `#3` Abnahme auf `d9b373b9`

- **GitHub Actions (`SHADOWBASAR/Shadow1`):** Run [`46164555411`](https://github.com/SHADOWBASAR/Shadow1/actions/runs/46164555411) auf `d9b373b9bc36ea34734c22c93efa903ee40203a0` — **`completed / success`** (`rust-movy-adapters`, `python`, `rust-workspace`, `rust-controller` alle `success`).
- **GitLab 5-Stage CI (`antifalse-group/Shadow1`):** Pipeline [`#3126952045`](https://gitlab.com/antifalse-group/Shadow1/-/pipelines/3126952045) (`#83`) auf `d9b373b9bc36ea34734c22c93efa903ee40203a0` — **`success`**.
- **SonarQube PR `#3` (`SHADOWBASAR_Shadow1`):**
  - Analysierter Commit: `d9b373b9bc36ea34734c22c93efa903ee40203a0` (`analysisDate: 2026-11-28T16:19:54+0000`).
  - Quality Gate: **`OK`** (`conditions: []`).
  - Issues (`sonar list issues --pull-request 3`): **`total: 0`** (`bugs: 0`, `vulnerabilities: 0`, `codeSmells: 0`).
  - SCA (`/api/v2/sca/issues-releases?pullRequestKey=3`): **`MAL-2025-21003`** (`pkg:npm/fs@0.0.1-security` in `external_frameworks/sui-lending-protocol/pnpm-lock.yaml`) ist von `OPEN` auf **`FIXED`** gewechselt (und `0` Treffer im lokalen `pnpm-lock.yaml`).
