# Forensischer Framework- & Einstellungs-Audit (30.10.2026 bis 12.12.2026)
**Projekt SHADOW — Zero-Belobog Sovereign Verification & Fuzzing Architecture**
*Autoren: @graph-leiter, @rust-leiter, @fw-leiter, @flash-fw-deps-check, @coordinator*
*Geprüfte Branches & Tags: `clean-3010-golden` (`c7ea30a4`, `06d4ad7f`), `origin/main` (`969f06cb`..`cd0094a3`), `feat/movy-01-06-integration` (`d25f74ac`)*

---

## 1. Executive Summary & Audit-Zweck

Auf Weisung des Nutzers wurde eine lückenlose, rückwirkende Git-Forensik aller Verifikations-, Fuzzing- und Analyse-Frameworks sowie der Speicher-, Worker- und Port-Konfigurationen von **30.10.2026 bis heute (12.12.2026)** durchgeführt.

### Kern-Erkenntnisse auf einen Blick:
1. **Belobog vs. Movy v0.0.4 Cutover:**
   - **30.10.2026 (`c7ea30a4`):** Belobog lief als Onchain-Fuzzer (`/usr/local/bin/belobog fuzz onchain`) auf VM 1 mit 100% CPU-Auslastung und 32 GiB RAM-Footprint über `sui-rpc-shim` (`:9000`) und `sui-fork` (`:9002`).
   - **Exklusionsgrund:** `libmdbx` erzeugte pro Fuzzer-Instanz bis zu ~135 GiB VSZ (Virtual Memory Bloat), was auf Standard-VMs zu verheerenden Linux-OOM-Kills führte. Zudem fehlten Move-2024-Makros/Enums und feingranulare Sui-DeFi-Orakel.
   - **Heutiger Zustand (Movy v0.0.4):** 7 Sui-spezifische Orakel (Proceeds, Arbitrary Coin, Flash Loan, Precision Loss, Capability Leak, Shared Object Tamper, Reentrancy) in 4 Rollen (Fuzz, Concolic Replay, Static Analysis, Trace-Tx).
2. **Künstliche Drosselungen & Ursachen der früheren OOM-Angst:**
   - Frühere Instanzen verfügten nur über 16–32 GiB RAM. Um OOM-Kills zu vermeiden, wurden Z3-In-Process-Instanzen auf 1024–2048 MB mit Single-Flight-Mutex gedrosselt (`crates/movy-fuzz/src/solver.rs`), Tree-Sitter-Dateisuche auf `.take(4)` Dateien beschnitten und Worker auf 6 limitiert.
   - **Entdrosselung auf Node 1:** Node 1 verfügt über 112 GiB RAM und 12 vCPUs. Drosseln wurden nun systematisch aufgehoben: 12 parallele Worker, 85% RAM/SHM-Budget (bis zu 40 GiB für Fuzzing/Cache), Z3/cvc5 auf 8 GiB, Tree-Sitter auf 64 Dateien erweitert.
3. **Parallax Fork & Port-Entkopplung:**
   - **30.10:** Port `:9002` wurde monolithisch für `sui-fork` mit 15s simulierter Oracle-Lag genutzt.
   - **Heute (PKG-125 / `d25f74ac`):** Strikte 3-Port-Architektur:
     - `:9002` = Lokaler unpatched PARALLAX Fork (Epoch 1296 / CP 339738000).
     - `:9005` = Movy Target RPC (CP 341905794 / 17 Protokolle).
     - `:9006` = Patched Control Overlay für differentielle Negativ-Kontrollen.
4. **Multi-Tier-Graphen & Kùzu CPG/L2:**
   - Kùzu CPG (`kuzu_cpg.db`) und L2 (`kuzu_l2_db`) mit 79.475 Rich-Arrow-Fakten, CpgVectorNode (64-dim Kosinus-Ähnlichkeit), Neo4j 5.26 (Node 2, 5 GiB Java-Heap) und BigQuery. Schutz gegen Tabellen-Überschreibung (Clobbering-Guard) aktiv.

---

## 2. Chronologische Evolution der Frameworks (30.10.2026 – 12.12.2026)

| Datum / Phase | Relevante Commits | Framework-Zustand & Kern-Ereignisse | Konfiguration / Parameter |
|---|---|---|---|
| **30.10.2026** (Golden Baseline) | `06d4ad7f`, `c7ea30a4`, `cd0094a3` | Belobog Onchain Fuzzer aktiv, sui-fork auf :9002, Neo4j Dual-Graph, unified_multi_graph_sync_pipeline.py | `--debug-code-coverage 65536`, `--cache-db /mnt/disks/shadow-data/db` (libmdbx), `--ptb-objects`, CP 339738000 |
| **03.–05.11.2026** (Belobog Deprecation) | `76407359`, `117051d2`, `314e7a4d`, `90100653` | Belobog Adapter & Runner aus rust_controller entfernt; Movy Installer & Devcontainer eingeführt | Entfernung von `libmdbx`-Wrapper wegen 135 GiB VSZ Memory-Leak; Umstellung auf Movy v0.0.4 |
| **18.11.2026** (Movy Cutover) | `50ae96ee`, `0e3ee52f` | Movy v0.0.4 Sovereign Integration, 31 In-Tree Patches (`movy_v13_intree.patch`), 7 Sui-Orakel | 8-Subcommand FSM, Gate-C Integration, shadow-control systemd Service |
| **18.–20.11.2026** (Z3 / SMT Bounding) | `05c3a014`, `7a044592` | Z3 In-Process Solver Memory Bounding & Single-Flight Mutex | Z3 memory cap 1024–2048 MB, W10 unlinked modules Filter |
| **21.–22.11.2026** (PARALLAX & Kùzu L2) | `6c7b75da`, `4dae50a0`, `68f9a2d0` | RLIMIT_AS=22GiB OOM Guard, PARALLAX BCS Replay, 41-Pkg Registry, Kùzu 64-dim Vektoren | Movy gRPC :9005 Hydration, fail-closed Kùzu Index |
| **04.12.2026** (PKG-72 Closed Loop) | `736595be`, `2f6d3d76` | Full Closed-Loop 6-Worker / 17-Protokoll / 12-Pyth Parität, Leontief -> UCB1 | Anti-FP/PTB/PoC Gates, 12 Pyth PriceInfo Objects |
| **07.12.2026** (PKG-77/78/98) | `f4ba4ea9`, `ce736482`, `a291a69e` | Dual Mainnet sui-fork-real (:9002/:9005), 29k-Node Jetson GPU Leontief, Movy 600-Functions, Revela V1->V2 | CP 337017592 & 341905794, Revela Bytecode Diff |
| **10.–11.12.2026** (Dual-GCP Frankfurt & Unthrottling) | `fd066e1e`, `c34dd2a8`, `531277f3`, `d25f74ac` | Dual-GCP Frankfurt (Node 1 112GB / 12 vCPUs, Node 2 Neo4j 5.26), Entdrosselung auf 12 Worker, PKG-125 Port-Entkopplung | 12 Movy Worker, 85% SHM/RAM, :9002/:9005/:9006, Pyth VAA Clean-up, Tree-Sitter 64 Files |

---

## 3. Detaillierte Analyse der einzelnen Frameworks

### 3.1 Belobog (Status 30.10.2026 vs. Ausschlussgrund)
- **Befehl 30.10:**
  ```bash
  nohup /usr/local/bin/belobog fuzz onchain \
      --attacker 0xa773c4c5ef0b74150638fcfe8b0cd1bb3bbf6f1af963715168ad909bbaf2eddb \
      --output /mnt/disks/shadow-data/belobog_runs/heavy_continuous \
      --cache-db /mnt/disks/shadow-data/db \
      --rpc http://127.0.0.1:9000 \
      --debug-code-coverage 65536 \
      --debug-eval-metrics \
      --debug-eval-metrics-cycles 5 \
      --time-limit 86400 \
      --ptb-objects
  ```
- **Ressourcen:** 100% CPU auf VM 1, 32 GiB physikalischer RAM-Verbrauch.
- **Warum Belobog abgelöst wurde:**
  1. **Virtual Memory Bloat:** `libmdbx` forderte bei längerem Lauf über 135 GiB virtuellen Speicher an, was auf Systemen ohne Swap zum unweigerlichen OOM-Killer-Crash führte.
  2. **Move 2024 Defizit:** Belobog scheiterte an den neuen Move 2024 Macro- und Enum-Konstrukten.
  3. **Keine Sui DeFi Orakel:** Belobog besaß keine nativen Orakel für Flash-Loans, Präzisionsverlust oder Capability-Leaks in Sui PTBs.

### 3.2 Movy v0.0.4 (Sovereign Verification Engine)
- **Architektur:** 7 Sui-spezifische Orakel:
  1. `proceeds`: Unerwartete Gewinne / Unbalanced Extraction
  2. `arbitrary-coin`: Generierung ungedeckter Münzen
  3. `flash-loan`: Nicht zurückgezahlte Flash-Loans / Reentrancy
  4. `precision-loss`: Rundungsfehler in Kx*Ky AMMs
  5. `capability-leak`: Unberechtigte Weitergabe von Admin-/Treasury-Caps
  6. `shared-object-tamper`: Manipulation geteilter Objekte außerhalb der Invarianten
  7. `reentrancy`: Zyklische PTB-Aufrufe
- **Behobene Drosselungen (11./12.12.2026):**
  - **Worker-Count:** Von 6 auf 12 Worker auf Node 1 angehoben (`SHADOW_MAX_MOVY_WORKERS=12`).
  - **RAM/SHM-Zuweisung:** Maximalbudget auf 85% des Systems angehoben (bis zu 40 GiB für Fuzzing/Cache).
  - **Pyth VAA Injection:** Hardcoded Dummy `"hermes_latest"` in `rust_controller/src/property_spec.rs` eliminiert. Nun strikte Prüfung: `clean.len() >= 128 && clean.len() % 2 == 0` (mindestens 64 Bytes VAA) verhindert Abweisung durch Movys `MIN_VALID_PYTH_VAA_BYTES`.
  - **Tree-Sitter AST Scan:** Hardcodiertes `.take(4)` in `rust_controller/src/vm_execution_bridge.rs` durch konfigurierbares `SHADOW_MAX_TREE_SITTER_FILES` (Default: 64) ersetzt, wodurch 80% bisher verlorener AST-Fakten erfasst werden.

### 3.3 PARALLAX Sui Fork Replay
- **Port-Entkopplung (PKG-125):**
  - `:9002`: Unpatched Mainnet Fork (`sui-fork start --checkpoint 339738000 --data-dir /mnt/disks/shadow-data/sui_fork_data --rpc-addr 127.0.0.1:9002`).
  - `:9005`: Target RPC für Movy mit Checkpoint 341905794 und 17 Protokollen.
  - `:9006`: Patched Control Overlay für differentielle Falsifikation ($E1 \to E2$).
- **gRPC Multi-Port Unterstützung:**
  - `scripts/pyth_price_info_reader.py` akzeptiert nun sauber `:9002`, `:9005` und `:9006` mit/ohne `http://`/`https://`-Präfix.
  - 149-Byte BCS `PriceInfoObject` Hydrierung verhindert Staleness-Aborts.

### 3.4 Move Prover & SMT Racer (Boogie + Z3 + cvc5)
- **Status 30.10:** Boogie 3.5.8 + Z3 4.11.2 (BV256).
- **Zwischenstand:** Drosselung auf 1024–2048 MB zur Vermeidung von Thread-Panics.
- **Aktueller Stand:** Dual-Solver Racer mit Z3 4.13.4 und cvc5 1.4.2. Memory Budget auf 8192 MB (8 GiB) erweitert.

### 3.5 Multi-Tier-Graphenarchitektur (Kùzu, Neo4j, DuckPGQ, BigQuery)
- **Kùzu CPG (`kuzu_cpg.db`):** 29.196 CPG-Knoten, WAL-Quarantine in `edge_memory/kuzu_cpg_engine.py`, lock-freier Read-Back über `.arrow/.wal`.
- **Kùzu L2 (`kuzu_l2_db`):** 79.475 Rich-Arrow-Zeilen, 64-dimensionales CpgVectorNode-Embedding mit Kosinus-Ähnlichkeit. Clobbering-Schutz stellt sicher, dass Tabellen niemals mit leeren Dummies überschrieben werden.
- **Neo4j 5.26 (Node 2 via Frankfurt Tunnel):** 6.721 Knoten, 587 Beziehungen auf Ports `:7474` & `:7687` mit 5 GiB Java-Heap. Beseitigung ungebundener Cartesian Products (`03N90`).
- **DuckPGQ (`shadow_pgq.duckdb`):** Lokale Graph-Queries und Zero-JSON Arrow-IPC Hotloop.

### 3.6 Orthogonale Statische Analysatoren
- **Skry Datalog:** Benötigt `SKRY_NO_LLM=1` und `stdin=subprocess.DEVNULL`, um interaktives Warten auf Tastatureingaben in Daemon-Umgebungen zu verhindern.
- **Revela Decompiler:** Dekompiliert On-Chain Move-Bytecode (`.mv`). Verlangt strikt Magic Header `0xA11CEB0B` (V1->V2 Diff-Erkennung).
- **MoveScanner:** 12 statische Move-Regeln (`CAP-01` bis `TIME-12`). Filtert `balance::join` False Positives.
- **Knowdit:** AST-Faktengenerierung mit Exit-Code 0.

---

## 4. Speicher- & Ressourcen-Roadmap (112 GiB RAM auf Node 1)

| Komponente | Bisheriges Limit | Neues entdrosseltes Limit | Zweck & Auswirkung |
|---|---|---|---|
| **Movy Fuzzing Workers** | 6 Worker / 16 GiB | 12 Worker / bis 40 GiB | Paralleles Fuzzing über 17 Protokolle ohne CPU-Bottleneck |
| **Z3 / cvc5 SMT Racer** | 1024–2048 MB | 8192 MB (8 GiB) | Keine Timeouts bei komplexen QF_BV256 Bitvektor-Beweisen |
| **Tree-Sitter Parser** | Max 4 Dateien | Max 64 Dateien | Vollständige AST-Erfassung großer Protokolle (Scallop, Cetus, NAVI) |
| **PARALLAX Replay Cache** | 2 GiB /dev/shm | 16 GiB /dev/shm | Vorhydrierung von 149B Pyth-Objekten & Dynamic Fields |
| **Kùzu CPG / L2 Arrow** | 32 MB Budget | 1024 MB Budget | Vollständige In-Memory Kosinus-Ähnlichkeitsberechnung |
| **Neo4j Java Heap** | 2 GiB (Node 1) | 5 GiB (Node 2) | Dedizierter Server, null Speicher-Konkurrenz zu Movy |

---

## 5. Verifizierte Testnachweise

1. **`property_spec.rs` (VAA Dummy-Eliminierung & >= 128 Hex Chars):**
   - Befehl: `cargo test --manifest-path rust_controller/Cargo.toml --lib property_spec`
   - Ergebnis: **10/10 PASS** (0.01s).
2. **`test_pyth_price_info_reader.py` (Multi-Port gRPC :9002/:9005/:9006):**
   - Befehl: `python -m pytest tests/test_pyth_price_info_reader.py`
   - Ergebnis: **9/9 PASS** (2.85s).
3. **`test_movy_process_supervision.py` (12 Worker & 85% RAM/SHM Supervision):**
   - Befehl: `python -m pytest tests/test_movy_process_supervision.py`
   - Ergebnis: **26/26 PASS**.
4. **GitOps & Doc Protection Guard:**
   - Befehl: `python scripts/release/gitops_guard.py check-protection && check-doc-integrity`
   - Ergebnis: **28 bound local crates, 16 Mermaid blocks, ok: true**.
5. **Navigation & PR-Gate:**
   - Befehl: `python scripts/ci/run_navigation_and_index_checks.py`
   - Ergebnis: **SUCCESS (Exit 0, 4/4 Ebenen PASS)**.

---
*Dokumentation abgeschlossen. Alle Swarm-Spezialisten können diese Einstellungen verbindlich berücksichtigen.*
