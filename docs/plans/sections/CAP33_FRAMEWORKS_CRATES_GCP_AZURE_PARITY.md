## Kapitel 33: Wofür Jedes `external_framework` Dient, Autonome Inter-Framework-Kommunikation (`Revela -> Skry/Knowdit -> Movy 10 Subcommands <-> Prover/SMT -> PARALLAX`), Die `7 Orakel-Löcher` & Alle `28` Gebundenen Rust-Crates (`v15.0`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** [`docs/plans/sections/CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md`](docs/plans/sections/CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md)  
> **Abgeglichene Quellen & Verträge:** [`config/frameworks.json`](config/frameworks.json) &bull; [`shadow1_full_architecture_master_plan.md`](shadow1_full_architecture_master_plan.md) (`§24.3`, `§25.3`, `§27`, `§32`) &bull; [`docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md`](docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md) &bull; [`schemas/protocols_17_targets.schema.json`](schemas/protocols_17_targets.schema.json)

### § 33.1 Wofür ist jedes der `14` Frameworks da — und welches „Orakel-Loch“ schließt SHADOW durch gezielte Vorfütterung?

Kein einzelnes Sicherheitswerkzeug findet komplexe Sui-Move- und Multi-Protokoll-Bugs allein: Statische Scanner liefern ungeprüfte Warnungen, Fuzzer ersticken an engen `assert!`-Guards (`82.336` Pre-Execution-Aborts), Prover brauchen nicht-tautologische Spezifikationen, und Fork-Simulatoren brauchen typgültige Multi-Step-BCS-PTBs. Deshalb nutzt SHADOW jedes Framework **exakt für seine strukturelle Stärke** und schließt dessen blindes „Orakel-Loch“ durch **direkte Artefakt-Übergabe des Vorgänger-Tools**:

| # | Framework (`external_frameworks/` / CLI) | Wofür es in SHADOW exakt da ist (Spezialstärke) | Blindes „Orakel-Loch“ bei isoliertem Aufruf | Wie SHADOW es vorfüttert & mit dem nächsten Framework koppelt (`Inter-Framework Handoff`) | GCP / Azure Status |
| :---: | :--- | :--- | :--- | :--- | :--- |
| **1** | **`revela`** (`1.0.1-alpha`, `revela -b <mod.mv>`) | Dekompiliert geschlossenen On-Chain-Bytecode (`0xA11CEB0B`, `625` `.mv`-Module inkl. `FlowX`, `Bluefin`, `Kriya`, `Nemo`, `Typus`) zurück in lesbaren Move-Code und macht **Upgrade-Diffs (`V1 -> V2` Version-Skew `C6`/`D5`)** sichtbar. | Liefert nur dekompilierten Text ohne Aussage über Erreichbarkeit oder Ausbeutbarkeit. | Extrahiert `.mv` aus `:9002/:9005` `GetObject` $\to$ `dual_graph::diff_cross_package_upgrade(V1, V2)` $\to$ übergibt geänderte Struct-/SharedObject-Funktionen direkt an `tree-sitter-move`, `Skry` und `sui-prover --functions`! | **AKTIV** auf GCP & Azure |
| **2** | **`sui-move-lint`** (`sui 1.69.1/1.84.2`, `--offline --lint`) | Schneller `T0`-Compiler-Check (`W99001..W99011`): erkennt `unused_capability`, `unconsumed_hot_potato` (`D1`) und unsichere Casts in Move-2024-Paketen. | Rein syntaktisch/lokal; viele Lints sind ohne Wirtschaftsfluss harmlos. | Filtert Rule-8-Rauschen (`balance::join`) aus und speist echte Hot-Potato-/Cap-Anomalien als `T0`-Vorbedingungen in `PropertySpec`. | **AKTIV** auf GCP & Azure |
| **3** | **`skry`** (`SKRY_NO_LLM=1`, Datalog) | Interprozedurale Datalog-Faktenextraktion (`writes_shared`, `reads_feed`, `takes_cap`, `transfers`, `mints_burns`, `dof_access`, `upgrade_dep`) über ganze Pakete. | Keine Pfad-Machbarkeits- oder Wertfluss-Rechnung (`256`-Bit). | Schreibt deterministische Fakten in `kuzu_l2_db` (`W1..W11`) $\to$ `kuzu_l2_w1_w10.arrow` $\to$ triggert im selben Zyklus `Movy --include-functions` & `Z3/cvc5`! | **AKTIV** auf GCP & Azure |
| **4** | **`movescanner`** (`12` Templates `CAP-01..TIME-12`) | Schneller Bytecode-/Quell-Musterscanner (`63 ms/Mod`) für fehlende Capability-Checks (`C1–C3`) und Clock-/Zeit-Fehler (`E1–E5`). | Schwach bei tiefer `Q64.64`-Arithmetik (`A1`); keine Gegenkontrolle. | Kombiniert mit `Knowdit` in `run_skry_and_movescanner_gate()` (`knowdit_rex_ityfuzz_graph_engine.py:L581`) $\to$ hebt Kanten-Gewichte für Leontief. | **AKTIV** auf GCP & Azure |
| **5** | **`knowdit`** (`1.1.3` + `knowdit-parser`, `external_frameworks/knowdit`) | Baut aus Move-Bytecode (v6) & Move-2024-AST den semantischen DeFi-Wissensgraphen (`SharedObject`-Mutationen, `Capabilities`, Call-Graph: `683` `StaticDatalogFactNode` in `knowdit_facts.json`). | Statischer Graph ohne dynamische Transaktionssequenzen. | Speist direkt `[GraphActionLoop]` in `rust_controller/src/main.rs` sowie die `N=529` funktionsgranulare Leontief-Matrix! | **AKTIV** auf GCP & Azure |
| **6** | **`movy` (`v0.0.4` Sovereign Core, `external_frameworks/movy`)** | **`10` Crates (`488 pub fn`s, `43` Flags, `10` Subcommands):** Hochdurchsatz In-Memory-Greybox-Fuzzer (`700–5.000 PTBs/s`), Concolic `TreeTracer`, statische Analyse, Repo-/Call-/Type-Graph-Export und `7` native Sui-Oracles (`Proceeds`, `Overflow`, `PrecisionLoss`, `TypedBug`, `TypeConversion`, `BoolJudgement`, `InfiniteLoop`). | Ohne Führung bleibt Fuzzer an engen `u256`-Bitmasken/`assert!`-Guards hängen oder fuzzt irrelevante Helper. | **Vollnutzung aller 10 Subcommands (`§ 33.2`):** Leontief Adjoint $y_j$ setzt `--privilege-functions`, Primal $x_i$ setzt `--include-functions`, `invariant_synthesizer.rs` injiziert `--extra-sources shadow_oracle_<target>.move`, und `Z3SeedFeedbackTransmuter` liefert exakte 32B-BCS-Seeds zum Guard-Durchbruch! | **AKTIV** (`8` W. GCP / `6` W. Azure) |
| **7** | **`sui-prover` (`1.5.3`, `external_frameworks/sui-prover`) + `boogie` (`3.5.8.0`)** | **`5` Crates (`1.495 pub fn`s, `31` Flags):** Formale funktionale Verifikation von Move-2024-Modulen (`#[ext(spec(prove, target=...))]`) über Boogie-Zwischensprache. | Ohne Domänen-Spezifikation beweist er nur Abwesenheit trivialer Aborts, nicht ökonomische Solvenz (`B1/B3/B5`). | `invariant_synthesizer.rs` generiert aus den `30` Defektklassen (`A1–F5`) & Sheaf-Spannungen gezielte Solvenz-/Rundungs-Specs und ruft `sui-prover --functions <top_y> --split-paths --use_array_theory` inkl. Patched-Negativkontrolle auf. | **AKTIV** auf GCP & Azure |
| **8–9** | **`z3` (`4.13.4`) + `cvc5` (`1.4.2`) Dual-Solver Racer** | Exakte bitgenaue `QF_BV` `(_ BitVec 256)`-Entscheidung für `Q64.64`-Shifts (`checked_shlw`), $\lfloor a S / A \rfloor$-Share-Inflation und Orakel-Konfidenzschranken. | Zwei Solver auf einer ungeerdeten Formel beweisen nichts über echten Bytecode. | Nur `[BYTECODE_GROUNDED_SMT2]` mit verifiziertem Quell-SHA-256 wird akzeptiert; jedes `SAT`-Modell wird über `Z3SeedFeedbackTransmuter` (`Exact/Plus1/Minus1/BitFlip/Dust`) sofort in ausführbare BCS-Inputs für `Movy` & `PARALLAX` übersetzt! | **AKTIV** auf GCP & Azure |
| **10** | **`parallax` (`sui-fork-real` HTTP/2 gRPC `:9002` / `:9005`)** | Zustandsbehaftete Multi-Protokoll-PTB-Simulation (`SimulateTransaction`) auf echten Objektzuständen + `149B` Pyth-Preisfeeds (`FlashLoan -> Oracle/Swap -> Liquidate -> Repay`). | Braucht exakt typisierte `TransactionData::V1`-BCS-Ketten (`SplitCoins`, `Argument::Result(0)`) und einen echten Mainnet-Checkpoint für `E3`. | Empfängt Kandidaten aus `Movy` + `Z3/cvc5` + `multi_protocol_aggregator.rs` und führt **inline** sowohl den Unpatched-Run (`:9002`) als auch die gekoppelte **Patched-Negative-Control (`:9005` $\le \$0$)** aus (`0` Hängenbleiben bei `NOT_RUN`). | **GCP: Mainnet-CP (`E3`)** · **Azure: Devnet-Fork (`E2`; Mainnet-CP syncbar)** |
| **11–13** | **`certora-cvlm` (`RC=127`), `rex`, `ityfuzz` (`0.1.0`)** | `cvl-move-proto` Regelparser (`cvlm_honest_wrapper.py`); `ityfuzz` EVM/Move-Hybrid; `rex` Platzhalter. | `certoraSuiProver`/`CERTORAKEY` nicht installiert; `ityfuzz` scheitert mit `UNKNOWN_VERSION` an Move v6/v7; `rex` unaufgelöst. | **100 % ehrlich fail-closed (`reward = 0.0`, `record_pull = false`, `0` Fake-Proofs).** Historisches `Belobog` bleibt im produktiven Kern stillgelegt (`Zero-Belobog`), steht aber für isolierte Staging-Benchmarks (`64-Slot / 4 MiB` Ringpuffer, `§24.3`) kontrolliert als Vergleichsreferenz bereit. | **Fail-Closed abgegrenzt** |

---

### § 33.2 Vollständige Aktivierung aller `10` Subcommands & Präzisions-Flags von `Movy v0.0.4` (`Keine ungenutzten Fähigkeiten!`)

In [`nonlinear_graph_engine.py:project_decoupled_verifier_search_parameters`](src/sui_audit_workflow/nonlinear_graph_engine.py#L1795-L1825) und [`vm_execution_bridge.rs`](rust_controller/src/vm_execution_bridge.rs) sind alle **10 Subcommands** (`7` unter `movy sui`, `3` unter `movy analysis`) mit klaren Upstream-/Downstream-Partnern verankert:

1. **`movy analysis export-repo-info`**, **`movy analysis call-graph`** & **`movy analysis type-graph`:** Exportieren aus kanonischen `0xA11CEB0B` `.mv`-Paketen digest-adressierte Modul-, Typ- und Call-Graphen direkt in die Kùzu-CPG-/DualGraph-Vorstufe.
2. **`movy sui static-analysis`:** Statischer Vorlauf über alle `17` Protokolle (mit Rule-8-Filter gegen harmlose `balance::join`-Warnungen) $\to$ liefert Funktionsziele an `movy sui fuzz`.
3. **`movy sui trace-tx`:** Extrahiert reale historische Transaktionssequenzen aus lokalen Checkpoints als typgültige Sequenz-Vorlagen für `movy_adapter_sequence`.
4. **`movy sui build-deploy`** & **`movy sui test`:** Lokale Offline-Kompilierung und deterministische Invarianten-Fixtures (`--object-mapping` $\times$ `--test-ty`) ohne Netzwerkzugriff.
5. **`movy sui fuzz`:** Produktiver Hauptfuzzer mit **`--privilege-functions <top_adjoint_y>`**, **`--include-functions <top_primal_x>`**, **`--flash-wrapper {cetus,navi,deepbook,scallop,suilend}`**, **`--extra-sources shadow_oracle_<target>.move`** und **`--rpc 127.0.0.1:9005`**.
6. **`movy sui fuzz-one --trace`** & **`movy sui replay-seed --trace`:** Gezielte Einzel-Seed-Nachverfolgung und `(_ BitVec 256)`-Concolic-Branch-Inversion für jeden durch `Z3/cvc5` oder `Movy` gemeldeten Kandidaten vor der Übergabe an `PARALLAX :9002/:9005`.

---

### § 33.3 Schutzgesetz `F-27` / `F-28`: Alle `28` Lokal Gebundenen Rust-Crates + `6` Agent-Crates + `pub mod monitor;`

Geprüft bei jedem Commit durch `gitops_guard.py check-protection` (`EXPECTED_BOUND_LOCAL_CRATES = 28`):
- **`16` Souveräne Kern-Crates (`crates/*`):** `domain`, `campaign-controller` (`Markov S0..S8`), `capability-registry`, `scheduler` (`PrequentialHedgeCalibrator`), `graph-model` (`TemporalHyperedge`, `BitemporalInterval`), `graph-store` (`GraphBackend`), `graph-projection` (`BitVectorProjection`, `CsrMatrixF64`, `HdcSignature4096`), `property-model`, `property-backends`, `search-planner` (`AtlasLeontiefMissionPrior`), `context-builder`, `model-router`, `evidence-store` (`ZeroCopyCheckpointDescriptor`, `TgmsTrustBoundaryDescriptor`, `AZURE_CHECKPOINT_REF_ROOT`), `validators`, `replay`, `observability` (`FrameworkHandoffSpan` mit `IG/s`).
- **`7` Adaptierte Movy-Subsysteme (`crates_movy_adapted/*`):** `movy_adapter_dof`, `movy_adapter_flash`, `movy_adapter_graph`, `movy_adapter_oracles`, `movy_adapter_orchestrator`, `movy_adapter_sequence`, `movy_adapter_smt`.
- **`5` Externe Verifier-Adapter (`adapters/*`):** `decompiler` (`Revela`), `rust-fuzz` (`Movy`), `sui-compiler` (`sui move build --offline --lint`), `sui-prover` (`sui-prover` + `Boogie`), `sui-simulation` (`PARALLAX :9002/:9005`).
- **`+6` Forschungs-Agenten (`agents/*` in Root-`Cargo.toml`):** `domain-curator`, `planner`, `specification-author`, `framework-specialist`, `skeptic`, `maintenance` + **`pub mod monitor;`** in [`rust_controller/src/lib.rs`](rust_controller/src/lib.rs).

---

### § 33.4 Architekturzeichnung: Geschlossene Inter-Framework-Kommunikation (Wie die Werkzeuge sich gegenseitig steuern)

```mermaid
flowchart TD
    subgraph T0["Stufe T0/T1: Dekompilierung, Move-2024 AST & Statische Datalog-Fakten"]
        REV["Revela -b (0xA11CEB0B .mv) — V1 -> V2 Upgrade-Skew Diff (C6/D5)"]
        LINT["sui move build --offline --lint + tree-sitter-move (move.so)"]
        DAT["Skry (W1..W11) + MoveScanner (12 Tpl) + Knowdit (683 DeFi-Fakten)"]
    end

    subgraph Brain["Mathematische & Kognitive Übersetzung (Kein blindes Fuzzing!)"]
        LEO["8-Operator Leontief + 8-Subset Synergie — High Adjoint y (Roots) vs. High Primal x (Sinks)"]
        SYN["invariant_synthesizer.rs — Kompiliert shadow_oracle_<t>.move + QF_BV256 .smt2 + #[ext(spec)]"]
    end

    subgraph T2["Stufe T2/T3: Gegenseitige Verstärkung zwischen Fuzzer, Prover & Dual-SMT"]
        MOVY["Movy v0.0.4 (10 Subcommands) — fuzz (--privilege-functions, --extra-sources) + fuzz-one/replay-seed"]
        PROV["Sui-Prover 1.5.3 + Boogie 3.5.8 — --functions <top_y> --split-paths"]
        SMT["Z3 4.13.4 + cvc5 1.4.2 Racer — Bytecode-geerdetes (_ BitVec 256)"]
        TRANS["Z3SeedFeedbackTransmuter — SAT-Modell -> Exact/Plus1/Minus1/BitFlip 32B BCS-Seeds"]
    end

    subgraph Gate["Stufe T3+: Mehrprotokoll-Replay & Gekoppelte Gegenkontrolle"]
        PAR["PARALLAX :9002 (Unpatched) & :9005 (Inline Patched-Control <= $0) + 12x 149B Pyth"]
    end

    REV --> LINT --> DAT --> LEO --> SYN
    SYN -->|"--extra-sources + --privilege-functions"| MOVY
    SYN -->|"#[ext(spec)] Move-2024 Invarianten"| PROV
    SYN -->|"QF_BV256 Constraints"| SMT
    SMT -->|"SAT-Gegenbeispiel"| TRANS
    TRANS -->|"Knackt enge u256-Guards in Movy"| MOVY
    MOVY -->|"Stagnation / Abort > 95% -> AdaptiveInvariantMutation"| SYN
    MOVY -->|"Crash-Trace / PTB-Seed"| PAR
    PROV -->|"Disproved Witness"| PAR
    TRANS -->|"Konkrete CallArgs"| PAR
```
