# Stufe 15 (`PKG-65`, `PKG-66`, `PKG-67`): GCP-First Vollbetrieb — `Knowdit` (`exit=101`-Fix) + `Skry` + `Leontief/kNN` + Domänenwissen $\to$ Aktive Handlung (`Movy` auf allen 17 Protokollen) & `SplitCoins`/`coin::zero`-PTB-Verifikation (`:9005`)

- **Primärknoten:** **GCP `shadow-control` (`94 GiB` RAM, `58 GiB` frei, `12 vCPUs`, `:9002/:9005`)**, flankiert von Azure (`40.90.237.97`), Jetson Orin (`192.168.178.36` CUDA `13.2`) und OpenClaw (`:18790`).
- **Schutzgesetze (`F-27`/`F-28` & SonarQube `0`-Issues):** `28` lokale Crates + `pub mod monitor;` bewahren; `0` `swarm(action="kill")`; **niemals** literales Broadcast-Token posten; `0` DB-Resets; `0` Mainnet-Tx (strikt lokale defensive Simulation auf `localhost:9005`); SonarQube PR `#3` bleibt strikt auf **`0` Issues** (`0` `S8786`, `0` `S1313`, `0` `S5443`, `0` `S8495`, `0` `S3516`, `0` `S2068`).

---

## Live-Diagnose-Befunde auf GCP `shadow-control` (Basis für Stufe 15)

1. **`arm=Knowdit_Semantics` `process_exit=101` im GCP-Controller-Log:** `Knowdit_Semantics` schlug auf `Wormhole::bytes::push_u32_be` mit `exit=101` fehl, und `StaticDatalogFactNode` / `FLAGS_MODULE` standen in Neo4j & ArcadeDB noch auf `0`, weil `knowdit_facts.json` + `skry_movescanner_gate_status.json` im Orchestrator-Zyklus noch nicht über die 17 Protokolle erzeugt wurden.
2. **Fehlende Rückkopplung `Graph-Analytik (Katz-Leontief + 15 kNN + 20 Attack-Paths) + Knowdit + Domänenwissen -> Handlung (Missionsselektion & Movy-17-Rotation auf GCP)`:** `graph_analytics_summary.json` (`33,9 KB` auf GCP) berechnet bereits `#1 typus::vault`, `#2 suilend::lending_market`, `#3 aftermath::pool`, `#4 wormhole_bridge::state`, `#5 kriya::spot_dex`, wird aber weder im Rust-Missionsselektor noch in der GCP-`Movy`-Worker-Rotation für die neu hydrierten Protokolle (`typus`, `kriya`, `bluefin`, `flowx`, `haedal`, `volo`, `nemo`) konsumiert!
3. **`:9005` `InvalidUsageOfPureArg` bei `Coin<T>`/`Balance<T>`:** In `verify_e2_ptb_on_parallax_9005.py` scheiterten `DeepBook_v3::clob::swap_exact_quote_for_base` und weitere Kandidaten an `InvalidUsageOfPureArg`, weil `Coin<0x2::sui::SUI>` per `SplitCoins(GasCoin, [Pure(amount)])` und `Coin<Other>`/`Balance<T>` per `0x2::coin::zero<T>()` / `0x2::balance::zero<T>()` in `cmd[0]` konstruiert werden müssen.

---

## Disjunkte 1-Slot-Claims

1. **Slot 15A (`@neon-s15-knowdit-rust`, `gemini-4-neon-high`):**
   - `rust_controller/src/main.rs`, `rust_controller/src/vm_execution_bridge.rs`, `rust_controller/src/mission_filter.rs`, `rust_controller/tests/pkg65_knowdit_and_graph_action_loop.rs`, `docs/memory/members/neon-s15-knowdit-rust.json`.
2. **Slot 15B (`@neon-s15-gcp-orch`, `gemini-4-neon-high` + `@hydro-s15-py-test`, `gemini-4-hydrogen-medium`):**
   - `scripts/knowdit_rex_ityfuzz_graph_engine.py`, `scripts/movy_dual_solver_sync_orchestrator.py`, `edge_memory/live_graph_analytics_and_sheaf_mutator.py`, `tests/test_pkg66_knowdit_skry_movy17_gcp_loop.py`, `docs/memory/members/neon-s15-gcp-orch.json`, `docs/memory/members/hydro-s15-py-test.json`.
3. **Slot 15C (`@neon-s15-splitcoin-ptb`, `gemini-4-neon-medium`):**
   - `scripts/ops/verify_e2_ptb_on_parallax_9005.py`, `tests/test_pkg59_e2_parallax_ptb_verifier.py`, `docs/memory/members/neon-s15-splitcoin-ptb.json`.
