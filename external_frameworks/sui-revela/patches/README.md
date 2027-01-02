# sui-revela Sui-v7 compatibility patch (TASK_ID=ERSIN5-V7-VERIFIER-REPAIR)

Canonical, git-apply-able compatibility layer that makes the pinned upstream
`verichains/revela` @ `8332be6f8a1f37e2ceff9b7a57fc6be7cf913215` (refs/heads/dev,
`revela 1.0.1-alpha`) able to decompile **Sui 1.85.2 Move bytecode v7**.

## Artifacts

- `revela_sui_v7_compat_8332be6.patch` - patches exactly five files
  (`Cargo.toml`, `third_party/move/move-binary-format/src/file_format_common.rs`,
  `third_party/move/move-binary-format/src/deserializer.rs`,
  `third_party/move/tools/revela/Cargo.toml`,
  `third_party/move/tools/revela/src/main.rs`).
  Verified: `git apply --check` succeeds and `--reverse --check` fails on a
  pristine clone of the pin, and the applied result is byte-identical to the
  validated VM2 staging build (137/141 corpus modules).
- `revela_sui_v7_compat_8332be6.Cargo.lock` - pinned dependency resolution for
  the patched (member-trimmed) workspace. The upstream lock is intentionally
  NOT part of the patch: it does not satisfy the trimmed member set and would
  be regenerated non-deterministically. The build script copies this lock over
  the upstream one before `cargo build --release -p revela -j2` and byte-compares
  it after the build (gate G4b).

## Why upstream cannot read Sui v7 (exact gaps closed by the patch)

1. `CompiledModule::deserialize` caps at `VERSION_DEFAULT = VERSION_6` and
   `VERSION_NEXT == VERSION_7` blocks v7 as experimental -> the patch adds
   `deserialize_sui_v7` (max `VERSION_MAX`) and moves the experimental slot to v8.
2. Sui v7 flavors the 4-byte little-endian version header with `SUI_FLAVOR 0x05`
   (mainnet modules carry `0x05000007`); the Aptos lineage never decodes it ->
   the patch unflavors the header in-memory (payload is flavor-independent,
   other flavors are rejected fail-closed).
3. Aptos v7 means *access specifiers* while Sui v7 means *enums*: Sui appends
   variant jump tables after every code unit and uses enum tables
   `0x11..0x14` -> the patch consumes empty jump-table counts, rejects non-empty
   ones and any non-empty enum table fail-closed with `SUI_V7_ENUM_UNSUPPORTED`,
   and disables the Aptos access-specifier parsing for v7.
4. Enum datatypes have no representation in the Aptos-lineage binary format.

## Reproducible build

`scripts/ops/build_revela_sui_v7.sh` performs the full gated pipeline from a
fresh clone (pin, apply/reverse check, patch scope, build under
`flock /srv/shadow/staging/.ersin5-cargo.lock` with `CARGO_INCREMENTAL=0`
`RUSTFLAGS='-C debuginfo=0' -j2`, lock pin, ELF/version/sha256 readback, real
v7 sample, honest enum fail-closed, v6 regression, optional full corpus).
It never writes production paths (`/usr/local/bin`, `/srv/shadow/prod`,
`/srv/shadow/ref` are read-only inputs or explicitly refused as output base);
deployment stays a separate ops-gated step.

## Scope and honesty

- struct-only v7 modules decompile fully (137/141 of target `query` verified).
- the 4 enum modules (`allowance`, `coin_registry`, `coin_regulation`,
  `derived_object`) are rejected fail-closed with `SUI_V7_ENUM_UNSUPPORTED` -
  no silent dropping, no full-support claim. Full enum support requires porting
  the revela decompiler onto the Sui 1.85.2 move stack
  (`move-model-2` / `move-stackless-bytecode-2`).
- v6 regression verified (`rc=0`).
- The pristine upstream clone at
  `/srv/shadow/upstream_frameworks/sui-revela-101alpha` is never modified;
  the patch is applied only inside disposable build trees.

Evidence logs (staging validation build and fresh-clone repro run):
`/srv/shadow/staging/ersin5-v7-verifier-20261231/build_revela_r*.log`,
`/srv/shadow/staging/revela_v7_repro/` (see `build_revela_sui_v7.json`).
