# Zeitbelege im historischen Worker-1-Snapshot (23.11.2026)

Der Snapshot `data/knowledge/phase1_worker1_telemetry.json` enthält fünf Run-Datensätze, aber nur einen Zeitstempel auf Snapshot-Ebene: `2026-11-01T18:04:10.576587+00:00`. Keiner der fünf Runs hat ein eigenes `timestamp_utc`. Die Datei allein belegt daher weder fünf verschiedene Beobachtungszeitpunkte noch die Abdeckung der fünf fachlichen Fenster aus dem Master. Das sagt nichts über Zeitbelege in anderen Archiven aus.

## Reproduzieren (ab Repo-Wurzel)

```text
python scripts/reports/audit_snapshot_timestamps.py data/knowledge/phase1_worker1_telemetry.json
python -m pytest -q tests/test_snapshot_timestamp_audit.py
```

Geprüfte Quelldatei (SHA-256 der gelesenen Bytes): `8e026c2ffce00b88ecf6a7a04241a09d020c40c5652f61c06618d1e01befeb68`. Ergebnis: `run_records=5`, `runs_without_explicit_timestamp=5`, `distinct_run_instants=0`. Sieben Regressionstests bestanden.

Der Prüfer liest nur die angegebene Datei. Er vererbt die Snapshot-Zeit nicht an Runs, normalisiert explizite Zeitstempel auf UTC und weist ungültige Datensätze sowie doppelte JSON-Schlüssel zurück. Auch zwei unterschiedliche Zeitstempel würden nur zwei beobachtete Zeitpunkte belegen, keine kontinuierliche Messreihe. Keine Aussage über VM-Betrieb oder E2/E3.
