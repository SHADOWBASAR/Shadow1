# PKG-162 R1 — Evidence-Producer Closure (Kurzreport)

**Task:** PKG162-R1-EVIDENCE-PRODUCER-CLOSURE (Coordinator, 2026-12-29, nach Astra-
Schlussreview manifest `c861fe780d3b58831a5d7ad046e538284db255ed4f4a5fcb736d2eb69334887c`,
15/15 pre/post hash match, Freeze für R1–R4 freigegeben).

## Befunde und Fixes (nur `scripts/movy_dual_solver_sync_orchestrator.py`)

1. **SMT2-Race-Producer** (`extract_movy_traces_to_smt2_and_race`, ehem. :11876–11890):
   setzte `E2_TECHNICAL` für JEDE SAT-Race (single z3-SAT/cvc5-UNSAT ebenso wie
   dual same-family SAT) und fabrizierte bei keinem SAT-Family-Treffer den Fallback
   `["z3","cvc5"]`. Fix: **E1-Kandidat** in allen Fällen; `frameworks` nur die
   real gemeldeten SAT-Familien (kein Fallback); Detector-Label
   `SMT_RACE_*_E1_CANDIDATE`; Summary dokumentiert die Begründung (gleiche
   Solver-Familie, kein orthogonaler Zeuge, kein gebundener :9006
   Patched-Control-Readback). E1-Datenfluss zum Knowledge Writer bleibt vollständig
   aktiv. Der im Review ohne Caller beobachtete Helper-Zweitfund wurde NICHT als
   Live-Vorfall behauptet — die tatsächlich verdrahtete Kette
   (`run_single_pass -> run_parallel_orthogonal_scans`) ist über den Collector-Fix
   abgedeckt.
2. **Orthogonal-Scan-Collector** (`_collect_orthogonal_scan_findings`, ehem.
   :12491–12501): `COUNTEREXAMPLE_FOUND` des sui-provers wurde als `E2_TECHNICAL`
   an den Knowledge Writer gefüttert. Fix: **E1** — Single-Family-Verifier-Signal
   ohne orthogonalen Zeugen und ohne provenienzgebundenen Readback.
3. **Helper-Default** (`_build_leontief_finding_record`, ehem. :10706): Default-Tier
   war `E2_TECHNICAL`. Fix: Default **E1** (fail-closed); E2 nennt nur noch der
   kanonische Gate-Zweig (`e2_confirmed`, der durch die 18 P0-Releases-Regressionen
   als permanent fail-closed bewiesen ist). Kein globales Text-Replace historischer
   E2-Strings, kein Dictionary/Bool/64Hex-Schema als Authority.

**Sink-Disjunktion:** `feed_new_findings_to_leontief_priors` → edge_memory-Ingest
(Knowledge Writer) wurde NICHT angefasst; R1 fixiert ausschließlich die Producer im
Orchestrator.

## Tests (NEU `tests/test_pkg162_r1_evidence_producers.py`, 8 Tests)

- Single-SAT (z3 SAT / cvc5 UNSAT) → E1, frameworks `["z3"]`, kein E2.
- Dual same-family SAT → E1, frameworks beide real.
- cvc5-ERROR → kein fabrizierter `["z3","cvc5"]`-Fallback.
- UNSAT/UNSAT → kein Finding; E1-Fluss bei SAT unverändert.
- Realer verdrahteter Collector: sui-prover Counterexample → E1, frameworks
  `["sui_prover"]`; sauberes Prover-Ergebnis → kein Counterexample-Finding.
- Helper-Default (leerer Tier) → E1.
- Source-Vertrag: exakt EINE verbleibende `E2_TECHNICAL`-Producer-Stelle im
  Orchestrator = der fail-closed kanonische Gate-Zweig (`e2_confirmed`).

## Verifikation (echte Pytest-RCs, nativ lokal)

| Suite | Ergebnis | RC |
|---|---|---|
| tests/test_pkg162_r1_evidence_producers.py (neu) | 8 passed | 0 |
| tests/test_pkg162_orchestrator_release_regressions.py (18 P0, bewahrt) + tests/test_v21_movy_hydration_and_parallax_ports.py | 43 passed | 0 |
| tests/test_movy_process_supervision.py (105, bewahrt) | 105 passed | 0 |
| tests/test_pkg160_orchestrator_hydration_and_oracle.py + tests/test_pkg161_warm_ram_roles.py | 79 passed | 0 |

## SHA256 (Working Copy)

- `scripts/movy_dual_solver_sync_orchestrator.py`: `A0FCC3A51641B53C5A64684C055FA09F7246406083DAEB7EF7BD470293028ECD`
- `tests/test_pkg162_r1_evidence_producers.py`: `5E57B16A6FD61614C4A96F10E5618B941551965EDA451D1A4C6F69407DD2D18A`
- `docs/reports/2026-12-29-pkg162-r1-evidence-producers.md`: `75EBF7D11ABB28C904D3CE2059E975DFB75ACF3CEC753FFCBAE2FC69A48AF4BC` (vor diesem Hash-Update)
- Vorher (C24FD39A…) → Nachher: Producer-Demotion, Helper-Default, keine weiteren
  Orchestrator-Änderungen.

## Grenzen / Offen

- Fremd-Worker-Adoption-Edge (Anchor vs. injiziertes `--graphql-deployment`):
  als bekanntes **P1** erhalten, NICHT nebenbei behoben.
- Kein Cargo/Deploy/Commit/Push; keine edge/Rust/CI-Änderungen; lokale Source wird
  vom Coordinator nach VM2 kopiert; nativer Movy-Parser (dawn-dune) separat.
