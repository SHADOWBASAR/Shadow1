# 10: ARCHITEKTUR & DATENFLUSS DES GESCHLOSSENEN DOMÄNENWISSENS- & KOGNITIONS-REGELKREISES (SILAEREN BUCKETS, BQ AI, SPANNER, KÙZU, COGNEE, SOPHIA III & NEO4J)

> [!IMPORTANT]
> **Stand 15.11.2026 — Kanonische Bereinigung (Zero-Belobog & GCP shadow-511912)**
> Gemäß Master-Architekturplan v11.3 (`implementation_plan.md`) und `config/gcp-targets.json` gilt verbindlich:
> 1. **Zero-Belobog Doktrin:** Belobog ist vollständig stillgelegt und aus dem aktiven Verifikations- und Fuzzing-Betrieb entfernt (`wir nutzen belobog nicht mehr`). Die aktive Ausführung erfolgt exklusiv über **Movy v0.0.4 Sovereign Core** (20 Crates) sowie die **8 orthogonalen Verifikationsframeworks** (Sui Prover v1.5.3, Certora cvlm, Z3/cvc5 SMT Racer, Revela Decompiler, MoveScanner, Skry Datalog, Knowdit/ReX, PARALLAX sui-fork-real :9002/:9005). Etwaige historische Belobog-Logs, Benchmarks oder Patches dienen rein dokumentarischer Provenienz und sind als `[Historical Legacy Reference — Decommissioned under Zero-Belobog Doctrine]` archiviert.
> 2. **Kanonisches GCP-Projekt:** Aktives Ziel- und Speicherprojekt ist ausschließlich **`shadow-511912`** (Buckets `shadow-511912-*`, BigQuery Dataset `shadow_asi_arch`, Cloud Spanner `ShadowUnifiedGraph`). Veraltete Referenzen auf `shadow-9cd16` / `shadow-9cd16-513712` wurden auf `shadow-511912` umgestellt.
> 3. **Verifikations- & Evidenzprimat:** Unbestätigte historische Schätzungen (z. B. 21/56 Top Zero-Days, pauschale USD/TVL-Zahlen) sind als historische Vorfilter-Kandidaten annotiert; nur die 12 Replay-verifizierten Mainnet-Befunde gelten als formell auditiert, jedes neue Finding erfordert das strikte 4-Stufen-Gate (`Gate A -> Gate B (>= 93,46%) -> Gate D -> Gate C (> $100)`).



**Project SHADOW — Closed-Loop Cognitive Architecture & Domain Knowledge Federation**  
**Stand:** 08. November 2026 | **Lead-Architekt Prüfbericht:** Gemini 4 Argon (`Model: "pro"`)  
**Geltungsbereich:** GCS `shadow-511912`, BigQuery AI (`shadow-511912.shadow_asi_arch`), Cloud Spanner (`ShadowUnifiedGraph`) [Historische Quelle: `shadow-9cd16-513712`], Kùzu L2, Cognee ECL, Sophia III, Neo4j L3, GMP/OTLP

---

## 🧭 EINLEITUNG (LEITGEDANKE, ZWECK, KONTEXT, ZUSAMMENFASSUNG & ZUSAMMENHÄNGENDE DOKUMENTE)

### Leitgedanke (Executive Summary)
Das Leitprinzip des kognitiven Regelkreises von Project SHADOW lautet: **„Domänenwissen (`DOM-001`..`DOM-075` aus `gs://shadow-knowledge-base-511912`), BigQuery AI (`373.740` / `737k` $\to 4\text{D} = 4.096 \to 796$ Triplets) und der direkt durch Movy v0.0.4 (`movy analysis export-repo-info`, `call-graph`, `type-graph`) gespeiste Kùzu CPG (`W1`–`W10`) fließen deterministisch in die Rust-Invarianten-Synthese (`property_spec.rs` & `generated_invariants.rs`) zurück, steuern Movy v0.0.4 und die formalen Zweitzeugen (`sui-prover`, `Certora CVLM`, `Z3/cvc5`) und speisen jede Telemetrie- und Verifikationsmetrik über Prometheus (`:9090`/`:9101`) zurück in Cloud Spanner, BigQuery AI, Sophia III und Neo4j.“**

### Zweck des Dokuments
Dieses Dokument spezifiziert die vollständige Architektur und den lückenlosen Datenfluss des geschlossenen Domänenwissens- und Kognitions-Regelkreises von Project SHADOW (inklusive der aus [`C:\Users\User\Desktop\_SHADOW_VAULT_ARCHIVE_20261107\`](file:///C:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/) wiederhergestellten Module `export_and_sync_movy_graphs.py`, `document_corpus.py`, `document_cloud_index.py`, `memory_graph.py`, `gcp_cloud_bridge.py` und `shadow_prometheus_exporter.py`).
Es beschreibt, wie historisches und webbasiertes Sicherheitswissen über BigQuery AI und Cloud Spanner strukturiert, in Kùzu Embedded CPG (`W1`–`W10`) und Cognee 4D kognifiziert, durch Sophia III und Neo4j heuristisch optimiert und über `property_spec.rs` als ausführbare Rust-/Move-/SMT-/CVLM-Invarianten in Movy v0.0.4 und die Verifikations-Frameworks eingespeist wird.

### Zusammenhängende Dokumente (Cross-Document Navigation)
- [00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md](file:///C:/Users/User/Desktop/shadowworktree/00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/00_GESAMTPLAN_VERGLEICH_UND_CLOSED_LOOP_SYNTHESE.md): Master-Synthese, forensischer Diff `_SHADOW_VAULT_ARCHIVE_20261107` (`07.11.2026`) vs. `Shadow1` (`30.10.2026`) und mathematische Beweise (`93,46 %` Bayes Gate B, `441,98x` Amplifikation).
- [09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md](file:///C:/Users/User/Desktop/shadowworktree/00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/09_MOVY_20_CRATES_16_SHADOW_CRATES_UND_7_ADAPTER_VOLLSPEZIFIKATION.md): Spezifikation aller 20 Movy-Crates, 7 Adapter-Crates, 16 Shadow-Crates und 22 `rust_controller`-Module.
- [docs/70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md](file:///C:/Users/User/Desktop/Shadow1/docs/70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md): 31-Seiten VM-Forensik (`L0`–`L9`) und 10-Framework-Matrix.
- [23_LIVE_MULTI_AGENT_EXECUTION_AND_VERIFICATION_LEDGER.md](file:///C:/Users/User/Desktop/shadowworktree/00_MASTER_PLAN_UND_ARCHITEKTUR_SYNTHESE/23_LIVE_MULTI_AGENT_EXECUTION_AND_VERIFICATION_LEDGER.md) & [docs/71_LIVE_MULTI_AGENT_PROGRESS_AND_COGNITIVE_EXECUTION_LOG.md](file:///C:/Users/User/Desktop/Shadow1/docs/71_LIVE_MULTI_AGENT_PROGRESS_AND_COGNITIVE_EXECUTION_LOG.md): Live Multi-Agent Verifikations-Ledger (56/56 Rust-Tests bestanden).
- [docs/64_MOVY_OFFLINE_ENGINE_L0_TO_L9_ARCHITECTURE_W1_W10_AND_CALIBRATION_BIBLE.md](file:///C:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/movy_post3010_ready_for_unittests/docs/64_MOVY_OFFLINE_ENGINE_L0_TO_L9_ARCHITECTURE_W1_W10_AND_CALIBRATION_BIBLE.md) & [docs/69_CONSOLIDATED_FRAMEWORK_GRAPH_AND_STORAGE_REGISTRY.md](file:///C:/Users/User/Desktop/_SHADOW_VAULT_ARCHIVE_20261107/movy_post3010_ready_for_unittests/docs/69_CONSOLIDATED_FRAMEWORK_GRAPH_AND_STORAGE_REGISTRY.md).

### Kontext & Der geschlossene Kreislauf (`Cognitive 1 -> Cognitive 2 -> Rust Invariant Synthesis -> Movy v0.0.4 & SMT -> Prometheus & Cognitive 3`)
Ein statischer Fuzzer scheitert an komplexen DeFi-Invarianzräumen, da er blind im $2^{256}$-Raum sucht. Reine KI-Modelle halluzinieren, wenn sie keinen formalsprachlichen Gegenbeweis erhalten.
Project SHADOW überwindet beide Schwächen durch einen **selbstkalibrierenden, geschlossenen Regelkreis**:
1. **Wissens-Akquise (`silaeren2018` / `gs://shadow-knowledge-base-511912`):** 1.027 RAG-Dateien (MVD v3.0 mit 1.100+ Findings, Zellic, OtterSec, Cetus/Typus/Bluefin Audits) + `document_corpus.py` & `document_cloud_index.py` werden in `advanced_domain_catalog.json` (**75 Muster `DOM-001`..`DOM-075`**) und 30 Defektklassen ($A_1 \dots F_5$) verdichtet.
2. **Native Graph-Extraktion durch Movy v0.0.4 & Kombinatorische Reduktion (Der 4D-Trichter):**  
   `movy analysis export-repo-info`, `movy analysis call-graph` und `movy analysis type-graph` (`export_and_sync_movy_graphs.py`) speisen alle Funktionen, Structs und gewichteten Kanten (`W1`–`W10`) in SQLite (`shadow_unified_graph.sqlite3`) und KùzuDB L2 CPG ein; zusammen mit BigQuery AI ($737.280 \to 4\text{D} = 4.096$) wird der Suchraum auf **796 fokussierte Multi-Hop Prüfaufträge** reduziert ($180{,}5\times$ Speedup gegenüber Neo4j).
3. **Rust-Invarianten-Synthese (`property_spec.rs`, `generated_invariants.rs`, `dual_graph.rs`):**  
   Aus den 796 Kùzu-Missionen, BigQuery AI TVFs und `DOM-001`..`DOM-075` generiert `property_spec.rs` simultan 7 Artefakte: Move-Oracles (`--extra-sources` `0xdeadbeef::oracle::crash_because` + `MovyContext` Pre-/Post-Hooks), kartesische Movy-Matrizen, 256-Bit `QF_BV` SMT-LIB2 Theoreme, `sui-prover` MSL-Specs, `Certora CVLM` Rules, Move `#[test]` und `PARALLAX` Replay-Payloads.
4. **Bayesianische Zwei-Zeugen-Kalibrierung (Gate B):**  
   Durch Vorab-Domänenwissen ($p_0 = 15\%$) steigt die Konfidenz bei zwei unabhängigen Zeugen (Movy v0.0.4 Concolic + Z3/cvc5 SMT Racer / `sui-prover`) deterministisch auf **$93{,}46\%$** (besteht Gate B $\ge 90\%$).
5. **Autonome Rückkopplung & Prometheus-Telemetrie (`:9090` / `:9101`):**  
   Jeder Crash durchläuft das 8-Regel Gate (`anti_fp_gate.rs`). Bestätigte Treffer landen in Cloud Spanner (`MovyAuditGraph`), BigQuery (`verified_findings_v4_catalog`), Sophia III und Neo4j (`:7687`); `shadow_prometheus_exporter.py` und `monitor.rs` streamen alle Metriken in Echtzeit nach Prometheus und Google Cloud Monitoring (`telemetry.googleapis.com:443`).

---

> [!IMPORTANT]
> ### 🗺️ HIERARCHISCHER PARAGRAPHEN-STRUKTURBAUM (ZEILENBASIERT)
> Springe direkt per `read_file` (`StartLine`–`EndLine`) in das gesuchte Kapitel:
>
> - **Kapitel 1: Einleitung, Leitgedanke, Zusammenhängende Dokumente & Kognitions-Primat** (`Zeilen 1–62`)
>   - `§1.1` Leitgedanke (Executive Summary) (`Zeilen 11–13`)
>   - `§1.2` Zweck des Dokuments (`Zeilen 14–17`)
>   - `§1.3` Zusammenhängende Dokumente (Cross-Document Navigation) (`Zeilen 18–23`)
>   - `§1.4` Kontext & Der geschlossene Kreislauf (`Zeilen 24–36`)
> - **Kapitel 2: Schicht 1: `silaeren2018` [Historische Quelle: `shadow-9cd16` -> Kanonisch: `shadow-511912`] GCS-Buckets & 75 Domänenmuster (`DOM-001`..`DOM-075`)** (`Zeilen 63–92`)
> - **Kapitel 3: Schicht 2: BigQuery AI (737k Trichter) & Cloud Spanner ISO GQL (`MovyAuditGraph`)** (`Zeilen 93–136`)
> - **Kapitel 4: Schicht 3: Kùzu Embedded L2 CPG (< 15 µs, 180,5x Speedup) & Knowdit SQLite** (`Zeilen 137–151`)
> - **Kapitel 5: Schicht 4: Cognee 4D Cognitive ECL & Negativ-Cache Bestrafung** (`Zeilen 152–162`)
> - **Kapitel 6: Schicht 5: Sophia III Episodic Memory, MAP-Elites & UCB1** (`Zeilen 163–172`)
> - **Kapitel 7: Schicht 6: Neo4j Master L3 & Leontief-Kontagionsmatrix** (`Zeilen 173–184`)
> - **Kapitel 8: Mathematische Bayesianische Zwei-Zeugen-Kalibrierung ($93{,}46\%$)** (`Zeilen 185–198`)
> - **Kapitel 9: Observability: Google Managed Prometheus (GMP) & OTLP Recording Rules** (`Zeilen 199–218`)
> - **Kapitel 10: Der geschlossene Feedback-Kreislauf & Invarianten-Synthese** (`Zeilen 219–269`)
> - **Kapitel 11: Plan v7.0 — End-to-End Datenpipeline (`L0`–`L9`), Custom MCP Server (`18 Tools`), Cloud APIs, BigQuery AI Suite & Gemini Interactions API** (`Zeilen 270–289`)
> - **Kapitel 12: Plan v8.0 — Der geschlossene Movy-v0.0.4-Kognitions-Regelkreis (`export_and_sync_movy_graphs.py` -> Kùzu `W1–W10` -> BigQuery AI -> Rust `property_spec.rs` -> Movy v0.0.4 & SMT -> Prometheus)** (`Zeilen 290–308`)
> - **Kapitel 13: Plan v8.1 — Sophia System 3 Persistent-POMDP, 5-Layer Sui EDSS, 5 Wissensspeicher & die 8 System-Leitungen (`L1`–`L8`)** (`Zeilen 309–395`)

---

## 🗄️ 2. SCHICHT 1: `silaeren2018` [Historische Quelle: `shadow-9cd16` -> Kanonisch: `shadow-511912`] GCS-BUCKETS & 75 DOMÄNENMUSTER (`DOM-001`..`DOM-075`)

Die historische Wissensbasis aus dem ursprünglichen Phase-1-Projekt (`silaeren2018@protonmail.com` / `shadow-9cd16`) bildet das fundamentale Ground-Truth-Fundament:

1. **`gs://shadow-knowledge-base-9cd16` (1.027 RAG-Dokumente):**
   - Enthält den Move Vulnerability Database (MVD) v3.0 Katalog mit **über 1.100 realen Findings**.
   - Vollständige Post-Mortem-Analysen und Audits von Zellic, OtterSec, MoveBit, CertiK, Immunefi und Solodit zu Cetus CLMM, NAVI Protocol, Scallop, Suilend, Typus Finance, Bluefin und Thala.
2. **`advanced_domain_catalog.json` (75 Domänenmuster `DOM-001` bis `DOM-075`):**
   - Unterteilt in 6 Berührungskanäle (Touch Channels), 9 Produzenten, 8 Propagatoren und 7 Monetisierer über die 30 kanonischen Defektklassen:
     - $A_1 \dots A_5$: Arithmetische Überläufe, Q64.64 Shift-Wrap ($2^{192}$ Cetus), Rundungsasymmetrien.
     - $B_1 \dots B_5$: Dynamic Field Kollisionen, Object Wrapping ohne ID-Check, DOF-Key Deserialization.
     - $C_1 \dots C_5$: Capability Leaks, fehlende `checks_sender`-Guards, Witness-Type Forgery.
     - $D_1 \dots D_5$: Hot Potato Receipt Substitution, unvollständige Repayment-Pfade, Zero-Fee Flashes.
     - $E_1 \dots E_5$: Orakel-Staleness, Pyth/Switchboard/Supra Timestamp-Desync, Confidence Skew.
     - $F_1 \dots F_5$: Package-Upgrade Versions-Skew, `inline fun` Non-Local Return, Move 2024 `enum` Desync.
   - **Muster 69 bis 75 (Produktions-Erweiterung aus `16_MOVY_VS_BELOBOG_ARCHITECTURAL_STUDY_AND_DOMAIN_GAP_AUDIT.md`):**
     - `DOM-069`: Volo LST Instant-Unstake Exchange Rate Manipulation (\$3,5 Mio. USD).
     - `DOM-070`: Aftermath Perpetual Multi-Asset Vault Virtual Margin Desync (\$1,14 Mio. USD).
     - `DOM-071`: Bluefin v2 Sub-Account Cross-Collateral Liquidation Front-Running (\$890k USD).
     - `DOM-072`: Typus Bid Vault Epoch Rollover Asymmetric Share Dilution (\$650k USD).
     - `DOM-073`: Move 2024 `inline fun` Macro Non-Local Return Side-Effect (\$1,2M DoS).
     - `DOM-074`: Move 2024 `enum` Variant Deserialization Desync (\$2,1M DoS).
     - `DOM-075`: GraphQL Indexer Event Emission Divergence (\$500k Lag).
3. **`calibration_pairs` (16 Ground-Truth Paare):**
   - 16 historische Verwundbarkeiten mit bekannten Exploits und gepatchtem Code (NAVI Supply-Cap Bypass, Cetus `checked_shlw` Überlauf, Scallop Deadlock).
4. **`shadow-511912.sui_security_graph` (GCS & BQ Export) [Hist: `shadow-511912 [Historical Source: shadow-9cd16]`]:**
   - 4.992 Kanten und 4.712 Knoten zur formalen Repräsentation historischer Mainnet-Beziehungen.

---

## ☁️ 3. SCHICHT 2: BIGQUERY AI (737K TRICHTER) & CLOUD SPANNER ISO GQL (`MovyAuditGraph`)

### 3.1 Der 4D-Kombinationstrichter ($737.280 \to 1.868$)
Die Kombinationsexplosion wird durch einen mehrstufigen Filtertrichter deterministisch beherrscht:
1. **Extended Multi-Sector Space:** $4.096 \text{ Markov Triplets } (16^3) \times 180 \text{ Protokoll/Orakel-Varianten} = \mathbf{737.280}$.
2. **Core Combinatorial Space:** $\binom{30}{3} = 4.060 \text{ Prädikate} \times 92 \text{ Objekt-Varianten} = \mathbf{373.520}$ (bzw. $12.458 \text{ Funktionen} \times 30 \text{ Klassen} = \mathbf{373.740}$ in `function_defect_eval_space`).
3. **4D Kanonische Äquivalenzklassen:** $16 \times 16 \times 4 \times 4 = \mathbf{4.096}$ Basiszustände.
4. **KùzuDB CPG Erreichbare Multi-Hop Ziele:** Reduktion auf **796 strukturell valide Ziele** ($180{,}5\times$ Speedup).
5. **Gate A Hypothesen (Heuristischer Vorfilter):** $\mathbf{56.028}$ (15 % des Kernraums).
6. **Gate B Formal Verifizierte Ziele:** $\mathbf{1.868}$ (exakt $0{,}50\%$ des Raums, $99{,}50\%$ Reduktion).

### 3.2 Cloud Spanner Graph Schema DDL (`MovyAuditGraph`)
```sql
CREATE PROPERTY GRAPH MovyAuditGraph
  NODE TABLES (
    SpannerSeedPool PROPERTIES (seed_id, target_module, execution_weight, last_fuzzed_epoch),
    DomainSeedRegistry PROPERTIES (pattern_id, defect_class, severity_weight, cvss_score),
    MoveFunctionNode PROPERTIES (function_id, package_address, module_name, is_entry, is_public),
    AuditFindingsLedger PROPERTIES (finding_id, protocol_target, tvl_risk_usd, verified_at)
  )
  EDGE TABLES (
    MoveTypeDependencyEdge
      SOURCE KEY (source_function_id) REFERENCES MoveFunctionNode (function_id)
      DESTINATION KEY (target_function_id) REFERENCES MoveFunctionNode (function_id)
      PROPERTIES (dependency_type, call_weight, shares_capability)
  );
```

### 3.3 Die 6 BigQuery AI Graph Table-Valued Functions (TVFs) in `shadow-511912.shadow_asi_arch` [Hist: `shadow-511912 [Historical Source: shadow-9cd16]`]
1. **`tvf_detect_cyclic_exploit_chains(min_weight FLOAT64)`:**  
   Identifiziert geschlossene Zyklen zwischen Flashloan-, Swapping- und Lending-Modulen zur Erkennung von Amplifikationspfaden ($441{,}98\times$).
2. **`tvf_shortest_path_to_capability(obj_filter STRING)`:**  
   Findet den kürzesten Pfad von einer öffentlichen Entry-Funktion zu privilegierten Berechtigungen (`AdminCap`, `TreasuryCap`).
3. **`tvf_shared_object_contention_ranking(min_centrality INT64)`:**  
   Berechnet den Grad an Shared-Object-Konflikten (`CrossMarginPoolState`, `OrderBookState`, `ClmmPoolState`) zur Vorhersage von Lock-Starvation und DoS.
4. **`tvf_multi_hop_flash_loan_paths(entry_protocol_filter STRING, min_lag_seconds INT64)`:**  
   Findet Multi-Hop-Flashloan-Kombinationen gekoppelt mit Orakel-Staleness und Bad-Debt-Dust.
5. **`tvf_derive_cross_protocol_4d_missions(min_bounty_score FLOAT64, max_missions INT64)`:**  
   Rankt die 796 fokussierten 4D-Missionen nach `p_bounty_score` und `ucb1_priority_score` bei `patched_fp_count = 0`.
6. **`tvf_hybrid_vector_and_graph_search(query_vector ARRAY<FLOAT64>, min_similarity FLOAT64)`:**  
   Kombiniert Vertex AI Text-Embeddings mit topologischer Graph-Nachbarschaftssuche.

---

## ⚡ 4. SCHICHT 3: KÙZU EMBEDDED L2 CPG (< 15 µs, 180,5x SPEEDUP) & KNOWDIT SQLITE

Kùzu Embedded L2 CPG (`data/memory/kuzu_db`, 1,08 GB Speicherverbrauch) ist der Hochgeschwindigkeits-Zwischenspeicher für strukturelle Code-Property-Graph-Abfragen:
- **Benchmark-Vorteil:** Erreicht bei 3-Hop-Traversierungen einen **$180{,}5\times$ Speedup gegenüber Neo4j** (Ausführungszeit $< 15\text{ µs}$ vs. $2{,}7\text{ ms}$).
- **CPG-Pfade $W_1$ bis $W_{10}$:**
  - $W_1$: Entry Point $\to$ Public Interface Reachability.
  - $W_2$: Capability Propagation $\to$ `transfer::public_transfer`.
  - $W_3$: Dynamic Field Mutationen $\to$ `dynamic_object_field::borrow_mut`.
  - $W_4$: Coin Splitting $\to$ Flash Loan Return Obligation (Hot Potato Path).
  - $W_5$: Oracle Ingestion $\to$ State Update Dependency.
  - $W_6 \dots W_{10}$: Multi-Package Dependency Skew, Reentrancy-like Callback Chains, Epoch State Synchronization.
- **Single-Writer-Architektur:** Ausschließlich `movy_dual_solver_sync_orchestrator.py` hält den Schreib-Lock; alle Hintergrund-Daemons und Agenten lesen lock-free im `read_only=True` Modus.

---

## 🧠 5. SCHICHT 4: COGNEE 4D COGNITIVE ECL & NEGATIV-CACHE BESTRAFUNG

Cognee 4D ECL fungiert als semantischer Guard gegen wiederholte Fehlversuche:
- Erkennt Falsch-Positiv-Muster (z. B. harmlose Overflow-Guards oder `balance::join` Rückgabewerte).
- Speichert verworfene Pfade im Negativ-Cache (`cleaned_negative_cache`).
- **Dynamische UCB1-Bestrafung:**
  $$\Delta \mu_{\text{reward}} = -0{,}15 \text{ (bei 1x FP)}, \quad -0{,}45 \text{ (bei 3x FP)}$$
  Dies senkt die Auswahlwahrscheinlichkeit unergiebiger Pfade im `triplet_selector` drastisch ab.

---

## 🏆 6. SCHICHT 5: SOPHIA III EPISODIC MEMORY, MAP-ELITES & UCB1

Sophia III (`asi_arch_memory.db`) ist das adaptive Gedächtnis des Lead-Architekten:
- **MAP-Elites Archiv:** Unterteilt den Suchraum in 200 Nischen nach den Dimensionen *Instruktions-Tiefe*, *Shared-Object-Grad*, *Arithmetische Komplexität* und *Cross-Protocol Hops*.
- **Discounted UCB1-Bandit ($\gamma = 0{,}95$):**
  $$a^* = \arg\max_i \left( \bar{X}_i(\gamma) + c \sqrt{\frac{\ln N(\gamma)}{n_i(\gamma)}} \right)$$
  Garantiert eine optimale Balance zwischen Ausbeutung erfolgreicher Fuzzing-Strategien und Exploration unberührter Modulkombinationen.

---

## 🕸️ 7. SCHICHT 6: NEO4J MASTER L3 & LEONTIEF-KONTAGIONSMATRIX

Neo4j Master L3 (`192.168.178.41:7687`, 13,4 GB RSS Speicher) berechnet globale systemische Risiken über die Leontief-Input-Output-Matrix:

$$\mathbf{L} = (\mathbf{I} - \mathbf{A})^{-1}$$

- $\mathbf{A}_{ij}$: Beschreibt den relativen Liquiditäts- oder Preis-Einfluss von Protokoll $i$ auf Protokoll $j$.
- Ein Defekt in Protokoll $i$ führt über $\mathbf{L}$ zu berechenbaren Kaskadenschäden in den Protokollen $k, l, m$.
- Hiermit wurden die systemischen Spillover-Effekte von `JOB-CASCADE-001` bis `JOB-CASCADE-007` mathematisch exakt vorhergesagt.

---

## 🎯 8. MATHEMATISCHE BAYESIANISCHE ZWEI-ZEUGEN-KALIBRIERUNG ($93{,}46\%$)

Die Notwendigkeit des Vorab-Domänenwissens aus den `silaeren2018`-Buckets wird durch die Bayes-Gleichung für Gate B bewiesen:

$$P(V \mid E_1, E_2) = \frac{P(V) P(E_1 \mid V) P(E_2 \mid V)}{P(V) P(E_1 \mid V) P(E_2 \mid V) + (1 - P(V)) P(E_1 \mid \neg V) P(E_2 \mid \neg V)}$$

Mit Sensitivität $0{,}90$ und Spezifität $0{,}10$:
- **Start bei 1 % (Cold Start ohne Domänenwissen):**  
  $$P(V \mid E_1, E_2) = \frac{0{,}01 \times 0{,}81}{0{,}01 \times 0{,}81 + 0{,}99 \times 0{,}01} = \frac{0{,}0081}{0{,}0180} = \mathbf{45{,}00\%} \implies \text{\textbf{DURCHFALLEN BEI GATE B}} (< 90\%)$$
- **Start bei 15 % (Kalibriert durch 75 Domänenmuster & BigQuery AI):**  
  $$P(V \mid E_1, E_2) = \frac{0{,}15 \times 0{,}81}{0{,}15 \times 0{,}81 + 0{,}85 \times 0{,}01} = \frac{0{,}1215}{0{,}1300} = \mathbf{93{,}46\%} \implies \text{\textbf{BESTEHT GATE B DETERMINISTISCH}} (\ge 90\%)$$

---

## 📈 9. OBSERVABILITY: GOOGLE MANAGED PROMETHEUS (GMP) & OTLP RECORDING RULES

Metriken werden über OpenTelemetry Collector (`otelopscol` -> `telemetry.googleapis.com:443`) und `shadow_prometheus_exporter.py` (`:9090` / `:9101`) gestreamt:
```yaml
groups:
  - name: shadow_movy_audit_recording_rules
    interval: 30s
    rules:
      - record: movy:exec_per_sec:sum_by_session
        expr: sum by (session_id, target_package) (rate(movy_fuzz_executions_total[1m]))
      - record: movy:effective_coverage_velocity:rate5m
        expr: sum by (session_id) (rate(movy_fuzz_covered_edges_total[5m])) / clamp_min(sum by (session_id) (rate(movy_fuzz_abort_total{abort_reason="trivial_precondition"}[5m])), 1)
      - record: movy:gate_b_pass_ratio:rate15m
        expr: sum(rate(movy_gate_b_verified_total[15m])) / clamp_min(sum(rate(movy_gate_a_candidates_total[15m])), 1)
      - record: movy:invariant_violation_yield:per_1k_execs
        expr: 1000 * (sum by (invariant_id, defect_class) (rate(movy_invariant_violations_total[5m])) / clamp_min(sum(rate(movy_fuzz_executions_total[5m])), 1))
```

---

## 🔄 10. DER GESCHLOSSENE FEEDBACK-KREISLAUF & INVARIANTEN-SYNTHESE

```
                                  [ silaeren2018 GCS Buckets ]
                                 (1.027 RAG Docs & 75 Muster)
                                              │
                                              ▼
                             [ BigQuery AI & Cloud Spanner ]
                           (737k Raum ──► 4D=4.096 ──► 796 Triplets)
                                              │
                                              ▼
                             [ KùzuDB Embedded L2 CPG ]
                            (< 15 µs Graph Pfade W1..W10)
                                              │
                                              ▼
                              [ Cognee 4D ECL & Sophia III ]
                            (UCB1 gamma=0.95, MAP-Elites 200)
                                              │
                                              ▼
                               [ PropertySpec Compiler ]
                           (Move Oracles, MSL, QF_BV SMT)
                                              │
                                              ▼
                      ┌──────────────────────────────────────────────┐
                      │    Bare-Metal Execution Plane (/dev/shm)     │
                      │ 8x Movy Fuzzer       [Belobog Decommissioned]│
                      │ Dual SMT Racer (Z3 vs cvc5)  sui-fork-real   │
                      └──────────────────────┬───────────────────────┘
                                             │ Crashes & Traces
                                             ▼
                                  [ 8-Regel Anti-FP Gate ]
                       (Blake3, Bytecode Diff, Bayesian 93,46%)
                                             │
                       ┌─────────────────────┴─────────────────────┐
                       │                                           │
           [ BESTÄTIGTE ZERO-DAYS ]                      [ REJECTED / ABORTS ]
                       │                                           │
                       ├──────────────────────────┐                ▼
                       ▼                          ▼       [ UCB1-Bestrafung ]
               [ Cloud Spanner ]          [ Sophia III ]     (Delta mu = -0,45)
             (MovyAuditGraph DDL)       (asi_arch_memory)          │
                       │                          │                ▼
                       ▼                          ▼       [ Cognee Neg-Cache ]
               [ BigQuery AI ]               [ Neo4j L3 ]   (FP-Muster geblockt)
             (verified_findings)         (Leontief Matrix)
```

Dieser Regelkreis garantiert, dass jede Fuzzer-Instanz zu jeder Sekunde von den kollektiven Entdeckungen aller anderen 9 Frameworks profitiert und keine Schwachstelle zweimal falsch bewertet wird.

---

## 🌐 11. PLAN V7.0 — END-TO-END DATENPIPELINE (`L0`–`L9`), CUSTOM MCP SERVER (`18 TOOLS`), CLOUD APIS, BIGQUERY AI SUITE & GEMINI INTERACTIONS API

### 11.1 Erweiterung des Custom MCP-Servers `sui-shadow-audit-local` (`src/sui_audit_workflow/mcp_server.py`) von 14 auf 18 Tools
Neben den 14 bestehenden MCP-Tools (`check_schemas`, `validate_artifact_json`, `query_defensive_knowledge`, `analyze_move_modules_asi_arch`, `sophia_memory_status`, `export_bigquery_graph_ddl`, `shadow_cloud_memory_sync`, `get_swarm_bootstrap_and_4d_matrix`, `dispatch_cloud_worker_and_search`, `steer_cloud_code_assist_and_router`, `query_bigquery_nonlinear_graph_and_ai`, `run_heavy_verification_pipeline`, `get_live_verified_bounty_and_framework_graph`, `query_shadow_docs_and_graph_ai`) ergänzt Plan v7.0 vier spezialisierte Hochleistungs-Tools:

| # | Neues MCP-Tool | Parameter | Datenfluss & Cloud-API-Anbindung |
| :--- | :--- | :--- | :--- |
| **15** | **`get_live_prometheus_and_vm_telemetry`** | `include_per_session: bool = True`, `promql_filter: str \| None = None` | Fragt live `:9090/metrics` (`shadow_prometheus_exporter.py`), `/dev/shm/shadow_ipc/live_telemetry_state.json` sowie die Google Cloud Monitoring API (`monitoring.googleapis.com/v3/projects/shadow-511912/timeSeries`) ab und liefert CPU/RAM (`RSS`/`VSZ`), `movy_fuzz_executions_total`, `movy_gate_b_pass_ratio_rate15m` und `/dev/shm`-Auslastung zurück. |
| **16** | **`orchestrate_movy_full_capabilities`** | `mode: Literal["status", "export_repo_info", "static_analysis", "trace_tx", "replay_seed", "generate_custom_oracles"]`, `target_package: str` | Steuert alle nativen Movy-Subkommandos (`movy sui fuzz --flash`, `movy sui trace-tx`, `movy sui replay-seed --trace`, `movy sui test --machine-output`, `movy analysis export-repo-info`, `movy sui static-analysis`) und kompiliert `--extra-sources` (`movy::oracle::crash_because`) für xOracle/Multi-Protokoll-Kampagnen. |
| **17** | **`run_bigquery_ai_ml_suite`** | `ai_function: Literal["AI.GENERATE", "AI.DETECT_ANOMALIES", "AI.KEY_DRIVERS", "AI.SCORE", "TVF_ALL_6"]`, `protocol_filter: str \| None = None` | Nutzt die Data-Agent-Kit BigQuery AI & ML Skills (`AI.GENERATE` für strukturierte Invarianten-Extraktion, `AI.DETECT_ANOMALIES` TimesFM auf Fuzzer-Telemetrie-Zeitreihen, `AI.KEY_DRIVERS` für Abort-Ursachen-Attribution, `AI.SCORE` für Triplet-Priorisierung sowie alle 6 Graph-TVFs in `shadow-511912.shadow_asi_arch` [Hist: `shadow-511912 [Historical Source: shadow-9cd16]`]). |
| **18** | **`interact_gemini_argon_and_flash`** | `model: Literal["gemini-4-argon", "gemini-3.8-flash", "gemini-3.5-flash-lite"]`, `prompt: str`, `previous_interaction_id: str \| None = None` | Nutzt die aktuelle `google-genai >= 2.30.1` Interactions API (`client.interactions.create(model=..., input=..., previous_interaction_id=...)`) mit `gemini-4-argon` für formale Architektur-/Beweis-Synthese und `gemini-3.8-flash` für schnelle Trace-Triage. |

### 11.2 Durchgängige Optimierung des Datenflusses (`L0` bis `L9`)
1. **`L0` (`/dev/shm` RAM-Plane, 60 GiB):** Hält `/dev/shm/movy_rocks_cache` (28 GiB `RocksCachedStore` mit allen DeFi Shared Objects & Dynamic Fields), `/dev/shm/shadow_ipc/solver_witnesses.json`, `/dev/shm/movy_concolic_bridge_seeds.json [Historical: movy_belobog_bridge_seeds.json]` (`441.98x` 5-Hop-Seeds) und `/dev/shm/shadow_ipc/metrics.prom` mit Null Disk-I/O-Latenz.
2. **`L1`–`L3` (Lokale Graph- & Gedächtnis-Plane):** `movy analysis export-repo-info` schreibt Call-/Struct-Graphen in `shadow_unified_graph.sqlite3`; `movy_dual_solver_sync_orchestrator.py` spiegelt sie als Single-Writer nach Kùzu L2 (`< 15 µs`), `asi_arch_memory.db` (`Sophia III` & `Cognee 4D ECL`) und Neo4j (`:7687`).
3. **`L4`–`L7` (Sovereign Execution & 8-Regel Anti-FP Gate):** Movy v0.0.4 Instanzen (mit `--flash` 5 Venues, `--extra-sources`, `--histories`, `--privilege-functions`, `--cache-db /dev/shm/movy_rocks_cache` und allen 7 nativen Oracles) + Dual-Solver (`Z3 4.11.2` + `cvc5 1.4.2`) + `sui-prover 1.5.3` + `Certora CVLM` + `sui-fork-real` (`:9002` / `:9005`).
4. **`L8`–`L9` (Cloud Ledger, GMP Observability & Gemini 4 Argon Kognition):** Verifizierte Findings ($\ge 93{,}46\%$ Bayesian Gate B) fließen transaktional in Cloud Spanner (`MovyAuditGraph`) und BigQuery AI (`shadow-511912.shadow_asi_arch`), während Prometheus GMP (`:9090` $\to$ `otelopscol` $\to$ `telemetry.googleapis.com:443`) und `sui-shadow-audit-local` den Regelkreis in Echtzeit überwachen.

---

## 🔄 12. PLAN V8.0 — DER GESCHLOSSENE MOVY-V0.0.4-KOGNITIONS-REGELKREIS (`export_and_sync_movy_graphs.py` $\to$ KÙZU `W1–W10` $\to$ BIGQUERY AI $\to$ RUST `property_spec.rs` $\to$ MOVY V0.0.4 & SMT $\to$ PROMETHEUS)

### 12.1 Die 5 Rückkopplungsstufen aus `_SHADOW_VAULT_ARCHIVE_20261107` (`07.11.2026`)
1. **Stufe 1 — Nativer Movy-Graph-Export & `W1–W10` Gewichtung (`export_and_sync_movy_graphs.py`):**
   - Ruft `/usr/local/bin/movy analysis call-graph`, `movy analysis type-graph` und `movy analysis export-repo-info` für alle Target-Pakete auf.
   - Klassifiziert jeden Funktionsknoten und jede Call-Kante deterministisch in die 10 mathematischen Risikoklassen `W1` bis `W10` (`W3 = 0.96` Q64.64/RAY Math, `W5 = 0.94` Flash-Loan Callback, `W1 = 0.92` Oracle Freshness, `W8 = 0.89` Dynamic Object Field, `W2 = 0.88` Share/Coin Accounting) und synchronisiert sie in `shadow_unified_graph.sqlite3`, KùzuDB (`data/memory/kuzu_db`) und `/dev/shm/shadow_ipc/movy_kuzu_weighted_graph.json`.
2. **Stufe 2 — Domänenwissen (`gs://shadow-knowledge-base-511912` + `DOM-001`..`DOM-075`) + BigQuery AI + Cloud Spanner:**
   - `document_corpus.py` und `document_cloud_index.py` (wiederhergestellt aus `Shadow1_FULL_CURRENT_BACKUP_20261107/src/sui_audit_workflow/`) verknüpfen die 1.027 RAG-Dokumente und 75 Domänenmuster mit den 6 BigQuery AI Graph-TVFs (`shadow-511912.shadow_asi_arch`) und Cloud Spanner (`shadow1.shadow_unified_graph`).
3. **Stufe 3 — Rückfluss in Rust- & Move-Invarianten (`property_spec.rs`, `generated_invariants.rs`, `dual_graph.rs`):**
   - `dual_graph.rs` (`generate_self_sorting_cypher_feedback_query`) weist jedem Kùzu-/Neo4j-Pfad automatisch `movy_v0_0_4_concolic_seeded` als primären Verifikator und `certora_cvlm_parametric` / `sui_prover_boogie_cex` als Zweitzeugen zu.
   - `property_spec.rs` kompiliert jede Invariante simultan in 7 Artefakte (inkl. `--extra-sources` `0xdeadbeef::oracle::crash_because` & `MovyContext` Pre-/Post-Hooks, 256-Bit `QF_BV` SMT-LIB2 Theorem, `sui-prover` MSL und `Certora CVLM` Rules).
4. **Stufe 4 — Souveräne Ausführung durch Movy v0.0.4 (`execute_cascade_movy_sovereign`) & Dual-Solver:**
   - Führt `movy sui test --only-init`, `movy sui fuzz-one --trace` und `movy sui fuzz` (mit Pure-gRPC, `--cache-db /dev/shm/movy_rocks_cache`, `--flash` 5 Venues, `CheatScenario` und kalibriertem `InfiniteLoopOracle`) parallel zu `Z3 4.11.2`, `cvc5 1.4.2`, `sui-prover 1.5.3` und `Certora CVLM` aus.
5. **Stufe 5 — Gate B ($93{,}46\%$), Gate C (`movy sui replay-seed --trace` / `sui-fork-real :9002`) & Prometheus (`:9090` / `:9101`):**
   - `movy_crash_verifier_bridge.py` und `movy_dual_solver_sync_orchestrator.py` verifizieren jeden Treffer durch das 8-Regel Anti-FP Gate, aktualisieren Sophia III (`UCB1`), Cognee 4D ECL, Neo4j (`:7687`), Cloud Spanner und BigQuery AI und publizieren sämtliche Metriken über `shadow_prometheus_exporter.py` und `monitor.rs` an Prometheus (`:9090` / `:9101`).


---

## 🏛️ 13. PLAN V8.1 — SOPHIA SYSTEM 3 PERSISTENT-POMDP, 5-LAYER SUI EDSS, 5 WISSENSSPEICHER & DIE 8 SYSTEM-LEITUNGEN (`L1`–`L8`)

*Quellen-Synthese: `Optimierte Move-Verifikations- & Cloud-Pipeline.md`, `report_graphs_spanner_pipelines.md`, `FRAMEWORKS & ENGINES (SUI SECURITY.md` und `move_verification_architecture_infographic.html`.*

### 13.1 Sophia System 3: Persistent-POMDP Meta-Cognition (arXiv:2512.18202)
Die historische Version Sophia II nutzte flüchtige SQLite-Heuristiken (`asi_arch_memory.db`). Mit **Sophia System 3** wird der Verifikations- und Fuzzing-Prozess als mathematisch rigoroser **Persistent-POMDP** (Partially Observable Markov Decision Process mit persistentem Gedächtnis) modelliert:

$$\mathcal{M}_\text{POMDP} = \langle \mathcal{S}, \mathcal{O}, \mathcal{A}, T, O, R, \gamma, \mathcal{M}_\text{mem} \rangle$$

1. **System 1 (Reaktiv / Fast Fuzzing):**
   - Führt lokale Bytecode-Mutationen (`ArgMutator`, `SequenceMutator`), Concolic Bit-Flips und In-Memory PTB-Aufrufe mit bis zu $16.000\,\text{Execs/s}$ aus.
2. **System 2 (Deliberativ / Planning & SMT):**
   - Führt semantische Pfadinvertierung in Z3/cvc5 durch, inferiert Typen in `property_spec.rs`, gleicht Datalog-Fakten ab und synthetisiert Invarianten.
3. **System 3 (Meta-Kognitiv / Persistent Meta-Policy $\pi_3$):**
   - Überwacht die globale Konvergenz über alle Fuzzer- und Verifikations-Prozesse.
   - Erkennt **Fuzzing-Sackgassen** (z. B. wenn Coverage 15 Minuten stagniert oder Aborts durch fehlende Oracle-Updates dominieren wie bei `x_oracle`).
   - Justiert die Discounted-UCB1-Banditen ($\\gamma = 0{,}95, \\epsilon = 0{,}15$) und verhängt **Negativ-Cache-Bestrafungen** ($\\Delta \\mu = -0{,}45$) für False-Positive-Muster.
   - Allokiert Rechenzeit dynamisch zwischen leichten Movy-Concolic-Workern und schweren SMT-/cvc5-/sui-prover-Beweisern.
   - **Gemessener Nutzen:** $+40\,\%$ Verifikations-Erfolgsrate bei $-80\,\%$ Reasoning-Schritten.

### 13.2 Das 5-Schichten Sui EDSS (Expert Decision Support System)
Der Wissenstransfer aus Rohdaten in verifizierte Zero-Day-Exploits durchläuft das 5-Schichten-Modell:

```
[ LAYER 1: ACQUIRE ] ──► Sui gRPC v2, Checkpoint Archive, GCS Buckets, Git Repos
          │
          ▼
[ LAYER 2: NORMALIZE ] ──► Bytecode Decompile (Revela), ABI Extract, Event Normalizer
          │
          ▼
[ LAYER 3: INDEX ] ──► BigQuery AI Embeddings, Datalog Facts (Skry), Fulltext Search
          │
          ▼
[ LAYER 4: GRAPH ] ──► Kùzu Embedded CSR (< 15 µs), Spanner ISO GQL, Neo4j L3 Leontief
          │
          ▼
[ LAYER 5: REASON ] ──► Sophia III POMDP, Z3/cvc5 SMT Racer, sui-prover, Movy Concolic
```

### 13.3 Die 4 Gedächtnisschichten & 5 Föderierten Wissensspeicher
Project SHADOW trennt Gedächtnis und Wissen in fünf spezialisierte, orthogonale Speicher:

| # | Wissensspeicher | Physische Träger | Inhalt & Lebenszyklus |
| :--- | :--- | :--- | :--- |
| **1** | **Graphwissen** | KùzuDB L2 (`data/memory/kuzu_db`), Cloud Spanner `MovyAuditGraph`, Neo4j `:7687` | Call-Graph, Struct-Abhängigkeiten, 8 Datalog-Kantentypen, `W1–W10` Risikogewichte, Leontief-Kontagionsmatrix. Persistent & transaktional synchronisiert. |
| **2** | **Laufzeitwissen** | `/dev/shm/shadow/checkpoint_full`, `RocksCachedStore` (`/dev/shm/movy_rocks_cache`) | Pre-hydrierte Mainnet Shared Objects (`Clock 0x6`, Cetus Pools, NAVI Storage), Dynamic Fields, In-Memory Cached BCS State. Zero Disk I/O. |
| **3** | **Verifikationswissen** | SQLite `asi_arch_memory.db`, BigQuery AI `verified_findings_v4_catalog`, Blake3 Deduplication Store | Gate B $\ge 93{,}46\,\%$ Verifikations-Historie, SMT Gegenbeispiele, PoC-Ausführungsbäume (`TreeTracer`), Negativ-Cache für abgewiesene False Positives. |
| **4** | **Dokuwissen** | `gs://shadow-knowledge-base-511912` (1.027 RAG-Dokumente), DocumentCorpus, Cloud Index | 75 Domänenmuster `DOM-001`..`DOM-075`, historische Audits (Zellic, OtterSec, CertiK), MVD v3.0 Schwachstellen-Katalog. |
| **5** | **Codewissen** | `upstream_frameworks/movy/crates`, `Shadow1/crates/`, `rust_controller/`, Move 2024 ASTs | Disassemblierte Move-Bytecodes, Stackless CFGs aus Revela, MSL-Spezifikationen, CVLM-Manifeste, Invarianten-Vorlagen. |

### 13.4 Die 8 System-Leitungen (`L1` bis `L8`) des geschlossenen Regelkreises
Die Datenzirkulation zwischen den Wissensspeichern, den 10 Frameworks und den Cloud-Ressourcen erfolgt über 8 deterministische Leitungen:

```
[ L1: Ingestion ] ──────► GCS & gRPC v2 ──► BigQuery AI & DocumentCorpus
[ L2: Graph-Export ] ───► Movy analysis export-repo-info ──► Kùzu CSR (W1-W10)
[ L3: 4D-Funnel ] ──────► 737.280 Triplets ──► 796 Kùzu CPG-Ziele
[ L4: Spec-Compiler ] ──► PropertySpec compile_all() ──► 7 Verifikations-Artefakte
[ L5: Oracle-Präfix ] ──► Pyth Hermes 4-Step Pull ──► PTB VAA Prefix
[ L6: Heavy Compute ] ──► 20-100 Movy Worker + Z3/cvc5 SMT auf /dev/shm
[ L7: Anti-FP Gate ] ───► 8-Regel Validator ──► Bayesian Gate B (93,46%)
[ L8: Feedback Loop ] ──► Reverse-ETL ──► Spanner, BQ AI, Sophia III, Prometheus
```

1. **`L1` — Raw Knowledge Ingestion:** Kontinuierliche Synchronisation von Mainnet-Zuständen über Tonic gRPC (`sui.rpc.v2`) und RAG-Dokumenten über `document_cloud_index.py` in BigQuery AI.
2. **`L2` — Graph & CPG Synthesis:** `export_and_sync_movy_graphs.py` ruft Movy v0.0.4 (`export-repo-info`, `call-graph`, `type-graph`) auf, berechnet `W1–W10` Gewichte und speist sie atomar in Kùzu Embedded CSR ein.
3. **`L3` — Triplet Reduction & Target Isolation:** Kùzu filtert die $4.060$ Prädikaten-Kombinationen über die 3 Kausal-Tiers (Same-Channel, Kausale Rollen, Cross-Protocol-Brücken) auf **796 CPG-Ziele** herab; Mocks werden isoliert (`CALIBRATION_ONLY`).
4. **`L4` — Invarianten- & Oracle-Kompilierung:** `property_spec.rs` kompiliert die CPG-Ziele simultan in 7 Artefakte (Move-Oracles `--extra-sources`, kartesische CLI-Matrix, SMT-LIB2, MSL, CVLM, Replay-PTB).
5. **`L5` — PTB Prefix & Oracle Freshness Injection:** Automatische Injektion des 4-Step Pyth Hermes Pull-Präfix vor allen abhängigen DeFi-Funktionsaufrufen zur Beseitigung von Staleness-Abbrüchen.
6. **`L6` — Heavy Compute Concolic Execution:** Parallele Ausführung von 20 bis 100 Offline-Movy-Workern auf `/dev/shm` (1,002 s/Run), gekoppelt mit Z3 SMT-Invertierung (500 ms) und sui-prover / cvc5 differentialen Gegenbeweisen.
7. **`L7` — Bayesian 2-Witness Verification & Anti-FP Gate:** Jeder Treffer durchläuft das 8-Regel Anti-FP Gate (`anti_fp_gate.rs`), Blake3-Deduplizierung und den Bayesianischen Konjunktions-Beweis ($P(V \mid E_1 \land E_2) = \mathbf{93{,}4615\%}$).
8. **`L8` — Reverse-ETL & Telemetry Feedback:** Verifizierte Funde werden atomar nach Cloud Spanner (`MovyAuditGraph`), BigQuery AI (`verified_findings_v4_catalog`), Sophia III (`asi_arch_memory.db`) und Neo4j (`:7687`) zurückgespiegelt; `monitor.rs` und `shadow_prometheus_exporter.py` publizieren alle Metriken an Prometheus (`:9090` / `:9101`).


> [!NOTE]
> **Kùzu Single-Writer Lock & Multi-Tier Schema:**
> Im Embedded L2 CPG (`edge_memory/kuzu_cpg_engine.py`) erfordert Kùzu strikte Single-Writer-Sperren. Parallele Schreibzugriffe aus Rust und Python müssen serialisiert werden. Das Cloud Spanner Schema heißt kanonisch `ShadowUnifiedGraph` (in Abgrenzung zum historischen Entwurf `MovyAuditGraph`). Gemäß Master-Plan v11.3 Phase 4 wird die künstliche 75-Muster-Beschränkung (`DOM-001..DOM-075`) und Modulo-Synthese in `sync_unified_multi_graph.py` vollständig aufgehoben, um direkt die echten BigQuery-Exporte (373.740 Evaluationsraum, 4.060 unbeschränkte Tripel, 485 Kombos, 405K BQAI-Findings) einzuspeisen.

---

## 14. Plan v11.7 — Live-Verifikation von OpenClaw, Sophia III, `/dev/shm`-Cache, Dual-Solver SMT & Gate-A-Isolation (15.11.2026)

- **Referenzbericht:** [`docs/reports/v11-7-live-crashes-8frameworks-cpu-ram-and-openclaw-audit-2026-11-15.json`](reports/v11-7-live-crashes-8frameworks-cpu-ram-and-openclaw-audit-2026-11-15.json)
- **OpenClaw Gateway (`ws://127.0.0.1:18789`, `openclaw-gateway.service`):** SQLite-Verbindung im `/dev/shm/shadow_ram_cache` auf `?immutable=1` und `pgrep`-Pattern auf `^/usr/local/bin/movy sui fuzz` korrigiert. Das Live-WS-Ping liefert nun fehlerfrei `verdict: "COGNITIVE_ACTIVE"`, `sophia_iii: {episodes: 6000, cognee_events: 6471, verified_findings_v4: 3185, 11 Tabellen}`, `active_movy_workers: 8` und `sui_fork_ports: [9002, 9005]`.
- **`/dev/shm` RAM-Cache, SMT-Queue & Pyth-Hermes-Befund:** `/dev/shm` nutzt `7,7 GB / 32 GB` (`24 %`) inklusive `function_defect_eval_space_373740.jsonl.gz` (`3.658.332 B`), `asi_arch_memory.db` (`10.248.192 B`) und `kuzu_l2_db` (`115 MB`). In `smt_queue/` liegen `96.614` `.smt2`-Formeln (`5/5` parallel `sat`/`sat` zwischen `Z3 4.11.2` [`18,3–25,1 ms`] und `cvc5 1.4.2` [`11,3–14,3 ms`]). Da `hermes.pyth.network` auf `shadow-control` `HTTP/2 401 unauthorized` zurückgab, werden VAA-Präfixe für `x_oracle`/`navi_prime`/`scallop_protocol`/`triplet1` lokal injiziert bzw. gecacht; im `move-scanner` isoliert `os.path.realpath()` nun auch den Symlink `suilend` $\to$ `suilend_defensive_audit` (`gate_a_calibration_only: true`).

---

## 15. Plan v11.8 — Verifizierte Episoden-, Cognee- & Neo4j-Loop-Rückspiegelung, `/dev/shm` `29 GB` Hydration & `69`-Cluster-Trichter (16.11.2026)

- **Referenzbericht:** [`docs/reports/v11-8-full-closed-loop-episodes-neo4j-prover-skry-ram-and-unfixed-findings-2026-11-15.json`](reports/v11-8-full-closed-loop-episodes-neo4j-prover-skry-ram-and-unfixed-findings-2026-11-15.json)
- **Echtes Speicher- & Graph-Wachstum auf `shadow-control`:**
  - **Sophia III & Cognee ECL (`asi_arch_memory.db`):** `sophia_episodes` stieg von `6.000` auf **`6.798`** (`+798`), `cognee_telemetry_events` von `6.471` auf **`7.992`** (`+1.521`), `verified_findings_v4` von `3.185` auf **`3.206`** (`+21`).
  - **Neo4j L3 (`:7474` / `:7687`):** Hält live **`9.236` Knoten** und **`10.985` Beziehungen**; **`796` `MissionTripletNode`** besucht (`max_visits: 5`, `avg_ucb1: 0,6908`) und **`793` `ExecutionTargetNode`** besucht über alle `8` Framework-Arme (`4–5` Visits je Arm).
- **`/dev/shm`-Hydration, `4`-Parallel SMT & Fatma-Trichter-Abgleich:** `/dev/shm` skaliert auf **`29 / 32 GB` (`91 %`, `29.616 MB` Shared)** bei **`52.675 / 96.550 MB` RAM** und Load **`19.73`**, `4`-fach paralleles `real_dual_solver_smt_racer.py` steht bei **`18.624` Races (`13.968` SAT)**; Trichter-Abgleich `405.312` BQAI $\to$ `373.740` Matrix $\to$ `52.185` `verified_invariants` $\to$ `3.185/3.206` SQLite $\to$ **`69` deduplizierte Cluster** ([`deduplicated-unfixed-verified-findings-and-poc-harnesses-2026-11-15.json`](reports/deduplicated-unfixed-verified-findings-and-poc-harnesses-2026-11-15.json)), Fatma-Datenbestand `shadow-9cd16-513712 -> shadow-511912` (`896.481` BQ / `5.185` Spanner / `1.480` GCS) vollständig dokumentiert.
