# PKG162 ALGEBRA-C — Zellulärer Sparse-Sheaf-Laplacian

Datum: 2026-12-29 · Task: PKG162-MATH-PROB-FIXES (Folgeauftrag ALGEBRA-C) ·
Basis-Revision: 56d5a0b3405e8de6d2ace829f735f929f68fa5b6.
Scope: src/sui_audit_workflow/unified_math_prob_core.py (Operatoren) +
edge_memory/live_graph_analytics_and_sheaf_mutator.py (nur angehängte,
reine Artefakt-Funktionen, kein DB-Zugriff) + neue
tests/test_pkg162_sparse_sheaf_laplacian.py + dieser Report.
Kein Commit, kein Deploy, keine neuen Crates, keine Produktivaktivierung.

## Operatoren (unified_math_prob_core.py)

- build_cellular_sheaf_coboundary(vertex_stalk_dims, edges,
  restriction_maps): ECHTE Restriction-Maps R_{u->e}, R_{v->e} pro 1-Zelle;
  delta-Blockzeile [R_{u->e} | -R_{v->e}]; Assembly rein über Triplets
  COO -> CSR (sum_duplicates, sort_indices), kein globales Dense.
- compute_cellular_sheaf_laplacian(..., section_values=None,
  edge_targets=None, tol=1e-9, method="lsmr"|"lsqr"):
  L = delta^T delta als sparse Produkt; Symmetrie-Guard
  (symmetry_residual_rel, fail-closed), nnz/Shape-Reporting.
  - Sekundenkanal: Dirichlet-Energie x^T L x = ||delta x||^2 mit
    Energie-Guard, Kern-Residuum ||L x||/||x||.
  - Kantenkanal: dünnbesetzte Least-Squares-Sektion min ||delta x - y||
    via scipy lsmr/lsqr (interne Toleranz min(tol,1e-12), akzeptiert
    istop 0/1/2 anhand echter Residuen), Inkonsistenz
    ||delta x_hat - y|| inkl. Relativwert und Konvergenz-Reporting.
  - Status ehrlich getrennt: "missing" (keine Beobachtung),
    "measured_zero" (alle gelieferten Kanäle exakt Nullmessung, Energien
    0.0, analytischer Zero-Branch), "ok" (auch bei gemischten Kanälen).
  - Validierungen: Paar-Edges, keine Selbstschleifen, Stalk-Dimensionen,
    endliche Werte.

## Jetson-cuSPARSE-Artefakt (edge_memory/...mutator.py, rein appended)

- build_jetson_cusparse_sheaf_artifact: kanonischer Blob = JSON-Header
  (sortierte Keys) + int32 row offsets + int32 col indices + float64
  values (little-endian, cuSPARSE-CSR-Layout, CUDA-Runtime 13.2
  deklariert) + eingebettete CPU-Referenz (deterministischer RHS,
  erwarteter Matvec); SHA-256-Digest über den Gesamtblob; atomarer
  Schreibpfad (write_jetson_sheaf_artifact, tmpfile+fsync+os.replace).
- verify_jetson_cusparse_sheaf_artifact: Digest-Recheck, Layout-/Schema-
  und Längenprüfung, CSR-Rekonstruktion, CPU-Referenz-Matvec-Vergleich,
  valid-Flag; readback-Vorbereitung für Jetson cuSPARSE.
- compare_jetson_sheaf_readback: ehrlicher Pass/Fail-Vergleich einer
  Jetson-seitigen Matvec gegen die eingebettete CPU-Referenz.
- Fail-closed: jedes Artefakt wird mit activation_status
  "blocked_pending_gate_b" und productive_activation=False erzeugt;
  Verifikation/Readback aktivieren nie.

## Tests (tests/test_pkg162_sparse_sheaf_laplacian.py, 11 Tests)

1. Konstantes Sheaf auf dem Dreieck: Kern = Konstante (L @ 1 = 0),
   Energie [1,2,3] exakt 6 = (x0-x1)^2+(x1-x2)^2+(x0-x2)^2; delta-Zeilen
   x_u - x_v verifiziert.
2. Dim-2-Stalks: Kern = konstante Vektorfelder (2 unabhängige
   Kernvektoren, ein Nicht-Kern-Vektor negativ getestet).
3. Echte nicht-identische Restriction-Maps (Skalierung 3, gemischte
   0.5/0.5-Zeile) gegen handgerechnete delta x Erwartung.
4. Inkonsistenz: y=[1,0,0] ist keine globale Sektion, Inkonsistenz > 0
   und identisch zur unabhängigen Dense-lstsq-Referenz; konsistentes y
   (delta@[1,2,3]) gibt Inkonsistenz 0; lsqr-Backend-Parität.
5. measured_zero/missing strikt getrennt; Null-Sektion + Nichtnull-Targets
   bleibt "ok" mit section_energy 0.
6. Sparse-Grossform: 2500 Knoten x 3 Stalk-Dims, 4499 Kanten,
   monkeygepatchte csr.toarray/np.linalg.lstsq (dense Pfad wirft),
   laplacian_nnz < 300k vs. 56M dense, Energie = ||delta x||^2 direkt.
7. Artefakt: deterministische Generation (identischer Digest/Blob bei
   Wiederholung), cuSPARSE-Metadaten, blocked_pending_gate_b, eingebettete
   CPU-Referenz stimmt mit L @ rhs überein.
8. Verify + atomarer File-Roundtrip (Digest stabil), Jetson-Readback:
   exakte CPU-Matvec passt, manipuliertes Ergebnis scheitert.
9. Digest-Mismatch: korrumpiertes Byte, abgeschnittener Blob,
   falscher Digest -> valid=False bzw. parse_error.

## Testergebnisse (Exitcodes)

- tests/test_pkg162_sparse_sheaf_laplacian.py: 11 passed, exit 0.
- Math-Suiten gesamt (pkg162_math x2, pkg150, pkg159_math_graph_matrix,
  pkg63, pkg136, pkg66): 113 passed, 2 failed — pkg66
  test_scan_all_move_targets_nested_depth3_and_live_skry_cap scheitert
  nachweislich vorbestehend (Baseline via git stash identisch; Live-Skry-
  Cap-Umgebungstest, unrelated). Der pkg136-Fehler aus dem
  Kombinationslauf war nicht isoliert reproduzierbar: pkg136-Gesamtsuite
  mit meinen Änderungen 4/4 grün (Suite-Reihenfolgen-Effekt im
  Sammellauf).
- pkg154-README-Topologie-Fehler bleibt vorbestehend (siehe PKG162-Mathe-
  Report), außerhalb dieses Scopes.

Keine Schwellen/Evidenz erfunden; E1/E2/E3 strikt getrennt,
full_loop_accepted=false, keine Produktivaktivierung vor Gate-B.
