#[test_only]
module suilend::movy_isolated_markets;

use sui::test_scenario::{Self as ts};
use sui::object::{Self, ID};
use sui::bag;
use sui::sui::SUI;
use suilend::isolated_markets::{Self, VulnerableReserveConfig, Obligation};
use suilend::multi_token_flash_swap;
use movy::context::{Self, MovyContext};
use movy::oracle::crash_because;

#[test]
public fun movy_init(
    deployer: address,
    _attacker: address
) {
    let mut scenario = ts::begin(deployer);
    {
        ts::next_tx(&mut scenario, deployer);
        isolated_markets::init_shared_reserve_and_obligation<SUI>(true, 1_000_000, 8000, ts::ctx(&mut scenario));
        multi_token_flash_swap::init_shared_tripool<SUI, SUI>(ts::ctx(&mut scenario));
    };
    ts::end(scenario);
}

#[test]
public fun movy_pre_vulnerable_update_reserve_limit(
    movy: &mut MovyContext,
    config: &mut VulnerableReserveConfig,
    _new_limit: u64
) {
    let cfg_id: ID = object::id(config);
    let flags_before = isolated_markets::flags_and_cap(config);
    let state = context::borrow_mut_state(movy);
    if (!bag::contains(state, cfg_id)) {
        bag::add(state, cfg_id, flags_before);
    };
}

#[test]
public fun movy_post_vulnerable_update_reserve_limit(
    movy: &mut MovyContext,
    config: &mut VulnerableReserveConfig,
    _new_limit: u64
) {
    let cfg_id: ID = object::id(config);
    let state = context::borrow_state(movy);
    if (bag::contains(state, cfg_id)) {
        let flags_before = *bag::borrow<ID, u64>(state, cfg_id);
        let flags_after = isolated_markets::flags_and_cap(config);
        let iso_bit: u64 = 0x0000010000000000;
        if ((flags_before & iso_bit) != 0 && (flags_after & iso_bit) == 0) {
            crash_because(b"DOM-SUILEND-ISOLATED-048: Bit 40 (is_isolated) cleared during limit update".to_string());
        };
    };
}

#[test]
public fun movy_pre_vulnerable_borrow(
    movy: &mut MovyContext,
    obligation: &mut Obligation,
    _borrow_amount_usd: u64,
    _effective_borrow_power_usd: u64
) {
    let ob_id: ID = object::id(obligation);
    let debt_before = isolated_markets::total_borrowed_usd(obligation);
    let state = context::borrow_mut_state(movy);
    if (!bag::contains(state, ob_id)) {
        bag::add(state, ob_id, debt_before);
    };
}

#[test]
public fun movy_post_vulnerable_borrow(
    _movy: &mut MovyContext,
    obligation: &mut Obligation,
    _borrow_amount_usd: u64,
    _effective_borrow_power_usd: u64
) {
    if (isolated_markets::has_isolated_collateral(obligation) &&
        isolated_markets::total_borrowed_usd(obligation) > isolated_markets::isolated_borrow_cap_usd(obligation)) {
        crash_because(b"DOM-SUILEND-ISOLATED-048: Isolated borrow cap bypassed".to_string());
    };
}

