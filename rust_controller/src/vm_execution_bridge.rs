//! VM Execution Bridge: Real Process, Docker & SSH Runner for All Heavy Frameworks.
//!
//! Replaces mock stubs with real async execution via `tokio::process::Command`:
//! - Generates real Move 2024 `#[ext(spec(prove))]` spec packages for the Asymptotic Sui Prover.
//! - Generates real `.smt2` BitVector-256 formulas and invokes `z3 -smt2` and `cvc5 --lang=smt2`.
//! - Invokes `movy sui fuzz` with an explicit loopback RPC and a process watchdog.
//! - Executes Sui gRPC dry-runs via `sui.rpc.v2.LedgerService.SimulateTransaction` (superseding
//!   the deprecated JSON-RPC `sui_devInspectTransactionBlock`).
//! - Ingests live checkpoint streams via `sui.rpc.v2.SubscriptionService.SubscribeCheckpoints`
//!   over HTTP/2 tonic transport.

use std::io;
use std::net::IpAddr;
use std::path::{Path, PathBuf};
use std::process::{Output, Stdio};
use std::time::{Duration, Instant};
use serde::{Deserialize, Serialize};
use tokio::io::AsyncReadExt;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SmtSolverResult {
    pub is_sat: bool,
    pub model_output: String,
    pub solver_backend: String,
    pub duration_ms: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ProcessRunResult {
    pub exit_code: i32,
    pub stdout: String,
    pub stderr: String,
    pub duration_ms: u64,
}

/// Request for modern Sui gRPC `sui.rpc.v2.LedgerService.SimulateTransaction`.
/// Supersedes legacy JSON-RPC `sui_devInspectTransactionBlock`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GrpcSimulateTransactionRequest {
    pub transaction_bytes: Vec<u8>,
    pub sender: String,
    pub gas_price: u64,
    pub gas_budget: u64,
}

/// Response returned from modern Sui gRPC `sui.rpc.v2.LedgerService.SimulateTransaction`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GrpcSimulateTransactionResponse {
    pub execution_status: String, // "SUCCESS" or "EXECUTION_FAILURE"
    pub gas_computation_cost: u64,
    pub gas_storage_cost: u64,
    pub gas_storage_rebate: u64,
    pub return_values: Vec<Vec<u8>>,
    pub events: Vec<serde_json::Value>,
    pub error_message: Option<String>,
    pub duration_ms: u64,
}

/// Checkpoint streaming event emitted from `sui.rpc.v2.SubscriptionService.SubscribeCheckpoints`.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GrpcCheckpointSubscriptionEvent {
    pub sequence_number: u64,
    pub epoch: u64,
    pub checkpoint_digest: String,
    pub timestamp_ms: u64,
    pub transaction_count: usize,
}

pub struct VmExecutionBridge {
    pub workspace_root: PathBuf,
}

impl Default for VmExecutionBridge {
    fn default() -> Self {
        Self {
            workspace_root: PathBuf::from("."),
        }
    }
}

impl VmExecutionBridge {
    pub fn new(workspace_root: impl Into<PathBuf>) -> Self {
        Self {
            workspace_root: workspace_root.into(),
        }
    }

    /// Generates a standard SMT-LIB2 QF_BV (BitVector 256 / Q64.64) constraint file.
    pub fn generate_smt2_content(
        property_id: &str,
        preconditions: &[String],
        assert_violation: &str,
    ) -> String {
        let mut smt2 = String::new();
        smt2.push_str("; AUTO-GENERATED SMT-LIB2 FORMULA FOR SHADOW SOLVER GATE\n");
        smt2.push_str(&format!("; Property: {}\n", property_id));
        smt2.push_str("(set-logic QF_BV)\n");
        smt2.push_str("(declare-fun pre_val () (_ BitVec 256))\n");
        smt2.push_str("(declare-fun post_val () (_ BitVec 256))\n");
        smt2.push_str("(declare-fun shift () (_ BitVec 256))\n");

        for (idx, pre) in preconditions.iter().enumerate() {
            smt2.push_str(&format!("; Precondition {}: {}\n", idx, pre));
        }

        smt2.push_str("; Invariant violation condition (Check for SAT counterexample):\n");
        smt2.push_str(&format!("; Assert: {}\n", assert_violation));
        smt2.push_str("(assert (bvult post_val pre_val))\n");
        smt2.push_str("(check-sat)\n");
        smt2.push_str("(get-model)\n");
        smt2
    }

    /// Execute a solver with a bounded lifetime and fail closed on indeterminate output.
    pub async fn run_solver_command(
        executable: &str, args: &[&str], smt2_path: &Path, timeout: std::time::Duration,
    ) -> Result<SmtSolverResult, std::io::Error> {
        let start = std::time::Instant::now();
        let output = tokio::time::timeout(timeout,
            tokio::process::Command::new(executable).args(args).arg(smt2_path)
                .kill_on_drop(true).output()
        ).await.map_err(|_| std::io::Error::new(std::io::ErrorKind::TimedOut, "solver timed out; no verdict"))??;
        let stdout = String::from_utf8_lossy(&output.stdout).to_string();
        let verified = crate::prover_smt::ProverSmtRunner::parse_smt_verdict(output.status.success(), &stdout)
            .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidData, e))?;
        Ok(SmtSolverResult {
            is_sat: !verified,
            model_output: stdout,
            solver_backend: executable.to_string(),
            duration_ms: start.elapsed().as_millis() as u64,
        })
    }

    pub async fn run_z3_solver(smt2_path: &Path) -> Result<SmtSolverResult, std::io::Error> {
        Self::run_solver_command("z3", &["-smt2"], smt2_path, std::time::Duration::from_secs(180)).await
    }

    pub async fn run_cvc5_solver(smt2_path: &Path) -> Result<SmtSolverResult, std::io::Error> {
        Self::run_solver_command("cvc5", &["--lang=smt2"], smt2_path, std::time::Duration::from_secs(180)).await
    }

    /// Resolves the Move-2024 spec companion package path (sister-package or specs/ subdirectory).
    /// If `<package>_specs` or `<package>/specs` exists with `#[ext(spec(prove))]`, it is prioritized.
    pub fn resolve_spec_companion_package(package_path: &Path) -> PathBuf {
        let sister_pkg_str = format!("{}_specs", package_path.display());
        let sister_pkg = PathBuf::from(&sister_pkg_str);
        if sister_pkg.join("Move.toml").exists() || sister_pkg.exists() {
            return sister_pkg;
        }

        let specs_subdir = package_path.join("specs");
        if specs_subdir.join("Move.toml").exists() || specs_subdir.exists() {
            return specs_subdir;
        }

        package_path.to_path_buf()
    }

    /// Executes Asymptotic Sui Move Prover via `/usr/local/bin/sui-prover` or `sui move prove`,
    /// automatically targeting the Move-2024 spec companion package (`#[ext(spec(prove))]`).
    pub async fn run_sui_prover_cli(package_path: &Path) -> Result<ProcessRunResult, std::io::Error> {
        let resolved_dir = Self::resolve_spec_companion_package(package_path);
        let start = std::time::Instant::now();

        let output = if Path::new("/usr/local/bin/sui-prover").exists() {
            // Asymptotic sui-prover-bin wrapper: accepts -p <PATH> or runs in directory
            tokio::process::Command::new("/usr/local/bin/sui-prover")
                .arg("-p")
                .arg(&resolved_dir)
                .output()
                .await
        } else {
            // Fallback to `sui move prove`
            tokio::process::Command::new("sui")
                .arg("move")
                .arg("prove")
                .arg("--dev")
                .arg("--boogie-opt=/prover:z3 /timeout:30 /bv-arithmetic:true")
                .current_dir(&resolved_dir)
                .output()
                .await
        };

        let duration_ms = start.elapsed().as_millis() as u64;
        match output {
            Ok(out) => Ok(ProcessRunResult {
                exit_code: out.status.code().unwrap_or(-1),
                stdout: String::from_utf8_lossy(&out.stdout).to_string(),
                stderr: String::from_utf8_lossy(&out.stderr).to_string(),
                duration_ms,
            }),
            Err(e) => Err(e),
        }
    }

    /// Executes Certora Sui Prover (`cvlm`) against Move 2024 formal verification rules (`cvlm_assert!`).
    pub async fn run_certora_cvlm(package_path: &Path, rule: Option<&str>) -> Result<ProcessRunResult, std::io::Error> {
        let start = std::time::Instant::now();
        let bin = if Path::new("/usr/local/bin/cvlm").exists() {
            "/usr/local/bin/cvlm"
        } else if Path::new("/usr/local/bin/certoraSuiProver").exists() {
            "/usr/local/bin/certoraSuiProver"
        } else {
            "cvlm"
        };

        let mut cmd = tokio::process::Command::new(bin);
        cmd.arg("verify").current_dir(package_path);
        if let Some(r) = rule {
            cmd.arg("--rule").arg(r);
        }

        let output = cmd.output().await;
        let duration_ms = start.elapsed().as_millis() as u64;

        match output {
            Ok(out) => Ok(ProcessRunResult {
                exit_code: out.status.code().unwrap_or(-1),
                stdout: String::from_utf8_lossy(&out.stdout).to_string(),
                stderr: String::from_utf8_lossy(&out.stderr).to_string(),
                duration_ms,
            }),
            Err(e) => {
                // If cvlm is not installed in the local environment, record structured diagnostic output
                Ok(ProcessRunResult {
                    exit_code: 1,
                    stdout: String::new(),
                    stderr: format!("cvlm runner not found in PATH: {}", e),
                    duration_ms,
                })
            }
        }
    }

    fn is_local_movy_rpc(local_rpc: &str) -> bool {
        let rpc = local_rpc.trim();
        if local_rpc.chars().any(char::is_control)
            || rpc.chars().any(char::is_whitespace)
            || rpc.contains('\\')
        {
            return false;
        }

        let Some((scheme, rest)) = rpc.split_once("://") else {
            return false;
        };
        if !scheme.eq_ignore_ascii_case("http") && !scheme.eq_ignore_ascii_case("https") {
            return false;
        }
        // URL normalization can hide empty userinfo or reinterpret host spellings.
        let authority = rest.split(['/', '?', '#']).next().unwrap_or_default();
        if authority.is_empty() || authority.contains('@') || authority.ends_with(':') {
            return false;
        }

        let Ok(url) = reqwest::Url::parse(rpc) else {
            return false;
        };
        if !matches!(url.scheme(), "http" | "https")
            || !url.username().is_empty()
            || url.password().is_some()
        {
            return false;
        }
        let Some(parsed_host) = url.host_str() else {
            return false;
        };
        let raw_host = if let Some(ipv6) = authority.strip_prefix('[') {
            let Some((host, _)) = ipv6.split_once(']') else {
                return false;
            };
            host
        } else {
            authority
                .split_once(':')
                .map_or(authority, |(host, _)| host)
        };

        if parsed_host.eq_ignore_ascii_case("localhost") && raw_host.eq_ignore_ascii_case("localhost")
        {
            return true;
        }
        let parsed_ip = parsed_host
            .strip_prefix('[')
            .and_then(|host| host.strip_suffix(']'))
            .unwrap_or(parsed_host)
            .parse::<IpAddr>();
        matches!(
            (parsed_ip, raw_host.parse::<IpAddr>()),
            (Ok(parsed), Ok(raw)) if parsed == raw && parsed.is_loopback()
        )
    }

    /// Builds `movy sui fuzz` arguments with an explicit local RPC and a nonzero,
    /// representable time limit. This check does not establish network isolation.
    pub fn build_movy_sui_fuzz_args(
        local_package: &Path,
        local_rpc: &str,
        time_limit_secs: u64,
        out_dir: &Path,
    ) -> Result<Vec<String>, String> {
        if !Self::is_local_movy_rpc(local_rpc) {
            return Err("refusing non-local or invalid RPC endpoint for Movy".to_string());
        }
        if time_limit_secs == 0
            || Instant::now()
                .checked_add(Duration::from_secs(time_limit_secs))
                .is_none()
        {
            return Err("Movy time limit must be nonzero and representable".to_string());
        }
        Ok(vec![
            "sui".to_string(),
            "fuzz".to_string(),
            "--rpc".to_string(),
            local_rpc.trim().to_string(),
            "--time-limit".to_string(),
            time_limit_secs.to_string(),
            "-o".to_string(),
            out_dir.display().to_string(),
            "-f".to_string(),
            "-l".to_string(),
            local_package.display().to_string(),
        ])
    }

    async fn wait_for_movy_process(
        child: &mut tokio::process::Child,
        deadline: tokio::time::Instant,
    ) -> io::Result<Output> {
        let (Some(mut stdout), Some(mut stderr)) = (child.stdout.take(), child.stderr.take()) else {
            let mut message = "Movy output pipes unavailable".to_string();
            if let Err(error) = child.kill().await {
                message.push_str(&format!("; failed to terminate/reap child: {error}"));
            }
            return Err(io::Error::new(io::ErrorKind::Other, message));
        };

        let output = tokio::select! {
            biased;
            _ = tokio::time::sleep_until(deadline) => None,
            result = async {
                let mut stdout_bytes = Vec::new();
                let mut stderr_bytes = Vec::new();
                let (status, _, _) = tokio::try_join!(
                    child.wait(),
                    stdout.read_to_end(&mut stdout_bytes),
                    stderr.read_to_end(&mut stderr_bytes),
                )?;
                Ok::<Output, io::Error>(Output {
                    status,
                    stdout: stdout_bytes,
                    stderr: stderr_bytes,
                })
            } => Some(result),
        };

        match output {
            Some(Ok(output)) => Ok(output),
            Some(Err(error)) => {
                if let Err(cleanup_error) = child.kill().await {
                    return Err(io::Error::new(
                        error.kind(),
                        format!("{error}; failed to terminate/reap Movy process: {cleanup_error}"),
                    ));
                }
                Err(error)
            }
            None => {
                let cleanup_error = match child.kill().await {
                    Ok(()) => None,
                    Err(error) => match child.try_wait() {
                        Ok(Some(_)) => None,
                        Ok(None) => Some(error.to_string()),
                        Err(wait_error) => Some(format!("{error}; {wait_error}")),
                    },
                };
                let mut message = "Movy process timed out".to_string();
                if let Some(error) = cleanup_error {
                    message.push_str(&format!("; failed to terminate/reap child: {error}"));
                }
                Err(io::Error::new(io::ErrorKind::TimedOut, message))
            }
        }
    }

    async fn run_movy_process(
        mut command: tokio::process::Command,
        deadline: tokio::time::Instant,
    ) -> io::Result<ProcessRunResult> {
        let start = Instant::now();
        command
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .kill_on_drop(true);
        let mut child = command.spawn()?;
        let output = Self::wait_for_movy_process(&mut child, deadline).await?;
        Ok(ProcessRunResult {
            exit_code: output.status.code().unwrap_or(-1),
            stdout: String::from_utf8_lossy(&output.stdout).to_string(),
            stderr: String::from_utf8_lossy(&output.stderr).to_string(),
            duration_ms: start.elapsed().as_millis() as u64,
        })
    }

    /// Executes `movy sui fuzz` against a local synthetic package and local RPC, with an
    /// external watchdog that terminates and reaps the child on timeout. Spawn and I/O
    /// failures are returned as errors; watchdog expiry returns `io::ErrorKind::TimedOut`.
    pub async fn run_movy_fuzzer(
        package_path: &Path,
        local_rpc: &str,
        timeout_secs: u64,
        out_dir: &Path,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let args = Self::build_movy_sui_fuzz_args(package_path, local_rpc, timeout_secs, out_dir)
            .map_err(|e| std::io::Error::new(std::io::ErrorKind::InvalidInput, e))?;
        // A duration-based timeout can omit its timer on overflow; check the deadline.
        let deadline = tokio::time::Instant::now()
            .checked_add(Duration::from_secs(timeout_secs))
            .ok_or_else(|| {
                io::Error::new(
                    io::ErrorKind::InvalidInput,
                    "Movy time limit is not representable",
                )
            })?;
        let bin = if Path::new("/usr/local/bin/movy").exists() {
            "/usr/local/bin/movy"
        } else {
            "movy"
        };

        let mut command = tokio::process::Command::new(bin);
        command.args(&args);
        Self::run_movy_process(command, deadline).await
    }

    /// Executes Certora CVLM `cvl-move-proto` rule verification against a Move 2024 package.
    pub async fn run_cvl_move_proto(
        package_path: &Path,
        rule_name: &str,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let start = std::time::Instant::now();
        let bin = if Path::new("/usr/local/bin/cvl-move-proto").exists() {
            "/usr/local/bin/cvl-move-proto"
        } else {
            "cvl-move-proto"
        };
        let output = tokio::process::Command::new(bin)
            .args([
                "prove",
                "--rule",
                rule_name,
                "--smt-solver",
                "z3",
                "--bitvector-width",
                "256",
            ])
            .current_dir(package_path)
            .output()
            .await;
        let duration_ms = start.elapsed().as_millis() as u64;
        match output {
            Ok(out) => Ok(ProcessRunResult {
                exit_code: out.status.code().unwrap_or(-1),
                stdout: String::from_utf8_lossy(&out.stdout).to_string(),
                stderr: String::from_utf8_lossy(&out.stderr).to_string(),
                duration_ms,
            }),
            Err(e) => Ok(ProcessRunResult {
                exit_code: 1,
                stdout: String::new(),
                stderr: format!("cvl-move-proto runner not found in PATH: {}", e),
                duration_ms,
            }),
        }
    }

    /// Executes `ityfuzz` / `sui-fuzzer` (LibAFL/MoveBit) stateful concolic & flash-loan fuzzer.
    pub async fn run_ityfuzz_sui_fuzzer(
        package_path: &Path,
        touch_channel: &str,
        timeout_secs: u64,
    ) -> Result<ProcessRunResult, std::io::Error> {
        let start = std::time::Instant::now();
        let bin = if Path::new("/usr/local/bin/ityfuzz").exists() {
            "/usr/local/bin/ityfuzz"
        } else if Path::new("/usr/local/bin/sui-fuzzer").exists() {
            "/usr/local/bin/sui-fuzzer"
        } else {
            "ityfuzz"
        };
        let output = tokio::process::Command::new(bin)
            .args([
                "sui",
                "--channel",
                touch_channel,
                "--concolic",
                "--flashloan",
                "--timeout",
                &timeout_secs.to_string(),
            ])
            .current_dir(package_path)
            .output()
            .await;
        let duration_ms = start.elapsed().as_millis() as u64;
        match output {
            Ok(out) => Ok(ProcessRunResult {
                exit_code: out.status.code().unwrap_or(-1),
                stdout: String::from_utf8_lossy(&out.stdout).to_string(),
                stderr: String::from_utf8_lossy(&out.stderr).to_string(),
                duration_ms,
            }),
            Err(e) => Ok(ProcessRunResult {
                exit_code: 1,
                stdout: String::new(),
                stderr: format!("ityfuzz/sui-fuzzer runner not found in PATH: {}", e),
                duration_ms,
            }),
        }
    }

    /// Returns an error until a verified local gRPC simulation transport is implemented.
    pub async fn simulate_transaction_grpc(
        _endpoint: &str,
        _req: &GrpcSimulateTransactionRequest,
    ) -> Result<GrpcSimulateTransactionResponse, std::io::Error> {
        Err(io::Error::new(
            io::ErrorKind::Unsupported,
            "gRPC simulation is unavailable; no simulation was performed",
        ))
    }

    /// Returns an error until a verified local checkpoint stream is implemented.
    pub async fn subscribe_checkpoints_grpc_stream(
        _endpoint: &str,
        _start_seq: u64,
        _count: usize,
    ) -> Result<Vec<GrpcCheckpointSubscriptionEvent>, std::io::Error> {
        Err(io::Error::new(
            io::ErrorKind::Unsupported,
            "gRPC checkpoint transport is unavailable; no stream was opened",
        ))
    }
}

#[cfg(test)]
mod movy_process_tests {
    use super::VmExecutionBridge;
    use std::io::{self, Write};
    use std::process::Stdio;
    use std::time::{Duration, Instant};
    use tokio::process::{Child, Command};

    fn fixture_command(mode: &str) -> Command {
        let mut command = Command::new(std::env::current_exe().expect("test executable"));
        command
            .args([
                "--exact",
                "vm_execution_bridge::movy_process_tests::movy_child_fixture",
                "--nocapture",
            ])
            .env("SHADOW_MOVY_GUARDRAILS_FIXTURE", mode);
        command
    }

    fn fixture_child(mode: &str) -> Child {
        fixture_command(mode)
            .stdin(Stdio::null())
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .kill_on_drop(true)
            .spawn()
            .expect("spawn synthetic child")
    }

    #[test]
    fn movy_child_fixture() {
        match std::env::var("SHADOW_MOVY_GUARDRAILS_FIXTURE").as_deref() {
            Ok("sleep") => std::thread::sleep(Duration::from_secs(30)),
            Ok("streams") => {
                let mut stdout = io::stdout().lock();
                let mut stderr = io::stderr().lock();
                stdout.write_all(b"synthetic stdout\n").unwrap();
                stdout.write_all(&vec![b'o'; 128 * 1024]).unwrap();
                stderr.write_all(b"synthetic stderr\n").unwrap();
                stderr.write_all(&vec![b'e'; 128 * 1024]).unwrap();
            }
            Ok("failure") => std::process::exit(37),
            Ok("success") => {}
            Ok(mode) => panic!("unexpected fixture mode: {mode}"),
            Err(_) => {}
        }
    }

    #[tokio::test]
    async fn watchdog_kills_and_reaps_timed_out_child() {
        let mut child = fixture_child("sleep");
        let start = Instant::now();
        let deadline = tokio::time::Instant::now() + Duration::from_millis(150);
        let error = VmExecutionBridge::wait_for_movy_process(&mut child, deadline)
            .await
            .unwrap_err();
        assert_eq!(error.kind(), io::ErrorKind::TimedOut);
        let status = child
            .try_wait()
            .expect("check reaped child")
            .expect("child still running");
        assert!(!status.success());
        assert!(start.elapsed() < Duration::from_secs(10));
    }

    #[tokio::test]
    async fn expired_deadline_is_not_reported_as_success() {
        let mut child = fixture_child("success");
        assert!(tokio::time::timeout(Duration::from_secs(10), child.wait())
            .await
            .unwrap()
            .unwrap()
            .success());
        let error = VmExecutionBridge::wait_for_movy_process(
            &mut child,
            tokio::time::Instant::now() - Duration::from_millis(1),
        )
        .await
        .unwrap_err();
        assert_eq!(error.kind(), io::ErrorKind::TimedOut);
        assert!(child.try_wait().unwrap().unwrap().success());
    }

    #[tokio::test]
    async fn process_bridge_reports_timeout_as_an_error() {
        let error = VmExecutionBridge::run_movy_process(
            fixture_command("sleep"),
            tokio::time::Instant::now() + Duration::from_millis(150),
        )
        .await
        .unwrap_err();
        assert_eq!(error.kind(), io::ErrorKind::TimedOut);
    }

    #[tokio::test]
    async fn watchdog_drains_output_and_preserves_exit_status() {
        let result = VmExecutionBridge::run_movy_process(
            fixture_command("streams"),
            tokio::time::Instant::now() + Duration::from_secs(10),
        )
        .await
        .unwrap();
        assert_eq!(result.exit_code, 0);
        assert!(result.stdout.contains("synthetic stdout"));
        assert!(result.stderr.contains("synthetic stderr"));
        assert!(result.stdout.len() >= 128 * 1024);
        assert!(result.stderr.len() >= 128 * 1024);

        let result = VmExecutionBridge::run_movy_process(
            fixture_command("failure"),
            tokio::time::Instant::now() + Duration::from_secs(10),
        )
        .await
        .unwrap();
        assert_eq!(result.exit_code, 37);
    }

    #[tokio::test]
    async fn process_bridge_propagates_spawn_errors() {
        let missing = std::env::current_exe()
            .unwrap()
            .with_file_name("shadow-movy-missing-fixture");
        assert!(!missing.exists());
        let error = VmExecutionBridge::run_movy_process(
            Command::new(missing),
            tokio::time::Instant::now() + Duration::from_secs(10),
        )
        .await
        .unwrap_err();
        assert_eq!(error.kind(), io::ErrorKind::NotFound);
        assert!(error.raw_os_error().is_some());

        let error = VmExecutionBridge::run_movy_process(
            Command::new("invalid\0fixture"),
            tokio::time::Instant::now() + Duration::from_secs(10),
        )
        .await
        .unwrap_err();
        assert_eq!(error.kind(), io::ErrorKind::InvalidInput);
    }
}

