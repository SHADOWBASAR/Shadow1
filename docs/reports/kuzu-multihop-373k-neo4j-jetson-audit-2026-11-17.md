# Kùzu Multi-Hop, 373.740-Suchraum, Neo4j PC/VM, Jetson & 5 Knowledge Stores Audit (2026-11-17)

**Agent:** `Hydrogen-Knowledge-Kuzu-Neo4jPC-Jetson-And-Workflow`  
**Coordinator:** ARGON (`fde26d1e-10ed-4d0b-9954-264020de7a88`)  
**Doktrin:** Zero-Belobog (`movy` v0.0.4 Sovereign Core + 8 orthogonale Frameworks, 14 kanonische Protokolle + 4 Oracles `Pyth`, `Supra`, `Switchboard`, `x_oracle`)  
**Kanonische JSON-Daten:** [kuzu-multihop-373k-neo4j-jetson-audit-2026-11-17.json](file:///C:/Users/User/Desktop/Shadow1/docs/reports/kuzu-multihop-373k-neo4j-jetson-audit-2026-11-17.json)

---

## 1. 5 Knowledge Stores (`data/knowledge_stores/`) & Jetson (`192.168.178.36:22`)
- **Jetson SSH / Paramiko-Befund:**
  - `192.168.178.36:22` ist per TCP erreichbar (`True`), jedoch schlägt lokales OpenSSH (`ssh -o BatchMode=yes or@192.168.178.36`) fehl mit `Permission denied (publickey,password)` (fehlende Pubkey-Hinterlegung für `~/.ssh/id_rsa` / `~/.ssh/google_compute_engine`; USB-Fallback `10.42.0.61` Timed-Out).
  - Read-Only-Prüfung per Paramiko (`scripts/verify_real_data_flow_and_performance.py`-Konfiguration): kein aktiver Controller-Prozess; `/home/or/shadow1/data/knowledge_stores/` hält 27 Dateien über alle 5 Stores. Die 15 Dateien in `verifikationswissen` sowie 6 Core-Dateien sind SHA-256-identisch zum lokalen Workspace; lokales `data/knowledge/advanced_domain_catalog.json` (`586.899 B`, Stand 15.11., 94 Patterns) ist neuer als Jetsons Kopie (`427.431 B`, 29.10.).
- **Lokale Materialisierung & Cloud-VM Sync (`/mnt/disks/shadow-data/Shadow1/data/knowledge_stores/`):**
  - Alle 5 Stores umfassen lokal und auf `shadow-control` insgesamt **31 Dateien** (**7.669.436 Bytes**):
    - `codewissen` (4 Dateien, `5.504.840 B`): `canonical_function_nodes_bulk.jsonl`, `canonical_module_nodes_bulk.jsonl`, `type_dependency_graph_v4.json` (Zero-Belobog-sanitisiert), `STORE_MANIFEST.json`
    - `dokuwissen` (4 Dateien, `606.602 B`): `advanced_domain_catalog.json`, `multimodal_10pdf_synthesis.json`, `real_world_framework_capabilities.json`, `STORE_MANIFEST.json`
    - `graphwissen` (3 Dateien, `3.064 B`): `bigquery_property_graph.sql`, `dual_graph_and_373k_manifest.json` (aktualisiert auf echte 373k-Filterzahlen), `STORE_MANIFEST.json`
    - `laufzeitwissen` (5 Dateien, `1.532.816 B`): `kb3_laufzeitwissen_live.jsonl`, `live_sui_mainnet_normalized_modules.jsonl`, `sui_mainnet_live_registry.json`, `parallax_open_zerodays_replay_evidence.json`, `STORE_MANIFEST.json`
    - `verifikationswissen` (15 Dateien, `22.114 B`): unverändert erhalten (12 Invarianten-JSONs + `README.md`, `SOURCES.md`, `STORE_MANIFEST.json`)

---

## 2. Ubuntu PC Neo4j (`bolt://192.168.178.41:7687`) vs. Cloud-VM Neo4j (`bolt://127.0.0.1:7687`)

| Kennzahl | Ubuntu PC Neo4j (`192.168.178.41:7687`) | Cloud-VM Neo4j (`127.0.0.1:7687`) |
| --- | --- | --- |
| Status | `ONLINE_SYNCED` (non-destruktiver `MERGE`-Abgleich durchgeführt) | `READ_ONLY` gemessen (Live-Betrieb) |
| Knoten gesamt | **3.472** | **10.899** |
| Relationen gesamt | **659** | **17.671** |
| `MissionTripletNode` | 1.596 (`mission_id_nulls = 0`) | 2.387 (1.591 mit `mission_id`, 796 Rust-Bandit mit `triplet_id`) |
| `ExecutionTargetNode` | — | 793 (Schlüssel `target_id`/`id`/`target_key`/`function`/`module`) |
| `DualGraphNode` | 204 (`dual_graph_node_id_nulls = 0`) | 635 (`dual_graph_node_id_nulls = 0`) |
| `DomainPatternNode` | 96 | 94 |
| `MultiDefectComboNode` | 489 | 489 |
| `ProtocolNode` | 32 (`protocol_name_nulls = 0`) | 12 (`protocol_name_nulls = 0`, zusätzlich `81 TargetProtocol`) |
| `OracleFeedNode` / `ProtocolInvariantNode` | 4 / 12 (`GUARDS_PROTOCOL` verknüpft) | 0 / 0 (`GUARDS_PROTOCOL` fehlt auf VM Neo4j) |

---

## 3. Kùzu L2 Multi-Hop (`W1..W10`) & `373.740` Nicht-Test-Suchraum

### Reale W1..W10 Multi-Hop-Benchmarks (keine erfundenen Konstanten)
- **Cloud-VM Kùzu `kuzu_db` (`224.907.264 B`, `read_only=True`) Sub-5ms Basiskatalog:** Alle 5 Basiskriterien grün (`overall_passed: true`): Rank #1 Mission `0.592 ms`, Defect Classes `0.600 ms`, Causal 2-Hop `2.113 ms`, Protocol `0.705 ms`, DualGraph Count `0.546 ms`.
- **`kuzu_l2_db` (`/mnt/disks/shadow-data/movy_engine/kuzu_l2_db`):** Aktives File-Lock (`IO exception: Could not set lock`) durch laufenden `shadow_movy_l0_l9_engine.py`.
- **Cloud-VM Kùzu vs. Cloud-VM Neo4j (`bolt://127.0.0.1:7687`, `iterations=5`):**
  - Gesamtsumme `W1..W10`: Kùzu **54,82 ms** vs. Neo4j **62,69 ms** (**`1,14x`** gesamt; Einzel-Speedups `W1` **12,43x** [`1,05 ms` vs `13,01 ms`], `W2` **3,57x**, `W3` **1,54x**, `W4` **1,29x**, `W5` **1,39x**; auf `W7`/`W10` lieferte `kuzu_db` 0 Zeilen wegen fehlender `WRAPS_OBJECT`-Verknüpfung zu den 4 `SharedObjectNode`-Ankern, während `W10` auf VM Neo4j `5,45 ms` vs Kùzu `14,05 ms` brauchte).
- **Lokal Windows Kùzu (`data/memory/kuzu_db`) vs. LAN Ubuntu PC Neo4j (`192.168.178.41:7687`, `iterations=5`):**
  - Gesamtsumme `W1..W10`: Kùzu **184,56 ms** vs. PC Neo4j **174,88 ms** (**`0,95x`** gesamt; `W1` **3,87x** [`4,04 ms` vs `15,66 ms`], `W4` **2,61x**, `W5` **1,81x**, `W2` **1,77x**; `W10` 4-Hop `45,57 ms` vs `14,97 ms`).

### `373.740` Nicht-Test Production-DeFi/Oracle-Prioritätsindex (`build_production_defi_priority_index`)
- Quelle: `data/corpus/function_defect_eval_space_373740.jsonl.gz` + `canonical_function_nodes_bulk.jsonl`
- **Gesamt gescannt:** `373.740` Zeilen (`12.436` Bulk-Funktionen)
- **Gefilterte Test-/Mock-/Fixture-Zeilen:** `141.030` (`4.679` Test-/Mock-/Fixture-Funktionen)
- **Produktions-Evaluationsvektoren:** `232.710` über **`7.757`** eindeutige Produktionsfunktionen (`30.270` Oracle-verknüpft)
- **Top-Prioritätsziele:** `pyth_lazer::actions::init_lazer`, `pyth::pyth::init_pyth`, `supra_rule::supra_registry::register_supra_pair_id`, `switchboard_on_demand_rule::switchboard_registry::register_switchboard_aggregator` (ohne Test-/Mock-/Fixture-Leaks).

---

## 4. `src/sui_audit_workflow` Integration & VM `.venv` / MCP-Fix
- **`real_framework_runner.py`, `adk_canonical_pipeline.py`, `mcp_server.py`:**
  - Alle 14 Protokolle + 4 Oracles (`Pyth`, `Supra`, `Switchboard`, `x_oracle`), `KuzuCpgEngine` (`W1..W10`), `build_production_defi_priority_index` (`373.740`), die 5 Knowledge Stores und Movy v0.0.4 (`movy_sui_fuzz`, `movy_concolic`) verdrahtet; Legacy-Belobog-Ausführungsnamen in `adk_canonical_pipeline.py` bereinigt.
  - In `mcp_server.py` (`query_bigquery_nonlinear_graph_and_ai`) wurde der BigQuery-Client auf `resolve_gcp_access_token()` + `Credentials(token=...)` (mit ADC-Fallback) umgestellt; alle 16 `@mcp.tool()`-Namen blieben unverändert.
  - SHA-256-Parität aller 6 geänderten Python-Module lokal ↔ `shadow-control` verifiziert.
- **VM `.venv` Fix & Stdio MCP Smoke Test (`/usr/local/bin/sui-shadow-audit-mcp`):**
  - `.venv/bin/pip install --upgrade --ignore-installed typing_extensions` installiert **`typing_extensions 4.16.0`** (`hasattr(typing_extensions, 'sentinel') == True`, `anyio 4.16.0`, `mcp 1.28.1`).
  - Echter `mcp.client.stdio.stdio_client`-Smoke gegen `/usr/local/bin/sui-shadow-audit-mcp`: `initialize` OK (`sui-shadow-audit-local`, `1.28.1`), `tools/list` = **16 Tools**, `check_schemas` (`isError=False`, `all_valid=True`), `sophia_memory_status` (`isError=False`, `total_episodes=7331`, `graph_nodes=35496`, `graph_edges=35415`), `query_defensive_knowledge` (`isError=False`, `match_count=1`, `KNOW-SUI-ORACLE-INTEGRITY-001`).

---

## 5. Verifikation nach den letzten Code-Änderungen
- **Lokal Graph-/Workflow-Suite:** `30 passed, 1 skipped` in `61.41s` (`tests/test_v11_dataflow_domain_openclaw.py` [13/13], `tests/test_mcp_cognee_feedback.py`, `tests/test_phase4_real_graph_ingestion.py`, `tests/test_neo4j_cognee_puma_graphnosis.py` [`test_neo4j_live_bolt_bridge` skipped], `tests/test_memory_preservation.py`).
- **Lokal `tests/test_audit_schemas.py -k "not steer_cloud_code_assist"`:** `33 passed, 1 deselected` in `16.34s` (inkl. `test_local_mcp_tools_over_in_memory_transport`, `test_mcp_query_bigquery_nonlinear_graph_and_ai`, `test_mcp_run_heavy_verification_pipeline`).
- **Lokal `test_mcp_steer_cloud_code_assist_and_router` (Einzelprobe):** `TimeoutExpired` nach `25s`.
- **Lokal `scripts/indexing/build_system_index.py --strict-python`:** Exit `0` (`6.317` Dateien, `1.674` Source-Dateien, `2.749` Symbole, `0` Python-Parse-Fehler).
- **Cloud-VM `tests/test_v11_dataflow_domain_openclaw.py` (mit den 3 neuen Tests):** `13 passed` in `20.67s`.
- **Cloud-VM 19-Test-Lauf vor Sync von `test_v11_dataflow_domain_openclaw.py`:** `19 passed` in `55.63s`.
