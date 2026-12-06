## Kapitel 35: Wofür Jedes Modul, Jedes Crate & Jeder Adapter Dient — Vollständige Nutzungs- & Schnittstellenkarte (`rust_controller` `28` `.rs`, `28+6` Crates, `sui_audit_workflow` `26` `.py`, `edge_memory` `12` `.py` & `41` Atlas-Dateien) (`v15.0`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** [`docs/plans/sections/CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md`](docs/plans/sections/CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md)  
> **Abgeglichene Quellen & Verträge:** [`rust_controller/src/lib.rs`](rust_controller/src/lib.rs) &bull; [`rust_controller/Cargo.toml`](rust_controller/Cargo.toml) &bull; [`shadow1_full_architecture_master_plan.md`](shadow1_full_architecture_master_plan.md) (`§26.1`, `§26.3`) &bull; [`src/sui_audit_workflow/mcp_server.py`](src/sui_audit_workflow/mcp_server.py) &bull; [`src/sui_audit_workflow/openclaw_sol_client.py`](src/sui_audit_workflow/openclaw_sol_client.py)

### § 35.1 Wofür ist jede Crate-Familie da? — Nutzungsprüfung von `crates/*`, `crates_movy_adapted/*`, `adapters/*` & `agents/*`

Keines der `28` lokal gebundenen Crates (`F-27`) oder `6` Workspace-Agent-Crates darf ein bloßer Linker-Platzhalter sein; jedes erfüllt eine klar abgegrenzte Systemaufgabe:

| Schicht & Verzeichnis | Enthaltene Crates (`Anzahl`) | Konkreter Zweck („Wofür ist das da?“) | Produktiver Aufrufer im System |
| :--- | :--- | :--- | :--- |
| **1. Domänen- & Kampagnenkern (`crates/*` Teil 1)** | `shadow-domain`, `shadow-campaign-controller`, `shadow-capability-registry`, `shadow-context-builder`, `shadow-model-router` (`5`) | Typsichere Move-/Paket-/Scope-Identitäten, absorbierende `Markov S0..S8`-Zustandsmaschine (`markov.rs`), Registry der `14` Verifier-Fähigkeiten und Routing auf genehmigte Modelle außerhalb der TGMS-Grenze. | `rust_controller/src/{main,framework_adapters,scheduler}.rs` |
| **2. Graph-, CSR- & HDC-Projektion (`crates/*` Teil 2)** | `shadow-graph-model`, `shadow-graph-store`, `shadow-graph-projection` (`3`) | Bi-temporale Kanten/Hyperkanten (`TemporalHyperedge`, `BitemporalInterval`), `GraphBackend`-Abstraktion, `BitVectorProjection` (`Vec<u64>`), `CsrMatrixF64` (Woodbury/Leontief) und `HdcSignature4096` (`4096-Bit` POPCNT). | `dual_graph.rs`, `mission_filter.rs`, `storage_router.rs`, `pkg69_all_28_crates_and_sbf_arrow_kernels.rs` |
| **3. Planung, Scheduler & Invarianten (`crates/*` Teil 3)** | `shadow-scheduler`, `shadow-search-planner`, `shadow-property-model`, `shadow-property-backends` (`4`) | `PrequentialHedgeCalibrator`, `ParetoFitness10D`, `AtlasLeontiefMissionPrior` und Übersetzung einer `PropertySpec` in Move-Specs, SMT-LIB `QF_BV256` und Movy-Oracles. | `scheduler.rs`, `scheduler_mmode.rs`, `search_planner.rs`, `property_spec.rs`, `invariant_synthesizer.rs` |
| **4. Evidenz, Validierung, Replay & Telemetrie (`crates/*` Teil 4)** | `shadow-evidence-store`, `shadow-validators`, `shadow-replay`, `shadow-observability` (`4`) | `ZeroCopyCheckpointDescriptor` (`AZURE_CHECKPOINT_REF_ROOT`), `TgmsTrustBoundaryDescriptor` (`2-Witness + Patched-Control`), Gate-Validatoren, deterministisches Replay und W3C `FrameworkHandoffSpan` (`IG/s` Frühabbruch). | `result_schema.rs`, `validation_gate.rs`, `parallax_fork.rs`, `main.rs`, `monitor.rs` |
| **5. Movy v0.0.4 Brücken (`crates_movy_adapted/*`)** | `movy_adapter_{dof,flash,graph,oracles,orchestrator,sequence,smt}` (`7`) | Verbindet Dynamic-Object-Fields, Flash-Loan-Wrapper (`Cetus`/`NAVI`/`DeepBook`/`Scallop`/`Suilend`), Call-/Type-Graph, die `7` Sui-Oracles, Worker-Slots, PTB-Sequenzmutatoren und `(_ BitVec 256)`-Concolic ohne Belobog mit dem Controller. | `vm_execution_bridge.rs`, `external_frameworks/movy`, `prover_smt.rs` |
| **6. Externe CLI-Adapter (`adapters/*`)** | `decompiler` (`Revela`), `rust-fuzz` (`Movy`), `sui-compiler` (`--offline --lint`), `sui-prover` (`Boogie`), `sui-simulation` (`:9002/:9005`) (`5`) | Kapselt Subprozess-Aufrufe, Timeouts (`124`), fehlende Binaries (`127`) und übersetzt Ausgaben verlustfrei in `NormalizedExecutionResult`. | `framework_adapters.rs`, `vm_execution_bridge.rs` |
| **7. 6-Rollen-Forschungsschwarm (`agents/*`)** | `domain-curator`, `planner`, `specification-author`, `framework-specialist`, `skeptic`, `maintenance` (`6` im Root-Workspace) | Kognitive Aufgabenteilung: Kuratierung $\to$ Hypothesenplanung $\to$ formale Spezifikation $\to$ Werkzeugwahl $\to$ Skeptiker-Gegenkontrolle $\to$ Index-/Wartungsdisziplin. | Workspace-Tests & `asi_arch_swarm.py` |

---

### § 35.2 Alle `28` Module in `rust_controller/src/*.rs` — Vollständige Aufgaben- & Caller-Karte (`57k` Zeilen Safe-Rust)

| # | Modul (`rust_controller/src/`) | Zweck („Wofür ist das da?“) | Zentrale Schnittstellen (`Zeile`) | Aktiver Upstream $\to$ Downstream |
| :---: | :--- | :--- | :--- | :--- |
| **1** | [`lib.rs`](rust_controller/src/lib.rs) | Exportiert alle `28` Module inkl. `pub mod monitor;` & `bound_local_crates_count() == 28` (`F-27`). | `bound_local_crates_count()` | `Cargo.toml` $\to$ `main.rs`, Tests, `gitops_guard.py` |
| **2** | [`main.rs`](rust_controller/src/main.rs) | Zentraler `24/7`-Daemon: orchestriert `[DAEMON ITERATION]`, `[Gate-A DOF]`, `[GraphActionLoop]`, Inline-`:9005`-Drain & `[ClosedLoopReceipt]`. | `query_kuzu_w1_w10_structural_hints`, `verify_causal_witness_match` | SHM-Bus $\to$ Verifier $\to$ Receipts |
| **3** | [`vm_execution_bridge.rs`](rust_controller/src/vm_execution_bridge.rs) | Führt alle installierten Binaries (`movy`, `sui-prover`, `revela`, `skry`, `knowdit`, `sui`) mit aufgelösten Target-Pfaden und `--extra-sources` aus. | `KnowditEngineSummary` (`L54`), `build_movy_fuzz_snapshot_args` | `main.rs` $\to$ `NormalizedResult` |
| **4** | [`storage_router.rs`](rust_controller/src/storage_router.rs) | Single-Writer für `shadow_ipc_bus.sqlite3` (WAL), `Sophia III`, `HdcDeduplicator`, `enqueue_kuzu_writeback_edge` und Azure/GCP-Pfadauflösung. | `effective_ipc_dir`, `resolve_shadow_checkpoint_root` (`L604`) | Controller $\to$ SQLite WAL / SHM |
| **5** | [`invariant_synthesizer.rs`](rust_controller/src/invariant_synthesizer.rs) | Kompiliert Move-2024 Oracles (`shadow_oracle_<t>.move`), `#[ext(spec)]` und geerdetes `QF_BV256`-SMT2; rekombiniert bei Stagnation neue `373k`-Invarianten. | `AdaptiveInvariantMutationState`, `synthesize_recombined_oracle_and_smt2` | `PropertySpec` + Sheaf $\to$ `Movy`/`Prover`/`SMT` |
| **6** | [`parallax_fork.rs`](rust_controller/src/parallax_fork.rs) | Baut signaturfreie BCS `TransactionData::V1`-PTBs (`SplitCoins`, rekursive fail-closed `TypeTag`s) und prüft Unpatched (`:9002`) vs. Patched (`:9005`). | `FullForkPtbVerifier`, `extract_oracle_fields_from_bcs_149` | Kandidaten + `149B` Pyth $\to$ Gate C |
| **7** | [`mission_filter.rs`](rust_controller/src/mission_filter.rs) | Liest `leontief_atlas_priors.{sbf,arrow}` nativ in Safe-Rust (`0` JSON), prüft `Guard 1..5` und blockiert System-/Test-/Ungrounded-Ziele. | `parse_leontief_atlas_priors_sbf`, `match_leontief_prior_for_seed_with_fn` | `.sbf`/`.arrow` $\to$ `scheduler.rs` |
| **8** | [`multi_protocol_aggregator.rs`](rust_controller/src/multi_protocol_aggregator.rs) | Synthetisiert mehrstufige DeFi-Kompositionspfade (`FlashLoan -> Oracle -> Lending/DEX`) über alle `17` Protokolle. | `DynamicCascadeParetoReport` (`L127`) | `DualGraph` + `8` Couplings $\to$ `parallax_fork.rs` |
| **9–10** | [`scheduler.rs`](rust_controller/src/scheduler.rs) & [`scheduler_mmode.rs`](rust_controller/src/scheduler_mmode.rs) | UCB1-Strategie-/Tool-Auswahl (`IG/s`, Event-Soft-Reset) + persistentes `4D/10D MAP-Elites`-Archiv (`from_json` / `to_top_k_json`). | `StrategyFamilyBandit`, `MapElitesGrid4D` | Priors + Penalties $\to$ `(Mission, Arm)` |
| **11–12** | [`search_space_4d.rs`](rust_controller/src/search_space_4d.rs) & [`search_planner.rs`](rust_controller/src/search_planner.rs) | Verwaltet den `373.248` / `373.740` 4D-Funktions-Defekt-Raum, die `489` Kombinationen und Kaskaden-Reduktionspläne. | `compute_cascade_reduction` (`L115`) | Domänenkatalog $\to$ Scheduler |
| **13–15** | [`framework_adapters.rs`](rust_controller/src/framework_adapters.rs), [`property_spec.rs`](rust_controller/src/property_spec.rs), [`generated_invariants.rs`](rust_controller/src/generated_invariants.rs) | Übersetzt die `5` `KnowledgeStoreClass`-Speicher und `30` Defektklassen in konkrete `PropertySpec`-Vor-/Nachbedingungen und CLI-Flags. | `KnowledgeStoreClass` (`L40`) | `data/knowledge_stores` $\to$ Synthesizer |
| **16–17** | [`kuzu_cache.rs`](rust_controller/src/kuzu_cache.rs) & [`dual_graph.rs`](rust_controller/src/dual_graph.rs) | Zero-JSON Arrow-IPC-Stream-Reader für `kuzu_l2_w1_w10.arrow` (`W1..W11` Hints) und `dual_graph_projection_stream.arrow` (`V1->V2` Upgrade-Diff). | `parse_arrow_ipc_string_table` (`L188`), `diff_cross_package_upgrade` | `/dev/shm/shadow_ipc/*.arrow` $\to$ Planer |
| **18–20** | [`bandit_policy.rs`](rust_controller/src/bandit_policy.rs), [`validation_gate.rs`](rust_controller/src/validation_gate.rs), [`result_schema.rs`](rust_controller/src/result_schema.rs) | Erzwingt `reward = 0.0` bei Fehlern/Timeouts/Ungrounded, `bounded_e1_prior <= 0.20`, `StrictGateVerdict` (`E2 != E3`), RFC-8785 Key & Byte-SHA-256. | `validate_and_cap_leontief_e1_prior`, `bind_artifact_bytes_sha256` | Tool-Runs $\to$ Gate A–D |
| **21–28** | [`prover_smt.rs`](rust_controller/src/prover_smt.rs), [`accumulation_engine.rs`](rust_controller/src/accumulation_engine.rs), [`monitor.rs`](rust_controller/src/monitor.rs), [`offline_poc_bundle.rs`](rust_controller/src/offline_poc_bundle.rs), [`cloud_sync.rs`](rust_controller/src/cloud_sync.rs), [`cluster_coordinator.rs`](rust_controller/src/cluster_coordinator.rs), [`trigger_engine.rs`](rust_controller/src/trigger_engine.rs), [`cross_protocol_correlator.rs`](rust_controller/src/cross_protocol_correlator.rs) | Steuert `sui-prover`/`Z3`/`cvc5` (`Z3SeedFeedbackTransmuter`), `SignedU256` (`10` Metriken), Watchdog/RSS (`13` Frameworks), Offline-PoC-Bundles, Cloud-Sync, `6+8` Worker-Partitionierung und `E1 -> E2` Zweitzeugen-Trigger. | `SignedU256`, `RollingCrossProtocolWindow` | Kompletter Laufzeit-Lebenszyklus |

---

### § 35.3 Wofür ist `src/sui_audit_workflow/` (`26` `.py`), `edge_memory/` (`12` `.py`) & das `41`-Dateien Quality-Atlas-Ökosystem da?

1. **`src/sui_audit_workflow/` (`26` Module — Kognition, Mathematik, Anti-FP, MCP & OpenClaw):**
   - **Mathematik & Kartografie:** `nonlinear_graph_engine.py` (`8` Solver + `.sbf`/`.arrow` + Verifier-Parameterprojektion), `cartography_and_4maps.py` (`Program/State/Economic/Causal`-Maps + Receipt-Prüfer), `combinatorics_engine.py` (`373.740 -> 796` Multi-Tier-Generator), `triplet_matrix_and_control.py` (`30` Klassen & 4D-Kontext), `math_models.py` (`Markov S0..S8`, `P1–P8`).
   - **Anti-False-Positive & Formale Prüfung:** `anti_fp_gate.py` (`Gate A–D`), `defensive_math_and_antifp_guard.py` (Tri-State Non-Vacuity & Dual-Solver-Hashcheck), `anti_false_positive_validator.py`, `z3_formal_prover.py`, `property_spec.py`, `real_framework_runner.py`, `framework_execution_matrix.py`, `protocol_analyzers.py`.
   - **Infrastruktur, MCP & Kontingentschonung via `OpenClaw` (`:18790`):** `azure_paths.py` (Azure-First-Pfade), `mcp_server.py` (`14` lokale Tools in `sui-shadow-audit-local`), `openclaw_sol_client.py` + native CLI `openclaw agent --model shadow-foundry/gpt-6.2-astra --thinking ultra` / `shadow-foundry/model-router` (**`0 %` Antigravity-Quota** für tiefe Audits!), `gcp_cloud_bridge.py`, `adk_canonical_pipeline.py`, `asi_arch_swarm.py`, `memory_graph.py`, `scheduler.py`, `search_pipeline.py`, `knowledge_store.py`, `cli.py`.
2. **`edge_memory/` (`12` Module — Graph-Ingestion, Episodengedächtnis & Edge-GPU):**
   - `kuzu_cpg_engine.py` (Move-2024 CST/AST/CFG/CPG + `64-d` Arrow), `sync_unified_multi_graph.py` (Multi-Graph-Sync + `ingest_verified_finding_and_recompute_priors`), `live_graph_analytics_and_sheaf_mutator.py` (Katz-Leontief, Attack-Paths, kNN-Transfer), `sophia_episodic_memory.py`, `cognee_ecl_feedback.py`, `cognee_ecl_pipeline.py`, `graphnosis_engine.py`, `puma_symbolic_engine.py`, `jetson_shadow_daemon.py`, `init_jetson_edge.py`, `offline_timeseries_parity.py`, `recovery_loop.py`.
3. **Alle `41` Quality-Atlas- & Proaktiv-Leontief-Dateien (`research/*`):**
   - `research/quality_atlas/` (`20` Dateien: `atlas.py`, `evidence_cube.py`, `effort_leontief.py`, `five_conditions.py`, `release_learning.py`, `graph_engine_parity_smoke.py` + `9` Szenario-/Design-Dokumente + `5` Testsuiten), `research/atlas_batch_pilot/` (`3`), `research/version_map_pilot/` (`5`), `research/telemetry_presence_check/` (`3`) + die `10` gekoppelten Laufzeitmodule oben.

---

### § 35.4 Architekturzeichnung: Zusammenspiel Python-Kognition (`sui_audit_workflow` + `OpenClaw`) $\leftrightarrow$ Safe-Rust-Ausführung (`rust_controller` + `28` Crates)

```mermaid
flowchart LR
    subgraph OpenClaw["Kontingentfreie Tiefenanalyse (:18790)"]
        OC["openclaw agent — shadow-foundry/gpt-6.2-astra (--thinking ultra) & model-router"]
    end

    subgraph PyLayer["Python Kognitions-, Graph- & 8-Solver-Schicht"]
        QA["research/quality_atlas (41 Dateien) + cartography_and_4maps.py"]
        EM["edge_memory (12 Module: Kùzu CPG, Sophia III, Cognee, DuckPGQ)"]
        WF["src/sui_audit_workflow (26 Module: 8-Solver Leontief, 373k Generator, AntiFpGate, MCP)"]
    end

    subgraph RustLayer["Safe-Rust Ausführungskern (57k LOC, F-27 = 28 Crates)"]
        CR["16 crates/* + 7 crates_movy_adapted/* + 5 adapters/* + pub mod monitor"]
        CTL["rust_controller/src/*.rs (28 Module: MissionFilter, Synthesizer, Bridge, PARALLAX, Gate)"]
    end

    OC -.->|"Read-Only Architektur- & Spec-Gegenprobe"| WF
    QA --> WF
    EM --> WF
    WF -->|"/dev/shm/shadow_ipc/*.{sbf,arrow,sqlite3}"| CTL
    CR --> CTL
    CTL -->|"Receipts, Episoden & SUPPORTS/REFUTES"| EM
```

---

### § 35.5 Rolle des Sui-Audit-MCP (`suiAuditLocal` / `sui-shadow-audit-local`) & Abgrenzung zu Laufzeit-Evidenz (PKG-74)

1. **Rolle, Schutzgrenzen & Aufgabenbereich:**
   - Der lokale MCP-Server `suiAuditLocal` (in FastMCP und Konfigurationen auch `sui-shadow-audit-local` genannt, implementiert in [`src/sui_audit_workflow/mcp_server.py`](../../../src/sui_audit_workflow/mcp_server.py)) dient ausschließlich der **Validierung beschränkter JSON-Artefakte gegen `.github/schemas/*.schema.json` für externe Offline-Disclosure-Pakete** (`audit-run.schema.json`, `candidate-finding.schema.json`, `validation-result.schema.json`).
   - Er besitzt im Standardbetrieb **strikt keine Shell-, Schreib- oder Netzwerk-Fähigkeiten**: [`_require_mcp_mutation_or_network_opt_in`](../../../src/sui_audit_workflow/mcp_server.py#L133-L174) (`SHADOW_MCP_READONLY_DEFAULT`, `PKG-78C`) blockiert technisch alle `7` mutierenden/Netzwerk-/Pipeline-MCP-Tools fail-closed, solange nicht explizit `SHADOW_MCP_ALLOW_MUTATIONS=1` gesetzt ist; für den autonomen internen Python-/Rust-Regelkreis wird `suiAuditLocal` zu **`0 %`** benötigt (`0` Aufrufer im Hot-Path).
   - **Klarstellung der Beweiskraft:** Seine Ausgabe ist **reine Datenintegritätsprüfung** (Schema-Validität). Sie belegt weder eine Autorisierung noch die sachliche Richtigkeit eines Fundes und ist **niemals ein Finding und niemals E1-, E2- oder E3-Evidenz**!
   - Die internen V13-Laufzeitverträge, Ausführungs-Events und Verifikations-Gates auf GCP/Azure werden separat und verbindlich durch [`config/system-contracts.json`](../../../config/system-contracts.json) geregelt.

2. **Bestandsaufnahme: Vorkommen in `docs/` und `scripts/`, die MCP-Validierung oder -Tools fälschlich als Evidenz/Findings darstellen (Read-Only Scan):**
   - **`scripts/shadow_pc_node.py` (Zeile 382):** Bettet `"strict_output_schema": "candidate-finding.schema.json"` in MinimalAiContextPackets ein und suggeriert Schemakonformität als Finding-Qualitätskriterium.
   - **`scripts/_archive_202611/cluster_return_channel.py` (Zeile 226):** Nutzt `"strict_output_schema": "candidate-finding.schema.json"` im Return-Channel für Bounties.
   - **`scripts/_archive_202611/sync_all_findings_to_cluster.py` (Zeile 232) & `sync_cluster_docs_and_all_bounties.py` (Zeile 232):** Setzen `candidate-finding.schema.json` als Pflichtschema für Cluster-Sync verifizierter Findings.
   - **`docs/ANLEITUNG_UND_MASTER_ROADMAP.md`:** Stellt Schemavalidierung in `.github/schemas/` als Evidenz-Gating für 4D-Kandidaten dar.
   - **`docs/08_UNIFIED_GRAPH_STORAGE_AND_ANTIFP_BLUEPRINT.md`:** Beschreibt `sui-shadow-audit-local` mit `get_verified_bounty_candidates` als direkten Abrufkanal verifizierter Bounties.
   - **`docs/10_DOMAENENWISSEN_SILAEREN_BUCKETS_COGNEE_KUZU_SOPHIA3_NEO4J_BQ_SPANNER_LOOP.md`:** Koppelt `sui-shadow-audit-local` direkt an den Finding-Echtzeit-Regelkreis.
   - **`docs/48_MASTER_IMPLEMENTATION_PLAN_64GB_VM_CONSOLIDATION_AND_LIVE_MCP_TELEMETRY.md`:** Führt hypothetisches Tool `get_live_vm_and_belobog_telemetry` im MCP-Server als Telemetrie-Beweis.
   - **`docs/70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md`:** Behauptet MCP-Tools wie `orchestrate_movy_full_capabilities` und `run_bigquery_ai_ml_suite` als Finding-Generatoren.
   - **`docs/SWARM_ZERO_SHOT_BOOTSTRAP.md` / `docs/COMPLETE_CONVERSATION_HISTORY.md`:** Verknüpft MCP-Tools mit Zero-Shot-Bootstrap und Fund-Verifikation.
   - **`docs/Optimierte Move-Verifikations- & Cloud-Pipeline.md`:** Bezeichnet MCP-Host als Pipeline für verifizierte Graph-Knoten.

