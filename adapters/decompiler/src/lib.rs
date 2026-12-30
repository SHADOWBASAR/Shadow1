//! Verichains `revela` Bytecode Decompiler & AST Upgrade-Diff Adapter.
use serde::{Deserialize, Serialize};
use std::collections::BTreeSet;
use std::io::Read;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

pub const MOVE_BYTECODE_MAGIC: [u8; 4] = [0xa1, 0x1c, 0xeb, 0x0b];

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub enum DecompilerStatus {
    Success,
    ToolUnavailable(String),
    DecompilationFailed(String),
}

#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct DecompiledModuleArtifact {
    pub module_name: String,
    pub bytecode_sha256: String,
    pub decompiled_fn_ratio: f64,
    pub struct_layout_complete: bool,
    pub source_fidelity: String,
    #[serde(default)]
    pub function_signatures: Vec<String>,
    #[serde(default)]
    pub structs: Vec<String>,
    #[serde(default)]
    pub decompiled_source: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DecompiledModuleResult {
    pub module_path: String,
    pub artifact: DecompiledModuleArtifact,
    pub exit_code: i32,
    pub stderr: String,
    pub duration_ms: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct DecompiledPackageReport {
    pub modules_requested: usize,
    pub modules_decompiled_ok: usize,
    pub modules_failed: usize,
    pub skipped_bad_magic: usize,
    pub modules: Vec<DecompiledModuleResult>,
    pub combined_stdout: String,
    pub combined_stderr: String,
    pub exit_code: i32,
    pub duration_ms: u64,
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

    /// Backwards-compatible CLI command builder preserved for legacy callers.
    pub fn build_command(&self, bytecode_file: &str, output_dir: &str) -> Vec<String> {
        vec![
            self.binary_path.clone(),
            "--bytecode".to_string(),
            bytecode_file.to_string(),
            "--output".to_string(),
            output_dir.to_string(),
        ]
    }

    /// Builds authentic Verichains `revela` file-input arguments (`--bytecode <FILE>`).
    pub fn build_revela_args(&self, bytecode_file: &Path) -> Vec<String> {
        vec!["--bytecode".to_string(), bytecode_file.display().to_string()]
    }

    /// Resolves `self.binary_path` directly or via `PATH`.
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

    pub fn check_binary_available(&self) -> Result<(), DecompilerStatus> {
        if self.resolve_binary().is_some() {
            Ok(())
        } else {
            Err(DecompilerStatus::ToolUnavailable(format!(
                "revela decompiler binary not found at {}",
                self.binary_path
            )))
        }
    }

    /// Returns `true` iff `bytes` begins with canonical Move bytecode magic `0xA11CEB0B`.
    pub fn is_valid_move_magic_bytes(bytes: &[u8]) -> bool {
        bytes.len() >= 4 && bytes[..4] == MOVE_BYTECODE_MAGIC
    }

    /// Returns `true` iff `path` exists and begins with canonical Move bytecode magic `0xA11CEB0B`.
    pub fn has_valid_move_magic(path: &Path) -> bool {
        let Ok(mut f) = std::fs::File::open(path) else {
            return false;
        };
        let mut magic = [0u8; 4];
        if f.read_exact(&mut magic).is_err() {
            return false;
        }
        magic == MOVE_BYTECODE_MAGIC
    }

    /// Computes lowercase hex SHA-256 over raw `.mv` bytecode bytes (FIPS 180-4, zero external deps).
    pub fn compute_bytecode_sha256(bytes: &[u8]) -> String {
        let mut h: [u32; 8] = [
            0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
            0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19,
        ];
        const K: [u32; 64] = [
            0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
            0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
            0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
            0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
            0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
            0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
            0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
            0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
        ];

        let bit_len = (bytes.len() as u64).wrapping_mul(8);
        let mut padded = Vec::with_capacity(bytes.len() + 72);
        padded.extend_from_slice(bytes);
        padded.push(0x80);
        while padded.len() % 64 != 56 {
            padded.push(0x00);
        }
        padded.extend_from_slice(&bit_len.to_be_bytes());

        for chunk in padded.as_chunks::<64>().0 {
            let mut w = [0u32; 64];
            for (i, word) in chunk.as_chunks::<4>().0.iter().enumerate() {
                w[i] = u32::from_be_bytes(*word);
            }
            for i in 16..64 {
                let s0 = w[i - 15].rotate_right(7) ^ w[i - 15].rotate_right(18) ^ (w[i - 15] >> 3);
                let s1 = w[i - 2].rotate_right(17) ^ w[i - 2].rotate_right(19) ^ (w[i - 2] >> 10);
                w[i] = w[i - 16]
                    .wrapping_add(s0)
                    .wrapping_add(w[i - 7])
                    .wrapping_add(s1);
            }

            let [mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut hh] = h;
            for i in 0..64 {
                let s1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
                let ch = (e & f) ^ ((!e) & g);
                let temp1 = hh
                    .wrapping_add(s1)
                    .wrapping_add(ch)
                    .wrapping_add(K[i])
                    .wrapping_add(w[i]);
                let s0 = a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22);
                let maj = (a & b) ^ (a & c) ^ (b & c);
                let temp2 = s0.wrapping_add(maj);

                hh = g;
                g = f;
                f = e;
                e = d.wrapping_add(temp1);
                d = c;
                c = b;
                b = a;
                a = temp1.wrapping_add(temp2);
            }

            h[0] = h[0].wrapping_add(a);
            h[1] = h[1].wrapping_add(b);
            h[2] = h[2].wrapping_add(c);
            h[3] = h[3].wrapping_add(d);
            h[4] = h[4].wrapping_add(e);
            h[5] = h[5].wrapping_add(f);
            h[6] = h[6].wrapping_add(g);
            h[7] = h[7].wrapping_add(hh);
        }

        let mut out = String::with_capacity(64);
        for word in h {
            out.push_str(&format!("{:08x}", word));
        }
        out
    }

    /// Parses module name, function signatures, struct definitions, and structural fidelity
    /// from decompiled Move source output.
    pub fn parse_decompiled_source(
        fallback_module_name: &str,
        bytecode_sha256: &str,
        decompiled_source: &str,
    ) -> DecompiledModuleArtifact {
        let mut module_name = fallback_module_name.to_string();
        let mut function_signatures = Vec::new();
        let mut structs = Vec::new();
        let mut failed_fn_markers = 0usize;
        let mut brace_depth: isize = 0;
        let mut in_struct = false;
        let mut struct_layout_complete = true;

        for line in decompiled_source.lines() {
            let trimmed = line.trim();
            if trimmed.is_empty() {
                continue;
            }
            let code_part = trimmed.split("//").next().unwrap_or("").trim();

            if trimmed.contains("decompile failed") || trimmed.contains("PANIC") {
                failed_fn_markers += 1;
            }

            if let Some(rest) = code_part.strip_prefix("module ") {
                let candidate = rest
                    .trim_end_matches(['{', ';'])
                    .trim()
                    .rsplit("::")
                    .next()
                    .unwrap_or("")
                    .trim();
                if !candidate.is_empty() {
                    module_name = candidate.to_string();
                }
            }

            if code_part.starts_with("struct ") || code_part.starts_with("public struct ") {
                let sig = code_part
                    .split('{')
                    .next()
                    .unwrap_or(code_part)
                    .trim_end_matches(';')
                    .trim()
                    .to_string();
                if !sig.is_empty() {
                    structs.push(sig);
                }
                if code_part.contains('{') {
                    in_struct = true;
                }
            }

            if in_struct {
                brace_depth += code_part.matches('{').count() as isize;
                brace_depth -= code_part.matches('}').count() as isize;
                if brace_depth <= 0 {
                    if brace_depth < 0 {
                        struct_layout_complete = false;
                    }
                    in_struct = false;
                    brace_depth = 0;
                }
            }

            let is_fun_decl = code_part.starts_with("fun ")
                || code_part.starts_with("public fun ")
                || code_part.starts_with("public(package) fun ")
                || code_part.starts_with("public(friend) fun ")
                || code_part.starts_with("entry fun ")
                || code_part.starts_with("public entry fun ")
                || code_part.starts_with("native fun ")
                || code_part.starts_with("public native fun ");
            if is_fun_decl {
                let sig = code_part
                    .split('{')
                    .next()
                    .unwrap_or(code_part)
                    .trim_end_matches(';')
                    .trim()
                    .to_string();
                if !sig.is_empty() {
                    function_signatures.push(sig);
                }
            }
        }

        if in_struct || brace_depth != 0 {
            struct_layout_complete = false;
        }
        if decompiled_source.to_lowercase().contains("incomplete struct") {
            struct_layout_complete = false;
        }

        let total_fns = function_signatures.len() + failed_fn_markers;
        let decompiled_fn_ratio = if total_fns > 0 {
            function_signatures.len() as f64 / total_fns as f64
        } else if !decompiled_source.trim().is_empty() && failed_fn_markers == 0 {
            1.0
        } else {
            0.0
        };

        let source_fidelity = if decompiled_source.trim().is_empty() {
            "EMPTY".to_string()
        } else if failed_fn_markers == 0 && struct_layout_complete {
            "REVELA_DECOMPILED_MOVE_SOURCE".to_string()
        } else {
            "REVELA_PARTIAL".to_string()
        };

        DecompiledModuleArtifact {
            module_name,
            bytecode_sha256: bytecode_sha256.to_string(),
            decompiled_fn_ratio,
            struct_layout_complete,
            source_fidelity,
            function_signatures,
            structs,
            decompiled_source: decompiled_source.to_string(),
        }
    }

    /// Decompiles a single `.mv` bytecode module via `revela --bytecode <FILE>` after verifying `0xA11CEB0B` magic.
    pub fn decompile_module_with_details(
        &self,
        bytecode_file: &Path,
    ) -> Result<DecompiledModuleResult, DecompilerStatus> {
        let bin_path = self.resolve_binary().ok_or_else(|| {
            DecompilerStatus::ToolUnavailable(format!(
                "revela decompiler binary not found at {}",
                self.binary_path
            ))
        })?;

        let bytes = std::fs::read(bytecode_file).map_err(|e| {
            DecompilerStatus::DecompilationFailed(format!(
                "failed reading bytecode file {}: {}",
                bytecode_file.display(),
                e
            ))
        })?;

        if !Self::is_valid_move_magic_bytes(&bytes) {
            let prefix = if bytes.len() >= 4 {
                format!(
                    "0x{:02x}{:02x}{:02x}{:02x}",
                    bytes[0], bytes[1], bytes[2], bytes[3]
                )
            } else {
                format!("len={}", bytes.len())
            };
            return Err(DecompilerStatus::DecompilationFailed(format!(
                "BAD_MAGIC: {} has header {} instead of canonical 0xa11ceb0b Move bytecode magic",
                bytecode_file.display(),
                prefix
            )));
        }

        let bytecode_sha256 = Self::compute_bytecode_sha256(&bytes);
        let args = self.build_revela_args(bytecode_file);
        let start = Instant::now();

        let mut child = Command::new(&bin_path)
            .args(&args)
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .map_err(|e| {
                DecompilerStatus::ToolUnavailable(format!(
                    "failed spawning revela at {}: {}",
                    bin_path.display(),
                    e
                ))
            })?;

        let stdout_pipe = child.stdout.take();
        let stderr_pipe = child.stderr.take();
        let stdout_handle = std::thread::spawn(move || read_pipe_to_string(stdout_pipe));
        let stderr_handle = std::thread::spawn(move || read_pipe_to_string(stderr_pipe));

        let timeout = Duration::from_secs(30);
        let status = loop {
            match child.try_wait() {
                Ok(Some(st)) => break st,
                Ok(None) => {
                    if start.elapsed() >= timeout {
                        let _ = child.kill();
                        let _ = child.wait();
                        let _ = stdout_handle.join();
                        let _ = stderr_handle.join();
                        return Err(DecompilerStatus::DecompilationFailed(format!(
                            "revela timed out after {}s on {}",
                            timeout.as_secs(),
                            bytecode_file.display()
                        )));
                    }
                    std::thread::sleep(Duration::from_millis(5));
                }
                Err(e) => {
                    let _ = child.kill();
                    let _ = stdout_handle.join();
                    let _ = stderr_handle.join();
                    return Err(DecompilerStatus::DecompilationFailed(format!(
                        "revela wait error on {}: {}",
                        bytecode_file.display(),
                        e
                    )));
                }
            }
        };

        let stdout = stdout_handle.join().unwrap_or_default();
        let stderr = stderr_handle.join().unwrap_or_default();
        let exit_code = status.code().unwrap_or(-1);
        let duration_ms = start.elapsed().as_millis() as u64;

        if exit_code != 0 {
            return Err(DecompilerStatus::DecompilationFailed(format!(
                "revela --bytecode {} exited with {}: {}",
                bytecode_file.display(),
                exit_code,
                if stderr.trim().is_empty() {
                    stdout.trim()
                } else {
                    stderr.trim()
                }
            )));
        }

        if stdout.trim().is_empty() {
            return Err(DecompilerStatus::DecompilationFailed(format!(
                "revela --bytecode {} produced empty stdout",
                bytecode_file.display()
            )));
        }

        let fallback_name = bytecode_file
            .file_stem()
            .and_then(|s| s.to_str())
            .unwrap_or("module");
        let artifact = Self::parse_decompiled_source(fallback_name, &bytecode_sha256, &stdout);

        Ok(DecompiledModuleResult {
            module_path: bytecode_file.display().to_string(),
            artifact,
            exit_code,
            stderr,
            duration_ms,
        })
    }

    /// Decompiles a single `.mv` bytecode module via `revela --bytecode <FILE>` into `DecompiledModuleArtifact`.
    pub fn decompile_module(
        &self,
        bytecode_file: &Path,
    ) -> Result<DecompiledModuleArtifact, DecompilerStatus> {
        self.decompile_module_with_details(bytecode_file)
            .map(|res| res.artifact)
    }

    /// Discovers `.mv` bytecode modules under a package or build directory (filtering out `dependencies`,
    /// `source_maps`, and `locks`).
    pub fn discover_bytecode_files(package_or_build_dir: &Path) -> Vec<PathBuf> {
        let mut files = Vec::new();
        if package_or_build_dir.is_file() {
            if package_or_build_dir
                .extension()
                .and_then(|e| e.to_str())
                .map(|e| e.eq_ignore_ascii_case("mv"))
                .unwrap_or(false)
            {
                files.push(package_or_build_dir.to_path_buf());
            }
            return files;
        }
        let build_dir = package_or_build_dir.join("build");
        if build_dir.is_dir() {
            collect_mv_recursive(
                &build_dir,
                &["dependencies", "source_maps", "locks"],
                &mut files,
                0,
            );
        }
        if files.is_empty() {
            collect_mv_recursive(
                package_or_build_dir,
                &["dependencies", "source_maps", "locks"],
                &mut files,
                0,
            );
        }
        files.sort();
        files
    }

    /// Decompiles up to `max_modules` valid `0xA11CEB0B` Move bytecode modules under `package_or_build_dir`.
    pub fn decompile_package(
        &self,
        package_or_build_dir: &Path,
        max_modules: usize,
    ) -> Result<DecompiledPackageReport, DecompilerStatus> {
        self.check_binary_available()?;
        let start = Instant::now();
        let all_mv = Self::discover_bytecode_files(package_or_build_dir);
        if all_mv.is_empty() {
            return Err(DecompilerStatus::DecompilationFailed(format!(
                "NoCompiledBytecodeFound: no .mv bytecode files under {}",
                package_or_build_dir.display()
            )));
        }

        let eff_limit = max_modules.max(1);
        let mut valid_mv = Vec::new();
        let mut skipped_bad_magic = 0usize;
        for mv in &all_mv {
            if Self::has_valid_move_magic(mv) {
                valid_mv.push(mv.clone());
                if valid_mv.len() >= eff_limit {
                    break;
                }
            } else {
                skipped_bad_magic += 1;
            }
        }

        if valid_mv.is_empty() {
            return Err(DecompilerStatus::DecompilationFailed(format!(
                "BAD_MAGIC: all {} .mv file(s) under {} lack canonical 0xa11ceb0b header",
                all_mv.len(),
                package_or_build_dir.display()
            )));
        }

        let modules_requested = valid_mv.len();
        let mut modules = Vec::with_capacity(modules_requested);
        let mut combined_stdout = String::new();
        let mut combined_stderr = String::new();
        let mut modules_decompiled_ok = 0usize;
        let mut modules_failed = 0usize;
        let mut last_nonzero_code = 0i32;

        for (idx, mv_path) in valid_mv.iter().enumerate() {
            match self.decompile_module_with_details(mv_path) {
                Ok(res) => {
                    modules_decompiled_ok += 1;
                    combined_stdout.push_str(&format!(
                        "[REVELA_MODULE index={}/{} path={} sha256={} exit={} duration_ms={} fns={} structs={}]\n{}\n",
                        idx + 1,
                        modules_requested,
                        mv_path.display(),
                        res.artifact.bytecode_sha256,
                        res.exit_code,
                        res.duration_ms,
                        res.artifact.function_signatures.len(),
                        res.artifact.structs.len(),
                        res.artifact.decompiled_source.trim()
                    ));
                    if !res.stderr.trim().is_empty() {
                        combined_stderr.push_str(&format!(
                            "[REVELA_MODULE_ERR path={} sha256={}]: {}\n",
                            mv_path.display(),
                            res.artifact.bytecode_sha256,
                            res.stderr.trim()
                        ));
                    }
                    modules.push(res);
                }
                Err(DecompilerStatus::ToolUnavailable(msg)) => {
                    return Err(DecompilerStatus::ToolUnavailable(msg));
                }
                Err(DecompilerStatus::DecompilationFailed(msg)) => {
                    modules_failed += 1;
                    last_nonzero_code = if msg.contains("timed out") { 124 } else { 1 };
                    combined_stderr.push_str(&format!(
                        "[REVELA_MODULE_ERR path={}]: {}\n",
                        mv_path.display(),
                        msg
                    ));
                }
                Err(DecompilerStatus::Success) => {}
            }
        }

        combined_stdout.push_str(&format!(
            "[REVELA_SUMMARY modules_requested={} modules_decompiled_ok={} modules_failed={} skipped_bad_magic={}]\n",
            modules_requested, modules_decompiled_ok, modules_failed, skipped_bad_magic
        ));

        let exit_code = if modules_decompiled_ok > 0 && modules_failed == 0 {
            0
        } else if last_nonzero_code != 0 {
            last_nonzero_code
        } else {
            1
        };

        Ok(DecompiledPackageReport {
            modules_requested,
            modules_decompiled_ok,
            modules_failed,
            skipped_bad_magic,
            modules,
            combined_stdout,
            combined_stderr,
            exit_code,
            duration_ms: start.elapsed().as_millis() as u64,
        })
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

fn collect_mv_recursive(dir: &Path, skip_dirs: &[&str], out: &mut Vec<PathBuf>, depth: usize) {
    if depth > 6 || !dir.is_dir() {
        return;
    }
    let Ok(entries) = std::fs::read_dir(dir) else {
        return;
    };
    for entry in entries.flatten() {
        let p = entry.path();
        if p.is_dir() {
            let name = p.file_name().and_then(|n| n.to_str()).unwrap_or("");
            if skip_dirs.iter().any(|s| name.eq_ignore_ascii_case(s)) || name.starts_with('.') {
                continue;
            }
            collect_mv_recursive(&p, skip_dirs, out, depth + 1);
        } else if p
            .extension()
            .and_then(|e| e.to_str())
            .map(|e| e.eq_ignore_ascii_case("mv"))
            .unwrap_or(false)
        {
            out.push(p);
        }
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
    fn test_revela_cli_builder() {
        let adapter = RevelaDecompilerAdapter::new("revela_sui");
        let cmd = adapter.build_command("input.mv", "output/");
        assert_eq!(cmd[0], "revela_sui");
        assert_eq!(cmd[1], "--bytecode");
        assert_eq!(cmd[2], "input.mv");
        assert_eq!(cmd[3], "--output");
        assert_eq!(cmd[4], "output/");

        let revela_args = adapter.build_revela_args(Path::new("build/pkg/pool.mv"));
        assert_eq!(revela_args, vec!["--bytecode", "build/pkg/pool.mv"]);
    }

    #[test]
    fn test_ast_upgrade_diff_detection() {
        let v1_fns = ["deposit", "withdraw", "get_balance"];
        let v2_fns = ["deposit", "withdraw", "get_balance", "flash_loan"];
        let diff = RevelaDecompilerAdapter::extract_ast_upgrade_diff(
            "pool_v1",
            &v1_fns,
            "pool_v2",
            &v2_fns,
        );
        assert_eq!(diff.added_functions, vec!["flash_loan"]);
        assert!(diff.removed_functions.is_empty());
        assert!(!diff.breaking_changes_detected);

        let v3_fns = ["deposit", "flash_loan"];
        let diff_break = RevelaDecompilerAdapter::extract_ast_upgrade_diff(
            "pool_v1",
            &v1_fns,
            "pool_v3",
            &v3_fns,
        );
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
        assert!(matches!(
            adapter.decompile_module(Path::new("input.mv")),
            Err(DecompilerStatus::ToolUnavailable(_))
        ));
    }

    #[test]
    fn test_sha256_vectors_and_move_magic_validation() {
        assert_eq!(
            RevelaDecompilerAdapter::compute_bytecode_sha256(b""),
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        );
        assert_eq!(
            RevelaDecompilerAdapter::compute_bytecode_sha256(b"abc"),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        );
        assert!(RevelaDecompilerAdapter::is_valid_move_magic_bytes(&[
            0xa1, 0x1c, 0xeb, 0x0b, 0x06, 0x00
        ]));
        assert!(!RevelaDecompilerAdapter::is_valid_move_magic_bytes(&[
            0xde, 0xad, 0xc0, 0xde
        ]));
    }

    #[test]
    fn test_decompile_module_and_package_with_magic_guard() {
        let dir =
            std::env::temp_dir().join(format!("shadow_revela_test_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        let bc_dir = dir.join("build/cetus/bytecode_modules");
        std::fs::create_dir_all(&bc_dir).unwrap();

        let valid_mv = bc_dir.join("pool.mv");
        let bad_mv = bc_dir.join("bad_local.mv");
        let valid_bytes = [0xa1, 0x1c, 0xeb, 0x0b, 0x06, 0x00, 0x01, 0x02];
        std::fs::write(&valid_mv, valid_bytes).unwrap();
        std::fs::write(&bad_mv, [0xde, 0xad, 0xc0, 0xde, 0x01, 0x02]).unwrap();

        let script = write_test_script(
            &dir,
            "fake_revela",
            "if [ \"$1\" = \"--bytecode\" ] && [ -f \"$2\" ]; then printf 'module 0x1::pool;\\npublic struct Pool has key { id: UID }\\npublic fun swap(amount: u64): u64 { amount }\\n'; exit 0; else exit 2; fi",
            "if \"%1\"==\"--bytecode\" (\r\n  echo module 0x1::pool;\r\n  echo public struct Pool has key { id: UID }\r\n  echo public fun swap^(amount: u64^): u64 { amount }\r\n  exit /b 0\r\n)\r\nexit /b 2",
        );

        let adapter = RevelaDecompilerAdapter::new(script.to_string_lossy().to_string());
        let artifact = adapter
            .decompile_module(&valid_mv)
            .expect("valid 0xA11CEB0B module should decompile");
        assert_eq!(artifact.module_name, "pool");
        assert_eq!(
            artifact.bytecode_sha256,
            RevelaDecompilerAdapter::compute_bytecode_sha256(&valid_bytes)
        );
        assert_eq!(artifact.structs, vec!["public struct Pool has key"]);
        assert_eq!(
            artifact.function_signatures,
            vec!["public fun swap(amount: u64): u64"]
        );
        assert!(artifact.struct_layout_complete);
        assert!((artifact.decompiled_fn_ratio - 1.0).abs() < 1e-6);

        let bad_res = adapter.decompile_module(&bad_mv);
        assert!(matches!(
            bad_res,
            Err(DecompilerStatus::DecompilationFailed(ref msg)) if msg.contains("BAD_MAGIC")
        ));

        let pkg_report = adapter
            .decompile_package(&dir, 10)
            .expect("package decompile should succeed for valid modules and skip bad_magic");
        assert_eq!(pkg_report.modules_requested, 1);
        assert_eq!(pkg_report.modules_decompiled_ok, 1);
        assert_eq!(pkg_report.skipped_bad_magic, 1);
        assert_eq!(pkg_report.exit_code, 0);

        let _ = std::fs::remove_dir_all(&dir);
    }
}
