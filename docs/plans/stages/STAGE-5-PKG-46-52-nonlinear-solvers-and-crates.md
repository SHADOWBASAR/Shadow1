# Stufe 5 (`PKG-46` & `PKG-52`) — Aktive Nichtlineare Solver-Verdrahtung ($t \to t+1$), Single-Encoder (`ERR-BUS-02`) & 6 Crates

- **Hauptplan-Anker:** [shadow1_full_architecture_master_plan.md (`§29.1–29.2`, `L1338–L1374`)](../../../shadow1_full_architecture_master_plan.md#L1338-L1374)
- **Schemata:** [sbf_v1_priors.schema.json](../../../schemas/sbf_v1_priors.schema.json), [arrow_ipc_5streams.schema.json](../../../schemas/arrow_ipc_5streams.schema.json)
- **Umgebungs-Ebene:** `DEVELOPMENT` (`Shadow1`, `bound_local_crates_count() == 28` strikt gewahrt, `F-27`!)
- **Spezialisten (`1` Slot nacheinander) $\to$ Leiter:**
  - Teil A (Python-Solver & Single-Encoder): `@mathgraph-v2` (`Hydrogen High`) $\to$ `@math-leiter` (`Hydrogen High`)
  - Teil B (Safe-Rust SBF/Arrow-Reader & 6 Crates): `@pkg-rust-v2` (`Neon/Hydrogen High`) $\to$ `@rust-leiter` (`Hydrogen High`)

## 1. Disjunkte Claim-Pfade
- **Teil A:** `src/sui_audit_workflow/nonlinear_graph_engine.py`, `research/quality_atlas/effort_leontief.py`, `research/quality_atlas/atlas.py`, `research/quality_atlas/release_learning.py`, sowie der produktive Aufruf in `edge_memory/sync_unified_multi_graph.py:recompute_leontief_priors_from_graph`
- **Teil B:** `rust_controller/src/{mission_filter,dual_graph,search_planner,result_schema}.rs` + bestehende `crates/{graph-projection,scheduler,search-planner,graph-model,graph-store,evidence-store}/src/lib.rs` (`0` neue Crates!)

## 2. Konkrete Mathematische & Code-Invarianten (`ERR-LEO-01..04` + `ERR-BUS-02/05`)
1. **Kein toter Code (`> 0` Produktions-Caller für alle 5 Solver + `HypergraphTHFProjector`):**
   - Funktionsgranulares `3-Layer Supra-DIIM` ($L_{\text{liq}} \times L_{\text{orc}} \times L_{\text{obj}}$, $\gamma_{\text{crit}} = 0.5114$) über alle `17` Protokolle + `module::fn` (statt flachem `14×14`).
   - `Eisenberg-Noe` Clearing automatisch bei zyklischen SCCs mit $\hat{\rho}(A_{\text{SCC}}) \ge 0.95$.
   - `Sherman-Morrison-Woodbury` (`< 1 ms`) mit `|denom| >= 1e-6`, **`Guard 4` ($\|r\|_\infty \le 10^{-9}$)** und hartem Sparse-CSR-Re-Solve nach spätestens **$M = 16$** Rang-1-Updates.
   - **Dünnbesetztes $O(h \cdot |E|)$ CSR-Max-Plus (`< 2 MB RAM`, `< 3 ms`)** + `RedHerring` Sink-Distanz-Barriere (**striktes Verbot** von dichtem $O(N^3)$-NumPy `acc[:, :, None] + w[None, :, :]`!).
   - `FixedShareDiscountedHedgeCalibrator` (`589fffe` Excess-Mass Weight Floor + `ab6ce80` atomic rollback, Anti-Lookahead `label_time < tick`, Brier-Gate) speist dynamisch $c_i(t+1)$ in $(I - \alpha_t A_t^\top)y_t = c_t$.
2. **Einziger kanonischer Encoder `write_canonical_leontief_sbf_and_arrow()`:** Bedient alle 3 Python-Pfade mit allen 9 Pflichtspalten & `Guard 1..5`; Safe-Rust `mission_filter.rs` liest `.sbf` und `.arrow` zu 100 % nativ (fail-closed `Vec::new()` bei Korruption, `0` JSON-Fallback).
3. **Aktive Rust-Crate-Caller (`ERR-LEO-04`):** Echte produktive Aufrufer für `CsrMatrixF64`, `LeontiefPriorSnapshot`, `TemporalHyperedge`, `PrequentialHedgeCalibrator`, `MapElitesArchive` und `HdcDeduplicator`.

## 3. Abnahme-Gate (`T1 + T2`)
```powershell
C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe -m pytest -q research/quality_atlas/test_effort_leontief.py research/quality_atlas/test_release_learning.py tests/test_nonlinear_graph_engine.py
cargo test --manifest-path rust_controller/Cargo.toml mission_filter dual_graph search_planner -- --nocapture
```
