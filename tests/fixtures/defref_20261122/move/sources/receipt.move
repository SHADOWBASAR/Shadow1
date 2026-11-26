module defref::receipt;

const ERejected: u64 = 1;

fun checked_add(a: u64, b: u64, accepted: bool): u64 {
    assert!(accepted, ERejected);
    a + b
}

#[test]
fun accepted_sum() { assert!(checked_add(2, 3, true) == 5, 2); }

#[test, expected_failure(abort_code = ERejected)]
fun rejected_sum() { checked_add(2, 3, false); }
