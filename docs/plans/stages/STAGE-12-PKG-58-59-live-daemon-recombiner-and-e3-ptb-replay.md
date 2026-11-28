# Stufe 12 (`PKG-58`, `PKG-59`): Live-Daemon Closed-Loop Recombiner (`main.rs` + Orchestrator) & `E2 -> E3` PARALLAX `:9005` PTB-Synthese (`Neon + Hydrogen` Multi-Model)

- **Modell-Routing (`Neon + Hydrogen`):** Oberagenten auf `gemini-4-neon-high` / `gemini-4-neon-medium`, optionale Unteragenten auf `gemini-4-hydrogen-medium` / `gemini-4-neon-low` + `OpenClaw :18790` (`shadow-foundry/gpt-6.2-astra`).
- **Hauptplan-Anker:** [shadow1_full_architecture_master_plan.md (`§33–§35`)](../../../shadow1_full_architecture_master_plan.md) & [config/environments.json](../../../config/environments.json).
- **Schutzgesetze (`F-27`/`F-28` & `E1–E3`):** `28` lokale Crates + `pub mod monitor;` bewahren; `0` `swarm(action="kill")`; **niemals** literales `at-all` mit `@` schreiben; `0` Mainnet-Transaktionen; `0` erfundene `E3`-Befunde (`E3` erfordert echtes `:9005` `SimulateTransaction` mit `net_delta_usd > 100.0` + `ZERO_LOSS_PASS` + `@verifier`).

---

## Disjunkte 1-Slot-Claims (`100 %` überschneidungsfrei)

### 1. Slot 12A (`PKG-58-Rust`): `@neon-ober-rust-loop-28` (`gemini-4-neon-high`)
- **Exklusiver Datei-Claim:**
  - `rust_controller/src/main.rs` (`L1755–L1880` & Validierungs-Queue)
  - `rust_controller/tests/pkg58_live_daemon_recombiner_and_ptb.rs`
  - `docs/memory/members/neon-ober-rust-loop-28.json`
- **Auftrag (8-Glieder-Kette schließen):**
  1. Lies `/dev/shm/shadow_ipc` (bzw. `effective_ipc_dir`): `strategy_pivots.jsonl`, `sheaf_tension_hotspots.json` und `falsified_recombinations.json` fail-closed ein.
  2. Wenn für das aktive Target ein stagnierendes `StrategyPivotSignal` (`stagnant == true` oder `zero_crash_cycles >= 2` oder `abort_rate >= 0.95`) oder nicht-leere `SheafTensionHotspot`s vorliegen, rufe in `rust_controller/src/main.rs` zusätzlich zu `synthesize_next_plan` direkt `invariant_synthesizer.synthesize_recombined_oracle_and_smt2(...)` auf.
  3. Schreibe das rekombinierte Move-2024-Orakel atomar nach `<effective_ipc_dir>/oracles/shadow_oracle_<target>_<recombination_slug>.move` (und aktualisiere `shadow_oracle_<target>.move`), hänge `recombination_slug:<slug>` + `sheaf_interface:<iface>` + `multitier:<tier>` an `active_spec.preconditions` an und speise das mutierte `GroundedSmtPlan` direkt in den SMT-Racer-Job ein (`0.0` UCB-Reward bei `UNPROVEN`/Timeout/Error!).
  4. Persistiere als `FALSIFIED` widerlegte `recombination_slug`s atomar zurück nach `<effective_ipc_dir>/falsified_recombinations.json`, damit derselbe Slug nie erneut probiert wird.
  5. Verifiziere mit `cargo test --manifest-path rust_controller/Cargo.toml --test pkg58_live_daemon_recombiner_and_ptb` und `gitops_guard.py check-protection`.

### 2. Slot 12B (`PKG-58-Python`): `@neon-ober-py-sheaf-28` (`gemini-4-neon-medium` + `hydrogen`-Subworker bei Bedarf)
- **Exklusiver Datei-Claim:**
  - `scripts/movy_dual_solver_sync_orchestrator.py`
  - `tests/test_pkg58_orchestrator_373k_sheaf_bridge.py`
  - `docs/memory/members/neon-ober-py-sheaf-28.json`
- **Auftrag (8-Glieder-Kette schließen):**
  1. Verbinde `MultiTier373kCombospaceGenerator` (`src/sui_audit_workflow/combinatorics_engine.py`), `couple_hebbian_sheaf_leontief_step` (`src/sui_audit_workflow/nonlinear_graph_engine.py`) und alle `17` kanonischen Protokoll-Paket-IDs (`scripts/ops/install_and_sync_sui_protocols.py`) live in `scripts/movy_dual_solver_sync_orchestrator.py`.
  2. Exportiere pro Orchestrator-Zyklus atomar (`tempfile.NamedTemporaryFile` + `os.replace`, mit `_validate_ipc_dir`-Allowlist für SonarQube `python:S5443`, **keine** Hardcoded `/tmp`- oder `/dev/shm`-Defaults in Funktionssignaturen!) `sheaf_tension_hotspots.json` (`Vec<SheafTensionHotspot>`-kompatibel für Rust!) und `multitier_373k_active_batch.json` in das IPC-Verzeichnis.
  3. Verifiziere mit `pytest tests/test_pkg58_orchestrator_373k_sheaf_bridge.py` (`0` SonarQube Security/Bug-Findings).

### 3. Slot 12C (`PKG-59-VM-E3`): `@neon-ober-vm-e3-28` (`gemini-4-neon-medium` + `hydrogen`-Subworker bei Bedarf)
- **Exklusiver Datei-Claim:**
  - `scripts/ops/verify_e2_ptb_on_parallax_9005.py`
  - `tests/test_pkg59_e2_parallax_ptb_verifier.py`
  - `docs/reports/2026-11-28-neon-stage12-e2-parallax-verification.md`
  - `docs/memory/members/neon-ober-vm-e3-28.json`
- **Auftrag (Konkrete `TransactionData::V1`-Konstruktion & `:9005`-Simulation + Jetson-Sync):**
  1. Implementiere `scripts/ops/verify_e2_ptb_on_parallax_9005.py` (Sonar-sauber: `0` Hardcoded-Passwörter, `0` Hardcoded `/tmp`/`/dev/shm`-Defaults), das aus den `VERIFIED_E2`-Einträgen (`Supra::rule::set_price`, `Switchboard::rule::assert_price_not_stale`, `Pyth::price_info::new_price_info_object`) und geerdeten `SAT`-Zeugen in `shadow_ipc_bus.sqlite3` echte unsignierte BCS-`TransactionData::V1`-Payloads (`bcs_tx_v1` + `patched_control_tx_bcs`) mit realen Objekt-Referenzen aus `127.0.0.1:9005` (`GetObject`) baut und gegen `127.0.0.1:9005` (`SimulateTransaction`) prüft.
  2. Führe über GCP IAP SSH (`shadow-control`, `shadow-511912`, `europe-west3-a`) den nicht-destruktiven `:9005`-Replay-Check gegen die 3 eindeutigen `VERIFIED_E2`-Kandidaten + Top-SAT-Zeugen aus (`0` Mainnet-Tx, `0` falsche `E3`-Behauptungen: ehrliche Messung von `net_delta_usd`, `gas_used`, `execution_status` und `patched_control`).
  3. Synchronisiere außerdem die `66e06e9a`-Datei `scripts/ops/run_jetson_cuda_leontief_worker.py` additiv auf Jetson Orin (`or@192.168.178.36:/home/or/shadow1/scripts/ops/`) und verifiziere einen frischen CUDA-13.2-Lauf.
  4. Dokumentiere die exakten Messwerte in `docs/reports/2026-11-28-neon-stage12-e2-parallax-verification.md` und teste mit `pytest tests/test_pkg59_e2_parallax_ptb_verifier.py`.
