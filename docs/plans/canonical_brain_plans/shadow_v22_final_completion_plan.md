# SHADOW v22.1 — Endgültiger Abschlussplan (Delta auf v19/v20/v21, `0` Doppelarbeit, CAP-Detailpakete & Voll-Mermaids)

> **Warum dieses Dokument die ENDGÜLTIGE Struktur ist (kein Neustart!):**
> `v19` → `v20` → `v21` (`Commit 9ac2be2e` + Board `#81..#96`) haben **~90–95 % des Gesamtsystems bereits fertiggestellt und verifiziert**. Dieser Plan **wiederholt NICHTS davon**, sondern bündelt **ausschließlich die noch fehlenden letzten ~5–10 %** in **6 präzise CAP-Arbeitspakete (`CAP-A` bis `CAP-F`)**, damit der Schwarm sie geordnet, untereinander kommunizierend, mit echten Dataflow-Tests und ohne weitere Plan-Schleifen zu **100 % fertigstellt**.
>
> **Bestätigte Ziel-Parameter:**
> - **Endgültige 4-Knoten-Topologie (Frankfurt `< 1 ms` Dual-GCP + LAN-Edge):**
>   1. **GCP Node 1 (`shadow-spot-control`, `34.179.193.198`, `europe-west3-a`, `project-6edb9a2f-24f9-4dec-a8c`, `12 vCPU / 110 GiB`, `/dev/shm 32 GiB`):** Primär-Ausführung (`shadow-rust-controller :9090`, **`10` Movy-Worker `nice 5` + volle Online-Public-gRPC/GraphQL-Hydrierung** ins freie `83 GiB` RAM, `PARALLAX :9002` Unpatched CP `341905794`, `:9005` **FREI**, kompakte `kuzu_db` + gesyncte `kuzu_cpg.db`/`kuzu_l2` + `DuckPGQ`, `:9101`).
>   2. **GCP Node 2 (`instance-20261210-151437`, `35.234.72.132` / `10.156.0.2`, `europe-west3-b`, `shadow1-517117`, `8 vCPU / 62 GiB`, Ubuntu `24.04.5 LTS`):** Vollständiger Ersatz der dealloziierten Azure-VM (`40.90.237.97`) — `Neo4j 5.26` (`:7474/:7687`), voller `DuckPGQ` BQ-Ersatz (`114` Views / `74.652` Zeilen), `Kùzu CPG` (`78.569 AstNodes`) + `Kùzu L2` (`W1..W10`), `Revela`, `Skry -r rules`, `Knowdit`, `MoveScanner`, `sui` CLI, `sui-prover` + `Boogie 3.5.8`, `Z3 4.15` + `cvc5 1.4.2`, isolierter **Patched-Control-Fork `:9006`** (`D_patched != D_unpatched`), `:9101`.
>   3. **Jetson Orin (`or@192.168.178.36`, CUDA `13.2`):** Asynchroner 5m-GPU 8-Op-Leontief Co-Prozessor (`MRR=0,9870`), Push über Laptop-Brücke an beide GCP-VMs.
>   4. **Ubuntu LAN-PC (`ff@192.168.178.41`):** Entkoppelter optionaler Offline-Heavy-Prover / Neo4j-UI-Spiegel (keine Cloud-Hot-Path-Abhängigkeit).
> - **Schutzgesetze:** `F-27` (`28` gebundene lokale Crates + `pub mod monitor;`), `F-28` (`0` DB-Resets, `0` `swarm(action="kill")`, `0` Löschungen historischer Zeilen in Master-/Plan-Dateien), `E1 != E2 != E3`, `0` Mainnet-Transaktionen.

---

## 1. Goal Description: Was bereits 100 % FERTIG ist (`0` Redo!) vs. exaktes Rest-Delta

| Bereich | Bereits FERTIG & verifiziert (`NICHT wiederholen!`) | Exaktes Rest-Delta (nur das wird noch erledigt!) |
|---|---|---|
| **Code & CI (`v21.0`)** | Commit `9ac2be2e` (`62` Dateien): Entkoppeltes `E2_tech` vs. `E3_econ`, MoveVM `SUCCESS`-Fix, CAP34 3-Zeiten, HDC POPCNT, `ipc_framework_observations` `STRICT`, Native DuckPGQ BQ-Loader (`114` Views / `74.652` Zeilen), `verify_e2_ptb` `:9002`/`:9006`, GitHub `SUCCESS`, GitLab `6/6`, SonarQube `Passed`, CodeRabbit `0` Critical. | Nur 2 kleine Runtime-Fixes in `rust_controller`: (1) BQ-`404`-Stream sauber abschaltbar, (2) Movy Concolic `exit=101` Seed-Schema + doppeltes `--graphql`-Flag fixen (+ Regressionstest). |
| **GCP Node 1 (`34.179.193.198`)** | `shadow-rust-controller` läuft auf `9ac2be2e` (`SHA 87091f14`), `shadow-movy-orchestrator` auf `9ac2be2e` (`PID 2327884`), `shadow_pgq.duckdb` (`114` Views / `74.652` Zeilen) geladen, `:9002` & `:9101` aktiv, Forensik-Backup aller Funde in [gcp_findings_value_audit_20261210.json](file:///C:/Users/User/.gemini/antigravity/brain/c2a3ff31-02e6-4333-8719-e1677f155f1a/scratch/gcp_findings_value_audit_20261210.json) (`0` echte Mainnet-Zero-Days gefährdet). | (1) `kuzu_cpg.db` (`78.569 AstNodes`) & `kuzu_l2` von Node 2 syncen (`cpg_ast_facts > 0`), (2) `117 GiB` `kuzu_db` verlustfrei kompaktieren (`F-28`), (3) `:9005` freigeben, (4) Movy von `6` auf **`10` Worker (`nice 5`) + volle Online-Hydrierung** umstellen, (5) BQ-`404`/Concolic-Fix ausrollen, (6) frisches Jetson-Receipt pushen. |
| **GCP Node 2 (`35.234.72.132`)** | Repo `9ac2be2e`, `.venv`, `move.so`, Binaries `shadow-rust-controller`, `sui-fork-real`, `sui-prover`, `boogie`, `cvc5`, `z3`, `movy`, `revela`, `shadow-shm-hydrate.sh` installiert; `kuzu_cpg.db` (`159 MB`) mit **`78.569 AstNodes`, `19.063 CpgNodes`, `62.583 CfgBlocks`, `325.609` Kanten** + `kuzu_cpg_projection.arrow` (`8,3 MB`) fertig gebaut! | (1) OpenJDK 21 + **Neo4j 5.26** (`:7474/:7687`), (2) `skry -r rules`, `knowdit`, `move-scanner`, `sui` CLI, (3) `checkpoint_full` (`1,8 GB`), `33` `move_targets/`, `24/24` Stores, voller `74.652`-Zeilen-DuckPGQ+Neo4j-Import, `kuzu_l2_db` (`W1..W10`), (4) Systemd-Services (`neo4j`, `:9006` Patched-Fork, `:9101`, Formal-Worker, SHM-Hydrate), (5) `< 1 ms` Tunnel zu Node 1! |
| **Doku, AST, Mermaids & Globale Rules/Skills** | `docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md` hat `§9–§10` (`3` Mermaids), `config/environments.json` & `config/gcp-targets.json` haben lokalen `#81`-Eintrag für Node 2, `monitor.rs` & `shadow_overwatch_status.py` lokal angepasst (`#83`). | (1) `38` ungenutzte globale Skills nach `skills_disabled/` verschieben + `~/.gemini/GEMINI.md` Routing aktualisieren, (2) `WORKTREE_AST_AND_WIRING_INDEX.json` & `00-MASTER-INDEX.json` neu bauen, (3) alle restlichen veralteten Docs/Mermaids/READMEs/JSONs (`AGENTS.md`, `GEMINI.md`, `README.md`, Blueprint `§9.1`, Master-Plan Addendum, `CAP41/42`, `STAGE-20/21`, `config/frameworks.json`, `coordination.json`, `progress.json`, `00-PROGRESS.md`, `00-EDITOR-HANDOFF.md`, `00-NAVIGATION-HUB.md`, `SWARM_AND_ARCHITECTURE_CAPSULE.json`, `members/*.json`) auf Stand `v22.1` synchronisieren & committen. |

---

## 2. User Review Required & Globale Rules-/Skills-Bereinigung

> [!IMPORTANT]
> **1. Globale Rules- & Skills-Bereinigung (reversibel, `0` Datenverlust):**
> - **[`C:\Users\User\.gemini\GEMINI.md`](file:///C:/Users/User/.gemini/GEMINI.md#L15-L18):** Nur der SHADOW-Routing-Block (`L16–L18`) wird von `Kap. 1–38 / CAP32–38 / STAGE-1..17` auf `Kap. 1–43 / CAP32–42 / STAGE-1..21` + Dual-GCP aktualisiert. Die 10 allgemeinen Arbeitsregeln und das SonarQube-Secrets-Protokoll bleiben unangetastet.
> - **Globale Skills (`C:\Users\User\.agents\skills\` → `C:\Users\User\.agents\skills_disabled\`):**
>   - **Verschieben (`38` Skills):** Alle `28` Azure-/AKS-/Entra-/Foundry-/AppService-Skills (`airunway-aks-setup`, `appinsights-instrumentation`, `azure-*`, `discover-azure-skills`, `entra-*`, `microsoft-foundry`, `python-appservice-deploy`), alle `7` `google-agents-cli-*`-Skills sowie die `3` globalen Duplikate (`shadow-evidence-reviewer`, `shadow-framework-engineer`, `shadow-indexer` — existieren bereits maßgeblich in `Shadow1/.agents/skills/`).
>   - **Global AKTIV bleiben (`8` Skills):** `thinking-frameworks`, `memory-never-forget`, `self-improving-agent`, `skill-vetter`, `shadow-coordinator`, `shadow-gcp-operator`, `shadow-knowledge-engineer`, `shadow-azure-devops`.
>   - **Workspace AKTIV bleiben (`11` Skills in `Shadow1/.agents/skills/`):** Alle `11` SHADOW-Fachskills (werden auf Dual-GCP v22.1 abgeglichen).

> [!WARNING]
> **2. Workspace-Hygiene & Server-Restart-Hinweis:**
> - Untracked `staging_binaries/`, `6` Ad-hoc-Diagnoseskripte (`scripts/ops/inspect_*.py`, `deep_gcp_diagnosis.py`) und das Duplikat `DISSERTATION_MATH_MODELS_AND_SMT_RACING_BIBLE - Kopie.md` werden sauber nach Scratch verschoben bzw. entfernt (`gitops_guard`- & SonarQube-Hygiene).
> - Nach dem jüngsten Server-Restart stehen alle 11 Schwarm-Worker im Status `stopped` (nicht gekillt, voller Verlauf erhalten!) — mit Klick auf **Proceed** wecken wir gezielt nur die benötigten aktiven Leiter (`@azure-deploy-sync`, `@graph-leiter`, `@rust-leiter`, `@flash-fw-deps-check`, `@math-leiter`, `@egm-verifier`) mit den exakten CAP-Paketen unten!

---

## 3. Vollständige Architektur- & Dataflow-Mermaids (Syntax-geprüft, `0` HTML-Tags)

### 3.1 Endgültige Dual-GCP Frankfurt Cluster-Topologie (`< 1 ms`) + Edge-Knoten
```mermaid
flowchart TD
    subgraph NODE1["GCP Node 1: shadow-spot-control (34.179.193.198, europe-west3-a, 12 vCPU / 110 GiB)"]
        N1_MOVY["10x Movy v0.0.4 Worker (nice 5, 30-45 GiB Deep Online env.bin)"]
        N1_CTRL["shadow-rust-controller v22 (:9090, UCB1, 4D MAP-Elites, HDC POPCNT)"]
        N1_FORK["PARALLAX Unpatched Fork (:9002, CP 341905794) | :9005 FREI"]
        N1_SHM["Lock-freier SHM-IPC Bus (/dev/shm/shadow_ipc, 32 GiB)"]
        N1_DB["Kompakte kuzu_db (<5 GiB) + synced kuzu_cpg.db (78.5k AstNodes) + DuckPGQ 114 Views"]
        N1_PROM["Prometheus Exporter (:9101)"]
        N1_CTRL --> N1_SHM
        N1_SHM --> N1_MOVY
        N1_CTRL --> N1_FORK
        N1_CTRL --> N1_DB
        N1_CTRL --> N1_PROM
    end

    subgraph NODE2["GCP Node 2: instance-20261210-151437 (35.234.72.132 / 10.156.0.2, europe-west3-b, 8 vCPU / 62 GiB)"]
        N2_NEO["Neo4j 5.26 Dual-Graph (:7474 / :7687, 10 GiB RAM)"]
        N2_CPG["Kuzu CPG (move.so 78.5k AstNodes) + Kuzu L2 (W1..W10) + DuckPGQ 114 Views"]
        N2_FORMAL["Asymptotic sui-prover + Boogie 3.5.8 + Z3 4.15 + cvc5 1.4.2"]
        N2_STATIC["Revela Decompiler + Skry Datalog (-r rules) + Knowdit + MoveScanner + sui CLI"]
        N2_PATCH["PARALLAX Patched-Control Fork (:9006, D_patched != D_unpatched)"]
        N2_PROM["Prometheus Exporter (:9101)"]
        N2_STATIC --> N2_CPG
        N2_CPG --> N2_NEO
        N2_FORMAL --> N2_PATCH
    end

    subgraph SUI_PUB["Oeffentliche Sui Mainnet Read-Only Quellen (HTTPS 200)"]
        PUB_RPC["fullnode.mainnet.sui.io & graphql.mainnet.sui.io/graphql"]
        PUB_PYTH["Echte 149B Pyth PriceInfoObjects & 42 Protokoll-Pakete"]
    end

    subgraph EDGE["Lokale LAN- & Steuerknoten (entkoppelt vom Cloud-Hot-Path)"]
        LAPTOP["Laptop Bridge (Shadow1 Git, Antigravity Swarm, Sync)"]
        JETSON["Jetson Orin (or@192.168.178.36, 8-Op GPU Leontief 5m Timer)"]
        PC["Ubuntu LAN-PC (ff@192.168.178.41, optionales Offline-Backup)"]
        AZ_ARCH["Azure 40.90.237.97 (DEALLOCATED / Archiv) + Offline Cosmos/Foundry IQ"]
    end

    PUB_RPC -->|Tiefe Online-Hydrierung in env.bin| N1_MOVY
    PUB_PYTH -->|149B Pyth BCS Objekte| N1_MOVY
    N1_CTRL <-->|Frankfurt Inter-VM Tunnel: :9006 Patched Control & :7687 Neo4j| N2_PATCH
    N2_CPG -->|Atomare CPG/L2/Revela Sync-Bundles| N1_DB
    N2_FORMAL -->|Grounded SMT2 & sui-prover E2-Zeugen| N1_SHM
    LAPTOP <-->|IAP SSH / Release Sync| NODE1
    LAPTOP <-->|SSH / Release Sync| NODE2
    JETSON -->|SHA-256 Leontief Receipts via Laptop Bridge| LAPTOP
```

### 3.2 Online-Hydrierung, 10x Movy-Fuzzing & Dual-Fork-Verifikation (`:9002` vs. `:9006`)
```mermaid
flowchart LR
    GQL["Public Sui Mainnet gRPC & GraphQL"] -->|16-Hop Linkage + Dynamic Fields + 149B Pyth| HYDRATE["Offline RAM Snapshot (env.bin, 30-45 GiB Budget)"]
    HYDRATE -->|Zero-Network-Wait Fuzzing| MOVY10["10x Movy Worker auf Node 1 (nice 5)"]
    MOVY10 -->|Kandidaten-PTBs & SMT-Ziele| GATEA["Gate A: Anti-FP & Utility-Filter (filtert u64_to_string / as u128)"]
    GATEA -->|Echte Invarianten-Kandidaten| NODE2F["Node 2: Z3+cvc5 Racer & sui-prover/Boogie"]
    NODE2F -->|Simulation Unpatched| F9002["Node 1 :9002 (CP 341905794 Unpatched)"]
    NODE2F -->|Simulation Patched| F9006["Node 2 :9006 (Patched Overlay)"]
    F9002 -->|D_unpatched| VERDICT["Gate C/D: E2_TECHNICAL (ohne 100-USD-Zwang) oder E3_ECONOMIC (> 100 USD)"]
    F9006 -->|D_patched != D_unpatched| VERDICT
    VERDICT -->|UCB1 + Sophia + Cognee + Kuzu + Neo4j + Atlas t+1| MOVY10
```

### 3.3 Schwarm-Zusammenarbeit, Peer-Handoffs & Pflicht-Qualitäts-Gates
```mermaid
flowchart TD
    COORD["@coordinator (Plan, Disjunkte Claims, Zentral-SSOT & Release)"]
    CAPA["CAP-A: @azure-deploy-sync (Global Rules/Skills, Docs, Mermaids, JSONs)"]
    CAPB["CAP-B: @graph-leiter + @math-leiter (AST-Index, Neo4j 5.26, DuckPGQ, Kuzu L2/Compact, Leontief/Atlas)"]
    CAPC["CAP-C: @flash-fw-deps-check (Node 2 :9006/Skry/Knowdit + Node 1 10W Online Movy & :9005 frei)"]
    CAPD["CAP-D: @rust-leiter (Controller BQ-404 & Concolic exit=101 Fix, Build, Deploy, Neo4j/:9006 Client)"]
    EGM["CAP-F: @egm-verifier (Unabhaengige Gate A-D, 9-Glieder-Dataflow, SonarQube, CodeRabbit, CI)"]

    COORD -->|Wave 0 SSOT Claims| CAPA
    COORD -->|Wave 0 AST + Graph Claims| CAPB
    CAPA -->|#seq SSOT Ready| CAPC
    CAPB -->|#seq Neo4j + CPG/L2 Ready| CAPD
    CAPC <-->|Peer-Abgleich :9002/:9006 & env.bin| CAPD
    CAPA -->|[file-sync] + json.tool| COORD
    CAPB -->|[file-sync] + Cypher/DuckDB Proof| COORD
    CAPC -->|[file-sync] + Live VM Probe| COORD
    CAPD -->|[file-sync] + cargo test + SHA-256| COORD
    COORD -->|Gate-Abnahme| EGM
    EGM -->|SonarQube + CodeRabbit + GitHub CI + GitLab CI GREEN| COORD
```

---

## 4. Proposed Changes — Die 6 verbindlichen CAP-Arbeitspakete (`CAP-A` bis `CAP-F`)

> **Verbindliche Regel für JEDEN Worker im Schwarm:**
> 1. **Direkt untereinander kommunizieren:** Nutze `@<peer>` + `#seq` (z. B. `@rust-leiter`, `@graph-leiter`, `@flash-fw-deps-check`, `@azure-deploy-sync`, `@math-leiter`, `@egm-verifier`) — **niemals `@all`**, **niemals `swarm(action="kill")` (`F-28`)**.
> 2. **Sofortige Rückmeldung an `@coordinator`:** Nach jeder abgeschlossenen Teilaufgabe Pflichtzeile: `[file-sync] files=[...] | dataflow_proof=<Producer->Transport->Consumer> | tests=<PASS/FAIL> | errors_in_logs=<0>`.
> 3. **Kein `[done]` ohne Beweis:** Jede Funktion muss **live auf der Ziel-VM aktiviert** und ihr realer **Dataflow + Log** gegengeprüft sein — lokale Unit-Tests allein genügen nicht!

---

### `CAP-A` — Globale Rules/Skills, READMEs, Mermaids & Governance-SSOT (Wave 0 — ZUERST!)
**Owner:** `@azure-deploy-sync` · **Prüfer:** `@egm-verifier` · **Disjunkte Claims:** Global Rules/Skills + Markdown/README/Status-Dateien

#### [MODIFY] Globale & Workspace-Regeln
- [`C:\Users\User\.gemini\GEMINI.md`](file:///C:/Users/User/.gemini/GEMINI.md): `L16–L18` auf `Kap. 1–43`, `CAP32–CAP42`, `STAGE-1..21`, Dual-GCP aktualisieren.
- `C:\Users\User\.agents\skills\` → `C:\Users\User\.agents\skills_disabled\`: Exakt die `38` gelisteten Azure-/ADK-/Duplikat-Skills verschieben; verbleibende `8` globale + `11` Workspace-Skills (`Shadow1/.agents/skills/*`) auf Dual-GCP v22.1 abgleichen.
- [`.agents/skills.json`](file:///C:/Users/User/Desktop/Shadow1/.agents/skills.json): Live-BigQuery-Includes bereinigen, `neo4j-cypher-skill` + `neo4j-driver-python-skill` behalten.
- [`AGENTS.md`](file:///C:/Users/User/Desktop/Shadow1/AGENTS.md) & [`GEMINI.md`](file:///C:/Users/User/Desktop/Shadow1/GEMINI.md): Aktualisierung auf `v22.1 / PKG-105+`, Dual-GCP Frankfurt (`shadow-spot-control` + `instance-20261210-151437`), Pflicht-`[file-sync]`- & SonarQube/CI-Protokoll.

#### [MODIFY] Blueprint, Master-Plan, Pläne, READMEs & Status-JSONs
- [`docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md`](file:///C:/Users/User/Desktop/Shadow1/docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md): `§1.1` (`Ubuntu 24.04.5 LTS`), `§8`, **Mermaid `§9.1` (`L166`)**, `§9.2` & `§10.1` auf Dual-GCP umstellen.
- [`docs/00-MASTER-ARCHITECTURE-PLAN.md`](file:///C:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md) (**append-only, alle `4.661` Bestandszeilen unberührt!**): `v22.1 Dual-GCP`-Addendum + Mermaid anhängen → `scripts/ops/build_lossless_master_router.py` → [`docs/00-MASTER-INDEX.json`](file:///C:/Users/User/Desktop/Shadow1/docs/00-MASTER-INDEX.json).
- [`implementation_plan.md`](file:///C:/Users/User/Desktop/Shadow1/implementation_plan.md) (**append-only**): `Kapitel 43` + Mermaid anhängen.
- [`docs/plans/sections/CAP41_*.md`](file:///C:/Users/User/Desktop/Shadow1/docs/plans/sections/CAP41_PKG96_102_BIGQUERY_AI_17PROTOCOLS_MOVY_REVELA_GCP_FULL.md), **[NEW]** `docs/plans/sections/CAP42_DUAL_GCP_ONLINE_MOVY_FULL_LIVE_ACTIVATION.md`, [`docs/plans/sections/README.md`](file:///C:/Users/User/Desktop/Shadow1/docs/plans/sections/README.md), [`docs/plans/stages/STAGE-20-*.md`](file:///C:/Users/User/Desktop/Shadow1/docs/plans/stages/STAGE-20-PKG-96-102-AI-BIGQUERY-MOVY-GCP.md), **[NEW]** `docs/plans/stages/STAGE-21-PKG-105-114-dual-gcp-full-activation-and-ssot.md`, [`docs/plans/stages/README.md`](file:///C:/Users/User/Desktop/Shadow1/docs/plans/stages/README.md).
- [`README.md`](file:///C:/Users/User/Desktop/Shadow1/README.md), [`docs/plans/antigravity-20261124/README.md`](file:///C:/Users/User/Desktop/Shadow1/docs/plans/antigravity-20261124/README.md), [`docs/wiki/00-SHADOW-Architecture-and-Swarm-Wiki.md`](file:///C:/Users/User/Desktop/Shadow1/docs/wiki/00-SHADOW-Architecture-and-Swarm-Wiki.md), [`terraform/README.md`](file:///C:/Users/User/Desktop/Shadow1/terraform/README.md).
- JSONs (alle via `python -m json.tool` geprüft): `config/{environments,gcp-targets,azure-targets,frameworks,knowledge-projections}.json`, `docs/{coordination,progress}.json`, `docs/00-{PROGRESS,EDITOR-HANDOFF,NAVIGATION-HUB}.md`, `docs/memory/{CAPABILITY_TRACE_INDEX,COMPONENT_AND_PIPELINE_LEDGER,SWARM_AND_ARCHITECTURE_CAPSULE,SWARM_WORKER_COMPACT_CAPSULES,SWARM_MEMBER_DOSSIER_AND_ACCESS_MAP}.json`, `docs/memory/members/*.json`.
- Hygiene: `staging_binaries/`, `scripts/ops/inspect_*.py`, `deep_gcp_diagnosis.py` nach Scratch archivieren; **[DELETE]** `docs/plans/antigravity-20261124/DISSERTATION_MATH_MODELS_AND_SMT_RACING_BIBLE - Kopie.md`.

---

### `CAP-B` — AST-Index, Node-2 Neo4j 5.26 + DuckPGQ + Kùzu L2/CPG, Node-1 `kuzu_db` Kompaktierung & Leontief/Atlas/Jetson-Parity
**Owner:** `@graph-leiter` (Graphen & AST) + `@math-leiter` (Leontief, 4-Maps, Atlas, Jetson) · **Handoff an:** `@rust-leiter` & `@flash-fw-deps-check`

1. **Worktree-AST-Index neu bauen:** `python scripts/indexing/build_worktree_ast_and_wiring_index.py` → [`docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json`](file:///C:/Users/User/Desktop/Shadow1/docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json) auf aktuellem `HEAD` inkl. Ports `:9002`/`:9006` (`:9005` frei) & allen Rust/Python/`sui_audit_workflow`/`edge_memory`/`research/quality_atlas`/Movy/`sui-prover` Symbolen.
2. **Auf GCP Node 2 (`instance-20261210-151437`):**
   - OpenJDK 21 + **Neo4j 5.26** (`:7474/:7687`, `10 GiB` Heap+Pagecache) als `neo4j.service` installieren & live starten.
   - `114` Offline-BQ-Seed-Dateien & `33` `move_targets/` bereitstellen; `load_native_bq_offline_tables_into_duckpgq_and_neo4j()` gegen **live Neo4j 5.26 + `shadow_pgq.duckdb`** ausführen → Beweis: `114/114` Views (`74.652` Zeilen) + `373.740` Eval-Raum + Cypher `MATCH (n) RETURN count(n) > 0`!
   - `Revela` Batch-Dekompilierung + `Skry -r rules` (nach Handoff von `CAP-C`) → reales `kuzu_l2_db` & `kuzu_l2_w1_w10.arrow` erzeugen (`W1..W10` Fakten > 0!).
3. **Auf GCP Node 1 (`shadow-spot-control`):**
   - **Verlustfreie Kompaktierung der `117 GiB` `kuzu_db` (`F-28`):** Vollständiger Tabellen-Export (`167k` Cognee, `796` MissionTriplet, `101` DomainPattern) → Import in `kuzu_db.compact` → exakte Zeilen-/Hash-Parität → atomarer Tausch + Backup → `/srv/shadow` sinkt von `80 %` auf `< 35 %`!
   - **Atomarer Sync von Node 2 -> Node 1:** `kuzu_cpg.db` (`78.569 AstNodes`), `kuzu_cpg_projection.arrow`, `kuzu_l2_w1_w10.arrow` auf Node 1 übernehmen + Exporter `shadow_kuzu_cfg_nodes` gegen echte Kùzu-CPG-Quelle prüfen → **Beweis: `cpg_ast_facts > 0`, `kuzu_w_hints > 0`, `shadow_kuzu_cfg_nodes > 0`**!
4. **Leontief, 4-Maps, Quality Atlas & Jetson (`@math-leiter`):**
   - Schema- & Dataflow-Parität über `data/memory/leontief_atlas_priors.{json,sbf}`, `research/quality_atlas/{atlas,release_learning,effort_leontief,evidence_cube}.py`, `src/sui_audit_workflow/{nonlinear_graph_engine,cartography_and_4maps,anti_fp_gate,adk_canonical_pipeline}.py` verifizieren (`ingest_controller_feedback()` live getestet!).
   - Frisches `2026-12-10` 8-Op-GPU-Receipt von **Jetson (`or@192.168.178.36`)** über `scripts/ops/sync_jetson_leontief_cross_node.py` an **Node 1 UND Node 2** pushen → Live-Beweis `[JetsonLeontiefReceipt]` & `[JetsonReceiptConsumed]`! LAN-PC (`192.168.178.41`) Read-Only Status bestätigen.

---

### `CAP-C` — Node 2 Fehlende Tools/Services/`:9006` Patched-Fork + Node 1 `10` Movy-Worker (`nice 5`) & Tiefe Online-Hydrierung
**Owner:** `@flash-fw-deps-check` · **Partner:** `@azure-deploy-sync` (Systemd/Tunnel) & `@rust-leiter`

1. **Auf GCP Node 2 (`instance-20261210-151437` — Standalone-Betrieb ZUERST!):**
   - Fehlende Binaries mit SHA-256-Parität bereitstellen: **`skry`** (inkl. `-r <rules_dir>` Wrapper!), **`knowdit`**, **`move-scanner`**, **`sui` CLI**.
   - `checkpoint_full` (`1,8 GB`) + `24/24` Checkpoint-Stores (`STORE_MANIFEST.json` SHA-256) transferieren & prüfen.
   - Systemd-Services einrichten, aktivieren & isoliert testen:
     - `shadow-shm-hydrate.service` (`RemoveIPC=no`, `/dev/shm/shadow_ipc`)
     - `shadow-sui-fork-9006.service` (isolierter **Patched-Control-Fork** `D_patched != D_unpatched` via `stage_patched_control_package.py` + `LedgerService/GetObject` & `SimulateTransaction` Probe!)
     - `shadow-prometheus-exporter.service` (`:9101` HTTP-200, `0` NaN/Inf)
     - `shadow-formal-worker.service` (`sui-prover` + `Boogie 3.5.8` + `Z3 4.15` + `cvc5 1.4.2` + Live-Einzellauf auf echtem Target!)
2. **Auf GCP Node 1 (`shadow-spot-control`, `12 vCPU / 110 GiB` — erst nach Node-2-Standalone-OK!):**
   - `:9005` sauber freigeben (`shadow-parallax-fork-9005.service` stoppen/deaktivieren; `:9002` bleibt dedizierter PARALLAX Unpatched CP `341905794`).
   - Drop-In `zzzz-v22-10w-nice5-online.conf` aktivieren: **`SHADOW_MAX_MOVY_WORKERS=10`, `SHADOW_MOVY_WORKER_NICE=5`**, volle öffentliche Sui gRPC/GraphQL-Hydrierung (`https://fullnode.mainnet.sui.io` + `https://graphql.mainnet.sui.io/graphql` + echte 149B Pyth-Objekte -> tiefes RAM-`env.bin` im freien `83 GiB` RAM statt `9,2 MB` Stub!).
   - **Dataflow-Beweis:** `ps aux` zeigt exakt `10` Movy-Worker bei `nice 5`, `ss -tlnp` bestätigt `:9005` FREI & `:9002` LISTEN, Load stabil bei `~9–11` (2 Kerne Headroom für Controller/`:9002`), `0` GraphQL-Schema-Fehler im Log, tiefe echte Protokoll-Objekte in `env.bin` geladen!

---

### `CAP-D` — Rust Controller Live-Bugfixes, Build/Deploy & Frankfurt Dual-GCP Cluster-Kopplung (`< 1 ms`)
**Owner:** `@rust-leiter` + `@azure-deploy-sync` · **Disjunkte Claims:** `rust_controller/src/*`, `rust_controller/tests/*`, Inter-VM-Tunnel

#### [MODIFY] [`rust_controller/src/main.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/main.rs), [`rust_controller/src/vm_execution_bridge.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/vm_execution_bridge.rs), [`rust_controller/src/framework_adapters.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/framework_adapters.rs), [`rust_controller/src/monitor.rs`](file:///C:/Users/User/Desktop/Shadow1/rust_controller/src/monitor.rs)
1. **BigQuery `404 NOT_FOUND`-Spam abstellen:** Clean Guard (`--disable-bq` / `SHADOW_DISABLE_BQ_STREAM=1`), sodass der Controller im Dual-GCP-Betrieb ausschließlich den lokalen DuckPGQ+Neo4j-BQ-Ersatz nutzt (`0` BQ-`404` in `journalctl`!).
2. **Movy Concolic `exit=101` & doppeltes `--graphql`-Flag beheben:** Seed-Command-Schema konform zu `crates/movy/src/main.rs:25` (`Call`/`TransferObjects`/`SplitCoins`) serialisieren und nie gleichzeitig `--graphql` + `--graphql-deployment` mit lokalem `--rpc` übergeben; Regressionstest in `rust_controller/tests/v21_e2_tech_and_loop_regressions.rs` ergänzen!
3. **Release-Build & Canary-Deploy auf Node 1 & Node 2:** Mit Backup `/usr/local/bin/shadow-rust-controller.bak_pre_v22`, Rollback-Pfad und `SHA-256(/proc/$PID/exe) == SHA-256(/usr/local/bin/shadow-rust-controller)` verifizieren.
4. **Frankfurt Inter-VM-Tunnel (`Node 1 <-> Node 2`):**
   - Systemd SSH-Tunnel-Unit / eingeschränkte Firewall zwischen `34.179.193.198` und `35.234.72.132`:
     - Node 1 `SHADOW_PATCHED_FORK_URL` → Node 2 **`:9006`**
     - Node 1 `NEO4J_URI` → Node 2 **`:7687`** (Controller ohne `--disable-neo4j`!)
     - Periodischer atomarer Sync von Node-2-`kuzu_cpg.db`/`kuzu_l2_w1_w10.arrow`/`solver_witnesses.json` nach Node 1 `/dev/shm/shadow_ipc/`.

---

### `CAP-E` — End-to-End 9-Glieder-Dataflow-Probe (alle 8 Frameworks + alle 6 Graphen + Leontief + Dual-Fork)
**Owner:** `@rust-leiter` + `@graph-leiter` + `@flash-fw-deps-check` + `@math-leiter` (gemeinsame Integration)

Verifizierter Live-Durchlauf über alle 9 Glieder auf dem gekoppelten Frankfurt Dual-GCP-Cluster:
1. **Quelle:** Public Sui gRPC/GraphQL + 149B Pyth (`12` Feeds) + `42` Pakete / `22` Shared Objects + `114` DuckPGQ/Neo4j-Views.
2. **Caller & Eingabe:** `shadow-rust-controller` (`v22`) + `10` Online-Movy-Worker (`nice 5`) + Node-2 Formal/Static Worker (`Revela`, `Skry -r rules`, `Knowdit`, `MoveScanner`, `sui-prover`/Boogie, `Z3/cvc5`).
3. **Ausgabe & IPC:** Atomares `/dev/shm/shadow_ipc/` (`0` JSON-Hot-Loop-Blocker, `HDC POPCNT`, `ipc_framework_observations` `STRICT`), `cpg_ast_facts > 0`, `kuzu_w_hints > 0`, frisches Jetson-Receipt.
4. **Gate A → B → D → C:** Echter Differential-Test `D_unpatched (:9002)` vs. `D_patched (:9006)` → **`patched_control != NOT_RUN`**, strikte Trennung `E1 != E2_TECHNICAL != E3_ECONOMIC`, `0` BQ-`404`, `0` Concolic-`exit=101`, `0` NaN/Inf.

---

### `CAP-F` — Unabhängige Gesamtabnahme, SonarQube, CodeRabbit, GitHub CI, GitLab CI & Final-Sync
**Owner:** `@egm-verifier` + `@coordinator`

1. **Lokale & Remote-Test-Suites:** `cargo test --workspace`, `rust_controller` Regressionen, exakte GitHub-CI- & GitLab-CI-`pytest`-Suites, `python -m json.tool` auf jede geänderte JSON.
2. **Schutzgesetze & Overwatch:** `gitops_guard.py check-protection` (`ok: true`, `28` Crates + `monitor`), `shadow_overwatch_status.py --offline-ci` & `--live`.
3. **Qualitäts-Gates:**
   - **SonarQube (`SHADOWBASAR_Shadow1`):** `sonar analyze secrets` (`0` Secrets) + Quality Gate `Passed`.
   - **CodeRabbit CLI:** `0` Critical / Major auf allen geänderten Dateien.
   - **Git Push & Live-Pipeline-Verifikation:** `origin` (**GitHub Actions `SUCCESS`**) + `gitlab` (**GitLab CI `6/6` `SUCCESS`**).
4. **Final-Sync:** Abschließender Lauf von `WORKTREE_AST_AND_WIRING_INDEX.json` & `SWARM_AND_ARCHITECTURE_CAPSULE.json` auf dem finalen Commit + vollständiges Update von [walkthrough.md](file:///C:/Users/User/.gemini/antigravity/brain/c2a3ff31-02e6-4333-8719-e1677f155f1a/walkthrough.md).

---

## 5. Verification Plan

### Automated Tests
```powershell
# 1. Rust Workspace + Controller Regressionen (inkl. v22 Concolic/GraphQL/Topology)
cargo test --workspace
cargo test --manifest-path rust_controller/Cargo.toml --test v21_e2_tech_and_loop_regressions
cargo test --manifest-path rust_controller/Cargo.toml --lib test_master_topology_validation

# 2. Python CI- & Gate-Suites
C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe -m pytest tests/test_v21_*.py tests/test_egm_verifier_gates_and_evidence.py tests/test_movy_l0_l9_kuzu_queries.py tests/test_pkg78_8op_proactive_leontief.py -q

# 3. Schutzgesetze, Overwatch & Secrets
C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe scripts/release/gitops_guard.py check-protection
C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe scripts/ops/shadow_overwatch_status.py --offline-ci
```

### Manual & Live VM Verification
1. **Node 2 (`35.234.72.132`) Standalone:** `systemctl is-active neo4j shadow-sui-fork-9006 shadow-prometheus-exporter shadow-formal-worker shadow-shm-hydrate`, `ss -tlnp` (`:7474/:7687/:9006/:9101`), Cypher-Readback Neo4j + `kuzu_cpg.db` (`78.569+ AstNodes`), DuckPGQ `114` Views (`74.652` Zeilen), `Skry -r rules` + `Revela` + `sui-prover` Probe.
2. **Node 1 (`34.179.193.198`) Live-Betrieb:** `10` Movy-Worker bei `nice 5`, tiefer Online-`env.bin`-Snapshot, `:9005` frei, `df -h /srv/shadow < 35 %`, `journalctl -u shadow-rust-controller` zeigt `cpg_ast_facts > 0`, `kuzu_w_hints > 0`, `0` BQ-`404`, `0` Concolic-`exit=101`, frisches `[JetsonLeontiefReceipt]` (`2026-12-10`), und erfolgreicher Dual-Fork-Vergleich `:9002` vs. Node-2 `:9006` (`patched_control != NOT_RUN`).
3. **CI / SonarQube / CodeRabbit:** GitHub Actions `SUCCESS`, GitLab `6/6` `SUCCESS`, SonarQube Quality Gate `Passed`, CodeRabbit `0` Critical.
