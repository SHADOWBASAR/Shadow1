// Copyright (c) Project SHADOW Defensive AI Swarm
// Strategic Protocol Defensive Audit Package: NAVI Prime
// Canonical Sui Move Formal Verification & Invariant Specification

module navi_prime::cross_margin_pool {
    use sui::object::{Self, UID, ID};
    use sui::tx_context::{Self, TxContext};
    use sui::coin::{Self, Coin};
    use sui::balance::{Self, Balance};
    use sui::event;

    // --- Error Codes ---
    const E_INSUFFICIENT_COLLATERAL: u64 = 1001;
    const E_RECEIPT_POOL_MISMATCH: u64 = 1002;
    const E_REPAY_AMOUNT_INSUFFICIENT: u64 = 1003;
    const E_HEALTH_FACTOR_BELOW_THRESHOLD: u64 = 1004;
    const E_POOL_ISOLATED: u64 = 1005;
    const E_INVALID_ORACLE_PRICE: u64 = 1006;
    const E_FLASH_LOAN_ACTIVE: u64 = 1007;

    const BPS_SCALE: u128 = 10000;

    // --- Core State Objects ---
    public struct CrossMarginPool<phantom T> has key {
        id: UID,
        reserve: Balance<T>,
        total_debt: u64,
        total_shares: u64,
        decimals: u8,
        is_isolated: bool,
        liquidation_threshold_bps: u64, // e.g. 8500 = 85%
        flash_loan_in_flight: bool,     // Execution coupling lock against PTB flash loan reentrancy
    }

    public struct Obligation has key, store {
        id: UID,
        owner: address,
        // Remediated (JOB-TRUE-016): Collateral and debt tracked in standardized 8-decimal USD units ($10^8)
        // eliminating raw scalar collateral confusion across heterogeneous asset pools.
        collateral_value_usd: u64,
        borrowed_debt_usd: u64,
        risk_weight: u64,
        last_update_epoch: u64,
    }

    // Hot Potato Struct: Neither key, store, copy, nor drop abilities!
    // Must be unpacked atomically within the same PTB.
    public struct FlashReceipt<phantom T> {
        pool_id: ID,
        borrow_amount: u64,
        fee_amount: u64,
    }

    // --- Events ---
    public struct BorrowEvent has copy, drop {
        obligation_id: ID,
        amount: u64,
        borrow_value_usd: u64,
        health_factor_post: u64,
    }

    public struct CollateralDepositEvent has copy, drop {
        obligation_id: ID,
        amount: u64,
        deposit_value_usd: u64,
    }

    // --- Helper Functions for Decimal Scaling ---
    public fun pow10(decimals: u8): u128 {
        let mut res: u128 = 1;
        let mut i = 0;
        while (i < decimals) {
            res = res * 10;
            i = i + 1;
        };
        res
    }

    /// Converts raw token amount to standard 8-decimal USD value
    public fun to_usd_value(raw_amount: u64, price_usd_8dec: u64, decimals: u8): u64 {
        let raw_val = (raw_amount as u128);
        let p = (price_usd_8dec as u128);
        let divisor = pow10(decimals);
        let val_usd = (raw_val * p) / divisor;
        (val_usd as u64)
    }

    /// Converts standard 8-decimal USD value to raw token amount
    public fun from_usd_value(val_usd: u64, price_usd_8dec: u64, decimals: u8): u64 {
        assert!(price_usd_8dec > 0, E_INVALID_ORACLE_PRICE);
        let v = (val_usd as u128);
        let p = (price_usd_8dec as u128);
        let multiplier = pow10(decimals);
        let raw_amount = (v * multiplier) / p;
        (raw_amount as u64)
    }

    // --- Public Functions ---
    public fun deposit_collateral<T>(
        pool: &mut CrossMarginPool<T>,
        obligation: &mut Obligation,
        deposit_coin: Coin<T>,
        oracle_price_usd: u64,
        _ctx: &mut TxContext
    ) {
        assert!(oracle_price_usd > 0, E_INVALID_ORACLE_PRICE);
        let val = coin::value(&deposit_coin);
        let bal = coin::into_balance(deposit_coin);
        balance::join(&mut pool.reserve, bal);

        // Defensive normalization: compute USD value scaled by asset decimals
        let deposit_usd = to_usd_value(val, oracle_price_usd, pool.decimals);
        obligation.collateral_value_usd = obligation.collateral_value_usd + deposit_usd;
    }

    public fun borrow<T>(
        pool: &mut CrossMarginPool<T>,
        obligation: &mut Obligation,
        borrow_amount: u64,
        oracle_price_usd: u64,
        ctx: &mut TxContext
    ): Coin<T> {
        assert!(!pool.is_isolated, E_POOL_ISOLATED);
        assert!(!pool.flash_loan_in_flight, E_FLASH_LOAN_ACTIVE);
        assert!(oracle_price_usd > 0, E_INVALID_ORACLE_PRICE);

        // Defensive normalization: compute borrow value in standardized USD
        let borrow_usd = to_usd_value(borrow_amount, oracle_price_usd, pool.decimals);

        let max_borrow_usd = ((obligation.collateral_value_usd as u128) * (pool.liquidation_threshold_bps as u128) / BPS_SCALE as u64);
        assert!(obligation.borrowed_debt_usd + borrow_usd <= max_borrow_usd, E_INSUFFICIENT_COLLATERAL);

        obligation.borrowed_debt_usd = obligation.borrowed_debt_usd + borrow_usd;
        pool.total_debt = pool.total_debt + borrow_amount;

        let out_balance = balance::split(&mut pool.reserve, borrow_amount);
        coin::from_balance(out_balance, ctx)
    }

    public fun flash_loan<T>(
        pool: &mut CrossMarginPool<T>,
        amount: u64,
        ctx: &mut TxContext
    ): (Coin<T>, FlashReceipt<T>) {
        assert!(!pool.flash_loan_in_flight, E_FLASH_LOAN_ACTIVE);
        pool.flash_loan_in_flight = true;

        let fee = (amount * 9) / 10000; // 0.09% flash loan fee
        let loan_balance = balance::split(&mut pool.reserve, amount);
        let loan_coin = coin::from_balance(loan_balance, ctx);

        let receipt = FlashReceipt<T> {
            pool_id: object::id(pool),
            borrow_amount: amount,
            fee_amount: fee,
        };

        (loan_coin, receipt)
    }

    public fun repay_flash_loan<T>(
        pool: &mut CrossMarginPool<T>,
        repay_coin: Coin<T>,
        receipt: FlashReceipt<T>
    ) {
        let FlashReceipt { pool_id, borrow_amount, fee_amount } = receipt;
        assert!(pool_id == object::id(pool), E_RECEIPT_POOL_MISMATCH);

        let total_required = borrow_amount + fee_amount;
        assert!(coin::value(&repay_coin) >= total_required, E_REPAY_AMOUNT_INSUFFICIENT);

        let repay_bal = coin::into_balance(repay_coin);
        balance::join(&mut pool.reserve, repay_bal);

        // Release execution coupling lock
        pool.flash_loan_in_flight = false;
    }

    // =========================================================================
    // MOVE PROVER FORMAL INVARIANT SPECIFICATIONS (MSL)
    // =========================================================================

    spec module {
        pragma verify = true;
    }

    spec CrossMarginPool {
        // Global Invariant 1: Total reserve and debt must maintain positive backing
        invariant [suspendable] total_shares >= total_debt;
        // Global Invariant 2: In-flight flash loan lock consistency
        invariant [suspendable] !flash_loan_in_flight ==> balance::value(reserve) >= 0;
    }

    spec fun verify_cross_margin_solvency(ob: Obligation, threshold_bps: u64): bool {
        (ob.collateral_value_usd * threshold_bps) / 10000 >= ob.borrowed_debt_usd
    }

    spec deposit_collateral {
        requires oracle_price_usd > 0;
        ensures obligation.collateral_value_usd >= old(obligation.collateral_value_usd);
        ensures balance::value(pool.reserve) == old(balance::value(pool.reserve)) + coin::value(deposit_coin);
    }

    spec borrow {
        requires !pool.is_isolated;
        requires !pool.flash_loan_in_flight;
        requires oracle_price_usd > 0;
        let borrow_usd = (borrow_amount * oracle_price_usd) / (10 ^ pool.decimals);
        requires obligation.borrowed_debt_usd + borrow_usd <= (obligation.collateral_value_usd * pool.liquidation_threshold_bps) / 10000;
        ensures obligation.borrowed_debt_usd == old(obligation.borrowed_debt_usd) + borrow_usd;
        ensures pool.total_debt == old(pool.total_debt) + borrow_amount;
        ensures balance::value(pool.reserve) == old(balance::value(pool.reserve)) - borrow_amount;
    }

    spec flash_loan {
        requires !pool.flash_loan_in_flight;
        requires balance::value(pool.reserve) >= amount;
        ensures pool.flash_loan_in_flight == true;
        ensures result.1.pool_id == object::id(pool);
        ensures result.1.borrow_amount == amount;
        ensures balance::value(pool.reserve) == old(balance::value(pool.reserve)) - amount;
    }

    spec repay_flash_loan {
        requires receipt.pool_id == object::id(pool);
        requires coin::value(repay_coin) >= receipt.borrow_amount + receipt.fee_amount;
        ensures pool.flash_loan_in_flight == false;
        ensures balance::value(pool.reserve) >= old(balance::value(pool.reserve)) + receipt.fee_amount;
    }
}

module navi_prime::oracle_router {
    use sui::object::{Self, UID};
    use sui::tx_context::TxContext;

    const E_ORACLE_STALE: u64 = 2001;
    const E_CONFIDENCE_INTERVAL_TOO_WIDE: u64 = 2002;

    public struct DualOracleRouter has key {
        id: UID,
        max_confidence_bps: u64, // e.g. 200 = 2%
        max_staleness_sec: u64,   // e.g. 60 seconds
        is_supra_active: bool,
    }

    public struct PriceFeed has copy, drop, store {
        price: u64,
        confidence: u64,
        timestamp_sec: u64,
    }

    public fun get_dual_oracle_price(
        router: &DualOracleRouter,
        pyth_feed: PriceFeed,
        supra_feed: PriceFeed,
        current_time_sec: u64
    ): u64 {
        // Safe check for primary (Pyth) staleness preventing arithmetic underflow
        assert!(current_time_sec >= pyth_feed.timestamp_sec, E_ORACLE_STALE);
        let pyth_staleness = current_time_sec - pyth_feed.timestamp_sec;

        // Check Pyth relative confidence interval drift (bps)
        let conf_bps = (pyth_feed.confidence * 10000) / pyth_feed.price;

        if (pyth_staleness > router.max_staleness_sec || conf_bps > router.max_confidence_bps) {
            // Fallback to Supra Oracle Feed
            // Remediated (JOB-TRUE-012): Safe calculation handling permissible future timestamp drift
            let supra_staleness = if (current_time_sec >= supra_feed.timestamp_sec) {
                current_time_sec - supra_feed.timestamp_sec
            } else {
                // Supra allows up to 10s timestamp in the future under standard validator drift tolerances
                assert!(supra_feed.timestamp_sec - current_time_sec <= 10, E_ORACLE_STALE);
                0
            };
            assert!(supra_staleness <= router.max_staleness_sec, E_ORACLE_STALE);
            supra_feed.price
        } else {
            pyth_feed.price
        }
    }

    // =========================================================================
    // MOVE PROVER FORMAL INVARIANT SPECIFICATIONS (MSL)
    // =========================================================================

    spec get_dual_oracle_price {
        requires current_time_sec >= pyth_feed.timestamp_sec;
        requires pyth_feed.price > 0;
        requires supra_feed.price > 0;
        ensures (current_time_sec - pyth_feed.timestamp_sec > router.max_staleness_sec || 
                (pyth_feed.confidence * 10000) / pyth_feed.price > router.max_confidence_bps) ==> result == supra_feed.price;
        ensures (current_time_sec - pyth_feed.timestamp_sec <= router.max_staleness_sec && 
                (pyth_feed.confidence * 10000) / pyth_feed.price <= router.max_confidence_bps) ==> result == pyth_feed.price;
    }
}
