# Vollständiger Ehrlicher Worktree- & Framework-Struktur-Audit (`WAVE-DEEP-AUDIT-20261124`)

- **Prüfer:** `@inventory-2` (100 % READ-ONLY, 0 Repo-Änderungen)
- **Worktree & Revision:** `C:/Users/User/Desktop/Shadow1` (Branch `feat/movy-01-06-integration`, `HEAD c8eaacf`)
- **Datum:** 2026-11-24
- **Referenzen gelesen:** `docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`, `docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md`, `.agents/skills/{shadow-indexer,shadow-core-verification,shadow-framework-engineer}/SKILL.md`

## Executive Summary: Zahlen, Ehrliche Einordnung & Lücken im bisherigen Blueprint

| Bereich | Gemessener Ist-Stand (`c8eaacf`) | `[NATIV-KERN]` | `[NATIV-KERN — MINIMAL]` | `[PILOT — INTEGRIEREN]` | `[? ADAPTER / STUB PRÜFEN]` | Korrektur am bisherigen Blueprint (`00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md`) |
|---|---:|---:|---:|---:|---:|---|
| **`external_frameworks/*`** | **9 Ordner** (`movy` 10 Crates + `sui-prover` 5 Crates + `knowdit` + `belobog` + `cvl-move-proto` + 4 Protokoll-Korpora) | 3 (`movy`, `sui-prover`, `knowdit`) | 4 Korpus-Repos | 0 | 2 (`belobog`, `cvl-move-proto`) | Blueprint nannte **nur `movy`**; `sui-prover` (**58k LOC / 1.495 `pub fn`s / 4 Packages / 4 Skills**), `knowdit` & 4 Protokoll-Korpora fehlten komplett! |
| **Lokale Rust-Crates (gesamt)** | **36 Crates** (+ 1 Virtual Workspace `crates_movy_adapted/Cargo.toml` = 37 `Cargo.toml`) | **19** (`1` Binary + `18` aktiv) | **8** | 0 | **9** (`2` in 28er-Bindung + `6` `agents/*` + `adapters/belobog`) | Klarstellung zu `#337`: `crates/` enthält **16** Crates (nicht 18; `16 + 7 + 6 + 6 + 1 = 36`). |
| **Davon `bound_local_crates_count()==28`** | **28 Crates** in `rust_controller/Cargo.toml` & `lib.rs:44-72` | **18** | **8** | 0 | **2** (`adapters/rust-fuzz`, `crates/graph-model`) | **2/28** gebundene Crates haben weiterhin **0 Laufzeit-Aufrufer** aus `main.rs`; **8/28** sind nur Log-/Konstanten-/1-Helper-Bindungen! |
| **`rust_controller/src/*.rs`** | **28 Dateien** (`41.365` Non-Test-LOC) | 28 (inkl. `main.rs`/`lib.rs`/`monitor.rs`) | – | 0 | 0 (aber >18k LOC kognitive Duplikate + `monitor.rs` erlaubt Legacy-Modelle) | Alle 26 Submodule ab `c8eaacf` in `main.rs` referenziert (inkl. `monitor.rs`), aber `vm_execution_bridge.rs` enthält tote Runner (`run_movy_trace_tx`, `run_movy_build_deploy`, `run_sui_compiler_build`, `run_rust_fuzz_cli`). |
| **`src/sui_audit_workflow/*`** | **25 `.py`-Dateien** (`19.225` LOC) | 21 | 1 (`__init__`) | 0 | **3** (`math_models.py`, `protocol_analyzers.py`, `anti_fp_gate.py` -> 0 Live-Daemon-Imports!) | Blueprint zählte `25` pauschal ohne die 3 unverdrahteten Module zu markieren. |
| **`edge_memory/*`** | **12 Dateien** (`11` `.py` + `1` `.metta`, `11.102` LOC) | 9 (Cloud/Daemon) + 2 (Jetson-Edge) | 0 | **1** (`offline_timeseries_parity.py`, untracked) | 0 | `offline_timeseries_parity.py` (untracked, 0 Prod-Imports) war noch nicht als Pilot-Integrationskandidat getrennt. |
| **`research/*`** | **4 Ordner / 30 Dateien** | 0 | 0 | **4 Ordner (30 Dateien, 0 Prod-Imports!)** | 0 | Blueprint nannte **nur `quality_atlas` (5 Module)** und übersah **`atlas_batch_pilot` (3)**, **`telemetry_presence_check` (3)**, **`version_map_pilot` (5)** sowie die 14 Docs/Tests in `quality_atlas`! |
| **`skills/*` (Repo-Root)** | **1 Datei** (`skills/shadow-coordinator/SKILL.md`, untracked) | 0 | 0 | **1** | 0 | Im Blueprint komplett unerwähnt. |
| **`config/*` & `data/knowledge*`** | **8** Configs · **68** Knowledge-Dateien (`37` `knowledge/` + `31` `knowledge_stores/`) | aktiv | – | – | Altlasten in `data/knowledge/` (`belobog_type_graph_v4.json`, `shadow_kuzu_v4_db`, `phase1..3` Reports) | Saubere Trennung zwischen SSOTs (`sui_mainnet_live_registry.json`, 5 Knowledge Stores) und historischen Belobog-/Phase-Dumps nötig. |

---

## 1. Lückenloses Inventar `external_frameworks/*` (alle 9 Unterordner)

| # | Pfad | `.rs` | `.py` | `.move` | `.md` | Manifeste (`Cargo`/`Move`/`pyproject`) | Status-Tag | Befund & reale Aufrufer |
|---:|---|---:|---:|---:|---:|---:|---|---|
| 1 | `external_frameworks/belobog` | 55 | 0 | 23 | 1 | 16 | **[? ADAPTER / STUB PRÜFEN]** | Zero-Belobog-Altlast (55 `.rs`, 23 `.move`, 16 Manifeste) noch physisch unter `external_frameworks/belobog/` im Repo; nur von Legacy-/Diagnose-Skripten oder Ausschluss-Checks erwähnt. |
| 2 | `external_frameworks/cetus-clmm-interface` | 0 | 0 | 39 | 12 | 10 | **[KORPUS / REFERENZ-PROTOKOLL]** | Lokales Sui-Move-Referenzpaket (`39` `.move`, `10` Manifeste) für Cetus-CLMM-Tests/Targets. |
| 3 | `external_frameworks/cvl-move-proto` | 0 | 0 | 30 | 0 | 2 | **[? ADAPTER / STUB PRÜFEN]** | Certora-CVLM Move-Spezifikationsprototyp (30 `.move`, 2 Manifeste); `certoraSuiProver` nicht installiert -> im Controller maskiert (`unavailable=True`). |
| 4 | `external_frameworks/deepbookv3` | 93 | 48 | 277 | 87 | 22 | **[KORPUS / REFERENZ-PROTOKOLL]** | Lokales DeepBook-v3-Referenzrepo (`277` `.move`, `93` `.rs`, `48` `.py`, `22` Manifeste). |
| 5 | `external_frameworks/integer-mate` | 0 | 0 | 16 | 1 | 1 | **[KORPUS / REFERENZ-PROTOKOLL]** | Lokale `integer_mate`-Move-Mathebibliothek (`16` `.move`, `1` Manifest; historischer `checked_shlw`-Kalibrierungsanker). |
| 6 | `external_frameworks/knowdit` | 24 | 1 | 87 | 1 | 3 | **[NATIV-KERN — CLI-VERIFIER]** | Semantischer Move-Scanner (24 `.rs`, 87 `.move`, 3 Manifeste); aufgerufen via `knowdit scan` in `vm_execution_bridge.rs` & Prometheus-Probes. |
| 7 | `external_frameworks/movy` | 122 | 0 | 249 | 10 | 28 | **[NATIV-KERN]** | Aktiver Zero-Belobog-Fuzzer/Static-Analyzer/Graph-Exporter/Replayer (10 Crates, 30.890 LOC, 488 `pub fn`s / 1.115 Fns). **15/43 CLI-Flags & 2 Subcommands (`trace-tx`, `build-deploy`) im Daemon ungenutzt.** |
| 8 | `external_frameworks/sui-lending-protocol` | 0 | 0 | 172 | 20 | 21 | **[KORPUS / REFERENZ-PROTOKOLL]** | Lokales Lending-Referenzpaket (`172` `.move`, `21` Manifeste; NAVI/Lending-Strukturen). |
| 9 | `external_frameworks/sui-prover` | 105 | 0 | 569 | 15 | 10 | **[NATIV-KERN — STARK UNTERGENUTZT]** | Asymptotic Sui Move Prover + Boogie Backend (5 Crates, 58.090 LOC, 1.495 `pub fn`s / 2.359 Fns, 4 Move-Packages, 4 Skills). **24/31 CLI-Flags & alle 4 Spec-Packages/Skills ungenutzt!** |

## 2. Tiefeninventar `external_frameworks/movy`: 10 Crates · 30.890 Non-Test-LOC · 488 `pub fn`s (1115 Funktionen gesamt)

### 2.1 Alle 10 Movy-Crates & Funktionsgruppen

| # | Crate | Pfad | `.rs` | Non-Test-LOC | `pub fn`s | Alle `fn`s | `pub` Typen | Domäne / Rolle & Nutzungsstatus durch Controller |
|---:|---|---|---:|---:|---:|---:|---:|---|
| 1 | `movy` | `crates/movy` | 17 | 4387 | **48** | 85 | 35 | **CLI-Entrypoint** (`SuiSubcommand` 7 + `AnalysisSubcommand` 3). `fuzz`, `fuzz-one`, `test`, `replay-seed`, `static-analysis`, `analysis/*` genutzt; **`trace-tx` & `build-deploy` haben 0 Caller in `main.rs`!** |
| 2 | `movy-analysis` | `crates/movy-analysis` | 5 | 1096 | **18** | 45 | 8 | **Call-Graph-, Type-Graph- & Package-Structure-Exporter** (`call_graph.rs`, `export_call_graph.rs`, `type_graph.rs`, `export_package_structure.rs`). Über `movy analysis {call-graph,type-graph,export-repo-info}` aufgerufen (`main.rs` je 2×). |
| 3 | `movy-aptos` | `crates/movy-aptos` | 1 | 5 | **1** | 1 | 0 | **`[? STUB / UNGENUTZT]`** — 5-Zeilen-Upstream-Stub (`1 pub fn`), für Project SHADOW (Sui-only) irrelevant. |
| 4 | `movy-fork-tests` | `crates/movy-fork-tests` | 1 | 216 | **10** | 11 | 1 | **Interne Fork-Test-Suite** (`10 pub fns`, `216` LOC). Reine Crate-Test-/Hilfsbibliothek, nicht im Live-Binary-Pfad. |
| 5 | `movy-fuzz` | `crates/movy-fuzz` | 37 | 11240 | **113** | 374 | 48 | **Fuzzing-Kern** (7 Sui-Oracles, 12 Mutatoren inkl. Sequence/Hooks/Law 1–4, Z3-Argument-Solver, Executor mit `movy_control_*.json`). Über `movy sui fuzz`/`fuzz-one` aktiv; **15/43 CLI-Flags (v. a. alle 8 `--include-*`/`--exclude-*`-Filter!) ungenutzt.** |
| 6 | `movy-replay` | `crates/movy-replay` | 14 | 4942 | **83** | 218 | 38 | **MoveVM-Executor, Snapshot-DB & 9 Tracer** (`concolic.rs`, `tree.rs`, `lcov.rs`, `oracle.rs`, `state.rs`, `op.rs`, `fuzz.rs`, `extra.rs`). Indirekt via `fuzz`/`fuzz-one`/`replay-seed` aktiv; **`replay.rs` & `trace.rs` nutzen noch `GraphQlDatabase` statt `--rpc :9005`.** |
| 7 | `movy-static-analysis` | `crates/movy-static-analysis` | 12 | 1237 | **17** | 32 | 4 | **Statischer Bytecode-Analyzer mit 8 Detektoren** (`bool_judgement`, `infinite_loop`, `precision_loss`, `type_conversion`, `unchecked_return`, `unused_const`, `unused_private_fun`, `unused_struct`). Über `movy sui static-analysis` aufgerufen. |
| 8 | `movy-sui` | `crates/movy-sui` | 17 | 4658 | **111** | 199 | 82 | **Sui-RPC/gRPC/GraphQL-Hydration, Package-Loader, PTB-Schema & Checkpoint-Env** (`111 pub fns`, `82` Typen). Kern für `:9005`-Objekt-Hydration (`prepare.rs` + `grpc_hydration_receipt.json`). |
| 9 | `movy-sui-stds` | `crates/movy-sui-stds` | 1 | 28 | **4** | 4 | 0 | **Sui-Standardbibliotheks-Helfer** (`4 pub fns`, `28` LOC). Intern von `movy-replay`/`movy-sui` genutzt. |
| 10 | `movy-types` | `crates/movy-types` | 10 | 3081 | **83** | 146 | 37 | **Move-Typ-/ABI-/Input-Modell** (`83 pub fns`, `37` Typen). Fundament aller anderen Movy-Crates. |

### 2.2 Brachliegende vs. genutzte native Movy-v0.0.4-Fähigkeiten (Subcommands, 43 Flags, Oracles, Detektoren, Tracer)

| Kategorie | Vorhanden in `external_frameworks/movy` | Real aufgerufen aus `rust_controller` / Live-Skripten? | Konkrete ungenutzte Fähigkeiten (hoher Hebel für Bug-Suche!) |
|---|---|---|---|
| **CLI Subcommands (10)** | `sui {fuzz, fuzz-one, test, replay-seed, trace-tx, build-deploy, static-analysis}` + `analysis {type-graph, call-graph, export-repo-info}` | **8/10** in `main.rs` aufgerufen (`run_movy_fuzzer_with_context`, `run_movy_fuzz_one_trace`, `run_movy_sui_test`, `replay-seed`, `run_movy_static_analysis`, `run_movy_analysis_*`) | **`movy sui trace-tx` (`run_movy_trace_tx` -> `main.rs: 0`)** und **`movy sui build-deploy` (`run_movy_build_deploy` -> `main.rs: 0`)** werden nie aufgerufen! (Beide haben tote Wrapper in `vm_execution_bridge.rs`!) |
| **CLI Flags (43 eindeutig)** | `28` im Live-Code referenziert, **`15` komplett ungenutzt** | **28/43** genutzt (`--checkpoint`, `--rpc`, `--objects`, `--trace`, `--lcov`, `--privilege-functions`, `--typed-bug-abort`, `--machine-output-full-trace`, `--extra-sources`, `--pyth-vaa-prefix`, `--flash-wrapper` u. a.) | **Alle 8 gezielten Scope-Filter ungenutzt:** `--include-functions`, `--include-modules`, `--include-packages`, `--include-types`, `--exclude-functions`, `--exclude-modules`, `--exclude-packages`, `--exclude-types`! Dazu ungenutzt: `--onchain-fallback`, `--unpublished-dependencies`, `--attacker`, `--deployer`, `--env`, `--test-mode`, `--trace-movy-init`! |
| **Fuzz-Oracles (7 Sui)** | `bool_judgement`, `infinite_loop`, `overflow`, `precision_loss`, `proceeds`, `type_conversion`, `typed_bug` (`crates/movy-fuzz/src/oracles/sui/*`) | Alle 7 laufen in `movy-fuzz` mit; Controller prüft aber nur `TypedBugOracle` / `InfiniteLoopOracle` explizit aus Logs | Die anderen 5 nativen Oracles (`proceeds`, `overflow`, `precision_loss`, `type_conversion`, `bool_judgement`) werden im Controller-Parser/Scoring kaum differenziert ausgewertet. |
| **Static-Analysis-Detektoren (8)** | `bool_judgement`, `infinite_loop`, `precision_loss`, `type_conversion`, `unchecked_return`, `unused_const`, `unused_private_fun`, `unused_struct` | Via `movy sui static-analysis` aufgerufen | Ergebnisse werden nur gezählt (`count_static_analysis_findings`), nicht gezielt über `--include-functions` in `movy sui fuzz` eingespeist. |
| **Mutatoren (12 Dateien)** | `arg.rs` (inkl. Z3-Solver), `basic.rs`, `havoc.rs`, `object_data.rs`, `sequence/{append,hooks,post,remap}.rs` (inkl. Guard-Inversion Laws 1–4) | Aktiv in `movy-fuzz` | `object_data.rs`-Mutationen & Guard-Inversion greifen nur schwach, wenn kein gezieltes `--include-functions`/`--include-modules`-Scoping den Suchraum auf kritische DeFi-Pfade einschränkt. |
| **Tracer (`movy-replay/src/tracer/*`, 9 Module)** | `concolic.rs`, `tree.rs`, `lcov.rs`, `oracle.rs`, `state.rs`, `op.rs`, `fuzz.rs`, `extra.rs` | `tree.rs` & `lcov.rs` via `--trace`/`--lcov` | `concolic.rs` & `state.rs` (Zustands-Deltas pro Instruktion) werden nicht strukturiert in Kùzu/SMT2-Queue zurückgespeist; `replay.rs`/`trace.rs` fehlen `--rpc :9005`-Unterstützung. |

## 3. Tiefeninventar `external_frameworks/sui-prover`: 5 Crates · 58.090 Non-Test-LOC · 1495 `pub fn`s (2359 Funktionen gesamt) · 4 Move-Packages · 4 Skills

### 3.1 Crates, Move-Packages & Skills in `external_frameworks/sui-prover`

| # | Komponente | Typ | `.rs` | Non-Test-LOC | `pub fn`s | Alle `fn`s | `pub` Typen | Rolle & aktueller Nutzungsstatus |
|---:|---|---|---:|---:|---:|---:|---:|---|
| 1 | `lambda-boogie-handler` (`crates/lambda-boogie-handler`) | Rust-Crate | 0 | 0 | **0** | 0 | 0 | AWS-Lambda-Boogie-Runner-Hülle (0 `.rs` unter `src/`; Cloud-Handler-Stub, lokal irrelevant). |
| 2 | `move-model` (`crates/move-model`) | Rust-Crate | 12 | 11263 | **766** | 834 | 68 | Vollständiges Move-AST-/Typ-/Spezifikations-Modell (`766 pub fn`s, `68` Typen). Beinhaltet `crates/move-model/src/model.rs` (bekannter Panic-Anker bei unvollständigen Abhängigkeiten). |
| 3 | `move-prover-boogie-backend` (`crates/move-prover-boogie-backend`) | Rust-Crate | 11 | 15622 | **121** | 339 | 28 | Boogie-`.bpl`-Codegenerator & Counterexample-Diagnose (`121 pub fn`s: BitVector/Array-Theory, Path-Splitting, Counterexample-Tracing). **`--explain`, `--split-paths`, `--use_array_theory`, `--generate-only` nie genutzt!** |
| 4 | `move-stackless-bytecode` (`crates/move-stackless-bytecode`) | Rust-Crate | 68 | 30033 | **594** | 1157 | 162 | Herzstück der Move-Bytecode-Transformation (68 `.rs`, 594 `pub fn`s: Live-Var, Borrow-Analysis, Spec-Instrumentation, Loop-Analysis, Data-Invariant-Instrumentation). Indirekt im Prover-Run genutzt; **`--dump-bytecode` nie genutzt!** |
| 5 | `sui-prover` (`crates/sui-prover`) | Rust-Crate | 9 | 1172 | **14** | 29 | 7 | CLI-Binary-Frontend (`31` CLI-Flags, Boogie/Z3-Steuerung). Vom Controller nur minimal mit `--path` (ggf. `--timeout`, `--skip-fetch-latest-git-deps`) aufgerufen. |
| 6 | `packages/prover` | Move-Package | – | – | – | – | – | **Ungenutzte Prover-Spec-Bibliothek** (`prover::asserts`, `ghost`, `quantifiers`, `sui-specs`, `move-stdlib`-Specs) — für nicht-vakuose `#[ext(spec(prove))]`-Specs zwingend einbinden! |
| 7 | `packages/sui-prover` | Move-Package | – | – | – | – | – | **Ungenutzte Prover-Spec-Bibliothek** (`prover::asserts`, `ghost`, `quantifiers`, `sui-specs`, `move-stdlib`-Specs) — für nicht-vakuose `#[ext(spec(prove))]`-Specs zwingend einbinden! |
| 8 | `packages/sui-specs` | Move-Package | – | – | – | – | – | **Ungenutzte Prover-Spec-Bibliothek** (`prover::asserts`, `ghost`, `quantifiers`, `sui-specs`, `move-stdlib`-Specs) — für nicht-vakuose `#[ext(spec(prove))]`-Specs zwingend einbinden! |
| 9 | `prover-core-libs/specs/move-stdlib` | Move-Package | – | – | – | – | – | **Ungenutzte Prover-Spec-Bibliothek** (`prover::asserts`, `ghost`, `quantifiers`, `sui-specs`, `move-stdlib`-Specs) — für nicht-vakuose `#[ext(spec(prove))]`-Specs zwingend einbinden! |
| 10 | `.claude/skills/sui-prover/SKILL.md` | Prover-Skill/Spec-Doku | – | – | – | – | – | **Offizielle Asymptotic-Prover-Referenz** (wie echte Move-2024-Specs, Ghost-State & Quantoren geschrieben werden) — bisher **0×** in unsere Spec-Synthese eingebunden! |
| 11 | `.claude/skills/sui-prover/spec-reference.md` | Prover-Skill/Spec-Doku | – | – | – | – | – | **Offizielle Asymptotic-Prover-Referenz** (wie echte Move-2024-Specs, Ghost-State & Quantoren geschrieben werden) — bisher **0×** in unsere Spec-Synthese eingebunden! |
| 12 | `skills/sui-prover/SKILL.md` | Prover-Skill/Spec-Doku | – | – | – | – | – | **Offizielle Asymptotic-Prover-Referenz** (wie echte Move-2024-Specs, Ghost-State & Quantoren geschrieben werden) — bisher **0×** in unsere Spec-Synthese eingebunden! |
| 13 | `skills/sui-prover/spec-reference.md` | Prover-Skill/Spec-Doku | – | – | – | – | – | **Offizielle Asymptotic-Prover-Referenz** (wie echte Move-2024-Specs, Ghost-State & Quantoren geschrieben werden) — bisher **0×** in unsere Spec-Synthese eingebunden! |

### 3.2 Brachliegende `sui-prover`-CLI-Flags (`24` von `31` ungenutzt!)

- **Genutzt (7/31):** `--force`, `--install-dir`, `--modules`, `--path`, `--skip-fetch-latest-git-deps`, `--timeout`, `--trace`
- **UNGENUTZT (24/31):** `--boogie-config`, `--boogie-file-mode`, `--ci`, `--cloud`, `--cloud-config`, `--cloud-config-path`, `--default-move-edition`, `--dependencies-are-root`, `--dump-bytecode`, `--enable-conditional-merge-insertion`, `--explain`, `--fetch-deps-only`, `--force-timeout`, `--functions`, `--generate-only`, `--keep-temp`, `--no-bv-int-encoding`, `--no-counterexample-trace`, `--skip-fun-no-abort`, `--skip-spec-no-abort`, `--split-paths`, `--stats`, `--use_array_theory`, `--verbose`
- **Kritischste brachliegende Flags für `E2`-Beweise:**
  1. **`--functions <fn>`** (0 Aufrufer): Beweist gezielt die 1 verdächtige DeFi-Funktion aus Kùzu/Leontief/Movy statt das gesamte Paket in Timeout zu jagen!
  2. **`--explain`** (0 Aufrufer): Erzeugt strukturierte Gegenbeispiel-Erklärungen für den 2.-Zeugen-Nachweis und SMT-Seed-Extraktion!
  3. **`--split-paths`** (0 Aufrufer): Aktiviert Boogie-Path-Splitting gegen Z3-Timeouts bei verzweigten AMM-/Lending-Funktionen!
  4. **`--use_array_theory` & `--no-bv-int-encoding`** (0 Aufrufer): Korrekte Semantik für `vector`/Map-Operationen und 256-Bit-Bitvektor-Arithmetik!
  5. **`--dump-bytecode`, `--generate-only`, `--keep-temp`** (0 Aufrufer): Exportiert Stackless-Bytecode & `.bpl`-Dateien direkt für den Z3/cvc5 Dual-Solver Racer und Kùzu-CPG!
  6. **`--skip-fun-no-abort` & `--skip-spec-no-abort`** (0 Aufrufer): Verhindert massenhafte triviale Abort-Fehlalarme bei gezielten Invarianten-Beweisen!

---

## 4. Vollständiges Inventar aller 36 lokalen Rust-Crates (+ 1 Virtual Workspace = 37 `Cargo.toml`)

> **Schutzgesetz-Status (`F-27` / `F-28`):** `bound_local_crates_count() == 28` und `pub mod monitor;` sind intakt (**keine** Entfernung/Aushängung!). Die Zählung zeigt jedoch ehrlich: In `crates/` existieren exakt **16 Crates** (nicht 18), in `crates_movy_adapted/` **7 Crates** (+ 1 Virtual Workspace), in `adapters/` **6 Crates** (5 gebunden + `belobog`), in `agents/` **6 Crates** (ungebunden) und `rust_controller/` **1 Binary-Crate** = **36 Crates** gesamt.

| # | Gruppe | Pfad | Non-Test-LOC | In `rc/Cargo.toml` (28)? | `pub use _;` Stub? | Status-Tag | Echter Laufzeit-Nachweis (`Datei:Zeile`) |
|---:|---|---|---:|:---:|:---:|---|---|
| 1 | `crates` | `crates/campaign-controller` | 930 | Ja | Ja | **[NATIV-KERN — MINIMAL/LOG-ONLY]** | `main.rs:944` (1× Startup-Markov-Baseline-Log) + `multi_protocol_aggregator.rs:2233` (`ContinuousFalsificationStateMachine` in `Synthesize`/`Audit`); eigenes Demo-Binary `run_verified_pipeline` ungenutzt. |
| 2 | `crates` | `crates/capability-registry` | 26 | Ja | Ja | **[NATIV-KERN — MINIMAL/LOG-ONLY]** | `main.rs:1419` -> `framework_adapters.rs:102` (`capability_profile()`) wird nur per `println!` geloggt; steuert keinen Timeout/Arm-Filter; `verification_framework()` hat 0 Caller. |
| 3 | `crates` | `crates/context-builder` | 40 | Ja | Ja | **[NATIV-KERN]** | `main.rs:1246` -> `search_planner.rs:411` (`to_canonical_context_packet`) erzeugt `MinimalAiContextPacket` für `OpenClawSolBridge`-Eskalation (`main.rs:194`). |
| 4 | `crates` | `crates/domain` | 389 | Ja | Ja | **[NATIV-KERN]** | `main.rs:974` -> `invariant_synthesizer.rs:15` lädt Domänen-Katalogtypen (`DomainPatternEntry`, 30 Defektklassen / 75+ Muster) im Daemon-Start. |
| 5 | `crates` | `crates/evidence-store` | 45 | Ja | Ja | **[NATIV-KERN — MINIMAL/LOG-ONLY]** | `main.rs:2929-2930,6826` -> `result_schema.rs:434-482` serialisiert `ExecutionStatus`/`PropertyStatus`/`ZeroCopyCheckpointDescriptor` in Witness-JSON; kein Downstream-Leser konsumiert die Felder. |
| 6 | `crates` | `crates/graph-model` | 29 | Ja | Ja | **[? ADAPTER / STUB PRÜFEN]** | **0 Laufzeit-Aufrufer aus `main.rs`!** `dual_graph.rs:22-75,623-627` (`impl From<AssertionStatus>`, `to_graph_plane`, `to_provenance_metadata`) wird ausschließlich in `#[cfg(test)]`-Unit-Tests aufgerufen; im Binary nur via `pub use shadow_graph_model as _;` (`lib.rs:62`) gelinkt. |
| 7 | `crates` | `crates/graph-projection` | 21 | Ja | Ja | **[NATIV-KERN]** | `main.rs:1027` -> `search_planner.rs:152` -> `dual_graph.rs:636` (`project_to_bit_vector`) priorisiert `combined_priority_candidates` im Daemon-Loop. |
| 8 | `crates` | `crates/graph-store` | 27 | Ja | Ja | **[NATIV-KERN — MINIMAL/LOG-ONLY]** | `storage_router.rs:341,363` (`from_env`) nutzt im Live-Pfad nur 2 Default-String-Konstanten (`MASTER_VM_NEO4J_BOLT`, `ACTIVE_BIGQUERY_DATASET`); `to_graph_store_mode()`, `resolve_store_kind()`, `canonical_shm_kuzu_path()` haben 0 Caller aus `main.rs`. |
| 9 | `crates` | `crates/model-router` | 361 | Ja | Ja | **[NATIV-KERN]** | `main.rs:194-203` (Stagnations-Eskalation `MinimalAiContextPacket -> OpenClawSolBridge`) + `main.rs:4231` (`Commands::ConsultSol`). |
| 10 | `crates` | `crates/observability` | 16 | Ja | Ja | **[NATIV-KERN — MINIMAL/LOG-ONLY]** | `main.rs:959-961` + `monitor.rs:90,103-106`: nutzt nur statische Zuverlässigkeitskonstanten (`0.9969`) und ein JSON-`TelemetrySpan`-Struct ohne echtes OpenTelemetry-Backend. |
| 11 | `crates` | `crates/property-backends` | 1066 | Ja | Ja | **[NATIV-KERN]** | `main.rs:1517` -> `generated_invariants.rs` -> `property_spec.rs:288-289` (`TypedPredicateAst`, `PropertySpecCompiler::compile_with_predicate`) + `search_planner.rs:189`. |
| 12 | `crates` | `crates/property-model` | 32 | Ja | Ja | **[NATIV-KERN]** | `property_spec.rs:247-271` + direkte Dependency von `crates/property-backends` im aktiven Kompilierpfad. |
| 13 | `crates` | `crates/replay` | 224 | Ja | Ja | **[NATIV-KERN — MINIMAL/LOG-ONLY]** | `main.rs:3404-3412` ruft nur `compute_net_accumulation()` + `TemporalZoomWindow` (1 Rechen-Helper aus 224 LOC); Rest dupliziert `parallax_fork.rs`. |
| 14 | `crates` | `crates/scheduler` | 68 | Ja | Ja | **[NATIV-KERN]** | `main.rs:951,4328-4333` (`discounted_arm_states`) + `scheduler.rs` (`StrategyFamilyBandit` mit `DiscountedUcbArmState`, `gamma=0.95`, 15 % Reserve). |
| 15 | `crates` | `crates/search-planner` | 82 | Ja | Ja | **[NATIV-KERN]** | `main.rs:1049,1068` -> `mission_filter.rs:452,702` (`CallGraphReachability`, `FOCUSED_MISSION_SPACE`) + `search_planner.rs:116-319`. |
| 16 | `crates` | `crates/validators` | 1229 | Ja | Ja | **[NATIV-KERN]** | `main.rs:2361-2375` (`Z3BitVectorWitness`, `Z3SeedFeedbackTransmuter`) im Daemon aktiv; Hinweis: `anti_fp_gate` (Großteil der 1.229 LOC) ungenutzt und in `result_schema.rs`/`validation_gate.rs` dupliziert. |
| 17 | `crates_movy_adapted` | `crates_movy_adapted` | 0 | Nein | Nein | **[NATIV-KERN (Workspace)]** | Virtuelles Cargo-Workspace-Manifest (0 LOC) für die 7 `movy_adapter_*`-Crates. |
| 18 | `crates_movy_adapted` | `crates_movy_adapted/movy_adapter_dof` | 133 | Ja | Ja | **[NATIV-KERN]** | `main.rs:6834,6921` (`DofCheckpointHarvester`, `MovyObjectsMappingBuilder`) für Gate-A-Shared-Objects aktiv. |
| 19 | `crates_movy_adapted` | `crates_movy_adapted/movy_adapter_flash` | 186 | Ja | Ja | **[NATIV-KERN]** | `main.rs:1874-1883` (`FlashBracketHook`, `FlashWrapper`, `FlashVenue`) für Cetus/Nemo/DeepBook/Scallop/NAVI aktiv. |
| 20 | `crates_movy_adapted` | `crates_movy_adapted/movy_adapter_graph` | 157 | Ja | Ja | **[NATIV-KERN]** | `main.rs` -> `storage_router.rs:771-779` (`MovyGraphParser::parse_type_graph/call_graph/repo_info`, nur wenn `movy_internal_graph.json` vorliegt); `dual_graph.rs:747` (`ingest_movy_adapter_graph`) hat 0 Caller aus `main.rs`. |
| 21 | `crates_movy_adapted` | `crates_movy_adapted/movy_adapter_oracles` | 93 | Ja | Ja | **[NATIV-KERN]** | `main.rs:2555-2560` (`InfiniteLoopOracle`, `is_true_back_edge`) auf Movy-TreeTracer-Ausgaben aktiv. |
| 22 | `crates_movy_adapted` | `crates_movy_adapted/movy_adapter_orchestrator` | 211 | Ja | Ja | **[NATIV-KERN — MINIMAL/LOG-ONLY]** | `main.rs:796-798` ruft nur beim Start `canonical_master_vm_slices()` & `validate_shm_rocks_cache_budget()` für 1 Startup-Log auf. |
| 23 | `crates_movy_adapted` | `crates_movy_adapted/movy_adapter_sequence` | 161 | Ja | Ja | **[NATIV-KERN]** | `main.rs:2782-2797` + `property_spec.rs:19` (`build_pyth_pull_oracle_ptb_prefix`, `validate_multi_hop_suffix_chain`). |
| 24 | `crates_movy_adapted` | `crates_movy_adapted/movy_adapter_smt` | 169 | Ja | Ja | **[NATIV-KERN]** | `main.rs` -> `prover_smt.rs:11,476-490` (`parse_qf_bv256_model`, `u256_words_to_bcs_bytes/hex`) im Z3/cvc5->BCS-Pfad aktiv. |
| 25 | `adapters` | `adapters/belobog` | 16 | Nein | Nein | **[? ADAPTER / STUB PRÜFEN]** | **0 Aufrufer**, nicht in Root-`Cargo.toml` oder `rust_controller/Cargo.toml` — historische Zero-Belobog-Altlast (16 LOC). |
| 26 | `adapters` | `adapters/decompiler` | 701 | Ja | Ja | **[NATIV-KERN]** | `main.rs` -> `vm_execution_bridge.rs:13` (`RevelaDecompilerAdapter`, `revela -b <file.mv>`) aktiv. |
| 27 | `adapters` | `adapters/rust-fuzz` | 293 | Ja | Ja | **[? ADAPTER / STUB PRÜFEN]** | **0 Laufzeit-Aufrufer aus `main.rs`!** `vm_execution_bridge.rs:3713` (`run_rust_fuzz_cli`) & `framework_adapters.rs:596,605` (`build_rust_fuzz_adapter_cmd`, `check_rust_fuzz_toolchain`) sind tote Wrapper; nur per `pub use shadow_adapter_rust_fuzz as _;` (`lib.rs:53`) gelinkt. |
| 28 | `adapters` | `adapters/sui-compiler` | 373 | Ja | Ja | **[NATIV-KERN — MINIMAL/LOG-ONLY]** | `main.rs` -> `vm_execution_bridge.rs` (`exec_sui_prover_dir`) ruft nur `SuiCompilerAdapter::check_binary_available()` auf; `run_sui_compiler_build` & `compute_package_bytecode_digest` haben **0 Caller** aus `main.rs`. |
| 29 | `adapters` | `adapters/sui-prover` | 415 | Ja | Ja | **[NATIV-KERN]** | `main.rs` -> `vm_execution_bridge.rs:16` (`run_sui_prover_cli_with_companion` -> `SuiProverAdapter`) aktiv. |
| 30 | `adapters` | `adapters/sui-simulation` | 344 | Ja | Ja | **[NATIV-KERN]** | `main.rs` -> `parallax_fork.rs` (`replay_checkpoints_with_candidate_ptb`) -> `vm_execution_bridge.rs:17` (`SuiSimulationClient`) aktiv. |
| 31 | `agents` | `agents/domain-curator` | 131 | Nein | Nein | **[? ADAPTER / STUB PRÜFEN]** | **0 Aufrufer** in `rust_controller` oder `movy` (nur im Root-Workspace `Cargo.toml`, nicht in den 28 Controller-Crates). |
| 32 | `agents` | `agents/framework-specialist` | 98 | Nein | Nein | **[? ADAPTER / STUB PRÜFEN]** | **0 Aufrufer** in `rust_controller` oder `movy` (nur im Root-Workspace `Cargo.toml`). |
| 33 | `agents` | `agents/maintenance` | 81 | Nein | Nein | **[? ADAPTER / STUB PRÜFEN]** | **0 Aufrufer** in `rust_controller` oder `movy` (nur im Root-Workspace `Cargo.toml`). |
| 34 | `agents` | `agents/planner` | 124 | Nein | Nein | **[? ADAPTER / STUB PRÜFEN]** | **0 Aufrufer** in `rust_controller` oder `movy` (nur im Root-Workspace `Cargo.toml`). |
| 35 | `agents` | `agents/skeptic` | 118 | Nein | Nein | **[? ADAPTER / STUB PRÜFEN]** | **0 Aufrufer** in `rust_controller` oder `movy` (nur im Root-Workspace `Cargo.toml`). |
| 36 | `agents` | `agents/specification-author` | 72 | Nein | Nein | **[? ADAPTER / STUB PRÜFEN]** | **0 Aufrufer** in `rust_controller` oder `movy` (nur im Root-Workspace `Cargo.toml`). |
| 37 | `rust_controller` | `rust_controller` | 41365 | Nein | Nein | **[NATIV-KERN (Binary)]** | Laufendes Haupt-Binary `shadow-rust-controller` (28 Module, 41.365 Non-Test-LOC, systemd-Daemon). |

## 5. Alle 28 Module in `rust_controller/src/*.rs` (41.365 Non-Test-LOC)

| # | Datei | Non-Test-LOC (Code) | `main.rs`-Referenzen | Status-Tag | Hinweis |
|---:|---|---:|---:|---|---|
| 1 | `rust_controller/src/accumulation_engine.rs` | 597 (517) | 6 | **[NATIV-KERN]** | Aktiv in `main.rs` referenziert (erste Zeilen: `[1013, 1014, 4578, 4579]`). |
| 2 | `rust_controller/src/bandit_policy.rs` | 716 (583) | 13 | **[NATIV-KERN]** | Aktiv in `main.rs` referenziert (erste Zeilen: `[61, 1752, 1760, 3811]`). |
| 3 | `rust_controller/src/cloud_sync.rs` | 631 (563) | 9 | **[NATIV-KERN]** | Aktiv in `main.rs` referenziert (erste Zeilen: `[14, 788, 789, 3591]`). |
| 4 | `rust_controller/src/cluster_coordinator.rs` | 351 (297) | 3 | **[NATIV-KERN]** | Aktiv in `main.rs` referenziert (erste Zeilen: `[4884, 4902, 4949]`). |
| 5 | `rust_controller/src/cross_protocol_correlator.rs` | 271 (221) | 2 | **[NATIV-KERN]** | Aktiv in `main.rs` referenziert (erste Zeilen: `[972, 3128]`). |
| 6 | `rust_controller/src/dual_graph.rs` | 890 (800) | 19 | **[NATIV-KERN — TEIL-UNGENUTZT]** | 890 LOC; `shadow_graph_model`-Konverter (`L22-75,623`) & `ingest_movy_adapter_graph` (`L747`) haben 0 Caller in `main.rs`. |
| 7 | `rust_controller/src/framework_adapters.rs` | 1492 (1280) | 7 | **[NATIV-KERN — TOTE WRAPPER]** | 1.492 LOC Adapter/Parser; `build_rust_fuzz_adapter_cmd`, `check_rust_fuzz_toolchain`, `verification_framework` haben 0 Caller in `main.rs`. |
| 8 | `rust_controller/src/generated_invariants.rs` | 1066 (864) | 3 | **[NATIV-KERN]** | Aktiv in `main.rs` referenziert (erste Zeilen: `[248, 1517, 4521]`). |
| 9 | `rust_controller/src/invariant_synthesizer.rs` | 3103 (2834) | 9 | **[NATIV-KERN]** | 3.103 LOC Domänenwissen-Index + Markov-Invarianten-Synthesizer. |
| 10 | `rust_controller/src/kuzu_cache.rs` | 551 (470) | 6 | **[NATIV-KERN]** | Aktiv in `main.rs` referenziert (erste Zeilen: `[970, 1382, 1390, 1454]`). |
| 11 | `rust_controller/src/lib.rs` | 80 (63) | 0 | **[NATIV-KERN (Lib-Root)]** | Re-exportiert 26 Module + `_bound_crates` (28 `pub use ... as _;` Bindungen für `F-27`). |
| 12 | `rust_controller/src/main.rs` | 6956 (6564) | 0 | **[NATIV-KERN (Entrypoint)]** | 6.956 Non-Test-LOC Monolith (11 CLI-Subcommands inkl. `daemon`). |
| 13 | `rust_controller/src/mission_filter.rs` | 753 (663) | 6 | **[NATIV-KERN]** | Aktiv in `main.rs` referenziert (erste Zeilen: `[1144, 1148, 1318, 5560]`). |
| 14 | `rust_controller/src/monitor.rs` | 215 (185) | 4 | **[NATIV-KERN — PRÜFEN]** | Über `main.rs:945,4886` eingebunden, aber `allowed_models` (`monitor.rs:141,145-146`) erlaubt noch Legacy `gpt-6.1-sol`/`gemini-2.5-*` und `fetch_vm1_telemetry()` hat 0 Caller in `main.rs`. |
| 15 | `rust_controller/src/multi_protocol_aggregator.rs` | 2344 (2157) | 1 | **[NATIV-KERN]** | Aktiv in `main.rs` referenziert (erste Zeilen: `[15]`). |
| 16 | `rust_controller/src/offline_poc_bundle.rs` | 395 (343) | 1 | **[NATIV-KERN]** | Aktiv in `main.rs` referenziert (erste Zeilen: `[4159]`). |
| 17 | `rust_controller/src/parallax_fork.rs` | 2111 (1855) | 5 | **[NATIV-KERN]** | Aktiv in `main.rs` referenziert (erste Zeilen: `[16, 2128, 2864, 2870]`). |
| 18 | `rust_controller/src/property_spec.rs` | 1145 (1045) | 2 | **[NATIV-KERN]** | Aktiv in `main.rs` referenziert (erste Zeilen: `[2783, 2784]`). |
| 19 | `rust_controller/src/prover_smt.rs` | 750 (652) | 5 | **[NATIV-KERN]** | Aktiv in `main.rs` referenziert (erste Zeilen: `[17, 2129, 2265, 2344]`). |
| 20 | `rust_controller/src/result_schema.rs` | 697 (575) | 16 | **[NATIV-KERN]** | Aktiv in `main.rs` referenziert (erste Zeilen: `[18, 136, 683, 698]`). |
| 21 | `rust_controller/src/scheduler.rs` | 1948 (1704) | 11 | **[NATIV-KERN]** | Aktiv in `main.rs` referenziert (erste Zeilen: `[22, 765, 766, 881]`). |
| 22 | `rust_controller/src/scheduler_mmode.rs` | 797 (662) | 21 | **[NATIV-KERN]** | Aktiv in `main.rs` referenziert (erste Zeilen: `[824, 825, 1844, 1845]`). |
| 23 | `rust_controller/src/search_planner.rs` | 957 (798) | 6 | **[NATIV-KERN]** | Aktiv in `main.rs` referenziert (erste Zeilen: `[189, 851, 1038, 1276]`). |
| 24 | `rust_controller/src/search_space_4d.rs` | 1672 (1505) | 21 | **[NATIV-KERN]** | Aktiv in `main.rs` referenziert (erste Zeilen: `[162, 1686, 2133, 4505]`). |
| 25 | `rust_controller/src/storage_router.rs` | 4750 (4349) | 66 | **[NATIV-KERN]** | 4.750 LOC zentraler IPC-/Feedback-/Graph-Router (66 Treffer in `main.rs`). |
| 26 | `rust_controller/src/trigger_engine.rs` | 348 (291) | 8 | **[NATIV-KERN]** | Aktiv in `main.rs` referenziert (erste Zeilen: `[764, 1026, 1029, 1030]`). |
| 27 | `rust_controller/src/validation_gate.rs` | 211 (169) | 6 | **[NATIV-KERN]** | Aktiv in `main.rs` referenziert (erste Zeilen: `[23, 108, 114, 1362]`). |
| 28 | `rust_controller/src/vm_execution_bridge.rs` | 5568 (5009) | 9 | **[NATIV-KERN — TOTE WRAPPER]** | 5.568 LOC zentrale Ausführungs-Bridge; enthält 4 tote Runner mit 0 Callern in `main.rs`: `run_rust_fuzz_cli`, `run_sui_compiler_build`, `run_movy_trace_tx`, `run_movy_build_deploy`. |

## 6. Python-Schicht: `src/sui_audit_workflow/*` (25 Dateien) & `edge_memory/*` (12 Dateien)

### 6.1 `src/sui_audit_workflow/*` (25 Dateien)

| # | Datei | LOC | Prod-Caller | Test-Caller | Status-Tag | Aufrufer-Beispiele |
|---:|---|---:|---:|---:|---|---|
| 1 | `src/sui_audit_workflow/__init__.py` | 15 | 0 | 0 | **[NATIV-KERN (Package-Init)]** | *(keine Live-Prod-Imports)* |
| 2 | `src/sui_audit_workflow/__main__.py` | 10 | 149 | 23 | **[NATIV-KERN]** | `cloud_platform/adk_rust_coding_swarm.py`, `cloud_platform/adk_swarm_app/main.py`, `cloud_platform/autonomous_bigquery_ai_edss_engine.py` |
| 3 | `src/sui_audit_workflow/adk_canonical_pipeline.py` | 1331 | 4 | 8 | **[NATIV-KERN]** | `cloud_platform/adk_swarm_app/main.py`, `cloud_platform/vm_agent_worker.py`, `scripts/shadow_movy_l0_l9_engine.py` |
| 4 | `src/sui_audit_workflow/anti_false_positive_validator.py` | 368 | 3 | 0 | **[NATIV-KERN]** | `cloud_platform/append_section_18.py`, `cloud_platform/verify_e2e_dataflow.py`, `src/sui_audit_workflow/anti_fp_gate.py` |
| 5 | `src/sui_audit_workflow/anti_fp_gate.py` | 253 | 1 | 2 | **[? ADAPTER / STUB PRÜFEN]** | `scripts/verify_shadow_invariants_dual_solver.py` |
| 6 | `src/sui_audit_workflow/asi_arch_swarm.py` | 868 | 5 | 6 | **[NATIV-KERN]** | `cloud_platform/build_registry.py`, `scripts/shadow_movy_l0_l9_engine.py`, `src/sui_audit_workflow/__init__.py` |
| 7 | `src/sui_audit_workflow/cartography_and_4maps.py` | 577 | 4 | 3 | **[NATIV-KERN]** | `cloud_platform/build_registry.py`, `scripts/ops/build_lossless_master_router.py`, `scripts/shadow_movy_l0_l9_engine.py` |
| 8 | `src/sui_audit_workflow/cli.py` | 307 | 14 | 5 | **[NATIV-KERN]** | `cloud_platform/adk_rust_coding_swarm.py`, `cloud_platform/build_registry.py`, `rust_controller/src/*` |
| 9 | `src/sui_audit_workflow/combinatorics_engine.py` | 2414 | 4 | 5 | **[NATIV-KERN]** | `scripts/movy_dual_solver_sync_orchestrator.py`, `scripts/shadow_movy_l0_l9_engine.py`, `src/sui_audit_workflow/__init__.py` |
| 10 | `src/sui_audit_workflow/defensive_math_and_antifp_guard.py` | 612 | 2 | 1 | **[NATIV-KERN]** | `src/sui_audit_workflow/anti_fp_gate.py`, `src/sui_audit_workflow/math_models.py` |
| 11 | `src/sui_audit_workflow/framework_execution_matrix.py` | 990 | 5 | 5 | **[NATIV-KERN]** | `cloud_platform/autonomous_deep_research_engine.py`, `cloud_platform/vm_agent_worker.py`, `scripts/ops/build_lossless_master_router.py` |
| 12 | `src/sui_audit_workflow/gcp_cloud_bridge.py` | 1070 | 10 | 4 | **[NATIV-KERN]** | `cloud_platform/adk_rust_coding_swarm.py`, `cloud_platform/adk_swarm_app/main.py`, `cloud_platform/autonomous_deep_research_engine.py` |
| 13 | `src/sui_audit_workflow/knowledge_store.py` | 72 | 2 | 3 | **[NATIV-KERN]** | `scripts/inject_kuzu_neo4j_smt_seeds_into_movy_corpus.py`, `src/sui_audit_workflow/cli.py` |
| 14 | `src/sui_audit_workflow/math_models.py` | 537 | 0 | 0 | **[? ADAPTER / STUB PRÜFEN]** | *(keine Live-Prod-Imports)* |
| 15 | `src/sui_audit_workflow/mcp_server.py` | 1726 | 3 | 7 | **[NATIV-KERN]** | `cloud_platform/build_registry.py`, `scripts/cluster_return_channel.py`, `src/sui_audit_workflow/cli.py` |
| 16 | `src/sui_audit_workflow/memory_graph.py` | 2070 | 8 | 11 | **[NATIV-KERN]** | `cloud_platform/run_navi_prime_anti_loop_benchmark.py`, `edge_memory/sync_unified_multi_graph.py`, `scripts/shadow_movy_l0_l9_engine.py` |
| 17 | `src/sui_audit_workflow/nonlinear_graph_engine.py` | 305 | 2 | 4 | **[NATIV-KERN]** | `scripts/ops/build_lossless_master_router.py`, `scripts/shadow_movy_l0_l9_engine.py` |
| 18 | `src/sui_audit_workflow/openclaw_sol_client.py` | 583 | 1 | 2 | **[NATIV-KERN]** | `src/sui_audit_workflow/gcp_cloud_bridge.py` |
| 19 | `src/sui_audit_workflow/property_spec.py` | 431 | 5 | 6 | **[NATIV-KERN]** | `cloud_platform/adk_rust_coding_swarm.py`, `rust_controller/src/*`, `scripts/add_4_new_zero_days_to_cluster_56.py` |
| 20 | `src/sui_audit_workflow/protocol_analyzers.py` | 412 | 0 | 1 | **[? ADAPTER / STUB PRÜFEN]** | *(keine Live-Prod-Imports)* |
| 21 | `src/sui_audit_workflow/real_framework_runner.py` | 815 | 5 | 6 | **[NATIV-KERN]** | `cloud_platform/ray_distributed_verifier.py`, `cloud_platform/vm_agent_worker.py`, `src/sui_audit_workflow/adk_canonical_pipeline.py` |
| 22 | `src/sui_audit_workflow/scheduler.py` | 281 | 5 | 7 | **[NATIV-KERN]** | `cloud_platform/build_registry.py`, `rust_controller/src/*`, `src/sui_audit_workflow/anti_fp_gate.py` |
| 23 | `src/sui_audit_workflow/search_pipeline.py` | 205 | 1 | 1 | **[NATIV-KERN]** | `src/sui_audit_workflow/cli.py` |
| 24 | `src/sui_audit_workflow/triplet_matrix_and_control.py` | 1850 | 4 | 7 | **[NATIV-KERN]** | `cloud_platform/build_registry.py`, `cloud_platform/harvest_real_online_move_sources_to_bq.py`, `cloud_platform/sync_all_68_patterns_to_bq.py` |
| 25 | `src/sui_audit_workflow/z3_formal_prover.py` | 992 | 5 | 4 | **[NATIV-KERN]** | `cloud_platform/expand_catalog_to_52_and_sync_bq.py`, `cloud_platform/verify_e2e_dataflow.py`, `cloud_platform/vm_agent_worker.py` |

### 6.2 `edge_memory/*` (12 Dateien)

| # | Datei | LOC | Git-Tracked | Prod-Caller | Test-Caller | Status-Tag | Rolle / Aufrufer |
|---:|---|---:|:---:|---:|---:|---|---|
| 1 | `edge_memory/cognee_ecl_feedback.py` | 478 | Ja | 7 | 4 | **[NATIV-KERN]** | `cloud_platform/vm_agent_worker.py`, `edge_memory/cognee_ecl_pipeline.py`, `edge_memory/init_jetson_edge.py` |
| 2 | `edge_memory/cognee_ecl_pipeline.py` | 225 | Ja | 1 | 3 | **[NATIV-KERN]** | `scripts/shadow_movy_l0_l9_engine.py` |
| 3 | `edge_memory/graphnosis_engine.py` | 453 | Ja | 5 | 4 | **[NATIV-KERN]** | `edge_memory/init_jetson_edge.py`, `edge_memory/jetson_shadow_daemon.py`, `edge_memory/recovery_loop.py` |
| 4 | `edge_memory/init_jetson_edge.py` | 321 | Ja | 0 | 0 | **[NATIV-KERN (Jetson Tier-1)]** | Bootstrap-Entrypoint für Tier-1 Jetson (`192.168.178.36`), nicht auf Cloud-VM aktiv. |
| 5 | `edge_memory/jetson_shadow_daemon.py` | 440 | Ja | 0 | 5 | **[NATIV-KERN (Jetson Tier-1)]** | Daemon-Entrypoint für Tier-1 Jetson (5 Tests). |
| 6 | `edge_memory/kuzu_cpg_engine.py` | 5618 | Ja | 20 | 18 | **[NATIV-KERN]** | `cloud_platform/vm_agent_worker.py`, `edge_memory/cognee_ecl_feedback.py`, `edge_memory/graphnosis_engine.py` |
| 7 | `edge_memory/move_rules.metta` | 101 | Ja | 8 | 3 | **[NATIV-KERN]** | `edge_memory/init_jetson_edge.py`, `edge_memory/jetson_shadow_daemon.py`, `edge_memory/puma_symbolic_engine.py` |
| 8 | `edge_memory/offline_timeseries_parity.py` | 120 | **Nein** | 0 | 1 | **[PILOT — INTEGRIEREN]** | OpenClaw-Zeitreihen-Paritätsmodul (untracked, 0 Prod-Imports, 1 Test) — direkt für 3-Zeiten-Leontief/Atlas integrieren! |
| 9 | `edge_memory/puma_symbolic_engine.py` | 961 | Ja | 4 | 6 | **[NATIV-KERN]** | `edge_memory/init_jetson_edge.py`, `edge_memory/jetson_shadow_daemon.py`, `edge_memory/sync_unified_multi_graph.py` |
| 10 | `edge_memory/recovery_loop.py` | 137 | Ja | 1 | 2 | **[NATIV-KERN]** | `edge_memory/jetson_shadow_daemon.py` |
| 11 | `edge_memory/sophia_episodic_memory.py` | 563 | Ja | 7 | 8 | **[NATIV-KERN]** | `edge_memory/init_jetson_edge.py`, `edge_memory/jetson_shadow_daemon.py`, `edge_memory/recovery_loop.py` |
| 12 | `edge_memory/sync_unified_multi_graph.py` | 1685 | Ja | 2 | 6 | **[NATIV-KERN]** | `edge_memory/jetson_shadow_daemon.py`, `scripts/movy_dual_solver_sync_orchestrator.py` |

## 7. OpenClaw-Piloten (`research/*`), `skills/*`, `config/*` & `data/knowledge*`

### 7.1 `research/*` — ALLE 4 Ordner / 30 Dateien (0 Produktions-Imports -> `[PILOT — INTEGRIEREN]`)

> **Wichtiger Befund:** Echter Python-`import`-Check bestätigt **0 Produktions-Imports** aus `scripts/`, `src/` oder `edge_memory/` in einen der 4 `research/*`-Ordner. Drei komplette OpenClaw-Pilot-Ordner (`atlas_batch_pilot`, `telemetry_presence_check`, `version_map_pilot`) sind zudem **untracked** im Desktop-Checkout und fehlten im bisherigen Blueprint vollständig!

| Ordner | Dateien | Git-Tracked | Status-Tag | Enthaltene Dateien (LOC) |
|---|---:|:---:|---|---|
| `research/atlas_batch_pilot/` | 3 | **Nein (untracked!)** | **[PILOT — INTEGRIEREN]** | `batch.py` (49), `bench.py` (104), `test_batch.py` (54) |
| `research/quality_atlas/` | 19 | Ja | **[PILOT — INTEGRIEREN]** | `atlas.py` (159), `effort_leontief.py` (186), `effort_scenarios.json` (11), `evidence_cube.py` (63), `five_conditions.py` (130), `MOVE_RUST_DESIGN.md` (79), `public_cases.json` (122), `README.md` (34), `release_learning.py` (120), `RELEASE_LEARNING_RESULT.md` (18), `release_scenarios.json` (26), `RESEARCH_PLAN.md` (16), `REVIEW_PROTOCOL.md` (54), `SOURCES.md` (13), `test_atlas.py` (159), `test_effort_leontief.py` (107), `test_evidence_cube.py` (105), `test_release_learning.py` (112), `test_synthetic_candidate_selection_contract.py` (91) |
| `research/telemetry_presence_check/` | 3 | **Nein (untracked!)** | **[PILOT — INTEGRIEREN]** | `presence.py` (88), `README.md` (27), `test_presence.py` (104) |
| `research/version_map_pilot/` | 5 | **Nein (untracked!)** | **[PILOT — INTEGRIEREN]** | `cases.json` (19), `pilot.py` (65), `README.md` (23), `STUDIENNOTIZ.md` (11), `test_pilot.py` (44) |

### 7.2 `skills/*` (Repo-Root) & `config/*` (8 Dateien)

| Pfad | Größe (Bytes) | LOC | Git-Tracked | Status-Tag |
|---|---:|---:|:---:|---|
| `skills/shadow-coordinator/SKILL.md` | 11770 | 49 | **Nein (untracked)** | **[PILOT / SKILL — PRÜFEN]** |
| `config/_movy_patch_bundle.manifest` | 3953 | 0 | Ja | **[NATIV-KERN (Config)]** |
| `config/agent-runtime.json` | 1663 | 50 | Ja | **[NATIV-KERN (Config)]** |
| `config/cloud-ops-agent-config.yaml` | 4248 | 99 | Ja | **[NATIV-KERN (Config)]** |
| `config/foundry-targets.json` | 999 | 28 | Ja | **[NATIV-KERN (Config)]** |
| `config/frameworks.json` | 23505 | 404 | Ja | **[NATIV-KERN (Config)]** |
| `config/gcp-targets.json` | 3200 | 76 | Ja | **[NATIV-KERN (Config)]** |
| `config/knowledge-projections.json` | 2306 | 54 | Ja | **[NATIV-KERN (Config)]** |
| `config/system-contracts.json` | 40709 | 1060 | Ja | **[NATIV-KERN (Config)]** |

### 7.3 `data/`-Übersicht & `data/knowledge*` (68 Dateien)

| Pfad | Dateien | Größe (MB) | Status-Tag | Hinweis |
|---|---:|---:|---|---|
| `data/bigquery_mirror` | 1 | 0.04 | **[NATIV-KERN (Mirror)]** | 1 Datei (0,04 MB). |
| `data/cloud_results_backup` | 536 | 129.78 | **[ARCHIV / BACKUP]** | 536 Dateien (129,8 MB) + `.zip` (10,15 MB): historisches Cloud-Backup. |
| `data/cloud_results_backup_full.zip` | 1 | 10.15 | **[ARCHIV / PRÜFEN]** | Bestandsartefakt unter `data/`. |
| `data/corpus` | 8 | 49.20 | **[NATIV-KERN]** | 8 Dateien (49,2 MB): lokaler Bytecode-/Fuzz-Korpus. |
| `data/cosmos_mirror` | 6 | 0.01 | **[NATIV-KERN (Mirror)]** | 6 Dateien (0,01 MB): Azure-Cosmos-DB-Spiegel. |
| `data/eval` | 3 | 0.00 | **[ARCHIV / PRÜFEN]** | Bestandsartefakt unter `data/`. |
| `data/findings` | 11 | 0.35 | **[NATIV-KERN / EVIDENZ]** | 11 Dateien (0,35 MB): Missions-/Findings-Artefakte. |
| `data/knowledge` | 37 | 10.18 | **[NATIV-KERN + ALTLASTEN]** | 37 Dateien: aktive SSOTs (`sui_mainnet_live_registry.json`, `advanced_domain_catalog.json`, `sui_mainnet_offline_bq_vector_seed_manifest.json`, `domain_sources/*`, `seed/*`), **aber auch Altlasten**: `belobog_type_graph_v4.json` (2,2 MB), `kuzu_store/shadow_kuzu_v4_db` (3,1 MB), `phase3_vm3_movescanner_796_report.json` (4,4 MB). |
| `data/knowledge_stores` | 31 | 7.32 | **[NATIV-KERN]** | 31 Dateien sauber in 5 Wissensklassen: `codewissen` (4), `dokuwissen` (4), `graphwissen` (3), `laufzeitwissen` (5), `verifikationswissen` (15). |
| `data/master_100plus_verified_findings_catalog_v4.json` | 1 | 0.87 | **[ARCHIV / PRÜFEN]** | Bestandsartefakt unter `data/`. |
| `data/memory` | 16 | 122.99 | **[NATIV-KERN (Geschützt F-28)]** | 16 Dateien (123 MB): aktive Kùzu-/Sophia-/Cognee-DBs — niemals löschen/resetten! |
| `data/movy_runs` | 4806 | 25.32 | **[NATIV-KERN (Laufzeit-Output)]** | 4.806 Dateien (25,3 MB): Movy-Ausführungsläufe & Seeds. |
| `data/oracles` | 1 | 0.01 | **[NATIV-KERN]** | `navi_prime_oracle.move` (Zero-Belobog-Oracle). |
| `data/shm_ipc` | 2409 | 12.66 | **[NATIV-KERN (IPC-Spiegel)]** | 2.409 Dateien (12,7 MB): lokaler SHM-IPC-Spiegel. |
| `data/verification` | 4 | 0.00 | **[ARCHIV / PRÜFEN]** | Bestandsartefakt unter `data/`. |
| `data/verified_multi_combination_audit_20261105.json` | 1 | 0.07 | **[ARCHIV / PRÜFEN]** | Bestandsartefakt unter `data/`. |

## 8. Top-5 Sofort-Konsequenzen für Masterplan (`shadow1_full_architecture_master_plan.md`) & `00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md`

1. **Blueprint um `external_frameworks/sui-prover` (5 Crates, 1.495 `pub fn`s, 4 Packages, 4 Skills), `knowdit`, 4 Protokoll-Korpora, alle 4 `research/*`-Piloten (inkl. 3 untracked OpenClaw-Piloten) & `skills/shadow-coordinator/SKILL.md` erweitern.**
2. **Brachliegende Movy-Scope-Flags (`--include-functions`, `--include-modules`, `--include-packages`, `--include-types`, `--onchain-fallback`, `--unpublished-dependencies`) und Subcommands (`trace-tx`, `build-deploy`) gezielt aus der Kùzu/Leontief/Atlas-Priorisierung heraus anbinden**, statt breit und ungefiltert zu fuzzen.
3. **Brachliegende `sui-prover`-Flags (`--functions`, `--explain`, `--split-paths`, `--use_array_theory`, `--dump-bytecode`, `--generate-only`, `--skip-fun-no-abort`) und die 4 nativen Spec-Packages/Skills nutzen**, um gezielte Einzel-Funktions-Beweise & Gegenbeispiele ohne Paketimeouts zu erzeugen.
4. **Ehrliche `[?]`-Liste im Masterplan führen (ohne `F-27`-Bruch!):** `adapters/rust-fuzz` & `crates/graph-model` haben 0 Laufzeit-Caller aus `main.rs`; `agents/*` (6) & `adapters/belobog` (1) & `external_frameworks/belobog` sind unverdrahtet; `src/sui_audit_workflow/{math_models,protocol_analyzers,anti_fp_gate}.py` haben 0 Live-Daemon-Imports.
5. **Alle 4 `research/*`-Piloten (`quality_atlas`, `atlas_batch_pilot`, `version_map_pilot`, `telemetry_presence_check`) + `edge_memory/offline_timeseries_parity.py` sauber tracken und in `PKG-31`/`PKG-32` als reale Produktions-Caller verdrahten.**
