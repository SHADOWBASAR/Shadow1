//! Internal `cargo-fuzz` / `libFuzzer` Harnesses for Rust Workspace Parsers & IPC Envelopes.
use serde::{Deserialize, Serialize};
use std::io::Read;
use std::path::Path;
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub enum FuzzAdapterStatus {
    Executed,
    ToolUnavailable(String),
    CrashFound(String),
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RustFuzzTargetConfig {
    pub target_name: String,
    pub max_len: usize,
    pub timeout_secs: u32,
    pub sanitizers: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct FuzzExecutionResult {
    pub target_name: String,
    pub total_execs: u64,
    pub execs_per_sec: u64,
    pub crashes_found: usize,
    pub corpus_size: usize,
}

pub struct RustFuzzRunner {
    pub cargo_path: String,
}

impl RustFuzzRunner {
    pub fn new(cargo_path: impl Into<String>) -> Self {
        Self {
            cargo_path: cargo_path.into(),
        }
    }

    /// Builds the normalized CLI command: `cargo fuzz run <target> [--sanitizer <s>] -- -max_total_time=<t> -max_len=<len>`.
    pub fn build_command(&self, config: &RustFuzzTargetConfig) -> Vec<String> {
        let mut cmd = vec![
            self.cargo_path.clone(),
            "fuzz".to_string(),
            "run".to_string(),
            config.target_name.clone(),
        ];
        for sanitizer in &config.sanitizers {
            cmd.push("--sanitizer".to_string());
            cmd.push(sanitizer.clone());
        }
        cmd.push("--".to_string());
        cmd.push(format!("-max_total_time={}", config.timeout_secs));
        cmd.push(format!("-max_len={}", config.max_len));
        cmd
    }

    /// Verifies `cargo fuzz --version` genuinely succeeds; returns `ToolUnavailable` if missing.
    pub fn check_toolchain_available(&self) -> Result<(), FuzzAdapterStatus> {
        let path_str = self.cargo_path.trim();
        if path_str.is_empty() {
            return Err(FuzzAdapterStatus::ToolUnavailable(
                "cargo binary path is empty".to_string(),
            ));
        }

        let output = Command::new(path_str)
            .args(["fuzz", "--version"])
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .output()
            .map_err(|e| {
                FuzzAdapterStatus::ToolUnavailable(format!(
                    "failed invoking '{} fuzz --version': {}",
                    path_str, e
                ))
            })?;

        let stdout = String::from_utf8_lossy(&output.stdout);
        let stderr = String::from_utf8_lossy(&output.stderr);
        let lower = format!("{}\n{}", stdout, stderr).to_lowercase();

        if !output.status.success()
            || lower.contains("no such command")
            || lower.contains("not installed")
        {
            return Err(FuzzAdapterStatus::ToolUnavailable(format!(
                "cargo-fuzz unavailable via '{}' (exit {:?}): {}",
                path_str,
                output.status.code(),
                if stderr.trim().is_empty() {
                    stdout.trim()
                } else {
                    stderr.trim()
                }
            )));
        }

        Ok(())
    }

    /// Executes a `cargo fuzz run <target>` campaign via `std::process::Command` in an optional working directory.
    pub fn execute_target_in_dir(
        &self,
        config: &RustFuzzTargetConfig,
        working_dir: Option<&Path>,
    ) -> Result<FuzzExecutionResult, FuzzAdapterStatus> {
        self.check_toolchain_available()?;

        if config.target_name.trim().is_empty() {
            return Err(FuzzAdapterStatus::ToolUnavailable(
                "fuzz target_name must not be empty".to_string(),
            ));
        }

        let full_cmd = self.build_command(config);
        let args = &full_cmd[1..];

        let mut cmd = Command::new(&self.cargo_path);
        cmd.args(args).stdout(Stdio::piped()).stderr(Stdio::piped());
        if let Some(dir) = working_dir {
            cmd.current_dir(dir);
        }

        let start = Instant::now();
        let timeout = Duration::from_secs((config.timeout_secs.max(1) as u64).saturating_add(30));

        let mut child = cmd.spawn().map_err(|e| {
            FuzzAdapterStatus::ToolUnavailable(format!(
                "failed spawning '{} fuzz run': {}",
                self.cargo_path, e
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
                        return Err(FuzzAdapterStatus::ToolUnavailable(format!(
                            "cargo-fuzz target '{}' exceeded {}s hard timeout",
                            config.target_name,
                            timeout.as_secs()
                        )));
                    }
                    std::thread::sleep(Duration::from_millis(10));
                }
                Err(e) => {
                    let _ = child.kill();
                    let _ = stdout_handle.join();
                    let _ = stderr_handle.join();
                    return Err(FuzzAdapterStatus::ToolUnavailable(format!(
                        "error waiting for cargo-fuzz: {}",
                        e
                    )));
                }
            }
        };

        let stdout = stdout_handle.join().unwrap_or_default();
        let stderr = stderr_handle.join().unwrap_or_default();
        let combined = format!("{}\n{}", stdout, stderr);
        let parsed = parse_libfuzzer_output(&config.target_name, &combined);

        let lower = combined.to_lowercase();
        let crash_detected = parsed.crashes_found > 0
            || lower.contains("error: libfuzzer:")
            || lower.contains("summary: addresssanitizer:")
            || lower.contains("summary: undefinedbehaviorsanitizer:")
            || lower.contains("panicked at")
            || lower.contains("test unit written to");

        if crash_detected {
            return Err(FuzzAdapterStatus::CrashFound(format!(
                "cargo-fuzz target '{}' discovered crash (execs={}): {}",
                config.target_name,
                parsed.total_execs,
                combined
                    .lines()
                    .find(|l| {
                        let ll = l.to_lowercase();
                        ll.contains("error: libfuzzer")
                            || ll.contains("summary:")
                            || ll.contains("panicked at")
                            || ll.contains("test unit written to")
                    })
                    .unwrap_or("crash artifact emitted")
                    .trim()
            )));
        }

        if !status.success() {
            return Err(FuzzAdapterStatus::ToolUnavailable(format!(
                "cargo-fuzz run '{}' exited with {:?}: {}",
                config.target_name,
                status.code(),
                if stderr.trim().is_empty() {
                    stdout.trim()
                } else {
                    stderr.trim()
                }
            )));
        }

        Ok(parsed)
    }

    /// Executes a `cargo fuzz run <target>` campaign via `std::process::Command`.
    pub fn execute_target(
        &self,
        config: &RustFuzzTargetConfig,
    ) -> Result<FuzzExecutionResult, FuzzAdapterStatus> {
        self.execute_target_in_dir(config, None)
    }
}

fn parse_libfuzzer_output(target_name: &str, combined: &str) -> FuzzExecutionResult {
    let mut total_execs = 0u64;
    let mut execs_per_sec = 0u64;
    let mut corpus_size = 0usize;
    let mut crashes_found = 0usize;

    for line in combined.lines() {
        let trimmed = line.trim();
        if let Some(rest) = trimmed.strip_prefix("stat::number_of_executed_units:") {
            if let Ok(v) = rest.trim().parse::<u64>() {
                total_execs = total_execs.max(v);
            }
        }
        if let Some(idx) = trimmed.find('#') {
            let digits: String = trimmed[idx + 1..]
                .chars()
                .take_while(|c| c.is_ascii_digit())
                .collect();
            if let Ok(v) = digits.parse::<u64>() {
                total_execs = total_execs.max(v);
            }
        }
        if let Some(idx) = trimmed.find("exec/s:") {
            let digits: String = trimmed[idx + "exec/s:".len()..]
                .chars()
                .skip_while(|c| !c.is_ascii_digit())
                .take_while(|c| c.is_ascii_digit())
                .collect();
            if let Ok(v) = digits.parse::<u64>() {
                execs_per_sec = execs_per_sec.max(v);
            }
        }
        if let Some(idx) = trimmed.find("corp:") {
            let digits: String = trimmed[idx + "corp:".len()..]
                .chars()
                .skip_while(|c| !c.is_ascii_digit())
                .take_while(|c| c.is_ascii_digit())
                .collect();
            if let Ok(v) = digits.parse::<usize>() {
                corpus_size = corpus_size.max(v);
            }
        }
        let lower = trimmed.to_lowercase();
        if lower.contains("test unit written to") || lower.contains("crash-") {
            crashes_found = crashes_found.saturating_add(1);
        }
    }

    FuzzExecutionResult {
        target_name: target_name.to_string(),
        total_execs,
        execs_per_sec,
        crashes_found,
        corpus_size,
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

#[cfg(test)]
mod tests {
    use super::*;
    use std::path::PathBuf;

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
    fn test_cargo_fuzz_command_builder() {
        let runner = RustFuzzRunner::new("cargo");
        let config = RustFuzzTargetConfig {
            target_name: "fuzz_property_spec_parser".to_string(),
            max_len: 4096,
            timeout_secs: 60,
            sanitizers: vec!["address".to_string()],
        };
        let cmd = runner.build_command(&config);
        assert_eq!(cmd[0], "cargo");
        assert_eq!(cmd[1], "fuzz");
        assert_eq!(cmd[2], "run");
        assert_eq!(cmd[3], "fuzz_property_spec_parser");
        assert_eq!(cmd[4], "--sanitizer");
        assert_eq!(cmd[5], "address");
        assert_eq!(cmd[6], "--");
        assert_eq!(cmd[7], "-max_total_time=60");
        assert_eq!(cmd[8], "-max_len=4096");
    }

    #[test]
    fn test_fuzz_execution_result_serialization() {
        let result = FuzzExecutionResult {
            target_name: "fuzz_bcs_decoder".to_string(),
            total_execs: 1_250_000,
            execs_per_sec: 25_000,
            crashes_found: 0,
            corpus_size: 450,
        };
        let serialized = serde_json::to_string(&result).expect("must serialize");
        assert!(serialized.contains("fuzz_bcs_decoder"));
        assert!(serialized.contains("1250000"));
    }

    #[test]
    fn test_check_toolchain_available_reports_missing_honestly() {
        let missing = RustFuzzRunner::new("/nonexistent/bin/cargo");
        assert!(matches!(
            missing.check_toolchain_available(),
            Err(FuzzAdapterStatus::ToolUnavailable(_))
        ));

        let dir =
            std::env::temp_dir().join(format!("shadow_rust_fuzz_unavail_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();
        let no_subcmd = write_test_script(
            &dir,
            "fake_cargo_no_fuzz",
            "echo 'error: no such command: fuzz' >&2\nexit 101",
            "echo error: no such command: fuzz 1>&2\r\nexit /b 101",
        );
        let runner = RustFuzzRunner::new(no_subcmd.to_string_lossy().to_string());
        assert!(matches!(
            runner.check_toolchain_available(),
            Err(FuzzAdapterStatus::ToolUnavailable(_))
        ));

        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn test_execute_target_success_and_crash_found() {
        let dir =
            std::env::temp_dir().join(format!("shadow_rust_fuzz_exec_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();

        let ok_script = write_test_script(
            &dir,
            "fake_cargo_fuzz_ok",
            "if [ \"$1\" = \"fuzz\" ] && [ \"$2\" = \"--version\" ]; then echo 'cargo-fuzz 0.12.0'; exit 0; fi\necho '#1250000 DONE cov: 120 ft: 410 corp: 450/12Kb lim: 4096 exec/s: 25000' >&2\necho 'stat::number_of_executed_units: 1250000' >&2\nexit 0",
            "if \"%1\"==\"fuzz\" if \"%2\"==\"--version\" (\r\n  echo cargo-fuzz 0.12.0\r\n  exit /b 0\r\n)\r\necho #1250000 DONE cov: 120 ft: 410 corp: 450/12Kb lim: 4096 exec/s: 25000 1>&2\r\necho stat::number_of_executed_units: 1250000 1>&2\r\nexit /b 0",
        );

        let config = RustFuzzTargetConfig {
            target_name: "fuzz_bcs_decoder".to_string(),
            max_len: 4096,
            timeout_secs: 5,
            sanitizers: vec!["address".to_string()],
        };
        let runner = RustFuzzRunner::new(ok_script.to_string_lossy().to_string());
        let res = runner
            .execute_target(&config)
            .expect("clean fuzz run should succeed");
        assert_eq!(res.target_name, "fuzz_bcs_decoder");
        assert_eq!(res.total_execs, 1_250_000);
        assert_eq!(res.execs_per_sec, 25_000);
        assert_eq!(res.corpus_size, 450);
        assert_eq!(res.crashes_found, 0);

        let crash_script = write_test_script(
            &dir,
            "fake_cargo_fuzz_crash",
            "if [ \"$1\" = \"fuzz\" ] && [ \"$2\" = \"--version\" ]; then echo 'cargo-fuzz 0.12.0'; exit 0; fi\necho 'ERROR: libFuzzer: deadly signal' >&2\necho 'Test unit written to ./crash-deadbeef' >&2\nexit 77",
            "if \"%1\"==\"fuzz\" if \"%2\"==\"--version\" (\r\n  echo cargo-fuzz 0.12.0\r\n  exit /b 0\r\n)\r\necho ERROR: libFuzzer: deadly signal 1>&2\r\necho Test unit written to ./crash-deadbeef 1>&2\r\nexit /b 77",
        );
        let crash_runner = RustFuzzRunner::new(crash_script.to_string_lossy().to_string());
        let crash_err = crash_runner.execute_target(&config).unwrap_err();
        assert!(matches!(crash_err, FuzzAdapterStatus::CrashFound(_)));

        let _ = std::fs::remove_dir_all(&dir);
    }
}
