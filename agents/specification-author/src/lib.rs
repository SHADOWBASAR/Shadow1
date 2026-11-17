//! Specification Author Agent Module: Synthesizes PropertySpec, #[ext(spec(prove))] & Concolic Oracles.
use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct AuthoredSpecBundle {
    pub property_id: String,
    pub move_2024_prover_spec: String,
    pub certora_cvlm_rule: String,
    pub concolic_oracle_harness: String,
    pub pyth_hermes_ptb_prefix: String,
}

pub struct SpecificationAuthor;

impl SpecificationAuthor {
    pub fn build_pyth_hermes_ptb_prefix(feed_id: &str) -> String {
        format!(
            "// 4-Step Pyth Hermes Pull PTB Prefix\n\
             let vaa_ticket = wormhole::vaa::parse_and_verify(wormhole_state, vaa_bytes, clock);\n\
             let hot_potatoes = pyth::pyth::create_price_infos_hot_potato(pyth_state, vaa_ticket, clock);\n\
             let price_info = pyth::pyth::update_single_price_feed(pyth_state, hot_potatoes, x\"{feed_id}\", clock);\n\
             pyth::hot_potato_vector::destroy(hot_potatoes);"
        )
    }

    pub fn synthesize_spec(
        property_id: &str,
        module_name: &str,
        function_name: &str,
        defect_kind: &str,
    ) -> AuthoredSpecBundle {
        let move_2024_prover_spec = format!(
            "module {module_name} {{\n\
             \x20   #[ext(spec(prove))]\n\
             \x20   spec {function_name} {{\n\
             \x20       pragma verify = true;\n\
             \x20       // Formal invariant for {defect_kind}\n\
             \x20       ensures !aborts_if;\n\
             \x20   }}\n\
             }}"
        );

        let certora_cvlm_rule = format!(
            "rule invariant_{property_id}(env e) {{\n\
             \x20   // CVLM rule for {defect_kind}\n\
             \x20   require e.block.timestamp > 0;\n\
             \x20   assert {module_name}_{function_name}_postcondition(), \"Defect {defect_kind} detected\";\n\
             }}"
        );

        let concolic_oracle_harness = format!(
            "module 0xdeadbeef::spec_oracle_{property_id} {{\n\
             \x20   public fun verify_execution_invariant(success: bool) {{\n\
             \x20       if (!success) {{\n\
             \x20           0xdeadbeef::oracle::crash_because(19260817);\n\
             \x20       }}\n\
             \x20   }}\n\
             }}"
        );

        let pyth_hermes_ptb_prefix = Self::build_pyth_hermes_ptb_prefix("e62df6c8b4a85fe1a67db44dc12de5db330f7ac66b72dc658afedf0f4a415b43");

        AuthoredSpecBundle {
            property_id: property_id.to_string(),
            move_2024_prover_spec,
            certora_cvlm_rule,
            concolic_oracle_harness,
            pyth_hermes_ptb_prefix,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_spec_synthesis_oracle_and_msl() {
        let bundle = SpecificationAuthor::synthesize_spec(
            "M1_ORACLE_LAG",
            "cetus::pool",
            "swap",
            "M1OracleLagWindow",
        );

        assert_eq!(bundle.property_id, "M1_ORACLE_LAG");
        assert!(bundle.move_2024_prover_spec.contains("#[ext(spec(prove))]"));
        assert!(bundle.move_2024_prover_spec.contains("pragma verify = true;"));
        assert!(bundle.certora_cvlm_rule.contains("rule invariant_M1_ORACLE_LAG"));
        assert!(bundle.concolic_oracle_harness.contains("0xdeadbeef::oracle::crash_because(19260817)"));
    }

    #[test]
    fn test_pyth_hermes_prefix_generation() {
        let prefix = SpecificationAuthor::build_pyth_hermes_ptb_prefix("feed1234");
        assert!(prefix.contains("wormhole::vaa::parse_and_verify"));
        assert!(prefix.contains("pyth::pyth::create_price_infos_hot_potato"));
        assert!(prefix.contains("pyth::pyth::update_single_price_feed"));
        assert!(prefix.contains("pyth::hot_potato_vector::destroy"));
        assert!(prefix.contains("feed1234"));
    }
}
