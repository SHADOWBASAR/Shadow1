#!/usr/bin/env bash
# =============================================================================
# deploy_ersin5_dual_vm.sh - ERSIN5-CANONICAL-ROOT-DEPLOY (2026-12-31)
# Kanonisches Dual-VM-Deploy fuer basar.ersin5 (VM1 movy_only_primary,
# VM2 azure_heavy_verifier / ZERO ALL Movy; Runbook §1).
#
# EIN kanonischer Root (Owner-Regel 2026-12-31, TASK_ID=ERSIN5-CANONICAL-ROOT-DEPLOY):
#   SHADOW_ROOT=/srv/shadow/prod
#   repo=${SHADOW_ROOT}/repo, venv=${SHADOW_ROOT}/venv,
#   memory=${SHADOW_ROOT}/data/memory, ipc=${SHADOW_ROOT}/ipc,
#   runtime=${SHADOW_ROOT}/runtime, backups=${SHADOW_ROOT}/backups,
#   tmp=${SHADOW_ROOT}/tmp.
#   /srv/shadow/venvs/shadow bleibt NUR Kompatibilitaets-Symlink auf
#   ${SHADOW_ROOT}/venv (Migration), nie ein zweiter kanonischer Root.
#
# Quelle: exakter Commit + 3-Remote-Auswahl (origin=GitHub SHADOWBASAR/Shadow1,
#   gitlab=shadow7780953/Shadow1, azure=basarersin5/shadow). Der Deploy stirbt
#   ab, wenn der gewaehlte Remote den exakten Commit nicht liefert.
# Gates (Runbook §6/§8): isoliertes Staging-Clone, bash -n, fokussierter
#   Python-Test (tests/test_ersin5_canonical_root_deploy.py) und Cargo-Gate
#   unter flock /srv/shadow/staging/.ersin5-cargo.lock mit
#   CARGO_INCREMENTAL=0, RUSTFLAGS='-C debuginfo=0', -j2.
# Rollen-Units (role-correct installation): SSOT config/environments.json
#   ersin5_canonical_root_deploy_2026_12_31.role_units.{vm1,vm2}.
#
# Sicherheitsmodell:
#   - DRY-RUN ist der Default: Plan + read-only Preflight, KEINE Mutation
#     (keine mkdirs, kein Lock-File, kein ls-remote-Schreiben).
#   - --apply  = Mutation: VM1+VM2-Readback-Gate (beide Prod-Heads E1 messen;
#                hartes Gate; ein ABSENTes prod-repo ist ein messbarer
#                Fresh-Clone-Zustand, KEIN Gate-Fehler) -> Backup VOR jeder
#                Aenderung (Units inkl. Enable-/Active-Zustaenden, Venv-
#                VOLLBACKUP tar.gz) -> Gates im Staging -> Repo-Promote Default
#                FRESH-CLONE-SWAP mit Dirty-Preserve (bestehender Checkout inkl.
#                fremder Dirty-Daten unveraendert ins Backup verschoben; KEIN
#                Cleanup/Reset jemals; Option SHADOW_DEPLOY_PROMOTE_MODE=
#                existing-clean verlangt clean) -> kanonischer Venv -> Compat-
#                Symlink -> Units install+enable (NICHT start) -> Alt-Units
#                ausserhalb des neuen role_units-Sets (deployter Stand +
#                shadow-pkg[0-9]*-Generation) stop+disable+rm -> Reader-
#                Readback (JSON).
#   - --start  = separater Schritt: systemctl start der Rollen-Units (Set
#     aus dem DEPLOYTEN Commit, nicht dem Caller-Checkout) mit strikter
#     Verifikation: Type=simple/andere -> is-active=active, sonst Exit != 0;
#     Type=oneshot -> systemctl show Result=success (inaktiv nach Erfolg ist
#     gueltig; NIE RemainAfterExit als Workaround); bereits aktive Units
#     werden als already-active(no-restart) gemeldet, NICHT als gestartet
#     (kein Restart/Handover ohne explizite Operator-Entscheidung).
#     Fuer shadow-movy-fork-9002.service: kontrollierter Handover des
#     nachgewiesenen Legacy-Forks (Identitaet via /proc: Binary/cmdline/UID/
#     Option-Wert-Paare Checkpoint/RPC; nur diese PID(en) einzeln per TERM;
#     kein kill -9, kein Swarm-Kill; Fremdprozess/blockierter Port/ss-
#     Messfehler => hart fehlschlagen); ein bereits systemd-manageder Fork
#     bleibt laufen (Listener-Verifikation statt TERM). Post-Start wird der
#     echte Loopback-Listener 127.0.0.1:9002 begrenzt gepollt; verlaesst die
#     Unit 'active', bricht das Warten sofort ab (CodeRabbit 2026-12-31).
#   - --rollback <backup-dir> = Restore der mutierten Flaechen aus dem Backup.
# Kein Swarm-Kill, keine Mainnet-TX, keine DB-/Graph-Resets, keine Secrets,
# keine Credential-/Gateway-/Model-Aenderungen; F-27/F-28; E2=0/E3=0;
# full_loop_accepted=false. Interface: caller -> output (Readback-JSON) ->
# reader -> naechste Entscheidung. Keine Stub-/Mock-Erfolge.
#
# Usage:
#   bash scripts/ops/deploy_ersin5_dual_vm.sh                                  # Dry-Run
#   bash scripts/ops/deploy_ersin5_dual_vm.sh --commit <sha> --remote gitlab   # Dry-Run
#   bash scripts/ops/deploy_ersin5_dual_vm.sh --apply                          # Migration
#   bash scripts/ops/deploy_ersin5_dual_vm.sh --start                          # Units starten
#   bash scripts/ops/deploy_ersin5_dual_vm.sh --rollback <backup-dir>
# Exit: 0 ok | 2 Usage-/Rollen-Fehler | 1 sonst (Details in Readback-JSON).
# =============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_SRC="${SCRIPT_DIR%/scripts/ops}"   # Repo, in dem dieses Skript liegt (Kandidat)

SHADOW_ROOT="${SHADOW_ROOT:-/srv/shadow/prod}"
REPO_ROOT="${SHADOW_ROOT}/repo"
VENV_ROOT="${SHADOW_ROOT}/venv"
MEMORY_ROOT="${SHADOW_ROOT}/data/memory"
IPC_ROOT="${SHADOW_ROOT}/ipc"
RUNTIME_ROOT="${SHADOW_ROOT}/runtime"
BACKUPS_ROOT="${SHADOW_ROOT}/backups"
TMP_ROOT="${SHADOW_ROOT}/tmp"
VENV_COMPAT_LINK="/srv/shadow/venvs/shadow"
# Unit-Ziel (Default kanonisch; SHADOW_DEPLOY_SYSTEMD_DIR ist NUR ein
# Testability-Override fuer die Fault-Injection-Tests, kein Gate-Parameter).
SYSTEMD_TARGET_DIR="${SHADOW_DEPLOY_SYSTEMD_DIR:-/etc/systemd/system}"
# CodeRabbit-Finding 6 (2026-12-31): dedizierter VM1-Movy-Fork + Handover-Vertrag
MOVY_FORK_UNIT="shadow-movy-fork-9002.service"
MOVY_FORK_BIN="/srv/shadow/tools/sui/extract-mainnet-v1.85.2/sui-fork"
MOVY_FORK_RPC="127.0.0.1:9002"
MOVY_FORK_CHECKPOINT="341905794"
MOVY_FORK_PORT_WAIT_SECS="${MOVY_FORK_PORT_WAIT_SECS:-30}"
# /proc-Root (Default echt; SHADOW_DEPLOY_PROC_ROOT ist NUR ein
# Testability-Override fuer die Fault-Injection-Tests, kein Gate-Parameter).
PROC_ROOT="${SHADOW_DEPLOY_PROC_ROOT:-/proc}"
# Externes kill-Binary (Default /usr/bin/kill; bewusst NICHT das bash-Builtin,
# damit der Aufruf deterministisch per PATH/Absolutpfad aufgeloest und fuer die
# Fault-Injection-Tests stubbar ist). SHADOW_DEPLOY_KILL_BIN ist NUR ein
# Testability-Override; im Betrieb gilt /usr/bin/kill. Ausschliesslich TERM;
# kein kill -9, kein Swarm-Kill (CodeRabbit-Finding 6, 2026-12-31).
KILL_BIN="${SHADOW_DEPLOY_KILL_BIN:-/usr/bin/kill}"
STAGING_ROOT="${STAGING_ROOT:-/srv/shadow/staging}"
CARGO_LOCK_FILE="${STAGING_ROOT}/.ersin5-cargo.lock"
PYBUILD_DIR="/srv/shadow/build/ersin5-deploy/py-pkg"
# CodeRabbit-R2 (2026-12-31): Default-Kandidat = HEAD des Repos, in dem dieses
# Skript liegt (umfasst per Definition das AKTUELLE Deploy-Skript + die
# fokussierten Tests; ein statischer Pin veraltete und enthielt Skript/Tests
# teils gar nicht). Fallback-Pin nur, falls REPO_SRC kein Git-Repo ist; der
# Pin MUSS einen Stand bezeichnen, der dieses Skript + Test enthaelt
# (tests/test_ersin5_canonical_root_deploy.py erzwingt das).
CANDIDATE_COMMIT_DEFAULT_PIN="ad1de7cad1e79cd825aa2c16e7bdd4df161ccc2b"
CANDIDATE_COMMIT="$(git -C "${REPO_SRC}" rev-parse HEAD 2>/dev/null || printf '%s' "${CANDIDATE_COMMIT_DEFAULT_PIN}")"
CARGO_JOBS="${CARGO_JOBS:-2}"

COMMIT="${CANDIDATE_COMMIT}"
REMOTE_NAME="origin"
ROLE="auto"
APPLY=0
START=0
ROLLBACK_DIR=""
# CodeRabbit-R2 (2026-12-31): Alt-/Stale-Unit-Verwaltung (Units der deployten
# Generation/Config duerfen bei geaendertem role_units-Set nicht bestehen
# bleiben; Restore-Basis ist der deployte Stand, nicht der Caller-Checkout).
STALE_UNIT_GLOB='shadow-pkg[0-9]*'
DEPLOYED_SNAPSHOT_UNITS=()
STALE_UNITS=()
STALE_UNITS_REMOVED=""

log() { printf '[%s] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }
die() { log "FATAL: $*"; log "hint: Readback-JSON der letzten Aktion sehen; kein Stub-Erfolg."; exit 1; }
usage_die() { printf 'Usage: %s [--commit <sha>] [--remote origin|gitlab|azure] [--role vm1|vm2] [--apply] [--start] [--rollback <dir>]\n' "$0" >&2; exit 2; }

while [ $# -gt 0 ]; do
  case "$1" in
    --commit) [ ${#:-0} -ge 2 ] || usage_die; COMMIT="$2"; shift 2 ;;
    --remote) [ ${#:-0} -ge 2 ] || usage_die; REMOTE_NAME="$2"; shift 2 ;;
    --role)   [ ${#:-0} -ge 2 ] || usage_die; ROLE="$2"; shift 2 ;;
    --apply)  APPLY=1; shift ;;
    --start)  START=1; shift ;;
    --rollback) [ ${#:-0} -ge 2 ] || usage_die; ROLLBACK_DIR="$2"; shift 2 ;;
    -h|--help) sed -n '2,60p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) usage_die ;;
  esac
done

remote_url() {
  case "$1" in
    origin) printf '%s' "${SHADOW_DEPLOY_REMOTE_URL:-https://github.com/SHADOWBASAR/Shadow1.git}" ;;
    gitlab) printf '%s' "https://gitlab.com/shadow7780953/Shadow1.git" ;;
    azure)  printf '%s' "https://dev.azure.com/basarersin5/shadow/_git/shadow" ;;
    *) die "unbekannter Remote '$1' (erlaubt: origin|gitlab|azure)" ;;
  esac
}
REMOTE_URL="$(remote_url "$REMOTE_NAME")"

require_tools() {
  local missing=() t
  for t in git python3 sha256sum flock systemctl find xargs awk ssh; do
    command -v "$t" >/dev/null 2>&1 || missing+=("$t")
  done
  if [ "${#missing[@]}" -gt 0 ]; then die "fehlende Werkzeuge: ${missing[*]}"; fi
}

detect_role() {
  if [ "$ROLE" = "vm1" ] || [ "$ROLE" = "vm2" ]; then printf '%s' "$ROLE"; return 0; fi
  case "$(hostname)" in
    shadow-vm1) printf 'vm1' ;;
    shadow-vm2) printf 'vm2' ;;
    *) return 1 ;;
  esac
}

# role_units aus dem SSOT (config/environments.json) lesen; $1 = repo-tree, $2 = Rolle
load_role_units() {
  python3 - "$1/config/environments.json" "$2" <<'PYEOF'
import json, sys
tree, role = sys.argv[1], sys.argv[2]
d = json.load(open(tree, encoding="utf-8"))
try:
    units = d["ersin5_canonical_root_deploy_2026_12_31"]["role_units"][role]
except KeyError as exc:
    print("SSOT-Key fehlt: %s" % exc, file=sys.stderr)
    sys.exit(1)
for u in units:
    print(u)
PYEOF
}

emit_readback() {  # $1 = Ausgabedatei ("-" = nur stdout)
  local rb_names
  rb_names="$(compgen -v | grep '^DEPLOY_RB_' || true)"
  if [ -n "$rb_names" ]; then
    # shellcheck disable=SC2086
    export $rb_names
  fi
  python3 - "$1" <<'PYEOF'
import datetime, json, os, sys
out = {}
for k, v in os.environ.items():
    if k.startswith("DEPLOY_RB_") and v != "":
        out[k[len("DEPLOY_RB_"):].lower()] = v
out.setdefault("generated_at_utc", datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z"))
out.setdefault("e2", "0")
out.setdefault("e3", "0")
out.setdefault("full_loop_accepted", "false")
out.setdefault("mainnet_transactions", "0")
out["task_id"] = "ERSIN5-CANONICAL-ROOT-DEPLOY"
text = json.dumps(out, indent=2, sort_keys=True)
target = sys.argv[1] if len(sys.argv) > 1 else "-"
if target and target != "-":
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(text + "\n")
print(text)
PYEOF
}

cross_vm_readback() {  # Apply-Gate: beide Prod-Heads E1 messen (lokal + Peer per Cross-Node-SSH)
  local peer_ip local_raw local_head peer_raw peer_head
  case "${ROLE}" in
    vm1) peer_ip="${SHADOW_CROSS_NODE_PEER:-10.40.1.4}" ;;
    vm2) peer_ip="${SHADOW_CROSS_NODE_PEER:-10.41.1.4}" ;;
    *)   peer_ip="${SHADOW_CROSS_NODE_PEER:-}" ;;
  esac
  # CodeRabbit-R2 (2026-12-31): (a) ein ABSENTes prod-repo (lokal wie Peer) ist
  # ein messbarer Fresh-Clone-Zustand (Erst-Deploy), KEIN Gate-Fehler;
  # (b) stderr wird mitgefasst (2>&1), damit unbekannte Remote-/Git-Fehler
  # begrenzt im Log SICHTBAR sind statt nur 'nicht messbar' (stdout-only
  # Capture verwirft die Fehlerursache).
  if [ -d "${REPO_ROOT}/.git" ]; then
    local_raw="$(git -C "${REPO_ROOT}" rev-parse HEAD 2>&1 || true)"
    local_head="$(printf '%s
' "${local_raw}" | grep -oE '^[0-9a-f]{40}$' | head -1 || true)"
    if [ -z "${local_head}" ]; then
      log "readback gate: lokaler prod-repo HEAD nicht messbar (${REPO_ROOT}); roh: $(printf '%s' "${local_raw}" | head -c 200)"
      return 1
    fi
  else
    local_head="ABSENT"
    log "readback gate: lokales prod-repo ABSENT (${REPO_ROOT}) -> Fresh-Clone geplant (messbarer Zustand, kein Gate-Fehler)"
  fi
  if [ -z "${peer_ip}" ]; then
    log "readback gate: keine Peer-IP (Rolle ${ROLE}, SHADOW_CROSS_NODE_PEER ungesetzt)"
    return 1
  fi
  peer_raw="$(ssh -i "${SHADOW_CROSS_NODE_SSH_KEY:-/home/azureuser/.ssh/shadow_cross_node_ed25519}" \
    -o BatchMode=yes -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new -o ConnectTimeout=15 \
    "azureuser@${peer_ip}" 'if [ -d /srv/shadow/prod/repo/.git ]; then git -C /srv/shadow/prod/repo rev-parse HEAD 2>&1; else printf ABSENT; fi' 2>&1 || true)"
  peer_head="$(printf '%s
' "${peer_raw}" | grep -oE '^[0-9a-f]{40}$' | head -1 || true)"
  if [ -z "${peer_head}" ] && printf '%s
' "${peer_raw}" | grep -qx 'ABSENT'; then
    peer_head="ABSENT"
  fi
  if [ -z "${peer_head}" ]; then
    log "readback gate: Peer-Readback (${peer_ip}) nicht messbar; roh: $(printf '%s' "${peer_raw}" | head -c 200)"
    return 1
  fi
  CROSS_VM_LOCAL_HEAD="${local_head}"
  CROSS_VM_PEER_HEAD="${peer_head}"
  CROSS_VM_PEER_IP="${peer_ip}"
  log "readback gate OK: local=${local_head:0:12} peer(${peer_ip})=${peer_head:0:12}"
  if [ "${local_head}" != "${peer_head}" ]; then
    log "WARN: Prod-Heads weichen ab (gestufter Rollout moeglich; Reader entscheidet)"
  fi
  return 0
}

port_9002_pids() {  # stdout: PIDs mit Listener auf :9002 (leer = Port frei NUR bei messbarem ss)
  local out
  # CodeRabbit (2026-12-31): ein ss-/sudo-Messfehler darf NIE als 'Port frei'
  # gewertet werden -> fail-closed: Messfehler liefert Exit != 0 und jeder
  # Aufrufer schlaegt hart fehl, statt einen ungeprueften Start zuzulassen.
  if ! out="$(sudo ss -ltnp 2>/dev/null)"; then
    return 1
  fi
  printf '%s\n' "${out}" | awk '$4 ~ /:9002$/ {print}' \
    | grep -oE 'pid=[0-9]+' | cut -d= -f2 | sort -u || true
  return 0
}

pid_identity_proven() {  # $1 = PID; wahr NUR fuer den exakt erwarteten Legacy-Fork
  local pid="$1" exe cmdline uid want_uid pair
  [ -d "${PROC_ROOT}/${pid}" ] || return 1
  exe="$(sudo readlink "${PROC_ROOT}/${pid}/exe" 2>/dev/null || true)"
  [ "${exe}" = "${MOVY_FORK_BIN}" ] || return 1
  cmdline=" $(sudo tr '\0' ' ' < "${PROC_ROOT}/${pid}/cmdline" 2>/dev/null || true) "
  # CodeRabbit (2026-12-31): Option/Wert-PAARE statt einzelner Token:
  # '--checkpoint' MUSS unmittelbar vom erwarteten Checkpoint gefolgt werden
  # (analog --network/--rpc-addr). Ein space-delimited Vorkommen des Wertes an
  # ANDERER Stelle der cmdline (z. B. als Wert einer anderen Option) ist KEIN
  # Identitaetsnachweis.
  for pair in " ${MOVY_FORK_BIN} " " start " " --network mainnet " " --checkpoint ${MOVY_FORK_CHECKPOINT} " " --rpc-addr ${MOVY_FORK_RPC} "; do
    case "${cmdline}" in
      *"${pair}"*) ;;
      *) return 1 ;;
    esac
  done
  want_uid="$(id -u azureuser 2>/dev/null || true)"
  [ -n "${want_uid}" ] || return 1
  uid="$(awk '/^Uid:/ {print $2; exit}' "${PROC_ROOT}/${pid}/status" 2>/dev/null || true)"
  [ "${uid}" = "${want_uid}" ] || return 1
  return 0
}

movy_fork_listener_ok() {  # wahr NUR bei messbarem ss UND echtem Loopback-Listener 127.0.0.1:9002
  local out
  # CodeRabbit (2026-12-31): ein ss-/sudo-Messfehler ist KEIN 'Listener fehlt'-
  # Befund mit Erfolgs-Semantik: fail-closed (Exit != 0), nie ein Erfolgs-Claim.
  if ! out="$(sudo ss -ltn 2>/dev/null)"; then
    return 1
  fi
  printf '%s\n' "${out}" | awk '$4 == "127.0.0.1:9002" {found=1} END {exit found?0:1}'
}

movy_fork_listener_wait() {  # begrenzt warten, bis 127.0.0.1:9002 lauscht; Unit verlaesst 'active' => SOFORT-Abbruch
  local waited=0 state
  # CodeRabbit (2026-12-31): Type=simple garantiert nach systemctl start KEINE
  # Bereitschaft (is-active belegt nur den geforkten Prozess). Der Loopback-
  # Listener wird daher begrenzt (MOVY_FORK_PORT_WAIT_SECS) gepollt; verlaesst
  # die Unit den active-Zustand (Crash/Failed), wird SOFORT abgebrochen statt
  # den vollen Timeout abzuwarten.
  while :; do
    state="$(systemctl is-active "${MOVY_FORK_UNIT}" 2>/dev/null || echo unknown)"
    if [ "${state}" != "active" ]; then
      log "movy-fork listener-wait: ${MOVY_FORK_UNIT} verliess 'active' (state=${state}) nach ${waited}s -> SOFORT-Abbruch statt Timeout"
      return 1
    fi
    if movy_fork_listener_ok; then
      log "movy-fork listener-wait: 127.0.0.1:9002 (Loopback) verfuegbar nach ${waited}s"
      return 0
    fi
    if [ "${waited}" -ge "${MOVY_FORK_PORT_WAIT_SECS}" ]; then
      break
    fi
    sleep 1
    waited=$((waited+1))
  done
  log "movy-fork listener-wait: 127.0.0.1:9002 nach ${MOVY_FORK_PORT_WAIT_SECS}s nicht verfuegbar (Unit weiterhin active)"
  return 1
}

legacy_fork_handover() {  # kontrollierter TERM-Handover; systemd-managed Fork bleibt laufen; Fremdprozess/Portblock/Messfehler => hart fehlschlagen
  local pids pid i unit_state
  # CodeRabbit (2026-12-31): bereits systemd-manageden Fork UNTERSCHEIDEN:
  # laeuft die Unit selbst bereits (is-active=active), gehoert der :9002-
  # Listener zum systemd-verwalteten Fork -> NICHT per TERM beenden (systemctl
  # start ist auf aktiven Units ein no-op); stattdessen Listener-Verifikation.
  unit_state="$(systemctl is-active "${MOVY_FORK_UNIT}" 2>/dev/null || echo unknown)"
  if [ "${unit_state}" = "active" ]; then
    log "movy-fork handover: ${MOVY_FORK_UNIT} bereits aktiv (systemd-managed) -> Fork laeuft WEITER (KEIN TERM); Listener-Verifikation statt TERM"
    if movy_fork_listener_wait; then
      return 0
    fi
    log "movy-fork handover: systemd-managed Fork: Listener 127.0.0.1:9002 nicht verifizierbar -> kein TERM; hart fehlschlagen"
    return 1
  fi
  if ! pids="$(port_9002_pids)"; then
    log "movy-fork handover: ss-Messung auf :9002 fehlgeschlagen -> fail-closed (Messfehler wird NIE als 'Port frei' gewertet)"
    return 1
  fi
  if [ -z "${pids}" ]; then
    log "movy-fork handover: kein Listener auf :9002 (Port frei, kein Legacy-Prozess)"
    return 0
  fi
  # Pass 1: JEDE PID auf :9002 nachweisen (all-or-nothing; keine andere PID wird je beendet)
  for pid in ${pids}; do
    if ! pid_identity_proven "${pid}"; then
      log "movy-fork handover: PID ${pid} auf :9002 entspricht NICHT dem nachgewiesenen Legacy-Fork (Binary/cmdline/UID/Checkpoint/RPC) -> wird NICHT beendet"
      return 1
    fi
  done
  # Pass 2: nur die nachgewiesenen alten sui-fork-PIDs kontrolliert per TERM beenden
  for pid in ${pids}; do
    log "movy-fork handover: nachgewiesener Legacy-Fork PID ${pid} -> TERM (kontrolliert; kein kill -9; kein Swarm-Kill)"
    "${KILL_BIN}" -TERM "${pid}" || return 1
  done
  for i in $(seq 1 "${MOVY_FORK_PORT_WAIT_SECS}"); do
    if ! pids="$(port_9002_pids)"; then
      log "movy-fork handover: ss-Messung auf :9002 nach TERM fehlgeschlagen -> fail-closed (Messfehler wird NIE als 'Port frei' gewertet)"
      return 1
    fi
    if [ -z "${pids}" ]; then
      log "movy-fork handover: Port :9002 frei nach ${i}s"
      return 0
    fi
    sleep 1
  done
  log "movy-fork handover: Port :9002 nach ${MOVY_FORK_PORT_WAIT_SECS}s weiterhin belegt -> hart fehlschlagen"
  return 1
}

start_unit_verified() {  # $1 = Unit; Exit != 0 bei Start-Fehler ODER nicht verifiziertem Zustand
  local u="$1" state pre_state utype result
  pre_state="$(systemctl is-active "${u}" 2>/dev/null || true)"
  if ! sudo systemctl start "${u}" 2>/dev/null; then
    log "START FAILED: ${u}"
    return 1
  fi
  # CodeRabbit-R2 (2026-12-31): bereits-AKTIVE Units werden durch systemctl
  # start NICHT angefasst (no-op): sie laufen moeglicherweise noch ALTEN Code
  # und duerfen NICHT als "erfolgreich gestartet" gemeldet werden -> expliziter
  # already-active-Marker; Restart/Handover ist eine Operator-Entscheidung.
  if [ "${pre_state}" = "active" ]; then
    START_RESULTS="${START_RESULTS}${u}:already-active(no-restart) "
    log "START ${u} -> BEREITS AKTIV (systemctl start = no-op): KEIN Restart/Handover ausgefuehrt; laeuft evtl. noch ALTEN Code (explizite Operator-Entscheidung noetig)"
    return 0
  fi
  # Timer besitzen keine Service-Eigenschaft Type. Nach dem Start ist ihr
  # gueltiger Erfolgszustand active(waiting); ein fehlendes Type-Feld ist
  # deshalb weder ein Messfehler noch ein Grund fuer fail-closed.
  if [[ "${u}" == *.timer ]]; then
    state="$(systemctl is-active "${u}" 2>/dev/null || echo unknown)"
    if [ "${state}" != "active" ]; then
      log "START FAILED (timer): ${u} -> state=${state} (active(waiting) erforderlich)"
      return 1
    fi
    START_RESULTS="${START_RESULTS}${u}:timer-active "
    log "START ${u} -> timer active(waiting)"
    return 0
  fi
  # CodeRabbit-R2 (2026-12-31): Type=oneshot-Units enden nach Erfolg INAKTIV;
  # Verifikation via systemctl show Result=success (NIE RemainAfterExit als
  # Workaround). Type=simple/andere bleiben strikt is-active=active.
  utype="$(systemctl show "${u}" -p Type 2>/dev/null | cut -d= -f2 || true)"
  if [ -z "${utype}" ]; then
    log "START FAILED (messbar): ${u} -> systemctl show -p Type nicht messbar (fail-closed)"
    return 1
  fi
  if [ "${utype}" = "oneshot" ]; then
    result="$(systemctl show "${u}" -p Result 2>/dev/null | cut -d= -f2 || true)"
    if [ "${result}" = "success" ]; then
      state="$(systemctl is-active "${u}" 2>/dev/null || echo unknown)"
      START_RESULTS="${START_RESULTS}${u}:oneshot-success(state=${state}) "
      log "START ${u} -> Type=oneshot Result=success (state=${state}; inaktiv nach Erfolg ist gueltig; KEIN RemainAfterExit-Workaround)"
      return 0
    fi
    log "START FAILED (oneshot): ${u} -> Result=${result:-unbekannt} (Exit 0 nur bei Result=success)"
    return 1
  fi
  state="$(systemctl is-active "${u}" 2>/dev/null || echo unknown)"
  if [ "${state}" != "active" ]; then
    log "START FAILED (inactive): ${u} -> state=${state} (Exit 0 bei inaktiver Unit ist verboten)"
    return 1
  fi
  START_RESULTS="${START_RESULTS}${u}:${state} "
  log "START ${u} -> ${state}"
  return 0
}

start_readback_note() {  # ehrlicher Readback-Note: 9002-Claim NUR nach echter Listener-Verifikation
  # CodeRabbit (2026-12-31): der Readback-Note darf 127.0.0.1:9002 als
  # verifiziert ausweisen NUR, wenn der Listener-Poll tatsaechlich erfolgreich
  # war (MOVY_FORK_LISTENER_VERIFIED=1). Ohne movy-fork-Unit in den role_units
  # der Rolle wird KEIN 9002-Claim gestellt.
  # CodeRabbit-R2 (2026-12-31): bereits-aktive Units werden als
  # already-active(no-restart) gemeldet (NICHT als gestartet; kein
  # Restart/Handover ohne Operator-Entscheidung); Type=oneshot-Units werden
  # via systemctl show Result=success verifiziert (inaktiv nach Erfolg ist
  # gueltig; kein RemainAfterExit-Workaround).
  if [ "${MOVY_FORK_LISTENER_VERIFIED:-0}" = "1" ]; then
    printf '%s' "systemctl start is no-op on already-active units (reported as already-active(no-restart), never as started; no restart semantics); simple units verified is-active=active; Type=oneshot units verified via systemctl show Result=success (inactive after success is valid; no RemainAfterExit); movy-fork loopback listener 127.0.0.1:9002 verified (bounded poll)"
  else
    printf '%s' "systemctl start is no-op on already-active units (reported as already-active(no-restart), never as started; no restart semantics); simple units verified is-active=active; Type=oneshot units verified via systemctl show Result=success (inactive after success is valid; no RemainAfterExit); movy-fork unit not in role_units of this role (no 127.0.0.1:9002 listener claim)"
  fi
}

manifest_tree() {  # $1 = root, $2 = outfile (find+sha256, nur Lesen)
  if [ -d "$1" ]; then
    (cd "$1" && find . -type f -print0 | sort -z | xargs -0 sha256sum) > "$2" 2>/dev/null || true
  else
    printf 'ABSENT %s\n' "$1" > "$2"
  fi
}

backup_current_state() {  # VOLLSTAENDIGES Backup aller mutierten Flaechen VOR Mutation
  BACKUP_DIR="${BACKUPS_ROOT}/pre-deploy-${TS}"
  mkdir -p "${BACKUP_DIR}/units" "${BACKUP_DIR}/config" "${BACKUP_DIR}/venv" "${BACKUP_DIR}/manifests"
  if [ -d "${REPO_ROOT}/.git" ]; then
    git -C "${REPO_ROOT}" rev-parse HEAD > "${BACKUP_DIR}/repo-head.txt" 2>&1 || true
    git -C "${REPO_ROOT}" status --porcelain > "${BACKUP_DIR}/repo-status.txt" 2>&1 || true
  else
    printf 'ABSENT\n' > "${BACKUP_DIR}/repo-head.txt"
  fi
  local u state active m managed=" "
  # CodeRabbit-R2 (2026-12-31): Backup-Set = role_units (Kandidat) UNION
  # Alt-Unit-Snapshot (deployter Stand + shadow-pkg[0-9]*-Generation): auch
  # Units, die dieser Deploy spater ENTFERNT, erhalten einen exakten
  # Pre-Deploy-Zustand (Datei+Enable+Active) fuer den Rollback.
  for m in ${ROLE_UNITS[@]:-}; do
    case "${managed}" in *" ${m} "*) ;; *) managed="${managed}${m} " ;; esac
  done
  for m in ${DEPLOYED_SNAPSHOT_UNITS[@]:-}; do
    case "${managed}" in *" ${m} "*) ;; *) managed="${managed}${m} " ;; esac
  done
  : > "${BACKUP_DIR}/units/enable-states.tsv"
  for u in ${managed}; do
    if sudo test -f "${SYSTEMD_TARGET_DIR}/${u}"; then
      sudo cat "${SYSTEMD_TARGET_DIR}/${u}" > "${BACKUP_DIR}/units/${u}"
    fi
    # CodeRabbit-Finding 3 (2026-12-31): Enable-Zustand JEDER Unit vor apply
    # erfassen, damit der Rollback ihn exakt restaurieren kann; zusaetzlich
    # (CodeRabbit-R2) den Active-Zustand als E1-Nachweis: der Rollback
    # restartet zuvor AKTIVE Units (Restore des Laufzustands).
    state="$(systemctl is-enabled "${u}" 2>/dev/null || echo absent)"
    active="$(systemctl is-active "${u}" 2>&1 || true)"
    printf '%s\t%s\t%s\n' "${u}" "${state}" "${active}" >> "${BACKUP_DIR}/units/enable-states.tsv"
  done
  if [ -f "${REPO_ROOT}/config/environments.json" ]; then
    cp "${REPO_ROOT}/config/environments.json" "${BACKUP_DIR}/config/environments.json"
  fi
  if [ -f "${REPO_ROOT}/config/azure-targets.json" ]; then
    cp "${REPO_ROOT}/config/azure-targets.json" "${BACKUP_DIR}/config/azure-targets.json"
  fi
  # CodeRabbit-Finding 2 (2026-12-31): bereits vorhandene kanonische Venv VOR
  # pip VOLLSTAENDIG sichern (tar.gz; pip freeze allein reicht nicht); zusaetzlich
  # das Legacy-Venv, falls es noch als echtes Verzeichnis existiert.
  if [ -x "${VENV_ROOT}/bin/python" ]; then
    tar -czf "${BACKUP_DIR}/venv/canonical-venv.tar.gz" -C "${SHADOW_ROOT}" venv \
      || die "venv-VOLLBACKUP fehlgeschlagen (tar ${VENV_ROOT})"
    "${VENV_ROOT}/bin/pip" freeze > "${BACKUP_DIR}/venv/pip-freeze.txt" 2>&1 || true
  elif [ -d "${VENV_COMPAT_LINK}" ] && [ ! -L "${VENV_COMPAT_LINK}" ] && [ -x "${VENV_COMPAT_LINK}/bin/python" ]; then
    tar -czf "${BACKUP_DIR}/venv/compat-venv.tar.gz" -C "$(dirname "${VENV_COMPAT_LINK}")" shadow \
      || die "legacy-venv-VOLLBACKUP fehlgeschlagen (tar ${VENV_COMPAT_LINK})"
    "${VENV_COMPAT_LINK}/bin/pip" freeze > "${BACKUP_DIR}/venv/pip-freeze.txt" 2>&1 || true
  else
    printf 'ABSENT\n' > "${BACKUP_DIR}/venv/pip-freeze.txt"
  fi
  if [ -L "${VENV_COMPAT_LINK}" ]; then
    printf 'symlink:%s\n' "$(readlink "${VENV_COMPAT_LINK}")" > "${BACKUP_DIR}/venv/compat-link-before.txt"
  elif [ -d "${VENV_COMPAT_LINK}" ]; then
    printf 'dir\n' > "${BACKUP_DIR}/venv/compat-link-before.txt"
  else
    printf 'absent\n' > "${BACKUP_DIR}/venv/compat-link-before.txt"
  fi
  manifest_tree "${MEMORY_ROOT}" "${BACKUP_DIR}/manifests/memory.sha256"
  manifest_tree "${IPC_ROOT}" "${BACKUP_DIR}/manifests/ipc.sha256"
  manifest_tree "${RUNTIME_ROOT}" "${BACKUP_DIR}/manifests/runtime.sha256"
  manifest_tree "${TMP_ROOT}" "${BACKUP_DIR}/manifests/tmp.sha256"
  python3 - "${BACKUP_DIR}" <<'PYEOF'
import hashlib, json, os, sys
b = sys.argv[1]
files = {}
for root, _dirs, names in os.walk(b):
    for n in names:
        p = os.path.join(root, n)
        rel = os.path.relpath(p, b)
        if rel == "MANIFEST.json":
            continue
        with open(p, "rb") as fh:
            files[rel] = hashlib.sha256(fh.read()).hexdigest()
json.dump({"backup_dir": b, "files_sha256": files}, open(os.path.join(b, "MANIFEST.json"), "w", encoding="utf-8"), indent=2, sort_keys=True)
PYEOF
  log "backup komplett: ${BACKUP_DIR} (units/config/venv/manifeste + MANIFEST.json)"
}

attempt_rollback() {  # best-effort Restore der durch diesen Deploy mutierten Flaechen
  log "ROLLBACK aus ${BACKUP_DIR:-?} (best effort)"
  local u rc=0 units_src=""
  # CodeRabbit-R2 (2026-12-31): Unit-Restore-Set aus dem BACKUP
  # (enable-states.tsv = deployter Stand zum Backup-Zeitpunkt), NICHT aus dem
  # Caller-Checkout (der zwischenzeitlich driften kann); Fallback ROLE_UNITS
  # nur bei unvollstaendigem Backup.
  if [ -n "${BACKUP_DIR:-}" ] && [ -f "${BACKUP_DIR}/units/enable-states.tsv" ]; then
    units_src="$(awk -F'\t' '$1 != "" {print $1}' "${BACKUP_DIR}/units/enable-states.tsv" 2>/dev/null || true)"
  fi
  if [ -z "${units_src}" ]; then
    units_src="${ROLE_UNITS[*]:-}"
  fi
  if [ -n "${BACKUP_DIR:-}" ] && [ -d "${BACKUP_DIR}/units" ] && [ -n "${units_src}" ]; then
    local before active_before
    for u in ${units_src}; do
      if [ -f "${BACKUP_DIR}/units/${u}" ]; then
        sudo install -m 0644 "${BACKUP_DIR}/units/${u}" "${SYSTEMD_TARGET_DIR}/${u}" || rc=1
        # CodeRabbit-Finding 3 (2026-12-31): Enable-Zustand EXAKT restaurieren
        # (before-state aus enable-states.tsv; nicht pauschal enable).
        before="$(awk -F'\t' -v unit="${u}" '$1==unit {print $2; exit}' "${BACKUP_DIR}/units/enable-states.tsv" 2>/dev/null || true)"
        case "${before:-unknown}" in
          enabled)  sudo systemctl enable  "${u}" >/dev/null 2>&1 || rc=1 ;;
          disabled) sudo systemctl disable "${u}" >/dev/null 2>&1 || rc=1 ;;
          *) : ;;  # static/indirect/absent/unknown: Datei restauriert, Enable unveraendert
        esac
      else
        # CodeRabbit-R2 (2026-12-31): neu durch DIESEN Deploy eingefuehrte
        # Units (kein Pre-Deploy-Zustand im Backup) werden GESTOPPT (nicht nur
        # disabled), deaktiviert und entfernt. Kein destruktives DB-/Graph-
        # Vorgehen: keine Datenflaeche wird angeruehrt (stop/disable/rm nur auf
        # die Unit-Datei selbst).
        sudo systemctl stop "${u}" >/dev/null 2>&1 || rc=1
        sudo systemctl disable "${u}" >/dev/null 2>&1 || true
        sudo rm -f "${SYSTEMD_TARGET_DIR}/${u}" || rc=1
      fi
    done
    sudo systemctl daemon-reload || rc=1
    # Pass 2 (NACH daemon-reload): zuvor AKTIVE Units wieder starten (Restore
    # des Laufzustands; zuvor inaktive Units bleiben inaktiv; startfehler
    # werden ehrlich als rc=1 gemeldet, nie als Erfolg).
    for u in ${units_src}; do
      if [ -f "${BACKUP_DIR}/units/${u}" ]; then
        active_before="$(awk -F'\t' -v unit="${u}" '$1==unit {print $3; exit}' "${BACKUP_DIR}/units/enable-states.tsv" 2>/dev/null || true)"
        if [ "${active_before:-}" = "active" ]; then
          sudo systemctl start "${u}" || { log "ROLLBACK: zuvor aktive Unit ${u} nicht wieder startbar"; rc=1; }
        fi
      fi
    done
  fi
  if [ "${MUTATED_REPO:-0}" = "1" ]; then
    if [ -d "${BACKUP_DIR}/repo-preserved-dirty" ]; then
      # Fresh-Clone-Swap-Rollback: unser frischer Checkout wird entfernt,
      # der bewahrte (ggf. fremd-dirty) Original-Checkout kommt zurueck.
      rm -rf "${REPO_ROOT}"
      mv "${BACKUP_DIR}/repo-preserved-dirty" "${REPO_ROOT}" || rc=1
    elif [ -s "${BACKUP_DIR}/repo-head.txt" ] \
       && head -1 "${BACKUP_DIR}/repo-head.txt" | grep -qE '^[0-9a-f]{40}$'; then
      git -C "${REPO_ROOT}" checkout --detach "$(head -1 "${BACKUP_DIR}/repo-head.txt")" || rc=1
    else
      rm -rf "${REPO_ROOT}" || rc=1   # Repo entstand erst durch diesen Deploy
    fi
  fi
  if [ "${MUTATED_COMPAT:-0}" = "1" ] && [ -f "${BACKUP_DIR}/venv/compat-link-before.txt" ]; then
    local before
    before="$(head -1 "${BACKUP_DIR}/venv/compat-link-before.txt")"
    case "$before" in
      dir)
        rm -f "${VENV_COMPAT_LINK}" || rc=1
        if [ -d "${BACKUP_DIR}/legacy-venvs-shadow/shadow" ]; then
          mv "${BACKUP_DIR}/legacy-venvs-shadow/shadow" "${VENV_COMPAT_LINK}" || rc=1
        elif [ -f "${BACKUP_DIR}/venv/compat-venv.tar.gz" ]; then
          # Finding 2: vollstaendige Restaurierung aus dem VOLLBACKUP-Tarball
          tar -xzf "${BACKUP_DIR}/venv/compat-venv.tar.gz" -C "$(dirname "${VENV_COMPAT_LINK}")" || rc=1
        else
          rc=1
        fi
        ;;
      symlink:*)
        rm -f "${VENV_COMPAT_LINK}"
        ln -s "${before#symlink:}" "${VENV_COMPAT_LINK}" || rc=1
        ;;
      absent) rm -f "${VENV_COMPAT_LINK}" || rc=1 ;;
    esac
  fi
  # CodeRabbit-Finding 2 (2026-12-31): Venv im Rollback VOLLSTAENDIG aus dem
  # Tarball restaurieren (beide Rollback-Pfade laufen hier zusammen), nicht
  # loeschen; nur deploy-erzeugte Venvs (ohne Tarball) werden entfernt.
  if [ -f "${BACKUP_DIR}/venv/canonical-venv.tar.gz" ]; then
    rm -rf "${VENV_ROOT}" || rc=1
    tar -xzf "${BACKUP_DIR}/venv/canonical-venv.tar.gz" -C "${SHADOW_ROOT}" || rc=1
  elif [ "${MUTATED_VENV:-0}" = "1" ] && [ -d "${VENV_ROOT}" ]; then
    # CodeRabbit-R2 (2026-12-31): auch PARTIELLE deploy-erzeugte Venvs
    # (fehlgeschlagene Erzeugung, ggf. ohne bin/python) restlos entfernen.
    rm -rf "${VENV_ROOT}" || rc=1
  fi
  ROLLBACK_RC="$rc"
}

run_gates() {  # isoliertes Staging; stirbt bei jedem Gate-Fehler (kein Stub-Erfolg)
  mkdir -p "${STAGING_ROOT}"
  touch "${CARGO_LOCK_FILE}"
  GATE_DIR="${STAGING_ROOT}/deploy-gate-${TS}"
  log "GATE clone $REMOTE_URL -> ${GATE_DIR}"
  git clone --quiet "${REMOTE_URL}" "${GATE_DIR}"
  git -C "${GATE_DIR}" checkout --quiet --detach "${COMMIT}"
  local head
  head="$(git -C "${GATE_DIR}" rev-parse HEAD)"
  [ "$head" = "$COMMIT" ] || die "Remote '$REMOTE_NAME' lieferte nicht den exakten Commit ${COMMIT} (HEAD=$head)"
  git -C "${GATE_DIR}" status --porcelain | head -3
  # Gate 1: bash -n Syntax-Gate fuer alle Ops-Skripte
  local s
  for s in setup_ersin5_vm1_movy.sh setup_ersin5_vm2_frameworks.sh deploy_ersin5_dual_vm.sh; do
    bash -n "${GATE_DIR}/scripts/ops/$s" || die "bash -n FAILED: $s"
    log "GATE bash -n OK: $s"
  done
  # Gate 2: fokussierter Python-Test (unittest, stdlib-only)
  ( cd "${GATE_DIR}" && python3 tests/test_ersin5_canonical_root_deploy.py ) \
    || die "fokussierter Test FAILED: tests/test_ersin5_canonical_root_deploy.py"
  log "GATE focused python test OK (tests/test_ersin5_canonical_root_deploy.py)"
  # Gate 3: Cargo-Gate unter flock (exklusiver Slot, Owner-Regel)
  [ -f "${GATE_DIR}/rust_controller/Cargo.toml" ] || die "rust_controller/Cargo.toml fehlt im Kandidaten"
  [ -f "${GATE_DIR}/rust_controller/Cargo.lock" ] || die "rust_controller/Cargo.lock fehlt im Kandidaten (--locked)"
  export CARGO_INCREMENTAL=0
  export RUSTFLAGS='-C debuginfo=0'
  export GATE_RUST_DIR="${GATE_DIR}/rust_controller"
  flock "${CARGO_LOCK_FILE}" bash -c 'cd "$GATE_RUST_DIR" && cargo check --workspace --locked -j2' \
    || die "cargo check --workspace --locked -j2 FAILED (flock ${CARGO_LOCK_FILE})"
  log "GATE cargo check --workspace --locked -j2 OK (CARGO_INCREMENTAL=0, RUSTFLAGS='-C debuginfo=0')"
  if [ "${SHADOW_DEPLOY_CARGO_TEST:-0}" = "1" ]; then
    flock "${CARGO_LOCK_FILE}" bash -c 'cd "$GATE_RUST_DIR" && cargo test --workspace --locked -j2' \
      || die "cargo test --workspace --locked -j2 FAILED (SHADOW_DEPLOY_CARGO_TEST=1)"
    log "GATE cargo test --workspace --locked -j2 OK (Eskalationsmodus)"
  fi
}

promote_repo() {
  # Owner-Entscheidung 2026-12-31 (Follow-up ERSIN5-CANONICAL-ROOT-DEPLOY):
  # Default = Fresh-Clone-Swap mit Dirty-Preserve. Fremde Dirty-Daten im
  # bestaehenden Checkout werden NIE gecleaned/resetted/geloescht, sondern
  # unveraendert ins Pre-Deploy-Backup verschoben. Option
  # SHADOW_DEPLOY_PROMOTE_MODE=existing-clean nutzt den bestaehenden Checkout
  # und verlangt dann hart einen cleanen Stand.
  local mode="${SHADOW_DEPLOY_PROMOTE_MODE:-fresh-clone-swap}"
  if [ "${mode}" = "existing-clean" ] && [ -d "${REPO_ROOT}/.git" ]; then
    local dirty
    dirty="$(git -C "${REPO_ROOT}" status --porcelain | wc -l | tr -d ' ')"
    [ "$dirty" = "0" ] || { log "existing-clean verlangt cleanen Checkout: ${dirty} dirty Datei(en) gemessen; Default-Pfad fresh-clone-swap bewahrt diese Daten unveraendert."; return 1; }
    git -C "${REPO_ROOT}" fetch "${REMOTE_URL}" '+refs/heads/*:refs/remotes/deploy-src/*' --tags --quiet
    git -C "${REPO_ROOT}" cat-file -e "${COMMIT}^{commit}" 2>/dev/null \
      || { log "Commit ${COMMIT} auf Remote '${REMOTE_NAME}' (existing checkout) nicht verfuegbar."; return 1; }
    git -C "${REPO_ROOT}" checkout --quiet --detach "${COMMIT}"
    CLONE_MODE="existing-clean-checkout"
  else
    local fresh="${REPO_ROOT}.fresh-${TS}"
    [ ! -e "${fresh}" ] || { log "fresh-Pfad bereits belegt: ${fresh}"; return 1; }
    mkdir -p "${SHADOW_ROOT}"
    git clone --quiet "${REMOTE_URL}" "${fresh}"
    git -C "${fresh}" checkout --quiet --detach "${COMMIT}"
    local fhead
    fhead="$(git -C "${fresh}" rev-parse HEAD)"
    [ "${fhead}" = "${COMMIT}" ] || { log "fresh clone HEAD-Mismatch: ${fhead} (erwartet ${COMMIT})"; rm -rf "${fresh}"; return 1; }
    if [ -e "${REPO_ROOT}" ]; then
      mkdir -p "${BACKUP_DIR}"
      mv "${REPO_ROOT}" "${BACKUP_DIR}/repo-preserved-dirty" \
        || { log "Dirty-Preserve fehlgeschlagen (mv ${REPO_ROOT} -> ${BACKUP_DIR}/repo-preserved-dirty)"; return 1; }
      MUTATED_REPO_PRESERVE=1
      # CodeRabbit-Finding 1 (2026-12-31): MUTATED_REPO SOFORT nach erfolgreichem
      # Verschieben des Original-Checkouts setzen, VOR mv fresh - schlaegt das
      # Promove fehl, restauriert attempt_rollback das Original (Fault-Test F1).
      MUTATED_REPO=1
      log "Dirty-Preserve: bestaehender Checkout (inkl. fremder Dirty-Daten) unveraendert nach ${BACKUP_DIR}/repo-preserved-dirty verschoben"
    fi
    MUTATED_REPO=1
    mv "${fresh}" "${REPO_ROOT}" || { log "fresh-Promove nach ${REPO_ROOT} fehlgeschlagen"; return 1; }
    CLONE_MODE="fresh-clone-swap"
  fi
  MUTATED_REPO=1
  local head
  head="$(git -C "${REPO_ROOT}" rev-parse HEAD)"
  [ "$head" = "$COMMIT" ] || { log "Repo-Promote HEAD-Mismatch: $head"; return 1; }
  log "repo promoted (${CLONE_MODE}): ${REPO_ROOT} @ ${COMMIT}"
}

install_canonical_venv() {
  if [ ! -x "${VENV_ROOT}/bin/python" ]; then
    # CodeRabbit-R2 (2026-12-31): Mutations-Markierung VOR dem Erzeugungs-
    # versuch: schlaegt python -m venv ab (auch PARTIELLL, z. B. ohne
    # bin/python), entfernt der Rollback die Truemmer, statt sie als
    # scheinbar praesistent stehen zu lassen.
    MUTATED_VENV=1
    ( python3.12 -m venv "${VENV_ROOT}" 2>/dev/null || python3 -m venv "${VENV_ROOT}" ) \
      || { log "venv create failed"; return 1; }
    VENV_CREATED=1
  else
    MUTATED_VENV=0
  fi
  "${VENV_ROOT}/bin/pip" install --upgrade pip setuptools wheel >/dev/null \
    || { log "pip upgrade failed"; return 1; }
  local hash_lockfile="${SHADOW_PIP_HASH_LOCKFILE:-}"
  [ -n "$hash_lockfile" ] || hash_lockfile="${REPO_ROOT}/requirements-hashes.txt"
  if [ -n "$hash_lockfile" ] && [ -f "$hash_lockfile" ]; then
    "${VENV_ROOT}/bin/pip" install --require-hashes -r "$hash_lockfile" \
      || { log "pip install --require-hashes FAILED ($hash_lockfile)"; return 1; }
    PIP_HASH_LOCKING="require-hashes:${hash_lockfile}"
  else
    # Kein hash-locked Lockfile im Repo (gemessen 2026-12-31): Install aus
    # pyproject+src-Kopie (non-editable), damit der Checkout clean bleibt
    # (Muster wie setup_ersin5_vm1_movy.sh Phase 3).
    rm -rf "${PYBUILD_DIR}"
    mkdir -p "${PYBUILD_DIR}"
    cp "${REPO_ROOT}/pyproject.toml" "${PYBUILD_DIR}/pyproject.toml"
    cp -a "${REPO_ROOT}/src" "${PYBUILD_DIR}/src"
    "${VENV_ROOT}/bin/pip" install "${PYBUILD_DIR}[graph,test]" \
      || { log "pip install ${PYBUILD_DIR}[graph,test] FAILED"; return 1; }
    PIP_HASH_LOCKING="not-supported-no-hashed-lockfile (pybuild-copy install; gemessene Repo-Situation 2026-12-31)"
  fi
  mkdir -p "${RUNTIME_ROOT}"
  "${VENV_ROOT}/bin/pip" freeze > "${RUNTIME_ROOT}/venv-freeze-${TS}.txt"
  log "kanonischer venv ok: ${VENV_ROOT} (${PIP_HASH_LOCKING})"
}

enforce_compat_symlink() {
  if [ -L "${VENV_COMPAT_LINK}" ]; then
    local cur
    cur="$(readlink "${VENV_COMPAT_LINK}")"
    [ "$cur" = "${VENV_ROOT}" ] || { log "compat symlink zeigt auf $cur (erwartet ${VENV_ROOT})"; return 1; }
    log "compat symlink bereits korrekt: ${VENV_COMPAT_LINK} -> ${VENV_ROOT}"
  elif [ -d "${VENV_COMPAT_LINK}" ]; then
    mkdir -p "${BACKUP_DIR}/legacy-venvs-shadow"
    mv "${VENV_COMPAT_LINK}" "${BACKUP_DIR}/legacy-venvs-shadow/shadow" \
      || { log "legacy venv move failed"; return 1; }
    MUTATED_COMPAT=1
    ln -s "${VENV_ROOT}" "${VENV_COMPAT_LINK}" || { log "symlink create failed"; return 1; }
    log "legacy venv-dir gesichert nach ${BACKUP_DIR}/legacy-venvs-shadow/shadow; compat symlink gesetzt"
  elif [ -e "${VENV_COMPAT_LINK}" ]; then
    log "unerwarteter Dateityp: ${VENV_COMPAT_LINK}"; return 1
  else
    mkdir -p "$(dirname "${VENV_COMPAT_LINK}")"
    ln -s "${VENV_ROOT}" "${VENV_COMPAT_LINK}" || { log "symlink create failed"; return 1; }
    MUTATED_COMPAT=1
    log "compat symlink neu erstellt: ${VENV_COMPAT_LINK} -> ${VENV_ROOT}"
  fi
  [ -L "${VENV_COMPAT_LINK}" ] && [ "$(readlink "${VENV_COMPAT_LINK}")" = "${VENV_ROOT}" ] \
    || { log "compat symlink Verifikation fehlgeschlagen"; return 1; }
}

install_units() {
  local u src
  for u in ${ROLE_UNITS[@]}; do
    src="${REPO_ROOT}/scripts/monitoring/systemd/${u}"
    [ -f "$src" ] || { log "Unit-Template fehlt: $src"; return 1; }
    sudo install -m 0644 "$src" "${SYSTEMD_TARGET_DIR}/${u}" || { log "unit install failed: $u"; return 1; }
  done
  sudo systemctl daemon-reload || { log "daemon-reload failed"; return 1; }
  for u in ${ROLE_UNITS[@]}; do
    sudo systemctl enable "${u}" >/dev/null 2>&1 || { log "unit enable failed: $u"; return 1; }
  done
  log "units installiert+enabled (NICHT gestartet): ${ROLE_UNITS[*]}"
}

snapshot_deployed_units() {  # setzt DEPLOYED_SNAPSHOT_UNITS = Alt-Unit-Basis (VOR Backup/Promote)
  # CodeRabbit-R2 (2026-12-31): Alt-Basis = role_units des DEPLOYTEN Commits
  # (REPO_ROOT, nur wenn lesbar; aeltere Deploy-Staende ohne SSOT-Key werden
  # ehrlich verwarnt) + alle installierten/geladenen Units der Generations-
  # Familie shadow-pkg[0-9]* (z. B. die live gemessene shadow-pkg164-Suite;
  # pkgNNN-Units sind per Namenskonvention generationsscoped). Nur LESSEN.
  DEPLOYED_SNAPSHOT_UNITS=()
  local src lu f snap_files snap_loaded snap_loaded_raw
  if [ -d "${REPO_ROOT}/.git" ]; then
    src="$(load_role_units "${REPO_ROOT}" "${ROLE}" 2>/dev/null || true)"
    if [ -n "${src}" ]; then
      while IFS= read -r lu; do [ -n "${lu}" ] && DEPLOYED_SNAPSHOT_UNITS+=("${lu}"); done <<<"${src}"
    else
      log "WARN: role_units des deployten Commits nicht lesbar (${REPO_ROOT}/config/environments.json; aelterer Stand?) -> Alt-Set nur aus Installations-Snapshot (${STALE_UNIT_GLOB})"
    fi
  fi
  if ! snap_files="$(find "${SYSTEMD_TARGET_DIR}" -maxdepth 1 -name "${STALE_UNIT_GLOB}" 2>/dev/null | sed 's|.*/||' | sort -u)"; then
    log "WARN: Installations-Snapshot (find) fehlgeschlagen -> Alt-Set moeglicherweise unvollstaendig"
  fi
  # Keep an empty loaded-unit set distinct from a systemctl failure.  With
  # pipefail, grep -v used to turn the legitimate empty result into rc=1 and
  # emitted a false incomplete-snapshot warning on every quiet host.
  if snap_loaded_raw="$(systemctl list-units --all --no-legend --no-pager "${STALE_UNIT_GLOB}" 2>/dev/null)"; then
    snap_loaded="$(printf '%s\n' "${snap_loaded_raw}" | awk 'NF {print $1}' | sort -u)"
  else
    snap_loaded=""
    log "WARN: list-units-Snapshot fehlgeschlagen (systemctl) -> Alt-Set moeglicherweise unvollstaendig"
  fi
  while IFS= read -r f; do [ -n "$f" ] && DEPLOYED_SNAPSHOT_UNITS+=("$f"); done <<<"${snap_files:-}"
  while IFS= read -r f; do [ -n "$f" ] && DEPLOYED_SNAPSHOT_UNITS+=("$f"); done <<<"${snap_loaded:-}"
  local uniq=() s seen=" "
  for s in ${DEPLOYED_SNAPSHOT_UNITS[@]:-}; do
    case "${seen}" in *" ${s} "*) ;; *) seen="${seen}${s} "; uniq+=("${s}") ;; esac
  done
  if [ "${#uniq[@]}" -gt 0 ]; then
    DEPLOYED_SNAPSHOT_UNITS=("${uniq[@]}")
  else
    DEPLOYED_SNAPSHOT_UNITS=()
  fi
  return 0
}

compute_stale_units() {  # $* = neues role_units-Set; setzt STALE_UNITS = Alt-Units NICHT im neuen Set
  local u new_set=" $* "
  STALE_UNITS=()
  for u in ${DEPLOYED_SNAPSHOT_UNITS[@]:-}; do
    case "${new_set}" in
      *" ${u} "*) ;;   # im neuen Set -> kein Stale
      *) STALE_UNITS+=("${u}") ;;
    esac
  done
  return 0
}

remove_stale_units() {  # Alt-Units ausserhalb des neuen Sets: stop+disable+rm (NACH install_units)
  # CodeRabbit-R2 (2026-12-31): stale Units (z. B. shadow-pkg164-* der live
  # gemessenen Alt-Generation) duerfen bei geaendertem role_units-Set NICHT
  # bestehen bleiben (liefen sonst alten Code parallel zur neuen Suite).
  # Vollstaendig Backup-restaurierbar; kein destruktives DB-/Graph-Vorgehen.
  local u state rc=0
  if [ "${#STALE_UNITS[@]}" -eq 0 ]; then
    log "keine Alt-Units ausserhalb des role_units-Sets -> nichts zu entfernen"
    STALE_UNITS_REMOVED="none"
    return 0
  fi
  for u in ${STALE_UNITS[@]}; do
    # Ein Template (name@.service) ist selbst keine aufrufbare Instanz:
    # `systemctl is-active name@.service` liefert bei realem systemd keinen
    # Zustand und darf den Deploy nicht fail-closed stoppen. Die geladenen
    # Instanzen (name@1.service, name@2.service, ...) stehen bereits als
    # eigene Eintraege in STALE_UNITS und werden dort separat gemessen/
    # gestoppt. Erst danach darf die Template-Datei disabled/entfernt werden.
    if [[ "${u}" == *@.service ]]; then
      state="template"
      log "STALE-TEMPLATE ${u}: keine direkte is-active-/Stop-Aktion; geladene Instanzen werden ueber eigene STALE_UNITS-Eintraege behandelt"
    else
      state="$(systemctl is-active "${u}" 2>/dev/null || true)"
    fi
    if [ -z "${state}" ]; then
      log "STALE-UNIT ${u}: is-active nicht messbar -> fail-closed (kein blindes Entfernen)"
      rc=1
      continue
    fi
    case "${state}" in
      active|activating|reloading|deactivating)
        log "STALE-UNIT stoppe (lief noch alten Code/Generation): ${u} (state=${state})"
        sudo systemctl stop "${u}" || { log "STALE-UNIT stop fehlgeschlagen: ${u}"; rc=1; }
        ;;
      template)
        ;;
      *)
        log "STALE-UNIT nicht aktiv (state=${state}) -> kein stop noetig: ${u}"
        ;;
    esac
    sudo systemctl disable "${u}" >/dev/null 2>&1 || true
    if [ -f "${SYSTEMD_TARGET_DIR}/${u}" ]; then
      sudo rm -f "${SYSTEMD_TARGET_DIR}/${u}" || { log "STALE-UNIT rm fehlgeschlagen: ${u}"; rc=1; }
    fi
  done
  sudo systemctl daemon-reload || rc=1
  [ "${rc}" = "0" ] || { log "remove_stale_units mit Fehlern"; return 1; }
  STALE_UNITS_REMOVED="${STALE_UNITS[*]}"
  log "Alt-Units entfernt (stop+disable+rm; vollstaendig Backup-restaurierbar): ${STALE_UNITS[*]}"
  return 0
}

do_rollback_cmd() {
  [ -d "${ROLLBACK_DIR}" ] || die "rollback dir fehlt: ${ROLLBACK_DIR}"
  [ -f "${ROLLBACK_DIR}/MANIFEST.json" ] || die "kein Backup-Manifest in ${ROLLBACK_DIR}"
  BACKUP_DIR="${ROLLBACK_DIR}"
  python3 - "${BACKUP_DIR}" <<'PYEOF'
import hashlib, json, os, sys
b = sys.argv[1]
m = json.load(open(os.path.join(b, "MANIFEST.json"), encoding="utf-8"))
bad = []
for rel, sha in m.get("files_sha256", {}).items():
    p = os.path.join(b, rel)
    if not os.path.exists(p):
        bad.append("missing:" + rel)
        continue
    with open(p, "rb") as fh:
        if hashlib.sha256(fh.read()).hexdigest() != sha:
            bad.append("sha-mismatch:" + rel)
if bad:
    print("BACKUP_INCONSISTENT " + ",".join(bad[:10]), file=sys.stderr)
    sys.exit(1)
print("BACKUP_CONSISTENT files=%d" % len(m.get("files_sha256", {})))
PYEOF
  # CodeRabbit-R2 (2026-12-31): Rollback-Unit-Set kommt ausschliesslich aus
  # dem Backup (enable-states.tsv = deployter Stand zum Backup-Zeitpunkt;
  # attempt_rollback liest es), NICHT aus dem Caller-Checkout, der seit dem
  # Backup driften kann.
  log "ROLLBACK: Unit-Restore-Set aus ${BACKUP_DIR}/units/enable-states.tsv (deployter Stand zum Backup-Zeitpunkt; kein Caller-Checkout)"
  MUTATED_COMPAT=1
  if [ -f "${BACKUP_DIR}/venv/canonical-venv.tar.gz" ]; then
    MUTATED_VENV=0   # praesistente Venv: vollstaendige Restaurierung aus Tarball (Finding 2)
  elif grep -q '^ABSENT$' "${BACKUP_DIR}/venv/pip-freeze.txt" 2>/dev/null; then
    MUTATED_VENV=1   # venv entstand erst durch den Deploy -> entfernen
  else
    MUTATED_VENV=0
  fi
  MUTATED_REPO=1   # Rollback-Zweige: repo-preserved-dirty zurueckverschieben;
                   # repo-head.txt-SHA -> alten HEAD checken; sonst Deploy-only-Repo entfernen
  attempt_rollback
  log "ROLLBACK abgeschlossen (rc=${ROLLBACK_RC:-0}); Reader: systemctl + git readback empfohlen"
  DEPLOY_RB_MODE="rollback"
  DEPLOY_RB_BACKUP_DIR="${BACKUP_DIR}"
  DEPLOY_RB_ROLLBACK_RC="${ROLLBACK_RC:-0}"
  emit_readback "-"
  [ "${ROLLBACK_RC:-0}" = "0" ] || exit 1
  exit 0
}

# Testbarkeit-Hook (kein Gate, keine Abschwachung): SHADOW_DEPLOY_SOURCE_ONLY=1
# laedt NUR die Funktionen (z. B. fuer die Fault-Injection-Tests in
# tests/test_ersin5_canonical_root_deploy.py); der Hauptablauf wird dann
# uebersprungen. Normalbetrieb (ohne diese Env) vollstaendig unbeeinflusst.
if [ "${SHADOW_DEPLOY_SOURCE_ONLY:-0}" = "1" ]; then
  return 0 2>/dev/null || exit 0
fi

# ============================ Hauptablauf ====================================
require_tools
TS="$(date -u +%Y%m%dT%H%M%SZ)"
ROLE_RESOLVED="$(detect_role)" || die "Rolle nicht ermittelbar (hostname) und nicht mit --role gesetzt (vm1|vm2)"
ROLE="$ROLE_RESOLVED"

if [ -n "$ROLLBACK_DIR" ]; then
  do_rollback_cmd
fi

ROLE_UNITS_SRC="$(load_role_units "${REPO_SRC}" "$ROLE")" \
  || die "role_units SSOT nicht lesbar in ${REPO_SRC}/config/environments.json"
mapfile -t ROLE_UNITS <<<"${ROLE_UNITS_SRC}"
[ "${#ROLE_UNITS[@]}" -gt 0 ] || die "role_units leer fuer Rolle $ROLE"

# CodeRabbit-R2 (2026-12-31): ehrlicher Hinweis bei dirtyem Caller-Checkout,
# dessen HEAD als Default-Kandidat dient: Gates/Promote testen den COMMIT,
# NICHT die uncommitteten lokalen Aenderungen (Operator muss commit-ten).
CANDIDATE_DIRTY_N="0"
if git -C "${REPO_SRC}" rev-parse --git-dir >/dev/null 2>&1; then
  CANDIDATE_DIRTY_N="$(git -C "${REPO_SRC}" status --porcelain 2>/dev/null | wc -l | tr -d ' ')"
fi
if [ "${CANDIDATE_DIRTY_N}" != "0" ] && [ "${COMMIT}" = "$(git -C "${REPO_SRC}" rev-parse HEAD 2>/dev/null || printf '%s' x-unverfuegbar)" ]; then
  log "WARN: Caller-Checkout dirty (${CANDIDATE_DIRTY_N} Eintraege) und COMMIT=${COMMIT:0:12} = Checkout-HEAD: Gates/Promote testen den COMMIT, NICHT die uncommitteten Aenderungen"
fi
DEPLOY_RB_CANDIDATE_SOURCE_DIRTY_N="${CANDIDATE_DIRTY_N}"

MODE="dry-run"
if [ "$APPLY" = "1" ]; then MODE="apply"; fi
if [ "$START" = "1" ]; then MODE="start"; fi
if [ "$APPLY" = "1" ] && [ "$START" = "1" ]; then die "--apply und --start sind GETRENNTE Schritte (erst --apply, spaeter --start)"; fi

# --- Plan (immer) ---
log "MODE=$MODE role=$ROLE host=$(hostname) commit=${COMMIT} remote=${REMOTE_NAME} (${REMOTE_URL})"
log "SHADOW_ROOT=${SHADOW_ROOT} (repo=${REPO_ROOT}, venv=${VENV_ROOT}, memory=${MEMORY_ROOT}, ipc=${IPC_ROOT}, runtime=${RUNTIME_ROOT}, backups=${BACKUPS_ROOT}, tmp=${TMP_ROOT})"
log "compat-symlink-Regel: ${VENV_COMPAT_LINK} -> ${VENV_ROOT} (nur Migration, nie 2. kanonischer Root)"
log "role_units ($ROLE): ${ROLE_UNITS[*]}"
if [ -d "${REPO_ROOT}/.git" ]; then
  log "bestehendes prod-repo HEAD=$(git -C "${REPO_ROOT}" rev-parse HEAD 2>/dev/null || echo NO_GIT) dirty=$(git -C "${REPO_ROOT}" status --porcelain 2>/dev/null | wc -l | tr -d ' ')"
else
  log "prod-repo ${REPO_ROOT}: ABSENT -> Fresh-Clone geplant"
fi
if [ -L "${VENV_COMPAT_LINK}" ]; then
  log "venv-compat: Symlink -> $(readlink "${VENV_COMPAT_LINK}")"
elif [ -d "${VENV_COMPAT_LINK}" ]; then
  log "venv-compat: echtes Verzeichnis (Migration noetig; wird ins Backup gesichert und dann gesymlinkt)"
fi

if [ "$MODE" = "dry-run" ]; then
  log "DRY-RUN: keine Mutation. Geplante Schritte bei --apply:"
  log "  0) VM1+VM2 readback gate (beide Prod-Heads E1 messen; hartes Gate)"
  log "  1) Backup -> ${BACKUPS_ROOT}/pre-deploy-${TS} (units inkl. Enable-Zustaenden/config/venv-VOLLBACKUP tar.gz/manifeste VOR jeder Aenderung)"
  log "  2) Gates im isolierten Staging ${STAGING_ROOT}/deploy-gate-${TS} (bash -n + focused test + cargo check unter flock ${CARGO_LOCK_FILE}, CARGO_INCREMENTAL=0, RUSTFLAGS='-C debuginfo=0', -j2)"
  log "  3) Repo-Promote Default Fresh-Clone-Swap mit Dirty-Preserve (fremde Dirty-Daten unveraendert ins Backup; kein Cleanup/Reset; Option existing-clean) @ ${COMMIT}"
  log "  4) kanonischer Venv ${VENV_ROOT} + Compat-Symlink ${VENV_COMPAT_LINK}"
  log "  5) Units install+enable (NICHT start): ${ROLE_UNITS[*]}"
  log "  5b) Alt-Units ausserhalb des role_units-Sets stop+disable+rm (deployter Stand + ${STALE_UNIT_GLOB}-Generation; vollstaendig Backup-restaurierbar)"
  log "  6) Reader-Readback-JSON -> ${RUNTIME_ROOT}/deploy-readback-${TS}.json + stdout"
  snapshot_deployed_units
  compute_stale_units "${ROLE_UNITS[@]}"
  if [ "${#STALE_UNITS[@]}" -gt 0 ]; then
    log "DRY-RUN STALE-UNITS (wuerden bei --apply gestoppt+disabled+entfernt): ${STALE_UNITS[*]}"
  else
    log "DRY-RUN: keine Alt-Units ausserhalb des role_units-Sets (keine Stale-Entfernung noetig)"
  fi
  if git ls-remote --heads "${REMOTE_URL}" >/dev/null 2>&1; then
    log "read-only ls-remote OK: ${REMOTE_NAME} erreichbar"
  else
    log "WARN read-only ls-remote NICHT erreichbar: ${REMOTE_URL} (bei --apply hartes Gate)"
  fi
  if cross_vm_readback; then
    log "readback gate (info im Dry-Run): local=${CROSS_VM_LOCAL_HEAD:0:12} peer(${CROSS_VM_PEER_IP})=${CROSS_VM_PEER_HEAD:0:12}"
  else
    log "WARN readback gate im Dry-Run nicht messbar (bei --apply hartes Gate)"
  fi
  DEPLOY_RB_MODE="dry-run"
  DEPLOY_RB_ROLE="$ROLE"
  DEPLOY_RB_COMMIT="$COMMIT"
  DEPLOY_RB_REMOTE_NAME="$REMOTE_NAME"
  DEPLOY_RB_REMOTE_URL="$REMOTE_URL"
  DEPLOY_RB_SHADOW_ROOT="$SHADOW_ROOT"
  DEPLOY_RB_WOULD_MUTATE="false"
  DEPLOY_RB_ROLE_UNITS="${ROLE_UNITS[*]}"
  DEPLOY_RB_ROLE_UNITS_SOURCE="caller-checkout (Plan; massgeblich bei --apply: Gate-Clone @ ${COMMIT})"
  DEPLOY_RB_WOULD_REMOVE_STALE_UNITS="${STALE_UNITS[*]:-none}"
  DEPLOY_RB_LIVE_PROD_HEAD="$(git -C "${REPO_ROOT}" rev-parse HEAD 2>/dev/null || echo ABSENT)"
  DEPLOY_RB_LOCAL_PROD_HEAD="${CROSS_VM_LOCAL_HEAD:-}"
  DEPLOY_RB_PEER_PROD_HEAD="${CROSS_VM_PEER_HEAD:-}"
  DEPLOY_RB_PEER_IP="${CROSS_VM_PEER_IP:-}"
  DEPLOY_RB_DEPLOYMENT_STATUS="NOT_DEPLOYED_dry_run_only"
  emit_readback "-"
  log "DRY-RUN COMPLETE rc=0 (keine Mutation; --apply/--start bleiben explizit)"
  exit 0
fi

if [ "$MODE" = "start" ]; then
  head_now="$(git -C "${REPO_ROOT}" rev-parse HEAD 2>/dev/null || true)"
  [ -n "$head_now" ] || die "kein prod-repo unter ${REPO_ROOT}; erst --apply ausfuehren"
  log "start: prod-repo @ ${head_now} (erwarteter Kandidat ${COMMIT}; Abweichung = Operator-Entscheidung)"
  # CodeRabbit-R2 (2026-12-31): --start wirkt auf den DEPLOYTEN Commit:
  # role_units aus REPO_ROOT lesen (nicht aus dem Caller-Checkout, der
  # zwischenzeitlich driften kann).
  START_UNITS_SRC="$(load_role_units "${REPO_ROOT}" "${ROLE}")" \
    || die "role_units SSOT des deployten Commits nicht lesbar (${REPO_ROOT}/config/environments.json, Rolle ${ROLE})"
  mapfile -t ROLE_UNITS <<<"${START_UNITS_SRC}"
  [ "${#ROLE_UNITS[@]}" -gt 0 ] || die "role_units leer (deployter Commit) fuer Rolle $ROLE"
  log "start: role_units aus deploytem Commit ${head_now}: ${ROLE_UNITS[*]}"
  # CodeRabbit-Finding 6 (2026-12-31): kontrollierter Legacy-Fork-Handover NUR
  # fuer die movy-fork-Unit (Identitaet per /proc; nur diese eine PID per TERM;
  # kein kill -9; kein Swarm-Kill; Fremdprozess/blockierter Port => Fehler).
  case " ${ROLE_UNITS[*]} " in
    *" ${MOVY_FORK_UNIT} "*)
      if ! legacy_fork_handover; then
        DEPLOY_RB_MODE="start"
        DEPLOY_RB_ROLE="$ROLE"
        DEPLOY_RB_START_FAILED="$MOVY_FORK_UNIT"
        DEPLOY_RB_START_FAILED_REASON="legacy-fork-handover"
        emit_readback "${RUNTIME_ROOT}/deploy-start-readback-${TS}.json"
        die "movy-fork handover fehlgeschlagen (kein Unit-Start ausgefuehrt)"
      fi
      ;;
  esac
  START_RESULTS=""
  for u in ${ROLE_UNITS[@]}; do
    if ! start_unit_verified "$u"; then
      DEPLOY_RB_MODE="start"
      DEPLOY_RB_ROLE="$ROLE"
      DEPLOY_RB_START_FAILED="$u"
      DEPLOY_RB_START_RESULTS="${START_RESULTS}"
      emit_readback "${RUNTIME_ROOT}/deploy-start-readback-${TS}.json"
      exit 1
    fi
  done
  # Post-Start (CodeRabbit 2026-12-31): Type=simple garantiert nach systemctl
  # start KEINE Bereitschaft (is-active belegt nur den geforkten Prozess). Der
  # echte Loopback-Listener wird daher begrenzt gepollt; verlaesst die Unit
  # 'active' (Crash/Failed), bricht das Warten SOFORT ab.
  MOVY_FORK_LISTENER_VERIFIED=0
  case " ${ROLE_UNITS[*]} " in
    *" ${MOVY_FORK_UNIT} "*)
      if ! movy_fork_listener_wait; then
        log "START FAILED: ${MOVY_FORK_UNIT}: 127.0.0.1:9002 nach begrenztem Listener-Poll nicht verifiziert"
        DEPLOY_RB_MODE="start"
        DEPLOY_RB_ROLE="$ROLE"
        DEPLOY_RB_START_FAILED="$MOVY_FORK_UNIT"
        DEPLOY_RB_START_FAILED_REASON="no-loopback-listener"
        DEPLOY_RB_START_RESULTS="${START_RESULTS}"
        emit_readback "${RUNTIME_ROOT}/deploy-start-readback-${TS}.json"
        exit 1
      fi
      MOVY_FORK_LISTENER_VERIFIED=1
      ;;
  esac
  DEPLOY_RB_MODE="start"
  DEPLOY_RB_ROLE="$ROLE"
  DEPLOY_RB_REPO_HEAD="${head_now}"
  DEPLOY_RB_START_RESULTS="${START_RESULTS}"
  DEPLOY_RB_NOTE="$(start_readback_note)"
  emit_readback "${RUNTIME_ROOT}/deploy-start-readback-${TS}.json"
  log "START COMPLETE rc=0; Reader: is-active-Werte im Readback pruefen"
  exit 0
fi

# --- MODE=apply ---
sudo -n true || die "passwordless sudo erforderlich (Unit-Install + daemon-reload)"
log "APPLY: VM1+VM2 readback gate (beide Prod-Heads E1 messen; hartes Gate)"
if ! cross_vm_readback; then
  DEPLOY_RB_MODE="apply"
  DEPLOY_RB_RESULT="failed-readback-gate"
  emit_readback "${RUNTIME_ROOT}/deploy-readback-${TS}.json"
  die "VM1+VM2 readback gate fehlgeschlagen (keine Mutation ausgefuehrt)"
fi
# CodeRabbit-R2 (2026-12-31): Alt-Unit-Snapshot VOR Backup/Promote erfassen
# (deployter Stand + shadow-pkg[0-9]*-Generation): Basis fuer Stale-Entfernung
# UND fuer den vollstaendigen Unit-Zustand im Backup (Rollback-Restore).
log "APPLY: Alt-Unit-Snapshot (deployter Stand; VOR Backup/Promote)"
snapshot_deployed_units
compute_stale_units "${ROLE_UNITS[@]}"
if [ "${#STALE_UNITS[@]}" -gt 0 ]; then
  log "APPLY: STALE-UNITS geplant (stop+disable+rm NACH install_units): ${STALE_UNITS[*]}"
fi
log "APPLY: Backup VOR jeder Mutation"
BACKUP_DIR=""
MUTATED_REPO=0; MUTATED_COMPAT=0; MUTATED_VENV=0; VENV_CREATED=0
backup_current_state
log "APPLY: Gates im isolierten Staging"
run_gates
# CodeRabbit-R2 (2026-12-31): massgebliches role_units-Set fuer die
# Installation kommt aus dem KANDIDATEN-COMMIT (Gate-Clone @ ${COMMIT}),
# nicht aus dem Caller-Checkout; bei Drift wird gewarnt und der KANDIDAT
# installiert; Stale-Set wird gegen den Kandidaten neu berechnet.
GATE_ROLE_UNITS_SRC="$(load_role_units "${GATE_DIR}" "${ROLE}")" \
  || { attempt_rollback; DEPLOY_RB_MODE="apply"; DEPLOY_RB_RESULT="failed-role-units-gate"; emit_readback "${RUNTIME_ROOT}/deploy-readback-${TS}.json"; die "role_units SSOT im Kandidaten ${COMMIT} nicht lesbar (Gate-Clone ${GATE_DIR}; Rollback versucht)"; }
mapfile -t GATE_ROLE_UNITS <<<"${GATE_ROLE_UNITS_SRC}"
if [ "${GATE_ROLE_UNITS[*]}" != "${ROLE_UNITS[*]}" ]; then
  log "WARN role_units-Drift: Caller-Checkout (${ROLE_UNITS[*]}) != Kandidat ${COMMIT} (${GATE_ROLE_UNITS[*]}); installiert wird der KANDIDAT"
fi
ROLE_UNITS=("${GATE_ROLE_UNITS[@]}")
compute_stale_units "${ROLE_UNITS[@]}"
if ! promote_repo; then attempt_rollback; DEPLOY_RB_MODE="apply"; DEPLOY_RB_RESULT="failed-promote-repo"; emit_readback "${RUNTIME_ROOT}/deploy-readback-${TS}.json"; die "promote_repo fehlgeschlagen (Rollback versucht)"; fi
if ! install_canonical_venv; then attempt_rollback; DEPLOY_RB_MODE="apply"; DEPLOY_RB_RESULT="failed-venv"; emit_readback "${RUNTIME_ROOT}/deploy-readback-${TS}.json"; die "install_canonical_venv fehlgeschlagen (Rollback versucht)"; fi
if ! enforce_compat_symlink; then attempt_rollback; DEPLOY_RB_MODE="apply"; DEPLOY_RB_RESULT="failed-compat-symlink"; emit_readback "${RUNTIME_ROOT}/deploy-readback-${TS}.json"; die "enforce_compat_symlink fehlgeschlagen (Rollback versucht)"; fi
if ! install_units; then attempt_rollback; DEPLOY_RB_MODE="apply"; DEPLOY_RB_RESULT="failed-units"; emit_readback "${RUNTIME_ROOT}/deploy-readback-${TS}.json"; die "install_units fehlgeschlagen (Rollback versucht)"; fi
if ! remove_stale_units; then attempt_rollback; DEPLOY_RB_MODE="apply"; DEPLOY_RB_RESULT="failed-stale-units"; emit_readback "${RUNTIME_ROOT}/deploy-readback-${TS}.json"; die "remove_stale_units fehlgeschlagen (Rollback versucht)"; fi

ENABLE_STATES=""
for u in ${ROLE_UNITS[@]}; do
  ENABLE_STATES="${ENABLE_STATES}${u}:$(systemctl is-enabled "$u" 2>/dev/null || echo unknown) "
done
DEPLOY_RB_MODE="apply"
DEPLOY_RB_ROLE="$ROLE"
DEPLOY_RB_RESULT="ok"
DEPLOY_RB_COMMIT="$COMMIT"
DEPLOY_RB_REPO_HEAD="$(git -C "${REPO_ROOT}" rev-parse HEAD)"
DEPLOY_RB_REPO_DIRTY="$(git -C "${REPO_ROOT}" status --porcelain | wc -l | tr -d ' ')"
DEPLOY_RB_CLONE_MODE="${CLONE_MODE:-}"
DEPLOY_RB_PROMOTE_MODE="${SHADOW_DEPLOY_PROMOTE_MODE:-fresh-clone-swap}"
DEPLOY_RB_LOCAL_PROD_HEAD_PRE="${CROSS_VM_LOCAL_HEAD:-}"
DEPLOY_RB_PEER_PROD_HEAD_PRE="${CROSS_VM_PEER_HEAD:-}"
DEPLOY_RB_PEER_IP="${CROSS_VM_PEER_IP:-}"
DEPLOY_RB_REMOTE_NAME="$REMOTE_NAME"
DEPLOY_RB_REMOTE_URL="$REMOTE_URL"
DEPLOY_RB_VENV_PYTHON="$(${VENV_ROOT}/bin/python --version 2>&1)"
DEPLOY_RB_PIP_HASH_LOCKING="${PIP_HASH_LOCKING:-}"
DEPLOY_RB_COMPAT_LINK="${VENV_COMPAT_LINK} -> $(readlink "${VENV_COMPAT_LINK}")"
DEPLOY_RB_BACKUP_DIR="${BACKUP_DIR}"
DEPLOY_RB_GATE_DIR="${GATE_DIR}"
DEPLOY_RB_ENABLE_STATES="${ENABLE_STATES}"
DEPLOY_RB_STALE_UNITS_REMOVED="${STALE_UNITS_REMOVED:-none}"
DEPLOY_RB_ROLE_UNITS_SOURCE="gate-clone@${COMMIT}"
DEPLOY_RB_UNITS_STARTED="false (start ist separater Schritt --start)"
DEPLOY_RB_DEPLOYMENT_STATUS="APPLIED (units enabled, NICHT gestartet; --start separat)"
DEPLOY_RB_NEXT_STEPS="1) Reader prueft Readback-JSON (repo_head, enable_states, compat_link) 2) bei GO: --start 3) sonst --rollback ${BACKUP_DIR}"
emit_readback "${RUNTIME_ROOT}/deploy-readback-${TS}.json"
log "APPLY COMPLETE rc=0 (units enabled, nicht gestartet); Reader-Readback siehe oben + ${RUNTIME_ROOT}/deploy-readback-${TS}.json"
exit 0
