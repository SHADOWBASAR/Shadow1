# SHADOW Phase 3 · Abnahme OpenClaw und Entwicklungsplattform

**Stichtag:** 14.12.2026, Europe/Berlin. **Quellbasis:** `b2f9dfeb5b3a3101f6f43451e6e61725640c1705`, Branch `feat/movy-01-06-integration`, mit vorhandenem Dirty-Worktree. Neue Foundry-/Cosmos-Vorarbeiten sind nicht identisch mit HEAD. Die drei State-JSONs bestehen die Schemata, bezeichnen aber noch `49050e65`; der Prod-Digest enthält keine beobachtete Revision und keinen Laufzeitzeitpunkt. Keine Status-Promotion, kein Testlauf auf einer VM, keine Migration oder Cloud-Veröffentlichung.

## Wiedereinstieg (< 2048 UTF-8-Bytes)

`b2f9dfeb`; 29 Workspaces, Gateway `18789`, 7 direkte und 20 zusätzliche statisch erreichbare Rollen. Workboard `e2201e4b-5e7a-43e8-acb0-0961e5f71c45` bleibt offen. Direkte Router-Canaries erfolgreich. Collector unter Lead blockiert, normaler Leaf-Start angenommen, Rückgabe nicht lesbar. Docker/Secret-Bindings fehlen; SSH `192.168.178.46:22` Timeout. Phase-3-Cosmos 25 Tests, nicht 32; zuletzt Azure `/project`, aktuell kein bestätigtes `/agent_env`-Ziel. Native DevOps-Abfrage liest `shadowfuck/shadow`; Übergabe nennt `shadowbug/shadow`, CLI-Identität nicht verfügbar. GitHub CLI gelesen; unvollständiger Elastic-Index, lokaler Katalogtreffer am Arbeitsbaum bestätigt. Nächster Schritt: Leaf-Receipt und saubere Fehlerisolation; Memory erst mit autorisierter Docker-/Secret-Bereitstellung verifizieren. `E3=0`, `full_loop_accepted=false`.

## 30 Prüfpunkte

`VERIFIED` gilt ausschließlich für den benannten Nachweis. `PREPARED` bezeichnet einen vorhandenen Vertrag oder Teilnachweis ohne vollständigen Lauf. `BLOCKED` bezeichnet eine aktuell fehlende Voraussetzung oder fehlende Belegbarkeit, `FAILED` einen ausgeführten fehlgeschlagenen Check.

| Nr. | Prüffeld | Status | Nachweis / Grenze |
|---:|---|---|---|
| 01 | Gateway | VERIFIED | `127.0.0.1:18789` lauscht; Session-Status `2026.12.10 (0f68edc)`. Kein Neustart. |
| 02 | 29 Agenten | VERIFIED | 29 Einträge im aktiven Profil; `agents_list` zeigt für Coordinator sieben zulässige direkte Ziele, nicht den Gesamtbestand. |
| 03 | Workspace-Routen | VERIFIED | 29 unterschiedliche aufgelöste Verzeichnisse, alle vorhanden. Keine Neuanlage. |
| 04 | Coordinator-Swarm | VERIFIED | Zwei parallele native strukturierte Collector-Rückgaben über `shadow-foundry/model-router-1`; Reviewer prüfte `git rev-parse` Exit 0. |
| 05 | Zwei Ebenen und Fehlerisolation | PREPARED | Lead akzeptiert. Verschachtelter Collector: gewöhnliche Kinder vom Collector verboten; `collect=true` für Lead-Oberfläche nicht verfügbar. Gewöhnlicher Lead akzeptierte `shadow-worker-rust-py` unter Run `3a401c7e-55a4-4c8b-b60b-b4cb1f24f17e`; keine Ausführungs-Rückgabe, Sitzungsverlauf meldet „No session found“. Fehlerisolation am Leaf nicht nachgewiesen. |
| 06 | Leaf-Self-Spawn | PREPARED | 22 Rollen ohne aufgelöste `allowAgents`-Kanten, null Self-Kanten, kein Zyklus im statischen Graphen. Kein wirksamer Leaf-Laufzeittest. |
| 07 | Workboard-Karten | VERIFIED | Bestehende Karten gelesen; keine Karten, Sessions oder Historie gelöscht oder neu angelegt. |
| 08 | Progress Card | VERIFIED | Aktualisierung und Revisionen vom nativen Tool bestätigt. |
| 09 | Skill Search/Read | VERIFIED | Native Rückgaben für `skills_search` und `skills_read` im Coordinator. Sechs erwartete Rollen-Skill-Dateien vorhanden; tatsächliche Zulassung je Rolle nicht vollständig abgenommen. |
| 10 | Tool Search/Describe | VERIFIED | Native Discovery, Toolparameter und echte MCP-Aufrufe; Collector-/Announcing-Details aus installiertem Katalog. Kein pauschales Aktivieren. |
| 11 | Tokenoptimierung | PREPARED | Reale Einzellauf-Metadaten unten. Kein kontrollierter Vorher/Nachher-Vergleich des rendernden Prompt-Engines, keine geschätzten Einsparwerte. |
| 12 | Eigenes Cognee-Backend | BLOCKED | `18011` ohne Listener, Docker-Engine Exit 1, Secret-Bindings fehlen. Separater isolierter Stack und Overlay vorhanden, nicht angewendet. |
| 13 | Eigener Neo4j-Graph | BLOCKED | `17687` ohne Listener; benannter SSH-Aufruf mit unveränderter Hostprüfung: Timeout / Exit 255. Separate Volumes und sechs geplante Constraints statisch bestätigt. Keine Persistenz-/Restore-Abnahme. |
| 14 | Neo4j-MCP Read-only | PREPARED | Deaktivierte Vorlage mit Loopback, `NEO4J_MCP_READ_ONLY`, Toolfilter `get-schema`/`read-cypher`; kein `initialize`, `tools/list`, `RETURN 1` oder Live-Schreibsperrtest. |
| 15 | Cosmos-Regression | VERIFIED | Knowledge-Worker: `.venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider tests/test_cosmos_memory_mcp.py` → **25 bestanden**, Exit 0, auf Dirty-Worktree. Adapter SHA-Prefix `BF0B91ABD98954B0`, Tests `350F38717257AB17`. Behauptete 32 nicht bestätigt. |
| 16 | Cosmos `/agent_env` | BLOCKED | Variable-Namen `COSMOS_ENDPOINT`, `COSMOS_DATABASE`, `COSMOS_CONTAINER` im Prozess nicht gesetzt. Letzter Azure-Readback derselben Unterhaltung: sichtbarer Container `/project`; kein passendes Ziel verifiziert. Kein Sync oder Ersatz-Container. |
| 17 | Elastic-Symbolsuche | FAILED | Nativer MCP auf `shadow-development-pilot` erreichbar, exaktes Symbol in zwei Suchvarianten mit 0 Treffern. Lokaler Symbolkatalog funktioniert; siehe unten. Keine Indexmutationen. |
| 18 | Azure DevOps CLI | BLOCKED | Erweiterung 1.0.10 vorhanden. Projektabfrage mit beiden dokumentierten Organisationsnamen Exit 1, Klasse Identität/Login. Keine Credential-Änderung. |
| 19 | Azure DevOps MCP | VERIFIED | Coordinator erhielt Status für [Pipeline 1 / Build 1](https://dev.azure.com/shadowfuck/shadow/_build/results?buildId=1): fehlgeschlagen, Runner nicht verfügbar. Lead Deploy hat diesen MCP nicht. Widerspruch zur `shadowbug/shadow`-Vorlage vor jeder Umverdrahtung klären. Kein Build gestartet. |
| 20 | GitHub CLI/MCP | PREPARED | CLI-Authentifizierung und Repository-Readback Exit 0, Default `main`, drei Actions-Laufstatus lesbar. Offizieller GitHub-MCP nicht nachgewiesen; natives GitHub-Lesewerkzeug ersetzt diese Abnahme nicht. |
| 21 | Kusto Read-only | BLOCKED | Kein erlaubtes Telemetrie-Tool in Prod-Rolle, kein `KUSTO_TOKEN_RESOURCE`; Azure-Metadatenabruf nicht belastbar (`az` Exit 255; eine frühere JSON-Auswertung scheiterte am Shell-Parameter). Kein Cluster behauptet, keine Telemetrieabfrage. |
| 22 | Foundry IQ drei KBs | PREPARED | Vorbereitete Toolbox-/Cloud-Skriptverträge; keine belegten Live-Citations oder drei erreichbaren Knowledge Bases. |
| 23 | Native Foundry Tool Search | PREPARED | Dev/Staging/Prod Dry-Runs Exit 0. Früherer GET-Abgleich in dieser Unterhaltung lieferte 404 für angefragte Toolbox-Versionen; kein erfolgreicher aktueller Versions-/Tool-Readback, keine Veröffentlichung. |
| 24 | A2A | PREPARED | Vorlage vorhanden; keine registrierte/erreichbare Cloud-A2A-Strecke mit Canary bestätigt. |
| 25 | Prod-ro | PREPARED | Production Lead sah `read`/`sessions_spawn`, kein Shell-, Kusto- oder Jetson-Tool. Kein `delegateToolsTo`; GCP-Operator statisch nicht erreichbar. Effektive Rechte von indirekten Rollen und VM-/Jetson-Livezugriff nicht abgenommen; keine Lockerung. |
| 26 | Secret-Freiheit | VERIFIED | Dieser Bericht enthält keine Klartext-Secrets; Diagnosen beschränkt auf Namen/Status. Kein pauschales Secret-Audit fremder Dirty-Dateien behauptet. |
| 27 | Projekt-Datenbanken | VERIFIED | In dieser Phase keine Projekt-DB gelesen, beschrieben, übernommen oder zurückgesetzt. Kein Backend-Start. |
| 28 | F-27/F-28 | VERIFIED | 28 lokale `path`-Dependencies mit vorhandenem Manifest, `pub mod monitor;` vorhanden; betroffene Rust-Dateien sauber. Keine Speicheroperation. Kein Echo alter E2/E3-Behauptungen. |
| 29 | Git-State | VERIFIED | Lokaler HEAD, Worktrees, Dirty-Dateien und State-Drift erfasst. Fremde Änderungen nicht übernommen, nicht zurückgesetzt, kein Push. |
| 30 | Rollback | PREPARED | Keine produktive Änderung rückzunehmen. Für ein späteres Delta nur aktive Konfiguration sichern und Hash festhalten; erst Schema-/Plugin-Prüfung, dann autorisierter Einzel-Writer und Hot-Reload-Readback. Bei Fehler nur eigenes Delta zurücknehmen und Hash/Status erneut prüfen. DB-Backup/Restore ausschließlich in getrennte Recovery-Umgebung; hier nicht ausgeführt. |

## Messungen und wiederverwendbare Diagnose

- Die mitgelieferte Codex-Referenz ist keine neue Messung: Systemprompt 27.479 Zeichen, Tools 8.209, Skills 350. Aktuelle `session_status`: Kontext 174k/922k, sechs Compactions, Tokenanzeige unvollständig. Die vollständigen gerenderten Prompt-/Schema-Größen wurden nicht exponiert. Live Plugin-Liste: **27 geladen, 63 deaktiviert**, Exit 0. Natives Skill-Suchregister: 71 Texttrefferquellen und zwei Metadaten-Einträge; separater `skills list`-Abruf lief ins Timeout. Funktionsduplikate oder per-Agent-Zahlen nicht geschätzt.
- Router-Metadaten einzelner unterschiedlicher Canaries: Evidence `12.092` Input / `511` Output; Lead Dev `10.507` / `521`; Lead Prod `5.076` / `662`. Das sind keine A/B-Messungen desselben Tasks. Vorab begrenzte Worker-Rückgaben waren nicht durchgehend unter 2 KiB; für kurze Canaries strukturierte Schemata mit Feldgrenzen verwenden.
- Lokaler Symbolkatalog: `bound_local_crates_count`, `rust_controller/src/lib.rs:78`, Quellrevision `821289e1`. Indexierte Datei ist gegenüber `b2f9dfeb` bytegleich; Worktree identisch nach EOL-Normalisierung. 25 lokale Versuche: vollständiges Lesen und Finden **3.064 Bytes / 0,5843 ms Median**; Lesen bis zur bekannten Zeile **2.897 Bytes / 0,5083 ms** vom Python-Reader abgegeben. Zweite Zeit **ohne** Katalogabfrage; keine plattformübergreifende Performance-/Tokenersparnis daraus abgeleitet. Elastic lieferte keinen Treffer. SCIP und B-End-to-End-Latenz nicht nachgewiesen.
- Foundry-Vertragstests im aktuellen Entwicklungsstand (`foundry/test_cloud_connections.py`, SHA-Prefix `B1AF0D00E8E6FCA0`): Projekt-Python zuerst **5 bestanden, 2 fehlgeschlagen**, Exit 1, `ssl.SSLError` bei `SSLContext` vor den simulierten HTTP-Aufrufen. Direkter TLS-Primitive-Check anschließend auf beiden Interpretern erfolgreich. System-Python: **7 bestanden + 6 Subtests**, Exit 0. Intermittenten Projekt-Interpreter-Fehler nicht als behoben markieren; keine Cloud-Verbindung durch diese Tests. Kein TLS-Guard verändert.
- Vorrangiger nächster Nachweis: Lead→Leaf mit sichtbarem Ergebnis und realem unabhängigen Fehlertest; dann isolierten Memory-Stack nur bei bestehender Docker-/Secret-Bereitstellung starten. Anschließend die verbliebenen Cloud-Routen mit autorisierter Identität und schmaler Read-only-Tooloberfläche prüfen. Keine Rechte erweitern, um Toolgrenzen zu umgehen.

**Schutz:** Keine Gateway-, ACL-, Credential-, Agenten- oder Modelländerungen, keine Übernahme alter Projektbestände, keine Worktree-Resets. `E3=0`; `full_loop_accepted=false`.
