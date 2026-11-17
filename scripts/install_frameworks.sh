#!/usr/bin/env bash
# Installs pinned external frameworks OUTSIDE the repo (never committed).
# Offline-safe smoke checks only; no network targets, no Sui chain access.
set -euo pipefail

MOVY_VERSION="${MOVY_VERSION:-v0.0.4}"
TOOLS_DIR="${SHADOW_TOOLS_DIR:-$HOME/.shadow-tools}"
mkdir -p "$TOOLS_DIR/bin" "$TOOLS_DIR/src"

arch="$(uname -m)"
case "$arch" in
  x86_64) asset="movy-linux-amd64.tar.gz" ;;
  aarch64|arm64) asset="movy-linux-arm64.tar.gz" ;;
  *) echo "unsupported arch: $arch" >&2; exit 1 ;;
esac

url="https://github.com/BitsLabSec/movy/releases/download/${MOVY_VERSION}/${asset}"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
curl -fsSL --retry 3 -o "$tmp/$asset" "$url"
echo "movy asset sha256: $(sha256sum "$tmp/$asset" | cut -d' ' -f1)"
tar -xzf "$tmp/$asset" -C "$tmp"
movy_bin="$(find "$tmp" -type f -name movy | head -n1)"
[ -n "$movy_bin" ] || { echo "movy binary not found in archive" >&2; exit 1; }
install -m 0755 "$movy_bin" "$TOOLS_DIR/bin/movy"

CVC5_VERSION="${CVC5_VERSION:-1.4.2}"
Z3_VERSION="${Z3_VERSION:-4.13.4}"
REVELA_VERSION="${REVELA_VERSION:-v1.0.0}"

fetch() { # url dest
  curl -fsSL --retry 3 -o "$2" "$1"
  echo "$(basename "$2") sha256: $(sha256sum "$2" | cut -d' ' -f1)"
}

if [ "$arch" = "x86_64" ]; then
  fetch "https://github.com/cvc5/cvc5/releases/download/cvc5-${CVC5_VERSION}/cvc5-Linux-x86_64-static.zip" "$tmp/cvc5.zip"
  unzip -q "$tmp/cvc5.zip" -d "$tmp/cvc5"
  install -m 0755 "$(find "$tmp/cvc5" -type f -name cvc5 | head -n1)" "$TOOLS_DIR/bin/cvc5"

  fetch "https://github.com/Z3Prover/z3/releases/download/z3-${Z3_VERSION}/z3-${Z3_VERSION}-x64-glibc-2.35.zip" "$tmp/z3.zip"
  unzip -q "$tmp/z3.zip" -d "$tmp/z3"
  install -m 0755 "$(find "$tmp/z3" -type f -name z3 | head -n1)" "$TOOLS_DIR/bin/z3"

  fetch "https://github.com/verichains/revela/releases/download/${REVELA_VERSION}/revela-x86_64-unknown-linux-gnu" "$tmp/revela"
  install -m 0755 "$tmp/revela" "$TOOLS_DIR/bin/revela"
fi

export PATH="$TOOLS_DIR/bin:$PATH"
movy --help >/dev/null
movy sui --help >/dev/null
echo "movy installed: $(command -v movy) ($MOVY_VERSION)"
if [ "$arch" = "x86_64" ]; then
  cvc5 --version | head -n1
  z3 --version
  revela --help >/dev/null && echo "revela ok ($REVELA_VERSION)"
fi
echo "add to PATH: export PATH=\"$TOOLS_DIR/bin:\$PATH\""
