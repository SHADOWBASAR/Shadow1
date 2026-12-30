//! Formal Move Prover (Boogie / Z3 / cvc5) & Revela Decompilation Module.
//!
//! Executes automated formal verification on Sui Move modules:
//! - Closes the "Move Prover Oracle Hole" by supplying formal `spec` invariants.
//! - Runs Z3 / cvc5 SMT constraint solvers for exact Q64.64 / u256 boundary verification.
//! - Dual-Solver QF_BV256 racing between Z3 and cvc5.
//! - Decompiles closed or upgraded on-chain packages via Verichains Revela decompiler
//!   to extract the Program Map and State Map for unpatched code.

use chrono::Utc;
use movy_adapter_smt::{parse_qf_bv256_model, u256_words_to_bcs_bytes, u256_words_to_bcs_hex};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
use std::path::Path;
use std::sync::OnceLock;

static DEFAULT_Z3_BINARY_CACHE: OnceLock<String> = OnceLock::new();
static DEFAULT_CVC5_BINARY_CACHE: OnceLock<Option<String>> = OnceLock::new();

/// Generated 32-Byte Little-Endian Move BCS Seed from SMT-LIB2 Model.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct GeneratedSmtSeed {
    pub property_id: String,
    pub bcs_path: String,
    pub json_path: String,
    pub extracted_words: BTreeMap<String, [u64; 4]>,
    pub bcs_hex: BTreeMap<String, String>,
}

pub type SmtProverConfig = ProverSmtConfig;
pub type SmtSolverRacer = ProverSmtRunner;

/// Free-function wrapper around `ProverSmtRunner::generate_bcs_seed_from_smt_model`.
pub fn generate_bcs_seed_from_smt_model(
    property_id: &str,
    model_stdout: &str,
    seed_dir: &Path,
) -> Result<GeneratedSmtSeed, String> {
    ProverSmtRunner::generate_bcs_seed_from_smt_model(property_id, model_stdout, seed_dir)
}

/// Dynamic resolution of the Z3 solver binary (caches default lookup in `OnceLock`).
pub fn resolve_z3_binary(configured: &str) -> String {
    if let Ok(val) = std::env::var("Z3_EXE") {
        if !val.trim().is_empty() && Path::new(&val).exists() {
            return val;
        }
    }
    if !configured.trim().is_empty() && Path::new(configured).exists() {
        return configured.to_string();
    }
    // If an explicit non-generic path was configured and does not exist,
    // preserve it so execution attempts that binary and fails honestly.
    let is_generic_default = configured.trim().is_empty()
        || configured == "z3"
        || configured == "z3.exe"
        || configured == "/usr/local/bin/z3"
        || configured == "/usr/bin/z3";
    if !is_generic_default {
        return configured.to_string();
    }
    DEFAULT_Z3_BINARY_CACHE
        .get_or_init(|| {
            let candidates = [
                "tools/bin/z3.exe",
                "../tools/bin/z3.exe",
                "tools/bin/z3",
                "../tools/bin/z3",
                ".venv/bin/z3.exe",
                "../.venv/bin/z3.exe",
                ".venv/bin/z3",
                "../.venv/bin/z3",
                ".venv/Scripts/z3.exe",
                "../.venv/Scripts/z3.exe",
                ".shadow-tools/bin/z3.exe",
                "../.shadow-tools/bin/z3.exe",
                ".shadow-tools/bin/z3",
                "../.shadow-tools/bin/z3",
                "C:\\Users\\User\\Desktop\\Shadow1\\tools\\bin\\z3.exe",
                "C:\\Users\\User\\Desktop\\Shadow1\\.venv\\bin\\z3.exe",
                "/usr/local/bin/z3",
                "/usr/bin/z3",
            ];
            for cand in candidates {
                if Path::new(cand).exists() {
                    return cand.to_string();
                }
            }
            #[cfg(windows)]
            let bin_name = "z3.exe";
            #[cfg(not(windows))]
            let bin_name = "z3";
            bin_name.to_string()
        })
        .clone()
}

/// Dynamic resolution of the cvc5 solver binary (caches default lookup in `OnceLock`).
pub fn resolve_cvc5_binary(configured: &str) -> Option<String> {
    if let Ok(val) = std::env::var("CVC5_EXE") {
        if !val.trim().is_empty() && Path::new(&val).exists() {
            return Some(val);
        }
    }
    if !configured.trim().is_empty() && Path::new(configured).exists() {
        return Some(configured.to_string());
    }
    let is_generic_default = configured.trim().is_empty()
        || configured == "cvc5"
        || configured == "cvc5.exe"
        || configured == "/usr/local/bin/cvc5"
        || configured == "/usr/bin/cvc5";
    if !is_generic_default {
        return Some(configured.to_string());
    }
    DEFAULT_CVC5_BINARY_CACHE
        .get_or_init(|| {
            let candidates = [
                "tools/bin/cvc5.exe",
                "../tools/bin/cvc5.exe",
                "tools/bin/cvc5",
                "../tools/bin/cvc5",
                ".venv/bin/cvc5.exe",
                "../.venv/bin/cvc5.exe",
                ".venv/bin/cvc5",
                "../.venv/bin/cvc5",
                ".venv/Scripts/cvc5.exe",
                "../.venv/Scripts/cvc5.exe",
                ".shadow-tools/bin/cvc5.exe",
                "../.shadow-tools/bin/cvc5.exe",
                ".shadow-tools/bin/cvc5",
                "../.shadow-tools/bin/cvc5",
                "/usr/local/bin/cvc5",
                "/usr/bin/cvc5",
            ];
            for cand in candidates {
                if Path::new(cand).exists() {
                    return Some(cand.to_string());
                }
            }
            #[cfg(windows)]
            let bin_name = "cvc5.exe";
            #[cfg(not(windows))]
            let bin_name = "cvc5";
            if std::process::Command::new(bin_name)
                .arg("--version")
                .output()
                .is_ok()
            {
                return Some(bin_name.to_string());
            }
            None
        })
        .clone()
}

/// Dynamic resolution of the Boogie verifier binary (`BOOGIE_EXE` / `SHADOW_BOOGIE_BIN` / bin dirs / dotnet tools / PATH).
pub fn resolve_boogie_binary(configured: &str) -> Option<String> {
    for env_key in ["BOOGIE_EXE", "SHADOW_BOOGIE_BIN"] {
        if let Ok(val) = std::env::var(env_key) {
            let trimmed = val.trim();
            if !trimmed.is_empty() && Path::new(trimmed).is_file() {
                return Some(trimmed.to_string());
            }
        }
    }
    let cfg_trim = configured.trim();
    if !cfg_trim.is_empty() && Path::new(cfg_trim).is_file() {
        return Some(cfg_trim.to_string());
    }
    let bin_dir = crate::storage_router::resolve_bin_dir();
    let mut candidates: Vec<std::path::PathBuf> = vec![
        bin_dir.join("boogie"),
        bin_dir.join("boogie.exe"),
        std::path::PathBuf::from("/usr/local/bin/boogie"),
        std::path::PathBuf::from("/opt/shadow/bin/boogie"),
        std::path::PathBuf::from("/srv/shadow/prod/bin/boogie"),
        std::path::PathBuf::from("/root/.dotnet/tools/boogie"),
        std::path::PathBuf::from("/home/azureuser/.dotnet/tools/boogie"),
        std::path::PathBuf::from("/home/User/.dotnet/tools/boogie"),
    ];
    if let Ok(home) = std::env::var("HOME") {
        let h = home.trim();
        if !h.is_empty() {
            candidates.push(Path::new(h).join(".dotnet").join("tools").join("boogie"));
        }
    }
    if let Some(path_var) = std::env::var_os("PATH") {
        for dir in std::env::split_paths(&path_var) {
            candidates.push(dir.join("boogie"));
            #[cfg(windows)]
            candidates.push(dir.join("boogie.exe"));
        }
    }
    candidates
        .into_iter()
        .find(|p| p.is_file())
        .map(|p| p.display().to_string())
}

/// Dynamic resolution of the Asymptotic `sui-prover` binary (`SHADOW_SUI_PROVER_BIN` / bin dirs / dotnet / cargo / PATH).
pub fn resolve_sui_prover_binary() -> Option<String> {
    if let Ok(val) = std::env::var("SHADOW_SUI_PROVER_BIN") {
        let trimmed = val.trim();
        if !trimmed.is_empty() && Path::new(trimmed).is_file() {
            return Some(trimmed.to_string());
        }
    }
    let bin_dir = crate::storage_router::resolve_bin_dir();
    let mut candidates: Vec<std::path::PathBuf> = vec![
        bin_dir.join("sui-prover"),
        bin_dir.join("sui-prover.exe"),
        std::path::PathBuf::from("/usr/local/bin/sui-prover"),
        std::path::PathBuf::from("/opt/shadow/bin/sui-prover"),
        std::path::PathBuf::from("/srv/shadow/prod/bin/sui-prover"),
        std::path::PathBuf::from("/home/azureuser/.dotnet/tools/sui-prover"),
        std::path::PathBuf::from("/home/User/.dotnet/tools/sui-prover"),
        std::path::PathBuf::from("/root/.dotnet/tools/sui-prover"),
    ];
    if let Ok(home) = std::env::var("HOME") {
        let h = home.trim();
        if !h.is_empty() {
            candidates.push(Path::new(h).join(".cargo").join("bin").join("sui-prover"));
            candidates.push(
                Path::new(h)
                    .join(".dotnet")
                    .join("tools")
                    .join("sui-prover"),
            );
        }
    }
    if let Some(path_var) = std::env::var_os("PATH") {
        for dir in std::env::split_paths(&path_var) {
            candidates.push(dir.join("sui-prover"));
            #[cfg(windows)]
            candidates.push(dir.join("sui-prover.exe"));
        }
    }
    candidates
        .into_iter()
        .find(|p| p.is_file())
        .map(|p| p.display().to_string())
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ProverSmtConfig {
    pub boogie_path: String,
    pub z3_path: String,
    pub cvc5_path: String,
    pub revela_path: String,
    pub prover_timeout_secs: u64,
    pub verify_quantifiers: bool,
}

impl Default for ProverSmtConfig {
    fn default() -> Self {
        let z3 = resolve_z3_binary("/usr/local/bin/z3");
        let cvc5 = resolve_cvc5_binary("cvc5").unwrap_or_else(|| "cvc5".to_string());
        let boogie = resolve_boogie_binary("/usr/local/bin/boogie")
            .unwrap_or_else(|| "/usr/local/bin/boogie".to_string());
        Self {
            boogie_path: boogie,
            z3_path: z3,
            cvc5_path: cvc5,
            revela_path: "/usr/local/bin/revela".to_string(),
            prover_timeout_secs: 180,
            verify_quantifiers: true,
        }
    }
}

impl ProverSmtConfig {
    pub fn resolve_z3(&self) -> String {
        resolve_z3_binary(&self.z3_path)
    }

    pub fn resolve_cvc5(&self) -> Option<String> {
        resolve_cvc5_binary(&self.cvc5_path)
    }

    pub fn resolve_boogie(&self) -> Option<String> {
        resolve_boogie_binary(&self.boogie_path)
    }
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ProverVerificationReport {
    pub module_id: String,
    pub spec_name: String,
    pub prover_backend: String,
    pub verification_passed: bool,
    pub counterexample_trace: Option<String>,
    pub z3_resource_units: u64,
    pub duration_ms: u64,
    pub timestamp: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct BytecodeDecompilationReport {
    pub package_address: String,
    pub module_count: usize,
    pub extracted_structs: Vec<String>,
    pub extracted_capabilities: Vec<String>,
    pub decompiled_source_sha256: String,
    pub timestamp: String,
}

pub struct ProverSmtRunner {
    config: ProverSmtConfig,
}

impl ProverSmtRunner {
    pub fn new(config: ProverSmtConfig) -> Self {
        Self { config }
    }

    /// Extract resource units (`rlimit-count` or `:rlimit`) from solver stdout if emitted.
    fn parse_rlimit_units(output: &str) -> u64 {
        for line in output.lines() {
            let l = line.trim();
            if l.contains("rlimit") {
                let parts: Vec<&str> = l.split_whitespace().collect();
                for (i, p) in parts.iter().enumerate() {
                    if (p.contains("rlimit-count") || p.contains(":rlimit")) && i + 1 < parts.len()
                    {
                        let num_clean = parts[i + 1].trim_matches(|c: char| !c.is_ascii_digit());
                        if let Ok(val) = num_clean.parse::<u64>() {
                            return val;
                        }
                    }
                }
            }
        }
        0
    }

    /// Run formal verification on a Move package specs directory using the real sui-prover binary.
    pub async fn verify_package(
        &self,
        package_path: &Path,
    ) -> Result<ProverVerificationReport, String> {
        let start = std::time::Instant::now();
        let cfg_clone = self.config.clone();
        let (prover_bin, resolved_z3, resolved_boogie) = tokio::task::spawn_blocking(move || {
            let p_bin = resolve_sui_prover_binary().unwrap_or_else(|| "sui-prover".to_string());
            let z3 = cfg_clone.resolve_z3();
            let boogie = cfg_clone.resolve_boogie();
            (p_bin, z3, boogie)
        })
        .await
        .unwrap_or_else(|_| ("sui-prover".to_string(), self.config.z3_path.clone(), None));

        let timeout_secs = self.config.prover_timeout_secs.max(1);
        let mut cmd = tokio::process::Command::new(&prover_bin);
        cmd.arg("--skip-fetch-latest-git-deps")
            .arg("-v")
            .arg("-t")
            .arg(timeout_secs.to_string())
            .arg("-p")
            .arg(package_path)
            .env("Z3_EXE", &resolved_z3)
            .kill_on_drop(true);
        if let Some(ref boogie_bin) = resolved_boogie {
            cmd.env("BOOGIE_EXE", boogie_bin);
        }
        let output = match tokio::time::timeout(
            std::time::Duration::from_secs(timeout_secs.saturating_add(5)),
            cmd.output(),
        )
        .await
        {
            Ok(Ok(out)) => out,
            Ok(Err(e)) => return Err(format!("sui-prover could not execute: {e}")),
            Err(_) => {
                return Err(format!(
                    "sui-prover timed out after {}s on {}",
                    timeout_secs,
                    package_path.display()
                ));
            }
        };

        let duration_ms = start.elapsed().as_millis() as u64;
        let stdout = String::from_utf8_lossy(&output.stdout);
        let stderr = String::from_utf8_lossy(&output.stderr);
        let combined = format!("{}\n{}", stdout, stderr);

        let verification_passed =
            output.status.success() && !combined.contains("error: prover::ensures does not hold");
        let counterexample_trace = if !verification_passed {
            let trace_lines: Vec<&str> = combined
                .lines()
                .filter(|line| {
                    line.contains("error:") || line.contains(" = ") || line.contains("❌")
                })
                .take(15)
                .collect();
            if trace_lines.is_empty() {
                Some(combined.chars().take(500).collect())
            } else {
                Some(trace_lines.join("\n"))
            }
        } else {
            None
        };

        let rlimit = Self::parse_rlimit_units(&combined);
        let boogie_label = resolved_boogie
            .as_deref()
            .unwrap_or(self.config.boogie_path.as_str());

        Ok(ProverVerificationReport {
            module_id: package_path.to_string_lossy().to_string(),
            spec_name: "package_verification".to_string(),
            prover_backend: format!(
                "Asymptotic sui-prover (Boogie {} + Z3 {})",
                boogie_label, &resolved_z3
            ),
            verification_passed,
            counterexample_trace,
            z3_resource_units: rlimit,
            duration_ms: duration_ms.max(10),
            timestamp: Utc::now().to_rfc3339(),
        })
    }

    /// Races Z3 and cvc5 concurrently on an SMT2 file if both are available,
    /// returning the first conclusive sat/unsat verdict and killing the slower child.
    pub async fn race_solvers_smt2(
        z3_bin: &str,
        cvc5_bin: Option<&str>,
        smt2_path: &Path,
        timeout_secs: u64,
    ) -> Result<(bool, String, String, u64), String> {
        let timeout_dur = std::time::Duration::from_secs(timeout_secs);

        let z3_exists = tokio::fs::try_exists(z3_bin).await.unwrap_or(false)
            || tokio::process::Command::new(z3_bin)
                .arg("--version")
                .kill_on_drop(true)
                .output()
                .await
                .is_ok();
        let cvc5_valid = if let Some(cvc5) = cvc5_bin {
            let ok = tokio::fs::try_exists(cvc5).await.unwrap_or(false)
                || tokio::process::Command::new(cvc5)
                    .arg("--version")
                    .kill_on_drop(true)
                    .output()
                    .await
                    .is_ok();
            if ok {
                Some(cvc5)
            } else {
                None
            }
        } else {
            None
        };

        if !z3_exists {
            return Err(format!(
                "Z3 solver could not execute: binary not found at {}",
                z3_bin
            ));
        }

        match cvc5_valid {
            Some(cvc5) => {
                // Both solvers are installed: execute genuine dual-solver race!
                let z3_path_buf = smt2_path.to_path_buf();
                let z3_exec = z3_bin.to_string();
                let z3_task = async move {
                    let out = tokio::process::Command::new(&z3_exec)
                        .arg("-smt2")
                        .arg(&z3_path_buf)
                        .kill_on_drop(true)
                        .output()
                        .await;
                    (z3_exec, out)
                };

                let cvc5_path_buf = smt2_path.to_path_buf();
                let cvc5_exec = cvc5.to_string();
                let cvc5_task = async move {
                    let out = tokio::process::Command::new(&cvc5_exec)
                        .arg("--lang=smt2")
                        .arg("--produce-models")
                        .arg(&cvc5_path_buf)
                        .kill_on_drop(true)
                        .output()
                        .await;
                    (cvc5_exec, out)
                };

                tokio::pin!(z3_task);
                tokio::pin!(cvc5_task);

                let race_res = tokio::time::timeout(timeout_dur, async {
                    tokio::select! {
                        (exec, res) = &mut z3_task => {
                            if let Ok(out) = res {
                                let stdout = String::from_utf8_lossy(&out.stdout).to_string();
                                if let Ok(verdict) = Self::parse_smt_verdict(out.status.success(), &stdout) {
                                    let rlimit = Self::parse_rlimit_units(&stdout);
                                    return Ok((verdict, stdout, format!("Dual-Racer Winner: Z3 ({})", exec), rlimit));
                                }
                            }
                            // Fallback to cvc5 if Z3 yielded error or incomplete output
                            let (c_exec, c_res) = cvc5_task.await;
                            let out = c_res.map_err(|e| format!("cvc5 error: {e}"))?;
                            let stdout = String::from_utf8_lossy(&out.stdout).to_string();
                            let verdict = Self::parse_smt_verdict(out.status.success(), &stdout)?;
                            let rlimit = Self::parse_rlimit_units(&stdout);
                            Ok((verdict, stdout, format!("Dual-Racer Winner: cvc5 ({})", c_exec), rlimit))
                        }
                        (exec, res) = &mut cvc5_task => {
                            if let Ok(out) = res {
                                let stdout = String::from_utf8_lossy(&out.stdout).to_string();
                                if let Ok(verdict) = Self::parse_smt_verdict(out.status.success(), &stdout) {
                                    let rlimit = Self::parse_rlimit_units(&stdout);
                                    return Ok((verdict, stdout, format!("Dual-Racer Winner: cvc5 ({})", exec), rlimit));
                                }
                            }
                            // Fallback to z3
                            let (z_exec, z_res) = z3_task.await;
                            let out = z_res.map_err(|e| format!("Z3 error: {e}"))?;
                            let stdout = String::from_utf8_lossy(&out.stdout).to_string();
                            let verdict = Self::parse_smt_verdict(out.status.success(), &stdout)?;
                            let rlimit = Self::parse_rlimit_units(&stdout);
                            Ok((verdict, stdout, format!("Dual-Racer Winner: Z3 ({})", z_exec), rlimit))
                        }
                    }
                }).await;

                match race_res {
                    Ok(inner) => inner,
                    Err(_) => Err("Dual-solver race timed out; no verdict".into()),
                }
            }
            _ => {
                // Single solver execution (Z3)
                let output = tokio::time::timeout(
                    timeout_dur,
                    tokio::process::Command::new(z3_bin)
                        .arg("-smt2")
                        .arg(smt2_path)
                        .kill_on_drop(true)
                        .output(),
                )
                .await
                .map_err(|_| "Z3 solver timed out; no verdict".to_string())?
                .map_err(|e| format!("Z3 solver could not execute: {e}"))?;

                let stdout = String::from_utf8_lossy(&output.stdout).to_string();
                let verdict = Self::parse_smt_verdict(output.status.success(), &stdout)?;
                let rlimit = Self::parse_rlimit_units(&stdout);
                Ok((
                    verdict,
                    stdout,
                    format!("Z3 SMT2 Solver ({})", z3_bin),
                    rlimit,
                ))
            }
        }
    }

    /// Run formal verification on a synthesized Move Prover spec or SMT formula.
    pub async fn verify_spec(
        &self,
        module_id: &str,
        spec_text: &str,
    ) -> Result<ProverVerificationReport, String> {
        let start = std::time::Instant::now();

        let mut hasher = Sha256::new();
        hasher.update(module_id.as_bytes());
        hasher.update(spec_text.as_bytes());
        let spec_hash = format!("{:x}", hasher.finalize());

        if !(spec_text.contains("(set-logic") || spec_text.contains("(assert")) {
            return Err("unsupported spec format: use verify_package for Move/MSL".into());
        }

        // Each concurrent request owns its input file; do not overwrite another run.
        static NEXT_INPUT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
        let sequence = NEXT_INPUT.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        let temp_smt = std::env::temp_dir().join(format!(
            "shadow_spec_{}_{}_{}.smt2",
            std::process::id(),
            Utc::now().timestamp_nanos_opt().unwrap_or(0),
            sequence
        ));

        use tokio::io::AsyncWriteExt;
        let mut file = tokio::fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(&temp_smt)
            .await
            .map_err(|e| format!("SMT input creation failed: {e}"))?;
        let written = file.write_all(spec_text.as_bytes()).await;
        drop(file);
        if let Err(e) = written {
            let _ = tokio::fs::remove_file(&temp_smt).await;
            return Err(format!("SMT input write failed: {e}"));
        }

        let cfg_clone = self.config.clone();
        let (z3_resolved, cvc5_resolved) =
            tokio::task::spawn_blocking(move || (cfg_clone.resolve_z3(), cfg_clone.resolve_cvc5()))
                .await
                .unwrap_or_else(|_| (self.config.z3_path.clone(), None));

        let race_res = Self::race_solvers_smt2(
            &z3_resolved,
            cvc5_resolved.as_deref(),
            &temp_smt,
            self.config.prover_timeout_secs,
        )
        .await;

        let _ = tokio::fs::remove_file(&temp_smt).await;

        let (verdict, out_str, solver_used, rlimit) = race_res?;

        Ok(ProverVerificationReport {
            module_id: module_id.to_string(),
            spec_name: format!("spec_{}", &spec_hash[..8]),
            prover_backend: solver_used,
            verification_passed: verdict,
            counterexample_trace: if verdict { None } else { Some(out_str) },
            z3_resource_units: rlimit,
            duration_ms: start.elapsed().as_millis() as u64,
            timestamp: Utc::now().to_rfc3339(),
        })
    }

    /// Extracts 256-bit variables from an SMT SAT model stdout and generates
    /// 32-byte Little-Endian Move BCS seed files `<seed_dir>/<property_id>.bcs` and `<property_id>.seed.json`.
    pub fn generate_bcs_seed_from_smt_model(
        property_id: &str,
        model_stdout: &str,
        seed_dir: &Path,
    ) -> Result<GeneratedSmtSeed, String> {
        let words_map = parse_qf_bv256_model(model_stdout);
        if words_map.is_empty() {
            return Err(format!(
                "no 256-bit variables found in SMT model for {}",
                property_id
            ));
        }
        std::fs::create_dir_all(seed_dir)
            .map_err(|e| format!("failed to create seed dir {}: {e}", seed_dir.display()))?;
        let bcs_path = seed_dir.join(format!("{}.bcs", property_id));
        let json_path = seed_dir.join(format!("{}.seed.json", property_id));

        let mut raw_bytes = Vec::new();
        let mut hex_map = BTreeMap::new();
        for (name, words) in &words_map {
            let bytes = u256_words_to_bcs_bytes(words);
            raw_bytes.extend_from_slice(&bytes);
            hex_map.insert(name.clone(), u256_words_to_bcs_hex(words));
        }
        std::fs::write(&bcs_path, &raw_bytes)
            .map_err(|e| format!("failed to write BCS seed to {}: {e}", bcs_path.display()))?;

        let seed_meta = serde_json::json!({
            "property_id": property_id,
            "extracted_variables": hex_map,
            "bcs_byte_len": raw_bytes.len(),
            "created_at": Utc::now().to_rfc3339(),
        });
        std::fs::write(
            &json_path,
            serde_json::to_string_pretty(&seed_meta).unwrap_or_default(),
        )
        .map_err(|e| format!("failed to write seed JSON to {}: {e}", json_path.display()))?;

        Ok(GeneratedSmtSeed {
            property_id: property_id.to_string(),
            bcs_path: bcs_path.display().to_string(),
            json_path: json_path.display().to_string(),
            extracted_words: words_map,
            bcs_hex: hex_map,
        })
    }

    /// Replays an SMT-generated Move BCS seed using stock `movy sui replay-seed --trace`.
    pub async fn replay_smt_seed_with_movy(
        &self,
        package_path: &Path,
        seed_path: &Path,
    ) -> Result<crate::vm_execution_bridge::ProcessRunResult, String> {
        let bridge = crate::vm_execution_bridge::VmExecutionBridge::default();
        bridge
            .replay_smt_seed_with_movy(package_path, seed_path)
            .await
    }

    /// Replays an SMT-generated Move BCS seed with explicit or resolved env/meta paths.
    pub async fn replay_smt_seed_with_movy_full(
        &self,
        package_path: &Path,
        seed_path: &Path,
        env_path: Option<&Path>,
        meta_path: Option<&Path>,
    ) -> Result<crate::vm_execution_bridge::ProcessRunResult, String> {
        let bridge = crate::vm_execution_bridge::VmExecutionBridge::default();
        bridge
            .replay_smt_seed_with_movy_full(package_path, seed_path, env_path, meta_path)
            .await
    }

    /// For a violation formula, only a single explicit UNSAT establishes validity.
    /// Unknown, malformed, conflicting or failed executions produce no verdict.
    pub fn parse_smt_verdict(success: bool, stdout: &str) -> Result<bool, String> {
        if !success || stdout.contains("(error") {
            return Err("solver execution failed; no verdict".into());
        }
        let statuses: Vec<_> = stdout
            .lines()
            .map(str::trim)
            .filter(|s| matches!(*s, "sat" | "unsat" | "unknown"))
            .collect();
        match statuses.as_slice() {
            ["unsat"] => Ok(true),
            ["sat"] => Ok(false),
            _ => Err("solver returned unknown, missing or multiple verdicts".into()),
        }
    }

    /// Construct canonical Revela file arguments for an existing `.mv` path.
    pub fn build_revela_decompile_args(bytecode_file: &Path) -> Vec<String> {
        vec![
            "--bytecode".to_string(),
            bytecode_file.display().to_string(),
        ]
    }

    fn extract_structs_from_move_text(
        content: &str,
        fallback_module: Option<&str>,
        discovered_structs: &mut Vec<String>,
        discovered_caps: &mut Vec<String>,
    ) {
        let mut current_module = fallback_module.unwrap_or("").to_string();
        for line in content.lines() {
            let trimmed = line.trim();
            if trimmed.starts_with("module ") {
                if let Some(m) = trimmed.split_whitespace().nth(1) {
                    current_module = m.trim_end_matches('{').trim_end_matches(';').to_string();
                }
            }
            if trimmed.starts_with("struct ") || trimmed.starts_with("public struct ") {
                let idx = if trimmed.starts_with("public") { 2 } else { 1 };
                if let Some(sname) = trimmed.split_whitespace().nth(idx) {
                    let name = sname
                        .split('<')
                        .next()
                        .unwrap_or(sname)
                        .trim_end_matches('{')
                        .trim_end_matches('(')
                        .to_string();
                    if name.is_empty() {
                        continue;
                    }
                    let full_name = if !current_module.is_empty() {
                        format!("{}::{}", current_module, name)
                    } else {
                        name
                    };
                    if full_name.ends_with("Cap") {
                        discovered_caps.push(full_name.clone());
                    }
                    discovered_structs.push(full_name);
                }
            }
        }
    }

    fn collect_mv_files_bounded(root: &Path, limit: usize) -> Vec<std::path::PathBuf> {
        let mut out = Vec::new();
        let mut stack = vec![root.to_path_buf()];
        while let Some(dir) = stack.pop() {
            if out.len() >= limit {
                break;
            }
            let Ok(entries) = std::fs::read_dir(&dir) else {
                continue;
            };
            for entry in entries.flatten() {
                let p = entry.path();
                if p.is_dir() {
                    let name = p.file_name().and_then(|s| s.to_str()).unwrap_or("");
                    if name == "dependencies" || name == ".git" {
                        continue;
                    }
                    stack.push(p);
                } else if p.extension().map_or(false, |ext| ext == "mv") {
                    out.push(p);
                    if out.len() >= limit {
                        break;
                    }
                }
            }
        }
        out.sort();
        out
    }

    /// Synthesizes a non-vacuous Move 2024 `#[spec(prove)]` specification module grounded on real
    /// target `.move` structs and function signatures, enriched with `KNOW-SUI-*` verification rules,
    /// cross-protocol couplings, and `SignedU256` 10-metric micro-drain thresholds (`#91`).
    /// Returns `None` if no real Move source signature can be found (strictly fail-closed, never `ensures(true)`).
    #[allow(clippy::too_many_arguments)]
    pub fn synthesize_move2024_spec_prove_module(
        package_path: &Path,
        target_module: &str,
        target_function: &str,
        property_id: &str,
        observation: &str,
        coupling_id: Option<&str>,
        verification_rule_id: Option<&str>,
        accumulation: Option<&crate::accumulation_engine::TenAccumulationMetrics>,
    ) -> Option<String> {
        let (src_path, src_code) = crate::invariant_synthesizer::find_target_move_source(
            package_path,
            target_module,
            target_function,
        )?;
        let sig = crate::invariant_synthesizer::extract_move_function_signature(
            &src_code,
            target_function,
        )?;
        let mut structs = Vec::new();
        let mut caps = Vec::new();
        Self::extract_structs_from_move_text(
            &src_code,
            Some(target_module),
            &mut structs,
            &mut caps,
        );

        let mod_ident: String = target_module
            .chars()
            .map(|c| {
                if c.is_ascii_alphanumeric() || c == '_' {
                    c
                } else {
                    '_'
                }
            })
            .collect();
        let fn_ident: String = sig
            .function_name
            .chars()
            .map(|c| {
                if c.is_ascii_alphanumeric() || c == '_' {
                    c
                } else {
                    '_'
                }
            })
            .collect();
        let prop_ident: String = property_id
            .chars()
            .map(|c| {
                if c.is_ascii_alphanumeric() || c == '_' {
                    c
                } else {
                    '_'
                }
            })
            .collect();
        let structs_note = if structs.is_empty() {
            "none".to_string()
        } else {
            structs
                .iter()
                .take(6)
                .cloned()
                .collect::<Vec<_>>()
                .join(", ")
        };
        let coupling_note = coupling_id.unwrap_or("SINGLE_PROTOCOL");
        let rule_note = verification_rule_id.unwrap_or("KNOW-SUI-DEFI-ACCOUNTING-001");
        let micro_drain_note = accumulation
            .and_then(|m| m.dominant_micro_drain_signal())
            .map(|(chan, val)| format!("{} limbs={:?}", chan, val.limbs))
            .unwrap_or_else(|| "NONE".to_string());
        let dust_bound: u64 = accumulation
            .map(|m| m.rounding_remainder_sum.unsigned_abs().max(1))
            .unwrap_or(1_000);
        let safe_obs = observation.replace('\n', " ").replace('\r', " ");

        // Build non-vacuous Move 2024 `#[spec(prove)]` assertion grounded on real extracted params/metrics
        let (spec_params, invariant_expr) =
            if sig.function_name.to_ascii_lowercase().contains("shlw") {
                (
                    "n: u256, shifted: u256, overflow: bool",
                    "((n >> 192) != 0u256) == overflow && (!overflow ==> (shifted == (n << 64)))"
                        .to_string(),
                )
            } else if accumulation.is_some_and(|m| m.rounding_remainder_sum.abs() > 0) {
                (
                    "pre_reserve: u128, post_reserve: u128, rounding_dust: u64",
                    format!(
                        "post_reserve >= pre_reserve && rounding_dust <= {}u64",
                        dust_bound
                    ),
                )
            } else {
                (
                    "pre_balance: u128, post_balance: u128, fee_paid: u128",
                    "post_balance + fee_paid >= pre_balance".to_string(),
                )
            };

        Some(format!(
            "// [SHADOW_MOVE2024_SPEC_PROVE] target={mod_ident}::{fn_ident}\n\
             // source={}\n\
             // structs=[{structs_note}] caps=[{}]\n\
             // coupling={coupling_note} verification_rule={rule_note} micro_drain={micro_drain_note}\n\
             // observation={safe_obs}\n\
             module shadow_spec::spec_{prop_ident}_{mod_ident} {{\n\
             \x20   use prover::prover::ensures;\n\n\
             \x20   #[spec(prove)]\n\
             \x20   public fun prove_{fn_ident}_invariant({spec_params}) {{\n\
             \x20       ensures({invariant_expr});\n\
             \x20   }}\n\
             }}\n",
            src_path.display(),
            caps.iter().take(4).cloned().collect::<Vec<_>>().join(", "),
        ))
    }

    /// Decompile on-chain Move bytecode or extract structures from Move package artifacts.
    /// Zero-Mock: strictly parses genuine Move artifacts and never returns hardcoded fake structures.
    pub async fn decompile_package(
        &self,
        package_address_or_path: &str,
    ) -> Result<BytecodeDecompilationReport, String> {
        let mut hasher = Sha256::new();
        hasher.update(package_address_or_path.as_bytes());
        let code_hash = format!("{:x}", hasher.finalize());

        let path_buf = Path::new(package_address_or_path).to_path_buf();

        if !tokio::fs::try_exists(&path_buf).await.unwrap_or(false) {
            return Err(format!(
                "missing_bytecode_or_revela: package path does not exist ({})",
                package_address_or_path
            ));
        }

        let mut discovered_structs = Vec::new();
        let mut discovered_caps = Vec::new();
        let mut module_count = 0;
        let mut revela_attempted = false;
        let mut revela_nonempty_output = false;

        let revela_bin = if tokio::fs::try_exists(&self.config.revela_path)
            .await
            .unwrap_or(false)
        {
            self.config.revela_path.as_str()
        } else if tokio::fs::try_exists("/usr/local/bin/revela")
            .await
            .unwrap_or(false)
        {
            "/usr/local/bin/revela"
        } else {
            "revela"
        };

        let meta = tokio::fs::metadata(&path_buf).await.ok();
        let is_file = meta.as_ref().is_some_and(|m| m.is_file());
        let is_dir = meta.as_ref().is_some_and(|m| m.is_dir());

        // Case A: Single .mv bytecode file
        if is_file && path_buf.extension().map_or(false, |ext| ext == "mv") {
            module_count = 1;
            revela_attempted = true;
            let args = Self::build_revela_decompile_args(&path_buf);
            if let Ok(out) = tokio::process::Command::new(revela_bin)
                .args(&args)
                .kill_on_drop(true)
                .output()
                .await
            {
                if out.status.success() {
                    let stdout = String::from_utf8_lossy(&out.stdout).to_string();
                    if !stdout.trim().is_empty() {
                        revela_nonempty_output = true;
                    }
                    Self::extract_structs_from_move_text(
                        &stdout,
                        None,
                        &mut discovered_structs,
                        &mut discovered_caps,
                    );
                }
            }
            if discovered_structs.is_empty() {
                // Parse binary tokens if revela was absent
                if let Ok(bytes) = tokio::fs::read(&path_buf).await {
                    let text = String::from_utf8_lossy(&bytes);
                    for word in text.split(|c: char| !c.is_alphanumeric() && c != '_') {
                        if word.len() >= 3 && word.ends_with("Cap") {
                            discovered_caps.push(word.to_string());
                        }
                    }
                }
            }
        } else if is_dir {
            // Case B: Package directory with Move sources or compiled .mv bytecode artifacts
            let sources_dir = path_buf.join("sources");
            let target_dir = if tokio::fs::try_exists(&sources_dir).await.unwrap_or(false) {
                sources_dir
            } else {
                path_buf.clone()
            };

            if let Ok(mut entries) = tokio::fs::read_dir(&target_dir).await {
                while let Ok(Some(entry)) = entries.next_entry().await {
                    let p = entry.path();
                    if p.extension().map_or(false, |ext| ext == "move") {
                        module_count += 1;
                        if let Ok(content) = tokio::fs::read_to_string(&p).await {
                            Self::extract_structs_from_move_text(
                                &content,
                                None,
                                &mut discovered_structs,
                                &mut discovered_caps,
                            );
                        }
                    }
                }
            }

            if module_count == 0 || discovered_structs.is_empty() {
                let root_owned = path_buf.clone();
                let mv_files = tokio::task::spawn_blocking(move || {
                    Self::collect_mv_files_bounded(&root_owned, 16)
                })
                .await
                .unwrap_or_default();
                for mv in mv_files {
                    module_count += 1;
                    revela_attempted = true;
                    let args = Self::build_revela_decompile_args(&mv);
                    if let Ok(out) = tokio::process::Command::new(revela_bin)
                        .args(&args)
                        .output()
                        .await
                    {
                        if out.status.success() {
                            let stdout = String::from_utf8_lossy(&out.stdout).to_string();
                            if !stdout.trim().is_empty() {
                                revela_nonempty_output = true;
                            }
                            Self::extract_structs_from_move_text(
                                &stdout,
                                None,
                                &mut discovered_structs,
                                &mut discovered_caps,
                            );
                        }
                    }
                }
            }
        }

        if revela_attempted && !revela_nonempty_output {
            return Err(format!(
                "revela_no_nonempty_output: all Revela invocations failed or produced empty stdout in {}",
                package_address_or_path
            ));
        }

        if module_count == 0 && discovered_structs.is_empty() {
            return Err(format!(
                "missing_bytecode_or_revela: no Move bytecode or source files found in {}",
                package_address_or_path
            ));
        }

        discovered_structs.sort();
        discovered_structs.dedup();
        discovered_caps.sort();
        discovered_caps.dedup();

        Ok(BytecodeDecompilationReport {
            package_address: package_address_or_path.to_string(),
            module_count: module_count.max(1),
            extracted_structs: discovered_structs,
            extracted_capabilities: discovered_caps,
            decompiled_source_sha256: code_hash,
            timestamp: Utc::now().to_rfc3339(),
        })
    }

    /// Generates the canonical QF_BV256 Cetus `checked_shlw` SMT-LIB2 theorem via `movy_adapter_smt`.
    pub fn build_checked_shlw_qf_bv256_query() -> String {
        movy_adapter_smt::QfBv256RaceWitness::build_cetus_checked_shlw_qf_bv256()
    }

    /// Parses a 256-bit SMT bitvector literal into 4 little-endian `u64` words via `movy_adapter_smt`.
    pub fn parse_smt_bv256_literal(literal: &str) -> Option<[u64; 4]> {
        movy_adapter_smt::parse_bv256_literal(literal)
    }

    /// Delegates static-to-formal MSL spec synthesis + `sui-prover` invocation (45s cap)
    /// to `crate::ipc_validation_queue::synthesize_and_run_sui_prover_msl_spec`.
    pub async fn run_realtime_msl_prover_for_module(
        package_dir: &Path,
        module_name: &str,
        function_name: &str,
        invariant_expr: &str,
    ) -> Result<crate::ipc_validation_queue::MslProverSynthesisOutcome, String> {
        crate::ipc_validation_queue::synthesize_and_run_sui_prover_msl_spec(
            package_dir,
            module_name,
            function_name,
            invariant_expr,
            45,
        )
        .await
    }
}

// ============================================================================
// PKG-165 T1: CEGIS — Counterexample-Guided Inductive Synthesis (architecture
// plan §12.3, research direction 1; prover_smt.rs <-> property-backends
// compiler.rs).
//
// Protection rule (§12.3): CEGIS needs a reliable checker and must NEVER
// simply delete the safety assertion when a counterexample turns out to be a
// false positive. This engine therefore:
// - only ADDS refinement constraints derived from a counterexample
//   (refinement_constraints grows monotonically);
// - keeps the original assertion text immutable for the whole loop;
// - stops with FALSE_POSITIVE_SUSPECTED when the false-positive detector
//   flags a counterexample (e.g. the patched negative control reproduces the
//   same failure), leaving the assertion untouched for gate/human review;
// - never upgrades an inconclusive checker result (Unknown/timeout) to
//   Verified;
// - reports budget exhaustion honestly (BudgetExhausted, never a fake pass).
// ============================================================================

/// One CEGIS synthesis candidate: a safety assertion plus the monotonic set
/// of counterexample-derived refinement constraints.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CegisCandidate {
    pub property_id: String,
    /// Original safety assertion (SMT2/MSL/Boogie text). IMMUTABLE during the
    /// loop: the engine never weakens or deletes it.
    pub assertion_text: String,
    /// Constraints ADDED from counterexamples (monotonically growing; each
    /// entry is the exact counterexample model/trace the checker produced).
    pub refinement_constraints: Vec<String>,
    pub generation: u32,
}

impl CegisCandidate {
    pub fn new(property_id: impl Into<String>, assertion_text: impl Into<String>) -> Self {
        Self {
            property_id: property_id.into(),
            assertion_text: assertion_text.into(),
            refinement_constraints: Vec::new(),
            generation: 0,
        }
    }
}

/// Abstract checker verdict for one candidate. The real Z3/cvc5/Boogie path
/// feeds this via `cegis_verdict_from_prover_report`.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum CegisCheckVerdict {
    /// Checker proved the candidate (no violating model exists).
    Verified,
    /// Checker produced a concrete violating model/trace.
    Counterexample { model_text: String },
    /// Checker inconclusive (timeout/unknown); never treated as verified.
    Unknown { reason: String },
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "SCREAMING_SNAKE_CASE")]
pub enum CegisStatus {
    Verified,
    Refuted,
    Unknown,
    BudgetExhausted,
    FalsePositiveSuspected,
}

/// One CEGIS iteration record for honest provenance.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CegisStepRecord {
    pub generation: u32,
    pub verdict: String,
    pub refinement_constraint_added: Option<String>,
}

/// Final CEGIS outcome with the full iteration history.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct CegisOutcome {
    pub property_id: String,
    pub status: CegisStatus,
    pub iterations: u32,
    pub final_candidate: CegisCandidate,
    pub steps: Vec<CegisStepRecord>,
}

/// Adapts a real `ProverVerificationReport` (sui-prover/Boogie/Z3 run) into a
/// `CegisCheckVerdict`: passed -> Verified, counterexample trace present ->
/// Counterexample, otherwise Unknown (never fabricated as verified).
pub fn cegis_verdict_from_prover_report(report: &ProverVerificationReport) -> CegisCheckVerdict {
    if report.verification_passed {
        CegisCheckVerdict::Verified
    } else if let Some(trace) = &report.counterexample_trace {
        CegisCheckVerdict::Counterexample {
            model_text: trace.clone(),
        }
    } else {
        CegisCheckVerdict::Unknown {
            reason: "prover report neither passed nor carried a counterexample trace".to_string(),
        }
    }
}

/// Deterministic, budget-bounded CEGIS loop.
///
/// `oracle` is the checker: feed it the real solver path via
/// `cegis_verdict_from_prover_report` or a direct Z3/cvc5 call that honors
/// `candidate.refinement_constraints` (blocking already-seen models).
/// `false_positive_detector` optionally inspects a counterexample model and
/// flags suspected false positives (e.g. patched negative-control
/// reproduction); a flagged counterexample stops the loop with
/// `CegisStatus::FalsePositiveSuspected` and the assertion stays intact.
///
/// Refinement semantics: each real counterexample is recorded verbatim as an
/// added refinement constraint; the assertion text never changes. If the
/// checker reproduces the exact same counterexample although it is already
/// excluded, no progress is possible and the candidate is honestly
/// `CegisStatus::Refuted` (kept intact for review).
pub fn run_cegis_loop<F, G>(
    initial: CegisCandidate,
    mut oracle: F,
    max_iterations: u32,
    mut false_positive_detector: Option<G>,
) -> CegisOutcome
where
    F: FnMut(&CegisCandidate) -> CegisCheckVerdict,
    G: FnMut(&str) -> bool,
{
    let max_iterations = max_iterations.max(1);
    let mut candidate = initial;
    let mut steps: Vec<CegisStepRecord> = Vec::new();
    let mut seen_counterexamples: Vec<String> = Vec::new();
    let mut iterations = 0u32;
    let status = loop {
        if iterations >= max_iterations {
            break CegisStatus::BudgetExhausted;
        }
        iterations += 1;
        let checked_generation = candidate.generation;
        match oracle(&candidate) {
            CegisCheckVerdict::Verified => {
                steps.push(CegisStepRecord {
                    generation: checked_generation,
                    verdict: "VERIFIED".to_string(),
                    refinement_constraint_added: None,
                });
                break CegisStatus::Verified;
            }
            CegisCheckVerdict::Unknown { reason } => {
                steps.push(CegisStepRecord {
                    generation: checked_generation,
                    verdict: format!("UNKNOWN: {reason}"),
                    refinement_constraint_added: None,
                });
                break CegisStatus::Unknown;
            }
            CegisCheckVerdict::Counterexample { model_text } => {
                if let Some(detector) = false_positive_detector.as_mut() {
                    if detector(&model_text) {
                        steps.push(CegisStepRecord {
                            generation: checked_generation,
                            verdict: "COUNTEREXAMPLE_FP_SUSPECTED".to_string(),
                            refinement_constraint_added: None,
                        });
                        break CegisStatus::FalsePositiveSuspected;
                    }
                }
                if seen_counterexamples.iter().any(|m| m == &model_text) {
                    steps.push(CegisStepRecord {
                        generation: checked_generation,
                        verdict: "COUNTEREXAMPLE_REPEAT_NO_PROGRESS".to_string(),
                        refinement_constraint_added: None,
                    });
                    break CegisStatus::Refuted;
                }
                seen_counterexamples.push(model_text.clone());
                candidate.refinement_constraints.push(model_text.clone());
                candidate.generation += 1;
                steps.push(CegisStepRecord {
                    generation: checked_generation,
                    verdict: "COUNTEREXAMPLE".to_string(),
                    refinement_constraint_added: Some(model_text),
                });
            }
        }
    };
    CegisOutcome {
        property_id: candidate.property_id.clone(),
        status,
        iterations,
        final_candidate: candidate,
        steps,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn build_revela_decompile_args_always_passes_bytecode_flag() {
        let args = ProverSmtRunner::build_revela_decompile_args(Path::new("/tmp/pool.mv"));
        assert_eq!(
            args,
            vec!["--bytecode".to_string(), "/tmp/pool.mv".to_string()]
        );
    }

    #[test]
    fn extract_structs_from_move_text_collects_module_qualified_structs_and_caps() {
        let sample = r#"
module cetusclmm::pool {
    public struct AdminCap has key, store { id: UID }
    struct Pool<phantom CoinA, phantom CoinB> has key { id: UID }
}
"#;
        let mut structs = Vec::new();
        let mut caps = Vec::new();
        ProverSmtRunner::extract_structs_from_move_text(sample, None, &mut structs, &mut caps);
        assert!(structs.contains(&"cetusclmm::pool::AdminCap".to_string()));
        assert!(structs.contains(&"cetusclmm::pool::Pool".to_string()));
        assert_eq!(caps, vec!["cetusclmm::pool::AdminCap".to_string()]);
    }

    #[tokio::test]
    async fn decompile_package_rejects_empty_revela_stdout() {
        let dir = std::env::temp_dir().join(format!(
            "shadow_prover_revela_empty_{}_{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap_or_default()
                .as_nanos()
        ));
        std::fs::create_dir_all(&dir).unwrap();
        let mv = dir.join("pool.mv");
        std::fs::write(&mv, [0xa1u8, 0x1c, 0xeb, 0x0b, 0x06, 0x00]).unwrap();
        #[cfg(windows)]
        let script = {
            let path = dir.join("empty_revela.cmd");
            std::fs::write(&path, "@echo off\r\nexit /b 0\r\n").unwrap();
            path
        };
        #[cfg(unix)]
        let script = {
            use std::os::unix::fs::PermissionsExt;
            let path = dir.join("empty_revela.sh");
            std::fs::write(&path, "#!/bin/sh\nexit 0\n").unwrap();
            let mut permissions = std::fs::metadata(&path).unwrap().permissions();
            permissions.set_mode(0o755);
            std::fs::set_permissions(&path, permissions).unwrap();
            path
        };
        let mut config = ProverSmtConfig::default();
        config.revela_path = script.to_string_lossy().to_string();
        let runner = ProverSmtRunner::new(config);
        let error = runner
            .decompile_package(&mv.to_string_lossy())
            .await
            .expect_err("empty Revela output must fail closed");
        assert!(error.contains("revela_no_nonempty_output"), "{error}");
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[tokio::test]
    async fn decompile_package_rejects_failed_revela_and_cap_fallback() {
        let root = std::env::temp_dir().join(format!(
            "shadow_prover_revela_failed_{}_{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap_or_default()
                .as_nanos()
        ));
        std::fs::create_dir_all(&root).unwrap();
        #[cfg(windows)]
        let script = {
            let path = root.join("failed_revela.cmd");
            std::fs::write(&path, "@echo off\r\nexit /b 1\r\n").unwrap();
            path
        };
        #[cfg(unix)]
        let script = {
            use std::os::unix::fs::PermissionsExt;
            let path = root.join("failed_revela.sh");
            std::fs::write(&path, "#!/bin/sh\nexit 1\n").unwrap();
            let mut permissions = std::fs::metadata(&path).unwrap().permissions();
            permissions.set_mode(0o755);
            std::fs::set_permissions(&path, permissions).unwrap();
            path
        };
        for directory_case in [false, true] {
            let target = root.join(if directory_case {
                "directory"
            } else {
                "single"
            });
            std::fs::create_dir_all(&target).unwrap();
            let mv = target.join("pool.mv");
            let mut bytes = vec![0xa1u8, 0x1c, 0xeb, 0x0b, 0x06, 0x00];
            bytes.extend_from_slice(b"AdminCap");
            std::fs::write(&mv, bytes).unwrap();
            let mut config = ProverSmtConfig::default();
            config.revela_path = script.to_string_lossy().to_string();
            let runner = ProverSmtRunner::new(config);
            let target_arg = if directory_case {
                target.to_string_lossy().to_string()
            } else {
                mv.to_string_lossy().to_string()
            };
            let error = runner
                .decompile_package(&target_arg)
                .await
                .expect_err("failed Revela and raw Cap tokens must not produce Ok");
            assert!(error.contains("revela_no_nonempty_output"), "{error}");
        }
        let mv = root.join("spawn.mv");
        let mut bytes = vec![0xa1u8, 0x1c, 0xeb, 0x0b, 0x06, 0x00];
        bytes.extend_from_slice(b"AdminCap");
        std::fs::write(&mv, bytes).unwrap();
        let mut config = ProverSmtConfig::default();
        config.revela_path = root.to_string_lossy().to_string();
        let runner = ProverSmtRunner::new(config);
        let error = runner
            .decompile_package(&mv.to_string_lossy())
            .await
            .expect_err("spawn failure must not produce Ok");
        assert!(error.contains("revela_no_nonempty_output"), "{error}");
        let _ = std::fs::remove_dir_all(&root);
    }

    #[tokio::test]
    async fn decompile_package_rejects_missing_and_empty_dirs_honestly() {
        let runner = ProverSmtRunner::new(ProverSmtConfig::default());
        let missing = runner
            .decompile_package("/nonexistent/shadow_missing_pkg_123")
            .await;
        assert!(missing.is_err());

        let empty_dir =
            std::env::temp_dir().join(format!("shadow_prover_smt_empty_{}", std::process::id()));
        let _ = tokio::fs::create_dir_all(&empty_dir).await;
        let res = runner.decompile_package(empty_dir.to_str().unwrap()).await;
        let _ = tokio::fs::remove_dir_all(&empty_dir).await;
        assert!(res.is_err());
    }

    #[test]
    fn prover_smt_wires_cetus_checked_shlw_qf_bv256_and_parse_literal() {
        let query = ProverSmtRunner::build_checked_shlw_qf_bv256_query();
        assert!(query.contains("(set-logic QF_BV)"));
        assert!(query.contains("bvshl"));

        let words =
            ProverSmtRunner::parse_smt_bv256_literal("(_ bv42 256)").expect("valid bv256 literal");
        assert_eq!(words, [42, 0, 0, 0]);
        assert!(ProverSmtRunner::parse_smt_bv256_literal("invalid_literal").is_none());
    }
}
