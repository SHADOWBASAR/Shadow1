# Kapitel 44: SHADOW v23.1 Voll-Live-Aktivierung, Persistente SSD-Backups, Index-Parität & Lebenszyklus (`PKG-125`, `v23.1`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** `docs/plans/sections/CAP44_FULL_LIVE_ACTIVATION_BACKUP_INDEX_AND_LIFECYCLE.md`  
> **Verknüpfte Verträge & Vorgängerkapitel:** [`CAP43`](CAP43_SHADOW_V23_FULL_ACTIVATION_AND_MULTI_ROLE_PLAN.md) &bull; [`STAGE-23`](../stages/STAGE-23-PKG-125-v23-1-full-live-backup-and-index.md) &bull; [`implementation_plan.md` (`Kapitel 45`)](../../../implementation_plan.md) &bull; [`00-MASTER-ARCHITECTURE-PLAN.md` (`§50`)](../../00-MASTER-ARCHITECTURE-PLAN.md) &bull; [`00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md`](../../00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md) &bull; [`docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json`](../../memory/WORKTREE_AST_AND_WIRING_INDEX.json)

---

### Neun-Punkte-Planungsmatrix (Standard-Dimensionen des aktiven Plans)
- **1. Zweck:** Etablierung des stabilen v23.1 Voll-Live-Betriebs über Dual-GCP Frankfurt und Jetson Orin; Schutz vor Spot-VM-Präemption durch 15-minütiges WAL-sicheres SQLite-Backup-Mirroring auf persistenten SSDs; 100 % Source-Paritäts-Audit (6.983 Dateien, 6.322 Symbole); ehrliche Null-Exploit-Bilanz (`E3 = 0`).
- **2. Geltungsbereich:** Gesamtes SHADOW-System über die 3 Zonen: Entwicklung (`DEVELOPMENT` auf Windows-Desktop), Deployment/CI (`GATE_AND_CI` auf Shadow1-PKG28C-Uebergabe) und Produktion (`PRODUCTION_GCP` Frankfurt Node 1 + Node 2 + Edge Jetson + LAN PC).
- **3. Eingang:** Commit `9b4ceaec3a35c3306caa7c7905d0acd2806e9ee0` auf Branch `feat/movy-01-06-integration`; `env.bin` Live-RAM-Hydrierung; Pyth Hermes VAA-Feeds (149B BCS); PARALLAX Checkpoint `341905794`.
- **4. Zuständiges Modul:** `@coordinator` (Gesamtleitung), `@rust-leiter` (`rust_controller`, `mission_filter.rs` Arrow-Fix), `@graph-leiter` (Kùzu CPG AST 78k, L2 Arrow 22MB Aktivierung), `@azure-deploy-sync` (SSD-Backup-Mirror, Node 2 Pipeline).
- **5. Ausgang & nächster Leser:** Ausgang sind gespiegelte SSD-Backups (6.365 Dateien / 78,07 MB) auf Node 1 (`/srv/shadow/prod/backups/live_state_mirror/`) und Node 2 (`/srv/shadow/backups/node1_spot_mirror/`) sowie persistierte Telemetrie und Audit-Befunde in `docs/progress.json`. Nächster Leser sind `@coordinator`, `@verifier` und Swarm-Spezialisten via `docs/coordination.json` und `docs/00-MASTER-INDEX.json`.
- **6. Umgebung:** Dual-GCP Frankfurt (Node 1 Spot `34.179.242.246` mit 200 GB pd-ssd + Node 2 Heavy `35.234.72.132` mit 242 GB pd-ssd) + Jetson Orin `192.168.178.36` (CUDA 13.2) + LAN Prover PC `192.168.178.41` (Offline); Azure `40.90.237.97` deallokiert.
- **7. Abnahme (DoD):** `check-protection` PASS (28 Crates + monitor), `check-doc-integrity` PASS (16 Mermaid-Blöcke), `shadow-persistent-backup.timer` läuft alle 15 min fehlerfrei (Exit 0, 6.365 gespiegelte Dateien), Node-2 Pipeline gehärtet (6/6 Engines SUCCESS in 2,51s), alle JSONs parsebar via `json.tool` (RC=0).
- **8. Beleg:** `docs/progress.json#/pkg125_v23_1_full_live_activation_and_backups_2026_12_11`, `docs/00-PROGRESS.md`, GitHub Actions Run `#48691545437`, SonarQube Passed (`SHADOWBASAR_Shadow1`), Board-Meldungen `#174`, `#175`, `#176`, `#179`, `#180`, `#185`, `#186`, `#190`.
- **9. Offene Frage / Lücke:** Das Skript [`scripts/ops/shadow_persistent_backup.py`](../../../scripts/ops/shadow_persistent_backup.py) (produktiv auf Node 1 unter `/srv/shadow/prod/backups/shadow_persistent_backup.py`) wurde vollständig in das lokale Git-Repository gespiegelt und per `py_compile` verifiziert.

---

### § 44.1 Lebenszyklus-Architektur: Entwicklung, CI-Gates & Produktion

Das Gesamtsystem SHADOW operiert über drei strikt entkoppelte Lebenszyklus-Zonen, um Seiteneffekte, Datenverlust und irrtümliche Mainnet-Interaktionen deterministisch auszuschließen:

```
+---------------------------------------------------------------------------------------------------+
| 1. ENTWICKLUNG (DEVELOPMENT)                                                                      |
|    - Workspace: C:/Users/User/Desktop/Shadow1 (Branch: feat/movy-01-06-integration)              |
|    - Toolchain: Python 3.12 (.venv), Rust 1.83+ (28 gebundene Crates + 28 Controller-Module)      |
|    - Lokale AST-/Paritäts-Indexer, GitOps-Guard, SonarQube Secrets Scanner, SQLite/DuckDB Mocking  |
+---------------------------------------------------------------------------------------------------+
                                                  │
                                                  ▼ (Validierte Übergabe / PR)
+---------------------------------------------------------------------------------------------------+
| 2. DEPLOYMENT & CI-GATES (GATE_AND_CI)                                                            |
|    - Worktree: C:/Users/User/Desktop/Shadow1-PKG28C-Uebergabe (0 dirty / 0 untracked)            |
|    - Gates: GitHub PR #3 / #2, GitLab MR !2 (6/6 Stages), Azure DevOps (shadowbug/shadow)        |
|    - CodeRabbit (.coderabbit.yaml), SonarQube (SHADOWBASAR_Shadow1)                              |
|    - Pre-Flight: check_index_source_parity.py, validate_capability_trace_index.py (RC=0)           |
+---------------------------------------------------------------------------------------------------+
                                                  │
                                                  ▼ (Freigabe + Rollout via IAP SSH)
+---------------------------------------------------------------------------------------------------+
| 3. PRODUKTION (PRODUCTION_GCP Frankfurt + EDGE_JETSON_GPU + LAN PC)                               |
|    - GCP Node 1: shadow-spot-control (34.179.242.246 / 12 vCPU / 112 GiB / 32 GiB SHM / nice 5)   |
|    - GCP Node 2: instance-20261210-151437 (35.234.72.132 / 8 vCPU / 64 GiB / Formal & Graph)     |
|    - Edge: Jetson Orin (or@192.168.178.36 / sm_87 / CUDA 13.2 / 8-Op GPU Leontief Prior Push)    |
|    - LAN: Ubuntu PC (ff@192.168.178.41 / Heavy Prover & Witness Worker, offline)                 |
|    - Backup: 15-Minuten WAL-Safe SQLite Mirror (6.365 Dateien / 78,07 MB auf 2 persistenten SSDs)  |
+---------------------------------------------------------------------------------------------------+
```

1. **Entwicklungs-Zone (`DEVELOPMENT`):**
   - Lokaler Windows-Workspace `C:/Users/User/Desktop/Shadow1` auf Branch `feat/movy-01-06-integration`.
   - Strikt lokale Werkzeugausführung: Python 3.12 Virtualenv (`.venv`), Rust-Workspace mit exakt 28 lokalen Crates und 28 Modulen in `rust_controller/src/` (`bound_local_crates_count() == 28`, `pub mod monitor;`).
   - Keine Live-Mainnet-Transaktionen (0 öffentliche Writes); Forks laufen ausschließlich als isolierte RocksDB-Simulationen.
   - Code- und Konfigurationsprüfungen vor jedem Git-Commit über `gitops_guard.py` und SonarQube Secrets Scanning.

2. **Deployment- & CI-Gate-Zone (`GATE_AND_CI`):**
   - Physisch isolierter Prüfbaum `C:/Users/User/Desktop/Shadow1-PKG28C-Uebergabe` (Commit `36eed4d`), garantiert 0 ungetrackte Dateien und 0 Arbeitsbaum-Drifts.
   - Verbindliche Qualitäts-Tore:
     * **GitLab CI/CD (`.gitlab-ci.yml`):** 6 von 6 Stufen (`pre-check`, `build`, `test`, `audit`, `security`, `release`).
     * **GitHub Pull Request:** PR `#3` (und Vorgänger `#2`) für saubere Code-Review-Trails.
     * **Azure DevOps:** Pipeline-Projekt `shadowbug/shadow` für externe Multi-OS-Builds.
     * **SonarQube & CodeRabbit:** Statische Code-Analyse (`SHADOWBASAR_Shadow1`) und KI-Review über `.coderabbit.yaml`.
     * **Automatische Paritäts-Wächter:** `check_index_source_parity.py` (357 Symbol-Dateien gegen HEAD `9b4ceaec`) und `validate_capability_trace_index.py` (17 Fähigkeiten, alle 8-Glieder-Ketten fehlerfrei, `RC=0`).

3. **Produktions-Zone (`PRODUCTION_GCP` Frankfurt + Edge + LAN):**
   - **GCP Node 1 (`shadow-spot-control`):** IP `34.179.242.246` (intern `10.156.0.4`), 12 vCPU / 112 GiB RAM, 32 GiB `/dev/shm`. Trägt den 10-Worker Multi-Role Movy-Cluster (`nice 5`), PARALLAX `:9002` (unpatched Fork, Checkpoint `341905794`), Port `:9005` (FREI), sowie den `rust_controller` (:9090 IPC, :9101 Prometheus).
   - **GCP Node 2 (`instance-20261210-151437`):** IP `35.234.72.132` (intern `10.156.0.2`), 8 vCPU / 64 GiB RAM, Ubuntu 24.04.5 LTS. Trägt den Formal Verifier (`sui-prover + Boogie`, `Z3 + cvc5`), Kùzu CPG AST Engine (78k AstNodes), Neo4j 5.26 (`:7687` Bolt / `:7474` HTTP), `Revela` Decompiler, `Skry Datalog`, `Knowdit` und PARALLAX `:9006` (patched Control Fork). Inter-VM VPC-Latenz < 1 ms.
   - **Edge Jetson Orin (`or@192.168.178.36`):** Asynchroner CUDA 13.2 Coprozessor für 8-Operator Sparse-Leontief Matrizen ($29.196$ CPG-Knoten, MRR $0.986957$, Receipt SHA-256 Validierung).
   - **LAN Prover PC (`ff@192.168.178.41`):** Entkoppelter LAN Heavy-Prover für Offline-Zeugen und rechenintensive Langzeitläufe.
   - **Archiv:** Historische Azure VM `40.90.237.97` ist deallokiert; Cosmos DB & Foundry IQ dienen als Offline-Archive.

---

### § 44.2 Vollständiger Architektur- & Komponentenbaum

```
+===================================================================================================+
|                                     PROJECT SHADOW v23.1 ARCHITEKTUR                               |
+===================================================================================================+
|  SUI MAINNET LIVE RPC / GRAPHQL (Read-Only) + PYTH HERMES (149B BCS PriceInfoObject)               |
+---------------------------------------------------------------------------------------------------+
                                                  │
                                                  ▼ (Hydrierung in RAM /dev/shm/shadow_ipc/env.bin)
+---------------------------------------------------------------------------------------------------+
| RUST CONTROLLER LAYER (28 gebundene Crates + 28 Controller-Module + pub mod monitor)               |
|  - Scheduler: Contextual UCB1, MAP-Elites 4D Grid, Prequential Hedge Calibrator                   |
|  - Gates: ValidationGate (8-Regel Phi-Filter), Gate A (DOF Snapshot), Gate B/C/D                   |
|  - IPC / SHM: /dev/shm/shadow_ipc/ (shadow_ipc_bus.sqlite3 WAL + Arrow Streams + SBF Priors)      |
+---------------------------------------------------------------------------------------------------+
            │                                             │                         │
            ▼                                             ▼                         ▼
+-----------------------+                    +-------------------------+  +-------------------------+
| 8+ ORTHOGONALE        |                    | 6 GRAPHEN &             |  | LEONTIEF & MATH         |
| FRAMEWORKS            |                    | SPEICHER-STORES         |  | CO-PROZESSOREN          |
+-----------------------+                    +-------------------------+  +-------------------------+
| 1. Movy v0.0.4        |                    | 1. Kùzu CPG AST Engine  |  | 1. Jetson Orin 8-Op     |
|    - 6x Fuzzing       |                    |    (189k Nodes/325k Edges| |    CUDA 13.2 GPU        |
|    - 2x TreeTracer    |                    |    kuzu_cpg.db Node 2   |  |    29.196 CPG-Knoten    |
|    - 1x Static-Anal.  |                    |    8 MB Projection SHM) |  |    MRR 0.986957         |
|    - 1x Trace-Tx      |                    | 2. Kùzu L2 Datalog      |  | 2. 4-Maps Quality Atlas |
| 2. sui-prover+Boogie  |                    |    (W1..W10, 948 KB     |  |    (Effort/Contagion)   |
| 3. Z3 + cvc5 Racer    |                    |    kuzu_l2_w1_w10.arrow)|  | 3. Fixed-Share Hedge    |
| 4. Skry Datalog       |                    | 3. Neo4j 5.26 Master    |  |    (Regime-Shift Schutz)|
| 5. MoveScanner        |                    |    (7.9k Nodes/894 Rels |  | 4. Contextual UCB1      |
| 6. Knowdit Engine     |                    |    03N90 Cartesian Fix) |  |    Bandit Arm Selector  |
| 7. Revela Decompiler  |                    | 4. DuckPGQ (shadow_pgq  |  | 5. 4D MAP-Elites Grid   |
| 8. PARALLAX Forks     |                    |    2.3 MB, Offline Sink)|  |    (Nischen-Coverage)   |
|    (:9002/:9006, :9005|                    | 5. SQLite IPC Bus (WAL  |  +-------------------------+
|    FREI fuer Fuzzing) |                    |    1.5 MB DB / 6.2M WAL)|
| [ItyFuzz: Break v6/v7]|                    | 6. Sophia-3, Cognee,    |
| [Belobog: EXCLUDED]   |                    |    PUMA (asi_arch 14.5M)|
+-----------------------+                    +-------------------------+
            │                                             │                         │
            └─────────────────────────────────────────────┼─────────────────────────┘
                                                          │
                                                          ▼
+---------------------------------------------------------------------------------------------------+
| PYTHON KOGNITION & WORKFLOW LAYER (38 Module in artifacts/system-index/PYTHON_WIRING_AUDIT.json)   |
|  - Kategorie A (12 Live Daemons / MCP / Controller): mcp_server, adk_canonical_pipeline,         |
|    anti_false_positive_validator, property_spec, jetson_shadow_daemon, cognee_ecl_feedback,      |
|    graphnosis_engine, kuzu_cpg_engine, puma_symbolic_engine, recovery_loop,                       |
|    sophia_episodic_memory, sync_unified_multi_graph.                                              |
|  - Kategorie B (16 CLI / Ops / Monitoring Skripte): anti_fp_gate, asi_arch_swarm, azure_paths etc.|
|  - Kategorie C (10 Prototypen / Offline): real_framework_runner, scheduler, z3_formal_prover etc. |
+---------------------------------------------------------------------------------------------------+
```

#### Mermaid-Architekturdiagramm (100% Syntax-Validiert, 0 HTML-Tags in Labels)

```mermaid
flowchart TD
    subgraph INGRESS["Ingress & Datenhydrierung"]
        SUI_NET["Sui Mainnet Public gRPC / GraphQL"]
        PYTH_HERMES["Pyth Hermes Oracle Service (149B BCS PriceInfo)"]
        HYDR_DAEMON["Online State Hydrator (sui_online_state_hydrator.py)"]
        SUI_NET --> HYDR_DAEMON
        PYTH_HERMES --> HYDR_DAEMON
    end

    subgraph NODE1["GCP Node 1: shadow-spot-control (34.179.242.246 / 12 vCPU / 112 GiB)"]
        SHM_BUS["/dev/shm/shadow_ipc/ (32 GiB RAM, env.bin, SQLite WAL, Arrow IPC)"]
        CTRL_CORE["rust_controller (28 gebundene Crates, Phi-Filter, UCB1, :9090)"]
        PROM_EXP["Prometheus Exporter (:9101)"]
        FORK_9002["PARALLAX Unpatched Fork (:9002, CP 341905794)"]
        PORT_9005["Port :9005 FREI (Fuzzing entkoppelt)"]

        subgraph MOVY_POOL["Movy v0.0.4 Multi-Role Cluster (10 Worker, nice 5)"]
            M_FUZZ["6x Fuzzing Worker (--flash-wrapper)"]
            M_TREE["2x TreeTracer Worker (--tree-tracer)"]
            M_STAT["1x Static Analysis Worker"]
            M_TX["1x Trace-Tx Replay Worker"]
        end

        HYDR_DAEMON -->|Streaming env.bin| SHM_BUS
        SHM_BUS --> MOVY_POOL
        CTRL_CORE -->|Dispatch & Prior Push| MOVY_POOL
        CTRL_CORE -->|Dry-Run PTB Verification| FORK_9002
        CTRL_CORE --> PROM_EXP
    end

    subgraph NODE2["GCP Node 2: instance-20261210-151437 (35.234.72.132 / 8 vCPU / 64 GiB)"]
        FORK_9006["PARALLAX Patched Fork (:9006 Control)"]
        FORMAL_BOX["Formal Verifier: sui-prover + Boogie + Z3/cvc5 SMT Racer"]
        DECOMP_BOX["Revela Decompiler + Skry Datalog + Knowdit"]
        KUZU_STORE["Kuzu CPG AST (78k AstNodes, 159 MB kuzu_cpg.db)"]
        NEO4J_STORE["Neo4j 5.26 Master (:7687 Bolt, Cartesian Fix)"]
        DUCK_SINK["DuckPGQ (shadow_pgq.duckdb 2.3 MB, Offline Sink)"]
    end

    subgraph EDGE_SUBSYSTEM["Edge & LAN Subsysteme"]
        JETSON_GPU["Jetson Orin (or@192.168.178.36, sm_87 CUDA 13.2, 8-Op Leontief)"]
        PC_PROVER["LAN Heavy Prover Worker (ff@192.168.178.41, Offline/Witness)"]
    end

    subgraph BACKUP_SUBSYSTEM["Persistentes SSD Mirror Backup (15-Minuten Timer)"]
        BKP_TIMER["shadow-persistent-backup.timer (active every 15 min)"]
        SSD_N1["Node 1 Persistent 200 GB SSD (/srv/shadow/prod/backups/live_state_mirror/)"]
        SSD_N2["Node 2 Persistent 242 GB SSD (/srv/shadow/backups/node1_spot_mirror/)"]
        BKP_TIMER -->|WAL-Safe sqlite3 .backup| SSD_N1
        BKP_TIMER -->|Inter-VM SCP Sync| SSD_N2
    end

    NODE1 <-->|Frankfurt Inter-VM VPC Tunnel lt 1ms| NODE2
    FORK_9006 -.->|Patched Control D_unpatched != D_patched| CTRL_CORE
    FORMAL_BOX -.->|SAT Witnesses & Proofs| SHM_BUS
    KUZU_STORE -.->|kuzu_cpg_projection.arrow 8 MB| SHM_BUS
    KUZU_STORE <-->|Dual-Graph Sync :7687| NEO4J_STORE
    DECOMP_BOX -.->|Datalog Facts & Decompiled Source| KUZU_STORE

    JETSON_GPU -.->|Async Receipt SHA-256 leontief_atlas_priors.sbf| SHM_BUS
    PC_PROVER -.->|Offline SMT Witnesses| CTRL_CORE
    SHM_BUS -.->|Snapshot Mirroring| BKP_TIMER
```

---

### § 44.3 8-Glieder-Matrix, Entkopplungs-Audit & Reale Tuning-Punkte

Jede Komponente in SHADOW schließt ausnahmslos die kanonische 8-Glieder-Kette (`Quelle -> Caller -> Eingabe -> Verarbeitung -> Ausgabe -> Writer -> Leser -> Nächste Entscheidung`), um lose Enden oder blinde Mocks auszuschließen.

#### 1. 8-Glieder-Matrix aller Frameworks & Graphen

| Komponente | 1. Quelle | 2. Caller | 3. Eingabe | 4. Verarbeitung | 5. Ausgabe | 6. Writer | 7. Leser | 8. Nächste Entscheidung |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Movy v0.0.4** | On-Chain Checkpoint + env.bin | `vm_execution_bridge.rs` | BCS Targets, Pool Objects, Pyth 149B | Fuzzing, TreeTracer, Static, Trace-Tx | Crash Traces, Execution Seeds | Movy Subprocess | `result_schema.rs` / `cognee` | UCB1 Reward; Promotion zu E1/E2_TECH |
| **sui-prover + Boogie** | Move 2024 Packages | `prover_smt.rs` | MSL Invarianten, AST Bytecode | VC-Generierung, Boogie `.bpl` | `.bpl` Model, Counterexamples | Adapter CLI | `validation_gate.rs` | Beweis bestätigt / Gegenbeispiel an Movy |
| **Z3 + cvc5 SMT Racer** | Bytecode SMT Queue | `real_dual_solver_smt_racer.py` | QF_BV256 Bitvektor-Formeln | DPLL(T) CDCL Bit-Blasting Race | `sat` + Model / `unsat` / `unknown` | stdout / JSON | `prover_smt.rs` | `sat` -> konkreter PTB Seed; `unsat` -> Proof |
| **Skry Datalog** | Move AST & Callgraphs | `knowdit_rex_ityfuzz_engine.py` | Move Quellcode, Datalog Regeln | Soufflé Datalog Deduktion | Violation Tuples (`.csv`/`.tsv`) | Datalog Pipe | `kuzu_cpg_engine.py` | W1..W10 Relationen; Prioritäts-Targets |
| **MoveScanner / Knowdit** | Move Packages / Bytecode | `framework_adapters.rs` | Quellmodule, AST Tokens | Pattern Matching, Semantik-Graph | JSON Issue Marker (CAP-01..) | File Sink | `mission_filter.rs` | E1 Kandidaten-Signal; fokussiert Prover |
| **Revela Decompiler** | On-Chain `.mv` Bytecode | `shadow-adapter-decompiler` | Kompilierte Move-Binaries | Stack-to-Register Dekompilierung | Move Quellcode, Version Diff | Disk Cache | `invariant_synthesizer.rs` | V1->V2 Upgrade Skew Erkennung |
| **PARALLAX sui-fork-real** | RocksDB Checkpoint | `parallax_fork.rs` | Unsignierte BCS PTB V1 | Tonic gRPC DryRun (:9002/:9006) | Gas, Mutated Objects, Aborts | Fork Service | `validation_gate.rs` | Patched Control Vergleich -> E2/E3 |
| **Kùzu CPG (`kuzu_cpg.db`)** | tree-sitter-move | `kuzu_cpg_engine.py` | Move CST, Call-Trees | AST Graph (189k Nodes / 325k Edges) | `kuzu_cpg_projection.arrow` (8 MB) | Python Engine | `rust_controller` (`kuzu_cache.rs`)| Reachability & AST Hops in UCB1 |
| **Kùzu L2 (`kuzu_db`)** | Skry / Soufflé Datalog | `generate_rich_kuzu_l2_arrow.py`| W1..W10 Relationen | Arrow IPC Tabellarisierung | `kuzu_l2_w1_w10.arrow` (948 KB) | Offline Batch | `rust_controller` (`kuzu_cache.rs`)| Seed Hints (`hints=7`) für Mission-Filter |
| **Neo4j 5.26 Master** | Multi-Protokoll Intake | `sync_unified_multi_graph.py` | Protocol Graphs (7.9k Nodes) | Bolt Cypher (03N90 Cartesian Fix) | Graph Updates & Visit Counts | Sophia / Rust | Controller Loop | Steuerung von Multi-Hop Kombinationen |
| **DuckPGQ Sink** | Move CPG / AST | `sync_unified_multi_graph.py` | SQL Property Graphs | Analytical Query Sinks | `shadow_pgq.duckdb` (2.3 MB) | Batch Script | Inactive in RT | Offline Analyse (keine RT-Latenz) |
| **SQLite IPC Bus** | Controller & Worker Daemons | `shadow_rust_controller` | 8 STRICT WAL Tabellen | IPC Message Passing & Sync | WAL Commits | Multi-Process | Telemetry / Overwatch | Task Dispatch & Validation Queue |
| **Sophia / Cognee / PUMA** | Runtime Execution Events | `sophia_episodic_memory.py` | Anti-Loop Episoden, Rules | Episodische Traces, Meta-Regeln | `asi_arch_memory.db` (14.5 MB) | Memory Writer | Bandit Scheduler | Negative Penalties / UCB Rewards |

#### 2. Reale Tuning-Punkte & Entkopplungs-Audit

1. **`mission_filter.rs:2279-2281` Arrow String-Buffer Bug (38-Col Schema):**
   - *Problem*: Der Jetson CUDA-Pipeline-Export generierte `leontief_atlas_priors.arrow` mit 38 Spalten (vollständiges Forschungsschema inklusive String-Spalten `target_key`, `protocol_slug`, `snapshot_sha256` etc.). Der handgeschriebene Arrow-IPC-Parser in `rust_controller/src/mission_filter.rs` implementierte unbekannte Spalten fälschlicherweise als `_ => { buf_idx += 2; }`. In der Arrow-IPC-Spezifikation erfordern Utf8/String-Spalten jedoch **3 Puffer** (Validity Bitmap, Offsets, UTF-8 Daten). Dies führte zu einem Versatz des Puffer-Index (`buf_idx`) und einem Parser-Fehler.
   - *Verhalten*: Der Controller griff vorschriftsmäßig auf den Fail-Closed-Mechanismus zurück (`return None`), verwarf die fehlerhafte Arrow-Datei und aktivierte nahtlos den Fallback auf `/dev/shm/shadow_ipc/leontief_atlas_priors.sbf` (196 Einträge, 41-Byte Records mit `SBF_END1` Trailer). Der lokale SBF-Fallback parst mit 0 Fehlern und stellt die Leontief-Priors stabil bereit.
2. **`node2_kuzu_l2_w1_w10.arrow` (22 MiB) vs. lokale `kuzu_l2_w1_w10.arrow` (948 KiB):**
   - *Audit-Befund*: Auf Node 1 existieren im SHM sowohl die schlanke lokale Datei `kuzu_l2_w1_w10.arrow` (948 KiB) als auch das 22 MiB schwere Node-2-Spiegelbild. Der Controller liest via `DEFAULT_KUZU_SHM_ARROW_PATH` explizit die 948 KiB Datei (`[KuzuCache] outcome=FreshIndex hints=7 source=shm_arrow:/dev/shm/shadow_ipc/kuzu_l2_w1_w10.arrow`). Die 22 MiB Datei wird nicht im Controller-Hot-Path geladen und verursacht keinen Flaschenhals.
3. **Scoped Aufrufe für `skry`, `sui-prover` und `movy_l0_l9`:**
   - *`skry` Timeout (vorher >60s)*: Das ungescopte Scannen von Verzeichnissen mit 187 Dateien führte zu Stalls an unvollständigen externen Typ-Prompts. Durch gezielten Dateiaufruf (`skry sources/acl.move -o json`) schließt der Scan in **0,257 Sekunden** sauber mit Exit 0 ab.
   - *`sui-prover + boogie` Timeout (vorher >45s)*: Das ungescopte Generieren über alle 18 Standard-Bibliotheks-Module überstieg das Zeitlimit. Durch Modul-Scoping (`sui-prover --path ... --modules ascii --generate-only -t 15`) schließt der Lauf in **1,889 Sekunden** sauber ab.
   - *`movy_l0_l9` 10-Stufen-Pipeline*: Der vollständige Zyklus von L0 bis L9 benötigt 120–180 Sekunden. Im synchronen 75s Healthcheck führt dies zu Timeouts. Die Ausführung wird entkoppelt als persistenter Hintergrund-Daemon (`--daemon --interval 300`) betrieben.

---

### § 44.4 Persistentes Festplatten-Backup & Spot-VM-Resilienz ("Festplatte kopieren")

GCP Spot-Instanzen können jederzeit präemptiert werden. Um den gesamten Forschungs- und Verifikationsstand dauerhaft zu sichern, wurde ein duales Backup-System auf persistenten SSDs implementiert.

#### 1. Inventar der persistenten GCP SSDs (`pd-ssd`)
- **GCP Node 1 (`project-6edb9a2f-24f9-4dec-a8c`, `europe-west3-a`):**
  * `shadow-spot-control`: 50 GB pd-ssd (Root-Disk `/dev/sda1` 48 GB, 12 GB belegt, 36 GB frei).
  * `shadow-spot-data`: **200 GB pd-ssd** (Zusatz-SSD montiert unter `/srv/shadow` auf `/dev/sdb`, 196 GB, 35 GB belegt, 152 GB frei). Übersteht jede VM-Präemption unbeschadet!
- **GCP Node 2 (`shadow1-517117`, `europe-west3-b`):**
  * `instance-20261210-151437`: **250 GB pd-ssd** (Root- und Daten-SSD `/dev/sda1` 242 GB, 12 GB belegt, 230 GB frei).

#### 2. Automatisierter 15-Minuten Snapshot- & Spiegelungsdienst
- **Service & Timer:** Systemd Unit `shadow-persistent-backup.timer` triggert alle 15 Minuten den Oneshot-Service `shadow-persistent-backup.service`.
- **WAL-sicherer SQLite Backup-Mechanismus:** Anstelle roher Datei-Kopien (die bei aktiven Schreibern korrupt werden) verwendet [`scripts/ops/shadow_persistent_backup.py`](../../../scripts/ops/shadow_persistent_backup.py) (produktiv auf Node 1 unter `/srv/shadow/prod/backups/shadow_persistent_backup.py`) die offizielle Python `sqlite3.Connection.backup()` API auf `shadow_ipc_bus.sqlite3` und `asi_arch_memory.db` (*im lokalen Entwicklungsbaum unter `scripts/ops/shadow_persistent_backup.py` gespiegelt und verifiziert*).
- **Verifizierter Spiegel-Nachweis (Stand 2026-12-11):**
  * **Spiegel 1 (Node 1 200 GB SSD `/srv/shadow/prod/backups/live_state_mirror/`):** **6.365 Dateien**, **78,07 MB** (91 MB auf Disk).
  * **Spiegel 2 (Node 2 242 GB SSD `User@35.234.72.132:/srv/shadow/backups/node1_spot_mirror/`):** **6.365 Dateien**, **78,07 MB** (91 MB auf Disk).
  * Beide Spiegelungen verifizieren mit Exit-Code 0 (`status=0/SUCCESS`, Laufzeit 1,63s).

#### 3. Offizielle GCP Disk-Snapshot Befehle (Manuelle Sicherung bei Bedarf)
```bash
# Node 1 Root-Disk Snapshot:
gcloud compute disks snapshot shadow-spot-control \
    --zone=europe-west3-a \
    --project=project-6edb9a2f-24f9-4dec-a8c \
    --snapshot-names=shadow-spot-control-snap-$(date +%Y%m%d%H%M%S)

# Node 1 200GB Persistente Daten-SSD Snapshot:
gcloud compute disks snapshot shadow-spot-data \
    --zone=europe-west3-a \
    --project=project-6edb9a2f-24f9-4dec-a8c \
    --snapshot-names=shadow-spot-data-snap-$(date +%Y%m%d%H%M%S)

# Node 2 Verifier SSD Snapshot:
gcloud compute disks snapshot instance-20261210-151437 \
    --zone=europe-west3-b \
    --project=shadow1-517117 \
    --snapshot-names=node2-verifier-snap-$(date +%Y%m%d%H%M%S)
```

---

### § 44.5 Ehrlicher Live-Fundstand (`E1` / `E2` / `E3`) ohne Mocks & Hype

Alle Ergebnisse aus den Live-Läufen auf Node 1 und Node 2 werden strikt nach wissenschaftlicher Evidenz klassifiziert:

| Evidenz-Stufe | Werkzeug / Quelle | Funde & Artefakte | Reale forensische Bewertung | Mutierte Objekte / Ökonomischer Ertrag |
| :--- | :--- | :--- | :--- | :--- |
| **E1** | Node 1 `skry` Datalog Gate | 168 Regelverletzungen (154 unikate Items) über 17 DeFi-Targets | Statische/symbolische Datalog-Treffer (`orphan-event`, `generic-type-mismatch`, `tainted-state-modification`). | Reine statische Analyse. Keine On-Chain-Mutation. **$0.00**. |
| **E1** | Node 2 `move-scanner` | 831 Pattern-Matches in `cetus_clmm` | Textuelle Mustersuche über 70 Move-Dateien (`MATH-05`, `ARITH-03`, `FLASH-05`). | Statisches Mustersignal. Keine Ausführung. **$0.00**. |
| **E1** | Node 1/2 Dual Solvers | 15.169 geerdete SAT-Zeugen | 10.746 Z3 SAT, 15.169 cvc5 SAT für `cetus`, `scallop`, `pyth`. | Formale mathematische Erfüllbarkeit. Keine Transaktionsausführung. **$0.00**. |
| **E1** | Node 1 `ipc_validation_queue`| 4 PENDING Queue-Zeilen | 1.925 UNPROVEN Zeilen, 4 PENDING für Zweitprüfung. | Warten auf orthogonale Zweit-Verifikation. **$0.00**. |
| **E2** | Node 1 PARALLAX :9002 | `tick_math::tick_math::max_sqrt_price` | `PROP_DYN_CETUS_POOL_188-725`. Erfolgreich simuliert. | **Read-Only Constant Getter**. Mutierte Objekte: **0**. State-Mutation: **KEINE**. Ertrag: **$0.00**. |
| **E2** | Node 1 PARALLAX :9002 | `error::error::oracle_price_not_found_error` | `PROP_DYN_SCALLOP_BORROW_378-427`. Erfolgreich simuliert. | **Read-Only Error Constant Constructor**. Mutierte Objekte: **0**. State-Mutation: **KEINE**. Ertrag: **$0.00**. |
| **E2** | Node 1 PARALLAX :9002 | `governance_action::new_set_fee_recipient` | `PROP_DYN_PYTH_PRICE_INFO_368-418`. Erfolgreich simuliert. | **In-Memory Struct Constructor**. Mutierte Objekte: **0**. State-Mutation: **KEINE**. Ertrag: **$0.00**. |
| **E3** | Beide Knoten | **EXAKT 0 ITEMS (`E3 = 0`)** | PARALLAX Summary: 30 simuliert, 3 erfolgreich (reine Getter oben), **0 E3-fähig**. | **Es existiert kein Exploit, der Vermögenswerte entzieht oder Mainnet-Zustand differentiell mutiert.** |

- **Movy Crashes Triage:** 28 Crash-Verzeichnisse enthalten 4.556 Testcase Seeds (z. B. `kriya`, `cetus_clmm`, `bluefin`). Die detaillierte Inspektion belegt: Es handelt sich um reguläre Move VM Transaktions-Aborts (`map: {}`, `executions: 0`) und Fuzzer-Rejection-Seeds, **keine** nativen Speicherfehler oder Sicherheitslecks.
- **ASI Arch Memory DB (`/srv/shadow/prod/data/memory/asi_arch_memory.db`, 14,5 MB):** Vollständig verifiziert mit 3.185 `verified_findings_v4` Zeilen, 6.099 `sophia_episodes`, 20.638 `cognee_telemetry_events` und 14.755 `strategy_bandit_history` Zeilen.

---

### § 44.6 Schutzgesetze, F-27/F-28 & 1-Writer-Disziplin

1. **Erhalt der Crate- und Modul-Invarianten (`F-27` / `F-28`):**
   - Exakt 28 lokale Crates im Workspace gebunden (`bound_local_crates_count() == 28`).
   - Exakt 28 Controller-Module in `rust_controller/src/` plus unberührtes `pub mod monitor;`.
   - Strikt 0 Datenbank-Resets (`kuzu_cpg.db`, `kuzu_db`, `asi_arch_memory.db`, Neo4j 5.26).
2. **Swarm-Schutzgesetz:**
   - **NIEMALS `swarm(action="kill")` aufrufen:** Alle Agenten verbleiben dauerhaft im Ruhezustand (`waiting`, 0 Tokenverbrauch).
3. **Disjunkte 1-Writer-Disziplin:**
   - Klare Datei- und Rollengrenzen verhindern Schreib-Kollisionen zwischen Kognition, Ausführung und Dokumentation.

---

### § 44.7 Neueste Ausführungs-Upgrades & Tiefen-Audit: Math-Modelle, Framework-Wiring & Graphen

Im Rahmen von v23.1 / PKG-125 (Commits `531277f3`, `dd9ab561`, `d25f74ac`) wurden zentrale Leistungsbremsen und Port-Konflikte im Live-System gelöst. Gleichzeitig legt dieser Abschnitt schonungslos offen, welche mathematischen Modelle, Framework-Verdrahtungen und Graphen-Speicher aktuell noch unvollständig, entkoppelt oder asymmetrisch verteilt sind.

#### 1. Neueste Ausführungs-Upgrades (Stand 2026-12-11)
- **Movy-Entdrosselung auf 12 vCPUs / 112 GiB RAM (Commit `531277f3`):**
  * `SHADOW_MAX_MOVY_WORKERS=12` skaliert den Orchestrator auf Node 1 (`scripts/movy_dual_solver_sync_orchestrator.py`).
  * Child-Prozess-Supervision vererbt Umgebungsvariablen entdrosselt an Subprozesse; Multi-Role-Ausführung (Fuzzing, Concolic Replay, Static Analysis, Trace-Tx) schöpft die 112 GiB RAM voll aus (26/26 PASS in `tests/test_movy_process_supervision.py`).
- **Movy- & PARALLAX-Port-Entkopplung (Commit `dd9ab561`):**
  * Port `:9002` bedient den unpatched Checkpoint (341905794) auf Node 1.
  * Port `:9005` ist strikt entkoppelt und freigehalten (keine Kollisionen mehr zwischen Movy und Parallax-Simulatoren).
  * Port `:9006` bedient Node 2 (Patched Negative Control).
  * `framework_adapters.rs:1469-1478` und `scripts/movy_dual_solver_sync_orchestrator.py:479` priorisieren `SHADOW_PARALLAX_RPC` bzw. `SHADOW_UNPATCHED_FORK_URL` vor dem internen Fallback.
- **Befunde aus dem Movy/Skry/Pyth-Audit:**
  * *Movy Ports:* Movy ist ein reiner Fuzzing-Client und bindet selbst keine TCP-Sockets. `scripts/pyth_price_info_reader.py:74-82` erzwang früher fälschlich Port `:9005` (ValueError bei `:9002`), was nun behoben ist.
  * *Pyth Hermes VAA:* `movy-fuzz/src/flash.rs` verlangt für `--pyth-vaa-prefix` mindestens 64 Bytes (128 Hex-Zeichen). Platzhalter-Strings ("hermes_latest" in `property_spec.rs:342`) werden verworfen. Offline ohne `SHADOW_PYTH_VAA_HEX` fehlen Orakel-Preise.
  * *Movy gRPC/GraphQL & Offline-Bypass:* `--rpc` steuert gRPC (Default fullnode.mainnet.sui.io; muss auf `:9002` zeigen). GraphQL ist hardcoded auf Mysten. Die Datei `/dev/shm/shadow/hydrated_master_snapshot/env.bin` überbrückt WAN-Abhängigkeiten vollständig.
  * *Skry:* Analysiert Move-Quelltexte direkt via Tree-Sitter (ohne Move-Compiler/Bytecode/RPC). Erfordert `--no-llm` / `SKRY_NO_LLM=1`, um EOF-Hänger zu vermeiden.
- **Nicht-monetäre E2/E3 SQL-Ready-Qualifikation (Commit `d25f74ac`):**
  * Beseitigung der künstlichen `> $100` Schranke für rein technische Zero-Days ($0 Delta, TVL Freeze, DoS/Deadlock, Auth/UpgradeCap Bypass, unpatched_profit_usd <= 0.0) in `rust_controller/src/main.rs:215-225` (`aggregate_framework_validation`).
  * `is_sql_e2_ready(...)` schützt MoveAborts und Freezes vor ungerechtfertigtem Downgrade zu UNPROVEN.
  * Verifiziert mit 31/31 PASS in `rust_controller/tests/pkg125_non_monetary_e2_sql_ready_regression.rs`.
- **Kùzu 117-GB Bloat Lesson & Storage-Separation:**
  * Ursache des historischen Plattenplatzüberlaufs auf Node 1: 166.000 unkompaktierte `CogneeFeedbackNode` Schreibvorgänge in Kùzu.
  * Lösung: Kognitive Feedback-Events werden strikt in SQLite (`asi_arch_memory.db`) geführt.
  * Knotenteilung: Kanonische `kuzu_cpg.db` (189k Nodes / 325k Edges) läuft auf Node 2; Node 1 arbeitet mit optimierten Arrow-Projektionen (`node2_kuzu_l2_w1_w10.arrow`, 22 MiB vs. 948 KiB lokal).
- **`CapabilityGuard` & Struct-Filter im PTB-Builder (`parallax_fork.rs`, `storage_router.rs`, Commit `10de39b5`):**
  * `CapabilityGuard` schließt nicht aufrufbare Move-Structs (`SUI`, `Pool`, `GlobalConfig`) vor der PTB-Synthese fail-closed aus und verhindert `FunctionNotFound`.
  * Schützt Capabilities (`&AdminCap`, `&mut Market`) vor `InvalidUsageOfPureArg` (müssen als Owned Object übergeben werden).
  * Bereinigt historische 4.515 UNPROVEN Queue-Einträge geordnet als `NON_CALLABLE_STRUCT` (9/9 PASS in `cargo test --lib parallax_fork`).
- **Movy Z3 Rlimit/Timeout-Entdrosselung & WAN-GraphQL-Bypass (`solver.rs`, `orchestrator.py`):**
  * Konfigurierbare Z3 Solver-Timeouts (`SHADOW_MOVY_SOLVER_TIMEOUT_MS=1000`, `SHADOW_MOVY_SOLVER_COMPLEX_TIMEOUT_MS=3500`) und deterministisches Rlimit (`SHADOW_MOVY_Z3_RLIMIT=12000000`) in `movy-fuzz/src/solver.rs`.
  * Explizite Übergabe von `--epoch` und `--epoch-ms` neben `--checkpoint` eliminiert blockierende WAN-GraphQL-Calls in `utils.rs:68-105`.
  * Orthogonale Frameworks auf bis zu 12 Worker entdrosselt (`SHADOW_MAX_ORTHOGONAL_WORKERS=12`, Timeout 60s in `movy_dual_solver_sync_orchestrator.py`).
  * Pyth Hermes Live-Ingestion mit `HERMES_API_KEY` (Bearer Auth) und Sui GraphQL Telemetrie (`https://graphql.mainnet.sui.io/graphql`, Epoch 1338, 100 MIST Referenzpreis).

#### 2. Detaillierte Lückenanalyse: Was an Modellen, Wiring und Graphen fehlt

##### A. Mathematische Modelle
1. **Woodbury Rank-1 Matrix Inverses:**
   - *Status:* In Python (`src/sui_audit_workflow/nonlinear_graph_engine.py`, `edge_memory/sync_unified_multi_graph.py`) implementiert.
   - *Lücke:* In Rust (`rust_controller/`) **vollständig abwesend** (0 Vorkommen). `crates/graph-projection/src/lib.rs` bietet lediglich `CsrMatrixF64::matvec`. Schnelle dynamische Rang-1 Matrixinversionen bei Graph-Mutationen existieren im Rust-Controller nicht nativ.
2. **Tropisches Max-Plus Algebra $( \max, + )$:**
   - *Status:* In Python (`nonlinear_graph_engine.py`) als algebraisches Modul implementiert.
   - *Lücke:* In Rust existiert `max_plus` lediglich als Tabellen-String im Arrow-Schema, nicht als aktive Berechnungs-Engine im Scheduler.
3. **Prequential Hedge Calibrator Schleifen-Entkopplung:**
   - *Status:* `PrequentialHedgeCalibrator` ist in `crates/scheduler/src/lib.rs` definiert und wird in `rust_controller/src/search_planner.rs:222-224` lokal aufgerufen.
   - *Lücke:* Der Rückgabewert wird lokal verworfen (`let _weights = hedge.update(...)`). Die Gewichte werden **nicht** persistent über Iterationen in `main.rs` rückgekoppelt, sodass die adaptiven Hedge-Priors zwischen Zyklen verloren gehen.
4. **Jetson CUDA 13.2 Echtzeit-Kopplung:**
   - *Status:* Jetson Nano/Orin führt `run_jetson_29k_cpg_warp_leontief.py` alle 5 Minuten per Systemd-Timer aus und erzeugt kryptografische Receipts.
   - *Lücke:* Der Rust-Controller bindet CUDA nicht direkt per `cudarc` ein, sondern liest offline Receipts oder fällt auf CPU-SBF (`leontief_atlas_priors.sbf`) zurück.
5. **Arrow 38-Col vs. SBF Streaming:**
   - *Status:* Das 38-Spalten Arrow-Format scheiterte in `mission_filter.rs:2279-2281` an variablen String-Arrays (3 Buffer nötig).
   - *Lücke:* Der Controller läuft stabil über den Fail-Closed `.sbf` Fallback (196 Records, 41 Bytes), die vollständige Arrow-IPC-Pipeline ist im Rust-Parser umgangen.

##### B. Framework-Verdrahtung & Funktionen
1. **`sui-prover` Flag-Unterdeckung:**
   - *Status:* 24 von 31 Prover-Flags sind ungenutzt (`--functions`, `--explain`, `--split-paths`).
   - *Lücke:* Vollständige Paketanalyse schlägt mit Timeout (> 45s) fehl; Prover funktioniert stabil nur bei striktem Modul-Scoping (`--modules ascii`).
2. **Movy Seed-Feedback-Schleife:**
   - *Status:* SMT SAT-Zeugen aus `real_dual_solver_smt_racer.py` (`solver_witnesses.json`) werden generiert.
   - *Lücke:* Die dynamische Live-Injektion in laufende Movy Worker Ringbuffer erfordert Neustart-/Dateiprüfzyklen statt lock-free IPC Ringpuffer.
3. **Revela V1 -> V2 Upgrade Differ:**
   - *Status:* Bytecode-Dekompilierung funktioniert zuverlässig.
   - *Lücke:* Die automatische Erkennung unversionierter Mutationen an Shared Objects (`W2_VERSION_SKEW`) läuft über Offline-Skripte statt über die Online-`ipc_validation_queue`.
4. **Statische-zu-Formale Promotion:**
   - *Status:* Skry (168 Violations) und MoveScanner (831 Treffer) liefern Signale.
   - *Lücke:* Die automatische Echtzeit-Synthese von MSL-Spezifikationen für `sui-prover` im selben Controller-Zyklus ist noch nicht geschlossen.

##### C. Graphen- & Speicher-Architektur
1. **DuckPGQ Fehlen im Rust Controller:**
   - *Status:* DuckPGQ wird nur in Python (`edge_memory/live_graph_analytics_and_sheaf_mutator.py`) genutzt.
   - *Lücke:* `rust_controller/` hat keinerlei native C-Bindings zu DuckDB/DuckPGQ.
2. **Kùzu CPG Asymmetrie Node 1 vs. Node 2:**
   - *Status:* Kanonische CPG-Datenbank (189k Nodes / 325k Edges) liegt auf Node 2; Node 1 operiert via Arrow-Projektion (`node2_kuzu_l2_w1_w10.arrow`, 22 MiB).
   - *Lücke:* Keine bidirektionale synchrone CPG-Mutation in Echtzeit zwischen den Knoten.
3. **Neo4j 5.26 Live-Sync:**
   - *Status:* Neo4j läuft stabil auf Node 2 (:7474/:7687).
   - *Lücke:* Synchronisation erfolgt periodisch via Python (`sync_unified_multi_graph.py`), nicht als transaktionaler Write-Through-Cache.


### § 44.8 v23.2 4-Node Live Topology & Supersession (Stand 2026-12-13)

Dieser Nachtrag auf Commit `45198926` **löst die historischen Knotenstände in `CAP38–CAP44`** (`40.90.237.97`, `shadow-spot-control` in `project-6edb9a2f-24f9-4dec-a8c`, `instance-20261210-151437` in `shadow1-517117` -> `SUSPENDED_HISTORICAL`) durch die verifizierte **v23.2 4-Knoten-Live-Topologie** ab:

1. **Azure Heavy Node:** `shadow-azure-worker` (`20.55.83.42`, `rg-ersinb-6722`, `eastus`, `Standard_E8ds_v4`, 8 vCPU / 64 GiB RAM / 295 GB NVMe, `4/4` systemd-Units aktiv, Controller `sha256: 501bee61...`, Movy `sha256: c6f7cff4...`).
2. **GCP POC Primary Node:** `shadow-spot-recovery` (`cs-poc-ztew0bop6s0tpsplajemt7d`, `europe-west3-a`, `n2-custom-12-114688-ext`, 12 vCPU / 112 GiB RAM / 200 GB `/srv/shadow`, Cloud NAT `shadow-poc-nat`, `4/4` ungedrosselte systemd-Units aktiv, Controller `sha256: 1356c367...`, SSH-Bridge zu Azure `20.55.83.42` verifiziert).
3. **GCP Secondary Worker:** `shadow-gcp-worker` (`groovy-camera-517513-i1`, `europe-west3-b`, `n2-highmem-8`, 8 vCPU / 64 GiB RAM, Cloud NAT `shadow-nat`).
4. **Edge Jetson Orin:** `192.168.178.36` (CUDA 13.2 8-Op cuSPARSE, `196` Priors CP `341905794` nach Azure synchronisiert).
5. **Verifizierte Laufzeit- & Math-Abschlüsse:** `19` gepatchte `--flash-wrapper` Movy-Worker (`sha256: 79052ce3...`), geseedete `:9002/:9006` Pyth `149B` BCS, `37,522`-AstNode Kùzu CPG, `14,482`-Row Kùzu L2 Arrow, Neo4j 5.26 (`neo4j_updated=true`), Sophia `5,438+`, Elastic Cloud POC (`10,314` Docs, `orders/26aadfd0-f776-4f0e-9251-8ada75c022b3`), sowie Woodbury Rank-1, Max-Plus, `PrequentialHedge`, Atlas Version-Interval und In-VM Leontief.

```mermaid
flowchart TD
    Jetson["Jetson Orin 192.168.178.36 (196 Priors CP 341905794)"] -->|"Sync"| Azure["shadow-azure-worker 20.55.83.42 (64 GiB, 4/4 Units)"]
    Azure <-->|"SSH Bridge"| GcpPoc["shadow-spot-recovery (112 GiB, shadow-poc-nat, 4/4 Units)"]
    GcpPoc -->|"Offload"| GcpSec["shadow-gcp-worker (64 GiB, shadow-nat)"]
    Azure -->|"19 Patched Movy Workers (79052ce3)"| Forks["PARALLAX :9002/:9006 Pyth 149B BCS"]
    Forks -->|"37,522 AstNodes / 14,482 L2 Rows"| Stores["Kuzu CPG/L2 + Neo4j 5.26 + Sophia 5,438+"]
    Stores -->|"Woodbury Rank-1, Max-Plus, PrequentialHedge, Atlas, In-VM Leontief"| Elastic["Elastic Cloud POC (10,314 Docs)"]
```

### § 44.9 PKG-126 / v23.3 Wave-1 Closure (`f1ccc6cb`, Stand 2026-12-13)

Auf Commit `f1ccc6cb` sind `10/10` Movy-Subcommands, die `-t/--trace`-CLI-Korrektur, `exit=2`/`exit=101`-Fixes, `10` verdrahtete `crates_movy_adapted`-Aufrufer, `W2_VERSION_SKEW`, Eisenberg-Noe & Supra-DIIM sowie der Mermaid-Linter (`tests/test_mermaid_docs_lint.py`) verifiziert (`132/132` Rust-Lib-Tests, `10/10` `graph-projection`, `4/4` Movy-Subcommand-Tests, `gitops_guard.py` 28 Crates OK). Offene externe/Infrastruktur-Punkte aus dem 9-Punkte-Cross-Board-Audit (DuckDB-C-Bindings, lock-freier Seed-Ringbuffer, Same-Cycle-MSL-Synthese, `.mv`-SMT-Lifter, `sui-prover >45s`-Vollpaket, `ReX`/`cvlm`/Windows-`sui`-CLI/`movy-aptos`-Stub, bidirektionale Kùzu/Neo4j-Write-Through-Sync) bleiben ehrlich getrennt.

```mermaid
flowchart TD
    F1["f1ccc6cb Wave 1"] --> M["Movy 10/10 + -t/--trace + exit 2/101"]
    F1 --> C["10 crates_movy_adapted + W2_VERSION_SKEW"]
    F1 --> R["Eisenberg-Noe + Supra-DIIM + Mermaid Linter"]
```


### § 44.10 PKG-128 / SHADOW v25.0: Dual-Azure Spot-SSD, 9-DB-Memory, Foundry IQ & OpenClaw-Nodes (2026-12-20)

- **Node 1 (`shadow-azure-primary`, `20.91.202.61`):** `swedencentral`, Spot-Priority (`evictionPolicy=Deallocate`), entkoppelte Managed SSDs (`deleteOption=Detach`: `128 GB` Boot + `256 GB` `/srv/shadow` mit GCP-Image `033d4688...` & `resize2fs` + `256 GB` `/mnt/shadow-expansion`), `SHADOW_NODE_ROLE=azure_primary_multirole` (10 Movy-Subcommands inkl. `6x sui fuzz` + 9 Non-Fuzz, PARALLAX `:9002`, Pyth `149B`).
- **Node 2 (`gcp-spot-recovery`, `48.217.232.252`):** `eastus`, `Standard_E8ds_v4` (`8 vCPU / 64 GiB`), `SHADOW_NODE_ROLE=azure_heavy_verifier` (`0x movy sui fuzz`, 9 Non-Fuzz-Movy-Subcommands, Revela `625+` & `W2_VERSION_SKEW`, Skry `37`, MoveScanner `6-IR`, Knowdit->Neo4j `:7687`, `4x sui-prover`/Boogie/Z3/cvc5, PARALLAX `:9002/:9006`).
- **Node 3 (`Jetson Orin`, `or@192.168.178.36`):** CUDA 13.2 8-Operator Leontief + UCB1 Push.
- **Node 4 (`Netzwerk-PC`, `ff@192.168.178.41`):** Linux Neo4j `:7687`, Holo-VSA & Archiv-Graphen (`0` Last auf Windows-Steuerlaptop; GCP `cs-poc-ztew0bop6s0tpsplajemt7d` = Billing-geschützte Snapshot-Referenz).
- **9 DBs & Memory:** Neo4j 5.26, Cognee ECL, Sophia `asi_arch_memory.db`, Kùzu CPG (`452k`), Kùzu Memory (`65 GiB`) / L2 (`134k` Arrow), DuckDB/DuckPGQ (`121` Tab. + `4` BQ-Views + Spanner `cymbal`), PUMA/Graphnosis/QualityAtlas 4-Maps, Cosmos DB (`cosmosdbshadow22220783ba`), Foundry IQ (`aisearchshadow22220783ba` `768-d`/`1536-d`) + Work IQ Connector.
- **DevOps & Telemetrie:** Headless `openclaw-node.service` -> `:18789` (Reverse-SSH), `AzureMonitorLinuxAgent` -> Log Analytics & App Insights + Prometheus `:9101`, `gh` CLI, `sonarqube-cli` (`SHADOWBASAR_Shadow1` PR `#3`), Self-Hosted GitHub CI Runner.
- **Evidenz:** `source` / `CI` / `VM runtime` getrennt; **`E2=0`, `E3=0`, `full_loop_accepted=false`**. Siehe [STAGE-24](../stages/STAGE-24-PKG-128-v25-0-dual-azure-spot-ssd-iq-openclaw.md) & [BACKUP_AND_GRAPH_LOCATIONS_20261220.md](../../BACKUP_AND_GRAPH_LOCATIONS_20261220.md).
