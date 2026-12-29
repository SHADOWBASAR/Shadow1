use std::path::Path;

use shadow_rust_controller::parallax_fork::{ParallaxForkRunner, DEFAULT_LOCAL_FORK_FUNDED_SENDER};
use shadow_rust_controller::vm_execution_bridge::{
    MovyExecutionOptions, MovySubcommand, SuiProverRunOptions, VmExecutionBridge,
};

#[test]
fn test_pkg33_recursive_type_tag_bcs_encoding() {
    // Primitive TypeTags
    assert_eq!(
        ParallaxForkRunner::parse_type_tag_str_to_bcs("u64").expect("u64 TypeTag"),
        vec![2u8]
    );
    assert_eq!(
        ParallaxForkRunner::parse_type_tag_str_to_bcs("u256").expect("u256 TypeTag"),
        vec![10u8]
    );
    assert_eq!(
        ParallaxForkRunner::parse_type_tag_str_to_bcs("vector<u8>").expect("vector<u8> TypeTag"),
        vec![6u8, 1u8]
    );

    // Nested generic StructTag: 0x2::coin::Coin<0x2::sui::SUI>
    let coin_sui = ParallaxForkRunner::parse_type_tag_str_to_bcs("0x2::coin::Coin<0x2::sui::SUI>")
        .expect("nested StructTag BCS");
    // Variant 7 = StructTag, followed by 32-byte address 0x...02, module "coin", name "Coin", 1 type param (StructTag 0x2::sui::SUI)
    assert_eq!(coin_sui[0], 7u8, "outer TypeTag variant must be Struct (7)");
    assert_eq!(coin_sui[32], 2u8, "address 0x2 last byte must be 0x02");
    assert!(
        coin_sui.windows(4).any(|w| w == b"coin"),
        "encoded StructTag must contain module identifier 'coin'"
    );
    assert!(
        coin_sui.windows(4).any(|w| w == b"Coin"),
        "encoded StructTag must contain struct identifier 'Coin'"
    );
    assert!(
        coin_sui.windows(3).any(|w| w == b"SUI"),
        "encoded nested type param must contain struct identifier 'SUI'"
    );

    // Malformed TypeTag must fail closed
    assert!(
        ParallaxForkRunner::parse_type_tag_str_to_bcs("0x2::coin::Coin<0x2::sui::SUI").is_none(),
        "unclosed generic angle bracket must fail closed"
    );
}

#[test]
fn test_pkg33_strip_hooks_only_and_chained_result_remapping() {
    let seed_with_hooks = serde_json::json!({
        "sequence": {
            "inputs": [
                { "Pure": [100, 0, 0, 0, 0, 0, 0, 0] }
            ],
            "commands": [
                {
                    "MoveCall": {
                        "package": "0xdeadbeef00000000000000000000000000000000000000000000000000000000",
                        "module": "fuzz_hook",
                        "function": "pre_step",
                        "type_arguments": [],
                        "arguments": []
                    }
                },
                {
                    "MoveCall": {
                        "package": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
                        "module": "pool",
                        "function": "flash_swap",
                        "type_arguments": ["0x2::sui::SUI", "0x2::coin::Coin<0x2::sui::SUI>"],
                        "arguments": [{ "Input": 0 }]
                    }
                },
                {
                    "MoveCall": {
                        "package": "0x00000000000000000000000000000000000000000000000000000000deadbeef",
                        "module": "oracle_hook",
                        "function": "observe",
                        "type_arguments": [],
                        "arguments": []
                    }
                },
                {
                    "MoveCall": {
                        "package": "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
                        "module": "pool",
                        "function": "repay_flash_swap",
                        "type_arguments": ["0x2::sui::SUI"],
                        "arguments": [
                            { "Result": 1 },
                            { "NestedResult": [1, 1] },
                            "GasCoin"
                        ]
                    }
                }
            ]
        }
    });

    let raw_cmds = seed_with_hooks
        .pointer("/sequence/commands")
        .and_then(|v| v.as_array())
        .expect("raw commands array");
    let cmds = ParallaxForkRunner::strip_hooks_only(raw_cmds);
    assert_eq!(
        cmds.len(),
        2,
        "both 0xdeadbeef synthetic hook commands must be stripped while keeping 2 protocol calls"
    );

    // Old command index 1 (flash_swap) became index 0, so Result(1) -> Result(0) and NestedResult(1, 1) -> NestedResult(0, 1)
    let second_args = cmds[1]
        .pointer("/MoveCall/arguments")
        .and_then(|v| v.as_array())
        .expect("second MoveCall arguments");
    assert_eq!(second_args[0], serde_json::json!({ "Result": 0 }));
    assert_eq!(
        second_args[1],
        serde_json::json!({ "NestedResult": [0, 1] })
    );
    assert_eq!(second_args[2], serde_json::json!("GasCoin"));

    // Verify full unsigned TransactionData::V1 BCS serialization succeeds with non-empty type_arguments and chained results
    let seed_json_str = seed_with_hooks.to_string();
    let bcs_bytes = ParallaxForkRunner::build_unsigned_bcs_transaction_data_v1_from_seed_json(
        seed_json_str.as_bytes(),
    )
    .expect("BCS TransactionData::V1 serialization must succeed");
    assert!(
        bcs_bytes.len() > 120,
        "serialized BCS TransactionData::V1 must include commands, type tags, and sender/gas trailer"
    );
    assert_eq!(
        bcs_bytes[0], 0u8,
        "TransactionData::V1 variant tag must be 0"
    );
    assert!(
        bcs_bytes.windows(10).any(|w| w == b"flash_swap"),
        "serialized PTB must contain protocol function 'flash_swap'"
    );
    assert!(
        !bcs_bytes.windows(9).any(|w| w == b"fuzz_hook"),
        "serialized PTB must not contain stripped 0xdeadbeef hook 'fuzz_hook'"
    );
}

#[test]
fn test_pkg33_funded_sender_and_dos_abort_divergence_classification() {
    // Reject 0x0 and default to non-zero funded fork sender
    let resolved_zero = ParallaxForkRunner::resolve_funded_fork_sender(Some("0x0"));
    assert_ne!(
        resolved_zero,
        "0x0000000000000000000000000000000000000000000000000000000000000000"
    );
    assert_eq!(resolved_zero, DEFAULT_LOCAL_FORK_FUNDED_SENDER);

    let custom_sender = "0x1111111111111111111111111111111111111111111111111111111111111111";
    assert_eq!(
        ParallaxForkRunner::resolve_funded_fork_sender(Some(custom_sender)),
        custom_sender
    );

    // DoS / unexpected abort classification (does NOT require execution_status == "SUCCESS")
    assert!(
        ParallaxForkRunner::classify_dos_or_abort_divergence(
            "FAILURE",
            Some("ARITHMETIC_ERROR in pool::calculate_swap_result"),
            Some("SUCCESS"),
            None,
        ),
        "arithmetic overflow/division-by-zero with patched SUCCESS must be classified as E2 divergence"
    );

    assert!(
        ParallaxForkRunner::classify_dos_or_abort_divergence(
            "FAILURE",
            Some("MoveAbort(MoveLocation { module: ModuleId { address: 0x1eab, name: Identifier(\"pool\") }, function: 4, instruction: 28 }, 1337)"),
            None,
            None,
        ),
        "unexpected protocol MoveAbort must be classified as E2 technical abort"
    );

    // Coupled patched-negative control reproducing the exact same failure -> FALSIFIED (false)
    assert!(
        !ParallaxForkRunner::classify_dos_or_abort_divergence(
            "FAILURE",
            Some("ARITHMETIC_ERROR in pool::calculate_swap_result"),
            Some("FAILURE"),
            Some("ARITHMETIC_ERROR in pool::calculate_swap_result"),
        ),
        "coupled patched-negative control echoing the same failure must be falsified"
    );

    // Benign guards must be rejected
    assert!(
        !ParallaxForkRunner::classify_dos_or_abort_divergence(
            "FAILURE",
            Some("MoveAbort in config::checked_package_version: E_WRONG_VERSION"),
            Some("SUCCESS"),
            None,
        ),
        "benign checked_package_version guard must not trigger false positive"
    );
}

#[test]
fn test_pkg33_net_balance_change_usd_extraction() {
    let sender = DEFAULT_LOCAL_FORK_FUNDED_SENDER;
    let events_with_balance_changes = vec![
        serde_json::json!({
            "kind": "balance_change",
            "address": sender,
            "coin_type": "0x2::sui::SUI",
            "amount": "-1000000000" // -1.0 SUI (-$3.20)
        }),
        serde_json::json!({
            "kind": "balance_change",
            "address": sender,
            "coin_type": "0xdba34672e30cb065b1f93e3ab55318768fd6fef66c15942c9f7cb846e2f900e7::usdc::USDC",
            "amount": "250000000" // +250.0 USDC (+$250.00)
        }),
    ];

    let net_usd = ParallaxForkRunner::extract_net_balance_change_usd_from_events(
        &events_with_balance_changes,
        Some(sender),
        3.20,
    );
    // +250.00 - 3.20 = 246.80 USD
    assert!(
        (net_usd - 246.80).abs() < 1e-4,
        "expected net balance change +246.80 USD, got {}",
        net_usd
    );

    // Equal-value swap must yield $0.00 net extraction
    let equal_swap_events = vec![
        serde_json::json!({
            "kind": "balance_change",
            "address": sender,
            "coin_type": "0x2::sui::SUI",
            "amount": "-10000000000" // -10.0 SUI (-$32.00)
        }),
        serde_json::json!({
            "kind": "balance_change",
            "address": sender,
            "coin_type": "0xdba34672e30cb065b1f93e3ab55318768fd6fef66c15942c9f7cb846e2f900e7::usdc::USDC",
            "amount": "32000000" // +32.0 USDC (+$32.00)
        }),
    ];
    let swap_usd = ParallaxForkRunner::extract_net_balance_change_usd_from_events(
        &equal_swap_events,
        Some(sender),
        3.20,
    );
    assert!(
        swap_usd.abs() < 1e-6,
        "equal-value swap must yield $0.00 net extraction, got {}",
        swap_usd
    );
}

#[test]
fn test_pkg33_shadow_root_resolution_and_prover_movy_precision_flags() {
    // 1. Dynamic SHADOW_*_ROOT resolvers
    let data_root = VmExecutionBridge::resolve_shadow_data_root();
    assert!(!data_root.is_empty());
    let compact_dirs = VmExecutionBridge::resolve_compact_snapshot_dirs();
    assert_eq!(compact_dirs.len(), 6);
    assert!(compact_dirs
        .iter()
        .any(|d| d.contains("cetus_clmm/output_latest")));

    let skry_args = VmExecutionBridge::build_skry_datalog_cpg_args(
        Path::new("sources/pool.move"),
        Some("Call"),
    );
    assert!(skry_args[0].ends_with("skry/src/main.py"));

    // 2. Sui-Prover precision flags
    let prover_opts = SuiProverRunOptions {
        functions: vec!["flash_swap".to_string()],
        modules: vec!["pool".to_string()],
        explain: true,
        split_paths: Some(4),
        use_array_theory: true,
        skip_fun_no_abort: true,
        timeout_secs: 90,
    };
    let prover_args = VmExecutionBridge::build_sui_prover_precision_args(
        Path::new("/tmp/spec_pkg"),
        Some(Path::new("/tmp/install_dir")),
        &prover_opts,
    );
    assert!(prover_args.contains(&"--explain".to_string()));
    assert!(prover_args.contains(&"--split-paths".to_string()));
    assert!(prover_args.contains(&"--use_array_theory".to_string()));
    assert!(prover_args.contains(&"--skip-fun-no-abort".to_string()));
    assert!(prover_args.contains(&"--functions".to_string()));
    assert!(prover_args.contains(&"flash_swap".to_string()));
    assert!(prover_args.contains(&"--modules".to_string()));
    assert!(prover_args.contains(&"pool".to_string()));

    // 3. Movy scope flags (--include-modules, --include-functions)
    let movy_opts = MovyExecutionOptions {
        rpc_endpoint: Some("http://127.0.0.1:9005".to_string()),
        checkpoint: Some(341_905_794),
        out_dir: Some(std::env::temp_dir().join("pkg33_movy_out")),
        include_modules: vec!["pool".to_string(), "math".to_string()],
        include_functions: vec!["flash_swap".to_string()],
        ..Default::default()
    };
    let movy_args = VmExecutionBridge::build_movy_cmd_args(
        MovySubcommand::SuiFuzz,
        Path::new("/tmp/cetus_clmm"),
        &movy_opts,
    )
    .expect("build_movy_cmd_args");
    assert!(movy_args.contains(&"--include-modules".to_string()));
    assert!(movy_args.contains(&"pool,math".to_string()));
    assert!(movy_args.contains(&"--include-functions".to_string()));
    assert!(movy_args.contains(&"flash_swap".to_string()));
}

#[test]
fn test_pkg33_non_tautological_companion_spec_generation_and_movy_closure_guard() {
    let tmp_dir = std::env::temp_dir().join(format!("pkg33_spec_test_{}", std::process::id()));
    let sources_dir = tmp_dir.join("sources");
    std::fs::create_dir_all(&sources_dir).expect("create temp package dir");
    std::fs::write(
        tmp_dir.join("Move.toml"),
        "[package]\nname = \"demo_pool\"\nedition = \"2024.beta\"\n\n[addresses]\ndemo_pool = \"0x0\"\n",
    )
    .expect("write Move.toml");
    std::fs::write(
        sources_dir.join("pool.move"),
        "module demo_pool::pool {\n    public fun calc_fee(amount: u64, rate: u64): u64 {\n        (amount * rate) / 10000\n    }\n}\n",
    )
    .expect("write pool.move");

    let spec_dir = VmExecutionBridge::generate_dynamic_companion_spec_package(
        &tmp_dir,
        "demo_pool",
        "pool",
        "calc_fee",
        "fee_bound_invariant",
        "fee calculation must remain bounded by input amount",
    )
    .expect("generate dynamic companion spec package");
    let spec_file = spec_dir
        .join("sources")
        .join("spec_fee_bound_invariant.move");
    let spec_content = std::fs::read_to_string(&spec_file).expect("read generated spec file");

    assert!(
        !spec_content.contains("ensures(result == result)"),
        "companion spec must NEVER emit tautological ensures(result == result)"
    );
    assert!(
        !spec_content.contains("ensures(true)"),
        "companion spec must NEVER emit tautological ensures(true)"
    );
    assert!(
        spec_content.contains("ensures(result > 0u64 && result <= amount)"),
        "fee function must emit non-tautological domain-grounded postcondition, got:\n{}",
        spec_content
    );

    let _ = std::fs::remove_dir_all(&tmp_dir);
    let _ = std::fs::remove_dir_all(&spec_dir);

    // Verify fail-closed transitive dependency closure guards in Movy static analysis sources
    let manifest_dir = Path::new(env!("CARGO_MANIFEST_DIR"));
    let repo_root = manifest_dir.parent().expect("repo root");
    let common_rs = std::fs::read_to_string(
        repo_root.join("external_frameworks/movy/crates/movy-static-analysis/src/sui/common.rs"),
    )
    .expect("read movy-static-analysis common.rs");
    assert!(
        common_rs.contains("fetch_compiled_module_with_linkage")
            && common_rs.contains("closure_gaps")
            && common_rs.contains("fail-closed before model.rs:1706"),
        "common.rs must enforce fail-closed transitive module closure before move-model builder"
    );

    let env_rs = std::fs::read_to_string(
        repo_root.join("external_frameworks/movy/crates/movy/src/sui/env.rs"),
    )
    .expect("read movy env.rs");
    assert!(
        env_rs.contains("extract_move_bytecode_module_dep_addresses")
            && env_rs.contains("ensure_static_analysis_transitive_closure"),
        "env.rs must extract bytecode MODULE_HANDLES and enforce transitive closure for static analysis"
    );
}
