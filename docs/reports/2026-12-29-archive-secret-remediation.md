# Archive Secret Remediation — 2026-12-29

## Ergebnis
- **11 historische Python-Dateien** unter \`scripts/_archive_202611/\` wurden von hartcodierten Zugangsdaten auf fail-closed Umgebungsvariablen umgestellt.
- **18 Literal-Ersetzungen:** 10 SSH-Passwortstellen und 8 Neo4j-Auth-Stellen. Keine Werte wurden in Chat, Tests, Logs oder diesen Report übernommen.
- Verwendete Variablen: \`SHADOW_JETSON_PASSWORD\` für Jetson-Ziele und \`SHADOW_LAN_PASSWORD\` für LAN-/Neo4j-Ziele. Fehlende Variablen lösen einen eindeutigen \`RuntimeError\` aus; es gibt keinen Klartext-Fallback.

## Verifikation (echte Exitcodes)
- \`python -m py_compile\` über alle 11 Dateien: **RC0**.
- \`tests/test_archive_secret_hygiene.py\`: **45 passed, RC0** — prüft Modul-Level-Helper, keine Literal-Passwörter/Defaults/Neo4j-Auth-Werte und fail-closed Verhalten mit Dummywerten.
- \`sonar analyze secrets scripts/_archive_202611\`: **No secrets found, RC0**.
- \`git diff --check\`: **RC0**.

## Grenzen
- Keine Remote-Skriptausführung, keine echten Zugangsdaten, keine Git-History-Umschreibung und keine Löschung historischer Dateien.
- Historische Git-Blobs bleiben unverändert. Falls die früheren Werte real waren, ist eine separate Rotation durch den Owner erforderlich; sie wird hier nicht behauptet oder durchgeführt.
- Das Secret-Gate für die übrigen geänderten Projektdateien wird separat abgeschlossen.
