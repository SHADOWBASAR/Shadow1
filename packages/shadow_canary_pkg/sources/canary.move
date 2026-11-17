module shadow_canary_pkg::canary {
    use sui::tx_context::{Self, TxContext};
    use sui::transfer;
    use sui::object::{Self, UID};
    use sui::coin::{Self, Coin};
    use sui::balance::{Self, Balance};

    const CURRENT_VERSION: u64 = 1;
    const E_NOT_ADMIN: u64 = 1001;
    const E_WRONG_VERSION: u64 = 1002;
    const E_INSUFFICIENT_FUNDS: u64 = 1003;

    public struct AdminCap has key, store {
        id: UID,
    }

    public struct VaultPool<phantom T> has key {
        id: UID,
        admin: address,
        version: u64,
        reserves: Balance<T>,
    }

    public fun create_pool<T>(ctx: &mut TxContext) {
        let admin_cap = AdminCap {
            id: object::new(ctx),
        };
        transfer::transfer(admin_cap, tx_context::sender(ctx));

        let pool = VaultPool<T> {
            id: object::new(ctx),
            admin: tx_context::sender(ctx),
            version: CURRENT_VERSION,
            reserves: balance::zero<T>(),
        };
        transfer::share_object(pool);
    }

    public fun deposit<T>(pool: &mut VaultPool<T>, coin: Coin<T>) {
        assert!(pool.version == CURRENT_VERSION, E_WRONG_VERSION);
        let balance = coin::into_balance(coin);
        balance::join(&mut pool.reserves, balance);
    }

    public fun admin_withdraw<T>(_cap: &AdminCap, pool: &mut VaultPool<T>, amount: u64, ctx: &mut TxContext) {
        assert!(tx_context::sender(ctx) == pool.admin, E_NOT_ADMIN);
        assert!(pool.version == CURRENT_VERSION, E_WRONG_VERSION);
        assert!(balance::value(&pool.reserves) >= amount, E_INSUFFICIENT_FUNDS);
        let split_bal = balance::split(&mut pool.reserves, amount);
        let coin = coin::from_balance(split_bal, ctx);
        transfer::public_transfer(coin, tx_context::sender(ctx));
    }

    public fun emergency_upgrade<T>(_cap: &AdminCap, pool: &mut VaultPool<T>, new_version: u64, ctx: &mut TxContext) {
        assert!(tx_context::sender(ctx) == pool.admin, E_NOT_ADMIN);
        pool.version = new_version;
    }
}
