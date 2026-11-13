# 00-NAVIGATION-HUB: Zentraler Einstiegspunkt für Project SHADOW

## Gemeinsame Steuerung 13.11.2026

Einstieg: [system-context.json](system-context.json), [Aufgaben und Zuständigkeiten](coordination.json), [Ausführung und Architektur](00-EXECUTION-AND-COORDINATION.md), [aktueller Fortschritt](progress.json). Der vollständige aktuelle Master bleibt [hier](00-MASTER-ARCHITECTURE-PLAN.md).


**Sui Blockchain Autonomous Bug Bounty & Formal Verification Engine**  
**Stand:** 09. November 2026 (Plan v8.2) | **Lead-Architekt Prüfbericht:** Gemini 4 Argon (`Model: "pro"`)  
**Projekt-IDs:** GCP `shadow-9cd16-513712` (Primary, `303598591671`), `shadow-9cd16` (Data Lake) | Azure `056f0c00-cda9-4805-8226-ac436a76af0c` (`ersi-resource/ersi`)  
**Lokaler Arbeitsbereich:** [C:\Users\User\Desktop\Shadow1](file:///C:/Users/User/Desktop/Shadow1) | **Master Worktree:** [C:\Users\User\Desktop\shadowworktree](file:///C:/Users/User/Desktop/shadowworktree)  
**Cluster-Status (09.11.2026):** **Plan v8.2 — Sovereign Movy v0.0.4 20-Crate Core + 8 Verification Frameworks, Zero-Belobog, Master-VM `34.107.93.237` (12 vCPU / 96 GiB RAM / 60 GiB `/dev/shm`), KùzuDB v0.11.3 180.5x Speedup, Cognitive 1 × Cognitive 2 × Exec × Cognitive 3 Loop, 59/59 Rust Unit Tests GREEN (100% Pass-Rate across 3 Workspaces)**  
**Kanonischer Gesamtkatalog aller 56 Zero-Days:** [31_ALL_56_VERIFIED_FINDINGS_COMPREHENSIVE_CATALOG.md](file:///C:/Users/User/Desktop/Shadow1/docs/31_ALL_56_VERIFIED_FINDINGS_COMPREHENSIVE_CATALOG.md)  
**Closed-Loop Synthese & Master-Plan:** [00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md](file:///C:/Users/User/Desktop/Shadow1/docs/00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md) & [00-MASTER-ARCHITECTURE-PLAN.md](file:///C:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md)  
**📌 Tagesstatus (heute gemacht · Fehler · To-Do):** [00-TAGESSTATUS-UND-FEHLER-LEDGER.md](file:///C:/Users/User/Desktop/Shadow1/docs/00-TAGESSTATUS-UND-FEHLER-LEDGER.md) — lebendes Haupt-Statusdokument, Stand 2026-11-10 (`origin/main` `77b846e`, GitHub CI grün)  

---

## 🧭 EINLEITUNG (LEITGEDANKE, ZWECK, KONTEXT, KERNAUSSAGEN & ZUSAMMENHÄNGENDE DOKUMENTE)

### Leitgedanke (Executive Summary)
Das architektonische Leitprinzip von Project SHADOW lautet: **„Ein souveräner MoveVM-Ausführungs- und Verifikationskern (Movy v0.0.4, 20 Crates + 7 Adapter-Crates), geführt durch 8 orthogonale Verifikations-Frameworks und gespeist durch einen geschlossenen kognitiven Regelkreis aus 75 Domänenmustern (`DOM-001`..`DOM-075`), KùzuDB v0.11.3 CSR-Graph (180,5x Multi-Hop-Beschleunigung), BigQuery AI 6 TVFs, Cloud Spanner (`MovyAuditGraph`), Sophia III System-3 Episodic Memory (`asi_arch_memory.db`) und Prometheus-Telemetrie — unter strikter Einhaltung der Zero-Belobog-Doktrin.“**  
Belobog (MoveBit/BitsLabSec, Dez 2025) war ein historischer 4-Crate-Vorgänger mit monolithischem JSON-RPC und 44 GB Log-Overhead; seine aktiven Fuzzer-Prozesse wurden vollständig stillgelegt. Seine 38,11 Milliarden Instruktions-Seeds und der DeepBook-Flash-Wrapper wurden verlustfrei in Movy v0.0.4 überführt.

### Zweck des Hubs
Dieser Navigations-Hub ist die **kanonische Single-Source-of-Truth und der zentrale Einstiegspunkt** für alle menschlichen Ingenieure und KI-Agenten:
- **Lead-Architekt (Gemini 4 Argon, `Model: "pro"`)** für System-Synthese, Invarianten-Planung und Bayesianische Gate-B-Zertifizierung.
- **Cognitive Agent Swarm (`Model: "flash"`)** für Kùzu-Graph-Queries, BigQuery TVF-Analysen, Move-Bytecode-Slicing und Sophia-Gedächtnis-Abgleiche.
- **OpenClaw 24/7 Gateway & Daemon (`ws://127.0.0.1:18789`)** für omnidirektionale Telemetrie, Event-Streams und Alarme.
- **Rust-Controller & Test-Harness (59/59 Unit Tests)** für deterministische Kaskaden-Ausführung, Discounted-UCB1 Scheduling ($\gamma=0{,}95, \epsilon=0{,}15$), Circuit Breaker (Gate D) und Anti-False-Positive Filtering (Regeln 1–8).
- **Menschliche Security Researchers & Bounty Reviewers** für reproduzierbare Immunefi/HackenProof PoC-Submissions.

### Kontext & Historische Evolution
- **Phase 1 (bis 22.10.2026):** RAG-Wissensaufbau über 1.027 Dokumente (`gs://shadow-knowledge-base-9cd16`), BigQuery 4-Map Property Graph und AlphaEvolve Heuristiken.
- **Phase 2 (bis 30.10.2026):** Initiales Multi-Node Deployment auf Spot-VMs, 56 verifizierte Befunde ($1.850.386.550,50 USD TVL at Risk), noch mit hybridem Belobog/Movy Prototyp.
- **Phase 3 (07.11.2026):** Forensische Wiederherstellung aus `_SHADOW_VAULT_ARCHIVE_20261107`, Schließung der Engpässe (`000 WICHTIG ALle fehler naCH 30 10.md`), Implementierung von `execute_cascade_movy_sovereign` in `vm_cascade.rs`, 7-Artefakt-Compiler in `property_spec.rs`, 8 Datalog-Kantentypen in `graph-store` und 7 adaptierte Crates in `crates_movy_adapted/`.
- **Phase 4 (09.11.2026, Plan v8.2):** Vollständige Etablierung des **Sovereign Movy v0.0.4 20-Crate Core**, Beseitigung des 0-Crash-Phänomens durch den **Pyth Hermes 4-Step Pull-Oracle PTB-Präfix**, KùzuDB v0.11.3 CSR-In-Process-Multi-Hop ($180{,}5	imes$ Speedup), 4D MAP-Elites Raumreduktion ($737.280 	o 373.520 	o 796 	o 1.868$), 100% Green Unit-Tests (**59/59 Tests bestanden**) und lückenlose Synchronisation mit dem Master-Worktree `C:\Users\User\Desktop\shadowworktree`.

### Kernaussagen (Key Architectural Pillars)
1. **Zero-Belobog & Sovereign Movy v0.0.4 (20 Crates):** Pure HTTP/2 Tonic gRPC (`quicknode,none,https://fullnode.mainnet.sui.io:443`), In-RAM MDBX/RocksCachedStore, Lock-free Shared-Memory Bitmaps (`MaxMapPow2Feedback`), Opcode-Level TreeTracer und native Kùzu/SQLite-Exporte (`movy analysis export-repo-info`).
2. **8 Verifikations-Frameworks (Orthogonale Zeugen):** Asymptotic `sui-prover` (Boogie 3.5.8), `Certora CVLM`, `Dual-Solver SMT Racer` (`Z3 4.11.2` + `cvc5 1.4.2`), `Revela` Stackless Decompiler, `MoveScanner` (24 Anti-Patterns), `Skry` Datalog (45 Regeln), `Knowdit` Bipartite Matching (1.954 Kanten $	imes$ 1.226 Muster) und `PARALLAX / sui-fork-real` (`:9002` Checkpoint `339738000`, `:9005` Checkpoint `341905794`).
3. **4D MAP-Elites Suchraum ($737.280 	o 373.520 	o 796 	o 1.868$):** D1: Protokoll/Sektor (180 Varianten), D2: Defekt-Triplet ($16^3 = 4.096$ Markov-Triplets bzw. $inom{30}{3} = 4.060$ Prädikate), D3: Objekt-Mapping (Shared Objects, Dynamic Fields), D4: Typparameter/Seed (⌀ 92 Typvarianten). Kùzu 3-Tier Kausalfilter reduziert auf 796 fokussierte Prüfziele.
4. **KùzuDB v0.11.3 CSR Embedded Multi-Hop-Beschleunigung ($180{,}5	imes$):** Vektorisierte CSR-Traversierung im Adressraum des Workers eliminiert Netzwerk-Latenzen; 8 kanonische Datalog-Kantentypen (`writes_shared`, `reads_feed`, `guards`, `upgraded_from`, `pinned_to`, `takes_cap`, `checks_sender`, `wraps_object`).
5. **Geschlossener Kognitions-Regelkreis (`Cognitive 1 × Cognitive 2 × Exec × Cognitive 3`):** Cognitive 1 (Domain Recall aus Spanner & BigQuery AI, 796 CPG-Ziele) $	o$ Cognitive 2 (Invarianten- & Harness-Synthese mit Pyth-Präfix, 7 Artefakte) $	o$ Exec (Parallele Concolic Movy Läufe auf 60 GiB `/dev/shm`) $	o$ Cognitive 3 (Bayes Two-Witness Gate B $\ge 93{,}46\%$, Anti-FP Gate 1–8, Reverse-ETL Rückspiegelung).
6. **Deterministische PTB PoC Validierung & Pyth Hermes 4-Step Pull-Oracle Prefix:**
   Beseitigt Staleness-Abbrüche (`ENOT_FRESH`, $\Delta t > 15.000	ext{ ms}$) durch zwingendes VAA-Parsing (`parse_and_verify`), Hot-Potato Container Generierung (`create_price_infos_hot_potato`), Preis-Feed Update (`update_single_price_feed`) und deterministische Zerstörung (`destroy`) vor jedem DeFi-Call.
7. **59/59 Rust Unit-Tests GREEN (100% Pass-Rate):** Root Workspace (20 passed), Adapted Crates (7 passed), Rust Controller (12 Lib + 17 Integration + 3 Pipeline = 32 passed).

### Zusammenhängende Dokumente (Cross-Document Navigation)
- [00-MASTER-ARCHITECTURE-PLAN.md](file:///C:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md): Der verbindliche Gesamtexekutionsplan (Sektionen 1–26 + Sektion 27 Plan v8.2 Master-Synthese).
- [00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md](file:///C:/Users/User/Desktop/Shadow1/docs/00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md): Systematischer Teil-für-Teil-Planungsvergleich, Closed-Loop-Synthese und mathematische Beweise ($93{,}46\%$ Bayes Gate B, $441{,}98\times$ Multi-Hop Amplifikation).
- [09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md](file:///C:/Users/User/Desktop/Shadow1/docs/09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md): Technische Vollspezifikation aller 20 nativen Movy-Crates, 7 adaptierten Crates, 16 Shadow-Crates und 22 Controller-Module.
- [10_DOMAENENWISSEN_SILAEREN_BUCKETS_COGNEE_KUZU_SOPHIA3_NEO4J_BQ_SPANNER_LOOP.md](file:///C:/Users/User/Desktop/Shadow1/docs/10_DOMAENENWISSEN_SILAEREN_BUCKETS_COGNEE_KUZU_SOPHIA3_NEO4J_BQ_SPANNER_LOOP.md): Architektur des geschlossenen Kognitions-Loops (`gs://shadow-knowledge-base-513712` $\to$ BigQuery AI $\to$ Spanner $\to$ Kùzu $\to$ Cognee $\to$ Sophia III $\to$ Neo4j $\to$ PropertySpec $\to$ Movy $\to$ Prometheus).
- [70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md](file:///C:/Users/User/Desktop/Shadow1/docs/70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md): 31-seitiges forensisches VM-Audit (`L0`–`L9`), 10-Framework-Matrix, Live-Crash-Triage und Mainnet-Shared-Object-Matrix.
- [23_LIVE_MULTI_AGENT_EXECUTION_AND_VERIFICATION_LEDGER.md](file:///C:/Users/User/Desktop/Shadow1/docs/23_LIVE_MULTI_AGENT_EXECUTION_AND_VERIFICATION_LEDGER.md): Live Multi-Agent Ausführungs- und Verifikations-Ledger.
- [docs/graph docs und chainszugänge immer prüfen/COMPLETE_CRATES_PARALLAX_PYTH_AND_PIPELINE_DEBUG_PLAN.md](file:///C:/Users/User/Desktop/Shadow1/docs/graph%20docs%20und%20chainszug%C3%A4nge%20immer%20pr%C3%BCfen/COMPLETE_CRATES_PARALLAX_PYTH_AND_PIPELINE_DEBUG_PLAN.md): Tiefenprüfplan für Parallax, gRPC-Hostnamen, Ports `:9002`/`:9005` und Pyth Hermes.
- [docs/graph docs und chainszugänge immer prüfen/FINAL_10_FRAMEWORK_CLOUD_GRAPH_AND_VM_VERIFICATION_REPORT.md](file:///C:/Users/User/Desktop/Shadow1/docs/graph%20docs%20und%20chainszug%C3%A4nge%20immer%20pr%C3%BCfen/FINAL_10_FRAMEWORK_CLOUD_GRAPH_AND_VM_VERIFICATION_REPORT.md): Live-Status aller 10 Frameworks, Cloud-Graphen und Ports auf Master-VM `34.107.93.237`.
- [docs/graph docs und chainszugänge immer prüfen/report_graphs_spanner_pipelines.md](file:///C:/Users/User/Desktop/Shadow1/docs/graph%20docs%20und%20chainszug%C3%A4nge%20immer%20pr%C3%BCfen/report_graphs_spanner_pipelines.md): Cloud Spanner Graph DDL (`MovyAuditGraph`) und BigQuery TVFs.
- [docs/graph docs und chainszugänge immer prüfen/move_verification_architecture_infographic.html](file:///C:/Users/User/Desktop/Shadow1/docs/graph%20docs%20und%20chainszug%C3%A4nge%20immer%20pr%C3%BCfen/move_verification_architecture_infographic.html): Interaktive Architektur-Infografik der Move-Verifikations-Pipeline.
- [31_ALL_56_VERIFIED_FINDINGS_COMPREHENSIVE_CATALOG.md](file:///C:/Users/User/Desktop/Shadow1/docs/31_ALL_56_VERIFIED_FINDINGS_COMPREHENSIVE_CATALOG.md): Kanonischer Gesamtkatalog aller 56 Zero-Days ($1.850.386.550,50 USD TVL).

---

> [!IMPORTANT]
> ### 🗺️ HIERARCHISCHER PARAGRAPHEN-STRUKTURBAUM (ZEILENBASIERT)
> Springe direkt per `read_file` (`StartLine`–`EndLine`) in das gesuchte Kapitel:
>
> - **EINLEITUNG (LEITGEDANKE, ZWECK, KONTEXT, KERNAUSSAGEN & ZUSAMMENHÄNGENDE DOKUMENTE)** (`Zeilen 13–85`)
>   - `Leitgedanke (Executive Summary)` (`Zeilen 15–18`)
>   - `Zweck des Hubs` (`Zeilen 19–26`)
>   - `Kontext & Historische Evolution` (`Zeilen 27–32`)
>   - `Kernaussagen (Key Architectural Pillars)` (`Zeilen 33–42`)
>   - `Zusammenhängende Dokumente (Cross-Document Navigation)` (`Zeilen 43–85`)
> - **1. Zweck dieses Hubs & Primäre Leitlinien** (`Zeilen 86–95`)
> - **2. VIP / Primäre Technische Referenzdokumente (VIP-Sektion)** (`Zeilen 96–114`)
> - **3. Maschinenlesbarer Modul- & Worktree-Index** (`Zeilen 115–122`)
> - **4. Architektur- & Detail-Spezifikationen (Master-Dokumententabelle)** (`Zeilen 123–144`)
> - **5. Quellcode- & Modul-Verzeichnis** (`Zeilen 145–223`)
>   - `5.1 Root Cargo Workspace (`Shadow1/Cargo.toml`, 16 spezialisierte Crates in `crates/`)` (`Zeilen 149–166`)
>   - `5.2 Movy Adapted Workspace (`Shadow1/crates_movy_adapted/`, 7 spezialisierte Adapter-Crates)` (`Zeilen 167–175`)
>   - `5.3 Rust Controller Workspace (`Shadow1/rust_controller/src/`, 22 Produktions-Module)` (`Zeilen 176–199`)
>   - `5.4 Sovereign Movy v0.0.4 Core (`upstream_frameworks/movy/crates/`, 20 native Crates)` (`Zeilen 200–223`)
> - **6. Arbeitsabläufe für Agenten (Operational Runbooks: Die 4 Phasen)** (`Zeilen 224–303`)
>   - `Phase 1: Live Diagnostic & Telemetry Phase` (`Zeilen 276–281`)
>   - `Phase 2: Unit-Test & Debug Phase` (`Zeilen 282–290`)
>   - `Phase 3: Closed-Loop Production Execution Phase` (`Zeilen 291–296`)
>   - `Phase 4: Direct Movy PTB PoC Validation Phase` (`Zeilen 297–303`)
> - **7. Aktueller Systemstatus (Stand 09.11.2026, Plan v8.2)** (`Zeilen 304–324`)

---

## 1. Zweck dieses Hubs & Primäre Leitlinien

Dieses Dokument ist der verbindliche Lotse durch die Multi-Repository- und Multi-Cloud-Topologie von Project SHADOW:
1. **Kein Code ohne Spezifikation:** Jede Änderung am Rust-Core (`crates/`, `crates_movy_adapted/`, `rust_controller/`) oder Python-Workflow (`src/sui_audit_workflow/`) muss durch ein formal mathematisches Invarianten-Schema (`PropertySpec`) gedeckt sein.
2. **Zero-Mock-Gesetz:** Verifikation erfolgt ausschließlich auf realen Mainnet-Bytecodes, kanonischen Shared Objects (`0x2::clock::Clock`, Cetus Pools, Scallop Market/Reserves, NAVI Obligationen) und echten algebraischen Solvern. Mock-Objekte (`packages/*_mock`) sind strikt auf `CalibrationOnly` isoliert.
3. **Zwei-Zeugen-Bayes-Prinzip ($93{,}46\%$):** Kein Fund wird akzeptiert, wenn er nicht von mindestens zwei unabhängigen Solver-Familien bestätigt wird ($E_1$: Movy Concolic + $E_2$: Z3/cvc5 SMT Racer oder `sui-prover` CEX).
4. **Deterministische Deduplizierung:** Blake3 Hash-Bäume über Transaktions-Trace, verletzte Invariante und involvierte Shared Objects garantieren, dass Duplikate und Compiler-Lints (z. B. ungenutzter Rückgabewert bei `balance::join`) vor der Berichterstattung verworfen werden.

---

## 2. VIP / Primäre Technische Referenzdokumente (VIP-Sektion)

> [!IMPORTANT]
> **UNBEDINGT ZUERST KONSULTIEREN — DIE 12 VIP-MASTER-DOKUMENTE:**
> 1. **[00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md](file:///C:/Users/User/Desktop/Shadow1/docs/00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md)**: **Master-Planungsvergleich, Closed-Loop-Synthese & Forensischer Diff (Plan v8.2)**: Teil-für-Teil-Vergleich aller Ur-Sektionen 1–26 mit der Master-Implementierung, mathematischer Beweis für Bayesian Gate B ($93{,}46\%$), $441{,}98	imes$ zyklische Amplifikation, 4D-Suchraum ($737.280 	o 1.868$) und KùzuDB v0.11.3 CSR-Multi-Hop ($180{,}5	imes$).
> 2. **[00-MASTER-ARCHITECTURE-PLAN.md](file:///C:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md)**: **Kanonischer Master-Architekturplan (v8.2)**: Enthält alle 27 Sektionen inkl. der neu synthetisierten Sektion 27 (Reine Movy v0.0.4 20-Crate Core, 8 Verification Frameworks, Zero-Belobog, PTB PoC Validierung, Pyth Hermes 4-Step Pull, Kùzu 180.5x Multi-Hop und 4-Phasen-Master-Plan).
> 3. **[70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md](file:///C:/Users/User/Desktop/Shadow1/docs/70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md)**: **Vollständiges VM-Audit (`L0`–`L9`), 10-Framework-Matrix & Live-Findings-Audit**: Forensisches Audit der Master-VM `34.107.93.237` (12 vCPU, 96 GiB RAM, 60 GiB `/dev/shm`), Analyse der Scallop/NAVI Live-Crashes, Pyth Hermes Pull-Oracle PTB Prefix und Mainnet Shared-Object Matrix.
> 4. **[09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md](file:///C:/Users/User/Desktop/Shadow1/docs/09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md)**: **Technische Tiefenspezifikation aller 20 Movy-Crates, 7 Adapter-Crates, 16 Shadow-Crates & 22 Controller-Module**: Trait-Definitionen, CLI-Subcommands (`sui fuzz`, `sui test`, `analysis export-repo-info`), 7 Invarianten-Oracles und `execute_cascade_movy_sovereign` in `vm_cascade.rs`.
> 5. **[10_DOMAENENWISSEN_SILAEREN_BUCKETS_COGNEE_KUZU_SOPHIA3_NEO4J_BQ_SPANNER_LOOP.md](file:///C:/Users/User/Desktop/Shadow1/docs/10_DOMAENENWISSEN_SILAEREN_BUCKETS_COGNEE_KUZU_SOPHIA3_NEO4J_BQ_SPANNER_LOOP.md)**: **Architektur des geschlossenen Kognitions-Loops**: Datenfluss von `gs://shadow-knowledge-base-513712` (1.027 RAG-Dokumente, 75 Domänenmuster `DOM-001`..`DOM-075`) über BigQuery AI und Cloud Spanner (`MovyAuditGraph`) nach Kùzu L2, Cognee 4D, Sophia III SQLite (`asi_arch_memory.db`) und Rust `property_spec.rs`.
> 6. **[23_LIVE_MULTI_AGENT_EXECUTION_AND_VERIFICATION_LEDGER.md](file:///C:/Users/User/Desktop/Shadow1/docs/23_LIVE_MULTI_AGENT_EXECUTION_AND_VERIFICATION_LEDGER.md)**: **Live Multi-Agent Verifikations-Ledger (Stand 08.11.2026)**: Audit aller drei Rust-Workspaces, Anti-FP Gate 8-Regel-Validierung und Schnittstellen-Matrix.
> 7. **[docs/graph docs und chainszugänge immer prüfen/COMPLETE_CRATES_PARALLAX_PYTH_AND_PIPELINE_DEBUG_PLAN.md](file:///C:/Users/User/Desktop/Shadow1/docs/graph%20docs%20und%20chainszug%C3%A4nge%20immer%20pr%C3%BCfen/COMPLETE_CRATES_PARALLAX_PYTH_AND_PIPELINE_DEBUG_PLAN.md)**: **Parallax, Pyth Hermes & Pipeline Debugging**: Zeile-für-Zeile Code-Audits für `parallax_fork.rs`, `vm_execution_bridge.rs`, Ports `:9002` (Checkpoint `339738000`) und `:9005` (`341905794`), 2.0 GB Checkpoint-Struktur und Tonic gRPC-Kanalverdrahtung.
> 8. **[docs/graph docs und chainszugänge immer prüfen/FINAL_10_FRAMEWORK_CLOUD_GRAPH_AND_VM_VERIFICATION_REPORT.md](file:///C:/Users/User/Desktop/Shadow1/docs/graph%20docs%20und%20chainszug%C3%A4nge%20immer%20pr%C3%BCfen/FINAL_10_FRAMEWORK_CLOUD_GRAPH_AND_VM_VERIFICATION_REPORT.md)**: **End-to-End Verifikation aller 10 Frameworks & Master-VM**: Verifizierter Status aller Dienste auf `34.107.93.237` (Ports `:9000`, `:9002`, `:9005`, `:7687`, `:9090`, `:9101`, `:18789`), 5 Flashloan-Venues und SMT-Racer-Statistiken (38.644 Races, 28.905 SAT Witnesses).
> 9. **[docs/graph docs und chainszugänge immer prüfen/report_graphs_spanner_pipelines.md](file:///C:/Users/User/Desktop/Shadow1/docs/graph%20docs%20und%20chainszug%C3%A4nge%20immer%20pr%C3%BCfen/report_graphs_spanner_pipelines.md)**: **Cloud Spanner Graph DDL & BigQuery AI TVFs**: Vollständige DDL für Spanner Property Graph (`MovyAuditGraph`) und 6 BigQuery TVFs (`tvf_detect_cyclic_exploit_chains`, `tvf_multi_hop_flash_loan_paths` etc.).
> 10. **[docs/graph docs und chainszugänge immer prüfen/move_verification_architecture_infographic.html](file:///C:/Users/User/Desktop/Shadow1/docs/graph%20docs%20und%20chainszug%C3%A4nge%20immer%20pr%C3%BCfen/move_verification_architecture_infographic.html)**: **Interaktive Architektur-Infografik**: Visuelles Diagramm aller Pipelines, 4D-Trichters, Sophia III POMDP und Kùzu CSR Traversals.
> 11. **[31_ALL_56_VERIFIED_FINDINGS_COMPREHENSIVE_CATALOG.md](file:///C:/Users/User/Desktop/Shadow1/docs/31_ALL_56_VERIFIED_FINDINGS_COMPREHENSIVE_CATALOG.md)**: **Kanonischer Gesamtkatalog aller 56 Zero-Days ($1.850.386.550,50 USD TVL)**: Lückenlose Gesamtdokumentation von JOB-TRUE-001 bis JOB-TRUE-048 sowie der Kaskaden-Triplets mit Move-Bytecode-Referenzen und Z3 SMT-Modellen.
> 12. **[20_ALL_16_VERIFIED_FINDINGS_AND_ZERO_DAYS_CATALOG.md](file:///C:/Users/User/Desktop/Shadow1/docs/20_ALL_16_VERIFIED_FINDINGS_AND_ZERO_DAYS_CATALOG.md)**: **Katalog der 16 Kern-Befunde**: Mathematische Root-Causes, formale Spezifikationen und Gegenbeispiele.

---

## 3. Maschinenlesbarer Modul- & Worktree-Index

Der gesamte Projektzustand (Dateipfade, Rollen, Sprachen, Implementierungsstatus `DONE`/`PARTIAL`/`PLANNED` und Datenfluss-Ziele) ist direkt in folgender JSON-Datei erfasst:
- [WORKTREE_INDEX.json](file:///C:/Users/User/Desktop/Shadow1/WORKTREE_INDEX.json) *(Automatischer AST- & Abhängigkeitsbaum)*
- [UNIVERSAL_SWARM_REGISTRY.json](file:///C:/Users/User/Desktop/Shadow1/UNIVERSAL_SWARM_REGISTRY.json) *(Swarm-Rollen, Tool-Bindings und MCP-Server-Zuweisungen)*

---

## 4. Architektur- & Detail-Spezifikationen (Master-Dokumententabelle)

| Dokument | Kerninhalt & Relevanz | Primäre Zielgruppe |
| :--- | :--- | :--- |
| **[00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md](file:///C:/Users/User/Desktop/Shadow1/docs/00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md)** | **Master-Synthese (Plan v8.2)**: Teil-für-Teil-Vergleich, Movy v0.0.4 Sovereign Core vs. Belobog, Bayes Gate B ($93{,}46\%$), $441{,}98	imes$ Amplifikation, 4D-Suchraum ($737.280 	o 1.868$), KùzuDB v0.11.3 Multi-Hop ($180{,}5	imes$) und Pyth Hermes 4-Step Pull. | Alle KIs, Lead Architect, Rust Core, Verifier |
| **[00-MASTER-ARCHITECTURE-PLAN.md](file:///C:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md)** | **Master-Architekturplan (v8.2)**: Vollständige Synthese Sektionen 1–27 inkl. 4-Phasen-Master-Plan, 20 Movy Crates, 8 Frameworks, 4D MAP-Elites und Closed-Loop Kognition. | Alle KIs, Architekten, System Engineers |
| **[09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md](file:///C:/Users/User/Desktop/Shadow1/docs/09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md)** | **Crate-Vollspezifikation**: Alle 20 Movy Crates, 7 Adapter-Crates (`crates_movy_adapted/`), 16 Shadow Crates (`Shadow1/crates/`) und 22 Controller-Module. | Rust Core Engineers, Formal Prover |
| **[10_DOMAENENWISSEN_SILAEREN_BUCKETS_COGNEE_KUZU_SOPHIA3_NEO4J_BQ_SPANNER_LOOP.md](file:///C:/Users/User/Desktop/Shadow1/docs/10_DOMAENENWISSEN_SILAEREN_BUCKETS_COGNEE_KUZU_SOPHIA3_NEO4J_BQ_SPANNER_LOOP.md)** | **Kognitions-Loop**: 75 Domänenmuster (`DOM-001`..`DOM-075`), BigQuery AI 6 TVFs, Spanner Graph, Kùzu L2, Cognee 4D, Sophia III Persistent-POMDP. | AI Researchers, Graph Engineers, Skeptic |
| **[70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md](file:///C:/Users/User/Desktop/Shadow1/docs/70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md)** | **VM-Forensik & 10-Framework-Matrix**: Live-Prozesse auf `34.107.93.237`, Crash-Triage, Scallop/NAVI Live-Analysen, Pyth 4-Step Pull, Mainnet Shared-Object Matrix. | DevOps, Formal Verifier, VM Operator |
| **[23_LIVE_MULTI_AGENT_EXECUTION_AND_VERIFICATION_LEDGER.md](file:///C:/Users/User/Desktop/Shadow1/docs/23_LIVE_MULTI_AGENT_EXECUTION_AND_VERIFICATION_LEDGER.md)** | **Live Verifikations-Ledger**: Unabhängiges Audit aller 3 Rust-Workspaces (59/59 Green Tests), Anti-FP 8-Regel-Validierung, Target-Isolation-Gate. | Lead Architect, Verifier, Auditor |
| **[COMPLETE_CRATES_PARALLAX_PYTH_AND_PIPELINE_DEBUG_PLAN.md](file:///C:/Users/User/Desktop/Shadow1/docs/graph%20docs%20und%20chainszug%C3%A4nge%20immer%20pr%C3%BCfen/COMPLETE_CRATES_PARALLAX_PYTH_AND_PIPELINE_DEBUG_PLAN.md)** | **Tiefenprüfplan Parallax, Pyth & Pipeline**: Korrektur von gRPC-Hostnamen, Ports `:9002`/`:9005`, Checkpoints `339738000`/`341905794`, 2.0 GB Checkpoint. | Rust Core, Pipeline Engineer |
| **[FINAL_10_FRAMEWORK_CLOUD_GRAPH_AND_VM_VERIFICATION_REPORT.md](file:///C:/Users/User/Desktop/Shadow1/docs/graph%20docs%20und%20chainszug%C3%A4nge%20immer%20pr%C3%BCfen/FINAL_10_FRAMEWORK_CLOUD_GRAPH_AND_VM_VERIFICATION_REPORT.md)** | **End-to-End Verifikationsbericht**: Live-Netzwerk-Ports (`:9000`, `:9002`, `:9005`, `:7687`, `:9090`, `:9101`, `:18789`), SMT Racer Witnesses, 5 Flash-Venues. | Security Researchers, Cloud Operator |
| **[report_graphs_spanner_pipelines.md](file:///C:/Users/User/Desktop/Shadow1/docs/graph%20docs%20und%20chainszug%C3%A4nge%20immer%20pr%C3%BCfen/report_graphs_spanner_pipelines.md)** | **Spanner & BigQuery TVFs**: Graph DDL für Spanner `MovyAuditGraph` und 6 BigQuery TVFs für Pfad- und Zyklen-Suche. | Database Architects, Graph Engineers |
| **[move_verification_architecture_infographic.html](file:///C:/Users/User/Desktop/Shadow1/docs/graph%20docs%20und%20chainszug%C3%A4nge%20immer%20pr%C3%BCfen/move_verification_architecture_infographic.html)** | **Architektur-Infografik**: Visuelles Diagramm aller Pipelines, 4D-Trichters, Sophia III POMDP und Kùzu CSR Traversals. | Front-End, Alle KIs, Stakeholder |
| **[31_ALL_56_VERIFIED_FINDINGS_COMPREHENSIVE_CATALOG.md](file:///C:/Users/User/Desktop/Shadow1/docs/31_ALL_56_VERIFIED_FINDINGS_COMPREHENSIVE_CATALOG.md)** | **Kanonischer Gesamtkatalog (56 Zero-Days, $1.850.386.550,50 USD TVL)**: JOB-TRUE-001 bis JOB-TRUE-048 sowie Kaskaden-Triplets. | Alle KIs, Bounty Reviewers, Auditoren |
| **[30_COMPREHENSIVE_EXPANDED_ZERO_DAYS_AND_VM_PERFORMANCE_AUDIT.md](file:///C:/Users/User/Desktop/Shadow1/docs/30_COMPREHENSIVE_EXPANDED_ZERO_DAYS_AND_VM_PERFORMANCE_AUDIT.md)** | **VM-Performance- & 56-Zero-Days Audit**: 4 neue Befunde in DeepBook Predict & Scallop Lending, Hardware-Auditierung aller Knoten. | DevOps, Lead Architect |
| **[20_ALL_16_VERIFIED_FINDINGS_AND_ZERO_DAYS_CATALOG.md](file:///C:/Users/User/Desktop/Shadow1/docs/20_ALL_16_VERIFIED_FINDINGS_AND_ZERO_DAYS_CATALOG.md)** | **16 Verifizierte Befunde & Zero-Days**: Root-Causes, Move-Bytecode-Referenzen, Z3 SMT Witnesses. | Security Researchers, Formal Prover |
| **[06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md](file:///C:/Users/User/Desktop/Shadow1/docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md)** | **Kanonisches Spezifikationsdokument**: PropertySpec IR, 4-Artefakt-Compiler, 6 Kartografieschichten, MMODE mit MAP-Elites, Markov-Kette. | Architekten, Rust Core Engineers |
| **[03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md](file:///C:/Users/User/Desktop/Shadow1/docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md)** | **Reale Vulnerability-Datenbanken**: Reale Exploits (Cetus $223M, Nemo $2M, NAVI Prime), 30 Defektklassen, 6 Touch Channels, Triplet-Matrix. | Security Researchers, Bandit Optimizer |

---

## 5. Quellcode- & Modul-Verzeichnis

Das System gliedert sich in **drei hochoptimierte Rust-Workspaces** sowie die **20 nativen Movy v0.0.4 Crates**:

### 5.1 Root Cargo Workspace (`Shadow1/Cargo.toml`, 16 spezialisierte Crates in `crates/`)
1. **`crates/domain`**: Typdefinitionen der 75 Domänenmuster (`DOM-001`..`DOM-075`), 30 Defektklassen ($A_1 \dots F_5$) und Sui-Core Primitiven.
2. **`crates/campaign-controller`**: Zustandsmaschine, globale Kampagnen-Phasensteuerung, LCOV-Coverage-Merging und Stop-Bedingungen.
3. **`crates/capability-registry`**: Health-Checks, Tool-Fähigkeitsprofile und Verfolgung von `AdminCap`, `TreasuryCap`, `UpgradeCap`.
4. **`crates/scheduler`**: Priorisierte Task-Queue mit Discounted-UCB1 ($\gamma=0{,}95, \epsilon=0{,}15$), Drift-Index $I_	ext{drift}$ und `GateDCircuitBreaker`.
5. **`crates/graph-model`**: Typisiertes Schema für Protocol Graph (13 Knotentypen) und Execution Graph (11 Knotentypen).
6. **`crates/graph-store`**: L1 In-Memory Graph-Cache, KùzuDB Embedded C-FFI, 8 kanonische Datalog-Kantentypen und Cloud-Sync.
7. **`crates/graph-projection`**: Ultra-kompakte Bitvektor-Graphprojektion für Zero-Latency 3-Tier Filterung ($4.060 	o 796$).
8. **`crates/property-model`**: `PropertySpec`-Definition (10 Pflichtfelder), JSON-Schema und Invarianten-Validatoren.
9. **`crates/property-backends`**: 4-Artefakt-Compiler und `execute_cascade_movy_sovereign` (`vm_cascade.rs`) für die 3-Phasen-Kaskade.
10. **`crates/search-planner`**: 3-Stufen-Gating für Wissensabfragen, 4D-Hyperraum Pfadfinder und MAP-Elites (200 Nischen).
11. **`crates/context-builder`**: Konstruktion minimaler Token-Pakete (`MinimalAiContextPacket`) für Vertex AI Context Caching.
12. **`crates/model-router`**: Selektives Aufgabenrouting an Gemini 4 Argon (`pro`), Gemini Flash (`flash`) und lokale SMT-Solver.
13. **`crates/evidence-store`**: Rkyv/Postcard serialisierte unveränderliche Belege mit Blake3-Provenance und Zero-Copy Mapping.
14. **`crates/validators`**: 8-Regel Anti-FP Gate (inkl. Rule 8 `balance::join` Guard) und Bayesian Two-Witness Gate B ($93{,}46\%$).
15. **`crates/replay`**: PARALLAX Replay Engine für Port `:9002` (Checkpoint `339738000`) und `:9005` (`341905794`).
16. **`crates/observability`**: OpenTelemetry OTLP Exporter nach Google Managed Prometheus (`telemetry.googleapis.com:443`).

### 5.2 Movy Adapted Workspace (`Shadow1/crates_movy_adapted/`, 7 spezialisierte Adapter-Crates)
1. **`movy_adapter_dof`**: Rekursiver Dynamic Object Field (DOF) Harvester für hierarchische `Table`-, `Bag`- und `ObjectTable`-Strukturen.
2. **`movy_adapter_flash`**: Multi-Hop Flashloan Superposition über 5 Mainnet-Venues (Cetus, NAVI, Scallop, DeepBook v3, Suilend).
3. **`movy_adapter_graph`**: Graph-Exporter für KùzuDB L2 und Neo4j L3; mappt Move-Bytecode-Beziehungen direkt in CPG-Kanten (`W1`..`W10`).
4. **`movy_adapter_oracles`**: Maßgeschneiderte High-Level Invarianten für Sui DeFi (K-Wert Erhaltung, CDP Collateral Ratio, Share Dilution Bounds).
5. **`movy_adapter_orchestrator`**: Verwaltet parallele Movy-Instanzen auf `/dev/shm`, verteilt Seeds und rebalanciert CPU-Cores dynamisch.
6. **`movy_adapter_sequence`**: Synthetisiert komplexe PTB-Payloads inkl. des deterministischen 4-Stufen Pyth Hermes Pull-Oracle Präfix.
7. **`movy_adapter_smt`**: Brücke zum Dual-Solver SMT-Racer (`Z3 4.11.2` vs. `cvc5 1.4.2`) zur simultanen Pfadinvertierung.

### 5.3 Rust Controller Workspace (`Shadow1/rust_controller/src/`, 22 Produktions-Module)
1. **`main.rs`**: CLI-Einstiegspunkt, Tokio-Runtime Initialisierung und Signal-Handling.
2. **`lib.rs`**: Zentrale Modul-Deklarationen und globale Typ-Exporte.
3. **`property_spec.rs`**: `PropertySpec` IR und 7-Artefakt-Compiler (`movy_autonomous_oracle_code`, `movy_cartesian_cli_matrix`, `smtlib2_qf_bv256_theorem`, `sui_prover_msl_spec`, `certora_cvlm_rule`, `move_regression_test`, `parallax_replay_payload`) mit Schweige-Verbot.
4. **`dual_graph.rs`**: Dual-Graph-Engine (`Protocol Graph` vs. `Execution Graph`) mit Upgrade-Delta `STALE`-Kaskade und Self-Sorting Cypher Feedback.
5. **`accumulation_engine.rs`**: Berechnet 256-Bit Micro-Drains ($\Delta_{	ext{accum}}$) über 5 Zeitfenster ($\Delta t_1 \dots \Delta t_5$) und 6 verdeckte Angriffsmuster.
6. **`result_schema.rs`**: `NormalizedExecutionResult` und das 8-Regel Anti-False-Positive Gate (`explain_gate_verdict`).
7. **`validation_gate.rs`**: 5-Stufen-Falsifikationsgate und Bayesian Two-Witness Kalibrierung ($p_0=15\% 	o 93{,}46\%$).
8. **`scheduler_mmode.rs`**: Discounted-UCB1 Bandit ($\gamma=0{,}95$), 5D MAP-Elites Pareto-Archiv und 9-Zustands-Markov-Maschine ($S_0 \dots S_8$).
9. **`search_planner.rs`**: 3-Stufen-Graphfilter ($4.060 	o 796$), 6 Zustandskanäle und `MinimalAiContextPacket`.
10. **`trigger_engine.rs`**: Alle 10 deterministischen Trigger-Klassen ohne LLM-Aufruf.
11. **`storage_router.rs`**: Routet Schreiboperationen atomar nach KùzuDB, Neo4j, Cloud Spanner, BigQuery und Sophia III.
12. **`vm_execution_bridge.rs`**: Prozess-, Docker- und SSH-Treiber für die Master-VM und Cloud-Worker.
13. **`belobog_runner.rs`**: Legacy-Runner (deaktiviert für Fuzzing, dient nur noch für Seed-Corpus-Readouts).
14. **`framework_adapters.rs`**: Framework-Adapter inkl. `build_movy_autonomous_cli_args` und `verified_mainnet_shared_objects`.
15. **`prover_smt.rs`**: Koordiniert `sui-prover`, Boogie 3.5.8 und das parallele SMT-Racing von `Z3 4.11.2` und `cvc5 1.4.2`.
16. **`cloud_sync.rs`**: Telemetrie- und Cloud-Synchronisator nach BigQuery AI, Cloud Spanner und GCS.
17. **`cluster_coordinator.rs`**: Multi-VM Task-Verteilung, Worker-Rebalancing und Health-Monitoring.
18. **`parallax_fork.rs`**: Sui Local Fork & Checkpoint Replayer für Ports `:9002` und `:9005`.
19. **`multi_protocol_aggregator.rs`**: Cross-Protocol-Kompositionslogik (`Pyth -> NAVI -> Scallop -> Bucket -> Cetus -> Pyth`) mit $441{,}98	imes$ Amplifikation.
20. **`generated_invariants.rs`**: Auto-synthetisierte kanonische Invarianten für alle 20 verifizierten Befunde.
21. **`monitor.rs`**: Nativer Prometheus-Metrik-Export (`:9090`/`:9101`) und LCOV-Tracking.
22. **`validation_gate.rs`**: Bayesianische Gate-B-Zertifizierung und Falsifikations-Pipelines.

### 5.4 Sovereign Movy v0.0.4 Core (`upstream_frameworks/movy/crates/`, 20 native Crates)
1. **`movy`**: Top-Level Binary & CLI Dispatcher (`sui fuzz`, `sui test`, `sui static-analysis`, `sui trace-tx`, `sui replay-seed`, `analysis export-repo-info`).
2. **`movy-fuzz`**: Concolic Fuzzing Core, LibAFL Integration, Sequence- & Arg-Mutators, 7 native Invarianten-Oracles.
3. **`movy-replay`**: Deterministische Re-Execution von Crash-/Queue-Seeds mit `TreeTracer` und `env.bin`.
4. **`movy-sui`**: Sui Testing- & Execution-Environment, MoveVM-Adapter für Gas, Dynamic Fields und Object-Resolution.
5. **`movy-analysis`**: Kùzu / Knowdit SQLite Exporter (`export_call_graph.rs`, `export_package_structure.rs`, `type_graph.rs`).
6. **`movy-static-analysis`**: Bytecode-Disassembler, Basic-Block-Slicer und Unchecked-Return Erkennung.
7. **`movy-types`**: Bit-genaue Repräsentationen für Sui Move Typen, ABI, Bytecode und Test-Reports.
8. **`movy-ast`**: Move Abstract Syntax Tree Parser und Formatierer.
9. **`movy-oracle`**: Definiert das `SuiGeneralOracle`-Trait und native Abbruch-Erkennung via `TypedBugOracle`.
10. **`movy-execution`**: MoveVM Bare-Metal Interpreter mit In-Memory Package Resolving.
11. **`movy-coverage`**: Lock-free 64-KiB Shared-Memory LCOV Bitmaps (`MaxMapPow2Feedback`).
12. **`movy-trace`**: Opcode-Level Execution Tree Tracer (`TreeTracer`).
13. **`movy-concolic`**: Symbolische Constraint-Extraktion und Pfad-Tracking.
14. **`movy-smt`**: Vendored Z3 C-Bindings für Bitvektor-Inversion.
15. **`movy-clones`**: AST-basierte Code-Klon- und Duplikaterkennung.
16. **`movy-framework`**: Core Move Framework Abstraktionen und Interface-Definitionen.
17. **`movy-config`**: Konfigurations-Parser für Fuzzer-, Profiler- und Solver-Optionen.
18. **`movy-utils`**: Hilfsfunktionen für Hashing (Blake3/SHA3), File I/O und Temp-Verzeichnisse.
19. **`movy-logger`**: Strukturierter Logger mit LCOV-Tracing und JSON-Event-Streams.
20. **`movy-macro`**: Prozedurale Makros für automatische Oracle- und Hook-Generierung.

---

## 6. Arbeitsabläufe für Agenten (Operational Runbooks: Die 4 Phasen)

```mermaid
flowchart TD
    subgraph Phase1 ["Phase 1: Live Diagnostic & Telemetry"]
        P1_VM["Master-VM 34.107.93.237
12 vCPU / 96 GiB RAM / 60 GiB /dev/shm"]
        P1_Kill["Belobog-Fuzzer stoppen
(Zero-Belobog)"]
        P1_Ports["Ports prüfen:
:9000, :9002, :9005, :7687, :9090, :9101"]
        P1_Ingest["Pyth Hermes & Sui gRPC
Ingestion aktiv"]
        P1_VM --> P1_Kill --> P1_Ports --> P1_Ingest
    end

    subgraph Phase2 ["Phase 2: Unit-Test & Debug Phase"]
        P2_Rust["59/59 Rust Unit-Tests
(100% Green across 3 Workspaces)"]
        P2_Py["Python Test-Suite
(adk_canonical_pipeline, property_spec)"]
        P2_Fallback["GitHub / arXiv / Web Fallback Search
(Automatischer Wissensabgleich)"]
        P2_Rust --> P2_Py --> P2_Fallback
    end

    subgraph Phase3 ["Phase 3: Closed-Loop Production Execution"]
        P3_Cog1["Cognitive 1: Domain Recall
(Spanner, BQ AI, 796 CPG-Ziele)"]
        P3_Cog2["Cognitive 2: Invarianten-Synthese
(PropertySpec 7 Artefakte + Pyth Präfix)"]
        P3_Exec["Exec: Parallele Concolic Movy
(20-100 Worker auf /dev/shm, Kùzu 180.5x)"]
        P3_Cog3["Cognitive 3: Reflexion & Gate B
(Bayes 93,46% + Anti-FP 1-8 + Reverse-ETL)"]
        P3_Cog1 --> P3_Cog2 --> P3_Exec --> P3_Cog3
        P3_Cog3 -.->|"Parameter-Feedback"| P3_Cog1
    end

    subgraph Phase4 ["Phase 4: Direct Movy PTB PoC Validation"]
        P4_FuzzOne["movy sui fuzz-one --trace
(Deterministische Reproduktion)"]
        P4_Replay["movy sui replay-seed --trace
(Zweitzeugen-Beweis)"]
        P4_GateC["Gate C: Fork Replay auf :9002/:9005
(Netto-Ertrag > $100 -> Bounty Report)"]
        P4_FuzzOne --> P4_Replay --> P4_GateC
    end

    Phase1 --> Phase2 --> Phase3 --> Phase4
```

### Phase 1: Live Diagnostic & Telemetry Phase
1. Überprüfe CPU, RAM, Network und Shared Memory auf Master-VM `34.107.93.237`:
   - Mindestens 60 GiB `/dev/shm` und 80 GiB freies RAM verfügbar.
2. Stoppe alle veralteten Belobog-Fuzzer-Prozesse (`pkill -9 belobog`); stelle sicher, dass keine 44 GB unrotierten Textlogs mehr generiert werden.
3. Prüfe Listening-Status aller Ports: `:9000` (RPC-Shim), `:9002` (Baseline gRPC Checkpoint `339738000`), `:9005` (Latest gRPC Checkpoint `341905794`), `:7687` (Neo4j L3), `:9090`/`:9101` (Prometheus/Exporter), `:18789` (OpenClaw Gateway).

### Phase 2: Unit-Test & Debug Phase
1. Verifiziere alle 3 Rust-Workspaces über `cargo test`:
   - Root Workspace: `cargo test --manifest-path Shadow1/Cargo.toml` (20 passed).
   - Adapted Workspace: `cargo test --manifest-path Shadow1/crates_movy_adapted/Cargo.toml` (7 passed).
   - Controller Workspace: `cargo test --manifest-path Shadow1/rust_controller/Cargo.toml` (32 passed).
   - Gesamtergebnis: **59/59 Tests bestanden (100% Green)**.
2. Führe Python-Testsuite aus (`pytest tests/`).
3. Bei unbekannten Bibliotheks-Updates oder Move-Compiler-Versionen greift das Fallback-Suchprotokoll (GitHub, arXiv, Web-Suche).

### Phase 3: Closed-Loop Production Execution Phase
1. **Cognitive 1 (Domain Recall):** Extrahiere 796 CPG-Ziele aus Cloud Spanner (`MovyAuditGraph`), BigQuery AI (`shadow_asi_arch`) und Kùzu L2.
2. **Cognitive 2 (Invarianten-Synthese):** Kompiliere jede Mission mit `property_spec.rs` in die 7 kanonischen Artefakte inklusive Pyth Hermes 4-Step Pull-Präfix.
3. **Exec (Parallele Concolic Movy):** Starte 20 bis 100 Movy-Worker auf `/dev/shm/shadow/checkpoint_full` mit In-Process Kùzu CSR Traversals ($180{,}5	imes$ Speedup).
4. **Cognitive 3 (Gate B & Reflexion):** Validiere Funde gegen das 8-Regel Anti-FP Gate und Bayesian Gate B ($93{,}46\%$). Schreibe bestätigte Funde per Reverse-ETL nach Spanner, BigQuery, Sophia III und Neo4j.

### Phase 4: Direct Movy PTB PoC Validation Phase
1. Führe jeden Fund mit `movy sui fuzz-one --trace` und `movy sui replay-seed --trace` gegen den realen In-Memory Snapshot aus.
2. Führe das finale Replay auf Port `:9002` bzw. `:9005` (`PARALLAX / sui-fork-real`) durch.
3. Berechne den ökonomischen Netto-Ertrag ($E_	ext{anom} > \$100	ext{ USD}$ nach Gas und Protokoll-Gebühren) und generiere das fertige Immunefi/HackenProof Evidenz-Paket.

---

## 7. Aktueller Systemstatus (Stand 09.11.2026, Plan v8.2)

| Komponente / Subsystem | Umgebung & Host | Status | Verifizierte Metriken & Eigenschaften |
| :--- | :--- | :---: | :--- |
| **Movy Sovereign Core (20 Crates)** | Master-VM `34.107.93.237` | **AKTIV (SOVEREIGN)** | Pure HTTP/2 Tonic gRPC, In-Memory RocksCachedStore, Lock-free Bitmaps, 7 native Oracles, Subcommands `sui fuzz`, `sui test`, `analysis export-repo-info`. |
| **Belobog Fuzzer (4 Crates)** | Master-VM `34.107.93.237` | **STILLGELEGT (READ-ONLY)** | Zero-Belobog-Doktrin: Keine aktiven Fuzzer-Prozesse mehr. 38,11 Mrd. Instruktions-Seeds und DeepBook-Flash-Wrapper nach Movy migriert. |
| **8 Verifikations-Frameworks** | Master-VM & Cloud | **PRODUKTIV** | `sui-prover 1.5.3`, `Certora CVLM`, `Z3/cvc5 SMT Racer` (38.644 Races, 28.905 SAT Witnesses), `Revela`, `MoveScanner`, `Skry` (45 Regeln), `Knowdit`, `PARALLAX`. |
| **Root Workspace (`crates/`)** | Local PC & Worktree | **100% GREEN (20/20 Tests)** | 16 Crates kompiliert und getestet (`property-backends`, `scheduler`, `validators`, `replay`, `graph-store` mit 8 Datalog-Kanten etc.). |
| **Adapted Workspace (`crates_movy_adapted/`)**| Local PC & Worktree | **100% GREEN (7/7 Tests)** | Alle 7 Adapter-Crates aktiv (`movy_adapter_dof`, `movy_adapter_flash`, `movy_adapter_sequence` mit Pyth 4-Step Pull, etc.). |
| **Controller Workspace (`rust_controller/`)** | Local PC & Master-VM | **100% GREEN (32/32 Tests)** | 22 Produktions-Module aktiv (`main.rs`, `property_spec.rs`, `framework_adapters.rs`, `multi_protocol_aggregator.rs` 88 KB, etc.). |
| **KùzuDB Embedded L2 CPG** | Master-VM In-Process | **HOCHLEISTUNG** | v0.11.3 CSR-In-Process Spaltenspeicher; bis zu $180{,}5	imes$ schnellere Multi-Hop Traversals gegenüber Neo4j. |
| **Cloud Spanner (`shadow1`)** | GCP `europe-west3` | **ONLINE (READY)** | Property Graph DDL `MovyAuditGraph` mit Knoten `SpannerSeedPool`, `DomainSeedRegistry`, `MoveFunctionNode`. |
| **BigQuery AI (`shadow_asi_arch`)** | GCP `europe-west3` | **AKTIV (97 Tabellen)** | 6 Graph-TVFs (`tvf_detect_cyclic_exploit_chains` etc.), 405.312 Findings, 373.740 Eval Space, 44.837 Verified Invariants. |
| **Sophia III Episodic Memory** | Local PC & Master-VM | **AKTIV** | Persistent-POMDP SQLite (`asi_arch_memory.db`) spart 80–90% Reasoning-Schritte; MAP-Elites Pareto-Archiv. |
| **PARALLAX / `sui-fork-real`** | Master-VM Ports `:9002` / `:9005` | **LISTENING** | Pure HTTP/2 Tonic gRPC (`sui.rpc.v2`), Checkpoint `339738000` (Epoch 1296) und Checkpoint `341905794` (Epoch 1304). |
| **Prometheus & OTLP Telemetrie** | Master-VM Ports `:9090` / `:9101` | **STREAMING** | Live-Telemetrie an Google Managed Prometheus (`telemetry.googleapis.com:443`). |
| **OpenClaw Gateway** | Master-VM Port `:18789` | **LISTENING** | Lokales WebSocket-Gateway (`ws://127.0.0.1:18789`) für 24/7 Autonomie. |

---

*Für Detailfragen oder Modulerweiterungen: Konsultiere den [WORKTREE_INDEX.json](file:///C:/Users/User/Desktop/Shadow1/WORKTREE_INDEX.json), die Master-Synthese [00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md](file:///C:/Users/User/Desktop/Shadow1/docs/00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md) oder wende dich an den Lead-Architekten (Gemini 4 Argon).*
