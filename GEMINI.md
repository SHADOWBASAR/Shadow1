# GEMINI.md: Antigravity- & Gemini-UI-Spezifika

Verbindliche Projekt- und Schutzregeln (`F-27`/`F-28`, `E1–E3`, kanonische Pfade, 1-Slot-Schwarm-Governance & Arbeitsweg): **[AGENTS.md](file:///C:/Users/User/Desktop/Shadow1/AGENTS.md)** *(wird von Antigravity parallel geladen — keine Doppelung)*.

## Antigravity- / Gemini-UI-Spezifika
1. **Klickbare `file:///`-Links:** Alle referenzierten Dateien und Zeilenbereiche im Format `[dateiname](file:///C:/Users/User/Desktop/Shadow1/pfad#L10-L20)` mit Forward Slashes angeben.
2. **JSON-Validierung nach Status-/Config-Edits:** Jede geänderte `.json`-Datei direkt mit `C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe -m json.tool <datei>` gegenprüfen.
3. **Workspace-Skills vor Eigenbau:** Aktive Skills unter `.agents/skills/` (und `.agents/skills.json`) vor Implementierung/Prüfung gezielt laden und bei Delegationen referenzieren.
4. **Reaktive Wakeups & `swarm_wait` ohne Polling:** Im Schwarm nach Abschluss oder Leerlauf direkt mit `swarm_wait(since=<letzte_gelesene_seq>)` parken statt Board-Polling in Schleifen; keine autonome Überwachung nach Turn-Ende behaupten.
5. **Swarm-UI (`plan.json`) synchron halten:** Aktive Meilensteine/Paketübergänge in der Swarm-UI-Planstruktur (`plan.json`) über den Coordinator bzw. Sync-Hook aktuell halten.
6. **Paketnummern & Topologie vor jedem Dispatch prüfen:** `PKG-74` ist durch Copilot vergeben (Commits `a26444d5`/`199409b4`/`c6a2935f`); neue Swarm-Pakete ab `PKG-75`. Azure erreicht Jetson (`192.168.178.36`) und PC-Neo4j (`192.168.178.41`) **nicht**; die einzige Brücke ist der Laptop. Siehe [STAGE-17 §5–§6](file:///C:/Users/User/Desktop/Shadow1/docs/plans/stages/STAGE-17.md).
