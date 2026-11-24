# Abteilung 4 — Architektur- & Compute-Blueprint: Live-Integration Leontief + Quality Atlas, Zero-JSON IPC, THF/JAX/CUDA-X/GNN & LAN-Hardware-Budgets

**Datum:** 2026-11-24
**Autor:** `@math-planer` (Triade Abt. 4: `@math-planer` -> `@math-leiter` -> `@math-pruefer` -> `@coordinator`)
**Modus:** 100 % Read-Only Planung & Benchmark-Verifikation (`0` Änderungen an Produktiv-/Dirty-Dateien)
**Verbindliche Leitplanken:**
- **Owner-Modellhoheit & Zero-Reinvention:** Bestehende getestete Module in `research/{quality_atlas,atlas_batch_pilot,version_map_pilot}` und `src/sui_audit_workflow/{nonlinear_graph_engine.py,cartography_and_4maps.py}` werden live verdrahtet, nicht neu erfunden.
- **STRIKT KEIN `Neuraxon`:** `Neuraxon` ist kategorisch ausgeschlossen (0 Abhängigkeiten, 0 Code-Referenzen, 0 Compute-Budget).
- **F-27 / F-28 & Rust-Crate-Sperre (§49.7.1):** `0` neue Rust-Crates, alle `28` lokalen Crates + `pub mod monitor;` und alle Opus-Graphen bleiben unverändert erhalten.
- **Evidenz- & Gate-Disziplin (`E1` / `E2` / `E3`):** Sämtliche Leontief-, Atlas-, THF- und GNN-Ausgaben sind strikt **`E1_PRIOR`** (`<= 0.20 / (1 + visits)`, `0` UCB1-Pulls, `0.0` Bandit-Reward) und niemals selbstständige `E2`/`E3`-Zeugen. Alle Multi-Pfad-Simulationen laufen ausschließlich auf isolierten lokalen PARALLAX-Forks (`:9002` CP `339738000` / `:9005` CP `341905794`), niemals auf Mainnet.

---

## 1. Ist-Aufnahme & Verifizierte Code-Befunde (Live-Blocker)

Alle folgenden Befunde wurden direkt im Repo `C:/Users/User/Desktop/Shadow1` und im lokalen `.venv` (`numpy 2.5.4`, `pyarrow 26.0.1`, `sqlite3`, `kuzu 0.11.3`; `scipy`/`jax`/`torch`/`cupy`/`duckdb` lokal nicht installiert) geprüft:

| Komponente (`Datei:Zeile`) | Aktueller Ist-Zustand | Konkreter Defekt / Lücke für Live-Integration | Geplanter Fix (`PKG-30` / `PKG-32`) |
| :--- | :--- | :--- | :--- |
| `research/quality_atlas/effort_leontief.py:91-125` | Pure-Python $O(N^3)$ dichtes Gauß-Verfahren, Gershgorin-Zeilensumme | Skaliert nicht auf $N > 10^3$; kein Adjoint $(I - \alpha_t A_t)^T y_t = c_t$; kein Sparse-CSR | 3-Tier Sparse-CSR-Solver (Tier A: NumPy-CSR Neumann, Tier B: `scipy.sparse` BiCGSTAB/GMRES, Tier C: Jetson `cuSPARSE`) mit 5 numerischen Guards |
| `src/sui_audit_workflow/nonlinear_graph_engine.py:18-65` | `analyze_synthetic_dependency_amplification()` nutzt `A[source, target]` und dichtes `np.linalg.inv` | **Orientierungskonflikt:** Zeile 19 (`Row i -> Col j`) widerspricht Zeile 163 (`A[target, source]`); dichte $N\times N$-Inverse | Einheitliche Konvention **`A[target, source]`** überall; dichte Inverse durch Sparse-Solve $(I-\alpha_t A_t)x_t = d_t$ ersetzen |
| `src/sui_audit_workflow/nonlinear_graph_engine.py:278-295` | `simulate_insolvency_propagation()` addiert `abs(reserves[curr_proto])`, bricht bei `steps < 20` ab | **Doppelzählung + stiller Abbruch:** Mehrfachtreffer eines insolventen Protokolls addieren kumulierten Negativbestand statt marginalem Defizit $\Delta D$; kein `truncated`-Flag | Marginales Defizit $\Delta D = \max(0, -r_{\text{after}}) - \max(0, -r_{\text{before}})$ + explizites Feld `truncated: bool = bool(queue)` in `InsolvencyCascadeReport` |
| `research/quality_atlas/release_learning.py:73-82` & `five_conditions.py` | Ungedämpfter kumulativer Hedge ($\eta = 1.0$, kein Mixing/Discounting) | **Regime-Shift-Kollaps (reproduziert):** `release_scenarios.json` Ticks 13–24 `brier_adaptive = 0.50153` vs. `brier_equal = 0.26721`; `five_conditions.py` `switch_long = 0.42045`, `switch_short = 0.28771` vs. `0.25000` | `PrequentialHedgeCalibrator` mit **Fixed-Share + Discounting** ($\alpha_{\text{share}} = 0.08$, $\gamma = 0.95$, $w_{\min} = 0.05$, strikt `label_time < t`) |
| `research/atlas_batch_pilot/bench.py:17` | Hardcoded `HERE.parent / "quality_atlas_20261123_v1"` | Bricht außerhalb des isolierten Pilotordners (`batch.py:18-19` hat bereits Fallback auf `quality_atlas`, `bench.py:17` nicht) | Identischen Fallback `quality_atlas_20261123_v1 -> quality_atlas` in `bench.py:17` ergänzen |
| `src/sui_audit_workflow/cartography_and_4maps.py:134-239` | `reproduced_on_fork=False` Default, `pkg:v1`/`pkg:v2` Default, Substring-Heuristik (`spool`/`pool`) | Kein verpflichtender PARALLAX-Replay-Receipt-Beleg; Substring-Kollision (`spool` enthält `pool`); fehlende Intervall-Versionierung | Integration von `version_map_pilot/pilot.py` (`first_affected <= version < first_fixed`), exakte Move-`TypeTag`-Klassifikation + Replay-Receipt-Pflichtfeld |
| `rust_controller/src/{mission_filter.rs,bandit_policy.rs,scheduler_mmode.rs}` | Liest `kuzu_l2_w1_w10_index.json` + Neo4j UCB1; noch kein Leontief+Atlas-Prior-Pfad | Leontief/Atlas bislang isoliert in `research/`; Ad-hoc-JSON in `/dev/shm/shadow_ipc/` | Zero-JSON Typisierter IPC-Reader (SQLite WAL + Apache Arrow IPC `.arrow`) aus `scripts/shadow_movy_l0_l9_engine.py` -> gedeckelter `E1`-Prior `<= 0.20 / (1 + visits)` (`0` Pulls) |

---

## 2. Live-Integration: Leontief + Quality Atlas im Produktiv-Loop (Zero-JSON IPC)

### 2.1 End-to-End 8-Glieder-Wirkungskette (`Quelle -> Caller -> Eingabe -> Verarbeitung -> Ausgabe -> Writer -> Leser -> nächste Entscheidung`)

```mermaid
flowchart LR
    Q["1. Quellen (Kuzu L1/L2/CPG, Move.toml/Lock, Atlas Manifest v1, PARALLAX :9002/:9005 Receipts)"]
    C["2. Caller: scripts/shadow_movy_l0_l9_engine.py (Single Writer pro Tick)"]
    P1["3. Quality Atlas ID Spine + Version-Map (doc_package_key != move_package_digest, DOCUMENTS-Kante)"]
    P2["4. 3-Stage Sparse-Leontief Solver (I - alpha A)x = d + Adjoint (I - alpha A)^T y = c + 5 Guards"]
    P3["5. Fixed-Share Prequential Hedge (label_time < t, w >= 0.05, 3 Timestamps)"]
    IPC["6. Zero-JSON Typisierter Bus: /dev/shm/shadow_ipc/leontief_atlas_priors.arrow + shadow_ipc_bus.sqlite3 (WAL)"]
    R1["7a. mission_filter.rs (Prior <= 0.20/(1+visits), 0 Pulls)"]
    R2["7b. bandit_policy.rs & scheduler_mmode.rs (4D MAP-Elites Seed Tie-Breaker)"]
    D["8. Nächste Entscheidung: movy --include-functions, sui-prover --functions, PARALLAX :9002/:9005 Replay"]
    FB["Rückkopplung (streng verzögert, label_time < t): Verifizierte Fork-/Gate-Outcomes -> Hedge Update"]

    Q --> C --> P1 --> P2 --> P3 --> IPC
    IPC --> R1 --> D
    IPC --> R2 --> D
    D --> FB --> P3
```

### 2.2 Quality Atlas ID Spine (Kein 5. Status-Store, strikte Identitätstrennung)
- **Kanonische Kette:** `Quellenstand -> Version -> Snapshot -> Property -> Artefakt -> Status`.
- **Striktes Identitätsgesetz (`MOVE_RUST_DESIGN.md §1`):**
  - `doc_package_key` (`[a-z][a-z0-9-]{0,63}`, redaktionelle Dokumentationsgrenze) **$\neq$** `move_package_digest` (SHA-256 über on-chain `.mv`-Bytecode + `published_at`).
  - Verknüpfung erfolgt **ausschließlich** über explizite typisierte `DOCUMENTS`-Kanten im Kùzu-Graph (`kuzu_l2_db` / `kuzu_cpg.db`); automatische Zusammenführung über Dateinamen oder Repo-Pfade ist Fail-Closed verboten.
- **Versions-Intervall-Semantik (`version_map_pilot/pilot.py`):**
  - Jede Upgrade- und Patch-Zuordnung nutzt halboffene Intervalle **`first_affected <= version < first_fixed`** (verifizierte Präzisionssteigerung `0.444 -> 1.0` gegenüber versionsblinder Zuordnung).
  - Warm-Batch-Ausführung über `research/atlas_batch_pilot/batch.py` (`274,78×` Warm-Speedup bei unverändertem In-Memory-Digest; SHA-256-Compare-and-Swap bei Snapshot-Wechsel).
- **3-Zeitstempel-Trennung (Anti-Lookahead-Vertrag):**
  1. `imported_at`: Zeitpunkt der lokalen Aufnahme (darf **niemals** `--as-of`-Abfragen rückdatieren).
  2. `describes_code_at`: Code-/Checkpoint-Zeitpunkt (`checkpoint_seq`, z. B. `341905794`), den eine Beobachtung beschreibt.
  3. `modeled_effect_lag`: Expliziter Verzögerungshorizont (`label_time > t`), ab dem ein verifiziertes PARALLAX-/Gate-Outcome frühestens in die Hedge-Gewichte einfließt (`label_time < tick`).

### 2.3 3-Stage Sparse-Leontief & Adjoint-Sensitivität mit 5 verbindlichen Guards
Für das zeitindizierte gerichtete Abhängigkeitsnetz $A_t \in \mathbb{R}_{\ge 0}^{N \times N}$ mit einheitlicher Orientierung **`A[target, source]`** (Spalte `source` wirkt auf Zeile `target`) und Dämpfung $\alpha_t \in (0, 1]$ lösen wir **ohne dichte Matrixinversion**:

1. **Primaler Gesamtaufwand / Kaskaden-Exposition:**
   $$(I - \alpha_t A_t)\,x_t = d_t, \qquad x_t = \sum_{k=0}^{K} (\alpha_t A_t)^k d_t$$
   Zerlegung in `direct = d_t`, `first_order = alpha_t A_t d_t`, `second_order = (alpha_t A_t)^2 d_t`, `higher_order = x_t - direct - first_order - second_order`.
2. **Adjoint-Sensitivität (Systemische Hebelwirkung pro Zielknoten / -funktion):**
   $$(I - \alpha_t A_t)^T\,y_t = c_t$$
   wobei $c_t \ge 0$ das Zielgewicht (z. B. TVL-/Shared-Object-Exposition oder Gate-B-Relevanz) ist. $y_{t,j} = \frac{\partial (c_t^T x_t)}{\partial d_{t,j}}$ identifiziert exakt jene Move-Funktionen/Module $j$, deren Störung die größte nachgelagerte Kaskadenwirkung auslöst — das direkte Signal für `movy --include-functions` und `sui-prover --functions`.
3. **5 zwingende numerische Guards (Fail-Closed vor IPC-Publikation):**
   - **Guard 1 (Spektralradius):** Power-Iteration / Arnoldi-Schätzer + Gershgorin-Schranke: $\hat{\rho}(\alpha_t A_t) < 1 - 10^{-10}$. Bei Verletzung: kein Publish (`status = "unstable_rejected"`), automatischer Rückfall auf `direct-only`.
   - **Guard 2 (Konditionszahl):** Geschätzte Konditionszahl $\hat{\kappa}(I - \alpha_t A_t) \le 10^{12}$ (via 1-Norm-Schätzer / `condest` statt dichter SVD für großes $N$).
   - **Guard 3 (Nichtnegativität):** $\min_i x_{t,i} \ge -10^{-9}$ und $\min_i y_{t,i} \ge -10^{-9}$; alle Werte `isfinite`.
   - **Guard 4 (Normkonsistentes relatives Residuum):** Strikte Normkonsistenz ohne $N$-fachen $\ell_\infty$/$\ell_1$-Spielraum:
     $$\|(I - \alpha_t A_t)x_t - d_t\|_1 \le 10^{-9}\max(\|d_t\|_1, 1.0) \quad \land \quad \|(I - \alpha_t A_t)x_t - d_t\|_\infty \le 10^{-9}\max(\|d_t\|_\infty, 1.0)$$
     (analog für das Adjoint-System $(I - \alpha_t A_t)^T y_t = c_t$).
   - **Guard 5 (Orientierung & inkrementelle Kaskade):** Strikt `A[target, source]`; in `simulate_insolvency_propagation` ausschließlich inkrementelles Defizit $\Delta D = \max(0, -r_{\text{after}}) - \max(0, -r_{\text{before}})$ und explizites `truncated: bool`.
4. **Lokal verifizierter Benchmark (24.11.2026, `.venv` `numpy 2.5.4`, CPU ohne SciPy):**
   - Pure NumPy COO/CSR Neumann-Solver auf $N = 5{.}000$, $\text{nnz} = 40{.}000$ ($\bar{d}=8$, $\hat{\rho} = 0{,}65$): **`49` Iterationen in `23,09 ms`**, normkonsistentes relatives $\ell_1$-Residuum **`4.423e-10 <= 1e-9`** und relatives $\ell_\infty$-Residuum **`2.232e-10 <= 1e-9`** (gegenüber `K=40` mit $0{,}65^{41} \approx 2{,}14 \times 10^{-8}$, was Guard #4 normkonsistent korrekt verworfen hätte).
   - **3-Tier Backend-Kaskade:**
     - **Tier A (Standard, 0 Zusatz-Deps):** Pure NumPy-CSR Neumann (`N <= 50.000`, $\hat{\rho} \le 0{,}85$, `< 250 ms` CPU).
     - **Tier B (Cloud x86_64 bei $\hat{\rho} \in (0{,}85, 0{,}999)$):** `scipy.sparse.linalg.bicgstab` / `gmres` mit Jacobi-Diagonal-Preconditioner.
     - **Tier C (Jetson Orin Nano `sm_87`):** Native `cuSPARSE` `FP64` `cusparseSpMV` für parallele Batch-Szenarien & Hypergraph-Projektionen.

### 2.4 Fixed-Share + Discounted Prequential Hedge & Stage-Promotion (`1 -> 2 -> 3`)
- **Mathematische Update-Regel** (nur für beobachtete Labels mit `label_time < tick`):
  1. Gedämpftes Exponential-Update pro Kanal $k \in \{\text{direct-only}, \text{1-hop}, \text{leontief-stage2}, \text{thf-hypergraph-stage3}\}$:
     $$\tilde{w}_k^{(t)} = \frac{\big(w_k^{(t-1)}\big)^\gamma \exp\!\big(-\eta\,(p_{k,j} - y_j)^2\big)}{\sum_{m=1}^{K} \big(w_m^{(t-1)}\big)^\gamma \exp\!\big(-\eta\,(p_{m,j} - y_j)^2\big)}, \qquad \gamma = 0{,}95,\;\eta = 1{,}0$$
  2. Fixed-Share-Mischung gegen Regime-Switch-Erstarrung ($\alpha_{\text{share}} = 0{,}08$):
     $$w_k' = (1 - \alpha_{\text{share}})\,\tilde{w}_k^{(t)} + \frac{\alpha_{\text{share}}}{K}$$
  3. Gewichtsuntergrenze & Renormierung ($w_{\min} = 0{,}05$):
     $$w_k^{(t)} = \frac{\max(w_{\min}, w_k')}{\sum_{m=1}^{K} \max(w_{\min}, w_m')}$$
- **Lokal reproduzierte Vergleichsmessung (24.11.2026):**

| Benchmark-Fixture | `brier_equal` | Ungedämpfter Hedge (`release_learning.py` Ist) | Fixed-Share + Discounted ($\alpha=0{,}08,\gamma=0{,}95,w_{\min}=0{,}05$) | Verbesserung vs. Ist |
| :--- | ---: | ---: | ---: | ---: |
| `release_scenarios.json` Ticks 1–12 | `0.20377` | `0.15101` | `0.16054` | leicht konservativer (+0.0095) |
| `release_scenarios.json` Ticks 13–24 (Regime-Shift) | `0.26721` | **`0.50153`** (Kollaps) | **`0.37013`** | **-26,2 %** |
| `release_scenarios.json` Gesamt ($n=24$) | `0.23549` | `0.32627` | `0.26534` | **-18,7 %** |
| `five_conditions.py` `stable_short` ($n=40$) | `0.25000` | `0.03406` | `0.06215` | schlägt Baseline deutlich (`< 0.25`) |
| `five_conditions.py` `stable_long` ($n=40$) | `0.25000` | `0.07605` | `0.09864` | schlägt Baseline deutlich (`< 0.25`) |
| `five_conditions.py` `switch_short` ($n=40$) | `0.25000` | **`0.28771`** (schlechter als Equal) | **`0.12470`** | **-56,7 %** (schlägt Equal deutlich) |
| `five_conditions.py` `switch_long` ($n=40$) | `0.25000` | **`0.42045`** (Kollaps) | **`0.26178`** | **-37,7 %** (aber noch **`> 0.25000`**!) |
| `five_conditions.py` `identical_signals` ($n=40$) | `0.25000` | `0.25000` | `0.25000` | exakte Symmetrie |

> **Ehrliche Beweisgrenze (Anti-Overclaim):** Bei stark verzögerter Rückmeldung nach einem Regime-Wechsel reduziert Fixed-Share den Kollaps drastisch (`switch_long`: `0.42045 -> 0.26178`; `release_scenarios` Gesamt: `0.32627 -> 0.26534`), **schlägt dort aber `brier_equal` (`0.25000` bzw. `0.23549`) noch nicht!** Genau deshalb ist das zwingende **30-Run-Out-of-Sample-Promotion-Gate** unverzichtbar: Nur wenn ein Stage-2-/Stage-3-Kanal `direct-only` UND `1-hop` (sowie `equal`) out-of-sample übertrifft, erhält er Gewicht $> w_{\min}$.

- **Verbindliches Stage-Promotion-Gate (`Stage 1 -> 2 -> 3`):**
  - **Stage 1 (Baseline aktiv):** `direct-only` + `1-hop` + Quality Atlas Version-Map.
  - **Stage 2 (Sparse-Leontief + Adjoint):** Darf Gewicht $> w_{\min}$ erst nach **30-Run-Out-of-Sample-Benchmark** (`label_time < t`) mit statistisch signifikant besserem Brier-/Top-K-Recall-Wert gegenüber `direct-only` UND `1-hop` erhalten.
  - **Stage 3 (THF-Hypergraph / experimentelles GNN):** Gleiches 30-Run-Out-of-Sample-Gate zusätzlich gegenüber Stage 2. Schlägt ein Modell die Baseline nicht (wie z. B. im extrem verzögerten Regime `release_scenarios.json`), verhindert das Gate stilles Auto-Promoten.

### 2.5 Zero-JSON Typisierter IPC-Vertrag (`scripts/shadow_movy_l0_l9_engine.py` <-> Rust Controller)
Abstimmung mit Abt. 3 (`@graph-planer`) und Abt. 1/2 (`@fw-planer`, `@rust-planer`): **Keine losen Ad-hoc-JSON-Dateien** mehr für den Priors-Austausch! Stattdessen ein dual-kompatibler, streng typisierter Transport (atomares Temp+Rename bzw. SQLite-WAL-Transaktion):

1. **Primärkanal für Vektor-/Prior-Batches (High-Throughput Zero-Copy): Apache Arrow IPC File**
   - Pfad: `/dev/shm/shadow_ipc/leontief_atlas_priors.arrow` (atomar via `.tmp` -> `fsync` -> `os.replace`; verifizierter lokaler Benchmark mit `pyarrow 26.0.1`: **1.000 Prior-Zeilen = `108 KB`, Schreibzeit `5,00 ms`**).
   - **Typisiertes Arrow-Schema (`schema_version = 1` im Arrow File-Metadata inkl. `snapshot_sha256`, `checkpoint_seq`, `spectral_radius`, `residual_max`, `condition_bound`, `truncated`):**

| Spalte | Arrow-Typ | SQLite-WAL-Typ | Semantik / Invariante |
| :--- | :--- | :--- | :--- |
| `target_id` | `utf8` (not null) | `TEXT PRIMARY KEY` | Kanonisches `protocol::module::function` |
| `move_package_digest` | `utf8` (not null) | `TEXT NOT NULL` | On-chain Bytecode-SHA-256 (niemals `doc_package_key`!) |
| `doc_package_key` | `utf8` (nullable) | `TEXT` | Nur gesetzt, wenn explizite `DOCUMENTS`-Kante existiert |
| `version_affected` | `bool` (not null) | `INTEGER NOT NULL` | Ergebnis aus `first_affected <= version < first_fixed` |
| `stage_tier` | `int8` (not null) | `INTEGER NOT NULL` | `1` (direct/1-hop), `2` (Sparse-Leontief), `3` (THF/GNN) |
| `leontief_total_effort` | `float64` | `REAL NOT NULL` | $x_{t,i} \ge 0$, endlich |
| `adjoint_sensitivity` | `float64` | `REAL NOT NULL` | $y_{t,i} \ge 0$, endlich (Hebelwirkung für Funktionsfokus) |
| `thf_cycle_score` | `float64` | `REAL NOT NULL` | `0.0` in Stage 1/2; normierter Betti-1/Hypergraph-Score in Stage 3 |
| `e1_prior_raw` | `float64` | `REAL NOT NULL` | Gedeckelt auf `[0.0, 0.20]` (Fail-Closed bei `NaN`/`Inf`) |
| `recommended_arm` | `utf8` (nullable) | `TEXT` | Optionaler `ToolArm`-Hinweis (nur `E1`-Prior, 0 Pulls) |
| `imported_at_unix` | `int64` | `INTEGER NOT NULL` | Zeitstempel 1 (Import) |
| `describes_code_at_cp` | `int64` | `INTEGER NOT NULL` | Zeitstempel 2 (Sui Checkpoint-Sequenz, z. B. `341905794`) |
| `modeled_effect_lag_ticks` | `int32` | `INTEGER NOT NULL` | Zeitstempel 3 (kausaler Feedback-Lag $\ge 1$) |
| `scenario_only` | `bool` | `INTEGER NOT NULL` | `true`, solange kein verifizierter Fork-Receipt vorliegt |

2. **Sekundärkanal / Persistenter Status-Bus: SQLite WAL (`shadow_ipc_bus.sqlite3` auf `/dev/shm/shadow_ipc/` bzw. NVMe-Spiegel, harmonisiert mit Abt. 1/2/3/5 `#393`/`#395`)**
   - Tabellen: `leontief_atlas_priors` (identisches Schema), `leontief_solver_runs` (Guard-Protokoll: `run_id`, `snapshot_sha256`, `spectral_radius`, `condition_bound`, `residual_max`, `truncated`, `hedge_weights_blob`), `hedge_delayed_labels` (`target_id`, `tick_t`, `label_time`, `fork_port`, `receipt_sha256`, `outcome_y`).
   - Vorteil für Rust (`rusqlite` / `arrow-ipc` in `rust_controller` — **0 neue Workspace-Crates!**): `PRAGMA journal_mode=WAL; PRAGMA query_only=ON;` erlaubt komplett lock-freie parallele Reads aus `mission_filter.rs` und `bandit_policy.rs`, während ausschließlich `shadow_movy_l0_l9_engine.py` als Single-Writer schreibt.

### 2.6 Exakte Rust-Integration (`0` neue Crates, strikte UCB1- & MAP-Elites-Grenzen)
1. **`rust_controller/src/mission_filter.rs` (`select_next_adaptive_mission_idx_with_neo4j`, Zeilen 560–711):**
   - Zusätzlicher optionaler Parameter `leontief_atlas_priors: Option<&HashMap<String, LeontiefAtlasPriorRow>>` (gelesen aus Arrow IPC / SQLite WAL, Digest-geprüft gegen `cand_seed.package_digest` — bei Mismatch `0.0`!).
   - Formel an Zeile 705:
     ```rust
     let leontief_e1_bonus = leontief_atlas_priors
         .and_then(|m| m.get(&target_key))
         .filter(|p| {
             !p.move_package_digest.is_empty()
                 && p.move_package_digest == cand_seed.package_digest
                 && p.e1_prior_raw.is_finite()
                 && p.e1_prior_raw > 0.0
         })
         .map(|p| p.e1_prior_raw.clamp(0.0, 0.20) / (1.0 + total_visits as f64))
         .unwrap_or(0.0);
     ```
   - **Garantie:** Leere Digests (`"" == ""`) werden fail-closed abgewiesen (`!p.move_package_digest.is_empty()`). Bei `total_visits == 0` maximal `+0.20`, bei `1` maximal `+0.10`, bei `3` maximal `+0.05` — **streng dominiert von echten Verifikations-Fakten** (`fb_offset`, `reachability_penalty`, Sophia Negative Cache).
2. **`rust_controller/src/bandit_policy.rs` (analog zu `decayed_catalog_prior`, Zeilen 49–54):**
   - Neue reine Lese-Funktion `decayed_leontief_atlas_prior(bandit: &Ucb1Bandit, arm: ToolArm, prior: f64) -> f64`:
     `prior.clamp(0.0, 0.20) / (1.0 + bandit.arms.get(&arm).map_or(0, |s| s.pulls) as f64)` — **`0` Pulls**, niemals in `ArmStats` hydratisiert, `0.0` Reward bei Timeout/Error/Mock/Unavailable.
   - **Bereits seit `PKG-22B` behobene Regression-Guards (in `HEAD 9767984` verifiziert, strikt wahren!):** `F-10` (`0.9346` in `src/sui_audit_workflow/scheduler.py:32`, `rust_controller/src/scheduler.rs:26`, `scripts/shadow_movy_l0_l9_engine.py:1992`), `F-11` (`CANONICAL_UCB_GAMMA = 0.95` in `scheduler.py:18,150` & `scheduler.rs:16`), `F-12` (`penalize_arm` ohne Pull-Inkrement in `scheduler.py:208-213`). Weiterhin aktiv im Blick mit Abt. 3 (`#344`): `F-13` (Vorzeichen-/Skalierungskonsistenz `cognee_fp_penalties` in `memory_graph.py:1584-1627` vs. `[-0.40, -0.15]`).
3. **`rust_controller/src/scheduler_mmode.rs` (`MapElitesArchive`, Zeilen 255–460):**
   - `adjoint_sensitivity` und `thf_cycle_score` dienen ausschließlich zur Priorisierung unbesetzter 4D-Zellen `(state_channel, object_depth, temporal_window, dims.dimension_bin())` und als Seed-Gewichtung für `movy_control` (`--include-functions`). Sie dürfen **niemals** `d3_invariant_drift` oder `d10_anti_fp_independence_score` synthetisch erhöhen!

---

## 3. Bewertung experimenteller Hochleistungs-Erweiterungen (STRIKT OHNE `Neuraxon`!)

> **Ausschluss-Gesetz (`KEIN Neuraxon`):** `Neuraxon` wird weder als Dependency, noch als Modellschicht, noch als experimenteller Vergleichspfad aufgenommen. Alle folgenden Bewertungen stützen sich auf aktuelle Plattform- und Bibliotheksfakten (Stand 2025/2026).

| Technologie | Eignung für SHADOW Abt. 4 | Verifizierte Hardware-/Ökosystem-Fakten (2025/2026) | Architekturentscheidung & Integrationsstufe |
| :--- | :--- | :--- | :--- |
| **`THF` (Topological / Temporal Hypergraph Features)** | **HOCH (Domänen-Durchbruch für Sui PTBs)** | Atomare Sui-PTBs mutieren in einem Block gleichzeitig $k \ge 3$ Shared Objects über mehrere Protokolle (z. B. Cetus + NAVI + Scallop + Pyth). Paarweise Graphen verlieren diese Mehrkörper-Kopplung. CSR-Inzidenzmatrix $H_t \in \mathbb{R}_{\ge 0}^{|V|\times|\mathcal{E}_t|}$ + Hypergraph-Laplace $\Delta_H = I - D_v^{-1/2} H W D_e^{-1} H^T D_v^{-1/2}$ + zeitlicher Zerfall $w_e(t)=w_e e^{-\lambda(t-t_e)}$ + Betti-1-Zyklusdichte sind direkt als 2-Pass-SpMV ($H (D_e^{-1} W (H^T x))$) ohne dichtes $H H^T$ berechenbar. | **ADOPT als Stage-3-Kandidatenkanal** (Python NumPy-CSR + Jetson `cuSPARSE`). Fließt über strikt nichtnegative, diagonalfreie Projektion **$A_{\text{hyper}} = \alpha_{\text{proj}}\, D_v^{-1}\!\big(H W D_e^{-1} H^T - \operatorname{diag}(H W D_e^{-1} H^T)\big)$** (bzw. $(D_e - I)^{-1}$ für $d_e \ge 2$) mit 2-Pass-SpMV minus vorkomputierter Diagonale $q_i = \sum_e w_e H_{ie}^2 / d_e$ ($A_{\text{hyper}} \ge 0$, $\operatorname{diag}=0$, $\hat{\rho} \le \alpha_{\text{proj}} < 1-10^{-10}$, lokal gegen dichte Referenz auf `2.22e-16` verifiziert) in Fixed-Share Hedge ein; Promotion nur nach 30-Run-Sieg über Stage 1 & 2. |
| **NVIDIA `CUDA-X` — `cuSPARSE` & Tensor Cores** | **HOCH auf Jetson Orin Nano (`sm_87`)** | **Jetson Orin Nano (JetPack 6, CUDA 12.x, ARM64):** `cuSPARSE` und `cuBLAS` sind nativ enthalten und produktionsreif. **Präzisionsgrenze:** Ampere `sm_87` hat 32 Tensor Cores (`FP16`/`BF16`/`TF32`/`INT8`), aber `FP64` läuft nur auf CUDA-Kernen (1:64 Rate). Unverfeinertes `FP16` verletzt die Leontief-Residuum-Schranke `1e-9`! | **ADOPT (gespalten nach Präzision):**<br>• `cuSPARSE` `FP64` SpMV -> Leontief/Adjoint & THF 2-Pass-SpMV.<br>• Tensor Cores (`FP16`/`TF32` `cuBLAS`) -> 64-d CPG-Vektor-Cosine-Screening & experimentelle GNN-GEMMs (optional FP16-Preconditioner + FP64-Refinement). |
| **NVIDIA `CUDA-X` — RAPIDS `cuGraph`** | **NICHT EINSETZBAR auf LAN-Hardware** | **Verifizierter Hard-Blocker:** NVIDIA RAPIDS (`cuGraph`, `cuDF`, `cuML`) unterstützt **kein Jetson/L4T ARM64** (nur `x86_64` bzw. SBSA-Datacenter-ARM64) und hat Pascal **`sm_61` (GTX 1060)** ab `v23.12` abgekündigt und ab **`v24.02` offiziell gestrichen**. | **REJECT für Jetson & Intel-PC.** Stattdessen Kùzu CSR + NumPy-CSR + natives `cuSPARSE` (Jetson). Nur bei zukünftiger x86_64-Ampere+-Cloud-GPU neu prüfen. |
| **`JAX` (`jax.experimental.sparse`)** | **NIEDRIG / NUR SANDBOX (x86_64 Cloud)** | **Verifizierte Limits:** `jax.experimental.sparse` (`BCSR`/`BCOO`) ist experimentell mit instabiler Autodiff-Unterstützung; `spsolve` ist GPU-only (Sparse-QR mit starkem Fill-in, fällt auf CPU auf SciPy zurück); `jax.scipy.sparse.linalg.{gmres,bicgstab}` benötigt Closure-Wraps und bietet keine GPU-ILU/AMG-Preconditioner; auf Jetson ARM64 keine offiziellen Wheels (XLA-Source-Build auf 8 GB RAM unpraktikabel); moderne JAX `>=0.7.x` haben GTX 1060 `sm_61` gestrichen. | **DEFER / SANDBOX-ONLY:** Kein Produktiv-Pfad auf Jetson oder GTX 1060. Nur für optionale Offline-Forschung (z. B. differenzierbare Sensitivität mit `lineax` auf x86_64-Cloud) zugelassen. |
| **Experimentelle `GNN`s (2-Layer Hypergraph Attention / R-GCN)** | **MITTEL (nur Offline-Training + Jetson-Inferenz als `E1`)** | 2-Layer 64-d HGNN über Kùzu-CPG + THF-Hyperkanten passt in `< 180 MB` Unified RAM auf Jetson Orin Nano (PyTorch Jetson-Wheel, `FP16` Tensor Cores). Gefahr von Overfitting / synthetischem Leakage bei kleinem realen E2/E3-Labelbestand. | **SANDBOX -> STAGE-3-GATE:** Streng `E1`-Prior (niemals Gate-B/C-Zeuge!), Training nur auf echten kausalen Fork-Traces (`label_time < t`), Freigabe erst nach 30-Run-Out-of-Sample-Sieg über `direct-only`, `1-hop` und `Sparse-Leontief`. |
| **Gezielte LLM-Synthese (`shadow-foundry/gpt-6.2-astra`)** | **SEHR HOCH (als seltener, hochpräziser Eskalations-Synthesizer)** | Kostspielig pro Aufruf, aber unersetzlich für semantische Move-2024-Invariantspezifikationen (`#[ext(spec(prove, target=...))]`), `;; [BYTECODE_GROUNDED_SMT2]`-`QF_BV256`-Formeln und gekoppelte Multi-Protokoll-PTB-Templates. | **ADOPT (Event-getrieben, 0 Calls im schnellen Inner-Loop):** Ausgelöst ausschließlich für Top-$K$ ($K \le 5$/Zyklus) Leontief+THF-Hotspots mit hoher Adjoint-Sensitivität $y_i$, aktivem Version-Skew oder `should_escalate_to_argon() == True` -> Ergebnis wird zwingend gegen `sui-prover`, `Z3/cvc5` und PARALLAX `:9002/:9005` verifiziert. |

---

## 4. Exakte RAM- / VRAM- / Compute-Budgetrechnung für die LAN-Knoten

### 4.1 Knoten A: NVIDIA Jetson Orin Nano (`192.168.178.36`)
**Hardware-Spezifikation:** 6-Kern ARM Cortex-A78AE, **`8.192 MB` Unified LPDDR5** (geteilt zwischen CPU & GPU, **kein separates VRAM!**), `1024` Ampere CUDA-Kerne (`sm_87`), `32` Tensor-Kerne, `512 GB` NVMe SSD, JetPack 6 (Ubuntu 22.04 ARM64, CUDA 12.x), Speicherbandbreite `68 GB/s` (15 W) bzw. `102 GB/s` (25 W Super MAXN).

#### A. Exaktes Unified-Memory-Budget (`8.192 MB` Gesamt)
| Subsystem / Prozess | RAM/GPU-Anteil (MB) | Dimensionierung & Berechnungsnachweis | Harte Grenze (`systemd` / Config) |
| :--- | ---: | :--- | :--- |
| Ubuntu 22.04 ARM64 + JetPack 6 Kernel + CUDA-Treiberkontext + WireGuard/SSH | `1.450 MB` | Basis-OS (~950 MB) + CUDA Runtime/cuSPARSE/cuBLAS Kontext (~500 MB) | OS-Reserve |
| Edge-Kùzu (`kuzu_db`, `135,6 MB` auf NVMe) + Sophia III SQLite WAL | `768 MB` | Kùzu Buffer-Pool fest begrenzt auf `512 MB` (`max_buffer_pool_size`) + SQLite WAL Pagecache `256 MB` | `512 MB` Kùzu-Cap (kein OOM!) |
| Sui gRPC Edge-Sensor + Zero-JSON Arrow IPC Ringpuffer (`/dev/shm`) | `384 MB` | Python-Event-Streamer (~128 MB) + `/dev/shm/shadow_ipc` tmpfs-Cap `256 MB` | `tmpfs size=256M` |
| **Sparse-Leontief + THF CSR-Engine (`cuSPARSE` `FP64`)** | `1.050 MB` | `N=50.000, nnz=400.000` CSR `FP64`: `vals` 3,2 MB + `cols` 1,6 MB + `rowptr` 0,2 MB = `5,0 MB`; THF Hypergraph (`|V|=50k, |E|=100k, nnz=500k`) = `6,5 MB`; Krylov/Neumann-Vektoren (`12 × 50k × 8B`) = `4,8 MB`; CuPy/PyTorch CUDA Memory-Pool hart gedeckelt auf `1.024 MB` | `CUPY_GPU_MEMORY_LIMIT=1073741824` |
| **64-d Embedding Tensor-Core-Screener (`FP16`) + opt. 2-Layer HGNN** | `372 MB` | `500.000 × 64 × 2B (FP16)` = `64 MB` Index + `128 MB` GEMM-Tiles/Top-K-Puffer + `180 MB` 2-Layer-64-d-HGNN-Inferenz | Batch-Größe `<= 4.096` Queries |
| **Summe aktiver Dauerbetrieb (Steady State)** | **`4.024 MB`** | **49,1 % Auslastung** | — |
| **Verbindlicher Sicherheits-Headroom (Spikes & OS-Pagecache)** | **`4.168 MB`** | **50,9 % frei** (verhindert OOM-Killer & NVMe-Swap-Thrashing) | `MemoryMax=6G` für gesamte SHADOW-Slice |

#### B. Compute- & Durchsatzabschätzung (Jetson Orin Nano)
- **Sparse-Leontief (`FP64` `cuSPARSE` SpMV):** SpMV ist speicherbandbreitenlimitiert ($I \approx 0{,}17\text{ FLOP/Byte}$). Bei `5,0 MB` CSR-Matrix (`N=50k, nnz=400k`) und `~55 GB/s` effektiver LPDDR5-Bandbreite dauert 1 `cusparseSpMV` **`~0,09 ms`**. Ein kompletter 50-Iterations-Neumann/BiCGSTAB-Solve inkl. Adjoint (100 SpMVs + normkonsistenter Residuum-Guard `<= 1e-9`) liegt bei **`~10–18 ms`** (einschließlich Kernel-Launch-Overhead) — ausreichend für Echtzeit-Neuberechnung pro Sui-Checkpoint-Fenster!
- **THF 2-Pass Hypergraph-SpMV ($u = H^T x$, $v = D_e^{-1} W u$, $z = \alpha_{\text{proj}} D_v^{-1}(H v - q \odot x)$):** `6,5 MB` CSR/CSC-Paar + `0,4 MB` Diagonalvektor $q$ -> **`~0,25 ms`** pro Schritt ohne jemals das dichte $N\times N$-Produkt $H H^T$ zu materialisieren.
- **64-d CPG-Vektor-Batch-Screening (`FP16` Tensor Cores):** `100.000` gespeicherte 64-d-Funktionsvektoren gegen `1.024` neue Kandidaten = $2 \times 10^5 \times 1024 \times 64 \approx 13{,}1\text{ GFLOPs}$. Auf 32 Ampere Tensor Cores (`>= 10 FP16 TFLOPS` real erreichbar) **`< 5 ms`** inkl. Top-K-Reduktion.
- **512 GB NVMe Rolle:** Persistenter Warm-Store für Edge-`kuzu_db`, `sync_delta_log`, Arrow-IPC-Historiensnapshots (`parquet`/`.arrow` mit zstd), Sophia-III-Episoden-Replikat.
- **STRIKT VERBOTEN auf Jetson:** PARALLAX-Forks (`:9002/:9005`), Movy-Fuzzing-Worker, Z3/cvc5/Boogie-Cluster, lokale LLMs $> 3\text{B}$, RAPIDS `cuGraph`, XLA-Source-Builds, `Neuraxon`.

---

### 4.2 Knoten B: Lokaler Intel-PC (`192.168.178.41`)
**Hardware-Spezifikation:** Intel Core `i5-6600` (4 Kerne / 4 Threads @ 3,30 GHz, AVX2), **`16.384 MB` DDR4**, **NVIDIA GTX 1060 `3.072 MB` VRAM** (Pascal **`sm_61`**, `1152` CUDA-Kerne, **`0` Tensor-Kerne**).

#### A. Exaktes RAM- (`16.384 MB`) & VRAM-Budget (`3.072 MB`)
| Subsystem / Prozess | RAM-Budget (MB) | VRAM-Budget (MB) | Optimale Rolle & Pinning |
| :--- | ---: | ---: | :--- |
| Betriebssystem + Desktop/Display-Treiber + Netzwerk | `2.500 MB` | `450 MB` | Desktop-Stabilität (verbleibendes nutzbares VRAM: `~2.622 MB`) |
| **Neo4j Dual-Graph (`:7474` / `:7687`, `776 MB` Disk-Store)** | **`6.144 MB`** | `0 MB` | **Primärrolle!** `heap.initial=2G`, `heap.max=4G`, `pagecache=2G` (gesamter `776 MB`-Store + 2,5× Wachstum 100 % RAM-resident; CPU-Pinning `Kerne 0–1`) |
| **Leichte statische Frameworks (`Skry`, `MoveScanner`, `Knowdit`, `Revela`, `tree-sitter-move`)** | **`2.400 MB`** | `0 MB` | **Sekundärrolle (CPU-gepinnt `Kerne 2–3`, max. `2` parallele Jobs):** Decompilierung `.mv -> Move` (`Revela`), Datalog-Fakten (`Skry`), Template-Scans (`MoveScanner`/`Knowdit`) -> direktes Speisen von Neo4j + Arrow/SQLite-Bus |
| Zero-JSON Sync-Daemon (Arrow IPC / SQLite WAL / Kùzu Read-Client) | `512 MB` | `0 MB` | Kein voller Movy-Controller; reiner Graph-/Static-Aggregator |
| **Optionale 3-GB-CUDA-Mikrojobs (NUR Legacy `CUDA 12.1/12.4`, `sm_61`)** | `400 MB` | **`<= 1.600 MB`** | **Streng optional:** `FP32` 64-d CPG-Vektor-Ähnlichkeit (`500k × 64 × 4B = 128 MB`) + kleine `FP32` SpMV-Vorfilter (`N <= 50k`, `< 150 MB`) via gepinntem `cupy-cuda12x` / PyTorch `<= 2.7 (cu121)` oder C-`cuSPARSE` |
| **Summe aktiver Dauerbetrieb (Steady State)** | **`11.956 MB`** | **`<= 2.050 MB`** | **73,0 % RAM / 66,7 % VRAM** |
| **Verbindlicher Sicherheits-Headroom (Zero-Desktop-Crash)** | **`4.428 MB`** | **`>= 1.022 MB`** | Automatischer CPU-Fallback (`i5-6600` AVX2 NumPy-CSR `~25 ms` bei `N=5k`), falls `sm_61`-Treiber/Wheel ausfällt |

#### B. Rollenabgrenzung `192.168.178.41` (Neo4j vs. Static Frameworks vs. 3-GB-CUDA)
1. **Neo4j (`:7687`) hat immer Vorrang (Kerne 0–1, 6 GB RAM):** Da Neo4j den systemweiten Multi-Protocol-Dual-Graph (`MissionTripletNode`, `MultiDefectComboNode`, `DomainPatternNode`, `CogneeFeedbackNode`) liefert, darf kein Batch-Job seine Heap-/Pagecache-Garantie verdrängen.
2. **Statische Frameworks sind perfekt für Kerne 2–3 (`2,4 GB` RAM):** `Skry`, `MoveScanner`, `Knowdit` und `Revela` sind rein CPU-/I/O-basiert, laufen deterministisch in Sekunden pro Paket und liefern `E1`-Fakten für Neo4j/Kùzu-L2 — ohne die Cloud-Heavy-VMs (GCP/Azure) zu belasten.
3. **Ehrliches Urteil zu GTX 1060 3 GB (`sm_61`):** Da moderne `CUDA 12.8+/13.0`, `PyTorch 2.8+`, `JAX >=0.7.x` und `RAPIDS/cuGraph` Pascal **`sm_61` gestrichen** haben und `0` Tensor Cores vorhanden sind, lohnt sich die GTX 1060 **nicht** für GNN-Training, JAX oder schwere Solver. Sie dient maximal als gekapselter Legacy-`cu121`-Beschleuniger für kleine `FP32`-Embedding-Batches (`< 1,6 GB` VRAM); **alle echten GPU-/Tensor-Aufgaben gehören auf den Jetson Orin Nano (`sm_87`, 32 Tensor Cores, 8 GB Unified)**!
4. **STRIKT VERBOTEN auf `192.168.178.41`:** PARALLAX `:9002/:9005` Forks (2–8 GB/Fork!), Movy-Fuzzing, Z3/cvc5/Boogie-Cluster, PyTorch 2.8+ / JAX / RAPIDS `cuGraph`, lokale LLMs, `Neuraxon`.

---

## 5. Rollout-, Benchmark- & Akzeptanzplan für `@math-leiter` & `@math-pruefer` (`PKG-30` / `PKG-32`)

| Schritt | Eigentümer (Triade Abt. 4) | Konkrete Maßnahme (Single-Writer) | Messbares Abnahmekriterium (`@math-pruefer`) |
| :--- | :--- | :--- | :--- |
| **1. Numerische Korrektheit & Bugfixes** | `@math-leiter` | Fix `nonlinear_graph_engine.py` (`A[target, source]` überall, inkrementelles $\Delta D$, `truncated`-Flag), `bench.py:17`-Fallback, `cartography_and_4maps.py` (Version-Map + Replay-Receipt + exakte Move-Typen) | 43/43 `research/`-Tests + neue Regressionstests für Doppelzählung, Transponierung, `truncated=True`, `doc_package_key != move_package_digest` |
| **2. 3-Tier Sparse-Leontief + Fixed-Share Hedge** | `@math-leiter` | Implementierung NumPy-CSR Neumann + Adjoint + 5 Guards + `PrequentialHedgeCalibrator` ($\alpha=0{,}08,\gamma=0{,}95,w_{\min}=0{,}05$) | Alle 5 Guards aktiv (`rho < 1-1e-10`, `cond <= 1e12`, `x >= -1e-9`, normkonsistent `||r||_1 <= 1e-9*max(||d||_1, 1.0)` & `||r||_inf <= 1e-9*max(||d||_inf, 1.0)`); Brier auf `five_conditions.py` `switch_short <= 0.15` & `switch_long <= 0.27`; 0 Lookahead (`label_time < t`) |
| **3. Zero-JSON IPC & Rust-Prior-Wiring** | `@math-leiter` + Abt. 1/2 | Export aus `scripts/shadow_movy_l0_l9_engine.py` nach `leontief_atlas_priors.arrow` + SQLite WAL; Read-only Einbindung in `mission_filter.rs` / `bandit_policy.rs` / `scheduler_mmode.rs` (`0` neue Crates) | Arrow/SQLite Schema-Roundtrip + Digest-Mismatch-/Empty-Digest-Fail-Closed-Test + Beweis: `0` Pulls, `0.0` Reward, Prior `<= 0.20/(1+visits)` |
| **4. 30-Run-Out-of-Sample-Benchmark (Stage 1 -> 2 -> 3)** | `@math-pruefer` (unabhängig) | 30-Run-Vergleich `direct-only` vs. `1-hop` vs. `Sparse-Leontief` vs. `THF-Hypergraph` auf historischen/Fork-Labels (`:9002/:9005`) | Promotion Stage `1 -> 2 -> 3` nur bei belegtem Out-of-Sample-Sieg (`p50`/`p95` Latenz, Peak-RSS, Brier & Top-K Recall); 0 synthetische Promotion |
| **5. Jetson- & Intel-PC-Staging** | `@math-leiter` + Abt. 5 | Jetson `cuSPARSE` `FP64`-Check + `MemoryMax=6G` Soak; Intel-PC Neo4j `6 GB`-Pinning + Static-Runner `Kerne 2–3` | Jetson Peak-RAM `< 5,5 GB`, `FP64`-Residuum `<= 1e-9`; Intel-PC Peak-RAM `< 12,5 GB`, `0` OOM, `0` `Neuraxon`-Referenzen |

---
*Bereit zur unabhängigen Gegenprüfung durch `@math-pruefer` (Prüfschwerpunkte: 5 Leontief-Guards, `doc_package_key != move_package_digest`, Fixed-Share Hedge Brier-Verifikation, Zero-JSON Schema, `0` neue Rust-Crates, `KEIN Neuraxon`, RAM/VRAM-Rechnung Jetson `8 GB` & Intel-PC `16 GB / GTX 1060 3 GB`).*
