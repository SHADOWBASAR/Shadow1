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
| **Stufe 16 (Aktiv)** | `PKG-68..71` | `CAP32–CAP37` | `PKG-68/69` live auf Azure (`0,09 ms` `.sbf`, `4,39 ms` SQLite-WAL); **`PKG-70/71`:** Gate-A-Checkpoint-Fix, Byte-Digest-Prüfer, `15`-Ordner Clean-Index, `>100 MB` Git-Entflechtung, Fast-Forward `GATE_AND_CI` & Azure Staging (`move.so` + Release-Build) |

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

## PKG-70 Verifizierungs- & Restlücken-Stand (2026-12-01)

### Real Implementierter Stand (Commit `6058a527`)
- **Architektur & Planung:** Pläne v15.0 in `CAP32-37` konsolidiert, `STAGE-16` formal aufgenommen.
- **Tree-Sitter:** Tree-Sitter PyCapsule Load-Unterstützung (`move.so`) und Deklaration (>=0.23) implementiert.
- **Staging Test-Status:** `116/116` Tests auf Azure Staging durchgelaufen. `cargo build --release` für Controller erfolgreich.

### Konkrete Gap-Liste / Restlücken

**P0-Blocker (Cutover & CI-Gate)**
- **Azure Staging Crash-Loops:** Fehlender `.venv`-Symlink auf dem Ziel (`/mnt/shadow-stage/Shadow1_6594f6ef/.venv`) führt zu `203/EXEC`-Loops für Orchestrator und Prometheus-Exporter.
- **SonarQube Quality Gate [✗ Failed]:** `pythonsecurity:S8707` (Path Traversal in CLI-Argumenten) in `render_ai_ignores.py` und `run_full_system_audit_6graphs_leontief_11frameworks.py`. Code Duplication (6.5%) zu hoch.
- **CodeRabbit Limit:** Blockiert bei `rust_controller/src/framework_adapters.rs` durch >100MiB Payload.

**P1-Wirkungs-Lücken (Live-Execution & Verifikation)**
- **Skry / Sui-Prover Abbrüche:** Live-Fehler bei `Skry_Datalog_CPG` (Code 1) und `Sui_Move_Prover` im Azure-Umfeld.
- **Leontief-Live-Feedback:** Eingeschränkte Solver-Rückkopplung, Controller fällt auf `0.2000` Default-Priors zurück. 

**P2-Blocker (Infrastruktur)**
- **GCP-Suspend-Hinweis:** Vollständige Blockade der Ausführung auf GCP (`shadow-control`) durch `CONSUMER_SUSPENDED`.
