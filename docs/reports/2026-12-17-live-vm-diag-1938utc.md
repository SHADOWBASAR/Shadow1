# LIVE-VM-DIAG-20261217-2020 — Abschluss 19:38 UTC

## Umfang und Quellenbindung

Read-only Diagnose vom 17.12.2026, Messfenster 19:26–19:38 UTC (20:26–20:38 MEZ). Dieser Bericht fasst bereits vorliegende direkte SSH/IAP-Toolrückläufe des Framework Engineers zusammen; für seine Erstellung wurde keine neue Gastprobe ausgeführt. Vergleichsbasis: `docs/reports/2026-12-17-verified-vm-status-1554utc.md` (15:52–15:54 UTC). Desktop-HEAD bei Diagnosebeginn `10988c22`; späterer lokaler Fortsetzungsstand `692329c8` ist kein Gastdeployment. Fremde Dirty-Dateien wurden nicht verändert.

Keine manuellen VM-Starts/Restarts, Builds, Deployments, DB-Öffnungen, Datenlöschungen, Credential-/ACL-Änderungen oder Mainnet-Transaktionen. In diesem Abschluss ausschließlich diese neue Berichtsdatei geschrieben. Prozesszustand, installierte Binary und Gastcheckout werden getrennt ausgewiesen.

## Azure Heavy-Verifier

- Ziel: `azureuser@20.55.83.42`, Gastcheckout `/opt/shadow/current` `290d4f0` (im früheren vollständigen Readback `290d4f057411f11803c1e88b485d8aef36b93019`).
- 19:26:44 UTC: Load 2.31/2.60/2.78; RAM 62 GiB total, 47 GiB available; `/mnt` 182 GiB frei, SHM 32 GiB frei. Prozess-CPU aus `ps` ist zeitlich gemittelter Prozesswert, kein Host-CPU-Auslastungsbenchmark: Rust 60.7 %, Python-Orchestrator 59.4 %.
- Rust PID3130536 active/running, NRestarts11, Start 19:05:01 UTC. Orchestrator PID2501676 und Formal PID2501677 laufen unverändert seit 11:16:12 UTC, NRestarts0. Diese Python-Dienste wurden nicht erneut gestartet.
- Journal 19:04:56 UTC: Vorgänger PID3069379 panicked at `src/main.rs:968:36`: byte index305263 liegt innerhalb des UTF-8-Zeichens `─` (305262..305265). Prozess-Exit101, automatischer systemd-Restart 19:05:01 UTC. Neustart ist kein Fix.
- L0/L9 weiterhin failed/timeout, ExecMainStatus15. Die sichtbaren älteren Journale vom 16.12. zeigen malformed Graph-JSON, erfolgreichen Kùzu-Staging-Swap und später SIGSEGV; das ist kein neu gemessener Absturz und beweist keine vollständige Kausalkette.
- 19:37:55 UTC, SSH Exit0: `/proc/3130536/exe` und `/usr/local/bin/shadow-rust-controller` beide SHA256 `fe40a438f3d744fb482d63378c84ba3bd01cff6faa1db418ff5306f42a001590`; installierte Movy-Binary `82f659019922f724e6c173d62309b2801319a43006d0327969ebb318b1549ee4`. `/mnt` nun 181 GiB frei. Hashgleichheit bindet laufende und installierte Binary, nicht die Buildherkunft zum Git-Commit.

## GCP Primary

- `shadow-spot-recovery`, Projekt `cs-poc-ztew0bop6s0tpsplajemt7d`, Zone `europe-west3-a`; Gast `e191c2a9`.
- 19:27:07 UTC, IAP-SSH Exit0: Load3.14/3.40/3.44, RAM44 GiB available. `/srv/shadow` `/dev/sdb` 196 GiB, 100 %, 668 KiB available; SHM46/56 GiB (82 %). Inodes später nur1 % belegt: Platzmangel, nicht Inode-Erschöpfung.
- Rust PID1988633 seit06:14:29 UTC, NRestarts0. Orchestrator zuerst PID334885 seit19:24:38 UTC, NRestarts49. Formal NRestarts2170, anschließend2177, kurzfristig aktiv und wieder beendet.
- Erste Prozessstichprobe zeigt sieben Movy-Zombies unter PPID334885. Spätere Zählung um19:29 ergab0. Das beweist keine dauerhafte Reaping-Korrektur; insbesondere ist kein kausaler Neustart zwischen genau diesen beiden Stichproben belegt.
- 19:29:35 UTC Formal-Journal: wiederholtes Errno28 beim Schreiben von Witness-Outputs; anschließend Traceback in `real_dual_solver_smt_racer.py:1435` → `_atomic_write_json`:781 → `json.dump` → `OSError: No space left on device`. SAT-Berechnung ohne persistiertes Resultat ist kein erfolgreicher Ende-zu-Ende-Lauf.
- 19:38:08 UTC, IAP-SSH Exit0: `/srv/shadow` Available0,100 %. Orchestrator nun PID375012/NRestarts51; Formal MainPID0/activating/NRestarts2193. Rust weiter PID1988633; `/proc/1988633/exe` und installierter Controller beide SHA256 `330ce17f0ba04007dbf03fcb9ca9612c319fb71a3216fb46eba367986ac50d3e`.

## GCP Secondary

- `shadow-gcp-worker`, Projekt `groovy-camera-517513-i1`, Zone `europe-west3-b`; Gast `290d4f05`.
- 19:27:07 UTC, IAP-SSH Exit0: Load3.13/3.26/3.29, RAM57 GiB available; Root117 GiB, Available0,100 %. SHM32 GiB verfügbar. Inodes später3 % belegt.
- Rust PID1364213 active, seit16.12.02:43:27 UTC, NRestarts0; Orchestrator PID872150 seit16.12.12:49:01 UTC, NRestarts1. Formal zuerst auto-restart/MainPID0/Exit1/NRestarts7658, um19:29 kurzfristig aktiv mit7670 Restarts. Kurzzeitiges active bedeutet hier nicht stabil.
- PTB-Verifier inactive/dead; ein späteres `systemctl show` wies einen abgeschlossenen Lauf 19:28:06–19:28:37 UTC aus. Inactive allein beweist bei einem zeitgesteuerten Job keinen Ausfall. Sichtbare Journalfehler zu fehlendem SHM-Bus und `ipc_smt_witnesses` stammen vom16.12.; nicht als neue Fehler ausgeben.
- 19:38:08 UTC: Root weiterhin0frei, Formal NRestarts7710; Rust/Orchestrator unverändert. Kombinierter IAP-Aufruf **Exit1**, weil `/proc/1364213/exe` Permission denied lieferte. Datum/df/systemctl und installierter SHA wurden ausgegeben: `/usr/local/bin/shadow-rust-controller` `fb748771d1b1aff586e3f5b5f23dbe0a20ba7e50985061628215464fb45f2f00`. **Kein laufender Binary-Hashbeweis auf Secondary.** Kein Versuch, die Zugriffsgrenze zu umgehen.

## Jetson

- `or@192.168.178.36`, 19:26:45 UTC: Load0.16/0.12/0.06, RAM5.2 GiB available, Disk248 GiB frei, Swap23 MiB genutzt.
- Nutzer-Timer active/waiting; letzter Trigger20:24:07 MEZ. Oneshot inactive/dead mit Resultsuccess/Exit0 ist nach Abschluss erwartbar, kein Beleg für fehlenden Dienststart.
- `tegrastats --count` ist auf diesem Host nicht unterstützt. Die kombinierte SSH-Probe beendete sich zwar mit Exit0 (Fehler durch `|| true` maskiert), es gibt daraus **keinen GPU-Messwert**. Keine erfolgreiche GPU-Probe behauptet. Aktuelle Arrow-/Receipt-Bindung wurde nicht erneut geprüft; ältere Digestabweichungen aus Coordinator-Berichten bleiben separat.

## Probenqualität und Grenzen

Erste Ressourcenabfragen Azure, Primary und Secondary lieferten Exit0. Detailabfragen mit Shellvariablen waren teilweise durch lokale PowerShell-Expansion beschädigt: Azure-Prozesspfade blieben leer, GCP-Details endeten mit Syntaxfehler. Nur die fehlenden Teile wurden anschließend mit einfachen Befehlen wiederholt; die erfolgreichen Hashproben oben ersetzen keine fehlenden Daten der fehlerhaften Aufrufe. GCP-Journal meldet eingeschränkte Sichtbarkeit; leeres warning-Journal bedeutet deshalb nicht Fehlerfreiheit. Keine CPU/RAM-Reserve, Prozesszahl oder Exit0-Ausgabe wird als Frameworkwirkung/E2/E3 ausgegeben.

## Abschluss, Zuständigkeiten und nächste Schritte

Die Diagnose ist abgeschlossen; Änderungen samt Exitcodes wurden an `agent:shadow-coordinator:main` übermittelt. Keine weitere Gastabfrage für diesen Bericht.

1. Primary/Secondary: bestehende #354/#356-Writer müssen Handoff, passend restorable Backup/Snapshot, Zielgrößen und Kosten klären; erst danach nicht-destruktive Kapazitätsbehebung. Keine zusätzlichen Builds/Starts/Graphwrites auf den vollen Volumes.
2. Azure UTF-8: Coordinator bestätigt bestehenden exklusiven Fixowner `shadow-lead-dev`, Task `AZ-CONTROLLER-UTF8-PANIC-20261217`. Laut seinem Rücklauf lokaler Fix vorhanden, gezielte Cargo-Tests2/2 Exit0 und Guard28 grün; unabhängiger Review `86d4bd16-8a40-41e4-96f2-a581aeacb582` war noch laufend. Dies sind **Coordinator-gemeldete lokale Ergebnisse**, nicht hier erneut ausgeführte Tests und kein Gastdeployment. Keine parallele Bearbeitung von main.rs.
3. Anschließend nur zuständige VM-Owner: getestete Revision/Buildherkunft/Backup/Rollback, eng begrenzter Canary und Prozesshash-/Fehler-/Reader-Nachweis. Azure L0/L9 separat reparieren; Jetson aktuelle Generation an Reader binden. Keine doppelte globale Startaktion.

`E2=0`, `E3=0`, `full_loop_accepted=false` unverändert. Dieser Bericht dokumentiert Betrieb und Blocker, keine neue Gesamt-Abnahme.
