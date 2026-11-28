# GCP `shadow-control` Live Verification & CI/Sonar Gate Report (`273edd18`)

**Date (UTC):** `2026-11-27T23:48Z` – `2026-11-27T23:58Z`  
**Verified Commit:** `273edd188713fa118ddd69f3889dbf838c2ebb60` (`feat/movy-01-06-integration`, PR `#3`)  
**Verifier:** `@vm-gcp-verify-28` (Single-Writer Claim: this report + GCP `shadow-control` verification only; 0 DB resets, 0 Mainnet TX, 0 code edits)

---

## 1. CI & SonarQube Quality Gate Status (`273edd18`)

### 1.1 GitHub Actions (`origin`)
- **Workflow Run:** `CI` Run ID [`46084163697`](https://github.com/SHADOWBASAR/Shadow1/actions/runs/46084163697)
- **Trigger / Branch:** `pull_request` on `feat/movy-01-06-integration` (PR `#3`), `headSha = 273edd188713fa118ddd69f3889dbf838c2ebb60`
- **Status / Conclusion:** `completed` / **`success`** (`2m15s`, created `2026-11-27T23:44:33Z`)
- **Jobs (4/4 `success`):**
  - `python`: `completed` / `success`
  - `rust-workspace`: `completed` / `success`
  - `rust-movy-adapters`: `completed` / `success`
  - `rust-controller`: `completed` / `success`
- *Note:* `gh pr view 2 --json statusCheckRollup` and `gh api .../check-runs` returned HTTP `403` (`Resource not accessible by personal access token`), whereas `gh run list --commit 273edd188713fa118ddd69f3889dbf838c2ebb60` and `gh run view 46084163697` returned full run & job results.

### 1.2 GitLab CI (`antifalse-group/Shadow1`)
- **Pipeline:** [`#3125376141`](https://gitlab.com/antifalse-group/Shadow1/-/pipelines/3125376141) (`IID #72`)
- **Branch / SHA:** `feat/movy-01-06-integration`, `sha = 273edd188713fa118ddd69f3889dbf838c2ebb60` (`source = push`)
- **Status:** **`success`** (`duration = 233s`, finished `2026-11-27T23:48:30.842Z`)
- **Jobs (5/5 `success`):**
  - `security-and-release-gate` (`quality_and_security`): `success` (`29.01s`)
  - `telemetry-ipc-and-atlas-contracts` (`verify`): `success` (`50.88s`)
  - `rust-controller-and-crates-verify` (`verify`): `success` (`204.66s`)
  - `multi-graph-and-leontief-parity` (`verify`): `success` (`52.11s`)
  - `index-and-guards` (`verify`): `success` (`45.47s`)

### 1.3 SonarQube Quality Gate (`SHADOWBASAR_Shadow1`)
- **PR `#3` (`feat/movy-01-06-integration`):** **`OK`**
  - `new_reliability_rating`: `1` (`A`, threshold `<= A`) — `OK`
  - `new_security_rating`: `1` (`A`, threshold `<= A`) — `OK`
  - `new_maintainability_rating`: `1` (`A`, threshold `<= A`) — `OK`
  - `new_duplicated_lines_density`: `2.1%` (threshold `<= 3%`) — `OK`
  - `new_security_hotspots_reviewed`: `100.0%` (threshold `>= 100%`) — `OK`
- **Branch `--branch feat/movy-01-06-integration`:** `NOT_COMPUTED` (SonarCloud analyzes PR `#3` directly rather than standalone branch).

---

## 2. GCP `shadow-control` Deployment & Configuration Check

### 2.1 Deployed Script SHA-256 Parity (`273edd18`)
Verified identical SHA-256 hashes between local [Shadow1](file:///C:/Users/User/Desktop/Shadow1) and both GCP directories (`/mnt/disks/shadow-data/Shadow1` and `/mnt/disks/shadow-data/Shadow1_release`):
- [movy_dual_solver_sync_orchestrator.py](file:///C:/Users/User/Desktop/Shadow1/scripts/movy_dual_solver_sync_orchestrator.py): `c9bbd203cbfef04cc20fbdecd2e4c7e4725521ec47669d248b3e5495f8b1eed2`
- [shadow_movy_l0_l9_engine.py](file:///C:/Users/User/Desktop/Shadow1/scripts/shadow_movy_l0_l9_engine.py): `c4aa4fcc121e3214f84ccf8da396bdf4368ac42bab027855439048442b7e60c4`

### 2.2 `SHADOW_MAX_MOVY_WORKERS` & Systemd Unit State
- Checked `/etc/systemd/system/shadow-movy-orchestrator.service`, `/etc/systemd/system/shadow-movy-orchestrator.service.d/memory-cap.conf` (`MemoryHigh=48G`, `MemoryMax=56G`), and `systemctl show -p Environment shadow-movy-orchestrator shadow-movy-engine`.
- **Finding:** `SHADOW_MAX_MOVY_WORKERS=6` is **not** explicitly set in the systemd unit or drop-in (`Environment=GOOGLE_CLOUD_PROJECT=shadow-511912 PYTHONUNBUFFERED=1 PATH=/mnt/disks/shadow-data/Shadow1/.venv/bin:/usr/local/bin:/usr/bin:/bin`).
- However, in the deployed `273edd18` scripts, `main()` in [movy_dual_solver_sync_orchestrator.py](file:///C:/Users/User/Desktop/Shadow1/scripts/movy_dual_solver_sync_orchestrator.py#L6338-L6341) sets `os.environ.setdefault("SHADOW_MAX_MOVY_WORKERS", "6")` and [RamGuard](file:///C:/Users/User/Desktop/Shadow1/scripts/shadow_movy_l0_l9_engine.py#L2133-L2161) enforces `DEFAULT_MAX_WORKERS = 6` and `DEFAULT_MIN_AVAIL_RAM_MB = 8192`.
- Pre-restart observation: `shadow-movy-engine` (`PID 2167462`) and `shadow-movy-orchestrator` (`PID 2167491`) had been running for `17h15m` (predating `273edd18`), had **`11`** `movy` processes (`9` active + `2` defunct/RSS=0 zombies), and host swap usage was **`8285 MiB`** (`> 4 GiB`), with `/mnt/disks/shadow-data/movy_orchestrator_systemd.log` stalled since `2026-11-27T17:18:57Z`.

---

## 3. Controlled Restart (`shadow-movy-engine` + `shadow-movy-orchestrator`) & Readback

### 3.1 Pre-Restart Backups (0 DB-Reset)
Saved to `/mnt/disks/shadow-data/backups/20261128_verify/` on `shadow-control`:
- `movy_l0_l9_status.json`: `adad6a64a87ace83d0238f4345892740bfa7d0b6b454766a680de271d3cda0ea`
- `shadow-movy-engine.service`: `98e9730e7cfd1d4feba43d62f2261be26c081d2e68ed3525bf11916c64c0daca`
- `shadow-movy-orchestrator.service`: `5a5ed403a694b658bc0b85a07b82afffd774611069a0c060ede2750909d009c6`

Executed `sudo systemctl daemon-reload` (clearing stale on-disk unit warnings) and `sudo systemctl restart shadow-movy-engine shadow-movy-orchestrator`, then waited `15s+` for readback.

### 3.2 Before vs. After Measurement Table

| Metric / Endpoint Field | Pre-Restart (`~23:55Z`) | Post-Restart (`~23:57Z`) | Delta / Status |
|---|---|---|---|
| `shadow-prometheus-exporter` | `active` | `active` | Healthy |
| `shadow-movy-engine` | `active` (uptime `17h15m`) | `active` (`PID 23829`, Cycle 1) | Restarted cleanly |
| `shadow-movy-orchestrator` | `active` (uptime `17h15m`) | `active` (`PID 23812`) | Restarted cleanly |
| `shadow-rust-controller` | `active` (`PID 3479867`) | `active` (`PID 3479867`) | Untouched |
| `pgrep -c movy` | **`11`** (`9` active + `2` defunct) | **`6`** (`6` active, `0` defunct) | **Capped at 6 (`RamGuard`)** |
| `free -m` RAM Used / Avail | `42500` / `54050 MiB` | `32672` / `63877 MiB` | **`-9828 MiB` used / `+9827 MiB` avail** |
| `free -m` Swap Used / Free | `8285` / `8098 MiB` | `8206` / `8177 MiB` | `-79 MiB` swap used |
| `:9101/dataflow` `vm_resources.load_1m` | `12.61` | `7.48` | `-5.13` load |
| `:9101/dataflow` `vm_resources.ram_avail_mb` | `55302` | `64229` | `+8927 MiB` |
| `:9101/dataflow` `vm_resources.swap_used_mb` | `8285` | `8206` | `-79 MiB` |
| `:9101/dataflow` `vm_resources.active_framework_procs` | `9` | `6` | **Capped at 6** |
| `:9101/dataflow` `knowledge_and_graphs.domain_pack_loaded` | `false` | `false` | See §4 Gap #1 |
| `:9101/dataflow` `knowledge_and_graphs.kuzu_w_complete` | `true` | `true` | Complete (`9031` nodes, `10979` edges) |
| `:9101/dataflow` `strategy_pivots_total` | `0` | `0` | See §4 Gap #4 |
| `:9101/dataflow` `framework_performance` | `targets_scanned=0, stagnant_targets=0` | `targets_scanned=0, stagnant_targets=0` | See §4 Gap #2 |

### 3.3 Post-Restart `:9101/metrics` (7 New Gauges + Dataflow)
Measured directly from `http://127.0.0.1:9101/metrics` on `shadow-control`:
- `shadow_vm_ram_avail_mb 64847`
- `shadow_vm_swap_used_mb 8206`
- `shadow_vm_load_1m 8.21`
- `shadow_vm_active_framework_procs 6`
- `shadow_framework_stagnant_targets 1`
- `shadow_strategy_pivots_total 0`
- `shadow_domain_pack_loaded 0.0`
- Dataflow metrics: `shadow_dataflow_sbf_valid 1`, `shadow_dataflow_sbf_rows 14`, `shadow_dataflow_ipc_streams_count 4`, `shadow_dataflow_e1_hints_total 14`, `shadow_dataflow_e2_verified_total 0`, `shadow_dataflow_e3_replayed_total 0`, `shadow_dataflow_ig_per_sec_latest 1.0830075`.

### 3.4 `RamGuard`, Kùzu & F-28 Preservation Readback
- Orchestrator log (`23:56:26Z`) confirms `RamGuard` cap in action: skipped spawning 6 extra targets (`triplet2_scallop_suilend_xoracle`, `suilend`, `sui_x_oracle_rules`, `turbos_bucket_aftermath`, `w9_clmm_hydrated`, `w10_orderbook_hydrated`) with `to honor resource budget (RAM=21.56%-21.61%, SHM=11.2%, active=6)`.
- Orchestrator log (`23:56:27Z`–`23:56:45Z`) confirms Neo4j L3 sync (`48946` nodes, `52991` relationships), Kùzu `kuzu_db` RO verified (`FunctionNode=4147, ProtocolNode=17, MissionTripletNode=796, DualGraphNode=174, CpgVectorNode=4248`), `kuzu_l2_db` RO verified (`Function=8558, SharedObject=62, Package=62, Oracle=92`), and `10` grounded SAT witnesses injected (`83` grounded SAT races / `150908` total races).
- `asi_arch_memory` preserved intact (`0` DB resets): `verified_findings_v4_total = 3185`, `sophia_episodes_total_by_verdict = {verified_pattern: 16, rejected_lint_fp: 1, CONSOLIDATION_ACTIVE: 1238, VERIFIED_SYSTEMIC_CASCADE: 4163}`.
- `ipc_bus`: `validation_queue_total = 807` (`UNPROVEN`/`NONE`), `smt_witnesses_sat_total = 182`, `leontief_priors_rows = 62`, PARALLAX `:9002/:9005` both `UP`.

---

## 4. Open Issues / Real Gaps Observed (0 Fakes)

1. **`domain_pack_loaded = false` (`shadow_domain_pack_loaded 0.0`) due to file permissions:**  
   `/mnt/disks/shadow-data/Shadow1/data/knowledge/domain_live_pack.json` exists (`196` bytes, `generated_at=2026-11-27T23:47:03Z`, `domain_pack_loaded=true`, `g1_triples_total=94`, `g1_hits=94`, `kuzu_w_rows_upserted=94`), but is owned by `root:root` with mode **`0640`** (`-rw-r-----`). Because `shadow-prometheus-exporter` runs as `User=User`, `_check_domain_pack_loaded()` catches `OSError` and returns `False`. Also absent in `/mnt/disks/shadow-data/Shadow1_release/data/knowledge/`.
2. **`/dataflow` `framework_performance.targets_scanned = 0` vs. `/metrics` `shadow_framework_stagnant_targets = 1`:**  
   In [shadow_dataflow_analytics.py](file:///C:/Users/User/Desktop/Shadow1/scripts/monitoring/shadow_dataflow_analytics.py#L243-L248), `_read_framework_performance()` resolves `memory_dir.parent / "movy_runs"` (`/mnt/disks/shadow-data/Shadow1_release/data/movy_runs`, absent) when `SHADOW_MOVY_RUNS_DIR` is unset, whereas `shadow_prometheus_exporter.py` reads `/mnt/disks/shadow-data/movy_runs` directly.
3. **Orchestrator Leontief t->t+1 import guard skipped:**  
   `/mnt/disks/shadow-data/movy_orchestrator_systemd.log` (`23:56:45Z`) logged:  
   `[Leontief t->t+1] Import guard skipped recompute: cannot import name 'PROTOCOLS_17' from 'edge_memory.kuzu_cpg_engine' (/mnt/disks/shadow-data/Shadow1/edge_memory/kuzu_cpg_engine.py)` — only the 5 scripts were copied without syncing `edge_memory/kuzu_cpg_engine.py`.
4. **`strategy_pivots_total = 0` (`NO_PIVOTS_FILE` yet):**  
   `shadow-movy-engine` was restarted at `23:56:24Z` and was still in Cycle 1 (`L0`–`L2` staging swap takes several minutes before reaching `L4`–`L7` where `evaluate_and_apply_strategy_pivot()` writes `/dev/shm/shadow_ipc/strategy_pivots.jsonl`).
5. **Swap still at `8206 MiB`:**  
   Likely held by long-running `shadow-rust-controller` (`PID 3479867`, `5.15 GB` RSS) and OS anonymous pages; capping Movy at `6` workers freed `~9.8 GiB` RAM and cut load from `12.66` to `7.48–8.21`.
6. **Systemd `SHADOW_MAX_MOVY_WORKERS=6` env var not yet in drop-in:**  
   Currently enforced by Python `os.environ.setdefault(..., "6")` inside `273edd18`; adding `Environment="SHADOW_MAX_MOVY_WORKERS=6"` to `/etc/systemd/system/shadow-movy-orchestrator.service.d/memory-cap.conf` (and `shadow-movy-engine.service.d/`) would make it explicit at the systemd level as well.
