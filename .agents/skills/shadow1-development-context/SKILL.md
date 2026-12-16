---
name: shadow1-development-context
description: Find versioned Shadow1 architecture, Rust and framework interfaces, and GitHub-backed CI evidence with small, source-verified reads.
---

# Shadow1-Entwicklungskontext

Das Arbeitsverzeichnis für Shadow1-Entwicklungsaufgaben ist `C:/Users/User/Desktop/Shadow1`. Den Shell-Arbeitsordner für lokale Projektbefehle ausdrücklich auf diesen Pfad setzen. Wenn der Client keine eigene Arbeitsordner-Option anbietet, Git mit `git -C C:/Users/User/Desktop/Shadow1` aufrufen. Vor einem Eingriff mit `git -C C:/Users/User/Desktop/Shadow1 rev-parse --show-toplevel HEAD` Root und Revision prüfen. Relative Quellpfade beziehen sich auf diesen Checkout. Für eine Prüfung des lokalen `main` den separaten Worktree `C:/Users/User/Desktop/Shadow1-main` verwenden. Bei einem anderen Projekt diesen Skill nicht anwenden.

## Architektur und Code

- Für Architekturfragen in `docs/00-NAVIGATION-HUB.md` den passenden Abschnitt suchen. Für Plan und Modulgrenzen den zugehörigen Eintrag aus `docs/00-MASTER-INDEX.json` oder `docs/00-WORKTREE-AST-AND-FRAMEWORK-BLUEPRINT.md` gezielt lesen.
- Für Rust-Funktionen zuerst Crate, Symbol und Aufrufer bestimmen. `git grep -n -F -- '<Symbol>' -- '*.rs'` liefert Fundstellen. Anschließend die relevante Definition, einen Aufrufer und gegebenenfalls den passenden Unit-Test öffnen.
- Framework-Version und Abhängigkeiten über das zugehörige `Cargo.toml`, den Lockfile-Eintrag und die konkrete Adapterdatei verifizieren. Für Graphen Schemavertrag und die zugehörigen Writer und Reader prüfen. Lokale Graph-, Workboard- und Datenbankbestände dienen als Datenquellen für die jeweils autorisierte Aufgabe.
- Die lokale Indexfreigabe in `config/index_allowlist.json` beachten. Für einen Cloud-Import nur ausdrücklich freigegebene Entwicklungsdokumente oder Metadaten verwenden. Zugangsdaten, Sitzungen, Dumps und operative Sicherheitsartefakte bleiben außerhalb des gemeinsamen Suchbestands.

## Suche und kurzer Kontext

- Wenn `shadow1_elastic_search` verfügbar ist, nach einem konkreten Begriff, Dokumenttyp oder Pfadpräfix suchen und maximal fünf Treffer anfordern. Titel, Dateipfad, Commit und SHA-256 reichen für die Vorauswahl. Ein Metadatentreffer enthält unter Umständen keinen Volltext.
- Den ausgewählten Treffer mit der Git-Quelle abgleichen. Bei einer anderen Revision den Unterschied angeben. Bei fehlendem Suchzugriff lokal mit Git und einem kurzen, gezielten Dateiausschnitt weiterarbeiten.
- Bei wiederkehrenden Fragen die geprüften Pfade und kurzen Befunde verwenden. Vollständige Dokumente, Indexexporte und Chatprotokolle nur öffnen, wenn ein konkreter Abschnitt die Frage nicht beantwortet.

## GitHub und Azure DevOps

- `SHADOWBASAR/Shadow1` ist die GitHub-Quelle. In Antigravity kann `github-mcp-server` für lesende Repository- und PR-Abfragen verwendet werden.
- `shadow1_build_status` meldet den letzten Lauf von Pipeline 1 in `shadowfuck/shadow`. Commit, Branch, Build-ID und Ergebnis gemeinsam prüfen. Ein fehlender Runner ist ein Infrastrukturfehler vor der Testausführung. Build-Statusabfragen dienen der Diagnose.
- Azure AI Search und Foundry IQ erst für Antworten heranziehen, wenn ein Treffer mit Beleg und Git-Revision live bestätigt ist. Für Cosmos DB und Data Factory Verfügbarkeit, Datenrechte und tatsächlich ausgeführte Läufe getrennt prüfen.

Die Werkzeuge und Quellen nur auf eine konkrete Anfrage hin verwenden. Rechercheergebnisse dienen der Entwicklungsarbeit, der Dokumentation und der defensiven CI-Diagnose.

## Direkte Rust-Abfrage und lokaler Unit-Test

- `shadow1_code_lookup` liefert die lokalen, versionierten Symbole aus `shadow-graph-model` und `shadow-graph-projection` mit Datei, Zeile und SHA-256. Die Antwort nennt den lokalen Katalog als Quelle. Der Cloud-Volltextabruf verwendet separat `shadow1_elastic_search`.
- Im Shadow1-Checkout ist der auf Windows geprüfte Befehl für diese beiden Module `C:/Users/User/.cargo/bin/cargo.exe +stable-x86_64-pc-windows-gnu test --locked --offline -p shadow-graph-model -p shadow-graph-projection --lib`. Den Exit-Code und die tatsächliche Testanzahl nennen. Ein gebautes Crate mit null Tests hat keinen Testlauf mit Assertions.

## CI-Übersicht und Python-Symbole

- `shadow1_ci_overview` liest GitHub Actions, GitLab-Pipelines, das SonarQube-Quality-Gate, die letzten CodeRabbit-Reviews zu GitHub-PR 3 und Azure DevOps. Die Ergebnisse enthalten eigene Commit- und Branch-Bezüge. Ein CodeRabbit-Kommentar ist keine Freigabe und ein früherer grüner Lauf gilt nur für seinen Commit.
- `shadow1_code_lookup` enthält außerdem Python-Funktionen und Klassen aus den geprüften Hilfsmodulen für Indexfreigaben, Git-Quellparität und Architekturplan-Abschnitte. Einen vollständigen Symbolnamen und bei Mehrdeutigkeit den Modulpfad angeben.

## Azure-Wissensquellen

- `shadow1_foundry_lookup` fragt die freigegebene Foundry-IQ-Wissensbasis `shadow-plan-pilot-kb` nach ausgewählten Architekturquellen ab. Der Adapter liefert kurze Git-Quellverweise und keine kompletten Planabschnitte.
- `shadow1_cosmos_sources` liest aus der Partition `SHADOW` in `agent-memory/plan_chunks` nur die Metadaten des Architekturpiloten. Quellen anhand von Pfad, Commit und SHA-256 prüfen.
- Wenn ein Dienst keine verifizierbare Quelle liefert, lokal nachschlagen. Ein erreichbarer Dienst ist kein Nachweis für eine vollständige Indexierung.

## Gemeinsame Regel und Werkzeugzuordnung

- Im Shadow1-Git-Root die Kurzregeln aus `.agents/rules/shadow1-development-context.md` und bei Bedarf den maschinenlesbaren Wegweiser `config/shadow1-development-context.json` verwenden. Der Wegweiser verweist auf Rollen, Quellen, MCP-Werkzeuge und vorhandene Tests.
- Werkzeugverfügbarkeit im jeweiligen Client prüfen. Fundstellen, Codeausschnitte und Testergebnisse auf der zugehörigen Git-Revision belegen. Bei Lücken offizielle Dokumentation oder die zum gepinnten Release gehörende Quelle recherchieren.

- `shadow1_model_router_ci` verwendet den Foundry Model Router für eine kurze Zusammenfassung des letzten Azure-DevOps-Builds. Der Adapter übergibt nur Statusmetadaten und liefert Buildbeleg und geroutetes Modell zurück.

- Aus einem privaten OpenClaw-Workspace zuerst `shadow1_git_context` aufrufen. Der Adapter liest den festen Shadow1-Checkout. Für lokale Git-Abfragen aus diesem Workspace `git -C C:/Users/User/Desktop/Shadow1` verwenden.

- `shadow1_git_context` meldet die Worktrees und Git-Refs für `main` und `feat/movy-01-06-integration`. Der bestehende Main-Worktree liegt in `C:/Users/User/Desktop/Shadow1-main`; Movy 06 liegt in `C:/Users/User/Desktop/Shadow1`. Zum Vergleich eine Datei mit `git show <vollständiger Commit>:<Pfad>` lesen. Beim Prüfen von Quellen keinen Branch wechseln.
