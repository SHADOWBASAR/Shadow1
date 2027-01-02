#!/usr/bin/env bash
# =============================================================================
# backup_restore_ersinbasar_dual_vm.sh
# Backup- und isolierter Restore-Helfer fuer das Azure-Konto ersin-basar@web.de
# (EB-Konto; Tenant 889aa53a-c2a9-4f30-a2a0-3c9fe1308aeb) mit ZWEI aktivierten
# EB-Produktions-Subscriptions (Live-Readback 2026-12-31, read-only verifiziert):
#   * VM2-EB: Subscription ad8f4e0e-42ee-44cf-a9a6-1aa5c7d45edd, RG-SHADOW-PROD,
#     shadow-vm2-eb, vmId eda959be-64bd-4571-8073-65c806e7ba80,
#     Public 20.228.191.66 / Private 10.40.1.4, Standard_E8ds_v4, eastus,
#     OS-Disk shadow-vm2-os-512-ersinbasar, KEINE Data-Disks (beobachtet),
#     Baseline-Snapshot pre-eb-eb-vm2-20261231-01 (RG-SHADOW-PROD, Standard_LRS,
#     erstellt 2026-12-31T10:23:27Z).
#   * VM1-EB: Subscription 453156ba-f470-43af-a919-e7399ea17faa, RG-SHADOW-PROD,
#     shadow-vm1-eb, vmId b0385420-ad13-4781-9a2e-977db01d6e55,
#     Public 20.1.169.14 / Private 10.41.1.4, Standard_E8bds_v6, eastus2,
#     OS-Disk shadow-vm1-os-512-ersinbasar, KEINE Data-Disks (beobachtet),
#     Baseline-Snapshot pre-eb-eb-vm1-20261231-01 (RG-SHADOW-PROD, Standard_LRS,
#     erstellt 2026-12-31T10:23:28Z).
# Begleit-Runbook: docs/reports/2026-12-31-ersinbasar-full-recovery-runbook.md
#
# NICHT Produktion (per Name, vmId UND RG verweigert; NIEMALS Ziel irgendeines
# Modus): Restore-VM shadow-vm2-restore-pkg166 (vmId
# 822ac40b-b9ce-405e-891f-5dc0e5a3ccfa, RG RG-SHADOW-RESTORE-PKG166, eastus,
# Subscription 453156ba-...) sowie ALLE Ressourcen der alten Ersin5-/ersin3-/
# Rollback-Topologie. az account list zeigt fuer das Konto zusaetzlich fremde
# Subscriptions (u. a. die alte Ersin5 f0378b3f-..., ferner 3466fed0-... und
# f10fcdd1-...); zulaessige Ziele sind NUR die zwei EB-Subscriptions des
# Tenants 889aa53a-... (Allowlist + Tenant-Pruefung).
#
# SICHERHEITSMODELL (an scripts/ops/deploy_ersin5_dual_vm.sh angelehnt):
#   * DRY-RUN ist Default: Mutationsbefehle werden nur ausgegeben, nie ausgefuehrt.
#   * KEIN stiller Subscription-Default: --vm ist PFLICHT und akzeptiert NUR die
#     zwei bekannten EB-Produktions-VMs; die Subscription wird daraus abgeleitet
#     und auf Aktivitaet, Konto, Tenant und Allowlist geprueft; --subscription
#     kann zusaetzlich quergeprueft werden. Alte Ersin5-Subscription: blockiert.
#   * KEINE Annahme "genau eine VM": pro Lauf wird EXPLIZIT ausgewaehlt (--vm,
#     kommagetrennt 1..2 bekannte VMs zur SELBEN Subscription); alle weiteren
#     in der RG sichtbaren VMs (z. B. shadow-vm2-restore-pkg166) werden
#     ausdruecklich UEBERSPRUNGEN und nie angefasst.
#   * Backup (Snapshots JEDER OS-/Data-Disk + lokale Konfig-Exporte) laeuft NUR
#     mit --apply; die Quell-VM wird dabei nie gestoppt oder veraendert.
#   * Restore (Managed Disk aus Snapshot + isolierte Restore-VM) ist ein
#     SEPARATER Modus und laeuft NUR mit --restore --apply; niemals gegen die
#     Quell-RG, nie gegen RG-SHADOW-PROD und nie in die RG der existierenden
#     Restore-VM; vorhandene Ressourcen werden NIE ueberschrieben (Kollisions-
#     pruefung vor jeder Anlage; Abbruch statt Patch).
#   * Service-Start auf der Restore-VM ist ein SEPARATER Modus und laeuft NUR
#     mit --start --apply; verweigert Quell-RG, BEIDE Produktions-vmIds, die
#     Produktions-Namen, die beobachteten Produktions-Public-IPs, die Restore-VM
#     shadow-vm2-restore-pkg166 (Name + vmId + RG) und alte Ersin5-IPs; prueft
#     die IMDS-Identitaet vor dem Start.
#   * LOESCHT NIE und RESETTET NIE: kein Loeschen/Stoppen/Deallocaten von
#     VMs, Disks oder Snapshots, kein DB-/Graph-Reset, kein rm. Rollback =
#     manuelle Einzelschritte im Runbook (Abschnitt J).
#   * BENUTZT NIE alte Ersin5-/ersin3-/Rollback-/LAN-IPs: jede IP wird live
#     aus Azure aufgeloest und gegen eine Blocklist geprueft (BLOCKED_IPS).
#   * DRUCKT NIE Secrets: kein Key-Material, keine Tokens, keine
#     Connection-Strings. Nur oeffentliche Identifikatoren (Namen, IDs, IPs,
#     Key-PFADE). Exportdateien enthalten nur Ressourcen-Properties.
#   * Snapshots einer laufenden VM sind CRASH-CONSISTENT. App-Quiescence ist
#     NICHT nachgewiesen; das Skript stoppt deswegen NIE eine VM (optionaler
#     manueller Operator-Pfad im Runbook, Abschnitt B, mit Downtime).
#   * Git-Drift (Live-Readback 2026-12-31): VM1-EB laeuft Commit a749eb14,
#     VM2-EB laeuft Commit 0625aec3, beide mit fremden dirty Files. Finale
#     Release-Snapshots warten auf die Gates; dieses Skript erzeugt nur
#     Recovery-Snapshots und gibt KEINE Release-Freigabe.
#   * E2=0 / E3=0 / full_loop_accepted=false: nur Infrastruktur-Recovery,
#     KEINE Evidenz-Hochstufung, KEIN Production-GO.
#
# Usage:
#   bash scripts/ops/backup_restore_ersinbasar_dual_vm.sh --vm shadow-vm2-eb               # Dry-Run Backup-Plan VM2-EB
#   bash scripts/ops/backup_restore_ersinbasar_dual_vm.sh --vm shadow-vm1-eb               # Dry-Run Backup-Plan VM1-EB
#   bash scripts/ops/backup_restore_ersinbasar_dual_vm.sh --vm shadow-vm2-eb --apply       # Backup ausfuehren
#   bash scripts/ops/backup_restore_ersinbasar_dual_vm.sh --vm shadow-vm1-eb --restore --os-snapshot pre-eb-eb-vm1-20261231-01
#   bash scripts/ops/backup_restore_ersinbasar_dual_vm.sh --vm shadow-vm1-eb --restore --apply --os-snapshot pre-eb-eb-vm1-20261231-01 --ssh-source <CIDR>
#   bash scripts/ops/backup_restore_ersinbasar_dual_vm.sh --vm shadow-vm2-eb --start --restore-vm <name> --ssh-key <pfad>
#   bash scripts/ops/backup_restore_ersinbasar_dual_vm.sh --vm shadow-vm2-eb --start --apply --restore-vm <name> --ssh-key <pfad> [--services u1,u2]
#
# Exit: 0 ok | 2 Usage-Fehler | 1 sonst.
# =============================================================================
set -Eeuo pipefail

trap 'printf "[%s] ERROR: Unerwarteter Fehler in Zeile %s (Modus=%s, apply=%s)\n" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$LINENO" "${MODE:-?}" "${APPLY:-0}" >&2' ERR

# Git-Bash/MSYS-Schutz: Azure-Ressourcen-IDs beginnen mit '/subscriptions/...' und
# wuerden von der automatischen MSYS-Pfadkonvertierung fuer native Programme (az)
# zu Windows-Pfaden verstuemmelt (live beobachtet 2026-12-31: --ids-Queries
# liefen leer). Konvertierung fuer az-Kindprozesse deaktivieren (Linux: harmlos):
export MSYS_NO_PATHCONV=1
export MSYS2_ARG_CONV_EXCL='*'

# ---------------------------------------------------------------- Konstanten
EXPECTED_ACCOUNT="ersin-basar@web.de"
EXPECTED_TENANT="889aa53a-c2a9-4f30-a2a0-3c9fe1308aeb"
# Bekannte EB-Produktions-Subscriptions (Live-Readback 2026-12-31; Allowlist):
EB_SUB_VM2="ad8f4e0e-42ee-44cf-a9a6-1aa5c7d45edd"   # shadow-vm2-eb, eastus
EB_SUB_VM1="453156ba-f470-43af-a919-e7399ea17faa"   # shadow-vm1-eb, eastus2
KNOWN_EB_SUBSCRIPTIONS="$EB_SUB_VM2 $EB_SUB_VM1"
# Alte Ersin5-Subscription (AGENTS-Topologie 2026-12-29; live 2026-12-31 noch
# 'Enabled' sichtbar): BLOCKIERT, NIEMALS benutzen oder mutieren. Weitere fremde
# Subscriptions (3466fed0-..., f10fcdd1-...) sind nicht in der Allowlist und
# werden dadurch ebenfalls verweigert.
BLOCKED_SUBSCRIPTIONS="f0378b3f-2882-43e9-97ee-c07cd45d0ae6"
PROD_RG_DEFAULT="RG-SHADOW-PROD"

# Pro-VM Beobachtungen (Live-Readback 2026-12-31 bzw. G0-Manifest 2026-12-30).
# Nur Erwartungs-/Fallback-Anker: vmId wird hart geprueft; Region, Groesse und
# Disk-Namen werden live aus Azure aufgeloest.
VM2_EB="shadow-vm2-eb"
VM2_EB_ID="eda959be-64bd-4571-8073-65c806e7ba80"
VM2_EB_SIZE_OBSERVED="Standard_E8ds_v4"       # IMDS-gemessen 2026-12-30 (G0-Manifest)
VM2_EB_LOCATION_OBSERVED="eastus"             # live verifiziert 2026-12-31
VM2_EB_BASELINE="pre-eb-eb-vm2-20261231-01"   # Baseline; wird nie angefasst
VM1_EB="shadow-vm1-eb"
VM1_EB_ID="b0385420-ad13-4781-9a2e-977db01d6e55"
VM1_EB_SIZE_OBSERVED="Standard_E8bds_v6"      # Live-Readback 2026-12-31
VM1_EB_LOCATION_OBSERVED="eastus2"            # live verifiziert 2026-12-31
VM1_EB_BASELINE="pre-eb-eb-vm1-20261231-01"   # Baseline; wird nie angefasst
PROD_VM_NAMES="$VM2_EB $VM1_EB"
PROD_VM_IDS="$VM2_EB_ID $VM1_EB_ID"
PROD_PUBLIC_IPS_OBSERVED="20.228.191.66 20.1.169.14"   # zusaetzliche --start-Verweigerung
PROTECTED_SNAPSHOTS="$VM2_EB_BASELINE $VM1_EB_BASELINE"

# Nicht-Produktion (Subscription 453156ba-...): existierende Restore-VM samt
# eigener RG - NIEMALS Ziel von Backup/Restore/Start:
REFUSED_VM_NAMES="shadow-vm2-restore-pkg166"
REFUSED_VM_IDS="822ac40b-b9ce-405e-891f-5dc0e5a3ccfa"
REFUSED_RGS="RG-SHADOW-RESTORE-PKG166"

RESTORE_RG_DEFAULT="RG-SHADOW-RESTORE"
RESTORE_VNET_CIDR_DEFAULT="10.90.0.0/24"         # isoliert, KEIN Peering mit dem Prod-VNet
SSH_USER_DEFAULT="azureuser"
SSH_KEY_DOC_VM2="C:/Users/User/Downloads/shadowvm2_key.pem"   # dokumentiert fuer VM2-EB (Pfad, nie Inhalt)
SSH_KEY_DOC_VM1="(fuer VM1-EB nicht dokumentiert - vor Nutzung klaeren und --ssh-key explizit setzen)"
# Alte Ersin5-/ersin3-/Rollback-/LAN-Endpunkte: NIEMALS benutzen (Blocklist;
# Quellen: AGENTS-Topologie 2026-12-29, config/azure-targets.json historical_archive_nodes).
BLOCKED_IPS="20.7.147.218 20.84.49.17 57.162.26.130 135.222.208.253 192.168.178.36 192.168.178.61 20.121.136.17 172.191.172.47 20.83.33.78 20.91.202.61 40.90.237.97 20.55.83.42"

# ---------------------------------------------------------------- Zustand
APPLY=0
DO_RESTORE=0
DO_START=0
YES=0
SUBSCRIPTION_ARG=""
RG="$PROD_RG_DEFAULT"
VMS_ARG=""
RESTORE_RG="$RESTORE_RG_DEFAULT"
RESTORE_NAME_ARG=""
RESTORE_VM_ARG=""
OS_SNAPSHOT_ARG=""
SNAPSHOT_RG_ARG=""
RESTORE_VNET_CIDR="$RESTORE_VNET_CIDR_DEFAULT"
SSH_SOURCE=""
SSH_USER="$SSH_USER_DEFAULT"
SSH_KEY=""
VM_SIZE_ARG=""
SERVICES_ARG=""
DATA_SNAP_ARGS=()
SNAPSHOTS_CREATED=()
SNAPSHOT_COUNT=0
SUBSCRIPTION=""
SELECTED_SUB_EXPECTED=""
MODE="BACKUP"
STAMP="$(date -u +%Y%m%dT%H%MZ)"
BACKUP_DIR=""            # wird in guard_account gesetzt (inkl. Subscription-Kuerzel)
VMS_SELECTED=()          # kanonische Namen der gewaehlten EB-Produktions-VMs
AZBIN="$(command -v az 2>/dev/null || true)"
if [ -z "$AZBIN" ] && command -v az.cmd >/dev/null 2>&1; then AZBIN="$(command -v az.cmd)"; fi

# ---------------------------------------------------------------- Helfer
log()  { printf '[%s] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*"; }
warn() { printf '[%s] WARN: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" >&2; }
die()  { printf '[%s] ERROR: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" >&2; exit 1; }

usage() {
  cat <<'USAGE'
Usage: backup_restore_ersinbasar_dual_vm.sh [MODE] [OPTIONS]

Ziel-Auswahl (PFLICHT, kein stiller Default):
  --vm NAME                 EB-Produktions-VM: shadow-vm2-eb (Subscription
                            ad8f4e0e-42ee-44cf-a9a6-1aa5c7d45edd, eastus) oder
                            shadow-vm1-eb (Subscription
                            453156ba-f470-43af-a919-e7399ea17faa, eastus2);
                            Aliase vm2-eb/vm1-eb. Backup: kommagetrennte Liste
                            (1..2 VMs zur SELBEN Subscription). Restore/Start:
                            GENAU EINE VM. Andere VMs (z. B.
                            shadow-vm2-restore-pkg166, alte Ersin5-VMs) werden
                            VERWEIGERT.

Modi (Default: Backup-Plan):
  (keiner)   Backup: Inventar (read-only) + Snapshot-Plan je OS-/Data-Disk der
             gewaehlten VM(s) + lokale Konfig-Exporte (Dry-Run default)
  --restore  Restore: Managed Disk(s) aus Snapshot(s) + isolierte Restore-VM
             in einer separaten RG mit eigenem VNet/NSG (Dry-Run default)
  --start    Service-Start: shadow-* Units NUR auf der isolierten Restore-VM
             (Dry-Run default; verweigert Quell-RG, BEIDE Produktions-vmIds,
             Produktions-Namen/-Public-IPs und shadow-vm2-restore-pkg166)

Ausfuehrungs-Gating:
  (keiner)   DRY-RUN (Default): Mutationsbefehle werden nur ausgegeben
  --apply    Fuehrt den gewaehlten Modus wirklich aus (Backup/Restore/Start)
  --yes      Ueberspringt den interaktiven Bestaetigungs-Prompt (CI)

Backup-Optionen:
  --subscription ID         Quergepruefte Subscription (optional; muss zur
                            gewaehlten VM passen; KEIN Ersatz fuer --vm)
  --resource-group RG       Quell-RG (Default: RG-SHADOW-PROD)

Restore-Optionen:
  --os-snapshot NAME|ID     OS-Snapshot (PFLICHT bei --restore; Baselines:
                            pre-eb-eb-vm2-20261231-01 / pre-eb-eb-vm1-20261231-01)
  --data-snapshot NAME|ID   (wiederholbar) Data-Disk-Snapshots zum Restore+Attach
  --snapshot-rg RG          RG der Snapshots bei Namensangabe (Default: Quell-RG)
  --restore-rg RG           Ziel-RG der Restore-Artefakte (Default: RG-SHADOW-RESTORE;
                            muss sich von der Quell-RG unterscheiden; NIEMALS
                            RG-SHADOW-PROD oder RG-SHADOW-RESTORE-PKG166;
                            empfohlen: pro Restore-Lauf eigene RG, z. B.
                            RG-SHADOW-RESTORE-VM2EB-<stamp> bzw ...VM1EB-<stamp>)
  --restore-name NAME       Name der Restore-VM (Default: <quelle>-restore-<stamp>;
                            darf kein Produktions-/pkg166-Name sein)
  --restore-vm NAME         (bei --start) Name der Restore-VM (PFLICHT)
  --vm-size SIZE            VM-Groesse (Default: live von der Quell-VM, sonst
                            beobachtet: Standard_E8ds_v4 / Standard_E8bds_v6)
  --ssh-source CIDR         Operator-CIDR fuer die EINZIGE SSH-NSG-Regel der
                            Restore-VM (empfohlen; ohne sie bleibt das NSG deny-all)
  --restore-vnet-cidr CIDR  Restore-VNet-CIDR (Default: 10.90.0.0/24, kein Peering)

Start-Optionen:
  --services LISTE          Kommagetrennte systemd-Units (Default: per SSH
                            entdeckte shadow-* Units, read-only Discovery)
  --ssh-user USER           SSH-User (Default: azureuser)
  --ssh-key PFAD            SSH-Privatkey (PFLICHT bei --start; dokumentiert
                            fuer VM2-EB: C:/Users/User/Downloads/shadowvm2_key.pem;
                            fuer VM1-EB nicht dokumentiert - vor Nutzung klaeren;
                            der Key-Inhalt wird NIE ausgegeben)

Sicherheit (erzwungen):
  * --vm PFLICHT (kein stiller Subscription-Default); nur die zwei bekannten
    EB-Produktions-VMs; Subscription wird abgeleitet und verifiziert
    (Konto, Tenant, Allowlist; alte Ersin5-Subscription blockiert)
  * Dry-Run default; --apply fuer jede Mutation; --restore/--start getrennt
  * keinerlei Loesch-/Reset-/Stop-Befehle (VMs, Disks, Snapshots, DBs, Graphs)
  * ueberschreibt NIEMALS vorhandene Ressourcen (Kollisionspruefung, Abbruch)
  * Blocklist alter Ersin5-/ersin3-/LAN-IPs; alle IPs live aus Azure aufgeloest
  * Start verweigert beide Produktions-vmIds/-Namen/-Public-IPs und
    shadow-vm2-restore-pkg166 (Name, vmId, RG); IMDS-Check vor Service-Start
  * druckt nie Secrets (kein Key-Material, keine Tokens)
  * Snapshots laufender VMs sind crash-consistent (kein App-Quiescing bewiesen)
USAGE
}

# Anzeige-Helfer: AZ-Wrapper als vollstaendigen az-Aufruf anzeigen
disp() {
  local s="$*"
  case "$s" in
    "AZ "*) s="az --subscription ${SUBSCRIPTION:-<sub>} ${s#AZ }" ;;
  esac
  printf '%s' "$s"
}

# Mutation: nur mit --apply ausfuehren, sonst nur ausgeben (Dry-Run)
run_mut() {
  if [ "$APPLY" -eq 1 ]; then
    log "APPLY  : $(disp "$@")"
    "$@"
  else
    log "DRY-RUN: $(disp "$@")"
  fi
}

# Lokaler Export: nur mit --apply schreiben; Best-Effort (kein Abbruch)
save_out() {
  local out="$1"; shift
  if [ "$APPLY" -eq 1 ]; then
    log "APPLY  : $(disp "$@") > $out"
    mkdir -p "$(dirname "$out")"
    if ! "$@" > "$out"; then
      warn "Export fehlgeschlagen (Datei evtl. unvollstaendig): $(disp "$@")"
    fi
  else
    log "DRY-RUN: $(disp "$@") > $out"
  fi
}

# az-Wrapper: haengt die verifizierte Subscription an jeden Ressourcen-Befehl
AZ() { "$AZBIN" "$@" --subscription "$SUBSCRIPTION"; }

# Kollisions-Schutz: niemals vorhandene Ressourcen ueberschreiben (read-only Check)
require_absent() {
  local what="$1"; shift
  if AZ "$@" --query name -o tsv >/dev/null 2>&1; then
    die "$what existiert bereits - dieses Skript ueberschreibt NIEMALS vorhandene Ressourcen; eigene --restore-rg/--restore-name pro Restore-Lauf verwenden"
  fi
}

# Legacy-IP-Schutz: verweigert alte Ersin5-/ersin3-/LAN-Endpunkte
check_ip_allowed() {
  local ip="$1"
  [ -n "$ip" ] || return 0
  case " $BLOCKED_IPS " in
    *" $ip "*) die "Verweigere alte Ersin5/ersin3/LAN-IP: $ip (Blocklist)" ;;
  esac
}

# Interaktive Bestaetigung fuer --apply (ueberspringbar mit --yes)
confirm_or_die() {
  local word="$1" answer
  [ "$YES" -eq 1 ] && return 0
  printf 'Bestaetige mit dem Wort %s (alles andere bricht ab): ' "\"$word\""
  read -r answer || die "Keine Eingabe moeglich (stdin geschlossen?) - abgebrochen; fuer CI --yes verwenden"
  [ "$answer" = "$word" ] || die "Keine Bestaetigung - abgebrochen (--yes ueberspringt diesen Prompt)"
}

# ------------------------------------------------- bekannte EB-VMs aufloesen
vm_canonical() {
  case "$1" in
    shadow-vm2-eb|vm2-eb) printf '%s\n' "$VM2_EB" ;;
    shadow-vm1-eb|vm1-eb) printf '%s\n' "$VM1_EB" ;;
    *) return 1 ;;
  esac
}
vm_sub_of()      { case "$1" in "$VM2_EB") printf '%s\n' "$EB_SUB_VM2" ;; "$VM1_EB") printf '%s\n' "$EB_SUB_VM1" ;; esac }
vm_id_of()       { case "$1" in "$VM2_EB") printf '%s\n' "$VM2_EB_ID" ;; "$VM1_EB") printf '%s\n' "$VM1_EB_ID" ;; esac }
vm_size_of()     { case "$1" in "$VM2_EB") printf '%s\n' "$VM2_EB_SIZE_OBSERVED" ;; "$VM1_EB") printf '%s\n' "$VM1_EB_SIZE_OBSERVED" ;; esac }
vm_location_of() { case "$1" in "$VM2_EB") printf '%s\n' "$VM2_EB_LOCATION_OBSERVED" ;; "$VM1_EB") printf '%s\n' "$VM1_EB_LOCATION_OBSERVED" ;; esac }
vm_baseline_of() { case "$1" in "$VM2_EB") printf '%s\n' "$VM2_EB_BASELINE" ;; "$VM1_EB") printf '%s\n' "$VM1_EB_BASELINE" ;; esac }

list_member() {  # list_member "<leerzeichen-getrennte Liste>" "<element>"
  case " $1 " in *" $2 "*) return 0 ;; *) return 1 ;; esac
}

refuse_unknown_vm() {
  local name="$1"
  if list_member "$REFUSED_VM_NAMES" "$name"; then
    die "VM '$name' ist NICHT Produktion (existierende Restore-VM, Subscription $EB_SUB_VM1) und wird VERWEIGERT - niemals Backup-/Restore-/Start-Ziel"
  fi
  die "Unbekannte VM '$name' - zulaessig sind NUR die bekannten EB-Produktions-VMs: $PROD_VM_NAMES (Aliase vm2-eb/vm1-eb); keine Annahme 'genau eine VM', kein stiller Subscription-Default"
}

# ---------------------------------------------------------------- Argumente
while [ $# -gt 0 ]; do
  case "$1" in
    --apply)             APPLY=1 ;;
    --restore)           DO_RESTORE=1 ;;
    --start)             DO_START=1 ;;
    --yes)               YES=1 ;;
    --subscription)      [ $# -ge 2 ] || die "--subscription benoetigt einen Wert"; SUBSCRIPTION_ARG="$2"; shift ;;
    --resource-group)    [ $# -ge 2 ] || die "--resource-group benoetigt einen Wert"; RG="$2"; shift ;;
    --vm)                [ $# -ge 2 ] || die "--vm benoetigt einen Wert"; VMS_ARG="$2"; shift ;;
    --os-snapshot)       [ $# -ge 2 ] || die "--os-snapshot benoetigt einen Wert"; OS_SNAPSHOT_ARG="$2"; shift ;;
    --data-snapshot)     [ $# -ge 2 ] || die "--data-snapshot benoetigt einen Wert"; DATA_SNAP_ARGS+=("$2"); shift ;;
    --snapshot-rg)       [ $# -ge 2 ] || die "--snapshot-rg benoetigt einen Wert"; SNAPSHOT_RG_ARG="$2"; shift ;;
    --restore-rg)        [ $# -ge 2 ] || die "--restore-rg benoetigt einen Wert"; RESTORE_RG="$2"; shift ;;
    --restore-name)      [ $# -ge 2 ] || die "--restore-name benoetigt einen Wert"; RESTORE_NAME_ARG="$2"; shift ;;
    --restore-vm)        [ $# -ge 2 ] || die "--restore-vm benoetigt einen Wert"; RESTORE_VM_ARG="$2"; shift ;;
    --restore-vnet-cidr) [ $# -ge 2 ] || die "--restore-vnet-cidr benoetigt einen Wert"; RESTORE_VNET_CIDR="$2"; shift ;;
    --ssh-source)        [ $# -ge 2 ] || die "--ssh-source benoetigt einen Wert"; SSH_SOURCE="$2"; shift ;;
    --ssh-user)          [ $# -ge 2 ] || die "--ssh-user benoetigt einen Wert"; SSH_USER="$2"; shift ;;
    --ssh-key)           [ $# -ge 2 ] || die "--ssh-key benoetigt einen Wert"; SSH_KEY="$2"; shift ;;
    --vm-size)           [ $# -ge 2 ] || die "--vm-size benoetigt einen Wert"; VM_SIZE_ARG="$2"; shift ;;
    --services)          [ $# -ge 2 ] || die "--services benoetigt einen Wert"; SERVICES_ARG="$2"; shift ;;
    -h|--help)           usage; exit 0 ;;
    *)                   usage; printf >&2 'Unbekanntes Argument: %s\n' "$1"; exit 2 ;;
  esac
  shift
done

# ---------------------------------------------------------------- Ziel-Auswahl validieren
if [ "$DO_RESTORE" -eq 1 ] && [ "$DO_START" -eq 1 ]; then
  die "--restore und --start sind SEPARATE Schritte; bitte einzeln ausfuehren"
fi
if [ "$DO_RESTORE" -eq 1 ]; then
  MODE="RESTORE"
elif [ "$DO_START" -eq 1 ]; then
  MODE="START"
fi

if [ -z "$VMS_ARG" ]; then
  usage
  printf >&2 '\nERROR: --vm ist PFLICHT (kein stiller Subscription-Default); zulaessig: %s\n' "$PROD_VM_NAMES"
  exit 2
fi

IFS=',' read -r -a _raw_vms <<< "$VMS_ARG"
for _v in "${_raw_vms[@]}"; do
  _v="$(printf '%s' "$_v" | tr -d '[:space:]')"
  [ -n "$_v" ] || continue
  if ! _c="$(vm_canonical "$_v")"; then
    refuse_unknown_vm "$_v"
  fi
  if list_member "${VMS_SELECTED[*]-}" "$_c"; then
    die "VM '$_c' wurde mehrfach in --vm angegeben"
  fi
  VMS_SELECTED+=("$_c")
done
if [ "${#VMS_SELECTED[@]}" -lt 1 ]; then
  usage
  printf >&2 '\nERROR: --vm enthaelt keine gueltige VM (zulaessig: %s)\n' "$PROD_VM_NAMES"
  exit 2
fi

# Alle gewaehlten VMs muessen zur SELBEN Subscription gehoeren (ein Lauf = eine Subscription)
SELECTED_SUB_EXPECTED="$(vm_sub_of "${VMS_SELECTED[0]}")"
for _v in "${VMS_SELECTED[@]}"; do
  [ "$(vm_sub_of "$_v")" = "$SELECTED_SUB_EXPECTED" ] || die "Gemischte Subscriptions in --vm nicht zulaessig (ein Lauf = eine Subscription): ${VMS_SELECTED[*]}"
done

if [ "$MODE" = "RESTORE" ] || [ "$MODE" = "START" ]; then
  [ "${#VMS_SELECTED[@]}" -eq 1 ] || die "Modus $MODE unterstuetzt GENAU EINE Quell-/Kontext-VM (--vm); nur Backup erlaubt mehrere"
fi

# ---------------------------------------------------------------- Guards
guard_account() {
  [ -n "$AZBIN" ] || die "az (Azure CLI) nicht im PATH gefunden"
  command -v ssh >/dev/null 2>&1 || die "ssh nicht im PATH gefunden"
  local acct subs sub_tenant want
  want="$SELECTED_SUB_EXPECTED"
  acct="$("$AZBIN" account show --query user.name -o tsv 2>/dev/null || true)"
  [ -n "$acct" ] || die "Nicht bei Azure CLI eingeloggt (zuerst: az login)"
  [ "$acct" = "$EXPECTED_ACCOUNT" ] || die "CLI-Konto ist '$acct', erwartet wird '$EXPECTED_ACCOUNT' - abgebrochen"
  # Allowlist: nur die zwei bekannten EB-Produktions-Subscriptions:
  list_member "$KNOWN_EB_SUBSCRIPTIONS" "$want" || die "Subscription '$want' ist keine der beobachteten EB-Produktions-Subscriptions ($KNOWN_EB_SUBSCRIPTIONS) - abgebrochen"
  # Alte Ersin5-Subscription ist blockiert (NIEMALS mutieren):
  if list_member "$BLOCKED_SUBSCRIPTIONS" "$want"; then
    die "Alte Ersin5-Subscription '$want' ist BLOCKIERT - niemals benutzen oder mutieren"
  fi
  # --subscription (falls angegeben) muss zur gewaehlten VM passen:
  if [ -n "$SUBSCRIPTION_ARG" ] && [ "$SUBSCRIPTION_ARG" != "$want" ]; then
    die "--subscription '$SUBSCRIPTION_ARG' passt nicht zur gewaehlten VM (erwartet: $want) - abgebrochen"
  fi
  # Gewaehlte Subscription muss fuer dieses Konto aktiv sichtbar sein:
  subs="$("$AZBIN" account list --query "[?state=='Enabled'].id" -o tsv 2>/dev/null || true)"
  printf '%s\n' "$subs" | grep -qx "$want" || die "Subscription $want ist fuer $EXPECTED_ACCOUNT nicht als aktiv sichtbar (az account list) - abgebrochen"
  # Tenant der gewaehlten Subscription muss der EB-Tenant sein:
  sub_tenant="$("$AZBIN" account list --query "[?id=='$want'].tenantId" -o tsv 2>/dev/null | sed '/^$/d' | head -n 1 || true)"
  [ -n "$sub_tenant" ] || die "Tenant der Subscription $want nicht ermittelbar"
  [ "$sub_tenant" = "$EXPECTED_TENANT" ] || die "Tenant der Subscription ist '$sub_tenant', erwartet: '$EXPECTED_TENANT' (altes/anderes Konto?) - abgebrochen"
  SUBSCRIPTION="$want"
  BACKUP_DIR="backup-ersinbasar-$(printf '%s' "$SUBSCRIPTION" | cut -c1-8)-${STAMP}"
  log "Konto OK: $acct | Subscription: $SUBSCRIPTION | Tenant: $sub_tenant"
  log "Ziel-VM(s): ${VMS_SELECTED[*]} | Modus: $MODE | Nicht-Produktion (VERWEIGERT): $REFUSED_VM_NAMES"
}

# ---------------------------------------------------------------- Backup
backup_one_vm() {
  local vm="$1"
  local vmid_expected vmid vmsize_expected vmsize osdisk snapname nicid pipid subnetid vnetname
  vmid_expected="$(vm_id_of "$vm")"
  vmsize_expected="$(vm_size_of "$vm")"
  AZ vm show -g "$RG" -n "$vm" --query name -o tsv >/dev/null 2>&1 || die "VM '$vm' nicht in RG '$RG' (Subscription $SUBSCRIPTION) gefunden"
  vmid="$(AZ vm show -g "$RG" -n "$vm" --query vmId -o tsv)"
  [ "$vmid" = "$vmid_expected" ] || die "VM '$vm': vmId ist '$vmid', erwartet '$vmid_expected' (Live-Readback 2026-12-31) - Name recycelt/falsche Subscription? Abgebrochen"
  vmsize="$(AZ vm show -g "$RG" -n "$vm" --query hardwareProfile.vmSize -o tsv)"
  if [ -n "$vmsize_expected" ] && [ "$vmsize" != "$vmsize_expected" ]; then
    warn "VM '$vm': vmSize '$vmsize' weicht vom beobachteten '$vmsize_expected' ab (Resize? dokumentieren)"
  fi
  osdisk="$(AZ vm show -g "$RG" -n "$vm" --query 'storageProfile.osDisk.name' -o tsv)"
  if [ -z "$osdisk" ] || [ "$osdisk" = "None" ]; then die "VM $vm: keine OS-Disk gefunden"; fi
  log "VM $vm: vmId=$vmid size=$vmsize osDisk=$osdisk (Baseline: $(vm_baseline_of "$vm"))"
  # Hinweis: Snapshots der laufenden VM sind crash-consistent (kein Quiescing).
  snapname="${vm}-os-${STAMP}"
  run_mut AZ snapshot create -g "$RG" -n "$snapname" --source "$osdisk" --sku Standard_ZRS
  SNAPSHOTS_CREATED+=("$snapname")
  SNAPSHOT_COUNT=$((SNAPSHOT_COUNT + 1))
  local datadisks=() dname
  mapfile -t datadisks < <(AZ vm show -g "$RG" -n "$vm" --query 'storageProfile.dataDisks[].name' -o tsv 2>/dev/null || true)
  for dname in ${datadisks[@]+"${datadisks[@]}"}; do
    [ -n "$dname" ] || continue
    snapname="${vm}-data-${dname}-${STAMP}"
    run_mut AZ snapshot create -g "$RG" -n "$snapname" --source "$dname" --sku Standard_ZRS
    SNAPSHOTS_CREATED+=("$snapname")
    SNAPSHOT_COUNT=$((SNAPSHOT_COUNT + 1))
  done
  # Konfig- und Netzwerk-Exporte (lokal; nur mit --apply geschrieben)
  save_out "$BACKUP_DIR/vm-${vm}.json" AZ vm show -g "$RG" -n "$vm" -o json
  save_out "$BACKUP_DIR/vm-${vm}-instanceview.json" AZ vm show -d -g "$RG" -n "$vm" -o json
  nicid="$(AZ vm show -g "$RG" -n "$vm" --query 'networkProfile.networkInterfaces[0].id' -o tsv)"
  if [ -n "$nicid" ] && [ "$nicid" != "None" ]; then
    save_out "$BACKUP_DIR/nic-${vm}.json" AZ network nic show --ids "$nicid" -o json
    pipid="$(AZ network nic show --ids "$nicid" --query 'ipConfigurations[0].publicIPAddress.id' -o tsv 2>/dev/null || true)"
    if [ -n "$pipid" ] && [ "$pipid" != "None" ]; then
      save_out "$BACKUP_DIR/publicip-${vm}.json" AZ network public-ip show --ids "$pipid" -o json
    fi
    subnetid="$(AZ network nic show --ids "$nicid" --query 'ipConfigurations[0].subnet.id' -o tsv 2>/dev/null || true)"
    if [ -n "$subnetid" ] && [ "$subnetid" != "None" ]; then
      vnetname="$(printf '%s' "$subnetid" | sed -e 's|.*virtualNetworks/||' -e 's|/subnets/.*||')"
      save_out "$BACKUP_DIR/vnet-${vnetname}.json" AZ network vnet show -g "$RG" -n "$vnetname" -o json
    fi
  fi
  local nsgs=() nsg
  mapfile -t nsgs < <(AZ network nsg list -g "$RG" --query '[].name' -o tsv 2>/dev/null || true)
  for nsg in ${nsgs[@]+"${nsgs[@]}"}; do
    [ -n "$nsg" ] || continue
    save_out "$BACKUP_DIR/nsg-${nsg}.json" AZ network nsg show -g "$RG" -n "$nsg" -o json
  done
  save_out "$BACKUP_DIR/arm-${RG}.json" AZ group export --name "$RG"
}

backup_all() {
  local vm seen=() s
  log "Backup-Ziel: Subscription=$SUBSCRIPTION RG=$RG VMs=${VMS_SELECTED[*]} | Export-Ordner: $BACKUP_DIR"
  log "Inventar (read-only; ALLE VMs der RG werden angezeigt, verarbeitet werden NUR die gewaehlten):"
  AZ vm list -d -g "$RG" --query '[].{name:name,vmId:vmId,state:powerState,rg:resourceGroup}' -o table || true
  AZ disk list -g "$RG" --query '[].{name:name,sku:sku.name,gb:diskSizeGb}' -o table || true
  AZ snapshot list -g "$RG" --query '[].{name:name,created:timeCreated,gb:diskSizeGb,sku:sku.name}' -o table || true
  # Nicht gewaehlte VMs ausdruecklich UEBERSPRUNGEN (keine Annahme 'genau eine VM'):
  mapfile -t seen < <(AZ vm list -g "$RG" --query '[].name' -o tsv 2>/dev/null || true)
  for s in ${seen[@]+"${seen[@]}"}; do
    [ -n "$s" ] || continue
    if ! list_member "${VMS_SELECTED[*]}" "$s"; then
      warn "VM '$s' in RG '$RG' NICHT gewaehlt - UEBERSPRUNGEN (zulaessige Ziele sind NUR: $PROD_VM_NAMES; $REFUSED_VM_NAMES ist keine Produktion und bleibt unberuehrt)"
    fi
  done
  for vm in "${VMS_SELECTED[@]}"; do
    backup_one_vm "$vm"
  done
  if [ "$APPLY" -eq 1 ]; then
    mkdir -p "$BACKUP_DIR"
    printf 'snapshot_name\tsource_rg\tcreated_utc\n' > "$BACKUP_DIR/snapshot-manifest.tsv"
    local sn
    for sn in ${SNAPSHOTS_CREATED[@]+"${SNAPSHOTS_CREATED[@]}"}; do
      printf '%s\t%s\t%s\n' "$sn" "$RG" "$(date -u +%Y-%m-%dT%H:%M:%SZ)" >> "$BACKUP_DIR/snapshot-manifest.tsv"
    done
    if command -v sha256sum >/dev/null 2>&1; then
      sha256sum "$BACKUP_DIR"/*.json > "$BACKUP_DIR/SHA256SUMS.txt" 2>/dev/null || warn "sha256sum ueber Exporte fehlgeschlagen"
      log "Export-Pruefsummen: $BACKUP_DIR/SHA256SUMS.txt"
    fi
    log "Backup-Verzeichnis $BACKUP_DIR angelegt - BITTE ZWEI unabhaengige Kopien sichern"
  fi
  log "Backup-Modus abgeschlossen (apply=$APPLY, geplante/angelegte Snapshots: $SNAPSHOT_COUNT)"
}

# ---------------------------------------------------------------- Restore
restore_all() {
  local srcvm rvm snaprg vmsize vmsize_expected vmid_expected vmid loc snap_id os_disk_name disk_id nic_id
  local ds dname idx sid
  # --- Validierung & Aufloesung (alles read-only; VOR jeder Mutation) ---
  [ -n "$OS_SNAPSHOT_ARG" ] || die "--restore benoetigt --os-snapshot <name-oder-id> (siehe: az snapshot list; Baselines: $PROTECTED_SNAPSHOTS)"
  if [ "$RESTORE_RG" = "$RG" ]; then
    die "Restore-RG muss sich von der Quell-RG ($RG) unterscheiden (Isolation)"
  fi
  if [ "$RESTORE_RG" = "RG-SHADOW-PROD" ]; then
    die "Restore-RG darf NIEMALS RG-SHADOW-PROD sein (Produktion)"
  fi
  if list_member "$REFUSED_RGS" "$RESTORE_RG"; then
    die "Restore-RG '$RESTORE_RG' enthaelt die existierende Restore-VM $REFUSED_VM_NAMES (Nicht-Produktion) - NIEMALS als Restore-Ziel"
  fi
  snaprg="${SNAPSHOT_RG_ARG:-$RG}"
  srcvm="${VMS_SELECTED[0]}"
  vmid_expected="$(vm_id_of "$srcvm")"
  vmsize_expected="$(vm_size_of "$srcvm")"
  rvm="${RESTORE_NAME_ARG:-${srcvm}-restore-${STAMP}}"
  if list_member "$PROD_VM_NAMES" "$rvm" || list_member "$REFUSED_VM_NAMES" "$rvm"; then
    die "Restore-VM-Name '$rvm' ist gesperrt (Produktions-VM oder existierende Restore-VM $REFUSED_VM_NAMES) - eigenen --restore-name waehlen"
  fi
  if [[ "$OS_SNAPSHOT_ARG" == /* ]]; then
    snap_id="$OS_SNAPSHOT_ARG"
  else
    snap_id="$(AZ snapshot show -g "$snaprg" -n "$OS_SNAPSHOT_ARG" --query id -o tsv 2>/dev/null || true)"
    if [ -z "$snap_id" ] || [ "$snap_id" = "None" ]; then die "Snapshot '$OS_SNAPSHOT_ARG' nicht in RG '$snaprg' (Subscription $SUBSCRIPTION) gefunden"; fi
  fi
  # Quell-VM (falls noch vorhanden) live pruefen: vmId MUSS zum Live-Readback passen
  vmid="$(AZ vm show -g "$RG" -n "$srcvm" --query vmId -o tsv 2>/dev/null || true)"
  if [ -n "$vmid" ] && [ "$vmid" != "None" ]; then
    [ "$vmid" = "$vmid_expected" ] || die "Quell-VM '$srcvm': vmId ist '$vmid', erwartet '$vmid_expected' - abgebrochen"
  else
    warn "Quell-VM '$srcvm' nicht abfragbar - Restore allein aus dem Snapshot (Beobachtungen als Fallback)"
  fi
  # Region: live von der Quell-VM, sonst beobachtete Region (kein blindes Hardcoden)
  loc="$(AZ vm show -g "$RG" -n "$srcvm" --query location -o tsv 2>/dev/null || true)"
  if [ -z "$loc" ] || [ "$loc" = "None" ]; then
    loc="$(vm_location_of "$srcvm")"
    if [ -n "$loc" ]; then
      warn "Region der Quell-VM nicht live abfragbar - verwende beobachtete Region $loc (Live-Readback 2026-12-31)"
    else
      die "Region fuer '$srcvm' weder live aufloesbar noch beobachtet - Restore abgebrochen"
    fi
  fi
  if [ -n "$VM_SIZE_ARG" ]; then
    vmsize="$VM_SIZE_ARG"
  else
    vmsize="$(AZ vm show -g "$RG" -n "$srcvm" --query hardwareProfile.vmSize -o tsv 2>/dev/null || true)"
    if [ -z "$vmsize" ] || [ "$vmsize" = "None" ]; then
      warn "Quell-VM nicht abfragbar - verwende beobachtete Groesse $vmsize_expected (2026-12-31); bei Abweichung --vm-size setzen"
      vmsize="$vmsize_expected"
    fi
  fi
  os_disk_name="${srcvm}-os-restored-${STAMP}"
  # Data-Snapshots vorab aufloesen (read-only) und Ziel-Namen kollisionspruefen:
  local data_snap_ids=() data_disk_names=()
  idx=0
  for ds in ${DATA_SNAP_ARGS[@]+"${DATA_SNAP_ARGS[@]}"}; do
    [ -n "$ds" ] || continue
    idx=$((idx + 1))
    if [[ "$ds" == /* ]]; then
      data_snap_ids+=("$ds")
    else
      sid="$(AZ snapshot show -g "$snaprg" -n "$ds" --query id -o tsv 2>/dev/null || true)"
      if [ -z "$sid" ] || [ "$sid" = "None" ]; then die "Snapshot '$ds' nicht in RG '$snaprg' (Subscription $SUBSCRIPTION) gefunden"; fi
      data_snap_ids+=("$sid")
    fi
    dname="${srcvm}-data${idx}-restored-${STAMP}"
    require_absent "Restore-Data-Disk '$dname'" disk show -g "$RESTORE_RG" -n "$dname"
    data_disk_names+=("$dname")
  done
  log "Restore-Plan: Quelle=$srcvm (vmId $vmid_expected) | Snapshot=$OS_SNAPSHOT_ARG | Restore-VM=$rvm | Ziel-RG=$RESTORE_RG | Region=$loc | VNet=$RESTORE_VNET_CIDR (isoliert) | Data-Snapshots: $idx"
  # --- Kollisions-Schutz (read-only): vorhandene Ressourcen NIE ueberschreiben ---
  require_absent "Restore-VNet 'restore-vnet'" network vnet show -g "$RESTORE_RG" -n restore-vnet
  require_absent "Restore-NSG 'restore-nsg'" network nsg show -g "$RESTORE_RG" -n restore-nsg
  require_absent "Restore-OS-Disk '$os_disk_name'" disk show -g "$RESTORE_RG" -n "$os_disk_name"
  require_absent "Restore-Public-IP '${rvm}-pip'" network public-ip show -g "$RESTORE_RG" -n "${rvm}-pip"
  require_absent "Restore-NIC '${rvm}-nic'" network nic show -g "$RESTORE_RG" -n "${rvm}-nic"
  require_absent "Restore-VM '$rvm'" vm show -g "$RESTORE_RG" -n "$rvm"
  # --- Mutationen (nur mit --apply) ---
  # 1) Ziel-RG (nur anlegen, wenn sie fehlt; die Quell-RG wird nie angefasst)
  if AZ group show -n "$RESTORE_RG" --query name -o tsv >/dev/null 2>&1; then
    log "Restore-RG existiert bereits: $RESTORE_RG (es werden NUR neue Ressourcen angelegt)"
  else
    run_mut AZ group create -n "$RESTORE_RG" -l "$loc"
  fi
  # 2) Managed OS-Disk aus dem Snapshot (Groesse erbt vom Snapshot; 512 GiB -> P20)
  run_mut AZ disk create -g "$RESTORE_RG" -n "$os_disk_name" --source "$snap_id" --sku Premium_LRS
  # 3) Isoliertes Netz: eigenes VNet (KEIN Peering), NSG default-deny inbound,
  #    optionale EINZIGE SSH-Regel vom Operator-CIDR
  run_mut AZ network vnet create -g "$RESTORE_RG" -n restore-vnet --address-prefix "$RESTORE_VNET_CIDR" --subnet-name restore-subnet
  run_mut AZ network nsg create -g "$RESTORE_RG" -n restore-nsg
  if [ -n "$SSH_SOURCE" ]; then
    run_mut AZ network nsg rule create -g "$RESTORE_RG" --nsg-name restore-nsg -n allow-ssh-operator --priority 100 --access Allow --protocol Tcp --source-address-prefixes "$SSH_SOURCE" --destination-port-ranges 22
  else
    warn "Kein --ssh-source gesetzt: NSG bleibt inbound deny-all (SSH-Verifikation erst nach manueller Regel moeglich; Runbook Abschnitt E)"
  fi
  run_mut AZ network vnet subnet update -g "$RESTORE_RG" --vnet-name restore-vnet -n restore-subnet --network-security-group restore-nsg
  run_mut AZ network public-ip create -g "$RESTORE_RG" -n "${rvm}-pip" --sku Standard --allocation-method Static
  run_mut AZ network nic create -g "$RESTORE_RG" -n "${rvm}-nic" --vnet-name restore-vnet --subnet restore-subnet --public-ip-address "${rvm}-pip" --network-security-group restore-nsg
  # 4) Restore-VM AUSSCHLIESSLICH aus der wiederhergestellten OS-Disk
  #    (KEIN --image; NICHT an die Produktion attachen; Original-User/Keys
  #    liegen auf der Disk)
  disk_id="$(AZ disk show -g "$RESTORE_RG" -n "$os_disk_name" --query id -o tsv 2>/dev/null || true)"
  if [ -z "$disk_id" ] || [ "$disk_id" = "None" ]; then disk_id="<id-wird-bei-apply-aufgeloest:$os_disk_name>"; fi
  nic_id="$(AZ network nic show -g "$RESTORE_RG" -n "${rvm}-nic" --query id -o tsv 2>/dev/null || true)"
  if [ -z "$nic_id" ] || [ "$nic_id" = "None" ]; then nic_id="<id-wird-bei-apply-aufgeloest:${rvm}-nic>"; fi
  run_mut AZ vm create -g "$RESTORE_RG" -n "$rvm" --attach-os-disk "$disk_id" --os-type linux --size "$vmsize" --nics "$nic_id" --location "$loc" --tags purpose=ersinbasar-recovery-restore
  # 5) Optionale Data-Disks aus Snapshots (Stand 2026-12-31: keine vorhanden)
  idx=0
  for ds in ${DATA_SNAP_ARGS[@]+"${DATA_SNAP_ARGS[@]}"}; do
    [ -n "$ds" ] || continue
    idx=$((idx + 1))
    run_mut AZ disk create -g "$RESTORE_RG" -n "${data_disk_names[$((idx-1))]}" --source "${data_snap_ids[$((idx-1))]}" --sku Premium_LRS
    run_mut AZ vm disk attach -g "$RESTORE_RG" --vm-name "$rvm" --name "${data_disk_names[$((idx-1))]}"
  done
  log "Restore-Modus abgeschlossen (apply=$APPLY). Naechste Schritte (Runbook): F SSH/IMDS, G Git-Commit, H Graph-Manifest, I Service-Start NUR separat mit --start."
}

# ---------------------------------------------------------------- Service-Start
start_services() {
  local rg="$RESTORE_RG" vmid rip units_raw u imds_vmid imds_sub imds_rg p
  [ -n "$RESTORE_VM_ARG" ] || die "--start benoetigt --restore-vm <name-der-isolierten-restore-vm>"
  [ "$rg" != "$RG" ] || die "--start verweigert: Ziel-RG '$rg' ist die Quell-/Produktions-RG"
  if [ "$rg" = "RG-SHADOW-PROD" ]; then
    die "--start verweigert: Ziel-RG '$rg' ist eine Produktions-RG"
  fi
  if list_member "$REFUSED_RGS" "$rg"; then
    die "--start verweigert: Ziel-RG '$rg' gehoert zur existierenden Restore-VM $REFUSED_VM_NAMES (Nicht-Produktion, NIEMALS anfassen)"
  fi
  if list_member "$PROD_VM_NAMES" "$RESTORE_VM_ARG"; then
    die "--start verweigert: '$RESTORE_VM_ARG' ist ein PRODUKTIONS-VM-Name ($PROD_VM_NAMES)"
  fi
  if list_member "$REFUSED_VM_NAMES" "$RESTORE_VM_ARG"; then
    die "--start verweigert: '$RESTORE_VM_ARG' ist die existierende Restore-VM (Nicht-Produktion) und wird NIEMALS angefasst"
  fi
  [ -n "$SSH_KEY" ] || die "--start benoetigt --ssh-key <pfad> (dokumentiert fuer VM2-EB: $SSH_KEY_DOC_VM2; fuer VM1-EB: $SSH_KEY_DOC_VM1; Inhalt wird NIE ausgegeben)"
  [ -f "$SSH_KEY" ] || die "SSH-Key nicht gefunden: $SSH_KEY"
  vmid="$(AZ vm show -g "$rg" -n "$RESTORE_VM_ARG" --query vmId -o tsv 2>/dev/null || true)"
  if [ -z "$vmid" ] || [ "$vmid" = "None" ]; then die "Restore-VM '$RESTORE_VM_ARG' nicht in RG '$rg' (Subscription $SUBSCRIPTION) gefunden"; fi
  for p in $PROD_VM_IDS; do
    [ "$vmid" != "$p" ] || die "--start verweigert: Ziel-vmId entspricht einer PRODUKTIONS-vmId ($p)"
  done
  if list_member "$REFUSED_VM_IDS" "$vmid"; then
    die "--start verweigert: Ziel-vmId entspricht der Restore-VM $REFUSED_VM_NAMES (Nicht-Produktion)"
  fi
  rip="$(AZ vm show -d -g "$rg" -n "$RESTORE_VM_ARG" --query publicIps -o tsv)"
  if [ -z "$rip" ] || [ "$rip" = "None" ]; then die "Restore-VM hat keine Public-IP (NSG/pip pruefen; Runbook Abschnitt E)"; fi
  check_ip_allowed "$rip"
  for p in $PROD_PUBLIC_IPS_OBSERVED; do
    [ "$rip" != "$p" ] || die "--start verweigert: Ziel-IP $rip ist eine beobachtete PRODUKTIONS-Public-IP (Live-Readback 2026-12-31)"
  done
  log "Start-Ziel: $RESTORE_VM_ARG @ $rip (vmId=$vmid, RG=$rg, Subscription=$SUBSCRIPTION) - das ist NICHT die Produktion"

  local SSH_OPTS=(-o StrictHostKeyChecking=accept-new -o ConnectTimeout=20 -o BatchMode=yes -o IdentitiesOnly=yes -i "$SSH_KEY")

  # IMDS-Identitaet (read-only; laeuft in Dry-Run und Apply)
  imds_vmid="$(ssh "${SSH_OPTS[@]}" "$SSH_USER@$rip" 'curl -s -m 10 -H Metadata:true --noproxy "*" "http://169.254.169.254/metadata/instance/compute/vmId?api-version=2021-02-01&format=text"' 2>/dev/null || true)"
  imds_sub="$(ssh "${SSH_OPTS[@]}" "$SSH_USER@$rip" 'curl -s -m 10 -H Metadata:true --noproxy "*" "http://169.254.169.254/metadata/instance/compute/subscriptionId?api-version=2021-02-01&format=text"' 2>/dev/null || true)"
  imds_rg="$(ssh "${SSH_OPTS[@]}" "$SSH_USER@$rip" 'curl -s -m 10 -H Metadata:true --noproxy "*" "http://169.254.169.254/metadata/instance/compute/resourceGroupName?api-version=2021-02-01&format=text"' 2>/dev/null || true)"
  log "IMDS read-only: vmId=${imds_vmid:-<nicht-lesbar>} subscriptionId=${imds_sub:-<nicht-lesbar>} resourceGroup=${imds_rg:-<nicht-lesbar>}"
  if [ -n "$imds_vmid" ]; then
    for p in $PROD_VM_IDS; do
      [ "$imds_vmid" != "$p" ] || die "IMDS-vmId entspricht einer PRODUKTIONS-vmId ($p) - Start verweigert"
    done
    if list_member "$REFUSED_VM_IDS" "$imds_vmid"; then
      die "IMDS-vmId entspricht der Restore-VM $REFUSED_VM_NAMES (Nicht-Produktion) - Start verweigert"
    fi
  fi
  if [ -n "$imds_vmid" ] && [ "$imds_vmid" != "$vmid" ]; then
    warn "IMDS-vmId ($imds_vmid) weicht von az-vmId ($vmid) ab - bitte klaeren (Runbook Abschnitt F)"
  fi
  if [ -n "$imds_sub" ] && [ "$imds_sub" != "$SUBSCRIPTION" ]; then
    warn "IMDS-subscriptionId weicht von $SUBSCRIPTION ab - bitte klaeren (Runbook Abschnitt F)"
  fi

  # Discovery ist read-only und laeuft auch im Dry-Run
  log "Discovery (read-only): systemctl list-unit-files 'shadow-*'"
  units_raw="$(ssh "${SSH_OPTS[@]}" "$SSH_USER@$rip" 'systemctl list-unit-files "shadow-*" --no-legend --no-pager | awk "{print \$1}"' 2>/dev/null || true)"
  if [ -n "$units_raw" ]; then
    log "Gefundene Units:"
    printf '%s\n' "$units_raw" | sed 's/^/  /'
  else
    warn "Keine shadow-* Units per SSH entdeckt (SSH fehlgeschlagen oder keine Units installiert) - bitte --services explizit setzen"
  fi

  local units=()
  if [ -n "$SERVICES_ARG" ]; then
    IFS=',' read -r -a units <<< "$SERVICES_ARG"
  elif [ -n "$units_raw" ]; then
    mapfile -t units <<< "$units_raw"
  fi
  if [ "${#units[@]}" -eq 0 ]; then
    die "Keine Units zum Starten: --services explizit angeben oder SSH-Discovery sicherstellen"
  fi

  if [ "$APPLY" -eq 0 ]; then
    for u in ${units[@]+"${units[@]}"}; do
      [ -n "$u" ] || continue
      log "DRY-RUN: ssh $SSH_USER@$rip 'sudo systemctl start $u'"
      log "DRY-RUN: ssh $SSH_USER@$rip 'systemctl is-active $u'"
    done
    log "Start-Modus (Dry-Run) abgeschlossen - Ausfuehrung NUR mit --start --apply."
    return 0
  fi

  confirm_or_die "START"
  for u in ${units[@]+"${units[@]}"}; do
    [ -n "$u" ] || continue
    log "APPLY  : starte $u auf $rip (Restore-VM, NICHT die Produktion)"
    ssh "${SSH_OPTS[@]}" "$SSH_USER@$rip" "sudo systemctl start '$u'"
    ssh "${SSH_OPTS[@]}" "$SSH_USER@$rip" "systemctl is-active '$u' || true"
  done
  log "Service-Start abgeschlossen (Status siehe oben). Die Produktion wurde NICHT angefasst."
}

# ---------------------------------------------------------------- Main
guard_account
log "Modus: $MODE | apply=$APPLY | Quell-RG: $RG | Restore-RG: $RESTORE_RG | Subscription: $SUBSCRIPTION | Ziel-VM(s): ${VMS_SELECTED[*]}"
if [ "$APPLY" -eq 1 ] && [ "$MODE" != "START" ]; then
  confirm_or_die "$MODE"
fi
case "$MODE" in
  RESTORE) restore_all ;;
  START)   start_services ;;
  *)       backup_all ;;
esac
log "Fertig (Modus=$MODE, apply=$APPLY). Hinweis: dieses Skript hat NICHTS geloescht, gestoppt oder zurueckgesetzt und weder Produktion noch $REFUSED_VM_NAMES angefasst."
