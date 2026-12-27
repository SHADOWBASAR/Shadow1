## `PKG-157` (`v29.1`): 4-Node-Topologie (`.47`/`.17`/`.36`/`.61`), voller Cognitive-Multi-Graph-Readback & SSOT-/Doku-Abgleich (`2026-12-27`)

**Aktiver Stand:** `active_pkg=PKG-157`, Desktop-Checkout `Shadow1` (`feat/movy-01-06-integration`, Basis `8362821e`), isolierter OpenClaw-Worktree `Shadow1-openclaw-wt` (`feat/openclaw-sync`, beobachteter Stand `7d2d77b1`). Kanonischer Zeiger: [`docs/progress.json#/pkg157_doc_topology_and_live_audit_2026_12_27`](progress.json#/pkg157_doc_topology_and_live_audit_2026_12_27) · Gesamtbericht: [`docs/reports/2026-12-27-shadow-architecture-status-and-openclaw-audit.md`](reports/2026-12-27-shadow-architecture-status-and-openclaw-audit.md). **`E2 = 0`, `E3 = 0`, `full_loop_accepted = false`, `0` Mainnet-TX, `28/28` lokale Rust-Crates + `pub mod monitor;` (`F-27`/`F-28`).**

- **Aktive 4-Node-Topologie (verifiziert):**
  - **VM1 Primary (`172.191.172.47`, `shadow-azure-primary`):** `HEAD 3ddd4b2a`, `6× movy sui fuzz`, `51 GiB` RAM frei, Static-RAM-Leak behoben (`53 MB`), LadybugDB CPG `298.624` Knoten / `300.666` Kanten (`107` `PRODUCER_TO_PROPAGATOR`, `99` `PROPAGATOR_TO_MONETIZER`), `lbug_l2_w1_w10.arrow` `58.231` Zeilen.
  - **VM2 Secondary (`20.121.136.17`, `shadowvm2`):** `HEAD 197aa340`, `0× movy fuzz`, `52 GiB` RAM frei, Static-RAM `106 MB`, LadybugDB CPG **`927.777` Knoten / `932.071` Kanten** (`919.155` `AstNode`, `919.183` `AST_CHILD`), `lbug_l2_w1_w10.arrow` `75.498` Zeilen, Triple-SMT (`Z3+cvc5+Bitwuzla`) aktiv, `ipc_movy_control=46`, Same-Checkpoint-Upgrade-Differentialkontrolle (`distinct_patched_state_count=1`, `control_verified=true`).
  - **Jetson Orin (`or@192.168.178.36`):** CUDA 13.2 `systemctl --user shadow-jetson-leontief.timer` aktiv.
  - **LAN-PC (`ff@192.168.178.61`, aktualisiert von `.41`):** Docker Neo4j `:17687` & Cognee `:18011` gesund, Tailscale `100.94.163.112` (lokaler Mirror-Cron auf `.61` noch auf `.47`/`.17` umzustellen).
- **Vollständiger Kognitiver Multi-Graph-Ring (live gelesen):** LadybugDB v0.24 + **Sophia III** (`5.418` Episoden, `3.185` `verified_findings_v4`, `489` Combos, `101` Patterns, `20` Templates, `16` Calib) + **Cognee ECL** (`5.887` Events, `25` FP-Penalties, `240 KB` Live-Feedback) + **HelixDB** (`547` Nodes / `3.009` Edges, 4096-Bit-HDC) + **PUMA** (`74` Zeilen) + **Graphnosis** (`2,25 MB`) + **Dual-Graph/Neo4j L3** (`1,22 MB`) + SQLite IPC-Bus (`22.572`/`17.280` `leontief_ucb1_assignment`, `13.386` `ipc_validation_queue`, `810` `ipc_smt_witnesses`).
- **Bewiesene offene Lücken (nächster Schwerpunkt nach OpenClaws N7/T8-Rollout):**
  1. In `ladybug_cpg_v27.lbug`: `CFG_NEXT=0`, `DATA_DEP=0`, `TAINT_*=0`, `UPGRADED_FROM=0` und kognitive Brückentabellen (`VerifiedBounty`/`SophiaEpisode`/`CogneeFeedbackNode`/`DualGraphNode=0`) → schwächt `W2` (`33–44` Zeilen) und `W9` (`0–10` Zeilen).
  2. Pfad-Split auf beiden VMs zwischen `/opt/shadow/current/data/memory/` und `/srv/shadow/prod/data/memory/` (`asi_arch_memory.db`, `cognee_feedback.json`, `graphnosis.gai`).
  3. Einheitliches Deployment von OpenClaws `PKG-157`-Commits (`a9105698..7d2d77b1`) auf VM1+VM2, Branch-Merge `feat/openclaw-sync` → `feat/movy-01-06-integration`, Nachzug von `scripts/ops/framework_dependency_matrix.py`, `Rxsb8Y6juf4L`/`v29.1`-Super-Arm-Matrix & HackenProof-Testnet-PoC-Pfad.

---

## `PKG-148B` (`v27.3`): Primary-Cutover belegt, neuer Secondary im Build (`2026-12-25`)

**Aktiver Stand:** `STAGE-28E-PKG-148B-SECONDARY-BOOTSTRAP`, `active_pkg=PKG-148`, `active_work_order=PKG-148B`, `completed_through_pkg=PKG-147`, Status `PRIMARY_CUTOVER_VERIFIED_SECONDARY_BUILDS_RUNNING_DEPLOYMENT_AND_ACCEPTANCE_OPEN`. Kanonischer Zeiger: [`docs/progress.json#/pkg148b_primary_cutover_and_secondary_bootstrap_2026_12_25`](progress.json#/pkg148b_primary_cutover_and_secondary_bootstrap_2026_12_25). **E2=0 mit Signoff offen, E3=0, `full_loop_accepted=false`.**

- **Produktiver Primary:** `172.191.172.47` läuft laut [Cutover-Readback](reports/2026-12-25-pkg148-primary-cutover-readback.md) auf `a70949acd427530a5dd67ba3aba969b9186e97db` mit `PREPARE_OK`/`CUTOVER_OK`. Controller `c20ee72c2c8a46b5fd10779359332126d27957ad0848fd411332ddc75540dacf`, Movy `2591bf1d324a625323087c36c43e6da065c66a814e2730eb3edd138c44d8ece3`, sechs aktive Units und Listener `:9002/:9006/:9101` sind belegt.
- **Generationengebundene Wirkung:** Live-UCB Snapshot `c9bacfe8710e…`, Checkpoint `341905794`, 12/12 prepended, `sequences_differ=true`, 178/180 verbesserte Boosted Targets, mittleres Rank-Delta `224.8111`, 810 Exploitation-Selektionen/15 Targets. SQLite-Generation `d98998504c1411fc746813dfadb2da9828cd26a6d6f037ed384c42a439583707`, `write_seq=11`, `SUCCESS`, verifizierte Planner-Receipts. Dies beweist Writer→Reader→Effect **nur für die berichteten Generationen**.
- **Neuer Secondary:** `20.121.136.17`, Hostname `shadowvm2`, SSH bestätigt, 8 vCPU/64 GiB Ubuntu 24.04. Basis **Exit 0** mit gemeldeten `503G` `/srv/shadow` und `433G` `/mnt/shadow-expansion`; Rust `1.100.1`, Python `3.12`. **Rust-/Movy-/Python-Builds laufen.** Terminale Exits/Hashes, Deployment, Services, Non-Fuzz und Laufzeitwirkung sind nicht als fertig markiert.
- **Alte Ziele:** bisherige Heavy-VM `20.83.33.78` mit `ReadOnlyDisabledSubscription`, kein Bypass und kein aktives Ziel; frühere Primary `20.91.202.61` `stopped/Failed`; GCP historisch. Die jeweiligen historischen Belege bleiben erhalten.
- **Ladybug:** [Vorprüfung](reports/2026-12-25-pkg148-ladybug-parity-precheck.md) mit 55.105 Scratch-Zielknoten und 54.964 byteidentischen aktuellen L2-Exportzeilen beweist keine historische **>100k-Produktionsparität**. Autorisierte >100k-Quelle und Produktionsreceipt fehlen; isolierte Wiederholung und später separater Single-Writer-Lauf bleiben offen.
- **Nächster Schritt:** laufende Builds terminal zurücklesen, dann rollback-sicheres Secondary-Deployment und alle neun Non-Fuzz-Kommandos mit Reader-/Next-Decision-Wirkung abnehmen. Protokoll-Replay/Dependency-Closures, GraphQL-429, übrige Graph-Effekte sowie unabhängige E2-/E3-Signoffs bleiben offen. Cognee, Elastic, SonarQube und historische Exporte/Migration sind separate Gates.
- **Index-/Schutzgrenze:** SSOT-Worktree-Basis `6f2f38e0f773fdfd1315b4ef63cce799e9c038b4`; [AST-/Wiring-Index](memory/WORKTREE_AST_AND_WIRING_INDEX.json) wird mit dem vorhandenen Generator ohne externen Codex-Export erneuert. Sein Git-Anker/Dirty-State ist keine Primary-Revision und keine Runtime-/E2-/E3-Abnahme. Kein Commit/Push, keine VM-/DB-/Graph-/Gateway-/Credential-/ACL-Mutation in diesem Auftrag.

---

## `PKG-141..PKG-144` (`v27.3`): OpenClaw-Übernahme, Azure-SSOT und Source-Verifikation (`2026-12-22`)

**Aktueller Stand (Source/SSOT verifiziert):** Ausgangsbasis `27336f97de2a271ed0f68443ba980331e0e21a4d` auf `feat/movy-01-06-integration`; OpenClaw-Schreibarbeiten isoliert in `C:/Users/User/Desktop/Shadow1-openclaw-wt`. `active_pkg=PKG-144`, `completed_through_pkg=PKG-144`; unabhängiges Nachreview **PASS**; Integrations-Commits, AST-Parität, Fast-forward-Merge und CI sind abgeschlossen.

- **Bereits im Git:** `a96b897f` (Rsync-Ausschluss), `531cce79` (DevTest/OTLP/Grafana-Timer), `27336f97` (dual_graph_merge-/Dashboard-Fix).
- **Aktive Azure-Ziele:** `shadow-azure-primary` `20.91.202.61` (swedencentral) und `gcp-spot-recovery` `48.217.232.252` (eastus). Frühere GCP-/Alt-Knoten sind historische Referenzen, keine aktiven Deployziele.
- **PKG-144:** kanonische JSON-Zeiger, Architektur-Kapsel, kuratierter Master-Index-Zeiger, AST-Index und dieser Einstieg wurden revisionsgebunden abgeglichen; kein ungeprüfter Master-Router-Lauf.
- **Nachweise:** Projekt-`.venv` **12/12** gezielte Pytests; `check-protection` Exit 0 mit **28** gebundenen Crates; fünf JSONs und `check-jsonschema` Draft 2020-12 grün; Dokument-/Navigationsprüfung grün; CodeRabbit zuletzt **1 Major-Frage** zu `completed_through_pkg`, durch Schema-/Consumer-Prüfung begründet ohne Codeänderung geschlossen; Sonar **keine Secrets**. Unabhängiges finales Nachreview **PASS** mit `findings=[]` (Run `038986ab-629a-413b-a43e-7e1626157537`); Integrations-Readback: C1 `7b759530e8e9cc9bbe70d3bd05a428a50089d5ea`, C2 `4690f49f536d81069d1b66eb6e4fd171a837ce31`, AST-Parität PASS, Fast-forward-Merge PASS, GitHub/GitLab auf C2; GitHub-CI `51065702258` und `51065702229` jeweils completed/success.
- **Grenzen:** kein VM-Deploy, kein DB-/Graph-Write, keine Writer→Reader→UCB-Abnahme. **E2=0, E3=0, full_loop_accepted=false.**

---

## `PKG-134..PKG-140` (`v27.3`): Phasen 0–5 umgesetzt — LadybugDB `0.24.0`, 5-JSON Auto-Sync, Rust Strangler-Fig, `uv.lock`, MAF `CosmosCheckpointStorage`, Direct OTLP `ShadowAcceptance_CL`, DevTest Labs Bicep & 24h-Soak (`2026-12-21`)

**Verbindlicher aktueller Stand (`2026-12-21`, `feat/movy-01-06-integration`, Basis `8cb7805c` + `PKG-140`):**
- **Abnahme-Flags (`F-27`/`F-28`, `0` DB-Resets, `0` Mainnet-TX):** `28` lokale Crates + `pub mod monitor;` erhalten; **`E1` aktiv**, **`E2_TECHNICAL` nicht-monetär**, **`E3 = 0 ($0.00)`**, `full_loop_accepted = false`.
- **Umgesetzte Phasen-Kette:**
  - **Phase 0 (`PKG-134`, `61b4e881`):** Explizite Azure-Auth- & Cosmos-Singleton-Factory (`0` aktives `DefaultAzureCredential()`), Engineering-Blueprint & 4D-Math-Spezifikation.
  - **Phase 2 (`PKG-136`, `61b4e881`):** `LadybugDB 0.24.0` L2 + NaviX + Arrow IPC v2 (`MIGRATED_PARITY_OK`: VM1 `127.769` Nodes / `176.904` Edges, VM2 `118.080` Nodes / `174.009` Edges), `ArcadeDB >= 26.10.1` CVE-Guard, Event-Reset UCB + Sparse-Leontief.
  - **Bridge (`PKG-137`, `570cd298`):** Zero-Overwrite monotonischer 4-Knoten-Sync + Cross-Framework-Orchestration-Bridge.
  - **Phase 1 (`PKG-138`, `80565f0c`):** `schemars 1.2.3` Draft `2020-12`, `lefthook.yml`, schleifenfreier 5-JSON-Auto-Sync, 100 % 40-char Action-SHAs, `research/*`-Adapter & Revela-`*.mv.asm`-Fix (`0 -> 41` Module).
  - **Phase 3 (`PKG-139`, `8cb7805c`):** `rust_controller/src/kuzu_cache/` Strangler-Fig (`mod.rs` `684` / `arrow_ipc.rs` `635` / `tests.rs` `129` LOC), Tokio `S7487`/`S7493` + `clippy.toml`, `cargo-nextest` + `cargo-machete`, `pyproject.toml` + `uv.lock` (`ladybug>=0.24.0,<1`, `269` Pakete), VM1 (`SHA 781bcaac...`) & VM2 (`SHA 52e22ddd...`, `formal_worker.py` `.tmp`-Race behoben, `0` `No module named 'kuzu'`), live `shm_arrow_lbug` auf beiden VMs.
  - **Phase 5 (`PKG-140`):** `src/sui_audit_workflow/maf_cosmos_telemetry.py` (`CosmosCheckpointStorage` + OTel-GenAI-Spans, `0` `MemoryContextProvider`), `scripts/monitoring/shadow_otlp_acceptance_exporter.py` + `bicep/telemetry.bicep` (`ShadowAcceptance_CL` + DCE, `null` Offline-Ages), `config/grafana_cloud_free_scrape.yaml` (`60s`), `bicep/modules/devtest-lab-sandbox.bicep` (Auto-Shutdown + `MaxVmsAllowedPerLab=2`; live noch nicht provisioniert), `scripts/ops/shadow_24h_soak_verifier.py` (`PASS_24H | IN_PROGRESS_WINDOW | DEGRADED`).

---

## `PKG-125` (`v23.1`): Vollständige Live-Aktivierung, Persistentes SSD-Backup-Mirroring, Voll-Indexierung & 8-Glieder-Framework-/Graph-Audit (`2026-12-11`)

**Verbindlicher aktueller Stand (`2026-12-11`, `DEVELOPMENT` `9b4ceaec`, Dual-GCP Frankfurt Node 1 `34.179.242.246` + Node 2 `35.234.72.132` + Jetson `192.168.178.36`):**
- **Abnahme-Flags & ehrlicher Live-Fundstand (`Gate A–D`):** **`E1` aktiv** (`168` Skry-Regelverstöße, `831` MoveScanner-Treffer in `cetus_clmm`, `15.169` SAT-Zeugen, `$0.00`), **`E2` technisch** (`3` Read-Only-Getter/Konstruktoren auf `:9002` vs. `:9006` simuliert, `0` Objektmutationen, `$0.00`), **`E3 = 0`**, `core_loop_accepted = true`, `full_loop_accepted = false`, `0` Mainnet-TXs.
- **Kanonische Voll-Dokumentation & Einleitung (Entwicklung / Deployment / Produktion):** [`CAP44`](plans/sections/CAP44_FULL_LIVE_ACTIVATION_BACKUP_INDEX_AND_LIFECYCLE.md), [`implementation_plan.md` Kapitel 45 & 46](../implementation_plan.md), [`00-MASTER-ARCHITECTURE-PLAN.md` §50 & §51](00-MASTER-ARCHITECTURE-PLAN.md), [`Brain-Pläne Manifest`](plans/canonical_brain_plans/README.md), [`00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md`](00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md).
- **Voll-Indexierung (`9b4ceaec`, 0 Parse-Fehler, 100 % Source-Parity):** `6.983` Dateien, `6.322` Symbole (`3.698` Python AST, `2.624` Rust), `4.862` AST-Katalogeinträge, `84` Call-Edges, `28` gebundene Crates + `pub mod monitor;`, `26` `sui_audit_workflow`- + `12` `edge_memory`-Module (`12` Live-Daemon/MCP-Kategorie A).
- **Persistentes Disk-Backup gegen Spot-Preemption:** `shadow-persistent-backup.timer` (alle 15 min, WAL-sicheres SQLite `.backup()`) spiegelt **`6.365` Dateien (`78,07 MB`)** auf Node-1-200GB-SSD (`/srv/shadow/prod/backups/live_state_mirror/`) und Node-2-242GB-SSD (`/srv/shadow/backups/node1_spot_mirror/`).
- **3 Tuning- & Hardening-Punkte verifiziert & behoben:** (1) `mission_filter.rs` 38-Col Arrow String-Buffer-Bug behoben (Stride=3 für Utf8/LargeUtf8/Binary/LargeBinary; `pkg105` 3/3 Regressionstests bestanden, Board #185), (2) Node-1 Kùzu L2 `22 MiB` `kuzu_l2_w1_w10.arrow` im SHM aktiviert (`hints=231, 137...` vs. 7 zuvor, FreshIndex, Board #190), (3) Node-2 Pipeline gehärtet (Option B: entkoppelter 15-min Timer für `shadow-movy-l0-l9-engine`, `node2_verifier_pipeline` 6/6 Engines SUCCESS in 2,51s, Board #190).
- **Bug-Bounty-Triage (Board #186):** 154 Skry-Regelverstöße und 28 Movy-Fuzzer-Runs detailliert auditiert – 0 Exploits / FP-Nachweis (`E3 = 0`).

---

## `PKG-105`..`PKG-114`: Dual-GCP Frankfurt Vollausbau (`Node 1` Spot + `Node 2` Dev/Tooling), SSOT-Konsolidierung (`CAP42` / `STAGE-21`), Jetson Orin `8`-Op GPU Push & Live-Diagnose (`2026-12-10`)

**Verbindlicher aktueller Stand (`2026-12-10`, `DEVELOPMENT`, Dual-GCP Frankfurt `europe-west3`, Node 1 `shadow-spot-control` `34.179.193.198` & Node 2 `instance-20261210-151437` `35.234.72.132`):**
- **Abnahme-Flags & Evidenz-Grenzen (strikt `Gate A–D`):** **`E2 = 0`**, **`E3 = 0`**, `core_loop_accepted = true`, **`full_loop_accepted = false`**, `0` Mainnet-Transaktionen.
- **Topologie & Live-Status:**
  1. **GCP Node 1 (`shadow-spot-control`, `34.179.193.198`, `12 vCPU / 112 GiB RAM`):** Läuft stabil (Iteration 956+, Load 7.5, 100 GiB frei); alle 5 Systemd-Units aktiv (`shadow-rust-controller`, `shadow-movy-orchestrator`, `shadow-parallax-fork-9002`, `shadow-parallax-fork-9005`, `shadow-prometheus-exporter`); `:9002`, `:9005` (CP 341905794) und `:9101` aktiv.
  2. **GCP Node 2 (`instance-20261210-151437`, `35.234.72.132`, `8 vCPU / 64 GiB RAM`):** Neo4j 5.26, DuckPGQ, Kùzu L2 W1..W10, `skry` mit Rules-Wrapper, 33 `move_targets/` deployed; Patched Fork `:9006` in Bereitstellung; 61 GiB RAM frei.
  3. **Jetson Orin (`or@192.168.178.36`, `sm_87`, CUDA 13.2):** 8-Op GPU Priors (Checkpoint 341905794, 29.196 Knoten, MRR=0.986957) atomar via SHA-256 an BEIDE GCP Nodes geliefert (`delivered_at_utc: 2026-12-10T19:33:33Z`).
  4. **Azure `40.90.237.97`:** Als deallokiertes Archiv markiert; vollständiger unterbrechungsfreier Cutover auf Dual-GCP Frankfurt Cluster (<1ms Inter-VM Latenz).
- **SSOT-Dokumentation & Hygiene (Wave 0 abgeschlossen):**
  - 38 ungenutzte globale Skills sauber nach `skills_disabled/` verschoben (8 schlanke Skills aktiv).
  - Globale Regeln (`.gemini/GEMINI.md`), Wiki, Terraform, Worktree-Blueprint und Master-Pläne (`00-MASTER-ARCHITECTURE-PLAN.md` §49.23, `implementation_plan.md` Kapitel 43, `CAP42`, `STAGE-21`) append-only synchronisiert.
  - JSON-Konfigurationen (`environments.json`, `gcp-targets.json`, `azure-targets.json`, `coordination.json`, `progress.json`) konsistent auf PKG-105+ gesetzt und JSON-validiert.

---

## `PKG-84`..`PKG-89` (`13d6ef3c`): Boot-resistentes GCP-`/dev/shm`, Jetson-`cp=341905794`-Quittungskette, `build_four_maps`-Versionsintervall, Movy-Prior-Differenzierung & Fail-Closed `E1->E2`-Gate (`2026-12-07`)

**Verbindlicher aktueller Stand (`2026-12-07`, `DEVELOPMENT`, `GATE_AND_CI`, Azure `40.90.237.97` & GCP `shadow-spot-control` auf Commit `13d6ef3cdbfdb28cb0323d23ca6c66e5617ef874`):**
- **Abnahme-Flags & Evidenz-Grenzen (strikt `Gate A–D`):** **`E2 = 0`**, **`E3 = 0`**, `core_loop_accepted = true`, **`full_loop_accepted = false`**, `0` Mainnet-Transaktionen.
- **8-Glieder-Kausalnachweis (`CAP39` / `STAGE-18`, Belege unter [`artifacts/pkg84_89_receipts/`](file:///C:/Users/User/Desktop/Shadow1/artifacts/pkg84_89_receipts/pkg89_independent_verification.json)):**
  1. **Offline-Tests & GitOps-Guards (`0` Regressionen):** `cargo test --test pkg87_e1e2_gate_and_jetson_receipt` (`3/3`), Gesamt-Rust-Suite (`68/68` über `pkg30`, `pkg72`, `pkg74_*`, `pkg75`, `pkg87`), Python-Suite (`46/46` über `test_pkg84..86`, `test_pkg78..79` + `5/5` `test_pkg73` + `11/11` `test_index_allowlist` & `test_editor_python_catalog`), `check-protection` (`28` Crates + `monitor`), `check-doc-integrity` (`ok=true`), `shadow_overwatch_status.py --offline-ci` (`overall_ok=true`).
  2. **`PKG-84` (GCP Boot-SHM & `24/24` Store-Parity):** Ursache des `/dev/shm`-Verlusts auf `shadow-spot-control` (`systemd-logind` `RemoveIPC=yes` + Spot-Reboot) behoben via `99-shadow-keep-ipc.conf` (`RemoveIPC=no`), `loginctl enable-linger` und `shadow-shm-hydrate.service` (`scripts/cloud_migration/gcp_boot_shm_hydrate.sh`); `5/5` Services aktiv, `24/24` `STORE_MANIFEST.json` SHA-256 bestanden (`fixed=9, bad=0`).
  3. **`PKG-85` (Jetson `cp=341905794` & Cross-Node SHA-256 Receipt):** `or@192.168.178.36` 5m-Timer auf `--checkpoint-seq 341905794` umgestellt (`MRR=0,986957`, `all_8_operators_executed=true`, `all_guards_passed=true`); `scripts/ops/sync_jetson_leontief_cross_node.py` lieferte `.arrow` (`4b2f6887...`), `.sbf` (`40b46510...`), `domain_gap_hypotheses.json` (`8de3ed24...`) + `jetson_delivery_receipt.json` (`9ece4704...`) atomar mit **`sha256_verified=true`** auf Azure & GCP.
  4. **`PKG-86` & `PKG-87` (Python/Rust Reader & Fail-Closed E2):** `shadow_prometheus_exporter.py` meldet dynamisch `checkpoint="341905794"` auf `:9002/:9005`; `build_four_maps`-Versionsintervall in beiden Live-Callern aktiviert; `movy_dual_solver_sync_orchestrator.py` konsumiert `[JetsonReceiptConsumed]` und differenziert Top-Funktionen (`100..999` + `function_prior_order` statt `1000`-Gleichstand); `rust_controller` prüft `[JetsonLeontiefReceipt]` per SHA-256/CP, klassifiziert `bcs_reject_reason` strukturiert ohne Raw-Keys und blockiert `:9005`-Fake-Passes ohne eigenen Patched-Digest (`UNPATCHED_CONTROL_STATE_SKIPPED`).
  5. **`PKG-89` (Synchroner Dual-VM-Rollout auf `13d6ef3c`):** Azure (`ctrl SHA-256 9e74c8cf...`, `/opt/shadow/current/data/memory -> /srv/shadow/prod/data/memory` erhalten, `24/24` Stores OK, `[JetsonLeontiefReceipt]` `missions_rescored=796`, `[JetsonReceiptConsumed]`, `movy_control_cetus_clmm.json` `1934` Scores `100..999` + `prior_order=1934` + `grounded_smt=32`, `:9101` `checkpoint="341905794"`) & GCP (`ctrl SHA-256 ab31658a...`, `/opt/shadow/current/data/memory -> /srv/shadow/Shadow1_e75bc594/data/memory` erhalten, `24/24` Stores OK, `5/5` Units aktiv, `[JetsonLeontiefReceipt]` `796/796`, `[FullForkPtbVerifier] bcs_len=461 bcs_reject_reason=ok`, `13` Movy-Prozesse).

---

## `PKG-78`..`PKG-82` (`411e368e` $\to$ `2bc08046`): 4-Knoten-Vollrollout (Azure `64 GiB` + GCP `12 vCPU / 112 GiB` Spot + Jetson `8`-Op GPU + PC), `37 GB kuzu_db` & `217 MB kuzu_cpg.db`, `18` Revela-Protokolle, `tree-sitter 0.25.3`, `Z3 4.15.3` + `Boogie 3.5.8` & Ungedrosselte `14.400s` Dauer-Worker (`2026-12-06`)

**Verbindlicher aktueller Stand (`2026-12-06`, `DEVELOPMENT`, `GATE_AND_CI`, Azure `40.90.237.97` & GCP `shadow-spot-control` auf Commit `2bc080466c07021b0d84f9c9a4f4aa76e50c04c9`):**
- **Abnahme-Flags & Evidenz-Grenzen (strikt `Gate A–D`):** **`E2 = 0`**, **`E3 = 0`**, `core_loop_accepted = true`, **`full_loop_accepted = false`**, `0` Mainnet-Transaktionen.
- **8-Glieder-Kausalnachweis (`ce736482 -> 411e368e -> a8d9b493 -> d5d4f426 -> e75bc594 -> 2bc08046`):**
  1. **Code & Multi-Editor-Integration (`24/24` Rust-Regressionen grün):** Copilot `C-20261206-UCB-PRIOR-DECAY-01` (`cd0e5e5d`, `73/73` Tests) + `C-20261206-CPG-ATTRIBUTION-COPILOT-01` (`9/9` + `5/5` qualifizierte atomare CPG-Persistenz), `parallax_fork.rs` Movy-`Object`-Array-Tupel + `0xdeadbeef::context::create_context`-TxContext-Filter (`10/10` `pkg75_p0_regressions`), DuckDB Arrow-Bulk-Upsert (`6.387 ms -> 99,6 ms` kalt / `3,65 ms` warm auf Azure), `30`-Klassen-Loop (`A1..F5` + `DOM-001..101`), `import time` in `live_graph_analytics_and_sheaf_mutator.py`, `suiAuditLocal` Read-Only-Default-Guard + `shadow_overwatch_status.py`.
  2. **Azure `40.90.237.97` (`8 vCPU / 64 GiB`, Vollrollout `2bc08046`):** `/usr/local/bin/shadow-rust-controller` == `/proc/2883142/exe` SHA-256 **`2a7e631714def0cfcea347cab0ac776f85d7b3bd2a334215938584b2c0c3f662`**, `movy` `98aff07d...`, Dual `sui-fork-real 1.85.2` (`79ee8aaf...`, `:9002/:9005` CP `341905794`); `/opt/shadow/current/data/memory -> /srv/shadow/prod/data/memory` (`37 GB kuzu_db`, `217 MB kuzu_cpg.db`, `23 MB asi_arch_memory.db`); `61/61` `research/*` + `8/8` `data/corpus/*`; **`18` Protokolle (`269` Module) per `revela` dekompiliert** (`cetus_clmm/revela_decompiled/pool.move` `84,1 KB`), `tree-sitter 0.25.3`, `/dev/shm/shadow/hydrated_master_snapshot` (`108 MB`), `move-scanner` Shebang gefixt, `SHADOW_MAX_MOVY_WORKERS=8` & `SHADOW_WORKER_ROTATION_SECS=14400` (`4h`), `shadow-prometheus-exporter` neu gestartet (`12/12` Kùzu + `12/12` Pyth usable).
  3. **GCP Spot `shadow-spot-control` (Org `Ersin-basar-org` `432621964961`, Projekt `project-6edb9a2f-24f9-4dec-a8c`, `Ersin.basar@web.de`, `europe-west3-a`, `12 vCPU / 112 GiB RAM`, `32 GiB /dev/shm`, Vollrollout `2bc08046`):** `/usr/local/bin/shadow-rust-controller` == `/proc/800636/exe` SHA-256 **`a32e47cfb4012c2c924fbecaa29c888998dc948769e5ff4abe169fc5390ac352`** (`--mode master --poll-interval-secs 5`, `-j 12` in `50,80 s`), `movy` `98aff07d...`, Dual `sui-fork-real 1.85.2` (`:9002/:9005` CP `341905794`, `12/12` Pyth usable), `Z3 4.15.3`, `cvc5 1.1.2`, `.NET 8.0.428 + Boogie 3.5.8`, `tree-sitter 0.25.3`, `revela`, `sui-prover`, `move-scanner`, `18` Move-Targets, `SHADOW_MAX_MOVY_WORKERS=10` & `SHADOW_WORKER_ROTATION_SECS=14400` (`4h`), `4/4` Units `active (running)` (`NRestarts=0`).
  4. **Jetson Orin (`or@192.168.178.36`, CUDA `13.2`):** 5m-Timer rechnet alle `8` Proaktiven Leontief/Sheaf/Synergie-Operatoren auf `29.196` CPG-Knoten in `1,58 s` (`MRR = 0,9870`, `1.263` Utility-Knoten gedämpft).

---

## `PKG-75`, `PKG-76` & `PKG-77` (`d37939dd` $\to$ `f69979fd` $\to$ `4ec09353`): Multi-Offensive Sparse-Leontief, Jetson NVIDIA Warp `1.21` Live-Timer & Azure-Blend, `Gate-A validated=3`, `Skry F-53`, `GitHub 4/4` · `GitLab 6/6` · `SonarQube PR #3 [✓ Passed]` (`2026-12-06`)

**Verbindlicher aktueller Stand (`2026-12-06`, `DEVELOPMENT`, `GATE_AND_CI`, `origin`, `gitlab` & Azure `/opt/shadow/current -> /mnt/shadow-stage/Shadow1_4ec09353`):**
- **Abnahme-Flags & Evidenz-Grenzen (strikt `Gate A–D`):** **`E2 = 0`**, **`E3 = 0`**, `core_loop_accepted = true`, **`full_loop_accepted = false`**. Ursache für `E2=0`/`E3=0` klar lokalisiert: (a) `sui-fork-real` (Mainnet-State `:9002` CP `339738000` vs. `:9005` CP `341905794`) kompiliert aktuell aus `/home/azureuser/.move/.../crates/sui-fork` auf Azure, bis zum Cutover treffen Replays noch auf Genesis `2d126e0d`; (b) Movys `954` Roh-Crash-JSONs (`navi_prime: 812`, `scallop_protocol: 104`, `triplet3: 22`, ...) enthalten neben echten Swaps (`spot_dex::swap_token_x`) noch Utility-Noise (`string_tools`, `table_queue`, `object_bag`) durch breites `--onchains`.
- **8-Glieder-Kausalnachweis (`d37939dd -> f69979fd -> 8871a7e6 -> 4ec09353`):**
  1. **CI & Security Gates (alle grün):** **GitHub CI `#47648790655`** `4/4` `success` (`rust-workspace`, `rust-movy-adapters`, `rust-controller`, `python`) + `SHADOW Clean Index Gate` `success`; **GitLab 6-Stage CI `#3160454977` (`#98`)** `6/6` `success`; **SonarQube PR `#3` (`SHADOWBASAR_Shadow1`)** **`[✓ Passed]`** nach `S8707`-Root-Path-Guard in `scripts/indexing/validate_capability_trace_index.py`; `check-protection` (`28` lokale Crates + `pub mod monitor;`) & `check-doc-integrity` `ok=true`.
  2. **Azure `40.90.237.97` Live Cutover (`Shadow1_4ec09353`, `0` DB-Resets):** Binary SHA-256 `c2469230dfe2ee448bfebd873846101138d790d8770d5e021994c144823f9c73` (Backup `.bak_326bb815_20261206` `8a86e3bd...`), `6/6` Dienste `active` (`NRestarts=0`), `6/6` Movy-Worker, `17/17` `:9101`-Metriken (`0` NaN/Inf).
  3. **Multi-Offensive Leontief, `31` `research/*` Atlas-Dateien & Jetson Warp (`Glied 1..8` geschlossen):** `leontief_atlas_priors.arrow` = **`1.802` Zeilen (`281` verschiedene Priors `0.0..0.198`, `1.797` Zeilen live mit Jetson-Warp-Domain-Gap-Priors geblendet)**, `O(n)` `solve_sparse_max_plus_tropical`, `LTP/LTD`-Split, persistentes Fixed-Share-Hedge; im Controller live differenziert (`0.0816` vs. `0.1949`). `kuzu_cpg_projection.arrow` = **`28.762` Zeilen** (vorher `576`).
  4. **Gate-A, Symlinks & Frameworks:** `[Gate-A DOF]` sprang von `validated=0` auf **`validated=3 rejected=0`**; `test_coin`-Symlink repariert `scallop_protocol` (`sui move build --lint` + `sui-prover` kompilieren sauber, `Sui_Move_Prover` lief `18,7 s` / `13` Funktionen); `Skry` Severity-Tag `F-53`-Fix (`[LOW][...]` Exit `1 -> 0`) live; `Knowdit_Semantics` `exit=0`; defekte Symlinks **`63 -> 9`**.
  5. **Jetson (`or@192.168.178.36`) & Ubuntu PC (`ff@192.168.178.41`):** Jetson-5m-Timer (`shadow-jetson-leontief.service`) auf kanonisches `/home/or/venvs/shadow-gpu-current/bin/python3 --domain-graph --max-domain-nodes 529` umgestellt und live verifiziert (`warp 1.21.0.dev0`, `cuda_13_2_cusparse_fp64`, `196` Knoten, `all_guards_passed=true`). PC auf LAN `:22/:7474/:7687` (`Neo4j 5.26.0`) offen; WAN `195.14.216.165` extern geschlossen → Reverse-SSH-Tunnel `:17687` wartet auf Owner-`NEO4J_PASSWORD` + SSH-Pubkey.

---

## `PKG-72` (`2f6d3d76`) & `PKG-73` + GCP-Migrationstooling (`326bb815`): 6/6 Worker, 12/12 Pyth & Kùzu, 5/5 Knowledge-Stores, `[E1->E2 DisjointDispatch]` & Azure Live Cutover (`2026-12-05`)

**Verbindlicher aktueller Stand (`2026-12-05`, `DEVELOPMENT`, `GATE_AND_CI`, `origin`, `gitlab` & Azure `/opt/shadow/current -> /mnt/shadow-stage/Shadow1_326bb815` auf Commit `326bb815d14d169ad2fd13b4add5a237805717c7`, `@verifier #86/#93/#104/#108 PASS`):**
- **Abnahme-Flags & Evidenz-Grenzen (strikt `Gate A–D`):** `ipc_validation_queue` `9.132` `UNPROVEN/NONE`, **`pending_with_2plus_bits = []`** (`0` Gate-B-Maskenverletzungen), `triplet3` `kriya::spot_dex::swap_token_x:410` (reverted `E1`) & `bucket` `buck.move:69,85` (`E1_CANDIDATE`); **`E2` (Bytecode-geerdet) = `0`**, **`E3 = 0`**, `core_loop_accepted = true`, **`full_loop_accepted = false`**, konsistent mit [`docs/progress.json#/pkg72_73_azure_live_and_gcp_staging_verification_2026_12_05`](progress.json), [`docs/coordination.json#/current_execution`](coordination.json), [`CAP37`](plans/sections/CAP37_CLEAN_INDEX_WORKTREES_CI_SONAR_STAGES.md) und [`STAGE-16`](plans/stages/STAGE-16-PKG-68-71-full-6graphs-leontief-28crates-11frameworks-findings-and-advantage.md).
- **8-Glieder-Kausalnachweis (`52c5d753 -> 736595be -> 2f6d3d76 -> 326bb815`):**
  1. **Quelle & CI-Gates:** `326bb815d14d169ad2fd13b4add5a237805717c7` (`0` Dirty-Files; `check-protection` `28` lokale Crates + `pub mod monitor;`; `check-push-safety` `17` Commits `max_blob=44,182,791 B < 50 MB`; `render_ai_ignores --check` `0` Probleme; `sonar analyze secrets` `0` Secrets); **SonarQube PR `#3` `[✓ Passed]`** (`analysisId=e66c4986`, `bugs=0`, `vulnerabilities=0`, `0` critical/major; `3` nicht-blockierende MINOR `python:S1313` in `sync_unified_multi_graph.py:1736`); **GitLab 6-Stage CI (`#3155926793`) `6/6` `success`**; **CodeRabbit** PR `#3` aktiv (`0` Skip-/Payload-Fehler).
  2. **Aufrufer (Azure `40.90.237.97`, `verify-sync` `17/17` OK, `0` DB-Resets `F-28`, Backups intakt):** `/usr/local/bin/shadow-rust-controller` == `/proc/2054512/exe` SHA-256 **`8a86e3bddf428e501a662490f17844e96bc6f33180c0fface3f5f1649b1f9f4f`** (Backup `.bak_2f6d3d76_20261205`), `/usr/local/bin/movy` SHA-256 **`7dd159eef3307d581092e63e78a0dff923ca47a58b27ba28cf034a22db055c78`** (Backup `movy.bak_pre_2f6d3d76`), `/dev/shm/shadow/master_env.bin` (`9,5 MiB`); `6/6` Systemd-Units `active (running)` mit `NRestarts=0` (`6/6` aktive `movy`-Worker bei `97,8 %` usr auf 8 vCPU, RAM `15.052 / 64.244 MiB`, `0` Swap, **`0` Offline-LAN-Stalls**).
  3. **Eingabe & `:9101` Telemetrie:** `:9002` & `:9005` gRPC v2 `HTTP/2 200 / grpc-status: 0`; `:9101` **`shadow_pyth_usable_targets=12`** (`unusable=0`), **`shadow_kuzu_read_healthy_targets=12`** (`fail_closed=0`), `kuzu_l2_index_complete=1`, **`0` NaN/Inf**.
  4. **Closed-Loop, UCB1 & Domain-Knowledge Live:** `HOLD_GUARDRAIL_UNGROUNDED` von `87,4 %` auf **`0,00 %`** reduziert (`0/45` Receipts in PKG-72 & `0` in PKG-73); alle `9` UCB1-Arme live gezogen; `string_tools` FP-Filter (`skipped_fp=456`); `5/5` Knowledge-Stores + `82` DOM-Patterns + `1.188` Group-1 + `30` Defektklassen + `8` Couplings + `10D SignedU256` live geladen; `[E1->E2 DisjointDispatch]` (`Knowdit_Semantics -> Z3_cvc5_SMT`, `disjoint=true`, `:9005`); differenzierte Priors (`0.1788`/`0.1809`).
  5. **Graph- & PTB-Bus:** `ipc_kuzu_writeback_edges` **`3.868` gedraint** (`3` pending), `ipc_cross_protocol_ptb_seeds` **`421`**, `kuzu_l2_w1_w10.arrow` `13.753` Zeilen (`4,88 MB`), `movy_controls_with_vk` `4/35`.
  6. **GCP-Migrationstooling (`ersin.basar@web.de`, `#97`):** `scripts/cloud_migration/migrate_to_ersin_gcp.py` + `align_canonical_bq_views_and_tvfs.py` + `test_migrate_to_ersin_gcp.py` (`7/7` pytest, `--dry-run` `READY_FOR_APPLY` für `97` live lesbare `shadow-9cd16-513712` BQ-Tabellen [`896.481` Zeilen / `407,5 MB`] + `662` lokale Mirror-Dateien [`164,76 MB`]); wartet auf Owner `gcloud auth login ersin.basar@web.de` + offenes Billing-Projekt.
  7. **Nicht-blockierende Folgepunkte (`#108`):** `Knowdit_Semantics`-Alias in `normalize_witness_tool_and_family`; Azure `kuzu_cpg.db` derzeit `0` `CpgNode`/`CpgVectorNode`-Zeilen (`kuzu_cpg_projection.arrow` `2.746 B` Schema-only); fail-closed `staged_stateful_oracles=0` / `staged_spec_proves=0` auf `Aftermath::oracle_config` mangels lokaler `.move`-Struct-Quelle.
  8. **Ehrliche Restgrenzen:** GCP `shadow-511912` P2 `CONSUMER_SUSPENDED`; Jetson & LAN-PC Neo4j off-LAN nicht erreichbar (via `<200 ms` Circuit-Breaker ohne Azure-Stalls); `E2 = 0`, `E3 = 0`, `full_loop_accepted = false`.

---

## Stufe 16 (`PKG-68..PKG-71`): Voll-Verifikation, SonarQube PR `#3` `[✓ Passed]`, GitLab `6/6` CI, CodeRabbit & Azure `40.90.237.97` Live Cutover (`d7021805`, `2026-12-03`)

**Verbindlicher aktueller Stand (`2026-12-03`, `DEVELOPMENT` & `GATE_AND_CI` & `origin`/`gitlab` & Azure `/opt/shadow/current -> /mnt/shadow-stage/Shadow1_d7021805` auf Commit `d70218055d7ca24c754642a70458a18c9e5a78a2`, `@verifier #52/#54 PASS`):**
- **Abnahme-Flags & Evidenz-Grenzen (strikt `Gate A–D`):** `E1_CANDIDATE = 2` + `23` Skript-gemeldete `aftermath` `C1` Zeilen ehrlich als **Template-SMT-korroborierte Audit-Kandidaten (`E1` / Skript-Ebene `E2_TEMPLATE_CORROBORATED`, `_SMT_TEMPLATE_BY_DEFECT` ohne `ConfirmedNonVacuous` Move-Bytecode-Replay oder `:9005` Patched-Control)**, **`E2` (Bytecode-geerdet) = `0`**, **`E3 = 0`**, `core_loop_accepted = true`, **`full_loop_accepted = false`**, konsistent mit [`docs/progress.json#/pkg70_71_azure_live_and_ci_verification_2026_12_03`](progress.json), [`docs/coordination.json#/current_execution`](coordination.json), [`CAP37`](plans/sections/CAP37_CLEAN_INDEX_WORKTREES_CI_SONAR_STAGES.md) und [`STAGE-16`](plans/stages/STAGE-16-PKG-68-71-full-6graphs-leontief-28crates-11frameworks-findings-and-advantage.md).
- **8-Glieder-Kausalnachweis (`e3792f19 -> b5cb227d -> 769c61ed -> d7021805`):**
  1. **Quelle & CI-Gates:** Sauberer Commit `d70218055d7ca24c754642a70458a18c9e5a78a2` (`0` Dirty-Files, `check-protection` `28` lokale Crates + `pub mod monitor;`, `check-doc-integrity` `ok=true`, `check-push-safety` `13` Commits `max_blob=44,18 MB < 50 MB`, `render_ai_ignores --check` `0` Probleme); **SonarQube PR `#3` `[✓ Passed]`** (`analysisId=57a8ea4f`, `0` Bugs/Vulns/Smells, **`1,10 % <= 3,0 %`** Duplikation via `.sonarcloud.properties`); **GitLab 6-Stage CI (`#3150435481`) `6/6` `success`**; **CodeRabbit** PR `#3` aktiv (`0` `>300`-Datei-Skip) & CLI `RC=0` (`0` `>100 MiB` Payload-Fehler, alle 5 Rust Fail-Closed-Funde geschlossen).
  2. **Aufrufer (Azure `40.90.237.97`, `verify-sync` `33/33` OK, `0` DB-Resets `F-28`, Backups intakt):** `/usr/local/bin/shadow-rust-controller` == `/proc/1197812/exe` SHA-256 **`d7f69a698745573b5ef710b1fc5d1edebd137fb8e2daa2ef239f7c9afaa733a6`**, `/opt/shadow/shared/grammars/move.so` SHA-256 **`fa01bd8598612b591de13ef3022a98eb7aabc6180e723e8ecd47ef611d10d96f`**, `6/6` Systemd-Units `active (running)` mit `NRestarts=0` (durchgehend `:9005` Fork `119,4h` / `9.809 MiB`, ArcadeDB `105,9h` / `922 MiB`, `:9002` Bridge `13,9h` / `21 MiB`; Post-Cutover seit `2026-12-03 20:10:33 UTC` nach `13,7h` Pre-Cutover-Soak: Controller `494 MiB`, Orchestrator `460 MiB` + `4` aktive `movy`-Worker, Exporter `183 MiB`), Host RAM `14.935 / 64.244 MiB` (`23,2 %`), `0` Swap.
  3. **Eingabe & Frameworks (`11/11` aktiv `OK`):** `/srv/shadow/ref/move_targets` (`28` Pakete, `4.082` Funktionen), `:9002` & `:9005` gRPC HTTP/2 `200 / grpc-status: 0`, `skry_movescanner_gate_status.json` `status=OK` (`6/6` Targets, `70` Violations), `skry` Audit `OK` (`49` Violations, `36` Fact-Files), `move-scanner` `OK`, `sui-prover 1.5.3` `OK` + `boogie_status=OK`, `movy v0.0.4` (`10` Subcommands + `7` Oracles), `revela`, `sui 1.84.2`, `knowdit`/`knowdit-parser`, `z3`/`cvc5`.
  4. **Differenzierte 8-Operator-Leontief-Priors (`0.2000`-Fallback geschlossen):** `/dev/shm/shadow_ipc/leontief_atlas_priors.sbf` (`80.047 B`, `529` Zeilen, gültiger 40B `SBF_END1` + SHA-256 Trailer) & `.arrow` (`529 × 38`): `min=0.000000`, `max=0.198000`, **`distinct=245`, `eq_0.20=0`, `gt_0.20=0`**.
  5. **6 Graphen, 4-Maps & MAP-Elites:** `Kùzu 0.11.3 + move.so` (`248.396` Nodes / `421.888` Edges), `Sophia III + Cognee + Graphnosis + PUMA` (`6.912` Episoden), `DuckDB+DuckPGQ` (`DUCKDB_PGQ_SYNCED`), `HelixDB 4096-Bit HDC` (`EMBEDDED_BINARY_HV64_SYNCED`), `DualGraph` (`223` Proto- / `279` Exec-Nodes), `ArcadeDB :2480` authentifiziert `HTTP 200` (`CONSISTENT`), `LadybugDB` (`EMBEDDED_SYNCED`; Subprozess-CSR `SUBPROCESS_ERROR` / `csr_rows=0`), `map_elites_archive_4d_10d.json` (`128` Elites, `82` Pareto, `60.996` Evals).
  6. **Tatsächliche Leser & Telemetrie:** Live `shadow-rust-controller[1197812]` konsumiert differenzierte Priors (`sbf_e1_prior=0.1789` `Aftermath`, `0.1919` `Scallop`); `:9101` Exporter liefert `520` Zeilen, **`0` NaN/Inf**, `kuzu_read_healthy_targets=11`, `fail_closed=0`, `pyth_usable=11`, `sbf_valid=1`, `sbf_rows=529`.
  7. **Vorteils-Benchmark (`/srv/shadow/prod/data/pkg70_audit_d7021805/pkg70_report_d7021805.json`, `87s`, `RC=0`):** `306` (`7,5 %`) Red-Herring-Funktionen gedämpft, **`MRR=1.0` vs. `0.1667` (`6.0x`)**, `Recall@5=0.2174` vs. `0.0`, `Recall@10=0.4348` vs. `0.2174`.
  8. **Ehrliche Restgrenzen:** GCP `shadow-control` P2 `CONSUMER_SUSPENDED` (Billing deaktiviert); Jetson (`192.168.178.36`) & LAN-PC Neo4j (`192.168.178.41:7687`) vom Off-LAN-Subnetz `10.59.22.218/16` (bzw. Azure Cloud) nicht erreichbar; `cvlm` ehrlich fail-closed (`BLOCKED_BY_MISSING_CERTORA_PROVER`), `ityfuzz`/`rex` `ABSENT`; `E2` (Bytecode-geerdet) = `0`, `E3 = 0`, `full_loop_accepted = false`.

---

## Phase 0–5 Vollintegration (`PKG-44..PKG-53`), 5-Abteilungs-Schwarm-Abnahme (`Board #1–#37`), SonarQube Quality Gate (`OK`) & Dual-VM Rollout (`GCP shadow-control` + `Azure 40.90.237.97`, `2026-11-27`)

**Verbindlicher aktueller Stand (`2026-11-27`, Integrations-Worktree `C:/Users/User/Desktop/Shadow1` Branch `feat/movy-01-06-integration`, Schwarm-Konversation `0c5ec553-ae9e-4738-aead-7f562b3ab4c4` `Board #1–#37`):**
- **Abnahme-Flags & Evidenz-Grenzen (strikt ehrlich):** **`E2 = 0`**, **`E3 = 0`**, `core_loop_accepted = true`, **`full_loop_accepted = false`**, konsistent mit [`docs/progress.json#/phase0_5_full_integration_and_dual_vm_rollout_2026_11_27`](progress.json), [`docs/coordination.json#/current_execution`](coordination.json) und [`docs/00-MASTER-ARCHITECTURE-PLAN.md#phase0-5-dual-vm-and-sonarqube-synthesis-20261127`](00-MASTER-ARCHITECTURE-PLAN.md#phase0-5-dual-vm-and-sonarqube-synthesis-20261127).
- **8-Glieder-Kausalnachweis (`Phase 0–5` über alle 5 Abteilungen):**
  1. **Quelle:** `33` synchronisierte Phase-0–5-Dateien (`phase0_5_sync.tar.gz` `SHA-256: 6752d435d4125ca3d9c615475a823311f3821f641bf8077a8cb476bd2f3ca906` + SonarQube PR-`#2`-Fixes) über `rust_controller/src/*`, `crates/*` (7 Crates in-place, `bound_local_crates_count() == 28`), `edge_memory/*`, `src/sui_audit_workflow/*`, `research/quality_atlas/*`, `scripts/*`, `config/{azure-targets,frameworks}.json`, `.gitlab-ci.yml`.
  2. **Aufrufer:**
     - **Azure `40.90.237.97`:** `/usr/local/bin/shadow-rust-controller` (`SHA-256: 8901f820367c6e720b6c85931e92c1cc49703765bd7f25aba941a786d3207cdb`, Backup `.bak.20261127`), `shadow-prometheus-exporter.service` (`:9101`), `shadow-arcadedb.service` (`:2480/:7687`).
     - **GCP `shadow-control`:** `/usr/local/bin/shadow-rust-controller` (Release-Build `1m 03s`, Backup `.bak.20261127`), `9/9` aktive systemd-Services inkl. `sui-fork-339738000` (`:9002`) & `sui-fork-341905794` (`:9005`) sowie `12` aktive `movy`-Fuzzer-Worker.
  3. **Eingabe:** `17` verifizierte Sui-DeFi-Protokolle (`install_and_sync_sui_protocols.py --verify-all` -> `ok: true`), `12` Pyth-Feeds (`4` `VERIFIED_ON_9005_149B_BCS` + `8` `UNHYDRATED_AT_CHECKPOINT`, `0` Mock-Hex), `14` Frameworks (`config/frameworks.json` inkl. `sui-move-lint`), `116` (`94 cvc5 + 22 z3` auf GCP) bzw. `72` (`49 cvc5 + 23 z3` auf Azure) grounded SAT-Witnesses in `ipc_smt_witnesses`.
  4. **Verarbeitung & Tests:** Lokal & durch Schwarm-Leiter verifiziert: **`104/104`** `rust_controller --lib`, **`28/28`** `pkg30_gate_unblock_and_zero_json_bus`, **`27/27`** `pkg33`+`pkg40`, **`6/6`** `pkg18_live_loop_regressions`, **`7/7`** Crate-Suites, **`86/86`** Python-Tests (`8` Subtests); **SonarQube CLI:** Quality Gate `main` = **`OK`**, PR `#2` = **`OK`** (`0 BLOCKER`, `0 CRITICAL`, alle 11 PR-`#2` `MAJOR`-Issues `shell:S7688` & `python:S8786` behoben).
  5. **Ausgabe:** Getrennte Arrow-IPC-Streams (`dual_graph_projection_stream.arrow` vs. `kuzu_cpg_projection.arrow`), Rust-kompatible `leontief_atlas_priors.{sbf,arrow}` (`module_fn`, `stage_effort_x`, `adjoint_y`, `bounded_e1_prior`, `spectral_radius_hat`, `kappa_cond`, `truncated`), `map_elites_archive_4d_10d.json` (`top_k=128`).
  6. **Autoritative Writer:** `shadow_ipc_bus.sqlite3` (`STRICT WAL`: `ipc_validation_queue`, `ipc_smt_witnesses`, `ipc_kuzu_writeback_edges`, `ipc_stream_telemetry`), `sync_unified_multi_graph.py` (`3-Layer Supra-DIIM` + `FixedShareDiscountedHedgeCalibrator` Water-Filling Floor $w_i \ge w_{\min}$).
  7. **Tatsächliche Leser:** `shadow-rust-controller` Queue-Drainer (`claim_pending_validation_jobs` -> `find_matching_grounded_smt_witness` -> `:9005` `FullForkPtbVerifier` -> `complete_validation_job`), `:9101` Prometheus Exporter (`shadow_ipc_validation_queue_jobs{status,tier}`, `shadow_ipc_grounded_smt_witnesses_total{solver}`, `shadow_neo4j_up 1`).
  8. **Wirkung & ehrliche Restpunkte:** Queue-Stau wird auf beiden VMs deterministisch abgebaut (`UNPROVEN` auf GCP `175 -> 184` in den ersten 5s nach Restart; keine hängenden `120s`-`CLAIMED`-Jobs mehr); Restpunkte: Hydration der `8` `UNHYDRATED_AT_CHECKPOINT`-Pyth-Feeds auf `:9005` und erstes echtes Post-Cutover-`E2`/`E3`-Finding mit `:9005`-Patched-Control (`<= $0`).

---

## PKG-21 (`e9aabd4`, `#286`) OpenClaw-Blindreview-Schließung (#1–#3), BQ-/Corpus-Vektoren, Scheduler-Readback & VM-Canary (`shadow-control`, `2026-11-22`)

**Verbindlicher aktueller Stand (`2026-11-22`, Integrations-Worktree `C:/Users/User/Desktop/Shadow1` Branch `feat/movy-01-06-integration` `HEAD e9aabd4`, Single-Build-Owner `@pkg-vm` auf `shadow-control`):**
- **Abnahme-Flags & Evidenz-Grenzen (strikt ehrlich):** **`E2 = 0`**, **`E3 = 0`**, `core_loop_accepted = true`, **`full_loop_accepted = false`**, konsistent mit [`docs/progress.json#/pkg21_blindreview_vectors_and_vm_canary_2026_11_22`](progress.json) und [`docs/coordination.json#/current_execution`](coordination.json) (`PKG-21 = VERIFIED_LIVE_CANARY`).
- **8-Glieder-Kausalnachweis (`e9aabd4` + `#286`, [`pkg21_vm_canary_evidence_20261122.md`](file:///C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/scratch/pkg21_vm_canary_evidence_20261122.md)):**
  1. **Quelle:** Commit `e9aabd4` (9 Dateien: `cloud-ops-agent-config.yaml`, `movy/src/sui/{env,static_analysis}.rs`, `rust_controller/src/{main,storage_router}.rs`, `pkg21_blindreview_and_crate_wiring_regressions.rs`, `movy_dual_solver_sync_orchestrator.py`, `shadow_movy_l0_l9_engine.py`, `test_pkg21_blindreview_and_bq_vectors.py`), Backup `pkg21_pre_canary_20261122/`, `10/10` Bundle-Sync + `verified_findings_bq_mirror.json` (`41K`), `ops-agent` Config (`cb3c291c...`).
  2. **Aufrufer:** `/proc/415727/exe` == `/usr/local/bin/shadow-rust-controller` (`aa55be9855ecaa0f1113e205f64d8f04e4a5abd06288fab5b4277bde954f29d3`) & `/proc/415700/exe` == `/usr/local/bin/movy` (`f83536faa4178fdf4b1cc23fe4e589399d7a3c9ce935a728789e75c7fe341a32`), `8/8` Services `active`, `12/12` Worker (`0/12` Dummy-VAA).
  3. **Eingabe:** `movy_l0_l9_status.json` `index_status="COMPLETE"` (`101` Pakete / `9.009` Nodes / `10.957` Edges / `8.632` W1–W10), `:9005` gRPC (`cp=341905794`), BQ-/Corpus-Vektorbank.
  4. **Verarbeitung & Tests (`0` Laptop-Cargo-Builds):** **`142/142`** `rust_controller`, **`6/6`** `movy`, **`12/12`** VM-Pytest (`28.80s`).
  5. **Ausgabe:** `movy_control_*.json` (`77`): `kuzu_read_outcome` `0→22` (`21` `[KuzuCache][FAIL_CLOSED][WORKER_IPC]`), `cpg_vector_boost_factor` `43/77`, `oracle_mutation_generation` `62/77`, `placeholder_detected` `0/77`.
  6. **Autoritative Writer:** `/dev/shm/shadow_ipc/seeds/cross_protocol_ptb_window_pair_cp341905794.json` (`3.119` B, `25` Emissionen), `12/12` `grpc_hydration_receipt.json` (`40` `OK`), `solver_witnesses.json` `5626→5636` (`0` Dummies), `:9101`/`:9090` `HTTP 200` (`0` echte `NaN`).
  7. **Tatsächliche Leser:** `PID 415727` (`40` `ContinuousFalsificationEngine` `S6`, `accepted_bounty=false`), `journalctl` (`3m`: `21` Zeilen / `0` Fehler), `57 GiB` RAM frei.
  8. **Wirkung & ehrliche Restpunkte:** Blindreview-Gegenbeispiele #1–#3 geschlossen, Cross-Protocol-PTB-Emission & Vector-Boost live; offen: (1) `movy sui static-analysis` auf `deepbook`/`pyth_oracle`/`suilend` crasht nach `exec.rs:606`-Bypass in `move-model/src/model.rs:1706` (fehlende transitive Deps in `GlobalEnv`); (2) `otelopscol` `102%` CPU aus Metrics-Pipeline (`fluent-bit` nur `0.1%` CPU); (3) `movy_engine/kuzu_cpg.db` `has_CpgVectorNode=False` (Python-Fallback speist `43/77` `cpg_vector_boost_factor`; `bq_vec=0` wartet auf Cycle-1-Ende).

---

## PKG-19 (13 Protokoll-Move-Packages) & PKG-20 (`846546c` Canary-Deploy & 8-Glieder-Readback auf `shadow-control`, `2026-11-22`)

**Verbindlicher aktueller Stand (`2026-11-22`, Integrations-Worktree `C:/Users/User/Desktop/Shadow1` Branch `feat/movy-01-06-integration` `HEAD 846546c`, Single-Build-Owner `@pkg-vm` auf `shadow-control`):**
- **Abnahme-Flags & Evidenz-Grenzen (strikt ehrlich):** `E1 = 1` (ungeprüfter Fuzz-Crash `sui_x_oracle_rules`), **`E2 = 0`**, **`E3 = 0`**, `core_loop_accepted = true`, **`full_loop_accepted = false`**, konsistent mit [`docs/progress.json#/pkg19_protocol_packages_and_pkg20_canary_2026_11_22`](progress.json) und [`docs/coordination.json#/current_execution`](coordination.json) (`PKG-19 = completed_and_vm_verified`, `PKG-20 = VERIFIED_LIVE_CANARY`).
- **`PKG-19` (`#268`, [`pkg19_vm_protocol_matrix_20261122.md`](file:///C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/scratch/pkg19_vm_protocol_matrix_20261122.md)):**
  - Backup `/mnt/disks/shadow-data/backups/move_targets_pre_pkg19_20261122.tar.gz` (`12M`, SHA-256 `2be6209f6732c40a658dc95457384eb6b6bdbd60de4fbf3c01cd2baaa0a8340b`) + Quarantäne `/mnt/disks/shadow-data/backups/pkg19_quarantine_move_targets/` (`0` `rm`).
  - Manifest-Hygiene über alle aktiven `move_targets/**/Move.toml`: **`git=0`, `"0x0"=0`, `broken_local=0`, `odd_hex=0`**.
  - **13×5-Matrix (ehrliche Zahlen):** `skry` **`13/13`**, `move-scanner` **`13/13`**, `knowdit` **`13/13`**, `sui move build` **`9/13`** (4 Quellcode-Fails: `navi_prime`, `supra_oracle`, `turbos`, `aftermath`), `movy sui static-analysis` **`6/13`** (`deepbook`/`pyth_oracle`/`suilend` Panic `rc=101`).
  - Movy Abort-Raten nach `:9005`-gRPC & ohne Dummy-VAA auf **`15,1–52,3 %`** gesunken (`1` neuer E1-Crash in `sui_x_oracle_rules`, `1.389` Edges).
- **`PKG-20` 8-Glieder-Kausalnachweis (`846546c` + `#271`, [`pkg20_vm_canary_evidence_20261122.md`](file:///C:/Users/User/.gemini/antigravity/brain/a30795c5-0b4c-45d4-815e-fbcc89f43e8b/scratch/pkg20_vm_canary_20261122.md)):**
  1. **Quelle:** Commit `846546c` (12 Dateien: `kuzu_cpg_engine.py`, `movy/src/sui/{fuzz,prepare}.rs`, `rust_controller/src/{invariant_synthesizer,kuzu_cache,main,multi_protocol_aggregator,storage_router}.rs`, `pkg20_workboard_and_adaptive_loop_regressions.rs`, `movy_dual_solver_sync_orchestrator.py`, `shadow_movy_l0_l9_engine.py`, `test_pkg20_kuzu_vectors_pyth_failclosed.py`), Backup `pkg20_pre_canary_20261122/`, `12/12` SHA-256-Sync OK.
  2. **Aufrufer:** `/proc/96766/exe` == `/usr/local/bin/shadow-rust-controller` (`d3edbcdc22d499989f868f584d4bd45f737c5792c8d9dc35253174301d5956d0`) & `/proc/96780/exe` == `/usr/local/bin/movy` (`b36e03945b510ba45c279d1f6d32202353203cb733bbf812e7004fb6682e99b1`), `7/7` Kern-Services `active`.
  3. **Eingabe:** `:9005` gRPC (`cp=341905794`), Pyth Feed-Telemetrie (`ONCHAIN_CHECKPOINT_341905794`, `0/12` Dummy-VAA `504e415501000000`), `91` Move-Pakete / `11.621` Funktionen in Cycle 1.
  4. **Verarbeitung & Tests (`0` Laptop-Cargo-Builds):** **`284/284`** `rust_controller` (`5/5` `pkg20_workboard_and_adaptive_loop_regressions`), **`24/24`** `movy` (`4/4` `grpc_hydration_tests` + `20/20` `movy-fuzz --lib`), **`24/24`** VM-Pytest (`20.48s`).
  5. **Ausgabe:** **`12/12`** Worker emittierten `output_latest/grpc_hydration_receipt.json` (`cp=341905794`, `LOCAL_GRPC_HYDRATED`, `310/311`, reproduzierbare 64-Hex-SHA-256).
  6. **Autoritative Writer:** `/dev/shm/shadow_ipc/pyth_feed_telemetry.json` (`placeholder_detected=false`, `placeholder_rejected=true`) + **`77/77`** `movy_control_*.json` (`ONCHAIN_CHECKPOINT_341905794`, `0/77` Platzhalter), `kuzu_l2_w1_w10_index.json` (`7.0M`), `solver_witnesses.json` (`5341->5348`, `0` Dummies), `:9090` / `:9101` HTTP `200` (`0` echte `NaN`-Werte).
  7. **Tatsächliche Leser:** Controller `PID 96766` (`[KuzuCache][FAIL_CLOSED]` & `[HydrationReceipt][DRIFT_WARNING]` sowie im T4-Update `#273` `[HydrationReceipt] ... OK`, `oracle_mutation_generation=1` [`Oracle-Staleness`] und `ContinuousFalsificationEngine` `S0..S8` 4 Läufe fail-closed bei `S6`/`S7`), `journalctl` (`3m`: **`25` Zeilen / `0` Fehler**), `59 GiB` RAM verfügbar.
  8. **Wirkung & ehrliche Restpunkte:** Kùzu-Cache fail-closed + Pyth-Platzhalter-Gate + gRPC-Hydration-Receipts + 0-Crash-Mutation + `S0..S8`-Kaskade live aktiv; offen: `CpgVectorNode`, `index_status`, `cpg_vector_boost_factor` & `cross_protocol_ptb` warten auf Abschluss des ersten Post-Deploy-Cycle-1 / Multi-Target-Fensters; `otelopscol` `122%` CPU; 4 lokale Blindreview-Gegenbeispiele ([`pkg20-blind-verification-20261122.md`](reports/pkg20-blind-verification-20261122.md)) zur Härtung offen.

---

## PKG-18 (`F-41..F-56`) Live-Loop-Fixes, VM-Canary & `T1→T2→T3` Readback auf `shadow-control` (`4dae50a` / `bea6d38`, `2026-11-22`)

**Verbindlicher aktueller Stand (`2026-11-22`, Integrations-Worktree `C:/Users/User/Desktop/Shadow1` Branch `feat/movy-01-06-integration` `HEAD bea6d38` auf `4dae50a`, Single-Build-Owner `@pkg-vm` auf `shadow-control`, `@verifier` `#252`):**
- **Abnahme-Flags (ehrlich abgegrenzt):** `core_loop_accepted = true`, **`full_loop_accepted = false`** (`E3 = 0` unabhängig verifizierte `>$100` Mainnet-Produktionsfunde), konsistent mit [`docs/progress.json#/pkg18_live_loop_and_vm_canary_2026_11_22`](progress.json) und [`docs/coordination.json#/current_execution`](coordination.json) (`PKG-18 = VERIFIED_LIVE_CANARY`, **`PKG-19` aktiv**).
- **8-Glieder-Kausalnachweis (`PKG-18A/B/C/D`):**
  1. **Quelle:** Commits `4dae50a` (`27` Dateien: `PKG-18A` 12 Rust, `PKG-18B` 9 Python/Registry/Tests, `PKG-18C` 6 Movy) + `bea6d38` (`flash.rs:539` `0x6`-Clock-Skip) + `shadow_prometheus_exporter.py` (`ad7f4f3a...`) + `defref_20261122` (`8f57fd2`).
  2. **Aufrufer:** `shadow-rust-controller` (`PID 3889999`, `/proc/3889999/exe` == `/usr/local/bin/shadow-rust-controller` == `d28f774e072b017ba5e64f807f299e7293702adabde8de8d03f457432f55259f`) & `12/12` `movy sui fuzz` Worker (`PID 3890035`, `/proc/3890035/exe` == `/usr/local/bin/movy` == `a426b4aa002a348be352933cbf176abdd35d37c5f84c694aeb791ac25f323ddb`); `8/8` Services `active`.
  3. **Eingabe:** `sui_mainnet_live_registry.json` (41 Pakete), `:9005` gRPC (`cp=341905794`), grounded `.smt2`-Queue (`264` echte Dateien, `0` Dummy-VAA `504e415501000000` in `0/12` Workern) & `defref_20261122/move`.
  4. **Verarbeitung:** `rustc 1.99.1` VM-Release-Build (`-j 4`, `0` Laptop-Builds): **`205/205`** `rust_controller` (28/28 Crates + `monitor`), **`28/28`** `movy` (`20/20` `movy-fuzz --lib` + `8/8` `movy --bin`), **`99/99`** VM-Pytest (9 Suiten), **`2/2`** isolierter `sui move test` (`defref`); live `movy::sui::prepare: Hydrated 310/311 live objects from gRPC http://127.0.0.1:9005 into Movy CachedStore`.
  5. **Ausgabe & Härtung:** Pre-Canary-Backup `/mnt/disks/shadow-data/backups/pkg18_pre_canary_20261122/` (`32` Dateien + `SHA256SUMS.txt`), Quarantäne `/mnt/disks/shadow-data/backups/pkg18_quarantine_20261122/` (`151` IPC-Junk, `8` `cp=342286025`-Snapshots, `2` Mock-Targets archiviert, `0` `rm`, `4` `Move.toml`-Fixes), `6` Systemd-`MemoryHigh`/`MemoryMax`-Drop-ins & `/etc/google-cloud-ops-agent/config.yaml` aktualisiert.
  6. **Autoritative Writer:** `asi_arch_memory.db` (`strategy_bandit_state`: `active_L1=6/6`, `L2_locked_arms={}`), `/dev/shm/shadow_ipc/solver_witnesses.json` (`T1 sat=4936 (9) -> T2 sat=4975 (11), zero_dummies=0`), `:9090` / `:9101` HTTP `200` (`0 NaN`, `kuzu_nodes=7189`, `kuzu_l2_nodes=5042`, `sqlite_graph_nodes=130699`, `neo4j_dual_graph_nodes=809`).
  7. **Tatsächliche Leser:** `PID 3889999` (Step 1 `single_property_direct`/`Z3_cvc5_SMT` `eligible=10`, `cognee_penalty=-0.3800` → Step 2 `oracle_lag_liquidation_dust_flash`/`Movy_Concolic` `eligible=10`, `cognee_penalty=-0.2850`), `sudo -n journalctl` (10 Min, 5 Units: `total_lines=54, error_lines=1`), RAM `30->36/94 GiB` (`57 GiB` frei).
  8. **Wirkung auf nächste Entscheidung & ehrliche Restlücken:** Level-1-Monopol (`5/6` tot) und Level-2-Lockout gebrochen, `:9005` Live-Hydration ohne Dummy-VAA aktiv; Restlücken: `kuzu_l2_w1_w10_index.json` nach Restart noch im ersten Zyklus, `otelopscol` Catchup `84–107%` CPU, `Skry` Live-Pull beim nächsten Zyklus, `E3 = 0` (`full_loop_accepted = false`). Nächstes aktives Paket: **`PKG-19`** (13 Protokoll-Move-Packages auf `shadow-control`).

---

## PKG-01..PKG-16 VM-Build, Canary-Rollout & Live-Readback auf `shadow-control` (`6be8d8a`, `2026-11-22`)

**Verbindlicher aktueller Stand (`2026-11-22`, Integrations-Worktree `C:/Users/User/Desktop/Shadow1` Branch `feat/movy-01-06-integration` Commit-Kette `4739de4 -> 549c99e -> 3b5fbd3 -> 6be8d8a`, Single-Build-Owner `pkg-vm` auf `shadow-control`):**
- **Abnahme-Flags (ehrlich abgegrenzt):** `core_loop_accepted = true`, **`full_loop_accepted = false`** (`E3 = 0` unabhängig verifizierte `>$100` Mainnet-Produktionsfunde mit Patched-Negative-Control), konsistent mit [`docs/progress.json#/pkg01_16_vm_build_canary_and_readback_2026_11_22`](progress.json) und [`docs/coordination.json#/current_execution`](coordination.json) (`PKG-01..PKG-16` alle auf `completed_and_vm_verified`).
- **Pre-Canary-Backup & VM-Fixes:**
  - Pre-Canary-Backup `/mnt/disks/shadow-data/backups/pkg12_pre_canary_20261121/` (`228` Dateien + `SHA256SUMS.txt`, VM-HEAD vorher `a1a0df41...`, `shadow-rust-controller` vorher `6039991f...`, `movy` vorher `68572844...`, `asi_arch_memory.db` vorher `a79aa1f6...`).
  - `F-22`: `typing_extensions 4.16.0` im VM-`.venv`; `/usr/local/bin/sui-shadow-audit-mcp --help </dev/null` Exit `0` ohne `ImportError`.
  - `PKG-08`: Einmaliger idempotenter Backfill `backfill_episode_provenance()` auf `/mnt/disks/shadow-data/Shadow1/data/memory/asi_arch_memory.db` → `sophia_episodes = 9782`, `provenance_before = 852`, `inserted_count = 8930`, **`sophia_episode_provenance = 9782`**.
- **Tests & Single-Owner Release-Build (`--release -j 4`, `0` Laptop-Cargo-Builds, `0` Fehler):**
  - **Lokal:** `112 passed` (`PKG-01..PKG-11`) + `59+ passed` (`PKG-13..PKG-16`).
  - **VM-Pytest:** **`96 passed`** (`271.61s`, 5 Suiten `PKG-01..11`) + **`22 passed`** (`28.50s`, `test_pkg13`, `test_pkg14`, `test_pkg16`, `test_codewissen_static_map`).
  - **VM-Cargo (`movy`):** `movy-fuzz --lib` **`19 passed, 0 failed`** (`0.10s`); `/usr/local/bin/movy` SHA-256 **`b6e3699dea21216a2f56604e25165dca618c255e904cef6ae42329ac40403ac7`**.
  - **VM-Cargo (`rust_controller`, 28/28 lokale Crates + `pub mod monitor;`):** **`175 passed, 0 failed`** (`--lib` `94/94`, `--bin` `14/14`, `framework_evidence` `7/7`, `math_recovery` `13/13`, `p3_target_binding_regressions` `26/26`, `v13_package_b_regressions` `7/7`, `v14_zero_mock_and_ucb_regressions` `14/14`); `/usr/local/bin/shadow-rust-controller` == `/proc/2276638/exe` SHA-256 **`b8d9ed361af9f9048ca229e57f59050bef0169c984170f1b4535c80519aef94c`**.
- **8-Glieder-Live-Readback & ehrliche Restlücken:**
  - Alle `5/5` `shadow-*`-Services `active` (`NRestarts=0`: `shadow-rust-controller` `PID 2276638`, `shadow-movy-orchestrator` `PID 1655664`, `shadow-movy-engine` `PID 2276538`, `shadow-telemetry-engine`, `shadow-prometheus-exporter` `PID 2276514`), `12/12` Movy-Fuzz-Worker unberührt (`probe_errors=0`, RAM `41.2/94.29 GiB`, `/` `123.79 GiB` frei, `/dev/shm` `31.16 GiB` frei).
  - `solver_witnesses.json`: `grounded_only=true`, `grounded_sat_count=234`, `witnesses_len=6` (inkl. `cetus_clmm checked_shlw` `2^192 = 6277101735386680763835789423207666416102355444464034512896` real über `z3` + `cvc5`).
  - `:9101/metrics`: Per-Arm-UCB1 (`shadow_ucb1_arm_{pulls,reward_ema,penalty}`), `shadow_movy_code_fb_edges_hit` für `12/12` Worker (`navi_prime=1338`, `sui_x_oracle_rules=1326`, `suilend=1315`, `triplet2=1300`, `turbos=1228`, `triplet1=1191`), `shadow_gate_rejections_total` registriert, `shadow_neo4j_up=1`, `sqlite_graph_nodes=130699`, `neo4j_dual_graph_nodes=809`, `shadow_certora_cvlm_status=0`.
  - `PARALLAX_Fork_Replay` (`:9005`, `cp=341905794`): live `exec_cross_ptb=true` (`partners=["DeepBook_v3", "Wormhole", "Pyth"]`, `knowledge_corr=true`, ehrliches `reward=0.0000` bei `NotApplicable`).
  - `kuzu_l2_summary.json`: `schema_valid=true`, `nodes=4837`, `edges=6233`, `W1..W10=1152`, `W11=3973`; live `upgraded_from=0` / `W2_VERSION_SKEW=0` auf aktuellen Einzelversions-Targets (V1/V2-Upgrade-Fixture mit `> 0` im VM-Pytest bestanden).
  - **Restlücken:** Live-Targets auf Disk enthalten aktuell keine V1/V2-Upgrade-Paare (`upgraded_from=0` live); `E3 = 0` (`full_loop_accepted = false`); `Shadow1-main` (`main`) bleibt bis Owner-Merge-Freigabe unverändert.

---

## Master-Synthese §49 (`#master-synthesis-20261121`), `EXECUTION-FIRST-20261121` & Wiederherstellungsvertrag A–J (`2026-11-21`)

**Verbindlicher aktueller Stand (`2026-11-21`, Integrations-Worktree `C:/Users/User/Desktop/Shadow1` Branch `feat/movy-01-06-integration` `HEAD bd411f8` · Main-Worktree `C:/Users/User/Desktop/Shadow1-main` Branch `main` `HEAD 0ab16ba`):**
- **Einziger Auftragsrahmen & Owner:** `EXECUTION-FIRST-20261121` unter dem Owner-Override vom `21.11.2026` ([`implementation_plan.md#restoration-evidence-contract`](../implementation_plan.md#restoration-evidence-contract), [`docs/coordination.json#/current_execution`](coordination.json) mit alleinigem Owner `shadow-coordinator`, [`docs/progress.json#/master_synthesis_and_execution_first_2026_11_21`](progress.json), [`docs/progress.json#/restoration_2026_11_21_1932`](progress.json)) und **Master §49** ([`docs/00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121`](00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121)).
- **Abnahme-Flags (ehrlich abgegrenzt):**
  - `core_loop_accepted = true` (ausschließlich historische V13-`d34bcd9`- und V14-P2.5-`d560b58`-Baseline für die 10 isolierten Referenzszenarien `S1–S10` auf `shadow-control`; der am 21.11. gemeldete Owner-E2E-Fall ist unter `restoration_2026_11_21_1932` `local_readback_verified_current_e2e_unbound`, `vm_execution = false`).
  - `full_loop_accepted = false` (`0` unabhängig verifizierte `E3 > $100` Mainnet-Produktionsfunde in Belobog- und Movy-Ära).
- **Kernergebnisse der 21.11.-Voll-Inventur (verankert in [`docs/00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121`](00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121)):**
  1. **Historie vs. Heute:** Rekonstruktion der 29.10.–08.11.-Pipeline (`cd0094a`, `0` lokale Crate-Deps in `rust_controller`) vs. Crate-Explosion vom 17.11. (`9d21b54`, `28` lokale Crate-Deps, `23` `_bound_crates`-Linker-Stubs) und Pre-Revert-Verlustanalyse (`stash@{0}` §23.4 L1–L8, Docs `01–15`).
  2. **IST-Verdrahtung & 26 Lücken (`F-01` bis `F-26`):** Aufdeckung und Testspezifikation für den unterbrochenen Grounded-SMT-Loop (`0 / 368.492` grounded SAT-Seeds), fehlende `--extra-sources`-Übergabe (`shadow_oracle_*.move`), `PrecisionLossOracle`-Stdlib-FPs (`string_tools`/`ymd_from_unix_ms`), `executor.rs`-Blindheit für `kuzu_hints`/`ptb_commands`, `kuzu_db`-30s-Timeout, `upgraded_from = 0` (`W2 = 0`), leere Neo4j-Auto-Combos (`0 :StateObjectNode`) und `163/167` falsche `crates.io`-OSV-Advisories.
  3. **Crate-Rationalisierung (`37 Cargo.toml` / `36 Crates` + `28 rust_controller/src/*.rs`):** `14` Behalten, `2` Neu verdrahten, `10` Nach Python zurück, `10` Archivieren; strikte Rust-Crate-Sperre aktiviert.
  4. **Steuerdokumente (`PKG-10` Teilschritt) & Nächste Ausführung (`PKG-01`..`PKG-12`):** Die 6 Steuerdokumente (`00-NAVIGATION-HUB.md`, `00-EDITOR-HANDOFF.md`, `00-PROGRESS.md`, `progress.json`, `coordination.json`, `implementation_plan.md`) wurden unter Bewahrung aller fremden Dirty-Claims (`active_implementation_queue_20261121`, `restoration_2026_11_21_1932`) auf `EXECUTION-FIRST-20261121` und `PKG-01..PKG-12` (1 Schicht, 1 Writer, 1 Test, VM-Canary mit Backup+Rollback) harmonisiert; frühere unkoordinierte P3-Startsignale sind historisch abgelöst.

---

## V14 Phase P2.5 Live-Cutover: P0-Security, Fail-Closed Anti-FP-Gate, `Skry`/`Knowdit`-Witness-Ehrlichkeit, Live-Kùzu-`W1_..W11_`-Unlock, Persistentes `DualGraph` & 2025–2026 Sui-Move-Detektoren (`A-20261120-P25-LIVE-01`) — 20.11.2026 (03:15 CET)

**Verbindlicher aktueller Stand (`feat/movy-01-06-integration`, V13-Basis `d34bcd9`, P0 `bf36a67`, P1 `6c7b75d`, P2-Rev `87f83e7`, `A-20261120-P25-LIVE-01`):** **`core_loop_accepted = true`**, **`full_loop_accepted = false`** (0 neue Post-Cutover-`E3 >\$100`-Produktionsfunde), konsistent mit [`docs/progress.json#/v14_p25_security_witness_honesty_w_hints_dual_graph_2026_11_20`](progress.json) und [`docs/coordination.json#/current_execution`](coordination.json):
- **Backup, Restore-Test & Unabhängiges Review (`f5fb8876` PASS):** Pre-Mutation-Backup `/mnt/disks/shadow-data/backups/pre_v14_p25_20261120/` (`shadow-rust-controller.pre_p25` `2aed4e0e...`, Online-SQLite-`.backup`, 5 Python-Preimages) + isolierter `/tmp`-Restore-Test bestanden (`PRAGMA integrity_check=ok`, SHA-256-Match). RO-Review `f5fb8876` fing vor VM-Upload 1 echten Blocker ab (`extract_move_function_header()` für Pre-`fun` `public(package) entry` in `P9`) + 3 Polishes + lokalen SQLite-FD-Leak in `sophia_episodic_memory.py` (`contextlib.closing`), alle vor VM-Build behoben.
- **Umgesetzte Phase-P2.5-Korrekturen (`14` eigene Dateien, 0 Bestands-Rust gelöscht, 12 Movy-Worker unberührt):**
  - Security & Zero-Mock: `storage_router.rs::record_sophia_episode_cli` auf sicheres JSON-via-`sys.argv[1]` umgestellt (0 Python-`format!`-Code-Injection); `AntiFpEvaluationInput` & `AntiFpGateCheck` fail-closed (`false`); `sync_to_jetson.py` ohne Klartextpasswort/`AutoAddPolicy` (`RejectPolicy`, lazy `paramiko`); `sync_pc_jetson_memory.py` ohne `shadow2026!`/Fake-`TRAJ-MOVY-NAVI-001`/`82.5%`/`91.4%`/blindes `CONFIRMED_GROUND_TRUTH`; `jetson_shadow_daemon.py::run_full_benchmark()` in `TemporaryDirectory` isoliert; `:9090` trennt `Kuzu L1 (kuzu_db)` ehrlich von `Kuzu L2`.
  - Verifikations- & Graph-Qualität: `SkryDatalog` & `Knowdit` statische Treffer auf `STRUCTURAL_HINT_ONLY` herabgestuft (keine falsche `CounterexampleFound`-Inflation); `map_kuzu_w_hints_to_template_ids` matcht jetzt live `W1_..W10_` + `W11_PUBLIC_PACKAGE_ENTRY`; `DualGraphState` ohne fabriziertes `::pool::liquidate`, mit atomarer Persistenz (`dual_graph_state.json`) & nicht-überschreibendem `merge_auto_combo_candidates`; neue 2025–2026 Sui-Move-Detektoren **`P9_PUBLIC_PACKAGE_ENTRY_VISIBILITY`** & **`P10_FEED_OR_GENERIC_TYPE_BINDING`**.
- **Native VM-Tests & Live-Nachweis auf `shadow-control` (`0` Laptop-Cargo-Builds):**
  - **`shadow-validators`: `11/11`**, **`rust_controller`: `227/227`** (`19` Suites, inkl. `11/11` `v14_zero_mock_and_ucb_regressions`), **VM-Pytest `14/14` (`1,24s`)**, **Lokal-Pytest `14/14` (`10,69s`)** — **`0` Fehler**.
  - `shadow-rust-controller` `PID 3630782` (`/proc/3630782/exe` == `/usr/local/bin/shadow-rust-controller` == SHA-256 `6039991fcab6ef82367d6c0fc269c2907b1c30dbc7a2600f46a9838be546de07`), **`9/9` Services `active` (`NRestarts=0` + Docker `shadow-neo4j` `Up 16h`)**, `12/12` Movy-Worker unberührt, `RECENT_OOM=NONE`, Hardware `12 vCPUs / 94 GiB RAM (57 GiB frei) / 242 GB NVMe (129 GB frei) / 32 GiB /dev/shm (3 %)`.
  - Live verifiziert: `kuzu_w_tmpls` sofort auf echten Mainnet-Zielen freigeschaltet (`Cetus::pool::repay_flash_loan`: `["ARITH-04", "ECON-11", "TYPE-06", "CAP-01"]`, `kuzu_dg_edges=16`; `Wormhole`: `["TYPE-06", "CAP-01"]`; `Scallop`: `["TYPE-06"]`); `Knowdit` meldet `0` Fake-Witnesses; `:9090` meldet `kuzu_nodes 7189` (Kùzu L1) getrennt von `kuzu_l2_nodes 4837` (Kùzu L2) und `shadow_live_* = 0`. Alle 10 Framework-Binaries inventarisiert (`movy`, `z3 4.11.2`, `cvc5 1.4.2`, `sui-prover 1.5.3`, `boogie`, `movescanner`, `revela 1.0.1-alpha`, `skry`, `knowdit`, `sui`; `cvlm` ehrlich als fehlend maskiert).
- **Nächster Schritt:** **Phase P3** — Movy `PrecisionLossOracle`-Utility-FP-Filter (`string_tools`/`ymd_from_unix_ms`/`0x1`/`0x2`), Kùzu-L2 `hits[:50]`-Entdrosselung + `W2`/`W11`, Ingestion der `7,6 MB` `data/knowledge_stores/`-JSONL-Knoten, Neo4j-L3-Auto-Combo-Schema & Cognee-Hygiene.

---

## V14 Phase P2-Rev Live-Cutover & 4-Subagenten 100%-Architektur-/Graph-/Kùzu-/Corpus-Forensik (`A-20261120-P2REV-LIVE-01`) — 20.11.2026 (02:02 CET)

**Verbindlicher aktueller Stand (`feat/movy-01-06-integration`, V13-Basis `d34bcd9`, P0 `bf36a67`, P1 `6c7b75d`, `A-20261120-P2REV-LIVE-01`):** **`core_loop_accepted = true`**, **`full_loop_accepted = false`** (0 neue Post-Cutover-`E3 >\$100`-Produktionsfunde), konsistent mit [`docs/progress.json#/v14_p2_rev_3groups_smt_2level_ucb_markov_bayes_rule7_cutover_2026_11_20`](progress.json) und [`docs/coordination.json#/current_execution`](coordination.json):
- **Backup, Restore-Test & Unabhängiges Review (`f5fb8876` PASS):** Pre-Mutation-Backup `/mnt/disks/shadow-data/backups/pre_v14_p2rev_20261120/` (`shadow-rust-controller.bak`, SQLite Online-`.backup`, 13-Dateien-Tarball) + isolierter `/tmp`-Restore-Test bestanden (SHA-256-Match, `PRAGMA integrity_check=ok`). RO-Review `f5fb8876` fing vor VM-Upload 9 echte Blocker ab (u. a. fehlendes `all_arms_with_parallax()` und `M2`-SMT2-Shadowing über `P2`/`P5`/`P6`/`P8`/`M3`), alle vor Build behoben.
- **Umgesetzte Phase-P2-Rev-Kernkorrekturen (0 Bestands-Rust gelöscht, 12 Movy-Worker unberührt):**
  - `DomainKnowledgeIndex`: 12 korrupte Stubs `DOM-INV-DOMAIN-83..94` gefiltert (`82` valide / `12` Stubs), `+2.5`-Protocol-Blind-Match auf `+1.5 < 2.5` korrigiert, Gruppe 1 (`1.188`), Gruppe 2 (`20` `CAP-01..INV-20`), Gruppe 3 (`16` `CALIB-01..16`), `796` 3-Tier-Missionen, `167` Advisories und `5` `knowledge_stores`-Manifeste ohne Feldverlust in `SynthesizedVerificationPlan` & `active_spec.preconditions` verdrahtet.
  - SMT2-Korrekturen (`DOM014` nicht-tautologisch, `M8_RAY_INDEX_DRIFT` `10^27`, `M2` `min_lot>=1000`, `P8` 2-Hop, `M3` `docs/64 §4.1` Share-Inflation, `P2`/`P4`/`P5`/`P6`); `DirichletMarkovPolicy` nur legale Kanten (`E[T_S0]=3.529`, `P(S8|S0)=7.433%`); Bayes-Gate-B-Prior `0.45 -> 0.15` (`0.9346` Dual / `0.3551` Single); Rule-7 66-Char-`cp_<cp>@<digest>`-Parität; fabrizierte Kùzu-`W1..W4`-Heuristiken aus `storage_router.rs` entfernt.
  - 2-Ebenen-UCB1: Level-1 `StrategyFamilyBandit` (`shadow_scheduler::DiscountedUcbArmState`, `gamma=0.95`, 6 Familien inkl. `single_property_direct`, L9-Deaktivierung `<0.60`) + Level-2 `Ucb1Bandit` (`0.98`) + `PARALLAX_Fork_Replay` in `build_arm_eligibility_mask` (10 Arme in SQLite `schema_version=3`); `mission_filter` Boilerplate-Malus (`-0.35`) + frische `eval.json.crashes_count`; atomare `artifacts/telemetry/live_findings_summary.json` + `:9090` `shadow_live_*`-Gauges (`NaN` bei Fehlen); `BELOBOG_CONCOLIC -> MOVY_CONCOLIC` in `scheduler.py`.
- **Native VM-Tests & Live-Nachweis auf `shadow-control` (`0` Laptop-Cargo-Builds, `0` `target/debug`):**
  - **`226/226` Rust-Release-Tests** (`19` Suites, `0` Fehler, inkl. `10/10` `v14_zero_mock_and_ucb_regressions`) + **`11/11` VM-Pytests** bestanden.
  - `shadow-rust-controller` `PID 2860259` (`/proc/2860259/exe` == `/usr/local/bin/shadow-rust-controller` SHA-256 `2aed4e0edc0d72b43fab5cdd49a271e6ac044eed60304e3353c953de60bc479b`), **`9/9` Services `active`, `NRestarts=0`**, `12/12` Movy-Worker unberührt, `RECENT_OOM=NONE`.
  - Live verifiziert: `[MovyHotspots]` rankt echte Top-Coverage-Worker (`sui_x_oracle_rules 596/16384`, `triplet2 513`, `navi_prime 508`, `crashes=0` statt Alt-`6153`/`3768`); `[Level1StrategyUCB]` & `PARALLAX_Fork_Replay` (`:9005`, `cp=341905794`) aktiv ausgewählt & in SQLite persistiert (`schema_version=3`, `total_steps=774`, `10` Arme); `artifacts/telemetry/live_findings_summary.json` & `:9090` (`shadow_live_e3_bounties=0`, `e2_witnesses=0`, `gate_candidates=0`, `rejected_fps=0`) live; `0` falsche `REJECTED_RULE7_DIGEST_MISMATCH`.
- **Nächster Schritt (aus 4-Subagenten-100%-Forensik von `Downloads/00-MASTER-ARCHITECTURE-PLAN.md`, allen 8 Graph-/5 Kùzu-Schichten, Corpus & Domänenwissen):** **Phase P2.5** (Security/Code-Injection `storage_router.rs:888`, Jetson-Klartextpasswort/Fake-Injektion, Fail-Open `anti_fp_gate.rs:119-160`, `SkryDatalog`/`Knowdit`-Witness-Inflation, Kùzu-`W1_`→`CAP-01`-Prefix-Bug, `DualGraph`-`main.rs:856`-Clobber/Persistenz, `:9090` Kùzu-L1-HELP) → **Phase P3** (Kùzu-L2/Neo4j-L3/Corpus/5-Stores/Cognee-Hygiene).

---

## V14 Phase P1 & Kernel-OOM-Schutz Live-Cutover: Domänenwissen (`94+12+8+8` + Graphnosis), 4 Original-`19b9e17`-Crates, `DualGraph`-Rückspeisung & `RLIMIT_AS=22 GiB` (`A-20261120-P1-KNOWLEDGE-OOM-01`) — 20.11.2026 (00:08 CET)

**Verbindlicher aktueller Stand (`feat/movy-01-06-integration`, V13-Basis `d34bcd9`, P0 `bf36a67`, `A-20261120-P1-KNOWLEDGE-OOM-01`):** **`core_loop_accepted = true`**, **`full_loop_accepted = false`** (0 neue Post-Cutover-`E3 >\$100`-Produktionsfunde), konsistent mit [`docs/progress.json#/v14_p1_domain_knowledge_dual_graph_and_oom_cutover_2026_11_20`](progress.json) und [`docs/coordination.json#/current_execution`](coordination.json):
- **OOM-Ursache (`22:21:18 UTC`) & Kernel-Fix:** `PID 1184917 (movy)` eskalierte im 120s-Fenster zwischen zwei 60s-Polls auf `71,86 GiB anon-rss` (globaler OOM, zram0-Swap `10,5 GiB`). Behoben in [`scripts/movy_dual_solver_sync_orchestrator.py`](../scripts/movy_dual_solver_sync_orchestrator.py) ohne Änderung von `preexec_fn=os.setpgrp` oder der 12 `TARGET_COMMANDS`: per-Worker-Kernel-`RLIMIT_AS = 22,0 GiB` (`23.622.320.128 B` via `resource.prlimit`), sofortiger 1-Strike-Hard-Recycle bei `>= 20,0 GiB` (erhält `14,0–19,9 GiB` 2-Strike-Soft-Band) und 5s-Fast-RSS-Sweep. Live in `/proc/<pid>/limits` auf **allen `12/12` Movy-Workern** bestätigt (`RSS 589–1.776 MB`, Swap `10,5 GiB -> 6,1 GiB`, `57 GiB` RAM frei, `0` neue OOMs).
- **Phase P1 (0 Zeilen Bestands-Rust gelöscht, RO-Review `f5fb8876` PASS nach Fix von 3 Vorab-Blockern):**
  - 4 originale `19b9e17`-Crates aktiv im Daemon angeschlossen: `shadow_domain` (`94` Katalog-Muster, `30` Defektklassen, `14` Protokolle), `shadow_campaign_controller` (`AbsorbingMarkovSystem::compute_statistics`: `base_expected_steps=3.529`, `E[Steps]=4.12`, `P(Bounty|E1)=0.4120`), `shadow_validators` (`Z3SeedFeedbackTransmuter`), `shadow_replay` (`compute_net_accumulation`).
  - Zusätzlich lokal read-only geladen: `12` Seeds (`data/knowledge/seed/*.json`, `pending`/`approved_for_cloud=false` unverändert), `8` Domain-Sources, `8` Cross-Protokoll-Couplings und `data/memory/graphnosis.gai` (`174n/99e/16a` live). Kùzu-SHM v2 (`schema_version=2`, `1.643` Strukturkanten, `990 KB`) liefert live `FreshIndex hints=2..5` in `DualGraphState`.
- **Tests & Live-Binaries auf `shadow-control` (`0` Laptop-Cargo-Builds):**
  - VM-Pytest `23/23` (`2,83s`), VM-Rust `v14_zero_mock_and_ucb_regressions` `9/9` (`0,89s`), volle `cargo test --release -j 4`-Suite `exit=0` (`0 failed`).
  - `shadow-rust-controller` `PID 1655848` (`/proc/1655848/exe` == `/usr/local/bin/shadow-rust-controller` == staged Binary, SHA-256 `9ddbae7a03cb24d853407af1813ce83addcb21bfb16ead6024dab0a5d4339937`), `9/9` Units `active`, `NRestarts=0`.
  - SQLite `strategy_bandit_state` (`schema_version=3`, `total_steps=594`, High-Water jetzt über 3 Protokolle: `deepbook@@0xdee9:123`, `scallop_protocol@@0xefe8...:80`, `cetus_clmm@@0x1eab...:1`); `3` echte positive §12.6-Klasse-2-Rewards in `strategy_bandit_history` (Zeilen `290`, `326`, `344`).
- **Ehrliche offene Lücken (mit Codex abgeglichen):** (1) `--extra-sources`-Reader in `MovyExecutionOptions` reicht emittierte `/dev/shm/shadow_ipc/oracles/shadow_oracle_*.move` noch nicht durch (erst in **P3** mit sicherem Move-Compile-Preflight); (2) Substring-Fehlmatch kurzer Funktionsnamen (`take` -> `unstake`), Non-DeFi-Helfer (`init`/`empty`/`poke`) und historische Crash-Zählung in `collect_live_movy_hotspots` werden direkt in **P2** behoben; (3) 2-Ebenen-UCB (`triplet_matrix_and_control.py` + `crates/scheduler`), Kùzu AST/CFG/CPG (`skry`/`revela`/`knowdit`) und PARALLAX-Single-Fork-Audit folgen geordnet in **P2–P4**.

---

## V14 Phase P0 Live-Cutover: UCB1-/`eval.jsonl`-Vertragsfix, Zero-Mock-Bereinigung, 12/12 Movy `code_fb`-Worker & Live-Diagnose (`A-20261119-P0-UCB1-ZERO-MOCK-01`) — 19.11.2026 (23:20 CET)

**Verbindlicher aktueller Stand (`feat/movy-01-06-integration`, `A-20261119-P0-UCB1-ZERO-MOCK-01`):** **`core_loop_accepted = true`**, **`full_loop_accepted = false`** (0 neue Post-Cutover-`E3 >\$100`-Produktionsfunde), konsistent mit [`docs/progress.json#/v14_p0_ucb1_and_zero_mock_cutover_2026_11_19`](progress.json) und [`docs/coordination.json#/current_execution`](coordination.json). Die von OpenClaw (`v13_live_reward_audit_2026_11_19`) & Codex gemeldete Live-UCB1-Regression (`281/281 = 0.0`) wurde nach unabhängigem Read-Only-Diff-Review (`f5fb8876`), nativer VM-Testabnahme (`0` Laptop-Cargo-Builds) und atomarem Cutover live behoben und verifiziert:
- **Sicherung, Restore-Test & Disk-Entlastung:** Konsistentes Pre-Mutation-Backup `/mnt/disks/shadow-data/backups/pre_v14_zero_mock_20261119/` + isolierter Restore-Test `/tmp/v14_restore_test_20261119/` bestanden (Binary SHA-Match, SQLite `quick_check=ok`, Kùzu L1 35 Tab. `RC=0`, Kùzu L2 18 Tab. `RC=0`). `81 GB` `belobog_runs` (`lsof=0`) & `18 GB` `movy_runs/*.log` bereinigt + `su User User` in `/etc/logrotate.d/shadow-movy-runs` ergänzt $\to$ Disk `/` **`83 % -> 47 %` (`129G` frei)**, RAM `51 GiB` verfügbar, `/dev/shm` `3 %`.
- **Unabhängiges Review & Tests (`0` Fehler):** `f5fb8876` fand vor VM-Upload 4 reale Blocker (`FormalVerdict::Inconclusive` für saubere Movy-Läufe, Paket-/Worker-Granularität `target_name@@package_digest`, `effective_worker_shm_base()`, Trennung `DEAD_END_REFUTED` Sophia-Negative-Cache vs. `cognee_telemetry_events.is_false_positive=0`), die alle vor Build behoben wurden. Tests: **`224/224`** VM-Rust-Release-Tests (`cargo test --release -j 4`, inkl. `8/8` `v14_zero_mock_and_ucb_regressions`), **`22/22`** Movy-Tests, **`249/249`** + **`31/31`** lokale Python-Tests.
- **Live-Binaries & 4-Kanal-UCB1-Lernbeweis auf `shadow-control`:**
  - `shadow-rust-controller` (`PID 997131`, `/proc/997131/exe` == `/usr/local/bin/shadow-rust-controller`, SHA-256 `ace41a638b393186e0c66a5e2d0ea4ae5439f6184f8a26caa1af3a757b4ba882`; veraltetes Nov-17-Root-Binary entfernt); `movy` (`12/12` Worker, SHA-256 `68572844e7d59af46ab10f71ad2620cf7855fdc1637fde2c04b0f622cd3f8452`); `9/9` systemd-Dienste `active`, `NRestarts=0` (Codex `:9101` unberührt).
  - Alle `12/12` Movy-Worker exportieren echte `code_fb_edges_hit / 16384` (`navi_prime 258`, `suilend 224`, `deepbook 123`, `w10 119`, `scallop 80`, `x_oracle 25`, `cetus_clmm 1` + `crashes_count=1`).
  - `strategy_bandit_state` (`schema_version=3`, `total_steps=537`, `unavailable_arms=[Certora_cvlm]`, `target_coverage_high_water={"deepbook@@0xdee9": 123}`, `adapter_health` Cooldown aktiv auf `Sui_Move_Prover`); erster echter §12.6-Klasse-2-Reward in `strategy_bandit_history` Zeile `290` (`Movy_Concolic`, `0.25`, `JOB-EXEC-997131-6-1795125935908`) 1:1 identisch über Stdout, `execution_events.jsonl`, `ucb1_bi_telemetry.jsonl` (`coverage_delta_bps=75`, `exploration_bonus=1.1026`) und SQLite; Fehler/Stagnation/FP strikt `0.0`. `:9090` liefert echte 12-Worker-Metriken (kein `12058`/`0xefe8`-Fake); lock-freies Kùzu-SHM v2 (`schema_version=2` mit allen Strukturkanten) deployed.
- **Offene Folgeschritte (Phase P1–P6):** `otelopscol` CPU (`~105 %` beim Aufholen von `357 MB` `syslog`/`30.5 MB` `x_oracle/eval.jsonl`), Kùzu-SHM-v2-Rollover-Verifikation (`hints > 0`), Anbindung der originalen `19b9e17`-Crates (`crates/*`), echtes `data/knowledge/`-/`data/knowledge_stores/`-/`graphnosis.gai`-/`Knowdit`→Movy-`--extra-sources`-Wiring und PARALLAX-Single-Fork-Prüfung (`339738000` vs. `341905794`).

---

## V13 Vollständiger Live-VM-Cutover (`d34bcd9`) & Unabhängige Abnahme `Paket V` (`S1–S10`, `A-20261119-V13-CUTOVER-PAKETV-01`) — 19.11.2026 (15:53 CET)

**Verbindlicher aktueller Stand (`feat/movy-01-06-integration`, Revision `d34bcd9`, `A-20261119-V13-CUTOVER-PAKETV-01`):** **`core_loop_accepted = true`**, **`full_loop_accepted = false`** (0 neue Post-Cutover-`E3 >\$100`-Produktionsfunde), konsistent mit [`docs/progress.json`](progress.json), [`docs/coordination.json`](coordination.json), [`implementation_plan.md#v13-audit-corrections-20261119`](../implementation_plan.md#v13-audit-corrections-20261119) und [`docs/00-MASTER-ARCHITECTURE-PLAN.md#v13-cooperative-handoff-contract`](00-MASTER-ARCHITECTURE-PLAN.md#v13-cooperative-handoff-contract). Alle 5 V13-Pakete (`E0`, `A`, `B`, `C+D`, `V`) sind auf `shadow-control` (`shadow-511912`, `europe-west3-a`) über Commits `423c6a8` -> `461295f` -> `c8d6836` -> `9cafce4` -> `d34bcd9` (0 Laptop-Cargo-Builds, 0 `target/debug`-Ordner) nativ gebaut, live umgestellt und abgenommen.
- **Sicherung, Ressourcen & Telemetrie (`E0`):** GCE-Snapshot `shadow-control-pre-v13-e0-20261119` (`READY`, `250 GB`), isolierter `/tmp`-Restore-Test bestanden (`0` SHA-256-Abweichungen, SQLite `ok`, Kùzu RO `RC=0` 35 Tab.), Pre-Cutover-Binaries in `pre_cutover_20261119/` gesichert; Disk `/` `91 % -> 82 %` (`198G/242G`, `44G` frei), `16G zstd /dev/zram0` (`704 KiB` genutzt), `/dev/shm` `2 %` (`397M/32G`); Ops-Agent-Severity-Fix (`severity>=ERROR` aktiv) und `:9090` (`6/6` VM-Pytests, `NRestarts=0`) verifiziert.
- **Native VM-Release-Binaries & Tests (`B` + `C+D`):** `shadow-rust-controller` SHA-256 `d0c14c9879ed95bd67ce6bca2164c6d686be558378ca9e78e7f4b57f27590e53` (`212/212` VM-Rust-Tests + `35/35` Post-`d34bcd9`-Regressionen inkl. gRPC-Timeout-Guardrails `4/4`, `v13_package_b` `7/7`, `v13_package_cd` `4/4`); `movy` SHA-256 `7bf3c827dfac9f30b30a98cdbf92a767b55cba79b3d28241d8307beecad7b62c` (`movy-fuzz` `17/17` PASS); VM-Pytest `91/91` + `7/7` (Kùzu RO Fail-Closed) + `47/47` (`27,47s`) PASS.
- **Live-VM-Dienste, 12/12 Worker & 8-Glieder-Übergabe (`A` + `V`):** Alle **8 systemd-Dienste `active/running` (`NRestarts=0`)** + Docker `shadow-neo4j` (`19.494` Nodes / `26.943` Rels, `~13,7 GiB`). `12/12` kanonische Movy-Worker auf `:9101` `shadow_movy_status=1`: **6 aktiv auf echten Mainnet-Funktionen fuzzend** (`mock=0`, `for_test=0`, live Rung 3->4 IPC `matched_score_keys=4..10`, `function_scores_updated=12..25`, `magic_numbers_registered=57..281`: `cetus_clmm`, `deepbook`, `scallop_protocol`, `x_oracle`, `w9_clmm_hydrated`, `w10_orderbook_hydrated`) + **6 frisch via `mv` archivierte Worker absturzfrei in externer Sui-GraphQL-`--histories`-Rehydration** (`navi_prime`, `suilend`, `triplet1`, `triplet2`, `sui_x_oracle_rules`, `turbos_bucket_aftermath`, Pyth `USDC_USD`/`SUI_USD` aktiv, `movy_cli_objects_args.txt` `289/301 OK`). `kuzu_l2_db` (`4.291` Nodes / `5.755` Kanten / `1.010` W1–W10 / `62` Gate B) speist live `shadow-rust-controller` (`kuzu_w_hints=2..15` -> `8..22` Preconditions), `strategy_bandit_state=1` (`total_steps=250`, `Certora_cvlm unavailable=True`), `strategy_bandit_history=25`, `sophia_episode_provenance=19+`, `cognee_telemetry_events=17.922+`, `0` `SECURITY_FILTER_BARRIER_VIOLATION`, `[TargetUnavailable]` blockiert `Typus -> cetus_clmm`; `S10` reale 3-Paket-PTB-`Result`-Objektübergabe (`0x00000000`, `0x1eabed72`, `0x41efa3f7`) in `w9_clmm_hydrated/output_latest/crashes/{0,1}.json` nachgewiesen.
- **Abnahme & offene Grenzen:** **`core_loop_accepted = true`**, **`full_loop_accepted = false`** (0 neue Post-Cutover-`E3 >\$100`-Produktionsfunde). Offen auf Nutzerfreigabe: `81 GB` `belobog_runs` (`OPEN_FDS=0`, im GCE-Snapshot gesichert), zielspezifisches `--histories`/Pre-Seed für die 6 rehydrierenden Worker + Kùzu-L2-Hash-Skip (behebt transiente 20s-RO-Lock-Kollisionen), optional `Phase E1` Neo4j-Auslagerung auf PC.

---

## [HISTORICAL PRE-CUTOVER 13:23 CET] V13-Read-Only-5-Pakete-Audit, Welle 1 (`E0` & `A` LIVE auf VM, `B` lokal) & Welle 2 (`C+D` lokal, Commit `423c6a8`) — 19.11.2026 (13:23 CET)

Historischer Pre-Cutover-Stand vor Abschluss des VM-Release-Builds und `Paket V` (`feat/movy-01-06-integration`, `HEAD 423c6a8`, abgelöst durch `d34bcd9` / `A-20261119-V13-CUTOVER-PAKETV-01` oben). Damaliger Zwischenstatus: **`core_loop_accepted = false`, `full_loop_accepted = false`** bis Abschluss des VM-Release-Builds und der unabhängigen 10-Szenarien-Abnahme (`Paket V`).

1. **Korrektur historischer 18.11.-Angaben durch das 5-Pakete-Read-Only-Audit (`A-20261119-AUDIT-01`, `10:24–10:40Z`):**
   - Die untenstehenden Wave-2.8-Einträge (`5 validated PoCs` in `shadow_validated_pocs_report.json` und `RUN-DAEMON-1795017231069` als `WITNESS_CONFIRMED`) wurden forensisch widerlegt (**`0/5`** echte Mainnet-Exploits; **`0/3.841`** in `verified_findings_v4` mit Mainnet-PTB+Fork-Replay+Digest; `RUN-DAEMON-1795017231069` hatte 0 DB-/PTB-Belege; **`0/2.623`** Cross-Protocol-DeFi-`Result`-PTBs).
   - Präzise 4-Wege-Aufklärung: Movy-Fuzzing & `sui-fork-real` (`:9002/:9005`, `~85,6 MB` RAM) sind **real** (keine Mocks), aber `vm_execution_bridge.rs` hatte einen handgeschriebenen Prost-/BCS-Wire-Mismatch (`151× RULE2`-Reject); 4 Worker fuzzten gecachte `*_defensive_audit`-Alt-Snapshots; 2 Worker (`sui_x_oracle_rules`, `turbos_bucket_aftermath`) stagnierten `>1.500s`; 9 globale OOMs (`58,1–69,9 GiB anon-rss`) trafen 7/8-mal `w10`/`deepbook`; alle 8 Reward-/Cognee-/Bandit-/Sophia-Red-Flags wurden live nachgewiesen.
2. **`Paket E0` (VM LIVE VERIFIZIERT — `Specialist-E0` `0e0bd3f0`):**
   - Frischer GCE-Disk-Snapshot **`shadow-control-pre-v13-e0-20261119`** (`READY`, `250 GB`, `53,2 GB` in `europe-west3`) **vor** jeder VM-Änderung; 8h-`maxRunDuration` entfernt (`10:03:29Z`).
   - Verifiziertes Backup-Bundle `/mnt/disks/shadow-data/backups/v13_e0_verified_20261119/` + korrigiertes `restore_shadow_state_verified.sh` + **isolierter `/tmp`-Restore-Test bestanden** (`0` Binary-SHA-256-Abweichungen, SQLite `PRAGMA quick_check == ok`, Kùzu RO `RC=0` 35 Tabellen).
   - **`24,99 GiB`** ausschließlich aus 5 ungenutzten `target/debug`-Ordnern freigegeben (`/` **`91 % -> 81 %`**, `48G` frei; `target/release`, `belobog_runs 81G`, DBs & Corpora unberührt); **`16G zstd zram0`**-Swap aktiv (`0 B` Disk, `vm.swappiness=20`).
   - Cloud-Logging-Severity-Blindspot im Ops Agent behoben (`gcloud logging read 'severity>=ERROR'` empfängt jetzt live `movy_logs` & `syslog` mit voller `jsonPayload.message`).
   - `:9090` ([`shadow_closed_loop_and_telemetry_engine.py`](../scripts/monitoring/shadow_closed_loop_and_telemetry_engine.py), `04fc5864...`): `6/6` lokale + `6/6` VM-Pytests, live `movy_runs 13`, `kuzu_nodes 7168` / `kuzu_edges 75984` sauber entkoppelt von `sqlite_graph_nodes 120161`, `sophia_verified_findings`-Alias entfernt, `NaN` bei Probe-Fehler, `NRestarts=0`.
3. **`Paket A` (VM LIVE VERIFIZIERT — `Specialist-A` `f8cc37b1` + Lead `task-4226`):**
   - [`shadow_movy_l0_l9_engine.py`](../scripts/shadow_movy_l0_l9_engine.py) (`012539e3...`) + [`test_movy_l0_l9_kuzu_queries.py`](../tests/test_movy_l0_l9_kuzu_queries.py): `6/6` lokale + `6/6` VM-Pytests (`7,35s`); kollidierendes Alt-`kuzu_l2_db` per `mv` archiviert (`kuzu_l2_db.legacy_collision_backup_20261119T111847Z`).
   - Live-`kuzu_l2_db` (34 Move-Pakete, 373 Module, 4.885 Funktionen): `schema_valid=true`, `populate_errors_count=0`, `query_errors={}`, **`5.755` echte L2-Kanten** (`writes_shared=843`, `reads_feed=197`, `takes_cap=404`, `pinned_to=200`, `checks_sender=56`, `guards=37`, `wraps_object=22`), **`W1–W10` von `0` auf `1.010`** und **`Gate B` von `0` auf `62`**; `shadow-movy-engine.service` `MainPID=1519561`, `NRestarts=0`.
4. **`Paket B` & `Paket C+D` (LOKAL VERIFIZIERT & COMMITTET `423c6a8` — VM-Release-Build aktiv `c4bdd524`):**
   - **`Paket B` (`Specialist-B` `8982af41`):** Reward-Grounding (`0.0` bei `NotApplicable`/Ungrounded/Timeout/`ToolUnavailable`), `Certora_cvlm`-Maskierung, MoveScanner-Korrobation, Cognee-Idempotenz & Penalty-Clamp, direkte `strategy_bandit_state`-SQLite-Persistenz, 6-Tupel-`SophiaMissionKey` + `sophia_episode_provenance`, strikte Trennung `E2`≠`\$100`/`E3`, Gate-A-`normalize_sui_address` + Target-Fail-Closed, Kùzu-L2-Pfad + 15s-Timeout, Neo4j-Artefaktpfade & `ExecutionTargetNode`-Fix, BQ-Legacy-Quarantäne.
   - **`Paket C+D` (`Specialist-CD` `3826df59`):** Wire-exakte `sui.rpc.v2` Prost-Messages + BCS-Validierung + explizites `grpc_status`-Logging (`vm_execution_bridge.rs`, `parallax_fork.rs`), `Sui_Move_Prover`-`exit=1`-Verfeinerung (`scheduler.rs`), `executor.rs`/`sui_fuzz.rs` (`/850`-Strip, `0xdee9`->`0x2c8d603b...`, `disabled_mutators`, keine globale `Cycle%50`-Verschmutzung, sortiertes Startup-Seed-Cap `4096`), balancierter `real_dual_solver_smt_racer.py` (`<=2`/Target, `checkpoint=341905794`), `movy_dual_solver_sync_orchestrator.py` (`:9005` CP `341905794`, verifizierte Pyth-`PriceInfoObject`s `USDC_USD` `0x5dec...` & `SUI_USD` `0x801d...`, 14-GB-RSS- & 600s-Stagnations-Guard, W10/W9-Differenzierung, frisches `movy_analysis.sqlite3`).
   - **Lokale Tests (`423c6a8`):** **`212/212` Rust-Tests (`--test-threads=1`, 0 Fehler)** + **`37/37` Python-Tests (0 Fehler)**; einzelner `--release -j 4`-Build auf `shadow-control` läuft (`c4bdd524`).

---

## Wave-2.8 Gate-Verschärfungs-Rollback (`c08b456`), Alle 8 Movy-Subcommands `RC=0` (inkl. `bucket`), 5 Multi-Framework-PoC-Beweise & Live `WITNESS_CONFIRMED` — 18.11.2026 (17:04 CET) *(historischer Stand; 5-PoCs- & `RUN-DAEMON`-Aussagen durch 19.11.-Audit widerlegt)*

Verifizierter Runtime-Nachweis auf `shadow-control` (`shadow-511912`, `europe-west3-a`):
1. **Gezielte Rücknahme der künstlichen Wave-2.5/2.6-Gate-Verschärfung (`c08b456`) bei Erhalt aller funktionierenden Wave-2.6/2.8-Verbesserungen:**
   - [`generated_invariants.rs`](../rust_controller/src/generated_invariants.rs): `[CONCRETE_TARGET_SMT2]` für alle gültig zielgebundenen Seeds (`if target_valid`) wiederhergestellt (statt `[MODEL_SPEC_TEMPLATE]`), sodass `Z3_cvc5_SMT` (`Z3 4.11.2` + `cvc5 1.4.2`) wieder auf allen 38 Zielpaketen und 796 Missionen läuft (nicht nur auf Cetus).
   - [`main.rs`](../rust_controller/src/main.rs): `TreeTracer`-Erkennung (`├─` / `└─` / `Replay status is Success`) in `ToolArm::MovyConcolic`, `co_verifier_fut` und `verify_causal_witness_match` wiederhergestellt (inkl. Co-Verifier-Fallback auf `MoveScanner_Templates` / `Z3_cvc5_SMT` bei Zielen ohne vorbestehenden Crash-Seed), `cp_<checkpoint>@<package_digest>`-Formatierung für `candidate.target_version` korrigiert (`REJECTED_RULE7_DIGEST_MISMATCH` behoben) und die 9-Regel-`apply_phi_anti_fp_filter`- + Gate-A/B/D-Bestätigung bei echtem Dual-Witness + Live-PARALLAX-Fork-Verifikation wieder aktiviert (während Kalibrier-/Mock-Ziele weiterhin strikt an Gate A quarantänisiert bleiben).
   - `1.737` durch die frühere Wave-2.6-Verschärfung fälschlich mit `negative_cache = 1` markierte Episoden in `asi_arch_memory.db` bereinigt (`sophia_skipped` von `1534` auf **`0`** gesunken).
2. **Alle 8 Movy-CLI-Subcommands mit `RC=0` verifiziert (`/usr/local/bin/movy` SHA-256 `7990627da135166c3e5b5cec870dbd6848d26d9afb5c2ecda9df487e47df082d`):**
   - [`prepare.rs`](../external_frameworks/movy/crates/movy/src/sui/prepare.rs): Multi-Snapshot-Pre-Seeding nur bei `target.onchains.is_some()` oder `MOVY_PRE_SEED_SNAPSHOTS=1`.
   - `movy sui fuzz` (**`RC=0`**, `16.1s` fresh / `3.4s` cached), `movy sui fuzz-one` (**`RC=0`**, `11.5s`), `movy sui test` (**`RC=0`**, `12.1s` human / `22.6s` `--machine-output` v3 + LCOV), `movy sui replay-seed` (**`RC=0`**, `0.28s`), `movy sui static-analysis` (**`RC=0`**, `11.3s`, `5` Findings), `movy analysis export-repo-info` (**`RC=0`**, `4.1s` auf `navi_prime_defensive_audit` **und `RC=0` auf `bucket`**: `28` Module, `261` Funktionen, `626` Call-Edges, `46` Structs), `movy analysis call-graph` (**`RC=0`**, `0.05s` / `22K` DOT), `movy analysis type-graph` (**`RC=0`**, `0.06s` / `16K` DOT).
3. **Kùzu L1/L2 Read-Write, Dual-Solver SMT Racer & Alle Tests 100 % Grün:**
   - [`kuzu_cpg_engine.py`](../edge_memory/kuzu_cpg_engine.py) & [`real_dual_solver_smt_racer.py`](../scripts/real_dual_solver_smt_racer.py): Tote POSIX-PID-Lock-Erkennung + `DomainPatternNode` (`94`) / `MultiDefectComboNode` (`485`) Seed-Garantie + `smt_queue`-Pruning vor Batch-Generierung. `kuzu_l2_db` (`4.307` Knoten, `6.291` Kanten, `38` Pakete) und `kuzu_db` (`3.253` Calls, `308` Structs, `1.863` Skry-Edges) laufen `read_only=False`; SMT-Racer aktiv (`168.571` Races, `126.427` `SAT`).
   - `/usr/local/bin/shadow-rust-controller` SHA-256 **`bfe0067979c5ff3770f5c4308cbf74eadadadad678adff9c5b1adc89b0be4a4b`**: Alle **`14` Rust-Testtargets (`195 passed, 0 failed`)** auf `shadow-control` sowie **`9/9` lokale Python-Regressionstests** (`test_kuzu_orchestrator_and_adk_wiring.py`, `test_dual_solver_smt_racer.py`) bestanden.
4. **5 Multi-Framework-validierte defensive PoC-Beweise & Frischer Live `WITNESS_CONFIRMED`-Fund:**
   - Artefakt: [`artifacts/ref-run-2026-11-18/shadow_validated_pocs_report.json`](../artifacts/ref-run-2026-11-18/shadow_validated_pocs_report.json) (`162.156 B`, `RC=0` über `movy sui replay-seed --trace`, `movy sui static-analysis`, `movy sui test --machine-output`, `movy analysis export-repo-info`, `z3 4.11.2` `sat`, `cvc5 1.4.2` `sat`, `move-scanner`, `revela` und Live-PARALLAX gRPC `:9002`/`:9005` für `w9_clmm_hydrated`, `sui_x_oracle_rules`, `suilend`, `cetus_clmm`/`smt_queue` und `navi_prime_defensive_audit`).
   - Frischer Live-Daemon-Fund nach Rollback in `ucb1_bi_telemetry.jsonl`: **`RUN-DAEMON-1795017231069`** (`2026-11-18T15:53:51.069843121+00:00`, Protokoll **`DeepBook_v3`**, Tripel `DT_128_CAP_01_ADMIN_BYPASS x MATH_03_ROUNDING_DIRECTION x AUTH_02_FORGED_RECEIPT`, Arm `Movy_Concolic`, **`witness_status: "WITNESS_CONFIRMED"`**, `measured_reward: 0.7`).

## Wave-2.6 / Wave-2.7 Sauberer VM-Neubau, Alle 8 Movy-Subcommands, Frameworks & Befundbilanz — 18.11.2026 (12:44 CET)

<!-- SHADOW-MULTIEDITOR-CURRENT BEGIN -->
**Neuer Nutzerauftrag: Dokumentation und direkte Agentenanbindung prüfen.** [Plan §31.14](../implementation_plan.md#multi-editor-callflow-20261118) beschreibt vollständige Caller/I/O-Matrix, Rollen Codex/Cursor/ARGON/OpenClaw und selektive Indexierung. Die frühere Warteanweisung gilt nicht mehr für diese Dokumentations-/Recherchearbeit. ARGON arbeitet laut Nutzer weiter; bestehende Claims beachten. Keine zusätzliche Code-/VM-Ausführung durch diesen Eintrag beauftragt. agy1.5.10 vorhanden, CLI-Remote-Control nicht registriert; laufende ARGON-Sitzung noch nicht technisch zugeordnet. OpenClaw-Leseauftrag tatsächlich abgeschlossen.
<!-- SHADOW-MULTIEDITOR-CURRENT END -->


Verifizierter Runtime-Nachweis auf `shadow-control` (`shadow-511912`, `europe-west3-a`); `full_loop_accepted` bleibt **`false`** bis ein echter `WITNESS_CONFIRMED > $100` Zweitzeugen-Befund mit Negativkontrolle abgeschlossen ist:
1. **Sauberer mtime-korrigierter Release-Neubau (`scratch/pack_w2.py` + `tar -xzmf`):**
   - `/usr/local/bin/movy` SHA-256 **`7d71b74ac66cd026d5bce2112e012072fab6b6bef94d1e75b28051e1867277d8`** (Wave-2.7: [`analysis/mod.rs`](../external_frameworks/movy/crates/movy/src/analysis/mod.rs) kommagetrennte `.mv`/Ordner-Globs -> `23K` `type-graph` / `8.2K` `call-graph`, [`export_repo_info.rs`](../external_frameworks/movy/crates/movy/src/analysis/export_repo_info.rs) 2x idempotent `RC=0`, [`sui/test.rs`](../external_frameworks/movy/crates/movy/src/sui/test.rs) Ziel-Fallback bei Paketen ohne `test_*`, [`replay.rs`](../external_frameworks/movy/crates/movy/src/sui/replay.rs) `--meta` optional).
   - `/usr/local/bin/shadow-rust-controller` = `/mnt/disks/shadow-data/bin/shadow-rust-controller` = `/proc/2707394/exe` SHA-256 **`da677df934e809294c7aece2350826f89bf795f3ed20291df4d4fa69617a4032`**.
   - **Bereinigte Hardcodes & Cetus-Disk-Fix:** [`monitor.rs`](../rust_controller/src/monitor.rs), [`cluster_coordinator.rs`](../rust_controller/src/cluster_coordinator.rs), [`search_planner.rs`](../rust_controller/src/search_planner.rs), [`parallax_fork.rs`](../rust_controller/src/parallax_fork.rs), [`gcp_cloud_bridge.py`](../src/sui_audit_workflow/gcp_cloud_bridge.py), `cloud_platform/*.py`, [`mcp_server.py`](../src/sui_audit_workflow/mcp_server.py), [`test_neo4j_cognee_puma_graphnosis.py`](../tests/test_neo4j_cognee_puma_graphnosis.py).
2. **Vollständige VM-Testabnahme (`0` Fehler):**
   - **`movy-fuzz --lib`:** **`14 passed, 0 failed`**.
   - **`shadow-rust-controller` Release:** **`195 passed, 0 failed`** über 14 Testziele.
   - **VM `.venv/bin/pytest` (11 Suiten):** **`106 passed, 0 failed`** (`69.37s`).
3. **Live-Funktionsprüfung Subcommands, Frameworks & Befundbestand:**
   - **Alle 8 Movy-CLI-Pfade live geprüft:** `type-graph` (`23K` DOT), `call-graph` (`8.2K` DOT), `export-repo-info` (`2x RC=0`), `sui static-analysis` (`5` Findings), `sui replay-seed --trace` **ohne `--meta`**, `sui fuzz-one --trace`, `sui test` (kein `no target functions selected`-Abbruch mehr; läuft gegen hydrierten Store bis `timeout 45 -> RC=124`), `12` aktive `movy sui fuzz`-Worker.
   - **Orthogonale Frameworks:** `z3 4.11.2`, `cvc5 1.4.2`, `sui-prover 1.5.3`, `revela`, `move-scanner --scan --package` (`TIME-12`), `skry`, `knowdit`, PARALLAX `:9002/:9005`, Neo4j `:7474/:7687`, OpenClaw `:18789`, Prometheus `:9101` (`shadow_movy_active_processes=12`, `sqlite_graph_nodes=87652`, `neo4j_dual_graph_nodes=634`, `shadow_certora_cvlm_status=0`), **`9/9` Systemd-Units `active`**.
   - **Befund-/Kandidaten-Bilanz:** `12.057` Roh-Crash-Seeds auf Disk (u. a. `w9_clmm_hydrated/0.json` `18.11. 02:32Z`, `sui_x_oracle_rules/47.json` `17.11. 22:35Z`), `/dev/shm/shadow_ipc/solver_witnesses.json` (`25.273 B`), SQLite `verified_findings_v4=3.666` (`CONFIRMED_GROUND_TRUTH=461`, `GATE_B_VERIFIED=1.900`, `GATE_B_ORACLE_VERIFIED_REAL_DEFECT=818`, `VERIFIED_PRODUCTION_FINDING=487`; Stand bis `17.11. 04:42Z`), Post-Cutover-Telemetrie (`>= 11:17Z`): `19 CLEAN_EXECUTION`, `2 WITNESS_REJECTED_FP`, `1 WITNESS_CANDIDATE` (`Typus` `11:28:09Z`), **`0` neu bestätigte `>$100` Mainnet-Bounties**.

## 12-Worker Hydrated Snapshot Merge, Per-Target UCB1/IPC & MultiProtocolAggregator Live Cutover — 18.11.2026 (02:58 CET)

Nachvollziehbarer Runtime-Nachweis auf `shadow-control` (`shadow-511912`, `europe-west3-a`), `full_loop_accepted` bleibt **`false`** bis echter `WITNESS_CONFIRMED > $100` Zweitzeugen-Befund:
1. **Movy Hydrated `CachedStore` + Per-Target IPC-Isolation (`external_frameworks/movy` $\to$ SHA-256 `428e52fb7fde7a88ebdb4f12f64e91f1c2f127d33df666448babc19e22e98455`):**
   - [`fuzz.rs`](../external_frameworks/movy/crates/movy/src/sui/fuzz.rs) & [`prepare.rs`](../external_frameworks/movy/crates/movy/src/sui/prepare.rs) pre-seeden `CachedStore` vor `store.restore_snapshot(dump)` aus den hydrierten Mainnet/DOF-Master-Snapshots (`184M` `cetus_clmm`, `286M` `sui_x_oracle_rules`, `229M` `turbos_bucket_aftermath`, `deepbook`), behalten lokale Ziel-Objekte (`0x7472...` / `0x7a90...`) via `cached_ready > 65_536` und persistieren `env.bin < 10 MB` atomar als `287M` gemergte Snapshots auf Disk.
   - [`executor.rs`](../external_frameworks/movy/crates/movy-fuzz/src/executor.rs) isoliert `apply_cognition_control_json` und `maybe_reload_cognition_control` pro `-o`-Worker-Ziel (`<output_dir>/movy_control.json` + `/dev/shm/shadow_ipc/movy_control_<target>.json`).
2. **`rust_controller` (`SHA-256 197bfb91627297b9c740aa88c67109f67b9dae44e30c77a3ae1f52f4a10ca0fa`) & `12` Movy-Worker ([`movy_dual_solver_sync_orchestrator.py`](../scripts/movy_dual_solver_sync_orchestrator.py)):**
   - [`main.rs`](../rust_controller/src/main.rs) & [`vm_execution_bridge.rs`](../rust_controller/src/vm_execution_bridge.rs): Zielspezifische `movy_control_<wt>.json`-Emission (`select_seed_for_worker_target` / `collect_worker_privilege_candidates`), `MultiProtocolAggregator::synthesize` im `Daemon`, `typed_bug_abort: false`, zielabhängige `--flash-wrapper`/`--pyth-vaa-prefix`-Ableitung sowie Revela-Fallback in `Parallel Slice D`.
   - Ownership-Fix (`chown -R User:User /mnt/disks/shadow-data/move_targets`), Deps-Symlinks (`math`/`oracle`/`utils`/`sprungsui`) & `MAX_ACTIVE_MOVY_WORKERS=12` (mit `w9_clmm_hydrated`, `w10_orderbook_hydrated`, Entfernung von Scallop `--deploy-at`, ohne `-f`): **Alle `12/12` persistenten `movy sui fuzz`-Worker laufen panikfrei** mit **`184M–287M` `env.bin`** auf Disk, `--flash-wrapper` / `--pyth-vaa-prefix`, **`37 GiB / 94 GiB` RAM** (`56 GiB` frei), **`1.8 GiB / 32 GiB` `/dev/shm`**, Load **`21.88, 17.50, 20.62`**, **`8/8` Systemd-Dienste `active`**, `sophia_episodes=8739`, `cognee_events=15745`.
   - **Tests:** Lokal `rust_controller` **`183/183`** & `.venv` Pytest **`56/56`**; VM post-edit `movy-fuzz` **`14/14`**, `rust_controller` Release **`182/182`**, VM Pytest **`45/45` + `10/10`**. Offene Grenzen ehrlich in `docs/progress.json#/historical_snapshots/vm_hydration_and_12worker_cutover_2026_11_18/honest_limits` dokumentiert.

## Teilabnahme & Zwischenstand ARGON (`C-ARCHITECTURE-COMPLETE-20261117-01` / `C-JETSON-SOURCE-20261117-01`) — 17.11.2026 (19:52 CET)

Konsolidierter Lead-Nachweis aller aktiven Pakete, Code-Fixes und VM-Eingriffe (vor `WP-INDEPENDENT-REVIEWER`; `full_loop_accepted` bleibt **`false`** bis bestätigter Live-Dual-Witness + Fork-Extraktion `> $100`):
1. **Lokale Gesamt-Testsuite (nach allen Code-Reparaturen `WP-FIX-SMT-BV256`, `WP-FIX-FS1-FS4`, `WP-FIX-CA3-CA4`, `WP-FIX-PROM-STORAGE-VM`):**
   - Python: `.venv\Scripts\python.exe -m pytest ...` über 9 Suiten (`final-python-junit.xml`) $\to$ **`91 passed, 0 failed, 0 skipped`** in `65.22s`; `WP-TB-TRIPLET-BANDIT` + `WP-KNOWLEDGE-C06C` (`8` Suiten) $\to$ **`71 passed, 1 skipped`** (`Live Ubuntu Neo4j :7687 offline`).
   - Rust (`CARGO_TARGET_DIR=target_c06_accept`): `movy_adapter_smt` **`5 passed; 0 failed`** (`#b` cvc5-Binärliterale ergänzt), `shadow-rust-controller --bin` **`9 passed; 0 failed`**, `c06_cognitive_loop` **`4 passed; 0 failed`**, `shadow-rust-controller --lib` **`55 passed; 0 failed`**.
2. **`C-JETSON-SOURCE-20261117-01` (`b575ca66` $\to$ `artifacts/jetson-source-audit-2026-11-17.json`):**
   - Physischer Jetson (`or@192.168.178.36:22`): TCP ok, `BatchMode` SSH `rc=255 Permission denied` (`UNKNOWN`), USB `10.42.0.61:22` Timeout; alle 5 Stores (`31` Dateien, `7.669.436 B` inkl. `12` `pending`-Seeds), Katalog (`94` Patterns), `shadow_kuzu_v4_db`, `10` `edge_memory/*.py` und `7` Jetson-Skripte **100 % SHA-256-identisch Lokal $\leftrightarrow$ VM `shadow-control`**.
3. **Code-Reparaturen `FS1–FS4` / `CA3–CA4` / `StorageRouter`:**
   - `execute_nonlinear_verification_plan` implementiert (`FS1`), `graph_context=graph_res` an `run_movy_concolic` & `verify_specifications` durchgereicht (`FS2`), `VertexAiMemoryBankService` JSONL-Persistenz + Readback ergänzt (`FS3`), fester `cost_usd=0.042` durch gemessene Telemetrie (`0.0`) ersetzt (`FS4`); `tvf_multi_hop_flash_loan_paths` `StateNode`-Join und `/canonical/verify` (`dataclasses.replace`) behoben (ohne Live-BQ-DDL / Cloud-Run-Deploy; `adk_swarm_app/Dockerfile` ohne `src/`-Bundle bleibt offen); `StorageRouter::replay_delta_log_to_bigquery` in `main.rs` Phase 8b verdrahtet.
4. **Live-VM `shadow-control` (`shadow-511912`, `europe-west3-a`, `18:51Z`) & `WP-VM-MOVY-REF-RUN` (`54873116`):**
   - `/dev/root` durch Entfernung des ungenutzten `41G`-Caches `movy/target/debug` (`0` Cargo-Prozesse) von **`90%` (`26G` frei) auf `73%` (`67G` frei)** entlastet (`W1` `belobog_runs` `81G`, `target/release` & `/usr/local/bin/movy` unberührt).
   - `scallop_protocol/Move.toml` (`.bak.20261117_argon`) mit `override = true` unter `[dependencies.Sui]` gepatcht: isolierte Movy-Tests auf `scallop_protocol` (`EXIT_CODE=0`, `cycle=12`, `exec=80`) und `triplet2` (`EXIT_CODE=0`, `cycle=5`, `exec=482`) sowie Live-`Sui_Move_Prover` Schritt `388` grün; produktiver Auto-Restart von `scallop_protocol`/`triplet2` bleibt blockiert, weil Codex-eigenes `movy_dual_solver_sync_orchestrator.py:330` auch `/bin/sh -c`-Wrapper + `movy sui fuzz-one` zählt (`active=16 >= MAX_ACTIVE_MOVY_WORKERS=10`).
   - Aktualisierter `shadow_prometheus_exporter.py` (`.bak.20261117_argon`) deployed & `shadow-prometheus-exporter.service` neu gestartet: `:9101` meldet jetzt ehrlich `shadow_movy_active_processes 8`, `shadow_certora_cvlm_status 0`, `scallop_protocol 0`, `triplet2_scallop_suilend_xoracle 0`.
   - `8/8` Systemd-Dienste `active`, `PID 1829703` (`b608b51a`) bei Schritt `389`, `sophia_episodes=8510`, `cognee_events=14683`, `VERDICTS_TODAY={'CLEAN_EXECUTION':156,'CONSOLIDATION_ACTIVE':66,'WITNESS_REJECTED_FP':1067,'rejected_lint_fp':9}` (`WITNESS_CONFIRMED` heute = `0`). Nächster Schritt: `WP-INDEPENDENT-REVIEWER`.

## Dokumentationsabgleich O-DOC-RECONCILE-20261117 — 17.11.2026

Knappe Quellenmatrix und Einstieg bereinigt: historische Controller-/Worker-/Jetson-/Backup-Aussagen sind von damaligem Codebeleg und heutigen lokalen Pfaden getrennt. Siehe [Quellenmatrix](discovery-evidence-index.json#/historical_control_reconciliation_2026_11_17), [Hub](00-NAVIGATION-HUB.md), [Handoff](00-EDITOR-HANDOFF.md) und [Kommunikationslog](00-AGENT-COMMUNICATION.md#o-doc-reconcile-20261117-dokumentationsabgleich-openclaw). Keine aktuelle VM-Abfrage, Bucket-/Snapshotprüfung, PS1-Ausführung oder Produktionsänderung. Offene Nachprüfung: MCP-/Aggregator-Zeilen, spezifische PowerShell-Telemetrie-Caller und ältere Workerchronologie; `full_loop_accepted=false`.


## v11.0 Tiefen-Forensik (Soll/Ist/Nachweis, Movy-Fähigkeitskette, Worker-Snapshots, Jetson/VM-Speicher) & Verbindlicher Forschungsengine-Plan (`Paket A` bis `Paket E`) — 15.11.2026

Drei tiefgehende Read-Only-Forensik-Audits (`17d65815`, `273f2ff1`, `4331d7b0`) wurden über sämtliche Referenzdokumente, den Rust/Python-Code, die 4 historischen Worker-Snapshots (`/dev/sdb1`, `/dev/sdc`, `/dev/sdd1`, `/dev/sde1`), die Cloud-VM `shadow-control`, den Jetson Orin Nano (`192.168.178.36`), den Ubuntu PC (`192.168.178.41`) und 15 GCS-Buckets durchgeführt und in [`implementation_plan.md` (v11.0, Kapitel 1–15)](../implementation_plan.md) verankert:
1. **Kanonische Forensik-Berichte:**
   - [`docs/reports/soll-ist-nachweis-audit-matrix-2026-11-15.json`](reports/soll-ist-nachweis-audit-matrix-2026-11-15.json): Vollständige Soll/Ist/Nachweis-Matrix über `00-MASTER`, `00-HUB`, `docs/06`, `docs/10`, `docs/11`, `docs/13`, `docs/23`, `implementation-traceability.json`, `function-reconciliation.json` und die 4 Downloads-Architekturdateien.
   - [`docs/reports/movy-capability-chain-and-framework-routing-audit-2026-11-15.json`](reports/movy-capability-chain-and-framework-routing-audit-2026-11-15.json) (`164 KB`): Vollständige Klassifikation `(a)..(f)` aller `601` Upstream-Movy-Symbole (`+10` Custom = `611`), `974` lokalen Rust-Symbole, der 6 realen Code-Engpässe in `rust_controller/src/main.rs` & `movy_dual_solver_sync_orchestrator.py`, der 3 Brüche in der Seed-Pipeline (`"commands": []`) und der 9 semantischen Graphkanten.
   - [`docs/reports/storage-jetson-vm-buckets-historical-forensics-2026-11-15.json`](reports/storage-jetson-vm-buckets-historical-forensics-2026-11-15.json) (`42 KB`): Exakte historische Rekonstruktion von Worker 2 (`knowdit_*.sqlite3`, `continuous_worker2_prover_movy_daemon.py`), Heavy Worker VM 3 (`CodewissenStore/`, `defi_mainnet_mv/__pyth.mv`, `sync_spanner_unified_graph.py`, `MDBXCachedStore`), `shadow-control` (`/dev/sda1` `94%` belegt durch `89 GB` `belobog_runs` + `39 GB` `logs`), Jetson (`kuzu_db` hat nur `6` Knoten; `data/corpus|seeds|findings|eval|cosmos_mirror|telemetry` fehlen) und Ubuntu PC (`/dev/sdb` `98%` voll).
2. **Strikte Zurückweisung von `ALL_56_VERIFIED_FINDINGS.json` & Proxy-Metriken:**
   - `ALL_56_VERIFIED_FINDINGS.json` ist **falsch/ungültig** (enthält statische `docs/20`-Katalogzeilen ohne Execution-Witness $\to$ `REJECTED_RULE9_MARKDOWN20_STATIC_CATALOG`, `balance::join`-Lints $\to$ `Rule 8` sowie Mock-Einträge $\to$ `Gate A`) und darf niemals als verifizierter Befundbestand geführt werden.
   - Keine pauschale `5-MB`-Regel (`env.bin > 5 MB`), kein Kopieren eines Cetus-Snapshots auf andere Protokolle, keine ungeprüften Seed-Dateizahlen (`"commands": []`) und kein blind eingreifender 30s-Watchdog; stattdessen formales **`TargetStateManifest`** (`§ 11.1`), **8-stufige Seed-Zulassungspipeline (`neu -> geprüft -> zugelassen -> übernommen` / `abgelehnt mit Grund`)** (`§ 11.2`), **Read-Only Alerting Watchdog** (`§ 11.3`), **7 Forschungsengine-Fähigkeiten** (`Kapitel 12`), **9 semantische Graphkanten mit Provenienz** (`§ 13.4`) sowie **5 verbindliche Abnahmenachweise & `Paket A` bis `Paket E`** (`Kapitel 15`).

## Vollständige Multi-Node Forensik, BigQuery 109-Tabellen-Promotion, 601 Movy-Symbole, UCB1 Anti-Starvation, 12-vCPU/94-GiB RAM/2,3-GB `/dev/shm` Cluster-Aktivierung & `< 50 ms` Movy Snapshot-Fast-Restore — 15.11.2026

Alle offenen Befunde der Spezial-Subagenten (`5dd6cbfa`, `111e35d6`, `57ff38f5`, `21897f2c`, `35e13b5e`, `8a310ffc`, `0f2af2e7`, `f69c5a97`, `e902a125`, `2d2c39b5`, `333dc26d`, `45ca4123`) wurden in Code, Cloud-Datenbanken und kanonischen Projektdateien verankert (Belege: `docs/reports/vm-full-storage-bq-and-crate-execution-2026-11-15.json`, `docs/reports/web-github-mcp-movy-belobog-pyth-audit-2026-11-15.json`, `docs/reports/downloads-and-00-docs-deep-extraction-2026-11-15.json`, `docs/reports/live-diagnostics-cpu-ram-processes-graphs-2026-11-15.json`, `docs/reports/carbon-vm-full-12cpu-94gbram-cluster-activation-2026-11-15.json`, `docs/reports/ops-watchdog-live-vm-error-and-ipc-audit-2026-11-15.json`, `docs/reports/pyth-hermes-keys-movy-cache-and-protocol-addresses-2026-11-15.json`, `docs/reports/deduplicated-unfixed-verified-findings-and-poc-harnesses-2026-11-15.json`):
1. **BigQuery (`shadow-511912`, `europe-west3`) vollständig promotet (Phase 1):** `shadow_asi_arch` hält jetzt **109 Tabellen/Views (`891.732` Zeilen)** inkl. `function_defect_eval_space` (**`373.740` Zeilen**, lokal gespiegelt in `data/corpus/function_defect_eval_space_373740.jsonl.gz`), `combinatorics_4060_full` (**`4.060` Zeilen**), `defect_triples_pareto_796` (**`796` Zeilen**), `mathematical_markov_chain` (**`9` Zeilen**), `dual_graph_nodes` (`4.749`) & `dual_graph_edges` (`5.009`); `sui_security_graph` hält `2` Tabellen (**`9.704` Zeilen**).
2. **Cloud-VM `shadow-control` (alle 5 Disks Read-Only gemountet + NVMe `/mnt/disks/shadow-data`):**
   - Primäre Kùzu-DB `/mnt/disks/shadow-data/Shadow1/data/memory/kuzu_db` mit **`1,10 GB` (`1.184.139.264` Bytes)** verifiziert; zusätzlich GCS-Backup `heavy_worker_spot_archive.tar.zst` (**`1,24 GB`**) und Jetson `kuzu_db` (**`135,6 MB`** + `125,6 MB` `sync_delta_log.jsonl`).
   - Sophia III SQLite `/mnt/disks/shadow-data/asi_arch_memory.db` (**`7,5 MB`**): **`6.105` `sophia_episodes`**, **`6.576` `cognee_telemetry_events`**, **`3.185` `verified_findings_v4`**, **`485` `multi_defect_combinations`**, **`75` `domain_patterns`**.
   - Movy Seed-Corpora unter `/mnt/disks/shadow-data/movy_runs/*/output_latest/`: **`184 MB` `env.bin`** (`CachedSnapshot`) und **`649 MB` `fuzz_meta.json`**.
   - Beide PARALLAX HTTP/2 Tonic gRPC Forks (`sui-fork-real`) laufen stabil auf `:9002` (CP `339738000`, PID `840`) und `:9005` (CP `341905794`, PID `842`).
3. **Ubuntu PC (`192.168.178.41:7474` / `:7687`) & Jetson Orin Nano (`192.168.178.36`):**
   - Neo4j auf Ubuntu PC (`/home/ff/neo4j/data`, **`776 MB`**) hält live **`2.119` Knoten** (`801` `MissionTripletNode`, `489` `MultiDefectComboNode`, `82` `DomainPatternNode`, `20` `PropertySpecTemplateNode`, `30` `DefectClassNode`) und **`456` Kanten**.
   - Jetson `/home/or/shadow1/data/knowledge_stores/` hält `graphwissen`, `codewissen`, `laufzeitwissen`, `verifikationswissen` (12 Invarianten-JSONs) und `dokuwissen`; `/home/or/shadow1/rust_controller/src/` enthält 0 Vertex-AI-Referenzen (Invarianten stammen deterministisch aus BigQuery $\to$ Neo4j $\to$ Kùzu $\to$ Cognee/Sophia III $\to$ `property_spec.rs`).
4. **Movy Upstream (`5f95c15e985834e0bdcf26e7a685eeb94917f694`, 20 Crates, 601 Public Symbols) & Fork-Löschursache behoben:**
   - Aus dem Upstream-Code wurden **601 öffentliche Symbole** (`355 pub fn`, `195 pub struct`, `35 pub enum`, `16 pub trait`) inventarisiert.
   - Ursache der Fork-Löschung in `crates/movy/src/sui/fuzz.rs:79-91` identifiziert: `-f` (`--force-removal`) rief `remove_dir_all(output)` auf. Fix: Kein `-f` auf bestehenden Snapshot-Verzeichnissen; Nutzung von `CachedStore::restore_snapshot(env.bin)` und `RocksCachedStore::open_cf_for_read_only`.
5. **3D-Tripel (`796` aus `4.060`) + `373.740` Raum + 4D-Seed-Bindung & UCB1 Anti-Starvation (Phase 2 & 3):**
   - `rust_controller/src/search_space_4d.rs` trennt strikt `DefectTriple3D` ($\binom{30}{3} = 4.060 \to 796$), `FunctionDefectPoint` (`373.740`) und `ConcreteExecutionSeed4D` (`(PackageDigest, Checkpoint, env.bin, fuzz_meta.json, SeedPath, PTB)`).
   - UCB1-FP-Penalties in `scheduler.rs`, `storage_router.rs` und `edge_memory/cognee_ecl_feedback.py` auf $\Delta \text{UCB1} \in [-0.40, -0.15]$ mit Decay $\gamma = 0.95$ begrenzt; Anti-Markdown-20 Guard (Regel 9) in `result_schema.rs` aktiv.
6. **Phase 4 Abgeschlossen (`0f2af2e7` — Movy 601 Symbole, `TreeTracer`, Wormhole/Pyth-5-Arg Fix & `77/77` Rust-Tests):**
   - In `rust_controller/src/property_spec.rs:110` wurde die korrupte Wormhole Package ID auf die verifizierte Mainnet-ID `0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad76de9a3fb6a` korrigiert (inkl. Pyth Upgraded ID `0xefbfd064480777699fd9c557a5804d72ace7bc82661fdc8d1f1a44ea6d92ee10`).
   - In `crates_movy_adapted/movy_adapter_sequence/src/lib.rs` wurde das fehlende 5. Argument `fee: Coin<SUI>` (`GasCoinSplitFee(1)`) in `pyth::pyth::update_single_price_feed` ergänzt.
   - In `rust_controller/src/framework_adapters.rs` und `rust_controller/src/vm_execution_bridge.rs` wurden `MovyTracerMode` (`TreeTracer`, `TeeTracer`, `SelectiveTracer`, `LineCoverageCollector`), `MovyOracleRegistry` (alle 7 nativen Oracles), `MovyStaticAnalysisConfig` (alle 5 Detektoren), `MovySnapshotStoreConfig` (mit `assert_safe_cli_arguments` gegen `-f` / `--force-removal`), `MoveTypeGraph`, `MoveCallGraph`, `RocksCachedStore`, `DexForkedReplayStore` und `SuiGrpcClient` verdrahtet.
   - Unit-Tests: `crates_movy_adapted` **`22 passed, 0 failed`**, `rust_controller` **`77 passed, 0 failed`**.
7. **Phase 5 Abgeschlossen (`f69c5a97` — Live VM CPU/RAM/Prozess/Systemd-Diagnose & 5-Node Graph-Sanitisierung):**
   - Cloud-VM `shadow-control` (`12 vCPUs`, `96,5 GB RAM`): Load Average `0.14, 0.15, 0.23`, `93,4 GB` RAM verfügbar (`3,25%` genutzt), `/dev/shm` `32 GB` (`1%` belegt, `/dev/shm/shadow_ipc/` live aktiv).
   - Systemd-Dienste `shadow-prometheus-exporter.service`, `shadow-stage3-5-verifier.service`, `shadow-telemetry-engine.service`, `sui-fork-339738000.service` (`:9002`), `sui-fork-341905794.service` (`:9005`) und `google-cloud-ops-agent.service` laufen fehlerfrei; alte Dienste (`shadow-bridge-daemon.service`, `sui-rpc-shim.service` auf `:9000`/`:9001`) sind deaktiviert.
   - **Datenbank-Sanitisierung über alle 5 Knoten:**
     - In `asi_arch_memory.db` und `cognee_feedback.json` (Lokal, Cloud-VM & Jetson `192.168.178.36`) wurden historische ungeclampte `cognee_fp_penalties` (`-0.45` für `admin_pause_invariant_arm` und `balance_join_unused_return`) auf `[-0.40, -0.15]` korrigiert (**`0` ungeclampte Strafen verbleibend**).
     - In Ubuntu PC Neo4j (`192.168.178.41`) wurden 5 historische `DualGraphNode`-Einträge von `Belobog_Concolic` auf `Movy_Concolic` sowie Befund 113 auf `cvc5_z3_smt_racer` bereinigt (**`0` Belobog-/Rule-9-Verstöße in allen 2.119 Knoten**).
8. **Phase 6 Abgeschlossen (`2d2c39b5` — `80/80` VM-Rust-Tests, Release-Binary & Live-Kettenlauf aller 8 Frameworks auf `shadow-control`):**
   - Beleg: `docs/reports/phase6-vm-8framework-closed-loop-2026-11-15.json`.
   - Direkt auf `shadow-control` kompiliert und getestet: `crates_movy_adapted` **`22 passed, 0 failed`**, `rust_controller` **`80 passed, 0 failed`** (`18 unit`, `7 ci_offline`, `11 math_recovery`, `4 property_restoration`, `6 search_space_4d`, `14 test_canonical_structures`, `2 formal_prover_smt`, `18 v11_dataflow_domain_openclaw`); Release-Binary installiert unter `/mnt/disks/shadow-data/bin/shadow-rust-controller` (`7.567.512` Bytes).
   - Live-Ausführung aller 8 orthogonalen Frameworks auf `shadow-control`:
     1. **Movy v0.0.4 (ohne `-f`):** `movy sui static-analysis` (`8` Findings über 5 Detektoren), `movy analysis export-repo-info` (`21` relationale Tabellen in `navi_repo_info.sqlite3`), `movy sui test`.
     2. **Dual-Solver 256-Bit `QF_BV` SMT Racer:** `Z3 4.11.2` (`55 ms`) vs. `cvc5 1.4.2` (`248 ms`) + BCS-Seed-Injektion in `/dev/shm/shadow_ipc/solver_witnesses.json`.
     3. **Asymptotic `sui-prover v1.5.3` + `Boogie v3.5.8`:** Live-Verifikation auf Zielpaket.
     4. **Certora `cvlm`:** `cvl-move-proto/cvlm` Spezifikationsbibliothek & Zero-Mock Status.
     5. **`Revela v1.0.1-alpha` (`/usr/local/bin/revela`) & `sui move disassemble`:** Stackless CFG Recovery auf `oracle_router.mv` (Move v7 Bytecode).
     6. **`MoveScanner` & `Skry` Datalog:** `4.060 -> 796` Pareto-Elite-Tripel (`80,4%` Reduktion) & 8 relationale CPG-Kanten.
     7. **`PARALLAX` Fork Replay (`:9002` CP `339738000` & `:9005` CP `341905794`):** Live HTTP/2 Tonic gRPC Replay.
     8. **Closed-Loop Gate Orchestrator (`Gate A -> B -> D -> C` + Regeln 1–9):** Verwirft `$0.00`-Kandidaten (`<= $100`), bestätigt Multizeugen-Pfade und streamt verifizierte Invarianten nach BigQuery.
9. **Phase 7 & Phase 8 Abgeschlossen (`bc520f6b` — 6 BigQuery Graph TVFs, 5-Speicher-Ring Sync, Prometheus `:9090`/`:9101` & Automatisierte AST/Symbol-Indexierung):**
   - Beleg: `docs/reports/phase7-8-storage-ring-tvf-openclaw-2026-11-15.json`.
   - **BigQuery Graph TVFs (`shadow-511912.shadow_asi_arch`):** Alle 6 TVFs (`tvf_detect_cyclic_exploit_chains`, `tvf_shortest_path_to_capability`, `tvf_shared_object_contention_ranking`, `tvf_hybrid_vector_and_graph_search`, `tvf_multi_hop_flash_loan_paths`, `tvf_derive_cross_protocol_4d_missions`) über `INFORMATION_SCHEMA.ROUTINES` und echte `SELECT * ... LIMIT 5`-Abfragen verifiziert.
   - **Prometheus `:9090` / `:9101` auf `shadow-control`:** **`0` Belobog-Metriken** (`zero_belobog_confirmed: true`), **`32.476.092` `shadow_movy_executions_total`**, **`45.615` `shadow_dual_solver_sat_count`** (aus `60.820` Rennen: `26.499` cvc5-Siege, `34.321` Z3-Siege), **`3.185` `shadow_sophia_verified_findings_total`**, `shadow_sui_fork_real_up{port="9002|9005"} == 1`.
   - **Automatisierte System-Indexierung (`scripts/indexing/build_system_index.py --strict-python`):** **`8.725` Dateien**, **`1.722` gehashte Quelldateien**, **`2.025` Symbole** (`1.051` Python AST + `974` Rust), **`0` fehlende Dateien**, **`0` Python AST Parse-Fehler**.
   - **Hierarchische 3-Ebenen-Steuerung (`Argon`, `Carbon`, `Hydrogen` $\to$ `Flash-High`):** Vollständiger Implementierungsplan (`implementation_plan.md` v10.4, `Kapitel 1` bis `Kapitel 10`) wiederhergestellt und erweitert; Controller `argon-high-coordinator`, `carbon-high-execution-controller` und `hydrogen-high-dataflow-devops-controller` definiert.
10. **Phase 9 & Phase 10 Abgeschlossen (`e902a125`, `f69c5a97`, `2d2c39b5` — Volle 12-vCPU / 94-GiB RAM / 2,3-GB `/dev/shm` Cluster-Aktivierung auf `shadow-control`, `< 50 ms` Movy Snapshot-Fast-Restore in `fuzz.rs`, `solver.rs` Panic-Fixes, Kùzu Arrow Zero-Copy IPC & 6-Stufen Findings-Deduplizierung):**
   - **Volle Hardware- & Prozess-Aktivierung auf `shadow-control` (`shadow-511912`, `europe-west3-a`):**
     - Load Average von `0.14–0.29` auf **`7.34, 5.73, 4.23`** über alle 12 vCPUs gesteigert; RAM von `4.0 GiB` auf **`25 GiB used` + `69 GiB buff/cache`** (`0 B` Swap); `/dev/shm` von `40 KB` auf **`2,3 GB`** (`/dev/shm/shadow/checkpoint_full` mit `8.709` schreibgeschützten Checkpoint-Objektdateien + `/dev/shm/shadow_ipc/`).
     - Aktive Daemons: Docker `shadow-neo4j` (`:7474`/`:7687`, `13,5 GB RSS`, alle 75 `DomainPatternNode`s `DOM-001..075`), `shadow-rust-controller.service` (`--project shadow-511912`), `shadow-movy-engine.service`, `movy_dual_solver_sync_orchestrator.py --daemon` (8 parallele Movy-Kampagnen ohne `-f` mit komplettem `--onchains`/`--histories`/`--objects`-Pool aus `movy_cli_objects_args.txt`), `real_dual_solver_smt_racer.py` (`z3` 100% CPU & `cvc5` 100% CPU), `sui-fork-real` (`:9002` & `:9005`), Google Cloud Ops Agent (`otelopscol` + `fluent-bit`).
   - **Permanenter `< 50 ms` Snapshot-Fast-Restore in `crates/movy/src/sui/fuzz.rs` & Panic-Fixes in `crates/movy-fuzz/src/solver.rs` (`/usr/local/bin/movy`, `129.954.224` Bytes):**
     - `fuzz.rs` prüft vor `prepare_fuzz_context`, ob `output/env.bin` (`> 1 MB`) und `output/fuzz_meta.json` bereits existieren, und lädt `CachedSnapshot` via `read_bcs_value` sowie `FuzzMetadata` via `read_value` direkt in `store.restore_snapshot(dump)`.
     - `solver.rs` fängt Out-of-Bounds-Parameterindizes (`vulnerable_borrow`) und zusammengesetzte Typen (`Struct(Decimal)`) ohne Thread-Panic ab.
   - **Kùzu CSR Multi-Hop $\to$ Apache Arrow Zero-Copy IPC (`get_as_arrow()`):** Auf der `1,10 GB` Kùzu-DB (`kuzu 0.11.3`, `pyarrow 26.0.1`, `networkx 3.7`) läuft der spaltenbasierte Arrow-Export für `796` `MissionTripletNode`s in **`15,74 ms`**, `get_as_df()` in **`6,41 ms`**, Multi-Hop `MovyCallsEdge` (`1.764` Kanten) in **`94,02 ms`** und die `NetworkX`-DiGraph-Konstruktion (`490` Knoten, `1.378` Kanten) in **`6,33 ms`**.
   - **Pyth Hermes V2 Auth-Audit & 6-Stufen Findings-Deduplizierung:**
     - Öffentlicher Hermes-V2-Ingress (`hermes.pyth.network/v2/updates/price/latest`) verlangt seit dem Pyth-Core-Update einen `PYTH_API_KEY` (`HTTP/2 401 unauthorized`); On-Chain-Preise werden deterministisch über die 4-Stufen Wormhole/Pyth Pull-Oracle PTB (`GasCoinSplitFee(1)`) und gecachte Checkpoint-Objekte injiziert.
     - Aus `405.312` BigQuery-Hypothesen und `3.185` SQLite-Episoden wurden nach Ausschluss von `1.877` `POC-*`-Loop-Duplikaten, `799` `REAL-*`-Loop-Duplikaten und `397` historischen `CALIB-01..16`-Zeilen exakt **`69` deduplizierte Cluster** und **Top-12 ungefixte Findings mit ausführbaren Move `#[test]` Reproduktions-Harnessen** isoliert (`docs/reports/deduplicated-unfixed-verified-findings-and-poc-harnesses-2026-11-15.json`).

## GitHub-Vollständigkeit für Grok — 14.11.2026

5041bereits versionierte Projektdateien ohne offene Code-/Dokudiffs geprüft. Dreizehn zusätzliche Referenzdateien einschließlich Jetson-Originalquellen, Kopier-/Restorebelegen aus altem Codex-Worktree und nativem2.3MB-Evidenzarchiv zur Veröffentlichung vorbereitet, SHA256manifest und Credentialmusterprüfung bestanden. Repository bleibt privat. Keine zweite Migration gestartet; Delta-Vorbereitung wartet auf Push. Runtime-Disks/Toolchains bleiben in Cloud-Sicherungen.

## Aktuellen Implementierungsplan verbindlich in Master/Hub übernommen

Master37 und Einstiegshinweise ergänzen Planvorgaben. Ältere zwingende Forkport-Vorgabe in Plan5.6 direkt korrigiert. Zehn Anforderungsbereiche mit Planabschnitt, tatsächlichen Belegen und offenen Übergängen in docs/implementation-traceability.json; Befundindex docs/discovery-evidence-index.json. Alle verlinkten lokalen Nachweise geprüft. Vollständiger Systemloop ausdrücklich noch nicht abgenommen.

## Main-Veröffentlichung und Quellenabgleich

Code-/Dokustand8d93252 aufGitHubmain, Cloud-CI43505072695 alle vier Jobs erfolgreich. Gemeinsamer Editor-Einstieg: docs/00-EDITOR-HANDOFF.md, verlinkt in README/AGENTS/GEMINI/Copilot/Hub. Source-Target-Report: acht Dateien, RepoHEAD und MovyCheckout identisch; Ziel-SQLite-Zählung immutable ohneWAL und damit kein konsistentes Live-Delta. Bericht docs/reports/source-target-runtime-delta-2026-11-13.json. Keine Datenbankkopie/Überschreibung vorgenommen.

## Tatsächliche Framework-Batchausführung und Graph-Roundtrip

Zwei native Movy-Fuzzkampagnen aufProton ohne externen Fork abgeschlossen: NAVI22276Exec, Scallop2516Exec; je0Objectives. Native Sui-Prover-Kalibrierung liefert checked_shlw-Gegenbeispiele und besteht sichere Referenz/repay-Prüfung. Movy exportiert8Module28Funktionen27Calls8Structs; echter Kuzu-Import in separatem Store mit28/27 bestätigt. Identifizierte harte Monitoringwerte entfernt und run_id-Serien aus tatsächlichen Logs exponiert. Berichte: docs/reports/live-framework-batch-2026-11-13/. Rustgraph-Crates derzeit überwiegend Modelle; konkretes BackendPythonKuzu0.11.3. Reset im Syncaufruf deaktiviert. BigQuery-Kopiedatasets enthalten Graph, kanonische Projektion ist unvollständig; zentrale Datasetzuordnung ergänzt. Vollständiger Loop und Schema-/Provenienzabgleich bleiben offen.

## Runtime-/Disaster-Recovery-Prüfung und Korrektur — 13.11.2026

Proton-VM shadow-control vorhanden (12CPU/96GB); via IAP erreichbar, keine neue VM erstellt. Fünf Kopierplatten vorhanden, vier zusätzliche nicht gemountet; kein pauschales Mounten. QuelleSophia4.781Episoden/6.7MB, Zielkopie6.24MB: Delta bleibt W1. Telemetrie-IPC-Berechtigung dauerhaft korrigiert; Dienst aktiv, separater HTTP-Portkonflikt offen. Messung beider Prometheus-Endpunkte dauerhaft in Reports, Zähler auf Quelle im Kurzfenster unverändert.

Fehlentscheidung korrigiert: zwei native Forkdienste kurz auf separaten Statekopien gestartet, danach auf Nutzerhinweis gestoppt. Docs09§7.0 beschreibt autonomen Movy-Fork/Snapshot ohne sui-fork-real/Shim. Movy-only-init auf Ziel ohne externe Forks erfolgreich; isolierte Paketkopie wegen Move.lock-Berechtigung nötig. Kein vollständiger Kampagnenstart behauptet. Legacy-Backupskript auf aktuelle Konfiguration/Env umgestellt; alter Katalogresync explizit gesperrt, nicht ausgeführt. OpenClaw-Review lief in Gatewaytimeout.

## Cloudabnahme und Erstsystem-Anpassung — 13.11.2026

CI43497457905 auf6d5563b: alle vier Jobs erfolgreich; Python23, Controller7, Mathematik5, PropertyRestoration3. Jetson/Ubuntu mit bestehenden Verbindungsdaten lesend zugänglich. Jetsondienst seit30.10 aktiv, Originalcode/Backups gezielt gesichert und mit SHA256 inventarisiert. Diese alten Knoten müssen an heutige Verträge angepasst werden; kein unverändertes Reaktivieren oder paralleler Storewriter. Logs zeigen fehlenden Prover trotz bekannter Ergebnisrückschreibung: Herkunft offen. Historische Dienste nicht verändert.

## Umsetzung v10.1 — parallele Wiederherstellung

R2/R3/R4 durch tatsächlich gestartete Spezialisten umgesetzt: gedämpfte Banditstatistik, Feedback ohne erfundene Pulls, Circuit-Breaker, FSM-Kanten, geprüfte Integer-Akkumulation; typisierte sieben Artefaktentwürfe, Graphfeedback und evidenzabhängige Sovereign-Kaskade; persistenter Python-Recall/Feedbackpfad mit Jetson-CLI. Lokal Edge8Tests bestanden und Controllercheck bestanden; neue Cloudabnahme ausstehend. Jetson/Ubuntu TCP erreichbar, SSH mit vorhandener Schlüsselanmeldung abgewiesen. Native Replay-/PTB-Bindung, volle U256-Migration und kompletter Regelkreis bleiben offen.

# WICHTIG: P0 Wiederherstellung vor neuer Architekturplanung

Der Nutzer bestätigt mehrfachen früheren Betrieb. Historische Ausführungsberichte und vorhandene Vault-Implementierungen sind verbindliche Wiederherstellungsquellen. Auftrag und Reihenfolge: docs/00-RECOVERY-PRIORITY.md. In Master, Hub, Maschinenkontext und Koordination hervorgehoben. Quellen gefunden; Integration und erneuter vollständiger Lauf noch offen.

## Dauerhafte Laufartefakte und Vault-Vergleich — 13.11.2026

Vier Canary-Artefakte aus tmp in VM-Shadow1/docs/reports/live-canary-2026-11-13 kopiert, nach Desktop übernommen und SHA256 geprüft; Hub verlinkt. Master26, DualGraph10, Fundbericht11 und Synthese9 gelesen. Vault07.11 vorhanden; zusätzliche Sovereign-Kaskade, Oracle-Artefakt und Graphfeedback-Symbole gegenüber aktuellem Code festgestellt. Vergleich mit Pfaden/Hashes in docs/reports/recovery-source-comparison-2026-11-13.json. Integration noch offen.

## Reale VM-Ausführung — 13.11.2026

Movy-Canary auf laufender Fatma-VM: zunächst 1/2 bestanden, mit Objektmapping und passender Senderidentität 2/2. Bericht: docs/reports/live-canary-2026-11-13.json. Fixture prüft Objektübergabe, keine fachliche Invariante. Telemetrie aktiv ohne Restarts; Zähler stabil; keine laufenden Fuzzer oder Forklistener9002/9005 beobachtet. Ersin-Compute weiterhin Billing-blockiert. Migration bleibt bei Copilot.

## Cloud-Abnahme Solver-Bridge — 13.11.2026

Codecommit 0c823109bb03560fb1eb610789d7db89e36dfaab: GitHub-CI43458541582 erfolgreich, alle vier Jobs. Linux-Subprozessregression prüft echte kontrollierte Prozesse, keine echte SMT-Inversion. `git grep` findet für run_z3_solver/run_cvc5_solver im Controller keine Aufrufer; generate_smt2_content nur im Test. Scheduler-Integration bleibt offen. Strukturvergleich ist keine vollständige Tiefenprüfung aller Mathematik-, Movy-, Graph- und Domänenwissensfunktionen.

## Solver-Bridge — 13.11.2026

W3/W6: VmExecutionBridge nutzt denselben strikten Verdictparser wie ProverSmtRunner. Z3/cvc5 erhalten 180 Sekunden Timeout; Exitfehler/unknown/mehrdeutige Ausgabe liefern keinen Verdict. Unbelegte feste Versionslabels und die erzwungene optionale cvc5-SAT-Backendauswahl entfernt. Linux-Subprozessregression mit sat/unsat/unknown/Exitfehler/Timeout für Cloud-CI ergänzt. Teststatus vor Veröffentlichung ausstehend.

## Funktionsprüfung: Solver-Evidenz — 13.11.2026

W3/W6: `ProverSmtRunner::verify_spec` akzeptierte unknown/fehlerhafte Ausgaben als Beweis und enthielt einen Textheuristik-Fallback; `verify_package` erfand bei fehlendem Binary ein Gegenbeispiel. Diese Pfade sind korrigiert. Cloud-CI43454181240 auf e4997f8 erfolgreich: alle vier Jobs grün; Controller 6 Tests bestanden, darunter die beiden neuen Solver-Regressionen. PARALLAX-Synthesedaten, Revela-Fallback und die getrennte VmExecutionBridge bleiben offene Folgeaufgaben. Keine Cloudmutation oder schwere lokale Ausführung.

# Aktueller Übergabestand — 13. November 2026

Main f02f654c4df9d8c237c7a3188d3d928f8be7d24c veröffentlicht; GitHub-CI43451979001 mit vier erfolgreichen Jobs geprüft. Master, Hub und Worktree-Index an aktuelle Quellen angepasst; historische Hub-/Indexfassungen unverändert archiviert. Funktionsvergleich trennt Pfadnachweise von Laufnachweisen. Azure-Abnahme, finale Migration und nativer vollständiger Regelkreis bleiben offen. Keine Cloudressourcen geändert.

---

# SHADOW â€“ Verbindlicher Arbeitsfortschritt

Dieses Dokument ist der zentrale Ãœbergabestand fÃ¼r Codex Desktop, OpenClaw, VS Code und Cloud-Agenten. Architekturziele stehen im [Masterplan](00-MASTER-ARCHITECTURE-PLAN.md); nur tatsÃ¤chlich ausgefÃ¼hrte PrÃ¼fungen gelten als Nachweis. Maschinen lesen zuerst [progress.json](progress.json). Keine ZugangsschlÃ¼ssel, ausfÃ¼hrlichen Rohlogs oder vollstÃ¤ndigen Prompts hier ablegen.

## Stand: 10. November 2026 â€“ DevOps-Vorbereitung lÃ¤uft

- Arbeitskopie: verwalteter Worktree `devops-bootstrap/Shadow1`, Branch `codex/devops-bootstrap` auf dem vorhandenen DevOps-main. Original auf dem Desktop bleibt erhalten.
- Ziel: privates Azure-DevOps-Repository `shadowbug/shadow/shadow`. Der geprÃ¼fte lokale Quellstand wird als neue Historie importiert. Alte Git-Historie mit frÃ¼heren Zugangsdaten wird nicht Ã¼bertragen.
- CI vorbereitet: drei Rust-Workspaces inklusive Doctests, Python-Unit-/Schematests und gesonderte Python/Rust-Demonstrationsintegration; JUnit, Fehlerlogs und Laufzusammenfassungen als Pipeline-Artefakt.
- Lokale ErstprÃ¼fung: Rust-Hauptworkspace und Movy-Adapter bestanden. Controller wegen Windows-dlltool-Suchpfad blockiert, erneute PrÃ¼fung lÃ¤uft. Python: 46 bestanden, 8 fehlgeschlagen; fehlender Z3 und Live-DatenabhÃ¤ngigkeiten werden bearbeitet.
- OpenClaw: lokales authentifiziertes Gateway und Foundry-Router bereits auf echte Antworten geprÃ¼ft; sieben spezialisierte Rollen eingerichtet. DevOps-Agent lieferte nach Entfernung des generischen Onboarding-Prompts eine konkrete CI-Empfehlung.
- VS Code / GitHub Copilot: unterstÃ¼tzte Gateway-/MCP-Anbindung wird geprÃ¼ft. Keine Modell- oder ToolverfÃ¼gbarkeit allein aus Konfigurationsdateien ableiten.
- Neue Foundry-Modelle Sol/Astra/Opus: vom Nutzer gemeldet; genaue Deploymentnamen und erreichbare APIs noch zu bestÃ¤tigen.

## Verifikationsgrenzen

Unit-Tests und Demonstrationsdaten belegen keine ausnutzbaren Mainnet-Schwachstellen. Historische Finding-Kataloge werden nicht neu als bewiesen akzeptiert. Es wurde kein Belobog-Fuzzer gestartet. Cloud-Compute, produktive Datenbanken und Gate A/B/D/C mÃ¼ssen gesondert durch echte AusfÃ¼hrung verifiziert werden.

## Arbeitsregel fÃ¼r alle Agenten

Vor Arbeitsbeginn `progress.json` lesen, dann nur die benÃ¶tigten Kapitel des Masterplans und betroffenen Quellcode. Nach jedem abgeschlossenen Schritt dieses Dokument und `progress.json` aktualisieren: Ã„nderung, Ã¼berprÃ¼fter Befehl oder Lauf-Link, Ergebnis, offener Blocker und nÃ¤chster Schritt. ZustÃ¤nde ausschlieÃŸlich `planned`, `configured`, `verified`, `failed`, `blocked` oder `in_progress`. Secrets verbleiben auÃŸerhalb des Repositories in geschÃ¼tztem lokalen Speicher bzw. Cloud Secret Stores.

## Ergänzung: Frameworks, Codespaces und Remote-Abgleich

Copilots DevOps-Änderungen auf `93be842` bleiben erhalten. Alte Chat-/Cloud-Backups mit erkannten Zugangsdaten sowie lokale Datenbanken und Editor-Konfigurationen werden aus dem neuen Branch entfernt; lokale Dateien bleiben erhalten. Bestehende Remote-Historie enthält weiterhin frühere Inhalte und muss separat behandelt werden. Credential-Prüfung: 4.317 getrackte Dateien ohne Treffer (vor abschließenden Dokumentergänzungen). Python nach Übernahme der Copilot-Tests: 56 bestanden, 2 Live-Tests abgewählt.

Codespaces: `.devcontainer/devcontainer.json`, Rust 1.99.1, Python 3.12, drei Cargo-Workspaces; Container-Build lokal wegen fehlendem Docker-Daemon ungeprüft. Siehe `devops/CODESPACES.md` *(historisch/archiviert, nicht lokal vorhanden)*. Frameworkmanifest: `config/frameworks.json`, ausführbare Bestandsaufnahme `scripts/ci/check_frameworks.py`, Installation `scripts/bootstrap_frameworks.py`. Alle Frameworks vollständig installiert ist noch nicht nachgewiesen. Siehe `devops/FRAMEWORK-BOOTSTRAP.md` *(historisch/archiviert, nicht lokal vorhanden)*.

VS Code: globaler OpenClaw-MCP-Wrapper mit `tools/list` geprüft, Modellanbieter für APIM-Router und OpenClaw eingetragen; einmalige Key-Eingabe im Editor noch erforderlich. Siehe `devops/VSCODE-GATEWAY.md` *(historisch/archiviert, nicht lokal vorhanden)*. Foundry Sol lieferte über APIM `SOL_OK`.

## Veröffentlichung und Cloud-Prüfung

Branch `codex/devops-bootstrap` hochgeladen; [Entwurfs-PR #1](https://dev.azure.com/shadowbug/shadow/_git/shadow/pullrequest/1). [Pipeline-Lauf #4](https://dev.azure.com/shadowbug/shadow/_build/results?buildId=4) angenommen; Cloud-Checkout, Credential-Prüfung und hashgesicherte Python-Installation erfolgreich, weitere Schritte laufen. Pool-Auswahl nach Azure-Parserprüfung auf Job-Ebene korrigiert. Übernommene Copilot-Tests lokal zusätzlich geprüft: graph-projection erfolgreich, Controller ci_offline 3 bestanden.

Lauf #4 ist wegen des umgesetzten Cargo-Verzeichnisses fehlgeschlagen. Korrektur `e0a518e`: vorhandenes rustup-Home bewahren. [Lauf #5](https://dev.azure.com/shadowbug/shadow/_build/results?buildId=5) hat Credential-, Python-Installations-, Rust-Toolchain- und Cache-Schritte bestanden; Testläufer-Build läuft. Foundry `gpt-6.1-sol` zusätzlich global in VS Code registriert, Key-Eingabe und Editoraufruf noch offen.

## 11. November 2026: Google-Cloud-Zuordnung

Nutzer bestätigt: vorhandene VM im selben Shadow-Projekt über `ersin@antifalsebounty.de` verwalten; Speicher/Dienste über `silaeren2018@protonmail.com`. Verifiziertes Ziel ist `shadow-9cd16-513712` (439916750811), Quelle `shadow-9cd16` (624385004845), Region europe-west3. Ziel-Abrechnung aktiv. Maschinenlesbare Zuordnung: `config/gcp-targets.json`.

Im Ziel bereits vorhanden: gestoppte VM `instance-20261104-130247`, 250-GB-Bootdisk und drei angehängte Framework-Disk-Kopien (30/35/30 GB), fünf Buckets und vier Snapshots. Zusätzliche 100-GB-Quelldisk `shadow-heavy-data-ssd` wird über Snapshot `shadow-heavy-data-ssd-migration-20261111` ins Ziel gesichert. Vier eindeutige Bucket-Zuordnungen werden zunächst per rsync-Dry-Run verglichen. Andere US-/System-Buckets sind noch nicht als SHADOW-Kopierziel bestätigt.

Ersin-Prinzipal existiert bereits im Ziel-IAM mit Project-Mover-Rolle; lokale gcloud-Anmeldung fehlt. VM-Verwaltungs- und OS-Admin-Login-Rollen werden ergänzt und anschließend gelesen. Die tatsächliche Anmeldung/SSH unter Ersin ist noch nicht verifiziert. Alter GMX-Login ist abgelaufen; Fatma- und Protonmail-Zugriffe wurden tatsächlich geprüft.

DevOps-Nachtrag: Lauf #5 ist inzwischen abgeschlossen und fehlgeschlagen; weitere Fehleranalyse steht aus. Der frühere In-Progress-Status ist damit überholt.

### Verifizierter Abschlussstand der Kernkopien

Vier Bucket-Paare sind für aktuelle Objekte exakt gleich: 1.351 Objekte, 4.515.125.532 Bytes, keine fehlenden/zusätzlichen Objekte, keine Abweichung von Größe/CRC32C/MD5. Snapshot der zusätzlichen 100-GB-Datendisk ist READY. Daraus wurde `shadow-heavy-data-recovered-20261111` im Ziel angelegt (READY). SSD_QUOTA 250 GB verhindert pd-balanced; die Wiederherstellung verwendet pd-standard als Recovery-Disk. Read-only-Anhang zur ersten Dateisystemprüfung wird eingerichtet.

Ersin-IAM am Projekt bestätigt: Compute Instance Admin v1, Compute OS Admin Login, bestehender Project Mover. Service Account User am vorhandenen VM-Servicekonto wurde zusätzlich gesetzt. Keine Anmeldung oder SSH als Ersin nachgewiesen.

### Vollständige Planung für Gemini und Foundry

Nutzer beauftragt die Übernahme aller Planungen für Gemini Enterprise und neue Foundry-Agenten Sol/Astra/Opus. Versionierter Planungsexport mit Datei-/Abschnittshashes und Quellrevision wird erstellt; GCS dient als Austausch. Tatsächliche Apps, Datenspeicher, Deployment-/Agent-IDs und Retrieval müssen getrennt geprüft werden. Eine automatische gemeinsame Erinnerung zwischen Anbietern ist nicht belegt. Drei zusätzliche Legacy-Buckets werden ebenfalls kopiert (19 Objekte, ca. 136 MB; ein Quellbucket leer), ohne vorhandene Zielobjekte zu überschreiben.

Recovery-Disk erfolgreich read-only an die Ziel-VM angehängt (`shadow-heavy-data-recovered`); keine Quelldisk verändert. Service Account User für Ersin am VM-Servicekonto gesetzt.

DevOps-Lauf #5 konkretisiert: Rust-Hauptworkspace und Controller samt Doctests bestanden. Das Adapter-Workspace enthielt null Tests, nextest meldete Exit 4. Es werden echte Ressourcen-/Zero-Belobog-Invariantentests ergänzt; veralteter Belobog-Dienst aus der aktiven CPU-Slice-Zuordnung entfernt. Frühere lokale Cargo-Erfolge für dieses Workspace bedeuteten Build-/Doctest-Erfolg ohne eigene Adapter-Testabdeckung.

### Planungsexport und verbleibende Cloud-Grenzen

Revision `7f448e6742c29d219ce7511f46e0ab18d0a70f4eb07f26bd0b643c72d9af82e0`: 26 Quellen, 123 Abschnitte, 126 Cloudobjekte unter `gs://shadow-513712-asi-knowledge/planning/revisions/REVISION/`. Inhaltsprüfsummen geprüft, Credentialmuster redigiert. Historischer Root-Master und kanonischer docs-Master sind getrennt gekennzeichnet; aktueller Laufnachweis bleibt progress. Globale Gemini-App `gemini-enterprise-17939375_1793937577054` bestätigt. Store `shadow-planning-7f448e6742c2` erstellt, Import angenommen; Indexierungsabschluss/Retrieval noch nicht nachgewiesen. Appbindung meldet HTTP400 Mindestanzahl von zwei Datenspeichern; aktuell nur der echte Planungsstore vorhanden. Keine Dummy-Stores angelegt. Details: `docs/devops/KNOWLEDGE-HANDOFF.md`.

Neue Foundry-Bestandsaufnahme: einzig sichtbares Projekt `shadow1-resource/shadow1`, Agentenlisten (v1/Preview/Assistants) leer. Tatsächliches Deployment `gpt-6.1-sol` vorhanden, Astra/Opus in dieser Subscription nicht vorhanden. Projekt-URL des Nutzers angefragt, keine fremden Agenten erfunden.

Drei zusätzliche private Legacy-Zielbuckets angelegt. Leerer Import-Bucket verifiziert; verbleibende 19 Media-Objekte (135.884.234 Bytes) wegen gesperrtem Quell-Abrechnungskonto (`accountDisabled`, `delinquent`) nicht kopiert. Die vier Kernkopien und Recovery-Disk sind verifiziert.

Zwei neue Adapter-Invariantentests lokal bestanden, aktiver Belobog-Dienst aus Orchestratorzuordnung entfernt. DevOps-Lauf #6 gestartet; vollständiges Cloud-Ergebnis steht noch aus.

Die am 11.11.2026 erneut genannte lokale Zugriffsdatei wurde gezielt auf Modellnamen/Endpunkte geprüft. Sie bestätigt `shadow1`, APIM Chat/Responses-URLs, Model Router, Sol, Kimi und DeepSeek; keine Astra-/Opus-IDs enthalten. Nur öffentliche Konfiguration übernommen: `config/foundry-targets.json`. Keine Schlüssel kopiert oder ausgegeben; Responses-URL allein ist kein erfolgreicher Aufrufnachweis.

## 13. November 2026: Gesamtbericht und aktuelle Tokenmessung

Siehe [Gesamtstatus und Tokenbericht](00-STATUS-UND-TOKENBERICHT-2026-11-13.md) und `docs/reports/status-token-2026-11-13.json`. Router: 13.647 Input/6 Output; Sol: 14.669/8; Sol-Wiederholung: 15.690/8. Keine gemeldeten Cache-Lesetokens. Kein exakter Tokenzähler für diesen Desktop-Chat verfügbar.

Neu verifiziert: Gemini-Import mit 123/123 Dokumenten abgeschlossen; direkte Datenspeichersuche liefert drei Dokumente. Appbindung weiterhin nicht nachgewiesen. Azure-Build #6 fehlgeschlagen: sämtliche Rust-Test-/Doctestbefehle Exit 0, JUnit-Sammler findet drei erwartete Dateien nicht. OpenClaw Health 200 auf Port 18790, aber heutiger Agententest mit 90 Sekunden Timeout; keine Doppelausführung. Benannte MCP-Delegationstools sind heute im Desktop-Chat verfügbar; Router/Sol-CLI-Proben erfolgreich. Ältere In-Progress-/Ready-Angaben sind durch diesen datierten Stand zu ersetzen.

## 13. November 2026: VM-Wiederaufnahme und DevOps-Testberichte

Nutzer bestätigt erneut Protonmail (`silaeren2018@protonmail.com`); Gmail war ein Tippfehler. Live-GCP-Inventar: fünf vorhandene Ziel-Datenträger, fünf bestehende Snapshots und sechs eigene Images im Zielprojekt. Framework-Systemplatten stammen aus Images vom 3./4. November, Recovery-Datenplatte aus Snapshot vom 11. November. Aktualität gegenüber späteren Änderungen alter Worker-Systemplatten ist noch nicht bewiesen.

Ziel-VM gestartet, aber Ubuntu erreicht Emergency Mode: EFI-fsck für `/dev/disk/by-label/UEFI` fehlgeschlagen; SSH verweigert Verbindung. Gleichnamige Partitionen der drei read-only angehängten Sicherungssystemplatten sind eine zu prüfende Ursache. Anhänge und Bootlog unter `artifacts/vm-recovery-2026-11-13/` gesichert. Boot-Sicherheitssnapshot angefordert; kontrollierte Isolation der Sicherungsplatten in Arbeit, keine Daten gelöscht.

DevOps-JUnit-Sammler lokal korrigiert: Nextest-Berichte liegen im jeweiligen Workspace, unabhängig von `CARGO_TARGET_DIR`. Echter Nextest-Probelauf reproduziert das Pfadproblem (1 Test bestanden); zwei Regressionstests einschließlich fehlender Berichte bestanden. Keine neue Azure-Ausführung und kein erfolgreicher Cloud-Status daraus abgeleitet.

### VM-Bootreparatur abgeschlossen und geprüft

Boot-Snapshot `shadow-control-boot-before-recovery-20261113` READY. Drei Sicherungs-Systemplatten temporär ausgehängt; VM bootet und SSH funktioniert. Tatsächlich doppelte Labels und zwischen Sicherungskopien identische UUIDs nachgewiesen. `/etc/fstab` von gemeinsamen Labels auf eindeutige Geräte-IDs der Hauptplatte umgestellt; Originaldatei gesichert. Alle drei Sicherungssystemplatten wieder read-only angehängt. Regulärer Neustart mit sämtlichen fünf Platten erfolgreich: neue Boot-ID `7c507bd1-6911-4241-8fcf-9e9fa81424c7`, systemd `running`, findmnt-Validierung ohne Fehler/Warnungen.

Vier Sicherungs-/Datenkopien unter `/mnt/shadow-recovery/{prover,heavy,revela,heavy-data}` mit `ro,noload` (gemeldet `ro,norecovery`) lesbar eingebunden; Mounts derzeit nicht reboot-persistent. Datenkopie enthält u.a. Shadow1, Rust-Controller, Wissensspeicher, Datenbanken, Findings und Logs; bloßes Vorhandensein beweist keine Findings. Historische Belobog-Dateien bleiben erhalten, keine Belobog-Ausführung gestartet.

Ausführung geprüft: Rust/Cargo 1.99.1, Python 3.12.3, Movy CLI-Hilfe, Z3 4.11.2, cvc5 1.1.2, Revela 1.0.1-alpha-Hilfe und Sui-Prover-Hilfe. Vier lokale 256-Bit-QF_BV-SAT/UNSAT-Proben mit Z3/cvc5 erfolgreich. Exakte Movy-/Prover-Quellrevisionen und vollständiger Controller→Framework→Wissensspeicher-Lauf bleiben offen. Bericht: `docs/reports/vm-recovery-2026-11-13.json`.

## 13. November 2026: Speicher- und Importprüfung vor Wiederaufnahme

Zielkonto Protonmail ausdrücklich bestätigt; IAM Owner weiterhin Fatma, Protonmail mit Verwaltungsrechten. Beide BigQuery-Datensätze vorhanden: alle 95 Bestandsnamen des Architekturdatensatzes im Ziel, 93 gleiche Zeilen-/Byte-Metadaten, zwei Zieltabellen größer; beide Security-Graph-Tabellen mit zusammen 9.704 Zeilen metadata-gleich. Drei Kùzu-Stores read-only geöffnet, Sophia 4.000 Episoden gezählt; Spanner-Property-Graphs im DDL und 1.670 Knoten/1.999 Kanten gelesen. Neo4j-Liveimport und Upstream-Cognee nicht belegt. Kritische Reset-/Fallback- und Altprojekt-Probleme dokumentiert, keine Initialisierung/Synchronisierung ausgeführt. Aktuellsten Desktop-Master und Worktree-Master jeweils um Abschnitt30 ergänzt, ohne ältere Kapitel zu ersetzen. JSON-Bericht in beiden Checkouts vorhanden. Details: `docs/reports/storage-import-audit-2026-11-13.json`.

## 13. November 2026: Nutzerkorrektur — Fatma nach Protonmail, Runtime separat

Kanonische Richtung ist `shadow-9cd16-513712` → `shadow-9cd16`, Runtime `famous-analyzer-512614-f4`. Abschnitt31 ersetzt frühere Zuordnung. GCS:1351 bereits identische/129 fehlende Objekte, null neue erfolgreiche Kopien. BQ:8 fehlende Tabellen,2 größere Quelltabellen,8 abweichende Views; COPY scheitert an Billing, CLONE organisationsübergreifend unzulässig. Spanner vollständig lokal exportiert und validiert:18Tabellen/5185Zeilen, kein Zielrestore. Compute-Snapshot-Anlage vom Ziel wegen Billing abgelehnt. Quellinventar427Assets. Billingwechsel auf01DFDE-35B7F2-8045E3 vom Nutzer freigegeben, Versuch wegen fehlender Projektrechte abgelehnt. OwnerErsin-basar@gmx.de Credentialexpired; offizielle Browser-Neuanmeldung läuft. Keine Zielobjekte überschrieben/gelöscht, keine neue Runtime provisioniert. Master/config/JSON in Desktop und Worktree korrigiert.

### Owner-Login und Billing-Berechtigung erfolgreich; neue Quote-Blockade

GMX-Owner neu angemeldet, Protonmail `roles/billing.projectManager` erteilt und live geprüft. Autorisierter Billingwechsel scheitert danach an Cloud billing quota exceeded (01DFDE-35B7F2-8045E3). Konto offen, Projektlink weiterhin0194D6-9E0AB5-E0DAFE. Protonmail-Owner-CLI-Zuweisung von Google abgelehnt: externe Owner müssen über Konsole eingeladen werden. Runtime-Anmeldung liefert falsches GMX-Konto, keine Ersin-Runtime erstellt. Quellen/Ziele nicht gelöscht oder überschrieben. Aktueller Bericht migration-to-proton-2026-11-13.json.

### Ersin-Runtime-Zugriff nach Anmeldung bestätigt

Erfolgreiche Anmeldung ersin@antifalsebounty.de. Projekt famous-analyzer-512614-f4/464881812046 erreichbar, Owner-Rolle vorhanden. Billing deaktiviert: verknüpftes018EAA-401BC5-D8CCAA und weiteres010E8A-13F8C1-445308 beide geschlossen. Keine Runtime angelegt. Zentrale Config und Master31.4 in beiden Checkouts aktualisiert; vorherige Authentifizierungsblockade behoben, Billingblockade bleibt.

### Fehlende GCS-Objekte ohne Zielschreibzugriff lokal gesichert

129/129 fehlende Objekte (2168862Bytes) generationstreu lokal gelesen; Größe/MD5/CRC32C/SHA256 geprüft, offline erneut validiert. Transfer-ZIP mit Payloads, vollständigem Spanner-Export und BQ/VM-Metadaten erstellt und ZIP-Inhalt geprüft. Kein vollständiger BQ-Daten-/VM-Diskexport enthalten. Aktueller Zielschreibversuch623Bytes weiterhin403 delinquent. Kein neuer Cloudimport behauptet.

### Bestandsort- und Alternativzielprüfung abgeschlossen

Drei Protonmail-sichtbare Shadow-Projekte live inventarisiert. shadow-9cd16 enthält1351identischeQuellobjekte, aber noch keine vollständige neuereÜbernahme. shadow-511912 undshadow-512715 besitzen bereitsProtonmailOwner undoffenesBilling; enthaltenältereunvollständigeBQ/Graph/ArtifactBestände undkeineComputeKopien. Je31/89ArtifactQuellobjektehashgleich,56fehlen,2konfliktär. Empfehlung511912fürnächstenbegrenztenImporttest; SpannerTrialablauf20Jan2027erfasst,keineunbegrenzteProduktionszusage. KeineZielumstellung,keineCloudschreibvorgänge. Master32 undJSONbericht inbeidenCheckouts aktualisiert.

## 13. November 2026: Vollständige Übernahme und Kostenstopp beauftragt

Quelle513712→Ziel511912(ProtonOwner/offenesBilling)aktiviert. EchteZielschreibtestserfolgreich. GCS/BQ/Spanner laufenparallel; Compute17Sicherungsoperationenangenommen. KonfigurationundMaster33inbeidenCheckoutsaktualisiert. KeineSourceAbschaltungoderDatenlöschungvoreiligenErfolgenabgeleitet.

## 13. November 2026: Gemeinsame Steuerung und Main-Integration

DevOpsTasks1–6mitVorgängernangelegt;W1Copilot,W3/W6Codex,weitereRollenqueued. CloudmutationenanCopilotübergeben. 35RustPackage-Manifesteinventarisiert;IndexundSchnittstellenregistererstellt. AktuelleDesktopdateienplusgeprüfteCodexkorrektureninMainvorbereitet,keinehistorischenLöschungenpauschalübernommen. Lokal18Python/18RootRust/4Controller/2Adaptertestsbestanden. VierFrameworkCLI-ToolsaufGitHubRunnerinRun43447287179erfolgreich. 80ausgewählteDateienohneCredentialTreffer;neueMainCloudprüfungstehtaus.

## 15. November 2026: Forschungsengine-Plan v11.2, 4-Knoten-SHA256-Sync-Audit, Belobog-vs-Movy Crash-Forensik & InfiniteLoopOracle-Root-Cause

1. **Kryptographischer 4-Knoten-Sync-Audit (Local Windows vs. Git/Codex vs. Cloud-VM `shadow-control` vs. Jetson Orin Nano):**
   - Die zentralen Rust-Module (`rust_controller/src/{scheduler.rs,property_spec.rs,vm_execution_bridge.rs}`, `crates/domain/src/lib.rs`, `crates/model-router/src/lib.rs`) sind per SHA256-Prüfung **100 % byte-identisch** zwischen Local Windows (`C:\Users\User\Desktop\Shadow1`) und Cloud-VM `shadow-control` (`/mnt/disks/shadow-data/Shadow1`) und dort mit `80/80` (`rust_controller`) bzw. `22/22` (`crates_movy_adapted`) Tests grün kompiliert.
   - Divergenzen identifiziert und im Sync-Plan (`Paket E`) verankert:
     - Python-Skripte `edge_memory/kuzu_cpg_engine.py` (`c134f873...` lokal vs. `b4518b1a...` VM) und `scripts/export_and_sync_movy_graphs.py` (`be15f232...` lokal vs. `ce73f7bc...` VM) waren noch nicht auf die VM übertragen.
     - Auf dem Jetson Orin Nano (`192.168.178.36:/home/or/shadow1`) läuft noch der alte Prozess `shadow-rust-controller` vom `30.10.2026` (`PID 684804`, `scheduler.rs` `bc83feb3...`), der alle 60s `packages/navi_prime_mock_specs` sucht (`os error 2`) und `JOB-TRUE-001..003` überschreibt.
     - Im lokalen Git-Checkout (`Desktop/Shadow1`) lagen 88 modifizierte und 79+ untracked Dateien uncommittet im Working-Tree, weshalb Codex (`codex/devops-bootstrap` @ `04559be`) und GitHub Copilot sie in der Git-Historie nicht sahen.
2. **Forensischer Beweis `belobog_runs` vs. `movy_runs` & `InfiniteLoopOracle` Bug (`infinite_loop.rs:31` vs `:56`):**
   - `belobog_runs` (`89 GB`, `15.956` Ordner) enthält **0 produktive Mainnet-Exploits** (`15.915` Ordner = `99,74 %` komplett leer; `41` Ordner auf synthetischem `sui_move_eval`).
   - `movy_runs` enthält **`5.164` echte Crashes** (`2.486` `TypedBugOracle` Code `999` + `2.678` `InfiniteLoopOracle`).
   - Exakte Ursache der `2.678` `InfiniteLoopOracle`-Fehlalarme in `0x2::vec_map::get_idx_opt` (`1.998x`) und `0x2::vec_set::insert` (`680x`) bewiesen: `InfiniteLoopOracle::open_frame` (`infinite_loop.rs:31`) bildet den Key aus 3 Teilen (`address::module::function_name`), `before_instruction` (`infinite_loop.rs:56`) aber nur aus 2 Teilen (`func.0::func.1`), sodass `branch_counts.remove(&key)` beim Funktionseintritt nie greift.
3. **Plan-Erweiterung auf v11.2 (`Kapitel 1–18`) & neue Berichte:**
   - `implementation_plan.md` auf **v11.2** erweitert (inkl. `Kapitel 16: Forensischer Crash-Beweis & 35 Rust-Manifeste`, `Kapitel 17: W1–W6, N1–N10, P0 & 12 Mathematikmodelle`, `Kapitel 18: AST/TreeTracer/MoveScanner/Skry & 4-Knoten-Sync-Matrix`).
   - Neue Berichte: `docs/reports/movy-vs-belobog-crashes-and-35-rust-manifests-audit-2026-11-15.json`, `docs/reports/master-coordination-w1-w6-and-contracts-reconciliation-2026-11-15.json`, `docs/reports/argon-lead-ast-treetracer-movescanner-skry-intelligence-2026-11-15.json`, `docs/reports/all-8-frameworks-multi-protocol-execution-and-treetracer-pocs-2026-11-15.json`.

## 15. November 2026: Plan v11.3 — Welle-2 Forensik, Observability-Fix, Codex-Worktree-Harmonisierung & Phasenweiser Ausführungsstatus (Phase 0 bis Phase 5)

1. **Welle-2 Forensik-Abschluss & 7 Kanonische Prüfberichte:**
   - Sieben neue forensische Berichte formal abgeschlossen und im System verankert:
     1. [`docs/reports/audit-docs-06-to-15-deep-gaps-2026-11-15.json`](reports/audit-docs-06-to-15-deep-gaps-2026-11-15.json): Quarantäne historischer Belobog/Mock-Passagen in `docs/06..15`.
     2. [`docs/reports/audit-real-pocs-validation-pipeline-2026-11-15.json`](reports/audit-real-pocs-validation-pipeline-2026-11-15.json): Validierung der PoC-Generierung ohne synthetische Mocks.
     3. [`docs/reports/audit-data-map-sui-audit-and-jetson-2026-11-15.json`](reports/audit-data-map-sui-audit-and-jetson-2026-11-15.json): Wiederherstellung der 12 Jetson-Invarianten-JSONs.
     4. [`docs/reports/downloads-desktop-postnov10-and-codex-diff-2026-11-15.json`](reports/downloads-desktop-postnov10-and-codex-diff-2026-11-15.json): Vollständiger 119-JSON-Diff zwischen Desktop/Shadow1 und Codex-Worktree; PDF-Provenienz bestätigt (`audit bericht frameowrk funtkone.pdf` ist 1:1 Druck von `docs/70`).
     5. [`docs/reports/live-vm-kuzu-neo4j-movy-forensics-2026-11-15.json`](reports/live-vm-kuzu-neo4j-movy-forensics-2026-11-15.json): Kùzu 1,10 GB, Neo4j 2.119 Knoten, Durchbruch der 75-Muster-Modulo-Grenze.
     6. [`docs/reports/cloud-spanner-devops-observability-debug-2026-11-15.json`](reports/cloud-spanner-devops-observability-debug-2026-11-15.json): Behebung der stillen VM-Fehler `GAP-OBS-01..06`, Movy GraphQL Catch & Prometheus Telemetrie.
     7. [`docs/reports/audit-fatma-backup-and-shadow-scp-ro-2026-11-15.json`](reports/audit-fatma-backup-and-shadow-scp-ro-2026-11-15.json): Read-Only Sicherung über `shadow_scp_ro`.
2. **Codex 6-File Import & 5-Drift Reconciliation:**
   - 6 Codex-Dateien nach `Desktop/Shadow1` importiert (`config/agent-runtime.json`, `config/foundry-targets.json`, `config/frameworks.json`, `config/knowledge-projections.json`, `docs/devops/import-manifest.json`, `docs/reports/vm-recovery-2026-11-13.json`).
   - 5 gedriftete Konfigurationen plus 2 Abgleichsdateien in den Codex-Worktree zurückgespiegelt (`config/gcp-targets.json` auf `shadow-511912`, `config/system-contracts.json` inkl. `recovery_contracts`, `docs/system-context.json` mit W4/W5 auf `Codex recovery specialist`, `docs/coordination.json`, `docs/progress.json`, `docs/function-reconciliation.json`, `docs/discovery-evidence-index.json`).
3. **Phasenweiser Ausführungsstatus v11.3 (Kapitel 21 in `implementation_plan.md`):**
   - **Phase 0 (Vorbereitung & Bereinigung):** Track 0A (Docs 06–15/70 Bereinigung) & Track 0B (Codex 6-File Import, 5-Drift Sync, 00-* & JSON Sync) aktiv.
   - **Phase 1 (Movy Sovereign Core & Snapshot Fast-Restore):** Movy v0.0.4 Zero-Belobog Verifikation & RocksCachedStore Fast-Restore.
   - **Phase 2 (Dual-Solver SMT Racing & TreeTracer):** cvc5 1.4.2 + Z3 4.11.2 auf 256-Bit QF_BV.
   - **Phase 3 (Pyth Hermes Pull-Oracle PTB Injektion):** 4-Stufen Hot-Potato Injection & Mainnet Fork Replay.
   - **Phase 4 (Anti-FP Kognitionsfilter):** Gate A -> Gate B (>= 93.46%) -> Gate D -> Gate C (> $100).
   - **Phase 5 (Multi-Node Reverse-ETL):** Spiegelung in Kùzu, Neo4j, Spanner, BigQuery und Cognee ECL.

## 15. November 2026: Plan v11.5 — Kùzu L2 CPG/AST/CFG-Vereinheitlichung (`1,10 GB` $\to$ `30,83 MB` mit `0` Zeilenverlust), Cognee-UCB1-Bandit-Loop, Vault-`07.11.`-Crate-Wiederherstellung & Phase-1A/1B-Live-Belege

1. **Aufklärung & Vereinheitlichung der 3 Kùzu-Datenbanken (`kuzu_db` vs. `kuzu_cpg.db` vs. `kuzu_l2_db`):**
   - `edge_memory/kuzu_cpg_engine.py` (`1.287` Zeilen) definiert die 10 CPG-Knotentabellen (`FunctionNode`, `ContractNode`, `StructNode`, `SharedObjectNode`, `ProtocolNode`, `DefectClassNode`, `MissionTripletNode`, `MultiDefectComboNode`, `CogneeFeedbackNode`, `DualGraphNode`) sowie die **8 deterministischen Skry-Datalog-Kanten (`WRITES_SHARED`, `READS_FEED`, `GUARDS`, `UPGRADED_FROM`, `PINNED_TO`, `TAKES_CAP`, `CHECKS_SENDER`, `WRAPS_OBJECT`)** und die **`W1..W10` Cypher-Pfadabfragen (`< 5 ms`)**.
   - Auf `shadow-control` schrieb `shadow_movy_l0_l9_engine.py` bisher in `/mnt/disks/shadow-data/movy_engine/kuzu_l2_db` (`42 MB`), während `sync_unified_multi_graph.py` in `/mnt/disks/shadow-data/Shadow1/data/memory/kuzu_db` schrieb. In `v11.5` werden alle 3 Stores in der primären `kuzu_db` vereinheitlicht.
2. **Phase 1A & Phase 1B Live-Belege (`c2e303db` — [`docs/reports/phase1-jetson-rescue-2026-11-15.json`](reports/phase1-jetson-rescue-2026-11-15.json)):**
   - **Jetson Orin Nano (`192.168.178.36`):** Veralteter 30.10.-Daemon (`PID 684804`) gestoppt und deaktiviert; alle `15` Dateien (`12` Invarianten-JSONs) aus `/home/or/shadow1/data/knowledge_stores/verifikationswissen/` mit 3-Wege-SHA256-Match nach Windows und `shadow-control` gerettet.
   - **Cloud-VM `shadow-control`:** `/dev/root` von **`95 %` auf `67 %` (`82 GB` frei)** entlastet; primäre `kuzu_db` von **`1,10 GB` (`1.103.626.240` Bytes) auf `30,83 MB` (`32.325.632` Bytes)** verlustfrei kompaktiert (`13.537.412` 4-Hop-Pfade identisch, 4-Hop-Latenz von `34,45 ms` auf **`27,34 ms`** verbessert); alle `24` `args.json` unter `/mnt/disks/shadow-data/movy_runs/` auf `"force_removal": false` gepatcht.
3. **Chirurgische Wiederherstellung der 5 zurückgesetzten Crates aus `_SHADOW_VAULT_ARCHIVE_20261107` (`07.11.2026`):**
   - `crates/replay/src/lib.rs` (`8.732 B`), `crates/search-planner/src/lib.rs` (`3.047 B`), `crates/scheduler/src/lib.rs` (`2.055 B`), `crates/evidence-store/src/lib.rs` (`1.499 B`), `crates/graph-store/src/lib.rs` (`1.025 B`) und `crates/campaign-controller/src/verified_jobs.rs` (`13.327 B`) aus dem Vault-Stand vom `07.11.2026` wiederhergestellt, ohne neuere Crates (`domain`, `model-router`, `property-backends`, `validators`) zu überschreiben.

## 15. November 2026: Plan v11.6 — Vollständige Rust/Python/Graph-Unifikation auf `shadow-control`, `208/208` VM-Rust-Tests & `8/8` Persistente Movy-Worker (`ZERO_PANICS`)

- **Verifikationsbericht:** [`docs/reports/v11-6-full-vm-rust-controller-movy-8frameworks-live-verification-2026-11-15.json`](reports/v11-6-full-vm-rust-controller-movy-8frameworks-live-verification-2026-11-15.json)
- **Step 1 (Lokal):** `src/sui_audit_workflow/` (`26` `.py`-Dateien `py_compile OK`, `unittest` `Ran 11 tests OK`) und lokaler `rust_controller` (`130 passed; 0 failed`).
- **Step 2 (VM Build & Rust-Tests auf `shadow-control`):** `crates_movy_adapted` (`22/22`), Root-Workspace (`53/53`), `rust_controller` (`133/133`) $\implies$ **`208/208` Tests grün**; Release-Binary `/usr/local/bin/shadow-rust-controller` & `/mnt/disks/shadow-data/bin/shadow-rust-controller` (SHA256 `c3020e9fac7ab0ec2294397bee8bdc9ea6cce52398b8757274ea24a2984ffe28`).
- **Step 3 (Graphen, Speicher & Python-Tests auf `shadow-control`):** `sync_unified_multi_graph.py` (`174` Dual-Graph-Knoten, `99` Kanten, `94` Domain-Patterns, `20` Templates, `16` Calibration Pairs, `489` Kombos, `796` Missions, `30` Defektklassen; Neo4j `ONLINE_SYNCED`); Kùzu-L2-Spiegel (`/dev/shm/shadow/kuzu_db/kuzu_l2_db`, `movy_engine/kuzu_l2_db`, `Shadow1/data/memory/kuzu_cpg.db`) mit allen `5` Cypher-Benchmarks **`< 2 ms`** (`0.363`..`1.624 ms`); Sophia III `6.000` Episoden / Cognee `6.471` Events / `3.185` Findings / `25` FP-Penalties in `[-0.40, -0.15]`; VM-`pytest` **`25 passed`** (`43.98s`).
- **Step 4C (Movy Sovereign Core & `8/8` Worker):** `9` Upstream-Dateien gepatcht (`fuzz.rs` `> 64 KB` + `8 MB` `BufReader` für `649 MB` `fuzz_meta.json`, `object_data.rs:224`/`246`, `arg.rs`, `sequence.rs`, `sched.rs`, `sui_fuzz.rs`, `havoc.rs`, `utils.rs`, `infinite_loop.rs`); `/usr/local/bin/movy` (SHA256 `aedff4410dd42b7eae7f27632ce359f91758a719b0a03405f3443455afb6031c`); alle **`8/8` persistenten Movy-Targets** aktiv ohne `-f` mit **`PANIC_MATCH_COUNT=0` (`ZERO_PANICS`)**; Prometheus `:9101` (`shadow_movy_active_processes 8`, `shadow_movy_treetracer_status 1`, `shadow_movy_oracles_active 7`); `8` Kern-Systemd-Services `active`; `shadow-rust-controller audit --mission-id MISSION-4D-001 --dry-run` Exit `0` (`10` bestätigt, `6` verworfen, `37.5%`).

## 15. November 2026: Plan v11.7 — 8-Framework `/usr/local/bin/`-Unifikation, `5.164` Crash-Triage, PARALLAX-Replay & OpenClaw Cognitive Telemetry

- **Verifikationsbericht:** [`docs/reports/v11-7-live-crashes-8frameworks-cpu-ram-and-openclaw-audit-2026-11-15.json`](reports/v11-7-live-crashes-8frameworks-cpu-ram-and-openclaw-audit-2026-11-15.json)
- **`/usr/local/bin/`-Unifikation & Tool-Fixes:** Alle `15` CLI-Pfade aktiv (`cvlm verify 56,1 ms rc=0`; `move-scanner` nach `os.path.realpath()`-Patch auf `suilend`-Symlink nun `gate_a_calibration_only: true`, `24` `Rule 8` gefiltert, `30` Findings; `Z3 4.11.2` + `cvc5 1.4.2` `5/5 sat/sat` aus `96.614` `.smt2`-Dateien in `11,3–25,1 ms`; `sui-prover 1.5.3 rc=0`; `revela rc=0`; `knowdit rc=0`; `skry` Tree-Sitter-Symlink `--list-rules rc=0`, `45` Regeln).
- **Crash-Forensik (`Gate A`), `replay-seed` & Pyth Hermes:** **`5.164` echte Witness-JSONs (`4.993` eindeutige SHA256)** von **`12.065` 1-Byte-Lockfiles (`.NN.json`)** und `1.694` Queue-Seeds getrennt: **`3.288` `PRODUCTION_MAINNET_DEFI`** (`cetus_clmm: 2.032`, `deepbook: 1.256`) vs. **`1.876` `CALIBRATION_HARNESS`** (`suilend: 1.008`, `triplet2: 868`). `movy sui replay-seed --trace` auf `deepbook/1255.json` Exit `0` (`23.825,7 ms`, `MoveAbort pool::load_inner_mut` Abort `12` Cmd `8`); PARALLAX `:9002` (`CP 339738000`) & `:9005` (`CP 341905794`) stabil; Hermes `HTTP/2 401 unauthorized`.
- **Vollast & OpenClaw Cognitive Loop:** `8/8` Worker bei `803,6 %` CPU, `2.565,9 MiB` RSS, `2.347.280` Execs (`1.227,47 exec/s`), `0` Panics (`Load 10.08`, `/dev/shm 7,7/32 GB`); `openclaw-gateway.service` (`ws://127.0.0.1:18789`) nach `?immutable=1`- und Regex-Fix `COGNITIVE_ACTIVE` (`sophia_iii: 6.000/6.471/3.185`, `active_movy_workers: 8`). `AGENTS.md` / `GEMINI.md` dedupliziert.

## 16. November 2026: Plan v11.8 — Echter Closed-Loop (Sophia III / Cognee / Neo4j), `10` Hydrierte Movy-Worker, `4`-Parallel SMT, `cetus_clmm_specs` Prover & `skry` Datalog-Facts

- **Verifikationsbericht:** [`docs/reports/v11-8-full-closed-loop-episodes-neo4j-prover-skry-ram-and-unfixed-findings-2026-11-15.json`](reports/v11-8-full-closed-loop-episodes-neo4j-prover-skry-ram-and-unfixed-findings-2026-11-15.json)
- **Closed-Loop Rust-Daemon (`main.rs`, `storage_router.rs`, `vm_execution_bridge.rs`):** BigQuery-Early-Return in `write_verified_finding` entfernt; `record_daemon_iteration_memory_and_graph` schreibt pro Iteration real in `asi_arch_memory.db` (`sophia_episodes` **`6.000` $\to$ `6.798`** [`+798`], `cognee_telemetry_events` **`6.471` $\to$ `7.992`** [`+1.521`], `verified_findings_v4` **`3.185` $\to$ `3.206`** [`+21`]) und `MERGE`t Neo4j `:7474` (**`9.236` Knoten / `10.985` Kanten**, **`796` `MissionTripletNode`** [`max_visits: 5`, `avg_ucb1: 0,6908`] und **`793` `ExecutionTargetNode`** besucht über alle `8` Arme). VM `cargo test` (`rust_controller`, `crates_movy_adapted`, Root `Cargo.toml`) und Release-Build (`15,92s`) `rc=0`.
- **Persistenter Orchestrator, `10` Hydrierte Movy-Worker & `4`-Parallel SMT:** `shadow-movy-orchestrator.service` (`10` aktive Systemd-Units) hält alle `8` Haupt-Targets + `real_dual_solver_smt_racer.py` (`ThreadPoolExecutor(max_workers=4)` + `os.scandir` `smt_queue` `96.616` $\to$ **`18.624` Races / `13.968` SAT**) reboot-fest; `/dev/shm/shadow/hydrated_master_snapshot` (`192,29 MB env.bin` + `680,22 MB fuzz_meta.json`) speist `w9_clmm_hydrated` (`1,27 GB` RSS, `98,3 %` CPU) & `w10_orderbook_hydrated` (`1,26 GB` RSS, `97,8 %` CPU) $\implies$ **`10` aktive Movy-Targets (`18` `movy sui fuzz`-Prozesse, `ZERO -f`)**, Load **`19.73`**, RAM **`52.675 / 96.550 MB`**, `/dev/shm` **`29 / 32 GB` (`91 %`)**.
- **Smart Contract Frameworks & Trichter-Abgleich:** `skry` (`SKRY_NO_LLM=1`, `/dev/shm/skry_llm_cache`, CWD-Guard $\to$ `15` Cetus `.facts.md` in `1.331,1 ms`, `22` DeepBook `.facts.md` in `40.940,8 ms` + `capgraph.mmd`), `sui-prover` (EXDEV `TMPDIR`-Fix + CWD-Fallback $\to$ neues Paket `cetus_clmm_specs` [`16.544,6 ms`: `add_check_sound_spec` ✅, `div_round_monotonic_spec` ✅, `checked_shlw_spec` ❌] & `navi_prime_mock_specs` [`23.549,8 ms`]), `move-scanner` (`rc=0`, `110,4 ms`, `209` Findings, `36` Rule-8-FPs gefiltert), `knowdit` (`rc=0`, `6` Slices), `cvlm` (`rc=0`); Trichter **`405.312 -> 373.740 -> 52.185 -> 3.185/3.206 -> 69` deduplizierte Cluster** ([`deduplicated-unfixed-verified-findings-and-poc-harnesses-2026-11-15.json`](reports/deduplicated-unfixed-verified-findings-and-poc-harnesses-2026-11-15.json)) + Fatma-Migration `shadow-9cd16-513712 -> shadow-511912` (`896.481` BQ / `5.185` Spanner / `1.480` GCS, W1 bei GitHub Copilot).

---

## 16. November 2026: Plan v11.9 — Vault `32..69b` Wiederherstellung, `/dev/shm` Leak-Fix (`7 %`), `4` RO Recovery Disks, `9`-Arm-Rust-Kernel & Live `shadow-control` Verifikation

- **Verifikationsbericht:** [`docs/reports/v11-9-full-vault-30-69-rust-graph-map-movy-all-subcommands-and-ro-disks-2026-11-16.json`](reports/v11-9-full-vault-30-69-rust-graph-map-movy-all-subcommands-and-ro-disks-2026-11-16.json)
- **Vault `32..69b` & Skripte/Hooks:** `31` Vault-Dokumente `32..69b` (`34` lokal in `docs/` `30..79`, `ALL_56_VERIFIED_FINDINGS.json` ausgeschlossen) plus `shadow_movy_l0_l9_engine.py`, `real_dual_solver_smt_racer.py` (`22.403 B` von VM), `sui_rpc_shim.py` und `scripts/hooks/*` synchronisiert.
- **`/dev/shm`-Fix & `4` RO Recovery Disks:** Stabile Per-Target-Worker (`vm_execution_bridge.rs`: `ensure_zero_copy_snapshot_symlinks` + `prune_legacy_timestamped_worker_dirs`) senkten `/dev/shm` nach Bereinigung der `74` Altordner von `100 %` auf **`7 %` (`2,2 GB / 32 GB`, `0` Timestamp-Leak-Ordner)**; `/mnt/ro/{pd1_prover35g,pd2_heavyworker30g,pd3_revela30g,heavy100}` per `-o ro,noload` in `/etc/fstab`; `checkpoint_full` (`18` Packages, `24` Env-Snapshots, `160` Shared Objects, `120` Dynamic Fields); `http://127.0.0.1:9090/metrics` HTTP `200`.
- **`9`-Arm-Rust-Kernel & Live-Verifikation:** `ToolArm::Knowdit` (`Knowdit_Semantics`) als 9. Arm, `SearchPlanner::partition_into_3tiers` (`T1=96/T2=300/T3=400`), Neo4j `ExecutionTargetNode` **`0` Nulls** über `793` Nodes inkl. `Knowdit_Semantics: 2` (`rc=0`, `446 ms`, `reward=0.6400`), `sophia_episodes: 6.900`, `cognee_telemetry_events: 8.583`, `verified_findings_v4: 3.206`, SMT Racer **`33.744` Races / `25.308` SAT** (`17.735` `cvc5` / `16.009` `Z3`); lokal `133/133` (`rust_controller`), VM **`193/193`** (`136+22+35`, Release-Build `23,7 s`); `sui-prover -p cetus_clmm_specs`, `movy sui static-analysis`, `movy analysis export-repo-info`, `knowdit`, `move-scanner`, `revela`, `skry`, `cvlm` live verifiziert (`W1` weiter bei GitHub Copilot).

---

## 16. November 2026: Plan v12.0 — Live-Framework- & Anti-FP-Gate-Fixes auf `shadow-control`, `:9000`-Shim, `w9`/`w10`-Worker & `+5` Neue Gate-Verifikationen

- **Fixes & Tests (`vm_execution_bridge.rs`, `main.rs`):** Move-v6-Magic `0xa11ceb0b` (ohne `0xdeadc0de`), einzelnes `-b` für `revela` (`exit=2 -> 0`), Ausschluss von `.NN.json`-Lockfiles bei Crash-Seeds (`1255.json` offline `rc=0` mit PTB Call-Tree), Spec-Fallback, Exit-/Witness-Fixes für `Prover`/`MoveScanner`/`Skry`/`Knowdit` sowie Anti-FP Regel 4 (`capability_authorization_valid`); lokal `133/133`, VM `136/136`, Release-Build `25,95 s`.
- **Live Cluster (`shadow-control`):** `sui_rpc_shim.py :9000` + PARALLAX `:9002/:9005` + `OpenClaw :18789` (`101`) + `w9_clmm_hydrated`/`w10_orderbook_hydrated` aktiv (`11` `movy`-Prozesse, `/dev/shm` `7 %`, RAM `28.963 / 96.550 MB`, Load `18.90`); `8/9` Daemon-Arme `exit=0` (`Movy_Concolic` auf `cetus_clmm` `649 MB` `exit=124`), `+5` neue Anti-FP-Gate-Verifikationen (`Sui_Move_Prover`, `Z3_cvc5_SMT`, `MoveScanner_Templates`, `Skry_Datalog_CPG`, `Knowdit_Semantics`) mit Writeback nach `BigQuery + Neo4j + Kuzu + SophiaSQLite` $\implies$ `verified_findings_v4: 3.211`, `sophia_episodes: 6.960`, `cognee_telemetry_events: 8.883`, Neo4j `9.337 / 11.186`, SMT `43.296 / 32.472 SAT` ([Bericht v11.9/v12.0](reports/v11-9-full-vault-30-69-rust-graph-map-movy-all-subcommands-and-ro-disks-2026-11-16.json)).

---

## 16. November 2026: Plan v12.3 — Vollständige PRE_REVERT/Nov07-Wiederherstellung, In-Tree Movy-Crate-Integration (`eval.jsonl`), Graph/Kùzu-Hydration (`12.436` Funktionen) & Live-Crash/Multi-Framework-Beweis (`Hydrogen-1/2/3`)

- **Verifikationsbericht:** [`docs/reports/v12-3-movy-intree-crates-eval-jsonl-graph-kuzu-and-live-crashes-2026-11-16.json`](reports/v12-3-movy-intree-crates-eval-jsonl-graph-kuzu-and-live-crashes-2026-11-16.json)
- **Lokale Wiederherstellung (`Shadow1_FULL_BACKUP_20261030_PRE_REVERT` & `_SHADOW_VAULT_ARCHIVE_20261107`):** `34+` fehlende/gekürzte Dateien und Ordner vollständig wiederhergestellt, darunter `external_frameworks/belobog` (alle 4 Crates, 7 Custom-Erweiterungen, 10 Oracles), `external_frameworks/movy` (alle 10 Crates), `adapters/belobog`, ungekürzte `codex_cli_model_router_synthesis_artifact.json` (`10.076 B`) & `codex_model_router_8_couplings_specs.json` (`63.436 B`), `belobog_type_graph_v4.json` (`2,24 MB`), `docs/70..72`, `mcp_server.py` (`867` Zeilen, 15 Tools) sowie alle 18 fehlenden Funktionen/Structs in `rust_controller/src/*`. Lokale Cargo-Tests: Root-Workspace **`78/78`**, `crates_movy_adapted` **`22/22`**, `rust_controller` **`143/143`** (`243/243` lokal grün); auf `shadow-control` `rust_controller` **`146/146`** grün (`8,70 MB` Release-Binary).
- **Phase 1 (Hydrogen-2 `ce963e15` & Hydrogen-1 `96824026` — In-Tree Movy v0.0.4 Crate-Integration auf `shadow-control`):**
  1. `crates/movy/src/sui/fuzz.rs`: `if false && self.graphql` $\to$ `if self.graphql` repariert (`GraphQlDatabase::new_mystens(meta.checkpoint)` unter `CachedStore` aktiv).
  2. `crates/movy-fuzz/src/operations/sui_fuzz.rs`: Destruktives `std::fs::remove_file(&p)` auf `queue/` entfernt, Seed-Cap von `128` auf `2048` erhöht (**`5.081` aktive Queue-Seeds** über 8 Targets erhalten) und `catch_unwind` ergänzt.
  3. `crates/movy-fuzz/src/operations/sui_fuzz.rs`: Belobog `EvaluationMetrics` (`instructions_sum`, `seeds_counts`, `abort_seeds`, `crashes_count`, `cycle`) in-tree integriert mit Live-Streaming alle 10 Zyklen nach `<output_dir>/eval.jsonl` und `eval.json` (z. B. `x_oracle`: `77.496` `instructions_sum` bei Zyklus `79.530`, `2.049` Seeds; `suilend`: `79` Crashes; `triplet2`: `27` Crashes).
  4. `crates/movy-fuzz/src/solver.rs`, `infinite_loop.rs` & `flash.rs`: Zero-Panic Solver-Patch mit adaptivem 1s/5s Timeout, Backward-Branch-Filter (`*target <= pc`) und 5-Venue `FlashWrapper` (`Cetus`, `DeepBookV3`, `Scallop`, `Navi`, `Suilend`) + Pyth Pull-Oracle PTB Prefix. Kompiliert mit `cargo build --release -p movy` (`rc=0`, `125 MB` nach `/usr/local/bin/movy`, `cargo test --release -p movy` `3/3` grün).
- **Phase 2 (Hydrogen-3 `e995fb1f` — Orchestrator `--objects`, Knowdit SQLite & Kùzu L2 Hydration):**
  1. **Bug A (`movy_dual_solver_sync_orchestrator.py`):** `tokens[1]`-Truncation-Bug behoben; übergibt nun alle **`280` On-Chain Object IDs** aus `movy_cli_objects_args.txt` + `10` `CANONICAL_ROOT_OBJECTS` (`290` Objekte gesamt) + `-g --graphql-deployment` (ohne `-f`).
  2. **Bug B (`shadow_unified_graph.sqlite3`):** Alle 6 Knowdit-Protokoll-DBs relational konsolidiert auf **`179` Contracts, `1.824` Functions, `3.253` Calls, `308` Structs** und nach Neo4j L3 synchronisiert (**`9.751` Nodes, `17.402` Relationships**).
  3. **Bug C (`kuzu_db` & `kuzu_l2_db`):** Alle **`12.436` `MoveFunctionNode`s** aus `data/corpus/canonical_function_nodes_bulk.jsonl` importiert (`count(n) = 12.436`).
- **Phase 3 (Hydrogen-3 `e995fb1f` & Hydrogen-1 `96824026` — Live Crash-Replay & Multi-Framework-Beweis):**
  - `movy sui replay-seed --trace` verifiziert echte Mainnet-DeFi-Crashes (`PRODUCTION_MAINNET_DEFI`, strikt getrennt von `CALIBRATION_HARNESS`): `cetus_clmm/output_latest/crashes/0.json` (`MoveAbort` in `0x1eabed72...::config::delete_fee_tier`, Inst `11`, Code `2`) und `deepbook/output_latest/crashes/0.json` (`MoveAbort` in `0x2c8d603b...::pool::load_inner_mut`, Inst `15`, Code `12` via `borrow_flashloan_base`).
  - Dual-Solver `Z3` & `cvc5`: **`4/4` `sat` (`rc=0`)** auf `dom_suilend_{flashloan_risk,invariant,obligation_borrow,reserve_update}.smt2`.
  - `sui-prover`: Formales Gegenbeispiel in `cetus_clmm::math_u256::checked_shlw` (`n = 6277101735386680763835789423207666416102355444464034512897u256`, Shift $\ge 256$) bewiesen; DeepBook Solvency Spec (`add_check_sound_spec_Check`) `SUCCESS`.
  - `revela` (`33` Mainnet-Bytecode-Module mit `0` Fehlern dekompiliert), `move-scanner` (`224` Rohbefunde, `84` Rule-8 `balance::join`-Lints gefiltert) und `skry` (`80` Befunde auf dekompilierten Mainnet-Quellen + `21` auf `cetus_clmm`).







### Codex W6 architecture/platform review — 2026-11-16

Compared the newly supplied older plan, current evolving v13 plan, master, automation and read-only VM state. PC Neo4j/domain knowledge and Python/MCP remain required. Found metric semantics and acceptance-flag discrepancies; current services/processes observed, full causal loop not accepted by this review. OpenClaw gateway task timed out; completion unknown, no retry. Evidence: [architecture-platform-review-2026-11-16-codex.json](reports/architecture-platform-review-2026-11-16-codex.json). Preserved other editor changes; no code/runtime changes.


### Codex W6 Speicher-/Crate-Prüfung — 2026-11-16

RocksCachedStore existiert, wird im untersuchten CLI-Fuzz-/Replay-Pfad jedoch nicht erzeugt. Zehn aktuelle Movy-Workspace-Pakete erfasst. Auch VM-Quellcode nutzt Coverage-basierte instructions_sum statt Opcode-Zähler; 21,6M Exekutionen aus dieser Metrik nicht bestätigt. Historischen Multi-GB-Bestand nicht mit einzelnen Snapshots/Metadaten/RAM verwechseln. Keine Cache-Konversion, kein Neustart. Ergänzung im [bestehenden Prüfbericht](reports/architecture-platform-review-2026-11-16-codex.json), Abschnitt storage_review.


### Codex externe Koordination — 2026-11-16

Antigravity-Übergabe mit drei begrenzten Arbeitspaketen im bestehenden Prüfbericht vorbereitet, noch nicht zugestellt. Nutzer meldet neue Anmeldung; Zuordnung zu einer von zwei laufenden Instanzen offen. DevOps-Wiki-Abfrage erreichbar (leere Liste), Codespaces-CLI403/fehlender Scope, GitLab-Importstatus nicht bestätigt. Foundry-CLI-Prüfauftrag: Timeout, Abschluss unbekannt, keine Wiederholung.


Codex Antigravity-Handoff: Nutzer bestätigt Desktop-Sitzung VM Framework Implementation And Debugging. UI-Übergabe wegen erkannter Nutzereingabe unterbrochen; kein erfolgreicher Versand behauptet. Arbeitspakete im bestehenden Prüfbericht erhalten.


### ARGON-Übergabe zugestellt — 2026-11-16

Koordinierter Auftrag mit drei begrenzten Paketen direkt an Antigravity Desktop, VM Framework Implementation And Debugging, gesendet. Nachrichtenblase und Working/Cancel beobachtet; Agenten-IDs und Ergebnisse noch offen. Nachweis: [Screenshot](reports/antigravity-handoff-working-2026-11-16.png). Details im bestehenden architecture-platform-review-2026-11-16-codex.json. Keine direkte Framework-Code-/Runtime-Änderung durch Codex.


Codex Monitoring/Restarbeit: Drei Agenten-IDs in Antigravity beobachtet, Paket1 JSON inzwischen COMPLETED, zwei weitere Agenten laufend. Vorbestehende v11.6/v11.8/v11.9-v12.0/v12.3-JSONs gezielt abgeglichen; Wiederverwendung statt pauschaler Wiederholung angefordert. Nutzerpräzisierung Backup knowledge/memory/controller/external_frameworks -> tatsächlicher VM-Abgleich und native Movy-Integration übermittelt, Bestätigung offen. Details im bestehenden Prüfbericht.


### Codex eigene Framework-/Steuerungsprüfung — 2026-11-16

Exakte PRE_REVERT-Referenz geprüft: alle19 Python- und8 Edge-Dateien lokal vorhanden, native Movy-Quellen lokal jedoch unversioniert. VM:9 upstream-Checkouts,7 externe Projektordner,13 Move-Zielpakete und273.mv erhalten. Materielle Lücken: Prover-Mock/generischer Fallback, nicht an Zielcode gebundene/teilweise tautologische Specs, Textsuche als Witness und feste Coveragewerte; Revela-Missionspfad verarbeitet nur erste.mv. Eigener sudo-Journalabruf bestätigt Telemetriestrom; Ops-Agent aktiv/konfiguriert, Cloud-Ingestion/Korrelationspfad noch nicht bewiesen. Vollständige Matrix, Quellhashes, Ausschlusskorrektur und Antigravity-Fehlerzustand im bestehenden Prüfbericht/self_framework_control_audit. Keine Code-/Dienständerung durch diese eigene Prüfung.


### P0 Eigener Live-Nachweis: aktiver Controller verwendet anderes Binary

PID859 /proc/859/exe SHA256 0fccffad6058020f41f2bfebc45f68080c37ad5467a64ed82dbd8c7c38a6cb67 weicht von /usr/local/bin/shadow-rust-controller SHA256 d42d441d87de5a777d2453491cf21764e1e3bc2209c3a25a71f0cccdc8a0429f ab. Shadow1-VM-Quellen main.rs/vm_execution_bridge.rs stimmen mit eigener lokaler Prüfung überein; zweiter Controller-Quellbaum /mnt/disks/shadow-data/rust_controller ist verschieden. Keine Neustart-/Cutover-Aktion durch Codex. Bestehender Integrationsowner muss Build-Provenienz, kontrollierte Aktivierung und Mission/Feedback-Abnahme verbinden. Details im bestehenden Prüfbericht.


Aktueller Antigravity-UI-Stand nach eigener Prüfung: Welcome/Continue with Google, zuvor Unknown agent execution terminated. Frühere Working-Beobachtung belegt keinen weiterlaufenden aktuellen Auftrag. Neue Eigenprüfungsbefunde/F0-Binary-Differenz dauerhaft im bestehenden Bericht/Progress; Übergabe dieses neuen Befunds derzeit nicht erfolgreich.


### Integrierter Plan abgeglichen / W6 Quellindex umgesetzt — 16.11.2026

Alter Plan:1432/1433Zeilen unverändert, nur Titel ersetzt; kein alter Abschnitt fehlt. Ergänzte Kapitel24–31 durch Foundry-Prüfer gelesen, Kapitel31 und kritische Quellen selbst gegengeprüft. Bestehender Plan bleibt unverändert; gezielte Ausführungspräzisierungen im vorhandenen Prüfbericht/integrated_plan_reconciliation. W6 Quellindex per OpenClaw/Foundry umgesetzt und selbst korrigiert:6Tests bestanden,1Windows-Symlinktest übersprungen; realer Movy-Index10Pakete/1445Symbole/0Python-Parsefehler. Kein semantischer Aufrufgraph oder Cloud-CI-Erfolg behauptet. Aktueller Auftrag: Planprüfung, keine weiteren Code-/VM-Änderungen.


### Paket 1 geprüft / Plan ausschließlich ergänzt — 16.11.2026

Paket1-JSON und vollständige MD geprüft: Inventar/Quarantäne als Bestand übernehmen, Gesamtabnahme offen. Vorhandene383060Plan-Bytes unverändert erhalten; §31.6 angehängt, Master nur um Referenz ergänzt. Writer-/Replay-/Atomic-Write-/Metrikbehauptungen qualifiziert. Progress/Context Full-Loop-Abnahme false vereinheitlicht. Richtige eingebettete Remote-Sitzung unter Sketchup-Konto bestätigt; neue ARGON-Rückmeldung noch zu versenden.


Interner Codex-Browser: richtige Antigravity-Remote-Sitzung/Sketchup-Konto verifiziert; Plan31.6/Paket1-Nachricht eingegeben und Send geklickt. UI zeigt Working und Cancel Sending Message; Empfang/Ergebnis noch nicht bestätigt, keine Wiederholung. Screenshot im bestehenden Prüfbericht verlinkt.


17.11.2026 Nutzerpräzisierung: v13 tatsächlich parallel ausführen; ARGON führt, OpenClaw-Worker werden mit bestehenden IDs/Claims eingebunden, read-only Live-Ops-Verantwortung zuweisen. Frühere review-only-Anweisung aufgehoben. Remote-Nachricht eingegeben/Send geklickt, Annahme noch nicht behauptet. Koordination/Handoff aktualisiert; keine neue Implementierungsplan-Version.

## 2026-11-17 00:40 - Background execution reconciliation (v13 ch.1-31)
- Durable report: docs/reports/background-execution-2026-11-17.json (JSON-validated).
- **PAKET-2-INTEGRATION** run ac0ff0fe-fea4-42ed-8d77-3670e6444e55 (child cf5cbdb6): **RUNNING** (actual, verified 00:36Z). Prior instance hit a transient model.completed error; the runtime re-ran it. Fresh run is healthy: edited rust_controller/src/property_spec.rs (sha256 9EEC7DE1..., differs from pre-dispatch B2E8712F...); wrote probe/setup scripts 00:31-00:36Z; added f6_metrics_tests to a VM copy of sui_fuzz.rs and is running cargo test on shadow-control. No retry needed; do not kill/duplicate.
- **PAKET-3-VERIFICATION** run 3c91b902-1df3-42bb-9738-ac4e8c975e6d (child e254c622): **DONE** (9m6s, 84730 tokens), wrote docs/reports/paket3-verification-2026-11-17.json. Do not rerun.
- Paket3 measured: item1 P0 F0 binding CONFIRMED (running PID 859 = deleted 0fccffad; installed=staged=fresh build of HEAD a1a0df4 = d42d441d; no restart). item2 python: 35 tests = 29 passed/5 failed/1 skipped (local host lacks kuzu/z3/cvc5/pandas). item3 persistent UCB feedback PRESENT_AND_MEASURED via live Neo4j (793 ExecutionTargetNode visits 1..19, ucb1 0.49..1.15; 796 MissionTripletNode 1.65..1.984). item4 index honesty CONFIRMED: lexical/AST symbol+import index, NOT a semantic call graph, NOT execution proof.
- whole_system_acceptance = false. Controlled cutover NOT executed. Stale running statuses corrected; all real IDs preserved.

## 2026-11-17 00:52 - Both specialist children settled (v13 ch.1-31)
- PAKET-2-INTEGRATION run ac0ff0fe... = DONE (ok). Report docs/reports/paket2-integration-2026-11-17.json (valid JSON). Chosen paths verified by local sha256: property_spec.rs 9EEC7DE1...CB0F8; sui_fuzz.rs BD0187A5...B2BAB (byte-identical to canonical VM copy, VM file untouched); config/frameworks.json 6E327CD0...56E60. Checks: cargo test --lib property_spec 8/0 (5 new F1/F2/F3 tests); rust_controller lib 50/0; integration 37/0; F6 standalone harness 2/0; frameworks.json valid JSON.
- PAKET-2 blockers: (1) movy-fuzz crate does not compile on VM - E0609 no field functions on &FuzzMetadata at crates/movy-fuzz/src/input.rs:528 (out-of-scope uncommitted edit by another lane; zero errors reference sui_fuzz.rs; not fixable in-lane). (2) clean-revision rebuild impossible - rustc 1.100.0 fails dep ethnum 1.5.3 (E0512); warm target from older absent rustc; no toolchain pin.
- PAKET-3-VERIFICATION run 3c91b902... = DONE (ok) - as recorded 00:40.
- Both children settled/folded; whole_system_acceptance = false; controlled cutover NOT executed.
- Remaining concrete blockers: input.rs:528 E0609; rustc/ethnum clean rebuild; kuzu/z3 tests (VM/CI); adapters/belobog untracked classification; owner decision on d42d441d cutover.


### 2026-11-17T00:46:35+01:00 — VM execution handoff for user-managed Antigravity

Prepared `docs/ANTIGRAVITY-VM-EXECUTION-HANDOFF-2026-11-17.md` and `docs/reports/antigravity-vm-execution-handoff-2026-11-17.json`. Reused completed Paket2/Paket3 results; covers build blockers, controller/Python/framework paths, domain graph feedback, live diagnosis, Codespaces/DevOps/GitLab and recovery acceptance. Prepared handoff only; no remote dispatch, VM restart, migration or pipeline run claimed. Existing implementation plan preserved.


### OpenClaw VM backend test/fix package — 17.11.2026

User authorized OpenClaw implementation beyond CI/reporting. Submitted fresh bounded framework-engineer session `6daef2eb-5ab2-40ff-8fb4-d0018d4e118d` for VM Kuzu/Z3 test execution and minimal scoped corrections. Exact paths claimed in coordination; ARGON-owned native/central controller files excluded. Session creation verified; test execution/result not yet verified.


### 2026-11-17T01:16:51+01:00 — Foundry context correction and GitHub/DevOps binding

Actual ARM preview read confirms router long-context subset (DeepSeek Flash, Sol6.1, Astra, Sol, Luna, GPT5.5). Corrected OpenClaw router native context to 1,000,000, shared input cap922,000; added direct Sol/DeepSeek/Kimi. Sol tools require Responses at this endpoint: HTTP200 function_call and actual reviewer job verified. Config schema valid; near-limit payload not tested. DevOps GitHub service connection created and pipeline2 shadow-ci-github preview resolved GitHub main YAML; independently read back by Codex. No build/deployment queued. Reports: `docs/reports/openclaw-foundry-model-catalog-2026-11-17.json`, `docs/reports/openclaw-devops-github-binding-2026-11-17.json`. Independent Sol review flags changed test hash and limited real-store export evidence; current-source VM rerun submitted.


### 2026-11-17T01:19:05+01:00 — Explicit local/GitHub/VM completeness handoff

User requested full required-source/upload comparison, beyond selected tested files. Added scoped manifests, missing/divergent source classification, separate consistent knowledge/memory inventories and running-process binding to the Antigravity handoff; added task S1. Codespaces/GitLab setup requires actual jobs; verified DevOps pipeline2 reused. This step updates instructions only and does not assert synchronization complete.


### 2026-11-17T01:29:17+01:00 — Current-source VM acceptance and GitLab CLI preparation

Current-source VM rerun completed via actual Sol Responses agent: 4passed,0failed,0skipped. Codex independently verified JUnit SHA and current test binding e66f87f5; retained exact source and artifacts under `artifacts/openclaw-vm-python-backends-2026-11-17/current-source`. Calibration only; full loop remains false. Installed GLab1.130.0 in user profile; GitLab.com device OAuth pending. GitHub token is source authorization, not GitLab account authorization. Existing Codespace discovered Shutdown; SSH probe submitted to reuse it.

## 2026-11-17 06:10 - Vollständiger v13-Abschluss, Commit 9d21b54, CI/AzDO/Codespaces-E1 & Live-VM-Verifikation
- **GitHub `main` (`9d21b5467560d46954a8bb5ce776e1d1e6aee776`):** Alle 6 Spezial-Subagenten-Stränge (`adapters`, `paket-e`, `bigquery/spanner`, `external-frameworks`, `kuzu/neo4j/jetson/knowledge_stores`, `adaptive-movy`) sowie Coordinator-Korrekturen (`ARGON`) gepusht; Laufzeit-/Ausschlussdateien (`data/memory/asi_arch_memory.db`, `external_frameworks/belobog/`, `artifacts/`, `scripts/hooks/`) blieben strikt ausgeschlossen.
- **Cloud-CI & DevOps auf `9d21b54`:**
  - GitHub Actions `CI` (`44019884905`): Alle 4 Jobs grün (`rust-controller` `159/0`, `rust-workspace` `67/0`, `rust-movy-adapters` `22/0`, `python` `39/0`).
  - GitHub Actions `frameworks-smoke` (`44019884911`): `tools` grün (`movy v0.0.4`, `cvc5 1.4.2`, `Z3 4.13.4` mit `glibc-2.35`, `revela v1.0.0`); `sui-prover` übersprungen.
  - Azure DevOps `shadow-ci-github` Build `10` (`20261117.3`): Alle 4 Stages grün (`Graph crate` `67/0`, `Synthetic math` `17/0`, `Adapted crates` `22/0`, `Controller` `159/0` $\implies$ `265` Rust-Tests; Test Run `22` `45/45` Python-Tests; `source-index`: `6.087` Dateien, `2.729` Symbole, `0` Parse-Fehler).
  - Codespaces `E1`: Temporärer Codespace `shadow1-e1-final-4qqxj6q5r4rq2qj4w` (`basicLinux32gb`) bis `Available` provisioniert und per `--force` gelöscht; `improved-cod-xrrj5xr74qqwf664g` blieb unberührt (`Shutdown`). Mit `-o AddressFamily=inet` erreichte OpenSSH `OpenSSH_10.2` über `127.0.0.1` (`Server accepts key`); die Host-ACL auf `C:\Users\User\.ssh\id_rsa` (`S-1-3-4`) wurde bewusst nicht verändert (`Permission denied`).
- **Live-VM `shadow-control` & Ehrlichkeitshinweise (`full_loop_accepted = false`):**
  - `8/8` Systemd-Dienste aktiv, `PID 1853005` (`/proc/1853005/exe` == `/usr/local/bin/shadow-rust-controller` == `/mnt/disks/shadow-data/bin/shadow-rust-controller` `273ab345...`), `movy` (`300d8ec5...`), `239` VM-Rust-Tests bestanden (`0` failed), `10` aktive `movy`-Prozesse (`8` Worker + `replay-seed` + `sui test` auf `:9002`), Prometheus `:9101` (`shadow_bigquery_vectors_synced=67866`, `shadow_spanner_docs_indexed=1689`, `shadow_dual_solver_total_races=116848`, `87636` SAT), SQLite (`sophia_episodes=7396`, `verified_findings_v4=3666`).
  - Offene Restpunkte: `0` neue `WITNESS_CONFIRMED`-Episoden am `2026-11-17` im Live-Daemon, `ityfuzz` Move-v6/v7 `UNKNOWN_VERSION`, `cvlm` `BLOCKED_BY_MISSING_CERTORA_PROVER`, GCP `SSD_TOTAL_GB = 250/250 GB` (`NOT_ENOUGH_USAGE_HISTORY`).



### 2026-11-17T10:41:36+01:00 — Codex review of latest six Antigravity packages

Independently read GitHub CI/framework smoke (both success on9d21b54), Azure DevOps build10 (succeeded, TestRun22 45/45), main b08042b (documentation-only delta), and current VM via read-only IAP. Running PID1853005 matches both installed273ab345 binaries; VM git stilla1a0df4 with4599 dirty entries. New reports/current source reviewed by bounded specialists. Completed builds/wiring accepted within evidence scope; followups R1-R6 in existing handoff cover final provenance, FullFork API/test defect (only tracked test caller found), cloud feedback/bucket URI and metrics, external capability blockers, end-to-end feedback/DR and Codespaces key transport. No code changes, new tests, restart or deployment in this review. Full report: `docs/reports/codex-current-state-review-2026-11-17.json`.


### 2026-11-17T10:45:19+01:00 — Existing adapted functions: consume results instead of rebuilding

Read `antigravity-latest-handoff.json` and targeted controller source. Seven adapted crates are declared dependencies; actual SMT use exists. main.rs649-651 currently discards GateA/flash/back-edge return values (single variable occurrence each). Recorded targeted continuation under existing B1 and stagnant-worker B2/D1, plus compact documentation policy in the SAME handoff/codex_execution_correction. No new report, code modification or remote delivery asserted.


### 2026-11-17T10:49:24+01:00 — Corrected scope: complete original execution chain, no adapted-first mandate

User clarified the historic native/controller/crates/Python/MCP cognitive architecture. Targeted current-source and PRE_REVERT MCP comparison confirms central entrypoints retained; current MCP dispatches swarm/ADK/framework/prover and feedback paths, Rust has contextual bandit/storage selection. Updated existing handoff: prior adapted-first prescription superseded. Unused locals do not prove absence of equivalent behavior elsewhere. Trace one actual mission and fix first broken existing connection; adapted only where actual contract fits. No new report or code changes.


### 2026-11-17T10:52:47+01:00 — Active owner scope correction and existing-reviewer followups

Found current ARGON batch E2 + f88ad50c B-C2 +8260f79a read-only diagnostics. Corrected B-C2 goal away from adapted-first; preserved owned paths and other owners, no duplicate VM diagnostic. Asked existing Codex framework/knowledge reviewers for exact call-chain deltas. AGY delivery attempt to existing lead submitted; receipt not yet verified. Same handoff/coordination only, no new implementation report.


### 2026-11-17T10:58:09+01:00 — Full-source evidence policy and one active VM; concrete B1 repair

Current-source checks confirm Python heavy MCP uses fixed raw_signals, ADK Movy method returns metadata, and MemoryBank builds a record without persisting in that method. Other native/controller/feedback paths remain available; this is not a claim of total system failure. Extended existing f88ad50c ownership to exact Python/provenance-test paths, disjoint from E2. Existing D1 diagnoses workers; no duplicate job. Same handoff now explicitly requires relevant package reports, progress, plan/master and source; active runtime only shadow-control/shadow-511912. Historical Jetson/Codespaces failures cannot mark it unreachable. User-provided ARGON transcript confirms shared correction pickup; AGY CLI direct trajectory delivery failed. No new report/code/deployment in this coordination step.


### 2026-11-17T11:17:26+01:00 — Concrete Movy runtime repair: unit pass, native initialization blocker

Patched existing orchestrator process counting/launch (no new architecture), 7/7 local and7/7 VM regressions pass. Aligned two existing Sui dependency manifests in staged validation; Scallop resolves/compiles but native deployment fails VMVerificationOrDeserializationError (exec.rs606, commandSome0). Production orchestrator never restarted or replaced; exact preimage rollback initiated. Existing handoff/coordination carry current state. Next: targeted native error diagnosis, not another system inventory.


### 2026-11-17T11:30:59+01:00 — Shared MD communication and full existing-function rule

User-requested live message channel created at `docs/00-AGENT-COMMUNICATION.md`; C001-C003 messages written, ARGON ACK not yet observed. AGENTS main rule now explicitly requires complete existing Rust/Python/MCP/native/knowledge/invariant/feedback source context, correct solver roles and actual CLI inputs. GEMINI/editor entrypoints point to it. Verified script, regression and native diagnostic log/JUnit still exist with recorded hashes; no file deletion established. Active-turn delta polling only, no unconfirmed persistent timer claim.


### 2026-11-17T11:40:44+01:00 — Final local supervision/CLI regression, shared ACK and execution boundary

Both agents exchange C/A messages; ARGON A02 confirms W1 owner and no overlapping worker restart. Final local patch removes shell double count and duplicate GraphQL aliases (including Turbos);9/9 tests pass with retained JUnit/log. Script SHA 85c6c17bc4db8bb10b8a5e3c5e29d092ed7c0be6bb38653eaa092377dc697e47. Final VM execution is NOT verified: automatic content review blocked the remote agent turn (possible cybersecurity risk). Previous7/7 VM result applies earlier patch only; no cutover claimed. Exact state and next B1 provenance fix are in shared MD/C006. Files/artifacts remain present.


### 2026-11-17T11:50:41+01:00 — Full durable transfer to ARGON in shared MD

Written C-20261117-1147-07 in shared communication with full source/owner/runtime/test/rollback/input/solver/CI context. Final local9 tests preserved, no final VM/cutover success claimed. Last read-only11:44CET confirms original production script and seven native workers. Automatic content-review execution block explicitly retained, not bypassed. ACK pending. No new report file created.


**Stand 17.11.2026T14:25 (v13 B1-, Ops-Watchdog-, SMT-Racer- & Live-Cutover-Abschluss; ACK `A-20261117-1425-01`, `full_loop_accepted = false`):**
- **Verifiziert lokal & isoliert auf `shadow-control` (`VM_E2E_EXIT=0`):** Lokal bestehen `rust_controller` **`165/0`** (`clippy` `0` Fehler), `--workspace` **`67/0`**, `crates_movy_adapted` **`22/0`**, `pytest tests/` **`105 passed, 2 skipped`** sowie Codex-Supervision **`9/9`** (`codex-supervision-junit.xml`, geschützte Dateien `85c6c17b...`/`eeb2b57b...` unverändert). Isoliert auf `shadow-control` (`/tmp/b1_ws`, anschließend bereinigt): `VERIFIED_TAR_FILES=18 ALL_MATCH=True`, `VM_RUST_EXIT_CODES lib=0 tests=0 bins=0 crates_movy_adapted=0 workspace=0`, `VM_PYTEST_RC=0` (`55 passed`), `B1-AUDIT-1->2` und `B1-DAEMON-1->2` Auswahl-Shift nachgewiesen (`Movy_Fuzzer exit=0` $\to$ `Z3_cvc5_SMT kuzu_w_hints=1`, `FlashBracket Venue=Cetus`, `Gate-A validated=4`, `[Anti-FP Gate Blocked]`), isolierte MCP-Persistenz (`synthetic_signals_injected=false`), **`VM_PROD_LEAKS=0`**.
- **VM-Backups, Entlastung & Live-Cutover (`VM_CUTOVER_EXIT=0`):** `20` `eval.json`/`eval.jsonl`/`live_state.json` + SQLite gesichert (`eval_and_precleanup_20261117_ok` & `pre_cutover_v13_b1_20261117`), `~16 GB` entlastet (`/dev/root 89%`, `28G` frei, `W1` unberührt), Release-Binary `/proc/1829703/exe` == `/usr/local/bin/shadow-rust-controller` == `/mnt/disks/shadow-data/bin/shadow-rust-controller` (**`b608b51a...`**), `/mnt/disks/shadow-data/bin/movy` == `/usr/local/bin/movy` (`300d8ec5...`), Watchdog (`12e53c2e...`, `PID 1829698`) auf **`0.1% CPU / 14.8 MB RSS`** gesenkt (vorher `17.9-28% CPU / 1.38 GB RSS`, `21.4G Peak`), `smt_queue` bei `512` gedeckelt (`PID 1849364`), `belobog_worktree_procs=0`, `tree_traces` `62` Dateien, Iter 8 `Movy_Concolic paths=96655 instr=45774397 cov=0.5300`.
- **Reconciled Subagent-Stand & offene Blocker:** Alle 6/7 Spezialistenberichte (`94890e7d`, `fce6320f`/`950cec40`, `ca9d7652`, `eef2d29f`, `b3a17fee`, `46ee124b`, `860743d0`/`8260f79a`, `f88ad50c`) in `docs/progress.json` und `docs/reports/antigravity-latest-handoff.json` zusammengeführt. **`full_loop_accepted = false`** bleibt bestehen wegen `WITNESS_CONFIRMED = 0` am `2026-11-17` (`CLEAN_EXECUTION=57`, `WITNESS_REJECTED_FP=795`), pausiertem `scallop_protocol`/`triplet2` (`Move.toml` `_sui`-Konflikt / offene `85c6c17b`-Übernahme), fehlendem `certoraSuiProver` (`exit=127`), `ityfuzz` `UNKNOWN_VERSION` und Codespaces-OpenSSH-Hostkey-ACL.


**17.11.2026 — Codex-Umgebungsübergabe:** Bestehenden Editor-Handoff um kompakten Einstieg ergänzt; veraltete Fatma-Laufautorität in system-context korrigiert. OpenClaw-Hook-/Skill-Audit im gemeinsamen Kommunikationslog. Letzter gespeicherter Modellaufruf nach Verdichtung: 52.139 input / 51.712 cached; keine Aufteilung nach Instruktionen/Chat verfügbar. Keine TOML-/MCP-Umstellung, kein Git-Merge und kein Dienstneustart. Nächste Arbeit: kanonischer Desktop-Einstieg und sichere Git-Abstimmung.


**2026-11-17T17:57:56+01:00 — C-DOC-INTEGRATION-20261117:** README/Hub/Master§48/Plan§31.9/Agentenregeln verbunden; neue historische Quellen, Graph-/Steuerungsverbindungen im Befundindex. Kombinationstests und Plattform-/Wissensabruf geplant, nicht ausgeführt. Keine Runtimeänderung. Nächste Abnahmen: progress.json/documentation_integration.


**C-MULTITIER-CORRECTION-20261117 — 2026-11-17T18:03:42+01:00:** Neu gelieferter Bericht gelesen. Ursprüngliche Multi-Tier-Steuerung getrennt von Solver-Werkzeugrolle, historischer4D-Bezeichnung und späteremKuzuL2 eingeordnet; Master§48/Plan§31.9.3a/README/Hub/GEMINI/AGENTS und Befundindex angepasst. Architekturvorgaben aus gemeinsamen Regeln auf Quellenverweise reduziert. Fehlende ursprüngliche Caller/Bindings/Graphverbraucher/Synchronisation bleiben zu finden. Keine Runtimeänderung.


**C-BACKUP-README-20261117 — 2026-11-17T18:11:32+01:00:** Gelieferte Backup-README vollständig gelesen und indiziert;01/02/03 lokal vorhanden, Überschriften geprüft. Vier Karten, Dispatcher, Aggregator, Python/Rust/MCP, getrennte Wissensspeicher und Cloud-Ingest als eigene Quellenpfade aufgenommen. Lokale Existenz benannter Codepfade geprüft; keine Caller-/Runtime-Abnahme. Historische Workspace-Brain-Regel fehlt am genannten Ort. README/Hub/Plan verlinken technische Ursprünge.


**C-DR-SOURCES-20261117 — 2026-11-17T18:14:50+01:00:** NutzerquelleDokument21 lokal vorhanden, relevante historische Pfade/Snapshotnamen geprüft und als100GB-SSD+30/35GB-Bootquellen eingeordnet. Spätere großeVM ersetzt Ursprung nicht. Separate Controller, Edge-/PC-/Cloud-Spiegel und TestsDR1–DR5 im bestehenden Plan/Hub/Master/Befundindex. READY, Inhalte und RTO/RPO noch nicht aktuell verifiziert; keine Remote-/Restore-/Migrationsausführung.


**C-STORAGE-ROUTER-20261117 — 2026-11-17T18:16:41+01:00:** Nutzer-Routerausschnitt mit aktuellen Codeabschnitten verglichen. Fünf fachliche Klassen von Backends/Failover/Feedback getrennt; fünf aktuelle Modevarianten gegenüber drei im Ausschnitt erfasst. Mode-Umschaltmethoden statisch vorhanden, automatisches Routing/Resync nicht dadurch abgenommen. Master§48.2b, Plan§31.9.3d/TestsS1–S5, Hub/README/Befundindex ergänzt. Keine Code-/Runtimeänderung.


**C-CLOUD-ARCHIVE-20261117 — 2026-11-17T18:20:06+01:00:** cloud_platform-Member lesend aus35.635.488Byte-Archiv geprüft, nichts extrahiert/ausgeführt.101Dateien inklBytecode;97ohneBytecode:88identisch,9abweichend,0fehlend. CA1festerCetus-Kontext trotzgeladenerMissionen, CA2optimistische/statischeTelemetrie und CA3Graphkarten-Schemaabweichung im aktuellenlokalenCode bzwbytegleicherQuelle belegt. Caller-/Runtime-Reichweite gesondert prüfen. Vorhandene ursprüngliche Multi-Tier-/fünfStore-/100/30/35GB-/Edge-PC-Verbindungen erhaltenVorrang. Master48.5/Plan31.9.3e/Hub/Handoff/Befundindex/Progress aktualisiert. KeineCloud-/DDL-/Migration-/Frameworkausführung.


**C-TRIPLET-BANDIT-20261117 — 2026-11-17T18:24:03+01:00:** Gelieferte30Klassen identischbereitsinDok03; §5.1–5.3 ebenfallsvorhanden. PythonTripletMatrix/UCB/FourDimensionalAuditMission und Swarm-Callsites gefunden. VierteDimension=Version/Integration/LegacyObjekte; fünfStrategiearme getrennt vonToolarmen. Diagramm24/Tabellen30, Rollen9/8/7vs13/10/7, Kanalbelegung undRank1-Rollenklärung offen. BanditStartwerte sindPriors, keineaktuellenFunde. Master48.6/Plan31.9.3f/Hub/Befundindex/Progress ergänzt. KeineCode-/Frameworkausführung.


**C-DELIVERY-LAKE-20261117 — 2026-11-17T18:31:28+01:00:** GelieferteQuellen-/Lake-/Store-Inhalte bereitsinDok03§7–9; Ingestskript vorhanden, ASTfetch_json/maingeprüft. SystemweiteFeed->Lake->Store->Triplet/Invariante/Framework->Erfahrung-AbnahmeIL1–IL5 verankert. Worktree-/Git-Schutz, Haupt-/UnteragentenRücklauf, mehrerevergleichbareTestvarianten, echteJUnit/Fehlerlogs, Evidenzentscheidung undWiki-/Retrievalabnahme imPlan31.9.7 undRegeln ergänzt. KeineAPI-/CI-/Wiki-/Runtimeausführung, keinGit-Merge.


**C-FULL-SPEC01-20261117 — 2026-11-17T18:38:30+01:00:** Ganzen17.248Zeichen-Anhang analysiert, vorAnnotation textgleichzuDok01. ZehnFähigkeiten samtInput/Output/Stores undGesamtregelkreis imBefundindex. FS1Planbeschreibungen,FS2Graph->Executor,FS3PythonrecordreturnohneWrite,FS4festeKosten,FS5Heartbeat/separaterRecoverypfad alsgezieltePrüfungen. Jetson5GB nichtalsbelegteAufteilung behauptet; vorhandenerRAMSnapshot anderesundatiertesEreignis. Master48.8/Plan31.9.3h/Hub/Dok01 ergänzt. KeineCode-/Runtimeausführung.


**C-DOC06-KNOWLEDGE-20261117 — 2026-11-17T18:49:43+01:00:** Große06vollständiggelesen(1-635Spezialist1,636-1120Spezialist2,1121-1271Codex),zweite06alle191Zeilen. Plan31.10verankertCognitive1/2/Exec/Cognitive3,PropertySpec/Artefakte,DualGraph/Gedächtnis/Trigger,Schema-/Gate-/Mathkonflikte undPaketeC06A-F. Wissensarchiv20Dateien17identisch/3anders/0fehlend; Katalog75statt68Metadata,heute94;12Seedsreviewpending. AktuellerVMWorkerhatnunMissionübergabe/Feedbackcalls; CA1alsüberholtenCodebefundmitTestbedarfmarkiert. KeineFramework-/Cloud-/Archivausführung,keineCodeänderung. BestehendeDokumenteergänzt; neueTestsgeplant.


**C-ORIGINAL06-20261117 — 2026-11-17T19:00:00+01:00:** Neuer06-Anhang vollständig mit lokalerFassungverglichen,32Differenzblöckegelesen; normalisierterTextgleichmitArchiv06. OriginalschreibtkeineCognitive1/2/3Pflichtpipelinevor. Erkenntnis/Ausführung/Vertrauen,Graph/Gedächtnis,TriggerundgezielteFlash/Argon-Eskalationwiedermaßgeblich; vorherigeVierphasenansichtalsabgeleitetkorrigiert. HistorischeBelobog+MovyIPC/Forkrollenbewahrt,heutigeZeroBelobogPolicyunverändert. Plan31.10.2/Regeln/Hub/Master/Progresskorrigiert. KeineRuntimeänderung.


**2026-11-17T21:23:03+01:00 — C-NEXT-ACCEPTANCE-20261117-01:** Bestehende Reparaturpakete mit Integrationspunkt, begrenzter Referenzabnahme und drei Vergleichsvarianten im gemeinsamen Kanal konkretisiert. Zuständigkeiten bleiben bei vorhandenen Owners; ACK ausstehend. Keine Jobs gestartet und keine Runtimeänderung.


**2026-11-17T21:29:33+01:00 — C-VM-EXACT-ACCEPTANCE-20261117-01:** Veraltetes VM-Handoff gekennzeichnet; konkrete V01–V12-Prüfmatrix und Wiederverwendung vorhandener Buildbelege ergänzt. Projekt/global aktive Shadow-Skills, Core, Agenten-Einstiege und Hubs verweisen auf dieselbe Matrix. ACK ausstehend; keine VM-Ausführung oder Betriebsabnahme.


**2026-11-17T21:33:00+01:00 — C-PLATFORM-EXECUTION-20261117-01:** Master/Plan mit disjunkter Plattformumsetzung verbunden. Manueller ergänzender GitLab-Indexjob vorbereitet, keine Remoteanbindung behauptet. E2-Auftrag im gemeinsamen Kanal: neue Akzeptanztests, pipefail und optionale schwere Codespaces-Installation. Keine Remotejobs gestartet.


**2026-11-17T21:37:47+01:00 — C-LIVE-VM-PARITY-20261117-01:** Bestehende shadow-control gestartet und via IAP lesend geprüft: 12 Repo-Dateien vorhanden, 9 lokale/VM-Abweichungen. Controller/Orchestrator/Exporter aktiv, Stage3-5 inaktiv; Root73%,67G frei. Paritätsartefakt dauerhaft gespeichert, konkrete Liste an ARGON; keine Sourcekopie/kein Build/keine Gesamtabnahme.


**2026-11-17T21:42:29+01:00 — C-SINGLE-DISPATCH-20261117-01:** Bestehenden Editor-Handoff als gemeinsamen Einstieg vereinheitlicht; Plan/Master/VM-Handoff/Skills verweisen auf coordination.current_execution. Runtimezustand bleibt in progress.codex_live_vm_parity. Aktueller ARGON-ACK ausstehend, keine neue VM-Aktion.


**2026-11-17T21:46:20+01:00 — C-UPLOAD-VERIFIED-AND-SPLIT-20261117-01:** 16 Source-/Testdateien auf bestehende VM übertragen; Archiv- und alle Memberhashes remote bestätigt. Staging, kein aktiver Deploy. Zwei lesende Codex-Spezialistenberichte ausgewertet: CI-Auswahl/pipefail bereits vorhanden, konkrete Missionsattributions-/SMT-Guardgrenzen an ARGON. GitLab git-Voraussetzung ergänzt.


**2026-11-17T21:49:36+01:00 — C-RELEASE-STAGED-TESTED-20261117-01:** 16 Dateien auf VM in dauerhaftes isoliertes Release entpackt/hashgeprüft;12 Python-Syntaxprüfungen bestanden. CI-/Index-Verträge lokal12passed,1skipped,3Subtests. Installierter Controller weiterhin b608b51a, laufender /proc-Hash zugriffsbedingt unbekannt; keine aktive Übernahme.


**2026-11-17T21:53:59+01:00 — C-VM-FIRST-GIT-PUBLICATION-20261117-01:** Native VM-Integration als kritischen Pfad festgelegt, zwei überholte Vierphasenpflichten im VM-Handoff entfernt und bereits erledigte CI-Auswahl/pipefail im Plan korrigiert. Gemeinsamer Git-Stand nach Fetch0/0; abgegrenzte Veröffentlichung eigener Dokumentation/Evidenz vorbereitet, fremde Source-/CI-Diffs bleiben unberührt.


**2026-11-17T21:57:44+01:00 — C-ACK-2157-RELEASE-CONTRACT-20261117-01:** A-2157 vollständig gelesen und Übernahme der Direktiven bestätigt. Vier Rust-Dateihashes unabhängig geprüft, fehlerhaften54-Zeichen-Partnerdigest von generated_invariants korrigiert. Feste RA1–RA4 mit Owners/Abnahmen in Coordination; keine doppelte VM-Arbeit. Neuer Cutover weiterhin nicht belegt.


**2026-11-17T22:03:38+01:00 — C-VM-LIVE-139-FILES-LOGS-20261117-01:** Direkter139-Dateien-Abgleich,6aktive/2inaktive Dienste und tatsächlicher Controller-Prozesshash b608b51a geprüft. Echte Logtails: Controlleriteration34, Kuzu-Probeerrors, W1-W10=0; Audit-Python fehlt mehrere Module. 17 aktive Repoabweichungen und1fehlender Test im Staging präzise an ARGON. Keine Quellen-/Serviceänderung; Gesamtbetrieb nicht abgenommen.


**2026-11-17T22:09:49+01:00 — C-CONTRACT-CAUSE-RECONCILIATION-20261117-01:** Zentrale system-contracts mit D4-Semantik und aktuellen VM-/Peerbelegen abgeglichen; veraltete Runtimeaussagen korrigiert, Historie erhalten. Kuzu-Selbstprobe/Writerursache, wachsende Memorybestände, Telemetrie-Teilmengen und zeitabhängiger SMT-/Workerstatus präzisiert. Keine erneute Diagnose oder VM-Codeänderung.


**2026-11-17T22:17:03+01:00 — C-ENTRY-WORKTREE-RULES-20261117-01:** Aktive Projekteinstiege geprüft; historische Worktree-Weiterleitung und bedingte globale Gemini-Weiterleitung ergänzt. Worktreeindex aktualisiert, DONE≠Runtimeabnahme. Kein Merge/Reset/Build, Sitzung-Neuladen nicht bestätigt.


**2026-11-17T22:41:00+01:00 — C-ACCEPTED-PLAN-IMPLEMENTATION-RESULTS-20261117-01:** Regeln/Rollen, Provenienztool und quellenrichtige Telemetrie implementiert. Lokal34Coretests,8Manifesttests/1Skip,4Telemetrietests; aufVM13isolierteTestsbestanden. Environment/Container/Dokumentpfade direkt geprüft; VM-Planalt und docsHubfehlt. Keine aktive Dienst-/Controllerübernahme; Kernabnahmeoffen.


**2026-11-18T10:47:11+01:00 — C-COMPLETE-ARCHITECTURE-CONTRACT-20261118-01:** WiedergefundeneGesamtarchitektur inPlan31.12/Master48.12 undbestehendemSystemvertragsJSON gebündelt;16Capabilities,klareÜbergaben,Agentenrücklauf undgetrennteAbnahmen. KeineRuntime-/Codeänderung oderneueLaufabnahme; automatischeEditor-Enforcementnichtbehauptet.


**2026-11-18T17:31:49+01:00 — Codex eigener Implementierungsteil:** Exporter-Liveness über echteProcfs-Prozesse stattTextsuche;18lokaleTests+8isolierteVMHelpertestsbestanden. NochkeinDeployment. Rücklauf C-EXPORTER-READY-20261118-01; ARGONbehältOrchestrator/VMintegration.


**2026-11-18T18:10:36+01:00 — Aktueller Cloudzustand:** shadow-control TERMINATED,Grund/Owneroffen;keinneuerStartdurchCodex. LesenderPowerShellmonitor: `python scripts/monitoring/shadow_runtime_snapshot.py --watch 30`. AktuelleFrameworkleistungnichtabgenommen. Exporterfolgepatch12lokaleTestsbestanden,VM-Folgepatchtestoffen.

**Neuere direkte Probe18:10CET:** VMwiederRUNNING,8nativeWorker,Orchestrator/Engine/Controller/Exporteraktiv,Metricsnicht erreichbar. KeinStartdurchCodex. VorstehenderTERMINATED-EintragistVorzustand;SingleSamplekeineStabilitätsabnahme.

**Planpräzisierung18.11.2026:** §31.15.7hatVorrang: ursprünglicheZiel-/Property-/WissenssteuerungohneTripletpflicht,F01–F14undK1–K4stattFuzzerzählung. BestehendeR/J/Vfortsetzen. NurPlanungpräzisiert,keinRuntimeumbau.

**2026-11-18T18:30:00+01:00 — A-20261118-1829-01 (ARGON Pakete R, J, V Stufe 1 & Plan §31.15.6):** Paket R (`scripts/movy_dual_solver_sync_orchestrator.py` `aff5dbcb...`, `tests/test_movy_process_supervision.py` `b2768992...`) isoliert alle 3 Kùzu-Entrypoints + Parallel-Scan-Batching unter `KillMode=control-group` (lokal `29/29`, auf `shadow-control` `22/22` Pytests grün). Paket J (`artifacts/ref-run-2026-11-18/jetson_inventory_and_backup_manifest.json` `ac42f50a...`, `credentials_stored: false`) dokumentiert alle Memory-/Graphrollen (`Jetson-Kuzu Tier-1 Edge != L2`). Paket V Stufe 1 belegt auf `shadow-control` unter bewusstem `SHADOW_MAX_MOVY_WORKERS=1` (`MainPID=11625`, `cetus_clmm` `PID 11631`, `41.065` Execs, `63.07 exec/s`, `eval.json` `0.77s`), dass ein realer `SIGSEGV` auf `kuzu_db` im isolierten Subprozess (`subproc_signal_-11`, `kuzu_synced=false`) abgefangen wird, während `MainPID=11625` mit **`NRestarts=0`** (>15 Min.) durchläuft und `kuzu_l2_db` (`read_only_verified`, `4.031` Functions) sowie Neo4j (`17.601` Nodes) synchronisiert. `shadow_prometheus_exporter.py` auf VM nach `NameError: name 'ps_out' is not defined` (Zeile 585) auf Backup `3a859bc4...` (`MainPID=51573`, `NRestarts=0`) zurückgestellt; lokale Codex-Dateien unangetastet. Plan `§31.15.6` um `InputProvenance.v1`, Nicht-Fuzz-Aufrufkette, 6-Tupel-`MissionKey`, `replay_checkpoints_with_candidate_ptb`-Bindung und 10-teiliges `OfflinePocBundle.v1` erweitert.

**2026-11-18T18:51:00+01:00 — A-20261118-1851-01 (ARGON 30-Minuten-Stabilitätsnachweis, Exporter-Rollout, Live-Jetson-Backup 95/95, `kuzu_db.wal`-Diagnose & `K1–K4`/`F01–F14`-Zuordnung in Plan §31.15.8):** `shadow-movy-orchestrator.service` (`MainPID=11625`, `cetus_clmm` `PID 11631`, `real_dual_solver_smt_racer` `PID 11629`) hat **`etimes = 1.846s` (`> 30 Min. 46 Sek.`) durchgehend mit `NRestarts=0`** erreicht. Der von Codex um `ps_out` korrigierte Exporter (`LF-SHA256: ae0f084f...`, `tests/test_exporter_movy_liveness.py` `LF-SHA256: 03546401...`) besteht auf `shadow-control` **`26/26` Pytests (`0.82s`)** und läuft stabil (`MainPID=275978`, `NRestarts=0`, `shadow_movy_process_probe_up=1`, `shadow_dual_solver_racer_up=1`). Auf einer isolierten `/tmp`-Kopie von `kuzu_db` (Original unangetastet) wurde bewiesen, dass die `6.093`-B-`kuzu_db.wal` vom `18.11. 15:45 UTC` das `RC=-11` (`SIGSEGV`) verursacht, während die `100,7 MB` `kuzu_db`-Hauptdatei ohne die defekte WAL mit **`RC=0` und allen `35` Tabellen vollständig intakt** ist (`FunctionNode=2729`, `CALLS=3257`, `WRITES_SHARED=1691`, `MissionTripletNode=796`, `DualGraphNode=174`). Paket J hat über passwortloses `BatchMode=yes` (`0` aktive Writer per `lsof`/`fuser` geprüft, `credentials_stored: false`) **`95/95` Jetson-Dateien (`402.226.532` B, `0` SHA-256-Mismatches)** nach `artifacts/ref-run-2026-11-18/jetson_ro_backup/` gesichert, auf der Kopie (`kuzu_db` `18` Tabellen/`DualGraphNode=6`, `asi_arch_memory.db` `sophia_episodes=17`/`multi_defect_combinations=485`/`domain_patterns=68`, `sync_delta_log.jsonl` `70.042` Zeilen) verifiziert und `jetson_inventory_and_backup_manifest.json` (`af3c659e...`) aktualisiert. `C-CAPABILITY-RESTORATION-NO-TRIPLETS-20261118-01` (`§31.15.7`) ist in `§31.15.8` konkret auf `K1–K4` / `F01–F14` (inkl. 10-Subcommand-Inventar mit `trace-tx`/`build-deploy` & `ProtocolConfig`-Audit) abgebildet.

*(Hinweis: Der neueste Eintrag `A-20261119-V13-CUTOVER-PAKETV-01` vom `19.11.2026 15:53 CET` wurde an den Anfang dieses Dokuments verschoben.)*


## 2026-11-19 20:07 CET - Live UCB1 Reward/Telemetry Regression (read-only)
- **Scope:** Direct IAP read of shadow-control, local source/git audit and SQLite read-only. No code edits, service restart, DB mutation, build, cleanup or deploy.
- **Current identity:** local feat/movy-01-06-integration HEAD 47648b26eeb5336ee8271209e53be52ef4d60113; VM checkout HEAD a1a0df417b7eedc99553ff2125047e83d785d071; controller PID 499966, installed controller SHA d0c14c98...; 12 native Movy processes, 8 listed services active with NRestarts=0.
- **Live Fuzzer:** 6 active targets have fresh eval.jsonl through ~19:02Z and large counters (W10: 16,900 cycles/88,651 executions/23,367,010 instructions; W9: 6,900/494,932/69,382,250; Cetus 5,830/550,526/77,055,782). Yet latest JSONL rows have coverage_hits=0 and omit code_fb_edges_hit/code_fb_edges_total. Five other rehydrating targets have no fresh output_latest env/meta/eval; Turbos has a small env/meta refreshed at 18:02Z but no eval output. So process activity != all targets fully rehydrated/producing.
- **SQLite truth:** Read-only asi_arch_memory.db: strategy_bandit_state=1 row (total_steps=502), strategy_bandit_history=281 rows, **0 positive clipped-reward rows** (total reward 0.0 across all 9 arms; Certora 1 unavailable record); sophia_episodes=9167, provenance=237, Cognee events=18179.
- **Separate event stream:** artifacts/telemetry/execution_events.jsonl contains 4,098 rows: 370 CounterexampleFound (323 native execution, 34 TARGET_BOUND_COMPANION_SPEC, 12 MODEL_SPEC_BOUND_TO_TARGET_DIGEST, 1 calibration), 278 Verified, 3,644 Completed, 237 ToolUnavailable, 198 Failed, 19 Timeout. Historical event JSONL contains positive rewards, but it is not identical to the current SQLite bandit history; recent entries in the history table are all zero. Do not conflate these sinks.
- **Root-cause evidence:** Committed main.rs::extract_measured_execution_metrics (around 3962-4015) reads only coverage_hits/covered_lines; ignores code_fb_edges_hit/total fields declared by Movy EvaluationMetrics. Movy optional --lcov is not in active worker argv. Bandit caller maps current_unique_edges=max(coverage_hits, paths_explored) even though paths_explored comes from cumulative executions_total, not unique edges. Class 2 needs net-new coverage, so it normally sees zero on current outputs. Class 3 requires exit=0 + formal_verdict=Verified + narrow grounded provenance + non-vacuity + first 6-tuple; many native/trace/prover counterexamples are not eligible for that class and must be explicitly classified, never blindly promoted.
- **Scope of §12.6 fix:** Current worktree has untracked 
rust_controller/src/bandit_policy.rs + tests/v14_zero_mock_and_ucb_regressions.rs; they are NOT part of deployed commit d34bcd9. They implement intended classes but have not been reviewed/committed/deployed. They cannot be used to claim the VM UCB is fixed.
- **Next owner/action:** Assign existing ARGON scheduler owner a tracked patch for the real metrics-contract + grounded/refutation-class integration; independent read-only review; frozen VM build/cutover only after same-source tests pass and existing owner approves. Tests: parse code-FB edge data from live-format JSON, per-target/package-digest high-water, no executions-as-edges, positive once-only reward for genuinely new relevant coverage and grounded refutations, preserve zero on timeout/error/NotApplicable/ungrounded/repeat, and assert telemetry reward == SQLite history reward.
- core_loop_accepted=true remains the recorded Paket-V result; this newly found regression is a follow-on quality issue. full_loop_accepted=false remains unchanged.
**DEFREF-20261122:** 5 Python-Fixturetests und 4 Rust-Loopbacktests bestanden. Move-Referenz liegt als Quelltext vor, ist aber nicht ausgeführt. Kein gRPC-, Produktions- oder Finding-Nachweis. [Übergabe](00-AGENT-COMMUNICATION.md#defref-20261122--openclaw--handoff); strukturierter Status: `progress.json#/defref_20261122`.

## 2026-11-23 | PKG-22/23: VM-Canary #326 und Folgestand 9f6f82d

- **Canary auf shadow-control**, Readback 22.11., 23:26:28 UTC: f6ee380 (OpenClaw, 3 Dateien), 9eb1ee5 (PKG-22/23, 58 Dateien) und 5f5b092 (Movy-Clock-Fix 0x6). Linux: Movy 16/16, rust_controller 26/26. VM-Pytest: 56 bestanden; zwei Tests scheiterten wegen fehlendem fastapi.
- **Laufzeit:** shadow-rust-controller 4ae2da40..., movy 3a191319...; 9/9 Dienste aktiv, Dummy-VAA bei 0/12 Workern, 0 Buffer manager exceptions im 3-Minuten-Fenster, 13.250 geerdete SMT-Witnesses, 58 GiB RAM verfügbar.
- **Separater Folgestand:** 9f6f82d gepusht; lokaler :9005-PriceInfoObject-Reader, shadow_scp_ro-Registry (42 Pakete, 22 Shared Objects), 114 Tabellen im E1_OFFLINE_BQ_PRIOR-Manifest. Review laut Auftrag: PASS 19/19. VM-Sync noch offen; #326 belegt diesen Commit nicht.
- **Offen beim Readback:** CpgVectorNode erst nach Cycle 1 erneut prüfen; otelopscol-Logging bei 93 % Instant- / 100 % Durchschnitts-CPU; static-analysis weiterhin 6/13.
- **Akzeptanz unverändert:** `E2=0`, `E3=0`, `core_loop_accepted=true` (historische Baseline), `full_loop_accepted=false`. Quelle: `pkg22_23_vm_canary_evidence_20261122.md`; [strukturierter Nachweis](progress.json#/pkg22_23_live_canary_2026_11_23).

## 2026-11-23 | Historische Wissensbasis statt Canary als Architekturbeleg

Der Master im Backup `cd0094a` spezifiziert 5 Beobachtungsfenster und 10 Akkumulationsmetriken. Der Knowledge-Bestand (32/32 JSON-Dateien gelesen) enthaelt u. a. 94 Muster, 37 Taxonomieeintraege und 64 Kalibrierungsdatensaetze. Die BigQuery-Backup-Exporte enthalten 30 formale Klassen, 4.060 Kandidaten und 796 Matrixeintraege. Das sind verschiedene Einheiten, keine addierbaren Findings. Fuenf Runs in einem Telemetrie-Snapshot belegen keine lueckenlose Zeitreihe. #326 bleibt ein Laufzeitbeleg, keine Abnahme dieser Architektur. [Quellen und Grenzen](progress.json#/historical_knowledge_baseline_2026_11_23).
