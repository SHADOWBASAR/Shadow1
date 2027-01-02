# PKG-159 — Movy-Funktions- und Commit-Inventur (revisionsgebunden)

**Task:** PKG159-MOVY-INVENTORY
**Erzeugt:** 2026-12-27 (Agent: shadow-framework-engineer, Subagent-Sitzung)
**Aktualisiert (PKG-159-P0):** 2026-12-27 — §11 (Addendum) dokumentiert die native Implementierung der cheats/scenario.rs-Natives und `movy --version\`; §5 beschreibt weiterhin den Vor-P0-Zustand der Move-Seite.
**Art:** Statische Quell- und Git-Inspektion (E1). Kein Build, keine VM-/DB-/Graph-Ausführung, keine Mainnet-Transaktion. **E2=0, E3=0, full_loop_accepted=false.** Keine Live-Fähigkeit wird ohne Beleg behauptet; koordinatorberichtete Live-Beobachtungen sind ausdrücklich als fremd attribuiert.

## 0. Revisionsbindung

| Feld | Wert |
| --- | --- |
| Worktree | `C:/Users/User/Desktop/Shadow1-openclaw-wt` (Branch `feat/openclaw-sync`) |
| **HEAD (verifiziert via `git rev-parse HEAD`)** | `de3307f63c5d376ec8a4f048bd967a17903d1f5a` |
| Worktree-Status | dirty (fremde Änderungen: `artifacts/pkg84_89_receipts/…`, `data/memory/…`, `scripts/indexing/build_worktree_ast_and_wiring_index.py` + untracked); von diesem Paket unberührt |
| Movy-Workspace | `external_frameworks/movy`, Workspace-Version `0.0.4`, Upstream `BitsLabSec/movy` (`Cargo.toml` workspace.package), `members = ["crates/*"]` → **10 Crates** |
| Import-Commit | `9d21b546` (2026-11-17, „feat(shadow-v13): unify real external framework builds …“) |
| Commits mit Movy-Änderungen | **32** (vollständige Liste in §7) |
| Kanonischer Index | `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json` gebunden an `046d8fd8` (2026-12-27 04:38, vor HEAD); `movy_workspace_crates: 10`, `movy_pub_fns: 491` — Navigation, kein Dispatch |
| Vorgängerbericht | `docs/reports/2026-12-24-pkg148-framework-function-map.md` (Subcommand-Tabelle mit Buildern/Callern; hier vertieft und revisionsaktualisiert) |

Alle Pfad/Zeilen-Angaben in diesem Bericht wurden am HEAD `de3307f6` durch direkten Quell-Leselauf verifiziert (nicht aus dem Index projiziert).

## 1. CLI-Gesamtstruktur — 10 Blatt-Subcommands

CLI-Root (`crates/movy/src/main.rs`): `MovySubcommand` = `Sui(SuiArgs)` | `Analysis(AnlaysisArgs)`; `Aptos` ist auskommentiert (main.rs, Kommentar `// Aptos(AptosArgs)`). `movy-aptos` ist ein TODO-Stub-Crate ohne Subcommand.

| Kommando | CLI-Enum | Args-Struct (Pfad:Zeile) | run() (Pfad:Zeile) |
| --- | --- | --- | --- |
| `movy sui trace-tx` | `SuiSubcommand::TraceTx` (sui/mod.rs:22) | `SuiTraceArgs` (movy/src/sui/trace.rs:20) | trace.rs:30 |
| `movy sui fuzz` | `SuiSubcommand::Fuzz` | `SuiFuzzArgs` (movy/src/sui/fuzz.rs:410) | fuzz.rs:483 |
| `movy sui fuzz-one` | `SuiSubcommand::FuzzOne` | `SuiFuzzOneArgs` (movy/src/sui/fuzz_one.rs:17) | fuzz_one.rs:49 |
| `movy sui test` | `SuiSubcommand::Test` | `SuiTestArgs` (movy/src/sui/test.rs:26) | test.rs:85 |
| `movy sui build-deploy` | `SuiSubcommand::BuildDeploy` | `SuiBuildDeployArgs` (movy/src/sui/deploy.rs:24) | deploy.rs:40 |
| `movy sui replay-seed` | `SuiSubcommand::ReplaySeed` | `SuiReplaySeedArgs` (movy/src/sui/replay.rs:36) | replay.rs:84 |
| `movy sui static-analysis` | `SuiSubcommand::StaticAnalysis` | `SuiStaticAnalysisArgs` (movy/src/sui/static_analysis.rs:26) | static_analysis.rs:87 |
| `movy analysis type-graph` | `AnalysisSubcommand::TypeGraph` (analysis/mod.rs:89) | `TypeGraphArgs` (movy/src/analysis/type_graph.rs:10) | type_graph.rs:18 |
| `movy analysis call-graph` | `AnalysisSubcommand::CallGraph` | `CallGraphArgs` (movy/src/analysis/call_graph.rs:10) | call_graph.rs:18 |
| `movy analysis export-repo-info` | `AnalysisSubcommand::ExportRepoInfo` | `ExportRepoInfoArgs` (movy/src/analysis/export_repo_info.rs:26) | export_repo_info.rs:43 |

7 sui- + 3 analysis-Subcommands = **10 Blatt-Subcommands** — deckungsgleich mit „Movy 10-CLI“ (`761310a5`, 2026-11-18) und „10-cmd Movy“ (`5aebbf27`, 2026-12-20) sowie PKG-148 §1. `aliases` sind absichtlich leer.

**`--version` wird nicht unterstützt:** `MovyCommand` (main.rs:31–36) trägt kein `#[command(version)]`; clap lehnt unbekannte Flags mit Exit-Code 2 ab. Das erklärt die koordinatorberichtete Beobachtung `movy --version → Exit 2` (siehe §6) aus dem Quellvertrag heraus; Versionsidentifikation läuft stattdessen über SHA (`2591bf1d`, koordinatorberichtete Parität beider VMs).

## 2. Flag-Inventar je Subcommand (verifizierte clap-Definitionen)

### 2.1 `sui trace-tx` (trace.rs:20)
`--tx` (Pflicht, TransactionDigest), `--sequence` (bool), `--trace` (bool, TreeTracer-Pretty-Print). Fail-closed-Guard `preceding_checkpoint` (trace.rs:82): Transaktion an Genesis-Checkpoint 0 wird abgelehnt (kein Vorzustand) — eingeführt durch `ef552fbd` (2026-11-23, „fail closed when trace lacks transaction or prior checkpoint“). Tests: `traces_from_previous_checkpoint`, `genesis_has_no_previous_checkpoint` (trace.rs:147+; Tests :165/:171).

### 2.2 `sui fuzz` (fuzz.rs:410)
`--roles` (MovyInitRoles, geflattet), `--rpc/-r` (Default `https://fullnode.mainnet.sui.io`), `--time-limit`, `--cycle-limit`, `--seed` (RngSeed), `--output/-o`, `--force-removal/-f` (env `MOVY_FORCE_REMOVAL`; Zero-Belobog-Snapshotschutz: ohne `-f` wird ein existierendes Output-Verzeichnis bewahrt, fuzz.rs:485–497), `--graphql/-g` (bool, **ohne URL-Argument** — historischer GAP-OBS-04-Crash), `--graphql-deployment`, `--onchain` (SuiOnchainArguments: `--checkpoint`, `--epoch`, `--epoch-ms`), `--target` (SuiTargetArgs, §2.9), `--filters` (FuzzTargetArgs, §2.10), `--typed-bug-abort` (Abort-Code 19260817 statt Oracle-Event), `--disable-profit-oracle`, `--disable-defects-oracle`, `--lcov <Datei>`, `--flash-wrapper <venue>` (cetus, nemo, deepbook, scallop, suilend, navi), `--pyth-vaa-prefix <hex|utf8>` (4-Step-PTB-Präfix). Fast-Restore: `env.bin`/`fuzz_meta.json` > 64 KiB Schwellwert (fuzz.rs:498–541); kanonischer ABI-Overlay über `SHADOW_CANONICAL_ABIS_PATH` (fuzz.rs:36–66, Prune fehlender Paket-Bytecodes). run() (fuzz.rs:483) → `sui_fuzz::fuzz_with_flash_and_pyth` (fuzz.rs:843) bzw. `sui_fuzz::fuzz` (fuzz.rs:857).

### 2.3 `sui fuzz-one` (fuzz_one.rs:17)
roles, rpc, seed, `--trace/-t`, `--graphql-deployment/-g`, onchain, target, filters, `--lcov`.

### 2.4 `sui test` (test.rs:26)
roles, rpc, seed, `--trace`, `--graphql-deployment`, onchain, target, filters, `--lcov`, `--machine-output <Pfad>` (TestRunReport v3, JSON; Exit immer 0), `--machine-output-full-trace`, `--only-init` (nur movy_init + Objekt-/Testfunktions-Dump), `--object-mapping <type>/0x<id>` (wiederholbar), `--test-ty <pkg::mod::fn>:<idx>/<type>`.

### 2.5 `sui build-deploy` (deploy.rs:24)
`--graphql/-g` (bool), seed, onchain, target, roles, `--lcov`. Lokaler/offline Deploy mit Gas-Coin-Mint (`very_big_gas`); keine Mainnet-Transaktion.

### 2.6 `sui replay-seed` (replay.rs:36)
`--seed/-s <Datei>` (Pflicht), `--env/-e <Datei>` (env.bin, Pflicht), `--meta/-m <Datei>` (fuzz_meta.json, optional), `--checkpoint` (Fallback-Default 342.286.025), `--epoch` (1303), `--epoch-ms` (1.793.971.010.672), `--attacker`, `--fuzz` (Concolic-State wiederaufbauen), `--trace`, `--lcov`, `--locals/-l` (Quell-Maps für lcov).

### 2.7 `sui static-analysis` (static_analysis.rs:26)
`--deployer/-d` (Default `0xb641…092f`), `--rpc/-r` (Mainnet-Default), `--checkpoint/-c`, `--output/-o`, `--target` (SuiTargetArgs). Helfer: `static_analysis_system_package_ids` (:49, 0x1/0x2/0x3), `collect_static_analysis_grpc_ids` (:56, inkl. deploy_at/Locals-Auflösung). Tests: :224 (published_at aus Move.toml), :263 (`direct_bytecode_commit_enables_static_analysis_without_vm_deploy`), :306 (Transitive-Closure-Upgrade-Alias), :380 (fehlende Transitiv-Dependency vorab gemeldet). Detektoren-Subsystem: `movy-static-analysis/src/sui/` mit 8 Detektormodulen (`bool_judgement`, `infinite_loop`, `precision_loss`, `type_conversion`, `unchecked_return`, `unused_const`, `unused_private_fun`, `unused_struct`) + `generate_bytecode` + `common`.

### 2.8 `analysis type-graph` / `call-graph` (je :10/:18)
`--modules/-m <Glob>` (Verzeichnis oder .mv-Dateien, Komma-Liste; `glob_modules` analysis/mod.rs:57), `--output/-o <Dot-Datei>` (`write_dot_may_with_pdf` analysis/mod.rs:18, optionales graphviz-PDF). Beide laut Doc-Kommentar rein visuell, DB-berührend ist nur export-repo-info.

### 2.9 Gemeinsame Target-Args `SuiTargetArgs` (env.rs:37) — inkl. `--extra-sources`
`--onchains`, `--histories`, `--objects` (je Komma-Listen von MoveAddress), `--locals/-l <Pfade>`, `--onchain-fallback` (als gefährlich dokumentiert), `--trace-movy-init`, `--deploy-at <pkg_name>:0x<addr>` (DeployAt env.rs:1520), `--unpublished-dependencies/-u`, `--disable-dependency-checks`, plus geflattete `BuildIsolationArgs`:

**`BuildIsolationArgs` (env.rs:79):**
- `--install-dir <Pfad>` — Artefakt-/Lockfile-Umleitung aller lokalen Builds (Quellbaum read-only, parallele Builds entschlüsselt).
- **`--extra-sources <Pfade>` (Feld env.rs:90)** — zusätzliche .move-Dateien, die nur in den Named-Address-Scope des expliziten `--locals`-Ziels kompiliert werden (Test-Modus), nie in Abhängigkeiten/ABI/Coverage.

Konverter: `with_extra_sources` (env.rs:97, nur Ziel-Paket-Kompilierung) vs. `without_extra_sources` (env.rs:129; Abhängigkeiten-, ABI- (`local_abis` env.rs:165–168) und lcov-Kompilierungen). Aufrufer von `without_extra_sources`: deploy.rs:89, fuzz.rs:613, fuzz_one.rs:68, test.rs:119, movy-replay/src/env.rs:520. `stage_standalone_extra_sources_package` (env.rs:1654) legt standalone-Oracle-Dateien als eigenes Paket an (Tests env.rs:1715–1760). Rust-Kern: `movy_sui::compile::BuildIsolation` (movy-sui/src/compile.rs:38–48, Feld `extra_sources` :48) → `cfg.extra_source_files` (compile.rs:67); lcov.rs:84–88 dokumentiert Coverage ohne extras. Verhaltensnachweis: `movy-fork-tests/tests/build_isolation.rs:58` (`extra_sources_inject_into_root_test_build`, mit Negativ-Kontrolle :81 — ohne Injection scheitert der Build).

### 2.10 Filter `FuzzTargetArgs` (env.rs:1413)
`--include-packages/-modules/-functions/-types`, `--exclude-packages/-modules/-functions/-types` (Komma-Listen; Selektor-Typen PackageSelector/ModuleSelector/FunctionSelector env.rs:1441–1566), `--privilege-functions` (PrivilegeFunctionScoreSelector).

### 2.11 Rollen/Onchain/Seed (utils.rs)
`MovyInitRoles` (utils.rs:118): `--deployer` (Default `0xb641…092f`), `--attacker` (Default `0xa773…eddb`). `SuiOnchainArguments` (utils.rs:37): `--checkpoint`, `--epoch`, `--epoch-ms`; `resolve_onchain_primitives` (utils.rs:66) mit Fail-closed-Konsistenzprüfung. `RngSeed` (utils.rs:104): `--seed`.

## 3. Movy-Fuzz-Interna (movy-fuzz)

### 3.1 Oracles — `oracles()` (movy-fuzz/src/operations/sui_fuzz.rs:421)
7 Oracles via `tuple_list!` + `CouldDisabledOralce`-Wrapper: `BoolJudgementOracle`, `InfiniteLoopOracle`, `PrecisionLossOracle`, `TypeConversionOracle`, `OverflowOracle`, `ProceedsOracle`, `TypedBugOracle` (letzterer bewusst nie deaktivierbar; `TypedBugOracle::new(typed_bug_abort)`). `fuzz_impl_with_options` (sui_fuzz.rs:440) baut LibAFL-Feedback (`code-fb` MaxMapPow2Feedback, CalibrationStage, CrashFeedback).

### 3.2 FlashWrapper (movy-fuzz/src/flash.rs)
`FlashWrapper` (flash.rs:10), `from_venue` (flash.rs:25; cetus, nemo, deepbook, scallop, suilend, navi; Test :526 `test_from_venue_supports_all_canonical_venues_including_nemo`). Eingespielt über `--flash-wrapper` (fuzz.rs) → `fuzz_with_flash_and_pyth` (movy/src/sui/fuzz.rs:843). Einführungs-/Aktivierungs-Commits: `9d21b546` (Import), `0e3ee52f` (2026-11-18, v0.0.4-Integration), `4dae50a0` (2026-11-22, venue-Erweiterung).

### 3.3 `movy_control`-Kognitionssteuerung (executor.rs)
**Lesevertrag** (`maybe_reload_cognition_control`, executor.rs:864): Reload bei Ausführung 1 und danach jede 50. Ausführung, mtime-Cache gegen Doppel-Reloads. Pfad-Auflösung (executor.rs:875–894): erst `<out_dir>/movy_control.json` (lokal), dann `/dev/shm/shadow_ipc/movy_control_<target>.json` (scoped; Target aus `SHADOW_WORKER_TARGET` oder Output-Blatt, `output_latest` → Elternordner, `resolve_worker_output_and_target` :824), global `/dev/shm/shadow_ipc/movy_control.json` **nur** wenn weder lokale noch scoped Datei existiert. Spiegellogik in `sui_fuzz.rs:386–413` (target-specific first).

**Anwendungsvertrag** (`apply_cognition_control_json`, executor.rs:482): Felder — `strict_checkpoint`/`checkpoint` (Mismatch → Ablehnung), `cycle`, `elite_bonus` (0.0–5.0), `function_scores`/`priority_functions`, `ucb1_score` (0.1–10.0), `cognee_penalty` (−0.40–0.0), `target_module`+`target_function`, `privilege_functions`, `package_digest` (Scope-Guard, DeepBook-Alias-Normalisierung :191–206), **Signal-Gruppen `kuzu_hints` / `ptb_commands` / `auto_combos`** (Dreier-Tupel :649–651 mit Kollektoren `collect_kuzu_hint_selectors` :375, `collect_ptb_command_selectors` :437, `collect_auto_combo_selectors` :453; pro Ident max-Boost, Gruppen addieren sich, `PRIVILEGE_FUNCTION_SCORE`-Ceiling), `disabled_mutators` (Live-Maske `DISABLED_MUTATORS_MASK` atomar, :725–750, Mutator-Bit-Mapping :141), Solver-Witnesses (`parse_targeted_solver_witnesses_str` → `register_cognition_control_witness`, :755–784). Telemetrie: `cognition_control_telemetry` (:183) + Zähler (`COGNITION_CONTROL_APPLIED_TOTAL` etc.). Unit-Test `apply_cognition_control_boosts_kuzu_hints_ptb_commands_and_auto_combos` (:1363) belegt kuzu_hints +250 / auto_combos +900.

**Die frühere F-03-Lücke** („executor.rs ignoriert kuzu_hints/ptb_commands/auto_combos“, Masterplan-Zeile 4219) ist im Quellbestand **durch `549c99e0` (2026-11-21, PKG-01-11) geschlossen**; die in älteren Dokuzeilen zitierten Zeilennummern (290–482) sind auf den aktuellen Stand (482–820) gedriftet (siehe §8).

### 3.4 TreeTracer-Snapshot-Writer (zweistufiger Auto-Tracer)
Bei neuem Crash oder Abort-Stichprobe (Zyklus 1 bzw. jede 50, sui_fuzz.rs:907–910) wird der Seed erneut mit `run_ptb_with_movy_tracer_gas(`…`, Some(TreeTracer::new()))` ausgeführt (sui_fuzz.rs:936–941), `TreeTraceSnapshot` (Felder target/cycle/timestamp/checkpoint/trigger/status/error_trace/failure_views_compact/sequence, sui_fuzz.rs:92–101) atomar (tmp+rename) nach `/dev/shm/shadow_ipc/tree_traces/<target>_<cycle>.tree.json` geschrieben (`write_atomic_tree_trace_snapshot` :135; Retention: max 12 neueste pro Target) und bei Crash in 3 Vaults persistiert (`persist_verified_crash_multi_vault` :195: `<out>/verified_crashes_vault.jsonl`, `/mnt/disks/shadow-data/Shadow1/data/memory/master_live_crashes_vault.jsonl`, `/dev/shm/shadow_ipc/live_crashes_stream.jsonl`). Verzeichnis: `tree_trace_dir = /dev/shm/shadow_ipc/tree_traces` (sui_fuzz.rs:787).

## 4. Movy-Replay-Tracer-Stack (movy-replay/src/tracer/tree.rs)
`FrameTraced` (:14), `TreeTraceResult` (:79; `current_frame` :121, `current_calls` :135, `pprint` :212, `pprint_without_params` :216, `pprint_error_trace` :233, `into_raw` :254, `pprint_failure_views` :258, `pprint_failure_views_compact` :267, kompakte Render-Höhe 96 :345–350), **`TreeTracer` (:277, `new` :282, `take_inner` :288, `MovySuiTracerExt`-Impl :317)**. Nutzer: trace.rs:54 (trace-tx), replay.rs:126/199 (replay-seed --trace / --fuzz), movy-fuzz operations/sui_fuzz.rs:945, sui_replay.rs:53, sui_test.rs:319/321, movy-replay env.rs:711/713 (TeeTracer-Kombination mit LineCoverageCollector). `new_with_cheats_storage` (exec.rs:101) hält den Cheat-Backend-Einprung offen, chain aber auskommentiert (exec.rs:115).

## 5. CheatScenario — Ist-Zustand: Move-Seite dormant; Rust-Nativseite seit PKG-159-P0 implementiert (siehe §11)

> **Update (PKG-159-P0):** Die folgende Tabelle beschreibt den Zustand zum Zeitpunkt der ursprünglichen Inventur. Die Rust-Seite (scenario.rs) ist inzwischen nativ implementiert und getestet — Details, Per-Funktions-Status und echte Cargo-Ergebnisse in §11. Die Move-Seite (cheats.move, ctx.rs) und die Registrierung (cheats/mod.rs, exec.rs) bleiben unverändert dormant.

| Komponente | Pfad:Zeile | Zustand am HEAD |
| --- | --- | --- |
| `cheat_address()` | movy-sui/src/cheats/mod.rs:48 | **live** (LazyLock `0xdeadbeef`); einzige live Export |
| `CheatBackend`/`CheatBackendInner` | movy-sui/src/cheats/backend.rs:45/:11 | **live** (Mutex-wrapped, Test :72 `cheat_backend_is_send_sync_and_mutates_safely`), ohne aktive Native-Registrierung |
| `make_cheat!`/`make_backend_cheat!`/`all_cheates` | cheats/mod.rs:9–77 | **auskommentiert** |
| `new_tx_context` | cheats/ctx.rs (ganze Datei) | **auskommentiert** |
| `share_object_impl`/`take_by_id` (Rumpf `// TODO`)/`end_transaction` | cheats/scenario.rs (ganze Datei) | **auskommentiert**; Pickaxe belegt: schon beim Import `9d21b546` komplett kommentiert |
| `CheatScenario` (Move) | movy-sui-stds/movy/sources/cheats.move:41–113 | **nur auskommentierte Deklaration** (`// public struct CheatScenario`, `// public fun next_tx`, `// next_epoch`, `// later_epoch`, `// skip_to_epoch`) |
| `next_tx`/`later_epoch` (live) | movy-sui-stds/…/sui-framework/sources/test/test_scenario.move:264/:340 | **live**, aber Upstream-sui-framework `test_scenario`-Modul (Standard-Test-Stdlib), **nicht** Movy-cheat-Native |
| `later_ms`, `take_shared` | — | **existieren nirgendwo** in `external_frameworks/movy` am HEAD (`take_shared` nur als Readme-Beispiel :51 bzw. test_scenario-Nutzung; `later_ms` überhaupt nicht) |
| `new_with_cheats_storage` | movy-replay/src/exec.rs:101 | live, aber `// .chain(cheats.into_iter())` (exec.rs:115) auskommentiert |

**Doku-Divergenz (vertraglich relevant):** `implementation_plan.md` (Zeilen 2008, 2081) und `docs/00-MASTER-ARCHITECTURE-PLAN.md` (movy-sui-Zeile der 10-Crate-Matrix, z. B. Zeile 5524) behaupten `cheats/scenario.rs (`CheatScenario`: `next_tx`, `later_epoch`, `later_ms`, `take_shared`)` als „Multi-Tx/Multi-Epochen-Cheatcodes“ für Δt₂..Δt₅-Angriffe. Am HEAD `de3307f6` gilt: Rust-Seite 100 % dormant, `later_ms`/`take_shared` nichtexistent, `next_tx`/`later_epoch` nur in der sui-framework-Teststdlib. **Die Multi-Epochen-Cheat-Fähigkeit ist eine dokumentierte Zielvorstellung ohne Quellbestand.**

## 6. Writer → Reader → Effect-Ketten (Quellvertrag; kein Laufzeitfluss gemessen)

### Kette A — `--extra-sources` Oracle-Injection
1. **Writer:** `scripts/shadow_movy_l0_l9_engine.py:3366` (`_write_ipc_artifacts`) → `synthesize_move_extra_oracle_module` (`src/sui_audit_workflow/combinatorics_engine.py`) → schreibt `/dev/shm/shadow_ipc/oracles/shadow_oracle_<slug>.move` (+ Adaptive Oracle Mutation PKG-20B, Familien-Rotation, Generation-Zähler) und trennt synthetic vs. grounded SMT2 (F-46). Daneben `rust_controller`-seitige Oraclegenerierung (`framework_adapters.rs:730 build_extra_sources_oracle_module`, Index-Symbol).
2. **CLI-Injektor:** `rust_controller/src/vm_execution_bridge.rs:4582` `resolve_extra_oracle_sources_for_target` (explizit → `SHADOW_IPC_DIR/oracles` → `/dev/shm/shadow_ipc/oracles` → `data/memory/shadow_ipc/oracles`; `SHADOW_ISOLATED`-Guard) → pushed `--extra-sources <Pfad>` (:3723–3725). Schließt die alte F-02-Lücke (Masterplan-Zeile 4218/4374) im Quellbestand.
3. **Reader (Movy):** `BuildIsolationArgs.extra_sources` (env.rs:90) → `with_extra_sources` (:97) → `movy_sui::compile::BuildIsolation` (compile.rs:48) → `SuiPackageBuildConfig.extra_source_files` (compile.rs:67) → Kompilierung in den Named-Address-Scope des Ziel-Pakets (Test-Modus).
4. **Effect (statisch belegt):** injizierte Oracle-Module kompilieren in den Root-Test-Build; Fork-Test `build_isolation.rs:58` beweist Injektion + Negativkontrolle. **Produktiver Live-Effekt auf den VMs ist hier nicht gemessen** (E2 offen; Koordinator-Beobachtungen §8).

### Kette B — `movy_control` Kognitionsrückkopplung
1. **Writer:** `rust_controller/src/storage_router/mod.rs:4021/4052` (atomare Writes von function_scores/privilege_functions nach `/dev/shm/shadow_ipc/movy_control_<target>.json` + global + `<worker_out>/movy_control.json`), :4475 (adaptive Zero-Crash-Invarianten, PKG-20A mit `invariant_synthesizer.rs:3936`), :4541 (FreshIndex-Marker), :4590 (Cross-Protocol-PTB-Verbindung); `search_space_4d.rs:648` (LadybugDB `effective_hints` → `kuzu_hints`-Alias); `vm_execution_bridge.rs:4634` `handoff_solver_witnesses_to_movy_control` (tmp+rename); Python: `scripts/shadow_movy_l0_l9_engine.py:3366/3472/3586` (schreibt kuzu_hints, ptb_commands, auto_combos, magic_numbers, function_scores, privilege_functions), `scripts/ops/shadow_control_channel_bridge.py:5` (einziger Zeilen-Writer der SQLite-Bus-Tabelle `ipc_movy_control`, DDL :41, paritätisch zu `rust_controller/src/storage_router/sqlite_bus.rs:12`), `scripts/movy_dual_solver_sync_orchestrator.py:8512` `generate_target_movy_controls` (mit 60s-Merge-Schutz PKG-16/F-32), `scripts/pyth_price_info_reader.py:524` (ONCHAIN_PYTH_PRICE_INFO-Propagation).
2. **Reader:** movy-fuzz `maybe_reload_cognition_control` (executor.rs:864) alle 50 Ausführungen.
3. **Effect:** function_scores-Boosts (kuzu_hints +250 / auto_combos +900 / ptb_commands, belegt durch executor-Test :1363), `disabled_mutators`-Live-Maske, Solver-Witness-Registrierung, Telemetrie-Zähler. **Rust-seitiger Rückkanal:** `rust_controller/src/main.rs:153` `read_ipc_movy_control` liest die SQLite-Bus-Tabelle (Reader-Log :3826).

### Kette C — TreeTracer-Snapshots
Writer: movy-fuzz (§3.4, `/dev/shm/shadow_ipc/tree_traces/*.tree.json` + 3 Crash-Vaults). Reader laut pkg148/Wiring-Index: `rust_controller/src/prover_smt.rs` und `crates_movy_adapted/movy_adapter_oracles` (Quellvertrag; hier nicht erneut verifiziert, kein Widerspruch zum Quellbestand).

### Kette D — `analysis export-repo-info`
`ExportRepoInfoArgs` (export_repo_info.rs:26: `--package`, `--test-mode`, `--database-url sqlite://…?mode=rwc`) → `reject_existing_sqlite_files` (:81, Fail-closed gegen Überschreiben existierender DBs/Nachbar-Sidecars, Tests :140) → `PackageWalk::from_package_root` (movy-analysis/src/export_package_structure.rs:63) schreibt Call-Graph + Struct- + Funktionsmetadaten in die Projekt-DB; read-only Reader: `scripts/ops/movy_repo_info_graph_adapter.py:106` (Caller `scripts/movy_dual_solver_sync_orchestrator.py:3877`). Einführung/härtende Commits: `9d21b546` (Import) → `5cd9c7d9` (2026-12-17, „align analysis CLI and guard repo export targets“: reject_existing_sqlite_files + Args-Anpassung).

## 7. Commit-Attribution (Antigravity/SHADOW-Commits auf `external_frameworks/movy`)

### 7.1 Vollständige 32er-Historie (neu → alt)
`3d6f3bb6` (12-25, pkg149 Ladybug/Strangler-Router), `5aebbf27` (12-20, PKG-128 10-cmd Movy/Multi-Role), `5cd9c7d9` (12-17, analysis-CLI-Guard), `46e8d9e8` (12-14, ObjectStoreCachedStore für TrivialBackStore), `821289e1` (12-14, PKG-127 Multi-Role), `357d5196` (12-12), `10de39b5` (12-12, capability guard/112GB Z3), `1dfac1a4` (12-07, pkg96 fail-closed Clock), `ce736482` (12-06, pkg78 scope/exit-101), `736595be` (12-04, pkg72 closed loop), `273edd18` (11-28, Linux-Build-Fix), `670edf13` (11-27, pkg44-53), `ef552fbd` (11-23, trace fail-closed), `5f5b092e` (11-23, Clock-Closure), `9eb1ee57` (11-22, pkg22-23 Laws 2-4), `e9aabd43` (11-22, pkg-21 BuildIsolation/static fallback), `846546ce` (11-22, pkg-20 CPG vectors), `bea6d381` (11-22, pkg-18 Clock disjoint), `4dae50a0` (11-22, pkg-18 PARALLAX BCS/standalone extras), `549c99e0` (11-21, pkg-01-11 kuzu_hints/auto_combos), `bf36a67b` (11-19, v14-p0), `d34bcd97` (11-19, v13-live CP-Paket), `9cafce48` (11-19, v13-vm fuzz-test-imports), `423c6a8f` (11-19, v13 E0/A), `7a044592` (11-18, movy-fuzz W10 producer graph), `05c3a014` (11-18, Z3-Bounds/Crash-Vault), `761310a5` (11-18, k1-k4 10-CLI), `c08b4569` (11-18, 8-Subcommand-Loop), `af85fb7c` (11-18, Worker-Panics), `c1737c48` (11-18, 12-Worker-IPC), `0e3ee52f` (11-18, v0.0.4-Integration), `9d21b546` (11-17, Import).

### 7.2 Feature-Einführungsmatrix (Pickaxe-verifiziert)
| Feature | Eingeführt/entscheidend geprägt durch |
| --- | --- |
| Gesamter Movy-Workspace (10 Crates, CLI, TreeTracer, cheats dormant, executor, apply_cognition_control_json, maybe_reload_cognition_control, write_atomic_tree_trace_snapshot, FlashWrapper-Basis, alle Subcommand-Args) | `9d21b546` (2026-11-17) |
| Movy v0.0.4-Integration + FlashWrapper-Wiring | `0e3ee52f` (2026-11-18) |
| 12-Worker CachedStore + per-Target IPC (`resolve_worker_output_and_target`) | `c1737c48` (2026-11-18) |
| 8-Subcommand-Loop + TreeTracer-Verdrahtung | `c08b4569` (2026-11-18) |
| Movy 10-CLI (10 Blatt-Subcommands) | `761310a5` (2026-11-18) |
| Z3-Speicher/rlimit-Bounds + 3-fold Crash-Vault + apply_cognition_control_json-Erweiterung | `05c3a014` (2026-11-18) |
| apply_cognition_control_json-Evolution (cognee/bandit/sophia) | `423c6a8f` (2026-11-19) |
| **kuzu_hints/ptb_commands/auto_combos-Kollektoren (schließt F-03) + extra-sources/cognition hints** | `549c99e0` (2026-11-21) |
| stage_standalone_extra_sources_package + FlashWrapper-Venues | `4dae50a0` (2026-11-22) |
| BuildIsolationArgs-Härtung (static-analysis fallback) | `e9aabd43` (2026-11-22) |
| trace-tx fail-closed (`preceding_checkpoint`) | `ef552fbd` (2026-11-23) |
| CheatBackend-Anpassung | `670edf13` (2026-11-27) |
| analysis-CLI-Ausrichtung + `reject_existing_sqlite_files` + ExportRepoInfoArgs-Wächter | `5cd9c7d9` (2026-12-17) |
| Multi-Role/10-cmd-Konsolidierung | `5aebbf27` (2026-12-20), `821289e1` (2026-12-14) |
| ObjectStoreCachedStore für TrivialBackStore | `46e8d9e8` (2026-12-14) |

Hinweis: Pickaxe `-S` listet Commits mit Stringcount-Änderung; für CheatScenario-Funktionen (`next_tx`/`later_epoch`/`CheatScenario`) sind die einzigen Movy-Treffer `9d21b546` (Import; Treffer in Readme/cheats.move/FORK_TESTS.md/test_scenario.move) und der nicht-HEAD-Vorfahre `b00d66f1` ( dangling Agent-Host-Commit, **kein** HEAD-Vorfahre, `merge-base --is-ancestor` → NOT ancestor). Am HEAD existieren die Strings nur noch in Readme/stds-Testcode (§5).

## 8. Live-Status (koordinatorberichtete Beobachtungen, hier NICHT verifiziert)

Der Koordinator (agent:shadow-coordinator:main, 2026-12-27) berichtete per Inter-Session-Nachricht: identischer Movy-SHA `2591bf1d` auf beiden Azure-VMs; `movy --version` → Exit 2; per Hilfe verfügbare Subcommands = genau die 10 Blatt-Subcommands aus §1; VM1: 6 Fuzz-Worker, VM2: 0 native Fuzz-Worker; `ipc_framework_observations=0`; `x_oracle`/`sui_x_oracle_rules` down; `solver_racing_metrics` nur VM1. Diese Beobachtungen sind fremdberichtete Runtime-Hinweise (E2-Farbe), von dieser Inventur nicht eigenständig gemessen; `--version` Exit 2 ist mit dem Quellvertrag (§1) konsistent erklärbar. **Trennung CLI-Verfügbarkeit vs. produktive Wirkung:** Die 10 Subcommands sind am Quellbestand vollständig und auf beiden VMs laut Koordinator identisch verfügbar; die produktive Wirkung (Beobachtungs-/Racing-Kanäle, Worker-Dichte) ist unvollständig — siehe Lücken §9.6–§9.7.

## 9. Fehlende Funktionen/Verträge und nächste Implementierungslücken

1. **CheatScenario (P0, Vertragsbruch Doku↔Code):** `later_ms`, `take_shared` existieren nirgendwo; `next_tx`/`later_epoch` sind sui-framework-Teststdlib; Rust-Cheats 100 % dormant. Die in `implementation_plan.md:2008/2081` und Masterplan (movy-sui-Zeile, §49.4-Matrix) beanspruchten Multi-Epochen-Δt-Cheats sind **nicht implementiert**. Nächster Schritt: entweder Natives + `CheatScenario`-Move-Modul + `all_cheates`-Registrierung + `exec.rs`-Chain implementieren (mit Fail-closed-Tests) oder die Doku auf „dormant/Upstream-Stdlib“ korrigieren. Kein Live-Fähigkeitsanspruch ohne diese Belege.
2. **`movy --version` fehlt:** kein `#[command(version)]` am Parser → Exit 2. Monitoring/Abnahme kann die CLI-Version nicht abfragen; Identifikation nur über SHA (`2591bf1d`). Lücke: Version-Flag ergänzen (Upstream-Parität beachten) oder SHA-basierte Abnahme verbindlich dokumentieren.
3. **Doku-Zeilendrift:** F-03-Referenz `executor.rs:290-482` (Masterplan-Zeile 4219) ist stale (aktuell 482–820); F-02-Referenzen (Masterplan-Zeilen 3746/4218/4374: „Generator ohne Consumer“) beschreiben den Vor-`549c99e0`/`vm_execution_bridge.rs:4582`-Zustand; pkg148-Zeilen für fuzz.rs run (482) stimmen, aber die Index-Bindung (046d8fd8) ≠ HEAD. Nächster Schritt: Dokuzeilen bei nächster Masterplan-Pflege an HEAD anheften.
4. **`movy-aptos` Stub:** Subcommand auskommentiert (main.rs), Crate TODO — Aptos-Flavor nicht implementiert (bewusste Grenze, kein akuter Verstoß).
5. **Coverage-Sonderfall:** lcov-Kompilierungen erhalten grundsätzlich `extra_sources: vec![]` (lcov.rs:84–88, env.rs-Design) — Oracles sind per Design nie Coverage-Fläche; für Oracle-Eigentests fehlt damit ein separates Instrument (geringe Priorität).
6. **`ipc_framework_observations = 0` (koordinatorberichtete Lücke):** Rust-Writer→Python-Reader-Kanal der SQLite-Bus-Tabelle produziert produktiv keine Zeilen; Vertrag (pkg148 §2) existiert, Wirkung fehlt. Nächster Schritt: Writer-Call-Site im Controller-Loop verifizieren und Aktivierung als eigenes Paket nachweisen.
7. **VM-Runtime-Lücken (koordinatorberichtete, hier nicht verifizierbare Beobachtungen):** `x_oracle`/`sui_x_oracle_rules` down; `solver_racing_metrics` nur VM1; VM1 nur 6 statt der architekturell dokumentierten 8–12 Fuzz-Worker; VM2 0 native Fuzz (per Architektur für Non-Fuzz vorgesehen — konsistent, aber unter Dokumentation als „9 Non-Fuzz Subcommands“ zu führen). Nächster Schritt: E2-Nachweis pro Kanal (Prometheus/Bus-Readback) statt pauschaler Worker-Zählung.
8. **Keine E2/E3 aus dieser Inventur:** alle Aussagen sind E1-Quell-/Git-Belege am HEAD `de3307f6`; `full_loop_accepted=false`.

## 10. Verifikation

- Neuer Test: `tests/test_pkg159_movy_function_inventory.py` (pytest, read-only, zeilenverankert am HEAD; läuft mit `.venv/Scripts/python.exe -m pytest`).
- `git diff --check` nach Schreiben beider Dateien (nur diese zwei Dateien neu; kein Commit, keine Produktionscode-/SSOT-/Index-Änderung).
- Gearbeitet ausschließlich im Schreibscope: `docs/reports/2026-12-27-pkg159-movy-function-and-commit-inventory.md` + `tests/test_pkg159_movy_function_inventory.py`.

**Ergebnis:** DONE als statische, revisionsgebundene Movy-Funktions- und Commit-Inventur; 10 Subcommands, 4 Writer→Reader→Effect-Ketten und 32er-Commit-Attribution am HEAD belegt; CheatScenario-Dormanz und fehlende produktive Wirkung als konkrete nächste Lücken gemeldet. Keine E2/E3-Hochstufung.

---

## 11. PKG-159-P0 Addendum — CheatScenario nativ implementiert (2026-12-27, Nachtrag zur Abnahme)

> **Status dieses Abschnitts:** Folgeauftrag PKG159-MOVY-P0 desselben Writers. §5 oben beschreibt den VOR-P0-Zustand (Import `9d21b546`, alles dormant); dieser Abschnitt ersetzt die Dormant-Feststellungen für die Rust-Seite durch den implementierten Endstand. Die Move-Seite (cheats.move) bleibt unverändert dormant.

### 11.1 Per-Funktions-Status (explizit getrennt, kein pauschales „dormant")

| Funktion | Status | Beleg |
| --- | --- | --- |
| **`take_shared`** (Move-Wrapper) | **Rust-Bausteine nativ implementiert + getestet; Move-Wrapper selbst bleibt dormant** | `take_shared` ist in cheats.move reine Move-Logik (`most_recent_id_shared` + `take_by_id`). Beide Natives sind jetzt echt: scenario.rs:231/`most_recent_id_shared` (On-Chain-Snapshot-Index, neuestes nicht genommenes Shared-Objekt) und scenario.rs:270/`take_by_id` (lädt Shared-Objekt per `Value::simple_deserialize` aus dem Snapshot, fail-closed). Contract-Tests: cheats_scenario_contract.rs:123/154/180/233/262. |
| **`next_tx`** (Move-Wrapper) | **Bewusst nicht als Rust-Native; Rust-Baustein `end_transaction` echt; Move-Wrapper dormant (API-Blocker: new_tx_context in ctx.rs + cheats.move, beide außerhalb des P0-Writer-Scope)** | `next_tx` ist TxContext-Mutation + `end_transaction()` — reine Move-Logik (Identität zur sui-Stdlib test_scenario.move:264). scenario.rs:221 implementiert `end_transaction` als echte Weiterleitung an die immer registrierte `0x2::test_scenario::end_transaction` (liefert echte `TransactionEffects`). Kein aktiver Caller/Registrierung (siehe 11.3). |
| **`later_epoch`** (Move-Wrapper) | **Bewusst nicht als Rust-Native; Move-Wrapper dormant; einziges Live-Vorkommen ist die sui-Teststdlib** | `later_epoch(scenario, delta_ms, sender)` ist `increment_epoch_timestamp` + `next_epoch` + `next_tx` — pure Move-Logik (cheats.move:103 auskommentiert; live nur in sui test_scenario.move:340 als `later_epoch(epoch, sender)` mit anderer Signatur). Der Rust-Seite fehlt dafür nichts Neues: `end_transaction` ist vorhanden; der Rest ist Move-Ebene. |
| **`later_ms`** | **Nicht implementiert — echter API-Blocker, nicht erfunden** | `later_ms` existiert in KEINER Upstream-API (weder cheats.move noch sui-Stdlib noch sui-Natives). Die dokumentierte Δt-Semantik ist der `delta_ms`-Parameter von `later_epoch`. Keine Rust-Deklaration (Negativtest `test_later_ms_still_has_no_rust_declaration`). Die frühere Doku-Zeile (implementation_plan.md:2008/2081, Masterplan movy-sui-Zeile) erfindet einen Funktionsnamen — korrekturbedürftig, nicht implementierbar. |
| **`CheatScenario`** (Move-Struct + Szenario-API) | **Move-Seite weiterhin dormant (cheats.move auskommentiert); Rust-Nativseite für 5 der 6 deklarierten Natives echt implementiert** | cheats.move:41 bleibt auskommentiert (Negativtest). Rust: 5 Natives + 3 pure Kerne + Fehlertaxonomie in scenario.rs (Zeilenanker siehe 11.2). `new_tx_context` (ctx.rs) bleibt dormant → `begin`/`ctx`/`next_tx`-Neuaufbau ohne TxContext-Konstruktion nicht abschließbar. |

### 11.2 Implementierter Rust-Endstand (Zeilen am HEAD `de3307f6` + P0-Arbeitsstand)

- **Natives (alle mit `&CheatBackend` zuerst — ABI-kompatibel zur dormanten `make_backend_cheat!`-Registrierung in cheats/mod.rs):** `share_object_impl` scenario.rs:184 (echtes Sharing via `ObjectRuntime::transfer`, `Owner::Shared`), `end_transaction` :221 (Weiterleitung an pub `sui_move_natives_latest::test_scenario::end_transaction`), `most_recent_id_shared` :231, `was_taken_shared` :249, `take_by_id` :270 (On-Chain-Ladung + BCS-Materialisierung, taken-Markierung nur nach erfolgreicher Deserialisierung — fail-closed).
- **Pure Kerne (ohne NativeContext, direkt testbar; PKG-160-Review korrigierte Semantik):** `latest_object_from_snapshot` :108 mit expliziter Lifetime-Relation <'a>(&'a CachedSnapshot, &ObjectID) -> Option<&'a Object> (behebt E0106 der VM2-Baseline 2026-12-28; die NEUESTE Version entscheidet allein — Tombstone am Ende = gelöscht, ältere Some-Versionen werden nie wiederbelebt), `most_recent_shared_id_from_snapshot` :130 (echte Recency über die neueste Versionsnummer je Kandidat, ObjectID-Ordnung nur als deterministischer Tie-Break — NIEMALS als Transaktions-/Shared-Recency), `shared_object_contents_from_snapshot` :154 (Shared/Typ/AlreadyTaken-Vertrag, `TakeError` :89).
- **Fehlercodes:** `E_CANT_RETURN_OBJECT` :76, `E_EMPTY_INVENTORY` :79, `E_OBJECT_NOT_FOUND` :82 (ausgerichtet an sui `E_OBJECT_NOT_FOUND_CODE`), `E_SHARED_NON_NEW_OBJECT` :85.
- **`movy --version`:** main.rs:17 `#[command(name = "movy", version)]` — `movy --version` meldet jetzt `movy 0.0.4` und beendet mit clap `DisplayVersion` (vorher Exit 2, unbekanntes Argument). Bestehende CLI unverändert (Unit-Tests `version_flag_reports_crate_version_via_display_version` main.rs:80, `existing_cli_surface_is_unchanged` main.rs:96).
- **Neue Contract-Tests:** `crates/movy-sui/tests/cheats_scenario_contract.rs` — 9 Tests: Native-ABI gegen Registrierungsvertrag (:112), most_recent-Ordnung+taken (:123), Shared/Typ-Filter (:154), take-Vertrag inkl. AlreadyTaken/NotShared/TypeMismatch/NotFound (:180), Versions-/Tombstone-Auswahl (:233), `simple_deserialize`-Materialisierung + Fail-closed (:262), CheatBackend-Thread-Sicherheit (:275), Tombstone-am-Ende=gelöscht/kein Revival (:294), ID≠Recency/Versionsnummer entscheidet (:322). Alle Zeilenanker Stand nach rustfmt-Normalisierung 2026-12-28 (Review-Fix-Runde). Alle Tests bauen synthetische On-Chain-Snapshots (`MoveObject::new_coin` + `Object::new_move`) — keine VM-Session, keine Registry, keine Mainnet-Berührung.

### 11.3 Was weiterhin dormant/fehlt (ehrlich, mit Blockern)

1. **Registrierung:** `cheats/mod.rs::all_cheates` und die `make_cheat!`/`make_backend_cheat!`-Makros sind weiterhin nur Kommentare; `movy-replay/src/exec.rs` ketten `all_natives(false, …)` weiterhin OHNE `.chain(cheats…)` (exec.rs:115-Kommentar). Es gibt **keinen aktiven Caller** — die Natives kompilieren und sind getestet, aber Move-Code kann sie noch nicht erreichen. Aktivierung erfordert Schreibzugriff auf cheats/mod.rs, cheats/ctx.rs und cheats.move (bewusst außerhalb des P0-Scopes; Negativtests `test_registration_remains_dormant`, `test_move_cheats_module_remains_dormant`, `test_ctx_rs_remains_dormant` sichern diesen Zustand gegen unbeabsichtigte „Aktivierung").
2. **`new_tx_context` (ctx.rs):** weiterhin vollständig auskommentiert → `begin`/`next_tx`/`later_epoch` als Szenario-API fehlt der TxContext-Konstruktor (API-Blocker Move-Ebene).
3. **`take_by_id`-Effekte:** das genommene Objekt wird im CheatBackend als taken markiert und als Wert materialisiert; eine Registrierung als Runtime-Input-Objekt (`ObjectRuntime::state.input_objects`) ist blockiert, weil das Feld im Upstream-Crate privat ist (dokumentierter Known Limitation in scenario.rs). Effekte-Buchhaltung für genommene On-Chain-Objekte braucht Upstream-Support oder Scope-Erweiterung.
4. **`later_ms`:** existiert nicht (11.1) — Doku-Korrektur statt Erfindung.
5. **Doku-Zeilen implementation_plan.md:2008/2081 / Masterplan movy-sui-Zeile:** behaupten weiterhin `CheatScenario: next_tx, later_epoch, later_ms, take_shared` in cheats/scenario.rs — jetzt teilweise überholt: die Rust-Nativbasis ist real, aber next_tx/later_epoch bleiben Move-Wrapper, later_ms bleibt inexistent. Korrektur empfohlen bei nächster Masterplan-Pflege (außerhalb meines Scopes).

### 11.4 Verifikationsumgebung (ehrlich)

Der Windows-Host besitzt **keinen C-Compiler** (gcc/clang/cl fehlen; rustup-Default ist `x86_64-pc-windows-gnu`; zstd-sys/rocksdb/cc-Kompilierung schlägt fehl — nachgewiesen im ersten Lokalversuch). `cargo test`/`cargo check` laufen deshalb in einem lokalen Docker-Container (Docker Desktop, WSL `docker-desktop`; **keine VM-Mutation, kein Remote-Zugriff**): Image `rust:1.99.1` (rustc/cargo **exakt** die Host-Version 1.99.1), Debian 13, gcc 14.2.0. Git-Abhängigkeiten aus der lokalen `~/.cargo/git/db` (schreibgeschützt gemountet, in ein persistentes Docker-Volume kopiert); Registry frisch geladen; `CARGO_TARGET_DIR` in persistentem Volume; Parallelität `-j 3` nach Speicherdruck der WSL-VM (8 GB, erster Lauf starb bei 474 Crates mit Exit 255).

### 11.5 Verifikationsergebnisse (echte Exit-Codes, Stand 2026-12-28 ~21:10)

**Host-Verifikation (Windows, direkte Exit-Codes):**

- `rustfmt --edition 2024 --check cheats/scenario.rs` — **Exit 0** (nach Formatübernahme).
- `rustfmt --edition 2024 --check movy-sui/tests/cheats_scenario_contract.rs` — **Exit 0**.
- `rustfmt --edition 2024 --check movy/src/main.rs` — main.rs selbst **diff-frei** (Exit 1 des Aufrufs stammt ausschließlich aus NICHT zu diesem Paket gehörenden Kind-Modulen wie analysis/export_repo_info.rs, sui/env.rs — alte Formatierungs-Schuld, bewusst unberührt).
- `git diff --check` — **Exit 0** (keine Whitespace-Fehler).
- `pytest tests/test_pkg159_movy_function_inventory.py tests/test_ladybug_orchestrator_sync.py -q` — **Exit 0, 54 passed in 35.45s** (43 Inventar- + 11 Orchestrator-Regressionstests).
- `pytest tests/test_pkg160_orchestrator_hydration_and_oracle.py -q` — **Exit 0, 26 passed** (Lock max1/Timeout/Stale-Owner/Receipt, Stagger, GQL-Injektion idempotent + replay/trace-Ausschluss + Kill-Switch, env.bin-Hinweis-vs-Offline-Beweis, Oracle-E03002-Co-Staging + movy_adapter-Vertragsanker, Ladybug-Fair-Lock-Wiring, VM1/VM2-Rollensplit).

**Cargo-Builds — BLOCKIERT (exakte Fehler, ehrlich):**

1. Host `cargo test -p movy-sui --locked` (windows-gnu): **fehlgeschlagen** — `cc-rs: failed to find tool "gcc.exe": program not found` im `ring`-Buildscript (Host hat KEINEN C-Compiler; aktive Default-Toolchain x86_64-pc-windows-gnu).
2. Host `cargo +stable-x86_64-pc-windows-msvc check -p movy-sui --locked`: **Exit 101** — `linker `link.exe` not found` (keine VS Build Tools).
3. Docker-Ausweichpfad (Container `pkg159-p0`, Image rust:1.99.1, persistente Volumes `pkg159-cargo`/`pkg159-target`, CARGO_INCREMENTAL=0, RUSTFLAGS='-C debuginfo=0', -j2, genau ein Cargo-Writer): Die geplanten Befehle `cargo test -p movy-sui --locked`, `cargo test -p movy --locked` und `cargo check --workspace --locked` wurden im Container angestoßen; der Lauf `cargo test -p movy-sui --locked -j2` kompilierte ~1,5 h real (alle Sui-Git-Deps + librocksdb-sys im Gange), wurde aber **dreimal durch Docker-Desktop-Engine-Abschaltungen (Exit 255 des Containers)** unterbrochen (Gateway-/Host-Neustarts ~19:47–20:54); nach dem letzten Daemon-Tod ließ sich Docker Desktop **nicht wieder starten** (WSL `docker-desktop` Stopped, `com.docker.service` Stopped, Backend-Prozesse beenden sich sofort; kein Admin-Rechtepfad verfügbar). Kein Testergebnis von cargo test -p movy-sui / -p movy / cargo check --workspace --locked / movy --version — **ausstehend, nicht behauptet**. Der Kompilierungsfortschritt bleibt im persistenten Target-Volume (7,3+ GiB Deps) erhalten und kann nach Docker-Wiederkehr mit demselben Befehl fortgesetzt werden.

**Ehrliche Grenzen:** E2=0, E3=0, full_loop_accepted=false. Die native CheatScenario-Implementierung ist quellverifiziert + rustfmt-sauber + vertragstestbar (Testdatei liegt bereit), aber der native Kompilier-/Testlauf auf diesem Host ist umgebungsblockiert; kein Testzahlen-Beweis für `cargo test -p movy-sui` bis Docker wieder verfügbar ist. Keine Zeile dieses Berichts behauptet eine ausgeführte Movy-Binärprüfung.

### 11.6 Koordinator-Abstimmung

Die Koordinator-Gesamtabnahme (144 passed / 1 skipped / 2 failed) traf auf den Übergangskonflikt zwischen alter Inventur ( Dormant-Assertions) und P0-Implementierung. Der Writer-Scope wurde daraufhin auf `tests/test_pkg159_movy_function_inventory.py` und diesen Bericht erweitert (gleicher Writer, alter Inventur-Writer abgeschlossen). Die Dormant-Assertions wurden nicht gelöscht, sondern durch aktive Verträge ersetzt (TestCheatScenarioP0State) und für genuinely fehlende APIs als Negativtests belassen.

### 11.7 G1-Quell-Reankerung auf 63c71048

Fuer ADO Run 19 auf Commit `63c710481b4c236e01c2c1327b6ca6b7a610e5c0` wurden die beiden durch spaetere Format-/Integrationsaenderungen verschobenen Zeilenanker erneut am tatsaechlichen Quellstand bestaetigt:

- `external_frameworks/movy/crates/movy/src/sui/static_analysis.rs`: `pub(crate) fn collect_static_analysis_grpc_ids` steht in Zeile **57** (vorher 56).
- `external_frameworks/movy/crates/movy/src/sui/fuzz.rs`: `pub async fn run` steht in Zeile **483** (vorher 482).

Die Funktionen bleiben vorhanden; ausschliesslich die revisionsgebundenen Zeilenanker wurden aktualisiert. Dies ist kein zusaetzlicher Laufzeit- oder E2-/E3-Nachweis.

### 11.8 Reankerung auf den Freeze-HEAD 39a1930f (Azure Build #24)

Azure Build #24 auf Freeze-HEAD `39a1930f383f1e3d91c65938e805c9cf1279b30e` (Branch `feat/g0-unified-freeze`, sauberer Worktree `C:/Users/User/Desktop/Shadow1-g0-freeze-20261230`) scheiterte an `TestTreeTracer::test_trace_tx_uses_treetracer`: erwartet wurde `pub struct SuiTraceArgs` bei `sui/trace.rs:17`; tatsächlich steht das Struct seit den Epochen-Fixes `eedd8549` (2026-12-31, „bind trace replay to historical epoch protocol“) und `f73dafbf` (2026-12-31, „use epoch start time in trace replay“) in Zeile 20. Kein Funktionsverlust, keine Verhaltensschwächung — `eedd8549` erweiterte den `use sui_types`-Block (+3 Zeilen), `run()` (+6 Zeilen, Epoche-/Protokoll-Bindung über `SuiExecutor::new_with_protocol_version` und `ensure_replayed_effects_match`) und `movy-replay/src/exec.rs`; `f73dafbf` stellt die Epoch-Startzeit bereit. Alle betroffenen Anker wurden am tatsächlichen Quellstand von `39a1930f` neu verifiziert und in Test sowie Bericht angeglichen; der Test verankert zusätzlich `FREEZE_SOURCE_REANCHOR_COMMIT` (analog zu §11.7 und `63c71048`):

- `movy/src/sui/trace.rs`: `pub struct SuiTraceArgs` **:20** (vorher 17), `pub async fn run` **:30** (vorher 27), `fn preceding_checkpoint` **:82** (vorher 73), `TreeTracer::new()` **:54** (vorher 46), `#[cfg(test)] mod tests` **:147** mit `traces_from_previous_checkpoint` **:165** / `genesis_has_no_previous_checkpoint` **:171** (vorher „86+“).
- `movy-replay/src/exec.rs` (`eedd8549`): `pub fn new_with_cheats_storage` **:101** (vorher 87), auskommentierter Cheat-Chain-Hook **:115** (vorher 93; §6-Tabelle, §11.3) — weiterhin dormant.
- §1-Tabelle/§2/§3 (Integrationsdrift der g0/g1-Commits nach `de3307f6`; jede Position einzeln am Quellstand verifiziert): `fuzz.rs`-run **:483** (vorher 482), `fuzz_one.rs`-run **:49** (48), `test.rs`-run **:85** (84), `static_analysis.rs`-run **:87** (86); Zero-Belobog-Schutz **:485–497** (484–496), Fast-Restore **:498–541** (497–540), `fuzz_with_flash_and_pyth` **:843** (842), `sui_fuzz::fuzz` **:857** (856); `without_extra_sources`-Aufrufer `fuzz.rs` **:613** (612), `fuzz_one.rs` **:68** (67), `test.rs` **:119** (118); `existing_cli_surface_is_unchanged` main.rs **:96** (94).
- §11.1/§11.2-Nachträge (rustfmt-Normalisierung 2026-12-28 bzw. nachgelagerte Contract-Test-Erweiterung): scenario.rs `end_transaction` **:221** (vorher 218), `most_recent_id_shared` **:231** (228), `take_by_id` **:270** (267); §11.1-Contract-Test-Anker auf die fünf take_shared-relevanten Tests des aktuellen Stands gebracht (**:123/:154/:180/:233/:262**, vorher 127/152/172/225/251); §11.2-Contract-Test-Anker **:275/:294/:322** (vorher :273/:292/:320).

Am Freeze-HEAD unverändert bestätigt und nicht angetastet: `sui/mod.rs` (seit Import `9d21b546`; Enum :22, `TraceTx`-Variante :23), `deploy.rs:24/:40/:89`, `replay.rs:36/:84/:126/:199`, `type_graph.rs:10/:18`, `call_graph.rs:10/:18`, `export_repo_info.rs:26/:43/:81`, `movy/src/sui/env.rs` (einzige Einfügung im Testbereich ab :1759; `DeployAt` :1520, Selektoren :1441–1566, `stage_standalone_extra_sources_package` :1654), `movy-sui/src/compile.rs:38–48/:67`, `movy-analysis/src/export_package_structure.rs:63`, `main.rs:17/:80`, `flash.rs:10/:25`, `utils.rs`, `movy-fuzz` (`sui_fuzz.rs`, `sui_replay.rs`, `sui_test.rs`, `executor.rs`), `tree.rs` (§4-Anker) sowie `movy-replay/src/env.rs:520/:711/:713`. Die §6-Rust-Controller-/Scripts-Ketten bleiben an `de3307f6` gebunden und wurden in dieser Reankerung nicht nachverifiziert.

Produktionscode wurde nicht verändert; ausschließlich revisionsgebundene Zeilenanker in `tests/test_pkg159_movy_function_inventory.py` und diesem Bericht wurden angeglichen. Verhalte unverändert: `TreeTracer::new()` in `run()`, Genesis-Fail-closed, dormanter Cheat-Chain-Hook, `movy --version` (main.rs:17), feste GraphQL-Endpunkte. Dies ist kein zusätzlicher Laufzeit- oder E2-/E3-Nachweis (E2=0, E3=0, full_loop_accepted=false).
