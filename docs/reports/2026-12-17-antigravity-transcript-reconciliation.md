# Antigravity transcript reconciliation — 2026-12-17

This correction was made after the owner pointed out that a `board.jsonl` dispatch snapshot alone is insufficient. It compares the immutable/read-only Antigravity artifacts under `C:/Users/User/.gemini/antigravity/brain/` with the direct guest readbacks from 17 Dec. No board, VM, service, database, corpus, credential, or partner conversation was written.

## Source freshness and scope

- The known coordinator board `75874a49-d105-4ef7-a962-42322acb806b/.system_generated/swarm/board.jsonl` is **357 records**, 744,818 bytes, SHA-256 `0a79e8bebe4c0247fb4ba1b77519244f7b214ec582bd964df25e013f1b5fda08`, last modified **2026-12-16 03:47:36 local**. Entries #354/#355/#356 are dispatches, not completion receipts.
- Newer local Antigravity artifacts exist: coordinator/member transcript files were updated through **2026-12-16 21:46:43 local**. `members.json` marks the rollout roles as RUNNING/waiting state with their last board read around #356/#357, but this is scheduling metadata rather than a guest acceptance receipt.
- The detailed transcripts show that after the dispatches, multiple rollout workers were interrupted by `RESOURCE_EXHAUSTED` (429), `INVALID_ARGUMENT: Invalid thought signature`, and a server restart. Thus neither “the board proves every rollout completed” nor “the board alone proves no rollout ever ran” is correct.

## What completed before the interruption

| Rollout role / transcript evidence | Bounded conclusion |
|---|---|
| **Primary `poc-v24-rollout`**, Antigravity task-55 completion timestamp 2026-12-16 02:47:12Z | A release build of `shadow-rust-controller` at the then-prepared v24.2 checkout completed in 57.20s and reported SHA-256 `f0e8233b...`; the same task reported `/srv/shadow` 196G size, 44G used, 143G available at that time. Task-60 showed controller/orchestrator/formal active or starting. This is a historical, target-specific **build/start receipt**, not a current capacity or reader acceptance. |
| **Secondary `gcp2-v24-rollout`** | Its task-60 was explicitly **canceled** at 2026-12-16 02:47:52Z; subsequent agent calls had invalid-thought-signature errors. No completed build/install/rollback receipt was found in its final transcript lines. |
| **Azure `azure-v24-rollout`** | The final rollout transcript lines show server-restart notices and repeated blank/error entries; the coordinator transcript records invalid-thought-signature failures for this role. No later completion receipt that binds build, installed binary, restart, rollback, and reader effect was found in this read-only pass. Earlier historical Azure deployment reports remain historical evidence, not proof the current guest has the new 17 Dec code. |

## Reconciliation with direct 17 Dec guest state

The current direct readback is `docs/reports/2026-12-17-verified-vm-status-1554utc.md`:

- Primary is now guest `e191c2a9` with `/srv/shadow Available=0`, orchestrator restarts 35 and formal restarts 1668. A short `pgrep` showed 7 `movy` names, while a later command snapshot had no `/usr/local/bin/movy` command. This later state supersedes the historical 143-GiB-free build moment for capacity/health decisions.
- Secondary is guest `290d4f05`, root Available=0, formal restarts 6768, PTB verifier inactive, three observed Movy zombies and one static-analysis process.
- Azure is guest `290d4f05`, has capacity, and core heavy services are active, but L0–L9 is failed and no target-bound graph-reader effect is accepted.

Consequently, the correct status is **partially deployed/built in earlier waves, but not currently converged or accepted as a fully active three-VM system**. GCP must not receive a new build or graph write at `Available=0`; this is a current capacity fact, not denial of the historical rollout work.

## Corrected coordination wording

Earlier reports should be read as: **“No later ACK/completion appears in the stale `board.jsonl` dispatch source”**, not “no work was ever deployed.” The newer transcript establishes interrupted rollout attempts and one historical Primary build receipt. It does not supply the missing current same-revision process hashes, capacity, backup/restore, graph reader→next-UCB receipt, or independent E2/E3 acceptance.

The Partnerboard remains read-only in this OpenClaw context; the local capability register only permits board reads and does not prove official delivery to Antigravity. `E2=0`, `E3=0`, `full_loop_accepted=false` remain unchanged.
