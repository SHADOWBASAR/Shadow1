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

export PATH="$TOOLS_DIR/bin:$PATH"
movy --help >/dev/null
movy sui --help >/dev/null
echo "movy installed: $(command -v movy) ($MOVY_VERSION)"
echo "add to PATH: export PATH=\"$TOOLS_DIR/bin:\$PATH\""
