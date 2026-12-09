# Stufe 14 (`PKG-62`, `PKG-63`, `PKG-64`): Abschluss `@revela-movy-linux-28` (`atlas_eff_prior` + `Slice D` + Linux `movy`), Aktive Graph-Analytik & Knoten/Kanten-Wachstum (`Neo4j`/`ArcadeDB`/`Kùzu`/`DuckPGQ`) & On-Chain-Bytecode-PTB-Auflösung (`:9005`)

- **Modell-Routing:** `Neon` (`gemini-4-neon-high` / `gemini-4-neon-medium`) + `Hydrogen` (`gemini-4-hydrogen-medium`) + `OpenClaw :18790`.
- **Schutzgesetze (`F-27`/`F-28` & `E1–E3`):** `28` lokale Crates + `pub mod monitor;` bewahren; `0` `swarm(action="kill")`; **niemals** literales Broadcast-Token schreiben; `0` DB-Resets; `0` Mainnet-Tx; `0` SonarQube-Issues (`0` `S8786`, `0` `S1313`, `0` `S5443`, `0` `S8495`, `0` `S3516`).

---

## Disjunkte 1-Slot-Claims

### 1. Slot 14A (`PKG-62` — Abschluss der offenen `@revela-movy-linux-28`-Punkte `#529`): `@neon-ober-movy-prior-28` (`gemini-4-neon-high`)
- **Exklusiver Datei-Claim:**
  - `rust_controller/src/main.rs`
  - `rust_controller/src/mission_filter.rs`
  - `rust_controller/tests/pkg62_leontief_prior_and_slice_d.rs`
  - `docs/memory/members/neon-ober-movy-prior-28.json`
- **Aufgaben:**
  1. **`atlas_eff_prior` Live-SBF-Bindung:** Behebe in `mission_filter.rs` / `main.rs`, dass `[CallGraphReachability]` `atlas_eff_prior=0.0500` loggt, obwohl `.sbf` für `doc_key=cetus-clmm` (`0.196528`), `deepbook-v3` (`0.2000`), `suilend` (`0.19692`), `scallop` (`0.195698`), `navi-prime` (`0.195152`) echte Leontief-Priors trägt (Protocol-Level Fallback über `normalize_leontief_doc_key`, wenn `module_fn` im `.sbf` nur den repräsentativen Einstieg enthält!).
  2. **`Parallel Slice D` (`repo_export_or_revela exit=101`):** Finde in `main.rs` (`repo_export_or_revela`), warum `revela` bzw. `movy` mit Rust-Panic `exit=101` in `10ms` abbricht (z. B. Übergabe eines Verzeichnisses/ ungültigen Flags an `revela -b` statt einzelner `.mv`-Datei oder fehlender Args), und behebe den Aufruf sauber (`exit=0` bzw. strukturierter Skip ohne Panic).

### 2. Slot 14B (`PKG-63` — Live Graph-Funktionen & Neue Knoten/Kanten in Neo4j, ArcadeDB, Kùzu & DuckPGQ): `@neon-ober-graph-fn-28` (`gemini-4-neon-high` + `@hydro-sub-graph-test-28`)
- **Exklusiver Datei-Claim:**
  - `edge_memory/live_graph_analytics_and_sheaf_mutator.py`
  - `scripts/movy_dual_solver_sync_orchestrator.py`
  - `tests/test_pkg63_live_graph_analytics_and_nodes_edges.py`
  - `docs/memory/members/neon-ober-graph-fn-28.json`
  - `docs/memory/members/hydro-sub-graph-test-28.json`
- **Aufgaben:**
  1. Schreibe `edge_memory/live_graph_analytics_and_sheaf_mutator.py` (100 % SonarQube-clean!), das aus `sheaf_tension_hotspots.json`, `leontief_atlas_priors.arrow`/`.sbf`, `knowdit`/`skry` und `oracles/shadow_oracle_*.move` **echte neue Knoten & Kanten** (`ProtocolModuleNode`, `RecombinedOracleNode`, `StaticFactNode`; Kanten `SHEAF_TENSION`, `LEONTIEF_CONTAGION`, `GUARDS_TARGET`, `STATIC_CALLS`) idempotent per `MERGE` in **Neo4j (`:7687`)**, **ArcadeDB (`:2480` HTTP Cypher `shadow_l3_graph`)**, **Kùzu L2** und **DuckPGQ** einspeist!
  2. Berechne 4 echte Graph-Analytik-Funktionen: (a) **Katz-Leontief Contagion Centrality**, (b) **Multi-Hop FlashLoan -> Oracle -> Pool Shortest Attack Paths**, (c) **Weakly Connected Contagion Components + Bridge-Articulation**, (d) **kNN HDC/Feature Defect-Transfer** von `VERIFIED_E2`/`Group-1` auf Nachbarfunktionen, und emittiere atomar `<ipc_dir>/graph_analytics_summary.json`.
  3. Verdrahte den Pass direkt in `scripts/movy_dual_solver_sync_orchestrator.py` (`run_single_pass()`).

### 3. Slot 14C (`PKG-64` — On-Chain `:9005` Bytecode-Modul-Auflösung, Hydrierte Pool-Objekte & Lockfile-SCA-Fix): `@neon-ober-ptb-exec-28` (`gemini-4-neon-medium`)
- **Exklusiver Datei-Claim:**
  - `scripts/ops/verify_e2_ptb_on_parallax_9005.py`
  - `tests/test_pkg59_e2_parallax_ptb_verifier.py`
  - `external_frameworks/sui-lending-protocol/pnpm-lock.yaml`
  - `docs/memory/members/neon-ober-ptb-exec-28.json`
- **Aufgaben:**
  1. Erweitere `verify_e2_ptb_on_parallax_9005.py` (0 SonarQube-Issues!), sodass aus `:9005` `GetObject` (`Package.modules` `.mv`-Bytecode-Map!) die real auf On-Chain-Paketen existierenden Modulnamen & Identifier geprüft werden (`DeepBook v3` `0x2c8d603b...` statt `0xdee9`, `Pyth` `0x8d97f1cd...` vs `0x04e20ddf...`), reale hydrierte `SharedObject`-Pools aus `<ipc_dir>/movy_objects_*.json` geladen werden und `cmd[0] -> cmd[1]` strikt modulgleiche Struct-Typen (`clob_v2::Pool` != `clob::Pool`) bindet!
  2. Entferne die verbleibende Referenz auf `fs@0.0.1-security` aus `external_frameworks/sui-lending-protocol/pnpm-lock.yaml` (`MAL-2025-21003`).
