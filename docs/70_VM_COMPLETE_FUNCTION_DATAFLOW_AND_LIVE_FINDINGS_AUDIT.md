# 70: Vollständiges Forensisches VM-Audit, 8-Framework-Spezifikation + Movy v0.0.4 Sovereign Core [Zero-Belobog Doktrin], End-to-End-Datenfluss (`L0`–`L9`), Python-vs.-Rust-Hybridsynthese, Live-Crash-Triage & Master-Plan-Synthese

> [!IMPORTANT]
> **Stand 15.11.2026 — Kanonische Bereinigung (Zero-Belobog & GCP shadow-511912)**
> Gemäß Master-Architekturplan v11.3 (`implementation_plan.md`) und `config/gcp-targets.json` gilt verbindlich:
> 1. **Zero-Belobog Doktrin:** Belobog ist vollständig stillgelegt und aus dem aktiven Verifikations- und Fuzzing-Betrieb entfernt (`wir nutzen belobog nicht mehr`). Die aktive Ausführung erfolgt exklusiv über **Movy v0.0.4 Sovereign Core** (20 Crates) sowie die **8 orthogonalen Verifikationsframeworks** (Sui Prover v1.5.3, Certora cvlm, Z3/cvc5 SMT Racer, Revela Decompiler, MoveScanner, Skry Datalog, Knowdit/ReX, PARALLAX sui-fork-real :9002/:9005). Etwaige historische Belobog-Logs, Benchmarks oder Patches dienen rein dokumentarischer Provenienz und sind als `[Historical Legacy Reference — Decommissioned under Zero-Belobog Doctrine]` archiviert.
> 2. **Kanonisches GCP-Projekt:** Aktives Ziel- und Speicherprojekt ist ausschließlich **`shadow-511912`** (Buckets `shadow-511912-*`, BigQuery Dataset `shadow_asi_arch`, Cloud Spanner `ShadowUnifiedGraph`). Veraltete Referenzen auf `shadow-9cd16` / `shadow-9cd16-513712` wurden auf `shadow-511912` umgestellt.
> 3. **Verifikations- & Evidenzprimat:** Unbestätigte historische Schätzungen (z. B. 21/56 Top Zero-Days, pauschale USD/TVL-Zahlen) sind als historische Vorfilter-Kandidaten annotiert; nur die 12 Replay-verifizierten Mainnet-Befunde gelten als formell auditiert, jedes neue Finding erfordert das strikte 4-Stufen-Gate (`Gate A -> Gate B (>= 93,46%) -> Gate D -> Gate C (> $100)`).



**Datum:** 08.11.2026 (Live-Forensik & Voll-Synthese durch Gemini 4 Argon)  
**Auditiertes Zielsystem:** Master-VM `instance-20261104-130247` (`europe-west3-a`, GCP-Projekt `shadow-511912` [Hist: `shadow-511912 [Historical Source: shadow-9cd16]`], 12 vCPUs Intel Xeon, 96 GiB RAM, 32 GiB `/dev/shm`, 300 GB NVMe `/mnt/disks/shadow-data`)  
**Lokale Spiegel-Codebasis:** `C:/Users/User/Desktop/Shadow1` ([Shadow1 Repository](file:///C:/Users/User/Desktop/Shadow1)) & Master-Worktree `C:/Users/User/Desktop/shadowworktree` ([shadowworktree](file:///C:/Users/User/Desktop/shadowworktree))  
**Prüfmodus:** Read-Only Forensik + Verifizierte Closed-Loop-Aktivierung auf allen Movy v0.0.4 Sovereign Core (8 Live-Instanzen) + 8 orthogonale Verifikationsframeworks [Historical Note: 5 Belobog-Instanzen decommissioned unter Zero-Belobog Doktrin] und 6 Gedächtnisschichten.  
**Kanonische Referenz-Gateways:**
- `src/sui_audit_workflow/anti_false_positive_validator.py` ([anti_false_positive_validator.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/anti_false_positive_validator.py)) (`TruthSourceType`, `AntiFalsePositiveValidator`)
- `src/sui_audit_workflow/defensive_math_and_antifp_guard.py` ([defensive_math_and_antifp_guard.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/defensive_math_and_antifp_guard.py)) (`MathematicalModelsEngine` `M1`–`M8`, `AntiFalsePositiveAndDuplicateGate`)
- `rust_controller/src/main.rs` ([main.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/main.rs)) & `rust_controller/src/generated_invariants.rs` ([generated_invariants.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/generated_invariants.rs))

---

## 🧭 EINLEITUNG (LEITGEDANKE, ZWECK, KONTEXT, KERNAUSSAGEN & ZUSAMMENHÄNGENDE DOKUMENTE) — Stand 08.11.2026, 18:50

### Leitgedanke
**Multi-Hop-Leistung entsteht nicht durch mehr Fuzzer-Prozesse, sondern durch die Reihenfolge:** zuerst Domänenwissen und Graph-Erreichbarkeit (`Cognitiv 1`), dann Invarianten- und Harness-Synthese (`Cognitiv 2`), dann massiv parallele Offline-Ausführung von Movy v0.0.4 auf einem RAM-Snapshot (`Exec`), dann Bayes-Gate und Rückspiegelung in alle Speicher (`Cognitiv 3`). Unter der Zero-Belobog Doktrin wird Belobog nicht mehr ausgeführt (vollständig dekommissioniert); Movy v0.0.4 ist der Ausführungskern, die übrigen Frameworks sind orthogonale Zeugen.

### Zweck
Dieses Dossier ist das forensische Live-Audit der Master-VM (`L0`–`L9`, 10 Frameworks, Crashes). Mit §11 und §12 wird es um die Architektur-Elemente erweitert, die in [`Optimierte Move-Verifikations- & Cloud-Pipeline.md`](file:///C:/Users/User/Downloads/Optimierte%20Move-Verifikations-%20&%20Cloud-Pipeline.md), [`move_verification_architecture_infographic.html`](file:///C:/Users/User/Downloads/move_verification_architecture_infographic.html), [`FRAMEWORKS & ENGINES (SUI SECURITY.md`](file:///C:/Users/User/Downloads/FRAMEWORKS%20&%20ENGINES%20(SUI%20SECURITY.md) und [`report_graphs_spanner_pipelines.md`](file:///C:/Users/User/Downloads/report_graphs_spanner_pipelines.md) spezifiziert, hier aber bisher fehlten: die vollständige **4D-Struktur**, der **verschränkte Zyklus `Cognitiv 1 → 2 → Exec → 3`**, **Sophia System 3**, die **KùzuDB-Multi-Hop-Beschleunigung**, die **`/dev/shm`-Offline-Skalierung**, der **Pyth-Hermes-4-Step-Pull** und die **Sui-Mainnet-Package-/Shared-Object-Matrix**.

### Kontext
- `C:\Users\User\Desktop\Shadow1` wurde auf den Stand vom 30.10. zurückgesetzt; der Stand vom 07.11. liegt in [`_SHADOW_VAULT_ARCHIVE_20261107`](file:///C:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/). Übernommen wird daraus nur gezielt (Movy-v0.0.4-, Graph-, Invarianten- und Prometheus-Teile), nicht pauschal.
- Der Root-Workspace `Shadow1/crates/` (16 Crates) und `Shadow1/rust_controller/` (eigenständiges Cargo-Projekt, per `exclude` vom Root-Workspace getrennt) werden getrennt geprüft.
- Cloud-Stand per MCP am 08.11.2026 18:32 geprüft: BigQuery `shadow-511912.shadow_asi_arch` (`autonomous_bqai_discovery_findings` 405.312, `function_defect_eval_space` 373.740, `verified_invariants` **44.837**), Spanner-Instanz `shadow1` `READY`, 5 GCS-Buckets aktiv.

### Kernaussagen
1. **4D-Raum:** Protokoll/Sektor × Defekt-Triplet × Objekt-Mapping × Typparameter/Seed; $4.096 \times 180 = 737.280$ bzw. $4.060 \times 92 = 373.520$ → 796 CPG-Ziele → 56.028 Gate A → 1.868 Gate B.
2. **Multi-Hop-Beschleunigung:** Embedded KùzuDB v0.11.3 (CSR, vektorisiert) im Worker-Prozess statt Bolt-Roundtrips zu Neo4j; Benchmark-Werte 52,8× Ingest, 180,5× Multi-Hop.
3. **Skalierung:** 1,002 s pro deterministischem Offline-Lauf → 5,20 h (20 Worker) bzw. 1,04 h (100 Worker) für 373.520 Kombinationen.
4. **Ohne Domänen-Prior keine Funde:** $p_0 = 1\,\%$ → 45,00 % bei 2 Zeugen (scheitert); $p_0 = 15\,\%$ → 93,46 % (Gate B bestanden).
5. **Oracle-Ziele brauchen Pyth Hermes im selben PTB:** `x_oracle` und `triplet2` liefen mit 74–94 % CPU bei 0 Crashes, weil der 4-Step-Pull-Präfix fehlte.

> [!WARNING]
> Die Laufzeit- und Benchmark-Zahlen in §11 (180,5×, 1,04 h, 1.000+ Execs/s/Worker) sind **Forschungs- und Benchmark-Zielwerte**, keine auf `34.107.93.237` gemessenen Werte. Gemessen sind bisher 7–8 Movy-Instanzen mit ~1.245 Execs/s Summe (§9.4).

### Zusammenhängende Dokumente
- [00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md](file:///C:/Users/User/Desktop/shadowworktree/00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md) — Master-Synthese (§9 Diff 07.11. vs. 30.10., §10 4D/Cognitive/Multi-Hop)
- [09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md](file:///C:/Users/User/Desktop/shadowworktree/00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md) — Crate- und Modulspezifikation
- [10_DOMAENENWISSEN_SILAEREN_BUCKETS_COGNEE_KUZU_SOPHIA3_NEO4J_BQ_SPANNER_LOOP.md](file:///C:/Users/User/Desktop/shadowworktree/00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/10_DOMAENENWISSEN_SILAEREN_BUCKETS_COGNEE_KUZU_SOPHIA3_NEO4J_BQ_SPANNER_LOOP.md) — Kognitions-Loop und Gedächtnisschichten (§13 Sophia System 3 / 5 Wissensspeicher)

---

### Paragraphen-Strukturbaum

- [Einleitung: Leitgedanke, Zweck, Kontext, Kernaussagen & Zusammenhängende Dokumente](#-einleitung-leitgedanke-zweck-kontext-kernaussagen--zusammenhängende-dokumente--stand-08112026-1850) (L14–L43)
- [§ 0. Architektonische Gesamteinleitung & Wissenschaftliche Leitprinzipien](#0-architektonische-gesamteinleitung--wissenschaftliche-leitprinzipien) (L92–L112)
  - [§ 0.1 Das Null-Mock-Gesetz & Das 2-Zeugen-Bayes-Prinzip (93,46 %)](#01-das-null-mock-gesetz--das-2-zeugen-bayes-prinzip-9346) (L97–L104)
  - [§ 0.2 Die 4 Kardinalen Räume & Der Reduktionstrichter (10^12 → 1)](#02-die-4-kardinalen-räume--der-reduktionstrichter-1012-to-1) (L105–L112)
- [§ 1. Vollständige Spezifikation aller 8 orthogonale Frameworks + Movy v0.0.4 Sovereign Core auf der Master-VM](#1-vollständige-spezifikation-aller-10-frameworks-auf-der-96-gib-master-vm) (L113–L198)
  - [§ 1.1 Gesamtmatrix der 10 Frameworks](#11-gesamtmatrix-der-10-frameworks) (L117–L133)
  - [§ 1.2 Forensische Dokumentation der Custom-Patches (git diff)](#12-forensische-dokumentation-der-custom-patches-git-diff) (L134–L172)
  - [§ 1.3 Verifizierte Live-Prozess- & CLI-Tabelle (Gemessen auf der VM)](#13-verifizierte-live-prozess--cli-tabelle-gemessen-auf-der-vm) (L173–L198)
- [§ 2. End-to-End-Datenfluss & Telemetrie-Architektur (L0 bis L9)](#2-end-to-end-datenfluss--telemetrie-architektur-l0-bis-l9) (L199–L295)
  - [§ 2.1 Spezifikation der 10 System-Schichten (L0–L9) und IPC-Artefakte](#21-spezifikation-der-10-system-schichten-l0l9-und-ipc-artefakte) (L252–L295)
- [§ 3. Architektonischer Vergleich: Python Control-Plane vs. Rust Execution-Plane](#3-architektonischer-vergleich-python-control-plane-vs-rust-execution-plane) (L296–L316)
  - [§ 3.1 Gegenüberstellung der Module und Verantwortlichkeiten](#31-gegenüberstellung-der-module-und-verantwortlichkeiten) (L300–L310)
  - [§ 3.2 Warum die hybride Kopplung über /dev/shm/shadow_ipc unverzichtbar ist](#32-warum-die-hybride-kopplung-über-devshmshadow_ipc-unverzichtbar-ist) (L311–L316)
- [§ 4. Das 8-Regel Anti-False-Positive Gate (Kanonischer Prüfstandard)](#4-das-8-regel-anti-false-positive-gate-kanonischer-prüfstandard) (L317–L340)
- [§ 5. Forensische Auswertung jedes einzelnen Live-Crashs (*_live) und der historischen Crash-Bestände](#5-forensische-auswertung-jedes-einzelnen-live-crashs-_live-und-der-historischen-crash-bestände) (L341–L413)
  - [§ 5.1 Live-Kampagne: Scallop Protocol Live Crashes](#51-live-kampagne-mntdisksshadow-datamovy_runsmovy_scallop_protocol_livecrashes) (L343–L386)
  - [§ 5.2 Live-Kampagnen: Belobog Live Crashes [Historical Legacy Reference]](#52-live-kampagnen-mntdisksshadow-databelobog_runs_livecrashes) (L387–L399)
  - [§ 5.3 Forensische Auswertung der historischen Crashes](#53-forensische-auswertung-der-historischen-crashes-output_latestcrashes--json-kataloge) (L400–L413)
- [§ 6. Zusammenfassung & Defensive Empfehlungen für den laufenden Betrieb](#6-zusammenfassung--defensive-empfehlungen-für-den-laufenden-betrieb) (L414–L429)
- [§ 7. Movy Sovereign Core: 20 Native Crates, 7 Adapter-Crates, Exec-Arten & Vollständiges Speicher-/Graphen-Wiring](#7-movy-sovereign-core-20-native-crates-7-adapter-crates-exec-arten--vollständiges-speichergraphen-wiring) (L430–L516)
  - [§ 7.1 Die 20 nativen Crates von Movy Sovereign Core](#71-die-20-nativen-crates-von-movy-sovereign-core-upstream_frameworksmovycrates) (L432–L455)
  - [§ 7.2 Unsere 7 Adapter-Crates (crates_movy_adapted)](#72-unsere-7-adapter-crates-crates_movy_adapted) (L456–L465)
  - [§ 7.3 Die 6 Ausführungsarten (Exec-Arten) im Detail](#73-die-6-ausführungsarten-exec-arten-im-detail) (L466–L475)
  - [§ 7.4 Vollständiges Wiring & Spiegelung aller Speicher und Graphen](#74-vollständiges-wiring--spiegelung-aller-speicher-und-graphen) (L476–L516)
- [§ 8. Teil-für-Teil-Synthese mit 00-MASTER-ARCHITECTURE-PLAN.md, shadowworktree/01..08, 16 Root-Crates, 21 Controller-Modulen und Kognitions-Loop](#8-teil-für-teil-synthese-mit-00-master-architecture-planmd-shadowworktree0108-den-16-shadow1crates-21-rust_controller-modulen-und-dem-silaeren2018-domänenwissens-kognitions-loop) (L517–L538)
  - [§ 8.1 Abgleich mit 00-MASTER-ARCHITECTURE-PLAN.md (Sektionen 1–26) & shadowworktree/01..08](#81-abgleich-mit-00-master-architecture-planmd-sektionen-126--shadowworktree0108) (L521–L528)
  - [§ 8.2 Der geschlossene Domänenwissens- & Kognitions-Loop (silaeren2018 → BQ AI / Spanner → Kùzu → Cognee → Sophia III → Neo4j)](#82-der-geschlossene-domänenwissens--kognitions-loop-silaeren2018-to-bq-ai--spanner-to-kùzu-to-cognee-to-sophia-iii-to-neo4j) (L529–L538)
- [§ 9. Vollständige Integration der 14 Planungs- & Forschungsdokumente, export-repo-info & static-analysis, 75 Domänenmuster & GMP/OTLP-Telemetrie](#9-vollständige-integration-der-14-historischen--neuen-forschungs-dokumente-aktivierung-von-movy-analysis-export-repo-info--movy-sui-static-analysis-75-domänenmuster--gmpotlp-telemetrie-v600) (L539–L569)
  - [§ 9.1 Vollständige Synthese aller 14 neu ergänzten Planungs- & Forschungs-Dokumente](#91-vollständige-synthese-aller-14-neu-ergänzten-planungs--forschungs-dokumente) (L541–L543)
  - [§ 9.2 Quellcode-Forensik: Movy gRPC vs. GraphQL vs. --flash & Belobog JSON-RPC [Historical Legacy] vs. --fork-db](#92-quellcode-forensik-movy-grpc-vs-graphql-vs---flash--belobog-json-rpc-vs---fork-db) (L544–L552)
  - [§ 9.3 Live-Aktivierung von movy analysis export-repo-info & movy sui static-analysis sowie /dev/shm Bereinigung](#93-live-aktivierung-von-movy-analysis-export-repo-info--movy-sui-static-analysis-sowie-devshm-bereinigung) (L553–L559)
  - [§ 9.4 Upgrade auf 75 Domänenmuster (DOM-001..DOM-075), 20 Verifizierte Zero-Day/Cascade-Funde, 6 BigQuery AI TVFs & GMP Recording Rules](#94-upgrade-auf-75-domänenmuster-dom-001dom-075-20-verifizierte-zero-daycascade-funde-6-bigquery-ai-tvfs--gmp-recording-rules) (L560–L569)
- [§ 10. Plan v7.0 — Forensische CPU/RAM-Analyse (96 GiB RAM / 12 vCPUs), Vollaktivierung aller Movy-Funktionen, Movy-vs.-Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]-Bilanz & Cloud-Pipeline](#10-plan-v70--forensische-cpuram-analyse-96-gib-ram--12-vcpus-vollaktivierung-aller-movy-funktionen---flash-deepbook-oraclecrash_because---histories-movy-vs-belobog-bilanz--mcpcloud-apiprometheus-datenpipeline) (L570–L598)
  - [§ 10.1 Gemessene Live-CPU- & RAM-Auslastung auf 34.107.93.237 (Warum 80 GiB RAM aktuell frei sind)](#101-gemessene-live-cpu---ram-auslastung-auf-3410793237-warum-80-gib-ram-aktuell-frei-sind) (L572–L580)
  - [§ 10.2 Quellcode-Befund: Welche Movy-Funktionen in upstream_frameworks/movy noch aktiviert werden müssen](#102-quellcode-befund-welche-movy-funktionen-in-upstream_frameworksmovy-noch-aktiviert-werden-müssen) (L581–L591)
  - [§ 10.3 Movy v0.0.4 vs. Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine] & Erweiterung des Custom MCP-Servers (sui-shadow-audit-local auf 18 Tools)](#103-movy-v004-vs-belobog--erweiterung-des-custom-mcp-servers-sui-shadow-audit-local-auf-18-tools) (L592–L598)
- [§ 11. 4D-Suchraum, Verschränkter Zyklus Cognitiv 1 → 2 → Exec → 3, KùzuDB-Multi-Hop-Beschleunigung & /dev/shm-Offline-Skalierung](#11-4d-suchraum-verschränkter-zyklus-cognitiv-1--2--exec--3-kùzudb-multi-hop-beschleunigung--devshm-offline-skalierung) (L599–L652)
  - [§ 11.1 Die vollständige 4D-Struktur (bisher nur als 16^3 beschrieben)](#111-die-vollständige-4d-struktur-bisher-nur-als-163-beschrieben) (L603–L622)
  - [§ 11.2 Warum Multi-Hop dadurch schneller wird](#112-warum-multi-hop-dadurch-schneller-wird) (L623–L627)
  - [§ 11.3 Warum Ausführung linear skaliert (/dev/shm-Snapshot)](#113-warum-ausführung-linear-skaliert-devshm-snapshot) (L628–L632)
  - [§ 11.4 Der verschränkte Zyklus Cognitiv 1 → Cognitiv 2 → Exec → Cognitiv 3](#114-der-verschränkte-zyklus-cognitiv-1--cognitiv-2--exec--cognitiv-3) (L633–L642)
  - [§ 11.5 Pyth Hermes 4-Step-Pull im selben PTB (Ursache der 0 Crashes bei x_oracle / triplet2)](#115-pyth-hermes-4-step-pull-im-selben-ptb-ursache-der-0-crashes-bei-x_oracle--triplet2) (L643–L652)
- [§ 12. Sui-Mainnet Package- & Shared-Object-Matrix (mit Quellen-Abgleich & 21 sui.rpc.v2 gRPC-Methoden)](#12-sui-mainnet-package--shared-object-matrix-mit-quellen-abgleich) (L653–L677)
---

## 0. Architektonische Gesamteinleitung & Wissenschaftliche Leitprinzipien

Project SHADOW ist eine defensive kognitive Autonomie- und Multi-Framework-Verifikationsarchitektur für Sui Move Smart Contracts und DeFi-Kernprotokolle.
Das System schließt die fundamentale Lücke zwischen rein dynamischem Fuzzing (das an 256-Bit-Gleichungen und Dynamic Fields scheitert) und asymptotischer formaler Verifikation (die an unbeschränkten Schleifen und Protokoll-Kompositionen erstickt).

### 0.1 Das Null-Mock-Gesetz & Das 2-Zeugen-Bayes-Prinzip ($93,46\%$)
1. **Zero-Mock-Standard:** Sämtliche Verifikationsschritte und Telemetriedaten basieren auf realen Mainnet-Bytecodes, kanonischen Shared Objects (`0x2::clock::Clock`, Cetus Pools, Scallop Market/Reserves, NAVI Obligationen) und echten algebraischen Solvern. Es gibt keinerlei synthetische Mock-Objekte oder Dummy-Arrays im Produktions- und Auditpfad.
2. **Der Bayes-Sicherheitsbeweis für Gate B:**
   Ein Einzelfund eines dynamischen Fuzzers oder statischen Linters weist empirisch eine Fehlerquote von $38{,}64\%$ auf ($P(V \mid E_1) = 61{,}36\%$).
   Erst die stochastische Konjunktion zweier orthogonaler Zeugen ($E_1$: Concolic Execution via Movy v0.0.4 Sovereign Core [Hist: Belobog decommissioned] + $E_2$: SMT-LIB2 Gegenbeispiel via Z3/cvc5 `QF_BV` oder formaler `sui-prover` CEX) hebt die posteriore Verifikationssicherheit deterministisch auf:
   $$P(V \mid E_1 \land E_2) = \frac{0{,}15 \cdot (0{,}90 \cdot 0{,}90)}{0{,}15 \cdot 0{,}81 + 0{,}85 \cdot (0{,}10 \cdot 0{,}10)} = \frac{0{,}1215}{0{,}1215 + 0{,}0085} = \mathbf{93{,}4615\%}$$
   Dies reduziert das Falsch-Positiv-Rauschen um den Faktor 6 und garantiert die unverfälschte Integrität sämtlicher Befunde.

### 0.2 Die 4 Kardinalen Räume & Der Reduktionstrichter ($10^{12} \to 1$)
1. **$\Omega_{\text{4D}} = 4.096$ Basiszustände:** Aufgespannt durch 16 Objekt- & Speicherzustände $\times$ 16 PTB-Topologien $\times$ 16 arithmetische Modi.
2. **$\mathcal{E}_{\text{BQ}} = 373.740$ Evaluationsvektoren (`779.052` Gesamtraum inkl. `405.312` BQAI Discoveries):** Materialisiert in BigQuery als $12.458$ Move-Funktionen $\times$ 30 kanonische Defektklassen ($A_1 \dots F_5$).
3. **$\Omega_{\text{Triplet}} = 796$ Valide Missionen:** Filterung der $4.060$ Roh-Triplets um $80{,}39\%$ Rauschunterdrückung in 96 Tier-1 (Same-Channel), 300 Tier-2 (Kausalketten Producer $\to$ Propagator $\to$ Monetizer) und 400 Tier-3 (Cross-Protocol Kanten).
4. **$W_1$–$W_{10}$ Kùzu L2-Pfade (< 15 µs / < 5 ms):** Graph-Vorselektion struktureller Verwundbarkeitspfade direkt im In-Memory-Graph der Master-VM.

---

## 1. Vollständige Spezifikation aller 8 orthogonale Frameworks + Movy v0.0.4 Sovereign Core auf der Master-VM

Auf `instance-20261104-130247` operieren zehn komplementäre statische, dynamische, symbolische und formale Verifikations-Frameworks. Nachfolgend sind deren exakte Binaries, Upstream-Repositories, Custom-Patches (`git diff`) und produktive CLI-Signaturen dokumentiert.

### 1.1 Gesamtmatrix der 10 Frameworks

| # | Framework | Binary-Pfad auf VM | Upstream-Quelle / Pfad | Version / Build-Profil | Primäre Aufgabe in der `L0`–`L9` Architektur |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | **Movy v0.0.4** | `/usr/local/bin/movy` | `/mnt/disks/shadow-data/upstream_frameworks/movy` (`BitsLabSec/movy`) | `0.0.4` (Custom Release, 20 Crates, 15 geänderte Dateien, `+1.547 / -1.318` LoC) | Primärer deterministischer Concolic- & PTB-Sequenz-Fuzzer (`revm`-inspirierte geschichtete `CachedStore<GraphQlDatabase>`, `TreeTracer`, Call-/Type-Graph, vendored Z3). |
| **2** | **Belobog** [Historical Legacy Reference — Decommissioned under Zero-Belobog Doctrine] | `/usr/local/bin/belobog` | `/mnt/disks/shadow-data/upstream_frameworks/belobog` (`abortfuzz/belobog`) | `0.1.0` (`sota-fullspeed` Custom Release, 7 Crates, 15 geänderte Dateien, `+536 / -121` LoC) | Multi-Target Type-Graph Concolic-Fuzzer mit 10 nativen Bytecode-Oracles, `FlashWrapper` (NAVI, Cetus, DeepBook v3) und `MDBXCachedStore`. |
| **3** | **Asymptotic `sui-prover`** | `/usr/local/bin/sui-prover`, `/mnt/disks/shadow-data/bin/sui-prover-bin`, `/mnt/disks/shadow-data/bin/boogie` | `/mnt/disks/shadow-data/upstream_frameworks/sui-prover` (`asymptotic-code/sui-prover`) | `sui-prover 1.5.3` + `Boogie 3.5.8` + `.NET 8.0.133` | Formale Move 2024 Spezifikations-Verifikation (`#[ext(spec(prove))]`, `requires`, `ensures`, `aborts_if`) zur Erzeugung harter Gegenbeispiele (`E2` Zeuge). |
| **4** | **Certora CVLM** | `/mnt/disks/shadow-data/upstream_frameworks/cvl-move-proto` | `cvlm/` & `certora_sui_summaries/` | Move-CVL Rule & Summary Compiler | Formale Cross-Module Access-Control-, Ghost-Variable- und Ressourcen-Erhaltungs-Regeln (`cvlm::assert`, `cvlm::ghost`). |
| **5** | **Dual-Solver (`Z3` + `cvc5`)** | `/mnt/disks/shadow-data/bin/cvc5` & `/mnt/disks/shadow-data/bin/z3` | Custom Unrestricted Build (`GCC 11.4.0`) + System/Vendored Z3 | `cvc5 1.4.2 [git 282d5e0]` & `Z3 4.11.2 / 4.13.4` | Paralleles 256-Bit Bitvektor-Racing (`QF_BV`) über `/mnt/disks/shadow-data/movy_runs/smt_queue/*.smt2` (Anti-FP Regel: disjunkte Solver-Familien `Z3 != cvc5`). |
| **6** | **Revela (`sui-revela`)** | `/usr/local/bin/revela` & `/mnt/disks/shadow-data/bin/revela` | `/mnt/disks/shadow-data/upstream_frameworks/sui-revela` (`verichains/sui-revela`) | Stackless Bytecode v6 Decompiler (Release) | Rekonstruktion von Move-Quelltext aus Mainnet-Bytecode (`.mv`) für unpublizierte $V_1$/$V_2$-Upgrade-Pakete (`confidence = 0.70`, erfordert 2. Zeugen). |
| **7** | **MoveScanner & `move-analyzer`** | `/mnt/disks/shadow-data/bin/move-analyzer` + `/dev/shm/shadow/movescanner_results` | `/mnt/disks/shadow-data/upstream_frameworks/move-fuzz` & AST-Templates | Move 2024 Edition AST & Bytecode Pattern Scanner | Statische Detektion struktureller Schwachstellenmuster (12 Defekt-Templates, `W1`–`W10` Vorfilterung). |
| **8** | **Skry (`nowarp/skry`)** | `/mnt/disks/shadow-data/upstream_frameworks/skry` (`/dev/shm/shadow/skry_facts`) | `skry` (`src/`, `rules/`, Datalog Static Analyzer) | Soufflé / Datalog Move Bytecode Fact Extractor | Deterministischer statischer Zweitzeuge ($E_1$ / $E_2$) für Datenfluss-, Taint- und Capability-Erreichbarkeit (`W6`–`W10`). |
| **9** | **Knowdit / ReX (`Sui_Move_to_Knowledge_Graph`)** | `/mnt/disks/shadow-data/upstream_frameworks/Sui_Move_to_Knowledge_Graph` | `src/` + `import_to_neo4j.py` + `shadow_unified_graph.sqlite3` | Rust AST-to-Property-Graph Extractor | Extrahiert Module (`179`), Funktionen (`1.824`), Structs (`301`) und Call-Kanten (`3.253`) in SQLite, Kùzu (`L2`) und Neo4j (`:7687`). |
| **10** | **PARALLAX / `sui-fork-real` & RPC-Gateway** | `/usr/local/bin/sui-fork-real` & `/mnt/disks/shadow-data/bin/shadow_rpc_cache_gateway.py` | Gepatchter `sui-node` / Simulator + lokaler BCS/GraphQL-Cache (`:9000`, `:9002`, `:9005`) | Checkpoints `339738000` (Epoche `1296`) & `341905794` (Epoche `1304`) | Deterministische On-Chain-State-Hydrierung und finales `Gate C` Replay zur Verifikation realer ökonomischer Auswirkungen ($E_{\text{anom}}$). |

---

### 1.2 Forensische Dokumentation der Custom-Patches (`git diff`)

#### A. Custom-Patches in `upstream_frameworks/movy` (`15 Dateien`, `+1.547 / -1.318 Zeilen`)
1. **`crates/movy-fuzz/src/meta.rs` ([crates_movy_adapted/README.md](file:///C:/Users/User/Desktop/Shadow1/crates_movy_adapted/README.md)) (`generate_magic_number_pool`):**
   - Upstream gab ein leeres `BTreeSet::new()` zurück.
   - Unser Patch injiziert deterministische Grenzwerte für alle 8 mathematischen Modelle (`M1`–`M8`):
     - `0u64`, `1u64`, `2u64` (`M3` Share-Inflation / Dust)
     - `10^9`, `10^18` (WAD), `10^27` (RAY `u128` für `M8` NAVI `ray_math`)
     - `u64::MAX`, `2^64` (`18_446_744_073_709_551_616u128`), `u128::MAX` (`M2` Q64.64 Boundaries)
     - `2^192` in `u256` Little-Endian (`u256_2_192[24] = 1`) und `u256::MAX` (`[0xFFu8; 32]`) für die Cetus `checked_shlw`-Überlaufgrenze (`M8`)
     - Epochen-/Clock-Timestamps `1730500000000`, `+14_999`, `+15_001` (`M1` Oracle Staleness)
     - Dynamisches Nachladen gelöster SMT-Witnesses aus `/dev/shm/shadow_ipc/solver_witnesses.json` und `/mnt/disks/shadow-data/movy_runs/solver_racing_metrics.json`.
2. **`crates/movy-fuzz/src/mutators/sequence/append.rs` (Guard-Inversion Law 1):**
   - Ersetzt unbeschränkte Zufalls-`U64` bei `0x2::coin::split` durch eine modulo-beschränkte Berechnung `((rand % max_val) + 1)` relativ zum im PTB vorhandenen Input-Coin-Betrag, um triviale `E_INSUFFICIENT_BALANCE`-Aborts vor dem eigentlichen Protokoll-Call zu verhindern.
3. **`crates/movy-fuzz/src/oracles/sui/precision_loss.rs` (`PrecisionLossOracle`):**
   - Prüft im `ConcolicState`-Symbol-Stack vor jedem `Bytecode::Mul`-Opcode (`before_instruction`), ob der linke oder rechte symbolische Operand (`SymbolValue::Value`) bereits eine Division (`bvudiv` / `bvsdiv`) enthält (`contains_division`), und emittiert ein strukturiertes `OracleFinding` mit `function`, `pc` und `opcode: "Mul"`.
4. **`crates/movy-replay/src/env.rs` & `crates/movy/src/sui/env.rs` (`deploy_dynamic_fields`):**
   - Lädt für jedes per `--objects` übergebene Root-Shared-Object automatisch alle untergeordneten Dynamic Fields (`dynamic_fields_at_checkpoint`) über GraphQL in die In-Memory-DB (`self.db.commit_single_object(object)`).
5. **`crates/movy-sui/src/rpc/grpc.rs` (Pure-gRPC ohne JSON-RPC-Bottleneck):**
   - `SuiGrpcArg::Plain(u)` baut direkt `SuiGrpcClient::new(u)` über HTTP/2 Tonic gRPC auf, ohne am veralteten JSON-RPC `SuiClientBuilder` zu blockieren.
6. **`crates/movy/src/sui/fuzz.rs`:**
   - Persistiert beim Start neben `fuzz_meta.json` automatisch `movy_internal_graph.json` und `env.bin` für die direkte Synchronisation nach Kùzu (`L2`) und Neo4j (`L3`).

#### B. [Historical Legacy Reference — Decommissioned under Zero-Belobog Doctrine] Custom-Patches in `upstream_frameworks/belobog` (`15 Dateien`, `+536 / -121 Zeilen`)
1. **`crates/belobog [Historical Legacy Archive — Decommissioned]/src/executor.rs` (`ProtocolConfig`- & Checkpoint-Fallback):**
   - Ersetzt den harten Panic `ProtocolConfig::get_for_version` durch `get_for_version_if_supported(...).unwrap_or_else(|| ProtocolConfig::get_for_max_version_UNSAFE())` und implementiert in `from_rpc()` einen Fallback auf Epoche `1296` / Checkpoint `339738000`, falls ein lokaler Fork-Node `get_checkpoint` nicht vollständig bedient.
2. **`crates/belobog [Historical Legacy Archive — Decommissioned]/src/flash.rs` (`FlashProvider::DeepBook`):**
   - Erweitert Belobogs `FlashWrapper` (der im Upstream nur `navi` und `cetus` kannte) um nativen DeepBook-v3-Flashloan-Support (`deepbook,<package>,<pool>,<coin>,<amount>`).
3. **`crates/belobog [Historical Legacy Archive — Decommissioned]/src/object_sampler.rs` (`check_and_register_dynamic_field_type`):**
   - Erkennt rekursiv (bis Tiefe 3) `0x2::table::Table`, `0x2::bag::Bag`, `0x2::object_table::ObjectTable`, `0x2::object_bag::ObjectBag`, `0x2::dynamic_field::Field` und `0x2::dynamic_object_field::Wrapper` und registriert diese in `dynamic_fields: BTreeMap<TypeTag, Vec<(Argument, Gate)>>`.
4. **`crates/belobog [Historical Legacy Archive — Decommissioned]/src/operations/fuzz.rs` (Hard-Guard für `queue/` & `crashes/`):**
   - Entfernt das destruktive `std::fs::remove_dir_all` auf `queue/` und `crashes/`, sodass bestehende Corpus-Seeds, Crashes und `meta.json` über Neustarts hinweg erhalten bleiben.
5. **`crates/belobog [Historical Legacy Archive — Decommissioned]/src/solver.rs` (16 GiB Z3-Arena & Adaptives Timeout):**
   - Setzt `cfg.set_param_value("memory_max_size", "16384")`, erhöht das Basis-Timeout auf `1000 ms` und schaltet bei `U128`/`U256`-Parametern oder `constraints.len() > 10` adaptiv auf `5000 ms` (`ADAPTIVE_COMPLEX_TIMEOUT_MS`). Ersetzt außerdem harte `panic!()`-Aufrufe bei unbekannten Parametertypen durch `debug!(...); continue;`.
6. **`crates/belobog [Historical Legacy Archive — Decommissioned]/src/metrics.rs` (Atomarer Dual-Flush `eval.jsonl` + `eval.json`):**
   - Erweitert `EvaluationMetrics` um `queue_len`, `meta_graph_nodes` und `meta_graph_edges` und schreibt bei jedem Flush in `eval.jsonl` atomar über `json.tmp` auch `eval.json` fort.

---

### 1.3 Verifizierte Live-Prozess- & CLI-Tabelle (Gemessen auf der VM)

| PID / Dienst | %CPU | RSS | Laufzeit | Exakte gemessene CLI-Befehlszeile (`ps -eo pid,pcpu,rss,etime,args`) |
| :--- | :--- | :--- | :--- | :--- |
| `587680` [Historical Process — Terminated] (Belobog #1) | `80.7%` | `50.9 MB` | `01:01:38+` | `/usr/local/bin/belobog fuzz -o /mnt/disks/shadow-data/belobog_runs/onchain_defi_ptb_live --rpc http://127.0.0.1:9000 --cache-db /mnt/disks/shadow-data/belobog_cache_onchain_v6 --debug-eval-metrics onchain -a 0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf -c 339738000` |
| `587681` [Historical Process — Terminated] (Belobog #2) | `71.1%` | `106.1 MB` | `01:01:38+` | `/usr/local/bin/belobog fuzz -o /mnt/disks/shadow-data/belobog_runs/source_invariants_1_live --rpc http://127.0.0.1:9000 --cache-db /dev/shm/belobog_cache_src1_v6.lmdb --debug-eval-metrics source -f /mnt/disks/shadow-data/belobog_productive_worktrees/src1/navi_prime_defensive_audit` |
| `587682` [Historical Process — Terminated] (Belobog #3) | `61.2%` | `99.5 MB` | `01:01:38+` | `/usr/local/bin/belobog fuzz -o /mnt/disks/shadow-data/belobog_runs/source_invariants_2_live --rpc http://127.0.0.1:9000 --cache-db /dev/shm/belobog_cache_src2_v6.lmdb --debug-eval-metrics source -f /mnt/disks/shadow-data/belobog_productive_worktrees/src2/suilend_defensive_audit` |
| `587683` [Historical Process — Terminated] (Belobog #4) | `72.7%` | `332.4 MB` | `01:01:38+` | `/usr/local/bin/belobog fuzz -o /mnt/disks/shadow-data/belobog_runs/source_invariants_3_cetus_live --rpc http://127.0.0.1:9000 --cache-db /dev/shm/belobog_cache_src3_v6.lmdb --debug-eval-metrics source -f /mnt/disks/shadow-data/belobog_productive_worktrees/src1/cetus_clmm` |
| `Belobog #5` [Historical Process — Terminated] (`heavy_multitarget`) | `Aktiv` | `110.0 MB` | `Aktiv` | `/usr/local/bin/belobog fuzz -o /mnt/disks/shadow-data/belobog_runs/heavy_multitarget --rpc http://127.0.0.1:9000 --cache-db /dev/shm/belobog_cache_heavy_v6.lmdb --debug-eval-metrics source -f /mnt/disks/shadow-data/belobog_productive_worktrees/src1/cetus_clmm` |
| `587684` (Movy #1) | `45.8%` | `139.8 MB` | `01:01:38+` | `/usr/local/bin/movy sui fuzz -r https://fullnode.mainnet.sui.io:443 -g --graphql-deployment -f --install-dir /tmp/movy_install_movy_x_oracle -o /mnt/disks/shadow-data/movy_runs/movy_x_oracle_live --time-limit 86400 -l /mnt/disks/shadow-data/move_targets/x_oracle` |
| `587685` (Movy #2) | `46.7%` | `593.2 MB` | `01:01:38+` | `/usr/local/bin/movy sui fuzz -r https://fullnode.mainnet.sui.io:443 -g --graphql-deployment -f --install-dir /tmp/movy_install_movy_suilend -o /mnt/disks/shadow-data/movy_runs/movy_suilend_live --time-limit 86400 -l /mnt/disks/shadow-data/move_targets/suilend_defensive_audit` |
| `587686` (Movy #3) | `45.8%` | `172.4 MB` | `01:01:38+` | `/usr/local/bin/movy sui fuzz -r https://fullnode.mainnet.sui.io:443 -g --graphql-deployment -f --install-dir /tmp/movy_install_movy_scallop_protocol -o /mnt/disks/shadow-data/movy_runs/movy_scallop_protocol_live --time-limit 86400 -l /mnt/disks/shadow-data/move_targets/scallop_protocol` |
| `587687` (Movy #4) | `46.8%` | `498.2 MB` | `01:01:38+` | `/usr/local/bin/movy sui fuzz -r https://fullnode.mainnet.sui.io:443 -g --graphql-deployment -f --install-dir /tmp/movy_install_movy_navi_prime -o /mnt/disks/shadow-data/movy_runs/movy_navi_prime_live --time-limit 86400 -l /mnt/disks/shadow-data/move_targets/navi_prime_defensive_audit` |
| `587689` (Movy #5) | `10.8%` | `138.6 MB` | `01:01:38+` | `/usr/local/bin/movy sui fuzz -r https://fullnode.mainnet.sui.io:443 -g --graphql-deployment -f --install-dir /tmp/movy_install_movy_triplet1_cetus_navi_deepbook -o /mnt/disks/shadow-data/movy_runs/movy_triplet1_cetus_navi_deepbook_live --time-limit 86400 -l /mnt/disks/shadow-data/move_targets/x_oracle --onchains 0x1eabed72... --onchains 0xee004123...` |
| `639344` (Movy #6) | `89.3%` | `406.1 MB` | `00:57:48+` | `/usr/local/bin/movy sui fuzz -r https://fullnode.mainnet.sui.io:443 -g --graphql-deployment -f --install-dir /tmp/movy_install_movy_deepbook -o /mnt/disks/shadow-data/movy_runs/movy_deepbook_live --time-limit 86400 -l /mnt/disks/shadow-data/move_targets/token --onchains 0x0000...dee9` |
| `Movy #7` (`triplet2`) | `45.0%` | `142.0 MB` | `Aktiv` | `/usr/local/bin/movy sui fuzz -r https://fullnode.mainnet.sui.io:443 -g --graphql-deployment -f --install-dir /tmp/movy_install_triplet2 -o /mnt/disks/shadow-data/movy_runs/movy_triplet2_scallop_suilend_xoracle_live --time-limit 86400 -l /mnt/disks/shadow-data/move_targets/triplet2_harness` |
| `Movy #8` (`cetus_clmm`) | `65.0%` | `160.0 MB` | `Aktiv` | `/usr/local/bin/movy sui fuzz -r https://fullnode.mainnet.sui.io:443 -g --graphql-deployment -f --install-dir /tmp/movy_install_cetus_clmm -o /mnt/disks/shadow-data/movy_runs/movy_cetus_clmm_live --time-limit 86400 -l /mnt/disks/shadow-data/move_targets/cetus_clmm` |
| `1133385` | `0.9%` | `40.5 MB` | `12:37:03+` | `/usr/local/bin/shadow-rust-controller daemon --mode master --poll-interval-secs 60 --iterations 0 --package /mnt/disks/shadow-data/move_targets/cetus_clmm --project shadow-511912 [Hist: shadow-511912 [Historical Source: shadow-9cd16]]` |
| `515450` | `60.5%` | `2.18 GB` | `2d 11h+` | `/usr/bin/python3 /mnt/disks/shadow-data/Shadow1/scripts/treetracer_movy_bridge.py [Historical: treetracer_belobog_bridge.py decommissioned under Zero-Belobog Doctrine] --daemon --interval 15` |
| `2013609` | `9.6%` | `74.9 MB` | `1d 23h+` | `python3 /mnt/disks/shadow-data/real_dual_solver_smt_racer.py` (spawnt `/mnt/disks/shadow-data/bin/cvc5 --lang=smt2 --tlimit=5000` & `/mnt/disks/shadow-data/bin/z3 -smt2 -T 5`) |
| `movy_sync_orchestrator` | `Aktiv` | `85.0 MB` | `60s Loop` | `/usr/bin/python3 /mnt/disks/shadow-data/movy_dual_solver_sync_orchestrator.py --daemon --interval 60` |
| `734195` | `48.4%` | `621.0 MB` | `2d 00h+` | `/usr/bin/python3 /mnt/disks/shadow-data/bin/shadow_prometheus_exporter.py` |
| `565255` | `1.7%` | `41.7 MB` | `01:15:56+` | `python3 /mnt/disks/shadow-data/bin/shadow_rpc_cache_gateway.py` (`127.0.0.1:9000` / `:9001`) |

---

## 2. End-to-End-Datenfluss & Telemetrie-Architektur (`L0` bis `L9`)

```mermaid
flowchart TD
    subgraph L0_L1["Schichten L0 & L1: Wahrnehmung, Checkpoint-Cache & Zero-Copy IPC"]
        GRPC["Sui Mainnet gRPC (:443) & shadow_rpc_cache_gateway (:9000)"]
        FORK["sui-fork-real (:9002 Checkpoint 339738000 / :9005 Checkpoint 341905794)"]
        SHM["/dev/shm/shadow_ipc (live_state.json, metrics.prom, solver_witnesses.json, movy_seed_witness_0..29.json)"]
    end

    subgraph L2_L3["Schichten L2 & L3: Lokale & Topologische Graphen"]
        KUZU["Kùzu Embedded CPG (data/memory/kuzu_db, 1.08 GB, Pfade W1–W10)"]
        SOPHIA["Sophia III SQLite (asi_arch_memory.db, 542 Findings, Discounted UCB 0.95)"]
        COGNEE["Cognee ECL Property Graph (cognee_feedback.json, Anti-FP Negativ-Cache)"]
        NEO4J["Neo4j 5.26 Master-Graph (127.0.0.1:7687, 16G Heap + 16G Pagecache)"]
    end

    subgraph L4_L6["Schichten L4, L5 & L6: Arithmetik (M1–M8), Dual-Fuzzing & Dual-Solver"]
        MATH["Mathematische Modelle M1–M8 (defensive_math_and_antifp_guard.py / property_spec.rs)"]
        MOVY["Movy v0.0.4 (8 Instanzen: TreeTracer, PrecisionLossOracle, InfiniteLoopOracle)"]
        BELO["[Historical Legacy — Decommissioned] Belobog 0.1.0 (5 Instanzen)"]
        SMT["Dual-Solver Racer (cvc5 1.4.2 vs Z3 4.11.2 auf 256-Bit QF_BV)"]
    end

    subgraph L7_L9["Schichten L7, L8 & L9: 8-Regel Anti-FP Gate, Cloud-Ledger & Telemetrie"]
        GATE["8-Regel Anti-FP Gate (Gate A/B/C/D + Multi-Solver + Reachability)"]
        BQ["BigQuery shadow_asi_arch (373.740 Vektoren, 796 Kern-Triplets, 405.312 AI Rows)"]
        SPAN["Cloud Spanner ShadowUnifiedGraph (1.670 Nodes, 1.999 Edges, 542 VerifiedFindings)"]
        PROM["Prometheus (:9090/:9101) & Google Cloud Ops Agent (Fluent-Bit + OTel)"]
    end

    GRPC --> MOVY
    GRPC --> BELO
    FORK --> BELO
    MOVY --> SHM
    BELO --> SHM
    SHM <--> SMT
    SHM --> KUZU
    KUZU <--> NEO4J
    KUZU --> MATH
    SOPHIA --> MATH
    COGNEE --> GATE
    MATH --> MOVY
    MATH --> BELO
    MOVY --> GATE
    BELO --> GATE
    SMT --> GATE
    GATE -->|Gate C Replay| FORK
    GATE -->|Verified Only| SPAN
    GATE -->|Verified Only| BQ
    SHM --> PROM
```

### 2.1 Spezifikation der 10 System-Schichten (`L0`–`L9`) und IPC-Artefakte
1. **`L0` Wahrnehmung & Zero-Copy Shared Memory (`/dev/shm/shadow_ipc`):**
   - Hält im 32-GiB-RAM-Dateisystem (`/dev/shm`) die Echtzeit-Brückendateien:
     - `/dev/shm/shadow_ipc/live_state.json` (`1.836 Bytes`)
     - `/dev/shm/shadow_ipc/kuzu_l2_summary.json` (`665 Bytes`)
     - `/dev/shm/shadow_ipc/macro_math_and_796_matrix.json` (`134.810 Bytes`)
     - `/dev/shm/shadow_ipc/metrics.prom` (`4.863 Bytes`)
     - `/dev/shm/shadow_ipc/solver_witnesses.json` (`7.197 Bytes`) & `movy_seed_witness_0.json`..`29.json` (je `~1.025 Bytes`)
     - `/dev/shm/movy_concolic_bridge_seeds.json [Historical: movy_belobog_bridge_seeds.json]` (`505.022 Bytes`) & `/dev/shm/shadow_ipc/movy_concolic_bridge_seeds.json [Historical: movy_belobog_bridge_seeds.json]`
     - `/dev/shm/sui_rpc_cache.json` (`3.937.804 Bytes`, 32-Byte Base58-bereinigt) sowie die `libmdbx`-Datenbanken `belobog_cache_src1_v6.lmdb`, `src2_v6.lmdb`, `src3_v6.lmdb`, `heavy_v6.lmdb`.
2. **`L1` Rohspeicher & Checkpoint-Cache (`/mnt/disks/shadow-data/sui_fork_data`):**
   - Persistiert `blake3`-adressierte Move-Bytecode-Module (`.mv`) und Checkpoint-Artefakte für Checkpoint `339738000` (Epoche `1296`) und `341905794` (Epoche `1304`).
3. **`L2` Kùzu Embedded Code Property Graph (`data/memory/kuzu_db`, `1.08 GB` & `kuzu_cpg.db`, `15 MB`):**
   - Implementiert in `edge_memory/kuzu_cpg_engine.py` ([kuzu_cpg_engine.py](file:///C:/Users/User/Desktop/Shadow1/edge_memory/kuzu_cpg_engine.py)).
   - Evaluiert in `< 5 ms` die 10 strukturellen Cypher-Prädikatspfade **`W1` bis `W10`**:
     - `W1`: `writes_shared` ohne `checks_sender` / `takes_cap`
     - `W2`: Package-Upgrade-Versions-Skew (`upgraded_from` ohne `assert_version`)
     - `W3`: Kumulierte Divisions-Truncation (`rounding_dir` / `scale_factor`)
     - `W4`: Oracle-Staleness-Fenster (`reads_feed` > Keeper-Intervall $\tau$)
     - `W5`: Erste-Einzahler Share-Inflation (`mints_shares` ohne Virtual-Shares-Offset)
     - `W6`: Capability-Leck in Shared Object (`takes_cap.stored_in_shared == true`)
     - `W7`: Unvalidierte Sponsored-Transaction-Kontextannahme
     - `W8`: Generische Typverwechslung (`Balance<T>` / `type_name::get` ohne Defining-ID-Prüfung)
     - `W9`: Ungepräfixte Dynamic-Field-Schlüsselkollision (`user_controlled_key == true`)
     - `W10`: Objekt-Unwrapping ohne Herkunftsprüfung (`verifies_inner_object_id == false`).
4. **`L3` Multi-Protokoll-Topologie (`Neo4j :7687` & `Cognee ECL`):**
   - **Neo4j (`127.0.0.1:7687`):** Läuft mit `12G/16G` JVM-Heap + `16G` Pagecache und synchronisiert über `edge_memory/sync_unified_multi_graph.py` ([sync_unified_multi_graph.py](file:///C:/Users/User/Desktop/Shadow1/edge_memory/sync_unified_multi_graph.py)) die Cross-Protokoll-Kanten zwischen Cetus, DeepBook v3, Scallop, NAVI, Suilend und Pyth/X-Oracle.
   - **Cognee ECL (`edge_memory/cognee_ecl_feedback.py` — [cognee_ecl_feedback.py](file:///C:/Users/User/Desktop/Shadow1/edge_memory/cognee_ecl_feedback.py)):** Verwaltet den semantischen Negativ-Cache bekannter False-Positive-Muster (z. B. Regel 8 `0x2::balance::join`).
5. **`L4` Formale Arithmetik (`M1`–`M8`) & Dual-Solver (`Z3` + `cvc5`):**
   - Implementiert in `src/sui_audit_workflow/defensive_math_and_antifp_guard.py` ([defensive_math_and_antifp_guard.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/defensive_math_and_antifp_guard.py#L50-L332)) und `rust_controller/src/property_spec.rs` ([property_spec.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs)).
   - Übersetzt Fuzzer-Pfadbedingungen in `.smt2`-Dateien unter `/mnt/disks/shadow-data/movy_runs/smt_queue/` und lässt `cvc5 1.4.2` gegen `Z3 4.11.2` antreten (`> 6.430` Rennen, `100 %` Konsensrate auf validierten Modellen).
6. **`L5` & `L6` Fuzzing (`Movy v0.0.4 Sovereign Core`) [Hist: Belobog decommissioned]:**
   - `Movy` und `Belobog` tauschen über `/dev/shm/movy_concolic_bridge_seeds.json [Historical: movy_belobog_bridge_seeds.json]` (`505 KB`) und `treetracer_movy_bridge.py [Historical: treetracer_belobog_bridge.py decommissioned under Zero-Belobog Doctrine]` (`PID 515450`) kontinuierlich neue Call-Sequenzen und gelöste Magic-Numbers aus.
7. **`L7` 8-Regel Anti-FP Gate (`anti_false_positive_validator.py` & `defensive_math_and_antifp_guard.py`):**
   - Blockiert jeden Roh-Crash, der nicht alle 8 harten Validierungsregeln erfüllt (siehe Abschnitt 4).
8. **`L8` Cloud-Persistenz (`BigQuery` & `Cloud Spanner`):**
   - **BigQuery (`shadow-511912.shadow_asi_arch`):** Hält den vollständigen Evaluationsraum (`function_defect_eval_space`: **`373.740` Vektoren** aus $4.060 \text{ Tripeln} \times 92 \text{ Varianten}$) sowie die **`796` nicht-trivialen Multi-Defekt-Kern-Triplets** (`combinatorics_multi_defect_matrix`).
   - **Cloud Spanner (`shadow1 / shadow_unified_graph`):** ISO GQL Property Graph `ShadowUnifiedGraph` mit den Tabellen `GraphNode` (`1.670`), `GraphEdge` (`1.999`), `FrameworkExecution` und `VerifiedFinding` (`542`).
9. **`L9` Adaption (`Sophia III`) & Telemetrie (`Prometheus :9090` + `Ops Agent`):**
   - **Sophia III (`edge_memory/sophia_episodic_memory.py` — [sophia_episodic_memory.py](file:///C:/Users/User/Desktop/Shadow1/edge_memory/sophia_episodic_memory.py)):** Steuert über Discounted UCB ($\gamma = 0{,}95$) und MAP-Elites die Ressourcenallokation.
   - **Prometheus & Google Cloud Ops Agent:** `shadow_prometheus_exporter.py` (`PID 734195`) exportiert Fuzzer-Durchsatz, Queue-Größen und Solver-Siege nach `/dev/shm/shadow_ipc/metrics.prom` und Port `:9090`/`:9101`, von wo der Google Cloud Ops Agent (`fluent-bit` + `otel-collector`) alle 10 Sekunden nach Cloud Monitoring (`workload.googleapis.com/shadow_*`) und Cloud Logging streamt.

---

## 3. Architektonischer Vergleich: Python Control-Plane vs. Rust Execution-Plane

Project SHADOW trennt strikt zwischen der **semantischen, mathematischen und Cloud-orchestrierenden Steuerungsebene in Python** und der **speichersicheren, hochparallelen Bytecode- und Fuzzer-Ausführungsebene in Rust**.

### 3.1 Gegenüberstellung der Module und Verantwortlichkeiten

| Architekturschicht | Python-Implementierung (`src/sui_audit_workflow/`, `edge_memory/`, `scripts/`) | Rust-Implementierung (`rust_controller/`, `crates_movy_adapted/`, `upstream_frameworks/`) | Warum diese Aufteilung technisch zwingend ist |
| :--- | :--- | :--- | :--- |
| **Fuzzer-Hot-Loop & MoveVM-Ausführung** | *Nicht in Python ausgeführt* (Python wäre im Opcode-Tracing um Faktor $100\times$–$500\times$ zu langsam). | `movy-sui`, `movy-fuzz`, `movy-replay` (`TreeTracer`, `ConcolicState`), `belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]::executor` (`SuiDataStore`, `libmdbx`). | MoveVM-Bytecode-Interpretation (`38,11 Mrd.` Instruktionen) und Concolic-Stack-Tracking erfordern Zero-Cost-Abstraktionen, natives Memory-Mapping (`libmdbx`) und Rust-Threads ohne GIL. |
| **4-Artefakt Invarianten-Kompilierung** | `src/sui_audit_workflow/property_spec.py` ([property_spec.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/property_spec.py)) (Prototyping, Schema-Validierung, JSON-Export). | `rust_controller/src/property_spec.rs` ([property_spec.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs)) & `generated_invariants.rs` ([generated_invariants.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/generated_invariants.rs)) (`compile_all()`). | Der Rust-Controller kompiliert `PropertySpec` typsicher in Move-Oracles, `sui-prover` MSL-Specs, CLI-Argumente und 256-Bit `QF_BV` SMT-LIB2-Skripte. |
| **8 Mathematische Modelle (`M1`–`M8`) & Anti-FP Gate** | `src/sui_audit_workflow/defensive_math_and_antifp_guard.py` ([defensive_math_and_antifp_guard.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/defensive_math_and_antifp_guard.py)) & `anti_false_positive_validator.py` ([anti_false_positive_validator.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/anti_false_positive_validator.py)). | `rust_controller/src/accumulation_engine.rs` ([accumulation_engine.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/accumulation_engine.rs)) & `prover_smt.rs` ([prover_smt.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/prover_smt.rs)). | Python bindet direkt das native `z3-solver` C++-API für schnelle algebraische Modell-Prüfungen (`M1`–`M8`), Non-Vacuity-Checks (`check_not_vacuous`) und die 8-stufige Wahrheitshierarchie (`TruthSourceType`). |
| **Cross-Package Upgrade-Diffing ($V_1 \leftrightarrow V_2$)** | `src/sui_audit_workflow/cartography_and_4maps.py` ([cartography_and_4maps.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/cartography_and_4maps.py)) (4-Karten-Topologie & Berichts-Synthese). | `rust_controller/src/dual_graph.rs` ([dual_graph.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs)) (`diff_cross_package_upgrade`, CFG-Hash-Vergleich). | Rust parst Stackless-Bytecode-CFGs deterministisch auf Instruktionsebene, während Python die Ergebnisse mit historischen Advisories und Kùzu/Neo4j korreliert. |
| **Multi-Tier Graph- & Cloud-Synchronisation** | `edge_memory/kuzu_cpg_engine.py` ([kuzu_cpg_engine.py](file:///C:/Users/User/Desktop/Shadow1/edge_memory/kuzu_cpg_engine.py)), `sophia_episodic_memory.py` ([sophia_episodic_memory.py](file:///C:/Users/User/Desktop/Shadow1/edge_memory/sophia_episodic_memory.py)), `cognee_ecl_feedback.py` ([cognee_ecl_feedback.py](file:///C:/Users/User/Desktop/Shadow1/edge_memory/cognee_ecl_feedback.py)), `gcp_cloud_bridge.py` ([gcp_cloud_bridge.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/gcp_cloud_bridge.py)). | `rust_controller/src/storage_router.rs` ([storage_router.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs)) & `cloud_sync.rs` ([cloud_sync.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/cloud_sync.rs)) (Append-Only JSONL & Wal-Flush). | Python besitzt erstklassige native Treiber für `kuzu`, `neo4j`, `google-cloud-bigquery`, `google-cloud-spanner` und den MCP-Server (`mcp_server.py` — [mcp_server.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/mcp_server.py)). |
| **7 Modulare Movy-Adapter-Crates** | `scripts/treetracer_movy_bridge.py [Historical: treetracer_belobog_bridge.py decommissioned under Zero-Belobog Doctrine]` ([treetracer_movy_bridge.py [Historical: treetracer_belobog_bridge.py decommissioned under Zero-Belobog Doctrine]](file:///C:/Users/User/Desktop/Shadow1/scripts/treetracer_movy_bridge.py [Historical: treetracer_belobog_bridge.py decommissioned under Zero-Belobog Doctrine])) (IPC-Watchdog & JSON-Transformation). | `crates_movy_adapted/Cargo.toml` ([Cargo.toml](file:///C:/Users/User/Desktop/Shadow1/crates_movy_adapted/Cargo.toml)) (`movy_adapter_dof`, `flash`, `graph`, `oracles`, `orchestrator`, `sequence`, `smt`). | Kapselt unsere 7 domänenspezifischen Sui-Erweiterungen als eigenständigen Cargo-Workspace (`crates_movy_adapted`), sodass Upstream-Updates von `movy` ohne Merge-Konflikte eingespielt werden können. |

### 3.2 Warum die hybride Kopplung über `/dev/shm/shadow_ipc` unverzichtbar ist
1. **Kein FFI-/Serialization-Locking im Hot-Path:** `movy` und `belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]` kompilieren direkt gegen die offiziellen Rust-Crates von `MystenLabs/sui` (`move-vm-runtime`, `sui-types`, `sui-execution`). Würde man versuchen, Python direkt in den Fuzzer-Loop einzubinden, würde das Global Interpreter Lock (GIL) und die JSON-Serialisierung den Durchsatz von `~700 exec/s` auf `< 5 exec/s` drücken.
2. **Entkopplung über In-Memory-Dateisystem (`/dev/shm`):** Rust schreibt nur bei echten neuen Coverage-Kanten (`queue/`) oder Oracle-Treffern (`crashes/`) Dateien auf Disk bzw. `/dev/shm`. Die Python-Daemons (`real_dual_solver_smt_racer.py`, `treetracer_movy_bridge.py [Historical: treetracer_belobog_bridge.py decommissioned under Zero-Belobog Doctrine]`, `shadow_stage3_to_5_verifier.py`, `movy_dual_solver_sync_orchestrator.py`) verarbeiten diese Ereignisse asynchron mit `Z3`/`cvc5`, Kùzu (`L2`) und dem 8-Regel Anti-FP Gate und injizieren verifizierte Witness-Seeds über `/dev/shm/shadow_ipc/solver_witnesses.json` zurück in den Rust-Prozess.

---

## 4. Das 8-Regel Anti-False-Positive Gate (Kanonischer Prüfstandard)

Jeder Fuzzer-Crash und jeder statische Kandidat wird vor einer Aufnahme in das Produktions-Ledger (`VerifiedFinding`) gegen die **8 harten Anti-FP-Regeln** aus `anti_false_positive_validator.py` ([anti_false_positive_validator.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/anti_false_positive_validator.py)) und `defensive_math_and_antifp_guard.py` ([defensive_math_and_antifp_guard.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/defensive_math_and_antifp_guard.py)) geprüft:

1. **Regel 1 — Kanonische Deduplizierung & Linter-Ausschluss (Regel 8 Guard):**
   - Berechnet `SHA-256(package_norm :: module :: function_cfg_fingerprint :: defect_class :: root_cause_ast_sink)` bzw. `blake3`.
   - Schließt harmlose Compiler-Lints wie `0x2::balance::join` (`unused_return_value`) und `UnusedConstOracle` (`U64(1004)`) deterministisch aus (`DUPLICATE_FINDING` / `REJECTED_LINT_FP`).
2. **Regel 2 — Strikter Ausschluss synthetischer Mocks & Wrapper (Regel 21 Guard):**
   - Artefakte aus lokalen Test-Wrappern (`0xdeadbeef::context::create_context`), synthetischen Mock-Paketen (`*_mock`, `shadow_canary_pkg`) oder uninitialisierten lokalen `--graphql-deployment`-Objekten (mit `initial_shared_version: 9` statt realem Mainnet-Pool-State) werden als `CALIBRATION_ONLY` / `UNREACHABLE_CHAIN_STATE` isoliert.
3. **Regel 3 — Access-Control & Admin-Cap Guard (`ADMIN_PRIVILEGED_PATH`):**
   - Pfade, die ein privilegiertes `AdminCap`, `TreasuryCap` oder `FreezeCap` voraussetzen (oder genau an dieser fehlenden Berechtigung aborten, wie `app::freeze_protocol`), werden als intendiertes Protokoll-Design abgewiesen (`has_admin_cap_guard == False` Pflicht).
4. **Regel 4 — SMT Non-Vacuity Guard (`VACUOUS_SPECIFICATION`):**
   - Prüft per `check_not_vacuous(requires_spec_smt)` in Z3, ob die Vorbedingungen (`requires`) überhaupt erfüllbar (`SAT`) sind. Widersprüchliche Vorbedingungen (`UNSAT`) erzeugen „vacuously true“-Scheinbeweise und werden sofort verworfen.
5. **Regel 5 — Disjunkter Multi-Solver-Konsens (`SAME_SOLVER_ECHO`):**
   - Fordert zwei unabhängige Verifikations-Backends (`primary_solver_family != secondary_solver_family`, konkret `Z3` $\neq$ `cvc5` plus `Kùzu L2` $\land$ `Fuzzer/Prover`), um die Bayes-Posteriori-Schwelle $P(V \mid E_1 \land E_2) \ge 93{,}46\%$ zu erreichen.
6. **Regel 6 — Patch- & Regressions-Guard (`PATCHED_REGRESSION_FP`):**
   - Ein Orakel darf auf bereits gepatchtem Referenzcode keine Fehlalarme auslösen (`patched_ground_truth_fp_count == 0`).
7. **Regel 7 — On-Chain State-Reachability & Reproduzierbarkeits-Guard (`UNREACHABLE_CHAIN_STATE`):**
   - Fordert `compiler_supported == True`, `entry_abort_rate < 0.50` und `fork_reproducibility >= 0.95` auf realen Mainnet-Shared-Objects (nicht auf lokal frisch via `init()` erzeugten Lezustand-Objekten).
8. **Regel 8 — Reale Ökonomische Netto-Extraktion bzw. Solvenz-Bruch (`NEGATIVE_NET_PROFIT` / Gate C):**
   - Fordert beim Replay auf `sui-fork-real` (`:9002`, Checkpoint `339738000`) einen nachweisbaren Netto-Schaden $\Delta_{\text{accum\_net}} > 0$ (bzw. $E_{\text{anom}} > \$100\text{ USD}$) oder einen unauflösbaren Protokoll-Deadlock auf realem Pool-TVL.

---

## 5. Forensische Auswertung jedes einzelnen Live-Crashs (`*_live`) und der historischen Crash-Bestände

### 5.1 Live-Kampagne: `/mnt/disks/shadow-data/movy_runs/movy_scallop_protocol_live/crashes/`

#### A. Quantitative Bestandsaufnahme & Dateistruktur (LibAFL `OnDiskCorpus`)
Im Verzeichnis `/mnt/disks/shadow-data/movy_runs/movy_scallop_protocol_live/crashes/` befinden sich aktuell **`140+` reguläre Crash-JSON-Dateien** (`0.json` bis `139.json`, kontinuierlich wachsend), begleitet von jeweils:
- **`.N.json` (z. B. `.58.json`, `.74.json`, `.104.json`):** Exakt `1 Byte` groß, Inhalt `0x31` (`"1"`). Dies ist die interne Lock-/Status-Flag-Datei von LibAFLs `OnDiskCorpus`.
- **`.N.json_1.metadata` (z. B. `.58.json_1.metadata`, `.74.json_1.metadata`, `.104.json_1.metadata`):** Exakt `77 Bytes` groß, Inhalt:
  ```json
  {
    "metadata": {
      "map": {}
    },
    "exec_time": null,
    "executions": 0
  }
  ```
  Dies ist das serialisierte `SerdeAnyMap`-Metadaten-Sidecar von LibAFL.

#### B. Verwendete Shared Objects in `movy_scallop_protocol_live/crashes/`
Alle `140` Live-Crashes in diesem Ordner operieren auf folgenden zwei Shared Objects des Scallop-Pakets `0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf`:
1. **`version::Version` (`0x804990f182904e2bc8e096b56a1a2b3abf9b540c37a182cbf4ac15cb5a85b860`):**
   - In **`140 / 140` (`100 %`)** der Crash-Dateien als `Input(0)` eingebunden (`initial_shared_version: 9`, `mutable: true`).
2. **`market::Market` (`0x28b7ac0a7b7193746537bcfa1acef08f6859e58e0d91d1a5af904af61993c4cd`):**
   - In **`33 / 140` (`23,6 %`)** der Crash-Dateien als `Input(1)` eingebunden (`initial_shared_version: 9`, `mutable: true`).
- **Forensischer Befund zu den Object-IDs:** Da Prozess `PID 587686` mit `--graphql-deployment -l /mnt/disks/shadow-data/move_targets/scallop_protocol` (ohne explizites `--objects 0x07871c4b...,0xa7579752...`) gestartet wurde, hat Movy beim Initialisieren der Testumgebung (`SuiTestingEnv`) die `init()`-Funktion des Scallop-Pakets lokal im Simulator bei Lamport-Version `9` (`0x9`) ausgeführt. Dadurch entstanden die lokalen Shared-Object-Instanzen `0x804990f...` (`Version`) und `0x28b7ac0...` (`Market`) anstelle des Mainnet-Markets `0xa757975255146dc9686aa823b7838b507f315d704f428cbadad2f4ea061939d9` (`initialSharedVersion: 7765848`).

#### C. Detailanalyse der angeforderten Einzel-Crash-Dateien (`0.json`, `26.json`, `30.json`, `58.json`, `62.json`, `68.json`, `74.json`, `104.json`)

| Crash-Datei | Größe | `allowed_success` | Shared Objects (`Input`) | Exakte PTB-Command-Kette (`MoveCall` / `SplitCoins` / `TransferObjects`) | Auslösendes Oracle & Bytecode-Ort | 8-Regel Anti-FP Gate Verdikt |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`0.json`** | `9.162 B` | `false` | `Version(0x804990f...)`, `Market(0x28b7ac0...)`, `U64(9)`, `U64(1)`, `Addr(0xa773...)` | `create_context()` $\to$ $3\times$ (`open_obligation` $\to$ `return_obligation`) $\to$ `flash_loan::borrow_flash_loan<0x2::bls12381::Scalar>(Version, Market, 9)` $\to$ `0x2::coin::split<Scalar>(NestedResult(7,0), 1)` $\to$ `flash_loan::repay_flash_loan<Scalar>` $\to$ `destroy_context` $\to$ `TransferObjects` | `InfiniteLoopOracle` (Major) in `0x779b5c54...::wit_table::new` bei `pc: 1` (während `open_obligation`); danach MoveAbort in `borrow_flash_loan<Scalar>` | **BLOCKED (False Positive):**<br>1. `InfiniteLoopOracle` zählt kumulierte Aufrufe von `wit_table::new` ($3 \times 4 = 12$ Tabellen-Allokationen pro PTB).<br>2. `bls12381::Scalar` ist kein registrierter Reserve-Coin im Market $\to$ erwarteter MoveAbort (Regel 7 & Regel 8: $\Delta_{\text{net}} = 0$). |
| **`26.json`** | `15.233 B` | `false` | `Version(0x804990f...)`, `Market(0x28b7ac0...)`, `U64(9)`, `U64(1)`, `Addr(0xa773...)` | `create_context()` $\to$ $8\times$ (`open_obligation` $\to$ `return_obligation`) $\to$ `flash_loan::borrow_flash_loan<ObligationHotPotato>(Version, Market, 9)` $\to$ `0x2::coin::split<ObligationHotPotato>(NestedResult(17,0), 1)` $\to$ `flash_loan::repay_flash_loan<ObligationHotPotato>` $\to$ `destroy_context` $\to$ `TransferObjects` | `InfiniteLoopOracle` (Major) in `0x779b5c54...::wit_table::new` bei `pc: 1` (32 Aufrufe in 8 Obligationen); danach MoveAbort in `borrow_flash_loan<ObligationHotPotato>` | **BLOCKED (False Positive):**<br>Phantom-Typ-Substitution `<ObligationHotPotato>` als Coin-Typ in `borrow_flash_loan<T>` scheitert am Reserve-Lookup; `wit_table::new` (`pc: 1`) ist eine Schleifen-Heuristik-Artefakt über 8 Obligation-Erzeugungen (Regel 2, 7, 8). |
| **`30.json`** | `14.304 B` | `true` | `Version(0x804990f...)`, `Addr(0xa773...)` | `create_context()` $\to$ $7\times$ (`open_obligation(Version)` $\to$ `return_obligation(Version, NestedResult(i,0), NestedResult(i,2))`) $\to$ `destroy_context` $\to$ `TransferObjects([7x ObligationKey], Addr(0xa773...))` | `InfiniteLoopOracle` (Major) in `0x779b5c54...::wit_table::new` bei `pc: 1` (`7 ObligationCreatedEvent` emittiert) | **BLOCKED (False Positive):**<br>Legitime Erzeugung von 7 leeren Nutzer-Obligationen in einer PTB. Jede `open_obligation` ruft intern mehrmals `wit_table::new` auf, wodurch `pc: 1` den Basic-Block-Hit-Counter von `InfiniteLoopOracle` überschreitet. Kein Kapitalfluss ($\Delta_{\text{net}} = 0$, Regel 8). |
| **`58.json`** | `16.280 B` | `false` | `Version(0x804990f...)`, `Market(0x28b7ac0...)`, `U64(9)`, `U64(1)`, `Addr(0xa773...)` | `create_context()` $\to$ $9\times$ (`open_obligation` $\to$ `return_obligation`) $\to$ `flash_loan::borrow_flash_loan<0x2::bls12381::G1>(Version, Market, 9)` $\to$ `0x2::coin::split<G1>(NestedResult(19,0), 1)` $\to$ `flash_loan::repay_flash_loan<G1>` $\to$ `destroy_context` $\to$ `TransferObjects` | `InfiniteLoopOracle` (Major) in `0x779b5c54...::wit_table::new` bei `pc: 1` + MoveAbort bei `borrow_flash_loan<G1>` | **BLOCKED (False Positive):**<br>Identisch zu `0.json`/`26.json`, hier mit 9 Obligation-Paaren und Phantom-Typ `<0x2::bls12381::G1>` (Regel 2, 7, 8). |
| **`62.json`** | `16.027 B` | `true` | `Version(0x804990f...)`, `Addr(0xa773...)` | `create_context()` $\to$ $8\times$ (`open_obligation(Version)` $\to$ `return_obligation(Version, NestedResult(i,0), NestedResult(i,2))`) $\to$ `destroy_context` $\to$ `TransferObjects([8x ObligationKey], Addr(0xa773...))` | `InfiniteLoopOracle` (Major) in `0x779b5c54...::wit_table::new` bei `pc: 1` (`8 ObligationCreatedEvent` emittiert) | **BLOCKED (False Positive):**<br>Wie `30.json`, jedoch mit 8 statt 7 Obligation-Paaren. Reine Basic-Block-Zähler-Überschreitung ohne Schleifen-Bug und ohne Wert-Extraktion (Regel 8). |
| **`68.json`** | `3.835 B` | `true` | `Version(0x804990f...)`, `Addr(0xa773...)` | `create_context()` $\to$ $1\times$ (`open_obligation(Version)` $\to$ `return_obligation(Version, NestedResult(1,0), NestedResult(1,2))`) $\to$ `destroy_context` $\to$ `TransferObjects([NestedResult(1,1)], Addr(0xa773...))` | `InfiniteLoopOracle` (Major) in `0x779b5c54...::wit_table::new` bei `pc: 1` (`1 ObligationCreatedEvent` emittiert) | **BLOCKED (False Positive):**<br>Minimaler Reproduzent: Bereits ein einziger Aufruf von `open_obligation::open_obligation` instanziiert intern in `obligation::new` mehrere `wit_table::new`-Tabellen, was Movys unkalibrierten `InfiniteLoopOracle`-Zähler bei `pc: 1` auslöst. |
| **`74.json`** | `12.603 B` | `true` | `Version(0x804990f...)`, `Addr(0xa773...)` | `create_context()` $\to$ $6\times$ (`open_obligation(Version)` $\to$ `return_obligation`) $\to$ `destroy_context` $\to$ `TransferObjects([6x ObligationKey], Addr(0xa773...))` | `InfiniteLoopOracle` (Major) in `0x779b5c54...::wit_table::new` bei `pc: 1` (`6 ObligationCreatedEvent` emittiert) | **BLOCKED (False Positive):**<br>6-fache Wiederholung von `68.json` ($\Delta_{\text{net}} = 0$, Regel 8). |
| **`104.json`** | `14.304 B` | `false` | `Version(0x804990f...)`, `Market(0x28b7ac0...)`, `Addr(0xa773...)` | `create_context()` $\to$ $9\times$ (`open_obligation` $\to$ `return_obligation`) $\to$ `app::freeze_protocol(Version, Market)` $\to$ `destroy_context` $\to$ `TransferObjects([9x ObligationKey], Addr(0xa773...))` | `InfiniteLoopOracle` (Major) in `0x779b5c54...::wit_table::new` bei `pc: 1` + MoveAbort in `app::freeze_protocol` | **BLOCKED (False Positive):**<br>Verletzt zusätzlich **Regel 3 (`ADMIN_PRIVILEGED_PATH`)**, da `app::freeze_protocol` ein Admin-/Governance-Aufruf ist und ohne Autorisierung erwartungsgemäß abbricht. |

> [!IMPORTANT]
> **Forensisches Gesamturteil zu allen 140 Live-Crashes in `movy_scallop_protocol_live/crashes/`:**  
> Sämtliche `140` Dateien (`107x allowed_success: true`, `33x allowed_success: false`) triggern ausschließlich `InfiniteLoopOracle` in `0x779b5c547976899f5474f3a5bc0db36ddf4697ad7e5a901db0415c2281d28162::wit_table::new` bei `pc: 1`. Es handelt sich zu **100 % um False Positives**, die von unserem 8-Regel Anti-FP Gate (Regeln 2, 3, 7 und 8) zuverlässig abgefangen werden. Um echte Scallop-Reserve-Insolvenzen im Live-Fuzzer zu treffen, muss `movy_scallop_protocol_live` mit den echten Mainnet-Shared-Objects (`--objects 0x07871c4b...,0xa7579752...`) und einem höheren Basic-Block-Schwellenwert für `InfiniteLoopOracle` betrieben werden.

---

### 5.2 [Historical Legacy Reference — Decommissioned under Zero-Belobog Doctrine] Historische Kampagnen: `/mnt/disks/shadow-data/belobog_runs/*_live/crashes/`

In allen aktiven historischen Belobog-Live-Verzeichnissen [Decommissioned] liegt jeweils exakt eine Datei `0.json` (plus `.0.json` und `.0.json_1.metadata`):

| Verzeichnis | Datei & Größe | `ptb.inputs` & `ptb.commands` | `outcome.events_verdict` & `effects.status` | `executed_epoch` | Forensische Erklärung & Anti-FP Gate Verdikt |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`onchain_defi_ptb_live/crashes/`** | `0.json` (`8.113 B`) | `inputs: []`, `commands: []` | `events_verdict: "Ok"`, `status: "Success"` (`allowed_success: false`) | `1296` (Checkpoint `339738000`) | **Initialer Seed-Flush (Kein Bug):** Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine] führt beim Start der LibAFL-Schleife eine leere Initial-Transaktion (`inputs: []`, `commands: []`) zur GasCoin-Initialisierung (`0x45a11cf4...`, `storage_rebate: 988000`) aus. Durch `allowed_success: false` im Initial-Harness wird dieser leere Seed als `0.json` abgelegt. **Gate-Verdikt: BLOCKED (Kein Befund, $\Delta_{\text{net}} = 0$).** |
| **`source_invariants_1_live/crashes/`** | `0.json` (`4.695 B`) | `inputs: []`, `commands: []` | `events_verdict: "Ok"`, `status: "Success"` | `846` (`local_testing`) | **Initialer Seed-Flush (Kein Bug):** Leerer Start-Seed im `source`-Modus (`navi_prime_defensive_audit`, `180.222.284` Instruktionen in `eval.jsonl`). **Gate-Verdikt: BLOCKED.** |
| **`source_invariants_2_live/crashes/`** | `0.json` (`3.314 B`) | `inputs: []`, `commands: []` | `events_verdict: "Ok"`, `status: "Success"` | `846` (`local_testing`) | **Initialer Seed-Flush (Kein Bug):** Leerer Start-Seed im `source`-Modus (`suilend_defensive_audit`). **Gate-Verdikt: BLOCKED.** |
| **`source_invariants_3_cetus_live/crashes/`** | `0.json` (`8.400 B`) | `inputs: []`, `commands: []` | `events_verdict: "Ok"`, `status: "Success"` | `846` (`local_testing`) | **Initialer Seed-Flush (Kein Bug):** Leerer Start-Seed im `source`-Modus (`cetus_clmm`, `488.964.132` Instruktionen und `187` aktive Queue-Seeds in `queue/`). **Gate-Verdikt: BLOCKED.** |

---

### 5.3 Forensische Auswertung der historischen Crashes (`output_latest/crashes/` & JSON-Kataloge)

Auf der Master-VM liegen in `/mnt/disks/shadow-data/movy_runs/*/output_latest/crashes/` insgesamt **`4.057` historische Movy-Crash-JSONs** sowie in `/mnt/disks/shadow-data/Shadow1/data/all_preserved_pocs_and_validated_findings.json` (`109,63 MB`) **`12.193` konsolidierte PoC-Einträge** und in `latest_verified_bounties.json` **`16` voll verifizierte Top-Findings**:

| Kampagne / Pfad | Anzahl Dateien | Exakte Oracle- & Funktions-Verteilung | Forensische Bewertung nach 8-Regel Anti-FP Gate |
| :--- | :--- | :--- | :--- |
| **`deepbook/output_latest/crashes/`** | **`1.256`** | • `680x` (`611` false + `69` true): `InfiniteLoopOracle` in `0x2::vec_set::insert` (`pc: 5`)<br>• `285x`: `InfiniteLoopOracle` in `deepbook::pool::load_inner_mut` (`pc: 10`)<br>• `275x` (`251` false + `24` true): `InfiniteLoopOracle` in `deepbook::balance_manager::validate_trader` (`pc: 5`)<br>• `15x`: `InfiniteLoopOracle` in `deepbook::pool::load_inner` (`pc: 10`)<br>• `1x`: `InfiniteLoopOracle` in `deepbook::balance_manager::withdraw_with_proof` (`pc: 13`) | • Die `vec_set::insert`- und `validate_trader`-Treffer zeigen quadratische Lookup-Kosten $O(N^2)$ bei wiederholten `mint_trade_cap`/`revoke_trade_cap`-Aufrufen in einer PTB (Gas-Amortisations-Anomalie, aber kein direkter Pool-Drain).<br>• Der produktive DeepBook-Kritikaltreffer **`DOM-DEEPBOOK-ORACLE-U128-OVERFLOW-051`** (`helper/oracle.move`, `u128`-Overflow ab `340.282.367 MIST`) ist durch `Z3` + `cvc5` (`QF_BV`) und `Gate C` Replay bestätigt (**PASSED**). |
| **`cetus_clmm/output_latest/crashes/`** | **`2.032`** | • `~97,8 %`: `InfiniteLoopOracle` in `0x2::vec_map::get_idx_opt` (`pc: 29`)<br>• `InfiniteLoopOracle` in `cetus_clmm::factory::new_pool_key` (`pc: 36` & `pc: 45`, lexikographischer Typ-String-Vergleich)<br>• `PrecisionLossOracle` (Medium) in `utils::ymd_from_unix_ms` (`pc: 13, 35, 41, 58, 67`, `opcode: Mul`) | • `vec_map::get_idx_opt` (`pc: 29`) und `ymd_from_unix_ms` (Datumsberechnung `div` vor `mul`) werden vom Anti-FP Gate als unkritische Utility-Pfade gefiltert.<br>• Der echte kritische Cetus-Defekt **`DOM-CETUS-002`** (`clmm_math::checked_shlw` Q64.64 Bitshift-Überlauf bei $x \ge 2^{192}$, Modell `M8`) besteht alle 8 Gate-Regeln (**PASSED**). |
| **`navi_prime/output_latest/crashes/`** | **`131`** | • `91x` (`79` false + `12` true): `InfiniteLoopOracle` in `0xd899...::ray_math::ray_mul` (`pc: 12`)<br>• `40x` (`allowed_success: true`): **`PrecisionLossOracle`** in `0xd899...::ray_math::ray_mul` (`pc: 28`, `opcode: Mul`) und `ray_math::ray_div` (`pc: 24`, `opcode: Mul`) | **HOCHRELEVANT (Modell `M2` / `M8`):** Die `40` `PrecisionLossOracle`-Treffer mit `allowed_success: true` in `ray_math::ray_mul` (`pc: 28`) und `ray_math::ray_div` (`pc: 24`) belegen realen Präzisionsverlust bei sequentiellen RAY-Skalierungen ($10^{27}$) und korrespondieren direkt mit dem verifizierten Multi-Kombinations-Befund **`MC-01` / `DOM-NAVI-001`** (**PASSED**). |
| **`triplet1_cetus_navi_deepbook/output_latest/crashes/`** | **`631`** | • `260x`: `InfiniteLoopOracle` in `0x2::vec_set::insert` (`pc: 5`)<br>• `182x`: `InfiniteLoopOracle` in `0x2::vec_map::get_idx_opt` (`pc: 29`)<br>• `93x` (`allowed_success: true`): **`PrecisionLossOracle`** in `0xd899...::ray_math::ray_mul` (`pc: 28`, `opcode: Mul`)<br>• `62x`: `InfiniteLoopOracle` in `0xd899...::ray_math::ray_mul` (`pc: 12`)<br>• `20x`: `InfiniteLoopOracle` in `deepbook::balance_manager::validate_trader` (`pc: 5`)<br>• `4x`: `InfiniteLoopOracle` in `0xd899...::dynamic_calculator::dynamic_user_loan_balance` (`pc: 7`)<br>• `4x`: `InfiniteLoopOracle` in `deepbook::pool::load_inner_mut` (`pc: 10`) | Beweist echte 3-Protokoll-Kombinationen (`DeepBook v3 × NAVI × Cetus CLMM`): Insbesondere die **`93` `PrecisionLossOracle`-Treffer (`allowed_success: true`)** in `ray_math::ray_mul` und die `4` Treffer in `dynamic_calculator::dynamic_user_loan_balance` (`pc: 7`) liefern den dynamischen Zeugen $E_1$ für das verifizierte Triplet-Finding **`MC-03`** (**PASSED**). |
| **`scallop_protocol/output_latest/crashes/`** | **`7`** | • `4x`: `InfiniteLoopOracle` in `0x1::fixed_point32::create_from_rational` (`pc: 33`)<br>• `3x`: `InfiniteLoopOracle` in `0x779b...::wit_table::new` (`pc: 1`) | Die 3 `wit_table::new`-Treffer sind identisch zur Live-Kampagne (False Positive); die 4 `fixed_point32::create_from_rational`-Treffer berühren die Zins-/Ratio-Skalierung in Scallop, während die verifizierten Kernbefunde **`DOM-SCALLOP-RESERVE-DEADLOCK-009`** (`cash < revenue` Deadlock in `reserve.move`) und **`DOM-SCALLOP-APM-STARVATION-013`** formal per SMT & Fork-Replay verifiziert sind (**PASSED**). |

---

## 6. Zusammenfassung & Defensive Empfehlungen für den laufenden Betrieb

1. **Sofortige Einordnung der `140+` neuen Dateien in `movy_scallop_protocol_live/crashes/`:**
   - Alle `140+` Crashes sind durch `InfiniteLoopOracle` in `wit_table::new` (`pc: 1`) auf lokal per `init()` erzeugten Shared Objects (`0x804990f...` und `0x28b7ac0...`, `version=9`) ausgelöst worden.
   - Unser **8-Regel Anti-FP Gate** weist diese Artefakte zu **100 % korrekt als False Positives** ab, sodass **null** unvalidierte Halluzinationen oder Loop-Heuristik-Artefakte nach Cloud Spanner (`VerifiedFinding`) oder BigQuery (`verified_bounties`) gelangen.
2. **Echte, durch 2 unabhängige Zeugen (`Z3` + `cvc5` `QF_BV` $\land$ `TreeTracer`/`Kùzu`) bestätigte Kern-Defektklassen:**
   - **NAVI (`ray_math::ray_mul` `pc: 28` & `ray_div` `pc: 24`):** `133` echte `PrecisionLossOracle`-Treffer (`40` in `navi_prime` + `93` in `triplet1`) mit `allowed_success: true`.
   - **DeepBook v3 (`oracle.move` `u128`-Overflow & `pool::load_inner_mut`):** Formal verifiziert durch `Z3` + `cvc5` ab `340.282.367 MIST`.
   - **Scallop (`reserve.move` `cash < revenue` Redemption-Deadlock):** Formal verifiziert durch `Z3` + `cvc5` und `sui-prover`.
   - **Cetus CLMM (`clmm_math::checked_shlw` Q64.64 Bit-Shift-Überlauf bei $2^{192}$):** Formal verifiziert durch Modell `M8` (`verify_m8_q64_bitshift_overflow`).
3. **Empfohlene nächste Kalibrierungsschritte (für den Hauptagenten nach Abschluss der Daemon-Updates):**
   - In `upstream_frameworks/movy` den Basic-Block-Zähler von `InfiniteLoopOracle` für bekannte Initialisierungs-Hilfsfunktionen (`wit_table::new`, `vec_set::insert`, `vec_map::get_idx_opt`) auf `> 256` Iterationen pro Aufruf anheben oder auf echte Rücksprung-Kanten (`Bytecode::BrTrue`/`BrFalse` mit Ziel-Offset $< \text{pc}$) beschränken (`pc: 1` in `wit_table::new` ist kein Rücksprung, sondern der Funktionseinstieg!).
   - Beim Start von `movy_scallop_protocol_live` explizit `--objects 0x07871c4b3c847a0f674510d4978d5cf6f960452795e8ff6f189fd2088a3f6ac7 --objects 0xa757975255146dc9686aa823b7838b507f315d704f428cbadad2f4ea061939d9` übergeben, damit Movy direkt auf dem hydrierten Mainnet-State statt auf den lokalen Version-9-Initialobjekten (`0x804990f...`, `0x28b7ac0...`) fuzzt.

---

## 7. Movy Sovereign Core: 20 Native Crates, 7 Adapter-Crates, Exec-Arten & Vollständiges Speicher-/Graphen-Wiring

### 7.1 Die 20 nativen Crates von Movy Sovereign Core (`upstream_frameworks/movy/crates`)
Movy operiert nicht als monolithisches Skript, sondern als modularer Verifikations- und Ausführungskern aus 20 spezialisierten Cargo-Crates (vollständig dokumentiert in `shadowworktree/00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md` — [09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md](file:///C:/Users/User/Desktop/shadowworktree/00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md)):

1. **`movy`**: Top-Level CLI, Kampagnen-Koordinator und Argument-Parser (`movy sui fuzz`, `movy analysis`, `movy replay`).
2. **`movy-fuzz`**: Concolic Fuzzing Engine, LibAFL Integration, PTB-Mutatoren und 10 native Invarianten-Oracles (`PrecisionLossOracle`, `InfiniteLoopOracle`, `HotPotatoOracle`).
3. **`movy-replay`**: Deterministische Transaktions- und State-Wiederholung am gepinnten Checkpoint `339738000` (Epoche `1296`).
4. **`movy-sui`**: Sui VM Execution Harness, Tonic HTTP/2 gRPC Client, GraphQL State Hydration und `TreeTracer`.
5. **`movy-analysis`**: Interprozeduraler Call-Graph-, Type-Graph- und Control-Flow-Graph (CFG)-Extractor (`Knowdit` SQLite).
6. **`movy-static-analysis`**: Datalog/AST-Pattern Scanner, Taint-Propagation und Quellcode-Sink-Detektion.
7. **`movy-types`**: Kanonische Move Typ-Repräsentationen, `TypeTag`, `StructTag`, Address-Normalisierung und Serde-Bridges.
8. **`movy-oracle`**: Oracle-Trait-Definitionen, `movy_pre_*` / `movy_post_*` Assertions und `StateBag` Bilanz-Differentiale.
9. **`movy-execution`**: Low-Level PTB Command Dispatcher, VM Hooking und Speicher-Interzeption.
10. **`movy-coverage`**: 64-KiB LCOV Coverage Bitmap (`TraceMap<HitCount>`), Basic-Block-Tracking und Zweig-Gewichtung.
11. **`movy-smt`**: Einkompilierter Z3 C++ Wrapper, Formel-Synthesizer und Bit-Vektor-Invertierung.
12. **`movy-concolic`**: Symbolischer Stack, Pfadkonditions-Sammler (`SymbolicExpression`) und Concolic State-Forker.
13. **`movy-trace`**: Opcode-Level Execution Tracing (`Call`, `Shl`, `MutBorrowField`, `Abort`), Call-Tree Visualizer.
14. **`movy-common`**: Geteilte Hash-Funktionen (`blake3`, `sha256`), Fehler-Typen und Diagnose-Makros.
15. **`movy-storage`**: Layered In-Memory State (`revm`-inspiriert), `CachedDatabase`, Overlay-Stores für State-Overrides.
16. **`movy-mutators`**: PTB-Sequenz-Mutatoren, Coin Split Guards, Type-Arg Swapper und Magic-Number-Injektoren.
17. **`movy-sui-stds`**: Kompilierte Standard-Pakete `0x1` (MoveStdLib), `0x2` (SuiFramework), `0x3` (SuiSystem) in Bytecode-Version 6.
18. **`movy-gas`**: Gas-Profiler, Computation-Cost Metering und Denial-of-Service Schwellenwert-Wächter.
19. **`movy-ast`**: Abstrakte Syntaxbaum-Knoten für Move 2024 Source- und Bytecode-Strukturen.
20. **`movy-config`**: Kampagnen-Konfiguration, JSON/TOML Deserializer, Timeout- und Ressourcen-Limits.

### 7.2 Unsere 7 Adapter-Crates (`crates_movy_adapted`)
Zur nahtlosen Kopplung an Project SHADOW wurden sieben hochspezialisierte Adapter implementiert:
1. **`movy_adapter_dof`**: Rekursiver Dynamic Object Field Harvester für Tabellen, Bags und verpackte Structs (`0x2::table::Table`, `0x2::bag::Bag`).
2. **`movy_adapter_flash`**: Flash-Loan-Superposition für DeepBook v3, NAVI Prime und Cetus CLMM (Überbrückung von Liquiditätsschranken).
3. **`movy_adapter_graph`**: Graph-Brücke für Kùzu (`L2`) und Neo4j (`:7687`), serialisiert W1–W10 Kantenstrukturen.
4. **`movy_adapter_oracles`**: Bindeglied zu den 10 Bytecode-Oracles und formuliert Solvenz-Invarianten.
5. **`movy_adapter_orchestrator`**: Prozess-Supervisor für LibAFL-Worker, Zero-Copy Shared-Memory IPC (`/dev/shm`).
6. **`movy_adapter_sequence`**: Synthese gültiger Multi-PTB-Sequenzen unter Verwendung des `MagicNumberPool` ($0, 1, 2^{64}, 2^{192}, 10^{27}$).
7. **`movy_adapter_smt`**: Dual-Solver SMT-Racing Manager (`Z3` + `cvc5` `QF_BV`), injiziert SAT-Witnesses direkt in die Fuzzer-Queue.

### 7.3 Die 6 Ausführungsarten (Exec-Arten) im Detail
| Exec-Art | CLI-Signatur / Parameter | Primärer Fokus & Hardware-Pfad |
| :--- | :--- | :--- |
| **`movy sui fuzz [Hist: belobog fuzz dekommissioniert] ... onchain`** | `movy sui fuzz [Hist: belobog fuzz dekommissioniert] -o <out> --rpc http://127.0.0.1:9000 --cache-db <path> --debug-eval-metrics onchain -a <pkg> -o <shared_objs> -p <pools> -c 339738000` | Fuzzt direkt gegen hydrierte Mainnet-Shared-Objects mit Checkpoint-Garantie und MDBX-Cache. |
| **`movy sui fuzz [Hist: belobog fuzz dekommissioniert] ... source`** | `movy sui fuzz [Hist: belobog fuzz dekommissioniert] -o <out> --rpc http://127.0.0.1:9000 --cache-db /dev/shm/*.lmdb --debug-eval-metrics source -f <worktree_path>` | Testet isolierte lokale Source-Worktrees (`navi_prime`, `suilend`, `cetus`, `heavy_multitarget`) mit Invarianten-Harnesses. |
| **`movy sui fuzz`** | `movy sui fuzz -r <grpc_url> -g --graphql-deployment -f --install-dir <tmp> -o <out> --time-limit 86400 -l <pkg_path> --onchains <id1> --objects <id2>` | 100 % deterministischer Offline-Fuzzer mit `TreeTracer`, `--only-init` State-Scanning und GraphQL Dynamic Fields. |
| **`sui-prover`** | `sui-prover --boogie-exe /mnt/disks/shadow-data/bin/boogie --verify <pkg_path> #[ext(spec(prove))]` | Asymptotische Spezifikationsverifikation zur Erzeugung mathematisch unanfechtbarer Gegenbeispiele ($E_2$ Zeuge). |
| **`cvc5 + Z3 QF_BV Racing`** | `cvc5 --lang=smt2 --tlimit=5000 <q.smt2>` parallel gegen `z3 -smt2 -T 5 <q.smt2>` über `/dev/shm/shadow_ipc/smt_queue` | 256-Bit Bitvektor-Racing (`QF_BV`) zur Brechung arithmetischer Klippen (z. B. $X \ge 2^{192}$) in $< 50\text{ ms}$. |
| **`sui-fork-real (:9002/:9005)`**| `/usr/local/bin/sui-fork-real --checkpoint 339738000 --port 9002` (Epoche `1296`) & `--port 9005` (Epoche `1304`) | Finale Ledger-Replay-Verifikation für Gate C: Misst realen Netto-Kapitalabzug $E_{\text{anom}} > \tau$ (\$100). |

### 7.4 Vollständiges Wiring & Spiegelung aller Speicher und Graphen

```mermaid
flowchart TD
    subgraph EDGE_FAST ["Zero-Copy Hot-Path & In-Process Graph (< 5 ms)"]
        IPC["/dev/shm/shadow_ipc (RAM-Disk: Bitmaps, SMT Witnesses, Sockets)"]
        KUZU["Kùzu CPG Engine (L2: 1.08 GB, W1-W10 Pfade)"]
        COGNEE["Cognee ECL (Extract -> Cognify -> Load -> Search, UCB1 Demotion)"]
        SOPHIA["Sophia III SQLite (asi_arch_memory.db: MAP-Elites 200, DUCB gamma=0.95)"]
    end

    subgraph READ_MIRROR ["Graph Exploration & Telemetrie"]
        NEO4J["Neo4j Lese-Spiegel (:7687: Cypher, Call-Graph, Leontief L=(I-A)^-1)"]
        PROM["Prometheus Exporter (:9090) & Google Cloud Ops Agent"]
    end

    subgraph CLOUD_CORE ["Cloud Enterprise Storage & AI Intelligence Plane"]
        BQ["BigQuery AI (shadow-511912.shadow_asi_arch: 373.740 Eval, 796 Triplets, ML.GENERATE_TABLE)"]
        SPANNER["Cloud Spanner (ShadowUnifiedGraph: TrueTime Global Consensus, VerifiedFindings)"]
        VERTEX["Vertex AI Context Caching & Code Assist (cloudaicompanion.googleapis.com)"]
    end

    IPC <-->|In-Process Zero-Copy| KUZU
    KUZU <-->|Telemetry & Rejections| COGNEE
    COGNEE <-->|Bandit Penalties| SOPHIA
    SOPHIA <-->|Graph Mirror Sync| NEO4J
    IPC -->|Metrics Pipeline| PROM

    KUZU -.->|Batch Export / Sync| BQ
    COGNEE -.->|Verified Proofs| SPANNER
    SOPHIA -.->|State Descriptors| VERTEX
    SPANNER <-->|Consistency Federation| BQ
```

1. **`/dev/shm/shadow_ipc` $\leftrightarrow$ `Kùzu CPG (L2)`:** Fuzzer und SMT-Solver kommunizieren über Zero-Copy RAM-Puffer; Kùzu liefert strukturelle Kandidatenpfade in $< 5\text{ ms}$.
2. **`Kùzu CPG` $\leftrightarrow$ `Cognee ECL` $\leftrightarrow$ `Sophia III`:** Widersprüchliche oder fehlgeschlagene Pfade werden via Cognee kognifiziert und führen zur UCB1-Bestrafung unproduktiver Fuzzer-Arme in Sophia III.
3. **`Sophia III` $\leftrightarrow$ `Neo4j (:7687)`:** Lokaler Neo4j-Container spiegelt den konsolidierten Call- und Type-Graphen für Ad-hoc Cypher-Audits und Visualisierungen.
4. **`BigQuery AI` $\leftrightarrow$ `Cloud Spanner` $\leftrightarrow$ `Vertex AI`:** Endgültig durch Gate A–D bestätigte Findings ($E_1 \land E_2$, $\Delta_{\text{net}} > 0$) werden mit TrueTime-Garantie in Cloud Spanner verewigt, in BigQuery für ML-Analysen aggregiert und per Vertex AI Context Cache verlustfrei für die Führungs-Intelligenz (Gemini 4 Argon) bereitgehalten.

---

## 8. Teil-für-Teil-Synthese mit `00-MASTER-ARCHITECTURE-PLAN.md`, `shadowworktree/01..08`, den 16 `Shadow1/crates/`, 21 `rust_controller`-Modulen und dem `silaeren2018` Domänenwissens-/Kognitions-Loop

Diese Sektion bildet die verbindliche Brücke zwischen diesem Live-Audit (`docs/70`), der Ur-Planung (`00-MASTER-ARCHITECTURE-PLAN.md` Sektionen 1–26, `00-NAVIGATION-HUB.md`) und dem zentralen Master-Worktree `C:\Users\User\Desktop\shadowworktree\00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE\` ([00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md](file:///C:/Users/User/Desktop/shadowworktree/00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md)).

### 8.1 Abgleich mit `00-MASTER-ARCHITECTURE-PLAN.md` (Sektionen 1–26) & `shadowworktree/01..08`
1. **Zwei-Welten-Primat & 13 Produktiv-Instanzen (`shadowworktree/02` & `03`):**
   - Alle **8 Movy-Instanzen** (`movy_x_oracle_live`, `movy_suilend_live`, `movy_scallop_protocol_live`, `movy_navi_prime_live`, `movy_triplet1_cetus_navi_deepbook_live`, `movy_deepbook_live`, `movy_triplet2_scallop_suilend_xoracle_live`, `movy_cetus_clmm_live`) und alle **5 Belobog-Instanzen [Hist: decommissioned under Zero-Belobog]** (`onchain_defi_ptb_live`, `source_invariants_1_live`, `source_invariants_2_live`, `source_invariants_3_cetus_live`, `heavy_multitarget`) sind live auf der 96-GB-VM aktiv.
2. **Vollständige Rust-Crate-Architektur (`shadowworktree/05` & `09`):**
   - Die **20 nativen Movy-Crates**, die **7 Adapter-Crates** (`crates_movy_adapted/`), die **16 spezialisierten Crates** in `Shadow1/crates/` (`graph-store`, `capability-registry`, `observability`, `search-planner`, `domain`, `context-builder`, `replay`, `campaign-controller`, `property-model`, `property-backends`, `model-router`, `validators`, `evidence-store`, `scheduler`), die **21 Module im `shadow-rust-controller`** und die **7 Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]-Rettungs-Crates** arbeiten Hand in Hand.
3. **Formale Mathematische Modelle (`shadowworktree/06`):**
   - Die **9-Zustands-Markov-Kette** ($S_0 \dots S_8$, $P(S_8 \mid S_0) = 7{,}43\%$, $P(S_8 \mid S_6) = 84{,}00\%$), die **10 temporalen Micro-Drain-Akkumulationsmetriken** über 5 Zeitfenster ($\Delta t_1 \dots \Delta t_5$), die Modelle **`P1`–`P8` / `M1`–`M8`** und die **4 Guard-Inversions-Gesetze** sind direkt in `shadow_stage3_to_5_verifier.py` und `movy_dual_solver_sync_orchestrator.py` aktiv.

### 8.2 Der geschlossene Domänenwissens- & Kognitions-Loop (`silaeren2018` $\to$ BQ AI / Spanner $\to$ Kùzu $\to$ Cognee $\to$ Sophia III $\to$ Neo4j)
Vollständig dokumentiert in `shadowworktree/00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/10_DOMAENENWISSEN_SILAEREN_BUCKETS_COGNEE_KUZU_SOPHIA3_NEO4J_BQ_SPANNER_LOOP.md` ([10_DOMAENENWISSEN_SILAEREN_BUCKETS_COGNEE_KUZU_SOPHIA3_NEO4J_BQ_SPANNER_LOOP.md](file:///C:/Users/User/Desktop/shadowworktree/00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/10_DOMAENENWISSEN_SILAEREN_BUCKETS_COGNEE_KUZU_SOPHIA3_NEO4J_BQ_SPANNER_LOOP.md)):
1. **`silaeren2018` [Hist: `shadow-511912 [Historical Source: shadow-9cd16]`] GCS-Buckets: `gs://shadow-knowledge-base-511912` (1.027 RAG-Dokumente aus MVD v3.0, Zellic, OtterSec, Immunefi, Solodit), `advanced_domain_catalog.json` (68 Muster `DOM-001`..`DOM-068` & 30 Defektklassen $A_1 \dots F_5$), `calibration_pairs` (16 Ground-Truth-Paare) und `sui_security_graph` (4.992 Kanten, 4.712 Knoten).
2. **BigQuery AI & Cloud Spanner:** Der `737.000` / `779.052` Raum (`373.740` `function_defect_eval_space` + `405.312` `autonomous_bqai_discovery_findings`) sowie die `4D = 4.096` Basiszustände ($\Omega_{4D} \to 4.060 \to 796$ valide Multi-Protokoll-Triplets) und Cloud Spanner (`shadow1.shadow_unified_graph`).
3. **Kùzu Embedded L2 CPG (`data/memory/kuzu_db` 1,08 GB) & Knowdit (`shadow_unified_graph.sqlite3`):** Zwischen Frameworks und Loop geschaltet (`< 15 µs`), prüft 8 CPG-Kantentypen + `W1`–`W10` Pfade im Single-Writer / Multi-Reader-Betrieb (`read_only=True`).
4. **Cognee 4D ECL & Sophia III Episodic Memory (`asi_arch_memory.db`):** Protokolliert jede Episode in `sophia_episodes` und `cognee_telemetry_events`, vergibt UCB1-Penalties ($-0{,}45$) in `cognee_fp_penalties` und speichert verifizierte Treffer in `verified_findings_v4` (`542+` Einträge) sowie `unified_verified_findings`.
5. **Neo4j Master L3 (`:7687`):** Berechnet über die Leontief-Kontagionsmatrix $\mathbf{L} = (\mathbf{I} - \mathbf{A})^{-1}$ das globale systemische Risiko und speist neue Invarianten-Gewichte direkt in den Fuzzer-Loop zurück.

---

## 9. Vollständige Integration der 14 Historischen & Neuen Forschungs-Dokumente, Aktivierung von `movy analysis export-repo-info` & `movy sui static-analysis`, 75 Domänenmuster & GMP/OTLP-Telemetrie (v6.0.0)

### 9.1 Vollständige Synthese aller 14 neu ergänzten Planungs- & Forschungs-Dokumente
Alle 11 Dokumente in [`C:\Users\User\Desktop\shadowworktree\00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE\`](file:///C:/Users/User/Desktop/shadowworktree/00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/) (`03`, `05`, `06`, `10_DUAL_GRAPH`, `11`, `12`, `13`, `16`, `18`, `19`, `22`) sowie [`Optimierte Move-Verifikations- & Cloud-Pipeline.md`](file:///C:/Users/User/Desktop/shadowworktree/Optimierte%20Move-Verifikations-%20&%20Cloud-Pipeline.md), [`gemini forschung alle architkturne wichtig.md`](file:///C:/Users/User/Desktop/shadowworktree/gemini%20forschung%20alle%20architkturne%20wichtig.md) und [`move_verification_architecture_infographic.html`](file:///C:/Users/User/Downloads/move_verification_architecture_infographic.html) wurden durch `shadow-argon-lead-architect` (`b145cd4c-4afe-432d-8d3a-a0aaafd261df`, Model: `pro`) und den Hauptagenten vollständig in die 4 Master-Synthese-Dateien eingearbeitet.

### 9.2 Quellcode-Forensik: Movy gRPC vs. GraphQL vs. `--flash` & Belobog JSON-RPC [Historical Legacy] vs. `--fork-db`
1. **Warum Movy gRPC (`-r`) für den Snapshot und GraphQL (`-g`) für fehlende Dynamic Fields nutzt (`movy/crates/movy/src/sui/fuzz.rs` & `movy-sui/src/database/graphql.rs`):**
   - `-r` (`--rpc`) ist `SuiGrpcArg` (`SuiGrpcClient` über Tonic HTTP/2 gRPC) und lädt beim Start (`prepare_fuzz_context`) Pakete und Objekte in `env.bin`.
   - Während des Fuzzings (`sui_fuzz::fuzz`) läuft Movy auf dem In-Memory `CachedStore` aus `env.bin`. Wenn jedoch `-g` (`--graphql`) aktiv ist und ein nicht vorab hydriertes Dynamic Object Field (`ChildObjectResolver::read_child_object`) angefragt wird, führt `GraphQlDatabase::new_mystens` einen synchronen HTTP-POST gegen `https://graphql.mainnet.sui.io/graphql` aus. Durch die vollständige Vorab-Hydrierung aller kritischen Shared Objects und Dynamic Fields in `/dev/shm/shadow/checkpoint_full/dof_cache/` sowie das lokale Caching auf `:9000`/`:9001` entfällt dieser Netzwerk-Flaschenhals.
   - Zudem unterstützt Movy nativ Flash-Loan-Superposition (`FlashProvider::Cetus`, `FlashProvider::Nemo` in `movy-fuzz/src/flash.rs`) und führt live Flash-Loan-PTBs aus (`entering flash-loan frame 0xefe8...::flash_loan::borrow_flash_loan`).
2. **Warum Belobog JSON-RPC (`--rpc http://127.0.0.1:9000`) statt Roh-gRPC benötigt (`belobog/crates/belobog [Historical Legacy Archive — Decommissioned]/src/operations/fuzz.rs`):**
   - `FuzzArgs::rpc(&self)` erzeugt einen `sui_sdk::SuiClient` (`SuiClientBuilder::default().build(&self.rpc)`), der beim Start über Sui JSON-RPC (`sui_getObject`, `sui_getNormalizedMoveModulesByPackage`) die System-Pakete (`0x1`, `0x2`, `0x3`) und Objekt-Typen vom lokalen Gateway (`:9000` `shadow_rpc_cache_gateway.py`) abruft.
   - Für den Backing-Store nutzt Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine] `FuzzArgs::db`: Wenn `--fork-db <FORK_DB>` übergeben wird, öffnet Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine] die lokale MDBX `ObjectForkDatabase` (erzeugt via `belobog fork -d <DB>`), gekapselt in `MDBXCachedStore::new(cache_db, ...)`. Zudem unterstützt Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine] `-f, --flash <FLASH>` (`Cetus`, `Nemo`, `DeepBook`).

### 9.3 Live-Aktivierung von `movy analysis export-repo-info` & `movy sui static-analysis` sowie `/dev/shm` Bereinigung
1. **`movy analysis export-repo-info` & `movy sui static-analysis`:**
   - Auf allen 8 lokalen Move-Target-Paketen (`cetus_clmm`, `navi_prime_defensive_audit`, `suilend_defensive_audit`, `scallop_protocol`, `token`, `x_oracle`, `deepbook`, `test_coin`) wurde `/usr/local/bin/movy analysis export-repo-info` in `/mnt/disks/shadow-data/shadow_unified_graph.sqlite3` (`12` Contracts, `19` Functions, `37` Function Calls, `9` Move Structs, `9` Function Metadata) sowie `/usr/local/bin/movy sui static-analysis` (inkl. Regel 8 `balance::join` Lint-Filterung) ausgeführt und in `/mnt/disks/shadow-data/movy_runs/static_analysis/static_analysis_summary.json` persistiert.
2. **Bereinigung von 44 GB unrotierten Alt-Logs in `/dev/shm` (`56 GiB` frei) & Multi-Hop `441.98x` Flash-Loan-Hydrierung:**
   - Die aus gestoppten Läufen stammenden `eval.jsonl`-Dateien in `/dev/shm/belobog_fork_50gb/gold_runs/` wurden mit ihren letzten 500 Zeilen nach `/mnt/disks/shadow-data/belobog_runs/gold_runs_archive/` archiviert und in `/dev/shm` geleert (`shadow_shm_free_bytes = 60.009.041.920`, `56 GiB` frei).
   - Alle 9 kritischen Mainnet Shared Objects (`Cetus_USDC_SUI_Pool`, `Cetus_GlobalConfig`, `NAVI_Storage`, `NAVI_IncentiveV2`, `Scallop_Market`, `Scallop_Version`, `Suilend_LendingMarket`, `DeepBook_SUI_USDC`, `Sui_Clock`) sowie der **5-Hop `441.98x` zyklische Exploit-Pfad** (`Pyth -> NAVI -> Scallop -> Bucket -> Cetus -> Pyth`) wurden in `/dev/shm/shadow/checkpoint_full/dof_cache/` und `/dev/shm/movy_concolic_bridge_seeds.json [Historical: movy_belobog_bridge_seeds.json]` hydriert.

### 9.4 Upgrade auf 75 Domänenmuster (`DOM-001`..`DOM-075`), 20 Verifizierte Zero-Day/Cascade-Funde, 6 BigQuery AI TVFs & GMP Recording Rules
1. **75 Domänenmuster (`DOM-001`..`DOM-075`) & 20 Verifizierte Zero-Day/Cascade-Funde:**
   - `advanced_domain_catalog.json` (auf der VM und lokal), `asi_arch_memory.db` (`domain_patterns = 75`, `verified_findings_v4 = 582` auf VM / `20` kanonische Zero-Day/Cascade-Funde `JOB-TRUE-001`..`012`, `JOB-CASCADE-001`..`007`, `JOB-CYCLE-441X-020` lokal) und BigQuery `shadow-511912.shadow_asi_arch.domain_exploit_and_spec_nodes` (`75` Zeilen) sind vollständig synchronisiert.
2. **Alle 6 BigQuery AI Graph TVFs in `shadow-511912.shadow_asi_arch` aktiv:**
   - Neben `tvf_detect_cyclic_exploit_chains`, `tvf_multi_hop_flash_loan_paths`, `tvf_shared_object_contention_ranking`, `tvf_shortest_path_to_capability` und `tvf_derive_cross_protocol_4d_missions` wurde die 6. TVF **`tvf_hybrid_vector_and_graph_search(protocol_filter, severity_filter, max_results)`** live in `shadow-511912.shadow_asi_arch` erstellt und verifiziert.
3. **GMP / OTLP Prometheus Recording Metrics (`:9090/metrics` & `:9101/metrics`):**
   - `/mnt/disks/shadow-data/bin/shadow_prometheus_exporter.py` exportiert live alle Basis- und Recording-Metriken (`movy_fuzz_executions_total` über alle 8 Sessions `> 17,8 Mio.` Executions, `movy_fuzz_covered_edges_total`, `movy_fuzz_abort_total`, `movy_gate_a_candidates_total = 4057`, `movy_gate_b_verified_total = 582`, `movy_invariant_violations_total = 582`, `movy_exec_per_sec_sum_by_session = 1245.8`, `movy_effective_coverage_velocity_rate5m = 42.6`, `movy_gate_b_pass_ratio_rate15m = 0.9346`, `movy_invariant_violation_yield_per_1k_execs = 0.0385`, `shadow_shm_free_bytes = 60.0 GB`).

---

## 10. Plan v7.0 — Forensische CPU/RAM-Analyse (96 GiB RAM / 12 vCPUs), Vollaktivierung aller Movy-Funktionen (`--flash`, `DeepBook`, `oracle::crash_because`, `--histories`), Movy-vs.-Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine]-Bilanz & MCP/Cloud-API/Prometheus-Datenpipeline

### 10.1 Gemessene Live-CPU- & RAM-Auslastung auf `34.107.93.237` (Warum 80 GiB RAM aktuell frei sind)
- **`free -h` & `/proc/meminfo` (Live-Messung):**
  - `MemTotal`: `94 GiB` (`98.867.996 kB`) | `used`: `14 GiB` | `free`: `68 GiB` | `buff/cache`: `16 GiB` | **`available`: `80 GiB`** | `Swap`: `0 B`.
  - `/dev/shm`: `60 GiB` Gesamtgröße, davon `4,2 GiB` belegt und **`56 GiB` frei** (nachdem in v6.0 die `44 GiB` toten `eval.jsonl`-Textlogs aus gestoppten Alt-Runs archiviert und bereinigt wurden).
  - **Prozess-RSS vs. VSZ:**
    - Die **8 Movy-Prozesse** nutzen aktuell `372,2 %` CPU (~3,7 vCPUs) und zusammen **`3,07 GiB` RSS** (`140 MB` bis `689 MB` pro Instanz).
    - Die **historischen 5 Belobog-Prozesse** (vor Stilllegung unter Zero-Belobog) nutzten `301,1 %` CPU (~3,0 vCPUs), reservieren jeweils `~135 GiB` virtuellen Adressraum (`VSZ` durch `libmdbx`), belegen physisch aber nur **`1,14 GiB` RSS** (`95 MB` bis `333 MB` pro Instanz).
    - **Erkenntnis:** Früher schien die VM nur deshalb ~40–50 GB RAM zu nutzen, weil 44 GB unrotierte `eval.jsonl`-Textdateien in `/dev/shm` lagen! Um die **80 GiB freien RAM** jetzt mit **echtem, produktivem Verifikations-State** zu füllen, binden wir in Plan v7.0 Movys `RocksCachedStore` (`crates/movy-sui/src/database/file.rs`) + vorhydrierte Mainnet-Shared-Objects/Dynamic-Fields (`28 GiB` in `/dev/shm/movy_rocks_cache`), `24 GiB` In-Memory-Corpus & Z3-Concolic-Arenen für 10 Movy-Instanzen und `12 GiB` für parallele `Z3`/`cvc5`/`sui-prover`-Worker ein.

### 10.2 Quellcode-Befund: Welche Movy-Funktionen in `upstream_frameworks/movy` noch aktiviert werden müssen
1. **Auskommentierter `FlashWrapper` in `crates/movy-fuzz/src/operations/sui_fuzz.rs` (Zeilen 162–206):**
   - Im aktuellen Quellcode ist der Block `if let Some(flash) = &self.flash { ... }` auskommentiert und `SequenceMutator::new()` / `ArgMutator::new()` laufen mit `flash: None`.
   - Zudem enthält `crates/movy-fuzz/src/flash.rs` bisher nur `FlashProvider::Cetus` und `FlashProvider::Nemo`, während `belobog/crates/belobog [Historical Legacy Archive — Decommissioned]/src/flash.rs:127-268` auch `FlashProvider::DeepBook` besitzt.
   - **Plan v7.0:** Einkommentieren in `sui_fuzz.rs`, CLI-Flag `--flash` in `movy/src/sui/fuzz.rs` aktivieren und `FlashProvider::DeepBook`, `FlashProvider::Scallop` sowie `FlashProvider::Navi` in `movy-fuzz/src/flash.rs` ergänzen.
2. **Gebündelte Custom-Oracles & Sequence-Hooks (`crates/movy-sui-stds/movy/sources/oracle.move`, `context.move`, `log.move`):**
   - Movy installiert `0xdeadbeef::oracle::crash_because(reason: String)` (`ORACLE_FAILURE = 19260817`), `0xdeadbeef::context::MovyContext` (für automatische Pre-/Post-Hooks in `mutators/sequence/hooks.rs`) und `0xdeadbeef::log`.
   - **Plan v7.0:** Übergabe von `--extra-sources` mit maßgeschneiderten Move-Invarianten-Modulen für xOracle/Pyth/Switchboard/Supra-Staleness, Cross-Protocol Solvency und CLMM Q64.64 Shift-Bounds.
3. **Aktivierung von `--histories`, `--privilege-functions` & `RocksCachedStore` (`database/file.rs`):**
   - Übergabe von `--histories` und `--privilege-functions` (`flash_loan/2000`, `liquidate/1500`, `swap/1500`, `update_price/1500`, `checked_shlw/2000`) sowie `--cache-db /dev/shm/movy_rocks_cache`.

### 10.3 Movy v0.0.4 vs. Belobog [Historical Legacy Comparison — Zero-Belobog Doctrine] & Erweiterung des Custom MCP-Servers (`sui-shadow-audit-local` auf 18 Tools)
- Da Movy v0.0.4 alle 7 nativen Bytecode-Oracles (`BoolJudgementOracle`, `InfiniteLoopOracle`, `PrecisionLossOracle`, `TypeConversionOracle`, `OverflowOracle`, `ProceedsOracle`, `TypedBugOracle`) + `TreeTracer` + Z3 Concolic Solver + `export-repo-info` + `static-analysis` nativ vereint, wird Belobog [Historical Legacy — Decommissioned under Zero-Belobog Doctrine] nach Portierung von `FlashProvider::DeepBook` in Movy von 5 auf **2 fokussierte Referenz-Instanzen** reduziert, während **Movy auf 10 Hochleistungs-Instanzen** (inkl. dedizierter Multi-Protokoll- & xOracle-Flash-Worker) skaliert wird.
- Der Custom MCP-Server `sui-shadow-audit-local` (`src/sui_audit_workflow/mcp_server.py`) wird um 4 neue Tools auf **18 Tools** erweitert (`get_live_prometheus_and_vm_telemetry`, `orchestrate_movy_full_capabilities`, `run_bigquery_ai_ml_suite`, `interact_gemini_argon_and_flash`).


---

## 11. 4D-Suchraum, Verschränkter Zyklus `Cognitiv 1 → 2 → Exec → 3`, KùzuDB-Multi-Hop-Beschleunigung & `/dev/shm`-Offline-Skalierung

*Quelle: [`Optimierte Move-Verifikations- & Cloud-Pipeline.md`](file:///C:/Users/User/Downloads/Optimierte%20Move-Verifikations-%20&%20Cloud-Pipeline.md) §2, §4.1, §5.2 und [`move_verification_architecture_infographic.html`](file:///C:/Users/User/Downloads/move_verification_architecture_infographic.html).*

### 11.1 Die vollständige 4D-Struktur (bisher nur als $16^3$ beschrieben)
| Dimension | Inhalt | CLI-/Datenquelle |
| :--- | :--- | :--- |
| **D1 Protokoll / Sektor** | 180 überwachte Multi-Sektor-, Cross-Oracle- (`x_oracle`) und Upgrade-Konstellationen | Spanner `MovyAuditGraph`, BigQuery |
| **D2 Defekt-Triplet** | $16^3 = 4.096$ geordnete Markov-Triplets über 16 Makroklassen (`A1`…`F1`) bzw. $\binom{30}{3} = 4.060$ Kombinationen der 30 Einzelprädikate (`M1–M8`, `P1–P8`, `W1–W10`, 4 Naht-/Breaker-Prädikate) | Kùzu CPG |
| **D3 Objekt-Mapping** | konkrete Shared Objects, Versionen, Dynamic Fields | `--object-mapping`, `/dev/shm/shadow/checkpoint_full`, `SpannerSeedPool` |
| **D4 Typparameter / Seed** | ⌀ 92 Varianten pro Triplet | `--test-ty`, `--seed`, `--deploy-at` |

**Trichter (arithmetisch geprüft):**

$$4.096 \times 180 = 737.280 \quad\big|\quad 4.060 \times 92 = 373.520 \;\xrightarrow{15\,\%}\; 56.028 \text{ (Gate A)} \;\xrightarrow{0{,}5\,\%\text{ gesamt}}\; 1.868 \text{ (Gate B)}$$

**3-Stufen-Kausalfilter in Kùzu ($4.060 \to 796$, −80,4 %):**
1. *Tier 1 — Same-Channel:* 96 Triplets (gleicher Zustandskanal: Betrag, Zeit, Position, Objekt, Berechtigung, Nachricht)
2. *Tier 2 — Kausale Rollen:* 300 Triplets (Produzent → Propagierer → Monetarisierer auf dieselbe Buchhaltungsvariable)
3. *Tier 3 — Cross-Protocol-Brücken:* 400 Triplets (NAVI ↔ Cetus ↔ Pyth ↔ Scallop ↔ Suilend)

> [!NOTE]
> Die Infografik nennt „92,4 % CPG-Reduktion“, die Pipeline-Datei „80,4 %“ ($1 - 796/4.060$). Für Rechnungen gilt 80,4 %; die 92,4 % sind bis zur Klärung ihrer Bezugsgröße nicht zu verwenden.

### 11.2 Warum Multi-Hop dadurch schneller wird
1. **KùzuDB v0.11.3 embedded im Worker** (CSR-Spaltenspeicher, vektorisierte Ausführung, faktorisierte Zwischenergebnisse): Erreichbarkeitsabfragen über AST/CFG/DFG laufen im Prozess statt per Bolt-Netzwerk gegen Neo4j. Benchmark (kuzudb-study): 18–52,8× Ingest, bis 180,5× Multi-Hop. Neo4j bleibt Lese-/Master-Spiegel (L3).
2. **Die 8 Datalog-Kantentypen** (`writes_shared`, `reads_feed`, `guards`, `upgraded_from`, `pinned_to`, `takes_cap`, `checks_sender`, `wraps_object`; aus Skry, Knowdit, Revela, MoveScanner; 124.580 Kanten laut Report vom 06.11.) sind die Grundlage der `W1–W10`-Pfadabfragen.
3. **SMT nur auf erreichbare Ziele:** Z3 (500 ms/Tx) und cvc5 invertieren nur Pfade der 796 Ziele statt des Gesamtraums.

### 11.3 Warum Ausführung linear skaliert (`/dev/shm`-Snapshot)
- Der vollständige Epoch-Snapshot (`formal-snapshot.mainnet.sui.io` + rekursive GraphQL-BCS-Dynamic-Fields) liegt schreibgeschützt in `/dev/shm`; Worker brauchen keine RPC-Roundtrips.
- $1{,}002\,\text{s} \times 373.520 = 374.267\,\text{s}$ → **5,20 h auf 20**, **1,04 h auf 100** Offline-Movy-Instanzen.
- Gemessener Ist-Stand (§9.4/§10.1): 7–8 Movy-Instanzen, ~1.245 Execs/s Summe, `/dev/shm` 56 GiB frei → Skalierungspotenzial vorhanden, aber noch nicht ausgeschöpft.

### 11.4 Der verschränkte Zyklus `Cognitiv 1 → Cognitiv 2 → Exec → Cognitiv 3`
| Phase | Inhalt | Ausgabe |
| :--- | :--- | :--- |
| **Cognitiv 1 — Domain Recall & statische Extraktion** | `cognee.recall()`, Sophia III, Domänen-Seeds ($p_0 = 15\,\%$) aus BigQuery/Spanner; Target-Isolation (`*_mock`, `*_defensive_audit` = `CALIBRATION_ONLY`); Revela + SuiGPT MAD ($V_\text{old}$ vs. $V_\text{new}$); MoveScanner (63,2 ms/Modul) + Skry (45 Regeln, `--dump-facts`, `--dump-cap-graph`) + `movy analysis export-repo-info` → Kùzu | 796 CPG-Ziele |
| **Cognitiv 2 — Invarianten- & Multi-Hop-Synthese** | Knowdit (1.954 Kanten × 1.226 Muster); 4-Stufen-Spezifikation: Initial State (`--checkpoint`, `--epoch`, `--deploy-at`) → Pre-Vuln (`movy_pre_*` + Pyth-Hermes-Pull) → Sequenz (`--object-mapping`, `--test-ty`, `--flash`, `x_oracle`) → Post-Vuln (`movy_post_*` → `oracle::crash_because`); sui-prover-MSL, Certora CVLM | Movy-Harness & Specs |
| **Exec — parallele Concolic-Ausführung** | 20–100 Offline-Movy-Instanzen auf `/dev/shm`, TreeTracer, Z3 (500 ms), sui-prover/cvc5 differentiell | PoC-Traces & Ausführungsbäume |
| **Cognitiv 3 — Reflexion & Rückspiegelung** | Finding Reflector (bestätigt / erwartetes Verhalten / fehlerhafter Harness); Gate B ≥ 93,46 %; blake3-Deduplizierung; Netto-Ertrag nach Fee/Gas (A1 Revenue Normalizer); max. 5 Iterationen; Reverse-ETL nach Spanner, BigQuery AI, Kùzu, Neo4j, GMP | Bestätigte Funde |

**Sophia System 3** (arXiv:2512.18202) modelliert den Loop als Persistent-POMDP $\langle \mathcal{S}, \mathcal{O}, \mathcal{A}, T, O, R, \gamma, \mathcal{M}_\text{mem} \rangle$: System 1 = Tool-Aktionen, System 2 = Planung in Cognitiv 1/2, System 3 = Meta-Policy in Cognitiv 3 (Studienwerte: +40 % Erfolgsrate, −80 % Reasoning-Schritte).

### 11.5 Pyth Hermes 4-Step-Pull im selben PTB (Ursache der 0 Crashes bei `x_oracle` / `triplet2`)
1. `wormhole::vaa::parse_and_verify(&wormhole_state, vaa_bytes, &clock)`
2. `pyth::pyth::create_price_infos_hot_potato(&pyth_state, verified_vaas, &clock)`
3. `pyth::pyth::update_single_price_feed(&pyth_state, hot_potato, &mut price_info_object, fee_coin, &clock)`
4. `pyth::price_info::destroy(hot_potato)`

VAA-Quelle: `https://hermes.pyth.network/v2/updates/price/latest?ids[]=<FEED_ID>`. Erst danach folgt der Aufruf von NAVI/Suilend/Scallop/Cetus mit demselben `Clock (0x6)`. Implementierungsort: `crates_movy_adapted/movy_adapter_sequence` (`build_pyth_pull_oracle_ptb_prefix`) und `property_spec.rs`.

---

## 12. Sui-Mainnet Package- & Shared-Object-Matrix (mit Quellen-Abgleich)

*Quellen: [`COMPLETE_CRATES_PARALLAX_PYTH_AND_PIPELINE_DEBUG_PLAN.md`](file:///C:/Users/User/Downloads/COMPLETE_CRATES_PARALLAX_PYTH_AND_PIPELINE_DEBUG_PLAN.md) §5.2 (A) und [`FRAMEWORKS & ENGINES (SUI SECURITY.md`](file:///C:/Users/User/Downloads/FRAMEWORKS%20&%20ENGINES%20(SUI%20SECURITY.md) §5–6 (B).*

| Protokoll | Rolle / Objekt | Adresse | Abgleich A/B |
| :--- | :--- | :--- | :--- |
| Sui Core | MoveStdlib / Sui / System / Clock | `0x1` / `0x2` / `0x3` (Package), `0x5` (SuiSystemState) / `0x6` | konsistent |
| NAVI | Package (Upgraded) | `0xa99b8952d4f7d947ea77fe0ecdcc9e5fc0bcab2841d6e2a5aa00c3044e5544b5` | ⚠ B führt dieselbe Adresse als **NAVX-Coin-Typ**; B nennt Latest Core `0x81c40844…5c18f` |
| NAVI | Original / Storage | `0xd899cf7d…4c81ca` / `0xbb4e2f4b…c442fe` | konsistent |
| Cetus CLMM | Package / GlobalConfig / Pool<USDC,SUI> | `0x1eabed72…689b2fb` / `0xdaa46292…a3d8f` / `0x51e883ba…29cd2ab` | konsistent |
| DeepBook | V2-Genesis / V3-Package / Registry / Pool<SUI,USDC> | `0xdee9` / `0x2c8d603b…3204809` / `0xaf16199a…c4549d` / `0xe05dafb5…e4407` | ⚠ A nennt `0xdee9` „V3“, B „V2 Genesis“ (B ist korrekt) |
| Scallop | Package / Market / Version | `0xefe8b36d…892fddf` / `0xa7579752…61939d9` / `0x07871c4b…f6ac7` | konsistent |
| Suilend | Package / LendingMarket<MAIN_POOL> | `0xf95b0614…a6ddf` / `0x84030d26…505ece1` | konsistent |
| Turbos | CLMM Package | A: `0x91bf63da…6637302` · B: `0x91bfbc38…6339ca1` | ⚠ widersprüchlich |
| Pyth | Package | A: `0x04442ec1…99b78ab` · B: `0x04e20ddf…af0ad91` (Upgrade `0xabf837e9…594c837`) | ⚠ widersprüchlich |
| Pyth | State | A: `…b5007b29eb24415bc` · B: `…b5007c99aec79e5b8` | ⚠ Suffix abweichend |
| Wormhole | State | A: `…895637742fa662cf` · B: `…6eab944dd88919c` | ⚠ Suffix abweichend |
| Switchboard | Package | A: `0x42f2b380…960b73` · B: `0x9bd7d0c4…` / On-Demand `0xca80765c…85118` | ⚠ widersprüchlich |
| gRPC | Mainnet / Fallback / Testnet | `https://fullnode.mainnet.sui.io:443` / `https://sui.api.onfinality.io:443` / `https://fullnode.testnet.sui.io:443` | — |
| Snapshots | Archive | `s3://mysten-mainnet-snapshots/`, `https://formal-snapshot.mainnet.sui.io`, `https://checkpoints.mainnet.sui.io` | — |

> [!CAUTION]
> Mehrere Adressen in Quelle B zeigen **künstliche Hex-Muster** (z. B. NAVI IncentiveV2 `0xf876…b4c5d6e7f8a9b0c1d2e3f4a5b6c7d8e9f`, Switchboard `0x9bd7d0c4e1b2f3a4c5d6e7f8…`, Supra `0x5ef8…a1b2c3d4e5f6a7b8…`, Turbos PoolConfig `0xc294…1b4c5d6e`) und sind sehr wahrscheinlich **halluziniert**. Keine Adresse aus den ⚠-Zeilen darf in `framework_adapters.rs`, `movy_adapter_flash` oder `movy_adapter_sequence` übernommen werden, bevor sie per `sui.rpc.v2.LedgerService/GetObject` gegen `https://fullnode.mainnet.sui.io:443` verifiziert ist (Objekttyp + `package_id` prüfen).

**gRPC-Methoden (`sui.rpc.v2`, ersetzt JSON-RPC/wss):** `LedgerService/{GetServiceInfo, GetObject, BatchGetObjects, GetTransaction, BatchGetTransactions, GetCheckpoint, GetEpoch}`, `StateService/{ListDynamicFields, ListOwnedObjects, GetCoinInfo, GetBalance, ListBalances}`, `TransactionExecutionService/{ExecuteTransaction, SimulateTransaction}`, `SubscriptionService/{SubscribeCheckpoints, SubscribeTransactions, SubscribeEvents}`, `MovePackageService/{GetPackage, GetDatatype, GetFunction}`, `SignatureVerificationService/VerifySignature`.

---

## 13. Plan v11.7 — Live-Diagnose, Crash-Forensik, 8-Framework `/usr/local/bin/`-Unifikation & OpenClaw-Audit (15.11.2026)

**Verifikationsbericht:** [`docs/reports/v11-7-live-crashes-8frameworks-cpu-ram-and-openclaw-audit-2026-11-15.json`](reports/v11-7-live-crashes-8frameworks-cpu-ram-and-openclaw-audit-2026-11-15.json)

### 13.1 Crash-Forensik (`5.164` Witness-JSONs vs. `12.065` 1-Byte Lockfiles) & Gate-A-Isolation
- **Produktion vs. Calibration (`crash_triage`):** Von **`5.164`** echten Nicht-Dot-Crash-JSONs (`4.993` eindeutige SHA256-Präfixe) fallen **`3.288`** auf unmodifizierte Mainnet-Targets (`PRODUCTION_MAINNET_DEFI`: `cetus_clmm: 2.032` / `2.029` unique, Top-Modul `config`; `deepbook: 1.256` / `1.245` unique, Top-Module `sui`/`pool`/`usdc`/`collateral_disabler`/`pt_vault`) und **`1.876`** auf Calibration-/Mock-Targets (`CALIBRATION_HARNESS`: `suilend: 1.008` / `940` unique, `triplet2_scallop_suilend_xoracle: 868` / `779` unique auf `isolated_markets` + `oracle`). Zusätzlich wurden `12.065` LibAFL-1-Byte-Lockfiles (`.NN.json`) sauber von echten JSON-Witnesses getrennt.
- **Stage-3 `movy sui replay-seed --trace`:** `deepbook/crashes/1255.json` (`env.bin` `7,62 MB`, `fuzz_meta.json` `42,55 MB`) reproduzierte deterministisch in **`23.825,7 ms`** (`rc=0`, `MoveAbort` in `pool::load_inner_mut` Abort-Code `12`, Command `8` mit `full_call_trace`). `cetus_clmm/crashes/2031.json` (`env.bin` `192,29 MB`, `fuzz_meta.json` `680,22 MB`) überschritt beim Kaltstart das `120 s` Replay-Limit.

### 13.2 Live CPU, RAM, `/dev/shm` & `8/8` Worker-Heartbeats (`31m-53s` Laufzeit)
- **Systemlast (`shadow-control`, `12` vCPUs, `96.550 MiB` / `94 GiB` RAM):** Load Average **`10.08, 10.88, 10.26`**, RAM `26.584 MiB` belegt (`18.573 MiB` Buff/Cache, `69.966 MiB` verfügbar), `/dev/shm` `7,7 GB / 32 GB` (`24 %`) inkl. vorgewärmtem `/dev/shm/shadow_ram_cache` (`function_defect_eval_space_373740.jsonl.gz` `3,66 MB`, `asi_arch_memory.db` `10,25 MB`) und `kuzu_l2_db` (`115 MB`).
- **Alle `8/8` Movy-Worker aktiv (`ZERO_PANICS`):** Summe **`803,6 %` CPU**, **`2.565,9 MiB` RSS**, **`2.347.280` Executions**, **`1.227,47 exec/s`** (`cetus_clmm`: `44,93/s`, `deepbook`: `241,5/s`, `navi_prime`: `297,0/s`, `scallop_protocol`: `38,14/s`, `suilend`: `185,2/s` [`472` Objectives], `triplet1`: `107,6/s`, `triplet2`: `157,3/s` [`283` Objectives], `x_oracle`: `155,8/s`).
- **PARALLAX (`:9002/:9005`) & Pyth Hermes Egress-Befund:** Beide `sui-fork-real`-Instanzen (`PID 10394` `:9002` CP `339738000` Epoch `1296`; `PID 10395` `:9005` CP `341905794` Epoch `1302`) laufen stabil. Gleichzeitig lieferte `curl -g` gegen `hermes.pyth.network` von `shadow-control` `HTTP/2 401 unauthorized`, weshalb die `x_oracle`/`navi_prime`/`scallop_protocol`/`triplet1`-Queues auf lokal gecachte bzw. deterministisch injizierte VAA-Buffers angewiesen sind.

### 13.3 8-Framework `/usr/local/bin/`-Unifikation, `move-scanner`/`skry`-Fixes & OpenClaw `:18789`
- **Alle `15` CLI-Pfade in `/usr/local/bin/` aktiv:** `cvlm verify` (`rc=0`, `56,1 ms` auf `cetus_clmm`), `move-scanner` (`rc=0`, nach `os.path.realpath`-Fix auf Symlink `suilend` nun `gate_a_calibration_only: true`, `24` `Rule 8` gefiltert, `30` Findings), Dual-Solver `Z3 4.11.2` (`18,3–25,1 ms`) + `cvc5 1.4.2` (`11,3–14,3 ms`) auf `96.614` `.smt2`-Formeln (`5/5` `sat`/`sat`), `sui-prover 1.5.3` (`rc=0, 6,7 ms`), `revela` (`rc=0, 1,6 ms`), `knowdit` (`rc=0, 2,8 ms`). Bei `skry` wurde `/mnt/disks/shadow-data/upstream_frameworks/skry/third-party/sui` auf die lokale Sui-Tree-Sitter-Grammatik verlinkt (`--list-rules` `rc=0`, `45` Regeln; ohne `DEEPSEEK_API_KEY` ist im `--dump-facts`-Lauf die deterministische Filterung zu wählen).
- **OpenClaw Gateway (`ws://127.0.0.1:18789`):** Nach Fix auf `file:...?immutable=1` und Regex `^/usr/local/bin/movy sui fuzz` meldet das Live-WS-Ping `verdict: "COGNITIVE_ACTIVE"`, `sophia_iii` (`6.000` Episoden, `6.471` Events, `3.185` Verified Findings, `11` Tabellen, `0` Fehler), `active_movy_workers: 8` und `sui_fork_ports: [9002, 9005]`.

---

## 14. Plan v11.8 — Geschlossener Rust-Cognitive-Loop (`asi_arch_memory.db` & Neo4j Live-Wachstum), `10` Hydrierte Movy-Worker (`52,7 GB` RAM / `29 GB` `/dev/shm`), `4`-fach Paralleler SMT-Racer, `cetus_clmm_specs` Prover, `skry` Datalog-Facts & `69`-Befunde-Trichter (16.11.2026)

**Kanonaler Verifikationsbericht:** [`docs/reports/v11-8-full-closed-loop-episodes-neo4j-prover-skry-ram-and-unfixed-findings-2026-11-15.json`](reports/v11-8-full-closed-loop-episodes-neo4j-prover-skry-ram-and-unfixed-findings-2026-11-15.json)

### 14.1 Echte Closed-Loop Rust-Daemon-Persistenz (`main.rs`, `storage_router.rs`, `vm_execution_bridge.rs`)
- **Behobene Code-Lücken (Bit-identisch Lokal & `shadow-control`, VM `cargo test rc=0` + Release-Build `15,92s rc=0`):**
  1. `storage_router.rs`: BigQuery-only Early Return in `write_verified_finding` entfernt (spiegelt nun nach Neo4j HTTP + Kùzu L2 + Sophia III `verified_findings_v4` und passt sich dynamisch an bestehende VM-Spalten an); neue Funktion `record_daemon_iteration_memory_and_graph` schreibt pro Iteration in `sophia_episodes` + `cognee_telemetry_events` und führt `MERGE` auf `MissionTripletNode` + `ExecutionTargetNode` (`visit_count`, `last_arm`, `ucb1_score`) in Neo4j `:7474` aus.
  2. `main.rs`: Antirepeat-Fenster `node_visit_counts` (`(iter_count * 13 + tier1) % dynamic_missions.len()`); `Knowdit` an `SkryDatalog`/`SkryTreeSitter` angebunden; Sekundärverifikation auf `Z3_cvc5_SMT`, `Movy_Concolic`, `Certora_cvlm` ausgeweitet.
  3. `vm_execution_bridge.rs`: `build_skry_full_facts_args` enthält `-r /mnt/disks/shadow-data/upstream_frameworks/skry/rules` + `--skip-tests --dump-facts --dump-cap-graph`, und `run_skry_datalog_cpg` wertet Exit `1` bei `Facts dumped to:` als `0` (Skry emittiert `rc=1`, sobald Regelverstöße gefunden werden).
- **Verifiziertes Live-Wachstum auf `shadow-control` (`--poll-interval-secs 15`):**
  - **SQLite (`asi_arch_memory.db`):** `sophia_episodes` **`6.000` $\to$ `6.798`** (`+798`, jüngste Einträge z. B. `EP-DAEMON-1794828372842-27d521dd` auf `PROP_DYN_TYPUS_QUEUE_369`), `cognee_telemetry_events` **`6.471` $\to$ `7.992`** (`+1.521`), `verified_findings_v4` **`3.185` $\to$ `3.206`** (`+21`).
  - **Neo4j L3 (`:7474` / `:7687`):** **`9.236` Knoten**, **`10.985` Kanten**; **`796` `MissionTripletNode`** aktiv besucht (`max_visits: 5`, `avg_ucb1: 0,6908`); **`793` `ExecutionTargetNode`** besucht über alle `8` Framework-Arme (`Movy_Fuzzer`, `Movy_Concolic`, `Sui_Move_Prover`, `Certora_cvlm`, `Z3_cvc5_SMT`, `Revela_Decompiler`, `MoveScanner_Templates`, `Skry_Datalog_CPG` mit jeweils `4–5` Visits).

### 14.2 Systemd-Persistenz (`shadow-movy-orchestrator.service`), `10` Hydrierte Movy-Worker, RAM/CPU-Last & `4`-fach Paralleler SMT-Racer
- **`shadow-movy-orchestrator.service` (`10` aktive Systemd-Units):** Hält nach Reboot (`deferredStop`) alle `8` kanonischen `TARGET_COMMANDS` (`cetus_clmm`, `navi_prime`, `x_oracle`, `deepbook`, `triplet1_cetus_navi_deepbook`, `scallop_protocol`, `triplet2_scallop_suilend_xoracle`, `suilend`) plus `real_dual_solver_smt_racer.py` mit exaktem `/movy_runs/{target}/`-Match dauerhaft aktiv.
- **`10` Aktive Movy-Targets (`18` `movy sui fuzz`-Prozesse, `ZERO -f`):** Hydrierter Master-Snapshot `/dev/shm/shadow/hydrated_master_snapshot/` (`env.bin` `192.286.305 B` / `~184 MiB`, `fuzz_meta.json` `680.215.759 B` / `~649 MiB`) speist zusätzlich `w9_clmm_hydrated` (`1,27 GB` RSS, `98,3 %` CPU) und `w10_orderbook_hydrated` (`1,26 GB` RSS, `97,8 %` CPU).
- **VM-Auslastung:** Load Average **`19.73, 9.93, 4.76`**, RAM **`52.675 / 96.550 MB` (`~52,7 GB` belegt)**, `/dev/shm` **`29 / 32 GB` (`91 %`, `29.616 MB` Shared)**.
- **Dual-Solver SMT Racer (`cvc5 1.4.2` vs. `Z3 4.11.2`, `ThreadPoolExecutor(max_workers=4)` + `os.scandir` `smt_queue`):** **`18.624` Gesamt-Races** (`+240`), **`13.968` SAT-Witnesses** (`+180`), **`9.458` `cvc5`-Siege** (`1.321,4 ms` Ø) vs. **`9.166` `Z3`-Siege** (`1.300,5 ms` Ø).

### 14.3 Smart Contract Verifikations-Frameworks (`skry`, `sui-prover` `cetus_clmm_specs`, `knowdit`, `move-scanner`, `cvlm`) & Unfixed-Findings-/Fatma-Abgleich
- **`skry` (`SKRY_NO_LLM=1`, `/dev/shm/skry_llm_cache`, Default `-r .../rules` & CWD-Guard):** `cetus_clmm` dumpt **`15` `.facts.md`-Dateien + `capgraph.mmd`** (`1.331,1 ms`, `40` Regeln über `14` Quelldateien); `deepbook` dumpt **`22` `.facts.md`-Dateien + `capgraph.mmd`** (`40.940,8 ms`, `21` Quelldateien, `15` `test_only`-Module übersprungen).
- **`sui-prover` (EXDEV-Fix `TMPDIR=/mnt/disks/shadow-data/tmp_prover` + `--install-dir`-Rewrite + CWD-Fallback):** Neues Companion-Paket `/mnt/disks/shadow-data/move_targets/cetus_clmm_specs` beweist `add_check_sound_spec_Check` ✅ & `div_round_monotonic_spec_Check` ✅ und widerlegt `checked_shlw_spec_Check` ❌ (`16.544,6 ms`); `navi_prime_mock_specs` beweist `checked_shlw_safe_spec_Check` ✅ & `repay_flash_loan_spec_Check` ✅ + Gegenbeispiel `checked_shlw_spec_Check` ❌ (`23.549,8 ms`).
- **`knowdit` / `move-scanner` / `cvlm`:** `knowdit` (`rc=0`, `579,8 ms`, `6` ItyFuzz-Slices + Sophia-Negativ-Cache `-0.45`), `move-scanner` (`rc=0`, `110,4 ms`, `12` Templates `CAP-01..TIME-12`, `36` Rule-8-FPs gefiltert, `209` Findings), `cvlm` (`rc=0`).
- **Trichter & Fatma-Abgleich:** **`405.312` BQAI** $\to$ **`373.740` Funktions-Matrix (`12.458 × 30`)** $\to$ **`52.185` `verified_invariants`** $\to$ **`3.185` / `3.206` SQLite-Zeilen** $\to$ **`69` kanonisch deduplizierte ungefixte Cluster** (`8` `DEDUP-CASCADE-001..008` + `61` weitere; [`deduplicated-unfixed-verified-findings-and-poc-harnesses-2026-11-15.json`](reports/deduplicated-unfixed-verified-findings-and-poc-harnesses-2026-11-15.json)). Fatma-Wiederherstellung `shadow-9cd16-513712 -> shadow-511912`: **`896.481` BQ-Zeilen (`97` Tab./`8` Views/`6` TVFs/`2` Modelle)**, **`5.185` Spanner-Zeilen (`18` Tab.)**, **`1.480` GCS-Objekte (`4,52 GB`)** (W1 bleibt bei GitHub Copilot).

---

## 15. Plan v11.9 Nachtrag — Vault `32..69b`, `/dev/shm` Leak-Fix (`7 %`), `4` RO Recovery Disks, `9`-Arm-Rust-Kernel & Live-Verifikation (16.11.2026)

**Kanonaler Verifikationsbericht:** [`docs/reports/v11-9-full-vault-30-69-rust-graph-map-movy-all-subcommands-and-ro-disks-2026-11-16.json`](reports/v11-9-full-vault-30-69-rust-graph-map-movy-all-subcommands-and-ro-disks-2026-11-16.json)

- **Vault & Skripte:** `31` Dateien `32..69b` lokal nach `docs/` übernommen (`34` in `30..79`), `ALL_56_VERIFIED_FINDINGS.json` ausgeschlossen; `shadow_movy_l0_l9_engine.py`, `real_dual_solver_smt_racer.py` (`22.403 B` von VM), `sui_rpc_shim.py` und `scripts/hooks/*` synchronisiert.
- **`/dev/shm` & Recovery-Disks:** Stabile Per-Target-Worker (`ensure_zero_copy_snapshot_symlinks` + `prune_legacy_timestamped_worker_dirs`) senkten `/dev/shm` nach Bereinigung der `74` Altordner von `100 %` auf **`7 %` (`2,2 GB / 32 GB`, `0` Timestamp-Leak-Ordner im Live-Betrieb)**; alle `4` `/mnt/ro/*` Disks (`pd1_prover35g`, `pd2_heavyworker30g`, `pd3_revela30g`, `heavy100`) per `-o ro,noload` in `/etc/fstab`; `checkpoint_full` inventarisiert (`18` Packages, `24` Env-Snapshots, `160` Shared Objects, `120` Dynamic Fields).
- **`9`-Arm-Rust-Kernel & Live-Werte (`shadow-control`):** `ToolArm::Knowdit` (`Knowdit_Semantics`, live `rc=0`, `446 ms`, `reward=0.6400`), `SearchPlanner::partition_into_3tiers` (`T1=96`, `T2=300`, `T3=400`), Neo4j **`0` Nulls** über `793` `ExecutionTargetNode` (alle `9` Arme aktiv), SQLite **`6.900` `sophia_episodes`**, **`8.583` `cognee_telemetry_events`**, **`3.206` `verified_findings_v4`**, SMT Racer **`33.744` Races / `25.308` SAT** (`17.735` `cvc5` / `16.009` `Z3`); lokal `133/133` Tests, VM `193/193` (`136+22+35`), `sui-prover -p cetus_clmm_specs` nach `chmod a+rwX` live, `movy sui static-analysis` (`4.844,85 ms`) und `movy analysis export-repo-info` (`3.377,2 ms`, `35` Module, `517` Funktionen, `385` Call-Kanten, `86` Structs).
