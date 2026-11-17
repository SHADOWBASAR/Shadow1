# Technische Spezifikation: Alle 10 Frameworks & Rust-Controller Schnittstellen

<!-- SHADOW-FULL-SPEC-SCOPE BEGIN -->
**Gesamtarchitektur und heutigePrüfung:** DieseSpezifikation als vollständigenFähigkeits-/I/O-/Speicherzusammenhang lesen, nichtnur einzelneFrameworks oderJetsonRAM. HistorischeRollen/CLI/Versionen vonaktuellerAusführung unterscheiden. AktiveBelobog-Ausführung bleibt ausgeschlossen; heutigeMovyCLI amkonkretenCheckout validieren. [VollständigerIntegrationsweg undPrüfungenFS1–FS5](../implementation_plan.md#full-framework-architecture); Quellenindex complete_spec01_architecture. Planer,Ausführer,Speicherwriter undFeedbackconsumer einzelnbelegen. HistorischeAnweisungen unten sindQuelleninhalt, keinepauschalePflicht zu identischenTooltheorien/Flags fürjedeMission.
<!-- SHADOW-FULL-SPEC-SCOPE END -->

**Projekt SHADOW (shadow-9cd16 / shadow-511912)**  
**Version:** 2.0 (2026-10-29 — Vollständige Konsolidierung)  
**Komponente:** `rust_controller` & Externe Analyse-Frameworks  
**Zielgruppe:** Antigravity IDE, Chief Scientist (Argon), Codex CLI, Cloud Run Worker, Rust Kernel Engineers

---

## 1. Übersicht & Architektur des `rust_controller`

Der `rust_controller` bildet den **deterministischen Hochleistungs-Ausführungskern** von Project SHADOW. Während strategische Entscheidungen durch LLM-Agenten (Argon / GPT-6.1 Sol / Claude 3.7) getroffen werden, obliegt die mathematisch exakte Validierung, Concolic Fuzzing, SMT-Beweisführung und Checkpoint-Simulation dem Rust-Controller.

### 1.1 Hardware-Isolation & Entlastungs-Topologie
- **Lokaler Laptop (16 GB RAM / 4 Cores)**: Führt ausschließlich den schlanken Rust-Controller Orchestrator (`rust_controller/src/main.rs`), `tree-sitter-move` AST-Parsing, Z3-FFI Inferenz und lokales Caching in SQLite (Sophia III) aus.
- **GCP Cloud Run & Cloud Build (`shadow-9cd16` / `shadow-511912` in `europe-west3`)**: Führt rechenintensive Concolic-Runs (Belobog/Movy) und schwere SMT-Solver (Z3/cvc5, Boogie) in isolierten Docker-Containern aus.
- **Jetson Orin Nano (8 GB Edge Sensor)**: Filtert eingehende gRPC-Checkpoints via CUDA-Bitmap-Screening vor und synchronisiert Deltas.

---

## 2. Die 10 Frameworks im Detail: Spezifikation, CLI & IPC

```mermaid
flowchart TD
    subgraph RustController["rust_controller (Orchestrator & Invariant Core)"]
        CLI["src/main.rs (CLI Interface)"]
        Aggregator["src/multi_protocol_aggregator.rs"]
        Invariants["src/generated_invariants.rs"]
        ProverSMT["src/prover_smt.rs"]
        BelobogRunner["src/belobog_runner.rs"]
        ParallaxFork["src/parallax_fork.rs"]
        CloudSync["src/cloud_sync.rs"]
    end

    subgraph DynamicFuzzing["Dynamische Verifikation & Fuzzing"]
        F1["1. Belobog (Concolic Engine)"]
        F2["2. Movy (MoveBit Production Fuzzer)"]
        F7["7. PARALLAX / sui-fork (PTB Simulator)"]
    end

    subgraph FormalVerification["Formale Verifikation & SMT"]
        F3["3. Sui Move Prover (Asymptotic / Mysten)"]
        F4["4. Boogie & Z3 / cvc5 (SMT-LIB2 BV256)"]
        F5["5. Certora Sui Prover (CVLM)"]
    end

    subgraph StaticAnalysis["Statische Analyse & Dekompilierung"]
        F6["6. Revela Decompiler (Verichains)"]
        F8["8. Skry & tree-sitter-move (Taint / AST)"]
    end

    subgraph Ingestion["Live Data Ingestion & State Aggregation"]
        F9["9. Sui gRPC & GraphQL RPC (EDSS)"]
        F10["10. Multi-Protocol Invariant Engine (NAVI/Cetus/Suilend)"]
    end

    RustController --> DynamicFuzzing
    RustController --> FormalVerification
    RustController --> StaticAnalysis
    RustController --> Ingestion
```

---

### Framework 1: Belobog Concolic Engine (`arXiv:2512.02918`)
- **Zweck**: Typbewusstes Concolic Fuzzing von MoveVM-Bytecode und komplexen Pfadbedingungen (z.B. Cetus/Nemo Exploit-Reproduktion).
- **Entwickler / Herkunft**: Tsinghua / Move Security Research Group (ISSTA'26).
- **Interne Module & Crates**:
  - `concolic.rs`: Pfad-Tracing und Constraint-Akkumulation entlang der MoveVM-Instruktionen.
  - `solver.rs`: Z3-Anbindung zur Lösung invertierter Branch-Conditions.
  - `type_utils.rs`: Rekonstruktion von Move-Typ-Graphen für gültige Transaktions-Inputs.
  - `pool_crawler.rs`: Dynamischer State Crawler für Shared-, Owned- und Wrapped-Objekte.
- **Tuning-Parameter (`FRAMEWORK_CAPABILITY_REGISTRY`)**:
  - `concolic_max_depth`: `64`
  - `type_graph_max_hops`: `6`
  - `hot_potato_receipt_pairing`: `STRICT_BIJECTION`
  - `smt_branch_timeout_ms`: `15000`
- **Exakte CLI-Syntax**:
  ```bash
  belobog --package <PACKAGE_PATH> \
          --module <MODULE_NAME> \
          --target-function <FUNCTION_NAME> \
          --cross-package \
          --max-depth 64 \
          --timeout 600 \
          --out-dir /tmp/belobog_out \
          --json-report
  ```
- **Input-Artefakt**: Kompilierter Move-Bytecode + Dependency-Typ-Graph.
- **Output-Artefakt (JSON Schema)**:
  ```json
  {
    "paths_explored": 1420,
    "crashes_found": [
      {
        "crash_id": "CRASH-BELOBOG-001",
        "instruction_index": 42,
        "opcode": "Abort(104)",
        "inverting_branch_condition": "(bvugt x #x0000000000000000000000000000000000000000000000000000000000000000)",
        "witness_ptb": "base64_encoded_programmable_tx_bytes"
      }
    ],
    "constraints_solved": 892
  }
  ```
- **Orakel-Loch & Swarm-Mitigation**: Versteht nur Bytecode-/Typ-Gültigkeit, ist aber blind für ökonomische Solvenz-Invarianten. Der Tool Engineer (Vulcan) injiziert Solvenz-Invarianten als Test-Assertions.
- **Ziel in den 5 Wissensspeichern**: `LaufzeitwissenStore` (BigQuery `canonical_tool_call_nodes`) & `VerifikationswissenStore`.

---

### Framework 2: Movy (BitsLabSec / MoveBit Production Fuzzer)
- **Zweck**: Industrieller, production-ready Nachfolger von Belobog; automatisierte Erfassung von Live-Objekten, Dynamic Struct Mutation und direkte Sui-Testnet-Mocking.
- **Entwickler / Herkunft**: MoveBit / BitsLabSec.
- **Interne Module**:
  - `object_tracker`: Dynamische Bindung an Mainnet Shared Objects (`Coin<T>`, `Pool`, `Market`).
  - `mutation_engine`: Struktur-bewusste Mutation komplexer Parameter (PTB Arguments).
  - `oracle_evaluator`: Laufzeit-Überprüfung benutzerdefinierter ökonomischer Invarianten.
- **Exakte CLI-Syntax**:
  ```bash
  movy fuzz --manifest-path ./Move.toml \
            --rpc-url https://fullnode.mainnet.sui.io:443 \
            --track-objects "0x2::coin::Coin<0x2::sui::SUI>" \
            --oracle-invariant "solvency_ratio >= 1.0" \
            --max-runs 100000 \
            --format json
  ```
- **Input-Artefakt**: Live Sui Objekte + Move.toml Manifest + Invarianten-Prädikate.
- **Output-Artefakt**: JSON-Report mit reproduzierbaren Invarianzbruch-Traces und Exploit-PTBs.
- **Ziel in den 5 Wissensspeichern**: `LaufzeitwissenStore` (BigQuery `canonical_test_run_nodes`).

---

### Framework 3: Sui Move Prover (`sui-prover` / Asymptotic)
- **Zweck**: Formale Verifikation von Funktions-Vor- und Nachbedingungen sowie Invarianten in **Move 2024** über ein separates Schwester-Spezifikationspaket (`specs/`) mit `#[ext(spec(prove))]`-annotierten Move-Funktionen und `use prover::prover::{requires, ensures, asserts, old, clone};` (da klassische Aptos-Inline-`spec module`-Blöcke in Move 2024 entfernt wurden).
- **Entwickler / Herkunft**: Asymptotic (`asymptotic-code/sui-prover`) / Mysten Labs.
- **Crates & Architektur im Projekt (`external_frameworks/sui-prover/crates/`)**:
  - `move-model`: Parst Move AST in ein semantisches Programmmodell inkl. `UID`, `TxContext`, `transfer` und `dynamic_field`.
  - `move-stackless-bytecode`: Transformiert Bytecode in stacklosen Kontrollflussgraphen.
  - `move-prover-boogie-backend`: Generiert Boogie IVL-Code aus dem Modell.
  - `sui-prover`: CLI-Frontend & Counterexample-Trace-Parser für Boogie und Z3.
- **Tuning-Parameter (`FRAMEWORK_CAPABILITY_REGISTRY`)**:
  - `boogie_vc_timeout_sec`: `120`
  - `path_isolation_split`: `true`
  - `q64_64_bitvector_theory`: `BV256_NONLINEAR`
- **Exakte Move-2024 Spezifikations-Syntax (`specs/sources/pool_spec.move`)**:
  ```move
  module specs::pool_spec;
  use prover::prover::{requires, ensures, asserts, old};
  use navi_prime::pool::{Self, Pool};

  #[ext(spec(prove, target = navi_prime::pool::flash_loan))]
  public fun flash_loan_spec(pool: &mut Pool, amount: u64) {
      let old_pool = old(pool);
      requires(amount > 0);
      pool::flash_loan(pool, amount);
      ensures(pool.reserve() >= old_pool.reserve());
  }
  ```
- **Exakte CLI-Syntax**:
  ```bash
  sui-prover --path ./packages/navi_prime_defensive_audit/specs \
             --timeout 120
  ```
- **Input-Artefakt**: Schwester-Paket (`specs/Move.toml`) mit `#[ext(spec(prove))]` Move-Funktionen.
- **Output-Artefakt (VC Report)**:
  - Exit Code `0`: Theorem formal bewiesen (`PROVED_UNDER_ASSUMPTIONS`).
  - Exit Code `1`: Gegenbeispiel-Trace (`DISPROVED` Counterexample Model Assignment).
- **Ziel in den 5 Wissensspeichern**: `VerifikationswissenStore` (BigQuery `ray_prover_results` & `canonical_proof_result_nodes`).

---

### Framework 4: Boogie & Z3 / cvc5 (SMT-LIB2 Deduktion)
- **Zweck**: Direkte Lösung von BitVector 256 (`(_ BitVec 256)`) und Q64.64 Fixed-Point Arithmetik-Bedingungen ohne Overhead.
- **Entwickler / Herkunft**: Microsoft Research (Z3 / Boogie) & Stanford University (cvc5).
- **Theorien & Solver-Flags**:
  - Bit-Vector Theorie (`QF_BV`): Modelliert exakte u256/u128 Overflows und Bit-Shifts (`bvshl`, `bvlshr`, `bvmul`, `bvudiv`).
  - Z3 CLI Flags: `z3 -smt2 -T:30 -memory:4096 solver.timeout=30000`
  - cvc5 CLI Flags: `cvc5 --lang=smt2 --tlimit=30000 --bv-sat-solver=cryptominisat`
- **Generiertes SMT-LIB2 Beispiel für Cetus Bitmask-Overflow (`checked_shlw`)**:
  ```smt2
  (set-logic QF_BV)
  (declare-const val (_ BitVec 256))
  (declare-const shift (_ BitVec 8))
  (declare-const limit (_ BitVec 256))
  (declare-const result (_ BitVec 256))

  ; Cetus Bug: Falsche Maske 0xFFFFFFFFFFFFFFFF << 192
  (assert (= limit (bvshl #x000000000000000000000000000000000000000000000000ffffffffffffffff (_ bv192 256))))
  (assert (bvugt val limit))
  (assert (= result (bvshl val ((_ zero_extend 248) shift))))
  (assert (bvult result val)) ; Beweis für Überlauf/Wrapping
  (check-sat)
  (get-model)
  ```
- **Rust-Controller C-FFI (`rust_controller/src/prover_smt.rs`)**:
  Verwendet das `z3` Crate für direkte In-Memory C-Bindings ohne CLI-Prozess-Spawning.
- **Ziel in den 5 Wissensspeichern**: `VerifikationswissenStore` & PUMA Parameter Memory.

---

### Framework 5: Certora Sui Prover (`cvlm`)
- **Zweck**: Rule-basierte formale Verifikation auf Sui Move Bytecode über die in Move geschriebene Bibliothek `cvlm` (Certora Verification Language for Move — verwendet **keine** Solidity-`.cvl`-Dateien!).
- **Entwickler / Herkunft**: Certora Inc. & Sui Foundation.
- **Kernmechanismen**:
  - In Move definierte Verifikationsregeln (`cvlm::manifest::rule`) und symbolische Assertions (`cvlm::asserts::cvlm_assert!`, `cvlm::assume!`).
  - Ghost-Zustände und parametrische Funktionsaufrufe zur Prüfung globaler Token-Reserven.
  - Reale Einsätze: Sui Native Bridge Cross-Chain Token Custody & Suilend Obligation Health.
- **Exakte Move-Regel (`specs/sources/solvency_rules.move`)**:
  ```move
  module specs::solvency_rules;
  use cvlm::manifest::rule;
  use cvlm::asserts::cvlm_assert;
  use navi_prime::pool::{Self, Pool};

  public fun flashloan_solvency_preserved(pool: &mut Pool, amount: u64) {
      rule(b"flashloan_solvency_preserved");
      let reserve_before = pool.get_total_reserve();
      pool::flashloan_and_repay(pool, amount);
      let reserve_after = pool.get_total_reserve();
      cvlm_assert!(reserve_after >= reserve_before);
  }
  ```
- **Exakte CLI-Syntax**:
  ```bash
  certoraSuiProver ./Move.toml --rule flashloan_solvency_preserved
  ```
- **Ziel in den 5 Wissensspeichern**: `VerifikationswissenStore` (BigQuery `certora_cvlm_rules` & Spanner `shadow-spanner-free`).

---

### Framework 6: Revela Decompiler (`revela_sui`)
- **Zweck**: Rekonstruktion von lesbarem Move-Quellcode, Structs und AST-Strukturen aus Bytecode von Mainnet-Paketen.
- **Entwickler / Herkunft**: Verichains & Aptos Labs.
- **Kernmechanismen**:
  - Bytecode CFG Recovery & Stackless Decompilation.
  - Upgrade-Differencing: Vergleicht Bytecode zwischen V1- und V2-Versionen zur Erkennung verdeckter Struct-Modifikationen oder Cap-Leaks.
- **Exakte CLI-Syntax**:
  ```bash
  revela_sui --bytecode-file ./modules/navi_pool.mv \
             --output-dir /tmp/revela_ast \
             --format ast-json \
             --skip-types false
  ```
- **Input-Artefakt**: Kompilierte On-Chain `.mv` Bytecode-Dateien.
- **Output-Artefakt**: Dekompilierter Move-Quellcode + AST JSON.
- **Ziel in den 5 Wissensspeichern**: `CodewissenStore` (BigQuery `revela_decompiled_ast`).

---

### Framework 7: PARALLAX & `sui-fork` (State Simulator)
- **Zweck**: Exakte lokale oder cloud-basierte Ausführung von programmierbaren Transaktionsblöcken (PTBs) gegen echte Mainnet-Checkpoints.
- **Entwickler / Herkunft**: Shadow Defensive AI Swarm / Mysten Labs Tools.
- **Kernmechanismen**:
  - Checkpoint-Forking: Klont den exakten Zustand eines Checkpoints in isolierte In-Memory RocksDB Instanzen.
  - Superposition Dry-Run: Führt tausende PTBs parallel ohne Gas-Kosten oder State-Commitment aus.
- **Exakte CLI-Syntax**:
  ```bash
  sui-fork-runner --checkpoint-replay --checkpoint-seq 48291042 --threads 32 --dry-run-superposition
  ```
- **Rust-Controller Einbindung (`rust_controller/src/parallax_fork.rs`)**:
  Simuliert Multi-Hop PTBs und misst die Netto-Kapital-Extraktion ($E_{\text{anom}}$).
- **Ziel in den 5 Wissensspeichern**: `LaufzeitwissenStore` (Sophia III SQLite `data/memory/trajectories.sqlite`).

---

### Framework 8: Skry / MoveBit Static Analyzer & `tree-sitter-move`
- **Zweck**: Statisches AST-Walking, Interprozedurale Taint-Analyse und Erkennung fehlender Hot-Potato-Verzehre sowie Capabilities-Lecks.
- **Entwickler / Herkunft**: MoveBit / nowarp.io / Tree-Sitter Community.
- **Erkannte Defekt-Muster**:
  - `HOT_POTATO_LEAK`: Struct ohne `drop`/`store` wird vor Transaktionsende nicht verzehrt.
  - `CAPABILITY_LEAK`: AdminCap oder UpgradeCap wird öffentlich geteilt (`transfer::public_share_object`).
  - `VISIBILITY_CONFUSION`: `public(package)` Funktion fälschlicherweise als `entry` exponiert.
- **Rust Controller Einbindung**:
  Natives Rust AST-Parsing via `tree-sitter-move` für Sub-Sekunden Parsing großer Codebasen.
- **Ziel in den 5 Wissensspeichern**: `CodewissenStore` (BigQuery `canonical_module_nodes`).

---

### Framework 9: Sui gRPC & GraphQL RPC (EDSS Live Streamer)
- **Zweck**: Ultra-Low-Latency Ingestion von neuen Checkpoints, Upgrade-Events und Package-Veröffentlichungen.
- **Endpunkte**:
  - Mainnet gRPC: `https://grpc.mainnet.sui.io:443`
  - GraphQL Endpoint: `https://sui-mainnet.mystenlabs.com/graphql`
- **Rust Controller Tonic gRPC Client (`rust_controller/src/cloud_sync.rs`)**:
  Lauscht asynchron auf Checkpoint-Streams und triggert bei Paket-Upgrades automatisch den Re-Audit-Workflow.
- **Ziel in den 5 Wissensspeichern**: `DokuwissenStore` & BigQuery `shadow_asi_arch.live_cyber_lake`.

---

### Framework 10: Multi-Protocol Aggregator (`rust_controller::multi_protocol_aggregator`)
- **Zweck**: Atomare Modellierung von Multi-Hop-Transaktionen über mehrere Sui DeFi-Protokolle hinweg:
  - **NAVI Prime**: Lending / Borrowing / Dynamic Liquidation
  - **Cetus CLMM**: Concentrated Liquidity / Tick Spacing Swap
  - **Suilend**: Isolated Obligation Pools / Pyth Oracles
  - **DeepBook v3**: Central Limit Order Book / Flash-Loan
- **Kernaufgabe**: Synthese und Prüfung der Rank #1 Verbundinvariante:
  $$E1 \times F2 \times F1 \implies (\text{Oracle-Lag}) \times (\text{Dust-Bypass}) \times (\text{Flash-Loan-Amplification})$$
- **Ziel in den 5 Wissensspeichern**: `GraphwissenStore` (BigQuery 12-Node Context Graph).

---

## 3. Vollständige Matrix der 5 Wissensspeicher

| Wissensspeicher | Primäre Dateninhalte | Speicher-Technologie | Primäre Konsumenten |
| :--- | :--- | :--- | :--- |
| **`DokuwissenStore`** | Offizielle Sui Doku, Whitepapers, Audit-Berichte (OtterSec, Zellic), Bug-Bounties | Google Vertex AI Search (`shadow-sui-move-rag-store`) & Azure AI Search (`sui-defensive-index`) | Search Scientist, Chief Scientist |
| **`CodewissenStore`** | Dekompilierte Revela ASTs, Sui Framework Quellcode, `tree-sitter-move` Syntaxbäume | BigQuery (`map1_program_nodes`, `canonical_module_nodes`, `canonical_function_nodes`) | Code Cartographer, Codex CLI |
| **`LaufzeitwissenStore`** | PARALLAX Checkpoint-Replays, Movy Crash Seeds, Belobog Traces, Gas-Profile | Sophia III SQLite (`data/memory/trajectories.sqlite`) & BigQuery `canonical_tool_call_nodes` | Tool Engineer, Evolution Agent |
| **`VerifikationswissenStore`**| Sui Move Prover Beweise, Z3 Unsat-Cores, Certora Berichte, PUMA Symbolic Rules | BigQuery `canonical_proof_result_nodes`, Spanner `shadow-spanner-free` | Math Agent, Skeptic |
| **`GraphwissenStore`** | 4 Karten (Program, State, Economic, Causal) und 12-Knoten Kontext-Graph | BigQuery Property Graph (`shadow_nonlinear_4map_graph`) & Kùzu Local Engine | Chief Scientist, Cartographer |

---

## 4. Leitfaden für Antigravity IDE & Codex CLI Worker

Jeder Agent, der Code oder Invarianten im Projekt anfasst, MUSS die folgende standardisierte Schnittstelle einhalten:
1. **Neue Invarianten** gehören in [rust_controller/src/generated_invariants.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/generated_invariants.rs).
2. **SMT-Formeln** müssen in SMT-LIB2 Syntax formuliert sein und BitVector 256 Theorien (`QF_BV`) nutzen.
3. **Fuzzing-Harnesses** müssen als atomare PTB (Programmable Transaction Block) vorliegen, die Hot-Potatoes innerhalb desselben Blocks vollständig verbrauchen.
4. **Ergebnisse** sind immer als maschinenlesbares JSON-Objekt zu serialisieren und an den `LaufzeitwissenStore` oder `VerifikationswissenStore` zu übergeben.
