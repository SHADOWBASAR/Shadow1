# STAGE-25 — SHADOW v25.4 (`PKG-130` / `PKG-131`): Dual-Azure 12× Movy, Full Verifier Arsenal, 4-Node Compute & Closed Graph→Framework Feedback Loop

- **Datum:** `2026-12-20`
- **Version:** `SHADOW v25.4` (`PKG-131`, aufbauend auf `PKG-130` / `v25.3`, Basis-HEAD `7ca73e98`)
- **Schutzgesetze:** `F-27` / `F-28` (`bound_local_crates_count() == 28` + `pub mod monitor;`, `0` DB-Resets, `0` Agenten-Kills, append-only Hauptdokumente)
- **Evidenzgrenze:** **`E2=0`, `E3=0`, `full_loop_accepted=false`** (strikt getrennt: `source` vs. `CI` vs. `VM runtime`)

## 1. 4-Knoten Active Compute Topologie (0 Compute/DB-Last auf dem Windows-Laptop)

Der lokale Windows-Laptop (`c:\Users\User\Desktop\Shadow1`) dient ausschließlich als **Editor / Git / Coordinator** — keine Compute- oder DB-Last läuft lokal.

| Knoten | Host / Region / Specs | Rolle & aktive Services (`v25.4`) |
| :--- | :--- | :--- |
| **VM1** (`shadow-azure-primary`) | `20.91.202.61`, Sub `0783ba1b-...`, `swedencentral`, `Standard_E8ds_v6` (8 vCPU / 62 GiB), `251 GB` `/srv/shadow` + `251 GB` `/mnt/shadow-expansion` Detach-SSDs | **`12` live non-defunct `movy sui fuzz` Worker** (`0` `<defunct>`, `17+ GiB` aktiv / `54+ GiB` cached RAM) + `shadow-movy-nonfuzz-rotator.timer` (5m: `static-analysis` `45K`, `replay-seed -t`, `fuzz-one -t`, `call-graph`, `type-graph`) + `shadow-vm1-event-trigger.service` (`0.005 ms` Latenz) + PARALLAX `:9002/:9006` + Neo4j `8.5 GiB` RSS (`17.183` Knoten) + `78/78` volle BQ DuckDB (`823.019` Zeilen) + `5` Knowledge Stores + `cargo-fuzz`. |
| **VM2** (`gcp-spot-recovery`) | `48.217.232.252`, Sub `2e679eef-...`, `eastus`, `Standard_E8ds_v4` (8 vCPU / 62 GiB), `393 GB` `/srv/shadow` | **`0x movy sui fuzz`** (strikter Heavy Verifier), **`4x` parallele `sui-prover 1.5.3` + `Boogie 3.5.8` + `cvl-move-proto`** (`4/4` reale Protokoll Move-2024 Specs `Verification successful`, `39` synthetische `falsify_ipc_companion_001` quarantäniert), **`Z3 4.13.4` + `cvc5 1.4.2`** (`143` grounded `.smt2`, `3.448` SAT → `Z3SeedFeedbackTransmuter` `.bcs`-Seeds), **`Revela 1.0.0` + `sui move disassemble` v7** (`473` `.mv` inkl. neu angebundener Mainnet-Protokolle **`momentum`** `31` `.mv` & **`walrus`** `32` `.mv`), **`Skry 37`**, **`MoveScanner 6-IR`**, **`Knowdit -> Neo4j`** (`10.5 GiB` RSS, `17.184` Knoten, `0` Auth-Fehler), `shadow-ptb-verifier` (`shared_objects_catalog.json` + Fail-Closed Object-Arg Preflight, `23/23` Pytests PASS), `shadow-vm2-event-trigger.service` (`inotifywait`). |
| **Jetson Orin** | `or@192.168.178.36`, CUDA `13.2` `sm_87` | Direkter SSH/rsync-Push zu VM1 & VM2 (`0` Laptop-Relay!), `run_jetson_cuda_leontief_worker.py` (`cuda_13_2_cusparse_fp64`, `9.21 ms`, `5/5` Guards PASS, `ExecMainStatus=0`). |
| **Dedizierter Linux Netzwerk-PC** | `ff@192.168.178.41` (`143 GB` frei) | Direkt per TCP `:22` mit VM1 & VM2 verbunden; Docker `global-openclaw-memory-project-graph-1` (`:17687`), `cognee-1` & `local-api-1` (`:18011`) healthy. |

## 2. Kognitions-, Graph- & Feedback-Schleife (`src/sui_audit_workflow/` + `edge_memory/`)

- **`src/sui_audit_workflow/` (`26` Module):** u. a. `nonlinear_graph_engine.py` (8-Op Leontief / Supra-DIIM / Eisenberg-Noe / Woodbury / Max-Plus / Sheaf / 8-Subset-Synergy), `cartography_and_4maps.py`, `math_models.py`, `anti_fp_gate.py`, `triplet_matrix_and_control.py`, `adk_canonical_pipeline.py`, `asi_arch_swarm.py`, `mcp_server.py`.
- **`edge_memory/` (`12` Module):** u. a. `kuzu_cpg_engine.py` (`119.077` Knoten / `175.008` Kanten), `sync_unified_multi_graph.py`.
- **Geschlossener Graph → Framework-Feedback-Loop:** Über `shadow-vm-bridge-sync.sh` (`60s` + `<1s` Event-Trigger) und `/srv/shadow/prod/ipc` aktualisiert jedes Ausführungsergebnis (`NormalizedExecutionResult`, `Z3SeedFeedbackTransmuter` `.bcs`-Seeds, Skry/MoveScanner/Revela `W1..W11` Fakten, `:9002/:9006` PTB-Verdicts) unmittelbar `dual_graph_state.json`, `asi_arch_memory.db` (Sophia III + TOKI `UPGRADES_TO -> STALE`), `cognee_feedback.json` und `leontief_atlas_priors.arrow`. Diese aktualisieren wiederum `--privilege-functions` (`top_y`), `--include-functions` (`top_x`), `--extra-sources` und die UCB1-/4D-MAP-Elites-Missionsauswahl für den nächsten Lauf.

## 3. Verifikation & Release-Stand (`PKG-131`)

- AST-Index regeneriert (`scripts/indexing/build_worktree_ast_and_wiring_index.py`): `bound_in_rust_controller_crates: 28`, `rust_controller_src_modules: 29`, `python_sui_audit_workflow_modules: 26`, `python_edge_memory_modules: 12`, `symbols_catalog_entries: 6866`.
- Geänderte Code-Dateien im Commit: `rust_controller/src/monitor.rs`, `rust_controller/src/cluster_coordinator.rs`, `rust_controller/src/storage_router.rs`, `scripts/movy_dual_solver_sync_orchestrator.py`, `scripts/ops/verify_e2_ptb_on_parallax_9005.py`, `tests/test_pkg59_e2_parallax_ptb_verifier.py`.
- Keine ungetrackten Dump-Dateien oder schmutzigen Runtime-Artefakte gestaged.
