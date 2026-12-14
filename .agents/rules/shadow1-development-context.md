---
trigger: always_on
description: Gemeinsame, quellengestützte Shadow1-Entwicklungssuche und defensive CI-Diagnose.
---

# Shadow1-Entwicklungskontext

- Für Code, Architektur und CI den [Skill](../skills/shadow1-development-context/SKILL.md) und den [JSON-Wegweiser](../../config/shadow1-development-context.json) verwenden. Zuerst Git-Root und Revision bestätigen.
- Eine konkrete Frage mit höchstens fünf passenden Treffern beginnen. Das relevante Symbol, den Aufrufer oder Architekturabschnitt gezielt öffnen. Cloud-Treffer anhand von Pfad, Commit und Prüfsumme abgleichen.
- GitHub Actions, GitLab, SonarQube, CodeRabbit und Azure DevOps über `shadow1_ci_overview` prüfen. Pro Ergebnis Commit oder Branch und Lauf-ID angeben, soweit verfügbar. Den verifizierten Teststatus der aktuellen Änderung erst nach einem tatsächlichen Testlauf melden.
- Bei einer Lücke zuerst offizielle Dokumentation, die zum gepinnten Release gehörende Quelle oder ein freigegebenes GitHub-Archiv lesen. Offene Punkte und unbestätigte Fähigkeiten als solche kennzeichnen.
- Rollen gezielt nach Aufgabe wählen. Framework für defensive Regressionstests, Knowledge für Quellenbelege, Indexer für Symbol- und Aufruferzuordnung, Azure DevOps für Build-Diagnose. Für Änderungen an denselben Dateien einen eindeutigen Writer festlegen.
- Quellenzugriffe anhand der konkreten Nutzeraufgabe begrenzen. Diese Regel dient der Entwicklung, Dokumentation und defensiven CI-Diagnose. Den vorhandenen Git-Stand, die Cloud-Rollen sowie die F-27/F-28- und E1–E3-Vorgaben beachten.
- Für O(1)-Index-, MCP- und Skill-First-Abfragen ergänzend `.agents/rules/shadow1-index-mcp-and-skills-first.md` und `config/shadow1_capabilities_mcp_skills_registry.json` nutzen.
