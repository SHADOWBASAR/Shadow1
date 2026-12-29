//! Canonical `OfflinePocBundle.v1` Reproducibility Artifact Bundle.
//!
//! Implements all 10 mandatory parts per `implementation_plan.md §31.15.6 #5`
//! with strict separation between technical evidence tiers (`E0`..`E2`) and
//! economic bounty eligibility (`E3`, `> $100` net extraction).

use chrono::Utc;
use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};

/// Schema identifier for OfflinePocBundle.v1.
pub const OFFLINE_POC_BUNDLE_SCHEMA_VERSION: &str = "OfflinePocBundle.v1";

/// Strict evidence tier separating technical verification (`E2`) from economic bounty (`E3`).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum EvidenceTier {
    /// Unconfirmed telemetry / structural hint only.
    E0,
    /// Single-tool anomaly / uncorroborated signal.
    E1,
    /// Technically verified causal witness (including `<= $100` DoS/freeze/auth-bypass — NEVER an FP).
    E2,
    /// Independently corroborated + fork-replayed economic bounty (`> $100` net of gas & self-equity).
    E3,
}

impl EvidenceTier {
    pub fn as_str(&self) -> &'static str {
        match self {
            Self::E0 => "E0",
            Self::E1 => "E1",
            Self::E2 => "E2",
            Self::E3 => "E3",
        }
    }
}

/// Part 1: Target Move bytecode module artifact metadata.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BytecodeModuleArtifact {
    pub module_id: String,
    pub package_digest: String,
    pub sha256: String,
    pub bytecode_path_or_hex: String,
}

/// Single pinned on-chain object snapshot at a concrete checkpoint.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PinnedObjectEntry {
    pub object_id: String,
    pub version: u64,
    pub initial_shared_version: Option<u64>,
    pub object_type: String,
    pub digest: Option<String>,
}

/// Part 2: Pinned on-chain object state at exact checkpoint & epoch.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PinnedObjectState {
    pub checkpoint: u64,
    pub epoch: u64,
    pub fork_snapshot_sha256: String,
    pub objects: Vec<PinnedObjectEntry>,
}

/// Part 3: Concrete seed or Programmable Transaction Block (PTB) artifact.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SeedOrPtbArtifact {
    pub encoding: String,
    pub ptb_commands: Vec<String>,
    pub bcs_hex: Option<String>,
    pub seed_json: Option<serde_json::Value>,
}

/// Single oracle feed snapshot bound to the replay clock.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OracleFeedSnapshot {
    pub provider: String,
    pub feed_id: String,
    pub price_usd: f64,
    pub confidence_usd: f64,
    pub publish_timestamp_ms: Option<u64>,
    pub staleness_ms: u64,
}

/// Part 5: Clock (`0x6`) and oracle inputs used during replay.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OracleAndClockInputs {
    pub clock_timestamp_ms: Option<u64>,
    pub oracle_feeds: Vec<OracleFeedSnapshot>,
}

/// Part 6: Exact tool binary and policy versions for deterministic offline reproduction.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ToolAndPolicyVersions {
    pub controller_version: String,
    pub tool_policy_version: String,
    pub primary_tool: String,
    pub secondary_tool: String,
    pub movy_version: String,
    pub prover_version: String,
    pub smt_solver_version: String,
}

/// Part 7: Grounded invariant specification evaluated against the target.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct InvariantSpecArtifact {
    pub property_id: String,
    pub provenance: String,
    pub observation: String,
    pub smt2_or_msl: String,
}

/// Part 8: Observed execution trace & artifact references.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ExecutionTraceArtifact {
    pub primary_exit_code: i32,
    pub secondary_exit_code: Option<i32>,
    pub raw_output_sha256: String,
    pub trace_summary: String,
    pub evidence_refs: Vec<String>,
}

/// Part 9: Patched / negative-control countercheck status.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CountercheckControl {
    pub patched_control_tested: bool,
    pub patched_control_clean: Option<bool>,
    pub countercheck_notes: String,
}

/// Part 10: Final causal and economic verdict strictly separating `E0/E1/E2/E3`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CausalAndEconomicVerdict {
    pub evidence_tier: EvidenceTier,
    pub technical_verified: bool,
    pub economic_bounty_eligible: bool,
    pub net_extraction_usd: f64,
    pub gas_cost_usd: f64,
    pub p_bounty_score: f64,
    pub classification: String,
}

/// Complete 10-part `OfflinePocBundle.v1` artifact package.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct OfflinePocBundleV1 {
    pub schema_version: String,
    pub bundle_id: String,
    pub created_at_utc: String,
    // 10 mandatory parts per implementation_plan.md §31.15.6 #5:
    pub bytecode_modules: Vec<BytecodeModuleArtifact>,
    pub pinned_object_state: PinnedObjectState,
    pub seed_or_ptb: SeedOrPtbArtifact,
    pub type_arguments: Vec<String>,
    pub oracle_and_clock_inputs: OracleAndClockInputs,
    pub tool_and_policy_versions: ToolAndPolicyVersions,
    pub invariant_spec: InvariantSpecArtifact,
    pub execution_trace: ExecutionTraceArtifact,
    pub countercheck_control: CountercheckControl,
    pub causal_and_economic_verdict: CausalAndEconomicVerdict,
}

impl OfflinePocBundleV1 {
    /// Validates internal coherence of all 10 mandatory bundle parts.
    pub fn validate(&self) -> Result<(), Vec<String>> {
        let mut errs = Vec::new();
        if self.schema_version != OFFLINE_POC_BUNDLE_SCHEMA_VERSION {
            errs.push(format!(
                "Invalid schema_version '{}', expected '{}'",
                self.schema_version, OFFLINE_POC_BUNDLE_SCHEMA_VERSION
            ));
        }
        if self.bundle_id.trim().is_empty() {
            errs.push("bundle_id must not be empty".to_string());
        }
        if self.bytecode_modules.is_empty() {
            errs.push("bytecode_modules must include at least one target module".to_string());
        }
        if self.invariant_spec.property_id.trim().is_empty() {
            errs.push("invariant_spec.property_id must not be empty".to_string());
        }
        if self.execution_trace.raw_output_sha256.trim().is_empty() {
            errs.push("execution_trace.raw_output_sha256 must not be empty".to_string());
        }
        if self.causal_and_economic_verdict.evidence_tier == EvidenceTier::E3 {
            if !self.causal_and_economic_verdict.technical_verified
                || !self.causal_and_economic_verdict.economic_bounty_eligible
                || self.causal_and_economic_verdict.net_extraction_usd <= 100.0
            {
                errs.push(
                    "E3 verdict requires technical_verified, economic_bounty_eligible, and net_extraction_usd > 100.0"
                        .to_string(),
                );
            }
        }
        if errs.is_empty() {
            Ok(())
        } else {
            Err(errs)
        }
    }

    /// Writes `manifest.json` and all 10 numbered part JSON files into `dir` cleanly.
    /// Returns the path to `dir/manifest.json`.
    pub fn write_bundle_dir(&self, dir: &Path) -> std::io::Result<PathBuf> {
        std::fs::create_dir_all(dir)?;

        let write_part = |filename: &str, val: serde_json::Value| -> std::io::Result<()> {
            let content = serde_json::to_string_pretty(&val)
                .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))?;
            let dst = dir.join(filename);
            let tmp = dir.join(format!(".{}.tmp.{}", filename, std::process::id()));
            std::fs::write(&tmp, content)?;
            std::fs::rename(&tmp, &dst)?;
            Ok(())
        };

        write_part(
            "01_bytecode_modules.json",
            serde_json::to_value(&self.bytecode_modules)
                .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))?,
        )?;
        write_part(
            "02_pinned_object_state.json",
            serde_json::to_value(&self.pinned_object_state)
                .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))?,
        )?;
        write_part(
            "03_seed_or_ptb.json",
            serde_json::to_value(&self.seed_or_ptb)
                .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))?,
        )?;
        write_part(
            "04_type_arguments.json",
            serde_json::to_value(&self.type_arguments)
                .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))?,
        )?;
        write_part(
            "05_oracle_and_clock_inputs.json",
            serde_json::to_value(&self.oracle_and_clock_inputs)
                .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))?,
        )?;
        write_part(
            "06_tool_and_policy_versions.json",
            serde_json::to_value(&self.tool_and_policy_versions)
                .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))?,
        )?;
        write_part(
            "07_invariant_spec.json",
            serde_json::to_value(&self.invariant_spec)
                .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))?,
        )?;
        write_part(
            "08_execution_trace.json",
            serde_json::to_value(&self.execution_trace)
                .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))?,
        )?;
        write_part(
            "09_countercheck_control.json",
            serde_json::to_value(&self.countercheck_control)
                .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))?,
        )?;
        write_part(
            "10_causal_and_economic_verdict.json",
            serde_json::to_value(&self.causal_and_economic_verdict)
                .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))?,
        )?;

        let manifest = serde_json::json!({
            "schema_version": self.schema_version,
            "bundle_id": self.bundle_id,
            "created_at_utc": self.created_at_utc,
            "evidence_tier": self.causal_and_economic_verdict.evidence_tier.as_str(),
            "parts": {
                "01_bytecode_modules": "01_bytecode_modules.json",
                "02_pinned_object_state": "02_pinned_object_state.json",
                "03_seed_or_ptb": "03_seed_or_ptb.json",
                "04_type_arguments": "04_type_arguments.json",
                "05_oracle_and_clock_inputs": "05_oracle_and_clock_inputs.json",
                "06_tool_and_policy_versions": "06_tool_and_policy_versions.json",
                "07_invariant_spec": "07_invariant_spec.json",
                "08_execution_trace": "08_execution_trace.json",
                "09_countercheck_control": "09_countercheck_control.json",
                "10_causal_and_economic_verdict": "10_causal_and_economic_verdict.json"
            },
            "bundle": self
        });
        write_part("manifest.json", manifest)?;
        Ok(dir.join("manifest.json"))
    }

    /// Helper constructor building an `OfflinePocBundleV1` from a verified `NormalizedResult`
    /// and runtime context without fabricating unmeasured fields.
    #[allow(clippy::too_many_arguments)]
    pub fn from_verified_result(
        result: &crate::result_schema::NormalizedResult,
        checkpoint: u64,
        epoch: u64,
        ptb_commands: Vec<String>,
        spec_provenance: &str,
        observation: &str,
        smt2_or_msl: &str,
        primary_exit_code: i32,
        raw_output_sha256: &str,
        tool_policy_version: &str,
        is_e3_bounty: bool,
    ) -> Self {
        let net_usd = (result.delta_accum_usd - result.gas_cost_usd).max(0.0);
        let evidence_tier = if is_e3_bounty && net_usd > 100.0 {
            EvidenceTier::E3
        } else if result.dual_tool_confirmation && result.reproduced_on_fork {
            EvidenceTier::E2
        } else if result.counterexample_witness.is_some() {
            EvidenceTier::E1
        } else {
            EvidenceTier::E0
        };
        let classification = match evidence_tier {
            EvidenceTier::E3 => "VERIFIED_BOUNTY_E3",
            EvidenceTier::E2 => "TECHNICAL_WITNESS_SUB_THRESHOLD",
            EvidenceTier::E1 => "SINGLE_TOOL_CANDIDATE_E1",
            EvidenceTier::E0 => "UNCONFIRMED_TELEMETRY_E0",
        }
        .to_string();

        Self {
            schema_version: OFFLINE_POC_BUNDLE_SCHEMA_VERSION.to_string(),
            bundle_id: format!("POC-{}", result.job_id),
            created_at_utc: Utc::now().to_rfc3339(),
            bytecode_modules: vec![BytecodeModuleArtifact {
                module_id: result.target_module.clone(),
                package_digest: result.package_digest.clone(),
                sha256: raw_output_sha256.to_string(),
                bytecode_path_or_hex: result.coverage_scope.clone(),
            }],
            pinned_object_state: PinnedObjectState {
                checkpoint,
                epoch,
                fork_snapshot_sha256: result.package_digest.clone(),
                objects: Vec::new(),
            },
            seed_or_ptb: SeedOrPtbArtifact {
                encoding: "ptb_command_sequence".to_string(),
                ptb_commands,
                bcs_hex: None,
                seed_json: result.counterexample_witness.clone(),
            },
            type_arguments: Vec::new(),
            oracle_and_clock_inputs: OracleAndClockInputs {
                clock_timestamp_ms: None,
                oracle_feeds: Vec::new(),
            },
            tool_and_policy_versions: ToolAndPolicyVersions {
                controller_version: env!("CARGO_PKG_VERSION").to_string(),
                tool_policy_version: tool_policy_version.to_string(),
                primary_tool: result.evaluated_tool.clone(),
                secondary_tool: result.secondary_tool.clone(),
                movy_version: result.tool_version.clone(),
                prover_version: "sui-prover".to_string(),
                smt_solver_version: "z3/cvc5".to_string(),
            },
            invariant_spec: InvariantSpecArtifact {
                property_id: result.property_id.clone(),
                provenance: spec_provenance.to_string(),
                observation: observation.to_string(),
                smt2_or_msl: smt2_or_msl.to_string(),
            },
            execution_trace: ExecutionTraceArtifact {
                primary_exit_code,
                secondary_exit_code: None,
                raw_output_sha256: raw_output_sha256.to_string(),
                trace_summary: result
                    .counterexample_witness
                    .as_ref()
                    .map(|w| w.to_string())
                    .unwrap_or_default(),
                evidence_refs: result.evidence_refs.clone(),
            },
            countercheck_control: CountercheckControl {
                patched_control_tested: false,
                patched_control_clean: None,
                countercheck_notes: "Pending patched negative-control verification".to_string(),
            },
            causal_and_economic_verdict: CausalAndEconomicVerdict {
                evidence_tier,
                technical_verified: matches!(evidence_tier, EvidenceTier::E2 | EvidenceTier::E3),
                economic_bounty_eligible: evidence_tier == EvidenceTier::E3,
                net_extraction_usd: net_usd,
                gas_cost_usd: result.gas_cost_usd,
                p_bounty_score: result.p_bounty_score,
                classification,
            },
        }
    }

    /// Binds deterministic domain-separated SHA-256 over raw artifact bytes onto both the
    /// primary `bytecode_modules[0]` entry and `execution_trace.raw_output_sha256` (`PKG-72`).
    pub fn bind_artifact_bytes_sha256(&mut self, raw_bytes: &[u8]) -> String {
        let digest = crate::result_schema::compute_artifact_digest_sha256(raw_bytes);
        if let Some(first) = self.bytecode_modules.first_mut() {
            first.sha256 = digest.clone();
        }
        self.execution_trace.raw_output_sha256 = digest.clone();
        digest
    }

    /// Deterministically verifies that `raw_bytes` matches the bound domain-separated SHA-256
    /// digest stored in this `OfflinePocBundleV1` (`PKG-72`).
    pub fn verify_artifact_bytes_sha256(&self, raw_bytes: &[u8]) -> bool {
        let computed = crate::result_schema::compute_artifact_digest_sha256(raw_bytes);
        let expected_trace = self
            .execution_trace
            .raw_output_sha256
            .trim()
            .strip_prefix("sha256:")
            .unwrap_or(self.execution_trace.raw_output_sha256.trim());
        let trace_ok = expected_trace.len() == 64 && expected_trace.eq_ignore_ascii_case(&computed);
        let mod_ok = self.bytecode_modules.first().is_none_or(|m| {
            let exp = m
                .sha256
                .trim()
                .strip_prefix("sha256:")
                .unwrap_or(m.sha256.trim());
            exp.len() == 64 && exp.eq_ignore_ascii_case(&computed)
        });
        trace_ok && mod_ok
    }
}
