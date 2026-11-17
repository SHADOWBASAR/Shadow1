//! Authoritative Sui Move Compiler Diagnostic & Bytecode Digest Extractor.
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::path::Path;

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub enum CompilerAdapterStatus {
    Success,
    ToolUnavailable(String),
    BuildFailed(String),
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CompiledPackageArtifact {
    pub package_name: String,
    pub package_digest: String,
    pub modules: Vec<String>,
    pub edition: String,
}

pub struct SuiCompilerAdapter {
    pub binary_path: String,
}

impl SuiCompilerAdapter {
    pub fn new(binary_path: impl Into<String>) -> Self {
        Self {
            binary_path: binary_path.into(),
        }
    }

    /// Builds the normalized CLI command: `sui move build --dump-bytecode-as-base64 --path <path>`.
    pub fn build_command(&self, package_path: &str, extra_args: &[&str]) -> Vec<String> {
        let mut cmd = vec![
            self.binary_path.clone(),
            "move".to_string(),
            "build".to_string(),
            "--path".to_string(),
            package_path.to_string(),
        ];
        for arg in extra_args {
            cmd.push(arg.to_string());
        }
        cmd
    }

    /// Computes the deterministic SHA256 package digest across sorted module bytecodes.
    pub fn compute_package_digest(module_bytecodes: &[(&str, &[u8])]) -> String {
        let mut sorted = module_bytecodes.to_vec();
        sorted.sort_by_key(|(name, _)| *name);

        let mut hasher = Sha256::new();
        for (name, bytes) in sorted {
            hasher.update(name.as_bytes());
            hasher.update(bytes);
        }
        let result = hasher.finalize();
        format!("sha256:{:x}", result)
    }

    pub fn check_binary_available(&self) -> Result<(), CompilerAdapterStatus> {
        if Path::new(&self.binary_path).exists() {
            Ok(())
        } else {
            Err(CompilerAdapterStatus::ToolUnavailable(format!(
                "sui binary not found at {}",
                self.binary_path
            )))
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_sui_compiler_cli_builder() {
        let adapter = SuiCompilerAdapter::new("sui");
        let cmd = adapter.build_command("fixtures/navi_prime", &["--dump-bytecode-as-base64"]);
        assert_eq!(cmd[0], "sui");
        assert_eq!(cmd[1], "move");
        assert_eq!(cmd[2], "build");
        assert_eq!(cmd[3], "--path");
        assert_eq!(cmd[4], "fixtures/navi_prime");
        assert_eq!(cmd[5], "--dump-bytecode-as-base64");
    }

    #[test]
    fn test_bytecode_digest_extractor() {
        let bytecodes = vec![
            ("market", &[0x01, 0x02, 0x03][..]),
            ("lending_pool", &[0x04, 0x05][..]),
        ];
        let digest1 = SuiCompilerAdapter::compute_package_digest(&bytecodes);
        assert!(digest1.starts_with("sha256:"));

        // Permuting order should give the exact same digest because modules are sorted
        let bytecodes_permuted = vec![
            ("lending_pool", &[0x04, 0x05][..]),
            ("market", &[0x01, 0x02, 0x03][..]),
        ];
        let digest2 = SuiCompilerAdapter::compute_package_digest(&bytecodes_permuted);
        assert_eq!(digest1, digest2);
    }

    #[test]
    fn test_compiler_tool_unavailable_honest_status() {
        let adapter = SuiCompilerAdapter::new("/usr/bin/missing_sui_compiler");
        assert!(matches!(
            adapter.check_binary_available(),
            Err(CompilerAdapterStatus::ToolUnavailable(_))
        ));
    }
}
