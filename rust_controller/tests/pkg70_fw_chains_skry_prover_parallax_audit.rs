use std::path::Path;
use std::sync::Mutex;

use shadow_rust_controller::bound_local_crates_count;
use shadow_rust_controller::invariant_synthesizer::synthesize_movy_extra_source_oracle_with_mutation;
use shadow_rust_controller::parallax_fork::{ParallaxForkRunner, DEFAULT_LOCAL_FORK_FUNDED_SENDER};
use shadow_rust_controller::prover_smt::{resolve_boogie_binary, resolve_sui_prover_binary};
use shadow_rust_controller::vm_execution_bridge::{SuiProverRunOptions, VmExecutionBridge};

static ENV_LOCK: Mutex<()> = Mutex::new(());

fn with_env_vars<F: FnOnce()>(pairs: &[(&str, Option<&str>)], f: F) {
    let _guard = ENV_LOCK.lock().unwrap_or_else(|e| e.into_inner());
    let prev: Vec<(&str, Option<std::ffi::OsString>)> = pairs
        .iter()
        .map(|(k, _)| (*k, std::env::var_os(k)))
        .collect();
    for (k, v) in pairs {
        match v {
            Some(val) => std::env::set_var(k, val),
            None => std::env::remove_var(k),
        }
    }
    let res = std::panic::catch_unwind(std::panic::AssertUnwindSafe(f));
    for (k, old) in prev {
        match old {
            Some(val) => std::env::set_var(k, val),
            None => std::env::remove_var(k),
        }
    }
    if let Err(payload) = res {
        std::panic::resume_unwind(payload);
    }
}

#[test]
fn test_f27_bound_local_crates_preserved_at_28() {
    assert_eq!(bound_local_crates_count(), 28);
}

#[test]
fn test_sui_prover_default_options_disable_openai_explain_and_detect_broken_local_deps() {
    // 1. Default SuiProverRunOptions MUST disable `--explain` so headless Azure/GCP runs
    // never panic at `sui-prover/src/llm_explain.rs:11` (`Auth::from_env().unwrap()`).
    let defaults = SuiProverRunOptions::default();
    assert!(
        !defaults.explain,
        "SuiProverRunOptions::default().explain must be false in headless mode"
    );
    let args = VmExecutionBridge::build_sui_prover_precision_args(
        Path::new("/tmp/spec_pkg"),
        Some(Path::new("/tmp/install_dir")),
        &defaults,
    );
    assert!(
        !args.contains(&"--explain".to_string()),
        "default sui-prover args must not pass --explain"
    );

    // 2. Broken relative local dep (like Azure `wormhole_bridge` pointing to missing `../../sui/...`)
    // must be caught by `target_package_local_deps_exist` and cleanly emit MODEL_SPEC_BOUND_TO_TARGET_DIGEST
    // rather than generating an unbuildable `[TARGET_BOUND_COMPANION_SPEC]` that aborts with os error 2.
    let tmp = std::env::temp_dir().join(format!("pkg70_wormhole_dep_test_{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&tmp);
    let sources_dir = tmp.join("sources");
    std::fs::create_dir_all(&sources_dir).unwrap();
    std::fs::write(
        tmp.join("Move.toml"),
        "[package]\nname = \"Wormhole\"\nedition = \"2024.beta\"\n\n[dependencies]\nSui = { local = \"../../missing_sui_framework\" }\n",
    )
    .unwrap();
    std::fs::write(
        sources_dir.join("vaa.move"),
        "module wormhole::vaa {\n    public fun verify(x: u64): u64 { x + 1 }\n}\n",
    )
    .unwrap();

    assert!(
        !VmExecutionBridge::target_package_local_deps_exist(&tmp),
        "missing local dep must be detected"
    );
    let spec_dir = VmExecutionBridge::generate_dynamic_companion_spec_package(
        &tmp,
        "wormhole_bridge",
        "vaa",
        "verify",
        "wormhole_verify_prop",
        "verify guardian quorum",
    )
    .expect("generate companion spec");
    assert!(
        !VmExecutionBridge::companion_spec_is_target_bound(&spec_dir),
        "broken local dep target must fall back to MODEL_SPEC_BOUND_TO_TARGET_DIGEST"
    );
    let toml_txt = std::fs::read_to_string(spec_dir.join("Move.toml")).unwrap();
    assert!(toml_txt.contains("[MODEL_SPEC_BOUND_TO_TARGET_DIGEST]"));
    assert!(!toml_txt.contains("Wormhole = { local ="));

    let _ = std::fs::remove_dir_all(&tmp);
    let _ = std::fs::remove_dir_all(&spec_dir);
}

#[test]
fn test_boogie_and_sui_prover_binary_env_resolution() {
    let tmp = std::env::temp_dir().join(format!("pkg70_bin_res_test_{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&tmp);
    std::fs::create_dir_all(&tmp).unwrap();
    let fake_boogie = tmp.join("boogie_custom");
    let fake_prover = tmp.join("sui_prover_custom");
    std::fs::write(&fake_boogie, b"#!/bin/sh\nexit 0\n").unwrap();
    std::fs::write(&fake_prover, b"#!/bin/sh\nexit 0\n").unwrap();

    with_env_vars(
        &[
            ("BOOGIE_EXE", Some(fake_boogie.to_str().unwrap())),
            ("SHADOW_SUI_PROVER_BIN", Some(fake_prover.to_str().unwrap())),
        ],
        || {
            assert_eq!(
                resolve_boogie_binary("/nonexistent/boogie").as_deref(),
                Some(fake_boogie.to_str().unwrap())
            );
            assert_eq!(
                resolve_sui_prover_binary().as_deref(),
                Some(fake_prover.to_str().unwrap())
            );
        },
    );
    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_skry_src_resolution_and_exit_one_json_or_manual_llm_eof_classification() {
    let tmp = std::env::temp_dir().join(format!("pkg70_skry_test_{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&tmp);
    let src_dir = tmp.join("skry_repo").join("src");
    let facts_dir = tmp.join("facts");
    std::fs::create_dir_all(&src_dir).unwrap();
    std::fs::create_dir_all(&facts_dir).unwrap();
    std::fs::write(
        src_dir.join("main.py"),
        "import argparse\n# supports --no-llm\n",
    )
    .unwrap();

    with_env_vars(
        &[(
            "SHADOW_SKRY_SRC",
            Some(tmp.join("skry_repo").to_str().unwrap()),
        )],
        || {
            let resolved = VmExecutionBridge::resolve_skry_src_root()
                .expect("SHADOW_SKRY_SRC must resolve skry_repo");
            assert_eq!(resolved, tmp.join("skry_repo"));
            let full_args = VmExecutionBridge::build_skry_full_facts_args(
                Path::new("/tmp/pkg"),
                &facts_dir,
                &tmp.join("cap"),
                None,
            );
            assert!(full_args[0].ends_with("main.py"));
            assert!(
                full_args.contains(&"--no-llm".to_string()),
                "detected --no-llm flag must be injected into Skry args: {:?}",
                full_args
            );
        },
    );

    // JSON violations on exit 1 -> normalized to 0 (no runtime crash)
    let json_viol = r#"{"total":4,"violations":[{"rule_id":"generic-type-mismatch","severity":"critical","module":"bottle"}]}"#;
    assert!(VmExecutionBridge::skry_output_has_rule_violations(
        json_viol, ""
    ));
    assert_eq!(
        VmExecutionBridge::classify_skry_exit_with_stdout(1, &facts_dir, json_viol, ""),
        0
    );

    // OUT-<pkg>.json written via `-O <run_dir>` on exit 1 -> normalized to 0 (no crash)
    let out_json_path = tmp.join("OUT-bucket.json");
    std::fs::write(&out_json_path, json_viol).unwrap();
    assert_eq!(
        VmExecutionBridge::classify_skry_exit_with_stdout(1, &facts_dir, "", ""),
        0
    );
    let _ = std::fs::remove_file(&out_json_path);

    // Missing rules error must NEVER normalize to 0
    assert_eq!(
        VmExecutionBridge::classify_skry_exit_with_stdout(
            1,
            &facts_dir,
            "",
            "[ERROR] No rule files found at: ./rules"
        ),
        1
    );

    // Manual LLM EOF after dumping fresh `.facts.md` -> normalized to 0
    std::fs::write(
        facts_dir.join("pool.facts.md"),
        "writes_shared(pool, swap).\n",
    )
    .unwrap();
    assert_eq!(
        VmExecutionBridge::classify_skry_exit_with_stdout(
            1,
            &facts_dir,
            "LLM PROMPT (Manual Mode - JSON) - version",
            "Traceback (most recent call last):\nEOFError: EOF when reading a line"
        ),
        0
    );

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_parallax_split_coins_and_chained_result_bcs_and_hook_remapping() {
    let seed = serde_json::json!({
        "sender": "0x0",
        "sequence": {
            "inputs": [
                { "Pure": [100, 0, 0, 0, 0, 0, 0, 0] },
                { "SharedObject": { "id": "0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f", "initial_shared_version": 1, "mutable": true } }
            ],
            "commands": [
                {
                    "MoveCall": {
                        "package": "0x00000000000000000000000000000000000000000000000000000000deadbeef",
                        "module": "shadow_oracle_pool",
                        "function": "movy_pre_swap",
                        "type_arguments": [],
                        "arguments": []
                    }
                },
                {
                    "SplitCoins": ["GasCoin", [{ "Input": 0 }]]
                },
                {
                    "MoveCall": {
                        "package": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
                        "module": "pool",
                        "function": "swap_exact_in",
                        "type_arguments": ["0x2::sui::SUI", "0x2::coin::Coin<0x2::sui::SUI>"],
                        "arguments": [{ "Input": 1 }, { "Result": 1 }]
                    }
                }
            ]
        }
    });

    let raw_cmds = seed
        .pointer("/sequence/commands")
        .unwrap()
        .as_array()
        .unwrap();
    let cleaned = ParallaxForkRunner::strip_hooks_only(raw_cmds);
    assert_eq!(
        cleaned.len(),
        2,
        "0xdeadbeef hook stripped, SplitCoins + MoveCall preserved"
    );
    assert!(cleaned[0].get("SplitCoins").is_some());
    assert_eq!(
        cleaned[1].pointer("/MoveCall/arguments/1"),
        Some(&serde_json::json!({ "Result": 0 })),
        "MoveCall Result(1) must remap to Result(0) pointing to SplitCoins"
    );

    let seed_bytes = serde_json::to_vec(&seed).unwrap();
    let bcs =
        ParallaxForkRunner::build_unsigned_bcs_transaction_data_v1_from_seed_json(&seed_bytes)
            .expect(
                "SplitCoins + MoveCall must serialize to valid unsigned TransactionData::V1 BCS",
            );
    assert!(ParallaxForkRunner::is_structural_transaction_data_v1(&bcs));
    assert_eq!(bcs[0], 0x00, "TransactionData::V1");
    assert_eq!(bcs[1], 0x00, "TransactionKind::ProgrammableTransaction");
    assert!(
        bcs.windows(13).any(|w| w == b"swap_exact_in"),
        "BCS must preserve MoveCall target after SplitCoins"
    );
    // Funded sender (never 0x0) must appear in trailer
    let funded_tail =
        &DEFAULT_LOCAL_FORK_FUNDED_SENDER[DEFAULT_LOCAL_FORK_FUNDED_SENDER.len() - 4..];
    assert_eq!(funded_tail, "cafe");
    assert!(
        bcs.windows(2).any(|w| w == [0xca, 0xfe]),
        "unsigned BCS sender must use funded non-zero sender (0x...cafe), not 0x0"
    );
}

#[test]
fn test_abi_exact_movy_hook_synthesis_for_primitive_checked_shlw() {
    let tmp = std::env::temp_dir().join(format!("pkg70_hook_abi_test_{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&tmp);
    let src_dir = tmp.join("sources");
    std::fs::create_dir_all(&src_dir).unwrap();
    std::fs::write(
        src_dir.join("clmm_math.move"),
        "module cetus::clmm_math {\n    public fun checked_shlw(n: u256): (u256, bool) {\n        let mask = 0xffffffffffffffff << 192;\n        if (n > mask) { (0, true) } else { (n << 64, false) }\n    }\n}\n",
    )
    .unwrap();

    let oracle = synthesize_movy_extra_source_oracle_with_mutation(
        "Cetus_CLMM",
        "clmm_math",
        "checked_shlw",
        &tmp,
        "A1_Q64_64_SHLW_OVERFLOW",
        "upper_64_bits_zero_iff_shlw_no_overflow",
        &["DOM-CETUS-SHLW-001".to_string()],
        None,
    )
    .expect("oracle synthesized");

    assert!(oracle.contains("module 0xdeadbeef::shadow_oracle_clmm_math;"));
    assert!(
        oracle.contains("public fun movy_pre_checked_shlw(n: u256)"),
        "primitive target must emit ABI-exact movy_pre signature, got:\n{}",
        oracle
    );
    assert!(
        oracle.contains("public fun movy_post_checked_shlw(n: u256)"),
        "primitive target must emit ABI-exact movy_post signature, got:\n{}",
        oracle
    );
    assert!(oracle.contains("oracle::crash_because"));

    // Regression: bool/address-only primitive functions must emit valid Move 2024 (never `&<fn_ident>`)
    std::fs::write(
        src_dir.join("acl_guard.move"),
        "module cetus::acl_guard {\n    public fun is_authorized(owner: address, paused: bool): bool {\n        owner != @0x0 && !paused\n    }\n}\n",
    )
    .unwrap();
    let acl_oracle = synthesize_movy_extra_source_oracle_with_mutation(
        "Cetus_CLMM",
        "acl_guard",
        "is_authorized",
        &tmp,
        "A4_ACL_GUARD",
        "paused_must_block_admin",
        &["DOM-ACL-001".to_string()],
        None,
    )
    .expect("bool/address oracle synthesized");
    assert!(acl_oracle.contains("public fun movy_pre_is_authorized(owner: address, paused: bool)"));
    assert!(acl_oracle.contains("public fun movy_post_is_authorized(owner: address, paused: bool)"));
    assert!(acl_oracle.contains("let _ = owner;"));
    assert!(acl_oracle.contains("let _ = paused;"));
    assert!(
        !acl_oracle.contains("&is_authorized"),
        "must not emit invalid Move 2024 function reference `&is_authorized`, got:\n{}",
        acl_oracle
    );

    // CodeRabbit hardening 1a & 1b: preserve &mut TxContext (hooks.rs arity parity) and never false-abort on x==0 or patched shlw
    assert!(
        !oracle.contains("n >> 192"),
        "input-only movy_post_checked_shlw must not false-abort on patched shlw inputs, got:\n{}",
        oracle
    );
    std::fs::write(
        src_dir.join("tx_prim.move"),
        "module cetus::tx_prim {\n    public fun mint_zero(amount: u64, ctx: &mut sui::tx_context::TxContext): u64 {\n        let _ = ctx;\n        amount\n    }\n}\n",
    )
    .unwrap();
    let tx_oracle = synthesize_movy_extra_source_oracle_with_mutation(
        "Cetus_CLMM",
        "tx_prim",
        "mint_zero",
        &tmp,
        "A2_ZERO_MINT",
        "zero_amount_must_not_false_abort",
        &["DOM-ZERO-001".to_string()],
        None,
    )
    .expect("primitive+TxContext oracle synthesized");
    assert!(
        tx_oracle.contains("use sui::tx_context::TxContext;"),
        "must import TxContext when preserving &mut TxContext parameter"
    );
    assert!(
        tx_oracle.contains("public fun movy_pre_mint_zero(amount: u64, ctx: &mut TxContext)"),
        "must preserve &mut TxContext to match Movy hooks.rs arity, got:\n{}",
        tx_oracle
    );
    assert!(
        tx_oracle.contains("public fun movy_post_mint_zero(amount: u64, ctx: &mut TxContext)"),
        "must preserve &mut TxContext on movy_post, got:\n{}",
        tx_oracle
    );
    assert!(
        !tx_oracle.contains("if (amount == 0u64)"),
        "must not false-abort on valid x == 0 input, got:\n{}",
        tx_oracle
    );

    let _ = std::fs::remove_dir_all(&tmp);
}

#[test]
fn test_parallax_strip_hooks_only_checked_fails_closed_on_dangling_hook_refs() {
    // Command 0 is a stripped 0xdeadbeef hook; Command 1 SplitCoins references Result(0) as its coin!
    let dangling_cmds = vec![
        serde_json::json!({
            "MoveCall": {
                "package": "0x00000000000000000000000000000000000000000000000000000000deadbeef",
                "module": "oracle",
                "function": "movy_pre_hook",
                "type_arguments": [],
                "arguments": []
            }
        }),
        serde_json::json!({
            "SplitCoins": [{ "Result": 0 }, [{ "Input": 0 }]]
        }),
    ];
    let err = ParallaxForkRunner::strip_hooks_only_checked(&dangling_cmds)
        .expect_err("dangling SplitCoins.coin ref to stripped 0xdeadbeef hook must fail closed");
    assert!(err.contains("SplitCoins.coin"));

    // Unsigned BCS builder must fail closed (None) on the same dangling seed
    let seed = serde_json::json!({
        "sequence": {
            "inputs": [{ "Pure": [1, 0, 0, 0, 0, 0, 0, 0] }],
            "commands": dangling_cmds
        }
    });
    let bcs = ParallaxForkRunner::build_unsigned_bcs_transaction_data_v1_from_seed_json(
        &serde_json::to_vec(&seed).unwrap(),
    );
    assert!(
        bcs.is_none(),
        "build_unsigned_bcs_transaction_data_v1_from_seed_json must fail closed on dangling hook Result(0)"
    );
}
