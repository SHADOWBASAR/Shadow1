## Kapitel 35: Vollständige Modul- & Schnittstellenkarte von `rust_controller` (`28` `.rs`-Module), `sui_audit_workflow` (`26` `.py`-Module), `edge_memory` (`12` `.py`-Module) & `OpenClaw` (`:18790`) (`v14.0`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** [`docs/plans/sections/CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md`](docs/plans/sections/CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md)  
> **Zugehörige Verträge & Einstiege:** [`rust_controller/src/lib.rs`](rust_controller/src/lib.rs) &bull; [`src/sui_audit_workflow/mcp_server.py`](src/sui_audit_workflow/mcp_server.py) &bull; [`src/sui_audit_workflow/openclaw_sol_client.py`](src/sui_audit_workflow/openclaw_sol_client.py) &bull; [`schemas/sqlite_ipc_bus_8tables.sql`](schemas/sqlite_ipc_bus_8tables.sql)

### § 35.1 Alle `28` Module in `rust_controller/src/*.rs` — Exakte Zeilen-, Struktur- & Schnittstellenmatrix

Gemäß `AGENTS.md` §2.3 dürfen in `rust_controller/src/` keine ungeprüften Schattenmodule ohne realen Aufrufer, Unit-Test und Coordinator-Freigabe angelegt werden. Alle **28 produktiven `.rs`-Dateien** (`57.068` Zeilen Safe-Rust) greifen über klar definierte Typen ineinander:

| # | Rust-Modul (`rust_controller/src/`) | Umfang | Zentrale Typen & Funktionen (`Zeile`) | Eingabe-Schnittstelle | Ausgabe-Schnittstelle / Consumer |
| :--- | :--- | :---: | :--- | :--- | :--- |
| **1** | [`lib.rs`](rust_controller/src/lib.rs) | `89 Z.` | `pub mod monitor;` + Re-Exports aller Module + `bound_local_crates_count() -> 28` | `Cargo.toml` (`28` Pfad-Crates) | Binärziel `main.rs`, Integrationstests & `gitops_guard.py` |
| **2** | [`main.rs`](rust_controller/src/main.rs) | `10.016 Z.` | Daemon-Hauptschleife `[DAEMON ITERATION k]`, `[Gate-A DOF]` (`L2485`), `[GraphActionLoop]`, `[ClosedLoopReceipt]` | CLI-Flags, `SHADOW_*`-Env, `/dev/shm/shadow_ipc/*` | Steuert alle Subsysteme, schreibt Receipts & Metriken |
| **3** | [`vm_execution_bridge.rs`](rust_controller/src/vm_execution_bridge.rs) | `7.930 Z.` | `KnowditEngineSummary` (`L54`), Subprozess-Supervisor für `movy`, `sui-prover`, `revela`, `skry`, `knowdit`, `sui` | Aufgelöste Target-Pfade (`/srv/shadow/ref/move_targets`), Tool-Parameter | `NormalizedResult` an `result_schema.rs` & `storage_router.rs` |
| **4** | [`storage_router.rs`](rust_controller/src/storage_router.rs) | `6.994 Z.` | `SophiaMissionKey` (`L28`), `resolve_shadow_checkpoint_root` (`L604`), `StorageRouterConfig::from_env` (`L626`) | `NormalizedResult`, Episoden, IPC-Events | `shadow_ipc_bus.sqlite3` (WAL), `asi_arch_memory.db`, Telemetrie-Spiegel |
| **5** | [`invariant_synthesizer.rs`](rust_controller/src/invariant_synthesizer.rs) | `4.505 Z.` | Grounded Move-Spec- & `QF_BV256`-SMT2-Synthesizer (`L565`), `AdaptiveInvariantMutation` | `PropertySpec`, CPG-/Knowdit-Fakten, Gegenbeispiele | Kompilierbare Move-Specs (`sui-prover`) & `.smt2` (`z3`/`cvc5`) |
| **6** | [`parallax_fork.rs`](rust_controller/src/parallax_fork.rs) | `3.630 Z.` | Signaturfreie BCS `TransactionData::V1`-PTB-Builder, `SplitCoins`/`MergeCoins`, `:9002/:9005` Tonic HTTP/2 gRPC | Multi-Protokoll-Kandidaten, `149B` Pyth-Feeds, Objekt-IDs | Move-VM Execution-Receipts + gekoppelte Patched-Negative-Control |
| **7** | [`mission_filter.rs`](rust_controller/src/mission_filter.rs) | `3.249 Z.` | `is_rejected_system_or_test_address` (`L120`), `parse_leontief_atlas_priors_sbf`, `match_leontief_prior_for_seed_with_fn` (`L446`) | `leontief_atlas_priors.sbf` / `.arrow`, Mission-Kandidaten | Gefilterte, geerdete Missionen (`GUARDRAIL_BLOCKED` bei ungrounded Targets) |
| **8** | [`multi_protocol_aggregator.rs`](rust_controller/src/multi_protocol_aggregator.rs) | `2.539 Z.` | `DynamicCascadeParetoReport` (`L127`), `[CrossProtocolPtbSynthesis]` über `17` Protokolle | `codex_model_router_8_couplings_specs.json`, Dual-Graph | Komponierte Flash-Loan $\to$ Oracle $\to$ Lending/DEX PTB-Pläne |
| **9** | [`scheduler.rs`](rust_controller/src/scheduler.rs) | `2.093 Z.` | `StrategyFamilyBandit` (`L246`), Discounted UCB1 + Informationsgewinn pro Sekunde (`IG/s`) | `bandit_policy.rs`, `cognee_penalty`, `sophia_skipped` | Nächste `(Mission, ToolArm)`-Zuweisung |
| **10** | [`search_space_4d.rs`](rust_controller/src/search_space_4d.rs) | `1.926 Z.` | `373.248` / `373.740` 4D-Funktions-Defekt-Suchraum (`L79`), `HdcSignature4096`-Nachbarschaft | `advanced_domain_catalog.json`, `canonical_defect_taxonomy.json` | Typgültige `(Funktion x Defektklasse x Kanal x Rolle)`-Koordinaten |
| **11** | [`framework_adapters.rs`](rust_controller/src/framework_adapters.rs) | `1.700 Z.` | `enum KnowledgeStoreClass` (`L40`), Adapter-Verträge für alle `14` Register-Frameworks | `config/frameworks.json`, `5` Knowledge-Stores | Deterministische CLI-Argumentvektoren & Capability-Masken |
| **12** | [`generated_invariants.rs`](rust_controller/src/generated_invariants.rs) | `1.437 Z.` | Typgeprüfte Invarianten-Familien (`Conservation`, `Monotonicity`, `NoUnauthorizedDrain`, `RoundingBound`) | Domänenkatalog & Protokollprofile | Parametrisierte `PropertySpec`-Instanzen |
| **13** | [`kuzu_cache.rs`](rust_controller/src/kuzu_cache.rs) | `1.360 Z.` | `parse_arrow_ipc_string_table` (`L188`), `KuzuHintCache` (`L507`) | `/dev/shm/shadow_ipc/kuzu_l2_w1_w10.arrow` + `kuzu_l2_shm_index.schema.json` | O(1) In-Memory Struktur-Hints (`[KuzuCache] outcome=FreshIndex`) |
| **14** | [`property_spec.rs`](rust_controller/src/property_spec.rs) | `1.314 Z.` | Kanonische `PropertySpec`-Repräsentation (`L218`), Vor-/Nachbedingungen & Zeugenanforderungen | `generated_invariants.rs`, `agents/specification-author` | Gemeinsame Zwischensprache für `movy`, `sui-prover` und `z3`/`cvc5` |
| **15** | [`dual_graph.rs`](rust_controller/src/dual_graph.rs) | `1.096 Z.` | Rust-Dual-Graph (`DualGraphNode` / `DualGraphEdge`), liest `dual_graph_projection_stream.arrow` | `/dev/shm/shadow_ipc/dual_graph_projection_stream.arrow` (`174` Rows) | Pfadgewichte & Kopplungsnachbarn für `search_planner.rs` |
| **16** | [`search_planner.rs`](rust_controller/src/search_planner.rs) | `1.089 Z.` | `compute_cascade_reduction` (`L115`), Interventions- und Ablationsplaner | `dual_graph.rs`, Leontief-Adjoint $y$ | Priorisierte Angriffs-/Verteidigungshypothesen |
| **17** | [`bandit_policy.rs`](rust_controller/src/bandit_policy.rs) | `887 Z.` | `validate_and_cap_leontief_e1_prior` (`L117`, Cap $\le 0.20$), `0.0`-Reward-Sperre für Fehler/Timeouts | `NormalizedResult`, Leontief-Snapshot, Cognee-Penalties | Verhindert Belohnungs-Halluzination (`record_pull = false` bei Infra-Fehlern) |
| **18** | [`scheduler_mmode.rs`](rust_controller/src/scheduler_mmode.rs) | `865 Z.` | `MapElitesGrid4D` (`L158`), Qualitäts-Diversitäts-Archiv über Verifikationsmodi | Verifizierte Laufmetriken & Strukturmerkmale | Verhindert Kollaps auf reines Fuzzing („Warum wird fast nur gefuzzt?“-Fix) |
| **19** | [`prover_smt.rs`](rust_controller/src/prover_smt.rs) | `842 Z.` | Direkte Steuerung von `sui-prover` + `boogie` sowie `z3`/`cvc5` Dual-Solver-Rennen | `invariant_synthesizer.rs` | Formale Beweise (`ProvedUnderAssumptions`) oder konkrete Gegenbeispiele (`Disproved`) |
| **20** | [`result_schema.rs`](rust_controller/src/result_schema.rs) | `832 Z.` | `NormalizedResult`, `build_checkpoint_descriptor` (`L533`, Azure-first Fix), `apply_phi_anti_fp_filter` (`L577`), `StrictGateVerdict` (`L710`) | Rohe Tool-Ausgaben + Patched-Control-Ergebnis | Strikte Trennung `E1` vs. `E2` (`TECHNICAL_WITNESS_SUB_THRESHOLD`) vs. `E3` (`> $100`) |
| **21** | [`cloud_sync.rs`](rust_controller/src/cloud_sync.rs) | `655 Z.` | Asynchroner Telemetrie- & Artefakt-Mirror (GCP `shadow-511912` / Azure Log Analytics) | Lokale Outbox-Receipts | Nicht-blockierender Cloud-Export (`0` Hot-Path-Stall) |
| **22** | [`accumulation_engine.rs`](rust_controller/src/accumulation_engine.rs) | `597 Z.` | Überlaufsichere `SignedU256`- & `Q64.64`-Festkomma-Arithmetik (`L12`), `10` Akkumulationsmetriken | Multi-Step-Rundungs- & Reserve-Deltas | Präzise Drift-Erkennung ohne `i64`-Overflow |
| **23** | [`monitor.rs`](rust_controller/src/monitor.rs) | `476 Z.` | Geschütztes Laufzeit- & Ressourcen-Monitoring (`pub mod monitor;` unter `F-27`) | Worker-Heartbeats, RSS/SHM-Füllstand | Backpressure, Watchdog-Metriken & Exporter-Signale |
| **24** | [`offline_poc_bundle.rs`](rust_controller/src/offline_poc_bundle.rs) | `395 Z.` | Reproduzierbarer Offline-PoC-Bundler (Seed + Checkpoint-Deskriptor + Patched-Control-Beweis) | Qualifizierte `E2`/`E3`-Kandidaten | Deterministisch prüfbares Nachweispaket für `@verifier` & Owner |
| **25** | [`cluster_coordinator.rs`](rust_controller/src/cluster_coordinator.rs) | `349 Z.` | Work-Stealing & Slot-Partitionierung über `PRODUCTION_AZURE` (`6` Worker) & `PRODUCTION_GCP` (`8` Worker) | Aktive Knoten-Profile | Kollisionsfreie Target-Aufteilung |
| **26** | [`trigger_engine.rs`](rust_controller/src/trigger_engine.rs) | `348 Z.` | Ereignisgesteuerte Eskalation von statischen Hints (`E1`) zu formalen/dynamischen Zweitzeugen | Neue `StaticDatalogFactNode` / Sheaf-Spannungen | Startet gezielte Zweitfamilien-Läufe für `2-Witness`-Prüfung |
| **27** | [`validation_gate.rs`](rust_controller/src/validation_gate.rs) | `318 Z.` | Vor- und Nachlauf-Validierung (`Gate A` Kalibrier-Trennung, `Rule 8` `balance::join`-Ausschluss, `Gate D` Circuit-Breaker) | `NormalizedResult` + Manifest | Blockiert Schein-Findings vor Persistenz |
| **28** | [`cross_protocol_correlator.rs`](rust_controller/src/cross_protocol_correlator.rs) | `271 Z.` | `RollingCrossProtocolWindow` (`L60`) für zeitlich/kausal gekoppelte Protokollpfade | `max_plus_gain` & Oracle-Abhängigkeiten | Priorisiert mehrstufige DeFi-Kompositionsrisiken |

---

### § 35.2 Vollständige Python-Kognitionsschicht: `src/sui_audit_workflow/` (`26` Module), `edge_memory/` (`12` Module), `research/quality_atlas/` & `OpenClaw` (`:18790`)

Während Rust strikt die deterministische Hochgeschwindigkeits-Ausführung verantwortet, bündelt Python die **Kognition, Multi-Graph-Synchronisation, 7-Solver-Mathematik, MCP-Werkzeuge und OpenClaw-Delegation**:

1. **Kernpaket `src/sui_audit_workflow/` (`26` Module):**
   - **Pfad- & Umgebungsauflösung:** [`azure_paths.py`](src/sui_audit_workflow/azure_paths.py) (`107 Z.`, `resolve_repo_root`, `resolve_data_root`, `resolve_move_targets_dir` — Azure-first `/srv/shadow/prod` & `/srv/shadow/ref` vor GCP `/mnt/disks/shadow-data`).
   - **Nichtlineare Mathematik & Suchraum:** [`nonlinear_graph_engine.py`](src/sui_audit_workflow/nonlinear_graph_engine.py) (`1.846 Z.`, 7 Solver + `.sbf`/`.arrow`-Writer + `project_decoupled_verifier_search_parameters`), [`combinatorics_engine.py`](src/sui_audit_workflow/combinatorics_engine.py) (`3.084 Z.`), [`triplet_matrix_and_control.py`](src/sui_audit_workflow/triplet_matrix_and_control.py) (`1.854 Z.`, `30` Defektklassen & 4D-Kontext), [`math_models.py`](src/sui_audit_workflow/math_models.py) (`537 Z.`, Markov/OU/Kelly/Hawkes), [`cartography_and_4maps.py`](src/sui_audit_workflow/cartography_and_4maps.py) (`781 Z.`).
   - **Anti-FP, Formale Prüfung & Framework-Matrix:** [`defensive_math_and_antifp_guard.py`](src/sui_audit_workflow/defensive_math_and_antifp_guard.py) (`814 Z.`), [`anti_false_positive_validator.py`](src/sui_audit_workflow/anti_false_positive_validator.py) (`368 Z.`), [`anti_fp_gate.py`](src/sui_audit_workflow/anti_fp_gate.py) (`348 Z.`), [`z3_formal_prover.py`](src/sui_audit_workflow/z3_formal_prover.py) (`992 Z.`), [`property_spec.py`](src/sui_audit_workflow/property_spec.py) (`431 Z.`), [`framework_execution_matrix.py`](src/sui_audit_workflow/framework_execution_matrix.py) (`1.016 Z.`), [`real_framework_runner.py`](src/sui_audit_workflow/real_framework_runner.py) (`822 Z.`), [`protocol_analyzers.py`](src/sui_audit_workflow/protocol_analyzers.py) (`412 Z.`), [`scheduler.py`](src/sui_audit_workflow/scheduler.py) (`281 Z.`).
   - **MCP, Schwarm, Cloud & OpenClaw-Kontingentschonung:** [`mcp_server.py`](src/sui_audit_workflow/mcp_server.py) (`1.729 Z.`, stellt den lokalen MCP-Server `sui-shadow-audit-local` mit `14` Tools bereit), [`adk_canonical_pipeline.py`](src/sui_audit_workflow/adk_canonical_pipeline.py) (`1.347 Z.`), [`memory_graph.py`](src/sui_audit_workflow/memory_graph.py) (`2.070 Z.`), [`gcp_cloud_bridge.py`](src/sui_audit_workflow/gcp_cloud_bridge.py) (`1.070 Z.`), [`asi_arch_swarm.py`](src/sui_audit_workflow/asi_arch_swarm.py) (`868 Z.`), [`search_pipeline.py`](src/sui_audit_workflow/search_pipeline.py) (`205 Z.`), [`knowledge_store.py`](src/sui_audit_workflow/knowledge_store.py) (`72 Z.`), [`cli.py`](src/sui_audit_workflow/cli.py) (`329 Z.`).
   - **Direkte `OpenClaw`-Nutzung zur Token-/Kontingentschonung ([`openclaw_sol_client.py`](src/sui_audit_workflow/openclaw_sol_client.py), `583 Z.`):** Verbindet lokal auf `127.0.0.1:18790` (`/health` live) ausschließlich gegen die Azure-Foundry-Modelle **`shadow-foundry/gpt-6.2-astra`** und **`shadow-foundry/model-router`** (**0 Gemini-Modelle in OpenClaw**, `timeout_seconds >= 120` über `Start-OpenClawMcp.ps1`). Detaillierte Code-Audits, Spec-Gegenprüfungen und Batch-Analysen werden über `OpenClawSolClient` ausgelagert, um das Antigravity-Editor-Kontingent zu schonen, ohne jemals `.dpapi`-Geheimnisse direkt zu lesen.
2. **Multi-Graph- & Gedächtnispaket `edge_memory/` (`12` Module):**
   - [`kuzu_cpg_engine.py`](edge_memory/kuzu_cpg_engine.py) (`6.309 Z.`), [`sync_unified_multi_graph.py`](edge_memory/sync_unified_multi_graph.py) (`6.126 Z.`), [`live_graph_analytics_and_sheaf_mutator.py`](edge_memory/live_graph_analytics_and_sheaf_mutator.py) (`2.393 Z.`), [`puma_symbolic_engine.py`](edge_memory/puma_symbolic_engine.py) (`1.181 Z.`), [`cognee_ecl_pipeline.py`](edge_memory/cognee_ecl_pipeline.py) (`667 Z.`), [`sophia_episodic_memory.py`](edge_memory/sophia_episodic_memory.py) (`567 Z.`), [`jetson_shadow_daemon.py`](edge_memory/jetson_shadow_daemon.py) (`484 Z.`), [`cognee_ecl_feedback.py`](edge_memory/cognee_ecl_feedback.py) (`478 Z.`), [`graphnosis_engine.py`](edge_memory/graphnosis_engine.py) (`453 Z.`), [`init_jetson_edge.py`](edge_memory/init_jetson_edge.py) (`336 Z.`), [`offline_timeseries_parity.py`](edge_memory/offline_timeseries_parity.py) (`190 Z.`), [`recovery_loop.py`](edge_memory/recovery_loop.py) (`137 Z.`).
3. **4-Maps Quality Atlas `research/quality_atlas/` (`6` Kernmodule + `5` Testsuiten):**
   - [`atlas.py`](research/quality_atlas/atlas.py) (`159 Z.`), [`effort_leontief.py`](research/quality_atlas/effort_leontief.py) (`310 Z.`), [`evidence_cube.py`](research/quality_atlas/evidence_cube.py) (`63 Z.`), [`five_conditions.py`](research/quality_atlas/five_conditions.py) (`130 Z.`), [`graph_engine_parity_smoke.py`](research/quality_atlas/graph_engine_parity_smoke.py) (`76 Z.`), [`release_learning.py`](research/quality_atlas/release_learning.py) (`704 Z.`, `FixedShareDiscountedHedgeCalibrator`).

---

### § 35.3 Architekturzeichnungen: Interner Modulfluss in `rust_controller` & Kopplung mit `sui_audit_workflow` / `OpenClaw`

```mermaid
flowchart TD
    subgraph Ingest["SHM-Eingang (/dev/shm/shadow_ipc/)"]
        I1["kuzu_cache.rs + dual_graph.rs (Arrow Stream Reader)"]
        I2["mission_filter.rs (SHADOW_SBF_V1 + Ungrounded-Guardrail)"]
        I3["search_space_4d.rs (373.248 Funktions-Defekt-Raum)"]
    end

    subgraph Plan["Planung, Bandit & Invarianten-Synthese"]
        P1["scheduler.rs + scheduler_mmode.rs + bandit_policy.rs"]
        P2["search_planner.rs + multi_protocol_aggregator.rs + cross_protocol_correlator.rs"]
        P3["property_spec.rs + generated_invariants.rs + invariant_synthesizer.rs"]
    end

    subgraph Run["Deterministische Ausführung & 4-Gate-Prüfung"]
        R1["framework_adapters.rs + vm_execution_bridge.rs"]
        R2["prover_smt.rs (sui-prover, Boogie, Z3, cvc5)"]
        R3["parallax_fork.rs (:9002/:9005 BCS PTB + Patched Control)"]
        R4["accumulation_engine.rs + validation_gate.rs + result_schema.rs"]
    end

    subgraph Out["Persistenz, PoC-Bundling & Telemetrie"]
        O1["storage_router.rs (SQLite WAL + Sophia III)"]
        O2["offline_poc_bundle.rs + monitor.rs + cloud_sync.rs"]
    end

    I1 --> P2
    I2 --> P1
    I3 --> P1
    P1 --> P3
    P2 --> P3
    P3 --> R1
    P3 --> R2
    P3 --> R3
    R1 --> R4
    R2 --> R4
    R3 --> R4
    R4 --> O1
    R4 --> O2
```

```mermaid
flowchart LR
    subgraph PyCog["Python Kognition (sui_audit_workflow + edge_memory + quality_atlas)"]
        C1["kuzu_cpg_engine.py + sync_unified_multi_graph.py (6 Graphen)"]
        C2["nonlinear_graph_engine.py + effort_leontief.py + release_learning.py"]
        C3["mcp_server.py (14 lokale MCP-Tools: sui-shadow-audit-local)"]
        C4["openclaw_sol_client.py -> 127.0.0.1:18790 (gpt-6.2-astra / model-router)"]
    end

    subgraph RustExec["Safe-Rust Ausführung (rust_controller + 28 Crates)"]
        E1["main.rs Daemon + 6/8 Movy Worker + 10 Verifier-Binaries"]
    end

    C1 -->|"Arrow IPC Streams"| E1
    C2 -->|"SHADOW_SBF_V1 + Arrow File v2"| E1
    C4 -->|"Kontingentschonende Spec- & Kopplungsanalyse"| C2
    E1 -->|"shadow_ipc_bus.sqlite3 + asi_arch_memory.db"| C1
    C3 -.->|"Read-Only Schema- & Telemetrie-Inspektion"| E1
```
