# GCP-IAP wieder erreichbar; beide Gäste ohne Schreibkapazität — 17.12.2026

Rein lesender Nachlauf, UTC 14:33–14:34. Kein Build/Restart/DB-Write, kein Löschen, keine Konfigurations-/Credential-/ACL-Änderung. Maßgeblicher Desktop-Stand vor Readback: `1fa5bae1c9e946235b4e09fbc31b05fcc8f27560`, Remote identisch; CI [50076086899](https://github.com/SHADOWBASAR/Shadow1/actions/runs/50076086899) completed/success für genau diesen Berichtcommit, keine Gastabnahme. Viele fremde Dokument-/Movy-/Verifier-Änderungen lagen uncommitted im Hauptcheckout und wurden nicht übernommen.

## Zugang und Claims

`gcloud auth print-access-token --quiet` wurde nur auf Erfolg und Zeichenanzahl geprüft, **nicht ausgegeben**; Exit0. Der zuvor beobachtete Reauth-Fehler vom 17.12.14:27UTC ist für die folgenden konkreten IAP-SSH-Befehle aufgehoben, ohne dass dieser Agent `gcloud auth login` ausführte. Antigravity-Board `75874a49…/board.jsonl` unverändert: 357 Datensätze, SHA256 `0a79e8bebe4c0247fb4ba1b77519244f7b214ec582bd964df25e013f1b5fda08`, keine ACKs nach #357. #354 Primary und #356 Secondary sind exklusive fremde VM-Writer, #355 Azure. Ein Besitzerwunsch ersetzt keine belegte nichtüberlappende Dienst-/DB-Übergabe.

## Direkte Gastbefunde

| Gast | Befehl/Exit | Revision, Kapazität, Dienste |
|---|---|---|
| GCP Primary `shadow-spot-recovery`, Projekt `cs-poc-ztew0bop6s0tpsplajemt7d`, Zone `europe-west3-a` | `gcloud compute ssh … --tunnel-through-iap --quiet --command="date -u -Is; df -P /srv/shadow /dev/shm; git -C /opt/shadow/current rev-parse --short HEAD; systemctl show …"`, Exit0 um `2026-12-17T14:34:16+00:00` | Checkout `e191c2a9`; `/srv/shadow` `/dev/sdb`: 205314024 KiB total, 194811880 KiB used, `Available=0`, **100 %**. `/dev/shm`: 82 %, 10462628 KiB available. Rust active/running `NRestarts=0`; Movy-Orchestrator active/running `NRestarts=32`; Formal-Worker `activating/auto-restart`, `NRestarts=1446`. `df Available=0` trotz Differenz `total-used` ist der relevante Nicht-Root-Schreibwert; nicht zu „10GB frei“ umdeuten. |
| GCP Secondary `shadow-gcp-worker`, Projekt `groovy-camera-517513-i1`, Zone `europe-west3-b` | derselbe begrenzte IAP-Befehl gegen `/` und `/srv/shadow`, Exit0 um `2026-12-17T14:34:17+00:00` | Checkout `290d4f05`; `/dev/root` 121756080 KiB total, 121739696 KiB used, `Available=0`, **100 %** auf `/` und `/srv/shadow`. Rust active/running `NRestarts=0`; Orchestrator active/running `NRestarts=1`; Formal-Worker active/running im Momentbild, aber `NRestarts=6446`; PTB-Verifier inactive/dead. `active` plus 6.446 Restarts ist **kein** funktionaler Verifikationsnachweis. |

Azure getrennt um `2026-12-17T14:33:45+00:00` SSH Exit0: Checkout `290d4f05`; `/mnt` 32 % belegt, 199423588 KiB verfügbar, keine systemd-Jobs; Orchestrator/Formal active/running, L0–L9 failed timeout/status15 und Timer inactive. Kein eigener Start. Der vorherige [Gastbericht](2026-12-17-afternoon-guest-readback.md) dokumentiert Jetson User-Timer Exit0; das Jetson→Azure Receipt blieb älter als die empfangenen Dateien. Der zuletzt geprüfte Orchestrator-Gastdateihash entsprach `290d4f05`, nicht dem Desktop-Fix `ad2448dd`.

## Verbindliche Startgrenze und nächste Aktion

1. **Nicht** Cargo/Movy/Graph/Leontief/DB/IPC auf den beiden vollen GCP-Gästen starten oder mehr Worker aufsetzen. Keine DB- oder Korpuslöschung, keine blinde Kùzu-Kopie oder `git clean/reset`. F-27/F-28 schützen 28 Crates, Monitor und alle DB-/Evidenzbestände.
2. Aktueller #354-/ #356-Writer oder offizielle nachweisbare Übernahme: Geräte/Mounts/Inodes/DB-Writer und Dateibesitz identifizieren, **unabhängig restorable Snapshot/Backup** und Rollback belegen, Capacity per genehmigter Volume-Erweiterung oder verifizierter verlustfreier Auslagerung wiederherstellen. Geplante Kosten/Quota prüfen. Erst danach gestartete Dienste und exakte Binary-/Prozesshashes gegen getestete Revision zurücklesen.
3. #355 Azure-Writer: gesonderten L0–L9-Fehler unter freiem Datenträger/Backup beheben und aktuelle CPG/L2-/Jetson-Generationen samt Rust-Readerwirkung verifizieren. Aktive Orchestrator-/Formal-Units nicht doppelt starten.
4. Vor einer technischen oder wirtschaftlichen Akzeptanz bleiben echte target-bound Framework-Outputs, Patched-Negative-Control, Reader-Receipt und unabhängiger Verifier erforderlich. `E2=0`, `E3=0`, `full_loop_accepted=false`.

**Ergebnis:** Zugang wieder da, aber der eigentliche GCP-Startblocker ist auf **beiden** Gästen direkt belegt. Kein VM-Eingriff dieses Auftrags.
