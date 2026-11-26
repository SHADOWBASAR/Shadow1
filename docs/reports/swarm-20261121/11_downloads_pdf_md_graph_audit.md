# 11 — Vollständiges Audit aller Downloads PDF-, Markdown-, HTML/Graph- & Architektur-Dokumente (`C:/Users/User/Downloads`)

**Erstellt durch:** Spezialist `dl-pdf-md` (READ-ONLY Audit)  
**Datum:** `2026-11-22`  
**Vergleichs-Baseline im Repo:** `C:/Users/User/Desktop/Shadow1`, Branch `feat/movy-01-06-integration`, `HEAD = 549c99e` (*`feat(pkg-01-11): wire grounded SMT queue, Movy extra-sources/cognition hints, Gate-B 0.9346, UCB 0.95, Kuzu W2/upgrades, coupled PARALLAX, Sophia provenance & telemetry`*)  
**Sicherheits-/Hygiene-Nachweis:** Strikt READ-ONLY; **0** Credential-/Key-Dateien (`client_secret_*.json`, `*api key*`, `*.pem`, `*.key`) gelesen.

---

## 1. Executive Summary & Epistemische Einordnung

In `C:/Users/User/Downloads` wurden sämtliche **16 beauftragten Dokumentengruppen (23 Dateien)** sowie **6 ergänzende nicht-geheime Architektur-/Audit-Dateien** vollständig ausgewertet (inkl. PDF-Textextraktion via `pypdf`/OCR, Entfernung von 1,06 MB eingebetteten Base64-Formelbildern aus dem 1,15-MB-Master-Dokument und zeilenweiser Code-Verifikation gegen `Shadow1` `HEAD = 549c99e`).

### Epistemische Zeitschichten (zwingend trennen!)
1. **Historische Cloud-/Belobog-Ära (`2026-10-22` bis `2026-11-08`):** `01_GIT_FORENSIK...`, `02_APIS_BINARIES...`, `04_VERGLEICH...`, `09_CROSS_PACKAGE...`, `69_CONSOLIDATED...`, `69_MOVY_SOVEREIGN...`, `70_VM_COMPLETE...`, `COMPLETE_CRATES...`, `FINAL_10...`, `AUDIT_BERICHT...`, `FRAMEWORKS & ENGINES...`, `report_graphs_spanner_pipelines.md`, `SOLL_IST_VM...`, `wichTIg-chaTS.md`, `Optimierte Move-Verifikations- & Cloud-Pipeline.md`, `move_verification_architecture_infographic.html`, `SHADOW_COMBINATION_MASTER_REPORT.pdf`.
   - **Wichtig:** Diese Dokumente spezifizieren die **vollständige Ziel-Architektur** (Denksystem, Graphen, Mathematik, Pyth-Pull, 5 Flashloan-Venues, PARALLAX, Multi-Protokoll-Ketten), enthalten aber **veraltete Infrastruktur-Anker** (`shadow-9cd16`, `shadow-9cd16-513712`, `project-c51b7129`, VM `34.107.93.237`, Spot-VM1/VM2, Belobog-Aktivbetrieb) sowie historische unkalibrierte Zahlen (`542` Spanner-Findings, `$1.01B` TVL, `12.193` PoCs inkl. FP-Crashes, `20` statt `10` Movy Cargo-Crates).
2. **Übergangs- & Reaktivierungspläne (`2026-11-09` bis `2026-11-18`):** `neuer implementaionplan.md` (v8.2), `implementation_plan neuest.md` (Wave-2 / 18.11.), `shadow_reaktivierungsplan.md` (18.11.).
   - Korrigieren die Movy-Zählung (`10` Cargo-Workspace-Crates / `20` logische Subsysteme / `601` öffentliche Symbole), erzwingen **Zero-Belobog**, `shadow-511912` / `shadow-control` und decken reale Live-Abstürze (`kuzu` SEGV, `env.bin` Stubs, `GATE D` ohne BCS) auf.
3. **Forensische Primärquellen- & V14-Pläne (`2026-11-20`):** `v14_full_intelligence_and_governance_plan.md`, `shadow_extended_master_plan_and_forensic_audit_2026_11_20.md`, `shadow_primary_sources_audit_and_remediation_blueprint_2026_11_20.md`.
   - Liefern das schärfste Soll/Ist-Bild vor `PKG-01..11` (u. a. 0 echte Mainnet-`E3 > $100`-Funde wegen Utility-FP-Crashes, `W1:` vs. `W1_`, Neo4j `StateObjectNode = 0`, 93,9 % synthetische Group-1-Templates, 97,6 % `crates.io` in „Clean Move Advisories“, 8 unverdrahtete `_bound_crates`).
4. **Aktueller Repo-Stand (`HEAD = 549c99e`, `2026-11-21`):**
   - **Behoben durch `P2.5` + `PKG-01..11`:** `code_fb_edges_hit` in `main.rs`, `W1_` Prefix-Support in `invariant_synthesizer.rs`, `P9`/`P10` 2025–2026 Sui-Detektoren, `anti_fp_gate.rs` Fail-Closed (0 `default_true`), `scheduler.rs` $\gamma=0.95$ + `ParallaxForkReplay` + `StrategyFamilyBandit`, `src/sui_audit_workflow/scheduler.py` Zero-Belobog, `vm_execution_bridge.rs` + `movy_dual_solver_sync_orchestrator.py` `--extra-sources` & `kuzu_hints`, `movy/sched.rs` `mcs`-Fix, `shadow_movy_l0_l9_engine.py` `hits[:50]`-Entfernung, `sync_to_jetson.py` ohne `AutoAddPolicy`.
   - **Kritische Regression + weiterhin OFFENE Integrationslücken in `549c99e`:** Siehe Kapitel 3! Insbesondere das **Aushängen von 8 Denksystem-/Graph-Crates + `monitor.rs` in `PKG-09` (`F-27`)**, weiterhin **0 `StateObjectNode` in `storage_router.rs`** (Neo4j Auto-Combos tot), **0 Aufrufer für `puma_symbolic_engine.py`**, **0 `Leontief`-Anbindung**, **0 `record_state_priming..insider_like`**, **0 `diff_cross_package_upgrade`-Aufrufer in `main.rs`**, Rest-Bugs in `parallax_fork.rs` (`grpc.mainnet.sui.io`), `monitor.rs` (`gemini-3.8-flash`), `mcp_server.py` (`get_live_vm_and_belobog_telemetry`), `data/oracles/navi_prime_oracle.move` (`use belobog::oracle;`) und Cloud-Mocks (`adk_swarm_app/main.py`, überschriebenes `advanced_graph_functions.sql`).

---

## 2. Dokument-für-Dokument-Auswertung (Alle 16 Gruppen + Bonus-Inventar)

### Dokument 1: `SHADOW_COMBINATION_MASTER_REPORT.pdf` (191 KB, 2 Seiten)
- **Typ & Inhalt:** Kanonischer Kombinations-Risiko-Katalog über **20 Funde (`B01`..`B20`)** mit **21.679 Kombinationen** (`190` Paare, `1.140` Drillinge, `4.845` Vierer, `15.504` Fünfer) und einem gekappten Gesamt-TVL-Risiko von **`$164,086,550`**.
- **Prioritäts- & Witness-Klassifikation:**
  - `P1` (Bounty-ready + `>= $1M` gekappt): **26 Kombinationen** (`10` Paare, `10` Drillinge, `5` Vierer, `1` Fünfer) — alle beteiligten Funde besitzen vollen Witness.
  - `P2` (Bounty-ready, kleiner): **0**.
  - `P3` (braucht zuerst Z3-Witness): **14.811 Kombinationen**.
  - `EXCLUDE` (enthält `B01`, kein Witness): **6.842 Kombinationen**.
- **Top-10 nach gekapptem Risiko:** `B01+B02+B03` (`3.0x`) bis `B01+B02+B03+B04+B12` (`3.0x` bis **`75.0x`** bei `B01+B02+B03+B04+B07` und **`22.5x`** bei `+B08`) — **alle 10 stehen auf `NEEDS_WITNESS`**, da `B01` keinen Witness hat.
- **Lücken / Abweichungen zum Repo (`549c99e`):**
  - Die Top-10-Tabelle zeigt exemplarisch die historische Falle: Ein einzelner unwitnessed Fund (`B01`) dominiert die Ranking-Tabelle. Im aktuellen Repo ist der Multi-Combination-Katalog (`21.679` Kombinationen) nicht als live-aktualisierte, witness-gegatete Pipeline an `cross_protocol_correlator.rs` / `multi_protocol_aggregator.rs` angeschlossen; zudem fehlen echte PARALLAX-`E3`-Witnesses für die 26 als `P1` markierten Kombinationen.

---

### Dokument 2: `Optimierte Move-Verifikations- & Cloud-Pipeline.md` (1,15 MB; 890 Textzeilen / 89,5 KB + 177 Base64-Formelbilder)
- **Denksystem-Komponenten:**
  - **Interleaved Cognitive Cycle (`Cognitiv 1 → Cognitiv 2 → Exec → Cognitiv 3`)**: Domain Recall + Target-Isolation + Revela/SuiGPT MAD + MoveScanner/Skry/Movy (`Cog 1`) → Knowdit bipartites Matching (`1.954` Kanten × `1.226` Vulns) + 4-Stufen-Zustandsspezifikation + Prover/CVLM-Specs (`Cog 2`) → 20–100 Offline-Movy-Instanzen auf `/dev/shm` + TreeTracer + Z3 (500ms) + cvc5/Lean 4 (`Exec`) → Finding Reflector (Confirmed / Expected Behavior / Problematic Spec) + Gate B + Reverse-ETL (`Cog 3`).
  - **Sophia System 3 Persistent-POMDP** ($\langle S, O, A, T, O, R, \gamma, M_{\text{mem}}\rangle$ mit $\pi_1, \pi_2, \pi_3$, Self-Model, Theory-of-Mind, Forward Learning; +40 % Erfolg / −80 % Reasoning-Schritte).
  - **Zero-Drop Direct Mirroring (Antigravity Hooks):** `.agents/hooks.json` (`SessionStart`, `PreInvocation`, `PreToolUse`, `PostToolUse`, `PostInvocation`, `Stop`) + **Vertex AI Context Caching** (`cachedContents`, 32k Pro / 4k Flash, `ttl: 86400s`).
  - **EVM-Methodentransfer auf Sui Move:** **A1** (Revenue Normalizer in SUI/USDC, 5-Iterationen-Scaling-Cap, <24h Upgrade-Monitoring), **hevm equiv** (differentielles Move-Upgrade-Diffing $V_{\text{old}}$ vs. $V_{\text{new}}$), **greed** (Objektfeld-Pinning + Certora `cvlm::manifest::shadow`), **ReX** (Comment-Stripping + Typgraph-Synthese).
- **Mathematik-Modelle & Suchraum:**
  - **4D-Suchraum:** `737.280` ($4.096 \times 180$ Multi-Sektor) / `373.520` ($4.060 \times 92$ Kernraum) → 3-Stufen-Kausalfilter in Kùzu (`96` Same-Channel + `300` Producer→Propagator→Monetizer + `400` Cross-Protocol = **`796`** CPG-Ziele) → `56.028` Gate A (`15%`) → `1.868` Gate B (`0,5%`).
  - **Bayessche 2-Zeugen-Kalibrierung:** Kaltstart $p_0=1\% \implies 45{,}00\%$ (scheitert an Gate B) vs. kalibrierter Domänen-Prior $p_0=15\% \implies 61{,}36\%$ (1 Zeuge) → **`93,46%` (2 Zeugen, Gate B PASS)** → `99,23%` (3 Zeugen); **9-Felder-Domänen-Seed-Schema** (`class, invariant, precondition, touch, oracle, source, calibration, decay, prior_prob`).
  - **8 Modelle (`M1–M8` / `P1–P8`):** M1 Oracle-Lag+Breaker, M2/P1 Rounding/Truncation, M3/P3 Share-Inflation+Virtual Offset, M4 Package-Upgrade-Skew, M5 Invarianten-Konjunktion & Nahtprädikate, M6 Hot-Potato-Settlement, M7 Liquidations-Dust, M8/P5 Zins-/Reward-Index-Drift + P2 SHL Overflow, P4 Skalenbruch, P7 AMM-Slippage, P8 CLMM-Tick-Preis.
  - **10 Abflusspfade (`W1–W5` Pool, `W6–W10` Wallet):** W1 Shared-Obj ohne Auth, W2 Version-Skew, W3 Rundungsfarm, W4 Lag+Breaker, W5 Share-Inflation, W6 Cap-Leak, W7 Sponsored-Tx-Gas, W8 `Balance<T>` vs `Coin<T>`, W9 DF-Kollision, W10 Ungeprüftes Wrapping.
  - **Temporal/Kaskade/Markov/Poisson:** 4 Zoomstufen (T1 Intra-PTB .. T4 Upgrade-Diff), 6 Hidden Attack Patterns, Shannon-Entropie-Gate, D-UCB ($\gamma=0.95$) + MAP-Elites, 7-Stufen-Kaskade + absorbierende $9\times 9$ Markov-Kette, inhomogener Poisson-Prozess.
- **Graphen, Storage, Pipelines & Telemetrie:**
  - **5 Wissensspeicher / 4 Gedächtnisschichten / Sui EDSS 5-Layer Mesh** (`Acquire → Normalize → Index → Graph → Reason`): KùzuDB v0.11.3 (CSR, 180,5× Multi-Hop vs Neo4j), Graphnosis `.gai` (7-State-FSM + `UPGRADES_TO→STALE`), Neo4j 5.26, Sophia III SQLite, PUMA Symbolic Memory (Hyperon/MeTTa), Cognee ECL (`gliner_demo`), Cloud Spanner Graph (`MovyAuditGraph`, `SpannerSeedPool`, `DomainSeedRegistry`, `AuditFindingsLedger`), BigQuery AI (`VECTOR_SEARCH`, `AI.GENERATE_TABLE`, 4 Graph-TVFs inkl. **5-Hop 441,98× Zyklus `Pyth→NAVI→Scallop→Bucket→Cetus→Pyth`**).
  - **8 Kanonische Leitungen (`L1–L8`)**, **GMP (`googlemanagedprometheus`) + OTLP (`telemetry.googleapis.com`)** inkl. PromQL-Recording-Rules, **Apache Beam YAML Reverse-ETL (BigQuery → Spanner)**, **MCP Toolbox (`googleapis/mcp-toolbox` `tools.yaml`, Toolnamen ≤ 64 Zeichen)**.
- **Lücken zum Repo (`549c99e`):**
  - Antigravity `hooks.json` existiert im Repo nur als Minimal-Stubs (`scripts/hooks/inject_cognitive_state.py` 20 Z.); **kein** aktiver Vertex AI `cachedContents`-Cache; **keine** Beam-YAML-Dataflow-Pipeline; **kein** `googleapis/mcp-toolbox` `tools.yaml`; **kein** Lean-4/Charon/Aeneas-Pfad; **kein** A1 5-Iterationen-Cap oder Revenue-Normalizer-PTB-Swap; `tvf_detect_cyclic_exploit_chains` fehlt in `cloud_platform/advanced_graph_functions.sql`; `9-Felder-Seed-Schema` nicht in `data/knowledge/seed/*.json`.

---

### Dokument 3: `01_GIT_FORENSIK_RAM_FORK_UND_GESAMTARCHITEKTUR.md` (42,8 KB)
- **Kerninhalte:** Forensische 3-Phasen-Provenienz (`silaeren2018` Phase 1 32GB In-RAM `16.061 Exec/s` vs. Phase 2 SSD-IOPS-Bottleneck & Clap `--attacker`-Bug vs. Phase 3 Synthese); 6 GCP-Ursprungsprojekte (`shadow-511912`, `project-c3b3d2b0`, `shadow-9cd16`, `gen-lang-client`, `shadow-9cd16-513712`, `project-c51b7129`), **97 BigQuery-Einheiten** (32 fehlende Einheiten inkl. `autonomous_bqai_discovery_findings` 405.312 Zeilen + Dataset `sui_security_graph`), **7 GCS-Buckets** (1.365 Objekte inkl. `shadow_full_cluster_backup_20261030.tar.gz` & 1.027 RAG-JSONLs), 5 Ursachen der 96-GB-VM-Stagnation (`0x2::object MISSING_DEPENDENCY`, `--cache-db`, Public RPC 429, statische SMT-Schleife, TreeTracer-Leerlauf), 4 Grundlagen-PDFs (`07–10`), 5 Vault-Engines, 7 `crates_movy_adapted`, 24/24 Rust + 28/28 Python + 7/7 Adapter Tests, 5-Knoten-Topologie (PC, Jetson, Ubuntu Master-Neo4j `192.168.178.41:7687` 16.979 Knoten / 177.465 Kanten, Spot-VM1/VM2) und Leitungen `L1–L8`.
- **Namenskonflikt:** Definiert `M1–M8` in §5.2 als **Anti-FP/Duplikat-Guard-Modelle** (Hash, AST-Drift, Z3-Äquivalenz, Call-Graph-Isomorphie, State-Mutation-Overlap, Impact-Delta, Trace-Distance, Cross-Package-Disambiguation) — abweichend von den DeFi-Mathemodellen `M1–M8`!
- **Lücken zum Repo (`549c99e`):** Historisches Belobog-In-RAM-Design ist durch Zero-Belobog abgelöst; Ubuntu-PC Master-Neo4j (`192.168.178.41:7687`) und Jetson (`192.168.178.36`) sind noch nicht wieder per autorisiertem Sync/VPN an `shadow-control` angebunden; 32 BigQuery-Tabellen/Views und 1.027 RAG-JSONLs sind in `shadow-511912` gegen Parität zu prüfen.

---

### Dokument 4: `02_APIS_BINARIES_UND_VERTEX_BIGQUERY_MATH_OPTIMIERUNG.md` (41,3 KB)
- **Kerninhalte:** Vollständiges API-Inventar (112 vs. 94 vs. 3 GCP-APIs inkl. Claude Managed, ModelArmor, AgentIdentity, Spanner, VectorSearch), Sui GraphQL/JSON-RPC/gRPC-Endpunkte, Binary-Timestamp-Forensik (`30.10. 10:21–10:23 UTC`), **ADK 8-Agenten-Schwarm** (`Argon, Euler, Atlas, Krugman, Vulcan, Hermes, Pyrrho, Darwin`) + Vertex AI RAG Corpus (`6917529027641081856`) + Reasoning Engine (`2432902572919488512`), **3 BigQuery ISO-GQL Property Graphs** (`canonical_12node_context_graph`, `shadow_nonlinear_4map_graph`, `ShadowDocsKnowledgeGraph`), 4 Kardinalräume (`373.740`, `4.060`, `485`, `796`; Gesamtraum `779.052`), 7-Stufen-Kaskade ($P(\text{Bounty})=1{,}73\%$, 41,2 % Conversion, $R_{\text{sys}}=0{,}9999$), Poisson-Modell (88,12 %/Monat, $895 Kosten), 2-Zeugen Bayes Gate B (`93,46%`), D-UCB ($\gamma=0,95$) & Cetus BV256-Beweis ($val \ge 2^{192}$).
- **Lücken zum Repo (`549c99e`):** Vertex AI RAG Corpus & Reasoning Engine IDs in `cloud_platform/deploy_adk_agent_engine.py` zeigen historisch auf `shadow-9cd16`; die 8 ADK-Rollen sind in `cloud_platform/adk_swarm_app/main.py` noch nicht echt verdrahtet (hardcodierte Mock-Antwort `COMPOSED-RANK1-E1-F2-F1`); `ShadowDocsKnowledgeGraph` & `canonical_12node_context_graph` fehlen im laufenden Rust-Loop.

---

### Dokument 5: `04_VERGLEICH_PARALLEL_CHAT_DOC61_67_UND_50GB_BELOBOG_GOLD_FORK.md` (37,3 KB)
- **Kerninhalte:** Synthese Parallel-Chat (`docs/61–68`, 4 Gold-Läufe mit 36,56 Mrd. Instruktionen & 27,38 Mio. Seeds, 3 Fatale Bugs: `touch config.json` löschte `queue/`, 44-Byte Base58-Digest, `eval.json` vs `eval.jsonl`) vs. Enterprise-Stack (`779.052`-Raum, Spanner `sui_live_object_locks`, Ubuntu-PC Neo4j 17.645 Knoten / 181.390 Kanten).
- **Technische Beweise:**
  - **Bytecode v6 vs. v7 Mismatch:** Checkpoint `339738000` (Epoche `1296`, Bytecode v6) vs. `342286025` (Epoche `1304`, Bytecode v7) erzeugte `MISSING_DEPENDENCY: Module(0x2::object)` (`FunctionHandle 2`).
  - **Movy v0.0.4 (7 native Teilfunktionen `M-1..M-7`) + 7 `crates_movy_adapted` + 5 Invarianten (`DOM-BUCKET-048`, `DOM-ZELLIC-038`, `DOM-SUPRA-053`, `DOM-PYTH-014`, `DOM-VOLO-051`)**.
  - **9-Zustände-Markov-Kette** ($E[T\mid S_0]=3{,}529$, $P(S_8\mid S_0)=7{,}43\%$) und **Leontief Input-Output-Matrix** ($\mathbf{L}=(\mathbf{I}-\mathbf{A})^{-1}$, $\rho(\mathbf{A})=0{,}68$, $\text{Tr}(\mathbf{L})=6{,}85$, `$100k → $684.200` Cross-Protocol-Schock).
  - **Regel 8 (`balance::join` Linear Type Guard) & Regel 21 (Anti-Mock)**.
- **Lücken zum Repo (`549c99e`):** Belobog-Parallelbetrieb ist obsolet (Zero-Belobog); **Leontief-Matrix $\mathbf{L}=(\mathbf{I}-\mathbf{A})^{-1}$ hat in `rust_controller/src/main.rs` aktuell `0` Aufrufer** (`grep leontief = 0`); Spanner `sui_live_object_locks` ist nicht in den Live-Controller eingebunden.

---

### Dokument 6: `09_CROSS_PACKAGE_AND_MULTI_TIER_EXECUTION_MASTER_GUIDE.md` (14,4 KB)
- **Kerninhalte:** 4-Ebenen-Hardware-Topologie (PC Cockpit, Jetson Orin Nano Edge Sensor mit CUDA-Tensor-Filter, GCP Compute, Azure Foundry + GCP AI), Sui gRPC v2 (`SubscribeCheckpoints`, `SimulateTransaction`), **EVM-zu-Move Cross-Package-Adaptionen** (KASS, ReX, A1, Medusa/Echidna, Halmos/Kontrol, Certora), **4 Gedächtnisschichten (`M1` Kùzu/Neo4j/BQ, `M2` Sophia III/Cognee, `M3` PUMA/Hyperon MeTTa, `M4` Vertex/Azure Search)**, **4 getrennte Kartografie-Graphen (`Program`, `State`, `Economic`, `Causal`)**, Raumreduktion `4.060 → 796` + 5D MAP-Elites (`15%` Explorationsreserve), 17 Ground-Truth-Bounties (`JOB-TRUE-001..007` usw.).
- **Lücken zum Repo (`549c99e`):** Die 4 Kartografie-Graphen existieren nur in Python (`src/sui_audit_workflow/cartography_and_4maps.py`) und sind **nicht** in `rust_controller/src/dual_graph.rs` verdrahtet; **PUMA/MeTTa (`edge_memory/puma_symbolic_engine.py`) wurde in `PKG-08` zwar erweitert, hat aber `0` Aufrufer in `rust_controller/src/main.rs` und `0` Aufrufer in `src/sui_audit_workflow/`**; die historischen `JOB-TRUE-*`-Funde sind laut `shadow_extended_master_plan_2026_11_20.md` großteils Skript-Fixtures (nicht reale Mainnet-`E3`).

---

### Dokument 7: `69_CONSOLIDATED_FRAMEWORK_GRAPH_AND_STORAGE_REGISTRY.md` (12,6 KB)
- **Kerninhalte:** Kanonische Registry der **10 System-Schichten (`L0–L9`)**, **8 mathematischen Modelle (`M1–M8`)** (hier wieder leicht andere Nummerierung: M4 Cross-Pool Flashloan Receipt Spoofing, M5 TreeTracer Branch Guard Dominance, M6 CLMM Sqrt-Price Underflow, M7 DF Exfiltration, M8 Poisson Cluster!), **10 Kùzu-Pfade (`W1–W10`)** (auch hier abweichende Belegung: W1 Flashloan-Cycle, W2 Oracle-Staleness, W3 Cap-Delegation, W4 Shared-Obj-Contention, W5 DF-Borrow, W6 Upgraded-Pkg, W7 Div-before-Mul, W8 Unchecked-Cast, W9 Reentrancy, W10 View-Side-Effect!), 14 MCP-Tools (`sui-shadow-audit-local`), Storage-Schichten `L0–L9`, Anti-FP-Regeln 8 & 21.
- **Lücken zum Repo (`549c99e`):** Dokumentiert exemplarisch die **Schema-Drift bei `M1–M8` und `W1–W10`** (verschiedene Dokumente definieren `W1–W10` unterschiedlich; das produktive `shadow_movy_l0_l9_engine.py` nutzt die Pool/Wallet-Definition aus `Optimierte...`/`70_VM_COMPLETE`). Eine einzige verbindliche Kanon-Tabelle in `config/system-contracts.json` / Master §49 ist zwingend.

---

### Dokument 8: `69_MOVY_SOVEREIGN_CORE_20_CRATES_INTEGRATION_AND_BACKUP_STRATEGY.md` (14,1 KB)
- **Kerninhalte:** Strategischer Pivot von Belobog auf **Movy v0.0.4 Sovereign Core** + Datenerhaltungsgesetz + **vollständiges 22-Einträge-Crate-Mapping** auf die 7 Adapter in `crates_movy_adapted/` (`flash`, `sequence`, `dof`, `smt`, `oracles`, `graph`, `orchestrator`) inklusive Mapping aller 16 Root-Crates (`property-backends`, `property-model`, `validators`, `graph-store`, `graph-model`, `graph-projection`, `evidence-store`, `replay`, `campaign-controller`, `scheduler`, `model-router`, `context-builder`, `capability-registry`, `observability`) + `storage_router.rs` und A/B-Benchmark-Plan.
- **Lücken zum Repo (`549c99e`):**
  - Genau die hier als unverzichtbar gemappten Crates **`movy_adapter_graph`, `capability-registry`, `evidence-store`, `graph-model`, `graph-projection`, `graph-store`, `observability`, `search-planner`** wurden in `PKG-09` (`549c99e`) aus `rust_controller/Cargo.toml` ausgehängt (**Fehler `F-27`**), statt sie mit echten Callern zu integrieren!
  - `tests_ab_comparison/` existiert nicht im Repo.

---

### Dokument 9: `70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md` (82,6 KB; auch als 31-seitige Bild-PDF `audit-bericht-frameowrk-funtkone.pdf` in Downloads)
- **Kerninhalte:**
  - **Vollständige 10-Framework-Matrix & Custom-Patch-Forensik** (`movy` 15 Dateien `+1547/-1318` LoC: `meta.rs` MagicNumberPool, `append.rs` Law 1, `precision_loss.rs`, `env.rs` `deploy_dynamic_fields`, `grpc.rs` Pure-gRPC, `fuzz.rs` `movy_internal_graph.json`; `belobog` 15 Dateien).
  - **Python Control-Plane vs. Rust Execution-Plane** (`L0–L9`, `/dev/shm/shadow_ipc`).
  - **Forensische Live-Crash-Triage:** Beweist, dass **140/140 `movy_scallop_protocol_live`-Crashes 100 % False Positives** sind (`InfiniteLoopOracle` auf `wit_table::new pc:1` bei fehlendem `--objects` → lokale Version-9-`init()`-Objekte), `4/4` Belobog `0.json` leere Initial-GasCoin-Flushes sind, während in `navi_prime` (`40`) & `triplet1` (`93`) **133 echte `PrecisionLossOracle`-Treffer** (`allowed_success: true`) in `ray_math::ray_mul/ray_div` liegen.
  - **§7–§10 (Plan v6.0 & v7.0):** 20 logische Movy-Subsysteme, 6 Exec-Arten, 75 Domänenmuster (`DOM-001..075`), 6 BigQuery AI Graph TVFs, GMP/OTLP Recording Rules, **Quellcode-Befund zu auskommentiertem `FlashWrapper` in `movy-fuzz/src/operations/sui_fuzz.rs`**, Custom-Oracles `0xdeadbeef::oracle::crash_because` via `--extra-sources`, `--histories`, `--privilege-functions`, `RocksCachedStore`, MCP-Erweiterung auf 18 Tools.
- **Lücken zum Repo (`549c99e`):**
  - `FlashWrapper` in `external_frameworks/movy/crates/movy-fuzz/src/operations/sui_fuzz.rs` ist weiterhin kaum/nicht voll über alle 5–6 Venues aktiviert (`grep FlashWrapper = 1`!).
  - `InfiniteLoopOracle`-Back-Edge-Restriktion (`target < pc`) & Utility-Filter (`string_tools`, `ymd_from_unix_ms`, `wit_table::new`) müssen gegen Live-Movy-Crashes verifiziert werden.
  - `movy` hat real **10 Cargo-Crates** (20 logische Subsysteme), nicht 20 Cargo-Crates.

---

### Dokument 10: `COMPLETE_CRATES_PARALLAX_PYTH_AND_PIPELINE_DEBUG_PLAN.md` (24,0 KB)
- **Kerninhalte:**
  - Zeilen-für-Zeilen-Audit der 28 Root-Workspace-Member, `rust_controller` und `crates_movy_adapted`.
  - **Konkrete Bugs in `rust_controller`:** `parallax_fork.rs` (`https://grpc.mainnet.sui.io:443`, `10.0.1.5:50051`, CP `54_000_000`, JSON-RPC gegen Pure-gRPC `:9002/:9005`), `vm_execution_bridge.rs` (`movy fuzz` statt `movy sui fuzz`), `scheduler.rs` (stationärer UCB1 ohne Persistenz).
  - **PARALLAX vs. Sui-Fork Architektur:** Erklärt `:9002` (`3.0 MB` Delta-RocksDB, CP `339738000`) & `:9005` (`2.1 MB`, CP `341905794`) vs. `/dev/shm/shadow/checkpoint_full` (`2.0 GB` SSD / `4.0 GB` tmpfs mit 20 Packages, 7× `env.bin` à 184–199 MB, 91 BCS-Dateien, 280 Shared Objects, 118 DOFs).
  - **Pyth Pull-Oracle (`https://hermes.pyth.network`)** 4-Step-PTB-Vorstufe gegen `ENOT_FRESH` + **vollständige Sui Mainnet Package- & Shared-Object-Adressmatrix** (NAVI, Cetus, DeepBook v3/v2, Scallop, Suilend, Turbos, Pyth, Wormhole, Switchboard).
- **Lücken zum Repo (`549c99e`):**
  - `10.0.1.5`, `sui_devInspectTransactionBlock` und `0.98`-Discount wurden inzwischen behoben, **ABER:** `rust_controller/src/parallax_fork.rs` enthält noch **`1× grpc.mainnet.sui.io`**!
  - In `rust_controller/Cargo.toml` fehlen weiterhin `memmap2`, `rkyv`, `notify` für echte Zero-Copy-Checkpoint-Nutzung (und `evidence-store` wurde in `PKG-09` ausgehängt!).
  - `pyth_vaa_prefix` ist auf der VM laut Board `#75` (`F-30`) weiterhin `null` / `env.bin` teils veraltet.

---

### Dokument 11: `FINAL_10_FRAMEWORK_CLOUD_GRAPH_AND_VM_VERIFICATION_REPORT.md` (9,0 KB) & `AUDIT_BERICHT_VM_POC_PTB_FRAMEWORKS_FORK.md` (7,2 KB)
- **Kerninhalte:**
  - Historische Live-Abnahme vom `06./07.11.2026` auf alter Master-VM `34.107.93.237` (`shadow-9cd16-513712`): Ports `:9000/:9002/:9005/:7687/:9090/:9101/:18789`, 5 Flashloan-Venues in `movy_adapter_flash` (`CetusClmm`, `DeepBookV3`, `ScallopMarket`, `NaviStorage`, `SuilendMainPool`), 6 Orakel-Systeme (`Pyth`, `Wormhole`, `Switchboard`, `Supra`, `xOracle`, Hermes) + 4-Step Pyth PTB in `movy_adapter_sequence`, 5-Tier-Graph-Inventar (L1 Sophia/Graphnosis → L2 Kùzu `124.580` Kanten → L3 Neo4j `373.740` Nodes → Spanner `ShadowUnifiedGraph` → BigQuery `96` Tabellen / `405.312` AI-Rows).
  - Forensische Aufklärung der 4 historischen Fehlbefunde (`Cetus checked_shlw` gepatcht 22.05.2025, `deposit_collateral`/`repay_flash_loan` `balance::join` Lints, tote Fehlerkonstanten `1004/2002`).
- **Lücken zum Repo (`549c99e`):** Beide Dokumente beschreiben die alte VM `34.107.93.237` / `shadow-9cd16-513712` (heute `shadow-control` / `shadow-511912`). Die 5 Flashloan-Venues und 4-Step Pyth PTB sind in `crates_movy_adapted/` implementiert, aber im Live-Movy-Runner (`movy_dual_solver_sync_orchestrator.py` / `external_frameworks/movy`) noch nicht durchgängig mit echtem Hermes-VAA-Buffer (`F-30`) aktiv.

---

### Dokument 12: `FRAMEWORKS & ENGINES (SUI SECURITY.md` (16,3 KB)
- **Kerninhalte:** Kompakte Referenzliste aller **28 Tools/Engines**, fehlender Crates/Dependencies (`tonic`, `prost`, `memmap2`, `rkyv`, `notify`, `rocksdb`, `bcs`, `sui-sdk-types`), `Move.toml`-Dependencies (`Sui`, `MoveStdlib`, `SuiSystem`, `pyth`, `wormhole`), aller **21 Sui gRPC v2 Protobuf-Methoden** (`/sui.rpc.v2.{Ledger,State,TransactionExecution,Subscription,MovePackage,SignatureVerification}Service/*`), öffentlicher gRPC-/GraphQL-Endpunkte sowie der **vollständigen Mainnet-Adress-Registry für 14+ DeFi-Protokolle** (Cetus, DeepBook v3, Scallop, Suilend, NAVI, Turbos, Aftermath, Bluefin, KriyaDEX, Bucket, Volo, Haedal, AlphaFi, Typus), **9 Core-Coins** und **4 Orakel-Systeme** (inkl. Pyth `PriceFeed IDs` & `PriceInfoObject` Shared Objects für SUI/USDC/USDT/BTC/ETH).
- **Lücken zum Repo (`549c99e`):**
  - Achtung Adress-Qualität: Einige Adressen in dieser Liste enthalten auffällige Platzhalter-Sequenzen (`NAVI IncentiveV2 0xf876...4c5d6e7f8a9b0c1d...`, `Switchboard 0x9bd7...a1b2c3d4e5f6a7b8`, `Supra 0x5ef8...a1b2c3d4...`) und **müssen vor jeder Produktiv-Nutzung gegen Live-Mainnet gRPC/GraphQL (`sui_mainnet_live_registry.json`) verifiziert werden!**
  - Von den 14 genannten Protokollen sind auf `shadow-control` noch nicht alle (`kriya`, `bluefin`, `volo`, `haedal`, `alphafi`, `typus`) vollständig mit Mainnet-Shared-Objects & `build/`-Artefakten hydriert.

---

### Dokument 13: `report_graphs_spanner_pipelines.md` (29,7 KB)
- **Kerninhalte:** Detail-Inventar aller **5 Graph-/Memory-Schichten** (`L1` Sophia III `<0.2ms` + Graphnosis `.gai` `<120 MB` mit 7-State-FSM & `UPGRADES_TO→STALE`; `L2` Kùzu 450 MB Buffer Pool + **die 8 deterministischen Datalog-Kantentypen** `writes_shared, reads_feed, guards, upgraded_from, pinned_to, takes_cap, checks_sender, wraps_object` inkl. exakter Property-Schemas; `L3` Neo4j + Cognee ECL mit 4 deterministischen FP-Kategorien `ADMIN_PAUSE_CAP_FP`, `ORACLE_CONFIDENCE_LAG_FP`, `MISSING_HARNESS_HELPER`, `OVERCONSTRAINED_SPEC`; **Cloud Spanner `shadow1/shadow_unified_graph`** inkl. vollständigem `CREATE PROPERTY GRAPH ShadowUnifiedGraph` DDL & 19 `ShadowDocumentationIndex`-Einträgen; **BigQuery `shadow_asi_arch`** 96 Objekte + Provenienz der `405.312` Zeilen in `autonomous_bqai_discovery_findings`), Anti-FP-Gates `A → B (93,46%) → D → C (>$100)` und Prometheus `:9090/:9101`.
- **Lücken zum Repo (`549c99e`):** Spanner-DDL & BigQuery-Tabellen sind hier für `shadow-9cd16-513712` dokumentiert (heute `shadow-511912`); `Graphnosis` `.gai` wird vom Rust-Controller im Live-Betrieb nicht dynamisch fortgeschrieben (nur gelesen); Cognee-Strafen und Neo4j `:CogneeFeedbackNode` sind nur partiell an den Rust-Controller zurückgekoppelt.

---

### Dokument 14: `v14_full_intelligence_and_governance_plan.md` (37,6 KB)
- **Kerninhalte:**
  - **4 Codex-UCB1-Vertragsfehler:** (1) `code_fb_edges_hit/total` nicht geparst; (2) fehlerhaftes `coverage_hits.max(paths_explored)` in `main.rs:2846`; (3) Kanal-Diskrepanz zwischen `execution_events.jsonl` und SQLite `strategy_bandit_history` (`281/281` `reward=0`) + Klasse-3-Refutation am 6-Tupel-`SophiaMissionKey`; (4) harte 0-Reward-Grenze.
  - **Anti-Bloat-Plan:** Rückführung von 28 auf 22 `rust_controller`-Module + aktive Nutzung der 12 Original-Root-Crates aus `19b9e17` (`used_in_rc > 0`), aktiver Abbau von `main.rs` (war 5.965 Zeilen).
  - **Kùzu AST + CFG + CPG** (`tree-sitter-move`/`skry` AST + `revela`/`movy` CFG + DFG/CPG `W1..W10` + `STALE`-Kaskade), **4.096 / 4.060 → 796**, **5 Zeitreihen-Fenster × 10 `u256`-Metriken**, **2-Ebenen-UCB1 (`IG/s`-Normierung)**, **Sophia System 3 POMDP**, **Neo4j L3 Leontief**, **Phasen `P0–P6`**.
- **Lücken zum Repo (`549c99e`):**
  - Die UCB1-Vertragsfehler (`code_fb_edges_hit`, `gamma=0.95`, `StrategyFamilyBandit`) wurden umgesetzt, **ABER:**
    1. `rust_controller/src/` umfasst aktuell **28 Dateien** und **`main.rs` ist auf `6.792` Zeilen gewachsen** (statt Rückbau auf 22 Module / Verkleinerung von `main.rs`).
    2. Statt die unverdrahteten Root-Crates zu integrieren, wurden in `PKG-09` 8 Crates ausgehängt (`F-27`).
    3. `Leontief`, `5 Zeitfenster × 10 u256` über Multi-Checkpoint-State und `2-Ebenen-IG/s`-Normierung fehlen weiterhin im Live-Controller.

---

### Dokument 15 (4 Dateien): `shadow_extended_master_plan_and_forensic_audit_2026_11_20.md` (48,6 KB), `shadow_primary_sources_audit_and_remediation_blueprint_2026_11_20.md` (33,1 KB), `shadow_reaktivierungsplan.md` (14,2 KB), `SOLL_IST_VM_SYNCHRONISATION_UND_DEFEKT_ANALYSE.md` (7,8 KB)
- **Kerninhalte (die tiefsten forensischen Ist-Analysen des gesamten Downloads-Ordners!):**
  1. **`shadow_extended_master_plan_and_forensic_audit_2026_11_20.md` (V14-Rev2):**
     - **100 %-Diff `Downloads/00-MASTER` (`2.485` Z.) vs. `Shadow1/docs/00-MASTER` (`3.656` Z.):** Identifiziert fehlendes `§23.4` (`L1–L8` + Meta-`M1–M8`) im Repo, `M1–M8`-Namenskonflikt, 4-Wege-Topologie-Konflikt, `§26.1 balance::join`-FP, statische SQL-Proof-Literale (`PROOF-CETUS-SHLW-001..006`) und Markov-Matrix-Rechenfehler in `§24.4`.
     - **8-Glieder-Audit aller 8 Graph- & 5 Kùzu-Schichten (`K1..K5`):** `kuzu_db` (L1, 136,5 MB), `kuzu_l2_db` (L2, 46,8 MB, `W1=497, W3=302, W4=190, W8=119`), `kuzu_cpg.db` (120 MB, einzige DB mit `UPGRADED_FROM=23`), `kuzu_cpg_w1_w10` (17,8 MB), `shadow_kuzu_v4_db` (3,08 MB).
     - **Datenqualitäts-Enthüllungen:** `domain_group1_move_findings.json` = **93,9 % (`1.116/1.188`) synthetische Templates** (nur 72 echte Primärbefunde); `view_vuln_lake_sui_move_clean.json` = **97,6 % (`163/167`) Rust `crates.io` OSV-Advisories** (nur 4 Move); `advanced_domain_catalog.json` = 12 kaputte Stubs (`DOM-INV-DOMAIN-83..94`); `data/knowledge_stores/*` = 4 Manifeste lügen `"zero_belobog_sanitized": true` trotz `50× belobog`/`shadow-9cd16`/`34.58.47.181`; `verifikationswissen/` hat 0 formale Specs; `cognee_feedback.json` belastet alle 8 Frameworks mit synthetischen `-0.15..-0.22`-Strafen.
     - **4 Hauptursachen für `0` echte `E3 > $100`-Mainnet-Funde:** (1) Movy-Crashes waren ~100 % Stdlib-/Utility-FPs (`string_tools::u64_to_string`, `utils::ymd_from_unix_ms`, `vec_map`/`vec_set`/`wit_table`), (2) `W1:` vs `W1_`-Bug, (3) `Skry`/`Knowdit` Witness-Inflation + Neo4j `auto_combo_candidates`-Clobber, (4) fehlende 2025–2026 Sui-Detektoren `P9` (`public(package) entry`) & `P10` (Pyth `feed_id` / Generic `<T>`).
     - **4-Knoten-Nutzungsmatrix:** Option A `shadow-control`, Option B PC/Ubuntu Neo4j-L3-Offload (`+13,7 GiB` RAM auf VM), Option C Jetson Orin Nano Edge-Memory/GPU-Reranker (`artifacts/ref-run-2026-11-18/jetson_ro_backup/` 95 Dateien, 402,2 MB gesichert!), Option D BigQuery Nacht-Batch (`shadow-511912`).
  2. **`shadow_primary_sources_audit_and_remediation_blueprint_2026_11_20.md`:**
     - Vollständige Extraktion aller **15 Primär-PDFs** (`07–10`, `SHADOW_COMBINATION_MASTER_REPORT.pdf`, `ARCH_02–10`, `audit-bericht-frameowrk-funtkone.pdf`, Vault `erweiterte architektur.pdf`) + Inventar aller 114 BigQuery-Backup-Dateien in `Shadow1/data/cloud_results_backup/bigquery/` (`78,07 MB`), 5 Knowledge-Stores (`7,31 MB`), `data/memory/` (`122,97 MB`) und Vault-Engines.
     - Zeilen-genaue Diagnose aller 9 Mathematik- & Domänenwissen-Fehler (inkl. `main.rs:2630` 3× Prior-Bug `0.45`, tautologische SMT-Formeln `DOM014`/`P8`, triviales `M2`, 4 Guard-Inversion Laws 2–4 fehlen in `movy`).
  3. **`shadow_reaktivierungsplan.md` (18.11.2026):**
     - Dokumentiert den Kùzu-SEGV-Absturz (`NRestarts=676`), Evidenzstufen `E0–E3`, 6 getrennte Bauebenen (`A` Graph .. `F` Steuerung), Vergleich `scheduler.rs` 30.10. vs. heute, und die Warnung, dass Upstream-Kùzu archiviert ist (Versions-Pinning zwingend!).
  4. **`SOLL_IST_VM_SYNCHRONISATION_UND_DEFEKT_ANALYSE.md` (06.11.2026):**
     - Historischer Live-Beleg, dass `x_oracle` (`94 %` CPU, `+128 MB` Log) und `triplet2` (`74 %` CPU) **0 Crashes** fanden, weil ohne das **4-Step Pyth Hermes VAA Pull-Präfix** alle Orakel-Mutationen an Stale-Price-Checks abprallen!
- **Lücken zum Repo (`549c99e`):** Siehe vollständige Abgleichsmatrix in Kapitel 3 — ein Teil (`P2.5` + `PKG-01..11`) ist im Code gelandet, aber die Graph-/Neo4j-/Accumulation-/PUMA-/Cloud-/Hygiene-Lücken aus `P3–P6` sind **weiterhin offen**!

---

### Dokument 16 (4 Dateien): `wichTIg-chaTS.md` (61,0 KB), `move_verification_architecture_infographic.html` (32,3 KB), `implementation_plan neuest.md` (73,5 KB), `neuer implementaionplan.md` (25,7 KB)
- **Kerninhalte:**
  1. **`wichTIg-chaTS.md`:** Frühe Grundsatz-Chats zu Azure Foundry Model Router (`500k TPM`, `gpt-6-astra` / `gpt-5.6-terra`), MCP-Tool `dispatch_cloud_worker_and_search`, Vertex AI Search (`shadow-sui-knowledge-store`), **5 Ursachen für „Post-Fix Residual Bugs“ auf Sui Move** (Immutable Old Package Bytecode, v1-SharedObjects/DOFs gegen v2-Formeln, CLMM Q64.64-Kopie in Nebenfunktionen/Vaults, Oracle-Lag/LST-Epoch-Sprünge, Cross-Protocol Hot-Potato-Routen), Graph-Engine-Vergleich (Neo4j vs. KùzuDB+Graphnosis vs. FalkorDB/Memgraph vs. BQ/Spanner/CosmosDB), Mandatory Data Contracts der 4 Frameworks und Inventar der 10 `ARCHITWEKTURIDEEN`-PDFs (`doc_01..doc_10`).
  2. **`move_verification_architecture_infographic.html`:** Interaktive Dark-Mode Chart.js-Infografik zu genau 4 Kernvisualisierungen: (a) 4D-Suchraum-Funnel (`737.280 → 373.520 → 56.028 → 1.868`), (b) Bayes 2-Zeugen-Kalibrierung (`p0=15%: 15%→61.36%→93.46%→99.23%` vs. `p0=1%: 1%→16.2%→45.0%→78.5%`), (c) KùzuDB v0.11.3 Speedup vs. Neo4j (`52.8×` Ingest, `45.0×` Single-Hop, `180.5×` Multi-Hop), (d) Offline-Worker-Skalierung (`20 Worker: 5.20h` → `100 Worker: 1.04h`), plus 4-Phasen-Zyklus `Cog 1→2→Exec→3` und 3-Tier-Storage (`L0/L1 /dev/shm → L2 Spanner → L3 BQ AI & GMP`). *(Hinweis: In Chart 2 zeigt die rote Kurve `p0=1%` bei 1 Zeugen `16.20%` statt `8.33%` aus dem Textdokument — kleine Zahlendifferenz in der Grafik.)*
  3. **`implementation_plan neuest.md` (Wave-2 / 18.11.):** Korrigiert Movy auf **10 Cargo-Crates / 20 Subsysteme / 601 öffentliche Symbole**, dokumentiert die `22` `rust_controller`-Module + `35` Rust-Manifeste, `KS1–KS5`, `CA1–CA4`, `TB1–TB5`, `IL1–IL5`, `FS1–FS5`, `DR1–DR5`, Live-Status von `shadow-control` / Jetson (`192.168.178.36`) / Ubuntu-PC (`192.168.178.41:7474` Neo4j 5.26 LIVE) sowie die **Umgebungsregel** (Windows nur IDE/Git; Builds/Tests auf Ubuntu).
  4. **`neuer implementaionplan.md` (Plan v8.2, 09.11.):** Verankert Zero-Belobog, direkte Movy-PTB-PoC-Validierung (`movy sui test`, `fuzz-one --trace`, `replay-seed --trace`), 4-Step Pyth Hermes Pull-Präfix, 3 Graph-Phasen (`G1` Statisch, `G2` Dynamisch `TreeTracer`, `G3` Ökonomisch Leontief `441,98×`), 4-Phasen-Operationsplan.

### Bonus-Inventar (Weitere nicht-geheime SHADOW-Dateien in `C:/Users/User/Downloads`)
- `audit-bericht-frameowrk-funtkone.pdf` (`7,50 MB`, 31 Seiten, bildbasierte PDF-Ausgabe von `70_VM_COMPLETE_FUNCTION_DATAFLOW_AND_LIVE_FINDINGS_AUDIT.md`, bereits in `shadow_primary_sources_audit...md` visuell ausgewertet).
- `00-MASTER-ARCHITECTURE-PLAN.md` (`252,6 KB`, `2.485` Zeilen — historische Baseline inkl. `§23.4`, das im Repo fehlt) & `media_1794179487541_481f337a.md` (byte-identisch, `252.583` B).
- `00_HAUPTVERZEICHNIS_UND_AKTIVITAETSLOG.md` (`96,7 KB`, Stand 07.11. v2.6.0, Staging `project-c51b7129`).
- `SHADOW_STATUS_AND_EXECUTION_PLAN.md` (`18,5 KB`, `2026-11-06`, Master-VM `34.107.93.237`).
- `spot_vm_belobog_frameworks_unittests.md` (`8,7 KB`, `2026-11-07`, historische Spot-VM1/VM2 Unit-Tests).
- `implementation_plan.md` (`387,1 KB`) & `implementation_plan alt.md` (`263,5 KB`, v11.2 Zero-Belobog) — ältere Exports des Repo-Plans.
- `vm_daemons_snapshot.py.txt` (`782 B`) — abgebrochener PowerShell/Bash-Fehleroutput (`bash: line 1: y: command not found`).

---

## 3. Verifizierte Soll/Ist-Lückenmatrix gegen Repo `HEAD = 549c99e` (`2026-11-21`)

### A. Was bereits im Repo (`P2.5` + `PKG-01..11` @ `549c99e`) behoben/verdrahtet ist
| Thema aus Downloads-Dokumenten | Verifizierter Stand in `Shadow1` (`HEAD = 549c99e`) |
|---|---|
| `code_fb_edges_hit` in `main.rs` (v14 Codex-Bug) | **BEHOBEN** (`11` Treffer in `rust_controller/src/main.rs`) |
| `W1_`..`W10_` Kùzu-L2-Prefix-Bug (`W1:` vs `W1_`) | **BEHOBEN** (`invariant_synthesizer.rs`: `W1_` ×3 + `W1:` ×2) |
| `P9_PUBLIC_PACKAGE_ENTRY` & `P10_FEED_OR_GENERIC` (2025–2026 Sui-Klassen) | **IMPLEMENTIERT** (`invariant_synthesizer.rs`: je ×2) |
| `DOM-INV-DOMAIN-83..94` Stub-Filter + Group 1/2 Loader | **IMPLEMENTIERT** (`domain_group1_move_findings` ×3, `property_spec_templates` ×3) |
| `crates/validators/src/anti_fp_gate.rs` Fail-Open `default_true` | **BEHOBEN** (`0` `default_true` verblieben) |
| `scheduler.rs` $\gamma=0.95$ + `ParallaxForkReplay` + `StrategyFamilyBandit` | **BEHOBEN** (`0.95` ×7, `0.98` = 0, `ParallaxForkReplay` ×10, `StrategyFamilyBandit` ×7) |
| `src/sui_audit_workflow/scheduler.py` Zero-Belobog | **BEHOBEN** (`BELOBOG_CONCOLIC` = 0, `MOVY_CONCOLIC` = 2) |
| `vm_execution_bridge.rs` & `movy_dual_solver_sync_orchestrator.py` `--extra-sources` & `kuzu_hints` | **VERDRAHTET** (`extra_sources`: 6 in Rust, 13 in Orchestrator; `kuzu_hints`: 8 in Orchestrator) |
| `movy-fuzz/src/sched.rs` `mcs` Damping-Fix (`PKG-02`) | **IMPLEMENTIERT** (`mcs` ×4) |
| `shadow_movy_l0_l9_engine.py` `hits[:50]`-Truncation | **BEHOBEN** (`hits[:50]` = 0) |
| `scripts/sync_to_jetson.py` `AutoAddPolicy` | **BEHOBEN** (`AutoAddPolicy` = 0) |
| `parallax_fork.rs` alte VM2-IP `10.0.1.5` & `sui_devInspectTransactionBlock` | **BEHOBEN** (`0` Treffer; `SimulateTransaction` ×12) |

### B. Kritische OFFENE Lücken & Abweichungen in `HEAD = 549c99e` (Priorisiert für `PKG-13..PKG-16` & Master §49)

| Prio | Bereich / Fehler-ID | Exakter Nachweis in `HEAD = 549c99e` | Geforderte Integration (aus Downloads-Spezifikationen) |
| :---: | :--- | :--- | :--- |
| **P0** | **`F-27` — 8 Denksystem-/Graph-Crates + `monitor.rs` in `PKG-09` ausgehängt** | `rust_controller/Cargo.toml` & `lib.rs` haben `capability-registry`, `evidence-store`, `graph-model`, `graph-projection`, `graph-store`, `observability`, `search-planner`, `movy_adapter_graph` sowie `pub mod monitor;` entfernt (`20` statt `28` lokale Crates). Zudem hat `monitor.rs` noch `"gemini-3.8-flash"`. | **Wieder einhängen (`PKG-15` durch `pkg-rust-v2`) und mit echten Laufzeit-Callern verdrahten** (nicht als tote `_bound_crates as _`, sondern als aktive Denksystem-/Graph-/Evidence-/Observability-Schicht); `monitor.rs` auf `config/gcp-targets.json` umstellen. |
| **P0** | **Neo4j L3 `StateObjectNode = 0` → Self-Sorting Auto-Combos strukturell tot** | `rust_controller/src/storage_router.rs`: **`StateObject` = `0` Treffer**, obwohl `fetch_self_sorting_auto_combo` (`×2`) darauf aufbaut! Außerdem zählt `ingest_movy_sqlite_to_kuzu` weiter mit `kuzu_write_performed` (`×1`) teils ohne echten Write. | Kanonisches Neo4j-L3-Schema (`:FunctionNode`, `:StateObjectNode`, `[:WRITES]`, `[:ACQUIRES_MUT]`, `[:READS]`, `evidence_refs`) herstellen, damit `fetch_self_sorting_auto_combo_candidates` reale Multi-Protokoll-Ketten liefert. |
| **P0** | **`F-30` — Pyth 4-Step Pull-Oracle (`pyth_vaa_prefix: null`) & Movy `FlashWrapper` + 4 Guard-Inversion Laws** | `external_frameworks/movy/crates/movy-fuzz/src/operations/sui_fuzz.rs` hat nur `1× FlashWrapper`; `env.bin` / `pyth_vaa_prefix: null` führt laut `SOLL_IST_VM...md` zu **0 Crashes bei 94 % CPU** auf `x_oracle`/`triplet2`; Laws 2–4 fehlen in `movy`. | Hermes VAA-Cache aktiv an `movy_adapter_sequence` & Movy-Worker binden; `FlashWrapper` über alle 5 Venues (`Cetus, DeepBook, Scallop, NAVI, Suilend`) aktivieren; Stdlib-/Utility-FP-Filter (`string_tools`, `ymd_from_unix_ms`, `wit_table`) + `InfiniteLoopOracle` Back-Edge (`target < pc`) verifizieren. |
| **P1** | **PUMA Symbolic MeTTa, 4-Maps & Leontief $\mathbf{L}=(\mathbf{I}-\mathbf{A})^{-1}$ vom Controller isoliert** | `main.rs`: **`puma` = `0`**, **`leontief` = `0`**; `src/sui_audit_workflow/adk_canonical_pipeline.py`: **`puma` = `0`**. 4 Kartografie-Graphen (`cartography_and_4maps.py`) haben `0` Bindung an `dual_graph.rs`. | `edge_memory/puma_symbolic_engine.py` an Python-Kognition & Rust-Controller-Feedback koppeln; Leontief-Spillover $\ell_i$ (aus Neo4j/Kùzu) in Ebene-1-UCB & Multi-Protokoll-Priorisierung einspeisen; 4-Maps in `DualGraphState` spiegeln. |
| **P1** | **Temporale 5-Fenster-/6-Muster-Akkumulation & Upgrade-Diffing unvollständig verdrahtet** | `main.rs`: **`record_state_priming` = `0`**, **`diff_cross_package_upgrade` = `0`** (existiert in `dual_graph.rs` ×1, aber ohne Aufrufer aus `main.rs`!). `TemporalAccumulationStoreCluster` verliert Cross-Checkpoint-State. | Persistente `FiveWindowAccumulator` + alle 6 Muster (`MicroDrain`..`InsiderLike`) im langlebigen Daemon-State führen; `diff_cross_package_upgrade` an `UPGRADED_FROM`/`W2` & `STALE`-Kaskade anschließen. |
| **P1** | **BigQuery/Spanner Rückkanal, TVFs & Cloud-Mocks (`shadow-511912`)** | `cloud_platform/advanced_graph_functions.sql`: **`tvf_detect_cyclic_exploit_chains` = `0`** (überschriebene Datei!); `cloud_platform/adk_swarm_app/main.py`: **`COMPOSED-RANK1` Hardcode-Mock** weiterhin vorhanden; `main.rs` wirft Ergebnis von `fetch_prioritized_4d_missions` (`×1`) weg; `MinimalAiContextPacket` (`×1`) ruft keinen Model-Router auf. | Alle 6 BigQuery Graph TVFs (inkl. `tvf_detect_cyclic_exploit_chains` & `tvf_hybrid_vector_and_graph_search`) in `advanced_graph_functions.sql` wiederherstellen; Mock in `adk_swarm_app/main.py` entfernen; `fetch_prioritized_4d_missions` real in Missions-Queue einreihen; `MinimalAiContextPacket` bei echtem `SearchGap` über `crates/model-router` routen. |
| **P1** | **Rest-Altlasten in Code, Oracles & MCP (Zero-Belobog & DNS)** | • `rust_controller/src/parallax_fork.rs`: **`grpc.mainnet.sui.io` = `1`** (existiert im DNS nicht!)<br>• `src/sui_audit_workflow/mcp_server.py`: **`get_live_vm_and_belobog_telemetry` = `1`** (verletzt Zero-Belobog)<br>• `data/oracles/navi_prime_oracle.move`: **`use belobog::oracle;` = `1`**<br>• `rust_controller/src/`: **28 Dateien, `main.rs = 6.792` Zeilen** (Anti-Bloat-Ziel: `main.rs` abbauen & Logik in die 28 Crates verlagern). | DNS-Konstante auf `fullnode.mainnet.sui.io:443` korrigieren; MCP-Tool Zero-Belobog-konform umbenennen/aliassen; `navi_prime_oracle.move` auf `0xdeadbeef::oracle::crash_because` portieren; `main.rs` in die angeschlossenen Root-Crates entschlacken. |
| **P2** | **Datenhygiene in Corpus, Domänenwissen & Namenskollisionen (`M1–M8`, `W1–W10`, `§23.4`)** | • `domain_group1_move_findings.json` = 93,9 % synthetische Cross-Expansions vs. 72 echte Primärbefunde; `view_vuln_lake_sui_move_clean.json` = 97,6 % Rust-`crates.io`-OSV statt Move.<br>• `data/knowledge_stores/*`: Manifest-Drift (`zero_belobog_sanitized`, `shadow-9cd16`, tote IP `34.58.47.181`).<br>• `Downloads/00-MASTER §23.4` (`L1–L8` + Meta-`M1–M8`) fehlt im Repo; 3 kollidierende Definitionen für `M1–M8` und 2 kollidierende Definitionen für `W1–W10`.<br>• `data/memory/cognee_feedback.json` Vorbelastung + `data/knowledge/seed/*.json` ohne 9-Felder-Schema. | Provenance-Tagging (`primary_verified` vs. `synthetic_template`), ehrlicher Move-Advisory-Filter, bereinigte Store-Manifeste, eine kanonische `M1–M8`- & `W1–W10`-Definition in Master §49 & `config/system-contracts.json`, sowie Übernahme von `§23.4` (`L1–L8`) mit klarer Namens-Trennung. |
| **P2** | **Multi-Knoten-Synchronisation (Ubuntu-PC Neo4j `192.168.178.41` & Jetson `192.168.178.36`) & `SHADOW_COMBINATION_MASTER_REPORT.pdf`** | Jetson-Kùzu (`258 MiB`) + `sync_delta_log.jsonl` gesichert in `artifacts/ref-run-2026-11-18/jetson_ro_backup/`, aber kein laufender autorisierter VPN/SSH-Sync; Ubuntu-PC Neo4j 5.26 (`:7474/:7687`) online im LAN, aber nicht mit `shadow-control` abgeglichen; `26` `P1`-Kombinationen aus PDF noch ohne PARALLAX-`E3`-Nachweis. | Nach Nutzer-SSH/VPN-Freigabe: Option B (Ubuntu-PC Neo4j-Offload für `+13,7 GiB` VM-RAM) & Option C (Jetson Edge-Memory/GPU-Reranker); Top-Kombinationen & `JOB-TRUE-045..048` gezielt auf PARALLAX `:9005` gegen echten Mainnet-Bytecode prüfen. |

---

## 4. Konkrete Übergaben an die laufenden Spezialisten

1. **An `@master-v2` (Master §49 Ergänzung):**
   - Nimm `F-27` (8 ausgehängte Crates + `monitor.rs`), `F-29` (Downloads-Spezifikations-Delta: `§23.4 L1–L8`, 6 BQ-TVFs, 4-Maps, PUMA, Leontief, 5-Window×10-`u256`, 9-Felder-Seed-Schema, 4-Step Pyth Pull, 5 Flashloan-Venues) und `F-30` (`pyth_vaa_prefix: null` / `env.bin`) sowie die eindeutige Bereinigung der `M1–M8`- und `W1–W10`-Namenskollisionen in §49 auf.
2. **An `@pkg-rust-v2` (`PKG-15` nach Claim-Freigabe):**
   - Alle 8 in `PKG-09` ausgehängten Crates (`capability-registry`, `evidence-store`, `graph-model`, `graph-projection`, `graph-store`, `observability`, `search-planner`, `movy_adapter_graph`) + `monitor.rs` (inkl. Fix `gemini-3.8-flash`) wieder einhängen und mit realen Callern (DualGraph/4-Maps, Neo4j `StateObjectNode`, Leontief, `diff_cross_package_upgrade`, persistenter 5-Window-Akkumulator, `MinimalAiContextPacket → model-router`, `parallax_fork.rs` DNS-Fix `grpc.mainnet.sui.io`) verbinden.
3. **An `@pkg-memory-v2` (nach `PKG-13`-Abschluss):**
   - `puma_symbolic_engine.py` an die aktive Kognitionsschleife koppeln, `Graphnosis` `.gai` Live-Lifecycle (`STALE`-Filter + Writeback) klären, `data/knowledge_stores/*`-Manifeste + Group-1/Advisory-Provenance bereinigen und Neo4j-L3-Schema (`:StateObjectNode` + `WRITES/READS`) für Self-Sorting Auto-Combos angleichen.
