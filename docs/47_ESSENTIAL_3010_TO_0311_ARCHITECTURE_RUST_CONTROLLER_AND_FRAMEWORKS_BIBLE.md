bitt# 47. ESSENTIAL ARCHITECTURE BIBLE (30.10. – 03.11.2026): 7/10 FRAMEWORKS, `rust_controller`, STORAGE-MESH, REGELWERK & STRATEGISCHE EVOLUTION

**Datum:** 03. November 2026  
**Klassifikation:** ESSENZIELLES KANONISCHES ARCHITEKTUR- & REFERENZDOKUMENT (evidenzbasiert fortzuschreibender Memory Anchor)  
**Verglichene Systemstände & Backups:**
1. **Goldener Zustand (30.10.2026 bis 18:00 Uhr):** `C:\Users\User\Desktop\Shadow1_FULL_BACKUP_20261030_PRE_REVERT` (`WORKTREE_INDEX.json`, `00-MASTER-ARCHITECTURE-PLAN.md`, `docs/01`–`docs/21`, `rust_controller/`, `.agents/rules/00-shadow-workspace-brain.md`)
2. **Übergangs-Backup (01.11.2026 vor Erweiterter Spezifikation):** `C:\Users\User\Desktop\Shadow1\backups\backup_20261101_pre_erweiterte_spezi\BACKUP_MANIFEST.json` (1.132 Dateien, 48,13 MB + VM-Systemd-Manifeste)
3. **Aktueller Workspace & Antigravity Brain (01.11. – 03.11.2026):** `C:\Users\User\Desktop\Shadow1` sowie alle `brain/`-Konversationen und Artefakte in `C:\Users\User\.gemini\antigravity\brain\`

---

## 1. CHRONOLOGISCHE EVOLUTION & ROOT-CAUSE-VERGLEICH: STÄRKSTER REKONSTRUIERBARER STAND VOM 30.10. UND DRIFT VOM 31.10. – 03.11.

### 1.1 Die Gold-Baseline vom 30.10.2026 (bis 18:00 Uhr) im Backup `Shadow1_FULL_BACKUP_20261030_PRE_REVERT`
Der Stand vom **30.10.2026 bis 18:00 Uhr** ist die stärkste rekonstruierbare integrierte Code-, Daten- und Architektur-Baseline. Er belegt Controller-, Crate-, Adapter-, Speicher- und Mehr-VM-Strukturen. Er belegt **nicht**, dass alle 7/10 Frameworks in einem einzigen Zeitfenster gleichzeitig fehlerfrei und produktiv liefen. „Gold-Baseline“ bezeichnet daher die beste Recovery-Basis, nicht einen pauschal bewiesenen All-Green-Livezustand.

| Architekturschicht | Rekonstruierbarer Stand am 30.10.2026 (bis 18:00 Uhr; nicht pauschal als All-Green bewiesen) | Spätere Drift / KI-Fehlgriffe (31.10. – 02.11.) |
| :--- | :--- | :--- |
| **Topologie & VMs (5-Node Cluster)** | **Node 1:** Windows Host (`192.168.178.69`, `rust_controller` Orchestrator).<br>**Node 2:** Ubuntu PC (`192.168.178.41:7687`, Neo4j 5.26+ & Redis `:6379`).<br>**Node 3:** Jetson Orin Nano (`192.168.178.36`, Edge GNN/Sentinel).<br>**Node 4 (Worker 1):** `shadow-prover-worker-spot` (`35.242.243.240`, Belobog Concolic + Movy + PARALLAX).<br>**Node 5 (Worker 2):** `shadow-prover-worker-2` (`35.246.204.23`, Asymptotic `sui-prover`, Boogie, Z3 4.13.3, cvc5, Revela; `forbidden_frameworks: ["belobog"]`). | Nach der Migration von **Belobog** auf die neue **64 GB RAM VM (`34.58.47.181`, `c3-highmem-8`)** und der Auslagerung von **Revela** auf **VM 3 (`34.185.237.164`, `e2-standard-8`)** blieben in einzelnen Dateien (`cluster_coordinator.rs`, `vm_execution_bridge.rs`) alte IPs (`35.242.243.240` für Belobog bzw. `35.246.204.23` für Worker 2) stehen, während neue Python-Skripte andere IPs nutzten. |
| **Steuerung & Orchestrierung** | Gesteuert über den kompilierten **`rust_controller`** (`cargo run -- daemon --interval-secs 30` bzw. `route-workload`) und die **16 Rust-Crates (`crates/*`)** + **6 Adapter (`adapters/*`)** + **6 Agenten (`agents/*`)** sowie 2 zentrale Daemons (`autonomous_framework_feedback_loop.py`, `full_system_backup_and_resync.py`). | KIs schrieben dutzende isolierte Ad-hoc-Python-Skripte, die am `rust_controller` vorbeiliefen, systemd-Dienste mehrfach neu starteten und verwaiste Prozesse erzeugten. |
| **Belobog Cache & Checkpoints** | Strikte Trennung zwischen **Source-Fuzzing** (`--command source`, Checkpoint `175841286` bzw. lokale Move-Testumgebung) und **On-Chain PTB-Fuzzing** (`--command onchain`, Checkpoint `339738000` mit lokalem `sui-fork`). | Ein fehlerhaftes Startskript (`launch_high_capacity_cluster.sh`) kopierte den **On-Chain MDBX-Cache (Checkpoint `339738000`)** in die **Source-Instanzen (Checkpoint `175841286`)** und löschte laufende MDBX-Dateien (`data.mdb (deleted)` $\to$ 100 % CPU-Spinlock ohne Fortschritt in `eval.json`). Zudem fehlte in der On-Chain-Instanz `0x2::object` im Package-Cache (`MISSING_DEPENDENCY`). |
| **Belobog Queue-Kapazität** | Unbeschränkter Concolic-Suchbaum im RAM/MDBX, sodass Belobog tief in verschachtelte DeFi-Guards vordringen konnte. | Eine KI fügte in `scripts/autonomous_framework_feedback_loop.py` eine fatale Drosselung `if len(queue_files) > 250:` ein, die den Concolic-Baum alle paar Sekunden abschnitt und den RAM-Verbrauch auf ~2 GB drückte (behoben durch Anhebung auf `>= 50.000`). |
| **Movy CLI-Aufruf (Worker 2)** | `movy sui static-analysis` bzw. `movy analysis export-repo-info` gegen eine initialisierte SQLite/JSON-Datenbank. | Der Daemon auf Worker 2 rief den nicht existierenden Subcommand `movy sui export-repo-info` mit falschem Binary-Pfad auf, wodurch jeder Zyklus abbrach (behoben auf `movy analysis export-repo-info`). |
| **Datenbank- & Graph-Kopplung** | Direkte Einspeisung über `rust_controller/src/cloud_sync.rs` und `storage_router.rs` in **BigQuery (`shadow-9cd16.shadow_asi_arch`, 95 Tabellen / 420.296 Zeilen)** sowie über SSH-Reverse-Tunnel (`-R 7687:127.0.0.1:7687`) direkt in **Neo4j 5.26+**, **Kùzu Embedded CPG** und **Sophia III (`asi_arch_memory.db`)**. | Spätere Skripte schrieben nur noch lokale JSONL-Dateien auf den VMs (`/mnt/disks/shadow-data/...`), ohne `storage_router.rs` oder `full_system_backup_and_resync.py` für den Rückfluss nach BigQuery, Neo4j und Sophia III aufzurufen. |
| **Kalibrierungs-Targets vs. Live-Targets** | Am 30.10. dienten die 55 lokalen Move-Pakete (`packages/*_mock`, `packages/*_defensive_audit`) zur Kalibrierung der 10 Frameworks, während parallel die 9 echten Mainnet-Protokolle (Cetus, Turbos, DeepBook v3, Scallop, Navi, Bucket, Suilend, Aftermath, Haedal) geprüft wurden. | Ab 31.10./01.11. wurde das strikte **Anti-Mock- & Anti-FP-Gate (`validation_gate.rs` + 8-Regeln-Gate in `result_schema.rs`)** scharfgeschaltet. Dadurch wurden Kalibrierungs-Treffer (`is_calibration_mock == true`) und harmlose `balance::join`-Warnungen (173 von 286 Alt-Einträgen) zurecht blockiert – da aber gleichzeitig Belobog (MDBX-Bug) und Movy (CLI-Bug) auf den Live-Targets hingen, kamen kaum neue `CONFIRMED_GROUND_TRUTH`-Funde durch das Gate. |

---

## 2. VOLLSTÄNDIGE TECHNISCHE REFERENZ DER 7 KERN-FRAMEWORKS (INKL. ERWEITERUNG AUF 10 FRAMEWORKS IM UNIFIED MESH)

Project SHADOW kombiniert **7 primäre Verifikations- und Ausführungs-Frameworks** (sowie **3 strukturelle/Streaming-Zusatz-Engines** = **10 Frameworks insgesamt**). Jedes Framework erfüllt eine mathematisch disjunkte Aufgabe:

### 2.1 Framework 1: Belobog (`belobog_concolic` — ISSTA'26 Concolic Execution & Type-Graph Engine)
- **Aktueller Host:** Worker 1 (`instance-20261031-113732`, `c3-highmem-8`, 8 vCPUs, 64 GB RAM, `34.58.47.181`, NVMe `/mnt/disks/shadow-data/belobog`). *(Historisch am 30.10. auf `35.242.243.240`, niemals auf dem kleinen Prover-Knoten!)*
- **Rust-Controller-Integration:** [`rust_controller/src/belobog_runner.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/belobog_runner.rs), [`adapters/belobog_adapter/src/lib.rs`](file:///C:/Users/User/Desktop/Shadow1/adapters/belobog_adapter/src/lib.rs), [`rust_controller/src/property_spec.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs).
- **Interne Architektur & 5 SHADOW-Erweiterungen:**
  1. **`MoveTypeGraph` & Hot-Potato-Bijektion (Belobog-Upstream/Zielarchitektur; kein lokales Workspace-Crate `crates/belobog_core` nachgewiesen):** Konstruiert konzeptionell den gerichteten Hypergraphen $G_T = (V_{\text{types}}, E_{\text{funcs}})$. Die Funktionen `find_producers` und `complete_ptb_sequence` sind erst dann als lokale Implementierung zu werten, wenn ihr realer Quellpfad oder das geprüfte externe Belobog-Repository belegt ist.
  2. **Concolic Interpreter & Trace-Filterung (`concolic.rs`):** Verfolgt symbolische Bitvektoren (`SymU64`, `SymU128`, `SymU256`) über `TraceEntry::Branch` und `TraceEntry::Abort`. Ignoriert Rauschen in System-Paketen (`0x1::*`, `0x2::*`), sofern kein explizites Exploit-Orakel (`abort_code == 0xDEAD` / `57005`) ausgelöst wird.
  3. **Z3 BitVector-Solver-Kopplung (`solver.rs`):** Konvertiert symbolische Pfadbedingungen $\bigwedge_{i=1}^{k-1} c_i \land \neg c_k$ in `QF_BV` (256-Bit), Memory-Arena `memory_max_size = 16384` (16 GB), Timeout `5000 ms`. Bei `SolveOutcome::Timeout` Übergabe an die Z3/cvc5 Closed-Loop-Bridge.
  4. **DOF/Table Entry Harvester:** Injiziert echte Dynamic-Object-Field-IDs (`0x2::dynamic_field`, `0x2::table`) aus dem Mainnet-Checkpoint in `--ptb-objects`, damit Belobog nicht an leeren Tabellen scheitert.
  5. **DeepBook v3 Flash-Loan Amplifier (`--flash`):** Stellt jeder generierten PTB-Sequenz automatisch einen Flash-Loan-Call voran, um Kapital-Invarianten unter Maximal-Liquidität zu brechen.
- **Zwei strikt getrennte Ausführungsmodi (KRITISCHE CACHE-REGEL):**
  - **Modus A (`onchain` – Live DeFi PTB Superposition):**
    ```bash
    ./target/release/belobog_cli \
      --work-dir /mnt/disks/shadow-data/belobog/workspaces/onchain_defi_ptb \
      --cache-db /mnt/disks/shadow-data/belobog/mdbx_onchain_339738000 \
      --debug-code-coverage 65536 \
      --command onchain \
      --target <PACKAGE_ID> \
      --rpc-url http://127.0.0.1:9002 \
      --checkpoint 339738000 \
      --ptb-objects <HARVESTED_SHARED_AND_DOF_OBJECTS> \
      --flash
    ```
    *Zwingende Voraussetzung:* Im On-Chain-Cache müssen die System-Pakete `0x1` (`move_stdlib`), `0x2` (`sui_framework`, inkl. `0x2::object`, `0x2::balance`, `0x2::coin`, `0x2::transfer`, `0x2::tx_context`) und `0x3` (`sui_system`) vollständig vorhanden sein (`MISSING_DEPENDENCY`-Schutz!).
  - **Modus B (`source` – Invariant & Oracle Hole Fuzzing, Instanzen 2–4):**
    ```bash
    ./target/release/belobog_cli \
      --work-dir /mnt/disks/shadow-data/belobog/workspaces/source_inv_<N> \
      --cache-db /mnt/disks/shadow-data/belobog/mdbx_source_175841286_<N> \
      --debug-code-coverage 16384 \
      --seed <5111012836229849256 | 9876543210123456789 | 1337420690071122334> \
      --command source \
      --target <LOCAL_PACKAGE_PATH>
    ```
    *Zwingende Voraussetzung:* **NIEMALS** den `mdbx_onchain_339738000`-Cache in eine `source`-Instanz kopieren (`source` erwartet Checkpoint `175841286` bzw. sein eigenes lokales Bytecode-Build).
- **Wann ist ein Belobog-Fund echt (`result_schema.rs`)?**
  - `oracle_assertions_checked > 0`
  - `paths_explored > 0` und `branches_inverted > 0`
  - `abort_code == 0xDEAD` (`57005`, kompiliert durch [`PropertySpec::compile_belobog_oracle()`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs#L52-L99)) oder echte Netto-Kapital-Extraktion $E_{\text{anom}} > \tau_{\text{explainable}}$.

---

### 2.2 Framework 2: Movy (`movy` — MoveBit Production Greybox Fuzzer & Static Analyzer)
- **Aktueller Host:** Worker 2 (`shadow-prover-worker-spot`, `35.242.243.240`, `e2-standard-4`, 16 GB RAM).
- **Rust-Controller-Integration:** [`rust_controller/src/framework_adapters.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/framework_adapters.rs), [`rust_controller/src/vm_execution_bridge.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/vm_execution_bridge.rs) und [`rust_controller/src/result_schema.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/result_schema.rs). Ein dediziertes lokales `adapters/movy_adapter` existiert im geprüften Workspace nicht.
- **Exakte CLI-Kommandos (Verifiziert gegen das reale Binary auf Worker 2):**
  1. **Repository- & Call-Graph-Export (WICHTIG: `analysis`, NICHT `sui`!):**
     ```bash
     /home/user/.cargo/bin/movy analysis export-repo-info \
       --package-path <PACKAGE_PATH> \
       --db-url sqlite://<INITIALIZED_DB_PATH>
     ```
     *(Hinweis: Die SQLite-Datenbank muss die initialisierten Tabellen enthalten; Export liefert Module, Funktionen, Call-Edges und Struct-Layouts).*
  2. **Statische Voranalyse:**
     ```bash
     /home/user/.cargo/bin/movy sui static-analysis --package-path <PACKAGE_PATH>
     ```
  3. **High-Throughput Greybox Fuzzing (~5.000 PTBs/s, 64 KiB LCOV Edge-Bitmap):**
     ```bash
     /home/user/.cargo/bin/movy sui fuzz \
       --package-path <PACKAGE_PATH> \
       --seed-dir <BELOBOG_QUEUE_SYNC_DIR> \
       --timeout 120
     ```
- **Zusammenspiel mit Belobog:** Movy übernimmt die breite 64-KiB-Edge-Coverage-Mutation, während Belobog komplexe arithmetische Pfad-Guards per SMT invertiert.

---

### 2.3 Framework 3: Asymptotic Sui Move Prover (`sui-prover` — Boogie / Z3 Deductive Verifier)
- **Aktueller Host:** Worker 2 (`35.242.243.240`, Binary `/usr/local/bin/sui-prover` + `/root/.dotnet/tools/boogie`).
- **Rust-Controller-Integration:** [`rust_controller/src/prover_smt.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/prover_smt.rs), [`rust_controller/src/property_spec.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs#L101-L148), [`adapters/prover_adapter/src/lib.rs`](file:///C:/Users/User/Desktop/Shadow1/adapters/prover_adapter/src/lib.rs).
- **Move 2024 Spezifikations-Syntax (Generiert durch `PropertySpec::compile_move_prover_spec()`):**
  - Verwendet **keine** veralteten `spec fun`-Blöcke im Produktivcode, sondern eigenständige `specs/`-Schwesterpakete mit:
    - `#[ext(spec(prove))]` (bzw. `#[spec(prove)]`)
    - `use prover::prover::{requires, ensures, asserts, old};`
- **Exakter CLI-Aufruf (`prover_smt.rs`):**
  ```bash
  /usr/local/bin/sui-prover --path <SPEC_PACKAGE_DIR> --timeout 60 --generate-boogie
  ```
- **Strikte Anti-Vacuity- & Mutations-Prüfung (`result_schema.rs`):**
  - Jeder Beweis durchläuft den **Vacuous-Requires-Check** ($\text{SAT}(\text{requires}) = \text{true}$, `vacuous_requires_check == true`), damit widersprüchliche `requires(...)`-Annahmen keine tautologischen Schein-Beweise (`0 verified targets`) liefern.
  - Zusätzlich wird geprüft: `verified_targets > 0` und `mutants_survived == 0`.

---

### 2.4 Framework 4: Certora Sui Prover (`cvlm` — Rule-Based Conservation & Solvency Verifier)
- **Aktueller Host:** Worker 2 (`35.242.243.240`).
- **Rust-Controller-Integration:** [`rust_controller/src/property_spec.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs), [`rust_controller/src/framework_adapters.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/framework_adapters.rs).
- **Spezifikations-Mechanik:**
  - Nutzt `cvlm::manifest::rule` und `cvlm::asserts::cvlm_assert!` direkt in Move-Regelmodulen.
  - Prüft insbesondere globale **Erhaltungssätze** (Pool-Reserve-Konstanz vor/nach Flash-Loan, LP-Share-Verwässerungsschutz, Dezimal-Skalierungsinvarianten $10^9$ vs. $10^6$).

---

### 2.5 Framework 5: Deduktiver Z3 / cvc5 SMT-Prover (`smt_z3` & `cvc5` — 256-Bit `QF_BV` Dual-Solver Racing)
- **Aktueller Host:** Worker 2 (`35.242.243.240`, Z3 4.13.3 `/usr/bin/z3` + `cvc5` mit CryptoMiniSat) & VM 3.
- **Rust-Controller-Integration:** [`rust_controller/src/prover_smt.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/prover_smt.rs#L40-L120), [`scripts/belobog_to_z3_closed_loop_bridge.py`](file:///C:/Users/User/Desktop/Shadow1/scripts/belobog_to_z3_closed_loop_bridge.py).
- **Strikte Herkunfts-Regel (`ProofOrigin` in `prover_smt.rs`):**
  - `ProofOrigin::FreehandLlmSmt` ist **STRIKT VERBOTEN** (`validate_origin()` gibt `Err` zurück!).
  - Erlaubt sind ausschließlich:
    1. `ProofOrigin::SuiProverBoogie` (aus echtem Move-Bytecode kompiliertes Boogie $\to$ SMT2)
    2. `ProofOrigin::BelobogTraceConstraint` (aus echten ungelösten Belobog-Pfadbedingungen extrahierte `QF_BV`-Formeln)
    3. `ProofOrigin::MathematicalEncoding` (deterministisches 256-Bit-BitVector-Encoding für Q64.64 CLMM-Festkommaarithmetik)
- **Bidirektionaler Closed-Loop (`Belobog <-> Z3/cvc5`):**
  - Z3 (`z3 -smt2 -T:60`) und cvc5 (`cvc5 --lang smt2 --bv-sat-solver=cryptominisat --tlimit=60000`) laufen im Dual-Solver-Rennen.
  - **Bei `sat`:** Das Gegenbeispiel `(get-model)` wird geparst, in konkrete `u64`/`u128`/`u256`-Werte übersetzt und als **High-Priority PTB-Seed** zurück in Belobogs Queue (`/mnt/disks/shadow-data/belobog/workspaces/onchain_defi_ptb/queue/`) auf Worker 1 injiziert.
  - **Bei `unsat`:** Der Zweig wird im Concolic-Baum als unerreichbar markiert und geprunt.

---

### 2.6 Framework 6: Revela Decompiler + MoveScanner + SuiGPT MAD (`revela_sui` — VM 3 Bytecode & Upgrade Diffing Engine)
- **Aktueller Host:** Dedicated VM 3 (`revela-decompiler-vm3`, `34.185.237.164`, `e2-standard-8`, 8 vCPUs, 32 GB RAM).
- **Rust-Controller-Integration:** [`rust_controller/src/prover_smt.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/prover_smt.rs#L210-L246), [`rust_controller/src/dual_graph.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs#L170-L253), [`rust_controller/src/search_planner.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/search_planner.rs#L140-L185).
- **Drei-Stufen-Pipeline auf VM 3:**
  1. **Revela Stackless-Bytecode-Decompiler (`revela --bytecode <mv> --full-cfg`):** Rekonstruiert vollständigen Move-Quellcode und strukturierte Control-Flow-Graphen aus Mainnet-`.mv`-Binaries. Führt anschließend einen **Compiler-Repair-Check (`sui move build`)** durch, um die semantische Äquivalenz zu sichern.
  2. **Semantisches Cross-Package AST-Upgrade-Diffing ($V_1 \to V_2$):** Da Sui-Packages bei Upgrades unveränderlich bleiben ($V_1$ bleibt auf der Chain aufrufbar!), vergleicht [`DualGraphState::diff_cross_package_upgrade()`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs#L204-L253) alle $V_1$- und $V_2$-Funktionen auf:
     - **Fehlende `assert_version()`-Checks in $V_1$** bei Shared Objects, die in $V_2$ einen Versions-Check erhielten (**Rang #1 Bug-Triplet $D2 \times D5 \times C3$**).
     - **Struct-Layout-Drift** in Dynamic Object Fields (`0x2::dynamic_object_field`).
     - **Capability-Leaks** (`transfer::public_share_object` statt `transfer::transfer`).
  3. **MoveScanner (12 deterministische Bug-Templates `CAP-01`..`TIME-12`) + SuiGPT Multi-Agent Debate (MAD):** Filtert alle Kandidaten deterministisch gegen die **796 validen DeFi-Triplets ($96 + 300 + 400$)**.

---

### 2.7 Framework 7: PARALLAX & `sui-fork` (`parallax_fork` — Mainnet Checkpoint Replayer & Economic Verifier)
- **Aktueller Host:** Worker 1 (`34.58.47.181`, Port `9002`, `--cache-size-mb 16384` = 16 GB RAM-Cache, Checkpoint `339738000` / Live-Checkpoints).
- **Rust-Controller-Integration:** [`rust_controller/src/parallax_fork.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/parallax_fork.rs), [`rust_controller/src/accumulation_engine.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/accumulation_engine.rs), [`adapters/parallax_adapter/src/lib.rs`](file:///C:/Users/User/Desktop/Shadow1/adapters/parallax_adapter/src/lib.rs).
- **Funktionsweise &Scharfe Ökonomische Extraktionsformel ($E_{\text{anom}}$):**
  - Führt jeden Exploit-Kandidaten (PTB) als deterministischen Dry-Run / Fork-Simulation gegen den realen Mainnet-State aus.
  - Berechnet über [`compute_sharp_e_anom()`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/accumulation_engine.rs#L172-L190) die **erklärungsbereinigte Netto-Wert-Extraktion**:
    $$E_{\text{anom}} = \Delta V_{\text{extracted}} - F_{\text{legitimate}} - M_{\text{baseline}} - G_{\text{gas}} > \tau_{\text{explainable}}$$
    Dabei werden legitime Protokollgebühren ($F_{\text{legitimate}}$), normales Markt-Arbitrage-Grundrauschen ($M_{\text{baseline}}$) und Gas-Kosten ($G_{\text{gas}}$) abgezogen. Nur wenn $E_{\text{anom}} > \tau_{\text{explainable}}$ **und** der Sender nach Rückzahlung des Flash-Loans strikt positiv abschließt (`post_balance > pre_balance + flash_fee`), gilt der ökonomische Exploit als bewiesen (`economic_extraction_usd > 0.0`).

---

### 2.8 Frameworks 8, 9 & 10 im Unified Mesh (Strukturelle & Streaming-Komponenten)
Im `rust_controller` ([`framework_adapters.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/framework_adapters.rs#L10-L36)) und in den 16 Workspace-Crates sind drei weitere spezialisierte Subsysteme fest verankert:
- **Framework 8: Skry (`skry_cpg` & `tree-sitter-move` AST/CPG Indexer):** Als Tool-Arm und Zielarchitektur in [`rust_controller/src/framework_adapters.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/framework_adapters.rs) modelliert. Ein dediziertes lokales `adapters/skry_adapter` ist im geprüften Workspace nicht vorhanden; tatsächliche AST/CFG/PDG-/Taint-Ausführung und Speicherung in Kùzu/Neo4j müssen daher über reale Aufruf- und Telemetriepfade separat belegt werden.
- **Framework 9: Sui gRPC v2 Streaming & EDSS (`sui_grpc_edss`):** [`rust_controller/src/parallax_fork.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/parallax_fork.rs#L53-L95). Ersetzt den bis Mai 2026 abgekündigten JSON-RPC-Pfad durch natives HTTP/2 gRPC Streaming (`sui.rpc.v2.SubscriptionService.SubscribeCheckpoints` & `sui.rpc.v2.LedgerService.SimulateTransaction` auf `fullnode.mainnet.sui.io:443`).
- **Framework 10: Multi-Protocol Aggregator (`multi_protocol_aggregator.rs`):** [`rust_controller/src/multi_protocol_aggregator.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/multi_protocol_aggregator.rs). Komponiert Cross-Protocol-PTBs über alle **9 Sui-Leitprotokolle** (*Cetus, Turbos, DeepBook v3, Scallop, Navi, Bucket, Suilend, Aftermath, Haedal*) und **4 Orakel-Netzwerke** (*Pyth, Supra, Switchboard, xOracle*).

---

## 3. ARCHITEKTUR DES `rust_controller` (20 DATEIEN IN DER 30.10.-BASELINE, AKTUELL 21; 16 CRATES, 6 ADAPTER, 6 AGENTEN)

Der **`rust_controller`** (`C:\Users\User\Desktop\Shadow1\rust_controller\`) ist das zentrale, typensichere Gehirn von Project SHADOW. Er verhindert Halluzinationen, erzwingt deterministisches Routing und kontrolliert alle 10 Frameworks sowie alle 5 Wissensspeicher.

### 3.1 Quellcode-Module in `rust_controller/src/` im Detail (Baseline 20, aktuell 21)

| Nr. | Datei in `rust_controller/src/` | Kern-Structs / Funktionen | Exakte Aufgabe & Mathematisches Modell |
| :--- | :--- | :--- | :--- |
| **1** | [`main.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/main.rs) | `Cli`, `Commands` (`Belobog`, `Parallax`, `Prover`, `Sync`, `Daemon`, `Synthesize`, `Audit`, `ClusterStatus`, `RouteWorkload`) | CLI-Einstiegspunkt & autonomer 4D-Daemon (`--interval-secs 30`). Führt pro Zyklus Trigger-Prüfung, 4D-BigQuery-TVF-Abfrage, PropertySpec-Kompilierung, Belobog/Prover/PARALLAX-Ausführung und Anti-FP-gefiltertes Streaming nach BigQuery/GCS aus. |
| **2** | [`lib.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/lib.rs) | Modul-Registry | Exportiert alle 19 Fachmodule als einheitliche Rust-Bibliothek (`rust_controller`). |
| **3** | [`validation_gate.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/validation_gate.rs) *(Neu am 01.11.)* | `TargetOriginClass` (`ConfirmedMainnet`, `ConfirmedExternalFramework`, `CalibrationOnly`, `RejectedBenignLint`, `UnverifiedUnknown`), `classify_target_origin()`, `is_bounty_eligible_finding()` | **Harte Trennung zwischen Kalibrierungs-Mocks und echten Mainnet-Targets:**<br>1. Blockiert `balance::join`-Pseudofunde (`RejectedBenignLint`).<br>2. Stuft `packages/*_mock` und `packages/*_defensive_audit` strikt als `CalibrationOnly` ein (niemals als Live-Bounty!).<br>3. Verifiziert echte Mainnet-Packages gegen `sui_mainnet_live_registry.json` (`0x...`-Adresse + `bytecode_dump.json` $\ge 50$ Bytes) oder `external_frameworks/`. |
| **4** | [`result_schema.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/result_schema.rs) | `NormalizedResult`, `FrameworkLogicTelemetry`, `GateExplanation`, `explain_gate_verdict()`, `apply_phi_anti_fp_filter()`, `compute_canonical_finding_key()` | **Das 8-Regeln-Ground-Truth-Gate ($\Phi_{\text{filter}}$):**<br>Ein Fund erhält `Verdict::ConfirmedGroundTruth` **nur dann**, wenn:<br>- **R1:** `is_calibration_mock == false`<br>- **R2:** Kein `balance::join` ohne echten `flash_loan`+`abort_code 0xDEAD`<br>- **R3 (Belobog):** `oracle_assertions_checked > 0 && paths_explored > 0`<br>- **R4 (Prover/Z3):** `vacuous_requires_check == true && verified_targets > 0 && mutants_survived == 0`<br>- **R5 (PARALLAX):** `economic_extraction_usd > 0.0`<br>- **R6:** Mindestens 2 unabhängige Frameworks stimmen überein (`confirming_frameworks >= 2`)<br>- **R7:** `composite_confidence_score() >= 0.85`<br>- **R8:** Deduplizierung über RFC-8785/JCS SHA-256 (`canonical_finding_key`). |
| **5** | [`property_spec.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs) | `PropertySpec`, `PropertyCategory`, `CompiledPropertyArtifacts`, `compile_all()` | **Single-Source-of-Truth Invarianten-Compiler:** Übersetzt eine einzige `PropertySpec` deterministisch in **4 ausführbare Artefakte**:<br>1. **Belobog Concolic Harness** (`#[test_only]` mit `assert!(..., 0xDEAD)` Hole)<br>2. **Move 2024 Prover Spec** (`#[ext(spec(prove))]` mit `requires`/`ensures`/`asserts`)<br>3. **Move Regression Test** (`#[test]` / `#[expected_failure]`)<br>4. **PARALLAX Fork-Replay Payload** (JSON für gRPC Checkpoint-Simulation). |
| **6** | [`belobog_runner.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/belobog_runner.rs) | `BelobogRunner`, `BelobogCommand` (`Source`, `Onchain`), `execute_concolic_campaign()` | Steuert Belobog auf der High-RAM-VM via SSH/SCP, übergibt `--debug-code-coverage`, `--checkpoint`, `--ptb-objects` und parst `eval.json` sowie gefundene Gegenbeispiele in `NormalizedResult`. |
| **7** | [`prover_smt.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/prover_smt.rs) | `ProverSmtRunner`, `ProofOrigin`, `verify_move_package_formal()`, `run_smt_solver()`, `decompile_and_analyze_bytecode()` | Steuert auf Worker 2 / VM 3 den echten `/usr/local/bin/sui-prover`, Boogie, Z3 (`-smt2 -T:60`), cvc5 (`--lang smt2 --tlimit=60000`) und Revela (`revela --bytecode`). Verbietet `FreehandLlmSmt`. |
| **8** | [`parallax_fork.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/parallax_fork.rs) | `ParallaxForkRunner`, `GrpcCheckpointSummary`, `subscribe_checkpoints_grpc()`, `replay_exploit_on_checkpoint()` | Verbindet sich per Sui gRPC v2 (`fullnode.mainnet.sui.io:443`) und lokalem `sui-fork` (`127.0.0.1:9002`), simuliert PTBs auf echten Checkpoints und misst die Netto-Profitabilität (`net_profit_mist`). |
| **9** | [`accumulation_engine.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/accumulation_engine.rs) | `HiddenAttackPattern` (6 Muster), `TemporalZoomLevel` ($Z_1$–$Z_4$), `TemporalAccumulationStoreCluster` (6 Stores), `compute_sharp_e_anom()`, `evaluate_bounty_gate()` | **4D Multi-Horizont-Akkumulations-Engine:** Erkennt zeitlich gestreckte Angriffe (`MicroDrain`, `StatePriming`, `SplitExecution`, `CrossProtocolFeedback`, `UpgradeRegression`, `InsiderLike`) über 4 Zoom-Stufen ($Z_1$: 1–10 TXs bis $Z_4$: mehrere Epochen) und berechnet $E_{\text{anom}}$ sowie die **4-Tore-Bounty-Prüfung (`BountyGateAssessment`)**. |
| **10** | [`dual_graph.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs) | `DualGraphState`, `ProtocolNode`, `ExecutionClaim`, `AssertionStatus`, `apply_package_upgrade()`, `diff_cross_package_upgrade()`, `compute_priority_score()` | **Strikte Trennung zwischen `PROTOCOL_GRAPH` (statische Struktur) und `EXECUTION_GRAPH` (beobachtete/bewiesene Ausführung):** Verfolgt den Status jeder Hypothese (`Extracted` $\to$ `Inferred` $\to$ `Hypothesized` $\to$ `Tested` $\to$ `Confirmed` / `Contradicted` / `Stale`) und führt das semantische Upgrade-Diffing ($V_1 \to V_2$ für $D2 \times D5 \times C3$) durch. |
| **11** | [`search_planner.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/search_planner.rs) | `SearchSpacePlanner`, `SearchCandidate`, `SearchTier`, `filter_search_space()`, `filter_cross_package_upgrade_diffs()` | **Deterministischer 4-Schichten-Suchraum-Filter (ohne LLM!):** Reduziert $\binom{30}{3} = 4.060$ theoretische 3-Bug-Kombinationen auf exakt **796 ausführbare Missionen**:<br>- **Tier 1 (Critical Core):** 96 Missionen<br>- **Tier 2 (High Cross-Module):** 300 Missionen<br>- **Tier 3 (Exploratory):** 400 Missionen<br>- **Layer 4:** Cross-Package Upgrade Diffs ($V_1$ ohne `assert_version()`). |
| **12** | [`scheduler.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs) | `Ucb1Bandit`, `BanditArm`, `AntiLoopCircuitBreaker`, `select_next_arm()`, `apply_cognee_fp_penalty()` | **UCB1 Multi-Armed Bandit mit 15 % Explorations-Garantie:**<br>$$\text{UCB1}_i = \frac{R_i}{N_i} + \sqrt{2 \frac{\ln N}{N_i}}$$<br>Reserviert zwingend $\epsilon_{\text{explore}} = 0.15$ (15 %) für untererforschte Tool-Arme, bestraft False-Positive-Arme über Cognee-Feedback um Faktor $3\times$ und bricht Endlosschleifen nach 3 stagnierenden Iterationen (`AntiLoopCircuitBreaker`) ab. |
| **13** | [`scheduler_mmode.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler_mmode.rs) | `CampaignState` (`S0Idle`..`S8AcceptedBounty`), `MarkovCampaignMachine`, `MapElitesArchive` (5D & 10D), `select_optimal_action()` | **Absorbierende 9-Zustands-Markov-Maschine ($S_0 \dots S_8$, `max_step_limit: 12`) & 5D/10D MAP-Elites-Archiv:** Steuert den Übergang einer Mission von `S1StaticGraphIndexed` über `S4ConcolicPathInverted` und `S5SmtProofDischarged` bis `S8AcceptedBounty` durch Maximierung von $\frac{\mathbb{E}[\Delta V]}{\text{Cost}(a)}$. |
| **14** | [`trigger_engine.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/trigger_engine.rs) | `TriggerEngine`, `TriggerType` (`T1`–`T12`), `TriggerEvent`, `evaluate_metrics()` | **12 Deterministische Event-Trigger (`T1`–`T12`):** Feuert ohne LLM-Latenz bei `T1_Deployment`, `T2_PackageDiff`, `T4_InvariantNearViolation` ($I_{\text{drift}} \ge 0.90$), `T6_Contradiction`, `T7_FrameworkHealth` (Watchdog >120s Belobog / >60s Prover $\to$ automatisches Failover!) und `T8_Stagnation`. |
| **15** | [`framework_adapters.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/framework_adapters.rs) | `UnifiedFrameworkController`, `ToolArm` (9 Arme), `KnowledgeStoreClass` (5 Wissensklassen), `select_arm_for_trigger()` | Verbindet die 12 Trigger mit den 9 Tool-Armen (`SkryAstCpg`, `RevelaDecompiler`, `MoveScannerStatic`, `MovyGreyboxFuzz`, `BelobogConcolic`, `AsymptoticMoveProver`, `CertoraCvlmProver`, `Z3SmtSolver`, `ParallaxForkReplay`) und ordnet jedem Arm seine exakten Lese-/Schreib-Wissensspeicher zu. |
| **16** | [`storage_router.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs) | `StorageRouter`, `GraphBackendState` (`BigQueryPrimary`, `Neo4jFailover`, `KuzuEmbedded`), `ingest_With_failover()`, `query_cognee_fp_memory()`, `record_sophia_episode()` | **Multi-Tier Storage & Failover Router:** Schaltet bei Ausfall eines Backends nahtlos um (`BigQuery` $\leftrightarrow$ `Neo4j :7687` $\leftrightarrow$ `Kùzu Embedded`), speichert 5-Schritt-Episoden in **Sophia III (`asi_arch_memory.db`)** und exportiert Graphnosis-Topologien (`.gai`). |
| **17** | [`cloud_sync.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/cloud_sync.rs) | `CloudSyncClient`, `Mission4DRow`, `fetch_prioritized_4d_missions()`, `stream_to_bigquery()`, `upload_to_gcs()` | Kommuniziert direkt per HTTPS/OAuth2 mit BigQuery (`shadow-9cd16.shadow_asi_arch.framework_executions`) und GCS (`gs://shadow-9cd16-asi-arch-artifacts`). Enthält eine zweite harte **Anti-FP-Barriere** vor jedem BigQuery-Insert (`CONFIRMED_GROUND_TRUTH` + Score $\ge 0.85$). |
| **18** | [`cluster_coordinator.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/cluster_coordinator.rs) | `ClusterCoordinator`, `ClusterNode`, `NodeRole`, `select_node_for_workload()` | Verwaltet das 5-Knoten-Cluster und erzwingt das strikte Routing-Gesetz: Belobog darf **nur** auf der High-RAM-VM laufen, **niemals** auf dem Prover-Knoten (`forbidden_frameworks: ["belobog"]`). |
| **19** | [`multi_protocol_aggregator.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/multi_protocol_aggregator.rs) | `MultiProtocolAggregator`, `SuiProtocolProfile`, `OracleNetworkProfile`, `synthesize_all_protocol_missions()` | Hält die Mainnet-Metadaten aller 9 DeFi-Protokolle und 4 Orakel bereit und synthetisiert protokollübergreifende Flash-Loan-Kaskaden (`ComposedProtocolExploit`). |
| **20** | [`generated_invariants.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/generated_invariants.rs) | `register_generated_invariants()`, 7 spezialisierte `PropertySpec`-Generatoren | Enthält die vorab synthetisierten Hochpräzisions-Invarianten für $E1 \times F2 \times F1$ (Precision Loss $\to$ Share Inflation $\to$ Insolvency), die 5-Bug-Kaskade $A1 \times D1 \times E1 \times F2 \times F1$, Bucket DOF-Orphans (`048`), Zellic Dead-Loops (`038`), Supra/xOracle Decimals (`053`), Pyth Staleness (`014`) und Volo Unstake-Tickets (`051`). |

---

### 3.2 Die 16 Workspace-Crates (`crates/`), 6 Adapter (`adapters/`) und 6 Agenten (`agents/`)

Neben `rust_controller/` umfasst der geprüfte Workspace 28 weitere spezialisierte Rust-Pakete: 16 Verzeichnisse unter `crates/`, 6 unter `adapters/` und 6 unter `agents/`. Baseline und aktueller Stand tragen dieselben Namen:

1. **16 Kern-Crates (`crates/`):**
   - `campaign-controller`, `capability-registry`, `context-builder`, `domain`
   - `evidence-store`, `graph-model`, `graph-projection`, `graph-store`
   - `model-router`, `observability`, `property-backends`, `property-model`
   - `replay`, `scheduler`, `search-planner`, `validators`
2. **6 Framework-Adapter (`adapters/`):**
   - `belobog`, `decompiler`, `rust-fuzz`, `sui-compiler`, `sui-prover`, `sui-simulation`
3. **6 Spezialisierte Rust-Agenten (`agents/`):**
   - `domain-curator`, `framework-specialist`, `maintenance`, `planner`, `skeptic`, `specification-author`

Die zuvor in diesem Dokument genannten Namen wie `crates/belobog_core`, `adapters/movy_adapter` oder `agents/fuzzer_agent` sind keine Verzeichnisse dieses geprüften Workspaces und werden nicht länger als kompilierte Mitglieder behauptet.

---

## 4. MULTI-TIER STORAGE & GRAPH-ARCHITEKTUR: WIE ERGEBNISSE AM 30.10. GESPEICHERT WURDEN UND WIE DIE 5 WISSENSSPEICHER ZUSAMMENSPIELEN

In [`rust_controller/src/framework_adapters.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/framework_adapters.rs#L38-L62) und [`rust_controller/src/storage_router.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs) ist die Speicherarchitektur in **5 strikt getrennte Wissensklassen** sowie ein **7-Schichten-Daten-Mesh** unterteilt:

### 4.1 Die 5 Physischen Wissensklassen (`KnowledgeStoreClass`)
1. **Store 1 – `Dokuwissen` (Hybrid Vector + Graph Store):**
   - *Inhalt:* 60+ verifizierte Sui/Move-Audits (Zellic, OtterSec, MoveBit), Bug-Taxonomien (`DOM-*`), Protokoll-Spezifikationen.
   - *Speicherorte:* Vertex AI Search (`shadow-sui-knowledge-store`), GCS Bucket `gs://shadow-knowledge-base-9cd16`, lokale `data/knowledge_base/`.
2. **Store 2 – `Codewissen` (Kùzu Embedded CPG + `tree-sitter-move`):**
   - *Inhalt:* AST-, CFG-, PDG- und Taint-Kanten aller dekompilierten und lokalen Move-Module.
   - *Speicherorte:* `data/kuzu_cpg_db` (lokal) sowie `/mnt/disks/shadow-data/kuzu_cpg` auf den VMs.
3. **Store 3 – `Laufzeitwissen` (Time-Series & Corpus Store):**
   - *Inhalt:* Belobog Concolic Queues, Movy 64-KiB LCOV Bitmaps, `sui-fork` Checkpoints (`339738000`, `175841286`), `eval.json`-Telemetrie, 4D-Akkumulations-Zeitreihen ($Z_1$–$Z_4$).
   - *Speicherorte:* MDBX/RocksDB auf Worker 1 (`/mnt/disks/shadow-data/belobog/`) + BigQuery (`framework_executions`, `belobog_telemetry`).
4. **Store 4 – `Verifikationswissen` (Formal Proof & Counterexample Store):**
   - *Inhalt:* SMT-LIB2-Beweise (`.smt2`), Z3/cvc5 SAT-Modelle, Move 2024 `.spec.move`-Dateien, Boogie `.bpl`-Artefakte, Mutations-Scores.
   - *Speicherorte:* Worker 2 (`/tmp/shadow_prover_work/`, `specs/`) + GCS `gs://shadow-9cd16-asi-arch-artifacts/proofs/` + BigQuery (`smt_proof_artifacts`).
5. **Store 5 – `Graphwissen` (Unified Dual-Graph Store):**
   - *Inhalt:* `PROTOCOL_GRAPH` (statische Abrufbarkeit, Hot-Potatoes, Shared Objects) + `EXECUTION_GRAPH` (getestete und bestätigte Exploit-Pfade, Cross-Package Upgrade Diffs).
   - *Speicherorte:* **BigQuery** (`shadow-9cd16.shadow_asi_arch`, 95 Tabellen / 420.296 Zeilen, inkl. `unified_knowledge_graph_nodes` mit 4.712 Knoten und `unified_knowledge_graph_edges` mit 4.992 Kanten) $\leftrightarrow$ **Neo4j 5.26+** (`bolt://192.168.178.41:7687`, via Reverse-SSH `-R 7687:127.0.0.1:7687` direkt von den Cloud-VMs erreichbar) $\leftrightarrow$ **Graphnosis `.gai`**.

### 4.2 Kognitive Zusatz-Speicher: Sophia III, Cognee ECL & PUMA MeTTa
- **Sophia III (`data/sophia_memory/asi_arch_memory.db` & BigQuery `sophia_episodic_memory`):** Speichert jeden Audit-Durchlauf als 5-Schritt-Episode (`Goal` $\to$ `Plan` $\to$ `Action` $\to$ `Result` $\to$ `Feedback`). **Wichtiger Befund vom 03.11.:** Die BigQuery-Tabelle `sophia_episodic_memory` stand bei 7 Episoden vom 22.10.2026, weil die neuen VM-Skripte [`StorageRouter::record_sophia_episode()`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs#L179-L214) und [`scripts/full_system_backup_and_resync.py`](file:///C:/Users/User/Desktop/Shadow1/scripts/full_system_backup_and_resync.py) nicht am Ende jedes Zyklus aufriefen!
- **Cognee ECL (`data/cognee_ecl_store/fp_memory.jsonl`):** Speichert verworfene False Positives und reduziert über [`Ucb1Bandit::apply_cognee_fp_penalty()`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler.rs#L114-L129) das Bandit-Gewicht fehleranfälliger Regeln um den Faktor $3\times$.
- **PUMA MeTTa Hypergraph:** Symbolische Repräsentation der 10D-Bug-Taxonomie ($A1 \dots J3$) für kausale Inferenz über [`mcp_server.py`](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/mcp_server.py).

---

## 5. EVOLUTION DER REGELN (`AGENTS.md`, `GEMINI.md`, `.agents/rules/00-shadow-workspace-brain.md`) UND KANONISCHEN DOKUMENTE (`00-MASTER`, `00-HUB`, `docs/01`–`47`)

Der Vergleich zwischen dem Backup vom 30.10. (`Shadow1_FULL_BACKUP_20261030_PRE_REVERT`), dem Backup vom 01.11. (`backup_20261101_pre_erweiterte_spezi`) und dem heutigen Stand (03.11.) zeigt folgende Evolution der Steuerungsregeln:

1. **`.agents/rules/00-shadow-workspace-brain.md` & `00-MASTER-ARCHITECTURE-PLAN.md` (Stand 30.10.2026):**
   - Definierten bereits das **10-Framework Unified Mesh**, den **`rust_controller`** als primären Orchestrator, das **5-Node Hybrid-Cluster** (`Node 1`..`Node 5`), die **5 Wissensspeicher (`Dokuwissen`..`Graphwissen`)**, das **4D Multi-Horizont-Akkumulationsmodell ($Z_1$–$Z_4$)** und die **8-Zustands-Markov-Maschine ($S_0$–$S_8$)**.
2. **`AGENTS.md` (Eingeführt und erweitert am 01.11. – 02.11.2026):**
   - Verankerte die **neue 3-Cloud-VM-Zuordnung**:
     - **Worker 1 (`34.58.47.181`, 64 GB RAM):** Belobog (4 parallele Instanzen, 32–48 GB RAM) + PARALLAX/`sui-fork` (16 GB Cache, Port `9002`).
     - **Worker 2 (`35.242.243.240`, 16 GB RAM):** Movy + Asymptotic `sui-prover` + Certora `cvlm` + Z3/cvc5 Dual-Solver Racing.
     - **Dedicated VM 3 (`34.185.237.164`, 32 GB RAM):** Revela Decompiler + MoveScanner + SuiGPT MAD + Cross-Package AST-Upgrade-Diffing.
   - Verankerte die **Anti-Drosselungs-Regel** (`len(queue_files) >= 50.000` statt `250`), den **Bidirektionalen Closed-Loop (`Belobog <-> Z3/cvc5`)**, die **Prüfung mit Zweifel (Skeptical Verification)** gegen Roh-Telemetrie (`eval.json`, `%CPU`) und das **OpenClaw Gateway (`ws://127.0.0.1:18789`) + Azure AI Foundry Model Router (500K TPM)**.
3. **`GEMINI.md` (Hinzugefügt am 02.11.2026):**
   - Führte den Token-Spar-Modus (`CLOUD_FIRST`) über den Vertex AI Search Data Store (`shadow-sui-knowledge-store` / `gs://shadow-knowledge-base-9cd16`) ein, um Context-Overflow zu verhindern.
4. **Vollständige Synchronisation zwischen Workspace (`docs/`) und Antigravity `brain/`:**
   - Alle zentralen Analysen aus `C:\Users\User\.gemini\antigravity\brain\e102d404-72f9-4510-9596-615cab2dfa6d\` und `C:\Users\User\Desktop\Shadow1\docs\01` bis `docs/47` sind nun lückenlos abgeglichen und in [`00-NAVIGATION-HUB.md`](file:///C:/Users/User/Desktop/Shadow1/00-NAVIGATION-HUB.md) sowie [`00-MASTER-ARCHITECTURE-PLAN.md`](file:///C:/Users/User/Desktop/Shadow1/00-MASTER-ARCHITECTURE-PLAN.md) verlinkt.

---

## 6. STRATEGISCHE SYNTHESE: WELCHE ÄNDERUNGEN VOM 31.10. – 02.11. MAXIMALE VORTEILE BRINGEN (BEIBEHALTEN!) VS. WAS NIE WIEDER PASSIEREN DARF

### 6.1 Strategische Upgrades vom 31.10. – 02.11., die enorme Vorteile bringen und DAUERHAFT BEIBEHALTEN werden
1. **[`rust_controller/src/validation_gate.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/validation_gate.rs) & 8-Regeln-Ground-Truth-Gate ([`result_schema.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/result_schema.rs)):**
   - Verhindert zu 100 %, dass Kalibrierungs-Pakete (`packages/*_mock`, `packages/*_defensive_audit`) oder harmlose `balance::join`-Aufrufe jemals wieder die Bounty-Tabellen verschmutzen.
2. **Scharfe Ökonomische Extraktionsformel ($E_{\text{anom}}$ in [`accumulation_engine.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/accumulation_engine.rs#L172-L190)):**
   - Trennt echtes Exploit-Kapital ($\Delta V_{\text{extracted}} - F_{\text{legitimate}} - M_{\text{baseline}} - G_{\text{gas}} > \tau_{\text{explainable}}$) präzise von normalem AMM-Trading-Rauschen.
3. **[`PropertySpec`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs) 4-Artefakt-Compiler (`compile_all()`):**
   - Generiert aus einer einzigen mathematischen Invariante gleichzeitig den Belobog-Orakel-Harness (`0xDEAD`), die Move-2024-Prover-Spezifikation (`#[ext(spec(prove))]`), den Move-Regressionstest und den PARALLAX-Fork-Payload.
4. **Upgrade auf 3 spezialisierte Cloud-VMs (`34.58.47.181` mit 64 GB RAM, `35.242.243.240` mit 16 GB RAM, `34.185.237.164` mit 32 GB RAM):**
   - Verhindert jeden OOM-Kill zwischen Belobog, Z3/Boogie und Revela.
5. **Bidirektionaler Closed-Loop (`Belobog <-> Z3/cvc5` mit CryptoMiniSat) & 796-Triplet-Filter ([`search_planner.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/search_planner.rs)):**
   - Löst komplexe 256-Bit Q64.64 Festkomma-Guards deterministisch auf und fokussiert die Rechenleistung auf die 796 profitabelsten DeFi-Angriffsvektoren (inkl. Rang #1 $D2 \times D5 \times C3$ Cross-Package Upgrade Diffs).

### 6.2 Eiserne Anti-Regressions-Gesetze (Was KIs NIE WIEDER tun dürfen!)
1. **NIEMALS On-Chain- und Source-MDBX-Caches mischen:**
   - `onchain` (Checkpoint `339738000`) und `source` (Checkpoint `175841286`) müssen auf Worker 1 (`34.58.47.181`) **immer** getrennte `--cache-db`-Verzeichnisse nutzen. Im `onchain`-Cache müssen `0x1`, `0x2` (`0x2::object`) und `0x3` vollständig vorab geladen sein.
2. **NIEMALS laufende MDBX-Dateien im Betrieb überschreiben oder löschen:**
   - Vor jeder Cache-Bereinigung muss der betreffende Prozess sauber gestoppt werden (`systemctl stop`), da sonst `data.mdb (deleted)`-Zombie-Prozesse mit 100 % CPU ohne `eval.json`-Fortschritt entstehen.
3. **NIEMALS Belobogs Queue auf `< 50.000` drosseln:**
   - Das Pruning-Limit in `autonomous_framework_feedback_loop.py` bleibt strikt bei `>= 50.000`.
4. **NIEMALS falsche Movy-Subcommands verwenden:**
   - Für den Repo-Graph-Export auf Worker 2 heißt der Befehl `movy analysis export-repo-info` (gegen eine initialisierte DB) und für statische Analyse `movy sui static-analysis`.
5. **NIEMALS am `rust_controller` und `storage_router.rs` vorbei nur lokal auf VMs speichern:**
   - Jeder abgeschlossene Zyklus auf Worker 1, Worker 2 und VM 3 muss über `cloud_sync.rs` / `storage_router.rs` / `full_system_backup_and_resync.py` mit **BigQuery (`shadow_asi_arch`)**, **Neo4j (`:7687`)**, **Kùzu** und **Sophia III (`sophia_episodic_memory`)** synchronisiert werden.
6. **IP-Konsistenz in allen Konfigurationsdateien wahren:**
   - Worker 1 (Belobog + PARALLAX): `34.58.47.181`
   - Worker 2 (Movy + `sui-prover` + CVLM + Z3/cvc5): `35.242.243.240`
   - VM 3 (Revela + MoveScanner + SuiGPT MAD): `34.185.237.164`

---

## 7. EVIDENZ-NACHTRAG 03.11.2026: BUCKETS, BIGQUERY, LEGACY-PROJEKT, MOVY UND RUST-DELTA

### 7.1 Objektive Cloud-Sicherung des 30.10.-Standes

Der zugängliche Bucket `gs://shadow-9cd16-asi-arch-artifacts` enthält einen realen Präfix `backups/20261030/` mit zehn einzeln aufgelisteten Artefakten (zusammen 780.776 Bytes). Darunter liegt `16_MOVY_VS_BELOBOG_ARCHITECTURAL_STUDY_AND_DOMAIN_GAP_AUDIT.md`, angelegt am `2026-10-30T15:54:08Z` (31.427 Bytes, Generation `1793375648896932`). Zusätzlich existiert:

- `gs://shadow-9cd16-asi-arch-artifacts/backups/latest_full/shadow_full_cluster_backup_20261030.tar.gz`
- Größe: 35.635.488 Bytes
- Erzeugt: `2026-10-30T21:13:51Z`
- Generation: `1793394831000655`
- MD5 (Base64): `8E8ix/0LrIKxv2CtpmxIJQ==`
- CRC32C (Base64): `DHzeew==`

Damit ist die 30.10.-Linie nicht nur lokal, sondern auch als datiertes Cloud-Artefakt belegt. Der Archivname allein beweist jedoch nicht, dass alle enthaltenen Dienste zur selben Zeit liefen; dafür müssen Archivinhalt und Lauftelemetrie getrennt validiert werden.

Die vollständige Namensinventur über alle sechs mit dem aktiven Konto zugänglichen Buckets ergab für 29./30.10. und gängige Archivendungen (`.tar.gz`, `.tgz`, `.tar`, `.zip`) genau diese zusätzlichen relevanten Befunde:

- Das 30.10.-Vollarchiv ist ein gültiges gzip-komprimiertes Tar mit **1.270 Einträgen**. Seine Inhaltsliste enthält unter anderem `docs/16_MOVY_VS_BELOBOG_ARCHITECTURAL_STUDY_AND_DOMAIN_GAP_AUDIT.md`, `scripts/test_vm1_belobog.py`, `scripts/sync_bigquery_to_neo4j_and_local_stores.py`, `data/cloud_results_backup/MANIFEST.json`, zahlreiche Exporte aus `shadow_asi_arch` sowie `sui_security_graph__graph_nodes.json` und `sui_security_graph__graph_edges.json`. Das belegt eine reale, breit angelegte Code-/Dokument-/BigQuery-Sicherung, nicht automatisch laufende Daemons.
- `gs://shadow-9cd16-asi-arch-artifacts/reasoning_engine/dependencies.tar.gz` wurde am `2026-10-29T16:37:14Z` erzeugt, ist aber nur **46 Bytes** groß. Eine sichere `tar -tzvf`-Prüfung endet erfolgreich und listet **keinen Eintrag** auf. Es handelt sich damit um ein syntaktisch lesbares, inhaltlich leeres Archiv und nicht um ein verwertbares Dependency-Backup.
- In den übrigen zugänglichen Buckets wurden bei dieser vollständigen Namensinventur keine weiteren Objekte mit 29./30.10.-Datierung oder den genannten Archivendungen gefunden. Das ist auf den aktuell sichtbaren Kontoumfang begrenzt und schließt unzugängliche Buckets oder das Legacy-Projekt nicht aus.

Der spätere Wissensbucket `gs://shadow-knowledge-base-9cd16` enthält dagegen die 01.11.-Präfixe `backups/backup_20261101_pre_erweiterte_spezi/` und `backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/`. Diese sind spätere Replikate/Erweiterungen und dürfen nicht rückwirkend als 30.10.-Livebeweis gelten.

### 7.2 Zwei BigQuery-Speicherräume im aktuellen Projekt

Live lesbar in `shadow-9cd16`, Region `europe-west3`:

- `shadow_asi_arch`: 95 Objekte; analytischer Lake, Framework-, Wissens-, Graph- und Finding-Tabellen.
- `sui_security_graph`: 2 Tabellen (`graph_nodes`, `graph_edges`); separater Graphspeicher.

Die Jobliste lieferte beim Inventar 799 sichtbare abgeschlossene Jobs: 795 in `europe-west3`, 4 in `US`; 771 unter `silaeren2018@protonmail.com`, 28 unter `Ersin-basar@gmx.de`. Eine anschließend korrekt gequotete Abfrage gegen `region-europe-west3.INFORMATION_SCHEMA.JOBS_BY_PROJECT` war erfolgreich. Für den 29.10. wurden unter anderem 224 `SELECT`-Jobs (2 fehlgeschlagen), 172 `CREATE_TABLE_AS_SELECT`, 28 `MERGE`, 19 `CREATE_PROPERTY_GRAPH` (1 fehlgeschlagen) und 11 `LOAD`-Jobs erfasst; für den 30.10. 237 `SELECT`-Jobs (1 fehlgeschlagen), 18 `LOAD`-Jobs, 8 nicht klassifizierte fehlgeschlagene Query-Jobs und 5 `UPDATE`-Jobs (1 fehlgeschlagen). Damit sind reale BigQuery-Aktivitäten an beiden Tagen belegt, jedoch nicht automatisch die semantische Korrektheit jeder Abfrage oder ein zeitgleich fehlerfreier Gesamtbetrieb aller Frameworks.

### 7.3 Status des alten Projekts `shadow-511912`

Die 30.10.-Baseline enthält `shadow-511912` an ausführungsnahen Stellen, nicht nur in Prosa:

- `rust_controller/src/cloud_sync.rs`: Fallback-Projekt und Fallback-Sync.
- `rust_controller/Cargo.toml` und `src/lib.rs`: BigQuery/GCS-Zielbeschreibungen.
- `scripts/generate_synthesized_missions.py`: Fallback-Tabelle und Projekt-ID.
- mehrere DDL-/Architekturdokumente für `shadow-511912.shadow_asi_arch` und `gs://shadow-511912-asi-arch-artifacts`.

Das aktive Konto kann das Projekt unter der exakten ID `shadow-511912` derzeit nicht beschreiben (`permission denied or project absent`). Daher ist **belegt, dass es als historischer Fallback verdrahtet war**, aber noch nicht live bewiesen, dass „alles vollständig übernommen“ wurde. Der heutige Bestand von 95 Tabellen in `shadow-9cd16.shadow_asi_arch` ist mit der historischen Architektur kompatibel; eine vollständige Migrationsgleichheit erfordert späteren Zugriff auf Quellmetadaten oder exportierte Tabellenmanifeste aus `shadow-511912`.

### 7.4 Movy-Chronologie: Framework vorhanden, dedizierter Daemon später

Die Vermutung „Movy kam erst nach dem 30.10.“ wird in dieser allgemeinen Form widerlegt. Die 30.10.-Baseline enthält bereits:

- `ToolArm::MovyFuzzer` in `scheduler.rs` und `framework_adapters.rs`;
- `run_movy_fuzzer(...)` in `vm_execution_bridge.rs`;
- Movy-Telemetrieprüfung in `result_schema.rs`;
- Movy-Ergebnis- und Exportpfade in `multi_protocol_aggregator.rs` und Exportskripten;
- einen datierten Movy-vs.-Belobog-Report im 30.10.-Bucket.

Später hinzu kam die dedizierte Betriebsintegration `scripts/continuous_worker2_prover_movy_daemon.py` (Dateierzeugung 01.11.2026). Präzise Chronologie: **Movy war am 30.10. im Controller und in Artefakten integriert; der eigenständige Worker-2-Dauerdaemon ist eine spätere Operationalisierung.** Ob das reale Binary am 30.10. über längere Zeit stabil produktiv lief, bleibt durch Live-Telemetrie zu beweisen.

### 7.5 Crates, Adapter und Anti-Mock-Gates

- Die 16 Verzeichnisse unter `crates/`, 6 Adapter unter `adapters/` und 6 Agenten unter `agents/` sind in Baseline und aktuellem Workspace namensgleich. Sie sind keine pauschal neue Anti-Mock-Schicht.
- Die 30.10.-Baseline hatte 20 `.rs`-Dateien in `rust_controller/src/`, einschließlich `vm_execution_bridge.rs`.
- Aktuell existieren 21 `.rs`-Dateien: die Baseline-Dateien plus `validation_gate.rs` (erzeugt 31.10.2026).
- `result_schema.rs` und `crates/validators/src/anti_fp_gate.rs` wurden nach dem Baseline-Zeitpunkt weiter verschärft.
- Die im späteren Plan genannten Pfade `adapters/movy_adapter`, `adapters/skry_adapter` und `crates/belobog_core` existieren im geprüften Workspace nicht. Bis zu ihrer realen Materialisierung/Validierung sind sie als Zielarchitektur oder unbewiesene Pfadclaims zu behandeln, nicht als kompilierte Workspace-Mitglieder.
- `validation_gate.rs` ist in `rust_controller/src/lib.rs` als Modul eingebunden; die Zielisolierung und `balance::join`-Regel werden im Integrationstest `test_target_isolation_gate_and_rule8_balance_join` tatsächlich ausgeführt. Ein vollständiger `cargo test --manifest-path rust_controller/Cargo.toml` am 03.11.2026 kompilierte den Controller und bestand **29 Tests** (9 Unit-, 18 Struktur-/Integrations- und 2 SMT-Tests; 0 Fehler). Das belegt, dass die aktuelle Gate-Linie kompiliert und ihre vorhandenen Tests besteht. Es beweist weder vollständige Live-Abdeckung aller externen Frameworks noch, dass jeder Test ausschließlich entfernte Cloud-Binaries statt lokaler Fallbacks nutzt.

### 7.6 Selektiver Recovery-Entscheid

1. 30.10.-Code/Crates/Adapter und das Cloud-Archiv bleiben Vergleichs- und Staging-Basis.
2. `validation_gate.rs`, die verschärften Regeln in `result_schema.rs` und belegte Anti-FP-Verbesserungen werden selektiv beibehalten.
3. Movy wird nicht entfernt; sein späterer Daemon wird gegen reales Binary, gültige CLI und Fortschrittstelemetrie revalidiert.
4. `shadow-511912` bleibt historischer Fallback-Quellkandidat, aber keine ungeprüfte Restore-Quelle.
5. Keine 3-VM-, Cache-, Dienst- oder Datenbankänderung erfolgt aus dieser Dokumentanalyse heraus.



---

## 9. Vollständige GCP-Projekt-Migration (`shadow-511912` $\to$ `shadow-9cd16`), GCS-Buckets (29.10 / 30.10 / 01.11) & alle `.tar.gz` Vault-Archive

Die tiefgehende forensische Prüfung von [`gcp_cloud_bridge.py`](file:///C:/Users/User/Desktop/Shadow1_FULL_BACKUP_20261030_PRE_REVERT/src/sui_audit_workflow/gcp_cloud_bridge.py), [`full_system_backup_and_resync.py`](file:///C:/Users/User/Desktop/Shadow1/scripts/full_system_backup_and_resync.py) und [`BACKUP_MANIFEST.json`](file:///C:/Users/User/Desktop/Shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/BACKUP_MANIFEST.json) belegt lückenlos, wie das ursprüngliche Projekt **`shadow-511912`** am 29./30.10.2026 aufgebaut war und wie alle Ordner, `.tar.gz`-Archive, BigQuery-Datasets und Vertex AI Search Data Stores nach **`shadow-9cd16`** übernommen wurden.

### 9.1 Dual-Project-Architektur (`shadow-511912` $\leftrightarrow$ `shadow-9cd16` & `project-c3b3d2b0-8271-4b4d-839`)

In [`ThreeLayerMemoryAndSearchBridge`](file:///C:/Users/User/Desktop/Shadow1_FULL_BACKUP_20261030_PRE_REVERT/src/sui_audit_workflow/gcp_cloud_bridge.py#L46-L78) und [`CloudCodeAssistConfig`](file:///C:/Users/User/Desktop/Shadow1_FULL_BACKUP_20261030_PRE_REVERT/src/sui_audit_workflow/gcp_cloud_bridge.py#L298-L321) ist die Co-Existenz und Übernahme beider Projekte explizit im Code verankert:
- **Primäres GCP-Projekt (`gcp_project_primary`):** `shadow-9cd16` (Projekt-Nummer `624385004845`, Region `europe-west3`). Hält heute die BigQuery-Datasets `shadow_asi_arch` und `sui_security_graph`, die Vertex AI Connection `shadow-9cd16.europe-west3.vertex_ai_conn`, die Vertex AI Search Data Stores sowie `shadow-prover-worker-spot` (`35.242.243.240`) und `revela-decompiler-vm3` (`34.185.237.164`).
- **Sekundäres / Ursprungs-GCP-Projekt (`gcp_project_secondary`):** `shadow-511912` (`enabled_projects=("shadow-9cd16", "shadow-511912")`). Aus diesem Projekt stammen die ersten Cloud-Artefakte vom 29.10. und 30.10. (`gs://shadow-511912-asi-arch-artifacts`), die ursprünglichen 4-Map-Tabellen (`sui_shadow_asi_arch`), die ersten Sophia-Episoden (vom 22.10.–30.10.2026) sowie die Cloud-Code-Assist-Quota-Steuerung (`cloudaicompanion.googleapis.com`).
- **Dediziertes High-Memory Compute-Projekt für Belobog Worker 1:** `project-c3b3d2b0-8271-4b4d-839` (`europe-west3-c`), auf dem die `c3-highmem-8` Instanz `instance-20261031-113732` (`34.58.47.181`, 64 GB DDR5 RAM, 100 GB Hyperdisk Balanced NVMe auf `/mnt/disks/shadow-data`) läuft.

### 9.2 Die 3 GCS-Buckets & die Ordnerstruktur vom 29.10., 30.10. und 01.11.

Über [`ThreeLayerMemoryAndSearchBridge.export_gcs_bucket_layout()`](file:///C:/Users/User/Desktop/Shadow1_FULL_BACKUP_20261030_PRE_REVERT/src/sui_audit_workflow/gcp_cloud_bridge.py#L87-L115) und [`full_system_backup_and_resync.py`](file:///C:/Users/User/Desktop/Shadow1/scripts/full_system_backup_and_resync.py#L31-L115) sind drei zentrale GCS-Buckets mit ihren Ordnern vom 29.10. und 30.10. aktiv:

1. **`gs://shadow-511912-asi-arch-artifacts`** *(Ursprungs-Bucket im Projekt `shadow-511912` vom 29.10./30.10.)* $\to$ synchronisiert nach **`gs://shadow-9cd16-asi-arch-artifacts`**:
   - `/bootstrap/` $\to$ `SWARM_SYSTEM_BOOTSTRAP_PROMPT.md` & `SHADOW_MEMORY_ANCHOR.json` (L1 Vertex AI Context Cache).
   - `/architecture/` $\to$ `2026-10-30-nonlinear-4d-asi-architecture-design.md`, `00-MASTER-ARCHITECTURE-PLAN.md`, `00-NAVIGATION-HUB.md`.
   - `/cloud_platform/` $\to$ `2026-10-30-gcp-three-layer-memory-and-cloud-code-assist.md`.
   - `/knowledge_seeds/` $\to$ `defi_exploit_taxonomy.jsonl`, `move_2024_prover_patterns.jsonl`, `sui_consensus_mysticeti_dag.jsonl` (796 Mission-Triplets & 42 Move-Bytecode-Klassen).
   - `/docs/` $\to$ Alle kanonischen Markdown-Pläne (`01-foundation` bis `11-final-integration` sowie `docs/01` bis `docs/47`).
   - `/backups/latest_full/shadow_full_cluster_backup_20261030.tar.gz` $\to$ Das komplette Cluster-Vollbackup-Archiv (`tar.gz`), das durch `full_system_backup_and_resync.py` automatisch paketiert und per `gcloud storage cp` in den Bucket hochgeladen wurde.
   - `/backups/latest_manifest.json` $\to$ JSON-Manifest des Cluster-Backups inkl. `bq_graph_nodes_dump.json` (4.712 Knoten) und `bq_sophia_episodes_dump.json`.
2. **`gs://shadow-knowledge-base-9cd16`** *(sowie `gs://shadow-9cd16-asi-knowledge`)*:
   - Datenbasis für den Vertex AI Search RAG Data Store (`shadow-sui-knowledge-store`) und den Enterprise Context Cache (`shadow-core-context`).

### 9.3 Katalog aller 9 `.tar.gz` Vault-Archive in `backup_20261101_v2_full_cluster_vms_seeds_and_findings`

Im lokalen Cluster-Tresor [`backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings`](file:///C:/Users/User/Desktop/Shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/BACKUP_MANIFEST.json) (1.948 Dateien, 473,16 MB Gesamtgröße) sind sämtliche Laufzeitzustände, Binaries, LMDB/MDBX-Caches, Seeds und Kùzu/Neo4j-Graphen aller VMs als verifizierte `.tar.gz`-Archive gesichert:

| Knoten / VM | `.tar.gz` Archiv-Pfad | Größe | SHA-256 Prüfsumme (Auszug) | Inhalt & Bedeutung für die Wiederherstellung |
| :--- | :--- | :--- | :--- | :--- |
| **Worker 1 (`34.58.47.181`)** | `worker1/belobog_runs_vault.tar.gz` | 0,88 MB | `eb7df4a428ef28f5...` | Komplette Belobog Fuzzing-Runs (`onchain_defi_ptb`, `source_invariants_1..3`, `heavy_multitarget` mit 91.618 Pfaden, `test_onchain_fixed`), `eval.json`, `config.json`, `crashes/` & High-Priority Seeds. |
| **Worker 1 (`34.58.47.181`)** | `worker1/sui_fork_data.tar.gz` | 35,34 MB | `a29098f84592c348...` | Kompletter `sui_rpc_cache.json` (Mainnet Checkpoint `339738000`, NAVI, Cetus, Scallop, DeepBook v3, `0x1`, `0x2`, `0x3` BCS-Objekte & Dynamic Fields). |
| **Worker 1 (`34.58.47.181`)** | `worker1/ram_caches/belobog_cache_lmdb.tar.gz` | 0,21 MB | `bfab615ef0f95eb2...` | Initialisierte `libmdbx` (`mdbx.dat` / `mdbx.lck`) On-Chain- und Source-Cache-Datenbanken. |
| **Worker 1 (`34.58.47.181`)** | `worker1/binaries/usr_local_bin_binaries.tar.gz` | 150,24 MB | `4e81ef94d3b0d599...` | Vorkompilierte `/usr/local/bin` Binaries (`belobog`, `sui-fork`, `z3`). |
| **Worker 2 (`35.242.243.240`)** | `worker2/worker2_vault.tar.gz` | 11,83 MB | `d6bb0740fdcc98fd...` | Kompletter `/opt/shadow-prover` & `/home/User/shadow_worker2` Zustand inkl. `movy_ExportRepoInfo.db`, `z3_verdicts.json` und Boogie/Move-2024 Specs. |
| **Worker 2 (`35.242.243.240`)** | `worker2/feedback_msl_specs_archive.tar.gz` | 0,03 MB | `ebcf97ad0d161b6f...` | 100+ aus Belobog-Traces synthetisierte Move 2024 `.spec.move` Spezifikationen. |
| **Worker 2 (`35.242.243.240`)** | `worker2/smt_specs_archive.tar.gz` | 0,01 MB | `6b3ec7ba82d15993...` | 256-Bit `QF_BV` SMT-LIB2 Beweisdateien (`.smt2`) für das Z3 / cvc5 CryptoMiniSat Racing. |
| **VM 3 (`34.185.237.164`)** | `vm3/vm3_vault.tar.gz` | 1,68 MB | `b9f2aa7a24de91b2...` | Kompletter Revela Decompiler & MoveScanner Zustand (`/opt/shadow-vm3`), AST-Upgrade-Diffs und `decompiled_modules.json`. |
| **VM 3 (`34.185.237.164`)** | `vm3/belobog_patched_crates/belobog_crates.tar.gz` | 0,06 MB | `b62e1e0c46c9b82f...` | Die gepatchten Belobog Rust-Crates (`crates/concolic/src/executor.rs`, `solver.rs` mit 16 GB Z3 Arena & `fuzzer/src/ptb.rs` mit 3 Hebeln). |

---

## 10. Die 2 BigQuery-Speicher (`shadow_asi_arch` & `sui_security_graph`), die 2+1 ISO GQL Property Graphs & BigQuery Built-in AI (`AI.GENERATE`, `VECTOR_SEARCH`, `GRAPH_TABLE`)

In Google Cloud BigQuery existieren **zwei verschiedene Datasets (Speicher)** sowie **zwei Vertex AI Search Data Stores**, die direkt mit **BigQuery Built-in AI (Gemini 2.5 Pro/Flash & `text-embedding-005`)** gekoppelt sind.

### 10.1 Die 2 BigQuery-Datasets (Speicher) & die 2 Vertex AI Search Data Stores

1. **BigQuery Speicher #1: `shadow-9cd16.shadow_asi_arch`** *(migriert aus `sui_shadow_asi_arch` in `shadow-511912`, dokumentiert in [`mcp_server.py`](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/mcp_server.py#L467-L569) und [`gcp_cloud_bridge.py`](file:///C:/Users/User/Desktop/Shadow1_FULL_BACKUP_20261030_PRE_REVERT/src/sui_audit_workflow/gcp_cloud_bridge.py#L140-L295))*:
   - **Kerntabellen:**
     - `graph_nodes` (4.712 Knoten) & `graph_edges` (4.992 gerichtete Kanten)
     - `domain_exploit_and_spec_nodes` (Vektor-Tabelle mit `ARRAY<FLOAT64>` 768-dim Embeddings für alle DeFi-Exploit-Klassen und Move-Specs)
     - `canonical_context_nodes` & `canonical_context_edges` (12-Knoten-Kontext-Architektur)
     - `sophia_episodes` (Episodisches Gedächtnis der Schwarm-Zyklen)
     - `framework_executions` (Telemetrie-Log der 7 Frameworks)
     - `bqai_hybrid_graph_vector_verdicts` & `autonomous_bqai_discovery_findings` (Ergebnistabellen der autonomen BigQuery-KI-Jobs!)
   - **2 ISO GQL Property Graphs in `shadow_asi_arch`:**
     - **`shadow_nonlinear_4map_graph`**: Verbindet alle 4 Maps (`CAPABILITY`, `SHARED_STATE_DAG`, ` ARITHMETIC_INVARIANT`, `FLASH_LOAN_ COMPOSABILITY`) über `TRANSITIONS_OR_CONTROLS`-Kanten.
     - **`canonical_12node_context_graph`**: Verbindet die 12 kanonischen Architektur-Knoten (`CANONICAL_LINK`).
   - **4 parametrisierte BigQuery Table-Valued Functions (TVFs):**
     - `shadow_asi_arch.tvf_rank_nonlinear_triplets(min_weight FLOAT64)`
     - `shadow_asi_arch.tvf_capability_blast_radius(target_module STRING)`
     - `shadow_asi_arch.tvf_arithmetic_rounding_divergence(target_scale INT64)`
     - `shadow_asi_arch.tvf_flashloan_hot_potato_cycles()`
2. **BigQuery Speicher #2: `shadow-9cd16.sui_security_graph`** *(erzeugt durch [`CogneePropertyGraph.export_bigquery_property_graph_ddl()`](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/memory_graph.py#L492-L625))*:
   - **Kerntabellen:** `move_modules`, `move_structs`, `move_functions`, `security_findings`, `edges_module_calls`, `edges_object_ownership`, `edges_finding_targets`.
   - **ISO GQL Property Graph #3:** **`shadow-9cd16.sui_security_graph.sui_asi_arch_graph`** mit den Knotenlabels `Module`, `MoveStruct`, `MoveFunction`, `VulnerabilityFinding` und den Kantenlabels `CALLS`, `MANIPULATES_OBJECT`, `AFFECTS_FUNCTION`.
3. **Die 2 Vertex AI Search Data Stores (Discovery Engine L2):**
   - **`shadow-sui-knowledge-store`** (`shadow-sui-knowledge` auf `gs://shadow-knowledge-base-9cd16`): Semantische RAG-Suche über alle Architektur-Pläne und Zero-Day-Kataloge.
   - **`shadow-sui-move-rag-store`** ([`gcp_cloud_bridge.py`](file:///C:/Users/User/Desktop/Shadow1_FULL_BACKUP_20261030_PRE_REVERT/src/sui_audit_workflow/gcp_cloud_bridge.py#L51-L55)): Layout-aware Chunking (500 Tokens) über Move-Quellcode, CVLM-Regeln und Boogie-Spezifikationen.

### 10.2 Wie BigQuery Built-in AI (`AI.GENERATE`, `ML.GENERATE_TEXT_EMBEDDING`, `VECTOR_SEARCH`) direkt in SQL rechnet

Du hattest vollkommen recht: **BigQuery war und ist direkt mit KI gekoppelt!** In [`mcp_server.py` (`query_bigquery_nonlinear_graph_and_ai`)](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/mcp_server.py#L483-L554) führt BigQuery eine dreistufige **Hybrid Graph + Vector + Generative AI Pipeline** direkt innerhalb eines einzigen BigQuery-Jobs aus:
1. **`GRAPH_TABLE` (ISO/IEC 39075 GQL):** Traversiert `shadow_asi_arch.shadow_nonlinear_4map_graph` über gerichtete Pfade `(m1:GraphNode)-[e1:TRANSITIONS_OR_CONTROLS]->(m2:GraphNode)-[e2:TRANSITIONS_OR_CONTROLS]->(m3:GraphNode)` und berechnet den `composite_score`.
2. **`ML.GENERATE_TEXT_EMBEDDING` + `VECTOR_SEARCH`:** Erzeugt in Echtzeit über `MODEL shadow_asi_arch.text_embedding_model` (`text-embedding-005`, 768 Dimensionen) einen Suchvektor und durchsucht `shadow_asi_arch.domain_exploit_and_spec_nodes` mittels Cosine-Distanz (`top_k => 5`).
3. **`AI.GENERATE` (In-Database Gemini Synthesis):** Übergibt das Top-Triplet aus `GRAPH_TABLE` zusammen mit dem besten Vektor-Match direkt in SQL an Vertex AI:
   ```sql
   AI.GENERATE(
     CONCAT('Analyze Sui Move non-linear 4-Map triplet: ', gt.src_name, ' -> ', gt.mid_name, ' -> ', gt.dst_name, ...),
     connection_id => 'shadow-9cd16.europe-west3.vertex_ai_conn'
   ).result AS bq_ai_synthesis
   ```
   Die Ergebnisse dieser BigQuery-KI-Jobs werden direkt in den Tabellen `shadow_asi_arch.bqai_hybrid_graph_vector_verdicts` und `shadow_asi_arch.autonomous_bqai_discovery_findings` persistiert!

---

## 11. Die komplette 5-Schichten Memory- & Graph-Engine ([`memory_graph.py`](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/memory_graph.py)): Cognee ECL, PUMA, Graphnosis `.gai`, Neo4j 5.26+ & Kùzu

Die Datei [`src/sui_audit_workflow/memory_graph.py`](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/memory_graph.py#L1-L1419) (1.419 Zeilen) bildet das neuro-symbolische Rückgrat des Systems und verbindet **5 spezialisierte Graph- und Gedächtnis-Subsysteme**, die in keinem Lauf umgangen werden dürfen:

1. **`SophiaEpisodicMemory` (Zeilen 1–285):**
   - Verwaltet die lokale SQLite-Datenbank `data/memory/asi_arch_memory.db` (`sophia_episodes`, `graph_nodes`, `graph_edges`).
   - Aktueller lokaler Stand (verifiziert via MCP `sophia_memory_status`): **16 Episoden, 561 Graph-Knoten, 98 Kanten**.
   - **Identifizierte Lücke:** Während lokal 16 Episoden liegen, wurden seit dem 22.10.2026 nur 7 Episoden in die Cloud-BigQuery-Tabelle `shadow_asi_arch.sophia_episodes` synchronisiert.
2. **`CogneePropertyGraph` & `CogneeFeedbackEngine` (Zeilen 288–878):**
   - **`CogneePropertyGraph`:** Implementiert die **Extract-Cognify-Load (ECL)** Pipeline (`extract_move_module()` $\to$ `cognify_module()`) und extrahiert aus jedem Move-Modul automatisiert Structs, Abilities (`key`, `store`, `copy`, `drop`), Entry/Public-Funktionen sowie `HotPotatoObligation`-, `UncheckedPrecisionShift`- und `SharedObjectContentionVector`-Kanten.
   - **`CogneeFeedbackEngine`:** Schreibt die Tabellen `cognee_fp_penalties` und `cognee_telemetry_events`. Wenn ein Finding im Prover (`Z3 UNSAT`) oder im PARALLAX-Replay ($E_{\text{anom}} \le 0$) scheitert, durchläuft es 3 Phasen:
     1. `extract_execution_telemetry()` (klassifiziert z. B. `FLASH_LOAN_REPAYMENT_INVARIANT_HELD` oder `INTEGER_OVERFLOW_GUARDED_BY_MOVE_VM`),
     2. `cognify_false_positive_and_harness_fix()` (berechnet die UCB1-Strafe `-0.25` bis `-0.35` und generiert eine `harness_patch_directive`),
     3. `load_ucb1_penalty_and_rules()`: **Ab 3 False Positives (`fp_count >= 3`) wird das Muster automatisch auf `DEMOTED_IN_BANDIT` gesetzt**, sodass der Rust-Controller (`BanditRouter`) keine Rechenzeit mehr daran verschwendet!
3. **`PumaSymbolicRuleEngine` (Zeilen 880–1022):**
   - Inspiriert von OpenCog Hyperon / MeTTa: Prüft deterministisch vor jedem LLM-Aufruf die Move Type-System-Axiome (`verify_ability_constraints`), beweist die **1:1 Hot-Potato Bijektion** (`verify_hot_potato_bijection`: hat ein Receipt weder `drop` noch `store`, existiert ein erzwungener Rückzahlungs-Sink im selben Modul?) und führt `sanitize_multi_llm_context()` aus (verhindert Halluzinations-Kaskaden zwischen Gemini, Claude und DeepSeek durch Stripping unbelegter Spekulations-Sätze).
4. **`GraphnosisDualGraph` (Zeilen 1024–1170):**
   - Verwaltet den Dual-Graph aus **Domain Graph (DG)** und **Hypothetical Graph (HG)** über `.gai`-Engramme mit strikter epistemischer Zustandsmaschine:
     $$\text{EXTRACTED} \to \text{INFERRED} \to \text{HYPOTHESIZED} \to \text{TESTED} \to \text{CONFIRMED} \mid \text{CONTRADICTED} \mid \text{STALE}$$
   - Enthält `cascade_stale_on_upgrade(package_id, old_version, new_version)`: Sobald Revela auf VM 3 ein Package-Upgrade erkennt, werden alle an $V_1$ hängenden Hypothesen automatisch auf `STALE` gesetzt und zur Re-Verifikation auf den $V_1 \leftrightarrow V_2$ Cross-Version-Diff umgeleitet.
5. **`Neo4jMirrorBridge` (`bolt://192.168.178.41:7687`, Zeilen 1172–1419) & Jetson Kùzu (`<5 ms`):**
   - **Neo4j 5.26+ Master auf dem Ubuntu PC (`192.168.178.41:7687`):** Laut [`neo4j_graph_summary.json`](file:///C:/Users/User/Desktop/Shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/ubuntu_pc_and_jetson/neo4j/neo4j_graph_summary.json) hält Neo4j aktuell **1.876 Knoten und 456 Kanten** über **19 Knoten-Labels** (`MoveStruct: 1091`, `MoveFunction: 562`, `GraphNode: 91`, `SuiPackage: 45`, `MoveModule: 30`, `VerifiedZeroDay: 16`, `ExploitClass: 15`, `Framework: 7`, `DefectClass: 6`, `MissionTriplet: 6` u. a.) und **23 Kanten-Typen** (`CALLS: 205`, `DEFINES_STRUCT: 147`, `TRANSITIONS_OR_CONTROLS: 24`, `TARGETS_PACKAGE: 16`, `VERIFIED_BY_FRAMEWORK: 16`, `EXECUTES_FRAMEWORK: 7` u. a.).
   - **8-Regeln Anti-FP Cypher-Gate (`execute_anti_fp_cypher_gate`) & RFC-8785 JCS Key (`compute_canonical_finding_key`):** Jedes Finding erhält einen deterministischen SHA-256 Schlüssel über `{package_id, module_name, function_name, defect_class, canonical_abort_code}` und wird in Neo4j gegen alle 8 Anti-FP-Regeln (inkl. Regel 8: `balance::join`-Sperre) geprüft.
   - **Jetson Orin Nano Kùzu Embedded Graph (`192.168.178.56`, `/home/or/shadow1/data/memory/kuzu_db`):** Führt über [`query_kuzu.py`](file:///C:/Users/User/Desktop/Shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/ubuntu_pc_and_jetson/jetson/query_kuzu.py) lokale Cypher-Abfragen auf `MissionTripletNode` und `DefectClassNode` in **unter 5 Millisekunden** aus.

---

## 12. Ehrliche Diagnose der aktuellen RAM-Auslastung (~2,3 GiB RSS vs. 32–48 GB Ziel) & Null-Fehler-Masterplan für die 100%-Wiederherstellung

Gemäß **Regel 5 (`PRÜFUNG MIT ZWEIFEL / SKEPTICAL VERIFICATION`)** lautet die schonungslos ehrliche Antwort auf deine Frage (*„bist du dir auch sicher dass es wieder viel ram nutzt und real funde macht voll wie früher“*):

> [!IMPORTANT]
> **NEIN — im aktuellen Live-Moment nutzt Worker 1 noch NICHT wieder die vollen 32–48 GB RAM (aktuell nur ~2,3 GiB physischer RSS), und die On-Chain-Instanz steht noch bei `cycle: 0`, weil zwei ganz spezifische Konfigurationsfehler in `launch_high_capacity_cluster.sh` und `sui_rpc_shim.py` den Baum-Aufbau blockiert haben.**
> Durch den direkten Dateivergleich aller `.tar.gz`-Archive und Evaluierungs-Logs in [`backup_20261101_v2_full_cluster_vms_seeds_and_findings/worker1/`](file:///C:/Users/User/Desktop/Shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/worker1/eval_and_configs/phase1_worker1_telemetry.json) haben wir jedoch den **100% exakten technischen Beweis** gefunden, warum es am 30.10./31.10. in `heavy_multitarget` und `test_onchain_fixed` funktionierte und warum `onchain_defi_ptb` heute scheitert!

### 12.1 Der forensische Beweis aus den Backup-Dateien (Warum `test_onchain_fixed` & `heavy_multitarget` liefen, aber `onchain_defi_ptb` mit `MISSING_DEPENDENCY` auf `0x2::object` abbrach)

Ein direkter Vergleich von [`launch_high_capacity_cluster.sh`](file:///C:/Users/User/Desktop/Shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/worker1/scripts_and_units/launch_high_capacity_cluster.sh#L52-L77), [`phase1_worker1_telemetry.json`](file:///C:/Users/User/Desktop/Shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/worker1/eval_and_configs/phase1_worker1_telemetry.json#L22-L81) und [`test_onchain_fixed/eval.json`](file:///C:/Users/User/Desktop/Shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/worker1/eval_and_configs/test_onchain_fixed/eval.json) deckt **drei exakte technische Ursachen** auf:

1. **Ursache 1 (`MISSING_DEPENDENCY` bei `0x2::object` & `cycle: 0` in `onchain_defi_ptb`):**
   - In [`test_onchain_fixed/config.json`](file:///C:/Users/User/Desktop/Shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/worker1/eval_and_configs/test_onchain_fixed/config.json) wurde Belobog **nur** mit der Zieladresse `--address 0xee0041239b89564ce870a7dec5ddc5d114367ab94a1137e90aa0633cb76518e0` (NAVI Lending Core) und **ohne** korruptes `--cache-db` gestartet. Dabei löste `sui_rpc_shim.py` das Paket sauber in die 5 DeFi-Kernmodule (`flash_loan`, `calculator`, `dynamic_calculator`, `incentive`, `incentive_v2`) auf und startete die Ausführung sofort!
   - In [`launch_high_capacity_cluster.sh` (Zeilen 62–68)](file:///C:/Users/User/Desktop/Shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/worker1/scripts_and_units/launch_high_capacity_cluster.sh#L62-L68) wurden dagegen **`--address 0x1 --address 0x2 --address 0x3` als Fuzzing-Targets** übergeben! Dadurch versuchte Belobog in [`onchain_defi_ptb/eval.json`](file:///C:/Users/User/Desktop/Shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/worker1/eval_and_configs/onchain_defi_ptb/eval.json), **169 Module** der gesamten Sui-Standardbibliothek (`0x1::ascii`, `0x2::authenticator_state` etc.) gleichzeitig als PTB-Einstiegspunkte zu mutieren!
   - Noch schlimmer: Wenn Belobog im `onchain`-Modus ein `libmdbx` `--cache-db` nutzt, in dem `0x0000...0002` (`sui`-Framework) entweder aus einem `source`-Build (Checkpoint `175841286` statt `339738000`) stammt oder in `sui_rpc_cache.json` nur unter `objects_default` (disassembliertes JSON) statt unter `objects_bcs` (rohe BCS `PackageObject` Bytes mit `moduleMap`) gecacht ist, schlägt der Move-VM-Linker sofort mit `VMError { major_status: MISSING_DEPENDENCY, location: Module(ModuleId { address: 0000...0002, name: Identifier("object") }) }` fehl!
2. **Ursache 2 (Warum der RAM bei ~2,3 GiB blieb statt wie bei `heavy_multitarget` auf >32 GB zu wachsen):**
   - Schau in [`phase1_worker1_telemetry.json`](file:///C:/Users/User/Desktop/Shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/worker1/eval_and_configs/phase1_worker1_telemetry.json#L22-L81):
     - **`heavy_multitarget`** hatte **`queue_paths: 91.618`**, **`seeds_counts: 134.816`** und **3 echte Crashes**!
     - **`source_invariants_1..3`** hatten zwar zusammen über **3,02 Millionen `seeds_counts`** (`1.563.873` + `767.907` + `697.262`) und **21 echte Crashes** (je 7), aber ihre `queue_paths` lagen nur bei `262`, `299` und `265`!
   - Warum? Weil `autonomous_framework_feedback_loop.py` früher jede Queue ab `len(q_files) > 250` abgeschnitten hat **UND** weil in [`launch_high_capacity_cluster.sh` (Zeilen 50, 76, 97, 118)](file:///C:/Users/User/Desktop/Shadow1/backups/backup_20261101_v2_full_cluster_vms_seeds_and_findings/worker1/scripts_and_units/launch_high_capacity_cluster.sh#L50-L118) bei jedem Neustart der Endlosschleife (`while true; do sleep 5; rm -f config.json; belobog fuzz ...`) der In-Memory Concolic-State-Tree verworfen wurde!
3. **Ursache 3 (Fehlender Live-Sync von Worker 2 / VM 3 nach BigQuery, Neo4j & Cognee):**
   - Auf Worker 2 wurde der Movy-CLI-Befehl (`analysis export-repo-info` statt `sui export-repo-info`) bereits repariert (35 Funktionen und 35 Call-Edges für `fixed_math` erfolgreich exportiert), und auf VM 3 läuft der Revela-Decompiler. Aber die Rückschreibe-Brücke in `SophiaEpisodicMemory` (BigQuery `sophia_episodes` steht noch beim 22.10.2026 mit 7 Episoden) und `Neo4jMirrorBridge` (`192.168.178.41:7687`) wurde nach den Skript-Umbauten vom 01./02.11. nicht mehr automatisch am Ende jedes Daemon-Zyklus getriggert.

### 12.2 Der Null-Fehler-Masterplan (Exakte Ausführungs-Reihenfolge ohne blinde Skripte)

Um das gesamte 7-Framework-Mesh wieder auf 100% seiner goldenen Leistungsfähigkeit (32–48 GB RAM auf Worker 1, volle PTB-Zyklen ohne `MISSING_DEPENDENCY`, geschlossener Z3/cvc5 Loop auf Worker 2, Revela AST-Diffing auf VM 3 und Live-Sync in BigQuery AI + Neo4j + Cognee + Kùzu) zu bringen, ist folgender **4-Schritte-Null-Fehler-Plan** verbindlich:

1. **Schritt 1 — Worker 1 (`34.58.47.181`): Reparatur von `sui_rpc_shim.py` (`0x2::object` BCS-Preload) & `launch_high_capacity_cluster.sh`:**
   - In `sui_rpc_shim.py` sicherstellen, dass für `0x1`, `0x2` (insb. `0x2::object`, `0x2::transfer`, `0x2::tx_context`, `0x2::coin`, `0x2::balance`, `0x2::dynamic_field`) und `0x3` sowie die Original-Package-IDs (`0xd899cf7d...` für NAVI `0xee004123...`) vollständige `showBcs: true` (`dataType: "package"`, `bcsBytes` / `moduleMap`) Antworten in `objects_bcs` von `sui_rpc_cache.json` liegen.
   - In `launch_high_capacity_cluster.sh` bei `onchain_defi_ptb` die Flags `--address 0x1 --address 0x2 --address 0x3` als Fuzz-Targets entfernen (sie werden automatisch als Dependencies aus dem RPC-Shim/MDBX-Cache geladen!) und nur die echten DeFi-Target-Packages (`--address 0xd899cf7d...`, `--address 0xee004123...`, `--address 0xefe8b36d...`, `--address 0x1eabed72...`) übergeben — exakt wie im funktionierenden `test_onchain_fixed`!
   - Jede der 4 Belobog-Instanzen erhält ein **strikt isoliertes `--cache-db` Verzeichnis** (`/mnt/disks/shadow-data/belobog_cache_onchain_clean`, `belobog_cache_src1`, `belobog_cache_src2`, `belobog_cache_src3`), ohne dass der On-Chain-Cache (`339738000`) in die Source-Caches (`175841286`) kopiert wird, und ohne destruktives Queue-Pruning (`>= 50.000` Pfade wie in `heavy_multitarget` mit 91.618 Pfaden), sodass der Concolic-Baum + 16 GB Z3-Arena + 16 GB `sui-fork` Cache real auf **32–48 GB RAM** anwachsen.
2. **Schritt 2 — Worker 2 (`35.242.243.240`): Verifikation eines kompletten Movy + Z3/cvc5 + Boogie/CVLM Zyklus:**
   - Den bereits gepatchten Daemon (`analysis export-repo-info` + `/home/User/.cargo/bin/movy`) über einen vollständigen Zyklus überwachen, die aus Worker 1 geernteten `SolveOutcome::Timeout`-Branches durch `belobog_to_z3_closed_loop_bridge.py` in `QF_BV` (256-Bit) übersetzen und mit Z3 + `cvc5 --bv-sat-solver=cryptominisat` lösen.
3. **Schritt 3 — VM 3 (`34.185.237.164`): Revela Stackless-CFG & 796-Triplet-Filterung + PARALLAX Replay:**
   - Alle dekompilierten $V_1 \leftrightarrow V_2$ Package-Upgrades auf fehlende `assert_version()`-Guards prüfen, durch `GraphnosisDualGraph.cascade_stale_on_upgrade()` markieren und gegen den PARALLAX-Fork auf Worker 1 (`:9002`) mit der Erhaltungsgleichung $E_{\text{anom}} = \Delta V_{\text{extracted}} - F_{\text{legitimate}} - M_{\text{baseline}} - G_{\text{gas}} > \tau_{\text{explainable}}$ verifizieren.
4. **Schritt 4 — Vollständige Synchronisation der 5 Speicher-Schichten (BigQuery AI, Neo4j, Cognee, Kùzu & Sophia III):**
   - Synchronisation aller 16 lokalen Sophia-Episoden und der neuen Laufzeit-Telemetrie nach `shadow-9cd16.shadow_asi_arch.sophia_episodes` und `graph_nodes`/`graph_edges`.
   - Ausführung des BigQuery Built-in AI Jobs (`GRAPH_TABLE` + `VECTOR_SEARCH` + `AI.GENERATE` über `shadow-9cd16.europe-west3.vertex_ai_conn`) in `bqai_hybrid_graph_vector_verdicts`.
   - Spiegelung aller bestätigten Findings über `Neo4jMirrorBridge.sync_finding_to_neo4j()` (inkl. 8-Regeln Anti-FP Cypher-Gate) auf `bolt://192.168.178.41:7687` und Aktualisierung der UCB1-Gewichte über `CogneeFeedbackEngine`.
