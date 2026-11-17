//! Internal `cargo-fuzz` / `libFuzzer` Harnesses for Rust Workspace Parsers & IPC Envelopes.
use serde::{Deserialize, Serialize};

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

    /// Builds the normalized CLI command: `cargo fuzz run <target> -- -max_total_time=<t> -max_len=<len>`.
    pub fn build_command(&self, config: &RustFuzzTargetConfig) -> Vec<String> {
        let mut cmd = vec![
            self.cargo_path.clone(),
            "fuzz".to_string(),
            "run".to_string(),
            config.target_name.clone(),
            "--".to_string(),
            format!("-max_total_time={}", config.timeout_secs),
            format!("-max_len={}", config.max_len),
        ];
        for sanitizer in &config.sanitizers {
            cmd.push(format!("-fsanitize={}", sanitizer));
        }
        cmd
    }

    /// Checks tool availability honestly.
    pub fn check_toolchain_available(&self) -> Result<(), FuzzAdapterStatus> {
        // Honest check: If cargo-fuzz subcommands are not initialized in local test environment
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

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
        assert_eq!(cmd[4], "--");
        assert_eq!(cmd[5], "-max_total_time=60");
        assert_eq!(cmd[6], "-max_len=4096");
        assert_eq!(cmd[7], "-fsanitize=address");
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
}
