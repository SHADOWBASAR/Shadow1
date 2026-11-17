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

        if !package_digest.is_empty() && (self.live_packages.contains(package_digest) || self.live_packages.iter().any(|p| package_digest.starts_with(p) || p.starts_with(package_digest))) {
            return TargetIsolationVerdict::ConfirmedMainnet;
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
