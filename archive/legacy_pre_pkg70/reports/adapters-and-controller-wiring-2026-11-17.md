# Adapters & Controller Wiring Report (2026-11-17)

- **Role:** Hydrogen-Adapters-Wiring (`94890e7d-24b1-470d-8aec-8db0d902ef00`)
- **Lead Coordinator:** ARGON (`fde26d1e-10ed-4d0b-9954-264020de7a88`)
- **Base Commit:** `61ad7f6857a1a4e37f6768781309f1e79846b2bb`
- **`Cargo.toml` / `Cargo.lock` Modified:** No (`--locked` preserved across all workspace and controller targets)

## Summary of Changes

1. **`adapters/sui-prover/src/lib.rs`** (`a4cf1732d1bcd50b418362d2d16440b151338357dd41494e6339de73a1b3e709`, 20,678 B)
   - Added `resolve_binary`, `parse_prover_output`, `SuiProverExecutionReport`, `execute_package_with_timeout`, and `execute_package(&self, specs_path, boogie_exe, z3_exe, timeout_secs)` using `std::process::Command`.
   - Parses exit codes, `error: prover::ensures does not hold`, vacuity warnings, and Boogie VC counts; returns `ToolUnavailable` when `sui-prover` is absent, `CompilationFailed` on build/CLI errors, and `VerificationTimeout` on timeout.
   - Updated `execute_or_report_unavailable` to execute `execute_package` when the binary exists while preserving honest `ToolUnavailable` otherwise.

2. **`adapters/sui-simulation/src/lib.rs`** (`bcbd01baa9e1b4bbda34b0368c6fb6856090ca2b76aeab6e4897e4c3b205398c`, 17,654 B)
   - Added `probe_http2_endpoint(&self, timeout_ms)` performing `TcpStream::connect_timeout` plus the HTTP/2 connection preface (`PRI * HTTP/2.0\r\n\r\nSM\r\n\r\n`) and `SETTINGS` frame handshake (`Http2ProbeReport`), returning `Offline` when unreachable and `WithheldUnverified` on HTTP/1.x mismatch.
   - Added `check_fork_binary_status(binary_path, checkpoint_port)` running `sui-fork-real status --json --rpc-addr 127.0.0.1:<port>` into `ParallaxForkStatus`.
   - Updated `simulate_ptb` to verify HTTP/2 endpoint reachability before withholding unexecuted protobuf replay reports (`Offline` when disconnected, `WithheldUnverified` if only the transport handshake was probed).

3. **`adapters/decompiler/src/lib.rs`** (`6ece371b0af86e0f05862501597172fb2e156c511809d70f175a14911269a3d4`, 31,437 B)
   - Retained `build_command` for backwards compatibility and added `build_revela_args` (`-b <FILE>`), `MOVE_BYTECODE_MAGIC` (`0xA11CEB0B`) verification (`is_valid_move_magic_bytes`, `has_valid_move_magic`), zero-dependency FIPS 180-4 `compute_bytecode_sha256`, `parse_decompiled_source` (function signature and struct extraction), `decompile_module`, `decompile_module_with_details`, and `decompile_package`.

4. **`adapters/sui-compiler/src/lib.rs`** (`a66d3c553eb790d8ddff0e04120c5c9836c731a0042cd5c9fcbd0fe16d694ef2`, 17,625 B)
   - Added `discover_bytecode_modules`, `compute_package_digest_from_dir`, PATH-aware `resolve_binary`, and `execute_build` running `sui move build --path` and hashing the real compiled `.mv` modules via `compute_package_digest`.

5. **`adapters/rust-fuzz/src/lib.rs`** (`1ef567d63926ba40af277b4e408560f546bce971c5dcc60df6fb4003bc84253e`, 15,764 B)
   - Replaced hardcoded `Ok(())` in `check_toolchain_available` with real `Command::new(&self.cargo_path).args(["fuzz", "--version"])` verification returning `ToolUnavailable` when `cargo-fuzz` is missing.
   - Added `execute_target` and `execute_target_in_dir` parsing libFuzzer throughput/corpus metrics and detecting crashes (`CrashFound`).

6. **Productive `rust_controller` Wiring & Guardrails**
   - `rust_controller/src/lib.rs` (`4d9252676b37a8b3c49c3b1efc491d24b6242c327e3f91a6eb2e85a0711484f6`, 2,622 B): Removed dead `pub use shadow_adapter_* as _;` imports from `_bound_crates`.
   - `rust_controller/src/vm_execution_bridge.rs` (`8c27d0cd972feb92616485592e3ea1d9f97b775e679c6f38ccd51c5083a9e40b`, 155,412 B): Wired all 5 adapters (`RevelaDecompilerAdapter`, `SuiProverAdapter`, `SuiCompilerAdapter`, `SuiSimulationClient` / `GrpcEndpointKind`, `RustFuzzRunner`), added `run_rust_fuzz_cli`, `run_ityfuzz_cli`, `run_sui_compiler_build`, `compute_package_bytecode_digest`, `probe_http2_endpoint_via_adapter`, `check_parallax_fork_status_via_adapter`, and `classify_cvlm_output`.
   - `rust_controller/src/framework_adapters.rs` (`b81674dfa56f72d2b70eceb5b5490a9ce1e2add181038719f14c1df31f973b6d`, 54,195 B): Added typed adapter delegation helpers on `UnifiedFrameworkController` and HTTP/2 endpoint probing in `FullForkPtbVerifier`.
   - `rust_controller/src/search_space_4d.rs` (`87ca5fa1e49f3cb6cf6383e1b97d2f40635fddfcfa4da39c12077f1c86c454f8`, 48,511 B): Updated `ToolArm::CertoraCvlm` to enforce `ExecutionStatus::Unsupported` and `has_witness = false` on `BLOCKED_BY_MISSING_CERTORA_PROVER` or any non-zero exit code (including `127`).
   - `rust_controller/tests/framework_evidence.rs` (`7506499438fb4d21fcc3f1735bb9b1d4e6e42a7c207b7799acf95cd57b548485`, 11,464 B): Added end-to-end contract tests covering positive, negative, and `ToolUnavailable`/`Offline` adapter cases plus CVLM/ityfuzz/rust-fuzz guardrails.

## Verification Results

- `cargo clippy --locked --workspace --all-targets -- -D warnings`: **PASS** (exit 0)
- `cargo test --locked --workspace --all-targets`: **PASS** (`65 passed, 0 failed, 0 ignored` across all workspace crates, including `24 passed` across the 5 `adapters/*` crates)
- `cargo check --locked --manifest-path rust_controller/Cargo.toml`: **PASS** (exit 0)
- `cargo test --locked --manifest-path rust_controller/Cargo.toml --lib --bins --test ci_offline --test framework_evidence --test grpc_replay_guardrails --test math_recovery --test movy_guardrails --test property_restoration --test sync_input --test test_4d_search_space_and_ucb1 --test test_canonical_structures --test ucb1_exploration --test v11_dataflow_domain_openclaw`: **PASS** (`154 passed, 0 failed, 0 ignored`)
