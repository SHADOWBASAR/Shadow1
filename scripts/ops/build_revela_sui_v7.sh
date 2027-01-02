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
#   G0  BASE guard: realpath-resolved BASE must be a fresh child of the staging
#       root (REVELA_V7_STAGING_ROOT, default /srv/shadow/staging) - never the
#       root, the staging root itself, an ancestor of it, a protected tree
#       (prod/ref/runs/backups/upstream_frameworks, /usr, /etc, /boot, /root,
#       /var, /opt, /proc, /sys, /dev, /bin, /sbin, /lib*) and never a symlink/
#       `..` escape out of it. REVELA_V7_ALLOW_ANY_BASE=1 explicitly overrides the
#       staging-child requirement (still refusing protected trees and staging
#       ancestors) and is recorded in the JSON summary. The guard runs BEFORE any
#       rm -rf; on failure the script exits without deleting anything.
#   G1  fresh clone HEAD == exact pin and working tree pristine
#   G2  git apply --check succeeds AND --reverse --check fails (pure forward patch)
#   G3  after apply exactly the five patched files are dirty (no other mutation)
#   G4  cargo build --release -p revela -j2 rc=0 under the shared staging cargo lock
#   G4b Cargo.lock byte-identical after a successful build (pinned resolution)
#   G5  binary readback: ELF, `revela 1.0.1-alpha`, sha256 recorded
#       (hard gate when SHADOW_REVELA_V7_EXPECTED_SHA256 is set)
#   G6  real v7 sample (ac_table.mv) rc=0 with >20 bytes and no UNKNOWN_VERSION;
#       enum module allowance.mv must FAIL CLOSED with SUI_V7_ENUM_UNSUPPORTED
#   G7  v6 regression: first v6 module of the reference corpus decompiles rc=0
#   G8  (SHADOW_REVELA_V7_FULL_CORPUS=1) target 'query' corpus: 137/141 rc=0 and
#       exactly 4 failures, every failure carrying SUI_V7_ENUM_UNSUPPORTED; a
#       requested-but-failing G8 (missing corpus or count mismatch) is always
#       recorded as status=FAIL in stdout and the JSON summary - never as
#       NOT_REQUESTED
#
# Fail-hard test semantics (CodeRabbit finding 1): when tests are requested
# (SHADOW_REVELA_V7_SKIP_TESTS unset/0), a missing CORPUS_ROOT or missing v7/enum/v6
# samples (or, for G8, a missing/empty query corpus) are GATE FAILURES, never silent
# skips. An explicit SHADOW_REVELA_V7_SKIP_TESTS=1 waives G6/G7/G8 and is recorded
# separately in the JSON summary (tests.waived=true) instead of counting as OK.
#
# Concurrency (R2 hardening): invocations sharing the same BASE are
# serialised by an atomic mkdir lock at '<BASE>.lock' - a sibling OUTSIDE the
# reset tree, so it survives the rm -rf. A second invocation is REJECTED
# before any rm -rf while the recorded holder is alive (exit 9, BASE_LOCKED,
# nothing deleted); a lock whose holder process is verifiably dead (crashed
# run) is reclaimed atomically; the holder releases the lock on exit/INT/TERM.
#
# The JSON summary is written with python3 json.dump from environment-passed values
# (CodeRabbit finding 3), so any quoting in build paths is safe. A
# python3/write failure of the summary is itself a gate failure
# (summary_write): the build result is FAIL and the exit code is 1 - a
# missing or broken python3 can never produce RESULT=OK.
#
# The shared cargo build lock (G4) derives from the CONFIGURED staging root
# (REVELA_V7_STAGING_ROOT, resolved exactly like the G0 guard sees it; env
# override REVELA_V7_CARGO_LOCK) instead of a hardcoded /srv/shadow/staging
# path, and a missing/unwritable lock directory or a missing flock is
# reported as the actual cause - never as a cargo failure.
#
# Modes: REVELA_V7_REUSE_BINARY=<path or bare command name> skips clone/patch/build
#       (G1-G4b recorded as REUSED, not OK) and runs the readback + corpus gates
#       against the given binary - for fast negative corpus tests. The reuse value
#       is resolved exactly ONCE to a single absolute path BEFORE the BASE reset:
#       a bare name (no '/') is looked up via `command -v` (PATH), any path value
#       canonicalises via `realpath -m`, and that one absolute path is then used
#       for every check (-x, --version, file, sha256sum, corpus gates) so a bare
#       `revela` can never mix a PATH hit with a different local file. A resolved
#       reuse binary located inside BASE is rejected BEFORE the rm -rf BASE reset
#       (REUSE_BINARY_INSIDE_BASE, exit 9): copy it outside BASE first - the input
#       binary is never destroyed. SHADOW_REVELA_V7_GUARD_ONLY=1 exits right after
#       the G0 guard (no rm -rf, no clone) for guard testing.
#
# This script NEVER writes production paths: outputs stay under REVELA_V7_BASE;
# /usr/local/bin is never touched - deployment remains a separate, ops-gated step.

set -uo pipefail

REVELA_V7_UPSTREAM_PIN="8332be6f8a1f37e2ceff9b7a57fc6be7cf913215"
REVELA_V7_UPSTREAM_URL="https://github.com/verichains/revela.git"
REVELA_V7_EXPECTED_VERSION="revela 1.0.1-alpha"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
PATCH="$REPO_ROOT/external_frameworks/sui-revela/patches/revela_sui_v7_compat_8332be6.patch"
LOCK="$REPO_ROOT/external_frameworks/sui-revela/patches/revela_sui_v7_compat_8332be6.Cargo.lock"

BASE="${REVELA_V7_BASE:-/srv/shadow/staging/revela_v7_repro}"
STAGING_ROOT="${REVELA_V7_STAGING_ROOT:-/srv/shadow/staging}"
ALLOW_ANY_BASE="${REVELA_V7_ALLOW_ANY_BASE:-0}"
REUSE_BINARY="${REVELA_V7_REUSE_BINARY:-}"
GUARD_ONLY="${SHADOW_REVELA_V7_GUARD_ONLY:-0}"
SOURCE_DIR="${REVELA_V7_SOURCE_DIR:-}"
CORPUS_ROOT="${REVELA_V7_CORPUS_ROOT:-/srv/shadow/ref/move_targets}"
EXPECTED_SHA="${SHADOW_REVELA_V7_EXPECTED_SHA256:-}"
SKIP_TESTS="${SHADOW_REVELA_V7_SKIP_TESTS:-0}"
FULL_CORPUS="${SHADOW_REVELA_V7_FULL_CORPUS:-0}"

FAILURES=0
gate_result() {
  if [ "$2" = "OK" ]; then echo "GATE_OK $1 :: $3"; else echo "GATE_FAIL $1 :: $3"; FAILURES=$((FAILURES+1)); fi
}
note_result() {
  echo "GATE_NOTE $1 :: $2"
}

echo "=== REVELA SUI-V7 REPRO BUILD START $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
echo "REPO_ROOT=$REPO_ROOT"
echo "BASE=$BASE"
echo "STAGING_ROOT=$STAGING_ROOT"
echo "PATCH=$PATCH"
echo "LOCK=$LOCK"

# ---- G0: BASE guard (CodeRabbit finding 2) - BEFORE any rm -rf ----
G0_STATUS=FAIL
G0_DETAIL="unresolved"
BASE_REQUESTED="$BASE"
BASE_RESOLVED=""
BASE_OVERRIDE="false"
if [ -z "$BASE" ] || [ "${BASE#/}" = "$BASE" ]; then
  G0_DETAIL="BASE must be an absolute path: '$BASE'"
else
  BASE_RESOLVED="$(realpath -m "$BASE" 2>/dev/null)" || BASE_RESOLVED=""
  STAGING_RESOLVED="$(realpath -m "$STAGING_ROOT" 2>/dev/null)" || STAGING_RESOLVED=""
  if [ -z "$BASE_RESOLVED" ] || [ -z "$STAGING_RESOLVED" ]; then
    G0_DETAIL="realpath resolution failed (BASE='$BASE' STAGING_ROOT='$STAGING_ROOT')"
  elif [ "$BASE_RESOLVED" = "/" ] || [ "$BASE_RESOLVED" = "$STAGING_RESOLVED" ]; then
    G0_DETAIL="BASE resolves to '$BASE_RESOLVED' (filesystem root or the staging root itself)"
  elif [ "${STAGING_RESOLVED#"$BASE_RESOLVED"/}" != "$STAGING_RESOLVED" ]; then
    G0_DETAIL="BASE '$BASE_RESOLVED' is an ancestor of the staging root '$STAGING_RESOLVED'"
  else
    case "$BASE_RESOLVED" in
      /srv/shadow/prod|/srv/shadow/prod/*|/srv/shadow/ref|/srv/shadow/ref/*|/srv/shadow/runs|/srv/shadow/runs/*|/srv/shadow/backups|/srv/shadow/backups/*|/srv/shadow/upstream_frameworks|/srv/shadow/upstream_frameworks/*|/srv|/srv/shadow|/usr|/usr/*|/etc|/etc/*|/boot|/boot/*|/root|/root/*|/var|/var/*|/opt|/opt/*|/proc|/proc/*|/sys|/sys/*|/dev|/dev/*|/bin|/bin/*|/sbin|/sbin/*|/lib|/lib/*|/lib64|/lib64/*|/home|/home/*)
        G0_DETAIL="BASE resolves into a protected tree: '$BASE_RESOLVED'"
        ;;
      *)
        if [ "${BASE_RESOLVED#"$STAGING_RESOLVED"/}" != "$BASE_RESOLVED" ]; then
          G0_STATUS=OK
          G0_DETAIL="fresh child of staging root '$STAGING_RESOLVED' (resolved '$BASE_RESOLVED')"
        elif [ "$ALLOW_ANY_BASE" = "1" ]; then
          G0_STATUS=OK
          BASE_OVERRIDE="true"
          G0_DETAIL="explicit REVELA_V7_ALLOW_ANY_BASE=1 override accepted (resolved '$BASE_RESOLVED')"
        else
          G0_DETAIL="BASE must be a fresh child of '$STAGING_RESOLVED' (resolved '$BASE_RESOLVED'); set REVELA_V7_ALLOW_ANY_BASE=1 to override explicitly"
        fi
        ;;
    esac
  fi
fi
if [ "$G0_STATUS" = "OK" ]; then
  gate_result G0_base_guard OK "$G0_DETAIL"
else
  echo "GATE_FAIL G0_base_guard :: $G0_DETAIL"
  echo "REFUSING_BASE (nothing deleted, no rm -rf executed)"
  exit 9
fi

# The shared cargo build lock derives from the CONFIGURED staging root
# (resolved exactly like the G0 guard sees it, so a relative or
# differently-spelled REVELA_V7_STAGING_ROOT yields one canonical lock path)
# instead of a hardcoded /srv/shadow/staging path; G4 checks its availability
# honestly. REVELA_V7_CARGO_LOCK explicitly overrides the derived path.
REVELA_V7_CARGO_LOCK="${REVELA_V7_CARGO_LOCK:-$STAGING_RESOLVED/.ersin5-cargo.lock}"
echo "CARGO_LOCK=$REVELA_V7_CARGO_LOCK"

if [ "$GUARD_ONLY" = "1" ]; then
  echo "GUARD_ONLY_OK (no rm -rf, no clone, no build executed)"
  exit 0
fi

if [ -z "$REUSE_BINARY" ]; then
  [ -f "$PATCH" ] || { echo "PATCH_MISSING $PATCH"; exit 9; }
  [ -f "$LOCK" ] || { echo "LOCK_MISSING $LOCK"; exit 9; }
fi

# ---- Reuse-binary resolution (CodeRabbit findings 1+2): ONE absolute path ----
# REVELA_V7_REUSE_BINARY is resolved exactly once, BEFORE the BASE reset: a
# bare name (no '/') resolves through PATH via `command -v`, any path value
# canonicalises via `realpath -m`. The resulting single absolute path is then
# the only binary reference used for -x, --version, file, sha256sum and the
# corpus gates (no PATH/local-file mismatch), and a reuse input located inside
# BASE is rejected BEFORE the rm -rf BASE reset - the input is never destroyed.
BUILD_MODE="fresh_clone"
BIN=""
if [ -n "$REUSE_BINARY" ]; then
  BUILD_MODE="reused_binary"
  BIN_RESOLVED=""
  case "$REUSE_BINARY" in
    -*)
      echo "REUSE_BINARY_UNRESOLVED $REUSE_BINARY (reuse value must not start with '-')"
      exit 9
      ;;
    */*|[A-Za-z]:[\\/]*)
      BIN_RESOLVED="$(realpath -m -- "$REUSE_BINARY" 2>/dev/null)" || BIN_RESOLVED=""
      ;;
    *)
      REUSE_COMMAND_V="$(command -v "$REUSE_BINARY" 2>/dev/null)" || REUSE_COMMAND_V=""
      if [ -n "$REUSE_COMMAND_V" ]; then
        BIN_RESOLVED="$(realpath -m -- "$REUSE_COMMAND_V" 2>/dev/null)" || BIN_RESOLVED=""
      fi
      if [ -z "$BIN_RESOLVED" ]; then
        echo "REUSE_BINARY_NOT_ON_PATH $REUSE_BINARY (bare name with no executable PATH match; pass an absolute path instead)"
        exit 9
      fi
      ;;
  esac
  if [ -z "$BIN_RESOLVED" ] || [ "${BIN_RESOLVED#/}" = "$BIN_RESOLVED" ]; then
    echo "REUSE_BINARY_UNRESOLVED $REUSE_BINARY (resolved '$BIN_RESOLVED' is not an absolute path)"
    exit 9
  fi
  if [ "$BIN_RESOLVED" = "$BASE_RESOLVED" ] || [ "${BIN_RESOLVED#"$BASE_RESOLVED"/}" != "$BIN_RESOLVED" ]; then
    echo "REUSE_BINARY_INSIDE_BASE $BIN_RESOLVED (BASE=$BASE_RESOLVED is reset by this run; refusing to destroy the input - copy the binary outside BASE and re-run)"
    exit 9
  fi
  if [ ! -f "$BIN_RESOLVED" ] || [ ! -x "$BIN_RESOLVED" ]; then
    echo "REUSE_BINARY_NOT_EXECUTABLE $BIN_RESOLVED (requested '$REUSE_BINARY'; needs a regular executable file)"
    exit 9
  fi
  BIN="$BIN_RESOLVED"
  echo "REUSE_BINARY_RESOLVED $BIN (requested '$REUSE_BINARY')"
fi

# ---- G0b: concurrent-invocation guard (shared BASE) - BEFORE any rm -rf ----
# Two invocations sharing the same BASE would race their rm -rf resets and
# every later build/test output. The lock lives at '<BASE>.lock' - a sibling
# OUTSIDE the reset tree, so it survives the rm -rf - and is taken atomically
# via mkdir BEFORE anything is deleted. A second invocation is rejected
# (exit 9, nothing deleted) while the recorded holder is alive; a lock whose
# holder process is verifiably dead (crashed run) is reclaimed atomically.
# The holder releases the lock on exit and on INT/TERM.
BASE_LOCK_DIR="$BASE_RESOLVED.lock"
BASE_LOCK_HELD="false"
BASE_LOCK_TAKEOVER="false"
_release_base_lock() {
  if [ "$BASE_LOCK_HELD" = "true" ]; then
    BASE_LOCK_HELD="false"
    rm -rf -- "$BASE_LOCK_DIR"
  fi
}
trap _release_base_lock EXIT
trap '_release_base_lock; exit 130' INT
trap '_release_base_lock; exit 143' TERM
_base_lock_holder_alive() {
  # empty or unreadable pid -> treat as alive: never rm -rf concurrently
  [ -n "$1" ] || return 0
  kill -0 "$1" 2>/dev/null
}
_acquire_base_lock() {
  # rc 0 = lock acquired; rc 1 = a live holder keeps the lock (reject);
  # rc 2 = the lock itself cannot be created (reject; never rm -rf unguarded)
  mkdir -p -- "$(dirname -- "$BASE_RESOLVED")" 2>/dev/null || return 2
  if mkdir -- "$BASE_LOCK_DIR" 2>/dev/null; then
    if printf '%s %s\n' "$$" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$BASE_LOCK_DIR/holder" 2>/dev/null; then
      BASE_LOCK_HELD="true"
      return 0
    fi
    rm -rf -- "$BASE_LOCK_DIR"
    return 2
  fi
  HOLDER_PID="$(awk 'NR==1{print $1; exit}' "$BASE_LOCK_DIR/holder" 2>/dev/null)"
  if [ -z "$HOLDER_PID" ]; then
    # the creator may sit between its mkdir and the holder write: retry briefly
    for _lock_wait in 1 2 3; do
      sleep 1
      HOLDER_PID="$(awk 'NR==1{print $1; exit}' "$BASE_LOCK_DIR/holder" 2>/dev/null)"
      [ -n "$HOLDER_PID" ] && break
    done
  fi
  if [ -z "$HOLDER_PID" ] || _base_lock_holder_alive "$HOLDER_PID"; then
    return 1
  fi
  BASE_LOCK_STALE="$BASE_LOCK_DIR.stale.$$"
  if mv -- "$BASE_LOCK_DIR" "$BASE_LOCK_STALE" 2>/dev/null; then
    rm -rf -- "$BASE_LOCK_STALE"
    if mkdir -- "$BASE_LOCK_DIR" 2>/dev/null; then
      if printf '%s %s\n' "$$" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" > "$BASE_LOCK_DIR/holder" 2>/dev/null; then
        BASE_LOCK_HELD="true"
        BASE_LOCK_TAKEOVER="true"
        echo "BASE_LOCK_TAKEOVER stale-holder pid=$HOLDER_PID reclaimed (dead holder; recorded in JSON summary)"
        return 0
      fi
      rm -rf -- "$BASE_LOCK_DIR"
      return 2
    fi
  fi
  return 1
}
_acquire_base_lock
BASE_LOCK_RC=$?
if [ "$BASE_LOCK_RC" -ne 0 ]; then
  if [ "$BASE_LOCK_RC" -eq 2 ]; then
    echo "BASE_LOCK_UNAVAILABLE $BASE_LOCK_DIR (cannot be created; refusing an unguarded BASE reset - nothing deleted)"
  else
    BASE_LOCK_HOLDER_INFO="unreadable"
    if [ -f "$BASE_LOCK_DIR/holder" ]; then
      BASE_LOCK_HOLDER_INFO="$(tr '\n' ' ' < "$BASE_LOCK_DIR/holder" 2>/dev/null)"
    fi
    echo "BASE_LOCKED $BASE_LOCK_DIR (a concurrent invocation holds BASE '$BASE_RESOLVED'; holder pid/start: $BASE_LOCK_HOLDER_INFO; nothing deleted - wait for the holder or remove its lock only after verifying the holder process is gone)"
  fi
  echo "REFUSING_CONCURRENT_BASE (nothing deleted, no rm -rf executed)"
  exit 9
fi
echo "BASE_LOCK_HELD $BASE_LOCK_DIR pid=$$"

rm -rf "$BASE_RESOLVED"
mkdir -p "$BASE_RESOLVED"
SRC="$BASE_RESOLVED/revela-src"
TARGET="$BASE_RESOLVED/revela-target"

if [ -n "$REUSE_BINARY" ]; then
  # G1-G4b recorded as REUSED (not OK); every readback/corpus gate below uses
  # the single resolved absolute path $BIN - never a PATH or cwd-relative name.
  note_result G1_pin "REUSED (REVELA_V7_REUSE_BINARY='$REUSE_BINARY' resolved to $BIN)"
  note_result G2_patch_check "REUSED"
  note_result G3_patch_scope "REUSED"
  note_result G4_build "REUSED"
  note_result G4b_lock_pinned "REUSED"
else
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

  # G4: build under the shared staging cargo lock (inside the patched source tree)
  export CARGO_INCREMENTAL=0
  export RUSTFLAGS='-C debuginfo=0'
  export CARGO_TARGET_DIR="$TARGET"
  export CARGO_NET_GIT_FETCH_WITH_CLI=true
  BUILD_OK=FAIL
  CARGO_LOCK_DIR="$(dirname -- "$REVELA_V7_CARGO_LOCK")"
  if cd "$SRC"; then
    if ! command -v flock >/dev/null 2>&1; then
      gate_result G4_build FAIL "flock unavailable: the shared cargo lock '$REVELA_V7_CARGO_LOCK' (derived from REVELA_V7_STAGING_ROOT='$STAGING_ROOT') cannot be taken"
    elif [ ! -d "$CARGO_LOCK_DIR" ] || [ ! -w "$CARGO_LOCK_DIR" ]; then
      gate_result G4_build FAIL "cargo lock unavailable: '$REVELA_V7_CARGO_LOCK' (directory '$CARGO_LOCK_DIR' missing or unwritable; derived from REVELA_V7_STAGING_ROOT='$STAGING_ROOT')"
    elif flock "$REVELA_V7_CARGO_LOCK" -c 'cargo build --release -p revela -j2'; then
      gate_result G4_build OK "cargo build --release -p revela -j2 rc=0 (cwd=$SRC, cargo lock=$REVELA_V7_CARGO_LOCK)"
      BUILD_OK=OK
    else
      gate_result G4_build FAIL "cargo build rc!=0 under shared cargo lock '$REVELA_V7_CARGO_LOCK' (cwd=$SRC)"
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
    note_result G4b_lock_pinned "SKIPPED (build failed)"
  fi

  BIN="$TARGET/release/revela"
  [ -x "$BIN" ] || { echo "BINARY_MISSING $BIN"; exit 7; }
fi

# G5: readback (fresh and reused mode)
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
  note_result G5c_expected_sha "SKIPPED (SHADOW_REVELA_V7_EXPECTED_SHA256 not set; recorded $BIN_SHA)"
fi

# ---- G6/G7/G8: fail-hard corpus semantics (CodeRabbit finding 1) ----
G6_STATUS="FAIL"; G6_DETAIL=""
G6B_STATUS="FAIL"; G6B_DETAIL=""
G7_STATUS="FAIL"; G7_DETAIL=""
G8_STATUS="NOT_REQUESTED"; G8_DETAIL="not requested (SHADOW_REVELA_V7_FULL_CORPUS!=1)"
G8_REQUESTED="0"
G8_TOTAL="null"; G8_OK="null"; G8_FAIL="null"; G8_NONENUM="null"
TESTS_WAIVED="false"
TEST_WAIVER=""

if [ "$SKIP_TESTS" = "1" ]; then
  TESTS_WAIVED="true"
  TEST_WAIVER="SHADOW_REVELA_V7_SKIP_TESTS=1"
  G6_STATUS="WAIVED"; G6_DETAIL="$TEST_WAIVER"
  G6B_STATUS="WAIVED"; G6B_DETAIL="$TEST_WAIVER"
  G7_STATUS="WAIVED"; G7_DETAIL="$TEST_WAIVER"
  G8_STATUS="WAIVED"; G8_DETAIL="$TEST_WAIVER"
  echo "TESTS_WAIVED $TEST_WAIVER (recorded separately in JSON; not counted as OK)"
else
  V7_SAMPLE="$CORPUS_ROOT/query/bytecode_modules/ac_table.mv"
  ENUM_SAMPLE="$CORPUS_ROOT/query/bytecode_modules/allowance.mv"
  QUERY_DIR="$CORPUS_ROOT/query/bytecode_modules"
  if [ "$FULL_CORPUS" = "1" ]; then G8_REQUESTED="1"; fi
  if [ ! -d "$CORPUS_ROOT" ]; then
    G6_DETAIL="CORPUS_ROOT missing: $CORPUS_ROOT (tests requested)"
    G6B_DETAIL="$G6_DETAIL"
    G7_DETAIL="$G6_DETAIL"
    if [ "$G8_REQUESTED" = "1" ]; then G8_STATUS="FAIL"; G8_DETAIL="$G6_DETAIL"; fi
    gate_result G6_v7_sample FAIL "$G6_DETAIL"
    gate_result G6b_enum_failclosed FAIL "$G6B_DETAIL"
    gate_result G7_v6_regression FAIL "$G7_DETAIL"
    if [ "$G8_REQUESTED" = "1" ]; then gate_result G8_full_corpus FAIL "$G8_DETAIL"; fi
  else
    # G6: real v7 sample
    if [ -f "$V7_SAMPLE" ]; then
      "$BIN" --bytecode "$V7_SAMPLE" > "$BASE_RESOLVED/ac_table.move" 2> "$BASE_RESOLVED/ac_table.err"; V7RC=$?
      V7BYTES="$(wc -c < "$BASE_RESOLVED/ac_table.move")"
      if [ "$V7RC" -eq 0 ] && [ "$V7BYTES" -gt 20 ] && ! grep -q UNKNOWN_VERSION "$BASE_RESOLVED/ac_table.err"; then
        G6_STATUS="OK"; G6_DETAIL="ac_table.mv rc=0 bytes=$V7BYTES"
        gate_result G6_v7_sample OK "$G6_DETAIL"
      else
        G6_DETAIL="ac_table.mv rc=$V7RC bytes=$V7BYTES"
        gate_result G6_v7_sample FAIL "$G6_DETAIL"
      fi
    else
      G6_DETAIL="v7 sample missing: $V7_SAMPLE (tests requested)"
      gate_result G6_v7_sample FAIL "$G6_DETAIL"
    fi
    # G6b: enum module must fail closed
    if [ -f "$ENUM_SAMPLE" ]; then
      "$BIN" --bytecode "$ENUM_SAMPLE" > "$BASE_RESOLVED/allowance.move" 2> "$BASE_RESOLVED/allowance.err"; ENUMRC=$?
      if [ "$ENUMRC" -ne 0 ] && grep -q SUI_V7_ENUM_UNSUPPORTED "$BASE_RESOLVED/allowance.err"; then
        G6B_STATUS="OK"; G6B_DETAIL="allowance.mv rc=$ENUMRC fail-closed SUI_V7_ENUM_UNSUPPORTED"
        gate_result G6b_enum_failclosed OK "$G6B_DETAIL"
      else
        G6B_DETAIL="allowance.mv rc=$ENUMRC (must fail closed with SUI_V7_ENUM_UNSUPPORTED)"
        gate_result G6b_enum_failclosed FAIL "$G6B_DETAIL"
      fi
    else
      G6B_DETAIL="enum sample missing: $ENUM_SAMPLE (tests requested)"
      gate_result G6b_enum_failclosed FAIL "$G6B_DETAIL"
    fi
    # G7: v6 regression on a real v6 module
    V6_SAMPLE=""
    for f in "$CORPUS_ROOT"/*/bytecode_modules/*.mv; do
      [ -f "$f" ] || continue
      V="$(od -An -tu1 -j4 -N1 "$f" | tr -d ' ')"
      if [ "$V" = "6" ]; then V6_SAMPLE="$f"; break; fi
    done
    if [ -n "$V6_SAMPLE" ]; then
      "$BIN" --bytecode "$V6_SAMPLE" > "$BASE_RESOLVED/v6_regression.move" 2> "$BASE_RESOLVED/v6_regression.err"; V6RC=$?
      V6BYTES="$(wc -c < "$BASE_RESOLVED/v6_regression.move")"
      if [ "$V6RC" -eq 0 ] && [ "$V6BYTES" -gt 20 ]; then
        G7_STATUS="OK"; G7_DETAIL="$(basename "$V6_SAMPLE") rc=0 bytes=$V6BYTES"
        gate_result G7_v6_regression OK "$G7_DETAIL"
      else
        G7_DETAIL="$(basename "$V6_SAMPLE") rc=$V6RC bytes=$V6BYTES"
        gate_result G7_v6_regression FAIL "$G7_DETAIL"
      fi
    else
      G7_DETAIL="no v6 module found under $CORPUS_ROOT (regression sample missing, tests requested)"
      gate_result G7_v6_regression FAIL "$G7_DETAIL"
    fi
    # G8: optional full corpus
    if [ "$G8_REQUESTED" = "1" ]; then
      if [ -d "$QUERY_DIR" ] && ls "$QUERY_DIR"/*.mv >/dev/null 2>&1; then
        mkdir -p "$BASE_RESOLVED/corpus"
        OK_COUNT=0; FAIL_COUNT=0; NONENUM_FAIL=0
        for f in "$QUERY_DIR"/*.mv; do
          OUT="$BASE_RESOLVED/corpus/$(basename "$f" .mv).move"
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
        TOTAL_COUNT="$(ls "$QUERY_DIR"/*.mv | wc -l)"
        G8_TOTAL=$TOTAL_COUNT; G8_OK=$OK_COUNT; G8_FAIL=$FAIL_COUNT; G8_NONENUM=$NONENUM_FAIL
        if [ "$OK_COUNT" -eq 137 ] && [ "$FAIL_COUNT" -eq 4 ] && [ "$NONENUM_FAIL" -eq 0 ]; then
          G8_STATUS="OK"
          G8_DETAIL="total=$TOTAL_COUNT ok=$OK_COUNT fail=$FAIL_COUNT all-failures=SUI_V7_ENUM_UNSUPPORTED"
          gate_result G8_full_corpus OK "$G8_DETAIL"
        else
          # a requested G8 with a count mismatch is FAIL - never NOT_REQUESTED
          G8_STATUS="FAIL"
          G8_DETAIL="total=$TOTAL_COUNT ok=$OK_COUNT fail=$FAIL_COUNT non-enum-failures=$NONENUM_FAIL"
          gate_result G8_full_corpus FAIL "$G8_DETAIL"
        fi
      else
        G8_STATUS="FAIL"
        G8_DETAIL="query corpus dir missing or empty: $QUERY_DIR (G8 requested)"
        gate_result G8_full_corpus FAIL "$G8_DETAIL"
      fi
    fi
  fi
fi

# ---- JSON summary via python3 json.dump (CodeRabbit finding 3) ----
R7_SUMMARY_PATH="$BASE_RESOLVED/build_revela_sui_v7.json" \
R7_TS="$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
R7_MODE="$BUILD_MODE" \
R7_REUSE_REQUESTED="$REUSE_BINARY" \
R7_PIN="$REVELA_V7_UPSTREAM_PIN" \
R7_PATCH="$PATCH" \
R7_LOCK="$LOCK" \
R7_BASE_REQUESTED="$BASE_REQUESTED" \
R7_BASE_RESOLVED="$BASE_RESOLVED" \
R7_STAGING_RESOLVED="$(realpath -m "$STAGING_ROOT" 2>/dev/null)" \
R7_BASE_OVERRIDE="$BASE_OVERRIDE" \
R7_BINARY="$BIN" \
R7_SHA="$BIN_SHA" \
R7_VERSION="$VER_OUT" \
R7_ELF="$FILE_OUT" \
R7_FAILURES="$FAILURES" \
R7_TESTS_WAIVED="$TESTS_WAIVED" \
R7_TEST_WAIVER="$TEST_WAIVER" \
R7_CORPUS_ROOT="$CORPUS_ROOT" \
R7_G6="$G6_STATUS" \
R7_G6_DETAIL="$G6_DETAIL" \
R7_G6B="$G6B_STATUS" \
R7_G6B_DETAIL="$G6B_DETAIL" \
R7_G7="$G7_STATUS" \
R7_G7_DETAIL="$G7_DETAIL" \
R7_G8="$G8_STATUS" \
R7_G8_DETAIL="$G8_DETAIL" \
R7_G8_REQUESTED="$G8_REQUESTED" \
R7_G8_TOTAL="$G8_TOTAL" \
R7_G8_OK="$G8_OK" \
R7_G8_FAIL="$G8_FAIL" \
R7_G8_NONENUM="$G8_NONENUM" \
R7_CARGO_LOCK="$REVELA_V7_CARGO_LOCK" \
R7_BASE_LOCK="$BASE_LOCK_DIR" \
R7_BASE_LOCK_TAKEOVER="$BASE_LOCK_TAKEOVER" \
python3 - <<'R7PYEOF'
import json
import os


def env(key, default=""):
    value = os.environ.get(key, default)
    return value if value not in ("", "null") else default


def env_int(key):
    value = os.environ.get(key, "null")
    return None if value in ("null", "") else int(value)


summary = {
    "ts": env("R7_TS"),
    "status": "OK" if env("R7_FAILURES", "0") == "0" else "FAIL",
    "gate_failures": int(env("R7_FAILURES", "0") or 0),
    "mode": env("R7_MODE"),
    "upstream_pin": env("R7_PIN"),
    "patch": env("R7_PATCH"),
    "lock": env("R7_LOCK"),
    "base": {
        "requested": env("R7_BASE_REQUESTED"),
        "resolved": env("R7_BASE_RESOLVED"),
        "staging_root": env("R7_STAGING_RESOLVED"),
        "explicit_override": env("R7_BASE_OVERRIDE") == "true",
        "lock": env("R7_BASE_LOCK"),
        "lock_takeover": env("R7_BASE_LOCK_TAKEOVER") == "true",
        "guard": "OK",
    },
    "build": {
        "mode": env("R7_MODE"),
        "reuse_requested": env("R7_REUSE_REQUESTED") or None,
        "cargo_lock": env("R7_CARGO_LOCK"),
        "binary": env("R7_BINARY"),
        "sha256": env("R7_SHA"),
        "version": env("R7_VERSION"),
        "elf": env("R7_ELF"),
    },
    "tests": {
        "waived": env("R7_TESTS_WAIVED") == "true",
        "waiver": env("R7_TEST_WAIVER") or None,
        "corpus_root": env("R7_CORPUS_ROOT"),
        "g6_v7_sample": {"status": env("R7_G6"), "detail": env("R7_G6_DETAIL")},
        "g6b_enum_failclosed": {"status": env("R7_G6B"), "detail": env("R7_G6B_DETAIL")},
        "g7_v6_regression": {"status": env("R7_G7"), "detail": env("R7_G7_DETAIL")},
        "g8_full_corpus": {
            "status": env("R7_G8"),
            "requested": env("R7_G8_REQUESTED") == "1",
            "detail": env("R7_G8_DETAIL"),
            "total": env_int("R7_G8_TOTAL"),
            "ok": env_int("R7_G8_OK"),
            "fail": env_int("R7_G8_FAIL"),
            "nonenum_fail": env_int("R7_G8_NONENUM"),
        },
    },
}
with open(os.environ["R7_SUMMARY_PATH"], "w", encoding="utf-8") as handle:
    json.dump(summary, handle, indent=2, sort_keys=True)
    handle.write("\n")
R7PYEOF
SUMMARY_PY_RC=$?
if [ "$SUMMARY_PY_RC" -eq 0 ] && [ -s "$BASE_RESOLVED/build_revela_sui_v7.json" ]; then
  gate_result summary_write OK "$BASE_RESOLVED/build_revela_sui_v7.json (python3 rc=0)"
else
  gate_result summary_write FAIL "python3 JSON summary write failed rc=$SUMMARY_PY_RC (path=$BASE_RESOLVED/build_revela_sui_v7.json) - the build result is FAIL"
fi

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
