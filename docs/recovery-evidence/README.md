# Gemeinsame Wiederherstellungsquellen auf GitHub

Diese Referenzen ergänzen den aktuellen Code und die Berichte. Sie werden nicht als aktive Scripts ausgeführt. [Manifest](manifest.json) enthält Originalpfad, veröffentlichte Kopie, Größe und SHA256.

- `jetson-originals/`: sieben wiedergefundene Quell-/Dokumentdateien des Erstsystems.
- `cutover-2026-11-13/`: konkrete Kopier- und Restorebelege aus dem bisherigen Codex-Worktree; keine aktuelle Vollständigkeitszertifizierung.
- `native-evidence-2026-11-13.tar.gz`: etwa2.3MB komprimierte native Movy-/Prover-Belege mit Seeds, env.bin, Graphmetadaten und Logs. Buildcache ausgeschlossen. Parserprüfung gegen Token-/Private-Key-/Credentialmuster vor Publikation durchgeführt.

Aktueller Einstieg: [Editor-Übergabe](../00-EDITOR-HANDOFF.md). Letzte Fatma-VM bleibt Runtimequelle. Der neuere Live-Datenstand muss noch vollständig übernommen und abgenommen werden. Git enthält keine installierten Toolchains, virtuellen Umgebungen oder vollständigen VM-Disks; diese verbleiben in den Cloud-Sicherungen.
