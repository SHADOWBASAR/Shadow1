#!/usr/bin/env bash
# Build the pinned MystenLabs Move Tree-Sitter grammar without touching production.
# A later canonical install requires --install, the exact acknowledgement token,
# and --expected-sha256 from a previously validated staging artifact.
set -euo pipefail
umask 077

export LC_ALL=C
export TZ=UTC
export GIT_OPTIONAL_LOCKS=0

readonly SOURCE_REPO="https://github.com/MystenLabs/sui.git"
# nowarp/skry@382f9cf226c036fa617aca98be579e334b8dcff2 pins this submodule.
readonly SOURCE_PIN="1a27af4bf7ea29b0058c4d5b19ccc98f963f9b2e"
readonly GRAMMAR_REL="external-crates/move/tooling/tree-sitter"
readonly CANONICAL_TARGET="/srv/shadow/prod/runtime/tree-sitter/move.so"
readonly INSTALL_ACK_TOKEN="ERSIN5-MOVE-GRAMMAR-REPAIR"
readonly TASK_ID="ERSIN5-MOVE-GRAMMAR-REPAIR"

BUILD_ROOT="/srv/shadow/staging/move-tree-sitter-${SOURCE_PIN:0:12}"
SOURCE_DIR=""
OUTPUT=""
RECEIPT=""
EXPECTED_SHA256=""
INSTALL=0
INSTALL_ACK=""

usage() {
  cat <<EOF
Usage: $0 [options]

Build (default; no production writes):
  --build-root PATH       Fresh staging work root (default: $BUILD_ROOT)
  --source-dir PATH       Existing clean Sui checkout at $SOURCE_PIN;
                          omit to create a fresh partial git clone
  --output PATH           New staging .so path (default: BUILD_ROOT/out/move.so)
  --receipt PATH          New staging JSON receipt (default: OUTPUT.receipt.json)
  --expected-sha256 HEX   Require the built artifact to match this digest

Later gated canonical install (still builds and validates from source first):
  --install               Atomically install to $CANONICAL_TARGET
  --production-install-ack $INSTALL_ACK_TOKEN
  --expected-sha256 HEX   Mandatory reviewed staging digest for --install

The script never installs to a legacy /opt location. It uses GCC directly;
no Cargo command is run. Existing source/output/receipt paths are never reset.
EOF
}

die() {
  echo "ERROR: $*" >&2
  exit 2
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --build-root)
      [[ $# -ge 2 ]] || die "--build-root requires a path"
      BUILD_ROOT="$2"
      shift 2
      ;;
    --source-dir)
      [[ $# -ge 2 ]] || die "--source-dir requires a path"
      SOURCE_DIR="$2"
      shift 2
      ;;
    --output)
      [[ $# -ge 2 ]] || die "--output requires a path"
      OUTPUT="$2"
      shift 2
      ;;
    --receipt)
      [[ $# -ge 2 ]] || die "--receipt requires a path"
      RECEIPT="$2"
      shift 2
      ;;
    --expected-sha256)
      [[ $# -ge 2 ]] || die "--expected-sha256 requires a digest"
      EXPECTED_SHA256="${2,,}"
      shift 2
      ;;
    --install)
      INSTALL=1
      shift
      ;;
    --production-install-ack)
      [[ $# -ge 2 ]] || die "--production-install-ack requires a token"
      INSTALL_ACK="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      die "unknown argument: $1"
      ;;
  esac
done

for tool in git gcc python3 readelf nm sha256sum cmp install; do
  command -v "$tool" >/dev/null 2>&1 || die "required tool is missing: $tool"
done

resolve_staging_path() {
  # Resolve existing parents even when the leaf is absent.  Re-resolving and
  # comparing EXPECTED before writes detects replacement of a resolved
  # component by a symlink.  Existing ancestors must be owned by root/us and
  # not group/world-writable (sticky shared parents such as /tmp are allowed).
  python3 - "$1" "$2" "${3:-}" <<'PY'
import os
import grp
from pathlib import Path
import pwd
import stat
import sys

label = sys.argv[2]
expected = sys.argv[3]


def fail(message: str) -> None:
    print(f"ERROR: {label}: {message}", file=sys.stderr)
    raise SystemExit(2)


try:
    absolute = Path(os.path.abspath(sys.argv[1]))
    resolved = absolute.resolve(strict=False)
    production = Path("/srv/shadow/prod").resolve(strict=False)
except (OSError, RuntimeError) as exc:
    fail(f"cannot resolve path safely: {type(exc).__name__}: {exc}")

if resolved == production or production in resolved.parents:
    fail(f"resolved staging target escapes into /srv/shadow/prod: {resolved}")
if expected and os.fspath(resolved) != expected:
    fail(f"resolved target changed from {expected} to {resolved}")

allowed_uids = {0, os.geteuid()}
current_user = pwd.getpwuid(os.geteuid()).pw_name


def unsafe_group_write(gid: int) -> bool:
    # Ubuntu user-private groups are safe even when the group-write bit is
    # present.  Fail closed for unknown groups or any additional member/user.
    try:
        members = set(grp.getgrgid(gid).gr_mem)
        members.update(entry.pw_name for entry in pwd.getpwall() if entry.pw_gid == gid)
    except (KeyError, OSError):
        return True
    return bool(members - {current_user, "root"})


for candidate in (absolute, resolved):
    for component in (candidate, *candidate.parents):
        try:
            link_stat = component.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            fail(f"cannot inspect {component}: {exc}")
        if link_stat.st_uid not in allowed_uids:
            fail(f"path component is not owned by root or the current user: {component}")
        try:
            component_stat = component.stat() if component.is_symlink() else link_stat
        except FileNotFoundError:
            # A dangling leaf symlink is already accounted for by resolve().
            continue
        except OSError as exc:
            fail(f"cannot stat {component}: {exc}")
        if component != candidate and not stat.S_ISDIR(component_stat.st_mode):
            fail(f"non-directory path ancestor: {component}")
        if stat.S_ISDIR(component_stat.st_mode):
            world_writable = bool(component_stat.st_mode & 0o002)
            sticky = bool(component_stat.st_mode & stat.S_ISVTX)
            if world_writable and not sticky:
                fail(f"unsafe world-writable path component: {component}")
            if component_stat.st_mode & 0o020 and unsafe_group_write(component_stat.st_gid):
                fail(f"unsafe group/world-writable path component: {component}")

print(resolved)
PY
}

assert_staging_path() {
  resolve_staging_path "$1" "$2" "${3:-}" >/dev/null
}

assert_output_receipt_paths() {
  local output_resolved receipt_resolved
  output_resolved="$(resolve_staging_path "$OUTPUT" "OUTPUT" "$OUTPUT")"
  receipt_resolved="$(resolve_staging_path "$RECEIPT" "RECEIPT" "$RECEIPT")"
  [[ "$output_resolved" != "$receipt_resolved" ]] || \
    die "OUTPUT and RECEIPT must not resolve to the same target: $output_resolved"
}

secure_mkdir() {
  local resolved
  resolved="$(resolve_staging_path "$1" "$2" "${3:-}")"
  mkdir -p -- "$resolved"
  assert_staging_path "$resolved" "$2" "$resolved"
}

BUILD_ROOT="$(resolve_staging_path "$BUILD_ROOT" "BUILD_ROOT")"
[[ -n "$SOURCE_DIR" ]] && SOURCE_DIR="$(resolve_staging_path "$SOURCE_DIR" "SOURCE_DIR")"
[[ -n "$OUTPUT" ]] || OUTPUT="$BUILD_ROOT/out/move.so"
OUTPUT="$(resolve_staging_path "$OUTPUT" "OUTPUT")"
[[ -n "$RECEIPT" ]] || RECEIPT="$OUTPUT.receipt.json"
RECEIPT="$(resolve_staging_path "$RECEIPT" "RECEIPT")"
assert_output_receipt_paths

if [[ -n "$EXPECTED_SHA256" && ! "$EXPECTED_SHA256" =~ ^[0-9a-f]{64}$ ]]; then
  die "--expected-sha256 must be exactly 64 hexadecimal characters"
fi
if [[ "$INSTALL" -eq 1 ]]; then
  [[ "$INSTALL_ACK" == "$INSTALL_ACK_TOKEN" ]] || \
    die "--install requires --production-install-ack $INSTALL_ACK_TOKEN"
  [[ -n "$EXPECTED_SHA256" ]] || \
    die "--install requires the reviewed --expected-sha256 staging digest"
elif [[ -n "$INSTALL_ACK" ]]; then
  die "--production-install-ack is valid only together with --install"
fi

[[ ! -e "$BUILD_ROOT" && ! -L "$BUILD_ROOT" ]] || \
  die "BUILD_ROOT must be a fresh private directory: $BUILD_ROOT"
[[ ! -e "$OUTPUT" && ! -L "$OUTPUT" ]] || die "output already exists; choose a fresh staging path: $OUTPUT"
[[ ! -e "$RECEIPT" && ! -L "$RECEIPT" ]] || die "receipt already exists; choose a fresh staging path: $RECEIPT"
[[ -d "$(dirname "$BUILD_ROOT")" ]] || \
  die "BUILD_ROOT parent must already be a safe existing directory: $(dirname "$BUILD_ROOT")"
assert_staging_path "$(dirname "$BUILD_ROOT")" "BUILD_ROOT parent"
mkdir -m 0700 -- "$BUILD_ROOT"
assert_staging_path "$BUILD_ROOT" "BUILD_ROOT" "$BUILD_ROOT"
secure_mkdir "$(dirname "$OUTPUT")" "OUTPUT parent"
secure_mkdir "$(dirname "$RECEIPT")" "RECEIPT parent"
assert_output_receipt_paths

FRESH_CLONE=0
if [[ -z "$SOURCE_DIR" ]]; then
  SOURCE_DIR="$(resolve_staging_path "$BUILD_ROOT/source" "SOURCE_DIR")"
  [[ ! -e "$SOURCE_DIR" && ! -L "$SOURCE_DIR" ]] || die "source already exists; choose a fresh build root: $SOURCE_DIR"
  assert_staging_path "$SOURCE_DIR" "SOURCE_DIR" "$SOURCE_DIR"
  # --sparse + --filter keeps a fresh Sui clone bounded; the immutable pin is
  # fetched separately because it need not be the current default-branch tip.
  git clone --quiet --filter=blob:none --sparse --no-checkout --depth 1 \
    "$SOURCE_REPO" "$SOURCE_DIR"
  assert_staging_path "$SOURCE_DIR" "SOURCE_DIR" "$SOURCE_DIR"
  git -C "$SOURCE_DIR" sparse-checkout set "$GRAMMAR_REL"
  assert_staging_path "$SOURCE_DIR" "SOURCE_DIR" "$SOURCE_DIR"
  git -C "$SOURCE_DIR" fetch --quiet --depth 1 origin "$SOURCE_PIN"
  assert_staging_path "$SOURCE_DIR" "SOURCE_DIR" "$SOURCE_DIR"
  git -C "$SOURCE_DIR" checkout --quiet --detach "$SOURCE_PIN"
  assert_staging_path "$SOURCE_DIR" "SOURCE_DIR" "$SOURCE_DIR"
  FRESH_CLONE=1
fi

[[ -d "$SOURCE_DIR" ]] || die "source directory does not exist: $SOURCE_DIR"
assert_staging_path "$SOURCE_DIR" "SOURCE_DIR" "$SOURCE_DIR"
ACTUAL_HEAD="$(git -C "$SOURCE_DIR" rev-parse HEAD 2>/dev/null)" || \
  die "source is not a git checkout: $SOURCE_DIR"
[[ "$ACTUAL_HEAD" == "$SOURCE_PIN" ]] || \
  die "source HEAD $ACTUAL_HEAD does not match required pin $SOURCE_PIN"
ACTUAL_REPO="$(git -C "$SOURCE_DIR" remote get-url origin 2>/dev/null)" || \
  die "source checkout has no origin remote"
case "$ACTUAL_REPO" in
  https://github.com/MystenLabs/sui|https://github.com/MystenLabs/sui.git|git@github.com:MystenLabs/sui.git)
    ;;
  *)
    die "unexpected source origin: $ACTUAL_REPO"
    ;;
esac
git -C "$SOURCE_DIR" diff --quiet -- "$GRAMMAR_REL" || \
  die "tracked grammar source has unstaged changes"
git -C "$SOURCE_DIR" diff --cached --quiet -- "$GRAMMAR_REL" || \
  die "tracked grammar source has staged changes"
git -C "$SOURCE_DIR" ls-files --error-unmatch "$GRAMMAR_REL/src/parser.c" >/dev/null || \
  die "pinned parser.c is not tracked"

GRAMMAR_DIR="$SOURCE_DIR/$GRAMMAR_REL"
GRAMMAR_DIR="$(resolve_staging_path "$GRAMMAR_DIR" "GRAMMAR_DIR")"
GRAMMAR_SRC="$(resolve_staging_path "$GRAMMAR_DIR/src" "grammar src")"
PARSER_C="$GRAMMAR_DIR/src/parser.c"
PARSER_H="$GRAMMAR_DIR/src/tree_sitter/parser.h"
[[ -s "$PARSER_C" && -s "$PARSER_H" && -s "$GRAMMAR_DIR/grammar.js" ]] || \
  die "pinned grammar source is incomplete: $GRAMMAR_DIR"

SOURCES=("$PARSER_C")
if [[ -f "$GRAMMAR_DIR/src/scanner.c" ]]; then
  SOURCES+=("$GRAMMAR_DIR/src/scanner.c")
fi
[[ ! -f "$GRAMMAR_DIR/src/scanner.cc" ]] || \
  die "this pinned installer expects the C scanner, not scanner.cc"

# Reject every untracked or ignored payload below the grammar, including an
# unversioned scanner.c or include-shadowing src/stdint.h.  Build outputs live
# outside this tree, so a clean fresh clone must remain completely clean here.
UNTRACKED_GRAMMAR="$(git -C "$SOURCE_DIR" ls-files --others --exclude-standard -- "$GRAMMAR_REL")" || \
  die "could not enumerate untracked grammar files"
[[ -z "$UNTRACKED_GRAMMAR" ]] || \
  die "untracked files under $GRAMMAR_REL are forbidden: $UNTRACKED_GRAMMAR"
IGNORED_GRAMMAR="$(git -C "$SOURCE_DIR" ls-files --others --ignored --exclude-standard -- "$GRAMMAR_REL")" || \
  die "could not enumerate ignored grammar files"
[[ -z "$IGNORED_GRAMMAR" ]] || \
  die "ignored files under $GRAMMAR_REL are forbidden: $IGNORED_GRAMMAR"

TRACKED_INPUTS=(
  "grammar.js"
  "src/grammar.json"
  "src/parser.c"
  "src/tree_sitter/alloc.h"
  "src/tree_sitter/array.h"
  "src/tree_sitter/parser.h"
)
if [[ -f "$GRAMMAR_DIR/src/scanner.c" ]]; then
  TRACKED_INPUTS+=("src/scanner.c")
fi
for relative_input in "${TRACKED_INPUTS[@]}"; do
  git -C "$SOURCE_DIR" ls-files --error-unmatch "$GRAMMAR_REL/$relative_input" >/dev/null || \
    die "compiler/include input is not pinned in the git index: $relative_input"
done
case "$OUTPUT" in
  "$GRAMMAR_DIR"|"$GRAMMAR_DIR"/*) die "OUTPUT must stay outside GRAMMAR_REL: $OUTPUT" ;;
esac
case "$RECEIPT" in
  "$GRAMMAR_DIR"|"$GRAMMAR_DIR"/*) die "RECEIPT must stay outside GRAMMAR_REL: $RECEIPT" ;;
esac
assert_staging_path "$GRAMMAR_DIR/src" "grammar src" "$GRAMMAR_SRC"
assert_output_receipt_paths

export SOURCE_DATE_EPOCH="$(git -C "$SOURCE_DIR" show -s --format=%ct "$SOURCE_PIN")"
TMP_OUTPUT="$(resolve_staging_path "$OUTPUT.tmp.$$" "TMP_OUTPUT")"
TMP_TARGET="$CANONICAL_TARGET.tmp.$$"
cleanup() {
  rm -f -- "$TMP_OUTPUT"
  if [[ "$INSTALL" -eq 1 ]]; then
    rm -f -- "$TMP_TARGET"
  fi
}
trap cleanup EXIT

# Prefix maps remove the fresh-clone absolute path from compiler provenance.
# No debug information is emitted; the build-id is content-derived.
assert_staging_path "$TMP_OUTPUT" "TMP_OUTPUT" "$TMP_OUTPUT"
assert_output_receipt_paths
gcc -shared -fPIC -O2 -std=c11 \
  -ffile-prefix-map="$GRAMMAR_DIR"=. \
  -fdebug-prefix-map="$GRAMMAR_DIR"=. \
  -I"$GRAMMAR_DIR/src" \
  "${SOURCES[@]}" \
  -Wl,--build-id=sha1 \
  -o "$TMP_OUTPUT"
assert_staging_path "$TMP_OUTPUT" "TMP_OUTPUT" "$TMP_OUTPUT"
chmod 0755 "$TMP_OUTPUT"
assert_staging_path "$TMP_OUTPUT" "TMP_OUTPUT" "$TMP_OUTPUT"
assert_output_receipt_paths
mv "$TMP_OUTPUT" "$OUTPUT"

ARTIFACT_SHA256="$(sha256sum "$OUTPUT" | awk '{print $1}')"
if [[ -n "$EXPECTED_SHA256" && "$ARTIFACT_SHA256" != "$EXPECTED_SHA256" ]]; then
  die "built artifact SHA-256 $ARTIFACT_SHA256 does not match expected $EXPECTED_SHA256"
fi

# Validate the actual bytes after rename/readback, not just compiler success.
python3 - "$OUTPUT" <<'PY'
import ctypes
import hashlib
import platform
import struct
import sys
from pathlib import Path

path = Path(sys.argv[1])
raw = path.read_bytes()
if len(raw) < 64 or raw[:4] != b"\x7fELF":
    raise SystemExit("artifact is not ELF")
if raw[4] != 2 or raw[5] != 1:
    raise SystemExit("artifact is not little-endian ELF64")
e_type, e_machine = struct.unpack_from("<HH", raw, 16)
if e_type != 3:
    raise SystemExit(f"artifact is not ET_DYN: {e_type}")
expected = {"x86_64": 62, "amd64": 62, "aarch64": 183, "arm64": 183}.get(platform.machine().lower())
if expected is None or e_machine != expected:
    raise SystemExit(f"ELF architecture mismatch: e_machine={e_machine}, expected={expected}")
library = ctypes.CDLL(str(path))
if not getattr(library, "tree_sitter_move", None):
    raise SystemExit("tree_sitter_move symbol is missing")
print(
    "ELF64_LSB_ET_DYN",
    f"e_machine={e_machine}",
    f"bytes={len(raw)}",
    f"sha256={hashlib.sha256(raw).hexdigest()}",
    "ctypes_load=OK",
    "symbol=tree_sitter_move",
)
PY
readelf -h "$OUTPUT" | grep -q 'Class:[[:space:]]*ELF64' || \
  die "readelf did not confirm ELF64"
nm -D --defined-only "$OUTPUT" | grep -Eq '[[:space:]]tree_sitter_move$' || \
  die "dynamic symbol readback did not find tree_sitter_move"
READBACK_SHA256="$(sha256sum "$OUTPUT" | awk '{print $1}')"
[[ "$READBACK_SHA256" == "$ARTIFACT_SHA256" ]] || \
  die "artifact changed during validation/readback"

INSTALLED_SHA256=""
if [[ "$INSTALL" -eq 1 ]]; then
  mkdir -p "$(dirname "$CANONICAL_TARGET")"
  install -m 0755 "$OUTPUT" "$TMP_TARGET"
  TMP_TARGET_SHA256="$(sha256sum "$TMP_TARGET" | awk '{print $1}')"
  [[ "$TMP_TARGET_SHA256" == "$EXPECTED_SHA256" ]] || \
    die "temporary canonical target digest mismatch before rename"
  mv -f "$TMP_TARGET" "$CANONICAL_TARGET"
  INSTALLED_SHA256="$(sha256sum "$CANONICAL_TARGET" | awk '{print $1}')"
  [[ "$INSTALLED_SHA256" == "$EXPECTED_SHA256" ]] || \
    die "canonical target digest mismatch after rename"
  cmp -s "$OUTPUT" "$CANONICAL_TARGET" || \
    die "canonical target differs from validated staging artifact"
  python3 - "$CANONICAL_TARGET" <<'PY'
import ctypes
import sys
library = ctypes.CDLL(sys.argv[1])
if not getattr(library, "tree_sitter_move", None):
    raise SystemExit("installed tree_sitter_move symbol is missing")
print("canonical_ctypes_load=OK")
PY
fi

CC_VERSION="$(gcc --version | sed -n '1p')"
export RECEIPT_SOURCE_REPO="$SOURCE_REPO"
export RECEIPT_ACTUAL_REPO="$ACTUAL_REPO"
export RECEIPT_SOURCE_PIN="$SOURCE_PIN"
export RECEIPT_GRAMMAR_DIR="$GRAMMAR_DIR"
export RECEIPT_FRESH_CLONE="$FRESH_CLONE"
export RECEIPT_CC_VERSION="$CC_VERSION"
export RECEIPT_ARTIFACT="$OUTPUT"
export RECEIPT_ARTIFACT_SHA256="$ARTIFACT_SHA256"
export RECEIPT_READBACK_SHA256="$READBACK_SHA256"
export RECEIPT_INSTALL="$INSTALL"
export RECEIPT_CANONICAL_TARGET="$CANONICAL_TARGET"
export RECEIPT_INSTALLED_SHA256="$INSTALLED_SHA256"
export RECEIPT_TASK_ID="$TASK_ID"
export RECEIPT_EXPECTED_PATH="$RECEIPT"
export RECEIPT_EXPECTED_ARTIFACT="$OUTPUT"
assert_output_receipt_paths
python3 - "$RECEIPT" <<'PY'
import hashlib
import json
import os
import platform
from pathlib import Path
import sys

production = Path("/srv/shadow/prod").resolve(strict=False)


def safe_resolve(path: Path, expected: str) -> Path:
    resolved = path.resolve(strict=False)
    if resolved == production or production in resolved.parents:
        raise SystemExit(f"ERROR: receipt path escapes into production: {resolved}")
    if os.fspath(resolved) != expected:
        raise SystemExit(f"ERROR: receipt path changed from {expected} to {resolved}")
    return resolved


receipt = safe_resolve(Path(sys.argv[1]), os.environ["RECEIPT_EXPECTED_PATH"])
artifact = safe_resolve(
    Path(os.environ["RECEIPT_ARTIFACT"]), os.environ["RECEIPT_EXPECTED_ARTIFACT"]
)
if receipt == artifact:
    raise SystemExit("ERROR: OUTPUT and RECEIPT resolved to the same target")
grammar_dir = Path(os.environ["RECEIPT_GRAMMAR_DIR"])
source_hashes = {}
for relative in (
    "grammar.js",
    "src/grammar.json",
    "src/parser.c",
    "src/tree_sitter/parser.h",
    "src/scanner.c",
):
    path = grammar_dir / relative
    if path.is_file():
        source_hashes[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
installed = os.environ["RECEIPT_INSTALL"] == "1"
payload = {
    "task_id": os.environ["RECEIPT_TASK_ID"],
    "status": "INSTALLED_VALIDATED" if installed else "BUILT_VALIDATED",
    "source": {
        "repository": os.environ["RECEIPT_SOURCE_REPO"],
        "checkout_origin": os.environ["RECEIPT_ACTUAL_REPO"],
        "pin": os.environ["RECEIPT_SOURCE_PIN"],
        "head": os.environ["RECEIPT_SOURCE_PIN"],
        "fresh_git_clone": os.environ["RECEIPT_FRESH_CLONE"] == "1",
        "source_date_epoch": os.environ["SOURCE_DATE_EPOCH"],
        "file_sha256": source_hashes,
    },
    "compiler": {
        "command": "gcc -shared -fPIC -O2 -std=c11",
        "version": os.environ["RECEIPT_CC_VERSION"],
        "host_machine": platform.machine(),
    },
    "artifact": {
        "path": str(artifact),
        "sha256": os.environ["RECEIPT_ARTIFACT_SHA256"],
        "readback_sha256": os.environ["RECEIPT_READBACK_SHA256"],
        "size_bytes": artifact.stat().st_size,
        "format": "ELF64_LSB_ET_DYN",
        "dynamic_symbol": "tree_sitter_move",
        "ctypes_load": "OK",
    },
    "install": {
        "requested": installed,
        "target": os.environ["RECEIPT_CANONICAL_TARGET"],
        "installed": installed,
        "sha256": os.environ["RECEIPT_INSTALLED_SHA256"] or None,
        "gate": "explicit_ack_plus_reviewed_sha256" if installed else "NOT_REQUESTED",
    },
    "production_writes": [os.environ["RECEIPT_CANONICAL_TARGET"]] if installed else [],
    "runtime_acceptance": "NOT_PERFORMED",
    "full_loop_accepted": False,
}
temporary = receipt.with_name(receipt.name + ".tmp." + str(os.getpid())).resolve(strict=False)
if temporary.parent != receipt.parent:
    raise SystemExit("ERROR: temporary receipt escaped its private parent")
flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
descriptor = os.open(temporary, flags, 0o600)
with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
    handle.write(json.dumps(payload, indent=2, sort_keys=True) + "\n")
receipt = safe_resolve(receipt, os.environ["RECEIPT_EXPECTED_PATH"])
temporary = safe_resolve(temporary, os.fspath(temporary))
if receipt.exists() or receipt.is_symlink():
    raise SystemExit("ERROR: receipt target appeared during receipt creation")
# Atomic no-overwrite publication on the same filesystem.  A third-party
# symlink or file at RECEIPT makes os.link fail instead of being replaced.
os.link(temporary, receipt, follow_symlinks=False)
temporary.unlink()
PY

cat "$RECEIPT"
