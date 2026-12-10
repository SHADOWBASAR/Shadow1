# GEMINI.md: Antigravity- & Gemini-UI-Spezifika

Verbindliche Projekt- und Schutzregeln (`F-27`/`F-28`, `E1–E3`, kanonische Pfade, 1-Slot-Schwarm-Governance & Arbeitsweg): **[AGENTS.md](file:///C:/Users/User/Desktop/Shadow1/AGENTS.md)** *(wird von Antigravity parallel geladen — keine Doppelung)*.

## Antigravity- / Gemini-UI-Spezifika
1. **Klickbare `file:///`-Links:** Alle referenzierten Dateien und Zeilenbereiche im Format `[dateiname](file:///C:/Users/User/Desktop/Shadow1/pfad#L10-L20)` mit Forward Slashes angeben.
2. **JSON-Validierung nach Status-/Config-Edits:** Jede geänderte `.json`-Datei direkt mit `C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe -m json.tool <datei>` gegenprüfen.
3. **Workspace-Skills vor Eigenbau:** Aktive Skills unter `.agents/skills/` (und `.agents/skills.json`) vor Implementierung/Prüfung gezielt laden und bei Delegationen referenzieren.
4. **Reaktive Wakeups & `swarm_wait` ohne Polling:** Im Schwarm nach Abschluss oder Leerlauf direkt mit `swarm_wait(since=<letzte_gelesene_seq>)` parken statt Board-Polling in Schleifen; keine autonome Überwachung nach Turn-Ende behaupten.
5. **Swarm-UI (`plan.json`) synchron halten:** Aktive Meilensteine/Paketübergänge in der Swarm-UI-Planstruktur (`plan.json`) über den Coordinator bzw. Sync-Hook aktuell halten.
6. **Paketnummern, Multi-Editor-Sync & Dual-GCP Topologie vor jedem Dispatch prüfen:** Vor Code-/Statusänderungen stets [`docs/00-AGENT-COMMUNICATION.md`](file:///C:/Users/User/Desktop/Shadow1/docs/00-AGENT-COMMUNICATION.md) und `python scripts/ops/shadow_overwatch_status.py --offline-ci` prüfen; neue Pakete ab **`PKG-105+`** (`v22.1`) führen. Dual-GCP Frankfurt Verbund: Node 1 (`shadow-spot-control`, `34.179.193.198`, 10W Online Movy `nice 5`, `:9002` PARALLAX unpatched, `:9005` FREI) und Node 2 (`instance-20261210-151437`, `35.234.72.132`, Formal Verifier, Kùzu CPG AST 78k, Neo4j 5.26, `:9006` Patched Fork). Azure (`40.90.237.97`) ist dealloziiert/archiviert. Jetson Orin (`192.168.178.36`) pusht 8-Op GPU Leontief Priors asynchron. Strikte `[file-sync]` & SonarQube Secrets-Disziplin.
