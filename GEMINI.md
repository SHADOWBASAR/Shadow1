# GEMINI.md: Antigravity- & Gemini-UI-Spezifika

Verbindliche Projekt-, Schutz- und Governance-Regeln (`F-27`/`F-28`, `E1–E3`, Live-Repo-First, Modell-Hygiene & Arbeitsweg): **[AGENTS.md](AGENTS.md)** und **[00-shadow-core-governance.md](.agents/rules/00-shadow-core-governance.md)** *(werden parallel geladen — keine Doppelung)*.

[Projektstruktur und Einstieg](docs/00-NAVIGATION-HUB.md#projektstruktur) · [Zielarchitektur-Delta](docs/architecture/2026-12-21-shadow-target-architecture.md)

## Antigravity- / Gemini-UI-Spezifika
1. Projektlinks relativ zum geöffneten Git-Checkout auflösen; Fachregeln gezielt über `.agents/rules/10..40` laden (`glob` / `model_decision`).
2. Geänderte JSON-/YAML-Dateien mit dem Projektinterpreter validieren und Verweise auflösen.
3. **Workspace-Skills vor Eigenbau:** Aktive Skills unter `.agents/skills/` (und `.agents/skills.json`) gezielt per Progressive Disclosure laden.
4. **Reaktive Wakeups & `swarm_wait` ohne Polling:** Im Schwarm nach Abschluss direkt mit `swarm_wait(since=<seq>)` parken; keine autonome Überwachung nach Turn-Ende behaupten.
5. **Swarm-UI & Übergabe:** Meilensteine in `plan.json` synchron halten; Auftrag und Übergabe aus [Koordination](docs/coordination.json) und [Kommunikation](docs/00-AGENT-COMMUNICATION.md) im selben Checkout lesen.
