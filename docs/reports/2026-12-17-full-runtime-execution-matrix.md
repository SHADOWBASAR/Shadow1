# SHADOW Full Runtime Execution / Acceptance Matrix — 2026-12-17

Scope: Coordinator synthesis from current transcript and saved readbacks. This is not a VM deployment receipt and not an E2/E3 acceptance. Evidence is separated as **declared -> built -> running -> reader returned -> independently accepted** where known.

**Readback addendum, 17 Dec 14:34 UTC:** `docs/reports/2026-12-17-gcp-auth-recovery-readback.md` is committed as `64839210` after `1fa5bae1`; both GCP IAP SSH commands exited 0 after auth recovered without a credential change by this agent. Primary `/srv/shadow` and Secondary `/` plus `/srv/shadow` each reported `df Available=0`/100%. Primary formal-worker was `activating/auto-restart` (`NRestarts=1446`); Secondary formal-worker was momentarily active but had `NRestarts=6446`, PTB verifier inactive. This **supersedes** older GCP service moment pictures below, not their preserved histories. Neither guest was rebuilt, started or deployed by the readback. Azure 14:33 UTC still had its heavy services active and L0–L9 failed; Jetson→Azure Arrow/SBF hashes were current at file level but did not match the older delivery receipt. Desktop HEAD after those report-only commits: `64839210efcf87647e9522cb5be96aff80d5e282`; both GCP guests still have older code. No GCP worker/graph write is safe on `Available=0`.

## Global source and claim state

| Item | Current evidence | Meaning / blocker |
|---|---|---|
| Desktop source | `64839210efcf87647e9522cb5be96aff80d5e282`, branch `feat/movy-01-06-integration`; prior `95fb3642` plus two scoped report-only commits. | Desktop/remote source only; not equal to guest deployments. Verify current remote refs again before any new push claim. |
| Dirty files | Docs, Movy/orchestrator/fuzz/test files, Overwatch, fork verifier/tests, reports/artifacts | Multiple foreign or delegated hunks; do not `git add -A`. |
| Partnerboard | Antigravity board `75874a49` last seq `357`; #354 Primary, #355 Azure, #356 Secondary VM writers, #357 SSOT | No official ACK/release observed; coordinator has read-only board access only. |
| E2/E3 | `E2=0`, `E3=0`, `full_loop_accepted=false` | No promotion from process names, SAT, local tests, or exit 0. |

## Owner host-role contract (17 Dec; target, not deployment receipt)

| Runtime owner | Required workload | Explicit non-inference / gate |
|---|---|---|
| **Azure `shadow-azure-worker`: Heavy verifier and knowledge builder** | Revela decompilation and V1/V2 diff; Move/Sui-Prover + Boogie, MoveScanner, Skry, Knowdit, Z3/cvc5; PARALLAX patched/unpatched fork control; Rust controller and Python orchestration; 17-protocol CPG/L2, Neo4j/Kùzu, domain-source ingestion, Leontief/QualityAtlas and reader→UCB feedback. Movy may supply a **bounded seed/analysis producer**, but Azure is **not required to duplicate the Primary's ten native fuzz/trace slots**. | A failed `shadow-movy-l0-l9-engine.timer` means its graph pipeline failed, **not** that Revela, Move, Skry, Rust or Python are all down. Conversely active controller/formal/orchestrator units and a Revela `exit=0` slice do not establish continuous target-bound framework output, graph generations, or E2/E3. Azure observed guest `290d4f05`, not desktop HEAD. |
| **GCP Primary `shadow-spot-recovery`: Movy execution owner** | Multi-role Movy fleet (target: 6 fuzz, 2 trace/replay, 1 static/call/type analysis, 1 trace-tx/test), online hydration, Sui fork, local hot CPG/L2 and other graphs, Rust controller, Python orchestrator and Leontief/UCB priors. Consume Azure's verified framework/knowledge output with source revision/generation and reader receipt. | The 10-slot split is a **target**, not current process proof. Latest volume readback was 100% on `/srv/shadow`: do not add workers, build or write graph data until snapshot/restore, #354 writer and approved capacity are cleared. GCP guest `e191c2a9` is behind desktop. |
| **GCP Secondary `shadow-gcp-worker`: gated offload only** | Optional formal/static/Movy offload and patched control **after** independent disk, snapshot, writer and distinct patch-state acceptance. | Not a second full fleet by default; root was 100%, #356 writer unacknowledged, both verifier RPCs previously pointed to `:9002`. |
| **Jetson: GPU prior producer** | 8-op sparse Leontief/CPG priors; send immutable generation/hash receipt to Azure and/or GCP Rust reader for next UCB decision. | Existing GPU run and Azure rsync are not current-generation reader acceptance; receipt is older than observed artifacts. |

**Source hierarchy:** `config/environments.json` labels Azure heavy node and GCP Primary; `config/gcp-targets.json` declares `max_movy_workers=10`, while `config/azure-targets.json` still says `max_movy_workers=6` (a cap, not required running fleet). `docs/plans/canonical_brain_plans/shadow_v23_full_activation_and_multi_role_plan.md` lines 135–163 declares the Movy/Heavy split, but its Node-2 host refers to an earlier dual-GCP topology; the owner now assigns the Heavy role to the current Azure host. Claims #354–#357 remain read-only, with no release proven. All host evidence below is last readback, not a new live SSH run.

```mermaid
flowchart LR
  J["Jetson: Leontief generation + hash"] --> A["Azure: Revela / Move / Skry / Prover / Graph builder"]
  A -->|"versioned knowledge + CPG/L2 receipt"| G["GCP Primary: Movy 6+2+1+1 / hot graphs / Rust"]
  J -->|"versioned prior"| G
  G -->|"target-bound results, E1 hints"| A
  A -->|"independent proof and fork negative control"| V["Acceptance gate: E2/E3 only after reader and control"]
  G -->|"local graph reader → next UCB decision"| V
```

## Host/resource matrix

| Host | Revision / route | CPU/RAM/Disk/SHM | Services/processes | Primary blockers | Claim |
|---|---|---|---|---|---|
| GCP Primary `shadow-spot-recovery` (`cs-poc-ztew0bop6s0tpsplajemt7d`, `europe-west3-a`) | Guest `/opt/shadow/current` `e191c2a9`; desktop `95fb3642` | Latest verified: `/srv/shadow` 100%, active disk `shadow-spot-recovery-data` 200GB ext4 `/dev/sdb`; `/dev/shm` high (82% in later readback). Hotspots: `prod/movy_engine/kuzu_cpg.db` 109.6GB, `prod/data/memory/kuzu_db` 67.9GB. | Rust/Movy/Formal/Exporter active in some snapshots; Formal high restart count; instant `ps -C movy` sometimes no workers / one `movy sui test`. | ENOSPC; no matching restorable snapshot observed; large Kuzu DBs not proven duplicate/disposable; Movy CLI failures (LCOV no locals, invalid graph `-l`, missing replay seeds, trace-tx 429/tx missing). | #354 exclusive writer, no release. |
| GCP Secondary `shadow-gcp-worker` (`groovy-camera-517513-i1`, `europe-west3-b`) | Guest `290d4f05` | Root 120GB ext4 `/dev/sda1`, 100%, 0 free. Hotspot `prod/data/data/memory/kuzu_db` 102.6GB. | Rust/Formal/Movy active in one readback; PTB verifier inactive/dead; Formal >5500 restarts in later agent readback. | ENOSPC; PTB unit uses `--unpatched-rpc 127.0.0.1:9002 --patched-rpc 127.0.0.1:9002`; no distinct patched control; no matching snapshot observed. | #356 exclusive writer, no release. |
| Azure `shadow-azure-worker` `20.55.83.42` | Guest `290d4f05` | `/mnt` ~192GB free, `/dev/shm` ~32GB free, RAM ~46GB available at readback. | Coordinator started `shadow-movy-orchestrator` and `shadow-formal-worker`; Rust/Exporter/Forks/Neo4j active; Formal Z3/cvc5 races running; Movy orchestrator materializes PTB seeds; momentary `ps -C movy` shows no or one worker, not full fleet. | L0-L9 service failed/inactive; graph SQLite reports 0 contracts/functions/calls/structs while Neo4j/Kuzu RO info exists; no full 10-role Movy acceptance; no E2/E3. | #355 writer for deploy, but coordinator performed narrow service start after owner instruction and capacity was safe. |
| Jetson `or@192.168.178.36` | Edge host, user systemd units | `/` 456GB, ~248GB free; RAM ~5.2GB available; swap available. | `shadow-jetson-leontief.timer` active; latest telemetry CUDA 13.2/Warp cuda:0, guards true, 196 rows; rsync to Azure proven earlier with matching Arrow/SBF hashes. | Current delivery receipt stale (13 Dec, different hashes); no current-generation Rust reader / UCB next-decision binding accepted. | No writer mutation by coordinator. |

## Framework / graph / math matrix

| Component | Declared / built | Running evidence | Reader returned | Independent acceptance | Current blocker / next test |
|---|---|---|---|---|---|
| Rust controller | Installed on Azure, GCP guests; Azure PID/exe hash previously matched `fe40a438...`; GCP guests active | Azure active/running; GCP active but disk full | Logs show DomainKnowledge, KuzuCache, MathOperators, UCB selections | No full-loop; sampled receipts UNPROVEN / patched NOT_RUN | Need revision-bound binary/source on all hosts and post-fix run after capacity. |
| Movy orchestrator | Azure/GCP services active | Azure orchestrator running and materializing AutoCombo PTB seed JSONs; GCP primary orchestrator active but disk full and worker failures | Some seeds/corpus files written; momentary native workers not full fleet | No full multi-role acceptance | Fix CLI argv/LCOV/seed/trace failures; verify 6+2+1+1 roles over interval. |
| Movy native fuzz | Installed `/usr/local/bin/movy`; Azure hash earlier `82f659...` | Azure no full child fleet in `ps`; GCP errors include LCOV/no locals | Fuzz outputs not accepted as findings | No E2/E3 | Need local command builder green, Linux build, VM logs without panics. |
| Movy analysis call/type graph | CLI expects `--modules/--output`; current builder used invalid `-l` on GCP | GCP logs show `unexpected argument -l` | No graph DB update; CLI help says DOT visualization only | Not accepted | New RED test `tests/test_movy_live_cli_contract.py` has 2 failures; production fix pending. |
| Movy replay/TreeTracer | Commands exist | GCP replay slots missing `/dev/shm/.../seed_1.bin`, `seed_2.bin` | None | Not accepted | Missing seed must fail closed/backoff, no placeholder seed. |
| Trace-tx | Command exists | GCP `trace-tx` hit GraphQL 429 then tx not found | None | Not accepted | Needs resolvable checkpoint-bound tx input and rate-limit handling. |
| Static analysis | Movy static-analysis runs | GCP produced 134 static findings after 429/module-closure warnings; Azure graph/Kuzu logs show RO status | Outputs are hints only | Not accepted as findings | Feed graph/writer as E1 only with provenance. |
| Sui-Prover/Boogie | Installed; controller invokes Sui_Move_Prover | Azure controller sample showed Sui-Prover ToolError exit1; formal worker races are SMT, not Sui-Prover proof | ClosedLoopReceipt UNPROVEN | Not accepted | Need exact prover stderr/root cause and target-bound spec proof/non-vacuity. |
| Z3/cvc5 | Running in formal worker on Azure/GCP | Azure formal worker logs thousands of SAT races; Primary/Secondary formal restarts due ENOSPC | Solver witnesses injected by orchestrator | SAT alone is not E2 | Must bind witness to PTB/fork/negative control and no positive reward on unverified. |
| Revela | Azure controller sample `revela_bytecode exit=0` | Evidence in controller logs only | No direct reader decision acceptance | E1 only | Need target, file, output hash, downstream graph edge / next decision. |
| Skry | Kuzu L2 status reports `skry_edges_count=0` in recent Azure log; older Skry timeout reports exist | No recent successful rule run shown here | No W-edge new generation acceptance | Not accepted | Need concrete Skry command, exit, output edge count, reader. |
| MoveScanner/Knowdit | Installed historically; no current direct command in this turn | No direct current run | None | Not accepted | Need exact CLI, target, output, reader. |
| PARALLAX / forks | Azure `:9002` and `:9006` active; Secondary verifier unit points both to :9002 | Azure forks active; Secondary bad config | No runtime patchdigest receipt | Not accepted | Fork verifier local fail-closed; #356 must run true :9006 with loaded patch attestation. |
| Kuzu/Neo4j | Azure Neo4j active; Kuzu RO probes return table/counts; GCP Kuzu DBs huge | Azure orchestrator syncs Neo4j nodes 16k; Kuzu RO counts FunctionNode/MissionTriplet/etc. | KuzuCache/GraphActionLoop seen in controller logs | No generation-bound writer->reader->UCB acceptance | Need current graph generation id/corpus hash and effect on next decision. |
| Sophia/Cognee/PUMA/Graphnosis | Controller logs mention episodes/cognee, graphnosis often empty | No direct current DB counts in this request | Some logs only | E1 only | Need read-only DB/sidecar snapshot and next-decision effect. |
| Leontief/UCB | Jetson telemetry current; Rust logs include `leontief_prior`, UCB arm | Jetson computes + rsyncs; controller logs use priorities | Receipt stale, reader binding absent | Not current-gen accepted | Need new receipt with current Arrow/SBF hashes and Rust reader consuming same generation. |
| Fork anti-FP verifier | Local fail-closed patch dirty | 57/57 local tests pass, guard28 OK; no VM deploy | No production runtime | Local code acceptance pending reviewer/commit; E2/E3 false | Need runtime attestation contract and VM #356 fix before E2. |

## Independent review, 17 Dec (local only)

`docs/reports/2026-12-17-role-evidence-independent-review.md` SHA-256 `2670cac1a14982e091c8953ab2a158670f0923eb2152ffb3dde1513ca08d11a0` independently checked the host split, the absolute Antigravity board (357 lines; #354 Primary/#355 Azure/#356 Secondary/#357 SSOT; no later ACK), and the fail-closed fork tests. Its bounded local pytest result was **1 failed, 3 passed, exit 1**: three synthetic anti-FP fixtures passed; the export-repo-info CLI argv test failed on `-l/--db`. The reviewer made no new SSH or DB observation, and noted that the Rust exporter deletes an existing target SQLite DB/WAL/SHM. Thus neither this review nor the Azure framework report upgrades E2/E3 or permits a VM rollout. The Movy orchestrator is foreign-dirty; its writer handoff and safe unique Scratch-DB test remain required.

## Execution / start policy from current evidence

1. **Azure may continue its already-running heavy-verifier services** because the last capacity readback was safe. Its acceptance requires target-bound Revela/Move/Skry/Prover results and graph reader feedback, **not** the Primary's ten-child Movy fleet. The L0–L9 timer failure is a separate graph-pipeline fault to diagnose, not a blanket Azure-framework outage.
2. **GCP Primary and Secondary must not receive builds, more starts, or DB writes while volumes are 100%**. The safe remediation is volume expansion after #354/#356 handoff, owner-approved sizes/cost, and matching restorable snapshots. No DB deletion/compaction/move is authorized from the current evidence.
3. **Fork same-endpoint fix is local only**. It correctly prevents local tests from treating port/PTB/status as patched control; no E2/E3 without runtime patch attestation.
4. **SSOT docs remain stale in places** (PKG-125 pointers) but should be updated only by #357 or explicit handoff; historical v19/v20/v22/v23 docs are context, not current guest truth.

## Pending evidence

- Earlier child reports `azure-framework-live-20261217` and `edge-gcp-runtime-20261217` were pending when the initial matrix was written; later Azure FW/Graph child retries failed with rate limits, and the two proposed new readback files do not exist. Do not present failed children as runtime evidence; integrate only verified commands/exit codes after comparing timestamps.
- GCP auth initially failed in one turn but recovered by the direct IAP readbacks at 14:34 UTC without this agent logging in. Revalidate if a later SSH call is necessary; do not use the earlier auth failure to conceal the newer `Available=0` evidence.

STATUS: local matrix written; no commit, no PR, no deploy, no E2/E3 promotion.
