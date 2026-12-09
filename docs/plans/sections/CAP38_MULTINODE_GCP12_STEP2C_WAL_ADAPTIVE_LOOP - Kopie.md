## Kapitel 38: 4-Knoten-Hochleistungsverbund (`12-vCPU / 112-GiB` GCP Spot + `64-GiB` Azure + Jetson CUDA `13.2` + PC Heavy Prover), `Step 2/2C` Hydrierte Multi-Worker-Ausführung, `< 50 ms` SQLite/DuckPGQ-WAL, `20`-Artefakt-Graph-Konsolidierung & Adaptiver `30`-Defektklassen-Leontief/UCB-Loop (`PKG-74..79`, `v16.0`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** [`docs/plans/sections/CAP38_MULTINODE_GCP12_STEP2C_WAL_ADAPTIVE_LOOP.md`](CAP38_MULTINODE_GCP12_STEP2C_WAL_ADAPTIVE_LOOP.md)  
> **Abgeglichene Quellen & Verträge:** [`implementation_plan.md` (`Kapitel 38`)](../../../implementation_plan.md) &bull; [`docs/plans/stages/STAGE-17.md`](../stages/STAGE-17.md) &bull; [`config/environments.json`](../../../config/environments.json) &bull; [`scripts/ops/shadow_overwatch_status.py`](../../../scripts/ops/shadow_overwatch_status.py) &bull; [`scripts/cloud_migration/migrate_to_ersin_gcp.py`](../../../scripts/cloud_migration/migrate_to_ersin_gcp.py) &bull; [`edge_memory/sync_unified_multi_graph.py`](../../../edge_memory/sync_unified_multi_graph.py)

---

### § 38.1 Vollständiger 4-Knoten-Hardwareverbund (`GCP 12-vCPU / 112-GiB Spot` + `Azure 64-GiB` + `Jetson Orin GPU` + `Ubuntu PC Prover`)

Alle vier produktiven Rechenknoten sind klar aufgabenteilig verbunden (mit Laptop als verschlüsselter SSH-/Transfer-Brücke für die LAN-Knoten `192.168.178.x` und strikt `0` öffentlichen unauthentifizierten Ports):

| Knoten & Live-Identität | Hardware & RAM-Disk (`/dev/shm`) | Verbindliche Primärrolle im Verifikationsverbund | Live-Verifikationsstand (`2026-12-06`) |
| :--- | :--- | :--- | :--- |
| **1. GCP Heavy Spot Node (`shadow-spot-control`)** | **`n2-custom-12-114688-ext`** (`12 vCPU`, **`112 GiB = 120,26 GB` RAM**), `50 GB + 200 GB pd-ssd`, **`/dev/shm = 32 GiB`** (`europe-west3-a`, Projekt `project-6edb9a2f-24f9-4dec-a8c`, Konto `Ersin.basar@web.de`, Billing `01CC6C-ADC4A8-15BAA5` OPEN) | **`Step 2/2C` Hochdurchsatz-Knoten:** Hält `/dev/shm/shadow/hydrated_master_snapshot/{env.bin,fuzz_meta.json}` im `32-GiB`-RAM-Disk für bis zu `10` hydrierte `movy sui fuzz`-Worker (`w9_clmm_hydrated`, `w10_orderbook_hydrated`, ...), `4`-parallelen `real_dual_solver_smt_racer.py` und parallele Smart-Contract-Scanner (`skry`, `sui-prover`, `knowdit`, `move-scanner`). | **LIVE `RUNNING`** (`id: 5391110933730348259`, IAP-SSH verifiziert: `nproc=12`, `108 GiB` frei, `/dev/shm = 32G`). |
| **2. Azure Heavy Standalone Node (`40.90.237.97`)** | `Standard_E8ds_v4` (`8 vCPU`, `64 GiB` RAM, `57 GiB` frei, `eastus`) | **Dauerhafter Dual-Fork- & Controller-Knoten:** Zwei isolierte Mainnet-`sui-fork-real`-Instanzen (`1.81.0`, Checkpoint `337017592`, Chain-ID `35834a8a`) auf **`:9002`** (ungepatcht) & **`:9005`** (Control), `6/6` fokussierte Movy-Worker (ohne `0x1/0x2/0x3`-Utility-Noise), `shadow-rust-controller`, `ArcadeDB :2480`, `:9101` Prometheus-Exporter (`17/17` Protokolle). | **LIVE `active (running)`** (`6/6` systemd-Units, `NRestarts=0`, `Gate-A validated=3`, `1.811` Leontief-Priors). |
| **3. Jetson Orin Edge-GPU (`or@192.168.178.36`)** | Ampere `sm_87`, `CUDA 13.2`, `torch 2.15.0+cu132`, `7,31 GiB` Unified RAM | **Proaktiver `8`-Operator-GPU-Co-Prozessor:** Löst alle 5 Minuten auf dem echten `29.196`-Knoten- / `112.182`-Kanten-CPG-Snapshot (`kuzu_cpg_projection.arrow`) alle **8 Operatoren** in `1.575,84 ms` (`cuSPARSE` FP64 Primal `79,89 ms` + Adjoint `25,81 ms` + 3D-Sheaf `43,22 ms`, **`MRR = 0,9870`** vs. `0,9125` Leontief-Only / `0,7857` Degree). | **LIVE 5m-Timer aktiv** (`all_8_operators_executed=true`, `all_guards_passed=true`, `881+` Azure-Priors geblendet). |
| **4. Ubuntu LAN-PC (`ff@192.168.178.41`)** | `i5-6600 AVX2`, `16 GB DDR4`, LAN `:22/:7474/:7687` | **Heavy Formal Prover & Differential Witness Worker:** Entlastet die Fuzzer-VMs von CPU-intensiven `sui-prover`+Boogie-Läufen (`18–60 s`/Paket), `Z3/cvc5` `QF_BV256`-Batches und dem Bau gepatchter Negativkontroll-Pakete für `Gate C`; `Neo4j 5.26` (`:7474/:7687`) dient optional als visuelles LAN-Analyse-UI statt als 10. Pflicht-Hot-Path-Spiegel. | **LAN `:22/:7474/:7687` offen** (Rolle in `shadow_overwatch_status.py` verankert). |

```mermaid
flowchart TB
    subgraph GCP12["1. GCP Spot Heavy Node — shadow-spot-control (12 vCPU, 112 GiB RAM, 32 GiB /dev/shm)"]
        SHM32["/dev/shm/shadow/hydrated_master_snapshot (env.bin + fuzz_meta.json, Step 2/2C)"]
        MW10["Bis zu 10 hydrierte Movy-Worker (w9_clmm, w10_orderbook, 0x1/0x2/0x3 exkludiert)"]
        SMT4["real_dual_solver_smt_racer.py (4-Worker Z3 + cvc5 QF_BV256)"]
        SC4["skry (SKRY_NO_LLM=1) + sui-prover (same-FS TMPDIR + *_specs) + knowdit + revela"]
        SHM32 --> MW10
    end

    subgraph AZ64["2. Azure Standalone Heavy Node — 40.90.237.97 (8 vCPU, 64 GiB RAM)"]
        CTL["shadow-rust-controller (UCB1 + 4D/10D MAP-Elites + Gate A-D)"]
        FORKS["Dual Mainnet sui-fork-real CP 337017592 (:9002 Unpatched | :9005 Control)"]
        WAL["<50ms Arrow/SBF + SQLite/DuckPGQ WAL Bus (8,15s -> 2,07ms warm)"]
        MW6["6 fokussierte Movy-Worker (--include-packages target, --exclude-packages 0x1,0x2,0x3)"]
        WAL --> CTL --> FORKS
        CTL --> MW6
    end

    subgraph LAN["Heim-LAN (über Laptop-SSH-Brücke & shadow_overwatch_status.py)"]
        JET["3. Jetson Orin (192.168.178.36, CUDA 13.2 sm_87) — 8-Op Leontief auf 29.196 CPG-Knoten (1,58s, MRR=0,987)"]
        PC["4. Ubuntu PC (192.168.178.41) — Heavy Prover/Boogie/Witness Worker (+ opt. Neo4j 5.26 UI)"]
    end

    OC["OpenClaw Gateway (:18790) — Transparente defensive Architektur- & Invarianten-Prüfung (model-router / gpt-6.2-astra)"]

    JET -->|"domain_gap_hypotheses.json (8-Op Priors)"| WAL
    CTL -->|"kuzu_cpg_projection.arrow (29.196 Zeilen)"| JET
    GCP12 <-->|"Artefakt-/Witness-Sync via git bundle & Laptop/IAP"| AZ64
    AZ64 <-->|"Prover-/Witness-Jobs"| PC
    OC -.->|"Read-Only Spec- & Konsistenz-Check"| CTL
```

---

### § 38.2 Bewahrung & Re-Integration der `Step 2 / 2C` Hochleistungs-Bausteine (Kein Verlust durch frühere Aufräumläufe!)

Alle in historischen Läufen (`Step 2 / 2C`) bewährten Ausführungs-Optimierungen sind explizit im Code und in den Verifier-Projektionen (`sync_unified_multi_graph.py` + `vm_execution_bridge.rs` + `movy_dual_solver_sync_orchestrator.py`) gesichert:
1. **Persistenter RAM-Disk-Snapshot (`/dev/shm/shadow/hydrated_master_snapshot/{env.bin,fuzz_meta.json}`):** Speist `w9_clmm_hydrated`, `w10_orderbook_hydrated` und rotierende Protokoll-Worker direkt aus `/dev/shm` (`32 GiB` auf `shadow-spot-control`, `32 GiB` auf Azure), wobei [`fuzz.rs:apply_cli_filters_to_cached_metadata`](../../../external_frameworks/movy/crates/movy/src/sui/fuzz.rs#L247-L370) beim Schnell-Restore zwingend die CLI-Paket-/Modulfilter nachzieht (`0` Wiederauferstehung von `0x1/0x2/0x3`-Noise).
2. **`4`-Paralleler Dual-Solver-Racer (`real_dual_solver_smt_racer.py`):** `ThreadPoolExecutor(max_workers=4)` + `os.scandir` über geerdete `QF_BV256`-`.smt2`-Formeln (`Z3` vs. `cvc5`).
3. **Deterministisches `skry` ohne LLM-Blockade:** Zwingend `SKRY_NO_LLM=1` + `/dev/shm/skry_llm_cache` + CWD-Guard + `F-53` Severity-Tag-Auswertung (`[LOW]`/`[MEDIUM]`/`[HIGH]`/`[CRITICAL]` Exit `1` als Regel-Treffer statt Crash).
4. **`sui-prover` `EXDEV`-freier `TMPDIR` & Companion-`*_specs`:** Gleiches Dateisystem für `TMPDIR` verhindert `os error 18 (Invalid cross-device link)` beim Boogie-Export; Companion-Spezifikationspakete (`cetus_clmm_specs`, `scallop_protocol` mit `test_coin`-Link) laufen reproduzierbar durch `sui move build --lint` und `sui-prover`.
5. **Controller-`Movy` Exit-`101`-Härtung (`PKG-78B`):** Live-Checkpoint-Fallback `337017592`, gültige `MoveFuzzInput`-Schema-Prüfung vor `replay-seed` und saubere Trennung zwischen echten `OracleCrash`/`ExecutionFailure`-Traces (`E1_TRACE_ONLY`, `promote_e2_e3=false`) und Setup-/Build-Fehlern (`0` positiver UCB-Reward).

---

### § 38.3 Beseitigung der `8,15 s` SQLite/DuckPGQ-WAL-Verzögerung & Klare Struktur über alle `20` Graph-/Gedächtnis-Artefakte (`PKG-78/79`)

1. **Ursache & Lösung der `> 5 s` (`8.154 ms`) WAL-Bremse (`PKG-79`, `#150`):**
   - **Befund:** `sync_duckdb_pgq_store` führte pro Lauf `1.150` einzelne Autocommit-`fsync`s außerhalb eines `BEGIN TRANSACTION`/`COMMIT`-Blocks aus, lud `duckpgq` mehrfach neu, setzte `PRAGMA busy_timeout=5000` erst *nach* `PRAGMA journal_mode=WAL` und besaß keinen Topologie-Hash-Cache.
   - **Fix in [`edge_memory/sync_unified_multi_graph.py`](../../../edge_memory/sync_unified_multi_graph.py):** `pgq_topology_sha256`-Cache-Guard + `pgq_sync_meta` (`?mode=ro` Cross-Process-Check) + Einzeltransaktions-`executemany` + `busy_timeout=5000` *vor* bedingtem `WAL`-Switch + `synchronous=NORMAL` + `temp_store=MEMORY`.
   - **Gemessene Beschleunigung (`391` Knoten / `368` Kanten):** **`8.154,00 ms` $\to$ `33,30 ms` kalt / `7,52 ms` Cross-Process-RO / `2,07 ms` warm (`3.939×` schneller, `0` Blockaden `> 50 ms`)!**
2. **Ordnung statt „20 unklare Graphen“ (`F-28`: `0` Löschung, aber glasklare Laufzeit-Trennung):**
   - **Aktiver Entscheidungskern (`8` `Tier-A/B` Artefakte, die in jedem Zyklus `t -> t+1` steuern):**
     1. `kuzu_cpg.db` (`AST/CFG/DATA_DEP` via `move.so` $\to$ `graph_action_boost`),
     2. `kuzu_l2_w1_w10.arrow` (`W1..W10` Fakten lock-free in `< 2 ms` $\to$ `DualGraph` + `PropertySpec`),
     3. `kuzu_cpg_projection.arrow` (`29.196` Zeilen $\to$ Jetson `8-Op` GPU-Co-Prozessor),
     4. `leontief_atlas_priors.{sbf,arrow}` (`0,09 ms` / `0,62 ms` $\to$ `mission_filter.rs` + `orchestrator.py`),
     5. `shadow_pgq_csr.sqlite3` / `shadow_pgq.duckdb` (`< 34 ms` Sink-Distanz $d_{\text{PGQ}}$ $\to$ Op6 Red-Herring-Barriere),
     6. `dual_graph_state.json` + In-Memory `4096-Bit` HDC (`POPCNT` Seed-Dedup),
     7. **`Sophia III` (`asi_arch_memory.db`):** **Echter Mehrwert (`Tier A`)** — blockiert per `6-Tupel`-Negativcache (`sophia_skipped`) bereits widerlegte Sackgassen,
     8. **`Cognee ECL` (`cognee_feedback.json`) + `5` `knowledge_stores` + `373.740` / `DOM-001..101`:** **Echter Mehrwert (`Tier A`)** — kalibriert UCB1-Arm-Penalties und Invarianten-Preconditions.
   - **Bewusst entkoppelte / Offline-Artefakte (`kein Hot-Path-Overhead`, `0` CPU-Verschwendung):**
     - **`PUMA` (`move_rules.metta`):** Nur Offline-Regelfilter in `shadow_movy_l0_l9_engine.py` (`0` Hot-Path-Leser in Rust/Orchestrator).
     - **`Graphnosis` (`graphnosis.gai`):** Nur `graphnosis:<prop>` Precondition-Tag (`Tier B`).
     - **`HelixDB SQLite`, `LadybugDB`, `dual_graph_projection_stream.arrow`, `duckpgq_graph.sqlite3`:** Reine Parity-/Audit-Spiegel (`enable_parity_stores=False` im Live-Loop).
     - **`suiAuditLocal` MCP (`mcp_server.py`):** `0 %` im autonomen Loop benötigt; per `SHADOW_MCP_READONLY_DEFAULT` strikt auf lokale Read-Only-Schemaprüfung begrenzt.

---

### § 38.4 Adaptiver `30`-Defektklassen- (`A1..F5`) $\times$ `8`-Operator-Leontief $\times$ UCB1 Closed-Loop & OpenClaw-Governance

```mermaid
flowchart LR
    subgraph Know["Echtes Protokoll- & Defektwissen (0 Mocks)"]
        T30["30 Kanonische Defektklassen (A1-F5: Producer -> Propagator -> Monetizer)"]
        DOM["DOM-001..101 + 1.188 Historische Move-Findings + 5 Knowledge-Stores"]
        KUZU["Kùzu AST/CPG (29.196 Knoten) + Skry/Knowdit W1..W10 + Revela V1->V2"]
    end

    subgraph Adapt["Adaptiver 8-Operator-Leontief + UCB1 (t -> t+1)"]
        COUP["_collect_adaptive_30class_protocol_coupling (?mode=ro Sophia/Cognee/Kùzu)"]
        OP8["8 Operatoren (Leontief Primal x / Adjoint y, Supra-DIIM, E-N, SMW, Max-Plus, d_PGQ, 3D-Sheaf/Hedge, 8-Subset-Synergie)"]
        UCB["Discounted UCB1 MIT Leontief-Prior (<= 0.20 / (1+visits)) + bedingungslose Pflicht-Gates"]
    end

    subgraph Exec["Parallele Multi-Framework-Verifikation (Lokale Forks :9002/:9005)"]
        DIS["Decoupled Verifier Projection: High y -> Prover/Movy Privilege | High x -> Movy Include & PARALLAX"]
        GATE["Gate A (DOF/Root) -> Gate B (>=2 disjunkte Zeugen, Bayes >=93,46%) -> Gate D (Anti-Loop) -> Gate C (> $100 Replay + Control)"]
    end

    T30 --> COUP
    DOM --> COUP
    KUZU --> COUP
    COUP -->|"Dynamische (d_t, c_t) statt statischer Gewichte"| OP8
    OP8 -->|".sbf (0,09ms) + .arrow"| UCB --> DIS --> GATE
    GATE -->|"SUPPORTS (Boost Kausalkette) / REFUTES (Sophia Skip + Hebbian g=0 bei UNPROVEN)"| COUP
```

- **Klare Sicherheits- & OpenClaw-Regel (`:18790`):** OpenClaw (`shadow-foundry/model-router` & `shadow-foundry/gpt-6.2-astra`, live auf `127.0.0.1:18790`, verifiziert mit `chatcmpl_e78bf08b...`) wird ausschließlich **transparent** für defensive Architektur-, Mathematik- und Move-2024-Spezifikationsaufgaben eingesetzt (**keine** Verschleierung des Zwecks, **keine** Umgehung von Sicherheitsfiltern, **keine** Mainnet-Exploits; alle Replays laufen strikt lokal auf `:9002/:9005`).
- **Ehrlicher Abnahmestand (`2026-12-06`):** Alle Infrastruktur-, Latenz-, Noise-Filter-, `8-Op`-GPU-, `12-vCPU`-GCP-Spot-, CI- und SonarQube-PR-`#3`-Gates (`[✓ Passed]`) sind live verifiziert; **`E2 = 0`, `E3 = 0`, `core_loop_accepted = true`, `full_loop_accepted = false`** — der geschlossene Verbund läuft jetzt ohne Utility-Noise und ohne WAL-Stalls auf reale Kandidaten-Prüfung.

---

### § 38.5 PKG-78C Live-Rollout auf Azure: sui-fork 1.85.2, Movy `98aff07d`, Checkpoint-Angleichung (`2026-12-06` 16:30–16:51 UTC)

Ausgeführt von Copilot mit Owner-Freigabe. Jeder Schritt hat Backup und Readback. Kein Mainnet-Schreibzugriff, kein DB-Reset, keine Credential-Änderung. **`E2 = 0`, `E3 = 0`, `full_loop_accepted = false` bleiben unverändert.**

| Schritt | Vorher | Nachher (live verifiziert) | Rollback |
|---|---|---|---|
| sui-fork (Build auf `shadow-spot-control`, sha256 `79ee8aaf…`, glibc 2.39) | `sui-fork-real` 1.81.0, Panik bei Protokoll 139 während Tx-Ausführung | `sui-fork 1.85.2-e36218779b8c` auf `:9002` und `:9005`, `NRestarts=0`, 0 Paniken | `/usr/local/bin/sui-fork-real.bak_1.81.0_20261206T1730`; Daten `fork_stores/*.bak_1.81.0_20261206T1730` |
| Fork-Checkpoint | Forks `337017592`, Movy und Pyth-Evidenz `341905794` | beide Forks `341905794`, eigene Datenverzeichnisse `fork_stores/{unpatched_9002,control_9005}_cp341905794`, Drop-in `zzz-pkg78-checkpoint.conf` | Drop-in löschen |
| gRPC-Readback | — | `GetServiceInfo`: Chain `4btiuiMP…` mainnet; `GetObject` DeepBook-Pool `0xe05d…4407` → `grpc-status 0` auf beiden Ports | — |
| Movy (PKG-78-Build, sha256 `98aff07d…`, Exit-101-Fix) | `7dd159ee…` | `98aff07d…` | `/usr/local/bin/movy.bak_pkg72_20261206T1745` |
| Orchestrator-Drop-ins | Worker 4 vs. 6; GraphQL-Seiten 3 vs. 2 (Drossel gewann); RPC `:9005` | einzige Quelle `zzz-pkg78-unified.conf`: Worker 6, GraphQL-Seiten 8, `SHADOW_MOVY_RPC=:9002`; `zz-graphql-throttle.conf` deaktiviert | `/etc/systemd/backup_20261206T1745/` |
| Wirkung | Movy-Exit 101, Fork-Panik | 6/6 Worker je ~88 % CPU, RSS ~0,3 GB, Last 9,2, 56/62 GB RAM frei | — |

**Korrekturen an diesem Kapitel:**
- § 38.2 Punkt 5: Der Checkpoint-Fallback `337017592` ist auf Azure überholt. Forks und Movy laufen jetzt gemeinsam auf `341905794`.
- Die Aussage „`:9005` ist Genesis `2d126e0d`“ (Capability-Audit, Nachtrag) gilt nicht mehr. Beide Forks liefern Mainnet-State.

**Nächster Blocker (Grund noch nicht diagnostiziert):** `[FullForkPtbVerifier] bcs_len=0 status=REJECTED_UNVERIFIED_FORK_REPLAY tier=E1 witnesses=2`. Im Controller existiert bereits `ParallaxForkRunner::build_unsigned_bcs_transaction_data_v1_from_seed_json` ([`parallax_fork.rs`](../../../rust_controller/src/parallax_fork.rs#L2249)); der Code parst `sequence.commands` und enthält eine BCS-Kodierung für unterstützte PTB-Kommandos. Bestehende Unit-Tests belegen einen einfachen synthetischen `MoveCall`-Seed, nicht aber das tatsächlich am Live-Controller eintreffende AutoCombo-Seed. Deshalb ist die frühere Aussage, der Builder fehle oder könne grundsätzlich kein BCS erzeugen, **nicht belegt**. `bcs_len=0` zeigt nur, dass in diesem Lauf keine Bytes an den Verifier gelangten. Mögliche Ablehnungspunkte sind `evaluate_movy_json_seed_payload`, Hook-Bereinigung, nicht unterstützte Command-/Argument-/Type-Argument-Formen oder ein anderer Input-Pfad; der konkrete Zweig ist offen. Nächster sicherer Schritt: am tatsächlichen Seed nur den Ablehnungsgrund/Schema-Pfad strukturiert protokollieren (keine Seed-Inhalte, Schlüssel oder Transaktionsbytes loggen), dann einen parser-only Test ergänzen, der die Schemaabweichung klassifiziert und ausdrücklich weder den BCS-Builder aufruft noch Transaktionsbytes erzeugt. Bis dahin weder `bcs_len` künstlich befüllen noch Codepfade umgehen. Kein Signieren, keine Transaktionseinreichung und kein Replay gegen öffentliche Dienste.

**Zusätzlicher, konkret belegter Schema-Mismatch:** Ein aus dem Azure-Lauf inspizierter Seed kodiert ein Objektinput als `{"Object":[{"Struct":...},{"SharedObject":{...}}]}`. Der Builder sucht dagegen unter `inp.pointer("/Object/SharedObject")` bzw. `"/Object/ImmOrOwnedObject"` ([`parallax_fork.rs`](../../../rust_controller/src/parallax_fork.rs#L2525)); JSON Pointer kann einen benannten Schlüssel nicht durch das `Object`-Array hindurch traversieren. Für genau diese Movy-Form werden die Shared-/Owned-Inputs daher nicht erkannt. Das erklärt einen bestätigten Verlust der Inputs, **aber nicht allein** den beobachteten `bcs_len=0`: der Grund für den leeren BCS-Output bleibt offen, bis der Command-Pfad und die konkrete Ablehnung read-only diagnostiziert sind.

**Sanitisierte Live-Schema-Stichprobe und Rollout-Abgleich (`2026-12-06` 18:25 CET):** Der ausgewählte Kriya-AutoCombo-Seed hatte `2` `Call`-Kommandos mit Feldern `arguments`, `function`, `module_id`, `module_name`, `type_arguments`; die Seed-Eingaben enthielten `6` `Object`- und `1` `Vector`-Varianten. Die bekannten Reject-Marker waren im Seed nicht vorhanden. Werte (Paket-/Objekt-IDs, Argumentinhalte, Transaktionsbytes) wurden nicht ausgegeben. Der Quellparser akzeptiert `Call`, die genannten Felder und die drei `Input`-Argumente; wegen des oben belegten Array-Form-Mismatches werden die zugehörigen Inputs aber nicht kodiert. Das ist ein bestätigter Schemafehler, nicht der bewiesene Grund für `bcs_len=0`.

Der Azure-Controller war bei der read-only Prüfung `active`, verwendete `:9002`, aber `/opt/shadow/current` zeigte auf `/mnt/shadow-stage/Shadow1_4ec09353`; das laufende Binary `/usr/local/bin/shadow-rust-controller` hatte SHA-256 `c2469230dfe2ee448bfebd873846101138d790d8770d5e021994c144823f9c73` (entspricht dem zuvor dokumentierten Staging-Binary). Der aktuelle Workspace-Quellstand enthält den oben genannten Builder, aber es wurde **nicht** belegt, dass dieser Quellstand in das laufende Binary gebaut wurde. Damit ist der veraltete Controller-Rollout eine konkrete, zuerst zu klärende Ursache für den Laufzeitunterschied; den BCS-Output des aktuellen Quellbuilders als Ursache des Live-Fehlers zu behaupten wäre voreilig. Es wurde kein Controller-Build, keine Transaktionserzeugung und kein Replay ausgeführt.

**Weiterhin offen:** echtes Patch-Overlay für die Gegenprobe auf `:9005` (derzeit zweiter ungepatchter State), `--objects`-Liste plus hydrierter Snapshot (§ 38.2 Punkt 1 ist auf Azure **nicht** aktiv: `objects=0`, kein `/dev/shm/shadow/hydrated_master_snapshot`), häufige Solver-Ergebnisse `unknown`, die Ende-zu-Ende-Provenienz positiver Leontief/UCB-Rewards, Jetson → Azure und Rollout des aktuellen Controller-Quellstands. Die Schemaabweichung kann parser-only an synthetischen Inputs klassifiziert werden; Transaktionsserialisierung und Replay werden in diesem Lauf nicht ausgeführt.

---

### § 38.6 Read-only Live-Abgleich Leontief, UCB und Graphspeicher (Azure, `2026-12-06` 17:29 UTC)

Keine Quellcode-, Dienst-, Datenbank- oder Statusänderung. Keine PTB-Generierung, kein Replay.

| Bereich | Beobachtung | Aussagegrenze |
|---|---|---|
| VM / Worker | 6/6 Movy-Worker aktiv, je ca. 92–94 % CPU; Controller- und Orchestrator-Prozess aktiv; 55 GiB von 62 GiB RAM verfügbar, Load Average 10,71 | Hohe CPU-Nutzung bestätigt Ausführung, nicht Fundqualität oder Durchsatz/Sekunde |
| Kùzu L2 | Summary `COMPLETE`, `251.215` Nodes, `423.492` Edges; Aktualisierung `17:15:47Z`; Schema- und Indexflags true | Summary ist Inventar/Indexbeleg, keine Garantie für jede Funktion oder aktuellen Writer→Reader-Effekt |
| Graphspeicher | `kuzu_db` 39.630.004.224 B; `kuzu_cpg.db` 226.566.144 B; `shadow_pgq_csr.sqlite3` 1.736.704 B | Nur Dateigrößen gelesen; keine DB-Änderung |
| Leontief-Atlas | JSON importiert `17:29:31Z`, Checkpoint `341905794`, `2.065` Priors (`2.048` Funktion + `17` Protokoll), Arrow IPC `2.065` Zeilen / 1 Batch; `duckdb_pgq_barrier_status=ok` | Import-/Snapshot-Metadaten belegen vorhandene Artefakte, nicht die unabhängige Richtigkeit aller Prior-Werte |
| Feedback-/Solver-Metadaten | JSON meldet `persisted_findings_fed_back=984`, `jetson_warp_blended_count=916`, `red_herring_attenuated_count=13`, `all_7_solvers_executed=true`, `all_8_solvers_executed=true` | Selbstberichtete Zähler; keine bestätigten E2-Funde. `E2=0`, `E3=0`, `full_loop_accepted=false` bleiben maßgeblich |
| Laufzeit-Wiring | Im letzten Stundenfenster Controller-Logs mit 74 Leontief-, 75 Atlas-, 224 UCB- und 233 Graph-Treffern; Stichprobe zeigte gelesenen `leontief_prior`, Atlas-Prior und Kùzu-Hints bei UCB-Auswahl | Belegt lesendes/selektierendes Wiring. Positiver Reward, Ursachenrückführung und unabhängige Validierung jedes der 984 Feedback-Einträge bleiben offen |
| PC / Neo4j `192.168.178.41` | TCP `:22`, `:7474`, `:7687` erreichbar; SSH `ff@192.168.178.41` mit `BatchMode=yes` abgewiesen (`Permission denied`) | Neo4j-Prozess-/Datenbankstatus in diesem Turn nicht verifiziert. Keine Passwörter, SSH-Schlüssel oder Auth-Konfiguration geändert |

SHA-256 Readback: `leontief_atlas_priors.arrow` `f9fb9a937ff1530c3bfd3a89cd3a526f8c8dcc085942a4fb04f17bba8e6dcb27`; `kuzu_l2_summary.json` `566bdfff0e16583f60f6ed6db5618ccb9e577a1361140ac96553a1b9ec7ffeda`. Das Arrow-Schema enthielt getrennte Identitäten `doc_package_key` / `move_package_digest` sowie Effort-, Adjoint-, Tier-, Provenienz- und Checkpoint-Felder. Diese Prüfung bestätigt: Leontief/UCB/Kùzu sind in der laufenden Auswahl sichtbar verdrahtet; sie bestätigt **nicht** die komplette Feedback-Kette oder einen verifizierten Fund.

---

### § 38.7 Leontief MIT UCB: lokal reproduzierter Prior-Abschwächungsfehler und gezielter Fix

Basis `98b51274`, `2026-12-06`; Claim `C-20261206-UCB-PRIOR-DECAY-01`. Keine neue Paketnummer, keine Änderung an den acht Operatoren, Graphdaten, Reward-Klassen oder Pflicht-Gates.

**Befund und Änderung:** `main.rs` wählt den Leontief-Armbonus über `leontief_arm_prior`, führt ihn mit dem Katalogbonus zusammen und ruft `select_arm_with_catalog_prior` auf. Der Scheduler erwartet einen bereits mit `1/(1+pulls)` abgeschwächten Bonus, bekam dort aber den rohen Wert. Der vorhandene Helper `bandit_policy::decayed_catalog_prior` war nur im Test direkt aufgerufen. Damit blieb beispielsweise `0,15` nach abgeschlossenen Pulls unverändert statt nach einem Pull `0,075` zu betragen. Der Wrapper verwendet jetzt diesen vorhandenen Helper genau einmal vor der Auswahl. Mission-Prior-Abschwächung anhand von `visits` bleibt unabhängig davon erhalten.

8-Glieder-Nachweis: Leontief-/Katalog-Armbonus → `main.rs::select_arm_with_catalog_prior` → `(ToolArm, bonus)` → `decayed_catalog_prior` mit real abgeschlossenen Pulls → abgeschwächter E1-Bonus → nur Pending-Selection-Tracking (keine neuen Rewards/Pulls) → `scheduler::select_arm_contextual_scored_with_mask` → folgende Armwahl. Prior und Reward bleiben getrennt; Leontief ersetzt UCB nicht.

**Reproduktions- und Testbelege (lokal, offline, synthetisch):**

- `cd rust_controller; cargo test --offline --test pkg25_ucb_knowledge_and_parallel_validation catalog_prior_decays_in_actual_selection_after_completed_pulls -- --exact`: vor dem Fix **FAILED**, Exit `101`; echte Score-Differenz entspricht nicht `0,15/(1+pulls)`.
- Nach dem Fix `cargo test --offline --test pkg25_ucb_knowledge_and_parallel_validation catalog -- --nocapture`: **2 passed**, Exit `0`. Neuer Test prüft Pulls `0..4`, Pending-Selection-Abbruch und unveränderte Reward-/Pull-/Step-Zähler; bestehender Near-Tie-Test bleibt grün.
- `cargo test --offline --test pkg25_ucb_knowledge_and_parallel_validation unknown_empty_placeholder_and_ineligible_arms_fail_closed -- --exact`: **1 passed**, Exit `0`.
- `cargo test --offline --lib scheduler::tests::test_pkg74_ucb_grounded_reward_zero_on_all_disqualified_outcomes -- --exact`: **1 passed**, Exit `0`.
- `.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider research/quality_atlas/test_effort_leontief.py research/quality_atlas/test_release_learning.py tests/test_proactive_leontief_generation_contract.py`: **16 passed, 5 xfailed, 8 subtests passed**, Exit `0`. Die fünf erwarteten Fehlschläge markieren weiterhin offene Generations-/Checkpoint-/Receipt-Verträge; sie sind kein Integrationserfolg.
- Isolierte Selektoren `sparse_leontief_adjoint_five_guards_and_thf_projection`, `fixed_share_hedge_calibrator_and_atomic_arrow_export`, `insolvency_cascade_key_safety_incremental_delta_and_truncation` in `tests/test_pkg30_pkg32_live_leontief_atlas_and_antifp.py`: **3 passed, 6 deselected**, Exit `0`.

**Grenzen:** Geprüfte Tests erzeugen keine PTBs und führen keine Zielpakete oder Replays aus. Kein VM-Rollout; das laufende Binary ist damit nicht geändert. Der Test-Compile ist kein Release-Build. Bestehende Dead-Code-Warnungen stammen vom Einbinden von `main.rs` im Integrationstest. Fremdes CAP-/`edge_memory`-/CI-WIP bleibt erhalten. E2/E3 und Statusdateien unverändert.

### § 38.8 Leontief MIT UCB: zwei weitere Fail-open-Pfade geschlossen (lokal, `2026-12-06`)

Gleicher Claim `C-20261206-UCB-PRIOR-DECAY-01`, keine neue Paketnummer, keine Änderung an Operatoren, Rewards, Graphdaten oder Gates.

| # | Befund (vorher) | Änderung | Test |
|---|---|---|---|
| 1 | `main.rs` setzt ohne passenden, guard-geprüften Leontief-Snapshot `stage_effort_x=adjoint_y=0.5`. `leontief_arm_prior(0.5,0.5,…)` lieferte dann trotzdem einen Bonus (`y>=x` → Prover/SMT/Concolic). Das war Armsteuerung ohne Leontief-Evidenz. | Neuer Helper `bandit_policy::snapshot_grounded_leontief_arm_prior(Option<(x,y)>,…)`: ohne Snapshot `None`. `main.rs` übergibt `matched_snapshot.map(|s|(x,y))`. Die 0.5-Platzhalter bleiben nur für die Atlas-Missionsbewertung erhalten. | `pkg72…::test_pkg72_leontief_arm_prior_requires_validated_snapshot` |
| 2 | Der Arrow-IPC-Loader setzte bei fehlender Spalte `spectral_radius_hat` → `0.0` und `kappa_cond` → `1.0`. Solche Zeilen bestanden `passes_five_guards`, das JSON-Wire-Format nutzt dagegen NaN (fail-closed). | Fehlende Spalten ergeben `NaN` und werden von den fünf Guards verworfen. Das Live-Schema auf Azure enthält beide Spalten, eine Live-Wirkung ist daher nicht belegt; es geht um Vertragskonsistenz. | `pkg30…::test_arrow_ipc_missing_stability_columns_fail_closed`: vor dem Fix **FAILED** (Exit `101`) |
| 3 | Der vorbestehende Test `test_track_b_arrow_ipc_v2_native_reader_and_fail_closed_guard` erwartete 2 geladene Zeilen. Die `!truncated`-Sperre aus `f3122798` (29.11.) verwirft aber zu Recht die abgeschnittene Zeile, daher war der Test rot. | Nur die Testerwartung wurde auf 1 korrigiert, die Sperre bleibt unverändert. | dito |
| 4 | Read-only-Unteragent bestätigte die einmalige Pull-Abschwächung und fand einen weiteren Fail-open-Pfad: fehlendes `stage_effort_x` oder `adjoint_y` ergab in Arrow und JSON `0.0`, wodurch eine unvollständige Zeile trotzdem die Armrichtung bestimmen konnte. | Beide fehlenden Größen werden in Arrow und JSON zu `NaN`; explizite Nullen bleiben gültig. SBF liest feste Felder ohne solche Defaults. | Arrow-Test erweitert: jede Größe einzeln weglassen und vollständige Nullzeile akzeptieren; `pkg72…::leontief_json_requires_both_effort_and_adjoint` prüft denselben Vertrag für JSON. |

Verifikation nach dem Unteragenten-Rücklauf: `cd rust_controller; cargo test --offline --test pkg30_gate_unblock_and_zero_json_bus --test pkg69_all_28_crates_and_sbf_arrow_kernels --test pkg72_closed_loop_ucb_antifp_ptb --test pkg25_ucb_knowledge_and_parallel_validation` ergab **25 + 31 + 8 + 9 = 73 passed**, Exit `0` (kompiliert auch `main.rs`). Bestehende Dead-Code-Warnungen beim Einbinden von `main.rs` bleiben bestehen.

Grenzen wie in §38.7: kein VM-Rollout, laufendes Azure-Binary `c2469230…` unverändert, keine PTB/Replays, E2/E3 und Statusdateien unverändert.

---

### § 38.9 Vollständige Forensik: Originalität aller Frameworks (`external_frameworks/*` vs. Upstream/Azure), Alle `42` Compiler-Warnungen & `PKG-80` Handover-Schließung (`d5d4f426`)

#### 1. Ist `external_frameworks/movy` Original oder verändert / gekürzt? (`#160` gegengeprüft gegen `/srv/shadow/ref/upstream_frameworks/movy-upstream` @ `5f95c15`)
- **Urteil:** **`100 %` vollständiges Upstream `BitsLabSec/movy` v0.0.4 (`0` fehlende Upstream-Dateien, alle `10/10` Crates, alle `10/10` CLI-Subcommands, alle `7/7` dynamischen Sui-Oracles und alle `8/8` statischen Detektoren aktiv)** + **`44` gezielte SHADOW-In-Tree-Erweiterungen (`+8.574 / -990` Zeilen)**. `movy-evm` / `solana` existierten im Upstream nie; `movy-aptos` ist schon im Upstream nur ein `5`-Zeilen-`// TODO`-Stub.
- **Auswertung aller Compiler-Warnungen (`0` Warnungen in `rust_controller` & den `27` SHADOW-Workspace-Crates; `42` Warnungen in `external_frameworks/movy`, davon `40/42` unverändert aus Upstream `BitsLabSec/movy`):**
  1. `unused workspace dependency move-disassembler` (`Cargo.toml:75`): Upstream-Relikt (`0` Imports) — Movy hebt Bytecode über `move-binary-format` + `move-model` + `move-stackless-bytecode` (Decompilation läuft extern über `Revela`).
  2. `unused workspace dependency axum, jsonrpsee, sui-{config,core,snapshot,storage}`: Belegt, dass Movy keinen eingebetteten RPC-Daemon oder Fullnode enthält, sondern als CLI gegen GraphQL/gRPC + `RocksCachedStore` arbeitet.
  3. `movy-sui/src/rpc/graphql.rs:371,412` (`Object2.version` & `Checkpoint.sequence_number` never read) + `L236-279` (`dynamic_fields_query` dead structs): Harmlos, da `query_checkpoint` und `filter_objects_with_max_pages` die autoritativen `Object`- und `CheckpointSummary`-BCS-Payloads dekodieren und Dynamic Fields über `OwnedObjectFullQuery` bzw. gRPC `ListDynamicFieldsRequest` (`grpc.rs:550`) laden.
  4. `movy-fuzz/src/utils.rs:388` (`unexpected cfg condition value: input_display`): Echtes Upstream-Feature-Gap — `movy-fuzz/Cargo.toml` deklariert `input_display` nicht, sodass `format_with_meta` tot ist und `input.format()` greift.
  5. `movy-replay/src/tracer/state.rs:207` (`get_mut_location` never used): Positiver Nachweis unseres Panic-Fixes (`get_mut_location_opt` mit `Option<...>` ersetzt das alte `.unwrap()`).

#### 2. Ehrliche Forensik aller übrigen Frameworks (`#159`: Echte ELFs vs. Stripped Forks / Regex-Wrapper / Interface-Stubs!)
| Framework / Ziel | Tatsächlicher Zustand (Repo & Azure `/usr/local/bin/`) | Kritische Konsequenz für echte Funde |
| :--- | :--- | :--- |
| **`sui-prover` (`1.5.3`) + `boogie` + `z3` + `cvc5`** | **`100 %` echte Upstream-ELF-Binaries** (`0` Diffs zu `asymptotic-code/sui-prover @ 949d144`) | Volle formale Beweiskraft (Boogie + `QF_BV256`). |
| **`revela` (`1.0.1-alpha`)** | **`100 %` echtes Upstream-ELF** (`verichains/sui-revela @ a4b8b21`, `8,35 MB`) | Unverzichtbar für Closed-Source-Bytecode (`.mv`). |
| **`skry` (`nowarp/skry @ 382f9cf`)** | Echter Upstream-Checkout (`45` Hy-Regeln) hinter Bash-Wrapper | Unter `SKRY_NO_LLM=1` laufen **`37/45`** deterministische Regeln; **`8/45`** LLM-gestützte Access-Control-/Asset-Theft-Regeln sind ohne LLM unterdrückt. |
| **`knowdit` (`external_frameworks/knowdit`)** | **Falsch benannt:** Ist `Idealist17/Sui_Move_to_Knowledge_Graph` (Fork von `MoveScanner v1.1.3` mit **`// No detectors to run`** in `detectors.rs:42`!) + Python-Regex-Bridge | Reiner Graph-/Struktur-Extraktor (`knowdit-parser` `5,52 MB` ELF), **kein** Upstream-Datalog-Detektor; `/usr/local/bin/knowdit` muss auf `/opt/shadow/current/` zeigen. |
| **`move-scanner` (`/usr/local/bin/move-scanner`)** | **`5.246 B` lokales Python-Regex-Skript (`12` Einzeiler `CAP-01..TIME-12`)**, **kein** kompiliertes `uestc-sec/MoveScanner`-ELF! | Fehlt Upstream-SBIR/CFG/Data-Dep/FatLoop-Bytecode-Analyse — daher strikt `StructuralHintOnly` (`E1`-Deckel). |
| **`cvl-move-proto` (`cvlm`) / `ityfuzz` / `rex`** | `cvlm` = `34` `.move`-Summaries + ehrlicher Exit-`127`-Wrapper (`0` Certora-Prover-Binary); `ityfuzz` & `rex` = **`100 %` abwesend** | Ehrlich maskiert (`ToolUnavailable`), `0` Scheinerfolge. |
| **`cetus-clmm-interface` & Azure `move_targets/cetus_clmm/sources/`** | **KRITISCHER BEFUND:** Enthält **`388` `abort 0`-Interface-Stubs** (`pool.move`: `80/84` Funktionen `abort 0`!), während `bytecode_modules/pool.mv` (`19.381 B`) den echten Mainnet-Bytecode hält! | Quellcode-Scanner/`sui move build` auf `cetus_clmm/sources/*.move` sehen nur `abort 0`-Stubs! Closed-Source-Ziele wie Cetus müssen zwingend über **`bytecode_modules/*.mv` + `revela -b`** und On-Chain-Snapshots analysiert werden! |

#### 3. `PKG-80` Schließung der Copilot- & Codex-Übergabepunkte (`d5d4f426`, `@pkg78-verifier #163 PASS`)
1. **`parallax_fork.rs` Movy `Object`-Array-Tuple & `Vector`/Pure BCS-Fix:** Unterstützt jetzt sowohl `{"Object":{"SharedObject":...}}` als auch Movys Array-Tupel `{"Object":[{"Struct":...},{"SharedObject":...}]}` / `ImmOrOwnedObject` / `Receiving` + Base58/Hex-`ObjectDigest` + `classify_seed_bcs_rejection_reason(&Value) -> &'static str` (`0` Rohdaten im Log; `9/9` `pkg75_p0_regressions` grün).
2. **Checkpoint-Angleichung im Controller:** `LIVE_FORK_FALLBACK_CHECKPOINT` in `vm_execution_bridge.rs:509` auf **`341_905_794`** gezogen (exakt passend zu `sui-fork 1.85.2` auf `:9002` & `:9005`).
3. **`kuzu_cpg_engine.py` Relativpfad-Fix:** `(Path.cwd() / raw_candidate).resolve()` + `is_relative_to(root)` erlaubt `../data/memory/kuzu_db` aus `CWD=rust_controller` (`17/17` `test_canonical_structures` grün).
4. **Unabhängige Gegenrechnung `C-20261206-SENSOR-REFERENCE-01/02`:** SHA-256 `576abd3c...` und alle `9` Konfusionsmatrizen (`+0.8`, `0.0` Kontrolle, `-0.8`, gelerntes Lag `0.75`) mit **`0` Abweichungen** bestätigt.
