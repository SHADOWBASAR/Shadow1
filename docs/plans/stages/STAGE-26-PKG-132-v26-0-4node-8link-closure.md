# STAGE-26 — SHADOW v26.0 (`PKG-132`): 8-Glieder-Schließung über 4 Knoten, Tier-A HelixDB/PUMA/Multi-Graph-Loops, Skry/Revela-v7-Fix & Live PARALLAX Digest-Attestation

- **Datum:** `2026-12-21`
- **Version:** `SHADOW v26.0` (`PKG-132`, Basis-HEAD `165f80bf5ff0c116250011184f2db22a352970fa`)
- **Schutzgesetze:** `F-27` / `F-28` (`bound_local_crates_count() == 28` + `pub mod monitor;`, `0` DB-Resets, `0` Agenten-Kills, append-only Hauptdokumente, `0` Compute/DB-Last auf lokalem Windows-Laptop)
- **Evidenzgrenze:** **`E2=0`, `E3=0`, `full_loop_accepted=false`** (strikt ehrliche Trennung: `source` vs. `CI` vs. `VM runtime`)

## 1. Geschlossene 8-Glieder-Brüche (`B-1` bis `B-9`)

1. **WP-1 — VM1 IPC-Vereinheitlichung, `.bcs`-SAT-Seed-Injektion & Live-Pyth-Telemetry (`#460`):**
   - `/mnt/shadow-expansion/shadow_ipc` verlustfrei nach `/srv/shadow/prod/ipc` zusammengeführt und als Symlink verankert (`SHADOW_IPC_DIR=/srv/shadow/prod/ipc` in `shadow-env` + Service-Drop-ins; Arrow IPC v2 `777×38` + Jetson `196×38` intakt).
   - `621` `smt_vm2_*.bcs` SAT-Seeds in aktive VM1-Movy-Korpora injiziert (`12` `movy sui fuzz` Prozesse stabil erhalten, `bolt-2245 unauthorized = 0`).
   - `scripts/ops/pyth_hermes_vaa_refresher.py` + `shadow-pyth-vaa-refresh.timer` (`120s`, `flock -n`): ehrlicher `ONCHAIN_PYTH_PRICE_INFO` Sui-GraphQL-Fallback (`12` Feeds, `vaa_verified=false` ohne Hermes-API-Key statt Fake-VAA).
2. **WP-2 & WP-7 — Echte Multi-Graph- & `sui_audit_workflow`-Schleife + Single-Writer `kuzu_l2_w1_w10.arrow` (`#462`, `#467`):**
   - `scripts/ops/shadow_multi_graph_feedback_daemon.py` & `scripts/leontief_ucb_loop.py` ersetzen die Dummy-Status-Skripte auf VM1 & VM2 (`fcntl.flock`, `edge_memory/sync_unified_multi_graph.py`, `GraphnosisEngine`, `PumaSymbolicEngine`, `nonlinear_graph_engine.py`, `cartography_and_4maps.py`, Jetson-Arrow-Blending).
   - Alle 5 Stores (`helix_graph_vector.sqlite3` `279` Nodes/`101` Edges, `graphnosis.gai` `178` Nodes, `move_rules.metta` `64` Regeln, `shadow_pgq.duckdb` `212` Sink-Distanzen, `leontief_atlas_priors.arrow` `770×38` `ARROW_OK`) schreiben live mit heutigem `mtime` (`2026-12-21`).
   - Single-Writer-Merge für `kuzu_l2_w1_w10.arrow` (`14.583` Zeilen auf VM2 stabil über mehrere Zyklen, `skry_edges_count=92`, `static_facts_count=109`).
3. **WP-3 & WP-7 — VM2 Skry-JSON-Fix (`violations`), Move-v7-Disassembler & Kùzu/Queue-Rückspeisung (`#463`, `#468`):**
   - `scripts/ops/vm2_static_decompile_loop.py`: `parse_skry_json_output()` strippt Skrys `3.35 MB` AST-Preamble bei `rc=1` und liest `violations` über `sources/` + `revela_decompiled/` (`bluefin`: `40` Findings / `37` enqueued; `suilend`: `8` Findings inkl. CRITICAL `generic-type-mismatch`).
   - Isolierter Temp-Dir-Disassembler behebt `base::reroot_path`-Abbruch für Move-v7-Bytecode: **`41/41` v7 `.asm` + `252/252` v6 `.move` = `293/293` Module (`0` Fehler)**, `knowdit_neo4j="OK"`.
   - `scripts/ops/shadow_vm_bridge_sync.sh`: `shadow_ipc_bus.sqlite3` & `kuzu_l2_w1_w10.arrow` aus `rsync`-Overwrite ausgeschlossen und durch Python `sqlite3.Connection.backup()` + `INSERT OR IGNORE` Union-Merge ersetzt (`179` `STATIC-%` Queue-Zeilen auf VM2 intakt).
4. **WP-4 — PARALLAX `:9002`/`:9006` Live-gRPC-`GetObject`-Digest-Attestation (`#469`):**
   - `scripts/ops/verify_e2_ptb_on_parallax_9005.py` ersetzt das hardcoded `distinct_patched_state = False` durch `verify_live_patched_control_digest()` (Live-gRPC-`GetObject` Bytecode-SHA-256 + `0xA11CEB0B`-Magic + Live-`initial_shared_version`-Refresh; `27/27` Pytests PASS).
   - VM2 `sui-fork-9002` & `sui-fork-9006` aktiv (`52/52` bzw. `51/52` geseedete Objekte, `could_not_find_referenced_object_count=0`); wegen `sui-fork 1.85.2` Accumulator-Limit ohne Gas-Coin bleibt der Live-Digest ehrlich `IDENTICAL_LIVE_DIGEST` -> fail-closed `UNPROVEN_NO_DISTINCT_STATE` (`0` falsche E2/E3-Behauptungen).
5. **WP-5 — Rust-Controller Prover-Spec-Quarantäne, `0xA11CEB0B`-`.mv`-Auflösung & Tier-A HelixDB/PUMA-Leser (`#470`):**
   - `vm_execution_bridge.rs`: Nur echte `target_bound == true` Companion-Specs landen in `prover_specs/`; `MODEL_SPEC` / `CALIBRATION_HARNESS` werden nach `tmp_prover/model_specs_quarantine/` isoliert; `fuzz-one` `--graphql-deployment` & binäre LibAFL-Replay-Seeds bereinigt.
   - `main.rs`: `resolve_verified_move_module_bytecode()` übergibt echtes kompiliertes `.mv`-Bytecode (`0xA11CEB0B`) statt PTB-BCS-Bytes an `FullGateEvaluationInput` (Regel R1 unverändert scharf).
   - `storage_router.rs` & `invariant_synthesizer.rs`: Lock-freier Read-Only-Leser für HelixDB (`helix_graph_vector.sqlite3`, 4096-Bit `hdc_hv64`) und symbolischer S-Expression-Regelleser für PUMA (`move_rules.metta`, `puma_rules_applied`).
6. **WP-6A & Jetson-Härtung — Linux-Netzwerk-PC (`ff@192.168.178.41`) & Jetson (`or@192.168.178.36`) (`#461`):**
   - `scripts/ops/lanpc_graph_mirror_sync.sh` (`10m` Cron, `flock -n`, `exit 0`, Neo4j `:17687` `MERGE ok`, `vm1_files=7`, `vm2_files=8`, `0` Laptop-Last).
   - Jetson `push-azure.conf` mit `ExecStartPost=-/usr/bin/rsync` gehärtet (`0/SUCCESS` Direkt-Push nach VM2 selbst während eines temporären VM1-SSH-Banner-Timeouts).
