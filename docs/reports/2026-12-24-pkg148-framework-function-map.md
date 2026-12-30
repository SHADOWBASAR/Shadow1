# PKG-148 — SHADOW Framework-Funktionslandkarte mit echtem Move-AST

**Task:** PKG-148-TREE-SITTER-MOVE-AST-20261224
**Erzeugt:** 2026-12-24T22:20:42+00:00
**Aktualisiert (PKG-148D-T6):** 2026-12-25 — vollständiges flowchart TB-Gesamtarchitektur-Mermaid ersetzt die frühere 8-Box-Skizze; SSOT-Roadmap: docs/openclaw_queue.json#/pkg_148_roadmap; kanonischer Index: docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json (7386 Symbole, 110 Call-Edges, 21 Dataflows, Base 6f2f38e0 dirty).
**Art:** Projektion des vorhandenen AST-/Wiring-Index, kein erneuter Vollscan; PKG-148 ergänzt einen echten Tree-sitter-Move-Parse als statische Evidenz.

## Scope und Evidenztrennung

- Kanonischer Index: C:\Users\User\Desktop\Shadow1-openclaw-wt\docs\memory\WORKTREE_AST_AND_WIRING_INDEX.json (SHA-256 ba45b0a6de0a29ed8f3c0e4fa89b2fc36b2926463862154a059c93042bc391be).
- source_revision.commit: 12e18e33ce96200ffa26c1466b13023124608ff2; Index-Schema 2026-11-24-4tables.
- Beobachteter Checkout-HEAD: e6bbd30f9e5dc1a6c344b0ed56b6b39f47fb0d9e (feat/openclaw-sync, dirty=True). Index und Checkout werden nicht gleichgesetzt: True.
- Die 7115 Symbol-, 105 Call-Edge- und 21 Dataflow-Einträge des Index bleiben die Quelle; der kanonische Index wurde nicht ersetzt.
- **Keine Laufzeitabnahme:** keine VM-/DB-/Graph-/Service-Mutation, keine Movy-Ausführung und keine Mainnet-Transaktion. E2/E3 werden nicht hochgestuft; full_loop_accepted=false.
- PKG-146-Infrastruktur: bicep/pkg146_replacement_vm.bicep, bicep/pkg146_replacement_vm.json; nur additive Quellpräsenz, kein Deploy- oder Runtime-Beweis.
- Dies ist ausdrücklich **keine L0/L9-only-Ansicht**: CLI-Definitionen, konkrete Funktionen mit Pfaden/Zeilen, Schnittstellen, Writer→Reader→Effect-Kanten und Modulrollen werden separat ausgewiesen.

## Mermaid-Übersicht

~~~mermaid
flowchart TB
  subgraph EDGE["Edge GPU — Jetson Orin Nano (192.168.178.36, CUDA 13.2 FP64)"]
    J_LEO["Sparse-Leontief + 8-Op + 5 Guards\n(same-generation priors.arrow/.sbf)"]
  end

  subgraph VM1["Primary VM1 — 172.191.172.47 (Multi-Role Movy + Live Execution)"]
    M_FUZZ["Movy v0.0.4 Multi-Role (10 Crates)\nOffline-Warm-Mode -> :9002 (0 HTTP-429)\nFlashWrapper + 7 Oracles + 8 Static + BV256"]
    RC1["Rust Controller (28 Crates + monitor)\nEvent-Reset UCB + Fixed-Share Hedge + 4D MAP-Elites"]
    P1_9002["PARALLAX :9002 (Unpatched CP 341905794)\n+ Pyth 149B BCS / 4-Step Hermes"]
    P1_9006["PARALLAX :9006 (Patched Negative Control)"]
    IPC1["Zero-JSON Bus (/dev/shm/shadow_ipc)\nArrow IPC v2 + SQLite WAL"]
    M_FUZZ --> IPC1 --> RC1
    P1_9002 --> M_FUZZ
    RC1 --> P1_9002
    RC1 --> P1_9006
  end

  subgraph VM2["Secondary VM2 — 20.121.136.17 shadowvm2 (Heavy Verification + Master Graph)"]
    M_NF["Movy 9 Non-Fuzz Subcommands (0 sui fuzz)\ntrace-tx | fuzz-one | test | build-deploy(offline)\nreplay-seed | static-analysis | type/call-graph | export-repo-info"]
    REV["Revela 1.0.0 (625+ Module + V1->V2 Diff)"]
    SKRY["Skry (45 Datalog W1..W11)"]
    MS["MoveScanner (6 IR-Modi) + sui-move-lint"]
    KD["Knowdit (Neo4j Auth sauber gefixt)"]
    PRV["sui-prover (Boogie + Move-2024 Fallback + Lean4-Pfad)\n+ Z3/cvc5 QF_BV256 Dual-Racer (+ Certora-Gate)"]
    PTB["PARALLAX PTB-Verifier (:9002 vs :9006)\nObject-Arg-Synthese (Pool/Market/Obligation/FlashLoan)"]
    RC2["Rust Controller + Standalone In-VM Sparse-Leontief/UCB"]
    M_NF & REV & SKRY & MS & KD & PRV --> PTB --> RC2
  end

  subgraph GRAPHS["Multi-Graph, Memory & 5 Domänenwissen-Stores (synchron auf beiden VMs)"]
    LBUG["LadybugDB v0.24+ (ladybug_cpg_v27.lbug >100k)\n+ lbug_l2_w1_w10.arrow"]
    NEO["Neo4j 5.26 Dual-Graph\n(ProtocolGraph != ExecutionGraph, STALE on UPGRADED_FROM)"]
    HLX["HelixDB (Graph+Vector+BM25) + Graphnosis (.gai)"]
    DPGQ["DuckPGQ (shadow_pgq.duckdb, strikt Read-Only)"]
    AF["ArcadeDB (>=26.10.1 CVE-gepatcht) + FalkorDB (Scratchpad)"]
    COG["Kognitives Gedächtnis: Sophia III (asi_arch_memory.db)\n+ PUMA (move_rules.metta) + Cognee ECL"]
    KB["5 Domänenwissen-Stores (KB1..KB5 aktiv verdrahtet)\nDoku | Code | Laufzeit | Verifikation | Graph\n+ BQ shadow_asi_arch (78 Exporte + 4 Views)"]
    LBUG & NEO & HLX & DPGQ & AF & COG & KB --> RC1
    LBUG & NEO & HLX & DPGQ & AF & COG & KB --> RC2
  end

  subgraph OBS["Observability, CI & Gates"]
    PROM["Prometheus :9101 + OTLP 60s -> ShadowAcceptance_CL\n+ Grafana Cloud (shadow-multi-vm-v27)"]
    CI["SonarQube MCP/CLI + CodeRabbit CLI + GitHub CI\n+ MAF 1.26+ CosmosCheckpointStore"]
  end

  J_LEO -- "same-gen rsync + SHA-256" --> VM1
  J_LEO -- "same-gen rsync + SHA-256" --> VM2
  VM1 <-- "Bidirektionale Cross-Node-Bridge\n(Witnesses, Crashes, Priors, Receipts)" --> VM2
  VM1 & VM2 --> GRAPHS
  RC1 & RC2 --> PROM --> CI
~~~

Die Pfeile beschreiben Quell- und Schnittstellenwiring aus dem Index, nicht einen in diesem Lauf gemessenen Datenfluss.

Das flowchart TB ist die verbindliche Zielarchitektur aus dem PKG-148C-Supplement (C:/Users/User/.gemini/antigravity/brain/75874a49-d105-4ef7-a962-42322acb806b/scratch/openclaw_architecture_gap_supplement.md). Der Laufzeit- und Verdrahtungsstatus der einzelnen Knoten bleibt separat ehrlich ausgewiesen (E2=0, E3=0, full_loop_accepted=false; Secondary 20.121.136.17 Builds/Deployment offen).

## 1. Movy Subcommands — Movy v0.0.4, tatsächlich belegt

Die Kommandos stammen aus SuiSubcommand und AnalysisSubcommand; aliases=[] ist absichtlich leer. Builder und Caller sind Quellverweise, keine Ausführungsbehauptung.

| Kommando | CLI-Definition | Builder | Caller | Wirkung/Output |
| --- | --- | --- | --- | --- |
| sui trace-tx | external_frameworks/movy/crates/movy/src/sui/mod.rs TraceTx | rust_controller/src/vm_execution_bridge.rs:3338 build_movy_cmd_args<br>rust_controller/src/vm_execution_bridge.rs:5377 build_movy_trace_tx_args<br>scripts/ops/movy_full_subcommand_pipeline.py:673 build_subcommand_args_trace_tx | rust_controller/src/vm_execution_bridge.rs:4829 run_movy_trace_tx<br>scripts/ops/movy_full_subcommand_pipeline.py:747 run_cycle | transaction trace output |
| sui fuzz | external_frameworks/movy/crates/movy/src/sui/mod.rs Fuzz | rust_controller/src/vm_execution_bridge.rs:3338 build_movy_cmd_args<br>rust_controller/src/framework_adapters.rs:501 build_movy_autonomous_cli_args | scripts/movy_dual_solver_sync_orchestrator.py:2008 build_multi_role_movy_commands | Movy fuzz/oracle output; no runtime result inferred |
| sui fuzz-one | external_frameworks/movy/crates/movy/src/sui/mod.rs FuzzOne | rust_controller/src/vm_execution_bridge.rs:3338 build_movy_cmd_args<br>scripts/ops/movy_full_subcommand_pipeline.py:577 build_subcommand_args_fuzz_one | rust_controller/src/vm_execution_bridge.rs run_movy_fuzz_one [Quellvertrag, nicht im Index]<br>scripts/ops/movy_full_subcommand_pipeline.py:747 run_cycle | fuzz-one trace/oracle summary<br>fuzz_meta Arrow stream when emitted |
| sui test | external_frameworks/movy/crates/movy/src/sui/mod.rs Test | rust_controller/src/vm_execution_bridge.rs:3338 build_movy_cmd_args<br>scripts/ops/movy_full_subcommand_pipeline.py:606 build_subcommand_args_sui_test | scripts/movy_dual_solver_sync_orchestrator.py:1857 build_extended_movy_role_commands<br>scripts/ops/movy_full_subcommand_pipeline.py:747 run_cycle | machine-output test report when requested |
| sui build-deploy | external_frameworks/movy/crates/movy/src/sui/mod.rs BuildDeploy | rust_controller/src/vm_execution_bridge.rs:3338 build_movy_cmd_args<br>scripts/ops/movy_full_subcommand_pipeline.py:643 build_subcommand_args_build_deploy | rust_controller/src/vm_execution_bridge.rs:4840 run_movy_build_deploy<br>scripts/ops/movy_full_subcommand_pipeline.py:747 run_cycle | local/offline verification only; zero mainnet transaction |
| sui replay-seed | external_frameworks/movy/crates/movy/src/sui/mod.rs ReplaySeed | rust_controller/src/vm_execution_bridge.rs:4852 build_movy_replay_seed_args<br>scripts/ops/movy_full_subcommand_pipeline.py:545 build_subcommand_args_replay_seed | rust_controller/src/prover_smt.rs:661 replay_smt_seed_with_movy<br>scripts/ops/movy_full_subcommand_pipeline.py:747 run_cycle | MoveVM replay trace<br>grounded SMT feedback path |
| sui static-analysis | external_frameworks/movy/crates/movy/src/sui/mod.rs StaticAnalysis | rust_controller/src/vm_execution_bridge.rs:6356 build_movy_static_analysis_args<br>scripts/ops/movy_full_subcommand_pipeline.py:499 build_subcommand_args_static_analysis | rust_controller/src/vm_execution_bridge.rs:6483 run_movy_static_analysis<br>scripts/ops/movy_full_subcommand_pipeline.py:747 run_cycle | ipc_validation_queue<br>static_kuzu_facts.jsonl |
| analysis type-graph | external_frameworks/movy/crates/movy/src/analysis/mod.rs TypeGraph | rust_controller/src/vm_execution_bridge.rs:5336 build_movy_analysis_type_graph_args<br>rust_controller/src/vm_execution_bridge.rs:5348 build_movy_graph_analysis_args<br>scripts/ops/movy_full_subcommand_pipeline.py:677 build_subcommand_args_graph | rust_controller/src/vm_execution_bridge.rs:4804 run_movy_analysis_type_graph<br>scripts/movy_dual_solver_sync_orchestrator.py:1857 build_extended_movy_role_commands<br>scripts/ops/movy_full_subcommand_pipeline.py:747 run_cycle | DOT type-graph output<br>Movy graph adapter input |
| analysis call-graph | external_frameworks/movy/crates/movy/src/analysis/mod.rs CallGraph | rust_controller/src/vm_execution_bridge.rs:5324 build_movy_analysis_call_graph_args<br>rust_controller/src/vm_execution_bridge.rs:5348 build_movy_graph_analysis_args<br>scripts/ops/movy_full_subcommand_pipeline.py:677 build_subcommand_args_graph | rust_controller/src/vm_execution_bridge.rs:4795 run_movy_analysis_call_graph<br>scripts/movy_dual_solver_sync_orchestrator.py:1857 build_extended_movy_role_commands<br>scripts/ops/movy_full_subcommand_pipeline.py:747 run_cycle | DOT call-graph output<br>Movy graph adapter input |
| analysis export-repo-info | external_frameworks/movy/crates/movy/src/analysis/mod.rs ExportRepoInfo | rust_controller/src/vm_execution_bridge.rs:5306 build_movy_analysis_export_repo_info_args<br>scripts/ops/movy_full_subcommand_pipeline.py:517 build_subcommand_args_export_repo_info | rust_controller/src/vm_execution_bridge.rs:4625 run_movy_analysis_export_repo_info<br>scripts/movy_dual_solver_sync_orchestrator.py:1954 build_azure_heavy_non_fuzz_movy_commands<br>scripts/ops/movy_full_subcommand_pipeline.py:747 run_cycle | movy_analysis.sqlite3 / repo_info.sqlite3<br>five graph-reader tables |

## 2. IPC Bus und IPC-Schnittstellen

- Persistenter Root: /srv/shadow/prod/ipc; flüchtiger Shared-Memory-Root: /dev/shm/shadow_ipc. Auflösung: SHADOW_IPC_DIR → SHADOW_IPC_ROOT → /srv/shadow/prod/ipc (if directory exists) → /dev/shm/shadow_ipc. Existenzprobe: **nicht durchgeführt**.
- SQLite-Bus: /dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3; Validierungsqueue: /dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3::ipc_validation_queue.
- Writer→Reader→Effect ist aus dataflow_and_schemas projiziert; Sidecar- oder Telemetriezahlen werden nicht als Direkt-DB-Counts verwendet.

| Kanal | Pfad/Endpunkt | Writer | Reader | Effect/Schema |
| --- | --- | --- | --- | --- |
| shm_sqlite_ipc_bus | /dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3 | rust_controller/src/storage_router.rs & scripts/shadow_movy_l0_l9_engine.py (BEGIN IMMEDIATE) | rust_controller/src/main.rs<br>rust_controller/src/mission_filter.rs<br>scripts/monitoring/shadow_prometheus_exporter.py | CHECK(non_vacuous_verified=1), secondary_family IS NOT NULL, witness_families_mask, patched_control='ZERO_LOSS_PASS', UNPROVEN!=FALSIFIED |
| arrow_kuzu_l2_w1_w10 | /dev/shm/shadow_ipc/kuzu_l2_w1_w10.arrow | scripts/shadow_movy_l0_l9_engine.py | rust_controller/src/kuzu_cache.rs<br>rust_controller/src/storage_router.rs | Apache Arrow IPC v2 (memmap2 zero-copy), corpus_sha256-bound W1..W10 structural facts |
| arrow_kuzu_cpg_projection | /dev/shm/shadow_ipc/kuzu_cpg_projection.arrow | edge_memory/kuzu_cpg_engine.py | rust_controller/src/mission_filter.rs<br>scripts/monitoring/shadow_prometheus_exporter.py | Apache Arrow IPC v2 (pyarrow), CPG node counts, 64-d vector boost & 5 semantic link summaries |
| arrow_leontief_atlas_priors | /dev/shm/shadow_ipc/leontief_atlas_priors.arrow | research/quality_atlas/release_learning.py & scripts/shadow_movy_l0_l9_engine.py | rust_controller/src/mission_filter.rs<br>rust_controller/src/bandit_policy.rs<br>rust_controller/src/scheduler_mmode.rs | Sparse-Leontief x_t/y_t/x_t_ge3 + Fixed-Share Hedge weights; scenario_only=true, E1_PRIOR <= 0.20/(1+visits), 0 pulls, !move_package_digest.is_empty() |
| arrow_movy_objects | /dev/shm/shadow_ipc/movy_objects_<target>.arrow | crates_movy_adapted/movy_adapter_dof | external_frameworks/movy/crates/movy-fuzz | Hydrated Gate-A shared objects & BCS state metadata per target |
| arrow_tree_traces | /dev/shm/shadow_ipc/tree_traces_<target>.arrow | external_frameworks/movy/crates/movy-replay | crates_movy_adapted/movy_adapter_oracles<br>rust_controller/src/prover_smt.rs | MoveVM execution traces & branch guards for InfiniteLoopOracle and SMT grounding |
| arrow_fuzz_meta | /dev/shm/shadow_ipc/fuzz_meta_<target>.arrow | external_frameworks/movy/crates/movy-fuzz | rust_controller/src/bandit_policy.rs<br>scripts/monitoring/shadow_prometheus_exporter.py | Coverage, oracle hits (7 Sui oracles), execution status (UNPROVEN != FALSIFIED) |
| shm_grounded_smt_queue | /dev/shm/shadow_ipc/grounded_smt_queue/*.smt2 | rust_controller/src/prover_smt.rs & scripts/shadow_movy_l0_l9_engine.py | scripts/real_dual_solver_smt_racer.py | QF_BV256 SMT2 with ;; [BYTECODE_GROUNDED_SMT2] + formula_sha256 -> solver_witnesses.json |
| port_parallax_9002 | 127.0.0.1:9002 | sui-fork-real (RocksDB checkpoint 341905794, unpatched) | rust_controller/src/parallax_fork.rs<br>scripts/pyth_price_info_reader.py<br>external_frameworks/movy/crates/movy-sui | HTTP/2 Tonic gRPC sui.rpc.v2 (Unpatched Mainnet Fork) |
| port_parallax_9006 | 127.0.0.1:9006 | sui-fork-real (RocksDB checkpoint 341905794, patched-negative control) | rust_controller/src/parallax_fork.rs | HTTP/2 Tonic gRPC sui.rpc.v2 (Patched Control Fork) |
| port_prometheus_9090_9101 | 127.0.0.1:9090 & 127.0.0.1:9101 | scripts/monitoring/shadow_prometheus_exporter.py | scripts/monitoring/shadow_closed_loop_and_telemetry_engine.py<br>rust_controller/src/monitor.rs | Prometheus exposition format; missing != measured_zero (telemetry_presence_check) |
| openclaw_gateway_18790 | 127.0.0.1:18790 | OpenClaw runtime (externally managed) | src/sui_audit_workflow/openclaw_sol_client.py<br>crates/model-router | Foundry-only model allowlist: shadow-foundry/model-router, shadow-foundry/gpt-6.2-astra |
| arrow_ladybug_l2_w1_w10 | /dev/shm/shadow_ipc/lbug_l2_w1_w10.arrow | edge_memory/ladybug_graph_engine.py::export_l2_arrow_ipc | rust_controller/src/kuzu_cache/mod.rs::KuzuHintCache | LadybugDB L2 W1..W10 hints preferred by lock-free Rust cache; legacy Kuzu Arrow remains fallback |
| arrow_dual_graph_projection | /dev/shm/shadow_ipc/dual_graph_projection_stream.arrow | edge_memory/sync_unified_multi_graph.py::publish_arrow_ipc_streams_and_telemetry | rust_controller/src/kuzu_cache/mod.rs<br>rust_controller/src/storage_router.rs | DualGraph projection transport; not a direct graph-database count |
| ipc_validation_queue | /dev/shm/shadow_ipc/shadow_ipc_bus.sqlite3::ipc_validation_queue | rust_controller/src/storage_router.rs:7129 enqueue_validation_job<br>scripts/ops/movy_full_subcommand_pipeline.py:278 enqueue_movy_static_findings_to_bus<br>scripts/ops/cross_framework_orchestration_bridge.py:250 run_cross_framework_bridge | rust_controller/src/main.rs:571 evaluate_finding_with_validation_gate<br>scripts/monitoring/shadow_prometheus_exporter.py:645 get_movy_stats<br>scripts/movy_dual_solver_sync_orchestrator.py:272 schedule_pending_second_solver_checks | PENDING/E1 validation work and read-only telemetry; no automatic E2/E3 promotion |

### gRPC und Exporter

- 127.0.0.1:9002: HTTP/2 Tonic gRPC sui.rpc.v2 (Unpatched Mainnet Fork) Writer: sui-fork-real (RocksDB checkpoint 341905794, unpatched); Reader: rust_controller/src/parallax_fork.rs, scripts/pyth_price_info_reader.py, external_frameworks/movy/crates/movy-sui.
- 127.0.0.1:9006: HTTP/2 Tonic gRPC sui.rpc.v2 (Patched Control Fork) Writer: sui-fork-real (RocksDB checkpoint 341905794, patched-negative control); Reader: rust_controller/src/parallax_fork.rs.
- Exporter 127.0.0.1:9090 & 127.0.0.1:9101: Writer scripts/monitoring/shadow_prometheus_exporter.py; Reader: scripts/monitoring/shadow_closed_loop_and_telemetry_engine.py, rust_controller/src/monitor.rs; fehlende Telemetrie ist nicht measured_zero.

## 3. LadybugDB / CPG / L2 / Kùzu / Neo4j / Graphnosis / Helix / DuckPGQ

Alle Einträge haben direct_db_counts=null; der Bericht erhebt keine Direkt-DB-Zählung und führt keine DB-Sonde aus.

| Backend/Schicht | Pfad/Endpunkt | Writer | Reader | Rolle |
| --- | --- | --- | --- | --- |
| ladybug_cpg_v27.lbug (L2/CPG) | data/memory/ladybug_cpg_v27.lbug | edge_memory/ladybug_graph_engine.py:183 LadybugGraphEngine | edge_memory/ladybug_graph_engine.py:608 query_active_nodes_for_version | Ladybug CPG persistence; additive writer and safe reader roles |
| kuzu_cpg.db (CPG) | movy_engine/kuzu_cpg.db | edge_memory/kuzu_cpg_engine.py:5315 main_cli | edge_memory/kuzu_cpg_engine.py:309 validate_store_provenance_readback | Kùzu CPG persistence; Arrow projection is not the DB itself |
| kuzu_l2_w1_w10.arrow (L2 Arrow) | /dev/shm/shadow_ipc/kuzu_l2_w1_w10.arrow | edge_memory/sync_unified_multi_graph.py:3802 publish_arrow_ipc_streams_and_telemetry | rust_controller/src/kuzu_cache/mod.rs KuzuHintCache [Quellvertrag, nicht im Index] | Kùzu L2 Arrow stream and legacy cache fallback |
| lbug_l2_w1_w10.arrow (L2 Arrow) | /dev/shm/shadow_ipc/lbug_l2_w1_w10.arrow | edge_memory/ladybug_graph_engine.py:1385 export_l2_arrow_ipc | rust_controller/src/kuzu_cache/mod.rs KuzuHintCache [Quellvertrag, nicht im Index] | Ladybug L2 Arrow stream preferred by the Rust cache |
| graphnosis.gai (engram) | data/memory/graphnosis.gai | edge_memory/graphnosis_engine.py:402 save_engram | edge_memory/graphnosis_engine.py:424 load_engram | Graphnosis semantic assertion/engram graph |
| neo4j (L3) | bolt://192.168.178.41:7687<br>http://192.168.178.41:7474 | edge_memory/sync_unified_multi_graph.py:1983 sync_all_stores | rust_controller/src/storage_router.rs:1137 query_neo4j_cypher | Neo4j read-only endpoint; auth failures stay unchecked |
| helix_graph_vector.sqlite3 (graph/vector) | data/memory/helix_graph_vector.sqlite3 | edge_memory/sync_unified_multi_graph.py:3654 sync_helixdb_store | rust_controller/src/storage_router.rs:7349 query_helix_graph_vector_readonly | Helix vector/graph sidecar with explicit read-only reader |
| shadow_pgq.duckdb (analytical) | data/memory/shadow_pgq.duckdb | edge_memory/sync_unified_multi_graph.py:4905 sync_duckdb_pgq_store | edge_memory/sync_unified_multi_graph.py:5410 query_duckpgq_any_shortest_paths | DuckPGQ read-only analytical sink |
| dual_graph_projection_stream.arrow (projection) | /dev/shm/shadow_ipc/dual_graph_projection_stream.arrow | edge_memory/sync_unified_multi_graph.py:3802 publish_arrow_ipc_streams_and_telemetry | rust_controller/src/storage_router.rs:1728 persist_cpg_ast_nodes | Dual protocol/execution graph projection |
| leontief_atlas_priors.arrow (prior transport) | /dev/shm/shadow_ipc/leontief_atlas_priors.arrow | research/quality_atlas/release_learning.py:665 export_live_leontief_atlas_priors | rust_controller/src/mission_filter.rs:1985 parse_leontief_atlas_priors_arrow_ipc | Leontief/Sheaf prior transport; scenario/prior evidence only |
| ucb_combination_feedback.arrow (feedback transport) | /dev/shm/shadow_ipc/ucb_combination_feedback.arrow | rust_controller/src/main.rs:1061 append_ucb_combination_feedback | rust_controller/src/bandit_policy.rs:723 evaluate_bandit_outcome | UCB feedback transport; no positive reward inferred from unavailable execution |

## 4. Rust- und Python-Modullandkarte

Die Funktionen sind aus symbols_catalog aufgelöst. Fehlende Zeilen werden als nicht indexierte Quellverträge markiert, nicht erfunden.

### Rust

| Modul/Pfad | Funktionsrolle | Index-Symbole | Konkrete Funktionen/Pfade |
| --- | --- | --- | --- |
| rust_controller/src/vm_execution_bridge.rs | Movy CLI and Tree-sitter bridge | 249 | rust_controller/src/vm_execution_bridge.rs:3338 build_movy_cmd_args<br>rust_controller/src/vm_execution_bridge.rs:4852 build_movy_replay_seed_args<br>rust_controller/src/vm_execution_bridge.rs:6356 build_movy_static_analysis_args<br>rust_controller/src/vm_execution_bridge.rs:7040 build_tree_sitter_ast_args<br>rust_controller/src/vm_execution_bridge.rs:7051 parse_tree_sitter_sexp<br>rust_controller/src/vm_execution_bridge.rs:8678 run_tree_sitter_ast<br>rust_controller/src/vm_execution_bridge.rs:4625 run_movy_analysis_export_repo_info |
| rust_controller/src/storage_router.rs | SQLite/IPC, CPG and graph readers/writers | 186 | rust_controller/src/storage_router.rs:758 effective_ipc_bus_db_path<br>rust_controller/src/storage_router.rs:1728 persist_cpg_ast_nodes<br>rust_controller/src/storage_router.rs:2265 ingest_movy_sqlite_to_kuzu<br>rust_controller/src/storage_router.rs:1137 query_neo4j_cypher<br>rust_controller/src/storage_router.rs:7349 query_helix_graph_vector_readonly<br>rust_controller/src/storage_router.rs:5208 write_movy_ipc_control<br>rust_controller/src/storage_router.rs:7129 enqueue_validation_job |
| rust_controller/src/prover_smt.rs | Prover and dual-solver SMT | 36 | rust_controller/src/prover_smt.rs:329 verify_package<br>rust_controller/src/prover_smt.rs:417 race_solvers_smt2<br>rust_controller/src/prover_smt.rs:545 verify_spec<br>rust_controller/src/prover_smt.rs:661 replay_smt_seed_with_movy<br>rust_controller/src/prover_smt.rs:35 generate_bcs_seed_from_smt_model |
| rust_controller/src/dual_graph.rs | DualGraph and Movy graph ingestion | 33 | rust_controller/src/dual_graph.rs:178 ingest_kuzu_hints_as_protocol_edges<br>rust_controller/src/dual_graph.rs:747 ingest_movy_adapter_graph<br>rust_controller/src/dual_graph.rs:437 diff_cross_package_upgrade |
| rust_controller/src/bandit_policy.rs | Leontief priors and UCB guardrails | 38 | rust_controller/src/bandit_policy.rs:82 leontief_arm_prior<br>rust_controller/src/bandit_policy.rs:131 snapshot_grounded_leontief_arm_prior<br>rust_controller/src/bandit_policy.rs:246 validate_and_cap_leontief_e1_prior<br>rust_controller/src/bandit_policy.rs:723 evaluate_bandit_outcome<br>rust_controller/src/bandit_policy.rs:1064 enforce_ucb1_invariant_guardrails |
| rust_controller/src/mission_filter.rs | Graph boosts and Leontief mission selection | 91 | rust_controller/src/mission_filter.rs:639 match_leontief_prior_for_seed<br>rust_controller/src/mission_filter.rs:734 collect_live_movy_hotspots<br>rust_controller/src/mission_filter.rs:1068 parse_katz_nodes |
| rust_controller/src/parallax_fork.rs | PARALLAX gRPC replay and controls | 115 | rust_controller/src/parallax_fork.rs:3478 replay_checkpoints<br>rust_controller/src/parallax_fork.rs:3490 replay_checkpoints_with_candidate_ptb<br>rust_controller/src/parallax_fork.rs:1323 evaluate_movy_json_seed_payload |
| rust_controller/src/framework_adapters.rs | Framework and Movy adapter builders | 102 | rust_controller/src/framework_adapters.rs:359 build_movy_cli_args<br>rust_controller/src/framework_adapters.rs:501 build_movy_autonomous_cli_args<br>rust_controller/src/framework_adapters.rs:378 build_sui_prover_cli_args |
| rust_controller/src/main.rs | Controller callers and evidence gates | 125 | rust_controller/src/main.rs:239 aggregate_framework_validation<br>rust_controller/src/main.rs:451 evaluate_gate_bc_cross_crate_hooks<br>rust_controller/src/main.rs:571 evaluate_finding_with_validation_gate |
| external_frameworks/movy/crates/movy/src/main.rs | Movy v0.0.4 CLI root | 2 | external_frameworks/movy/crates/movy/src/main.rs main_entry [Quellvertrag, nicht im Index]<br>external_frameworks/movy/crates/movy/src/main.rs main [Quellvertrag, nicht im Index] |
| external_frameworks/movy/crates/movy/src/sui/mod.rs | Movy sui clap dispatch | 3 | external_frameworks/movy/crates/movy/src/sui/mod.rs:22 SuiSubcommand<br>external_frameworks/movy/crates/movy/src/sui/mod.rs:34 SuiArgs<br>external_frameworks/movy/crates/movy/src/sui/mod.rs:40 run |
| external_frameworks/movy/crates/movy/src/sui/fuzz.rs | Movy sui fuzz implementation | 3 | external_frameworks/movy/crates/movy/src/sui/fuzz.rs:482 run<br>external_frameworks/movy/crates/movy/src/sui/fuzz.rs:410 SuiFuzzArgs |
| external_frameworks/movy/crates/movy/src/sui/static_analysis.rs | Movy static-analysis implementation | 3 | external_frameworks/movy/crates/movy/src/sui/static_analysis.rs:86 run<br>external_frameworks/movy/crates/movy/src/sui/static_analysis.rs:55 collect_static_analysis_grpc_ids |
| external_frameworks/movy/crates/movy/src/sui/replay.rs | Movy replay-seed implementation | 2 | external_frameworks/movy/crates/movy/src/sui/replay.rs:84 run<br>external_frameworks/movy/crates/movy/src/sui/replay.rs:36 SuiReplaySeedArgs |
| external_frameworks/movy/crates/movy/src/sui/fuzz_one.rs | Movy fuzz-one implementation | 2 | external_frameworks/movy/crates/movy/src/sui/fuzz_one.rs:48 run<br>external_frameworks/movy/crates/movy/src/sui/fuzz_one.rs:17 SuiFuzzOneArgs |
| external_frameworks/movy/crates/movy/src/sui/trace.rs | Movy trace-tx implementation | 2 | external_frameworks/movy/crates/movy/src/sui/trace.rs:27 run<br>external_frameworks/movy/crates/movy/src/sui/trace.rs:17 SuiTraceArgs |
| external_frameworks/movy/crates/movy/src/sui/test.rs | Movy sui test implementation | 2 | external_frameworks/movy/crates/movy/src/sui/test.rs:84 run<br>external_frameworks/movy/crates/movy/src/sui/test.rs:26 SuiTestArgs |
| external_frameworks/movy/crates/movy/src/sui/deploy.rs | Movy build-deploy implementation | 2 | external_frameworks/movy/crates/movy/src/sui/deploy.rs:40 run<br>external_frameworks/movy/crates/movy/src/sui/deploy.rs:24 SuiBuildDeployArgs |
| external_frameworks/movy/crates/movy/src/analysis/export_repo_info.rs | Per-package repo-info exporter | 3 | external_frameworks/movy/crates/movy/src/analysis/export_repo_info.rs:43 run<br>external_frameworks/movy/crates/movy/src/analysis/export_repo_info.rs:26 ExportRepoInfoArgs |
| external_frameworks/movy/crates/movy/src/analysis/call_graph.rs | Movy call-graph implementation | 2 | external_frameworks/movy/crates/movy/src/analysis/call_graph.rs:18 run<br>external_frameworks/movy/crates/movy/src/analysis/call_graph.rs:10 CallGraphArgs |
| external_frameworks/movy/crates/movy/src/analysis/type_graph.rs | Movy type-graph implementation | 2 | external_frameworks/movy/crates/movy/src/analysis/type_graph.rs:18 run<br>external_frameworks/movy/crates/movy/src/analysis/type_graph.rs:10 TypeGraphArgs |
| external_frameworks/movy/crates/movy-analysis/src/export_package_structure.rs | Per-package structure and call-graph walk | 9 | external_frameworks/movy/crates/movy-analysis/src/export_package_structure.rs:43 PackageWalk<br>external_frameworks/movy/crates/movy-analysis/src/export_package_structure.rs:63 from_package_root<br>external_frameworks/movy/crates/movy-analysis/src/export_package_structure.rs:193 from_call_graph<br>external_frameworks/movy/crates/movy-analysis/src/export_package_structure.rs:219 from_repo_database |
| external_frameworks/sui-prover/crates/move-model/src/lib.rs | Sui prover model construction | 9 | external_frameworks/sui-prover/crates/move-model/src/lib.rs:54 run_model_builder<br>external_frameworks/sui-prover/crates/move-model/src/lib.rs:68 run_model_builder_with_options<br>external_frameworks/sui-prover/crates/move-model/src/lib.rs:295 run_bytecode_model_builder<br>external_frameworks/sui-prover/crates/move-model/src/lib.rs run_spec_checker [Quellvertrag, nicht im Index] |
| external_frameworks/sui-prover/crates/move-prover-boogie-backend/src/generator.rs | Boogie prover generation and verification | 9 | external_frameworks/sui-prover/crates/move-prover-boogie-backend/src/generator.rs:83 run_boogie_gen<br>external_frameworks/sui-prover/crates/move-prover-boogie-backend/src/generator.rs:89 run_move_prover_with_model<br>external_frameworks/sui-prover/crates/move-prover-boogie-backend/src/generator.rs:551 run_prover<br>external_frameworks/sui-prover/crates/move-prover-boogie-backend/src/generator.rs:769 generate_boogie<br>external_frameworks/sui-prover/crates/move-prover-boogie-backend/src/generator.rs:793 verify_boogie |
| external_frameworks/sui-prover/crates/move-stackless-bytecode/src/lib.rs | Prover stackless bytecode analyses | 2 | external_frameworks/sui-prover/crates/move-stackless-bytecode/src/lib.rs:77 print_targets_for_test<br>external_frameworks/sui-prover/crates/move-stackless-bytecode/src/lib.rs:100 print_targets_for_test_with_flags |

### Python

| Modul/Pfad | Funktionsrolle | Index-Symbole | Konkrete Funktionen/Pfade |
| --- | --- | --- | --- |
| edge_memory/kuzu_cpg_engine.py | CPG, Tree-sitter probe and structural fallback | 108 | edge_memory/kuzu_cpg_engine.py:5643 _try_init_tree_sitter_move<br>edge_memory/kuzu_cpg_engine.py:104 compute_move_cpg_feature_vector<br>edge_memory/kuzu_cpg_engine.py:170 read_verified_five_store_domain_vectors<br>edge_memory/kuzu_cpg_engine.py:309 validate_store_provenance_readback<br>edge_memory/kuzu_cpg_engine.py:5315 main_cli |
| edge_memory/ladybug_graph_engine.py | LadybugDB L2 and Arrow writer/reader | 33 | edge_memory/ladybug_graph_engine.py:82 import_ladybug_module<br>edge_memory/ladybug_graph_engine.py:183 LadybugGraphEngine<br>edge_memory/ladybug_graph_engine.py:608 query_active_nodes_for_version<br>edge_memory/ladybug_graph_engine.py:702 query_similar_cpg_nodes<br>edge_memory/ladybug_graph_engine.py:1385 export_l2_arrow_ipc |
| edge_memory/sync_unified_multi_graph.py | Multi-graph sync and graph projections | 95 | edge_memory/sync_unified_multi_graph.py:1983 sync_all_stores<br>edge_memory/sync_unified_multi_graph.py:4606 sync_ladybug_store<br>edge_memory/sync_unified_multi_graph.py:3654 sync_helixdb_store<br>edge_memory/sync_unified_multi_graph.py:4905 sync_duckdb_pgq_store<br>edge_memory/sync_unified_multi_graph.py:5410 query_duckpgq_any_shortest_paths<br>edge_memory/sync_unified_multi_graph.py:3802 publish_arrow_ipc_streams_and_telemetry |
| edge_memory/live_graph_analytics_and_sheaf_mutator.py | Live graph analytics and DuckPGQ mirror | 67 | edge_memory/live_graph_analytics_and_sheaf_mutator.py:1034 build_live_graph_payload<br>edge_memory/live_graph_analytics_and_sheaf_mutator.py:1262 sync_live_graph_to_neo4j<br>edge_memory/live_graph_analytics_and_sheaf_mutator.py:1533 sync_live_graph_to_duckpgq_sqlite<br>edge_memory/live_graph_analytics_and_sheaf_mutator.py:1749 compute_katz_leontief_centrality |
| edge_memory/graphnosis_engine.py | Graphnosis .gai engram reader/writer | 17 | edge_memory/graphnosis_engine.py:89 GraphnosisEngine<br>edge_memory/graphnosis_engine.py:101 add_node<br>edge_memory/graphnosis_engine.py:120 add_edge<br>edge_memory/graphnosis_engine.py:220 trigger_upgrade_cascade<br>edge_memory/graphnosis_engine.py:402 save_engram<br>edge_memory/graphnosis_engine.py:424 load_engram |
| src/sui_audit_workflow/nonlinear_graph_engine.py | Sparse Leontief, sheaf and graph math | 53 | src/sui_audit_workflow/nonlinear_graph_engine.py:278 solve_sparse_leontief_and_adjoint<br>src/sui_audit_workflow/nonlinear_graph_engine.py:866 solve_three_layer_supra_diim<br>src/sui_audit_workflow/nonlinear_graph_engine.py:934 solve_eisenberg_noe_clearing<br>src/sui_audit_workflow/nonlinear_graph_engine.py:1329 write_canonical_leontief_sbf_and_arrow<br>src/sui_audit_workflow/nonlinear_graph_engine.py:1350 synthesize_30_class_leontief_ucb1_priors |
| src/sui_audit_workflow/scheduler.py | Event-reset UCB and Leontief ranking | 29 | src/sui_audit_workflow/scheduler.py:35 compute_measured_reward<br>src/sui_audit_workflow/scheduler.py:98 compute_two_witness_posterior<br>src/sui_audit_workflow/scheduler.py:283 compute_defensive_leontief_prior<br>src/sui_audit_workflow/scheduler.py:374 rank_targets_with_leontief_and_event_reset_ucb |
| research/quality_atlas/effort_leontief.py | Quality Atlas Leontief pilot | 9 | research/quality_atlas/effort_leontief.py:80 validate_cases<br>research/quality_atlas/effort_leontief.py:123 build_system<br>research/quality_atlas/effort_leontief.py:145 solve<br>research/quality_atlas/effort_leontief.py:197 solve_primal_and_adjoint<br>research/quality_atlas/effort_leontief.py:229 solve_coupled_sheaf_leontief_step |
| research/quality_atlas/release_learning.py | Fixed-share Hedge and Leontief/UCB priors | 20 | research/quality_atlas/release_learning.py:186 evaluate_fixed_share<br>research/quality_atlas/release_learning.py:451 write_canonical_leontief_sbf_and_arrow<br>research/quality_atlas/release_learning.py:665 export_live_leontief_atlas_priors<br>research/quality_atlas/release_learning.py:1011 synthesize_30_class_leontief_ucb1_priors |
| scripts/ops/movy_full_subcommand_pipeline.py | All non-fuzz Movy subcommand builders and callers | 29 | scripts/ops/movy_full_subcommand_pipeline.py:499 build_subcommand_args_static_analysis<br>scripts/ops/movy_full_subcommand_pipeline.py:517 build_subcommand_args_export_repo_info<br>scripts/ops/movy_full_subcommand_pipeline.py:545 build_subcommand_args_replay_seed<br>scripts/ops/movy_full_subcommand_pipeline.py:577 build_subcommand_args_fuzz_one<br>scripts/ops/movy_full_subcommand_pipeline.py:606 build_subcommand_args_sui_test<br>scripts/ops/movy_full_subcommand_pipeline.py:643 build_subcommand_args_build_deploy<br>scripts/ops/movy_full_subcommand_pipeline.py:673 build_subcommand_args_trace_tx |
| scripts/ops/movy_repo_info_graph_adapter.py | Read-only per-package graph-reader adapter | 8 | scripts/ops/movy_repo_info_graph_adapter.py:106 read_repo_info_graph_facts<br>scripts/ops/movy_repo_info_graph_adapter.py:68 GraphFacts<br>scripts/ops/movy_repo_info_graph_adapter.py:63 RepoInfoSchemaError |
| scripts/movy_dual_solver_sync_orchestrator.py | Movy role commands and graph synchronization | 180 | scripts/movy_dual_solver_sync_orchestrator.py:1857 build_extended_movy_role_commands<br>scripts/movy_dual_solver_sync_orchestrator.py:1954 build_azure_heavy_non_fuzz_movy_commands<br>scripts/movy_dual_solver_sync_orchestrator.py:2008 build_multi_role_movy_commands<br>scripts/movy_dual_solver_sync_orchestrator.py:3877 sync_movy_graphs_to_neo4j_and_kuzu |
| scripts/ops/cross_framework_orchestration_bridge.py | Cross-framework Ladybug and IPC writer | 13 | scripts/ops/cross_framework_orchestration_bridge.py:250 run_cross_framework_bridge<br>scripts/ops/cross_framework_orchestration_bridge.py:188 _collect_movy_and_bus |
| scripts/monitoring/shadow_prometheus_exporter.py | Prometheus exporter :9101 and read-only probes | 45 | scripts/monitoring/shadow_prometheus_exporter.py:645 get_movy_stats<br>scripts/monitoring/shadow_prometheus_exporter.py:661 get_ucb1_arm_metrics<br>scripts/monitoring/shadow_prometheus_exporter.py:341 probe_neo4j_metrics<br>scripts/monitoring/shadow_prometheus_exporter.py:2090 run_server |

## 5. Per-package Reader / Export-repo-info

- Im aktuellen Diff vorhanden: **False** (No new per-package reader change is present in the current diff).
- Exporter: external_frameworks/movy/crates/movy-analysis/src/export_package_structure.rs:43 PackageWalk<br>external_frameworks/movy/crates/movy-analysis/src/export_package_structure.rs:63 from_package_root<br>external_frameworks/movy/crates/movy/src/analysis/export_repo_info.rs:43 run
- Read-only Reader: scripts/ops/movy_repo_info_graph_adapter.py:106 read_repo_info_graph_facts; Caller: scripts/movy_dual_solver_sync_orchestrator.py:3877 sync_movy_graphs_to_neo4j_and_kuzu.
- Wirkung: One package walk writes the graph-reader snapshot; Python adapter reads one SQLite snapshot with URI mode=ro and query_only, without opening a live graph store.

## 6. Tree-sitter-Backend — echter Move-AST-Nachweis

- tree_sitter importierbar: **None** (Version unknown (module has no __version__ attribute)); Parser konfiguriert: **None**; parse_attempted=**False**; fake_parse=**False**.
- Ausgewähltes Backend: **STRUCTURAL_ONLY_NOT_TREE_SITTER** (FALLBACK); classify: structural_python_ast_regex_fallback.
- Grammatik: None; SHA-256 **None**; Format None. Quelle/Verifikation: keine geladene Grammatik; keine Remote-Herkunft behauptet.
- Sprachkonstruktion: tree_sitter.Language über **int-pointer-with-name**. PyPI-Binding tree_sitter_move ist reine Statusevidenz (invalid ELF), nie Grammatikquelle.
In dieser Umgebung wurde kein Parse durchgeführt: **STRUCTURAL_ONLY_NOT_TREE_SITTER**.
Ehrliche Gründe: unbekannt.
Der strukturelle Fallback bleibt wirksam; es wird kein Tree-sitter-Erfolg behauptet.

- Fehlerstatus des Tree-sitter-Blocks: negative control failed: invalid Move snippet did not produce has_error=True with at least one ERROR node.
Datei-/Backend-Fehler ohne Verwerfen einzelner Move-Dateien:

- negative control failed: invalid Move snippet did not produce has_error=True with at least one ERROR node

- Generierungshost-Probe (getrennt ausgewiesen): backend=STRUCTURAL_ONLY_NOT_TREE_SITTER, parse_attempted=False, Gründe: tree_sitter python module is not importable in this environment (ModuleNotFoundError).
- Evidenz-Umgebung des Tree-sitter-Blocks: {"mode": "injected-probe-json", "source_file": "C:\\Users\\User\\AppData\\Local\\Temp\\pkg148\\probe_primary.json", "source_sha256": "15582ae5af42a9f12e46e466a9cf38d570269362c48b4e19cdad160977b754e5"}.
- Der strukturelle Fallback bleibt structural_move_revela_ast_cfg im CPG-Code; der kanonische Index verwendet Python-ast und Rust-Regex. Der PKG-148-Parse ist additive Evidenz, kein Ersatz und keine Laufzeitabnahme (E2/E3=0, full_loop_accepted=false).
- Quellfunktionen: edge_memory/kuzu_cpg_engine.py:5643 _try_init_tree_sitter_move<br>rust_controller/src/vm_execution_bridge.rs:7040 build_tree_sitter_ast_args<br>rust_controller/src/vm_execution_bridge.rs:7051 parse_tree_sitter_sexp<br>rust_controller/src/vm_execution_bridge.rs:8678 run_tree_sitter_ast.

## 7. Grenzen

- Projection of existing AST/wiring index; no second full scan and no replacement of canonical index.
- Source revision, checkout observation and live evidence are separate fields.
- No direct database counts inferred from sidecars, Arrow streams, schemas or monitoring snapshots.
- No E2/E3 promotion and no runtime acceptance claimed.
- PKG-148 Move AST parse is static analysis evidence only; E2/E3 and full_loop_accepted stay untouched.
- Injected backend evidence carries evidence_environment provenance; the generation host reports its own probe result side by side.

**Ergebnis:** DONE als statische Funktions-/Schnittstellenlandkarte; keine E2/E3- oder Live-Abnahme.
