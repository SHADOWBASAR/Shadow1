//! IPC Validation Queue Hooks:
//! - Online `W2_VERSION_SKEW` Revela V1->V2 upgrade-diff hook (`shadow_adapter_decompiler`)
//! - Real-time Static-to-Formal MSL spec synthesis (`sui-prover --modules <mod> --split-paths --explain`, 45s cap)

use serde::{Deserialize, Serialize};
use std::path::{Path, PathBuf};

/// Maximum allowed wall-clock timeout for real-time `sui-prover` MSL verification (seconds).
pub const REALTIME_MSL_PROVER_TIMEOUT_SECS: u64 = 45;

/// Result of an online `W2_VERSION_SKEW` Revela V1->V2 bytecode upgrade diff check.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct W2VersionSkewReport {
    pub protocol: String,
    pub v1_module_path: String,
    pub v2_module_path: String,
    pub version_skew_detected: bool,
    pub added_functions: Vec<String>,
    pub removed_functions: Vec<String>,
    pub modified_functions: Vec<String>,
    pub summary: String,
}

/// Result of real-time Static-to-Formal MSL spec synthesis + bounded `sui-prover` invocation.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MslProverSynthesisOutcome {
    pub module_name: String,
    pub function_name: String,
    pub spec_path: PathBuf,
    pub cli_args: Vec<String>,
    pub timeout_secs: u64,
    pub executed: bool,
    pub exit_code: i32,
    pub stdout: String,
    pub stderr: String,
}

fn extract_move_fun_signatures(src: &str) -> Vec<String> {
    let mut out = Vec::new();
    for line in src.lines() {
        let trimmed = line.trim();
        if let Some(after) = trimmed.split("fun ").nth(1) {
            if let Some(name) = after
                .split(|c: char| !c.is_ascii_alphanumeric() && c != '_')
                .next()
            {
                if !name.is_empty() {
                    out.push(trimmed.to_string());
                }
            }
        }
    }
    out
}

/// Runs the online `W2_VERSION_SKEW` Revela V1->V2 upgrade-diff hook on two decompiled/source Move
/// modules and emits a structured `W2VersionSkewReport`.
pub fn run_w2_version_skew_upgrade_diff_hook(
    protocol: &str,
    v1_path: &Path,
    v2_path: &Path,
) -> Result<W2VersionSkewReport, String> {
    let v1_src = std::fs::read_to_string(v1_path).map_err(|e| {
        format!(
            "W2_VERSION_SKEW failed reading V1 {}: {}",
            v1_path.display(),
            e
        )
    })?;
    let v2_src = std::fs::read_to_string(v2_path).map_err(|e| {
        format!(
            "W2_VERSION_SKEW failed reading V2 {}: {}",
            v2_path.display(),
            e
        )
    })?;

    let v1_sigs = extract_move_fun_signatures(&v1_src);
    let v2_sigs = extract_move_fun_signatures(&v2_src);
    let v1_refs: Vec<&str> = v1_sigs.iter().map(|s| s.as_str()).collect();
    let v2_refs: Vec<&str> = v2_sigs.iter().map(|s| s.as_str()).collect();

    let diff = crate::framework_adapters::UnifiedFrameworkController::extract_revela_upgrade_diff(
        protocol, &v1_refs, protocol, &v2_refs,
    );
    let skew = !diff.added_functions.is_empty()
        || !diff.removed_functions.is_empty()
        || !diff.modified_functions.is_empty();
    let summary = if skew {
        format!(
            "W2_VERSION_SKEW detected on {}: +{} / -{} / ~{} functions",
            protocol,
            diff.added_functions.len(),
            diff.removed_functions.len(),
            diff.modified_functions.len()
        )
    } else {
        format!(
            "W2_VERSION_SKEW clean on {}: V1/V2 function surface identical",
            protocol
        )
    };

    Ok(W2VersionSkewReport {
        protocol: protocol.to_string(),
        v1_module_path: v1_path.display().to_string(),
        v2_module_path: v2_path.display().to_string(),
        version_skew_detected: skew,
        added_functions: diff.added_functions,
        removed_functions: diff.removed_functions,
        modified_functions: diff.modified_functions,
        summary,
    })
}

/// Builds the real-time `sui-prover` CLI arguments (`--modules <mod> --split-paths --explain`)
/// and synthesizes a companion Move Specification Language (MSL) `spec` file under `package_dir/sources/`.
pub fn build_msl_spec_and_sui_prover_args(
    package_dir: &Path,
    module_name: &str,
    function_name: &str,
    invariant_expr: &str,
) -> Result<(PathBuf, Vec<String>), String> {
    let mod_clean = module_name.trim();
    let fn_clean = function_name.trim();
    if mod_clean.is_empty() || fn_clean.is_empty() {
        return Err("module_name and function_name must be non-empty".to_string());
    }
    let inv = if invariant_expr.trim().is_empty() {
        "aborts_if false;"
    } else {
        invariant_expr.trim()
    };

    let spec_dir = package_dir.join("sources");
    std::fs::create_dir_all(&spec_dir)
        .map_err(|e| format!("failed creating {}: {}", spec_dir.display(), e))?;
    let safe_mod = mod_clean.replace([':', '/', '\\'], "_");
    let spec_path = spec_dir.join(format!("shadow_msl_{}.move", safe_mod));
    let msl_body = format!(
        "// Auto-synthesized Static-to-Formal MSL Spec (PKG-126)\nspec module {{\n    pragma verify = true;\n}}\nspec {} {{\n    {}\n}}\n",
        fn_clean, inv
    );
    std::fs::write(&spec_path, msl_body)
        .map_err(|e| format!("failed writing {}: {}", spec_path.display(), e))?;

    let args = vec![
        "--modules".to_string(),
        mod_clean.to_string(),
        "--split-paths".to_string(),
        "--explain".to_string(),
    ];
    Ok((spec_path, args))
}

/// Builds Move-2024 `#[spec(prove)]` companion spec + `sui-prover 1.5.3` CLI args
/// (`-p <companion_dir> --split-paths 4 --explain`) when `package_dir/Move.toml` exists.
pub fn build_move2024_companion_spec_and_prover_args(
    package_dir: &Path,
    target_protocol: &str,
    module_name: &str,
    function_name: &str,
    invariant_expr: &str,
) -> Result<(PathBuf, Vec<String>), String> {
    let spec_pkg_dir =
        crate::vm_execution_bridge::VmExecutionBridge::generate_dynamic_companion_spec_package(
            package_dir,
            target_protocol,
            module_name,
            function_name,
            "IPC_COMPANION_001",
            invariant_expr,
        )
        .map_err(|e| format!("failed generating companion spec package: {}", e))?;
    let opts = crate::vm_execution_bridge::SuiProverRunOptions {
        timeout_secs: REALTIME_MSL_PROVER_TIMEOUT_SECS,
        functions: vec![],
        modules: vec![],
        explain: true,
        split_paths: Some(4),
        use_array_theory: false,
        skip_fun_no_abort: true,
    };
    let args = crate::vm_execution_bridge::VmExecutionBridge::build_sui_prover_precision_args(
        &spec_pkg_dir,
        None,
        &opts,
    );
    Ok((spec_pkg_dir, args))
}

/// Synthesizes a real-time MSL / Move-2024 companion spec and invokes `sui-prover`
/// with a strict 45s timeout cap (failing closed with `executed=false` when `sui-prover` is absent).
pub async fn synthesize_and_run_sui_prover_msl_spec(
    package_dir: &Path,
    module_name: &str,
    function_name: &str,
    invariant_expr: &str,
    timeout_secs: u64,
) -> Result<MslProverSynthesisOutcome, String> {
    let (spec_path, cli_args) = if package_dir.join("Move.toml").is_file() {
        let proto = package_dir
            .file_name()
            .and_then(|n| n.to_str())
            .unwrap_or("target");
        build_move2024_companion_spec_and_prover_args(
            package_dir,
            proto,
            module_name,
            function_name,
            invariant_expr,
        )?
    } else {
        build_msl_spec_and_sui_prover_args(package_dir, module_name, function_name, invariant_expr)?
    };
    let capped_timeout = timeout_secs.clamp(1, REALTIME_MSL_PROVER_TIMEOUT_SECS);

    let bin = if tokio::fs::try_exists("/usr/local/bin/sui-prover")
        .await
        .unwrap_or(false)
    {
        "/usr/local/bin/sui-prover"
    } else {
        "sui-prover"
    };

    let mut cmd = tokio::process::Command::new(bin);
    cmd.current_dir(package_dir)
        .args(&cli_args)
        .kill_on_drop(true);

    match tokio::time::timeout(std::time::Duration::from_secs(capped_timeout), cmd.output()).await {
        Ok(Ok(out)) => Ok(MslProverSynthesisOutcome {
            module_name: module_name.to_string(),
            function_name: function_name.to_string(),
            spec_path,
            cli_args,
            timeout_secs: capped_timeout,
            executed: true,
            exit_code: out.status.code().unwrap_or(-1),
            stdout: String::from_utf8_lossy(&out.stdout).to_string(),
            stderr: String::from_utf8_lossy(&out.stderr).to_string(),
        }),
        Ok(Err(e)) => Ok(MslProverSynthesisOutcome {
            module_name: module_name.to_string(),
            function_name: function_name.to_string(),
            spec_path,
            cli_args,
            timeout_secs: capped_timeout,
            executed: false,
            exit_code: 127,
            stdout: String::new(),
            stderr: format!("ToolUnavailable: sui-prover error: {}", e),
        }),
        Err(_) => Ok(MslProverSynthesisOutcome {
            module_name: module_name.to_string(),
            function_name: function_name.to_string(),
            spec_path,
            cli_args,
            timeout_secs: capped_timeout,
            executed: true,
            exit_code: 124,
            stdout: String::new(),
            stderr: format!("Timeout: sui-prover exceeded {}s cap", capped_timeout),
        }),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_w2_version_skew_upgrade_diff_hook_detects_v1_v2_drift() {
        let base = std::env::temp_dir().join(format!("shadow_w2_skew_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        std::fs::create_dir_all(&base).unwrap();

        let v1 = base.join("v1.move");
        let v2 = base.join("v2.move");
        std::fs::write(
            &v1,
            "module 0x1::pool {\n    public fun swap(a: u64): u64 { a }\n}\n",
        )
        .unwrap();
        std::fs::write(
            &v2,
            "module 0x1::pool {\n    public fun swap(a: u64): u64 { a + 1 }\n    public fun flash_borrow(b: u64): u64 { b }\n}\n",
        )
        .unwrap();

        let report = run_w2_version_skew_upgrade_diff_hook("cetus_clmm", &v1, &v2)
            .expect("W2_VERSION_SKEW hook must succeed");
        assert!(report.version_skew_detected);
        assert!(report
            .added_functions
            .iter()
            .any(|f| f.contains("flash_borrow")));

        let _ = std::fs::remove_dir_all(&base);
    }

    #[test]
    fn test_build_msl_spec_and_sui_prover_args_emits_required_flags() {
        let base = std::env::temp_dir().join(format!("shadow_msl_spec_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        std::fs::create_dir_all(&base).unwrap();

        let (spec_path, args) =
            build_msl_spec_and_sui_prover_args(&base, "pool", "swap", "ensures result > 0;")
                .expect("MSL synthesis must succeed");
        assert!(spec_path.is_file());
        let body = std::fs::read_to_string(&spec_path).unwrap();
        assert!(body.contains("spec swap"));
        assert!(body.contains("ensures result > 0;"));
        assert_eq!(
            args,
            vec![
                "--modules".to_string(),
                "pool".to_string(),
                "--split-paths".to_string(),
                "--explain".to_string(),
            ]
        );

        let _ = std::fs::remove_dir_all(&base);
    }

    #[test]
    fn test_build_move2024_companion_spec_and_prover_args_uses_split_paths_4() {
        let base = std::env::temp_dir().join(format!("shadow_m24_spec_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        std::fs::create_dir_all(base.join("sources")).unwrap();
        std::fs::write(
            base.join("Move.toml"),
            "[package]\nname = \"demo_pkg\"\nversion = \"0.0.1\"\n[addresses]\ndemo_pkg = \"0x0\"\n",
        )
        .unwrap();
        std::fs::write(
            base.join("sources/pool.move"),
            "module demo_pkg::pool {\n    public fun swap(amount: u64): u64 { amount }\n}\n",
        )
        .unwrap();

        let (spec_dir, args) = build_move2024_companion_spec_and_prover_args(
            &base,
            "demo_pkg",
            "pool",
            "swap",
            "result > 0",
        )
        .expect("Move-2024 companion spec must succeed");
        assert!(spec_dir.join("Move.toml").is_file());
        assert!(args.windows(2).any(|w| w == ["--split-paths", "4"]));
        assert!(args.contains(&"--explain".to_string()));

        let _ = std::fs::remove_dir_all(&spec_dir);
        let _ = std::fs::remove_dir_all(&base);
    }
}
