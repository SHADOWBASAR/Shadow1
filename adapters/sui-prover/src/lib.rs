//! Subprocess & Companion-Package (`specs/`) Adapter for Asymptotic Sui Move Prover, Z3/cvc5 & Certora cvlm.
use serde::{Deserialize, Serialize};
use std::io::Read;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub enum AdapterExecutionStatus {
    Executed,
    ToolUnavailable(String),
    CompilationFailed(String),
    VerificationTimeout,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SuiProverTelemetry {
    pub annotated_specs_count: u32,
    pub verified_targets: u32,
    pub boogie_vc_count: u32,
    pub vacuous_requires_check: bool,
    pub solver_family: String,
}

impl SuiProverTelemetry {
    pub fn is_non_vacuous_proof(&self) -> bool {
        self.verified_targets > 0 && !self.vacuous_requires_check
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SuiProverExecutionReport {
    pub telemetry: SuiProverTelemetry,
    pub exit_code: i32,
    pub stdout: String,
    pub stderr: String,
    pub duration_ms: u64,
    pub verification_passed: bool,
    pub counterexample_detected: bool,
    pub compilation_failed: bool,
    pub command_line: Vec<String>,
}

pub struct SuiProverAdapter {
    pub binary_path: String,
}

impl SuiProverAdapter {
    pub fn new(binary_path: impl Into<String>) -> Self {
        Self {
            binary_path: binary_path.into(),
        }
    }

    pub fn build_command(&self, specs_path: &str, extra_args: &[&str]) -> Vec<String> {
        let mut cmd = vec![
            self.binary_path.clone(),
            "--path".to_string(),
            specs_path.to_string(),
        ];
        for arg in extra_args {
            cmd.push(arg.to_string());
        }
        cmd
    }

    /// Resolves `self.binary_path` either directly on disk or on `PATH` when a bare binary name is given.
    pub fn resolve_binary(&self) -> Option<PathBuf> {
        let raw = self.binary_path.trim();
        if raw.is_empty() {
            return None;
        }
        let p = Path::new(raw);
        if raw.contains('/') || raw.contains('\\') {
            return if p.is_file() {
                Some(p.to_path_buf())
            } else {
                None
            };
        }
        if p.is_file() {
            return Some(p.to_path_buf());
        }
        let path_var = std::env::var_os("PATH")?;
        for dir in std::env::split_paths(&path_var) {
            let candidate = dir.join(raw);
            if candidate.is_file() {
                return Some(candidate);
            }
            #[cfg(windows)]
            if p.extension().is_none() {
                for ext in ["exe", "cmd", "bat"] {
                    let with_ext = dir.join(format!("{}.{}", raw, ext));
                    if with_ext.is_file() {
                        return Some(with_ext);
                    }
                }
            }
        }
        None
    }

    pub fn check_binary_available(&self) -> Result<(), AdapterExecutionStatus> {
        if self.resolve_binary().is_some() {
            Ok(())
        } else {
            Err(AdapterExecutionStatus::ToolUnavailable(format!(
                "sui-prover binary not found at {}",
                self.binary_path
            )))
        }
    }

    /// Parses raw `sui-prover` / Boogie output into `(telemetry, verification_passed, counterexample_detected, compilation_failed)`.
    pub fn parse_prover_output(
        exit_code: i32,
        stdout: &str,
        stderr: &str,
    ) -> (SuiProverTelemetry, bool, bool, bool) {
        let combined = format!("{}\n{}", stdout, stderr);
        let lower = combined.to_lowercase();

        let is_build_or_cli_error = lower.contains("failed to build move modules")
            || lower.contains("unbound module")
            || lower.contains("unbound type")
            || lower.contains("failed to resolve dependencies")
            || lower.contains("failed to persist temporary file")
            || lower.contains("invalid cross-device link")
            || lower.contains("permission denied")
            || lower.contains("toolunavailable")
            || lower.contains("unexpected argument")
            || lower.contains("could not find move.toml")
            || lower.contains("no such file or directory");

        let counterexample_detected = !is_build_or_cli_error
            && (lower.contains("error: prover::ensures does not hold")
                || lower.contains("error: prover::ensures_does_not_hold")
                || lower.contains("postcondition might not hold")
                || lower.contains("assertion might not hold")
                || lower.contains("exiting with verification errors")
                || combined.contains('❌')
                || (lower.contains("counterexample") && !lower.contains("0 counterexamples")));

        let vacuous_requires_check = (lower.contains("vacuous") || lower.contains("vacuity"))
            && !lower.contains("non-vacuous")
            && !lower.contains("0 vacuous")
            && !lower.contains("vacuity check passed");

        let (boogie_verified, boogie_errors) = parse_boogie_summary_counts(&lower);
        let explicit_vc = parse_named_u32(&lower, &["boogie_vc_count", "vc_count"]);

        let pass_markers = combined.matches('✅').count() as u32;
        let fail_markers = combined.matches('❌').count() as u32;

        let no_specs = lower.contains("no specifications found");
        let verified_targets = if no_specs || is_build_or_cli_error {
            0
        } else if pass_markers > 0 || boogie_verified > 0 {
            pass_markers.max(boogie_verified)
        } else if exit_code == 0 && !counterexample_detected && lower.contains("verification successful")
        {
            1
        } else {
            0
        };

        let failed_targets = if counterexample_detected {
            fail_markers.max(boogie_errors).max(1)
        } else {
            fail_markers.max(boogie_errors)
        };

        let annotated_specs_count = if no_specs {
            0
        } else {
            verified_targets.saturating_add(failed_targets)
        };

        let boogie_vc_count = explicit_vc
            .unwrap_or_else(|| boogie_verified.saturating_add(boogie_errors))
            .max(annotated_specs_count);

        let solver_family = if lower.contains("cvc5") {
            "CVC5_BV256".to_string()
        } else {
            "Z3_BV256".to_string()
        };

        let compilation_failed = is_build_or_cli_error
            || (exit_code != 0 && !counterexample_detected);
        let verification_passed =
            exit_code == 0 && !is_build_or_cli_error && !counterexample_detected;

        let telemetry = SuiProverTelemetry {
            annotated_specs_count,
            verified_targets,
            boogie_vc_count,
            vacuous_requires_check,
            solver_family,
        };
        (
            telemetry,
            verification_passed,
            counterexample_detected,
            compilation_failed,
        )
    }

    /// Executes `sui-prover` with full raw process capture, returning `ToolUnavailable` when missing
    /// and `VerificationTimeout` when exceeding `timeout`.
    pub fn execute_package_with_timeout(
        &self,
        specs_path: &Path,
        boogie_exe: Option<&str>,
        z3_exe: Option<&str>,
        install_dir: Option<&Path>,
        timeout: Duration,
    ) -> Result<SuiProverExecutionReport, AdapterExecutionStatus> {
        let bin_path = self.resolve_binary().ok_or_else(|| {
            AdapterExecutionStatus::ToolUnavailable(format!(
                "sui-prover binary not found at {}",
                self.binary_path
            ))
        })?;

        if !specs_path.exists() {
            return Err(AdapterExecutionStatus::CompilationFailed(format!(
                "sui-prover specs path does not exist: {}",
                specs_path.display()
            )));
        }

        let cli_timeout_secs = timeout.as_secs().max(1);
        let mut args = vec![
            "--skip-fetch-latest-git-deps".to_string(),
            "-t".to_string(),
            cli_timeout_secs.to_string(),
            "-p".to_string(),
            specs_path.display().to_string(),
        ];
        if let Some(inst) = install_dir {
            args.push("--install-dir".to_string());
            args.push(inst.display().to_string());
        }

        let mut command_line = Vec::with_capacity(args.len() + 1);
        command_line.push(bin_path.display().to_string());
        command_line.extend(args.iter().cloned());

        let mut cmd = Command::new(&bin_path);
        cmd.args(&args)
            .stdout(Stdio::piped())
            .stderr(Stdio::piped());

        if let Some(boogie) = boogie_exe.filter(|s| !s.trim().is_empty()) {
            cmd.env("BOOGIE_EXE", boogie);
        }
        if let Some(z3) = z3_exe.filter(|s| !s.trim().is_empty()) {
            cmd.env("Z3_EXE", z3);
        }
        if Path::new("/usr/share/dotnet").is_dir() && std::env::var_os("DOTNET_ROOT").is_none() {
            cmd.env("DOTNET_ROOT", "/usr/share/dotnet");
        }

        let start = Instant::now();
        let mut child = cmd.spawn().map_err(|e| {
            AdapterExecutionStatus::ToolUnavailable(format!(
                "failed to spawn sui-prover at {}: {}",
                bin_path.display(),
                e
            ))
        })?;

        let stdout_pipe = child.stdout.take();
        let stderr_pipe = child.stderr.take();
        let stdout_handle = std::thread::spawn(move || read_pipe_to_string(stdout_pipe));
        let stderr_handle = std::thread::spawn(move || read_pipe_to_string(stderr_pipe));

        let status = loop {
            match child.try_wait() {
                Ok(Some(st)) => break st,
                Ok(None) => {
                    if start.elapsed() >= timeout {
                        let _ = child.kill();
                        let _ = child.wait();
                        let _ = stdout_handle.join();
                        let _ = stderr_handle.join();
                        return Err(AdapterExecutionStatus::VerificationTimeout);
                    }
                    std::thread::sleep(Duration::from_millis(10));
                }
                Err(e) => {
                    let _ = child.kill();
                    let _ = stdout_handle.join();
                    let _ = stderr_handle.join();
                    return Err(AdapterExecutionStatus::CompilationFailed(format!(
                        "error waiting for sui-prover process: {}",
                        e
                    )));
                }
            }
        };

        let stdout = stdout_handle.join().unwrap_or_default();
        let stderr = stderr_handle.join().unwrap_or_default();
        let exit_code = status.code().unwrap_or(-1);
        let duration_ms = start.elapsed().as_millis() as u64;

        let (telemetry, verification_passed, counterexample_detected, compilation_failed) =
            Self::parse_prover_output(exit_code, &stdout, &stderr);

        Ok(SuiProverExecutionReport {
            telemetry,
            exit_code,
            stdout,
            stderr,
            duration_ms,
            verification_passed,
            counterexample_detected,
            compilation_failed,
            command_line,
        })
    }

    /// Executes `sui-prover` on `specs_path`, parsing telemetry, vacuity, Boogie VC counts, and prover errors.
    pub fn execute_package(
        &self,
        specs_path: &Path,
        boogie_exe: Option<&str>,
        z3_exe: Option<&str>,
        timeout_secs: u64,
    ) -> Result<SuiProverTelemetry, AdapterExecutionStatus> {
        let report = self.execute_package_with_timeout(
            specs_path,
            boogie_exe,
            z3_exe,
            None,
            Duration::from_secs(timeout_secs.max(1)),
        )?;

        if report.compilation_failed && !report.counterexample_detected {
            let reason = if !report.stderr.trim().is_empty() {
                report.stderr.trim().to_string()
            } else {
                report.stdout.trim().to_string()
            };
            return Err(AdapterExecutionStatus::CompilationFailed(format!(
                "sui-prover exited with code {}: {}",
                report.exit_code, reason
            )));
        }

        Ok(report.telemetry)
    }

    pub fn execute_or_report_unavailable(
        &self,
        specs_path: &str,
    ) -> Result<SuiProverTelemetry, AdapterExecutionStatus> {
        self.check_binary_available()?;
        self.execute_package(Path::new(specs_path), None, None, 45)
    }
}

fn read_pipe_to_string<R: Read>(pipe: Option<R>) -> String {
    let Some(mut reader) = pipe else {
        return String::new();
    };
    let mut buf = Vec::new();
    let _ = reader.read_to_end(&mut buf);
    String::from_utf8_lossy(&buf).to_string()
}

fn parse_boogie_summary_counts(lower: &str) -> (u32, u32) {
    for line in lower.lines() {
        if line.contains("finished with") && line.contains("verified") {
            let mut verified = 0u32;
            let mut errors = 0u32;
            let tokens: Vec<&str> = line.split_whitespace().collect();
            for window in tokens.windows(2) {
                let num_str = window[0].trim_matches(|c: char| !c.is_ascii_digit());
                let label = window[1].trim_matches(|c: char| !c.is_ascii_alphabetic());
                if let Ok(n) = num_str.parse::<u32>() {
                    if label == "verified" {
                        verified = n;
                    } else if label == "error" || label == "errors" {
                        errors = n;
                    }
                }
            }
            return (verified, errors);
        }
    }
    (0, 0)
}

fn parse_named_u32(lower: &str, keys: &[&str]) -> Option<u32> {
    for line in lower.lines() {
        for key in keys {
            if let Some(idx) = line.find(key) {
                let tail = &line[idx + key.len()..];
                let digits: String = tail
                    .chars()
                    .skip_while(|c| !c.is_ascii_digit())
                    .take_while(|c| c.is_ascii_digit())
                    .collect();
                if let Ok(val) = digits.parse::<u32>() {
                    return Some(val);
                }
            }
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    fn write_test_script(dir: &Path, name: &str, body_unix: &str, body_win: &str) -> PathBuf {
        #[cfg(windows)]
        {
            let _ = body_unix;
            let p = dir.join(format!("{}.cmd", name));
            std::fs::write(&p, format!("@echo off\r\n{}\r\n", body_win)).unwrap();
            p
        }
        #[cfg(not(windows))]
        {
            use std::os::unix::fs::PermissionsExt;
            let _ = body_win;
            let p = dir.join(format!("{}.sh", name));
            std::fs::write(&p, format!("#!/bin/sh\n{}\n", body_unix)).unwrap();
            let mut perms = std::fs::metadata(&p).unwrap().permissions();
            perms.set_mode(0o755);
            std::fs::set_permissions(&p, perms).unwrap();
            p
        }
    }

    #[test]
    fn test_sui_prover_cli_builder() {
        let adapter = SuiProverAdapter::new("sui-prover");
        let cmd = adapter.build_command("specs/cetus_clmm.move", &["--boogie", "--z3"]);
        assert_eq!(cmd[0], "sui-prover");
        assert_eq!(cmd[1], "--path");
        assert_eq!(cmd[2], "specs/cetus_clmm.move");
        assert_eq!(cmd[3], "--boogie");
        assert_eq!(cmd[4], "--z3");
    }

    #[test]
    fn test_sui_prover_tool_unavailable_honest_status() {
        let adapter = SuiProverAdapter::new("/nonexistent/bin/sui-prover");
        let status = adapter.check_binary_available();
        assert!(matches!(status, Err(AdapterExecutionStatus::ToolUnavailable(_))));

        let exec_status = adapter.execute_or_report_unavailable("specs/missing");
        assert!(matches!(
            exec_status,
            Err(AdapterExecutionStatus::ToolUnavailable(_))
        ));
    }

    #[test]
    fn test_sui_prover_telemetry_evaluation() {
        let valid = SuiProverTelemetry {
            annotated_specs_count: 5,
            verified_targets: 5,
            boogie_vc_count: 12,
            vacuous_requires_check: false,
            solver_family: "Z3_BV256".to_string(),
        };
        assert!(valid.is_non_vacuous_proof());

        let vacuous = SuiProverTelemetry {
            annotated_specs_count: 5,
            verified_targets: 5,
            boogie_vc_count: 12,
            vacuous_requires_check: true,
            solver_family: "Z3_BV256".to_string(),
        };
        assert!(!vacuous.is_non_vacuous_proof());
    }

    #[test]
    fn test_sui_prover_parse_outputs_and_vacuity() {
        let (ok_tel, ok_pass, ok_ce, ok_comp) = SuiProverAdapter::parse_prover_output(
            0,
            "Boogie program verifier finished with 4 verified, 0 errors\nVerification successful",
            "",
        );
        assert!(ok_pass);
        assert!(!ok_ce);
        assert!(!ok_comp);
        assert_eq!(ok_tel.verified_targets, 4);
        assert_eq!(ok_tel.boogie_vc_count, 4);
        assert!(ok_tel.is_non_vacuous_proof());

        let (ce_tel, ce_pass, ce_det, ce_comp) = SuiProverAdapter::parse_prover_output(
            1,
            "error: prover::ensures does not hold\nBoogie program verifier finished with 0 verified, 1 error\nCounterexample: n = 1u256",
            "",
        );
        assert!(!ce_pass);
        assert!(ce_det);
        assert!(!ce_comp);
        assert_eq!(ce_tel.verified_targets, 0);
        assert_eq!(ce_tel.boogie_vc_count, 1);
        assert!(!ce_tel.is_non_vacuous_proof());

        let (vac_tel, _, _, _) = SuiProverAdapter::parse_prover_output(
            0,
            "Warning: vacuous requires detected\nBoogie program verifier finished with 1 verified, 0 errors",
            "",
        );
        assert!(vac_tel.vacuous_requires_check);
        assert!(!vac_tel.is_non_vacuous_proof());
    }

    #[test]
    fn test_sui_prover_execute_package_real_subprocess() {
        let dir = std::env::temp_dir().join(format!("shadow_prover_exec_test_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        let pkg = dir.join("spec_pkg");
        std::fs::create_dir_all(&pkg).unwrap();

        let ok_bin = write_test_script(
            &dir,
            "fake_prover_ok",
            "echo 'Boogie program verifier finished with 2 verified, 0 errors'\necho 'Verification successful'\nexit 0",
            "echo Boogie program verifier finished with 2 verified, 0 errors\r\necho Verification successful\r\nexit /b 0",
        );
        let ok_adapter = SuiProverAdapter::new(ok_bin.to_string_lossy().to_string());
        let ok_tel = ok_adapter
            .execute_package(&pkg, Some("boogie"), Some("z3"), 10)
            .expect("ok script should execute");
        assert_eq!(ok_tel.verified_targets, 2);
        assert_eq!(ok_tel.boogie_vc_count, 2);
        assert!(ok_tel.is_non_vacuous_proof());

        let ce_bin = write_test_script(
            &dir,
            "fake_prover_ce",
            "echo 'error: prover::ensures does not hold'\necho 'Boogie program verifier finished with 0 verified, 1 error'\nexit 1",
            "echo error: prover::ensures does not hold\r\necho Boogie program verifier finished with 0 verified, 1 error\r\nexit /b 1",
        );
        let ce_adapter = SuiProverAdapter::new(ce_bin.to_string_lossy().to_string());
        let ce_tel = ce_adapter
            .execute_package(&pkg, None, None, 10)
            .expect("counterexample run returns parsed telemetry");
        assert_eq!(ce_tel.verified_targets, 0);
        assert_eq!(ce_tel.boogie_vc_count, 1);
        assert!(!ce_tel.is_non_vacuous_proof());

        let fail_bin = write_test_script(
            &dir,
            "fake_prover_fail",
            "echo 'Failed to build Move modules: Unbound module' >&2\nexit 1",
            "echo Failed to build Move modules: Unbound module 1>&2\r\nexit /b 1",
        );
        let fail_adapter = SuiProverAdapter::new(fail_bin.to_string_lossy().to_string());
        let fail_err = fail_adapter
            .execute_package(&pkg, None, None, 10)
            .unwrap_err();
        assert!(matches!(
            fail_err,
            AdapterExecutionStatus::CompilationFailed(_)
        ));

        let _ = std::fs::remove_dir_all(&dir);
    }
}
