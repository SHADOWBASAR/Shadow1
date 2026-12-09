# Stufe 6 (`PKG-47` & `PKG-51`) — `--extra-sources`, `AdaptiveInvariantMutationState` $\to$ SMT, Inline `:9005` Queue-Drain & `IG/s`

- **Hauptplan-Anker:** [shadow1_full_architecture_master_plan.md (`§28.2`, `§28.4 ERR-BUS-06`, `§29 #6`, `§30.2 ERR-SONAR-05..06`)](../../../shadow1_full_architecture_master_plan.md#L1296-L1420)
- **Schema:** [sqlite_ipc_bus_8tables.sql](../../../schemas/sqlite_ipc_bus_8tables.sql)
- **Umgebungs-Ebene:** `DEVELOPMENT` (`Shadow1`, lokale Offline-/Fork-Tests auf `:9002/:9005`)
- **Spezialisten (`1` Slot nacheinander) $\to$ Leiter:** `@pkg-movy-v2` & `@pkg-rust-v2` $\to$ `@fw-leiter` & `@rust-leiter`

## 1. Disjunkte Claim-Pfade
- `rust_controller/src/invariant_synthesizer.rs` (`AdaptiveInvariantMutationState` $\to$ `synthesize_grounded_smt2_from_source`)
- `rust_controller/src/main.rs`, `rust_controller/src/prover_smt.rs`, `rust_controller/src/monitor.rs`
- `external_frameworks/movy/crates/movy-replay/src/tracer/concolic.rs` (`QF_BV 256`), `external_frameworks/movy/crates/movy/src/sui/fuzz.rs`, `movy-sui/src/cheats/backend.rs`
- `crates/observability/src/lib.rs` (`FrameworkHandoffSpan`, `IG/s < 1e-4` Frühabbruch-/Handoff-Trigger)

## 2. Konkrete Umsetzungsinvarianten
1. **Synthetisierte Oracles aktiv in Movy (`--extra-sources`):** `vm_execution_bridge.rs` & `main.rs` übergeben generierte `shadow_oracle_<target>.move` per `--extra-sources` an `Movy v0.0.4`.
2. **Geschlossene SMT-Mutationsschleife:** `AdaptiveInvariantMutationState` verschärft/lockert nach $\ge 2$ Zero-Crash-Zyklen real die `QF_BV 256`-Schranken in `synthesize_grounded_smt2_from_source()`.
3. **Inline PARALLAX `:9005` Patched-Control Queue-Drainer:** `claim_pending_validation_jobs` $\to$ `find_matching_grounded_smt_witness` $\to$ `FullForkPtbVerifier` (`:9002` unpatched CP `339738000` `> $100` vs. `:9005` patched CP `341905794` `<= $0`) $\to$ `complete_validation_job` (`0` Hängenbleiben bei `NOT_RUN`, strikte `E1 != E2 != E3`-Trennung!).
4. **Tokio-Async-Hygiene (`ERR-SONAR-05..06`):** Alle blockierenden Datei-/Subprozess-Aufrufe in `async fn` über `tokio::task::spawn_blocking` / `tokio::fs` gekapselt; `monitor.rs` prüft alle `13` Frameworks & `489` Kombinationen × `796` 4D-Missionen.

## 3. Abnahme-Gate (`T2`)
```powershell
cargo test --manifest-path rust_controller/Cargo.toml --lib --test pkg18_live_loop_regressions --test pkg30_gate_unblock_and_zero_json_bus
```
