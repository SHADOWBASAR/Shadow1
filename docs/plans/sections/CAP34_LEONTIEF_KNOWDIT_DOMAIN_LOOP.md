## Kapitel 34: Funktionsgranulares 7-Solver-Leontief, Cellular-Sheaf/Hebbian-Rückkopplung ($t \to t+1$), Knowdit & Vollständige Domänenwissen-Landkarte (`v14.0` — `PKG-46..PKG-70`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** [`docs/plans/sections/CAP34_LEONTIEF_KNOWDIT_DOMAIN_LOOP.md`](docs/plans/sections/CAP34_LEONTIEF_KNOWDIT_DOMAIN_LOOP.md)  
> **Zugehörige Verträge & Stages:** [`schemas/sbf_v1_priors.schema.json`](schemas/sbf_v1_priors.schema.json) &bull; [`STAGE-5 (PKG-46/52)`](docs/plans/stages/STAGE-5-PKG-46-52-nonlinear-solvers-and-crates.md) &bull; [`STAGE-9 (PKG-55)`](docs/plans/stages/STAGE-9-PKG-55-offensive-leontief-373k-combospace-closed-loop.md) &bull; [`STAGE-15 (PKG-65..67)`](docs/plans/stages/STAGE-15-PKG-65-67-gcp-knowdit-leontief-action-movy17-splitcoins.md) &bull; [`STAGE-16 (PKG-68..71)`](docs/plans/stages/STAGE-16-PKG-68-71-full-6graphs-leontief-28crates-11frameworks-findings-and-advantage.md)

### § 34.1 Funktionsgranulares 7-Solver-Leontief, 4-Maps Atlas & Die 5 Fail-Closed Numerik-Guards

Statt einer groben $17 \times 17$-Protokollmatrix operiert die mathematische Priorisierungs-Engine seit `PKG-68` funktionsgranular auf $N = 529$ realen Einträgen (`512` produktive `protocol::module::fn`-Knoten aus `knowdit_facts.json` + `DualGraph` plus alle `17` kanonischen Protokollanker) und schreibt atomar `.sbf` (`SHADOW_SBF_V1`, `0,0877 ms`) und `.arrow` (`ARROW1 File v2`, `0,62 ms`) nach `/dev/shm/shadow_ipc/` und `data/memory/`:

| # | Mathematischer Solver / Operator | Python-Implementierung (`Datei:Zeile`) | Safe-Rust-Gegenstück (`Crate / Modul:Zeile`) | Berechnete Größe & Steuerwirkung |
| :--- | :--- | :--- | :--- | :--- |
| **1** | **Sparse-Leontief Primal & Adjoint** $(I - A)^{-1} b$, $(I - A^\top)^{-1} c$ | `nonlinear_graph_engine.py:L276` (`solve_sparse_leontief_and_adjoint`), `research/quality_atlas/effort_leontief.py:L194` (`solve_primal_and_adjoint`) | `crates/graph-projection/src/lib.rs` (`CsrMatrixF64`), `mission_filter.rs:L446` (`match_leontief_prior_for_seed_with_fn`) | Systemischer Aufwand $x$ (Primal) und Verwundbarkeits-Sensitivität $y = \text{adjoint\_y}$ für `sui-prover` & Mission-Score |
| **2** | **3-Layer Supra-DIIM Kaskade** (Protokoll $\times$ Oracle $\times$ Liquidität) | `nonlinear_graph_engine.py:L853` (`solve_three_layer_supra_diim`, $\gamma_{\text{crit}}$) | `multi_protocol_aggregator.rs:L127` (`DynamicCascadeParetoReport`) | Kaskaden-Inoperabilität `supra_diim_q` und überkritische Ansteckungserkennung (`supercritical_cascade`) |
| **3** | **Eisenberg-Noe Clearing-Vektor** | `nonlinear_graph_engine.py:L921` (`solve_eisenberg_noe_clearing`) | `accumulation_engine.rs:L12` (`SignedU256`, `Q64.64`-Arithmetik) | Netto-Insolvenzdefizit `eisenberg_noe_deficit` über gekoppelte Lending-/DEX-Pools |
| **4** | **Sherman-Morrison-Woodbury Low-Rank-Update** (`< 1 ms`) | `nonlinear_graph_engine.py:L962` (`sherman_morrison_woodbury_update`) | `crates/search-planner` / `search_planner.rs:L115` (`compute_cascade_reduction`) | Inkrementelles Rang-$k$-Update bei neuen Kanten/Penalties ohne $O(N^3)$-Voll-Inversion |
| **5** | **Tropischer Sparse $O(h|E|)$ Max-Plus Closure** | `nonlinear_graph_engine.py:L1092` (`compute_max_plus_h_hop_closure`) | `cross_protocol_correlator.rs:L60` (`RollingCrossProtocolWindow`) | Stärkster $h$-Hop-Verstärkungspfad `max_plus_gain` für Cross-Protocol-PTB-Paare |
| **6** | **Red-Herring Sink-Distanz-Barriere ($d_{\text{PGQ}}$)** | `nonlinear_graph_engine.py:L1165` (`apply_red_herring_sink_distance_barrier`) | `mission_filter.rs:L120` (`is_rejected_system_or_test_address`) | Dämpft Sackgassen ohne erreichbaren Value-/State-Sink (`sink_distance_cutoff = 4`), blockiert `migrate`/`swap_remove`-Stubs |
| **7** | **Cellular-Sheaf-Laplacian $\Delta_{\mathcal{F}}$ + Three-Factor Hebbian + Fixed-Share Hedge** | `nonlinear_graph_engine.py:L1299` (`compute_cellular_sheaf_inconsistency`), `L1221` (`three_factor_hebbian_edge_update`), `L1422` (`couple_hebbian_sheaf_leontief_step`), `research/quality_atlas/release_learning.py` | `bandit_policy.rs:L117` (`validate_and_cap_leontief_e1_prior`), `scheduler_mmode.rs:L158` (`MapElitesGrid4D`) | Erkennt Schnittstellen-Spannungen (Decimals-, Version-Skew-, Capability-Brüche) an Modulgrenzen und passt Kanten-Gewichte dreifaktoriell an |

- **Die 5 harten Fail-Closed Numerik-Guards (`_verify_five_leontief_guards` in `effort_leontief.py:L35` & `LeontiefPriorSnapshot::passes_five_guards` in Rust):**
  1. **Guard 1 (Endlichkeit & Nichtnegativität):** $A_{ij} \ge 0$, alle Einträge endlich (`!is_nan && !is_infinite`).
  2. **Guard 2 (Subkritischer Spektralradius):** $\rho(A) < 1 - \varepsilon$ (`< 0.99`), sonst kontrollierte Skalierung bzw. Fail-Closed-Ablehnung.
  3. **Guard 3 (Normkonsistentes Residuum):** $\|(I - A)x - b\|_\infty / \max(1, \|b\|_\infty) \le 10^{-6}$ (`_check_norm_consistent_residuals` `L22`).
  4. **Guard 4 (Strikte `E1`-Prior-Kappung):** `bounded_e1_prior` $\in [0.0, 0.20]$ (`validate_and_cap_leontief_e1_prior` in `bandit_policy.rs:L117`) — ein mathematischer Prior ist **immer `E1_SEARCH_PRIOR_ONLY`** und niemals ein `E2`/`E3`-Beweis!
  5. **Guard 5 (Binär-Integrität `SHADOW_SBF_V1`):** Magic-Header + Row-Count + `40B` SHA-256-Trailer müssen exakt stimmen, bevor Rust eine einzige Zeile akzeptiert.
- **4-Maps Quality Atlas (`research/quality_atlas/{atlas.py,evidence_cube.py,five_conditions.py,release_learning.py}`) & Jetson CUDA `13.2` Offload:**
  - Auf `EDGE_JETSON_GPU` (`or@192.168.178.36`, `/home/or/venvs/shadow-gpu-current/bin/python3` -> `torch 2.15.0+cu132`, `cupy 14.2.0`, `sm_87`) berechnet der CUDA-cuSPARSE-Worker (`9,29 ms` verifiziert) asynchrone FP64-Batch-Projektionen; fällt Jetson aus, übernimmt die Azure-VM-CPU nahtlos ohne Systemstillstand.

---

### § 34.2 Wo liegt das Domänenwissen? — Vollständige Landkarte aller Wissensspeicher & Knowdit-Flüsse

Damit kein Agent nach veralteten Dateien wie `ALL_56_VERIFIED_FINDINGS.json` (explizit gesperrt!) sucht, regelt diese Tabelle verbindlich **jeden realen Speicherort des Domänenwissens** und seinen exakten Consumer im Code:

| Wissensschicht | Kanonischer Pfad im Repo / auf VM | Inhalt & Struktur | Aktiver Code-Reader / Verarbeiter (`Datei:Zeile`) | Wirkung auf Verifikation (`E1` Prior -> `E2`/`E3` Test) |
| :--- | :--- | :--- | :--- | :--- |
| **A. Kuratierter Sui-Move-Domänenkatalog** | [`data/knowledge/advanced_domain_catalog.json`](data/knowledge/advanced_domain_catalog.json) + [`canonical_defect_taxonomy.json`](data/knowledge/canonical_defect_taxonomy.json) | `30` kanonische Defektklassen, `75` / `101` Muster (`DOM-001..`), `489` Multi-Defekt-Kombinationen, `796` Missionen (`373.248` / `373.740` Funktions-Defekt-Raum) | `sync_unified_multi_graph.py:L113` (`load_canonical_75_patterns`), `L271` (`load_canonical_101_patterns`), `L608` (`build_489_multi_defect_combinations`), `L703` (`load_373740_function_defect_eval_space`), `search_space_4d.rs:L79` | Speist die `4D/10D MAP-Elites`-Zellen, Defekt-Tripel (`CAP_02 x ACC_01 x AUTH_01`) und `PropertySpec`-Synthese |
| **B. Die 5 strikt getrennten Knowledge-Stores** | [`data/knowledge_stores/`](data/knowledge_stores/) (`codewissen/`, `dokuwissen/`, `graphwissen/`, `laufzeitwissen/`, `verifikationswissen/`, je mit `STORE_MANIFEST.json`) | Strikte Trennung gegen Halluzinations-Blending zwischen Quellcode-Mustern, Protokoll-Doku, Graph-Topologie, Laufzeit-Telemetrie und formalen Spezifikationen | `rust_controller/src/framework_adapters.rs:L40` (`enum KnowledgeStoreClass`), `scripts/indexing/verified_knowledge_store_reader.py`, `scripts/indexing/codewissen_selection_reader.py`, `sync_unified_multi_graph.py:L773` | Liefert typsichere Vorbedingungen, Invarianten-Templates (`build_20_propertyspec_templates` `L413`) und Kalibrierpaare |
| **C. Knowdit + Skry + MoveScanner Live-Fakten** | `/dev/shm/shadow_ipc/knowdit_facts.json` (`411 KB`, `683` `StaticDatalogFactNode`) + `skry_movescanner_gate_status.json` | Aus echten `.move`/`.mv`-Targets extrahierte `mut`-Shared-Objekt-Zugriffe, Capability-Checks, Taint-Sinks und Datalog-Warnungen | `scripts/knowdit_rex_ityfuzz_graph_engine.py:L179` (`run_knowdit_parser`), `L293` (`analyze_move_sources`), `L581` (`run_skry_and_movescanner_gate`), `vm_execution_bridge.rs:L54` (`KnowditEngineSummary`) | Steuert `[GraphActionLoop]` im Rust-Controller, erzeugt `FLAGS_MODULE`-Kanten in ArcadeDB/PGQ und hebt funktionsgranulare Leontief-Gewichte |
| **D. Cross-Protocol- & On-Chain-Registry** | [`data/knowledge/codex_model_router_8_couplings_specs.json`](data/knowledge/codex_model_router_8_couplings_specs.json) + [`sui_mainnet_live_registry.json`](data/knowledge/sui_mainnet_live_registry.json) | `8` verifizierte Cross-Protocol-Kopplungen (Flash-Loan $\to$ Oracle $\to$ Lending/CLMM) und Paket-/Objekt-Digests aller `17` Sui-Protokolle + `12` Pyth-Feeds | `framework_execution_matrix.py:L565` (`load_live_mainnet_registry_overrides`), `multi_protocol_aggregator.rs`, `scripts/pyth_price_info_reader.py` | Erzeugt reale Multi-Protokoll-PTB-Seeds (`[CrossProtocolPtbSynthesis]`) und 149-Byte-Pyth-Oracle-Payloads (`0` Fake-Hex) |
| **E. Symbolische & Episodische Regeln (PUMA / Sophia / Cognee / Cloud)** | `edge_memory/move_rules.metta`, `asi_arch_memory.db` (`6.214` Episoden), Cosmos DB `shadow-memory-cosmos`, Foundry IQ `shadow-memory-search` (`1536-d`) | MeTTa-Inferenzregeln, verifizierte Fehlversuchs-/Stagnations-Historie (`sophia_skipped=605`), UCB1-Arm-Penalties und Cloud-Vektor-Chunks | `edge_memory/puma_symbolic_engine.py`, `sophia_episodic_memory.py:L83`, `cognee_ecl_feedback.py:L72`, `scripts/ops/sync_swarm_and_architecture_memory.py` | Verhindert Wiederholung widerlegter Hypothesen (`S7_State_Cleaned_Negative_Cache`) und synchronisiert Schwarm-Wissen über Neustarts |

---

### § 34.3 Geschlossene 8-Glieder-Rückkopplungsschleife ($t \to t+1$) ohne Selbsttäuschung

Jede Iteration des Daemons (`[DAEMON ITERATION k]` in `rust_controller/src/main.rs`) durchläuft zwingend alle **8 Glieder**; bei jedem Fehler-, Timeout-, Mock- oder Ungrounded-Lauf erzwingt `bandit_policy.rs` **`reward = 0.0000`** und `record_pull = false`:

1. **Glied 1 — Quelle:** Statische Fakten (`knowdit_facts.json`, `kuzu_l2_w1_w10.arrow`) + Domänenkatalog (`advanced_domain_catalog.json`, `5` Knowledge-Stores) + `sheaf_tension_hotspots.json`.
2. **Glied 2 — Caller (Kognition $t$):** `couple_hebbian_sheaf_leontief_step` (`nonlinear_graph_engine.py:L1422`) berechnet die 7 Solver inkl. Cellular-Sheaf-Spannung und Three-Factor-Hebbian-Update.
3. **Glied 3 — Eingabe-Bus:** `write_canonical_leontief_sbf_and_arrow` (`L1182`) publiziert `leontief_atlas_priors.sbf` + `.arrow` atomar nach `/dev/shm/shadow_ipc/`; `project_decoupled_verifier_search_parameters` (`L1725`, `39,17 ms`) leitet daraus spezifische Suchparameter für alle Verifier ab.
4. **Glied 4 — Auswahl im Rust-Controller:** `mission_filter.rs:L446` (`match_leontief_prior_for_seed_with_fn`) + `scheduler.rs:L246` (`StrategyFamilyBandit`) + `scheduler_mmode.rs:L158` (`MapElitesGrid4D`) wählen das Paar `(Mission DT_xxxx, ToolArm)` (z. B. `NAVI_Prime::cross_margin_pool::repay_flash_loan`, `mission_score=1.3997`).
5. **Glied 5 — Reale Framework-Ausführung:** `vm_execution_bridge.rs` + `prover_smt.rs` + `parallax_fork.rs` führen das gewählte Binary nativ gegen `/srv/shadow/ref/move_targets/<target>` aus; bei potentiellen Treffern wird zwingend eine **gekoppelte Patched-Negative-Control (`UNSAT` / `0` Drain)** gegengeprüft.
6. **Glied 6 — Ehrliche Bewertung & Receipt-Writer:** `result_schema.rs:L577` (`apply_phi_anti_fp_filter`) + `bandit_policy.rs` bewerten den Lauf (`0.0` Reward für `NotApplicable`/`Timeout`/`Error`/`GUARDRAIL_BLOCKED`; positiver Reward ausschließlich für echte korroborierte Evidenz) und emittieren ein SHA-256-signiertes `[ClosedLoopReceipt]`.
7. **Glied 7 — Gedächtnis- & Graph-Leser:** `storage_router.rs` schreibt das Ergebnis in `shadow_ipc_bus.sqlite3`, `Sophia III` (`asi_arch_memory.db`), `Cognee-ECL`, `ArcadeDB` und `LAN-PC Neo4j` (`live_graph_analytics_and_sheaf_mutator.py`).
8. **Glied 8 — Nächste Entscheidung ($t+1$):** Aktualisierte `sophia_skipped`-Masken, `cognee_penalty`-Werte und Hebbian-Kanten verändern in Zyklus $t+1$ unmittelbar den Leontief-Adjoint-Vektor $y^{(t+1)}$ und die UCB1-Armauswahl.

---

### § 34.4 Architekturzeichnungen: $t \to t+1$ Leontief-Sheaf-Rückkopplung & Domänenwissen-Routing

```mermaid
flowchart LR
    subgraph StepT["Zyklus t: Kognition & 7-Solver-Leontief (Python / Jetson CUDA)"]
        S1["Knowdit + Skry + Kùzu CPG — (683 Fakten, 248k Knoten)"]
        S2["7-Solver Engine — (Leontief, Supra-DIIM, Eisenberg-Noe, — Woodbury, Max-Plus, d_PGQ, Sheaf)"]
        S3["5 Fail-Closed Guards — (rho < 0.99, Prior <= 0.20, SHA-256)"]
    end

    subgraph Bus["Zero-JSON SHM (/dev/shm/shadow_ipc/)"]
        B1["leontief_atlas_priors.sbf (0,09 ms) — leontief_atlas_priors.arrow (0,62 ms)"]
        B2["project_decoupled_verifier_search_parameters — (39,17 ms Parameter-Projektion)"]
    end

    subgraph Exec["Safe-Rust Controller & Verifier-Ausführung"]
        E1["mission_filter.rs + StrategyFamilyBandit — + 4D MAP-Elites + [GraphActionLoop]"]
        E2["Natives Tool-Execution — (Movy, Prover, Z3/cvc5, Skry, Revela, :9005)"]
        E3["Anti-FP Gate + Patched-Control — + ClosedLoopReceipt (reward=0 bei Stagnation)"]
    end

    subgraph Feedback["Gedächtnis & Plastizität -> Zyklus t+1"]
        F1["Sophia III (6.214 Episoden) — + Cognee-ECL + ArcadeDB + Neo4j"]
        F2["Three-Factor Hebbian Edge Update — (couple_hebbian_sheaf_leontief_step)"]
    end

    S1 --> S2 --> S3 --> B1
    B1 --> E1
    B1 --> B2 --> E2
    E1 --> E2 --> E3 --> F1 --> F2 --> S2
```

```mermaid
flowchart TD
    D1["advanced_domain_catalog.json — + canonical_defect_taxonomy.json — (30 Klassen, 101 Muster, 489 Combos)"]
    D2["5 Getrennte Knowledge-Stores — (code / doku / graph / laufzeit / verifikation)"]
    D3["knowdit_facts.json + skry_movescanner_gate — (Reale mut-Shared & Taint-Sinks)"]
    D4["sui_mainnet_live_registry.json — + 12 Real Pyth 149B Feeds"]
    D5["move_rules.metta + Sophia III — + Cosmos DB / Foundry IQ"]

    C1["373.248 Funktions-Defekt-Suchraum — (search_space_4d.rs + sync_unified_multi_graph.py)"]
    C2["Grounded SMT2 & Move-Spec Compiler — (invariant_synthesizer.rs:L565 + property_spec.rs:L218)"]
    C3["Cross-Protocol PTB Synthesizer — (multi_protocol_aggregator.rs + parallax_fork.rs)"]

    D1 --> C1
    D2 --> C2
    D3 --> C1
    D3 --> C2
    D4 --> C3
    D5 --> C1
```
