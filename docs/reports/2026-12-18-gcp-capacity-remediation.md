# GCP Capacity Remediation — 18.12.2026

Owner-authorisierte, nichtdestruktive Kapazitätswartung. Primärziel ist GCP Movy/Graph (`shadow-spot-recovery`); Azure bleibt Heavy-Verifier/Graph-Knoten, nicht Ersatz für die GCP-Movy-Flotte. Alle Antigravity-Boards blieben lesend; Board `75874a49…` hat weiter 357 Einträge, SHA256 `0a79e8bebe4c0247fb4ba1b77519244f7b214ec582bd964df25e013f1b5fda08`, keine sichtbare Freigabe nach #354–#357. Keine Graph-/Corpus-/Evidenzlöschung, kein DB-Reset, keine Mainnet-Transaktion, keine Credential-/ACL-Änderung.

## Preimage und Dateninventar

| Gast | Dateisystem und größte produktive Dateien | Präaktion |
|---|---|---|
| Primary `shadow-spot-recovery`, `cs-poc-ztew0bop6s0tpsplajemt7d/europe-west3-a` | `/dev/sdb`→`/srv/shadow` ext4, 196GiB, vor Wartung 640MiB frei. `prod/movy_engine/kuzu_cpg.db` 109615976448B, `prod/data/memory/kuzu_db` 70112550912B, kanonische `prod/data/memory/kuzu_cpg.db` 2464116736B, `movy_runs` 5.2GiB. | Rust, Movy-Orchestrator, Formal, Exporter, L0–L9-Timer und Neo4j aktiv. Quiesced: alle SHADOW-Writer/Timer/Neo4j gestoppt, PTB-Trigger zusätzlich gestoppt, `sync`. Preimage unter `/tmp/shadow-capacity-preimage-20261218T0000Z.txt`; aktive Unitliste gesichert. |
| Secondary `shadow-gcp-worker`, `groovy-camera-517513-i1/europe-west3-b` | `/dev/sda1`→`/`/`/srv/shadow` ext4, vor Wartung 117GiB/100%. `prod/data/data/memory/kuzu_db` 102627262464B, `prod/data/movy_engine/kuzu_cpg.db` 1237573632B, `movy_runs` 2.3GiB. | Rust/Orchestrator/Formal/Exporter aktiv; Formal hatte vor Quiesce 8776 Restarts. L0–L9/PTB inaktiv. Quiesced und `sync`; wegen `Available=0` konnte die Preimage-Datei auf dem vollen Gast nicht geschrieben werden, die präzisen Unit-/Diskreadbacks stehen in diesem Bericht und GCP-Snapshotmetadaten. |

## Nachweisbare Snapshots

| Snapshot | Quelle | Status |
|---|---|---|
| `shadow-primary-data-preexpand-20261218-0000` | exakt `shadow-spot-recovery-data`, 200GB pd-ssd | `READY`, Erstellzeit `2026-12-17T15:57:58.196-08:00` |
| `shadow-secondary-boot-preexpand-20261218-0000` | exakt `shadow-gcp-worker`, 120GB pd-balanced | `READY`, Erstellzeit `2026-12-17T15:57:58.201-08:00` |

Beide Snapshots wurden vor Diskänderungen per `gcloud compute snapshots describe` auf `sourceDisk`, `diskSizeGb` und `READY` zurückgelesen.

## Secondary: erfolgreich erweitert und kontrolliert wiederhergestellt

1. Aktiver Bootdisk `shadow-gcp-worker` von **120GB auf 250GB** erweitert; `gcloud compute disks describe` zurückgelesen: `250`, `pd-balanced`, `READY`.
2. Gast zuerst nur lesend: Disk 250G, Rootpartition `/dev/sda1` noch 119.9G, ext4; `resize2fs` allein meldete korrekt „Nothing to do“.
3. `/usr/bin/growpart /dev/sda 1` vergrößerte Partition1 von 251430879 auf 524060639 Sektoren; anschließendes online `resize2fs /dev/sda1` erweiterte ext4 auf 65507579 4K-Blöcke. Nachreadback: `/dev/sda1` 249.9G, `/` und `/srv/shadow` **243GiB total, 116GiB used, 127GiB frei (48%)**, Inodes 2%.
4. Nur vorher aktive, stabile Kernunits wieder gestartet: Exporter, Rust-Controller, Movy-Orchestrator, Formal-Worker. Nach 8s alle `active/running`, `Result=success`, `NRestarts=0`, MainPIDs 3358941/3358942/3358956/3358957. PTB-Verifier und L0–L9-Timer blieben absichtlich inaktiv; kein neuer Graph-/PTB-Job gestartet.

## Primary: Snapshot gesichert, Kapazität weiterhin Quota-blockiert

Aktiver Datendisk `shadow-spot-recovery-data` ist 200GB `pd-ssd`; regionale Quota `SSD_TOTAL_GB=250`, Nutzung **250**. Resize auf 400GB und auch 250GB wurde vom API mit `Quota 'SSD_TOTAL_GB' exceeded` abgewiesen. `DISKS_TOTAL_GB` ist dagegen 250/2048; die Sperre ist ausschließlich SSD-Regionalquota. `gcloud compute regions set-quota` existiert nicht; der zulässige nächste Weg ist der GCP Console/API Quota Increase Request für `SSD_TOTAL_GB` in `europe-west3`, durch Billing-/Quota-berechtigten Owner. Dieser Auftrag wurde nicht durch CLI umgangen.

Nach dem Resize-Fehler wurden Primary Formal, Orchestrator, Rust und Neo4j wieder gestoppt, um die letzten Blöcke nicht zu füllen. Exporter blieb aktiv für Diagnose. Letzter `df`: `/srv/shadow` 196GiB, 186GiB used, **332KiB frei, 100%**. L0–L9 war schon zuvor `core-dump`/failed und bleibt inaktiv; PTB-Timer/service inaktiv.

## Unabhängige Prüfung

Ein `shadow-evidence-reviewer` lieferte eine unabhängige read-only Gegenprüfung (Child-Run `8962b58d-1bf5-4243-9a0e-928502464cbb`, letzter Readback 2026-12-18 00:13:37 UTC): **Secondary-Kapazität/Mount PASS, Gesamtabnahme FAIL.** Beide exakten Snapshots `READY` und quellgebunden; Primary blieb Disk200GB, `/dev/sdb` ext4 und zuletzt nur 4096 Bytes verfügbar/100%. Secondary Disk250GB, `/dev/sda1` ext4 mit 135185788928 Bytes frei/48%, Controller und Orchestrator im Momentbild aktiv. Ein zehnminütiger rein lesender Zielzustands-Wartecheck endete Exit2, weil Primary400GB nicht erreicht wurde. Vorherige `agents_wait`-Versuche meldeten `not_found` bzw. `only collects collect=true`; anschließend wurde das Ergebnis über `sessions_history` vollständig gelesen. **Kein** Restore-Test, keine unabhängige DB-Integritäts-/No-Deletion-Prüfung und keine dauerhafte Dienststabilitätsquittung. Daher keine Gesamt-PASS-Abnahme.

## Offene Betriebsgrenzen

- Primary benötigt eine genehmigte regionale SSD-Quota-Erhöhung und danach ausschließlich eine Erweiterung des bereits gesicherten aktiven Datendisks + ext4-Readback. Kein Kopieren produktiver Kùzu-Daten auf den vorhandenen `pd-standard`-Disk ohne separates Writer-/Migration-/Reader-Design.
- Secondary hat wieder sichere Kapazität, aber die neuere getestete Orchestratorrevision ist dort nicht deployed; die frühere PTB-Patched-Control-Konfiguration muss getrennt repariert und belegt werden.
- Azure ist kein Movy-Fleet-Ersatz; L0–L9 ist dort bewusst nicht gestartet und separat failed. Jetson-Delivery→Rust/UCB Readerreceipt bleibt offen.
- CI-/Toolstatus, Snapshot-READY und Dienstaktivität sind keine E2/E3-Abnahme. `E2=0`, `E3=0`, `full_loop_accepted=false`.
