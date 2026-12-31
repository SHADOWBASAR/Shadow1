#!/bin/bash
# scripts/ops/build_revela_sui_v7.sh
# ERSIN5-V7-VERIFIER-REPAIR: reproducible Sui-bytecode-v7-capable Revela build.
#
# Builds `revela 1.0.1-alpha` (Sui v7 compatible) from a FRESH clone of the pinned
# upstream https://github.com/verichains/revela.git @ 8332be6f8a1f37e2ceff9b7a57fc6be7cf913215
# plus the canonical compatibility patch and the pinned Cargo.lock under
# external_frameworks/sui-revela/patches/.
#
# Gates:
#   G1  fresh clone HEAD == exact pin and working tree pristine
#   G2  git apply --check succeeds AND --reverse --check fails (pure forward patch)
#   G3  after apply exactly the five patched files are dirty (no other mutation)
#   G4  cargo build --release -p revela -j2 rc=0 under the shared staging cargo lock
#   G4b Cargo.lock byte-identical after the build (pinned dependency resolution)
#   G5  binary readback: ELF, `revela 1.0.1-alpha`, sha256 recorded
#       (hard gate when SHADOW_REVELA_V7_EXPECTED_SHA256 is set)
#   G6  real v7 sample (ac_table.mv) rc=0 with >20 bytes and no UNKNOWN_VERSION;
#       enum module allowance.mv must FAIL CLOSED with SUI_V7_ENUM_UNSUPPORTED
#   G7  v6 regression: first v6 module of the reference corpus decompiles rc=0
#   G8  (SHADOW_REVELA_V7_FULL_CORPUS=1) target 'query' corpus: 137/141 rc=0 and
#       exactly 4 failures, every failure carrying SUI_V7_ENUM_UNSUPPORTED
#
# This script NEVER writes production paths: clone/build/outputs stay under
# REVELA_V7_BASE (default /srv/shadow/staging/revela_v7_repro); /usr/local/bin is
# never touched - deployment remains a separate, ops-gated step.
#
# Environment:
#   REVELA_V7_BASE                   output base dir (default /srv/shadow/staging/revela_v7_repro)
#   REVELA_V7_SOURCE_DIR             optional local source repo to clone from (still pin-verified)
#   REVELA_V7_CORPUS_ROOT            reference corpus root (default /srv/shadow/ref/move_targets)
#   SHADOW_REVELA_V7_EXPECTED_SHA256 optional hard sha256 gate
#   SHADOW_REVELA_V7_SKIP_TESTS=1    skip G6/G7/G8
#   SHADOW_REVELA_V7_FULL_CORPUS=1   run G8

set -uo pipefail

REVELA_V7_UPSTREAM_PIN="8332be6f8a1f37e2ceff9b7a57fc6be7cf913215"
REVELA_V7_UPSTREAM_URL="https://github.com/verichains/revela.git"
REVELA_V7_EXPECTED_VERSION="revela 1.0.1-alpha"
REVELA_V7_CARGO_LOCK="/srv/shadow/staging/.ersin5-cargo.lock"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
PATCH="$REPO_ROOT/external_frameworks/sui-revela/patches/revela_sui_v7_compat_8332be6.patch"
LOCK="$REPO_ROOT/external_frameworks/sui-revela/patches/revela_sui_v7_compat_8332be6.Cargo.lock"

BASE="${REVELA_V7_BASE:-/srv/shadow/staging/revela_v7_repro}"
SOURCE_DIR="${REVELA_V7_SOURCE_DIR:-}"
CORPUS_ROOT="${REVELA_V7_CORPUS_ROOT:-/srv/shadow/ref/move_targets}"
EXPECTED_SHA="${SHADOW_REVELA_V7_EXPECTED_SHA256:-}"
SKIP_TESTS="${SHADOW_REVELA_V7_SKIP_TESTS:-0}"
FULL_CORPUS="${SHADOW_REVELA_V7_FULL_CORPUS:-0}"

FAILURES=0
gate_result() {
  if [ "$2" = "OK" ]; then echo "GATE_OK $1 :: $3"; else echo "GATE_FAIL $1 :: $3"; FAILURES=$((FAILURES+1)); fi
}

echo "=== REVELA SUI-V7 REPRO BUILD START $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
echo "REPO_ROOT=$REPO_ROOT"
echo "BASE=$BASE"
echo "PATCH=$PATCH"
echo "LOCK=$LOCK"

case "$BASE" in
  /usr/local*|/srv/shadow/prod*|/srv/shadow/ref*|/etc*|/boot*)
    echo "REFUSING_BASE: $BASE overlaps production/system paths"
    exit 9
    ;;
esac

[ -f "$PATCH" ] || { echo "PATCH_MISSING $PATCH"; exit 9; }
[ -f "$LOCK" ] || { echo "LOCK_MISSING $LOCK"; exit 9; }

rm -rf "$BASE"
mkdir -p "$BASE"
SRC="$BASE/revela-src"
TARGET="$BASE/revela-target"

# G1: fresh clone, exact pin, pristine tree
if [ -n "$SOURCE_DIR" ]; then
  git clone --quiet "$SOURCE_DIR" "$SRC"; CLONE_RC=$?
else
  git clone --quiet "$REVELA_V7_UPSTREAM_URL" "$SRC"; CLONE_RC=$?
fi
if [ "$CLONE_RC" -ne 0 ]; then echo "CLONE_FAIL rc=$CLONE_RC"; exit 9; fi
git -C "$SRC" checkout --quiet --detach "$REVELA_V7_UPSTREAM_PIN" || { echo "PIN_CHECKOUT_FAIL"; exit 9; }
HEAD_SHA="$(git -C "$SRC" rev-parse HEAD)"
DIRTY_COUNT="$(git -C "$SRC" status --porcelain | wc -l)"
if [ "$HEAD_SHA" = "$REVELA_V7_UPSTREAM_PIN" ] && [ "$DIRTY_COUNT" -eq 0 ]; then
  gate_result G1_pin OK "head=$HEAD_SHA dirty=0"
else
  gate_result G1_pin FAIL "head=$HEAD_SHA dirty=$DIRTY_COUNT"
fi

# G2: patch must apply forward and must NOT be already applied
if git -C "$SRC" apply --check "$PATCH" 2>/dev/null; then FWD=OK; else FWD=FAIL; fi
if git -C "$SRC" apply --reverse --check "$PATCH" 2>/dev/null; then REV=FAIL; else REV=OK; fi
if [ "$FWD" = "OK" ] && [ "$REV" = "OK" ]; then
  gate_result G2_patch_check OK "forward-apply ok; reverse-check fails as expected"
else
  gate_result G2_patch_check FAIL "forward=$FWD reverse=$REV"
fi
git -C "$SRC" apply "$PATCH" || { echo "PATCH_APPLY_HARD_FAIL"; exit 8; }

# G3: exactly the five patched files are dirty
DIRTY_FILES="$(git -C "$SRC" status --porcelain | awk '{print $2}' | sort | tr '\n' ' ')"
EXPECTED_DIRTY="Cargo.toml third_party/move/move-binary-format/src/deserializer.rs third_party/move/move-binary-format/src/file_format_common.rs third_party/move/tools/revela/Cargo.toml third_party/move/tools/revela/src/main.rs "
if [ "$DIRTY_FILES" = "$EXPECTED_DIRTY" ]; then
  gate_result G3_patch_scope OK "$DIRTY_FILES"
else
  gate_result G3_patch_scope FAIL "$DIRTY_FILES"
fi

# pinned dependency resolution
cp "$LOCK" "$SRC/Cargo.lock"

# G4: build under the shared staging cargo lock (from inside the patched source tree)
export CARGO_INCREMENTAL=0
export RUSTFLAGS='-C debuginfo=0'
export CARGO_TARGET_DIR="$TARGET"
export CARGO_NET_GIT_FETCH_WITH_CLI=true
BUILD_OK=FAIL
if cd "$SRC"; then
  if flock "$REVELA_V7_CARGO_LOCK" -c 'cargo build --release -p revela -j2'; then
    gate_result G4_build OK "cargo build --release -p revela -j2 rc=0 (cwd=$SRC)"
    BUILD_OK=OK
  else
    gate_result G4_build FAIL "cargo build rc!=0 (cwd=$SRC)"
  fi
else
  gate_result G4_build FAIL "cd $SRC failed"
fi

# G4b: the pinned lock survived a successful build byte-identically
if [ "$BUILD_OK" = "OK" ]; then
  if cmp -s "$LOCK" "$SRC/Cargo.lock"; then
    gate_result G4b_lock_pinned OK "Cargo.lock byte-identical after build"
  else
    gate_result G4b_lock_pinned FAIL "Cargo.lock changed during build"
  fi
else
  echo "GATE_SKIP G4b_lock_pinned :: build failed"
fi

BIN="$TARGET/release/revela"
[ -x "$BIN" ] || { echo "BINARY_MISSING $BIN"; exit 7; }

# G5: readback
FILE_OUT="$(file -b "$BIN")"
case "$FILE_OUT" in
  ELF*) gate_result G5a_elf OK "$FILE_OUT" ;;
  *) gate_result G5a_elf FAIL "$FILE_OUT" ;;
esac
VER_OUT="$("$BIN" --version 2>&1 | head -1)"
if [ "$VER_OUT" = "$REVELA_V7_EXPECTED_VERSION" ]; then
  gate_result G5b_version OK "$VER_OUT"
else
  gate_result G5b_version FAIL "$VER_OUT"
fi
BIN_SHA="$(sha256sum "$BIN" | awk '{print $1}')"
echo "BINARY_SHA256=$BIN_SHA"
if [ -n "$EXPECTED_SHA" ]; then
  if [ "$BIN_SHA" = "$EXPECTED_SHA" ]; then
    gate_result G5c_expected_sha OK "$BIN_SHA"
  else
    gate_result G5c_expected_sha FAIL "$BIN_SHA != $EXPECTED_SHA"
  fi
else
  echo "GATE_SKIP G5c_expected_sha :: SHADOW_REVELA_V7_EXPECTED_SHA256 not set (recorded $BIN_SHA)"
fi

# G6/G7/G8: real corpus evidence (only when a corpus root exists)
if [ -d "$CORPUS_ROOT" ] && [ "$SKIP_TESTS" != "1" ]; then
  V7_SAMPLE="$CORPUS_ROOT/query/bytecode_modules/ac_table.mv"
  ENUM_SAMPLE="$CORPUS_ROOT/query/bytecode_modules/allowance.mv"
  if [ -f "$V7_SAMPLE" ]; then
    "$BIN" --bytecode "$V7_SAMPLE" > "$BASE/ac_table.move" 2> "$BASE/ac_table.err"; V7RC=$?
    V7BYTES="$(wc -c < "$BASE/ac_table.move")"
    if [ "$V7RC" -eq 0 ] && [ "$V7BYTES" -gt 20 ] && ! grep -q UNKNOWN_VERSION "$BASE/ac_table.err"; then
      gate_result G6_v7_sample OK "ac_table.mv rc=0 bytes=$V7BYTES"
    else
      gate_result G6_v7_sample FAIL "rc=$V7RC bytes=$V7BYTES"
    fi
  else
    echo "GATE_SKIP G6_v7_sample :: $V7_SAMPLE missing"
  fi
  if [ -f "$ENUM_SAMPLE" ]; then
    "$BIN" --bytecode "$ENUM_SAMPLE" > "$BASE/allowance.move" 2> "$BASE/allowance.err"; ENUMRC=$?
    if [ "$ENUMRC" -ne 0 ] && grep -q SUI_V7_ENUM_UNSUPPORTED "$BASE/allowance.err"; then
      gate_result G6b_enum_failclosed OK "allowance.mv rc=$ENUMRC fail-closed SUI_V7_ENUM_UNSUPPORTED"
    else
      gate_result G6b_enum_failclosed FAIL "rc=$ENUMRC (must fail closed with SUI_V7_ENUM_UNSUPPORTED)"
    fi
  else
    echo "GATE_SKIP G6b_enum_failclosed :: $ENUM_SAMPLE missing"
  fi
  V6_SAMPLE=""
  for f in "$CORPUS_ROOT"/*/bytecode_modules/*.mv; do
    V="$(od -An -tu1 -j4 -N1 "$f" | tr -d ' ')"
    if [ "$V" = "6" ]; then V6_SAMPLE="$f"; break; fi
  done
  if [ -n "$V6_SAMPLE" ]; then
    "$BIN" --bytecode "$V6_SAMPLE" > "$BASE/v6_regression.move" 2> "$BASE/v6_regression.err"; V6RC=$?
    V6BYTES="$(wc -c < "$BASE/v6_regression.move")"
    if [ "$V6RC" -eq 0 ] && [ "$V6BYTES" -gt 20 ]; then
      gate_result G7_v6_regression OK "$(basename "$V6_SAMPLE") rc=0 bytes=$V6BYTES"
    else
      gate_result G7_v6_regression FAIL "rc=$V6RC bytes=$V6BYTES"
    fi
  else
    echo "GATE_SKIP G7_v6_regression :: no v6 module found under $CORPUS_ROOT"
  fi
  if [ "$FULL_CORPUS" = "1" ]; then
    mkdir -p "$BASE/corpus"
    OK_COUNT=0; FAIL_COUNT=0; NONENUM_FAIL=0
    for f in "$CORPUS_ROOT"/query/bytecode_modules/*.mv; do
      OUT="$BASE/corpus/$(basename "$f" .mv).move"
      ERR="$OUT.err"
      "$BIN" --bytecode "$f" > "$OUT" 2> "$ERR"; FRC=$?
      if [ "$FRC" -eq 0 ] && [ "$(wc -c < "$OUT")" -gt 20 ]; then
        OK_COUNT=$((OK_COUNT+1))
        rm -f "$ERR"
      else
        FAIL_COUNT=$((FAIL_COUNT+1))
        grep -q SUI_V7_ENUM_UNSUPPORTED "$ERR" || NONENUM_FAIL=$((NONENUM_FAIL+1))
      fi
    done
    TOTAL_COUNT="$(ls "$CORPUS_ROOT"/query/bytecode_modules/*.mv | wc -l)"
    if [ "$OK_COUNT" -eq 137 ] && [ "$FAIL_COUNT" -eq 4 ] && [ "$NONENUM_FAIL" -eq 0 ]; then
      gate_result G8_full_corpus OK "total=$TOTAL_COUNT ok=$OK_COUNT fail=$FAIL_COUNT all-failures=SUI_V7_ENUM_UNSUPPORTED"
    else
      gate_result G8_full_corpus FAIL "total=$TOTAL_COUNT ok=$OK_COUNT fail=$FAIL_COUNT non-enum-failures=$NONENUM_FAIL"
    fi
  fi
else
  echo "GATE_SKIP G6/G7/G8 :: corpus root missing or SHADOW_REVELA_V7_SKIP_TESTS=1"
fi

cat > "$BASE/build_revela_sui_v7.json" <<JSON_SUMMARY
{
  "ts": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "upstream_pin": "$REVELA_V7_UPSTREAM_PIN",
  "patch": "$PATCH",
  "lock": "$LOCK",
  "binary": "$BIN",
  "binary_sha256": "$BIN_SHA",
  "binary_version": "$VER_OUT",
  "gate_failures": $FAILURES,
  "status": "$([ "$FAILURES" -eq 0 ] && echo OK || echo FAIL)"
}
JSON_SUMMARY

echo "BINARY=$BIN"
echo "BINARY_SHA256=$BIN_SHA"
if [ "$FAILURES" -eq 0 ]; then
  echo "BUILD_REVELA_SUI_V7_RESULT=OK"
  RC=0
else
  echo "BUILD_REVELA_SUI_V7_RESULT=FAIL"
  RC=1
fi
echo "=== REVELA SUI-V7 REPRO BUILD END $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
exit "$RC"
