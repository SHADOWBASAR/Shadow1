//! Target-Isolation-Gate and Validation Gate for Project SHADOW.
//!
//! Enforces:
//! - Target-Isolation-Rule 1: Packages located in `packages/*_defensive_audit` or `packages/*_mock`
//!   are strictly classified as `CalibrationOnly`.
//! - Target-Isolation-Rule 2: Status `CONFIRMED` or `VIOLATION_CANDIDATE` is exclusively granted if
//!   the `package_digest` is in `sui_mainnet_live_registry.json` or source is under `external_frameworks/`.
//! - Target-Isolation-Rule 3: Non-security compiler lints (such as discarded `balance::join` returns)
//!   are rejected as `RejectedBenignLint` and downgraded to `PropertyStatus::InformationalLint`.

use std::collections::HashSet;
use std::path::Path;
use serde::{Deserialize, Serialize};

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
    if hex_body.is_empty() || hex_body.len() > 64 || !hex_body.chars().all(|c| c.is_ascii_hexdigit()) {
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
        .filter(|tok| tok.len() >= 3 && *tok != "prime" && *tok != "protocol" && *tok != "sui" && *tok != "clmm")
        .map(|s| s.to_string())
        .collect();
    if proto_lc.contains("pyth") || proto_lc.contains("supra") || proto_lc.contains("switchboard") || proto_lc.contains("oracle") {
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
        // Canonical Sui mainnet verified packages from sui_mainnet_live_registry.json
        set.insert("0x1".to_string());
        set.insert("0x2".to_string());
        set.insert("0xdee9".to_string());
        set.insert("0x1eabed72c53feb3805120a081dc15963c204dc8d091542592abaf7a35689b2fb".to_string());
        set.insert("0xd899cf7d2b5db716bd2cf55599fb0d5ee38a3061e7b6bb6eebf73fa5bc4c81ca".to_string());
        set.insert("0xefe8b36d5b2e43728cc323298626b83177803521d195cfb11e15b910e892fddf".to_string());
        set.insert("0xce7ff77a83ea0cb6fd39bd8748e2ec89a3f41e8efdc3f4eb123e0ca37b184db2".to_string());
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
                reason: format!("Target '{}' is an internal test/calibration harness or mock package", source_path),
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
            al.contains("balance::join") || al.contains("staticuncheckedreturn") || al.contains("unused_value")
        }) || pid.contains("unchecked_return")
    }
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
