# Track 4: Gesamt-Chain-Kartografie, Dekompilierung, Movy v0.0.4, Prover & Lag-/Upgrade-Defekte

**Autor:** `pkg-movy-v2` (Track 4 — 100 % READ-ONLY Architektur- & Implementationsplan)
**Datum:** 2026-11-23 · **Basis-Checkout:** `C:/Users/User/Desktop/Shadow1` (`HEAD 700f297` + lokaler Diff in `fuzz.rs`)
**Schutzgrenzen eingehalten:** `bound_local_crates_count() == 28` + `pub mod monitor;` unberührt, Zero-Belobog, rein defensive Sicherheitsverifikation, strikte `E1` / `E2` / `E3`-Trennung (`E2=0`, `E3=0`, `full_loop_accepted=false`), keine Repo-/VM-/DB-Mutationen.

---

## 1. Ist-Stand & geprüfte Primärquellen

### 1.1 Relevante Commits & lokaler Arbeitsstand
- **`ef552fb`** (`external_frameworks/movy/crates/movy/src/sui/trace.rs:32-36, 73-93`): Fail-Closed bei fehlender GraphQL-Transaktion (`ok_or_else`) sowie `preceding_checkpoint(checkpoint)` mit `checked_sub(1)` gegen Genesis-Checkpoint `0` (verhindert Underflow/`u64::MAX`).
- **`b143eae`** (`rust_controller/src/result_schema.rs:160-195`, `rust_controller/tests/pkg25_evidence_disposition.rs`): Trennt `EvidenceDisposition::Unverified` (z. B. `MISSING_EVIDENCE` / `MISSING_PROVENANCE`) strikt von `EvidenceDisposition::Falsified` (`patched_gt_false_positives > 0 && REJECTED_RULE5_PATCHED_GT_FP`).
- **`7c945e9`** (`rust_controller/src/multi_protocol_aggregator.rs:641-650, 1634-1648`, `tests/test_canonical_structures.rs:940-942`): Verzögert Bandit-Reward bis **nach** Anti-FP-/Strict-Gate (`passed_verified_findings => 1.0`, `technical_witnesses_sub_threshold => 0.75`, sonst `cancel_pending_selections` + `0.0`).
- **`0c5ff01`** (`scripts/inject_kuzu_neo4j_smt_seeds_into_movy_corpus.py`): Lehnt ungegroundete/Template-Witnesses bei der Corpus-Injektion ab.
- **`f031358`** (`tests/test_coupling_artifact_integrity_20261123.py`): Quarantäne historischer tautologischer Kopplungs-Tests.
- **Uncommitteter Hunk in `external_frameworks/movy/crates/movy/src/sui/fuzz.rs:360,466,588-622`:** `require_grpc_hydration_or_explicit_graphql(self.graphql, &hydration_receipt)?` erzwingt Fail-Closed, sobald `requested_count > 0 && hydrated_count == 0` und `--graphql` nicht explizit gesetzt ist (+ Unit-Test `grpc_hydration_failure_requires_explicit_graphql_fallback`). *Ergebnis: unbedingt bewahren & thematisch committen.*

---

## 2. Gesamt-Chain-/Bytecode-Kartografie & Dekompilierung (`Revela` / `Skry` / `MoveScanner` / `Knowdit` + `Movy`)

### 2.1 Ist-Verdrahtung im Code (mit Lücken)
```
On-Chain MovePackage (.mv / :9005 gRPC)
   │
   ├─► Revela (`revela -b <file.mv>`)
   │      ├─ Rust: `prover_smt.rs:554,661-664` (`build_revela_decompile_args`, Case A/B `.mv`-Scan)
   │      ├─ Bridge: `vm_execution_bridge.rs:5401-5551` (`decompile_bytecode_revela_with_limit`, max 40 `.mv`)
   │      └─ Python: `movy_dual_solver_sync_orchestrator.py:5032-5087` (`-b <mv_path>`)
   │
   ├─► Movy Repo/Graph-Kartografie (`external_frameworks/movy/crates/movy/src/analysis/`)
   │      ├─ `export-repo-info` (`export_repo_info.rs:27-82`): `PackageWalk::from_package_root` → SQLite (`CallGraph` + `MovePackageStructure`)
   │      ├─ `call-graph` (`call_graph.rs:10-33`) & `type-graph` (`type_graph.rs:10-33`): `.dot` (+ optional `dot -T pdf`), filtert `0x1`/`0x2` Stdlib heraus
   │      └─ Aufruf in `rust_controller/src/main.rs:762,3000-3017`
   │
   └─► Orthogonale statische/Datalog-Analyse
          ├─ `Skry`: `vm_execution_bridge.rs:5108-5330` (`run_skry_datalog_cpg`, `classify_skry_exit_with_stdout`: `rc=1` + `Found N violation` ohne Traceback → gültig; `facts_dir` + Ingest via `orchestrator.py:5223` `ingest_skry`)
          ├─ `Knowdit`: `main.rs:2781-2840,5334` (`run_knowdit_cli`, `knowdit_output_has_finding`)
          ├─ `MoveScanner`: `orchestrator.py:5160,5212`
          └─ `movy sui static-analysis`: `static_analysis.rs:49-185` → `movy-static-analysis/src/sui/mod.rs:24-44` (8 Detektoren)
```

### 2.2 Konkrete Lücken in der Kartografie-Pipeline & exakter Fix-Plan

#### A. Lösung des `move-model/src/model.rs:1706` Crashes (`movy sui static-analysis`: `6/13 -> 13/13`)
- **Exakte belegte Root-Cause:**
  1. In `external_frameworks/movy/crates/movy-static-analysis/src/sui/common.rs:71-120` sucht `collect_modules_rec` jede `dep: ModuleId` aus `module.immediate_dependencies()` per `env.inner().get_object(&ObjectID::from(*dep.address()))` und `package.deserialize_module_by_str(dep.name().as_str(), ...)`. Liefert `fetch_compiled_module` `Ok(None)`, **überspringt** `common.rs:119` das fehlende Modul still.
  2. Danach ruft `common.rs:160` → `generate_bytecode.rs:69` `run_bytecode_model_builder(modules)` auf. Sobald ein Funktionskörper, eine Struktur-Signatur oder ein `friend`-Handle in `move-model/src/model.rs:1697-1708` (`get_used_function`) auf das fehlende Modul verweist, panickt `.expect("unexpected reference to module not found in global env")` mit `rc=101`.
  3. Die bestehende `ensure_static_analysis_transitive_closure` (`external_frameworks/movy/crates/movy/src/sui/env.rs:1001-1117`) löst dies auf `deepbook`, `pyth_oracle` und `suilend` (VM-Stand `#326`: weiter `6/13`, `rc=101`) **nicht vollständig**, weil sie (a) nur `pkg.linkage_table()` und `pkg.original_package_id()` traversiert, **nicht** aber die tatsächlichen `CompiledModule::immediate_dependencies()` (inkl. fehlender Einzelmodule innerhalb eines bereits gecachten Pakets oder `friend`-Abhängigkeiten), (b) bei vorhandenem Objekt `store.get_object(id).is_some()` nicht prüft, ob das spezifische Modul `dep.name()` darin auch enthalten ist (z. B. `0x2`-Stub vs. Mainnet-`0x2`), und (c) in `common.rs` bei echter Nicht-Verfügbarkeit einer externen Dependency nicht per Modul sauber degradiert, sondern panickt.
- **Technischer Fix-Entwurf (`PKG-26-MOVY-STATIC`, 2 Disjunkte Schritte):**
  1. **Vollständige Bytecode-Closure (`movy-static-analysis/src/sui/common.rs` oder neue Closure-Prüfung in `movy-replay`/`env.rs`):** Iteriere über `CompiledModule::immediate_dependencies()` (alle `ModuleId`s: `(addr, module_name)`) bis zum Fixpunkt; prüfe **pro `(addr, module_name)`**, ob `env.get_object(&addr)` existiert **und** `package.serialized_module_map().contains_key(module_name)` gilt. Fehlt nur ein Modul bei vorhandenem Paket (typisch für ältere `testing_std` vs. Mainnet-`0x2`), erzwinge gRPC-Refresh auf `addr` + `orig_id`-Alias via `commit_package_alias_if_needed`.
  2. **Kein Prozess-Panic in `generate_stackless_bytecode_for_module` (`common.rs:141-174`):** Bevor `run_bytecode_model_builder` aufgerufen wird, validiere, dass jede `(dep.address(), dep.name())` jeder enthaltenen `CompiledModule` in `modules` vorhanden ist (`missing_closure_modules`). Falls nach gRPC/GraphQL-Hydration dennoch ein Modul nicht beschaffbar ist (z. B. geschlossenes Test-Fixture/Offline), logge `tracing::warn!`, emittiere ein strukturiertes `StaticAnalysisDiagnostic::SkippedIncompleteClosure` im Report und überspringe nur dieses Teilmodul statt `rc=101`-Prozessabbruch.
  3. **Für `4/13` Source-Compile-Fails (`navi_prime`, `supra_oracle`, `turbos`, `aftermath`, `#268`):** Bei `sui move build`-Fehlern nutzt `static_analysis.rs` + `env.rs` bereits den `:9005`-gRPC-Bytecode-Pfad über `published-at`/`Move.lock`; sobald `onchains`/Manifest-IDs sauber hinterlegt sind und `model.rs:1706` gefixt ist, liefert `movy sui static-analysis` auch auf On-Chain-Decompilaten/Upgrades ohne lokalen Quell-Build reale Bytecode-Befunde (`6/13 -> 9/13..13/13`).

#### B. Vereinheitlichung `Revela` + `ExportRepoInfo` + `Skry` → Kùzu CPG
- **Lücke:** `movy analysis export-repo-info` (`export_repo_info.rs:58-63`) **löscht** bestehende SQLite-Dateien bei identischem `--database-url`, und `prover_smt.rs:631` (`decompile_package`) schreibt dekompilierte `.mv.move`-Artefakte nicht in ein kanonisches, hash-adressiertes Verzeichnis, das `knowdit`, `skry` und `shadow_movy_l0_l9_engine.py` direkt weiterlesen.
- **Soll-Verdrahtung:** Pro Paket-Digest (`sha256(bytecode_bytes)`) wird unter `<cache_root>/decompiled/<pkg_digest>/` genau einmal via `revela -b` dekompiliert; `export-repo-info` schreibt pro Paket-Digest eine eigene SQLite (`repo_<pkg_digest>.sqlite3`), deren Call-/Type-Edges deterministisch in Kùzu CPG (`CpgNode` / `AstNode` / `CfgBlock` / `CALLS`) eingespeist werden.

---

## 3. Defensive Upgrade-, Version-Skew- & Oracle-/State-Lag-Analyse

| Defektklasse | Bestehende Bausteine (Code-Beleg) | Belegte Lücke | Ziel-Verdrahtung (defensiv & formal) |
|---|---|---|---|
| **V1→V2 Paket-Upgrades & unversionierte Legacy-Entrypoints (`W2_VERSION_SKEW`)** | `dual_graph.rs:437-485` (`diff_cross_package_upgrade`: `LEGACY_UNVERSIONED_ENTRYPOINT`, `shared_objects_without_version_check`, `downstream_dependent_packages`, `apply_package_upgrade`→`STALE`) | **0 Live-Aufrufer** in `rust_controller/src/main.rs` (`GAP-M7`); Ergebnisse fließen nicht in Invarianten-/Fuzz-Priorisierung ein. | Bei jedem erkannten `upgraded_from` / `Move.lock`-Diff ruft `main.rs` `dual_graph.diff_cross_package_upgrade(...)` auf; gefundene `missing_version_guards` & `shared_objects_without_version_check` steuern `AdaptiveInvariantFamily::SharedObjectVersionSkew` (`invariant_synthesizer.rs:2864-2867`) und `TargetFilters.include_functions`. |
| **Shared-Object-Version-Skew & Checkpoint-Drift** | `prepare.rs:50-75` (`GrpcHydrationReceipt` + `hydrated_objects` SHA-256), `fuzz.rs:588` (`require_grpc_hydration_or_explicit_graphql`), `trace.rs:73` (`preceding_checkpoint`) | `external_frameworks/movy/crates/movy/src/sui/replay.rs:44-60,90,143` nutzt weiterhin GraphQL-Fallback ohne `--rpc` (`SuiGrpcArg` `:9005`) und trägt noch Fallback-Checkpoint `342_286_025` / Epoch `1303`. `fuzz_one.rs`/`test.rs` verwerfen `prepared.hydration_receipt`. | `replay.rs` um optionales `--rpc` (`SuiGrpcArg`) & `:9005`-Hydration erweitern, Fallback-Checkpoint entfernen bzw. an `meta.json`/Receipt binden; `fuzz_one.rs` und `test.rs` speichern `hydration_receipt.json` optional für Provenienz-Check. |
| **Oracle-/Clock-Lag & Pyth-Staleness** | `invariant_synthesizer.rs:705,2856` (`M2_ORACLE_STALENESS_DEPEG_BOUND`, `M6_PYTH_CHECKPOINT_CONFIDENCE_RATIO`), `append.rs:65-102` (`Law 2` ClockSkew) | `append.rs:65-86` erkennt Clock/MinOut/Branch bisher nur über enge exakte Setter-Namen (`set_timestamp`, `set_deadline`, `set_epoch_ms`, `set_min_out`, `set_guard_enabled`); `sui_fuzz` generiert bei `Clock`-Ref (`&0x2::clock::Clock`) keine gezielten Boundary-Skew-Deltas (`max_age_ms`, `±1 ms`) gegen reale Pool-/Oracle-Funktionen. | ABI-Signatur-Erkennung in `append.rs`: jedes Argument bei `&0x2::clock::Clock`-Parametern bzw. `u64`-Parametern in Zeit-/Oracle-Funktionen (Name/Modul enthält `price`/`oracle`/`deadline`/`epoch`/`stale`) nutzt kontrolliertes Window-Pinning (`epoch_ms`, `epoch_ms - 1`, `epoch_ms + 60_000`) als Mutations-Operator neben `Law 2`. |

---

## 4. Blinde Zustands-Exploration + Domänengeführte Verifikation (Closed-Loop-Vertrag)

### 4.1 Warum blinde + domänengeführte Hybrid-Exploration überlegen ist
1. **Blinde Greybox-/Concolic-Exploration (`Movy v0.0.4`):**
   - `movy-fuzz/src/operations/sui_fuzz.rs:421-439` aktiviert alle 7 Sui-Oracles (`BoolJudgementOracle`, `InfiniteLoopOracle`, `PrecisionLossOracle`, `TypeConversionOracle`, `OverflowOracle`, `ProceedsOracle`, `TypedBugOracle`).
   - `mutators/sequence/append.rs` (Laws 1–4) + `mutators/arg.rs:21` (`solver::solve` über Z3-Concolic-Branch-Inversion) überwinden Eingangs-Guards (`E_INSUFFICIENT_BALANCE`, Clock-Expiry, `E_SLIPPAGE`, Branch-Guards) **ohne** Vorwissen über Protokoll-Namen.
   - *Restlücke in `append.rs:65-102` & `object_data.rs:129,141`:* (1) `guard_inversion_law` in `append.rs` arbeitet aktuell nur auf festen Setter-Namen statt allgemeiner Move-ABI-Typ/Kontext-Erkennung (Coin/Balance + trailing `u64` `min_out`, `&Clock` + `u64` timestamp, `bool`/kleine Enum-Flags); (2) `object_data.rs:129,141` (`unimplemented!`/`panic!` bei `Receiving` / `ObjectOwner` / `ConsensusAddressOwner`, Befund `#316`) kann den Worker hart abbrechen statt sauber zu überspringen.
2. **Domänengeführte Steuerung (ohne Blindheit zu verlieren):**
   - `AdaptiveInvariantFamily` (`invariant_synthesizer.rs:2824-2880`) eskaliert bei `>= 2` Zero-Crash-Zyklen deterministisch (`ArithmeticRounding -> OracleStaleness -> FlashLoanSolvency -> SharedObjectVersionSkew`) und schreibt `movy_control_<target>.json`.
   - `sui_fuzz.rs` ingestiert SMT-/Domain-Seeds (`ingest_solver_witness_dir`, `collect_prioritized_startup_seed_paths`) priorisiert vor zufälligen Queue-Seeds — strikt grounded (`0c5ff01`).

### 4.2 Schließung der Verifikations- & Gate-A–D-Kette (`L1` / `L2` / `L3`)
Belegte Lücken aus `docs/reports/2026-11-23-shadow1-implementation-plan-pkg25.md` (§3) und direkt geprüften Dateien:

```
Movy Crash / Cross-Protocol PTB Seed (/dev/shm/shadow_ipc/seeds/)
   │
   ▼
`parallel_validation_queue` Writer (`main.rs:1208,3206,4376`)
   │  [LÜCKE L1]: `main.rs:3555-3559` übergibt `FrameworkValidationEvidence::default()`
   │              (Queue wird geschrieben, aber kein Worker-Rücklauf konsumiert!)
   ▼
Unabhängige Multi-Tool-Verifikation (muss Queue real konsumieren!)
   ├─ Dual-Solver SMT (`prover_smt.rs:537`: strikt `unsat` vs `sat`, kein `unknown`)
   ├─ Move Prover (`sui-prover`, `main.rs:5258`) + Revela (`-b`, `prover_smt.rs:554`)
   └─ PARALLAX `:9005` (`FullForkPtbVerifier::verify_candidate_in_full_fork_with_bcs`, `main.rs:3543`)
         + zwingend gemessene Patched-Negative-Control (`patched_gt_false_positives`)
   │
   ▼
Gate A–D & Disposition (`validation_gate.rs`, `result_schema.rs` `b143eae`, `multi_protocol_aggregator.rs` `7c945e9`)
   ├─ `UNPROVEN` (`MISSING_EVIDENCE` / `MISSING_PROVENANCE`): Reward = 0.0, **kein** Pull, **kein** Cognee-Penalty!
   ├─ `FALSIFIED` (`REJECTED_RULE5_PATCHED_GT_FP` mit `patched_gt_false_positives > 0`): Sophia-Negativcache + Cognee-Penalty
   ├─ `E2` (2-Zeugen-Techniknachweis + Patched-Control, `<= $100`): `S6`, Reward `0.75`, kein Mainnet/Bounty
   └─ `E3` (ungepatchter PARALLAX-Fork `> $100` + Patched `<= 0` + `@verifier`): `S8`, Reward `1.0`, defensive Meldung
```

- **Kritische noch offene Lücken für Track 4 im Anschlussplan (`PKG-25` / `PKG-26`):**
  1. **`L1` Queue-Rücklauf (`main.rs:3555-3559`):** `FrameworkValidationEvidence` aus real ausgeführten Subprocess-/Verifier-Ergebnissen (`sui-prover`, `Z3/cvc5`, `Skry`, `FullForkPtbVerifier`) füllen statt `..FrameworkValidationEvidence::default()` — und `patched_negative_control_passed` explizit messen, nicht raten.
  2. **`L2` / `L3` einheitliche Gate-Grenze (`main.rs` + `multi_protocol_aggregator.rs`):** `classify_evidence_disposition` (`b143eae`) auf alle Pfade (`Daemon`, `Audit` `main.rs:4646-4802`, `Sync`) anwenden; nur `EvidenceDisposition::Falsified` darf an Cognee/Sophia-Negativcache gehen.
  3. **`movy sui static-analysis` `model.rs:1706` (`common.rs:119,160`) + `object_data.rs:129,141` + `replay.rs` `:9005`-Hydration:** In `external_frameworks/movy` beheben, auf Ziel-VM nativ bauen und gegen `deepbook`, `pyth_oracle`, `suilend` auf `>= 9/13`–`13/13` bringen.

---

## 5. Priorisierte Umsetzungspakete (für nach `/plan`-Freigabe)

| Paket | Ziel-Dateien (disjunkt) | Kernänderung | Verifikation / Abnahmekriterium |
|---|---|---|---|
| **`PKG-25A..C`** | `rust_controller/src/{result_schema,bandit_policy,main,multi_protocol_aggregator}.rs` | `L1` Queue-Consumer (`FrameworkValidationEvidence`), `L2` `UNPROVEN` vs `FALSIFIED`, `L3` einheitliche Gate-Grenze in Audit/Sync | `cargo test --offline --locked`; 0 Pulls/Penalties bei `MISSING_EVIDENCE`; echte Differenzierung `UNPROVEN`/`FALSIFIED`/`E2`/`E3`. |
| **`PKG-26A`** | `external_frameworks/movy/crates/movy-static-analysis/src/sui/common.rs`, `crates/movy/src/sui/{static_analysis,env}.rs` | Modul-granulare `immediate_dependencies()`-Closure + `orig_id`-Alias + panic-freies Per-Modul-Skip-Handling bei unauflösbaren Fremdmodulen (`model.rs:1706`) | `cargo test -p movy` + `movy sui static-analysis` auf `deepbook`, `pyth_oracle`, `suilend` ohne `rc=101`-Panic (`>= 9/13` PASS). |
| **`PKG-26B`** | `external_frameworks/movy/crates/movy-fuzz/src/mutators/{sequence/append.rs,object_data.rs}`, `crates/movy/src/sui/{replay.rs,fuzz_one.rs,test.rs}` | ABI-generalisierte Guard-Inversion Laws 2–4; sicheres Überspringen von `Receiving`/`ObjectOwner` in `object_data.rs`; `--rpc` (`:9005`) in `replay.rs`; Receipt-Option in `fuzz_one`/`test` | `cargo test -p movy-fuzz --lib` + `cargo test -p movy --lib` 100 % grün; 0 `unimplemented!`/`panic!` bei Shared/Receiving-Objekten. |
| **`PKG-26C`** | `rust_controller/src/main.rs`, `rust_controller/src/dual_graph.rs` | `diff_cross_package_upgrade` in Live-Zyklus verdrahten → `AdaptiveInvariantFamily::SharedObjectVersionSkew` & `W2_VERSION_SKEW` | Unit-/Integrationstest Upgrade V1→V2 triggert `LEGACY_UNVERSIONED_ENTRYPOINT` & `SharedObjectVersionSkew` in `movy_control_<target>.json`. |

---

## 6. Ehrliche Prüfgrenzen dieses Track-4-Berichts
- Alle Dateipfade, Zeilennummern, Commit-Hashes (`ef552fb`, `b143eae`, `7c945e9`, `0c5ff01`, `f031358`) und Symbolnamen stammen aus direkter Datei- bzw. `git`-Lektüre in dieser Sitzung.
- **Nicht** in dieser Read-Only-Planungsrunde ausgeführt: Windows-/Linux-`cargo test` auf den aktuellen Worktree-Stand (`700f297`), direkte Live-SSH-Tests auf GCP/Azure oder Live-Mutationen auf BigQuery/Kùzu/VM-Services.
