# 46 — Vollständiges Register aller Skills, CLI-Tools, Flags & >100 interner Funktionen der 7 Frameworks + OpenClaw & Model Router

**Status:** Kanonische Referenz für alle KIs (Argon Lead Architect, Antigravity Subagenten, OpenClaw Gateway `ws://127.0.0.1:18789`, `openclaw tui` & Azure AI Foundry `model-router`)  
**Zweck:** Sicherstellen, dass jede KI-Instanz sofort weiß, welche Skills, CLI-Tools, Flags, internen Rust/Move/Python-Funktionen und Datenflüsse existieren und wie sie gemäß unserem **4-Phasen-Plan** ([`docs/45_MASTER_BLUEPRINT_ERWEITERTE_SPEZIFIKATION_UND_4_PHASEN_PLAN.md`](file:///c:/Users/User/Desktop/Shadow1/docs/45_MASTER_BLUEPRINT_ERWEITERTE_SPEZIFIKATION_UND_4_PHASEN_PLAN.md)) eingesetzt und optimiert werden.

---

## 1. OpenClaw Gateway (`ws://127.0.0.1:18789`), `openclaw tui` & Azure AI Foundry Model Router

OpenClaw (`v2026.10.9`, PID `4244`) läuft als lokaler WebSocket-Gateway-Dienst auf `ws://127.0.0.1:18789` (`http://127.0.0.1:18789/`) und ist direkt mit dem **Azure AI Foundry Model Router (`microsoft-foundry/model-router`, 500.000 TPM)** gekoppelt.

### 1.1 Direkte Nutzung als Subagent & Co-Planner im Inline-Terminal / Chat
| Befehl / Tool | Funktion & Parameter | Einsatzgebiet in Project SHADOW |
| :--- | :--- | :--- |
| `openclaw agent --agent main --session-id shadow-lead --message "<Prompt>" --json` | Führt einen vollständigen Agenten-Turn über das laufende OpenClaw-Gateway (`127.0.0.1:18789`) mit `microsoft-foundry/model-router` und vollem Tool-Profil (`tools.profile: "full"`, `duckduckgo` Web-Search) aus. | Direkte Co-Planung, Invarianten-Synthese, Cross-VM-Diagnose und Skeptical Verification ("Prüfung mit Zweifel") ohne Argon-UI-Token-Burn. |
| `openclaw agent --agent main --message-file <pfad.md> --thinking high` | Übergibt komplexe Spezifikationen, AST-Diffs oder Telemetrie-Logs (bis 4 MiB) direkt an OpenClaw. | Analyse großer JSON/Markdown-Artefakte (`belobog_type_graph_v4.json`, `phase2_worker2_closed_loop_report.json`). |
| `openclaw tui --session shadow-lead --message "<Prompt>"` | Startet die interaktive OpenClaw Terminal-UI im Inline-Terminal verbunden mit dem Gateway (`ws://127.0.0.1:18789`). | Interaktive Live-Steuerung und Session-Monitoring im IDE-Terminal. |
| `openclaw gateway status` / `openclaw health` | Prüft den Status des lokalen WebSocket-Gateways (`127.0.0.1:18789`, Heap `8012 MiB`). | Preflight-Check vor großen Multi-Agenten-Läufen. |
| `openclaw skills list` / `openclaw mcp` | Listet die 63 OpenClaw-Skills (`azure-foundry-access-preflight`, `diagnose-gateway`, `browser-automation`, `google-agents-cli-*`, `github`, `python-debugpy`, `skill-creator`, `spike`) sowie MCP-Brücken (`azure`, `github`). | Nutzung spezialisierter OpenClaw-Skills für Cloud-, GitHub- und Agenten-Orchestrierung. |
| `.venv\Scripts\python.exe scripts/foundry_subagent_router.py --prompt "<Prompt>" --output-file "<pfad.md>"` | Direkter SChannel-`curl.exe`-Aufruf (`--max-time 300`, `max_completion_tokens=8000`) an `https://sdsdas.azure-api.net/ich-2367-resource/openai/v1/chat/completions` (`model-router` $\to$ `gpt-6-astra-2026-09-03` / `gpt-6.1-sol`). | Deterministische Erzeugung großer technischer Spezifikationen und Gap-Analysen direkt auf Disk. |
| MCP `dispatch_cloud_worker_and_search(task_prompt=..., backend="azure_model_router", max_tokens=6000)` | Nativer MCP-Tool-Call in `sui-shadow-audit-local` (`timeout=185s`). | Schnelle In-Turn-Synthese aus dem Antigravity-Agenten heraus. |

---

## 2. Vollständige Funktions-, Modul- und CLI-Matrix der 7 Kern-Frameworks

### Framework 1: Belobog (`belobog` — ISSTA'26 Move Concolic & Type-Graph Fuzzer)
- **Host:** Worker 1 (`34.58.47.181`, `c3-highmem-8`, 8 vCPUs, 64 GB RAM, `/mnt/disks/shadow-data/Belobog/target/release/belobog`).
- **Kanonische CLI-Kommandos & Flags:**
  - `belobog fuzz source -t <target_dir> -s <seed> -o <out_dir>`
  - `belobog fuzz onchain -t <pkg_addr_1> -t <pkg_addr_2> ... --rpc <http://127.0.0.1:9000> --cache-db <mdbx_dir> --ptb-objects <file> --flash <protocol> --struct-tags <file> -o <out_dir>`
- **Die >100 internen Rust-Module, Structs & Funktionen (in `crates/belobog/src/`):**
  1. **CLI & Operations (`operations/fuzz.rs`, `main.rs`):**
     - `FuzzCommand::execute()`, `FuzzMode::Source`, `FuzzMode::Onchain`, `FuzzConfig::validate_output_dir()` (20-Minuten-Guard auf `config.json`), `setup_fuzzer_pipeline()`, `init_logging_and_telemetry()`.
  2. **Environment & Package Builder (`build.rs`, `env.rs`, `rpc_client.rs`):**
     - `BuildEnv::from_source()`, `BuildEnv::from_rpc()`, `fetch_package_bcs()`, `fetch_normalized_modules()` (`sui_getNormalizedMoveModulesByPackage`), `resolve_linkage_table()`, `resolve_type_origin_table()`, `load_cached_objects()`, `synthesize_epoch_info_event()`, `MDBXCache::open()`, `MDBXCache::get_object()`, `MDBXCache::put_object()`.
  3. **Type-Graph & Hot-Potato Bijection (`type_graph.rs`, `ptb_builder.rs`, `composer.rs`):**
     - `TypeGraph::build_from_modules()`, `TypeGraphNode` (`StructTag`, `TypeAbilities`), `is_hot_potato()` (`!has_drop && !has_store`), `find_producers(struct_tag)`, `find_consumers(struct_tag)`, `BipartiteEdge::new(producer_fn, consumer_fn)`, `compute_shortest_consumption_chain()`, `instantiate_generic_type_params()`, `filter_phantom_type_args()`, `validate_ability_constraints()`, `export_type_graph_json()`.
  4. **PTB Superposition & Mutators (`mutator/ptb_mutator.rs`, `mutator/value_mutator.rs`, `seed_queue.rs`):**
     - `PtbSequence::new()`, `PtbCommand::MoveCall`, `PtbCommand::SplitCoins`, `PtbCommand::MergeCoins`, `PtbCommand::TransferObjects`, `PtbCommand::MakeMoveVec`, `PtbMutator::mutate_sequence()`, `PtbMutator::splice_producer_consumer_pair()`, `PtbMutator::inject_flash_loan_wrapper()`, `PtbMutator::mutate_generic_instantiation()`, `ValueMutator::mutate_u64()`, `ValueMutator::mutate_u128()`, `ValueMutator::mutate_u256()`, `ValueMutator::inject_boundary_values()` (`0`, `1`, `u64::MAX`, `Q64.64` Grenzen), `SeedQueue::push_high_priority()`, `SeedQueue::pop_next()`, `SeedQueue::load_external_sat_seeds()`.
  5. **Concolic Executor & Symbolic Tracer (`concolic/executor.rs`, `concolic/tracer.rs`, `concolic/sym_value.rs`, `concolic/memory.rs`):**
     - `ConcolicExecutor::execute_ptb()`, `ConcolicState::new()`, `SymValue::Concrete`, `SymValue::SymbolicBv256`, `SymExpr::BvAdd`, `SymExpr::BvSub`, `SymExpr::BvMul`, `SymExpr::BvUDiv`, `SymExpr::BvURem`, `SymExpr::BvShl`, `SymExpr::BvLShr`, `SymExpr::BvAnd`, `SymExpr::BvOr`, `SymExpr::BvXor`, `SymExpr::BvUlt`, `SymExpr::BvUle`, `SymExpr::BvUgt`, `SymExpr::BvUge`, `SymExpr::Eq`, `SymExpr::Not`, `Tracer::record_bytecode_instruction()`, `Tracer::record_branch_condition()`, `Tracer::on_br_true()`, `Tracer::on_br_false()`, `Tracer::on_abort()`, `ShadowMemory::read_ref()`, `ShadowMemory::write_ref()`, `ShadowMemory::borrow_global()`, `ShadowMemory::borrow_dynamic_field()`.
  6. **SMT Solver Interface (`concolic/solver.rs`, `concolic/z3_bridge.rs`):**
     - `SolverContext::new_with_memory_limit(16384)`, `SolverContext::set_timeout_ms(5000)`, `invert_branch_constraint()`, `translate_sym_expr_to_z3_bv256()`, `add_path_prefix_constraints()`, `solve_for_counterexample()` (`SolveOutcome::Sat`, `SolveOutcome::Unsat`, `SolveOutcome::Timeout`), `extract_model_u64()`, `extract_model_u128()`, `extract_model_u256()`, `export_unresolved_smt2_query()`, `prune_unsat_subtree()`.
  7. **Oracle & Invariant Detectors (`oracles/invariant_oracle.rs`, `oracles/arbitrary_recipient.rs`, `oracles/flash_solvency.rs`, `oracles/abort_code_oracle.rs`):**
     - `OracleRegistry::evaluate_all()`, `InvariantOracle::check_post_state()`, `ArbitraryRecipientOracle::check_transfer_sink()`, `FlashSolvencyOracle::check_net_balance_delta()`, `AbortCodeOracle::is_property_violation_0xdead()` (`0xDEAD` / `57005`), `CrashRecorder::save_crash_json()`, `StatsReporter::write_stats_json()` (`seeds_counts`, `cycle`, `total_tx_executed`, `crashes`).

---

### Framework 2: Movy (`movy` — MoveBit Production Greybox & LCOV Fuzzer)
- **Host:** Worker 2 (`35.242.243.240`, `e2-standard-4`, 16 GB RAM).
- **Kanonische CLI-Kommandos & Interne Module:**
  - `movy fuzz --package <path> --corpus <dir> --crashes <dir> --workers 4 --timeout 3600`
  - **Interne Funktionen & Erweiterungen:**
    - `CoverageMap::new_64k_bitmap()` (Edge-Hit-Counter über PC-Übergänge $pc_i \oplus (pc_{j} \ll 1)$),
    - `LiveObjectPool::snapshot_from_rpc()`, `LiveObjectPool::mutate_object_bcs_fields()`,
    - `HavocMutator::bitflip()`, `HavocMutator::arithmetic_delta()`, `HavocMutator::dictionary_tokens()`,
    - **Erweiterung (`SoundMut` / `nowarp/move-fuzz`):** `SoundMutator::preserve_linear_resource_invariants()`, `SimulacrumHarness::advance_clock_ms()`, `SimulacrumHarness::advance_epoch()`,
    - `CorpusSync::export_interesting_seeds_to_belobog()`, `CorpusSync::import_belobog_queue()`.

---

### Framework 3: Asymptotic Sui Move Prover (`sui-prover` v1.5.3 — Boogie/Z3 Deductive Verifier)
- **Host:** Worker 2 (`35.242.243.240`, `/home/user/.cargo/bin/sui-prover`).
- **Kanonische CLI-Kommandos & Attribute:**
  - `sui-prover --path <spec_package_dir> --timeout 60`
  - **Move 2024 Prover-Attribute & Makros (`prover::prover`):**
    - `#[ext(spec(prove))]`, `#[ext(spec(focus))]`, `#[ext(spec(skip))]`, `#[ext(spec(boogie_opt = "..."))]`,
    - `requires(cond)`, `ensures(cond)`, `asserts(cond)`, `old(&obj)`, `ghost<T>()`, `fresh_object_id()`,
    - **Interne Pipeline-Funktionen (`move-model` $\to$ `bytecode-pipeline` $\to$ `boogie-wrapper`):**
      - `StacklessBytecodeGenerator::from_compiled_module()`, `MemoryInstrumentationPass::process()`, `BorrowAnalysisPass::compute_live_borrows()`, `SpecInstrumentationPass::inject_requires_ensures()`, `LoopAnalysisPass::unroll_or_summarize()`, `BoogieTranslator::emit_bpl()`, `BoogieRunner::verify_with_z3()`, `CounterexampleExtractor::parse_boogie_model()`,
    - **Erweiterung (Eiger `move-mutator`):** `SpecMutator::verify_no_vacuous_pass()` (`mutants_survived == 0`).

---

### Framework 4: Certora Sui Prover (`cvlm` — Rule-Based Conservation & Relational Verifier)
- **Host:** Worker 2 (`35.242.243.240`).
- **Kanonische Makros, Ghost-State & Summarization-Funktionen:**
  - `cvlm::manifest::rule`, `cvlm::manifest::inv`, `cvlm::manifest::summary`, `cvlm::ghost::GhostU256`,
  - `cvlm_assume!(cond)`, `cvlm_assert!(cond)`, `cvlm_satisfy!(cond)`,
  - `LoopSummaryPass::replace_nonlinear_q64_mul_with_inductive_bounds()`,
  - `ParametricRuleDispatcher::instantiate_over_all_public_entries(f_1, f_2)`.

---

### Framework 5: Deduktiver Z3 (v4.11.2) & cvc5 (v1.4.2 + CryptoMiniSat) Dual-Solver Engine
- **Host:** Worker 2 (`35.242.243.240`) & Bridge `scripts/belobog_to_z3_closed_loop_bridge.py`.
- **Kanonische CLI-Aufrufe & SMT-LIB2-Funktionen:**
  - `z3 -smt2 -T:60 <query.smt2>`
  - `cvc5 --lang smt2 --bv-sat-solver=cryptominisat --tlimit=60000 --produce-models <query.smt2>`
  - **Interne Bridge-Funktionen (`scripts/belobog_to_z3_closed_loop_bridge.py`):**
    - `harvest_real_traces_from_worker1()` (liest reale Crashes & Queue-Seeds von Worker 1 via SSH),
    - `build_real_verification_bundle(trace)` (erzeugt 256-Bit `QF_BV` `smt2_unbounded`, `smt2_guarded`, `smt2_mutant` + Move 2024 `.spec.move`),
    - `run_remote_verification_on_worker2(bundles)` (Dual-Solver Racing Z3 vs. cvc5 + Spec-Mutation-Test `guarded == UNSAT && mutant == SAT` $\implies$ `mutants_survived == 0`),
    - `inject_sat_seeds_to_worker1(verified_results)` (parst hexadezimale 256-Bit SAT-Modelle `#x...` und injiziert konkrete JSON-Seeds nach `/mnt/disks/shadow-data/belobog_runs/onchain_defi_ptb/queue/z3_sat_seed_*.json`).

---

### Framework 6: Revela Decompiler (`revela_sui`) + SuiGPT MAD + MoveScanner (12 Templates)
- **Host:** VM 3 (`34.185.237.164`, `e2-standard-8`, 8 vCPUs, 32 GB RAM, `/mnt/disks/shadow-data/vm3_decompiler/`).
- **Kanonische CLI-Kommandos & Pipeline-Funktionen:**
  - `revela --bytecode <module.mv> --struct-Wait-for-cfg --output <module.move>`
  - **Interne Funktionen & Erweiterungen auf VM 3:**
    - `StacklessCfgRecovery::build_dominator_tree()`, `StructuredControlFlowEmitter::recover_loops_and_ifs()`, `LocalTypeInference::reconstruct_generics_and_abilities()`,
    - `SemanticUpgradeDiffer::diff_v1_vs_v2_modules()` (findet fehlende `assert_version()`-Checks in $V_1$-Entry-Points — Triplet $D2 \times D5 \times C3$),
    - `SuiGptMadRepairLoop::validate_and_repair_with_sui_move_build()` (84,39 % Rekompilierbarkeit über 1.275 reale Move-Module),
    - `MoveScannerEngine::run_12_templates()` (`CAP-01`, `CAP-02`, `ARITH-03`, `DOF-04`, `FLASH-05`, `ORACLE-06`, `UPG-07`, `SHARE-08`, `VEC-09`, `AUTH-10`, `COIN-11`, `TIME-12`),
    - `Triplet796Filter::map_findings_to_796_matrix()` ($96 + 300 + 400 = 796$ valide Triplets),
    - `ZeroRedundancyGraphBuilder::export_cross_module_graph()` (`zero_redundancy_cross_module_graph.json`, 14.364 Knoten, 1.099.611 Kanten).

---

### Framework 7: PARALLAX & `sui-fork` (Mainnet Checkpoint Replayer & Anomalous Value Extractor)
- **Host:** Worker 1 (`34.58.47.181`, Port `9002`, RocksDB Store `/mnt/disks/shadow-data/sui_fork_store`, Checkpoint `339738000` / `340259494`).
- **Kanonische CLI-Kommandos & Metriken:**
  - `sui-fork --port 9002 --checkpoint 339738000 --cache-size-mb 16384 --db-path /mnt/disks/shadow-data/sui_fork_store`
  - **Interne Funktionen:**
    - `CheckpointStateForker::load_object_version_at_checkpoint()`,
    - `PtbDryRunSimulator::execute_transaction_block()`,
    - `EconomicExtractionEvaluator::compute_e_anom()`:
      $$E_{\text{anom}} = \Delta V_{\text{extracted}} - F_{\text{legitimate}} - M_{\text{baseline}} - G_{\text{gas}} > \tau_{\text{explainable}}$$

---

## 3. Vollständige Liste aller 15 MCP-Tools (`sui-shadow-audit-local` in `src/sui_audit_workflow/mcp_server.py`)

| # | MCP-Tool-Name | Funktion & Parameter | Phase / Rolle |
| :--- | :--- | :--- | :--- |
| 1 | `check_schemas()` | Prüft die JSON-Schemata (`run`, `candidate`, `result`) auf Draft2020-12-Konformität. | Basis-Validierung |
| 2 | `validate_artifact_json(artifact, json_text)` | Validiert Artefakt-JSON gegen das kanonische Schema. | Gate-Prüfung |
| 3 | `query_defensive_knowledge(query, top_k)` | Durchsucht den kuratierten Sui Move Defensive Knowledge Graph mit Zitations-Provenienz. | Layer 1/2 Search |
| 4 | `analyze_move_modules_asi_arch(move_files_json, run_id, target_commit)` | Führt den 10-Layer ASI-Arch-Audit (Cognee + Sophia-3 + 4-Maps + Triplet-Matrix) auf Move-Code aus. | Statische + Kombinatorische Analyse |
| 5 | `sophia_memory_status()` | Liefert Sophia-3 Episodic Anti-Loop Memory Telemetrie & Cognee Graph-Statistiken. | Anti-Loop-Überwachung |
| 6 | `export_bigquery_graph_ddl(project_id, dataset_id)` | Exportiert das ISO GQL Property Graph DDL (`shadow_unified_dual_graph_v4`) für BigQuery. | Phase 4 Cloud-Graph |
| 7 | `get_swarm_bootstrap_and_4d_matrix()` | Liefert das komplette Zero-Relearning Bootstrap-Bundle inkl. 796-Triplet-Matrix & Cloud-Cache-Konfiguration. | Session-Bootstrap |
| 8 | `dispatch_cloud_worker_and_search(task_prompt, backend, system_prompt, max_tokens)` | Ruft direkt `azure_model_router` (`model-router`, 500k TPM), `vertex_gemini_pro`, `vertex_gemini_flash` oder `vertex_ai_search` auf (`timeout=185s`). | OpenClaw / Model-Router Co-Planner |
| 9 | `steer_cloud_code_assist_and_router(task, prompt, preferred_provider, max_tokens)` | Generiert Rust-Kernel-, Move-Harness-, Terraform- oder Invarianten-Code über Model Router / Vertex AI / Cloud Code Assist. | Code- & Harness-Synthese |
| 10 | `query_bigquery_nonlinear_graph_and_ai(query_type, custom_query, project_id, dataset_id, limit)` | Führt Live-ISO-GQL (`GRAPH ... MATCH`) + `AI.GENERATE` + `ML.GENERATE_TEXT_EMBEDDING` auf BigQuery (`shadow-511912.shadow_asi_arch`) aus. | Nichtlineare Graph-KI-Abfrage |
| 11 | `run_heavy_verification_pipeline(pipeline_mode, target_protocol, defect_class)` | Startet Z3-Beweise, Move-Auditor, Belobog-Concolic und PARALLAX-Simulation. | End-to-End Verifikation |
| 12 | `get_live_verified_bounty_and_framework_graph(protocol_filter, include_z3_proofs)` | Liefert den verifizierten Stand der Findings inkl. Z3-Beweisen und Dual-Graph-Kanten. | Reporting & Audit |
| 13 | `inspect_framework_logic_graph(framework_name, include_hot_potato_edges, max_edges)` | **Phase 4 Diagnose-Tool #1:** Inspiziert den internen Logik-, Typ- und CFG-Graphen eines Frameworks (`belobog`, `sui_prover`, `revela`, `movescanner`, `all`). | Phase 4 Graph-Inspektion |
| 14 | `cognee_feedback_update(finding_id, framework_source, verification_outcome, mutants_survived, is_calibration_mock, notes)` | **Phase 4 Diagnose-Tool #2:** Speist verifizierte Ergebnisse (`SAT_EXPLOITABLE`, `UNSAT_SAFE`, `REJECTED_MOCK_OR_LINT`) direkt in Cognee + Sophia-3 zurück. | Phase 4 Closed-Loop Memory |
| 15 | `get_verified_bounty_candidates(min_verified_targets, exclude_calibration_mocks, enforce_rule8_balance_join_lock)` | **Phase 4 Diagnose-Tool #3:** Filtert alle Kandidaten strikt durch das 8-Regeln-Anti-FP-Gate (`is_calibration_mock == FALSE`, `verified_targets >= 1`, `mutants_survived == 0`, Regel-8 `balance::join`-Sperre). | Phase 4 Anti-FP-Gate |

---

## 4. Verbindliche Regeln für alle Agenten ("Prüfung mit Zweifel" & Zero-Loop-Garantie)

1. **Prüfung mit Zweifel (Skeptical Verification):**
   - Glaube keinem Subagenten-Bericht ohne Rohdaten-Gegenprüfung (`cycle > 0`, `total_tx_executed` steigend, `sui_getNormalizedMoveModulesByPackage` liefert nicht-leere Module für alle 22 Pakete, `mutants_survived == 0`, `load average` und `RSS` konsistent mit aktiven Prozessen).
2. **Kein Leerlauf auf Worker 2 (`35.242.243.240`):**
   - Worker 2 muss im Hintergrund kontinuierlich den Closed-Loop-Daemon (`Movy` + `sui-prover` + `cvlm` + `Z3`/`cvc5`) betreiben und neue Belobog-Traces verarbeiten.
3. **Strikte Evidenzgrenze & Speicher-Schonung:**
   - Kalibrierungs-Mocks (`is_calibration_mock = true`, Befunde 33, 69, 70) und harmlose `balance::join`-Lints (Regel 8) bleiben strikt isoliert; produktive Befunde (aktuell **Befunde 1–86** im Katalog [`docs/20_ALL_16_VERIFIED_FINDINGS_AND_ZERO_DAYS_CATALOG.md`](file:///c:/Users/User/Desktop/Shadow1/docs/20_ALL_16_VERIFIED_FINDINGS_AND_ZERO_DAYS_CATALOG.md) und **112 aktive `FindingCandidateNode`s** in Neo4j `192.168.178.41:7687`) werden verlustfrei bewahrt.


---

## 10. Upstream GitHub MCP & Web-Research: Exakter Architektur-Vergleich Belobog vs. Movy, 4 Move-Prover-Varianten & 3-VM RAM/CPU-Skalierung

### 10.1 Exakter Upstream- & SHADOW-Vergleich: Belobog (`abortfuzz/belobog`) vs. Movy (`BitsLabSec/movy`)
Aus der direkten GitHub-MCP-Analyse von [`abortfuzz/belobog`](https://github.com/abortfuzz/belobog) (`arXiv:2512.02918`) und [`BitsLabSec/movy`](https://github.com/BitsLabSec/movy) (`v0.0.4`) ergibt sich die exakte Aufgabenteilung:
- **Upstream-Zitat (`abortfuzz/belobog/Readme.md`):** *"This repo contains a research artifact solely for evaluation purpose. Movebit maintains another from-scratch implementation named as [movy](https://github.com/BitsLabSec/movy) with better maintainance."*
- **Warum BEIDE im 7-Framework-Mesh zwingend zusammenarbeiten müssen:**
  - `Movy` (`v0.0.4`) markiert in seiner offiziellen Upstream-Roadmap **„On-chain incidents backtesting“** als noch offen (`[ ] On-chain incidents backtesting`), während `Belobog` die voll ausgereifte **`onchain`-Engine inklusive nativer `--flash`-Loan-Integration (`cetus`, `nemo`, `deepbook`, `scallop`, `navi`)** und die im SHADOW-Fork erweiterte Concolic/Z3-Pfadinvertierung besitzt!
  - Gleichzeitig besitzt `Movy` **10 modulare Crates** (`movy`, `movy-sui`, `movy-sui-stds`, `movy-fuzz`, `movy-types`, `movy-replay`, `movy-analysis`, `movy-static-analysis`, `movy-fork-tests`, `movy-aptos`), eine `revm`-inspirierte Layered-DB (`MDBX` + `RocksDB`), **Foundry-artige Pre-/Post-Hooks** (`movy_init`, `movy_pre_<target>`, `movy_post_<target>` mit `context::MovyContext`) und die statische SQLite-Graph-Extraktion (`movy analysis export-repo-info`, `call-graph`, `type-graph`).

| Architektur-Dimension | Framework 1: Belobog (`abortfuzz/belobog` + SHADOW Concolic Fork) | Framework 2: Movy (`BitsLabSec/movy` v0.0.4) |
| :--- | :--- | :--- |
| **Workspace-Crates** | **4 Crates:** `belobog`, `belobog-cli`, `belobog-fork`, `belobog-types` | **10 Crates:** `movy`, `movy-sui`, `movy-sui-stds`, `movy-fuzz`, `movy-types`, `movy-replay`, `movy-analysis`, `movy-static-analysis`, `movy-fork-tests`, `movy-aptos` |
| **Sui-VM-Basis & SMT** | `wtdcode/sui` (`sota-fullspeed`), `z3 = "0.16"`, `mdbx-derive = "0.6.5"` | `wtdcode/sui` (`v1.65.2-fuzz`), `z3 = "0.20" (vendored)`, `rocksdb = "0.24"`, `mdbx-derive = "0.7"`, `petgraph = "0.8"`, `knowdit-repo-model = "0.6"` |
| **CLI-Subcommands** | `fuzz source`, `fuzz onchain`, `crawl`, `eval`, `export-type-graph` (SHADOW) | **7 `movy sui`:** `trace-tx`, `fuzz`, `fuzz-one`, `test`, `build-deploy`, `replay-seed`, `static-analysis`<br>**3 `movy analysis`:** `call-graph`, `type-graph`, `export-repo-info` |
| **Spezifikation & Oracles** | `--flash <cetus\|nemo\|deepbook\|scallop\|navi>`, `--struct-tags`, PropertySpec (`0xDEAD`), Concolic Branch Inversion | Foundry-artige Move-Hooks (`movy_init`, `movy_pre_*`, `movy_post_*`), `--typed-bug-abort 19260817` (`0x125E591`), `--enable-oracle-integer-overflow`, `--enable-oracle-Event` |
| **Rolle im SHADOW-Mesh** | **Tiefe (Worker 1):** On-Chain PTB-Superposition mit Flash-Loans, Hot-Potato-Bijektion (`G_T`) & Concolic Guard-Inversion | **Breite & Graph (Worker 2):** High-Throughput Greybox-Fuzzing (`--lcov`), Foundry-Invariants & SQLite Call-/Type-Graph-Export (`movy_analysis.sqlite3`) |

---

### 10.2 Exakter Vergleich der 4 Move-Prover- & Formal-Verification-Varianten auf Sui

| Merkmal | 1. Legacy Diem `move-prover` | 2. Asymptotic `sui-prover` (`asymptotic-code/sui-prover`) | 3. Certora Sui Prover (`certoraSuiProver` + `cvlm`) | 4. Direktes 256-Bit `QF_BV` Dual-Solver Racing (`Z3 4.11.2` + `cvc5 1.4.2`) |
| :--- | :--- | :--- | :--- | :--- |
| **Move-Edition & Frontend** | Move 2020 Inline `spec module { ... }` (inkompatibel mit moderner Sui-Objekt-/Dynamic-Field-Semantik) | **Move 2024** (`#[mode(spec), ext(spec(prove))]`, `#[ext(spec(prove, ignore_abort))]`, `#[ext(spec(focus))]`, separate `specs/`-Schwesterpakete) | **Move 2024** direkt in Move-Funktionen via `cvlm::manifest::{cvlm_manifest, rule, target_sanity, inv, summary}` | **Kein Move-Frontend** — operiert direkt auf SMT-LIB2 `QF_BV` (256-Bit BitVectors) aus dem SHADOW Trace/AST-Encoder |
| **Spezifikations-Primitiven** | Legacy MSL (`aborts_if`, `ensures`, `global<T>`) | `prover::prover::{requires, ensures, asserts, clone, invariant}`, `Q32`/`Q64`/`Q128` Festkommatypen, `Integer`, `Real`, `vector_iter::any_range`, `ghost::global` | `cvlm::asserts::{cvlm_assert, cvlm_assume, cvlm_satisfy, cvlm_assert_msg}`, `GhostU256`, Function Summaries & automatischer **Vacuity-Check** (`target_sanity`) | `(_ BitVec 256)`, `bvmul`, `bvudiv`, `bvshl`, `bvlshr`, `bvult` (exakte 256-Bit-Hardware-Überlauf- und `Q64.64`-Semantik) |
| **Backend-Pipeline** | Move Model $\to$ Stackless Bytecode $\to$ Boogie $\to$ Z3 | Sui Move Model $\to$ Stackless Bytecode CFG (`--dump-bytecode`) $\to$ Boogie 3.5.8 $\to$ Z3 / cvc5 | Move Bytecode $\to$ Certora TAC Intermediate Model $\to$ Certora Solver Backend | Paralleles Subprozess-Racing: `z3 -smt2 -memory:16384` vs. `cvc5 --lang=smt2 --produce-models` |
| **Stärke im SHADOW-Mesh** | Nur historische Referenz | Beweist lokale Funktionsverträge, `clone(x)` Pre-State-Relationen und Festkomma-Schranken (`Q64`) | Beweist globale Protokoll-Solvenz, Flash-Loan-Erhaltungssätze und Vacuity-Freiheit | Löst nichtlineare 256-Bit-Bitshift-/Q64.64-Rundungsfehler bit-exakt und liefert konkrete 256-Bit-SAT-Seeds für Belobog + Eiger Spec-Mutations-Check (`mutants_survived == 0`) |

---

### 10.3 Technische Klärung: Warum Worker 1 `62,1 GB buff/cache` zeigt, NVMe Page Cache vs. `/dev/shm` (`tmpfs`) & 20-vCPU / 112-GB-RAM Verteilung
1. **Warum Worker 1 (`c3-highmem-8`, 64 GB RAM) `~60–62 GB buff/cache` anzeigt — und warum die NVMe SSD Belobog NICHT ausbremst:**
   - Auf Worker 1 (`MemTotal: 64.312 MB`) liegen `57 GB` Daten auf `/mnt/disks/shadow-data` (RocksDB `sui_fork_data` für Checkpoint `339738000` + MDBX `belobog_cache.lmdb` + `sui_rpc_cache.json`).
   - Linux lädt sämtliche gelesenen RocksDB-SST-Blöcke und `mmap`-Seiten der MDBX-Datenbank automatisch in den **reclaimable Page Cache (`Cached: 60.408 MB`, `MemAvailable: 62.150 MB`)**.
   - **Live-Beweis via `vmstat 1 2`:** Auf allen 3 VMs beträgt **`bi = 0` (null physische Block-Reads von Disk) und `wa = 0%` (null Prozent CPU I/O-Wait)**! Jeder Lesezugriff von `sui-fork` und `belobog` wird mit RAM-Geschwindigkeit direkt aus dem Page Cache bedient.
   - **Warum 57 GB NICHT blind nach `/dev/shm` (`tmpfs`) kopiert werden dürfen (OpenClaw Co-Architektur-Regel):** `tmpfs` sperrt physischen RAM als nicht-reclaimable `Shmem`. Würde die 57-GB-RocksDB in `/dev/shm` liegen, bliebe kein Anon-RAM für Belobogs Concolic- und Z3-Heaps übrig (OOM-Gefahr). Stattdessen bleibt die persistente RocksDB auf NVMe (100 % im reclaimbaren Page Cache bei `wa = 0%`), während `/dev/shm` (`2–4 GiB` Budget) gezielt für **heiße Ephemera** (pro-Zyklus SMT2-Dateien, RPC/IPC-Payloads, kleine Coverage-Bitmaps) genutzt wird, um `ext4`-Writebacks (`bo`) zu eliminieren.
2. **Optimale Auslastung aller 20 vCPUs & 112 GB RAM über die 3 Cloud-VMs:**
   - **Worker 1 (`34.58.47.181`, `c3-highmem-8`, `8 vCPUs / 64 GB RAM`):**
     - CPU 0: Kernel/IRQ/SSH/Monitoring; CPU 1: `sui-fork` + RocksDB (`--cache-size-mb 8192`); CPU 2–3: Belobog `onchain_defi_ptb` (mit `--flash` & `--cache-db`); CPU 4–6: 3 parallele Belobog `source_invariants`-Instanzen (mit `RAYON_NUM_THREADS=1`); CPU 7: DOF-Crawler & Z3-Closed-Loop-Bridge.
   - **Worker 2 (`35.242.243.240`, `e2-standard-4`, `4 vCPUs / 16 GB RAM`):**
     - `shadow-worker2-mesh.service`: 2 Kerne kontinuierlich für **Movy** (`movy sui fuzz` / `movy analysis export-repo-info` + `--lcov`), 1 Kern für **`sui-prover` v1.5.3 / Boogie 3.5.8 & CVLM** (gewichtete Job-Queue), 1 Kern für **256-Bit `QF_BV` Dual-Solver Racing (`Z3` + `cvc5`)** mit sofortigem Abbruch des zweiten Solvers bei erstem `SAT`/`UNSAT`-Beweis.
   - **VM 3 (`34.185.237.164`, `e2-standard-8`, `8 vCPUs / 32 GB RAM`):**
     - `shadow-vm3-decompiler-diffing.service`: 3–4 Kerne für parallele **Revela**-Bytecode-Dekompilierung (`ProcessPoolExecutor`), 2 Kerne für **MoveScanner (12 Templates `CAP-01`..`TIME-12`) & 796-Triplet-AST-Diffing**, 2 Kerne für **`sui move build` (SuiGPT MAD Rekompilierungs-Pool)** + `sui-fork` (`127.0.0.1:9002`).
