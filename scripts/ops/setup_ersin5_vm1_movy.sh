#!/usr/bin/env bash
# =============================================================================
# setup_ersin5_vm1_movy.sh - PKG162-ERSIN5-VM1-MOVY-SETUP
# Datum: 2026-12-29 | Agent: shadow-fw-movy (einziger Setup-Writer auf VM1)
# Ziel: shadow-vm1 (20.7.147.218 / 10.41.1.4), Subscription basar.ersin5
#       f0378b3f-2882-43e9-97ee-c07cd45d0ae6, RG rg-shadow-prod, Rollenvertrag
#       movy_only_primary (alle 10 Movy-Subcommands).
#
# Installiert/Dokumentiert:
#   1. apt-Basis (build-essential, libssl-dev, libclang-dev, clang, cmake,
#      graphviz [optionales dot fuer analysis-PDFs], python3.12 + venv + dev)
#   2. Rust stable via rustup (minimal profile)
#   3. Python-3.12-venv /srv/shadow/prod/venv (ERSIN5-CANONICAL-ROOT-DEPLOY
#      2026-12-31: EIN kanonischer Root /srv/shadow/prod) mit .[graph,test]
#      (gebaut aus einer Kopie von pyproject.toml + src/ unter
#      /srv/shadow/build/pkg162-ersin5/py-pkg, damit der kanonische
#      Repo-Checkout nicht durch Build-Artefakte veraendert wird;
#      /srv/shadow/venvs/shadow bleibt NUR Kompatibilitaets-Symlink)
#   4. Sui CLI mainnet-v1.85.2 (Move-v7-faehig, Katalog-Pin
#      schemas/framework_capabilities_catalog.json id sui-cli) nach
#      /usr/local/bin/sui
#   5. Movy v0.0.4 (external_frameworks/movy, Quellstand 56d5a0b3 + Overlay)
#      als Binary /usr/local/bin/movy mit allen 10 Subcommand-Readbacks
#      (sui: trace-tx, fuzz, fuzz-one, test, build-deploy, replay-seed,
#       static-analysis; analysis: type-graph, call-graph, export-repo-info)
#   6. Lokale Fork-Voraussetzungen: Git-Dependencies aus dem aktiven (A)-Block
#      der movy Cargo.toml (wtdcode/sui branch v1.65.2-fuzz, MystenLabs/
#      sui-rust-sdk @ aef7655b, MystenLabs/fastcrypto @ d2e2d13b) inkl.
#      Lock-Rev-Readback und in-tree movy-sui-stds.
#   7. Pyth/Hermes-Konfigurationspruefung OHNE Secretausgabe (nur
#      Variablennamen-/Praesenz-Booleans, Syntax + Erreichbarkeit ohne Auth).
#
# Native Pruefung (nur mit --native-check), exklusiver Cargo-Slot:
#   CARGO_INCREMENTAL=0 RUSTFLAGS='-C debuginfo=0' -j2 --locked
#   n01 cargo check --workspace                 (external_frameworks/movy)
#   n02 cargo test -p movy-fuzz --test pkg162_ring_resonance_pool
#   n03..n07 movy-fork-tests: smoke, test_mode, tracer_hooks,
#          build_isolation, misc
#   n08 cargo test -p movy-sui --test cheats_scenario_contract
#   n09 cargo test --workspace --lib
#   Je Run: log + .rc + Receipt (log_sha256) unter
#   /srv/shadow/runs/ersin5-vm1-movy-20261229/native/. KEIN Cache-Clean.
#
# Schutzregeln: nur VM1; keine anderen Frameworks; kein Produktivstart;
#   kein Commit/Push/Deploy; keine Mainnet-TX; keine DB-/Graph-Resets;
#   keine Secrets in Logs; fremde Dateien werden bewahrt (alle Writes nur in
#   eigene neue Pfade: /srv/shadow/{build,tools}, /srv/shadow/prod/{venv,runtime},
#   /usr/local/bin,
#   apt-Pakete, target/ Build-Artefakte im movy-Workspace);
#   F-27/F-28; E2=0/E3=0; full_loop_accepted=false.
#
# Usage:
#   bash scripts/ops/setup_ersin5_vm1_movy.sh                 # Setup+Readbacks
#   bash scripts/ops/setup_ersin5_vm1_movy.sh --native-check  # + native Pruefung
# Exit-Codes: 0 = alles gruen; 1 = Setup-Phase fehlgeschlagen;
#             4 = Setup ok, aber >=1 native Run rc!=0.
# Idempotent: abgeschlossene Phasen werden uebersprungen.
# =============================================================================
set -euo pipefail

# ERSIN5-CANONICAL-ROOT-DEPLOY 2026-12-31: EIN kanonischer Root SHADOW_ROOT.
SHADOW_ROOT="/srv/shadow/prod"
REPO="${SHADOW_ROOT}/repo"
MOVY_DIR="${REPO}/external_frameworks/movy"
VENV_DIR="${SHADOW_ROOT}/venv"
VENV_COMPAT_LINK="/srv/shadow/venvs/shadow"
PYBUILD_DIR="/srv/shadow/build/pkg162-ersin5/py-pkg"
SUI_TAG="mainnet-v1.85.2"
SUI_TOOLS_DIR="/srv/shadow/tools/sui"
# Kanonische Runtime-Receipts (historische PKG162-Receipts bleiben bewahrt unter
# /srv/shadow/runs/ersin5-vm1-movy-20261229).
RUN_ROOT="${SHADOW_ROOT}/runtime/ersin5-vm1-movy"
NATIVE_DIR="${RUN_ROOT}/native"
MOVY_BUILD_JOBS="${MOVY_BUILD_JOBS:-8}"
# Gemessen 2026-12-31 per E1 SSH-Readback (shadow-lead-dev) auf shadow-vm2:
# sha256sum /srv/shadow/prod/repo/external_frameworks/movy/Cargo.lock @ b872f582.
MOVY_CARGO_LOCK_SHA_EXPECTED="c6c4b9e08f8a83815d6650df82905bc624d1557acbb26f8f8a79c4e1e6f33a92"
SUI_ASSET_FALLBACK="https://github.com/MystenLabs/sui/releases/download/${SUI_TAG}/sui-${SUI_TAG}-ubuntu-x86_64.tgz"
RUN_NATIVE_CHECK=0
if [ "${1:-}" = "--native-check" ]; then RUN_NATIVE_CHECK=1; fi

log() { printf '[%s] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }
sha() { sha256sum "$1" | awk '{print $1}'; }
die() { log "FATAL: $*"; exit 1; }

# --- Phase 0: Preflight ------------------------------------------------------
log "PHASE 0 preflight"
[ "$(hostname)" = "shadow-vm1" ] || die "wrong host: $(hostname)"
[ "$(id -un)" = "azureuser" ] || die "wrong user: $(id -un)"
[[ -f "${REPO}/pyproject.toml" ]] || die "canonical repo missing: ${REPO}"
[ -f "${MOVY_DIR}/Cargo.toml" ] || die "movy workspace missing: ${MOVY_DIR}"
[ -f "${MOVY_DIR}/Cargo.lock" ] || die "movy Cargo.lock missing"
LOCK_SHA="$(sha "${MOVY_DIR}/Cargo.lock")"
log "movy Cargo.lock sha256=${LOCK_SHA}"
[ "${LOCK_SHA}" = "${MOVY_CARGO_LOCK_SHA_EXPECTED}" ] \
  || die "Cargo.lock mismatch: expected ${MOVY_CARGO_LOCK_SHA_EXPECTED}, got ${LOCK_SHA}"
AVAIL_GB="$(df -Bg --output=avail / | tail -1 | tr -dc '0-9')"
[ "${AVAIL_GB}" -ge 60 ] || die "low disk: only ${AVAIL_GB}G free"
sudo -n true || die "passwordless sudo required"
for d in /srv/shadow/build /srv/shadow/tools /srv/shadow/runs; do
  if [ ! -d "$d" ]; then
    sudo mkdir -p "$d"
    sudo chown azureuser:azureuser "$d"
  fi
done
mkdir -p "${RUN_ROOT}"
log "preflight ok (disk ${AVAIL_GB}G free; repo, movy workspace + lock verifiziert)"

# --- Phase 1: apt-Basispakete ------------------------------------------------
log "PHASE 1 apt base packages"
APT_PKGS=(build-essential pkg-config libssl-dev libclang-dev clang cmake graphviz git curl ca-certificates python3.12 python3.12-venv python3.12-dev zlib1g-dev)
need=()
for p in "${APT_PKGS[@]}"; do
  dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q 'ok installed' || need+=("$p")
done
if [ "${#need[@]}" -gt 0 ]; then
  log "apt install missing: ${need[*]}"
  sudo apt-get update -y
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "${need[@]}"
else
  log "SKIP apt (alle ${#APT_PKGS[@]} Pakete bereits vorhanden)"
fi
log "gcc:  $(gcc --version | head -1)"
log "clang: $(clang --version | head -1)"
log "cmake: $(cmake --version | head -1)"

# --- Phase 2: Rust stable ----------------------------------------------------
log "PHASE 2 rust stable"
if command -v cargo >/dev/null 2>&1; then
  log "SKIP rustup (cargo bereits vorhanden)"
else
  curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs \
    | sh -s -- -y --profile minimal --default-toolchain stable
fi
if [ -f "$HOME/.cargo/env" ]; then
  # shellcheck disable=SC1091
  . "$HOME/.cargo/env"
fi
command -v cargo >/dev/null 2>&1 || die "cargo nicht im PATH nach rustup-Phase"
log "rustc: $(rustc --version)"
log "cargo: $(cargo --version)"
log "rustup: $(rustup --version 2>/dev/null | head -1 || echo n/a)"

# --- Phase 3: Python-3.12-venv mit .[graph,test] -----------------------------
log "PHASE 3 python venv ${VENV_DIR} (kanonisch; ${VENV_COMPAT_LINK} nur Kompatibilitaets-Symlink)"
if [ -x "${VENV_DIR}/bin/python" ] \
   && "${VENV_DIR}/bin/pip" show sui-shadow-audit-workflow >/dev/null 2>&1; then
  log "SKIP venv (sui-shadow-audit-workflow bereits installiert)"
else
  python3.12 -m venv "${VENV_DIR}"
  "${VENV_DIR}/bin/pip" install --upgrade pip setuptools wheel
  rm -rf "${PYBUILD_DIR}"
  mkdir -p "${PYBUILD_DIR}"
  cp "${REPO}/pyproject.toml" "${PYBUILD_DIR}/pyproject.toml"
  cp -a "${REPO}/src" "${PYBUILD_DIR}/src"
  log "pip install ${PYBUILD_DIR}[graph,test]"
  "${VENV_DIR}/bin/pip" install "${PYBUILD_DIR}[graph,test]"
fi
log "venv python: $("${VENV_DIR}/bin/python" --version 2>&1)"
log "venv pip: $("${VENV_DIR}/bin/pip" --version)"
for pkg in sui-shadow-audit-workflow networkx pandas pyarrow neo4j z3-solver duckdb polars ladybug tree-sitter pytest fastapi mcp google-cloud-bigquery; do
  v="$("${VENV_DIR}/bin/pip" show "$pkg" 2>/dev/null | sed -n 's/^Version: //p' || true)"
  if [ -n "$v" ]; then log "PYVER ${pkg} ${v}"; else log "PYVER ${pkg} MISSING"; fi
done
if "${VENV_DIR}/bin/python" - <<'PYEOF'
import importlib
import sys
mods = [
    "sui_audit_workflow", "networkx", "pandas", "pyarrow", "neo4j", "z3",
    "duckdb", "polars", "ladybug", "tree_sitter", "pytest", "fastapi", "mcp",
    "google.cloud.bigquery",
]
missing = []
for m in mods:
    try:
        importlib.import_module(m)
    except Exception as exc:
        missing.append("%s:%s" % (m, type(exc).__name__))
if missing:
    print("IMPORT_MISSING " + ",".join(missing))
    sys.exit(1)
print("IMPORTS_OK %d" % len(mods))
PYEOF
then
  log "venv import readback ok"
else
  die "venv import readback fehlgeschlagen"
fi
if "${VENV_DIR}/bin/sui-audit-workflow" --help >/dev/null 2>&1; then
  log "sui-audit-workflow --help rc=0"
else
  die "sui-audit-workflow --help fehlgeschlagen"
fi

# --- Phase 3b: Kompatibilitaets-Symlink /srv/shadow/venvs/shadow ------------
# ERSIN5-CANONICAL-ROOT-DEPLOY: ${VENV_DIR} ist der EINE kanonische Venv-Pfad.
# /srv/shadow/venvs/shadow bleibt NUR als Migrationssymlink erhalten und ist
# nie ein zweiter kanonischer Root (verbindliche Owner-Regel 2026-12-31).
log "PHASE 3b venv compat symlink ${VENV_COMPAT_LINK} -> ${VENV_DIR}"
# CodeRabbit-Finding 4 (2026-12-31): Legacy-Venv nur verschieben/symlinken, wenn
# das kanonische ${VENV_DIR}/bin/python ausfuehrbar UND nutzbar ist; sonst
# Legacy unveraendert lassen + ehrlicher Skip (kein Gate-Abbruch).
if [[ -x "${VENV_DIR}/bin/python" ]] && "${VENV_DIR}/bin/python" -c 'import sys; sys.exit(0)' >/dev/null 2>&1; then
  if [[ -L "${VENV_COMPAT_LINK}" ]]; then
    cur_target="$(readlink "${VENV_COMPAT_LINK}")"
    if [[ "${cur_target}" != "${VENV_DIR}" ]]; then
      die "compat symlink ${VENV_COMPAT_LINK} zeigt auf ${cur_target}, erwartet ${VENV_DIR}"
    fi
    log "SKIP compat symlink (bereits korrekt)"
  elif [[ -d "${VENV_COMPAT_LINK}" ]]; then
    legacy_backup="${SHADOW_ROOT}/backups/legacy-venvs-shadow-$(date -u +%Y%m%dT%H%M%SZ)"
    mkdir -p "${legacy_backup}"
    mv "${VENV_COMPAT_LINK}" "${legacy_backup}/shadow"
    ln -s "${VENV_DIR}" "${VENV_COMPAT_LINK}"
    log "legacy venv-dir nach ${legacy_backup}/shadow verschoben; compat symlink gesetzt"
  elif [[ -e "${VENV_COMPAT_LINK}" ]]; then
    die "unerwarteter Dateityp: ${VENV_COMPAT_LINK} ist weder Symlink noch Verzeichnis"
  else
    mkdir -p "$(dirname "${VENV_COMPAT_LINK}")"
    ln -s "${VENV_DIR}" "${VENV_COMPAT_LINK}"
    log "compat symlink neu erstellt"
  fi
  [[ -L "${VENV_COMPAT_LINK}" && "$(readlink "${VENV_COMPAT_LINK}")" = "${VENV_DIR}" ]] \
    || die "compat symlink verification fehlgeschlagen (${VENV_COMPAT_LINK})"
else
  log "SKIP compat symlink (kanonischer Venv ${VENV_DIR}/bin/python noch nicht ausfuehrbar/nutzbar; Legacy-Venv ${VENV_COMPAT_LINK} bleibt unveraendert - ehrlicher Skip, kein Gate-Abbruch)"
fi

# --- Phase 4: Sui CLI mainnet-v1.85.2 ----------------------------------------
log "PHASE 4 sui cli ${SUI_TAG}"
if [ -x /usr/local/bin/sui ]; then
  log "SKIP sui (/usr/local/bin/sui bereits vorhanden)"
else
  mkdir -p "${SUI_TOOLS_DIR}"
  asset_url="$(curl -fsSL --max-time 30 \
    "https://api.github.com/repos/MystenLabs/sui/releases/tags/${SUI_TAG}" \
    | grep -oE '"browser_download_url": *"[^"]+ubuntu-x86_64\.tgz"' \
    | head -1 | grep -oE 'https[^"]+' || true)"
  if [ -z "${asset_url}" ]; then
    log "WARN github-api asset lookup leer, nutze kanonischen Fallback"
    asset_url="${SUI_ASSET_FALLBACK}"
  fi
  log "sui asset url: ${asset_url}"
  curl -fL --retry 3 --connect-timeout 15 \
    -o "${SUI_TOOLS_DIR}/sui-${SUI_TAG}.tgz" "${asset_url}"
  log "sui tarball sha256=$(sha "${SUI_TOOLS_DIR}/sui-${SUI_TAG}.tgz")"
  rm -rf "${SUI_TOOLS_DIR}/extract-${SUI_TAG}"
  mkdir -p "${SUI_TOOLS_DIR}/extract-${SUI_TAG}"
  tar -xzf "${SUI_TOOLS_DIR}/sui-${SUI_TAG}.tgz" -C "${SUI_TOOLS_DIR}/extract-${SUI_TAG}"
  sui_bin="$(find "${SUI_TOOLS_DIR}/extract-${SUI_TAG}" -type f -name sui | head -1)"
  [ -n "${sui_bin}" ] || die "sui-binary im Tarball nicht gefunden"
  sudo install -m 0755 "${sui_bin}" /usr/local/bin/sui
fi
log "sui: $(/usr/local/bin/sui --version 2>&1 | head -1)"
log "sui bin sha256=$(sha /usr/local/bin/sui)"
if /usr/local/bin/sui move --help >/dev/null 2>&1; then
  log "sui move --help rc=0"
else
  log "WARN sui move --help rc!=0"
fi

# --- Phase 5: Movy v0.0.4 bauen + installieren + Subcommand-Readbacks --------
log "PHASE 5 movy build + install (jobs=${MOVY_BUILD_JOBS}, dev, --locked)"
export CARGO_INCREMENTAL=0
export RUSTFLAGS='-C debuginfo=0'
cd "${MOVY_DIR}"
log "cargo build --locked -p movy: start"
cargo build --locked -j"${MOVY_BUILD_JOBS}" -p movy
log "cargo build rc=0"
sudo install -m 0755 "${MOVY_DIR}/target/debug/movy" /usr/local/bin/movy
log "movy bin sha256=$(sha /usr/local/bin/movy)"
log "movy: $(movy --version 2>&1 | head -1)"
SUBCMD_FAIL=0
subcheck() {
  local name="$1"
  shift
  if "$@" --help >/dev/null 2>&1; then
    log "SUBCMD_OK ${name}"
  else
    log "SUBCMD_FAIL ${name}"
    SUBCMD_FAIL=1
  fi
}
subcheck "movy sui trace-tx"              movy sui trace-tx
subcheck "movy sui fuzz"                  movy sui fuzz
subcheck "movy sui fuzz-one"              movy sui fuzz-one
subcheck "movy sui test"                  movy sui test
subcheck "movy sui build-deploy"          movy sui build-deploy
subcheck "movy sui replay-seed"           movy sui replay-seed
subcheck "movy sui static-analysis"       movy sui static-analysis
subcheck "movy analysis type-graph"       movy analysis type-graph
subcheck "movy analysis call-graph"       movy analysis call-graph
subcheck "movy analysis export-repo-info" movy analysis export-repo-info
[ "${SUBCMD_FAIL}" -eq 0 ] || die "movy subcommand readback fehlgeschlagen"
if movy sui test --help 2>&1 | grep -q -- '--object-mapping'; then
  log "movy sui test exponiert --object-mapping (<type>/0x<object_id>)"
else
  log "WARN --object-mapping nicht in movy sui test --help sichtbar"
fi

# --- Phase 6: Lokale Fork-Voraussetzungen ------------------------------------
log "PHASE 6 lokale Fork-Voraussetzungen (movy Cargo.toml Block A, git-deps)"
log "cargo git checkouts:"
ls -1 "$HOME/.cargo/git/checkouts" 2>/dev/null || log "WARN keine git checkouts"
log "cargo git cache groesse: $(du -sh "$HOME/.cargo/git" 2>/dev/null | awk '{print $1}' || echo n/a)"
log "gepinnte Fork-Revs aus Cargo.lock:"
grep -oE 'git\+https://github\.com/(wtdcode/sui|MystenLabs/sui-rust-sdk|MystenLabs/fastcrypto)[^"]*' \
  "${MOVY_DIR}/Cargo.lock" | sort -u | head -8 | while read -r line; do log "  ${line}"; done
if [ -d "${MOVY_DIR}/crates/movy-sui-stds/movy" ]; then
  log "in-tree movy-sui-stds/movy (lokale Move-dev-dep) vorhanden"
else
  die "movy-sui-stds/movy fehlt (in-tree Move-Std)"
fi
if [ -d "${MOVY_DIR}/move" ]; then
  log "in-tree move/-Verzeichnis vorhanden: $(ls "${MOVY_DIR}/move" | tr '\n' ' ')"
fi

# --- Phase 7: Pyth/Hermes-Konfigurationspruefung (ohne Secretausgabe) --------
log "PHASE 7 pyth/hermes config check (keine Secrets, nur Praesenz/Syntax)"
for name in PYTH_HERMES_URL PYTH_HERMES_API_KEY HERMES_API_KEY PYTH_API_KEY; do
  if [ -n "${!name:-}" ]; then log "ENV ${name}=SET (Wert nicht ausgegeben)"; else log "ENV ${name}=UNSET"; fi
done
for f in /srv/shadow/prod/shadow-env /etc/shadow-audit/shadow-env; do
  if [ -f "$f" ]; then
    log "SHADOW_ENV vorhanden: ${f} (nur Key-Namen)"
    for name in PYTH_HERMES_URL PYTH_HERMES_API_KEY HERMES_API_KEY PYTH_API_KEY; do
      if sudo grep -q "^${name}=" "$f" 2>/dev/null; then
        log "SHADOW_ENV ${f}: ${name} PRESENT"
      else
        log "SHADOW_ENV ${f}: ${name} ABSENT"
      fi
    done
  else
    log "SHADOW_ENV nicht vorhanden: ${f}"
  fi
done
HERMES_URL="${PYTH_HERMES_URL:-https://hermes.pyth.network}"
case "${HERMES_URL}" in
  http://*|https://*) log "hermes url syntax OK (Wert nicht ausgegeben)" ;;
  *) log "WARN hermes url syntax ungueltig" ;;
esac
hermes_code="$(curl -sI --max-time 8 -o /dev/null -w '%{http_code}' "${HERMES_URL}" || true)"
log "hermes Erreichbarkeit (HEAD /, ohne Auth, ohne API-Pfad): http_status=${hermes_code:-unreachable}"
[ -d /srv/shadow/prod/ipc ] && log "ipc-dir /srv/shadow/prod/ipc vorhanden" || log "WARN ipc-dir fehlt"
if [ -d /srv/shadow/prod/movy_runs ]; then
  log "movy_runs-dir vorhanden: $(ls /srv/shadow/prod/movy_runs | head -3 | tr '\n' ' ')"
else
  log "movy_runs-dir noch nicht vorhanden (frische VM: kein env.bin gestaged - ehrliche Grenze)"
fi
if "${VENV_DIR}/bin/python" "${REPO}/scripts/ops/pyth_hermes_vaa_refresher.py" --help >/dev/null 2>&1; then
  log "pyth_hermes_vaa_refresher.py --help rc=0 (venv-importfaehig)"
else
  log "WARN pyth_hermes_vaa_refresher.py --help rc!=0"
fi

# --- Phase 8: Native Pruefung im exklusiven Cargo-Slot -----------------------
if [ "${RUN_NATIVE_CHECK}" -eq 1 ]; then
  log "PHASE 8 native pruefung (exklusiver Cargo-Slot: CARGO_INCREMENTAL=0 RFLAGS='-C debuginfo=0' -j2 --locked)"
  mkdir -p "${NATIVE_DIR}/logs" "${NATIVE_DIR}/receipts"
  if pgrep -x cargo >/dev/null 2>&1; then
    die "cargo laeuft bereits - exklusiver Slot verletzt"
  fi
  exec 9>"${NATIVE_DIR}/cargo-slot.lock"
  flock -n 9 || die "cargo-slot-lock belegt"
  log "cargo slot acquired pid=$$ $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  cd "${MOVY_DIR}"
  export CARGO_INCREMENTAL=0
  export RUSTFLAGS='-C debuginfo=0'
  native_run() {
    local id="$1"
    shift
    local logf="${NATIVE_DIR}/logs/${id}.log"
    local t0 t1 rc lsha
    t0="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    set +e
    "$@" >"${logf}" 2>&1
    rc=$?
    set -e
    t1="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
    lsha="$(sha "${logf}")"
    printf '%s\n' "${rc}" > "${NATIVE_DIR}/logs/${id}.rc"
    printf '{"run_id":"%s","command":"%s","rc":%s,"started":"%s","ended":"%s","log_sha256":"%s"}\n' \
      "${id}" "$*" "${rc}" "${t0}" "${t1}" "${lsha}" > "${NATIVE_DIR}/receipts/${id}.json"
    log "NATIVE ${id} rc=${rc} log_sha256=${lsha} (${t0} -> ${t1})"
    return 0
  }
  native_run n01-cargo-check           cargo check --workspace --locked -j2
  native_run n02-movy-fuzz-pool        cargo test -p movy-fuzz --test pkg162_ring_resonance_pool --locked -j2
  native_run n03-fork-smoke            cargo test -p movy-fork-tests --test smoke --locked -j2
  native_run n04-fork-test-mode        cargo test -p movy-fork-tests --test test_mode --locked -j2
  native_run n05-fork-tracer-hooks     cargo test -p movy-fork-tests --test tracer_hooks --locked -j2
  native_run n06-fork-build-isolation  cargo test -p movy-fork-tests --test build_isolation --locked -j2
  native_run n07-fork-misc             cargo test -p movy-fork-tests --test misc --locked -j2
  native_run n08-movy-sui-cheats       cargo test -p movy-sui --test cheats_scenario_contract --locked -j2
  native_run n09-workspace-lib         cargo test --workspace --lib --locked -j2
  log "cargo slot released (script-exit) $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  fails=0
  for rcf in "${NATIVE_DIR}"/logs/*.rc; do
    [ -e "$rcf" ] || continue
    if [ "$(cat "$rcf")" -ne 0 ]; then fails=$((fails + 1)); fi
  done
  log "NATIVE_SUMMARY runs=9 failures=${fails}"
fi

# --- Gesamt-Summary ----------------------------------------------------------
log "================ SUMMARY ================"
log "host=$(hostname) user=$(id -un)"
log "repo=${REPO} (kanonischer Root; HEAD=$(git -C "${REPO}" rev-parse HEAD 2>/dev/null || echo NO_GIT_READBACK))"
log "rustc=$(rustc --version | awk '{print $2}') cargo=$(cargo --version | awk '{print $2}')"
log "venv_python=$("${VENV_DIR}/bin/python" --version 2>&1 | awk '{print $2}')"
log "sui=$(/usr/local/bin/sui --version 2>&1 | head -1)"
log "movy=$(movy --version 2>&1 | head -1)"
log "movy_bin_sha256=$(sha /usr/local/bin/movy)"
log "movy_cargo_lock_sha256=${LOCK_SHA}"
log "run_root=${RUN_ROOT}"
log "==========================================="
log "SETUP COMPLETE rc=0 (native failures siehe NATIVE_SUMMARY)"

if [ "${RUN_NATIVE_CHECK}" -eq 1 ] && [ "${fails:-0}" -gt 0 ]; then
  exit 4
fi
exit 0
