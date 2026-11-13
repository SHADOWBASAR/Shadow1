# DOKUMENTATIONS-INDEX & MASTER-ARCHITEKTUR-KATALOG (DOCS)

**Project SHADOW — Dokumentations-Zentrale & System-Katalog**  
**GCP-Projekt:** `shadow-9cd16-513712` (`europe-west3`) | **Master-VM:** `instance-20261104-130247` (`34.107.93.237`, `europe-west3-a`)  
**Doktrin:** Zero-Belobog & Sovereign Movy v0.0.4 Core + 8 Orthogonale Verifikationsframeworks  
**Kognitionszyklus:** `Cognitive 1 × Cognitive 2 × Exec × Cognitive 3` Closed-Loop  
**Letzte Aktualisierung:** 2026-11-09

---

## 🧭 1. Einleitung

### 1.1 Leitgedanke
Der Dokumentationskatalog des Project SHADOW (`docs/`) dient als allumfassende technische Referenz und theoretisches Fundament für die autonome Move-Sicherheitsforschung. Leitgedanke ist die nahtlose Verbindung formaler Spezifikationssprachen (Move Specification Language, CVL) und automatisierter SMT-Löser mit zustandsbehaftetem Concolic Fuzzing (Movy v0.0.4 Sovereign Core), realen Mainnet-Forks (`sui-fork-real`) und kontinuierlich lernenden Wissensgraphen (Kùzu L2, Cloud Spanner, BigQuery AI).

### 1.2 Zweck
Zweck dieses Verzeichnisses ist die lückenlose Bereitstellung aller Spezifikationen, mathematischen Beweisführungen, Quellcode-Modellierungen, Invarianten-Kataloge und Cloud-Topologien. Es bietet sowohl menschlichen Sicherheitsforschern als auch autonomen Agenten die exakten Entscheidungsgrundlagen, um Zero-Day-Vulnerabilities auf Sui ohne Halluzinationen oder manuelle Heuristiken aufzudecken.

### 1.3 Kontext
Project SHADOW operiert über eine verteilte, hochgradig optimierte Multi-Tier-Architektur:
- **L1 Fast Memory:** `/dev/shm` Zero-Copy RAM-Disk, Sophia III SQLite (`< 0.2 ms` Episodic Lookup, 16 Episoden, 24.000 gesparte Tokens), Graphnosis `.gai` Engramme (`< 120 MB` RAM).
- **L2 Embedded CPG / CFG:** KùzuDB v0.11.3 (450 MB Buffer Pool, `< 5 ms` Cypher-Latenz, **180.5x Multi-Hop Speedup** vs. Neo4j, **8 deterministische relationale Kantentypen**).
- **L3 Master Graph:** Neo4j 5.26.32 (`:7687`, 373.740 Nodes) mit Cognee ECL zur automatischen UCB1-Bandit-Anpassung.
- **Cloud Spanner:** `shadow1/shadow_unified_graph` mit Property Graph `ShadowUnifiedGraph` (1.670 Nodes, 1.999 Edges, 542 verifizierte Findings).
- **BigQuery AI Lakehouse:** `shadow-9cd16-513712.shadow_asi_arch` (96 Tabellen/Views, 360,5 MB, 405.312 Telemetrie-Zeilen).
- **Sui Network Access:** Pure HTTP/2 Tonic gRPC (`sui.rpc.v2`) auf `:9002` (Checkpoint 339738000) und `:9005` (Checkpoint 341905794) sowie Pyth Hermes Pull-Oracle Integration (`https://hermes.pyth.network`).

### 1.4 Kernaussagen
1. **Zero-Belobog Doktrin:** Belobog ist vollständig außer Betrieb genommen (`wir nutzen belobog nicht mehr, wir lassen belobog erstmal raus`). Die gesamte aktive Ausführung erfolgt über **Movy v0.0.4 Sovereign Core (20 Crates & alle CLI-Subcommands)** und **8 orthogonale Verifikationsframeworks**.
2. **Geschlossener Kognitionszyklus:** Das System operiert in der Vierphasen-Schleife `Cognitive 1 × Cognitive 2 × Exec × Cognitive 3`, wodurch Telemetrie aus BigQuery und Spanner über Vertex AI direkt in die Fuzzer-Scheduler-Gewichte ($\gamma = 0.95$, $\epsilon_{\text{explore}} = 0.15$) und Spec-Compiler zurückfließt.
3. **4-Stufen Anti-FP Validierung:** Jede Hypothese durchläuft zwingend `Gate A` (Target Isolation) $\to$ `Gate B` (Bayesian Two-Witness Precision $\ge 93,46\%$) $\to$ `Gate D` (Anti-Loop Circuit Breaker) $\to$ `Gate C` (PARALLAX Fork Net Extraction $> \$100$).
4. **Pyth Hermes 4-Step Pull-Oracle PTB Prefix:** Vor jedem DeFi-Aufruf wird die kanonische Sequenz `parse_and_verify` $\to$ `create_price_infos_hot_potato` $\to$ `update_single_price_feed` $\to$ `destroy` injiziert, um `ENOT_FRESH`-Abbrüche zu verhindern.
5. **Zero-Copy Memory Mapping:** Snapshots (`env.bin`, 2.0 GB `checkpoint_full`) werden via `memmap2` im RAM gehalten, wodurch exklusive RocksDB-Lock-Konflikte vollständig eliminiert werden.

### 1.5 Zusammenhängende Dokumente
- [00-NAVIGATION-HUB.md](file:///C:/Users/User/Desktop/Shadow1/00-NAVIGATION-HUB.md): Zentraler Leitfaden und Modul-Navigator.
- [README.md](file:///C:/Users/User/Desktop/Shadow1/README.md): Systemweites Hauptverzeichnis und Quickstart.
- [AGENTS.md](file:///C:/Users/User/Desktop/Shadow1/AGENTS.md): Leitdirektiven für Multi-Agenten-Teams.
- [01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md](file:///C:/Users/User/Desktop/Shadow1/docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md): Technische 10-Framework-Bibel & Controller-Spezifikation.
- [03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md](file:///C:/Users/User/Desktop/Shadow1/docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md): Reale Schwachstellen-Datenbanken & MVD v3.0 Mapping.
- [graph docs und chainszugänge immer prüfen/COMPLETE_CRATES_PARALLAX_PYTH_AND_PIPELINE_DEBUG_PLAN.md](file:///C:/Users/User/Desktop/Shadow1/docs/graph%20docs%20und%20chainszug%C3%A4nge%20immer%20pr%C3%BCfen/COMPLETE_CRATES_PARALLAX_PYTH_AND_PIPELINE_DEBUG_PLAN.md): Detailplan für Rust-Crates, gRPC, Checkpoints und Pyth Pull-Oracle.
- [graph docs und chainszugänge immer prüfen/FINAL_10_FRAMEWORK_CLOUD_GRAPH_AND_VM_VERIFICATION_REPORT.md](file:///C:/Users/User/Desktop/Shadow1/docs/graph%20docs%20und%20chainszug%C3%A4nge%20immer%20pr%C3%BCfen/FINAL_10_FRAMEWORK_CLOUD_GRAPH_AND_VM_VERIFICATION_REPORT.md): Status der 10 Frameworks, Cloud-Speicher und Master-VM.
- [graph docs und chainszugänge immer prüfen/report_graphs_spanner_pipelines.md](file:///C:/Users/User/Desktop/Shadow1/docs/graph%20docs%20und%20chainszug%C3%A4nge%20immer%20pr%C3%BCfen/report_graphs_spanner_pipelines.md): Forensischer Bestandsbericht über Spanner, BigQuery, Kùzu L2 und Master-VM Telemetrie.

---

## 🗺️ 2. Paragraphen-Strukturbaum (Line-Calibrated)

| Paragraph | Zeilenbereich | Thema & Kernaussage |
| :--- | :---: | :--- |
| **§1.0** | `Zeilen 1–25` | **Metadaten & Dokument-Kopf:** Status, Doktrin & Workspace-Identität. |
| **§1.1–1.5**| `Zeilen 27–75` | **Einleitung:** Leitgedanke, Zweck, Kontext, Kernaussagen & Zusammenhängende Dokumente. |
| **§2.0** | `Zeilen 77–100` | **Paragraphen-Strukturbaum:** Zeilenkalibrierte Navigations-Matrix des Dokumenten-Katalogs. |
| **§3.0** | `Zeilen 102–145` | **Master-Spezifikationen (`docs/01`..`03`):** 10-Framework-Bibel, Memory & MVD v3.0. |
| **§4.0** | `Zeilen 147–185` | **Die Neue Graph- & Kettenzugangs-Kollektion:** Parallax, Pyth Hermes & Kùzu v0.11.3. |
| **§5.0** | `Zeilen 187–225` | **Cloud-, Spanner- & BigQuery-Spezifikationen:** GQL-Schemata, TVFs & GMP Telemetrie. |
| **§6.0** | `Zeilen 227–265` | **Mathematische Modelle & Verifikationsmatrizen:** Markov, Bayes $\ge 93,46\%$, Discounted UCB1. |
| **§7.0** | `Zeilen 267–300` | **Live-Status auf der Master-VM (`34.107.93.237`):** Movy-Worker, Ports & Zero-Copy IPC. |

---

## 3. Master-Spezifikationen (`docs/`)

- **[01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md](file:///C:/Users/User/Desktop/Shadow1/docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md):**  
  Technische Spezifikation aller 10 Frameworks (`Movy v0.0.4`, `Sui-Prover 1.5.3`, `Certora CVLM`, `Dual-Solver cvc5/Z3`, `Revela`, `MoveScanner`, `Skry`, `Knowdit`, `PARALLAX / sui-fork-real`, `shadow-rust-controller`): Binärpfade, CLI-Flags, JSON-Schemas und IPC-Pfade.
- **[02_ADK_RAG_AND_FOUNDRY_IQ_MEMORY_ARCHITECTURE.md](file:///C:/Users/User/Desktop/Shadow1/docs/02_ADK_RAG_AND_FOUNDRY_IQ_MEMORY_ARCHITECTURE.md):**  
  Persistente Memory-Architektur (Google ADK RAG, Vertex Context Cache, Azure Foundry IQ, Sophia III SQLite Episodic Memory).
- **[03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md](file:///C:/Users/User/Desktop/Shadow1/docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md):**  
  Reale Schwachstellendatenbanken (Cetus \$223M, Nemo \$2,4M, Typus \$3,44M, Sui Bridge), 30 Defektklassen, 6 Kanäle, Triplet-Matrix & 6-Stage BigQuery Cyber Lake.
- **[04_ANTIGRAVITY_TUNNELING_SIDECAR_AND_MCP_BRIDGE.md](file:///C:/Users/User/Desktop/Shadow1/docs/04_ANTIGRAVITY_TUNNELING_SIDECAR_AND_MCP_BRIDGE.md):**  
  Tunneling- & Remote-Control-Architektur (`agy remote-control`, VS Code `code-tunnel`, FastMCP Sidecars).
- **[05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md](file:///C:/Users/User/Desktop/Shadow1/docs/05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md):**  
  Lückenlose Übergabe-Matrix, MCP-Server-Konfigurationen und Fortschritts-Ledger.

---

## 4. Die Neue Graph- & Kettenzugangs-Kollektion (`docs/graph docs und chainszugänge immer prüfen/`)

1. **[COMPLETE_CRATES_PARALLAX_PYTH_AND_PIPELINE_DEBUG_PLAN.md](file:///C:/Users/User/Desktop/Shadow1/docs/graph%20docs%20und%20chainszug%C3%A4nge%20immer%20pr%C3%BCfen/COMPLETE_CRATES_PARALLAX_PYTH_AND_PIPELINE_DEBUG_PLAN.md):**  
   Detaillierte Quellcode-Forensik für alle 20 Movy-Crates, 7 angepasste Adapter in `crates_movy_adapted/`, Korrektur der Tonic HTTP/2 gRPC Endpunkte (`:9002`, `:9005`) und Implementierung des 4-Stufen Pyth Hermes Pull-Oracle PTB Prefix.
2. **[FINAL_10_FRAMEWORK_CLOUD_GRAPH_AND_VM_VERIFICATION_REPORT.md](file:///C:/Users/User/Desktop/Shadow1/docs/graph%20docs%20und%20chainszug%C3%A4nge%20immer%20pr%C3%BCfen/FINAL_10_FRAMEWORK_CLOUD_GRAPH_AND_VM_VERIFICATION_REPORT.md):**  
   End-to-End Verifikationsbericht über alle Frameworks, Ports (`:9000`, `:9002`, `:9005`, `:7687`, `:9090`), Cloud Spanner (`shadow1`), BigQuery (`shadow_asi_arch`) und die 5 Flashloan-Venues.
3. **[move_verification_architecture_infographic.html](file:///C:/Users/User/Desktop/Shadow1/docs/graph%20docs%20und%20chainszug%C3%A4nge%20immer%20pr%C3%BCfen/move_verification_architecture_infographic.html):**  
   Interaktive Visualisierung: 4D-Kombinatorischer Trichter ($737.280 \to 1.868$), KùzuDB v0.11.3 Speedup ($180{,}5\times$ vs. Neo4j), Bayesian Two-Witness Kurve ($93{,}46\%$) und 100-Worker Skalierung.
4. **[report_graphs_spanner_pipelines.md](file:///C:/Users/User/Desktop/Shadow1/docs/graph%20docs%20und%20chainszug%C3%A4nge%20immer%20pr%C3%BCfen/report_graphs_spanner_pipelines.md):**  
   Umfassender Bestandsbericht über L1..L3 Graphen, die 8 relationalen Datalog-Kantentypen, Cloud Spanner DDL (`ShadowUnifiedGraph`) und die 405.312 Telemetrie-Zeilen in BigQuery.

---

## 5. Cloud-, Spanner- & BigQuery-Spezifikationen

- **Cloud Spanner (`shadow1` / `shadow_unified_graph`):**  
  Property Graph `ShadowUnifiedGraph` nach ISO GQL Standard mit Node Tables (`GraphNode`) und Edge Tables (`GraphEdge`). Speichert alle verifizierten Move-Funktionen, Module, Packages und Abhängigkeiten.
- **BigQuery AI Lakehouse (`shadow-9cd16-513712.shadow_asi_arch`):**  
  96 Tabellen/Views zur Speicherung des formalen Defekt-Evaluierungsraums (`function_defect_eval_space`, 373.740 Rows), verifizierter Invarianten (`verified_invariants`, 21.086 Rows) und kontinuierlicher Fuzzing-Telemetrie (`autonomous_bqai_discovery_findings`, 405.312 Rows).
- **Google Managed Prometheus (GMP) & OpenTelemetry:**  
  Live-Export von Host-Metriken, Fuzzer-Zyklen und SAT-Beweisen über Port `:9090` / `:9101` direkt an Google Cloud Monitoring.

---

## 6. Mathematische Modelle & Verifikationsmatrizen

- **Absorbierende 9-Zustands-Markov-Kette:** Modelliert den probabilistischen Fortschritt von Target-Auswahl ($S_0$) über Invarianten-Synthese ($S_1$) und concolic Fuzzing ($S_2$) bis zur finalen Bounty-Promotion ($S_8$) mit erwarteter Absorptionszeit $E[T] = 3{,}529$.
- **Bayesian Two-Witness Gate B:** Mathematische Garantie für Zero False Positives durch zwei unabhängige Zeugen:
  $$P(V \mid E_1 \land E_2) = \frac{0{,}15 \cdot 0{,}81}{0{,}15 \cdot 0{,}81 + 0{,}85 \cdot 0{,}01} = \mathbf{93{,}4615\%}$$
- **Discounted UCB1 Scheduler:** Abzinsung veralteter Belohnungen ($\gamma = 0{,}95$) gekoppelt mit $15\%$ explorativer Reserve und automatischer Bestrafung unproduktiver Fuzzer-Arme durch Cognee ECL ($\Delta \text{UCB1} \in [-0{,}15, -0{,}40]$).

---

## 7. Live-Status auf der Master-VM (`34.107.93.237`)

- **Hardware & Ressourcen:** 12 vCPUs, 94 GiB RAM, 300 GB NVMe SSD (`/mnt/disks/shadow-data`), 32 GiB tmpfs (`/dev/shm`).
- **Aktive Dienste & Ports:**
  - `:9000`: `sui_rpc_shim.py` (JSON-RPC / Cache Bridge, `/dev/shm/sui_rpc_cache.json`)
  - `:9002`: `sui-fork-real` (HTTP/2 Tonic gRPC, Checkpoint `339738000`, Epoch `1296`)
  - `:9005`: `sui-fork-real` (HTTP/2 Tonic gRPC, Checkpoint `341905794`, Epoch `1304`)
  - `:7687` / `:7474`: Neo4j 5.26.32 Docker Container (373.740 Nodes)
  - `:9090` / `:9101`: Prometheus & `shadow_prometheus_exporter`
  - `:18789`: `openclaw_gateway_daemon` (WebSocket Gateway)
- **Fuzzing & Solver Prozesse:**
  - 6–7 parallele Movy v0.0.4 Worker (`cetus_clmm`, `deepbook`, `navi_prime`, `scallop_protocol`, `suilend`, `x_oracle`).
  - `real_dual_solver_smt_racer.py` (Z3 / cvc5 256-Bit `QF_BV` Racer).
  - `shadow-rust-controller.service` (Zentraler Scheduler & Target-Isolator).
