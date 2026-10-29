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

    // --- Core State Objects ---
    public struct CrossMarginPool<phantom T> has key {
        id: UID,
        reserve: Balance<T>,
        total_debt: u64,
        total_shares: u64,
        is_isolated: bool,
        liquidation_threshold_bps: u64, // e.g. 8500 = 85%
    }

    public struct Obligation has key, store {
        id: UID,
        owner: address,
        collateral_amount: u64,
        borrowed_debt: u64,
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
        health_factor_post: u64,
    }

    // --- Public Functions ---
    public fun deposit_collateral<T>(
        pool: &mut CrossMarginPool<T>,
        obligation: &mut Obligation,
        deposit_coin: Coin<T>,
        _ctx: &mut TxContext
    ) {
        let val = coin::value(&deposit_coin);
        let bal = coin::into_balance(deposit_coin);
        balance::join(&mut pool.reserve, bal);
        obligation.collateral_amount = obligation.collateral_amount + val;
    }

    public fun borrow<T>(
        pool: &mut CrossMarginPool<T>,
        obligation: &mut Obligation,
        borrow_amount: u64,
        ctx: &mut TxContext
    ): Coin<T> {
        assert!(!pool.is_isolated, E_POOL_ISOLATED);
        let max_borrow = (obligation.collateral_amount * pool.liquidation_threshold_bps) / 10000;
        assert!(obligation.borrowed_debt + borrow_amount <= max_borrow, E_INSUFFICIENT_COLLATERAL);

        obligation.borrowed_debt = obligation.borrowed_debt + borrow_amount;
        pool.total_debt = pool.total_debt + borrow_amount;

        let out_balance = balance::split(&mut pool.reserve, borrow_amount);
        coin::from_balance(out_balance, ctx)
    }

    public fun flash_loan<T>(
        pool: &mut CrossMarginPool<T>,
        amount: u64,
        ctx: &mut TxContext
    ): (Coin<T>, FlashReceipt<T>) {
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
    }

    // =========================================================================
    // MOVE PROVER FORMAL INVARIANT SPECIFICATIONS
    // =========================================================================

    spec module {
        pragma verify = true;
    }

    spec CrossMarginPool {
        // Global Invariant: Total reserve and debt must maintain positive backing
        invariant [suspendable] total_shares >= total_debt;
    }

    spec fun verify_cross_margin_solvency<T>(pool: CrossMarginPool<T>, ob: Obligation): bool {
        (ob.collateral_amount * pool.liquidation_threshold_bps) / 10000 >= ob.borrowed_debt
    }

    spec borrow {
        requires !pool.is_isolated;
        requires obligation.borrowed_debt + borrow_amount <= (obligation.collateral_amount * pool.liquidation_threshold_bps) / 10000;
        ensures obligation.borrowed_debt == old(obligation.borrowed_debt) + borrow_amount;
        ensures pool.total_debt == old(pool.total_debt) + borrow_amount;
    }

    spec repay_flash_loan {
        requires receipt.pool_id == object::id(pool);
        requires coin::value(repay_coin) >= receipt.borrow_amount + receipt.fee_amount;
        ensures balance::value(pool.reserve) >= old(balance::value(pool.reserve)) + receipt.fee_amount;
    }
}

module navi_prime::oracle_router {
    use sui::object::{Self, UID};
    use sui::tx_context::{TxContext};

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
        // Check primary (Pyth) staleness
        assert!(current_time_sec >= pyth_feed.timestamp_sec, E_ORACLE_STALE);
        let pyth_staleness = current_time_sec - pyth_feed.timestamp_sec;

        // Check Pyth relative confidence interval drift (bps)
        let conf_bps = (pyth_feed.confidence * 10000) / pyth_feed.price;

        if (pyth_staleness > router.max_staleness_sec || conf_bps > router.max_confidence_bps) {
            // Fallback to Supra Oracle Feed
            assert!(current_time_sec - supra_feed.timestamp_sec <= router.max_staleness_sec, E_ORACLE_STALE);
            supra_feed.price
        } else {
            pyth_feed.price
        }
    }

    // =========================================================================
    // MOVE PROVER FORMAL INVARIANT SPECIFICATIONS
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
