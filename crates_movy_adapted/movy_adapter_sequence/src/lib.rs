//! `movy_adapter_sequence`: Multi-Step PTB Sequence & Hot-Potato Result-Forwarding Engine.
//!
//! Bridges Belobog's `move-Graph` Type-Directed PTB Builder (`Result(i)` / `NestedResult(i, j)`)
//! and Pyth Pull-Oracle 4-step VAA verification sequence into Movy v0.0.4's `SequenceMutator`.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub enum PtbArgumentRef {
    Input(u16),
    Result(u16),
    NestedResult(u16, u16),
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PtbCommandStep {
    pub step_index: u16,
    pub package_id: String,
    pub module_name: String,
    pub function_name: String,
    pub type_arguments: Vec<String>,
    pub arguments: Vec<PtbArgumentRef>,
    pub produces_hot_potato: Option<String>,
    pub consumes_hot_potato: Option<String>,
}

/// Builds the canonical 4-step Pyth Pull-Oracle PTB prefix (`https://hermes.pyth.network`)
/// before invoking downstream DeFi protocol entrypoints (NAVI, Suilend, Scallop, Cetus).
pub fn build_pyth_pull_oracle_ptb_prefix(
    wormhole_pkg: &str,
    pyth_pkg: &str,
    vaa_bytes_input_idx: u16,
    wormhole_state_input_idx: u16,
    pyth_state_input_idx: u16,
    price_info_obj_input_idx: u16,
    clock_input_idx: u16,
) -> Vec<PtbCommandStep> {
    vec![
        PtbCommandStep {
            step_index: 0,
            package_id: wormhole_pkg.to_string(),
            module_name: "vaa".to_string(),
            function_name: "parse_and_verify".to_string(),
            type_arguments: vec![],
            arguments: vec![
                PtbArgumentRef::Input(wormhole_state_input_idx),
                PtbArgumentRef::Input(vaa_bytes_input_idx),
                PtbArgumentRef::Input(clock_input_idx),
            ],
            produces_hot_potato: Some("wormhole::vaa::VAA".to_string()),
            consumes_hot_potato: None,
        },
        PtbCommandStep {
            step_index: 1,
            package_id: pyth_pkg.to_string(),
            module_name: "pyth".to_string(),
            function_name: "create_price_infos_hot_potato".to_string(),
            type_arguments: vec![],
            arguments: vec![
                PtbArgumentRef::Input(pyth_state_input_idx),
                PtbArgumentRef::Result(0),
                PtbArgumentRef::Input(clock_input_idx),
            ],
            produces_hot_potato: Some("pyth::hot_potato_vector::HotPotatoVector<PriceInfo>".to_string()),
            consumes_hot_potato: Some("wormhole::vaa::VAA".to_string()),
        },
        PtbCommandStep {
            step_index: 2,
            package_id: pyth_pkg.to_string(),
            module_name: "pyth".to_string(),
            function_name: "update_single_price_feed".to_string(),
            type_arguments: vec![],
            arguments: vec![
                PtbArgumentRef::Input(pyth_state_input_idx),
                PtbArgumentRef::Result(1),
                PtbArgumentRef::Input(price_info_obj_input_idx),
                PtbArgumentRef::Input(clock_input_idx),
            ],
            produces_hot_potato: Some("pyth::hot_potato_vector::HotPotatoVector<PriceInfo>".to_string()),
            consumes_hot_potato: Some("pyth::hot_potato_vector::HotPotatoVector<PriceInfo>".to_string()),
        },
        PtbCommandStep {
            step_index: 3,
            package_id: pyth_pkg.to_string(),
            module_name: "price_info".to_string(),
            function_name: "destroy".to_string(),
            type_arguments: vec![],
            arguments: vec![PtbArgumentRef::Result(2)],
            produces_hot_potato: None,
            consumes_hot_potato: Some("pyth::hot_potato_vector::HotPotatoVector<PriceInfo>".to_string()),
        },
    ]
}
