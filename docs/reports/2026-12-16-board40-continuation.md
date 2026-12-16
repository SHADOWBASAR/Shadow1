# Board40: v24.2 Fortsetzung und Live-Debug, 16.12.2026

## Umfang und Quellen

Coordinator hat die letzten **40 Originalnachrichten #318–#357 vollständig** gelesen, nicht lediglich Keywords. Die zuerst gekürzte Ausgabe wurde mit vollständigen Blöcken #325–330, #331–337, #338–343, #344–348 und #349–353 ergänzt; #318–324 und #354–357 lagen vollständig vor. Board: `75874a49-d105-4ef7-a962-42322acb806b/.system_generated/swarm/board.jsonl`, 357 Records, SHA256 `0a79e8bebe4c0247fb4ba1b77519244f7b214ec582bd964df25e013f1b5fda08`; spätere Kontrolle unverändert, keine Nachricht nach #357.

Die Entwicklungsergebnisse #325/#327/#330/#332/#333/#342/#343/#344 und korrigierten Tests #347 werden weiterverwendet. #350 ist ein historischer erfolgreicher Azure-Build-/Graphbericht. #354–356 sind exklusive neue VM-Aufträge, #357 ein Dokumentclaim, keine Rollout-Abschlussquittungen. Partnerboard und gemeinsame Plan-/Statusdateien nicht verändert. Eigene Workboard-Karte `67fa9823-c7c5-4615-9b39-13c2c3dbc67f`.

## Konkrete Reparatur, Commit und GitHub

- Ausgangsstand: sauberer Featurebranch `feat/movy-01-06-integration`, HEAD und Remote `290d4f057411f11803c1e88b485d8aef36b93019`. Voriger Push und 28 lokale Tests nicht wiederholt.
- GitHub Run [49706934230](https://github.com/SHADOWBASAR/Shadow1/actions/runs/49706934230) scheiterte an neun fehlenden Deny-Zeilen: `/foundry/`, `/skills-catalog/`, `/state/` in `.aiexclude`, `.geminiignore`, `.cursorignore`. Lokaler Check fand zusätzlich `/.openclaw/` und `/data/data/`.
- Vorhandener Generator `python3 scripts/indexing/render_ai_ignores.py --write`: ausschließlich **15 additive Ausschlusszeilen in drei Dateien**. Kein Allowlist-Ausbau, keine Gate-Abschaltung.
- `python3 -m unittest tests.test_index_allowlist -v`: **9 Tests, OK, Exit 0**. Die dort ausgegebenen Driftmeldungen gehören zu negativen Testfixtures.
- `python3 scripts/indexing/render_ai_ignores.py --check`: **0 Probleme / 3 Dateien, Exit 0**; `git diff --check`: Exit 0.
- Commit **`b13c52b7f226de40364dd7dbf4616d8514800190`**; gezielter Push erfolgreich, Remotehash zurückgelesen.
- [GitHub Run 49707707814](https://github.com/SHADOWBASAR/Shadow1/actions/runs/49707707814): **completed/success für exakt b13c52b7**. Ein vorheriger lokaler Wartebefehl hatte einen Python-Quotingfehler; die anschließende direkte GitHub-Abfrage lieferte obiges Endergebnis. Kein CI-Erfolg aus dem fehlerhaften Befehl abgeleitet.

## Neue passive VM-Belege des Coordinators

Alle drei Gastcheckouts melden `290d4f05`. Das ist nicht der Nachweis gleicher installierter Binaries. Die neue CI-Reparatur ist nicht auf Gäste deployed und ändert keinen Laufzeitcode.

| Gast | Dienste / Jobs beim Readback | Binärbelege | Offener Punkt |
|---|---|---|---|
| GCP Primary `shadow-spot-recovery`, Projekt `cs-poc-ztew0bop6s0tpsplajemt7d`, Zone `europe-west3-a` | Rust PID820452, Orchestrator PID820456 und Formal PID820443 active/running; L0–L9 PID758404 activating/start | Controller installiert **und /proc/820452/exe** `330ce17f0ba04007dbf03fcb9ca9612c319fb71a3216fb46eba367986ac50d3e`; Movy `79052ce3b0ea61f349185aff72f96cc32945894379d8315896e4265aa0b7860c` | Movy entspricht altem Azure-Backup aus #350, nicht neuem RocksCachedStore-Build. Prozesssnapshot enthielt keinen movy-Prozess, daher keine bestätigte Multi-Role-Fleet trotz aktivem Orchestrator. |
| GCP Secondary `shadow-gcp-worker`, Projekt `groovy-camera-517513-i1`, Zone `europe-west3-b` | Rust PID1364213, Orchestrator PID1364226 und Formal PID1364210 active/running; L0–L9 PID1495955 activating/start; laufende Jobs L0–L9 und PTB | Controller installiert `fb748771d1b1aff586e3f5b5f23dbe0a20ba7e50985061628215464fb45f2f00`; Movy identisch zum alten Primary-Movy oben. `/proc/1364213/exe`: **Permission denied, SSH Exit1** | Installationshash nicht als Prozesshash ausgeben; kein konkurrierender Start in laufende Jobs. |
| Azure `azureuser@20.55.83.42` | Rust PID3853213 active/running; Orchestrator inactive/dead; L0–L9 failed/timeout/status15, Timer inactive; PTB inzwischen success/status0 beendet, anschließend keine systemd Jobs | Controller `fe40a438f3d744fb482d63378c84ba3bd01cff6faa1db418ff5306f42a001590`; Movy `82f659019922f724e6c173d62309b2801319a43006d0327969ebb318b1549ee4`, beide exakt #350; beide `.bak_74cf6b3c`-Binaries vorhanden und gehasht | L0–L9 TimeoutStartUSec inzwischen30min; Partner-Owner-Abschluss fehlt weiter. Orchestrator am16.12.02:45:14UTC laut systemd kontrolliert gestoppt. |

`git diff 46e8d9e8..290d4f05 --stat -- rust_controller external_frameworks/movy` liefert keinen Delta. Für die passenden Azure-Binaries ist deshalb kein erneuter Cargo-Build allein wegen des neuen Checkouts erforderlich. Die unterschiedlichen GCP-Controllerhashes haben noch keine gleichwertige Build-Provenienz; kein pauschaler Alt-/Neubuild-Schluss daraus.

### Reproduzierbare Readback-Kommandos

- Je GCP-Gast: `gcloud compute ssh <oben genannter Host> --project=<oben genanntes Projekt> --zone=<oben genannte Zone> --tunnel-through-iap --quiet --command="git -C /opt/shadow/current rev-parse HEAD"`: beide Exit0. Historischer Reauth-Blocker gilt für diese neuen Probes nicht.
- Je GCP-Gast gleicher Transport mit `systemctl show shadow-rust-controller.service shadow-movy-orchestrator.service shadow-formal-worker.service shadow-movy-l0-l9-engine.service -p Id -p ActiveState -p SubState -p MainPID -p Result -p ExecMainStatus --no-pager`: Exit0.
- Gleicher Transport mit `sha256sum /usr/local/bin/shadow-rust-controller /usr/local/bin/movy /proc/<oben genannte PID>/exe`: Primary Exit0, Secondary Exit1 mit den genannten Teilbelegen.
- Secondary `systemctl list-jobs --no-pager`: Exit0, Jobs631448/633580 liefen. Primary `ps -eo pid,comm,pcpu,rss --sort=-pcpu`: Exit0; L0–L9-Python93.6%, Orchestrator29.1%, Controller5.5% im Snapshot, keine Vollleistungsabnahme.
- Azure Transport: `ssh -i C:\Users\User\.ssh\id_rsa -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=8 azureuser@20.55.83.42 <Kommando>`.
- Azure `systemctl show ... -p Id -p ActiveState -p SubState -p Result -p MainPID -p TimeoutStartUSec -p ExecMainStatus -p ActiveEnterTimestamp --no-pager`, `sha256sum` für beide Binaries und ihre `.bak_74cf6b3c`, `systemctl list-jobs --no-pager`: jeweils Exit0.
- Azure `journalctl -u shadow-movy-orchestrator.service -n 24 --no-pager`: Exit0. Vor kontrolliertem Stop Meldungen `no such table: function_call`, `move_struct`, `contract_functions` und Nullwerte beim Lesen von `shadow_unified_graph.sqlite3`. Das belegt einen Tabellen-/Pfadprüfbedarf, nicht bereits dessen Ursache oder Reparatur.

## Fachagenten und Graphwirkung

Direkt beauftragt: Framework-Engineer für Azure, Knowledge-Engineer für Graphen und typisierter Produktionsoperator für GCP; **kein LeadDev**. Zielaufträge enthielten Pflichtlektüre aller40Nachrichten, disjunkte Reportdateien, reale Readbacks, Schutz der Partnerclaims und F27/F28.

- GCP-Kind: externe Boarddatei durch Sandbox abgewiesen, kein Exec/IAP/Write verfügbar. Kein Gast erreicht, keine Datei geschrieben. Coordinator führte obige GCP-Checks selbst aus; keine ACL-Erweiterung oder Umgehung der Kindgrenzen.
- Knowledge: funktionsfähiges SSH/PyArrow, 40/40Nachrichten gelesen. [Detaillierter Gastbericht](2026-12-16-graph-board40-debug.md): CPG58062Projektionszeilen (nicht DB-Nodezahl), L2134893Zeilen noch14.12., lokaler Leontief2065Zeilen, Jetson196Zeilen, persistenter NVMe-Bindmount bestätigt. Kein neues CPG/L2-Paarreceipt gefunden in begrenzter Suche. JetsonDeliveryReceipt13.12. passt nicht zur Arrow-Datei16.12. Keine Graph-/DB-Writes.
- Framework: funktionsfähiges SSH, 40/40Nachrichten gelesen; [Azurebericht](2026-12-16-azure-board40-debug.md). Formal-Worker ebenfalls inactive, logrotate failed/status226. Historische L0–L9-Journals enthalten JSON-Parsewarnungen, Disk-I/O-Fehler, Timeout/status15 und Segfault/status11; ihre kausale Beziehung sowie ein erneuter Fehler nach Diskreparatur/Timeoutanhebung sind nicht belegt. Beobachtete Controller-Kindprozesse beweisen Aktivität, aber keine Identität eines Partner-Writers. Coordinator hat zusätzlich `/proc/3853213/exe` direkt gehasht: Exit0, `fe40a438f3d744fb482d63378c84ba3bd01cff6faa1db418ff5306f42a001590`, somit echte Prozess-/Installationsgleichheit.

## Noch auszuführende, getrennte Schritte

1. Exklusive Partnerwriter #354/#355/#356 müssen Build-/Startabschluss oder explizite Übergabe liefern. Keine Abschlussmeldung nach#357 beobachtet. Kein Doppelstart, kein Wiederholen bereits erfolgreicher Builds.
2. GCP-Movy-Binärstand gegen #350 korrigieren lassen, mit kompatiblem Build/Backup/Installations- und Prozesshash; anschließend Multi-Role-Prozesse und tatsächliche Arbeit nachweisen. Aktive Python-Dienste sind dafür unzureichend.
3. Azure: Orchestrator-Stopgrund/Ownerabsicht und DB-Tabellen-/Pfadfehler klären; L0–L9 erst nach sicherer Writer-/Backup-Prüfung kontrolliert betreiben. Timeout30min allein ist kein erfolgreicher Lauf.
4. CPG/L2/Jetson-Receipts vom zuständigen echten Publisher erneuern und tatsächliche Rust/UCB-Leserwirkung separat belegen. Keine Receipts aus Dateinamen/Zählerständen erfinden.

**Keine VM durch diesen Coordinator neu gestartet, keine Binary ersetzt, kein DB-/Corpusreset, keine autonomen Exploit-/PTB-Kampagnen gestartet. E2/E3 nicht hochgestuft; `full_loop_accepted=false`.**

## Nachtrag: Ressourcen und konkrete Statusreparatur

Die drei korrigierten Berichte erhielten unabhängig PASS für Text-/Evidenzkonsistenz (keine VM-Abnahme) und wurden als `9d1a97427b2c5ae067a32427a2c4822ce103604f` gepusht. [GitHub49710058459](https://github.com/SHADOWBASAR/Shadow1/actions/runs/49710058459) ist erfolgreich.

Neue GCP-Primary-Abfragen jeweils Exit0: CPUQuotaPerSecUSec/MemoryMax=infinity, OrchestratorMemoryCurrent3984089088Bytes; 12Worker konfiguriert. IPC ist laut `findmnt` tatsächlich **tmpfs**, keine SSD. RocksCache-Env-Eintrag wurde nicht ausgegeben. Statusdatei03:25:47UTC meldet81.28GBfreienRAM, 12SlotsRESTARTED mitLaufzeit00:00, KuzuBatchsubproc_timeout25s und2065LeontiefPriors. GespeichertegRPCReceipts/historischeZähler sind kein aktueller öffentlichergRPC/Pyth- oder RustReadernachweis.

Konkreter Fehler im Gaststatus: `EXECUTED_OK` trotz statischerAnalyseExit2 (`unexpected argument '--epoch'`) undFuzzExit0mitCompilerfehler. LokaleUrsache: `_execute_bounded_movy_target_run` verwendete `static_rc==0 OR fuzz_rc==0`. Repariert durch strikteBeiderfolgsklassifizierung mit Zeitüberschreitung/fehlendenResultaten/ungültigenExitcodes/CLI-Compilerfehlern als Fehler. `status_reasons` dokumentiertTeilfehler; Fehlerkennungvor240ZeichenTailkürzung; fehlendeNichtDictResultateverursachenkeinenUnpackingAbsturz. KeineCLIArgumente,Zielwahl,TimingoderVMKonfigurationverändert.

Integrationstest nachCoordinatorRandfallfix: `python3 -m pytest -p no:cacheprovider -q tests/test_v24_dynamic_execution_status.py tests/test_pkg66_knowdit_skry_movy17_gcp_loop.py -k "dynamic_movy or execute_bounded or execute_missing or false_returncode or run_bounded or select_gcp_dynamic_knn_movy_targets"` → **23passed,6deselected,Exit0**; CrateGuard28/oktrue/Exit0; DiffcheckExit0. **NichtaufVMsdeployed.**

SonarMCP: mainOK, keineFeaturecommitabnahme. GitLabPipeline3205417712failedfür290d4f05. SeparateMCPGitHub/CodeRabbit/AuthfehlerändernnichtdenerfolgreichendirektenGitHubCLIReadback. Elasticistjetzterreichbar,konkreteFunktionssuche0Treffer.

OwnernenntMOVY06; lokaleMOVY06IntegrationsdateienundManifestversion0.0.4bleibengetrennt. Boardweiter357; keinefremdenBridge-/JetsonWIPübernommen. DieVMPartnerclaims354–356habenweiterkeinebeobachteteÜbergabe.
