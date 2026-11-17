# Master-Implementierungsplan: Konsolidierung auf der 8-vCPU / 64 GB RAM VM (`34.58.47.181`), Live-Monitoring-API für Antigravity IDE & Stufenweise Reaktivierung (30.10. $\to$ 31.10. $\to$ 01.11.)

> [!IMPORTANT]
> Dieser Plan definiert die exakte Ausführungsreihenfolge (Phase 0 $\to$ Phase 1 $\to$ Phase 2 $\to$ Phase 3).
> Jede Stufe wird erst über die neue **direkte Antigravity Live-Monitoring-API (`get_live_vm_and_belobog_telemetry`)** abgenommen, bevor die nächste Stufe zugeschaltet wird. Es werden **keine losen Einmal-Python-Skripte** mehr gestartet.

---

## 1. Was am 30.10. bei den Graphen und Speichern aktiv war (und komplett erhalten bleibt)

| Speicher / Graph-System | Datei / Ort im Code | Rolle am 30.10. / 31.10. | Status & Integration im Plan |
| :--- | :--- | :--- | :--- |
| **1. BigQuery (2 Speicher + Built-in AI)** | [`mcp_server.py`](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/mcp_server.py#L467-L569), [`gcp_cloud_bridge.py`](file:///C:/Users/User/Desktop/Shadow1_FULL_BACKUP_20261030_PRE_REVERT/src/sui_audit_workflow/gcp_cloud_bridge.py#L140-L295) | Datasets `shadow_asi_arch` & `sui_security_graph`, GQL Graphen `shadow_nonlinear_4map_graph`, `canonical_12node_context_graph`, `sui_asi_arch_graph` + `AI.GENERATE` & `VECTOR_SEARCH`. | **Stufe 1:** Direkter Sync aller neuen Zyklen & Episoden nach BigQuery + Ausführung der BigQuery-KI-Synthese. |
| **2. Graphnosis Dual-Graph (`.gai`)** | [`GraphnosisDualGraph` (`memory_graph.py`)](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/memory_graph.py#L1024-L1170) | Trennt Domain Graph (DG) und Hypothetical Graph (HG); verwaltet `.gai`-Engramme (`EXTRACTED -> INFERRED -> HYPOTHESIZED -> TESTED -> CONFIRMED \| CONTRADICTED \| STALE`) und `cascade_stale_on_upgrade()`. | **Stufe 1 & 3:** Jede Belobog/Prover-Hypothese durchläuft die `.gai`-Zustandsmaschine. |
| **3. Cognee Property Graph & ECL Feedback** | [`CogneePropertyGraph` & `CogneeFeedbackEngine` (`memory_graph.py`)](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/memory_graph.py#L288-L878) | Extract-Cognify-Load (`extract_move_module` $\to$ `cognify_module`) + UCB1-Strafen in `cognee_fp_penalties` (`DEMOTED_IN_BANDIT` ab 3 False Positives). | **Stufe 1 & 3:** Extrahiert Move-Structs/Abilities/Hot-Potatoes direkt in den Graphen und filtert FPs. |
| **4. PUMA Symbolic Rule Engine** | [`PumaSymbolicRuleEngine` (`memory_graph.py`)](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/memory_graph.py#L880-L1022) | Symbolische Prüfung der Move-Abilities (`key`, `store`, `copy`, `drop`), 1:1 Hot-Potato-Bijektion (`verify_hot_potato_bijection`) & `sanitize_multi_llm_context`. | **Stufe 1:** Prüft jedes DeFi-Modul vor dem Fuzzing deterministisch auf Hot-Potato-Sinks. |
| **5. Neo4j 5.26+ Master (`:7687`)** | [`Neo4jMirrorBridge` (`memory_graph.py`)](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/memory_graph.py#L1172-L1419) | `bolt://192.168.178.41:7687` (1.876 Knoten, 456 Kanten, 19 Labels, 23 Kanten-Typen) + RFC-8785 JCS SHA-256 Key + 8-Regeln Anti-FP Cypher-Gate. | **Stufe 1 & 3:** Live-Spiegelung aller Knoten und bestätigten Findings über Bolt `:7687`. |
| **6. Kùzu Embedded Graph (`<5 ms`)** | [`query_kuzu.py`](file:///C:/Users/User/Desktop/Shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/ubuntu_pc_and_jetson/jetson/query_kuzu.py) & `data/memory/kuzu_db` | Sub-5ms lokale Cypher-Traversierung über `MissionTripletNode` (796 Triplets) und `DefectClassNode` sowie Belobogs internen Typ-/Hot-Potato-Graphen. | **Stufe 1 & 2:** Lokaler High-Speed-Graph für Belobog-Typ-Kanten und Triplet-Scoring. |
| **7. Sophia III Episodic Memory** | [`SophiaEpisodicMemory` (`memory_graph.py`)](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/memory_graph.py#L28-L285) | SQLite `data/memory/asi_arch_memory.db` (aktuell 16 Episoden, 561 Knoten, 98 Kanten) $\leftrightarrow$ BigQuery `sophia_episodes` (aktuell 7 Episoden). | **Stufe 1:** Sofortige Synchronisation aller 16 lokalen Episoden nach BigQuery. |

---

## 2. Phase 0: Direkte Live-Monitoring-API für PC & Antigravity IDE

1. **Auf der 64-GB-VM (`34.58.47.181`): `/opt/shadow/telemetry_agent.py` (`shadow-telemetry-agent.service` auf Port `:9090`):**
   - Liest im 1-Sekunden-Takt `/proc/loadavg`, `/proc/meminfo`, `/proc/<pid>/status` (`VmRSS`, `VmSize`, `Threads`) für jede Belobog-Instanz, `sui-fork`, `z3`, `cvc5` und `sui-prover`.
   - Berechnet die echte Sekunden-Leistung (`cycles_per_sec`, `seeds_per_sec`, `new_paths_per_min`) aus allen `eval.json`-Dateien.
   - Überwacht Belobogs internen Speicher (`mdbx.dat`-Größe, Anzahl der Queue-Dateien im Concolic-Tree, `sui_rpc_cache.json` BCS-Objekt-Zähler und exportierten Typ-Graphen).
2. **Hier auf dem PC direkt in der Antigravity IDE ([`src/sui_audit_workflow/mcp_server.py`](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/mcp_server.py) + `crates/shadow-cli/src/monitor.rs`):**
   - Neues MCP-Tool **`get_live_vm_and_belobog_telemetry`** im verbundenen MCP-Server `sui-shadow-audit-local`.
   - Neues Rust-CLI-Kommando **`shadow-cli monitor --live`** im Rust-Controller.

---

## 3. Phase 1 (Stufe 1): Goldene Basis vom 30.10. auf der 64-GB-VM (`34.58.47.181`, OHNE Movy)

1. **`sui_rpc_shim.py` (`:9002`) Fix:** `0x1`, `0x2` (inkl. `0x2::object`) und `0x3` sowie die Original-DeFi-Package-IDs (`0xd899cf7d...` für NAVI `0xee004123...`) als echte BCS `PackageObject`-Einträge in `objects_bcs` cachen.
2. **Belobog 4x Cluster ohne `0x1/0x2/0x3` Target-Pollution:**
   - `onchain_defi_ptb` nur mit den DeFi-Target-Adressen starten (wie in `test_onchain_fixed`).
   - 4 strikt getrennte `libmdbx` `--cache-db` Pfade und Queue-Schwelle `>= 50.000` (wie in `heavy_multitarget` mit 91.618 Pfaden).
3. **Lokales Z3 & Sui Prover direkt auf der 64-GB-VM** + **Sync aller 5 Graph-/Speicher-Schichten (BigQuery, Graphnosis `.gai`, Cognee, PUMA, Neo4j, Kùzu, Sophia III)**.

---

## 4. Phase 2 (Stufe 2: 31.10. Features) & Phase 3 (Stufe 3: 01.11. Features + Reserve-Spot-VM)

- **Stufe 2:** Zuschalten der 3 gepatchten Belobog-Hebel (`executor.rs`, `solver.rs` 16 GB Z3-Arena, `ptb.rs` Flash-Loans) + lokaler Closed-Loop (`Belobog <-> Z3/cvc5`) auf derselben NVMe + Export des Belobog-Typ-Graphen nach Kùzu/Neo4j.
- **Stufe 3:** Rust-Controller Anti-Mock/8-Regeln-Anti-FP-Gate (`balance::join`-Sperre), Revela AST-Upgrade-Diffing (`cascade_stale_on_upgrade`), BigQuery Built-in AI (`AI.GENERATE`) und Spot-VM (`35.242.243.240`) als reine Reserve.

