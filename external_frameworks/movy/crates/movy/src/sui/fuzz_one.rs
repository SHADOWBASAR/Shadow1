use std::path::PathBuf;

use clap::Args;
use color_eyre::eyre::eyre;
use movy_fuzz::operations::sui_test::{self, ReportTraceMode};
use movy_sui::{lcov::LineCoverageMap, rpc::grpc::SuiGrpcArg};
use movy_types::error::MovyError;
use serde::{Deserialize, Serialize};

use crate::sui::{
    env::{FuzzTargetArgs, SuiTargetArgs},
    prepare::prepare_fuzz_context,
    utils::{MovyInitRoles, RngSeed, SuiOnchainArguments},
};

#[derive(Args, Clone, Debug, Serialize, Deserialize)]
pub struct SuiFuzzOneArgs {
    #[clap(flatten)]
    pub roles: MovyInitRoles,
    #[arg(
        short,
        long,
        help = "rpc to use (priority: --rpc > MOVY_SUI_RPC_URL > public mainnet gRPC default). Local fork execution / replay / patched-control path.",
        env = "MOVY_SUI_RPC_URL",
        default_value = "https://fullnode.mainnet.sui.io"
    )]
    pub rpc: SuiGrpcArg,
    #[clap(flatten)]
    pub seed: RngSeed,
    #[arg(
        short,
        long,
        help = "Print the execution trace for each generated test case"
    )]
    pub trace: bool,
    #[arg(short, long, help = "Enable GraphQL during deployment")]
    pub graphql_deployment: bool,
    #[clap(flatten)]
    pub onchain: SuiOnchainArguments,
    #[clap(flatten)]
    pub target: SuiTargetArgs,
    #[clap(flatten)]
    pub filters: FuzzTargetArgs,
    #[arg(long, help = "Write line coverage in lcov format to this file")]
    pub lcov: Option<PathBuf>,
}

impl SuiFuzzOneArgs {
    pub async fn run(self) -> Result<(), MovyError> {
        let prepared = prepare_fuzz_context(
            &self.roles,
            &self.rpc,
            &self.seed,
            self.graphql_deployment,
            &self.onchain,
            &self.target,
            &self.filters,
        )
        .await?;
        let lcov_map = self
            .lcov
            .as_ref()
            .map(|_| {
                LineCoverageMap::for_locals_with_package_ids(
                    self.target.locals.as_deref().unwrap_or_default(),
                    true,
                    &prepared.meta.target_packages,
                    &self.target.isolation.without_extra_sources(),
                )?
                .ok_or_else(|| {
                    MovyError::from(eyre!("--lcov requires at least one --locals package"))
                })
            })
            .transpose()?;
        let report = sui_test::test(
            prepared.env,
            prepared.meta,
            self.trace,
            ReportTraceMode::Full,
            lcov_map,
            Default::default(),
            Default::default(),
        )?;
        report.render_human(self.trace);
        // Mirror the embedded LCOV to the on-disk path; same string
        // movy embedded in the report.
        if let (Some(path), Some(lcov_text)) = (self.lcov.as_ref(), report.lcov.as_deref()) {
            tokio::fs::write(path, lcov_text).await.map_err(|e| {
                MovyError::from(eyre!("failed to write lcov {}: {e}", path.display()))
            })?;
        }
        // `sui fuzz-one` reports each target function's outcome honestly and
        // only treats a genuine oracle crash as a finding that keeps the
        // non-zero exit contract. A `SequenceBuildFailure` (no valid call
        // sequence could be built) or an `ExecutionFailure` such as
        // `CommandArgumentError::TypeMismatch` (the generated arguments did
        // not match the callee's parameter types, e.g.
        // `0x04e20ddf…::batch_price_attestation::deserialize`) is an expected
        // input/target property of fuzzing an on-chain target, not a target
        // bug. Those are classified and printed, never converted into a hard
        // crash/panic path. `--machine-output` lives on `sui test`; this path
        // stays human-only.
        let mut first_finding: Option<String> = None;
        for entry in &report.functions {
            let line = format_fuzz_one_outcome(&entry.function, &entry.outcome);
            println!("{line}");
            if matches!(
                entry.outcome,
                movy_types::test_report::Outcome::OracleCrash { .. }
            ) {
                first_finding.get_or_insert(line);
            }
        }
        if let Some(finding) = first_finding {
            return Err(eyre!("oracle crash: {finding}").into());
        }
        Ok(())
    }
}

/// Render one `sui fuzz-one` per-function outcome line.
///
/// The classification is deliberately honest: `ok` for a clean run,
/// `input-error` for a sequence/argument-type problem (an input/target
/// mismatch, not a finding), and `oracle-crash` for a real oracle finding.
/// `input-error` lines never fail the command; only `oracle-crash` does.
fn format_fuzz_one_outcome(function: &str, outcome: &movy_types::test_report::Outcome) -> String {
    use movy_types::test_report::Outcome;
    match outcome {
        Outcome::Ok => format!("ok {function}"),
        Outcome::SequenceBuildFailure => {
            format!("input-error {function}: unable to construct a test sequence")
        }
        Outcome::ExecutionFailure { status_debug, .. } => {
            format!("input-error {function}: execution failed (status: {status_debug})")
        }
        Outcome::OracleCrash { reason, .. } => format!(
            "oracle-crash {function}: {}",
            reason.as_deref().unwrap_or("<no reason>")
        ),
    }
}

#[cfg(test)]
mod tests {
    use super::format_fuzz_one_outcome;
    use movy_types::test_report::Outcome;

    // Negative test: the observed `batch_price_attestation::deserialize`
    // `CommandArgumentError::TypeMismatch` is an input/target error and must
    // be classified as such, never as an oracle finding.
    #[test]
    fn type_mismatch_execution_failure_is_classified_as_input_error() {
        let outcome = Outcome::ExecutionFailure {
            status_debug: "Failure { error: CommandArgumentError { arg_idx: 0, kind: TypeMismatch }, command: Some(3) }".to_string(),
            sequence: String::new(),
            trace: None,
        };
        let line = format_fuzz_one_outcome(
            "0x04e20ddf36af412a4096f9014f4a565af9e812db9a05cc40254846cf6ed0ad91::batch_price_attestation::deserialize",
            &outcome,
        );
        assert!(line.starts_with("input-error "), "{line}");
        assert!(!line.starts_with("oracle-crash"), "{line}");
    }

    #[test]
    fn sequence_build_failure_is_classified_as_input_error() {
        let line = format_fuzz_one_outcome("0x1::m::f", &Outcome::SequenceBuildFailure);
        assert!(line.starts_with("input-error "), "{line}");
    }

    #[test]
    fn oracle_crash_is_classified_as_finding() {
        let outcome = Outcome::OracleCrash {
            reason: Some("boom".to_string()),
            sequence: String::new(),
            trace: None,
        };
        let line = format_fuzz_one_outcome("0x1::m::f", &outcome);
        assert!(line.starts_with("oracle-crash "), "{line}");
        assert!(line.contains("boom"), "{line}");
    }
}
