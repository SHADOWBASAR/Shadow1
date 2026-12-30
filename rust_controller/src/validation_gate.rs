//! Target-Isolation-Gate and Validation Gate for Project SHADOW.
//!
//! Enforces:
//! - Target-Isolation-Rule 1: Packages located in `packages/*_defensive_audit` or `packages/*_mock`
//!   are strictly classified as `CalibrationOnly`.
//! - Target-Isolation-Rule 2: Status `CONFIRMED` or `VIOLATION_CANDIDATE` is exclusively granted if
//!   the `package_digest` is in `sui_mainnet_live_registry.json` or source is under `external_frameworks/`.
//! - Target-Isolation-Rule 3: Non-security compiler lints (such as discarded `balance::join` returns)
//!   are rejected as `RejectedBenignLint` and downgraded to `PropertyStatus::InformationalLint`.

use serde::{Deserialize, Serialize};
use std::collections::HashSet;
use std::path::Path;

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub enum TargetIsolationVerdict {
    ConfirmedMainnet,
    ConfirmedExternalFramework,
    CalibrationOnly { reason: String },
    RejectedUnverifiedTarget { reason: String },
    RejectedBenignLint { reason: String },
}

/// Normalizes a Sui hex address/package ID to a canonical 64-character lowercase `0x`-prefixed hex string.
/// Returns `None` for empty strings, non-hex strings (e.g. `0xaftermath_mainnet`), or inputs exceeding 64 hex chars.
pub fn normalize_sui_address(raw: &str) -> Option<String> {
    let trimmed = raw.trim();
    let hex_body = trimmed
        .strip_prefix("0x")
        .or_else(|| trimmed.strip_prefix("0X"))?;
    if hex_body.is_empty()
        || hex_body.len() > 64
        || !hex_body.chars().all(|c| c.is_ascii_hexdigit())
    {
        return None;
    }
    Some(format!("0x{:0>64}", hex_body.to_ascii_lowercase()))
}

/// Verifies that a dynamically resolved target package path actually corresponds to `mission_protocol`
/// instead of silently falling back to `cetus_clmm` when a protocol directory (e.g. `haedal`, `kriya`, `nemo`)
/// does not exist under `move_targets/`.
pub fn verify_resolved_target_package_match(
    mission_protocol: &str,
    resolved_target_name: &str,
    resolved_package_path: &Path,
    explicit_cli_override_allowed: bool,
) -> Result<(), String> {
    if explicit_cli_override_allowed {
        if resolved_package_path.exists() {
            return Ok(());
        }
        return Err(format!(
            "TargetUnavailable: explicitly overridden package '{}' does not exist",
            resolved_package_path.display()
        ));
    }

    let proto_lc = mission_protocol.trim().to_ascii_lowercase();
    let target_lc = resolved_target_name.trim().to_ascii_lowercase();
    let path_lc = resolved_package_path
        .to_string_lossy()
        .replace('\\', "/")
        .to_ascii_lowercase();

    let is_cetus_mission = proto_lc.contains("cetus") || proto_lc.contains("triplet1");
    let resolved_to_cetus = path_lc.contains("cetus_clmm")
        || path_lc.ends_with("/cetus")
        || path_lc.contains("/cetus/")
        || path_lc.contains("cetus-clmm")
        || target_lc == "cetus_clmm";

    if !is_cetus_mission && resolved_to_cetus {
        return Err(format!(
            "TargetUnavailable: mission protocol '{}' silently fell back to '{}' (target_name='{}'); refusing cetus_clmm substitution",
            mission_protocol,
            resolved_package_path.display(),
            resolved_target_name
        ));
    }

    if !resolved_package_path.exists() {
        return Err(format!(
            "TargetUnavailable: target package path '{}' for mission protocol '{}' does not exist",
            resolved_package_path.display(),
            mission_protocol
        ));
    }

    // Also verify the resolved path matches at least one canonical token of mission_protocol
    let mut expected_tokens: Vec<String> = proto_lc
        .split(|c: char| !c.is_ascii_alphanumeric())
        .filter(|tok| {
            tok.len() >= 3
                && *tok != "prime"
                && *tok != "protocol"
                && *tok != "sui"
                && *tok != "clmm"
        })
        .map(|s| s.to_string())
        .collect();
    if proto_lc.contains("pyth")
        || proto_lc.contains("supra")
        || proto_lc.contains("switchboard")
        || proto_lc.contains("oracle")
    {
        expected_tokens.push("oracle".to_string());
    }
    if proto_lc.contains("navi") || proto_lc.contains("scallop") || proto_lc.contains("suilend") {
        expected_tokens.push("lending".to_string());
    }
    if !expected_tokens.is_empty() && !expected_tokens.iter().any(|tok| path_lc.contains(tok)) {
        return Err(format!(
            "TargetUnavailable: resolved package '{}' does not match mission protocol '{}' (expected one of {:?})",
            resolved_package_path.display(),
            mission_protocol,
            expected_tokens
        ));
    }

    Ok(())
}

#[derive(Debug, Clone)]
pub struct ValidationGate {
    pub live_packages: HashSet<String>,
}

impl Default for ValidationGate {
    fn default() -> Self {
        Self::new()
    }
}

impl ValidationGate {
    pub fn new() -> Self {
        let mut set = HashSet::new();
        // Canonical Sui mainnet verified packages (all 17 protocols + framework packages)
        set.insert("0x1".to_string());
        set.insert("0x2".to_string());
        set.insert("0xdee9".to_string());
        for &(_, digest, _, _, _) in crate::mission_filter::CANONICAL_17_PROTOCOL_GROUNDING {
            set.insert(digest.to_string());
        }
        Self { live_packages: set }
    }

    pub fn from_registry_file(path: &Path) -> Result<Self, String> {
        let content = std::fs::read_to_string(path).map_err(|e| e.to_string())?;
        let v: serde_json::Value = serde_json::from_str(&content).map_err(|e| e.to_string())?;
        let mut set = HashSet::new();
        if let Some(pkgs) = v.get("packages").and_then(|p| p.as_array()) {
            for p in pkgs {
                if let Some(id) = p.get("package_id").and_then(|s| s.as_str()) {
                    set.insert(id.to_string());
                }
            }
        }
        // Always include canonical framework packages
        set.insert("0x1".to_string());
        set.insert("0x2".to_string());
        set.insert("0xdee9".to_string());
        Ok(Self { live_packages: set })
    }

    pub fn evaluate_target(
        &self,
        source_path: &str,
        package_digest: &str,
        property_id: &str,
        assumptions: &[String],
    ) -> TargetIsolationVerdict {
        let sp = source_path.replace('\\', "/").to_lowercase();

        // Target-Isolation-Regel 1: Pfade mit packages/*_defensive_audit oder packages/*_mock zwingend als CalibrationOnly einstufen
        if sp.contains("packages/navi_prime_defensive_audit")
            || sp.contains("packages/navi_prime_mock")
            || sp.contains("packages/suilend_defensive_audit")
            || sp.contains("_mock")
            || sp.contains("_defensive_audit")
        {
            return TargetIsolationVerdict::CalibrationOnly {
                reason: format!(
                    "Target '{}' is an internal test/calibration harness or mock package",
                    source_path
                ),
            };
        }

        // Target-Isolation-Regel 3: balance::join oder StaticUncheckedReturn ohne Solvenzverlust als RejectedBenignLint
        if Self::is_benign_lint(property_id, assumptions) {
            return TargetIsolationVerdict::RejectedBenignLint {
                reason: "Discarded return value of balance::join is standard Move idiom (linear resource preservation guarantees full deposit credit). Rejected as non-security compiler lint.".to_string(),
            };
        }

        // Target-Isolation-Regel 2: Status CONFIRMED / VIOLATION_CANDIDATE nur wenn package_digest in live_packages oder in external_frameworks/
        if sp.contains("external_frameworks/") {
            return TargetIsolationVerdict::ConfirmedExternalFramework;
        }

        if let Some(norm_digest) = normalize_sui_address(package_digest) {
            let exact_match = self
                .live_packages
                .iter()
                .filter_map(|p| normalize_sui_address(p))
                .any(|norm_p| norm_p == norm_digest);
            if exact_match {
                return TargetIsolationVerdict::ConfirmedMainnet;
            }
        }

        TargetIsolationVerdict::RejectedUnverifiedTarget {
            reason: format!("Package digest '{}' not found in live registry and source path '{}' is not under external_frameworks/", package_digest, source_path),
        }
    }

    pub fn is_benign_lint(property_id: &str, assumptions: &[String]) -> bool {
        let pid = property_id.to_lowercase();
        assumptions.iter().any(|a| {
            let al = a.to_lowercase();
            al.contains("balance::join")
                || al.contains("staticuncheckedreturn")
                || al.contains("unused_value")
        }) || pid.contains("unchecked_return")
    }

    /// Evaluates all 8 `Phi_filter` Anti-False-Positive rules across Gates A–D (`PKG-72`):
    /// - Gate A (R1–R2): real `0xA11CEB0B` Move bytecode + live registry/external target (no `_mock`/`_defensive_audit`),
    ///   and rejects `*_for_testing`, `wit_table` pseudo-`InfiniteLoop`, and `balance::join` benign lints.
    /// - Gate B (R3–R4): `>= 2` disjoint solver families + 64-hex `formula_sha256` + Bayesian posterior `>= 0.9346`.
    /// - Gate C (R5–R6): `ConfirmedNonVacuous` + coupled `:9005` Patched-Negative-Control (`<= $0` or `UNSAT`).
    /// - Gate D (R7–R8): non-`AdminCap` entry + real `149`-byte Pyth `PriceInfoObject` hydration (`0` dummy VAAs) when oracle-dependent.
    pub fn evaluate_full_8_rule_phi_filter(
        &self,
        input: &FullGateEvaluationInput<'_>,
    ) -> FullGateEvaluationVerdict {
        let mut failed_rules: Vec<String> = Vec::new();
        let mut is_fp_rejection = false;

        // Rule 1 (Gate A): real 0xA11CEB0B bytecode magic (if supplied) + Target-Isolation live registry
        if let Some(bc) = input.bytecode_bytes {
            if bc.len() < 4 || bc[..4] != [0xa1, 0x1c, 0xeb, 0x0b] {
                failed_rules.push("R1_GATE_A_INVALID_MOVE_MAGIC_0xA11CEB0B".to_string());
                is_fp_rejection = true;
            }
        }
        let target_verdict = self.evaluate_target(
            input.source_path,
            input.package_digest,
            input.property_id,
            input.assumptions,
        );
        match target_verdict {
            TargetIsolationVerdict::ConfirmedMainnet
            | TargetIsolationVerdict::ConfirmedExternalFramework => {}
            TargetIsolationVerdict::CalibrationOnly { reason }
            | TargetIsolationVerdict::RejectedUnverifiedTarget { reason }
            | TargetIsolationVerdict::RejectedBenignLint { reason } => {
                failed_rules.push(format!("R1_GATE_A_TARGET_ISOLATION: {}", reason));
                is_fp_rejection = true;
            }
        }

        // Rule 2 (Gate A): reject *_for_testing, wit_table pseudo-InfiniteLoop, benign string/hex
        // PrecisionLoss formatting utilities (`string_tools::*`, `*_to_string`, `*_to_hexstring`,
        // `get_type_string`, `get_position_key`), and balance::join lints.
        let fn_lc = input.target_function.to_ascii_lowercase();
        let mod_lc = input.target_module.to_ascii_lowercase();
        let trace_lc = input.trace_text.to_ascii_lowercase();
        let prop_lc = input.property_id.to_ascii_lowercase();
        let is_precision_loss = prop_lc.contains("precision")
            || trace_lc.contains("precisionloss")
            || trace_lc.contains("precision_loss");
        let is_string_format_util = mod_lc.contains("string_tools")
            || fn_lc.ends_with("_to_string")
            || fn_lc.ends_with("_to_hexstring")
            || fn_lc == "get_type_string"
            || fn_lc == "get_position_key"
            || trace_lc.contains("string_tools::")
            || trace_lc.contains("u64_to_string")
            || trace_lc.contains("address_to_hexstring")
            || trace_lc.contains("u64_to_hexstring")
            || trace_lc.contains("get_type_string")
            || trace_lc.contains("get_position_key");
        if fn_lc.contains("_for_testing")
            || fn_lc.contains("mint_for_testing")
            || trace_lc.contains("mint_for_testing")
            || (mod_lc.contains("wit_table") && trace_lc.contains("infiniteloop"))
            || (trace_lc.contains("wit_table") && trace_lc.contains("pc=1"))
            || (is_precision_loss && is_string_format_util)
            || Self::is_benign_lint(input.property_id, input.assumptions)
        {
            failed_rules.push(
                "R2_GATE_A_TEST_HELPER_OR_WIT_TABLE_OR_STRING_PRECISION_OR_BENIGN_LINT".to_string(),
            );
            is_fp_rejection = true;
        }

        // Rule 3 (Gate B): >= 2 disjoint solver families + 64-hex formula_sha256
        let unique_families: HashSet<String> = input
            .disjoint_witness_families
            .iter()
            .map(|f| f.trim().to_ascii_lowercase())
            .filter(|f| !f.is_empty())
            .collect();
        let formula_hex = input
            .formula_sha256
            .trim()
            .strip_prefix("sha256:")
            .unwrap_or(input.formula_sha256.trim());
        let formula_valid =
            formula_hex.len() == 64 && formula_hex.chars().all(|c| c.is_ascii_hexdigit());
        if unique_families.len() < 2 || !formula_valid {
            failed_rules.push(format!(
                "R3_GATE_B_DISJOINT_FAMILIES_OR_FORMULA_SHA256 (families={}, formula_valid={})",
                unique_families.len(),
                formula_valid
            ));
        }

        // Rule 4 (Gate B): Bayesian 2-witness posterior >= 0.9346
        if !input.bayes_posterior.is_finite() || input.bayes_posterior < 0.9346 {
            failed_rules.push(format!(
                "R4_GATE_B_BAYES_POSTERIOR_BELOW_0_9346 ({:.6})",
                input.bayes_posterior
            ));
        }

        // Rule 5 (Gate C): ConfirmedNonVacuous
        if !input.confirmed_non_vacuous {
            failed_rules.push("R5_GATE_C_NOT_CONFIRMED_NON_VACUOUS".to_string());
        }

        // Rule 6 (Gate C): coupled Patched-Negative-Control <= $0 / UNSAT (reject NaN/Inf!)
        if !input.patched_control_executed {
            failed_rules.push("R6_GATE_C_PATCHED_CONTROL_NOT_EXECUTED".to_string());
        } else if !input.patched_control_clean
            || !input.patched_control_profit_usd.is_finite()
            || input.patched_control_profit_usd > 0.0
        {
            failed_rules.push(format!(
                "R6_GATE_C_PATCHED_CONTROL_REPRODUCED_FP (profit=${:.2})",
                input.patched_control_profit_usd
            ));
            is_fp_rejection = true;
        }

        // Rule 7 (Gate D): non-AdminCap / non-admin-only entry (unless substantiated misbound AdminCap ACL defect)
        let has_acl_provenance = input.is_misbound_admin_cap_acl_defect
            && (input.property_id.to_ascii_uppercase().contains("ACL")
                || input.property_id.to_ascii_uppercase().contains("CAP")
                || input.property_id.to_ascii_uppercase().contains("AUTH")
                || input.trace_text.to_ascii_lowercase().contains("misbound")
                || input.trace_text.to_ascii_lowercase().contains("acl")
                || input.trace_text.to_ascii_lowercase().contains("admincap")
                || input
                    .trace_text
                    .to_ascii_lowercase()
                    .contains("authorization"))
            && unique_families.len() >= 2
            && formula_valid;

        if input.is_admin_cap_only && !has_acl_provenance {
            failed_rules.push("R7_GATE_D_ADMIN_CAP_ONLY".to_string());
            is_fp_rejection = true;
        }

        // Rule 8 (Gate D): 149-byte Pyth PriceInfoObject hydration & 0 dummy VAAs when oracle-dependent
        if input.uses_dummy_vaa {
            failed_rules.push("R8_GATE_D_DUMMY_PYTH_VAA_FORBIDDEN".to_string());
            is_fp_rejection = true;
        }
        if input.requires_pyth_oracle && input.pyth_price_info_bcs_len != Some(149) {
            failed_rules.push(format!(
                "R8_GATE_D_PYTH_149B_HYDRATION_REQUIRED (len={:?})",
                input.pyth_price_info_bcs_len
            ));
        }

        let all_8_passed = failed_rules.is_empty();
        let net_usd = if input.net_extraction_usd.is_finite() {
            input.net_extraction_usd
        } else {
            0.0
        };
        let disposition = if all_8_passed && net_usd > 100.0 && input.verifier_signoff {
            "VERIFIED_E3".to_string()
        } else if all_8_passed {
            "VERIFIED_E2".to_string()
        } else if is_fp_rejection {
            "REJECTED_FP".to_string()
        } else {
            "UNPROVEN_E1".to_string()
        };

        FullGateEvaluationVerdict {
            all_8_rules_passed: all_8_passed,
            disposition,
            failed_rules,
            is_false_positive: is_fp_rejection,
        }
    }
}

/// Input bundle for the full 8-rule `Phi_filter` (Gates A–D, `PKG-72`).
#[derive(Debug, Clone)]
pub struct FullGateEvaluationInput<'a> {
    pub source_path: &'a str,
    pub package_digest: &'a str,
    pub property_id: &'a str,
    pub target_module: &'a str,
    pub target_function: &'a str,
    pub assumptions: &'a [String],
    pub trace_text: &'a str,
    pub bytecode_bytes: Option<&'a [u8]>,
    pub disjoint_witness_families: &'a [String],
    pub formula_sha256: &'a str,
    pub bayes_posterior: f64,
    pub confirmed_non_vacuous: bool,
    pub patched_control_executed: bool,
    pub patched_control_clean: bool,
    pub patched_control_profit_usd: f64,
    pub is_admin_cap_only: bool,
    pub requires_pyth_oracle: bool,
    pub pyth_price_info_bcs_len: Option<usize>,
    pub uses_dummy_vaa: bool,
    pub net_extraction_usd: f64,
    pub verifier_signoff: bool,
    pub is_technical_defect_witness: bool,
    pub is_misbound_admin_cap_acl_defect: bool,
}

/// Output verdict for `ValidationGate::evaluate_full_8_rule_phi_filter`.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub struct FullGateEvaluationVerdict {
    pub all_8_rules_passed: bool,
    pub disposition: String,
    pub failed_rules: Vec<String>,
    pub is_false_positive: bool,
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_validation_gate_mock_isolation() {
        let gate = ValidationGate::new();
        let verdict = gate.evaluate_target(
            "packages/navi_prime_mock/sources/market.move",
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            "PROP_01",
            &[],
        );
        match verdict {
            TargetIsolationVerdict::CalibrationOnly { reason } => {
                assert!(reason.contains("internal test/calibration harness or mock package"));
            }
            _ => panic!("Expected CalibrationOnly for mock package"),
        }
    }

    #[test]
    fn test_validation_gate_defensive_audit_isolation() {
        let gate = ValidationGate::new();
        let verdict = gate.evaluate_target(
            "packages/suilend_defensive_audit/sources/lending.move",
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            "PROP_01",
            &[],
        );
        match verdict {
            TargetIsolationVerdict::CalibrationOnly { reason } => {
                assert!(reason.contains("internal test/calibration harness or mock package"));
            }
            _ => panic!("Expected CalibrationOnly for defensive audit package"),
        }
    }

    #[test]
    fn test_validation_gate_benign_lint() {
        let gate = ValidationGate::new();
        let verdict = gate.evaluate_target(
            "sources/pool.move",
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            "PROP_01",
            &["warning: unused return value from balance::join".to_string()],
        );
        match verdict {
            TargetIsolationVerdict::RejectedBenignLint { reason } => {
                assert!(reason.contains("balance::join"));
            }
            _ => panic!("Expected RejectedBenignLint for balance::join assumption"),
        }

        let verdict2 = gate.evaluate_target(
            "sources/pool.move",
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            "CHECK_UNCHECKED_RETURN_VALUE",
            &[],
        );
        match verdict2 {
            TargetIsolationVerdict::RejectedBenignLint { .. } => {}
            _ => panic!("Expected RejectedBenignLint for unchecked_return property_id"),
        }
    }

    #[test]
    fn test_validation_gate_external_framework() {
        let gate = ValidationGate::new();
        let verdict = gate.evaluate_target(
            "external_frameworks/cetus/sources/clmm.move",
            "0xunknown_digest",
            "PROP_01",
            &[],
        );
        assert_eq!(verdict, TargetIsolationVerdict::ConfirmedExternalFramework);
    }

    #[test]
    fn test_validation_gate_confirmed_mainnet() {
        let gate = ValidationGate::new();
        let verdict = gate.evaluate_target(
            "sources/clmm.move",
            "0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb",
            "PROP_01",
            &[],
        );
        assert_eq!(verdict, TargetIsolationVerdict::ConfirmedMainnet);
    }

    #[test]
    fn test_validation_gate_rejected_unverified() {
        let gate = ValidationGate::new();
        let verdict = gate.evaluate_target(
            "sources/unverified.move",
            "0xbadcafe000000000000000000000000000000000000000000000000000000000",
            "PROP_01",
            &[],
        );
        match verdict {
            TargetIsolationVerdict::RejectedUnverifiedTarget { reason } => {
                assert!(reason.contains("not found in live registry"));
            }
            _ => panic!("Expected RejectedUnverifiedTarget for unknown digest"),
        }
    }
}
