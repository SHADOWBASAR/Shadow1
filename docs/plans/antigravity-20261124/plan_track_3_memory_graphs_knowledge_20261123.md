# Track 3 Masterplan: Kognitives Gedächtnis, AST/CFG/CPG-Graphen, 5 Knowledge-Stores & Erfahrungs-Rückinjektion

- **Autor / Rolle:** `@pkg-memory-2` (Track 3, strikt **READ-ONLY**, 0 Repo-/DB-/VM-Mutationen)
- **Datum / Basis-Revision:** 2026-11-23 (`HEAD c8eaacf`, inkl. `4efe773`, `94fe326`, `e6ed75c`, `0ef8af2`, `18aa072` sowie uncommittetem Diff in `edge_memory/kuzu_cpg_engine.py` und `scripts/shadow_movy_l0_l9_engine.py`)
- **Quellen:** `edge_memory/{kuzu_cpg_engine,sophia_episodic_memory,cognee_ecl_feedback,graphnosis_engine,puma_symbolic_engine,sync_unified_multi_graph,recovery_loop}.py`, `scripts/shadow_movy_l0_l9_engine.py`, `scripts/indexing/{codewissen_static_map,codewissen_selection_reader,verified_knowledge_store_reader}.py`, `scripts/reports/{check_bq_export_subset,check_bq_consumer_readback}.py`, `rust_controller/src/{kuzu_cache,storage_router,invariant_synthesizer,main}.rs`, `rust_controller/tests/kuzu_full_index_ipc_receipt_regression.rs`, `data/knowledge/*` & `data/knowledge_stores/*`.

---

## 1. Root-Cause-Analyse der Live-Defekte

### 1.1 Warum `StructuralFallbackIncomplete` (`w_predicates_incomplete`) live auftrat

1. **SHM-Index-Budget-Überlauf & aktiver Unlink im Producer (`scripts/shadow_movy_l0_l9_engine.py:4085–4268, 4695–4789`):**
   - `_build_w1_w10_index_payload` (`:4085–4256`) erzwingt Vollständigkeit über alle `W1..W11`-Abfragen und bricht bei `query_errors`, fehlender Query oder Überschreitung von `budget = KUZU_INDEX_MAX_BYTES` (`:4110–4120`, `:4254–4255`; historisch `4 MiB`, inzwischen auf `32 MiB` / `KUZU_INDEX_MAX_TARGETS = 16000` angehoben) mit `ValueError("Kuzu index overflow: ...")` ab. Da pro Treffer bis zu drei Projektionen (`by_target`, `by_module`, `entries_map`) plus `json.dumps(..., indent=2)` gewogen werden, führte bereits das 94-Package-/5.303-Hit-Korpus am 22.11. zum Overflow.
   - Bei *jedem* Fehler löscht `_publish_complete_index` (`:4258–4268`) bzw. `_execute_full_cycle_impl` (`:4709–4716`) aktiv `kuzu_l2_w1_w10_index.json` via `os.unlink` und schreibt `index_status = "WITHDRAWN_FAIL_CLOSED"`, `kuzu_index_complete = false` in `movy_l0_l9_status.json` (`:4724–4788`).
2. **Fallback-Verhalten im Rust-Consumer (`rust_controller/src/kuzu_cache.rs:474–550`):**
   - Vor `PKG-22A` / `0ef8af2` fiel `lookup_w1_w10_hints` bei fehlender SHM-Datei sofort auf `router.query_kuzu_w1_w10_live_subprocess_only(module, function)` zurück (`:532–539`) und lieferte `KuzuReadOutcome::StructuralFallbackIncomplete` mit `source_detail = "...;w_predicates_incomplete"` (da der Subprozess nur strukturelle Rohkanten, keine vollständigen W1–W11-Prädikate liefert).
   - Aktuell (`kuzu_cache.rs:480–498` + `rust_controller/tests/kuzu_full_index_ipc_receipt_regression.rs:32–106`) prüft `detect_index_unavailable_reason()` vorab auf `kuzu_index_withdrawn_fail_closed:`, `kuzu_index_complete_false:`, `kuzu_index_projection_missing:`, `kuzu_summary_index_corpus_sha256_mismatch:` (`F-B`), `kuzu_index_status_split_brain_missing:`, `kuzu_full_index_empty:`, `kuzu_full_index_malformed_json:` und `kuzu_index_query_pages_truncated:` und bricht fail-closed mit `KuzuReadOutcome::IndexUnavailableFailClosed` (`hints = []`) ab.
   - **Restlücke:** Fehlt `kuzu_l2_w1_w10_index.json` *ohne* explizite Status-/Withdrawal-Datei (z. B. erster Kaltstart nach `tmpfs`-Reset), landet `lookup_w1_w10_hints` weiterhin in `:532–539` (`StructuralFallbackIncomplete`). Zudem schreibt der Controller den `kuzu_read_outcome` erst per `stamp_kuzu_read_outcome_in_control` in `movy_control_<target>.json` — `main.rs` muss `IndexUnavailableFailClosed` und `StructuralFallbackIncomplete` konsequent als `E1`-unvollständig markieren (kein positiver Bandit-Pull/Reward ohne vollständige Evidenz).

### 1.2 Warum fehlende `CpgVectorNode`-Tabellen & -Readbacks live auftraten

1. **Buffer-Pool-OOM beim DDL-Create (`edge_memory/kuzu_cpg_engine.py:1369–1388, 1418–1437`):**
   - Historisch öffnete `KuzuCpgEngine` mit hartkodiertem `max_db_size_mb=450`. Auf der VM hielt `shadow-movy-engine` gleichzeitig `kuzu_l2_db` (`47 MB`) und `kuzu_cpg.db` (`55 MB`) offen; bei `CREATE NODE TABLE IF NOT EXISTS CpgVectorNode (... embedding FLOAT[64] ...)` warf Kùzu `Buffer manager exception: Unable to allocate memory! The buffer pool is full and no memory could be freed!`. `_execute_missing_ddl` fing den Fehler nur als `[Kùzu Schema Warning]` ab — die DB lief mit 49 Tabellen **ohne** `CpgVectorNode` weiter (`has_CpgVectorNode=False`).
   - `_detect_default_buffer_mb()` (`:1369–1388`) setzt nun `1024 MB` auf Hosts `>= 16 GiB` (override via `SHADOW_KUZU_CPG_BUFFER_MB`), und `_ensure_cpg_vector_table_unlocked()` (`:3408–3494`) migriert Alt-DBs gestaffelt (`FLOAT[64]` -> `DOUBLE[]` -> `json` + `CHECKPOINT;`). **Offenes Risiko:** Wenn in `shadow_movy_l0_l9_engine.py` `KuzuL2Graph` (`kuzu_l2_db`) und `KuzuCpgEngine` (`kuzu_cpg.db`) im selben Prozess überlappend offen bleiben, reservieren zwei Kùzu-Datenbankinstanzen doppelten Buffer-Pool — `KuzuL2Graph` muss vor Öffnen von `KuzuCpgEngine` deterministisch geschlossen sein.
2. **Kein Readback unter Single-Writer / fehlender Rust-Reader (`kuzu_cpg_engine.py:2002–2065`):**
   - Ein konkurrierender `read_only=True`-Open aus `rust_controller` scheitert am Kùzu-File-Lock, solange `shadow-movy-engine` schreibt. Der uncommittete Diff in `kuzu_cpg_engine.py:2002–2065` (`export_live_snapshot`) + `shadow_movy_l0_l9_engine.py:2599–2604` behebt dies auf Writer-Seite durch atomaren Export von `kuzu_cpg_live_snapshot.json` (mit `db_path`, `cpg_vector_nodes`, `vector_boost_by_target`, `updated_at_utc`, `schema_verified`) unter dem laufenden Writer-Handle. **Restlücke:** `rust_controller` liest `kuzu_cpg_live_snapshot.json` noch nicht direkt, sondern nur `cpg_vector_boost_factor` indirekt aus `movy_control_<target>.json`.
3. **Vektor-Verdrängung im `top_k`-Readback (`kuzu_cpg_engine.py:3705–3793` vs. `shadow_movy_l0_l9_engine.py:2558–2562`):**
   - Ohne `node_kinds`-Filter dominieren `BqDefectSignature`/`CorpusDefectSignature`/`TargetScore`-Vektoren die `top_k`-Treffer und verdrängen reale `CpgNode`-Funktionen. Daher muss jeder Funktions-Readback explizit `node_kinds=("CpgNode", "FunctionNode")` setzen (wie in `shadow_movy_l0_l9_engine.py:2561`).
4. **Fehlender BQ-Consumer (`data/knowledge/sui_mainnet_offline_bq_vector_seed_manifest.json:4–5`, `scripts/reports/check_bq_consumer_readback.py:59, 82`):**
   - Das Offline-BQ-Manifest deklariert `"consumer": "edge_memory/kuzu_cpg_engine.py::ingest_bigquery_and_corpus_vectors"` mit `"ingestion_performed": false`, und `check_bq_consumer_readback.py:82` weist `"ingestion_verified": false` aus — diese Methode existiert in `kuzu_cpg_engine.py` **noch nicht** (derzeit lädt `shadow_movy_l0_l9_engine.py:2416` stattdessen `load_bq_and_corpus_defect_signatures` aus dem Orchestrator).
5. **Unbefüllte Kùzu-Semantikkanten (`kuzu_cpg_engine.py:1931–1940, 1984–1998, 2022–2023`):**
   - `HypothesisNode`, `PropertySpecNode`, `VerificationNode` und die 5 Rel-Tabellen `TARGETS`, `TESTS_PROPERTY`, `SUPPORTS`, `REFUTES`, `DOCUMENTS` werden in `init_cpg_schema()` angelegt und in `export_live_snapshot()` unter `required` geprüft, haben aber im gesamten Repo **0** `MERGE`/`CREATE`-Aufrufe (`0` Zeilen).

---

## 2. Zielarchitektur: Single-Writer, Lock-Free-IPC & Multi-Graph-Rollen

### 2.1 Strikt getrennte Store-Rollen (`CANONICAL_STORE_ROLES`, `kuzu_cpg_engine.py:164–185`)

| Store / Komponente | Host / Pfad (Kanonisch) | Autoritativer Single-Writer | Lock / Isolation | Lock-Free IPC / Readback-Vertrag | Status & Lücke |
|---|---|---|---|---|---|
| **Kùzu L1** (`kuzu_db`) | `data/memory/kuzu_db` | `sync_unified_multi_graph.py` / `KuzuCpgEngine` | `edge_recovery.writer.lock` (RLock + PID-Check) | `796` `MissionTripletNode`, `101` `DomainPatternNode`, `174` `DualGraphNode`, `99` `DualGraphEdge` | `PropertySpecTemplateNode`/`CogneeFeedbackNode` nur via `sync_all_stores` |
| **Kùzu L2** (`kuzu_l2_db`) | `/mnt/disks/shadow-data/movy_engine/kuzu_l2_db` | `shadow_movy_l0_l9_engine.py` (`KuzuL2Graph`) | Exklusiver Writer; vor CPG-Open schließen! | Atomar `kuzu_l2_summary.json` + `kuzu_l2_w1_w10_index.json` + `movy_l0_l9_status.json` (`corpus_sha256`-gebunden) | `W2_VERSION_SKEW=0` falls `move_targets` ohne Upgrade-Paare; Rust fail-closed (`kuzu_cache.rs:480–498`) |
| **Kùzu CPG** (`kuzu_cpg.db`) | VM: `movy_engine/kuzu_cpg.db` (Split-Brain zu `data/memory/kuzu_cpg.db` auflösen per `SHADOW_KUZU_CPG_DB_PATH`) | `shadow_movy_l0_l9_engine.py` -> `KuzuCpgEngine` | `edge_recovery.writer.lock`, `1024 MB` Buffer (`>=16 GiB`) | Atomar `kuzu_cpg_live_snapshot.json` (`:2002–2065`, `db_path` + `updated_at_utc` + `schema_verified`) | `TARGETS`/`TESTS_PROPERTY`/`SUPPORTS`/`REFUTES`/`DOCUMENTS` ohne Writer; `ingest_bigquery_and_corpus_vectors` fehlt |
| **Sophia III** (`asi_arch_memory.db`) | `data/memory/asi_arch_memory.db` | `storage_router.rs` (Daemon) / `sophia_episodic_memory.py` | `sophia_sqlite.writer.lock` + SQLite WAL | 6-Tupel `SophiaMissionKey` + `sophia_episode_provenance`; `lookup(..., include_stale=False)` & `invalidate_upgrade` | VM hat `9.782` Alt-Episoden (`4.745` `VERIFIED_SYSTEMIC_CASCADE`); nicht zurücksetzen, nur per Provenance/STALE trennen |
| **Cognee ECL** (`cognee_feedback.json` + `cognee_fp_penalties`) | `data/memory/cognee_feedback.json` + SQLite | `storage_router.rs:2356` / `cognee_ecl_feedback.py` | `cognee_feedback.writer.lock` + atomic `os.replace` | `[-0.40, -0.15]` nur bei widerlegter Hypothese; `is_synthetic_or_test_arm` + `sync_with_sqlite` | **`UNPROVEN` != `FALSIFIED`:** `main.rs:3607` wirft `UNPROVEN`-Rejects in `rejected_fps`! |
| **Graphnosis** (`graphnosis.gai`) | `data/memory/graphnosis.gai` | `sync_unified_multi_graph.py` / `recovery_loop.py` | `graphnosis.writer.lock` + atomic `os.replace` | `invariant_synthesizer.rs:2061` liest **strikte `CONFIRMED`-only** Assertions (`HYPOTHESIZED` ignoriert) | Statischer Bestand (`16` Assertions); `reconcile_verdict` & `export_feedback_priorities` nachrüsten/verdrahten |
| **PUMA** (`move_rules.metta`) | `edge_memory/move_rules.metta` | Statisches Regelwerk (74 Zeilen / MeTTa) | Read-Only im Lauf | Deterministischer Vorprüfer `validate_candidate_invariants` vor PropertySpec-Kompilierung | Läuft in Python L0–L9 (`:2362`), im `rust_controller` nicht eingebunden |
| **Neo4j L3** (`bolt://127.0.0.1:7687`) | VM/PC Neo4j `5.26` | `storage_router.rs:1309, 1787` | Bolt-Transaktionen (`MERGE`) | `fetch_live_neo4j_visit_and_ucb1_map()` -> `node_visit_counts` + `select_next_adaptive_mission_idx` | `main.rs:905–910` aktualisiert `node_visit_counts` nach Startup nicht nach; `neo4j_ucb1` nicht im Missions-Filter |

### 2.2 Konkrete Schließung der 5 Kernlücken im Graph-/Gedächtnis-Kern

1. **Kùzu AST/CFG/CPG + 5 Semantikkanten (`edge_memory/kuzu_cpg_engine.py`):**
   - Ergänze eine lock-geschützte Methode `record_cpg_verification_links(links)` (unter `acquire_edge_writer_lock(self.lock_path)`):
     - `MERGE (h:HypothesisNode {hypothesis_id: $hid}) SET h.claim = $claim`
     - `MERGE (p:PropertySpecNode {property_id: $pid}) SET p.specification = $spec`
     - `MERGE (v:VerificationNode {verification_id: $vid}) SET v.verdict = $verdict`
     - Echte `MERGE`-Kanten für alle 5 Rel-Tabellen:
       - `(h)-[:TARGETS]->(c:CpgNode {node_id: $cpg_node_id})`
       - `(h)-[:TESTS_PROPERTY]->(p)`
       - `(v)-[:SUPPORTS]->(h)` **nur** bei bestätigter Evidenz (`E2`/`E3`/`WITNESS_CONFIRMED`)
       - `(v)-[:REFUTES]->(h)` **nur** bei belegter Widerlegung (`FALSIFIED` / Gegenbeispiel, **nie** bei `UNPROVEN`!)
       - `(v)-[:DOCUMENTS]->(p)`
   - Verbinde `populate_ast_cfg_cpg_from_sources` (`kuzu_cpg_engine.py:3795`) zusätzlich mit Cross-Function-`CALLS_CPG` (über aufgelöste `module::fn`-Symbole) und `TAINT_SOURCE_OF` / `TAINT_SINKS_INTO` (`:1978–1983`) aus den extrahierten `TaintFlow`-Objekten, damit `TAINT_REACHES > 0` nicht nur In-Memory bleibt.
   - Einheitlicher DB-Pfad: `resolve_kuzu_db_targets` und `storage_router.rs:869` müssen auf `SHADOW_KUZU_CPG_DB_PATH` vereinheitlicht werden (kein Split-Brain zwischen `data/memory/kuzu_cpg.db` und `movy_engine/kuzu_cpg.db`).
2. **Sequentielles Öffnen & Lock-Free IPC (`scripts/shadow_movy_l0_l9_engine.py` & `rust_controller/src/kuzu_cache.rs`):**
   - In `shadow_movy_l0_l9_engine.py`: `KuzuL2Graph` vor `sync_kuzu_cpg_and_extract_taint_flows` explizit `close()`n, sodass nie zwei Kùzu-Buffer-Pools (`450–1024 MB` × 2) gleichzeitig allokiert werden.
   - `export_live_snapshot()` (`kuzu_cpg_engine.py:2002`) nach jedem Write-Zyklus ausführen; Rust-Reader prüft `db_path`-Bindung, `schema_verified == true` und `updated_at_utc`-Maximalalter, ohne jemals ein konkurrierendes `kuzu::Database(..., read_only=true)` gegen den aktiven Writer zu öffnen.
   - Für `kuzu_l2_w1_w10_index.json`: `KUZU_INDEX_MAX_BYTES` großzügig genug (z. B. `32 MiB`) + Deduplizierung redundanter Projektionen, damit bei `94..101` Paketen kein künstlicher Overflow `WITHDRAWN_FAIL_CLOSED` auslöst; bei echtem Overflow oder `corpus_sha256`-Drift bleibt Fail-Closed (`IndexUnavailableFailClosed`) strikt aktiv.
3. **Cognee ECL: Strikt `FALSIFIED` vs. `UNPROVEN` (`rust_controller/src/main.rs:3482–3640`, `storage_router.rs:2438`, `edge_memory/cognee_ecl_feedback.py:137`):**
   - **Kritische Regel:** Ein Kandidat ohne 2. Zeugen oder ohne Fork-Replay (`REJECTED_UNVERIFIED_FORK_REPLAY`, `REJECTED_INSUFFICIENT_DELTA`, `UNPROVEN`, `TIMEOUT`, `ToolUnavailable`) ist **KEIN** False Positive!
   - Trenne in `main.rs:3602–3614` explizit `unproven_candidates` von `rejected_fps`: Nur bewiesene Falsch-Positive / widerlegte Hypothesen (`FALSIFIED_FALSE_POSITIVE`, `CONTRADICTED`, `WITNESS_REJECTED_FP`, vakuose `requires`) dürfen an `apply_cognee_feedback` -> `[-0.40, -0.15]` Penalty und in `S7NegativeCache` / `Sophia`-Negative-Cache fließen. `UNPROVEN` bleibt neutral (`delta = 0.0`, kein negativer Penalty, kein `negative_cache = 1`).
4. **Graphnosis `CONFIRMED`-only (`invariant_synthesizer.rs:2061`):**
   - Beibehalten und in Python (`graphnosis_engine.py::export_feedback_priorities`) spiegeln: nur `CONFIRMED`-Assertions liefern Invariantenregeln in den `PropertySpec`-Synthesizer; `HYPOTHESIZED` / `INFERRED` bleiben strikt getrennt als unverifizierte Suchhinweise (`E1_PRIOR`); Upgrade-Kaskaden (`trigger_upgrade_cascade`) markieren betroffene Assertions sofort als `STALE`.
5. **Sophia III 6-Tupel-Provenance & Upgrade-Invalidierung (`sophia_episodic_memory.py`, `storage_router.rs`):**
   - Jeder Write schreibt `sophia_episode_provenance` (`package_digest`, `package_version`, `object_id`, `source_ref`, `tool_version`, `assertion_status`).
   - `lookup(..., include_stale=False)` überspringt `STALE`; bei Paket-Upgrade invalidiert `invalidate_upgrade(old_digest, new_digest)` die betroffene Provenance auf `STALE` ohne historische Episoden zu löschen.

---

## 3. Vollständige Nutzung der 5 Knowledge-Stores, Domänenquellen & Offline-BQ

| Quelle / Store | Belegter Bestand (`data/knowledge*`) | Bestehende Reader / Gates | Fehlende Verdrahtung & Ziel-Integration |
|---|---|---|---|
| **1. `codewissen`** | `canonical_function_nodes_bulk.jsonl` (**12.436** Zeilen, `2.898.343 B`), `canonical_module_nodes_bulk.jsonl` (**1.206** Zeilen, `323.449 B`), `type_dependency_graph_v4.json` (`2.282.175 B`), `STORE_MANIFEST.json` (`file_count=3`) | `scripts/indexing/codewissen_static_map.py` (`map_codewissen`, `CodewissenSqliteProjectionStore`) + `codewissen_selection_reader.py` (`18aa072`, `select_static_functions` immutable RO, `import_id = SHA256(revision:SHA256(hashes))`) | `shadow_movy_l0_l9_engine.py:2148` nutzt `map_codewissen`; verbinde `select_static_functions` als revisionsgebundenen `E1`-Funktions-Prior für nicht im lokalen `move_targets` vorhandene Module, strikt getrennt von Laufzeitbeweisen (`reward=0.0`). |
| **2. `dokuwissen`** | `advanced_domain_catalog.json` (**94** Muster, `586.899 B`) + 7 `domain_sources/01..07_*.json` + `calibrated_ground_truth_matrix.json` (`16` Paare `CALIB-01..16`) + `multimodal_10pdf_synthesis.json` (`10`) + `real_world_framework_capabilities.json` | `sync_unified_multi_graph.py` (`94 + 7 = 101` Muster), `invariant_synthesizer.rs` (Group 1/2/3), `shadow_movy_l0_l9_engine.py:2165–2199` | Einheitlicher Loader für alle `101` kanonischen Muster + `16` Kalibrierungspaare (mit striktem Patched-Control-Holdout gegen Overfitting). |
| **3. `graphwissen`** | `dual_graph_and_373k_manifest.json` (`1.186 B`, `373.740`-Raum), `bigquery_property_graph.sql` (`1.158 B`) | `shadow_movy_l0_l9_engine.py:2202–2215`, `sync_unified_multi_graph.py` (`796` fokusierte 4D-Missionen) | Trenne in UI/Metriken strikt `373.740` (Katalog-Raum `12.458 × 30`) vs. `796` (fokussiertes 4D-Subset) vs. `4.060` (`C(30,3)`). |
| **4. `laufzeitwissen`** | `sui_mainnet_live_registry.json` (`76.726 B` bzw. `data/knowledge/` `95.206 B`), `live_sui_mainnet_normalized_modules.jsonl` (`108` Zeilen), `parallax_open_zerodays_replay_evidence.json` (`3.729 B`), `kb3_laufzeitwissen_live.jsonl` (`1` Zeile) | `shadow_movy_l0_l9_engine.py`, `validation_gate.rs`, `movy_dual_solver_sync_orchestrator.py` | `data/knowledge/sui_mainnet_live_registry.json` und `data/knowledge_stores/laufzeitwissen/sui_mainnet_live_registry.json` über gemeinsamen SHA-256-Paritäts-Check synchron halten (keine Registry-Drift). |
| **5. `verifikationswissen`** | **12** JSON-Seeds (`STORE_MANIFEST.json`, `4efe773`), alle `review.status = "pending"`, `approved_for_cloud = false` | `scripts/indexing/verified_knowledge_store_reader.py::load_verified_records` (`94fe326`, `e6ed75c`) | **Fail-Closed-Gate beibehalten:** Alle 12 Records bleiben in `records_withheld` bis explizites Human-Review (`approved=true`, `approved_for_cloud=true`, alle `sources` `verified`) vorliegt; in `shadow_movy_l0_l9_engine.py` direkt `load_verified_records` aufrufen statt nur `STORE_MANIFEST.json`-Hash als `store_prior` einzuhängen! |
| **6. Offline-BQ-Manifest** | `data/knowledge/sui_mainnet_offline_bq_vector_seed_manifest.json` (`114` Dateien: `94/97` canonical + `20` additional, `74.652` Rows, `evidence_tier = "E1_OFFLINE_BQ_PRIOR"`) | `scripts/reports/check_bq_export_subset.py` + `check_bq_consumer_readback.py` (prüft SHA-256 + JSON-Array-Länge je Tabelle bis `64 MiB`) | **Fehlende Methode implementieren:** `KuzuCpgEngine.ingest_bigquery_and_corpus_vectors(manifest_path, ...)` in `edge_memory/kuzu_cpg_engine.py`, die vor dem Ingest `check_bq_export_subset` + `check_bq_consumer_readback` verifiziert, Vektoren als `node_kind="BqDefectSignature"` (`E1_OFFLINE_BQ_PRIOR`) in `CpgVectorNode` schreibt und einen verifizierten Readback-Receipt (`row_count`, `sha256`, `db_path`) zurückgibt. |

---

## 4. Exakte Erfahrungs-Rückinjektion in den nächsten Zyklus (8-Glieder-Kette)

```text
[1. Quellen: 5 Knowledge-Stores + Offline-BQ + Live-Sui-Registry (alle E1_PRIOR)]
   │
   ▼  (PUMA move_rules.metta Vorprüfung + Graphnosis CONFIRMED-only Regeln + Kùzu L2/CPG IPC-Snapshots)
[2. Auswahl (Cycle t): Scheduler + UCB1 + MissionFilter]
   │  • Sophia 6-Tupel-Recall überspringt nur nicht-STALE FALSIFIED/DEAD_END_REFUTED
   │  • Neo4j visit_count & ucb1_score werden live bei Refresh in node_visit_counts nachgeführt
   │  • Cognee-Penalties [-0.40, -0.15] dämpfen nur echte FP/Widerlegungs-Arme (nie Test-Keys)
   ▼
[3. Ausführung: Movy v0.0.4 / Concolic / Z3+CVC5 / Sui-Prover / Skry / PARALLAX :9005]
   │
   ▼  (Gate A–D: StrictGateVerdict + FullForkPtbVerifier)
[4. Klassifikation (strikte Trennung)]
   ├── E3 (Mainnet-Fork >$100 + Patched <=0) ──► VerifiedFinding + Kùzu SUPPORTS/DOCUMENTS + Positiver Reward
   ├── E2 (2-Zeugen <=$100)                   ──► TECHNICAL_WITNESS_SUB_THRESHOLD + SUPPORTS (KEIN Cognee-FP!)
   ├── UNPROVEN / TIMEOUT / ToolUnavailable    ──► KEIN Cognee-Penalty, KEIN S7/Sophia-Negativcache, delta=0.0
   └── FALSIFIED / CONTRADICTED / FP           ──► Kùzu REFUTES + Cognee ECL [-0.40, -0.15] + Sophia 6-Tupel Negativcache
   │
   ▼  (Single-Writer-Persistenz + atomare IPC-Snapshots)
[5. Persistenz & Readback -> Cycle t+1]
   • Kùzu CPG schreibt CpgVectorNode + 5 Semantikkanten -> export_live_snapshot() -> kuzu_cpg_live_snapshot.json
   • Kùzu L2 schreibt W1..W11 -> atomic kuzu_l2_summary.json + kuzu_l2_w1_w10_index.json (corpus_sha256-gebunden)
   • Sophia SQLite schreibt sophia_episodes + sophia_episode_provenance; Paket-Upgrade -> invalidate_upgrade() -> STALE
   • Cognee schreibt cognee_feedback.json + cognee_fp_penalties (gefiltert ohne test_*/mock_*)
   • Graphnosis aktualisiert CONFIRMED/CONTRADICTED/STALE -> graphnosis.gai (CONFIRMED-only für Cycle t+1)
```

---

## 5. Umsetzungsreihenfolge & Abnahmekriterien (nächste Pakete)

1. **`KuzuCpgEngine.ingest_bigquery_and_corpus_vectors` & 5 Semantikkanten (`edge_memory/kuzu_cpg_engine.py`):** Hash-/Zeilen-geprüfter BQ-Manifest-Ingest + echte `MERGE`-Writer für `TARGETS`, `TESTS_PROPERTY`, `SUPPORTS`, `REFUTES`, `DOCUMENTS` + `CALLS_CPG`/`TAINT_SOURCE_OF`/`TAINT_SINKS_INTO` + einheitlicher `SHADOW_KUZU_CPG_DB_PATH`. Abnahme: `check_bq_consumer_readback` + `export_live_snapshot()["schema_verified"] == True` mit allen 5 Kanten `> 0` im Integrationstest.
2. **Sequentielles Kùzu-Opening & Snapshot-Reader (`shadow_movy_l0_l9_engine.py` + `rust_controller`):** `KuzuL2Graph.close()` vor `KuzuCpgEngine`-Open; `rust_controller` liest `kuzu_cpg_live_snapshot.json` mit `db_path`-/Freshness-Check; `StructuralFallbackIncomplete` vs. `IndexUnavailableFailClosed` mit `0` Pull/Reward bei `IndexUnavailableFailClosed`.
3. **Cognee `FALSIFIED`-vs-`UNPROVEN`-Trennung (`rust_controller/src/main.rs:3607`):** Separate Behandlung von `unproven_candidates` vs. `rejected_fps`, damit `UNPROVEN` weder Cognee-Penalties noch `StrategyFamilyBandit`-Deaktivierungen auslöst.
4. **Store-5-Gate (`verifikationswissen`) & Store-1-Bindung (`codewissen`):** `shadow_movy_l0_l9_engine.py` ruft direkt `load_verified_records` + `select_static_functions` auf (strikte `E1_PRIOR`-Kennzeichnung, `reward = 0.0`).
5. **Neo4j-Live-Refresh:** Periodischer Refresh in `main.rs` schreibt `neo4j_visits` & `neo4j_ucb1` zurück in `node_visit_counts` und den Missions-Filter (`mission_filter.rs`).
