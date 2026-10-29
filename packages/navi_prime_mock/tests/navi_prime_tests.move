#[test_only]
module navi_prime::lending_pool_tests {
    use sui::test_scenario;
    use navi_prime::lending_pool::{Self, checked_shlw, checked_shlw_safe, repay_with_oracle_check};

    #[test]
    fun test_cetus_checked_shlw_safe_overflow_detection() {
        // Number with bit 193 set (overflows 256 bits when shifted left by 64)
        let n = 1u256 << 193;
        let (val_safe, overflow_safe) = checked_shlw_safe(n);
        assert!(overflow_safe == true, 1);
        assert!(val_safe == 0, 2);
    }

    #[test]
    fun test_cetus_checked_shlw_safe_no_overflow() {
        let n = 1u256 << 100;
        let (val_safe, overflow_safe) = checked_shlw_safe(n);
        assert!(overflow_safe == false, 3);
        assert!(val_safe == (1u256 << 164), 4);
    }

    #[test]
    fun test_repay_valid_full() {
        // pre_debt = 200_000, repay = 200_000 -> post_debt = 0 (valid)
        let post_debt = repay_with_oracle_check(10000, 5000, 200000, 200000);
        assert!(post_debt == 0, 5);
    }

    #[test]
    fun test_repay_valid_above_dust() {
        // pre_debt = 500_000, repay = 200_000 -> post_debt = 300_000 >= 100_000 (valid)
        let post_debt = repay_with_oracle_check(10000, 5000, 500000, 200000);
        assert!(post_debt == 300000, 6);
    }

    #[test]
    #[expected_failure(abort_code = 1002, location = navi_prime::lending_pool)]
    fun test_repay_oracle_stale_aborts() {
        // clock_ms - publish_ms = 20_000 > 15_000 (MAX_ORACLE_LAG_MS)
        repay_with_oracle_check(30000, 5000, 200000, 200000);
    }

    #[test]
    #[expected_failure(abort_code = 1004, location = navi_prime::lending_pool)]
    fun test_repay_dust_residual_aborts() {
        // pre_debt = 100_050, repay = 100_000 -> post_debt = 50 MIST (< 100_000 dust threshold)
        repay_with_oracle_check(10000, 5000, 100050, 100000);
    }
}
