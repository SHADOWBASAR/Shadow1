// Copyright (c) Project SHADOW Defensive AI Swarm
// Move Invariant Oracle Synthesizer: NAVI Prime Defensive Audit
// Target Findings: DOM-CROSS-MARGIN-FLASH-REPAY-JOIN-084 & DOM-LIQUIDATION-DUST-BYPASS-085

module navi_prime::navi_prime_oracle;

use std::string::{Self as string, String};
use sui::object::{Self, ID, UID};
use sui::tx_context::{Self, TxContext};
use sui::coin::{Self, Coin};
use sui::balance::{Self, Balance};
use belobog::oracle;

// --- Protocol Constants ---
const MIN_LIQUIDATION_DUST_MIST: u64 = 100000;
const MAX_ORACLE_LAG_MS: u64 = 15000;

// --- Error Codes ---
const E_POOL_MISMATCH: u64 = 101;
const E_INSUFFICIENT_PAYMENT: u64 = 102;
const E_ORACLE_STALE: u64 = 103;

// --- Mock / Struct Definitions for Standalone Fuzzing ---
public struct TestPool<phantom T> has key {
    id: UID,
    reserve: Balance<T>,
    total_debt: u64,
}

public struct FlashLoanReceipt<phantom T> {
    pool_id: ID,
    amount: u64,
    fee: u64,
}

public fun create_test_pool<T>(initial_balance: Balance<T>, ctx: &mut TxContext): TestPool<T> {
    TestPool {
        id: object::new(ctx),
        reserve: initial_balance,
        total_debt: 0,
    }
}

public fun create_flash_receipt<T>(pool_id: ID, amount: u64, fee: u64): FlashLoanReceipt<T> {
    FlashLoanReceipt {
        pool_id,
        amount,
        fee,
    }
}

public fun pool_id<T>(pool: &TestPool<T>): ID {
    object::id(pool)
}

public fun pool_reserve_val<T>(pool: &TestPool<T>): u64 {
    balance::value(&pool.reserve)
}

// =========================================================================
// ORACLE 1: Befund 69 - DOM-CROSS-MARGIN-FLASH-REPAY-JOIN-084
// Invariante I_RepayExactness:
// A flash loan repayment MUST strictly equal amount + fee.
// Any overpayment or unchecked return value deviation triggers oracle::crash_because.
// =========================================================================

/// Concolic Fuzzing Wrapper & Invariant Oracle for Flash Loan Repayment.
/// Intercepts repayment, verifies checked return value of balance::join,
/// and asserts strict balance conservation.
public fun verify_flash_repay_exactness_oracle<T>(
    pool: &mut TestPool<T>,
    receipt: FlashLoanReceipt<T>,
    repay_coin: Coin<T>
) {
    let FlashLoanReceipt { pool_id: expected_id, amount, fee } = receipt;

    // 1. Precondition Verification
    if (object::id(pool) != expected_id) {
        oracle::crash_because(string::utf8(b"Precondition failed: Pool ID mismatch in flash loan repayment"));
        assert!(false, E_POOL_MISMATCH);
    };

    let total_required = amount + fee;
    let actual_payment = coin::value(&repay_coin);
    let pre_reserve = balance::value(&pool.reserve);

    // 2. Underpayment Check
    if (actual_payment < total_required) {
        oracle::crash_because(string::utf8(b"Invariant Breach: Underpayment in flash loan repayment"));
        assert!(false, E_INSUFFICIENT_PAYMENT);
    };

    // 3. Finding 69 Overpayment / Unchecked Return Check:
    // If payment > total_required, excess funds are absorbed into reserve without accounting!
    if (actual_payment > total_required) {
        oracle::crash_because(string::utf8(
            b"DOM-CROSS-MARGIN-FLASH-REPAY-JOIN-084: Repayment exceeds required amount (reserve desync overpayment leakage)"
        ));
    };

    // Execute balance join and capture the return value (fixing unchecked return)
    let repay_bal = coin::into_balance(repay_coin);
    let joined_reserve_value = balance::join(&mut pool.reserve, repay_bal);

    // 4. Return Value Integrity Check:
    // balance::join returns the new balance. It must exactly match pre_reserve + actual_payment.
    if (joined_reserve_value != pre_reserve + actual_payment) {
        oracle::crash_because(string::utf8(
            b"DOM-CROSS-MARGIN-FLASH-REPAY-JOIN-084: Checked return value of balance::join failed to match reserve accounting"
        ));
    };

    // 5. Post-Condition Conservation Invariant:
    // Reserve must equal pre_reserve + amount + fee (exactness)
    let post_reserve = balance::value(&pool.reserve);
    if (post_reserve != pre_reserve + total_required) {
        oracle::crash_because(string::utf8(
            b"DOM-CROSS-MARGIN-FLASH-REPAY-JOIN-084: Repay exactness invariant failed: post_reserve != pre_reserve + amount + fee"
        ));
    };
}

/// Standalone scalar arithmetic oracle for concolic branch fuzzing (Belobog Bytecode Engine).
public fun check_repay_exactness_scalar(pre_reserve: u64, amount: u64, fee: u64, payment: u64): u64 {
    let total_required = amount + fee;

    if (payment < total_required) {
        oracle::crash_because(string::utf8(b"Precondition failed: Insufficient payment"));
        return 0
    };

    if (payment != total_required) {
        oracle::crash_because(string::utf8(
            b"DOM-CROSS-MARGIN-FLASH-REPAY-JOIN-084: Repayment exactness violation (payment != amount + fee)"
        ));
    };

    let post_reserve = pre_reserve + payment;
    if (post_reserve != pre_reserve + total_required) {
        oracle::crash_because(string::utf8(
            b"DOM-CROSS-MARGIN-FLASH-REPAY-JOIN-084: Post reserve does not match pre_reserve + amount + fee"
        ));
    };

    post_reserve
}

// =========================================================================
// ORACLE 2: Befund 70 - DOM-LIQUIDATION-DUST-BYPASS-085
// Invariante I_NoToxicDust:
// A debt position must either be completely cleared (post_debt == 0)
// OR remain above or equal to MIN_LIQUIDATION_DUST_MIST (100,000 MIST).
// Any 0 < post_debt < MIN_LIQUIDATION_DUST_MIST triggers oracle::crash_because.
// =========================================================================

/// Concolic Fuzzing Wrapper & Invariant Oracle for Repay / Liquidation with Oracle Timestamp.
/// Evaluates temporal freshness and asserts strict dust avoidance.
public fun verify_repay_with_oracle_check_oracle(
    clock_ms: u64,
    publish_ms: u64,
    pre_debt_mist: u64,
    repay_mist: u64
): u64 {
    // 1. Oracle Freshness Preconditions
    if (clock_ms < publish_ms) {
        oracle::crash_because(string::utf8(b"Precondition failed: Oracle timestamp in the future"));
        assert!(false, E_ORACLE_STALE);
    };

    if (clock_ms - publish_ms > MAX_ORACLE_LAG_MS) {
        oracle::crash_because(string::utf8(b"Oracle Staleness Breach: clock_ms - publish_ms > MAX_ORACLE_LAG_MS"));
        assert!(false, E_ORACLE_STALE);
    };

    if (pre_debt_mist < repay_mist) {
        oracle::crash_because(string::utf8(b"Precondition failed: Repay amount exceeds pre-debt"));
        assert!(false, 1003);
    };

    let post_debt = pre_debt_mist - repay_mist;

    // 2. Finding 70 Toxic Dust Invariant Check:
    // If debt is reduced to non-zero, it MUST be >= MIN_LIQUIDATION_DUST_MIST.
    // If 0 < post_debt < MIN_LIQUIDATION_DUST_MIST, liquidators cannot economically liquidate the position.
    let is_clean_zero = (post_debt == 0);
    let is_above_dust = (post_debt >= MIN_LIQUIDATION_DUST_MIST);

    if (!is_clean_zero && !is_above_dust) {
        oracle::crash_because(string::utf8(
            b"DOM-LIQUIDATION-DUST-BYPASS-085: Debt position reduced to non-zero value below MIN_LIQUIDATION_DUST_MIST (toxic dust)"
        ));
    };

    post_debt
}

/// Standalone liquidation obligation oracle for direct state transition verification.
public fun check_liquidation_dust_invariant(pre_debt: u64, liquidated_amount: u64): u64 {
    assert!(pre_debt >= liquidated_amount, 1003);
    let remaining_debt = pre_debt - liquidated_amount;

    if (remaining_debt > 0 && remaining_debt < MIN_LIQUIDATION_DUST_MIST) {
        oracle::crash_because(string::utf8(
            b"DOM-LIQUIDATION-DUST-BYPASS-085: Toxic dust position generated: 0 < remaining_debt < 100000 MIST"
        ));
    };

    remaining_debt
}

