//! `movy_adapter_flash`: Flash-Loan & Multi-Pool Pre/Post Hook Synthesis for Movy v0.0.4.
//!
//! Absorbs Belobog's `sui-Replay-Fuzz` FlashAction/Hot-Potato sandwiching into Movy's
//! `PTBMutation` (`movy-fuzz/src/mutators/mutation/hooks.rs`) with `Result(i) -> Argument(j)`
//! forwarding across Cetus CLMM, DeepBook v3, Scallop, NAVI, and Suilend.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub enum FlashVenue {
    CetusClmm,
    DeepBookV3,
    ScallopMarket,
    NaviStorage,
    SuilendMainPool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FlashBracketHook {
    pub venue: FlashVenue,
    pub package_id: String,
    pub shared_pool_id: String,
    pub borrow_fn: String,
    pub repay_fn: String,
    pub hot_potato_type: String,
    pub coin_type_a: String,
    pub coin_type_b: Option<String>,
}

impl FlashBracketHook {
    /// Verified Mainnet Flash Bracket Catalog (Checkpoint 341,905,794).
    pub fn canonical_mainnet_brackets() -> Vec<Self> {
        vec![
            Self {
                venue: FlashVenue::CetusClmm,
                package_id: "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb".to_string(),
                shared_pool_id: "0x51e883ba7c0b566a26cbc8a94cd33eb0abd418a77cc1e60ad22fd9b1f29cd2ab".to_string(),
                borrow_fn: "pool::flash_swap".to_string(),
                repay_fn: "pool::repay_flash_swap".to_string(),
                hot_potato_type: "pool::FlashSwapReceipt".to_string(),
                coin_type_a: "0xdba34672e30cb065b1f93e3ab55318768fd6fef66c15942c9f7cb846e2f900e7::usdc::USDC".to_string(),
                coin_type_b: Some("0x2::sui::SUI".to_string()),
            },
            Self {
                venue: FlashVenue::DeepBookV3,
                package_id: "0x2c8d603bc51326b8c13cef9dd07031a408a48dddb541963357661df5d3204809".to_string(),
                shared_pool_id: "0xe05dafb5133bcffb8d59f4e12465dc0e9faeaa05e3e342a08fe135800e3e4407".to_string(),
                borrow_fn: "pool::borrow_flashloan_base".to_string(),
                repay_fn: "pool::return_flashloan_base".to_string(),
                hot_potato_type: "vault::FlashLoan".to_string(),
                coin_type_a: "0x2::sui::SUI".to_string(),
                coin_type_b: Some("0xdba34672e30cb065b1f93e3ab55318768fd6fef66c15942c9f7cb846e2f900e7::usdc::USDC".to_string()),
            },
            Self {
                venue: FlashVenue::ScallopMarket,
                package_id: "0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf".to_string(),
                shared_pool_id: "0xa757975255146dc9686aa823b7838b507f315d704f428cbadad2f4ea061939d9".to_string(),
                borrow_fn: "flash_loan::borrow_flash_loan".to_string(),
                repay_fn: "flash_loan::repay_flash_loan".to_string(),
                hot_potato_type: "reserve::FlashLoan".to_string(),
                coin_type_a: "0x2::sui::SUI".to_string(),
                coin_type_b: None,
            },
            Self {
                venue: FlashVenue::NaviStorage,
                package_id: "0xa99b8952d4f7d947e037650304d23794387ecd905758d2b9560c798b8922a4b1".to_string(),
                shared_pool_id: "0xbb4e2f4b6205c2e2a2db474dee0166ac3804050230497c416b83135037cef38e".to_string(),
                borrow_fn: "flash_loan::borrow".to_string(),
                repay_fn: "flash_loan::repay".to_string(),
                hot_potato_type: "flash_loan::Receipt".to_string(),
                coin_type_a: "0x2::sui::SUI".to_string(),
                coin_type_b: Some("0xdba34672e30cb065b1f93e3ab55318768fd6fef66c15942c9f7cb846e2f900e7::usdc::USDC".to_string()),
            },
            Self {
                venue: FlashVenue::SuilendMainPool,
                package_id: "0xf95b06141ed4a174f236945a106c61847125f71700b22460100ebb97906207ec".to_string(),
                shared_pool_id: "0x84030d26f9daaa260a9f5d1346fe0aa289873d6b1d6dbca4263720760ab5f381".to_string(),
                borrow_fn: "lending_market::flash_loan".to_string(),
                repay_fn: "lending_market::repay_flash_loan".to_string(),
                hot_potato_type: "lending_market::FlashLoanReceipt".to_string(),
                coin_type_a: "0x2::sui::SUI".to_string(),
                coin_type_b: Some("0xdba34672e30cb065b1f93e3ab55318768fd6fef66c15942c9f7cb846e2f900e7::usdc::USDC".to_string()),
            },
        ]
    }
}
