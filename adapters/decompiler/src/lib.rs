//! Verichains `revela_sui` Bytecode Decompiler & AST Upgrade-Diff Adapter.
use serde::{Deserialize, Serialize};
use std::collections::BTreeSet;
use std::path::Path;

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub enum DecompilerStatus {
    Success,
    ToolUnavailable(String),
    DecompilationFailed(String),
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DecompiledModuleArtifact {
    pub module_name: String,
    pub bytecode_sha256: String,
    pub decompiled_fn_ratio: f64,
    pub struct_layout_complete: bool,
    pub source_fidelity: String,
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct AstUpgradeDiffReport {
    pub package_v1: String,
    pub package_v2: String,
    pub added_functions: Vec<String>,
    pub removed_functions: Vec<String>,
    pub modified_functions: Vec<String>,
    pub breaking_changes_detected: bool,
}

pub struct RevelaDecompilerAdapter {
    pub binary_path: String,
}

impl RevelaDecompilerAdapter {
    pub fn new(binary_path: impl Into<String>) -> Self {
        Self {
            binary_path: binary_path.into(),
        }
    }

    /// Builds the normalized CLI command: `revela_sui --bytecode <file> --output <dir>`.
    pub fn build_command(&self, bytecode_file: &str, output_dir: &str) -> Vec<String> {
        vec![
            self.binary_path.clone(),
            "--bytecode".to_string(),
            bytecode_file.to_string(),
            "--output".to_string(),
            output_dir.to_string(),
        ]
    }

    pub fn check_binary_available(&self) -> Result<(), DecompilerStatus> {
        if Path::new(&self.binary_path).exists() {
            Ok(())
        } else {
            Err(DecompilerStatus::ToolUnavailable(format!(
                "revela_sui decompiler binary not found at {}",
                self.binary_path
            )))
        }
    }

    /// Extracts structural AST differences between two versioned Move source files ($V_1 \to V_n$).
    pub fn extract_ast_upgrade_diff(
        pkg_v1_name: &str,
        v1_functions: &[&str],
        pkg_v2_name: &str,
        v2_functions: &[&str],
    ) -> AstUpgradeDiffReport {
        let set1: BTreeSet<&str> = v1_functions.iter().copied().collect();
        let set2: BTreeSet<&str> = v2_functions.iter().copied().collect();

        let added: Vec<String> = set2.difference(&set1).map(|s| s.to_string()).collect();
        let removed: Vec<String> = set1.difference(&set2).map(|s| s.to_string()).collect();
        let breaking = !removed.is_empty();

        AstUpgradeDiffReport {
            package_v1: pkg_v1_name.to_string(),
            package_v2: pkg_v2_name.to_string(),
            added_functions: added,
            removed_functions: removed,
            modified_functions: Vec::new(),
            breaking_changes_detected: breaking,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_revela_cli_builder() {
        let adapter = RevelaDecompilerAdapter::new("revela_sui");
        let cmd = adapter.build_command("input.mv", "output/");
        assert_eq!(cmd[0], "revela_sui");
        assert_eq!(cmd[1], "--bytecode");
        assert_eq!(cmd[2], "input.mv");
        assert_eq!(cmd[3], "--output");
        assert_eq!(cmd[4], "output/");
    }

    #[test]
    fn test_ast_upgrade_diff_detection() {
        let v1_fns = ["deposit", "withdraw", "get_balance"];
        let v2_fns = ["deposit", "withdraw", "get_balance", "flash_loan"];
        let diff = RevelaDecompilerAdapter::extract_ast_upgrade_diff("pool_v1", &v1_fns, "pool_v2", &v2_fns);
        assert_eq!(diff.added_functions, vec!["flash_loan"]);
        assert!(diff.removed_functions.is_empty());
        assert!(!diff.breaking_changes_detected);

        // Breaking change: removed public function
        let v3_fns = ["deposit", "flash_loan"]; // withdraw and get_balance removed
        let diff_break = RevelaDecompilerAdapter::extract_ast_upgrade_diff("pool_v1", &v1_fns, "pool_v3", &v3_fns);
        assert!(diff_break.breaking_changes_detected);
        assert_eq!(diff_break.removed_functions.len(), 2);
    }

    #[test]
    fn test_decompiler_tool_unavailable_honest_status() {
        let adapter = RevelaDecompilerAdapter::new("/usr/local/bin/missing_revela");
        assert!(matches!(
            adapter.check_binary_available(),
            Err(DecompilerStatus::ToolUnavailable(_))
        ));
    }
}
