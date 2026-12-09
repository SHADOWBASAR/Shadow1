## Kapitel 37: Sauberer Git- & KI-Index (`15` Kernordner), Archiv-Ordnung, Feste 6-Zonen-Worktrees, Vollständige Dependencies, 6-Stufen GitHub/GitLab/SonarQube-Testmatrix, 7-Gruppen-VM-Manifest & Kanonische Aufnahme aller `STAGE-1..16` (`PKG-01..71`) (`v15.0`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** [`docs/plans/sections/CAP37_CLEAN_INDEX_WORKTREES_CI_SONAR_STAGES.md`](docs/plans/sections/CAP37_CLEAN_INDEX_WORKTREES_CI_SONAR_STAGES.md)  
> **Abgeglichene Quellen & Konfigurationen:** [`config/environments.json`](config/environments.json) &bull; [`config/index_allowlist.json`](config/index_allowlist.json) &bull; [`docs/indexing/AI_INDEX_ALLOWLIST.md`](docs/indexing/AI_INDEX_ALLOWLIST.md) &bull; [`pyproject.toml`](pyproject.toml) &bull; [`.gitlab-ci.yml`](.gitlab-ci.yml) &bull; [`.github/workflows/ci.yml`](.github/workflows/ci.yml) &bull; [`sonar-project.properties`](sonar-project.properties) &bull; OpenClaw `model-router` (`runId=ab18301e`)

### § 37.1 Saubere Projektstruktur, Archivierung ungenutzter Altbestände & Scharfe KI-/Git-Index-Freigabeliste (`config/index_allowlist.json`)

Damit Editoren, KI-Agenten, GitHub/GitLab und Entwickler sofort einen klaren, unvermüllten Projektbaum sehen — **ohne jemals eine geschützte Datenbank oder Referenzdatei auf der Festplatte zu löschen (`F-28`)** — gelten drei präzise Regeln:

1. **Verlustfreie Archivierung echter Alt-/Dump-Dateien ohne Code-Leser (`archive/legacy_pre_pkg70/` + SHA-256-Manifest):**
   - Vor jeder Verschiebung wird per Referenz-Scan geprüft, ob Tests oder Module einen Pfad lesen:
     - **Nach `archive/legacy_pre_pkg70/` verschoben (`0` Code-Leser):** `docs/FULL_CHAT_AND_BRAIN_BACKUP/` (`212` alte Chat-Dumps), `.github/schemas/chat.json` (`6,6 MB` Chat-Dump), lose Root-Skripte/-Notizen (`fix_gemini_enterprise_and_adc.ps1`, `um Cross-Package erweitern.ini`), Root-`skills/` (`1` Altdatei).
     - **Am Ort erhalten, aber aus dem KI-Index ausgeschlossen (da aktive Fallback-Leser in Python-Tests existieren!):** `data/cloud_results_backup/` (`10` Test-/Fallback-Referenzen), `ARCHITWEKTURIDEEN/` (`4` Referenzen), `ArCHitektur DIAGrAMME/` (`2` Referenzen), `scripts/_archive_202611/` & `cloud_platform/_archive_202611/`.
2. **Sichere Entflechtung der `> 100 MB`-Blobs aus den unveröffentlichten lokalen Commits `52813a8c..HEAD` (`GH001`-Schutz vor Push):**
   - Zuerst wird ein lokaler Sicherheits-Anker `backup/pre-pkg70-untangle-<sha>` gesetzt.
   - Anschließend werden aus der unveröffentlichten Range `52813a8c..HEAD` ausschließlich die versehentlich in `1e13e487` eingecheckten Laufzeit-/Backup-Blobs (`artifacts/ref-run-2026-11-18/*` inkl. `257 MB` `kuzu_db` & `124 MB` `sync_delta_log.jsonl`, `61,6 MB` `.bundle`, `docs/memory/members/openclaw.json`, `*.legacy_*`) aus den Commit-Trees herausgelöst — **alle Dateien auf der Festplatte bleiben zu `100 %` unangetastet (`F-28`)**, und `gitops_guard.py check-push-safety --range 52813a8c..HEAD` liefert `ok: true` (`0` Blobs `> 50 MB`).
3. **Vervollständigte KI-Index-Freigabeliste ([`config/index_allowlist.json`](config/index_allowlist.json) $\to$ `.aiexclude`, `.geminiignore`, `.cursorignore`):**
   - **`include_dirs` (`15` produktive Kernordner):** `adapters`, `agents`, `config`, `crates`, `crates_movy_adapted`, `data/knowledge`, `data/knowledge_stores`, `docs`, `edge_memory`, `external_frameworks`, `research`, `rust_controller`, `schemas`, `scripts`, `src` (+ Root-Dateien).
   - **`exclude_dirs` (gezielte Unterordner-Sperren innerhalb freigegebener Wurzeln):** `data/knowledge/kuzu_store`, `docs/history`, `docs/plans/antigravity-20261124`, `docs/recovery-evidence`, `external_frameworks/belobog`, `external_frameworks/deepbookv3`, `external_frameworks/sui-lending-protocol`, `scripts/_archive_202611`.

---

### § 37.2 Strikte 6-Zonen-Trennung & Fest Aufgebaute Git-Worktrees (`Entwicklung != Debug != Gate/CI != Staging != Produktion`)

| Zone | Fester Pfad / Knoten | Rolle & Erlaubte Aktionen | Harte Schutzgrenze (`Fail-Closed`) |
| :--- | :--- | :--- | :--- |
| **1. `DEVELOPMENT`** | `C:/Users/User/Desktop/Shadow1` (`feat/movy-01-06-integration`) | Einziger aktiver Implementierungs-Worktree (`1` Writer pro Claim + sofortiger `T0/T1`-Test nach jeder Änderung). | Keine `.db`/`.sqlite3*`/`.arrow`/`.bundle` im Git-Index; kein direktes `scp` auf Produktiv-VMs. |
| **2. `DEBUG`** | `scratch/` außerhalb des Repos bzw. `SHADOW_ISOLATED=1` / `?mode=ro` | Isolierte Fehlersuche, Seed-Reproduktion, Trockenläufe. | **0** Schreibzugriffe auf `docs/coordination.json`, `docs/progress.json` oder Produktiv-DBs. |
| **3. `GATE_AND_CI`** | `C:/Users/User/Desktop/Shadow1-PKG28C-Uebergabe` (sauberer Git-Worktree) | Deterministischer Abnahme-Worktree auf exakt demselben geprüften Commit vor jedem Cloud-Rollout (`0` Dirty-Files). | Übernahme nur per Fast-Forward/Checkout nach `check-push-safety` + grünen CI-/SonarQube-Gates. |
| **4. `STAGING_AZURE`** | `40.90.237.97:/mnt/shadow-stage/Shadow1` | Vorab-Kompilierung (`cargo build --release --locked`, `move.so`), `7`-Gruppen `verify-sync` & `T1/T2`-Canary-Test. | Kein Umschalten von `/opt/shadow/current` ohne bestandenen Staging-Readback & Binary-Backup. |
| **5. `PRODUCTION`** | **Azure:** `/opt/shadow/current` + `/srv/shadow/prod`<br/>**GCP:** `shadow-control:Shadow1_release`<br/>**Jetson:** `192.168.178.36:/home/or/shadow1`<br/>**LAN-PC:** `192.168.178.41:7687` | Produktiver `24/7`-Verifikationsbetrieb mit atomarem Symlink-Cutover & `/proc/<pid>/exe`-SHA-256-Readback. | **0** Live-Edits im Produktivbaum; **0** DB-Resets (`F-28`); **0** Mainnet-Transaktionen. |
| **6. `PROTECTED_REFERENCE`** | `C:/Users/User/Desktop/Shadow1-main` (`main` @ `0ab16baa`) + `/srv/shadow/ref` | Unveränderliche Referenzbasis, `.mv`-Korpora & Mainnet-Checkpoints. | Keine Mutation ohne explizite Owner-Release-Freigabe. |

---

### § 37.3 Vollständige Dependencies (`pyproject.toml`), 6-Stufen GitHub/GitLab/SonarQube-Testmatrix & 7-Gruppen-VM-Manifest

1. **Vervollständigte Python-Dependencies in [`pyproject.toml`](pyproject.toml):**
   - `[graph]` & `[test]` deklarieren jetzt explizit `scipy>=1.13,<2` (für Sparse-CSR/BiCGSTAB & Hager-Higham Konditionsschätzer), `duckdb>=1.1,<2`, `polars>=1.0,<2` und `pytest-cov>=5,<8` zusätzlich zu `kuzu`, `pyarrow`, `neo4j`, `z3-solver`, `numpy` und `pandas`.
2. **Mehrstufige Pflicht-Testmatrix über GitHub Actions, GitLab 5-Stage CI & SonarQube (`Nach jeder Implementierung sofort prüfen!`):**
   - **Stufe 0 — Repo-, Allowlist- & Push-Safety-Gate:** `gitops_guard.py check-protection` (`28` Crates + `pub mod monitor;`), `check-doc-integrity`, `check-push-safety` (`0` Blobs `> 50 MB`) & `render_ai_ignores.py --check` (`tests/test_index_allowlist.py`).
   - **Stufe 1 — Python Kognition, 8-Solver-Leontief & Anti-FP Unit-Suite (`+ coverage.xml`):** Prüft `Guard 1..5`, `compute_ordered_8subset_ptb_synergy`, `AntiFpGate` (Negativkontrollen für `UNCHECKED`/`VACUOUS`/Echo-Solver), `FixedShareDiscountedHedgeCalibrator` (`589fffe`) und den `5-Prüfer`-Selbsttest (`test_pkg40_five_checkers_self_audit.py`).
   - **Stufe 2 — Graph-Readback & Binärbus-Parität:** Prüft `SHADOW_SBF_V1` (`68B+41B`), `ARROW1` File v2 vs. IPC Stream, `ingest_verified_finding_and_recompute_priors` (echter Graph-Reload statt `[], []`) und SQLite `STRICT` WAL (`?mode=ro` Exporter).
   - **Stufe 3 — Rust-Workspace, Alle `28` Lokalen Crates & Controller (`cargo test --locked`):** Baut und testet Workspace, `crates_movy_adapted`, `rust_controller --lib` inkl. `evidence_store_wiring_tests` (`AZURE_CHECKPOINT_REF_ROOT` & `verify_artifact_bytes_sha256`) und `pkg69_all_28_crates_and_sbf_arrow_kernels`.
   - **Stufe 4 — Inter-Framework-Handoff & PTB-BCS-Vertrag:** Prüft `149B` Pyth BCS, `SplitCoins`/`coin::zero`-PTB-Konstruktion, `--extra-sources`-Übergabe und `Z3SeedFeedbackTransmuter`.
   - **Stufe 5 — Vollständige SonarQube-Integration (`SHADOWBASAR_Shadow1` in GitLab/GitHub & Pre-Staging):** Liest `coverage.xml` ein, prüft alle Rust-/Python-/IaC-Quellen aus [`sonar-project.properties`](sonar-project.properties) gegen `ERR-SONAR-01..06` (`S5131`, `S5443`, `S8707`, `S2068`, `S1244`, `S8786`, `rust:S7493`) + SCA-Abhängigkeitsrisiken und erzwingt **`sonar quality-gate status -p SHADOWBASAR_Shadow1` == `[✓ Passed]`** vor jedem Staging-Bundle.
3. **7-Gruppen-VM-Upload-Manifest (`sync-manifest -> verify-sync` vor jedem Service-Start):**
   - Verifiziert per SHA-256 die gleichzeitige Präsenz aller **7 Gruppen** auf `/mnt/shadow-stage`: (1) `rust_controller` + `28` Crates, (2) alle `41` Atlas-/Leontief-Dateien, (3) `edge_memory/*`, (4) alle `11` aktiven Framework-Binaries + `move.so`, (5) `5` `knowledge_stores` + Kataloge, (6) Orchestrator/Monitoring (`:9101`), (7) `schemas/*` & `config/environments.json`.

---

### § 37.4 Vollständige Kanonische Konsolidierung aller Stufen (`PKG-01..28C` $\to$ `PKG-29..43` $\to$ `STAGE-1..16` / `PKG-44..71`) in den `CAP`-Kapiteln

Die Inhalte aller bisherigen Einzeldateien in `docs/plans/stages/STAGE-1..16` sind hiermit vollständig in die kanonischen Fachkapitel [`CAP32`–`CAP37`](docs/plans/sections/README.md) überführt (`docs/plans/stages/` bleibt als historische Nachweisreferenz erhalten):

| Kanonische Stufe / Serie | Pakete (`PKG-*`) | Überführt in `CAP`-Kapitel | Kernergebnis & Aktueller Verifikationsstatus |
| :--- | :--- | :---: | :--- |
| **Basis-Epochen I & II** | `PKG-01..28C` & `PKG-29..43` | `Kap. 1–31` & `CAP33–36` | `28` lokale Crates (`F-27`), Zero-Belobog `Movy v0.0.4` (`31` Patches), Kùzu L2 `W1..W10`, PARALLAX `:9002/:9005`, `5-Prüfer`-Selbsttest (`PKG-40`) — **VERIFIZIERT** |
| **Stufen 1–2** | `PKG-53`, `PKG-48` | `CAP32`, `CAP37` | `6` zentrale Schemata in `schemas/`, `config/environments.json`, SHM-Fix (`ERR-BUS-03`), Read-Only Exporter & echte 5-Stage GitLab Rust-CI — **ABGESCHLOSSEN** |
| **Stufen 3–4 & 8** | `PKG-49`, `PKG-45A/B`, `PKG-54` | `CAP32`, `CAP33` | `17/17` Sui-Protokolle (`.mv` + `Revela` V1$\to$V2), `12/12` `149B` Pyth-Feeds, `--offline --lint`, Trennung `ARROW1` File v2 vs. Stream (`ERR-BUS-01`) & `Skry`/`Knowdit`-Gate — **ABGESCHLOSSEN** |
| **Stufen 5, 9 & 10** | `PKG-46`, `PKG-52`, `PKG-55`, `PKG-56A/B` | `CAP32`, `CAP34`, `CAP35` | Funktionsgranulares Solver-System + Sheaf/Hebbian + `8`-Teilmengen-Synergie, `373.248`-Generator, LAN-PC Neo4j & Jetson CUDA `13.2` (`9,29 ms`) — **ABGESCHLOSSEN** |
| **Stufen 6, 7 & 11–15** | `PKG-47`, `PKG-51`, `PKG-44`, `PKG-57..67` | `CAP33`, `CAP35`, `CAP36`, `CAP37` | `--extra-sources`, `AdaptiveInvariantMutation` $\to$ SMT, Inline `:9005` Queue-Drain, `SplitCoins`-PTBs, `[GraphActionLoop]`, SonarQube PR `#2/#3` `Passed` — **ABGESCHLOSSEN** |
| **Stufe 16 (Verifiziert)** | `PKG-68..73` | `CAP32–CAP37` | `PKG-68..71` (`d7021805`), **`PKG-72` (`2f6d3d76`) & `PKG-73` + GCP-Migrationstooling (`326bb815`) verifiziert (`@verifier #93/#108 PASS`):** SonarQube PR `#3` `[✓ Passed]`, GitLab `6/6` (`#3155926793`), CodeRabbit aktiv, Azure `/opt/shadow/current -> Shadow1_326bb815` (`6/6` `movy`-Worker `7dd159ee...`, Controller `8a86e3bd...`, `12/12` Pyth & `12/12` Kùzu, `0%` `HOLD_GUARDRAIL_UNGROUNDED`, `5/5` Knowledge-Stores + `8` Couplings + `[E1->E2 DisjointDispatch]` live, `0` Offline-LAN-Stalls; `E2=0`, `E3=0`) |

---

### § 37.5 Architekturzeichnung: Vom Entflochtenen Clean-Repo über das 6-Stufen-CI/SonarQube-Gate bis zum Dual-VM-Staging

```mermaid
flowchart LR
    Clean["1. Shadow1 DEVELOPMENT — 15-Ordner Allowlist + >100MB Blob-Entflechtung (0 Disk-Verlust, F-28)"]
    GateWT["2. Shadow1-PKG28C-Uebergabe — Fester Clean-Gate-Worktree (check-push-safety OK)"]
    CI6["3. 6-Stufen CI & SonarQube — GitHub + GitLab 5-Stage + Sonar SHADOWBASAR_Shadow1 + CodeRabbit"]
    StageAZ["4. STAGING_AZURE (/mnt/shadow-stage) — 7-Gruppen verify-sync + move.so + Release-Build"]
    Prod["5. PRODUCTION (Azure /opt/shadow/current + GCP + Jetson CUDA + PC Neo4j)"]

    Clean -->|"gitops_guard + pytest + cargo test"| GateWT
    GateWT -->|"Sauberer Push ohne GH001-Blobs"| CI6
    CI6 -->|"git bundle + SHA-256 sync-manifest"| StageAZ
    StageAZ -->|"Backup + ln -sfn + /proc/pid/exe Readback"| Prod
```

## PKG-70/71 Verifizierungs- & Restlücken-Stand (2026-12-03, Commit `d7021805`)

> **Historischer Zwischenstand (`2026-12-01`, Commit `6058a527`):** `CAP32–37` v15.0 + `STAGE-16` konsolidiert, Tree-Sitter PyCapsule `move.so`-Support (`>=0.23`) und `116/116` Staging-Tests etabliert; die damaligen P0/P1-Blocker (`.venv`-Symlink `203/EXEC`, SonarQube `S8707`/Duplikation `6,55 %`, CodeRabbit `>100 MiB`, `Skry`/`sui-prover`-Abbrüche, Leontief `0.2000`-Fallback) wurden in `e3792f19 -> b5cb227d -> 769c61ed -> d7021805` vollständig behoben und unabhängig durch `@verifier` (`#52`, `#54`) gegengeprüft.

### Real Implementierter & Unabhängig Verifizierter Stand (Commit `d70218055d7ca24c754642a70458a18c9e5a78a2`)
- **Git-, Worktree-, Remote- & Stage-0-Parität:** `DEVELOPMENT` (`Shadow1`), `GATE_AND_CI` (`Shadow1-PKG28C-Uebergabe`), `origin` (GitHub) und `gitlab` synchron auf `d70218055d7ca24c754642a70458a18c9e5a78a2` (`0` Dirty-Files; `F-28` lokale Runtime-Artefakte unangetastet auf Disk). `check-protection` `ok=true` (`28` lokale Crates + `pub mod monitor;`), `check-doc-integrity` `ok=true`, `check-push-safety --range 52813a8c..HEAD` `ok=true` (`13` Commits, `max_blob=44,18 MB < 50 MB`), `render_ai_ignores.py --check` `0` Probleme.
- **P0 GESCHLOSSEN — CI / SonarQube / CodeRabbit:**
  - **SonarQube (`SHADOWBASAR_Shadow1`):** **PR `#3` `[✓ Passed]`** (`analysisId=57a8ea4f`, `2026-12-03T20:04:56Z`: `bugs=0`, `vulnerabilities=0`, `codeSmells=0`, Duplicated Lines on New Code **`1,10 % <= 3,0 %`** via `.sonarcloud.properties` für Autoscan); PR `#2` & `main` ebenfalls `[✓ Passed]`.
  - **GitLab 6-Stage CI (`Pipeline #3150435481`):** **`6/6` `success`** (`index-and-guards`, `multi-graph-and-leontief-parity`, `rust-controller-and-crates-verify`, `telemetry-ipc-and-atlas-contracts`, `shadow-clean-index`, `security-and-release-gate`).
  - **CodeRabbit:** GitHub PR `#3` `coderabbiteu[bot]` aktiv (`0` `>300 files`-Skip dank `.coderabbit.yaml` `path_filters`); lokale CLI `RC=0` (`0` `>100 MiB`-Payload-Fehler; alle 5 Rust Fail-Closed-Funde in `769c61ed` behoben).
- **P0 GESCHLOSSEN — Azure `40.90.237.97` Live Cutover, `move.so` & Laufzeit (`0` DB-Resets, `NRestarts=0`):**
  - Clean Bundle (`release_pkg70_d7021805.bundle`, `verify-sync` `33/33` matched) unter `/opt/shadow/current -> /mnt/shadow-stage/Shadow1_d7021805` (`.venv -> /opt/shadow/releases/6c1a93d7/.venv`, `0` `203/EXEC`-Crash-Loops); Pre-Cutover-Backups (`/mnt/shadow-stage/Shadow1_6594f6ef`, `/usr/local/bin/shadow-rust-controller.bak_6594f6ef_20261203`, `/usr/local/bin/skry.bak_20261202`) intakt.
  - `/usr/local/bin/shadow-rust-controller` == `/proc/1197812/exe` SHA-256 **`d7f69a698745573b5ef710b1fc5d1edebd137fb8e2daa2ef239f7c9afaa733a6`**; `/opt/shadow/shared/grammars/move.so` SHA-256 **`fa01bd8598612b591de13ef3022a98eb7aabc6180e723e8ecd47ef611d10d96f`** (`_try_init_tree_sitter_move()` `Parser ok=True`).
  - Alle `6/6` Systemd-Units `active (running)` mit `NRestarts=0`: durchgehende Infra (`shadow-sui-local-fork :9005` `119,4h` / `9.809 MiB`, `shadow-arcadedb :2480` `105,9h` / `922 MiB`, `shadow-sui-9002-bridge :9002` `13,9h` / `21 MiB`) + Post-Cutover-Code-Dienste seit `2026-12-03 20:10:33 UTC` (nach `13,7h` Pre-Cutover-Soak): `shadow-rust-controller` (`PID 1197812`, `494 MiB`), `shadow-movy-orchestrator` (`PID 1197822`, `460 MiB`, `4` aktive `movy`-Worker gegen `:9005 --checkpoint 341905794`), `shadow-prometheus-exporter` (`PID 1197810`, `183 MiB`; `:9101` `520` Zeilen, **`0` NaN/Inf**, `kuzu_read_healthy_targets=11`, `fail_closed=0`, `pyth_usable=11`, `sbf_valid=1`, `sbf_rows=529`). Host: RAM `14.935 / 64.244 MiB` (`23,2 %`), `0` Swap; `:9002` & `:9005` HTTP/2 gRPC `200 / grpc-status: 0`.
- **P1 GESCHLOSSEN — Leontief Live-Differenzierung & Skry/MoveScanner/Sui-Prover:**
  - **Differenzierte Leontief-Priors (`0.2000`-Fallback geschlossen):** `/dev/shm/shadow_ipc/leontief_atlas_priors.sbf` (`80.047 B`, `529` Zeilen, gültiger 40B `SBF_END1` + SHA-256 Trailer) & `.arrow` (`839.810 B`, `529 × 38`): `min=0.000000`, `max=0.198000`, **`distinct=245`, `eq_0.20=0`, `gt_0.20=0`**; Live-Controller-Log bestätigt `sbf_e1_prior=0.1789` (`Aftermath`) & `0.1919` (`Scallop`).
  - **Frameworks (`11/11` aktiv `OK`):** `skry_movescanner_gate_status.json` `status=OK` (`6/6` Targets, `70` Violations); Voll-Audit `skry` `OK` (`49` Violations, `36` Fact-Dateien), `move-scanner` `OK`, `sui-prover 1.5.3` `OK` + `boogie_status=OK`, `movy v0.0.4` (alle `10` Subcommands + `7` Oracles), `revela`, `sui 1.84.2`, `knowdit`/`knowdit-parser`, `z3`, `cvc5`, `PARALLAX :9002/:9005`.
  - **6-Graph Leontief 11-Framework Audit (`/srv/shadow/prod/data/pkg70_audit_d7021805/pkg70_report_d7021805.json`):** `28` Pakete, `4.082` Funktionen, `306` (`7,5 %`) Red-Herring gedämpft, **`MRR=1.0` vs. `0.1667` (`6.0x`)**, `Recall@5=0.2174` vs. `0.0`, `Recall@10=0.4348` vs. `0.2174`.
  - **Strikte `E1 != E2 != E3`-Ehrlichkeit (`Gate A–D`):** `2` `E1_CANDIDATE` + `23` Skript-gemeldete `E2_TECHNICAL_PROOF`-Zeilen (`aftermath`, `C1`, Z3+cvc5 `sat`/`unsat`) werden ehrlich als **Template-SMT-korroborierte Audit-Kandidaten (`E1` / Skript-Ebene `E2_TEMPLATE_CORROBORATED`)** geführt — **keine** Bytecode-geerdeten `E2`-Beweise (nutzen `_SMT_TEMPLATE_BY_DEFECT` ohne `ConfirmedNonVacuous` Move-Bytecode-Replay oder `:9005` Patched-Control). **`E2` (Bytecode-geerdet) = `0`, `E3 = 0`, `core_loop_accepted = true`, `full_loop_accepted = false`**.

### Ehrliche Verbleibende Grenzen (P2 / Betriebs- & Scope-Grenzen)
- **P2 Infrastruktur — GCP `shadow-control` (`shadow-511912`):** Weiterhin blockiert durch `CONSUMER_SUSPENDED` (Billing deaktiviert).
- **Edge/LAN-Erreichbarkeit:** Jetson (`or@192.168.178.36` / `10.42.0.61`) und LAN-PC Neo4j (`192.168.178.41:7687`) vom aktuellen Off-LAN-Subnetz `10.59.22.218/16` (bzw. Neo4j aus Azure Cloud) nicht erreichbar.
- **Fail-Closed Externe Werkzeuge & Tier-C-Audit-Hinweis:** `cvlm` (`--version` Wrapper `OK`, Certora Prover Key fehlt / `BLOCKED_BY_MISSING_CERTORA_PROVER` bei `verify`), `ityfuzz` & `rex` fail-closed (`ABSENT`); Tier-C `ArcadeDB :2480` authentifiziert `HTTP 200` (`revision_consistency=CONSISTENT`, unauthentifizierter Probe `401`) und `LadybugDB` (`EMBEDDED_SYNCED`, Subprozess-CSR ehrlich als `SUBPROCESS_ERROR` / `csr_rows=0` gemeldet). Im Hot-Loop bleibt `SHADOW_ENABLE_PARITY_STORES=0` (`CAP32`), während der explizite Audit-Lauf alle 6 Graph-Systeme prüft.

---

## PKG-72 & PKG-73 + GCP-Migrationstooling Verifizierungsstand (2026-12-05, Commits `2f6d3d76` $\to$ `326bb815`)

- **Verifizierte Git-, Worktree-, Remote- & Qualitäts-Gate-Parität (`@verifier #86/#93/#104/#108 PASS`):**
  - `DEVELOPMENT` (`Shadow1`), `GATE_AND_CI` (`Shadow1-PKG28C-Uebergabe`), `origin` (GitHub), `gitlab` und Azure `/opt/shadow/current -> /mnt/shadow-stage/Shadow1_326bb815` synchron auf **`326bb815d14d169ad2fd13b4add5a237805717c7`** (`0` Dirty-Files; `check-protection` `28` lokale Crates + `pub mod monitor;`; `check-push-safety` `17` Commits, `max_blob=44,182,791 B < 50 MB`; `render_ai_ignores --check` `0` Probleme; `sonar analyze secrets` `0` Secrets).
  - **SonarQube PR `#3`:** **`[✓ Passed]`** (`analysisId=e66c4986-8740-4e37-bd18-818157f87823`, `bugs=0`, `vulnerabilities=0`, `0` critical/major; `3` nicht-blockierende MINOR `python:S1313` private LAN-IPs in `edge_memory/sync_unified_multi_graph.py:1736`).
  - **GitLab 6-Stage CI (`Pipeline #3155926793`):** **`6/6` `success`**; **CodeRabbit:** PR `#3` aktiv (`0` Skip-/Payload-Fehler).
- **PKG-72 (`2f6d3d76`, `@verifier #93 PASS`) & PKG-73 (`326bb815`, `@verifier #108 PASS`) Azure `40.90.237.97` Live Readback (`0` DB-Resets `F-28`, `NRestarts=0`):**
  - **Binaries & Backups:** `/usr/local/bin/shadow-rust-controller` == `/proc/2054512/exe` SHA-256 **`8a86e3bddf428e501a662490f17844e96bc6f33180c0fface3f5f1649b1f9f4f`** (Backup `.bak_2f6d3d76_20261205` `60a7bc05...` + `Shadow1_2f6d3d76` intakt); `/usr/local/bin/movy` SHA-256 **`7dd159eef3307d581092e63e78a0dff923ca47a58b27ba28cf034a22db055c78`** (Backup `movy.bak_pre_2f6d3d76` `2e081415...`); `/dev/shm/shadow/master_env.bin` (`9,5 MiB`) im RAM-Disk gestagt.
  - **Runtime, `6/6` Worker & `:9101` (`6/6` Systemd-Units `active/running`, `NRestarts=0`):** `shadow-sui-local-fork` (`PID 3274814`, up seit `2026-11-28`, `MemoryMax=18 GiB`), `shadow-arcadedb` (`PID 1108257`), `shadow-sui-9002-bridge` (`PID 2946822`), `shadow-prometheus-exporter` (`PID 2054510`), `shadow-movy-orchestrator` (`PID 2054514`, `MemoryMax=40 GiB`), `shadow-rust-controller` (`PID 2054512`). **`6/6` `movy`-Worker aktiv** (`97,8 %` usr auf 8 vCPU), RAM `15.052 / 64.244 MiB` (`0` Swap); `:9002` & `:9005` gRPC v2 `HTTP/2 200 / grpc-status: 0`; `:9101` **`shadow_pyth_usable_targets=12`** (`unusable=0`), **`shadow_kuzu_read_healthy_targets=12`** (`fail_closed=0`), `kuzu_l2_index_complete=1`, **`0` NaN/Inf**; **`0` Offline-LAN-Stalls** (`<200 ms` Circuit-Breaker).
  - **Closed-Loop, UCB1 & Domain-Knowledge Live-KPIs:** `HOLD_GUARDRAIL_UNGROUNDED` von `87,4 %` auf **`0,00 %`** (`0/45` Receipts in PKG-72, `0` in PKG-73), alle `9` UCB1-Arme live gezogen, `string_tools` `PrecisionLoss` FP-Filter (`skipped_fp=456`), `5/5` Knowledge-Stores + `82` DOM-Patterns + `1.188` Group-1 + `30` Defektklassen + `8` Couplings + `10D SignedU256` live geladen (`23:57:48 UTC`), `[E1->E2 DisjointDispatch]` (`Knowdit_Semantics -> Z3_cvc5_SMT`, `disjoint=true`, `:9005`), differenzierte Priors (`0.1788`/`0.1809`), `ipc_kuzu_writeback_edges` **`3.868` gedraint** (`3` pending), `ipc_cross_protocol_ptb_seeds` **`421`**, `kuzu_l2_w1_w10.arrow` `13.753` Zeilen (`4,88 MB`), `movy_controls_with_vk` `4/35`.
  - **Strikte `Gate A–D` Evidenz (`E1 != E2 != E3`):** `ipc_validation_queue`: `9.132` `UNPROVEN/NONE`, **`pending_with_2plus_bits=[]`** (`0` Gate-B-Maskenverletzungen); `triplet3` `kriya::spot_dex::swap_token_x:410` (reverted `E1`) & `bucket` `buck.move:69,85` (`E1_CANDIDATE`) ehrlich eingestuft; **`E2` (Bytecode-geerdet) = `0`, `E3 = 0`, `core_loop_accepted = true`, `full_loop_accepted = false`**.
- **GCP-Migrationstooling (`ersin.basar@web.de`, `#97`):** `scripts/cloud_migration/migrate_to_ersin_gcp.py` + `align_canonical_bq_views_and_tvfs.py` + `test_migrate_to_ersin_gcp.py` (`7/7` pytest, `--dry-run` `READY_FOR_APPLY` über `97` live lesbare `shadow-9cd16-513712` BQ-Tabellen [`896.481` Zeilen / `407,5 MB`] + `662` lokale Mirror-Dateien [`164,76 MB`]). Live-Anwendung wartet explizit auf Owner-Login `gcloud auth login ersin.basar@web.de` + offenes Billing-Projekt (`shadow-511912` bleibt P2 `CONSUMER_SUSPENDED`).
- **Ehrliche nicht-blockierende Folgepunkte (`#108`):** (a) `Knowdit_Semantics`-Alias in `normalize_witness_tool_and_family` ergänzen (damit `primary_tool`/1-Bit-Maske statt `('Unknown','unknown',mask=0)` gesetzt wird); (b) Azure `kuzu_cpg.db` enthält derzeit `0` `CpgNode`/`CpgVectorNode`-Zeilen (`kuzu_cpg_projection.arrow` `2.746 B` Schema-only); (c) `staged_stateful_oracles=0` / `staged_spec_proves=0` auf `Aftermath::oracle_config` fail-closed mangels passender lokaler `.move`-Struct-Quelle.

---

### § 37.6 Statusbehauptungen 06.11.2026 – Abgleich (PKG-74)

Im Rahmen des Capability-Recovery-Audits vom 2026-12-06 ([`docs/reports/2026-12-06-capability-recovery-audit.md`](../../reports/2026-12-06-capability-recovery-audit.md)) wurden die historisch zirkulierenden Statusaussagen aus der Phase um den 06.11.2026 gegen den realen Code-, Daten- und Infrastrukturbestand abgeglichen:

| Behauptung (Stand 06.11.2026) | Beleg (path) | Status | Details & Begründung |
| :--- | :--- | :---: | :--- |
| **Movy Crate-Patches:** `grpc.rs`, `env.rs`, `concolic.rs` | `external_frameworks/movy/crates/movy-fuzz/src/mutators/arg.rs:9,166`<br>`external_frameworks/movy/crates/movy-fuzz/src/solver.rs`<br>`crates_movy_adapted/movy_adapter_smt/src/lib.rs` | **belegt** | Concolic-Branch-Inversion und SMT-Solving sind im Movy-Kern nativ vorhanden. Der Verdacht auf Fähigkeitsverlust gegenüber Belobog ist **widerlegt**. TreeTracer ist Movy-nativ (`movy sui trace-tx`). |
| **BigQuery-Zeilenzahlen:** `373.740`, `12.447`, `1.217`, `4.060`, `796`, `5.009`, `4.749`, `4.344`, `1.921`, `9` | `data/corpus/function_defect_eval_space_373740.jsonl.gz`<br>`data/cloud_results_backup/bigquery/*.json`<br>`data/memory/kuzu_db` (`MissionTripletNode`: 796) | **belegt (live 2026-12-06, Datenstand 04.11.)** | Read-only per `bq show` (Tabellen-Metadaten `numRows`, kein Job) im Projekt `shadow-9cd16-513712`, Konto `Ersin-basar@gmx.de`: alle 11 Zahlen exakt bestätigt (`373740/12447/1217/4060/796/5009/4749/4344/1921/1921/9`), `lastModifiedTime` 2026-11-04. Zusätzlich: `domain_group3_calibration_pairs=16`, `cpg_nodes=36`, `cpg_edges=27`, `verified_bounties=63`, `unified_v4_finding_candidates=11`. Dataset `shadow_asi_arch`: 95 Tabellen + 8 Views. **Grenze:** Zeilenzahlen belegen Datenbestand, nicht E2/E3; `bigquery.jobs.create` fehlt im Projekt (keine Queries). |
| **GCP Master-VM Telemetrie:** `34.107.93.237` ONLINE, 64 GB RAM, 8 vCPU | `config/gcp-targets.json`<br>`docs/reports/storage-jetson-vm-buckets-historical-forensics-2026-11-15.json` | **unbelegt** | Nicht reproduzierbar. Projekt `shadow-511912` ist suspendiert (Billing inaktiv). Der aktive Produktivbetrieb läuft Standalone auf Azure `40.90.237.97` (`326bb815`). |
| **„0 % Mocks“** (Vollständige Mock-Freiheit) | `rust_controller/src/result_schema.rs`<br>`docs/coordination.json`<br>Azure `:9101` Telemetrie (`ipc_validation_queue`: 9.132 UNPROVEN) | **widerlegt / unbelegt** | Zwar sind Unit-Test-Mocks von Produktivpfaden getrennt, aber der Stand **`E2 = 0` und `E3 = 0`** belegt, dass bisher kein geschlossener Bytecode-Beweis durchgelaufen ist. Ungrounded Vorstufen und Dummy-Pfade existierten. |
| **„8 reale Upstream-Schwachstellen verankert“** | `docs/reports/2026-12-06-capability-recovery-audit.md`<br>`rust_controller/src/result_schema.rs` | **unbelegt** | Als `E2`/`E3`-Nachweis unbelegt. Es gilt strikt **`E2 = 0`, `E3 = 0`, `full_loop_accepted = false`**. Die 8 Funde stammen aus statischen Katalogzeilen/E1-Kandidaten, nicht aus verifizierten Live-Replays. |
| **Neo4j Dual-Graph (`:7687`):** PC `192.168.178.41:7687` aktiv im Closed Loop | `scripts/shadow_pc_node.py:195`<br>Antigravity Board B2/B3 (`a30795c5`) | **widerlegt** | Port `:7687` ist offen, aber die Verbindung scheitert an `Unauthorized: missing key 'scheme'` (fehlendes Basic-Auth-Token). Im Controller existieren keine deterministischen Leser (Tier-C Store-Only). |
| **OpenClaw Gateway:** `:18789` vs. `:18790` | `docs/reports/2026-12-06-capability-recovery-audit.md` (r7)<br>`C:\Users\User\.openclaw\openclaw.json` | **belegt / präzisiert** | Port `18789` ist AUS / inaktiv (`Connection refused`). Das Live-Gateway läuft verifiziert auf Port **`18790`** (PID 17244, HTTP 200 `/health`), konfiguriert ausschließlich mit `shadow-foundry/gpt-6.2-astra` und `model-router`. |

---

### § 37.7 PKG-75 & PKG-76 Verifizierter Live-Stand (`2026-12-06`, `d37939dd` $\to$ `f69979fd`)

- **Code & CI (`CAP32–CAP37`, `61+11` pytest, `5/5` Rust `pkg75_p0_regressions`):** Multi-Offensive Sparse-Leontief (gewichtete Fn-Kanten statt uniformem `0.18`-Ring, `O(n)` `solve_sparse_max_plus_tropical`, LTP/LTD-Trennung, persistentes Fixed-Share-Hedge, `kuzu_db`-Fallback in `kuzu_cpg_engine.py`), Safe-Rust P0-Fixes (`sui 1.84.2` `--offline`-Retry, `resolve_gate_a_shared_objects_dir()`, `AntiLoopCircuitBreaker`, `FiveWindowAccumulator`, `BitVectorProjection`), `17`-Protokoll-Exporter (`:9101`) & `S8707`-Pfad-Guard. **GitHub CI `#47646529533`:** `4/4` grün (`rust-workspace`, `rust-movy-adapters`, `rust-controller`, `python`) + `Clean Index Gate` grün; **GitLab CI `#3160395356` (`#95`):** `6/6` `success`.
- **Azure `40.90.237.97` Live Canary Cutover (`/opt/shadow/current -> /mnt/shadow-stage/Shadow1_d37939dd`):** Binary SHA-256 `586b2df3918e1fc94c3e42d1c3cf962827676b658cfa141cc8beb635e180c037` (Backup `.bak_326bb815_20261206` `8a86e3bd...`), `6/6` Dienste `active` (`NRestarts=0`), `6/6` Movy-Worker, `17/17` `:9101` Metriken (`0` NaN/Inf). Live-Readback nach `sync_unified_multi_graph.py`: **`leontief_atlas_priors.arrow` = `1.806` Zeilen / `281` verschiedene Priors (`0.0..0.198`)**, live im Controller differenziert (`0.0816` vs. `0.1949`), **`kuzu_cpg_projection.arrow` = `28.762` Zeilen** (vorher `576`), **`[Gate-A DOF]` = `validated=3 rejected=0`** (vorher `0`), defekte Symlinks `63 -> 9`.
- **Jetson (`192.168.178.36`) & PC (`192.168.178.41`, WAN `195.14.216.165`):** Jetson CUDA `13.2` + **NVIDIA Warp `1.21.0.dev0`** + `cuSPARSE` FP64 live verifiziert (`196` Domain-Gap-Knoten, `warp_used=true`, `Linf <= 8.74e-10`, `check_snapshot.py == PASS`) und per Laptop-Brücke nach Azure `/dev/shm/shadow_ipc/jetson/` gestreamt. Ubuntu PC `192.168.178.41` (`Neo4j 5.26.0` `:7474/:7687`, SSH `:22`) auf LAN offen; externe WAN-IP `195.14.216.165` hat Ports `7687/7474/22` von Azure geschlossen (Router/NAT) — Anbindung erfolgt sicher über Reverse-SSH-Tunnel vom Laptop (`STAGE-17 §5`) + Owner-`NEO4J_PASSWORD`.
- **Evidenzstand:** **`E2 = 0`, `E3 = 0`, `core_loop_accepted = true`, `full_loop_accepted = false`** (getrennter Mainnet-State-Fork `:9002` vs. gepatchter `:9005` bleibt offener nächster Schritt).


