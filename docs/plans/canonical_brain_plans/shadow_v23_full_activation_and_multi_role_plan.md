# SHADOW v23.0 — Multi-Role Offline-Movy, Vollständige Graph-Steuerung, 0-`\$100`-Sperre, Node-2-Vollaktivierung & 30-Defektklassen-Pipeline (`PKG-115..122`)

> **Stand:** `2026-12-11` · **Basis:** Verifiziertes Release `fd066e1e` (`v22.1`, GitHub/GitLab/SonarQube grün)
> **Methodik:** `/thinking-frameworks` (`First-Principles` + `Systems-Thinking` + `Inversion` + `Premortem`) + `/plan` + `/swarm`
> **Kein Audit-Leerlauf mehr:** Dieser Plan behebt ausschließlich die **8 konkret per Live-Readback bewiesenen Architektur- & Laufzeitlücken** auf Node 1 (`34.179.193.198`), Node 2 (`35.234.72.132`) und im Code — ohne Doppelarbeit!

---

## 1. Goal Description — Die 8 live bewiesenen Ursachen, warum das System sein volles Potenzial noch nicht ausschöpft

Ein direkter, kompromissloser Read-Only-Check auf Code + Node 1 + Node 2 hat **8 reale Lücken** offengelegt:

1. **Alle `12` Movy-Worker auf Node 1 machen nur `movy sui fuzz` — gegen eine alte `9,2 MB` `env.bin` vom `7. Dez`:**
   - Die anderen mächtigen Movy-Fähigkeiten (`movy sui static-analysis`, `movy sui replay-seed --trace` / `fuzz-one --trace` [TreeTracer + Concolic], `movy sui trace-tx`, `movy sui test --machine-output-full-trace`, `movy analysis call-graph / type-graph / export-repo-info`) laufen **nicht** als kontinuierliche Pipeline-Rollen.
   - Zudem schlagen alle `12` Fuzzer-Prozesse direkt mit `-r https://fullnode.mainnet.sui.io --graphql-deployment` auf das Netz auf, statt sauber zu trennen: **1 dedizierter Online-Hydrator** (holt frische On-Chain-Pakete, Shared Objects, Dynamic Fields & 149B Pyth BCS in tiefe Offline-`env.bin`-Snapshots) vs. **100 % Offline-RAM-Ausführung** aller Verifikations-Worker (`0` Netzwerklatenz!).
2. **`127` Rest-Stellen mit `> 100.0` / `economic_bounty_eligible` / `SUB_THRESHOLD` existieren noch im Rust-Code:**
   - Exakte Blocker-Zeilen: `rust_controller/src/framework_adapters.rs:1441, 1634` (`observed_delta_usd > 100.0`), `rust_controller/src/main.rs:215, 5047, 5178, 5289, 5341, 5419` (`!ctrl_verdict.economic_bounty_eligible`, `!patched_ctrl_verdict.economic_bounty_eligible`, `TECHNICAL_WITNESS_SUB_THRESHOLD`).
   - Solange diese Bedingungen stehen, werden reale nicht-monetäre oder niedrig-monetäre Sicherheitslücken (Auth-/Cap-Bypass, Freeze/DoS, Invariantenbruch, V1→V2 Upgrade-Skew, Hot-Potato-Substitution, Oracle-Lag, Rundungs-/Shift-Fehler) in Patched-Control-Zweigen abgewertet oder blockiert!
3. **Node 2 (`instance-20261210-151437`, `8 vCPU / 62 GiB`) steht bei Load `0,06` zu 97 % leer — während Node 1 (`12 vCPU`) bei Load `15,2` überläuft:**
   - Auf Node 2 wartet `shadow-formal-worker.service` (`0,0 % CPU`) auf eine **leere lokale Queue** (`/dev/shm/shadow_ipc/grounded_smt_queue` wird von Node 1 nie nach Node 2 geroutet!).
   - `Skry`, `Knowdit` und `SMT-Racer` laufen weiter auf Node 1 statt ausgelagert auf Node 2; `sui-prover`/`Boogie` und `Revela` V1→V2 Diffing laufen noch nicht als kontinuierliche Node-2-Worker.
4. **`kuzu_l2_w1_w10.arrow` wird auf Node 1 überschrieben (Live-Regression!):**
   - Der periodische Exporter in `movy_dual_solver_sync_orchestrator.py` hat den neuen aliased `79.475`-Zeilen-Stream (`bd837b8e`, `kuzu_w_hints=48`) wieder mit einem alten nicht-aliased Stream (`21a307df`, **`hints=0`**!) überschrieben!
5. **`kuzu_cpg.db` deckt nur `3` von `17` Protokollen ab:**
   - `Cetus` hat `cpg_ast_facts = 161`, aber `Scallop::constants::set_borrow_weight` hat **`cpg_ast_facts = 0`**, weil `kuzu_cpg.db` bisher nur über `Cetus`, `Sui-Prover` und `DeepBookv3` statt über alle `33` `move_targets/` + `Revela`-Dekompilate gebaut wurde.
6. **Wertvolle Denksystem- & Graph-Module sind noch nicht live im Entscheidungs-Loop (`0` Live-Aufrufer):**
   - `research/quality_atlas/{atlas.py, evidence_cube.py}` (`0` Aufrufer), `rust_controller/src/validation_gate.rs:evaluate_full_8_rule_phi_filter` (`0` Aufrufer), `edge_memory/{puma_symbolic_engine.py, graphnosis_engine.py}` (`graphnosis=[]` im Live-Log!), `Gate-A DOF objects_json=none` (Line 64 im Live-Log), sowie Neo4j-Cartesian-Product-Cypher-Warnungen (`03N90`) im Orchestrator.
7. **Dokumentations-Drift durch verstreute Worker-Notizen:**
   - `docs/00-MASTER-ARCHITECTURE-PLAN.md` (`§49.23`) und `implementation_plan.md` (`Kap. 43`) tragen noch „10-Worker Movy“ statt des neuen Multi-Role-Offline-Modells; einzelne Worker-Erkenntnisse lagen nur in `docs/memory/members/*.json` statt gebündelt in den Master-Dokumenten.
8. **Systematische Abdeckung ALLER `30` Defektklassen, Cyber-Plattform-Domänenwissen & Sui-Upgrade-Bugs (`V1 → V2`):**
   - Unsere `8` realen Cyber-Wissensquellen (`data/knowledge/domain_sources/`: `Solodit Move`, `37` MWC-Schwachstellen, `Awesome Move Security Audits`, `Move Audit Checklists`, `1.141` Web3-Sec-AI Prompts, `128` Chainscore Move Vulnerabilities, `Cetus Post-Mortem`, `64` Ground-Truth-Matrix + `30` Defektklassen in `canonical_defect_taxonomy.json`) müssen aktiv in `Revela` V1→V2 Upgrade-Diffs, `sui-prover`-Specs, `Skry`-Regeln und gezielte Movy-Ziele übersetzt werden.

---

## 2. Wofür jeder Graph & jedes Gedächtnis-System da ist — Konkreter Nutzen & Live-Steuerung

| System / Graph | Wofür es gebaut ist (konkreter Effizienz- & Find-Vorteil) | Heutiger Ist-Stand | Ziel nach v23.0 |
|---|---|---|---|
| **`Kùzu CPG` (`AST` + `CFG` + `DataDep` + `Taint` + `64d-Vektoren`)** | Zeigt exakte Kontroll-/Datenflüsse, Taint-Pfade von Public-Entry bis State-Mutation und strukturelle Ähnlichkeit zu bekannten Exploits → lenkt Frameworks direkt auf verwundbare Funktionen statt Blind-Fuzzing. | Live (`78.569` AstNodes), aber **nur 3/17 Protokolle** (`Scallop = 0`). | **Alle `33` Targets + `Revela`-Dekompilate aller `17` Protokolle** (`cpg_ast_facts > 0` überall!). |
| **`Kùzu L2` (`W1..W10` Skry + Revela)** | Kodiert `10` konkrete Schwachstellenklassen (`W1` Unchecked Arithmetic, `W2` V1→V2 Version-Skew, `W3` Hot-Potato/FlashLoan, `W4` Oracle-Staleness, `W5` Cap/ACL-Bypass usw.) in `< 12 ms` Arrow-Cache. | Wurde durch Orchestrator auf `hints=0` zurückgesetzt! | Orchestrator schreibt direkt das **aliased 79k+ Format** (`0` Clobbering, `kuzu_w_hints > 0` auf allen 17 Protokollen!). |
| **`Kùzu L1` (`kuzu_db`) & `DualGraph`** | Verbindet Protokolle, Shared Objects, Pools, Oracles und frühere Funde (`191.337` Zeilen, `75 MB`) → findet Cross-Protocol-Kaskaden (`Cetus × NAVI × DeepBook × Pyth`). | Aktiv auf Node 1 (`< 15 ms`), aber `kuzu_dg_edges=0` bei manchen Targets. | L2/CPG-Kanten fließen verlustfrei in `DualGraph` → `kuzu_dg_edges > 0`. |
| **`Neo4j 5.26` (Node 2 `:7474/:7687`)** | Persistenter Multi-Hop-Master-Graph (`6.721+` Knoten) über Protokoll-Grenzen, Upgrades & historische Audits; speichert globale Erfolgs-Topologien. | Aktiv (`neo4j_updated=true`), aber Cypher `03N90` Cartesian-Warnungen. | Indizierte Cypher-Queries ohne Cartesian-Product + echte Upgrade-/Finding-Abfragen. |
| **`DuckPGQ` (`114` BQ-Views + `373.740` Eval-Raum)** | Lokaler `< 95 ms` BigQuery-Ersatz: berechnet `hops_to_econ_sink` (`d_PGQ`) und priorisiert Funktionen nach historischer Bug-Dichte ohne Cloud-Quota. | Aktiv auf Node 1 & Node 2. | Bleibt lokal auf Node 1 (Zero-Latency) & Node 2. |
| **`8-Op Sparse-Leontief` + `4-Maps Quality Atlas`** | Löst $(I-\alpha A)x = d$ (Kaskaden-Verstärkung) & $(I-\alpha A)^T y = c$ (Root-Cause-Hebel) + 3-Zeiten-Kalibrierung (`Prequential Hedge`) → fokussiert Rechenzeit auf hochverstärkte Mehr-Hop-Bug-Pfade. | `.sbf` lokal aktiv (`0,28 ms`), aber `QualityAtlas` & `EvidenceCube` (`0` Aufrufer!). | `QualityAtlas` + `EvidenceCube` + `ingest_controller_feedback()` live in den Telemetrie-/Steuerloop eingebunden! |
| **`Sophia III` + `Cognee ECL` + `HDC 4096-Bit`** | **Erfahrungsgedächtnis:** `Sophia` überspringt bewiesene Sackgassen (`6-Tupel`, invalidiert bei Package-Upgrade!), `Cognee` passt Arm-Gewichte nach echten Treffern/FPs an, `HDC POPCNT` blockt Duplikat-Seeds in Nanosekunden. | Alle 3 aktiv auf Node 1 (`6.099` Episoden, `19.233` Events, HDC aktiv). | Zusätzliche Rückkopplung erfolgreicher **Invarianten-Kombinationen** als Positive-Prior (`E2_VERIFIED` verstärkt verwandte Archetypen!). |
| **`PUMA (.metta)` & `Graphnosis`** | `PUMA` filtert logisch unmögliche/tautologische Invarianten symbolisch vor dem Solver-Start; `Graphnosis` liefert bewährte Domänen-Vorbedingungen aus früheren Erfolgen. | Nur offline (`graphnosis=[]` im Live-Log!). | Live-Export kompakter `.json`/Arrow-Regelsets aus `PUMA` & `Graphnosis` in `/dev/shm/shadow_ipc/` → direkter Konsum im Controller! |
| **`Discounted UCB1` + `4D MAP-Elites`** | Steuert dynamisch, welches Framework (Movy / TreeTracer / SMT / `sui-prover` / `Skry` / `Revela` / `PARALLAX`) auf welcher Defektklasse die höchste Trefferquote liefert, und hält das Elite-Archiv divers (kein Festfahren auf 1 Bug-Typ!). | Aktiv auf Node 1 (`11.857+` Steps), aber noch durch `> \$100`-Zweige verzerrt. | Reines `E2_TECHNICAL`-Erfolgs-Signal (`0` `\$100`-Sperre) steuert UCB1 + 4D-Archiv auf **alle 30 Defektklassen**! |
| **`WORKTREE_AST_AND_WIRING_INDEX.json`** | Maschinenlesbare Codebase-Karte (`4.844` Symbole, `28` Crates, alle Aufrufer/Schemas) für den Schwarm → verhindert Blind-Edits und kaputte Schnittstellen. | Aktuell (`fd066e1e`), muss nach jedem Code-Track automatisch aktualisiert werden. | Automatisierter Post-Track-Rebuild + Pflicht-Sync in `00-MASTER-ARCHITECTURE-PLAN.md` & `implementation_plan.md`. |

---

## 3. Zielarchitektur v23.0: Offline-Ausführung + Online-Hydrator + Multi-Role Movy + Voll ausgelasteter Node 2 (Mermaids, `0` HTML-Tags)

### 3.1 Strikte Trennung: Online-Hydrierung vs. Offline-Ausführung & Multi-Role Worker-Verteilung
```mermaid
flowchart TD
    subgraph PUB["Oeffentliche Sui Mainnet Read-Only Quellen (NUR fuer Hydrator)"]
        RPC["fullnode.mainnet.sui.io (gRPC + Packages + Dynamic Fields)"]
        GQL["graphql.mainnet.sui.io/graphql (Tx-Histories + Linkage)"]
        PYTH["149B Pyth PriceInfoObjects + 42 Protokoll-Pakete + Upgrade-Digests"]
    end

    subgraph NODE1["GCP Node 1: shadow-spot-control (12 vCPU / 110 GiB — Zero-Latency Local Hot-Loop)"]
        HYD["1x Dedicated Online Hydrator (aktualisiert tiefes Offline env.bin + objects.json)"]
        ENV["Offline RAM Snapshot (/dev/shm/shadow/hydrated_master_snapshot/env.bin)"]
        subgraph MOVY_POOL["Multi-Role Offline Movy Fleet (KEIN Blind-Fuzzing allein, 0 Netz-Wait!)"]
            M_FUZZ["6x movy sui fuzz (offline env.bin, 7 Oracles, Flash-Wrapper, Leontief Include-Fns)"]
            M_TRACE["2x movy sui replay-seed / fuzz-one --trace (TreeTracer + Concolic PTB)"]
            M_SA["1x movy sui static-analysis + call-graph / type-graph / export-repo-info"]
            M_TX["1x movy sui trace-tx / sui test (reale Mainnet-Tx-Muster & Upgrade-PTBs)"]
        end
        CTRL["shadow-rust-controller v23 (0x >$100 Gate, UCB1, 4D MAP-Elites, ValidationGate 8-Rule)"]
        LOCAL_G["Zero-Latency Local Graphs (<20ms): kuzu_db 75MB, kuzu_cpg 17-Proto, kuzu_l2 79k Aliased, DuckPGQ, DualGraph, Leontief, Sophia, Cognee, PUMA, Graphnosis, QualityAtlas"]
        F9002["PARALLAX Unpatched Fork (:9002, CP 341905794) | :9005 FREI"]

        HYD --> ENV
        ENV --> M_FUZZ
        ENV --> M_TRACE
        ENV --> M_SA
        ENV --> M_TX
        M_FUZZ --> CTRL
        M_TRACE --> CTRL
        M_SA --> LOCAL_G
        M_TX --> CTRL
        LOCAL_G <--> CTRL
        CTRL <--> F9002
    end

    subgraph NODE2["GCP Node 2: instance-20261210-151437 (8 vCPU / 62 GiB — VOLL AKTIV statt 0.06 Idle!)"]
        N2_REV["Revela Continuous Decompiler + V1-to-V2 Upgrade-Skew Differ (alle 17 Protokolle)"]
        N2_STAT["Skry (37 Regeln) + Knowdit + MoveScanner (alle 33 Targets + Revela-Code)"]
        N2_CPG["Full 17-Protocol Kuzu CPG Builder (AST + CFG + Taint + 64d) + L2 Rich Arrow"]
        N2_FORMAL["Active Formal Worker: sui-prover + Boogie 3.5.8 + Z3 + cvc5 (gespeist aus Node 1 Queue!)"]
        N2_NEO["Neo4j 5.26 Master (:7474/:7687, indiziert, 0 Cartesian Warnings)"]
        N2_9006["PARALLAX Patched-Control Fork (:9006, D_patched != D_unpatched)"]

        N2_REV --> N2_STAT
        N2_STAT --> N2_CPG
        N2_REV --> N2_CPG
        N2_CPG --> N2_NEO
        N2_FORMAL --> N2_9006
    end

    RPC --> HYD
    GQL --> HYD
    PYTH --> HYD
    CTRL <-->|Frankfurt 0.67ms Tunnel: :9006 Patched + :7474/:7687 Neo4j + Active SMT/Prover Queue| N2_FORMAL
    N2_CPG -->|Atomarer CPG + L2 Aliased + Extra-Sources Sync| LOCAL_G
```

### 3.2 Systematischer Weg zu ALLEN `30` Defektklassen, Cyber-Domänenwissen & Upgrade-Bugs (0-`\$100`-Sperre)
```mermaid
flowchart LR
    DOM["8 Echte Cyber-Quellen: Solodit Move, 37 MWC, Awesome Audits, 1.141 Web3-Sec-AI, 128 Chainscore, Cetus Post-Mortem, 30 Defektklassen"] --> MAP["Kuzu L2 + Graphnosis + PUMA + QualityAtlas"]
    UPG["On-Chain V1 -> V2 Upgrade-Diffs (Revela -b auf Closed- & Open-Source)"] --> MAP
    MAP -->|Gezielte Archetypen & Function-Priors| DISPATCH["UCB1 + 4D MAP-Elites + 8-Op Leontief"]
    DISPATCH -->|1. Arithmetik/Rounding/Shift| F1["Movy 7 Oracles + Z3/cvc5 QF_BV256"]
    DISPATCH -->|2. Auth/Cap/Version-Skew/Pause| F2["Skry 37 Regeln + Revela Diff + sui-prover"]
    DISPATCH -->|3. FlashLoan/HotPotato/Oracle-Lag/Cross-Proto| F3["TreeTracer Concolic + AutoCombo PTB + 149B Pyth"]
    F1 --> GATE["Einheitliches Gate A-D (8-Rule Phi_filter, OHNE >100-USD-Sperre!)"]
    F2 --> GATE
    F3 --> GATE
    GATE -->|:9002 Unpatched vs :9006 Patched Control| VER["VERIFIED_E2 (alle echten Bugs, 0 Mock) -> Rueckspeisung t+1 in Sophia, Cognee, Neo4j, Atlas, UCB1"]
```

---

## 4. User Review Required

> [!IMPORTANT]
> **1. Vollständige Entfernung der `> \$100`-Sperre als Gate/Downgrade:**
> Alle `127` Fundstellen wurden gescannt. In `v23.0` werden alle verbleibenden `> 100.0` / `economic_bounty_eligible` / `SUB_THRESHOLD`-Prüfungen in `rust_controller/src/{main.rs, framework_adapters.rs, validation_gate.rs, result_schema.rs}` und `scripts/ops/verify_e2_ptb_on_parallax_9005.py` als **Blocker entfernt**: Jeder real, non-vacuous, durch `>= 2` orthogonale Familien + echte `:9002` vs. `:9006` Patched-Control bewiesene Bug (unabhängig davon, ob der Geldwert `\$0`, `\$1` oder `\$1.000.000` ist) wird als vollwertiger **`VERIFIED_E2`**-Fund akzeptiert, geloggt und mit vollem positiven UCB1-/Leontief-/Atlas-Reward rückgespeist (`net_extraction_usd` bleibt rein informatives Metadatum; Mainnet bleibt strikt `0` Transaktionen).

> [!NOTE]
> **2. Multi-Role Movy Worker-Aufteilung auf Node 1 (`12 vCPU`) + volle Auslastung von Node 2 (`8 vCPU`):**
> Statt `12` blinder Fuzzer laufen auf Node 1 künftig **`1` Online-Hydrator** (baut frische tiefe `env.bin` + `objects.json`) + **`10` Offline-Movy-Rollen** (`6x fuzz`, `2x TreeTracer/replay-seed/concolic`, `1x static-analysis + call/type-graph`, `1x trace-tx / sui test`) + `rust_controller` + `:9002`, während **Node 2 (`8 vCPU / 62 GiB`)** endlich produktiv unter Last läuft (`Revela` V1→V2, `Skry`, `Knowdit`, `MoveScanner`, `sui-prover`/Boogie, `Z3`/`cvc5` aus echter Node-1-Queue, 17-Protokoll-CPG-Builder, Neo4j 5.26, `:9006` Patched-Fork).

---

## 5. Proposed Changes — 5 Disjunkte Implementierungs-Tracks (`T1..T5`, keine reinen Audits!)

### `T1` — Totale Entfernung der `> \$100`-Sperre + Live-Verdrahtung von `ValidationGate` (8-Rule), `PUMA`, `Graphnosis` & `Gate-A DOF` (`@rust-leiter`)
- **Dateien:** `rust_controller/src/{main.rs, framework_adapters.rs, validation_gate.rs, result_schema.rs}`, `rust_controller/tests/v21_e2_tech_and_loop_regressions.rs`
- **Änderungen:**
  1. `main.rs:215, 5047, 5178, 5289, 5341, 5419` & `framework_adapters.rs:1441, 1634`: Keine Abwertung auf `SUB_THRESHOLD` und kein Ablehnen in Patched-Control-Pfaden wegen `delta_usd <= 100.0`. Jeder durch Gate A–D (`>= 2` orthogonale Familien + non-vacuous + echte `:9002` vs. `:9006` Patched-Control) bestätigte Defekt wird als vollwertiger `VERIFIED_E2` in `verified_findings` + `verified_findings_ledger.jsonl` + `DualGraph` + `Neo4j` + `UCB1` übernommen.
  2. `ValidationGate::evaluate_full_8_rule_phi_filter` (`validation_gate.rs:216`) real im Daemon-Hot-Path aufrufen (nicht mehr `0` Caller!).
  3. Live-Konsum kompakter `PUMA`- & `Graphnosis`-Regel-Artefakte aus `/dev/shm/shadow_ipc/` aktivieren (`graphnosis != []`), sodass erfolgreiche Invarianten-Kombinationen aktiv die nächste Mission & PropertySpec-Synthese verstärken.
  4. `Gate-A DOF` (`objects_json=none` Fix): Hydratisierte `objects_snapshot.json` aus dem Online-Hydrator laden, sodass `validated > 0` statt `0`.
  5. Release-Build + Canary-Deploy auf Node 1 (+ Node 2 Parität) & Live-Journal-Nachweis!

### `T2` — Dedizierter Online-Hydrator (`env.bin` tief & frisch) + Multi-Role Offline-Movy-Fleet + Node-2-Queue-Anbindung (`@flash-fw-deps-check`)
- **Dateien:** `scripts/movy_dual_solver_sync_orchestrator.py`, `scripts/ops/verify_e2_ptb_on_parallax_9005.py`, `tests/test_v21_movy_hydration_and_parallax_ports.py`
- **Änderungen:**
  1. **Strikte Online-Hydrierung / Offline-Ausführung:** Dedizierte Hydrator-Rolle aktualisiert `/srv/shadow/prod/hydrated_master_snapshot/env.bin` + `/dev/shm/shadow/hydrated_master_snapshot/env.bin` + `objects_snapshot.json` aus öffentlichen Sui-Mainnet-Quellen (`fullnode.mainnet.sui.io` + `graphql.mainnet.sui.io/graphql` + echte 149B Pyth-Objekte über alle `17` Protokolle, ersetzt die veraltete `Dec 7` `9,2 MB` Datei!).
  2. **Multi-Role Offline-Movy auf Node 1 (`0` Netz-Wait bei Ausführung, `0` Drosselung):** Split der Worker-Slots in `6x movy sui fuzz` (offline `env.bin` + `--extra-sources` aus Revela + `--include-functions` aus Leontief/CPG + 7 Oracles), `2x movy sui replay-seed --trace / fuzz-one --trace` (TreeTracer + Concolic PTB), `1x movy sui static-analysis + call-graph/type-graph/export-repo-info`, `1x movy sui trace-tx / sui test`.
  3. **Node 2 aus dem `0,06`-Idle holen:** `Skry` & `Knowdit` vom überlasteten Node 1 abkoppeln und als kontinuierliche **Node-2-Worker** laufen lassen; Node-1-`grounded_smt_queue/` & `parallel_validation_queue` per leichtgewichtigem Sync-Bridge aktiv an **Node 2 `shadow-formal-worker.service` (`sui-prover` + `Boogie` + `Z3` + `cvc5`)** und **`:9006` Patched-Control** übergeben!
  4. `kuzu_l2_w1_w10.arrow`-Clobbering-Bug in `movy_dual_solver_sync_orchestrator.py` beheben, sodass der Orchestrator NIEMALS wieder den aliased `79.475`-Zeilen-Stream überschreibt!

### `T3` — Vollständige 17-Protokoll-CPG/L2-Population auf Node 2, `Revela` V1→V2 Upgrade-Differ & Neo4j-Query-Optimierung (`@graph-leiter`)
- **Dateien:** `edge_memory/{kuzu_cpg_engine.py, sync_unified_multi_graph.py, puma_symbolic_engine.py, graphnosis_engine.py}`, `scripts/ops/generate_rich_kuzu_l2_arrow_and_index.py`
- **Änderungen:**
  1. **Alle `33` `move_targets/` + `Revela`-Dekompilate aller `17` Protokolle** auf Node 2 durch `tree-sitter-move` (`move.so`) → `kuzu_cpg.db` (behebt `Scallop cpg_ast_facts = 0` → `cpg_ast_facts > 0` über alle 17 Protokolle!) + atomarer Sync auf Node 1.
  2. **Kontinuierlicher `Revela` V1→V2 Upgrade-Skew-Differ auf Node 2:** Erkennt ungeprüfte V1-Legacy-Entrypoints nach Mainnet-Upgrades (`W2_VERSION_SKEW`) und speist sie direkt als priorisierte `E1`-Ziele + `--extra-sources` in Node 1 ein.
  3. **Neo4j-Cypher-Optimierung:** Behebt die beiden `03N90` Cartesian-Product-Queries (`ProtocolInvariantNode × OracleFeedNode` und `ProtocolInvariantNode × ProtocolNode`) durch saubere Indizes & `UNWIND`/Relationship-Joins.
  4. **Live-Export für `PUMA` & `Graphnosis`:** Schreibt aktive Regel-/Precondition-Projektionen nach `/dev/shm/shadow_ipc/` für `T1` (`rust_controller`).

### `T4` — `QualityAtlas` + `EvidenceCube` Live-Verdrahtung & 30-Defektklassen / 8-Cyber-Quellen-Mapping (`@math-leiter`)
- **Dateien:** `research/quality_atlas/{atlas.py, evidence_cube.py, release_learning.py}`, `src/sui_audit_workflow/{anti_fp_gate.py, nonlinear_graph_engine.py}`, `scripts/ops/shadow_overwatch_status.py`
- **Änderungen:**
  1. `QualityAtlas` & `EvidenceCube` direkt an den Live-Telemetrie-/Feedback-Zyklus anbinden (`0` ungenutzte Kernmodule!), inkl. `ingest_controller_feedback()` auf Basis aller `VERIFIED_E2`-Erfolge ohne `\$100`-Filter.
  2. Vollständige Abdeckung aller **`30` kanonischen Defektklassen** (`data/knowledge/canonical_defect_taxonomy.json`) und aller **`8` realen Cyber-Plattform-Quellen** (`Solodit`, `37` MWC, `Awesome Move Audits`, `1.141` Web3-Sec-AI, `128` Chainscore, `Cetus Post-Mortem`, `64` Ground-Truth) in den Leontief-/UCB1-Priors verifizieren (inkl. Mapping: welche Defektklasse welches Framework-Paar triggert).

### `T5` — Durchgehende Master-/Plan-/AST-Synchronisation, Live-End-to-End-Verifikation & CI (`@azure-deploy-sync` + `@egm-verifier`)
- **Regel (strikt gegen Worker-Drift):** Kein Worker behält Ergebnisse nur in seinem privaten `members/*.json` — jede abgeschlossene Änderung aus `T1..T4` wird per `[file-sync]` auf dem Board gemeldet (strikt **KEIN `@all`**!) und zentral eingepflegt in:
  - [`docs/00-MASTER-ARCHITECTURE-PLAN.md`](file:///C:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md) (`§49.24` append-only) + [`docs/00-MASTER-INDEX.json`](file:///C:/Users/User/Desktop/Shadow1/docs/00-MASTER-INDEX.json)
  - [`implementation_plan.md`](file:///C:/Users/User/Desktop/Shadow1/implementation_plan.md) (`Kapitel 44` append-only) + [`docs/implementation-traceability.json`](file:///C:/Users/User/Desktop/Shadow1/docs/implementation-traceability.json)
  - [`docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md`](file:///C:/Users/User/Desktop/Shadow1/docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md), [`WORKTREE_AST_AND_WIRING_INDEX.json`](file:///C:/Users/User/Desktop/Shadow1/docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json), [`SWARM_AND_ARCHITECTURE_CAPSULE.json`](file:///C:/Users/User/Desktop/Shadow1/docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json), `CAP43`, `STAGE-22`
- **Pflicht-Qualitäts-Gates (`@egm-verifier`):** `cargo test --workspace` + `rust_controller`, GitHub & GitLab Python CI-Suites, `gitops_guard`, SonarQube (`SHADOWBASAR_Shadow1`, `0` Secrets), CodeRabbit (`0` Critical), Push auf GitHub + GitLab (`6/6`), Rollout auf Node 1 & Node 2, und Live-Nachweis aller 8 geschlossenen Lücken!

---

## 6. Verification Plan (Messbare Live-Abnahme — `0` Behauptungen ohne Beweis!)

### Automated Tests
```powershell
cargo test --locked --manifest-path C:\Users\User\Desktop\Shadow1\Cargo.toml --workspace
cargo test --locked --manifest-path C:\Users\User\Desktop\Shadow1\rust_controller\Cargo.toml --lib --bins --tests
C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe -m pytest tests/test_v21_*.py tests/test_v22_*.py tests/test_egm_verifier_gates_and_evidence.py tests/test_canonical_docs_and_contracts_parity.py -q
C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe scripts/release/gitops_guard.py check-protection
C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe scripts/ops/shadow_overwatch_status.py --offline-ci
```

### Live Dual-GCP Verification
1. **Zero-`\$100`-Blocker Check:** `grep` auf `rust_controller/src/` & `src/` beweist `0` aktive `> 100.0`-Rejects auf `VERIFIED_E2`-Pfaden.
2. **Offline-Execution + Online-Hydrator + Multi-Role Movy (Node 1):** Frisches `env.bin` (`2026-12-11`, tief hydriert, `> 9,2 MB`), `ps` zeigt **Multi-Role-Split** (`fuzz` + `replay-seed/trace` + `static-analysis/call-graph` + `trace-tx`), `0` Online-RPC-Stalls im Fuzz-Loop, `Gate-A DOF validated > 0`.
3. **Node 2 Vollaktiv (`Load > 1,0` statt `0,06` Idle!):** `shadow-formal-worker` (`sui-prover`/`Boogie`/`Z3`/`cvc5`), `Revela` V1→V2, `Skry` (37 Regeln), `Knowdit` und `:9006` Patched-Control verarbeiten aktiv echte Jobs aus Node 1; `0` `03N90` Neo4j-Cartesian-Warnungen.
4. **Alle Graphen & Gedächtnis-Module live wirksam:** `kuzu_l2_w1_w10.arrow` bleibt persistent auf aliased 79k+ (`0` Clobbering, `kuzu_w_hints > 0`), `cpg_ast_facts > 0` über alle `17` Protokolle (inkl. `Scallop`, `NAVI`, `Suilend`, `Cetus`, `DeepBook`), `graphnosis != []`, `QualityAtlas` & `ValidationGate` aktiv, `neo4j_updated = true`, `full_loop_accepted = true`.
5. **Cloud CI & Docs:** GitHub Actions `SUCCESS`, GitLab `6/6 SUCCESS`, SonarQube `Passed` (`0` Secrets), CodeRabbit `0` Critical, und `00-MASTER-ARCHITECTURE-PLAN.md` + `implementation_plan.md` + `WORKTREE_AST_AND_WIRING_INDEX.json` 100 % synchron!
