# PKG162 JETSON-CUDA-PERFORMANCE — Leontief-Worker nach Astra-ADR

Datum: 2026-12-29 · Task: PKG162-MATH-PROB-FIXES (Folgeauftrag JETSON-CUDA-
PERFORMANCE) · Basis-Revision: 56d5a0b3405e8de6d2ace829f735f929f68fa5b6.
Scope: scripts/ops/run_jetson_cuda_leontief_worker.py +
tests/test_pkg162_jetson_cuda_perf.py + dieser Report. Kein Commit, kein
Deploy, kein produktiver Timer-/Service-Restart, keine Performancefreigabe.

## Umgesetzte ADR-Anforderungen

1. D2H reduziert (GPU-Reduktionen statt Vektorkopie): Der CUDA-Kern
   ersetzt die fruehere pro-Iteration-Uebertragung des GESAMTEN
   N-Vektors (n*8 Byte, cudaMemcpy h_diff <- d_diff) durch den neuen
   Kernel vec_add_diff_reduce, der x_new schreibt UND die L1-/Linf-
   Residuen per Warp/Block-Reduktion (__shfl_down_sync, zweistufig)
   auf GPU berechnet. Pro Iteration gehen nur grid*16 Byte
   Block-Skalare an den Host (17 Knoten: 16 statt 136 Byte; n=50000:
   3136 statt 400000 Byte); die Skalierung (d_scale/c_scale) bleibt
   semantisch identisch, die Konvergenzkriterien sind unveraendert.
2. CSR/Workspace/Streams/Events/Deskriptoren wiederverwendet: Alle
   Device-Buffer (CSR, Vektoren, Block-Reduktionsarrays) werden EINMAL
   pro Solve allokiert; cuSPARSE-Matrix/Vektor-Deskriptoren einmal
   erzeugt; EIN Workspace-Puffer (max der beiden SpMV-BufferSizes) fuer
   alle SpMV-Aufrufe; EIN nicht-Default-Stream (cudaStreamCreate +
   cusparseSetStream) traegt alle Kernel, SpMVs, Kopien und Events;
   beide Events werden über alle Phasen wiederverwendet.
3. Alle CUDA/cuSPARSE-Fehlerpfade geprueft: Makros CUDA_CHECK,
   CUSPARSE_CHECK und KERNEL_CHECK (cudaGetLastError nach jedem Launch)
   pruefen jede cudaMalloc/cudaMemcpyAsync/cudaStreamSynchronize/
   cudaEvent*/cusparse*-Operation mit distinkten stats->status-Codes
   (-2..-22) und fail-closed Cleanup (null-guarded, vollstaendig);
   Rueckgabe stats->status, Python-Seite wirft wie bisher bei rc!=0.
4. CPU-Pariataet/Residuen: solve_cpu_leontief_csr bleibt semantikgleich
   (Identitaet zuvor/nachher, Test gegen dense np.linalg.solve);
   Telemetrie praesentiert Residuen unverändert (hier CPU-Lauf:
   primal/adjoint res_l1 = 0.0 <= 1e-9).
5. JetPack/L4T/driver/toolkit/SM/Librarymanifest:
   collect_jetson_environment_manifest() liefert ehrliche Sonden
   (l4t_release /etc/nv_tegra_release, jetpack, cuda_driver
   /proc/driver/nvidia/version + nvidia-smi, cuda_toolkit nvcc
   --version, sm_compute_capability + gpu_name via nvidia-smi,
   cusparse_library Pfad); NICHT verfuegbare Sonden werden als
   "unavailable" gemeldet, nie geraten — auf diesem Windows-Host alle
   L4T/JetPack-Sonden ehrlich "unavailable".
6. p50/p95/p99 + RAM + gleicher Snapshot: --benchmark-repeats (Default
   7, >=2 erzwungen) misst Perzentile (Lineare Interpolation) über
   Wiederholungslaefe auf dem IDENTISCHEN CSR-Snapshot plus
   host_peak_ram_mb (ru_maxrss, sonst psutil-RSS, sonst None) und
   D2H-Bilanz (optimized vs legacy). KEINE absolute Latenzbehauptung:
   absolute_latency_claim="none_no_jetson_readback",
   performance_release="blocked_no_jetson_readback" — Freigabe nur nach
   echtem Jetson-Readback (die fruehere 9.5ms-Aussage wird NICHT
   erneuert; der einzige gemessene Wert hier ist ein CPU-Beispiel:
   p50 primal ~0.33ms @ n=17, nur als Telemetriebeispiel, keine
   GPU-Aussage).
7. Keine dichte NxN-Sheaf: Sheaf-Diffusion bleibt vektor-basiert auf
   CSR (nnz-Speicher), explizit als sheaf_memory dokumentiert.
8. Nullraum/Gauge explizit: Telemetrie-Feld nullspace_gauge mit
   Guard-1-rho_hat, Aussage "trivial {0}" (rho(alpha*A) < 1-1e-10 =>
   (I-alpha*A) und Adjoint invertierbar, eindeutige Loesung, keine
   Gauge-Freiheit), Sheaf-Fixpunkte null(I-alpha*A)={0}, numerisch
   getestet (Null-RHS => exakt Nullloesung).
9. 16D LinUCB vorerst CPU (linucb_16d_device="cpu_no_gpu_activation"),
   U256/SMT exakt und nicht offloaded (u256_smt_mode=
   "exact_unoffloaded"), FP64 nur E1-Lane (fp64_lane=
   "e1_leontief_only").
10. Struktur-Kompatibilitaet: CudaSolverStats-Layout und alle
    Python-APIs (solve_cuda_leontief, solve_cpu_leontief_csr,
    select_solver_tier, Guards, SBF/Arrow-Writer, canonical export
    contract) unveraendert; neues CLI-Flag --benchmark-repeats und neue
    Telemetriefelder sind additiv.

## Testergebnisse (Exitcodes, .venv python -m pytest)

- tests/test_pkg162_jetson_cuda_perf.py (neu, 12 Tests): 12 passed,
  exit 0. Deckt: Kernelquell-Audit (kein h_diff-Vektorkopfpfad, Block-
  Reduktion, Stream/Workspace/Event-Wiederverwendung, vollstaendige
  Fehlerpruefung inkl. Cleanup-Nullguards), CPU-Paritaet gegen dense
  Referenz, Null-RHS-Gaugetest, Perzentil-Helfer mit bekannten Werten,
  ehrliches Manifest, End-to-End-Pipeline mit synthetischem kanonischen
  Arrow-Export (Percentile n=3, blocked release, D2H-Bilanz 16 vs
  136 Byte, JSON-Roundtrip), Benchmark-aus-Satz = keine Percentile-
  Behauptung, Tier-Vertrag unveraendert.
- Bestehende Worker-Suiten (pkg56_jetson_gpu_offload,
  pkg157_jetson_generation, leontief_spa_bilevel_guards,
  pkg75_jetson_warp_and_allowlist) + neue Suite: 41 passed, exit 0
  (Baseline vor Aenderung: 24 passed, exit 0).
- test_pkg159_framework_wiring (liest Worker-Quelltext): 20 passed,
  exit 0.

## Offen / ehrlich blockiert

- Der neue CUDA-Kern kann auf diesem Windows-Host NICHT kompiliert/
  ausgefuehrt werden (kein nvcc, keine CUDA-Runtime): Kernel-Verifikation
  erfolgt per Quell-Audit + Test; die numerische Verifikation der
  Block-Reduktion und der Fehlerpfade auf echter Hardware bleibt an den
  Jetson-Readback gebunden (performance_release blocked,
  E3=0, full_loop_accepted=false). Kein produktiver Timer- oder
  Service-Restart veranlasst.

Keine Schwellen/Evidenz erfunden; keine Performancefreigabe ohne
echten Jetson-Readback.
## Nachtrag: ASTRA-JETSON-NVCC-P0 (2026-12-29, Review-Runde 3)

Befund: Die CUDA_CHECK/CUSPARSE_CHECK-Makros sprangen per goto cleanup,
BEVOR die Funktionsskalare (int block/grid, size_t block_bytes,
beta_zero, Buffer-Sizes, max_buf, Normen/Skalen, it, res_l1/res_linf,
ms_primal/ms_adjoint/ms_sheaf) initialisiert waren — nvcc kompiliert die
Unit als C++, wo ein goto die Initialisierung einer am Label lebenden
Variable nicht überspringen darf. Zusätzlich fehlte die schließende
Klammer von extern "C" (vom Refactoring versehentlich entfernt, vom
Quell-Audit nicht abgedeckt).

Fix: Alle Funktions-Deklarationen werden jetzt VOR dem ersten
goto-fähigen Makro initialisiert (Block mit Kommentar
ASTRA-JETSON-NVCC-P0); die späteren Vorkommen sind reine Zuweisungen;
Loop-lokale double* tmp bleiben loop-lokal (am Label nicht lebendig);
extern-"C"-Klammer ergänzt. Neuer Audit-Test
test_cuda_scalars_are_declared_once_before_first_goto_path verlangt:
jede Funktionsskalar-Deklaration exakt einmal und vor dem ersten
geprüften Aufruf, Zuweisungs- statt Deklarationsform später, tmp
loop-lokal.

Echter nvcc-Compile AUF DEM JETSON (kein CPU-Pytest-Ersatz):
- Transfer des extrahierten CUDA_KERNEL_SOURCE nach
  or@192.168.178.36:/tmp (SSH BatchMode; Host laut
  sync_jetson_leontief_cross_node-Default), Compile mit
  /usr/local/cuda-13.2/bin/nvcc (V13.2.86) -O3 -shared -Xcompiler
  -fPIC -lcudart -lcusparse -> NVCC_EXIT_CODE=0, keine Fehler. Der
  erste Versuch scheiterte noch an der fehlenden extern-"C"-Klammer
  ("expected a }") — ehrlich dokumentiert, gefixt, erneut compiliert.
- Echter Run + CPU-Parität auf dem Jetson (ctypes-Harness, n=512,
  nnz=1536, alpha=0.85, tol=1e-9, sheaf 10 Steps gamma 0.15):
  rc=0, status=0, Iterationen 16/16, primal_res_l1=3.35e-10,
  primal_res_linf=3.41e-10, adjoint_res_l1=3.31e-10,
  adjoint_res_linf=3.37e-10 (alle <= 1e-9), CPU-Paritaet
  max|diff| = 1.1e-16 (x), 2.2e-16 (y), 1.1e-16 (sheaf) —
  RUN_PARITY_OK True. Gemessene Zeiten (77.9/2.5/0.8 ms, Einzellauf
  inkl. Erstinitialisierung) sind NUR Lesart-Beleg des Compile+Run,
  KEINE Performancefreigabe und keine p50/p95/p99-Aussage (dafuer
  gelten weiterhin die benchmark-repeats).
- Jetson-/tmp-Artefakte nach dem Lauf entfernt (CLEANED); kein
  produktiver Timer-/Service-Restart, kein Commit.

Exitcodes nach P0: tests/test_pkg162_jetson_cuda_perf.py 13 passed /
exit 0; Kombination (neu + pkg56 + pkg157 + leontief_spa_bilevel +
pkg75 + pkg159_framework_wiring) 61 passed / 1 failed — der Fehler
test_pkg157_jetson_generation::test_explicit_canonical_handoff_...
scheitert nachweislich identisch mit gestashtem Worker-File
(Baseline-Verifikation), ist also durch parallele Arbeitsströme
(sync/scheduler werden gerade concurrently geändert) verursacht und
liegt ausserhalb dieses Scopes.

Damit ist die ADR-Bedingung "keine Performancefreigabe ohne
Compile+Run/CPU-Paritaet" fuer die Kompilier- und Paritaetsseite
erfuellt und ehrlich belegt; die Performancefreigabe (p50/p95/p99 auf
Produktivgraph) bleibt dennoch blocked bis zum produktiven
Jetson-Readback-Zyklus.
