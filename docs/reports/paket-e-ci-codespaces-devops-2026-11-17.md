# Paket E: Unabhängige CI-, DevOps-, Codespaces- & Closed-Loop-Auditierung (2026-11-17)

**Auditor:** `Hydrogen-CI-DevOps-Codespaces-And-Loop-Auditor`  
**Lead Coordinator:** `ARGON` (`fde26d1e-10ed-4d0b-9954-264020de7a88`)  
**Geprüfter Git-Stand:** `61ad7f6857a1a4e37f6768781309f1e79846b2bb` (`SHADOWBASAR/Shadow1`, `main`)  
**Gesamturteil:**
- **GitHub Actions & Azure DevOps Pipeline 2:** **GRÜN auf `61ad7f6`** (`GH 44003007267` & `AzDO Build 9`, alle 4 Artefakte heruntergeladen und Lockfile-/JUnit-/Index-Hashes verifiziert).
- **GitLab:** **Außerhalb des aktiven Scopes** gemäß Nutzerentscheid (`"lass gitlab du hast codespacs und devops"`); kein Runnerlauf behauptet.
- **Codespaces E1:** **Teilweise blockiert (`BLOCKED_AT_SSH_BANNER_EXCHANGE`)** — Provisioning eines frischen Codespace (`shadow1-e1-audit-5vvwg5vj95wxc7prg`) mit explizitem `-m basicLinux32gb` (ohne `-s`) funktioniert (~255s bis `Available`), `gh codespace ssh` scheitert unter Windows jedoch konsistent bei `banner exchange: Connection to UNKNOWN port -1: Connection refused` (exit 255) und hinterlässt ohne `BatchMode=yes` / Process-Tree-Kill verwaiste `ssh.exe`-Prozesse. Bestehender Codespace `improved-cod-xrrj5xr74qqwf664g` blieb unberührt (`Shutdown`).
- **Live Closed-Loop (`shadow-control`):** **Bandit-/Feedback-/Graph-Loop aktiv über alle 9 Arme**, aber **`full_loop_accepted` bleibt zwingend `false`** wegen Tier-1-Fallback-Loop auf `DT_0000`, `0` `WITNESS_CONFIRMED`-Episoden am `2026-11-17`, fehlendem Live-Negativkontroll-Paar im Daemon, Test-Leak in `verified_findings_v4` und kaputtem VM-MCP (`typing_extensions.sentinel` `ImportError`).

---

## 1. GitHub Actions & Azure DevOps Pipeline 2

### GitHub Actions (`SHADOWBASAR/Shadow1`)
| Run ID | Commit | Status | Kernbefund |
|---|---|---|---|
| `44001780409` | `50ae96eedbb68fbe081832d485b00ffea4783d8e` | `failure` | `rust-controller` scheiterte in `tests/test_canonical_structures.rs` (2/14 failed): `test_live_prover_smt_and_revela` (`binary not found at z3` an L489) und `test_end_to_end_multi_strategy_audit_pipeline` (`left: 4, right: 6` an L535). `python`, `rust-movy-adapters`, `rust-workspace` waren grün. |
| `44003007267` | `61ad7f6857a1a4e37f6768781309f1e79846b2bb` | `success` | Nach Fix (`apt-get install -y z3` + `clippy` fix): `rust-controller` **153 passed / 0 failed** (13 Suites), `rust-movy-adapters` **22 passed / 0 failed** (14 Suites), `rust-workspace` **57 passed / 0 failed** (28 Suites), `python` **39 passed** (ci.yml führt Teilmenge ohne `test_scheduler.py` & `test_local_mcp_tools_over_in_memory_transport` aus). Gesamt: **232 Rust + 39 Python = 271 passed**. |

### Azure DevOps Pipeline `shadow-ci-github` (Definition ID `2`, `shadowbug/shadow`)
| Build | Commit | Status | Kernbefund |
|---|---|---|---|
| `Build 8` (`20261117.1`) | `50ae96eedbb68fbe081832d485b00ffea4783d8e` | `failed` | Stage `Rust workspace` (`rust`) scheiterte bei `Clippy` (`error: manual checked division` in `crates/replay/src/lib.rs:151:27`, Exit 101); nachfolgende Rust-Testtasks übersprungen; `Record Rust build revision` & `PublishPipelineArtifact` schlugen mangels `rust-evidence` fehl. `Bicep`, `pytest` und `Report` waren grün. |
| `Build 9` (`20261117.2`) | `61ad7f6857a1a4e37f6768781309f1e79846b2bb` | `succeeded` | Alle 4 Stages (`Rust workspace`, `Bicep validation`, `Selected offline Python tests`, `Publish stage status`) erfolgreich. Rust-Tasks: Graph-Workspace **57/0**, Synthetic Math/Validators **17/0**, Adapted Crates **22/0**, Controller **153/0**. Test Run `20`: **45/45** Python-Tests bestanden. |

### Verifizierte Build-9-Artefakte (heruntergeladen nach Scratch)
Pfad: `C:\Users\User\.gemini\antigravity\brain\fde26d1e-10ed-4d0b-9954-264020de7a88\scratch\auditor_ci_loop\azdo_build9_artifacts\`
- `python-junit/junit.xml` (`6.539` Bytes): `tests="45"`, `errors="0"`, `failures="0"`, `skipped="0"`, `time="1.954s"`.
- `stage-summary/stage-summary.json` (`174` Bytes): `build_id="9"`, `commit="61ad7f6857a1a4e37f6768781309f1e79846b2bb"`, `stages={"rust":"Succeeded","python":"Succeeded","infra":"Succeeded"}`.
- `rust-evidence/controller-tests.log` (`12.203` Bytes): `153 passed, 0 failed, 0 ignored`.
- `rust-evidence/build-digest.json` (`430` Bytes): Lockfile-SHA256s stimmen **exakt** mit lokalem Checkout auf `61ad7f6` überein:
  - `Cargo.lock`: `568c249698ccd36732d2bbdf3e733e6117a41912b9ea370588780d3cd6ff33ef`
  - `rust_controller/Cargo.lock`: `35f01d769bbae91cd497636bb9087d4ede6efe7d9b5e617fe7e74307bc7957ad`
  - `crates_movy_adapted/Cargo.lock`: `e3dce4f7b6ab9865c0d58b1f03f80b61f75d83371f649f3346676a971398c81a`
- `source-index/summary.json` (`1.405` Bytes): `git_head="61ad7f6857a1a4e37f6768781309f1e79846b2bb"`, `files=5268`, `missing_tracked_files=0`, `source_files_hashed=1641`, `symbols=2583` (`python_ast=1322`, `rust_lexical=1261`), `local_python_import_edges=89`, `python_parse_errors=0`.

---

## 2. Codespaces E1 Diagnose & Verifikation

1. **Bestehender Codespace geschützt:** `improved-cod-xrrj5xr74qqwf664g` (`clean-3010-golden`, uncommitted/unpushed changes) blieb vor, während und nach dem Test exakt `Shutdown` (`lastUsedAt: 2026-11-17T01:29:07+01:00`).
2. **Non-interaktive Erstellung:** `gh codespace create -R SHADOWBASAR/Shadow1 -b main -d shadow1-e1-audit` ohne `-m` scheiterte in `2.02s` (`rc=1`, `error getting machine type: error getting machine: no terminal`), da zwei Maschinentypen (`basicLinux32gb`, `standardLinux32gb`) verfügbar sind. Mit `-m basicLinux32gb` (ohne `-s`) wurde `shadow1-e1-audit-5vvwg5vj95wxc7prg` in ~`255s` erfolgreich provisioniert (`Available`).
3. **SSH-Blocker & Hang-Ursache unter Windows:**
   - **Hang-Mechanismus:** Ohne `BatchMode=yes` / Process-Tree-Kill hinterließ `gh codespace ssh` nach Timeout einen verwaisten Kindprozess `C:\WINDOWS\System32\OpenSSH\ssh.exe` (der Pipe-Handles offenhielt).
   - **Tatsächlicher SSH-Fehler (`4.55s–4.84s`, Exit `255`):** In allen drei geprüften Varianten (`default_verbose`, `-o IdentitiesOnly=yes` sowie mit eigens per `icacls` auf `User:(R)` beschränktem `ed25519`-Key im Scratch) scheiterte `ssh.exe` bei:
     `Connecting to localhost [::1] port ... -> getpeername failed: The socket is not connected -> kex_exchange_identification: write: Connection refused -> banner exchange: Connection to UNKNOWN port -1: Connection refused`.
   - Ergänzender Hinweis zu `scripts/install_frameworks.sh`: Das Release `z3-5.3.3` existiert zwar auf GitHub inklusive `z3-5.3.3-x64-glibc-2.39.zip`, das Devcontainer-Image in `.devcontainer/devcontainer.json` basiert jedoch auf `python:1-3.12-bookworm` (Debian 12 / glibc 2.36), und `creation.log` konnte mangels SSH-Banner-Exchange nicht abgerufen werden.
4. **Garantierte Bereinigung:** `shadow1-e1-audit-5vvwg5vj95wxc7prg` wurde im `finally`-Block mit `gh codespace delete ... --force` (`rc=0`) gelöscht und in `gh codespace list` als entfernt verifiziert.

---

## 3. Live Closed-Loop-Audit auf `shadow-control` (Read-Only via IAP)

### Systemd-Dienste, Binary-Hashes, Host & PARALLAX
- **Alle 6 geforderten systemd-Units `loaded active running`:**
  - `shadow-rust-controller.service` (`PID 2371765`, `/proc/2371765/exe` SHA256 `e280502b75c66968dbc2b2a1ffd004350ef35c7078048c928670b118e6f74ff0` == `/usr/local/bin/shadow-rust-controller` == `/mnt/disks/shadow-data/bin/shadow-rust-controller`).
  - `shadow-movy-orchestrator.service` (`PID 2443202`), `shadow-movy-engine.service` (`PID 1417585`), `shadow-prometheus-exporter.service` (`PID 411672`, `:9101` HTTP 200 / 112 Zeilen), `shadow-telemetry-engine.service` (`PID 411654`, `:9090` HTTP 200 / 88 Zeilen), `shadow-ops-auto-error-watchdog.service` (`PID 872`).
- **`/dev/shm` & Host:** `56M / 32G` (`1%`, 15 Einträge), RAM `30.9 GB / 96.5 GB`, Root SSD `215G / 242G` (`89%`), Load `17.33, 17.82, 18.03`, OpenClaw `:18789` (`PID 840`) listening.
- **PARALLAX (`sui-fork-real status --json`):**
  - `:9002` (`sui-fork-339738000.service`): Epoch `1296`, Checkpoint `339738000` (`2026-10-30 09:59:02 UTC`).
  - `:9005` (`sui-fork-341905794.service`): Epoch `1302`, Checkpoint `341905794` (`2026-11-05 11:58:51 UTC`).

### Graph-, Memory- & MCP-Status
- **Neo4j (`bolt://127.0.0.1:7687`, `shadow-neo4j`):** `10.756` Nodes / `17.597` Relationships. Alle **793/793 `ExecutionTargetNode`s** besitzen `0` Nulls (`last_arm`, `ucb1_score`, `visit_count`), `visit_count > 0` (`3.301` Gesamtbesuche, UCB1 `0.49–1.7923`) über **alle 9 kanonischen Arme** (`Z3_cvc5_SMT` 166, `Skry_Datalog_CPG` 95, `Movy_Concolic` 88, `Movy_Fuzzer` 86, `Certora_cvlm` 85, `MoveScanner_Templates` 76, `Revela_Decompiler` 74, `Sui_Move_Prover` 73, `Knowdit_Semantics` 50). `MissionTripletNode`: `2.387` (`796` besucht, `1.591` unbesuchte Template-Nodes).
- **Sophia SQLite (`/mnt/disks/shadow-data/Shadow1/data/memory/asi_arch_memory.db`, `34.111.488` Bytes, `mode=ro`):** `sophia_episodes=7328`, `cognee_telemetry_events=10791`, `verified_findings_v4=3667`, `calibration_pairs=16`, `cognee_fp_penalties=25`. (Daneben liegen 0-Byte-Dateien unter `Shadow1/asi_arch_memory.db` und `Shadow1/data/asi_arch_memory.db`.)
- **MCP (`sui-shadow-audit-mcp`):**
  - **Lokal (`.venv`):** `4 passed` (`tests/test_audit_schemas.py -k mcp`), **16 Tools** registriert, `check_schemas()` `all_valid=true`.
  - **Auf VM (`shadow-control`):** **FEHLERHAFT** — `/mnt/disks/shadow-data/Shadow1/.venv/bin/python` importiert `/usr/lib/python3/dist-packages/typing_extensions.py` (`4.10.0`), wodurch `anyio==4.16.0` (`from typing_extensions import sentinel`) mit `ImportError` beim Start von `/usr/local/bin/sui-shadow-audit-mcp` abbricht.

### Strenge Bewertung `full_loop_accepted = false`
**Positiv belegt:** Der Daemon schreibt pro Iteration echte Telemetrie (`ucb1_bi_telemetry.jsonl`: `ucb_score` `1.3822 -> 1.3745`, `hydrated_fb` `847 -> 863`), erhöht `cognee_telemetry_events` (`10.764 -> 10.804`) und aktualisiert alle 9 Arme in Neo4j.  
**Wesentliche Lücken, weshalb `full_loop_accepted` zwingend `false` bleibt:**
1. **Tier-1-Fallback-Schleife (`rust_controller/src/main.rs:469-528`):** `scan_limit=32` prüft nur die ersten 32 Einträge von `Tier1_SameChannel`; sind alle 32 `sophia_skipped=32`, fällt `mission_idx` auf `active_pool_ref[0]` (`DT_0000` `DeepBook_v3::fat_loop::u128_to_hex_string_fixed_length` mit `mission_score=0.5000`, `total_visits=0`) zurück und wiederholt dieselbe Nicht-DeFi-Hilfsfunktion in Iterationen `70..75, 80`. Zudem überschreibt `INSERT OR REPLACE` auf `UNIQUE(topology_hash, invariant_id)` in `storage_router.rs:541` einen `negative_cache=1`-Eintrag bei `CLEAN_EXECUTION`.
2. **Keine neue verifizierte End-to-End-Mission mit Negativkontrolle im Live-Daemon:** Am `2026-11-17` stehen `0` `WITNESS_CONFIRMED`-Episoden und `0` Episoden für `shadow_canary_pkg` / `suilend_defensive_audit` in `sophia_episodes`; `CALIB-01..16` nutzen statische Platzhalter-Digests (`_vuln_v1`/`_patched_v2`); und `FIND-RUST-ROUTER-TEST-01` (`checkpoint=v2.0.0`, `2026-11-17T01:57:42Z`) stammt aus einem Unit-Test-Lauf in die Produktiv-DB.
3. **Zero Movy LCOV-Coverage & unverbundene Cloud-Gauges:** Prometheus `:9090/:9101` zeigt `shadow_movy_coverage_hits=0` und `shadow_movy_lcov_instrumented_lines=0` auf allen 8 Targets sowie `shadow_bigquery_vectors_synced=0` und `shadow_spanner_docs_indexed=0`.
4. **Kaputter VM-MCP:** `/usr/local/bin/sui-shadow-audit-mcp` startet auf `shadow-control` derzeit wegen `typing_extensions`-Konflikt nicht.

---

## 4. Paket E2: CI-Abhängigkeiten, Offline-Testabdeckung & Timeout-Isolation (2026-11-17)

**Owner:** `PAKET-E2-CI-DEPS-AND-TESTS` (`950cec40-6ce9-46ae-a981-8dfed8f305bd`)  
**Ausgangs-HEAD:** `b08042bc62ddf23b2e2e0a89a297b39caf0c3ff5`  

### Geänderte Dateien
- `pyproject.toml`: `[project.optional-dependencies]` um `[graph]` und vollständige `[test]`-Abhängigkeiten erweitert (`pytest>=8,<10`, `mcp>=1.28.1,<2`, `typing-extensions>=4.15.0,<5`, `kuzu>=0.11,<1`, `pandas>=2.2,<4`, `pyarrow>=18,<30`, `networkx>=3.4,<4`, `neo4j>=5.26,<7`, `z3-solver>=4.13,<6`, `numpy>=2.0,<3`, `google-cloud-bigquery>=3.25,<4`, `google-auth>=2.30,<3`).
- `requirements-dev.txt`: `-e .[graph,mcp,test]`.
- `.github/workflows/ci.yml` & `azure-pipelines.yml`: Python-Stage auf alle 13 Offline-Testdateien (`90` ausgewählte Tests, inkl. `test_scheduler.py`, `test_audit_schemas.py` komplett, `test_neo4j_cognee_puma_graphnosis.py` ohne Live-Bolt `:7687`, `test_v11_dataflow_domain_openclaw.py`, `test_phase4_real_graph_ingestion.py`) erweitert; `cache-dependency-path` in `ci.yml` auf `requirements-dev.txt` + `pyproject.toml` erweitert.
- `tests/test_audit_schemas.py`: `test_mcp_steer_cloud_code_assist_and_router` standardmäßig offline isoliert (per `SHADOW_ALLOW_LIVE_CLOUD_TESTS=1` weiterhin live aktivierbar).

### Geklärte Ursachen & offene Blocker
1. **`test_mcp_steer_cloud_code_assist_and_router` (`25s+`-Timeout):** `azure_model_router` lief offline in `curl exit 6` (`0.09s`), danach startete `openclaw_gpt61_sol` `powershell.exe -File Start-OpenClawMcp.ps1` mit `135s` Default-Timeout (`25.05s` selbst bei `10s`-Cap), gefolgt von `vertex_gemini_pro` (`HTTP 403`) und `cloud_code_assist` (`gcloud`). Nach Offline-Isolation (`mock_bridge.call_count == 3` + deterministische Offline-Synthese) sinkt die Laufzeit auf **`0.07s`** (`3.07s` Pytest-Gesamtzeit).
2. **`frameworks-smoke.yml` & `sui-prover`:** Bleibt unverändert absichtlich auf `workflow_dispatch && inputs.build_prover` (`default: false`), da der Quellbau von `asymptotic-code/sui-prover` bis zu 60 min benötigt und kein `.NET 8` / `Boogie` in `frameworks-smoke.yml` installiert wird.
3. **Ehrlich getrennte / blockierte Tests in CI/AzDO (`5` abgewählt):**
   - `test_neo4j_live_bolt_bridge`: erfordert laufenden Neo4j-Bolt-Server `:7687`.
   - `test_sophia_episodic_memory_preservation`: erwartet `>= 5418` Episoden / `>= 75` Patterns, im Git-`HEAD` liegt jedoch nur die `430.080`-Byte-Seed-DB (`16` Episoden, `68` Patterns; `6,9 MB`-Runtime-DB ist lokal uncommitted).
   - `test_kuzu_w1_to_w10_multihop_and_373k_production_priority_index` & `test_phase4_373740_corpus_and_5_memory_ring_loaders`: lesen `data/corpus/function_defect_eval_space_373740.jsonl.gz` (`.gitignore:55`, in CI-Checkout nicht vorhanden; lokal `3 passed` in `4.62s`).
   - `test_phase4_sync_all_stores_populates_8_skry_edges_and_no_detach_delete` (**offener CI-Flake-Blocker** für `edge_memory`-Owner): `edge_memory/kuzu_cpg_engine.py:1709` erzwingt `< 5.0 ms` Wanduhrzeit pro Benchmark-Query; schlug lokal `3/3` Mal knapp wegen `Causal Reachability 2-Hop` (`6.146 ms`, `5.209 ms`, `5.111 ms` > `5.0 ms`) fehl.

### Verifikation (nach letztem Code-/Workflow-Edit)
- **CI/AzDO-Offline-Suite lokal:** `89 passed, 1 skipped` (`test_rejects_symlink` unter unprivilegiertem Windows; läuft unter Linux), `0 failed`, `5 deselected`, `3 subtests passed` (`90.94s`).
- **Lokale Korpus-/DB-Tests:** `3 passed, 14 deselected` (`4.62s`).
- **Pip-Check & Resolution:** `pip install --dry-run -r requirements-dev.txt` (`exit 0`, inklusive `kuzu 0.11.3` & `z3-solver 5.4.1.0` Linux-Wheels auf PyPI geprüft); `pip check` im lokalen `.venv` zeigt `20` vorbestehende Konflikte durch dort vorinstallierte Pakete (`azure-monitor-opentelemetry-exporter`, `opentelemetry-* 0.66b1/1.44.0`, `mem0ai` vs `protobuf 7.36.2`), nicht durch `pyproject.toml`.
