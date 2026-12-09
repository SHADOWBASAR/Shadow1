use std::{fmt::Display, str::FromStr};

use movy_types::input::{
    InputArgument, MoveAddress, MoveCall, MoveSequence, MoveSequenceCall, MoveStructTag,
    MoveTypeTag, SequenceArgument, SuiObjectInputArgument,
};
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, Hash, PartialEq, Eq)]
pub struct FlashWrapper {
    pub provider: FlashProvider,
    pub flash_coin: MoveStructTag,
    pub initial_flash_amount: u64,
}

impl FlashWrapper {
    pub fn new(provider: FlashProvider, flash_coin: MoveStructTag, initial_flash_amount: u64) -> Self {
        Self {
            provider,
            flash_coin,
            initial_flash_amount,
        }
    }

    pub fn from_venue(venue: &str, amount: u64) -> Option<Self> {
        let lower = venue.to_lowercase();
        let sui_coin = MoveStructTag::from_str("0x2::sui::SUI").ok()?;
        let usdc_coin = MoveStructTag::from_str("0xdba34672e30cb065b1f93e3ab55318768fd6fef66c15942c9f7cb846e2f900e7::usdc::USDC").ok()?;
        if lower.contains("cetus") {
            Some(Self::new(
                FlashProvider::Cetus {
                    package: MoveAddress::from_str("0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb").ok()?,
                    coin_a: MoveTypeTag::Struct(usdc_coin.clone()),
                    coin_b: MoveTypeTag::Struct(sui_coin.clone()),
                    global_config: SuiObjectInputArgument::immutable_from_address(MoveAddress::from_str("0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f").ok()?, 1),
                    pool: SuiObjectInputArgument::from_address(MoveAddress::from_str("0x51e883ba7c0b566a26cbc8a94cd33eb0abd418a77cc1e60ad22fd9b1f29cd2ab").ok()?),
                    clock: SuiObjectInputArgument::immutable_from_address(MoveAddress::from_str("0x6").ok()?, 1),
                },
                sui_coin,
                amount,
            ))
        } else if lower.contains("nemo") {
            let pkg_str = std::env::var("SHADOW_NEMO_PACKAGE").unwrap_or_else(|_| {
                "0x0a1a2add0df5da92dacc11df83559562e64480132bd596162acc4592061231e7".to_string()
            });
            let ver_str = std::env::var("SHADOW_NEMO_VERSION").unwrap_or_else(|_| {
                "0x0a1a2add0df5da92dacc11df83559562e64480132bd596162acc4592061231e8".to_string()
            });
            let py_state_str = std::env::var("SHADOW_NEMO_PY_STATE").unwrap_or_else(|_| {
                "0x0a1a2add0df5da92dacc11df83559562e64480132bd596162acc4592061231e7".to_string()
            });
            Some(Self::new(
                FlashProvider::Nemo {
                    package: MoveAddress::from_str(&pkg_str).ok()?,
                    coin: MoveTypeTag::Struct(sui_coin.clone()),
                    version: SuiObjectInputArgument::immutable_from_address(
                        MoveAddress::from_str(&ver_str).ok()?,
                        1,
                    ),
                    py_state: SuiObjectInputArgument::from_address(
                        MoveAddress::from_str(&py_state_str).ok()?,
                    ),
                    clock: SuiObjectInputArgument::immutable_from_address(MoveAddress::from_str("0x6").ok()?, 1),
                },
                sui_coin,
                amount,
            ))
        } else if lower.contains("deepbook") {
            Some(Self::new(
                FlashProvider::DeepBookV3 {
                    package: MoveAddress::from_str("0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809").ok()?,
                    base_coin: MoveTypeTag::Struct(sui_coin.clone()),
                    quote_coin: MoveTypeTag::Struct(usdc_coin),
                    pool: SuiObjectInputArgument::from_address(MoveAddress::from_str("0xe05dafb5133bcffb8d59f4e12465dc0e9faeaa05e3e342a08fe135800e3e4407").ok()?),
                    balance_manager: None,
                },
                sui_coin,
                amount,
            ))
        } else if lower.contains("scallop") {
            Some(Self::new(
                FlashProvider::Scallop {
                    package: MoveAddress::from_str("0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf").ok()?,
                    pool: SuiObjectInputArgument::from_address(MoveAddress::from_str("0xa757975255146dc9686aa823b7838b507f315d704f428cbadad2f4ea061939d9").ok()?),
                },
                sui_coin,
                amount,
            ))
        } else if lower.contains("suilend") {
            Some(Self::new(
                FlashProvider::Suilend {
                    package: MoveAddress::from_str("0xf95b06141ed4a174f239417323bde3f209b972f5930d8521ea38a52aff3a6ddf").ok()?,
                    pool: SuiObjectInputArgument::from_address(MoveAddress::from_str("0x84030d26f9daaa260a9f5d1346fe0aa289873d6b1d6dbca4263720760ab5f381").ok()?),
                },
                sui_coin,
                amount,
            ))
        } else if lower.contains("navi") {
            Some(Self::new(
                FlashProvider::Navi {
                    package: MoveAddress::from_str("0xa99b8952d4f7d947ea77fe0ecdcc9e5fc0bcab2841d6e2a5aa00c3044e5544b5").ok()?,
                    pool: SuiObjectInputArgument::from_address(MoveAddress::from_str("0xbb4e2f4b6205c2e2a2db474dee0166ac3804050230497c416b83135037cef38e").ok()?),
                },
                sui_coin,
                amount,
            ))
        } else {
            None
        }
    }

    pub fn package_address(&self) -> MoveAddress {
        match &self.provider {
            FlashProvider::Cetus { package, .. }
            | FlashProvider::Nemo { package, .. }
            | FlashProvider::DeepBookV3 { package, .. }
            | FlashProvider::Scallop { package, .. }
            | FlashProvider::Navi { package, .. }
            | FlashProvider::Suilend { package, .. } => *package,
        }
    }

    pub fn object_addresses(&self) -> Vec<MoveAddress> {
        match &self.provider {
            FlashProvider::Cetus {
                global_config,
                pool,
                clock,
                ..
            } => vec![
                MoveAddress::from(global_config.id()),
                MoveAddress::from(pool.id()),
                MoveAddress::from(clock.id()),
            ],
            FlashProvider::Nemo {
                version,
                py_state,
                clock,
                ..
            } => vec![
                MoveAddress::from(version.id()),
                MoveAddress::from(py_state.id()),
                MoveAddress::from(clock.id()),
            ],
            FlashProvider::DeepBookV3 {
                pool,
                balance_manager,
                ..
            } => {
                let mut objs = vec![MoveAddress::from(pool.id())];
                if let Some(bm) = balance_manager {
                    objs.push(MoveAddress::from(bm.id()));
                }
                objs
            }
            FlashProvider::Scallop { pool, .. }
            | FlashProvider::Navi { pool, .. }
            | FlashProvider::Suilend { pool, .. } => vec![MoveAddress::from(pool.id())],
        }
    }
}

impl Display for FlashWrapper {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_fmt(format_args!(
            "Flash(source={}, coin={}, initial_amount={})",
            &self.provider, self.flash_coin, self.initial_flash_amount
        ))
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, Hash, PartialEq, Eq)]
pub enum FlashProvider {
    Cetus {
        package: MoveAddress,
        coin_a: MoveTypeTag,
        coin_b: MoveTypeTag,
        global_config: SuiObjectInputArgument,
        pool: SuiObjectInputArgument,
        clock: SuiObjectInputArgument,
    },
    Nemo {
        package: MoveAddress,
        coin: MoveTypeTag,
        version: SuiObjectInputArgument,
        py_state: SuiObjectInputArgument,
        clock: SuiObjectInputArgument,
    },
    DeepBookV3 {
        package: MoveAddress,
        base_coin: MoveTypeTag,
        quote_coin: MoveTypeTag,
        pool: SuiObjectInputArgument,
        balance_manager: Option<SuiObjectInputArgument>,
    },
    Scallop {
        package: MoveAddress,
        pool: SuiObjectInputArgument,
    },
    Navi {
        package: MoveAddress,
        pool: SuiObjectInputArgument,
    },
    Suilend {
        package: MoveAddress,
        pool: SuiObjectInputArgument,
    },
}

impl Display for FlashProvider {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Cetus {
                package,
                coin_a,
                coin_b,
                global_config,
                pool,
                clock: _,
            } => f.write_fmt(format_args!(
                "Cetus(package={}, coins={}/{}, config={}, pool={})",
                package,
                coin_a,
                coin_b,
                global_config.id(),
                pool.id()
            )),
            Self::Nemo {
                package,
                coin,
                version,
                py_state,
                clock: _,
            } => f.write_fmt(format_args!(
                "Nemo(package={}, coin={}, version={}, py_state={})",
                package,
                coin,
                version.id(),
                py_state.id()
            )),
            Self::DeepBookV3 { package, pool, .. } => f.write_fmt(format_args!(
                "DeepBookV3(package={}, pool={})", package, pool.id()
            )),
            Self::Scallop { package, pool } => f.write_fmt(format_args!(
                "Scallop(package={}, pool={})", package, pool.id()
            )),
            Self::Navi { package, pool } => f.write_fmt(format_args!(
                "Navi(package={}, pool={})", package, pool.id()
            )),
            Self::Suilend { package, pool } => f.write_fmt(format_args!(
                "Suilend(package={}, pool={})", package, pool.id()
            )),
        }
    }
}

fn shift_sequence_arg(arg: &mut SequenceArgument, input_offset: u16, cmd_offset: u16) {
    match arg {
        SequenceArgument::GasCoin => {}
        SequenceArgument::Input(i) => *i = i.saturating_add(input_offset),
        SequenceArgument::Result(i) => *i = i.saturating_add(cmd_offset),
        SequenceArgument::NestedResult(i, _sub) => *i = i.saturating_add(cmd_offset),
    }
}

fn shift_existing_commands(commands: &mut [MoveSequenceCall], input_offset: u16, cmd_offset: u16) {
    for cmd in commands.iter_mut() {
        match cmd {
            MoveSequenceCall::Call(mc) => {
                for arg in &mut mc.arguments {
                    shift_sequence_arg(arg, input_offset, cmd_offset);
                }
            }
            MoveSequenceCall::TransferObjects(args, dest) => {
                for arg in args.iter_mut() {
                    shift_sequence_arg(arg, input_offset, cmd_offset);
                }
                shift_sequence_arg(dest, input_offset, cmd_offset);
            }
            MoveSequenceCall::SplitCoins(coin, amounts) => {
                shift_sequence_arg(coin, input_offset, cmd_offset);
                for arg in amounts.iter_mut() {
                    shift_sequence_arg(arg, input_offset, cmd_offset);
                }
            }
            MoveSequenceCall::MergeCoins(coin, sources) => {
                shift_sequence_arg(coin, input_offset, cmd_offset);
                for arg in sources.iter_mut() {
                    shift_sequence_arg(arg, input_offset, cmd_offset);
                }
            }
            MoveSequenceCall::MakeMoveVec(_, args) => {
                for arg in args.iter_mut() {
                    shift_sequence_arg(arg, input_offset, cmd_offset);
                }
            }
            MoveSequenceCall::Upgrade(_, _, _, ticket) => {
                shift_sequence_arg(ticket, input_offset, cmd_offset);
            }
            MoveSequenceCall::Publish(_, _) => {}
        }
    }
}

pub const MIN_VALID_PYTH_VAA_BYTES: usize = 64;

pub fn decode_pyth_vaa_bytes(raw: &str) -> Vec<u8> {
    let trimmed = raw.trim();
    if trimmed.is_empty() {
        return Vec::new();
    }
    let hex_candidate = trimmed.strip_prefix("0x").unwrap_or(trimmed);
    if !hex_candidate.is_empty()
        && hex_candidate.len() % 2 == 0
        && hex_candidate.bytes().all(|b| b.is_ascii_hexdigit())
    {
        if let Ok(bytes) = const_hex::decode(hex_candidate) {
            return bytes;
        }
    }
    trimmed.as_bytes().to_vec()
}

/// Returns `true` only when `raw` decodes to at least `MIN_VALID_PYTH_VAA_BYTES` (64 bytes),
/// rejecting 8-byte dummy headers like `"504e415501000000"`.
pub fn is_valid_pyth_vaa_bytes(raw: &str) -> bool {
    decode_pyth_vaa_bytes(raw).len() >= MIN_VALID_PYTH_VAA_BYTES
}

pub const CANONICAL_WORMHOLE_PKG: &str =
    "0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad76de9a3fb6a";
pub const CANONICAL_PYTH_PKG_CANDIDATES: &[&str] = &[
    "0x04e20ddf36af412a4096f9014f4a565af9e812db9a05cc40254846cf6ed0ad91",
    "0x8d97f1cd6ac663735be08d1d2b6d02a159e711586461306ce60a2b7a6a565a9e",
    "0xefbfd064480777699fd9c557a5804d72ace7bc82661fdc8d1f1a44ea6d92ee10",
    "0x04e20dd46d1e7ec813cb95026b3ea40408a7ac71dc734baa5279b20160d3a9dd",
];

pub fn resolve_pyth_package_address(meta: &crate::meta::FuzzMetadata) -> Option<MoveAddress> {
    for raw in CANONICAL_PYTH_PKG_CANDIDATES {
        if let Ok(addr) = MoveAddress::from_str(raw)
            && (meta.get_package_metadata(&addr).is_some()
                || meta.get_original_package_metadata(&addr).is_some())
        {
            return Some(addr);
        }
    }
    None
}

fn build_pyth_prefix_commands_with_pkg(pyth_pkg: MoveAddress) -> [MoveSequenceCall; 4] {
    let wormhole_pkg = MoveAddress::from_str(CANONICAL_WORMHOLE_PKG).unwrap_or_default();
    let price_info_struct = MoveStructTag::from_str(&format!(
        "{}::price_info::PriceInfo",
        pyth_pkg
    ))
    .unwrap_or_else(|_| {
        MoveStructTag::from_str(
            "0x04e20ddf36af412a4096f9014f4a565af9e812db9a05cc40254846cf6ed0ad91::price_info::PriceInfo",
        )
        .expect("valid default pyth PriceInfo struct tag")
    });

    let cmd0 = MoveSequenceCall::Call(MoveCall {
        module_id: wormhole_pkg,
        module_name: "vaa".to_string(),
        function: "parse_and_verify".to_string(),
        type_arguments: vec![],
        arguments: vec![
            SequenceArgument::Input(0),
            SequenceArgument::Input(1),
            SequenceArgument::Input(2),
        ],
    });

    let cmd1 = MoveSequenceCall::Call(MoveCall {
        module_id: pyth_pkg,
        module_name: "pyth".to_string(),
        function: "create_price_infos_hot_potato".to_string(),
        type_arguments: vec![],
        arguments: vec![
            SequenceArgument::Input(3),
            SequenceArgument::Result(0),
            SequenceArgument::Input(2),
        ],
    });

    let cmd2 = MoveSequenceCall::Call(MoveCall {
        module_id: pyth_pkg,
        module_name: "pyth".to_string(),
        function: "update_single_price_feed".to_string(),
        type_arguments: vec![],
        arguments: vec![
            SequenceArgument::Input(3),
            SequenceArgument::Result(1),
            SequenceArgument::Input(4),
            SequenceArgument::GasCoin,
            SequenceArgument::Input(2),
        ],
    });

    let cmd3 = MoveSequenceCall::Call(MoveCall {
        module_id: pyth_pkg,
        module_name: "hot_potato_vector".to_string(),
        function: "destroy".to_string(),
        type_arguments: vec![MoveTypeTag::Struct(price_info_struct)],
        arguments: vec![SequenceArgument::Result(2)],
    });

    [cmd0, cmd1, cmd2, cmd3]
}

fn build_pyth_prefix_commands() -> [MoveSequenceCall; 4] {
    let pyth_pkg = MoveAddress::from_str(CANONICAL_PYTH_PKG_CANDIDATES[0]).unwrap_or_default();
    build_pyth_prefix_commands_with_pkg(pyth_pkg)
}

/// Inject Pyth 4-Step Pull-Oracle PTB Prefix to ensure fresh price feed before DeFi entrypoints.
pub fn inject_pyth_pull_oracle_ptb_prefix(sequence: &mut MoveSequence) {
    shift_existing_commands(&mut sequence.commands, 0, 4);
    let cmds = build_pyth_prefix_commands();
    sequence.commands.splice(0..0, cmds);
}

/// Prepend Pyth 4-Step Pull-Oracle PTB Prefix using an explicit resolved Pyth package address
/// along with its 5 canonical input arguments (`wormhole_state`, `vaa_bytes`, `clock`, `pyth_state`,
/// `price_info`) while shifting any pre-existing `Input` and `Result` references safely.
pub fn inject_pyth_pull_oracle_ptb_prefix_with_vaa_and_pkg(
    sequence: &mut MoveSequence,
    vaa_hex_or_raw: &str,
    pyth_pkg: MoveAddress,
) {
    let decoded_vaa = decode_pyth_vaa_bytes(vaa_hex_or_raw);
    if decoded_vaa.len() < MIN_VALID_PYTH_VAA_BYTES {
        tracing::warn!(
            "Rejecting invalid Pyth VAA payload ({} bytes < {} minimum; e.g. 8-byte dummy header); skipping 4-step Pyth PTB prefix injection",
            decoded_vaa.len(),
            MIN_VALID_PYTH_VAA_BYTES
        );
        return;
    }

    let wormhole_state_tag = MoveStructTag::from_str(
        "0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad76de9a3fb6a::state::State",
    )
    .expect("valid wormhole state tag");
    let clock_tag = MoveStructTag::from_str("0x2::clock::Clock").expect("valid clock tag");
    let pyth_state_tag = MoveStructTag::from_str(&format!("{}::state::State", pyth_pkg))
        .unwrap_or_else(|_| {
            MoveStructTag::from_str(
                "0x04e20ddf36af412a4096f9014f4a565af9e812db9a05cc40254846cf6ed0ad91::state::State",
            )
            .expect("valid pyth state tag")
        });
    let price_info_tag =
        MoveStructTag::from_str(&format!("{}::price_info::PriceInfoObject", pyth_pkg))
            .unwrap_or_else(|_| {
                MoveStructTag::from_str(
                    "0x04e20ddf36af412a4096f9014f4a565af9e812db9a05cc40254846cf6ed0ad91::price_info::PriceInfoObject",
                )
                .expect("valid price info tag")
            });

    let vaa_bytes = decoded_vaa
        .into_iter()
        .map(InputArgument::U8)
        .collect::<Vec<_>>();

    let prefix_inputs = [
        InputArgument::Object(
            MoveTypeTag::Struct(wormhole_state_tag),
            SuiObjectInputArgument::shared_object(
                MoveAddress::from_str("0xaeab97f96cf9877fee2883315d459552b2b921edc16d7ceac6eab944dd88919c")
                    .unwrap_or_default(),
                1,
                false,
            ),
        ),
        InputArgument::Vector(MoveTypeTag::U8, vaa_bytes),
        InputArgument::Object(
            MoveTypeTag::Struct(clock_tag),
            SuiObjectInputArgument::shared_object(
                MoveAddress::from_str("0x6").unwrap_or_default(),
                1,
                false,
            ),
        ),
        InputArgument::Object(
            MoveTypeTag::Struct(pyth_state_tag),
            SuiObjectInputArgument::shared_object(
                MoveAddress::from_str("0x1f9310238ee9298fb703c3419030b35b22bb1cc37113e3bb5007c99aec79e5b8")
                    .unwrap_or_default(),
                1,
                false,
            ),
        ),
        InputArgument::Object(
            MoveTypeTag::Struct(price_info_tag),
            SuiObjectInputArgument::from_address(
                MoveAddress::from_str("0x801dbc2f0053d34734814b2d6df491ce7807a725fe9a01ad74a07e9c51396c37")
                    .unwrap_or_default(),
            ),
        ),
    ];

    shift_existing_commands(&mut sequence.commands, prefix_inputs.len() as u16, 4);
    sequence.inputs.splice(0..0, prefix_inputs);
    sequence
        .commands
        .splice(0..0, build_pyth_prefix_commands_with_pkg(pyth_pkg));
}

/// Prepend Pyth 4-Step Pull-Oracle PTB Prefix along with its 5 canonical input arguments
/// (`wormhole_state`, `vaa_bytes`, `clock`, `pyth_state`, `price_info`) while shifting
/// any pre-existing `Input` and `Result` references safely.
pub fn inject_pyth_pull_oracle_ptb_prefix_with_vaa(sequence: &mut MoveSequence, vaa_hex_or_raw: &str) {
    let pyth_pkg = MoveAddress::from_str(CANONICAL_PYTH_PKG_CANDIDATES[0]).unwrap_or_default();
    inject_pyth_pull_oracle_ptb_prefix_with_vaa_and_pkg(sequence, vaa_hex_or_raw, pyth_pkg);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_from_venue_supports_all_canonical_venues_including_nemo() {
        assert!(matches!(
            FlashWrapper::from_venue("cetus", 1000).map(|w| w.provider),
            Some(FlashProvider::Cetus { .. })
        ));
        assert!(matches!(
            FlashWrapper::from_venue("nemo", 1000).map(|w| w.provider),
            Some(FlashProvider::Nemo { .. })
        ));
        let nemo = FlashWrapper::from_venue("nemo", 1000).expect("nemo flash wrapper");
        let cetus = FlashWrapper::from_venue("cetus", 1000).expect("cetus flash wrapper");
        let deepbook = FlashWrapper::from_venue("deepbook", 1000).expect("deepbook flash wrapper");
        assert_ne!(nemo.package_address(), deepbook.package_address());
        assert_ne!(nemo.package_address(), cetus.package_address());
        let clock_addr = MoveAddress::from_str("0x6").unwrap();
        for obj in nemo.object_addresses() {
            if obj == clock_addr {
                continue;
            }
            assert!(!cetus.object_addresses().contains(&obj), "nemo must not reuse cetus objects");
            assert!(!deepbook.object_addresses().contains(&obj), "nemo must not reuse deepbook objects");
        }
        assert!(matches!(
            FlashWrapper::from_venue("suilend", 1000).map(|w| w.provider),
            Some(FlashProvider::Suilend { .. })
        ));
        assert!(matches!(
            FlashWrapper::from_venue("deepbook", 1000).map(|w| w.provider),
            Some(FlashProvider::DeepBookV3 { .. })
        ));
        assert!(matches!(
            FlashWrapper::from_venue("scallop", 1000).map(|w| w.provider),
            Some(FlashProvider::Scallop { .. })
        ));
        assert!(matches!(
            FlashWrapper::from_venue("navi", 1000).map(|w| w.provider),
            Some(FlashProvider::Navi { .. })
        ));
        assert!(FlashWrapper::from_venue("unknown_venue", 1000).is_none());
    }

    #[test]
    fn test_inject_pyth_prefix_with_vaa_shifts_existing_args() {
        let mut seq = MoveSequence {
            inputs: vec![InputArgument::U64(42)],
            commands: vec![MoveSequenceCall::Call(MoveCall {
                module_id: MoveAddress::two(),
                module_name: "pool".to_string(),
                function: "swap".to_string(),
                type_arguments: vec![],
                arguments: vec![SequenceArgument::Input(0), SequenceArgument::Result(0)],
            })],
        };
        let valid_vaa = format!("0x504e4155{}", "ab".repeat(64));
        inject_pyth_pull_oracle_ptb_prefix_with_vaa(&mut seq, &valid_vaa);
        assert_eq!(seq.inputs.len(), 6);
        assert_eq!(seq.commands.len(), 5);
        match &seq.commands[4] {
            MoveSequenceCall::Call(mc) => {
                assert_eq!(mc.arguments, vec![SequenceArgument::Input(5), SequenceArgument::Result(4)]);
            }
            other => panic!("unexpected command: {:?}", other),
        }
    }

    #[test]
    fn test_inject_pyth_prefix_rejects_short_dummy_vaa() {
        for dummy in ["504e415501000000", "0xdeadbeef", ""] {
            assert!(!is_valid_pyth_vaa_bytes(dummy));
            let mut seq = MoveSequence {
                inputs: vec![InputArgument::U64(42)],
                commands: vec![MoveSequenceCall::Call(MoveCall {
                    module_id: MoveAddress::two(),
                    module_name: "pool".to_string(),
                    function: "swap".to_string(),
                    type_arguments: vec![],
                    arguments: vec![SequenceArgument::Input(0), SequenceArgument::Result(0)],
                })],
            };
            inject_pyth_pull_oracle_ptb_prefix_with_vaa(&mut seq, dummy);
            assert_eq!(seq.inputs.len(), 1, "dummy VAA '{}' must not mutate inputs", dummy);
            assert_eq!(seq.commands.len(), 1, "dummy VAA '{}' must not inject commands", dummy);
        }
    }
}
