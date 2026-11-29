# Adaptive Movy Control, Controller Target Rotation & Multi-Protocol Scale-Up Report (2026-11-17)

**Agent:** `Hydrogen-Adaptive-Movy-And-FullVM-Targets` | **Lead Coordinator:** `ARGON`  
**Status:** Abgeschlossen, lokal + auf `shadow-control` kompiliert, geschnitten (`systemctl`), live verifiziert (mit einem beobachteten vorbestehenden VM-Fund in fremdem `vm_execution_bridge.rs`).

---

## 1. Behobene Root Causes & Code-Änderungen (Exklusiver Write-Claim)

1. **Movy In-Tree Cross-Checkpoint Reload, SAT Magic-Number-Injektion & TreeTracer ([executor.rs](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy/crates/movy-fuzz/src/executor.rs), [input.rs](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy/crates/movy-fuzz/src/input.rs), [sui_fuzz.rs](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy/crates/movy-fuzz/src/operations/sui_fuzz.rs), [movy_v13_intree.patch](file:///C:/Users/User/Desktop/Shadow1/patches/movy_v13_intree.patch)):**
   - `apply_cognition_control_json` weist `cp != meta.checkpoint` nur noch zurück, wenn explizit `strict_checkpoint: true` gesetzt ist; parst `magic_numbers` (Dezimal & `0x`/`#x`-Hex für `u64`/`u128`/`U256`) in `MagicNumberPool` und `COGNITION_CONTROL_WITNESSES`; `function_scores` werden über `.entry(...).and_modify(|s| *s = (*s).max(derived_score))` nicht mehr durch `privilege_hints` abgewertet.
   - `input.rs` lädt mit 500 ms Cache `solver_witnesses.json`, `sat_bcs_seed_*.json` und `solver_racing_metrics.json` und injiziert diese über `matches_function` und `update_magic_number` in die Mutation.
   - `sui_fuzz.rs` lädt Control-JSONs bei `cycle == 1` und alle `50` Cycles neu und exportiert atomare `TreeTracer`-Snapshots nach `/dev/shm/shadow_ipc/tree_traces/<target>_<cycle>.tree.json` (max. 12 Dateien pro Target).
   - Sauberer Patch gegen `5f95c15` erzeugt (`6.165` Zeilen, `248.337` Bytes, `31` Dateien; `git apply --check` -> `PATCH_APPLY_CHECK_OK`).

2. **Eliminierung des Tier-1-Fallback-Loops & Test-/Mock-Filterung ([search_space_4d.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/search_space_4d.rs), [main.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/main.rs)):**
   - `is_production_defi_target` in `load_dynamic_5memory_ring_missions` filtert `*_tests`, `*_test`, `test_*`, `test_constants`, `*_mock*`, `*defensive_audit*`, Stdlib sowie Toy-Module (`fat_loop`, etc.).
   - `select_next_adaptive_mission_idx` ersetzt den `scan_limit = 32` Tier-1-Fallback durch Full-Pool-Scan über alle Tiers (`Tier1`/`Tier2`/`Tier3`) mit Soft-Visit-Cap und O(1)-RAM-Sophia-Digest-Lookup.
   - `collect_sat_magic_numbers` füllt `magic_numbers` aus `solver_witnesses.json` + `sat_bcs_seed_*.json` für alle aktiven `movy_control*.json`-Worker; zusätzlich adaptive Unterstützung für `static-analysis`, `export-repo-info`, `call-graph`, `type-graph` und `fuzz-one --trace`.

3. **Sophia III Negative-Cache-Erhalt & Test-DB-Isolation ([storage_router.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs), [math_recovery.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/tests/math_recovery.rs)):**
   - `record_daemon_iteration_memory_and_graph_with_digest` ersetzt `INSERT OR REPLACE` auf `sophia_episodes`: `negative_cache = 1` bleibt bei `CLEAN_EXECUTION` erhalten, sofern `package_digest` unverändert ist; `load_persisted_feedback_state` entfernt das `LIMIT 250` auf `refuted_topologies`.
   - `is_cargo_test_process` sowie `!self.config.sophia_db_path.starts_with(std::env::temp_dir())` verhindern Schreibzugriffe aus Unit-/Integrationstests auf produktive DBs (`/mnt/disks/shadow-data/Shadow1/data/memory/asi_arch_memory.db` / lokale Workspace-DBs / Kùzu).

4. **VM Move-Targets & Orchestrator-Scaling ([movy_dual_solver_sync_orchestrator.py](file:///C:/Users/User/Desktop/Shadow1/scripts/movy_dual_solver_sync_orchestrator.py)):**
   - Budget-Guard (`< 75%` RAM, `< 70%` `/dev/shm`, `MAX_ACTIVE_MOVY_WORKERS = 10`), `--install-dir /dev/shm/movy_builds/<target>`, `--lcov .../coverage.lcov`, niemals `-f`.
   - Neue Targets `sui_x_oracle_rules` und `turbos_bucket_aftermath` (PARALLAX `:9005`, CP `341905794`), `sat_bcs_seed_*.json`-Emission und parallele `MoveScanner`/`Skry`-Scans mit `followlinks=True` -> `/mnt/disks/shadow-data/movy_runs/orthogonal_scan_summary.json`.

---

## 2. Verifizierte Build-, Test- & Check-Ergebnisse

| Umgebung | Befehl / Scope | Ergebnis | Details |
| :--- | :--- | :--- | :--- |
| Lokal Windows | `cargo clippy --locked --workspace --all-targets -- -D warnings` | `EXIT 0` | `0` Warnungen / `0` Fehler über Root-Workspace |
| Lokal Windows | `cargo test --locked --workspace --all-targets` | `67/67` ok | Alle 16 aktiven Test-Targets im Root-Workspace grün |
| Lokal Windows | `cargo test --locked --manifest-path rust_controller/Cargo.toml --all-targets` | `158/158` ok | `lib` 53, `main` 7, `ci_offline` 6, `framework_evidence` 7, `grpc_replay_guardrails` 3, `math_recovery` 13, `movy_guardrails` 3, `property_restoration` 4, `sync_input` 2, `test_4d_search_space_and_ucb1` 6, `test_canonical_structures` 14, `ucb1_exploration` 21, `v11_dataflow_domain_openclaw` 19 |
| Lokal Windows | `cargo clippy --locked --manifest-path rust_controller/Cargo.toml --all-targets -- -D warnings` | `EXIT 1` (vorbestehend) | `50` vorbestehende Clippy-Lints in `vm_execution_bridge.rs`, `accumulation_engine.rs`, `search_planner.rs` u. Pre-Existing-Zeilen in `storage_router.rs` |
| Lokal Windows | `python -m py_compile scripts/movy_dual_solver_sync_orchestrator.py` | `PY_COMPILE_OK` | Exit 0 |
| VM `shadow-control` | `cargo test --locked -p movy-replay -p movy-fuzz --lib` | `16/16` ok | `movy-fuzz` `11/11`, `movy-replay` `5/5` (nach Touch auf `1970-01-01`-Dateien `solver.rs` & `tracer/fuzz.rs`) |
| VM `shadow-control` | `cargo build --locked --release -p movy --bin movy` | `EXIT 0` | Installiert nach `/usr/local/bin/movy` (`125M`, SHA-256 `300d8ec565a5b3fac83a3b173ffa5398a9d1a70c883a03bace68981ea64d12d2`) |
| VM `shadow-control` | `cargo test --locked --manifest-path rust_controller/Cargo.toml` | `158` ok, `1` Fail | Einzelfail in fremder Datei `tests/framework_evidence.rs:178` (`wired_adapters_enforce_real_cli_contracts_and_honest_unavailability`): `vm_execution_bridge.rs:342-348` fällt auf existierendes `/mnt/disks/shadow-data/shadow_canary_pkg/build` zurück, auch wenn `/nonexistent/pkg` nicht existiert (`tests/test_formal_prover_smt.rs` wegen Abbruch nach `framework_evidence` nicht gelaufen) |
| VM `shadow-control` | `cargo build --locked --release --manifest-path rust_controller/Cargo.toml --bin shadow-rust-controller` | `EXIT 0` | Installiert nach `/usr/local/bin/shadow-rust-controller` (`8.7M`, SHA-256 `54829cae532306c2e2dfd9f4588a515b23759056266d4a889c9d233e2afccf34`) |

> **Hinweis zum VM-Sync:** Für den VM-Build wurden 12 neuere lokale Dateien aus den vorherigen `94890e7d`/ARGON-Fixes (`adapters/*/src/lib.rs`, `rust_controller/src/{cloud_sync,framework_adapters,lib,monitor,vm_execution_bridge}.rs`, `rust_controller/tests/{framework_evidence,test_canonical_structures}.rs`) sauber nach `/mnt/disks/shadow-data/Shadow1/` übertragen.

---

## 3. Live-Verifikation nach Cutover auf `shadow-control`

- **`systemd`-Status:** `shadow-movy-orchestrator` `active`, `shadow-rust-controller` `active` (PID `1537946`, Binary `/usr/local/bin/shadow-rust-controller`); `16` laufende `movy sui fuzz`-Prozesse, `2` `sui-fork-real`-Instanzen (`:9002`, `:9005`), `l0_l9_engine` PID `848`.
- **Controller-Iterationen ohne Tier-1-Loop (`shadow-rust-controller.log`):**
  - `step=1`: `mission_idx=5` `Cetus::config::protocol_fee_rate (DT_0005)` (`Sui_Move_Prover`, `MATH_03_ROUNDING_DIRECTION`)
  - `step=2`: `mission_idx=37` `Cetus::tick::fee_growth_outside (DT_0037)` (`Knowdit_Semantics`)
  - `step=3`: `mission_idx=105` `DeepBook_v3::pool::get_referral_balances (DT_0105)` (`Knowdit_Semantics`)
  - `step=4`: `mission_idx=177` `DeepBook_v3::deepbook_core_account::withdraw_settled_amounts (DT_0177)` (`Knowdit_Semantics`)
  - `0` Rückfälle auf `fat_loop::u128_to_hex_string_fixed_length` oder `*_tests`.
- **Live IPC, Magic Numbers, TreeTracer & LCOV:**
  - `13` `movy_control*.json`-Dateien in `/dev/shm/shadow_ipc/` mit realen Z3/cvc5-`magic_numbers` (`1042`, `975332723`, `8392306668909066111`, `0xa3bbb39b...`), `30` `sat_bcs_seed_*.json`, `30` `movy_seed_witness_*.json`.
  - Movy-Worker-Logs belegen Cross-Checkpoint-Reloads live (`Exec 3550: live-reloaded 52 cognition scores/magic_numbers`, `Cycle 200: live-reloaded 55 cognition scores/magic_numbers`).
  - `tree_traces/`: `cetus_clmm_1.tree.json`, `navi_prime_50.tree.json`, `navi_prime_100.tree.json`, `navi_prime_150.tree.json`.
  - `coverage.lcov` & `eval.json`: `navi_prime` (`coverage_hits=45`), `x_oracle` (`coverage_hits=98`), `triplet1_cetus_navi_deepbook` (`coverage_hits=310`), `suilend` (`coverage_hits=613`). Die beiden neu gestarteten Worker `sui_x_oracle_rules` und `turbos_bucket_aftermath` befinden sich bei T+90s sauber in der initialen Onchain-/GraphQL-Objekthydrierung (noch kein `eval.json` emittiert).
- **Orthogonale Scans (`/mnt/disks/shadow-data/movy_runs/orthogonal_scan_summary.json`):** `24` Move-Targets gescannt (`MoveScanner` `CLI_rc_0` + `Skry`), u. a. `cetus_clmm` (`199 .move`, `185 .mv`, `45` Findings, `375` Skry-Edges), `deepbook` (`257 .move`, `221 .mv`, `63` Findings, `497` Edges), `scallop_protocol` (`182 .move`, `144 .mv`, `140` Findings, `395` Edges), `sui_x_oracle` (`94 .move`, `9 .mv`, `68` Findings, `244` Edges), `navi_prime` (`52 .move`, `33 .mv`), `suilend` (`18 .move`), `pyth_oracle` (`39 .move`, `28 .mv`), `supra_oracle` (`5 .move`, `2 .mv`), `switchboard_oracle` (`3 .move`), `turbos` (`20 .move`, `20 .mv`), `bucket` (`11 .move`, `11 .mv`), `aftermath` (`12 .move`, `12 .mv`), `wormhole_bridge` (`24 .move`, `24 .mv`), `defi_mainnet_mv` (`273 .mv`).
- **Datenbank- & Ressourcen-Status:** `asi_arch_memory.db` hält `7.333` `sophia_episodes` (`211` mit `negative_cache=1`) und `1` Alt-Zeile `FIND-RUST-ROUTER-TEST-01` von `2026-11-17T01:57:42Z` (keine neuen Test-Leaks). Nach Rotation von ~`11,8 GB` Append-Logs liegt `/` bei `92%` (`21 GB` frei), RAM bei `27 GiB / 94 GiB` (`66 GiB` verfügbar), `/dev/shm` bei `176 MiB / 32 GiB` (`1%`).
