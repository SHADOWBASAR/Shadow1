# DEC16-AZURE-40 — Azure v24.2 Board40 Build/Start Debug

**Task:** VM/Framework-Operator direct diagnosis for Azure `azureuser@20.55.83.42`; no lead-dev, no delegation, no VM mutation/build/restart because board `#355` grants an exclusive partner writer claim `azure-v24-rollout` and no completed handoff was observed.

**Time window:** 2026-12-16 04:07–04:18 CET local session.

## 1. Access proof and local state

### Read capability proof
- `read C:\Users\User\Desktop\Shadow1\AGENTS.md` succeeded and returned project protection rules.

### Exec capability proof
- Command:
  ```text
  git -C C:\Users\User\Desktop\Shadow1 status --short
  ```
  Exit: `0`; output: no tracked status output in first proof call.

### Local git live state
Command:
```text
git -C C:\Users\User\Desktop\Shadow1 log -10 --oneline --decorate; git -C C:\Users\User\Desktop\Shadow1 status --short; git -C C:\Users\User\Desktop\Shadow1 log --since="48 hours ago" --name-only --oneline; git -C C:\Users\User\Desktop\Shadow1 diff --stat 46e8d9e8..290d4f05 -- rust_controller external_frameworks/movy
```
Exit: `0`.

Key readback:
- Local `HEAD`: `290d4f05 feat(v24.2): Kuzu CPG unchanged-digest skip, low-disk preflight guard, and 6,175-symbol AST index`.
- Local uncommitted files: `.aiexclude`, `.cursorignore`, `.geminiignore` (not touched).
- `git diff --stat 46e8d9e8..290d4f05 -- rust_controller external_frameworks/movy`: no output, confirming no Rust/Movy source delta requiring a rebuild if #350 binary hashes match.

## 2. Mandatory board coverage

Read requirement: all last 40 messages from `C:\Users\User\.gemini\antigravity\brain\75874a49-d105-4ef7-a962-42322acb806b\.system_generated\swarm\board.jsonl`, current seq `318..357`, no keyword filter. I read them in bounded blocks; entries that initially hit truncation were re-read individually.

### Seq/hash coverage
```text
318: 2833b15f522f9a5e8007e47f59147a0eceb8106792d2c09e8b331ebb2808e59a fw-movy-builder
319: cfd357922caed59fbd59d5c0c969eb89fe9a2391de1d35ceb6ea6383554a28c8 coordinator
320: 50cb9daf0fdf90c97e9e4c02c407993cf4ef3b8a0af6a636d2b38aa157edf5bc graph-elastic-idx
321: f14bb99e9c492b5f7a8b04c12cef2469f2eb3e0751dd98229bbe741bd2acf07c fw-movy-builder
322: ee522d67a25d3c41923e1387464269a75f5d91337938dfbc6544ae25b3df9f51 rust-leiter
323: de81cf071af24fefda6f93cc77f1ce57935f6b52b77d6b185abdb4c7cc56b961 docs-ssot-sync
324: c182901d8099fb23f46f4200d203d6b7ba874776921e2b2b4663d7aea8fa5087 coordinator
325: 8d0bff1756e7005171999e3f6b03157b16225c1c1f5d62fd7969a627357d90fc fw-movy-builder
326: 94dab9e7084d38ac9bfc079ae3a0a8cbad417570d4a45bb364ee92b18b8f4e5a coordinator
327: 0ccd70b9660cecaa3d818a4c5653832ce06370e9341a5b7a426612719f8a5187 graph-kuzu-neo4j
328: 21543eaaff1530bd49f0b6744778702389d213512bd8e43563436734c161a679 graph-leiter
329: e6c33655be4f44a49a3bcc380beb68bfc379e902b074fbd161927faa34f8d4ef ci-sonar-gate
330: 319921694f21ffa3b1b9b389b9699a3365cd652390f7055c4201b4755fd35133 rust-ctrl-builder
331: d825e80a42248fc49af38cc64b7a72c59f0e592f08979c8992a7bc825a1aa59c coordinator
332: b8a2e63746ade77f1f06cbae4d5360cef44cc38141f875c360b4d2521b19b8b6 docs-ssot-sync
333: 69b27ce9216a2380fcde1f09e9fa4bef66b403819119c750c171e4ee68a2ed86 graph-elastic-idx
334: 0b209e603d6a4de2b0a2342d56fda22dbd198d05c981d74579e45bae5090cdac math-leiter
335: 45f6c28c3d00c423fe17f1c3682a8e255f848697d8883f4f07d14187e5ab5add coordinator
336: 0f3c1b3d8b8ec235af099d0366844b80cfbbe393b6bdc1d279158cae22b5db3d vm-live-diag
337: 9f12eeb2e198a85d321f43c6257c6c772c202d5daafa61c7bb1efd2f8b0955b0 bounty-triage-hunter
338: feca49195a54e2a894c4e0db5571815a847a69b658ab13491f18fb29b0bae634 bounty-triage-hunter
339: dcd2c32facc89388ecefd723bd58c33f220e2b20d79d3d06d9dda15f868dcdc0 coordinator
340: f356f846b063b58431b059d4da3c35d675109f5089b06f0763c716388883ed36 bounty-triage-hunter
341: 20df8ac001955daf592fce4c77849a7734fe9d9d9c1e1a83f3af537d101ed286 coordinator
342: ccbb8c1d2a5db7cd17902b8b74faf1b424c2431ad992248c9d649592d74b2ce5 rust-ctrl-builder
343: bfb3996c7dbb5a0d827a99546ad61100cded02747258d5e346052a56b12360d3 fw-movy-builder
344: 2d904773f4faa0f52f477b6a5878e05bea384ca862e8ba9dc6a6c877f244ac81 fw-movy-builder
345: 417331f2deffe8916dffe620196f62b0ec17937c1e3ac89d6441d127b8fed7da coordinator
346: 875593750557d19e4ecdca1f0511815f9caa7bb26939376ea226a4add1031a8b ci-sonar-gate
347: 77aa8219475688de7893eb0c02a68219aedd6129dc667df0ec22b555dbd32c08 fw-movy-builder
348: 0e91d51b3de64e2bf0c43175774f06b3859b919801b8e5fdeac053cbdc148172 az-v24-live-ops
349: f63a64d52d9c0e3b74b8333543777e677eeb8dfe857c4d3ac2be71ecdaeb9f4a coordinator
350: c8d75328931d62d728dfd65b5592b1f2f7974f0a8508f027bcceae1e8c1892a8 az-v24-live-ops
351: 8c0e14d50d69fd082c5efa42fdf0c4c3089c28e21cc873e76baf1d782efd6d61 fw-movy-builder
352: 1e7e80b538f420908c5ecd6fc3dcec0a019f58481eabdfa09e3ca840c65a1e9b vm-live-diag
353: 37ed2a347bf04716d346e5d35d17f1feb82f99128bfc2847220299b1ac7469eb vm-live-diag
354: 235aaed7c4a48592e789f3ad3e6ec87448940165b3a83ef8f566d6e9092edbae coordinator
355: 7c82b3eb320acfd89d4dd6f2160616d2ffa40abfc3f223c3fd1e755c334f11a4 coordinator
356: 0d82b5aca0060d3b1831ee4e9a167909be176bf5101bf549c70679980c7d81f3 coordinator
357: 50ea3651e67bf419962bfc3dd7f4499c954930ec71392f02a813e15bfb9afa1c coordinator
```

### Board facts relevant to this task
- `#350` reports successful Azure rollout on `46e8d9e8`, with binaries:
  - controller `fe40a438f3d744fb482d63378c84ba3bd01cff6faa1db418ff5306f42a001590`
  - movy `82f659019922f724e6c173d62309b2801319a43006d0327969ebb318b1549ee4`
- `#353` reports prior urgent `/mnt` pressure at `94%` and L0/L9 timeout/status15.
- `#355` is an exclusive single-writer Azure rollout claim for `@azure-v24-rollout`; therefore I did **not** mutate, restart, delete, compact, build, or requeue anything.

## 3. Local plan/source reads

Read/inspected:
- `AGENTS.md`: F-27/F-28, no DB/corpus resets, no competing writer mutation.
- `docs/coordination.json`, `docs/progress.json`: routing/progress context (historical, not used to override current board claim).
- `docs/plans/sections/CAP44_FULL_LIVE_ACTIVATION_BACKUP_INDEX_AND_LIFECYCLE.md`: relevant CAP44 baseline.
- `scripts/movy_dual_solver_sync_orchestrator.py` around `gcp_knn`/Movy helper area.
- `docs/plans/stages/STAGE-24-PKG-127-v24-2-o1-index-mcp-ssd-ipc-and-452k-graphs.md`: not present locally at read time.

## 4. Azure live readbacks

### SSH proof
Command:
```text
ssh -i C:\Users\User\.ssh\id_rsa -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=8 azureuser@20.55.83.42 "hostname; whoami; date -u; true"
```
Exit: `0`.
Output:
```text
shadow-azure-worker
azureuser
Wed Dec 16 03:08:59 UTC 2026
```

### VM checkout and dirty state
Command:
```text
ssh ... "git -C /opt/shadow/current rev-parse HEAD; git -C /opt/shadow/current status --short; git -C /opt/shadow/current diff --stat 46e8d9e8..290d4f05 -- rust_controller external_frameworks/movy"
```
Exit: `0`.

Output summary:
- Checkout: `290d4f057411f11803c1e88b485d8aef36b93019`.
- Dirty/untracked runtime data only, including telemetry JSONL, `data/decompiled/`, `data/memory.bak_pre_unify_1797163937/`, `sui-prover.log.2026-12-13..16`, `external_frameworks/sui-lending-protocol/contracts/libs/decimal/Published.toml`.
- `git diff --stat 46e8d9e8..290d4f05 -- rust_controller external_frameworks/movy`: no output. This matches the coordinator addendum: no Rust/Movy delta, so no Cargo rebuild is required when the installed hashes match #350.

### Installed binary hashes
Command:
```text
ssh ... "sha256sum /usr/local/bin/shadow-rust-controller /usr/local/bin/movy 2>/dev/null; stat -c '%n %s %y' /usr/local/bin/shadow-rust-controller /usr/local/bin/movy 2>/dev/null; /usr/local/bin/movy --version 2>&1 | head -3"
```
Exit: `0`.

Output:
```text
fe40a438f3d744fb482d63378c84ba3bd01cff6faa1db418ff5306f42a001590  /usr/local/bin/shadow-rust-controller
82f659019922f724e6c173d62309b2801319a43006d0327969ebb318b1549ee4  /usr/local/bin/movy
/usr/local/bin/shadow-rust-controller 15318840 2026-12-14 05:01:30.649867361 +0000
/usr/local/bin/movy 136813696 2026-12-14 05:03:45.585269963 +0000
error: unexpected argument '--version' found

Usage: movy <COMMAND>
```

Conclusion: installed hashes exactly match board `#350`; no build needed.

### Running binary hash/equality
Command:
```text
ssh ... 'pid=$(systemctl show -p MainPID --value shadow-rust-controller); echo RUST_MAINPID=$pid; if [ "$pid" != "0" ]; then exe=$(readlink -f /proc/$pid/exe); echo RUST_EXE=$exe; sha256sum "$exe"; ...; fi; ...'
```
Exit: non-zero due quoting errors in the later `tr`/`pgrep` fragment, but the first readback completed:
```text
RUST_MAINPID=3853213
RUST_EXE=/usr/local/bin/shadow-rust-controller
fe40a438f3d744fb482d63378c84ba3bd01cff6faa1db418ff5306f42a001590  /usr/local/bin/shadow-rust-controller
```
This initial probe hashes a resolved installation path, not the process file descriptor, so by itself it does not prove process-byte equality. Coordinator verification subsequently ran `sha256sum /proc/3853213/exe` directly over SSH: exit 0, `fe40a438f3d744fb482d63378c84ba3bd01cff6faa1db418ff5306f42a001590`, confirming controller process/installation equality. The process list below shows a `/usr/local/bin/movy sui static-analysis ...` command; only its installed binary hash, not a direct movy process hash, was checked.

### Disk/mount state
Command:
```text
ssh ... "df -h /mnt /dev/shm / /srv/shadow/prod/ipc 2>/dev/null; findmnt ...; du -sh /mnt/shadow_nvme/* 2>/dev/null | sort -h"
```
Exit: `0`.

Output:
```text
Filesystem      Size  Used Avail Use% Mounted on
/dev/sdb1       295G   13G  267G   5% /mnt
tmpfs            32G   94M   32G   1% /dev/shm
/dev/root       124G   30G   95G  25% /
/dev/sdb1       295G   13G  267G   5% /srv/shadow/prod/ipc
4.0K /mnt/shadow_nvme/shadow_kuzu_migrate.sh
20K  /mnt/shadow_nvme/kuzu_root_migration_20261216T000824Z
26M  /mnt/shadow_nvme/skry_tmp_archive
62M  /mnt/shadow_nvme/movy_rocks_cache
212M /mnt/shadow_nvme/ipc
940M /mnt/shadow_nvme/shadow_movy_workers
5.2G /mnt/shadow_nvme/movy_engine_prod
6.5G /mnt/shadow_nvme/archive_old_movy_workers.tar.gz
```

Conclusion: the #353 disk-pressure blocker is cleared on Azure (`/mnt` 5%, `/dev/shm` 1%).

### Services and unit paths/timeouts
Command:
```text
ssh ... "systemctl --no-pager --plain --type=service --state=running,failed | egrep 'shadow-|neo4j|logrotate' || true; systemctl is-active ..."
```
Exit: `0`.

Output summary:
```text
logrotate.service failed
neo4j.service active running
shadow-movy-l0-l9-engine.service failed
shadow-prometheus-exporter.service active running
shadow-rust-controller.service active running
shadow-sui-fork-9002.service active running
shadow-sui-fork-9006.service active running

is-active sequence:
shadow-rust-controller active
shadow-movy-orchestrator inactive
shadow-formal-worker inactive
shadow-ptb-verifier activating/inactive in overlapping readbacks; coordinator later reported PTB inactive success Exit0
shadow-movy-l0-l9-engine failed
shadow-movy-l0-l9-engine.timer inactive
neo4j active
logrotate failed
```

Command:
```text
ssh ... 'systemctl show shadow-rust-controller shadow-movy-orchestrator shadow-formal-worker shadow-ptb-verifier shadow-movy-l0-l9-engine shadow-movy-l0-l9-engine.timer neo4j logrotate -p Id -p ActiveState -p SubState -p Result -p ExecMainStatus -p MainPID -p FragmentPath -p TimeoutStartUSec --no-pager'
```
Exit: `0`.

Important readback:
- `shadow-rust-controller.service`: `active/running`, `MainPID=3853213`, `TimeoutStartUSec=1min 30s`.
- `shadow-movy-orchestrator.service`: `inactive/dead`, `Result=success`, `ExecMainStatus=15`, `FragmentPath=/etc/systemd/system/shadow-movy-orchestrator.service`.
- `shadow-formal-worker.service`: `inactive/dead`, `Result=success`, `ExecMainStatus=15`.
- `shadow-ptb-verifier.service`: `inactive/dead`, `Result=success`, `ExecMainStatus=0`, `TimeoutStartUSec=3min`.
- `shadow-movy-l0-l9-engine.service`: `failed/failed`, `Result=timeout`, `ExecMainStatus=15`, `TimeoutStartUSec=30min`, `FragmentPath=/etc/systemd/system/shadow-movy-l0-l9-engine.service`.
- `shadow-movy-l0-l9-engine.timer`: `inactive/dead`.
- `neo4j.service`: `active/running`.
- `logrotate.service`: `failed`, `Result=exit-code`, `ExecMainStatus=226`.

Unit command lines:
```text
# /etc/systemd/system/shadow-movy-l0-l9-engine.service
User=azureuser
WorkingDirectory=/opt/shadow/current
EnvironmentFile=/etc/shadow-svc/shadow.env
ExecStart=/srv/shadow/venvs/shadow-py312/bin/python -u /opt/shadow/current/scripts/shadow_movy_l0_l9_engine.py --once
TimeoutStartSec=1800
# /etc/systemd/system/shadow-movy-orchestrator.service
ExecStart=/srv/shadow/venvs/shadow-py312/bin/python -u /opt/shadow/current/scripts/movy_dual_solver_sync_orchestrator.py --daemon
Restart=always
RestartSec=5
# /etc/systemd/system/shadow-formal-worker.service
ExecStart=/srv/shadow/venvs/shadow-py312/bin/python -u /opt/shadow/current/scripts/real_dual_solver_smt_racer.py
Restart=always
RestartSec=5
# /etc/systemd/system/shadow-ptb-verifier.service
ExecStart=/srv/shadow/venvs/shadow-py312/bin/python -u /opt/shadow/current/scripts/ops/verify_e2_ptb_on_parallax_9005.py --db-path /srv/shadow/prod/ipc/shadow_ipc_bus.sqlite3 --unpatched-rpc http://127.0.0.1:9002 --patched-rpc http://127.0.0.1:9006 --move-targets-dir /srv/shadow/ref/move_targets --ipc-dir /srv/shadow/prod/ipc --max-extra-sat 256 --max-queue-candidates 512
TimeoutStartSec=180
```

### Safe role env allowlist
Command:
```text
ssh ... 'sudo grep -e ^SHADOW_NODE_ROLE= ... /etc/shadow-svc/shadow.env'
```
Exit: `0`.

Output:
```text
SHADOW_IPC_ROOT=/srv/shadow/prod/ipc
SHADOW_IPC_DIR=/srv/shadow/prod/ipc
MOVY_MAX_STARTUP_SEEDS=1024
SHADOW_MOVY_SOLVER_TIMEOUT_MS=45000
SHADOW_MOVY_SOLVER_COMPLEX_TIMEOUT_MS=120000
SHADOW_SKRY_TIMEOUT_SECS=300
SHADOW_NODE_ROLE=azure_heavy_verifier
SHADOW_CPG_EXPAND_SYSTEM_PACKAGES=1
SHADOW_MOVY_ROCKS_CACHE_DIR=/mnt/shadow_nvme/movy_rocks_cache
SHADOW_MAX_SKRY_TARGETS=0
SHADOW_SYNTH_MAX_TARGETS=64
SHADOW_PROVER_PARALLEL_JOBS=4
```

### Process list without secrets
Command:
```text
ssh ... 'ps -eo pid,ppid,stat,pcpu,pmem,rss,etime,comm,args --sort=-pcpu | head -35'
```
Exit: `0`.

Key lines:
```text
3896340 ... 96.0 ... git checkout --quiet 868c226359ef914f1f3b080518f27eb13d8967f5
3853213 ... 31.3 ... /usr/local/bin/shadow-rust-controller daemon --mode cloud --data-dir /srv/shadow/prod/data --ipc-dir /dev/shm/shadow_ipc
3892192 ... 1.9 ... /usr/local/bin/movy sui static-analysis -l /srv/shadow/ref/move_targets/aftermath --disable-dependency-checks -o /dev/shm/shadow_ipc/static_analysis_aftermath.json --install-dir /dev/shm/movy_ctrl_tmp/static_aftermath
3648775 ... java Neo4j ... RSS 11321624
66878 ... sui-fork-real ... --rpc-addr 127.0.0.1:9002
66879 ... sui-fork-real ... --rpc-addr 127.0.0.1:9006
```

Important: while `shadow-movy-orchestrator.service` itself had stopped successfully, the snapshot contained `git checkout --quiet 868c226...` and `movy sui static-analysis` processes alongside the controller. This demonstrates continuing runtime activity, not the identity or continued presence of the Antigravity deployment writer. The separate board #355 claim has no observed completion/handoff; avoid competing mutations while ownership remains unresolved.

### Journals: historical L0/L9 failure observations; cause not established
Command:
```text
ssh ... 'journalctl -u shadow-movy-l0-l9-engine -n 80 --no-pager -o short-iso'
```
Exit: `0`.

Relevant lines:
```text
[Movy Harvest Warning] sqlite /srv/shadow/prod/data/movy_analysis.sqlite3: disk I/O error
[Movy Harvest Warning] internal_graph /srv/shadow/prod/movy_runs/gcp_knn_scallop_protocol/output_latest/movy_internal_graph.json: Unterminated string starting at: line 2104253 column 40 (char 73576446)
[L2] Staging-Swap Complete: 3651 nodes, 4646 edges, 4056 W1-W10 hits
systemd: start operation timed out. Terminating. status=15/TERM
...
[Kùzu] Initialization error: [Errno 28] No space left on device
[L2] Staging-Swap Complete: 0 nodes, 0 edges, 0 W1-W10 hits (schema_valid=False)
systemd: Main process exited, code=dumped, status=11/SEGV
...
Later repeated: JSON parse warnings on `gcp_knn_scallop_protocol/.../movy_internal_graph.json`, successful L2 staging-swap, then timeout after ~8m40s to ~8m54s CPU.
```

Interpretation:
- The historic `Errno 28` appeared before disk reclamation; current disk state is healthy.
- Last recorded L0/L9 failures include timeout and segfault after L2 staging. No rerun was performed here after disk reclamation and the timeout change; therefore neither a current reproducible failure nor a causal link to Kùzu or JSON parsing is established. The recorded invalid `gcp_knn_scallop_protocol/output_latest/movy_internal_graph.json` is a concrete input-artifact diagnostic lead. A current non-mutating consistency check and any subsequent owner-controlled rerun remain outstanding.

### Journals: orchestrator and PTB/formal dataflow
Command:
```text
ssh ... 'journalctl -u shadow-movy-orchestrator -n 60 --no-pager -o short-iso'
```
Exit: `0`.

Key observations:
- Orchestrator restarted at `02:43:40`, began continuous daemon mode and performed graph sync.
- `shadow_unified_graph.sqlite3` lacked tables `contract`, `function`, `function_call`, `move_struct`, `contract_functions`, resulting in 0 contract/function/call/struct read from that DB.
- Neo4j sync completed: `Total nodes: 15015, Total relationships: 758`.
- Kùzu L2 engine read-only verified, with example counts: `FunctionNode=1175`, `ProtocolNode=17`, `MissionTripletNode=796`, `DualGraphNode=178`, `CpgVectorNode=1276`; `kuzu_l2_db` counts `Function=3408`, `SharedObject=45`, `Package=24`, `Oracle=34`.
- Solver metrics: `Found 120 grounded SAT races in solver metrics out of 35118 total races`; injected `2` grounded SAT witness records to solver_witnesses and `/srv/shadow/prod/ipc`.
- Materialized AutoCombo/Elite PTB seeds for many protocols.
- Service then stopped cleanly at `02:45:14`; `Deactivated successfully`, CPU `1min 32.841s`.

Command:
```text
ssh ... 'journalctl -u shadow-formal-worker -u shadow-ptb-verifier -n 80 --no-pager -o short-iso'
```
Exit: `0`.

Key PTB observation:
- PTB verifier ran and printed object-typed PTB material, but still hit an example `InvalidUsageOfPureArg` for `governance::verify_vaa` with arg 1 Pure in command 0.
- Summary at tail: `total_simulated: 49`, `skipped_preflight_count: 3`, `execution_success_count: 2`, `e2_eligible_count: 0`, `e3_eligible_count: 0`.
- These completed-run journal entries show prior partial dataflow, not current continuous operation. E2/E3 remain `0` in the cited summary; no full-loop acceptance can be claimed.

### Backup / rollback metadata
Command:
```text
ssh ... 'ls -ld /etc/shadow-svc/shadow.env* /etc/systemd/system/shadow-ptb-verifier.service* /usr/local/bin/shadow-rust-controller* /usr/local/bin/movy* 2>/dev/null; find ...'
```
Exit: `0`.

Important rollback assets:
- `/etc/shadow-svc/shadow.env.bak_pre_v24`, `.bak_pre_v24_2`, plus older backups.
- `/etc/systemd/system/shadow-ptb-verifier.service.bak_pre_v24_1`, `.bak_pre288`.
- `/usr/local/bin/movy.bak_74cf6b3c`, `/usr/local/bin/movy.bak_stock`.
- `/usr/local/bin/shadow-rust-controller.bak_74cf6b3c`, plus older controller backups.

Binary and configuration backup files exist. Their presence is not a tested restore, a complete database backup, or proof of recovery consistency.

## 5. Built vs active vs dataflow

### Built / installed
- Installed controller hash: `fe40a438f3d744fb482d63378c84ba3bd01cff6faa1db418ff5306f42a001590`, matching board `#350`.
- Installed movy hash: `82f659019922f724e6c173d62309b2801319a43006d0327969ebb318b1549ee4`, matching board `#350`.
- Rust/Movy diff `46e8d9e8..290d4f05` is empty and the installed hashes match the historical successful build. No new build is indicated by this source delta. This does not establish reproducible-build provenance for all transitive dependencies or a complete runtime acceptance.

### Active
- `shadow-rust-controller`: active, PID `3853213`, running executable hash equals installed #350 controller hash.
- PARALLAX `:9002` and `:9006`: active processes visible.
- Neo4j: active.
- `shadow-movy-orchestrator`: observed inactive/dead success/status15 after a successful pass and controlled stop; coordinator later said not to repeat this readback.
- `shadow-formal-worker`: inactive/dead success/status15 in my readback.
- `shadow-ptb-verifier`: completed success Exit0 (coordinator addendum) and journal shows 49 simulations, E2/E3 0.
- `shadow-movy-l0-l9-engine`: failed; timer inactive; failure mode timeout/status15 and prior segfault/status11.

### Dataflow
- Historical journal entries report SAT/autocombo writes and Kùzu/Neo4j reads before the controlled stop. They show recorded partial activity, not current continuous end-to-end operation.
- PTB verifier executed candidate/control fork tests but still has `InvalidUsageOfPureArg` examples and produced `E2=0`, `E3=0`.
- L0/L9 retains a failed service state. Historical logs contain JSON warnings, timeout/segfault after L2 staging and `Errno 28`; causality and behavior after disk reclamation/timeout adjustment were not tested. Current free space does not prove recovery of previously damaged artifacts.

## 6. Commands with notable non-zero/tool errors

These were diagnostic quoting errors only; no VM mutation occurred:
- Local combined git command with `&&`: PowerShell parse error; rerun with `;` succeeded.
- Running-process hash probe: later `tr`/`pgrep` shell quoting failed after successful controller PID/exe/hash readback.
- Several attempted env/SQLite one-liners failed due PowerShell/remote shell quoting; final safe env grep succeeded. SQLite queue readback via CLI failed due quotes; PTB/orchestrator journal summaries provide the needed passive dataflow evidence.

## 7. First missing start prerequisite / safe next action

**Do not build or restart from this session.** Reasons:
1. Board `#355` grants an exclusive Azure writer claim to `@azure-v24-rollout`; no completion/handoff for that claim was observed in seq318..357.
2. Live process list shows runtime activity (`git checkout --quiet 868c226...` and `movy sui static-analysis ...`) during the probe; this is not an authenticated partner-writer ACK.
3. Installed/running hashes already match #350 and no Rust/Movy source delta exists between `46e8d9e8` and `290d4f05`.

**Concrete unresolved items for the owner:** `shadow-movy-l0-l9-engine.service` retains failed/timeout/status15 and its timer is inactive; `TimeoutStartSec=1800` is now configured. Historical journals show invalid JSON at `/srv/shadow/prod/movy_runs/gcp_knn_scallop_protocol/output_latest/movy_internal_graph.json`, disk errors and timeout/segfault after staging. No later controlled run proves whether the current timeout or repaired disk resolves them. The first action gate is the unresolved #355 writer handoff; the first diagnostic leads are the recorded artifact/DB errors, not a missing Cargo build.

**Next safe action:** wait for `@azure-v24-rollout` handoff or coordinator clearance, then the single writer should run a controlled, non-destructive L0/L9 owner rerun/readback against the repaired disk state and inspect/quarantine/regenerate only the corrupt non-canonical `gcp_knn_scallop_protocol/output_latest/movy_internal_graph.json` artifact if confirmed, preserving corpora/crashes/DBs and using the existing backups.
