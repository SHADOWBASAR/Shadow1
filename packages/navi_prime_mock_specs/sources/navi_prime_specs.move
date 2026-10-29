module navi_prime_mock_specs::lending_pool_specs;

use navi_prime::lending_pool::{Self, PoolState, FlashLoanReceipt};

#[mode(spec), ext(spec_only)]
use prover::prover::{requires, ensures, implies};

/// a) 'checked_shlw_safe':
/// Beweist mathematisch mit Z3, dass bei Nicht-Ueberlauf (n >> 192 == 0) der Rueckgabewert (n << 64, false) ist.
#[mode(spec), ext(spec(prove, target = navi_prime::lending_pool::checked_shlw_safe))]
fun checked_shlw_safe_spec(n: u256): (u256, bool) {
    requires((n >> 192) == 0);
    let (res, overflow) = lending_pool::checked_shlw_safe(n);
    ensures(!overflow);
    ensures(res == (n << 64));
    (res, overflow)
}

/// b) 'checked_shlw' (die anfaellige Implementierung):
/// Spezifiziert die Invariante einer sicheren Shift-Operation: Wenn kein Ueberlauf gemeldet wird (!overflow),
/// darf kein Bit-Abschneiden im oberen 64-Bit-Bereich stattgefunden haben ((n >> 192) == 0).
/// Z3 widerlegt diese Invariante und findet einen Gegenbeispiel-Pfad.
#[mode(spec), ext(spec(prove, target = navi_prime::lending_pool::checked_shlw))]
fun checked_shlw_spec(n: u256): (u256, bool) {
    let (res, overflow) = lending_pool::checked_shlw(n);
    ensures(implies(!overflow, (n >> 192) == 0));
    (res, overflow)
}

/// b-2) Grenzwert-Szenario fuer den Cetus integer_mate Exploit: n = 1 << 192.
/// Zeigt explizit, dass checked_shlw(1 << 192) faelschlicherweise overflow = false liefert,
/// obwohl Bit 192 bei einem 64-Bit-Shift abgeschnitten wird (192 + 64 = 256).
#[mode(spec), ext(spec(prove))]
fun checked_shlw_cetus_edge_case_spec() {
    let edge_val: u256 = 1u256 << 192;
    let (_res, overflow) = lending_pool::checked_shlw(edge_val);
    // Ein sicherer Prover verlangt, dass hier overflow == true erkannt wird:
    ensures(overflow == true);
}

/// c) 'repay_flash_loan':
/// Beweist, dass die Pool-Reserve nach Rueckzahlung um mindestens den geliehenen Betrag waechst.
#[mode(spec), ext(spec(prove, ignore_abort, target = navi_prime::lending_pool::repay_flash_loan))]
fun repay_flash_loan_spec(pool: &mut PoolState, receipt: FlashLoanReceipt, payment_mist: u64) {
    let old_reserve = lending_pool::reserve_mist(pool);
    let borrowed_amount = lending_pool::receipt_amount(&receipt);

    lending_pool::repay_flash_loan(pool, receipt, payment_mist);

    ensures((lending_pool::reserve_mist(pool) as u128) >= (old_reserve as u128) + (borrowed_amount as u128));
}
