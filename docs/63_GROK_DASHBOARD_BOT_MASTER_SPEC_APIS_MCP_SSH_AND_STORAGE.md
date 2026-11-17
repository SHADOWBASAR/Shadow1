# 63. GROK DASHBOARD & BOT MASTER-SPEZIFIKATION: ALLE FRAMEWORKS, FUNKTIONEN, SPEICHERORTE, SSH/VPC, MCP-TOOLS & GOOGLE CLOUD APIS (`shadow-9cd16-513712`)

**Zweck:** Vollständige Referenz- und Schnittstellen-Spezifikation (Copy-Paste-ready für deinen **Grok Build Dashboard-Bot**, deinen lokalen PC, deinen NVIDIA Jetson und Antigravity), damit alle 7+ Frameworks, mathematischen Modelle, Funde (`Findings` / `Crashes`), Milliarden Seeds, Datenbanken (`BigQuery`, `Spanner`, `Kùzu`, `Graphnosis`, `Neo4j`, `Sophia III`) und Live-VM-Metriken über **offizielle Google Cloud APIs (Ops Agent, Monitoring, Logging, Error Reporting, BigQuery, Spanner)** und **MCP-Tools** in Echtzeit ausgelesen und gesteuert werden können — ohne tausende Einzel-Skripte.

---

## 1. NEUES GOOGLE CLOUD KONTO, PROJEKT-ID & IAM-IDENTITÄTEN

| Parameter | Exakter Wert (Für Grok Bot & API-Konfiguration) |
| :--- | :--- |
| **Primäres Google-Konto (Owner)** | `fatmabasar001@gmail.com` |
| **Zweites Admin-Konto (Co-Admin)** | `Ersin-basar@gmx.de` |
| **Projekt-Anzeigename** | `shadow-9cd16` |
| **Exakte GCP Project ID (WICHTIG!)** | **`shadow-9cd16-513712`** *(niemals mit dem alten `shadow-9cd16` verwechseln!)* |
| **GCP Project Number** | `439916750811` |
| **Primäre Region / Zone** | `europe-west3` / `europe-west3-a` (Frankfurt) |
| **Compute & API Service Account** | `439916750811-compute@developer.gserviceaccount.com` |
| **Lokale ADC Credentials (Windows PC)** | `C:\Users\User\AppData\Roaming\gcloud\application_default_credentials.json` |
| **Aktivierte Google Cloud APIs** | `compute.googleapis.com`, `monitoring.googleapis.com`, `logging.googleapis.com`, `errorreporting.googleapis.com`, `bigquery.googleapis.com`, `bigquerystorage.googleapis.com`, `spanner.googleapis.com`, `storage.googleapis.com`, `aiplatform.googleapis.com`, `discoveryengine.googleapis.com` |

---

## 2. PRIMÄRE 96 GB MASTER-VM (`instance-20261104-130247`) — SSH, KEYS, PORTS & VPC (PC + JETSON)

### 2.1 VM-Steckbrief & Netzwerk
- **VM-Name:** `instance-20261104-130247`
- **Zone & Projekt:** `europe-west3-a` | Projekt: `shadow-9cd16-513712`
- **Externe IPv4-Adresse:** `34.107.93.237`
- **Interne VPC-IPv4-Adresse:** `10.156.0.2` (VPC-Netzwerk: `default`, Subnet `europe-west3`)
- **Hardware:** 12 vCPUs (`Intel(R) Xeon(R) CPU @ 2.20GHz`), **94 GiB (96 GB) RAM**, **250 GB NVMe SSD (`/`)**, **32 GB RAM-Disk (`/dev/shm`)**
- **Betriebssystem:** Ubuntu 24.04.5 LTS Pro (`Linux 7.0.0-1014-gcp x86_64`)

### 2.2 SSH-Zugang & Schlüsseldateien (für Grok Bot, PC & Jetson)
- **SSH-Benutzername auf der VM:** `User` (mit passwortlosem `sudo`)
- **Lokaler Private Key (Windows PC):** `C:\Users\User\.ssh\google_compute_engine`
- **Lokaler Public Key (Windows PC):** `C:\Users\User\.ssh\google_compute_engine.pub`
- **Direkter OpenSSH-Befehl (ohne `gcloud`-Overhead, ideal für Dashboard/Bot):**
  ```bash
  ssh -i C:/Users/User/.ssh/google_compute_engine -o StrictHostKeyChecking=accept-new User@34.107.93.237
  ```
- **Google Cloud CLI SSH-Befehl (inkl. IAP-Tunnel-Option für VPC):**
  ```bash
  gcloud compute ssh "instance-20261104-130247" --zone="europe-west3-a" --project="shadow-9cd16-513712"
  ```
- **VPC-Direktverbindung (Lokaler PC + NVIDIA Jetson $\leftrightarrow$ Master-VM `10.156.0.2`):**
  1. **Über Google Cloud IAP TCP-Tunneling (sofort ohne offene Firewall-Ports nutzbar):**
     ```bash
     gcloud compute start-iap-tunnel instance-20261104-130247 9000 --local-host-port=localhost:9000 --zone=europe-west3-a --project=shadow-9cd16-513712
     ```
  2. **Über VPC / WireGuard / Tailscale Subnetz-Routing:** Verbindet deinen lokalen PC, deinen NVIDIA Jetson und `instance-20261104-130247` (`10.156.0.2`) in einem gemeinsamen privaten Layer-3-Mesh, sodass das Grok-Dashboard und der Jetson direkt auf Port `9000` (`sui_rpc_shim`), Port `9002` (`sui-fork-real`) und die Telemetrie-Endpunkte zugreifen können.

### 2.3 Aktive lokale Ports auf `instance-20261104-130247` & Host
| Port | Dienst / Prozess | Funktion & Abfrage-Befehl |
| :--- | :--- | :--- |
| **`127.0.0.1:9000`** (VM) | `sui_rpc_shim.py` (High-Speed `/dev/shm` RPC & GraphQL Proxy) | Liefert gecachte Mainnet-Objekte (`339738000` / `341591649`) in `< 0,2 ms` direkt aus `/dev/shm/sui_rpc_cache.json`. |
| **`127.0.0.1:9002`** (VM) | `sui-fork-real` (`wtdcode/sui` Checkpoint Replayer) | RocksDB State-Fork auf Checkpoint `339738000` für PARALLAX Dry-Runs (`5.000 PTBs/s`). |
| **`ws://127.0.0.1:18789`** (Lokal PC) | `OpenClaw Gateway 2026.10.9` | Lokaler Multi-Agenten-Router (`openclaw agent --agent main --session-id shadow-lead --json`). |
| **`bolt://127.0.0.1:7687`** (Lokal PC) | `Neo4j Graph Daemon` | Dual-Graph Visualisierung & Cypher-Abfragen. |

---

## 3. ALLE 10 FRAMEWORKS, BINARIES, UPSTREAM-PFADE & ECHTZEIT-METRIKEN AUF DER VM

Alle Frameworks liegen sauber strukturiert unter `/mnt/disks/shadow-data/` auf `instance-20261104-130247`:

| # | Framework | Binary-Pfad auf VM | Source-/Upstream-Pfad auf VM | Live-Telemetrie / Output-Dateien (für Dashboard) | Kernfunktionen & Parameter |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | **Belobog (ISSTA'26 Concolic Fuzzer — 4 Instanzen)** | `/usr/local/bin/belobog` | `/mnt/disks/shadow-data/Shadow1/external_frameworks/belobog`<br>Upstream: `/mnt/disks/shadow-data/upstream_frameworks/belobog` | **Live-JSON (letzter Zyklus):**<br>`/mnt/disks/shadow-data/belobog_runs/onchain_defi_ptb/eval.json`<br>`/mnt/disks/shadow-data/belobog_runs/source_invariants_1/eval.json`<br>`/mnt/disks/shadow-data/belobog_runs/source_invariants_2/eval.json`<br>`/mnt/disks/shadow-data/belobog_runs/source_invariants_3/eval.json`<br>**Crashes / Funde:**<br>`/mnt/disks/shadow-data/belobog_runs/*/crashes/`<br>**Seeds:**<br>`/mnt/disks/shadow-data/belobog_runs/*/queue/` | `belobog fuzz` (`--cache-db`, `--fork-db`, `--flash`, `--privilege-functions`, `--ptb-objects`, `--struct-tags`), `belobog fork`, `belobog replay`. Typ-Graph $G=(V,E)$, 4 Mutatoren, MoveVM Concolic Tracing, 16 GB Z3 Arena (`solver.rs`), GraphQL (`belobog-fork/src/graphql.rs`). |
| **2** | **Movy (MoveBit / BitsLab Greybox Fuzzer)** | `/mnt/disks/shadow-data/upstream_frameworks/movy` | `/mnt/disks/shadow-data/upstream_frameworks/movy` (`BitsLabSec/movy`) | `/mnt/disks/shadow-data/belobog_runs/heavy_multitarget/` (**44.805 Gold-Seeds**) | Automatisches On-Chain Object- & Struct-Tag-Capturing in $Pool_{\text{obj}}$, 64 KiB LCOV Bitmap, CMP-Lookaside. |
| **3** | **Asymptotic Sui Prover (v2.8.6+ & Lean 4)** | `/mnt/disks/shadow-data/bin/sui-prover`<br>`/mnt/disks/shadow-data/bin/boogie` | `/mnt/disks/shadow-data/upstream_frameworks/sui-prover` | `/mnt/disks/shadow-data/findings/prover_results.json`<br>BigQuery: `ray_prover_results` (4.344 Zeilen), `canonical_prover_results` (600 Zeilen) | `sui-prover -p <dir> -s <split-paths> --use-cvc5 -vcsCores:4`. Prüft `#[mode(spec), ext(spec(prove))]` in `specs/`-Paketen + Lean 4 (`#derive_spec`). |
| **4** | **Certora Sui Prover (CVLM)** | `certoraSuiProver.py` | `/mnt/disks/shadow-data/upstream_frameworks/cvl-move-proto` | `/mnt/disks/shadow-data/findings/cvlm_verified.json` | `cvlm_manifest()`, `rule(b"...")`, `no_abort_rule(b"...")`, `target`/`invoker`, `summary`, `ghost`, `shadow(b"vec_map_shadow")`. |
| **5** | **Deduktiver Z3 & cvc5 Dual-Solver Racer (`QF_BV` 256-Bit)** | `/usr/local/bin/z3`<br>`/usr/local/bin/cvc5` | `/mnt/disks/shadow-data/Shadow1/scripts/belobog_to_z3_closed_loop_bridge.py` | `/mnt/disks/shadow-data/findings/smt_sat_counterexamples.json`<br>BigQuery: `verified_invariants` (38 Zeilen) | Racet `z3` gegen `cvc5 --bv-sat-solver=cryptominisat` ($\mathbb{F}_2$-Gauß-Elimination) auf 256-Bit Bitvektoren (`QF_BV`). Speist SAT-Modelle als High-Priority-Seeds zurück in Belobogs `queue/`. |
| **6** | **Revela Decompiler + SuiGPT MAD + MoveScanner** | `/usr/local/bin/revela`<br>(`/mnt/disks/shadow-data/bin/revela`) | `/mnt/disks/shadow-data/upstream_frameworks/sui-revela` | `/mnt/disks/shadow-data/findings/revela_ast_diffs.json` | Decompiliert `.mv` Stackless-Bytecode in 100 % kompilierbaren Move-Quellcode; erkennt fehlende `assert_version()`-Checks in $V_1$ + 12 MoveScanner-Templates (`CAP-01`..`TIME-12`). |
| **7** | **Skry + Move Doctor + `nowarp/move-fuzz`** | `skry` / `npx move-doctor@latest` | `/mnt/disks/shadow-data/upstream_frameworks/skry`<br>`/mnt/disks/shadow-data/upstream_frameworks/move-fuzz` | `/mnt/disks/shadow-data/findings/skry_cap_graph.json` | `tree-sitter-move` Datalog-Fakten (`--dump-facts`), Capability Graph IR (`--dump-cap-graph`), 45 Hy-eDSL-Regeln & 884 MetaMut-Mutatoren. |
| **8** | **Knowdit + `Sui_Move_to_Knowledge_Graph`** | Python / Rust KG Pipeline | `/mnt/disks/shadow-data/upstream_frameworks/Sui_Move_to_Knowledge_Graph` | BigQuery: `dual_graph_nodes` (4.749), `dual_graph_edges` (5.009) | Bipartiter DeFi-zu-Schwachstellen-Wissensgraph ($U_{\text{DeFi}} \leftrightarrow V_{\text{Vuln}}$) + 4-Phasen-Agenten-Workflow. |
| **9** | **PARALLAX & `sui-fork-real`** | `/usr/local/bin/sui-fork-real`<br>`/usr/local/bin/sui` | `/mnt/disks/shadow-data/Shadow1/rust_controller` | Port `9000` & Port `9002`<br>`/dev/shm/sui_rpc_cache.json` (12 MB) | Berechnet die exakte Netto-Kapital-Extraktion $E_{\text{anom}} = \Delta V_{\text{extracted}} - F_{\text{legitimate}} - M_{\text{baseline}} - G_{\text{gas}} > \tau_{\text{explainable}}$. |
| **10** | **Rust Controller & Cluster Supervisor** | `/mnt/disks/shadow-data/bin/rust_controller`<br>`/mnt/disks/shadow-data/cluster_supervisor.sh` | `/mnt/disks/shadow-data/Shadow1/rust_controller` | `/mnt/disks/shadow-data/supervisor.log` | Überwacht alle Prozesse, hält `config.json`-Timestamps frisch und steuert den geschlossenen Regelkreis. |

---

## 4. ALLE SPEICHERORTE & DATENBANKEN (CLOUD, VM & LOKAL)

### 4.1 Google BigQuery Data Warehouse (`shadow-9cd16-513712`, `europe-west3` — 1 TB/Monat Free Tier)
- **Dataset 1:** `shadow-9cd16-513712.shadow_asi_arch` (87 Tabellen + 8 Views)
  - `function_defect_eval_space`: **373.740 Zeilen** (der komplette 373.740er Evaluierungsraum!)
  - `autonomous_bqai_discovery_findings`: **405.312 Zeilen**
  - `canonical_function_nodes`: **12.447 Zeilen** | `canonical_module_nodes`: **1.217 Zeilen**
  - `dual_graph_edges`: **5.009 Zeilen** | `dual_graph_nodes`: **4.749 Zeilen**
  - `full_sui_move_security_corpus`: **5.004 Zeilen**
  - `combinatorics_4060_full_space`: **4.060 Zeilen**
  - `triplet_4d_missions`: **796 Zeilen** | `combinatorics_multi_defect_matrix`: **796 Zeilen** (die 796 validen Triplets $96+300+400$)
  - `ray_prover_results`: **4.344 Zeilen** | `canonical_prover_results`: **600 Zeilen**
  - `verified_bounties`: **63 Zeilen** | `verified_invariants`: **38 Zeilen**
  - `unified_v4_finding_candidates`: **11 Zeilen** | `unified_v4_framework_executions`: **22 Zeilen**
  - **Die 8 fertigen Dashboard-SQL-Views in `shadow-9cd16-513712.shadow_asi_arch`:**
    1. `view_anti_fp_5stage_7rule_gate` *(liefert alle verifizierten Zero-False-Positive Funde)*
    2. `view_mathematical_cascade_and_yield_model` *(liefert die 5-stufige mathematische Kaskade $P(V \mid E_{\text{all}})$, $E_{\text{anom}}$ und $\text{EV}(f)$)*
    3. `view_cross_protocol_bug_discovery_4stage`
    4. `view_detect_cyclic_exploit_chains`
    5. `view_hybrid_vector_and_graph_search`
    6. `view_shared_object_contention_ranking`
    7. `view_shortest_path_to_capability`
    8. `view_vuln_lake_sui_move_clean`
- **Dataset 2:** `shadow-9cd16-513712.sui_security_graph` (`graph_nodes`: 4.712 Zeilen, `graph_edges`: 4.992 Zeilen)

### 4.2 Google Cloud Spanner (90-Tage Free Trial bis 02.02.2027 in `shadow-9cd16-513712`)
- **Instanz-ID:** `shadow1` (Anzeigename: `Shadow Unified Graph Spanner`, `regional-europe-west3`, 100 PU Free Trial, Projekt `shadow-9cd16-513712`)
- **Datenbank-ID:** `shadow_unified_graph` (Property Graph `ShadowUnifiedGraph` mit Tabellen `GraphNode`, `GraphEdge`, `FrameworkExecution`, `VerifiedFinding` + direkter BigQuery-Föderation).

### 4.3 Google Cloud Storage Buckets (`shadow-9cd16-513712`, `europe-west3`)
1. `gs://shadow-knowledge-base-513712` (**1.027 Objekte**, 18,8 MB — alle Architektur-Markdowns, Pläne & RAG-Dokumente)
2. `gs://shadow-513712-asi-knowledge` (**229 Objekte**, 11,0 MB — ASI-Arch Domänenwissen & Invarianten)
3. `gs://shadow-513712-asi-arch-artifacts` (**89 Objekte**, 38,6 MB — Verifikations-Artefakte & Berichte)
4. `gs://shadow-513712-disk-and-vm-backups` (Alle VM-Snapshots, Spot-VM-Definitionen & `.tar.zst` Festplatten-Backups: `prover_worker_spot_archive.tar.zst` 1,84 GiB, `heavy_worker_spot_archive.tar.zst` 1,15 GiB, `revela_vm3_archive.tar.zst` 1,15 GiB, `vm_configs/*.json` — plus 6 Custom Images `img-prover-worker-final-20261104`, `img-heavy-worker-final-20261104`, `img-heavy-ssd-final-20261104`, `img-revela-vm3-20261103`, `img-belobog-worker1-boot-20261103`, `img-belobog-worker1-data-20261103` und 3 native Snapshots `snap-prover-worker-513712`, `snap-heavy-worker-513712`, `snap-revela-vm3-513712` direkt im Projekt `shadow-9cd16-513712`!)

### 4.4 Eingebettete Graph- & Memory-Datenbanken (identisch auf der VM unter `/mnt/disks/shadow-data/Shadow1/` und lokal unter `C:/Users/User/Desktop/Shadow1/`)
1. **KùzuDB v0.11.3 (CSR, WCOJ, NaviX HNSW):**
   - `data/memory/kuzu_db` (37 MB — Haupt-Dual-Graph)
   - `data/memory/kuzu_cpg.db` (15 MB — Code Property Graph / CFG / DFG)
   - `data/knowledge/kuzu_store/shadow_kuzu_v4_db` (3,0 MB — Unified v4 Graph)
2. **Graphnosis Edge Engine:**
   - `data/memory/graphnosis.gai` (144 KB — sub-millisekunden Edge-Topologie)
3. **Sophia „System 3“ Persistent-POMDP & ASI-Arch Gedächtnis (SQLite WAL):**
   - `data/memory/asi_arch_memory.db` (1,1 MB)
   - `data/memory/sophia_anti_loop.db` (36 KB)
   - `/mnt/disks/shadow-data/shadow_unified_graph.sqlite` (auf der VM)
4. **Belobog MDBX & Gold-Seed-Speicher auf der VM (`/mnt/disks/shadow-data/`):**
   - `/mnt/disks/shadow-data/belobog_cache_onchain_clean` (272 KB MDBX)
   - `/mnt/disks/shadow-data/belobog_cache_src1..3` (je 288 KB MDBX)
   - `/mnt/disks/shadow-data/belobog_productive_worktrees/src1..3` (51 MB kompilierte Move-Targets)
   - `/mnt/disks/shadow-data/belobog_runs/heavy_multitarget/queue/` (**44.805 Gold-Seeds**, 364 MB)
   - `/mnt/disks/shadow-data/belobog_runs/source_invariants_1..3/queue/` (**4.597 aktive Queue-Seeds**, >37.000 evaluierte Seeds)
   - `/mnt/disks/shadow-data/belobog_runs/archive_gold_20261103/` (Gold-Metadaten des 26,5-Mio.-Seed-Laufs)

---

## 5. GOOGLE CLOUD MONITORING, LOGGING & ERROR REPORTING APIS (FÜR GROK DASHBOARD OHNE SKRIPT-CHAOS)

Durch den **Google Cloud Ops Agent (`google-cloud-ops-agent`)** auf `instance-20261104-130247` kann dein Grok-Dashboard alle Daten direkt per offizieller Google Cloud REST API oder `gcloud` abrufen:

### 5.1 Live-Fuzzer-Metriken & Logs über Cloud Logging API abrufen
- **REST Endpoint:** `POST https://logging.googleapis.com/v2/entries:list`
- **JSON Request Body (für Grok Bot):**
  ```json
  {
    "resourceNames": ["projects/shadow-9cd16-513712"],
    "filter": "resource.type=\"gce_instance\" AND (logName=~\"belobog\" OR logName=~\"sui_fork\" OR logName=~\"findings\")",
    "orderBy": "timestamp desc",
    "pageSize": 50
  }
  ```
- **Oder per CLI:**
  ```bash
  gcloud logging read 'resource.type="gce_instance"' --project="shadow-9cd16-513712" --limit=20 --format=json
  ```

### 5.2 VM CPU-, RAM-, Disk- & Prozess-Auslastung über Cloud Monitoring API abrufen
- **REST Endpoint:** `GET https://monitoring.googleapis.com/v3/projects/shadow-9cd16-513712/timeSeries`
- **Wichtige Metrik-Filter (`filter=`):**
  - CPU-Last: `metric.type="compute.googleapis.com/instance/cpu/utilization"`
  - RAM-Nutzung (Ops Agent): `metric.type="agent.googleapis.com/memory/percent_used"`
  - Prozess-CPU/RAM (`belobog`, `sui-fork-real`, `z3`, `cvc5`): `metric.type="agent.googleapis.com/processes/cpu_time"` und `metric.type="agent.googleapis.com/processes/rss_usage"`

### 5.3 BigQuery Dashboard-Abfrage (1 TB Free Tier geschützt via `maximumBytesBilled`)
- **REST Endpoint:** `POST https://bigquery.googleapis.com/bigquery/v2/projects/shadow-9cd16-513712/queries`
- **Beispiel-Query für das Grok-Dashboard (Top verifizierte Funde & mathematischer Yield):**
  ```sql
  SELECT *
  FROM `shadow-9cd16-513712.shadow_asi_arch.view_anti_fp_5stage_7rule_gate`
  LIMIT 50;
  ```

---

## 6. UNSER LOKALER MCP-SERVER (`sui-shadow-audit-local`) — ALLE 15 TOOLS FÜR ANTIGRAVITY & GROK BOT

Der lokale MCP-Server liegt in [`src/sui_audit_workflow/mcp_server.py`](file:///c:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/mcp_server.py) (Startbefehl für Grok Bot / MCP-Client: `C:\Users\User\Desktop\Shadow1\.venv\Scripts\python.exe -m sui_audit_workflow.mcp_server`) und stellt diese **15 direkten Tools** bereit:

1. `get_live_vm_and_belobog_telemetry`: Liest in einem einzigen Aufruf den Live-Status unserer 96 GB Master-VM (`instance-20261104-130247`), alle 4 Belobog-Instanzen (`seeds_counts`, `cycle`, `abort_status`), `sui-fork` und die lokalen Caches aus.
2. `get_verified_bounty_candidates`: Liefert alle verifizierten Bug-Bounty-Kandidaten, die das 8-Regeln-Anti-FP-Gate bestanden haben (`is_calibration_mock == FALSE`, `verified_targets > 0`).
3. `get_live_verified_bounty_and_framework_graph`: Kombiniert den verifizierten Stand aus BigQuery (`shadow-9cd16-513712.shadow_asi_arch`), KùzuDB und den 16+ dokumentierten Zero-Days ([`docs/20_ALL_16_VERIFIED_FINDINGS_AND_ZERO_DAYS_CATALOG.md`](file:///c:/Users/User/Desktop/Shadow1/docs/20_ALL_16_VERIFIED_FINDINGS_AND_ZERO_DAYS_CATALOG.md)).
4. `inspect_framework_logic_graph`: Inspiziert den KùzuDB / Dual-Graph v4 für ein spezifisches Modul oder Triplet ($D2 \times D5 \times C3$).
5. `query_bigquery_nonlinear_graph_and_ai`: Führt parametrisierte Graph- und Mathematik-Abfragen gegen `shadow-9cd16-513712.shadow_asi_arch` (mit automatischem `maximum_bytes_billed = 100 MB` Schutz für das 1 TB Free Tier!) aus.
6. `run_heavy_verification_pipeline`: Startet die geschlossene Verifikations-Pipeline (`Belobog` $\leftrightarrow$ `Z3/cvc5` $\leftrightarrow$ `Sui Prover` $\leftrightarrow$ `PARALLAX`).
7. `analyze_move_modules_asi_arch`: Statische AST/Bytecode-Tiefenanalyse (MoveScanner 12 Regeln + Skry Capability Graph).
8. `sophia_memory_status`: Prüft den Status von Sophia „System 3“ (`asi_arch_memory.db` & `sophia_anti_loop.db`).
9. `cognee_feedback_update`: Speist verifizierte SAT/UNSAT-Ergebnisse und neue Invarianten in Cognee / KùzuDB zurück.
10. `get_swarm_bootstrap_and_4d_matrix`: Lädt die 4D-Triplet-Matrix (796 valide Triplets aus 4.060 möglichen Kombinationen).
11. `dispatch_cloud_worker_and_search`: Delegiert Aufgaben an den Azure AI Foundry Model Router (`500.000 TPM`) oder Vertex AI Search (`shadow-sui-knowledge-store`).
12. `steer_cloud_code_assist_and_router`: Steuert OpenClaw (`ws://127.0.0.1:18789`) und den Cloud Router.
13. `query_defensive_knowledge`: Durchsucht unsere lokale und Cloud-Wissensbasis.
14. `export_bigquery_graph_ddl`: Exportiert die DDL für BigQuery und Cloud Spanner (`ShadowUnifiedGraph`).
15. `check_schemas` / `validate_artifact_json`: Validiert alle JSON-Schemata der Findings.


---

## 7. DIE 10 INTERNEN BELOBOG-ORACLES & MOVY-SUBCOMMANDS (FÜR GROK DASHBOARD BUG-KLASSIFIZIERUNG)

Wenn Belobog **ohne `-n` (`--no-builtin-oracles`)** läuft, melden diese **10 eingebauten Oracles (`crates/belobog/src/oracles/`)** automatisch jeden Treffer an `eval.json` (`total_bugs`), `crashes/` und über den Ops Agent direkt an **Google Cloud Logging (`projects/shadow-9cd16-513712/logs/belobog_eval`)**:

1. **`ProceedsOracle` (`proceeds.rs`):** Erkennt positiven Netto-Kapitalabfluss (`Positive proceeds detected`) über `get_balance_changes_from_effect`.
2. **`OverflowOracle` (`overflow.rs`):** Erkennt Bit-Shift- und Integer-Overflows (`Bytecode::Shl` auf `u8`..`u256`).
3. **`PrecisionLossOracle` (`precision_loss.rs`):** Erkennt Divide-Before-Multiply Rundungsfehler über symbolische Z3-AST-Prüfung (`contains_division(expr)` bei `Bytecode::Mul`).
4. **`InfiniteLoopOracle` (`infinite_loop.rs`):** Erkennt Endlosschleifen / Liveness-DoS ($\ge 1.000$ identische Branch-Condition-Hashes).
5. **`BoolJudgementOracle` (`bool_judgement.rs`):** Erkennt tautologische / konstante Vergleiche (`int_has_variable == false`).
6. **`TypeConversionOracle` (`type_conversion.rs`):** Erkennt fehlerhafte Downcasts (`CastU8`..`CastU256`).
7. **`UncheckedReturnOracle` (`unchecked_return.rs`):** Erkennt ignorierte Funktions-Rückgabewerte (`[STATIC] Unchecked return value`).
8. **`UnusedConstOracle` (`unused_const.rs`):** Erkennt tote Sicherheitskonstanten im Modul-Bytecode.
9. **`UnusedPrivateFunOracle` (`unused_private_fun.rs`):** Erkennt nicht aufgerufene interne Sanitizer-/Check-Funktionen.
10. **`UnusedStructOracle` (`unused_struct.rs`):** Erkennt verwaiste Capability-/Witness-Structs.

**Zusätzliches Movy-Oracle (`crates/movy-fuzz/src/oracles/sui/typed_bug.rs`):**
- **`TypedBugOracle`:** Fängt `TYPED_BUG_ABORT_CODE = 19260817` (`assert!(cond, 19260817)`) sowie Move-Events `oracle::Crash` (`Severity::Critical`) ab.
- **Movy CLI-Subcommands:** `movy sui test`, `movy sui fuzz`, `movy sui fuzz-one`, `movy sui trace` (`TreeTracer`), `movy sui deploy`, `movy sui replay`, `movy sui static-analysis`, `movy analysis call-graph`, `movy analysis type-graph`, `movy analysis export-repo-info`.
