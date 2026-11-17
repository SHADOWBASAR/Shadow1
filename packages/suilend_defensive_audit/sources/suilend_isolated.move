// Copyright (c) Project SHADOW Defensive AI Swarm
// Strategic Protocol Defensive Audit Package: Suilend Lending & Isolated Markets
// Formal Move Specification Language (MSL) & Defensive Implementations
// Targeting Patterns:
// - DOM-SUILEND-ISOLATED-048 (Isolation Mode Solvency Invariants in Multi-Asset PTBs & Bitmask Overwrite)
// - DOM-SUILEND-CTOKEN-REDEMPTION-030 (cToken Redemption Conservation & Zero-Liquidity Collapse)

module suilend::isolated_markets {
    use sui::object::{Self, UID, ID};
    use sui::tx_context::{Self, TxContext};
    use sui::balance::{Self, Balance};
    use sui::transfer;
    use sui::sui::SUI;

    // --- Error Codes ---
    const E_ISOLATED_ASSET_VIOLATION: u64 = 2001;
    const E_ISOLATED_BORROW_CAP_EXCEEDED: u64 = 2002;
    const E_MULTI_COLLATERAL_IN_ISOLATION: u64 = 2003;
    const E_HEALTH_FACTOR_UNHEALTHY: u64 = 2004;
    const E_ZERO_CTOKEN_SUPPLY: u64 = 2005;
    const E_INSUFFICIENT_INITIAL_DEPOSIT: u64 = 2006;
    const E_ROUNDING_EXTRACTION_DETECTED: u64 = 2007;

    const BPS_SCALE: u128 = 10000;
    const MIN_DEAD_SHARES: u64 = 1000;
    const MIN_INITIAL_DEPOSIT: u64 = 10_000_000; // 0.01 SUI / MIST

    // Bitmask constants for ReserveConfig bitfield
    // Bit 0..39: Borrow Cap (40 bits)
    // Bit 40: is_isolated (1 bit)
    // Bit 41: is_borrowable (1 bit)
    // Bit 42..63: Tier / Risk flags (22 bits)
    const CAP_MASK_40_BITS: u64 = 0x000000FFFFFFFFFF;
    const ISOLATED_FLAG_BIT_40: u64 = 0x0000010000000000;

    // --- Struct Definitions ---

    /// Vulnerable bit-packed configuration struct
    public struct VulnerableReserveConfig has key, store {
        id: UID,
        // Upper bits contain flags, lower 40 bits contain borrow cap
        flags_and_cap: u64,
        liquidation_threshold_bps: u64,
    }

    /// Hardened configuration struct with explicit security partitioning
    public struct HardenedReserveConfig has key, store {
        id: UID,
        borrow_cap_usd: u64,
        is_isolated: bool,
        is_borrowable: bool,
        liquidation_threshold_bps: u64,
    }

    /// Lending Reserve representing a single asset pool
    public struct Reserve<phantom T> has key, store {
        id: UID,
        reserve_balance: Balance<T>,
        total_ctoken_supply: u64,
        initial_exchange_rate_scaled: u64,
        is_isolated: bool,
        isolated_borrow_cap_usd: u64,
        liquidation_threshold_bps: u64,
    }

    /// Obligation tracking collateral and debts for a borrower
    public struct Obligation has key, store {
        id: UID,
        owner: address,
        has_isolated_collateral: bool,
        isolated_reserve_id: ID,
        total_collateral_usd: u64,
        total_borrowed_usd: u64,
        collateral_count: u64,
        isolated_borrow_cap_usd: u64,
    }

    // --- Module Initializer & Public Shared-Object Constructors (§22.1) ---

    fun init(ctx: &mut TxContext) {
        let reserve = Reserve<SUI> {
            id: object::new(ctx),
            reserve_balance: balance::zero<SUI>(),
            total_ctoken_supply: 0,
            initial_exchange_rate_scaled: 10000,
            is_isolated: true,
            isolated_borrow_cap_usd: 1_000_000,
            liquidation_threshold_bps: 8000,
        };
        let reserve_id = object::id(&reserve);
        transfer::public_share_object(reserve);

        let obligation = Obligation {
            id: object::new(ctx),
            owner: tx_context::sender(ctx),
            has_isolated_collateral: false,
            isolated_reserve_id: reserve_id,
            total_collateral_usd: 100_000,
            total_borrowed_usd: 0,
            collateral_count: 0,
            isolated_borrow_cap_usd: 1_000_000,
        };
        transfer::public_share_object(obligation);

        let v_cfg = VulnerableReserveConfig {
            id: object::new(ctx),
            flags_and_cap: ISOLATED_FLAG_BIT_40 | 500_000,
            liquidation_threshold_bps: 8000,
        };
        transfer::public_share_object(v_cfg);

        let h_cfg = HardenedReserveConfig {
            id: object::new(ctx),
            borrow_cap_usd: 500_000,
            is_isolated: true,
            is_borrowable: true,
            liquidation_threshold_bps: 8000,
        };
        transfer::public_share_object(h_cfg);
    }

    public fun new_reserve<T>(
        is_isolated: bool,
        isolated_borrow_cap_usd: u64,
        liquidation_threshold_bps: u64,
        ctx: &mut TxContext
    ): Reserve<T> {
        Reserve<T> {
            id: object::new(ctx),
            reserve_balance: balance::zero<T>(),
            total_ctoken_supply: 0,
            initial_exchange_rate_scaled: 10000,
            is_isolated,
            isolated_borrow_cap_usd,
            liquidation_threshold_bps,
        }
    }

    public fun new_obligation(
        total_collateral_usd: u64,
        isolated_borrow_cap_usd: u64,
        ctx: &mut TxContext
    ): Obligation {
        let obligation_uid = object::new(ctx);
        let default_id = object::uid_to_inner(&obligation_uid);
        Obligation {
            id: obligation_uid,
            owner: tx_context::sender(ctx),
            has_isolated_collateral: false,
            isolated_reserve_id: default_id,
            total_collateral_usd,
            total_borrowed_usd: 0,
            collateral_count: 0,
            isolated_borrow_cap_usd,
        }
    }

    public fun new_vulnerable_config(
        flags_and_cap: u64,
        liquidation_threshold_bps: u64,
        ctx: &mut TxContext
    ): VulnerableReserveConfig {
        VulnerableReserveConfig {
            id: object::new(ctx),
            flags_and_cap,
            liquidation_threshold_bps,
        }
    }

    public fun new_hardened_config(
        borrow_cap_usd: u64,
        is_isolated: bool,
        is_borrowable: bool,
        liquidation_threshold_bps: u64,
        ctx: &mut TxContext
    ): HardenedReserveConfig {
        HardenedReserveConfig {
            id: object::new(ctx),
            borrow_cap_usd,
            is_isolated,
            is_borrowable,
            liquidation_threshold_bps,
        }
    }

    public fun init_shared_reserve_and_obligation<T>(
        is_isolated: bool,
        isolated_borrow_cap_usd: u64,
        liquidation_threshold_bps: u64,
        ctx: &mut TxContext
    ) {
        let reserve = new_reserve<T>(is_isolated, isolated_borrow_cap_usd, liquidation_threshold_bps, ctx);
        let obligation = new_obligation(100_000, isolated_borrow_cap_usd, ctx);
        transfer::public_share_object(reserve);
        transfer::public_share_object(obligation);
    }

    public fun flags_and_cap(config: &VulnerableReserveConfig): u64 {
        config.flags_and_cap
    }

    public fun total_borrowed_usd(obligation: &Obligation): u64 {
        obligation.total_borrowed_usd
    }

    public fun isolated_borrow_cap_usd(obligation: &Obligation): u64 {
        obligation.isolated_borrow_cap_usd
    }

    public fun has_isolated_collateral(obligation: &Obligation): bool {
        obligation.has_isolated_collateral
    }

    // --- Vulnerable Implementations (Demonstrating Flaws) ---

    /// VULNERABLE: Updating borrow cap accidentally clears bit 40 (is_isolated)
    public fun vulnerable_update_reserve_limit(config: &mut VulnerableReserveConfig, new_limit: u64) {
        let upper_flags = (config.flags_and_cap >> 41) << 41;
        let masked_limit = new_limit & CAP_MASK_40_BITS;
        // DEFECT: Bit 40 is omitted and unconditionally overwritten to 0!
        config.flags_and_cap = upper_flags | masked_limit;
    }

    /// VULNERABLE: Naive aggregate Health Factor allows Multi-Asset PTBs to bypass isolation caps
    public fun vulnerable_borrow(
        obligation: &mut Obligation,
        borrow_amount_usd: u64,
        effective_borrow_power_usd: u64
    ) {
        // DEFECT: Only checks aggregate borrow power without checking isolation ceiling
        assert!(effective_borrow_power_usd >= obligation.total_borrowed_usd + borrow_amount_usd, E_HEALTH_FACTOR_UNHEALTHY);
        obligation.total_borrowed_usd = obligation.total_borrowed_usd + borrow_amount_usd;
    }

    /// VULNERABLE: First depositor inflation attack due to lack of dead shares
    public fun vulnerable_mint_ctokens<T>(
        reserve: &mut Reserve<T>,
        deposit_amount: u64
    ): u64 {
        let current_liquidity = balance::value(&reserve.reserve_balance);
        let minted = if (reserve.total_ctoken_supply == 0) {
            deposit_amount
        } else {
            // Integer division truncates towards zero, diluting small depositors
            (deposit_amount * reserve.total_ctoken_supply) / current_liquidity
        };
        reserve.total_ctoken_supply = reserve.total_ctoken_supply + minted;
        minted
    }

    // --- Hardened Defensive Implementations ---

    /// SAFE: Preserves all flags including bit 40 (is_isolated)
    public fun safe_update_reserve_limit(config: &mut VulnerableReserveConfig, new_limit: u64) {
        let isolated_bit = config.flags_and_cap & ISOLATED_FLAG_BIT_40;
        let upper_flags = (config.flags_and_cap >> 41) << 41;
        let masked_limit = new_limit & CAP_MASK_40_BITS;
        config.flags_and_cap = upper_flags | isolated_bit | masked_limit;
    }

    /// SAFE: Refactored struct update with immutable security flags
    public fun safe_update_hardened_limit(config: &mut HardenedReserveConfig, new_limit_usd: u64) {
        config.borrow_cap_usd = new_limit_usd;
        // is_isolated is unaffected and remains strictly typed as a boolean
    }

    /// SAFE: Multi-Asset PTB Isolation Enforcement
    public fun safe_deposit_collateral<T>(
        obligation: &mut Obligation,
        reserve: &Reserve<T>,
        collateral_value_usd: u64
    ) {
        if (reserve.is_isolated) {
            // Invariant: Isolated asset CANNOT coexist with any other collateral
            assert!(obligation.collateral_count == 0, E_MULTI_COLLATERAL_IN_ISOLATION);
            obligation.has_isolated_collateral = true;
            obligation.isolated_reserve_id = object::id(reserve);
            obligation.isolated_borrow_cap_usd = reserve.isolated_borrow_cap_usd;
        } else {
            // Non-isolated asset CANNOT be deposited into an obligation with isolated collateral
            assert!(!obligation.has_isolated_collateral, E_ISOLATED_ASSET_VIOLATION);
        };

        obligation.total_collateral_usd = obligation.total_collateral_usd + collateral_value_usd;
        obligation.collateral_count = obligation.collateral_count + 1;
    }

    /// SAFE: Borrow verification with strict isolation ceiling check
    public fun safe_borrow(
        obligation: &mut Obligation,
        borrow_amount_usd: u64,
        effective_borrow_power_usd: u64
    ) {
        let new_total_debt = obligation.total_borrowed_usd + borrow_amount_usd;

        // Invariant: If obligation has isolated collateral, total debt MUST NOT exceed isolated cap
        if (obligation.has_isolated_collateral) {
            assert!(new_total_debt <= obligation.isolated_borrow_cap_usd, E_ISOLATED_BORROW_CAP_EXCEEDED);
        };

        // Standard Health Factor Solvency check
        assert!(effective_borrow_power_usd >= new_total_debt, E_HEALTH_FACTOR_UNHEALTHY);
        obligation.total_borrowed_usd = new_total_debt;
    }

    /// SAFE: cToken minting with permanent dead shares and minimum deposit guard
    public fun safe_mint_ctokens<T>(
        reserve: &mut Reserve<T>,
        deposit_amount: u64,
        _ctx: &mut TxContext
    ): u64 {
        let current_liquidity = balance::value(&reserve.reserve_balance);

        let minted = if (reserve.total_ctoken_supply == 0) {
            assert!(deposit_amount >= MIN_INITIAL_DEPOSIT, E_INSUFFICIENT_INITIAL_DEPOSIT);
            // Burn permanent dead shares
            reserve.total_ctoken_supply = MIN_DEAD_SHARES;
            deposit_amount - MIN_DEAD_SHARES
        } else {
            // Floor division for user mints: favors reserve
            (deposit_amount * reserve.total_ctoken_supply) / current_liquidity
        };

        reserve.total_ctoken_supply = reserve.total_ctoken_supply + minted;
        minted
    }

    /// SAFE: cToken redemption with strict floor division against user
    public fun safe_redeem_ctokens<T>(
        reserve: &mut Reserve<T>,
        ctokens_to_burn: u64
    ): u64 {
        assert!(reserve.total_ctoken_supply > 0, E_ZERO_CTOKEN_SUPPLY);
        let current_liquidity = balance::value(&reserve.reserve_balance);

        // Floor division: guarantees user never extracts more than their proportional share
        let underlying_out = (ctokens_to_burn * current_liquidity) / reserve.total_ctoken_supply;
        
        reserve.total_ctoken_supply = reserve.total_ctoken_supply - ctokens_to_burn;
        underlying_out
    }
}
