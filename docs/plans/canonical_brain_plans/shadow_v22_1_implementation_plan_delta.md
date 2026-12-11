# SHADOW v22.1 — Erweiterter Gesamtplan: Globale Rules-/Skills-Bereinigung, Single-Source-of-Truth-Synchronisation, Schwarm-Protokoll & 100 % Live-VM-Aktivierung (`PKG-105..114`)

> **Stand:** `2026-12-10` · **Methodik:** `/thinking-frameworks` (`Systems-Thinking` + `First-Principles` + `Premortem`) + `/swarm` + `/plan`
> **Branch:** `feat/movy-01-06-integration` (`HEAD = 9ac2be2e` + unveröffentlichte `#81/#83`-Edits)
> **Owner-Freigabe eingearbeitet:** Nach Auslagerung auf Node 2 (`instance-20261210-151437`) geht Node 1 (`shadow-spot-control`) auf **`10` Movy-Worker (`nice 5`) + volle öffentliche Online-Hydrierung** (`fullnode.mainnet.sui.io` + `graphql.mainnet.sui.io/graphql` + 149B Pyth -> tiefes RAM-`env.bin`).
> **Schutzgesetze:** `F-27` (`28` gebundene lokale Crates + `pub mod monitor;`), `F-28` (`0` DB-Resets, `0` `swarm(action="kill")`, `0` Löschungen historischer Zeilen in Master-/Plan-Dateien), `E1 != E2 != E3`, `0` Mainnet-Transaktionen.

---

## Goal Description

Über die letzten 48 Stunden wurden ~95 % der SHADOW-v21-Architektur im Git-Repository (`9ac2be2e`) und in lokalen Tests fertiggestellt — aber **drei strukturelle Systemfehler (Premortem-Befund)** haben verhindert, dass der gesamte 4-Knoten-Verbund fehlerfrei und vollständig live zusammenarbeitet:

1. **Veraltete globale Regeln, 38 unnötige globale Skills & divergente Doku/JSON/AST-Dateien:** Solange `~/.gemini/GEMINI.md` noch `Kapitel 1–38 / STAGE-1..17` vorgibt, `35` ungenutzte Azure-/ADK-Skills jeden Prompt belasten und `WORKTREE_AST_AND_WIRING_INDEX.json`, `00-MASTER-ARCHITECTURE-PLAN.md`, `AGENTS.md`, `GEMINI.md`, `README.md`, `config/frameworks.json`, `coordination.json` & `progress.json` noch Azure (`40.90.237.97`) bzw. `PKG-74..89` führen, orientieren sich Schwarm-Worker an veralteten Quellen.
2. **„95 % in Git, aber nicht live auf den VMs aktiviert & End-to-End getestet“:** Auf der neuen 8-vCPU-VM (`instance-20261210-151437`) fehlen noch Neo4j 5.26, `skry`/`knowdit`/`move-scanner`/`sui` CLI, `checkpoint_full`, `33` `move_targets/`, voller `74.652`-Zeilen-DuckPGQ-Import, `kuzu_l2_db` und sämtliche Systemd-Services (inkl. `:9006` Patched-Control-Fork & `:9101`). Auf 12-vCPU GCP Spot (`shadow-spot-control`) fehlen noch Sync der neuen `78.569`-AstNode-`kuzu_cpg.db` (`cpg_ast_facts > 0`), verlustfreie Kompaktierung der `117 GiB` `kuzu_db` (`80 %` Disk), Freigabe von `:9005`, tiefe Online-Hydrierung (`10` Worker `nice 5`), BQ-`404`-Abschaltung, Concolic-`exit=101`-Fix, Live-Anbindung an Node 2 (`:9006` + `:7687`) und der frische Jetson-Push.
3. **Fehlende Echtzeit-Rückmeldung an den Coordinator:** Jeder Schwarm-Worker muss künftig aktiv mit Peer-Workern kommunizieren (`@peer`, `#seq`, niemals `@all`), jede geänderte Datei/Funktion/Dataflow-Prüfung sofort an `@coordinator` melden und vor jedem `[done]` die echten Qualitäts-Gates (**SonarQube**, **CodeRabbit**, **GitHub CI**, **GitLab CI**, `gitops_guard`) nachweisen.

---

## User Review Required

> [!IMPORTANT]
> **1. Globale Rules- & Skills-Bereinigung (außerhalb des Projekt-Repos — erfordert deine ausdrückliche Freigabe über „Proceed“):**
> Im globalen Ordner `C:\Users\User\.agents\skills\` liegen aktuell **`46` Skills**, darunter **alle `28` Azure-Skills** (die im Workspace bereits in `.agents/skills_disabled/` deaktiviert wurden!), **`7` ungenutzte `google-agents-cli-*`-Skills** und **`3` Duplikate** (`shadow-evidence-reviewer`, `shadow-framework-engineer`, `shadow-indexer`), die bereits im Workspace `Shadow1/.agents/skills/` liegen.
> - **Vorschlag (verlustfrei & reversibel):** Diese **`38` ungenutzten/doppelten globalen Skills** werden **nicht hart gelöscht**, sondern sauber nach `C:\Users\User\.agents\skills_disabled\` verschoben (sofort 0 Kontext-Ballast für alle Agenten, bei Bedarf in 1 Sekunde wiederherstellbar!).
> - **Global AKTIV bleiben nur `8` schlanke Kern-Skills:** `thinking-frameworks`, `memory-never-forget`, `self-improving-agent`, `skill-vetter`, `shadow-coordinator`, `shadow-gcp-operator`, `shadow-knowledge-engineer`, `shadow-azure-devops` *(optional auch deaktivierbar, falls Azure DevOps aktuell nicht genutzt wird — standardmäßig behalten wir ihn für DevOps-CI/Wiki)*.
> - **Globale Regeldatei [`C:\Users\User\.gemini\GEMINI.md`](file:///C:/Users/User/.gemini/GEMINI.md):** Die 10 allgemeinen Arbeitsregeln und das SonarQube-Secrets-Protokoll bleiben **100 % unverändert**; nur der SHADOW-Routing-Block (`L16–L18`) wird von `Kap. 1–38 / CAP32–38 / STAGE-1..17` auf `Kap. 1–43 / CAP32–42 / STAGE-1..21` + Dual-GCP aktualisiert.

> [!WARNING]
> **2. Workspace-Hygiene (untracked Alt-Dateien):**
> Im Repo-Root liegen noch untracked `staging_binaries/`, `6` Ad-hoc-Diagnoseskripte (`scripts/ops/inspect_*.py`, `deep_gcp_diagnosis.py`) und das Duplikat `docs/plans/antigravity-20261124/DISSERTATION_MATH_MODELS_AND_SMT_RACING_BIBLE - Kopie.md`. Diese werden in Scratch archiviert bzw. sauber bereinigt, damit `gitops_guard` & SonarQube sauber bleiben (keine Code-Logik geht verloren).

---

## Open Questions

> [!NOTE]
> Keine blockierenden Rückfragen mehr — **10 Movy-Worker (`nice 5`) + volle Online-Hydrierung** ist bereits bestätigt! Falls du zusätzlich auch `shadow-azure-devops` oder die `bigquery-*`-Einträge in `.agents/skills.json` komplett entfernen möchtest (statt `shadow-azure-devops` für DevOps-Wiki zu behalten), schreib es einfach kurz vor **Proceed** dazu.

---

## Proposed Changes

Die Ausführung erfolgt streng in **5 aufeinander aufbauenden Wellen (`Wave 0 -> Wave 4`)** über unseren bestehenden, nicht gekillten Schwarm (`F-28`), mit strikt **disjunkten Claims** und **direkter Peer-zu-Peer- & Coordinator-Kommunikation**:

### Wave 0 — Globale Rules/Skills, Single-Source-of-Truth, AST-Index, Mermaids & Agenten-Memories (ZUERST — damit der gesamte Schwarm auf 100 % aktueller Basis arbeitet!)

#### [MODIFY] Globale & Workspace-Governance (`@azure-deploy-sync` + `@coordinator`)
- **[`C:\Users\User\.gemini\GEMINI.md`](file:///C:/Users/User/.gemini/GEMINI.md):** SHADOW-Routing-Block (`L16–L18`) auf `Kap. 1–43`, `CAP32–CAP42`, `STAGE-1..21`, Dual-GCP (`shadow-spot-control` + `instance-20261210-151437`) aktualisieren.
- **Globale Skills (`C:\Users\User\.agents\skills\` -> `skills_disabled\`):** Die `28` Azure-Skills + `7` `google-agents-cli-*` + `3` globale Duplikate (`shadow-evidence-reviewer`, `shadow-framework-engineer`, `shadow-indexer`) reversibel verschieben. Verbleibende `8` globale + `11` Workspace-Skills (`Shadow1/.agents/skills/*`) auf Dual-GCP v22.1 & `PKG-105+` abgleichen.
- **[`.agents/skills.json`](file:///C:/Users/User/Desktop/Shadow1/.agents/skills.json):** Ungenutzte Live-BigQuery-Includes bereinigen, `neo4j-cypher-skill` + `neo4j-driver-python-skill` behalten.
- **[`AGENTS.md`](file:///C:/Users/User/Desktop/Shadow1/AGENTS.md) & [`GEMINI.md`](file:///C:/Users/User/Desktop/Shadow1/GEMINI.md):** Von `PKG-89` / aktivem Azure `40.90.237.97` auf **Dual-GCP Frankfurt (`shadow-spot-control` `34.179.193.198` + `instance-20261210-151437` `35.234.72.132`) + Jetson + optionalem LAN-PC**, `v22.1 / PKG-105+`, striktes Schwarm-Rückmelde- & CI-/SonarQube-Protokoll aktualisieren.

#### [MODIFY] Vollständiger Architekturbaum, Blueprints, Pläne, READMEs & Mermaids (`@azure-deploy-sync` + `@graph-leiter`)
- **[`docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md`](file:///C:/Users/User/Desktop/Shadow1/docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md):** `§1.1` (Ubuntu `24.04.5 LTS`), `§8` (neue AST-Zahlen), **Mermaid `§9.1` (`L166`)**, `§9.2` (Public Online Hydration + `:9002` vs `:9006`, `:9005` frei) und `§10.1` (Neo4j 5.26 auf Node 2 statt Azure) aktualisieren.
- **[`docs/00-MASTER-ARCHITECTURE-PLAN.md`](file:///C:/Users/User/Desktop/Shadow1/docs/00-MASTER-ARCHITECTURE-PLAN.md) (strikt append-only, alle `4.661` Bestandszeilen unberührt!):** Neues `v22.1 Dual-GCP`-Addendum inkl. aktuellem Mermaid anhängen; anschließend **[`docs/00-MASTER-INDEX.json`](file:///C:/Users/User/Desktop/Shadow1/docs/00-MASTER-INDEX.json)** via `scripts/ops/build_lossless_master_router.py` neu indizieren.
- **[`implementation_plan.md`](file:///C:/Users/User/Desktop/Shadow1/implementation_plan.md) (strikt append-only):** `Kapitel 43` (`v22.1 Dual-GCP, Online-Movy 10W, 95%->100% Live-Aktivierung & Rules-Cleanup`) + syntax-geprüftes Mermaid anhängen.
- **[`docs/plans/sections/CAP41_*.md`](file:///C:/Users/User/Desktop/Shadow1/docs/plans/sections/CAP41_PKG96_102_BIGQUERY_AI_17PROTOCOLS_MOVY_REVELA_GCP_FULL.md)** aktualisieren + **[NEW] `docs/plans/sections/CAP42_DUAL_GCP_ONLINE_MOVY_FULL_LIVE_ACTIVATION.md`** (mit Mermaid) + [`docs/plans/sections/README.md`](file:///C:/Users/User/Desktop/Shadow1/docs/plans/sections/README.md) aktualisieren.
- **[`docs/plans/stages/STAGE-20-*.md`](file:///C:/Users/User/Desktop/Shadow1/docs/plans/stages/STAGE-20-PKG-96-102-AI-BIGQUERY-MOVY-GCP.md)** aktualisieren + **[NEW] `docs/plans/stages/STAGE-21-PKG-105-114-dual-gcp-full-activation-and-ssot.md`** + [`docs/plans/stages/README.md`](file:///C:/Users/User/Desktop/Shadow1/docs/plans/stages/README.md) aktualisieren.
- **READMEs aktualisieren:** [`README.md`](file:///C:/Users/User/Desktop/Shadow1/README.md) (inkl. Topologie-Mermaid), [`docs/plans/antigravity-20261124/README.md`](file:///C:/Users/User/Desktop/Shadow1/docs/plans/antigravity-20261124/README.md), [`docs/wiki/00-SHADOW-Architecture-and-Swarm-Wiki.md`](file:///C:/Users/User/Desktop/Shadow1/docs/wiki/00-SHADOW-Architecture-and-Swarm-Wiki.md) (inkl. aktuellem Mermaid), [`terraform/README.md`](file:///C:/Users/User/Desktop/Shadow1/terraform/README.md) (Hinweis auf neue Projekte `project-6edb9a2f-24f9-4dec-a8c` & `shadow1-517117`).

#### [MODIFY] Alle JSON-Konfigs, AST-Index, Graph-/Map-/Leontief-Strukturen & Schwarm-Memories (`@graph-leiter` + `@azure-deploy-sync` + `@math-leiter`)
- **[`docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json`](file:///C:/Users/User/Desktop/Shadow1/docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json):** Vollständiger Neuaufbau via `scripts/indexing/build_worktree_ast_and_wiring_index.py` (inkl. korrekter Ports `:9002`/`:9006`, `:9005` frei, aller Rust/Python/`sui_audit_workflow`/`edge_memory`/`research/quality_atlas`/Movy/`sui-prover` Symbole & Call-Edges).
- **VM-, Framework- & Graph-JSONs (alle mit `python -m json.tool` validiert):**
  - [`config/environments.json`](file:///C:/Users/User/Desktop/Shadow1/config/environments.json), [`config/gcp-targets.json`](file:///C:/Users/User/Desktop/Shadow1/config/gcp-targets.json), [`config/azure-targets.json`](file:///C:/Users/User/Desktop/Shadow1/config/azure-targets.json) (als archiviert/deallocated + Redirect auf Node 2 markieren), [`config/frameworks.json`](file:///C:/Users/User/Desktop/Shadow1/config/frameworks.json), [`config/knowledge-projections.json`](file:///C:/Users/User/Desktop/Shadow1/config/knowledge-projections.json).
  - [`docs/coordination.json`](file:///C:/Users/User/Desktop/Shadow1/docs/coordination.json), [`docs/progress.json`](file:///C:/Users/User/Desktop/Shadow1/docs/progress.json), [`docs/00-PROGRESS.md`](file:///C:/Users/User/Desktop/Shadow1/docs/00-PROGRESS.md), [`docs/00-EDITOR-HANDOFF.md`](file:///C:/Users/User/Desktop/Shadow1/docs/00-EDITOR-HANDOFF.md), [`docs/00-NAVIGATION-HUB.md`](file:///C:/Users/User/Desktop/Shadow1/docs/00-NAVIGATION-HUB.md).
  - [`docs/memory/CAPABILITY_TRACE_INDEX.json`](file:///C:/Users/User/Desktop/Shadow1/docs/memory/CAPABILITY_TRACE_INDEX.json), [`docs/memory/COMPONENT_AND_PIPELINE_LEDGER.json`](file:///C:/Users/User/Desktop/Shadow1/docs/memory/COMPONENT_AND_PIPELINE_LEDGER.json), [`docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`](file:///C:/Users/User/Desktop/Shadow1/docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json) (`< 140` Zeilen via `sync_swarm_and_architecture_memory.py`), [`docs/memory/SWARM_WORKER_COMPACT_CAPSULES.json`](file:///C:/Users/User/Desktop/Shadow1/docs/memory/SWARM_WORKER_COMPACT_CAPSULES.json), [`docs/memory/SWARM_MEMBER_DOSSIER_AND_ACCESS_MAP.json`](file:///C:/Users/User/Desktop/Shadow1/docs/memory/SWARM_MEMBER_DOSSIER_AND_ACCESS_MAP.json) sowie alle privaten Agenten-Memories (`docs/memory/members/*.json`).
- **Leontief-, 4-Maps- & Graph-Map-Strukturen prüfen (`@math-leiter`):** `data/memory/leontief_atlas_priors.{json,sbf}`, `research/quality_atlas/` (`atlas.py`, `release_learning.py`, `effort_leontief.py`, `evidence_cube.py`), `src/sui_audit_workflow/{nonlinear_graph_engine,cartography_and_4maps,combinatorics_engine,anti_fp_gate,adk_canonical_pipeline}.py` — sicherstellen, dass alle Schema-Versionen, 4-Maps-Strukturen und 8-Op-Leontief-Parameter exakt mit Rust (`crates/graph-projection`, `rust_controller`) übereinstimmen.

---

### Wave 1 — Vollständige Aktivierung & Standalone-Abnahme auf GCP Node 2 (`instance-20261210-151437`, `35.234.72.132`, `8 vCPU / 62 GiB`)

**Verantwortlich:** `@graph-leiter` (Neo4j/DuckPGQ/Kùzu/Revela) + `@azure-deploy-sync` (Systemd/Ports/Stores/Binaries) + `@flash-fw-deps-check` (Patched-Control `:9006` + `Skry`/`Knowdit`/`MoveScanner`/`sui` CLI)

1. **Fehlende Werkzeuge installieren & verifizieren:**
   - OpenJDK 21 + **Neo4j 5.26** (`:7474`/`:7687`, `10 GiB` Heap+Pagecache).
   - **`skry`** (inkl. fest verdrahtetem `-r <rules_dir>` Wrapper), **`knowdit`**, **`move-scanner`**, **`sui` CLI** (Transfer der verifizierten Linux-Binaries von Node 1 / Clean-Build + SHA-256-Readback).
2. **Fehlende Datenkorpora & Graphen aktivieren:**
   - Transfer & SHA-256-Prüfung von `checkpoint_full` (`1,8 GB`), allen `33` `move_targets/`, `24/24` Checkpoint-Stores (`STORE_MANIFEST.json`) und den `114` Offline-BQ-Seed-Dateien.
   - **Voller Nativer BQ-Ersatz:** `load_native_bq_offline_tables_into_duckpgq_and_neo4j()` gegen das lokale **Neo4j 5.26** + `shadow_pgq.duckdb` ausführen -> Beweis: `114/114` Views (`74.652` Zeilen) + `373.740` Eval-Raum + echte Neo4j-Knoten/Kanten abfragbar!
   - **`Revela` + `Skry` -> `kuzu_l2_db` (`W1..W10`):** Batch-Dekompilierung der On-Chain-Pakete + `Skry -r rules` -> reales `kuzu_l2_db` & `kuzu_l2_w1_w10.arrow` erzeugen (behebt `kuzu_w_hints = 0`!).
   - **`kuzu_cpg.db` (bereits `78.569 AstNodes`, `19.063 CpgNodes`, `325.609` Kanten):** Mit Revela-Dekompilaten erweitern & `kuzu_cpg_projection.arrow` aktualisieren.
3. **Systemd-Services starten & End-to-End standalone testen:**
   - `shadow-shm-hydrate.service` (`RemoveIPC=no`, `/dev/shm/shadow_ipc`)
   - `neo4j.service` (`:7474`/`:7687` live Cypher-Probe)
   - `shadow-sui-fork-9006.service` (isolierter **Patched-Control-Fork** `D_patched != D_unpatched` via `stage_patched_control_package.py` + `LedgerService/GetObject` & `SimulateTransaction` Probe!)
   - `shadow-prometheus-exporter.service` (`:9101` HTTP-200 + `0` NaN/Inf)
   - `shadow-formal-worker.service` (`sui-prover` + Boogie 3.5.8 + `Z3 4.15` + `cvc5 1.4.2` Live-Proof-Durchlauf auf echtem Target!)

---

### Wave 2 — Aktivierung ALLER 95 %-Implementierungen & Behebung aller 7 Live-Blocker auf GCP Node 1 (`shadow-spot-control`, `34.179.193.198`, `12 vCPU / 110 GiB`)

**Verantwortlich:** `@rust-leiter` (Rust Controller Fixes + Build/Deploy) + `@flash-fw-deps-check` (Movy 10W `nice 5` + Online-Hydrierung + `:9005` frei) + `@graph-leiter` (`kuzu_db` Kompaktierung + CPG/L2 Sync) + `@math-leiter` (Leontief/Atlas/Jetson Feedback-Dataflow)

1. **Movy auf volle Leistung (`10` Worker, `nice 5`) + echte Online-Public-Hydrierung (`env.bin` im `83 GiB` freien RAM):**
   - `:9005` freigeben (`shadow-parallax-fork-9005.service` stoppen/deaktivieren); `:9002` bleibt dedizierter PARALLAX Unpatched Fork CP `341905794`.
   - Drop-In `zzzz-v22-10w-nice5-online.conf`: `SHADOW_MAX_MOVY_WORKERS=10`, `SHADOW_MOVY_WORKER_NICE=5`, öffentliche Sui gRPC/GraphQL-Hydrierung (`https://fullnode.mainnet.sui.io` + `https://graphql.mainnet.sui.io/graphql` + 149B Pyth-Objekte -> tiefes RAM-`env.bin` statt `9,2 MB` Stub / `:9005`).
   - Dataflow-Test: Nach Neustart prüfen, dass `10` Worker mit `nice 5` laufen, Load stabil bei `~9–11` bleibt (2 Kerne Headroom für Controller & `:9002`), tiefe Protokoll-Objekte hydriert sind und `0` GraphQL-Schema-Fehler im Log auftreten!
2. **Verlustfreie Kompaktierung der `117 GiB` `kuzu_db` (`F-28`, `0` Datenverlust):**
   - Vollständiger Export aller Tabellen (`167k` `CogneeFeedbackNode`, `796` `MissionTriplet`, `101` `DomainPattern`) -> Aufbau in `kuzu_db.compact` -> exakte Zeilen- & Prüfsummen-Parität -> atomarer Tausch + Backup -> `/srv/shadow` sinkt von `80 %` auf `< 35 %`!
3. **Sync der neuen `kuzu_cpg.db` (`78.569 AstNodes`) & `kuzu_l2_w1_w10.arrow` von Node 2 -> Node 1:**
   - Atomarer Tausch + Exporter-Fix (`shadow_kuzu_cfg_nodes` liest reale Kùzu-CPG-Quelle statt fehlender Alt-SQLite).
   - Dataflow-Test: `journalctl -u shadow-rust-controller` zeigt **`cpg_ast_facts > 0`** und **`kuzu_w_hints > 0`**, Prometheus `:9101` zeigt `shadow_kuzu_cfg_nodes > 0`!
4. **Rust Controller Runtime-Bugs beheben & neu ausrollen (`@rust-leiter`):**
   - BigQuery-`404`-Stream via Flag/Env sauber deaktivieren (nativer DuckPGQ+Neo4j-Ersatz aktiv -> `0` BQ-404 im Live-Log!).
   - Movy Concolic `exit=101` Seed-Schema-Panic (`crates/movy/src/main.rs:25`: `Call`/`TransferObjects`/`SplitCoins`) + doppeltes `--graphql` / `--graphql-deployment`-Flag in `rust_controller/src/vm_execution_bridge.rs` & `framework_adapters.rs` beheben + Regressionstest hinzufügen!
   - Alle v21-Features im Live-Log verifizieren: `overall_verified = technical_verified || economic_bounty_eligible`, `HDC POPCNT`, `ipc_framework_observations` `STRICT`, `Discounted UCB1`, `4D MAP-Elites`, CAP34 3-Zeiten, `ingest_controller_feedback()` (`research/quality_atlas/release_learning.py`).
   - Release-Build + Backup + Rollback-fähig deployen + SHA-256 `/proc/$PID/exe == /usr/local/bin/shadow-rust-controller` prüfen!
5. **Jetson Orin (`or@192.168.178.36`) & LAN-PC (`ff@192.168.178.41`) aktualisieren:**
   - Aktuelles `2026-12-10` 8-Op-GPU-Leontief-Receipt via `scripts/ops/sync_jetson_leontief_cross_node.py` an **BEIDE** GCP-VMs pushen -> Live-Readback `[JetsonLeontiefReceipt]` & `[JetsonReceiptConsumed]` auf Node 1 & Node 2!
   - LAN-PC (`192.168.178.41`) Status prüfen & als entkoppelten optionalen Offline-Knoten sauber dokumentieren.

---

### Wave 3 — Frankfurt Dual-GCP Cluster-Kopplung (`Node 1 <-> Node 2`, `< 1 ms`) & Vollständiger 9-Glieder-Dataflow-Test

**Verantwortlich:** `@azure-deploy-sync` + `@rust-leiter` + `@graph-leiter` + `@egm-verifier`

1. **Sichere Inter-VM-Brücke (Systemd SSH-Tunnel / restriktive GCP-Firewall zwischen `34.179.193.198` und `35.234.72.132`):**
   - Node 1 `rust_controller` spricht live mit Node 2 **`:9006` Patched-Control-Fork** (`SHADOW_PATCHED_FORK_URL`) und **Neo4j `:7687`** (Controller aktiviert Neo4j DualGraph ohne `--disable-neo4j`!).
   - Geplanter atomarer Sync-Timer für `kuzu_cpg.db`, `kuzu_l2_w1_w10.arrow`, `revela_decompiled/` und Node-2-SMT/Prover-Zeugen (`solver_witnesses.json`) in Node 1 `/dev/shm/shadow_ipc/`.
2. **Vollständiger End-to-End 9-Glieder-Dataflow-Beweis:**
   - `Public Sui gRPC/GraphQL + 149B Pyth -> env.bin -> 10x Movy Worker (Node 1) -> Gate A Anti-FP -> Node 2 Z3/cvc5 + sui-prover/Boogie -> Dual-Fork Simulation (:9002 Unpatched vs :9006 Patched) -> Gate C/D (E2_TECHNICAL / E3_ECONOMIC) -> UCB1 / Sophia / Cognee / Kuzu / Neo4j / Quality Atlas (t+1)`.
   - Nachweis: `patched_control != NOT_RUN`, `cpg_ast_facts > 0`, `kuzu_w_hints > 0`, `0` BQ-404, `0` Concolic-`exit=101`, `0` NaN/Inf, `E1 != E2 != E3` strikt gewahrt!

---

### Wave 4 — Kontinuierliches Schwarm-Kommunikations-, CI-, SonarQube-, CodeRabbit- & Final-Sync-Gate

#### Verbindliches Schwarm-Betriebsprotokoll (für ALLE Worker verbindlich ab Wave 0!)
- **Direkte Kommunikation untereinander:** Worker sprechen sich auf dem Board direkt mit `@<peer>` und `#seq` an (z. B. `@rust-leiter`, `@graph-leiter`, `@flash-fw-deps-check`, `@math-leiter`, `@azure-deploy-sync`, `@egm-verifier` — **strikt kein `@all`**, `F-28` **0 Kills**).
- **Pflicht-Rückmeldung an `@coordinator` bei jeder Änderung:** Jeder Worker meldet nach jedem abgeschlossenen Schritt sofort:
  `[file-sync] <Liste aller geänderten Dateien + Zeilen + Dataflow-Beweis + Testergebnis>` — damit `@coordinator` sofort zentrale Indizes, Capsule und `WORKTREE_AST_AND_WIRING_INDEX.json` nachzieht!
- **Pflicht-Qualitäts-Gates für JEDEN Worker vor `[done]`:**
  1. Lokale & Remote-Regressionstests (`cargo test`, `pytest`, `python -m json.tool` für jede JSON).
  2. **`gitops_guard.py check-protection`** (`28` Crates + `monitor`, `F-27`/`F-28`) & **`shadow_overwatch_status.py --offline-ci`**.
  3. **SonarQube** (`sonar analyze` / `sonar analyze secrets` / `sonar-quality-gate` für `SHADOWBASAR_Shadow1`, `0` Secrets, `0` neue Blocker).
  4. **CodeRabbit CLI** Review auf geänderten Dateien (`0` Critical / Major).
  5. **Push & Live-Grün-Verifikation** auf **GitHub Actions (`origin`)** und **GitLab CI (`gitlab`, `6/6` Stages)** + finales `walkthrough.md`-Update + Re-Run von `WORKTREE_AST_AND_WIRING_INDEX.json` & `SWARM_AND_ARCHITECTURE_CAPSULE.json` auf dem finalen Commit!

---

## Verification Plan

### Automated Tests
1. **Rust (Lokal & auf beiden GCP-VMs):**
   - `cargo test --workspace`
   - `cargo test --manifest-path rust_controller/Cargo.toml --lib`
   - `cargo test --manifest-path rust_controller/Cargo.toml --test v21_e2_tech_and_loop_regressions` (+ neuer Concolic-/GraphQL-Flag-Regressionstest)
   - `cargo test --manifest-path rust_controller/Cargo.toml --lib test_master_topology_validation`
2. **Python (Exakte GitHub- & GitLab-CI-Suites + v21/v22-Suites):**
   - `C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe -m pytest tests/test_v21_*.py tests/test_egm_verifier_gates_and_evidence.py tests/test_movy_l0_l9_kuzu_queries.py tests/test_pkg78_8op_proactive_leontief.py -q`
   - Vollständige `.github/workflows/ci.yml` & `.gitlab-ci.yml` Test-Kommandos.
3. **JSON-, Schutzgesetz-, AST- & Qualitäts-Gates:**
   - `python -m json.tool <jede geänderte .json>`
   - `python scripts/release/gitops_guard.py check-protection` (`ok: true`, `28` Crates + `monitor`)
   - `python scripts/ops/shadow_overwatch_status.py --offline-ci` & `--live`
   - `sonar analyze secrets` + SonarQube Quality Gate `SHADOWBASAR_Shadow1` (`Passed`)
   - CodeRabbit CLI (`0` Critical) + GitHub Actions `SUCCESS` + GitLab Pipeline `6/6` `SUCCESS`

### Manual & Live VM Verification
1. **Node 2 (`instance-20261210-151437`, `35.234.72.132`):** Live-Readback aller Systemd-Units (`neo4j`, `shadow-sui-fork-9006`, `shadow-prometheus-exporter`, `shadow-formal-worker`, `shadow-shm-hydrate`), `ss -tlnp` (`:7474/:7687/:9006/:9101`), Cypher-Abfragen auf Neo4j & `kuzu_cpg.db` (`AstNode > 0`), DuckPGQ `114` Views (`74.652` Zeilen), `Skry -r rules` + `Revela` + `sui-prover` Einzellauf.
2. **Node 1 (`shadow-spot-control`, `34.179.193.198`):** Live-Readback `10` Movy-Worker bei `nice 5`, tiefer Online-`env.bin`-Snapshot, `:9005` frei (`ss -tlnp`), `df -h /srv/shadow < 35 %` nach Kompaktierung, `journalctl -u shadow-rust-controller` mit `cpg_ast_facts > 0`, `kuzu_w_hints > 0`, `0` BQ-`404`, `0` Concolic-`exit=101`, frisches `[JetsonLeontiefReceipt]` (`2026-12-10`), und erfolgreicher Dual-Fork-Vergleich `:9002` vs. Node-2 `:9006` (`patched_control != NOT_RUN`).
3. **Globale Rules/Skills:** Prüfen, dass `C:\Users\User\.agents\skills\` nur noch die `8` aktiven globalen Skills enthält (`38` sauber in `skills_disabled/` archiviert) und `C:\Users\User\.gemini\GEMINI.md` den aktuellen Dual-GCP/v22.1-Stand spiegelt.
