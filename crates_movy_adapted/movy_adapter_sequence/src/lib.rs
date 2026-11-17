//! `movy_adapter_sequence`: Multi-Step PTB Sequence & Hot-Potato Result-Forwarding Engine.
//!
//! Provides type-directed PTB builder (`Result(i)` / `NestedResult(i, j)`)
//! and Pyth Pull-Oracle 4-step VAA verification sequence for Movy v0.0.4's `SequenceMutator`.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub enum PtbArgumentRef {
    Input(u16),
    Result(u16),
    NestedResult(u16, u16),
    GasCoinSplitFee(u64),
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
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

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub enum SequenceValidationError {
    UnconsumedHotPotato(String),
    MissingHotPotatoProducer(String),
    InvalidResultReference { step: u16, referenced_step: u16 },
    EmptySequence,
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
                PtbArgumentRef::GasCoinSplitFee(1),
                PtbArgumentRef::Input(clock_input_idx),
            ],
            produces_hot_potato: Some("pyth::hot_potato_vector::HotPotatoVector<PriceInfo>".to_string()),
            consumes_hot_potato: Some("pyth::hot_potato_vector::HotPotatoVector<PriceInfo>".to_string()),
        },
        PtbCommandStep {
            step_index: 3,
            package_id: pyth_pkg.to_string(),
            module_name: "hot_potato_vector".to_string(),
            function_name: "destroy".to_string(),
            type_arguments: vec![],
            arguments: vec![PtbArgumentRef::Result(2)],
            produces_hot_potato: None,
            consumes_hot_potato: Some("pyth::hot_potato_vector::HotPotatoVector<PriceInfo>".to_string()),
        },
    ]
}

/// Validates multi-hop suffix chaining ensuring complete hot-potato lifecycle and acyclic result references.
pub fn validate_multi_hop_suffix_chain(
    prefix: &[PtbCommandStep],
    suffix: &[PtbCommandStep],
) -> Result<usize, SequenceValidationError> {
    let mut combined: Vec<PtbCommandStep> = Vec::with_capacity(prefix.len() + suffix.len());
    combined.extend_from_slice(prefix);
    for (i, step) in suffix.iter().enumerate() {
        let mut s = step.clone();
        s.step_index = (prefix.len() + i) as u16;
        combined.push(s);
    }

    if combined.is_empty() {
        return Err(SequenceValidationError::EmptySequence);
    }

    let mut open_hot_potatoes: Vec<String> = Vec::new();

    for step in &combined {
        // Validate argument references
        for arg in &step.arguments {
            match arg {
                PtbArgumentRef::Result(idx) | PtbArgumentRef::NestedResult(idx, _) => {
                    if *idx >= step.step_index {
                        return Err(SequenceValidationError::InvalidResultReference {
                            step: step.step_index,
                            referenced_step: *idx,
                        });
                    }
                }
                PtbArgumentRef::Input(_) | PtbArgumentRef::GasCoinSplitFee(_) => {}
            }
        }

        // Validate hot potato consumption
        if let Some(ref consumed) = step.consumes_hot_potato {
            if let Some(pos) = open_hot_potatoes.iter().rposition(|hp| hp == consumed) {
                open_hot_potatoes.remove(pos);
            } else {
                return Err(SequenceValidationError::MissingHotPotatoProducer(consumed.clone()));
            }
        }

        // Track hot potato production
        if let Some(ref produced) = step.produces_hot_potato {
            open_hot_potatoes.push(produced.clone());
        }
    }

    if let Some(unconsumed) = open_hot_potatoes.into_iter().next() {
        return Err(SequenceValidationError::UnconsumedHotPotato(unconsumed));
    }

    Ok(combined.len())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_pyth_pull_oracle_ptb_prefix_structure() {
        let prefix = build_pyth_pull_oracle_ptb_prefix(
            "0xwormhole",
            "0xpyth",
            0, 1, 2, 3, 4,
        );
        assert_eq!(prefix.len(), 4);
        assert_eq!(prefix[0].function_name, "parse_and_verify");
        assert_eq!(prefix[0].produces_hot_potato.as_deref(), Some("wormhole::vaa::VAA"));
        assert_eq!(prefix[1].function_name, "create_price_infos_hot_potato");
        assert_eq!(prefix[2].function_name, "update_single_price_feed");
        assert_eq!(prefix[2].arguments.len(), 5);
        assert_eq!(prefix[2].arguments[3], PtbArgumentRef::GasCoinSplitFee(1));
        assert_eq!(prefix[3].function_name, "destroy");
        assert!(prefix[3].produces_hot_potato.is_none());

        // Prefix alone should validate cleanly (all hot potatoes consumed)
        let res = validate_multi_hop_suffix_chain(&prefix, &[]);
        assert!(res.is_ok());
        assert_eq!(res.unwrap(), 4);
    }

    #[test]
    fn test_suffix_chaining_valid_hot_potato_lifecycle() {
        let prefix = build_pyth_pull_oracle_ptb_prefix("0xw", "0xp", 0, 1, 2, 3, 4);
        let suffix = vec![
            PtbCommandStep {
                step_index: 4,
                package_id: "0xflash".to_string(),
                module_name: "flash".to_string(),
                function_name: "borrow_flash_loan".to_string(),
                type_arguments: vec![],
                arguments: vec![PtbArgumentRef::Input(5)],
                produces_hot_potato: Some("flash::Receipt".to_string()),
                consumes_hot_potato: None,
            },
            PtbCommandStep {
                step_index: 5,
                package_id: "0xflash".to_string(),
                module_name: "flash".to_string(),
                function_name: "repay_flash_loan".to_string(),
                type_arguments: vec![],
                arguments: vec![PtbArgumentRef::Result(4)],
                produces_hot_potato: None,
                consumes_hot_potato: Some("flash::Receipt".to_string()),
            },
        ];
        let res = validate_multi_hop_suffix_chain(&prefix, &suffix);
        assert!(res.is_ok());
        assert_eq!(res.unwrap(), 6);
    }

    #[test]
    fn test_suffix_chaining_unconsumed_hot_potato_fails() {
        let prefix = build_pyth_pull_oracle_ptb_prefix("0xw", "0xp", 0, 1, 2, 3, 4);
        let suffix = vec![
            PtbCommandStep {
                step_index: 4,
                package_id: "0xflash".to_string(),
                module_name: "flash".to_string(),
                function_name: "borrow_flash_loan".to_string(),
                type_arguments: vec![],
                arguments: vec![PtbArgumentRef::Input(5)],
                produces_hot_potato: Some("flash::Receipt".to_string()),
                consumes_hot_potato: None,
            },
            // Missing repay_flash_loan step!
        ];
        let res = validate_multi_hop_suffix_chain(&prefix, &suffix);
        assert!(matches!(res, Err(SequenceValidationError::UnconsumedHotPotato(hp)) if hp == "flash::Receipt"));
    }
}
