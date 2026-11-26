---
name: shadow-leontief-atlas
description: Activate when working on the 4-Maps Quality Atlas, 3-stage Sparse-Leontief effort/contagion math, Fixed-Share Prequential Hedge, batch vectorization, or UCB1/4D MAP-Elites priors.
---

# SHADOW Quality Atlas, 3-Stage Sparse-Leontief & Prequential Hedge Skill

## Canonical Building Blocks (Reuse Existing Tested Modules — 0 Reinvention!)
1. **Quality Atlas ID Spine (`research/quality_atlas/MOVE_RUST_DESIGN.md` & `atlas.py`):**
   - Atlas is the shared ID backbone (`Quellenstand -> Version -> Snapshot -> Property -> Artefakt -> Status`), NOT a 5th database.
   - **Strict Identity Law:** `doc_package_key` (documentation identity) $\neq$ `move_package_digest` (on-chain bytecode identity); link exclusively via explicit `DOCUMENTS` edges.
   - Reuse `research/atlas_batch_pilot/batch.py` (`274.78×` warm speedup) and `research/version_map_pilot/pilot.py` (`first_affected <= version < first_fixed`).
2. **3-Stage Sparse-Leontief (`effort_leontief.py` & `nonlinear_graph_engine.py`):**
   - Solve $(I - \alpha_t A_t)x_t = d_t$ and adjoint $(I - \alpha_t A_t)^T y_t = c_t$ via sparse CSR (`scipy.sparse` / NumPy CSR, never dense $N \times N$ inverses!) with 5 numerical guards ($\hat{\rho} < 1-10^{-10}$, $\kappa \le 10^{12}$, $x \ge -10^{-9}$, residual $\le 10^{-9}\|d_t\|_1$).
   - Enforce consistent `A[target, source]` orientation, incremental cascade deficit $\Delta D$ (never double-count cumulative stock!), and explicit `truncated=True` flag.
3. **Fixed-Share / Discounted Prequential Hedge (`research/quality_atlas/five_conditions.py`):**
   - Undamped Hedge collapses after regime shift + delay (`brier_adaptive = 0.50153` vs `0.26721`). Always enforce Fixed-Share mixing + weight floor $w \ge 0.05$, 3-timestamp separation (`imported_at`, `describes_code_at`, `modeled_effect_lag`), and out-of-sample victory over `direct-only` and `1-hop` baselines before promoting Stage 1 -> 2 -> 3.
   - Inject into UCB1 / `MapElitesGrid4D` strictly as bounded `E1` priors ($\le 0.20/(1+\text{visits})$, `0` pulls).
