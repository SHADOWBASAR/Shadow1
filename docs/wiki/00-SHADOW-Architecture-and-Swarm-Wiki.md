# 🛡️ Project SHADOW — Architecture, Governance & Swarm Wiki Portal
> **Sovereign Cognitive Adaptive Move/Sui Verification & Multi-Protocol Audit System**  
> *1:1 Compatible with Azure DevOps Code-Wiki (`https://dev.azure.com/shadowbug/shadow/_wiki`) and GitHub Wiki / Repo-Docs.*

---

## 📑 Inhaltsverzeichnis (Navigation Portal)
1. [System-Vision, Evolution & Leitgedanke](#1-system-vision-evolution--leitgedanke)
2. [Die 4-Maps / Atlas & Semantische Kartographie](#2-die-4-maps--atlas--semantische-kartographie)
3. [5 Wissensklassen & Die EDSS-Erkenntniskette](#3-5-wissensklassen--die-edss-erkenntniskette)
4. [Mathematische Modelle & Adaptive Entscheidungslogik](#4-mathematische-modelle--adaptive-entscheidungslogik)
5. [8 Orthogonale Verifikations-Frameworks & Sovereign Movy Core](#5-8-orthogonale-verifikations-frameworks--sovereign-movy-core)
6. [Multi-Graph & Multi-Store Speicherarchitektur](#6-multi-graph--multi-store-speicherarchitektur)
7. [Cloud- & Hardware-Topologie (4 Tiers)](#7-cloud---hardware-topologie-4-tiers)
8. [Schwarm-Governance, Rollen & Schutzgesetze (F-27 / F-28)](#8-schwarm-governance-rollen--schutzgesetze-f-27--f-28)
9. [Master-Architekturplan Index & Roadmap (PKG-28C .. PKG-36)](#9-master-architekturplan-index--roadmap-pkg-28c--pkg-36)
10. [Vollständige 9-Ebenen-Architektur (`Ebene 1–9`), `30` Fehlerklassen, `6` Kausalkanten, `7` Orakel-Löcher & `10` Metriken](#10-vollständige-9-ebenen-architektur-ebene-19-30-fehlerklassen-a1f5-6-kausalkanten-7-orakel-löcher--10-akkumulationsmetriken)
11. [Geordnete 6-Stufen-Ausführung `PKG-28C → PKG-29..PKG-46` & 5-Prüfer-Selbsttest](#11-geordnete-6-stufen-ausführung-pkg-28c--pkg-29pkg-46--5-prüfer-selbsttest)
12. [Ungebremste Vollintegration `§25–§26`: `33` Plan-Ordner-Dateien, `41` Atlas-/Proaktiv-Leontief-Dateien, Multi-Graph/Hypergraphen, `28+28` Rust-Module & Dual-Cloud Vektorindex (`Vertex AI + Foundry IQ + Kusto`)](#12-ungebremste-vollintegration-2526-33-plan-ordner-dateien-41-atlas-proaktiv-leontief-dateien-multi-graphhypergraphen-2828-rust-module--dual-cloud-vektorindex)

---

## 1. System-Vision, Evolution & Leitgedanke
Project SHADOW ist kein statischer Scanner, sondern ein **kognitives, adaptives, hochintelligentes und sich selbst evolvierendes Verifikations-, Kartografie- und Erkenntnissystem**.
- **Zweck:** Defensive formale und dynamische Verifikation komplexer Smart-Contract-Ökosysteme (primär Sui Move) und Multi-Protokoll-Infrastrukturen auf isolierten lokalen Forks (`:9002/:9005`) und lokalen Bytecode-Korpora.
- **Evidenz-Fundament:** Strikte Trennung von `E1` (Kandidat/Prior), `E2` (2 orthogonale Framework-Familien + Patched Control `<= $0`) und `E3` (ungepatchter lokaler `:9005`-Fork-Replay `> $100` + Patched Control `<= $0` + `@verifier` Sign-off, verantwortungsvolle Meldung über Owner).
- **Souveränität (`Zero-Belobog`):** Aktiver Kern `Movy v0.0.4` (`10` Crates, `488 pub fn`s / `1.115` Funktionen) + `Asymptotic sui-prover` (`5` Crates, `1.495 pub fn`s, `4` Spec-Packages) + `Revela`, `Skry`, `MoveScanner`, `Knowdit`, `Z3/cvc5`, `PARALLAX :9002/:9005`.

---

## 2. Die 4-Maps / Atlas & Semantische Kartographie
Der **Quality Atlas** (`research/quality_atlas/`, `atlas_batch_pilot/`, `version_map_pilot/`, `MOVE_RUST_DESIGN.md`) ist keine fünfte Datenbank, sondern das **gemeinsame ID- & Provenienz-Rückgrat** (`doc_package_key != move_package_digest`):
1. **Map 1 — Programm-/Code-Ansicht (`AST/CFG/CPG`):** `tree-sitter-move`, `movy analysis`, `Revela -b` in `kuzu_cpg.db`.
2. **Map 2 — Zustands- & Objektansicht:** Shared Objects (`22`), `42` Mainnet-Pakete (`sui_mainnet_live_registry.json`), Halboffen-Versionsintervalle `first_affected <= version < first_fixed`.
3. **Map 3 — Wirtschafts- & Invariantenansicht:** Pyth 149-Byte BCS `PriceInfoObject`s, Reserve-/Share-Erhaltung, Slippage- & Liquidationsschranken.
4. **Map 4 — Kausal- & Mehrpfad-Abhängigkeitsansicht:** 3-Stufen Sparse-Leontief & phasenverschobenes 3-Zeiten-Modell (`imported_at`, `describes_code_at`, `modeled_effect_lag`).

---

## 3. 5 Wissensklassen & Die EDSS-Erkenntniskette
Die **5 kanonischen fachlichen Wissensklassen** (`data/knowledge_stores/`, nicht mit 5 DB-Produkten verwechseln!):
- **1. `codewissen`:** Revisionsgebundene Funktions-, Modul-, ABI- & Bytecode-Karten (`12.436` Funktionen, `codewissen_selection_reader.py`).
- **2. `dokuwissen`:** Kuratierte Protokoll-Spezifikationen, `94+7` Domänenmuster (`26 -> 38 -> 54 -> 75 -> 94`), `16` Cross-Protokoll-Paare & Atlas-Dokumentationsfälle (`doc_package_key`).
- **3. `graphwissen`:** `373.740` Suchraum-Projektionen, `4.060` Defekt-Invarianten-Kombinationen, `W1..W11` Kùzu-L1/L2/CPG- & Neo4j-Beziehungen.
- **4. `laufzeitwissen`:** Hydrierte `:9002/:9005` Checkpoints (`339738000` / `341905794`), Telemetrie (`:9090/:9101`, `telemetry_presence_check`), Coverage- & Ausführungsbelege.
- **5. `verifikationswissen`:** Hash- & Review-gegatete (`STORE_MANIFEST.json`, `verified_knowledge_store_reader.py`) SMT-/Prover-/Replay-Nachweise, getrennt nach `UNPROVEN`, `FALSIFIED`, `E2`, `E3`.

**8-Glieder-Kette:**
$$\text{Quelle} \rightarrow \text{Caller} \rightarrow \text{Eingabe} \rightarrow \text{Verarbeitung} \rightarrow \text{Ausgabe} \rightarrow \text{Writer} \rightarrow \text{Leser} \rightarrow \text{nächste Entscheidung}$$

---

## 4. Mathematische Modelle & Adaptive Entscheidungslogik
1. **3-Stufen Sparse-Leontief (`effort_leontief.py` / `nonlinear_graph_engine.py`):** Löst $(I - \alpha_t A_t)x_t = d_t$ und $(I - \alpha_t A_t)^T y_t = c_t$ über NumPy-CSR / `scipy.sparse` mit 5 numerischen Guards; Kalibrierung via **Fixed-Share / Discounted Prequential Hedge** (`five_conditions.py`, verhindert Regime-Shift-Kollaps).
2. **Discounted Contextual UCB1 (`gamma = 0.95`):** `0` Pulls & `0.0` Reward für `UNPROVEN`/`Timeout`/`Unavailable`.
3. **Gate-B Bayesian Posterior (2-Witness):** $\ge 0.9346$ nur über $\ge 2$ disjunkte Verifikationsfamilien.
4. **4D MAP-Elites Archiv (`search_space_4d.rs`):** Diversitätserhaltende Qualitäts-Nischensuche.

---

## 5. 8 Orthogonale Verifikations-Frameworks & Sovereign Movy Core
- **`Movy v0.0.4` (`external_frameworks/movy`):** 10 Crates (`488 pub fn`s), 7 Sui-Oracles, 8 Static-Detektoren, gezielte `--include-functions`/`--include-modules`-Filter, `:9005` gRPC-Hydration.
- **`Asymptotic sui-prover` + Boogie (`external_frameworks/sui-prover`):** 5 Crates (`1.495 pub fn`s), 4 Move-Spec-Packages (`sui-specs`), 4 Prover-Skills (`--functions`, `--explain`, `--split-paths`, `--use_array_theory`).
- **`PARALLAX / sui-fork-real` (`:9002/:9005`):** Deterministische HTTP/2 gRPC BCS-Simulation inkl. generischer `TypeTag`s, `Argument::Result`-Verkettung & Patched-Control.
- **`Z3` + `cvc5` Dual-Solver Racer:** `QF_BV256` Formel-SHA256-gebundene Gegenbeispiel- & Seed-Synthese.
- **`Revela` (`-b`), `Skry` Datalog, `MoveScanner`, `Knowdit` + `Sui CLI`:** Dekompilierung von Closed-Source-Bytecode & strukturelle Vorfilterung mit direkter Zweit-Stufen-Übergabe (`Certora cvlm` sauber maskiert solange Binary fehlt).

---

## 6. Multi-Graph & Multi-Store Speicherarchitektur
*(Speicherzahlen sind Projektionen unterschiedlicher Granularität und niemals addierbar!)*
- **3 getrennte Kùzu-DBs:** `kuzu_db` (L1), `kuzu_l2_db` (L2 Skry), `kuzu_cpg.db` (`tree-sitter-move` AST/CFG/CPG + 64-d Vektoren + 5 Semantikkanten).
- **Sophia III (`asi_arch_memory.db`):** 6-Tupel Episodengedächtnis (`FALSIFIED` Negativcache $\neq$ `UNPROVEN`).
- **Cognee ECL (`cognee_ecl_feedback.py`):** Bounded FP-Penalty `[-0.40, 0.0]`, niemals Prüfstatus-Autorität.
- **Neo4j (`:7687`), Google BigQuery (`shadow_asi_arch`, `373.740` Raum) & Cloud Spanner.**
- **Azure Cosmos DB (`shadow-memory-cosmos/agent-memory`) & Foundry IQ (`shadow-memory-search/shadow-plan`):** 4 Container (`plan_chunks`, `decisions`, `progress`, `sessions`) + 1536-d Vektorindex über Architektur, Board & Code-AST.

---

## 7. Cloud- & Hardware-Topologie (4 Tiers)
- **Tier 1 — Edge Sensor:** NVIDIA Jetson Orin Nano (`192.168.178.36:22`).
- **Tier 2 — Local Worktrees & LAN Neo4j:** `Shadow1` (`feat/movy-01-06-integration`), `Shadow1-PKG28C-Uebergabe` (`36eed4d`), `Shadow1-main` (`0ab16ba`) + Neo4j PC (`192.168.178.41:7474/:7687`).
- **Tier 3 — Heavy Verification VMs:**
  - **Azure VM `shadow-control`:** `Standard_E8ds_v4` (`40.90.237.97`, `eastus`, Zone `1`, `8 vCPU / 64 GiB RAM / 265 GB NVMe + 500 GB PremiumV2`, 3-Schichten `/srv/shadow/ref`, `/mnt/shadow-stage`, `/opt/shadow/current`).
  - **GCP VM `shadow-control`:** `shadow-511912` (`europe-west3-a`, `34.159.252.178`, `12 vCPU / 96 GiB RAM`, IAP).
- **Tier 4 — Cloud Knowledge & CI Portals:** `shadow-memory-search` + `shadow1-resource.cognitiveservices.azure.com` (`swedencentral`), `shadow-memory-cosmos`, Azure DevOps (`dev.azure.com/shadowbug/shadow`), GitHub (`SHADOWBASAR/Shadow1`).

---

## 8. Schwarm-Governance, Rollen & Schutzgesetze (F-27 / F-28)
- **`F-27` / `F-28`:** NIEMALS `swarm(action="kill")` aufrufen; `28` gebundene lokale Crates + `pub mod monitor;` und alle Opus-Graphen vollständig wahren; schwere Alt-Worker (`> 300 KB` Transcript) werden deterministisch via `--compact-workers` archiviert und bleiben bei `0` Ruhe-Tokens geparkt.
- **Einzel-Taktung & Modell-Politik (`0 Flash`, `0 Argon`, `0` Broadcasts):** `Coordinator (Carbon High)` steuert strikt sequenziell `max. 1–2` Spezialisten gleichzeitig (`Gemini 4 Neon High` für Intelligenz/Planung/Prüfung, `Gemini 4 Hydrogen High` für Rust/Graph-Implementierung; Zeichenfolge `at-all` verboten) + OpenClaw (`shadow-foundry/gpt-6.2-astra --thinking ultra` & `shadow-foundry/model-router`, `0 %` Antigravity-Quota) ausschließlich mit zeilen-/typgenauen `--message-file`-Spezifikationen ohne Leistungsdeckel.

---

## 9. Master-Architekturplan Index & Roadmap (PKG-28C .. PKG-36)
*(Erweitert um `PKG-37..PKG-46` & `§0–§26` in [docs/plans/antigravity-20261124/](../plans/antigravity-20261124/README.md))*
- **`PKG-28C`:** Verifizierte Atlas-/Leontief-Basis & sauberes Gate-Worktree (`36eed4d`).
- **`PKG-29`:** Kanonische Defekt-Taxonomie (`canonical_defect_taxonomy.json`), `gitops_guard.py check-doc-integrity`, atomare Git-Commits & Cloud-Memory-Sync *(Lokal `[PASS]`)*.
- **`PKG-30` & `PKG-40`:** 5-Prüfer-Selbsttest (`pkg40_five_checkers_self_audit`), `NonVacuityStatus` (`Default = Unchecked`), `main.rs:2547–2612`-Fixes, fail-closed `TypeTag`-BCS (`parallax_fork.rs`), Golden-Vectors Rust $\equiv$ Python *(Lokal `[PASS]`: `141/141` Rust, `28/28` Python)*.
- **`PKG-31` & `PKG-42`:** 9-Graphen-Schemata + `HelixDB` + `LadybugDB` + `ArcadeDB` + `FalkorDB` + `TD-Hypergraph/MAGE` + `qFHRR/GHRR/FPE/VFT` HDC.
- **`PKG-32`, `PKG-39` & `PKG-43`:** Alle `41` Quality-Atlas- & Voll-Proaktiven 3-Schichten-Supra-DIIM/Leontief-Dateien + Zero-JSON-Binärbus (`libmdbx` + Arrow/DLPack + `rkyv`/BCS) + 3-Knoten-Roofline (`Azure 40.90.237.97` + `Jetson MAXN_SUPER` + `16-GB-PC GTX 1060`).
- **`PKG-33A/33B` & `PKG-41`:** Direkter Einzel-Framework-Ertragstest (`1..7`), 7-Orakel-Vorfütterung, `Movy concolic.rs (_ BitVec 256)` + `SmarTrim` + `PonDeReplay` & symbiotisches `Movy + Belobog` Tandem (`64-Slot`-Ringpuffer).
- **`PKG-34..36` & `PKG-44..46`:** Dual-Cloud Code-/AST-/Wissens-Vektorindex (`GCP Vertex AI Vector Search + RagCorpus + Context Cache` & `Azure Foundry IQ + Cosmos DB`), Kusto KQL (`ShadowCallerTrace_CL` + `ShadowAcceptance_CL`), 7-Gruppen-VM-Upload-Manifest & `T0–T3` Schnelltest-Leiter.

---

## 10. Vollständige 9-Ebenen-Architektur (`Ebene 1–9`), `30` Fehlerklassen (`A1–F5`), `6` Kausalkanten, `7` Orakel-Löcher & `10` Akkumulationsmetriken
*(Vollständig dokumentiert in [shadow1_full_architecture_master_plan.md §24–§26](../plans/antigravity-20261124/shadow1_full_architecture_master_plan.md) & [Plan-Register (`33` Dateien)](../plans/antigravity-20261124/README.md))*
- **`6` Kanäle × `30` Fehlerklassen (`A1–F5`) × `3` Rollen:** Reduziert `4.060` Roh-Tripel auf `96` Same-Channel- (`Tier-1`) + `~300` Kausalketten- (`Tier-2`) + `~400` Cross-Channel-Aufträge (`Tier-3`) = `796` × `4D` Upgrade/Integrations-Diff.
- **`6` Kausalkanten:** `PRODUCES_MISPRICING` $\to$ `PROPAGATES_ACCOUNTING_DRIFT` $\to$ `ENABLES_CAPITAL_AMPLIFICATION` $\to$ `MONETIZES_VIA_LIQUIDATION` / `MONETIZES_VIA_FLASH_LOAN` / `MASKS_WITH_DUST` *(Referenzkette Platz 1: `E1 × F2 × F1`)* + `10` Multi-Window-Akkumulationsmetriken + `NAVI Prime` Cross-Protokoll-Ontologie.
- **Schließung der `7` Orakel-Löcher & Symbiotisches `Belobog + Movy` Tandem:** Gezielte Vorfütterung jedes Einzel-Frameworks + `PonDeReplay` Zero-False-Revert-Gate + 64-Slot/4-MiB-Concolic-Ringpuffer.

---

## 11. Geordnete 6-Stufen-Ausführung `PKG-28C → PKG-29..PKG-46` & 5-Prüfer-Selbsttest
- **Stufe 1 (`PKG-29, 37/38, 40, 30` — LOKAL `[PASS]`):** 5-Prüfer-Selbsttest über alle `28` `rust_controller`-Module & `28` Crates + P0-Fixes + Golden-Vectors.
- **Stufe 2 (`PKG-38B / PKG-41`):** 7-Gruppen-VM-Upload-Manifest auf Azure `/mnt/shadow-stage/Shadow1` + direkter Einzel-Framework-Ertragstest (`1..7`) mit voll-proaktivem Supra-DIIM + Quality Atlas.
- **Stufe 3 (`PKG-33A/33B`):** Empirischer 3-Wege-Test (`Belobog`-Referenz vs. `Movy + 4 Fixes` vs. symbiotisches `Movy + Belobog` Tandem).
- **Stufe 4 (`PKG-31` & `PKG-42`):** Multi-Graph & Hypergraphen (`HelixDB + LadybugDB + ArcadeDB + FalkorDB + DuckPGQ + TD-Hypergraph/MAGE + qFHRR/GHRR/FPE/VFT + FastTENET + THF + MAGMA + ZenBrain`).
- **Stufe 5 (`PKG-32, 39, 43`):** Zero-JSON-Binärbus (`libmdbx` + Arrow/DLPack + `rkyv`/BCS) + alle `28+28` Rust-Module adaptiert + 3-Knoten-Roofline (`Azure` + `Jetson` + `16-GB-PC`).
- **Stufe 6 (`PKG-34..36` & `PKG-44..46`):** Dual-Cloud Vektorindex (`Vertex AI + Foundry IQ`) + Kusto (`ShadowCallerTrace_CL` / `ShadowAcceptance_CL`) + `T0–T3` Schnelltest-Leiter über `Azure VM`, `AzDO`, `Codespaces (8GB SHM)`, `GitLab CI` & `Colab/Notebook`.

---

## 12. Ungebremste Vollintegration `§25–§26`: `33` Plan-Ordner-Dateien, `41` Atlas-/Proaktiv-Leontief-Dateien, Multi-Graph/Hypergraphen, `28+28` Rust-Module & Dual-Cloud Vektorindex
- **Alle `33` Plan-, Triaden- & Audit-Dokumente synchronisiert:** Vollständig gelistet in [docs/plans/antigravity-20261124/README.md](../plans/antigravity-20261124/README.md) mit SHA-256 in [source-manifest.json](../plans/antigravity-20261124/source-manifest.json).
- **`41` reale Atlas- & Proaktiv-Leontief-Dateien:** `20` in `research/quality_atlas/`, `11` in `atlas_batch_pilot/`, `version_map_pilot/`, `telemetry_presence_check/` + `10` aktive Laufzeit-Engines; das **3-Schichten-Supra-DIIM** ($L_{\text{liq}} \times L_{\text{orc}} \times L_{\text{obj}}$, $\gamma_{\text{crit}} = 0{,}5114$, Lag $\tau$) + Eisenberg-Noe steuert `Movy` & Prover aktiv vor dem Lauf.
- **Dual-Cloud Semantischer Code-, AST- & Domänen-Index (`< 50 ms`):** **GCP Vertex AI Vector Search + `VertexAiRagMemoryService` (`RagCorpus`) + Vertex Context Cache (`shadow-4map-context`, `85 %` Token-Ersparnis) + BigQuery ISO GQL `VECTOR_SEARCH`** parallel zu **Azure AI Foundry IQ (`shadow-memory-search`, `1536-d` + Semantic Reranker) + Cosmos DB (`agent-memory`)** und **Azure Kusto (`shadow-telemetry-law`)**.


## 13. Multi-Graph-, Hyperdimensional-Computing (`HDC`)-, Zero-JSON-Streaming- & Dual-VM-Architekturentscheidung (`2026-11-25`)

- **Verbindliche Rollenverteilung über Graphen, Vektoren & Hypervektoren (`0` JSON-Zwischendateien im Hot-Loop):**
  1. **AST / CFG / CPG (`Kùzu 0.11.3` + `LadybugDB 0.15.3` Subprocess-isoliert):** Kanonischer struktureller Programmgraph (`CpgNode`, `CfgBlock`, `CFG_NEXT`, `CALLS`, `WRITES_SHARED`, `READS_FEED`, `TAKES_CAP`, `UPGRADED_FROM`, `W1–W11`). Übergabe nach `LadybugDB` und an die 12 parallelen Worker erfolgt lock-frei über **Apache Arrow IPC** (`pa.ipc.new_stream` / `leontief_atlas_priors.arrow` / `kuzu_cpg_projection.arrow`) mit kryptografischer Generationsbindung (`snapshot_sha256` + `checkpoint_seq`).
  2. **Hyperdimensional Computing (`HDC` `4.096`-Bit = `64 × u64` Role-Filler-XOR + `64-d f32` Spectral CPG Vector):** Kompositionale Struktur-Signatur `HV(Producer) ^ rotl(HV(Channel), 1) ^ rotl(HV(Defect), 3) ^ rotl(HV(TargetFn), 7)` für $O(1)$ `popcnt`-Deduplikation (`~1–2,5 µs`) vor teuren Z3/cvc5/Boogie-Läufen.
  3. **`ArcadeDB 26.11.1` (`http://127.0.0.1:2480/api/v1/command/shadow_l3_graph` + Embedded):** Multi-Modell-Server auf der Heavy-VM (`DualGraphNode`, `DefectClassNode`, `DomainPatternNode`, `MissionTripletNode`, `VerifiedFindingNode`, `U256`-String-sicher, Loopback-gebunden mit Basic Auth).
  4. **`HelixDB` & `Neo4j L3` (`:7687`) & `Sophia III` (`asi_arch_memory.db`):** Hybrid Graph+Vektor-Ranking (`HelixDB`-Vertrag), globale Revisions-/Ausführungs-Lineage (`ProtocolGraph` / `ExecutionGraph` in `Neo4j`) und 6-Tupel-Episodengedächtnis (`SophiaMissionKey`).
  5. **Zero-JSON Binärbus & Gemessene Streaming-Telemetrie (`SQLite-WAL STRICT` + `.arrow` + `.sbf`):** `shadow_ipc_bus.sqlite3` (`ipc_stream_telemetry`: `rows_per_sec`, `bytes_per_sec`, `p50_us`, `p99_us`) exportiert live auf `:9101` (`shadow_ipc_stream_*`).
- **Voll-Proaktives 3-Schichten-Supra-DIIM Leontief (`(I - \alpha_t A_t)x_t = d_t` & Adjoint `(I - \alpha_t A_t)^T y_t = c_t`):** Berechnet *vor* dem Start jedes Workers `stage_effort_x * adjoint_y`, schließt vorkalibrierte Alt-Benchmarks (`DOM-CETUS-002`, `DOM-NAVI-001`, `CALIB-01..16`) im Live-Entdeckungsmodus aus und injiziert dynamische `--privilege-functions <pkg>::<mod>::<fn>/<score>`, `--include-functions`, `--flash-wrapper` (`cetus|navi|deepbook|scallop|suilend`), `--histories` sowie `sui-prover --functions/--modules`.
- **Movy `concolic.rs` `QF_BV 256` (`z3::ast::BV`) & Dual-VM-Parität (`GCP shadow-control` `94 GiB` + `Azure 40.90.237.97` `64 GiB`):** Exakte 256-Bit-Bitvektor-Semantik ohne `1 << 256`-Shift-Panic, inklusive aller 8 Verifikations-Frameworks (`Movy`, `Revela`, `Skry`, `Knowdit`, `MoveScanner`, `Sui-Prover`, `Z3/cvc5`, `PARALLAX :9002/:9005`).
