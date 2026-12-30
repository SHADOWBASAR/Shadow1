# Ersin5 Runtime-Readback (2026-12-29) – PKG162-ERSIN5-RUNTIME-READBACK

**Auftrag (shadow-coordinator):** Strikt READ-ONLY-Verifikation der neuen `basar.ersin5`-Dual-VM-Infrastruktur (Azure + IMDS + SSH: vmId, 8 vCPU/64 GiB, 512-GB-OS/root, Private-IPs/Peering, öffentliche IPs, Cloud-Init, keine SHADOW-Units aktiv), des Quell-Stagings, der Edge-Nodes Jetson `or@192.168.178.36` und LAN-PC `ff@192.168.178.61` (Priors/Graph-Mirror-Bestände, Health) sowie Dokumentation von *deployed infra vs. application staging vs. production not started* und der verbleibenden Datenmigration. Keine Setup-/Service-/DB-Mutationen, keine alten VMs kontaktiert, keine Erfolgsbehauptungen aus Installation.

**Owner-Korrektur (2026-12-29, während des Readbacks):** §8-artige Schritte werden NICHT blind abgearbeitet – keine neuen Cloud-Fabric-/Snapshot-/Golden-Backup-/Produktivstart-Schritte und keine Config-/SSOT-Commits aus §8 vor Coordinator-Bewertung. Der laufende Readback wurde sauber und reversibel read-only abgeschlossen; keine Prozesse abgebrochen; keine DBs gelöscht/überschrieben; kein Commit. Berichtet werden Ist-Zustand, Voraussetzungen, gemessener Nutzen und Restrisiken; bestehende disjunkte Claims bleiben unangetastet.

**Exklusiv neue Dateien:** `docs/reports/2026-12-29-ersin5-runtime-readback.json` + `.md` (uncommittet). Keine anderen Dateien verändert.
**Evidence-Klasse:** E1 = Live-Readback dieser Session (az read-only GETs, SSH, IMDS). Als *extern* markierte Aussagen stammen aus Deployment-Receipt/Runbook und sind von mir nicht neu verifiziert.
**Beobachtungsfenster:** 2026-12-29 14:38–~15:05 UTC (Einzelzeiten im JSON; Edge-Nodes CET+0100 umgerechnet).
**Guardrails:** F-27/F-28 halten; 0 Mainnet-TX; E2=0, E3=0, `full_loop_accepted=false`. Mutationen: keine (Details im JSON).

## 1. Kernaussagen (E1)

1. **Infrastruktur deployed & live:** `shadow-vm1` (vmId `ac0cda72-b870-46dc-b8dc-f4306c36faee`, eastus2, `Standard_E8bds_v6`) und `shadow-vm2` (vmId `ffd213ef-2df1-4871-9e7f-d099ac2e10ba`, eastus, `Standard_E8nds_v6`) je `VM running`/`Succeeded`, 8 vCPU (`nproc=8`), ~64-GiB-SKU (`MemTotal` ≈ 65,84 Mio. kB nutzbar), je EINE 512-GiB-`Premium_LRS`-OS-Disk (Root ext4 495G, ~4,1G belegt) plus je eine ungemountete 440G-lokale NVMe, Public-IPs `20.7.147.218`/`20.84.49.17`, Private-IPs `10.41.1.4`/`10.40.1.4`. VNet-Peering beidseitig `Connected`/`FullyInSync` + private Pings in BEIDE Richtungen 3/3, 0 % Loss, RC=0. Cloud-Init je `status: done` (v26.2).
2. **Keine SHADOW-Units aktiv – sogar gar nicht installiert:** `list-units`/`list-unit-files` greps nach shadow/movy/sui auf beiden VMs leer (je RC=1); keine SHADOW-Prozesse (nur Self-Match des Readbacks); Ports nur `:22`/`:53`; `/opt/shadow` fehlt (RC=2); `/srv/shadow/prod/data/memory` + `ipc` leer, `venvs/` leer.
3. **Staging hash-verifiziert:** `bundle/` auf beiden VMs identisch – `base-head.tar.gz` SHA256 `52459499…a31c9c`, `overlay.tar.gz` `657d57c5…003f35c`, `manifest.json` `bf191c16…308faf`, `deletions.txt` 2 Bytes (0 Deletions); alle vier entsprechen exakt dem Runbook. Manifest: Branch `feat/openclaw-sync`, **head `56d5a0b3405e8de6d2ace829f735f929f68fa5b6`**, **187 Overlay-Einträge** (203 Zeilen; 189 Hash-Zeilen − 2 Header), Footer `STAGING_ONLY_NO_PRODUCTION_GO`, `e2=0/e3=0/full_loop_accepted=false`. **Aber:** `repo/` ist eine extrahierte Kopie OHNE `.git` (`rev-parse` → fatal, RC=128; 400 MB, 7.596 Dateien) – die HEAD-Bindung ist über Manifest + Base-Bundle belegt, nicht über ein lebendes Git-Repo im Staging.
4. **Produktion nicht gestartet:** s. Punkt 2 + `applicationDeployment=NOT_DEPLOYED_SEPARATE_GATED_STEP` (extern, Deployment-Output).
5. **Jetson:** Timer `shadow-jetson-leontief.timer` aktiv (5-min-Zyklus); Worker berechnet Priors frisch (`shadow_ipc/` 15:37 CET: `leontief_atlas_priors.{arrow 105.306 B, json 265.458 B, sbf 29.525 B}` + `domain_gap_hypotheses.json`), ABER jeder Zyklus endet `status=255/EXCEPTION`, weil der rsync-Push (drop-in `push-azure.conf`) noch auf die gestoppten ALTEN VM-IPs `57.162.26.130`/`135.222.208.253` zielt → Priors erreichen aktuell keine VM.
6. **LAN-PC (Linux!):** Compose `global-openclaw-memory` running(4) – Neo4j-Projektgraph `127.0.0.1:17687` (healthy), Cognee-API `127.0.0.1:18011` (HTTP 200, RC=0), Cognee-Graph-Neo4j (healthy), nginx-API; Mirror-Bestand `vm1/` (11 Dateien, Stand 25.12.) + `vm2/` (12 Dateien, Stand 22.12.) inkl. `lbug_l2_w1_w10.arrow` (7,7 MB / 19,6 MB), `asi_arch_memory.db`, `leontief_atlas_priors.json`, `dual_graph_state.json`, Receipts. Sync-Cron läuft alle 10 min, defaultet aber auf die ältesten Rollback-IPs `172.191.172.47`/`20.121.136.17` → Mirror faktisch eingefroren (letzter Durchlauf 14:34:02Z ohne neue Daten). `ladybug_cpg_v27.lbug` ist NICHT auf dem LAN (zentrale CPG-DB fehlt als lokale Kopie).
7. **Bicep-Fix noch NICHT im Staging:** staged `bicep/shadow_dual_vm_ersin5.bicep` SHA256 `df209986…026cbe` (VM1=VM2) ≠ lokal `34509650…4e3ed22`; `tests/test_ersin5_dual_vm_bicep.py` fehlt im Staging komplett – bestätigt die Runbook-Aussage „nächster Source-Sync“.

## 2. Azure Control-Plane (E1; az RC=0)

| Feld | VM1 `shadow-vm1` | VM2 `shadow-vm2` |
|---|---|---|
| vmId | `ac0cda72-b870-46dc-b8dc-f4306c36faee` | `ffd213ef-2df1-4871-9e7f-d099ac2e10ba` |
| Größe/Ort | `Standard_E8bds_v6`, eastus2 | `Standard_E8nds_v6`, eastus |
| Power/Prov | `VM running` / `Succeeded` | `VM running` / `Succeeded` |
| Public/Private IP | `20.7.147.218` / `10.41.1.4` | `20.84.49.17` / `10.40.1.4` |
| OS-Disk | `shadow-vm1-os-512`, 512 GB Premium_LRS | `shadow-vm2-os-512`, 512 GB Premium_LRS |
| Data-Disks | keine (`[]`) | keine (`[]`) |
| Tags | Migration:ersin5, Project:SHADOW, Role:azure_primary_multirole | Role:azure_heavy_verifier |
| Erstellt (UTC) | 14:16:46 | 14:16:50 |

Peering: `peer-to-shadow-eastus2` (remote `10.41.0.0/16`) und `peer-to-shadow-eastus` (remote `10.40.0.0/16`) je `Connected`/`FullyInSync`/`Succeeded`. az-Default-Account ist `basar.ersin3` (Sub `Warned`); ersin5-Sub wurde read-only per `--subscription` erreicht; kein Login geändert.

## 3. IMDS (E1; COMPUTE-RC=0, NETWORK-RC=0, beide VMs)

IMDS bestätigt aus dem Gast heraus: vmId, vmSize, subscriptionId `f0378b3f…`, RG `rg-shadow-prod`, Location, 512-GB-OS-Disk, Ubuntu 24.04 (`24.04.202612220`), SecureBoot+vTPM, Private-IP + Subnet (`10.41.1.0/24` bzw. `10.40.1.0/24`), Rollen-Tags. `publicIpAddress` am NIC leer (Standard-SKU-PIP) – Public-IPs wurden über die Control-Plane verifiziert.

## 4. SSH-Systemreadback VM1/VM2 (E1, ~14:38 UTC)

| Prüfung | Ergebnis (beide VMs identisch, sofern nicht differenziert) |
|---|---|
| vCPU / RAM | `nproc=8`; MemTotal 65.836.384 (VM1) / 65.836.388 kB (VM2) |
| Disks | 512G-NVMe-OS-Disk (511G-Root, ext4 `/` 495G, 4,1G belegt) + zusätzliche 440G lokale NVMe OHNE Mountpoint; keine Data-Disks |
| OS/Kernel | Ubuntu 24.04.5 LTS; `7.0.0-1027-azure`; `is-system-running`=running |
| Cloud-Init | `status: done` (cloud-init 26.2) |
| Versionen (nur lesend) | git 2.43.0; Python 3.12.3; cargo/rustc/node NICHT installiert |
| SHADOW-Units | `list-units`/`list-unit-files` (shadow/movy/sui): leer, RC=1 – nichts aktiv, nichts installiert |
| Prozesse/Ports | keine SHADOW-Prozesse (nur Readback-Self-Match); `ss -tln` nur `:22` und `:53` |
| User-Units | nur Systemdefaults (dbus & Co.), keine shadow-User-Units |
| Prod/Deploy | `/srv/shadow/prod/data/memory`+`ipc` leer; `venvs/` leer; `/opt/shadow` fehlt (RC=2) |
| Peering-Ping | VM1→10.40.1.4 und VM2→10.41.1.4: je 3/3, 0 % Loss, RC=0 |

## 5. Quell-Staging (E1)

| Datei (`bundle/`, beide VMs) | Größe | SHA256 (live gemessen) | Runbook-Match |
|---|---|---|---|
| `base-head.tar.gz` | 68.436.454 B | `52459499d233c74af3e508f6599097801531b210f16e69ecbac09e3656a31c9c` | ✓ |
| `overlay.tar.gz` | 3.466.277 B | `657d57c570e861450c1e93739cc2aa67243510301c22afa33f404a172003f35c` | ✓ |
| `manifest.json` | 21.416 B | `bf191c16d066e1a667870360fac19eba6935cb7d1bb91beef42b96db0c308faf` | ✓ |
| `deletions.txt` | 2 B | `7eb70257593da06f682a3ddda54a9d260d4fc514f645237f5ca74b08f8da61a6` | ✓ (0 Deletions) |

Manifest: `head 56d5a0b3405e8de6d2ace829f735f929f68fa5b6`, Branch `feat/openclaw-sync`, **187 Overlay-Einträge**, `deletions: []`, Footer `STAGING_ONLY_NO_PRODUCTION_GO` / `e2:0` / `e3:0` / `full_loop_accepted:false`. `repo/`: extrahierte Worktree-Kopie ohne `.git` (git fatal RC=128; 400 MB; 7.596 Dateien; inkl. `%SystemDrive%/`- und `.pkg147_*`-Artefakten). **Keine Installations-/Builderfolg-Behauptung** – kein cargo/rustc/node, keine venvs, kein Build beobachtet. Bicep-Fix-Lücke: staged SHA `df209986…` ≠ lokal `345096…`, Test-Datei fehlt im Staging.

## 6. Jetson Orin (E1, 14:42 UTC)

- **Health:** up 6 d; 7,2 GiB RAM (5,2 GiB verfügbar); `/` 456G (43 %); Load 0,17; `nvidia-smi` antwortet (Orin/nvgpu).
- **Leontief-Timer:** `shadow-jetson-leontief.timer` aktiv (alle 5 min, Persistent); Hauptprozess zuletzt 15:37:51 CET mit `ExecMainStatus=0` (~12,4 s CPU/Zyklus).
- **Priors-Bestand:** frisch in `~/shadow1/data/memory/shadow_ipc/` (15:37 CET: arrow 105.306 B, json 265.458 B, sbf 29.525 B, domain_gap_hypotheses.json 66.061 B); stabiler Satz in `data/memory/` (20.12.: json 21.611 B, sha256 `d8addb55…58b8a`; kuzu_cpg_projection.arrow 12,5 MB; kuzu_db 270 MB; sync_delta_log.jsonl 130 MB); weitere Kopien in `data/jetson_leontief/`, `pkg149_fin1`-Stage; kanonischer Export-Pfad `pkg157_6098b2ff`.
- **Aktives Handicap:** jeder Unit-Zyklus scheitert mit `status=255/EXCEPTION` am rsync-Push auf die alten VM-IPs (57.162.26.130/135.222.208.253) – Priors werden lokal frisch erzeugt, erreichen aber keine VM (Re-Pointing ausständig; entsprechend Owner-Korrektur hier nur dokumentiert, nicht umgestellt).
- `/srv/shadow` existiert auf Jetson nicht (Worker-Root `/home/or/shadow1`); keine shadow-System-Units; keine lbug-Artefakte.

## 7. LAN-PC ff@192.168.178.61 (E1)

- **Linux-Host** (bash, `/home/ff`) – nicht mehr das historische Windows-Bild. Health: up 12 h 58 m; 14 GiB RAM; `/` 212G (54 %).
- **Docker `global-openclaw-memory` running(4):** Projektgraph-Neo4j 5.26 (healthy, `127.0.0.1:17687`), nginx-API (`127.0.0.1:18011`), Cognee 1.6.13 (healthy), Cognee-Graph-Neo4j (healthy); Cognee HTTP `200` RC=0; Listener inkl. `:17687`, `:18011`, `:18789/:18790` (OpenClaw-Gateway), Tailscale `100.94.163.112`.
- **Graph-Mirror-Bestand** (`/home/ff/shadow1_mirror`, 57 MB): `vm1/` 11 Dateien (Stand 25.12. 03:03) und `vm2/` 12 Dateien (Stand 22.12. 20:12) – u. a. `asi_arch_memory.db` (9,7/9,8 MB), `lbug_l2_w1_w10.arrow` (7,7/19,6 MB), `leontief_atlas_priors.json` (1,7/2,3 MB), `dual_graph_state.json` (1,2 MB), `graphnosis.gai`, `helix_graph_vector.sqlite3`, `ladybug_migration_receipt_v27.json`, `move_rules.metta`, `verified_findings_ledger.jsonl` (vollständige Größen im JSON).
- **Sync-Zustand:** Cron alle 10 min aktiv, aber Skript-Defaults zeigen auf `azureuser@172.191.172.47`/`azureuser@20.121.136.17` (älteste Rollback-IPs, tot) → jede Runde nur `warn: missing`; letzter Durchlauf `done 14:34:02Z (vm1_files=11, vm2_files=12)` ohne neue Daten; `neo4j MERGE ok`. Env-Overrides (`SHADOW_VM1_HOST`/`SHADOW_VM2_HOST`) vorhanden, vom Cron ungenutzt.
- **`ladybug_cpg_v27.lbug` fehlt auf dem LAN** – zentrale aktuelle CPG-DB existiert dort nicht (nur Receipts + L2-Arrow).

## 8. Deployed Infra vs. Application Staging vs. Production

- **Deployed Infra (E1):** beide VMs laufend, korrekt dimensioniert, gepaert, Cloud-Init done – Infra-Deployment erfolgreich; Infra ≠ Anwendungsabnahme.
- **Application Staging (E1):** Quellbundle hash-verifiziert (HEAD `56d5a0b3` + 187 Overlay-Dateien, 0 Deletions, identisch auf beiden VMs) + extrahierter Repo-Baum ohne `.git`; Prod-Skelett leer; kein Toolchain/venvs/Build; Bicep-Fix noch nicht synchronisiert.
- **Production NOT started (E1):** keine Units/Prozesse/Ports/Opt-Deploy; Manifest-Footer selbst `STAGING_ONLY_NO_PRODUCTION_GO`, `e2=0/e3=0/full_loop_accepted=false`.

## 9. Verbleibende Datenmigration (Voraussetzungen & offene Punkte)

1. Prod-Daten (`/srv/shadow/prod/data/memory`) auf neuen VMs leer; Quellen: LAN-Mirror (22./25.12.) + Jetson-Frisch-Priors; Restore nur bei Hash-/Schema-/Reader-Parität als „exakte Kopie“, sonst als Rebuild bezeichnen.
2. `ladybug_cpg_v27.lbug` nirgends lokal/LAN vorhanden → Wiederherstellung nur aus alten ersin3-Snapshots (9, read-only, extern; alte Sub `ReadOnlyDisabled`) oder Rebuild.
3. Jetson-Prior-Push muss von alten VM-IPs auf die neuen VMs umgestellt werden (aktuell fehlschlagend, status 255) – Umstellung nur nach Coordinator-Freigabe.
4. LAN-Mirror-Sync muss auf die neuen VMs umgestellt werden (aktuell älteste Rollback-IPs; Mirror eingefroren) – Umstellung nur durch ihren Owner bzw. nach Freigabe.
5. Bicep-Cloud-Init-Fix + Test in beide Staging-Trees übernehmen (nächster Source-Sync).
6. Toolchain/venvs aufbauen, nativen Build/Test + r2-Manifest + unabhängige Prüfung; danach finaler Commit, commitgebundene CI, gestufter VM2→VM1-Rollout (Runbook-Plan). **Per Owner-Korrektur wurden diese Schritte von dieser Session NICHT begonnen.**

## 10. Gemessener Nutzen & Restrisiken

**Nutzen (durch diesen Readback messbar belegt):** VM-Identitäten/Größen/Disks/IPs/Peering aus drei unabhängigen Quellen (ARM/IMDS/SSH) verifiziert; Staging-Bundle hash-identisch auf beiden VMs und runbook-konform (HEAD `56d5a0b3…`, exakt 187 Overlay-Einträge, 0 Deletions); Produktiv-Nichtstart negativ bewiesen; die beiden konkreten gebrochenen Datenpfade (Jetson→alte VM-IPs status 255; LAN-Sync→älteste Rollback-IPs) punktgenau lokalisiert; Bicep-Fix-Lücke im Staging per Hash gemessen.

**Restrisiken:** `repo/` ohne `.git` (HEAD-Bindung nur über Manifest+Bundle-Hashes); 187 Overlay-Einzeldateien nicht dateiweise gegen das Manifest geprüft (nur Archiv-Ebene); LAN-Mirror-Stand 22./25.12. – spätere Prod-Daten existieren nur in alten Snapshots (aktuell nicht zugreifbar); `ladybug_cpg_v27.lbug` ohne LAN-Kopie (Wiederherstellung hängt an alter Subscription oder Rebuild); Jetson berechnet Priors, die derzeit keine VM erreichen (verlorene Zyklen bis Re-Pointing); Setup-Status ist Momentaufnahme (14:38Z: keine Toolchain) – kein Endzustand.

## 11. Nicht behauptet / Ehrliche Grenzen

- Kein Setup-/Installations- oder Builderfolg auf den VMs behauptet (cargo/rustc/node fehlten zum Beobachtungszeitpunkt).
- Kein E2/E3/Full-Loop; lokale Readbacks sind nie E2.
- Alt-VMs (57.162.26.130/135.222.208.253) bewusst NICHT kontaktiert; nur ihre Referenzen in Jetson-/LAN-Konfigurationsdateien gelesen.
- Die 187 Overlay-Einzeldateien wurden nicht Datei-für-Datei gegen das Manifest verifiziert (nur Archiv-SHA256s + Manifest-Selbstkonsistenz; Einzelfach-Check als Follow-up möglich).
- Quoting-Hazard bestätigt (doppelte Anführungszeichen werden in der Windows→SSH→bash-Kette entfernt); Compound-Befehle + echte RCs via Single-Quote-Gruppierung; parallele Ergebnisse kommen completion-ordered (VM-Zuordnung über Ping-Ziele gesichert).

## 12. Referenzen

- `docs/reports/2026-12-29-ersin5-dual-vm-deployment.json` (extern: Receipt Succeeded)
- `docs/reports/2026-12-29-ersin5-deployment-runbook.md` (extern: Sollwerte, Migrationsregeln, Staging-SHAs)
- `docs/reports/2026-12-29-pkg162-active-vm-role-runner-readback.json` (Vorgänger-Readback alter VMs)
- Strukturierte Evidenz: `docs/reports/2026-12-29-ersin5-runtime-readback.json`

## 13. Abgleich mit dem verbindlichen Runbook-§6-Planzusatz (nach Readback ergänzt, 2026-12-29T14:51:56.959Z)

**Gate-Disziplin (E1):** Von dieser Session wurde KEIN §6.2/§6.3-Schritt angestoßen: kein Golden-Bundle, kein Snapshot, kein Fabric-/OTLP-Deploy, kein Push/Commit, kein Produktivstart, keine Jetson-/Mirror-Umstellung. Nur Readbacks; laufende reversible Arbeiten wurden nicht angetastet.

**Ist-Nachweise vs. §6:**

- **§6.1.1 Graph-Restore:** LAN-/Jetson-Bestände E1-inventarisiert (Dateien, Größen, Stände); `ladybug_cpg_v27.lbug` fehlt auf LAN (E1) → wird konform als **Rebuild** geführt, nicht als exakte Wiederherstellung. SHA-256-/Schema-/Reader-Probe der Mirror-Einzelbestände noch NICHT durchgeführt (nächster Gate-Schritt); neue VMs tragen keine Graph-Bestände (`prod/data/memory` leer) – kein Restore erfolgt, kein divergierender Doppel-Writer entstanden; VM2 als kanonischer Graph-Writer aktuell inaktiv (gar keine Units).
- **§6.1.2 Parallele Builds:** keine Toolchain auf beiden VMs (cargo/rustc/node fehlen, `venvs/` leer; 8 vCPU je VM E1-bestätigt = 16 gesamt, nicht pro VM); Builds noch nicht begonnen; Ein-Writer-pro-Build-Target damit unverletzt; VM2 führt kein Movy (gar keine Units).
- **§6.1.3 Live-Readback/SSOT:** nur gemessene Identitäten berichtet; kein SSOT-/Config-Update, kein pauschales `ersin5=True`, historische IPs/Konten als datierte Historie erhalten.
- **§6.2.4 Golden-Bundle/LAN-Mirror:** nicht erstellt; Mirror eingefroren (22./25.12.), Sync-Defaults auf älteste Rollback-IPs (`172.191.172.47`/`20.121.136.17`); Umstellung wartet auf Build/Reader-Gate + Generationsanker; Jetson-Push auf alte VM-IPs scheitert weiterhin (rsync 255) – bewusst NICHT umgestellt.
- **§6.2.5 Snapshots:** keine erstellt (nur read-only az).
- **§6.2.6 Fabric/OTLP:** keine Aktion; What-if/Deployment hinter den Gates.
- **§6.3.7 Source-Freeze/r2:** kein finaler Commit/Push (Worktree `56d5a0b3` + dirty); Staging-Bundle ist r1-Stand mit Footer `STAGING_ONLY_NO_PRODUCTION_GO`.
- **§6.3.8 Produktivstart:** nicht begonnen (E1 negativ: keine Units/Prozesse/Ports/Opt-Deploy); `E2=0/E3=0/full_loop_accepted=false`.

**Abweichungen/Besonderheiten (E1-gemessen):**

1. Staging `repo/` ohne `.git` (`rev-parse` RC=128): Binär-Bindung für §6.1.2 künftig nur über Manifest-Head `56d5a0b3405e8de6d2ace829f735f929f68fa5b6` + Archiv-SHA256s möglich; git-basiertes Staging wäre als Gate-Entscheidung nachzurüsten.
2. Bicep-Cloud-Init-Fix fehlt im Staging (staged SHA `df209986…` ≠ lokal `345096…`; Test-Datei fehlt) – bekannt, für nächsten Source-Sync eingeplant (Runbook §4).
3. Jetson: Worker OK (`ExecMainStatus=0`), Unit-Ergebnis aber `exit-code` wegen rsync 255 auf gestoppte Alt-IPs – frische Priors erreichen bis zur Gate-Umstellung keine VM.
4. LAN-Mirror eingefroren; Cron aktiv mit toten Quell-IPs; `neo4j MERGE ok` läuft weiter.
5. Lokaler `neo4j-openclaw-ro`-MCP (`127.0.0.1:17687`) derzeit nicht verbindbar (Laptop-Docker aus, Retry-after 14:31Z) – §6.1.1-Reader-Probe sollte gegen den gesunden LAN-Reader `ff@192.168.178.61:17687` bzw. künftige VM-Reader erfolgen, nicht gegen lokalen Docker.
6. Kein Toolchain-Stand zum Beobachtungszeitpunkt (14:38Z) – Momentaufnahme, kein Rückschluss auf Setup-Erfolg/-Fortschritt.

