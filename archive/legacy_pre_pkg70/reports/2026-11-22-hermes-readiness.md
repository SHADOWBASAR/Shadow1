# Pyth Hermes: separate Prüfung der Erreichbarkeit

2026-11-22 08:49:46 UTC, `shadow-control`, OpenClaw Ops-Run `2742e6a5-414f-488f-bb15-7927f69645e3`.

| Beobachtung | Ergebnis | Grenze |
|---|---|---|
| HTTPS GET auf `https://hermes.pyth.network/ready` | HTTP 200, 155,5 ms; TLS geprüft, ohne Anmeldedaten | Kein Preisabruf, keine Aussage über Feed-Aktualität oder Worker-Verbrauch |
| Sui CLI im selben VM-Login | `1.82.3-bf4073918ed3` | Kein Build, keine Aussage zur neuesten veröffentlichten Version |
| Programme im Login-PATH | `curl` gefunden, `rustc` nicht gefunden | Keine Aussage zur Toolchain des Build-Kontos |
| Früherer Datenabruf | Board #227 meldete HTTP 401 | Anderer Request; nicht durch den Healthcheck widerlegt oder als behoben bestätigt |

Kein Fork-Build, keine Änderung an Diensten, Berechtigungen oder produktiven Daten. Kein vollständiges Fehlerlog-Audit und keine Verifikation von Protokollzugängen.

## Separater Telemetrie-Betriebscheck (22.11.)

Ops-Run `d59bd08d-f6f3-4bb5-9cc6-2ca0a70ed448`: Auf `shadow-control` waren `shadow-telemetry-engine` und `shadow-prometheus-exporter` bei der Abfrage aktiv, jeweils `NRestarts=0`. Beide lokalen `/metrics`-Endpunkte (9090, 9101) antworteten HTTP 200. Metrikfrische und erfolgreiche Backend-Abfragen wurden damit nicht gemessen.

Journalfenster 07:55:28–08:55:28 UTC: je Dienst **0 sichtbare Einträge** für das IAP-Konto ohne privilegierte Journalrolle. Import-/Modulfehler, Zugriffsfehler, Verbindungsabbrüche/Timeouts und OOM lassen sich für dieses Fenster weder belegen noch ausschließen. Fehleranzahlen deshalb **unbekannt**, nicht gemessene Null. Nächster Betriebsnachweis: zwei aufeinanderfolgende Quellzeitstempel und ein redigierter Logauszug mit nachgewiesener Abdeckung desselben Fensters; keine Rechteänderung erforderlich, wenn der zuständige Betreiber den Auszug bereitstellt.

Separat, lokal an `8f57fd2`: `tests/test_telemetry_metric_provenance.py` mit Repo-Python ausgeführt, 6 bestanden, Exit 0 (19,44 s). Kein Lauf gegen die VM-Stores.
