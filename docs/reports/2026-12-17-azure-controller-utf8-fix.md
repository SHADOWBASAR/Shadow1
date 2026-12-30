# Azure Rust-Controller UTF-8 Log-Suffix Fix

- **Task:** `AZ-CONTROLLER-UTF8-PANIC-20261217`
- **Date:** 2026-12-17
- **Scope:** `rust_controller/src/main.rs`, function `sanitize_debug_stderr_tail` only.

## Defect and correction

The previous 320-byte suffix calculation sliced a UTF-8 `String` at an arbitrary byte index. A multi-byte character crossing that index caused Rust's character-boundary panic. The corrected implementation advances the calculated byte index until `is_char_boundary` is true, preserving the existing `...` suffix behavior and keeping the selected suffix at no more than 320 bytes.

## Regression coverage

Unit tests placed adjacent to the private binary helper cover ordinary ASCII, exactly 320 ASCII bytes, empty input, and a multi-byte `é` whose first byte is at the old slice boundary. The latter asserts panic-free valid UTF-8 output and the expected suffix.

## Validation

Run from the repository root:

```powershell
cargo fmt --check --manifest-path rust_controller/Cargo.toml
cargo test --manifest-path rust_controller/Cargo.toml --bin shadow-rust-controller sanitize_debug_stderr_tail
```

## Observed results on Windows

- `cargo test --manifest-path rust_controller/Cargo.toml --bin shadow-rust-controller sanitize_debug_stderr_tail`: exit 0, 2 passed, 0 failed; Windows native linking succeeded.
- `cargo fmt --check --manifest-path rust_controller/Cargo.toml`: exit 1; the workspace-wide formatter reported existing unrelated formatting differences across other Rust files. No wholesale formatting was applied.
- `git diff --check -- rust_controller/src/main.rs`: exit 0.
- F-27/F-28 source guard: 28 path-bound local crates in `rust_controller/Cargo.toml` and `pub mod monitor;` present in `rust_controller/src/lib.rs:21`.

Next gate: repeat focused tests and a scoped formatting review on Linux/VM against the exact deployed revision, then verify the controller no longer restarts on a UTF-8-containing stderr tail; no deployment or service action was performed here. E3=0 and full_loop_accepted=false remain unchanged. No VM, deployment, service, CI, database, graph, or orchestrator state was changed.
