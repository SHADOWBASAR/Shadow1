# PKG162 — Math/Probability Fixes (unified_math_prob_core)

Datum: 2026-12-29 · Task: PKG162-MATH-PROB-FIXES · Scope: nur
src/sui_audit_workflow/unified_math_prob_core.py +
tests/test_pkg162_math_probability_regressions.py (dieser Report).
Basis-Revision: 56d5a0b3405e8de6d2ace829f735f929f68fa5b6.

## Geschlossene Astra-Befunde

### 1) compute_hodge_1_flow_decomposition — rein sparse
- Potenzen-Solve jetzt ausschließlich über sparse Algebra (scipy
  sparse CSR/CSC/COO, Projekt-Container SparseCsrMatrix, scipy
  LinearOperator) mit scipy lsmr/lsqr (neues kwarg method="lsmr"|"lsqr");
  kein np.linalg.lstsq, keine Dense-Kopie sparse'er Eingaben mehr
  (Regressionstest patcht np.linalg.lstsq und csr_matrix.toarray auf
  raise und läuft eine 2500-Knoten/5000-Kanten-Inzidenz).
- Duplikate werden summiert (csr sum_duplicates; Test mit rohem
  SparseCsrMatrix-Duplikat-Einträgen 2.0+3.0 -> 5.0).
- Interne Solver-Toleranz min(tol,1e-12), weil lsmr/lsqr nur relative
  Stopkriterien haben; die expliziten Guards (Rekonstruktion,
  Orthogonalität, Divergenz, Energieerhaltung) entscheiden fail-closed.
- Konvergenz-Reporting: convergence{istop,iterations,converged,
  normal_eq_residual} + normskalierte Residuen (*_rel) als neue Felder;
  alte Feldnamen (f_grad, f_cycle, *_l2, Energien) unverändert erhalten.
- Gemessener Nullfluss: status "measured_zero", reason
  "zero_energy_measured", alle Energien 0.0, f_grad/f_cycle Nullvektoren,
  Residuen 0.0 (statt früher "missing"). "missing" bleibt reserviert für
  fehlende Beobachtung (f_obs=None, reason "no_observation").

### 2) Eckhardt-Lee-Ensemble-Recall — analytische Randfälle
- recall==1 (perfekter Detektor): ensemble_recall=1.0 analytisch
  (mode analytic_perfect_detector); recall==0-Detektoren fallen aus dem
  gemeinsamen Miss-Produkt heraus (effektive Detektoren gezählt);
  alles Null -> 0.0 (analytic_all_zero_detectors) — vorher crashte
  NormalDist.inv_cdf(0/1) mit ValueError.
- rho->1: analytischer comonotoner Grenzwert max(recall) ab
  1-rho <= 1e-6 (mode analytic_comonotone_limit). Messbar begründet: bei
  rho=0.999999 liefert die 80-Punkt-Gauss-Hermite-Quadratur 0.3624 statt
  Grenzwert 0.4 (Fehler ~0.04, Integrand entartet zur Stufe unterhalb der
  Knotenweite); der analytische Switch ist dort strikt genauer.
- ensemble_size strikt int: bool explizit abgelehnt (True/False), floats
  und Strings ebenso; numbers.Integral (inkl. np.int64) akzeptiert.
- Kanonischer Independence-Fall (0.20 x3, rho=0) unverändert exakt
  (1-0.8^3), quadrature_order/weight_sum/sqrt2-Felder erhalten.

### 3) Copula-Zwei-Zeugen-Gate-B — fail-closed + Tail-Stabilität
- Unbekannte Korrelation: rho_fpr=None ist jetzt der Default und wird
  NICHT implizit als Unabhängigkeit interpretiert. Stattdessen
  konservative Fréchet-Upper-Schranke min(fpr1,fpr2) mit solver
  "conservative_frechet_upper_bound" und rho_fpr_known=False /
  rho_fpr_provenance="unknown_no_provenance_conservative_frechet_upper".
  Kanonisch: joint_fpr=0.1 -> posterior 0.5884 < Gate-B-Schwelle 0.9346
  -> gate_b_passed=False (fail-closed). Der synthetische Demo-Zyklus
  (run_unified_math_prob_cycle) pinnt explizit rho_fpr=0.0.
- 243/260 exakt: bei rho_fpr=0.0 gilt joint_fpr=fpr1*fpr2 und
  posterior = 0.1215/0.13 = 243/260 = 0.93461538... (Test rel=1e-12).
- Direkte gemeinsame obere Tail-Wahrscheinlichkeit: scipy-Pfad berechnet
  P(X>t1,Y>t2) als lower CDF der vorzeichenflippten Variablen bei
  (-t1,-t2) — keine Auslöschung mehr über fpr1+fpr2-1+lower_cdf
  (Tiny-Fall fpr=1e-9/2e-9: joint=3.54e-14 stabil, >> Unabhängigkeits-
  produkt 2e-18, innerhalb Fréchet-Bounds; NumPy-Gauss-Legendre-Fallback
  integriert den Tail ohnehin direkt, Parität rel<1e-3).
- rho=+-1 stabil: analytische Zweige ab 1-rho^2<=1e-12 (min(fpr) bzw.
  max(0,f1+f2-1)), Backends identisch; Frechet-Bounds-Guard bleibt.

## Testergebnisse (Exitcodes, .venv\Scripts\python.exe -m pytest)
- tests/test_pkg162_math_probability_regressions.py (neu, 20 Tests):
  20 passed, exit 0.
- tests/test_pkg150_unified_math_prob.py (alte Math-Suite, 27 Tests):
  26 passed, 1 failed, exit 1 — test_hodge_zero_energy_is_missing_not_
  measured_zero behauptet den alten (laut Befund falschen) Status
  "missing" für gemessenen Nullfluss. Der Test muss im Zuge des
  Befunds auf measured_zero umgestellt werden; außerhalb meines
  Schreibumfangs (Auftrag: nur unified_math_prob_core.py + neue
  Testdatei). Empfehlung an Coordinator: alte Assertion durch
  status=="measured_zero" + Nullenergien ersetzen.
- Angrenzende Consumer (pkg153, pkg154, pkg159_math_graph_matrix,
  pkg161_observation_graph, pkg161_persistent_ucb): 126 passed,
  1 skipped, 1 failed — der pkg154-README-Topologie-Test (IP
  172.191.172.47) scheitert nachweislich vorbestehend (Baseline-Verifik
  via git stash: gleicher Fehler ohne diese Änderungen; unrelated).

## API-Kompatibilität
Alle bisherigen Rückgabefelder bleiben; neu hinzu: solver, iterations,
convergence, *_rel-Residuen (Hodge), mode/effective_detectors (EL),
rho_fpr_known/rho_fpr_provenance (Copula). Signatur-Änderungen: rho_fpr
Default 0.0 -> None (fail-closed; explicit 0.0 identisch zu vorher),
Hodge-Neuzugang method="lsmr"|"lsqr". Exporter-Metriken
(shadow_math_hodge_cycle_energy etc.) unberührt.

Keine Schwellen oder Evidenz erfunden; alle Statusfelder ehrlich.