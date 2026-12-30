# SHADOW Ersin5 – Unabhängige Evidenz-Vorprüfung (READ-ONLY), 2026-12-29

- **Task:** PKG162-ERSIN5-EVIDENCE-PRECHECK (shadow-evidence-reviewer, beauftragt von shadow-coordinator)
- **Zusatzauftrag (Inter-Session):** read-only Mitprüfung des Plan-Gates §6 im Ersin5-Runbook; Ist-Nachweise und Abweichungen berichten.
- **Prüffenster:** 2026-12-29 ca. 15:27–16:05 GMT+1 (14:27–15:05 UTC).
- **Einstufung:** E1 (reine Infrastruktur-/Staging-/Readback-Nachweise). **E2=0, E3=0, full_loop_accepted=false. KEIN GO.**
- **Schreibaktionen dieses Prechecks:** ausschließlich diese neue Datei. Azure/VMs ausschließlich Lesezugriffe; lokale Temp-Dateien nach Gebrauch gelöscht; pytest-Cache im Worktree-.venv-Betrieb entstanden. Keine Produktivstarts, keine Mainnet-TX, keine DB-/Graph-Resets, keine Gateway-/Credential-/Modelländerungen. Alte VMs 57.162.26.130/135.222.208.253 nicht kontaktiert.

## 1. Methodik

- Azure CLI 2.94.1 (Host): account show/list, deployment group list/show, vm list -d, disk show, vnet list, vnet peering list/show, nsg list, public-ip list, snapshot list, resource list, deployment sub list, monitor activity-log list, role assignment list – alles read-only.
- SSH (BatchMode, Keys vm2_key.pem / shadowvm2_key.pem, azureuser): IMDS-Readback (169.254.169.254, api-version 2021-02-01), cloud-init status --format=json, Hardware (nproc/free/lsblk/df), systemctl list-units/list-unit-files, ps, ss -tln, crontab -l, find/ls, sha256sum, jq, tar tzf, privates ICMP (je 3 Pakete je Richtung).
- Staging-Verifikation: eigene jq+sha256sum-Schleife über alle Manifest-Einträge pro VM; zusätzlich vollständige lokale Parität (Manifest per scp in Temp, alle 187 Dateien lokal per SHA256 gehasht).
- Lokal (Worktree C:/Users/User/Desktop/Shadow1-openclaw-wt, .venv Python 3.12.15/pytest 9.2.0): pytest tests/test_ersin5_dual_vm_bicep.py, az bicep build --stdout (kanonischer JSON-Vergleich), git-Zustand.

## 2. Bicep / What-if / Deployment

### 2.1 Bicep-Quelle (bicep/shadow_dual_vm_ersin5.bicep, 8322 B, lokale SHA256 34509650699c53ac549096743f738f72de1e93cd7173a8f4681793cea4e3ed22)
- VM1 shadow-vm1 eastus2 Standard_E8bds_v6, VM2 shadow-vm2 eastus Standard_E8nds_v6; je eine 512-GiB-OS-Disk Premium_LRS, **keine dataDisks**; statische Privat-IPs 10.41.1.4/10.40.1.4; VNets 10.41.0.0/16 + 10.40.0.0/16 mit je snet-shadow /24; Peering beidseitig (allowVirtualNetworkAccess/allowForwardedTraffic true, keine Gateways); Ubuntu 24.04 LTS (server/latest), disablePasswordAuthentication, SystemAssigned-Identity; Rollen-Tags azure_primary_multirole / azure_heavy_verifier, Migration:ersin5.
- NSG je VM **nur** Allow-SSH-Admin-Only (Inbound, Tcp 22, prio 1000, Quelle adminSourceIpPrefix-/32) – live gemessen 195.14.217.16/32; keine öffentlichen Framework-Ports, kein 0.0.0.0/0.
- Cloud-Init nur Basis-VM: Pakete (build-essential, clang, cmake, z3, python3-pip/venv, git, curl, jq, rsync, sqlite3 …), growpart/resize_rootfs, RemoveIPC=no, mkdir /srv/shadow/{prod,staging,venvs}+data/memory+ipc, chown+linger, Marker /etc/shadow_base_ready; **kein App-Start**; Output applicationDeployment = NOT_DEPLOYED_SEPARATE_GATED_STEP.
- Aktuelle Substitution: __ADMIN_USER__-Platzhalter + var cloudInit = replace(cloudInitTemplate, '__ADMIN_USER__', adminUsername) (Zeilen 61/62/66).

### 2.2 Regressionstest tests/test_ersin5_dual_vm_bicep.py – unabhängig nachgelaufen
- **4 passed in 0.89 s, PYTEST_RC=0** (lokal, 2026-12-29 ~15:50 GMT+1). Asserts: Größen/Regionen/512-GiB-Bootdisks ohne dataDisks; Rollen/Privat-IPs/Peering/keine Legacy-Endpunkte; kein App-Autostart + korrekte __ADMIN_USER__-Substitution; SSH admin-scoped, keine 0.0.0.0/0.

### 2.3 az bicep build
- **RC=0**. Frisch gebautes ARM-JSON (31840 B, Pretty-Print) **kanonisch identisch** mit committiertem bicep/shadow_dual_vm_ersin5.json (15464 B, minifiziert; SHA256 0ddce7e312b74d7f7dbf6aebc7837b93e8f3d895cdc0d2f7a3454f261d8ce586) – Vergleich via ConvertFrom-Json/ConvertTo-Json -Compress: ARM_JSON_CANONICAL_EQUAL. Das committierte Compiled-Artefakt entspricht dem aktuellen Bicep-Stand.

### 2.4 What-if (docs/reports/2026-12-29-ersin5-dual-vm-whatif.json, 20278 B)
- status Succeeded, error leer; **12× Create, 0 Modify/Delete/Ignore/NoChange**. Ressourcen: 2 VMs, 2 NICs, 2 NSGs, 2 Public-IPs, 2 VNets, 2 Peerings – deckt exakt das Dual-VM-Set ab, kein Fabric.

### 2.5 Deployment (docs/reports/2026-12-29-ersin5-dual-vm-deployment.json, 19573 B) vs. Live
- Deployment shadow-dual-vm-ersin5-20261229: **Succeeded, 2026-12-29T14:17:28.170012Z**; gespeicherte JSON ist mit live az deployment group show identisch (Name/State/TS/Outputs). az deployment group list: genau dieses eine Deployment im RG.
- Outputs: vm1Id/vm2Id (…/providers/Microsoft.Compute/virtualMachines/shadow-vm1|shadow-vm2), vm1PrincipalId ea33b952-1cd2-43ae-a7cd-fc4178c7a33c, vm2PrincipalId 1ab1eb97-b6d7-453a-b0b7-4f22aff74510, vm1PublicIp 20.7.147.218, vm1PrivateIp 10.41.1.4, vm2PublicIp 20.84.49.17, vm2PrivateIp 10.40.1.4, osDiskSizeGB 512, applicationDeployment NOT_DEPLOYED_SEPARATE_GATED_STEP.

## 3. VM-Infrastruktur: Azure × IMDS × SSH (alles konsistent)

| Merkmal | VM1 shadow-vm1 | VM2 shadow-vm2 |
|---|---|---|
| vmId (az = IMDS) | ac0cda72-b870-46dc-b8dc-f4306c36faee | ffd213ef-2df1-4871-9e7f-d099ac2e10ba |
| Region / Size | eastus2 / Standard_E8bds_v6 | eastus / Standard_E8nds_v6 |
| Power | VM running | VM running |
| IPs (az = IMDS) | pub 20.7.147.218, priv 10.41.1.4 (snet 10.41.1.0/24) | pub 20.84.49.17, priv 10.40.1.4 (snet 10.40.1.0/24) |
| OS-Disk | shadow-vm1-os-512, 512 GiB Premium_LRS, Attached (az disk show = IMDS diskSizeGB 512) | shadow-vm2-os-512, 512 GiB Premium_LRS, Attached |
| CPU / RAM / Root | 8 vCPU, 62 GiB, / 495 GiB (1 % belegt) | 8 vCPU, 62 GiB, / 495 GiB (1 % belegt) |
| Lokale NVMe | 440 GiB ephemeral, ungemountet (kein Managed Data Disk; IMDS dataDisks leer) | 440 GiB ephemeral, ungemountet |
| Image / Security | Ubuntu 24.04 LTS (24.04.202612220), secureBoot+vTPM true | dito |
| Cloud-Init | status done, extended_status done, errors[] leer, datasource Azure | dito |
| Marker | /etc/shadow_base_ready = 'SHADOW base VM ready; application deployment is a separate gated step' | dito |
- Anmerkung zur Formulierung „keine Zusatzdisk“ im Runbook: korrekt für gemanagte Disks; die v6-Größen bringen jeweils zusätzlich eine ungemountete lokale 440-GiB-NVMe (ephemer) mit.
- **Peering:** peer-to-shadow-eastus und peer-to-shadow-eastus2 je **Connected, peeringSyncLevel FullyInSync** (az show, beide Richtungen). **Privates ICMP:** VM1→VM2 3/3, 0 % loss, RTT 6,2–12,8 ms, RC=0; VM2→VM1 3/3, 0 % loss, RTT 7,1–11,8 ms, RC=0.
- Uptime bei Readback ~23–28 min – konsistent mit Boot ~14:12–14:16 UTC nach Deployment 14:17 UTC.

## 4. Staging-Bundle und 187 Overlay-Hashes (beide VMs)

### 4.1 Struktur (auf beiden VMs identisch)
- /srv/shadow/staging/pkg162-ersin5-20261229/bundle/{manifest.json 21416 B, base-head.tar.gz 68436454 B, overlay.tar.gz 3466277 B, deletions.txt 2 B}; repo/ mit 7596 Dateien, 56 Top-Level-Einträgen, **ohne .git**.
- **Findung S1:** repo/ ist ein entpackter Snapshot, kein Git-Checkout. Die HEAD-Bindung 56d5a0b3… ist ausschließlich über Manifest+Bundle-Hashes belegbar (git rev-parse auf der VM unmöglich).

### 4.2 Bundle-SHA256 – von mir auf beiden VMs neu berechnet (VM1 == VM2 == Runbook)
- manifest.json: bf191c16d066e1a667870360fac19eba6935cb7d1bb91beef42b96db0c308faf
- base-head.tar.gz: 52459499d233c74af3e508f6599097801531b210f16e69ecbac09e3656a31c9c
- overlay.tar.gz: 657d57c570e861450c1e93739cc2aa67243510301c22afa33f404a172003f35c

### 4.3 Manifest (Schema shadow.ersin5.staging-bundle.v1)
- created_utc 2026-12-29T14:21:16.854246Z; branch feat/openclaw-sync; head 56d5a0b3405e8de6d2ace829f735f929f68fa5b6 (= Worktree-HEAD, während des gesamten Prechecks unverändert, keine neuen Commits); 187 overlay_files; 0 Pfade mit Leerzeichen; deletions.txt leer (2 B CRLF) → **0 Deletions**; overlay.tar.gz 187 Einträge; base-head.tar.gz 8759 Einträge.

### 4.4 Overlay-Hash-Verifikation (eigener Lauf pro VM: jq @tsv + sha256sum)
- **VM1: 187/187 match, 0 MISSING, 0 MISMATCH.** **VM2: 187/187 match, 0 MISSING, 0 MISMATCH.**

### 4.5 Lokale Quell-Parität (alle 187 Dateien im Worktree gehasht)
- **183/187 byte-exakt, 0 lokal fehlend, 4 Abweichungen** – alle vier sind Post-Bundle-Änderungen (Bundle 14:21 UTC):
  1. bicep/shadow_dual_vm_ersin5.bicep – staged df209986443a27310e0f29bc516ac635e8d75af4a8006261a7249a64ea026cbe (Vor-Fix-Form: ${adminUsername}-Interpolation in der Multi-Line-Cloud-Init, kein replace) vs. lokal 34509650… (__ADMIN_USER__+replace). **Die Runbook-§4-Korrektur ist real und NOCH NICHT im Staging.**
  2. bicep/shadow_dual_vm_ersin5.json – staged 7f9ef4a9305ab959ac630677bad5637369df01c35f766041a6f1139df7f02ff5 vs. lokal 0ddce7e3… (kompiliert aus korrigiertem Bicep).
  3. docs/00-AGENT-COMMUNICATION.md – live fortgeschrieben (Worktree dirty 224→235 Einträge allein während des Prechecks).
  4. docs/reports/2026-12-29-ersin5-deployment-runbook.md – u. a. §6-Zusatz nach 15:32 GMT+1.
- **tests/test_ersin5_dual_vm_bicep.py (lokal SHA256 23e1ca8cd35af0906c160dab46b8259af75ffe4d59fcf5045840cdce4890b319) fehlt im Overlay komplett.**
- **Findung S2 (kritischste r2-Voraussetzung):** Das Staging hinkt dem Worktree genau um diese Sync-Nachholmenge hinterher; der angekündigte Source-Sync ist zwingend, bevor irgendetwas aus dem Staging gebaut/abgenommen wird.
- Deploy-Anmerkung: Die LIVE-VMs belegen eine korrekt funktionierende adminUsername-Substitution (chown/linger/Marker als azureuser) – das tatsächlich deployed Template war funktional; die Vor-Fix-Form liegt nur im Bundle.

### 4.6 Hygiene (Findung S3)
- 45/187 Overlay-Dateien sind Nicht-Produkt-Artefakte: 42× .pkg147_* (Scratch) + 3× %SystemDrive%/ProgramData/Microsoft/Windows/Caches/*.db (Windows-Caches); repo/ enthält entsprechend ein Top-Level-Verzeichnis %SystemDrive%. Für r2 auszuschließen bzw. explizit zu scopen (§6.3.7 fordert den Ausschluss von Scratch-/Dump-Artefakten).
- EOL: Overlay = Working-Tree-Bytes (CRLF erhalten; ci.yml i/lf w/crlf) – Staging ist ein Working-Tree-Snapshot, nicht git-normalisiert. Der finale Commit muss die EOL-/Normalisierungsstrategie festlegen, sonst brechen Hash-Paritäten bei Checkout.

## 5. Trennung Infrastruktur vs. Anwendung – belegt

- RG-Inventar (az resource list): 18 Ressourcen = 12 Dual-VM-Infra-Ressourcen (identisch mit What-if-Set) + 6 Fabric-Ressourcen (→ 5.1 Abweichung).
- Beide VMs: **0** laufende shadow/movy/kuzu/neo4j-Services, **0** enabled Units, **0** passende Prozesse, Docker nicht installiert, crontab leer, gelauscht wird nur auf sshd (22) und systemd-resolved (53, lokal).
- /srv/shadow/prod: **0 Dateien**; Deployment-Output applicationDeployment = NOT_DEPLOYED_SEPARATE_GATED_STEP; Staging ausschließlich unter /srv/shadow/staging.

### 5.1 ABWEICHUNG F1 – Fabric bereits deployt, ohne die §6.2.6-Belege
- Im RG existieren 6 Fabric-Ressourcen (alle eastus): cosmosshadowhkchd3hcrbvel3u (DocumentDB, Succeeded), aisearchshadowhkchd3hcrbvel3u (Search), dce-shadow-hk-chd3hcrbvel3u (DCE), foundryshadowhkchd3hcrbvel3u (AIServices), log-shadow-hk-chd3hcrbvel3u (LAW), appi-shadow-hk-chd3hcrbvel3u (App Insights).
- Sie sind NICHT Teil des geprüften Deployments (What-if 12 Create; Outputs ohne Fabric). az deployment group list: nur 1 Deployment; **az deployment sub list: leer** – es existieren keine Deployment-Receipts in dieser Subscription für den Fabric-Block.
- Activity-Log (3-Tage-Fenster): Cosmos write Started 14:51:49 UTC / Accepted 14:51:51 UTC; Foundry accounts/write Started 14:51:49 UTC → Succeeded 14:52:44 UTC, projects/write 14:52:49 UTC, deployments/write 14:52:52 UTC; Caller jeweils **basar.ersin5@web.de**. Fabric-Deploy also ~14:51–14:53 UTC, d. h. nach dem Dual-VM-Deploy (14:17 UTC) und vor dem §6-Zusatz.
- **Microsoft.Authorization/roleAssignments/write 4× FAILED (14:52:45–47 UTC)** – der von §6.2.6 geforderte RBAC-Readback ist damit aktuell nicht erfüllt; Grundkläung + Nachtrag nötig.
- Rollenzuweisungen im RG (az role assignment list, read-only): [ { "principal": "fb6931ad-7235-4355-88d9-28fbba25e06e", "role": "Reader", "scope": "/subscriptions/f0378b3f-2882-43e9-97ee-c07cd45d0ae6/resourceGroups/rg-shadow-prod", "type": "ServicePrincipal" }, { "principal": "34f1e07b-9e3f-42cd-a935-199949f027af", "role": "Reader", "scope": "/subscriptions/f0378b3f-2882-43e9-97ee-c07cd45d0ae6/resourceGroups/rg-shadow-prod", "type": "ServicePrincipal" } ]
- Tags der Fabric-Ressourcen: environment=cloud-fabric-hk, managedBy=Bicep, project=SHADOW, **owner=basar.ersin2** (Naming-Inkonsistenz zum tatsächlichen Caller/Konto ersin5 – kosmetisch, aber SSOT-relevant).
- Einordnung: Das Deploy lag vor dem verbindlichen §6-Zusatz; gleichwohl fehlen jetzt die dort geforderten Belege (What-if VOR Deploy in f0378b3f…, getrenntes Deployment mit Receipt, RBAC-/Schema-/LAW-Readback). Nachlieferung oder explizite Owner-Entscheidung/Dokumentation erforderlich. Nur Cosmos+Foundry wurden per Activity-Log datiert (gefensterte Abfrage); die übrigen 4 Fabric-Ressourcen sind zeitlich nicht einzeln belegt (Gleichzeitigkeit plausibel).

## 6. Übertragbarkeit alter R1/R123/R4-Erfolge auf den neuen Stand: NEIN

- Alle zitierten Belege messen ALT-Substrat (alte VMs 57.162.26.130/135.222.208.253, teils Commit 7d2d77b1-Umfeld bzw. pkg162-unified-Staging der ALT-VM2), nicht die neuen ersin5-VMs (andere vmIds, kein natives Build/Test dort, Staging ohne finale Fix-Form):
  - **R1** (docs/reports/2026-12-29-pkg162-r1-vm2-fixture.json): E1; Fix-Datei-Hashes vor/nach belegt; **131 passed, RC=0, 16,03 s auf ALT-VM2** (venv /srv/shadow/venvs/shadow/bin/python3; Transfer scp azureuser@135.222.208.253); lokal 105+26 passed RC=0; E2=0/E3=0.
  - **R123** (docs/reports/2026-12-29-pkg162-r123-coordinator-counterexamples.json): status REPRODUCED_REQUIRES_FIX; Redelivery-Recovery ohne Fortschritt (3 Reads, Page 512 konstant) + Authority-Lücke (Target-Triple autorisiert fremdes Run/Package/Checkpoint); Fix offen; E2=0/E3=0.
  - **R4** (docs/reports/2026-12-29-pkg162-r4-role-cli.md §9): **13/14 rust_controller-Runs rc=0** (04:01:13–04:05:11 UTC, exklusiver ALT-VM2-Staging-Slot), pkg30 rc=101 44/46 (pyarrow fehlt auf ALT-VM2), Movy-Pool-v2 4/4; E1, E2=0; pending: pyarrow-Entscheidung, framework_adapters-Follow-up.
  - Active-VM-Role-Runner-Readback und Predeploy-Readback: Scope ausdrücklich Alt-IPs; E2=0/E3=0.
- coordination.json: release_pass=false, full_loop_accepted=false.
- **Schluss:** Übertragbar ist nur Methodik/Wissen, keine Abnahme-Evidenz. Für r2 benötigt: native Neuläufe (pytest + cargo) auf VM1/VM2 mit echten RCs/Logs, R123-Fix + Replay, R4-Nachläufe (14. Run/Rest), Movy-Test-4-Nachlauf – alles auf Ersin5-Substrat.

## 7. §6-Gate-Mitprüfung (Owner-Zusatz im Runbook) – Ist-Bewertung

### 7.1 Zeit-Claims
- §6 demoviert 15–20-Minuten-Build- und <4-Minuten-Deploy-Angaben korrekt zu „kein Nachweis“. Ist-Seite geht darüber hinaus: Auf den neuen VMs existieren **überhaupt keine gemessenen Build-/Restore-/Deploy-Zeiten** (noch nichts gebaut). Keine textliche Abweichung; Voraussetzung „gemessene Wiederholung“ vollständig offen.

### 7.2 Restore-Claims
- „VM2 ist kanonischer Graph-Writer“: auf dem neuen Stand **unbelegt** – /srv/shadow/prod leer (0 Dateien), kein Role-Runner deployt, alte Rollenverträge (movy_only_primary / ZERO ALL Movy) sind alt-VM-gebunden; Bicep-Tags tragen nur azure_heavy_verifier/azure_primary_multirole. Fehlt: neuer, trägergebundener Rollenvertrag + Writer-/Reader-Readback nach Applikations-Staging.
- ladybug_cpg_v27.lbug: konsistent als **Rebuild** geführt (§3/§6.1) – ehrlich und mit Ist vereinbar (kein lokaler/LAN-Kopie-Nachweis im Runbook). LAN-Inventar (.61) wurde in diesem Precheck nicht geprüft (außerhalb Scope) und benötigt einen eigenen Readback-Report (SHA/Schema/Reader-Probe je Bestand).
- Cross-Tenant-Restore alt→neu: §3 „derzeit nicht belegt“ – konsistent mit meinem Login-Befund: die ersin3-Subscription ist im aktuellen Konto nicht sichtbar; der Stopp-Zustand der Alt-VMs ist von hier **nicht unabhängig verifizierbar** (Fremdangabe Runbook).

### 7.3 Release-Claims
- §6.3-Gates (Source-Freeze/r2 erst nach R1–R4-Diffs, nativen Tests, Gegenbeispielen, F-27/F-28, Secretscan, neuem hashgebundenem Manifest; Produktivstart nur mit Backup/Rollback + unabhängigem r2-GO; E2/E3 nur mit echten orthogonalen Zeugen) sind mit dem Ist vereinbar: HEAD unverändert 56d5a0b3…, kein Commit/Push, release_pass=false, keine Snapshots, kein Produktivstart. Zustimmung ohne Vorbehalt.

### 7.4 Fehlende Voraussetzungen (Ist-Lücken), die §6 stillschweigend annimmt
1. **Rust-Toolchain:** cargo/rustc auf BEIDEN VMs nicht vorhanden (Readback ~14:50 UTC; nicht im Cloud-Init-Paketset). Native Cargo-Tests (§6.3.7) blockiert bis rustup-Installation mit Versionsbeleg.
2. **Python-Umgebung:** System-pytest fehlt; ABER /srv/shadow/venvs/shadow existiert inzwischen auf beiden VMs (erstellt 14:47–14:49 UTC durch fremden Writer – §6.1 „bereits laufende reversible Schritte“, kein Konflikt, nicht angetastet) mit pytest 9.2.0, duckdb, polars, agent_framework, a2a, azure_ai_search u. v. m.; VM2-Venv enthält __editable__.sui_shadow_audit_workflow-0.1.0.pth, VM1 (Stand Readback) nicht – Asymmetrie ist vom Writer zu schließen; bei Readback liefen keine Install-Prozesse mehr.
3. **Source-Sync ist Pflicht:** 4/187 Hash-Abweichungen + fehlender Ersin5-Test belegen Staging ≠ Worktree (→ 4.5/Findung S2).
4. **CI-Runner:** commitgleiche CI setzt einen Runner voraus; der alte shadowvm2-ci lief auf der gestoppten ALT-VM2; auf neuer VM2 existiert kein Agent. Provisioning-Entscheidung offen.
5. **Fabric (→ 5.1/F1):** bereits 14:51–14:53 UTC deployt ohne What-if-Receipt; RBAC-Writes FAILED; Schema-/LAW-Readback fehlt.
6. **Rollback/Backup:** 0 Snapshots im RG (konsistent mit §6.2.5), damit ist der Rollback-Pfad auf ersin5 noch unbewiesen; §6.3.8 verlangt Backup/Rollback + Restore-Test vor Produktivstart.
7. **Overlay-Hygiene:** 45 Scratch-/Cache-Artefakte sind aktuell ENTHALTEN (§6.3.7 fordert Ausschluss; „nicht pauschal löschen“ – also scopen/ausschließen im Bundle-Prozess).
8. **pyarrow-Entscheidung** (R4 §9, ALT-VM2-Umgebungslücke) muss für die NEUEN Venvs explizit getroffen werden (pkg30-Suite benötigt es).
9. **Rollenverträge:** neue, vmId-gebundene Verträge (VM1 Movy-fähig / VM2 ZERO ALL Movy) fehlen noch als Repo-Dokument mit Readback-Anker.

## 8. Evidenzliste für das finale r2-Manifest

**Source:** finaler Unified-Commit (SHA, Branch, Push-Receipt); neue Bundle-Triple-SHA256 nach Resync (inkl. korrigiertem Bicep + tests/test_ersin5_dual_vm_bicep.py + ohne die 45 Artefakte); vollständige Datei-Parität lokal↔VM1↔VM2 (Re-Verify wie hier, 100 %); EOL-/Normalisierungsstrategie; optional Base-Tarball-Parität gegen git archive HEAD (derzeit nur Struktur- und Hash-Nachweis des Tarballs selbst).
**Test:** native pytest-Läufe auf beiden VMs (Venv-Pfad, Python/pytest-Versionen, RCs, Logs; mindestens R1-Suiten und pkg162-Suiten); cargo check/test je VM nach rustup (rustc/cargo-Version, Cargo.lock-SHA); R123-Fix + Replay (Redelivery-Fortschritt + Authority-Bindung), R4-Nachläufe (14. Run/Rest), Movy-Test-4-Nachlauf; Secretscan-Receipt.
**Dependency:** rustup-/Toolchain-Beleg; pip freeze + SHA je Venv (inkl. pyarrow-Entscheidung); Runner-Provisioning + CI-Pipeline-Run-Receipt (commitgleich); azure-targets/environments-Konfig-Stand; identity-/Rollenbelege (VM-PrincipalIds, neue Rollenzuweisungen nach RBAC-Fix).
**Graph:** neuer VM2-Writer-Rollenvertrag (Repo-Dokument + vmId); Graph-/Korpus-Spiegel auf LAN .61 mit Quelle/Generation/SHA-256/Reader-Readback je Bestand; ladybug_cpg_v27 als Rebuild klassifiziert ODER exakte Kopie nach Hash-/Schema-/Reader-Parität; Jetson-Umstellung nur nach gleichem Snapshot-/Generationsanker.
**Rollback/Backup:** Rollback-Definition für ersin5 (Redeploy-Bicep + Bundle-Replay vs. Restore) mit Restore-Test und gemessener Dauer; Snapshot-Set nach §6.2.5 (Zeitstempel, Disk-IDs); Alt-Bestände-Stopp-Beleg (ersin3 read-only) als datierte Historie; Fabric-Rollback-Plan (ersatzloses Löschen oder Deaktivierung) falls Fabric nicht gebraucht wird.

## 9. Grenzen dieses Prechecks

- Alt-VMs nicht kontaktiert (Auftrag); deren Stopp aus diesem Login nicht prüfbar (Subscription im Konto nicht sichtbar) – Runbook-Angabe als Fremdclaim übernommen und als solche gekennzeichnet.
- LAN-PC .61 und Jetson nicht geprüft (außerhalb Scope).
- Base-Tarball nur über Bundle-SHA + Eintrags-/Dateizahlen verifiziert; keine per-Datei-Base-Parität gegen lokales HEAD (r2-Empfehlung oben).
- What-if wurde nicht neu ausgeführt; Bewertung stützt sich auf die gespeicherte Receipt plus Live-Konsistenz aller 12 Ressourcen (voll vorhanden, keine Abweichungen).
- Fabric-Datierung nur für Cosmos+Foundry (Activity-Log-Fenster 3 d); Rollenzuweisungs-Abfrage nur RG-Scope.
- Zeitgleiche Aktivität eines fremden Writers (Venv-Aufbau 14:47–14:49 UTC) – alle VM-Zahlen sind momentaufnahmen-behaftet und zeitstempelt (Readbacks ~14:38–15:05 UTC).
- Worktree ist live (dirty 224→235 während des Prechecks; dieser Bericht erhöht es um 1) – Zahlen sind Stand 2026-12-29 ~16:05 GMT+1.

## 10. Ergebnis

- **Infrastruktur-Evidenz: BESTANDEN.** 12/12 Ressourcen konsistent über az/IMDS/SSH; Deployment Succeeded mit Output-Parität; What-if 12×Create/0 sonstige; Peering Connected/FullyInSync + ICMP beidseitig 0 % loss; NSG SSH-/32-only; Cloud-Init done ohne App-Start.
- **Staging-Evidenz: BESTANDEN mit Auflagen.** Bundle-Triple auf beiden VMs identisch und runbookgleich; 187/187 Overlay-Hashes auf beiden VMs korrekt; 0 Deletions; ABER Staging einen Source-Sync hinter dem Worktree (4 Drifts + fehlender Ersin5-Test) und 45 Hygiene-Artefakte.
- **Trennung Infra/App: BESTANDEN** auf Prozess-/Dateiebene; **ABWEICHUNG F1** beim Fabric-Block (frühzeitig deployt ohne §6.2.6-Belege, RBAC-Writes FAILED).
- **Übertragbarkeit R1/R123/R4: NEIN** – native Neuläufe auf Ersin5 erforderlich.
- **§6-Gate: inhaltlich tragfähig** (Zeit-/Restore-/Release-Versprechen korrekt demoviert); Voraussetzungen-Lücken nach 7.4 schließen, bevor §6.2/§6.3-Schritte starten.
- **KEIN GO. E2=0, E3=0, full_loop_accepted=false.** F-27/F-28 unangetastet; keine Secrets ausgegeben; einzige schreibende Aktion: diese Datei.

## Anhang A – Revidierte Quellen (alles read-only gelesen)
docs/reports/2026-12-29-ersin5-deployment-runbook.md (inkl. §6-Zusatz); docs/reports/2026-12-29-ersin5-dual-vm-whatif.json; docs/reports/2026-12-29-ersin5-dual-vm-deployment.json; bicep/shadow_dual_vm_ersin5.bicep/.parameters.json/.json; tests/test_ersin5_dual_vm_bicep.py; docs/reports/2026-12-29-pkg162-r1-vm2-fixture.json; docs/reports/2026-12-29-pkg162-r123-coordinator-counterexamples.json; docs/reports/2026-12-29-pkg162-r4-role-cli.md; docs/reports/2026-12-29-pkg162-active-vm-role-runner-readback.json; docs/reports/2026-12-29-pkg162-current-runtime-predeploy.json; docs/coordination.json (current_execution, Ausschnitt).

## Anhang B – Hash-Tabelle (SHA256)
- manifest.json (beide VMs, identisch): bf191c16d066e1a667870360fac19eba6935cb7d1bb91beef42b96db0c308faf
- base-head.tar.gz (beide VMs): 52459499d233c74af3e508f6599097801531b210f16e69ecbac09e3656a31c9c
- overlay.tar.gz (beide VMs): 657d57c570e861450c1e93739cc2aa67243510301c22afa33f404a172003f35c
- bicep/shadow_dual_vm_ersin5.bicep: staged df209986443a27310e0f29bc516ac635e8d75af4a8006261a7249a64ea026cbe / lokal 34509650699c53ac549096743f738f72de1e93cd7173a8f4681793cea4e3ed22
- bicep/shadow_dual_vm_ersin5.json: staged 7f9ef4a9305ab959ac630677bad5637369df01c35f766041a6f1139df7f02ff5 / lokal (committet) 0ddce7e312b74d7f7dbf6aebc7837b93e8f3d895cdc0d2f7a3454f261d8ce586 (kanonisch == frischer az-bicep-Build)
- bicep/shadow_dual_vm_ersin5.parameters.json: staged == lokal b0e2cdaa12b0828e315d9862df32f41a78f0dae0276d8bf8c47ab938f49ebfe0
- tests/test_ersin5_dual_vm_bicep.py (lokal, NICHT im Overlay): 23e1ca8cd35af0906c160dab46b8259af75ffe4d59fcf5045840cdce4890b319
- Overlay-Gesamtverifikation: 187/187 korrekt auf VM1 und VM2 (0 Missing/0 Mismatch); lokale Parität 183/187 (4 dokumentierte Post-Bundle-Drifts).

*Bericht: shadow-evidence-reviewer, 2026-12-29, Task PKG162-ERSIN5-EVIDENCE-PRECHECK. Read-only; kein GO; E2=0; E3=0; full_loop_accepted=false.*