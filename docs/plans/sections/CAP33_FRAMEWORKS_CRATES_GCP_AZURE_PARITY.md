## Kapitel 33: Vollständige 14-Framework-Schnittstellenmatrix, Alle `28` Gebundenen Lokalen Rust-Crates (`F-27`/`F-28`) & Ehrliche GCP-vs.-Azure-Laufzeitparität (`v14.0` — `PKG-47..PKG-70`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** [`docs/plans/sections/CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md`](docs/plans/sections/CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md)  
> **Zugehörige Verträge & Stages:** [`config/frameworks.json`](config/frameworks.json) &bull; [`schemas/protocols_17_targets.schema.json`](schemas/protocols_17_targets.schema.json) &bull; [`STAGE-3 (PKG-49)`](docs/plans/stages/STAGE-3-PKG-49-protocols17-and-oracles.md) &bull; [`STAGE-6 (PKG-47/51)`](docs/plans/stages/STAGE-6-PKG-47-51-movy-smt-parallax-igs.md) &bull; [`STAGE-8 (PKG-54)`](docs/plans/stages/STAGE-8-PKG-54-gcp-17protocols-grpc-graphql-pyth-skry-knowdit.md) &bull; [`STAGE-16 (PKG-68..71)`](docs/plans/sections/CAP36_WORKTREES_CI_SONAR_PKG_MATRIX.md)

### § 33.1 Vollständige Schnittstellen-, CLI- & Erreichbarkeitsmatrix aller `14` Register-Frameworks (`config/frameworks.json`)

Das kanonische Framework-Register [`config/frameworks.json`](config/frameworks.json) führt exakt **14 Werkzeuge** unter der **Zero-Belobog-Doktrin** (`external_frameworks/belobog` ist aus dem aktiven Ausführungspfad ausgeschlossen; historische Seeds dienen ausschließlich als Read-Only-Kalibrierreferenz). Auf Azure (`40.90.237.97`) sind **11 produktiv aktiv** (`movy` nativ über `.sbf`/`.arrow` + `10` installierte Binaries/Dienste über den Arrow-Parameter-Projektor `project_decoupled_verifier_search_parameters` in `39,17 ms`), während **3 Werkzeuge ehrlich fail-closed abgegrenzt** sind:

| # | Framework-ID (`config/frameworks.json`) | Gepinnte Version / Patch-Bindung | Kanonischer CLI-Aufruf & Umgebungsvariable | Rust-/Python-Aufrufer (`Datei:Zeile`) | GCP `shadow-control` (`96 GiB`) | Azure `40.90.237.97` (`64 GiB`) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | **`movy`** (Movy Sovereign Core) | `v0.0.4` (`5f95c158` + `patches/movy_v13_intree.patch`, `31` gepatchte Dateien, `ethnum >= 1.5.3`) | `movy sui {fuzz,test,fuzz-one --trace,replay-seed --trace,static-analysis}` & `movy analysis {export-repo-info,call-graph,type-graph}` (`SHADOW_MOVY_BIN`) | `rust_controller/src/vm_execution_bridge.rs`, `scripts/movy_dual_solver_sync_orchestrator.py` (`--privilege-functions` + `21`-Target-Rotation) | **AKTIV** (`8` Worker, `/usr/local/bin/movy`) | **AKTIV** (`6` Worker, nativ `.sbf` + `.arrow`, `0` systemd-Errors nach Phase 3) |
| **2** | **`sui-prover`** (Asymptotic Sui Prover) | `1.5.3` (`949d1441`, vendored `external_frameworks/sui-prover`) | `sui-prover --path <spec-package>` (`SHADOW_SUI_PROVER_BIN`, benötigt `BOOGIE_EXE` + `Z3`) | `rust_controller/src/prover_smt.rs`, `adapters/sui-prover/src/lib.rs`, `src/sui_audit_workflow/real_framework_runner.py:L133` | **AKTIV** (`/usr/local/bin/sui-prover`, Gegenbeispiel-Beweis verifiziert) | **AKTIV** (`/usr/local/bin/sui-prover`, gespeist via `leontief_atlas_priors.arrow`) |
| **3** | **`boogie`** (Intermediate Verifier) | `3.5.8.0` (.NET 8+ NuGet Tool) | `boogie /version` (`SHADOW_BOOGIE_BIN` / `BOOGIE_EXE`) | Backend unter `sui-prover` (`prover_smt.rs`) | **AKTIV** (`/usr/local/bin/boogie`) | **AKTIV** (`/usr/local/bin/boogie`) |
| **4** | **`z3`** (Z3 SMT Solver) | `4.11.2` / `4.13.4` (`QF_BV` `256`-Bit) | `z3 -smt2 <constraints.smt2>` (`SHADOW_Z3_BIN`) | `scripts/real_dual_solver_smt_racer.py`, `rust_controller/src/prover_smt.rs`, `src/sui_audit_workflow/z3_formal_prover.py:L38` | **AKTIV** (`sat`/`unsat`/`timeout` verifiziert) | **AKTIV** (`4.13.4`, Dual-Solver-Racer mit Patched-Control) |
| **5** | **`cvc5`** (cvc5 SMT Solver) | `1.4.2` (`QF_BV` `256`-Bit) | `cvc5 --lang smt2 <constraints.smt2>` (`SHADOW_CVC5_BIN`) | `scripts/real_dual_solver_smt_racer.py`, `rust_controller/src/prover_smt.rs`, `crates_movy_adapted/movy_adapter_smt` | **AKTIV** (`/usr/local/bin/cvc5`) | **AKTIV** (`/usr/local/bin/cvc5`, orthogonaler Zweitsolver zu `z3`) |
| **6** | **`revela`** (Bytecode-Decompiler) | `1.0.1-alpha` (`8332be6f` / `a4b8b214`) | `revela --bytecode <module.mv>` (`SHADOW_REVELA_BIN`, verlangt kanonischen `0xA11CEB0B`-Header) | `adapters/decompiler/src/lib.rs`, `rust_controller/src/vm_execution_bridge.rs`, `edge_memory/kuzu_cpg_engine.py` | **AKTIV** (`11/11` Cetus + `8/8` Sui Bridge `.mv` dekompiliert) | **AKTIV** (`625` Mainnet-`.mv`-Module unter `/srv/shadow/ref/move_targets`) |
| **7** | **`movescanner`** (`12`-Template-Scanner) | `MoveScanner_v1.0_12Templates` (`CAP-01..TIME-12`, Rule-8 `balance::join`-Filter) | `move-scanner --help` (`SHADOW_MOVESCANNER_BIN`) | `scripts/knowdit_rex_ityfuzz_graph_engine.py:L581` (`run_skry_and_movescanner_gate`), `rust_controller/src/framework_adapters.rs` | **AKTIV** (`209` strukturierte Findings auf `cetus_clmm`, `36` Rule-8-Lints gefiltert) | **AKTIV** (speist `skry_movescanner_gate_status.json` & ArcadeDB) |
| **8** | **`skry`** (Datalog Static Analyzer) | `382f9cf2` (`SKRY_NO_LLM=1` deterministischer Modus + world-readable `tree-sitter`) | `python3 src/main.py <source_path> --skip-tests` (`SHADOW_SKRY_BIN`) | `scripts/knowdit_rex_ityfuzz_graph_engine.py:L581`, `edge_memory/sync_unified_multi_graph.py` (`8` Skry-Datalog-Kanten) | **AKTIV** (`capgraph.mmd` + `.facts.md` auf `cetus_clmm` & `deepbook`) | **AKTIV** (`SKRY_NO_LLM=1`, speist Kùzu L2 & ArcadeDB) |
| **9** | **`knowdit`** (`Sui_Move_to_Knowledge_Graph`) | `1.1.3` (`e106a3a6` + `patches/knowdit_smitkg.patch`) | `knowdit --package <pkg>` & `knowdit-parser -p <bytecode_dir> -s <sources_dir> --skip-build -n -o <out.json>` (`SHADOW_KNOWDIT_BIN`) | `scripts/knowdit_rex_ityfuzz_graph_engine.py:L179` (`run_knowdit_parser`), `rust_controller/src/vm_execution_bridge.rs:L54` (`KnowditEngineSummary`) | **AKTIV** (`606` Bytecode-Nodes / `2.116` Edges auf `deepbook`) | **AKTIV** (`knowdit_facts.json` `411 KB`, `683` `StaticDatalogFactNode` in `/dev/shm/shadow_ipc/`) |
| **10** | **`parallax`** (`sui-fork-real` HTTP/2 gRPC) | Tonic HTTP/2 `sui.rpc.v2` (`:9002` Bridge / `:9005` Local Fork) | `sui-fork-real status --json` (`SHADOW_PARALLAX_BIN`) | `rust_controller/src/parallax_fork.rs`, `adapters/sui-simulation/src/lib.rs`, `scripts/pyth_price_info_reader.py` (`12/12` `149B` Pyth-Objekte) | **AKTIV MIT MAINNET-CP** (`CP 339738000` `:9002` & `CP 341905794` `:9005` -> **`E3`-fähig**) | **AKTIV ALS DEVNET-FORK** (`shadow-sui-local-fork` `:9005` + `:9002` Proxy -> **`E2`-PTB-Receipts aktiv; für `E3` Mainnet-CP-Snapshot nötig!**) |
| **11** | **`sui-move-lint`** (Move 2024 Compiler Linter) | `sui 1.69.1` / `1.84.2` (`W99001..W99011`) | `sui move build --offline --lint --path <pkg>` (`SHADOW_SUI_BIN`) | `adapters/sui-compiler/src/lib.rs`, `rust_controller/src/framework_adapters.rs`, `vm_execution_bridge.rs` | **AKTIV** (`--offline --lint`) | **AKTIV** (`sui 1.84.2` `--offline --lint`) |
| **12** | **`certora-cvlm`** (Certora Move Prover) | `cvl-move-proto` (`c0984704`) + `scripts/cvlm_honest_wrapper.py` | `cvlm verify --package <pkg>` (`SHADOW_CERTORA_BIN`) | `scripts/cvlm_honest_wrapper.py` (parst `cvlm::manifest::*`-Regeln ehrlich, `verified=false`, `exit_code=127`) | **EHRLICH BLOCKIERT (`RC=127`)** — kein `CERTORAKEY` / `certoraSuiProver` | **EHRLICH BLOCKIERT (`RC=127`)** — fail-closed (`0` Fake-Proofs, `0` positiver Reward) |
| **13** | **`rex`** (ReX Suffix Chaining) | Quelle/Revision ungeklärt (`binary: null`) | `SHADOW_REX_BIN` (nicht installiert) | Fail-closed `Unavailable` in `framework_adapters.rs` (`reward = 0.0`) | **NICHT INSTALLIERT** (bewusst keine Namenskollision installiert) | **NICHT INSTALLIERT** (`Unavailable`, `0.0` Reward) |
| **14** | **`ityfuzz`** (ItyFuzz Move Support) | `0.1.0` (`80e3b441`, `nightly-2024-01-01 --features sui_support`) | `ityfuzz move -t <build-directory>` (`SHADOW_ITYFUZZ_BIN`) | Abgegrenzt in `knowdit_rex_ityfuzz_graph_engine.py` | **CLI GEBAUT, MOVE-VM INKOMPATIBEL** (`UNKNOWN_VERSION` `RC=101` auf Move v6/v7) | **NICHT IM AKTIVEN LOOP** (Move v6/v7 Bytecode wird durch `movy v0.0.4` abgedeckt) |

---

### § 33.2 Vollständiges Inventar aller `28` Lokal Gebundenen Rust-Crates + `6` Agent-Crates + `pub mod monitor;` (`F-27` / `F-28`)

Das Schutzgesetz `F-27` / `F-28` wird bei jedem Commit und in jeder CI-Pipeline durch `scripts/release/gitops_guard.py check-protection` (`EXPECTED_BOUND_LOCAL_CRATES = 28` + `pub mod monitor;` + `bound_local_crates_count() == 28` in [`rust_controller/src/lib.rs`](rust_controller/src/lib.rs)) erzwungen:

| Crate-Familie | Anzahl | Gebundene Pfad-Abhängigkeiten in [`rust_controller/Cargo.toml`](rust_controller/Cargo.toml) | Architektur-Rolle im Gesamtsystem |
| :--- | :---: | :--- | :--- |
| **A. Souveräne Kern-Crates (`crates/*`)** | **`16`** | `shadow-domain` (`crates/domain`), `shadow-campaign-controller` (`crates/campaign-controller`), `shadow-capability-registry` (`crates/capability-registry`), `shadow-scheduler` (`crates/scheduler`), `shadow-graph-model` (`crates/graph-model`), `shadow-graph-store` (`crates/graph-store`), `shadow-graph-projection` (`crates/graph-projection`: `CsrMatrixF64`, `HdcSignature4096`), `shadow-property-model` (`crates/property-model`), `shadow-property-backends` (`crates/property-backends`), `shadow-search-planner` (`crates/search-planner`), `shadow-context-builder` (`crates/context-builder`), `shadow-model-router` (`crates/model-router`), `shadow-evidence-store` (`crates/evidence-store`: `ZeroCopyCheckpointDescriptor`, `TgmsTrustBoundaryDescriptor`), `shadow-validators` (`crates/validators`), `shadow-replay` (`crates/replay`), `shadow-observability` (`crates/observability`) | Typsichere Domänenmodelle, CSR-/HDC-Graphprojektionen, Kampagnensteuerung, `PropertySpec`-Backends, unveränderliche Evidenz-Deskriptoren (`Gate A–D`) und strukturierte Telemetrie |
| **B. Adaptierte Movy-Subsysteme (`crates_movy_adapted/*`)** | **`7`** | `movy_adapter_dof` (Dynamic Object Fields), `movy_adapter_flash` (Flash-Loan-Wrapper), `movy_adapter_graph` (Call-/Type-Graph-Brücke), `movy_adapter_oracles` (`7` Sui-Oracles inkl. `InfiniteLoop` & `PrecisionLoss`), `movy_adapter_orchestrator` (Worker-Koordination), `movy_adapter_sequence` (PTB-Sequenzmutation), `movy_adapter_smt` (Concolic-SMT-Brücke) | Verbindet den gepatchten `external_frameworks/movy`-Kern (`10` Upstream-Crates) ohne Belobog-Abhängigkeiten mit dem `shadow-rust-controller` |
| **C. Externe Verifier-Adapter (`adapters/*`)** | **`5`** | `shadow-adapter-decompiler` (`adapters/decompiler` -> Revela), `shadow-adapter-rust-fuzz` (`adapters/rust-fuzz` -> Movy Fuzz), `shadow-adapter-sui-compiler` (`adapters/sui-compiler` -> `sui move build --offline --lint`), `shadow-adapter-sui-prover` (`adapters/sui-prover` -> `sui-prover` + Boogie), `shadow-adapter-sui-simulation` (`adapters/sui-simulation` -> PARALLAX `:9002/:9005`) | Einheitliche `NormalizedExecutionResult`-Übersetzung, Timeout-Isolation und fehlerfreie Fehlerklassifikation |
| **Summe lokal gebunden (`F-27`)** | **`28`** | **`16 + 7 + 5 = 28` Pfad-Crates** + **`pub mod monitor;`** in `rust_controller/src/lib.rs` | Geprüft durch `gitops_guard.py:L261` (`validate_f27_f28_text`) |
| **D. Workspace-Forschungsagenten (`agents/*` in Root-`Cargo.toml`)** | **`+6`** | `agents/domain-curator`, `agents/planner`, `agents/specification-author`, `agents/framework-specialist`, `agents/skeptic`, `agents/maintenance` | 6-Rollen-Sicherheitsforschungs-Schwarm (Kuratierung $\to$ Hypothese $\to$ Spezifikation $\to$ Werkzeuglauf $\to$ Skeptiker-Gegenprobe $\to$ Wartung) |

---

### § 33.3 Live-Service-Diagnose auf Azure (`40.90.237.97`), GCP-vs.-Azure-Parität & Behebung der letzten 3 Restlücken

#### 1. Verifizierter Zustand aller `6` systemd-Dienste auf Azure (`40.90.237.97`, Release `pkg68_p3_20261129`)
- **`shadow-prometheus-exporter.service` (`active`):** `0` Errors/Skips; liest `shadow_ipc_bus.sqlite3` strikt read-only (`?mode=ro`) auf `:9101`.
- **`shadow-arcadedb.service` (`active`):** `0` Errors/Skips; JMX fest auf `127.0.0.1` gebunden, `UNIQUE`-Index gehärtet, `683` Datalog-Fakten & `527` Findings live.
- **`shadow-sui-local-fork.service` (`:9005`, `active`) & `shadow-sui-9002-bridge.service` (`:9002`, `active`):** `0` Errors/Skips; verarbeitet reale signaturfreie BCS `TransactionData::V1`-PTBs.
- **`shadow-rust-controller.service` (`active`, `PID=2522801`):** **`0` Errors in `journalctl -p err` nach Phase-3-Cutover** (vorheriger falscher Pfad `/srv/shadow/prod/data/move_targets/supra_oracle` wurde auf `/srv/shadow/ref/move_targets` korrigiert; `supra_oracle` besitzt real `0` `.mv` auf Mainnet; bei `Movy_Fuzzer exit=101` auf `pyth_oracle` setzt die Guardrail sauber `reward=0.0, record_pull=false`).
- **`shadow-movy-orchestrator.service` (`active`):** **`0` Errors in `journalctl -p err` nach Phase-3-Cutover**; rotiert über `21` Targets mit `--privilege-functions` und liest `.sbf`/`.arrow` direkt aus `/dev/shm/shadow_ipc/`.

#### 2. Die 3 exakt lokalisierten Rest-Paritätspunkte zwischen GCP (`shadow-control`) und Azure (`40.90.237.97`)
1. **`[Gate-A DOF] checkpoint_root`-Fallback in `result_schema.rs:L533-555` *(in diesem Plan-Commit lokal behoben)*:**
   - **Ursache:** `NormalizedResult::build_checkpoint_descriptor` prüfte `/dev/shm/shadow/checkpoint_full` und `resolve_shadow_checkpoint_root()`, fiel im `else`-Zweig (wenn auf Azure noch kein physisches Checkpoint-Verzeichnis gemountet ist) jedoch hart auf die alte GCP-Konstante `CHECKPOINT_FULL_SSD_ROOT` (`/mnt/disks/shadow-data/checkpoint_full`) zurück.
   - **Fix:** Auf Azure-Hosts (`/srv/shadow` vorhanden) fällt `build_checkpoint_descriptor` nun sauber auf `shadow_evidence_store::AZURE_CHECKPOINT_REF_ROOT` (`/srv/shadow/ref/checkpoint_full`) bzw. einen expliziten `SHADOW_CHECKPOINT_ROOT`-Override zurück (`0` GCP-Pfadlecks im Azure-Log).
2. **Mainnet-Checkpoint-Snapshot für `E3` auf Azure `:9005` (`PKG-70C`):**
   - **Ehrliche Grenze:** Auf GCP lief PARALLAX gegen die Mainnet-Checkpoints `339738000` (`:9002`) und `341905794` (`:9005`). Auf Azure läuft `:9005` aktuell als lokaler Devnet-Fork ohne hydrierten Mainnet-Checkpoint-Snapshot. Dadurch sind technische **`E2`-Nachweise** (`>= 2` unabhängige Zeugenfamilien + Patched-Negative-Control) auf Azure voll möglich, ökonomische **`E3`-Bounty-Freigaben (`> $100` ungepatchter Mainnet-Drain)** erfordern jedoch zwingend die Synchronisation des Mainnet-Checkpoint-Snapshots nach `/srv/shadow/ref/checkpoint_full` oder das Gegen-Replay auf `PRODUCTION_GCP`.
3. **Natives `tree-sitter-move` (`move.so`) auf Azure (`PKG-70B`):**
   - Wie in [`Kapitel 32 § 32.4`](#kapitel-32-vollständige-6-graph---memory-topologie-nativer-arrowsbfsqlite-wal-hochgeschwindigkeitsbus-zero-deletion-schutz--tree-sitter-move-nachrüstplan-v140--pkg-45pkg-70) spezifiziert, läuft bis zum Staging-Build von `/opt/shadow/shared/grammars/move.so` der deterministische Fallback `structural_move_revela_ast_cfg` ohne Datenverlust.

---

### § 33.4 Architekturzeichnungen: 14-Framework-Routing & 28-Crate-Bindungstopologie

```mermaid
flowchart LR
    subgraph Bus["/dev/shm/shadow_ipc/ (Zero-JSON Binärbus)"]
        SBF["leontief_atlas_priors.sbf (0,0877 ms)"]
        ARR["leontief_atlas_priors.arrow (0,62 ms)"]
    end

    subgraph Native["Nativ Binär Gekoppelt"]
        RC["shadow-rust-controller (Safe-Rust)"]
        MO["movy v0.0.4 (31 gepatchte Dateien, 6/8 Worker)"]
    end

    subgraph Projected["Arrow-Parameter-Projektor (39,17 ms -> 10 Aktive Tools)"]
        T1["sui-prover 1.5.3 + boogie 3.5.8.0"]
        T2["z3 4.13.4 + cvc5 1.4.2 (QF_BV256 Racer)"]
        T3["revela 1.0.1-alpha (0xA11CEB0B .mv)"]
        T4["skry (SKRY_NO_LLM=1) + move-scanner (12 Tpl)"]
        T5["knowdit 1.1.3 + knowdit-parser (683 Facts)"]
        T6["sui-move-lint (1.84.2 --offline --lint)"]
        T7["parallax (:9002/:9005 HTTP/2 gRPC + 12 Pyth 149B)"]
    end

    subgraph Blocked["Fail-Closed Abgegrenzt (reward = 0.0)"]
        B1["certora-cvlm (cvlm_honest_wrapper RC=127)"]
        B2["rex (nicht installiert -> Unavailable)"]
        B3["ityfuzz 0.1.0 (Move v6/v7 UNKNOWN_VERSION)"]
    end

    SBF --> RC
    SBF --> MO
    ARR --> RC
    ARR --> T1
    ARR --> T2
    ARR --> T3
    ARR --> T4
    ARR --> T5
    ARR --> T6
    ARR --> T7
    RC -.->|"Ehrliche Status-Prüfung ohne Fake-Proofs"| B1
    RC -.-> B2
    RC -.-> B3
```

```mermaid
flowchart TD
    subgraph RootWS["Workspace & Schutzgesetz F-27 / F-28 (gitops_guard.py)"]
        LIB["rust_controller/src/lib.rs — pub mod monitor + bound_local_crates_count() == 28"]
        C16["16 Crates in crates/* (domain, scheduler, graph-*, property-*, evidence-store, replay, ...)"]
        M7["7 Crates in crates_movy_adapted/* (dof, flash, graph, oracles, orchestrator, sequence, smt)"]
        A5["5 Crates in adapters/* (decompiler, rust-fuzz, sui-compiler, sui-prover, sui-simulation)"]
        AG6["6 Forschungs-Rollen in agents/* (domain-curator, planner, spec-author, specialist, skeptic, maintenance)"]
    end

    C16 --> LIB
    M7 --> LIB
    A5 --> LIB
    AG6 -.->|"Workspace-Mitglieder in Root Cargo.toml"| LIB
```
