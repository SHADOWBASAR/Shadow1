// packages/suilend_defensive_audit/sources/multi_token_flash_swap.move
// CALIBRATION BENCHMARK ONLY (CALIBRATION_ONLY)
module suilend::multi_token_flash_swap {
    use sui::object::{Self, UID, ID};
    use sui::tx_context::{Self, TxContext};
    use sui::balance::{Self, Balance};
    use sui::coin::{Self, Coin};
    use sui::transfer;
    use sui::sui::SUI;

    const E_TRIANGULAR_DEFICIT: u64 = 5003;

    public struct TriPool<phantom X, phantom Y> has key, store {
        id: UID,
        reserve_x: Balance<X>,
        reserve_y: Balance<Y>,
        last_oracle_price: u64,
        last_update_ms: u64,
    }

    public struct FlashSwapReceipt<phantom X> {
        pool_id: ID,
        borrowed_x: u64,
    }

    fun init(ctx: &mut TxContext) {
        let pool = new_pool<SUI, SUI>(ctx);
        transfer::public_share_object(pool);
    }

    public fun new_pool<X, Y>(ctx: &mut TxContext): TriPool<X, Y> {
        TriPool {
            id: object::new(ctx),
            reserve_x: balance::zero<X>(),
            reserve_y: balance::zero<Y>(),
            last_oracle_price: 1000000,
            last_update_ms: 0,
        }
    }

    public fun init_shared_tripool<X, Y>(ctx: &mut TxContext) {
        let pool = new_pool<X, Y>(ctx);
        transfer::public_share_object(pool);
    }

    public fun deposit_pool_x<X, Y>(pool: &mut TriPool<X, Y>, coin_x: Coin<X>) {
        balance::join(&mut pool.reserve_x, coin::into_balance(coin_x));
    }

    public fun borrow_flash<X, Y>(
        pool: &mut TriPool<X, Y>,
        amount_x: u64,
        ctx: &mut TxContext
    ): (Coin<X>, FlashSwapReceipt<X>) {
        let x_out = balance::split(&mut pool.reserve_x, amount_x);
        let receipt = FlashSwapReceipt<X> {
            pool_id: object::id(pool),
            borrowed_x: amount_x,
        };
        (coin::from_balance(x_out, ctx), receipt)
    }

    // Spot-Reserve calculation vulnerable to transient flash-swap manipulation
    public fun evaluate_pool_value_vulnerable<X, Y>(pool: &TriPool<X, Y>): u64 {
        let rx = balance::value(&pool.reserve_x);
        let ry = balance::value(&pool.reserve_y);
        if (rx == 0) { return 0 };
        (ry * 1000000) / rx
    }

    public fun complete_flash_swap<X, Y>(
        pool: &mut TriPool<X, Y>,
        repay_coin: Coin<X>,
        receipt: FlashSwapReceipt<X>
    ) {
        let FlashSwapReceipt { pool_id, borrowed_x } = receipt;
        assert!(pool_id == object::id(pool), E_TRIANGULAR_DEFICIT);
        assert!(coin::value(&repay_coin) >= borrowed_x, E_TRIANGULAR_DEFICIT);
        balance::join(&mut pool.reserve_x, coin::into_balance(repay_coin));
    }
}
