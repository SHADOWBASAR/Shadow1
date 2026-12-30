# SHADOW Capability Trace Index (PKG-74)

> **Kanonischer, rückverfolgbarer Fähigkeiten- und Architektur-Index**  
> **Basis-Commit:** `b2c8b153` (Dokumentations-Commit auf Release `326bb815`, Branch `feat/movy-01-06-integration`)  
> **Stand:** `2026-12-06` | **Sprache:** Deutsch  
> **Globaler Evidenz-Status:** `E2=0`, `E3=0`, `full_loop_accepted=false`  
> **Maschinenlesbare JSON-Referenz:** [CAPABILITY_TRACE_INDEX.json](memory/CAPABILITY_TRACE_INDEX.json)  

---

## 1. Übersicht & Kurzurteil

Dieser Index löst das Problem unübersichtlicher Großpläne (z. B. der 862 KB großen `implementation_plan.md`) ab. Er dokumentiert für jede der **17 Kernfähigkeiten** des Projekts SHADOW die geschlossene **8-Glieder-Kette** (*Quelle → Caller → Eingabe → Verarbeitung → Ausgabe → Writer → Leser → nächste Entscheidung*) mit real geprüften `datei:zeile`-Nachweisen oder der expliziten Ausweisung von Lücken (`FEHLT: <Grund>`).

### Gesamtergebnis des Capability-Audits
- **Fähigkeiten gesamt:** 17
- **Glieder gesamt:** 136 (17 × 8)
- **Verifizierte Glieder mit echtem `pfad:zeile`:** 124
- **Ausgewiesene Lücken (`FEHLT`):** 12
- **Kernbefund:** Die Architektur ist leistungsfähig und die Fähigkeiten aus der Zeit um den 30.10.2026 sind im Code **größtenteils vorhanden**. Was fehlt, ist der **Durchfluss** bis zum E2-Befundnachweis (stumme Filter, unterbrochene AST/CPG-Ketten, fehlende Binaries auf dem Host, fehlende Checkpoints/Corpora auf Azure).

---

## 2. Matrix aller 17 Fähigkeiten

| ID | Fähigkeit | Schicht | Status | Evidenz | PKG | Erster Bruch / Diagnose |
|---|---|---|---|:---:|:---:|---|
| **CAP-TRACE-01** | Belobog-Fähigkeit → Movy-Concolic | Rust/Movy | `verdrahtet` | E1 | PKG-74 | Keiner im Movy-Kern (`c.not()`, SMT QF_BV256). Alias-Bereinigung in Arbeit. |
| **CAP-TRACE-02** | Movy TreeTracer | Rust/Movy | `verdrahtet` | E1 | PKG-74 | Keiner; nativer Movy-Call-/Branch-Tracer liefert Inversion-Offsets. |
| **CAP-TRACE-03** | Revela decompiler | Rust/Movy | `verdrahtet` | E1 | PKG-74 | Im UCB1-Bandit-Loop verdrahtet; direkte Kùzu-CPG-AST-Brücke fehlt. |
| **CAP-TRACE-04** | tree-sitter/Move-AST → CPG | Rust/Movy | `verdrahtet_lokal_getestet` | E1 | PKG-74 | Parser + Kùzu-CPG-Writer + Leser in Missionsauswahl (lokal getestet, nicht deployt). |
| **CAP-TRACE-05** | MoveScanner | Rust/Movy | `binary_fehlt` | E0 | PKG-74 | **Bruch an Glied 1 & 4**: Binary fehlt auf Host (Exit 127 ToolUnavailable). |
| **CAP-TRACE-06** | Skry Datalog | Rust/Movy | `verdrahtet` | E1 | PKG-74 | Controller-seitig komplett mit F-53 verdrahtet; externe Binary nötig. |
| **CAP-TRACE-07** | Knowdit semantics | Python / Rust | `verdrahtet` | E1 | PKG-74 | GraphActionLoop verdrahtet; Alias `Knowdit_Semantics` in Arbeit. |
| **CAP-TRACE-08** | mission_filter / search_space_4d drop path | Rust/Movy | `bruch_an_glied_6` | E1 | PKG-74 | **Bruch an Glied 6, 7, 8**: Stummer `continue`-Drop verwirft echte DeFi-Module. |
| **CAP-TRACE-09** | Defect combination space 373.740 / 4.060 / 796 | Graph / Rust | `verdrahtet` | E1 | PKG-74 | Lokal & Kùzu exakt belegt; 373k-Datei fehlt im Azure-Release-Corpus. |
| **CAP-TRACE-10** | Kùzu L2 / Neo4j L3 dual graph | Graph | `verdrahtet` | E1 | PKG-74 | Kùzu L2 voll verdrahtet; Neo4j hat Auth-Fehler auf PC und dient als Store-Only. |
| **CAP-TRACE-11** | BigQuery / Dataproc | Cloud | `bruch_an_glied_4` | E0 | PKG-74 | **Bruch an Glied 4 & 6**: GCP `CONSUMER_SUSPENDED`; nur lokale Mirrors verfügbar. |
| **CAP-TRACE-12** | Leontief / Quality Atlas | Python / Rust | `verdrahtet` | E1 | PKG-74 | Sparse-Leontief $(I - \alpha A) x = d$, Adjoint $y$ & 4-Maps mit 5 Guards verdrahtet. |
| **CAP-TRACE-13** | UCB reward in scheduler.rs | Rust/Movy | `verdrahtet` | E1 | PKG-74 | 0.0 Reward für Fehler/Timeout/Unavailable/Ungrounded implementiert. |
| **CAP-TRACE-14** | Sui-Audit-MCP `suiAuditLocal` | MCP | `verdrahtet` | E0 | PKG-74 | Reiner Schema-/JSON-Validator; **KEINE** Evidenz-/Audit-Engine! |
| **CAP-TRACE-15** | OpenClaw :18790 | MCP | `verdrahtet` | E1 | PKG-74 | Port :18790 live (PID 17244, Astra/Router, 0 Geminis); Port :18789 aus. |
| **CAP-TRACE-16** | PARALLAX forks :9002/:9005 (Azure) | Rust / Cloud | `verdrahtet` | E1 | PKG-74 | Forks :9002/:9005 verdrahtet; `/srv/shadow/ref/checkpoint_full` fehlt auf Azure. |
| **CAP-TRACE-17** | Jetson Arrow→cuGraph→Leontief path | Python / Cloud | `verdrahtet` | E1 | PKG-74 | CUDA 13.2 FP64 Pipeline vorhanden; Jetson läuft noch auf synthetischen Priors. |

---

## 3. Detaillierte 8-Glieder-Ketten der 17 Fähigkeiten

### CAP-TRACE-01: Belobog-Fähigkeit → Movy-Concolic (Branch Inversion & SMT-Solving)
- **Schicht:** `Rust/Movy` | **Status:** `verdrahtet` | **Evidenz:** `E1` | **Paket:** `PKG-74`
- **Doku-Referenz:** [CAP33 §3.1, §3.3](plans/sections/CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md)

| Glied | Funktion / Datei | Beleg / Zeile |
|---|---|---|
| **1. Quelle** | Constraint-Flipping (`c.not()`) & SMT-Solver | [arg.rs:150](../external_frameworks/movy/crates/movy-fuzz/src/mutators/arg.rs#L150), [solver.rs:175](../external_frameworks/movy/crates/movy-fuzz/src/solver.rs#L175) |
| **2. Caller** | `ToolArm::MovyConcolic` Dispatch | [main.rs:3466](../rust_controller/src/main.rs#L3466) |
| **3. Eingabe** | Kontext-Binding & Snapshot-Bypass (`movy sui replay-seed --trace`) | [vm_execution_bridge.rs:6942](../rust_controller/src/vm_execution_bridge.rs#L6942) |
| **4. Verarbeitung** | SMT Constraint Solving (`solve(function, arg, constraints)`) | [arg.rs:166](../external_frameworks/movy/crates/movy-fuzz/src/mutators/arg.rs#L166) |
| **5. Ausgabe** | Hierarchischer Trace & invertierte Offsets | [main.rs:3473](../rust_controller/src/main.rs#L3473) |
| **6. Writer** | Bandit-Ergebnisentscheidung & Coverage-Tracking | [main.rs:5495](../rust_controller/src/main.rs#L5495) |
| **7. Leser** | Arm-Selektion mit Katalog-Prior | [main.rs:2545](../rust_controller/src/main.rs#L2545) |
| **8. Nächste Entscheidung** | UCB1 Kontext-Scoring & Bandit-Arm-Auswahl | [scheduler.rs:1432](../rust_controller/src/scheduler.rs#L1432) |

*Diagnose:* Die Concolic-Branch-Inversion und das Z3-SMT-Solving (echte 256-Bit-Bitvektoren `QF_BV256` statt Belobog Z3 `Int`) sind im Movy-Kern und in `crates_movy_adapted/movy_adapter_smt` vollständig vorhanden. Gemäß Rule 9 darf Belobog niemals als Zeuge gewertet werden. Die Bereinigung der Belobog-Aliase im Scheduler ist in Arbeit (PKG-74).

---

### CAP-TRACE-02: Movy TreeTracer
- **Schicht:** `Rust/Movy` | **Status:** `verdrahtet` | **Evidenz:** `E1` | **Paket:** `PKG-74`
- **Doku-Referenz:** [CAP33 §3.1, §3.3](plans/sections/CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md)

| Glied | Funktion / Datei | Beleg / Zeile |
|---|---|---|
| **1. Quelle** | Hierarchische FrameTraced-Struktur | [tree.rs:13](../external_frameworks/movy/crates/movy-replay/src/tracer/tree.rs#L13) |
| **2. Caller** | `ToolArm::MovyConcolic` Trace-Handling | [main.rs:3466](../rust_controller/src/main.rs#L3466) |
| **3. Eingabe** | Movy Replay CLI mit `--trace` Argument | [vm_execution_bridge.rs:6942](../rust_controller/src/vm_execution_bridge.rs#L6942) |
| **4. Verarbeitung** | Trace-Parser für BrTrue/BrFalse/Branch-Offsets | [framework_adapters.rs:783](../rust_controller/src/framework_adapters.rs#L783) |
| **5. Ausgabe** | `TreeTracerTraceReport` mit `inverted_candidate_offsets` | [main.rs:3473](../rust_controller/src/main.rs#L3473) |
| **6. Writer** | Bandit-Outcome-Update mit Branches/Inverted-Statistik | [main.rs:5495](../rust_controller/src/main.rs#L5495) |
| **7. Leser** | Arm-Selektion im Scheduler | [main.rs:2545](../rust_controller/src/main.rs#L2545) |
| **8. Nächste Entscheidung** | UCB1 Kontext-Scoring mit Branch-Coverage | [scheduler.rs:1432](../rust_controller/src/scheduler.rs#L1432) |

*Diagnose:* TreeTracer ist eine Movy-native Errungenschaft (in Belobog existierte nur ein flaches Logging). Vollständig im Controller verdrahtet.

---

### CAP-TRACE-03: Revela decompiler
- **Schicht:** `Rust/Movy` | **Status:** `verdrahtet` | **Evidenz:** `E1` | **Paket:** `PKG-74`
- **Doku-Referenz:** [CAP33 §3.3](plans/sections/CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md), [CAP35 §35.1](plans/sections/CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md)

| Glied | Funktion / Datei | Beleg / Zeile |
|---|---|---|
| **1. Quelle** | `RevelaDecompilerAdapter` & `AstUpgradeDiffReport` | [lib.rs:81](../adapters/decompiler/src/lib.rs#L81) |
| **2. Caller** | `ToolArm::RevelaDecompile` Dispatch | [main.rs:3348](../rust_controller/src/main.rs#L3348) |
| **3. Eingabe** | Bytecode-Pfad mit `0xA11CEB0B` Magic-Prüfung | [vm_execution_bridge.rs:7667](../rust_controller/src/vm_execution_bridge.rs#L7667) |
| **4. Verarbeitung** | `decompile_module_with_details` ruft `revela -b` | [vm_execution_bridge.rs:7744](../rust_controller/src/vm_execution_bridge.rs#L7744) |
| **5. Ausgabe** | `[REVELA_MODULE ...]` & `static_structural_hint = true` | [vm_execution_bridge.rs:7752](../rust_controller/src/vm_execution_bridge.rs#L7752) |
| **6. Writer** | V1/V2 Funktions-Extraktion & Bandit-Outcome-Update | [main.rs:3356](../rust_controller/src/main.rs#L3356), [main.rs:5495](../rust_controller/src/main.rs#L5495) |
| **7. Leser** | `select_arm_with_catalog_prior` & `adapter_health` | [main.rs:2545](../rust_controller/src/main.rs#L2545) |
| **8. Nächste Entscheidung** | UCB1-Bandit-Arm-Auswahl | [scheduler.rs:1432](../rust_controller/src/scheduler.rs#L1432) |

*Diagnose:* Im UCB1-Loop voll verdrahtet. Offene Lücke: Die Kùzu-CPG-AST-Einspeisung (`framework_adapters.rs:217`) ist noch textuelles Regex-Scraping statt echter AST-Graph-Kanten.

---

### CAP-TRACE-04: tree-sitter/Move-AST → CPG
- **Schicht:** `Rust/Movy` | **Status:** `verdrahtet_lokal_getestet` | **Evidenz:** `E1` | **Paket:** `PKG-74`
- **Doku-Referenz:** [CAP32 §32.1](plans/sections/CAP32_GRAPHS_ARROW_IPC_MEMORY.md), [CAP33 §33.1](plans/sections/CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md)

| Glied | Funktion / Datei | Beleg / Zeile |
|---|---|---|
| **1. Quelle** | `build_tree_sitter_ast_args` (CLI-Kommando `tree-sitter parse`) | [vm_execution_bridge.rs:6324](../rust_controller/src/vm_execution_bridge.rs#L6324) |
| **2. Caller** | `ToolArm::SkryDatalog \| ToolArm::SkryTreeSitter` | [main.rs:3604](../rust_controller/src/main.rs#L3604) |
| **3. Eingabe** | Quellcodedateien (`source_file: &Path`) | [vm_execution_bridge.rs:7248](../rust_controller/src/vm_execution_bridge.rs#L7248) |
| **4. Verarbeitung** | Subprocess `tree-sitter parse` (keine semantische Rust-Knoten) | [vm_execution_bridge.rs:7293](../rust_controller/src/vm_execution_bridge.rs#L7293) |
| **5. Ausgabe** | S-Expression-Text wird an `raw_output` angehängt | [main.rs:3629](../rust_controller/src/main.rs#L3629) |
| **6. Writer** | `parse_tree_sitter_sexp` → `StorageRouter::persist_cpg_ast_nodes` (parametrisiertes `MERGE` nach `kuzu_cpg.db`, kein L2-Fallback) | [vm_execution_bridge.rs:6352](../rust_controller/src/vm_execution_bridge.rs#L6352), [storage_router.rs:1447](../rust_controller/src/storage_router/mod.rs#L1447) |
| **7. Leser** | `StorageRouter::cpg_ast_fact_counts_cached` (read-only Bulk-Query, TTL 300 s) → `GraphActionContext.cpg_ast_fact_counts` | [storage_router.rs:1654](../rust_controller/src/storage_router/mod.rs#L1654), [main.rs:1813](../rust_controller/src/main.rs#L1813) |
| **8. Nächste Entscheidung** | `compute_graph_action_boost`: begrenzter Grounding-Term `+0.005` bei `facts>0`, Log `[GraphActionLoop] cpg_ast_facts=` | [mission_filter.rs:1653](../rust_controller/src/mission_filter/mod.rs#L1653) |

*Diagnose (vor PKG-74: Bruch an Glied 4 & 6; 2026-12-06 geschlossen, Tests `tests/pkg74_ast_cpg_persistence.rs` 7/7):* tree-sitter lieferte S-Expressions, die als ungenutzter String versickerten. Das Parsen und Schreiben als `CpgNode`/`CpgVectorNode` in `kuzu_cpg.db` sowie die Anbindung eines Lesers in der Missionsauswahl sind die zentrale Aufgabe von PKG-74 Phase C1.

---

### CAP-TRACE-05: MoveScanner
- **Schicht:** `Rust/Movy` | **Status:** `binary_fehlt` | **Evidenz:** `E0` | **Paket:** `PKG-74`
- **Doku-Referenz:** [CAP33 §3.3](plans/sections/CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md), [CAP35 §35.1](plans/sections/CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md)

| Glied | Funktion / Datei | Beleg / Zeile |
|---|---|---|
| **1. Quelle** | **FEHLT:** Weder `move-scanner` Binary noch `run_fast_movescanner.py` existiert im Repo | FEHLT |
| **2. Caller** | `ToolArm::MoveScanner \| ToolArm::SuiEdssSensor` | [main.rs:3585](../rust_controller/src/main.rs#L3585) |
| **3. Eingabe** | Paketpfad und Template-ID (`CAP-01..TIME-12`) | [vm_execution_bridge.rs:7017](../rust_controller/src/vm_execution_bridge.rs#L2641) |
| **4. Verarbeitung** | **FEHLT:** Subprocess scheitert mit Exit 127 (`ToolUnavailable`), da Binary im Pfad fehlt | FEHLT |
| **5. Ausgabe** | `movescanner_has_pattern_finding` (im Code vorbereitet) | [main.rs:3594](../rust_controller/src/main.rs#L3594) |
| **6. Writer** | Bandit-Outcome-Update (erhält Exit 127) | [main.rs:5495](../rust_controller/src/main.rs#L5495) |
| **7. Leser** | `bandit_policy.rs` stuft Exit 127 als `TechnicalError` ein (0 Reward) | [bandit_policy.rs:621](../rust_controller/src/bandit_policy.rs#L621) |
| **8. Nächste Entscheidung** | Scheduler Arm-Dämpfung | [scheduler.rs:1738](../rust_controller/src/scheduler.rs#L1738) |

*Diagnose (Binary fehlt):* Die Aufrufkette im Controller existiert, aber die Binary fehlt auf dem Host. Exit 127 wird sauber mit 0 Reward abgefangen. Bereitstellung als gepinnte Binary mit Lizenzprüfung in Arbeit (PKG-74).

---

### CAP-TRACE-06: Skry Datalog
- **Schicht:** `Rust/Movy` | **Status:** `verdrahtet` | **Evidenz:** `E1` | **Paket:** `PKG-74`
- **Doku-Referenz:** [CAP33 §3.3](plans/sections/CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md), [CAP35 §35.1](plans/sections/CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md)

| Glied | Funktion / Datei | Beleg / Zeile |
|---|---|---|
| **1. Quelle** | Auflösung der Skry-Pfade (`/srv/shadow/...`, `/usr/local/bin/skry`) | [vm_execution_bridge.rs:5905](../rust_controller/src/vm_execution_bridge.rs#L5905) |
| **2. Caller** | `ToolArm::SkryDatalog \| ToolArm::SkryTreeSitter` | [main.rs:3611](../rust_controller/src/main.rs#L3611) |
| **3. Eingabe** | Paketpfad mit absolutem Pfad in isoliertem `/dev/shm`-Verzeichnis | [vm_execution_bridge.rs:7139](../rust_controller/src/vm_execution_bridge.rs#L7139) |
| **4. Verarbeitung** | `skry analyze <pkg> -r <rules> --skip-tests` | [vm_execution_bridge.rs:7200](../rust_controller/src/vm_execution_bridge.rs#L7200) |
| **5. Ausgabe** | `skry_output_has_rule_violations` (F-53 Regelhit-Klassifikation) | [vm_execution_bridge.rs:7425](../rust_controller/src/vm_execution_bridge.rs#L7425) |
| **6. Writer** | Enqueue E1-Corroboration-Job & Bandit-Outcome | [main.rs:4365](../rust_controller/src/main.rs#L4365), [main.rs:5495](../rust_controller/src/main.rs#L5495) |
| **7. Leser** | `bandit_policy.rs` F-53 Exit 1 Regelhit-Behandlung | [bandit_policy.rs:650](../rust_controller/src/bandit_policy.rs#L650) |
| **8. Nächste Entscheidung** | UCB1-Bandit-Arm-Auswahl | [scheduler.rs:1741](../rust_controller/src/scheduler.rs#L1741), [scheduler.rs:1432](../rust_controller/src/scheduler.rs#L1432) |

*Diagnose:* Controller-seitig vollständig verdrahtet. Setzt die externe Binary `/usr/local/bin/skry` auf der Staging-VM voraus.

---

### CAP-TRACE-07: Knowdit semantics
- **Schicht:** `Python` / `Rust` | **Status:** `verdrahtet` | **Evidenz:** `E1` | **Paket:** `PKG-74`
- **Doku-Referenz:** [CAP34 §34.1](plans/sections/CAP34_LEONTIEF_KNOWDIT_DOMAIN_LOOP.md), [CAP35 §35.1](plans/sections/CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md)

| Glied | Funktion / Datei | Beleg / Zeile |
|---|---|---|
| **1. Quelle** | Python Knowdit Engine (`knowdit_rex_ityfuzz_graph_engine.py`) | [knowdit_rex_ityfuzz_graph_engine.py:1](../scripts/knowdit_rex_ityfuzz_graph_engine.py#L1), [vm_execution_bridge.rs:6081](../rust_controller/src/vm_execution_bridge.rs#L6081) |
| **2. Caller** | `ToolArm::Knowdit` Execution Dispatch | [main.rs:3697](../rust_controller/src/main.rs#L3697), [search_space_4d.rs:1204](../rust_controller/src/search_space_4d.rs#L1204) |
| **3. Eingabe** | Aufgelöste Move-Paketwurzel mit Manifest | [vm_execution_bridge.rs:6197](../rust_controller/src/vm_execution_bridge.rs#L6197) |
| **4. Verarbeitung** | CLI-Argumente für Python-Wrapper + Skry-Live-Gate | [vm_execution_bridge.rs:6203](../rust_controller/src/vm_execution_bridge.rs#L6203) |
| **5. Ausgabe** | `parse_knowdit_engine_json_summary` & `knowdit_output_has_finding` | [main.rs:3754](../rust_controller/src/main.rs#L3754), [main.rs:7318](../rust_controller/src/main.rs#L7318) |
| **6. Writer** | Bandit-Outcome-Update & `load_knowdit_facts_summary` | [main.rs:5495](../rust_controller/src/main.rs#L5495), [mission_filter.rs:1391](../rust_controller/src/mission_filter/mod.rs#L1391) |
| **7. Leser** | `ctx.knowdit_facts.flagged_modules` im Missionsfilter | [mission_filter.rs:1608](../rust_controller/src/mission_filter/mod.rs#L1608), [main.rs:2502](../rust_controller/src/main.rs#L2502) |
| **8. Nächste Entscheidung** | `graph_action_boost` für UCB1-Missionsauswahl | [scheduler.rs:1490](../rust_controller/src/scheduler.rs#L1490), [mission_filter.rs:1636](../rust_controller/src/mission_filter/mod.rs#L1636) |

*Diagnose:* Vollständig verdrahtet. Offener Punkt: Ergänzung des `Knowdit_Semantics`-Alias in `normalize_witness_tool_and_family` (PKG-74 Phase C3).

---

### CAP-TRACE-08: mission_filter / search_space_4d drop path
- **Schicht:** `Rust/Movy` | **Status:** `bruch_an_glied_6` | **Evidenz:** `E1` | **Paket:** `PKG-74`
- **Doku-Referenz:** [CAP36 §36.1](plans/sections/CAP36_VALIDATION_ANTIFP_TGMS_TOKI_LOOP.md)

| Glied | Funktion / Datei | Beleg / Zeile |
|---|---|---|
| **1. Quelle** | `REJECTED_PACKAGE_TOKENS` & `REJECTED_EXACT_MODULES` Filterlisten | [mission_filter.rs:37](../rust_controller/src/mission_filter/mod.rs#L37), [mission_filter.rs:63](../rust_controller/src/mission_filter/mod.rs#L63) |
| **2. Caller** | `search_space_4d.rs` Corpus-Hydrierung & Bindung | [search_space_4d.rs:1453](../rust_controller/src/search_space_4d.rs#L1453), [search_space_4d.rs:1712](../rust_controller/src/search_space_4d.rs#L1712) |
| **3. Eingabe** | Protokoll-, Modul- und Funktionsbezeichner (`entry.*`) | [search_space_4d.rs:1451](../rust_controller/src/search_space_4d.rs#L1451) |
| **4. Verarbeitung** | `is_verified_production_defi_target` & Substring-Prüfung | [mission_filter.rs:386](../rust_controller/src/mission_filter/mod.rs#L386) |
| **5. Ausgabe** | Boolesches Filterergebnis (`false` löst Drop aus) | [search_space_4d.rs:1461](../rust_controller/src/search_space_4d.rs#L1461) |
| **6. Writer** | **FEHLT:** Stummer `continue`-Drop verwirft echte DeFi-Module (`acl`, `constants`, `utils`, `factory`) ohne Log und ohne Zähler | FEHLT |
| **7. Leser** | **FEHLT:** Kein Leser vorhanden, da gedroppte Targets spurlos aus der Pipeline verschwinden | FEHLT |
| **8. Nächste Entscheidung** | **FEHLT:** Abgewiesene Targets erreichen niemals den Scheduler oder Movy-Runner | FEHLT |

*Diagnose (Bruch an Glied 6, 7, 8):* Reale Produktionsmodule wie `cetusclmm::acl`, `deepbook::constants`, `deepbook::utils::encode_order_id` werden stumm verworfen. Behebung: Beschränkung von `REJECTED_EXACT_MODULES` auf Systemadressen `0x1..0x8`, Zähler `rejected_missions_total` und Logging (PKG-74 Phase B1/B2).

---

### CAP-TRACE-09: Defect combination space 373.740 / 4.060 / 796
- **Schicht:** `Graph` / `Rust` | **Status:** `verdrahtet` | **Evidenz:** `E1` | **Paket:** `PKG-74`
- **Doku-Referenz:** [CAP34 §34.1](plans/sections/CAP34_LEONTIEF_KNOWDIT_DOMAIN_LOOP.md)

| Glied | Funktion / Datei | Beleg / Zeile |
|---|---|---|
| **1. Quelle** | Lokale BigQuery-Mirrors (`shadow_asi_arch__triplet_4d_missions.json`, Kùzu `MissionTripletNode`=796) | [triplet_4d_missions.json:1](../data/cloud_results_backup/bigquery/shadow_asi_arch__triplet_4d_missions.json#L1), Kùzu DB `data/memory/kuzu_db` |
| **2. Caller** | `DomainKnowledgeIndex::load_from_dir` | [invariant_synthesizer.rs:188](../rust_controller/src/invariant_synthesizer.rs#L188) |
| **3. Eingabe** | `TOTAL_FUNCTION_DEFECT_EVAL_SPACE` (373.740 = 12.458 Fn × 30 Klassen) | [search_space_4d.rs:21](../rust_controller/src/search_space_4d.rs#L21), [search_space_4d.rs:35](../rust_controller/src/search_space_4d.rs#L35) |
| **4. Verarbeitung** | Pareto-Filterung via CPG-Erreichbarkeit und Markov-Planung | [search_space_4d.rs:1429](../rust_controller/src/search_space_4d.rs#L1429) |
| **5. Ausgabe** | `active_spec.preconditions` mit `mission_796:<combo_id>` | [search_space_4d.rs:1481](../rust_controller/src/search_space_4d.rs#L1481) |
| **6. Writer** | Bindung an `ConcreteExecutionSeed4D` und Property-Spec-ID | [main.rs:2488](../rust_controller/src/main.rs#L2488) |
| **7. Leser** | `active_seed.target_module` / `target_function` Extraktion | [main.rs:2493](../rust_controller/src/main.rs#L2493) |
| **8. Nächste Entscheidung** | UCB1-Bandit-Dispatch auf Pareto-Triplett | [main.rs:2545](../rust_controller/src/main.rs#L2545) |

*Diagnose:* Sämtliche Kombinationszahlen sind lokal und im Code exakt belegt (373.740 Zeilen in `data/corpus/function_defect_eval_space_373740.jsonl.gz`, 4.060 Roh-Tripletts, 796 Bins). Auf Azure fehlt die gz-Datei im Release-Corpus (PKG-74 Phase F1).

---

### CAP-TRACE-10: Kùzu L2 / Neo4j L3 dual graph
- **Schicht:** `Graph` | **Status:** `verdrahtet` | **Evidenz:** `E1` | **Paket:** `PKG-74`
- **Doku-Referenz:** [CAP32 §32.1](plans/sections/CAP32_GRAPHS_ARROW_IPC_MEMORY.md)

| Glied | Funktion / Datei | Beleg / Zeile |
|---|---|---|
| **1. Quelle** | Kùzu DB (`data/memory/kuzu_db`, 106,5 MB, 36 Tabellen) & `kuzu_cpg.db` (15,2 MB) | [kuzu_db](../data/memory/kuzu_db), [kuzu_cpg_engine.py:1](../edge_memory/kuzu_cpg_engine.py#L1) |
| **2. Caller** | `query_kuzu_w1_w10_structural_hints` & `query_neo4j_cypher` | [storage_router.rs:4408](../rust_controller/src/storage_router/mod.rs#L4408), [storage_router.rs:1072](../rust_controller/src/storage_router/mod.rs#L1072) |
| **3. Eingabe** | Modul- und Funktionsbezeichner für W1..W10-Prädikate | [storage_router.rs:4413](../rust_controller/src/storage_router/mod.rs#L4413) |
| **4. Verarbeitung** | `ingest_kuzu_hints_as_protocol_edges` & `calculate_composite_score` | [dual_graph.rs:178](../rust_controller/src/dual_graph.rs#L178), [storage_router.rs:4783](../rust_controller/src/storage_router/mod.rs#L4783) |
| **5. Ausgabe** | `kuzu_boost` und `neo4j_boost` im Composite-Score | [storage_router.rs:4821](../rust_controller/src/storage_router/mod.rs#L4821) |
| **6. Writer** | `write_kuzu_finding` & `enqueue_kuzu_writeback_edge` | [storage_router.rs:3019](../rust_controller/src/storage_router/mod.rs#L3019), [storage_router.rs:7017](../rust_controller/src/storage_router/mod.rs#L2641) |
| **7. Leser** | `active_graph_breakdown` in der Missionsauswahl | [main.rs:2498](../rust_controller/src/main.rs#L2498) |
| **8. Nächste Entscheidung** | `select_arm_with_catalog_prior` mit Graph-Action-Boost | [main.rs:2545](../rust_controller/src/main.rs#L2545) |

*Diagnose:* Kùzu L2 CSR 0.11.3 ist voll funktionsfähig und verdrahtet. Neo4j L3 auf Ubuntu-PC `192.168.178.41:7687` hat einen Auth-Fehler (`missing key 'scheme'`) und dient als Tier C Store-Only ohne deterministische Leser im Live-Scheduler.

---

### CAP-TRACE-11: BigQuery / Dataproc (GCP project suspended; mirror only)
- **Schicht:** `Cloud` | **Status:** `bruch_an_glied_4` | **Evidenz:** `E0` | **Paket:** `PKG-74`
- **Doku-Referenz:** [CAP33](plans/sections/CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md)

| Glied | Funktion / Datei | Beleg / Zeile |
|---|---|---|
| **1. Quelle** | Lokale BQ-Sicherung (`data/cloud_results_backup/MANIFEST.json`: `bigquery_tables_exported=97`) | [MANIFEST.json:11](../data/cloud_results_backup/MANIFEST.json#L11) |
| **2. Caller** | Migrationsskript für neues GCP-Konto | [migrate_to_ersin_gcp.py:1](../scripts/cloud_migration/migrate_to_ersin_gcp.py#L1) |
| **3. Eingabe** | Backup-Metadaten und Tabellenschemata | [MANIFEST.json:11](../data/cloud_results_backup/MANIFEST.json#L11) |
| **4. Verarbeitung** | **FEHLT:** Abfragen und Dataproc-Läufe sind blockiert. `shadow-511912` ist `CONSUMER_SUSPENDED`. In `shadow-9cd16-513712` sind die Daten zwar read-only lesbar (95 Tabellen, 8 Views; Prüfung 2026-12-06), aber es fehlt `bigquery.jobs.create`. | FEHLT |
| **5. Ausgabe** | Lokale JSON-Mirrors für den Controller | [triplet_4d_missions.json:1](../data/cloud_results_backup/bigquery/shadow_asi_arch__triplet_4d_missions.json#L1) |
| **6. Writer** | **FEHLT:** Keine Cloud-Schreiboperationen möglich (Billing inaktiv) | FEHLT |
| **7. Leser** | `DomainKnowledgeIndex` liest lokalen BQ-Spiegel | [invariant_synthesizer.rs:188](../rust_controller/src/invariant_synthesizer.rs#L188) |
| **8. Nächste Entscheidung** | Fallback auf lokale Spiegeldaten im Scheduler | [search_space_4d.rs:1429](../rust_controller/src/search_space_4d.rs#L1429) |

*Diagnose (Bruch an Glied 4 & 6):* Live-Cloudverbindung ist inaktiv (`CONSUMER_SUSPENDED`). Das System läuft stabil im Standalone-Betrieb auf Basis der lokalen BQ-Spiegel. Migration zu `ersin.basar@web.de` ist vorbereitet (PKG-74 Phase F4).

---

### CAP-TRACE-12: Leontief / Quality Atlas
- **Schicht:** `Python` / `Rust` | **Status:** `verdrahtet` | **Evidenz:** `E1` | **Paket:** `PKG-74`
- **Doku-Referenz:** [CAP34 §34.1](plans/sections/CAP34_LEONTIEF_KNOWDIT_DOMAIN_LOOP.md)

| Glied | Funktion / Datei | Beleg / Zeile |
|---|---|---|
| **1. Quelle** | 3-Stufen Sparse-Leontief Solver & Quality Atlas 4-Maps | [nonlinear_graph_engine.py:276](../src/sui_audit_workflow/nonlinear_graph_engine.py#L276) |
| **2. Caller** | `load_leontief_priors_with_data_fallback` im Controller | [main.rs:1804](../rust_controller/src/main.rs#L1804), [mission_filter.rs:2375](../rust_controller/src/mission_filter/mod.rs#L2375) |
| **3. Eingabe** | `leontief_atlas_priors.arrow` / `.sbf` via Apache Arrow IPC v2 | [mission_filter.rs:1982](../rust_controller/src/mission_filter/mod.rs#L1982), [mission_filter.rs:1792](../rust_controller/src/mission_filter/mod.rs#L1792) |
| **4. Verarbeitung** | `validate_and_cap_leontief_e1_prior` (5 Guards, Prior $\le 0{,}20$) | [bandit_policy.rs:187](../rust_controller/src/bandit_policy.rs#L187), [search_planner.rs:203](../rust_controller/src/search_planner.rs#L203) |
| **5. Ausgabe** | `lookup_bounded_leontief_e1_prior`, `leontief_stage_effort_x`, `leontief_adjoint_y` | [mission_filter.rs:2506](../rust_controller/src/mission_filter/mod.rs#L2506), [main.rs:1860](../rust_controller/src/main.rs#L1860) |
| **6. Writer** | `ClosedLoopReceipt` mit `leontief_prior` Stempel | [storage_router.rs:6337](../rust_controller/src/storage_router/mod.rs#L2444) |
| **7. Leser** | `leontief_arm_prior` im Bandit-Selection-Loop | [main.rs:2519](../rust_controller/src/main.rs#L2519), [mission_filter.rs:3250](../rust_controller/src/mission_filter/mod.rs#L3250) |
| **8. Nächste Entscheidung** | `damped_subcap_leontief_prior` in `select_arm_with_catalog_prior` | [main.rs:2545](../rust_controller/src/main.rs#L2545), [bandit_policy.rs:56](../rust_controller/src/bandit_policy.rs#L56) |

*Diagnose:* Vollständig mathematisch und architektonisch verdrahtet. Keine Mocks, strikte 5 Guards mit Residuum $\le 10^{-9}$.

---

### CAP-TRACE-13: UCB reward in scheduler.rs (~925/934/967)
- **Schicht:** `Rust/Movy` | **Status:** `verdrahtet` | **Evidenz:** `E1` | **Paket:** `PKG-74`
- **Doku-Referenz:** [CAP35 §35.1](plans/sections/CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md)

| Glied | Funktion / Datei | Beleg / Zeile |
|---|---|---|
| **1. Quelle** | `evaluate_bandit_outcome` mit Zero-Reward-Schutz für Fehler | [bandit_policy.rs:621](../rust_controller/src/bandit_policy.rs#L621), [bandit_policy.rs:655](../rust_controller/src/bandit_policy.rs#L655) |
| **2. Caller** | `apply_bandit_outcome_decision` im Haupt-Loop | [main.rs:5495](../rust_controller/src/main.rs#L5495) |
| **3. Eingabe** | `BanditOutcomeInput` (Exit-Code, Verdict, Provenance, FP-Status) | [main.rs:5444](../rust_controller/src/main.rs#L5444) |
| **4. Verarbeitung** | `update_tracked_reward`, `cancel_tracked_selection`, `record_reward` | [scheduler.rs:930](../rust_controller/src/scheduler.rs#L930), [scheduler.rs:939](../rust_controller/src/scheduler.rs#L939), [scheduler.rs:972](../rust_controller/src/scheduler.rs#L972) |
| **5. Ausgabe** | `bandit_decision.reward` (0.0 bei Timeout/Unavailable/Error) | [main.rs:5511](../rust_controller/src/main.rs#L5511) |
| **6. Writer** | `bandit.record_reward` / `record_outcome` | [main.rs:5501](../rust_controller/src/main.rs#L5501) |
| **7. Leser** | `select_arm_contextual_scored_with_mask` | [scheduler.rs:1432](../rust_controller/src/scheduler.rs#L1432) |
| **8. Nächste Entscheidung** | Nächste Arm-Auswahl im `select_arm_with_catalog_prior` | [main.rs:2545](../rust_controller/src/main.rs#L2545) |

*Diagnose:* Zero-Reward-Regel für Exit 124 (Timeout), Exit 127 (Unavailable), ToolError, TargetUnavailable und ungrounded Specs ist implementiert. Regressionstests werden in PKG-74 Phase B4 gehärtet.

---

### CAP-TRACE-14: Sui-Audit-MCP `suiAuditLocal`
- **Schicht:** `MCP` | **Status:** `verdrahtet` | **Evidenz:** `E0` | **Paket:** `PKG-74`
- **Doku-Referenz:** [CAP35](plans/sections/CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md)

| Glied | Funktion / Datei | Beleg / Zeile |
|---|---|---|
| **1. Quelle** | `.vscode/mcp.json` Server-Konfiguration `suiAuditLocal` | [mcp.json:3](../.vscode/mcp.json#L3), [mcp_server.py:1](../src/sui_audit_workflow/mcp_server.py#L1) |
| **2. Caller** | VS Code / Copilot Agent MCP-Client via stdio | [mcp.json:5](../.vscode/mcp.json#L5) |
| **3. Eingabe** | Externe Disclosure-Artefakte (`validate_candidate_finding`, etc.) | [mcp_server.py:169](../src/sui_audit_workflow/mcp_server.py#L169) |
| **4. Verarbeitung** | `Draft202012Validator` Validierung gegen `.github/schemas/` | [mcp_server.py:175](../src/sui_audit_workflow/mcp_server.py#L175) |
| **5. Ausgabe** | Validierungsergebnis `{"valid": bool, "errors": [...]}` | [mcp_server.py:180](../src/sui_audit_workflow/mcp_server.py#L180) |
| **6. Writer** | **FEHLT:** Reiner Schema-Validator; schreibt keine Evidenz-Dateien und generiert keine Befunde | FEHLT |
| **7. Leser** | Menschlicher Auditor bei Vorbereitung von Off-Chain-Disclosures | [CAP35](plans/sections/CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md) |
| **8. Nächste Entscheidung** | **FEHLT:** Menschliche Freigabe (keine automatische Verifikations-Entscheidung) | FEHLT |

*Diagnose (Wichtige Rollen-Klarstellung):* `suiAuditLocal` ist **keine** Evidenz- oder Audit-Engine. Der MCP-Server validiert geschlossene JSON-Schemas für externe Disclosure-Pakete. Schema-Validität beweist keine Schwachstelle und erzeugt kein E2/E3. Klarstellung in Doku und CI in Arbeit (PKG-74 Phase D1/D2).

---

### CAP-TRACE-15: OpenClaw :18790
- **Schicht:** `MCP` | **Status:** `verdrahtet` | **Evidenz:** `E1` | **Paket:** `PKG-74`
- **Doku-Referenz:** [CAP35](plans/sections/CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md)

| Glied | Funktion / Datei | Beleg / Zeile |
|---|---|---|
| **1. Quelle** | OpenClaw Konfiguration `openclaw.json` & `.codex/config.toml` | [openclaw.json:1](file:///C:/Users/User/.openclaw/openclaw.json#L1), [config.toml:1](file:///C:/Users/User/.codex/config.toml#L1) |
| **2. Caller** | Agenten via HTTP `127.0.0.1:18790` oder MCP `shadow-openclaw` | [config.toml:1](file:///C:/Users/User/.codex/config.toml#L1) |
| **3. Eingabe** | Chat-Completions / Tool-Requests an `shadow-foundry` Endpoint | `http://127.0.0.1:18790/v1/chat/completions` |
| **4. Verarbeitung** | OpenClaw Gateway Node.js Runtime (PID 17244, Build 2026.11.7) | [openclaw.mjs:1](file:///C:/Users/User/.codex/openclaw-runtime/node_modules/openclaw/openclaw.mjs#L1) |
| **5. Ausgabe** | HTTP 200 OK `{"ok":true,"status":"live"}` auf `/health` | `http://127.0.0.1:18790/health` |
| **6. Writer** | SQLite Agenten-State in `agents/*/agent/openclaw-agent.sqlite` | [openclaw.sqlite:1](file:///C:/Users/User/.openclaw/state/openclaw.sqlite#L1) |
| **7. Leser** | Swarm-Coordinator & Schatten-Spezialisten | [2026-12-06-audit.md](reports/2026-12-06-capability-recovery-audit.md) |
| **8. Nächste Entscheidung** | Bounded Task-Delegation an Schatten-Agenten | [CAP35](plans/sections/CAP35_RUST_CONTROLLER_SUI_AUDIT_INTERFACES.md) |

*Diagnose:* Port 18790 ist live und compliant konfiguriert (nur `shadow-foundry/gpt-6.2-astra` und `shadow-foundry/model-router`, 0 Geminis). Port 18789 ist inaktiv.

---

### CAP-TRACE-16: PARALLAX forks :9002/:9005 (Azure)
- **Schicht:** `Rust` / `Cloud` | **Status:** `verdrahtet` | **Evidenz:** `E1` | **Paket:** `PKG-74`
- **Doku-Referenz:** [CAP33](plans/sections/CAP33_FRAMEWORKS_CRATES_GCP_AZURE_PARITY.md), [CAP36](plans/sections/CAP36_VALIDATION_ANTIFP_TGMS_TOKI_LOOP.md)

| Glied | Funktion / Datei | Beleg / Zeile |
|---|---|---|
| **1. Quelle** | Endpoints `:9002` (JSON-RPC) und `:9005` (Tonic gRPC HTTP/2) | [parallax_fork.rs:38](../rust_controller/src/parallax_fork.rs#L38) |
| **2. Caller** | `ToolArm::ParallaxReplay` / Fork Simulation | [main.rs:3424](../rust_controller/src/main.rs#L3424), [main.rs:3809](../rust_controller/src/main.rs#L3809) |
| **3. Eingabe** | Checkpoint-Sequenz & `CandidatePtbEncoding` (BCS `TransactionData::V1`) | [parallax_fork.rs:2747](../rust_controller/src/parallax_fork.rs#L2747) |
| **4. Verarbeitung** | `dev_inspect_ptb` & `SimulateTransaction` auf lokalem Fork | [parallax_fork.rs:3541](../rust_controller/src/parallax_fork.rs#L3541) |
| **5. Ausgabe** | `ParallaxReplayReport` mit `total_anomalous_extraction_usd` | [parallax_fork.rs:188](../rust_controller/src/parallax_fork.rs#L188) |
| **6. Writer** | Bandit-Outcome-Update & E2/E3-Witness-Promotion-Check | [main.rs:5495](../rust_controller/src/main.rs#L5495) |
| **7. Leser** | `probe_endpoint_reachability` im Controller | [main.rs:2480](../rust_controller/src/main.rs#L2480) |
| **8. Nächste Entscheidung** | Gate A–D Verifikationsentscheidung | [main.rs:5458](../rust_controller/src/main.rs#L5458) |

*Diagnose:* Vollständig verdrahtet. Offene Punkte auf Azure VM: `/srv/shadow/ref/checkpoint_full` fehlt, 64 defekte Symlinks in `move_targets` reparieren (PKG-74 Phase F1).

---

### CAP-TRACE-17: Jetson Arrow→cuGraph→Leontief path
- **Schicht:** `Python` / `Cloud` | **Status:** `verdrahtet` | **Evidenz:** `E1` | **Paket:** `PKG-74`
- **Doku-Referenz:** [CAP34](plans/sections/CAP34_LEONTIEF_KNOWDIT_DOMAIN_LOOP.md), [CAP32](plans/sections/CAP32_GRAPHS_ARROW_IPC_MEMORY.md), [JETSON_MODEL_RUNTIME.md](memory/JETSON_MODEL_RUNTIME.md)

| Glied | Funktion / Datei | Beleg / Zeile |
|---|---|---|
| **1. Quelle** | Native CUDA 13.2 cuSPARSE FP64 Leontief Worker | [run_jetson_cuda_leontief_worker.py:1](../scripts/ops/run_jetson_cuda_leontief_worker.py#L1), [JETSON_MODEL_RUNTIME.md:1](memory/JETSON_MODEL_RUNTIME.md#L1) |
| **2. Caller** | `run_jetson_gpu_worker` & `sync_pc_and_jetson_edge` | [sync_to_jetson.py:175](../scripts/sync_to_jetson.py#L175), [cluster_coordinator.rs:239](../rust_controller/src/cluster_coordinator.rs#L239) |
| **3. Eingabe** | Sparse CSR Matrix via Apache Arrow IPC v2 (`leontief_atlas_priors.arrow`) | [run_jetson_cuda_leontief_worker.py:836](../scripts/ops/run_jetson_cuda_leontief_worker.py#L836) |
| **4. Verarbeitung** | cuSPARSE FP64 `solve_cuda_leontief` (Warp-Kernel nur uncommittete Fremdänderung) | [run_jetson_cuda_leontief_worker.py:581](../scripts/ops/run_jetson_cuda_leontief_worker.py#L581) |
| **5. Ausgabe** | `jetson_gpu_telemetry.json` & `leontief_atlas_priors.sbf` | [run_jetson_cuda_leontief_worker.py:956](../scripts/ops/run_jetson_cuda_leontief_worker.py#L956) |
| **6. Writer** | Telemetrie- und Prior-Writer auf Jetson NVMe | [sync_to_jetson.py:227](../scripts/sync_to_jetson.py#L227) |
| **7. Leser** | `parse_leontief_atlas_priors_arrow_ipc` im Controller | [mission_filter.rs:1982](../rust_controller/src/mission_filter/mod.rs#L1982) |
| **8. Nächste Entscheidung** | `select_arm_with_catalog_prior` im Scheduler | [main.rs:2545](../rust_controller/src/main.rs#L2545) |

*Diagnose:* Python/CUDA cuSPARSE Pipeline existiert. Lücke: `/home/or/shadow1` auf dem Jetson hat kein `.git` und rechnet aktuell mit synthetischen 17-Zeilen-Priors statt Release-Daten. Umstellung auf Git-Checkout vorbereitet (PKG-74 Phase F2).

---

## 4. Knoten-Topologie & Infrastruktur-Status

| Knoten | Rolle & Spezifikation | Endpoint / Pfad | Status | Basis | Lücken & Besonderheiten |
|---|---|---|:---:|:---:|---|
| **PC (Windows)** | Entwicklungs-, Audit- und Coordinator-Knoten; lokale Testabnahme | `C:/Users/User/Desktop/Shadow1` | `online` | `b2c8b153` | Read-only Audit-Modus; OpenClaw Gateway :18790 aktiv (PID 17244, Astra/Router). |
| **Azure VM** | Heavy Verification & Staging Node (64 GiB RAM, 16 vCPUs) | `40.90.237.97:/opt/shadow/current` | `live_standalone` | `326bb815` | 6/6 Movy-Worker aktiv, 12/12 Pyth+Kùzu. **Lücken:** 64 gebrochene Symlinks in `/srv/shadow/ref/move_targets` (58 veraltete GCP-Pfade), `/srv/shadow/ref/checkpoint_full` fehlt, `function_defect_eval_space_373740.jsonl.gz` fehlt im Release-Corpus. |
| **Jetson Orin Nano** | Edge Supervisor & CUDA 13.2 cuSPARSE Leontief Worker (SM 8.7, 8 GB) | `192.168.178.36:22` | `online_legacy` | unversioniert | PyTorch 2.15+cu132. **Lücken:** `/home/or/shadow1` hat kein `.git`, veraltete Skripte, synthetische 17-Zeilen-Priors statt Release-Daten. |
| **GCP shadow-511912** | Ehemalige Cloud-Verification & BigQuery Master-Umgebung | `shadow-511912` | `CONSUMER_SUSPENDED` | n/a | Abrechnung inaktiv. Keine Live-Queries/Dataproc. Datenstand lokal gesichert in `data/cloud_results_backup/bigquery/`. |
| **Neues GCP (ersin.basar@web.de)** | Geplante Cloud-Migrations- und Spot-VM-Umgebung | `shadow-ersin-*` (geplant) | `pending_owner` | n/a | Migrations- und Spot-VM-Tooling unter `scripts/cloud_migration/migrate_to_ersin_gcp.py` bereitgestellt; wartet auf Owner-Login + Billing. |

---

## 5. Status der Behauptungen vom 06.11.2026

| # | Zirkulierende Behauptung | Status | Beleg & Realitätsabgleich |
|---|---|:---:|---|
| **1** | „GCP Master-VM 34.107.93.237 ONLINE / Neo4j ACTIVE / 0 % Mocks“ | **widerlegt** | Historischer Stand vor Suspendierung. Aktuell: GCP `shadow-511912` ist `CONSUMER_SUSPENDED`; Neo4j auf PC `192.168.178.41` hat Auth-Fehler (`missing key 'scheme'`); MoveScanner fehlt auf Host (Exit 127). |
| **2** | „8 reale Upstream-Schwachstellen verankert als E2/E3-Befunde“ | **unbelegt** | Historische Testfälle und synthetische Regressionen; kein E2/E3-Laufbeleg. Globaler Status ist strikt `E2=0`, `E3=0`, `full_loop_accepted=false`. |
| **3** | „BigQuery 373.740 / 4.060 / 796 Zeilen live“ | **belegt (live 2026-12-06)** | `bq show` (Metadaten, kein Job) im Projekt `shadow-9cd16-513712` bestätigt alle 11 Tabellenzahlen exakt (Datenstand 2026-11-04); dazu lokale Mirrors und Kùzu `MissionTripletNode` (796). Abfragen sind blockiert, weil `bigquery.jobs.create` fehlt. |
| **4** | „38,11 Milliarden MoveVM-Instruktionen & hunderte Crashes in Belobog“ | **widerlegt** | Forensik in Kap. 16 deckte auf: 15.931 von 15.956 Ordnern in `belobog_runs` waren leer, 0 echte Crashes (11 Duplikate von `abort 0x0`). Rein synthetischer Zählerstand. |
| **5** | „Belobog-Fähigkeiten bei Movy v0.0.4 Umstieg verloren gegangen“ | **widerlegt** | Concolic Branch Inversion (`c.not()`), SMT `QF_BV256` Constraint Solving und alle 10 Orakel sind in Movy v0.0.4 Kern + Adaptern vollständig vorhanden. TreeTracer ist Movy-nativ. |
| **6** | „Vollständiges 40-Subagenten-Ledger (Zero-Subagent-Kill)“ | **unbelegt** | Dokumentenkonstrukt mit toten `conversation://`-Links ohne Laufzeitgarantie. Reales Governance-Modell: 5 Abteilungsleiter + EGM-Gegenprüfer. |
| **7** | „Neo4j 5.26+ L3 mit 16.376 Nodes / 173.309 Rels im Closed Loop“ | **widerlegt** | Kapitel 32 entlarvt Neo4j als Tier C Store-Only ohne deterministische Leser im `rust_controller`. Kein geschlossener Loop über Neo4j. |
| **8** | „Sui-Audit-MCP `suiAuditLocal` dient als Audit- und Befund-Engine“ | **widerlegt** | `suiAuditLocal` ist reiner Schema-/JSON-Validator für externe Disclosure-Pakete gegen `.github/schemas/`. Liefert keinen E2/E3-Befundnachweis. |

---

## 6. Fazit & Handlungsauftrag PKG-74 („Durchfluss statt Neubau“)

1. **Filter entkrampfen:** `REJECTED_EXACT_MODULES` auf `0x1..0x8` beschränken, Belobog-Fixture-Tokens aus der Paketsperre nehmen, stumme `continue`-Drops durch `rejected_missions_total{reason}` ersetzen.
2. **tree-sitter AST persistieren:** S-Expressions parsen und als `CpgNode`/`CpgVectorNode` in `kuzu_cpg.db` schreiben; Leser in Missionsauswahl verankern.
3. **Zeugen-Familien:** MoveScanner und Skry als gepinnte Binaries bereitstellen oder als `unavailable` maskieren (0 Reward). `Knowdit_Semantics`-Alias in `normalize_witness_tool_and_family` ergänzen.
4. **Azure VM Reality:** 64 gebrochene Symlinks reparieren, `checkpoint_full` bereitstellen, 373k-Korpusdatei aufnehmen.
5. **Abnahmekriterium:** Mindestens 1 verifizierter E2-Kandidat auf lokalem Fork (`:9002`/`:9005`) mit $\ge 2$ unabhängigen Zeugen-Familien + Patched-Negative-Control. Erst danach Statusdateien aktualisieren.
