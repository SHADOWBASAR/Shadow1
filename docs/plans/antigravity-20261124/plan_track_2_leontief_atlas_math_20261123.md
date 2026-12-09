# Track 2 Plan: Adaptives Kognitives Leontief-Modell, Quality Atlas & Hochleistungs-Mathematikbibliotheken

- **Datum / Scope:** 2026-11-23 (`feat/movy-01-06-integration`, HEAD `700f297`), **100 % READ-ONLY Architektur- & Implementierungsplan** (keine Repo-/VM-/DB-Mutationen).
- **Verbindliche Grenzen:** Keine neuen Rust-Crates (`bound_local_crates_count() == 28` + `pub mod monitor;` unantastbar); strikte Trennung `E1` (Szenario/Prior/Allokationsgewicht, Reward `0.0`) vs. `E2` (2-Zeugen-Techniknachweis + Patched-Control) vs. `E3` (ungepatchter Mainnet-Fork-Replay `> $100` + Reviewer-Sign-off); rein defensive Verifikation & formale Analyse.

---

## 1. Ist-Analyse & Verifizierte Laufzeitlücken (`Datei:Zeile`-Inventar)

| Komponente | Beleg (`Datei:Zeile`) | Aktueller Ist-Stand | Verifizierte Lücke / Grenze |
|---|---|---|---|
| **Leontief (Python Production)** | `src/sui_audit_workflow/nonlinear_graph_engine.py:18-65, 146-191` | `compute_leontief_contagion()` löst dense `(I - A)L = I` via `np.linalg.solve` über 14 hardcodierte Protokollknoten (`leontief_exposure_scale = 0.5`); `analyze_synthetic_dependency_amplification()` prüft `rho < 1`, `cond <= 1e12` und listet Bounded Walks. | **0 produktive Leser:** `scripts/shadow_movy_l0_l9_engine.py:3251-3289, 3458-3508` ruft nur `compute_loop_amplification_centrality()` + `simulate_insolvency_propagation()` auf (`docs/reports/2026-11-23-leontief-runtime-gap.md:15-17`). Zudem statische 14er-Matrix statt realem Modul-/Typ-/Upgrade-/CPG-Graph und $O(n^3)$ Dense-Solve. |
| **Offline-Leontief (Quality Atlas)** | `research/quality_atlas/effort_leontief.py:21, 76-180` | Validiert `(id, direct_hours, revision_ref, source, observed_at)`, filtert `--as-of`, nutzt Gershgorin-Zeilensummenschranke (`_spectral_radius`, `:91-95`), löst `(I - A)x = d` per Pure-Python Gauß-Elimination, erzwingt `RESIDUAL_TOLERANCE = 1e-9` (`:21, 131`) und zerlegt in `direct / first_order / second_order / higher_order`. | Rein offline für kuratierte Dokumentations-Aufwandsszenarien; Pure-Python $O(n^3)$ skaliert nicht für $n \approx 12.436$ Funktionsknoten; Gershgorin-Zeilensumme ist unnötig konservativ bei asymmetrischen In-/Out-Degrees. |
| **Quality Atlas & Evidence Cube** | `research/quality_atlas/atlas.py:17-140`, `evidence_cube.py:15-45`, `MOVE_RUST_DESIGN.md:7-54` | Striktes Schema `{nodes, edges}` mit `known_at`, HTTPS-Beleg und lokalem `evidence_cube` (kein Transfer zwischen Changes). `MOVE_RUST_DESIGN.md` definiert Paketidentitätsvertrag (`package_key`, `publisher_repo`, `doc_root`, `revision_ref`, `component_key`), kanonischen SHA-256, NFC-/Fail-Closed-Import und 30-Run-Benchmark-Schwelle vor Rust-Code. | Noch nicht über einen typisierten, identitätsgetrennten Vertrag an die Laufzeit-Priorisierung angekoppelt (wichtig: Dokumentations-`package_key` darf niemals still mit Move-On-Chain-`package_digest` gleichgesetzt werden!). |
| **Prequential Hedge / Brier** | `research/quality_atlas/release_learning.py:33-92`, `five_conditions.py:27-75` | Strikt kausales Online-Hedge (`label_time < t`, `losses[c] += (p - y)^2`, $\eta = 1$, Log-Sum-Exp-Stabilisierung `:79-82`) über 3 Kanäle; liefert `brier_equal` vs. `brier_adaptive`; 5-Faktor-Kontrollsuite (`stable/switch × short/long delay + identical_signals`). | Aktuell isoliertes Offline-Experiment ohne Anbindung an die `E1`-Prior-Signalkanäle (Leontief, CPG-Vektoren, Atlas-Abdeckung). |
| **UCB1 & Bandit Policy (Python/Rust)** | `src/sui_audit_workflow/scheduler.py:18-214`, `rust_controller/src/scheduler.rs:16-37`, `bandit_policy.rs:26-54`, `mission_filter.rs:648-710` | Harmonisierte Konstanten (`CANONICAL_UCB_GAMMA = 0.95`, Gewichte `(+0.35, +0.25, +0.30, -0.10)`, Bayes-Gate-B `0.934615 >= 0.9346`). `bandit_policy.rs:26-54` besitzt bereits die saubere Read-Only-E1-Schablone `catalog_arm_prior` / `decayed_catalog_prior` (`min(0.15) / (1 + pulls)`). | `mission_filter.rs:705` kombiniert feste Heuristik-Gewichte (`cypher_boost <= 0.30`, `neo4j_ucb1_bonus <= 0.35`) ohne kalibrierten Leontief-/Atlas-Prior; `scheduler_mmode.rs` (4D-`MapElitesGrid4D` + 10D-Pareto-Front) konsumiert noch keine Leontief-Ordnungstiefe für `d6_causal_graph_reach` / `d7_cross_protocol_hops`. |
| **Bibliotheksbestand (Live geprüft)** | `.venv`, `Cargo.toml:1-35`, `rust_controller/Cargo.toml:35-82` | **Python `.venv`:** `numpy 2.5.4` (BLAS), `networkx 3.7`, `pandas 3.1.1`, `pyarrow 26.0.1`, `kuzu 0.11.3`; **`scipy`, `torch`, `numba`, `cvxpy` = nicht installiert**. **Rust (`rust_controller` + 28 lokale Crates):** **0** `ndarray`/`nalgebra`/`petgraph`/`rayon`/`sprs`/`faer` (nur `external_frameworks/movy/Cargo.toml:60` nutzt `petgraph = "0.8"`). | Sparse-Lösung für $n \approx 12.436$ muss **sofort mit `numpy 2.5.4` (CSR-Neumann)** lauffähig sein und `scipy.sparse` als optionale Beschleunigung unterstützen; Rust nutzt ausschließlich bestehende gebundene Crates (`graph-projection`, `scheduler`, `search-planner`). |

---

## 2. Mathematisches Modell: Adaptiver Kognitiver Leontief-Operator $L_t = (I - \alpha_t A_t)^{-1}$

### 2.1 Konstruktion von $A_t$ aus dem realen Move-/Typ-/Upgrade-/CPG-Graphen

Statt einer hardcodierten 14-Protokoll-Matrix wird $A_t \in \mathbb{R}_{\ge 0}^{n_t \times n_t}$ pro Zeitschritt / Revisions-Snapshot $t = (\text{package\_digest}, \text{checkpoint}, \text{as\_of})$ deterministisch aus den realen Kùzu-/CPG-/L2-Abhängigkeiten konstruiert:

- **Knotenmenge $V_t$:** Vereinigung aktiver Module, Funktionen, Shared-Objects und Upgrade-Versionen, die eine gültige Provenienz (`revision_ref`/`package_digest`, `observed_at <= t`) besitzen. Isolierte Knoten ohne Kanten bleiben mit $a_{ij} = 0$ erhalten und liefern exakt $x_i = d_i$ (kein künstliches Cross-Protocol-Leakage).
- **Mehrschicht-Kopplungsmatrix $A_t$:** Über die realen Kantentypen $\mathcal{R} = \{\text{CALLS}, \text{WRITES\_SHARED}, \text{READS\_FEED}, \text{TAKES\_CAP}, \text{UPGRADED\_FROM}, \text{DATA\_DEP}, \text{PTB\_COMPOSE}\}$:
  $$A_t = \sum_{r \in \mathcal{R}} \omega_{t,r}\,\widehat{A}_t^{(r)}, \qquad \omega_{t,r} \ge 0,\quad \sum_{r \in \mathcal{R}} \omega_{t,r} = 1$$
  Jede Schichtmatrix $\widehat{A}_t^{(r)}[i, j]$ misst den **direkten, spalten- bzw. zeilennormierten Kopplungseinfluss** von Quelle $j$ auf Ziel $i$ (analog `nonlinear_graph_engine.py:163` `A[target, source]` und `effort_leontief.py:86` `matrix[target][origin]`):
  $$\widehat{A}_t^{(r)}[i, j] = \frac{\text{mult}_t^{(r)}(j \to i)}{\max\!\left(1,\; \sum_{u} \text{mult}_t^{(r)}(j \to u)\right)} \cdot \tau_t(j \to i)$$
  wobei $\tau_t(j \to i) \in (0, 1]$ ein zeit- und revisionsgebundener Aktualitätsfaktor ist (`1.0` bei aktueller Revision, exponentiell gedämpft bei historischen Kanten, `0.0` bei widerlegten/`STALE`-Kanten).
- **Dynamische Schichtgewichte $\omega_{t,r}$:** Starten uniform ($\omega_{0,r} = 1/|\mathcal{R}|$) und werden ausschließlich durch den kausalen prequential Hedge-Kalibrator (Abschnitt 4.2) anhand verzögert bestätigter Outcomes (`label_time < t`) angepasst.

### 2.2 Adaptive Dämpfung $\alpha_t$ & garantierte M-Matrix-Stabilität

Für die Existenz und Nicht-Negativität von $L_t = (I - \alpha_t A_t)^{-1} = \sum_{k=0}^\infty (\alpha_t A_t)^k \ge 0$ ist $\rho(\alpha_t A_t) < 1$ notwendig und hinreichend (Perron-Frobenius / M-Matrix-Satz):

1. **Spektralradius-Bestimmung:**
   - Für $n \le 256$: exakter Spektralradius $\rho_t = \max_k |\lambda_k(A_t)|$ via `np.linalg.eigvals` (wie `nonlinear_graph_engine.py:164`).
   - Für $n > 256$ (Sparse): $K_{\text{pow}}$ Schritte Power-Iteration auf $A_t$ (mit Collatz-Wielandt-Einschließung $\min_{v_i>0} \frac{(A_t v)_i}{v_i} \le \rho(A_t) \le \max_{v_i>0} \frac{(A_t v)_i}{v_i}$) plus harte obere Normschranke $u_t = \min(\|A_t\|_\infty, \|A_t\|_1)$. Bei Konvergenz wird $\hat{\rho}_t = \max_{v_i>0}\frac{(A_t v)_i}{v_i}$ als zertifizierte Oberschranke genutzt, sonst konservativ $\hat{\rho}_t = u_t$.
2. **Adaptives $\alpha_t$:**
   $$\alpha_t = \begin{cases} 0, & \text{falls } \hat{\rho}_t = 0 \text{ oder } A_t = 0, \\ \min\!\left(\alpha_{\max},\; \dfrac{1 - \varepsilon_\rho}{\hat{\rho}_t}\right), & \text{sonst} \end{cases}$$
   mit $\alpha_{\max} = 0.85$ und Sicherheitsabstand $\varepsilon_\rho = 0.05$. Dadurch gilt deterministisch $\rho(\alpha_t A_t) \le 0.95 < 1$. Bei vom Nutzer/Test explizit vorgegebenem fixem $\alpha$ ohne automatische Nachdämpfung greift unverändert der harte Fail-Closed-Abbruch bei $\rho(\alpha A_t) \ge 1 - 10^{-10}$ (volle Kompatibilität zu bestehenden Instabilitäts-Regressionstests!).

### 2.3 Vorwärts-, Ordnungs- und Adjoint-Formulierung (ohne volle $n \times n$-Inversion)

Für $n = 12.436$ belegt eine dichte Inverse $L_t \in \mathbb{R}^{n \times n}$ bereits **1,24 GB RAM** (`12436^2 * 8 B`). Deshalb löst das Laufzeitmodell **ausschließlich lineare Systeme auf Vektoren**:

1. **Vorwärts-Solve (Downstream-Exposition / Verifikationsbedarf):**
   $$(I - \alpha_t A_t)\,x_t = d_t$$
   wobei $d_t \in \mathbb{R}_{\ge 0}^{n_t}$ der direkte, revisionsgebundene Bedarf ist (z. B. Upgrade-Diff-Gewicht + ungetestete `W1..W10`-Dichte + `evidence_cube`-Abdeckungslücke).
2. **Ordnungszerlegung (harmonisiert mit `effort_leontief.py:135-152`):**
   $$x_t^{(1)} = (\alpha_t A_t) d_t, \qquad x_t^{(2)} = (\alpha_t A_t) x_t^{(1)}, \qquad x_t^{(\ge 3)} = x_t - d_t - x_t^{(1)} - x_t^{(2)}$$
   Der Anteil $h_t(i) = \frac{x_t^{(\ge 3)}(i)}{\max(x_t(i), 10^{-12})} \in [0, 1]$ quantifiziert exakt die **nicht-triviale Multi-Hop-/Zyklus-Verstärkung** pro Knoten (Basis für Cross-Protocol-/PTB-Routing!).
3. **Adjoint-Solve (Upstream-Hebelwirkung / Root-Cause-Sensitivität):**
   $$(I - \alpha_t A_t)^T\,y_t = c_t$$
   Mit einem zweiten Sparse-Solve liefert $y_{t,j} = \frac{\partial (c_t^T x_t)}{\partial d_{t,j}}$ direkt, welche Quellkomponente $j$ (z. B. Oracle-Adapter, Upgrade-Bibliothek, Shared-Pool) bei Störung die größte System-Wirkung erzeugt.
4. **Inkrementelle Revisions-Updates:** Bei Paket-Upgrades ändert sich nur eine kleine Teilmenge $\Delta V_t$ von Kanten. Der iterative Solver (Neumann / GMRES) startet **warm** am projizierten Vorzustandsvektor $\tilde{x}_{t-1}$ (bzw. bei Rang-$r$-Änderung $\Delta A_t = U V^T$ mit $r \le 8$ per Woodbury-Update), was die Iterationszahl bei inkrementellen Re-Ingests halbiert.

---

## 3. Hochleistungs-Mathematikbibliotheken & Numerische Guards (Python & Rust)

### 3.1 Python-Kognitionsschicht (`src/sui_audit_workflow/`): 3-Tier-Solver-Architektur

| Größenklasse | Empfohlene Bibliothek / Verfahren | Verfügbarkeit in `.venv` | Komplexität & Speicher | Einsatzbereich |
|---|---|---|---|---|
| **Tier 1:** $n \le 256$ | **`numpy 2.5.4`** (`np.linalg.solve` + `np.linalg.eigvals` + `np.linalg.cond`, BLAS/LAPACK) | **Sofort installiert** | $O(n^3)$, $< 1\text{ MB}$, $< 0.3\text{ ms}$ | Protokoll-Cluster, Modul-Subgraphen, `NonlinearGraphEngine` |
| **Tier 2A (Zero-New-Dep Default):** $256 < n \le 50.000$ | **NumPy-CSR + Neumann-Reihe** (`indptr`/`indices`/`data` als `float64`/`int32` Arrays, vektorisierter SpMV via `np.add.reduceat` / `np.bincount`) | **Sofort installiert** (`numpy 2.5.4`) | $O(\text{nnz} \cdot K)$, $< 15\text{ MB}$ für $n=12.436, \text{nnz}=10^5$ | Gesamter Codewissen-/Kùzu-CPG-Graph ohne neue Paketabhängigkeit |
| **Tier 2B (Optionale Beschleunigung):** $256 < n \le 100.000$, hohe Kopplung ($\rho \in [0.85, 0.99)$) | **`scipy.sparse.csr_matrix`** + **`scipy.sparse.linalg.gmres`** (Jacobi-Preconditioner $M^{-1} = \text{diag}(I - \alpha_t A_t)^{-1}$, `rtol=1e-10`) bzw. **`spsolve`** (SuperLU bei sehr dünnen DAG-ähnlichen Graphen) + **`eigs(k=1)`** | **Optional** (`scipy` aktuell `None` im `.venv`; per Guard-Import zuschaltbar) | $O(\text{nnz} \cdot k_{\text{gmres}})$ mit $k \ll K_{\text{Neumann}}$ bei $\rho \to 1$ | Große stark zyklische CPG-/Upgrade-Graphen auf Azure `Standard_E8ds_v4` |

**A-posteriori Fehlerschranke der Neumann-Reihe (Tier 2A):**
Für $B_t = \alpha_t A_t \ge 0$ und $x^{(0)} = d_t$, $x^{(k+1)} = d_t + B_t x^{(k)}$ gilt mit $\delta_k = \|x^{(k)} - x^{(k-1)}\|_\infty$:
1. **Exaktes Residuum nach $K$ Schritten:**
   $$r^{(K)} = \|(I - B_t) x^{(K)} - d_t\|_\infty = \|B_t (x^{(K)} - x^{(K-1)})\|_\infty = \|x^{(K+1)} - x^{(K)}\|_\infty = \delta_{K+1}$$
2. **Zertifizierte Fehlerobergrenze zur exakten Lösung $x^*$** (sobald $q = \|B_t\|_\infty < 1$ oder Collatz-Wielandt-Schranke $\hat{\rho} < 1$):
   $$\|x^* - x^{(K)}\|_\infty \le \frac{q}{1 - q}\,\delta_K$$
3. **Konvergenz-Budget:** Bei $\alpha_t$ so gewählt, dass $q \le 0.85$, sinkt der Fehler pro Iteration um Faktor $0.85$; $K_{\max} = 256$ garantiert $0.85^{256} \approx 8.6 \times 10^{-19} \ll 10^{-9}$. Bricht das Verfahren vor Erreichen der Toleranz ab, folgt striktes **Fail-Closed** (`status="non_converged"`, Prior = `0.0`).

### 3.2 Numerische Fail-Closed-Guards (verbindlich für ALLE Solver-Tiers)

Jeder Leontief-Lauf (Python & Rust) muss alle 5 Guards bestehen, bevor ein Snapshot publiziert wird:

1. **Input-Sanity:** Alle $a_{ij}, d_i \in \mathbb{R}$, finit (`math.isfinite`), nicht-negativ ($\ge 0$), keine Booleans; Knoten-IDs eindeutig und nicht-leer.
2. **Stabilitäts-Guard:** Zertifizierte Spektralradius-Oberschranke $\hat{\rho}(\alpha_t A_t) < 1 - 10^{-10}$.
3. **Konditionszahl-Guard:**
   - Dense ($n \le 256$): $\kappa_2(I - \alpha_t A_t) \le 10^{12}$ (`nonlinear_graph_engine.py:42, 168`).
   - Sparse ($n > 256$): $\kappa_{\infty,\text{est}} \le \frac{1 + \|B_t\|_\infty}{1 - \hat{\rho}(B_t)} \le 10^{12}$ (bzw. $\|I - B_t\|_\infty \cdot \frac{\|x_t\|_\infty}{\max(\|d_t\|_\infty, 10^{-12})} \le 10^{12}$).
4. **M-Matrix-Nicht-Negativitäts-Guard:** $\forall i:\; \text{isfinite}(x_i) \land x_i \ge -10^{-9}$ (`effort_leontief.py:122-125`).
5. **Residuums-Guard (harmonisiert mit `effort_leontief.py:21, 130-134`):**
   $$\|(I - \alpha_t A_t) x_t - d_t\|_\infty \le 10^{-9} \cdot \max(\|d_t\|_1,\; 1.0)$$

### 3.3 Rust-Schicht: Maximale Leistung innerhalb der bestehenden 28 Crates (0 neue Crates!)

Die Prüfung von `Cargo.toml:1-35` und `rust_controller/Cargo.toml:35-82` zeigt: **Keine** der 28 gebundenen lokalen Crates zieht aktuell `ndarray`, `nalgebra`, `petgraph`, `rayon`, `sprs` oder `faer` ein (`petgraph = "0.8"` existiert nur in `external_frameworks/movy/Cargo.toml:60`). Gemäß **Rust-Crate-Sperre (`Master §49.7.1`)** und **`MOVE_RUST_DESIGN.md:53`** gilt folgende klare Aufgabenteilung:

| Bestehende gebundene Crate / Datei | Exakte neue Verantwortung (0 neue Crates, 0 neue externe Deps) | Warum keine externe Math-Crate nötig? |
|---|---|---|
| **`crates/graph-projection/src/lib.rs`** (derzeit 35 Z., BitVector-Projektion) | `CsrMatrixF64` (kompakte CSR-Struktur in reinem Rust `Vec<usize>`/`Vec<f64>`), `solve_leontief_neumann()` (mit allen 5 Guards für kleine Hot-Path-Subgraphen $n \le 512$) + `LeontiefPriorSnapshot` Serde-Schema & Integritätsprüfer (`residual_max <= 1e-9`, `spectral_radius < 1.0`, `scenario_only == true`). | Ein reiner CSR-SpMV in Rust hat ~40 Zeilen, kompiliert in 0 s, erzeugt 0 Cargo-Lockfile-Risiko und läuft bei $n=512, \text{nnz}=4000$ in $< 0.5\text{ ms}$ (LLVM Auto-Vectorization). |
| **`crates/scheduler/src/lib.rs`** (derzeit 68 Z., `DiscountedUcbArmState`) | `PrequentialHedgeCalibrator` (exakte Portierung von `release_learning.py:79-82` Log-Sum-Exp-Hedge mit verzögerten Labels `label_time < t` und Brier-Tracking) + typisierter Wrapper `E1PriorWeight(f64)` (verhindert per Typ-System jede Verwechslung mit `E2`/`E3`-Rewards). | Reine Skalar-/Vektor-Arithmetik über $M \le 8$ Kanäle ($O(M)$). |
| **`crates/search-planner/src/lib.rs`** (derzeit 82 Z., `SearchTier`, `CallGraphReachability`) | `AtlasLeontiefMissionPrior` Datenstruktur zur Einbindung kalibrierter `E1`-Gewichte in die 3-Tier-Missionsrangfolge. | Keine Matrix-Algebren im Planner. |
| **`rust_controller/src/{mission_filter,bandit_policy,scheduler_mmode}.rs`** | Read-Only-Consumer des atomaren IPC-Snapshots (`/dev/shm/shadow_ipc/leontief_atlas_priors.json`), analog `KuzuHintCache` und `catalog_arm_prior`. | Entkoppelt Python-Kognition von Rust-Ausführung (Zero-Lock, fail-closed auf `0.0`). |

**Verbindliche Benchmark-Schwelle für spätere externe Rust-Crates (`nalgebra`/`faer`/`rayon`):** Erst wenn ein reproduzierbarer 30-Warm-Run-Benchmark (`p50`/`p95`-Walltime, Peak-RSS, identische SHA-256-Ergebnisse & Residuen über $n \in \{14, 256, 2000, 12436\}$) belegt, dass Python (`numpy`-CSR / optional `scipy.sparse`) das Zyklusbudget (`<= 500 ms`) auf der Ziel-VM (`Azure Standard_E8ds_v4`, 8 vCPU / 64 GiB RAM) überschreitet, darf ein separater Coordinator-Beschluss über `faer`/`rayon` erfolgen.

---

## 4. End-to-End-Kopplung: Quality Atlas × Leontief × Contextual UCB1 + 4D MAP-Elites

### 4.1 Paketidentitäts- & Evidenzvertrag (`evidence_cube` + `MOVE_RUST_DESIGN.md`)

1. **Strikte Identitätstrennung (`MOVE_RUST_DESIGN.md:7-15`):**
   - Kuratierte Dokumentationspakete führen `(package_key, publisher_repo, doc_root, revision_ref, component_key)`.
   - On-Chain-/Move-Audit-Ziele führen `(package_digest, checkpoint, module_id, function_name)`.
   - Eine Verknüpfung zwischen beiden Welten erfolgt **ausschließlich** über eine explizit kuratierte Zuordnungstabelle (mit `reviewed_at` & `source`), niemals per Namensheuristik.
2. **Evidence-Cube-Projektion als Bedarfssignal (`evidence_cube.py:22-45`):**
   - Für jede Komponente $i$ zum Stichtag `as_of` liefert `evidence_cube.project(data, as_of=t)` lokale Zählungen `(problems, components, releases, source_urls)` ohne Cross-Change-Leakage.
   - Daraus entsteht ein rein beschreibendes **Abdeckungslücken-Signal** $g_t(i) \in [0, 1]$ (hoher Wert bei unrevidierten/neu berührten Komponenten mit offenen `addresses`-Issues oder frischem `UPGRADED_FROM`-Digest-Wechsel, `0.0` bei fehlendem/veraltetem Nachweis).
   - **Upgrade-Invalidierung:** Ändert sich `package_digest` oder `revision_ref`, markiert der Snapshot-Validator ältere Priors als `STALE` -> Prior-Beitrag sofort `0.0`, bis der nächste Zyklus auf dem neuen Graphen neu löst.

### 4.2 Kausale Prequential-Hedge- & Brier-Kalibrierung (`release_learning.py`)

Zur Vermeidung fest verdrahteter, unkalibrierter Bonus-Konstanten fusioniert der `PrequentialHedgeCalibrator` $M = 3$ normalisierte, interpretierbare `E1`-Signalkanäle pro Zielknoten $i$:

- $s_{t,1}(i) = \text{clip}\!\left(\dfrac{x_t(i)}{\max_j x_t(j)},\; 0,\; 1\right)$ — **Adaptiver Leontief-Gesamtimpact** (inkl. indirekter & höherer Ordnungen),
- $s_{t,2}(i) \in [0, 1]$ — **Quality-Atlas / Evidence-Cube Revisions- & Abdeckungssignal** (zeitgefiltert `observed_at <= t`),
- $s_{t,3}(i) \in [0, 1]$ — **Kùzu-CPG 64-dim Vektor- & `W1..W10`-Dichte-Signal**.

**Kausale Update-Regel (exakt wie `release_learning.py:71-92`):**
- Zu Tick $t$ dürfen **ausschließlich** verzögerte Labels mit $\text{label\_time} < t$ in die kumulierten Brier-Verluste einfließen (niemals `label_time == t`!):
  $$L_{t,m} = \sum_{\tau:\,\text{label\_time}(\tau) < t} \left(s_{\tau,m} - y_\tau\right)^2, \qquad w_{t,m} = \frac{\exp\!\left(-\eta (L_{t,m} - \min_k L_{t,k})\right)}{\sum_{j=1}^M \exp\!\left(-\eta (L_{t,j} - \min_k L_{t,k})\right)}$$
- **Label-Hygiene (`y`):**
  - `y = 1`: echter, gegateter Befund (`E2` Technical Witness, `E3` Verified Bounty, oder nicht-vakuoses Prover-Counterexample).
  - `y = 0`: echt widerlegte Hypothese (`RefutedByProofOrTrace` oder `FALSIFIED` / `RetroactiveFpRejection`).
  - **`UNPROVEN`, `TechnicalErrorOrTimeout`, `StructuralFallbackIncomplete`, `NotApplicable` erzeugen KEIN Label** (verhindert Fehlkalibrierung durch Infrastruktur-Rauschen!).
- **Selbstüberwachung:** `brier_adaptive` vs. `brier_equal` wird in Telemetrie geloggt. Übersteigt `brier_adaptive > brier_equal + 0.02` über ein Fenster von $\ge 20$ Labels (Regime-Wechsel wie in `five_conditions.py::switch_long`), greift ein **Discounted-Hedge-Reset / Floor** ($w_{t,m} \ge 0.05$), um träge Gewichte schnell neu zu kalibrieren.

### 4.3 8-Glieder-Kette: Writer → Store → Leser → Messbare Wirkung auf UCB1 & 4D MAP-Elites

```
[1. Quelle] Kùzu L2/CPG + Upgrade-Metadaten + Quality Atlas (evidence_cube, observed_at <= t)
      │
      ▼
[2. Caller] scripts/shadow_movy_l0_l9_engine.py::compute_nonlinear_pool_metrics() (erweitert um adaptives Leontief)
      │
      ▼
[3. Eingabe] Sparse A_t (7 Kantentypen), Nachfrage d_t, Revisions-Key (package_digest, checkpoint, as_of)
      │
      ▼
[4. Verarbeitung] 3-Tier Leontief Solver (NumPy Dense / NumPy-CSR Neumann / optional SciPy GMRES)
      │           + 5 numerische Fail-Closed-Guards (rho < 1, cond <= 1e12, x >= 0, res <= 1e-9*||d||_1)
      │           + Prequential Hedge-Fusion p_t(i) = sum_m w_{t,m} s_{t,m}(i) (nur label_time < t)
      ▼
[5. Ausgabe] Signiertes E1-Szenario-Artefakt (scenario_only=true, evidence_level="E1_PRIOR",
      │      spectral_radius, residual_max, brier_adaptive, brier_equal, per_target_priors, higher_order_share)
      ▼
[6. Writer] Atomares os.replace() -> /dev/shm/shadow_ipc/leontief_atlas_priors.json (+ SHA-256)
      │     + Persistenz-Spiegel in asi_arch_memory.db (read-only für Controller)
      ▼
[7. Leser] rust_controller (via crates/graph-projection::LeontiefPriorSnapshot):
      │    prüft SHA-256, package_digest-Übereinstimmung, scenario_only=true, residual_max <= 1e-9;
      │    bei Fehler/STALE/StructuralFallbackIncomplete -> fail-closed 0.0
      ▼
[8. Nächste Entscheidung — STRIKT E1-PRIOR, NIEMALS E2/E3-REWARD!]
      ├── (a) Missionsauswahl (rust_controller/src/mission_filter.rs:705):
      │       cand_score += min(0.20, 0.20 * p_t(i)) / (1.0 + total_visits)
      ├── (b) Kontextuelle Arm-Auswahl (bandit_policy.rs:26-54 & scheduler.rs):
      │       E1-Präferenz <= 0.15 / (1.0 + arm.pulls) basierend auf higher_order_share
      │       (hoch -> Cross-Protocol/Movy_Concolic/PARALLAX; lokal -> Z3_cvc5_SMT/Sui_Move_Prover)
      │       -> NIEMALS in ArmStats, NIEMALS pulls++, NIEMALS Reward!
      └── (c) 4D MAP-Elites & 10D Pareto-Front (rust_controller/src/scheduler_mmode.rs):
              speist echte Leontief-Werte in d6_causal_graph_reach & d7_cross_protocol_hops
              und priorisiert unbesetzte 4D-Zellen (state_channel, object_depth, temporal_window, mission_bin)
              mit höchstem p_t(i) über pareto_frontier_for_mission(&dims).
```

### 4.4 Strikte Firewall `E1` vs. `E2` vs. `E3`

| Größe / Mechanismus | Evidenzstufe | Darf Missions-/Arm-Priorität beeinflussen? | Darf `Ucb1Bandit`-Reward oder `pulls` erzeugen? | Darf Gate-B/C/D oder Bounty-Status setzen? |
|---|---|---|---|---|
| Leontief $x_t$, $y_t$, $h_t$, `brier_adaptive`, `evidence_cube` | **`E1_PRIOR`** (`scenario_only=true`) | **Ja** (gedeckelt $\le 0.20 / (1+\text{visits})$ bzw. $\le 0.15 / (1+\text{pulls})$) | **NEIN** (Reward = `0.0`, 0 Pulls) | **NEIN** |
| Coverage-Delta (`NewRelevantCoverage`), Erst-Widerlegung (`RefutedByProofOrTrace`) | **Laufzeit-Evidenz** (`bandit_policy.rs:506-557`) | Ja (via `Ucb1Bandit` / Sophia Negative Cache) | Ja (`[0.10, 0.25]` / `0.30` einmalig pro 6-Tupel) | Nein (`y = 0` für Hedge bei Refutation) |
| 2-Zeugen-Techniknachweis + Patched-Control | **`E2`** | Ja (via Bandit + `y = 1` für Hedge bei `label_time < t`) | Ja (`0.75`, `bandit_policy.rs:492`) | Gate-B (`P >= 0.9346`) |
| Ungepatchter Mainnet-Fork-Replay `> $100` + Patched-Control + Reviewer | **`E3`** | Ja (via Bandit + `y = 1` für Hedge bei `label_time < t`) | Ja (`1.00`, `bandit_policy.rs:492`) | Defensives Responsible Disclosure über Owner |

---

## 5. Phasenweiser Umsetzungs-, Benchmark- & Verifikationsplan (nach `/plan`-Freigabe)

| Phase | Disjunkter Datei-Claim | Kernlieferung | Pflicht-Tests & Abnahmekriterien |
|---|---|---|---|
| **Phase 2A (Python Math & Atlas)** | `src/sui_audit_workflow/nonlinear_graph_engine.py`, `tests/test_adaptive_leontief_sparse_and_hedge.py` (neu) | `AdaptiveLeontiefSolver` (Tier-1 NumPy Dense, Tier-2A NumPy-CSR Neumann mit a-posteriori Fehlerschranke, Tier-2B optional `scipy.sparse` GMRES/SPSOLVE), Adjoint-Solve, 5 Guards, `PrequentialHedgeCalibrator` (`label_time < t`) + 30-Run-Benchmark-Skript (`n ∈ {14, 256, 2000, 12436}`). | `pytest -p no:cacheprovider tests/test_adaptive_leontief_sparse_and_hedge.py tests/test_leontief_synthetic_scenario_20261123.py tests/test_pkg24_semantic_loop_leontief_and_otel.py` + `python -B -m unittest discover -s research/quality_atlas -p "test_*.py" -v`: 100 % grün; Residual $\le 10^{-9}\|d\|_1$; fail-closed bei $\rho \ge 1$, NaN, Zero-Edge, `label_time == t`. |
| **Phase 2B (IPC Writer & 28-Crate Primitives)** | `scripts/shadow_movy_l0_l9_engine.py`, `crates/graph-projection/src/lib.rs`, `crates/scheduler/src/lib.rs`, `crates/search-planner/src/lib.rs` | `shadow_movy_l0_l9_engine.py` baut $A_t$ aus realen Kùzu-L2/CPG-Kanten + `evidence_cube`, schreibt atomar `/dev/shm/shadow_ipc/leontief_atlas_priors.json` (+ SHA-256). Rust-Crates erhalten `CsrMatrixF64`, `LeontiefPriorSnapshot`, `PrequentialHedgeCalibrator`, `E1PriorWeight` (**0 neue Crates**, `bound_local_crates_count() == 28` unverändert). | `cargo test --offline --locked -p shadow-graph-projection -p shadow-scheduler -p shadow-search-planner` 100 % grün; deterministischer Roundtrip Python-Writer → Rust-Reader inkl. Digest-Mismatch- & `STALE`-Ablehnung. |
| **Phase 2C (Controller Consumer & E1/E2/E3 Firewall)** | `rust_controller/src/{mission_filter,bandit_policy,scheduler_mmode,main}.rs`, `rust_controller/tests/pkg26_leontief_atlas_e1_prior_regressions.rs` (neu) | Einbindung von `atlas_leontief_prior` in `mission_filter.rs:705`, `decayed_e1_arm_prior` in `bandit_policy.rs`, echte `d6`/`d7` in `scheduler_mmode.rs`. | `cargo test --offline --locked` auf `rust_controller`: (1) Messbare Missions-Ranking-Wirkung bei gültigem Snapshot, (2) exakt `0.0` Einfluss bei `STALE`/`StructuralFallbackIncomplete`/`residual > 1e-9`, (3) `pulls == 0` und `reward == 0.0` für reine `E1`-Szenarien, (4) Cold-Restart-Parität. |
