# 07 — Graphstrukturen, Mathematische Modelle & Domänenwissens-Regelkreis in Project SHADOW

**Erstellt von:** `@mathgraph` (Read-Only Graph- & Mathemodell-Analyst)  
**Bezugs-Repositories:**
- Desktop-Checkout: [Shadow1](file:///C:/Users/User/Desktop/Shadow1) (`HEAD bd411f8`)
- Main-Worktree: [Shadow1-main](file:///C:/Users/User/Desktop/Shadow1-main)
- Pre-Revert-Backup: [Shadow1_FULL_BACKUP_20261030_PRE_REVERT](file:///C:/Users/User/Desktop/Shadow1_FULL_BACKUP_20261030_PRE_REVERT)
- Numerisches Verifikationsskript: [verify_math_models.py](file:///C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/scratch/verify_math_models.py)

---

## Teil A: Graphstrukturen, Schemata & Live-Zählungen (Read-Only)

Project SHADOW nutzt eine mehrschichtige Polyglot-Graph- und Episoden-Architektur. Nachfolgend sind die vollständigen Schemata (Knoten-/Kantentabellen, Spalten/Properties, Primärschlüssel), die exakten Cypher-Muster (W1–W11 sowie Neo4j Auto-Combos) und die heutigen Read-Only-Bestandszählungen dokumentiert.

### A.0 Konsolidierte Live-Zählungen heute (VM `shadow-control` vs. Desktop-Checkout)

Quellen (strikt read-only, ohne Credentials):
- **Live-VM (`shadow-control`):** `/dev/shm/shadow_ipc/live_state.json` (`last_update_ts: 1795292954.98`, `ipc_status: ONLINE`), `/dev/shm/shadow_ipc/kuzu_l2_summary.json`, `/dev/shm/shadow_ipc/movy_l0_l9_status.json` (`cycle: 280`).
- **Desktop-Checkout (`Shadow1`):** Read-Only-Kopie von `data/memory/kuzu_db` & `data/memory/kuzu_cpg.db`, Read-Only-SQLite (`mode=ro`) auf `data/memory/asi_arch_memory.db`, `trajectories.sqlite`, `sophia_anti_loop.db`, `graphnosis.gai`, `move_rules.metta`, `multi_graph_sync_ledger.json`, `dual_graph_verification_report.json`.

| Graph- / Memory-Store | Metrik / Entität | Live-VM (`live_state.json` / `kuzu_l2_summary.json`) | Desktop-Checkout (`data/memory/` Read-Only) |
| :--- | :--- | :--- | :--- |
| **1. Kùzu L1 (`kuzu_db`)** | Knoten gesamt / Kanten gesamt / Tabellen | **7.189 Knoten** / **104.475 Kanten** (35 Tabellen) | **4.422 Knoten** / **286 Kanten** (36 Tabellen: 18 Node + 18 Rel) |
| **2. Kùzu L2 (`kuzu_l2_db`)** | Knoten / Kanten / W1–W10 Treffer (61 Pakete) | **4.690 Knoten** / **6.114 Kanten** / **1.152 W1–W10 Hits** (`schema_valid=true`) | Über IPC-Index & L1-Benchmark-Relationen gespiegelt |
| **3. `kuzu_cpg.db`** | CPG-/Anchor-Knoten & Relationen | `CpgNode=12`, `TaintFlow=4`, `VerifiedBounty=17` (Sync-Ledger) | **91 Knoten** (`VerifiedBounty=24`, `Protocol=13`, `CpgNode=12`, `DefectClass=10`, `MarkovState=9`, ...) / **0 Rel-Kanten** |
| **4. Neo4j L3 (`:7687`)** | Knoten & Relationen | **`DualGraphNode`: 809** / **Alle Relationen `()-[r]->()`: 36.490** (`listening=true`) | Sync-Ledger: **16.527 Knoten** / **177.465 Kanten** (Remote: **1.610 Knoten**); Report: **12.458 `FunctionNode`s** |
| **5. Sophia III SQLite (`asi_arch_memory.db`)** | `sophia_episodes` / Confirmed / Neg-Cache | **9.782 Episoden** (**150** Confirmed, **369** Negative-Cache) | **5.418 Episoden** (`sophia_episode_provenance`: **0 Rows**) |
| | `graph_nodes` / `graph_edges` | **130.699 Knoten** / **130.618 Kanten** | **261 Knoten** / **168 Kanten** |
| | `verified_findings_v4` / `cognee_telemetry_events` | **3.841 Findings** (`unified`: **2.464**; `E2`: **627**, `E3`: **0**, `rejected_fps`: **86**) | **3.185 Findings** / **5.887 Cognee-Events** / **25 FP-Penalties** |
| | Domänenwissens-Tabellen (SQLite) | Synchronisiert (`101` Patterns, `20` Templates, `16` Calib, `489` Combos) | `domain_patterns`: **101**, `propertyspec_templates`: **20**, `calibration_pairs`: **16**, `multi_defect_combinations`: **489** |
| **6. Graphnosis `.gai`** | Knoten / Kanten / Assertions / Spektralmetriken | **174 Knoten** / **99 Kanten** / **16 Assertions** (Matroid-Rang **99**, $\text{Tr}(L)=198.0$, Ricci $\bar{\kappa}=1.5152$) | **160 Knoten** / **92 Kanten** / **16 Assertions (`CONFIRMED`)** |
| **7. PUMA `.metta`** | `move_rules.metta` (Hyperon S-Expressions) | **74 Zeilen** (11 Typdeklarationen, 6 symbolische Regeln in 4 Blöcken) | **74 Zeilen** (`3.472 Bytes`, identisch in `edge_memory/` & `data/memory/`) |

---

### A.1 Kùzu L1 (`data/memory/kuzu_db`) — Embedded Dual-Graph & Skry-Datalog-Store

**Code-Definition:** [edge_memory/kuzu_cpg_engine.py](file:///C:/Users/User/Desktop/Shadow1/edge_memory/kuzu_cpg_engine.py#L875-L1143) (`KuzuCPGEngine._initialize_schema`), Synchronisation über [edge_memory/sync_unified_multi_graph.py](file:///C:/Users/User/Desktop/Shadow1/edge_memory/sync_unified_multi_graph.py#L1035-L1136).

#### A.1.1 Knotentabellen (18 Node Tables in `kuzu_db`)

| Nr. | Knotentabelle | Primärschlüssel (PK) | Vollständige Properties & Typen | Live-Count (Lokal Read-Only Copy) |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `ProtocolNode` | `id STRING` | `name STRING`, `package_address STRING`, `tvl_tier STRING`, `is_cross_protocol BOOL` | **14** |
| 2 | `ExecutionNode` | `id STRING` | `tx_digest STRING`, `sender STRING`, `gas_used INT64`, `status STRING` | **1** |
| 3 | `FunctionNode` | `id STRING` | `package_id STRING`, `module_name STRING`, `function_name STRING`, `is_entry BOOL`, `visibility STRING` | **577** |
| 4 | `SharedObjectNode` | `id STRING` | `object_id STRING`, `struct_tag STRING`, `initial_version INT64`, `is_consensus_shared BOOL` | **39** |
| 5 | `DefectClassNode` | `id STRING` | `class_id STRING`, `name STRING`, `primary_channel STRING`, `causal_role STRING`, `description STRING` | **30** |
| 6 | `MissionTripletNode` | `id STRING` | `tier STRING`, `channel STRING`, `producer STRING`, `propagator STRING`, `monetizer STRING`, `bounty_score DOUBLE`, `oracle_rule STRING` | **1.591** |
| 7 | `DualGraphNode` | `node_id STRING` | `graph_plane STRING`, `map_layer STRING`, `node_label STRING`, `protocol_name STRING`, `package_version STRING`, `channel STRING`, `title STRING`, `properties_json STRING`, `content_sha256 STRING` | **182** |
| 8 | `DomainPatternNode` | `pattern_id STRING` | `pattern_code STRING`, `category STRING`, `title STRING`, `entry_protocol STRING`, `module_name STRING`, `function_name STRING`, `triplet_channel STRING`, `move_defect_class STRING`, `severity STRING`, `formal_invariant STRING` | **94** |
| 9 | `PropertySpecTemplateNode` | `template_id STRING` | `property_id STRING`, `template_name STRING`, `touch_channel STRING`, `move_defect_class STRING`, `transition_scope STRING`, `canonical_target_fn STRING`, `compiler_status STRING` | **20** |
| 10 | `CalibrationPairNode` | `calibration_id STRING` | `protocol_name STRING`, `pattern_code STRING`, `template_id STRING`, `title STRING`, `vuln_package_digest STRING`, `patched_package_digest STRING`, `historical_loss_usd DOUBLE`, `patched_false_positive_count INT64`, `phase6_gate_passed BOOL` | **16** |
| 11 | `MultiDefectComboNode` | `combo_id STRING` | `tier STRING`, `class_1_producer STRING`, `class_2_propagator STRING`, `class_3_monetizer STRING`, `triplet_signature STRING`, `shared_channel STRING`, `target_protocols STRING`, `combination_title STRING`, `linked_pattern_code STRING`, `linked_template_id STRING`, `bounty_quality_score DOUBLE`, `ucb1_bandit_score DOUBLE` | **489** |
| 12 | `CogneeFeedbackNode` | `insight_id STRING` | `strategy_arm STRING`, `failure_category STRING`, `ucb1_penalty_delta DOUBLE`, `consecutive_contradictions INT64`, `harness_repair_rule STRING` | **364** |
| 13 | `ContractNode` | `id STRING` | `package_id STRING`, `module_name STRING`, `file_path STRING` | **250** |
| 14 | `StructNode` | `id STRING` | `package_id STRING`, `module_name STRING`, `struct_name STRING`, `fields STRING` | **5** |
| 15 | `MoveModuleNode` | `id STRING` | `package_id STRING`, `module_name STRING`, `is_verified BOOL`, `has_hot_potatoes BOOL`, `bytecode_hash STRING` | **250** |
| 16 | `MovyModuleNode` | `id STRING` | `package_id STRING`, `module_name STRING`, `is_verified BOOL`, `has_hot_potatoes BOOL`, `bytecode_hash STRING` | **250** |
| 17 | `MovyFunctionNode` | `id STRING` | `module_id STRING`, `package_id STRING`, `module_name STRING`, `function_name STRING`, `visibility STRING`, `is_entry BOOL`, `takes_mut_state BOOL` | **250** |
| 18 | `MovyStructNode` | `id STRING` | `package_id STRING`, `module_name STRING`, `struct_name STRING`, `fields STRING` | **0** |

*(Summe Kùzu L1 `kuzu_db` Knoten lokal: **4.422** Knoten über 18 Tabellen).*

#### A.1.2 Kantentabellen (18 Rel Tables in `kuzu_db`)

| Nr. | Kantentabelle (`REL TABLE`) | `FROM` $\to$ `TO` | Kanten-Properties & Typen | Live-Count (Lokal Read-Only Copy) |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `CallsEdge` | `FunctionNode` $\to$ `FunctionNode` | *(keine)* | **0** |
| 2 | `CALLS` | `FunctionNode` $\to$ `FunctionNode` | `call_site STRING` | **6** |
| 3 | `MutatesSharedEdge` | `FunctionNode` $\to$ `SharedObjectNode` | *(keine)* | **0** |
| 4 | `RequiresCapEdge` | `FunctionNode` $\to$ `SharedObjectNode` | *(keine)* | **0** |
| 5 | `CausalChainEdge` | `DefectClassNode` $\to$ `DefectClassNode` | `causal_type STRING` | **14** |
| 6 | `VerifiedByEdge` | `MissionTripletNode` $\to$ `FunctionNode` | *(keine)* | **0** |
| 7 | `DualGraphEdge` | `DualGraphNode` $\to$ `DualGraphNode` | `edge_id STRING`, `edge_type STRING`, `channel STRING`, `properties_json STRING` | **128** |
| 8 | `StructuralVulnEdge` | `FunctionNode` $\to$ `SharedObjectNode` | `w_id STRING`, `vuln_class STRING`, `edge_kind STRING`, `predicate_detail STRING`, `severity STRING` | **0** |
| 9 | `WRITES_SHARED` | `FunctionNode` $\to$ `SharedObjectNode` | `source_revision STRING`, `package_digest STRING` | **79** |
| 10 | `READS_FEED` | `FunctionNode` $\to$ `SharedObjectNode` | `source_revision STRING`, `package_digest STRING` | **21** |
| 11 | `GUARDS` | `FunctionNode` $\to$ `FunctionNode` | `source_revision STRING`, `package_digest STRING` | **12** |
| 12 | `UPGRADED_FROM` | `ProtocolNode` $\to$ `ProtocolNode` | `source_revision STRING`, `package_digest STRING` | **10** |
| 13 | `PINNED_TO` | `ExecutionNode` $\to$ `ProtocolNode` | `source_revision STRING`, `package_digest STRING` | **9** |
| 14 | `TAKES_CAP` | `FunctionNode` $\to$ `SharedObjectNode` | `source_revision STRING`, `package_digest STRING` | **1** |
| 15 | `CHECKS_SENDER` | `FunctionNode` $\to$ `FunctionNode` | `source_revision STRING`, `package_digest STRING` | **0** |
| 16 | `WRAPS_OBJECT` | `SharedObjectNode` $\to$ `SharedObjectNode` | `source_revision STRING`, `package_digest STRING` | **6** |
| 17 | `MovyCallsEdge` | `MovyFunctionNode` $\to$ `MovyFunctionNode` | `call_site STRING` | **0** |
| 18 | `MovyDefinesStructEdge` | `MovyModuleNode` $\to$ `MovyStructNode` | *(keine)* | **0** |

*(Summe Kùzu L1 `kuzu_db` Kanten lokal: **286** Kanten über 18 Relationstabellen. Zusätzlich definiert [kuzu_cpg_engine.py:2058-2208](file:///C:/Users/User/Desktop/Shadow1/edge_memory/kuzu_cpg_engine.py#L2058-L2208) zehn L1-Benchmark-Queries `W1_UNCHECKED_SHARED_MUTATION` bis `W10_CROSS_MODULE_OBJECT_WRAPPING` auf den uppercase-Relationen `WRITES_SHARED`, `READS_FEED`, `GUARDS`, `UPGRADED_FROM`, `PINNED_TO`, `TAKES_CAP`, `CHECKS_SENDER`, `WRAPS_OBJECT`).*

---

### A.2 Kùzu L2 (`movy_engine/kuzu_l2_db`) — Struktureller W1–W11 Vulnerability-Graph & Lock-Free IPC-Cache

**Code-Definition:**
- Schema & W1–W11 Cypher-Queries: [scripts/shadow_movy_l0_l9_engine.py](file:///C:/Users/User/Desktop/Shadow1/scripts/shadow_movy_l0_l9_engine.py#L72-L109), [Zeilen 727–750](file:///C:/Users/User/Desktop/Shadow1/scripts/shadow_movy_l0_l9_engine.py#L727-L750), [Zeilen 1109–1260](file:///C:/Users/User/Desktop/Shadow1/scripts/shadow_movy_l0_l9_engine.py#L1109-L1260)
- Lock-Free In-Memory/IPC-Cache: [rust_controller/src/kuzu_cache.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/kuzu_cache.rs#L1-L300)
- Rust Storage-Router Fallback: [rust_controller/src/storage_router.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs#L1175-L1290)

> [!IMPORTANT]
> **Architekturtrennung `kuzu_l2_db` vs. `kuzu_cpg.db` ([shadow_movy_l0_l9_engine.py:565-599](file:///C:/Users/User/Desktop/Shadow1/scripts/shadow_movy_l0_l9_engine.py#L565-L599)):** Kùzu behandelt Tabellennamen case-insensitive (`WRITES_SHARED` == `writes_shared`). Weil ältere DBs (`kuzu_cpg.db` / `kuzu_db`) bereits uppercase-Relationen ohne die erweiterten W1–W10-Prädikatspalten (`df_key_type`, `max_age_guard`, `stored_in_shared` usw.) enthielten, nutzt die L0–L9-Engine die dedizierte Datenbank `/mnt/disks/shadow-data/movy_engine/kuzu_l2_db` und validiert das Schema beim Start strikt über `CALL table_info('<table_name>') RETURN *;`.

#### A.2.1 Knotentabellen (9 Node Tables in `kuzu_l2_db`)

| Nr. | Knotentabelle | Primärschlüssel (PK) | Vollständige Properties & Typen (`KUZU_NODE_EXPECTED_COLUMNS`) |
| :--- | :--- | :--- | :--- |
| 1 | `Function` | `id STRING` | `name STRING`, `pkg STRING`, `module STRING`, `is_entry_or_public BOOL`, `rounding_dir STRING`, `scale_factor INT64`, `mints_shares BOOL` |
| 2 | `SharedObject` | `id STRING` | `name STRING`, `obj_type STRING`, `virtual_offset_shares INT64`, `allows_direct_balance_join BOOL`, `breaker_cap INT64` |
| 3 | `Oracle` | `id STRING` | `name STRING`, `staleness_window_ms INT64`, `tau_keeper INT64` |
| 4 | `CapObject` | `id STRING` | `name STRING`, `cap_type STRING` |
| 5 | `Package` | `id STRING` | `name STRING`, `version INT64` |
| 6 | `TxContext` | `id STRING` | `name STRING` |
| 7 | `TypeTag` | `id STRING` | `name STRING` |
| 8 | `DynamicField` | `id STRING` | `name STRING` |
| 9 | `Object` | `id STRING` | `name STRING` |

#### A.2.2 Kantentabellen (9 Rel Tables in `kuzu_l2_db`) & Live-VM-Zählung

Quelle der heutigen Live-Zählung auf `shadow-control`: `/dev/shm/shadow_ipc/kuzu_l2_summary.json` & `/dev/shm/shadow_ipc/movy_l0_l9_status.json` (`cycle: 280`, `packages_count: 61`, `corpus_sha256: f431b511...`, `total_nodes: 4.690`, `total_edges: 6.114`).

| Nr. | Kantentabelle (`REL TABLE`) | `FROM` $\to$ `TO` | Kanten-Properties & Typen (`KUZU_REL_EXPECTED_COLUMNS`) | Live-Count (VM `kuzu_l2_db`) |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `writes_shared` | `Function` $\to$ `SharedObject` | `df_key_type STRING`, `has_domain_prefix BOOL`, `user_controlled_key BOOL` | **843** |
| 2 | `reads_feed` | `Function` $\to$ `Oracle` | `feed_id STRING`, `max_age_guard BOOL`, `conf_guard BOOL`, `staleness_window_ms INT64` | **197** |
| 3 | `guards` | `Function` $\to$ `SharedObject` | `check_id STRING`, `check_kind STRING` | **37** |
| 4 | `upgraded_from` | `Package` $\to$ `Package` | *(keine)* | **0** |
| 5 | `pinned_to` | `Function` $\to$ `TypeTag` | `generic_param_idx INT64`, `bound_to_pool_type BOOL`, `uses_type_name_get BOOL` | **200** |
| 6 | `takes_cap` | `Function` $\to$ `CapObject` | `cap_type STRING`, `passed_by_value BOOL`, `stored_in_shared BOOL`, `checks_owner_field BOOL` | **404** |
| 7 | `checks_sender` | `Function` $\to$ `TxContext` | `has_check BOOL`, `uses_gas_sponsor BOOL`, `validates_tx_effects BOOL`, `checks_sender_eq_sponsor BOOL` | **56** |
| 8 | `wraps_object` | `Function` $\to$ `Object` | `wrapper_type STRING`, `inner_type STRING`, `verifies_inner_package_id BOOL`, `verifies_inner_object_id BOOL` | **22** |
| 9 | `CONTAINS` | `Package` $\to$ `Function` | *(keine)* | **4.355** |
| — | **Gesamt Kùzu L2** | **61 Pakete** | **`schema_valid: true`, `query_errors: 0`, `populate_errors: 0`** | **4.690 Knoten / 6.114 Kanten** |

#### A.2.3 Exakte W1–W11 Cypher-Queries & Live-Trefferzahlen

Definiert in [scripts/shadow_movy_l0_l9_engine.py:1109-1259](file:///C:/Users/User/Desktop/Shadow1/scripts/shadow_movy_l0_l9_engine.py#L1109-L1259) sowie im Rust-Fallback [rust_controller/src/storage_router.rs:1203-1244](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs#L1203-L1244):

```cypher
-- W1_UNCHECKED_SHARED_OBJECT (Live-VM-Treffer: 497)
MATCH (f:Function)-[:writes_shared]->(o:SharedObject)
WHERE f.is_entry_or_public = true
  AND NOT (f)-[:checks_sender]->()
  AND NOT (f)-[:takes_cap]->()
RETURN f.id, f.name, o.name;

-- W2_VERSION_SKEW (Live-VM-Treffer: 0)
MATCH (p_new:Package)-[:upgraded_from]->(p_old:Package),
      (p_old)-[:CONTAINS]->(f:Function)-[:writes_shared]->(o:SharedObject)
WHERE NOT (f)-[:guards]->(o)
RETURN f.id, p_new.name, p_old.name, o.name;

-- W3_ROUNDING_FARM (Live-VM-Treffer: 302)
MATCH (f1:Function)-[:writes_shared]->(o:SharedObject),
      (f2:Function)-[:writes_shared]->(o:SharedObject)
WHERE f1.rounding_dir = f2.rounding_dir
  AND f1.scale_factor <> f2.scale_factor
RETURN f1.id, f2.id, o.name;

-- W4_LAG_WINDOW_BREAKER (Live-VM-Treffer: 190)
MATCH (f:Function)-[e:reads_feed]->(ora:Oracle)
WHERE e.max_age_guard = false
   OR (ora.tau_keeper > 0 AND e.staleness_window_ms > ora.tau_keeper)
RETURN f.id, ora.name, e.staleness_window_ms;

-- W5_SHARE_INFLATION (Live-VM-Treffer: 18)
MATCH (f:Function)-[:writes_shared]->(p:SharedObject)
WHERE f.mints_shares = true
  AND p.virtual_offset_shares = 0
  AND p.allows_direct_balance_join = true
RETURN f.id, p.name;

-- W6_CAPABILITY_LEAK (Live-VM-Treffer: 1)
MATCH (f:Function)-[e:takes_cap]->(c:CapObject)
WHERE e.stored_in_shared = true
  AND e.checks_owner_field = false
RETURN f.id, c.name, e.cap_type;

-- W7_SPONSORED_TX_ASSUMPTION (Live-VM-Treffer: 0)
MATCH (f:Function)-[e:checks_sender]->(ctx:TxContext)
WHERE e.uses_gas_sponsor = true
  AND e.validates_tx_effects = false
RETURN f.id, ctx.name;

-- W8_TYPE_CONFUSION (Live-VM-Treffer: 119)
MATCH (f:Function)-[e:pinned_to]->(t:TypeTag)
WHERE e.bound_to_pool_type = false
  AND e.uses_type_name_get = true
RETURN f.id, t.name;

-- W9_DYNAMIC_FIELD_COLLISION (Live-VM-Treffer: 6)
MATCH (f:Function)-[e:writes_shared]->(d:SharedObject)
WHERE e.user_controlled_key = true
  AND e.has_domain_prefix = false
RETURN f.id, d.name;

-- W10_OBJECT_WRAPPING_UNVERIFIED (Live-VM-Treffer: 19)
MATCH (f:Function)-[e:wraps_object]->(o:Object)
WHERE e.verifies_inner_object_id = false
RETURN f.id, o.name;

-- W11_PUBLIC_PACKAGE_ENTRY (Struktureller Entry-Visibility-Hint, shadow_movy_l0_l9_engine.py:1244-1259)
-- Hinweis: W11 zählt bewusst NICHT in w1_w10_counts (Summe W1..W10 = 1.152), sondern wird
-- separat als struktureller Entry-Point-Hinweis exportiert, um FPs auf harmlosen Entry-Funktionen zu verhindern.
MATCH (f:Function)
WHERE f.is_entry_or_public = true
RETURN f.id, f.name, f.pkg, f.module;
```

#### A.2.4 Lock-Free Kùzu L2 Cache (`rust_controller/src/kuzu_cache.rs`)

Um File-Lock-Contention zwischen dem Python-Writer (`shadow_movy_l0_l9_engine.py`) und dem Rust-Controller auf `kuzu_l2_db` zu eliminieren, exportiert die Python-Engine paginierte Ergebnisse (`PAGE_SIZE = 5000`, `ORDER BY ... SKIP ... LIMIT`) atomar nach `/dev/shm/shadow_ipc/kuzu_l2_w1_w10_index.json` (`schema_version: 2`, aktuell `990.587 Bytes` auf der VM).
- [kuzu_cache.rs:77-155](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/kuzu_cache.rs#L77-L155): Prüft `schema_version >= 2`, `stats.index_complete == true` und `stats.query_pages_truncated.is_empty()`.
- Indiziert Treffer über den 3-Tupel-Schlüssel `(package_digest_sha256, module_lc, function_lc)` mit `TTL = 120s` und einem `30s` Circuit-Breaker (`LOCK_BACKOFF_SECS = 30`) für direkte Kùzu-CLI-Fallbacks.
- Gibt ein typisiertes `KuzuReadOutcome` (`FreshIndex`, `CachedL2`, `StructuralFallbackIncomplete`, `LockedDegraded`) zurück ([kuzu_cache.rs:28-59](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/kuzu_cache.rs#L28-L59)), sodass unvollständige oder gesperrte Reads niemals stillschweigend als „0 Schwachstellen“ fehlinterpretiert werden.

---

### A.3 `kuzu_cpg.db` (`data/memory/kuzu_cpg.db`) — Historischer AST/CFG/CPG- & Anchor-Graph

**Code-Definition:** [edge_memory/kuzu_cpg_engine.py:2478](file:///C:/Users/User/Desktop/Shadow1/edge_memory/kuzu_cpg_engine.py#L2478), [scripts/inspect_kuzu_details.py](file:///C:/Users/User/Desktop/Shadow1/scripts/inspect_kuzu_details.py#L1-L36), [edge_memory/sync_unified_multi_graph.py:1110-1135](file:///C:/Users/User/Desktop/Shadow1/edge_memory/sync_unified_multi_graph.py#L1110-L1135).

Vollständiges Schema & Live-Count aus der Read-Only-Kopie von `data/memory/kuzu_cpg.db` (`15.204.352 Bytes`):

| Typ | Tabellenname | Properties & Typen | Live-Count (`kuzu_cpg.db`) |
| :--- | :--- | :--- | :--- |
| `NODE` | `Protocol` | `name STRING (PK)`, `tier STRING` | **13** |
| `NODE` | `OracleFeed` | `name STRING (PK)`, `lag_limit_ms INT64` | **4** |
| `NODE` | `DefectClass` | `code STRING (PK)`, `channel STRING`, `role STRING` | **10** |
| `NODE` | `CpgNode` | `node_id STRING (PK)`, `protocol_name STRING`, `module_id STRING`, `function_name STRING`, `node_type STRING`, `is_entry BOOL` | **12** |
| `NODE` | `TaintFlow` | `flow_id STRING (PK)`, `defect_class STRING`, `severity STRING` | **4** |
| `NODE` | `VerifiedBounty` | `bounty_id STRING (PK)`, `protocol_name STRING`, `defect_class STRING`, `p_score DOUBLE` | **24** *(im Sync-Ledger: 17)* |
| `NODE` | `Function` | `node_id STRING (PK)`, `function_name STRING`, `is_entry BOOL` | **5** |
| `NODE` | `Module` | `node_id STRING (PK)`, `module_name STRING`, `protocol_name STRING` | **4** |
| `NODE` | `SecurityProperty` | `property_id STRING (PK)`, `intent STRING` | **3** |
| `NODE` | `MarkovState` | `state_id STRING (PK)`, `name STRING`, `is_absorbing BOOL` | **9** |
| `NODE` | `Finding` | `finding_id STRING (PK)`, `defect STRING`, `status STRING`, `p_score DOUBLE` | **1** |
| `NODE` | `AuditJob` | `mission_id STRING (PK)`, `tier STRING`, `channel STRING` | **1** |
| `NODE` | `TestNode` | `id STRING (PK)` | **1** |
| `REL` | `CPG_CALLS` | `variable_name STRING` | **0** |
| `REL` | `CPG_ACQUIRES` | *(keine)* | **0** |
| `REL` | `TAINT_SOURCE_OF` | *(keine)* | **0** |
| `REL` | `TAINT_SINKS_INTO` | *(keine)* | **0** |
| `REL` | `TRANSITIONS_TO` | `prob DOUBLE` | **0** |
| `REL` | `HAS_DEFECT` | `bounty_score DOUBLE` | **0** |
| `REL` | `INTERACTS_WITH`, `MONITORED_BY`, `CONTAINS_MODULE`, `TESTS`, `CONTAINS_FN`, `VERIFIES_DEFECT_IN`, `EVALUATES_DEFECT` | *(keine)* | **0** |

---

### A.4 Neo4j L3 (`:7687` Bolt / `:7474` HTTP) — Cross-Protocol Semantic Graph & Auto-Combos

**Code-Definition:**
- Python Multi-Graph Sync: [edge_memory/sync_unified_multi_graph.py:1138-1340](file:///C:/Users/User/Desktop/Shadow1/edge_memory/sync_unified_multi_graph.py#L1138-L1340)
- Rust Storage Router & HTTP Cypher Transaction Client: [rust_controller/src/storage_router.rs:1092-1167](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs#L1092-L1167), [Zeilen 1950–1993](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs#L1950-L1993)
- Dual-Graph & Self-Sorting Auto-Combos: [rust_controller/src/dual_graph.rs:14-383](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs#L14-L383)

#### A.4.1 Neo4j L3 Node Labels & Properties

| Ebene | Node Label | Schlüssel-Property | Weitere Properties |
| :--- | :--- | :--- | :--- |
| **Dual-Graph Plane 1 (`CODE_PROPERTY_PLANE`)** | `PackageVersionNode` | `node_id` / `package_id` | `protocol_name`, `package_version`, `package_digest`, `is_latest` |
| | `ModuleNode` | `node_id` | `package_id`, `module_name`, `protocol_name` |
| | `FunctionNode` | `node_id` | `package_id`, `module_name`, `function_name`, `visibility`, `is_entry`, `protocol_name` |
| | `StateObjectNode` | `node_id` | `object_id`, `struct_tag`, `is_shared`, `is_economic_sink`, `protocol_name` |
| | `CapabilityNode` | `node_id` | `cap_type`, `module_name`, `is_admin_cap` |
| | `HotPotatoReceiptNode` | `node_id` | `struct_tag`, `has_drop`, `has_store`, `producer_fn`, `consumer_fn` |
| **Dual-Graph Plane 2 (`VERIFICATION_EVIDENCE_PLANE`)** | `ExecutionTargetNode` | `target_id` / `node_id` | `protocol_name`, `package_digest`, `module_name`, `function_name`, `defect_class` |
| | `PropertySpecNode` | `property_id` | `template_id`, `touch_channel`, `move_defect_class`, `transition_scope`, `formal_invariant` |
| | `CompiledArtifactNode` | `artifact_id` | `property_id`, `compiler_backend`, `smt2_or_spec_hash`, `compiler_status` |
| | `FrameworkExecutionNode` | `exec_id` / `node_id` | `tool_name`, `solver_family`, `execution_status`, `property_status`, `reward`, `exec_ms`, `updated_at` |
| | `FindingCandidateNode` | `finding_id` / `node_id` | `defect_class`, `assertion_status`, `status`, `primary_tool`, `secondary_tool`, `p_bounty_score`, `is_compiler_lint_or_balance_join`, `evidence_refs` |
| | `ParallaxForkReplayNode` | `replay_id` | `checkpoint`, `tx_digest`, `extracted_value_usd`, `gas_used`, `replay_status` |
| **Domänenwissen & Steuerung** | `ProtocolNode` | `id` | `name`, `package_address`, `tvl_tier`, `is_cross_protocol`, `updated_at` |
| | `OracleFeedNode` | `id` | `provider`, `pair`, `staleness_threshold_ms`, `confidence_bps_max` |
| | `ProtocolInvariantNode` | `id` | `protocol`, `invariant_expr`, `severity`, `defect_class` |
| | `DomainPatternNode` | `pattern_id` | `pattern_code`, `category`, `title`, `entry_protocol`, `module_name`, `function_name`, `triplet_channel`, `move_defect_class`, `severity`, `formal_invariant` |
| | `PropertySpecTemplateNode` | `template_id` | `property_id`, `template_name`, `touch_channel`, `move_defect_class`, `transition_scope`, `canonical_target_fn`, `compiler_status` |
| | `CalibrationPairNode` | `calibration_id` | `protocol_name`, `pattern_code`, `template_id`, `vuln_package_digest`, `patched_package_digest`, `historical_loss_usd`, `patched_false_positive_count`, `phase6_gate_passed` |
| | `MultiDefectComboNode` | `combo_id` | `tier`, `class_1_producer`, `class_2_propagator`, `class_3_monetizer`, `triplet_signature`, `shared_channel`, `target_protocols`, `bounty_quality_score`, `ucb1_bandit_score` |
| | `MissionTripletNode` | `id` | `tier`, `channel`, `producer`, `propagator`, `monetizer`, `bounty_score`, `oracle_rule` |
| | `DefectClassNode` | `id` | `class_id`, `name`, `primary_channel`, `causal_role` |
| | `CogneeFeedbackNode` | `insight_id` | `strategy_arm`, `failure_category`, `ucb1_penalty_delta`, `consecutive_contradictions`, `harness_repair_rule` |
| | `MarkovStateNode` | `state_id` | `index`, `name`, `is_absorbing`, `visit_count` |
| | `DualGraphNode` | `node_id` | `graph_plane`, `map_layer`, `node_label`, `protocol_name`, `package_version`, `channel`, `title`, `properties_json`, `content_sha256` |

#### A.4.2 Neo4j L3 Relationship Types (24 Kanten-Typen)

- **Code-Property-Plane (10 Relationen, [dual_graph.rs:101-130](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs#L101-L130)):**
  `CONTAINS_MODULE`, `CONTAINS_FN`, `CALLS`, `ACQUIRES_MUT`, `READS`, `WRITES`, `REQUIRES_CAP`, `PRODUCES_RECEIPT`, `CONSUMES_RECEIPT`, `UPGRADES_TO`
- **Verification-Evidence-Plane & Cross-Plane-Brücken (14 Relationen, [dual_graph.rs:132-160](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs#L132-L160), [storage_router.rs:1110-1155](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs#L1110-L1155), [sync_unified_multi_graph.py:1185-1330](file:///C:/Users/User/Desktop/Shadow1/edge_memory/sync_unified_multi_graph.py#L1185-L1330)):**
  `TARGETS_SLICE`, `COMPILES_TO`, `EXECUTED_BY`, `EVALUATED_BY`, `PRODUCES_CANDIDATE`, `VERIFIES_DEFECT_IN`, `CORROBORATED_BY`, `CORROBORATES`, `REPLAYED_ON_SNAPSHOT`, `CALIBRATED_AGAINST`, `TRANSITIONS_TO`, `REACHED_STATE`, `GUARDS_ORACLE`, `GUARDS_PROTOCOL`, `DUAL_GRAPH_EDGE`

#### A.4.3 Self-Sorting Auto-Combos Cypher Query ([rust_controller/src/dual_graph.rs:357-380](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs#L357-L380))

Der Graph erzeugt mehrstufige 3-Hop-Schwachstellenkombinationen (`Producer -> Shared StateObject -> Propagator -> Economic StateObject -> Monetizer`) selbstsortierend über folgende Cypher-Abfrage (`DualGraphCypher::self_sorting_auto_combo_cypher`), wobei Compiler-Lints (`is_compiler_lint_or_balance_join = FALSE`) und Sophia-Negativ-Cache-Einträge (`NOT EXISTS` über `CONTRADICTED`/`FALSIFIED`) direkt im Graph-Pattern ausgeschlossen werden:

```cypher
MATCH (exec:FrameworkExecutionNode)-[:PRODUCES_CANDIDATE]->(find:FindingCandidateNode)
      -[:VERIFIES_DEFECT_IN]->(producer:FunctionNode)
WHERE exec.execution_status = 'COMPLETED'
  AND find.assertion_status IN ['TESTED', 'VIOLATION_CANDIDATE']
  AND coalesce(find.is_compiler_lint_or_balance_join, FALSE) = FALSE
  AND size(coalesce(find.evidence_refs, [])) > 0
MATCH (producer)-[:WRITES|ACQUIRES_MUT]->(shared:StateObjectNode)
      <-[:READS|ACQUIRES_MUT]-(propagator:FunctionNode)
WHERE propagator.node_id <> producer.node_id
MATCH (propagator)-[:WRITES|ACQUIRES_MUT]->(economic:StateObjectNode)
      <-[:READS|ACQUIRES_MUT]-(monetizer:FunctionNode)
WHERE monetizer.node_id <> propagator.node_id
  AND NOT EXISTS {
      MATCH (neg_target:ExecutionTargetNode)-[:EXECUTED_BY]->(neg_exec:FrameworkExecutionNode)
            -[:PRODUCES_CANDIDATE]->(neg_find:FindingCandidateNode)
      WHERE neg_target.node_id = monetizer.node_id
        AND neg_find.assertion_status IN ['CONTRADICTED', 'FALSIFIED']
  }
RETURN producer.node_id AS producer_id,
       propagator.node_id AS propagator_id,
       monetizer.node_id AS monetizer_id,
       find.evidence_refs AS seed_evidence,
       coalesce(find.p_bounty_score, 0.5) AS priority_hint
ORDER BY priority_hint DESC
LIMIT 25;
```

#### A.4.4 Live-Zählungen Neo4j L3 (aus Status-JSONs ohne Credential-Ausgabe)

- **[data/memory/multi_graph_sync_ledger.json](file:///C:/Users/User/Desktop/Shadow1/data/memory/multi_graph_sync_ledger.json#L10-L19):**
  - `neo4j_local.total_nodes`: **16.527**
  - `neo4j_local.total_edges`: **177.465**
  - `neo4j_local.verified_bounties`: **17**
  - `neo4j_local.taint_flows`: **4**
  - `neo4j_remote.remote_node_count`: **1.610** (`status: "SYNCHRONIZED"`)
- **[data/memory/dual_graph_verification_report.json](file:///C:/Users/User/Desktop/Shadow1/data/memory/dual_graph_verification_report.json#L4-L13):**
  - `function_nodes_count`: **12.458**
  - `markov_state_nodes_count`: **9**
  - `findings_count`: **25** (`CONFIRMED`: **17**, `CONTRADICTED`: **8**)
  - `corroborates_relationships_count`: **6**

---

### A.5 Sophia III SQLite-Tabellen (`asi_arch_memory.db`, `trajectories.sqlite`, `sophia_anti_loop.db`)

**Code-Definition:**
- [edge_memory/sophia_episodic_memory.py:32-150](file:///C:/Users/User/Desktop/Shadow1/edge_memory/sophia_episodic_memory.py#L32-L150)
- [edge_memory/sync_unified_multi_graph.py:919-996](file:///C:/Users/User/Desktop/Shadow1/edge_memory/sync_unified_multi_graph.py#L919-L996)
- [src/sui_audit_workflow/memory_graph.py:149-201](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/memory_graph.py#L149-L201), [Zeilen 1412–1434](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/memory_graph.py#L1412-L1434), [Zeilen 1844–1855](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/memory_graph.py#L1844-L1855)
- [src/sui_audit_workflow/triplet_matrix_and_control.py:699-714](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/triplet_matrix_and_control.py#L699-L714)
- [rust_controller/src/storage_router.rs:25-49](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs#L25-L49), [Zeilen 1326–1363](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs#L1326-L1363), [Zeilen 1653–1667](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs#L1653-L1667), [Zeilen 2041–2053](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs#L2041-L2053)

#### A.5.1 Vollständiges Schema & Live-Row-Counts in `data/memory/asi_arch_memory.db` (`6.950.912 Bytes`)

| Nr. | SQLite-Tabelle | Primärschlüssel (PK) | Vollständige Spalten & Typen (`PRAGMA table_info`) | Live-Rows (`mode=ro`) |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `sophia_episodes` | `episode_id TEXT` | `topology_hash TEXT`, `invariant_id TEXT`, `target_descriptor TEXT`, `verdict TEXT`, `confidence REAL`, `tokens_saved_estimate INTEGER`, `hit_count INTEGER`, `created_at TEXT`, `notes TEXT`, `cot_trajectory TEXT`, `negative_cache INTEGER` (`UNIQUE(topology_hash, invariant_id)`) | **5.418** |
| 2 | `sophia_episode_provenance` | `episode_id TEXT` | `package_digest TEXT`, `package_version TEXT`, `object_id TEXT`, `source_ref TEXT`, `tool_version TEXT`, `assertion_status TEXT`, `superseded_by TEXT`, `updated_at TEXT` | **0** |
| 3 | `cognee_telemetry_events` | `event_id TEXT` | `exec_id TEXT`, `tool_name TEXT`, `solver_family TEXT`, `property_id TEXT`, `pattern_code TEXT`, `execution_status TEXT`, `property_status TEXT`, `is_false_positive INTEGER`, `harness_fix TEXT`, `created_at TEXT` | **5.887** |
| 4 | `cognee_fp_penalties` | `strategy_arm TEXT` | `cumulative_penalty REAL`, `consecutive_contradictions INTEGER`, `updated_at REAL`, `pattern_code TEXT`, `fp_count INTEGER`, `ucb1_penalty REAL`, `status TEXT`, `last_updated TEXT`, `last_harness_hint TEXT` | **25** |
| 5 | `strategy_bandit_state` | `state_id TEXT` | `state_json TEXT`, `updated_at TEXT` (`state_id IN ('rust_ucb1_bandit', 'python_strategy_bandit')`) | **1** |
| 6 | `strategy_bandit_history` | `id INTEGER` (AUTOINCREMENT) | `arm_id TEXT`, `raw_reward REAL`, `clipped_reward REAL`, `context_key TEXT`, `mission_key TEXT`, `provenance TEXT`, `created_at REAL` | **4** |
| 7 | `verified_findings_v4` | `finding_id TEXT` | `protocol TEXT`, `affected_target TEXT`, `defect_class TEXT`, `severity TEXT`, `tvl_risk_usd REAL`, `bounty_estimate_usd REAL`, `blake3_digest TEXT`, `gate_status TEXT`, `checkpoint INTEGER`, `updated_at TEXT` | **3.185** |
| 8 | `graph_nodes` | `node_id TEXT` | `graph_plane TEXT`, `map_layer TEXT`, `node_label TEXT`, `protocol_name TEXT`, `package_version TEXT`, `channel TEXT`, `title TEXT`, `properties_json TEXT`, `content_sha256 TEXT` | **261** |
| 9 | `graph_edges` | `edge_id TEXT` | `source_id TEXT`, `target_id TEXT`, `edge_type TEXT`, `channel TEXT`, `properties_json TEXT` | **168** |
| 10 | `domain_patterns` | `pattern_id TEXT` | `pattern_code TEXT`, `category TEXT`, `title TEXT`, `entry_protocol TEXT`, `module_name TEXT`, `function_name TEXT`, `triplet_channel TEXT`, `move_defect_class TEXT`, `severity TEXT`, `formal_invariant TEXT` | **101** |
| 11 | `propertyspec_templates` | `template_id TEXT` | `property_id TEXT`, `template_name TEXT`, `touch_channel TEXT`, `move_defect_class TEXT`, `transition_scope TEXT`, `canonical_target_fn TEXT`, `compiler_status TEXT` | **20** |
| 12 | `calibration_pairs` | `calibration_id TEXT` | `protocol_name TEXT`, `pattern_code TEXT`, `template_id TEXT`, `title TEXT`, `vuln_package_digest TEXT`, `patched_package_digest TEXT`, `historical_loss_usd REAL`, `patched_false_positive_count INTEGER`, `phase6_gate_passed INTEGER` | **16** |
| 13 | `multi_defect_combinations` | `combo_id TEXT` | `tier TEXT`, `class_1_producer TEXT`, `class_2_propagator TEXT`, `class_3_monetizer TEXT`, `triplet_signature TEXT`, `shared_channel TEXT`, `target_protocols TEXT`, `combination_title TEXT`, `linked_pattern_code TEXT`, `linked_template_id TEXT`, `bounty_quality_score REAL`, `ucb1_bandit_score REAL` | **489** |
| 14 | `sync_telemetry` | *(kein PK)* | `ts TEXT`, `state TEXT` | **1** |

*(Hinweis: Zusätzlich legt [storage_router.rs:2041-2053](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs#L2041-L2053) bei einem Cognee-Penalty-Write die Tabelle `cognee_arm_penalties(strategy_arm TEXT PRIMARY KEY, cumulative_penalty REAL, consecutive_contradictions INTEGER, updated_at INTEGER)` an, und [memory_graph.py:1844-1855](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/memory_graph.py#L1844-L1855) definiert optional `graphnosis_engrams(engram_id TEXT PRIMARY KEY, package_digest TEXT, checkpoint INTEGER, property_id TEXT, status TEXT, tool_backend TEXT, evidence_hash TEXT, confidence REAL, updated_at TEXT)`).*

#### A.5.2 Weitere SQLite-Stores (`trajectories.sqlite` & `sophia_anti_loop.db`)

- **`data/memory/trajectories.sqlite` (`20.480 Bytes`):**
  1. `finding_records` (**8 Rows**): `finding_id TEXT PK, defect_class TEXT, protocol TEXT, module TEXT, function_name TEXT, severity TEXT, p_bounty_score REAL, status TEXT, description TEXT, tool TEXT, timestamp TEXT`
  2. `trajectories` (**2 Rows** lokal, **4 Rows** laut `multi_graph_sync_ledger.json`): `id TEXT PK, mission_id TEXT, target_protocol TEXT, tool_backend TEXT, counterexample_witness TEXT, bounty_score REAL, feedback_status TEXT, timestamp DATETIME`
- **`data/memory/sophia_anti_loop.db` (`36.864 Bytes`):**
  1. `sophia_episodes` (**3 Rows**): gleiches Basisschema wie in `asi_arch_memory.db` (ohne `cot_trajectory`/`negative_cache`)
  2. `graph_nodes` (**0 Rows**), `graph_edges` (**0 Rows**)

#### A.5.3 V13 Sophia Mission Key (6-Tupel-Deduplizierung)

Sowohl in Rust ([rust_controller/src/storage_router.rs:25-49](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs#L25-L49)) als auch in Python ([edge_memory/sophia_episodic_memory.py:32-57](file:///C:/Users/User/Desktop/Shadow1/edge_memory/sophia_episodic_memory.py#L32-L57)) ist ein Sophia-III-Episodenschlüssel strikt an das **6-Tupel** `SophiaMissionKey` gebunden:
$$\text{Key}_{\text{Sophia}} = \text{SHA256}\big(\texttt{package\_digest} \,\|\, \texttt{checkpoint\_or\_state\_hash} \,\|\, \texttt{property\_id} \,\|\, \texttt{object\_type\_binding\_hash} \,\|\, \texttt{seed\_corpus\_digest} \,\|\, \texttt{tool\_policy\_version}\big)$$
Dadurch wird verhindert, dass ein früheres `UNSAT`/`FALSIFIED`-Ergebnis einen Lauf nach einem Bytecode-Upgrade (`package_digest`), einem neuen Mainnet-Checkpoint (`checkpoint_or_state_hash`) oder einem neuen SMT-Seed-Corpus (`seed_corpus_digest`) fälschlich per Anti-Loop-Skip unterdrückt.

---

### A.6 Graphnosis `.gai` (`data/memory/graphnosis.gai`) — Epistemischer 7-Zustands-Lebenszyklus

**Code-Definition:** [edge_memory/graphnosis_engine.py:26-289](file:///C:/Users/User/Desktop/Shadow1/edge_memory/graphnosis_engine.py#L26-L289), Rust-Gegenstück in [rust_controller/src/dual_graph.rs:21-84](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs#L21-L84).

- **Dateiformat:** JSON mit Top-Level-Header `"format": "Graphnosis-GAI-v1"` und drei Maps:
  1. `nodes`: `Dict[str, GraphNode]` mit `node_id: str`, `kind: str` (`PackageVersion | Module | Function | StateObject | SecurityProperty | ToolExecution | Finding`), `label: str`, `properties: Dict[str, Any]`, `package_version: str`, `created_at: float`.
  2. `edges`: `Dict[str, GraphEdge]` mit `edge_id: str`, `source_id: str`, `target_id: str`, `relation: str` (`UPGRADES_TO | CONTAINS | CALLS | MUTATES | IMPLEMENTS_PROPERTY | TESTS | PRODUCED | CORROBORATES`), `is_directed: bool`, `weight: float`, `properties: Dict[str, Any]`.
  3. `assertions`: `Dict[str, AssertionRecord]` mit `assertion_id: str`, `subject_node_id: str`, `invariant_rule: str`, `status: str`, `provenance: List[str]`, `confidence: float`, `counterexample: Optional[str]`, `history: List[Dict]`, `updated_at: float`.
- **Epistemischer 7-Zustands-Automat (`AssertionStatus`, [graphnosis_engine.py:26-35](file:///C:/Users/User/Desktop/Shadow1/edge_memory/graphnosis_engine.py#L26-L35)):**
  $$\texttt{EXTRACTED} \longrightarrow \texttt{INFERRED} \longrightarrow \texttt{HYPOTHESIZED} \longrightarrow \texttt{TESTED} \longrightarrow \begin{cases} \texttt{CONFIRMED} & (\text{Gate B Dual-Witness / Fork-Replay}) \\ \texttt{CONTRADICTED} & (\text{Solver/Prover Refutation } \to \text{Cognee ECL}) \\ \texttt{STALE} & (\text{Transitive } \texttt{UPGRADES\_TO}\text{-Kaskade}) \end{cases}$$
- **Transitive Stale-Kaskade (`trigger_upgrade_cascade`, [graphnosis_engine.py:194-243](file:///C:/Users/User/Desktop/Shadow1/edge_memory/graphnosis_engine.py#L194-L243) & [dual_graph.rs:248-323](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs#L248-L323)):** Sobald eine Kante `(pkg_v_old)-[:UPGRADES_TO]->(pkg_v_new)` eingefügt wird, traversiert Graphnosis per BFS alle an `pkg_v_old` hängenden `Module`/`Function`/`SecurityProperty`-Knoten und setzt deren Assertions automatisch auf `STALE`.
- **Heutige Live-Zählung (`data/memory/graphnosis.gai`, `146.938 Bytes`):**
  - **160 Knoten:** `SecurityProperty`: **68**, `Function`: **68**, `ToolExecution`: **12**, `Finding`: **12**
  - **92 Kanten:** `IMPLEMENTS_PROPERTY`: **68**, `TESTS`: **12**, `PRODUCED`: **12**
  - **16 Assertions:** `CONFIRMED`: **16**

---

### A.7 PUMA `.metta` (`edge_memory/move_rules.metta` & `data/memory/move_rules.metta`) — Hyperon Symbolic Move Rules

**Code-Definition:** [edge_memory/move_rules.metta:1-74](file:///C:/Users/User/Desktop/Shadow1/edge_memory/move_rules.metta#L1-L74), [edge_memory/puma_symbolic_engine.py:1-290](file:///C:/Users/User/Desktop/Shadow1/edge_memory/puma_symbolic_engine.py#L1-L290).

PUMA kodiert Move-2024-Typsystem- und Kontext-Hygiene-Invarianten deklarativ in MeTTa (Hyperon S-Expressions). Die Datei `move_rules.metta` (**74 Zeilen**, identisch unter `edge_memory/move_rules.metta` und `data/memory/move_rules.metta` mit `3.472 Bytes`) definiert **11 Typdeklarationen** und **6 symbolische Gleichungsregeln** in 4 Domänenblöcken:

| Block | MeTTa-Typen / Prädikate | Symbolische Regel (`move_rules.metta`) | Semantische Wirkung in `PUMASymbolicEngine` |
| :--- | :--- | :--- | :--- |
| **1. Ability-System** | `(: Ability Type)`, `copy`, `drop`, `store`, `key`; `Struct`, `HotPotato`, `OwnedObject`, `SharedObject` | Atomare Typ-Deklarationen (Zeilen 9–19) | Fundiert das Move-Ability-Lattice $\mathcal{A} = \{\texttt{copy}, \texttt{drop}, \texttt{store}, \texttt{key}\}$. |
| **2. Hot-Potato-Linearität** | `(is-hot-potato $struct)`<br>`(validate-hot-potato-consumption $struct $producer-cmd $consumer-cmd $ptb-scope)` | `(= (is-hot-potato $struct) (and (not (has-ability $struct drop)) (not (has-ability $struct store))))` (Zeilen 25–35) | Ein Struct ohne `drop` und ohne `store` muss im **selben** PTB-Scope durch einen Consumer entpackt werden (`Verdict VALID` vs. `Verdict VIOLATION`). |
| **3. Key/Store Transfer-Sicherheit** | `(can-public-transfer $struct)`<br>`(validate-transfer-safety $struct $transfer-method)` | `(= (can-public-transfer $struct) (and (has-ability $struct key) (has-ability $struct store)))` (Zeilen 42–51) | Verbietet `transfer::public_transfer` auf Objekten mit `key`, denen `store` fehlt (Soulbound / Custom-Transfer-Policy). |
| **4. Multi-LLM Context Hygiene** | `ContextPacket`, `LLMWorker` (`Argon`, `Flash`, `FoundryRouter`)<br>`(is-verified-ground-truth $claim-status)`<br>`(validate-context-hygiene $context-packet $target-worker)` | `(= (is-verified-ground-truth $claim-status) (or (== $claim-status CONFIRMED) (== $claim-status EXTRACTED)))` (Zeilen 59–74) | Blockiert Context-Packets, die unbewiesene `HYPOTHESIZED`/`INFERRED`-Behauptungen ohne `strict-hygiene-flag` mit bestätigten AST/Bytecode-Fakten (`CONFIRMED`/`EXTRACTED`) vermischen. |

---

## Teil B: Mathematische Modelle — Formeln (Doku vs. Code), Nachrechnung & Fehleranalyse

Alle nachfolgenden numerischen Beispielrechnungen wurden mit dem Skript [verify_math_models.py](file:///C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/scratch/verify_math_models.py) exakt gegen die Implementierung verifiziert.

---

### B.1 UCB / Multi-Armed-Bandit-Varianten (6 Implementierungen im System)

#### B.1.1 Übersicht & Vergleichstabelle aller 6 Bandit-Varianten

| Nr. | Variante & Datei:Zeile | Arme ($K$) | Diskontfaktor $\gamma$ | Explorationskonstante $c$ | 15% Exploration Reserve | Kontext-Prior / Penalty-Term |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | **Rust Core Crate `DiscountedUcbArmState`**<br>[crates/scheduler/src/lib.rs:32-67](file:///C:/Users/User/Desktop/Shadow1/crates/scheduler/src/lib.rs#L32-L67) | Generisch | $\gamma = 0.95$ (`DEFAULT_DISCOUNT_GAMMA`) | Übergeben als `exploration_c` | Konstante `MANDATORY_EXPLORATION_RESERVE = 0.15` definiert | Kein Prior/Penalty im Basis-Struct |
| **2** | **Rust Level-1 `StrategyFamilyBandit`**<br>[rust_controller/src/scheduler.rs:221-507](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs#L221-L507) | **6** Strategie-Familien (5 Triplets + `single_property_direct`) | $\gamma = 0.95$ | $c = \sqrt{2} \approx 1.4142$ | **Ja:** alle $\text{round}(1/0.15) = 7$ Schritte (`total_steps % 7 == 0`) | L9-Deaktivierung wenn $\text{tp}+\text{fp} \ge 5 \land \frac{\text{tp}}{\text{tp}+\text{fp}} < 0.60$ |
| **3** | **Rust Level-2 `Ucb1Bandit` (Contextual Tool-UCB)**<br>[rust_controller/src/scheduler.rs:515-1583](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs#L515-L1583) | **9** (bzw. **10** mit `ParallaxForkReplay`) Tool-Arme | **$\gamma = 0.98$** (`default_discount_factor`, Zeile 538) | $c = \sqrt{2} \approx 1.4142$ | **Ja:** `next_step % 7 == 0` wählt Arm mit $\min n_a(\gamma)$ | $+\text{Prior}(a, \text{ctx}) \in [0.14, 0.20]$<br>$+\text{Penalty}_a \in [-0.40, -0.15]$ (klingt mit $0.95^t$ ab!) |
| **4** | **Python Level-1 `ContextualBanditScheduler`**<br>[src/sui_audit_workflow/triplet_matrix_and_control.py:582-1056](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/triplet_matrix_and_control.py#L582-L1056) | **5** kanonische Strategie-Familien | **$\gamma = 1.0$** (undiskontiert!) | $c = 1.414$ | **Nein** (nur `empirical_pulls == 0` Cold-Start) | Mit `prior_pulls = 1.0` und `prior_reward` $\in [0.83, 0.92]$ geimpft; Cognee-FP-Abzug |
| **5** | **Python Level-2 `Ucb1Bandit`**<br>[src/sui_audit_workflow/scheduler.py:46-86](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/scheduler.py#L46-L86) | **9** Tool-Arme | **$\gamma = 1.0$** (undiskontiert!) | $c = \sqrt{2}$ | **Nein** | `penalize_arm` addiert synthetischen Pull `pulls[a] += 1` mit `-abs(penalty)` |
| **6** | **Movy LibAFL-Booster (`MoveFuzzInputScore` & `update_score`)**<br>[external_frameworks/movy/crates/movy-fuzz/src/sched.rs:15-97](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy/crates/movy-fuzz/src/sched.rs#L15-L97), [executor.rs:249-389](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy/crates/movy-fuzz/src/executor.rs#L249-L389) | Corpus-Seeds & Move-Ziel-Funktionen | Zyklus-basiert (`WeightedScheduler`) | Power-Schedule (`FAST/COE/LIN/QUAD`) | — | Hot-Potato $+5000$ (`SCORE_TICK`), UCB1-Bridge $1000 \cdot \text{ucb1} \cdot (1+p) \cdot (1+e)$ |

---

#### B.1.2 Formeln & Code-Abgleich der einzelnen Bandit-Modelle

##### (1) Diskontierter UCB1 (`crates/scheduler` & Rust Level-1 `StrategyFamilyBandit`)
- **Formel laut Doku ([10_DOMAENENWISSEN:143-170](file:///C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/.user_uploaded/media_1795184303858_8d0f9990.md#L143-L170)) & Code ([crates/scheduler/src/lib.rs:42-66](file:///C:/Users/User/Desktop/Shadow1/crates/scheduler/src/lib.rs#L42-L66), [rust_controller/src/scheduler.rs:348-430](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs#L348-L430)):**
  Bei jedem Schritt $t$ mit gewähltem Arm $a_t$ und beobachtetem Reward $r_t \in [0, 1]$ werden **alle** Arme $i \in \{1, \dots, K\}$ exponentiell mit $\gamma = 0.95$ abdiskontiert:
  $$n_i^{(t)}(\gamma) = \gamma \cdot n_i^{(t-1)}(\gamma) + \mathbb{I}_{\{a_t = i\}}, \qquad R_i^{(t)}(\gamma) = \gamma \cdot R_i^{(t-1)}(\gamma) + r_t \cdot \mathbb{I}_{\{a_t = i\}}$$
  $$N^{(t)}(\gamma) = \sum_{j=1}^{K} n_j^{(t)}(\gamma), \qquad \text{UCB1}_i^{(t)}(\gamma) = \begin{cases} +\infty & \text{falls } n_i^{(t)}(\gamma) \le 10^{-9} \\ \dfrac{R_i^{(t)}(\gamma)}{n_i^{(t)}(\gamma)} + c \sqrt{\dfrac{\ln \max\big(1.0,\, N^{(t)}(\gamma)\big)}{n_i^{(t)}(\gamma)}} & \text{sonst} \end{cases}$$
- **15%-Explorationsreserve ([scheduler.rs:361-373](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs#L361-L373)):**
  Mit $\text{reserve\_period} = \max\big(2, \text{round}(1 / 0.15)\big) = 7$ gilt: Falls `total_steps > 0 && total_steps % 7 == 0`, wird deterministisch der aktive Arm mit dem kleinsten $n_i(\gamma)$ gewählt ($\arg\min_i n_i(\gamma)$).
- **L9 Precision-Guard ([scheduler.rs:433-462](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs#L433-L462)):**
  Falls für eine Strategie-Familie $\text{tp}_i + \text{fp}_i \ge 5$ und $\frac{\text{tp}_i}{\text{tp}_i + \text{fp}_i} < 0.60$, wird `deactivated_arms[i] = true` gesetzt (sofern mindestens ein anderer Arm aktiv bleibt).

##### (2) Rust Level-2 Contextual Tool-UCB (`Ucb1Bandit`, [rust_controller/src/scheduler.rs:515-1583](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs#L515-L1583))
- **Formel in der Implementierung ([scheduler.rs:861-879](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs#L861-L879), [Zeilen 1326–1508](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs#L1326-L1508)):**
  $$\text{Score}_{\text{ctx}}(a \mid C) = \frac{R_a(\gamma)}{n_a(\gamma)} + c \sqrt{\frac{\ln N(\gamma)}{n_a(\gamma)}} + \underbrace{P_{\text{Cognee}}(a)}_{\in [-0.40, 0.0]} + \underbrace{\text{Prior}(a, C)}_{\in [0.0, 0.20]}$$
- **Kontext-Priors $\text{Prior}(a, C)$ ([scheduler.rs:1337-1467](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs#L1337-L1467)):**
  - `ArithmeticOverflow` $\to$ `Z3Cvc5Smt` ($+0.20$), `SuiMoveProver` ($+0.18$)
  - `HotPotatoLinearity` $\to$ `MovyConcolic` ($+0.20$), `ItyFuzzConcolic` ($+0.16$)
  - `CapabilityLeak` $\to$ `SkryDatalogCpg` ($+0.20$), `MoveScannerTemplates` ($+0.15$)
  - `OracleLag` $\to$ `MovyFuzzer` ($+0.20$), `ParallaxForkReplay` ($+0.18$)
  - `VersionSkew` $\to$ `RevelaDecompiler` ($+0.20$), `SkryDatalogCpg` ($+0.16$)
  - `EconomicProceeds` $\to$ `ParallaxForkReplay` ($+0.20$), `MovyFuzzer` ($+0.18$), `ItyFuzzConcolic` ($+0.14$)
- **Abweichungen zwischen Doku und Implementierung:**
  1. **Diskontfaktor $\gamma = 0.98$ vs. $\gamma = 0.95$:** Während die Architektur-Doku und `StrategyFamilyBandit` durchgängig $\gamma = 0.95$ spezifizieren, initialisiert `Ucb1Bandit::default()` in [rust_controller/src/scheduler.rs:538](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs#L538) `discount_factor: 0.98` (Halbwertszeit $\frac{\ln 0.5}{\ln 0.98} \approx 34.3$ Schritte statt $\frac{\ln 0.5}{\ln 0.95} \approx 13.5$ Schritte). Gleichzeitig klingt `cognee_penalty_offset` innerhalb desselben `Ucb1Bandit` in [scheduler.rs:905](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs#L905) hartkodiert mit `* 0.95` pro Pull ab (`*offset *= 0.95`).
  2. **Cold-Start vor Kontext-Prior:** In `select_next_arm_contextual_tracked` ([scheduler.rs:1469-1481](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs#L1469-L1481)) wird jeder verfügbare Arm mit `pulls == 0` sofort mit unendlichem UCB-Bonus gewählt, **bevor** der Kontext-Prior ausgewertet wird. Erst wenn alle verfügbaren Arme mindestens einen gültigen Pull haben (oder der 15%-Reserve-Slot greift), entscheidet $\text{Score}_{\text{ctx}}(a \mid C)$.

##### (3) Python Strategy-UCB (`ContextualBanditScheduler`) & Python Tool-UCB (`Ucb1Bandit`)
- **Abweichung 1 (Fehlende Diskontierung $\gamma = 1.0$):** Weder [src/sui_audit_workflow/triplet_matrix_and_control.py:622-662](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/triplet_matrix_and_control.py#L622-L662) noch [src/sui_audit_workflow/scheduler.py:55-86](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/scheduler.py#L55-L86) diskontieren historische Pulls ($\gamma = 1.0$).
- **Abweichung 2 (Prior-Impfung in Python Strategy-UCB):** `ContextualBanditScheduler` initialisiert jeden der 5 Strategie-Arme mit `prior_pulls = 1.0` und `prior_reward` $\in \{0.92, 0.89, 0.86, 0.85, 0.83\}$ ([triplet_matrix_and_control.py:585-620](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/triplet_matrix_and_control.py#L585-L620)). Dadurch ist $\hat{\mu}_i$ zu Beginn bereits stark vorgespannt (`oracle_lag_liquidation_dust_flash` = $0.92$), wird aber durch die Trennung von `empirical_pulls == 0` in der Cold-Start-Runde einmalig pro Arm gezogen.
- **Abweichung 3 (Synthetischer Pull bei Penalty in Python Tool-UCB):** In [src/sui_audit_workflow/scheduler.py:83-86](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/scheduler.py#L83-L86) führt `penalize_arm(arm, penalty)` einfach `self.record_reward(arm, -abs(penalty))` aus — das inkrementiert `pulls[arm] += 1` und `total_rounds += 1`, obwohl gar kein Lauf stattgefunden hat, und reduziert dadurch zusätzlich den Explorationsbonus des bestraften Arms künstlich.

##### (4) Movy LibAFL-Booster (`MoveFuzzInputScore`, `update_score` & Cognition-Control-Bridge)
Movy v0.0.4 besitzt drei gekoppelte mathematische Booster-Mechanismen:
1. **Corpus-Testcase-Gewichtung (`MoveFuzzInputScore::compute` in [external_frameworks/movy/crates/movy-fuzz/src/sched.rs:22-96](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy/crates/movy-fuzz/src/sched.rs#L22-L96)):**
   Für einen Corpus-Eintrag $q$ mit Ausführungszeit $t_q$, durchschnittlicher Ausführungszeit $\bar{t}$, Bitmap-Größe $b_q$, mittlerer logarithmischer Bitmap-Größe $\bar{b}_{\log}$, Fuzz-Trefferzahl $h = \text{n\_fuzz}[q]$, Favored-Map-Referenzzähler $\text{tc\_ref}$ und Anzahl `MoveCall`-Befehle $m = \text{mcs}$:
   $$w(q) = \begin{cases} 5.0 & \text{falls } \text{scheduled\_count}(q) = 0 \lor \text{cycles} = 0 \\ \dfrac{1}{\log_{10}(h) + 1} \cdot \dfrac{\bar{t}}{t_q} \cdot \dfrac{\max(1,\, \log_2 b_q)}{\bar{b}_{\log}} \cdot (1 + \text{tc\_ref}) \cdot \psi(m) & \text{sonst} \end{cases}$$
   > [!WARNING]
   > **Entdeckter Code-Bug in `MoveFuzzInputScore` ([external_frameworks/movy/crates/movy-fuzz/src/sched.rs:83-89](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy/crates/movy-fuzz/src/sched.rs#L83-L89)):**
   > Der Sequenzlängen-Dämpfungsfaktor $\psi(m)$ ist im Code wie folgt implementiert:
   > ```rust
   > if mcs >= 2 {
   >     weight /= 2.0f64
   > } else if mcs >= 4 {
   >     weight /= 3.0f64
   > } else if mcs >= 8 {
   >     weight /= 4.0f64
   > }
   > ```
   > Da `mcs >= 2` als **erste** Bedingung einer `if / else if`-Kette geprüft wird, ist für jedes $m \ge 4$ bzw. $m \ge 8$ bereits `mcs >= 2` wahr! Die Zweige `mcs >= 4` ($\div 3.0$) und `mcs >= 8` ($\div 4.0$) sind **toter Code (unreachable)**; jede PTB-Sequenz mit $m \ge 2$ Calls wird pauschal nur durch $2.0$ geteilt.
2. **Hot-Potato Type-Graph Booster (`update_score` in [external_frameworks/movy/crates/movy-fuzz/src/mutators/object_data.rs:874-919](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy/crates/movy-fuzz/src/mutators/object_data.rs#L874-L919)):**
   Befinden sich in einer partiell konstruierten PTB offene Hot-Potato-Objekte $H = [T_1, \dots, T_k]$ (Structs ohne `drop`-Ability), wird das Sampling-Gewicht $S(f)$ jeder Funktion $f \in \text{Consumers}(T_j)$ im `SequenceMutator` um `SCORE_TICK = 5000` pro passendem Hot-Potato erhöht (Basisgewicht `INIT_FUNCTION_SCORE = 100`):
   $$S(f) = S_{\text{specific}}(f) + 5000 \cdot \sum_{T \in H} \mathbb{I}_{\{f \in \text{Consumers}(T)\}}, \qquad P(\text{sample } f) = \frac{S(f)}{\sum_{g} S(g)}$$
   Zudem sinkt die Wahrscheinlichkeit, einen weiteren MoveCall anzuhängen (statt einen zu löschen), ab Sequenzlänge $L > 3$ hyperbolisch ([sequence.rs:322-327](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy/crates/movy-fuzz/src/mutators/sequence.rs#L322-L327)):
   $$P(\text{append} \mid L) = \begin{cases} 1.0 & \text{falls } L \le 3 \\ \min\left(1.0,\, \dfrac{0.6 \times 7.0}{L}\right) = \min\left(1.0,\, \dfrac{4.2}{L}\right) & \text{falls } L > 3 \end{cases}$$
3. **Cognition-Control UCB1 $\to$ Movy Score Bridge (`apply_cognition_control_json` in [external_frameworks/movy/crates/movy-fuzz/src/executor.rs:276-331](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy/crates/movy-fuzz/src/executor.rs#L276-L331)):**
   Alle 50 Fuzzing-Zyklen lädt Movy `/dev/shm/shadow_ipc/movy_control_<target>.json` neu und transformiert `ucb1_score` $\in [0.1, 10.0]$, `cognee_penalty` $\in [-0.40, 0.0]$ und `elite_bonus` $\in [0.0, 5.0]$ in das Funktionsgewicht:
   $$S_{\text{derived}} = \max\Big(100,\, \text{round}\big(1000.0 \cdot \text{ucb1\_score} \cdot (1.0 + \text{cognee\_penalty}) \cdot (1.0 + \text{elite\_bonus})\big)\Big)$$

#### B.1.3 Numerische Nachrechnung (UCB1-Varianten)

Aus [verify_math_models.py](file:///C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/scratch/verify_math_models.py):
- **Beispiel 1 — Diskontierter UCB1 ($\gamma = 0.95, c = \sqrt{2}$, 3 Arme über 4 Schritte):**
  - **Schritt 1** (Arm 0 gezogen, $r=0.80$): $n = [1.0, 0, 0]$, $R = [0.80, 0, 0]$, $N(\gamma) = 1.0000 \implies \text{Scores} = [0.8000, +\infty, +\infty]$.
  - **Schritt 2** (Arm 1 gezogen, $r=0.50$): $n = [0.95, 1.0, 0]$, $R = [0.76, 0.50, 0]$, $N(\gamma) = 1.9500 \implies \text{Scores} = [1.9857, 1.6557, +\infty]$.
  - **Schritt 3** (Arm 2 gezogen, $r=0.65$): $n = [0.9025, 0.95, 1.0]$, $R = [0.7220, 0.4750, 0.65]$, $N(\gamma) = 2.8525$:
    $$\text{UCB}_0 = \frac{0.7220}{0.9025} + \sqrt{2}\sqrt{\frac{\ln(2.8525)}{0.9025}} = 0.8000 + 1.5241 = \mathbf{2.3241}$$
    $$\text{UCB}_1 = 0.5000 + 1.4855 = \mathbf{1.9855}, \qquad \text{UCB}_2 = 0.6500 + 1.4479 = \mathbf{2.0979}$$
  - **Schritt 4** (Arm 0 wird gewählt, $r=0.90$): $n = [1.8574, 0.9025, 0.95]$, $R = [1.5859, 0.4512, 0.6175]$, $N(\gamma) = 3.7099 \implies \text{Scores} = [\mathbf{2.0420}, \mathbf{2.2045}, \mathbf{2.3113}]$.
- **Beispiel 2 — Rust Level-2 Contextual UCB1 ($\gamma = 0.98$, $N(\gamma)=10.0, n_a=2.5, R_a=1.75$):**
  - Empirisches Mittel: $\hat{\mu}_a = \frac{1.75}{2.5} = 0.7000$
  - Explorationsbonus: $c\sqrt{\frac{\ln 10.0}{2.5}} = 1.41421356 \times \sqrt{\frac{2.302585}{2.5}} = \mathbf{1.3572}$
  - Basis-UCB: $0.7000 + 1.3572 = \mathbf{2.0572}$
  - Mit Kontext-Prior (`ArithmeticOverflow -> Z3Cvc5Smt`, $+0.20$): $\mathbf{2.2572}$
  - Mit zusätzlichem 1x Cognee-FP-Penalty ($-0.15$): $2.2572 - 0.15 = \mathbf{2.1072}$.

---

### B.2 Reward-Funktionen & Bekannte Reward-/Bandit-Fehler

#### B.2.1 Implementierte Reward-Formeln

1. **Basis-Reward `compute_measured_reward` ([rust_controller/src/scheduler.rs:1586-1601](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs#L1586-L1601)):**
   $$R_{\text{measured}} = \text{clamp}_{[0, 1]}\left(0.35 \cdot \min\left(1, \frac{\Delta\text{cov}_{\text{bps}}}{10000}\right) + 0.25 \cdot \min\left(1, \frac{\text{IG}_{\text{bits}}}{64}\right) + 0.30 \cdot \mathbb{I}_{\text{witness}} - 0.10 \cdot \min\left(1, \frac{t_{\text{ms}}}{B_{\text{ms}}}\right) - \max(0, P_{\text{fp}})\right)$$
2. **Ground-Truth-Gated Reward `compute_grounded_execution_reward` ([rust_controller/src/scheduler.rs:1615-1650](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs#L1615-L1650)):**
   - Gibt **strikt $0.0$** zurück, falls `execution_succeeded == false && !(witness_produced && is_grounded)` oder falls `(delta_coverage_bps == 0 && information_gain_bits <= 0.0 && !witness_produced)` oder falls `witness_produced && !is_grounded`.
   - Erlaubt bei Exit-Code $\ne 0$ (z. B. `sui-prover` / `cvlm` gibt Exit-Code `1` bei gefundenem Counterexample zurück!) genau dann einen positiven Reward, wenn `witness_produced && is_grounded == true`.
3. **6-Klassen Outcome-Policy `evaluate_bandit_outcome` ([rust_controller/src/bandit_policy.rs:410-571](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/bandit_policy.rs#L410-L571)):**

| Klasse | Bedingung (`bandit_policy.rs`) | `should_record_pull` | `raw_reward` Formel |
| :--- | :--- | :--- | :--- |
| **1. `TimeoutOrInfraFailure`** | `timed_out`, `exit_code IN (None, 124, 126, 127)`, `binary_missing`, `ungrounded_template`, oder `!execution_succeeded && !has_grounded_witness` | **`false`** (Pending Pull wird storniert!) | **$0.0$** |
| **2. `ContradictedOrFalsePositive`** | `is_false_positive_or_contradicted == true` | `true` | $\text{clamp}_{[-0.40, -0.15]}\big(-\max(0.15,\, P_{\text{fp}})\big)$ *(clipped\_reward $= 0.0$)* |
| **3. `DuplicateCorroboration`** | `is_duplicate_witness == true` | `true` | **$0.0$** (`increment_corroboration_only = true`) |
| **4. `GroundedZeroDelta`** | $\Delta E_{\text{new}} = 0 \land \text{IG}_{\text{bits}} \le 0 \land \neg\text{has\_grounded\_witness}$ | `true` | **$0.0$** (erhöht $n_a(\gamma)$, senkt Mittelwert!) |
| **5. `GroundedProgress`** | $\Delta E_{\text{new}} > 0 \lor \text{IG}_{\text{bits}} > 0$ (ohne Witness) | `true` | $\text{clamp}_{[0.01, 0.45]}\big(0.05 + 0.35\,\tilde{c} + 0.15\,\tilde{g} - 0.05\,\tilde{t} - P_{\text{fp}}\big)$ |
| **6. `GroundedWitnessOrProof`** | `has_grounded_witness == true` | `true` | $\text{clamp}_{[0.10, 1.00]}\big(0.45 + 0.30\,\tilde{c} + 0.25\,\tilde{g} - 0.10\,\tilde{t} - P_{\text{fp}}\big)$ |

*(wobei $\tilde{c} = \min(1, \Delta\text{cov}_{\text{bps}}/10000)$, $\tilde{g} = \min(1, \text{IG}_{\text{bits}}/64)$, $\tilde{t} = \min(1, t_{\text{ms}}/B_{\text{ms}})$).*

#### B.2.2 Numerische Nachrechnung (Reward-Funktionen)

1. **`compute_measured_reward` (Grounded Witness mit $\Delta\text{cov}=1500\text{ bps}$, $\text{IG}=32\text{ bits}$, $\text{witness}=\text{true}$, $t=3000\text{ ms}$, $B=30000\text{ ms}$, $P_{\text{fp}}=0$):**
   $$R = 0.35 \times 0.15 + 0.25 \times 0.50 + 0.30 \times 1.0 - 0.10 \times 0.10 = 0.0525 + 0.1250 + 0.3000 - 0.0100 = \mathbf{0.467500}$$
2. **`compute_measured_reward` (Explorativer Lauf mit $\Delta\text{cov}=0$, $\text{IG}=8\text{ bits}$, kein Witness, $t=6000\text{ ms}$, $B=30000\text{ ms}$):**
   $$R = 0.35 \times 0 + 0.25 \times 0.125 + 0 - 0.10 \times 0.20 = 0.03125 - 0.02000 = \mathbf{0.011250}$$
3. **`BanditPolicy` Klasse 5 (`GroundedProgress` mit $+5$ neuen Kanten bei $200$ Gesamtkanten $\implies \Delta\text{cov}=250\text{ bps}$, $\text{IG}=0$, $t=4000/30000\text{ ms}$):**
   $$R_{\text{Class5}} = 0.05 + 0.35 \times 0.025 - 0.05 \times \frac{4000}{30000} = 0.05 + 0.00875 - 0.006667 = \mathbf{0.052083}$$

#### B.2.3 Bekannte historische Fehler & aktuelle Diskrepanzen bei Rewards & Penalties

1. **Fehler 1 — Kumulative Ausführungszahlen (`executions_total` / `instructions_sum`) als Coverage-Reward:**
   - *Befund:* Frühere Läufe nutzten Movys kumulative `executions_total` (z. B. `76.700` in `eval.json`) oder `instructions_sum` als Proxy für `delta_coverage_bps`. Da `executions_total` monoton wächst, erhielt Movy selbst bei komplett stagnierender Kantenabdeckung ($\Delta E_{\text{new}} = 0$) in jedem Zyklus den Maximal-Coverage-Reward $+0.35$.
   - *Status im Code ([rust_controller/src/bandit_policy.rs:51-162](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/bandit_policy.rs#L51-L162)):* `parse_movy_eval_metrics_str` liest nun strikt `code_fb_edges_hit` und `code_fb_edges_total` (`MaxMapPow2Feedback("code-fb")` aus [sui_fuzz.rs:52-63](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy/crates/movy-fuzz/src/operations/sui_fuzz.rs#L52-L63)), verlangt $0 < \text{edges\_hit} \le \text{edges\_total}$ und berechnet $\Delta E_{\text{new}} = \max(0, \text{edges\_hit} - \text{high\_water\_mark})$ über `TargetCoverageTracker` ([bandit_policy.rs:254-308](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/bandit_policy.rs#L254-L308)).
   - *Restlücke auf der Live-VM:* In älteren laufenden Movy-Workern (siehe `artifacts/ref-run-2026-11-18/codex-live-runtime-audit.json:139-148`), deren Binary vor dem `code_fb_edges_hit`-Patch gebaut wurde, enthält `eval.json` nur `coverage_hits` und `executions_total`, aber noch kein `code_fb_edges_hit`/`code_fb_edges_total`. Für solche JSONs gibt `parse_movy_eval_metrics_str` `None` zurück ($\Delta E_{\text{new}} = 0$).
2. **Fehler 2 — Positive Floor-Rewards für Timeouts, fehlende Binaries und ungrounded Templates:**
   - *Befund:* Historisch erhielten Timeouts (`exit=124`), fehlende Binaries (`exit=127`, z. B. `cvlm`) oder ungrounded SMT-Templates (`[MODEL_TEMPLATE_UNGROUNDED]`, bei denen Z3/cvc5 auf freien Variablen triviales `sat` liefert) einen Basis-Floor-Reward ($+0.05$ bis $+0.35$).
   - *Status im Code:* Durch Klasse 1 (`TimeoutOrInfraFailure` in [bandit_policy.rs:437-460](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/bandit_policy.rs#L437-L460)) und den `is_grounded`-Check in [prover_smt.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/prover_smt.rs) sowie [scheduler.rs:1615-1650](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs#L1615-L1650) erhalten diese Fälle heute `reward = 0.0` und `should_record_pull = false` (`cancel_pending_selection`).
3. **Fehler 3 — Doppelte FP-Strafe & Penalty-Klemmung bei nicht-widerlegten Läufen:**
   - *Befund A (Clamp-Bug):* Ein früherer `.clamp(-0.40, -0.15)` ohne `is_contradicted`-Weiche zwang sogar valide Läufe (`delta = 0.0`) auf `-0.15`. In [edge_memory/cognee_ecl_feedback.py:163-173](file:///C:/Users/User/Desktop/Shadow1/edge_memory/cognee_ecl_feedback.py#L163-L173) und [rust_controller/src/storage_router.rs:2192-2197](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs#L2192-L2197) ist dies nun durch `if is_contradicted: clamp(-0.40, -0.15) else: 0.0` sowie den Idempotenz-Schlüssel `run_id::strategy_arm` behoben.
   - *Befund B (Aktive Diskrepanz zwischen 3 Modulen!):*
     - **Doku ([10_DOMAENENWISSEN:168](file:///C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/.user_uploaded/media_1795184303858_8d0f9990.md#L168)):** Nennt $-0.15$ bei 1x FP bis **$-0.45$** bei 3x FP.
     - **Cognee ECL & Rust StorageRouter ([cognee_ecl_feedback.py:169](file:///C:/Users/User/Desktop/Shadow1/edge_memory/cognee_ecl_feedback.py#L169), [storage_router.rs:2204](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs#L2204)):** Klemmen die kumulative Strafe auf **$[-0.40, -0.15]$** (Deckel bei $-0.40$ statt $-0.45$).
     - **Python `memory_graph.py` ([src/sui_audit_workflow/memory_graph.py:1615-1620](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/memory_graph.py#L1615-L1620)):** Berechnet `ucb1_penalty` als **positive** Zahl $0.15 \times \text{fp\_count}$ bzw. ab $\text{fp\_count} \ge 3$ als $\min(0.95,\, 0.30 \times \text{fp\_count})$ (bis $+0.95$!) und zieht `abs(ucb1_penalty)` in [triplet_matrix_and_control.py:725-727](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/triplet_matrix_and_control.py#L725-L727) vom Strategie-Arm ab, während `cognee_fp_penalties` in `asi_arch_memory.db` gleichzeitig negative Werte (`cumulative_penalty = -0.40`) aus `cognee_ecl_feedback.py` speichert!

---

### B.3 Bayes / Posterior ($p_{\text{bounty}}$ & 2-Witness Gate B)

#### B.3.1 Zwei-Zeugen-Bayes-Formel (Gate B)

**Code-Definition:** [rust_controller/src/result_schema.rs:447-462](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/result_schema.rs#L447-L462) (`compute_two_witness_bayesian_posterior`) & [scripts/shadow_movy_l0_l9_engine.py:1484-1500](file:///C:/Users/User/Desktop/Shadow1/scripts/shadow_movy_l0_l9_engine.py#L1484-L1500) (`compute_bayes_gate_b`).

Für zwei **bedingt unabhängige** Verifikationszeugen $E_1, E_2$ mit True-Positive-Raten $\text{TPR}_1, \text{TPR}_2$, False-Positive-Raten $\text{FPR}_1, \text{FPR}_2$ und a-priori-Schwachstellenwahrscheinlichkeit $P(V) = p_0$ gilt:
$$P(V \mid E_1, E_2) = \frac{p_0 \cdot \text{TPR}_1 \cdot \text{TPR}_2}{p_0 \cdot \text{TPR}_1 \cdot \text{TPR}_2 + (1 - p_0) \cdot \text{FPR}_1 \cdot \text{FPR}_2}$$

#### B.3.2 Numerische Nachrechnung für verschiedene Priors ($\text{TPR}_1 = \text{TPR}_2 = 0.90$, $\text{FPR}_1 = \text{FPR}_2 = 0.10$)

| Prior $p_0 = P(V)$ | Zähler $p_0 \cdot \text{TPR}_1 \text{TPR}_2$ | Falsch-Positiv-Term $(1-p_0)\text{FPR}_1 \text{FPR}_2$ | Nenner | Exakter Posterior $P(V \mid E_1, E_2)$ | Gate-B-Schwelle ($\ge 0.9346$) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| $0.01$ (Ungefiltert) | $0.008100$ | $0.009900$ | $0.018000$ | **$0.450000$ ($45.00\%$)** | `FAIL` (Einzelzeuge mit $p_0=0.01$ hätte nur $8.33\%$) |
| $0.05$ | $0.040500$ | $0.009500$ | $0.050000$ | **$0.810000$ ($81.00\%$)** | `FAIL` |
| $0.10$ | $0.081000$ | $0.009000$ | $0.090000$ | **$0.900000$ ($90.00\%$)** | `FAIL` |
| **$0.15$ (Kùzu-L2-gefiltert)** | **$0.121500$** | **$0.008500$** | **$0.130000$** | **$0.934615$ ($93.46\%$)** | **`PASS` in Rust (`>= 0.9346`)** |
| $0.20$ | $0.162000$ | $0.008000$ | $0.170000$ | **$0.952941$ ($95.29\%$)** | `PASS` |

#### B.3.3 Bekannte Fehler & Diskrepanzen beim Gate-B-Bayes-Modell

1. **Same-Source Regex-AST-Echo (Behoben in [shadow_movy_l0_l9_engine.py:1502-1602](file:///C:/Users/User/Desktop/Shadow1/scripts/shadow_movy_l0_l9_engine.py#L1502-L1602)):**
   In der Offline-L0–L9-Engine stammen sowohl die Kùzu-L2-Treffer ($W_1\dots W_{10}$) als auch die Arithmetik-Findings ($P_1\dots P_8$) aus **demselben** Regex-AST-Parser `MoveAstParser`. Die bedingte Unabhängigkeit $P(E_1, E_2 \mid \neg V) = \text{FPR}_1 \cdot \text{FPR}_2$ ist damit verletzt ($\text{FPR}_{1 \land 2} \approx \text{FPR}_1$). Früher gab die Engine dennoch pauschal `0.9346` aus. Heute setzt [shadow_movy_l0_l9_engine.py:1556-1602](file:///C:/Users/User/Desktop/Shadow1/scripts/shadow_movy_l0_l9_engine.py#L1556-L1602) ehrlich `same_source_echo = True`, `independent_witness = False`, `bayes_precision = None` und `meets_gate_b = False` (Live-VM-Status heute: `gate_b_verified_count: 27` Kandidaten, `gate_b_independent_witness_count: 0`, `gate_b_bayes_precision: null`).
2. **Rundungs-Diskrepanz $0.9346$ vs. $0.935$ zwischen Rust und Python:**
   - `compute_bayes_gate_b(0.15, 0.90, 0.10, 0.90, 0.10)` in [shadow_movy_l0_l9_engine.py:1500](file:///C:/Users/User/Desktop/Shadow1/scripts/shadow_movy_l0_l9_engine.py#L1500) rundet das Ergebnis auf 4 Nachkommastellen: `round(0.93461538..., 4) == 0.9346`.
   - In [shadow_movy_l0_l9_engine.py:1598](file:///C:/Users/User/Desktop/Shadow1/scripts/shadow_movy_l0_l9_engine.py#L1598) prüft Python jedoch `precision >= 0.935`! Mit den Standardparametern ($p_0=0.15, \text{TPR}=0.90, \text{FPR}=0.10$) ergibt `0.9346 >= 0.935` **`False`**, während Rust in [rust_controller/src/result_schema.rs:507](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/result_schema.rs#L507) `self.gate_b_posterior >= 0.9346` prüft und **`True`** liefert!

#### B.3.4 7-Faktor Bounty-Qualitätsscore $p_{\text{bounty}}$

**Code-Definition:** [src/sui_audit_workflow/triplet_matrix_and_control.py:1085-1105](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/triplet_matrix_and_control.py#L1085-L1105) (`BountyEvidenceScore.p_bounty`), Gate-Schwelle in [rust_controller/src/result_schema.rs:304](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/result_schema.rs#L304) (`bounty_probability() >= 0.85`).

$$p_{\text{bounty}} = 0.22\,x_{\text{reach}} + 0.20\,x_{\text{inv}} + 0.18\,x_{\text{impact}} + 0.12\,x_{\text{corr}} + 0.10\,x_{\text{repro}} + 0.10\,x_{\text{patch}} + 0.08\,x_{\text{clean}}$$
mit $\sum_{k=1}^7 w_k = 0.22 + 0.20 + 0.18 + 0.12 + 0.10 + 0.10 + 0.08 = 1.00$.
- **Numerisches Beispiel:** Für $\mathbf{x} = (1.0, 1.0, 0.95, 0.90, 0.90, 0.95, 1.0)$ ergibt sich:
  $$p_{\text{bounty}} = 0.22(1.0) + 0.20(1.0) + 0.18(0.95) + 0.12(0.90) + 0.10(0.90) + 0.10(0.95) + 0.08(1.0) = \mathbf{0.9640} \ge 0.85$$

---

### B.4 Markov / POMDP (Sophia 9x9 Absorbing Chain & Dirichlet-Policy)

**Code-Definition:** [rust_controller/src/scheduler_mmode.rs:285-597](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler_mmode.rs#L285-L597) (`CampaignState`, `MarkovCampaignMachine`, `DirichletMarkovPolicy`), Doku-Referenz: [10_DUAL_GRAPH_COMBINATORICS_AND_MARKOV_SYSTEM_VERIFICATION.md:145-218](file:///C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/.user_uploaded/media_1795184303841_8750cd0f.md#L145-L218).

#### B.4.1 Zustandsraum & kanonische $9 \times 9$ Übergangsmatrix $T$

Die Kette besitzt 7 transiente Zustände $S_0 \dots S_6$ und 2 absorbierende Zustände $S_7$ (`Falsified`), $S_8$ (`Confirmed`):
$$T = \begin{pmatrix} Q_{7 \times 7} & R_{7 \times 2} \\ \mathbf{0}_{2 \times 7} & I_{2 \times 2} \end{pmatrix}$$
Laut [rust_controller/src/scheduler_mmode.rs:394-413](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler_mmode.rs#L394-L413) (`canonical_transition_matrix`, zeilenweise exakt identisch zur Doku):
- $S_0 (\text{Ingest}) \to S_1 = 1.00$
- $S_1 (\text{Slice}) \to S_2 = 0.65,\; S_7 = 0.35$
- $S_2 (\text{Synthesize}) \to S_3 = 0.88,\; S_7 = 0.12$
- $S_3 (\text{Prove}) \to S_4 = 0.20,\; S_7 = 0.80$
- $S_4 (\text{Witness}) \to S_5 = 0.91,\; S_7 = 0.09$
- $S_5 (\text{Corroborate}) \to S_6 = 0.85,\; S_7 = 0.15$
- $S_6 (\text{Anchor}) \to S_8 = 0.84,\; S_7 = 0.16$
- $S_7 (\text{Falsified}) \to S_7 = 1.00$, $\quad S_8 (\text{Confirmed}) \to S_8 = 1.00$.

#### B.4.2 Fundamentalmatrix $N = (I - Q)^{-1}$, Erwartete Schritte & Absorptionswahrscheinlichkeiten $B = N \cdot R$

In [scheduler_mmode.rs:458-512](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler_mmode.rs#L458-L512) wird $N = (I_7 - Q)^{-1}$ zur Laufzeit mittels $7 \times 7$ Gauß-Jordan-Elimination mit Spaltenpivotierung invertiert. Da $Q$ in der kanonischen Initialisierung eine reine Superdiagonal-Matrix ist ($Q_{i, i+1} = p_i$), gilt analytisch für die erste Zeile $N_{0, j} = \prod_{k=0}^{j-1} p_k$:

| Startzustand $S_i$ | $N_{0, i}$ (Erwartete Besuche aus $S_0$) | Erwartete Schritte bis Absorption $\mathbb{E}[\text{Steps} \mid S_i] = \sum_j N_{i,j}$ | Absorptionswahrscheinlichkeit $P(S_7\text{ Falsified} \mid S_i)$ | Absorptionswahrscheinlichkeit $P(S_8\text{ Confirmed} \mid S_i)$ |
| :--- | :--- | :--- | :--- | :--- |
| **$S_0$ (`Ingest`)** | $1.0000000$ | **$3.5289924$** | **$0.9256697$ ($92.57\%$)** | **$0.0743303$ ($7.43\%$)** |
| **$S_1$ (`Slice`)** | $1.0000000$ | $2.5289924$ | $0.9256697$ ($92.57\%$) | $0.0743303$ ($7.43\%$) |
| **$S_2$ (`Synthesize`)** | $0.6500000$ | $2.3522960$ | $0.8856458$ ($88.56\%$) | $0.1143542$ ($11.44\%$) |
| **$S_3$ (`Prove`)** | $0.5720000$ | $1.5367000$ | $0.8700520$ ($87.01\%$) | $0.1299480$ ($12.99\%$) |
| **$S_4$ (`Witness`)** | $0.1144000$ | $2.6835000$ | $0.3502600$ ($35.03\%$) | $0.6497400$ ($64.97\%$) |
| **$S_5$ (`Corroborate`)** | $0.1041040$ | $1.8500000$ | $0.2860000$ ($28.60\%$) | $0.7140000$ ($71.40\%$) |
| **$S_6$ (`Anchor`)** | $0.0884884$ | $1.0000000$ | $0.1600000$ ($16.00\%$) | $0.8400000$ ($84.00\%$) |

- **Abweichung Doku vs. Code bei $\mathbb{E}[\text{Steps} \mid S_0]$ ($3.529$ vs. $4.12$):**
  In [10_DUAL_GRAPH_COMBINATORICS_AND_MARKOV_SYSTEM_VERIFICATION.md:196-206](file:///C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/.user_uploaded/media_1795184303841_8750cd0f.md#L196-L206) nennt die Doku in Zeile 198 zunächst $\approx \mathbf{4.12\text{ Schritte}}$ ("inkl. Retry-Schleifen bei partiellen Beweisen"), rechnet aber unmittelbar darunter in Zeile 203 exakt die obige Summe $1 + 1 + 0.65 + 0.572 + 0.1144 + 0.104104 + 0.0884884 = \mathbf{3.5289924 \approx 3.529\text{ Schritte}}$ sowie $P(S_8 \mid S_0) = 0.0884884 \times 0.84 = \mathbf{7.433\%}$ vor. Der Unit-Test in [scheduler_mmode.rs:514](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler_mmode.rs#L514) prüft entsprechend `< 10.0`.
- **Dirichlet-Multinomial-Posterior (`DirichletMarkovPolicy`, [scheduler_mmode.rs:537-597](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler_mmode.rs#L537-L597)):**
  Initialisiert Pseudocounts $\alpha_{i,j}^{(0)} = \max(0.01,\, 10.0 \cdot T_{i,j}^{\text{canon}})$ und aktualisiert bei jedem beobachteten Übergang $S_i \to S_j$:
  $$\alpha_{i,j}^{(t)} = \alpha_{i,j}^{(t-1)} + 1.0, \qquad \hat{T}_{i,j}^{(t)} = \mathbb{E}[p_{i,j} \mid \mathcal{D}] = \frac{\alpha_{i,j}^{(t)}}{\sum_{k=0}^{8} \alpha_{i,k}^{(t)}}$$

---

### B.5 Kombinatorik (Mehrdefekt-Kombinationen, DualGraph, 4D-Suchraum & MAP-Elites Pareto)

#### B.5.1 Drei-Stufen-Trichter: $\binom{30}{3} = 4.060 \longrightarrow 796$ aktive Triplets

**Code-Definition:** [src/sui_audit_workflow/triplet_matrix_and_control.py:1-210](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/triplet_matrix_and_control.py#L1-L210), [rust_controller/src/search_planner.rs:14-120](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/search_planner.rs#L14-L120), [edge_memory/sync_unified_multi_graph.py:240-360](file:///C:/Users/User/Desktop/Shadow1/edge_memory/sync_unified_multi_graph.py#L240-L360).

1. **Ungefilterter Kombinationsraum:** Aus $N = 30$ kanonischen Move-Defektklassen (`A1..A4`, `B1..B4`, `C1..C4`, `D1..D4`, `E1..E4`, `F1..F5`, `G1..G5`) entstehen:
   $$\binom{30}{3} = \frac{30 \times 29 \times 28}{6} = \mathbf{4.060\text{ ungeordnete 3-Defekt-Triplets}}$$
2. **Tier 1 (`Same-Channel Combinations = 96`) — Zwei konkurrierende Partitionen im Code dokumentiert ([triplet_matrix_and_control.py:8-13, 53-84](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/triplet_matrix_and_control.py#L8-L13)):**
   - **Partition A (Disjunkte Primärkanal-Partition $8+5+5+5+5+2 = 30$ Klassen):**
     `Arithmetik & Präzision` ($8$: `A1,A2,A3,B1,B2,B3,F2,G4`), `Objekt- & Typ-Sicherheit` ($5$: `A4,D1,D4,E1,E3`), `Berechtigung & Capability` ($5$: `E2,E4,F4,G1,G2`), `Upgrade & Versionierung` ($5$: `B4,D2,D3,G3,G5`), `Orakel & Zeit` ($5$: `C1,C2,C3,C4,F3`), `Ökonomie & Liquidation` ($2$: `F1,F5`):
     $$N_{\text{Tier1}}^{(A)} = \binom{8}{3} + 4 \cdot \binom{5}{3} + \binom{2}{3} = 56 + 4 \times 10 + 0 = \mathbf{96}$$
   - **Partition B (Historische balancierte Kanal-Matrix $7+6+6+5+5+3$ in `HISTORICAL_BALANCED_CHANNEL_BUCKETS`, Zeilen 53–84):**
     $$\binom{7}{3} + \binom{6}{3} + \binom{6}{3} + \binom{5}{3} + \binom{5}{3} + \binom{3}{3} = 35 + 20 + 20 + 10 + 10 + 1 = \mathbf{96}$$
     *Bekannter Modellbefund:* Um in Partition B auf $\binom{6}{3}=20$ im Kanal `Berechtigung` zu kommen, wurde `A1` (`Q64.64 Bit-Shift Overflow`) historisch sowohl in `Arithmetik` als auch in `Berechtigung` gezählt ($\sum n_c = 32 > 30$). Partition A behebt diese Doppelzählung bei exakt gleichem Summenwert $96$.
3. **Tier 2 (`Causal Chains: Producer x Propagator x Monetizer -> 300 Top-Bounty`) — Drei Zählvarianten:**
   - **Variante 1 (Volle 30-Klassen-Rollentabelle):** $13\text{ Producer} \times 10\text{ Propagator} \times 7\text{ Monetizer} = \mathbf{910}$ rohe Tripel.
   - **Variante 2 (24-Klassen-Diagramm-Subset $9 \times 8 \times 7 = 504$):** Mit `F5` als 7. Monetizer teilen sich **371** von 504 Tripeln mindestens einen Kanal.
   - **Variante 3 (Legacy-Code `MONETIZER_IDS` in [triplet_matrix_and_control.py:39](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/triplet_matrix_and_control.py#L39)):** In `MONETIZER_IDS = ("B2", "E1", "E3", "F1", "F2", "F3", "F4")` ist `E1` (eigentlich Producer) anstelle von `F5` eingetragen; dadurch entstehen **389** kanalkompatible Tripel, die anschließend per `[:300]` auf die **300** Top-Bounty-Ketten gekürzt werden.
4. **Tier 3 (`Cross-Protocol Cascading Triplets = 400`):**
   $\binom{5}{3} = 10$ Protokoll-Dreiecke über den 5 Kernprotokollen (`NAVI, Cetus, Scallop, Suilend, DeepBook_v3`) bzw. 6 gerichtete Kopplungen, normiert auf **400** priorisierte Cross-Protocol-Triplets.
5. **Gesamttrichter:**
   $$N_{\text{aktiv}} = 96\text{ (Tier 1)} + 300\text{ (Tier 2)} + 400\text{ (Tier 3)} = \mathbf{796\text{ Triplets}} \quad \left(\text{Reduktion um } 1 - \frac{796}{4060} = \mathbf{80.39\%}\right)$$
   *(Hinweis zur Datenbanktabelle `multi_defect_combinations` / `MultiDefectComboNode`: [sync_unified_multi_graph.py:240-360](file:///C:/Users/User/Desktop/Shadow1/edge_memory/sync_unified_multi_graph.py#L240-L360) erzeugt zunächst `build_485_multi_defect_combinations()` = 8 benannte Archetypen + 96 Tier-1 + 381 Tier-2 = **485** Kombinationen und fügt 4 verifizierte `job_true`-Kombinationen hinzu = **489 Rows** in SQLite & Kùzu L1).*

#### B.5.2 4D-Suchraum-Matrix ($12.458 \times 30 = 373.740$)

In [rust_controller/src/search_space_4d.rs:27-108](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/search_space_4d.rs#L27-L108) ist der 4D-Suchraum $\mathcal{S}_{4\text{D}} = \mathcal{F} \times \mathcal{D} \times \mathcal{T} \times \mathcal{G}$ definiert:
$$|\mathcal{F}| \times |\mathcal{D}| = 12.458\text{ Mainnet-Move-Funktionen} \times 30\text{ Defektklassen} = \mathbf{373.740\text{ Evaluationszellen}}$$

#### B.5.3 5D & 10D MAP-Elites Pareto-Dominanz ([rust_controller/src/scheduler_mmode.rs:13-279](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler_mmode.rs#L13-L279))

- **5D-Pareto-Vektor (`ParetoFitness`, Zeilen 78–112):**
  $$\mathbf{f}_{5\text{D}}(x) = \big(+\text{defect\_reach},\; +\text{centrality},\; +\text{tvl\_exposure},\; -\text{solver\_cost},\; -\text{fp\_risk}\big)$$
  $A \succ_{5\text{D}} B \iff \forall k \in \{1..3\}: f_k(A) \ge f_k(B) \;\land\; \forall m \in \{4,5\}: f_m(A) \le f_m(B)$ mit mindestens einer strikten Ungleichung.
- **10D-Pareto-Vektor (`MapElitesFitness10D`, Zeilen 115–192):**
  Maximiert 7 Dimensionen (`ast_coverage_pct`, `smt_constraints_solved`, `hot_potato_depth`, `shared_objects_mutated`, `oracle_staleness_delta`, `economic_extractable_value_usd`, `bayesian_posterior_confidence`) und minimiert 3 Kosten-Dimensionen (`gas_consumed`, `execution_latency_ms`, `false_positive_penalty_rate`).
- **Tie-Breaker im MAP-Elites-Grid (`MapElitesArchive::insert_10d`, Zeilen 247–273):**
  Dominiert der neue Kandidat den bisherigen Elite-Eintrag derselben Behavior-Zelle `(defect_family, protocol_tier, call_depth_bucket)` **oder** sind beide unvergleichbar, aber `candidate.scalar_tiebreaker_score() > incumbent.scalar_tiebreaker_score()`, ersetzt er den Zelleintrag:
  $$S_{\text{10D}}(x) = 0.20\,c_{\text{ast}} + 0.15\,\min\left(1, \frac{n_{\text{smt}}}{50}\right) + 0.15\,\min\left(1, \frac{d_{\text{hp}}}{5}\right) + 0.10\,\min\left(1, \frac{n_{\text{shared}}}{5}\right) + 0.10\,\min\left(1, \frac{\Delta t_{\text{ora}}}{3600}\right) + 0.20\,\min\left(1, \frac{\text{EV}_{\text{USD}}}{10^5}\right) + 0.25\,p_{\text{bayes}} - 0.05\,\min\left(1, \frac{\text{gas}}{5\cdot 10^7}\right) - 0.05\,\min\left(1, \frac{t_{\text{ms}}}{3\cdot 10^4}\right) - 0.15\,r_{\text{fp}}$$

---

### B.6 SMT-Kodierungen (`QF_BV256`, M1–M8 & Source-Grounded Synthesizer)

#### B.6.1 Typisierte PropertySpec-AST (`M1`–`M8` in [rust_controller/src/property_spec.rs:522-1046](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs#L522-L1046))

`PropertySpec::compile_to_smtlib2()` übersetzt Move-Sicherheitsinvarianten in **256-Bit Bit-Vector SMT-LIB2 (`(set-logic QF_BV)`)**, wobei die **Negation** der Invariante $\neg \Phi$ assertiert wird (`SAT` = Gegenbeispiel/Exploit-Zeuge, `UNSAT` = Invariante hält):

| AST-Variante (`TypedPredicateAst`) | Mathematische Invariante $\Phi$ bzw. negierte Verletzungsbedingung $\neg\Phi$ (`QF_BV256`) |
| :--- | :--- |
| **`M1OracleLagWindow`** | $\neg\Phi:\; (t_{\text{clock}} > t_{\text{oracle}}) \land (t_{\text{clock}} - t_{\text{oracle}} > \Delta_{\max}) \land (t_{\text{clock}} - t_{\text{oracle}} \le \tau_{\text{keeper}})$ (`bvugt`, `bvsub`, `bvule`) |
| **`M2RoundingAsymmetryDrain`** | $\neg\Phi:\; \text{out}_{\text{down}} = \lfloor \frac{\text{in} \cdot w}{S} \rfloor \land \text{repay}_{\text{up}} = \lfloor \frac{\text{out}_{\text{down}} \cdot S + (w - 1)}{w} \rfloor \land (\text{repay}_{\text{up}} < \text{in}) \land (\text{in} - \text{repay}_{\text{up}} \ge \delta_{\min})$ |
| **`M3ShareInflationFirstDepositor`** | $\neg\Phi:\; (\text{supply}_0 = 0) \land (\text{dep}_{\text{att}} = 1) \land (\text{donate} \ge \text{dep}_{\text{victim}}) \land \lfloor \frac{\text{dep}_{\text{victim}} \cdot 1}{1 + \text{donate}} \rfloor = 0$ (`bvudiv`) |
| **`M4PackageUpgradeVersionDesync`** | $\neg\Phi:\; (v_{\text{old}} < v_{\text{shared}}) \land (\text{old\_entry\_callable} = 1) \land (\text{missing\_assert} = 1)$ |
| **`M5CrossModuleInvariantConjunction`** | $\neg\Phi:\; \neg(\text{lhs}_A \ge \text{rhs}_A \land \text{lhs}_B \ge \text{rhs}_B) \equiv (\text{lhs}_A < \text{rhs}_A) \lor (\text{lhs}_B < \text{rhs}_B)$ |
| **`M6HotPotatoPoolBijection`** | $\neg\Phi:\; (\text{borrow\_pool} \ne \text{repay\_pool}) \land (\text{repay\_accepted} = 1)$ (`distinct`) |
| **`M7LiquidationWaterfallDust`** | $\neg\Phi:\; (\text{debt}_{\text{post}} = 0) \land (\text{coll}_{\text{post}} > \theta_{\text{dust}}) \land (\text{bad\_debt}_{\text{post}} > \text{bad\_debt}_{\text{pre}})$ |
| **`M8BitShift256Overflow`** | $\neg\Phi:\; (\text{val} > \text{mask}_{\text{guard}}) \land \big((\text{val} \ll s) \bmod 2^{256} < \text{val}\big)$ (`bvshl`, `bvult`) |

#### B.6.2 Source-Grounded `QF_BV256` Synthesizer ([rust_controller/src/invariant_synthesizer.rs:550-1356](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/invariant_synthesizer.rs#L550-L1356))

Um das historische Problem ungroundeter generischer SMT-Templates (`(assert (not (bvule post_balance pre_balance)))` auf freien Variablen $\to$ 100% triviale `SAT`-Artefakte) zu eliminieren, parst `synthesize_grounded_smt2_from_source` den echten `.move`-Quelltext des Zielmoduls (`extract_move_function_window`, `extract_shift_amounts`, `extract_hex_literals`, `extract_numeric_literals_u64`) und erzeugt nur dann ein `;; [BYTECODE_GROUNDED_SMT2]`-Skript, wenn das entsprechende Code-Muster im Move-Quelltext nachgewiesen ist (andernfalls `GroundedSmtPlan::NotApplicable`):
- **Beispiel `A1_Q64_64_SHLW_OVERFLOW` ([invariant_synthesizer.rs:621-689](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/invariant_synthesizer.rs#L621-L689)):**
  Prüft im Move-Code die Cetus-Maske `mask = 1 << (256 - s)` vs. die korrekte obere Schranke `(1 << (256 - s)) - 1` für `(_ BitVec 256)`:
  $$\exists x \in [1, 2^{256}-1]:\; (x \le \text{guard\_limit}) \land (\text{high\_bits}(x, 256-s) \ne 0) \land \big((x \ll s) \bmod 2^{256} < x\big)$$
  Für $s = 64$ und die fehlerhafte Schranke $\text{guard\_limit} = \texttt{0x10000000000000000} \ll 128 = 2^{192}$ liefert der Dual-Solver (`cvc5 --bitblast=eager` + `z3`, [rust_controller/src/prover_smt.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/prover_smt.rs)) exakt den Zeugen $x = 2^{192}$, da $2^{192} \le 2^{192}$, aber $(2^{192} \ll 64) \bmod 2^{256} = 0 < 2^{192}$!

---

## Teil C: Domänenwissen — Datenfluss in Graph und UCB, Writer/Leser/Wirkung & Lücken

**Referenzdokumente:** [10_DOMAENENWISSEN_UND_KOGNITIONS_REGELKREIS.md](file:///C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/.user_uploaded/media_1795184303858_8d0f9990.md), [13_DOMAIN_KNOWLEDGE_AUDIT_AND_CROSS_PROTOCOL_SYNTHESIS.md](file:///C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/.user_uploaded/media_1795184303861_86cc2368.md).

---

### C.1 Kanonische Domänenwissens-Entitäten & Bestandsabgleich (Doku vs. Code vs. Live-DB)

| Entitäts-Familie | Doku-Soll (`10_DOMAENENWISSEN` / `13_DOMAIN_KNOWLEDGE`) | Kanonischer Generator im Code | Persistierte Tabellen (SQLite / Kùzu L1 / Neo4j L3) | Live-Bestand (Read-Only) |
| :--- | :--- | :--- | :--- | :--- |
| **1. `DomainPattern`** | **100** Muster (`DOM-001`..`DOM-100`, 5 Kategorien à 20) + 1 Live-Pattern | `build_100_domain_patterns()` in [sync_unified_multi_graph.py:55-145](file:///C:/Users/User/Desktop/Shadow1/edge_memory/sync_unified_multi_graph.py#L55-L145) & [memory_graph.py:928-1055](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/memory_graph.py#L928-L1055) | SQLite `domain_patterns`, Kùzu L1 `DomainPatternNode`, Neo4j `DomainPatternNode` | **101** in SQLite (`asi_arch_memory.db`), **94** in lokalem `kuzu_db` |
| **2. `PropertySpecTemplate`** | **20** Templates (`TPL-01`..`TPL-20` / `PROP-CAP-01`..`PROP-INV-20`) | `build_20_propertyspec_templates()` in [sync_unified_multi_graph.py:148-192](file:///C:/Users/User/Desktop/Shadow1/edge_memory/sync_unified_multi_graph.py#L148-L192) & `canonical_20_property_Catalog()` in [property_spec.rs:1055-1265](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs#L1055-L1265) | SQLite `propertyspec_templates`, Kùzu L1 `PropertySpecTemplateNode`, Neo4j `PropertySpecTemplateNode` | **20** in SQLite, **20** in `kuzu_db`, **20** in `property_spec.rs` |
| **3. `CalibrationPair`** | **16** historische Exploit/Patch-Paare (\$260M+ TVL-Evidenz, Cetus/NAVI/Scallop/Suilend/Typus/Nemo/Bluefin/Bucket/Haedal/Aftermath/DeepBook/Turbos/Kriya) | `build_16_calibration_pairs()` in [sync_unified_multi_graph.py:195-237](file:///C:/Users/User/Desktop/Shadow1/edge_memory/sync_unified_multi_graph.py#L195-L237) | SQLite `calibration_pairs`, Kùzu L1 `CalibrationPairNode`, Neo4j `CalibrationPairNode` | **16** in SQLite (`patched_fp_count = 0`, `phase6_gate_passed = 1`), **16** in `kuzu_db` |
| **4. `MultiDefectCombo` & `MissionTriplet`** | **796** Triplets ($96+300+400$) bzw. **485** (+4) Multi-Defekt-Combos | `generate_canonical_triplets()` in [triplet_matrix_and_control.py:142-210](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/triplet_matrix_and_control.py#L142-L210) & `build_485_multi_defect_combinations()` in [sync_unified_multi_graph.py:240-360](file:///C:/Users/User/Desktop/Shadow1/edge_memory/sync_unified_multi_graph.py#L240-L360) | SQLite `multi_defect_combinations`, Kùzu L1 `MultiDefectComboNode` & `MissionTripletNode`, Neo4j `MultiDefectComboNode` | **489** Combos in SQLite & `kuzu_db`; **1.591** `MissionTripletNode`s in `kuzu_db` ($796 + 795$ Legacy-IDs) |
| **5. `ProtocolInvariant` & `AuditRule`** | **20** formale Protokoll-Invarianten (`INV-CETUS-01`..`INV-DEEPBOOK-02`) & **20** Audit-Regeln (`AR-01`..`AR-20`) | `build_20_protocol_invariants()` in [sync_unified_multi_graph.py:1158-1215](file:///C:/Users/User/Desktop/Shadow1/edge_memory/sync_unified_multi_graph.py#L1158-L1215) & `CANONICAL_20_AUDIT_RULES` in [generated_invariants.rs:14-185](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/generated_invariants.rs#L14-L185) | Neo4j `ProtocolInvariantNode` (`-[:GUARDS_PROTOCOL]->ProtocolNode`), Rust Static Slice | **20** in Rust (`generated_invariants.rs`) & Neo4j Sync |
| **6. `CrossProtocolCoupling`** | **6** gerichtete DeFi-Kopplungen (`CPC-01`..`CPC-06`) | `CANONICAL_6_CROSS_PROTOCOL_COUPLINGS` in [memory_graph.py:820-925](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/memory_graph.py#L820-L925) | SQLite `graph_edges`, Kùzu L1 `DualGraphEdge`, Neo4j `DUAL_GRAPH_EDGE` | **6** Kopplungen in `graph_edges` / `DualGraphEdge` |

---

### C.2 Geschlossener Writer $\to$ Store $\to$ Leser $\to$ Laufzeit-Wirkungs-Regelkreis

```mermaid
flowchart LR
    A["1. Domänenwissens-Kataloge\n101 DomainPatterns\n20 PropertySpecTemplates\n16 CalibrationPairs\n30 DefectClasses -> 796 Triplets"] -->|"sync_unified_multi_graph.py\nmemory_graph.py"| B["2. Polyglot Graph Stores\nSQLite asi_arch_memory.db\nKùzu L1 kuzu_db & L2 kuzu_l2_db\nNeo4j L3 Dual-Graph\nGraphnosis .gai & PUMA .metta"]
    B -->|"kuzu_cache.rs (W1-W10 Index)\ndual_graph.rs (Auto-Combos)\nSophia 6-Tupel Anti-Loop"| C["3. Hierarchischer UCB1-Scheduler\nLevel-1 StrategyFamilyBandit (gamma=0.95)\nLevel-2 Contextual Ucb1Bandit (gamma=0.98)\nPrior(a, ctx) +0.14..+0.20 + Cognee Penalty"]
    C -->|"property_spec.rs (M1-M8)\ninvariant_synthesizer.rs (Grounded QF_BV256)\nmovy_control_<target>.json"| D["4. Verifikations-Engines\nMovy v0.0.4 (WeightedScheduler + Hot-Potato +5000)\ncvc5 + Z3 Dual-Solver Racer\nsui-prover / Revela / Skry / Parallax"]
    D -->|"bandit_policy.rs (6 Outcome Classes)\nresult_schema.rs (2-Witness Bayes Gate B)\ncognee_ecl_feedback.py (-0.15..-0.40)"| B
```

#### Detaillierte Writer-/Leser-/Wirkungs-Matrix

| Domänenwissens-Artefakt | Autoritativer Writer (`Datei:Zeile`) | Persistenz-Ziel | Aktiver Leser (`Datei:Zeile`) | Konkrete mathematische / operative Wirkung |
| :--- | :--- | :--- | :--- | :--- |
| **W1–W10 Strukturelle Graph-Kanten** (`writes_shared`, `reads_feed`, `takes_cap`, `pinned_to`, ...) | `MoveAstParser` & `KuzuL2Engine` in [scripts/shadow_movy_l0_l9_engine.py:755-1285](file:///C:/Users/User/Desktop/Shadow1/scripts/shadow_movy_l0_l9_engine.py#L755-L1285) | `movy_engine/kuzu_l2_db` $\to$ `/dev/shm/shadow_ipc/kuzu_l2_w1_w10_index.json` | `KuzuL2Cache::query_w1_w10_hits` in [rust_controller/src/kuzu_cache.rs:77-215](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/kuzu_cache.rs#L77-L215) & `storage_router.rs:1175` | 1. Hebt den Bayes-Prior für Gate B von $p_0=0.01$ auf **$p_0=0.15$** an.<br>2. Mappt `W1..W10`-Hits auf das `DefectCategory`-Enum des Rust-Schedulers (`W3 -> ArithmeticOverflow`, `W4 -> OracleLag`, `W6 -> CapabilityLeak`, `W2 -> VersionSkew`). |
| **`DomainPatternNode` (`DOM-001`..`DOM-101`) & `DefectCategory`** | `sync_sqlite_and_cognee` in [edge_memory/sync_unified_multi_graph.py:919-1032](file:///C:/Users/User/Desktop/Shadow1/edge_memory/sync_unified_multi_graph.py#L919-L1032) | SQLite `domain_patterns`, Kùzu L1 `DomainPatternNode`, Neo4j `DomainPatternNode` | `Ucb1Bandit::contextual_prior_bonus` in [rust_controller/src/scheduler.rs:1337-1467](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs#L1337-L1467) & `invariant_synthesizer.rs:550` | Addiert den **kontextuellen Prior-Bonus $+0.14 \dots +0.20$** auf die passenden Tool-Arme in Level-2-UCB1 und wählt das passende quellenfundierte SMT-Theorem (`A1_Q64_64_SHLW_OVERFLOW`, `DOM014_PYTH_ORACLE_STALENESS_CONFIDENCE`, `M8_RAY_INDEX_DRIFT`, ...). |
| **`PropertySpecTemplate` (`TPL-01`..`TPL-20`) & `TypedPredicateAst` (`M1`–`M8`)** | `canonical_20_property_catalog` in [rust_controller/src/property_spec.rs:1055-1265](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs#L1055-L1265) | SQLite `propertyspec_templates`, Kùzu L1, Neo4j L3 | `PropertySpec::compile_to_smtlib2` / `compile_to_msl` / `compile_to_cvlm` in [property_spec.rs:845-1046](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs#L845-L1046) | Übersetzt das gewählte Property-Template deterministisch in **1:** `QF_BV256` SMT-LIB2 für `cvc5`+`Z3`, **2:** Move Specification Language (`spec fun`) für `sui-prover`, **3:** `cvlm_assert!` Makros für Certora, **4:** Custom JSON-Orakel für Movy. |
| **Cognee ECL False-Positive Feedback (`cognee_fp_penalties`)** | `CogneeECLFeedbackEngine.ingest_contradiction` in [edge_memory/cognee_ecl_feedback.py:119-240](file:///C:/Users/User/Desktop/Shadow1/edge_memory/cognee_ecl_feedback.py#L119-L240) & [storage_router.rs:2158-2237](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs#L2158-L2237) | `data/memory/cognee_feedback.json`, SQLite `cognee_fp_penalties`, Kùzu L1 `CogneeFeedbackNode` | `Ucb1Bandit::apply_cognee_penalty` ([scheduler.rs:942-960](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs#L942-L960)) & Movy `apply_cognition_control_json` ([executor.rs:325-331](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy/crates/movy-fuzz/src/executor.rs#L325-L331)) | 1. Senkt den UCB1-Score des betroffenen Arms um **$[-0.40, -0.15]$**.<br>2. Dämpft den Movy-Funktionsscore über $(1.0 + \text{cognee\_penalty})$.<br>3. Injiziert `harness_repair_rule` (z. B. `requires !is_emergency_paused(shared_state)`). |
| **Movy Control & Solver Witnesses (`movy_control_<target>.json`, `solver_witnesses.json`)** | Rust-Controller (`main.rs` / `vm_execution_bridge.rs`) & Dual-Solver Racer (`prover_smt.rs`) | `/dev/shm/shadow_ipc/movy_control_<target>.json` & `<out_dir>/solver_witnesses/*.json` | Movy Fuzz Loop (`sui_fuzz.rs:864-894`, `executor.rs:249-450`) alle 50 Zyklen | 1. Aktualisiert `meta.function_scores` & `specific_function_scores` live ohne Prozessneustart.<br>2. Schaltet `disabled_mutators` über `ControllableMutator` (`DISABLED_MUTATORS_MASK`) stumm.<br>3. Injiziert 256-Bit SMT-SAT-Witnesses als `magic_numbers` in Movys `ArgMutator`. |
| **Sophia III 6-Tupel-Episoden & Negative Cache** | `StorageRouter::record_sophia_episode` ([storage_router.rs:1370-1460](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs#L1370-L1460)) & `SophiaEpisodicMemory.store_episode` ([sophia_episodic_memory.py:185-235](file:///C:/Users/User/Desktop/Shadow1/edge_memory/sophia_episodic_memory.py#L185-L235)) | SQLite `sophia_episodes` & `sophia_episode_provenance` | `StorageRouter::query_sophia_negative_cache` & Neo4j Auto-Combos `NOT EXISTS` ([dual_graph.rs:371-376](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs#L371-L376)) | Überspringt bereits bei identischem 6-Tupel (`package_digest`, `checkpoint`, `property_id`, `type_binding`, `seed_corpus`, `tool_policy`) widerlegte Pfade in $O(1)$ vor teuren Prover-/LLM-Aufrufen. |

---

### C.3 Identifizierte Lücken & Brüche im Domänenwissens- und Mathe-Regelkreis

1. **Lücke 1 — `sophia_episode_provenance` ist in der Live-SQLite-DB leer (`0 Rows` vs. `5.418 Rows` in `sophia_episodes`):**
   Obwohl das V13-Schema die Provenance-Tabelle `sophia_episode_provenance(episode_id, package_digest, package_version, object_id, source_ref, tool_version, assertion_status, superseded_by, updated_at)` in `asi_arch_memory.db` angelegt hat, stammen alle 5.418 aktuell in `sophia_episodes` gespeicherten Episoden aus Läufen vor bzw. außerhalb von `StorageRouter::record_sophia_episode_with_provenance`, sodass `sophia_episode_provenance` aktuell **0 Zeilen** enthält.
2. **Lücke 2 — Inkonsistente Cognee-FP-Penalty-Skalierung zwischen Python (`memory_graph.py`) und Rust/Cognee (`cognee_ecl_feedback.py`, `storage_router.rs`):**
   Wie in Abschnitt B.2.3 belegt, schreibt `memory_graph.py:1615-1620` positive Strafen bis $+0.95$ in die Spalte `ucb1_penalty`, während `cognee_ecl_feedback.py` und `storage_router.rs` negative Strafen in $[-0.40, -0.15]$ in `cumulative_penalty` derselben Tabelle `cognee_fp_penalties` schreiben (und die Doku $[-0.45, -0.15]$ nennt).
3. **Lücke 3 — Unreachable Code in Movys PTB-Längen-Dämpfung (`sched.rs:83-89`):**
   In `MoveFuzzInputScore::compute` verhindert `if mcs >= 2 { weight /= 2.0 } else if mcs >= 4 { ... } else if mcs >= 8 { ... }`, dass lange PTB-Sequenzen ($m \ge 4$ bzw. $m \ge 8$) wie beabsichtigt durch $3.0$ bzw. $4.0$ gedämpft werden.
4. **Lücke 4 — Gate-B-Schwellen-Rundungsbruch (`0.9346` vs. `0.935`) und `independent_witness_count == 0` in der Offline-L0–L9-Engine:**
   Auf der Live-VM meldet `/dev/shm/shadow_ipc/movy_l0_l9_status.json` aktuell `w1_w10_hits_total: 1152`, `p1_p8_arithmetic_findings_total: 123` und `gate_b_verified_count: 27`, aber `gate_b_independent_witness_count: 0` (`gate_b_bayes_precision: null`), weil `shadow_movy_l0_l9_engine.py` für $W_1..W_{10}$ und $P_1..P_8$ denselben Regex-AST-Parser nutzt und noch keinen zweiten unabhängigen Laufzeit-/SMT-Zeugen (`cvc5`/`Z3` oder Movy Concolic Trace) in `compute_bayes_gate_b` einspeist. Selbst wenn `independent_witness=True` gesetzt wird, scheitert der Standard-Posterior `round(0.934615, 4) = 0.9346` in `shadow_movy_l0_l9_engine.py:1598` an der zu streng gerundeten Schwelle `>= 0.935` (während `result_schema.rs:507` in Rust `>= 0.9346` akzeptiert).
5. **Lücke 5 — Zwei verschiedene Diskontfaktoren ($\gamma = 0.95$ vs. $\gamma = 0.98$) in Rust sowie $\gamma = 1.0$ in Python:**
   Level-1 `StrategyFamilyBandit` (`scheduler.rs:287`) und der Cognee-Penalty-Decay (`scheduler.rs:905`) nutzen $\gamma = 0.95$, Level-2 `Ucb1Bandit::default()` (`scheduler.rs:538`) nutzt $\gamma = 0.98$, und beide Python-Banditen (`triplet_matrix_and_control.py`, `scheduler.py`) arbeiten komplett undiskontiert ($\gamma = 1.0$).
6. **Lücke 6 — Doppelte `MissionTripletNode`-Einträge in lokalem Kùzu L1 (`1.591` statt `796` Knoten):**
   In `data/memory/kuzu_db` befinden sich `1.591` `MissionTripletNode`-Einträge ($796 + 795$), weil bei einem früheren Re-Sync ohne `DETACH DELETE` sowohl ältere Triplet-IDs als auch neu generierte Triplet-IDs nebeneinander bestehen blieben (während `MultiDefectComboNode` mit `489` Zeilen exakt synchron zu SQLite `multi_defect_combinations` ist).
