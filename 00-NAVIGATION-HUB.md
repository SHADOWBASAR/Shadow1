# 00-NAVIGATION-HUB: Zentraler Einstiegspunkt für Project SHADOW
**Sui Blockchain Autonomous Bug Bounty & Formal Verification Engine**  
**Projekt-IDs:** GCP `shadow-9cd16` (Primary) / `shadow-511912` (Fallback) | Azure `056f0c00-cda9-4805-8226-ac436a76af0c` (`ersi-resource/ersi`)  
**Lokaler Arbeitsbereich:** `C:\Users\User\Desktop\Shadow1`  
**Letzte Aktualisierung:** 2026-10-30  
**Status:** **Cluster 100% Live (Spot VM 1 Heavy Continuous Fuzzer 32GB RAM / 100% CPU, Spot VM 2 Prover Worker 16GB, Ubuntu PC Central Neo4j 5.26 Server 16GB, Jetson Orin Nano Edge Supervisor 8GB, BigQuery 286 Rows, 56 Verifizierte Zero-Days / $1.850.386.550,50 USD TVL)**  
**Kanonischer Gesamtkatalog aller 56 Zero-Days:** [31_ALL_56_VERIFIED_FINDINGS_COMPREHENSIVE_CATALOG.md](file:///C:/Users/User/Desktop/Shadow1/docs/31_ALL_56_VERIFIED_FINDINGS_COMPREHENSIVE_CATALOG.md)  
**System-Optimierungs- & Anti-FP-Bericht:** [SHADOW_SYSTEM_OPTIMIZATION_AND_ANTI_FP_REPORT.md](file:///C:/Users/User/.gemini/antigravity/brain/ae812c30-8405-4bc4-9b6d-4c2aab933234/SHADOW_SYSTEM_OPTIMIZATION_AND_ANTI_FP_REPORT.md)

---

## 1. Zweck dieses Hubs

Dieses Dokument ist die **kanonische Single-Source-of-Truth und der zentrale Einstiegspunkt** für alle interagierenden KIs, Agenten und menschlichen Entwickler:
- **Antigravity IDE & Chief Scientist (Argon / Gemini 3.1 Pro)**
- **Azure AI Foundry Agents (GPT-6.1 Sol / Astra / DeepSeek-R1)**
- **OpenClaw 24/7 Gateway & Daemon**
- **OpenAI Codex CLI (`@openai/codex`)**
- **Google ADK Swarm Microservices**
- **Menschliche Security Engineers & Operatoren**

> [!IMPORTANT]
> **VIP / PRIMÄRE TECHNISCHE REFERENZDOKUMENTE (UNBEDINGT ZUERST KONSULTIEREN):**
> 1. **[31_ALL_56_VERIFIED_FINDINGS_COMPREHENSIVE_CATALOG.md](file:///C:/Users/User/Desktop/Shadow1/docs/31_ALL_56_VERIFIED_FINDINGS_COMPREHENSIVE_CATALOG.md)**: **Kanonischer Gesamtkatalog aller 56 verifizierten Zero-Days & unbereinigten Sicherheitslücken (v13.0 Master — 56 Zero-Days, $1.850.386.550,50 USD TVL)**: Lückenlose Gesamtdokumentation von JOB-TRUE-001 bis JOB-TRUE-048 sowie der Kaskaden-Triplets. Umfasst NAVI Prime, Scallop Lending, Cetus CLMM, DeepBook v3, Pyth/Switchboard Oracles und Prime Vaults mit exakten Move-Bytecode-Referenzen, Z3 SMT-Modellen und Anti-FP Gate $\Phi_{\text{filter}}$ Beweisen.
> 2. **[30_COMPREHENSIVE_EXPANDED_ZERO_DAYS_AND_VM_PERFORMANCE_AUDIT.md](file:///C:/Users/User/Desktop/Shadow1/docs/30_COMPREHENSIVE_EXPANDED_ZERO_DAYS_AND_VM_PERFORMANCE_AUDIT.md)**: **Kanonischer VM-Performance-, Datenfluss- & 56-Zero-Days Verifikationsbericht (v12.0 Master)**: Umfassende Dokumentation von 4 neuen unbereinigten Schwachstellen im DeepBook Predict & Scallop Lending Subsystem ($353M TVL), Hardware-Auditierung aller 5 Knoten und verifizierter 3.573ms Roundtrip-Datenfluss über Neo4j Master (56 Findings, 489 Combos), BigQuery (286 Rows) und Jetson (110 Zeilen).
> 2. **[29_PRIME_VAULTS_AND_ORACLE_ZERO_DAYS_REPORT.md](file:///C:/Users/User/Desktop/Shadow1/docs/29_PRIME_VAULTS_AND_ORACLE_ZERO_DAYS_REPORT.md)**: **Kanonischer DeepBook Liquidation Vault, Predict PLP Prime Vault & Scallop Outflow / Kink Zero-Day Auditbericht (v11.0 Master — 52 Zero-Days, .497.386.550,50 USD TVL)**: Umfassende Dokumentation von 4 neuen unbereinigten Schwachstellen im DeepBook Margin Liquidation Vault (liquidation_vault.move .5M), Predict PLP Vault (plp.move & lp_book.move .0M), Scallop Outflow Limiter (limiter.move .0M) und Interest Model (interest_model.move .5M). Vollstaendig verifiziert ueber Move Prover (MSL), Z3 SMT und strikte Anti-FP Gate Soundness (Regeln 1–8).
> 2. **[28_DEEPBOOK_MARGIN_AND_PROTOCOL_ZERO_DAYS_REPORT.md](file:///C:/Users/User/Desktop/Shadow1/docs/28_DEEPBOOK_MARGIN_AND_PROTOCOL_ZERO_DAYS_REPORT.md)**: **Kanonischer DeepBook Margin, Scallop Lending & CLMM Zero-Day Auditbericht (v10.0 Master — 48 Zero-Days, .259.386.550,50 USD TVL)**: Umfassende Dokumentation von 8 neuen unbereinigten Schwachstellen im DeepBook Margin, Scallop Lending & CLMM Subsystem (oracle.move DeepBook Margin 18-Dec u128 Buffer Overflow Lock .0M, lock_obligation.move Insolvency Liquidation Immunity via Stub Abort .4M, orrow_dynamics.move Borrow Index Truncation-to-Zero Temporal Siphon .0M, obligation_collaterals.move Zero-Collateral MissingKey Abort Crash .5M, clmm_math.move Cetus Exact-Output Subtraction Underflow / Div0 .0M, i128.move Integer Division Overflow INT_MIN / -1 Abort .5M, 
eserve.move Market Coin Price Assertion Permanent Deadlock .0M, 
isk_model.move Zero Protocol Revenue Factor Inconsistency .0M). Vollständig verifiziert über Move Prover (MSL), SMT Z3 und strikte Anti-FP Gate Soundness (Regeln 1–8).
> 2. **[27_DEEP_COMBINATORIAL_ORACLE_AND_LENDING_ZERO_DAYS_REPORT.md](file:///C:/Users/User/Desktop/Shadow1/docs/27_DEEP_COMBINATORIAL_ORACLE_AND_LENDING_ZERO_DAYS_REPORT.md)**: **Kombinatorik- & Orakel-Auditbericht (v9.0 Master — 40 Zero-Days, $860.98M TVL)**: Umfassende Dokumentation von 8 neuen unbereinigten Schwachstellen im Move Lending- und Orakel-Subsystem (`market.move` Outflow-Limiter MissingKey Deadlock $48.5M, `liquidation_evaluator.move` FixedPoint32 10^12 Ratio Overflow $72.0M, `reserve.move` Accrued Paper Revenue Permanent Redemption Lock $64.2M, `x_oracle.move` Multi-Primary Policy Guard Typo $38.0M, `x_oracle.move` Secondary Feed Div-by-Zero $19.5M, `custom_afsui_rule` Intra-PTB Spot LSD Manipulation $26.4M, `switchboard_on_demand_rule` Sub-Dollar Divisor Truncation $15.8M, `borrow_withdraw_evaluator.move` 18-Decimal 18.45-Token u64 Multiplikations-Panic $22.6M). Vollständig verifiziert über Move Prover (MSL), SMT Z3 und strikte Anti-FP Gate Soundness (Regeln 1–8).
> 2. **[26_DEEP_OMNI_DIMENSIONAL_ZERO_DAYS_VERIFICATION_REPORT.md](file:///C:/Users/User/Desktop/Shadow1/docs/26_DEEP_OMNI_DIMENSIONAL_ZERO_DAYS_VERIFICATION_REPORT.md)**: **Definitiver Deep-Audit & Zero-Day Verifikationsbericht (v8.0 Master)**: Vollständige Dokumentation von 8 neuen unentdeckten Zero-Days im Live-Code (Collateral-Only Revenue Liquidation Freeze $85M in `market.move`/`reserve.move`, Pyth Exponent Non-Negative Abort DoS $14.5M in `pyth_adaptor.move`, 18-Decimal FixedPoint32 Withdrawal Overflow $32M in `borrow_withdraw_evaluator.move`, Depleted Collateral Truncation Abort $12.8M in `liquidation_evaluator.move`, NAVI Prime Flash Reentrancy & Drift $21.5M, Future Timestamp Unbounded Skew $9.2M, Precision Downscale Truncation $6.8M, Consensus Bypass & Div-by-Zero $11.4M). Gesamtes Cluster-Risiko: $553.986.550,50 USD über 32 kanonisch verifizierte Befunde, Move Prover MSL Spezifikationen, Z3 SMT Witnesses und 100% Anti-FP Gate 1–8 Soundness.
> 2. **[25_DEFINITIVE_OMNI_DIMENSIONAL_HYPER_VERIFICATION_REPORT.md](file:///C:/Users/User/Desktop/Shadow1/docs/25_DEFINITIVE_OMNI_DIMENSIONAL_HYPER_VERIFICATION_REPORT.md)**: **Definitiver Omni-Dimensionaler Hyper-Verifikationsbericht (v7.0 Master)**: Vollständiger formaler Beweis- und Verifikationsbericht über alle 4 Dimensionen (PTB-Verschränkung, Phasenverschiebung/Oracle-Lag, Zeit-Horizont-Akkumulation, Multi-Variate SMT Bit-Vektoren), lückenlose Anti-FP Gate 1–8 Validierung aller 24 echten Zero-Days ($360.786.550,50 USD TVL-Risiko), Move Prover MSL-Spezifikationen, Z3 SMT-Witnesses und produktionsreife defensive Move-Patches.
> 2. **[24_UNIFIED_OMNI_DIMENSIONAL_HYPER_AGENT_AND_FULL_AUDIT_REPORT.md](file:///C:/Users/User/Desktop/Shadow1/docs/24_UNIFIED_OMNI_DIMENSIONAL_HYPER_AGENT_AND_FULL_AUDIT_REPORT.md)**: **Fusions-Architektur des Omni-Dimensionalen Master-Hyper-Agenten (v6.0)**: Vollständige Zusammenführung aller 5 Spezial-Agenten in den Master-Agenten `omni_dimensional_hyper_verifier`. Simultane Z3 SMT Bit-Vektor-Inversion über alle 4 Dimensionen (Verschränkung, Phasenverschiebung, Zeit-Horizont, Variablen-Dynamik), Move Prover MSL Spezifikationen und lückenlose Anti-FP Gate 1–8 Validierung aller 24 Zero-Days ($360.786.550,50 USD TVL-Risiko).
> 2. **[23_MULTI_DIMENSIONAL_ENTANGLED_ZERO_DAY_DISCOVERY_REPORT.md](file:///C:/Users/User/Desktop/Shadow1/docs/23_MULTI_DIMENSIONAL_ENTANGLED_ZERO_DAY_DISCOVERY_REPORT.md)**: **Mehrdimensionaler, Phasenverschobener & Verschränkter Zero-Day Entdeckungsbericht (v5.7)**: Vollständige Dokumentation von 4 neuen kontinuierlich verschränkten Zero-Days (APM Temporal Freeze $150M in `apm.move`, Cross-Oracle Phase-Shift Desync $18.5M in `x_oracle.move`, Temporal Truncation Siphon $3.2M in `obligation_debts.move`, Cross-Margin Untyped Collateral Confusion $25M in `navi_prime.move`), Gesamtrisiko $360.786.550,50 USD über 24 verifizierte Befunde, Z3 SMT Bit-Vektor Invarianten, MSL Spezifikationen und lückenlose Anti-FP Gate 1–8 Validierung.
> 2. **[22_AUTONOMOUS_ZERO_DAY_DISCOVERY_AND_CROSS_PROTOCOL_FALSIFICATION_REPORT.md](file:///C:/Users/User/Desktop/Shadow1/docs/22_AUTONOMOUS_ZERO_DAY_DISCOVERY_AND_CROSS_PROTOCOL_FALSIFICATION_REPORT.md)**: **Autonomer Zero-Day Entdeckungs-, MSL-Beweis- & Cross-Protocol Falsifikationsbericht (v5.6)**: Vollständige Dokumentation von 4 neuen unentdeckten Zero-Days im Live-Code (Accrued Revenue Deadlock $150M in `reserve.move`, xOracle Decimal Desync DoS in `x_oracle.move`, Outflow Limiter Starvation DoS in `limiter.move`, Supra Future-Timestamp Underflow in `navi_prime`), formale Move Prover MSL-Spezifikationen, Anti-FP 8-Regel-Validierung und mathematische Falsifikation von Flash-Loan x Cetus Manipulationen.
> 2. **[21_SYSTEM_OPERATIONS_DISASTER_RECOVERY_AND_RESYNC_GUIDE.md](file:///C:/Users/User/Desktop/Shadow1/docs/21_SYSTEM_OPERATIONS_DISASTER_RECOVERY_AND_RESYNC_GUIDE.md)**: **System Operations, Desaster Recovery & Resync Guide (v5.5)**: Verbindliches Betriebshandbuch für Desaster-Recovery, Multi-Tier-Datensicherung (GCS Bucket `gs://shadow-9cd16-asi-arch-artifacts`, BigQuery `shadow_asi_arch`, Jetson Orin Nano `/home/or/shadow1/readable_backup/`), Live-Festplatten-Snapshots ohne Ausfallzeit (`snap-ssd-live-final-1`, `snap-vm1-live-final-1`, `snap-vm2-live-final-1`) und automatisierte atomare Resync-Pipeline.
> 2. **[20_ALL_16_VERIFIED_FINDINGS_AND_ZERO_DAYS_CATALOG.md](file:///C:/Users/User/Desktop/Shadow1/docs/20_ALL_16_VERIFIED_FINDINGS_AND_ZERO_DAYS_CATALOG.md)**: **Kanonischer Katalog aller 16 verifizierten Befunde & Zero-Days ($6.678.000 TVL-Risiko)**: Vollständige Auflistung aller 16 Befunde aus Neo4j Master, inkl. mathematischer Root-Causes, formaler Spezifikationen, Z3 SMT Witnesses und Gegenbeispiele.
> 3. **[19_ZERO_DAY_FORMAL_SPECIFICATIONS_AND_FALSIFICATION_PROOFS.md](file:///C:/Users/User/Desktop/Shadow1/docs/19_ZERO_DAY_FORMAL_SPECIFICATIONS_AND_FALSIFICATION_PROOFS.md)**: **Formale Move Prover Spezifikationen (MSL), Z3 SMT & Anti-FP Falsifikationsbeweise (v5.4)**: Exakte mathematische Spezifikationen (`spec module`, `ensures`, `aborts_if`) für alle 5 neuen Zero-Days (APM Lockout DoS, Ghost Debt Drift, Pyth Confidence Skew, LST Slashing Freeze, Dust Repay Pollution), Anti-FP Gate 8-Regel Beweise und produktionsreife Move-Patches.
> 2. **[18_INTERCONNECTED_CROSS_PROTOCOL_GRAPH_AND_ZERO_DAY_ACTION_MATRIX.md](file:///C:/Users/User/Desktop/Shadow1/docs/18_INTERCONNECTED_CROSS_PROTOCOL_GRAPH_AND_ZERO_DAY_ACTION_MATRIX.md)**: **Kanonische Cross-Protocol Interaktionsmatrix & Zero-Day Aktionsplan (v5.3)**: Vollständige Vernetzung aller 16 verifizierten Befunde ($6.678.000 TVL-Risiko), Mermaid Cross-Protocol Interaktionsgraph (NAVI, Cetus, DeepBook v3, Suilend, Bucket, LST), detaillierte Root-Causes, Move-Bytecode-Mechanismen, Gegenbeispiele, formale Move Prover Spezifikationen, Anti-FP 8-Regel-Beweise und Immunefi Responsible Disclosure Aktionsplan.
> 2. **[17_MASTER_CLUSTER_VERIFICATION_AND_ZERO_DAY_DISCOVERY_REPORT.md](file:///C:/Users/User/Desktop/Shadow1/docs/17_MASTER_CLUSTER_VERIFICATION_AND_ZERO_DAY_DISCOVERY_REPORT.md)**: **Master Cluster Verifikation, Live-Status & Zero-Day Entdeckungsbericht (v5.2)**: Lückenloser Nachweis über die Erkennung echter Zero-Days (Ghost Debt Drift in NAVI Prime, APM Stale-Window Collateral Lockout / DoS, Pyth Confidence-Interval Skew, LST-Clamping Freeze, Flash-Loan Missing Pool-ID), Multi-Protokoll PTB-Kombinatorik (NAVI, Cetus, DeepBook v3), 8-Regel Anti-FP Gate, 100% verifizierter Status aller 5 Hardware-Knoten (Ubuntu PC Neo4j PID 26150 mit 2 Reverse-SSH-Tunneln, Jetson Orin Nano PID 684804, Spot VM 1 Heavy Fuzzer mit nativem Belobog & Port 9000 RPC Shim, Spot VM 2 Prover Cluster ohne Belobog, Windows Host) und persistenter Speicher (GCS Snapshots & BQ 95 Tabellen).
> 2. **[14_MULTI_TIER_STORAGE_PERSISTENCE_AND_FRAMEWORK_EXPANSION.md](file:///C:/Users/User/Desktop/Shadow1/docs/14_MULTI_TIER_STORAGE_PERSISTENCE_AND_FRAMEWORK_EXPANSION.md)**: **Kanonische Multi-Tier Speicher-Dokumentation, Snapshot-Persistenz & Framework-Erweiterung (v5.1)**: Lückenlose Auditierung aller 5 Cluster-Speicherorte (GCS Buckets, 95 BigQuery-Tabellen mit 420.296 Zeilen, Jetson Orin 456 GB NVMe, Ubuntu PC Neo4j 5.26+ SSD, Spot VM 1 & 2 Snapshots), Deep-Dive Vergleich Movy vs. Belobog (Ressourcen-Footprint, SMT-Inversion vs. Type-Guided Greybox), Move 2024 Dekompilierer-Ökosystem und Schließung der Domänenlücken.
> 2. **[15_MOVE_SMART_CONTRACT_DECOMPILER_ANALYSIS_AND_INTEGRATION_MATRIX.md](file:///C:/Users/User/Desktop/Shadow1/docs/15_MOVE_SMART_CONTRACT_DECOMPILER_ANALYSIS_AND_INTEGRATION_MATRIX.md)**: **Kanonische Move Decompiler & Disassembler Analyse & Integrations-Matrix (v5.0)**: Vollständige Tiefenanalyse von Verichains Revela (revela_sui), Mysten Labs Official (sui move disassemble), SuiGPT MAD (arXiv:2410.15275), OtterSec/Zellic movetool und MoveScan. Stackless CFG, Move 2024 (Enums, Positional Fields, Makros), Dynamic Object Fields (DOF), Hot-Potato-Tracing und Recompilation-Fidelity (73,33 % bis 88,5 %). Multi-Tier Decompiler-Pipeline-Integration für Project SHADOW.
> 3. **[16_MOVY_VS_BELOBOG_ARCHITECTURAL_STUDY_AND_DOMAIN_GAP_AUDIT.md](file:///C:/Users/User/Desktop/Shadow1/docs/16_MOVY_VS_BELOBOG_ARCHITECTURAL_STUDY_AND_DOMAIN_GAP_AUDIT.md)**: **Kanonische Movy vs. Belobog Vergleichsstudie & Domänenkatalog-Erweiterung (v5.0)**: Gegenüberstellung Type-Guided Greybox (Movy) vs. Concolic Bytecode SMT Inversion (Belobog), Z3 BitVector Modulo vs. Dynamische Mutation, Speicher-Footprint (46 GiB Belobog vs. 2 GiB Movy), UCB1-Banditen-Synergie im Dual-Graph und Erweiterung des Domänenkatalogs auf 75 Muster (DOM-001 bis DOM-075 inkl. Volo Vault, Aftermath Builder Fee, Bluefin v2 Margin Bank, Move 2024 Makro Non-Local Returns).
> 4. **[13_DOMAIN_KNOWLEDGE_AUDIT_AND_CROSS_PROTOCOL_SYNTHESIS.md](file:///C:/Users/User/Desktop/Shadow1/docs/13_DOMAIN_KNOWLEDGE_AUDIT_AND_CROSS_PROTOCOL_SYNTHESIS.md)**: **Kanonisches Domänenwissen- & Multi-Protokoll-Synthese-Audit (v5.0)**: Vollständiges Audit aller 68 Domänenmuster (DOM-001 bis DOM-068), 30 Move-Defektklassen (A1-F5), Verifikation der 373.740er BigQuery Matrix, 5 neu synthetisierte Cross-Protocol-Angriffskombinationen mit Witnesses und Disjunktheitsbeweisen, 8-Regel Anti-FP Gate mit formalem Beweis zur Abweisung von balance::join Lints.
> 3. **[12_CONSOLIDATED_MATHEMATICAL_MODELS_AND_CROSS_PROTOCOL_SYNTHESIS.md](file:///C:/Users/User/Desktop/Shadow1/docs/12_CONSOLIDATED_MATHEMATICAL_MODELS_AND_CROSS_PROTOCOL_SYNTHESIS.md)**: **Kanonische mathematische Gesamtspezifikation (v5.0)**: 9-Zustands-Markov-Kette, 3-Tier Kaskaden-Reduktion (4.060 -> 796), 10 Micro-Drain-Metriken in u256, 8-Regel Anti-FP Gate mit Rule 8.
> 4. **[11_EXHAUSTIVE_RESULTS_AND_VULNERABILITY_VERIFICATION_REPORT.md](file:///C:/Users/User/Desktop/Shadow1/docs/11_EXHAUSTIVE_RESULTS_AND_VULNERABILITY_VERIFICATION_REPORT.md)**: **Der autoritative Abschluss- und Verifikationsbericht (v4.0)**: Vollständige Dokumentation aller Move-Sicherheitslücken mit Gegenbeispielen (Cetus `checked_shlw` $n=2^{192}$, `balance::join` Move Linter Guard), 373.740er BigQuery Matrix, Neo4j Dual-Graph Telemetrie, 9-State Markov-Kette ($T$, $N$) und Multi-Tier Hardwarestatus.
> 5. **[06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md](file:///C:/Users/User/Desktop/Shadow1/docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md)**: **Das kanonische Master-Spezifikationsdokument (v3.0)**: Vollständige Integration des 3-Ebenen-Systemmodells (Erkenntnis-, Ausführungs-, Vertrauensebene), scharfe Framework-Abgrenzung (A1, Belobog vs. Movy, Sui Prover vs. Move Prover, Z3 vs. cvc5 Unabhängigkeit, Revela_Sui, Analyzer, libFuzzer), kanonisches `PropertySpec` & 4-Artefakt-Compiler (Fuzz-Orakel, MSL-Spec, Regressionstest, Replay), 6 Kartografieschichten & Dual-Graph (`Protocol Graph` vs. `Execution Graph`) mit Provenance-Tracking, temporale Akkumulations-Engine (6 verdeckte Muster, 4 Zeithorizonte, $\Delta_{\text{accum}}$) & MMODE-Solver-Stack mit MAP-Elites (5.000 Dry-Runs/s), die 4 komplementären Gedächtnisschichten (Kùzu/Graphnosis, Sophia III, PUMA MeTTa, Cognee ECL), 16-Crate Rust-Workspace mit 6 Adaptern und 5 Agenten, 10 deterministische Trigger-Klassen, normalisiertes Ergebnisschema mit 8 Freigaberegeln, 5-Varianten-Ablation sowie das mathematische Gesamtmodell (3-Stufen-Raumreduktion $4.060 \to 796 \approx 800$, 7-Stufen-Bounty-Kaskade $P(\text{Bounty}\mid E_1)=41,2\%$, Schnittstellen-Zuverlässigkeit $A_{\text{total}}=99,69\%$, absorbierende Markov-Kette $\mathbb{E}[\text{Steps}]=4,12$, $\mathbb{E}[\text{Time}]=28,4\,\text{Min}$ und inhomogener Poisson-Prozess $P(\text{High/Crit}\ge 1)=88,12\%/\text{Monat}$).
> 6. **[01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md](file:///C:/Users/User/Desktop/Shadow1/docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md)**: Vollständige technische Spezifikation aller 10 Analyse-Frameworks (Belobog, Movy, Sui Prover, Z3/cvc5, Certora cvlm, Revela, PARALLAX, Skry, Sui gRPC EDSS, Multi-Protocol Aggregator) inkl. exakter CLI-Flags, Tuning-Matrizen, AST/Bytecode-Transformationen, IPC-Schemas und Mapping auf die 5 Wissensspeicher.
> 7. **[03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md](file:///C:/Users/User/Desktop/Shadow1/docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md)**: Reale Sui & Move Vulnerability-Datenbanken (v2.0 Master): Alle realen Exploits (Cetus $223M, Nemo $2M, Sui Bridge Replay, NAVI Prime Oracle Drift, Typus $3.44M, Bucket Dust, DeepBook Orphan DOF), die 9 kanonischen Sui-Sicherheits-Taxonomieklassen, 30 Move-Defektklassen, 6 Touch Channels, Triplet-Matrix ($E \times F \times C$, Rank #1 $E1 \times F2 \times F1$), UCB1 Contextual Bandit, vollständiger Katalog aller 68 Domänen-Muster und die 6-Stage BigQuery Cyber Lake Ingestion Pipeline.
>
> Jede KI, die eine Aufgabe in diesem Repository beginnt, MUSS diese drei Dokumente und den maschinenlesbaren [WORKTREE_INDEX.json](file:///C:/Users/User/Desktop/Shadow1/WORKTREE_INDEX.json) konsultieren, bevor Code analysiert oder generiert wird!

---

## 2. Maschinenlesbarer Modul- & Worktree-Index

Der gesamte Projektzustand (Dateipfade, Rollen, Sprachen, Implementierungsstatus `DONE`/`PARTIAL`/`PLANNED` und Datenfluss-Ziele) ist direkt in folgender JSON-Datei erfasst:
- [WORKTREE_INDEX.json](file:///C:/Users/User/Desktop/Shadow1/WORKTREE_INDEX.json) *(Automatischer AST- & Abhängigkeitsbaum)*

---

## 3. Architektur- & Detail-Spezifikationen (Master-Dokumente)

| Dokument | Kerninhalt | Primäre Zielgruppe |
| :--- | :--- | :--- |
| **[15_MOVE_SMART_CONTRACT_DECOMPILER_ANALYSIS_AND_INTEGRATION_MATRIX.md](file:///C:/Users/User/Desktop/Shadow1/docs/15_MOVE_SMART_CONTRACT_DECOMPILER_ANALYSIS_AND_INTEGRATION_MATRIX.md)** | **Move Decompiler & Disassembler Analyse & Integrations-Matrix (v5.0)**: Vollstaendige Tiefenanalyse von Revela, Mysten Labs Disassembler, SuiGPT MAD (arXiv:2410.15275), Zellic movetool und MoveScan. Multi-Tier Decompiler Pipeline. | Alle KIs, Lead Architect, Cartographer, Tool Engineers |
| **[11_EXHAUSTIVE_RESULTS_AND_VULNERABILITY_VERIFICATION_REPORT.md](file:///C:/Users/User/Desktop/Shadow1/docs/11_EXHAUSTIVE_RESULTS_AND_VULNERABILITY_VERIFICATION_REPORT.md)** | **Autoritativer Abschluss- & Verifikationsbericht (v4.0)**: Umfassende Dokumentation aller Move-Sicherheitslücken mit Gegenbeispielen (Cetus, balance::join Linter Guard), 373.740er BigQuery Matrix, Neo4j Dual-Graph Telemetrie, 9-State Markov-Kette ($, $) und Multi-Tier Hardwarestatus. | Alle KIs, Lead Architect, Rust Core, DevOps, Security Researchers |
| **[10_DUAL_GRAPH_COMBINATORICS_AND_MARKOV_SYSTEM_VERIFICATION.md](file:///C:/Users/User/Desktop/Shadow1/docs/10_DUAL_GRAPH_COMBINATORICS_AND_MARKOV_SYSTEM_VERIFICATION.md)** | **Kanonische Verifikations- und Ausführungsspezifikation (4.0)**: Vollständiger Dual-Graph, 373.740 Funktions-Defekt-Kombinatorik (.458 \times 30$),  \times 9$ absorbierende Markov-Kette ($, $, $\mathbb{E}[\text{Steps}]=3,53$, (S_8)=7,43\%/41,2\%$), Multi-Tier Hardware-Topologie (Spot VM, Windows Host, Ubuntu PC, Jetson Orin Nano), verifizierte Belobog-Crashes und Azure AI Foundry Model-Router. | Alle KIs, Lead Architect, Rust Core, DevOps |
| **[08_UNIFIED_GRAPH_STORAGE_AND_ANTIFP_BLUEPRINT.md](file:///C:/Users/User/Desktop/Shadow1/docs/08_UNIFIED_GRAPH_STORAGE_AND_ANTIFP_BLUEPRINT.md)** | **Vereinigtes Master-Graph-Modell (`v4`) & Live-Audit**: Zusammenführung von 4-Map-, 12-Node- und Dual-Graph auf `shadow-9cd16` & Neo4j 5.26+, Framework-Logik-Inspektion & Anti-FP GQL-Gate, Bereinigung der Online-Domänenquellen (Gruppen 1–3) sowie aktiver Speicher-Rückkanal (Kùzu, Graphnosis, Sophia III, PUMA, Cognee, Firestore) an Argon, Flash & `rust_controller`. | Lead Architect (Argon), Flash, Rust Core |
| **[07_CODEX_GAP_REPORT.md](file:///C:/Users/User/Desktop/Shadow1/docs/07_CODEX_GAP_REPORT.md)** | Automatisch über Azure AI Foundry `model-router` (0 Antigravity-Tokens) generierter Modul- & Gap-Prüfbericht für `rust_controller/src/`. | Argon, Codex CLI, Flash |
| **[06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md](file:///C:/Users/User/Desktop/Shadow1/docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md)** | **Kanonisches Master-Spezifikationsdokument (v3.0)**: 3-Ebenen-Systemmodell (Erkenntnis-, Ausführungs-, Vertrauensebene), Framework-Abgrenzungen, `PropertySpec` & 4-Artefakt-Compiler, 6 Kartografieschichten & Dual-Graph mit Provenance, temporale Akkumulations-Engine ($\Delta_{\text{accum}}$) & MMODE mit MAP-Elites, die 4 Gedächtnisschichten, 16 Rust-Crates / 6 Adapter / 5 Agenten, 10 Trigger-Klassen, normalisiertes Ergebnisschema, 5 Ablations-Varianten & Mathematisches Gesamtmodell (Kaskade, Markov-Kette, Poisson-Ertrag). | Alle KIs, Architekten, Rust Core Engineers |
| **[01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md](file:///C:/Users/User/Desktop/Shadow1/docs/01_ALL_FRAMEWORKS_AND_RUST_CONTROLLER_SPEC.md)** | Technische Spezifikation aller 10 Frameworks (Belobog, Movy, Sui Prover, Z3/cvc5, Certora, Revela, PARALLAX, Skry, Sui gRPC, Multi-Protocol Engine) inkl. CLI/IPC-Aufrufen für `rust_controller`. | Rust Engineers, Codex CLI, Fuzzing Cluster |
| **[02_ADK_RAG_AND_FOUNDRY_IQ_MEMORY_ARCHITECTURE.md](file:///C:/Users/User/Desktop/Shadow1/docs/02_ADK_RAG_AND_FOUNDRY_IQ_MEMORY_ARCHITECTURE.md)** | Persistente RAG- & Memory-Architektur: Google ADK `VertexAiRagMemoryService`, Vertex Context Cache (`shadow-4map-context`) & Azure Foundry IQ Knowledge Base (`sui-move-security`) mit Cosmos DB. 85% Token-Ersparnis. | ADK Swarm, Antigravity Chief Scientist |
| **[03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md](file:///C:/Users/User/Desktop/Shadow1/docs/03_SUI_MOVE_REAL_VULNERABILITY_DATABASES.md)** | Reale Sui & Move Vulnerability-Datenbanken (v2.0 Master): Alle realen Exploits (Cetus $223M, Nemo, Sui Bridge, NAVI Prime, Typus, Bucket, DeepBook), 9 Sui-Sicherheitsklassen, 30 Move-Defektklassen, 6 Kanäle, Triplet-Matrix ($E \times F \times C$), UCB1 Bandit, 68 Domänen-Muster & 6-Stage BigQuery Cyber Lake. | Security Researchers, Formal Prover, Bandit |
| **[OPENCLAW_VS_CODEX_CLI_ARCHITECTURE.md](file:///C:/Users/User/Desktop/Shadow1/docs/OPENCLAW_VS_CODEX_CLI_ARCHITECTURE.md)** | Direktvergleich & Hybrid-Architektur: OpenClaw als 24/7 Omnichannel-/Daemon-Gateway vs. OpenAI Codex CLI als isolierter Git-Worktree-Code-Worker. | Orchestrator, Antigravity IDE |
| **[04_ANTIGRAVITY_TUNNELING_SIDECAR_AND_MCP_BRIDGE.md](file:///C:/Users/User/Desktop/Shadow1/docs/04_ANTIGRAVITY_TUNNELING_SIDECAR_AND_MCP_BRIDGE.md)** | Verifizierte Tunneling-Mechanismen (`agy remote-control`, `code-tunnel.exe`, Sidecar `agentapi`), Cloud Code Assist (`cloudaicompanion.googleapis.com` auf `shadow-9cd16`) & direkte MCP-Aktivierung (`agy mcp enable`). | Antigravity Desktop, Antigravity IDE, CLI |
| **[05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md](file:///C:/Users/User/Desktop/Shadow1/docs/05_CHAT_HANDOVER_AND_PROGRESS_LEDGER.md)** | Lückenloser Übergabe- & Fortschritts-Ledger aus der Lead-Architekt-Sitzung mit exaktem DONE / PARTIAL / NEXT Status für IDE, ADK, OpenClaw und Foundry. | Alle KIs, Lead Architect, DevOps |
| **[README.md](file:///C:/Users/User/Desktop/Shadow1/README.md)** | Offizielles Hauptverzeichnis und semantisch vollständiger System-Index des gesamten Projekts. | Alle KIs und menschliche Entwickler |
| **[GEMINI.md](file:///C:/Users/User/Desktop/Shadow1/GEMINI.md)** | Globale Workspace-Direktiven und Kontext für Gemini CLI & Antigravity IDE beim Start. | Gemini CLI, Antigravity IDE |
| **[.agents/rules/00-shadow-workspace-brain.md](file:///C:/Users/User/Desktop/Shadow1/.agents/rules/00-shadow-workspace-brain.md)** | Automatisch geladene Workspace-Rule für Antigravity IDE mit den 4 Goldenen Regeln (Zero-Crash, Token-Disziplin, 3 Pfeiler). | Antigravity IDE Agenten |
| **[00-MASTER-ARCHITECTURE-PLAN.md](file:///C:/Users/User/Desktop/Shadow1/00-MASTER-ARCHITECTURE-PLAN.md)** | Der übergeordnete Master-Architekturplan von Project SHADOW (24 Sektionen inkl. Mathematisches Gesamtmodell, 10 Frameworks Spezifikation & Unified Multi-Tier Storage Memory). | Alle KIs |
| **[AZURE_APPROVAL_MATRIX.md](file:///C:/Users/User/Desktop/Shadow1/docs/AZURE_APPROVAL_MATRIX.md)** | Gating- und Sicherheitsmatrix für Azure-Ressourcen (Cosmos DB `ers`, Search `12333`, Foundry). | DevOps, Security Auditor |
| **[ANLEITUNG_UND_MASTER_ROADMAP.md](file:///C:/Users/User/Desktop/Shadow1/docs/ANLEITUNG_UND_MASTER_ROADMAP.md)** | Schritt-für-Schritt Roadmap von L0 bis L6. | Projektleitung |
| **[DOMAIN_KNOWLEDGE_CATALOG.md](file:///C:/Users/User/Desktop/Shadow1/docs/DOMAIN_KNOWLEDGE_CATALOG.md)** | 54 Elite Sui Move Sicherheits- und Invarianten-Muster (DOM-001 bis DOM-054). | Formal Prover, Skeptic |
| **[CANONICAL_BQ_GRAPH_ADK_V1.md](file:///C:/Users/User/Desktop/Shadow1/docs/CANONICAL_BQ_GRAPH_ADK_V1.md)** | BigQuery Canonical 12-Node Context Graph DDL & Query-Schnittstelle. | Graph Engineer, Cartographer |
| **[VM_TOPOLOGIE_BELOBOG_AZURE_GCP_SSH_VPC.md](file:///C:/Users/User/Desktop/Shadow1/docs/VM_TOPOLOGIE_BELOBOG_AZURE_GCP_SSH_VPC.md)** | Hardware-, Netzwerk- und VM-Topologie (Laptop -> Jetson -> Cloud Run). | Infrastructure Agent |

---

## 4. Quellcode- & Modul-Verzeichnis

### 4.1 Hochleistungs-Rust-Controller & Modulare Workspace-Architektur (`rust_controller/` & `crates/`)
- [rust_controller/Cargo.toml](file:///C:/Users/User/Desktop/Shadow1/rust_controller/Cargo.toml): Rust-Dependencies (`z3`, `tonic`, `serde`, `tokio`).
- [rust_controller/src/main.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/main.rs): CLI-Einstiegspunkt für lokale FFI- & IPC-Tests.
- [rust_controller/src/lib.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/lib.rs): Core Crate API.
- [rust_controller/src/property_spec.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/property_spec.rs): PropertySpec Zwischenrepräsentation & 4-Artefakt-Compiler (Belobog, Sui Prover, Regressionstest, Replay).
- [rust_controller/src/dual_graph.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/dual_graph.rs): Dual-Graph (Protocol vs. Execution) mit assertion_status & Upgrade-Delta-Handling.
- [rust_controller/src/accumulation_engine.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/accumulation_engine.rs): Temporale Akkumulations-Engine (6 verdeckte Muster, 4 Zoomstufen, $\Delta_{\text{accum}}$).
- [rust_controller/src/result_schema.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/result_schema.rs): Normalisiertes Ergebnisschema mit strikter Trennung von execution_status und property_status & Ground-Truth-Gate.
- [rust_controller/src/generated_invariants.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/generated_invariants.rs): Auto-synthetisierte Invarianten für Rank #1 $E1 \times F2 \times F1$ (Oracle-Lag, Dust-Bypass, Flash-Loan).
- [rust_controller/src/belobog_runner.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/belobog_runner.rs): Subprozess-Manager für Belobog/Movy Concolic Fuzzing.
- [rust_controller/src/prover_smt.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/prover_smt.rs): Z3/cvc5 SMT-LIB2 Treiber für BitVector 256 und Q64.64 Arithmetik.
- [rust_controller/src/parallax_fork.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/parallax_fork.rs): Sui Local Fork & Checkpoint Replayer.
- [rust_controller/src/multi_protocol_aggregator.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/multi_protocol_aggregator.rs): Aggregator für NAVI Prime, Cetus, Suilend und DeepBook.
- [rust_controller/src/cloud_sync.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/cloud_sync.rs): Telemetrie & GCS/BigQuery/Cosmos Cloud-Synchronisator.
- [rust_controller/src/trigger_engine.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/trigger_engine.rs): 10 Deterministische Trigger & 6-Felder-Argon-Eskalationspaket.
- [rust_controller/src/scheduler_mmode.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/scheduler_mmode.rs): UCB1-Bandit mit 15% Exploration, 5D MAP-Elites Pareto-Archiv & 8-Zustands-Markov-Maschine.
- [rust_controller/src/search_planner.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/search_planner.rs): 3-Stufen-Graphenfilter (Reduktion von 4.060 auf 796 fokussierte Missionen ohne LLM).
- [rust_controller/src/storage_router.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/storage_router.rs): 5 getrennte Wissensspeicher (Doku, Code, Laufzeit, Verifikation, Graph) & NEO4J_FAILOVER.
- [rust_controller/src/vm_execution_bridge.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/vm_execution_bridge.rs): Asynchroner tokio Prozess-Runner für Z3, cvc5, Belobog Docker & sui move prove.
- [rust_controller/src/framework_adapters.rs](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/framework_adapters.rs): Framework-Adapter & Dual-Framework Falsifikations-Orchestrierung.
- **Erweiterter 16-Crate Cargo-Workspace** (gemäß [06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md](file:///C:/Users/User/Desktop/Shadow1/docs/06_PROPERTYSPEC_DUAL_GRAPH_MMODE_AND_MATH_MODEL.md)):
  * `crates/domain/`: Core Sui Typen, Werte, Adressen & Object-Bindings.
  * `crates/campaign-controller/`: Kampagnen-Zustandsmaschine, Phasensteuerung & Budgetierung.
  * `crates/capability-registry/`: Framework-Health-Checks, Limits & Profile der 10 Tools.
  * `crates/scheduler/`: Task-Queue mit 10 deterministischen Triggern & UCB1 Bandit.
  * `crates/graph-model/`: Typisiertes Rust-Schema für Protocol Graph & Execution Graph.
  * `crates/graph-store/`: Kùzu C-FFI, Neo4j Bolt Driver & BigQuery Property Graph Synchronisator.
  * `crates/graph-projection/`: Kompakte In-Memory Bitvektor-Projektion für Zero-Latency Graph-Traversierung.
  * `crates/property-model/`: `PropertySpec` Definition, Invarianten-Validierung & Schema.
  * `crates/property-backends/`: 4-Artefakt-Compiler (Belobog-Orakel, Sui-Prover-Spec, Test, Replay).
  * `crates/search-planner/`: 3-Stufen-Wissensgating (Lokal -> Intern/Cloud -> Extern).
  * `crates/context-builder/`: Konstruktion minimaler Token-Pakete für LLM-Worker.
  * `crates/model-router/`: Selektives Routing (Argon / Flash / lokales Modell).
  * `crates/evidence-store/`: Rkyv/Postcard serialisierte, unveränderliche Ausführungsbelege.
  * `crates/validators/`: 5-Stufen-Gate zur rigorosen Falsifikation von False Positives.
  * `crates/replay/`: Isolierte Transaktionssimulation via `SimulateTransaction` auf State-Snapshots.
  * `crates/observability/`: OpenTelemetry Tracing, Prometheus Metriken & strukturierte Logs.
- **6 Entkoppelte Adapter (`adapters/`)**: `belobog`, `sui-prover`, `sui-compiler`, `sui-simulation`, `decompiler` (`revela_sui`), `rust-fuzz`.
- **6 Spezialisierte Agenten-Module (`agents/`)**: `domain-curator`, `planner`, `specification-author`, `framework-specialist`, `skeptic`, `maintenance`.
- **Zwei-Welten GitHub Copilot & Azure Foundry Agent-Profile (`.github/agents/` & `azure/agent-definitions/`)**: `discovery.agent.md`, `combination-planner.agent.md`, `validator-planner.agent.md`, `report.agent.md`, `prioritizer.agent.md`, `evidence.agent.md` sowie `lead-orchestrator.yaml`, `discovery-agent.yaml`, `combination-planner.yaml`, `validator-planner.yaml`, `report-agent.yaml`.

### 4.2 Python ADK Workflow Engine (`src/sui_audit_workflow/`)
- [adk_canonical_pipeline.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/adk_canonical_pipeline.py): Kanonischer 10-Stufen-Workflow.
- [property_spec.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/property_spec.py): Kanonisches Python PropertySpec, 4-Artefakt-Compiler & Dual-Graph Engine.
- [asi_arch_swarm.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/asi_arch_swarm.py): 8-Rollen Multi-Agenten-Swarm.
- [cartography_and_4maps.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/cartography_and_4maps.py): 4-Karten-Verwaltung (Program, State, Economic, Causal).
- [combinatorics_engine.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/combinatorics_engine.py): Kombinatorische Triplet-Generierung ($E \times F \times C$).
- [framework_execution_matrix.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/framework_execution_matrix.py): Capability-Matrix für alle 7 Heavy Frameworks.
- [gcp_cloud_bridge.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/gcp_cloud_bridge.py): ADC, Vertex Context Caching & Azure Foundry Router.
- [knowledge_store.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/knowledge_store.py): 5 getrennte Wissensspeicher (Doku, Code, Laufzeit, Verifikation, Graph).
- [mcp_server.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/mcp_server.py): FastMCP Server mit 12 defensiven Tools.
- [memory_graph.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/memory_graph.py): Kùzu Graphnosis Speicher.
- [anti_false_positive_validator.py](file:///C:/Users/User/Desktop/Shadow1/src/sui_audit_workflow/anti_false_positive_validator.py): Adversarial Skeptic & Falsifizierer.

### 4.3 Cloud Platform & Microservices (`cloud_platform/`)
- [adk_openclaw_swarm_config.yaml](file:///C:/Users/User/Desktop/Shadow1/cloud_platform/adk_openclaw_swarm_config.yaml): Zentrale Konfiguration für Topologie, Memory-Layer, Search-Kaskade und Rollen.
- [adk_rust_coding_swarm.py](file:///C:/Users/User/Desktop/Shadow1/cloud_platform/adk_rust_coding_swarm.py): Autonome Invarianten-Synthese mit Cloud Code Assist.
- [adk_swarm_app/main.py](file:///C:/Users/User/Desktop/Shadow1/cloud_platform/adk_swarm_app/main.py): FastAPI Cloud Run Microservice.
- [deploy_canonical_12node_graph.py](file:///C:/Users/User/Desktop/Shadow1/cloud_platform/deploy_canonical_12node_graph.py): BigQuery Property Graph Deployer.
- [bulk_corpus_bigquery_and_vertex_ingest.py](file:///C:/Users/User/Desktop/Shadow1/cloud_platform/bulk_corpus_bigquery_and_vertex_ingest.py): Multi-Source RAG Ingestion.
- [live_online_cyber_lake_ingest.py](file:///C:/Users/User/Desktop/Shadow1/cloud_platform/live_online_cyber_lake_ingest.py): Live Sui Mainnet Harvester.

---

## 5. Arbeitsabläufe für Agenten (Operational Runbooks)

```mermaid
sequenceDiagram
    participant User as Benutzer / Chat Channel
    participant OpenClaw as OpenClaw Gateway (24/7)
    participant Argon as Antigravity Chief Scientist
    participant Codex as Codex CLI (Worktree Worker)
    participant Cloud as Cloud Run (Belobog / Z3)
    participant BQ as BigQuery / Foundry Memory

    User->>OpenClaw: Neue Protokoll-Aktualisierung / Audit-Auftrag
    OpenClaw->>Argon: Push Event & Kontext-Triplets
    Argon->>BQ: Hole 4-Map Snapshot (Vertex Cache 0 Token)
    Argon->>Codex: Starte isolierten Worktree-Task
    Codex->>Codex: Synthetisiere Rust-Invariante & spec Blöcke
    Codex-->>Argon: PR & syntaktisch geprüfter Code
    Argon->>Cloud: Starte schweren Belobog Fuzzing & Z3 Run
    Cloud-->>BQ: Schreibe Beweiszertifikat & Metriken
    Argon->>OpenClaw: Bestätigte Schwachstelle / Audit-Report
    OpenClaw->>User: Benachrichtigung via Telegram / Dashboard
```

### Workflow A: Code-Generierung & Invarianten-Synthese
1. Öffne einen dedizierten Git-Worktree: `git worktree add -b feat/invariants ..\Shadow1-worktree`
2. Führe Codex CLI non-interaktiv aus:
   ```powershell
   codex exec --sandbox workspace-write --approval-mode auto "Synthetisiere Invariante X in generated_invariants.rs"
   ```
3. Führe lokalen Compiler-Check aus: `cargo check --manifest-path rust_controller/Cargo.toml`
4. Reiche den Commit an Argon zur Freigabe ein und lösche den temporären Worktree.

### Workflow B: 24/7 Monitoring & Alerting
1. OpenClaw Gateway läuft kontinuierlich: `openclaw gateway status`
2. Eingehende gRPC-Checkpoints vom Jetson oder Sui RPC triggern bei Paket-Upgrades automatisch den Re-Audit-Workflow.
3. Alarme werden an den konfigurierten Telegram-Kanal übermittelt.

### Workflow C: Formale Verifikation & Fuzzing in der Cloud
1. Niemals schwere Fuzzer (Belobog/Movy) oder massive Z3-Läufe lokal auf dem 16 GB Laptop starten.
2. Dispatch erfolgt immer als GCP Cloud Run Job:
   ```powershell
   gcloud run jobs execute belobog-heavy-fuzzer --project=shadow-9cd16 --region=europe-west3
   ```

---

## 6. Aktueller Systemstatus

| Komponente | Umgebung | Status | Notizen |
| :--- | :--- | :--- | :--- |
| **Git Repository** | `C:\Users\User\Desktop\Shadow1` | `main` | Git 2.55.0 aktiv; Remote `origin/main` verbunden. |
| **Python Virtual Environment** | `.venv` | **Bereit** | `google-antigravity` (0.1.22), `google-adk` (2.13.0), `google-genai` (2.32.0), `anthropic` (1.17.0) installiert. |
| **Rust Controller** | `rust_controller/` | **Kompiliert** | L0 Invarianten generiert; FFI für Z3 und Belobog Runner angelegt. |
| **GCP Projekt** | `shadow-9cd16` (Primary) | **Aktiv** | BigQuery `shadow_asi_arch`, Cloud Run & Artifact Bucket einsatzbereit. |
| **GCP Projekt (Fallback)** | `shadow-511912` | **Inaktiv** | Billing deaktiviert (`BILLING_DISABLED`). |
| **Azure AI Foundry** | Subscription `056f0c00...` | **Konfiguriert** | Cosmos `ers` (Sweden Central), Search `12333` (Central US), Foundry `ersi-resource/ersi`. |
| **OpenClaw Gateway** | Port 18789 | **Spezifiziert** | Vollständiges Setup & Fallback-Ketten in `OPENCLAW_VS_CODEX_CLI_ARCHITECTURE.md`. |
| **Codex CLI** | `@openai/codex` | **Spezifiziert** | Worktree-Isolation & Azure AI Foundry Provider-Mapping dokumentiert. |

---

*Für Fragen oder Modulerweiterungen: Konsultiere den [WORKTREE_INDEX.json](file:///C:/Users/User/Desktop/Shadow1/WORKTREE_INDEX.json) oder wende dich an den Chief Scientist (Argon).*
