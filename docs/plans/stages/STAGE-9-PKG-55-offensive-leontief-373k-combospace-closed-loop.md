# STAGE 9 (`PKG-55`): Offensiver `373.248`-Multi-Tier-Defektraum, Hebbian-Sheaf-Leontief & Autonome Invarianten-Neukombination

- **Zuständiger Oberagent:** `@ober-leontief-373k-28` $\to$ `@coordinator`
- **Hauptplan-Anker:** `shadow1_full_architecture_master_plan.md` `§33`
- **Exklusiver Datei-Claim (1-Writer):**
  - `src/sui_audit_workflow/combinatorics_engine.py`
  - `src/sui_audit_workflow/nonlinear_graph_engine.py`
  - `research/quality_atlas/effort_leontief.py`
  - `rust_controller/src/invariant_synthesizer.rs`
  - `tests/test_pkg55_373k_closed_loop_recombination.py` *(neu)*

## Ist-Befund (verifiziert am `28.11.2026`)
1. `leontief_atlas_priors.{sbf,arrow}` liefert `17` Protokoll-Zeilen, und Commit `ea02ef4b` hat `Three-Factor Hebbian Plasticity` sowie `Cellular Sheaf Laplacian` ergänzt.
2. Wenn ein Fuzzer-/Solver-Lauf stagniert (`0` Crashes, `abort_rate > 0.95` oder `IG/s < 1e-4`), rotiert `StrategyPivotGuard` bisher nur Movy-CLI-Flags (`3` Pivots heute Nacht), zieht aber noch **keine systematisch neuen Multi-Defekt-/Cross-Protokoll-Invarianten** aus dem `373.248`-Suchraum (`30` Klassen / `4.096` HDC-Signaturen × `796` Pareto-Triples × `489` Combos).

## Konkrete Aufgaben
1. **Deterministischer `373.248`-Multi-Tier-Kandidaten-Generator (`T1 -> T2 -> T3`):**
   - Verbinde in `combinatorics_engine.py` die realen Domänenwissensquellen (`1.188` Group-1 Findings, `20` Group-2 Templates, `16` Group-3 Paare, `796` Pareto-Triples, `485/489` Combos, `30` Klassen, `4.096`-Bit HDC) zu einem zustandsbehafteten Generator über den `373.248`-Raum, der bereits als `FALSIFIED` widerlegte Zellen auslässt (`UNPROVEN != FALSIFIED`) und unbesuchte, im Call-/SharedObject-Graphen erreichbare Kombinationen priorisiert.
2. **Offensive Leontief + Hebbian + Cellular Sheaf Rückkopplung (`t -> t+1`):**
   - Nutze `search_web` (aktuelle arXiv-Literatur zu Cellular Sheaf Laplacians / Sparse Input-Output Contagion / DeFi Invariant Synthesis), verifiziere die numerischen Guards (`Guard 1..5`, `math.isclose` statt Float-`==` für Sonar `S1244`) in `nonlinear_graph_engine.py` & `effort_leontief.py` und erzeuge funktionsgranulare + protokollübergreifende Spannungs-Scores (Kohomologie-Residuum an Modul-Übergängen wie `Decimals`, `FlashLoan-Receipt`, `Oracle-Timestamp`, `Version-Skew`).
3. **Geschlossene Invarianten-Neukombination in `invariant_synthesizer.rs`:**
   - Konsumiere Stagnations-/Pivot-Signale und Sheaf-/Leontief-Top-Kanten in `invariant_synthesizer.rs`, sodass bei ausbleibendem Erfolg automatisch die nächste ungetestete Multi-Tier-Invarianten-Kombination als Move-Oracle (`shadow_oracle_<slug>.move`) **und** geerdete `QF_BV256`-SMT-Formel generiert wird.

## Abnahme-Gate
- `pytest tests/test_pkg55_373k_closed_loop_recombination.py research/quality_atlas/test_effort_leontief.py tests/test_nonlinear_graph_engine.py -q` grün.
- `cargo test --manifest-path rust_controller/Cargo.toml --lib --locked` grün (`bound_local_crates_count() == 28` gewahrt).
- `0` SonarQube-Findings (`S1244`, `S8707`, `S2612`).
