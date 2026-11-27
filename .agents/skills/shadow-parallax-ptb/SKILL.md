---
name: shadow-parallax-ptb
description: Activate when building unsigned BCS TransactionData::V1 PTBs, simulating on local PARALLAX :9002/:9005 gRPC forks, reading 149B Pyth objects, or running coupled patched-negative controls.
---

# SHADOW `PARALLAX` (`:9002` / `:9005`) Local-Fork BCS Replay & Patched-Control Skill

## Strict Safety & Isolation
- **Local Isolated Forks ONLY:** Simulate exclusively against local RocksDB Tonic HTTP/2 gRPC forks (`127.0.0.1:9002` CP `339738000` and `127.0.0.1:9005` CP `341905794`). NEVER broadcast transactions to public mainnet RPCs.

## Critical BCS & Valuation Contracts (`rust_controller/src/parallax_fork.rs`)
1. **Full Generic `TypeTag` & Chained `Argument::Result` Encoding (`parallax_fork.rs:1187-1279`):**
   - Parse and BCS-encode concrete `type_arguments` (`Vec<TypeTag>`, e.g. `<SUI, USDC>`) for every `ProgrammableMoveCall` — NEVER emit empty `0x00` for generic pools!
   - Encode `Argument::Result(u16)` and `Argument::NestedResult(u16, u16)` so multi-step PTBs (`FlashLoan -> Swap -> Liquidate -> Repay`) preserve intermediate coins/receipts.
   - Strip `0xdeadbeef::*` fuzzing hooks before BCS serialization and use a funded local-fork sender with valid gas coins from `:9005` (never `sender = 0x0`).
2. **Real Balance-Change USD Valuation (`parallax_fork.rs:864-876`):**
   - Compute `net_extraction_usd` from `SimulateTransaction` sender `balance_changes` (post minus pre minus gas/self-equity) priced via real 149-byte BCS Pyth `PriceInfoObject`s (`scripts/pyth_price_info_reader.py`), NEVER synthetic JSON event keys (`anomalous_extraction_usd`).
3. **Coupled Patched-Negative Control (`Gate D` & `Gate C`):**
   - Every candidate `E2`/`E3` MUST fail (`<= $0` extraction / invariant holds) on the coupled patched module control; if it still reproduces on the patched control, classify as `FALSIFIED` -> Sophia 6-tuple negative cache.
