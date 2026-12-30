# SHADOW-OC15-FULL-INTEGRATION — Live-Readback

15.12.2026, Gateway `127.0.0.1:18789`, OpenClaw `2026.12.10 (0f68edc)`. Geprüfte Projektbasis `32ce575e2262335fdc29f2d57e22847ed2ac7347` (`feat/movy-01-06-integration`). Der Arbeitsbaum enthält fremde Änderungen. Die drei `state/*.json` sind auf `49050e65`; `prod-health-digest.json` besitzt keine beobachtete Revision oder Laufzeitmetrik. Kein Zustand daraus aufgewertet.

## OC15-01/02: sichtbare Delegation

| Agent und bestätigter Aufgaben-Chat | Session-ID | Run / Readback |
| --- | --- | --- |
| [shadow-lead-dev](http://127.0.0.1:18789/__openclaw__/session-entry?path=%2Fchat%2Fshadow-lead-dev%2Fdashboard%2Ftask-chat) | `91749e26-e163-4b5e-87d0-a6cd9250e7fb` | Der ursprüngliche Coordinator-Run `shadow-18789-coordinator-20261215-01` ist in dessen Historie. Lead-Run `88fe3e1b-8165-428a-8bfb-8342c596a26a` antwortete, dass kein Worker-Send ausgeführt wurde, weil er nur nach dem direkt injizierten Tool suchte. Neuer Canary über den expliziten Directory-Dispatcher: `509c79ab-ba34-4767-bf40-96ca6436034c`, Gateway-Timeout, kein neuer Lead-ACK im Readback. |
| [shadow-worker-rust-py](http://127.0.0.1:18789/__openclaw__/session-entry?path=%2Fchat%2Fshadow-worker-rust-py%2Fdashboard%2Ftask-chat) | `8b1575d8-f870-4c73-b464-300ac9f68ace` | Kein Input, Run oder ACK im Zielverlauf; kein direkter Coordinator-Ersatz für die geforderte Lead-Kante. |
| [shadow-knowledge-engineer](http://127.0.0.1:18789/__openclaw__/session-entry?path=%2Fchat%2Fshadow-knowledge-engineer%2Fdashboard%2Ftask-chat) | `30133a34-773f-4717-9e97-f07b87c9fa18` | `e1c543b1-dc47-4c03-a15a-d3f8a44f5dbb`, Gateway-Timeout; kein belegter Weiterlauf. |
| [shadow-db-neo4j](http://127.0.0.1:18789/__openclaw__/session-entry?path=%2Fchat%2Fshadow-db-neo4j%2Fdashboard%2Ftask-chat) | `38eda456-a3af-4d46-ba68-355e69a2c7de` | Kein Input/ACK im Zielverlauf; der technische Graph-Smoke wurde separat über den bekannten lokalen Wrapper ausgeführt, kein delegierter Erfolg. |
| [shadow-framework-engineer](http://127.0.0.1:18789/__openclaw__/session-entry?path=%2Fchat%2Fshadow-framework-engineer%2Fdashboard%2Ftask-chat) | `82f3e272-c589-44b1-837d-02c01c162873` | `9862f709-d46c-4ec9-af06-dcdab89037a2`: ACK im Aufgabenchat; lokal reproduzierter `cl100k_base`-Offlinefehler. |
| [shadow-evidence-reviewer](http://127.0.0.1:18789/__openclaw__/session-entry?path=%2Fchat%2Fshadow-evidence-reviewer%2Fdashboard%2Ftask-chat) | `63f14cf5-21a5-4424-b2c2-7af8e98256cd` | `2631547e-9812-4250-994c-c5fa0be5d8e3`: ACK und unabhängiger Befund im Aufgabenchat: Tool-Liste ist kein Nachweis einer Datenbankrolle. |

Session-Keys sind jeweils `agent:<Agent-ID>:dashboard:task-chat` und wurden live zurückgelesen. Keine erneute Zustellung derselben Timeout-Aufträge, kein Spawn, kein Self-Spawn oder Kill. `agents_list` zeigt die sieben für den Coordinator zugelassenen Ziele, nicht das Gesamtinventar. `openclaw agents list --json` bestätigte 29 eindeutige IDs, Workspaces und Emojis. Der Rust/Python-Worker hat in der gelesenen Konfiguration keinen Sandbox-Override auf dem Default `off`; kein erfolgreicher Isolationstest und keine Erweiterung der Schreib-/Exec-Rechte. Spawn-Tiefe 2 und globaler Parallelwert 6 gelesen, weitere wirksame Gruppengrenzen nicht abgenommen. `TOOLS.md` fehlte am angegebenen Coordinator-Workspace-Pfad.

## OC15-03/04: lokaler Speicher

- **Projektgraph:** Docker Engine `29.8.2`, Server-API `1.56`. `global-openclaw-memory-project-graph-1` healthy, Bolt nur `127.0.0.1:17687`. Authentifiziertes `RETURN 1`, APOC `5.26.35` und zehn `apoc.meta.*`-Prozeduren zurückgelesen. Constraints: `desktop_audit_finding_id`, `desktop_crate_id`, `desktop_function_id`, `desktop_leontief_node_id`, `desktop_module_id`, `desktop_move_module_id`. Daten-/Log-Volumes `global-openclaw-memory_project-graph-data` und `global-openclaw-memory_project-graph-logs` sind am erwarteten Container und älter als dessen Bereitstellung. Keine Graph-Initialisierung und kein Restart dieser beiden Neo4j-Container in diesem Lauf.
- **Neo4j MCP:** `verify-native-neo4j-ro.mjs` startete den bereits vorhandenen DPAPI-Wrapper mit gepinntem Server `2.2.0` offline. `initialize`, genau `get-schema` und `read-cypher`, Schema und `RETURN 1` bestanden (Exit 0). `write-cypher` ist auch bei direkter Tool-Anfrage mit einer harmlosen, nicht-mutierenden Eingabe nicht registriert. Gateway-Dispatcher lieferte `openclaw_gateway_readback=1`, `get-schema` meldete erwartungsgemäß noch keine Projektionsdaten. Der Wrapper setzt `NEO4J_MCP_READ_ONLY=true`. Eine separate DB-seitige Rollen- oder Schreibverweigerungsprüfung ist dadurch nicht nachgewiesen; kein Schreib-Cypher gegen den Graphen ausgeführt. Der MCP war schon eingebunden; keine Gateway-Konfigurationsänderung.
- **Cognee 1.6.13-local:** `cognee`, internes `cognee-graph` und `local-api` waren vorhanden; nur der API-Worker war beim Start wegen fehlendem `cl100k_base.tiktoken` offline kaputt. Fingerabdruck aus `tiktoken_ext/openai_public.py` geprüft. Die öffentliche Tokenizerdatei wurde in das vorhandene `global-openclaw-memory_cognee-model-cache` gelegt. `TIKTOKEN_CACHE_DIR` gesetzt; kein erneuter Image- oder GLiNER/FastEmbed-Download. `CogneeResume` startete nur API und Loopback-Proxy, `GET :18011/health` antwortete `ready/healthy`. Tatsächlicher Offlineprobe-Prozess im API-Container lädt GLiNER, den Tokenizer und erzeugt mit FastEmbed einen 384-dimensionalen Vektor (Exit 0).
- **Remember/Recall und Persistenz:** `verify-cognee-live.mjs` nutzte den installierten Plugin-HTTP-Client mit dem vorhandenen DPAPI-Login, ohne dauerhaften API-Key. Writes nur in die getrennt benannten synthetischen Datasets `openclaw_smoke_oc15_v1` und `openclaw_smoke_oc15_control_v1`. Positiver Ziel-Recall bestand. Nach geordnetem Restart **nur** des Cognee-API-Containers (ID `e651a1535707…` unverändert, Start `13:31:54Z` → `13:39:40Z`) fand ein frischer Client das Dataset und den Inhalt ohne Reingestion (Exit 0). Beide Neo4j-Startzeiten blieben unverändert.
- **Isolationsfehler:** Bei Recall mit ausschließlich Kontroll-Dataset-UUID wurde der vollständige Marker des Zieldatasets im normalisierten Antworttext gefunden, obwohl derselbe neutrale Query den Marker nicht enthält. Der eigene Kontrolltext war ebenfalls auffindbar. `CogneeRecall` Exit 1. Im installierten Image leitet `/app/cognee/api/v1/recall/routers/get_recall_router.py:357–358` Dataset-UUIDs weiter; `/app/cognee/modules/search/methods/search.py:584ff.` setzt im Modus `ENABLE_BACKEND_ACCESS_CONTROL=false` keinen separaten Dataset-Datenbankkontext. Keine ACL-Änderung und kein Overlay, keine automatische Aufnahme, keine echten Projekt- oder Sitzungsdaten. Vor einer Freigabe muss ein isolierter, ausdrücklich genehmigter Aufbau dieselbe negative Gegenprobe bestehen.

## Abnahmematrix OC15-16

| Nr. | Gegenstand | Status | Beleg oder Grenze |
| ---: | --- | --- | --- |
| 01 | Gateway 18789 gesund | VERIFIED | HTTP `/health`: `ok`, `live`. |
| 02 | 29 Agenten registriert | VERIFIED | Native CLI, 29 eindeutige IDs. |
| 03 | 29 eindeutige Identitäten | VERIFIED | 29 verschiedene Emoji- und Workspace-Werte. |
| 04 | 29 persistente Aufgaben-Chats | VERIFIED | Native `sessions_list`, 29 und keine Folgeseite. |
| 05 | Coordinator → Leiter | VERIFIED | Originallauf erreichte Lead Dev; dessen Antwort benennt die Weiterleitungssperre. Neuer Dev-Canary ohne ACK; Framework-Leiter antwortete separat. |
| 06 | Leiter → Worker | BLOCKED | Weder Rust/Python- noch Neo4j-Worker-ACK; neue Leadsend-Run-IDs liefen ins Gateway-Timeout. |
| 07 | Sichtbare Zielagentenantworten | VERIFIED | Framework- und Evidence-ACK im jeweiligen persistenten Chat. Kein Worker-ACK. |
| 08 | Kein Self-Spawn | VERIFIED | Kein Spawn in diesem Lauf. |
| 09 | Keine zyklische Delegation | VERIFIED | Keine Rückdelegation in den beobachteten Dispatches dieses Laufs. |
| 10 | Skill Search und Read | VERIFIED | Coordinator-Router-Skill nativ gefunden und gelesen. |
| 11 | MCP Tool Search | VERIFIED | Neo4j, Elastic und DevOps über Directory gefunden und live angesprochen. |
| 12 | Progress Card | VERIFIED | Native Karte mehrfach zurückgeschrieben. |
| 13 | Workboard-Bestand | VERIFIED | Live 18 aktive Karten, 0 archiviert; keine Löschung, kein Reset. Übergabezahl 17 ist nicht der aktuelle Live-Stand. |
| 14 | Neuer Neo4j-Graph | VERIFIED | Dedizierter Bolt-Loopback, Docker healthy, authentifiziertes Query. |
| 15 | Sechs Constraints | VERIFIED | Live-Namensreadback der sechs genannten Constraints. |
| 16 | APOC und Neo4j MCP | VERIFIED | APOC Meta und Gateway-MCP lesend funktionsfähig; DB-seitige separate Schreibsperre nicht nachgewiesen. |
| 17 | Cognee API | VERIFIED | `1.6.13-local`, gesund auf `:18011`. |
| 18 | Lokale Modelle | VERIFIED | GLiNER und `cl100k_base` geladen, FastEmbed 384 Dimensionen, internes Netzwerk. |
| 19 | Cognee Remember und Recall | VERIFIED | Synthetischer positiver Pfad; Dataset-Isolation separat **FAILED**. |
| 20 | Persistenz | VERIFIED | API-only Restart und erfolgreicher frischer Recall ohne Remember; kein Isolationsnachweis. |
| 21 | Cosmos Regression | VERIFIED | Revisionsgebundener Vorbeleg `32ce575e`, 25 bestanden; aktuelle Adapter-/Test-Hashes stimmen mit dessen Protokoll überein (`BF0B91ABD98954B0` / `350F38717257AB17`). Die in der Übergabe genannten 32 sind für diese Basis nicht belegt. Kein Wiederholungslauf. |
| 22 | Cosmos Ziel `/agent_env` | BLOCKED | Keine autorisierte Zielbindung in der Prozessumgebung; `/project` nicht genutzt. |
| 23 | Elastic-Symbolsuche auf der Zielrevision | BLOCKED | `shadow-development-pilot` antwortet, exakter Commitfilter `32ce575e…` und dieselbe Symbol-/Pfadabfrage ohne Commitfilter liefern jeweils 0 Treffer. Separater lokaler Katalog meldet Symbol an Zeile 78 für `821289e1…`, nicht als Elastic-Erfolg gewertet. Kein A/B/C-Tokenbenchmark. |
| 24 | Azure DevOps CLI und offizieller MCP | BLOCKED | CLI/Erweiterung vorhanden; `shadowbug/shadow` fehlende Anmeldung, Exit 1. Statusadapter antwortet für `shadowfuck/shadow`, daher keine Abnahme der Soll-Organisation. Kein Rollen-/Credential-Wechsel. |
| 25 | GitHub CLI und MCP | BLOCKED | CLI las privates Repository, [PR #3](https://github.com/SHADOWBASAR/Shadow1/pull/3) und [Actions](https://github.com/SHADOWBASAR/Shadow1/actions/runs/48223065609). Kein freigegebener privater GitHub-MCP nachgewiesen; öffentliche Suchwerkzeuge ersetzen ihn nicht. |
| 26 | Kusto Read-only | BLOCKED | Kein `kusto_query` mit bestätigtem `request_readonly_hardline=true` und autorisiertem Ziel gefunden. Kein Rohdatenexport. |
| 27 | Foundry-Toolboxen | BLOCKED | Vorige Offline-Renders bewahrt. Für Dev/Staging/Prod-ro fehlen im Prozess die jeweiligen `FOUNDRY_<PROFIL>_PROJECT_ENDPOINT` und `…_RESOURCE_ID`; kein neuer Live-GET. Voriger dokumentierter Stand: 404 für die verlangten Toolbox-Versionen. Kein Apply. |
| 28 | Sechs Dual-Mode-Skills | IMPLEMENTED | Sechs Zielrollen-Dateien vorhanden; frühere Paritätsbelege 18/18. Dienstzugriff, Skill-Read und Rechte nicht für alle sechs Rollen live geprüft. |
| 29 | Realer Tokenverbrauch | VERIFIED | Native Sessionmessung 14:41: 33 Input, ~9,0k Output, ~1,4 Mio. Cache-Read, ~23k neue Cache-Tokens; kumulierte, gerundete UI-Werte, kein Vergleich zum Codex-Einzelaufruf. |
| 30 | Bestehende Projekt-DBs erhalten | VERIFIED | Dieser Lauf adressierte ausschließlich die dedizierten OpenClaw-Container; keine Zugriffe oder Änderungen an alten SHADOW-Projekt-Stores. |
| 31 | Keine Secrets in versionierbaren Änderungen | VERIFIED | Nur diese redigierte Doku im Projekt-Commit; vorhandene DPAPI-Datei nicht verändert. Kein neuer API-Key, keine Klartext-Datei. |
| 32 | F-27/F-28 | VERIFIED | Referenzcode meldet 28 Crates und enthält `pub mod monitor;`; kein Kill, kein Reset, keine Projekt-DB-Änderung. |
| 33 | Rollback-Pfade | VERIFIED | Original-Compose `compose.pre-oc15-E8AEA1554B11.yaml.bak`, SHA-256 `E8AEA1554B112D9A663A9169F987E51D0B879CDEBAF145725F3EC7A4BDB2CCBC`. Ursprungsvariante hat den Offlinefehler; falls Rücknahme notwendig, Backup hashprüfen und nur API/Proxy anwenden. Nie `down -v` oder Daten löschen. Kein Rollback des unveränderten Gateways nötig. |

## Offene Entscheidungen und Beleggrenze

- OC15-05: Kein Projektionsimporter bzw. keine Importfreigabe im aktuellen Lauf; der dedizierte Projektgraph blieb leer. Für einen separaten kontrollierten Import zuerst die exakten Quellpfade und Revisionen festlegen.
- OC15-06/07: Tool Search `directory` mit 4/8 gelesen. Doppelte Cognee-Diagnose und Consent-Hinweis bei der lokalen Plugin-Inventur beobachtet; keine Policy geändert. Native Ereignisse `session:compact:after` und `after_compaction` sind in der installierten Doku belegt; letztere beobachten nur und können nach einem No-op laufen. Automatische Zustandswiederherstellung wurde weder aktiviert noch runtime-verifiziert.
- OC15-15: produktive autonome Betriebsfreigabe bleibt offen. Erst mit belegtem Lead→Worker-ACK und bestandener Cognee-Isolation in den vorgesehenen Betrieb übergehen. Die lokal getesteten Connector-/Laufzeitwerte sind E1-Betriebsbelege, keine Projekt-E2- oder E3-Abnahme. `E3=0`, `full_loop_accepted=false`.
- Gateway-Datei nicht geschrieben; der Hash blieb vor/nach dem lokalen Rollout unverändert. Workboard-Memory/Context-Karte `e2201e4b-5e7a-43e8-acb0-0961e5f71c45`: offener Kontext- und Isolationsbefund.
