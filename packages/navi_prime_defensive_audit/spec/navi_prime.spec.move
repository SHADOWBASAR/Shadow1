// Copyright (c) Project SHADOW Defensive AI Swarm
// Strategic Protocol Defensive Audit Package: NAVI Prime
// Move Prover (MSL) formal specifications.
//
// These spec blocks were moved verbatim from sources/navi_prime.move into
// this prover-only file: the standard move build used by
// `movy analysis export-repo-info` (wtdcode v1.65.2-fuzz move-compiler)
// does not parse `spec` blocks in sources/, so keeping them inline broke
// every compile of this package (error E01002 "Unexpected 'spec'").
// The `spec/` directory is not part of the move package build layout
// (sources/, tests/, scripts/, examples/), so this file is invisible to
// the build while remaining the canonical prover input (sui-prover, VM2).

module navi_prime::cross_margin_pool {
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
