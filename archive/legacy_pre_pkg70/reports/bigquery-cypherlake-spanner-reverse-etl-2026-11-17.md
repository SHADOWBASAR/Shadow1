# Project SHADOW — BigQuery CypherLake, Cloud Spanner (`ShadowUnifiedGraph`) & Reverse-ETL / Prometheus Diagnose (2026-11-17)

**Rolle:** `Hydrogen-BigQuery-CypherLake-Spanner-ReverseETL`  
**Lead Coordinator:** `ARGON` (`fde26d1e-10ed-4d0b-9954-264020de7a88`)  
**Projekt / Region / VM:** `shadow-511912` (`303598591671`), `europe-west3`, `shadow-control` (`europe-west3-a`)  
**Basis-Konfiguration:** [config/gcp-targets.json](file:///C:/Users/User/Desktop/Shadow1/config/gcp-targets.json)

---

## Executive Summary

1. **Live BigQuery (`shadow-511912`, `europe-west3`):**
   - `shadow_asi_arch` enthält aktuell **109 Objekte** (**100 Tabellen**, **9 Views**, Summe Tabellenzeilen: **907.423**), **6 TVFs** (`tvf_derive_cross_protocol_4d_missions` etc.) und **3 BigQuery Property Graphs** (`shadow_nonlinear_4map_graph`, `canonical_12node_context_graph`, `shadow_dual_graph`).
   - `verified_invariants` enthält **67.856 Zeilen** (Stand `2026-11-16 23:51:49.429 UTC`, `+15.691` live gestreamte Zeilen über dem Snapshot vom 14.11.2026 mit `52.165` Zeilen). Die Rust-Controller-Writebacks laufen im `--mode master` bis `JOB-EXEC-480-1794872962064` (`2026-11-16T23:49:23Z`) nachweislich durch. Allerdings fehlen `verified_at`-Timestamps bei allen `15.691` neu gestreamten Zeilen (`NULL`), es gibt massive Alt-Duplikate (`JOB-CASCADE-003/004` je `3.390x`, `JOB-MOVY-LIVE-.0.json` Lockfiles, `5.614` Alt-`Belobog`-Zeilen), und `ucb1_bandit_arm_bi_telemetry` steht noch bei **0 Zeilen** (obwohl `ucb1_bi_telemetry.jsonl` auf der VM `5,89 MB` umfasst).
   - `sui_security_graph` umfasst **2 Tabellen** (`graph_nodes`: **4.712**, `graph_edges`: **4.992**, Summe **9.704**), **0 Routinen** und **0 Property Graphs** (`sui_asi_arch_graph` aus `data/memory/bigquery_property_graph.sql` zeigt noch auf `shadow-9cd16` und wurde nie in `shadow-511912.sui_security_graph` angelegt).
   - **Workstation-ADC-Bug:** Auf dem Windows-Host zeigt `google.auth.default()` auf `fatmabasar001@gmail.com` (`quota_project=shadow-9cd16-513712`), während die aktive `gcloud`-CLI auf `silaeren2018@protonmail.com` (`roles/owner`) steht. Dadurch liefert `bigquery.Client(project="shadow-511912")` lokal `[]` bzw. `403 bigquery.jobs.create` (auch in `mcp_server.py:436` und `scripts/analyze_bigquery_funnel.py:4`).
2. **Live Cloud Spanner (`shadow-511912`):**
   - Die Instanz `shadow-spanner-free` (`regional-europe-west3`, `ENTERPRISE`, `FREE_INSTANCE`, `100` PU, Ablauf `2027-01-20T21:37:07Z`) ist **aktiv und `READY`** mit 3 Datenbanken: `shadow_graph_from_513712` (`4.235` Zeilen), `shadow_state_db` (`sui_live_object_locks`: `2` Zeilen) und `cymbal_from_513712`.
   - **`ShadowUnifiedGraph` live per SQL & ISO GQL verifiziert:** `GraphNode = 1.670`, `GraphEdge = 1.999` (`VerifiedFinding = 542`, `FrameworkExecution = 5`, `ShadowDocumentationIndex = 19`). `ShadowDocsKnowledgeGraph` ist schema-bereit, aber unbefüllt (`DocParagraph = 0`, `SystemEntity = 0`, `DocEntityEdge = 0`).
   - **VM-IAM & Rust-Config-Drift:** `shadow-worker@shadow-511912.iam.gserviceaccount.com` besitzt `roles/spanner.databaseUser` (direkte `sessions`-Creation klappt), aber nicht `roles/spanner.viewer` (`spanner.instances.list` gibt `403 IAM_PERMISSION_DENIED`). `rust_controller/src/monitor.rs:41-42` referenziert noch alte Namen (`shadow1` / `shadow_unified_graph`).
3. **VM Prometheus Exporter (`:9101`) & Rust Reverse-ETL:**
   - `/mnt/disks/shadow-data/bin/shadow_prometheus_exporter.py` ist per `diff -u` byte-identisch mit [scripts/monitoring/shadow_prometheus_exporter.py](file:///C:/Users/User/Desktop/Shadow1/scripts/monitoring/shadow_prometheus_exporter.py).
   - `shadow_bigquery_vectors_synced` und `shadow_spanner_docs_indexed` stehen auf `0`, weil Zeilen `649-650` sie hart auf `0` setzen (D1-Hardening gegen Fake-Zahlen), `/usr/bin/python3` auf der VM kein `google`-Paket besitzt (`ModuleNotFoundError`) und der VM-SA `spanner.instances.list` fehlt — obwohl die VM via GCE-Metadata-Token (`cloud-platform` Scope) beide REST-APIs direkt abfragen könnte.
   - `shadow-rust-controller.service` läuft ohne `DRY_RUN` (`--mode master`, `dry_run=false`), aber `/mnt/disks/shadow-data/Shadow1/data/memory/sync_delta_log.jsonl` ist durch frühere `--mode edge`/Failover-Läufe und Testleaks (`FIND-RUST-ROUTER-TEST-01` am `Nov 17 01:57`) auf **44.908 Zeilen (`73,7 MB`)** angewachsen, und `storage_router.rs:1156` (`replay_delta_log_to_bigquery`) wird in `main.rs` nie aufgerufen.

---

## 1. Live BigQuery (`shadow-511912`, `europe-west3`)

### MCP vs. SDK/CLI Auth-Diagnose
- `datacloud_bigquery_remote` (`list_dataset_ids`): `Access Denied: Project shadow-511912: User does not have mcp.tools.call permission in project shadow-511912.`
- Workstation-ADC (`google.auth.default()`): `fatmabasar001@gmail.com` (ohne IAM-Rolle in `shadow-511912`).
- `gcloud` CLI (`silaeren2018@protonmail.com`, `roles/owner` + `roles/bigquery.admin`): voller Lese-/Query-Zugriff auf alle 7 Datasets in `europe-west3`.

### Datasets & Live-Zählungen
| Dataset | Location | Tabellen/Views | Routinen | Property Graphs | Bemerkung |
|---|---|---:|---:|---:|---|
| `shadow_asi_arch` | `europe-west3` | 109 (100 T / 9 V) | 6 TVFs | 3 | **907.423** Tabellenzeilen |
| `shadow_asi_arch_from_513712_20261113` | `europe-west3` | 103 | 6 TVFs | — | `verified_invariants`: 52.165 |
| `shadow_asi_arch_from_513712_20261114` | `europe-west3` | 103 | 6 TVFs | — | `verified_invariants`: 52.165 |
| `shadow_asi_arch_9cd16_from_fatma_20261114` | `europe-west3` | 81 | 0 | — | Kein `verified_invariants` (404) |
| `sui_security_graph` | `europe-west3` | 2 (`graph_nodes`, `graph_edges`) | 0 | **0** | `4.712 + 4.992 = 9.704` Zeilen |
| `sui_security_graph_from_513712_20261113` | `europe-west3` | 2 | 0 | — | `4.712 + 4.992` |
| `sui_security_graph_from_513712_20261114` | `europe-west3` | 2 | 0 | — | `4.712 + 4.992` |

### Verifizierte Einzel-Tabellen (`SELECT COUNT(*)`)
- `shadow_asi_arch.function_defect_eval_space`: **373.740**
- `shadow_asi_arch.combinatorics_4060_full`: **4.060**
- `shadow_asi_arch.defect_triples_pareto_796`: **796**
- `shadow_asi_arch.triplet_4d_missions`: **796**
- `shadow_asi_arch.verified_invariants`: **67.856** (`with_verified_at=52.165`, `max_verified_at=2026-11-09 12:54:21.980703+00:00`, letzte Tabellenänderung `2026-11-16 23:51:49.429000+00:00`)
- `shadow_asi_arch.mathematical_markov_chain`: **9**
- `shadow_asi_arch.dual_graph_nodes`: **4.749** | `shadow_asi_arch.dual_graph_edges`: **5.009**
- `shadow_asi_arch.autonomous_bqai_discovery_findings`: **405.312**
- `shadow_asi_arch.sophia_iii_episodes`: **7**
- `shadow_asi_arch.ucb1_bandit_arm_bi_telemetry`: **0**
- `sui_security_graph.graph_nodes`: **4.712** | `sui_security_graph.graph_edges`: **4.992**

### Live-Queries (Read-Only verifiziert)
- `tvf_derive_cross_protocol_4d_missions(0.85, 5)`: lieferte 5 priorisierte 4D-Missionen (`MISSION-4D-MD-MEGA-01` .. `MISSION-4D-MD-MEGA-05`).
- `GRAPH_TABLE(shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph MATCH (p:ProgramNode)-[m:StateMutation]->(s:StateNode)-[c:OraclePoolCoupling]->(e:EconomicNode) ...)`: lieferte 5 Pfade (`Volo_LST`, `Bucket`, `NAVI_Prime`, `Aftermath`).
- Standalone BigQuery ISO GQL (`GRAPH \`shadow-511912.shadow_asi_arch.shadow_nonlinear_4map_graph\` MATCH p = (d:DomainSpecNode)-[:PaperVsCodeDivergence]->... LIMIT 2`): lieferte 2 vollständige 4-Hop-Ketten (`DOM-DEEPBOOK-MATCHING-010`).
- `GRAPH_TABLE(shadow-511912.shadow_asi_arch.canonical_12node_context_graph MATCH (p:ProtocolNode)-[pm:ProtocolModule]->(m:ModuleNode) ...)`: lieferte 5 `DEPLOYS_MODULE`-Kanten.

---

## 2. Live Cloud Spanner (`shadow-511912`)

- **MCP (`datacloud_spanner_remote`):** `Forbidden` (`calling "tools/call": sending "tools/call": Forbidden`).
- **GCloud CLI / REST (`shadow-spanner-free`, `regional-europe-west3`, `FREE_INSTANCE`, `READY`):**
  - `shadow_graph_from_513712` (`4.235` Zeilen):
    - Property Graph `ShadowUnifiedGraph`: `GraphNode` = **1.670**, `GraphEdge` = **1.999** (SQL & GQL `GRAPH ShadowUnifiedGraph MATCH ...` identisch verifiziert).
    - Property Graph `ShadowDocsKnowledgeGraph`: `DocParagraph` = **0**, `SystemEntity` = **0**, `DocEntityEdge` = **0**.
    - Weitere Tabellen: `VerifiedFinding` = **542**, `FrameworkExecution` = **5**, `ShadowDocumentationIndex` = **19**, `DocFile` = **0**, `DocSeqEdge` = **0**, `sui_live_object_locks` = **0**.
  - `shadow_state_db`: `sui_live_object_locks` = **2** Zeilen.
  - `cymbal_from_513712`: Retail-Referenzgraph `ECommerceGraph`.

---

## 3. VM Prometheus Exporter & Reverse-ETL Diagnose (`shadow-control`)

- **Systemd & Auth auf VM:**
  - `shadow-prometheus-exporter.service` -> `/usr/bin/python3 /mnt/disks/shadow-data/bin/shadow_prometheus_exporter.py` (Port `:9101`, `diff -u` gegen Repo leer).
  - `shadow-rust-controller.service` -> `/usr/local/bin/shadow-rust-controller daemon --mode master --poll-interval-secs 15 --iterations 0 --package /mnt/disks/shadow-data/move_targets/cetus_clmm --project shadow-511912` (`dry_run=false`).
  - GCE Metadata-Token Scope: `https://www.googleapis.com/auth/cloud-platform`; aktiver VM-Account: `shadow-worker@shadow-511912.iam.gserviceaccount.com` (`roles/bigquery.dataEditor`, `roles/bigquery.jobUser`, `roles/spanner.databaseUser`, `roles/storage.objectUser`). `/tmp/.shadow_bq_token` existiert nicht; kein ADC unter `~`.
- **Root Causes & Patch-Vorschläge für Coordinator ARGON (außerhalb meines Write-Claims, unverändert belassen):**
  1. **`rust_controller/src/main.rs` & `storage_router.rs:1156`:** `sync_delta_log.jsonl` hat `44.908` Zeilen (`73,7 MB`), enthält Alt-Duplikate (`JOB-MOVY-LIVE-*`, `JOB-TRUE-*`, `JOB-CASCADE-*`), `.0.json`-Lockfiles und 4 Testzeilen (`FIND-RUST-ROUTER-TEST-01` vom `Nov 17 01:57`). `replay_delta_log_to_bigquery()` wird in `main.rs` nie aufgerufen; vor einer Aktivierung zwingend nach `job_id` deduplizieren, Lockfiles/Test-IDs (`FIND-RUST-ROUTER-TEST-*`) und `Belobog`-Zeilen herausfiltern und Testpfade isolieren (`TempDir`).
  2. **`rust_controller/src/cloud_sync.rs:91-164` & `storage_router.rs:724-744`:** `verified_at` (RFC3339 UTC) bei BigQuery-Inserts mitgeben; `fetch_gcp_access_token()` sollte GCE-Metadata-Token vor `gcloud`-Subprocess prüfen bzw. mit TTL cachen; `cloud_sync.rs:52` sollte `buckets.artifacts` (`shadow-511912-import-513712-asi-arch-artifacts`) aus `config/gcp-targets.json` lesen; `ucb1_bi_telemetry.jsonl` (`5,89 MB`) periodisch nach `ucb1_bandit_arm_bi_telemetry` streamen.
  3. **`rust_controller/src/monitor.rs:41-42`:** Defaults von `shadow1` / `shadow_unified_graph` auf `shadow-spanner-free` / `shadow_graph_from_513712` aktualisieren.
  4. **`src/sui_audit_workflow/mcp_server.py:436` & `scripts/analyze_bigquery_funnel.py:4`:** BigQuery-Client-Initialisierung auf `gcp_cloud_bridge.resolve_gcp_access_token()` umstellen, damit Workstation-ADC (`fatmabasar001@gmail.com`) keinen `403` mehr auslöst.
  5. **`scripts/monitoring/shadow_prometheus_exporter.py:648-653` (Patch-Vorschlag):** Statt harter `0` via Stdlib `urllib.request` + GCE-Metadata-Token (ohne `google`-Paket, 120s `cached_call`-TTL, 2s Timeout) direkt BigQuery `verified_invariants` COUNT(`*`) und Spanner `ShadowUnifiedGraph` `GraphNode` COUNT(`*`) via Sessions-REST abfragen sowie `sync_delta_log.jsonl` Zeilen als Backlog-Gauge exponieren.

---

## 4. Behobene Bugs im Write-Claim & Verifikation

1. [src/sui_audit_workflow/gcp_cloud_bridge.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/gcp_cloud_bridge.py):
   - Cross-platform `_resolve_curl_binary()` und `_resolve_gcloud_binary()` (behebt Linux-VM-Fehler mit `"curl.exe"` und `shell=True`).
   - `load_gcp_targets_config()`, `resolve_gcp_access_token()` (Env -> `/tmp/.shadow_bq_token` -> `gcloud` -> GCE Metadata), `query_bigquery_cypherlake()` und `query_spanner_unified_graph()` (inkl. Session-Cleanup).
   - Saubere Fehler-/Fallback-Behandlung für `vertex_gemini_*` und `vertex_ai_search` ohne `GEMINI_API_KEY`.
2. [scripts/sync_bigquery_to_neo4j_and_local_stores.py](file:///C:/Users/User/Desktop/Shadow1/scripts/sync_bigquery_to_neo4j_and_local_stores.py):
   - `PROJECT_ID` von `shadow-9cd16` auf `config/gcp-targets.json` (`shadow-511912`, `shadow_asi_arch`, `europe-west3`) korrigiert; `resolve_gcp_access_token()` angebunden; Neo4j-Auth (`NEO4J_USER`/`NEO4J_PASSWORD`) ergänzt; Zero-Belobog-Verstöße (`Belobog_ISSTA26_Concolic`, `COGNEE-FB-002-BELOBOG-RECEIPT-MOCK`) auf `Movy_v0.0.4_Concolic` / `COGNEE-FB-002-MOVY-FLASH-RECEIPT` umgestellt; `--dry-run` & `--bq-probe-only` ergänzt.
3. [scripts/write_cascade_findings_to_neo4j_and_bq.py](file:///C:/Users/User/Desktop/Shadow1/scripts/write_cascade_findings_to_neo4j_and_bq.py):
   - `config/gcp-targets.json` + `resolve_gcp_access_token()`, `job_id`-Deduplizierungs-Precheck vor `insert_rows_json`, `verified_at` UTC-Timestamp, Env-konfigurierbare Neo4j-Credentials und `--dry-run` / `--bq-only` / `--neo4j-only` / `--force-insert`.

### Ausgeführte Prüfungen
- `py_compile` auf alle 3 geänderten Python-Dateien: **PASSED**
- `scripts/sync_bigquery_to_neo4j_and_local_stores.py --bq-probe-only`: **PASSED** (12/12 BigQuery-Quelltabellen auf `shadow-511912.shadow_asi_arch` in `15,4s` gelesen, `796` Missionen)
- `scripts/write_cascade_findings_to_neo4j_and_bq.py --dry-run`: **PASSED** (`already_present_job_ids`: 4/4 `JOB-CASCADE-001..004` erkannt, `pending_insert_count: 0`)
- `ThreeLayerMemoryAndSearchBridge().query_bigquery_cypherlake(...)`: **SUCCESS** (3 TVF-Zeilen)
- `ThreeLayerMemoryAndSearchBridge().query_spanner_unified_graph(...)`: **SUCCESS** (`edge_count = 1999`)
- `pytest tests/test_audit_schemas.py tests/test_v11_dataflow_domain_openclaw.py -v`: **44 passed in 177.37s** (`0 failed`).
- `.\.venv\Scripts\python.exe -m json.tool docs/reports/bigquery-cypherlake-spanner-reverse-etl-2026-11-17.json`: **PASSED**.
