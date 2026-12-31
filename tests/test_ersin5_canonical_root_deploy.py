#!/usr/bin/env python3
"""Focused contract test for TASK_ID=ERSIN5-CANONICAL-ROOT-DEPLOY (2026-12-31).

Stdlib-only (unittest) so it runs with a bare python3 on the Ersin5 VMs
(no pytest module required). It verifies the canonical-root unification and
the dual-VM deploy contract WITHOUT performing any deployment:

  1. config/environments.json + config/azure-targets.json carry the ONE
     canonical root (/srv/shadow/prod) incl. venv/runtime/backups and the
     compat-symlink rule for /srv/shadow/venvs/shadow.
  2. Live prod HEAD b872f582a5620f8be69ff5f4985208aa69753c11 and candidate
     2a1440ad90951ddeacb7fcb09662bd0de57cbc98 are recorded as facts, with an
     explicit NOT_DEPLOYED status (no deployment claimed).
  3. scripts/ops/deploy_ersin5_dual_vm.sh implements: dry-run default,
     separated --apply/--start, rollback, 3-remote source selection
     (origin/gitlab/azure), exact-commit enforcement, flock staging gates
     (CARGO_INCREMENTAL=0, RUSTFLAGS='-C debuginfo=0', -j2), hash-locked
     dependencies as supported, role-correct unit installation from the
     role_units SSOT, backups before mutation and reader readbacks (JSON).
  4. setup_ersin5_vm1_movy.sh / setup_ersin5_vm2_frameworks.sh use the
     canonical root/venv and never install into /srv/shadow/venvs/shadow
     (compat symlink only).
  5. scripts/monitoring/systemd/*.service reference only canonical
     /srv/shadow/prod paths and the canonical venv.
  6. docs/reports/2026-12-29-ersin5-deployment-runbook.md documents the
     canonical root, both revisions, the deploy script and the honesty
     boundary (no migration/start performed).
  7. deploy --start hardening (CodeRabbit review 2026-12-31): bounded
     listener poll after the Type=simple movy-fork start with immediate
     abort when the unit leaves 'active'; an already systemd-managed fork
     is left running (listener verification instead of TERM); fork
     identity requires exact option/value pairs (--checkpoint <expected>);
     an ss measurement failure is fail-closed (never "port free"); the
     readback note claims 127.0.0.1:9002 only after an actually successful
     listener check (fault tests F8-F12).
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ENV_JSON = REPO / "config" / "environments.json"
AZ_JSON = REPO / "config" / "azure-targets.json"
DEPLOY_SH = REPO / "scripts" / "ops" / "deploy_ersin5_dual_vm.sh"
SETUP_VM1 = REPO / "scripts" / "ops" / "setup_ersin5_vm1_movy.sh"
SETUP_VM2 = REPO / "scripts" / "ops" / "setup_ersin5_vm2_frameworks.sh"
SYSTEMD_DIR = REPO / "scripts" / "monitoring" / "systemd"
RUNBOOK = REPO / "docs" / "reports" / "2026-12-29-ersin5-deployment-runbook.md"

LIVE = "b872f582a5620f8be69ff5f4985208aa69753c11"
CAND = "2a1440ad90951ddeacb7fcb09662bd0de57cbc98"
MAINWT = "8149e75c8671156eb037bdfd95bece5201c32b4e"
INTEGRATION = "379411c404ddeb27afe08e8efd3d506147bb16a1"
TASK_BLOCK = "ersin5_canonical_root_deploy_2026_12_31"

CANONICAL = {
    "shadow_root": "/srv/shadow/prod",
    "repo_root": "/srv/shadow/prod/repo",
    "venv_root": "/srv/shadow/prod/venv",
    "memory_root": "/srv/shadow/prod/data/memory",
    "ipc_root": "/srv/shadow/prod/ipc",
    "runtime_root": "/srv/shadow/prod/runtime",
    "backups_root": "/srv/shadow/prod/backups",
    "tmp_root": "/srv/shadow/prod/tmp",
}

VM1_UNITS = {
    "shadow-movy-orchestrator.service",
    "shadow-movy-fork-9002.service",
    "shadow-rust-controller.service",
    "shadow-otlp-acceptance.service",
    "shadow-otlp-acceptance.timer",
    "shadow-prometheus-exporter.service",
    "shadow-vm1-cross-node-control-bridge.service",
    "shadow-vm1-cross-node-control-bridge.timer",
    "shadow-vm1-cross-node-evidence-transport.service",
    "shadow-vm1-cross-node-evidence-transport.timer",
}
VM2_UNITS = {
    "shadow-parallax-9002.service",
    "shadow-parallax-9005.service",
    "shadow-parallax-9006.service",
    "shadow-dual-solver-smt-racer.service",
    "shadow-leontief-ucb-loop.service",
    "shadow-multi-graph-feedback-daemon.service",
    "shadow-vm2-static-decompile-loop.service",
    "shadow-vm2-cross-node-evidence-transport.service",
    "shadow-vm2-cross-node-evidence-transport.timer",
    "shadow-otlp-acceptance.service",
    "shadow-otlp-acceptance.timer",
    "shadow-prometheus-exporter.service",
}


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _text(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()

def _bash_functional():
    if shutil.which("bash") is None:
        return False
    try:
        probe = subprocess.run(["bash", "-c", "echo ok"], capture_output=True, text=True, timeout=60)
    except Exception:
        return False
    return probe.returncode == 0 and "WSL" not in (probe.stderr or "")


BASH_FUNCTIONAL = _bash_functional()

# Fault-Injection-Harness (CodeRabbit-Findings 1-3 + Start-Hardening,
# 2026-12-31): laeuft nativ mit bash in einer mktemp-Sandbox, sourced das
# Deploy-Skript NUR als Funktionsbibliothek (SHADOW_DEPLOY_SOURCE_ONLY=1)
# und prueft:
#   F1  fehlgeschlagenes 2. mv (fresh->REPO_ROOT) restauriert das Original
#       inkl. fremder Dirty-Daten (MUTATED_REPO sofort nach preserve-mv)
#   F2  Rollback restauriert ein praesistentes kanonisches Venv VOLLSTAENDIG
#       aus dem Tarball (kein Loeschen; pip freeze allein reicht nicht)
#   F3  Unit-Datei + exakter Enable-Zustand werden zurueckgesetzt
#   F4/F4b/F5/F6/F7/F7b  Movy-Fork-Handover-/Start-Vertrag (Identitaet nur
#       per Nachweis, ausschliesslich TERM, Port-Block, is-active, Listener)
#   F8  Listener-Poll nach Type=simple-Start begrenzt; Unit verlaesst
#       'active' => SOFORT-Abbruch (kein volles Timeout)
#   F9  Readback-Note: 127.0.0.1:9002-Claim NUR nach echter Verifikation
#   F10 bereits systemd-manageder Fork bleibt laufen (Listener statt TERM)
#   F11 Identitaet nur bei exakten Option/Wert-Paaren (--checkpoint <wert>)
#   F12 ss-Messfehler ist fail-closed (nie 'Port frei', nie Listener-Claim)
# Keine Produktivpfade: SHADOW_ROOT/SHADOW_DEPLOY_SYSTEMD_DIR zeigen in die
# Sandbox; sudo/systemctl/kill/ss/mv/id/sleep/readlink sind Sandbox-Stubs
# (id/readlink emulieren nur die azureuser-/proc-Umgebung und liefern auf
# VM2 semantisch identische Ergebnisse wie die nativen Aufrufe).
_FAULT_HARNESS = """
#!/usr/bin/env bash
# ERSIN5-CANONICAL-ROOT-DEPLOY Fault-Injection-Harness (Findings 1-3 + Start-Hardening F4-F12)
set -uo pipefail
DEPLOY="$DEPLOY_SCRIPT"
[ -n "$DEPLOY" ] || { echo "DEPLOY_SCRIPT env required"; exit 2; }
SB="$(mktemp -d /tmp/ersin5-fi.XXXXXX)"
trap 'rm -rf "$SB"' EXIT
fail() { echo "FAULT-HARNESS FAIL: $*"; exit 1; }
ok() { echo "FAULT-HARNESS OK: $*"; }

mkdir -p "$SB/bin"
# FI_AZURE_UID VOR dem PATH-Override mit dem echten id bestimmen (VM2: nativer
# azureuser-UID; andere Hosts: Fallback 1000). Der id-Stub replayt exakt diesen
# Wert, damit pid_identity_proven deterministisch pruefbar bleibt.
FI_AZURE_UID="$(id -u azureuser 2>/dev/null || echo 1000)"
cat > "$SB/bin/sudo" <<'STUB'
#!/usr/bin/env bash
exec "$@"
STUB
cat > "$SB/bin/systemctl" <<'STUB'
#!/usr/bin/env bash
echo "systemctl $*" >> "$SYSTEMCTL_LOG"
if [ "$1" = "is-enabled" ]; then
  if [ "$2" = "shadow-fi-a.service" ]; then echo "disabled"; exit 0; fi
  exit 1
fi
if [ "$1" = "is-active" ]; then
  # Unit-bewusst: die Movy-Fork-Unit hat einen eigenen Zustand (F8/F10/F12),
  # alle anderen Units lesen IS_ACTIVE_FILE (F7).
  if [ "$2" = "$FI_MOVY_FORK_UNIT" ]; then
    cat "$MOVY_UNIT_ACTIVE_FILE" 2>/dev/null || echo unknown
  else
    cat "$IS_ACTIVE_FILE" 2>/dev/null || echo unknown
  fi
  exit 0
fi
exit 0
STUB
cat > "$SB/bin/kill" <<'STUB'
#!/usr/bin/env bash
echo "kill $*" >> "$KILL_LOG"
if [ "$KILL_FREES_PORT" = "1" ] && [ "$1" = "-TERM" ]; then
  : > "$SS_STATE"
fi
exit 0
STUB
cat > "$SB/bin/ss" <<'STUB'
#!/usr/bin/env bash
if [ "$SS_FAIL" = "1" ]; then
  echo "ss-fault-injected (unmessbar)" >&2
  exit 1
fi
cat "$SS_STATE" 2>/dev/null
exit 0
STUB
cat > "$SB/bin/mv" <<'STUB'
#!/usr/bin/env bash
echo "mv $*" >> "$MV_LOG"
n="$(wc -l < "$MV_LOG")"
if [ "$n" = "$MV_FAIL_AT" ]; then
  echo "mv-fault-injected (call $n)" >&2
  exit 1
fi
exec /usr/bin/mv "$@"
STUB
cat > "$SB/bin/id" <<'STUB'
#!/usr/bin/env bash
if [ "$1" = "-u" ] && [ "$2" = "azureuser" ]; then
  echo "$FI_AZURE_UID"
  exit 0
fi
exec /usr/bin/id "$@"
STUB
cat > "$SB/bin/sleep" <<'STUB'
#!/usr/bin/env bash
echo "sleep $*" >> "$SLEEP_LOG"
n="$(wc -l < "$SLEEP_LOG")"
if [ -n "$SLEEP_FLIP_AFTER" ] && [ "$n" = "$SLEEP_FLIP_AFTER" ]; then
  echo "$SLEEP_FLIP_STATE" > "$MOVY_UNIT_ACTIVE_FILE"
fi
exit 0
STUB
cat > "$SB/bin/readlink" <<'STUB'
#!/usr/bin/env bash
# /proc-Emulation: der exe-Link wird aus <pid>/exe.target geliefert (portable,
# auch ohne native Symlinks; auf VM2 semantisch identisch zum /proc-Symlink).
case "$1" in
  "$PROC_ROOT"/*/exe)
    [ -f "${1}.target" ] || exit 1
    cat "${1}.target"
    exit 0
    ;;
esac
exec /usr/bin/readlink "$@"
STUB
chmod +x "$SB/bin/sudo" "$SB/bin/systemctl" "$SB/bin/kill" "$SB/bin/ss" "$SB/bin/mv" "$SB/bin/id" "$SB/bin/sleep" "$SB/bin/readlink"
export PATH="$SB/bin:$PATH"
export SYSTEMCTL_LOG="$SB/systemctl.log"; : > "$SYSTEMCTL_LOG"
export MV_LOG="$SB/mv.log"; : > "$MV_LOG"; export MV_FAIL_AT=999999
export SHADOW_DEPLOY_SOURCE_ONLY=1
export SHADOW_ROOT="$SB/prod"
export SHADOW_DEPLOY_SYSTEMD_DIR="$SB/systemd"
export SHADOW_DEPLOY_PROC_ROOT="$SB/proc"
export PROC_ROOT="$SB/proc"
export SHADOW_DEPLOY_KILL_BIN="$SB/bin/kill"
export SS_STATE="$SB/ss-state.txt"; : > "$SS_STATE"
export SS_FAIL=0
export KILL_LOG="$SB/kill.log"; : > "$KILL_LOG"
export KILL_FREES_PORT=0
export IS_ACTIVE_FILE="$SB/is-active.txt"; echo active > "$IS_ACTIVE_FILE"
export FI_MOVY_FORK_UNIT="shadow-movy-fork-9002.service"
export MOVY_UNIT_ACTIVE_FILE="$SB/movy-unit-active.txt"; echo inactive > "$MOVY_UNIT_ACTIVE_FILE"
export SLEEP_LOG="$SB/sleep.log"; : > "$SLEEP_LOG"
export SLEEP_FLIP_AFTER=""; export SLEEP_FLIP_STATE="failed"
export FI_AZURE_UID="$FI_AZURE_UID"

source "$DEPLOY"

echo "=== F1: fehlgeschlagenes Promove restauriert das Original ==="
rm -rf "$SB/prod" "$SB/systemd"; mkdir -p "$SB/prod/repo" "$SB/systemd"
echo original > "$SB/prod/repo/MARKER"
echo fremd-dirty > "$SB/prod/repo/dirty.txt"
git init -q "$SB/remote" 2>/dev/null
( cd "$SB/remote" && git config user.email fi@t && git config user.name fi && echo x > f && git add f && git commit -qm fi ) >/dev/null 2>&1 || true
FI_COMMIT="$(git -C "$SB/remote" rev-parse HEAD)"
[ -n "$FI_COMMIT" ] || fail "F1: remote-Commit-Setup fehlgeschlagen"
TS=F1
ROLE_UNITS=()
REMOTE_URL="$SB/remote"
COMMIT="$FI_COMMIT"
MUTATED_REPO=0 MUTATED_COMPAT=0 MUTATED_VENV=0 MUTATED_REPO_PRESERVE=0 VENV_CREATED=0
BACKUP_DIR=""
ROLLBACK_RC=""
: > "$MV_LOG"; export MV_FAIL_AT=2
backup_current_state || fail "F1: backup_current_state rc!=0"
set +e; promote_repo; F1RC=$?; set -e
[ "$F1RC" -ne 0 ] || fail "F1: promote_repo haette fehlschlagen muessen (rc=0)"
[ "$(wc -l < "$MV_LOG")" -ge 2 ] || fail "F1: Fault-Injection beim 2. mv nicht erreicht"
attempt_rollback
[ "$ROLLBACK_RC" = "0" ] || fail "F1: rollback rc!=0"
[ -f "$SB/prod/repo/MARKER" ] || fail "F1: Original (MARKER) nicht restauriert"
[ -f "$SB/prod/repo/dirty.txt" ] || fail "F1: fremde dirty.txt nicht bewahrt"
[ ! -e "$SB/prod/backups/pre-deploy-F1/repo-preserved-dirty" ] || fail "F1: preserve-Kopie nicht zurueckgespielt"
ok "F1 (Finding 1): Original-Checkout inkl. fremder Dirty-Daten restauriert"

echo "=== F2: Rollback restauriert praesistentes Venv vollstaendig ==="
rm -rf "$SB/prod" "$SB/systemd"; mkdir -p "$SB/prod/venv/bin" "$SB/systemd"
cat > "$SB/prod/venv/bin/python" <<'STUBPY'
#!/bin/sh
echo ok
STUBPY
chmod +x "$SB/prod/venv/bin/python"
echo marker > "$SB/prod/venv/MARKER"
TS=F2
ROLE_UNITS=()
MUTATED_REPO=0 MUTATED_COMPAT=0 MUTATED_VENV=0 MUTATED_REPO_PRESERVE=0 VENV_CREATED=0
BACKUP_DIR=""
ROLLBACK_RC=""
: > "$MV_LOG"; export MV_FAIL_AT=999999
backup_current_state || fail "F2: backup_current_state rc!=0"
[ -f "$SB/prod/backups/pre-deploy-F2/venv/canonical-venv.tar.gz" ] || fail "F2: Venv-VOLLBACKUP (tar.gz) fehlt"
echo deploy-mutation > "$SB/prod/venv/NEWFILE"
attempt_rollback
[ "$ROLLBACK_RC" = "0" ] || fail "F2: rollback rc!=0"
[ -f "$SB/prod/venv/MARKER" ] || fail "F2: Venv nicht vollstaendig restauriert (MARKER fehlt)"
[ ! -e "$SB/prod/venv/NEWFILE" ] || fail "F2: Venv-Mutation nicht zurueckgerollt (NEWFILE noch vorhanden)"
ok "F2 (Finding 2): Venv vollstaendig aus dem Tarball restauriert (kein Loeschen)"

echo "=== F3: Unit-Datei + Enable-Zustand exakt restauriert ==="
rm -rf "$SB/prod" "$SB/systemd"; mkdir -p "$SB/prod" "$SB/systemd"
echo "ORIGINAL-UNIT-CONTENT" > "$SB/systemd/shadow-fi-a.service"
ROLE_UNITS=("shadow-fi-a.service" "shadow-fi-b.service")
TS=F3
MUTATED_REPO=0 MUTATED_COMPAT=0 MUTATED_VENV=0 MUTATED_REPO_PRESERVE=0 VENV_CREATED=0
BACKUP_DIR=""
ROLLBACK_RC=""
: > "$MV_LOG"; : > "$SYSTEMCTL_LOG"; export MV_FAIL_AT=999999
backup_current_state || fail "F3: backup_current_state rc!=0"
[ -f "$SB/prod/backups/pre-deploy-F3/units/shadow-fi-a.service" ] || fail "F3: Unit-Datei-Backup fehlt"
awk '$1=="shadow-fi-a.service" && $2=="disabled" {f=1} END{exit f?0:1}' "$SB/prod/backups/pre-deploy-F3/units/enable-states.tsv" || fail "F3: enable-state (disabled) nicht erfasst"
echo MUTIERT > "$SB/systemd/shadow-fi-a.service"
echo NEU > "$SB/systemd/shadow-fi-b.service"
: > "$SYSTEMCTL_LOG"
attempt_rollback
[ "$ROLLBACK_RC" = "0" ] || fail "F3: rollback rc!=0"
grep -q "ORIGINAL-UNIT-CONTENT" "$SB/systemd/shadow-fi-a.service" 2>/dev/null || fail "F3: Unit-Datei nicht exakt restauriert"
[ ! -e "$SB/systemd/shadow-fi-b.service" ] || fail "F3: neue Unit nicht entfernt"
grep -q "disable shadow-fi-a.service" "$SYSTEMCTL_LOG" || fail "F3: enable-state 'disabled' nicht exakt restauriert"
grep -q "disable shadow-fi-b.service" "$SYSTEMCTL_LOG" || fail "F3: neue Unit nicht disabled"
if grep -q "enable shadow-fi-a.service" "$SYSTEMCTL_LOG"; then fail "F3: Rollback hat faelschlich enabled"; fi
ok "F3 (Finding 3): Unit-Datei + Enable-Zustand exakt restauriert"

echo "=== F4: fremder Prozess auf :9002 wird NIE beendet ==="
rm -rf "$SB/proc"; mkdir -p "$SB/proc/4242"
AZUID="$FI_AZURE_UID"
echo "/usr/bin/foreign-bin" > "$SB/proc/4242/exe.target"
echo "/usr/bin/foreign-bin start --network mainnet --checkpoint 341905794 --rpc-addr 127.0.0.1:9002" > "$SB/proc/4242/cmdline"
echo "Name: foreign" > "$SB/proc/4242/status"
echo "Uid: $AZUID $AZUID $AZUID $AZUID" >> "$SB/proc/4242/status"
echo 'LISTEN 0 128 127.0.0.1:9002 0.0.0.0:* users:(("foreign",pid=4242,fd=9))' > "$SS_STATE"
: > "$KILL_LOG"
set +e; legacy_fork_handover; F4RC=$?; set -e
[ "$F4RC" -ne 0 ] || fail "F4: Fremdprozess haette hart fehlschlagen muessen (rc=0)"
[ ! -s "$KILL_LOG" ] || fail "F4: fremder Prozess wurde dennoch beendet"
ok "F4: fremder Prozess (falsches Binary) wird nie beendet; hartes Fehlschlagen"
echo "/srv/shadow/tools/sui/extract-mainnet-v1.85.2/sui-fork" > "$SB/proc/4242/exe.target"
echo "/srv/shadow/tools/sui/extract-mainnet-v1.85.2/sui-fork start --network mainnet --checkpoint 341905794 --data-dir /srv/shadow/runs/legacy-fork-data --rpc-addr 127.0.0.1:9002" > "$SB/proc/4242/cmdline"
echo "Name: sui-fork" > "$SB/proc/4242/status"
echo "Uid: 0 0 0 0" >> "$SB/proc/4242/status"
: > "$KILL_LOG"
set +e; legacy_fork_handover; F4BRC=$?; set -e
[ "$F4BRC" -ne 0 ] || fail "F4b: UID-Fremdprozess haette fehlschlagen muessen"
[ ! -s "$KILL_LOG" ] || fail "F4b: UID-Fremdprozess wurde dennoch beendet"
ok "F4b: richtiges Binary, falscher UID -> kein kill, hartes Fehlschlagen"

echo "=== F5: belegter Port blockiert (TERM ok, Port bleibt busy) ==="
echo "Name: sui-fork" > "$SB/proc/4242/status"
echo "Uid: $AZUID $AZUID $AZUID $AZUID" >> "$SB/proc/4242/status"
echo 'LISTEN 0 128 127.0.0.1:9002 0.0.0.0:* users:(("sui-fork",pid=4242,fd=9))' > "$SS_STATE"
: > "$KILL_LOG"; export KILL_FREES_PORT=0
MOVY_FORK_PORT_WAIT_SECS=2
set +e; legacy_fork_handover; F5RC=$?; set -e
MOVY_FORK_PORT_WAIT_SECS=30
[ "$F5RC" -ne 0 ] || fail "F5: belegter Port haette hart fehlschlagen muessen (rc=0)"
grep -q "kill -TERM 4242" "$KILL_LOG" || fail "F5: korrekter Legacy-Fork wurde nicht per TERM beendet"
ok "F5: korrekter Fork per TERM beendet; Port bleibt belegt -> hartes Fehlschlagen"

echo "=== F6: korrekter Legacy-Fork wird per TERM beendet, Port wird frei ==="
export KILL_FREES_PORT=1
: > "$KILL_LOG"
set +e; legacy_fork_handover; F6RC=$?; set -e
export KILL_FREES_PORT=0
[ "$F6RC" -eq 0 ] || fail "F6: Handover des korrekten Forks haette OK sein muessen"
grep -q "kill -TERM 4242" "$KILL_LOG" || fail "F6: kein kontrolliertes TERM"
if grep -q "kill -9" "$KILL_LOG" 2>/dev/null; then fail "F6: kill -9 wurde verwendet"; fi
ok "F6: nachgewiesener Legacy-Fork per TERM beendet; Port-frei erkannt"

echo "=== F7: inaktiver Unit-Start liefert Fehler (kein Exit 0) ==="
START_RESULTS=""
echo failed > "$IS_ACTIVE_FILE"
set +e; start_unit_verified "shadow-fi-a.service"; F7RC=$?; set -e
[ "$F7RC" -ne 0 ] || fail "F7: inaktive Unit haette nonzero liefern muessen"
echo active > "$IS_ACTIVE_FILE"
START_RESULTS=""
set +e; start_unit_verified "shadow-fi-a.service"; F7OKRC=$?; set -e
[ "$F7OKRC" -eq 0 ] || fail "F7: aktive Unit haette OK liefern muessen"
grep -q "systemctl start shadow-fi-a.service" "$SYSTEMCTL_LOG" || fail "F7: systemctl start wurde nicht ausgefuehrt"
ok "F7: inaktive Unit -> Fehler; aktive Unit -> OK (is-active verifiziert)"

echo "=== F7b: Loopback-Listener-Verifikation ==="
: > "$SS_STATE"
set +e; movy_fork_listener_ok; F7LRC=$?; set -e
[ "$F7LRC" -ne 0 ] || fail "F7b: fehlender Listener haette fehlschlagen muessen"
echo 'LISTEN 0 128 127.0.0.1:9002 0.0.0.0:*' > "$SS_STATE"
movy_fork_listener_ok || fail "F7b: vorhandener Loopback-Listener nicht erkannt"
ok "F7b: Loopback-Listener-Verifikation (127.0.0.1:9002) greift"

echo "=== F8: begrenztes Listener-Polling; Unit-Fehler => SOFORT-Abbruch ==="
# F8a: Unit bereits failed -> sofortiger Abbruch, KEIN einziges sleep
echo failed > "$MOVY_UNIT_ACTIVE_FILE"
: > "$SS_STATE"; : > "$SLEEP_LOG"
MOVY_FORK_PORT_WAIT_SECS=5
set +e; movy_fork_listener_wait; F8ARC=$?; set -e
[ "$F8ARC" -ne 0 ] || fail "F8a: fehlgeschlagene Unit haette fehlschlagen muessen"
[ ! -s "$SLEEP_LOG" ] || fail "F8a: bei fehlgeschlagener Unit wurde gewartet statt sofort abzubrechen"
# F8b: Unit aktiv, Listener erscheint nie -> genau N sleeps, dann Fehler
echo active > "$MOVY_UNIT_ACTIVE_FILE"
: > "$SLEEP_LOG"
MOVY_FORK_PORT_WAIT_SECS=3
set +e; movy_fork_listener_wait; F8BRC=$?; set -e
[ "$F8BRC" -ne 0 ] || fail "F8b: fehlender Listener haette fehlschlagen muessen"
[ "$(wc -l < "$SLEEP_LOG")" = "3" ] || fail "F8b: Warten nicht begrenzt (sleeps=$(wc -l < "$SLEEP_LOG"), erwartet 3)"
# F8c: Unit aktiv, Listener vorhanden -> OK ohne jedes Warten
echo 'LISTEN 0 128 127.0.0.1:9002 0.0.0.0:*' > "$SS_STATE"
: > "$SLEEP_LOG"
movy_fork_listener_wait || fail "F8c: vorhandener Listener nicht erkannt"
[ ! -s "$SLEEP_LOG" ] || fail "F8c: bei vorhandenem Listener wurde unnoetig gewartet"
# F8d: Unit verlaesst 'active' NACH dem 2. sleep -> SOFORT-Abbruch (nicht 5 warten)
: > "$SS_STATE"; : > "$SLEEP_LOG"
echo active > "$MOVY_UNIT_ACTIVE_FILE"
export SLEEP_FLIP_AFTER=2 SLEEP_FLIP_STATE=failed
MOVY_FORK_PORT_WAIT_SECS=5
set +e; movy_fork_listener_wait; F8DRC=$?; set -e
export SLEEP_FLIP_AFTER=""
[ "$F8DRC" -ne 0 ] || fail "F8d: Unit-Fehler waehrend des Pollens haette fehlschlagen muessen"
[ "$(wc -l < "$SLEEP_LOG")" = "2" ] || fail "F8d: kein SOFORT-Abbruch bei Unit-Fehler (sleeps=$(wc -l < "$SLEEP_LOG"), erwartet 2)"
MOVY_FORK_PORT_WAIT_SECS=30
ok "F8: Listener begrenzt gepollt; Unit-Fehler bricht sofort ab"

echo "=== F9: Readback-Note: 9002-Claim NUR nach echter Listener-Verifikation ==="
MOVY_FORK_LISTENER_VERIFIED=0
NOTE_NOFORK="$(start_readback_note)"
if printf '%s' "$NOTE_NOFORK" | grep -q "127.0.0.1:9002 verified"; then
  fail "F9: Note ohne Fork-Unit/Verifikation duerfte 127.0.0.1:9002 nicht als verified ausweisen"
fi
printf '%s' "$NOTE_NOFORK" | grep -q "no 127.0.0.1:9002 listener claim" || fail "F9: Note ohne Fork-Unit verschweigt den Verzicht nicht"
MOVY_FORK_LISTENER_VERIFIED=1
NOTE_VERIFIED="$(start_readback_note)"
printf '%s' "$NOTE_VERIFIED" | grep -q "127.0.0.1:9002 verified" || fail "F9: Note nach echter Verifikation ohne 9002-Claim"
ok "F9: 127.0.0.1:9002-Claim nur nach tatsaechlicher Listener-Verifikation"

echo "=== F10: bereits systemd-manageder Fork bleibt laufen (KEIN TERM) ==="
MOVY_FORK_PORT_WAIT_SECS=2
echo active > "$MOVY_UNIT_ACTIVE_FILE"
echo 'LISTEN 0 128 127.0.0.1:9002 0.0.0.0:* users:(("sui-fork",pid=4242,fd=9))' > "$SS_STATE"
: > "$KILL_LOG"; : > "$SLEEP_LOG"; : > "$SYSTEMCTL_LOG"
set +e; legacy_fork_handover; F10ARC=$?; set -e
[ "$F10ARC" -eq 0 ] || fail "F10a: systemd-managed Fork haette laufen bleiben muessen (rc=0)"
[ ! -s "$KILL_LOG" ] || fail "F10a: systemd-managed Fork wurde dennoch TERM-signaled"
grep -q "is-active shadow-movy-fork-9002.service" "$SYSTEMCTL_LOG" || fail "F10a: Unit-Zustand (is-active) wurde nicht geprueft"
# F10b: Unit aktiv, aber kein Listener -> hart fehlschlagen (kein TERM, kein false OK)
: > "$SS_STATE"
: > "$KILL_LOG"; : > "$SLEEP_LOG"
set +e; legacy_fork_handover; F10BRC=$?; set -e
[ "$F10BRC" -ne 0 ] || fail "F10b: aktive Unit ohne Listener haette hart fehlschlagen muessen"
[ ! -s "$KILL_LOG" ] || fail "F10b: trotz Fehlschlag wurde ein TERM gesendet"
[ "$(wc -l < "$SLEEP_LOG")" = "2" ] || fail "F10b: Listener-Poll nicht begrenzt (sleeps=$(wc -l < "$SLEEP_LOG"))"
MOVY_FORK_PORT_WAIT_SECS=30
echo inactive > "$MOVY_UNIT_ACTIVE_FILE"
ok "F10: systemd-managed Fork bleibt laufen; aktive Unit ohne Listener -> Fehler"

echo "=== F11: Identitaet nur bei exakten Option/Wert-PAAREN (--checkpoint <wert>) ==="
rm -rf "$SB/proc"; mkdir -p "$SB/proc/4242"
echo "/srv/shadow/tools/sui/extract-mainnet-v1.85.2/sui-fork" > "$SB/proc/4242/exe.target"
echo "Name: sui-fork" > "$SB/proc/4242/status"
echo "Uid: $AZUID $AZUID $AZUID $AZUID" >> "$SB/proc/4242/status"
# F11a: --checkpoint 99999999; erwarteter Wert steht space-delimited nur als
# Wert einer ANDEREN Option in der cmdline -> KEIN Nachweis, kein TERM
echo "/srv/shadow/tools/sui/extract-mainnet-v1.85.2/sui-fork start --network mainnet --checkpoint 99999999 --from-checkpoint 341905794 --rpc-addr 127.0.0.1:9002" > "$SB/proc/4242/cmdline"
echo 'LISTEN 0 128 127.0.0.1:9002 0.0.0.0:* users:(("sui-fork",pid=4242,fd=9))' > "$SS_STATE"
: > "$KILL_LOG"
set +e; pid_identity_proven 4242; F11ARC=$?; set -e
[ "$F11ARC" -ne 0 ] || fail "F11a: falscher --checkpoint-Wert (erwarteter Wert nur als Wert einer anderen Option) ist KEIN Identitaetsnachweis"
set +e; legacy_fork_handover; F11A2RC=$?; set -e
[ "$F11A2RC" -ne 0 ] || fail "F11a: Handover haette hart fehlschlagen muessen"
[ ! -s "$KILL_LOG" ] || fail "F11a: nicht paar-konformer Fork wurde dennoch TERM-signaled"
# F11b: korrekte Paare + zusaetzliche Option (--data-dir) -> Nachweis OK
echo "/srv/shadow/tools/sui/extract-mainnet-v1.85.2/sui-fork start --network mainnet --checkpoint 341905794 --data-dir /srv/shadow/runs/legacy-fork-data --rpc-addr 127.0.0.1:9002" > "$SB/proc/4242/cmdline"
pid_identity_proven 4242 || fail "F11b: korrekter Legacy-Fork (mit zusaetzlicher Option --data-dir) nicht nachgewiesen"
# F11c: --rpc-addr 0.0.0.0:9002; erwarteter Wert steht nur als Wert einer
# ANDEREN Option in der cmdline -> KEIN Nachweis
echo "/srv/shadow/tools/sui/extract-mainnet-v1.85.2/sui-fork start --network mainnet --checkpoint 341905794 --rpc-addr 0.0.0.0:9002 --admin-rpc 127.0.0.1:9002" > "$SB/proc/4242/cmdline"
set +e; pid_identity_proven 4242; F11CRC=$?; set -e
[ "$F11CRC" -ne 0 ] || fail "F11c: falscher --rpc-addr-Wert ist KEIN Identitaetsnachweis"
# F11d: Gleichheits-Form --checkpoint=341905794 ist nicht die nachgewiesene Aufrufform
echo "/srv/shadow/tools/sui/extract-mainnet-v1.85.2/sui-fork start --network mainnet --checkpoint=341905794 --rpc-addr 127.0.0.1:9002" > "$SB/proc/4242/cmdline"
set +e; pid_identity_proven 4242; F11DRC=$?; set -e
[ "$F11DRC" -ne 0 ] || fail "F11d: --checkpoint=341905794 (Gleichheits-Form) ist nicht die nachgewiesene Aufrufform"
ok "F11: Identitaet nur bei exakten Option/Wert-Paaren (--checkpoint <wert>)"

echo "=== F12: ss-Messfehler wird NIE als 'Port frei' gewertet (fail-closed) ==="
echo inactive > "$MOVY_UNIT_ACTIVE_FILE"
MOVY_FORK_PORT_WAIT_SECS=2
export SS_FAIL=1
: > "$KILL_LOG"
set +e; port_9002_pids >/dev/null 2>&1; F12ARC=$?; set -e
[ "$F12ARC" -ne 0 ] || fail "F12a: ss-Messfehler haette Exit != 0 liefern muessen (nicht 'Port frei')"
set +e; legacy_fork_handover; F12BRC=$?; set -e
[ "$F12BRC" -ne 0 ] || fail "F12b: ss-Messfehler im Handover haette hart fehlschlagen muessen"
[ ! -s "$KILL_LOG" ] || fail "F12b: bei ss-Messfehler wurde dennoch ein TERM gesendet"
set +e; movy_fork_listener_ok; F12CRC=$?; set -e
[ "$F12CRC" -ne 0 ] || fail "F12c: ss-Messfehler darf keinen Listener-Erfolg liefern"
# F12d: Unit aktiv (systemd-managed) + ss-Messfehler -> fail-closed, kein TERM
echo active > "$MOVY_UNIT_ACTIVE_FILE"
: > "$KILL_LOG"
set +e; legacy_fork_handover; F12DRC=$?; set -e
[ "$F12DRC" -ne 0 ] || fail "F12d: aktive Unit + ss-Messfehler haette fehlschlagen muessen (Listener unverifizierbar)"
[ ! -s "$KILL_LOG" ] || fail "F12d: bei ss-Messfehler wurde dennoch ein TERM gesendet"
export SS_FAIL=0
echo inactive > "$MOVY_UNIT_ACTIVE_FILE"
MOVY_FORK_PORT_WAIT_SECS=30
ok "F12: ss-Messfehler -> hartes Fehlschlagen (nie 'Port frei', nie Listener-Claim)"

echo "FAULT-HARNESS ALL-OK"
"""


class CanonicalRootConfigTest(unittest.TestCase):
    def test_environments_block(self):
        d = _load(ENV_JSON)
        self.assertIn(TASK_BLOCK, d)
        block = d[TASK_BLOCK]
        self.assertEqual(block["task_id"], "ERSIN5-CANONICAL-ROOT-DEPLOY")
        for key, value in CANONICAL.items():
            self.assertEqual(block["canonical_root"][key], value, key)
        self.assertIn("ONLY as a compatibility symlink", block["canonical_root"]["compat_symlink_rule"])
        self.assertIn("never a second canonical root", block["canonical_root"]["compat_symlink_rule"])
        self.assertTrue(block["live_prod_head"].startswith(LIVE))
        self.assertTrue(block["deployment_candidate"].startswith(CAND))
        self.assertIn("NOT deployed", block["deployment_candidate"])
        self.assertTrue(block["deployment_status"].startswith("NOT_DEPLOYED"))
        self.assertTrue(block["integration_candidate_head"].startswith(INTEGRATION))
        self.assertIn(CAND, block["integration_candidate_head"])
        self.assertIn("NOT deployed", block["integration_candidate_head"])
        self.assertEqual(len(block["apply_gates"]), 3)
        self.assertIn("0 PARALLAX", block["role_units"]["basis"])
        self.assertEqual(set(block["role_units"]["vm1"]), VM1_UNITS)
        self.assertEqual(set(block["role_units"]["vm2"]), VM2_UNITS)

    def test_environments_planes_live_head(self):
        d = _load(ENV_JSON)
        planes = d["planes"]
        for plane in ("PRODUCTION_AZURE_PRIMARY", "PRODUCTION_AZURE_SECONDARY"):
            self.assertTrue(planes[plane]["verified_commit"].startswith(LIVE), plane)
            self.assertNotIn("ABSENT, T6 pending", planes[plane]["operational_status"])
            self.assertIn(LIVE, planes[plane]["operational_status"])

    def test_azure_targets_block_and_pointers(self):
        d = _load(AZ_JSON)
        self.assertIn(TASK_BLOCK, d)
        block = d[TASK_BLOCK]
        for key, value in CANONICAL.items():
            self.assertEqual(block["canonical_root"][key], value, key)
        self.assertTrue(block["live_prod_head"].startswith(LIVE))
        self.assertTrue(block["deployment_candidate"].startswith(CAND))
        self.assertTrue(block["deployment_status"].startswith("NOT_DEPLOYED"))
        self.assertIn("role_units", block["role_units_ssot"])
        self.assertTrue(block["integration_candidate_head"].startswith(INTEGRATION))
        self.assertEqual(len(block["apply_gates"]), 3)
        self.assertEqual(block["remotes"]["origin"], "https://github.com/SHADOWBASAR/Shadow1.git")
        self.assertEqual(block["remotes"]["gitlab"], "https://gitlab.com/shadow7780953/Shadow1.git")
        self.assertEqual(block["remotes"]["azure"], "https://dev.azure.com/basarersin5/shadow/_git/shadow")
        # active pointers superseded honestly
        self.assertTrue(d["source_revision"].startswith(LIVE))
        self.assertIn(CAND, d["source_revision"])
        self.assertIn("NOT deployed", d["source_revision"])
        self.assertIn("NOT_DEPLOYED", d["status"])
        self.assertEqual(d["openclaw_worktree_head"], MAINWT)
        self.assertTrue(d["integration_candidate_head"].startswith(INTEGRATION))
        self.assertIn(CAND, d["integration_candidate_head"])
        self.assertIn("NOT deployed", d["integration_candidate_head"])
        self.assertTrue(d["vm"]["verified_commit"].startswith(LIVE))
        self.assertTrue(d["heavy_verifier_vm"]["verified_commit"].startswith(LIVE))
        self.assertIn("LIVE_PKG164", d["vm"]["application_state"])
        self.assertIn("LIVE_PKG164", d["heavy_verifier_vm"]["application_state"])
        old = block["superseded_active_values_2026_12_31"]
        self.assertTrue(old["source_revision"].startswith("0625aec3"))
        self.assertTrue(old["openclaw_worktree_head"].startswith("0625aec3"))

    def test_azure_targets_isolation_and_units(self):
        d = _load(AZ_JSON)
        layers = d["isolation_layers"]
        self.assertEqual(layers["repo_root"], "/srv/shadow/prod/repo")
        self.assertEqual(layers["venv_root"], "/srv/shadow/prod/venv")
        self.assertEqual(layers["runtime_root"], "/srv/shadow/prod/runtime")
        self.assertEqual(layers["backups_root"], "/srv/shadow/prod/backups")
        self.assertIn("/srv/shadow/prod/venv", layers["venv_compat_symlink"])
        self.assertIn("never a second canonical root", layers["venv_compat_symlink"])
        rb = d["runtime_health"]["ersin5_canonical_root_deploy_readback_2026_12_31"]
        self.assertEqual(rb["vm2"]["prod_repo_head"], LIVE)
        self.assertEqual(rb["vm2"]["prod_repo_dirty_files"], 12)
        units = d["systemd_units"]
        self.assertEqual(len(units), 19)
        self.assertIn("shadow-parallax-9002.service", units)
        self.assertNotIn("neo4j.service", units)
        self.assertNotIn("sui-fork-9002.service", units)
        for u in units:
            self.assertTrue((SYSTEMD_DIR / u).is_file(), u)


class DeployScriptContractTest(unittest.TestCase):
    def setUp(self):
        self.t = _text(DEPLOY_SH)

    def test_safety_model(self):
        self.assertIn("set -euo pipefail", self.t)
        self.assertIn('MODE="dry-run"', self.t)
        self.assertIn('if [ "$APPLY" = "1" ]; then MODE="apply"; fi', self.t)
        self.assertIn('if [ "$START" = "1" ]; then MODE="start"; fi', self.t)
        self.assertIn("GETRENNTE Schritte", self.t)
        self.assertIn("--rollback", self.t)
        self.assertIn("DRY-RUN COMPLETE rc=0", self.t)
        self.assertIn('DEPLOY_RB_WOULD_MUTATE="false"', self.t)
        self.assertIn("emit_readback", self.t)
        self.assertIn("deploy-readback-", self.t)

    def test_remote_and_commit_selection(self):
        for url in (
            "https://github.com/SHADOWBASAR/Shadow1.git",
            "https://gitlab.com/shadow7780953/Shadow1.git",
            "https://dev.azure.com/basarersin5/shadow/_git/shadow",
        ):
            self.assertIn(url, self.t)
        self.assertIn('case "$1" in', self.t)
        self.assertIn("nicht den exakten Commit", self.t)
        self.assertIn('cat-file -e "$' + "{COMMIT}" + '^{commit}"', self.t)
        self.assertIn(CAND, self.t)

    def test_gates_owner_rules(self):
        self.assertIn('STAGING_ROOT="$' + "{STAGING_ROOT" + ':-/srv/shadow/staging}"', self.t)
        self.assertIn('CARGO_LOCK_FILE="$' + "{STAGING_ROOT}" + '/.ersin5-cargo.lock"', self.t)
        self.assertIn('flock "$' + "{CARGO_LOCK_FILE}" + '"', self.t)
        self.assertIn("CARGO_INCREMENTAL=0", self.t)
        self.assertIn("RUSTFLAGS='-C debuginfo=0'", self.t)
        self.assertIn("-j2", self.t)
        self.assertIn("bash -n", self.t)
        self.assertIn("tests/test_ersin5_canonical_root_deploy.py", self.t)
        self.assertIn("cargo check --workspace --locked -j2", self.t)

    def test_backup_before_mutation_order(self):
        apply_idx = self.t.index('sudo -n true || die "passwordless sudo')
        readback_idx = self.t.index("APPLY: VM1+VM2 readback gate")
        backup_idx = self.t.index("APPLY: Backup VOR jeder Mutation")
        gates_idx = self.t.index('log "APPLY: Gates im isolierten Staging"')
        promote_idx = self.t.index("if ! promote_repo; then")
        venv_idx = self.t.index("if ! install_canonical_venv; then")
        units_idx = self.t.index("if ! install_units; then")
        self.assertLess(apply_idx, readback_idx)
        self.assertLess(readback_idx, backup_idx)
        self.assertLess(backup_idx, gates_idx)
        self.assertLess(gates_idx, promote_idx)
        self.assertLess(promote_idx, venv_idx)
        self.assertLess(venv_idx, units_idx)

    def test_role_units_from_ssot_and_enable_not_start(self):
        self.assertIn("load_role_units", self.t)
        self.assertIn(TASK_BLOCK, self.t)
        self.assertIn('"$' + "{REPO_ROOT}" + '/scripts/monitoring/systemd/$' + "{u}" + '"', self.t)
        self.assertIn('sudo systemctl enable "$' + "{u}" + '"', self.t)
        self.assertIn("NICHT gestartet", self.t)
        self.assertIn('if [ "$MODE" = "start" ]; then', self.t)

    def test_venv_canonical_and_hash_locking(self):
        self.assertIn('VENV_ROOT="$' + "{SHADOW_ROOT}" + '/venv"', self.t)
        self.assertIn('VENV_COMPAT_LINK="/srv/shadow/venvs/shadow"', self.t)
        self.assertIn("enforce_compat_symlink", self.t)
        self.assertIn("--require-hashes", self.t)
        self.assertIn("not-supported-no-hashed-lockfile", self.t)
        self.assertIn("SHADOW_PIP_HASH_LOCKFILE", self.t)

    def test_fresh_clone_swap_dirty_preserve_and_readback_gate(self):
        self.assertIn("fresh-clone-swap", self.t)
        self.assertIn("SHADOW_DEPLOY_PROMOTE_MODE", self.t)
        self.assertIn("repo-preserved-dirty", self.t)
        self.assertIn("existing-clean", self.t)
        self.assertIn("Dirty-Preserve", self.t)
        self.assertNotIn("git clean", self.t)
        self.assertNotIn("git reset", self.t)
        self.assertNotIn("checkout -- .", self.t)
        self.assertIn("cross_vm_readback", self.t)
        self.assertIn("SHADOW_CROSS_NODE_SSH_KEY", self.t)
        self.assertIn("shadow_cross_node_ed25519", self.t)
        self.assertIn("10.41.1.4", self.t)
        self.assertIn("10.40.1.4", self.t)

    def test_backup_rollback_hardening_findings_1_2_3(self):
        t = _text(DEPLOY_SH)
        # Finding 1: MUTATED_REPO sofort nach preserve-mv, VOR dem fresh-mv
        i_preserve = t.index("MUTATED_REPO_PRESERVE=1")
        i_flag = t.index("MUTATED_REPO=1", i_preserve)
        i_swap = t.index('CLONE_MODE="fresh-clone-swap"')
        self.assertLess(i_preserve, i_flag)
        self.assertLess(i_flag, i_swap)
        self.assertIn("CodeRabbit-Finding 1", t)
        # Finding 2: Venv-VOLLBACKUP als tar.gz + vollstaendige Restaurierung
        self.assertIn("CodeRabbit-Finding 2", t)
        self.assertIn("canonical-venv.tar.gz", t)
        self.assertIn("compat-venv.tar.gz", t)
        self.assertIn("venv-VOLLBACKUP", t)
        # Finding 3: Enable-Zustaende erfassen + exakt restaurieren
        self.assertIn("CodeRabbit-Finding 3", t)
        self.assertIn("enable-states.tsv", t)
        self.assertIn("is-enabled", t)
        # Testability-Hooks (kein Gate, keine Abschwachung; Defaults kanonisch)
        self.assertIn("SHADOW_DEPLOY_SOURCE_ONLY", t)
        self.assertIn("SHADOW_DEPLOY_SYSTEMD_DIR", t)
        self.assertIn("/etc/systemd/system", t)

    def test_start_path_hardening_finding_6(self):
        t = _text(DEPLOY_SH)
        # Kontrollierter Legacy-Fork-Handover (Identitaet, nur TERM)
        self.assertIn("MOVY_FORK_UNIT", t)
        self.assertIn("MOVY_FORK_BIN", t)
        self.assertIn("/srv/shadow/tools/sui/extract-mainnet-v1.85.2/sui-fork", t)
        self.assertIn("legacy_fork_handover", t)
        self.assertIn("pid_identity_proven", t)
        self.assertIn("KILL_BIN", t)
        self.assertIn("SHADOW_DEPLOY_KILL_BIN", t)
        self.assertIn("/usr/bin/kill", t)
        self.assertIn('-TERM "${' + 'pid}"', t)
        self.assertNotIn('kill -9 "', t)
        self.assertNotIn("killall", t)
        self.assertNotIn("pkill", t)
        self.assertIn("SHADOW_DEPLOY_PROC_ROOT", t)
        # Strikte Unit-Start-Verifikation (Exit != 0 bei inaktiver Unit)
        self.assertIn("start_unit_verified", t)
        self.assertIn('if [ "${' + 'state}" != "active" ]', t)
        self.assertIn("no-loopback-listener", t)
        self.assertIn("127.0.0.1:9002", t)
        # Reihenfolge: Handover VOR Unit-Start, begrenztes Listener-Polling
        # NACH der Schleife (movy_fork_listener_wait ruft movy_fork_listener_ok)
        i_handover = t.index("legacy_fork_handover; then")
        i_loop = t.index('start_unit_verified "$u"')
        i_listener = t.index("if ! movy_fork_listener_wait; then")
        self.assertLess(i_handover, i_loop)
        self.assertLess(i_loop, i_listener)

    def test_start_path_hardening_review_2026_12_31(self):
        t = _text(DEPLOY_SH)
        # (1) begrenztes Listener-Polling nach dem Type=simple-Start mit
        # SOFORT-Abbruch, sobald die Unit 'active' verlaesst
        self.assertIn("movy_fork_listener_wait() {", t)
        self.assertIn("local waited=0 state", t)
        self.assertIn("if ! movy_fork_listener_wait; then", t)
        self.assertIn("SOFORT-Abbruch", t)
        # (2) 9002-Claim im Readback-Note NUR nach echter Listener-Verifikation
        self.assertIn("start_readback_note", t)
        self.assertIn("MOVY_FORK_LISTENER_VERIFIED", t)
        self.assertIn("no 127.0.0.1:9002 listener claim", t)
        # (3) bereits systemd-manageder Fork bleibt laufen (Listener statt TERM)
        self.assertIn('unit_state="$(systemctl is-active "${MOVY_FORK_UNIT}"', t)
        self.assertIn("KEIN TERM", t)
        # (4) Option/Wert-PAARE in pid_identity_proven
        self.assertIn('" --checkpoint ${MOVY_FORK_CHECKPOINT} "', t)
        self.assertIn('" --rpc-addr ${MOVY_FORK_RPC} "', t)
        # (5) ss-Messfehler fail-closed (nie 'Port frei')
        self.assertIn('if ! out="$(sudo ss -ltnp 2>/dev/null)"; then', t)
        self.assertIn('if ! out="$(sudo ss -ltn 2>/dev/null)"; then', t)

    @unittest.skipIf(not BASH_FUNCTIONAL, "bash not available/functional (native run on VM2 required)")
    def test_bash_syntax(self):
        for sh in (DEPLOY_SH, SETUP_VM1, SETUP_VM2):
            proc = subprocess.run(
                ["bash", "-n", str(sh)], capture_output=True, text=True, timeout=120
            )
            self.assertEqual(proc.returncode, 0, "bash -n failed for " + str(sh) + ": " + proc.stderr)


class SetupScriptsCanonicalTest(unittest.TestCase):
    def test_vm1_script(self):
        t = _text(SETUP_VM1)
        self.assertIn('SHADOW_ROOT="/srv/shadow/prod"', t)
        self.assertIn('REPO="$' + "{SHADOW_ROOT}" + '/repo"', t)
        self.assertIn('VENV_DIR="$' + "{SHADOW_ROOT}" + '/venv"', t)
        self.assertIn('VENV_COMPAT_LINK="/srv/shadow/venvs/shadow"', t)
        self.assertIn('ln -s "$' + "{VENV_DIR}" + '" "$' + "{VENV_COMPAT_LINK}" + '"', t)
        self.assertIn('RUN_ROOT="$' + "{SHADOW_ROOT}" + '/runtime/ersin5-vm1-movy"', t)
        self.assertIn('MOVY_CARGO_LOCK_SHA_EXPECTED="c6c4b9e08f8a83815d6650df82905bc624d1557acbb26f8f8a79c4e1e6f33a92"', t)
        self.assertIn('[[ -f "$' + "{REPO}" + '/pyproject.toml" ]]', t)
        self.assertNotIn('VENV_DIR="/srv/shadow/venvs/shadow"', t)
        self.assertNotIn("REPO=" + '"' + "/srv/shadow/staging/", t)
        self.assertIn('install "$' + "{PYBUILD_DIR}" + '[graph,test]"', t)
        self.assertNotIn("pip install -e ", t)
        # Finding 4: Guard vor Legacy-Migration (kanonischer Venv muss nutzbar sein)
        self.assertIn("'import sys; sys.exit(0)'", t)
        self.assertIn("SKIP compat symlink (kanonischer Venv", t)
        self.assertLess(
            t.index("'import sys; sys.exit(0)'"),
            t.index('ln -s "$' + "{VENV_DIR}" + '" "$' + "{VENV_COMPAT_LINK}" + '"'),
        )

    def test_vm2_script(self):
        t = _text(SETUP_VM2)
        self.assertIn('SHADOW_ROOT="/srv/shadow/prod"', t)
        self.assertIn('REPO="$' + "{SHADOW_ROOT}" + '/repo"', t)
        self.assertIn('VENV="$' + "{SHADOW_ROOT}" + '/venv"', t)
        self.assertIn('VENV_COMPAT_LINK="/srv/shadow/venvs/shadow"', t)
        self.assertIn('ln -s "$VENV" "$VENV_COMPAT_LINK"', t)
        self.assertIn('LOGDIR="$' + "{RUNTIME_DIR}" + '/setup-logs"', t)
        self.assertIn('BASE = "/srv/shadow/prod/runtime/setup-logs"', t)
        self.assertIn('"repo": "/srv/shadow/prod/repo"', t)
        self.assertIn('[[ ! -d "$REPO" ]]', t)
        self.assertNotIn('VENV="/srv/shadow/venvs/shadow"', t)
        self.assertNotIn("REPO=" + '"' + "/srv/shadow/staging/", t)
        self.assertIn('install "$' + 'PYBUILD_DIR' + '[graph,test]"', t)
        self.assertNotIn("pip install -e ", t)
        self.assertIn('SKRY_VENV="/srv/shadow/venvs/skry"', t)
        self.assertIn("KEIN zweiter kanonischer App-Venv", t)
        # Finding 4: Guard vor Legacy-Migration + ehrlicher Skip
        self.assertIn("'import sys; sys.exit(0)'", t)
        self.assertIn("SKIP: canonical venv", t)
        self.assertIn("left UNTOUCHED", t)


class SystemdUnitsCanonicalTest(unittest.TestCase):
    def test_units_canonical_paths(self):
        services = sorted(SYSTEMD_DIR.glob("*.service"))
        self.assertEqual(len(services), 15)  # 15 .service templates + 4 .timer templates = 19 canonical unit files
        for unit in services:
            t = _text(unit)
            self.assertNotIn("/srv/shadow/venvs/shadow", t)
            # Kommentare dokumentieren gemessene Legacy-Pfade (z. B. Movy-Fork-Data-Dir);
            # operative Zeilen muessen kanonisch unter /srv/shadow/prod liegen.
            active = "\n".join(l for l in t.splitlines() if not l.lstrip().startswith("#"))
            # Erlaubte /srv/shadow-Präfixe: prod (kanonischer App-Root), tools
            # (verifizierte Tool-Installs, z. B. sui-fork-Binary), ref (Read-only-Referenz).
            for m in re.finditer(r"/srv/shadow/(?!(prod|tools|ref)\b)", active):
                self.fail("non-canonical /srv/shadow path in " + unit.name)
            for line in t.splitlines():
                if line.startswith(("ExecStart=", "ExecStartPost=")) and "python3" in line:
                    self.assertIn("/srv/shadow/prod/venv/bin/python3", unit.name + ":" + line)

    def test_role_unit_files_exist(self):
        for u in sorted(VM1_UNITS | VM2_UNITS):
            self.assertTrue((SYSTEMD_DIR / u).is_file(), u)


class MovyForkContractTest(unittest.TestCase):
    def test_movy_fork_unit_dedicated_loopback(self):
        t = _text(SYSTEMD_DIR / "shadow-movy-fork-9002.service")
        self.assertIn("--rpc-addr 127.0.0.1:9002", t)
        self.assertNotIn("0.0.0.0", t)
        # KEIN PARALLAX-Name/Unit: keine Referenz auf parallax-Units; die
        # Owner-Entscheidung (VM1 = 0 PARALLAX) wird als Text dokumentiert.
        self.assertNotIn("shadow-parallax", t)
        self.assertIn("NOT PARALLAX", t)
        self.assertIn("/srv/shadow/tools/sui/extract-mainnet-v1.85.2/sui-fork", t)
        self.assertIn("--checkpoint 341905794", t)
        self.assertIn("--data-dir /srv/shadow/prod/movy-fork/9002", t)
        self.assertIn("/srv/shadow/runs/ersin5-vm1-runtime-20261229/fork-data", t)  # gemessener Legacy-Pfad dokumentiert
        self.assertIn("loopback", t)
        self.assertIn("WantedBy=multi-user.target", t)

    def test_orchestrator_rpc_consistency(self):
        t = _text(SYSTEMD_DIR / "shadow-movy-orchestrator.service")
        self.assertIn("Environment=SHADOW_MOVY_RPC=http://127.0.0.1:9002", t)
        self.assertIn("Environment=MOVY_SUI_RPC_URL=http://127.0.0.1:9002", t)
        self.assertIn("After=network-online.target shadow-movy-fork-9002.service", t)
        self.assertNotIn("10.40.1.4", t)  # keine VM2-Umleitung im Orchestrator


class RunbookFactsTest(unittest.TestCase):
    def test_runbook_documents_contract(self):
        t = _text(RUNBOOK)
        self.assertIn(LIVE, t)
        self.assertIn(CAND, t)
        self.assertIn(INTEGRATION, t)
        self.assertIn(MAINWT, t)
        self.assertIn("VM1 = 0 PARALLAX", t)
        self.assertIn("PARALLAX :9002/:9005/:9006 ausschließlich VM2", t)
        self.assertIn("Fresh-Clone-Swap", t)
        self.assertIn("Dirty Preserve", t)
        self.assertIn("SSH/IMDS/git", t)
        self.assertIn("Apply-Gates", t)
        self.assertIn("SHADOW_ROOT=/srv/shadow/prod", t)
        self.assertIn("/srv/shadow/prod/venv", t)
        self.assertIn("/srv/shadow/prod/backups", t)
        self.assertIn("deploy_ersin5_dual_vm.sh", t)
        self.assertIn("/srv/shadow/venvs/shadow", t)
        self.assertIn("Kompatibilit", t)
        self.assertIn("Dry-Run", t)
        self.assertIn("--apply", t)
        self.assertIn("--start", t)
        self.assertIn("--rollback", t)
        self.assertIn(".ersin5-cargo.lock", t)
        self.assertIn("nicht durchgef", t)


class FaultInjectionTests(unittest.TestCase):
    """Regression/Fault-Injection fuer die CodeRabbit-Findings 1-3 und die
    Start-Hardening-Fixes (2026-12-31): F1-F3 Backup/Rollback, F4-F7b
    Movy-Fork-Handover/Start-Vertrag, F8 begrenztes Listener-Polling mit
    Sofort-Abbruch bei fehlgeschlagener Unit, F9 ehrlicher Readback-Note,
    F10 systemd-managed Fork bleibt laufen, F11 exakte Option/Wert-Paare,
    F12 fail-closed ss-Messung.

    Der Harness laeuft nativ mit bash (VM2), ausschliesslich in einer
    mktemp-Sandbox (SHADOW_ROOT + SHADOW_DEPLOY_SYSTEMD_DIR + Stubs fuer
    sudo/systemctl/kill/ss/mv/id/sleep/readlink); das Deploy-Skript wird via
    SHADOW_DEPLOY_SOURCE_ONLY nur als Funktionsbibliothek gesourcet. Keine
    Produktivmutation.
    """

    @unittest.skipIf(not BASH_FUNCTIONAL, "bash not available/functional (native run on VM2 required)")
    def test_fault_injection_findings_1_2_3(self):
        with tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False, encoding="utf-8", newline="\n") as fh:
            fh.write(_FAULT_HARNESS)
            harness_path = fh.name
        try:
            env = dict(os.environ)
            env["DEPLOY_SCRIPT"] = str(DEPLOY_SH)
            proc = subprocess.run(["bash", harness_path], capture_output=True, text=True, timeout=900, env=env)
            self.assertEqual(proc.returncode, 0, "fault harness failed:\n" + proc.stdout + "\n--- stderr ---\n" + proc.stderr)
            for marker in (
                "FAULT-HARNESS OK: F1",
                "FAULT-HARNESS OK: F2",
                "FAULT-HARNESS OK: F3",
                "FAULT-HARNESS OK: F4",
                "FAULT-HARNESS OK: F4b",
                "FAULT-HARNESS OK: F5",
                "FAULT-HARNESS OK: F6",
                "FAULT-HARNESS OK: F7",
                "FAULT-HARNESS OK: F7b",
                "FAULT-HARNESS OK: F8",
                "FAULT-HARNESS OK: F9",
                "FAULT-HARNESS OK: F10",
                "FAULT-HARNESS OK: F11",
                "FAULT-HARNESS OK: F12",
                "FAULT-HARNESS ALL-OK",
            ):
                self.assertIn(marker, proc.stdout)
        finally:
            os.unlink(harness_path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
