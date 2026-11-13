# Tatsächliche Framework-Ausführung auf shadow-control

Projekt shadow-511912; VM shadow-control; IAP. Laufverzeichnis dauerhaft auf der VM: `/mnt/disks/shadow-data/Shadow1/docs/reports/live-movy-batch-mjDoe9cv`.

## Ausführung

Zwei begrenzte Movy sui fuzz Kampagnen (60s, cycle-limit1000, RuntimeMaxSec150, je16GiB MemoryMax). Eigener Loader mit `quicknode,none,https://fullnode.mainnet.sui.io:443`, Checkpoint341905794, GraphQL und getrennten install-dir/output-Pfaden. Kein -f und kein externer Fork/Shim. Nach anfänglichem neuem Verzeichnisrechtefehler: beide Dienste Exit0 nach Zeitlimit.

NAVI:22276Ausführungen, letzter Heartbeat370.2Exec/s; Scallop:2516, letzter Heartbeat41.74Exec/s. Je0Objectives. Der letzte Heartbeat ist keine aktuelle Dauerlaufrate. Scalloplog enthält1201Whitelist-Abort-Vorkommen (Lognennungen, nicht unabhängige Fehlversuche). Flashloan-Frames sind im Lauf sichtbar; keine zusätzlichen FlashWrapper-Quellpatches daraus ableiten.

Sui-Prover auf navi_prime_mock_specs: beide defekten checked_shlw-Prüfungen widerlegt; sichere checked_shlw-Referenz und repay_flash_loan-Prüfung bestanden. Exit1 ist hier der erwartete Gesamtstatus wegen der Gegenbeispiele. [Proverlog](prover.log), [Zusammenfassung mit Loghashes](summary.json).

## Graph und Monitoring

Movy analysis export-repo-info hat8Module,28Funktionen,27Aufrufkanten,8Structs exportiert; [SQLite-Schema und Zählung](schema-counts.json). Das sind tatsächliche Codebeziehungen aus den lokalen Paketen, kein vollständiger Mainnet-/Erfahrungsgraph. Live-SQLite und Kuzu-Teststores liegen im VM-Laufverzeichnis. Produktionsstores nicht zurückgesetzt.

Exporter auf9090/9101 um gemessene Recovery-Serien mit run_id ergänzt. Identifizierte feste Raten/Mindestwerte entfernt; Originalskript als .before-recovery-metrics aufVM erhalten. Serien shadow_recovery_* sind konkrete Laufbeobachtungen, keine Finding-Zertifizierung. Noch kein vollständiger Framework→Graph→Gate→Experience-Regelkreis und kein dauerhafter Kampagnenbetrieb.

## Dauerhaftes Rohdatenarchiv

Lokal: `artifacts/recovery-v10.1/native-evidence.tar.gz`; aufVM im Laufverzeichnis. SHA256: `d26177267df4d0b6a7d0c86256724ef345f86abee8180d50f8a3bbe244f3554a`, nach Download identisch. Enthält Seeds, env.bin, native Metadaten/Graphen, Logs und Proverbericht; Buildcache ausgeschlossen. [Kuzu-Roundtrip](kuzu-roundtrip-formats.json): rows/Pandas/Arrow/NetworkX auf realen28Knoten27Kanten erfolgreich; PyG fehlt.

## Offizielle Referenzen

[Movy-Quellrepository](https://github.com/BitsLabSec/movy) beschreibt native Loader, Replay und die neu implementierten Fuzzing-Ansätze aus Belobog. [Kuzu Rust QueryResult](https://github.com/kuzudb/kuzu/blob/master/tools/rust_api/src/query_result.rs) dokumentiert den eigenständigen Rust-Zugriff; daraus folgt keine bereits angeschlossene Projektabhängigkeit. [Belobog-Publikation](https://arxiv.org/abs/2512.02918) beschreibt typgeleitete Generierung und Concolic-Ausführung; gemessene Paperergebnisse werden nicht als SHADOW-Funde übernommen.
