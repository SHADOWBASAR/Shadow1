# Leontief-Zusatz: lokale Ausführung und Produktionslücke

2026-11-23 · `feat/movy-01-06-integration` · Testcommit `4c8d781`

## Ausgeführt

`NonlinearGraphEngine.compute_leontief_contagion()` bildet `A[target,source]`, prüft `rho(A)<1`, löst `(I-A)L=I` und liefert ausschließlich `scenario_only`-Metriken (`src/sui_audit_workflow/nonlinear_graph_engine.py:146–191`). Das Modell ist eine Szenarioannahme, kein Nachweis eines Mainnet-Schadens oder eines Verifier-Befunds.

- `.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests\test_pkg24_semantic_loop_leontief_and_otel.py -k leontief` → **11 passed**, Exit 0; enthält Inversion, 14 Zielnamen und Instabilitätsgrenze.
- `.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests\test_leontief_synthetic_scenario_20261123.py` → **6 passed**, Exit 0; eigene Zwei-Knoten-Zyklus-/Nullkanten-/Nichtendlich-/Instabilitätsregression, Commit `4c8d781`. Direkter synthetischer Aufruf: L = `[[1.08695652,0.43478261],[0.21739130,1.08695652]]`, Spektralradius ≈ `0.2828427`. Keine Projektstores/Cloud.
- Der erste Aufruf mit dem globalen `python` scheiterte an fehlendem `numpy` (Exit 1); der ausgewiesene Testlauf nutzt die dokumentierte Projekt-venv. Kein globales Paket installiert.

## Writer → Leser → Wirkung

- Der echte Orchestrator ruft in `scripts/shadow_movy_l0_l9_engine.py:3251–3289` **`compute_loop_amplification_centrality()`** und `simulate_insolvency_propagation()` auf, nicht `compute_leontief_contagion()`.
- In `:3458–3500` wird daraus `pool_boost_factors` → `bundle["nonlinear_boost_factor"]` → `function_scores`/`movy_control` (siehe `:3028–3083`). Das ist die **andere** Zyklus-/Cascade-Metrik.
- Eine Suche nach `leontief_impact`/`leontief_matrix` in Controller, Orchestrator und Sync fand **keinen produktiven Leser**. Das Inversmodell hat lokale Tests, aber keine belegte Wirkung auf die nächste Auswahl; keine VM-Abnahme behauptet.
- `src/sui_audit_workflow/nonlinear_graph_engine.py` und `scripts/shadow_movy_l0_l9_engine.py` sind bereits fremd-dirty. Deshalb wurden weder deren Hunks überschrieben noch Szenarioscores ungeprüft in den produktiven Reward integriert. Ein eigener disjunkter Claim mit einem echten Caller und adversarialen Stabilitäts-/Zero-Edge-Tests ist vor der Integration nötig.

**Evidenzstatus:** E1-Szenario, Reward 0, kein E2/E3. `full_loop_accepted=false` bleibt unverändert.
