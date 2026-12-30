# STAGE-24 — v24.3 Four-Node PTB & Secondary Overflow

Source plan: [`shadow_v24_3_four_node_roles_ptb_and_overflow_continuation.md`](../canonical_brain_plans/shadow_v24_3_four_node_roles_ptb_and_overflow_continuation.md)

## Ordered gates

1. **P24-A Primary preservation:** one offline copy, checksum verification, original retained.
2. **P24-B Primary cutover:** additive/reversible target path, process and reader hashes.
3. **P24-C Azure Heavy:** 0× Movy fuzz; UTF8 controller canary; Revela/MoveScanner/Knowdit/Skry/Prover individually receipted.
4. **P24-D Secondary S1:** 1 Movy + 1 Formal/Static, persistent IPC, 30-minute stable readback.
5. **P24-E Secondary S2/S3:** 2+2 then 4+4 only after idempotent queue and next-decision receipts.
6. **P24-F PTB closure:** runtime patch digest, checkpoint, PTB BCS SHA, queue job ID, writer and next UCB reader.
7. **P24-G Graph/Jetson closure:** same generation across CPG/L2/Jetson receipt and Rust/UCB reader.

## Current state

- Primary copy running; transfer/verify exit pending.
- Azure UTF8 controller canary bounded PASS; graph reader open.
- Secondary capacity/core service readback present; S1 not yet accepted.
- PTB targeted fixtures 48 PASS; historical Azure timer job produced E2=0/E3=0.
- AST/Wiring worktree refresh 21 PASS; missing runtime PTB reader edge remains open.
- Movy native Linux exporter sentinel remains failed before test due runner ENOSPC.

No database reset, corpus deletion, Mainnet transaction, or forced E2/E3 promotion. `full_loop_accepted=false`.
