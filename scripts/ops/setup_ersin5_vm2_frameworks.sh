#!/usr/bin/env bash
# =============================================================================
# PKG162-ERSIN5-VM2-FULL-FRAMEWORK-SETUP
# Task-ID : PKG162-ERSIN5-VM2-FULL-FRAMEWORK-SETUP (context: PKG162-FRAMEWORK-ADAPTER-CLOSURE)
# Date    : 2026-12-29 | Author: shadow-framework-engineer (SOLE setup writer on VM2)
# Target  : shadow-vm2 (azure_heavy_verifier, 20.84.49.17, ersin5 sub f0378b3f-2882-43e9-97ee-c07cd45d0ae6)
#
# Installs + documents (real version/import readbacks -> log + readback JSON):
#   [1]  apt build prerequisites (PARALLAX/sui-fork toolchain: clang/llvm/cmake/protoc/ssl)
#   [2]  Rust stable + Cargo (+ rustfmt) via official rustup
#   [3]  Python 3.12 venv /srv/shadow/prod/venv (ERSIN5-CANONICAL-ROOT-DEPLOY
#        2026-12-31: EIN kanonischer Root /srv/shadow/prod; /srv/shadow/venvs/shadow
#        bleibt NUR Kompatibilitaets-Symlink) with repo .[graph,test]
#        (pyarrow, Ladybug>=0.24, numpy/scipy/duckdb/polars/tree-sitter/neo4j/z3-solver, pytest)
#   [4]  venv import readbacks
#   [5]  .NET 8 SDK (official dotnet-install.sh)
#   [6]  Boogie 3.5.8 (official NuGet dotnet tool) as sui-prover backend
#   [7]  Triple-SMT: Z3 4.13.4 + cvc5 1.4.2 (pins from config/frameworks.json +
#        scripts/install_frameworks.sh) + Bitwuzla 0.11.1 (official release asset)
#   [8]  Sui CLI mainnet-v1.69.2 (official MystenLabs release, Move-2024 lint surface)
#        - documented deviation: catalog pin 1.69.1 has NO mainnet release asset
#          (existing tags: mainnet-v1.69.2 / testnet-v1.69.1); nearest mainnet tag used
#   [9]  sui-prover 1.5.3 (cargo install --locked, vendored staging source)
#   [10] Revela (official verichains release binary v1.0.0, URL from scripts/install_frameworks.sh;
#        catalog source-build pin 8332be6f / 1.0.1-alpha documented as alternative)
#   [11] Skry (nowarp/skry @ 382f9cf2, recursive clone, isolated venv,
#        /usr/local/bin/skry wrapper with deterministic SKRY_NO_LLM=1 mode)
#   [12] Knowdit/MoveScanner 1.1.3 Rust parser -> /usr/local/bin/knowdit-parser
#        (vendored staging source; patch state verified: ethnum 1.5.3 +
#        patches/knowdit_smitkg.patch sha256 7d2ba305...)
#   [13] tree-sitter binding readback + in-repo engine scripts py_compile
#   [14] PARALLAX/sui-fork PREREQUISITES readback only
#   [15] post-contract checks + readback JSON + summary
#
# Explicit NON-goals (VM2 role + protection contract):
#   - VM2 = ZERO ALL Movy: movy is NOT installed, NOT built, NOT run here.
#   - MoveScanner standalone binary stays UNINSTALLED: config/frameworks.json marks it
#     "unresolved_license_blocked" (no canonical repo, precursor license NONE, catalog
#     forbids guessed URLs). The 12-template capability (CAP-01..TIME-12) remains
#     in-repo in scripts/knowdit_rex_ityfuzz_graph_engine.py.
#   - PARALLAX/sui-fork: build PREREQUISITES only (fork source unresolved per catalog);
#     no :9002/:9005/:9006 services are built or started.
#   - No productive units, no systemd services, no mainnet transactions, no DB/graph
#     resets, no credential/gateway/model configuration, no secrets in logs.
#
# Idempotent: satisfied steps are skipped. Per-step rc + honest notes are recorded in
# setup-logs/steps.tsv; exit code 1 if any step failed, else 0.
# =============================================================================
set -uo pipefail

# ERSIN5-CANONICAL-ROOT-DEPLOY 2026-12-31: EIN kanonischer Root SHADOW_ROOT.
SHADOW_ROOT="/srv/shadow/prod"
REPO="${SHADOW_ROOT}/repo"
RUNTIME_DIR="${SHADOW_ROOT}/runtime"
LOGDIR="${RUNTIME_DIR}/setup-logs"
VENV="${SHADOW_ROOT}/venv"
VENV_COMPAT_LINK="/srv/shadow/venvs/shadow"
# Isoliertes externes Framework-Venv (SKRY) - KEIN zweiter kanonischer App-Venv.
SKRY_VENV="/srv/shadow/venvs/skry"
UPSTREAM="/srv/shadow/upstream_frameworks"
DOTNET_DIR="$HOME/.dotnet"
BOOGIE_VERSION="3.5.8"
SUI_TAG="mainnet-v1.69.2"
SUI_ASSET="sui-mainnet-v1.69.2-ubuntu-x86_64.tgz"
SUI_URL="https://github.com/MystenLabs/sui/releases/download/${SUI_TAG}/${SUI_ASSET}"
Z3_URL="https://github.com/Z3Prover/z3/releases/download/z3-4.13.4/z3-4.13.4-x64-glibc-2.35.zip"
CVC5_URL="https://github.com/cvc5/cvc5/releases/download/cvc5-1.4.2/cvc5-Linux-x86_64-static.zip"
BITWUZLA_URL="https://github.com/bitwuzla/bitwuzla/releases/download/0.11.1/Bitwuzla-Linux-x86_64-static.zip"
REVELA_URL="https://github.com/verichains/revela/releases/download/v1.0.0/revela-x86_64-unknown-linux-gnu"
SKRY_URL="https://github.com/nowarp/skry"
SKRY_PIN="382f9cf226c036fa617aca98be579e334b8dcff2"
KNOWDIT_PATCH_SHA="7d2ba3057e68dfbd7517b802d74f1806a915e2457a13a2c55ed981e8d1861f17"

mkdir -p "$LOGDIR" "$UPSTREAM"
MAIN_LOG="$LOGDIR/setup-frameworks.log"
VERSIONS_ENV="$LOGDIR/versions.env"
STEPS_TSV="$LOGDIR/steps.tsv"
READBACK_JSON="$LOGDIR/framework-setup-readback.json"
: > "$STEPS_TSV"
: > "$VERSIONS_ENV"
exec > >(tee -a "$MAIN_LOG") 2>&1

log() { printf '[%s] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }
record() { # $1 step-name  $2 rc  $3 note
  printf '%s\t%s\t%s\n' "$1" "$2" "$3" >> "$STEPS_TSV"
  log "STEP-RESULT $1 rc=$2 :: $3"
}
ver() { printf '%s=%s\n' "$1" "$2" >> "$VERSIONS_ENV"; }

# ---------- preflight ----------
if [ "$(hostname)" != "shadow-vm2" ]; then
  log "REFUSED: host '$(hostname)' is not shadow-vm2 (VM2-only setup; VM1 is the Movy engine)."
  exit 2
fi
if [[ ! -d "$REPO" ]]; then
  log "REFUSED: canonical repo missing: $REPO"
  exit 2
fi
if ! sudo -n true 2>/dev/null; then
  log "REFUSED: passwordless sudo required"
  exit 2
fi
log "START PKG162-ERSIN5-VM2-FULL-FRAMEWORK-SETUP host=$(hostname) user=$(whoami) repo=$REPO"

TMPD="$(mktemp -d /tmp/ersin5-setup.XXXXXX)"
trap 'rm -rf "$TMPD"' EXIT

# ---------- [1] apt prerequisites ----------
log "== [1/15] apt build prerequisites (PARALLAX/sui-fork toolchain) =="
export DEBIAN_FRONTEND=noninteractive
if sudo apt-get update -y >/dev/null 2>&1 && \
   sudo apt-get install -y build-essential pkg-config libssl-dev libclang-dev clang llvm-dev cmake protobuf-compiler unzip ca-certificates python3.12-venv >/dev/null 2>&1; then
  record apt-prereqs 0 "build-essential pkg-config libssl-dev libclang-dev clang llvm-dev cmake protobuf-compiler unzip ca-certificates python3.12-venv"
else
  record apt-prereqs 1 "apt-get update/install failed (see log)"
fi
ver PROTOC_VERSION "$(protoc --version 2>/dev/null || echo MISSING)"
ver CLANG_VERSION "$(clang --version 2>/dev/null | head -1 || echo MISSING)"
ver CMAKE_VERSION "$(cmake --version 2>/dev/null | head -1 || echo MISSING)"
ver GCC_VERSION "$(gcc --version 2>/dev/null | head -1 || echo MISSING)"
ver PKGCONFIG_VERSION "$(pkg-config --version 2>/dev/null || echo MISSING)"

# ---------- [2] Rust stable ----------
log "== [2/15] Rust stable + Cargo (official rustup) =="
if ! command -v cargo >/dev/null 2>&1; then
  if curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal --default-toolchain stable >/dev/null 2>&1; then
    record rustup-stable 0 "rustup installed (profile minimal, default stable)"
  else
    record rustup-stable 1 "rustup install failed"
  fi
else
  record rustup-stable 0 "cargo already present (install skipped)"
fi
# shellcheck disable=SC1091
[ -f "$HOME/.cargo/env" ] && . "$HOME/.cargo/env"
rustup component add rustfmt >/dev/null 2>&1 || true
ver RUSTC_VERSION "$(rustc --version 2>/dev/null || echo MISSING)"
ver CARGO_VERSION "$(cargo --version 2>/dev/null || echo MISSING)"
ver RUSTFMT_VERSION "$(cargo fmt --version 2>/dev/null || echo MISSING)"

# ---------- [3] Python venv ----------
log "== [3/15] Python 3.12 venv $VENV with repo .[graph,test] =="
if [ ! -x "$VENV/bin/python" ]; then
  python3.12 -m venv "$VENV"; rc=$?
  record venv-create $rc "python3.12 -m venv $VENV"
else
  record venv-create 0 "already present"
fi
if [ -x "$VENV/bin/python" ]; then
  "$VENV/bin/pip" install --upgrade pip setuptools wheel >/dev/null 2>&1; rc=$?
  record venv-pip-upgrade $rc "pip/setuptools/wheel upgrade"
  ver VENV_PYTHON "$("$VENV/bin/python" --version 2>&1)"
  # ERSIN5-CANONICAL-ROOT-DEPLOY: kein Editable-Install mehr (wuerde .egg-info in
  # den kanonischen Checkout schreiben und ihn dirty machen). Stattdessen Kopie von
  # pyproject.toml + src/ nach /srv/shadow/build/ersin5-vm2/py-pkg (Muster wie
  # VM1-Setup); der kanonische Repo-Checkout bleibt dadurch clean.
  PYBUILD_DIR="/srv/shadow/build/ersin5-vm2/py-pkg"
  rm -rf "$PYBUILD_DIR"
  mkdir -p "$PYBUILD_DIR"
  cp "$REPO/pyproject.toml" "$PYBUILD_DIR/pyproject.toml"
  cp -a "$REPO/src" "$PYBUILD_DIR/src"
  log "pip install pybuild-copy [graph,test] (non-editable; kanonischer Checkout bleibt clean; several minutes)"
  "$VENV/bin/pip" install "$PYBUILD_DIR[graph,test]"; rc=$?
  if [ $rc -eq 0 ]; then
    record venv-repo-extras 0 "pip install $PYBUILD_DIR[graph,test] ok (non-editable; repo stays clean)"
  else
    record venv-repo-extras 1 "pip install $PYBUILD_DIR[graph,test] FAILED (see $MAIN_LOG)"
  fi
else
  record venv-repo-extras 1 "venv python missing - extras not installed"
fi
# ---------- [3b] venv compat symlink (ERSIN5-CANONICAL-ROOT-DEPLOY) ----------
# $VENV ist der EINE kanonische Venv-Pfad; /srv/shadow/venvs/shadow bleibt NUR
# als Migrationssymlink erhalten und ist nie ein zweiter kanonischer Root.
# CodeRabbit-Finding 4 (2026-12-31): Legacy-Venv nur verschieben/symlinken, wenn
# das kanonische $VENV/bin/python ausfuehrbar UND nutzbar ist; sonst Legacy
# unveraendert lassen + ehrlicher Skip (recorded, kein Failure).
if [[ -x "$VENV/bin/python" ]] && "$VENV/bin/python" -c 'import sys; sys.exit(0)' >/dev/null 2>&1; then
  if [[ -L "$VENV_COMPAT_LINK" ]]; then
    if [[ "$(readlink "$VENV_COMPAT_LINK")" != "$VENV" ]]; then
      record venv-compat-symlink 1 "compat symlink $VENV_COMPAT_LINK points to $(readlink "$VENV_COMPAT_LINK"), expected $VENV"
    else
      record venv-compat-symlink 0 "compat symlink already correct: $VENV_COMPAT_LINK -> $VENV"
    fi
  elif [[ -d "$VENV_COMPAT_LINK" ]]; then
    legacy_backup="${SHADOW_ROOT}/backups/legacy-venvs-shadow-$(date -u +%Y%m%dT%H%M%SZ)"
    mkdir -p "$legacy_backup"
    mv "$VENV_COMPAT_LINK" "$legacy_backup/shadow" && ln -s "$VENV" "$VENV_COMPAT_LINK"; rc=$?
    record venv-compat-symlink $rc "legacy venv dir moved to $legacy_backup/shadow; compat symlink $VENV_COMPAT_LINK -> $VENV"
  elif [[ -e "$VENV_COMPAT_LINK" ]]; then
    record venv-compat-symlink 1 "unexpected file type at $VENV_COMPAT_LINK (neither symlink nor directory)"
  else
    mkdir -p "$(dirname "$VENV_COMPAT_LINK")"
    ln -s "$VENV" "$VENV_COMPAT_LINK"; rc=$?
    record venv-compat-symlink $rc "compat symlink created: $VENV_COMPAT_LINK -> $VENV"
  fi
else
  record venv-compat-symlink 0 "SKIP: canonical venv $VENV/bin/python not executable/usable yet; legacy venv $VENV_COMPAT_LINK left UNTOUCHED"
fi

# ---------- [4] import readbacks ----------
log "== [4/15] venv import readbacks =="
IMP_OUT="$("$VENV/bin/python" - <<'PYEOF'
import importlib.metadata as md
import pyarrow, numpy, scipy, duckdb, polars, tree_sitter, neo4j, z3, ladybug, pytest
mods = {
    "pyarrow": pyarrow.__version__,
    "ladybug": md.version("ladybug"),
    "numpy": numpy.__version__,
    "scipy": scipy.__version__,
    "duckdb": duckdb.__version__,
    "polars": polars.__version__,
    "tree_sitter": md.version("tree-sitter"),
    "neo4j": md.version("neo4j"),
    "z3": md.version("z3-solver"),
    "pytest": pytest.__version__,
}
print(" ".join(f"{k}=={v}" for k, v in mods.items()))
PYEOF
)"; rc=$?
record venv-imports $rc "pyarrow ladybug numpy scipy duckdb polars tree_sitter neo4j z3 pytest :: ${IMP_OUT:-IMPORT_FAILED}"
ver VENV_IMPORTS "${IMP_OUT:-IMPORT_FAILED}"

# ---------- [5] .NET 8 SDK ----------
log "== [5/15] .NET 8 SDK (official dotnet-install.sh) =="
if [ ! -x "$DOTNET_DIR/dotnet" ]; then
  if curl -fsSL --retry 3 https://dot.net/v1/dotnet-install.sh -o "$TMPD/dotnet-install.sh" && \
     bash "$TMPD/dotnet-install.sh" --channel 8.0 --install-dir "$DOTNET_DIR" >/dev/null 2>&1; then
    record dotnet-sdk8 0 "installed to $DOTNET_DIR"
  else
    record dotnet-sdk8 1 "dotnet-install.sh failed"
  fi
else
  record dotnet-sdk8 0 "already present"
fi
sudo ln -sf "$DOTNET_DIR/dotnet" /usr/local/bin/dotnet
export DOTNET_ROOT="$DOTNET_DIR"
ver DOTNET_VERSION "$(dotnet --version 2>/dev/null || echo MISSING)"
ver DOTNET_SDKS "$(dotnet --list-sdks 2>/dev/null | head -1 || echo MISSING)"

# ---------- [6] Boogie ----------
log "== [6/15] Boogie $BOOGIE_VERSION (official NuGet dotnet tool) for sui-prover =="
if ! command -v boogie >/dev/null 2>&1; then
  sudo mkdir -p /usr/local/boogie-tools && sudo chown "$(id -un)" /usr/local/boogie-tools
  if DOTNET_ROOT="$DOTNET_DIR" "$DOTNET_DIR/dotnet" tool install --tool-path /usr/local/boogie-tools Boogie --version "$BOOGIE_VERSION" >/dev/null 2>&1; then
    sudo ln -sf /usr/local/boogie-tools/boogie /usr/local/bin/boogie
    record boogie 0 "dotnet tool install Boogie --version $BOOGIE_VERSION (nuget.org) -> /usr/local/bin/boogie"
  else
    record boogie 1 "dotnet tool install Boogie --version $BOOGIE_VERSION failed"
  fi
else
  record boogie 0 "already present"
fi
ver BOOGIE_VERSION_CLI "$(boogie /version 2>/dev/null | head -1 || echo MISSING)"

# ---------- [7] Triple-SMT ----------
log "== [7/15] Triple-SMT: Z3 4.13.4 + cvc5 1.4.2 + Bitwuzla 0.11.1 =="
install_zip_bin() { # $1 step-name  $2 url  $3 binname
  local name="$1" url="$2" binname="$3" z d b
  z="$TMPD/${name}.zip"
  if curl -fsSL --retry 3 -o "$z" "$url"; then
    d="$TMPD/${name}-x"; mkdir -p "$d"; unzip -q -o "$z" -d "$d"
    b="$(find "$d" -type f -name "$binname" | head -1)"
    if [ -n "$b" ]; then
      sudo install -m 0755 "$b" "/usr/local/bin/$binname"
      record "$name" 0 "installed from $url (archive sha256 $(sha256sum "$z" | cut -c1-16))"
    else
      record "$name" 1 "binary $binname not found in archive $url"
    fi
  else
    record "$name" 1 "download failed: $url"
  fi
}
if z3 --version 2>/dev/null | grep -q "4.13.4"; then
  record z3-4.13.4 0 "already present at $(command -v z3)"
else
  install_zip_bin z3-4.13.4 "$Z3_URL" z3
fi
ver Z3_VERSION_CLI "$(z3 --version 2>/dev/null || echo MISSING)"
if command -v cvc5 >/dev/null 2>&1; then
  record cvc5-1.4.2 0 "already present"
else
  install_zip_bin cvc5-1.4.2 "$CVC5_URL" cvc5
fi
ver CVC5_VERSION_CLI "$(cvc5 --version 2>/dev/null | head -1 || echo MISSING)"
if command -v bitwuzla >/dev/null 2>&1; then
  record bitwuzla-0.11.1 0 "already present"
else
  install_zip_bin bitwuzla-0.11.1 "$BITWUZLA_URL" bitwuzla
fi
ver BITWUZLA_VERSION_CLI "$(bitwuzla --version 2>/dev/null | head -1 || echo MISSING)"
log "note: apt z3 (4.8.12, /usr/bin/z3) remains installed; /usr/local/bin/z3 (4.13.4) shadows it in PATH (both recorded)"

# ---------- [8] Sui CLI ----------
log "== [8/15] Sui CLI (official MystenLabs release $SUI_TAG) =="
if sui --version 2>/dev/null | grep -q "1.69.2"; then
  record sui-cli 0 "already present"
else
  if curl -fsSL --retry 3 -o "$TMPD/$SUI_ASSET" "$SUI_URL"; then
    mkdir -p "$TMPD/sui-x"; tar -xzf "$TMPD/$SUI_ASSET" -C "$TMPD/sui-x"
    SUBIN="$(find "$TMPD/sui-x" -type f -name sui | head -1)"
    if [ -n "$SUBIN" ]; then
      sudo install -m 0755 "$SUBIN" /usr/local/bin/sui
      record sui-cli 0 "installed $SUI_TAG (catalog pin 1.69.1 has NO mainnet asset - deviation documented)"
    else
      record sui-cli 1 "sui binary not found in archive"
    fi
  else
    record sui-cli 1 "download failed: $SUI_URL"
  fi
fi
ver SUI_VERSION "$(sui --version 2>/dev/null || echo MISSING)"

# ---------- [9] sui-prover ----------
log "== [9/15] sui-prover 1.5.3 (cargo, vendored staging source) =="
if command -v sui-prover >/dev/null 2>&1 || [ -x "$HOME/.cargo/bin/sui-prover" ]; then
  record sui-prover 0 "already present"
else
  (cd "$REPO/external_frameworks/sui-prover/crates/sui-prover" && cargo install --locked --path .); rc=$?
  if [ $rc -ne 0 ]; then
    log "sui-prover: --locked failed, honest fallback WITHOUT --locked (recorded)"
    (cd "$REPO/external_frameworks/sui-prover/crates/sui-prover" && cargo install --path .); rc=$?
  fi
  if [ $rc -eq 0 ]; then
    sudo ln -sf "$HOME/.cargo/bin/sui-prover" /usr/local/bin/sui-prover
    record sui-prover 0 "cargo install ok (locked preferred, fallback recorded if used)"
  else
    record sui-prover $rc "cargo install failed (see log)"
  fi
fi
ver SUI_PROVER_VERSION "$(sui-prover --version 2>/dev/null || echo MISSING)"

# ---------- [10] Revela ----------
log "== [10/15] Revela (official verichains release binary v1.0.0) =="
if command -v revela >/dev/null 2>&1; then
  record revela 0 "already present"
else
  if curl -fsSL --retry 3 -o "$TMPD/revela" "$REVELA_URL"; then
    sudo install -m 0755 "$TMPD/revela" /usr/local/bin/revela
    record revela 0 "release binary v1.0.0 installed (URL per scripts/install_frameworks.sh; catalog source-build pin 8332be6f/1.0.1-alpha documented as alternative; fallback NOT attempted - release binary is primary)"
  else
    record revela 1 "download failed: $REVELA_URL (catalog cargo-source fallback NOT attempted this run - documented)"
  fi
fi
REVELA_RB="$(revela --version 2>&1 | head -1)"
if [ -z "$REVELA_RB" ] || [ "$REVELA_RB" = "MISSING" ]; then REVELA_RB="$(revela --help 2>&1 | head -1)"; fi
ver REVELA_VERSION "$REVELA_RB"

# ---------- [11] Skry ----------
log "== [11/15] Skry (nowarp/skry @ $SKRY_PIN, recursive, isolated venv, no-LLM wrapper) =="
SKRY_DIR="$UPSTREAM/skry"
if [ ! -d "$SKRY_DIR/.git" ]; then
  git clone --quiet --recursive "$SKRY_URL" "$SKRY_DIR"; rc=$?
  record skry-clone $rc "git clone --recursive $SKRY_URL"
else
  record skry-clone 0 "checkout already present"
fi
if [ -d "$SKRY_DIR/.git" ]; then
  git -C "$SKRY_DIR" checkout --quiet "$SKRY_PIN" 2>/dev/null
  git -C "$SKRY_DIR" submodule update --init --recursive --quiet >/dev/null 2>&1
  ACT="$(git -C "$SKRY_DIR" rev-parse HEAD 2>/dev/null)"
  if [ "$ACT" = "$SKRY_PIN" ]; then
    record skry-pin 0 "HEAD=$ACT (pinned)"
  else
    record skry-pin 1 "HEAD=${ACT:-none} != $SKRY_PIN"
  fi
fi
if [ ! -x "$SKRY_VENV/bin/python" ]; then
  python3.12 -m venv "$SKRY_VENV"; rc=$?
  record skry-venv $rc "isolated venv $SKRY_VENV"
else
  record skry-venv 0 "already present"
fi
SKRY_REQ_RC=0; SKRY_REQ_NOTE="no requirements*.txt found in checkout"
shopt -s nullglob
REQS=("$SKRY_DIR"/requirements*.txt)
shopt -u nullglob
if [ "${#REQS[@]}" -gt 0 ]; then
  SKRY_REQ_NOTE="installed: ${REQS[*]}"
  for rf in "${REQS[@]}"; do
    "$SKRY_VENV/bin/pip" install -r "$rf" >/dev/null 2>&1 || { SKRY_REQ_RC=1; SKRY_REQ_NOTE="FAILED: $rf"; }
  done
fi
record skry-requirements $SKRY_REQ_RC "$SKRY_REQ_NOTE"
cat > "$TMPD/skry-wrapper" <<'WEOF'
#!/usr/bin/env bash
# PKG162-ERSIN5-VM2: skry entrypoint wrapper (nowarp/skry @ 382f9cf2, isolated venv,
# deterministic no-LLM mode per config/frameworks.json + scripts/ops/run_sui_prover_verified_specs.py).
export SKRY_NO_LLM=1
export SKRY_SKIP_LLM=1
export SKRY_LLM_MODE=skip
exec /srv/shadow/venvs/skry/bin/python /srv/shadow/upstream_frameworks/skry/src/main.py "$@"
WEOF
sudo install -m 0755 "$TMPD/skry-wrapper" /usr/local/bin/skry
SKRY_HELP="$(skry --help 2>&1 | head -2 | tr '\n' ' ')"
skry --help >/dev/null 2>&1; SKRY_RC=$?
record skry-wrapper $SKRY_RC "wrapper installed at /usr/local/bin/skry; probe rc=$SKRY_RC :: $SKRY_HELP"
ver SKRY_HELP "$SKRY_HELP (probe rc=$SKRY_RC)"

# ---------- [12] Knowdit/MoveScanner parser ----------
log "== [12/15] Knowdit/MoveScanner 1.1.3 Rust parser (vendored staging source) =="
KD="$REPO/external_frameworks/knowdit"
KPATCH="$REPO/patches/knowdit_smitkg.patch"
PSHA="$(sha256sum "$KPATCH" 2>/dev/null | cut -d' ' -f1)"
if grep -q 'ethnum = "1.5.3"' "$KD/Cargo.toml" 2>/dev/null; then
  record knowdit-patch-state 0 "vendored tree already patched (ethnum 1.5.3 present in Cargo.toml)"
else
  record knowdit-patch-state 1 "vendored tree NOT patched (ethnum 1.5.3 missing) - catalog recipe violated"
fi
if [ "$PSHA" = "$KNOWDIT_PATCH_SHA" ]; then
  record knowdit-patch-sha 0 "patches/knowdit_smitkg.patch sha256 matches catalog pin"
else
  record knowdit-patch-sha 1 "patch sha256 mismatch: ${PSHA:-none}"
fi
if command -v knowdit-parser >/dev/null 2>&1; then
  record knowdit-build 0 "already present"
else
  (cd "$KD" && cargo build --release); rc=$?
  KDBIN=""
  for cand in MoveScanner move-scanner movescanner knowdit-parser; do
    if [ -f "$KD/target/release/$cand" ]; then KDBIN="$KD/target/release/$cand"; break; fi
  done
  if [ $rc -eq 0 ] && [ -n "$KDBIN" ]; then
    sudo install -m 0755 "$KDBIN" /usr/local/bin/knowdit-parser
    record knowdit-build 0 "cargo build --release ok; $(basename "$KDBIN") installed as /usr/local/bin/knowdit-parser (catalog parser-binary name)"
  else
    record knowdit-build $rc "cargo build failed or binary not found (see log)"
  fi
fi
ver KNOWDIT_PARSER_HELP "$(knowdit-parser --help 2>&1 | head -2 | tr '\n' ' ')"

# ---------- [13] tree-sitter + py_compile ----------
log "== [13/15] tree-sitter binding + in-repo engine scripts py_compile =="
ver TREE_SITTER_VERSION "$("$VENV/bin/python" -c 'import tree_sitter, importlib.metadata as m; print(m.version("tree-sitter"))' 2>/dev/null || echo MISSING)"
PYSUM=0; PYNOTE=""
for f in scripts/knowdit_rex_ityfuzz_graph_engine.py scripts/revela_onchain_decompiler_bridge.py scripts/real_dual_solver_smt_racer.py scripts/ops/run_sui_prover_verified_specs.py scripts/ops/framework_dependency_matrix.py; do
  if "$VENV/bin/python" -m py_compile "$REPO/$f" >/dev/null 2>&1; then
    PYNOTE="$PYNOTE ok:$f"
  else
    PYNOTE="$PYNOTE FAIL:$f"; PYSUM=1
  fi
done
record py-compile-scripts $PYSUM "py_compile:${PYNOTE}"

# ---------- [14] PARALLAX prerequisites ----------
log "== [14/15] PARALLAX/sui-fork prerequisites readback (NO build, NO services) =="
log "prereq tools: protoc=$(protoc --version 2>/dev/null || echo MISSING) | clang=$(clang --version 2>/dev/null | head -1) | cmake=$(cmake --version 2>/dev/null | head -1) | pkg-config=$(pkg-config --version 2>/dev/null || echo MISSING)"
record parallax-prereqs 0 "build prerequisites present/readback; sui-fork-real deliberately NOT built (source unresolved per catalog; VM2 = ZERO ALL Movy)"

# ---------- [15] post checks + summary ----------
log "== [15/15] post-contract checks + readback JSON =="
if command -v movy >/dev/null 2>&1; then
  record contract-movy-absent 1 "movy FOUND on VM2 - violates ZERO ALL Movy (not installed by this setup)"
else
  record contract-movy-absent 0 "movy NOT installed (VM2 ZERO ALL Movy respected)"
fi
if command -v move-scanner >/dev/null 2>&1 || command -v movescanner >/dev/null 2>&1; then
  record contract-movescanner-blocked 1 "standalone move-scanner unexpectedly present"
else
  record contract-movescanner-blocked 0 "standalone MoveScanner stays uninstalled (catalog: unresolved_license_blocked, no guessed URL; 12-template capability in-repo via scripts/knowdit_rex_ityfuzz_graph_engine.py)"
fi

"$VENV/bin/python" - <<'PYEOF' > "$READBACK_JSON" 2>>"$MAIN_LOG"; rc=$?
import datetime
import json

BASE = "/srv/shadow/prod/runtime/setup-logs"


def load_kv(path):
    d = {}
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.rstrip("\n")
                if "=" in line:
                    k, v = line.split("=", 1)
                    d[k] = v
    except FileNotFoundError:
        pass
    return d


steps = []
try:
    with open(BASE + "/steps.tsv", encoding="utf-8") as fh:
        for line in fh:
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 3:
                steps.append({"step": parts[0], "rc": int(parts[1]), "note": "\t".join(parts[2:])})
except FileNotFoundError:
    pass

out = {
    "task_id": "PKG162-ERSIN5-VM2-FULL-FRAMEWORK-SETUP",
    "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "host": "shadow-vm2",
    "repo": "/srv/shadow/prod/repo",
    "role_contract": "azure_heavy_verifier = ZERO ALL Movy (movy NOT installed/built/run on VM2)",
    "versions": load_kv(BASE + "/versions.env"),
    "steps": steps,
    "explicit_non_goals": {
        "movy_installed": "NO (VM1-only Movy engine; VM2 role contract)",
        "move_scanner_standalone": "NO (config/frameworks.json: unresolved_license_blocked - no canonical repo, no guessed URL)",
        "parallax_sui_fork_build_or_services": "NO (prerequisites only; fork source unresolved per catalog)",
        "productive_units_started": "NO",
        "mainnet_transactions": "0",
        "db_graph_resets": "0",
        "credential_gateway_model_changes": "0",
    },
    "E1_E2_E3": {
        "E1": "local installs + real version/import readbacks (this JSON)",
        "E2": 0,
        "E3": 0,
        "full_loop_accepted": False,
    },
}
print(json.dumps(out, indent=2))
PYEOF
record readback-json $rc "written to $READBACK_JSON"

FAILED=0
while IFS=$'\t' read -r n r note; do
  [ -n "$n" ] || continue
  if [ "$r" != "0" ]; then FAILED=$((FAILED+1)); fi
done < "$STEPS_TSV"
log "DONE PKG162-ERSIN5-VM2-FULL-FRAMEWORK-SETUP failed_steps=$FAILED (details: $STEPS_TSV, $READBACK_JSON, $MAIN_LOG)"
if [ "$FAILED" -eq 0 ]; then exit 0; else exit 1; fi
