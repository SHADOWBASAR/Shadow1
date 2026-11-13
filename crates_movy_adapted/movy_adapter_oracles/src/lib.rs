//! `movy_adapter_oracles`: Extended Move Bytecode & TreeTracer Oracles (`M1..M8` / `P1..P8`).
//!
//! Extends Movy v0.0.4's 7 native oracles (`TypedBugOracle`, `ProceedsOracle`, `PrecisionLossOracle`,
//! `OverflowOracle`, `InfiniteLoopOracle`, `BoolJudgementOracle`, `TypeConversionOracle`) with:
//! - `PrecisionLossOracle` for `Shl`/`Shr`/`CastU64` and `Mul` after `Div` (`M1..M4`)
//! - `OrphanedDofOracle` for `object::delete(UID)` while child DOFs exist (`M6`, Finding 21)
//! - `OrderbookGhostLockOracle` for partial fill + cancel accounting desync (`M7`, Finding 23)

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub enum ExtendedMovyOracleKind {
    M1SignedTickTruncation,
    M2ZeroBorrowRationalDiv0,
    M3FixedPoint32MulOverflow,
    M4UncheckedU128ToU64Downcast,
    M5SubCentOraclePriceTruncation,
    M6OrphanedDynamicObjectField,
    M7OrderbookGhostLockDesync,
    M8HotPotatoReceiptPoolMismatch,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OracleViolationEvent {
    pub kind: ExtendedMovyOracleKind,
    pub package_id: String,
    pub module_name: String,
    pub function_name: String,
    pub bytecode_offset: u16,
    pub abort_code: Option<u64>,
    pub description: String,
}
