use std::{fmt::Display, str::FromStr};

use movy_types::input::{MoveAddress, MoveStructTag, MoveTypeTag, SuiObjectInputArgument};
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
                    global_config: SuiObjectInputArgument::from_address(MoveAddress::from_str("0xdaa46292632c3c4d8f31f23ea0f9b36a28ff3677e9684980e4438403a67a3d8f").ok()?),
                    pool: SuiObjectInputArgument::from_address(MoveAddress::from_str("0x51e883ba7c0b566a26cbc8a94cd33eb0abd418a77cc1e60ad22fd9b1f29cd2ab").ok()?),
                    clock: SuiObjectInputArgument::from_address(MoveAddress::from_str("0x6").ok()?),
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
                    package: MoveAddress::from_str("0xf95b06141ed4a174f236945a106c61847125f71700b22460100ebb97906207ec").ok()?,
                    pool: SuiObjectInputArgument::from_address(MoveAddress::from_str("0x84030d26f9daaa260a9f5d1346fe0aa289873d6b1d6dbca4263720760ab5f381").ok()?),
                },
                sui_coin,
                amount,
            ))
        } else {
            Some(Self::new(
                FlashProvider::Navi {
                    package: MoveAddress::from_str("0xa99b8952d4f7d947e037650304d23794387ecd905758d2b9560c798b8922a4b1").ok()?,
                    pool: SuiObjectInputArgument::from_address(MoveAddress::from_str("0xbb4e2f4b6205c2e2a2db474dee0166ac3804050230497c416b83135037cef38e").ok()?),
                },
                sui_coin,
                amount,
            ))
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

/// Inject Pyth 4-Step Pull-Oracle PTB Prefix to ensure fresh price feed before DeFi entrypoints.
pub fn inject_pyth_pull_oracle_ptb_prefix(sequence: &mut movy_types::input::MoveSequence) {
    use movy_types::input::{MoveAddress, MoveCall, MoveSequenceCall, SequenceArgument};

    let wormhole_pkg = MoveAddress::from_str("0x5306f64e312b581766351c07af79c72fcb1cd25147157fdc2f8ad76de9a3fb6a").unwrap_or_default();
    let pyth_pkg = MoveAddress::from_str("0x04e20dd46d1e7ec813cb95026b3ea40408a7ac71dc734baa5279b20160d3a9dd").unwrap_or_default();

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
            SequenceArgument::Input(2),
        ],
    });

    let cmd3 = MoveSequenceCall::Call(MoveCall {
        module_id: pyth_pkg,
        module_name: "price_info".to_string(),
        function: "destroy".to_string(),
        type_arguments: vec![],
        arguments: vec![SequenceArgument::Result(2)],
    });

    sequence.commands.splice(0..0, vec![cmd0, cmd1, cmd2, cmd3]);
}
