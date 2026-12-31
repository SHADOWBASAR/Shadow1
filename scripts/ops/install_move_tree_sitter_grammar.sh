#!/usr/bin/env bash
# Build the pinned MystenLabs Move Tree-Sitter grammar without touching production.
# A later canonical install requires --install, the exact acknowledgement token,
# and --expected-sha256 from a previously validated staging artifact.
set -euo pipefail

export LC_ALL=C
export TZ=UTC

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

abspath() {
  python3 -c 'import os, sys; print(os.path.abspath(sys.argv[1]))' "$1"
}

BUILD_ROOT="$(abspath "$BUILD_ROOT")"
[[ -n "$SOURCE_DIR" ]] && SOURCE_DIR="$(abspath "$SOURCE_DIR")"
[[ -n "$OUTPUT" ]] || OUTPUT="$BUILD_ROOT/out/move.so"
OUTPUT="$(abspath "$OUTPUT")"
[[ -n "$RECEIPT" ]] || RECEIPT="$OUTPUT.receipt.json"
RECEIPT="$(abspath "$RECEIPT")"

# The only permitted production write is the explicitly gated canonical target.
for staging_path in "$BUILD_ROOT" "$OUTPUT" "$RECEIPT"; do
  case "$staging_path" in
    /srv/shadow/prod|/srv/shadow/prod/*)
      die "staging/build paths must stay outside /srv/shadow/prod: $staging_path"
      ;;
  esac
done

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

[[ ! -e "$OUTPUT" ]] || die "output already exists; choose a fresh staging path: $OUTPUT"
[[ ! -e "$RECEIPT" ]] || die "receipt already exists; choose a fresh staging path: $RECEIPT"
mkdir -p "$BUILD_ROOT" "$(dirname "$OUTPUT")" "$(dirname "$RECEIPT")"

FRESH_CLONE=0
if [[ -z "$SOURCE_DIR" ]]; then
  SOURCE_DIR="$BUILD_ROOT/source"
  [[ ! -e "$SOURCE_DIR" ]] || die "source already exists; choose a fresh build root: $SOURCE_DIR"
  # --sparse + --filter keeps a fresh Sui clone bounded; the immutable pin is
  # fetched separately because it need not be the current default-branch tip.
  git clone --quiet --filter=blob:none --sparse --no-checkout --depth 1 \
    "$SOURCE_REPO" "$SOURCE_DIR"
  git -C "$SOURCE_DIR" sparse-checkout set "$GRAMMAR_REL"
  git -C "$SOURCE_DIR" fetch --quiet --depth 1 origin "$SOURCE_PIN"
  git -C "$SOURCE_DIR" checkout --quiet --detach "$SOURCE_PIN"
  FRESH_CLONE=1
fi

[[ -d "$SOURCE_DIR" ]] || die "source directory does not exist: $SOURCE_DIR"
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

export SOURCE_DATE_EPOCH="$(git -C "$SOURCE_DIR" show -s --format=%ct "$SOURCE_PIN")"
TMP_OUTPUT="$OUTPUT.tmp.$$"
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
gcc -shared -fPIC -O2 -std=c11 \
  -ffile-prefix-map="$GRAMMAR_DIR"=. \
  -fdebug-prefix-map="$GRAMMAR_DIR"=. \
  -I"$GRAMMAR_DIR/src" \
  "${SOURCES[@]}" \
  -Wl,--build-id=sha1 \
  -o "$TMP_OUTPUT"
chmod 0755 "$TMP_OUTPUT"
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
python3 - "$RECEIPT" <<'PY'
import hashlib
import json
import os
import platform
from pathlib import Path
import sys

receipt = Path(sys.argv[1])
artifact = Path(os.environ["RECEIPT_ARTIFACT"])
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
temporary = receipt.with_name(receipt.name + ".tmp." + str(os.getpid()))
temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
os.replace(temporary, receipt)
PY

cat "$RECEIPT"
