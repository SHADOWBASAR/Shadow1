# 69: KONSOLIDIERTE FRAMEWORK-, GRAPH- UND STORAGE-REGISTRY (PROJECT SHADOW)

**Stand:** 2026-11-07  
**Status:** Kanonische Single-Source-of-Truth Referenz für alle realen Frameworks, Graphen, Solver & Storage-Schichten  
**Konsolidierungsbasis:** Synthese aus Dokumenten `00`, `01`–`20`, `61`–`68`, `69` (Movy Sovereign Core), `70`–`72` sowie verifizierten System-Skripten.

---

## 1. Reale Ziel-Architektur & Ausführungs-Topologie

Project SHADOW arbeitet deterministisch offline auf einer dedizierten **High-Memory Master-VM** (`instance-20261104-130247` in GCP-Projekt `shadow-9cd16-513712` / `shadow-9cd16`, Region `europe-west3-a`, 12 vCPUs Intel Xeon, 96 GB RAM, 32 GB `/dev/shm`, 250 GB NVMe SSD) mit Fallback/Baseline-Unterstützung für Heavy-VMs (**32 GB RAM + 15 GB Swap**):
- **Keine 10-MB-Mocks** (`parallax_fork` oder synthetische Dummy-Pakete).
- **Kein blindes Erstellen neuer VMs**: Bestehende, live vermessene Ressourcen werden direkt genutzt.
- **Deterministische Offline-Ausführung**: Pinned Sui Mainnet Checkpoint `339738000` (Epoche `1296`) auf Port `9002` (nativer `sui-fork-real`), sekundärer Checkpoint `341905794` auf Port `9005`.

```mermaid
flowchart TD
    subgraph Master_VM["Master-VM (96 GB RAM / 32 GB /dev/shm)"]
        SF["Sui Mainnet Fork (Checkpoint 339738000 :9002)"]
        MV["Movy v0.0.4 Sovereign Primary Engine (revm State-DB)"]
        BB["Belobog Multi-Target Daemon (10 Oracles + Flashloans)"]
        KZ["Kùzu CPG / CFG Embedded (L2 Edge-Store W1–W10)"]
        TT["TreeTracer (Opcode Call-Trees & 64-KiB LCOV Bitmap)"]
        SOLV["Dual 256-Bit Solver (Z3 4.13.4 + cvc5 CryptoMiniSat)"]
        ROUT["Rust Controller FSM (4-Gate Anti-FP Filter)"]
    end

    subgraph Storage_Tiers["Multi-Tier Storage & Knowledge"]
        BQ["BigQuery Data House (shadow_asi_arch 373.740 Vektoren)"]
        SP["Cloud Spanner (shadow_unified_graph ISO GQL)"]
        COG["Cognee Property Graph & Sophia III Episodic Memory"]
        GCS["Google Cloud Storage (Artifact & Finding Archive)"]
    end

    subgraph Control_Plane["Antigravity Control & Lokaler MCP-Server"]
        MCP["sui-shadow-audit-local (14 Native Tools)"]
        SW["Direct search_web & Official Sui / CVE Intelligence"]
        SDK["Direct Google Cloud & Gemini Python SDKs"]
    end

    MV --> TT
    BB --> SF
    MV --> SF
    TT --> KZ
    TT --> SOLV
    SOLV --> ROUT
    ROUT --> COG
    ROUT --> BQ
    ROUT --> SP
    MCP --> ROUT
    MCP --> BQ
```

---

## 2. Die 10 System-Schichten (`L0` bis `L9`)

1. **`L0` Wahrnehmung & Ingestion:**
   - Direkte gRPC-Streams (`sui.rpc.v2`: `SubscriptionService`, `LedgerService`, `StateService`, `SimulateTransaction`) und lokale Checkpoint-Snapshots.
   - Kein anfälliges JSON-RPC-Polling. Zero-Copy `/dev/shm` Pufferung.
2. **`L1` Rohspeicher & Checkpoint-Cache:**
   - `blake3`-inhaltsadressierte Bytecode-Artefakte in `/mnt/disks/shadow-data/sui_fork_data`.
   - Checkpoint-Snapshots für reproduzierbare Falsifikation (Checkpoint `339738000`).
3. **`L2` Wahrheit & Struktur-Graphen (Kùzu & Sophia III):**
   - **Kùzu Embedded Code Property Graph (CPG):** Deterministische Kanten aus Bytecode und `TreeTracer`:
     - `reads_feed(func, oracle_obj, staleness_gate)`
     - `guards(func, version_field, check_kind)`
     - `writes_shared(func, shared_obj_type)`
     - `takes_cap(func, cap_struct_type)`
   - **Sophia III Episodic Memory (SQLite):** Speichert Falsifikations-Trajektorien, verhindert redundante Audits (100% Cache-Hit bei identischen Modulen).
4. **`L3` Multi-Protokoll-Topologie (Neo4j & Cognee):**
   - Repräsentation der Cross-Protocol Interaktionen zwischen den 9 Sui DeFi Kernprotokollen (NAVI, Cetus, Suilend, DeepBook v3, Scallop, Aftermath, Turbos, Kriya, Bucket).
   - Erkennung von Flashloan-Rückzahlungs-Zyklen und gepoolten Liquiditätsbrücken.
5. **`L4` Formale Semantik & 256-Bit Solver (Z3 / cvc5 / Move Prover):**
   - **Z3 4.13.4 + cvc5 1.2.0/1.4.2:** Paralleles SMT-Racing mit `--bv-sat-solver=cryptominisat`.
   - Exakte 256-Bit Bitvektor-Arithmetik (`QF_BV`) für `checked_shlw`, `Q64.64` Festkomma-Multiplikation, Rundungsfehler und Tick-Underflows.
   - **Move Prover (MSL / Boogie):** Formale Verifikation von Protokoll-Invarianten (`ensures`, `aborts_if`).
6. **`L5` Fuzzing & Dynamische Verifikation (Movy + Belobog):**
   - **Movy v0.0.4 (`BitsLabSec/movy`):** Sovereign Primary Engine mit `revm`-ähnlicher In-Memory State-DB (`vm.store`, `vm.deal`, `vm.prank`), `TreeTracer` Opcode-Tracing und 64 KiB LCOV Bitmap.
   - **Belobog (`abortfuzz/belobog`):** Multi-Target Fuzzer mit 10 nativen Orakeln und automatischem Flashloan-Wrapping (`--flash`).
7. **`L6` 4-Gate Anti-False-Positive Filter:**
   - **Gate A (Linter & Mock Ausschluss):** Blake3 Deduplizierung, strikter Ausschluss von `0x2::balance::join` (Regel 8) und Dummy-Mocks (Regel 21).
   - **Gate B (2-Zeugen Bestätigung $\ge 93.46\%$):** Bayesianische Kombination aus Kùzu Strukturkante ($W_1$–$W_{10}$) und formalem SMT-Zeugen ($E_{\text{SMT}}$).
   - **Gate C (Fork Execution Replay):** Vollständige Replay-Validierung auf nativem Checkpoint-Fork (`:9002`). Netto-Extraktion $E_{\text{anom}} > 0$.
   - **Gate D (Circuit Breaker & Dedup):** SHA-256 Titel+URL Hash, Verhinderung von Reporting-Schleifen.
8. **`L7` BigQuery AI Evaluationsraum & Machine Learning:**
   - **373.740 Vektoren** (`12.458 Funktionen × 30 Defektklassen`) in `shadow-9cd16.shadow_asi_arch.function_defect_eval_space`.
   - **405.312 autonome Entdeckungen** in `autonomous_bqai_discovery_findings`.
   - Contextual Bandit (UCB1) zur adaptiven Steuerung von Fuzzing-Ressourcen.
9. **`L8` Enterprise Cloud Spanner Persistenz:**
   - ISO GQL Property Graph `ShadowUnifiedGraph` in `projects/shadow-9cd16/instances/shadow1/databases/shadow_unified_graph`.
   - Tabellen: `GraphNode`, `GraphEdge`, `FrameworkExecution`, `VerifiedFinding`.
10. **`L9` Autonome Dissemination & Telemetrie:**
    - Prometheus Exporter auf Port `9100`/`9105`.
    - Google Cloud Ops Agent streamt Metriken nach `logs/belobog_eval`.
    - Lokaler MCP-Server für Antigravity IDE & App Integration.

---

## 3. Die 8 Mathematischen Modelle (`M1`–`M8`) & Kùzu Pfade (`W1`–`W10`)

### 3.1 Die 8 formalen Modelle
| Modell | Name | Mathematische Definition & Invariante | Ziel-Protokolle |
| :--- | :--- | :--- | :--- |
| **`M1`** | **Oracle Lag & Price Feed Drift** | $\|P_{\text{pyth}}(t) - P_{\text{clmm}}(t)\| > \Delta_{\text{max}} \land \Delta t_{\text{feed}} > 60\text{s}$ | NAVI, Scallop, Cetus |
| **`M2`** | **Q64.64 Tick Math & Shl Overflow** | $\lfloor \sqrt{P} \cdot 2^{64} \rfloor \times L \gg 128 \implies \text{checked\_shlw abort}$ | Cetus CLMM, DeepBook v3 |
| **`M3`** | **cToken Share Inflation & Dust Bypass** | $\text{Shares}_{\text{minted}} = \lfloor \frac{\Delta \text{Assets} \cdot S_{\text{total}}}{A_{\text{total}}} \rfloor = 0 \land \Delta \text{Assets} > 0$ | Suilend, NAVI Prime |
| **`M4`** | **Cross-Pool Flashloan Receipt Spoofing** | $\text{Receipt}_{\text{pool\_A}} \xrightarrow{\text{repay}} \text{Pool\_B} \implies \Delta \text{Vault} < 0$ | DeepBook v3, Cetus |
| **`M5`** | **TreeTracer Opcode Branch Guard Dominance** | $B_{\text{guard}} \text{ dom } B_{\text{abort}} \implies \text{SMT\_inversion}(B_{\text{guard}}) \ne \emptyset$ | Alle 9 Protokolle |
| **`M6`** | **CLMM Sqrt-Price Underflow / Tick Drift** | $P_{\text{next}} = \frac{L^2}{L + \Delta x \cdot \sqrt{P}} \implies \text{precision loss} > 10^{-6}$ | Turbos, Cetus |
| **`M7`** | **Dynamic Field Exfiltration via Shared Bag** | $\text{exists}(dof) \land \neg \text{has\_key}(dof) \land \text{cap\_delegated}$ | DeepBook Margin, Scallop |
| **`M8`** | **Poisson Multi-Bug Cluster Model** | $P(K \ge 3 \mid \lambda_{\text{audit}}) = 1 - \sum_{k=0}^2 \frac{\lambda^k e^{-\lambda}}{k!} \ge 0.942$ | Multi-Protokoll-Kaskaden |

### 3.2 Die 10 Kùzu Graph-Pfade (`W1`–`W10`)
1. **`W1` Flashloan-Cycle:** `(p:Pool)-[:FLASH_BORROWS]->(t:Tx)-[:REPAYS]->(p)`
2. **`W2` Oracle-Staleness:** `(f:Function)-[:READS_FEED]->(o:Oracle {max_age > 60s})`
3. **`W3` Capability-Delegation:** `(c:Cap)-[:TRANSFERS_TO]->(p:PublicFunction)`
4. **`W4` Shared-Object-Write-Contention:** `(f1:Func)-[:WRITES_SHARED]->(s:SharedObj)<-[:WRITES_SHARED]-(f2:Func)`
5. **`W5` Dynamic-Field-Borrow:** `(o:Obligation)-[:DYNAMIC_FIELD_MUT]->(b:Balance)`
6. **`W6` Upgraded-Package-Call:** `(caller:Pkg)-[:CALLS_VERSION]->(target:Pkg {is_v1_patched: true})`
7. **`W7` Division-Before-Multiplication:** `(op1:DIV)-[:FEEDS_INTO]->(op2:MUL)`
8. **`W8` Unchecked-Cast-Truncation:** `(u128_val)-[:CAST_AS]->(u64_field)`
9. **`W9` Reentrancy-Via-Transfer:** `(f:Func)-[:EMITS_RECEIPT]->(ext:ExternalModule)`
10. **`W10` View-Function-Side-Effect:** `(v:ViewFunc)-[:MUTATES_STATE]->(s:StateObject)`

---

## 4. Lokaler MCP-Server `sui-shadow-audit-local`

Der lokale MCP-Server bietet 14 standardisierte Werkzeuge:
1. `check_schemas`: Verifiziert die 4 kanonischen JSON-Schemas (`audit-run`, `candidate-finding`, `validation-result`, `knowledge-record`).
2. `validate_artifact_json`: Validiert Artefakt-Payloads offline gegen das Schema.
3. `query_defensive_knowledge`: Führt semantische Abfragen im lokalen Verteidigungs-Wissensspeicher durch.
4. `analyze_move_modules_asi_arch`: Analysiert Move-Quelltexte per Tree-Sitter & ASI-Architektur.
5. `sophia_memory_status`: Gibt den Status des Sophia III Episoden-Speichers aus.
6. `export_bigquery_graph_ddl`: Exportiert die kanonischen BigQuery DDL-Schemas.
7. `get_swarm_bootstrap_and_4d_matrix`: Liefert die 4D-Kombinatorik-Matrix und Swarm-Konfiguration.
8. `query_bigquery_nonlinear_graph_and_ai`: Führt nichtlineare BigQuery Graph-Abfragen aus.
9. `run_heavy_verification_pipeline`: Startet die vollständige Heavy-Verifikations-Pipeline.
10. `get_live_verified_bounty_and_framework_graph`: Liefert den verifizierten Bounty- und Framework-Graphen.
11. `inspect_framework_logic_graph`: Untersucht die logische Struktur eines Frameworks.
12. `cognee_feedback_update`: Aktualisiert das Feedback im Cognee Property Graph.
13. `get_verified_bounty_candidates`: Ruft verifizierte Kandidaten für Bug-Bounties ab.
14. `get_live_vm_and_belobog_telemetry`: Fragt Live-Telemetrie der Master-VM ab.

---

## 5. Storage- & Persistenz-Schichten

| Schicht | Technologie | Primärer Namespace / Pfad | Inhalt & Verwendungszweck |
| :--- | :--- | :--- | :--- |
| **L0 IPC** | Linux Shared Memory | `/dev/shm/shadow_ipc` | Zero-Copy Latenzfreier Zustandspuffer zwischen Fuzzer & Fork |
| **L1 Disk** | NVMe Checkpoint Cache | `/mnt/disks/shadow-data/sui_fork_data` | Persistente Roh-Objekte des Sui Mainnet Checkpoint 339738000 |
| **L2 Local** | Kùzu Embedded Graph | `data/memory/kuzu_cpg.db` / `kuzu_db` | Lokaler Code Property Graph für strukturelle Kanten $W_1$–$W_{10}$ |
| **L2 Memory**| Sophia III SQLite | `data/memory/asi_arch_memory.db` | Episodisches Gedächtnis zur Vermeidung redundanter Audits |
| **L2 Graph** | Cognee Property Graph | `data/memory/graphnosis.gai` | Semantischer Eigenschaftsgraph für Wissensrepräsentation |
| **L3 Network**| Neo4j Community | `bolt://localhost:7687` | Cross-Protocol Multi-Hop Interaktionsgraph |
| **L7 Cloud** | Google BigQuery | `shadow-9cd16.shadow_asi_arch` | 373.740 Evaluationsraum, 405.312 AI Discoveries, 63 Bounties |
| **L8 Cloud** | Google Cloud Spanner| `shadow1.shadow_unified_graph` | Global konsistenter ISO GQL Unified Graph (Nodes, Edges, Findings) |
| **L9 Cloud** | Google Cloud Storage| `gs://shadow-artifacts-*` | Unveränderliches Archiv für Audit-Artefakte & Replay-PoCs |

---

## 6. Anti-False-Positive Direktiven & Verifikationsregeln

1. **Regel 8 (Kein linearer Typen-Fehlalarm):** `0x2::balance::join` ist eine legitime Sui Framework Funktion mit linearem Typ. Reine `join`-Operationen ohne Solvenz-Bruch sind per se **KEIN** Fehler.
2. **Regel 21 (Verbot synthetischer Mocks):** Keine synthetischen Mock-Pakete (`*_mock`, `shadow_canary_pkg`, `parallax_fork` Mocks) zur Berichterstattung von Zero-Days verwenden. Nur echte Mainnet-Bytecode-Targets zählen.
3. **2-Zeugen-Pflicht (Bayes $\ge 93.46\%$):** Jeder Kandidat erfordert mindestens:
   - Zeuge 1: Strukturelle Kante im Kùzu CPG ($W_1$–$W_{10}$) oder statischer Tree-Sitter AST-Beweis.
   - Zeuge 2: Formaler Beweis durch Z3/cvc5 SMT-Solver ($E_{\text{SMT}}$) oder echter Absturz im Movy/Belobog Fuzzer.
4. **Fork Replay Pflicht:** Jeder Finding-Report muss deterministisch auf dem lokalen Checkpoint-Fork (`:9002`) mit messbarem ökonomischem oder operativem Impact reproduzierbar sein.
