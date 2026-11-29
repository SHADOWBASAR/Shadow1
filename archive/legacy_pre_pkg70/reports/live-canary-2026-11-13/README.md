# Reale VM-Ausführung: Movy Canary, 13. November 2026

Dauerhafte VM-Kopie: `/mnt/disks/shadow-data/Shadow1/docs/reports/live-canary-2026-11-13/`.
Desktop- und Git-Kopie: dieses Verzeichnis. `/tmp/shadow-live-canary-jXeVLtFx` war nur das ursprüngliche Arbeitsverzeichnis.

- [Erster Bericht](report.json): ein Test ok, ein sequence_build_failure.
- [Bericht nach Objektmapping](mapped-report.json): zwei Tests ok; Sender für diesen Fixture-Lauf gleich deployer.
- [Erstes Log](run.log), [Mapping-Log](mapped.log), [SHA256SUMS](SHA256SUMS).

Alle vier Dateien bytegenau gegen die auf der VM erzeugten SHA256SUMS geprüft. Der Pooltest prüft nur die Übergabe von Objekten, keine ökonomische Invariante.

## Historische Wiederherstellungsquelle

Master §26 dokumentiert für den 30.10. Multi-Framework-Läufe auf Spot-VM und Jetson: statische NAVI-Befunde, checked_shlw-Gegenbeispiele und einen sicheren Referenzfall sowie Graph-/BQ-Ingestion. Der spätere Synthesebericht §9 verweist auf den Stand vom 07.11. im Vault.

Der Vault existiert tatsächlich. Im `Shadow1_FULL_CURRENT_BACKUP_20261107` liegen zusätzliche Funktionen, deren Symbole im aktuellen Git-Code fehlen: `execute_cascade_movy_sovereign`, `movy_autonomous_oracle_code`, `generate_self_sorting_cypher_feedback_query`. Exakte Pfade, Hashes und weitere fehlende Funktionsnamen stehen im [Quellvergleich](../recovery-source-comparison-2026-11-13.json). Diese Implementierungen werden gezielt gegen aktuelle Schnittstellen geprüft und übernommen. Historische Belobog-Ausführung wird dabei nicht reaktiviert. Berichtete Findings bleiben mit ihren ursprünglichen Zeugen zu prüfen.
