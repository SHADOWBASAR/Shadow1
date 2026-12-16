---
name: shadow-movy-frameworks
description: Movy v0.0.4 framework operation and integration checks across fuzzing, static-analysis, replay, trace, hydration receipts, and SHADOW controller consumers.
---

# SHADOW Movy Frameworks

Use this skill for `external_frameworks/movy`, Movy adapters, Movy v0.0.4 CLI wrappers, Movy worker outputs, and Rust/Python consumers of Movy results.

## Guardrails
- Zero-Belobog production rule: do not revive Belobog daemons or replace Movy with historical shims.
- Preserve F-27/F-28: 28 bound local crates and `pub mod monitor;`; no new Rust crates without coordinator approval, real caller, and tests.
- Do not start fuzzers, public protocol runs, VM workers, or service restarts without an explicit claim and VM owner.
- A crash/abort/CLI status is E1 until independently verified.

## Read Workflow
1. Identify exact subcommand: `sui fuzz`, `fuzz-one`, `static-analysis`, `replay-seed`, `trace`, `analysis export-*`, `test`.
2. Check caller: Rust controller, orchestrator, storage/router, metrics, or tests.
3. Verify input and output contracts: target digest, checkpoint, package path, object IDs, receipt hash, status, and consumer.
4. Separate CLI availability from real analysis of a fixture.

## Local Test Examples
- `cargo test --manifest-path external_frameworks/movy/Cargo.toml -p movy --bin movy <filter>`
- `cargo test --manifest-path external_frameworks/movy/Cargo.toml -p movy-fuzz --lib <filter>`
- Python consumer tests through `.venv/Scripts/python.exe -m pytest`.

## Acceptance
- Every Movy output has a reader and a next-effect or is marked unused.
- `--version`/`--help` proves only availability, not execution.
- Hydration receipts must bind requested/hydrated objects, checkpoint, RPC and digest.
- No reward/promotion from unsupported, timeout, NotApplicable, mock, or ungrounded runs.
