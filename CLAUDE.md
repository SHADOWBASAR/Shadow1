# CLAUDE.md: Claude- & Subagenten-Hinweise

Maßgebliche Projekt- und Verifikationsregel ist [AGENTS.md](file:///C:/Users/User/Desktop/Shadow1/AGENTS.md) mit Projekt-/VM-Zuordnung aus [config/gcp-targets.json](file:///C:/Users/User/Desktop/Shadow1/config/gcp-targets.json) und laufender Abstimmung in [docs/00-AGENT-COMMUNICATION.md](file:///C:/Users/User/Desktop/Shadow1/docs/00-AGENT-COMMUNICATION.md).

## Subagenten-Spezifika
1. **Fakten & Belege:** Jede Feststellung zu Dateien, Tests, Gate-Ergebnissen (`Gate A..D`) oder zwei unabhängigen Zeugen braucht direkt gelesene Quell- und Laufbelege.
2. **Kommunikation:** Ergebnisse kompakt per `send_message` bzw. an die übergeordnete Aufgabe zurückmelden; fremde Änderungen erhalten und keine Statusdateien nach bloßen Leseschritten umschreiben.
