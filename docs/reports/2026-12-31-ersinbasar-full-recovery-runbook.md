# Vollständiges Recovery-/Runbook — Azure-Konto ersin-basar@web.de (EB-Konto, BEIDE EB-Produktions-VMs)

**Datum:** 2026-12-31 (Europe/Berlin) · **Autor-Rolle:** shadow-gcp-operator (Collector-Subagent; Requester: agent:shadow-coordinator:main, webchat)
**Status:** READ-ONLY · Revision 2 (Dual-VM-Synchronisation) — keiner der mutierenden Befehle dieses Runbooks wurde bei Erstellung oder Synchronisation ausgeführt; NICHT committed, NICHT gepusht, KEIN --apply.
**Geltungsbereich:** ersin-basar@web.de · Tenant 889aa53a-c2a9-4f30-a2a0-3c9fe1308aeb · ZWEI EB-Produktions-Subscriptions: VM2-EB ad8f4e0e-42ee-44cf-a9a6-1aa5c7d45edd (RG-SHADOW-PROD, eastus) und VM1-EB 453156ba-f470-43af-a919-e7399ea17faa (RG-SHADOW-PROD, eastus2)
**Begleit-Skript:** scripts/ops/backup_restore_ersinbasar_dual_vm.sh (Default DRY-RUN; --vm PFLICHT; --apply für Backup; --restore/--start als separate Schritte)
**Evidenz-Status:** E2=0 · E3=0 · full_loop_accepted=false — dieses Paket ist KEINE Evidenz-Hochstufung und KEIN Production-GO.

> **Wichtig — Read-Only-Provenienz:** Bei Erstellung (2026-12-31, Revision 1) und bei dieser Synchronisation (Revision 2, 2026-12-31) wurden KEINE Azure-Ressourcen, VMs, Disks, Snapshots, Services, Credentials oder Produktionszustände verändert. Revision 2 schreibt ausschließlich diese Runbook-Datei; das Begleit-Skript (bereits auf Dual-VM aktualisiert) wurde ausschließlich gelesen. Alle Ist-Werte stammen aus read-only Quellen: CLI-Readback des Requesters (2026-12-31, beide EB-VMs, beide Subscriptions), Live-Readback des Git-Drifts beider VMs (2026-12-31), docs/reports/2026-12-30-g0-graph-data-manifest.json (IMDS MEASURED, Stand 2026-12-30, VM2-EB), config/azure-targets.json, docs/reports/2026-12-30-pkg163-backup-restore-inventory.json, docs/reports/2026-12-30-g0-freeze-manifest.json, Git-Inspektion des Freeze-Worktrees (bei Erstellung) und read-only Inspection des Begleit-Skripts.

> **Wichtig — Recovery- vs. Release-Snapshots:** Dieses Runbook/Skript erzeugt ausschließlich RECOVERY-Snapshots laufender VMs (crash-consistent, siehe Abschnitt 4) und stellt KEINE Release-Freigabe dar. Finale Release-Snapshots werden erst NACH Bestehen der Qualitätsgates erstellt (CodeRabbit + SonarQube + Azure DevOps parallel; kein Deploy bei rotem Gate). Bis dahin bleiben E2=0, E3=0 und full_loop_accepted=false unverändert.

> **Änderungsprotokoll Revision 2 (2026-12-31):** Angleichung an das aktualisierte Begleit-Skript und den Live-Readback beider EB-VMs: (1) zweite Produktions-VM/Subscription aufgenommen (VM1-EB, 453156ba-…, eastus2); (2) irreführende Aussagen "genau eine VM / eine aktive Subscription" entfernt; (3) alle Befehle auf beide Subscriptions/VMs erweitert, Restore PRO VM isoliert; (4) Git-Drift-Anker ergänzt (VM1-EB a749eb14, VM2-EB 0625aec3, je fremde dirty Files; KEIN Paritätsanspruch); (5) existierende Restore-VM shadow-vm2-restore-pkg166 als separate Nicht-Produktion dokumentiert; (6) Release-Snapshot-/Gate-Regel und Crash-Consistency-Grenzen verschärft; (7) keine alten Ersin5-IPs als Ziele (Blocklist unverändert).

Dieses Runbook schließt die Lücke "VM rebuild and restore runbook" aus docs/reports/2026-12-30-pkg163-backup-restore-inventory.json (missing_for_full_restore). Es füllt ausdrücklich NICHT die dort ebenfalls offenen Lücken (zentrales unveränderliches LAN-Release-Bundle, vollständige Binär-/Venv-Manifeste, ff/Jetson-SSH-Freigaben).

---

## 0. Sicherheitsmodell und Schnellübersicht

| Regel | Umsetzung |
|---|---|
| Produktion wird nie mutiert | Backup erzeugt nur NEUE Snapshots + lokale Exportdateien; optionaler Quiesce-Pfad (Abschnitt 4/B.x) ist explizit, manuell und mit Downtime deklariert |
| Restore ist komplett isoliert — PRO VM | Eigene Restore-RG je Lauf (empfohlen RG-SHADOW-RESTORE-VM2EB-<stamp> bzw. RG-SHADOW-RESTORE-VM1EB-<stamp>), eigenes VNet 10.90.0.0/24 ohne Peering, NSG default-deny inbound mit maximal EINER SSH-Regel vom Operator-CIDR; Restore läuft in der Subscription der jeweiligen Quell-VM |
| Service-Start ist ein separater Schritt | Abschnitt 11 bzw. Skript-Modus --start; verweigert Quell-RG, BEIDE Produktions-vmIds, die Produktions-Namen, die beobachteten Produktions-Public-IPs und shadow-vm2-restore-pkg166. **Execution-Korrektur 2027-01-01:** Bereits auf der Disk aktivierte Units starten beim ersten Restore-Boot automatisch; deshalb zuerst IMDS prüfen und diese Units auf der isolierten Restore-VM stoppen (Abschnitt 10A). |
| Nie löschen/resetten | Skript enthält keinerlei Lösch-/Stop-/Deallocate-/Reset-Befehle; Rollback/Retention (Abschnitte 12/13) sind manuelle Einzelschritte |
| Nie alte Ersin5-IPs | Blocklist (Abschnitt 1.3); alle IPs werden live aus Azure aufgelöst (az vm show -d), nie hardcodiert |
| Nie Secrets drucken | Nur öffentliche Identifikatoren; SSH-Key nur als PFAD; keine Key-Inhalte, Tokens, Connection-Strings |
| Ziel-Auswahl ohne stillen Default | --vm ist PFLICHT und akzeptiert NUR die zwei bekannten EB-Produktions-VMs (shadow-vm2-eb / shadow-vm1-eb); die Subscription wird daraus abgeleitet und gegen Konto, Tenant, Aktivität und Allowlist geprüft; alte Ersin5-Subscription f0378b3f-2882-43e9-97ee-c07cd45d0ae6 ist BLOCKIERT; fremde Subscriptions (u. a. 3466fed0-…, f10fcdd1-…) werden verweigert |
| Nicht-Produktion bleibt unberührt | Existierende Restore-VM shadow-vm2-restore-pkg166 (vmId 822ac40b-b9ce-405e-891f-5dc0e5a3ccfa, RG RG-SHADOW-RESTORE-PKG166, Subscription 453156ba-f470-43af-a919-e7399ea17faa) ist SEPARAT und NIEMALS Backup-/Restore-/Start-Ziel; ihre RG wird nie als Restore-Ziel verwendet |

Schritt↔Skript-Modus — je VM ein EIGENER Lauf (die beiden Produktions-VMs liegen in VERSCHIEDENEN Subscriptions; eine Mischung beider VMs in EINEM --vm-Lauf wird vom Skript verweigert):

| Runbook-Schritt | Skript-Aufruf (jeweils DRY-RUN default) |
|---|---|
| A Inventar VM2-EB | bash scripts/ops/backup_restore_ersinbasar_dual_vm.sh --vm shadow-vm2-eb |
| A Inventar VM1-EB | bash scripts/ops/backup_restore_ersinbasar_dual_vm.sh --vm shadow-vm1-eb |
| B+C Snapshots + Exporte VM2-EB | bash scripts/ops/backup_restore_ersinbasar_dual_vm.sh --vm shadow-vm2-eb --apply |
| B+C Snapshots + Exporte VM1-EB | bash scripts/ops/backup_restore_ersinbasar_dual_vm.sh --vm shadow-vm1-eb --apply |
| D+E Disk + Restore-VM VM2-EB | bash scripts/ops/backup_restore_ersinbasar_dual_vm.sh --vm shadow-vm2-eb --restore --apply --os-snapshot <name> [--ssh-source <cidr>] |
| D+E Disk + Restore-VM VM1-EB | bash scripts/ops/backup_restore_ersinbasar_dual_vm.sh --vm shadow-vm1-eb --restore --apply --os-snapshot <name> [--ssh-source <cidr>] |
| F+I SSH/IMDS + Service-Start VM2-EB | bash scripts/ops/backup_restore_ersinbasar_dual_vm.sh --vm shadow-vm2-eb --start [--apply] --restore-vm <name> --ssh-key <pfad> |
| F+I SSH/IMDS + Service-Start VM1-EB | bash scripts/ops/backup_restore_ersinbasar_dual_vm.sh --vm shadow-vm1-eb --start [--apply] --restore-vm <name> --ssh-key <pfad> |

---

## 1. Beobachtete Ist-Lage (2026-12-31)

### 1.1 Konto und Subscriptions

| Feld | Wert | Quelle |
|---|---|---|
| CLI-Konto | ersin-basar@web.de | Requester-CLI-Readback 2026-12-31 |
| Tenant | 889aa53a-c2a9-4f30-a2a0-3c9fe1308aeb | Requester-CLI-Readback; Skript-Guard |
| Subscription VM2-EB (Produktion) | ad8f4e0e-42ee-44cf-a9a6-1aa5c7d45edd (Enabled) | Requester-CLI-Readback; IMDS MEASURED (G0-Manifest) |
| Subscription VM1-EB (Produktion) | 453156ba-f470-43af-a919-e7399ea17faa (Enabled) | Requester-CLI-Readback 2026-12-31 |
| Resource Group (in BEIDEN Subscriptions) | RG-SHADOW-PROD | Requester-CLI-Readback |
| Region VM2-EB / VM1-EB | eastus / eastus2 | Requester-CLI-Readback; IMDS (VM2-EB) |
| Weitere sichtbare fremde Subscriptions | alte Ersin5 f0378b3f-2882-43e9-97ee-c07cd45d0ae6 (Enabled, BLOCKIERT) sowie 3466fed0-… und f10fcdd1-… | az account list; NIEMALS Ziele (Skript-Allowlist verweigert sie) |

### 1.2 Produktions-VMs (ZWEI beobachtet — je Subscription EINE)

| Feld | VM2-EB | VM1-EB |
|---|---|---|
| VM-Name | shadow-vm2-eb | shadow-vm1-eb |
| Subscription | ad8f4e0e-42ee-44cf-a9a6-1aa5c7d45edd | 453156ba-f470-43af-a919-e7399ea17faa |
| vmId | eda959be-64bd-4571-8073-65c806e7ba80 | b0385420-ad13-4781-9a2e-977db01d6e55 |
| Public IP | 20.228.191.66 | 20.1.169.14 |
| Private IP | 10.40.1.4 | 10.41.1.4 |
| vmSize | Standard_E8ds_v4 (IMDS-gemessen 2026-12-30) | Standard_E8bds_v6 (Live-Readback 2026-12-31) |
| Region | eastus | eastus2 |
| OS-Disk | shadow-vm2-os-512-ersinbasar (Premium_LRS, 512 GiB, single boot disk) | shadow-vm1-os-512-ersinbasar (512 GiB, single boot disk) |
| Data-Disks | KEINE (beobachtet 2026-12-31) | KEINE (beobachtet 2026-12-31) |
| Baseline-Snapshot | pre-eb-eb-vm2-20261231-01 (Standard_LRS, erstellt 2026-12-31T10:23:27Z; Inhalt nicht verifiziert) | pre-eb-eb-vm1-20261231-01 (Standard_LRS, erstellt 2026-12-31T10:23:28Z; Inhalt nicht verifiziert) |
| Git-Drift (Live-Readback 2026-12-31) | Commit 0625aec3, fremde dirty Files | Commit a749eb14, fremde dirty Files |
| SSH | azureuser + Key C:/Users/User/Downloads/shadowvm2_key.pem (für EB-VM2 gemessen) | azureuser + Key C:/Users/User/Downloads/vm2_key.pem (2027-01-01 per SSH + IMDS verifiziert) |

Ergänzende Beobachtungen:

- **VM2-EB (G0-Manifest, MEASURED 2026-12-30):** Ubuntu 24.04, Kernel 7.0.0-1027-azure, Hostname shadow-vm2; keine Data-Disks; kein /mnt/nvme-scratch, kein /srv/shadow/backups, kein data/knowledge_stores; asi_arch_memory.db in data/memory ABSENT (repo-Kopie vorhanden).
- **VM1-EB:** OS-/Kernel-/Hostname-Details und Memory-Bestand sind NICHT separat gemessen — bei einem Restore auf der Restore-VM messen (Schritte 8–10) und dokumentieren; KEINE Erwartungswerte erfinden.
- **Kanonische Pfade (Deploy-Konvention scripts/ops/deploy_ersin5_dual_vm.sh; auf VM2-EB gemessen):** SHADOW_ROOT=/srv/shadow/prod · repo=/srv/shadow/prod/repo · memory=/srv/shadow/prod/data/memory · venv-compat=/srv/shadow/venvs/shadow. Für VM1-EB bei Restore verifizieren.
- **Git-Parität:** Zwischen VM1-EB (a749eb14), VM2-EB (0625aec3) und dem Freeze-HEAD (ad1de7cad1e79cd825aa2c16e7bdd4df161ccc2b) besteht KEINE aktuelle Commit-Parität; beide VMs laufen mit fremden dirty Files (Details: Schritt 9, Limitation 4).

### 1.3 Gesperrte Legacy-Endpunkte und -Subscriptions (NIEMALS benutzen)

Alte Ersin5/ersin3/Rollback/LAN-Endpunkte (Quellen: AGENTS-Topologie 2026-12-29, config/azure-targets.json historical_archive_nodes) — das Skript verweigert diese IPs per Blocklist:

20.7.147.218 (Ersin5 VM1) · 20.84.49.17 (Ersin5 VM2) · 57.162.26.130 (ersin3 VM1) · 135.222.208.253 (ersin3 VM2) · 192.168.178.36 (Jetson) · 192.168.178.61 (LAN-PC) · 20.121.136.17 (Rollback-Origin) · 172.191.172.47 (Rollback, deallocated) · 20.83.33.78 · 20.91.202.61 · 40.90.237.97 · 20.55.83.42 (historisch, deallocated)

Blockierte Subscription: f0378b3f-2882-43e9-97ee-c07cd45d0ae6 (alte Ersin5; live 2026-12-31 noch Enabled sichtbar — NIEMALS benutzen oder mutieren). Weitere fremde Subscriptions (3466fed0-…, f10fcdd1-…) stehen NICHT in der Skript-Allowlist und werden verweigert.

Hinweis: Die Private IPs 10.40.1.4 (VM2-EB) und 10.41.1.4 (VM1-EB) sind zu ALT (Ersin5 VM2/VM1) identisch — sie gehören zu unterschiedlichen VNets/Subscriptions und werden deshalb NICHT blockiert; Verbindungsziele werden ausschließlich über live aufgelöste Public-IPs der Ziel-VM bestimmt.

### 1.4 Nicht-Produktion: existierende Restore-VM shadow-vm2-restore-pkg166 (SEPARAT — NIEMALS Ziel)

| Feld | Wert |
|---|---|
| VM-Name | shadow-vm2-restore-pkg166 |
| vmId | 822ac40b-b9ce-405e-891f-5dc0e5a3ccfa |
| Resource Group | RG-SHADOW-RESTORE-PKG166 |
| Subscription | 453156ba-f470-43af-a919-e7399ea17faa (VM1-EB-Subscription) |
| Region | eastus |

Diese VM ist eine SEPARATE, bereits existierende Ressource (PKG166) und KEIN Bestandteil der beiden EB-Produktions-VMs. Das Skript verweigert sie per Name, vmId UND RG in allen Modi; ihre RG ist nie Restore-Ziel; nicht gewählte VMs werden beim Backup ausdrücklich ÜBERSPRUNGEN.

---

## 2. Vorbedingungen

- [ ] Azure CLI (az) installiert und als ersin-basar@web.de eingeloggt (az login); BEIDE EB-Produktions-Subscriptions (ad8f4e0e-42ee-44cf-a9a6-1aa5c7d45edd und 453156ba-f470-43af-a919-e7399ea17faa) als Enabled sichtbar
- [ ] Ausführungsumgebung: Git Bash (C:/Program Files/Git/bin/bash.exe — WSL-bash ist auf diesem Host defekt, siehe Abschnitt 14); Skript/Runbook-Befehle vom Freeze-Worktree-Root ausführen
- [ ] SSH-Key VM2-EB: C:/Users/User/Downloads/shadowvm2_key.pem vorhanden und lesbar · SSH-Key VM1-EB: C:/Users/User/Downloads/vm2_key.pem (beide Windows-ACLs prüfen; Content NIEMALS ausgeben; VM1-Zuordnung 2027-01-01 per SSH + IMDS verifiziert)
- [ ] Operator-CIDR für die SSH-NSG-Regel festgelegt (z. B. eigene aktuelle IP /32)
- [ ] Lokaler Platz für Exporte JE Subscription (backup-ersinbasar-ad8f4e0e-<stamp> bzw. backup-ersinbasar-453156ba-<stamp>) und ZWEI unabhängige Sicherungskopien
- [ ] Owner-Freigabe/Single-Writer-Koordination für jeden mutierenden Schritt (B, D/E, I) PRO VM eingeholt; Claims gemäß docs/00-AGENT-COMMUNICATION.md beachtet
- [ ] Kosten/Quota grob geprüft — je Region: eastus (ZRS-Snapshot ~512 GiB, P20-Restore-Disk, E8ds_v4-Restore-VM) und eastus2 (ZRS-Snapshot ~512 GiB, P20-Restore-Disk, E8bds_v6-Restore-VM)

---

## 3. Schritt A — Inventar (nur lesend; BEIDE Subscriptions)

~~~bash
# A0 — Login und Konto-Verifikation (ERZWINGEN dieses Kontos)
az login
az account show --output table
az account list --output table
# Erwartet: user.name=ersin-basar@web.de, tenantId=889aa53a-c2a9-4f30-a2a0-3c9fe1308aeb.
# ZWEI EB-Produktions-Subscriptions muessen Enabled sein:
#   * ad8f4e0e-42ee-44cf-a9a6-1aa5c7d45edd  (VM2-EB, eastus)
#   * 453156ba-f470-43af-a919-e7399ea17faa  (VM1-EB, eastus2)
# Zusaetzlich sichtbare FREMDE Subscriptions (u. a. alte Ersin5
# f0378b3f-2882-43e9-97ee-c07cd45d0ae6, ferner 3466fed0-... und f10fcdd1-...)
# sind NIEMALS Ziele (Skript-Allowlist verweigert sie).
# Abweichendes CLI-Konto (z. B. basar.ersin5): STOPP.

SUB_VM2=ad8f4e0e-42ee-44cf-a9a6-1aa5c7d45edd   # VM2-EB (eastus)
SUB_VM1=453156ba-f470-43af-a919-e7399ea17faa   # VM1-EB (eastus2)
RG=RG-SHADOW-PROD
VM2=shadow-vm2-eb
VM1=shadow-vm1-eb
az account show --query "{name:user.name, id:id, tenant:tenantId}" --output table

# A1 — VMs je Subscription (erwartet: die jeweilige Produktions-VM; weitere VMs
#      dokumentieren, KEINE Annahmen; nicht gewaehlte VMs ueberspringt das Skript ausdruecklich):
az vm list -d --subscription "$SUB_VM2" --resource-group "$RG" --output table
az vm show -d --subscription "$SUB_VM2" --resource-group "$RG" --name "$VM2" --output json
az vm list -d --subscription "$SUB_VM1" --resource-group "$RG" --output table
az vm show -d --subscription "$SUB_VM1" --resource-group "$RG" --name "$VM1" --output json

# A2 — Identitaetsanker je VM notieren (fuer Schritt 8/11)
az vm show --subscription "$SUB_VM2" -g "$RG" -n "$VM2" --query vmId -o tsv
#   erwartet: eda959be-64bd-4571-8073-65c806e7ba80
az vm show --subscription "$SUB_VM2" -g "$RG" -n "$VM2" --query hardwareProfile.vmSize -o tsv
#   erwartet: Standard_E8ds_v4 (IMDS-gemessen 2026-12-30)
az vm show --subscription "$SUB_VM1" -g "$RG" -n "$VM1" --query vmId -o tsv
#   erwartet: b0385420-ad13-4781-9a2e-977db01d6e55
az vm show --subscription "$SUB_VM1" -g "$RG" -n "$VM1" --query hardwareProfile.vmSize -o tsv
#   erwartet: Standard_E8bds_v6 (Live-Readback 2026-12-31)

# A3 — Disks je Subscription (erwartet: jeweilige 512-GiB-OS-Disk, KEINE Data-Disks beobachtet)
az disk list --subscription "$SUB_VM2" --resource-group "$RG" --query "[].{name:name,sku:sku.name,gb:diskSizeGb,attachedTo:managedBy,state:diskState}" --output table
az disk list --subscription "$SUB_VM1" --resource-group "$RG" --query "[].{name:name,sku:sku.name,gb:diskSizeGb,attachedTo:managedBy,state:diskState}" --output table

# A4 — Snapshots je Subscription (erwartet u. a. die jeweilige Baseline)
az snapshot list --subscription "$SUB_VM2" --resource-group "$RG" --query "[].{name:name,created:timeCreated,gb:diskSizeGb,sku:sku.name}" --output table
#   erwartete Baseline: pre-eb-eb-vm2-20261231-01 (Standard_LRS, erstellt 2026-12-31T10:23:27Z)
az snapshot list --subscription "$SUB_VM1" --resource-group "$RG" --query "[].{name:name,created:timeCreated,gb:diskSizeGb,sku:sku.name}" --output table
#   erwartete Baseline: pre-eb-eb-vm1-20261231-01 (Standard_LRS, erstellt 2026-12-31T10:23:28Z)

# A5 — Netzwerk je Subscription
az network vnet list --subscription "$SUB_VM2" --resource-group "$RG" --output table
az network nic list --subscription "$SUB_VM2" --resource-group "$RG" --output table
az network public-ip list --subscription "$SUB_VM2" --resource-group "$RG" --query "[].{name:name,ip:ipAddress,method:publicIPAllocationMethod,sku:sku.name}" --output table
az network nsg list --subscription "$SUB_VM2" --resource-group "$RG" --output table
az network vnet list --subscription "$SUB_VM1" --resource-group "$RG" --output table
az network nic list --subscription "$SUB_VM1" --resource-group "$RG" --output table
az network public-ip list --subscription "$SUB_VM1" --resource-group "$RG" --query "[].{name:name,ip:ipAddress,method:publicIPAllocationMethod,sku:sku.name}" --output table
az network nsg list --subscription "$SUB_VM1" --resource-group "$RG" --output table

# A6 — Extensionen/Diagnose je VM (lesend)
az vm extension list --subscription "$SUB_VM2" --resource-group "$RG" --vm-name "$VM2" --output table
az vm show --subscription "$SUB_VM2" -g "$RG" -n "$VM2" --query diagnosticsProfile --output json
az vm extension list --subscription "$SUB_VM1" --resource-group "$RG" --vm-name "$VM1" --output table
az vm show --subscription "$SUB_VM1" -g "$RG" -n "$VM1" --query diagnosticsProfile --output json
~~~

Skript-Äquivalent (Inventar + Backup-Plan, read-only DRY-RUN): bash scripts/ops/backup_restore_ersinbasar_dual_vm.sh --vm shadow-vm2-eb bzw. --vm shadow-vm1-eb.

---

## 4. Schritt B — Snapshots JEDER OS-/Data-Disk BEIDER VMs (crash-consistent)

**Ehrliche Einordnung (Crash-Consistency-Grenze):** Azure-Snapshots einer laufenden VM sind crash-consistent. Ein app-level Quiescing (DB-Checkpoint, saubere Service-Stops) ist NICHT nachgewiesen. Pro VM werden alle Disks unmittelbar hintereinander (gleiche Minute) gesichert; ein atomarer Multi-Disk-Snapshot existiert in Azure nicht. Das Begleit-Skript nimmt Snapshots ausschließlich im laufenden Zustand (es stoppt NIEMALS eine VM). Ein Restore entspricht inhaltlich einem Zustand nach Stromausfall.

**Recovery- vs. Release-Snapshots:** Die hier erzeugten Snapshots sind RECOVERY-Snapshots. Finale Release-Snapshots werden erst NACH Bestehen der Gates erstellt (CodeRabbit/SonarQube/Azure DevOps parallel, kein Deploy bei rotem Gate) — nicht von diesem Runbook/Skript.

**Separation:** VM2-EB und VM1-EB liegen in verschiedenen Subscriptions → Backup je VM als EIGENER Lauf (gleicher STAMP erlaubt; Namen bleiben durch das VM-Präfix eindeutig).

~~~bash
STAMP=$(date -u +%Y%m%dT%H%MZ)

# --- VM2-EB (Subscription ad8f4e0e-42ee-44cf-a9a6-1aa5c7d45edd) ---
SUB=$SUB_VM2; VM=$VM2
OSDISK=$(az vm show --subscription "$SUB" -g "$RG" -n "$VM" --query "storageProfile.osDisk.name" -o tsv)
echo "OS-Disk: $OSDISK"    # erwartet: shadow-vm2-os-512-ersinbasar
az snapshot create --subscription "$SUB" -g "$RG" -n "${VM}-os-${STAMP}" --source "$OSDISK" --sku Standard_ZRS
for D in $(az vm show --subscription "$SUB" -g "$RG" -n "$VM" --query "storageProfile.dataDisks[].name" -o tsv); do
  [ -n "$D" ] || continue
  az snapshot create --subscription "$SUB" -g "$RG" -n "${VM}-data-${D}-${STAMP}" --source "$D" --sku Standard_ZRS
done

# --- VM1-EB (Subscription 453156ba-f470-43af-a919-e7399ea17faa) ---
SUB=$SUB_VM1; VM=$VM1
OSDISK=$(az vm show --subscription "$SUB" -g "$RG" -n "$VM" --query "storageProfile.osDisk.name" -o tsv)
echo "OS-Disk: $OSDISK"    # erwartet: shadow-vm1-os-512-ersinbasar
az snapshot create --subscription "$SUB" -g "$RG" -n "${VM}-os-${STAMP}" --source "$OSDISK" --sku Standard_ZRS
for D in $(az vm show --subscription "$SUB" -g "$RG" -n "$VM" --query "storageProfile.dataDisks[].name" -o tsv); do
  [ -n "$D" ] || continue
  az snapshot create --subscription "$SUB" -g "$RG" -n "${VM}-data-${D}-${STAMP}" --source "$D" --sku Standard_ZRS
done

# --- Verifikation BEIDER Subscriptions ---
az snapshot list --subscription "$SUB_VM2" -g "$RG" --query "[].{name:name,created:timeCreated,gb:diskSizeGb,sku:sku.name}" --output table
az snapshot list --subscription "$SUB_VM1" -g "$RG" --query "[].{name:name,created:timeCreated,gb:diskSizeGb,sku:sku.name}" --output table
~~~

Skript-Äquivalent: bash scripts/ops/backup_restore_ersinbasar_dual_vm.sh --vm shadow-vm2-eb --apply bzw. --vm shadow-vm1-eb --apply.

### B.x — OPTIONALER Quiesce-Pfad (EXPLIZIT, manuell, DOWNTIME — NICHT Teil des Skripts)

Nur nach Owner-Freigabe und mit dokumentierter Downtime, PRO VM einzeln. Achtung: auch dieser Weg beweist KEIN App-Quiescing (kein DB-Checkpoint-Nachweis), erzeugt aber einen saubereren Stillstand (keine laufenden Writer). Public-IP-Warnung: bei dynamischer IP-Allocation kann sich die Public-IP nach deallocate/start ändern (SKU/Methode vorher in A5 prüfen).

~~~bash
# >>> NUR nach Owner-Freigabe — DOWNTIME! (hier VM2-EB; VM1-EB analog mit SUB_VM1/VM1) <<<
az vm deallocate --subscription "$SUB_VM2" -g "$RG" -n "$VM2"
#   ... jetzt die B-Snapshots fuer VM2-EB ausfuehren ...
az vm start --subscription "$SUB_VM2" -g "$RG" -n "$VM2"
~~~

---

## 5. Schritt C — VM-/Netzwerk-Konfiguration exportieren (lokal; je Subscription ein Ordner)

Ordner-Namenskonvention wie Skript: backup-ersinbasar-<erste-8-zeichen-der-subscription>-<stamp> → backup-ersinbasar-ad8f4e0e-<stamp> (VM2-EB) bzw. backup-ersinbasar-453156ba-<stamp> (VM1-EB).

~~~bash
STAMP=$(date -u +%Y%m%dT%H%MZ)
RG=RG-SHADOW-PROD

export_vm_cfg() {   # $1=Subscription $2=VM-Name
  SUB="$1"; VM="$2"
  BK="backup-ersinbasar-$(printf '%s' "$SUB" | cut -c1-8)-${STAMP}"
  mkdir -p "$BK"
  az vm show --subscription "$SUB" -g "$RG" -n "$VM" -o json > "$BK/vm-${VM}.json"
  az vm show -d --subscription "$SUB" -g "$RG" -n "$VM" -o json > "$BK/vm-${VM}-instanceview.json"
  NIC=$(az vm show --subscription "$SUB" -g "$RG" -n "$VM" --query "networkProfile.networkInterfaces[0].id" -o tsv)
  az network nic show --subscription "$SUB" --ids "$NIC" -o json > "$BK/nic-${VM}.json"
  PIP_ID=$(az network nic show --subscription "$SUB" --ids "$NIC" --query "ipConfigurations[0].publicIPAddress.id" -o tsv)
  if [ -n "$PIP_ID" ] && [ "$PIP_ID" != "None" ]; then
    az network public-ip show --subscription "$SUB" --ids "$PIP_ID" -o json > "$BK/publicip-${VM}.json"
  fi
  SUBNET_ID=$(az network nic show --subscription "$SUB" --ids "$NIC" --query "ipConfigurations[0].subnet.id" -o tsv)
  VNET=$(printf '%s' "$SUBNET_ID" | sed -e 's|.*virtualNetworks/||' -e 's|/subnets/.*||')
  az network vnet show --subscription "$SUB" -g "$RG" -n "$VNET" -o json > "$BK/vnet-${VNET}.json"
  for NSG in $(az network nsg list --subscription "$SUB" -g "$RG" --query "[].name" -o tsv); do
    az network nsg show --subscription "$SUB" -g "$RG" -n "$NSG" -o json > "$BK/nsg-${NSG}.json"
  done
  az group export --subscription "$SUB" --name "$RG" > "$BK/arm-${RG}.json" || echo "WARN: ARM-Export unvollstaendig (nicht kritisch)"
  sha256sum "$BK"/*.json > "$BK/SHA256SUMS.txt"
}

export_vm_cfg ad8f4e0e-42ee-44cf-a9a6-1aa5c7d45edd shadow-vm2-eb   # -> backup-ersinbasar-ad8f4e0e-<stamp>
export_vm_cfg 453156ba-f470-43af-a919-e7399ea17faa shadow-vm1-eb   # -> backup-ersinbasar-453156ba-<stamp>

# ZWEI unabhaengige Kopien JE Export-Ordner sichern (zweite Platte + ggf. LAN-Mirror,
# sobald dessen SSH-Freigabe geklaert ist — aktuell laut Inventory 2026-12-30 blockiert).
~~~

---

## 6. Schritt D — Managed Disk(s) aus Snapshots erstellen (PRO VM, in der Subscription der Quell-VM)

**Isolation pro VM:** Restore-Artefakte je VM in EIGENER Restore-RG (empfohlen RG-SHADOW-RESTORE-VM2EB-<stamp> in ad8f4e0e-… bzw. RG-SHADOW-RESTORE-VM1EB-<stamp> in 453156ba-…). Snapshots sind subscription-lokal — KEIN Cross-Subscription-Restore in diesem Runbook. NIEMALS RG-SHADOW-PROD (beide Subscriptions) und NIEMALS RG-SHADOW-RESTORE-PKG166 (existierende Separate-VM, Abschnitt 1.4) als Ziel.

~~~bash
STAMP=$(date -u +%Y%m%dT%H%MZ)

# --- VM2-EB (Subscription ad8f4e0e-42ee-44cf-a9a6-1aa5c7d45edd) ---
SUB=ad8f4e0e-42ee-44cf-a9a6-1aa5c7d45edd
RG=RG-SHADOW-PROD
VM=shadow-vm2-eb
RESTORE_RG_VM2="RG-SHADOW-RESTORE-VM2EB-${STAMP}"
SNAP="${VM}-os-${STAMP}"                     # oder Baseline: pre-eb-eb-vm2-20261231-01
SNAP_ID=$(az snapshot show --subscription "$SUB" -g "$RG" -n "$SNAP" --query id -o tsv)
az group create --subscription "$SUB" -n "$RESTORE_RG_VM2" -l eastus
# OS-Disk aus Snapshot (Groesse erbt vom Snapshot: 512 GiB -> P20)
az disk create --subscription "$SUB" -g "$RESTORE_RG_VM2" -n "${VM}-os-restored-${STAMP}" --source "$SNAP_ID" --sku Premium_LRS
# Data-Disks analog je verfuegbarem Snapshot (heute keine beobachtet)
az disk list --subscription "$SUB" -g "$RESTORE_RG_VM2" --query "[].{name:name,sku:sku.name,gb:diskSizeGb,state:diskState}" --output table

# --- VM1-EB (Subscription 453156ba-f470-43af-a919-e7399ea17faa) ---
SUB=453156ba-f470-43af-a919-e7399ea17faa
RG=RG-SHADOW-PROD
VM=shadow-vm1-eb
RESTORE_RG_VM1="RG-SHADOW-RESTORE-VM1EB-${STAMP}"
SNAP="${VM}-os-${STAMP}"                     # oder Baseline: pre-eb-eb-vm1-20261231-01
SNAP_ID=$(az snapshot show --subscription "$SUB" -g "$RG" -n "$SNAP" --query id -o tsv)
az group create --subscription "$SUB" -n "$RESTORE_RG_VM1" -l eastus2
az disk create --subscription "$SUB" -g "$RESTORE_RG_VM1" -n "${VM}-os-restored-${STAMP}" --source "$SNAP_ID" --sku Premium_LRS
az disk list --subscription "$SUB" -g "$RESTORE_RG_VM1" --query "[].{name:name,sku:sku.name,gb:diskSizeGb,state:diskState}" --output table
~~~

Skript-Äquivalent: bash scripts/ops/backup_restore_ersinbasar_dual_vm.sh --vm shadow-vm2-eb --restore --os-snapshot <name> (DRY-RUN) bzw. mit --apply (Ausführung); VM1-EB analog mit --vm shadow-vm1-eb. Das Skript legt die Restore-RG bei Bedarf selbst an, prüft Kollisionen (Abbruch statt Patch) und akzeptiert über --restore-rg die empfohlenen pro-Lauf-RGs.

---

## 7. Schritt E — Isolierte Restore-VM erstellen (NIE die Produktion anfassen; PRO VM)

Isolation: eigene RG (Skript-Default RG-SHADOW-RESTORE; empfohlen pro Lauf RG-SHADOW-RESTORE-VM2EB-<stamp> bzw. RG-SHADOW-RESTORE-VM1EB-<stamp>), eigenes VNet 10.90.0.0/24 OHNE Peering zum Prod-VNet, NSG default-deny inbound mit genau EINER SSH-Regel vom Operator-CIDR, eigene Public-IP (Standard-SKU, statisch). Die wiederhergestellte OS-Disk enthält die Original-User/Keys (azureuser) — es wird KEIN neues Image und KEIN neuer Admin-User verwendet.

Pro-VM-Parameter:

| Parameter | VM2-EB-Restore | VM1-EB-Restore |
|---|---|---|
| Subscription | ad8f4e0e-42ee-44cf-a9a6-1aa5c7d45edd | 453156ba-f470-43af-a919-e7399ea17faa |
| Region | eastus | eastus2 |
| vmSize (live, Fallback beobachtet) | Standard_E8ds_v4 | Standard_E8bds_v6 |
| Restore-RG (empfohlen) | RG-SHADOW-RESTORE-VM2EB-<stamp> | RG-SHADOW-RESTORE-VM1EB-<stamp> |
| Restore-VM-Name (Default) | shadow-vm2-eb-restore-<stamp> | shadow-vm1-eb-restore-<stamp> |

~~~bash
STAMP=$(date -u +%Y%m%dT%H%MZ)

# --- VM2-EB-Restore (Subscription ad8f4e0e-...) ---
SUB=ad8f4e0e-42ee-44cf-a9a6-1aa5c7d45edd
RESTORE_RG="RG-SHADOW-RESTORE-VM2EB-${STAMP}"
RVM="shadow-vm2-eb-restore-${STAMP}"
VMSIZE=$(az vm show --subscription "$SUB" -g RG-SHADOW-PROD -n shadow-vm2-eb --query hardwareProfile.vmSize -o tsv)
# Falls die Quell-VM nicht mehr existiert: VMSIZE aus dem Export vm-shadow-vm2-eb.json
# (hardwareProfile.vmSize) entnehmen; beobachteter Wert 2026-12-31: Standard_E8ds_v4

az network vnet create --subscription "$SUB" -g "$RESTORE_RG" -n restore-vnet --address-prefix 10.90.0.0/24 --subnet-name restore-subnet
az network nsg create --subscription "$SUB" -g "$RESTORE_RG" -n restore-nsg
az network nsg rule create --subscription "$SUB" -g "$RESTORE_RG" --nsg-name restore-nsg -n allow-ssh-operator --priority 100 --access Allow --protocol Tcp --source-address-prefixes "<OPERATOR-CIDR>/32" --destination-port-ranges 22
az network vnet subnet update --subscription "$SUB" -g "$RESTORE_RG" --vnet-name restore-vnet -n restore-subnet --network-security-group restore-nsg
az network public-ip create --subscription "$SUB" -g "$RESTORE_RG" -n "${RVM}-pip" --sku Standard --allocation-method Static
az network nic create --subscription "$SUB" -g "$RESTORE_RG" -n "${RVM}-nic" --vnet-name restore-vnet --subnet restore-subnet --public-ip-address "${RVM}-pip" --network-security-group restore-nsg
OSDISK_R=$(az disk show --subscription "$SUB" -g "$RESTORE_RG" -n "shadow-vm2-eb-os-restored-${STAMP}" --query id -o tsv)
NIC_R=$(az network nic show --subscription "$SUB" -g "$RESTORE_RG" -n "${RVM}-nic" --query id -o tsv)
az vm create --subscription "$SUB" -g "$RESTORE_RG" -n "$RVM" --attach-os-disk "$OSDISK_R" --os-type linux --size "$VMSIZE" --nics "$NIC_R" --location eastus --tags purpose=ersinbasar-recovery-restore
# Data-Disks (falls vorhanden) an DIESE Restore-VM attachen:
# az vm disk attach --subscription "$SUB" -g "$RESTORE_RG" --vm-name "$RVM" --name "<data-disk-name>"

# --- VM1-EB-Restore (Subscription 453156ba-...) — analog, eastus2 / Standard_E8bds_v6 ---
SUB=453156ba-f470-43af-a919-e7399ea17faa
RESTORE_RG="RG-SHADOW-RESTORE-VM1EB-${STAMP}"
RVM="shadow-vm1-eb-restore-${STAMP}"
VMSIZE=$(az vm show --subscription "$SUB" -g RG-SHADOW-PROD -n shadow-vm1-eb --query hardwareProfile.vmSize -o tsv)
#   beobachteter Wert 2026-12-31: Standard_E8bds_v6
az network vnet create --subscription "$SUB" -g "$RESTORE_RG" -n restore-vnet --address-prefix 10.90.0.0/24 --subnet-name restore-subnet
az network nsg create --subscription "$SUB" -g "$RESTORE_RG" -n restore-nsg
az network nsg rule create --subscription "$SUB" -g "$RESTORE_RG" --nsg-name restore-nsg -n allow-ssh-operator --priority 100 --access Allow --protocol Tcp --source-address-prefixes "<OPERATOR-CIDR>/32" --destination-port-ranges 22
az network vnet subnet update --subscription "$SUB" -g "$RESTORE_RG" --vnet-name restore-vnet -n restore-subnet --network-security-group restore-nsg
az network public-ip create --subscription "$SUB" -g "$RESTORE_RG" -n "${RVM}-pip" --sku Standard --allocation-method Static
az network nic create --subscription "$SUB" -g "$RESTORE_RG" -n "${RVM}-nic" --vnet-name restore-vnet --subnet restore-subnet --public-ip-address "${RVM}-pip" --network-security-group restore-nsg
OSDISK_R=$(az disk show --subscription "$SUB" -g "$RESTORE_RG" -n "shadow-vm1-eb-os-restored-${STAMP}" --query id -o tsv)
NIC_R=$(az network nic show --subscription "$SUB" -g "$RESTORE_RG" -n "${RVM}-nic" --query id -o tsv)
az vm create --subscription "$SUB" -g "$RESTORE_RG" -n "$RVM" --attach-os-disk "$OSDISK_R" --os-type linux --size "$VMSIZE" --nics "$NIC_R" --location eastus2 --tags purpose=ersinbasar-recovery-restore
~~~

Hinweis: Bei PARALLEL laufenden Restores beider VMs bleiben die Restore-VNets isoliert (kein Peering; die identische CIDR 10.90.0.0/24 in verschiedenen Subscriptions/RGs ist unkritisch, solange kein Peering entsteht); alternativ sequentiell arbeiten oder je Restore-RG unterschiedliche --restore-vnet-cidr setzen.

Skript-Äquivalent: bash scripts/ops/backup_restore_ersinbasar_dual_vm.sh --vm shadow-vm1-eb --restore --apply --os-snapshot <name> --ssh-source <cidr> (VM2-EB analog). Guards: Restore-RG != Quell-RG, nie RG-SHADOW-PROD, nie RG-SHADOW-RESTORE-PKG166, Kollisions-Abbruch statt Patch.

---

## 8. Schritt F — SSH-/IMDS-Identitätsverifikation (je Restore-VM)

~~~bash
# --- VM2-EB-Restore ---
KEY=C:/Users/User/Downloads/shadowvm2_key.pem    # dokumentierter EB-VM2-Key (nur PFAD, nie Inhalt)
SUB=ad8f4e0e-42ee-44cf-a9a6-1aa5c7d45edd
RESTORE_RG="RG-SHADOW-RESTORE-VM2EB-${STAMP}"
RVM="shadow-vm2-eb-restore-${STAMP}"
RIP=$(az vm show -d --subscription "$SUB" -g "$RESTORE_RG" -n "$RVM" --query publicIps -o tsv)
echo "Restore-IP: $RIP"
# Muss sein: NICHT 20.228.191.66 (Produktion VM2-EB), NICHT 20.1.169.14 (Produktion VM1-EB)
# und KEINE IP aus Abschnitt 1.3.

ssh -o StrictHostKeyChecking=accept-new -o IdentitiesOnly=yes -i "$KEY" azureuser@"$RIP" 'hostname; uname -r; lsblk -d -o NAME,SIZE | head -5'

# IMDS (read-only, AUF der Restore-VM):
ssh -i "$KEY" azureuser@"$RIP" 'curl -s -H Metadata:true --noproxy "*" "http://169.254.169.254/metadata/instance/compute?api-version=2021-02-01" | python3 -m json.tool'

# Azure-seitiger Vergleich:
az vm show --subscription "$SUB" -g "$RESTORE_RG" -n "$RVM" --query "{vmId:vmId, rg:resourceGroup, location:location, size:hardwareProfile.vmSize}" --output json
~~~

VM1-EB-Restore analog (Subscription 453156ba-…, Restore-RG RG-SHADOW-RESTORE-VM1EB-<stamp>, RVM shadow-vm1-eb-restore-<stamp>, Region eastus2); SSH-Key VM1-EB: C:/Users/User/Downloads/vm2_key.pem (2027-01-01 per SSH + IMDS verifiziert).

Erwartete Werte (Vergleichstabelle):

| Prüfung | VM2-EB-Restore erwartet | VM1-EB-Restore erwartet |
|---|---|---|
| IMDS vmId | == az-seitige vmId der Restore-VM; != eda959be-64bd-4571-8073-65c806e7ba80 UND != b0385420-ad13-4781-9a2e-977db01d6e55 (BEIDE Produktions-vmIds) | dito |
| IMDS subscriptionId | ad8f4e0e-42ee-44cf-a9a6-1aa5c7d45edd | 453156ba-f470-43af-a919-e7399ea17faa |
| IMDS resourceGroupName | RG-SHADOW-RESTORE-VM2EB-<stamp> (bzw. gewählte Restore-RG) | RG-SHADOW-RESTORE-VM1EB-<stamp> (bzw. gewählte Restore-RG) |
| IMDS name | shadow-vm2-eb-restore-<stamp> | shadow-vm1-eb-restore-<stamp> |
| IMDS location | eastus | eastus2 |
| IMDS osType / vmSize | Linux / == $VMSIZE (Default Standard_E8ds_v4) | Linux / == $VMSIZE (Default Standard_E8bds_v6) |
| hostname | shadow-vm2 (liegt auf der OS-Disk; gemessen) | shadow-vm1 (Restore-Readback 2027-01-01) |
| lsblk | Root-Disk ~495 GiB sichtbar (512-GiB-Disk) | dito (512-GiB-Disk) |

Tenant-Verifikation erfolgt Azure-seitig (az account show), da IMDS keine tenantId liefert.

---

## 9. Schritt G — Git-Commit-Verifikation (Drift-Anker; KEIN Paritätsanspruch)

~~~bash
# G1 — Lokale Referenz (Freeze-Worktree; gemessen bei Runbook-Erstellung 2026-12-31 —
#      vor Ausführung ERNEUT messen, HEAD kann sich bewegt haben):
git -C C:/Users/User/Desktop/Shadow1-g0-freeze-20261230 rev-parse HEAD
#   erwartet (Stand Erstellung): ad1de7cad1e79cd825aa2c16e7bdd4df161ccc2b
git -C C:/Users/User/Desktop/Shadow1-g0-freeze-20261230 branch --show-current
#   erwartet (Stand Erstellung): feat/g0-unified-freeze
git -C C:/Users/User/Desktop/Shadow1-g0-freeze-20261230 log -1 --format="%H %ad %s" --date=iso-strict
git -C C:/Users/User/Desktop/Shadow1-g0-freeze-20261230 status --short
#   Dirty-State/untracked Dateien dokumentieren; fremde Änderungen NICHT anfassen.

# G2 — Auf der Restore-VM (kanonischer Repo-Pfad /srv/shadow/prod/repo), je VM:
ssh -i "$KEY" azureuser@"$RIP" 'git -C /srv/shadow/prod/repo rev-parse HEAD 2>/dev/null || echo "REPO/PFAD NICHT GEFUNDEN"; git -C /srv/shadow/prod/repo status --short 2>/dev/null | head -30; git -C /srv/shadow/prod/repo log -1 --oneline 2>/dev/null'
~~~

Abgleich-Regel (Live-Readback 2026-12-31):

- **Gemessener Produktions-Drift:** VM1-EB läuft Commit **a749eb14**, VM2-EB läuft Commit **0625aec3** — BEIDE mit fremden dirty Files. Es handelt sich um Short-SHAs aus dem Live-Readback; bei Bedarf den Long-SHA auf der VM messen (git rev-parse HEAD).
- Ein Restore aus einem VM-Snapshot reproduziert genau diesen gemessenen Zustand (HEAD + dirty Files) — DAS ist der Abgleich-Anker je VM.
- **KEIN Paritätsanspruch:** Zwischen VM1-EB (a749eb14), VM2-EB (0625aec3) und dem Freeze-HEAD (ad1de7cad1e79cd825aa2c16e7bdd4df161ccc2b) besteht KEINE aktuelle Commit-Parität. Short-SHAs NICHT automatisch gleichsetzen — a749eb14 ist insbesondere nicht ohne Long-SHA-Messung mit origin_main a749eb148a… aus dem Freeze-Manifest identisch zu setzen.
- Fremde dirty Files bleiben fremd: dokumentieren, NICHT "reparieren", keine Commits auf den VMs.
- Nur historische Referenz: alter Prod-HEAD b872f582a5620f8be69ff5f4985208aa69753c11 (gemessen 2026-12-31 auf der ALTEN Ersin5 VM2, config/azure-targets.json).

---

## 10. Schritt H — Graph-/Memory-Manifest- und Reader-Verifikation (VM2-EB-Restore; VM1-EB ohne gemessene Anker)

Erwartungsquelle ist das G0-Graph-Manifest docs/reports/2026-12-30-g0-graph-data-manifest.json (Snapshot 2026-12-30T21:52Z, "eb"-Sektion = VM2-EB) samt Validator scripts/ops/validate_g0_graph_data_manifest.py. Semantik: PASS / FAIL / MISSING / MEASURED_ZERO / EXPECTED_ABSENT / SKIPPED; SHA-Mismatch auf volatile Dateien = DRIFT (informativ, Daemons regenerieren den Ring), auf non-volatile Dateien = FAIL.

**WICHTIG — Geltungsbereich Validator:** Das G0-Manifest enthält KEINE für VM1-EB gemessene Sektion (nur "eb" = VM2-EB und "ersin5" = Alt-Topologie). Den Validator mit --vm eb NUR gegen die VM2-EB-Restore-VM ausführen — NICHT gegen eine VM1-EB-Restore-VM (falsche Erwartungswerte). Für die VM1-EB-Restore ausschließlich lesende Bestandschecks (Dateiexistenz, Größen, git-Status, systemctl-Discovery) durchführen und dokumentieren — KEINE erfundenen Erwartungswerte.

~~~bash
# H1 — Validator (read-only; NUR fuer die VM2-EB-Restore-VM)
python scripts/ops/validate_g0_graph_data_manifest.py --vm eb --host "$RIP" --user azureuser --key "$KEY" --json-out "restore-validate-eb-${STAMP}.json"

# H2 — Manuelle SHA-256-Stichproben (nur non-volatile Anker; VM2-EB-Restore-VM):
ssh -i "$KEY" azureuser@"$RIP" 'cd /srv/shadow/prod/data/memory && sha256sum dual_graph_projection_stream.arrow dual_graph_state.json puma_rules.arrow move_rules.metta; sha256sum /srv/shadow/prod/repo/data/corpus/function_defect_eval_space_373740.jsonl.gz'
~~~

Erwartete SHA-256-Anker (Manifest "eb", 2026-12-30; non-volatile):

| Datei | SHA-256 |
|---|---|
| /srv/shadow/prod/data/memory/dual_graph_projection_stream.arrow | d5e29f3f842a0830d5293dce4a32bd317def7160ded826cfc7027d44bf440d69 |
| /srv/shadow/prod/data/memory/dual_graph_state.json | 04e57833c91a915c2d4a2aa66cf014f39e87cfdd29d10dafa08a6660747e599a |
| /srv/shadow/prod/data/memory/puma_rules.arrow | 170cd453e19846826504805ce7a1635e71f0a6e56a7557425962866ddcb22033 |
| /srv/shadow/prod/data/memory/move_rules.metta | d10e30384db36c831bd4142afe10bbc019142daedea38520a6773f7b79506faf |
| /srv/shadow/prod/repo/data/corpus/function_defect_eval_space_373740.jsonl.gz | 74a5af2915382a84929918729b914031da23d045c86e8fe28adac5c3730f4759 (373740 Zeilen) |

Volatile (DRIFT erlaubt/erwartet): ladybug_cpg_v27.lbug, lbug_l2_w1_w10.arrow, kuzu_l2_w1_w10.arrow, helix_graph_vector.sqlite3, graphnosis.gai, shadow_pgq_csr.sqlite3, streaming_telemetry.arrow, leontief_atlas_priors.{arrow,json,sbf}.

~~~bash
# H3 — Reader-Smoke-Tests (STRIKT lesend: sqlite ?mode=ro; niemals schreibend oeffnen; VM2-EB-Restore):
ssh -i "$KEY" azureuser@"$RIP" '/srv/shadow/venvs/shadow/bin/python3 - <<PY
import sqlite3
c = sqlite3.connect("file:/srv/shadow/prod/data/memory/helix_graph_vector.sqlite3?mode=ro", uri=True)
print("helix_nodes", c.execute("select count(*) from helix_nodes").fetchone()[0])
print("helix_edges", c.execute("select count(*) from helix_edges").fetchone()[0])
PY'
#   Referenz (ersin5-gemessen): helix_nodes 313, helix_edges 217 — EB-seitig nicht separat gemessen;
#   Abweichungen dokumentieren, nicht als Fehler werten.

ssh -i "$KEY" azureuser@"$RIP" 'sqlite3 "file:/srv/shadow/prod/repo/data/memory/asi_arch_memory.db?mode=ro" "PRAGMA integrity_check; SELECT count(*) FROM verified_findings_v4;"'
#   erwartet: ok / 3185 (G0-Manifest, repo-Kopie 6.9 MB)

# H4 — Bestandsuebersicht (lesend) und erwartete ABSENzen dokumentieren:
ssh -i "$KEY" azureuser@"$RIP" 'ls -la /srv/shadow/prod/data/memory | head -30; ls /srv/shadow/prod/repo/data/knowledge_stores 2>/dev/null | head -10'
#   Auf VM2-EB erwartungsgemaess ABSENT: /srv/shadow/prod/data/memory/asi_arch_memory.db
#   (G0-Manifest: eb.present=false — Sophia/Cognee-Live-DB liegt nur als repo-Kopie),
#   kein /mnt/nvme-scratch, kein /srv/shadow/backups, kein data/knowledge_stores.
#   VM1-EB: Bestand NICHT gemessen — nur Entdecktes dokumentieren, keine Erwartungen erfinden.
~~~

Hinweis (ehrlich): Das Ladybug-DB der VM2-EB weicht vom alten Ersin5-Stand ab (Manifest vm_divergence: AST_OF_FUNCTION 29015582 vs 3996; PRODUCER_TO_PROPAGATOR 0 vs 107; EconomicNode 5 vs 35). Ein Restore aus einem VM2-EB-Snapshot reproduziert den EB-Stand inklusive dieser Divergenz — beabsichtigt (EB-Konto-Recovery), aber kein Paritätsnachweis zur alten VM2. Für VM1-EB liegen keine vergleichbaren Messungen vor.

---

## 10A. Pflicht nach dem ersten Restore-Boot — Auto-Writer stoppen (Execution 2027-01-01)

Ein Restore aus der kompletten OS-Disk enthält auch deren **Enabled**-Zustände. Entgegen einer reinen Planannahme starten diese SHADOW-Units beim ersten Boot automatisch. Der separate `--start`-Modus ist daher kein Ersatz für diesen sofortigen Kontrollschritt:

1. Erst Azure-seitig die neue Restore-vmId und anschließend per IMDS dieselbe Identität bestätigen; sie muss von beiden Produktions-vmIds und der PKG166-Restore-vmId verschieden sein.
2. Erst danach auf der isolierten Restore-VM alle geladenen `shadow-*`-Units stoppen, damit keine parallelen Writer/Telemetrie-/Fork-Prozesse weiterlaufen:

~~~bash
systemctl list-units 'shadow-*' --all --no-legend --no-pager | awk '{print $1}' | grep '^shadow-' | sudo xargs -r systemctl stop
systemctl list-units 'shadow-*' --all --no-legend --no-pager
~~~

3. Git-/Memory-/Reader-Readbacks durchführen und Auto-Start als Betriebsabweichung dokumentieren. Erst ein späterer, ausdrücklich gewählter Start darf einzelne Units wieder aktivieren.

Beleg VM1-EB 2027-01-01: Movy-, Controller-, Prometheus- und OTLP-Units waren nach dem Boot aktiv bzw. failed; nach IMDS-Match `79bdb467-10c3-4a89-9db1-05c59cd07cf6` wurden sie gestoppt. Die fünf Preflight-Memory-SHA-256 blieben identisch; Sophia `integrity_check=ok`.

## 11. Schritt I — Service-Start (SEPARATER, EXPLIZITER Schritt — nur Restore-VMs)

**Regel:** Services werden ausschließlich auf den isolierten Restore-VMs gestartet. Die Produktion — shadow-vm2-eb (ad8f4e0e-…/RG-SHADOW-PROD) und shadow-vm1-eb (453156ba-…/RG-SHADOW-PROD) — wird von diesem Runbook NIE über Service-Befehle berührt. Vor jedem Start: Ziel-Verifikation (vmId != BEIDE Produktions-vmIds).

~~~bash
# I0 — Ziel-Verifikation (ZIEL MUSS die jeweilige Restore-VM sein)
az vm show --subscription "$SUB" -g "$RESTORE_RG" -n "$RVM" --query vmId -o tsv
#   muss UNGLEICH eda959be-64bd-4571-8073-65c806e7ba80 (Produktion VM2-EB)
#   UND UNGLEICH b0385420-ad13-4781-9a2e-977db01d6e55 (Produktion VM1-EB) sein

# I1 — Discovery (read-only):
ssh -i "$KEY" azureuser@"$RIP" 'systemctl list-unit-files "shadow-*" --no-pager'
#   Referenz-Rollset der ALTEN VM2 (azure-targets.json, pkg165 — nur Referenz, NICHT annehmen):
#   shadow-parallax-9002/9005/9006, shadow-dual-solver-smt-racer, shadow-leontief-ucb-loop,
#   shadow-multi-graph-feedback-daemon, shadow-vm2-static-decompile-loop,
#   shadow-prometheus-exporter, shadow-otlp-acceptance (+ ADO-Agent shadow-vm2-ersin5-ci)
#   WICHTIG: das tatsaechliche EB-Unit-Set ist NICHT dokumentiert — nur Entdecktes starten.

# I2 — EXPLIZITER Start (Operator-Entscheidung; Units aus I1):
ssh -i "$KEY" azureuser@"$RIP" 'sudo systemctl start shadow-leontief-ucb-loop.service shadow-multi-graph-feedback-daemon.service'

# I3 — Status-Readback:
ssh -i "$KEY" azureuser@"$RIP" 'systemctl is-active shadow-leontief-ucb-loop.service shadow-multi-graph-feedback-daemon.service; systemctl --no-pager status shadow-leontief-ucb-loop.service | head -12'
~~~

Skript-Äquivalent (mit eingebauten Guards: Quell-RG-Verweigerung, BEIDE Produktions-vmIds/-Namen/-Public-IPs, pkg166-Verweigerung, IMDS-Check, Discovery, Bestätigung):

~~~bash
# VM2-EB-Kontext:
bash scripts/ops/backup_restore_ersinbasar_dual_vm.sh --vm shadow-vm2-eb --start --restore-vm "$RVM" --ssh-key "$KEY"                 # DRY-RUN
bash scripts/ops/backup_restore_ersinbasar_dual_vm.sh --vm shadow-vm2-eb --start --apply --restore-vm "$RVM" --ssh-key "$KEY"          # Ausfuehrung
# VM1-EB-Kontext analog mit --vm shadow-vm1-eb (SSH-Key vorher klaeren!)
~~~

---

## 12. Schritt J — Rollback

| Fläche | Rollback |
|---|---|
| Produktion (BEIDE VMs) | Backup (4/5) verändert die Produktion NICHT → kein Prod-Rollback nötig. Falls der optionale Quiesce-Pfad genutzt wurde und der Start fehlt: az vm start je betroffener VM (VM2-EB in ad8f4e0e-…, VM1-EB in 453156ba-…) |
| Backup-Artefakte | Nur SELBST erstellte Snapshots (Namen-Muster <vm>-os-<stamp> / <vm>-data-<disk>-<stamp>) EINZELN manuell löschen — in der jeweiligen Subscription; NIE die Baselines pre-eb-eb-vm2-20261231-01 / pre-eb-eb-vm1-20261231-01 und NIE per Wildcard/Skript |
| Restore-Artefakte | Komplette Restore-RG je VM löschen — NACH Inhaltsprüfung; NIEMALS gegen RG-SHADOW-PROD (in beiden Subscriptions) und NIEMALS gegen RG-SHADOW-RESTORE-PKG166 |
| Service-Start | sudo systemctl stop <units> — nur auf der jeweiligen Restore-VM |
| Lokale Exporte | Ordner backup-ersinbasar-ad8f4e0e-<stamp> bzw. backup-ersinbasar-453156ba-<stamp> lokal löschen (unkritisch) |

~~~bash
# Backup-Artefakt entfernen (EINZELN, nach Inhaltspruefung; je Subscription; nur Runbook-eigene Namen):
az snapshot show --subscription "$SUB_VM2" -g RG-SHADOW-PROD -n "<runbook-snapshot-name>" --output table
az snapshot delete --subscription "$SUB_VM2" -g RG-SHADOW-PROD -n "<runbook-snapshot-name>"
az snapshot show --subscription "$SUB_VM1" -g RG-SHADOW-PROD -n "<runbook-snapshot-name>" --output table
az snapshot delete --subscription "$SUB_VM1" -g RG-SHADOW-PROD -n "<runbook-snapshot-name>"

# Restore-Artefakte entfernen (komplette RG je VM; VORHER Inhalt pruefen!):
az resource list --subscription "$SUB_VM2" -g "$RESTORE_RG_VM2" --output table
az group delete --subscription "$SUB_VM2" -n "$RESTORE_RG_VM2"
az resource list --subscription "$SUB_VM1" -g "$RESTORE_RG_VM1" --output table
az group delete --subscription "$SUB_VM1" -n "$RESTORE_RG_VM1"
#   >>> NIEMALS mit -n RG-SHADOW-PROD (in KEINER der beiden Subscriptions) <<<
#   >>> NIEMALS mit -n RG-SHADOW-RESTORE-PKG166 (existierende Separate-Restore-VM) <<<
~~~

---

## 13. Schritt K — Retention

- **Baselines (geschützt — niemals ohne ausdrückliche Owner-Entscheidung löschen; Provenienz unverifiziert):** pre-eb-eb-vm2-20261231-01 (ad8f4e0e-…/RG-SHADOW-PROD) und pre-eb-eb-vm1-20261231-01 (453156ba-…/RG-SHADOW-PROD).
- **Mindestbestand:** immer die 2 jüngsten Runbook-OS-Snapshots JE VM + BEIDE Baselines behalten; Runbook-Snapshots mindestens 30 Tage aufbewahren.
- **Löschregeln:** immer EINZELN und manuell mit vorheriger az snapshot show-Bestätigung; niemals per Skript, Wildcard oder Bulk.
- **Kosten (unverbindlich):** ZRS-Snapshots der 512-GiB-Disks werden nahezu voll abgerechnet (je VM/Region); Restore-Disks (P20 Premium_LRS) und Restore-VMs (E8ds_v4 in eastus bzw. E8bds_v6 in eastus2) kosten während der Laufzeit — Restore-Artefakte nach Verifikation zeitnah abbauen (Abschnitt 12).

~~~bash
az snapshot list --subscription "$SUB_VM2" -g RG-SHADOW-PROD --query "[].{name:name,created:timeCreated,gb:diskSizeGb,sku:sku.name}" --output table
az snapshot list --subscription "$SUB_VM1" -g RG-SHADOW-PROD --query "[].{name:name,created:timeCreated,gb:diskSizeGb,sku:sku.name}" --output table
~~~

---

## 14. Skript-Referenz und statische Prüfungen

Datei: scripts/ops/backup_restore_ersinbasar_dual_vm.sh · 43536 Bytes (UTF-8) · 762 Zeilen · reines ASCII, keine BOM, 0 CR-Bytes (reines LF), Shebang 23 21 2F — Revision 2026-12-31 (Dual-VM). Vorgänger-Revision (beschrieb nur VM2-EB): 29102 Bytes / 537 Zeilen.

Modi/Flags: Default DRY-RUN · --vm PFLICHT (nur shadow-vm2-eb / shadow-vm1-eb; Backup: kommagetrennte Liste 1..2 VMs zur SELBEN Subscription — hier ohne praktische Bedeutung, da die beiden Produktions-VMs in VERSCHIEDENEN Subscriptions liegen; Restore/Start: GENAU EINE Quell-/Kontext-VM) · --apply (Backup) · --restore (+--os-snapshot Pflicht; --data-snapshot wiederholbar) · --start (+--restore-vm, --ssh-key Pflicht) · --yes · --subscription/--resource-group/--snapshot-rg/--restore-rg/--restore-name/--restore-vm/--restore-vnet-cidr/--ssh-source/--ssh-user/--vm-size/--services.

Erzwungene Guards im Skript (read-only verifiziert 2026-12-31): Konto == ersin-basar@web.de · Tenant == 889aa53a-c2a9-4f30-a2a0-3c9fe1308aeb · --vm PFLICHT, nur die zwei bekannten EB-Produktions-VMs; Subscription wird abgeleitet + Allowlist (ad8f4e0e-42ee-44cf-a9a6-1aa5c7d45edd, 453156ba-f470-43af-a919-e7399ea17faa) + Aktivitätsprüfung · alte Ersin5-Subscription f0378b3f-2882-43e9-97ee-c07cd45d0ae6 BLOCKIERT · vmId-Hartprüfung je VM · Restore-RG != Quell-RG, nie RG-SHADOW-PROD, nie RG-SHADOW-RESTORE-PKG166 · Start verweigert Quell-RG, BEIDE Produktions-vmIds/-Namen/-Public-IPs (20.228.191.66, 20.1.169.14) sowie shadow-vm2-restore-pkg166 (Name+vmId+RG) · IMDS-vmId-Check vor Service-Start · IP-Blocklist (Abschnitt 1.3) · Kollisionsprüfung mit Abbruch statt Patch · keine Lösch-/Stop-/Deallocate-/Reset-Befehle · keine Secrets · MSYS-Pfadschutz (MSYS_NO_PATHCONV=1; live beobachtet 2026-12-31: --ids-Queries liefen ohne Schutz leer).

Statische Prüfungen:

| Prüfung | Ergebnis |
|---|---|
| Inhalts-/Encoding-Check (read-only, 2026-12-31, diese Synchronisation) | 43536 Bytes, 762 Zeilen, ASCII-only, keine BOM, 0 CR, Shebang ok; ALLE Beleg-Identifikatoren (Konto/Tenant/beide Subscriptions/beide vmIds/beide IPs/beide OS-Disks/beide Baselines/pkg166/Git-Drift) im Skript enthalten |
| Destruktive Befehle (read-only Mustersuche, 2026-12-31) | 0 ausführbare Treffer für az vm/disk/snapshot/group/network delete/stop/deallocate/update und rm -[rfR]; das Wort deallocate erscheint ausschließlich in einem deutschen Sicherheitskommentar (Skript-Zeile 52) |
| Syntax bash -n (Git Bash) | Vorgänger-Revision: exit 0 (geprüft 2026-12-31, früherer Collector-Lauf). Aktuelle Revision: in dieser Collector-Session NICHT erneut ausführbar (Shell-Ausführung erforderte eine Freigabe, die hier nicht erteilt wurde) — vor produktiver Nutzung EINMALIG wiederholen: "C:/Program Files/Git/bin/bash.exe" -n scripts/ops/backup_restore_ersinbasar_dual_vm.sh |
| Smoke-Test --help (Git Bash) | Vorgänger-Revision: exit 0, Usage korrekt (Exit vor jedem az-Aufruf). Aktuelle Revision: wie oben — vor Nutzung einmalig wiederholen |
| Syntax (WSL-Pfad) | FEHLGESCHLAGEN (Beobachtung 2026-12-31, frühere Prüfung): WSL-Relay-Fehler "execvpe(/bin/bash) failed: No such file or directory" — Host-Problem (WSL ohne bash), kein Skriptfehler; Git Bash verwenden |
| shellcheck | NICHT verfügbar auf diesem Host (Beobachtung 2026-12-31, frühere Prüfung; CommandNotFoundException) |
| Live-Ausführung | NICHT durchgeführt (Read-Only-Paket; keine Azure-Mutation bei Erstellung oder Synchronisation) |

---

## 15. TODO-Checkliste (Gesamtablauf — PRO VM)

- [ ] Vorbedingungen (Abschnitt 2) vollständig erfüllt (BEIDE Subscriptions aktiv, SSH-Keys geklärt)
- [ ] A0–A6 Inventar BEIDER Subscriptions ausgeführt und dokumentiert (vmIds eda959be-… / b0385420-…, Sizes Standard_E8ds_v4 / Standard_E8bds_v6, OS-Disks, KEINE Data-Disks beobachtet, Baselines, Netz)
- [ ] B Snapshots je OS-/Data-Disk JE VM erstellt und gelistet (crash-consistent dokumentiert; RECOVERY-Snapshots — KEINE Release-Snapshots)
- [ ] B.x Optionaler Quiesce-Pfad erwogen und Entscheidung (inkl. Downtime) dokumentiert
- [ ] C Exporte + SHA256SUMS je Subscription erstellt (backup-ersinbasar-ad8f4e0e-<stamp> / backup-ersinbasar-453156ba-<stamp>); ZWEI unabhängige Kopien gesichert
- [ ] D Managed Disk(s) aus Snapshots je VM erstellt und geprüft (Größe/SKU/State)
- [ ] E Restore-VM je VM isoliert erstellt (eigene RG, VNet 10.90.0.0/24, NSG nur Operator-SSH, tags purpose=ersinbasar-recovery-restore)
- [ ] F SSH/IMDS je Restore-VM verifiziert (vmId ≠ BEIDE Produktions-vmIds, korrekte subscriptionId/RG/Region, hostname)
- [ ] G Git-HEAD je Restore-VM gemessen und gegen den Drift-Anker abgeglichen (VM1-EB a749eb14, VM2-EB 0625aec3, je mit fremden dirty Files; KEIN Paritätsanspruch; Freeze-HEAD ad1de7cad1e79cd825aa2c16e7bdd4df161ccc2b nur lokale Referenz)
- [ ] H Validator (--vm eb, NUR VM2-EB-Restore) PASS/DRIFT/MISSING-Bericht gesichert; SHA-Anker verglichen; Reader-Counts dokumentiert; VM1-EB-Restore: lesende Bestandschecks ohne erfundene Erwartungswerte
- [ ] I Discovery + EXPLIZITER Service-Start NUR auf Restore-VMs (separater Schritt, Guards aktiv)
- [ ] J Rollback-Pfad geprüft (Restore-RG-Inhaltsprüfung vor jedem group delete; nie RG-SHADOW-PROD / RG-SHADOW-RESTORE-PKG166)
- [ ] K Retention festgelegt (BEIDE Baselines + 2 jüngste Runbook-Snapshots je VM + mindestens 30 Tage)
- [ ] Release-Snapshots: erst NACH Bestehen der Gates (CodeRabbit/SonarQube/ADO parallel grün) — außerhalb dieses Runbooks
- [ ] E2/E3/Production-GO: NEIN — außerhalb dieses Runbooks; full_loop_accepted bleibt false

---

## 16. Ehrliche Grenzen und Limitationen

1. **Crash-Consistency:** Snapshots einer laufenden VM sind crash-consistent; App-Quiescing (DB-Checkpoints, saubere Stops) ist NICHT nachgewiesen. Auch der optionale Deallocate-Pfad beweist keine App-Konsistenz. Ein Restore entspricht inhaltlich einem Zustand nach Stromausfall. Finale Release-Snapshots setzen zusätzlich bestandene Gates voraus und bleiben außerhalb dieses Runbooks.
2. **Zwei VMs, zwei Subscriptions:** Beobachtet wurden ZWEI Produktions-VMs in VERSCHIEDENEN Subscriptions (ad8f4e0e-…/eastus und 453156ba-…/eastus2). Backup/Restore/Start laufen je VM als EIGENER Lauf (Misch-Runs werden vom Skript verweigert); Snapshots sind subscription-lokal; ein Cross-Subscription-Restore ist NICHT Teil dieses Runbooks. Weitere fremde Subscriptions im Konto sind keine Ziele.
3. **Kein E2/E3, kein Production-GO:** Dieses Paket liefert ausschließlich Infrastruktur-Recovery. Restore-Verifikation (SSH/IMDS/Git/Manifest/Reader) ist KEINE funktionale Validierung und KEINE Evidenz-Hochstufung; E2=0/E3=0/full_loop_accepted=false bleiben unverändert.
4. **Git-Drift statt Parität:** Gemessen (Live-Readback 2026-12-31): VM1-EB a749eb14, VM2-EB 0625aec3 — beide mit fremden dirty Files. KEINE aktuelle Commit-Parität zwischen den VMs oder zum Freeze-HEAD; Short-SHAs nicht automatisch auf Long-SHAs/origin_main hochrechnen. Ein Restore reproduziert den gemessenen Zustand je VM inkl. fremder dirty Files.
5. **Graph-Ring-Volatilität und EB-Lücken (VM2-EB):** Volatile Artefakte drift-zuständig (Daemon-Regeneration). Auf VM2-EB fehlen laut G0-Manifest asi_arch_memory.db (data/memory), /srv/shadow/backups, /mnt/nvme-scratch und data/knowledge_stores; das Ladybug-DB divergiert vom alten Ersin5-Stand (AST_OF_FUNCTION 29015582 vs 3996). Ein VM2-EB-Restore reproduziert den EB-Stand inkl. dieser Lücken — kein Paritätsnachweis zur alten VM2. Für VM1-EB liegen keine vergleichbaren Messungen vor.
6. **SSH-Annahmen:** azureuser + shadowvm2_key.pem sind für VM2-EB dokumentiert (G0-Manifest). Für VM1-EB ist KEIN Key dokumentiert — vor Restore/Start klären; ohne funktionierenden Key ist die Verifikation auf die serielle Konsole beschränkt. Windows-ACL des Keys kann OpenSSH ablehnen (Permissions-Warnung); ein icacls-Fix wäre lokale Operator-Aktion.
7. **Provenienz der Baselines:** pre-eb-eb-vm2-20261231-01 und pre-eb-eb-vm1-20261231-01 existieren (Erstellung 2026-12-31T10:23:27Z bzw. 10:23:28Z, Standard_LRS); Quelle, Vollständigkeit und Inhalt sind NICHT verifiziert — als Restore-Quelle nur nach eigener Prüfung verwenden.
8. **Quota/Region/Kosten:** eastus (E8ds_v4, P20, ZRS) und eastus2 (E8bds_v6, P20, ZRS) vorausgesetzt; Kostenangaben sind unverbindlich (aktuelle Preise prüfen).
9. **Prüfumfang:** Für die AKTUELLE Skript-Revision wurden read-only Inhaltsprüfungen durchgeführt (Encoding/Bytes/Zeilen, destruktive Befehle, Guard-Konstanten, Identifikatoren — siehe Abschnitt 14). bash -n und --help wurden nur für die VORLÄUFER-Revision bestätigt (exit 0) und sind für die aktuelle Revision vor produktiver Nutzung einmalig zu wiederholen; shellcheck ist nicht verfügbar; das Skript wurde NICHT gegen Azure ausgeführt (Read-Only). Fehlerbilder zur Laufzeit (az-Fehler, NSG/PIP-SKU-Kombinationen, NSG-Regel-Limits) sind nicht ausgeschlossen.
10. **Validator-Bezug:** Erwartungswerte existieren nur für "eb" (VM2-EB) aus dem G0-Manifest-Stand 2026-12-30T21:52Z; für VM1-EB gibt es keine gemessene Sektion — lesende Bestandschecks, keine erfundenen Werte. Neuere Drifts auf der Quelle erscheinen als DRIFT (volatile) bzw. FAIL (non-volatile) und müssen einzeln bewertet werden.

---

## 17. Quellen (alles read-only)

- Requester-CLI-Readback 2026-12-31 (Konto/Tenant, BEIDE EB-Produktions-Subscriptions ad8f4e0e-42ee-44cf-a9a6-1aa5c7d45edd / 453156ba-f470-43af-a919-e7399ea17faa, RG, beide VMs mit vmIds/IPs/OS-Disks/Baselines, Git-Drift a749eb14/0625aec3 mit fremden dirty Files — per Task übergeben)
- scripts/ops/backup_restore_ersinbasar_dual_vm.sh (Revision 2026-12-31, Dual-VM: Allowlist-/Guard-Semantik, pkg166-Verweigerung, Baseline-Zeitstempel, MSYS-Hinweis — ausschließlich gelesen, NICHT verändert)
- docs/reports/2026-12-30-g0-graph-data-manifest.json (EB-VM2 IMDS MEASURED; SHA-256-Werte; Reader; Volatilität; EB-ABSENzen; vm_divergence)
- docs/reports/2026-12-30-g0-freeze-manifest.json (Freeze-Basis: origin_main a749eb148a…, Cherry-Picks 851b5a0b/6ebe582d, 13 Dateien)
- Git-Inspektion des Freeze-Worktrees (bei Runbook-Erstellung 2026-12-31): HEAD ad1de7cad1e79cd825aa2c16e7bdd4df161ccc2b, Branch feat/g0-unified-freeze
- config/azure-targets.json (Legacy-IPs/historical_archive_nodes; kanonische Pfade; altes VM2-Rollset; Alt-Prod-HEAD b872f582a5620f8be69ff5f4985208aa69753c11)
- docs/reports/2026-12-30-pkg163-backup-restore-inventory.json (Lückenliste; LAN-Mirror-Status)
- scripts/ops/deploy_ersin5_dual_vm.sh (Sicherheitskonventionen DRY-RUN/--apply/--start; SHADOW_ROOT-Layout)
- scripts/ops/validate_g0_graph_data_manifest.py (Validator-CLI: --vm ersin5|eb, --host, --user, --key, --venv-python, --json-out)
