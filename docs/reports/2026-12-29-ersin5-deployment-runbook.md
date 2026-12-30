# SHADOW Ersin5 Deployment-Runbook (2026-12-29)

## 1. Verbindliche Zielregeln
- Lokale Entwicklung im OpenClaw-Worktree; Deploy nur mit exakter Quell-/Binary-Bindung, Backup/Rollback und Readback.
- Alle Graphen/kognitiven Speicher werden nicht-destruktiv auf den LAN-PC `ff@192.168.178.61` gespiegelt, mit Quell-VM, Commit, Generation, SHA-256 und Reader-Readback.
- VM1 = Movy; VM2 = ZERO ALL Movy. Keine Mainnet-TX, keine DB-/Graph-Resets, F-27/F-28 bleiben verbindlich.

## 2. Neue Infrastruktur (live verifiziert)
- Konto: `basar.ersin5@web.de`; Subscription `f0378b3f-2882-43e9-97ee-c07cd45d0ae6`; Tenant `fa8d125a-ecdd-4f88-abd4-377aa1a76090`; RG `rg-shadow-prod`.
- VM1 `shadow-vm1`: `20.7.147.218`, privat `10.41.1.4`, eastus2, `Standard_E8bds_v6`, 8 vCPU/64 GiB, vmId `ac0cda72-b870-46dc-b8dc-f4306c36faee`.
- VM2 `shadow-vm2`: `20.84.49.17`, privat `10.40.1.4`, eastus, `Standard_E8nds_v6`, 8 vCPU/64 GiB, vmId `ffd213ef-2df1-4871-9e7f-d099ac2e10ba`.
- Beide: eine 512-GiB-`Premium_LRS`-Bootdisk, Root ext4 ca. 495 GiB, keine Zusatzdisk; Cloud-Init `done`.
- VNet-Peering in beiden Richtungen `Connected/FullyInSync`; private ICMP-Readbacks erfolgreich.
- Bicep: `bicep/shadow_dual_vm_ersin5.bicep` + `.parameters.json`; What-if 12 Create/0 sonstige Änderungen; Deployment `shadow-dual-vm-ersin5-20261229` = `Succeeded`.
- Infrastruktur ist nicht mit Anwendungs-/E1-/E2-/E3-Abnahme gleichzusetzen. SHADOW-Dienste wurden durch das Basis-Cloud-Init nicht gestartet.

## 3. Alte Bestände und Migrationsgrenzen
- Alte `basar.ersin3`-VMs `57.162.26.130`/`135.222.208.253` bleiben unverändert, sind gestoppt; Start und Snapshot-SAS-Export scheitern mit `ReadOnlyDisabledSubscription`.
- Neun alte Snapshots sind read-only sichtbar; keine Managed Images/Recovery Vaults in `rg-shadow-prod`. Direkte Cross-Tenant-Kopie ist ohne reaktivierte alte Subscription oder vorhandenen Export derzeit nicht belegt.
- LAN-Mirror vorhanden: Sophia, Helix, Graphnosis, Ladybug-Migrationsbelege und `lbug_l2_w1_w10.arrow`. Zentrale aktuelle `ladybug_cpg_v27.lbug` ist bisher nicht als lokale/LAN-Kopie nachgewiesen. Wiederherstellung wird als exakte Kopie nur nach Hash-/Schema-/Reader-Parität bezeichnet, sonst als Rebuild.

## 4. Anwendungs-Staging (aktueller Schritt)
- Quellbasis: `feat/openclaw-sync` HEAD `56d5a0b3405e8de6d2ace829f735f929f68fa5b6` plus dirty PKG162-/Ersin5-Dateien.
- Kein finaler Unified-Commit/Push und kein r2-GO. Übertragung nur nach `/srv/shadow/staging/`, keine produktiven Units.
- Bundle auf beiden VMs verifiziert: Base SHA256 `52459499d233c74af3e508f6599097801531b210f16e69ecbac09e3656a31c9c`, Overlay SHA256 `657d57c570e861450c1e93739cc2aa67243510301c22afa33f404a172003f35c`, Manifest SHA256 `bf191c16d066e1a667870360fac19eba6935cb7d1bb91beef42b96db0c308faf`; 187 Overlay-Dateien, 0 Deletions.
- Bicep-Cloud-Init-Substitution nachträglich korrigiert und mit `tests/test_ersin5_dual_vm_bicep.py` abgesichert: **4 PASS RC0**, `az bicep build` RC0. Diese Korrektur wird mit dem nächsten Source-Sync in beide Staging-Trees übernommen.
- Nach nativem Build/Test: neues r2-Manifest und unabhängige Prüfung. Erst danach finaler Commit, commitgleiche CI und gestuftes VM2→VM1-Produktivrollout.

## 5. Nach jedem Deployment zu ergänzen
1. Exakter Commit, Bundle-/Binary-SHA256, Befehle und echte Exit-Codes.
2. IMDS-/SSH-Readback, Units, PIDs/argv/cgroup, Ports und Fehlerklassen.
3. Backup/Rollback-Pfad und Restore-Test.
4. Graph-Mirror-Zielpfade, SHA-/Generation und Reader-Readback auf LAN `.61`.
5. README/00-Hub/00-Master/SSOT/Memory erst nach verifiziertem Stand aktualisieren.

## 6. Nutzen- und Abhängigkeitsgate zu Plan §8 (Owner-Korrektur 2026-12-29)

Abschnitt 8 wird nicht als ungeprüfte Aktionsliste abgearbeitet. Die folgende Reihenfolge ersetzt voreilige Zeit-, Copy- und Produktivversprechen; bereits laufende reversible Builds, Restores und Readbacks dürfen sauber abgeschlossen werden.

### 6.1 Sofort sinnvoll und bereits disjunkt aktiv

1. **Graph-Restore (§8.1):** LAN-/Jetson-Bestände zuerst inventarisieren und mit SHA-256, Schema und Reader-Probe verifizieren. VM2 ist kanonischer Graph-Writer. VM1 erhält nur die für Movy/Leontief tatsächlich benötigten, generationsgebundenen Projektionen und Seed-/Control-Eingaben; keine pauschale Duplikation divergierender SQLite-/Graph-Bestände auf beide VMs. Ein fehlendes `ladybug_cpg_v27.lbug` wird als **Rebuild** geführt, nicht als exakte Wiederherstellung. `CFG_NEXT`/`DATA_DEP`/`TAINT_*`/`UPGRADED_FROM` und kognitive Brücken gelten erst nach echtem Reader-Readback als gefüllt.
2. **Parallele Builds (§8.2):** Zwei VMs mit je 8 vCPU ergeben 16 vCPU **insgesamt**, nicht 16 pro VM. Parallelität wird an RAM und gemessener Last ausgerichtet; die Angabe 15–20 Minuten ist kein Nachweis. Pro Build-Verzeichnis genau ein Writer, keine parallelen Cargo-Ziele auf demselben Target. VM2 erhält kein Movy-Binary und führt kein Movy aus. Binaries werden nur mit Commit-/Quell-SHA, Toolchain-, libc-/OpenSSL-Manifest und Smoke-Readback übernommen.
3. **Live-Readback und SSOT:** Nur gemessene Identitäten, Builds, Schemas, Reader und Dienste werden aktualisiert. Alte IPs, Konten und Commits bleiben als datierte Historie erhalten; es gibt kein pauschales `ersin5=True` und kein Löschen historischer Einträge.

### 6.2 Erst nach Build-, Test- und Reader-Gate

4. **Golden-Bundle und LAN-Mirror (§8.3):** Erst nach erfolgreichen nativen Tests und Graph-Readback entsteht ein versioniertes Bundle mit exaktem Commit, Binary-/Quell-SHA, Toolchain-/Runtime-Manifest und Restore-Probe. Eine Deploydauer von unter vier Minuten wird nicht vor einer gemessenen Wiederherstellung behauptet. `ladybug_cpg_v27.lbug` wird additiv und nicht-destruktiv in den LAN-Mirror aufgenommen; jeder Mirror erhält Quelle, Generation, SHA und Reader-Nachweis. Jetson-Ziele werden erst nach gleichem Snapshot-/Generationsanker umgestellt.
5. **Snapshots:** Inkrementelle OS-Disk-Snapshots werden erst nach erfolgreichem Build, Graph-Hydrierung und Rollback-Festlegung erstellt. Sie sind kein E1-/E2-/E3-Zeuge.
6. **Cloud-Fabric/OTLP (§8.4):** Nützlich für versionierte Suche, Wissen und Telemetrie, aber keine Voraussetzung für lokale Builds oder den späteren E1-Fuzzstart. Zuerst Bicep-Validierung und What-if in `f0378b3f-2882-43e9-97ee-c07cd45d0ae6`, dann getrenntes Deployment mit RBAC-/Schema-/LAW-Readback. Foundry/Cosmos-Reindex erfolgt erst auf dem finalen Commit; Zwischenindizes werden nicht als Releasebeleg ausgegeben.

### 6.3 Erst nach unabhängiger Freigabe

7. **Source-Freeze und r2:** R1–R4-Diffs, native Cargo-/Python-Tests, Gegenbeispiele, F-27/F-28, Secretscan und ein neues hashgebundenes Manifest müssen abgeschlossen sein. Erst danach erfolgen finaler Unified-Commit und Push; Scratch-/Dump-Artefakte werden ausgeschlossen, nicht pauschal gelöscht.
8. **Gestufter Produktivstart (§8.5):** Backup/Rollback, exakter Commit, Binary-SHA und unabhängiges r2-GO vorausgesetzt: zuerst VM2-Rollen und Reader, danach VM1-Movy/E1. Kein Timer-Kill, kein `model_specs_quarantine`, keine Mainnet-TX. Bis zu echten orthogonalen Zeugen und Patched-Control bleiben `E2=0`, `E3=0`, `full_loop_accepted=false`.

**Geänderte Reihenfolge:** Restore + Builds + Readbacks → native Tests → Golden-Bundle/Mirror + Snapshots → Fabric-What-if/Deploy → Source-Freeze/r2 → Commit/Push/commitgleiche CI → VM2 → VM1 E1. Nicht parallelisiert werden Schritte, die denselben Source-Stand, denselben Graph-Writer oder eine noch nicht bewiesene Release-Freigabe voraussetzen.

## 7. Verifizierter Zwischenstand nach den ersten Gates

- **Graph-Staging:** VM2 75/75 Dateien und VM1 8/8 Dateien remote per SHA-256 bestätigt; echte SQLite-/Arrow-/JSON-Reader auf beiden VMs. Keine Produktivschreibung. VM1 enthält nur Projektionen/Seeds. Die beiden L2-Bestände haben zusammen 84.387 Zeilen in unterschiedlichen Generationen, nicht die im Plan angenommenen 75.498. Der Ladybug-Rebuild ist inzwischen nativ ausgeführt; der direkte DB-Reader bestätigt 1.511.064 AstNode und 1.510.925 AST_CHILD-Kanten. Finale Receipt-/Mirror-/Tiefenwerte werden separat abgenommen; CFG_NEXT/DATA_DEP/UPGRADED_FROM bleiben ohne gegroundete Evidenz offen.
- **VM2-Toolchain:** Rust 1.101, pyarrow 27, ladybug 0.24.1, .NET 8/Boogie, sui-prover und Triple-SMT installiert; Movy-Binary nachweislich abwesend. Native Logs: 7/7 Basis- und 5/5 Fix-Sequenzen RC0. Die abschließende Movy-Flag-Closure ist mit 7/7 nativen Läufen und 15/15 Adaptertests RC0 bestätigt.
- **Fabric/OTLP:** `otlp-acceptance-dcr-ersin5` (`dcr-d0269fd7665f416b95fbc345a3ea60a6`) mit `transformKql=source`; Monitoring Metrics Publisher auf den neuen VM-MIs. Beide Exporter und OTLP-Timer aktiv, je 597 `shadow_`-Metrikzeilen. Direkter KQL-Readback bestätigte zuletzt je 7 Zeilen für VM1/VM2. Diese Zeilen sind E1-Heartbeat mit `GitCommit=unknown`, kein Anwendungs- oder Releasebeleg.
- **CI:** Agent 5.282.0 auf VM2 vorbereitet; `shadow-vm2-ersin5-ci` ist inzwischen live online im Pool `Default`. Commitgleiche Pipeline-Ausführung und Pool-/Sonar-Gates bleiben offen; keine PAT-/Credential-Änderung durch den Coordinator.
- **Historische Fehlzuweisungen:** Die zwei Reader-Grants auf alte VM-Principal-IDs bleiben unverändert erhalten; eine Löschung ist eine separate Owner-Entscheidung und kein automatischer Cleanup.
- **Danach abgeschlossen:** aktive Configs und Telemetrie-Status auf Ersin5 migriert; versionierte Reanchor-Kette Runde 1–5 mit final 66/66 lokalen Tests RC0. SuiTest-/Fuzz-Flag-Closure mit 7/7 nativen VM2-Läufen RC0; kein ungültiges `--typed-bug-abort` mehr auf `sui test`, der korrekte Python-`--test-ty`-Pfad bleibt erhalten.
- **VM1 abgeschlossen:** Movy 0.0.4 und Sui 1.85.2 installiert; alle 10 Subcommands geprüft, `setup.rc=0`, **9/9 native Läufe RC0** (n01–n09 inkl. CheatScenario und Workspace-Lib), Movy-Binary-SHA `2f1930e75e281793593277b579d2f8bf13e3192493b0f4634576a9694fb790b3`, Cargo-Slot frei.
- **Secret-Gate und Source-Sync:** 11 Archivdateien remediiert, 45 Hygiene-Tests RC0; alle geänderten Dateien in den Sonar-Blöcken secretfrei. Finales Overlay `clean-20261229T155315Z` mit 152 Dateien und SHA `db19094809e048d0a85b8b5c7accf1917f9648106730c62888a7fd126867f724`; VM1 und VM2 jeweils 152/152 VERIFIED mit Backups. Keine Deletions.
- **VM1-Postsync und Hydration:** alle 10 Movy-Subcommands RC0, R4-Flag-Vertrag bestätigt. Der begrenzte One-Shot hydrierte 3/3 Objekte (98 Ausführungen/14 Seeds) und TreeTracer wurde mit 17/17 Checks bestätigt. Die erweitere PKG163-Hydration erreichte 63/63 Objekte, 34 Pakete mit 1.415 Zielfunktionen und 12/12 Pyth-PriceInfoObjects per On-Chain-gRPC; `env.bin` (1.994.166 B) und `checkpoint_full` sind vorhanden. Kein persistenter Movy-/Produktivstart. Offen: zehn Katalog-IDs, 0x5 und eine Linkage-Dep.
- **R123 nativ abgeschlossen:** Die zwei Fehler waren veraltete Testverträge (fehlendes ACK vor Offset-Tail sowie überholte Unlimited-WITNESS-Erwartung). Nur `tests/test_pkg161_durable_outbox.py` wurde korrigiert; Produktionscode blieb SHA-identisch. Lokal 24/24 RC0, auf VM2 alle fünf Suiten **57/57 RC0**. Receipt: `docs/reports/2026-12-29-ersin5-r123-native-rerun.json`.
- **Jetson/LAN manuell verifiziert:** Generationsgleicher Jetson-Satz auf beiden VMs mit SHA-/Manifest-Nachweis und vom Coordinator wiederholtem `blend_equal=true`; LAN-Mirror VM2 75/75 und VM1 8/8 sowie Reader-JSONs jeweils RC0. Configs und Backups sind in `docs/reports/2026-12-29-ersin5-jetson-lan-sync.json` belegt. Die unattended rsync-Ebenen bleiben wegen nicht autorisierter Edge-Schlüssel blockiert; keine ACL-Änderung erfolgt.
- **VM2 PARALLAX und Frameworks:** Drei `sui-fork-real`-Staging-Prozesse auf `:9002/:9005/:9006` mit echten sui.rpc.v2-Readbacks. Die Patched-Control nutzt ein echtes v7→v8-Upgrade mit verschiedenen Bytecode-Digests und `PROVEN_DISTINCT_BYTECODE`; `e2_gate_eligible=false`, daher weiterhin E1 und keine E2-/E3-Hochstufung. Skry, Knowdit, sui-prover und Triple-SMT wurden nativ ausgeführt; Revela/v7 und Upstream-Abhängigkeiten bleiben offen. Report: `docs/reports/2026-12-29-ersin5-vm2-framework-runtime.json`.
- **PKG163 lokale Gates:** Single-SSD-Defaults implementiert (kein Cutover), Algebra A/C mit 77/77, Algebra B/D mit 163/163 Controller-Tests, CodeRabbit-Crosscut 35/35, Math-Reanchor 50/50 und Overwatch 15/15 RC0. Der Movy-Checkpoint-Helper nutzt jetzt `--checkpoint` mit Regressionstest RC0.
- **Ladybug-Rebuild und Mirror abgeschlossen:** Direkte VM2- und LAN-Reader bestätigen 1.511.064 AstNode, 2.771 CfgBlock und 1.510.925 AST_CHILD-Kanten; `COMPLETED`. Archiv-SHA `c712fd8538b4659ba519337f784e1c103a07c4a09ed2d01a07d4f0fe547bd604`, LAN-Receipt unter `ladybug_rebuild_20261229T185133Z/mirror_receipt.json`. Semantische Kanten und W11 bleiben offen; Report `docs/reports/2026-12-29-ersin5-ladybug-rebuild.json`.
- **Crosscut und Cognee geschlossen:** Der CodeRabbit-Crosscut-Rust-Test ist 3/3 RC0 nach absoluter SQLite-Link-/DLL-Konfiguration; Cognee-Persistenz ist mit 16 Warmstarts bei -0.40 und A/B-Auswahlwechsel bestätigt. Neo4j-L3 bleibt ohne Bestand gategebunden, kein Apply.
- **Weiterhin offen:** Golden-Bundle und Snapshots, native Gesamttests auf dem finalen Source-Stand, Edge-SSH-Auth oder Re-Routing, r2, Commit/Push/CI und gestufter Produktivstart.

