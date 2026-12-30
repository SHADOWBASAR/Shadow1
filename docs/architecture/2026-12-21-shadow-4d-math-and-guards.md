# SHADOW 4D Math, Algebra, Invariants & Bandit Guards (`2026-12-21`, v27.0)

> **Scope:** Compact mathematical & invariant specification aligned with `research/quality_atlas/` and `crates/scheduler/`. Strictly defensive risk/contagion prioritization and formal invariant verification (`0` Mainnet TX).

## 1. 4D State Space ($D_1$–$D_4$), 5 Timescales ($T_1$–$T_5$) & Tritemporal Contract
- **$D_1$ Protocol & Sector Topology:** CLOB/DEX, Lending/CDP/Perps, LST/DOV/Yield/Bridge coupled to live oracle feeds (Pyth `149B` BCS `PriceInfoObject`, Supra DORA, Switchboard V2, `x_oracle`).
- **$D_2$ Defect & Invariant Triplets:** 30 canonical defect classes ($A_1$–$F_5$) -> $\binom{30}{3} = 4.060$ raw triplets ($16^3 = 4.096$ Markov triplets), filtered to `796` focused CPG targets (`96` Tier 1, `300` Tier 2, `400` Tier 3).
- **$D_3$ Object & State Mapping:** Shared objects, owned objects, versions, `dof`, `UpgradeCap` / `UpgradeTicket` / `UpgradeReceipt`.
- **$D_4$ Generics & Upgrade Delta:** Move generics (`Coin<T>`, `Balance<T>`, witnesses) and $V_1 \to V_2$ AST/bytecode delta.
- **Timescales:** $T_1$ (`intra_ptb`), $T_2$ (`short_checkpoint`, 2–10 CP), $T_3$ (`medium_drift`, 1–5 epochs), $T_4$ (`cross_version`, $V_1 \to V_n$), $T_5$ (`cross_integration`, 30d).
- **Tritemporal & Identity Contract:** Separate `imported_at`, `describes_code_at`, `modeled_effect_lag`; separate `content_digest != run_id` and `package_key != move_package_digest`; half-open validity intervals `[first_affected, first_fixed)`.

## 2. Six Coupled Map Structures
1. **Quality Atlas 4-Maps:** Program Map, State Map, Economic Map, Causal Map.
2. **Dual-Graph:** Static `ProtocolGraph` strictly separated from dynamic `ExecutionGraph` (auto-`STALE` on `UPGRADED_FROM`).
3. **BitVector & CSR Adjacency (`A[target, source]`):** 8 canonical Datalog CPG edges (`WRITES_SHARED`, `READS_FEED`, `GUARDS`, `UPGRADED_FROM`, `PINNED_TO`, `TAKES_CAP`, `CHECKS_SENDER`, `WRAPS_OBJECT`).
4. **HDC Frontier:** 4.096-bit / qFHRR (`D = 2.048`) POPCNT deduplication.
5. **4D MAP-Elites + 10D Pareto Frontier:** Prevents collapse onto single-contract trivial functions.
6. **Layered Search Space ($S_1/S_2/S_3$):** Strictly offline pinned forks (`:9002` / `:9006`).

## 3. Matrix & Algebra Operators Under 5 Fail-Closed Guards
Reference: [`research/quality_atlas/effort_leontief.py`](../../research/quality_atlas/effort_leontief.py).
1. **Guard 1 (Spectral Radius):** $\hat{\rho}(\alpha_t A_t) < 1 - 10^{-10}$.
2. **Guard 2 (Condition Number):** $\hat{\kappa} \le 10^6$ (warn), $\le 10^{12}$ (abort).
3. **Guard 3 (Non-Negativity):** $\min_i x_i \ge -10^{-9}$.
4. **Guard 4 (Relative Residual):** $\le 10^{-9} \max(\|d_t\|_1, 1)$ (norm-consistent $L_\infty$ & $L_1$).
5. **Guard 5 (Orientation & Deficit):** Explicit `A[target, source]` + tritemporal dates.

Coupled operators:
- **3-Layer Supra-DIIM** (liquidity, oracle, shared-object layers with corner coupling $\gamma$ and oracle lag $\tau$).
- **Primal & Sparse-Adjoint Sensitivity** (`y_j = \partial(c^T x)/\partial d_j`, capturing high-leverage zero-TVL oracles).
- **Structural Path Analysis (SPA)**, **Bilevel Stress-Test LP**, **Eisenberg-Noe Fixed-Point Clearing** ($\rho \ge 0.95$).
- **Sherman-Morrison-Woodbury Rank-$k$ Updates** + 3-Tier Solver (`NumPy BLAS` $n \le 256$ / `NumPy CSR` $n \le 50.000$ / `Jetson CUDA 13.2 libcusparse FP64` $\ge 100.000$ edges, Mode 0 `~3.05 GiB / 7.31 GiB`).
- **Max-Plus Tropical Algebra** ($\rho \ge 1$) with Red-Herring $d_{\text{PGQ}}$ sink damping.
- **1-Hodge-Laplacian Flow Decomposition** (isolating divergence-free cyclic flows).
- **Exact `QF_BV256` & `Q64.64`** (`ruint::Uint<256, 4>` 7-value boundary vector) and **`qFHRR`/`ConformalHDC`**.

## 4. Event-Reset UCB, Defensive Leontief Prior & Fixed-Share Hedge
- **Event-Reset UCB** (`crates/scheduler/src/lib.rs`, `src/sui_audit_workflow/scheduler.py`):
  - No continuous per-step `gamma=0.95` decay on grounded evidence during stable epochs.
  - Instant `80%` soft-reset (`retention_gamma = 0.80`) strictly on real `EventSoftReset` / `UPGRADED_FROM` package-digest transitions.
- **E1-Prior-Cap (Defensive Leontief Adjoint Integration):**
  - Adjoint leverage $y_j$ feeds `E1PriorWeight::clamped(y_j, visits) <= 0.20 / (1 + visits)`.
  - Zero synthetic `pulls` and `0.0` synthetic `reward` until grounded orthogonal witness evidence exists.
- **Fixed-Share Discounted Prequential Hedge** (`research/quality_atlas/release_learning.py`): `gamma=0.95`, `alpha_share=0.08`, `w_min=0.05`, strict causality `label_time < t`.
- **Two-Witness Gate B + Gate C:** `P(V | E1, E2) >= 0.9346` (independent) + offline patched-negative-control (`<= 0` USD delta).
