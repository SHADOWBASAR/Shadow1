# 08 — Vereinigtes Master-Graph-Modell, Framework-Logik-Transparenz, Anti-False-Positive-GQL & Multi-Tier-Speicher-Orchestrierung

> [!IMPORTANT]
> **Stand 15.11.2026 — Kanonische Bereinigung (Zero-Belobog & GCP shadow-511912)**
> Gemäß Master-Architekturplan v11.3 (`implementation_plan.md`) und `config/gcp-targets.json` gilt verbindlich:
> 1. **Zero-Belobog Doktrin:** Belobog ist vollständig stillgelegt und aus dem aktiven Verifikations- und Fuzzing-Betrieb entfernt (`wir nutzen belobog nicht mehr`). Die aktive Ausführung erfolgt exklusiv über **Movy v0.0.4 Sovereign Core** (20 Crates) sowie die **8 orthogonalen Verifikationsframeworks** (Sui Prover v1.5.3, Certora cvlm, Z3/cvc5 SMT Racer, Revela Decompiler, MoveScanner, Skry Datalog, Knowdit/ReX, PARALLAX sui-fork-real :9002/:9005). Etwaige historische Belobog-Logs, Benchmarks oder Patches dienen rein dokumentarischer Provenienz und sind als `[Historical Legacy Reference — Decommissioned under Zero-Belobog Doctrine]` archiviert.
> 2. **Kanonisches GCP-Projekt:** Aktives Ziel- und Speicherprojekt ist ausschließlich **`shadow-511912`** (Buckets `shadow-511912-*`, BigQuery Dataset `shadow_asi_arch`, Cloud Spanner `ShadowUnifiedGraph`). Veraltete Referenzen auf `shadow-9cd16` / `shadow-9cd16-513712` wurden auf `shadow-511912` umgestellt.
> 3. **Verifikations- & Evidenzprimat:** Unbestätigte historische Schätzungen (z. B. 21/56 Top Zero-Days, pauschale USD/TVL-Zahlen) sind als historische Vorfilter-Kandidaten annotiert; nur die 12 Replay-verifizierten Mainnet-Befunde gelten als formell auditiert, jedes neue Finding erfordert das strikte 4-Stufen-Gate (`Gate A -> Gate B (>= 93,46%) -> Gate D -> Gate C (> $100)`).


**Projekt SHADOW (`shadow-511912` Primary / `europe-west3` | Lokaler 16 GB PC Neo4j 5.26+ | 8 GB Jetson Orin Kùzu)**  
**Version:** 1.0 Master-Synthese (2026-10-29)  
**Konsolidierte Quellen:** `00-MASTER-ARCHITECTURE-PLAN.md` (Sektionen 1–25), `docs/01` bis `docs/06`, `.backup_tokens_cleanup_20261029_2024/*.bak`, `07graphaufbau.pdf`, `08graphstrukturen funktioenn.pdf`, `09 dom#nenwissen alle quellen.pdf`, `10 rust crates und fehlende struktur agenten.pdf` sowie Live-Telemetrie aus BigQuery `shadow-511912.shadow_asi_arch`.

---

## 1. Empirische Ist-Diagnose von BigQuery (`shadow-511912.shadow_asi_arch` — Live geprüft)

Die Live-Inspektion aller **69 Tabellen/Views** und **3 ISO GQL Property Graphs** auf dem aktiven GCP-Projekt `shadow-511912` beweist drei strukturelle Brüche, die vor dem produktiven Bug-Bounty-Loop geschlossen werden müssen:

### 1.1 Vergleich der 3 aktuell getrennten Graphen in BigQuery & im Code

| Graph / Schema | Quelle in Docs | Was stark ist (Übernehmen!) | Kritische reale Lücke (Live gemessen!) |
| :--- | :--- | :--- | :--- |
| **1. `canonical_12node_context_graph`** *(Alt-V1)* | `CANONICAL_BQ_GRAPH_ADK_V1.md` / `00-MASTER` Sek. 12 | Besitzt `12.447` `FunctionNode`- und `1.217` `ModuleNode`-Zeilen sowie Knoten für `TestRunNode`, `ProofResultNode`, `ToolCallNode`, `DeploymentNode`. | **4 von 12 Knotentabellen** (`WalletNode`, `TestRunNode`, `ToolCallNode`, `DeploymentNode`) haben **0 Kanten im DDL** (isolierte Waisen!). Nur `11` Kanten in `ModuleFunction` (99,9 % der Funktionen unverknüpft). `ray_prover_results` (`4.344` Zeilen) & `canonical_prover_results` (`600` Zeilen) hängen nicht an `ProofResultNode` (`3` Zeilen). |
| **2. `shadow_nonlinear_4map_graph`** *(4-Map GQL)* | `00-MASTER` Sek. 6, 17, 19 | **Beste Kausal- & Ökonomie-Struktur**: `ProgramNode`, `StateNode`, `EconomicNode`, `AccumulationNode` (alle 10 Micro-Drain-Metriken $\Delta_{\text{accum}}$) + `DomainSpecNode` (68 Muster mit 768-dim Embedding) + 6 starke Kanten (`PtbComposability`, `StateMutation`, `OraclePoolCoupling`, `CausalFeedbackLoop`, `TemporalAccumulation`, `PaperVsCodeDivergence`). | **Keine Execution-Ebene!** Man sieht im Graphen weder die Ausführungslogik der 10 Frameworks noch `PropertySpec`-Übersetzungsstatus, Gegenbeispiele oder das 5-Stufen-Falsifikationsgate. Alle 5 analytischen Views liefern aktuell `0` Zeilen. |
| **3. `shadow_dual_graph`** *(v3/v4 Dual-Graph)* | `docs/06` Sek. C.2 & `rust_controller/src/dual_graph.rs` | Sauberste theoretische Trennung (`PROTOCOL_GRAPH` vs. `EXECUTION_GRAPH`), `AssertionStatus`-Zyklus (`EXTRACTED` $\to$ `CONFIRMED` / `CONTRADICTED` / `STALE`) & Upgrade-Delta-Kaskade. | **In BigQuery komplett leer (`0` Knoten, `0` Kanten)!** Das generische DDL (`dual_graph_nodes`) enthält weder typisierte Provenance-Spalten (`assertion_status`, `package_digest`, `evidence_refs`, `solver_family`) noch Brückenkanten zu den 4-Map-Tabellen. |

### 1.2 Ehrlicher Befund zum Online-Domänenwissen in BigQuery

| Datenbestand / Quelle | Soll laut `docs/03` & `docs/06` (Sek. H) | Realer Live-Stand in `shadow-511912.shadow_asi_arch` | Maßnahme |
| :--- | :--- | :--- | :--- |
| **Kuratierte Sui-Move-Muster (`DOM-001..068`)** | 68 formale Muster + 9 Taxonomieklassen | **LIVE (`68` Zeilen)** in `domain_exploit_and_spec_nodes` + `9` in `sui_security_taxonomy_9classes`. | Direkt in Layer 5 des vereinigten Graphen übernehmen. |
| **Sui Mainnet Module & Funktionen** | Systempakete (`0x1`–`0x3`), DeepBook, NAVI, Cetus | **TEILWEISE LIVE**: `108` Module (`0x1`, `0x2`, `0x3`, `0xdee9`), `12.447` Funktionen, aber Kanten fehlen. | AST/CFG/DFG-Kanten für NAVI Prime, Cetus, Suilend, Scallop vollständig materialisieren. |
| **`vuln_lake_2_normalized` (`1.921` Zeilen)** | Move/Sui Cyber-Lake | **FEHLBELEGT**: `1.754` Zeilen sind generische **CISA-KEV IT-CVEs** (Microsoft `390`, Cisco `101`, Apple `95`, WordPress `6`...), `163` sind `crates.io` Rust-CVEs, und **nur `4` Zeilen** sind `sui_move_mainnet`! | CISA-KEV IT-CVEs strikt aus dem Move-Graphen isolieren; `crates.io` (`163`) nur für `adapters/rust-fuzz` nutzen. |
| **`full_sui_move_security_corpus` (`5.004` Zeilen)** | Externe Audits & Writeups | **LOKALE REPO-CHUNKS**: `3.399` Zeilen aus `external_frameworks` (Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]/Prover Code) + `1.195` aus `haki_sui_shadow`. | Nicht als externe Vulnerability-DB zählen; gehört in `CodewissenStore` / Tool-Doku. |
| **Gruppe 1 Online-Quellen** (`MVD v3.0` 1.100+ Findings, `Solodit Move`, `Awesome Move Security` 32 Audits, `Sui MVR`) | 1.500+ deduplizierte Move-Findings | **FEHLT NOCH (`0` externe MVD/Solodit-Zeilen in BigQuery)!** (`sui_audit_reports_lake` hat nur `5` Zeilen). | Echter Online-Harvester mit `SHA-256(normalized_url::normalized_title)` (`H.2`) in dedizierte Tabelle `domain_group1_move_findings` laden. |
| **Gruppe 2 Vorlagen** (`MoveScanner` 12 Cross-Module Typen, `MoveScan` ISSTA'24, `Sui Oracle Safety`) | 12+ parametrische `PropertySpec`-Templates | **NUR IM DOKUMENT (`docs/06` H.1)**, noch keine eigene BigQuery/Neo4j-Tabelle `property_spec_templates`. | Als typisierte `PropertySpecTemplate`-Knoten materialisieren. |
| **Gruppe 3 Ground-Truth Kalibrierpaare** (Cetus, Typus, Nemo, Thala, MoveCTF, MetaTrust CTF) | Verwundbare **und** gepatchte Paket-Paare | Nur als Textbeschreibung vorhanden, nicht als ausführbare Positiv/Negativ-Benchmark-Paare verknüpft. | Tabelle `domain_group3_calibration_pairs` (`vuln_digest` vs. `patched_digest`) für Phase-6-Gate anlegen. |

---

## 2. Das Vereinigte Master-Graph-Modell (`shadow_unified_dual_graph_v4`)

Wir verschmelzen die **besten Teile aller 3 Graphen** zu **einem einzigen, widerspruchsfreien Dual-Graph-Schema**, das identisch in **BigQuery ISO GQL (`GRAPH_TABLE`)**, **Neo4j 5.26+ (16 GB PC)** und als kompakter **Hot-Subgraph in Kùzu / Graphnosis (8 GB Jetson / PC)** läuft:

```mermaid
flowchart TB
    subgraph PLANE1 ["EBENE 1: PROTOCOL, ECONOMIC & CAUSAL GRAPH (Strukturelle Wahrheit)"]
        P_Proto["ProtocolNode<br>(NAVI Prime, Cetus, Suilend, DeepBook)"]
        P_Pkg["PackageVersionNode<br>(package_id, package_digest, upgrade_epoch)"]
        P_Mod["ModuleNode & FunctionNode<br>(AST, CFG, DFG, visibility, abilities)"]
        P_State["StateObjectNode (Map 2)<br>(SharedObject, DynamicField, HotPotato, Capability)"]
        P_Econ["EconomicOracleNode (Map 3)<br>(Pool Reserve, Share Ratio, Pyth/Supra Lag & Conf)"]
        P_Accum["AccumulationWindowNode (Map 4)<br>(Delta_accum, 10 Micro-Drain-Metriken, 4 Zoomstufen)"]
        P_Domain["DomainPattern & PropertySpecNode (Layer 5)<br>(Gruppen 1-3, 6 Kanäle, Producer/Propagator/Monetizer)"]

        P_Proto -->|OWNS_PACKAGE| P_Pkg
        P_Pkg -->|UPGRADES_TO| P_Pkg
        P_Pkg -->|CONTAINS_FN| P_Mod
        P_Mod -->|ACQUIRES_MUT / WRAPS / REQUIRES_CAP| P_State
        P_State -->|PRICED_BY / COUPLED_POOL| P_Econ
        P_Econ -->|CAUSAL_FEEDBACK_LOOP| P_Econ
        P_Econ -->|ACCUMULATES_DRIFT| P_Accum
        P_Domain -->|TARGETS_SLICE| P_Mod
    end

    subgraph PLANE2 ["EBENE 2: EXECUTION, FRAMEWORK-LOGIC & ANTI-FP GRAPH (Beweise & Versuche)"]
        E_Art["CompiledArtifactNode<br>(Movy Oracle [Hist: Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]] | Prover #[ext(spec)] | #[test] | Replay)<br>compiler_status != SILENT_DROP"]
        E_Exec["FrameworkExecutionNode (Alle 10 Tools)<br>execution_status != property_status<br>+ Interne Tool-Logik-Telemetrie"]
        E_Fork["ParallaxForkReplayNode<br>(checkpoint_seq, delta_accum_net, gas_mist, repro_score)"]
        E_Find["FindingCandidateNode<br>(assertion_status: HYPOTHESIZED -> TESTED -> CONFIRMED/CONTRADICTED)"]
        E_Gate["ValidationDecisionNode (5-Stufen Anti-FP Gate)<br>Unabhängige Solver-Familie + Patched-GT-Kontrolltest"]
        E_Mem["CognitiveMemoryNode<br>(Sophia III Episode | PUMA MeTTa Rule | Cognee ECL Penalty)"]

        P_Domain -->|COMPILES_TO| E_Art
        E_Art -->|EXECUTED_BY| E_Exec
        E_Exec -->|REPLAYED_ON_SNAPSHOT| E_Fork
        E_Exec -->|PRODUCES_CANDIDATE| E_Find
        E_Fork -->|PROVES_EXTRACTION| E_Find
        E_Find -->|GATED_BY_5STAGE| E_Gate
        E_Gate -->|UPDATES_MEMORY| E_Mem
        E_Mem -.->|STEERS_UCB1_AND_FILTER| P_Domain
    end
```

---

## 3. Framework-Logik-Prüfung & Anti-False-Positive direkt über den Graphen

Damit **Argon, Flash und der `rust_controller`** über den Graphen sofort erkennen, **ob ein Framework intern korrekt gearbeitet hat** oder ob ein Schein-Ergebnis / False Positive vorliegt, speichert jeder `FrameworkExecutionNode` zwingend folgende **Framework-Logik-Inspektionsfelder**:

### 3.1 Graph-Inspektionsmatrix der 10 Frameworks (Erkennung fehlerhafter Tool-Logik)

| Framework | Pflicht-Telemetriefelder im `FrameworkExecutionNode` | Graph-Regel: Wann arbeitet das Framework FALSCH (Schein-Ergebnis)? | Automatische Reaktion im Graph / `rust_controller` |
| :--- | :--- | :--- | :--- |
| **1. Movy v0.0.4 Sovereign Core** [Hist: Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]] (`concolic`) | `paths_explored`, `branches_inverted`, `hot_potato_paired`, `entry_abort_rate` | `execution_status = COMPLETED`, aber `paths_explored <= 1` oder `entry_abort_rate > 0.98` (Harness scheitert sofort am Typ-/Receipt-Setup!). | Markiere Lauf als `INCONCLUSIVE (HARNESS_TYPE_BLOCK)`, **niemals** als „sicher“ (Regel 2); Trigger an `maintenance` / `Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]` Type-Graph-Builder. |
| **2. Movy** (`fuzzer`) | `mutated_ptb_count`, `live_objects_bound`, `oracle_assertions_checked` | `oracle_assertions_checked == 0` (Fuzzer lief nur auf Panic/Abort, ökonomisches Solvenz-Orakel wurde gar nicht aufgerufen!). | Blockiere `NO_VIOLATION_OBSERVED`; erzwinge Neu-Kompilierung aus `PropertySpec` Artefakt #1. |
| **3. Asymptotic `sui-prover`** | `annotated_specs_count`, `verified_targets`, `boogie_vc_count`, `vacuous_requires_check` | **Vacuous Truth Falle**: `property_status = PROVED`, aber `verified_targets == 0` (Funktion hatte kein `#[ext(spec(prove))]`!) **oder** widersprüchliche `requires(...)` macht Vorbedingung unerfüllbar (`UNSAT` ohne Codepfad). | Graph-Kante `VACUOUS_PROOF_DETECTED` $\to$ Status wird hart auf `INCONCLUSIVE` zurückgesetzt (Regel 3 & 5)! |
| **4. Z3 / cvc5 SMT** | `solver_family` (`Z3_BV256` vs. `CVC5_CRYPTOMINISAT`), `bitwidth`, `quantifier_instantiations`, `unsat_core_hash` | Bit-Breiten-Verkürzung (`u64` statt `(_ BitVec 256)` bei Q64.64 Shifts) oder identische `solver_family` als „Zweitprüfung“ genutzt. | GQL Anti-FP-Gate verweigert `CONFIRMED`, wenn `exec_1.solver_family == exec_2.solver_family` (verhindert Z3+Z3 Schein-Konsens, Regel 4!). |
| **5. Certora `cvlm`** | `cvlm_rule_name`, `cvlm_assert_hit_count`, `parametric_fn_candidates` | `cvlm_assert_hit_count == 0` (Regel kompiliert, erreicht aber `cvlm_assert!` nicht). | Markiere `PARTIALLY_SUPPORTED` / `INCONCLUSIVE`. |
| **6. `revela_sui`** | `bytecode_sha256`, `decompiled_fn_ratio`, `struct_layout_complete` | KI behandelt dekompilierten Text als exakten Originalquellcode trotz fehlender Generics/Macros. | Graph setzt `source_fidelity = DECOMPILED_APPROX`; Typbindung darf nur aus `sui-compiler` Bytecode kommen. |
| **7. PARALLAX `sui-fork`** | `checkpoint_seq`, `fresh_snapshot_repros`, `delta_accum_net`, `gas_cost_mist` | Gegenbeispiel bricht auf frischem Mainnet-Checkpoint ab oder $\Delta_{\text{accum}} \le 0$ nach Gas & Gebühren. | Stufe-4-Gate verwirft Kandidat als `CONTRADICTED` $\to$ Eintrag in Sophia III Negative Cache & Cognee Penalty. |
| **8. Skry / `tree-sitter-move`** | `ast_parse_errors`, `taint_hops`, `overapprox_warning` | Statischer Taint-Pfad ohne dynamische Erreichbarkeit (klassischer Linter-False-Positive). | Darf `assertion_status` maximal auf `HYPOTHESIZED` setzen, **niemals** auf `CONFIRMED`! |

### 3.2 Die kanonische Anti-False-Positive GQL/Cypher-Gate-Abfrage (in BigQuery & Neo4j identisch ausführbar)

Ein `FindingCandidateNode` wird vom `rust_controller` **nur dann** für Argon/Flash als echter Bug-Bounty-Treffer freigegeben, wenn diese Graph-Abfrage einen Treffer liefert:

```sql
-- Kanonisches 5-Stufen + 7-Regeln Anti-False-Positive Gate (ISO GQL auf BigQuery & Cypher auf Neo4j)
SELECT * FROM GRAPH_TABLE(
  `shadow-511912.shadow_asi_arch.shadow_unified_dual_graph_v4`
  MATCH (pkg:PackageVersionNode)-[:CONTAINS_FN]->(fn:FunctionNode)<-[:TARGETS_SLICE]-(spec:PropertySpecNode),
        (spec)-[c1:COMPILES_TO]->(art1:CompiledArtifactNode)-[:EXECUTED_BY]->(exec1:FrameworkExecutionNode),
        (spec)-[c2:COMPILES_TO]->(art2:CompiledArtifactNode)-[:EXECUTED_BY]->(exec2:FrameworkExecutionNode),
        (exec1)-[:PRODUCES_CANDIDATE]->(find:FindingCandidateNode)<-[:CORROBORATED_BY]-(exec2),
        (exec1)-[:REPLAYED_ON_SNAPSHOT]->(fork:ParallaxForkReplayNode),
        (spec)-[:CALIBRATED_AGAINST]->(gt:CalibrationPairNode)
  WHERE c1.compiler_status = 'SUPPORTED'
    AND exec1.execution_status = 'COMPLETED'
    AND exec1.property_status IN ('DISPROVED', 'VIOLATION_CANDIDATE')
    AND exec2.execution_status = 'COMPLETED'
    AND exec1.solver_family != exec2.solver_family        -- Regel 4: Echte Solver-Unabhängigkeit (z.B. Belobog_Concolic != CVC5 / Certora)
    AND exec1.vacuous_requires_check = FALSE             -- Regel 3: Kein leerer/unerfüllbarer Spec-Beweis
    AND gt.patched_false_positive_count = 0              -- Regel 5: Spec feuert NICHT auf gepatchter Ground-Truth!
    AND fork.reproducibility_score >= 0.95               -- Stufe 4: Reproduzierbar auf frischem Checkpoint
    AND fork.delta_accum_net > 0                         -- Ökonomischer Netto-Schaden bewiesen
    AND find.package_digest = pkg.package_digest         -- Regel 7: Exakte Bytecode-Versionsbindung (nicht STALE)
  COLUMNS (
    find.finding_id, pkg.protocol_name, fn.function_name,
    exec1.tool_name AS primary_tool, exec2.tool_name AS independent_tool,
    fork.checkpoint_seq, fork.delta_accum_net
  )
);
```

---

## 4. Google Cloud Plattform-Entscheidung: Reicht BigQuery (+ BigQuery AI) aus oder welche GCP-Dienste brauchen wir zusätzlich?

Basierend auf der offiziellen Google Cloud Architektur-Dokumentation (`bigquery/docs/graph-compare` & `spanner/docs/graph/overview`) gilt eine glasklare Aufgabenteilung nach **Latenz und Kosten**:

| Plattform / Dienst | Offizielle Stärke & Latenz | Schwäche / Kostenfalle | Verbindliche Rolle in Project SHADOW |
| :--- | :--- | :--- | :--- |
| **1. BigQuery Property Graph + BigQuery AI (`shadow-511912`)** | • Serverless Petabyte-OLAP, ISO GQL (`GRAPH_TABLE`)<br>• **In-Warehouse KI**: `AI.GENERATE`, `AI.DETECT_ANOMALIES` (auf `AccumulationNode`-Zeitreihen!), `AI.CLASSIFY`, `VECTOR_SEARCH` (768-dim)<br>• Extrem günstig (~$5–$20/Monat). | **Abfragelatenz: `300 ms – 5 s` (Batch/Scan-Engine)!** Untauglich für Mikrosekunden-Entscheidungen im engen Fuzzer-/Bandit-Loop. | **Zentrales Cloud Cyber-Lake, globales Langzeit-Graphgedächtnis & autonome Hintergrund-Hypothesensuche** (über alle Protokolle & Epochen). |
| **2. GCP Firestore (Native Mode, `shadow-511912`)** | • **`< 15 ms` Echtzeit-Push/Listener** zwischen Cloud-VMs, lokalem `rust_controller` und IDE<br>• **Free Tier** (50k Reads / 20k Writes / Tag = **0,00 €**). | Kein Graph-Traversierer. | **Echtzeit-Ergebnis- & Job-Mailbox (`hot_dispatch_and_verdicts`)**! Sobald Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]/Prover auf der Cloud-VM fertig ist, landet das kompakte `NormalizedExecutionResult` in `< 15 ms` bei `rust_controller`, Argon & Flash! |
| **3. Vertex AI Context Cache + Vertex AI RAG Engine (`shadow-511912`)** | • Bereits live (`ragCorpora/6917529027641081856` & `shadow-4map-context`)<br>• Spart **85 % Input-Tokens** bei Cloud-LLM-Läufen. | Nur für semantischen Kontext, ersetzt keinen exakten Kausalgraphen. | **Cloud-`DokuwissenStore` & 0-Re-Prompting-Cache** für ADK-Agenten und Flash. |
| **4. Cloud Spanner Graph** | • Exakt gleiches ISO-GQL-Schema wie BigQuery Graph bei `< 5 ms` OLTP-Latenz + Change Streams. | **Kostenfalle nach Free-Trial**: Spanner Enterprise kostet **~$650+/Monat** im Dauerbetrieb (`shadow-511912` ist bereits `BILLING_DISABLED`). | **NICHT kostenpflichtig buchen!** Unser lokaler **Neo4j 5.26+ (16 GB PC)** + **Kùzu (8 GB Jetson)** liefert dieselbe `< 2 ms` OLTP-Graph-Power für **0,00 € Cloud-Kosten**! (Optional nur 90-Tage Free-Trial auf `shadow-511912 [Historical Source: shadow-9cd16]`). |
| **5. AlloyDB AI / Cloud SQL** | • Schnelle `pgvector` ScaNN-Suche. | Dauerhaft laufende VM (~$150–$300/Monat). | **Weglassen** — vollständig abgedeckt durch Neo4j 768-dim HNSW (lokal) + BigQuery `VECTOR_SEARCH` + Vertex RAG. |

---

## 5. Wie alle Gedächtnis-Layer (Neo4j, Kùzu, Graphnosis, Sophia III, PUMA, Cognee) real zusammenarbeiten & Ergebnisse direkt an Argon, Flash und `rust_controller` liefern

Der entscheidende Punkt für erfolgreiche Bug Bounties ist: **Kein Speicher darf ein toter Archiv-Friedhof sein!** Jede Schicht hat genau **eine aktive Echtzeit-Funktion** im geschlossenen Regelkreis:

### 5.1 Die präzise Funktionsmatrix der 6 aktiven Speicher-Layer

1. **Kùzu Embedded CPG (`15 µs`, Rust FFI auf 8 GB Jetson Orin & PC)**:
   - **Rolle**: Heißer Code- & Zustandsgraph (`AST + CFG + DFG + SharedObject`).
   - **Aktive Steuerung**: Führt in `search_planner.rs` die deterministische 3-Stufen-Filterung ($\Omega_{\text{raw}} = 4.060 \to 96 + 300 + 400 = 796$ Prüfaufträge) in `< 5 ms` mit **0 LLM-Tokens** aus.
2. **Graphnosis (`.gai` Dual-Graph Engramm, Zero-Embedding auf Jetson & PC)**:
   - **Rolle**: Deterministische Konflikt-Adjudikation zwischen `Protocol Graph` und `Execution Graph` ohne Vektor-Unschärfe.
   - **Aktive Steuerung**: Verwaltet den `AssertionStatus` (`EXTRACTED` $\to$ `CONFIRMED` / `CONTRADICTED` / `STALE`) und schlägt bei Paket-Upgrades sofort die `STALE`-Kaskade an.
3. **Neo4j 5.26+ auf dem lokalen 16 GB PC (`4 GB Heap / 4 GB PageCache / 2 GB HNSW`)**:
   - **Rolle**: Vollständiger 1:1 Online-Spiegel (`< 2 ms` OLTP) des vereinigten BigQuery-Graphen **plus** sofortiger Notfall-Failover (`DataPlaneMode::Neo4jFailover` in `storage_router.rs`).
   - **Direkter Rückkanal an Argon, Flash & Frameworks**:
     * `rust_controller` liest/schreibt über Bolt (`bolt://127.0.0.1:7687`, `neo4rs`).
     * **Argon & Flash in Antigravity IDE** greifen über MCP (`mcp-neo4j-cypher` / `sui-shadow-audit-local`) **direkt** auf verifizierte Subgraphen, Counterexamples und Tool-Telemetrie zu — ohne BigQuery-Wartezeit und ohne Token-Dumps!
4. **Sophia III (`asi_arch_memory.db` SQLite lokal + `sophia_iii_episodes` in BigQuery)**:
   - **Rolle**: Episodisches System-3-Gedächtnis mit Schlüssel `SHA-256(normalized_ast_topology + invariant_id + package_digest)`.
   - **Aktive Steuerung**: Bevor irgendein LLM oder schweres Tool startet, prüft `rust_controller` Sophia III:
     * *Treffer `dead_end_refuted`*: Mission wird in `0,1 ms` übersprungen (**spart 80–90 % redundante Suche**).
     * *Treffer `verified_pattern`*: Erfolgreiche historische Beweistrajektorie wird als Feld #5 direkt in das `MinimalAiContextPacket` für Flash/Codex injiziert.
5. **PUMA (Hyperon / MeTTa Symbolisches Regel-Gedächtnis)**:
   - **Rolle**: Formale Move-Typsystem- & Kontexthygiene-Schicht zwischen mehreren KIs (Argon, Flash, Azure Foundry `model-router`).
   - **Aktive Steuerung**: Prüft symbolisch vor jeder Tool-Ausführung, ob eine vorgeschlagene `PropertySpec` gegen Move-Linearitätsgesetze verstößt (z. B. Hot-Potato ohne `drop` nicht konsumiert, unmögliche `key/store`-Kombination) und trennt strikt unbewiesene Hypothesen-Kontexte von bewiesenen Fakten.
6. **Cognee (ECL: Extract – Cognify – Load Selbstverbesserungs-Memory)**:
   - **Aktueller Ist-Stand im Repo**: In `src/sui_audit_workflow/memory_graph.py` bisher nur ein statischer SQLite-Parser!
   - **Upgrade zum vollwertigen Feedback-Layer**:
     * **Extract**: Liest jeden fehlgeschlagenen Prover-/Fuzzer-Lauf und jedes vom Anti-FP-Gate abgelehnte False Positive (`CONTRADICTED`).
     * **Cognify**: Extrahiert den Fehlergrund (z. B. *„Pyth Confidence Drift ohne Volatilitäts-Guard war auf Pool X ein False Positive wegen Admin-Pause-Cap“* oder *„Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine] braucht Hilfsfunktion `init_market_for_testing` für NAVI Reserve“*).
     * **Load**: Schreibt (a) **UCB1-Penalty-Gewichte** (3x False Positive $\implies$ Prioritäts-Abwertung im Scheduler) und (b) **Harness-Reparatur-Wissen** direkt in Neo4j & BigQuery zurück!

---

### 5.2 Der geschlossene Echtzeit-Rückkanal an Argon & Flash (Wie Bug Bounty operativ funktioniert)

```mermaid
sequenceDiagram
    autonumber
    participant Sui as Sui Mainnet gRPC (Jetson / EDSS)
    participant Rust as rust_controller Daemon (Lokal / Jetson)
    participant Store as Aktiver Speicher-Ring (Neo4j + Kùzu + Sophia + Cognee + Firestore/BQ)
    participant VM as Cloud-VM Worker (Movy v0.0.4 / Sui Prover / Z3 / PARALLAX [Belobog decommissioned])
    participant AI as Argon & Flash (Antigravity IDE + Foundry model-router)

    Sui->>Rust: Neues Package / Upgrade Digest erkannt (Trigger 1/2)
    Rust->>Store: 1) Kùzu 3-Stufen-Filter (4.060 -> 796) + 2) Sophia III Dead-End-Check (0 Token)
    Store-->>Rust: Fokussierte Top-Missionen + PUMA Regel-Check + Cognee Harness-Hints
    Rust->>VM: Dispatch PropertySpec Artefakte #1-#4 (WireGuard / Cloud Run / VM)
    VM->>Store: Schreibt NormalizedExecutionResult + Tool-Logik-Telemetrie (<15ms Firestore + BQ Sync)
    Store->>Rust: Push-Event -> 5-Stufen Anti-FP GQL-Gate prüft Solver-Unabhängigkeit & Fork-Profit
    alt Kandidat besteht alle 5 Stufen & 7 Regeln (Score >= 0.85)
        Rust->>Store: Setzt Finding auf CONFIRMED in Neo4j & BigQuery
        Store-->>AI: Liefert 15-Zeilen / 6-Felder Evidenzpaket direkt per MCP an Argon & Flash!
        AI->>AI: Argon + Foundry model-router prüfen Kausalbeweis & erstellen Immunefi/HackenProof Report
    else Scheitert / Schein-Beweis / Stagnation (3x)
        Rust->>Store: Sophia III speichert Negative-Cache + Cognee senkt UCB1-Gewicht (0 Argon-Tokens!)
    end
```

---

## 6. Geordneter Ausführungsplan (sobald Flash auf der Cloud-VM fertig ist)

1. **Schritt 1 — Rust-Controller Abgleich nach Flash-Abschluss (ohne unautorisiertes `cargo test`)**:
   - Prüfung der von Flash auf der VM gebauten Crate-/Adapter-Artefakte gegen die 6 offenen Punkte (`main.rs` Daemon-Loop, 15 % UCB1-Reserve, Trigger 8/9, Regeln 6/7 + Tool-Logik-Telemetrie in `result_schema.rs`, `specs/` Schwester-Paket in `vm_execution_bridge.rs`, aktiver Bolt/HTTP-Switch in `storage_router.rs`).
2. **Schritt 2 — Vereinigtes Graph-DDL (`shadow_unified_dual_graph_v4`) auf `shadow-511912` & lokalem Neo4j 5.26+ ausrollen**:
   - Zusammenführung von `shadow_nonlinear_4map_graph`, den 12.447 Funktionsknoten aus `canonical_12node_context_graph` und der typisierten `EXECUTION_GRAPH`-Ebene aus `docs/06` inkl. der Anti-False-Positive GQL-Gate-View.
   - Bereinigung von `vuln_lake_2_normalized` (Trennung der 1.754 CISA-KEV IT-CVEs vom Sui-Move-Graphen).
3. **Schritt 3 — Echte Online-Domänenwissens-Ingestion (Gruppen 1, 2 & 3 mit `H.2` Hash-Deduplizierung)**:
   - Ingestion von **MVD v3.0**, **Solodit Move**, **Awesome Move Security**, **MoveScanner (12 Templates)** und **MoveCTF / MetaTrust / Cetus / Typus Ground-Truth-Paaren** in BigQuery `shadow-511912 [Historical Source: shadow-9cd16]` $\leftrightarrow$ lokales Neo4j.
4. **Schritt 4 — Direkt-Anbindung des Speicher-Rings an Antigravity (Argon & Flash) + `rust_controller`**:
   - Aktivierung der schnellen Ergebnis-Abfrage (`get_verified_bounty_candidates`, `inspect_framework_logic_graph`, `cognee_feedback_update`) im lokalen `sui-shadow-audit-local` FastMCP-Server + Neo4j Bolt (`:7687`) + Firestore Hot-Mailbox.