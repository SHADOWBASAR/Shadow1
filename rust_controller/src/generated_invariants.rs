//! Auto-generated Invariants & Multi-Protocol Defect Rules for Project SHADOW.
//!
//! Covers:
//! - Rank #1 Composite Invariant: E1 x F2 x F1 (Oracle Lag x Liquidation Dust x Flash Loan)
//! - 5-Bug Composite Cascade: A1 x D1 x E1 x F2 x F1 (Cetus checked_shlw + Hot-Potato + Oracle + Dust + Flash Loan)
//! - Novel Zero-Day Defect Classes:
//!   * DOM-BUCKET-DOF-ORPHAN-048 (Bucket Protocol Bottle UID Deletion With Unpruned Dynamic Fields)
//!   * DOM-ZELLIC-CFG-DEAD-LOOP-038 (Zellic CVE-2023 Move Bytecode CFG Dead-Loop / Gas-Starvation Bypass)
//!   * DOM-SUPRA-XORACLE-DECIMALS-053 (xOracle Multi-Provider Sub-Cent Decimal Normalization Drift)
//!   * DOM-PYTH-STALENESS-014 (Pyth Price Feed Staleness & Dynamic Exponent Mismatch)
//!   * DOM-VOLO-EPOCH-UNSTAKE-TICKET-051 (Volo UnstakeTicket Epoch Exchange Rate Arbitrage & Slashing Absorption Lag)

use serde::{Deserialize, Serialize};

/// Maximum allowed oracle staleness in milliseconds relative to Clock 0x6.
pub const MAX_ORACLE_STALENESS_MS: u64 = 15_000;

/// Minimum liquidatable debt dust threshold in MIST (1 SUI = 1_000_000_000 MIST).
pub const MIN_LIQUIDATABLE_DUST_MIST: u64 = 100_000;

/// Maximum allowable Pyth confidence interval width as a percentage of spot price.
pub const MAX_CONFIDENCE_INTERVAL_PCT: f64 = 2.0;

/// Maximum allowable decimal normalization drift across multi-oracle providers (0.05% = 5 basis points).
pub const MAX_DECIMAL_NORMALIZATION_DRIFT_PCT: f64 = 0.05;

// ============================================================================
// 1. Core State Structures for Baseline Invariants
// ============================================================================

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OraclePriceObservation {
    pub feed_id: String,
    pub price_usd: f64,
    pub confidence_usd: f64,
    pub publish_time_ms: u64,
    pub clock_time_ms: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LiquidationState {
    pub position_id: String,
    pub pre_debt_mist: u64,
    pub post_debt_mist: u64,
    pub repaid_amount_mist: u64,
    pub collateral_liquidated_mist: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FlashLoanState {
    pub pool_id: String,
    pub pre_reserve_mist: u64,
    pub post_reserve_mist: u64,
    pub borrowed_amount_mist: u64,
    pub protocol_fee_mist: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CetusShlwState {
    pub pool_id: String,
    pub input_val_high_u128: u128,
    pub input_val_low_u128: u128,
    pub shift_bits: u32,
    pub post_shift_high_u128: u128,
    pub post_shift_low_u128: u128,
    pub aborted: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct HotPotatoReceiptState {
    pub borrow_pool_id: String,
    pub repay_pool_id: String,
    pub borrow_asset_type: String,
    pub repay_asset_type: String,
    pub receipt_consumed: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CompositeInvariantResult {
    pub e1_oracle_fresh: bool,
    pub e1_confidence_valid: bool,
    pub f2_dust_invariant_passed: bool,
    pub f1_flash_solvent: bool,
    pub all_invariants_satisfied: bool,
    pub violation_reason: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MultiBugCombinationResult {
    pub active_combination_signature: String,
    pub violated_defect_classes: Vec<String>,
    pub all_invariants_satisfied: bool,
    pub total_loss_extracted_usd: f64,
    pub violation_diagnostics: Vec<String>,
}

// ============================================================================
// 2. State Structures for Novel Zero-Day Defect Classes
// ============================================================================

/// State for DOM-BUCKET-DOF-ORPHAN-048:
/// Bucket Protocol Bottle UID Deletion With Unpruned Dynamic Fields.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BucketDofOrphanState {
    pub parent_bottle_id: String,
    pub bottle_uid_deleted: bool,
    pub child_dof_count: usize,
    pub pruned_dof_count: usize,
    pub dangling_dof_keys: Vec<String>,
}

/// State for DOM-ZELLIC-CFG-DEAD-LOOP-038:
/// Zellic CVE-2023 Move Bytecode CFG Dead-Loop / Gas-Starvation Bypass.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ZellicCfgDeadLoopState {
    pub module_id: String,
    pub loop_pc_start: usize,
    pub loop_pc_back_edge: usize,
    pub exit_conditions_reachable: bool,
    pub gas_consumed_in_loop: u64,
    pub max_gas_allowed: u64,
    pub is_unconditional_infinite_loop: bool,
}

/// State for DOM-SUPRA-XORACLE-DECIMALS-053:
/// xOracle Multi-Provider Sub-Cent Decimal Normalization Drift.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SupraXOracleDecimalDriftState {
    pub pair_symbol: String,
    pub pyth_price_raw: u128,
    pub pyth_decimals: u8,
    pub supra_price_raw: u128,
    pub supra_decimals: u8,
    pub xoracle_price_raw: u128,
    pub xoracle_decimals: u8,
    pub target_normalized_decimals: u8,
    pub max_drift_pct: f64,
}

/// State for DOM-PYTH-STALENESS-014:
/// Pyth Price Feed Staleness & Dynamic Exponent Misalignment.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PythStalenessState {
    pub feed_id: String,
    pub price: i64,
    pub exponent: i32,
    pub expected_exponent: i32,
    pub confidence: u64,
    pub publish_time_ms: u64,
    pub clock_time_ms: u64,
}

/// State for DOM-VOLO-EPOCH-UNSTAKE-TICKET-051:
/// Volo UnstakeTicket Epoch Exchange Rate Arbitrage & Slashing Absorption Lag.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VoloEpochUnstakeTicketState {
    pub ticket_id: String,
    pub ticket_created_epoch: u64,
    pub redemption_epoch: u64,
    pub locked_rate_sui_per_vsui: f64,
    pub actual_epoch_slashed_rate: f64,
    pub ticket_vsui_amount: u64,
    pub claimed_sui_amount: u64,
}

// ============================================================================
// 3. Baseline Invariant Verifiers
// ============================================================================

/// E1: Oracle Staleness & Confidence Interval Invariant Check.
pub fn verify_e1_oracle_staleness(oracle: &OraclePriceObservation) -> Result<(), &'static str> {
    if oracle.clock_time_ms < oracle.publish_time_ms {
        return Err(
            "Clock monotonicity violation: Clock timestamp is older than Oracle publish time",
        );
    }
    let lag = oracle.clock_time_ms.saturating_sub(oracle.publish_time_ms);
    if lag > MAX_ORACLE_STALENESS_MS {
        return Err("Oracle staleness threshold breached: Price feed is lagging Clock 0x6");
    }
    if oracle.price_usd > 0.0 {
        let conf_pct = (oracle.confidence_usd / oracle.price_usd) * 100.0;
        if conf_pct > MAX_CONFIDENCE_INTERVAL_PCT {
            return Err("Oracle confidence interval too wide: Excessive market volatility spread");
        }
    }
    Ok(())
}

/// F2: Liquidation Close-Factor & Dust Invariant Check.
pub fn verify_f2_liquidation_dust(state: &LiquidationState) -> Result<(), &'static str> {
    if state.post_debt_mist > 0 && state.post_debt_mist < MIN_LIQUIDATABLE_DUST_MIST {
        return Err("Bad debt dust bypass: Post-liquidation debt is below minimum liquidatable dust threshold");
    }
    if state.post_debt_mist > state.pre_debt_mist {
        return Err("Solvency breach: Liquidation increased position debt");
    }
    Ok(())
}

/// F1: Zero-Principal Flash Loan Solvency Invariant Check.
pub fn verify_f1_flash_loan_solvency(loan: &FlashLoanState) -> Result<(), &'static str> {
    let required_post_balance = loan.pre_reserve_mist.saturating_add(loan.protocol_fee_mist);
    if loan.post_reserve_mist < required_post_balance {
        return Err(
            "Flash loan insolvency: Pool reserve post-execution is less than pre-reserve + fee",
        );
    }
    Ok(())
}

/// A1: Cetus checked_shlw Bitmask Inversion Invariant Check.
/// Fails if 256-bit left shift wraps/truncates upper bits without aborting.
pub fn verify_a1_cetus_shlw(shlw: &CetusShlwState) -> Result<(), &'static str> {
    if shlw.shift_bits >= 128 && shlw.input_val_high_u128 > 0 && !shlw.aborted {
        return Err(
            "A1 Violation: checked_shlw overflow not caught; high bits wrapped without abort",
        );
    }
    if shlw.shift_bits > 0 && shlw.shift_bits < 128 {
        let overflow_threshold = u128::MAX >> (128 - shlw.shift_bits);
        if (shlw.input_val_high_u128 & overflow_threshold) != 0 && !shlw.aborted {
            return Err("A1 Violation: checked_shlw overflow high word truncated without abort");
        }
    }
    Ok(())
}

pub use verify_a1_cetus_shlw as verify_a1_cetus_checked_shlw;

/// D1: Hot-Potato Flash Loan Receipt Pool Bijection Invariant Check.
/// Requires borrow_pool_id == repay_pool_id and borrow_asset == repay_asset.
pub fn verify_d1_hot_potato_receipt(receipt: &HotPotatoReceiptState) -> Result<(), &'static str> {
    if !receipt.receipt_consumed {
        return Err("D1 Violation: Hot-Potato FlashLoanReceipt was not consumed in PTB");
    }
    if receipt.borrow_pool_id != receipt.repay_pool_id {
        return Err(
            "D1 Violation: Hot-Potato repaid to spoofed secondary pool instead of origin pool",
        );
    }
    if receipt.borrow_asset_type != receipt.repay_asset_type {
        return Err("D1 Violation: Hot-Potato asset type mismatch between borrow and repay");
    }
    Ok(())
}

/// Composed E1 x F2 x F1 Evaluation across NAVI Prime, Cetus, and Suilend.
pub fn evaluate_e1_f2_f1_composite(
    oracle: &OraclePriceObservation,
    liquidation: &LiquidationState,
    flash_loan: &FlashLoanState,
) -> CompositeInvariantResult {
    let e1_res = verify_e1_oracle_staleness(oracle);
    let f2_res = verify_f2_liquidation_dust(liquidation);
    let f1_res = verify_f1_flash_loan_solvency(flash_loan);

    let violation_reason = match (&e1_res, &f2_res, &f1_res) {
        (Err(e), _, _) => Some(format!("E1 Violation: {}", e)),
        (_, Err(e), _) => Some(format!("F2 Violation: {}", e)),
        (_, _, Err(e)) => Some(format!("F1 Violation: {}", e)),
        (Ok(()), Ok(()), Ok(())) => None,
    };

    CompositeInvariantResult {
        e1_oracle_fresh: e1_res.is_ok(),
        e1_confidence_valid: oracle.price_usd > 0.0
            && (oracle.confidence_usd / oracle.price_usd) * 100.0 <= MAX_CONFIDENCE_INTERVAL_PCT,
        f2_dust_invariant_passed: f2_res.is_ok(),
        f1_flash_solvent: f1_res.is_ok(),
        all_invariants_satisfied: violation_reason.is_none(),
        violation_reason,
    }
}

// ============================================================================
// 4. Novel Zero-Day Invariant Verifiers
// ============================================================================

/// DOM-BUCKET-DOF-ORPHAN-048: Bucket Protocol Bottle UID Deletion With Unpruned Dynamic Fields.
///
/// In Move, when an object containing dynamic object fields (DOF) or dynamic fields (DF)
/// has its `UID` deleted via `object::delete(uid)` without first calling `dynamic_field::remove`
/// on all attached child keys, the child objects become inaccessible orphans on-chain.
/// This causes permanent collateral lock, storage rebate loss, and dangling references.
pub fn verify_dom_bucket_dof_orphan_048(state: &BucketDofOrphanState) -> Result<(), &'static str> {
    if state.bottle_uid_deleted {
        if state.child_dof_count > state.pruned_dof_count {
            return Err("DOM-BUCKET-DOF-ORPHAN-048: Parent Bottle UID deleted while child dynamic fields remain unpruned; orphan dynamic field storage leak detected");
        }
        if !state.dangling_dof_keys.is_empty() {
            return Err("DOM-BUCKET-DOF-ORPHAN-048: Dangling dynamic field keys identified after parent UID destruction");
        }
    }
    Ok(())
}

/// DOM-ZELLIC-CFG-DEAD-LOOP-038: Zellic CVE-2023 Move Bytecode CFG Dead-Loop / Gas-Starvation Bypass.
///
/// Verifies that control-flow graphs in Move bytecode do not contain non-terminating back-edges
/// whose exit branches are unreachable. In Sui Move VM, a dead loop or malformed loop block
/// can lead to gas starvation inconsistencies, validator thread stalling, or gas refund exploit loops.
pub fn verify_dom_zellic_cfg_dead_loop_038(
    state: &ZellicCfgDeadLoopState,
) -> Result<(), &'static str> {
    if state.is_unconditional_infinite_loop {
        return Err("DOM-ZELLIC-CFG-DEAD-LOOP-038: Unconditional infinite loop back-edge detected without valid terminal exit");
    }
    if !state.exit_conditions_reachable {
        return Err("DOM-ZELLIC-CFG-DEAD-LOOP-038: Loop exit conditions unreachable in CFG; dead loop bypass breach");
    }
    if state.gas_consumed_in_loop > state.max_gas_allowed {
        return Err("DOM-ZELLIC-CFG-DEAD-LOOP-038: Loop iteration gas cost exceeded allowable transaction budget without abort");
    }
    Ok(())
}

/// DOM-SUPRA-XORACLE-DECIMALS-053: xOracle Multi-Provider Sub-Cent Decimal Normalization Drift.
///
/// Multi-oracle aggregators (e.g. xOracle querying Pyth, Supra, and Switchboard) must normalize
/// feed values to a unified fixed-point precision. If provider price scales differ (e.g. Pyth 8 vs Supra 8/18
/// vs xOracle 9/18) and integer scaling truncation or exponent misalignment occurs, sub-cent rounding
/// drift accumulates into massive arbitrage spreads.
pub fn verify_dom_supra_xoracle_decimals_053(
    state: &SupraXOracleDecimalDriftState,
) -> Result<(), &'static str> {
    let norm = state.target_normalized_decimals as i32;

    // Normalize Pyth price to target decimals (as f64 for ratio comparison)
    let pyth_norm = (state.pyth_price_raw as f64) * 10f64.powi(norm - state.pyth_decimals as i32);
    // Normalize Supra price
    let supra_norm =
        (state.supra_price_raw as f64) * 10f64.powi(norm - state.supra_decimals as i32);
    // Normalize xOracle price
    let xoracle_norm =
        (state.xoracle_price_raw as f64) * 10f64.powi(norm - state.xoracle_decimals as i32);

    if pyth_norm <= 0.0 || supra_norm <= 0.0 || xoracle_norm <= 0.0 {
        return Err("DOM-SUPRA-XORACLE-DECIMALS-053: Non-positive normalized price encountered across oracle providers");
    }

    // Compute pairwise drift percentages
    let drift_pyth_supra = ((pyth_norm - supra_norm).abs() / pyth_norm) * 100.0;
    let drift_supra_xoracle = ((supra_norm - xoracle_norm).abs() / supra_norm) * 100.0;
    let drift_pyth_xoracle = ((pyth_norm - xoracle_norm).abs() / pyth_norm) * 100.0;

    let max_drift = drift_pyth_supra
        .max(drift_supra_xoracle)
        .max(drift_pyth_xoracle);
    if max_drift > state.max_drift_pct {
        return Err("DOM-SUPRA-XORACLE-DECIMALS-053: Sub-cent multi-oracle decimal normalization drift exceeds allowable threshold");
    }

    Ok(())
}

/// DOM-PYTH-STALENESS-014: Pyth Price Feed Dynamic Exponent Misalignment & Timestamp Staleness.
///
/// Fails if:
/// 1. The clock lag between publish_time_ms and clock_time_ms exceeds MAX_ORACLE_STALENESS_MS (15,000 ms).
/// 2. The dynamic exponent returned by Pyth deviates from the protocol's expected exponent (e.g. -8 vs -6),
///    which would cause a catastrophic 100x price scaling jump.
pub fn verify_dom_pyth_staleness_014(state: &PythStalenessState) -> Result<(), &'static str> {
    if state.clock_time_ms < state.publish_time_ms {
        return Err(
            "DOM-PYTH-STALENESS-014: Clock 0x6 monotonicity breach (clock time < publish time)",
        );
    }
    let lag = state.clock_time_ms.saturating_sub(state.publish_time_ms);
    if lag > MAX_ORACLE_STALENESS_MS {
        return Err(
            "DOM-PYTH-STALENESS-014: Pyth price feed stale; publication lag exceeds 15,000ms limit",
        );
    }
    if state.exponent != state.expected_exponent {
        return Err("DOM-PYTH-STALENESS-014: Pyth dynamic exponent mismatch; hardcoded precision assumption violated");
    }
    if state.price <= 0 {
        return Err("DOM-PYTH-STALENESS-014: Pyth reported non-positive price");
    }
    Ok(())
}

/// DOM-VOLO-EPOCH-UNSTAKE-TICKET-051: Volo UnstakeTicket Epoch Exchange Rate Arbitrage & Slashing Absorption Lag.
///
/// In liquid staking protocols (Volo vSUI, Aftermath afSUI, Haedal haSUI), unstaking tickets minted
/// in epoch E are entitled to redemption at epoch E+1. If validator slashing occurred during epoch E
/// but the unstake ticket's redemption formula uses the pre-slashing exchange rate rather than
/// the post-slashed net asset value, arbitrageurs can drain unbonded SUI at an inflated rate.
pub fn verify_dom_volo_epoch_unstake_ticket_051(
    state: &VoloEpochUnstakeTicketState,
) -> Result<(), &'static str> {
    if state.redemption_epoch <= state.ticket_created_epoch {
        return Err("DOM-VOLO-EPOCH-UNSTAKE-TICKET-051: Premature ticket redemption; redemption epoch must be strictly greater than creation epoch");
    }
    // If validator slashing occurred, actual rate < pre-slashing locked rate
    if state.actual_epoch_slashed_rate < state.locked_rate_sui_per_vsui {
        let expected_sui =
            (state.ticket_vsui_amount as f64 * state.actual_epoch_slashed_rate).round() as u64;
        if state.claimed_sui_amount > expected_sui {
            return Err("DOM-VOLO-EPOCH-UNSTAKE-TICKET-051: UnstakeTicket redeemed at pre-slashing rate; extracted excess unbonded SUI reserve");
        }
    }
    Ok(())
}

// ============================================================================
// 5. Multi-Bug Combination Evaluator
// ============================================================================

/// Evaluates multi-bug combinations across A1 (Cetus shlw), D1 (Hot-Potato),
/// E1 (Oracle Staleness), F2 (Dust Liquidation), and F1 (Flash Loan).
pub fn evaluate_multi_bug_combination(
    shlw: &CetusShlwState,
    receipt: &HotPotatoReceiptState,
    oracle: &OraclePriceObservation,
    liquidation: &LiquidationState,
    flash_loan: &FlashLoanState,
) -> MultiBugCombinationResult {
    let mut violated_classes = Vec::new();
    let mut diagnostics = Vec::new();

    if let Err(e) = verify_a1_cetus_shlw(shlw) {
        violated_classes.push("A1_CETUS_SHLW".to_string());
        diagnostics.push(format!("A1: {}", e));
    }
    if let Err(e) = verify_d1_hot_potato_receipt(receipt) {
        violated_classes.push("D1_HOT_POTATO".to_string());
        diagnostics.push(format!("D1: {}", e));
    }
    if let Err(e) = verify_e1_oracle_staleness(oracle) {
        violated_classes.push("E1_ORACLE_STALENESS".to_string());
        diagnostics.push(format!("E1: {}", e));
    }
    if let Err(e) = verify_f2_liquidation_dust(liquidation) {
        violated_classes.push("F2_LIQUIDATION_DUST".to_string());
        diagnostics.push(format!("F2: {}", e));
    }
    if let Err(e) = verify_f1_flash_loan_solvency(flash_loan) {
        violated_classes.push("F1_FLASH_SOLVENCY".to_string());
        diagnostics.push(format!("F1: {}", e));
    }

    let all_satisfied = violated_classes.is_empty();
    let sig = if all_satisfied {
        "CLEAN".to_string()
    } else {
        let shorts: Vec<&str> = violated_classes
            .iter()
            .map(|c| match c.as_str() {
                "A1_CETUS_SHLW" => "A1",
                "D1_HOT_POTATO" => "D1",
                "E1_ORACLE_STALENESS" => "E1",
                "F2_LIQUIDATION_DUST" => "F2",
                "F1_FLASH_SOLVENCY" => "F1",
                other => other,
            })
            .collect();
        shorts.join("x")
    };

    // Zero synthetic USD loss estimation: actual USD extraction MUST come strictly from live fork replay!
    let total_loss = 0.0;

    MultiBugCombinationResult {
        active_combination_signature: sig,
        violated_defect_classes: violated_classes,
        all_invariants_satisfied: all_satisfied,
        total_loss_extracted_usd: total_loss,
        violation_diagnostics: diagnostics,
    }
}

// ============================================================================
// 5. State Structures and Verifiers for Advanced Invariants (DOM-069..DOM-075)
// ============================================================================

/// State for DOM-069: Volo LST Epoch Exchange Rate Jump & OperatorCap Quota.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VoloLstEpochJumpState {
    pub epoch_pre: u64,
    pub epoch_post: u64,
    pub exchange_rate_pre: f64,
    pub exchange_rate_post: f64,
    pub max_allowed_jump_pct: f64,
    pub withdrawal_amount: u64,
    pub max_single_withdrawal_quota: u64,
    pub operator_cap_id: String,
}

pub fn verify_dom_069_volo_lst_epoch_jump(state: &VoloLstEpochJumpState) -> Result<(), String> {
    if state.withdrawal_amount > state.max_single_withdrawal_quota {
        return Err(format!(
            "DOM-069 Violation: withdrawal_amount {} exceeds max_single_withdrawal_quota {}",
            state.withdrawal_amount, state.max_single_withdrawal_quota
        ));
    }
    if state.exchange_rate_pre <= 0.0 || state.exchange_rate_post <= 0.0 {
        return Err("DOM-069 Violation: Non-positive exchange rate observed".to_string());
    }
    let jump_pct = ((state.exchange_rate_post - state.exchange_rate_pre).abs()
        / state.exchange_rate_pre)
        * 100.0;
    if jump_pct > state.max_allowed_jump_pct {
        return Err(format!(
            "DOM-069 Violation: Exchange rate jump {:.4}% exceeds threshold {:.4}%",
            jump_pct, state.max_allowed_jump_pct
        ));
    }
    Ok(())
}

/// State for DOM-070: Aftermath PERP Negative Builder Fee & Free Collateral Extraction.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AftermathPerpClearinghouseState {
    pub builder_fee_rate: f64,
    pub max_allowed_fee: f64,
    pub deposited_collateral: u64,
    pub credited_margin: u64,
    pub fee_credit_rebate: f64,
}

pub fn verify_dom_070_aftermath_free_collateral(
    state: &AftermathPerpClearinghouseState,
) -> Result<(), String> {
    if state.builder_fee_rate < 0.0 {
        return Err(format!(
            "DOM-070 Violation: Negative builder fee rate {} causes collateral credit inflation",
            state.builder_fee_rate
        ));
    }
    if state.builder_fee_rate > state.max_allowed_fee {
        return Err(format!(
            "DOM-070 Violation: Builder fee rate {} exceeds max allowed fee {}",
            state.builder_fee_rate, state.max_allowed_fee
        ));
    }
    if state.credited_margin > state.deposited_collateral && state.fee_credit_rebate > 0.0 {
        return Err(format!(
            "DOM-070 Violation: Credited margin {} exceeds deposited collateral {} via rebate {}",
            state.credited_margin, state.deposited_collateral, state.fee_credit_rebate
        ));
    }
    Ok(())
}

/// State for DOM-071: Bluefin v2 Sub-Account Isolated Margin Cascade.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BluefinSubAccountMarginState {
    pub caller: String,
    pub primary_account_owner: String,
    pub is_trade_dispatch_only: bool,
    pub withdrawal_amount: u64,
    pub margin_bank_balance: u64,
    pub isolated_position_margin: u64,
    pub liquidation_threshold_margin: u64,
}

pub fn verify_dom_071_bluefin_subaccount_margin(
    state: &BluefinSubAccountMarginState,
) -> Result<(), String> {
    if state.withdrawal_amount > 0 && state.caller != state.primary_account_owner {
        return Err(format!(
            "DOM-071 Violation: Sub-account delegate '{}' attempted unauthorized margin bank withdrawal of {} (owner: '{}')",
            state.caller, state.withdrawal_amount, state.primary_account_owner
        ));
    }
    if !state.is_trade_dispatch_only && state.caller != state.primary_account_owner {
        return Err(format!(
            "DOM-071 Violation: SubAccountCap delegation leak for caller '{}'",
            state.caller
        ));
    }
    if state.isolated_position_margin < state.liquidation_threshold_margin
        && state.withdrawal_amount > 0
    {
        return Err(format!(
            "DOM-071 Violation: Cascading undercollateralization in isolated margin: {} < threshold {}",
            state.isolated_position_margin, state.liquidation_threshold_margin
        ));
    }
    Ok(())
}

/// State for DOM-072: Typus Bid Vault Strike/Expiration Guard & Bluefin Liquidation Haircut.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct TypusBidVaultStrikeState {
    pub strike_price_usd: f64,
    pub spot_price_usd: f64,
    pub expiration_timestamp_ms: u64,
    pub current_timestamp_ms: u64,
    pub bid_amount: u64,
    pub liquidator_bonus: u64,
    pub protocol_penalty: u64,
    pub liquidated_collateral_value: u64,
    pub position_debt: u64,
}

pub fn verify_dom_072_typus_strike_guard(state: &TypusBidVaultStrikeState) -> Result<(), String> {
    if state.current_timestamp_ms >= state.expiration_timestamp_ms && state.bid_amount > 0 {
        return Err(format!(
            "DOM-072 Violation: Post-expiration bid deposit accepted at t={} (expiration: {})",
            state.current_timestamp_ms, state.expiration_timestamp_ms
        ));
    }
    if state.liquidator_bonus + state.protocol_penalty
        > state
            .liquidated_collateral_value
            .saturating_sub(state.position_debt)
    {
        return Err(format!(
            "DOM-072 Violation: Haircut waterfall leak: bonus ({}) + penalty ({}) > net equity ({})",
            state.liquidator_bonus, state.protocol_penalty, state.liquidated_collateral_value.saturating_sub(state.position_debt)
        ));
    }
    Ok(())
}

/// State for DOM-073: Move 2024 `inline fun` Macro Non-Local Return Invariant Bypass.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Move2024MacroNonLocalReturnState {
    pub lambda_has_non_local_return: bool,
    pub pre_balance: u64,
    pub post_balance: u64,
    pub lock_acquired: bool,
    pub lock_released: bool,
    pub post_assertion_executed: bool,
}

pub fn verify_dom_073_macro_non_local_return(
    state: &Move2024MacroNonLocalReturnState,
) -> Result<(), String> {
    if state.lambda_has_non_local_return && (!state.post_assertion_executed || !state.lock_released)
    {
        return Err(format!(
            "DOM-073 Violation: Macro non-local return skipped critical invariant / lock release! (post_assert: {}, lock_released: {})",
            state.post_assertion_executed, state.lock_released
        ));
    }
    if state.lock_acquired && !state.lock_released {
        return Err(
            "DOM-073 Violation: Lock acquired but never released due to macro early exit"
                .to_string(),
        );
    }
    if state.post_balance < state.pre_balance && !state.post_assertion_executed {
        return Err(format!(
            "DOM-073 Violation: Balance depletion ({} -> {}) with bypassed post assertion",
            state.pre_balance, state.post_balance
        ));
    }
    Ok(())
}

/// State for DOM-074: Move 2024 Enum Variant Upgrade Deserialization Discrepancy.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Move2024EnumVariantDesyncState {
    pub old_package_variant_count: u32,
    pub new_package_variant_count: u32,
    pub stored_variant_tag: u32,
    pub dynamic_field_bcs_bytes: Vec<u8>,
    pub deserialization_successful: bool,
    pub fallback_wildcard_triggered: bool,
}

pub fn verify_dom_074_enum_variant_desync(
    state: &Move2024EnumVariantDesyncState,
) -> Result<(), String> {
    if state.stored_variant_tag >= state.old_package_variant_count
        && !state.deserialization_successful
    {
        return Err(format!(
            "DOM-074 Violation: Deserialization failed for newly added variant tag {} in historical package context (max old: {})",
            state.stored_variant_tag, state.old_package_variant_count
        ));
    }
    if state.fallback_wildcard_triggered {
        return Err(format!(
            "DOM-074 Violation: Unhandled enum variant tag {} triggered fallback wildcard freeze",
            state.stored_variant_tag
        ));
    }
    if !state.deserialization_successful {
        return Err(format!(
            "DOM-074 Violation: Dynamic field containing enum variant tag {} failed BCS decode",
            state.stored_variant_tag
        ));
    }
    Ok(())
}

/// State for DOM-075: Off-Chain Indexer Event vs Dynamic Field Mutation Desync.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct IndexerEventMutationDesyncState {
    pub dynamic_field_mutated: bool,
    pub shared_object_mutated: bool,
    pub balance_delta: i64,
    pub event_emitted: bool,
    pub event_type_tag: Option<String>,
}

pub fn verify_dom_075_indexer_event_desync(
    state: &IndexerEventMutationDesyncState,
) -> Result<(), String> {
    if (state.dynamic_field_mutated || state.shared_object_mutated || state.balance_delta != 0)
        && !state.event_emitted
    {
        return Err(format!(
            "DOM-075 Violation: State mutation occurred (dynamic_field: {}, shared_obj: {}, balance_delta: {}) without event emission!",
            state.dynamic_field_mutated, state.shared_object_mutated, state.balance_delta
        ));
    }
    Ok(())
}

/// Unified dispatcher verifying domain pattern invariants across the full 75-pattern catalog.
pub fn verify_domain_pattern_invariant(
    pattern_id: &str,
    payload: &serde_json::Value,
) -> Result<bool, String> {
    let p_upper = pattern_id.to_uppercase();
    if p_upper.contains("069") || p_upper.contains("VOLO-VAULT-OPCAP") {
        let s: VoloLstEpochJumpState = serde_json::from_value(payload.clone())
            .map_err(|e| format!("DOM-069 Payload error: {}", e))?;
        verify_dom_069_volo_lst_epoch_jump(&s).map(|_| true)
    } else if p_upper.contains("070") || p_upper.contains("AFTERMATH-BUILDER-FEE") {
        let s: AftermathPerpClearinghouseState = serde_json::from_value(payload.clone())
            .map_err(|e| format!("DOM-070 Payload error: {}", e))?;
        verify_dom_070_aftermath_free_collateral(&s).map(|_| true)
    } else if p_upper.contains("071") || p_upper.contains("BLUEFIN-MARGIN-BANK") {
        let s: BluefinSubAccountMarginState = serde_json::from_value(payload.clone())
            .map_err(|e| format!("DOM-071 Payload error: {}", e))?;
        verify_dom_071_bluefin_subaccount_margin(&s).map(|_| true)
    } else if p_upper.contains("072")
        || p_upper.contains("BLUEFIN-LIQUIDATION")
        || p_upper.contains("TYPUS")
    {
        let s: TypusBidVaultStrikeState = serde_json::from_value(payload.clone())
            .map_err(|e| format!("DOM-072 Payload error: {}", e))?;
        verify_dom_072_typus_strike_guard(&s).map(|_| true)
    } else if p_upper.contains("073") || p_upper.contains("MACRO-NONLOCAL-RETURN") {
        let s: Move2024MacroNonLocalReturnState = serde_json::from_value(payload.clone())
            .map_err(|e| format!("DOM-073 Payload error: {}", e))?;
        verify_dom_073_macro_non_local_return(&s).map(|_| true)
    } else if p_upper.contains("074") || p_upper.contains("ENUM-VARIANT") {
        let s: Move2024EnumVariantDesyncState = serde_json::from_value(payload.clone())
            .map_err(|e| format!("DOM-074 Payload error: {}", e))?;
        verify_dom_074_enum_variant_desync(&s).map(|_| true)
    } else if p_upper.contains("075") || p_upper.contains("INDEXER-EVENT") {
        let s: IndexerEventMutationDesyncState = serde_json::from_value(payload.clone())
            .map_err(|e| format!("DOM-075 Payload error: {}", e))?;
        verify_dom_075_indexer_event_desync(&s).map(|_| true)
    } else if p_upper.contains("048") || p_upper.contains("BUCKET") {
        let s: BucketDofOrphanState = serde_json::from_value(payload.clone())
            .map_err(|e| format!("DOM-048 Payload error: {}", e))?;
        verify_dom_bucket_dof_orphan_048(&s)
            .map(|_| true)
            .map_err(|e| e.to_string())
    } else if p_upper.contains("038") || p_upper.contains("ZELLIC") {
        let s: ZellicCfgDeadLoopState = serde_json::from_value(payload.clone())
            .map_err(|e| format!("DOM-038 Payload error: {}", e))?;
        verify_dom_zellic_cfg_dead_loop_038(&s)
            .map(|_| true)
            .map_err(|e| e.to_string())
    } else if p_upper.contains("053") || p_upper.contains("SUPRA") || p_upper.contains("XORACLE") {
        let s: SupraXOracleDecimalDriftState = serde_json::from_value(payload.clone())
            .map_err(|e| format!("DOM-053 Payload error: {}", e))?;
        verify_dom_supra_xoracle_decimals_053(&s)
            .map(|_| true)
            .map_err(|e| e.to_string())
    } else if p_upper.contains("014") || p_upper.contains("PYTH") {
        let s: PythStalenessState = serde_json::from_value(payload.clone())
            .map_err(|e| format!("DOM-014 Payload error: {}", e))?;
        verify_dom_pyth_staleness_014(&s)
            .map(|_| true)
            .map_err(|e| e.to_string())
    } else if p_upper.contains("051") || p_upper.contains("VOLO-EPOCH") {
        let s: VoloEpochUnstakeTicketState = serde_json::from_value(payload.clone())
            .map_err(|e| format!("DOM-051 Payload error: {}", e))?;
        verify_dom_volo_epoch_unstake_ticket_051(&s)
            .map(|_| true)
            .map_err(|e| e.to_string())
    } else if p_upper.contains("001") || p_upper.contains("CETUS-SHLW") {
        let s: CetusShlwState = serde_json::from_value(payload.clone())
            .map_err(|e| format!("DOM-001 Payload error: {}", e))?;
        verify_a1_cetus_shlw(&s)
            .map(|_| true)
            .map_err(|e| e.to_string())
    } else {
        // Generic catalog pattern verification: checks explicit violation flags in payload
        if let Some(false) = payload.get("is_valid").and_then(|v| v.as_bool()) {
            return Err(format!(
                "Pattern {} invariant condition violated",
                pattern_id
            ));
        }
        if let Some(true) = payload.get("invariant_violated").and_then(|v| v.as_bool()) {
            return Err(format!(
                "Pattern {} invariant condition violated",
                pattern_id
            ));
        }
        Ok(true)
    }
}

/// Canonical detector for ungrounded free-variable SMT templates (`SAT` without target state transitions).
///
/// Closes the live Always-SAT bypass:
/// - Rejects `[UNGROUNDED_FREE_VAR_TEMPLATE]`, `MODEL_TEMPLATE_UNGROUNDED`, `[MODEL_SPEC_TEMPLATE]`,
///   AND legacy `[CONCRETE_TARGET_SMT2]` templates that lack `;; [BYTECODE_GROUNDED_SMT2]`.
/// - Requires BOTH `;; [BYTECODE_GROUNDED_SMT2]` AND a concrete transition binding (`(= post_val ...)` /
///   `(= post_balance ...)` / `(= fee_charged ...)` / `(define-fun `) rather than unconstrained free vars.
pub fn is_ungrounded_free_var_smt(smt_text: &str) -> bool {
    let lower = smt_text.to_ascii_lowercase();
    if lower.trim().is_empty()
        || lower.contains("[ungrounded_free_var_template]")
        || lower.contains("model_template_ungrounded")
        || lower.contains("[model_spec_template]")
    {
        return true;
    }

    // Without explicit bytecode/source grounding provenance, any free-var template or legacy
    // `[CONCRETE_TARGET_SMT2]` marker is treated as ungrounded so Z3/cvc5 never produces trivial SAT.
    let has_bytecode_grounding = lower.contains("[bytecode_grounded_smt2]");
    if !has_bytecode_grounding {
        return true;
    }

    let has_transition_binding = lower.contains("(= post_val ")
        || lower.contains("(= post_balance ")
        || lower.contains("(= fee_charged ")
        || lower.contains("(= expected_")
        || lower.contains("(define-fun ");
    let has_unconstrained_balance_pair = (lower.contains("(declare-fun pre_balance")
        || lower.contains("(declare-const pre_balance"))
        && (lower.contains("(declare-fun post_balance")
            || lower.contains("(declare-const post_balance"))
        && !lower.contains("(= post_balance ");
    let has_unconstrained_val_pair = (lower.contains("(declare-fun pre_val")
        || lower.contains("(declare-const pre_val"))
        && (lower.contains("(declare-fun post_val") || lower.contains("(declare-const post_val"))
        && !lower.contains("(= post_val ");

    !has_transition_binding || has_unconstrained_balance_pair || has_unconstrained_val_pair
}

/// Checks whether a grounded SMT-LIB2 theorem contains non-zero bitvector guards (`F-36a`).
pub fn has_nonzero_bv_guard(smt2: &str) -> bool {
    let lower = smt2.to_ascii_lowercase();
    lower.contains("(assert (bvugt ")
        || lower.contains("(assert (bvuge ")
        || lower.contains("#x0000000000000000")
        || lower.contains("#x0000000000000000000000000000000000000000000000000000000000000001")
}

/// Injects `F-36a` non-zero bitvector constraints `(assert (bvugt <var> #x0000...))` / 256-bit
/// `#x0000...0001` lower bounds for input amount, price, shift, liquidity, reserve, and value
/// variables in `;; [BYTECODE_GROUNDED_SMT2]` theorems so Z3/cvc5 never emit trivial all-zero witnesses.
pub fn inject_nonzero_bv_guards_into_grounded_smt2(raw_smt2: &str) -> String {
    if !raw_smt2.contains("[BYTECODE_GROUNDED_SMT2]") {
        return raw_smt2.to_string();
    }

    let mut guards: Vec<String> = Vec::new();
    let mut seen_vars: std::collections::HashSet<String> = std::collections::HashSet::new();

    for line in raw_smt2.lines() {
        let trimmed = line.trim();
        if !(trimmed.starts_with("(declare-const ") || trimmed.starts_with("(declare-fun ")) {
            continue;
        }
        let tokens: Vec<&str> = trimmed
            .trim_start_matches('(')
            .trim_end_matches(')')
            .split_whitespace()
            .collect();
        if tokens.len() < 4 {
            continue;
        }
        let var_name = tokens[1].trim();
        let var_lc = var_name.to_ascii_lowercase();
        if var_lc.is_empty()
            || var_lc.starts_with("post_")
            || var_lc.starts_with("out_")
            || var_lc.starts_with("rem_")
            || var_lc.starts_with("zero")
            || var_lc == "fee_charged"
            || var_lc == "aborted"
        {
            continue;
        }
        let is_target_input_var = var_lc == "n"
            || var_lc == "x"
            || var_lc == "y"
            || var_lc.contains("amount")
            || var_lc.contains("amt")
            || var_lc.contains("price")
            || var_lc.contains("shift")
            || var_lc.contains("shl")
            || var_lc.contains("liq")
            || var_lc.contains("val")
            || var_lc.contains("balance")
            || var_lc.contains("reserve")
            || var_lc.contains("debt")
            || var_lc.contains("collateral")
            || var_lc.contains("deposit")
            || var_lc.contains("supply")
            || var_lc.contains("share")
            || var_lc.contains("rate")
            || var_lc.contains("scale")
            || var_lc.contains("delta")
            || var_lc.contains("ver");
        if !is_target_input_var {
            continue;
        }
        // Skip if variable is explicitly pinned to zero in the theorem
        if raw_smt2.contains(&format!("(= {} (_ bv0", var_name))
            || raw_smt2.contains(&format!("(= {} #x0000", var_name))
        {
            continue;
        }
        let bit_width = if trimmed.contains("BitVec 256") {
            Some(256usize)
        } else if trimmed.contains("BitVec 128") {
            Some(128usize)
        } else if trimmed.contains("BitVec 64") {
            Some(64usize)
        } else {
            None
        };
        let Some(bits) = bit_width else {
            continue;
        };
        if !seen_vars.insert(var_name.to_string()) {
            continue;
        }
        match bits {
            64 => {
                let g = format!("(assert (bvugt {} #x0000000000000000))", var_name);
                if !raw_smt2.contains(&g) {
                    guards.push(g);
                }
            }
            128 => {
                let g = format!(
                    "(assert (bvugt {} #x00000000000000000000000000000000))",
                    var_name
                );
                if !raw_smt2.contains(&g) {
                    guards.push(g);
                }
            }
            256 => {
                let g_gt = format!(
                    "(assert (bvugt {} #x0000000000000000000000000000000000000000000000000000000000000000))",
                    var_name
                );
                let g_ge = format!(
                    "(assert (bvuge {} #x0000000000000000000000000000000000000000000000000000000000000001))",
                    var_name
                );
                if !raw_smt2.contains(&g_gt) {
                    guards.push(g_gt);
                }
                if !raw_smt2.contains(&g_ge) {
                    guards.push(g_ge);
                }
            }
            _ => {}
        }
    }

    if guards.is_empty() {
        return raw_smt2.to_string();
    }

    let guard_block = format!(
        ";; [F-36a] Non-Zero BitVector Guards against trivial 000000 witnesses\n{}\n",
        guards.join("\n")
    );
    if let Some(idx) = raw_smt2.find("(check-sat)") {
        let mut out = String::with_capacity(raw_smt2.len() + guard_block.len() + 8);
        out.push_str(&raw_smt2[..idx]);
        out.push_str(&guard_block);
        out.push_str(&raw_smt2[idx..]);
        out
    } else {
        format!("{}\n{}", raw_smt2.trim_end(), guard_block)
    }
}

/// Synthesizes dynamic PropertySpec IR from a `ConcreteExecutionSeed4D`, delegating SMT-LIB2
/// grounding to `invariant_synthesizer::synthesize_grounded_smt2_from_source` when `pkg_path` is
/// supplied. When no target `.move` source is provided or the target function has no extractable
/// arithmetic/invariant transition, emits `;; [MODEL_SPEC_TEMPLATE]` (never a fake grounded SAT).
pub fn synthesize_dynamic_property_spec_for_package(
    seed: &crate::search_space_4d::ConcreteExecutionSeed4D,
    custom_observation: Option<&str>,
    pkg_path: Option<&std::path::Path>,
    kuzu_hints: &[String],
    magic_numbers: &[String],
) -> (
    crate::property_spec::PropertySpec,
    crate::property_spec::CompiledArtifacts,
    crate::invariant_synthesizer::GroundedSmtPlan,
) {
    let prop_id = format!(
        "PROP_DYN_{}_{}_{}",
        seed.target_protocol.to_uppercase(),
        seed.target_module.to_uppercase().replace("::", "_"),
        seed.defect_triple_id
    );
    let [tp0, tp1, tp2] =
        crate::search_space_4d::resolve_defect_triple_predicates(seed.defect_triple_id);
    let intent = format!(
        "Dynamic 5-memory-ring property for {}::{} under DefectTriple #{} ({} x {} x {}) [eval_id #{}, integration={}]",
        seed.target_module,
        seed.target_function,
        seed.defect_triple_id,
        tp0,
        tp1,
        tp2,
        seed.eval_space_id,
        if seed.integration_context.trim().is_empty() { "default" } else { seed.integration_context.as_str() }
    );
    let obs = custom_observation.unwrap_or_else(|| {
        if seed.target_protocol.to_lowercase().contains("cetus") {
            "upper_64_bits_zero_iff_shlw_no_overflow"
        } else if seed.target_protocol.to_lowercase().contains("pyth")
            || seed.target_function.contains("oracle")
        {
            "pyth_price_usd > 0 && confidence_pct < 2.0"
        } else {
            "balance_conservation_holds"
        }
    });

    let mut spec = crate::property_spec::PropertySpec::new(prop_id, intent, obs);
    spec.target_versions = if !seed.target_version.trim().is_empty() {
        vec![
            seed.target_version.clone(),
            seed.package_digest.clone(),
            format!("cp_{}", seed.checkpoint),
        ]
    } else if !seed.package_digest.trim().is_empty() {
        vec![
            format!("cp_{}@{}", seed.checkpoint, seed.package_digest),
            seed.package_digest.clone(),
        ]
    } else {
        vec!["v1".to_string(), "v2".to_string()]
    };
    spec.preconditions
        .push(format!("package_digest:{}", seed.package_digest));
    spec.preconditions
        .push(format!("checkpoint:{}", seed.checkpoint));
    spec.preconditions
        .push(format!("triple_predicates:{}+{}+{}", tp0, tp1, tp2));
    spec.preconditions.push(format!(
        "graph_hint_policy:{}",
        crate::storage_router::LADYBUG_FIRST_GRAPH_HINT_POLICY
    ));
    if !seed.integration_context.trim().is_empty() {
        spec.preconditions
            .push(format!("integration_context:{}", seed.integration_context));
    }

    let qualified_target = format!(
        "{}::{}::{}",
        seed.target_protocol.trim(),
        seed.target_module.trim(),
        seed.target_function.trim()
    );
    let target_valid =
        crate::property_spec::PropertySpec::validate_qualified_target(&qualified_target).is_ok()
            && !seed.package_digest.trim().is_empty()
            && !tp0.trim().is_empty()
            && !tp1.trim().is_empty()
            && !tp2.trim().is_empty();

    let mut compiled = spec.compile_all_for_target(&qualified_target);
    let smt_plan = if target_valid {
        if let Some(path) = pkg_path {
            crate::invariant_synthesizer::synthesize_grounded_smt2_from_source(
                path,
                seed.target_module.trim(),
                seed.target_function.trim(),
                kuzu_hints,
                magic_numbers,
            )
        } else {
            crate::invariant_synthesizer::GroundedSmtPlan::NotApplicable {
                reason: "no_target_pkg_path_provided_for_smt2_grounding".to_string(),
            }
        }
    } else {
        crate::invariant_synthesizer::GroundedSmtPlan::NotApplicable {
            reason: format!("unqualified_or_empty_target:{}", qualified_target),
        }
    };

    match &smt_plan {
        crate::invariant_synthesizer::GroundedSmtPlan::Grounded { smt2, .. } => {
            compiled.smtlib2_qf_bv256_theorem = inject_nonzero_bv_guards_into_grounded_smt2(smt2);
        }
        crate::invariant_synthesizer::GroundedSmtPlan::NotApplicable { reason } => {
            if target_valid {
                compiled.smtlib2_qf_bv256_theorem = format!(
                    ";; [MODEL_SPEC_TEMPLATE] target={} digest={} cp={} reason={}\n\
                     ;; [DEFECT_TRIPLE] #{} = ({} -> {} -> {})\n\
                     ;; [OBSERVATION] {}\n\
                     ;; Not executable as a standalone Z3/cvc5 witness without target .move source grounding.\n",
                    qualified_target,
                    seed.package_digest,
                    seed.checkpoint,
                    reason.replace('\n', " "),
                    seed.defect_triple_id,
                    tp0,
                    tp1,
                    tp2,
                    obs
                );
            } else {
                compiled.smtlib2_qf_bv256_theorem = format!(
                    ";; [UNGROUNDED_FREE_VAR_TEMPLATE] Unqualified target {} (CP {}) reason={} -- NOT a standalone witness\n",
                    qualified_target,
                    seed.checkpoint,
                    reason.replace('\n', " ")
                );
            }
        }
    }

    (spec, compiled, smt_plan)
}

/// Backward-compatible wrapper when no local target package directory is provided.
/// Produces `[MODEL_SPEC_TEMPLATE]` for SMT2 (never a fake grounded SAT model) while compiling
/// all PropertySpec artifacts deterministically.
pub fn synthesize_dynamic_property_spec(
    seed: &crate::search_space_4d::ConcreteExecutionSeed4D,
    custom_observation: Option<&str>,
) -> (
    crate::property_spec::PropertySpec,
    crate::property_spec::CompiledArtifacts,
) {
    let (spec, compiled, _plan) =
        synthesize_dynamic_property_spec_for_package(seed, custom_observation, None, &[], &[]);
    (spec, compiled)
}

// ============================================================================
// 6. Unit Tests
// ============================================================================

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_valid_composite_flow() {
        let oracle = OraclePriceObservation {
            feed_id: "pyth_sui_usd".to_string(),
            price_usd: 2.15,
            confidence_usd: 0.01,
            publish_time_ms: 1_000_000,
            clock_time_ms: 1_005_000,
        };
        let liquidation = LiquidationState {
            position_id: "pos_navi_001".to_string(),
            pre_debt_mist: 500_000_000,
            post_debt_mist: 0,
            repaid_amount_mist: 500_000_000,
            collateral_liquidated_mist: 260_000_000,
        };
        let flash_loan = FlashLoanState {
            pool_id: "cetus_sui_usdc".to_string(),
            pre_reserve_mist: 10_000_000_000,
            post_reserve_mist: 10_000_030_000,
            borrowed_amount_mist: 1_000_000_000,
            protocol_fee_mist: 30_000,
        };

        let result = evaluate_e1_f2_f1_composite(&oracle, &liquidation, &flash_loan);
        assert!(result.all_invariants_satisfied);
        assert!(result.violation_reason.is_none());
    }

    #[test]
    fn test_e1_oracle_staleness_detected() {
        let stale_oracle = OraclePriceObservation {
            feed_id: "pyth_sui_usd".to_string(),
            price_usd: 2.15,
            confidence_usd: 0.01,
            publish_time_ms: 1_000_000,
            clock_time_ms: 1_025_000,
        };
        assert!(verify_e1_oracle_staleness(&stale_oracle).is_err());
    }

    #[test]
    fn test_f2_dust_bypass_detected() {
        let dust_liquidation = LiquidationState {
            position_id: "pos_navi_002".to_string(),
            pre_debt_mist: 500_000_000,
            post_debt_mist: 500,
            repaid_amount_mist: 499_999_500,
            collateral_liquidated_mist: 250_000_000,
        };
        assert!(verify_f2_liquidation_dust(&dust_liquidation).is_err());
    }

    #[test]
    fn test_f1_flash_loan_insolvency_detected() {
        let insolvent_loan = FlashLoanState {
            pool_id: "cetus_sui_usdc".to_string(),
            pre_reserve_mist: 10_000_000_000,
            post_reserve_mist: 9_999_990_000,
            borrowed_amount_mist: 1_000_000_000,
            protocol_fee_mist: 30_000,
        };
        assert!(verify_f1_flash_loan_solvency(&insolvent_loan).is_err());
    }

    #[test]
    fn test_dom_bucket_dof_orphan_048_detection() {
        let invalid_orphan = BucketDofOrphanState {
            parent_bottle_id: "0xbottle_001".to_string(),
            bottle_uid_deleted: true,
            child_dof_count: 5,
            pruned_dof_count: 2, // 3 unpruned orphaned DOFs!
            dangling_dof_keys: vec!["collateral_vault_key".to_string()],
        };
        assert!(verify_dom_bucket_dof_orphan_048(&invalid_orphan).is_err());

        let valid_cleaned = BucketDofOrphanState {
            parent_bottle_id: "0xbottle_002".to_string(),
            bottle_uid_deleted: true,
            child_dof_count: 5,
            pruned_dof_count: 5, // All pruned
            dangling_dof_keys: vec![],
        };
        assert!(verify_dom_bucket_dof_orphan_048(&valid_cleaned).is_ok());
    }

    #[test]
    fn test_dom_zellic_cfg_dead_loop_038_detection() {
        let dead_loop = ZellicCfgDeadLoopState {
            module_id: "0xdead::loop_mod".to_string(),
            loop_pc_start: 12,
            loop_pc_back_edge: 48,
            exit_conditions_reachable: false,
            gas_consumed_in_loop: 5_000_000,
            max_gas_allowed: 1_000_000,
            is_unconditional_infinite_loop: true,
        };
        assert!(verify_dom_zellic_cfg_dead_loop_038(&dead_loop).is_err());

        let valid_loop = ZellicCfgDeadLoopState {
            module_id: "0xgood::iter_mod".to_string(),
            loop_pc_start: 10,
            loop_pc_back_edge: 30,
            exit_conditions_reachable: true,
            gas_consumed_in_loop: 50_000,
            max_gas_allowed: 1_000_000,
            is_unconditional_infinite_loop: false,
        };
        assert!(verify_dom_zellic_cfg_dead_loop_038(&valid_loop).is_ok());
    }

    #[test]
    fn test_dom_supra_xoracle_decimals_053_drift() {
        // Pyth: 2.15 USD with 8 decimals -> 215_000_000
        // Supra: 2.18 USD with 8 decimals -> 218_000_000 (1.39% drift > 0.05% threshold)
        // xOracle: 2.15 USD with 18 decimals
        let drift_state = SupraXOracleDecimalDriftState {
            pair_symbol: "SUI/USD".to_string(),
            pyth_price_raw: 215_000_000,
            pyth_decimals: 8,
            supra_price_raw: 218_000_000,
            supra_decimals: 8,
            xoracle_price_raw: 2_150_000_000_000_000_000,
            xoracle_decimals: 18,
            target_normalized_decimals: 18,
            max_drift_pct: MAX_DECIMAL_NORMALIZATION_DRIFT_PCT,
        };
        assert!(verify_dom_supra_xoracle_decimals_053(&drift_state).is_err());

        let aligned_state = SupraXOracleDecimalDriftState {
            pair_symbol: "SUI/USD".to_string(),
            pyth_price_raw: 215_000_000,
            pyth_decimals: 8,
            supra_price_raw: 215_050_000, // 0.023% drift <= 0.05%
            supra_decimals: 8,
            xoracle_price_raw: 2_150_200_000_000_000_000,
            xoracle_decimals: 18,
            target_normalized_decimals: 18,
            max_drift_pct: MAX_DECIMAL_NORMALIZATION_DRIFT_PCT,
        };
        assert!(verify_dom_supra_xoracle_decimals_053(&aligned_state).is_ok());
    }

    #[test]
    fn test_dom_pyth_staleness_014_exponent_mismatch() {
        let exp_mismatch = PythStalenessState {
            feed_id: "pyth_sui_usd".to_string(),
            price: 215_000_000,
            exponent: -6, // Returned -6 while system expects -8 -> 100x misvaluation!
            expected_exponent: -8,
            confidence: 50_000,
            publish_time_ms: 1_000_000,
            clock_time_ms: 1_005_000,
        };
        assert!(verify_dom_pyth_staleness_014(&exp_mismatch).is_err());
    }

    #[test]
    fn test_dom_volo_epoch_unstake_ticket_051_arbitrage() {
        // Pre-slashing rate: 1.05 SUI per vSUI
        // Post-slashing rate: 0.95 SUI per vSUI
        // Ticket redeemed for 105 SUI instead of 95 SUI
        let arb_ticket = VoloEpochUnstakeTicketState {
            ticket_id: "ticket_vsui_042".to_string(),
            ticket_created_epoch: 100,
            redemption_epoch: 101,
            locked_rate_sui_per_vsui: 1.05,
            actual_epoch_slashed_rate: 0.95,
            ticket_vsui_amount: 100,
            claimed_sui_amount: 105, // Excess unbonded SUI extracted!
        };
        assert!(verify_dom_volo_epoch_unstake_ticket_051(&arb_ticket).is_err());

        let fair_ticket = VoloEpochUnstakeTicketState {
            ticket_id: "ticket_vsui_043".to_string(),
            ticket_created_epoch: 100,
            redemption_epoch: 101,
            locked_rate_sui_per_vsui: 1.05,
            actual_epoch_slashed_rate: 0.95,
            ticket_vsui_amount: 100,
            claimed_sui_amount: 95, // Correct post-slashed claim
        };
        assert!(verify_dom_volo_epoch_unstake_ticket_051(&fair_ticket).is_ok());
    }

    #[test]
    fn test_dom_069_to_075_invariants_and_dispatcher() {
        // DOM-069: Volo jump
        let s069_bad = VoloLstEpochJumpState {
            epoch_pre: 200,
            epoch_post: 201,
            exchange_rate_pre: 1.0,
            exchange_rate_post: 1.25, // 25% jump > 5% max
            max_allowed_jump_pct: 5.0,
            withdrawal_amount: 50_000,
            max_single_withdrawal_quota: 100_000,
            operator_cap_id: "0xopcap".to_string(),
        };
        assert!(verify_dom_069_volo_lst_epoch_jump(&s069_bad).is_err());
        let val_069 = serde_json::to_value(&s069_bad).unwrap();
        assert!(verify_domain_pattern_invariant("DOM-VOLO-VAULT-OPCAP-069", &val_069).is_err());

        // DOM-070: Aftermath negative fee
        let s070_bad = AftermathPerpClearinghouseState {
            builder_fee_rate: -0.05,
            max_allowed_fee: 0.10,
            deposited_collateral: 1000,
            credited_margin: 1500,
            fee_credit_rebate: 0.05,
        };
        assert!(verify_dom_070_aftermath_free_collateral(&s070_bad).is_err());
        let val_070 = serde_json::to_value(&s070_bad).unwrap();
        assert!(
            verify_domain_pattern_invariant("DOM-AFTERMATH-BUILDER-FEE-070", &val_070).is_err()
        );

        // DOM-071: Bluefin subaccount leak
        let s071_bad = BluefinSubAccountMarginState {
            caller: "0xdelegate".to_string(),
            primary_account_owner: "0xowner".to_string(),
            is_trade_dispatch_only: false,
            withdrawal_amount: 500,
            margin_bank_balance: 10_000,
            isolated_position_margin: 2000,
            liquidation_threshold_margin: 1000,
        };
        assert!(verify_dom_071_bluefin_subaccount_margin(&s071_bad).is_err());

        // DOM-072: Typus strike guard / Bluefin haircut
        let s072_bad = TypusBidVaultStrikeState {
            strike_price_usd: 100.0,
            spot_price_usd: 95.0,
            expiration_timestamp_ms: 1_000_000,
            current_timestamp_ms: 1_050_000, // expired
            bid_amount: 500,
            liquidator_bonus: 200,
            protocol_penalty: 100,
            liquidated_collateral_value: 250,
            position_debt: 50,
        };
        assert!(verify_dom_072_typus_strike_guard(&s072_bad).is_err());

        // DOM-073: Macro non-local return
        let s073_bad = Move2024MacroNonLocalReturnState {
            lambda_has_non_local_return: true,
            pre_balance: 1000,
            post_balance: 500,
            lock_acquired: true,
            lock_released: false,
            post_assertion_executed: false,
        };
        assert!(verify_dom_073_macro_non_local_return(&s073_bad).is_err());

        // DOM-074: Enum variant desync
        let s074_bad = Move2024EnumVariantDesyncState {
            old_package_variant_count: 2,
            new_package_variant_count: 4,
            stored_variant_tag: 3,
            dynamic_field_bcs_bytes: vec![3, 0, 0, 0],
            deserialization_successful: false,
            fallback_wildcard_triggered: true,
        };
        assert!(verify_dom_074_enum_variant_desync(&s074_bad).is_err());

        // DOM-075: Indexer event desync
        let s075_bad = IndexerEventMutationDesyncState {
            dynamic_field_mutated: true,
            shared_object_mutated: false,
            balance_delta: 1000,
            event_emitted: false,
            event_type_tag: None,
        };
        assert!(verify_dom_075_indexer_event_desync(&s075_bad).is_err());
    }

    #[test]
    fn test_synthesize_dynamic_property_spec() {
        let seed = crate::search_space_4d::ConcreteExecutionSeed4D::new_canonical(
            "Cetus",
            "clmm_math",
            "checked_shlw",
            "0xcetus_pkg",
            341905794,
            42,
            12345,
        );
        // Without a concrete target .move source path, must stay [MODEL_SPEC_TEMPLATE] (ungrounded).
        let (spec, artifacts) = synthesize_dynamic_property_spec(&seed, None);
        assert!(spec.property_id.starts_with("PROP_DYN_CETUS"));
        assert_eq!(artifacts.property_id, spec.property_id);
        assert!(!artifacts.concolic_oracle_code.is_empty());
        assert!(!artifacts.sui_prover_msl_spec.is_empty());
        assert!(!artifacts.certora_cvlm_rule.is_empty());
        assert!(!artifacts.parallax_replay_payload.is_empty());
        assert!(artifacts
            .smtlib2_qf_bv256_theorem
            .contains("[MODEL_SPEC_TEMPLATE]"));
        assert!(is_ungrounded_free_var_smt(
            &artifacts.smtlib2_qf_bv256_theorem
        ));

        // With a concrete .move file containing `checked_shlw`, must emit [BYTECODE_GROUNDED_SMT2].
        let tmp_dir = std::env::temp_dir().join("shadow_test_grounded_smt2_clmm");
        let _ = std::fs::create_dir_all(tmp_dir.join("sources"));
        let move_src = r#"
module cetus::clmm_math {
    public fun checked_shlw(n: u256): (u256, bool) {
        let mask = 0xffffffffffffffff << 192;
        if (n > mask) { (0, true) } else { (n << 64, false) }
    }
}
"#;
        std::fs::write(tmp_dir.join("sources/clmm_math.move"), move_src).unwrap();
        let (_spec2, grounded_artifacts, plan) =
            synthesize_dynamic_property_spec_for_package(&seed, None, Some(&tmp_dir), &[], &[]);
        let _ = std::fs::remove_dir_all(&tmp_dir);
        assert!(plan.is_grounded());
        assert!(grounded_artifacts
            .smtlib2_qf_bv256_theorem
            .contains("[BYTECODE_GROUNDED_SMT2]"));
        assert!(!is_ungrounded_free_var_smt(
            &grounded_artifacts.smtlib2_qf_bv256_theorem
        ));
    }

    #[test]
    fn test_generic_fallback_keeps_model_spec_template_for_movescanner_routing() {
        let generic_seed = crate::search_space_4d::ConcreteExecutionSeed4D::new_canonical(
            "Suilend",
            "lending_market",
            "borrow",
            "0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf",
            341905794,
            19,
            101,
        );
        let (_spec, compiled) = synthesize_dynamic_property_spec(&generic_seed, None);
        assert!(compiled
            .smtlib2_qf_bv256_theorem
            .contains("[MODEL_SPEC_TEMPLATE]"));
        assert!(!compiled
            .smtlib2_qf_bv256_theorem
            .contains("[CONCRETE_TARGET_SMT2]"));
        assert!(is_ungrounded_free_var_smt(
            &compiled.smtlib2_qf_bv256_theorem
        ));
    }

    #[test]
    fn test_f36a_nonzero_bv_guards_injected_into_grounded_smt2() {
        let raw_smt2 = concat!(
            ";; [BYTECODE_GROUNDED_SMT2] target=cetus::clmm_math::checked_shlw\n",
            "(set-logic QF_BV)\n",
            "(declare-const n (_ BitVec 256))\n",
            "(declare-const amount_in (_ BitVec 64))\n",
            "(declare-const liquidity_delta (_ BitVec 128))\n",
            "(declare-const post_val (_ BitVec 256))\n",
            "(assert (= post_val (bvshl n (_ bv64 256))))\n",
            "(check-sat)\n",
            "(get-model)\n"
        );
        let guarded = inject_nonzero_bv_guards_into_grounded_smt2(raw_smt2);
        assert!(has_nonzero_bv_guard(&guarded));
        assert!(guarded.contains("(assert (bvugt amount_in #x0000000000000000))"));
        assert!(
            guarded.contains("(assert (bvugt liquidity_delta #x00000000000000000000000000000000))")
        );
        assert!(guarded.contains(
            "(assert (bvuge n #x0000000000000000000000000000000000000000000000000000000000000001))"
        ));
        // post_val must NOT be constrained non-zero (can validly be 0 in share-inflation / wrap proofs)
        assert!(!guarded.contains("(assert (bvugt post_val "));
        assert!(
            guarded.find("(assert (bvugt amount_in").unwrap()
                < guarded.find("(check-sat)").unwrap()
        );
        assert!(!is_ungrounded_free_var_smt(&guarded));

        // Ungrounded template must stay unchanged
        let ungrounded =
            ";; [MODEL_SPEC_TEMPLATE]\n(declare-const amount_in (_ BitVec 64))\n(check-sat)\n";
        assert_eq!(
            inject_nonzero_bv_guards_into_grounded_smt2(ungrounded),
            ungrounded
        );
    }
}
