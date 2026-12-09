# Paket D (D1 & D3) — Live-Ops-Diagnose, Cloud Logging/Monitoring E2E Fix & Reference/DR-Abnahme (2026-11-17)

**Owner:** `860743d0-e3a2-436d-8163-f947920a55f7` (ersetzt `2d3febc8-2704-46c1-ab2e-589136955efe`)  
**Koordinator (ARGON):** `fde26d1e-10ed-4d0b-9954-264020de7a88`  
**Wiederverwendete Baseline:** [ops-agent-offline-chain-and-fork-verification-2026-11-17.json](file:///C:/Users/User/Desktop/Shadow1/docs/reports/ops-agent-offline-chain-and-fork-verification-2026-11-17.json)  
**Zielsystem:** `shadow-control` (`shadow-511912`, `europe-west3-a` via IAP) | **Lokaler Git-HEAD:** `e3134f01706c85967ff6868b6dcd0e2b1181a7df`

> [!NOTE]
> **Exklusive Dateigrenzen eingehalten:** Keine Dateien von A ([external_frameworks/movy/](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy), [scripts/movy_dual_solver_sync_orchestrator.py](file:///C:/Users/User/Desktop/Shadow1/scripts/movy_dual_solver_sync_orchestrator.py)) oder B/C (`rust_controller/**`, `edge_memory/**`, `tests/**`, `crates/**`) wurden verändert. [config/cloud-ops-agent-config.yaml](file:///C:/Users/User/Desktop/Shadow1/config/cloud-ops-agent-config.yaml) wurde nur gelesen, per `diff -u` geprüft und 1:1 auf die VM ausgerollt.

---

## 1. Laufende Read-Only Live-Ops-Diagnose (`Handoff §6`)

### 1.1 Host-Ressourcen, Disk-I/O & Hardware-Warnungen (`dmesg`)
- **Initialer Snapshot (`2026-11-17T00:43:22Z`) → Post-D1 (`2026-11-17T01:25:30Z`):**
  - **CPU (12 vCPUs):** Load `17.81, 22.49, 24.36` (`78.82% usr`, `13.30% sys`, `0.20% iowait`, `7.68% idle`)
  - **RAM / Swap:** `30,442 / 96,550 MB` belegt (`66,108 MB` frei), Swap `0`
  - **`/dev/shm`:** `34M / 32G (1%, 2,011/12,358,502 inodes)` → Post-D1 `55M / 32G (1%)`
  - **`/` Root-SSD:** `217G / 242G (90%, 26G frei)` → Post-D1 `214G / 242G (89%, 28G frei)`; `sda` `33.09 r/s, 140.97 w/s, 5.14% util`. Haupttreiber bleiben unrotierte Worker-Logs (`/mnt/disks/shadow-data/movy_runs/navi_prime.log` `5.9 GB`, `scallop_protocol.log` `2.7 GB`, `x_oracle.log` `785 MB`).
  - **OOM-Kills:** `0`
  - **Infrastruktur-Warnung (`sdb1` RO-Recovery-Disk `/mnt/ro/pd1_prover35g`):** `dmesg` zeigt `EXT4-fs error (device sdb1): htree_dirblock_to_tree:1051: inode #1290255 & #1290257: comm find: Directory block failed checksum` (`2026-11-16 23:34:02` & `23:34:18`). **Keine blinden `find`/Block-Scans auf defekte Verzeichnisblöcke durchführen!**

### 1.2 Systemd-Units, Unberührte Daemons & Quarantäne-Prüfung (`NRestarts=0` überall)
| Unit | PID (Live) | Start / Restart | Status / Vermerk |
| :--- | :--- | :--- | :--- |
| `shadow-rust-controller.service` | `2539933` | `2026-11-16 23:49:47Z` | Unberührt (`active`); `/proc/2539933/exe` == `/usr/local/bin/shadow-rust-controller` (`f254b517...`) |
| `shadow-movy-orchestrator.service` | `1245083` | `2026-11-16 19:19:13Z` | Unberührt (`active`); 8 Movy-Worker `1245091..1245177` (laufen vor A1/B2-Cutover auf Pre-Rebuild-Binary `e7d6bd47...`; `/usr/local/bin/movy` inzwischen `2b16ebf6...`) |
| `shadow-movy-engine.service` | `1417585` | `2026-11-16 19:24:04Z` | Unberührt (`active`); Cycle `59–61` (`317–320s/Cycle`, Kuzu L2 `2,063` Nodes / `4,172` Edges, Gate B `candidates=0`) |
| `shadow-ops-auto-error-watchdog.service` | `872` | `2026-11-16 18:49:49Z` | Unberührt (`active`); 191-Zeilen-Code geprüft: ruft **keinen** der 4 ausgeschlossenen Helfer auf (`14` `env.bin <5MB` WARNINGs, `0` CRITICALs) |
| `sui-fork-339738000.service` (`:9002`) | `869` | `2026-11-16 18:49:49Z` | Unberührt (`active`), CP `339738000`, Epoch `1296` |
| `sui-fork-341905794.service` (`:9005`) | `870` | `2026-11-16 18:49:49Z` | Unberührt (`active`), CP `341905794`, Epoch `1302` |
| `shadow-prometheus-exporter.service` (`:9101`) | `411672` | D1-Restart `00:56:02Z` | Aktiv & E2E verifiziert |
| `shadow-telemetry-engine.service` (`:9090`) | `411654` | D1-Restart `00:56:02Z` | Aktiv & E2E verifiziert |
| `google-cloud-ops-agent.service` | `412508` / `412570` | D1-Restart `00:56:03Z` | Aktiv (`fluent-bit` + `otelopscol`) & E2E verifiziert |
| `shadow-stage3-5-verifier.service` | `—` | `—` | `inactive (dead) / disabled`; `pgrep` = **`0` laufende Prozesse** der 4 ausgeschlossenen Helfer (Hinweise zu Restkopien `/usr/local/bin/shadow_stage3_to_5_verifier.py` `9efa2d4f...`, `Shadow1/scripts/...` `60746d36...`, `launch_verified_master_cluster.py`: empfehle `mask` / Archivierung) |

### 1.3 Akute Runtime-Fehler (sofort an ARGON gemeldet & bestätigt)
1. **`Sui_Move_Prover` Dep/Permission-Fehler (`shadow-rust-controller.log` Z. `114818-114821`, `115238-115241`, `115739-115743`, `JOB-EXEC-87-1794876285201`):** `exit=1` auf `cetus_clmm` (`IntegerMate` `os error 2`), `scallop_protocol` (`CoinDecimalsRegistry` `os error 2`), sowie `cetus_clmm_specs/Move.lock` mit `0600 User:User` vs. `build/` unter `silaeren2018_protonmail_com`.
2. **`movy analysis export-repo-info` Panic auf `scallop_protocol` (`L115100`, `L115635`, `L115649`, `L115759`):** Parallel Slice D bricht mit `exit=101` ab (`crates/movy-sui/src/compile.rs:107: Permission denied (os error 13)`).
3. **`movy_dual_solver_sync_orchestrator.py` (PID `1245083`):** Schreibt weiterhin `#x...`-U256-Strings + `commands: []` (`smt_sat_witness_MOVY_INFINITE_LOOP_ORACLE_BELOBOG_RUNS_17.json`, `/dev/shm/shadow_ipc/movy_seed_witness_*.json` um `00:48Z`) sowie `IO exception: Could not set lock on file : /mnt/disks/shadow-data/movy_engine/kuzu_l2_db` und `Expecting value: line 1 column 1 (char 0)` bei Solver-Metrik-Reads.
4. **Pre-D1 `otelopscol` ParseJSON-Fehlerflut** auf multiline `.json` (`solver_racing_metrics.json`) — durch D1 vollständig behoben.

---

## 2. D1 — Ops-Agent, Logrotate, Prometheus `:9101`, Telemetry `:9090` & GCP E2E-Nachweis

### 2.1 Backups (`.pre_d1_fix.bak`) & Deploy-Hashes (SHA256)
| Pfad auf `shadow-control` | `.pre_d1_fix.bak` SHA256 | Aktiver D1-Deploy SHA256 | Prüfung |
| :--- | :--- | :--- | :--- |
| `/etc/google-cloud-ops-agent/config.yaml` | `2bce1f15ddc37022a8bb36e622e5b899819e28e68646829e947063342d523538` | `f044f5a9fc20788658c54d25ba412a3bf08def58523482d4bc555ab6f5429f44` | Bit-identisch zu [config/cloud-ops-agent-config.yaml](file:///C:/Users/User/Desktop/Shadow1/config/cloud-ops-agent-config.yaml) (`diff -u` leer, `yaml.safe_load` OK) |
| `/etc/logrotate.d/shadow-ops-logs` | `—` (neu) | `700dfb7bf38fa620c00acbe5c5ae61d09fb5550310de0d3fa4b80b523bbfb6db` | `su root root`, `copytruncate`, `rotate 7`, `size 100M`, `compress`, `missingok`, `notifempty`; `logrotate -d` 0 Fehler |
| `/mnt/disks/shadow-data/bin/shadow_prometheus_exporter.py` | `d7b33258bb9c010e69ef6d64d53dec6a982b28525327ac5f941b91912ed131a5` | `22e49a79e4b58a9c58c591543a517ceac181a998caf718a26f46417ce840cb2a` | `py_compile` OK; `:9101/metrics` verifiziert |
| `/usr/local/bin/shadow_closed_loop_and_telemetry_engine.py` | `0010c7a17887c8fda96f4caec3970cf76b6d17ab921ac0ba97f04bc5dea37f4f` | `7a0fbee909626e83384d46207b531f8fd989d00cb57ffdbea155b` | `py_compile` OK; `:9090/metrics` verifiziert |

### 2.2 Behobene Telemetrie- & Exporter-Fehler
- **`:9101` (`shadow_prometheus_exporter.py`):**
  - Saubere Trennung von `shadow_movy_executions_total` (`cetus_clmm: 663,299` um `00:56Z` → `697,338` um `01:25Z`), `shadow_movy_instructions_sum` (`7,940` → `8,400`), `shadow_movy_coverage_hits` (`0`) und `shadow_movy_abort_seeds_total` (`663,297` → `696,763`). Da `eval.json` tatsächlich nur `instructions_sum`, `seeds_counts`, `abort_seeds`, `crashes_count`, `cycle`, `timestamp` (kein `executions_total`) enthält, liest `:9101` echte `executions:`-Zahlen aus `movy_runs/{target}.log` statt `abort_seeds` in `eval_exec` zu mischen.
  - Alle statischen Fakes entfernt: Live-Probes ergaben `shadow_sui_prover_status 1`, `shadow_certora_cvlm_status 1`, `shadow_revela_status 1`, `shadow_skry_status 1`, Live-Neo4j `shadow_neo4j_nodes_total 10469 -> 10542`, `shadow_neo4j_relationships_total 17579`, `shadow_graphnosis_engrams_total 289`, sowie ehrliche `0` für nicht direkt geprobte Cloud-Zähler (`shadow_bigquery_vectors_synced`, `shadow_spanner_docs_indexed`).
  - SQLite strikt Read-Only (`file:...?mode=ro`, `uri=True`); Low-Cardinality-Labels (`target`, `framework`, `status`; `session_id` entfernt).
- **`:9090` (`shadow_closed_loop_and_telemetry_engine.py`):**
  - `belobog_runs` strikt ausgeschlossen (**0** `belobog`-Serien auf `:9090`, letzte Pre-Restart-Metrik endet bei `2026-11-17T00:55:56.308Z`).
  - Hardcoded Fallbacks (`160/92/98/561`) durch ehrliche `0` ersetzt; `sui_fork_checkpoint 339738000` live vom laufenden `sui-fork-real`-Prozess geprobt. (`movy_campaign_executions_total` steht auf `0`, da `eval.json` kein `executions_total`-Feld führt.)

### 2.3 GCP Cloud Logging & Cloud Monitoring E2E-Nachweis (`projects/shadow-511912`)
- **Cloud Logging Test-Event (`SHADOW_D1_E2E_20261117T005648Z` um `2026-11-17T00:56:48Z`) & Live-Logs (`gcloud logging read --project=shadow-511912 --billing-project=shadow-511912`):**
  - `projects/shadow-511912/logs/ucb1_and_execution_jsonl`:
    - Probe (`d1_e2e_probe.jsonl`): `insertId="1y7go7ag1rtzs3y"`, `receiveTimestamp="2026-11-17T00:57:15.546526912Z"`
    - Live `eval.jsonl` (`/mnt/disks/shadow-data/movy_runs/x_oracle/output_latest/eval.jsonl`): `insertId="tova9afthuyxg"`, `receiveTimestamp="2026-11-17T01:26:14.638582710Z"` (`cycle: 1578910`, `abort_seeds: 1654362`, `instructions_sum: 1576876`, strukturiert ohne `ParseJSON`-Fehler)
  - `projects/shadow-511912/logs/movy_logs`:
    - Probe (`shadow-rust-controller.log`): `insertId="s2m9mmfiuimxe"`, `receiveTimestamp="2026-11-17T01:03:18.487787453Z"` (Hinweis: `390s` initiale Backfill-Latenz wegen `~11 GB` Altlogs in `/mnt/disks/shadow-data/logs/*.log` ab `start_at=beginning`; `otelcol_exporter_sent_log_records` erreichte `15.07M` / `5.65 GB`).
    - Live Worker (`scallop_protocol.log`): `insertId="1orrez8g1smsw66"`, `receiveTimestamp="2026-11-17T01:26:07.913702494Z"`
- **Cloud Monitoring TimeSeries API (`projects/shadow-511912`, `endTime` `2026-11-17T00:57:13.160Z` → `2026-11-17T01:25:28.160Z`):**
  - `prometheus.googleapis.com/shadow_movy_executions_total/counter` (`8` Serien; `cetus_clmm` Zähler-Delta seit Restart = `34,038`)
  - `prometheus.googleapis.com/shadow_movy_abort_seeds_total/counter` (`8` Serien; `cetus_clmm` Delta = `33,466`)
  - `prometheus.googleapis.com/shadow_neo4j_nodes_total/gauge` (`1` Serie; `10,471` → `10,542`)
  - `prometheus.googleapis.com/movy_campaign_executions_total/counter` (`8` aktive Serien um `01:25:41.312Z`; `belobog_runs` seit `00:55:56.308Z` beendet)

---

## 3. D3 — Unabhängige Referenz-Abnahme (Vulnerable vs. Patched, Alle 4 Phasen) & DR-Test

### 3.1 D3a: Cetus `checked_shlw` Referenzlauf & Negativkontrolle (`/tmp/dr_and_ref_accept_20261117`, nach Abschluss entfernt)
1. **Phase 1 (`COGNITIVE 1 — Recall & Gate A`):**
   - Sophia III SQLite (`mode=ro`) erinnert `DOM-CETUS-SHLW-001` (`Cetus CLMM $223M checked_shlw Bitmask Inversion Overflow`, `clmm_math::checked_shlw`, `A1`, `CRITICAL`) und `CALIB-01` (`historical_loss_usd = \$223,000,000`, `patched_false_positive_count = 0`, `phase6_gate_passed = 1`); Neo4j (`10,541` Nodes, `68` Cetus-Nodes); Kuzu (`PROTO-CETUS` in `kuzu_db` mit `21,949` Nodes).
   - **Gate A Isolation:** Mainnet-Cetus (`0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb`, `GlobalConfig` `0xdaa462...`) wird strikt als `PRODUCTION_MAINNET_DEFI` von `isolated_markets::VulnerableReserveConfig` (`CALIBRATION_HARNESS_ONLY`) sowie synthetischen Corpus-Seeds (`ptb_cetus_checked_shlw_34_v2.json` mit `math_bit::checked_shlw(u256, u8)`) getrennt.
2. **Phase 2 (`COGNITIVE 2 — Spec-Diagnose & Invarianten`):**
   - **Wichtiger Spec-Befund auf VM:** Die Live-Datei `/mnt/disks/shadow-data/move_targets/cetus_clmm_specs/sources/math_u256.move` ist bereits gepatcht (`bound = 1 << 192`), scheitert jedoch in `cetus_formal_specs.move:11` (`(n >> 192) == 0`) bei `n = 1u256`, weil `sui-prover` v1.5.3 im Default-Integer-Modus `>>` als uninterpretiertes Boogie-Symbol kodiert (`--no-bv-int-encoding` triggert seinerseits einen Boogie-Shift-Abort-Bug bei `n = 0bv256`). Die mathematisch äquivalente Formulierung `n < (1u256 << 192)` behebt dieses Solver-Artefakt vollständig (`0` FP).
3. **Phase 3 (`EXEC — Vulnerable vs. Patched, SMT, Replay & PARALLAX`):**
   - **Vulnerable (`let mask = 0xffffffffffffffff << 192; if (n > mask)`):**
     - `sui-prover 1.5.3` (`1.5s`): **Verletzung bewiesen** (`ref_spec::checked_shlw_spec_Check` ❌) mit Gegenbeispiel $n = 2^{192}$ (`6277101735386680763835789423207666416102355444464034512896u256`), `res = 0`, `overflow = false`. Gegengecheckt an `feedback_msl_specs::shadow_formal_specs::falsify_cetus_checked_shlw_bug` (`1.5s`, $n = 2^{192}+1$).
     - Dual-Solver `QF_BV` (256-Bit): **`Z3 4.11.2`** -> `sat` ($n = 2^{255}$, `0x8000...`, `res = 0`, `overflow = false`); **`cvc5 1.4.2`** -> `sat` ($n = 2^{255}-1$, `overflow = false`, `(bvlshr res 64) != n`).
   - **Patched Negativkontrolle (`let bound = 1 << 192; if (n >= bound)`):**
     - `sui-prover 1.5.3`: `Verification successful` auf allen 3 VCs (`Check`, `Assume`, `SpecNoAbortCheck`), **`0` FP**.
     - Dual-Solver `QF_BV` (256-Bit): **`Z3 4.11.2` -> `unsat`**; **`cvc5 1.4.2` -> `unsat`** (über alle $2^{256}$ Eingaben, **`0` FP**).
   - **Movy Seed Replay & PARALLAX HTTP/2 Tonic gRPC (`:9002` / `:9005`):**
     - `movy sui replay-seed --trace` auf `cetus_clmm/output_latest/crashes/0.json`: `Failure { error: MoveAbort(0x1eab...::config::delete_fee_tier, 2), command: Some(1) }` (reproduziert Admin-/NotFound-Abort nach `vec_map::get_idx_opt` über 15 Fee-Tiers, `\$0.00` Extraktion).
     - `movy sui replay-seed --trace` auf `cetus_clmm/output_latest/queue/0.json`: `Success` (`0` Aborts, `0` Oracle-Funde, **`0` FP**).
     - `shadow-rust-controller sync -f neg_control.json --dry-run` (`0.0684s`): blockiert unbestätigten Schema-Kandidaten sauber ohne Cloud-/DB-Schreibzugriff (**`0` FP**).
     - Live PARALLAX gRPC `sui.rpc.v2.LedgerService/GetServiceInfo` & `GetObject`:
       - **`:9002`:** `mainnet`, Epoch `1296`, CP `339738000`, `CetusPackage` v`1` (`HANmuBtgRTPN4LWW5mN7VnJVTjzUwVZAR92MExGjgz9p`), `CetusGlobalConfig` v`1066749115` (`794pE2usdGQURg1UHbdbeJG4oKeqMm5B1G5txocd6DQe`).
       - **`:9005`:** `mainnet`, Epoch `1302`, CP `341905794`, `CetusPackage` v`1`, `CetusGlobalConfig` v`1073020352` (`Bo7qz7yiV8yHuPjKC9t5awx4wwzmDs6MzNbQSD4VdTei`).
4. **Phase 4 (`COGNITIVE 3 — Trennung Priorität vs. Kalibrierung vs. Effekt`):**
   - **Modell-Priorität (Historischer Prior):** `DOM-CETUS-SHLW-001` / `CALIB-01`, Critical, historischer Schaden `\$223M`.
   - **Kalibriertes Bayesian Two-Witness Gate B ($\ge 93.46\%$):** PASS im Vulnerable-Referenzfall (`sui-prover` + `Z3` + `cvc5`), sauber widerlegt im Patched/Clean-Kontrollfall (`0` FP); `Gate D` Anti-Loop PASS.
   - **Gemessener Effekt auf aktuellem Mainnet-Fork (Gate C $> \$100$):** `checked_shlw` ist auf den aktiven CPs (`339738000` / `341905794` / `342286025`) gepatcht, und `crashes/0.json` ergibt `\$0.00` Netto-Extraktion -> Live-Payout abgewiesen, historische Regression vollständig abgenommen.

### 3.2 D3b: Isolierter Disaster-Recovery-Test (`/tmp/dr_restore_test_v13`) — RPO & RTO
- **Gemessene RTO (Recovery Time Objective, isoliert unter `/tmp/dr_restore_test_v13`):**
  - Kopie Sicherungen + Kuzu-Snapshots (`asi_arch_memory.db.pre_cutover_v13.bak`, `cognee_feedback.json.pre_cutover_v13.bak`, quieszentes `kuzu_db` & `kuzu_cpg.db` mit `0` offenen Handles): `0.2164s`
  - SQLite `PRAGMA integrity_check;` (`ok`) + Tabellen- & Cognee-Recall-Verifikation: `0.0917s`
  - Kuzu Read-Only-Schema- & Zählverifikation (`kuzu_db` `21,949` Nodes / `13,480` Rels; `kuzu_cpg.db` `6,916` Nodes / `9,597` Rels): `0.7479s`
  - Neo4j RO-Snapshot-Export (`10,541` Nodes / `17,586` Rels / `68` Cetus-Nodes): `0.6002s`
  - **Kern-Restore- & Verifikations-RTO:** **`1.6562s`** (inkl. isolierter Kuzu-RW-Query `0.2125s`, `shadow-rust-controller cluster-status` `0.6097s`, `sync --dry-run` `0.0684s` = **`2.5468s`**)
- **Gemessene RPO (Recovery Point Objective):**
  - Backup-Zeitpunkt (`2026-11-16T23:48:48.541Z`) vs. Live-Stand (`2026-11-17T01:21:53.520Z`): **`5,584.98s` (~`1h 33m 05s`)**, SQLite-Wachstum `+11,382,784 B` (`22,126,592 B` -> `33,509,376 B`).
  - Exakte SQLite-Zeilendeltas: `sophia_episodes` `7,255 -> 7,306` (`+51`), `cognee_telemetry_events` `9,953 -> 10,417` (`+464`), `verified_findings_v4` `3,665 -> 3,667` (`+2`), `graph_nodes` `12,141 -> 23,891` (`+11,750`), `graph_edges` `12,066 -> 23,816` (`+11,750`), Katalogtabellen (`domain_patterns` `82`, `calibration_pairs` `16`, `multi_defect_combinations` `489`, `cognee_fp_penalties` `25`, `propertyspec_templates` `20`) `0` Delta. `cognee_feedback.json`: `208,716 B -> 349,764 B` (`407` Insights, Penalty-Keys `30 -> 31`).
- **Binär-Rollback- & Isolationsbefund (ehrlicher Gap-Bericht):**
  - `/usr/local/bin/shadow-rust-controller` und `/mnt/disks/shadow-data/bin/shadow-rust-controller` tragen beide SHA256 `f254b51747be7faa7a1794887e9309e3c2d36ef377aeb0c974e0d810fc2c248c` (identisch mit laufendem PID `2539933`). Eine Backup-Datei `/usr/local/bin/shadow-rust-controller.pre_cutover_v13.bak` existiert auf der VM **nicht**!
  - `rust_controller/src/storage_router.rs:450` hardcodiert `/mnt/disks/shadow-data/Shadow1/data/memory/asi_arch_memory.db` als Fallback ohne CLI/Env-Override für isolierte Daemon-Tests — daher wurde `daemon --iterations 1` bewusst **nicht** gegen Produktivpfade gestartet.
- **Cleanup verifiziert:** `/tmp/dr_restore_test_v13` und `/tmp/dr_and_ref_accept_20261117` wurden gelöscht (`ls -la /tmp/dr_*` -> `CLEANUP_VERIFIED_ABSENT`).

---

## Task 4: Read-Only Post-Cutover Korrelation (`PID 1853005` & Worker-Stagnation seit `04:17Z`, 2026-11-17T09:46Z..09:52Z)

### 1. Belegte Ursache für Stagnation von `scallop_protocol` & `triplet2_scallop_suilend_xoracle`
1. **Sofortiger Panic beim `04:18:50Z`-Neustart (`Move.toml`-Diamantabhängigkeit auf `0x2`):**
   - `eval.json` endete um `04:17:18.786Z` (`triplet2`, `cycle=1520`, `executions_total=136874`) bzw. `04:17:52.310Z` (`scallop_protocol`, `cycle=36430`, `executions_total=56108`) beim geordneten Stopp von `shadow-movy-orchestrator.service`.
   - Nach Start von `PID 1537945` (`04:18:50Z`) lösten beide Targets (`triplet2` bindet ebenfalls `-l .../scallop_protocol`) wegen geändertem `/mnt/disks/shadow-data/move_targets/sui_x_oracle/x_oracle/Move.toml` eine Dependency-Neuauflösung aus und crashten sofort an `crates/movy/src/main.rs:25` (`04:18:54.620Z` / `04:18:55.300Z`): `CoinDecimalsRegistry::Sui` (`local = ".../movy-sui-stds/..."`) kollidiert mit `XOracle::Sui` (`git = "https://github.com/MystenLabs/sui.git", rev = "mainnet"` im Symlink-Ziel `/mnt/disks/shadow-data/mainnet_defi_repos/sui-lending-protocol/contracts/sui_x_oracle/x_oracle/Move.toml`), während `scallop_protocol/Move.toml` auf `[dependencies.Sui]` kein `override = true` trägt.
2. **Dauerhafte Restart-Blockade durch Doppelzählung im Orchestrator:**
   - `scripts/movy_dual_solver_sync_orchestrator.py` (Lokal & VM `sha256: f4b4a377...769`) startet Worker per `subprocess.Popen(cmd_str, shell=True, ...)` (Zeile 368–370), erzeugt also `/bin/sh -c /usr/local/bin/movy sui fuzz ...` + `/usr/local/bin/movy sui fuzz ...`. `check_and_monitor_processes()` (Zeile 331–334) filtert nur `"grep"` und `"bash -c"`, nicht `"/bin/sh -c"`. Dadurch zählen 8 laufende Worker als `active_count = 16` (bzw. 7 als `14` nach dem Crash von `sui_x_oracle_rules` um `09:12:25Z` bei `cached_package_store.rs:189`), was `MAX_ACTIVE_MOVY_WORKERS = 10` (Zeile 150/351) dauerhaft reißt (`THROTTLED_RESOURCE_BUDGET`).
3. **Weitere Worker (17.43s Live-Delta):**
   - Aktiv voran schreiten `cetus_clmm` (`+466` Log-Execs, `26.74/s`), `suilend` (`+373`, `21.404/s`), `triplet1` (`+224`, `12.854/s`), `navi_prime` (`eval.json +626`, `cycle 20700->20710`, Log `4.51 GB`), `x_oracle` (`+12`, `0.689/s`), `deepbook` (`+2`, `0.115/s`, plus `replay-seed` PID `727487`).
   - `turbos_bucket_aftermath` (`PID 1538077`) stagniert bei `eval.json` `06:28:18Z` (`cycle 30`, `3221`), Log `Exec 3300` (`09:06:24Z`), `movy_fuzz::solver: Unsatisfiable` (`09:48:25Z`), `0` Exec-Delta in 17.43s.

### 2. Minimale Diff-Vorschläge (nur Diagnosevorschlag, hier nicht angewendet)
- **`/mnt/disks/shadow-data/move_targets/scallop_protocol/Move.toml` + `sui_x_oracle/x_oracle/Move.toml`:** `override = true` unter `[dependencies.Sui]` in `scallop_protocol/Move.toml` ergänzen und `[dependencies.XOracle]` auf `../x_oracle` umstellen (oder `Sui` in `sui_x_oracle/x_oracle/Move.toml` ebenfalls auf `movy-sui-stds` setzen).
- **`scripts/movy_dual_solver_sync_orchestrator.py` (Zeilen 331–338 & 368–374):** `Popen(shlex.split(cmd_str), shell=False, ...)` statt `shell=True` und `"/bin/sh -c"` ausschließen bzw. eindeutige `/movy_runs/<target>/`-Pfade zählen.
- **`/etc/logrotate.d/shadow-ops-logs`:** `/mnt/disks/shadow-data/movy_runs/*.log` mit `copytruncate` + `maxsize 50M` rotieren (`navi_prime.log` belegt `4.51 GB`, `/dev/root` bei **`95%` = `229G/242G`**).

### 3. Post-Cutover Telemetrie `PID 1853005` (`>= 2026-11-17T04:37:00Z`)
- **Systemd & Binaries:** `shadow-rust-controller` (`PID 1853005`, Start `04:37:41Z`, `NRestarts=0`, EXE-SHA256 `273ab345...fe4`, `.pre_cutover_v13.bak` `f254b517...48c` jetzt vorhanden) und `shadow-prometheus-exporter` (`PID 1853036`, `8fa12f59...b9`) sowie PARALLAX `:9002/:9005` (`PID 872/873`, `shadow_sui_fork_real_up=1`) laufen stabil.
- **Cloud Logging (mit `--billing-project=shadow-511912`):** Aktiver Ingress nach `04:37Z` in `movy_logs` (`navi_prime.log` bis `09:41:59Z`, `shadow-rust-controller.log` `step=533` bis `09:48:21Z`), `ucb1_and_execution_jsonl` (`eval.jsonl` bis `09:42:13Z`, `execution_events.jsonl` / `ucb1_bi_telemetry.jsonl` bis `09:48:05Z`), `0` Cloud-Logging-Einträge mit `severity>=ERROR`.
- **Cloud Monitoring & Ops-Agent-Befunde:** `1221` Punkte (`04:37:13Z..09:42:28Z` / `1222` Punkte `movy_campaign_*`) bestätigen `shadow_neo4j_nodes_total 11005->12502`, `shadow_dual_solver_total_races 9136->42048`, `shadow_bigquery_vectors_synced 0->67866`, `shadow_spanner_docs_indexed 0->1689`, flache `scallop_protocol`/`triplet2`-Zähler sowie `otelopscol[3418]`-Drops um `04:49:53Z` (`29` Items) & `06:40:03Z` (`26` Items) wegen Logzeilen `899.4K..1.00M > 256.0K` Limit.
- **Host/Stores (RO):** `/dev/root` **`95%` (`229G/242G`, `13G` frei)**, `/dev/shm` `2%`, RAM `27,636 MiB / 96,550 MiB` (`68,914 MiB` frei, `loadavg 17.45`), `ops_watchdog_alerts.json`: `0 CRITICAL`, `14 WARNING` (`env.bin < 5 MB`); SQLite `ok` (`7869` Sophia-Episoden, `12697` Cognee-Events, `3666` Verified-Findings); Neo4j `:7474` (`12519` Nodes, `18237` Rels, `0/1326` ohne UCB1); `kuzu_l2_db` RW-gesperrt durch `shadow-movy-engine`.

