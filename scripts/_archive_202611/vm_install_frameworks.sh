#!/usr/bin/env bash
# Installs pinned defensive-analysis frameworks on the Shadow heavy worker VM.
# Offline-safe: binaries come from public GitHub releases; no live targets, no chain.
# Invoked by create_heavy_worker.sh via `az vm run-command` (runs as root on the VM).
set -euo pipefail
TOOLS_DIR=/opt/shadow/tools
mkdir -p "$TOOLS_DIR/bin"
apt-get update -y
apt-get install -y build-essential pkg-config libssl-dev clang cmake curl unzip git
cd "$(mktemp -d)"

curl -fsSL --retry 3 -o movy.tar.gz https://github.com/BitsLabSec/movy/releases/download/v0.0.4/movy-linux-amd64.tar.gz
echo "movy sha256: $(sha256sum movy.tar.gz | cut -d' ' -f1)"
tar -xzf movy.tar.gz
install -m0755 "$(find . -type f -name movy | head -n1)" "$TOOLS_DIR/bin/movy"

curl -fsSL --retry 3 -o cvc5.zip https://github.com/cvc5/cvc5/releases/download/cvc5-1.4.2/cvc5-Linux-x86_64-static.zip
unzip -q cvc5.zip -d cvc5 && install -m0755 "$(find cvc5 -type f -name cvc5 | head -n1)" "$TOOLS_DIR/bin/cvc5"

curl -fsSL --retry 3 -o z3.zip https://github.com/Z3Prover/z3/releases/download/z3-5.3.3/z3-5.3.3-x64-glibc-2.39.zip
unzip -q z3.zip -d z3 && install -m0755 "$(find z3 -type f -name z3 | head -n1)" "$TOOLS_DIR/bin/z3"

curl -fsSL --retry 3 -o "$TOOLS_DIR/bin/revela" https://github.com/verichains/revela/releases/download/v1.0.0/revela-x86_64-unknown-linux-gnu
chmod 0755 "$TOOLS_DIR/bin/revela"

echo 'export PATH=/opt/shadow/tools/bin:$PATH' > /etc/profile.d/shadow-tools.sh
"$TOOLS_DIR/bin/movy" --help >/dev/null && echo "movy ok (v0.0.4)"
"$TOOLS_DIR/bin/cvc5" --version | head -n1
"$TOOLS_DIR/bin/z3" --version
echo "shadow-worker frameworks installed $(date -u +%FT%TZ)"
