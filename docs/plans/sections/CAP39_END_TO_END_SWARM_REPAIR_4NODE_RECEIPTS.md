## Kapitel 39: End-to-End-Schwarm-Reparatur, Boot-Resiliente 4-Knoten-Topologie, Kryptographische Cross-Node-Receipts & Fail-Closed `E1 -> E2 -> E3`-Gates (`PKG-80..89`, `v17.0`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** [`docs/plans/sections/CAP39_END_TO_END_SWARM_REPAIR_4NODE_RECEIPTS.md`](CAP39_END_TO_END_SWARM_REPAIR_4NODE_RECEIPTS.md)  
> **Synthetisierte Quellen & Verträge:** [`CAP32–CAP38`](README.md) &bull; [`docs/plans/stages/STAGE-18-PKG-84-89-4node-fullpower-e1e2-and-jetson-receipts.md`](../stages/STAGE-18-PKG-84-89-4node-fullpower-e1e2-and-jetson-receipts.md) &bull; [`docs/reports/2026-12-07-shadow-end-to-end-repair-handover.md`](../../reports/2026-12-07-shadow-end-to-end-repair-handover.md) &bull; [`docs/reports/2026-12-07-copilot-worklog-2026-12-05-bis-07.md`](../../reports/2026-12-07-copilot-worklog-2026-12-05-bis-07.md) &bull; [`config/environments.json`](../../../config/environments.json) &bull; [`schemas/README.md`](../../../schemas/README.md)

---

### § 39.1 Quellenhierarchie, Reparatur-Synthese (`CAP32–CAP38` + `2026-12-07`) & Ehrlicher Evidenzstand

Dieses Kapitel führt die modularen Architekturkapitel [`CAP32`](CAP32_GRAPHS_ARROW_IPC_MEMORY.md)–[`CAP38`](CAP38_MULTINODE_GCP12_STEP2C_WAL_ADAPTIVE_LOOP.md) mit dem gemeinsamen End-to-End-Handover ([`2026-12-07-shadow-end-to-end-repair-handover.md`](../../reports/2026-12-07-shadow-end-to-end-repair-handover.md)) und dem Copilot-Arbeitsprotokoll ([`2026-12-07-copilot-worklog-2026-12-05-bis-07.md`](../../reports/2026-12-07-copilot-worklog-2026-12-05-bis-07.md)) zu einem verbindlichen Ausführungs- und Abnahmestand (`HEAD 750beb48`, `PKG-84..89`) zusammen:

- **Quellenhierarchie:** `git status`, `git log`, aktueller Quellcode und datierte VM-Readbacks sind autoritativ. Historische Berichte (einschließlich Dokument `70` vom 08./15.11.2026 auf dem suspendierten Projekt `shadow-511912`) bleiben Provenienz- und Architekturquellen, ersetzen aber **niemals** aktuelle Gate- oder Dienstbelege.
- **Geschlossene Korrekturen (`PKG-74..83` & Commits `dc2d9825`..`750beb48`):**
  1. **Fail-Closed-Wissen & Evidence-Gates (`dc2d9825`, `78929f16`):** Alle `24/24` Payloads der `5` `STORE_MANIFEST.json`-Dateien werden gegen Größe und SHA-256 geprüft; TreeTracer ist explizit `CONCOLIC` (nicht bytecode-grounded SMT); `E2`/`E3`-Gates akzeptieren weder fehlende Framework-Resultate, `verified_targets=0`, künstliche Bayes-Floors noch ungemessene Profits; `CALIBRATION_ONLY` und `dead_end_refuted` bleiben gegen positive UCB-Rewards gesperrt.
  2. **Leontief/UCB & CPG-Attribution (`cd0e5e5d`, `2bc08046`):** Einmalige Pull-Abschwächung (`1/(1+pulls)`), `snapshot_grounded_leontief_arm_prior` ohne `0.5`-Platzhalter, `NaN`-Fail-Closed bei fehlenden Arrow/JSON-Spalten, transaktionale qualifizierte CPG-Quellenzuordnung (`AstNode.cpg_node_id -> CpgNode.node_id`, `0` fremde `pool`-Fakten).
  3. **Exporter, Startup-Latenz & BCS-Seed-Priorisierung (`3e41062d`, `89b04f5f`, `9400e5dc`):** Prometheus-Exporter (`:9101`) liest reale Movy-Outputpfade aus `/proc` (`8` aktive Movy-Prozesse, `cetus_clmm=1`, `x_oracle=1`); Memoisierung des 4D-Missionsscans senkt den Controller-Start von `> 12 min` auf `3 s`; symbolische SMT-Package-Slugs und `crashes -> corpus -> seeds` liefern reale `bcs_len > 0` (`7/7` Stichproben auf Azure).
  4. **Korrigierte Live-Tatsachen (`2026-12-07`):** Jetson (`or@192.168.178.36`) ist per Public-Key-SSH erreichbar und sein User-Timer ist `active` (`29.196` CPG-Knoten, `112.182` Kanten, `8` Operatoren, `MRR = 0,986957`); beide Forks (`:9002` & `:9005`) laufen auf Mainnet-Checkpoint `341905794` (`sui-fork 1.85.2`); LAN-PC Neo4j `5.26` ist per Bolt lesbar (`3.126` Knoten, `659` Kanten), während der SSH-Shell-Login für `ff@192.168.178.41` einen Owner-SSH-Key benötigt.
- **Unveränderte Schutzgesetze (`F-27`/`F-28`) & Evidenzstand:** `bound_local_crates_count() == 28` + `pub mod monitor;`, `0` Mainnet-Transaktionen, `0` DB-/Graph-Resets, `0` `swarm(action="kill")`. **Aktueller Abnahmestand:** `core_loop_accepted = true`, **`E2 = 0`, `E3 = 0`, `full_loop_accepted = false`**.

---

### § 39.2 Boot-Resiliente 4-Knoten-Topologie (`shadow-shm-hydrate.service` + Azure + Jetson + LAN PC)

Da GCP Spot (`shadow-spot-control`) bei Preemption oder Neustart das flüchtige `/dev/shm` (`32 GiB`) leert, verankert `PKG-84` den boot-resilienten Oneshot-Dienst `shadow-shm-hydrate.service` (`Before=shadow-rust-controller.service shadow-movy-orchestrator.service`). Alle vier Knoten bleiben strikt über disjunkte Datenträgerrollen getrennt (`Arrow IPC` für große Projektionen, `SQLite/WAL` für Queues/Receipts, `SBF` für kompakte Leontief-Priors, `JSON` für Metadaten/Receipts):

```mermaid
flowchart TB
    subgraph GCP["1. GCP Spot Node — shadow-spot-control (12 vCPU, 112 GiB RAM, 32 GiB /dev/shm)"]
        HYD["shadow-shm-hydrate.service (Type=oneshot, RemainAfterExit=yes, atomic tmp -> mv)"]
        SHM["/dev/shm/shadow/hydrated_master_snapshot + /dev/shm/shadow_ipc (*.arrow, *.sbf, *.json)"]
        GCTL["shadow-rust-controller + shadow-movy-orchestrator (10+ Worker, 14400s, 0 Lock/WAL Delete)"]
        GFORK["Dual sui-fork 1.85.2 CP 341905794 (:9002 Unpatched | :9005 Control)"]
        GSTOR["24/24 STORE_MANIFEST.json (LF-normalisiert, SHA-256 verifiziert) + Kuzu RO-Snapshot"]
        HYD --> SHM --> GCTL --> GFORK
        GSTOR --> GCTL
    end

    subgraph AZ["2. Azure Heavy Standalone — 40.90.237.97 (8 vCPU, 64 GiB RAM)"]
        ACTL["shadow-rust-controller + 8 Movy-Worker + Exporter (:9101 via /proc)"]
        AIPC["/dev/shm/shadow_ipc/jetson/ + shadow_ipc_bus.sqlite3 (19.202 Queue / 1.250 Seeds)"]
        AFORK["Dual sui-fork 1.85.2 CP 341905794 (:9002 Unpatched | :9005 Isoliertes Patch-Overlay)"]
        AIPC --> ACTL --> AFORK
    end

    subgraph LAN["Heim-LAN (Laptop als einzige autorisierte SSH-Transfer-Brücke)"]
        JET["3. Jetson Orin (192.168.178.36, CUDA 13.2 sm_87) — 8-Op GPU (29.196 CPG) + Domain Knowledge"]
        PC["4. Ubuntu LAN-PC (192.168.178.41) — Neo4j 5.26 Bolt (3.126 Nodes / 659 Edges) + Prover (Owner SSH-Key offen)"]
    end

    BRIDGE["Laptop SSH-Relay (0 öffentliche LAN-Ports, atomarer .tmp -> mv Sync)"]

    JET -->|"leontief_atlas_priors.{arrow,sbf} + jetson_delivery_receipt.json"| BRIDGE
    BRIDGE -->|"Atomare Zustellung + SHA-256/CP-Prüfung"| AIPC
    BRIDGE -->|"Atomare Zustellung + SHA-256/CP-Prüfung"| SHM
    PC -.->|"Read-Only Bolt / Prover-Offload nach Owner-Key"| BRIDGE
```

---

### § 39.3 Kryptographische 8-Glieder Cross-Node-Receipt-Kette (`Jetson -> Orchestrator & Rust Controller -> Nächster Arm/Mission`)

Ein Dateiname oder Dateigrößen-Check beweist keinen Datenfluss. `PKG-85` und `PKG-87` schließen die vollständige 8-Glieder-Kette (`Quelle -> Caller -> Eingabe -> Verarbeitung -> Ausgabe -> Writer -> Leser -> nächste Entscheidung`) über kryptographische SHA-256-, Checkpoint- (`341905794`) und Generationsbindung:

```mermaid
flowchart LR
    L1["1. Quelle: kuzu_cpg_projection.arrow (29.196 Knoten) + 373k/DOM Domain Knowledge"]
    L2["2. Caller: shadow-jetson-leontief.timer (User-Timer 5m, CUDA 13.2 sm_87)"]
    L3["3. Eingabe: Sparse CPG-Matrix + 30-Klassen-Kopplung (d_t, c_t) + CP 341905794"]
    L4["4. Verarbeitung: 8-Op GPU-Solver (Primal/Adjoint/DIIM/E-N/SMW/Max-Plus/PGQ/Sheaf)"]
    L5["5. Ausgabe: leontief_atlas_priors.{arrow,sbf} + jetson_delivery_receipt.json (SHA-256, Gen, CP)"]
    L6["6. Writer: Atomarer SSH-Relay (.tmp -> mv) nach /dev/shm/shadow_ipc/jetson/ (Azure & GCP)"]
    L7["7. Leser: Python Orchestrator & Rust mission_filter.rs (5 Guards + SHA-256/CP-Match)"]
    L8["8. Nächste Entscheidung: [JetsonLeontiefReceipt] + begrenzter Prior (<= 0.20/(1+visits)) -> Arm/Mission-Delta"]

    L1 --> L2 --> L3 --> L4 --> L5 --> L6 --> L7 --> L8
```

- **Fail-Closed-Pflicht:** Bei fehlendem Receipt, abweichendem Checkpoint, ungültigem SHA-256 oder verletzten `5` Stabilitäts-Guards (`spectral_radius_hat`, `kappa_cond`, `stage_effort_x`, `adjoint_y`, `!truncated`) fällt der Controller ohne Fehlerkaskade auf die lokalen, guard-geprüften Azure-/GCP-Priors zurück (`0` erfundene Defaults).

---

### § 39.4 Striktes Fail-Closed `E1 -> E2 -> E3`-Gate & Isolierte `:9005` Patched-Control-Digest-Bindung

`PKG-87` beseitigt die letzten Zweideutigkeiten zwischen E1-Ausführung, `bcs_len=0`-Diagnose und einer echten gepatchten Negativkontrolle auf `:9005`:

```mermaid
flowchart TD
    SEED["E1 Seed-Kandidat (AutoCombo / Movy Crash / SMT-Seed)"]
    PARSE["Parser & BCS-Klassifikator (parallax_fork.rs: classify_seed_bcs_rejection_reason)"]
    BCSCHK{"bcs_len > 0?"}
    LOGREJ["Sanitized Log: bcs_reject_reason=static_tag (0 Roh-PTB, 0 Keys, E1 bleibt E1)"]
    FORK9002["Lokaler Fork :9002 Unpatched (CP 341905794, Paket-Digest D_unpatched)"]
    WIT{"Gate B: >= 2 disjunkte native Zeugen + Posterior >= 0.9346?"}
    HOLD1["REJECTED_RULE1_SINGLE_TOOL_UNCONFIRMED (E2=0, reward=0)"]
    CTRLCHK{"Gate C Vorprüfung: Traegt :9005 eigenen Patch-Digest D_patched != D_unpatched?"}
    SKIP9005["UNPATCHED_CONTROL_STATE_SKIPPED (measured_patched_profit=None, E2=0 fail-closed)"]
    FORK9005["Lokaler Fork :9005 Patched Control (CP 341905794, D_patched)"]
    NEGCHK{"Unpatched Delta > 0 UND Patched Loss <= 0.0 (ZERO_LOSS_PASS)?"}
    HOLD2["REJECTED_PATCHED_CONTROL_FAILED (E2=0, Sophia dead_end_refuted)"]
    E2OK["VERIFIED_E2 (Receipt bindet D_unpatched + D_patched + CP 341905794 + Artifact-SHA)"]
    E3CHK{"Gate C/E3: Netto-Extraktion > $100 + @verifier + Owner-Signoff?"}
    E3OK["VERIFIED_E3 (Defensive Meldung nur ueber Owner; 0 Mainnet-Tx)"]

    SEED --> PARSE --> BCSCHK
    BCSCHK -->|"Nein"| LOGREJ
    BCSCHK -->|"Ja"| FORK9002 --> WIT
    WIT -->|"Nein"| HOLD1
    WIT -->|"Ja"| CTRLCHK
    CTRLCHK -->|"Nein (identischer State)"| SKIP9005
    CTRLCHK -->|"Ja (echtes Patch-Overlay)"| FORK9005 --> NEGCHK
    NEGCHK -->|"Nein"| HOLD2
    NEGCHK -->|"Ja"| E2OK --> E3CHK
    E3CHK -->|"Ja"| E3OK
```

- **Kernregel:** Ein identischer ungepatchter `:9005`-Fork darf **niemals** als `ZERO_LOSS_PASS` gewertet werden. Solange kein eigenständiger gepatchter Paket-Digest (`D_patched != D_unpatched`) geladen ist, meldet der Controller zwingend `UNPATCHED_CONTROL_STATE_SKIPPED` und belässt `E2 = 0`.

---

### § 39.5 Priorisierte TODO- & Ownership-Matrix (`PKG-84..89` + Owner-Aufgaben)

| Prio | Paket | Exklusiver Owner / Claim | Konkreter Lieferumfang & Schnittstellen | Abnahme-Nachweis (Fail-Closed) |
| :--- | :--- | :--- | :--- | :--- |
| **P0** | **`PKG-84`** | `@pkg84-gcp-fullpower` (GCP VM + `scripts/cloud_migration/gcp_boot_shm_hydrate.sh`) | GCP `shadow-spot-control` starten; `shadow-shm-hydrate.service` (atomar `.tmp -> mv`, `0` Lock/WAL-Löschung); `24/24` `STORE_MANIFEST.json` CRLF->LF; `4/4` Units + `10+` Worker + RO-Kùzu-Snapshot. | `pytest tests/test_pkg84_gcp_shm_hydration.py` grün; `/dev/shm/shadow_ipc/*.arrow` nicht leer; `0` `LockedDegraded`-Storm; `artifacts/pkg84_89_receipts/pkg84_gcp_readback.json`. |
| **P0** | **`PKG-85`** | Jetson/Relay-Strang (`scripts/ops/run_jetson_*`, Laptop-Bridge) | Kryptographisches `jetson_delivery_receipt.json` (SHA-256, Generation, CP `341905794`) + atomare Zustellung `.sbf`/`.arrow` nach Azure & GCP `/dev/shm/shadow_ipc/jetson/`. | Identischer SHA-256 & Checkpoint in Producer-Receipt und Remote-Staging ohne DB-Überschreibung. |
| **P0** | **`PKG-87`** | `@pkg87-rust-e1e2-gate` (`rust_controller/src/{main,parallax_fork,mission_filter}.rs`) | Strukturierte `bcs_reject_reason=<static_tag>`-Logs (`0` Rohdaten); `:9005` Digest-Trennung (`UNPATCHED_CONTROL_STATE_SKIPPED`); `[JetsonLeontiefReceipt]`-Reader + Missions-Delta-Test. | `cargo check --tests --locked` + `pkg87_e1e2_gate_and_jetson_receipt`, `pkg75`, `pkg74_*` grün; `28` Crates + `monitor` erhalten. |
| **P1** | **`PKG-86`** | Python-Feedback & Atlas-Strang (`scripts/movy_*`, `cartography_and_4maps.py`, `asi_arch_swarm.py`) | `grounded_smt_files=0` & `1000`-Score-Klemme in `movy_control_*.json` schließen; `build_four_maps` mit `package_version`/`version_records` aus `research/version_map_pilot` speisen (`shadow_movy_l0_l9_engine.py:3605`, `asi_arch_swarm.py:547`); Leontief-Kante -> Triplet-Mission -> Movy `--include-functions`; Skry/Knowdit Exit `124` & Prover Exit `1` diagnostizieren; 373k-Reader-Receipt. | Gezielte `pytest`-Suite (Intervall innen/außen, Queue-Delta, ungeklempte Scores, `0` Reward auf `CALIBRATION_ONLY`/`dead_end_refuted`). |
| **P1** | **`PKG-88`** | `@pkg88-cap39-todo-sync` (`docs/plans/sections/{CAP39,README}.md`, `docs/plans/stages/{STAGE-18,README}.md`) | Synthese `CAP32–CAP38` + Handover/Worklog `2026-12-07` in `CAP39` & `STAGE-18` inkl. aller `4` Mermaid-Diagramme & README-Verlinkung (fremde Dirty-Dateien unangetastet). | `gitops_guard.py check-doc-integrity`: `ok == true`, `15+` Mermaid-Blöcke, `0` Fehler. |
| **P2** | **`PKG-89`** | Release/Canary & CI-Abnahme (`@coordinator` + `@azure-deploy-sync`) | Canary-Rollout der verifizierten lokalen Fixes (`cd0e5e5d`, `2bc08046`, `78929f16`, `PKG-84..88`) auf Azure & GCP mit Backup, Binary-SHA, Gate-A–D-Stichprobe; GitHub PR `#3`, SonarQube & GitLab am exakten neuen HEAD; Freigabe-Cleanup (`%TEMP%`, `/tmp/{movy.pkg78,sui-fork.1852}`, `trial_1852`). | CI/Sonar PR `#3` `[✓ Passed]`, GitLab `6/6`, Binary-SHA-Readback, ehrliches `E2`/`E3`-Urteil. |
| **P2 (Owner)** | **Owner-Infra** | **Projekt-Owner (manuell, 0 Agenten-Credentials)** | **1.** Public-Key-SSH-Zugang für **`ff@192.168.178.41`** (Ubuntu LAN-PC Prover/Neo4j) einrichten. **2.** Jetson `/home/or/shadow1` auf sauberen Git-Checkout umstellen. *(Niemals Passwörter/Keys im Repo ablegen.)* | `ssh -o BatchMode=yes ff@192.168.178.41 "hostname"` Exit `0`; `git -C /home/or/shadow1 rev-parse HEAD` sauber. |
