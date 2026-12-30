//! Integration tests for PKG-60/PKG-61: ABI Move parser, automatic `&TxContext`/`&mut TxContext`
//! stripping, and 2-step Producer->Consumer Multi-Command BCS `TransactionData::V1` PTB builder.

use shadow_rust_controller::parallax_fork::{
    AbiPtbMoveCallStep, MoveFunctionVisibility, ParallaxForkRunner,
    DEFAULT_LOCAL_FORK_FUNDED_SENDER,
};

#[test]
fn test_tx_context_param_type_detection_and_stripping() {
    assert!(ParallaxForkRunner::is_tx_context_param_type("&TxContext"));
    assert!(ParallaxForkRunner::is_tx_context_param_type(
        "&mut TxContext"
    ));
    assert!(ParallaxForkRunner::is_tx_context_param_type(
        "tx_context::TxContext"
    ));
    assert!(ParallaxForkRunner::is_tx_context_param_type(
        "&mut sui::tx_context::TxContext"
    ));
    assert!(ParallaxForkRunner::is_tx_context_param_type(
        "&0x2::tx_context::TxContext"
    ));
    assert!(ParallaxForkRunner::is_tx_context_param_type(
        "&mut 0x0000000000000000000000000000000000000000000000000000000000000002::tx_context::TxContext"
    ));

    assert!(!ParallaxForkRunner::is_tx_context_param_type("&Clock"));
    assert!(!ParallaxForkRunner::is_tx_context_param_type(
        "&mut PythState"
    ));
    assert!(!ParallaxForkRunner::is_tx_context_param_type("vector<u8>"));
    assert!(!ParallaxForkRunner::is_tx_context_param_type("u64"));

    let raw_params = [
        "&mut PythState",
        "vector<VAA>",
        "&Clock",
        "&mut sui::tx_context::TxContext",
    ];
    let stripped = ParallaxForkRunner::strip_tx_context_param_types(&raw_params);
    assert_eq!(stripped, vec!["&mut PythState", "vector<VAA>", "&Clock"]);
}

#[test]
fn test_strip_tx_context_call_args_prevents_arity_mismatch_in_seed_json() {
    let seed = serde_json::json!({
        "sender": DEFAULT_LOCAL_FORK_FUNDED_SENDER,
        "sequence": {
            "inputs": [
                {
                    "SharedObject": {
                        "id": "0x1f9310238ee9298fb703c3419030b35b22bb1cc37113e3bb5007c99aec79e5b8",
                        "initial_shared_version": 17589382,
                        "mutable": true
                    }
                },
                { "Pure": [0] },
                {
                    "SharedObject": {
                        "id": "0x0000000000000000000000000000000000000000000000000000000000000006",
                        "initial_shared_version": 1,
                        "mutable": false
                    }
                },
                { "Pure": [9, 9, 9, 9] }
            ],
            "commands": [
                {
                    "MoveCall": {
                        "package": "0x04e20ddf36af412a4096f9014f4a565af9e812db9a05cc40254846cf6ed0ad91",
                        "module": "pyth",
                        "function": "create_price_feeds",
                        "type_arguments": [],
                        "param_types": [
                            "&mut PythState",
                            "vector<VAA>",
                            "&Clock",
                            "&mut TxContext"
                        ],
                        "arguments": [
                            { "Input": 0 },
                            { "Input": 1 },
                            { "Input": 2 },
                            { "Input": 3 }
                        ]
                    }
                }
            ]
        }
    });

    let bcs = ParallaxForkRunner::build_unsigned_bcs_transaction_data_v1_from_seed_json(
        &serde_json::to_vec(&seed).unwrap(),
    )
    .expect("valid unsigned BCS TransactionData::V1");
    assert!(ParallaxForkRunner::is_structural_transaction_data_v1(&bcs));

    // Locate `create_price_feeds` in BCS and verify exact explicit argument count == 3 (Input(3) stripped!)
    let fn_needle = b"create_price_feeds";
    let fn_pos = bcs
        .windows(fn_needle.len())
        .position(|w| w == fn_needle)
        .expect("function name present in BCS");
    let after_fn = &bcs[fn_pos + fn_needle.len()..];
    // type_arguments len = 0x00, arguments len = 0x03, then Input(0), Input(1), Input(2)
    assert_eq!(after_fn[0], 0x00, "type_arguments count should be 0");
    assert_eq!(
        after_fn[1], 0x03,
        "explicit arguments count must be 3 after stripping &mut TxContext"
    );
    assert_eq!(
        &after_fn[2..11],
        &[0x01, 0x00, 0x00, 0x01, 0x01, 0x00, 0x01, 0x02, 0x00]
    );
}

#[test]
fn test_parse_move_module_abi_visibility_and_tx_context() {
    let move_src = r#"
    module switchboard_rule::rule {
        public fun set_price<CoinType>(
            request: &mut XOraclePriceUpdateRequest<CoinType>,
            aggregator: &Aggregator,
            clock: &Clock
        ) {
            assert_price_not_stale(100, clock);
        }

        fun assert_price_not_stale(updated_time: u64, clock: &Clock) {}

        public(package) fun internal_repay(amount: u64, ctx: &mut TxContext): u64 {
            amount
        }

        public entry fun flash_swap<A, B>(
            amount: u64,
            ctx: &mut sui::tx_context::TxContext
        ): (Balance<A>, Balance<B>, FlashSwapReceipt<A, B>) {
            abort 0
        }
    }
    "#;

    let fns = ParallaxForkRunner::parse_move_module_abi(move_src);
    assert_eq!(fns.len(), 4);

    assert_eq!(fns[0].module_name, "rule");
    assert_eq!(fns[0].function_name, "set_price");
    assert_eq!(fns[0].visibility, MoveFunctionVisibility::Public);
    assert!(fns[0].visibility.is_callable_from_ptb());
    assert_eq!(fns[0].type_params, vec!["CoinType"]);
    assert_eq!(fns[0].explicit_ptb_params.len(), 3);

    assert_eq!(fns[1].function_name, "assert_price_not_stale");
    assert_eq!(fns[1].visibility, MoveFunctionVisibility::Private);
    assert!(!fns[1].visibility.is_callable_from_ptb());

    assert_eq!(fns[2].function_name, "internal_repay");
    assert_eq!(fns[2].visibility, MoveFunctionVisibility::PublicPackage);
    assert!(!fns[2].visibility.is_callable_from_ptb());
    assert_eq!(fns[2].params.len(), 2);
    assert_eq!(fns[2].explicit_ptb_params.len(), 1);
    assert_eq!(fns[2].return_types, vec!["u64"]);

    assert_eq!(fns[3].function_name, "flash_swap");
    assert_eq!(fns[3].visibility, MoveFunctionVisibility::PublicEntry);
    assert!(fns[3].visibility.is_callable_from_ptb());
    assert_eq!(fns[3].type_params, vec!["A", "B"]);
    assert_eq!(fns[3].params.len(), 2);
    assert_eq!(fns[3].explicit_ptb_params.len(), 1);
    assert_eq!(
        fns[3].return_types,
        vec!["Balance<A>", "Balance<B>", "FlashSwapReceipt<A, B>"]
    );
}

#[test]
fn test_build_abi_multistep_ptb_threads_result_and_nested_result_with_txctx_stripped() {
    let inputs = vec![
        serde_json::json!({
            "SharedObject": {
                "id": "0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f",
                "initial_shared_version": 15793310,
                "mutable": false
            }
        }),
        serde_json::json!({ "Pure": [1, 0, 0, 0, 0, 0, 0, 0] }),
        serde_json::json!({
            "SharedObject": {
                "id": "0x0000000000000000000000000000000000000000000000000000000000000006",
                "initial_shared_version": 1,
                "mutable": false
            }
        }),
    ];

    let steps = vec![
        AbiPtbMoveCallStep {
            package_id: "0x260693ec785a6e6c9d81d58c7d2ff72f1288ae0fa6a9725abe05a6478b11f084"
                .to_string(),
            module: "pool".to_string(),
            function: "flash_swap".to_string(),
            type_arguments: vec!["0x2::sui::SUI".to_string(), "0x2::sui::SUI".to_string()],
            param_types: vec![
                "&GlobalConfig".to_string(),
                "u64".to_string(),
                "&Clock".to_string(),
                "&mut TxContext".to_string(),
            ],
            arguments: vec![
                serde_json::json!({ "Input": 0 }),
                serde_json::json!({ "Input": 1 }),
                serde_json::json!({ "Input": 2 }),
                serde_json::json!("&mut TxContext"),
            ],
        },
        AbiPtbMoveCallStep {
            package_id: "0x260693ec785a6e6c9d81d58c7d2ff72f1288ae0fa6a9725abe05a6478b11f084"
                .to_string(),
            module: "pool".to_string(),
            function: "repay_flash_swap".to_string(),
            type_arguments: vec!["0x2::sui::SUI".to_string(), "0x2::sui::SUI".to_string()],
            param_types: vec![
                "&GlobalConfig".to_string(),
                "Balance<0x2::sui::SUI>".to_string(),
                "Balance<0x2::sui::SUI>".to_string(),
                "FlashSwapReceipt<0x2::sui::SUI, 0x2::sui::SUI>".to_string(),
                "&TxContext".to_string(),
            ],
            arguments: vec![
                serde_json::json!({ "Input": 0 }),
                serde_json::json!({ "NestedResult": [0, 0] }),
                serde_json::json!({ "NestedResult": [0, 1] }),
                serde_json::json!({ "NestedResult": [0, 2] }),
                serde_json::json!({ "TxContext": true }),
            ],
        },
    ];

    let bcs = ParallaxForkRunner::build_abi_multistep_ptb_bcs(&inputs, &steps, None)
        .expect("2-step ABI multi-command PTB BCS should serialize");
    assert!(ParallaxForkRunner::is_structural_transaction_data_v1(&bcs));
    assert!(bcs.windows(b"flash_swap".len()).any(|w| w == b"flash_swap"));
    assert!(bcs
        .windows(b"repay_flash_swap".len())
        .any(|w| w == b"repay_flash_swap"));
    // Verify NestedResult(0, 2) wire bytes [0x03, 0x00, 0x00, 0x02, 0x00] are present in BCS
    let nested_0_2 = [0x03u8, 0x00, 0x00, 0x02, 0x00];
    assert!(
        bcs.windows(nested_0_2.len()).any(|w| w == nested_0_2),
        "NestedResult(0, 2) must be BCS-encoded for Command 1 consumer"
    );
}
