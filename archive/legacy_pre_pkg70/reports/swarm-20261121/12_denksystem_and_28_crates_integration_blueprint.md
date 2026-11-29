# Vollständiger Denksystem-Befund & `PKG-15` Integrations-Blueprint (28 Lokale Rust-Crates + `monitor.rs` + Python 10-Layer ASI-Arch + `edge_memory` + Agenten-System)

- **Spezialist:** `denksystem-check` (STRIKT READ-ONLY)
- **Datum:** 2026-11-22
- **Auftrag:** Board `#72` — Vollständige Prüfung des gesamten kognitiven Denksystems:
  1. Alle **28 lokalen Rust-Crates** (`crates/*` 16, `crates_movy_adapted/*` 7, `adapters/*` 5) + `rust_controller/src/monitor.rs` + 6 Agenten-Crates (`agents/*`), insbesondere die 8 in `PKG-09` (`549c99e`) ausgehängten Crates und `pub mod monitor;`.
  2. Alle **25 Python-Denksystem-Module** in `src/sui_audit_workflow/*.py` und **11 Gedächtnis-/Graph-Module** in `edge_memory/*.py` samt ihrer Einbindung in den Live-Zyklus (`scripts/shadow_movy_l0_l9_engine.py` und `scripts/movy_dual_solver_sync_orchestrator.py`).
  3. Alle **Agenten-Definitionen** im Projekt (`agents/*`, `.github/agents/*`, `C:/Users/User/.codex/agents/*`, `C:/Users/User/.openclaw-shadow-clean-20261111/workspaces/*`, `.agents/skills/*`).

---

## 1. Teil 1: Audit aller 28 lokalen Rust-Crates + `monitor.rs` & Exakter `PKG-15` Integrationsplan

### 1.1 Fehleranalyse zu `PKG-09` (`549c99e`)
In Commit `549c99e` (`PKG-09`) wurden in [rust_controller/Cargo.toml](file:///C:/Users/User/Desktop/Shadow1/rust_controller/Cargo.toml#L13-L60) und [rust_controller/src/lib.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/lib.rs#L1-L72) **8 lokale Crates** (`shadow-capability-registry`, `shadow-evidence-store`, `shadow-graph-model`, `shadow-graph-projection`, `shadow-graph-store`, `shadow-observability`, `shadow-search-planner`, `movy_adapter_graph`) sowie `pub mod monitor;` auskommentiert und `bound_local_crates_count()` von **28 auf 20** reduziert.
- **Warum das ein Architekturfehler war:** Diese 8 Crates + `monitor.rs` repräsentieren zentrale Bausteine des kognitiven Denksystems (Framework-Capability-Profile, Zero-Copy-Checkpoint-Deskriptoren, 7-Stufen-AssertionStatus & ProvenanceMetadata, 0-Token Bit-Vektor-Erreichbarkeitsprojektion, 5-Wissens-Store-Routing, Telemetrie-Spans & Markov-Verfügbarkeits-Konstanten, 3-Tier-Kaskadenreduktion $\Omega_{\text{raw}}=4060 \to 796$ + `CallGraphReachability` für `public(package)`/`private`-Helfer, Movy-Call/Type-Graph-Parser sowie Live-VM-Telemetrie `:9090`).
- **Vorgabe des Inhabers für `PKG-15`:** Kein Aushängen oder Löschen! Alle 28 lokalen Crates + `pub mod monitor;` müssen in `rust_controller/Cargo.toml` und `rust_controller/src/lib.rs` (`bound_local_crates_count() == 28`) aktiv sein **und** mit echten funktionalen Callern (`Quelle → Caller → Eingabe → Verarbeitung → Ausgabe → Writer → Leser → nächste Entscheidung`) in `rust_controller/src/` verdrahtet werden.

---

### 1.2 Die 8 in `PKG-09` ausgehängten Crates + `monitor.rs`: Exporte & `PKG-15` Call-Sites

#### (1) `crates/capability-registry` (`shadow_capability_registry`)
- **Datei:** [crates/capability-registry/src/lib.rs](file:///C:/Users/User/Desktop/Shadow1/crates/capability-registry/src/lib.rs#L1-L40)
- **Exportierte Typen:**
  - `pub enum VerificationFramework`: `ConcolicConcolic`, `MovyFuzzer`, `AsymptoticSuiProver`, `BoogieZ3Cvc5Smt`, `CertoraCvlm`, `RevelaSuiDecompiler`, `ParallaxSuiFork`, `SkryTreeSitterMove`, `SuiGrpcEdss`, `CargoFuzzLibFuzzer`.
  - `pub struct CapabilityProfile`: `{ pub framework: VerificationFramework, pub solver_family: String, pub reliability_score: f64, pub timeout_secs: u64, pub oracle_hole: String, pub swarm_mitigation: String }`.
- **Exakte `PKG-15` Integration in `rust_controller/src/`:**
  1. **[rust_controller/src/framework_adapters.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/framework_adapters.rs#L48-L185) (`ToolArm` & `UnifiedFrameworkController`):**
     - Implementiere `pub fn capability_profile(&self) -> shadow_capability_registry::CapabilityProfile` auf `ToolArm`, das jeden der 8 kanonischen Arme (`SkryStatic`, `SuiProverSpec`, `MovyHavocConcolic`, `Z3Cvc5Smt`, `CvlmCertora`, `RevelaDecompiler`, `ParallaxFork`, `SuiGrpcLive`) auf das zugehörige `VerificationFramework` und dessen `CapabilityProfile` (`solver_family`, `reliability_score`, `timeout_secs`, `oracle_hole`, `swarm_mitigation`) abbildet.
     - Nutze `arm.capability_profile().timeout_secs` als kanonischen Timeout-Fallback in `UnifiedFrameworkController` und logge `oracle_hole` + `swarm_mitigation` bei Timeout/Inconclusive-Runs für den nächsten Eskalationsarm.
  2. **[rust_controller/src/bandit_policy.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/bandit_policy.rs#L112-L215) & [rust_controller/src/multi_protocol_aggregator.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/multi_protocol_aggregator.rs#L180-L310):**
     - Nutze `arm.capability_profile().reliability_score` und `solver_family` in `MultiProtocolAggregator`, um bei der 2-Zeugen-Korrelation (`has_two_independent_witnesses`) die Disjunktheit der `solver_family` (`STATIC_CPG`, `DYNAMIC_FUZZ_CONCOLIC`, `FORMAL_BOOGIE_SMT`, `FORK_SIMULATION`) über `shadow_capability_registry::CapabilityProfile` zu verifizieren und die Bayes-Prior-Gewichtung zu kalibrieren.
- **8-Glieder-Kette:** `crates/capability-registry` → `ToolArm::capability_profile()` (`framework_adapters.rs` / `multi_protocol_aggregator.rs`) → `ToolArm` → Mapping auf `VerificationFramework` & `CapabilityProfile` → `(solver_family, reliability_score, timeout_secs, swarm_mitigation)` → `UnifiedFrameworkController` / `MultiProtocolAggregator` → `BanditPolicy` / `ValidationGate` → Nächste Arm-Auswahl & 2-Zeugen-Unabhängigkeitsprüfung.

#### (2) `crates/evidence-store` (`shadow_evidence_store`)
- **Datei:** [crates/evidence-store/src/lib.rs](file:///C:/Users/User/Desktop/Shadow1/crates/evidence-store/src/lib.rs#L1-L72)
- **Exportierte Konstanten & Typen:**
  - `pub const CHECKPOINT_FULL_SHM_ROOT: &str = "/dev/shm/shadow/checkpoint_full";`
  - `pub const CHECKPOINT_FULL_SSD_ROOT: &str = "/mnt/disks/shadow-data/checkpoint_full";`
  - `pub enum ExecutionStatus`: `Completed`, `Timeout { elapsed_seconds: u64 }`, `Failed { error_message: String }`, `Unsupported { feature: String }`.
  - `pub enum PropertyStatus`: `NoViolationObserved { iterations: u64 }`, `ViolationCandidate { counterexample_digest: String }`, `ProvedUnderAssumptions { proof_hash: String }`, `Disproved { concrete_input: String }`, `Inconclusive { reason: String }`.
  - `pub struct ZeroCopyCheckpointDescriptor`: `{ pub checkpoint_seq: u64, pub epoch: u64, pub shm_root: String, pub read_only_protected: bool, pub shared_objects_count: usize, pub dynamic_fields_count: usize }`.
- **Exakte `PKG-15` Integration in `rust_controller/src/`:**
  1. **[rust_controller/src/vm_execution_bridge.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/vm_execution_bridge.rs#L110-L245) & [rust_controller/src/main.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/main.rs#L1808-L1945) (`validate_and_stage_gate_a_objects`):**
     - Konstruiere vor jedem Movy-/PARALLAX-Lauf einen `shadow_evidence_store::ZeroCopyCheckpointDescriptor` unter Prüfung von `CHECKPOINT_FULL_SHM_ROOT` (`/dev/shm/shadow/checkpoint_full`) bzw. Fallback `CHECKPOINT_FULL_SSD_ROOT` (`/mnt/disks/shadow-data/checkpoint_full`), zähle die gestagten Shared Objects (`shared_objects_count`) und Dynamic Fields (`dynamic_fields_count`) und lege den Deskriptor im Snapshot-Kontext ab.
  2. **[rust_controller/src/result_schema.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/result_schema.rs#L80-L220):**
     - Füge auf `NormalizedResult` Konvertierungsmethoden `pub fn to_evidence_execution_status(&self) -> shadow_evidence_store::ExecutionStatus` und `pub fn to_evidence_property_status(&self) -> shadow_evidence_store::PropertyStatus` hinzu und binde sie in die Evidenz-Serialisierung (`execution_events.jsonl` / `OfflinePocBundleV1`) ein.
- **8-Glieder-Kette:** `crates/evidence-store` → `vm_execution_bridge.rs` & `result_schema.rs` → Checkpoint-Pfad + `NormalizedResult` → Aufbau von `ZeroCopyCheckpointDescriptor` + Mapping auf `ExecutionStatus`/`PropertyStatus` → Strukturierter Checkpoint- & Property-Evidenz-Header → `execution_events.jsonl` / `gate_a_staged_manifest.json` → `ValidationGate` (Gate A–D) → Zulassung oder Abweisung für PARALLAX Gate C Replay.

#### (3) `crates/graph-model` (`shadow_graph_model`)
- **Datei:** [crates/graph-model/src/lib.rs](file:///C:/Users/User/Desktop/Shadow1/crates/graph-model/src/lib.rs#L1-L45)
- **Exportierte Typen:**
  - `pub enum AssertionStatus`: `Extracted`, `Inferred`, `Hypothesized`, `Tested`, `Confirmed`, `Contradicted`, `Stale`.
  - `pub enum GraphPlane`: `ProtocolGraph`, `ExecutionGraph`.
  - `pub struct ProvenanceMetadata`: `{ pub source_ref: String, pub observed_at: i64, pub package_digest: String, pub tool_version: String, pub evidence_refs: Vec<String>, pub assertion_status: AssertionStatus }`.
- **Exakte `PKG-15` Integration in `rust_controller/src/`:**
  1. **[rust_controller/src/dual_graph.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs#L1-L260):**
     - `dual_graph.rs` definiert aktuell ein eigenes `AssertionStatus` ohne `ProvenanceMetadata`. Verbinde `dual_graph::AssertionStatus` per `From`/`Into` (oder Re-Export) mit `shadow_graph_model::{AssertionStatus, GraphPlane, ProvenanceMetadata}` und erzeuge über `pub fn build_provenance_metadata(&self, source_ref: &str, package_digest: &str) -> shadow_graph_model::ProvenanceMetadata` für jeden Knoten/jede Kante in `DualGraphState` (`add_protocol_node`, `add_execution_node`, `ingest_kuzu_hints_as_protocol_edges`, `record_finding_or_coverage_feedback`) ein vollständiges `ProvenanceMetadata`-Objekt.
- **8-Glieder-Kette:** `crates/graph-model` → `DualGraphState` (`dual_graph.rs`) → Kùzu-W1..W11-Hints & Movy/Prover-Läufe → Zuordnung von `GraphPlane` (`ProtocolGraph`/`ExecutionGraph`), `AssertionStatus` & `ProvenanceMetadata` → Provenance-annotierte Dual-Graph-Kanten → `DualGraphState` / Kùzu-Projection → `SearchPlanner` (`prioritize_from_dual_graph`) → Priorisierung ungetesteter/hypothesierter Kanten und Ausblendung von `Contradicted`/`Stale`.

#### (4) `crates/graph-projection` (`shadow_graph_projection`)
- **Datei:** [crates/graph-projection/src/lib.rs](file:///C:/Users/User/Desktop/Shadow1/crates/graph-projection/src/lib.rs#L1-L28)
- **Exportierte Typen:**
  - `pub struct BitVectorProjection { pub node_count: usize, pub edge_count: usize, pub adjacency_bits: Vec<u64> }`
  - `BitVectorProjection::new(node_count: usize) -> Self`
- **Exakte `PKG-15` Integration in `rust_controller/src/`:**
  1. **[rust_controller/src/dual_graph.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs#L210-L320) & [rust_controller/src/search_planner.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/search_planner.rs#L120-L240):**
     - Füge in `DualGraphState` die Methode `pub fn project_to_bit_vector(&self) -> shadow_graph_projection::BitVectorProjection` hinzu: Sie legt `BitVectorProjection::new(n)` an, setzt für jede aktive Kante `(u, v)` das Bit `(u * n + v)` in `adjacency_bits[(u * n + v) / 64] |= 1u64 << ((u * n + v) % 64)` und aktualisiert `edge_count`.
     - Rufe `dual_graph.project_to_bit_vector()` in `SearchPlanner::prioritize_from_dual_graph` (und `MissionFilter`) auf, um in $O(1)$ Bit-Operationen (0 LLM-Tokens) zu prüfen, ob zwischen zwei Kandidaten-Knoten eine direkte oder 2-Hop-Adjazenz im `PROTOCOL_GRAPH` besteht.
- **8-Glieder-Kette:** `crates/graph-projection` → `DualGraphState::project_to_bit_vector()` (`dual_graph.rs`) → Knoten-/Kanten-Liste des `DualGraphState` → Kompaktierung in `BitVectorProjection.adjacency_bits` (`Vec<u64>`) → 0-Token Bit-Adjazenzmatrix → `SearchPlanner::prioritize_from_dual_graph` (`search_planner.rs`) → `MissionFilter` → Sofortiges Pruning unverbundener Paarungen vor teuren Solver-Aufrufen.

#### (5) `crates/graph-store` (`shadow_graph_store`)
- **Datei:** [crates/graph-store/src/lib.rs](file:///C:/Users/User/Desktop/Shadow1/crates/graph-store/src/lib.rs#L1-L52)
- **Exportierte Konstanten & Typen:**
  - `pub const ACTIVE_BIGQUERY_DATASET: &str = "shadow_asi_arch";`
  - `pub const MASTER_VM_NEO4J_BOLT: &str = "bolt://127.0.0.1:7687";`
  - `pub const MASTER_VM_KUZU_SHM_PATH: &str = "/dev/shm/shadow/kuzu_db";`
  - `pub enum KnowledgeStoreKind`: `DokuwissenStore`, `CodewissenStore`, `LaufzeitwissenStore`, `VerifikationswissenStore`, `GraphwissenStore`.
  - `pub enum DataPlaneMode`: `BigQueryPrimary`, `CloudSpannerPrimary`, `Neo4jFailover`, `LocalKuzuHotPath`.
- **Exakte `PKG-15` Integration in `rust_controller/src/`:**
  1. **[rust_controller/src/storage_router.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs#L15-L180):**
     - Nutze `shadow_graph_store::{ACTIVE_BIGQUERY_DATASET, MASTER_VM_NEO4J_BOLT, MASTER_VM_KUZU_SHM_PATH, KnowledgeStoreKind, DataPlaneMode}` in `StorageRouterConfig::from_env()` (als kanonische Defaults für `bq_dataset`, `neo4j_bolt_uri` und den `/dev/shm`-Kùzu-Hotpath; **WICHTIG:** `bq_project` bleibt zwingend über `resolve_canonical_bq_project()` aus `config/gcp-targets.json` auf `shadow-511912` gepinnt!).
     - Verbinde `storage_router::KnowledgeStoreClass` über `pub fn to_store_kind(&self) -> shadow_graph_store::KnowledgeStoreKind` mit `KnowledgeStoreKind` (5 Wissens-Stores) und `storage_router::DataPlaneMode` mit `shadow_graph_store::DataPlaneMode`.
- **8-Glieder-Kette:** `crates/graph-store` → `StorageRouterConfig::from_env()` & `StorageRouter::route_query_for_store()` (`storage_router.rs`) → Store-Anfrage (`Dokuwissen`..`Graphwissen`) → Klassifikation über `KnowledgeStoreKind` & `DataPlaneMode` (`LocalKuzuHotPath` / `Neo4jFailover` / `BigQueryPrimary`) → Geroutete Kùzu/Neo4j/BigQuery-Abfrage → `StorageRouter` → `SearchPlanner` & `main.rs` → Einspeisung der 5 Wissens-Stores in den Live-Entscheidungszyklus.

#### (6) `crates/observability` (`shadow_observability`)
- **Datei:** [crates/observability/src/lib.rs](file:///C:/Users/User/Desktop/Shadow1/crates/observability/src/lib.rs#L1-L35)
- **Exportierte Konstanten & Typen:**
  - `pub const SYSTEM_TOTAL_AVAILABILITY: f64 = 0.9969;`
  - `pub const TOOL_CLUSTER_FAILURE_PROB: f64 = 0.00048;`
  - `pub const MONTHLY_HIGH_OR_CRIT_PROB: f64 = 0.8812;`
  - `pub const CASCADE_BOUNTY_GIVEN_DEFECT_PROB: f64 = 0.4120;`
  - `pub struct TelemetrySpan { pub trace_id: String, pub component: String, pub latency_ms: u64, pub tokens_consumed: u64, pub success: bool }`
- **Exakte `PKG-15` Integration in `rust_controller/src/`:**
  1. **[rust_controller/src/monitor.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/monitor.rs#L1-L75) & [rust_controller/src/main.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/main.rs#L2470-L2660):**
     - Erzeuge für jeden Framework-Aufruf in der Daemon-Schleife (`main.rs`) sowie bei jedem Telemetrie-Poll in `monitor.rs` einen `shadow_observability::TelemetrySpan { trace_id, component, latency_ms, tokens_consumed: 0, success }` und schreibe ihn in `execution_events.jsonl` bzw. `live_findings_summary.json`.
     - Prüfe in `main.rs` beim Markov-Baseline-Check (`markov_baseline.conditional_bounty_prob_given_defect`) gegen `shadow_observability::CASCADE_BOUNTY_GIVEN_DEFECT_PROB` (`0.4120`), `SYSTEM_TOTAL_AVAILABILITY` (`0.9969`) und `TOOL_CLUSTER_FAILURE_PROB` (`0.00048`).
- **8-Glieder-Kette:** `crates/observability` → `main.rs` (Daemon-Iteration) & `monitor.rs` → Framework-Ausführungsdauer & Status → Erstellung von `TelemetrySpan` + Abgleich mit `CASCADE_BOUNTY_GIVEN_DEFECT_PROB` / `SYSTEM_TOTAL_AVAILABILITY` → Telemetrie-Span-Record → `execution_events.jsonl` & `live_findings_summary.json` → `TriggerEngine` (`FrameworkHealth`) → Automatische Deaktivierung ausgefallener Arme bei Latenz-/Fehlerraten-Überschreitung.

#### (7) `crates/search-planner` (`shadow_search_planner`)
- **Datei:** [crates/search-planner/src/lib.rs](file:///C:/Users/User/Desktop/Shadow1/crates/search-planner/src/lib.rs#L1-L108)
- **Exportierte Konstanten, Typen & Methoden:**
  - `pub const RAW_TRIPLET_SPACE: usize = 4060;`
  - `pub const TIER1_SAME_CHANNEL: usize = 96;`
  - `pub const TIER2_CAUSAL_CHAINS: usize = 300;`
  - `pub const TIER3_CROSS_PROTOCOL: usize = 400;`
  - `pub const FOCUSED_MISSION_SPACE: usize = 796;`
  - `pub enum SearchTier`: `Tier1LocalZeroToken`, `Tier2InternalCloudKnowledge`, `Tier3ExternalDiscovery`.
  - `pub enum MoveFunctionVisibility`: `Public`, `Entry`, `PublicPackage`, `PublicFriend`, `Private` (mit `is_direct_tx_entrypoint(&self) -> bool`).
  - `pub struct CallGraphReachability`: `{ pub outer_entrypoint: String, pub outer_visibility: MoveFunctionVisibility, pub target_helper_function: String, pub target_visibility: MoveFunctionVisibility, pub shortest_call_path: Vec<String>, pub hop_distance: usize, pub is_externally_callable: bool }` mit `CallGraphReachability::resolve(outer_entrypoint, outer_visibility, target_helper, target_visibility, call_path) -> Self`.
- **Exakte `PKG-15` Integration in `rust_controller/src/`:**
  1. **[rust_controller/src/search_planner.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/search_planner.rs#L1-L210) & [rust_controller/src/mission_filter.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/mission_filter.rs#L1-L120):**
     - Verwende die kanonischen Konstanten `shadow_search_planner::{RAW_TRIPLET_SPACE, TIER1_SAME_CHANNEL, TIER2_CAUSAL_CHAINS, TIER3_CROSS_PROTOCOL, FOCUSED_MISSION_SPACE}` in `SearchPlanner` und `MissionFilter`.
     - Füge in `SearchPlanner` die Methode `pub fn verify_helper_reachability(outer_entrypoint: &str, outer_vis: shadow_search_planner::MoveFunctionVisibility, target_fn: &str, target_vis: shadow_search_planner::MoveFunctionVisibility, path: Vec<String>) -> shadow_search_planner::CallGraphReachability` hinzu, die `CallGraphReachability::resolve(...)` aufruft.
     - Rufe `verify_helper_reachability(...)` vor der Mission-Freigabe in `search_planner.rs` / `main.rs` auf: Damit werden interne Mathe-Helfer (`PublicPackage`/`Private` wie `integer_mate::math_u256::checked_shlw`) nur dann als valide Angriffsziele eingestuft, wenn `is_externally_callable == true` über einen `Public`/`Entry`-Outer-Entrypoint (wie `cetus_clmm::pool::swap`) nachgewiesen ist!
- **8-Glieder-Kette:** `crates/search-planner` → `SearchPlanner::verify_helper_reachability` (`search_planner.rs`) → `(outer_entrypoint, target_helper, call_path)` aus Kùzu CPG / Movy Call-Graph → `CallGraphReachability::resolve(...)` → `is_externally_callable` + `hop_distance` + `SearchTier` → `SearchPlanner` / `MissionFilter` → `main.rs` (Missions-Dispatch) → Ausschluss unerreichbarer Dead-Code-Funktionen und gezielte PTB-Generierung über den `outer_entrypoint`.

#### (8) `crates_movy_adapted/movy_adapter_graph` (`movy_adapter_graph`)
- **Datei:** [crates_movy_adapted/movy_adapter_graph/src/lib.rs](file:///C:/Users/User/Desktop/Shadow1/crates_movy_adapted/movy_adapter_graph/src/lib.rs#L1-L237)
- **Exportierte Typen & Parser:**
  - `pub enum StructuralEdgeType`: `Calls`, `MutatesSharedObject`, `ConsumesHotPotato`, `ReadsOracleFeed`, `BitShiftOrCast`, `DynamicFieldAccess`, `CrossProtocolFlashFlow`, `PaperVsCodeDivergence`.
  - `pub struct GraphTelemetryEdge`: `{ pub source_node: String, pub target_node: String, pub edge_type: StructuralEdgeType, pub checkpoint: u64, pub lcov_hit_count: u64 }`.
  - `pub struct MovyGraphNode`: `{ pub id: String, pub name: String, pub kind: String, pub package_id: Option<String>, pub module_name: Option<String> }`.
  - `pub struct MovyGraphParser`:
    - `MovyGraphParser::parse_repo_info(json_str: &str, checkpoint: u64) -> Result<(Vec<MovyGraphNode>, Vec<GraphTelemetryEdge>), serde_json::Error>`
    - `MovyGraphParser::parse_call_graph(json_str: &str, checkpoint: u64) -> Result<(Vec<MovyGraphNode>, Vec<GraphTelemetryEdge>), serde_json::Error>`
    - `MovyGraphParser::parse_type_graph(json_str: &str, checkpoint: u64) -> Result<(Vec<MovyGraphNode>, Vec<GraphTelemetryEdge>), serde_json::Error>`
- **Exakte `PKG-15` Integration in `rust_controller/src/`:**
  1. **[rust_controller/src/storage_router.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs#L395-L530) (`ingest_movy_internal_type_graph_and_static_findings`) & [rust_controller/src/dual_graph.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs#L150-L240):**
     - Rufe in `StorageRouter::ingest_movy_internal_type_graph_and_static_findings` (sowie in einer neuen Hilfsmethode `DualGraphState::ingest_movy_adapter_graph(&mut self, json_str: &str, checkpoint: u64) -> usize`) direkt `movy_adapter_graph::MovyGraphParser::parse_repo_info(json_str, checkpoint)`, `parse_call_graph(json_str, checkpoint)` und `parse_type_graph(json_str, checkpoint)` auf!
     - Füge alle extrahierten `MovyGraphNode` als `ProtocolGraph`-Knoten und alle `GraphTelemetryEdge` (mit ihrer typisierten `StructuralEdgeType`: `ConsumesHotPotato`, `ReadsOracleFeed`, `BitShiftOrCast`, `MutatesSharedObject`, `Calls`) in `DualGraphState` und `StorageRouter` ein.
- **8-Glieder-Kette:** `crates_movy_adapted/movy_adapter_graph` → `StorageRouter::ingest_movy_internal_type_graph_and_static_findings` & `DualGraphState::ingest_movy_adapter_graph` → `movy_internal_graph.json` / Call- & Type-Graph JSON → `MovyGraphParser::parse_repo_info` / `parse_call_graph` / `parse_type_graph` → `(Vec<MovyGraphNode>, Vec<GraphTelemetryEdge>)` mit `StructuralEdgeType` → `DualGraphState` & Kùzu Cypher-Batch → `SearchPlanner` & `auto_combo_candidates` (`main.rs`) → Steuerung der PTB-Funktionskombinationen entlang echter Hot-Potato-, BitShift- und Shared-Object-Kanten.

#### (9) `rust_controller/src/monitor.rs` (`pub mod monitor;`)
- **Datei:** [rust_controller/src/monitor.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/monitor.rs#L1-L78)
- **Exportierte Typen & Methoden:**
  - `pub struct LiveTelemetryConfig { pub vm1_prometheus_url: String, pub bq_project_id: String, pub poll_interval_secs: u64 }`
  - `pub struct LiveMonitor { config: LiveTelemetryConfig }`
  - `LiveMonitor::new(config: LiveTelemetryConfig) -> Self`
  - `LiveMonitor::validate_master_topology(&self) -> Result<bool>`
  - `LiveMonitor::fetch_vm1_telemetry(&self) -> Result<serde_json::Value>`
- **Exakte `PKG-15` Integration in `rust_controller/src/`:**
  1. **[rust_controller/src/lib.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/lib.rs#L16):**
     - Reaktiviere `pub mod monitor;`!
  2. **[rust_controller/src/monitor.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/monitor.rs#L16-L32):**
     - Aktualisiere `LiveTelemetryConfig::default()`, sodass `bq_project_id` über `crate::storage_router::resolve_canonical_bq_project()` (`shadow-511912` aus `config/gcp-targets.json`) aufgelöst wird und `validate_master_topology(&self)` sowohl `shadow-511912` als auch `:9090` akzeptiert.
  3. **[rust_controller/src/main.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/main.rs#L2295-L2345) (`Commands::ClusterStatus` & `Commands::Daemon`):**
     - Rufe in `Commands::ClusterStatus` und beim Start / alle 10 Iterationen von `Commands::Daemon` `let live_mon = monitor::LiveMonitor::new(monitor::LiveTelemetryConfig::default()); live_mon.validate_master_topology()?;` auf und speise das Ergebnis (bzw. im Live-Modus `live_mon.fetch_vm1_telemetry().await`) in `TriggerEngine` (`TriggerClass::FrameworkHealth`) und `live_findings_summary.json` ein.
- **8-Glieder-Kette:** `rust_controller/src/monitor.rs` → `main.rs` (`Commands::ClusterStatus` & `Commands::Daemon`) → `LiveTelemetryConfig` (`:9090` / `shadow-511912`) → `validate_master_topology()` & `fetch_vm1_telemetry()` → Live-VM-Health-Metrik & `TelemetrySpan` → `TriggerEngine` & `live_findings_summary.json` → `BanditPolicy` / `ClusterCoordinator` → Umschaltung der Worker-/Solver-Banditen bei Telemetrie-Degradation.

---

### 1.3 Vollständige Matrix aller 28 lokalen Rust-Crates (Status & Pflicht-Call-Sites für `PKG-15`)

Bei der Tiefenprüfung aller 28 Crates zeigte sich: Neben den **8 in `PKG-09` ausgehängten Crates** waren **3 weitere Crates** (`shadow-property-backends`, `shadow-property-model`, `shadow-scheduler`) zwar in `_bound_crates` eingetragen, hatten aber in `rust_controller/src/` noch keinen direkten funktionalen Aufruf außerhalb von `_bound_crates`. In `PKG-15` müssen **alle 28 Crates** echte funktionale Call-Sites besitzen:

| Nr. | Crate-Pfad | Paketname (`Cargo.toml`) | Status nach `PKG-09` | Aktueller / Neuer Funktionaler Caller in `rust_controller/src/` (`PKG-15`) |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `crates/bandit-policy` | `shadow-bandit-policy` | Gebunden | `bandit_policy.rs`: `ContextVector28D`, `ContextualBanditPolicy`, `ToolArm`, `RewardComputer` |
| 2 | `crates/capability-registry` | `shadow-capability-registry` | **AUSGEHÄNGT (`PKG-09`)** | **`PKG-15`:** `framework_adapters.rs` (`ToolArm::capability_profile`) & `multi_protocol_aggregator.rs` (`CapabilityProfile`, `VerificationFramework`) |
| 3 | `crates/evidence-store` | `shadow-evidence-store` | **AUSGEHÄNGT (`PKG-09`)** | **`PKG-15`:** `vm_execution_bridge.rs` (`ZeroCopyCheckpointDescriptor`, `CHECKPOINT_FULL_SHM_ROOT`) & `result_schema.rs` (`ExecutionStatus`, `PropertyStatus`) |
| 4 | `crates/graph-model` | `shadow-graph-model` | **AUSGEHÄNGT (`PKG-09`)** | **`PKG-15`:** `dual_graph.rs` (`ProvenanceMetadata`, `GraphPlane`, `AssertionStatus`) |
| 5 | `crates/graph-projection` | `shadow-graph-projection` | **AUSGEHÄNGT (`PKG-09`)** | **`PKG-15`:** `dual_graph.rs` (`DualGraphState::project_to_bit_vector` -> `BitVectorProjection`) & `search_planner.rs` |
| 6 | `crates/graph-store` | `shadow-graph-store` | **AUSGEHÄNGT (`PKG-09`)** | **`PKG-15`:** `storage_router.rs` (`KnowledgeStoreKind`, `DataPlaneMode`, `MASTER_VM_KUZU_SHM_PATH`, `MASTER_VM_NEO4J_BOLT`, `ACTIVE_BIGQUERY_DATASET`) |
| 7 | `crates/invariant-catalog` | `shadow-invariant-catalog` | Gebunden | `invariant_synthesizer.rs` & `main.rs`: `canonical_30_invariants()`, `InvariantEntry`, `ProtocolDomain` |
| 8 | `crates/invariant-Mining` | `shadow-invariant-mining` | Gebunden | `invariant_synthesizer.rs`: `MiningConfidence`, `MinedCandidateInvariant`, `InvariantMiner::mine_from_domain` |
| 9 | `crates/observability` | `shadow-observability` | **AUSGEHÄNGT (`PKG-09`)** | **`PKG-15`:** `main.rs` & `monitor.rs` (`TelemetrySpan`, `SYSTEM_TOTAL_AVAILABILITY`, `CASCADE_BOUNTY_GIVEN_DEFECT_PROB`) |
| 10 | `crates/poc-synthesizer` | `shadow-poc-synthesizer` | Gebunden | `offline_poc_bundle.rs` & `main.rs`: `PtbCommand`, `ProofOfConceptPtb`, `PocSynthesizer::synthesize_flash_liquidation_ptb` |
| 11 | `crates/property-backends` | `shadow-property-backends` | Gebunden (nur `_bound_crates`) | **`PKG-15`:** `property_spec.rs` — Rufe `shadow_property_backends::PropertySpecCompiler::compile(&spec_id, &expression)` in `PropertySpec::compile_all_four_backends()` auf! |
| 12 | `crates/property-model` | `shadow-property-model` | Gebunden (nur `_bound_crates`) | **`PKG-15`:** `property_spec.rs` — Konvertiere `PropertySpec` über `pub fn to_property_spec_model(&self) -> shadow_property_model::PropertySpecModel` (`PropertyQuantifier`, `TemporalModality`)! |
| 13 | `crates/result-normalizer` | `shadow-result-normalizer` | Gebunden | `result_schema.rs`: `BayesianEvidenceAggregator`, `VerificationEvidenceRecord` |
| 14 | `crates/scheduler` | `shadow-scheduler` | Gebunden (nur `_bound_crates`) | **`PKG-15`:** `scheduler.rs` — Nutze `shadow_scheduler::{DiscountedUcbArmState, ParetoFitness5D, TriggerClass, UCB_DISCOUNT_GAMMA}` in `MasterScheduler::compute_discounted_ucb_score()`! |
| 15 | `crates/search-planner` | `shadow-search-planner` | **AUSGEHÄNGT (`PKG-09`)** | **`PKG-15`:** `search_planner.rs` & `mission_filter.rs` (`CallGraphReachability::resolve`, `MoveFunctionVisibility`, `SearchTier`, `RAW_TRIPLET_SPACE`, `FOCUSED_MISSION_SPACE`) |
| 16 | `crates/validation-gate` | `shadow-validation-gate` | Gebunden | `validation_gate.rs`: `ThreeStageValidationGate`, `CheckpointMetadataGate`, `NetAccumulationCalc` |
| 17 | `crates_movy_adapted/movy_adapter_concolic` | `movy_adapter_concolic` | Gebunden | `vm_execution_bridge.rs`: `SmtBackendPool`, `ConcolicLinearConstraint`, `ShiftOverflowOracle` |
| 18 | `crates_movy_adapted/movy_adapter_fuzz` | `movy_adapter_fuzz` | Gebunden | `vm_execution_bridge.rs`: `DecoupledEnergyScheduler`, `MagicNumberHitEvent`, `MovyMutationDirective` |
| 19 | `crates_movy_adapted/movy_adapter_graph` | `movy_adapter_graph` | **AUSGEHÄNGT (`PKG-09`)** | **`PKG-15`:** `storage_router.rs` & `dual_graph.rs` (`MovyGraphParser::parse_repo_info`, `parse_call_graph`, `parse_type_graph`, `StructuralEdgeType`, `GraphTelemetryEdge`) |
| 20 | `crates_movy_adapted/movy_adapter_oracle` | `movy_adapter_oracle` | Gebunden | `vm_execution_bridge.rs`: `AccumulationWindowState`, `PrecisionLossEvent`, `OracleStalenessEvent` |
| 21 | `crates_movy_adapted/movy_adapter_Static` | `movy_adapter_static` | Gebunden | `vm_execution_bridge.rs`: `MovyStaticOracleKind`, `MovyStaticFinding`, `MovyStaticReportParser` |
| 22 | `crates_movy_adapted/movy_adapter_sui_env` | `movy_adapter_sui_env` | Gebunden | `vm_execution_bridge.rs`: `ZeroCopyCheckpointEnv`, `CheckpointArenaObject` |
| 23 | `crates_movy_adapted/movy_adapter_types` | `movy_adapter_types` | Gebunden | `vm_execution_bridge.rs`: `MoveU256`, `MoveStructTag`, `MoveAbilitySet` |
| 24 | `adapters/cvlm-certora` | `shadow-adapter-cvlm-certora` | Gebunden | `framework_adapters.rs`: `CvlmRuleSpec`, `CvlmBackendRunner::build_rule_invocation` |
| 25 | `adapters/parallax-fork` | `shadow-adapter-parallax-fork` | Gebunden | `framework_adapters.rs`: `ParallaxSandboxConfig`, `ParallaxForkAdapter::verify_offline_isolation` |
| 26 | `adapters/revela-decompiler` | `shadow-adapter-revela-decompiler` | Gebunden | `framework_adapters.rs`: `RevelaDecompileOutput`, `RevelaAdapter::validate_roundtrip` |
| 27 | `adapters/skry-static` | `shadow-adapter-skry-static` | Gebunden | `framework_adapters.rs`: `SkryTaintPath`, `SkryStaticAdapter::exceeds_escalation_threshold` |
| 28 | `adapters/sui-prover` | `shadow-adapter-sui-prover` | Gebunden | `framework_adapters.rs`: `SuiProverSpecJob`, `SuiProverAdapter::prepare_boogie_job` |

---

### 1.4 Die 6 lokalen Rust-Agenten-Crates in `agents/*`
Zusätzlich zu den 28 Crates in `crates/*`, `crates_movy_adapted/*` und `adapters/*` existieren 6 spezialisierte Agenten-Crates unter `agents/*`:
1. **[agents/domain-curator/src/lib.rs](file:///C:/Users/User/Desktop/Shadow1/agents/domain-curator/src/lib.rs#L1-L26) (`shadow-agent-domain-curator`)**:
   - Exportiert `ProtocolDomainAsset { package_id, protocol_name, domain_category, tvl_usd_estimate, bug_bounty_max_usd }`, `DomainCuratorAgent::requires_immediate_rescan(upgrade_detected: bool) -> bool`.
2. **[agents/framework-specialist/src/lib.rs](file:///C:/Users/User/Desktop/Shadow1/agents/framework-specialist/src/lib.rs#L1-L28) (`shadow-agent-framework-specialist`)**:
   - Exportiert `SolverDispatchConfig { target_arm, timeout_secs, memory_limit_mb, extra_cli_flags }`, `FrameworkSpecialistAgent::select_fallback_arm(primary_arm: &str, timed_out: bool) -> &'static str` (`"sui_prover"` $\to$ `"movy_concolic"`, `"z3_smt"` $\to$ `"cvc5_smt"`, sonst `"parallax_fork"`).
3. **[agents/maintenance/src/lib.rs](file:///C:/Users/User/Desktop/Shadow1/agents/maintenance/src/lib.rs#L1-L24) (`shadow-agent-maintenance`)**:
   - Exportiert `StorageHealthReport { shm_free_gb, ssd_free_gb, kuzu_index_healthy, neo4j_reachable }`, `MaintenanceAgent::is_healthy(report: &StorageHealthReport) -> bool` (`shm_free_gb >= 4.0 && ssd_free_gb >= 20.0 && kuzu_index_healthy && neo4j_reachable`).
4. **[agents/planner/src/lib.rs](file:///C:/Users/User/Desktop/Shadow1/agents/planner/src/lib.rs#L1-L32) (`shadow-agent-planner`)**:
   - Exportiert `AuditMissionPlan { mission_id, tier, target_package, entrypoint_function, helper_function, invariant_id, assigned_frameworks, priority_score }`, `PlannerAgent::should_schedule(priority_score: f64, is_externally_callable: bool) -> bool` (`is_externally_callable && priority_score >= 0.25`).
5. **[agents/skeptic/src/lib.rs](file:///C:/Users/User/Desktop/Shadow1/agents/skeptic/src/lib.rs#L1-L38) (`shadow-agent-skeptic`)**:
   - Exportiert `SkepticVerdict { approved_for_report, rejection_reason, confidence_posterior }`, `SkepticAgent::evaluate_claim(witness_count: usize, bayesian_posterior: f64, is_externally_callable: bool, net_profit_usd: f64) -> SkepticVerdict` (erzwingt `is_externally_callable`, `witness_count >= 2`, `bayesian_posterior >= 0.85`, `net_profit_usd > 0.0`).
6. **[agents/specification-author/src/lib.rs](file:///C:/Users/User/Desktop/Shadow1/agents/specification-author/src/lib.rs#L1-L26) (`shadow-agent-specification-author`)**:
   - Exportiert `MoveSpecificationDraft { target_function, invariant_id, spec_block_move, smtlib2_assertion }`, `SpecificationAuthorAgent::synthesize_no_abort_spec(func_name: &str) -> MoveSpecificationDraft`.

> **Hinweis für `PKG-15`:** `bound_local_crates_count()` in `rust_controller/src/lib.rs` ist vertraglich auf **28** normiert (16 `crates/*` + 7 `crates_movy_adapted/*` + 5 `adapters/*`). Die 6 `agents/*`-Crates bleiben als eigenständige Agenten-Bibliotheken unter `agents/*` erhalten (oder können optional über ein separates Helper-Modul referenziert werden, ohne `bound_local_crates_count() == 28` zu verfälschen).

---

### 1.5 Exakter Code-Restore für `rust_controller/Cargo.toml` und `rust_controller/src/lib.rs` in `PKG-15`

1. **In [rust_controller/Cargo.toml](file:///C:/Users/User/Desktop/Shadow1/rust_controller/Cargo.toml#L13-L60):**
   Alle 8 in `PKG-09` auskommentierten Zeilen wieder aktivieren:
   ```toml
   shadow-capability-registry = { path = "../crates/capability-registry" }
   shadow-evidence-store = { path = "../crates/evidence-store" }
   shadow-graph-model = { path = "../crates/graph-model" }
   shadow-graph-projection = { path = "../crates/graph-projection" }
   shadow-graph-store = { path = "../crates/graph-store" }
   shadow-observability = { path = "../crates/observability" }
   shadow-search-planner = { path = "../crates/search-planner" }
   movy_adapter_graph = { path = "../crates_movy_adapted/movy_adapter_graph" }
   ```
2. **In [rust_controller/src/lib.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/lib.rs#L1-L72):**
   - `pub mod monitor;` wieder aktivieren (Zeile 16).
   - Alle 8 Crates in `pub mod _bound_crates` wieder aktivieren und `pub const fn bound_local_crates_count() -> usize { 28 }` setzen.

---

## 2. Teil 2: Vollständiges Audit des Python-Denksystems (`src/sui_audit_workflow/*.py` 25 Module & `edge_memory/*.py` 11 Module)

### 2.1 Vollständige Bestandsaufnahme der 25 Module in `src/sui_audit_workflow/*.py`

| Nr. | Modul (`src/sui_audit_workflow/`) | Kernklassen / Funktionen | Aktueller Live-Status | Befund & Brückenbedarf |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `adk_canonical_pipeline.py` | `KnowledgeIsolationManager` (5 Wissens-Stores), `PlannerAgent`, `RetrieverAgent`, `ExecutorAgent`, `VerifierAgent`, `OptimizerAgent`, `MemoryAgent`, `TripletMatrixPrioritizer`, `FourthDimensionContext`, `ADKCanonicalOrchestrator` | **UNBRIDGED im Live-Zyklus** | `shadow_movy_l0_l9_engine.py` liest `data/knowledge_stores/*` direkt als Roh-JSON, statt `KnowledgeIsolationManager` und die 6 ADK-Agenten (`ADKCanonicalOrchestrator.run_canonical_pipeline`) aufzurufen. (**Bridge Gap P-3**) |
| 2 | `asi_arch_swarm.py` | `ASIArchSwarmCoordinator` (10-Layer ASI-Arch Meta-Controller), `compute_asi_arch_fitness`, `VerificationSignal`, `EmpiricalVerificationResult`, `AgentMemoryStore` | **UNBRIDGED im Live-Zyklus** | 10-Layer ASI-Arch Fitness $\sigma(\Delta_{\text{perf}}) + \text{novelty} + \text{structural} - \text{hallucination\_penalty}$ wird im Live-Zyklus (`shadow_movy_l0_l9_engine.py`) nicht zur Bewertung der synthetisierten Missionen aufgerufen. (**Bridge Gap P-3**) |
| 3 | `cartography_and_4maps.py` | `MathematicalCartographer.build_four_maps` (System/Mechanism/Economic/Attack Map), `project_4maps_to_kuzu_l1` (6 `CAUSAL_EDGE_TYPES`, Hash-Gate `DG_4MAPS_SNAPSHOT_STATE`), `AccumulationSequenceMetrics` | **UNBRIDGED im Live-Zyklus** | `project_4maps_to_kuzu_l1` (Zeilen 352–577) existiert komplett implementiert, wird aber weder von `shadow_movy_l0_l9_engine.py` noch von `movy_dual_solver_sync_orchestrator.py` aufgerufen! (**Bridge Gap P-1**) |
| 4 | `nonlinear_graph_engine.py` | `NonlinearGraphEngine` (`build_canonical_sui_defi_topology`, `compute_loop_amplification_centrality`, `simulate_insolvency_propagation`, `detect_emergent_clusters`) | **UNBRIDGED im Live-Zyklus** | Nichtlineare Rückkopplungs-Zentralität $C_{\text{loop}}(v)$ und Insolvenz-Kaskaden über Cetus/NAVI/Scallop/Suilend/DeepBook fließen noch nicht in die `function_scores` von `movy_control_<target>.json` ein. (**Bridge Gap P-2**) |
| 5 | `combinatorics_engine.py` | `synthesize_adaptive_non_triplet_missions`, `CanonicalNonTripletMission`, `ACTIVE_9_POOL_TARGETS`, `generate_combination_missions` | **LIVE GEBUNDEN (`PKG-14`)** | Wird von `shadow_movy_l0_l9_engine.py:run_autonomous_non_triplet_cycle()` aktiv aufgerufen ($K \in \{1,2,3,4\}$ über alle 9 Pools). |
| 6 | `gcp_cloud_bridge.py` | `ShadowGCPBridge` (BigQuery `shadow_asi_arch`, GCS, Secret Manager, Vertex AI) | **LIVE GEBUNDEN** | Wird von `shadow_movy_l0_l9_engine.py` und `movy_dual_solver_sync_orchestrator.py` aktiv genutzt. |
| 7 | `knowledge_store.py` | `KnowledgeStore` (`data/knowledge_base.json`, `ingest_audit_report`, `record_hypothesis`) | **LIVE GEBUNDEN** | Wird von `mcp_server.py` und Pipeline-Stages genutzt. |
| 8 | `mcp_server.py` | `ShadowMCPServer` (Tools für Cartography, Invariant-Synth, Sandbox-Verify, Kùzu/Neo4j) | **LIVE GEBUNDEN (MCP)** | Stellt den MCP-Server für Agenten bereit. |
| 9 | `invariant_engine.py` | `InvariantEngine` (Protokoll-Invarianten & Violation-Checks) | Indirect (`pipeline.py` / `mcp_server.py`) | Durch `combinatorics_engine.py` + `puma_symbolic_engine.py` im Live-Zyklus ergänzt. |
| 10 | `formal_verification.py` | `FormalVerificationEngine` (`sui move prove` / Boogie Wrapper) | Indirect (`pipeline.py`) | Im Live-Zyklus über `movy_dual_solver_sync_orchestrator.py` (`asymptotic-sui-prover` + `z3`/`cvc5`) aktiv. |
| 11 | `fuzzer_engine.py` | `FuzzerEngine` (Property/Fuzz Harness Generator) | Indirect (`pipeline.py`) | Im Live-Zyklus durch `publish_autonomous_pool_artifacts` (`--extra-sources` Move-Orakel für Movy v0.0.4) abgelöst/ergänzt. |
| 12 | `sandbox_validator.py` | `SandboxValidator` (Lokale `sui move test`-Validierung) | Indirect (`pipeline.py`) | Im Live-Zyklus über `parallax_fork` + `sui move test` aktiv. |
| 13 | `sui_move_analyzer.py` | `SuiMoveAnalyzer` (AST/Regex Move-Source-Scanner) | Indirect (`pipeline.py`) | Im Live-Zyklus durch `edge_memory/kuzu_cpg_engine.py` (`tree-sitter-move`) + Movy v0.0.4 ersetzt. |
| 14 | `protocol_mapper.py` | `ProtocolMapper` (Entrypoints, Capabilities, Shared Objects) | Indirect (`pipeline.py`) | Kann direkt als Input für `MathematicalCartographer.build_four_maps` genutzt werden. |
| 15 | `report_generator.py` | `ReportGenerator` (Defensive Disclosure Reports) | Indirect (`pipeline.py`) | Nur für manuelle/defensive Berichtsausgabe nach Gate D. |
| 16 | `pipeline.py` | `SuiAuditPipeline` (Klassischer 7-Phasen-CLI-Runner) | CLI (`cli.py`) | Offline-CLI-Pipeline. |
| 17 | `cli.py` | `main()` CLI-Entrypoint | CLI | Offline-CLI-Entrypoint. |
| 18 | `config.py` | `AuditConfig`, `ResolvedSettings` | Shared Config | Basis-Konfiguration. |
| 19 | `models.py` | `AuditFinding`, `VulnerabilityCandidate`, `ProtocolModel` | Shared Models | Kanonische Datenmodelle. |
| 20 | `Autonomous_orchestrator.py` | `AutonomousOrchestrator` | Batch/CLI | Vorläufer von `shadow_movy_l0_l9_engine.py`. |
| 21 | `batch_audit_runner.py` | `BatchAuditRunner` | Batch/CLI | Batch-Korpus-Runner. |
| 22 | `cloud_Top30_audit_engine.py` | `CloudTop30AuditEngine` | Batch/Cloud | Top-30 Korpus-Scanner. |
| 23 | `exhaustive_sui_scanner.py` | `ExhaustiveSuiScanner` | Batch | Statischer Voll-Scanner. |
| 24 | `live_protocol_fetcher.py` | `LiveProtocolFetcher` | Utility | On-Chain Package/Source-Fetcher. |
| 25 | `__init__.py` | Package-Root | Package | Exportiert Basis-Metadaten. |

---

### 2.2 Vollständige Bestandsaufnahme der 11 Module in `edge_memory/*.py`

| Nr. | Modul (`edge_memory/`) | Kernklassen / Funktionen | Aktueller Live-Status | Befund & Brückenbedarf |
| :--- | :--- | :--- | :--- | :--- |
| 1 | `kuzu_cpg_engine.py` | `KuzuCpgEngine` (`tree-sitter-move` AST/CFG/PDG/CPG + W1–W11 Cypher Queries W1..W11) | **LIVE GEBUNDEN (`PKG-05`/`PKG-14`)** | Wird von `shadow_movy_l0_l9_engine.py:sync_kuzu_cpg_and_extract_taint_flows()` in jedem Zyklus ausgeführt. |
| 2 | `puma_symbolic_engine.py` (+ `move_rules.metta`) | `PumaSymbolicEngine` (`validate_candidate_invariants`, `run_metta_inference`, `query_structural_contradictions`, `verify_z3_consistency`) | **LIVE GEBUNDEN (`PKG-14`)** | Wird von `shadow_movy_l0_l9_engine.py:validate_invariants_with_puma()` vor der Artefakt-Publikation aufgerufen. |
| 3 | `graphnosis_engine.py` | `GraphnosisEngine` (`.gai` B+Tree/CSR Engram, `AssertionStatus` 7-Stufen-Lifecycle, `record_upgrades_to`, `trigger_upgrade_cascade`, `transition_assertion_status`) | **TEILWEISE UNBRIDGED (`graphnosis_engine=None`)** | `KuzuL2Graph.__init__` akzeptiert `graphnosis_engine`, aber `MovyOfflineEngine._populate_via_staging_swap` (`shadow_movy_l0_l9_engine.py:2971`) übergibt `KuzuL2Graph(db_path=staging_path)` **ohne** `GraphnosisEngine`-Instanz! (**Bridge Gap P-4**) |
| 4 | `sophia_episodic_memory.py` | `SophiaEpisodicMemory` (System-3 Episodic Memory SQLite WAL, 6-Tupel `SophiaMissionKey`, `lookup_hybrid_episode`, `should_skip_mission_key`, `record_hybrid_outcome`, `get_prior_Adjustment`) | **LÜCKE in `shadow_movy_l0_l9_engine.py`** | `rust_controller` nutzt Sophia via CLI, aber `shadow_movy_l0_l9_engine.py:run_autonomous_non_triplet_cycle()` filtert widerlegte `(topology_hash, invariant_id)`-Paare noch nicht über `SophiaEpisodicMemory` vor dem Schreiben von `movy_control_<target>.json`! (**Bridge Gap P-5**) |
| 5 | `cognee_ecl_pipeline.py` | `CogneeEclPipeline` (`execute_ecl_cycle`, `get_strategy_penalty` $[-0.40, -0.15]$, `get_synthesized_invariants`) | **LÜCKE in `shadow_movy_l0_l9_engine.py`** | Wird in `jetson_shadow_daemon.py` genutzt, aber noch nicht direkt in `shadow_movy_l0_l9_engine.py:run_autonomous_non_triplet_cycle()` nach dem Harvest von `treetrace_*.json` / Fehlversuchen aufgerufen. (**Bridge Gap P-5**) |
| 6 | `cognee_ecl_feedback.py` | `CogneeEclFeedbackEngine` (JSONL Failure Clustering $\to$ `cognee_feedback.json` mit `strategy_penalties` & `harness_repair_rules`) | **LIVE GEBUNDEN (`PKG-06`)** | Wird von `rust_controller` gelesen (`load_cognee_feedback_from_disk`) und sollte zusätzlich in `shadow_movy_l0_l9_engine.py` die `function_scores` in `movy_control_<target>.json` dämpfen. (**Bridge Gap P-5**) |
| 7 | `recovery_loop.py` | `EdgeRecoveryLoop` (`create_consistent_checkpoint`, `verify_cross_store_consistency`, `recover_to_last_good_checkpoint`) | **UNBRIDGED in `shadow_movy_l0_l9_engine.py`** | Prüft Cross-Store-Konsistenz zwischen Sophia SQLite, `.gai` Engram und Kùzu L2. Sollte beim Staging-Swap in `_populate_via_staging_swap` aufgerufen werden. (**Bridge Gap P-4/P-5**) |
| 8 | `sync_unified_multi_graph.py` | `UnifiedMultiGraphSynchronizer` (`sync_all`: Kùzu L1/L2 $\leftrightarrow$ Neo4j L3 $\leftrightarrow$ Graphnosis `.gai` $\leftrightarrow$ PUMA `.metta`) | **LÜCKE im Live-Loop** | Synchronisiert alle 4 Graph-Ebenen, wird aber aktuell nicht am Ende jedes L0–L9-Zyklus automatisch angestoßen. (**Bridge Gap P-4**) |
| 9 | `jetson_shadow_daemon.py` | `JetsonShadowDaemon` (Orin Nano 8GB Edge-Cognitive-Daemon: Sophia + Cognee + Graphnosis + PUMA) | Standalone Edge-Daemon | Referenz-Orchestrierung der 4 `edge_memory`-Engines; genau diese Kopplung muss auch in `shadow_movy_l0_l9_engine.py` aktiv sein. |
| 10 | `setup_kuzu_schema.py` | `initialize_kuzu_schema` (Kùzu DDL Helper) | Schema-Init | Wird durch `KuzuL2Graph._init_schema` & `KuzuCpgEngine._init_schema` abgedeckt. |
| 11 | `validate_4layer_memory.py` | `validate_all_layers` (4-Layer Self-Test) | Test/Verification | Validiert Sophia + Cognee + Graphnosis + PUMA + Kùzu. |

---

### 2.3 Die 6 konkreten Brücken-Lücken im Python-Denksystem (Schließungsplan für `@pkg-memory-v2` / `PKG-15` / `PKG-16`)

1. **Bridge Gap P-1 (`cartography_and_4maps.py` $\to$ Kùzu L1/L2 in `shadow_movy_l0_l9_engine.py`):**
   - Rufe in `scripts/shadow_movy_l0_l9_engine.py` (`run_autonomous_non_triplet_cycle` bzw. `_populate_via_staging_swap`) `MathematicalCartographer().build_four_maps(...)` und `project_4maps_to_kuzu_l1(conn, system_map, mechanism_map, economic_map, attack_map)` auf.
   - Dadurch werden Map 3 (`EconomicMapEntry`) und Map 4 (alle 6 `CAUSAL_EDGE_TYPES`: `PRODUCES_MISPRICING`, `PROPAGATES_ACCOUNTING_DRIFT`, `ENABLES_CAPITAL_AMPLIFICATION`, `MONETIZES_VIA_LIQUIDATION`, `MONETIZES_VIA_FLASH_LOAN`, `MASKS_WITH_DUST`) Hash-gated (`DG_4MAPS_SNAPSHOT_STATE`) in Kùzu `DualGraphNode`/`DualGraphEdge` projiziert.
2. **Bridge Gap P-2 (`nonlinear_graph_engine.py` $\to$ Cross-Pool-Gewichtung in `shadow_movy_l0_l9_engine.py`):**
   - Instanziiere `NonlinearGraphEngine` in `run_autonomous_non_triplet_cycle()`, baue die DeFi-Topologie (`build_canonical_sui_defi_topology()`), berechne `loop_centrality = engine.compute_loop_amplification_centrality()` sowie `insolvency_cascade = engine.simulate_insolvency_propagation("cetus_clmm", initial_loss_pct=0.15)` und multipliziere den `priority_score` / `function_scores` von Cross-Pool-Missionen ($K \ge 2$) mit $(1.0 + \min(0.5, C_{\text{loop}}(\text{pool})))$.
3. **Bridge Gap P-3 (`asi_arch_swarm.py` & `adk_canonical_pipeline.py` $\to$ 10-Layer ASI-Arch & 5 Wissens-Stores in `shadow_movy_l0_l9_engine.py`):**
   - Binde `KnowledgeIsolationManager` und `ADKCanonicalOrchestrator` (`adk_canonical_pipeline.py`) in `load_five_knowledge_stores_and_domain_patterns()` ein und bewerte jede synthetisierte Mission über `compute_asi_arch_fitness(VerificationSignal(...))` aus `asi_arch_swarm.py`, sodass der 10-Layer ASI-Arch Meta-Controller und die 6 ADK-Agenten (`PlannerAgent`, `RetrieverAgent`, `ExecutorAgent`, `VerifierAgent`, `OptimizerAgent`, `MemoryAgent`) die Missions-Priorisierung steuern.
4. **Bridge Gap P-4 (`edge_memory/graphnosis_engine.py` & `sync_unified_multi_graph.py` $\to$ `KuzuL2Graph` in `shadow_movy_l0_l9_engine.py:2971`):**
   - Übergib in `MovyOfflineEngine._populate_via_staging_swap()` (`scripts/shadow_movy_l0_l9_engine.py:2971`) eine echte `GraphnosisEngine(file_path=str(Path(self.kuzu_db_path).parent / "shadow_engram.gai"))`-Instanz an `KuzuL2Graph(db_path=staging_path, graphnosis_engine=graphnosis_engine)`.
   - Damit werden `.gai` Engram-Persistenz, der 7-stufige `AssertionStatus`-Lebenszyklus und `trigger_upgrade_cascade()` bei Paket-Upgrades (`UPGRADES_TO`) im Live-Zyklus aktiv.
5. **Bridge Gap P-5 (`edge_memory/sophia_episodic_memory.py`, `cognee_ecl_pipeline.py`, `recovery_loop.py` $\to$ `run_autonomous_non_triplet_cycle`):**
   - Prüfe in `run_autonomous_non_triplet_cycle()` vor der Emission von `movy_control_<target>.json` und `.smt2` jedes Kandidaten-Tupel gegen `SophiaEpisodicMemory.should_skip_mission_key(...)` (6-Tupel `SophiaMissionKey`) und dämpfe `function_scores` um `CogneeEclPipeline.get_strategy_penalty(defect_class)` ($[-0.40, -0.15]$) bzw. `cognee_feedback.json`.
   - Erzeuge nach erfolgreichem Kùzu-Staging-Swap über `EdgeRecoveryLoop.create_consistent_checkpoint(...)` einen konsistenten Cross-Store-Snapshot.
6. **Bridge Gap P-6 (Merge-Schutz in `scripts/movy_dual_solver_sync_orchestrator.py:generate_target_movy_controls`):**
   - `movy_dual_solver_sync_orchestrator.py:generate_target_movy_controls()` läuft alle 60s und überschreibt `movy_control_<target>.json`. Es **muss** beim Schreiben einer bereits existierenden `movy_control_<target>.json` die von `shadow_movy_l0_l9_engine.py` (`PKG-14`) geschriebenen Felder (`invariants`, `auto_combos`, `extra_oracle_source`, `grounded_smt_files`, `non_triplet_mode`, `kuzu_cpg_taint_flows`, `treetrace_feedback`) einlesen und erhalten (Merge statt Blind-Overwrite), damit die autonomen Nicht-Triplet-Orakel nicht nach 60s überschrieben werden!

---

## 3. Teil 3: Vollständiges Audit aller Agenten-Definitionen im Projekt

Wir haben alle 5 Agenten-Ökosysteme im Workspace und auf dem Host geprüft:

| Ökosystem | Pfad | Anzahl | Geprüfte Profile / Einheiten | Befund & Ausrichtung auf das Denksystem |
| :--- | :--- | :--- | :--- | :--- |
| **1. Rust Agent Crates** | `C:/Users/User/Desktop/Shadow1/agents/*` | **6 Crates** | `domain-curator`, `framework-specialist`, `maintenance`, `planner`, `skeptic`, `specification-author` | **Intakt (6/6).** Exportieren typsichere Rust-Entscheidungslogik (`PlannerAgent::should_schedule`, `SkepticAgent::evaluate_claim` mit 2-Zeugen-Pflicht, `FrameworkSpecialistAgent::select_fallback_arm`, `SpecificationAuthorAgent::synthesize_no_abort_spec`, `MaintenanceAgent::is_healthy`, `DomainCuratorAgent::requires_immediate_rescan`). |
| **2. GitHub Copilot Agents** | `C:/Users/User/Desktop/Shadow1/.github/agents/*.agent.md` | **11 Profile** | `sui-audit-planner`, `source-mapper`, `invariant-spec`, `fuzzer-config`, `combination-planner`, `static-checklist`, `sandbox-validator`, `evidence`, `report`, `foundry-Orchestrator`, `customization-planner` | **Intakt (11/11).** Alle Profile enthalten den kanonischen `<!-- SHADOW-COMMON-WORKFLOW BEGIN -->`-Block mit Verweis auf `docs/00-NAVIGATION-HUB.md#task-routing` und `implementation_plan.md#agent-work-order` sowie strikte Read-Only-/Defensive-Audit-Grenzen. |
| **3. Codex Agent TOMLs** | `C:/Users/User/.codex/agents/*.toml` | **7 Profile** | `shadow-coordinator`, `shadow-framework-engineer`, `shadow-knowledge-engineer`, `shadow-gcp-operator`, `shadow-evidence-reviewer`, `shadow-indexer`, `shadow-azure-devops` | **Intakt & TOML-valide (7/7).** Alle 7 Profile sind auf `EXECUTION-FIRST-20261121`, Master §49, Zero-Belobog (`Movy v0.0.4` + 8 orthogonale Verifier), Python-Kognition (`UCB1 gamma=0.95`, Sophia III, Cognee $[-0.40,-0.15]$, Kùzu W1–W11, `tree-sitter-move`, Revela, Neo4j L3, Graphnosis `.gai`, PUMA `.metta`) und E1/E2/E3-Trennung ausgerichtet. |
| **4. OpenClaw Workspaces** | `C:/Users/User/.openclaw-shadow-clean-20261111/workspaces/*` | **7 Workspaces** | `shadow-coordinator`, `shadow-framework-engineer`, `shadow-knowledge-engineer`, `shadow-gcp-operator`, `shadow-evidence-reviewer`, `shadow-indexer`, `shadow-azure-devops` | **Intakt (7/7).** Jedes Workspace-Verzeichnis besitzt `AGENTS.md`, `SOUL.md`, `TOOLS.md`, `IDENTITY.md`, `USER.md`, `HEARTBEAT.md` mit synchronisiertem Execution-First-Vertrag. *(Hinweis: Der lokale OpenClaw-Gateway-Prozess auf `127.0.0.1:18790` war gestoppt und wurde gemäß Read-Only-Regel nicht verändert).* |
| **5. Antigravity Skills** | `C:/Users/User/Desktop/Shadow1/.agents/skills/*/SKILL.md` | **4 Skills** | `shadow-core-verification`, `shadow-evidence-reviewer`, `shadow-framework-engineer`, `shadow-indexer` | **Intakt (4/4).** Alle 4 `SKILL.md`-Dateien kodifizieren den 8-Glieder-Vertrag (`Quelle → Caller → Eingabe → Verarbeitung → Ausgabe → Writer → Leser → nächste Entscheidung`), Gate A–D, Zero-Belobog und die strikte Trennung von E1/E2/E3. |

---

## 4. Teil 4: Konkrete Abnahme-Checkliste für `PKG-15` (`@pkg-rust-v2`) & `PKG-16` (`@pkg-memory-v2`)

### 4.1 Pflicht-Abnahmekriterien für `PKG-15` (Rust 28 Crates + `monitor.rs`)
1. `rust_controller/Cargo.toml` enthält wieder alle **28 lokalen Crates** (inklusive der 8 in `PKG-09` ausgehängten Crates).
2. `rust_controller/src/lib.rs` exportiert wieder `pub mod monitor;`, bindet alle 28 Crates in `pub mod _bound_crates` und gibt `bound_local_crates_count() == 28` zurück.
3. Jedes der 8 wiederhergestellten Crates + `monitor.rs` (sowie `shadow-property-backends`, `shadow-property-model`, `shadow-scheduler`) hat einen **echten funktionalen Caller** in `rust_controller/src/`:
   - `shadow_capability_registry` $\to$ `framework_adapters.rs` (`ToolArm::capability_profile`) & `multi_protocol_aggregator.rs`
   - `shadow_evidence_store` $\to$ `vm_execution_bridge.rs` (`ZeroCopyCheckpointDescriptor`) & `result_schema.rs` (`ExecutionStatus`, `PropertyStatus`)
   - `shadow_graph_model` $\to$ `dual_graph.rs` (`ProvenanceMetadata`, `GraphPlane`, `AssertionStatus`)
   - `shadow_graph_projection` $\to$ `dual_graph.rs` (`DualGraphState::project_to_bit_vector` $\to$ `BitVectorProjection`) & `search_planner.rs`
   - `shadow_graph_store` $\to$ `storage_router.rs` (`KnowledgeStoreKind`, `DataPlaneMode`, `MASTER_VM_KUZU_SHM_PATH`, `MASTER_VM_NEO4J_BOLT`, `ACTIVE_BIGQUERY_DATASET`)
   - `shadow_observability` $\to$ `main.rs` & `monitor.rs` (`TelemetrySpan`, `SYSTEM_TOTAL_AVAILABILITY`, `CASCADE_BOUNTY_GIVEN_DEFECT_PROB`)
   - `shadow_search_planner` $\to$ `search_planner.rs` (`CallGraphReachability::resolve`, `MoveFunctionVisibility`, `SearchTier`, `RAW_TRIPLET_SPACE`, `FOCUSED_MISSION_SPACE`)
   - `movy_adapter_graph` $\to$ `storage_router.rs` & `dual_graph.rs` (`MovyGraphParser::parse_repo_info`, `parse_call_graph`, `parse_type_graph`, `StructuralEdgeType`)
   - `monitor.rs` $\to$ `main.rs` (`LiveMonitor::validate_master_topology` / `fetch_vm1_telemetry`)
4. `cargo test --manifest-path rust_controller/Cargo.toml` kompiliert fehlerfrei und besteht einen expliziten Unit-Test `test_pkg15_all_28_crates_and_monitor_functionally_wired`, der `assert_eq!(rust_controller::bound_local_crates_count(), 28)` sowie die Aufrufe aller 8 reaktivierten Crates + `monitor::LiveMonitor` verifiziert.

### 4.2 Pflicht-Abnahmekriterien für die Python-Denksystem-Brücken (`PKG-15` / `PKG-16`)
1. `cartography_and_4maps.py:project_4maps_to_kuzu_l1` wird im Live-Zyklus (`shadow_movy_l0_l9_engine.py`) aufgerufen und projiziert die 6 `CAUSAL_EDGE_TYPES` in Kùzu.
2. `nonlinear_graph_engine.py:NonlinearGraphEngine.compute_loop_amplification_centrality` fließt in die Cross-Pool-Gewichtung ($K \ge 2$) von `movy_control_<target>.json` ein.
3. `asi_arch_swarm.py:compute_asi_arch_fitness` und `adk_canonical_pipeline.py:KnowledgeIsolationManager` / `ADKCanonicalOrchestrator` sind in den autonomen Zyklus von `shadow_movy_l0_l9_engine.py` eingebunden.
4. `KuzuL2Graph` in `shadow_movy_l0_l9_engine.py:2971` erhält eine echte `GraphnosisEngine`-Instanz (`graphnosis_engine != None`), und `SophiaEpisodicMemory` + `CogneeEclPipeline` + `EdgeRecoveryLoop` filtern/sichern jeden Zyklus.
5. `movy_dual_solver_sync_orchestrator.py:generate_target_movy_controls` erhält beim 60s-Sync alle `PKG-14`-Felder (`invariants`, `auto_combos`, `extra_oracle_source`, `grounded_smt_files`, `non_triplet_mode`) per Merge statt Overwrite.
