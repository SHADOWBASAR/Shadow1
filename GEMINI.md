# GEMINI.md: Antigravity- & Gemini-UI-Spezifika

Verbindliche Projekt- und Schutzregeln (`F-27`/`F-28`, `E1–E3`, kanonische Pfade, 1-Slot-Schwarm-Governance & Arbeitsweg): **[AGENTS.md](AGENTS.md)** *(wird von Antigravity parallel geladen — keine Doppelung)*.

[Projektstruktur und Einstieg](docs/00-NAVIGATION-HUB.md#projektstruktur)

## Antigravity- / Gemini-UI-Spezifika
1. Projektlinks relativ zum geöffneten Git-Checkout auflösen.
2. Geänderte JSON-Dateien mit dem Projektinterpreter parsen und dokumentierte Verweise auflösen.
3. **Workspace-Skills vor Eigenbau:** Aktive Skills unter `.agents/skills/` (und `.agents/skills.json`) vor Implementierung/Prüfung gezielt laden und bei Delegationen referenzieren.
4. **Reaktive Wakeups & `swarm_wait` ohne Polling:** Im Schwarm nach Abschluss oder Leerlauf direkt mit `swarm_wait(since=<letzte_gelesene_seq>)` parken statt Board-Polling in Schleifen; keine autonome Überwachung nach Turn-Ende behaupten.
5. **Swarm-UI (`plan.json`) synchron halten:** Aktive Meilensteine/Paketübergänge in der Swarm-UI-Planstruktur (`plan.json`) über den Coordinator bzw. Sync-Hook aktuell halten.
6. Auftrag und aktuelle Übergabe aus [Koordination](docs/coordination.json) und [Kommunikation](docs/00-AGENT-COMMUNICATION.md) im selben Checkout lesen.
