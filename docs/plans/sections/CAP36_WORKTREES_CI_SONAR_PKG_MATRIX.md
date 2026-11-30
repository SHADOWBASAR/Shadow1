## Kapitel 36: Strikte 5-Ebenen-Trennung (`DEVELOPMENT` / `DEBUG` / `GATE_AND_CI` / `STAGING` / `PRODUCTION`), Worktree-Aufbau, Clean-Index-Allowlist, GitHub/GitLab/SonarQube-Gates & Lückenlose `PKG-01..71`-Harmonisierungsmatrix (`v14.0`)

> **Modulare Einzeldatei für gezielten O(1)-Agenten-Load:** [`docs/plans/sections/CAP36_WORKTREES_CI_SONAR_PKG_MATRIX.md`](docs/plans/sections/CAP36_WORKTREES_CI_SONAR_PKG_MATRIX.md)  
> **Zugehörige Verträge & Konfigurationen:** [`config/environments.json`](config/environments.json) &bull; [`schemas/environments_and_worktrees.schema.json`](schemas/environments_and_worktrees.schema.json) &bull; [`config/index_allowlist.json`](config/index_allowlist.json) &bull; [`.gitlab-ci.yml`](.gitlab-ci.yml) &bull; [`.github/workflows/ci.yml`](.github/workflows/ci.yml) &bull; [`sonar-project.properties`](sonar-project.properties)

### § 36.1 Strikte Trennung von Entwicklung, Debug, Gate/CI, Staging, Produktion & Referenz + Worktree-Aufbau

Damit nie wieder ungetestete Änderungen, alte `.json`-Artefakte oder laufende SQLite-WAL-Dateien zwischen Entwicklung, Debug und Cloud-Produktion vermischt werden, gilt verbindlich diese **6-Zonen-Architektur** ([`config/environments.json`](config/environments.json)):

| Ebene / Zone | Kanonischer Pfad & Host | Branch / Zustand | Erlaubte Operationen | Strikt Verboten (`Fail-Closed`) |
| :--- | :--- | :--- | :--- | :--- |
| **1. `DEVELOPMENT`** | `C:/Users/User/Desktop/Shadow1` (Windows Desktop) | `feat/movy-01-06-integration` (`1` aktiver Writer pro Datei-Claim) | Code-/Schema-/Plan-Edits, schnelle lokale Unit-Tests (`pytest`, `cargo test --lib`), `render_ai_ignores.py` | **Kein** direktes `scp`/`rsync` uncommitteter Tarballs auf Produktiv-VMs; **kein** Commit von `.db`/`.sqlite3-wal`/`.arrow`/`.bundle` |
| **2. `DEBUG` (Ephemeral)** | `C:/Users/User/.gemini/antigravity/brain/<conv-id>/scratch/` lokal bzw. `/tmp/shadow-debug-<run>` / `SHADOW_ISOLATED=1` auf Staging | Isolierte Diagnose-Läufe (`?mode=ro` auf DBs) | Einmal-Diagnoseskripte, Log-Auswertung, trockene Reproduktion einzelner Seeds | **Niemals** Debug-Outputs nach `docs/`, `data/knowledge/` oder `/srv/shadow/prod` schreiben; **niemals** Status-JSONs bei bloßer Diagnose ändern |
| **3. `GATE_AND_CI`** | `C:/Users/User/Desktop/Shadow1-PKG28C-Uebergabe` + GitHub PR `#2`/`#3` + GitLab MR `!2` + SonarCloud + CodeRabbit | Sauberer Verifikations-Worktree (`git worktree`) | Vollständiger Vorab-Check (`gitops_guard.py`, `sonar quality-gate`, 5-Stage GitLab CI, GitHub Actions) | **Keine** uncommitteten Experimente; Promotion nach Staging erst bei `100 %` grünen Gates |
| **4. `STAGING_AZURE`** | `40.90.237.97:/mnt/shadow-stage/Shadow1` (Azure `Standard_E8ds_v4`) | Kanonisches `git bundle` + `sync-manifest` | Linux-Release-Build (`cargo build --release`), `move.so`-Bau, `verify-sync` SHA-256-Prüfung, Canary-Test | **Kein** Überschreiben von `/opt/shadow/current` ohne bestandenen Staging-Smoke-Test & Backup-Symlink |
| **5. `PRODUCTION` (4 Knoten)** | **Azure:** `/opt/shadow/current` $\to$ `/opt/shadow/releases/<id>`, Daten `/srv/shadow/prod`<br/>**GCP:** `shadow-control:/mnt/disks/shadow-data/Shadow1_release`<br/>**Jetson GPU:** `or@192.168.178.36:/home/or/shadow1` (`CUDA 13.2`)<br/>**LAN-PC:** `192.168.178.41:7687` (`Neo4j 5.26`) | Atomarer Release-Symlink + `systemd` Services | Produktive `24/7`-Verifikation; Promotion ausschließlich per Backup + atomarem `ln -sfn` + `/proc/<pid>/exe`-SHA-256-Readback | **0** Live-Code-Edits auf Produktivpfaden; **0** DB-Resets (`F-28`); **0** Mainnet-Transaktionen |
| **6. `PROTECTED_REFERENCE`** | `C:/Users/User/Desktop/Shadow1-main` (`main` @ `0ab16baa`) + Azure `/srv/shadow/ref` (`move_targets`, `checkpoint_full`) | Strikt Read-Only (`F-28`) | Referenzabgleich, unveränderliche `.mv`-/Checkpoint-Lesung | **Jegliche** Mutation ohne ausdrückliche Owner-Freigabe |

#### Reproduzierbarer Git-Worktree-Prüf- & Aufbauablauf (ohne Datenverlust)
1. `git -C C:/Users/User/Desktop/Shadow1 worktree list` prüft die drei lokalen Worktrees (`Shadow1` [`DEVELOPMENT`], `Shadow1-PKG28C-Uebergabe` [`GATE_AND_CI`], `Shadow1-main` [`PROTECTED_REFERENCE`]).
2. **Sichere Bereinigung der historischen Groß-Blobs vor dem nächsten Remote-Push (`GH001`-Schutz):** Im älteren lokalen Commit `1e13e487` (vor unserer sauberen 2-Stream-Trennung `236bdd91` + `66583ab8`) wurden versehentlich `artifacts/ref-run-2026-11-18/jetson_ro_backup/memory/kuzu_db` (`257,35 MB`), `sync_delta_log.jsonl` (`124,42 MB`) und `artifacts/release_stage7_670edf13.bundle` (`61,6 MB`) in den Git-Index aufgenommen. Vor einem `git push` nach GitHub/GitLab werden diese Blobs ausschließlich aus der lokalen Commit-Range `52813a8c..HEAD` mittels `git rm --cached` (unter **100 % Erhalt der Dateien auf der Festplatte gemäß `F-28`**!) herausgelöst und mit `python scripts/release/gitops_guard.py check-push-safety --root . --range 52813a8c..HEAD` (`0` Blobs `> 50 MB`) verifiziert.
3. Danach wird `Shadow1-PKG28C-Uebergabe` (`GATE_AND_CI`) ausschließlich per sauberem Fast-Forward/Checkout auf den geprüften Gate-Commit gehoben — niemals durch manuelles Dateikopieren.

---

### § 36.2 Clean-Index-Governance (`config/index_allowlist.json`), `archive/legacy_pre_pkg70/` & Die `6` Zentralen Schemata

1. **Verbindliche Regel für Legacy-Artefakte & `.json`-Dateien:**
   - Historische Vor-`PKG-70`-Berichte und lose Alt-JSONs liegen isoliert unter [`archive/legacy_pre_pkg70/`](archive/legacy_pre_pkg70/) (Commit `236bdd91`) und werden **niemals** von produktiven Controllern oder Agenten als Ist-Status gelesen.
   - `ALL_56_VERIFIED_FINDINGS.json` bleibt dauerhaft als **ungültig zurückgewiesen** (`Rule 8` / `Rule 9` / `Gate A`).
   - Laufzeit-Statusdateien ([`docs/coordination.json`](docs/coordination.json), [`docs/progress.json`](docs/progress.json)) dürfen **nur** nach real verifizierter Paket-Abnahme durch den Single-Writer aktualisiert und sofort mit `python -m json.tool` + `gitops_guard.py check-protection` validiert werden.
2. **KI-/Editor-Index-Steuerung über [`config/index_allowlist.json`](config/index_allowlist.json) (`render_ai_ignores.py`):**
   - `.aiexclude`, `.geminiignore` und `.cursorignore` werden deterministisch aus `config/index_allowlist.json` generiert (`0` Probleme im Check).
   - **Gezielte nächste Präzisierung (`PKG-70D`):** Damit KI-Editoren alle produktiven Kognitions-/Vertragsordner sehen, ohne `800+ MB` Altlasten zu indexieren, wird `include_dirs` kontrolliert (inkl. Anpassung von `tests/test_index_allowlist.py`) um `adapters`, `agents`, `config`, `edge_memory`, `research`, `schemas`, `scripts` erweitert und `exclude_dirs` um `archive`, `external_frameworks/belobog`, `external_frameworks/deepbookv3`, `external_frameworks/sui-lending-protocol` sowie `docs/plans/antigravity-20261124` geschärft.
3. **Alle `6` verbindlichen Verträge in [`schemas/`](schemas/README.md):**
   - [`sbf_v1_priors.schema.json`](schemas/sbf_v1_priors.schema.json) (`SHADOW_SBF_V1` Binärvertrag + 5 Guards),
   - [`arrow_ipc_5streams.schema.json`](schemas/arrow_ipc_5streams.schema.json) (`ARROW1` File v2 vs. `0xFFFFFFFF` IPC Stream),
   - [`sqlite_ipc_bus_8tables.sql`](schemas/sqlite_ipc_bus_8tables.sql) (`STRICT` WAL-DDL + `?mode=ro` Telemetrie-View),
   - [`kuzu_l2_shm_index.schema.json`](schemas/kuzu_l2_shm_index.schema.json) (`query_pages_truncated == []` + `corpus_sha256`),
   - [`protocols_17_targets.schema.json`](schemas/protocols_17_targets.schema.json) (`17` Sui-Protokolle V1/V2 + `4` Zero-Mock Oracles),
   - [`environments_and_worktrees.schema.json`](schemas/environments_and_worktrees.schema.json) (`DEVELOPMENT != GATE_AND_CI != STAGING != PRODUCTION != PROTECTED_REFERENCE`).

---

### § 36.3 Vollständige CI/CD-, GitLab-5-Stage-, GitHub-Actions-, SonarQube- & CodeRabbit-Prüfarchitektur

Jeder Release-Kandidat durchläuft vor einem Staging-/Produktions-Rollout **4 unabhängige Qualitäts- & Sicherheitsinstanzen**:

1. **GitHub Actions ([`.github/workflows/ci.yml`](.github/workflows/ci.yml), [`frameworks-smoke.yml`](.github/workflows/frameworks-smoke.yml), [`shadow-clean-index.yml`](.github/workflows/shadow-clean-index.yml)):**
   - **Job `python`:** Deterministischer Source-Index (`build_system_index.py --strict-python`), Offline-Graph-/Scheduler-/MCP-/SMT-Testsuite + `coverage.xml`-Artefakt für SonarQube.
   - **Job `rust-workspace`:** `cargo check --locked --workspace` & `cargo test --locked --workspace --all-targets`.
   - **Job `rust-controller`:** Mit echtem `z3`-Solver (`12` Integrations-Testsuiten inkl. `grpc_replay_guardrails`, `movy_guardrails`, `math_recovery`, `test_4d_search_space_and_ucb1`).
   - **Job `rust-movy-adapters`:** Testet alle `7` Crates in `crates_movy_adapted/Cargo.toml`.
   - **Workflow `shadow-clean-index.yml`:** Prüft `render_ai_ignores.py --check` + `tests.test_index_allowlist`.
2. **GitLab 5-Stage Verification Pipeline ([`.gitlab-ci.yml`](.gitlab-ci.yml), `antifalse-group/Shadow1` MR `!2`):**
   - `index-and-guards` (`gitops_guard.py check-protection` & `check-doc-integrity` + `coverage.xml`),
   - `multi-graph-and-leontief-parity` (installiert reales `kuzu==0.11.3`, `real-ladybug==0.15.3`, `arcadedb==26.11.1.post3`, `pyarrow==20.0.0` und fährt `graph_engine_parity_smoke.py` + Leontief/Supra-DIIM/HDC-Tests),
   - `rust-controller-and-crates-verify` (`rust:bookworm` + `z3`, prüft alle `28` lokalen Crates + `rust_controller --lib`),
   - `telemetry-ipc-and-atlas-contracts` (`test_release_learning.py`, `test_pyth_price_info_reader.py`, Read-Only Prometheus Exporter),
   - `security-and-release-gate` + `shadow-clean-index` (JSON-Schema-Validierung aller Configs/Schemas + Allowlist-Manifest).
3. **SonarQube Cloud & Lokale CLI-Vollintegration ([`sonar-project.properties`](sonar-project.properties), Projekt `SHADOWBASAR_Shadow1`):**
   - Deckt **alle produktiven Rust-, Python- und IaC-Pfade** ab (`rust_controller/src,crates,crates_movy_adapted,adapters,agents,external_frameworks/movy/crates,src/sui_audit_workflow,edge_memory,research,scripts,bicep,terraform`), liest `coverage.xml` ein und schließt `external_frameworks/belobog/**` sowie `artifacts/**` sauber aus.
   - **Verifizierter Live-Status:** `sonar quality-gate status -p SHADOWBASAR_Shadow1` (Main sowie `--pull-request 2` und `--pull-request 3`) steht auf **`[✓ Passed]`**. Auf Staging/CI kann zusätzlich `sonar-scanner` vor jedem Release-Bundle als verpflichtender Pre-Cutover-Check laufen, ohne auf den Produktiv-VMs unnötig RAM zu binden.
4. **CodeRabbit (`.coderabbit.yaml`) & Azure DevOps (`shadowbug/shadow`):**
   - Automatisches PR-Diff-Review gegen Security-/Concurrency-/Rust-Ownership-Fehler vor Merge in `GATE_AND_CI`.

---

### § 36.4 Lückenlose `PKG`- & `STAGE`-Harmonisierungsmatrix (`PKG-01..28C` $\to$ `PKG-29..43` $\to$ `PKG-44..71` / `STAGE-1..16`)

Diese Matrix löst die historische Nummerierungslücke zwischen der frühen Paketserie (`bis PKG-28C`), den Zwischen-Audits (`PKG-29..43`) und den modularen Ausführungsstufen (`STAGE-1..16` / `PKG-44..71`) eindeutig auf:

| Entwicklungs-Epoche | Pakete (`PKG-*`) | Zugeordnete Datei in [`docs/plans/stages/`](docs/plans/stages/README.md) / Nachweis | Kerninhalt & Verifizierter Status |
| :--- | :--- | :--- | :--- |
| **Epoche I — Grundaufbau & Schwarm-Übergabe** | **`PKG-01 .. PKG-28C`** | [`docs/reports/PKG-28C-SCHWARM-UEBERGABE.md`](docs/reports/PKG-28C-SCHWARM-UEBERGABE.md) & Kapitel `1–31` in `implementation_plan.md` | Aufbau `rust_controller`, `28` lokale Crates (`F-27`), Zero-Belobog `Movy v0.0.4` (`31` Patches), Kùzu L2 `W1..W10`, PARALLAX `:9002/:9005`, Gate `A–D` — **ABGESCHLOSSEN** |
| **Epoche II — Konsolidierungs- & Testpakete** | **`PKG-29 .. PKG-43`** | Verankert in `tests/test_pkg30_*`, `test_pkg31_*`, `test_pkg39_*`, `test_pkg40_*` & `rust_controller/tests/pkg33_*` | Multi-Graph-Arrow-Tests (`PKG-31`), Live-Leontief/Anti-FP (`PKG-30/32`), PARALLAX Drain (`PKG-33`), Zero-JSON Supra-DIIM & HDC (`PKG-39`), 5-Checker-Selbsttest (`PKG-40`) — **IN REGRESSIONSSUITE VERANKERT** |
| **Stufe 1** | **`PKG-53`** | [`STAGE-1-PKG-53-foundation-and-schemas.md`](docs/plans/stages/STAGE-1-PKG-53-foundation-and-schemas.md) | `6` zentrale Schemata in `schemas/`, `config/environments.json`, Worktree-Trennung — **ABGESCHLOSSEN** |
| **Stufe 2** | **`PKG-48`** | [`STAGE-2-PKG-48-branch-shm-and-ci.md`](docs/plans/stages/STAGE-2-PKG-48-branch-shm-and-ci.md) | Atomarer SHM-Fix (`ERR-BUS-03`) & reale 5-Stage GitLab CI — **ABGESCHLOSSEN** |
| **Stufe 3** | **`PKG-49`** | [`STAGE-3-PKG-49-protocols17-and-oracles.md`](docs/plans/stages/STAGE-3-PKG-49-protocols17-and-oracles.md) | `17` Sui-Protokolle `.mv`/Revela-Hydrierung & `4` Zero-Mock Oracles (`149B` Pyth) — **ABGESCHLOSSEN** |
| **Stufe 4** | **`PKG-45A/B`** | [`STAGE-4-PKG-45-multigraph-and-arrow.md`](docs/plans/stages/STAGE-4-PKG-45-multigraph-and-arrow.md) | Arrow-Stream- vs. Arrow-File-Trennung (`ERR-BUS-01`) & 6-Engine Multi-Graph — **ABGESCHLOSSEN** |
| **Stufe 5** | **`PKG-46`, `PKG-52`** | [`STAGE-5-PKG-46-52-nonlinear-solvers-and-crates.md`](docs/plans/stages/STAGE-5-PKG-46-52-nonlinear-solvers-and-crates.md) | Aktive nichtlineare Solver ($t \to t+1$), kanonischer SBF/Arrow-Encoder & Crate-Verdrahtung — **ABGESCHLOSSEN** |
| **Stufe 6** | **`PKG-47`, `PKG-51`** | [`STAGE-6-PKG-47-51-movy-smt-parallax-igs.md`](docs/plans/stages/STAGE-6-PKG-47-51-movy-smt-parallax-igs.md) | `--extra-sources`, `AdaptiveInvariantMutation` $\to$ SMT, Inline `:9005` Drain & `IG/s` — **ABGESCHLOSSEN** |
| **Stufe 7** | **`PKG-44`** | [`STAGE-7-PKG-44-gate-ci-and-dual-vm-cutover.md`](docs/plans/stages/STAGE-7-PKG-44-gate-ci-and-dual-vm-cutover.md) | Clean Gate Commit, GitHub/GitLab/Sonar PR `#3` grün & Dual-VM-Cutover — **ABGESCHLOSSEN** |
| **Stufe 8** | **`PKG-54`** | [`STAGE-8-PKG-54-gcp-17protocols-grpc-graphql-pyth-skry-knowdit.md`](docs/plans/stages/STAGE-8-PKG-54-gcp-17protocols-grpc-graphql-pyth-skry-knowdit.md) | `17/17` Protokolle, Pyth `12/12` nutzbar, `Skry`/`Knowdit` Live-Gate — **ABGESCHLOSSEN** |
| **Stufe 9** | **`PKG-55`** | [`STAGE-9-PKG-55-offensive-leontief-373k-combospace-closed-loop.md`](docs/plans/stages/STAGE-9-PKG-55-offensive-leontief-373k-combospace-closed-loop.md) | `373.248` Funktions-Defekt-Suchraum & Hebbian-Sheaf-Leontief Closed-Loop — **ABGESCHLOSSEN** |
| **Stufe 10** | **`PKG-56A/B`** | [`STAGE-10-PKG-56-6graph-gating-pc-neo4j-jetson-gpu-offload.md`](docs/plans/stages/STAGE-10-PKG-56-6graph-gating-pc-neo4j-jetson-gpu-offload.md) | 6-Graph-Paritäts-Gate inkl. LAN-PC Neo4j & Jetson CUDA `13.2` (`9,29 ms`) — **ABGESCHLOSSEN** |
| **Stufe 11** | **`PKG-57`** | [`STAGE-11-PKG-57-swarm-sonar-ci-4node-rollout.md`](docs/plans/stages/STAGE-11-PKG-57-swarm-sonar-ci-4node-rollout.md) | SonarQube/GitHub/GitLab-Gate & 4-Knoten-Rollout — **ABGESCHLOSSEN** |
| **Stufe 12** | **`PKG-58`, `PKG-59`** | [`STAGE-12-PKG-58-59-live-daemon-recombiner-and-e3-ptb-replay.md`](docs/plans/stages/STAGE-12-PKG-58-59-live-daemon-recombiner-and-e3-ptb-replay.md) | Live-Daemon-Rekombinator & `:9005` BCS `TransactionData::V1` Move-VM-Receipts — **ABGESCHLOSSEN** |
| **Stufe 13** | **`PKG-60`, `PKG-61`** | [`STAGE-13-PKG-60-61-sonar-debug-abi-ptb-4node-oc-full.md`](docs/plans/stages/STAGE-13-PKG-60-61-sonar-debug-abi-ptb-4node-oc-full.md) | Sonar-Bereinigung, ABI-geprüfte PTB-Synthese & OpenClaw-Vollkopplung — **ABGESCHLOSSEN** |
| **Stufe 14** | **`PKG-62 .. PKG-64`** | [`STAGE-14-PKG-62-64-graph-analytics-movy-prior-onchain-ptb.md`](docs/plans/stages/STAGE-14-PKG-62-64-graph-analytics-movy-prior-onchain-ptb.md) | Live-Graph-Analytics, `--privilege-functions` Movy-Prior & On-Chain-PTB-Kopplung — **ABGESCHLOSSEN** |
| **Stufe 15** | **`PKG-65 .. PKG-67`** | [`STAGE-15-PKG-65-67-gcp-knowdit-leontief-action-movy17-splitcoins.md`](docs/plans/stages/STAGE-15-PKG-65-67-gcp-knowdit-leontief-action-movy17-splitcoins.md) | `[GraphActionLoop]` aus Knowdit/Leontief, `17`-Protokoll-Rotation & `SplitCoins`-PTB — **ABGESCHLOSSEN** |
| **Stufe 16 (Aktiv)** | **`PKG-68 .. PKG-71`** | [`STAGE-16-PKG-68-71-full-6graphs-leontief-28crates-11frameworks-findings-and-advantage.md`](docs/plans/stages/STAGE-16-PKG-68-71-full-6graphs-leontief-28crates-11frameworks-findings-and-advantage.md) | `PKG-68/69` abgeschlossen (Phase-3 Azure-First, `N=529` Funktions-Leontief, SQLite-WAL `4,39 ms`, Clean-Index); **aktiv `PKG-70/71`:** Gate-A Checkpoint-Fix, `move.so` auf Azure, `>100 MB` Git-Index-Entflechtung & Mainnet-CP-Parität |

---

### § 36.5 Architekturzeichnungen: 5-Ebenen-Promotion-Pipeline & Multi-Plattform-CI/SonarQube-Gate

```mermaid
flowchart LR
    D["1. DEVELOPMENT — Shadow1 (feat/movy-01-06-integration)"]
    DBG["2. DEBUG — scratch/ + SHADOW_ISOLATED=1 (?mode=ro)"]
    G["3. GATE_AND_CI — Shadow1-PKG28C-Uebergabe"]
    S["4. STAGING_AZURE — 40.90.237.97:/mnt/shadow-stage"]
    P1["5A. PRODUCTION_AZURE — /opt/shadow/current + /srv/shadow/prod"]
    P2["5B. PRODUCTION_GCP — shadow-control:Shadow1_release"]
    P3["5C. EDGE_JETSON_GPU (:22 CUDA 13.2) + LAN_PC_NEO4J (:7687)"]
    R["6. PROTECTED_REFERENCE — Shadow1-main + /srv/shadow/ref (RO)"]

    D -.->|"Isolierte Diagnose ohne Status-Mutation"| DBG
    D -->|"gitops_guard + GH001-Check + Fast-Forward"| G
    G -->|"git bundle + sync-manifest (100% CI grün)"| S
    S -->|"Backup + ln -sfn + /proc/pid/exe SHA-256 Readback"| P1
    G -->|"Verifiziertes Release-Bundle"| P2
    P1 <-->|"Asynchroner Offload & L3-Sync"| P3
    R -.->|"Unveränderliche .mv & Checkpoints"| P1
```

```mermaid
flowchart TD
    Commit["Lokaler Gate-Commit (0 DB/WAL/Arrow-Blobs, < 50 MB)"]
    Guard["gitops_guard.py (check-protection F-27=28, check-doc-integrity, check-push-safety)"]
    Allow["render_ai_ignores.py --check (config/index_allowlist.json -> 3 Ignore-Dateien)"]
    GH["GitHub Actions (python + coverage.xml, rust-workspace, rust-controller+z3, movy-adapters)"]
    GL["GitLab 5-Stage CI (kuzu 0.11.3, ladybug 0.15.3, arcadedb 26.11.1, rust:bookworm, schemas)"]
    SQ["SonarQube SHADOWBASAR_Shadow1 (Quality Gate Passed, PR #2/#3 + Coverage)"]
    CR["CodeRabbit (.coderabbit.yaml) + Azure DevOps (shadowbug/shadow)"]
    Promote["Freigabe für STAGING_AZURE -> Dual-VM Production Cutover"]

    Commit --> Guard --> Allow
    Allow --> GH
    Allow --> GL
    GH --> SQ
    GL --> SQ
    SQ --> CR --> Promote
```
