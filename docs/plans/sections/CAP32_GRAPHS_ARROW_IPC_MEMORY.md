## Kapitel 32: Schlanke Rückspeisende Graph-Architektur (`Tier A/B` Read-Back vs. `Tier C` Store-Only), Alle `9` Kanonischen Graph-/Gedächtnis-Schemata (`00-MASTER` / `§25.2`), Arrow/SBF/WAL-Bus & `tree-sitter-move` (`v15.0`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** [`docs/plans/sections/CAP32_GRAPHS_ARROW_IPC_MEMORY.md`](docs/plans/sections/CAP32_GRAPHS_ARROW_IPC_MEMORY.md)  
> **Abgeglichene Quellen & Verträge:** [`docs/00-MASTER-ARCHITECTURE-PLAN.md`](docs/00-MASTER-ARCHITECTURE-PLAN.md) (`Cluster C & E`) &bull; [`shadow1_full_architecture_master_plan.md`](shadow1_full_architecture_master_plan.md) (`§23.2`, `§25.2`, `§28`, `§34`) &bull; [`docs/10_DUAL_GRAPH_COMBINATORICS_AND_MARKOV_SYSTEM_VERIFICATION.md`](docs/10_DUAL_GRAPH_COMBINATORICS_AND_MARKOV_SYSTEM_VERIFICATION.md) &bull; [`schemas/arrow_ipc_5streams.schema.json`](schemas/arrow_ipc_5streams.schema.json) &bull; [`schemas/sqlite_ipc_bus_8tables.sql`](schemas/sqlite_ipc_bus_8tables.sql) &bull; OpenClaw `gpt-6.2-astra` (`runId=3fb6098d`)

### § 32.1 Ehrliche Graph-Nutzungs- & Rückkopplungs-Bilanz: Warum Write-Only-Graphen nichts nützen und wie wir auf echte Rückspeisung (`Read-Back`) fokussieren

Ein Graph ist in Project SHADOW **nur dann produktiv berechtigt, wenn ein deterministischer Leser seine strukturierte Ausgabe wieder einliest und damit die Missions-, Solver- oder Validierungsentscheidung in $t \to t+1$ messbar verändert** (`Producer -> Close -> Cold-Reader -> Entscheidungsänderung`). Die empirische Codebase-Prüfung (`HEAD 95d0dbc6`) über `rust_controller/src/*.rs`, `src/sui_audit_workflow/*.py` und `edge_memory/*.py` zeigt exakt den Unterschied zwischen aktiven Rückkopplungs-Graphen und reinen Speicher-Senken:

| Tier & Verbindliche Betriebsrolle | Graph- / Gedächtnissystem | Gemessene Code-Leser (`rust_controller` / `sui_audit_workflow` / `edge_memory`) | Tatsächliche Rückspeisung in Leontief, `rust_controller` & Loop-Validierung | Konsequenz für Architektur & RAM (`0` DB-Löschung gemäß `F-28`!) |
| :--- | :--- | :---: | :--- | :--- |
| **Tier A — Zwingender Hot-Path (`Read-Write Closed-Loop`)** | **1. Kùzu `0.11.3` (`kuzu_db` L1, `kuzu_cpg.db` AST/CFG/DFG/CPG, `kuzu_l2_db` `W1..W11`) + Move-2024 `tree-sitter-move` (`move.so`)** | `11` / `6` / `9` Dateien | **Volle Rückspeisung:** `kuzu_l2_w1_w10.arrow` (`13.715` Zeilen, `1,78 ms`) $\to$ `kuzu_cache.rs:L188` (`query_kuzu_w1_w10_structural_hints` $\to$ `PropertySpec`-Preconditions); `kuzu_cpg_projection.arrow` (`27.829` `64-d` Vektoren, `4,49 ms`) $\to$ `prover_smt.rs` & `mission_filter.rs`; Rückschreiben bestätigter/widerlegter Kanten über `enqueue_kuzu_writeback_edge` (`SUPPORTS`/`REFUTES`). | **Pflicht-Kern auf allen Knoten.** `move.so` ersetzt auf Azure Staging den strukturellen Fallback deterministisch. |
| **Tier A — Zwingender Hot-Path (`Episodische & Kausale Wahrheit`)** | **2. Sophia III (`asi_arch_memory.db` WAL, `6.214` Episoden) + Cognee ECL (`20.292` Events) + Graphnosis (`.gai`) + PUMA (`.metta`)** | `10` / `11` / `9` Dateien (`Sophia`)<br/>`8` / `9` / `7` Dateien (`Cognee`) | **Volle Rückspeisung:** `SophiaMissionKey` (`6-Tupel PK`: Paketdigest, Modul/Fn, Property-ID, Checkpoint, Seed-Digest, Policy-Version) blockiert bereits widerlegte Sackgassen (`sophia_skipped=605`, `80–90 %` Ersparnis); `Cognee ECL` kalibriert ausschließlich bei echtem `FALSIFIED` UCB1-Arm-Penalties `[-0.40, -0.15]` (**`0` Schreibhoheit auf technischen Prüfstatus!**). | **Pflicht-Kern (`synchronous=NORMAL`, `4,39 ms` Write).** Erneute Zustellung derselben `run_id` bleibt idempotent. |
| **Tier B — Gezielte Analytische Read-Back-Brücken (Verdrahtung geschlossen!)** | **3. DuckDB + DuckPGQ CSR (`shadow_pgq.duckdb` / `duckpgq_graph.sqlite3`)** | `0` $\to$ **aktiv via `nonlinear_graph_engine.py:L1165`** | **Geschlossene Rückspeisung:** `Kùzu-Generation -> gerichtete PGQ-Projektion -> d_PGQ(i, S_econ)` speist `apply_red_herring_sink_distance_barrier`: trennt strikt **Distanz `0`** (direkter Sink), **kein Pfad (`inf` $\implies p_i^{\text{eff}} = 0$)** und **Query-Fehler (`unavailable`)**! | Läuft eingebettet ohne Daemon-RAM; spart Fuzzer-/SMT-Zyklen auf nicht-ökonomischen Helper-Funktionen. |
| **Tier B — Gezielte Analytische Read-Back-Brücken (Verdrahtung geschlossen!)** | **4. HelixDB / `4096-Bit` HDC (`HdcSignature4096 [u64; 64] = 512 B`, `qFHRR`/`GHRR`)** | `2` (`storage_router.rs`, `main.rs`) | **Geschlossene Rückspeisung:** `HdcDeduplicator` (`4096-Bit` POPCNT Hamming-Distanz) filtert Near-Duplicate-PTB-Seeds im Rust-Controller vor `ipc_cross_protocol_ptb_seeds` und beschleunigt Scoped-Similarity-Recall — **strikt außerhalb von `Gate B/C`** (Vektornähe ersetzt niemals exakte Typ-/Digest-Identität!). | Eingebettetes `512 B/Row` Binär-/SQLite-WAL-Artefakt (`240 KB`); kein schwerer Zusatzserver nötig. |
| **Tier B — Cross-Protokoll- & Cybersecurity-Wissensquelle** | **5. Neo4j `5.26` L3 (`192.168.178.41:7687` / GCP `:7687`) & BigQuery ISO GQL (`shadow_asi_arch`)** | `9` / `4` / `6` (`Neo4j`)<br/>`11` / `9` / `4` (`BigQuery`) | **Volle Rückspeisung:** BigQuery & der versionierte Offline-Spiegel liefern den `373.740`-Funktions-Defekt-Raum (`12.458 Fns x 30 Klassen`), `1.188` reale Move-Security-Findings (`Group 1`) und `68/101` `DOM-*`-Muster; Neo4j L3 berechnet Cross-Protokoll-Pfade (`NAVI Prime x Pyth x Cetus/DeepBook`) und `graph_analytics_summary.json` $\to$ `[GraphActionLoop]`. | Neo4j läuft ressourcenschonend auf dem `16-GB-PC` (`192.168.178.41:7687`) bzw. GCP (`96 GiB`), entlastet die `64-GiB` Azure-VM um `~13,5 GiB` RAM! |
| **Tier C — Entkoppelte On-Demand- / Cold-Parity-Stores (`Kein Hot-Path-Zwang!`)** | **6. ArcadeDB `26.11` (`:2480`, `4 GB` JVM-Heap) & LadybugDB `0.15.3` (+ opt. FalkorDB Scratchpad)** | `1` / `0` / `2` (`ArcadeDB`)<br/>`0` / `0` / `1` (`LadybugDB`) | Wurden bisher in `sync_unified_multi_graph.py` synchron mitbeschrieben, hatten aber im produktiven Leontief-/Validierungs-Loop **keinen exklusiven Rückleser**, der nicht bereits durch `knowdit_facts.json` + `Kùzu`/`Neo4j` abgedeckt war. | **Architekturentscheidung (`OpenClaw 3fb6098d`):** Bestehende DBs bleiben zu `100 %` erhalten (`F-28`), werden aber über `SHADOW_ENABLE_PARITY_STORES=0` vom synchronen Pflicht-Zyklus entkoppelt und nur für Paritäts-Audits / Multi-Model-Abfragen zugeschaltet (`+4 GiB` freier RAM auf Azure!). |

---

### § 32.2 Vollständige Schema-Matrix aller `9` Spezialisierten Graph- & Gedächtnisstrukturen (`00-MASTER` & `shadow1_full §25.2`)

Keine der 9 fachlichen Strukturen aus `00-MASTER-ARCHITECTURE-PLAN.md` darf zu einer flachen Tabelle verflacht werden; jede besitzt genau **einen autoritativen Writer** und **einen verifizierten Leser**:

| # | Fachstruktur (`00-MASTER` / Bild 1) | Kanonischer Speicherort | Exaktes Knoten-, Kanten- & Spaltenschema | Einziger Writer $\to$ Aktiver Leser & Wirkung |
| :---: | :--- | :--- | :--- | :--- |
| **1** | **Struktur- & Missionsgraph L1** | `kuzu_db` (`59` Tabellen) | `MoveFunctionNode`, `MissionTripletNode (796)`, `MultiDefectComboNode (489)`, `DomainPatternNode (101)`, `DualGraphNode (174)`; Kanten `CALLS`, `WRITES_SHARED`, `BELONGS_TO_PACKAGE` | `shadow_movy_l0_l9_engine.py` $\to$ `kuzu_cache.rs` & `mission_filter.rs` (erreichbare Entrypoints) |
| **2** | **Code-Property-Graph (`AST/CFG/DFG/CPG`) + 5 Evidenzkanten** | `kuzu_cpg.db` + `kuzu_cpg_projection.arrow` (`ARROW1`) | `AstNode (86.773)`, `CfgBlock (90.980, dominator_id, has_assert_guard)`, `CpgNode (26.325)`, `CpgVectorNode (27.829 x FLOAT[64])`; Kanten `AST_CHILD`, `CFG_NEXT`, `DOMINATES`, `DATA_DEP` + `TARGETS`, `TESTS_PROPERTY`, `SUPPORTS`, `REFUTES`, `DOCUMENTS` + Parameter `M1–M8` | `kuzu_cpg_engine.py` (`move.so` Move-2024 CST) $\to$ `prover_smt.rs`, `invariant_synthesizer.rs`, `mission_filter.rs` |
| **3** | **Relationale Datalog-Schicht L2 (`W1–W11`)** | `kuzu_l2_db` + `kuzu_l2_w1_w10.arrow` | `Function`, `SharedObject`, `Package`, `CapObject`, `Oracle`; **8 Skry-Relationen:** `writes_shared`, `reads_feed`, `takes_cap`, `calls`, `transfers`, `mints_burns`, `dof_access`, `upgrade_dep` | `shadow_movy_l0_l9_engine.py` (aus `skry` + `knowdit`) $\to$ `main.rs::query_kuzu_w1_w10_structural_hints` |
| **4** | **Quality Atlas ID-Spine & Bi-Temporaler Evidence Cube (`4-Maps`)** | `research/quality_atlas/*` + `shadow_ipc_bus.sqlite3` | `source_rev -> pkg_version [first_affected, first_fixed) -> atlas_snapshot_id -> property_id@ver -> artifact_digest_sha256 -> verdict`; `doc_package_key != move_package_digest`; Zeiten `(t_vs, t_ve, t_ts, t_te)` (`TOKI`) | `cartography_and_4maps.py` & `atlas.py` $\to$ `mission_filter.rs` & `bandit_policy.rs` |
| **5** | **Cross-Protocol Dual-Graph (`Protocol x Execution`) + `Markov S0..S8`** | `dual_graph.rs` + `dual_graph_projection_stream.arrow` + `Neo4j :7687` | `NaviMarket`, `Reserve`, `OracleFeed`, `Pool`, `Vault`, `PackageVersion` (`UPGRADES_TO`, `COUPLES_WITH`) $\times$ absorbierende Markov-Kette `S0..S8` (`S7` Negativcache, `S8` Verifiziert) | `sync_unified_multi_graph.py` & `dual_graph.rs` $\to$ `multi_protocol_aggregator.rs` |
| **6** | **Proaktiver 8-Operator Leontief/Sheaf/Synergie-Kern** | `leontief_atlas_priors.sbf` (`0,09 ms`) & `.arrow` (`0,62 ms`) | $N = 529+$ funktionsgranulare Zeilen (`38` Spalten inkl. `stage_effort_x`, `adjoint_y`, `supra_diim_q`, `eisenberg_noe_deficit`, `max_plus_gain`, `bounded_e1_prior <= 0.20`, `spectral_radius_hat`, `kappa_cond`) | `nonlinear_graph_engine.py:write_canonical_leontief_sbf_and_arrow` $\to$ Safe-Rust `mission_filter.rs` & `project_decoupled_verifier_search_parameters` |
| **7** | **Graphnosis Topologisches Gedächtnis (`.gai`)** | `data/memory/graphnosis.gai` | `Matroid-Rang`, `Spektral-Laplace-Spur`, `Fiedler-Eigenwert`, `Ollivier-Ricci-Krümmung` auf `CONFIRMED`-Brücken | `graphnosis_engine.py` $\to$ `memory_graph.py` (Struktur-Analogie-Recall) |
| **8** | **Sophia III + PUMA (`.metta`) + Cognee ECL** | `asi_arch_memory.db` (`16` Tabellen, WAL) + `move_rules.metta` | `sophia_episodes` (`6-Tupel PK`), `cognee_fp_penalties` (`[-0.40, -0.15]` nur bei `FALSIFIED`), symbolische MeTTa-Regeln | `storage_router.rs` & `cognee_ecl_feedback.py` $\to$ `scheduler.rs` (`load_persisted_feedback_state`) |
| **9** | **`4D MAP-Elites + 10D Pareto` & `4096-Bit` HDC (`qFHRR/GHRR`)** | `map_elites_archive_4d_10d.json` + `helix_graph_vector.sqlite3` | `16x16x16x16` `GridCell4D` + `pareto_front_10d` + `64 x u64` Hypervektoren (`GHRR` nicht-kommutativ für gerichtete PTB-Reihenfolgen) | `scheduler_mmode.rs` (`from_json` / `to_top_k_json`) & `HdcDeduplicator` $\to$ `main.rs` |

---

### § 32.3 Verifizierte Arrow-IPC-, SBF- & SQLite-WAL-Erreichbarkeitsmatrix (`/dev/shm/shadow_ipc/`)

| Artefakt / Store (`/dev/shm/shadow_ipc/` + Disk-Mirror) | Binärformat & Schema-Vertrag | Verifizierte Größe / Zeilen (Azure Live) | Gemessene Live-Latenz | Writer (`Datei:Funktion`) | Direkte Consumer (`Datei:Funktion`) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `leontief_atlas_priors.sbf` | `SHADOW_SBF_V1` (`68B` Header + UTF-8 + `41B` Record + `40B` SHA-256 Trailer, [`sbf_v1_priors.schema.json`](schemas/sbf_v1_priors.schema.json)) | `79,9 KB` / `529` Rows | **`0,0877 ms`** (Read) | `nonlinear_graph_engine.py:L1182` (`write_canonical_leontief_sbf_and_arrow`) | Safe-Rust `mission_filter.rs` (`0` JSON-Fallback) + `movy_dual_solver_sync_orchestrator.py` |
| `leontief_atlas_priors.arrow` | **Arrow File v2 (`ARROW1` Magic)** ([`arrow_ipc_5streams.schema.json`](schemas/arrow_ipc_5streams.schema.json)) | `840 KB` / `529` Rows (`38` Spalten) | **`0,62–0,79 ms`** (Read) | `nonlinear_graph_engine.py:L1182` | Safe-Rust + `project_decoupled_verifier_search_parameters` (`39,17 ms` -> speist alle aktiven Verifier) |
| `kuzu_l2_w1_w10.arrow` | **Arrow IPC Stream (`0xFFFFFFFF`)** | `4,87 MB` / `13.715` Rows | **`1,78 ms`** (Read) | `kuzu_cpg_engine.py` / `shadow_movy_l0_l9_engine.py` | Safe-Rust `kuzu_cache.rs:L188` (`parse_arrow_ipc_string_table`) |
| `kuzu_cpg_projection.arrow` | **Arrow File v2 (`ARROW1`, `64-d` Vektoren)** *(kollisionsfrei getrennt von Stream!)* | `12,01 MB` / `27.829` Rows | **`4,49 ms`** (Read) | `kuzu_cpg_engine.py` (`export_cpg_projection_arrow`) | `prover_smt.rs`, `mission_filter.rs`, `verify_multi_graph_parity` |
| `dual_graph_projection_stream.arrow` | **Arrow IPC Stream (`0xFFFFFFFF`)** | `27,6 KB` / `174` Rows | **`0,11–0,31 ms`** (Read) | `sync_unified_multi_graph.py:L790` | Safe-Rust `dual_graph.rs` + DuckPGQ / Neo4j Sync |
| `shadow_ipc_bus.sqlite3` | **SQLite `STRICT` WAL** (`synchronous=NORMAL`, `wal_autocheckpoint=0`, [`sqlite_ipc_bus_8tables.sql`](schemas/sqlite_ipc_bus_8tables.sql)) | `438 KB` / `11` Tabellen (`/dev/shm`) | **`0,04 ms` R / `0,12 ms` W** | `storage_router.rs` + `sync_unified_multi_graph.py` | `main.rs`, Orchestrator, `:9101` Exporter (`?mode=ro`) |
| `asi_arch_memory.db` | **SQLite WAL auf SSD** (`synchronous=NORMAL`, `wal_autocheckpoint=0`) | `14,35 MB` / `16` Tabellen | **`0,05 ms` R / `4,39 ms` W** | `sophia_episodic_memory.py`, `cognee_ecl_feedback.py` | `storage_router.rs`, `bandit_policy.rs`, Cloud-Memory-Sync |

---

### § 32.4 Zero-Deletion-Schutz (`F-28`) & `tree-sitter-move` (`move.so`) Staging-Rollout auf Azure

1. **Unantastbarkeit aller Graphbestände (`F-28`):** `0` `rm -rf`, `0` `DETACH DELETE`, `0` `reset_existing=True` auf `kuzu_db`, `kuzu_cpg.db`, `kuzu_l2_db`, `asi_arch_memory.db`, `Neo4j`, `ArcadeDB`, `LadybugDB` oder `HelixDB`. Entkoppelte `Tier-C`-Stores bleiben konsistent auf Disk erhalten.
2. **4-Schritt-Rollout von `move.so` (`tree-sitter-move` Move 2024) auf Azure (`/mnt/shadow-stage`):**
   - Kompilierung `gcc -shared -fPIC -O2 parser.c scanner.c -o move.so` in `/mnt/shadow-stage` $\to$ Trockentest `_try_init_tree_sitter_move()` (`ast_parser_backend == "tree_sitter_move"` über alle `17` Protokolle, `0` Panics auf `macro fun`/`enum`) $\to$ atomare Ablage unter `/opt/shadow/shared/grammars/move.so` (`SHADOW_TREE_SITTER_MOVE_SO`) $\to$ inkrementeller CPG-Upsert (`reset_existing=False`) mit monoton wachsender Knoten-/Kantenzahl.

---

### § 32.5 Architekturzeichnung: Fokussierte Tier-A/B Read-Back-Schleife vs. Entkoppelte Tier-C Parity-Stores

```mermaid
flowchart LR
    subgraph Sources["Move-2024 Quellen, .mv Bytecode & BigQuery Cyber-Korpus"]
        S1["17 Sui-Protokolle (1.427 .move, 625 .mv) + Revela V1->V2 Diff"]
        S2["BigQuery shadow_asi_arch (373.740 Raum, 1.188 Group-1 Findings, DOM-001..101)"]
    end

    subgraph TierAB["Tier A & B: Aktive Rückspeisende Graphen (Hot-Path Read-Write)"]
        K["Kùzu 0.11.3 + tree-sitter-move (move.so) — AST/CFG/CPG + W1..W11"]
        SC["Sophia III (6-Tupel Negativcache) + Cognee ECL (FALSIFIED Penalties)"]
        PGQ["DuckDB + DuckPGQ CSR — Exakte Sink-Distanz d_PGQ(i, S_econ)"]
        HDC["HelixDB 4096-Bit HDC (512B POPCNT) — Near-Duplicate Seed-Filter"]
        NEO["Neo4j 5.26 L3 (:7687 PC/GCP) — Cross-Protokoll Multi-Hop"]
    end

    subgraph Loop["Direkte Entscheidungs-Wirkung in t -> t+1"]
        LEO["8-Operator Leontief/Sheaf/Synergie (.sbf 0,09 ms / .arrow 0,62 ms)"]
        RC["shadow-rust-controller (PropertySpec + UCB1 + 4D/10D MAP-Elites)"]
    end

    subgraph TierC["Tier C: On-Demand / Cold-Parity (SHADOW_ENABLE_PARITY_STORES=0, F-28 erhalten)"]
        PAR["ArcadeDB (:2480) & LadybugDB (0.15.3) — Nur bei aktivem Paritäts-/Audit-Lauf"]
    end

    S1 --> K
    S2 --> LEO
    K --> PGQ
    K --> HDC
    K --> NEO
    K --> LEO
    PGQ -->|"d_PGQ = inf -> p_eff = 0"| LEO
    SC -->|"Skip widerlegte 6-Tupel & dämpfe FP-Arme"| RC
    HDC -->|"512B POPCNT Dedup (außerhalb Gate B/C)"| RC
    NEO -->|"Cross-Protocol Attack Paths"| RC
    LEO -->|"Primal x (Sinks) & Adjoint y (Roots)"| RC
    RC -->|"SUPPORTS / REFUTES + Neue Episoden"| K
    RC --> SC
    K -.->|"Optionaler Snapshot-Vergleich ohne Hot-Path-Bremse"| PAR
```

---

### § 32.6 Verbindliche 10-Graph-/Gedächtnis-Bilanz & Neue Rolle für Ubuntu PC (`192.168.178.41`) (`PKG-78`)

Das vollständige Code- & Laufzeit-Audit (`#136`, unabhängig gegengeprüft in `#139`/`#144`, maschinenlesbar erzwungen durch [`scripts/ops/shadow_overwatch_status.py`](../../../scripts/ops/shadow_overwatch_status.py)) klärt verbindlich für alle KI-Editoren:

1. **Was bringt echten Entscheidungsmehrwert (`Tier A/B`) vs. was nicht (`Tier C`)?**
   - **`Sophia III` (`asi_arch_memory.db`):** **JA (`Tier A` Pflicht)** — negativer episodischer Cache (`sophia_skipped` + Visit-Decay in `mission_filter.rs:3132-3267`). Verhindert, dass der Controller bereits widerlegte `Paket × Funktion × Defekt`-Topologien endlos neu prüft.
   - **`Cognee ECL` (`cognee_feedback.json`):** **JA (`Tier A` Pflicht)** — dämpft fehlgeschlagene UCB1-Bandit-Arme direkt (`scheduler.rs:1299`, `bandit_policy.rs:511`).
   - **`Kùzu CPG/L2 Arrow` + `DuckPGQ CSR` + `DualGraphState` + `In-Memory 4096-Bit HDC`:** **JA (`Tier A/B` Pflicht)** — liefern AST/CFG/W1..W10-Fakten, Sink-Distanzen ($d_{\text{PGQ}}$), Upgrade-Diffs und PTB-Seed-Deduplizierung.
   - **`Graphnosis` (`graphnosis.gai`):** **GERING (`Tier B` Tag-Only)** — hängt `graphnosis:<prop>` an `active_spec.preconditions` an (`main.rs:2187`), verändert aber kein Missions-Ranking und keine Bandit-Gewichte.
   - **`PUMA` (`move_rules.metta` / `puma_symbolic_engine.py`):** **KEIN Hot-Path-Nutzen (`Tier B/C` Offline-Only)** — **`0` Leser** von `move_rules.metta` in `rust_controller` (dort nur String-Hygiene-Check `verify_puma_context_hygiene` bei `main.rs:364`) und `0` Leser im Live-Orchestrator; filtert lediglich Kandidaten im Offline-Pass `shadow_movy_l0_l9_engine.py:2913`. Bleibt gemäß `F-28` erhalten (`0` Laufzeitkosten), erhält aber keinen weiteren Ausbau.
   - **`LadybugDB`, `HelixDB SQLite` & `dual_graph_projection_stream.arrow`:** **`Tier C` Store-Only (`0` Laufzeit-Leser)** — im Live-Betrieb per `enable_parity_stores=False` (`orchestrator.py:8533`) deaktiviert.
2. **Ubuntu PC (`ff@192.168.178.41`) — Heavy Prover & Witness Worker statt 10. Pflicht-Graph:**
   - Auf Azure übernimmt lokal `ArcadeDB :2480` + `/dev/shm` Arrow IPC (`< 1 ms`) den L3-Fallback (`storage_router.rs:1081`); ein erzwungener WAN-Reverse-Tunnel zu `Neo4j 5.26` bringt für den Azure-Hot-Loop keinen Geschwindigkeitsvorteil.
   - **Primärrolle PC `192.168.178.41`:** Auslagerung rechenintensiver formaler Beweise und Gegenkontrollen (**`sui-prover` + Boogie**, **`Z3`/`cvc5` `QF_BV256` Batch-Solving**, kompilierte `skry`-Läufe und Bau gepatchter Negativkontroll-Pakete für `Gate C` auf `:9005`), damit Azures `6` Movy-Worker ungebremst fuzzen können. `Neo4j 5.26` (`:7474/:7687`) bleibt rein optionales visuelles Analyse-UI im Heim-LAN.
