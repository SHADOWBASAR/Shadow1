//! PKG-40 / PKG-30 Stage-1 Rust 5-Checker Self-Audit Suite (`§24.2`).
//!
//! Covers all 5 deterministic self-checkers:
//! 1. Inventory, Caller & Result-Guard (`F-27 == 28` crates, no `let _ = record_smt_witness`,
//!    no `res.verification_passed || !res.verification_passed` tautology, no silent TypeTag drop).
//! 2. Mutation & Counter-Control Checker (`NonVacuityStatus` tri-state default `Unchecked`,
//!    `Vacuous` rejected by gate, `verify_causal_witness_match` >=32-hex + expected-digest match).
//! 3. Bit-Width & Number-Domain Checker (7-point `U256` `[u64; 4]` LE boundary vector including
//!    `0`, `1`, `2^64-1`, `2^64`, `1<<192`, `2^256-1`, and `2^256` overflow).
//! 4. Lossless Boundary & Receipt Checker (`TypeTag` strict fail-closed on `[Valid, Invalid, Valid]`).
//! 5. Producer -> Close -> Cold-Reader -> Effect + Cross-Language RFC-8785 Golden Vector Parity.

#[path = "../src/main.rs"]
mod controller;

use controller::{format_grounded_smt_witness_report, verify_causal_witness_match};
use movy_adapter_smt::{parse_bv256_literal, u256_words_to_bcs_bytes, u256_words_to_bcs_hex};
use shadow_rust_controller::bound_local_crates_count;
use shadow_rust_controller::parallax_fork::ParallaxForkRunner;
use shadow_rust_controller::prover_smt::ProverVerificationReport;
use shadow_rust_controller::result_schema::{
    compute_artifact_digest_sha256, compute_canonical_finding_key_sha256, ExecutionStatus,
    NonVacuityStatus, NormalizedResult, PropertyStatus,
};
use std::path::PathBuf;

/// Exact 256-bit unsigned little-endian `[u64; 4]` left-shift by `bits` returning `(wrapped, overflow)`.
fn u256_shl_checked(words: [u64; 4], bits: u32) -> ([u64; 4], bool) {
    if bits == 0 {
        return (words, false);
    }
    if bits >= 256 {
        let overflow = words.iter().any(|&w| w != 0);
        return ([0, 0, 0, 0], overflow);
    }
    let word_shift = (bits / 64) as usize;
    let bit_shift = bits % 64;
    let mut overflow = false;
    for i in (4 - word_shift)..4 {
        if words[i] != 0 {
            overflow = true;
        }
    }
    let mut out = [0u64; 4];
    for i in (0..4).rev() {
        if i >= word_shift {
            let src = words[i - word_shift];
            if bit_shift == 0 {
                out[i] = src;
            } else {
                if i == 3 && (src >> (64 - bit_shift)) != 0 {
                    overflow = true;
                }
                let mut val = src << bit_shift;
                if i > word_shift {
                    val |= words[i - word_shift - 1] >> (64 - bit_shift);
                }
                out[i] = val;
            }
        }
    }
    (out, overflow)
}

/// Exact 256-bit unsigned little-endian `[u64; 4]` addition returning `(wrapped, carry_out)`.
fn u256_add_overflowing(a: [u64; 4], b: [u64; 4]) -> ([u64; 4], bool) {
    let mut out = [0u64; 4];
    let mut carry = 0u128;
    for i in 0..4 {
        let sum = (a[i] as u128) + (b[i] as u128) + carry;
        out[i] = sum as u64;
        carry = sum >> 64;
    }
    (out, carry != 0)
}

#[test]
fn checker1_inventory_caller_and_result_guard_source_invariants() {
    // F-27 protection: all 28 local crates remain bound
    assert_eq!(bound_local_crates_count(), 28);

    let manifest_dir = PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let main_src = std::fs::read_to_string(manifest_dir.join("src/main.rs"))
        .expect("must read rust_controller/src/main.rs");
    let parallax_src = std::fs::read_to_string(manifest_dir.join("src/parallax_fork.rs"))
        .expect("must read rust_controller/src/parallax_fork.rs");

    // No tautological boolean condition on verification_passed
    assert!(
        !main_src.contains("|| !res.verification_passed"),
        "main.rs must not contain tautology `|| !res.verification_passed`"
    );
    // No discarded Result on storage_router.record_smt_witness
    assert!(
        !main_src.contains("let _ = storage_router.record_smt_witness"),
        "main.rs must not discard Result of storage_router.record_smt_witness"
    );
    // Must handle error from record_smt_witness explicitly
    assert!(
        main_src.contains("if let Err(e) = storage_router.record_smt_witness("),
        "main.rs must explicitly handle Err from storage_router.record_smt_witness"
    );
    // parallax_fork.rs must route PTB type arguments through fail-closed strict encoder
    assert!(
        parallax_src.contains("Self::encode_type_arguments_strict_bcs(targs)?"),
        "parallax_fork.rs must use fail-closed encode_type_arguments_strict_bcs"
    );
}

#[test]
fn checker2_non_vacuity_default_mutation_pair_and_witness_hex_hardening() {
    // Default NonVacuityStatus must be Unchecked (never blindly ConfirmedNonVacuous)
    assert_eq!(NonVacuityStatus::default(), NonVacuityStatus::Unchecked);
    let def = NormalizedResult::default();
    assert_eq!(def.non_vacuity_status, NonVacuityStatus::Unchecked);
    assert!(def.canonical_finding_key.is_empty());
    assert!(def.artifact_digest_sha256.is_empty());

    // Backward-compatible deserialization defaults new fields cleanly
    let legacy_json = serde_json::to_string(&NormalizedResult::default()).unwrap();
    let mut legacy_val: serde_json::Value = serde_json::from_str(&legacy_json).unwrap();
    let obj = legacy_val.as_object_mut().unwrap();
    obj.remove("non_vacuity_status");
    obj.remove("canonical_finding_key");
    obj.remove("artifact_digest_sha256");
    let restored: NormalizedResult = serde_json::from_value(legacy_val).unwrap();
    assert_eq!(restored.non_vacuity_status, NonVacuityStatus::Unchecked);
    assert!(restored.canonical_finding_key.is_empty());
    assert!(restored.artifact_digest_sha256.is_empty());

    // Paired Positive vs. Negative mutation on NormalizedResult::explain_gate_verdict
    let mut valid_candidate = NormalizedResult {
        job_id: "PKG40-POS-001".to_string(),
        property_id: "PROP-CETUS-A1-SHLW".to_string(),
        execution_status: ExecutionStatus::Completed,
        property_status: PropertyStatus::ViolationCandidate,
        evaluated_tool: "Movy_Fuzzer".to_string(),
        secondary_tool: "cvc5_SMT_BV256".to_string(),
        primary_solver_family: "Movy_MoveVM".to_string(),
        secondary_solver_family: "cvc5_BV256".to_string(),
        dual_tool_confirmation: true,
        target_protocol: "cetus".to_string(),
        target_module: "clmm_math".to_string(),
        package_digest: "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb"
            .to_string(),
        evidence_refs: vec!["EVID-PKG40-001".to_string()],
        counterexample_witness: Some(serde_json::json!({"n": "1<<192"})),
        p_bounty_score: 0.96,
        reproduced_on_fork: true,
        capability_authorization_valid: true,
        formal_invariant_violated: true,
        non_vacuity_status: NonVacuityStatus::ConfirmedNonVacuous,
        ..Default::default()
    };
    assert!(valid_candidate.explain_gate_verdict(false).is_ok());

    valid_candidate.non_vacuity_status = NonVacuityStatus::Vacuous;
    let vac_err = valid_candidate.explain_gate_verdict(false).unwrap_err();
    assert!(
        vac_err.contains("REJECTED_RULE6_VACUOUS_PROOF"),
        "expected vacuous rejection, got: {vac_err}"
    );

    // Paired Positive vs. Negative mutations on verify_causal_witness_match hex hardening
    let grounded_theorem = "\
;; [BYTECODE_GROUNDED_SMT2] target=cetus::pool::swap archetype=A1_Q64_64_SHLW_OVERFLOW
;; source_sha256: 0xdeadbeefcafebabe1234567890abcdef1234567890abcdef1234567890abcd
(set-logic QF_BV)
(declare-const pre_val (_ BitVec 256))
(declare-const post_val (_ BitVec 256))
(assert (= post_val (bvshl pre_val (_ bv64 256))))
(assert (bvult post_val pre_val))
(check-sat)";
    let report = ProverVerificationReport {
        module_id: "cetus::pool::swap".to_string(),
        spec_name: "a1_shlw_overflow".to_string(),
        prover_backend: "z3".to_string(),
        verification_passed: false,
        counterexample_trace: Some(
            "sat\n(model (define-fun n () (_ BitVec 256) #x0000000000000001000000000000000000000000000000000000000000000000))"
                .to_string(),
        ),
        z3_resource_units: 64,
        duration_ms: 12,
        timestamp: "2026-11-24T19:00:00Z".to_string(),
    };
    let formatted = format_grounded_smt_witness_report(
        &report,
        grounded_theorem,
        "cetus",
        "pool",
        "swap",
        "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
    );
    assert!(verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        &formatted,
        "Z3_cvc5_SMT"
    ));

    // Mutate formula_sha256 to only 16 hex chars (< 32 required) -> must reject
    let mut short_formula: serde_json::Value = serde_json::from_str(&formatted).unwrap();
    short_formula["formula_sha256"] = serde_json::json!("deadbeefcafebabe");
    assert!(!verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        &short_formula.to_string(),
        "Z3_cvc5_SMT"
    ));

    // Mutate formula_sha256 to non-hex text >= 32 chars -> must reject
    let mut nonhex_formula: serde_json::Value = serde_json::from_str(&formatted).unwrap();
    nonhex_formula["formula_sha256"] =
        serde_json::json!("forged_not_hex_digest_value_1234567890abcdef");
    assert!(!verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        &nonhex_formula.to_string(),
        "Z3_cvc5_SMT"
    ));

    // Add expected_formula_sha256: exact match passes, mismatch fails
    let mut with_expected: serde_json::Value = serde_json::from_str(&formatted).unwrap();
    let real_formula = with_expected["formula_sha256"].as_str().unwrap().to_string();
    with_expected["expected_formula_sha256"] = serde_json::json!(real_formula);
    assert!(verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        &with_expected.to_string(),
        "Z3_cvc5_SMT"
    ));
    with_expected["expected_formula_sha256"] =
        serde_json::json!("0000000000000000000000000000000000000000000000000000000000000000");
    assert!(!verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        &with_expected.to_string(),
        "Z3_cvc5_SMT"
    ));

    // Plain-text SMT witness must require valid >=32-hex formula_sha256
    let valid_text = "BYTECODE_GROUNDED_SMT2 cetus::pool::swap sat (model) formula_sha256=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa source_sha256=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";
    assert!(verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        valid_text,
        "Z3_cvc5_SMT"
    ));
    let forged_text = "BYTECODE_GROUNDED_SMT2 cetus::pool::swap sat (model) formula_sha256=forged_string_12345 source_sha256=bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";
    assert!(!verify_causal_witness_match(
        "cetus",
        "pool",
        "swap",
        forged_text,
        "Z3_cvc5_SMT"
    ));
}

#[test]
fn checker3_u256_seven_point_boundary_vector_le_words_and_bcs() {
    // 7 canonical boundary points: 0, 1, 2^64-1, 2^64, 1<<192 (Cetus MSB), 2^256-1, overflow 2^256
    let vectors: [(&str, &str, [u64; 4]); 6] = [
        (
            "zero",
            "#x0000000000000000000000000000000000000000000000000000000000000000",
            [0, 0, 0, 0],
        ),
        (
            "one",
            "#x0000000000000000000000000000000000000000000000000000000000000001",
            [1, 0, 0, 0],
        ),
        (
            "u64_max",
            "#x000000000000000000000000000000000000000000000000ffffffffffffffff",
            [u64::MAX, 0, 0, 0],
        ),
        (
            "two_pow_64",
            "#x0000000000000000000000000000000000000000000000010000000000000000",
            [0, 1, 0, 0],
        ),
        (
            "cetus_msb_1_shl_192",
            "#x0000000000000001000000000000000000000000000000000000000000000000",
            [0, 0, 0, 1],
        ),
        (
            "u256_max",
            "#xffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff",
            [u64::MAX, u64::MAX, u64::MAX, u64::MAX],
        ),
    ];

    for (label, hex_lit, expected_words) in vectors {
        let parsed = parse_bv256_literal(hex_lit)
            .unwrap_or_else(|| panic!("failed to parse boundary vector {label}"));
        assert_eq!(parsed, expected_words, "word mismatch for {label}");
        let bcs = u256_words_to_bcs_bytes(&parsed);
        assert_eq!(bcs.len(), 32);
        let bcs_hex = u256_words_to_bcs_hex(&parsed);
        assert_eq!(bcs_hex.len(), 64);
    }

    // Verify 1u128 << 64 little-endian word layout & BCS byte offset 8
    let two_pow_64_u128: u128 = 1u128 << 64;
    let two_pow_64_words = [
        two_pow_64_u128 as u64,
        (two_pow_64_u128 >> 64) as u64,
        0,
        0,
    ];
    assert_eq!(two_pow_64_words, [0, 1, 0, 0]);
    let bcs_64 = u256_words_to_bcs_bytes(&two_pow_64_words);
    assert_eq!(bcs_64[8], 1);
    assert!(bcs_64[..8].iter().all(|&b| b == 0));

    // Verify Cetus MSB (1 << 192): BCS byte 24 == 1, and << 64 overflows to 0 with overflow=true
    let cetus_msb = [0u64, 0, 0, 1];
    let bcs_192 = u256_words_to_bcs_bytes(&cetus_msb);
    assert_eq!(bcs_192[24], 1);
    let (shifted_192, overflow_192) = u256_shl_checked(cetus_msb, 64);
    assert_eq!(shifted_192, [0, 0, 0, 0]);
    assert!(overflow_192, "(1 << 192) << 64 must signal 256-bit overflow");

    // 7th point: 2^256 = (2^256 - 1) + 1 must overflow and wrap to 0
    let u256_max = [u64::MAX; 4];
    let (wrapped_256, carry_256) = u256_add_overflowing(u256_max, [1, 0, 0, 0]);
    assert_eq!(wrapped_256, [0, 0, 0, 0]);
    assert!(carry_256, "(2^256 - 1) + 1 must set overflow carry");
}

#[test]
fn checker4_parallax_type_tag_strict_fail_closed_on_invalid_middle_element() {
    // Direct helper check: [Valid, Valid] succeeds in order; [Valid, Invalid, Valid] fails closed
    let valid_targs = vec![
        serde_json::json!("0x2::sui::SUI"),
        serde_json::json!("u64"),
    ];
    let encoded_ok = ParallaxForkRunner::encode_type_arguments_strict_bcs(&valid_targs)
        .expect("valid type arguments must encode");
    assert_eq!(encoded_ok.len(), 2);
    assert_eq!(encoded_ok[1], vec![0x02]); // TypeTag::U64 == 2

    let poisoned_targs = vec![
        serde_json::json!("0x2::sui::SUI"),
        serde_json::json!("INVALID_TYPE_TAG_NO_COLONS!!!"),
        serde_json::json!("u64"),
    ];
    assert!(
        ParallaxForkRunner::encode_type_arguments_strict_bcs(&poisoned_targs).is_none(),
        "[Valid, Invalid, Valid] must return None instead of dropping middle TypeTag"
    );

    // End-to-end PTB builder check: valid seed builds valid BCS TransactionData::V1,
    // whereas injecting ONE invalid TypeTag in the middle returns None (fail-closed)
    let valid_seed = serde_json::json!({
        "sequence": {
            "inputs": [
                {
                    "SharedObject": {
                        "id": "0x0000000000000000000000000000000000000000000000000000000000000006",
                        "initial_shared_version": 1,
                        "mutable": false
                    }
                }
            ],
            "commands": [
                {
                    "MoveCall": {
                        "package": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
                        "module": "pool",
                        "function": "swap",
                        "type_arguments": ["0x2::sui::SUI", "u64"],
                        "arguments": [{"Input": 0}]
                    }
                }
            ]
        }
    });
    let valid_bytes = serde_json::to_vec(&valid_seed).unwrap();
    let built_bcs = ParallaxForkRunner::build_unsigned_bcs_transaction_data_v1_from_seed_json(
        &valid_bytes,
    )
    .expect("valid PTB seed with valid type_arguments must build BCS");
    assert!(ParallaxForkRunner::is_structural_transaction_data_v1(
        &built_bcs
    ));

    let mut invalid_seed = valid_seed.clone();
    invalid_seed["sequence"]["commands"][0]["MoveCall"]["type_arguments"] = serde_json::json!([
        "0x2::sui::SUI",
        "not_a_valid_type_tag!!!",
        "u64"
    ]);
    let invalid_bytes = serde_json::to_vec(&invalid_seed).unwrap();
    assert!(
        ParallaxForkRunner::build_unsigned_bcs_transaction_data_v1_from_seed_json(&invalid_bytes)
            .is_none(),
        "PTB builder must fail closed (return None) when any TypeTag in type_arguments fails parsing"
    );

    // Non-array malformed type_arguments must also fail closed
    let mut malformed_targs_seed = valid_seed;
    malformed_targs_seed["sequence"]["commands"][0]["MoveCall"]["type_arguments"] =
        serde_json::json!("0x2::sui::SUI");
    let malformed_bytes = serde_json::to_vec(&malformed_targs_seed).unwrap();
    assert!(
        ParallaxForkRunner::build_unsigned_bcs_transaction_data_v1_from_seed_json(&malformed_bytes)
            .is_none(),
        "PTB builder must fail closed on non-array type_arguments"
    );
}

#[test]
fn checker5_rfc8785_cross_language_golden_vectors_domain_separation_and_cold_readback() {
    // 1. Domain separation: even over identical canonical JSON payload bytes, finding key digest
    //    (SHADOW_FINDING_KEY_RFC8785_V1:) MUST differ from artifact digest (SHADOW_ARTIFACT_BYTES_V1:).
    let cetus_key = compute_canonical_finding_key_sha256(
        "A1",
        "0x1EABED72C53FEB3805120A081DC15963C204DC8D091542592ABAF7A35689B2FB",
        "PROP-CETUS-A1-SHLW",
        "checked_shlw",
        "cetus_clmm::clmm_math",
    );
    let cetus_canonical_json = r#"{"defect_class":"A1","package_digest":"0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb","property_id":"PROP-CETUS-A1-SHLW","target_function":"checked_shlw","target_module":"cetus_clmm::clmm_math"}"#;
    let artifact_of_same_json = compute_artifact_digest_sha256(cetus_canonical_json.as_bytes());
    assert_ne!(
        cetus_key, artifact_of_same_json,
        "finding key and artifact bytes must remain domain-separated"
    );
    assert_eq!(cetus_key.len(), 64);
    assert_eq!(artifact_of_same_json.len(), 64);

    // 2. Hardcoded cross-language golden vector assertions (100% parity with Python)
    assert_eq!(
        cetus_key,
        "c66d048de3d76663bd0d0ab903c637121f908bc9703f2cbeb9f3ac45a36d9271"
    );
    assert_eq!(
        compute_artifact_digest_sha256(
            b"module cetus_clmm::clmm_math { public fun checked_shlw(n: u256): (u256, bool) }"
        ),
        "0eef05d2359bfe66d8eb34dbf4042472e36349b955127f6824e0a76a1e4b0cff"
    );
    assert_eq!(
        compute_canonical_finding_key_sha256(
            "  E1  ",
            "  0xA1B2C3D4E5F60718293A4B5C6D7E8F90112233445566778899AABBCCDDEEFF00  ",
            " PROP-NAVI-ORACLE-LAG ",
            "  liquidate_position ",
            " navi_lending::lending ",
        ),
        "95b1f383c7d0c74abd4ef52ca414f39929932bd6459eb7a1fef0919ce953ebec"
    );
    assert_eq!(
        compute_canonical_finding_key_sha256(
            "D2",
            "",
            "PROP-ÜBERPRÜFUNG-αβγ",
            "migrate_v2_λ",
            "",
        ),
        "2fc1b8f17026ba210e20561dc4e6a56aa2d40082f4cb0759867fddfd425ea28e"
    );
    assert_eq!(
        compute_artifact_digest_sha256(b""),
        "97251664baf3e0e6ecc5457cd21722d28f2d2f63fd6e789fc71b24aec98fe067"
    );

    // 3. Cold-readback of shared Python/Rust golden vector file from repo root
    let repo_root = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .parent()
        .expect("rust_controller parent is repo root")
        .to_path_buf();
    let golden_path = repo_root.join("data/knowledge/canonical_finding_key_golden_vectors.json");
    if golden_path.exists() {
        let raw = std::fs::read_to_string(&golden_path).expect("read golden vectors json");
        let doc: serde_json::Value = serde_json::from_str(&raw).expect("parse golden vectors json");
        let vectors = doc["vectors"].as_array().expect("vectors array");
        assert!(vectors.len() >= 3);
        for v in vectors {
            let name = v["name"].as_str().unwrap_or("unnamed");
            let inp = &v["inputs"];
            let got_key = compute_canonical_finding_key_sha256(
                inp["defect_class"].as_str().unwrap(),
                inp["package_digest"].as_str().unwrap(),
                inp["property_id"].as_str().unwrap(),
                inp["target_function"].as_str().unwrap(),
                inp["target_module"].as_str().unwrap(),
            );
            assert_eq!(
                got_key,
                v["expected_finding_key_sha256"].as_str().unwrap(),
                "RFC-8785 finding key mismatch vs Python golden vector `{name}`"
            );
            let got_art = compute_artifact_digest_sha256(
                v["artifact_raw_utf8"].as_str().unwrap().as_bytes(),
            );
            assert_eq!(
                got_art,
                v["expected_artifact_digest_sha256"].as_str().unwrap(),
                "artifact digest mismatch vs Python golden vector `{name}`"
            );
        }
    }

    // 4. Producer -> Close -> Cold-Reader roundtrip with digest verification & gate effect
    let tmp_path = std::env::temp_dir().join(format!(
        "shadow_pkg40_cold_readback_{}.json",
        std::process::id()
    ));
    let artifact_payload = b"PARALLAX_FORK_REPLAY_RECEIPT_V1";
    let produced = NormalizedResult {
        job_id: "PKG40-ROUNDTRIP-001".to_string(),
        property_id: "PROP-CETUS-A1-SHLW".to_string(),
        execution_status: ExecutionStatus::Completed,
        property_status: PropertyStatus::ViolationCandidate,
        evaluated_tool: "Movy_Fuzzer".to_string(),
        secondary_tool: "cvc5_SMT_BV256".to_string(),
        primary_solver_family: "Movy_MoveVM".to_string(),
        secondary_solver_family: "cvc5_BV256".to_string(),
        dual_tool_confirmation: true,
        target_protocol: "cetus".to_string(),
        target_module: "cetus_clmm::clmm_math".to_string(),
        package_digest: "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb"
            .to_string(),
        evidence_refs: vec!["EVID-COLD-001".to_string()],
        counterexample_witness: Some(serde_json::json!({"n": "1<<192"})),
        p_bounty_score: 0.96,
        reproduced_on_fork: true,
        capability_authorization_valid: true,
        formal_invariant_violated: true,
        non_vacuity_status: NonVacuityStatus::ConfirmedNonVacuous,
        canonical_finding_key: cetus_key.clone(),
        artifact_digest_sha256: compute_artifact_digest_sha256(artifact_payload),
        ..Default::default()
    };
    {
        let serialized = serde_json::to_vec_pretty(&produced).unwrap();
        std::fs::write(&tmp_path, &serialized).expect("producer write must succeed");
    }
    // Cold reader opens fresh file handle after producer closed
    let cold_bytes = std::fs::read(&tmp_path).expect("cold reader must read file");
    let _ = std::fs::remove_file(&tmp_path);
    let cold_res: NormalizedResult =
        serde_json::from_slice(&cold_bytes).expect("cold reader must deserialize NormalizedResult");
    assert_eq!(cold_res.non_vacuity_status, NonVacuityStatus::ConfirmedNonVacuous);
    assert_eq!(cold_res.canonical_finding_key, cetus_key);
    assert_eq!(
        cold_res.artifact_digest_sha256,
        compute_artifact_digest_sha256(artifact_payload)
    );
    assert!(cold_res.explain_gate_verdict(false).is_ok());
}
