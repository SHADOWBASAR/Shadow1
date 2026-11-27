//! Authoritative Sui Move Compiler Diagnostic & Bytecode Digest Extractor.
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::io::Read;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};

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

    /// Builds the normalized CLI command: `sui move build --path <path> [extra_args...]`.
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

    /// Resolves `self.binary_path` directly on disk or via `PATH`.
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

    pub fn check_binary_available(&self) -> Result<(), CompilerAdapterStatus> {
        if self.resolve_binary().is_some() {
            Ok(())
        } else {
            Err(CompilerAdapterStatus::ToolUnavailable(format!(
                "sui binary not found at {}",
                self.binary_path
            )))
        }
    }

    /// Discovers compiled `*.mv` Move bytecode modules under `<package_path>/build` (skipping
    /// `dependencies`, `source_maps`, and `locks`), falling back to `<package_path>` if needed.
    pub fn discover_bytecode_modules(package_path: &Path) -> Vec<PathBuf> {
        let mut modules = Vec::new();
        if package_path.is_file() {
            if package_path
                .extension()
                .and_then(|e| e.to_str())
                .map(|e| e.eq_ignore_ascii_case("mv"))
                .unwrap_or(false)
            {
                modules.push(package_path.to_path_buf());
            }
            return modules;
        }
        let build_dir = package_path.join("build");
        if build_dir.is_dir() {
            collect_mv_recursive(
                &build_dir,
                &["dependencies", "source_maps", "locks"],
                &mut modules,
                0,
            );
        }
        if modules.is_empty() {
            collect_mv_recursive(
                package_path,
                &["dependencies", "source_maps", "locks"],
                &mut modules,
                0,
            );
        }
        modules.sort();
        modules
    }

    /// Computes package digest directly from discovered `.mv` modules on disk.
    pub fn compute_package_digest_from_dir(package_path: &Path) -> Result<String, CompilerAdapterStatus> {
        let mv_paths = Self::discover_bytecode_modules(package_path);
        if mv_paths.is_empty() {
            return Err(CompilerAdapterStatus::BuildFailed(format!(
                "no compiled .mv modules found under {}",
                package_path.display()
            )));
        }
        let mut owned: Vec<(String, Vec<u8>)> = Vec::with_capacity(mv_paths.len());
        for p in &mv_paths {
            let bytes = std::fs::read(p).map_err(|e| {
                CompilerAdapterStatus::BuildFailed(format!(
                    "failed reading compiled module {}: {}",
                    p.display(),
                    e
                ))
            })?;
            let name = p
                .file_stem()
                .and_then(|s| s.to_str())
                .unwrap_or("module")
                .to_string();
            owned.push((name, bytes));
        }
        let refs: Vec<(&str, &[u8])> = owned
            .iter()
            .map(|(n, b)| (n.as_str(), b.as_slice()))
            .collect();
        Ok(Self::compute_package_digest(&refs))
    }

    /// Executes `sui move build` against `package_path`, discovers compiled `.mv` bytecode modules,
    /// and returns a `CompiledPackageArtifact` with deterministic SHA-256 package digest.
    pub fn execute_build(
        &self,
        package_path: &Path,
        extra_args: &[&str],
    ) -> Result<CompiledPackageArtifact, CompilerAdapterStatus> {
        let bin_path = self.resolve_binary().ok_or_else(|| {
            CompilerAdapterStatus::ToolUnavailable(format!(
                "sui binary not found at {}",
                self.binary_path
            ))
        })?;

        if !package_path.exists() {
            return Err(CompilerAdapterStatus::BuildFailed(format!(
                "Move package path does not exist: {}",
                package_path.display()
            )));
        }

        let pkg_str = package_path.display().to_string();
        let full_cmd = self.build_command(&pkg_str, extra_args);
        let args = &full_cmd[1..];

        let start = Instant::now();
        let mut child = Command::new(&bin_path)
            .args(args)
            .stdout(Stdio::piped())
            .stderr(Stdio::piped())
            .spawn()
            .map_err(|e| {
                CompilerAdapterStatus::ToolUnavailable(format!(
                    "failed spawning sui compiler at {}: {}",
                    bin_path.display(),
                    e
                ))
            })?;

        let stdout_pipe = child.stdout.take();
        let stderr_pipe = child.stderr.take();
        let stdout_handle = std::thread::spawn(move || read_pipe_to_string(stdout_pipe));
        let stderr_handle = std::thread::spawn(move || read_pipe_to_string(stderr_pipe));

        let timeout = Duration::from_secs(120);
        let status = loop {
            match child.try_wait() {
                Ok(Some(st)) => break st,
                Ok(None) => {
                    if start.elapsed() >= timeout {
                        let _ = child.kill();
                        let _ = child.wait();
                        let _ = stdout_handle.join();
                        let _ = stderr_handle.join();
                        return Err(CompilerAdapterStatus::BuildFailed(format!(
                            "sui move build timed out after {}s for {}",
                            timeout.as_secs(),
                            package_path.display()
                        )));
                    }
                    std::thread::sleep(Duration::from_millis(10));
                }
                Err(e) => {
                    let _ = child.kill();
                    let _ = stdout_handle.join();
                    let _ = stderr_handle.join();
                    return Err(CompilerAdapterStatus::BuildFailed(format!(
                        "error waiting for sui move build: {}",
                        e
                    )));
                }
            }
        };

        let stdout = stdout_handle.join().unwrap_or_default();
        let stderr = stderr_handle.join().unwrap_or_default();

        if !status.success() {
            let reason = if !stderr.trim().is_empty() {
                stderr.trim().to_string()
            } else {
                stdout.trim().to_string()
            };
            return Err(CompilerAdapterStatus::BuildFailed(format!(
                "sui move build exited with {:?}: {}",
                status.code(),
                reason
            )));
        }

        let mv_paths = Self::discover_bytecode_modules(package_path);
        if mv_paths.is_empty() {
            return Err(CompilerAdapterStatus::BuildFailed(format!(
                "sui move build exited 0 but produced 0 .mv bytecode modules under {}",
                package_path.display()
            )));
        }

        let mut owned: Vec<(String, Vec<u8>)> = Vec::with_capacity(mv_paths.len());
        for p in &mv_paths {
            let bytes = std::fs::read(p).map_err(|e| {
                CompilerAdapterStatus::BuildFailed(format!(
                    "failed reading compiled module {}: {}",
                    p.display(),
                    e
                ))
            })?;
            let name = p
                .file_stem()
                .and_then(|s| s.to_str())
                .unwrap_or("module")
                .to_string();
            owned.push((name, bytes));
        }
        owned.sort_by(|a, b| a.0.cmp(&b.0));

        let refs: Vec<(&str, &[u8])> = owned
            .iter()
            .map(|(n, b)| (n.as_str(), b.as_slice()))
            .collect();
        let package_digest = Self::compute_package_digest(&refs);
        let modules: Vec<String> = owned.into_iter().map(|(n, _)| n).collect();
        let (package_name, edition) = read_move_toml_metadata(package_path);

        Ok(CompiledPackageArtifact {
            package_name,
            package_digest,
            modules,
            edition,
        })
    }
}

fn read_move_toml_metadata(package_path: &Path) -> (String, String) {
    let default_name = package_path
        .file_name()
        .and_then(|n| n.to_str())
        .unwrap_or("unknown")
        .to_string();
    let toml_path = package_path.join("Move.toml");
    let Ok(raw) = std::fs::read_to_string(&toml_path) else {
        return (default_name, "unknown".to_string());
    };
    let mut name = default_name;
    let mut edition = "unknown".to_string();
    let mut in_package_section = false;
    for line in raw.lines() {
        let trimmed = line.split('#').next().unwrap_or("").trim();
        if trimmed.starts_with('[') && trimmed.ends_with(']') {
            in_package_section = trimmed == "[package]";
            continue;
        }
        if !in_package_section {
            continue;
        }
        if let Some((k, v)) = trimmed.split_once('=') {
            let key = k.trim();
            let val = v.trim().trim_matches(['"', '\'']).to_string();
            if key == "name" && !val.is_empty() {
                name = val;
            } else if key == "edition" && !val.is_empty() {
                edition = val;
            }
        }
    }
    (name, edition)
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
        assert!(matches!(
            adapter.execute_build(Path::new("."), &[]),
            Err(CompilerAdapterStatus::ToolUnavailable(_))
        ));
    }

    #[test]
    fn test_discover_bytecode_modules_and_execute_build() {
        let dir =
            std::env::temp_dir().join(format!("shadow_compiler_test_{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        let pkg_dir = dir.join("demo_pkg");
        let bc_dir = pkg_dir.join("build/demo_pkg/bytecode_modules");
        let dep_dir = pkg_dir.join("build/demo_pkg/bytecode_modules/dependencies/Sui");
        std::fs::create_dir_all(&bc_dir).unwrap();
        std::fs::create_dir_all(&dep_dir).unwrap();

        std::fs::write(
            pkg_dir.join("Move.toml"),
            "[package]\nname = \"demo_defi\"\nversion = \"0.1.0\"\nedition = \"2024.beta\"\n",
        )
        .unwrap();
        std::fs::write(bc_dir.join("vault.mv"), [0xa1, 0x1c, 0xeb, 0x0b, 0x01]).unwrap();
        std::fs::write(bc_dir.join("oracle.mv"), [0xa1, 0x1c, 0xeb, 0x0b, 0x02]).unwrap();
        std::fs::write(dep_dir.join("coin.mv"), [0xa1, 0x1c, 0xeb, 0x0b, 0x99]).unwrap();

        let discovered = SuiCompilerAdapter::discover_bytecode_modules(&pkg_dir);
        assert_eq!(discovered.len(), 2);
        assert!(discovered.iter().all(|p| !p.to_string_lossy().contains("dependencies")));

        let ok_bin = write_test_script(&dir, "fake_sui_ok", "exit 0", "exit /b 0");
        let adapter = SuiCompilerAdapter::new(ok_bin.to_string_lossy().to_string());
        let artifact = adapter
            .execute_build(&pkg_dir, &["--skip-fetch-latest-git-deps"])
            .expect("build should discover .mv modules and compute digest");
        assert_eq!(artifact.package_name, "demo_defi");
        assert_eq!(artifact.edition, "2024.beta");
        assert_eq!(artifact.modules, vec!["oracle", "vault"]);
        assert_eq!(
            artifact.package_digest,
            SuiCompilerAdapter::compute_package_digest(&[
                ("oracle", &[0xa1, 0x1c, 0xeb, 0x0b, 0x02][..]),
                ("vault", &[0xa1, 0x1c, 0xeb, 0x0b, 0x01][..]),
            ])
        );

        let fail_bin = write_test_script(
            &dir,
            "fake_sui_fail",
            "echo 'error[E03001]: unbound module' >&2\nexit 1",
            "echo error[E03001]: unbound module 1>&2\r\nexit /b 1",
        );
        let fail_adapter = SuiCompilerAdapter::new(fail_bin.to_string_lossy().to_string());
        let err = fail_adapter.execute_build(&pkg_dir, &[]).unwrap_err();
        assert!(matches!(err, CompilerAdapterStatus::BuildFailed(_)));

        let _ = std::fs::remove_dir_all(&dir);
    }
}
