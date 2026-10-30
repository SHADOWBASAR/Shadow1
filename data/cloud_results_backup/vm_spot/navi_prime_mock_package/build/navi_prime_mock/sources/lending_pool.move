module navi_prime::lending_pool {
    use sui::object::{Self, UID};
    use sui::tx_context::TxContext;

    const MAX_ORACLE_LAG_MS: u64 = 15000;
    const MIN_LIQUIDATION_DUST_MIST: u64 = 100000;

    public struct FlashLoanReceipt {
        pool_id: address,
        amount: u64,
        fee: u64,
    }

    public struct PoolState has key, store {
        id: UID,
        reserve_mist: u64,
        total_debt_mist: u64,
        fee_bps: u64,
    }

    public fun new_pool(reserve_mist: u64, fee_bps: u64, ctx: &mut TxContext): PoolState {
        PoolState {
            id: object::new(ctx),
            reserve_mist,
            total_debt_mist: 0,
            fee_bps,
        }
    }

    public fun pool_address(pool: &PoolState): address {
        object::uid_to_address(&pool.id)
    }

    #[ext(pure)]
    public fun reserve_mist(pool: &PoolState): u64 {
        pool.reserve_mist
    }

    #[ext(pure)]
    public fun receipt_amount(receipt: &FlashLoanReceipt): u64 {
        receipt.amount
    }

    #[ext(pure)]
    public fun receipt_fee(receipt: &FlashLoanReceipt): u64 {
        receipt.fee
    }

    #[ext(pure)]
    public fun receipt_pool_id(receipt: &FlashLoanReceipt): address {
        receipt.pool_id
    }

    /// Defective bitmask check patterned after Cetus integer_mate::math_u256::checked_shlw
    public entry fun checked_shlw(n: u256): (u256, bool) {
        let mask = 0xffffffffffffffff << 192;
        if (n > mask) {
            (0, true)
        } else {
            ((n << 64), false)
        }
    }

    /// Remediated bitmask check verified by Sui Prover & Z3
    public entry fun checked_shlw_safe(n: u256): (u256, bool) {
        if ((n >> 192) != 0) {
            (0, true)
        } else {
            ((n << 64), false)
        }
    }

    /// Repay obligation with dust threshold verification
    public entry fun repay_with_oracle_check(
        clock_ms: u64,
        publish_ms: u64,
        pre_debt_mist: u64,
        repay_mist: u64
    ): u64 {
        assert!(clock_ms >= publish_ms, 1001);
        assert!(clock_ms - publish_ms <= MAX_ORACLE_LAG_MS, 1002);
        assert!(pre_debt_mist >= repay_mist, 1003);
        let post_debt = pre_debt_mist - repay_mist;
        assert!(post_debt == 0 || post_debt >= MIN_LIQUIDATION_DUST_MIST, 1004);
        post_debt
    }

    /// Flash loan borrow producing hot-potato FlashLoanReceipt
    public fun borrow_flash_loan(pool: &mut PoolState, amount: u64): FlashLoanReceipt {
        assert!(pool.reserve_mist >= amount, 2000);
        pool.reserve_mist = pool.reserve_mist - amount;
        let fee = (amount * pool.fee_bps) / 10000;
        FlashLoanReceipt {
            pool_id: pool_address(pool),
            amount,
            fee,
        }
    }

    /// Hot-potato flash loan repayment enforcing pool_id provenance
    public fun repay_flash_loan(pool: &mut PoolState, receipt: FlashLoanReceipt, payment_mist: u64) {
        let FlashLoanReceipt { pool_id, amount, fee } = receipt;
        assert!(pool_id == pool_address(pool), 2001);
        assert!(payment_mist >= amount + fee, 2002);
        pool.reserve_mist = pool.reserve_mist + payment_mist;
    }

    #[test_only]
    public fun create_test_receipt(pool_id: address, amount: u64, fee: u64): FlashLoanReceipt {
        FlashLoanReceipt { pool_id, amount, fee }
    }

    #[test_only]
    public fun destroy_for_testing(pool: PoolState) {
        let PoolState { id, reserve_mist: _, total_debt_mist: _, fee_bps: _ } = pool;
        object::delete(id);
    }
}