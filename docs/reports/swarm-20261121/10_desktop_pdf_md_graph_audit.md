# Desktop PDF-, Markdown-, SVG/Graph- & Architektur-Audit (`desk-pdf-md`)

**Datum:** 2026-11-22  
**Rolle:** `desk-pdf-md` (STRIKT READ-ONLY gegenüber Repo, Graph-DBs & Statusdateien; 0 Credential-Dateien gelesen)  
**Auftrags-Referenz:** Board `#70` & `#111` (`@coordinator`)  
**Baseline-Vergleich:** [Master §49 (`#master-synthesis-20261121`)](file:///c:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md#L3660-L4294) sowie aktueller Code-Stand in `C:/Users/User/Desktop/Shadow1` (inkl. verifiziertem `PKG-13` & `PKG-14`, Board `#112`).

---

## 1. Executive Summary & Inventar aller ausgewerteten Desktop-Quellen

Auf `C:/Users/User/Desktop` und den vier geprüften Unterordnern (`early_findings_extract_20261114/`, `FATMA_BACKUP_20261114/`, `haki-sui-shadow/`, `shadowworktree/`) liegen zentrale Primärspezifikationen des Denksystems, der Graph-Architektur, der Mathematikmodelle und der Framework-Verdrahtung, die in der aktuellen Master-Synthese **§49** nur verkürzt oder gar nicht abgebildet sind. Gleichzeitig zeigen gezielte Code-Checks in `Shadow1`, dass mehrere in älteren Desktop-Berichten (06.–15.11.) als „offen/kaputt“ markierte Bugs **bereits im Repo behoben wurden**, während andere **weiterhin offen** sind.

### 1.1 Vollständige Bestandsliste (ohne Credential-Dateien)

| # | Quelle (Pfad) | Typ / Größe | Zeitraum / Rolle | Kerninhalt |
| :-: | :--- | :--- | :--- | :--- |
| **1** | [audit bericht frameowrk funtkone.pdf](file:///C:/Users/User/Desktop/audit%20bericht%20frameowrk%20funtkone.pdf) | PDF, `7.496.026 B`, 31 Seiten | `2026-11-08` (Vector-Print von `70_VM_...md` §0–§7.4) | 10 Frameworks + Custom `git diff`s, L0–L9 Datenfluss, Bayes `93,46%`, 8-Regel Anti-FP Gate, 140 Scallop Live-Crashes (`wit_table::new pc:1` FP), `InfiniteLoopOracle`-Diagnose, 20 Movy-Crates + 7 Adapter + 6 Exec-Modi. |
| **2** | [DISSERTATION_MATH_MODELS_AND_SMT_RACING_BIBLE.md](file:///C:/Users/User/Desktop/DISSERTATION_MATH_MODELS_AND_SMT_RACING_BIBLE.md) *(byte-identisch mit `- Kopie.md`, SHA-256 `8adab8f0f3b3`)* | MD, `27.229 B`, 341 Z. | Math-Bibel | 9×9 Markov ($N$, $\mathbb{E}[T]=3{,}5289924$, $P(S_8|S_0)=7{,}43\%$, $P(\text{Bounty}|E_1)=41{,}20\%$), 4D Causal Space $\Omega_{4\text{D}}=16^3=4.096 \to 373.740 \to 796$ (`80,39%`), **10 Temporal Micro-Drain Metrics ($M_1..M_{10}$)** über $W_1..W_5$, **8 Move Arithmetic Models ($P_1..P_8$)**, Dual-Solver Racing `cvc5 1.4.2` vs `Z3` (`50k+` Races, `37.557` SAT, `0%` Timeout), Bayes Gate B `93,46%`. |
| **3** | [REALE ARCHITEKTUR.md](file:///C:/Users/User/Desktop/REALE%20ARCHITEKTUR.md) | MD, `39.286 B`, 479 Z. | `2026-11-16` Chat-/Forensik-Log | Hydrogen-1/2/3 Phasen, `shadow_unified_graph.sqlite3` (`179` Contracts / `1.824` Fns / `3.253` Calls / `308` Structs), `12.436` `MoveFunctionNode`, Flash-Diagnose „4-Welten-Problem“ (`crates_movy_adapted` nur `serde`), **3 In-Memory-Movy-Mechanismen** (`TreeTracer` Novelty-Hook in `executor.rs:173-208`, SHM Live-Reload `movy_control_<target>.json`, `MoveTypeGraph` PTB-Synthese). |
| **4a** | [00-MASTER-ARCHITECTURE-PLAN.md](file:///C:/Users/User/Desktop/00-MASTER-ARCHITECTURE-PLAN.md) | MD, `70.007 B` | Früher Master (Okt 2026) | Zwei Welten, 3-Node-Hardware, `doc_01`–`doc_10` (ReX 4-Stage Loop, Sophia III/PUMA/Graphnosis/Cognee, 4 synchronisierte Maps, MMODE 7-Solver-Stack, Multi-Objective $\Phi$, NAVI 8 Kopplungen, 6 subtile Akkumulationsmuster + Argon 15-Zeilen-JSON, **7-Faktor Bounty-Gate $\ge 0{,}85$**), **BigQuery 4-Map GQL** (`5` Node- + `6` Edge-Tabellen), **Dataproc PySpark Causal Loop Centrality**, Tri-Engine SQL, AlphaEvolve/ASI-Arch Pareto-Akzeptanz, `DOM-001..026`. |
| **4b** | [00_HAUPTVERZEICHNIS_UND_AKTIVITAETSLOG.md](file:///C:/Users/User/Desktop/00_HAUPTVERZEICHNIS_UND_AKTIVITAETSLOG.md) | MD, `89.417 B`, 742 Z. | `2026-11-07` Phasen 1–15 Log | Referenz auf 4 historische PDFs (`07graphaufbau.pdf`, `08graphstrukturen funktioenn.pdf`, `09 dom#nenwissen alle quellen.pdf`, `10 rust crates und fehlende struktur agenten.pdf`), `ai_knowledge_graph/`, Phase 13–14 Fixes. |
| **5** | [ANLEITUNG_UND_MASTER_ROADMAP.md](file:///C:/Users/User/Desktop/ANLEITUNG_UND_MASTER_ROADMAP.md) | MD, `5.483 B`, 55 Z. | Kurz-Roadmap | Einstiegsleitfaden & Master-Roadmap-Übersicht. |
| **6a** | [SHADOW_SYSTEM_RESTORATION_AND_FULL_DIAGNOSIS_REPORT.md](file:///C:/Users/User/Desktop/SHADOW_SYSTEM_RESTORATION_AND_FULL_DIAGNOSIS_REPORT.md) | MD, `24.177 B`, 257 Z. | System-Restauration | Vollständige Störungsdiagnose & Wiederherstellungs-Checkliste (Zero-Belobog-Übergang, 5-Knoten-Abgleich). |
| **6b** | [SHADOW_STATUS_AND_EXECUTION_PLAN.md](file:///C:/Users/User/Desktop/SHADOW_STATUS_AND_EXECUTION_PLAN.md) | MD, `18.458 B`, 222 Z. | Status & Ausführungsplan | Operativer Status & Ausführungsphasen vor §49. |
| **7a** | [implementation_plan33.md](file:///C:/Users/User/Desktop/implementation_plan33.md) *(Superset von [implementation_plan alt.md](file:///C:/Users/User/Desktop/implementation_plan%20alt.md), `263.497 B`, `0` exklusive Überschriften in `alt`)* | MD, `383.060 B`, 2.107 Z. | Plan v10.0–v13.0 (Kap. 1–31, `2026-11-15/16`) | **Reichhaltigstes Architektur-/Forschungsdokument auf dem Desktop:** Mathe-Fehleraudits, `checked_shlw` Doppel-Defekt, Leontief $(I-A)^{-1}$, 4 Guard-Inversions-Gesetze, SHADOW-MAD Repair Loop (`arXiv:2410.15275`), 10-Felder `DomainExampleRecord`, Causal Search Grammar, 7-Stufen Invarianten-Lifecycle, 5 aktive Solver-Planungsfragen, **ASI-Arch Dual-Circle + 5 Eiserne Verbote**, **9 Semantische Graph-Kanten**, **TargetStateManifest**, **8-Stufen Seed Admission Pipeline**, 6-Zustands-Wahrheitstabelle, 4 Kùzu API-Formate, 8-stufige Wahrheitshierarchie + Regel 9, `GAP-OBS-01..06`, `DOM-076..082` + `COMBO-JOB-TRUE-041..044`, 601 Movy-Symbole, 2-Brücken-Lösung für das 4-Welten-Problem. |
| **7b** | [implemntaion plan neu.md](file:///C:/Users/User/Desktop/implemntaion%20plan%20neu.md) & [implementation_plan1.md](file:///C:/Users/User/Desktop/implementation_plan1.md) | MD, `23.068 B` (148 Z.) & `23.581 B` (138 Z.) | Frühere/kompakte Plan-Varianten | Verdichtete Ausführungspläne (inhaltlich in `implementation_plan33.md` aufgegangen). |
| **7c** | [mermaid-diagram.svg](file:///C:/Users/User/Desktop/mermaid-diagram.svg) | SVG, `10.678 B`, 96 Z. | BigQuery GQL Pipeline-Grafik | 5-stufige BigQuery GQL Pipeline: `ACQUIRE -> NORMALIZE -> INDEX -> GRAPH -> REASON`. |
| **8a** | `early_findings_extract_20261114/` (`16` Dateien) | MD/JSON/PY/RS/SQLite (`~348 KB`) | Extrakt `2026-10-30` bis `2026-11-14` | `6bc8853__docs__17_MASTER_CLUSTER_VERIFICATION_AND_ZERO_DAY_DISCOVERY_REPORT.md` (`16.489 B`), `brain_e102d404__ALL_16_20261030_2012.md` (`38.687 B`, 32 Befunde `JOB-TRUE-001..024` & `JOB-CASCADE-001..007`), `d1e2efa__docs__20_ALL_16_VERIFIED_FINDINGS_AND_ZERO_DAYS_CATALOG.md` (`26.118 B`), `brain_1f54cccf__FORMAL_VERIF_20261030_1837.md` (`25.907 B`), `d1f38ae__docs09.md` (`14.382 B`), `9f1d692__sync_all_68_patterns_to_bq.py` (`96.069 B`), `d1f38ae__asi_arch_memory.db` (`69.632 B`). |
| **8b** | `FATMA_BACKUP_20261114/` | `MANIFEST.md` (`3.904 B`), `manifest.json` (`1,13 MB`), 5 GCP-Projekt-Ordner | Cloud-Backup `2026-11-14` (`4,42 GB`) | Backup aus Altprojekt `shadow-9cd16-513712` u.a.: 3 `.tar.zst` VM-Archive + `spanner/shadow1` DDLs (`ShadowUnifiedGraph`) + BQ-/GCS-Bestände. |
| **8c** | `haki-sui-shadow/` (`90+` `.md` + `5` `.svg`) | Vorläufer-/Geschwister-Repo | Aug–Sep 2026 (MEV/Shadow Research) | `00-CURRENT-RESEARCH-STATE.md` (`31.485 B`), `Kernprinzip - Hybrid Tensor-Cascade Engin.md` (`52.140 B`), `UNIFIED_PROTOCOL_GRAPH_PLAN.md` (`5.071 B`), `PC_JETSON_SHADOW_SPLIT.md` (`4.116 B`), `ALL_PROTOCOL_ASSET_GRAPH_AND_REAL_PROFIT_PLAN_2026-09-05.md` (`67.632 B`), `MULTI_STRATEGY_SHADOW_IMPLEMENTATION_PLAN_2026-09-05.md` (`59.384 B`). **Wichtig:** Anderer Aufgabenkontext (On-Chain MEV/Liquidations-Research), aber mit wertvollen übertragbaren Graph-/Kausal-Primitiven (s. §2.8c). |
| **8d** | `shadowworktree/` (`10` Root-`.md` + Unterordner) | MD (`~695 KB`) | `2026-11-06` bis `2026-11-12` | Enthält u.a. die **vollständige** `70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md` (`101.675 B`, 676 Z. inkl. **§8–§12**, die im 31-Seiten-PDF abgeschnitten sind!), `00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md` (`61.909 B`), `09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md` (`42.899 B`), `10_DOMAENENWISSEN_SILAEREN_BUCKETS_COGNEE_KUZU_SOPHIA3_NEO4J_BQ_SPANNER_LOOP.md` (`37.991 B`), `COMPLETE_CRATES_PARALLAX_PYTH_AND_PIPELINE_DEBUG_PLAN.md` (`23.976 B`), `FINAL_10_FRAMEWORK_CLOUD_GRAPH_AND_VM_VERIFICATION_REPORT.md` (`8.977 B`), `report_graphs_spanner_pipelines.md` (`29.735 B`), `23_LIVE_MULTI_AGENT_EXECUTION_AND_VERIFICATION_LEDGER.md` (`6.895 B`). |

> **Fakt zu `23.880`:** Eine Volltextsuche über **alle** Desktop-`.md`-Dateien (außerhalb `Shadow1`/`Shadow1-main`) nach `23.880` / `23,880` / `23880` ergab exakt **`0` Treffer**. Die Desktop-Dokumente definieren den Suchraum durchgängig über **`373.740`** (`12.458` Funktionen $\times 30$ Defektklassen) und **`4.060` $\to$ `796`** (`96 + 300 + 400`) sowie $\Omega_{4\text{D}} = 16^3 = 4.096$ (bzw. historisch widersprüchlich `737.280` / `373.520` in `70_VM §11`, was `implementation_plan33.md §2.1` ausdrücklich bereinigt). Die Zahl `23.880` stammt somit nicht aus den Desktop-Dokumenten.

---

## 2. Tiefen-Audit je Dokument & Unterordner (Denksystem, Graphen, Mathematik, Frameworks)

### 2.1 `audit bericht frameowrk funtkone.pdf` (31 S.) & Vollversion `shadowworktree/70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md` (676 Z.)

- **Beziehung PDF $\leftrightarrow$ MD:** Das 7,5 MB PDF (`Microsoft: Print To PDF`, erstellt `2026-11-08 03:10`) ist ein exakter Druck der Abschnitte **§0 bis §7.4** von `70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md`. Die Abschnitte **§8 bis §12** fehlen im PDF, sind aber in `shadowworktree/70_VM_...md` vollständig enthalten!
- **Definierte Architektur-, Graph-, Mathe- & Framework-Bausteine:**
  - **Frameworks & Custom-Patches (§1–§4, PDF S. 1–20):** Inventar von 10 Frameworks inkl. 15 gepatchter `movy`-Dateien (und damals 15 `belobog`-Dateien — heute strikt Zero-Belobog), 20 logische Movy-Crates, 7 `crates_movy_adapted`-Adapter, 6 Ausführungsmodi (`L0–L9` Datenfluss-Mermaid) und klare Schichttrennung Python (Kognition/Graph/MCP) vs. Rust (Ausführung).
  - **Anti-FP & Live-Crash-Forensik (§5–§7, PDF S. 21–31):** Bayes Gate B `93,46%`, 8-Regel Anti-FP Gate, Forensik der 140 Scallop Live-Crashes (`wit_table::new pc:1` False Positive durch fehlenden Backward-Branch-Check im `InfiniteLoopOracle`, S. 27) und 4.057 historische Crashes.
  - **Exklusiv in `70_VM_...md §8–§12` (nicht im PDF):**
    - **§9:** `75` Domänenmuster, **6 BigQuery AI TVFs**, Google Managed Prometheus (GMP) Recording Rules.
    - **§10:** RAM-Diagnose (`96 GiB` RAM / `80 GiB` frei), Diagnose des damals auskommentierten `FlashWrapper` in `sui_fuzz.rs`, `oracle::crash_because`, `mcp_server.py` mit **`18` Tools** (aktuell `16` im Repo).
    - **§11:** **Sophia System 3 Persistent-POMDP (`arXiv:2512.18202`)**, geschlossener **Entangled Cycle (`Cognitiv 1 -> 2 -> Exec -> 3`)** + **4 Zero-Drop Hooks**, KùzuDB v0.11.3 CSR **`180,5×` Speedup**, Pyth Hermes **4-Step-Pull**.
    - **§12:** Verifizierte Mainnet-Protokolladressen + explizite **Anti-Hallucination-Address-Warnung** (keine erfundenen Hex-IDs) + **21 `sui.rpc.v2` gRPC-Methoden**.
- **Fehlend in Master §49:** Sophia System 3 Persistent-POMDP (`arXiv:2512.18202`), Entangled Cycle `Cognitiv 1 -> 2 -> Exec -> 3` + 4 Zero-Drop Hooks, 6 BQ-TVFs im Detail, 21 `sui.rpc.v2` gRPC-Methoden & Anti-Hallucination Address Guard.

---

### 2.2 `DISSERTATION_MATH_MODELS_AND_SMT_RACING_BIBLE.md` (341 Z.)

- **Definierte Mathematik- & Verifikationsstrukturen:**
  1. **9×9 Absorbierende Markov-Kette:** Fundamentalmatrix $N = (I - Q)^{-1}$, erwartete Absorptionszeit $\mathbb{E}[T] = 3{,}5289924$, Gesamtwahrscheinlichkeit $P(S_8 \mid S_0) = 7{,}43\%$, bedingte Bounty-Wahrscheinlichkeit $P(\text{Bounty} \mid E_1) = 41{,}20\%$.
  2. **4D Kausaler Suchraum ($\Omega_{4\text{D}}$):** Explizite $16 \times 16 \times 16 \times \text{Upgrade}$-Achsen ($\Omega = 16^3 = 4.096$ Kernpunkte) abgebildet auf den `373.740` Funktions-Defekt-Raum und fokussiert auf `796` Missionen (`80,39%` Reduktion).
  3. **10 Temporale Micro-Drain-Metriken ($M_1 \dots M_{10}$):** Definiert über 5 Zeitfenster $W_1 \dots W_5$ in exakter `u256`/`Q64.64`-Arithmetik mit Akkumulationsschwelle $\Delta_{\text{accum}} > 10^7\text{ MIST}$.
  4. **8 Explizite Move-Arithmetik-Modelle ($P_1 \dots P_8$):** Konkrete SMT-Formeln für Overflow, Shift-Truncation (`checked_shlw`), Rounding-/Precision-Drift, Share-Inflation, Health-Factor-Kippung, Oracle-Staleness, Fee-Sweep, Debt-Index-Drift.
  5. **Dual-Solver Racing (`cvc5 1.4.2` vs. `Z3`):** `50.000+` dokumentierte Rennen, `37.557` SAT-Beweise, `0%` Timeout bei 256-Bit `QF_BV`.
  6. **Bayes Gate B (`93,46%`):** Multi-Witness-Konjunktion zur False-Positive-Elimination.
- **Fehlend in Master §49 (§49.6):** Master §49 nennt `9×9 Markov (3.5289924)`, `Bayes 0.9346` und `373.740 -> 796` nur als Kurzwerte — die **10 Micro-Drain-Metriken ($M_1..M_{10}$ über $W_1..W_5$)**, die **8 Move-Arithmetik-Modelle ($P_1..P_8$)** und die expliziten **$16 \times 16 \times 16$ $\Omega_{4\text{D}}$-Achsen** fehlen komplett in §49.6!

---

### 2.3 `REALE ARCHITEKTUR.md` (479 Z.)

- **Definierte Architektur-, Graph- & Framework-Strukturen:**
  - **Hydrogen-1/2/3-Konsolidierung:** Vollständige Knowdit-SQLite-Konsolidierung `shadow_unified_graph.sqlite3` (`179` Contracts, `1.824` Funktionen, `3.253` Calls, `308` Structs) sowie `canonical_function_nodes_bulk.jsonl` (`12.436` `MoveFunctionNode`s).
  - **Diagnose „4-Welten-Problem“:** Belegt, warum `crates/*`, `adapters/*`, `crates_movy_adapted/*` und `external_frameworks/movy` nicht zusammenwirkten (`crates_movy_adapted` importierte nur `serde` statt echter MoveVM-/LibAFL-Typen; `rust_controller` band Crates nur via `pub use ... as _;` ein).
  - **3 Essentielle In-Memory-Movy-Mechanismen:**
    1. **Zwei-Stufen-Auto-Tracer (`executor.rs:173-208`):** Schneller `SuiFuzzTracer` im Hot-Loop, automatischer In-Memory-Wechsel auf `TreeTracer::new()` bei Novelty/Abort $\to$ Export `<cycle>.tree.json` nach `/dev/shm/shadow_ipc/tree_traces/`.
    2. **Live-Kognitions-Reload (`FuzzMetadata` SHM-Hook):** Zyklisches Nachladen von `/dev/shm/shadow_ipc/movy_control_<target>.json` (`function_scores`, `magic_numbers`, `sequence_hooks`) direkt in den laufenden `movy-fuzz`-Worker ohne Neustart.
    3. **`MoveTypeGraph`-gestützte PTB-Synthese (`append.rs`):** Nutzt `find_producers` / `find_consumers` für typgültige Hot-Potato-Bijection direkt im Sequenz-Mutator.
- **Fehlend in Master §49:** Die 3 In-Memory-Movy-Mechanismen (`executor.rs` Zwei-Stufen-`TreeTracer`, SHM-Live-Reload von `FuzzMetadata`, `MoveTypeGraph` PTB-Synthese) fehlen in §49. Zudem erklärt `REALE ARCHITEKTUR.md` (wie auch Board `#108`/`#111`), warum `PKG-09` nicht das Zielbild ist, sondern echte funktionale Integration aller 28 Crates (`PKG-15`).

---

### 2.4 `00-MASTER-ARCHITECTURE-PLAN.md` (70 KB, Okt 2026) & `00_HAUPTVERZEICHNIS_UND_AKTIVITAETSLOG.md` (89 KB, Nov 07)

- **`00-MASTER-ARCHITECTURE-PLAN.md` (Frühfassung):**
  - **Denksystem (`doc_01`–`doc_10`):** Abliteration vs. Struktur-Hypothese, **ReX 4-Stage Loop**, 4 Memory-Frameworks (**Sophia III, PUMA, Graphnosis, Cognee**), **4 synchronisierte Maps**, MMODE 7-Solver-Stack, Multi-Objective Fitness $\Phi$, NAVI 8 Kopplungen, 6 subtile Akkumulationsmuster + Argon 15-Zeilen-JSON, **7-Faktor Bounty-Gate ($\ge 0{,}85$)**, 3 Suchkaskaden, 4D-Triplet-Matrix + 6 Kausalkanten + 7 Oracle-Holes + PARALLAX.
  - **Cloud-Graphen & Analytics:** **BigQuery 4-Map GQL (`shadow_nonlinear_4map_graph`)** mit `5` Node-Tabellen und `6` Edge-Tabellen, **Dataproc PySpark Causal Loop Centrality (`spark_nonlinear_graph_analyzer.py`)**, Tri-Engine SQL, AlphaEvolve/ASI-Arch Pareto-Akzeptanz, `DOM-001..026`.
- **`00_HAUPTVERZEICHNIS_UND_AKTIVITAETSLOG.md`:**
  - Protokoll der Phasen 1–15 (Stand `2026-11-07`), inkl. Verweis auf 4 frühe Architektur-PDFs (`07graphaufbau.pdf`, `08graphstrukturen funktioenn.pdf`, `09 dom#nenwissen alle quellen.pdf`, `10 rust crates und fehlende struktur agenten.pdf`) und `ai_knowledge_graph/`.
- **Fehlend in Master §49:** BigQuery 4-Map GQL (`5` Node- + `6` Edge-Tabellen), Dataproc PySpark Causal Loop Centrality, ReX 4-Stage Loop und das 7-Faktor Bounty-Gate ($\ge 0{,}85$).

---

### 2.5 `ANLEITUNG_UND_MASTER_ROADMAP.md`, `SHADOW_SYSTEM_RESTORATION_AND_FULL_DIAGNOSIS_REPORT.md` & `SHADOW_STATUS_AND_EXECUTION_PLAN.md`

- Verdichtete Einstiegs-, Diagnose- und Wiederherstellungs-Leitfäden für den Übergang auf Zero-Belobog und die 5-Knoten-Topologie (`shadow-control`, BigQuery/Spanner `shadow-511912`, Ubuntu PC Neo4j, Jetson Orin Nano, Windows Control Plane).
- Enthalten keine eigenständigen mathematischen oder Graph-Definitionen über `implementation_plan33.md` und `shadowworktree/` hinaus; ihre offenen Diagnosepunkte sind im Abgleich in §3 komplett berücksichtigt.

---

### 2.6 `implementation_plan33.md` (v10.0–v13.0, Kap. 1–31, 2.107 Z.), `implemntaion plan neu.md`, `implementation_plan1.md` & `mermaid-diagram.svg`

`implementation_plan33.md` ist (zusammen mit `DISSERTATION_...md` und `shadowworktree/`) das **technisch tiefste Spezifikationsdokument auf dem Desktop** (und vollständiges Superset von `implementation_plan alt.md`). Es definiert folgende **essentiellen Bausteine, die in Master §49 fehlen**:

1. **Autonome Sui-Move-Sicherheitsforschungsengine (Kap. 12, §12.1–§12.6):**
   - **7 Kernfähigkeiten** über dem deterministischen `rust_controller`: Domänenmodell, Hypothesen-Synthese, aktiver Solver-Planer, Experiment-Orchestrierung, Widerlegungs-/Falsifikations-Loop, Beweis-Synthese, Meta-Lernen.
   - **10-Pflichtfelder `DomainExampleRecord` (§12.2):** Strukturierte Kodierung von Fehlermechanismus, Vorbedingungen, Schutzmechanismen, historischen Beispielen und bekannten Nicht-Fehlern (Anti-Muster).
   - **Kausale Suchgrammatik (§12.2):** Geordnete Operator-Komposition $M_{\text{prod}} \prec M_{\text{prop}} \prec M_{\text{mon}}$ (Producer $\to$ Propagator $\to$ Monetizer) für typgültige, widerlegbare Move-Hypothesen.
   - **7-Stufen Invarianten-Lifecycle & 5 Aktive Solver-Planungsfragen (§12.3):** `Z3`/`cvc5` werden nicht nur post-hoc, sondern **vor dem Fuzzing als Planungsbaustein** genutzt (Erfüllbarkeit, Branch-Synthese, Widerspruchstest, Abduktion fehlender Vorbedingungen, Bereichsausschluss).
   - **ASI-Arch Dual-Circle Trennung & 5 Eiserne Verbote (§12.5):** Strikte Trennung zwischen **Innerem Kreis** (Objekt-Level unter eingefrorenem Gate A–D) und **Äußerem Kreis** (Meta-Evolution bewertet auf Holdout `CALIB-01..16`; absolutes Verbot, Validatoren, Schwellenwerte oder ungrounded Rewards zu mutieren).
2. **Mathematische & Algorithmische Tiefe (Kap. 2, 3, 9):**
   - **Leontief Contagion Matrix $\mathbf{L} = (\mathbf{I} - \mathbf{A})^{-1}$ (§2.5.B):** Quantifiziert kaskadierende Protokoll-Spillovers (NAVI/Cetus/Bucket/Scallop/Suilend/Pyth).
   - **4 Adaptive Guard-Inversions-Gesetze (§2.5.B):** (1) Modulo Coin-Split, (2) Clock-Sync Lag-Pinning, (3) Dynamische Slippage-Relaxation, (4) Dominator-Tree Branch-Inversion ($\bigwedge_{i=1}^{k-1}\phi_i \land \neg\phi_k$ via `TreeTracer` + `ConcolicState` + Z3/cvc5).
   - **`checked_shlw` Doppel-Defekt (§2.4):** Vollständiger fehlerhafter Bereich $n \in [2^{192}, 2^{256}-2^{192}]$.
   - **SHADOW-MAD Repair Loop (`arXiv:2410.15275`, §3.3.4d):** Automatische `sui move build --lint`-Reparaturschleife auf Revela-dekompiliertem Move-Code (Kompilierbarkeit `73,3% -> 88,5%`).
   - **Schutz vor Intelligenzverlust / Mode-Collapse (§9.3):** Expliziter Novelty-Reward $\mathcal{S}_{\text{novel}}(\pi) = 1 - \max_{m \in \mathcal{M}_{\text{known}}} \text{Sim}_{\text{CPG}}(\pi, m) + \beta_{\text{untested}} \cdot \mathbb{I}(\text{visits}(\mathbf{x}_{4D}) = 0)$, **15% Pflicht-Explorationsreserve ($\epsilon_{\text{explore}} = 0{,}15$)** und automatische Sophia-Negative-Cache-Invalidierung bei On-Chain-Upgrade (`package_digest`-Wechsel).
3. **Graphen, Datenmodell & Wissensspeicher (Kap. 4, 13, 17, 19, 20, 23):**
   - **9 Semantische Graph-Kanten mit `provenance`, `revision`, `scope` (§13.4):** Über die 8 Skry-CPG-Kanten hinaus definiert §13.4 explizit **Edges 3–5 bytecode-exakt** (Ablösung von String-Heuristiken `"&mut" in`, `"cap" in`) sowie **Edges 6–9** für die wissenschaftliche Hypothesen-Schleife: `Hypothesis -> TARGETS`, `ExperimentRun -> TESTS_PROPERTY`, `ExecutionResult -> SUPPORTS / REFUTES`, `EvidenceArtifact -> DOCUMENTS`.
   - **4 Native Kùzu-Ausgabeformate (§10.2 & §17.4):** `get_as_df()` (`6,41 ms`), `get_as_arrow()` Zero-Copy SHM (`15,74 ms`), `get_as_networkx()` (`6,33 ms`), `get_as_torch_geometric()`.
   - **Ubuntu-PC Neo4j Delta (§20.3):** `DOM-076..DOM-082` + `COMBO-JOB-TRUE-041..044` sowie `21.679` Kombinationen (`SHADOW_COMBINATION_MASTER_REPORT.pdf`).
   - **3-Kùzu-DB-Unifikation (Kap. 23) & Spanner-Abgleich (`MovyAuditGraph` vs. `ShadowUnifiedGraph`, §19.2).**
4. **Qualitäts-, Zustands- & Seed-Verträge (Kap. 10, 11, 15, 16, 17, 19):**
   - **Abschaffung von Stellvertretergrößen (§10.1 & §11.1):** Kein `env.bin > 5 MB`-Zwang, kein Cetus-Snapshot-Overwriting, keine ungeprüfte Dateizählung. Stattdessen verbindliches **`TargetStateManifest`** (Checkpoint, Epoch, Package-Digests, SharedObjects, Lamport-Versionen, DOFs, Oracle-Kontext, BLAKE3/SHA-256) + 3-stufige Zustandshierarchie.
   - **8-Stufige Seed Admission Pipeline (`staging_new/ -> staging_verified/ -> admitted/ | rejected_with_reason/`, §11.2):** Mit 8 Pflicht-Metriken (`candidates_generated` bis `property_actually_evaluated`).
   - **6-Zustands-Wahrheitstabelle (`STATE_1..STATE_6`), 5 Abnahmenachweise (Kap. 15), 8-stufige Wahrheitsquellen-Hierarchie + Regel 9 (`REJECTED_RULE9_MARKDOWN20_STATIC_CATALOG`, §17.4.2)** zur harten Abweisung statischer `ALL_56_VERIFIED_FINDINGS.json` / `docs/20`-Katalogzeilen.
   - **Strikte Ops-Watchdog-Begrenzung (§11.3):** Alarmieren + definierter Neustart erlaubt; autonome Code-/CLI-/Validator-Mutationen streng verboten.
   - **Observability-Lücken `GAP-OBS-01..06` (§19.1).**
5. **`mermaid-diagram.svg` (96 Z.):** Visualisiert die 5-stufige BigQuery GQL Wissens-Pipeline `ACQUIRE -> NORMALIZE -> INDEX -> GRAPH -> REASON`.

---

### 2.7 `shadowworktree/` (10 Architektur- & Verifikationsdokumente)

Über `70_VM_...md` hinaus liefern drei Dokumente in `shadowworktree/` entscheidende Struktur-Details:
- **`00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md` (`61.909 B`):** Geschlossener 4-Phasen-Regelkreis (`Cognitive 1 × Cognitive 2 × Exec × Cognitive 3`) mit Kopplung von **Sophia III System-3 POMDP**, **PUMA MeTTa**, **Graphnosis `.gai`** und den **8 orthogonalen Frameworks**.
- **`09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md` (`42.899 B`):** Vollspezifikation der 3-Ebenen-Crate-Architektur (20 logische Movy-Crates / 10 Workspace-Crates, 16 kanonische SHADOW-Crates in `crates/`, 7 `crates_movy_adapted` Adapter).
- **`10_DOMAENENWISSEN_SILAEREN_BUCKETS_COGNEE_KUZU_SOPHIA3_NEO4J_BQ_SPANNER_LOOP.md` (`37.991 B`):** Verbindet **Leontief Contagion (§7)**, **18 MCP-Tools (§11.1)**, **Sophia System-3 POMDP + 4 Zero-Drop Hooks (§13.1)**, `ShadowDocsKnowledgeGraph` (`768`-dim `text-embedding-005`), **6 BQ AI TVFs** (u.a. `tvf_detect_cyclic_exploit_chains` mit `441,98×`-Loop-Amplifikation & `tvf_hybrid_vector_and_graph_search`) und die 5 isolierten Wissensspeicher.
- **`report_graphs_spanner_pipelines.md` (`29.735 B`):** 8 deterministische Skry-Datalog-Kanten in Kùzu L2 (`W1..W10`), Cloud Spanner `ShadowUnifiedGraph` GQL-DDL (`GraphNode`, `GraphEdge`, `VerifiedFinding`, `FrameworkExecution`, `ShadowDocumentationIndex`), BigQuery `96`/`109`-Objekte und Prometheus `:9090`/`:9101`.
- **`COMPLETE_CRATES_PARALLAX_PYTH_AND_PIPELINE_DEBUG_PLAN.md` (`23.976 B`), `FINAL_10_FRAMEWORK_CLOUD_GRAPH_AND_VM_VERIFICATION_REPORT.md` (`8.977 B`), `23_LIVE_MULTI_AGENT_EXECUTION_AND_VERIFICATION_LEDGER.md` (`6.895 B`):** Debug-Spezifikationen für PARALLAX, Pyth 5-Arg PTB (`Coin<SUI>` Fee vor `Clock(0x6)`), Wormhole Mainnet-ID-Fix und Multi-Agenten-Verifikations-Ledger.

---

### 2.8 Weitere Desktop-Unterordner (`early_findings_extract_20261114/`, `FATMA_BACKUP_20261114/`, `haki-sui-shadow/`)

#### (a) `early_findings_extract_20261114/` (16 Dateien, Stand `2026-10-30` bis `2026-11-14`)
- Enthält historische Vor-Cutover-Befunde und Backups: u.a. `brain_e102d404__ALL_16_20261030_2012.md` (32 Einträge: `FIND-RUST-ROUTER-TEST-01`, `JOB-TRUE-001..024`, `JOB-CASCADE-001..007`), `6bc8853__docs__17_MASTER_CLUSTER_VERIFICATION_AND_ZERO_DAY_DISCOVERY_REPORT.md` (detaillierte technische Herleitungen zu `apm::is_price_fluctuate` Stale-Window-Lockout, `obligation_debts::accrue_interest` Ghost-Debt Double-Floor-Trunkierung `DOM-NAVI-PRIME-006`, `pyth_rule/sources/rule.move` Ignorierung von `conf` `DOM-NAVI-ORACLE-CONFIDENCE-SKEW-032`, sowie klarer Abgrenzung von Cetus `checked_shlw` als gefixtem Kalibrierungs-Benchmark und `balance::join` als Rule-8-FP), `brain_1f54cccf__FORMAL_VERIF_20261030_1837.md`, `d1f38ae__docs09.md`, `9f1d692__sync_all_68_patterns_to_bq.py` und `d1f38ae__asi_arch_memory.db`.
- **Wichtige Evidenz-Grenze (E1/E2/E3 & Regel 9):** Diese historischen Oktober-Dokumente liefern wertvolle **Hypothesen-/Pattern-Kandidaten (E1)** und Kalibrierungs-Referenzen, dürfen aber **niemals ungeprüft als E2/E3-Funde gezählt** werden (Regel 9 `REJECTED_RULE9_MARKDOWN20_STATIC_CATALOG`).

#### (b) `FATMA_BACKUP_20261114/` (`MANIFEST.md`, `manifest.json` 1,13 MB, 4,42 GB)
- Dokumentiert das vollständige Cloud-Backup aus 5 Altprojekten (insb. `shadow-9cd16-513712`), darunter 3 `.tar.zst` VM-Archive und `spanner/shadow1` DDLs. Relevant ausschließlich als **Read-Only-Recovery-Inventar** (kein aktiver Laufzeitpfad; strikt von `shadow-511912` getrennt).

#### (c) `haki-sui-shadow/` (Vorläufer-/Geschwister-Repo, Aug–Sep 2026)
- **Abgrenzung:** `haki-sui-shadow` ist ein eigenständiges, zeitlich früheres Sui-Research-Repository (On-Chain MEV-/Liquidations-/Asset-Graph-Architektur, PC/Jetson-Split), **nicht** die Bug-Bounty-Codebase `Shadow1`.
- **Übertragbare Graph-/Mathematik- & Evidenz-Konzepte (fehlen in Master §49):**
  - `docs/Kernprinzip - Hybrid Tensor-Cascade Engin.md` (`52.140 B`): **Time-Dependent Typed Hypergraph**, **Tropical Max-Plus Semiring** $(\mathbb{R} \cup \{-\infty\}, \max, +)$ für kausale Pfad-Amplifikation, **Pearl's Structural Causal Model (SCM)** für kontrafaktische Interventionen ($\text{do}(\cdot)$), Extended Kalman Filter (EKF) & Warp Newton-Raphson.
  - `00-CURRENT-RESEARCH-STATE.md` (`31.485 B`): Strenge **`G0–G9` Admission-Gates** mit expliziten Statusklassen `BlockedEvidence` / `NotAtomic`, **`ResearchSnapshot`-Provenance-Vertrag** und **Framed CRC32 Census Journal**.
  - `docs/UNIFIED_PROTOCOL_GRAPH_PLAN.md`, `docs/PC_JETSON_SHADOW_SPLIT.md`, `docs/architecture/ALL_PROTOCOL_ASSET_GRAPH_AND_REAL_PROFIT_PLAN_2026-09-05.md`: Protokollübergreifender Asset-Graph & Decoder-Konzepte (von `Shadow1`-Docs teils referenziert).

---

## 3. Cross-Check-Matrix: Master §49 vs. Aktueller `Shadow1`-Code (Bereits Behoben vs. Noch Offen)

Alle folgenden Code-Aussagen wurden direkt am aktuellen `Shadow1`-Checkout verifiziert (inkl. Berücksichtigung der gerade über `@verifier` `#112` abgenommenen Pakete `PKG-13` & `PKG-14`).

### 3.1 In Desktop-Audits gemeldet — im aktuellen `Shadow1`-Code BEREITS BEHOBEN

| Thema aus Desktop-Docs | Verifizierter Stand in `Shadow1` | Beleg |
| :--- | :--- | :--- |
| **`i64`-Überlauf im Akkumulator (`plan33 §2.4`)** | **BEHOBEN:** Nutzt `SignedU256` & `checked_add`. | `rust_controller/src/accumulation_engine.rs` |
| **Scheduler `-18.0` / Abort-Handling (`plan33 §2.3`)** | **BEHOBEN:** Kein `-18.0`; `(None, Some(_)) => is_abort`. | `rust_controller/src/scheduler.rs` |
| **Markov `transition()` ohne Legalitätsprüfung (`plan33 §2.2`)** | **BEHOBEN:** `transition_matrix()` beschränkt Dirichlet-Posterior strikt auf legale `Q/R`-Übergänge; `MarkovCampaignMachine::transition()` lehnt illegale Sprünge (`S0->S7`, `S0->S8`) hart ab. | `rust_controller/src/scheduler_mmode.rs:425-596` |
| **`InfiniteLoopOracle` Scallop-FP (`audit pdf S. 27`, `plan33 §16.2`)** | **BEHOBEN:** `*target <= pc` (echter Backward-Branch), Stdlib-Filter (`0x1`/`0x2`/`0x3`/`vec_map`/`vec_set`/`wit_table`/`linked_table`), `done_execution` leert `branch_counts`. | `external_frameworks/movy/crates/movy-fuzz/src/oracles/sui/infinite_loop.rs:32-115` |
| **`FlashWrapper` auskommentiert (`70_VM §10.2`, `plan33 §30.1`)** | **BEHOBEN (CLI-gesteuert aktiv):** `FlashWrapper::from_venue` + `inject_pyth_pull_oracle_ptb_prefix_with_vaa_and_pkg` sind aktiv verdrahtet (`fuzz_with_flash_and_pyth`); `flash: None` nur wenn `--flash-wrapper` nicht gesetzt. | `external_frameworks/movy/crates/movy-fuzz/src/operations/sui_fuzz.rs:451,675-748,1029` |
| **`simulate_transaction_grpc` TCP-Stub (`plan33 §10.2 A-05`)** | **BEHOBEN:** Nutzt echtes `tonic::transport::Endpoint` / `Grpc`. | `rust_controller/src/vm_execution_bridge.rs:4019-4080` |
| **Kùzu AST/CFG/CPG & 10 Movy CLI-Subcommands & Non-Triplet + PUMA** | **BEHOBEN (`PKG-13` & `PKG-14`, Board `#112`):** `AST_CHILD`, `CFG_NEXT`, `DATA_DEP`, `CALLS_CPG`, `TAINT_REACHES`, `CPG_CALLS`, `CPG_ACQUIRES`, `TAINT_SOURCE_OF`, `TAINT_SINKS_INTO` + alle 10 Movy-Subcommands + Non-Triplet $K \in \{1,2,3,4\}$ + 5 Wissens-Stores (`101` Domain-Patterns) + `PumaSymbolicEngine`. | `edge_memory/kuzu_cpg_engine.py:1557-1592`, `PKG-13`/`PKG-14` (`#112`) |
| **`verifikationswissen/` & `advanced_domain_catalog.json`** | **VORHANDEN:** `15` Dateien (inkl. `12` JSONs) in `data/knowledge_stores/verifikationswissen/`, `94` Muster in `advanced_domain_catalog.json` (+ `7` in `domain_sources/` = `101`). | `data/knowledge_stores/verifikationswissen/`, `data/knowledge/advanced_domain_catalog.json` |

---

### 3.2 In Desktop-Docs definiert — in Master §49 UND/ODER `Shadow1`-Code NOCH OFFEN / NACHZUINTEGRIEREN

| Prio | Baustein & Quelle | Status in Master §49 | Status im `Shadow1`-Code | Konkreter Nachintegrationsbedarf |
| :-: | :--- | :--- | :--- | :--- |
| **P0** | **9 Semantische Graph-Kanten (`TARGETS`, `TESTS_PROPERTY`, `SUPPORTS`/`REFUTES`, `DOCUMENTS`) & Ablösung von String-Heuristiken** (`plan33 §13.4`) | **FEHLT** | **OFFEN:** `kuzu_cpg_engine.py` hat `0` dieser 4 Hypothesen-/Evidenz-Kanten (`25` andere `CREATE REL TABLE` vorhanden) und nutzt weiter String-Heuristiken (`"&mut" in f_args` Z. `1753,1773`, `"cap" in args_lower` Z. `1809`, `"&mut" in ptype` Z. `3838`). | 4 wissenschaftliche Loop-Kanten mit `provenance`/`revision`/`scope` ins Kùzu-Schema (additiv, **ohne** DB-Reset!) und schrittweise Ablösung der String-Heuristiken durch Move-ABI-Typprüfung. |
| **P0** | **28-Crates Denksystem & Python-Denksystem-Brücken (P-1..P-6)** (`REALE ARCHITEKTUR.md`, `plan33 §31.2`, `09_MOVY_20_CRATES...`) | **VERKÜRZT** (§49.7.1/.2 strich 8 Crates + `monitor.rs`) | **IN ARBEIT (`PKG-15` & `PKG-16`, Board `#111`):** Echte Integration aller 28 Crates + `monitor.rs` + 4-Maps + `NonlinearGraphEngine` + ASI-Arch + Sophia/Cognee + SHM-Merge-Schutz. | Master §49.7.1/.2 nach Abnahme von `PKG-15`/`PKG-16` aktualisieren (2-Brücken-Modell statt Crate-Archivierung). |
| **P0** | **3D- statt 4D-MAP-Elites-Grid (`scheduler_mmode.rs:117`)** (`plan33 §2.1`) | Nicht als offen vermerkt | **OFFEN:** `pub grid: HashMap<(usize, usize, usize), ParetoTrace>` ist weiterhin 3D (parallel zu `missions_4d: HashMap<MissionDimensions, Vec<ParetoTrace>>` und `pareto_front_10d`). | Einheitliche 4D-Indexierung oder klare Konsolidierung von `grid` auf `MissionDimensions` + Regressionstest (kein Datenverlust bei Serde-Deserialisierung). |
| **P1** | **In-Memory Movy-Hooks (`TreeTracer` Novelty-Trigger, SHM Live-Reload `movy_control_<target>.json`, `MoveTypeGraph` PTB-Synthese)** (`REALE ARCHITEKTUR.md`, `plan33 §31.1–31.2, §31.5`) | **FEHLT** | Teilweise extern über Python/JSON (`PKG-14`), In-Tree-Live-Reload in `movy-fuzz` & automatischer 2-Stufen-`TreeTracer` in `executor.rs` als Zielbild verifizieren/schließen. | In Master §49.4 dokumentieren & mit `PKG-16` Merge-Schutz (`movy_control_<target>.json`) Ende-zu-Ende prüfen. |
| **P1** | **Sophia System 3 Persistent-POMDP (`arXiv:2512.18202`) + Entangled Cycle (`Cognitiv 1 -> 2 -> Exec -> 3`) + 4 Zero-Drop Hooks** (`70_VM §11.4`, `10_DOMAENENWISSEN §13.1`, `00_GESAMTPLAN`) | **FEHLT** | Teilweise über `SophiaEpisodicMemory` (`PKG-16`), aber POMDP-Belief-Update & 4 Zero-Drop Hooks nicht formal vertraglich in §49 verankert. | Als verbindliches Kognitionsmodell in Master §49 aufnehmen und Upgrade-Digest-Invalidierung (`package_digest`) sicherstellen (`plan33 §9.3`). |
| **P1** | **ASI-Arch Dual-Circle Separation & 5 Eiserne Verbote + 10-Felder `DomainExampleRecord` + 5 Aktive Solver-Planungsfragen + Kausale Suchgrammatik ($M_{\text{prod}} \prec M_{\text{prop}} \prec M_{\text{mon}}$)** (`plan33 §12.2–12.5`) | **FEHLT** | Nicht als eigene Vertrags-/Holdout-Schicht (`CALIB-01..16` Outer-Circle Guard) im Code erzwungen. | In Master §49 verankern; Holdout-Gate gegen Selbsttäuschung bei Meta-Parameter-Updates implementieren. |
| **P1** | **Fehlende Mathematik-Spezifikationen in Master §49.6:** 10 Micro-Drain-Metriken ($M_1..M_{10}$ über $W_1..W_5$), 8 Move-Arithmetik-Modelle ($P_1..P_8$), $16\times 16\times 16$ $\Omega_{4\text{D}}$-Achsen, Leontief Contagion $\mathbf{L}=(\mathbf{I}-\mathbf{A})^{-1}$, 4 Guard-Inversions-Gesetze, Novelty-Reward $\mathcal{S}_{\text{novel}}$ + $\epsilon_{\text{explore}}=0{,}15$, `checked_shlw` Doppel-Defekt $[2^{192}, 2^{256}-2^{192}]$ (`DISSERTATION`, `plan33 §2.4–2.5, §9.3`) | **FEHLT** | Nur fragmentarisch verteilt (`NonlinearGraphEngine` deckt Teile der Loop-Amplifikation ab, aber Leontief-Spillover & $M_1..M_{10}$ nicht durchgängig an `movy_control` gebunden). | Vollständige mathematische Kanon-Tabelle in Master §49.6 ergänzen; Leontief & Novelty-Reserve im Scheduler/Engine-Loop verankern. |
| **P1** | **Evidenz-, Zustands- & Seed-Verträge:** `TargetStateManifest`, 8-Stufen Seed Admission Pipeline (8 Pflicht-Metriken), 6-Zustands-Wahrheitstabelle (`STATE_1..6`), 8-Tier Wahrheitsquellen-Hierarchie + Regel 9 (`REJECTED_RULE9_MARKDOWN20_STATIC_CATALOG`), 7-Faktor Bounty-Gate, Anti-Hallucination Address Guard + 21 `sui.rpc.v2` gRPC-Methoden (`plan33 §10–11, §15, §17.4.2`, `70_VM §12`) | **FEHLT / NUR R1–R8** | `result_schema.rs:230` erlaubt `delta_accum_usd == 0.0` in `validate_and_gate` (für E2 technisch ok, E3 fordert `> 100.0` bei L509 — sauber getrennt dokumentieren!). `TargetStateManifest` & 8 Seed-Admission-Metriken fehlen als Pflicht-Telemetrie. | In Master §49.12 (Evidenz-/Gate-Vertrag) ergänzen; E2 (`delta >= 0.0` + 2 Zeugen + Patched Control) vs. E3 (`> $100` PARALLAX Replay + `@verifier`) explizit gegen `result_schema.rs` dokumentieren. |
| **P2** | **Cloud-Graph- & Daten-Delta:** BigQuery 4-Map GQL (`shadow_nonlinear_4map_graph`, 5 Node- + 6 Edge-Tabellen), 6 BQ-TVFs (u.a. `tvf_detect_cyclic_exploit_chains` `441,98×` & `tvf_hybrid_vector_and_graph_search`), PySpark Causal Loop Centrality, `ShadowDocsKnowledgeGraph` (768-dim), Spanner `MovyAuditGraph` vs. `ShadowUnifiedGraph`, Ubuntu-PC Neo4j Delta (`DOM-076..082`, `COMBO-JOB-TRUE-041..044`, `21.679` Combos), 4 Kùzu API-Formate (`df`/`arrow`/`nx`/`pyg`) (`00-MASTER`, `plan33 §17.4, §19.2, §20.3`, `10_DOMAENENWISSEN`) | **FEHLT** (§49 nennt nur „109 BQ-Objekte“) | 4 Kùzu API-Formate existieren in `kuzu_cpg_engine.py:1069-1174`; Neo4j/BQ-Schemas in §49 unterdokumentiert. | Schema- & TVF-Referenz in Master §49.5 & §49.9 nachtragen; `DOM-076..082` mit `advanced_domain_catalog.json` abgleichen. |
| **P2** | **SHADOW-MAD Repair Loop (`arXiv:2410.15275`)** (`plan33 §3.3.4d`) | **FEHLT** | Nicht automatisiert im Revela-Decompiler-Arm verdrahtet. | Als optionaler Ausbauschritt für Revela $\to$ `sui move build --lint` (`73,3% -> 88,5%`) im Backlog führen. |
| **P2** | **MCP-Tool-Parität (`16` vs. `18`) & Legacy-Namenshygiene + `GAP-OBS-01..06` + Ops-Watchdog-Verbot** (`70_VM §10.3`, `plan33 §11.3, §19.1`) | **FEHLT** | `src/sui_audit_workflow/mcp_server.py` hat **`16` Tools**; Tool #16 trägt noch den Legacy-Namen `get_live_vm_and_belobog_telemetry` (Zero-Belobog-Hygiene!). | Legacy-Toolnamen prüfen/aliasen (ohne bestehende Caller zu brechen), `GAP-OBS-01..06` und Ops-Watchdog Non-Mutation-Regel in Master §49.9 dokumentieren. |
| **P3** | **Übertragbare Konzepte aus Vorläufer-Repo `haki-sui-shadow`** (`Kernprinzip`, `00-CURRENT-RESEARCH-STATE`) | **FEHLT** | Nicht Teil von `Shadow1`. | Klar als historisches Vorläufer-Repo abgrenzen; bei Bedarf `ResearchSnapshot`-Provenance, Tropical Max-Plus Semiring und Pearl-SCM-Kontrafaktik als spätere Forschungserweiterung prüfen. |

---

## 4. Empfohlene Integrations-Reihenfolge (für `@master-v2` & Folgepakete nach `PKG-15`/`PKG-16`)

1. **Sofort (Doku-Konsolidierung durch `@master-v2` — READ-ONLY gegenüber DBs):**
   - Master **§49** um die in §3.2 dokumentierten Lücken erweitern (insb. Sophia System 3 POMDP, ASI-Arch Dual-Circle + 5 Verbote, 10 Micro-Drain-Metriken $M_1..M_{10}$, 8 Move-Arithmetik-Modelle $P_1..P_8$, Leontief Contagion, 4 Guard-Inversions-Gesetze, 9 Semantische Graph-Kanten, `TargetStateManifest`, 8-Stufen Seed Admission, Regel 9, 6 BQ-TVFs & 4-Map GQL, Anti-Hallucination Address Guard).
   - Klarstellung in Master §49, dass `23.880` in keinem Desktop-Dokument existiert (kanonisch: `373.740` = `12.458 × 30` und `4.060 -> 796`).
2. **Nächste Code-Pakete (nach Abschluss von `PKG-15` & `PKG-16`):**
   - **Kùzu Semantic Loop & ABI-Härtung:** Additive Einführung der 4 Hypothesen-/Evidenz-Kanten (`TARGETS`, `TESTS_PROPERTY`, `SUPPORTS`/`REFUTES`, `DOCUMENTS`) mit `provenance`/`revision`/`scope` + schrittweise Ersetzung der 4 String-Heuristiken in `edge_memory/kuzu_cpg_engine.py:1753,1773,1809,3838` (streng ohne DB-Reset!).
   - **4D MAP-Elites-Unifikation:** Konsolidierung von `MapElitesArchive::grid` (`rust_controller/src/scheduler_mmode.rs:117`) von 3D auf echte 4D-Indizierung kompatibel zu `missions_4d`.
   - **Pre-Fuzz Solver Planner + Dual-Circle Holdout-Guard + SHADOW-MAD Repair Loop:** Umsetzung der 5 aktiven Solver-Planungsfragen, `CALIB-01..16` Holdout-Absicherung und Revela-Lint-Repair-Schleife.
   - **Zero-Belobog-Namenshygiene & Telemetrie:** Sauberes Aliasing/Umbenennen von `get_live_vm_and_belobog_telemetry` in `src/sui_audit_workflow/mcp_server.py` sowie Schließung von `GAP-OBS-01..06`.
