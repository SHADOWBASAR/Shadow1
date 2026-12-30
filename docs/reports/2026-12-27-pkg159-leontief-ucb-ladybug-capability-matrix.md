# PKG-159 Faehigkeitsmatrix: Leontief / UCB / Ladybug (2026-12-27)

**Auftrag:** task_id PKG159-MATH-GRAPH - Extraktion der tatsaechlich vorhandenen Leontief-/UCB-/Ladybug-Faehigkeiten aus unified_math_prob_core.py, nonlinear_graph_engine.py, scheduler.py, research/quality_atlas, edge_memory/ladybug_graph_engine.py, sync_unified_multi_graph.py, rust_controller/src (bandit_policy.rs, mission_filter/, scheduler_mmode.rs) und den kanonischen Plaenen.

**Arbeitsumfeld:** Worktree C:/Users/User/Desktop/Shadow1-openclaw-wt, Branch feat/openclaw-sync, HEAD de3307f6 (feat(pkg159): integrate movy06 master skills and devops updates). Geschrieben wurden ausschliesslich dieser Report und tests/test_pkg159_math_graph_matrix.py. Keine DB-/Produktivwrites, keine SSOT-/Dokukanon-Aenderung, kein Commit (F-27/F-28 gewahrt).

**Methode:** Quellverifikation im Worktree (Funktionslese + Selektions-Scans + Import-Checks) gegen die Kanon-Deklarationen (docs/00-MASTER-ARCHITECTURE-PLAN.md §§49.4-49.6, 61.3, 62.1; docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json; implementation_plan.md) sowie die Live-Readbacks des Owners und des Azure-Live-Checks vom 2026-12-27 (Inter-Session-Zusatzanforderungen). Alle Live-Zahlen sind zitierte Readbacks, in diesem Paket wurde selbst kein VM-Zugriff gefahren.

---

## 1. Leontief-Faehigkeiten (real im Code nachgewiesen)

| Faehigkeit | Quelle (Datei:Zeile, Worktree de3307f6) | Nachweis | Status |
|---|---|---|---|
| Sparse Primal/Adjoint (I-alpha*A)x=d und (I-alpha*A)^T y=c | src/sui_audit_workflow/nonlinear_graph_engine.py:278 solve_sparse_leontief_and_adjoint | Matrix-freie Neumann-Fixpunkt-Iteration, Zerlegung direct/first_order/second_order/higher_order, total_effort + adjoint_sensitivity | **real, getestet** |
| 5 Fail-Closed-Guards (Leontief) | nonlinear_graph_engine.py:278-367; research/quality_atlas/effort_leontief.py:38 _verify_five_leontief_guards | G1 rho(alpha*A) < 1-1e-10; G2 kappa_inf <= 1e12; G3 x,y >= -1e-9 endlich; G4 Residuen L1/Linf <= 1e-9 relativ; G5 strikte A[target, source]-Orientierung | **real, getestet** (Guard-1/3/4-Falltests gruen) |
| Supra-DIIM (3-Schicht) | nonlinear_graph_engine.py:866 solve_three_layer_supra_diim; Verdrahtung unified_math_prob_core.py:636-680 | Schichten L_liq/L_orc/L_obj, Inter-Layer-Omega, Resilienz K, Lag-B, Spektralradius-Reskalierung ab 0.92, Phasenumbruch gamma_crit = 0.5114, supercritical_cascade, protocol_inoperability | **real, getestet** (kalm/superkritisch) |
| Woodbury (Sherman-Morrison Rank-1) | nonlinear_graph_engine.py:975 sherman_morrison_woodbury_update; Verdrahtung unified_math_prob_core.py:738-768 | denom-Betrag >= 1e-6, Guard 4 (Residuum Linf <= 1e-9), max_rank1_updates=16 mit Re-Solve-Fallback | **real, getestet** |
| Max-Plus / Tropical | nonlinear_graph_engine.py:1105 solve_sparse_max_plus_tropical; 1218 compute_max_plus_h_hop_closure | Sparse O(h*|E|)-Solver, O(n)-Speicher (ersetzt 1,24-GB-OOM bei n=12.450), nicht-positive Log-Daempfung W_ij = log(min(max(g_ij,1e-12),1-1e-6)) < 0, streng negative Zyklensummen | **real, getestet** |
| 8-Subset-PTB-Synergie | nonlinear_graph_engine.py:2848 compute_ordered_8subset_ptb_synergy | Alle 2^3=8 Subsets fix geordneter 3-Schritt-PTB (M5: I1^I2->bot), paarweise Diskretions-Interaktionen, 3-Wege-Moebius-Synergie, Banzhaf-Marginale, E1-Prior-Cap [0.0, 0.20], evidence_class E1_SEARCH_PRIOR_ONLY | **real, getestet** |
| Leontief-UCB1-Ranking | src/sui_audit_workflow/scheduler.py:374 rank_targets_with_leontief_and_event_reset_ucb | Primal+Adjoint mit 5 Guards + zusaetzliche Adjoint-Guards (negativ/residuell fail-closed), dann Event-Reset-UCB-Ranking | **real, getestet** |
| Defensiver Leontief-Prior | scheduler.py:283 compute_defensive_leontief_prior | Cap 0.20/(1+visits), keine synthetischen Pulls/Rewards | **real, getestet** |
| 30-Klassen-Leontief-UCB1-Atlas | research/quality_atlas/release_learning.py:1161 synthesize_30_class_leontief_ucb1_priors, 1550 solve_real_edge_leontief_contagion, 2824 solve_live_dual_graph_leontief_contagion, 1662 build_cascade_protocol_boosts, 1715 DiscountedUcb1AuditQueue, 2188 plan_next_audit_assignments, 526 write_canonical_leontief_sbf_and_arrow, 814 export_live_leontief_atlas_priors, 849 ingest_controller_feedback | Komplette Writer-Pipeline Prioren -> Contagion-Solve -> Diskontierte UCB1-Warteschlange -> Planung -> Bus/Arrow-Export | **real im Code** ( produktive Wirkung siehe Abschnitt 6) |
| Fixed-Share-Discounted-Hedge | release_learning.py:117 FixedShareDiscountedHedgeCalibrator, 260 passes_out_of_sample_promotion_gate | Prequential Hedge mit Out-of-Sample-Befoerderungs-Gate | **real** |
| Rust-Leontief-Prioren | rust_controller/src/bandit_policy.rs:82 leontief_arm_prior, 62 damped_subcap_leontief_prior, 264 validate_and_cap_leontief_e1_prior; rust_controller/src/mission_filter/mod.rs:1369-1410 load_leontief_atlas_priors*, 2690 load_verified_jetson_leontief_priors; mission_filter/leontief_match.rs:130 match_leontief_prior_for_seed | Gedaempfte/Cap-Prioren + Seed-Matching gegen Atlas-Dok-Keys | **real** |
| Sparse-Contagion-Residuum (Rust) | rust_controller/src/scheduler_mmode.rs:858 SPARSE_LEONTIEF_RESIDUUM_TOLERANCE = 1e-9 | Guard-Toleranz single-sourced | **real** |

Zusaetzlich im Math-Kern (unified_math_prob_core.py, PKG-150) real vorhanden und im Zyklus gruen: Hodge-1-Flusszerlegung (Zeile 92), Bivariate-Copula-Zwei-Zeugen-Posterior Gate C (222, Frechet/SciPy/NumPy-Fallbacks), Eckhardt-Lee-Ensemble-Recall Gauss-Hermite 80 Punkte (294), Inhomogene Poisson-Rate Gauss-Legendre 80 Punkte (358), Markov-Zyklus (430), Bounded Bellman (473), Defect-Cluster-Flag-Matrix A..F und W1..W11 (1038-1056, parallax_ptb_synthesizer_status DECLARATIVE_ONLY_NO_EXECUTION_CONTRACT), Thompson-Parallel-Worker-Spread (1098). Der Gesamtzyklus run_unified_math_prob_cycle (596) laeuft mit Status SUCCESS und schema_version pkg150_unified_math_prob_v1 (Test nachgewiesen). In nonlinear_graph_engine.py zudem: solve_eisenberg_noe_clearing (934), structural_path_analysis (1359), bilevel_stress_test_lp (1529), qfHRR-Codierung/Bindung/Bundle/Kosinus/SIC (1695-1814), Konforme Schwellen/Abstention (1903/1930), Hebbian-Sheaf-Leontief-Kopplung (2191/2269/2392), HypergraphTHFProjector (369).

## 2. UCB-Faehigkeiten

### 2.1 Die 6 UCB1-/Bandit-Varianten (Master-Plan 49.6.1 deklariert; Ist-Zustand Worktree)

| # | Variante | Quelle | Ist-Zustand im Worktree de3307f6 |
|---|---|---|---|
| 1 | Rust Core DiscountedUcbArmState | crates/scheduler/src/lib.rs:34 (gamma 0.95:6, Reserve 0.15:5) | real; zusaetzlich EventResetUcbArmState:190, E1PriorWeight.clamped:73, EventSoftReset:87, ParetoFitness5D/10D, PrequentialHedgeCalibrator:101, scheduler_event_reset_schema_json:261 |
| 2 | Rust StrategyFamilyBandit (6 Strategie-Familien) | rust_controller/src/scheduler.rs:251; 15%-Reserve erzwungen :420-423 (Periode round(1/0.15)=7) | real |
| 3 | Rust Ucb1Bandit (Contextual Tool-UCB) | rust_controller/src/scheduler.rs:613; discount_factor-Default = CANONICAL_UCB_GAMMA (default_discount :634-637) | real; **F-11 im Worktree behoben** (gamma einheitlich 0.95, nicht mehr 0.98); cognee_penalty_offset, AdapterHealthRegistry, target_coverage_high_water eingebettet |
| 4 | Python ContextualBanditScheduler (5 Strategie-Familien) | src/sui_audit_workflow/triplet_matrix_and_control.py:191 STRATEGY_ARM_SPECS; _SCHED_UCB_GAMMA = 0.95 (:49) | real; geimpfte Prioren prior_pulls=1.0, prior_reward_sum 0.83-0.92; **Doku-Drift: Master-Plan 49.6.1 dokumentiert historisch gamma=1.0** |
| 5 | Python Ucb1Bandit (9 Tool-Arme) | src/sui_audit_workflow/scheduler.py:144; DEFAULT_GAMMA = CANONICAL_UCB_GAMMA = 0.95 (:21) | real; **F-12 im Worktree behoben**: penalize_arm (:204) justiert separaten penalty_offset klemm [-0.40, 0.0] ohne update_reward (kein Pull-/Step-Inkrement; Test nachgewiesen); **Doku-Drift: Master-Plan dokumentiert historisch gamma=1.0 + F-12** |
| 6 | Movy LibAFL-Booster (MoveFuzzInputScore) | external_frameworks/movy/crates/movy-fuzz/src/sched.rs:83-89 | real; **F-09 im Worktree behoben**: Zweige jetzt absteigend sortiert (mcs >= 8 -> /4, >= 4 -> /3, >= 2 -> /2; alle erreichbar; Test nachgewiesen); UCB1-Bridge S_derived bleibt |

### 2.2 Event-Reset UCB und Discounted UCB1

- **EventResetUcbBandit** (scheduler.py:306): nicht-diskontiert waehrend stabiler Epochen, 80%-Soft-Reset strikt bei echtem Package-Digest-/Upgrade-Trigger (Retention-Klemme [0.10, 0.95]), unbesuchte Arme deterministisch nach begrenzter Leontief-Adjoint-Leverage (Cap 0.20/(1+v)) ohne fabrizierte Pulls, unbesuchter Score 1.000.000 + Prior. Harmonisiert 1:1 mit crates/scheduler/src/lib.rs::EventResetUcbArmState (:190; set_leontief_prior :215, record_grounded_step :220, apply_event_soft_reset :236, score :249). Beide Seiten getestet bzw. statisch verifiziert.
- **Kanonische Konstanten single-sourced:** CANONICAL_UCB_GAMMA = 0.95 (scheduler.py:21, rust scheduler.rs:16), UCB1_DISCOUNT_GAMMA = crate::scheduler::CANONICAL_UCB_GAMMA (scheduler_mmode.rs:855), UCB1_EXPLORATION_RESERVE_RATIO = shadow_scheduler::MANDATORY_EXPLORATION_RESERVE = 0.15 (:850, single-sourced aus Crate-Commit 19b9e17), 15%-Reserve via total_steps % 7 == 0 (argmin n_i(gamma)).
- **Reward-Gewichte:** 0.35 Coverage / 0.25 SMT-IG / 0.30 orthogonaler Zeuge / -0.10 Dauer (scheduler.py:25-33); Gate-B-Zwei-Zeugen-Bayes (0.15, 0.90, 0.10) -> 0.934615 >= 0.9346 (scheduler.py:98; Test nachgewiesen).
- **Thompson-Spread:** select_parallel_worker_arms_thompson (unified_math_prob_core.py:1098) - Worker 0 = UCB-Leader (mode event_reset_ucb), Worker 1..k = Beta-/Gauss-Posterior-Stichproben (mode thompson_posterior_sample); Test nachgewiesen. Entspricht der M-24-Deklaration "Event-Reset Contextual C2UCB + Thompson-Spread".

### 2.3 6-Klassen Outcome-Policy (bandit_policy.rs)

BanditOutcomeClass (rust_controller/src/bandit_policy.rs:667) - "The 6 canonical 12.6 Bandit Outcome Classes plus explicit Rust crash/panic handling", 7 Enum-Varianten (6 kanonische Klassen + CrashPanic als explizite Splitterklasse von TechnicalErrorOrTimeout):

| Klasse | Reward | Pull/Sonstiges |
|---|---|---|
| RetroactiveFpRejection (Klasse 6) | 0.0 | Cognee-Penalty-Delta -(0.15*fp_count).clamp(0.15, 0.40) also [-0.40, -0.15]; Sophia-Negative-Cache-Trigger |
| TechnicalErrorOrTimeout / CrashPanic (Klasse 1) | 0.0 | should_record_pull=false (abbruch ausstehender Auswahl), AdapterHealth degradiert; F-53: Skry-Exit-1 (Regelverletzungen) und Movy-Finding-Exit-1 werden NICHT als TechnicalError gewertet |
| RefutedByProofOrTrace (Klasse 3) | 0.30 | einmalig pro 6-Tupel SophiaMissionKey, nur bei geerdeter Provenance (TARGET_BOUND_COMPANION_SPEC, BYTECODE_GROUNDED_SMT2) und non-vacuous Proof; Sophia-Negative-Cache; Wiederholung -> StagnantRepeat |
| NewRelevantCoverage (Klasse 2) | [0.10, 0.25] | nur bei strikt positivem Netto-Neu-Eindeutigkeits-Delta (0.10 + 0.15*(delta/64)).clamp(0.10, 0.25), High-Water-Mark-Sync |
| ConfirmedWitness (Klasse 4) | E3-Bounty 1.00 / E2-technisch <= 100 USD 0.85 / Zeuge 0.75 | counts_as_witness=true |
| StagnantRepeat (Klasse 5) | 0.0 | AntiLoopCircuitBreaker-Stagnationstrigger |

Kalibrierungs-/Synthetic-/Ungeerdete-Laufen bleiben hinter der 0.0-Barriere (should_record_pull=false, keine High-Water-Verschmutzung). Hinweis Doku-Drift: Master-Plan 49.6.2 dokumentiert aeltere Klassennamen (TimeoutOrInfraFailure, ContradictedOrFalsePositive, DuplicateCorroboration, GroundedZeroDelta, GroundedProgress, GroundedWitnessOrProof) und historische Zeilen 410-571; der Worktree-Code hat die Klassen weiterentwickelt (obige Ist-Namen ab Zeile 667).

### 2.4 C2UCB - Deklaration vs. Implementierung

"Event-Reset Contextual C2UCB" ist als Architekturbegriff im Master-Plan deklariert (49.4-49.6: "src/sui_audit_workflow: Solver-Portfolio & Scheduler mit Event-Reset Contextual C2UCB + Mission Filter"; M-24-Kante "Event-Reset C2UCB Arm-Wahl" SUI -> RUST; 5835 "Rust Controller (28 Crates + monitor): Event-Reset Contextual C2UCB + Thompson-Spread"). Im Code existiert kein Literal-Symbol "C2UCB"; der deklarierte Mechanismus ist implementiert als Event-Reset-UCB (Py + Rust-Core-Crate) plus Kontext-Prioren (catalog_arm_prior/decayed_catalog_prior bandit_policy.rs:29/52, Leontief-Prioren) plus Thompson-Spread. Begriffliche Deklaration und Code-Mechanismus passen zusammen; das Akronym selbst ist nur Dokumentationssprache.

## 3. Ladybug-Faehigkeiten (Code-Ist-Stand)

edge_memory/ladybug_graph_engine.py (LadybugDB 0.24.0, 254 KB) - deklariert und im Code vorhanden:

- **4-Maps-Schema** (Program, State, Economic, Causal) + Dual-Graph-Trennung (ProtocolGraph vs ExecutionGraph); 37 Node-Tabellen (ALL_NODE_TABLES) inklusive AstNode, CfgBlock, TaintFlow, DefectClass30, MissionTripletNode, DualGraphNode, DomainPatternNode, MultiDefectComboNode, CogneeFeedbackNode, VerifiedBounty, SophiaEpisode, MovyFunctionNode, L2WTargetNode, MigrationReceiptNode.
- **8 kanonische Datalog-CPG-Kanten** (A[target, source]): WRITES_SHARED, READS_FEED, GUARDS, UPGRADED_FROM, PINNED_TO, TAKES_CAP, CHECKS_SENDER, WRAPS_OBJECT; **5 erweiterte Flusskanten**: CALLS_CPG, TAINT_REACHES, PRODUCER_TO_PROPAGATOR, PROPAGATOR_TO_MONETIZER, TESTS_PROPERTY; **AST/CFG/CPG-Paritaetskanten**: AST_CHILD, CFG_NEXT, DATA_DEP, CPG_CALLS, CPG_ACQUIRES, TAINT_SOURCE_OF, TAINT_SINKS_INTO; 9 Kuzu-Superset-Rel-Tabellen (u.a. CausalChainEdge, DualGraphEdge, MovyCallsEdge) und 5 Cross-Layer-Tabellen (u.a. PATTERN_MATCHES_CPG, L2_EVIDENCE_FOR). Alles per Import-Test verifiziert.
- **Tritemporaler 3-Zeiten-Vertrag** (imported_at, describes_code_at, modeled_effect_lag), content_digest != run_id, halboffene Gueltigkeitsintervalle mit automatischer STALE-Markierung.
- **NaviX** disk-backed HNSW Vektorindex FLOAT[64] + FLOAT[1536] mit ehrlichem Kosinus-Fallback offline.
- **Atomic Zero-JSON Arrow-IPC-v2-Publisher** (privat 0o700 .locks/, Write-Temp + fsync + os.replace()), kompatibel zu rust_controller/kuzu_cache.rs.
- **PKG-148-Migration**: additiv, idempotent, des historischen Kuzu CFG/L2/W1-W10-Snapshot-Universums (kuzu_l2_w1_w10_index.json, kuzu_cpg_projection.arrow, BQ/Neo4j/Kuzu-JSON-Exporte, AST/CFG/CPG-Buendel) nach L2WTargetNode/CpgNode/AstNode/CfgBlock/TaintFlow mit SHA-256-canonical_finding_key-Dedup (legacy blake3-bewusst), CR2/CR3-Haertung (monotone receipt_seq, Einmal-Lesen unveraenderlicher Bytes).
- **MigrationReceiptNode**: persistierter Writer->Reader->Effect-Migrations-Receipt, den eine Read-Only-Verbindung verifizieren kann (Test: Textvertraege vorhanden).
- **Kanonical_W1_TO_W10_KEYS** (ladybug:173, byte-identische Paritaet zu edge_memory/sync_unified_multi_graph.py:3313): W1_UNCHECKED_SHARED_OBJECT, W2_VERSION_GUARD, W3_ORACLE_BOUNDARY, W4_LAG_WINDOW_BREAKER, W5_CAPABILITY_OWNERSHIP, W6_CAPABILITY_LEAK, W7_PRECISION_ARITHMETIC, W8_REENTRANCY_HOT_POTATO, W9_STALE_TAINT_FLOW, W10_UPGRADE_STORAGE_MISMATCH. **Kein W11-Schluessel im Code** (L2_MIGRATION_KIND = kuzu_l2_w1_w10_to_ladybug).
- **Pybind11-Kollisions-Guard**: ladybug wird nicht geladen, wenn kuzu im selben Python-Prozess bereits importiert ist.

sync_unified_multi_graph.py (496 KB): kanonische W1..W10-Paritaet, 30 DefectClassSpec A1..F5, Combo-Ranks, ArcadeDbMultiModelBridge (:1636), idempotente MERGE-Writer fuer DomainPatternNode (101) & MissionTripletNode (796, pruned), DualGraphNode (174), MultiDefectComboNode, CogneeFeedbackNode (begrenzt auf letzte 256 Insights gegen Buffer-Pool-Pin-Erschoepfung), SophiaEpisode (ArcadeDB-Dokumenttyp), Legacy-Normalisierung non-destructive.

**Graph-Store-Klassifikation (DuckPGQ / ArcadeDB / FalkorDB):** DuckPGQ (shadow_pgq.duckdb) ist im Hot-Path strikt READ-ONLY (SHADOW_DUCKPGQ_READ_ONLY=1, sync_unified_multi_graph.py:4928-5010) mit rowid-CSR-Segfault-Haertung und missing != measured_zero; die pgq-CSR-Tabellen (pgq_nodes/pgq_edges/pgq_sink_distances, shadow_pgq_csr.sqlite3) stehen laut pkg157 N10 nur auf VM2 (1.473/3.030/1.473), auf VM1 fehlen sie. ArcadeDB wird ueber die ArcadeDbMultiModelBridge (sync:1636) mit erzwungenem Loopback-Endpoint und SophiaEpisode-Dokumenttyp angebunden (Backend-Routing local_arcadedb_http_duckpgq_kuzu, sync:2000-2029). FalkorDB hat einen ehrlichen Provisioning-Status-Hook probe_falkordb_status (sync:5016, erwartete Version 6.2.1): NOT_PROVISIONED ist ein ehrlicher Befund (Binary absent + Endpoint geschlossen), niemals ein Fake-OK (sync:4931-5055).

**Kuzu->Ladybug/Neo4j-Funktionslandkarte (geplante Nachfolge, real verdrahtet):**

| Historische Kuzu-Funktion | Nachfolge in Ladybug/Neo4j | Caller/Reader-Effekt | Messwert/Nachweis |
|---|---|---|---|
| resolve_l2_graph_backend / open_l2_graph_store (edge_memory/kuzu_cpg_engine.py:7118/7132) | Strangler-Fig-Router: SHADOW_L2_GRAPH_BACKEND (ladybug/kuzu) explizit; sonst Ladybug, falls Kuzu nicht geladen ist; Kuzu nur Legacy-Fallback (F-28: kuzu_*-Archive unangetastet) | Einheitlicher Store-Opener fuer edge_memory + scripts | Router-Code verifiziert; pkg149 (3d6f3bb6) |
| Kuzu-L2-Cypher W1-W11 (scripts/shadow_movy_l0_l9_engine.py:1109-1259; Master-Plan 49.5.3) | PKG-148-Migration nach L2WTargetNode/CpgNode/AstNode/CfgBlock/TaintFlow + CANONICAL_W1_TO_W10_KEYS (ladybug:173) | Reader: rust_controller/kuzu_cache.rs lock-free /dev/shm-Index (schema_version >= 2); mission_filter W-Hints | Historische Live-Treffer 1.152 gesamt (W1=497, W3=302, W4=190, W8=119, W10=19, W5=18, W9=6, W6=1, W2/W7=0; Master-Plan 49.5.3); Ladybug-Arrow VM1 58.231 / VM2 75.498 Zeilen |
| _extract_ast_cfg_cpg_bundle (kuzu_cpg_engine.py:6158, tree-sitter) | Ladybug upsert_ast_node / upsert_cfg_block / upsert_taint_flow (:1649/1690/1725) + link_cfg_next / link_data_dep / link_taint_reaches (:1787/1818/1844) | ingest_movy_repo_graph (:2355) + _historical_migration-Kontrakt | VM2 AstNode 919.155 / AST_CHILD 919.183 belegt; CFG/DATA/TAINT produktiv 0 (Abschnitt 4) |
| Kuzu CpgVectorNode FLOAT[64] | NaviX-HNSW ensure_vector_indexes / ensure_hnsw_vector_indexes (:1966/2002), query_similar_cpg_nodes (:2006), query_array_cosine_similarity (:2078) | Reader: mission_filter/cpg_boost.rs Katz-/KNN-/Bridge-Hub-Boosts | ehrlicher Kosinus-Fallback offline (kein Fake-Index) |
| Kuzu-Algorithmen/WCOJ | query_wcoj_oracle_shared_cycles (:2138), query_multi_hop_exploit_chains (:2294), query_fts_bm25 (:2224), run_graph_algorithm (:1007) | Verifier-Suche, Hypothesen-/Exploit-Pfade | - |
| Kuzu Dual-Graph L1/L2 (160 Nodes/92 Edges, kuzu_cpg_engine-Header) | Neo4j L3 Dual-Graph: sync-MERGE DualGraphNode (174)/DualGraphEdge + dual_graph_state.json; LAN-PC 192.168.178.61:17687; bolt://127.0.0.1:7687 Default | Reader: mission_filter neo4j_visit_and_ucb1_map (mod.rs:1968ff) speist UCB1-Besuche/Scores | Capsule: dual_graph_state.json 1,22 MB |
| Kuzu-TTL/STALE-Logik | Ladybug tritemporal: query_active_nodes_for_version (:1884), mark_stale_on_upgrade (:1907), invalidate_stale_on_upgrade (:1952) | Upgrade-Diff-Reader rust_controller/src/main.rs:3403 (missing_version_guards) | - |
| quarantine_torn_kuzu_wal_if_sigsegv (kuzu_cpg_engine.py:1321) | entfaellt fuer Ladybug; stattdessen pybind11-Kollisions-Guard import_ladybug_module (ladybug:283-291, verweigert ladybug bei geladenem kuzu) | - | F-28: keine Resets |

**Neo4j/ArcadeDB L3 (Kuzu-Nachfolge ausserhalb des L2-Hot-Path):** Neo4j L3 erhaelt die kognitiven Bruecken via idempotente MERGE (DomainPatternNode 101, MissionTripletNode 796, DualGraphNode 174, MultiDefectComboNode, CogneeFeedbackNode <= 256, sync:2169-2228) und SophiaEpisode als ArcadeDB-Dokumenttyp (:1748/1873). ArcadeDB ist Multi-Model (Cypher/Bolt :7687, HTTP :2480, Postgres-Wire :5432, sync:1639-1660) mit erzwungenem Loopback-Endpoint; resolve_standalone_bolt_endpoint (sync:1991) waehlt den aktiven L3-Endpoint mit <200-ms-Circuit-Breaking und lokalem ArcadeDB-Fallback. DuckPGQ uebernimmt BigQuery-Offline-Spiegel (load_native_bq_offline_tables_into_duckpgq_and_neo4j, sync:2884).

## 4. W1..W10/W11-Status (Live-Readbacks 2026-12-27)

Quellen: Owner-Readback (Inter-Session), Azure-Live-Check (Inter-Session), SWARM_AND_ARCHITECTURE_CAPSULE.json (pkg157_live_architecture_sync_2026_12_27.proven_live_gaps_to_close), Master-Plan 62.1/6413, pkg157-Report 2026-12-26 (N1/N10).

**Struktur belegt, Tiefe fehlt (VM2, Owner-Readback):**

- AstNode = 919.155, AST_CHILD = 919.183 (belegt)
- CFG_NEXT=0, DATA_DEP=0, TAINT_SOURCE_OF=0, TAINT_REACHES=0, TAINT_SINKS_INTO=0, TaintFlow=0
- Kognitive Brueckentabellen/Relations = 0: VerifiedBounty, SophiaEpisode, CogneeFeedbackNode, DualGraphNode, MultiDefectComboNode, DomainPatternNode, PATTERN_MATCHES_CPG, UPGRADED_FROM=0, CausalChainEdge, MovyFunctionNode, MovyCallsEdge

**Azure-Live zusaetzlich (beide VMs, Ladybug-DB-Store):** 71 Tabellen vorhanden (Schema steht), aber CFG_NEXT/DATA_DEP/TAINT_*/UPGRADED_FROM und fast alle kognitiven Bruecken auf beiden VMs = 0; VM1 DefectClass30=0 trotz Summary30 (Schema/Summary ohne Zeilen).

**W-Predikat-Messwerte nach Store getrennt (keine Vermischung von Readbacks):**

| Store | Quelle / Messfenster | W1 | W2 | W3 | W4 | W5 | W6 | W7 | W8 | W9 | W10 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| kuzu_l2_summary.json (Legacy-Summary /dev/shm; Writer scripts/ops/generate_rich_kuzu_l2_arrow_and_index.py:8 + scripts/shadow_movy_l0_l9_engine.py:64, lock-free Reader Orchestrator:6200) | PKG159-AZURE-LIVE Run d15cdb70, Messfenster 2026-12-27T05:14-05:33Z; nodes=178/edges=101 | 101 | 101 | 101 | 101 | 0 | 0 | 0 | 0 | 0 | 0 |
| lbug_l2_w1_w10.arrow (Ladybug Arrow IPC, VM1/VM2) | Owner-Readback Hauptchat message 7b78ea17, 2026-12-27 | 20.740/25.360 | 33-44 | 983/1.920 | 3.213/3.448 | 6.774/10.478 | 2.664/3.566 | 4.437/5.230 | 1.710/3.823 | 10/0 | 17.578/21.640 |

Lesart und Revisions-/Messunschaerfe: Die Nullwerte W5-W9 und W10_UPGRADE_STORAGE_MISMATCH=0 gelten NUR fuer den Legacy-Kuzu-Summary-Store (kuzu_l2_summary.json), nicht fuer den Ladybug-Arrow-Store - dort sind W5..W10 positiv besetzt (z. B. W5=6.774/10.478, W6=2.664/3.566, W7=4.437/5.230, W8=1.710/3.823, W10=17.578/21.640). Im Ladybug-Arrow-Store bleiben nur W2 (33-44) und W9 (VM1 10 / VM2 0) duenn. Im Legacy-Summary entspricht W1-W4 je 101 exakt der dortigen Edge-Gesamtzahl (101) - der Legacy-Summary diskriminiert die W-Predikate offensichtlich nicht (Datenqualitaetsbefund, keine Hochstufung). Summenabgleich Ladybug-Arrow: VM2 ist deckungsgleich mit 75.498 (inkl. W2=33); VM1 ergibt 58.109 zuzueglich W2 (58.142-58.153), gegenueber 58.231 (Master-Plan 62.1/M-24) verbleibt eine Restdifferenz von ca. 78-122 Zeilen als Snapshot-/Zeitpunkt- und Revisionsunschaerfe zwischen den Readbacks (dokumentiert, nicht als Widerspruch hochgestuft). Gesamtzahlen: VM1 58.231 / VM2 75.498 Zeilen (Master-Plan 62.1/M-24).

**W11 OFFEN**: W11-Schema/Writer/Reader weiterhin OFFEN (Capsule pkg158 open_blockers); W11 existiert nur historisch als Kuzu-L2-Cypher W11_PUBLIC_PACKAGE_ENTRY ("source-visibility hint, not a witness", scripts/shadow_movy_l0_l9_engine.py:1667-1678) und als Cluster-Schluessel W1..W11 in der Defect-Cluster-Flag-Matrix (unified_math_prob_core.py:1055).

**W-Vokabular-Drift (Doku-Risiko):** historische Kuzu-Engine benennt W9_DYNAMIC_FIELD_COLLISION / W10_OBJECT_WRAPPING_UNVERIFIED (shadow_movy_l0_l9_engine.py:1575/1580), die kanonischen Ladybug-Keys heissen W9_STALE_TAINT_FLOW / W10_UPGRADE_STORAGE_MISMATCH (Master-Plan 49.7 dokumentiert die W1-W10-Doppelnennung).

**Root Cause (pkg157 N1/N10, 2026-12-26):** vm2_static_decompile_loop.py haelt ladybug_cpg_v27.lbug dauerhaft im RW-Modus offen (checkpoint/apply/WAL-Locks) -> VM1 RO-Reader scheitert an "Cannot open database in read-only mode while checkpoint recovery is pending", VM2 an "Buffer pool is full"; zusaetzlich RAM-Leck 18,89 GiB RSS auf VM2. LadybugDB 0.24 selbst funktioniert (ladybug_dual_graph.lbug 0,01 s OK, Arrow 58k/75k Zeilen OK).

## 5. Kognitive Brueckentabellen: deklarierter Writer vs. produktive Wirkung

| Ebene | Ist-Zustand | Beleg |
|---|---|---|
| Schema deklariert | **vorhanden** | ladybug ALL_NODE_TABLES/ALL_REL_TABLES (Import-Test), CREATE NODE TABLE DDL ladybug_graph_engine.py:1183-1259 (MovyFunctionNode, DualGraphNode, DomainPatternNode, MultiDefectComboNode, CogneeFeedbackNode, VerifiedBounty) |
| Writer-Code deklariert | **vorhanden** | sync_unified_multi_graph.py idempotente MERGE (DomainPatternNode 101, MissionTripletNode 796, DualGraphNode 174, MultiDefectComboNode, CogneeFeedbackNode <= 256, SophiaEpisode ArcadeDB) |
| Produktive Population | **0 auf beiden VMs** | Owner-/Azure-Live-Readback: VerifiedBounty/SophiaEpisode/CogneeFeedbackNode/DualGraphNode/MultiDefectComboNode/DomainPatternNode/PATTERN_MATCHES_CPG/CausalChainEdge/MovyFunctionNode/MovyCallsEdge = 0 |
| Trennung | **deklarierter Writer existiert, produktive Wirkung fehlt** | Owner-Anweisung: Matrix muss deklarierten Writer und produktiv fehlende Wirkung strikt trennen - erfuellt in dieser Tabelle |

Fazit: Die Brueckentabellen sind keine Papierarchitektur (Schema + Writer sind real verdrahtet), aber produktiv leer. VM1 DefectClass30=0 trotz Summary30 zeigt denselben Befundmuster: Zusammenfassungen zaehlen Kataloge, Tabellen bleiben unpopuliert. Keine Hochstufung ohne produktive Writer->Reader->Effect-Belege.

## 6. Writer->Reader->Effect-Ketten

### 6.0 UCB-Kombinations-Feedback: Rust CSV-Writer -> Python Arrow-Projektion (real verdrahtet)

- **Rust-Writer:** rust_controller/src/main.rs:1522 append_ucb_combination_feedback (Aufruf :8199) schreibt ipc_ucb_combination_feedback.csv (:1549) als ZERO-JSON/FAST-IPC-Append (/dev/shm bzw. ipc_dir); Spalten ts_utc, run_id, protocol, module_fn, defect_triple_id, strategy_arm, reward_class, is_support, weight, verified_delta, calibration_only. Klassen-Mapping: NewRelevantCoverage -> CLASS2_COVERAGE (w=0.25), RefutedByProofOrTrace -> CLASS3_REFUTED (w=0.30), ConfirmedWitness -> CLASS4_CONFIRMED (w=0.90), RetroactiveFpRejection -> CLASS6_FALSIFIED_FP (w=0.35); CrashPanic/TechnicalErrorOrTimeout/StagnantRepeat werden nicht geschrieben; Kalibrierungslaeufe werden uebersprungen (0.0-Barriere).
- **Python-Reader/Projektor:** edge_memory/sync_unified_multi_graph.py:8440-8531 snapshot-validiert eine komplette CSV-Generation (ein offener Deskriptor begrenzt die Generation; size/mtime-Stabilitaet intra- und post-parse - "Unstable or incomplete CSV generation" bzw. "CSV changed during validation" lehnen die komplette Generation ab, kein gemischter/partieller Snapshot), bildet den SHA-256-Generations-Hash, prueft Schema, erlaubte Klassen mit erwartetem is_support, Kalibrierungsfilter und Weight/Delta-Endlichkeit, nimmt die letzten 2000 Zeilen, staempelt source_generation_sha256 + source_format=CSV und publiziert atomar ucb_combination_feedback.arrow (:8518; tempfile + fsync + os.replace) - kein stale Arrow-Receipt bei CSV-Drift.
- **Reader-Receipts, Generation und next-arm:** research/quality_atlas/release_learning.py:2140-2181 (DiscountedUcb1AuditQueue) validiert Reader-Receipts vollstaendig fail-closed: missing_receipt_coverage (jeder konsumierte Step muss belegt sein), receipt_coverage_overlap (keine Doppelbelegung), exploration_reserve_undercounted (gemeldete exploration_pulls muessen der 15%-Reserve-Historie exakt entsprechen); erst danach wird eine neue leontief_ucb1_generation veroeffentlicht (Status SUCCESS, Publish/Rollback-Transaktion :2234ff, :2410) mit leontief_ucb1_assignment als next-arm-Zuweisung (rank/step/target_key/is_exploration/channel) und leontief_ucb1_receipt (reader_id, total_steps, exploration_pulls, verified). Rust mission_filter (load_verified_leontief_ucb1_next_assignments) liest die next-arm-Zuweisungen verifiziert (64-Hex-sha, TTL) und steuert die Live-Missionswahl (RANK0-Bonus 0.30).
- **Trennung Assignment-Zeilen vs. Wirkung:** leontief_ucb1_assignment-Zeilen (Planungs-/Vertragsschreibseite) und Effect-Status werden getrennt ausgewiesen: Zeilen-Existenz ist kein Wirkungsbeleg. Produktive Wirkung (effect_*-Spalten, exploitation_selections, ipc_framework_observations) bleibt MISSING bzw. 0 (siehe 6.3); fehlende Wirkung/MISSING ist damit getrennt von der Zeilen-Verfuegbarkeit zu bewerten und blockiert jede Hochstufung.

### 6.1 Leontief-UCB1-Bus (PKG-148) - vollstaendige Vertragskette im Code

- **Writer (Python):** research/quality_atlas/release_learning.py:2225 plan_next_audit_assignments -> leontief_ucb1-Bus; scripts/ops/shadow_graph_feedback_loop.py:946; scripts/ops/shadow_multi_graph_feedback_daemon.py:18.
- **Bus-Vertrag (STRICT SQLite):** rust_controller/src/mission_filter/mod.rs:2843 ff. - LEONTIEF_UCB1_BUS_SCHEMA_VERSION=1, Tabellen leontief_ucb1_generation / leontief_ucb1_assignment / leontief_ucb1_receipt mit exakter Spaltenpruefung via PRAGMA table_info (verify_leontief_ucb1_bus_table), generation enthaelt gamma, exploration_reserve_ratio, primal/adjoint-Rel-Residuen, receipts_verified und **6 Effect-Spalten** (effect_sequences_differ, effect_improved_boosted_targets, effect_boosted_target_count, effect_mean_boosted_rank_delta, effect_exploitation_selections, effect_distinct_exploitation_targets); receipt enthaelt reader_id, total_steps, exploration_pulls, verified.
- **Reader (Rust):** mission_filter/mod.rs:3165 load_verified_leontief_ucb1_next_assignments - 64-Hex-snapshot_sha256 fail-closed, Frische-TTL 240 s (LEONTIEF_UCB1_GENERATION_TTL_SECS) mit Clock-Skew-Toleranz 30 s, max. 24 Live-Kandidaten (LEONTIEF_UCB1_MAX_LIVE_CANDIDATES), Rank0-Boost LEONTIEF_UCB1_LIVE_RANK0_BONUS = 0.30 (:3788), LeontiefUcb1EffectSummary fuer den Daemon-Log.
- **Bewertung:** Writer->Reader->Effect ist auf Bus-Ebene **vollstaendig vertragsfaehig implementiert** (Tests: statische Vertragspruefung gruen).

### 6.2 Ladybug-Migrationskette

MigrationReceiptNode: persistierter, RO-verifizierbarer Writer->Reader->Effect-Receipt der PKG-148-Migration (ladybug_graph_engine.py Header + DDL).

### 6.3 Produktive Wirkung - Live-Luecken (Azure-Live/Owner-Readback 2026-12-27)

- knowledge_stores_active=2/5: nur 2 der 5 Wissens-Stores (dokuwissen/codewissen/laufzeitwissen/verifikationswissen/graphwissen) sind produktiv aktiv - nicht alle 5 live.
- ipc_movy_control: VM1=0 vs VM2=46 Zeilen (Writer auf VM2 aktiv, VM1 ohne Wirkung; pkg157 N7 dokumentierte damals 0/0 - VM2 hat seitdem erste Writer-Spur).
- ipc_framework_observations=0 auf beiden VMs -> die Live-Kombinationsevaluation (Einzel-Tool vs. Ladybug-W1..W10->Movy->Triple-SMT vs. Revela/Skry/MoveScanner->Prover->PARALLAX) speichert keine Ergebnisse; UCB1/Leontief koennen datengetrieben keine erfolgreichsten Kombinationen waehlen (pkg157 N10 Abnahmekriterium offen).
- VM1 INVALID_REPORT-Serie vs. VM2 COMPLETED (WAL-PTB-Feedback, pkg157 N6).
- Cognitive-Ring-Gesamtkette OFFEN: implementation_plan.md:5498 "Cognitive Ring (Komponenten vorhanden; durchgehende Writer->Reader->Effect-Kette OFFEN)"; 5514 LBUG -.-> "Cognitive Writer->Reader->Effect OFFEN" -> COGRING.

### 6.4 Python/sui_audit_workflow-Rueckkopplung (Rust -> IPC -> Python-Reader -> Steuerung)

- **Reader-Funktionen (src/sui_audit_workflow/nonlinear_graph_engine.py):** _resolve_ipc_child_safe (:2556), _load_decoupled_ipc_priors (:2576), _load_decoupled_sheaf_hotspots (:2599), _compute_cross_protocol_contagion_pairs (:2613), project_decoupled_verifier_search_parameters (:2702), read_pkg99_knowledge_vector_decision (:2019).
- **Konkrete Caller und Reader-Effekt:**
  - src/sui_audit_workflow/framework_execution_matrix.py:680-698 build_nonlinear_verification_plan importiert project_decoupled_verifier_search_parameters (:686), resolviert Protokoll-Bytecode (.mv) und baut den nichtlinearen Verifikations-DAG mit search_params["verifiers"] - die IPC-Prioren steuern also die Verifier-Auswahl/Suchparameter der Pruefkampagne.
  - scripts/movy_dual_solver_sync_orchestrator.py:4453-4471 nutzt denselben Projektor zum Ziel-Scoring (17 Protokolle + Cross-Protocol-Triplets, SBF-Scores) - Priorisierung der Movy-Dual-Solver-Kampagnen.
  - edge_memory/sync_unified_multi_graph.py:9982-9992 reichert entkoppelte Leontief-/Sheaf-Prioren mit Step-2/2C-Verifier-Ausfuehrungshinweisen und 30-Klassen-Metadaten an.
- **Feedback-Daemon:** scripts/ops/shadow_multi_graph_feedback_daemon.py und scripts/ops/shadow_graph_feedback_loop.py schreiben die leontief_ucb1-Generationen (siehe 6.0/6.1) - geschlossener Regelkreis Rust -> IPC -> Python -> Bus -> Rust.
- **Bewertung:** Die Rueckkopplung ist im Code vollstaendig verdrahtet (Funktionen, Caller, Reader-Effekt nachgewiesen); ihre produktive Wirkung haengt an den Live-Luecken aus 6.3 (ipc_framework_observations=0, duenne W-Tiefe, knowledge_stores_active=2/5).

### 6.5 Performance-/Messwert-Nachweise (zitiert, kein eigener VM-Zugriff in diesem Paket)

- **Historisch Kuzu:** "< 5 ms" In-Process-CPG-Queries (kuzu_cpg_engine.py-Header); W1-W11-Live-Treffer 1.152 gesamt (Master-Plan 49.5.3: W1=497, W3=302, W4=190, W8=119, W10=19, W5=18, W9=6, W6=1, W2/W7=0); Lock-Free-Cache rust_controller/kuzu_cache.rs:28-155 liest /dev/shm/shadow_ipc/kuzu_l2_w1_w10_index.json (schema_version >= 2, index_complete == true).
- **Ladybug live (pkg157 N10, 2026-12-26):** ladybug_dual_graph.lbug 0,01 s OK; lbug_l2_w1_w10.arrow 58k (VM1) / 75k (VM2) Zeilen OK; DB 301 MB; Buffer-Pool-Fehler ausschließlich als Folge des 18,89-GiB-RAM-Lecks von vm2_static_decompile_loop.py (N1); Default-Buffer-Pool 4096-8192 MB (ladybug_graph_engine.py:64-66).
- **L3-Endpoint:** resolve_standalone_bolt_endpoint mit <200-ms-Circuit-Breaking und lokalem ArcadeDB-Bolt-Fallback (sync:1991-1999).
- **Speicherring (Capsule, VM-Readback):** asi_arch_memory.db 5.418 Episoden / 3.185 verified_findings_v4 / 489 Combos / 101 Domain-Patterns; Cognee 5.887 Telemetrie-Events / 25 FP-Penalties; HelixDB 547 Nodes / 3.009 Edges (4096-Bit-HDC); dual_graph_state.json 1,22 MB.

## 7. Gesamtmatrix: reale Faehigkeiten vs. deklarierte/offene Luecken

| Faehigkeit | Deklariert (Kanon) | Code real (de3307f6) | Produktiv live | Luecke |
|---|---|---|---|---|
| Sparse Leontief Primal/Adjoint + 5 Guards | 49.6 / implementation_plan | **ja, getestet** | Engine-Level nutzbar | produktive Reader-Wirkung via duenne W-Tiefe geschwaecht |
| Supra-DIIM 3-Schicht, gamma_crit 0.5114 | 49.6 | **ja, getestet** | Engine-Level | - |
| Woodbury Rank-1 + Guard 4 | 49.6 | **ja, getestet** | Engine-Level | - |
| Max-Plus/Tropical sparse | 49.6 | **ja, getestet** | Engine-Level | - |
| 8-Subset-PTB-Synergie (E1-only) | 49.6 / M5 | **ja, getestet** | E1-Suchprior | - |
| 6 UCB1-/Bandit-Varianten | 49.6.1 | **ja (V1-V6)** | Controller aktiv | Doku-Drift F-09/F-11/F-12 historisch |
| Event-Reset UCB (Py+Rust) | 61.3 / M-24 | **ja, getestet** | Controller aktiv | - |
| Discounted UCB1 gamma=0.95 + 15% Reserve | 49.6.1 | **ja, single-sourced** | Controller aktiv | - |
| 6-Klassen Outcome-Policy | 12.6 / 49.6.2 | **ja (6+CrashPanic)** | Controller aktiv | Klassennamen-Doku-Drift |
| C2UCB (Begriff) | 49.4-49.6, M-24 | Mechanismus real (Event-Reset+Kontext-Prioren+Thompson) | aktiv | Acronym nur Doku |
| Gate-B-Zwei-Zeugen 0.9346 | 49.6.3 | **ja, getestet** | aktiv | - |
| Leontief-UCB1-Bus Writer->Reader->Effect | CAP/PKG-148 | **ja, Vertrag komplett** | Writer/Reader verfuegbar | produktive Effect-Belege begrenzt (ipc_framework_observations=0) |
| UCB-Kombinations-Feedback CSV->Arrow | IPC-Vertrag (main.rs:1522 / sync:8440-8531) | **ja: Writer + Projektion + Receipt-Guards real** | Writer aktiv | Effect-Seite MISSING, getrennt von Zeilen |
| DuckPGQ/ArcadeDB/FalkorDB | 9-Graphen-Schnittstellen (pkg157 N10) | **ja: RO-DuckPGQ, Loopback-Arcade-Bridge, ehrlicher Falkor-Hook (6.2.1, NOT_PROVISIONED)** | DuckPGQ pgq nur VM2 | VM1-pgq-Drift; kein Fake-OK |
| 5 Wissens-Stores | Kanon (5 Stores) | Routing real (resolve_knowledge_store) | **knowledge_stores_active=2/5** | 3 Stores ohne produktive Aktivitaet |

**Nutzungstrennung (tatsaechliche Nutzung vs. offene produktive Luecken):** Tatsaechlich genutzt sind der Strangler-Fig-Router (open_l2_graph_store), die Ladybug-Upserts/Links/Vector-Indizes (ingest_movy_repo_graph, AST 919.155 Nodes VM2), die Arrow-W1..W10-Projektion (58.231/75.498 Zeilen), der Leontief-UCB1-Bus (Writer + verifizierter Reader, RANK0-Steuerung), die CSV->Arrow-Kombinations-Rueckkopplung (6.0) und die Python-Reader-Kette (6.4: framework_execution_matrix, Orchestrator, sync). Offen produktiv bleiben: CFG/DATA/TAINT-Tiefe 0, kognitive Bruecken 0, W2 33-44 / W9 10-0 duenn im Ladybug-Arrow-Store (Legacy-Summary-Nullen W5-W10 nur im kuzu_l2_summary.json, getrennt ausgewiesen in Abschnitt 4), W11, Effect-Seite MISSING (ipc_framework_observations=0), knowledge_stores_active=2/5, FalkorDB NOT_PROVISIONED, DuckPGQ-pgq nur VM2, Pfad-Split und Cognitive-Ring-Gesamtkette.
| Ladybug W1..W10 (Arrow IPC) | 62.1 | **ja, Migration real** | VM1 58.231 / VM2 75.498 Zeilen; W5..W10 positiv (W5 6.774/10.478, W10 17.578/21.640) | W2 33-44 und W9 10/0 duenn; Nullen W5-W10 nur im Legacy-Summary kuzu_l2_summary.json |
| W11 | 49.5.3 (Kuzu-historisch) | nur Cluster-Flag W1..W11; kein Ladybug-W11 | nein | **W11-Schema/Writer/Reader OFFEN** |
| CFG_NEXT/DATA_DEP/TAINT_* | 62.1/6413 | Schema + Migration vorhanden | **0 auf beiden VMs** | Writer-Output fehlt produktiv |
| Kognitive Brueckentabellen | 62.1 | Schema + MERGE-Writer vorhanden | **0 auf beiden VMs** | deklarierter Writer ohne produktive Wirkung |
| Cognitive Ring Writer->Reader->Effect | implementation_plan 5498 | Komponenten + Bus-Vertraege vorhanden | **OFFEN** | durchgehende Kette fehlt |
| E2/E3/full_loop | Vertragsregel | - | **E2=0, E3=0, full_loop_accepted=false** | keine Hochstufung ohne produktive Belege |

## 8. Commit-/Quellpfad-Nachweise

| Quelle | Kernsymbole (Zeile) | praegende Commits (git log) |
|---|---|---|
| src/sui_audit_workflow/unified_math_prob_core.py | solve_sparse_leontief_and_adjoint-Verdrahtung, Supra/Woodbury/MaxPlus/Copula/EckhardtLee/Poisson/Markov/Bellman/Thompson, run_unified_math_prob_cycle:596, _DEFECT_CLUSTER_FLAG_MATRIX:1038 | d0e5118c (pkg154), 9e9b6c15 (pkg154), 0891d3bf (pkg153a) |
| src/sui_audit_workflow/nonlinear_graph_engine.py | solve_sparse_leontief_and_adjoint:278, solve_three_layer_supra_diim:866, sherman_morrison_woodbury_update:975, solve_sparse_max_plus_tropical:1105, compute_ordered_8subset_ptb_synergy:2848, qfHRR:1695-1814, Hebbian/Sheaf:2191-2392 | 9e9b6c15 (pkg154), 3d6f3bb6 (pkg149), c34dd2a8 (v23.0, PKG-115..124) |
| src/sui_audit_workflow/scheduler.py | CANONICAL_UCB_GAMMA:21, Ucb1Bandit:144, EventResetUcbBandit:306, compute_defensive_leontief_prior:283, rank_targets:374 | 9e9b6c15 (pkg154), 3d6f3bb6 (pkg149), 61b4e881 (v27.0 Event-Reset UCB+Leontief) |
| src/sui_audit_workflow/triplet_matrix_and_control.py | STRATEGY_ARM_SPECS:191, _SCHED_UCB_GAMMA=0.95:49, ContextualBanditScheduler | 3d6f3bb6 (pkg149) u. v. |
| research/quality_atlas/effort_leontief.py | _verify_five_leontief_guards:38, solve:145, solve_primal_and_adjoint:197 | c34dd2a8 (v23.0), d3f11210 (pkg54-57) |
| research/quality_atlas/release_learning.py | FixedShareDiscountedHedgeCalibrator:117, synthesize_30_class:1161, DiscountedUcb1AuditQueue:1715, plan_next_audit_assignments:2188, Bus-Writer:2225/3005 | e6bbd30f (pkg148 live feedback wiring), d0e5118c, 3d6f3bb6 |
| edge_memory/ladybug_graph_engine.py | Header-Vertrag, CANONICAL_W1_TO_W10_KEYS:173, ALL_NODE_TABLES, MigrationReceiptNode, ensure_cross_layer_bridges:2952 | 9e9b6c15 (pkg154), 9eb1ee57 (pkg22-23) |
| edge_memory/sync_unified_multi_graph.py | CANONICAL_W1_TO_W10_KEYS:3313, MERGE-Writer:2169-2228, ArcadeDbMultiModelBridge:1636, ucb_combination_feedback-Projektion:8440-8531, Falkor-Hook:5016, main:10330 | 046d8fd8 (pkg158), d634e6ae (pkg155) |
| rust_controller/src/main.rs | append_ucb_combination_feedback:1522-1565 (ipc_ucb_combination_feedback.csv:1549), Aufruf :8199 | a3d62eb2 (pkg157 Rust-Python-Control-Kanal), e6966008 (pkg156), 3d6f3bb6 (pkg149) |
| edge_memory/kuzu_cpg_engine.py | resolve_l2_graph_backend:7118, open_l2_graph_store:7132, _extract_ast_cfg_cpg_bundle:6158, quarantine_torn_kuzu_wal_if_sigsegv:1321 | d634e6ae (pkg155), 3d6f3bb6 (pkg149 Strangler-Fig-Router) |
| src/sui_audit_workflow/framework_execution_matrix.py | build_nonlinear_verification_plan:680 (Projektor-Import :686) | d0e5118c (pkg154), 9e9b6c15 (pkg154) |
| scripts/movy_dual_solver_sync_orchestrator.py | Projektor-Nutzung :4453-4471 (Ziel-Scoring) | 56465e7b (pkg155), a9105698 (pkg157) |
| rust_controller/src/bandit_policy.rs | BanditOutcomeClass:667, evaluate_bandit_outcome:741, leontief_arm_prior:82, AdapterHealthRegistry:508 | 046d8fd8 (pkg158), 8362821e, 3d6f3bb6 |
| rust_controller/src/mission_filter/mod.rs | LeontiefUcb1-Bus-Vertrag:2843-2973, load_verified_leontief_ucb1_next_assignments:3165, RANK0_BONUS:3788 | 4e6550f9 (pkg-145), 3d6f3bb6 (pkg149) |
| rust_controller/src/mission_filter/leontief_match.rs | match_leontief_prior_for_seed:130 | 3d6f3bb6 (pkg149) |
| rust_controller/src/mission_filter/cpg_boost.rs | KatzNodeEntry, BridgeHubEntry, load_graph_analytics_summary:374 | 3d6f3bb6 (pkg149) |
| rust_controller/src/scheduler_mmode.rs | MAP-Elites 4D/5D/10D, UCB1-Konstanten:850-855, SPARSE_LEONTIEF_RESIDUUM_TOLERANCE:858 | 3d6f3bb6 (pkg149) |
| crates/scheduler/src/lib.rs | DiscountedUcbArmState:34, EventResetUcbArmState:190, MANDATORY_EXPLORATION_RESERVE:5, DEFAULT_DISCOUNT_GAMMA:6 | (Core-Crate, single-source seit 19b9e17) |
| external_frameworks/movy/crates/movy-fuzz/src/sched.rs | MoveFuzzInputScore::compute:22, mcs-Zweige:83-89 (F-09 behoben) | movy-06-Integration (pkg158-Merge) |
| scripts/shadow_movy_l0_l9_engine.py | run_queries_w1_w10:1523, W11_PUBLIC_PACKAGE_ENTRY:1667 (historisch Kuzu) | historisch (49.5.3) |
| docs/00-MASTER-ARCHITECTURE-PLAN.md | 49.6.1 (6 Varianten), 49.6.2 (Outcome-Policy), 61.3 (6 UCB1-Klassen), 62.1/M-24 (Ladybug/C2UCB/W11 OFFEN) | Kanon |
| docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json | pkg157_live_architecture_sync_2026_12_27.cognitive_stack + proven_live_gaps_to_close + evidence_boundary; pkg158 open_blockers | Kanon |
| docs/reports/2026-12-26-pkg157-live-gaps-and-architecture-handoff.md | N1/N7/N10 Live-Befunde | Kanon-Report |

## 9. Offene produktive Luecken (separat; keine Hochstufung)

1. **Graph-Tiefe:** CFG_NEXT=0, DATA_DEP=0, TAINT_SOURCE_OF=0, TAINT_REACHES=0, TAINT_SINKS_INTO=0, TaintFlow=0, UPGRADED_FROM=0 auf beiden VMs trotz 71 Tabellen und belegtem AstNode 919.155 / AST_CHILD 919.183 (VM2). W2 nur 33-44 Zeilen und W9 VM1 10 / VM2 0 bleiben duenn im Ladybug-Arrow-Store; die Nullen W5-W9 und W10_UPGRADE_STORAGE_MISMATCH=0 gelten nur im Legacy-Store kuzu_l2_summary.json (PKG159-AZURE-LIVE Run d15cdb70) - beide Readbacks sind in Abschnitt 4 nach Store, Zeitpunkt und Quelle getrennt dokumentiert.
2. **Kognitive Brueckentabellen:** VerifiedBounty, SophiaEpisode, CogneeFeedbackNode, DualGraphNode, MultiDefectComboNode, DomainPatternNode, PATTERN_MATCHES_CPG, CausalChainEdge, MovyFunctionNode, MovyCallsEdge = 0 auf beiden VMs; VM1 DefectClass30=0 trotz Summary30. Deklarierter Writer vorhanden, produktive Wirkung fehlt.
3. **W11:** W11-Schema/Writer/Reader weiterhin OFFEN (Capsule pkg158); kein W11 in Ladybug-Kanon-Keys; historische Kuzu-W11 nur Visibility-Hint.
4. **Writer->Reader->Effect produktiv:** ipc_movy_control VM1=0 vs VM2=46; ipc_framework_observations=0 auf beiden VMs -> keine datengetriebene Kombinationsevaluation; leontief_ucb1_assignment-Zeilen sind kein Wirkungsbeleg (fehlende Wirkung/MISSING getrennt von Zeilen-Verfuegbarkeit); die Python-Rueckkopplungs-Reader (framework_execution_matrix.py:686, Orchestrator:4455) sind verdrahtet, liefern aber ohne frische Effect-Daten keine produktive Wirkung; knowledge_stores_active=2/5 (nur 2 der 5 Wissens-Stores produktiv aktiv); Cognitive-Ring-Gesamtkette OFFEN. Keine Hochstufung (E2/E3/full_loop_accepted) ohne produktive Writer->Reader->Effect-Belege.
5. **Memory-Pfad-Split** (/opt/shadow/current/data/memory/ vs /srv/shadow/prod/data/memory/): asi_arch_memory.db 6,95 MB vs 1,66 MB; cognee_feedback.json 12,6 KB vs 240 KB; graphnosis.gai 143 KB vs 2,25 MB (Owner-Readback 2026-12-27; Capsule dokumentiert den Split generisch).
6. **Betriebsblocker:** vm2_static_decompile_loop.py haelt ladybug_cpg_v27.lbug dauerhaft RW offen (RO-Reader-Blockade VM1/VM2, Buffer pool full, 18,89 GiB RSS-Leck VM2, pkg157 N1/N10); VM1 INVALID_REPORT-Serie vs VM2 COMPLETED (N6); Controller-Arme Sui_Move_Prover/Skry_Datalog_CPG/Revela_Decompiler weiter Failed (N5); FalkorDB NOT_PROVISIONED (erwartete Version 6.2.1, ehrlicher Status-Hook ohne Fake-OK); DuckPGQ-pgq-Tabellen fehlen auf VM1 (nur VM2: 1.473/3.030/1.473).
7. **Evidenzgrenze:** E2=0, E3=0, full_loop_accepted=false, 0 Mainnet-TX; alle 8-Subset-/Leontief-Prioren bleiben E1-Suchprioren (E1_SEARCH_PRIOR_ONLY).
8. **Doku-Drift (nacharbeitbar):** Master-Plan 49.6.1/49.6.2 dokumentiert historische Zustaende (gamma=1.0 V4/V5, F-09/F-11/F-12, alte Outcome-Klassennamen), die im Worktree de3307f6 behoben sind; W9/W10-Doppelnennung historisch (Kuzu) vs. kanonisch (Ladybug).

## 10. Verifikation

- **Neuer pytest:** tests/test_pkg159_math_graph_matrix.py - 29 Tests (25 dynamische/statische Vertraege + 1 UCB-Kombinations-Feedback-Kettentest + 1 Kuzu->Ladybug/Neo4j-Funktionslandkarten- und Rueckkopplungstest + 1 W-Messwert-Anti-FP-Trenntest + 1 Report-Token-Vertrag). Aufruf: C:/Users/User/Desktop/Shadow1-openclaw-wt/.venv/Scripts/python.exe -m pytest tests/test_pkg159_math_graph_matrix.py -q. Ergebnis: **29 passed** (siehe Anhang).
- **git diff --check:** keine Whitespace-Fehler in den beiden neuen Dateien.
- **Grenzen:** Dieses Paket hat keinen VM-Zugriff gefahren; alle Live-Zahlen (VM1/VM2) sind zitierte Owner-/Azure-Live-Readbacks vom 2026-12-27. Der Report selbst ist kein SSOT und keine Doku-Kanonaenderung; er dokumentiert nur.

**Kernergebnis:** Die Leontief-/UCB-/Ladybug-Faehigkeiten sind im Code real und getestet vorhanden (Sparse Primal/Adjoint mit 5 Guards, Supra-DIIM, Woodbury, Max-Plus, 8-Subset-Synergie, 6 UCB-Varianten, Event-Reset UCB, 6-Klassen-Outcome-Policy, vollstaendiger Leontief-UCB1-Bus-Vertrag). Die produktiven Luecken liegen nicht im Code, sondern in der Live-Wirkung: Graph-Tiefe (CFG/DATA/TAINT-Null), kognitive Brueckentabellen (0), W11, Pfad-Split und die durchgehende Writer->Reader->Effect-Kette des Cognitive Rings. Keine Hochstufung ohne produktive Writer->Reader->Effect-Belege.
