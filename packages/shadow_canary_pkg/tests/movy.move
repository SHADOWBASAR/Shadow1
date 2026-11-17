#[test_only]
module shadow_canary_pkg::canary_tests {
    use sui::test_scenario::{Self as ts};
    use sui::sui::SUI;
    use shadow_canary_pkg::canary::{Self, VaultPool, AdminCap};

    #[test]
    public fun movy_init(
        deployer: address,
        _attacker: address
    ) {
        let mut scenario = ts::begin(deployer);
        {
            ts::next_tx(&mut scenario, deployer);
            canary::create_pool<SUI>(ts::ctx(&mut scenario));
        };
        ts::end(scenario);
    }

    #[test]
    public fun test_canary_smoke() {
        assert!(1 + 1 == 2, 0);
    }

    #[test]
    public fun test_pool_interaction(pool: &mut VaultPool<SUI>, cap: &AdminCap) {
        let _ = pool;
        let _ = cap;
    }
}
