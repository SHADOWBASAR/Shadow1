# OpenClaw Memory-Integration · 2026-12-14

Auftrag `MEMORY-SELF-INTEGRATION`, Ausgangsrevision `49050e65`. Dieser Bericht dokumentiert den lokalen Stand; er ist **keine Cloud-Freigabe**. `~` meint hier `C:\Users\User`, `old` meint `~\.openclaw-shadow-clean-20261111`. Relative Projektpfade beziehen sich auf `~\Desktop\Shadow1`.

## Laufzeit und Schutz

- OpenClaw `2026.12.10` (`0f68edc`); Listener `127.0.0.1:18789`, kein Listener auf `17989` bei der Prüfung. `memory-core`, `active-memory`, `memory-wiki`, `cognee-openclaw`: geladen. Memory-Slot bleibt `cognee-openclaw`; der Validator meldet bereits vorher eine doppelte Cognee-Installation, ohne die Konfiguration abzulehnen. Keine Plugin-Installation/-Deinstallation durchgeführt.
- Die drei `state/*.json` wurden gegen ihre vorhandenen Schemata geprüft. Die lokalen Wissens- und Graph-Stores werden nicht automatisch exportiert. Neo4j, Kùzu und Sophia wurden weder umkonfiguriert noch beschrieben oder zurückgesetzt; keine End-to-End-Abnahme dieser Datenbanken durch diesen Auftrag. Keine Änderungen an Workboard-Karten, Evidenzgraden, Graphen oder Sessions; insbesondere wird aus dieser Integration kein E2/E3- oder Full-Loop-Nachweis abgeleitet.
- `~\.openclaw\openclaw.json` blieb bytegleich; kein Gateway-Neustart, keine ACL-/Credential-Änderungen, keine Azure-Ressourcen angelegt. `old` war ausschließlich Lesequelle.

## Adapter und Azure-Readback

`cosmos_memory_mcp.py` verwendet nur `COSMOS_ENDPOINT`, `COSMOS_DATABASE`, `COSMOS_CONTAINER`, standardmäßig mit `DefaultAzureCredential`. Es gibt keinen Standard-Account. Der MCP-Dienst exportiert nur Health, List und Read. Secret-Werte werden nicht als Health-Daten zurückgegeben. Auf Live-Pfaden muss die bestehende Container-Metadaten-Partition exakt `/agent_env` sein. Einzelne geprüfte Fakten, Session-Zusammenfassungen und Schwarmzustände benötigen einen kuratierten Eingabedatensatz; keine automatische Übertragung von Transkripten, Workboard-Dumps oder Graphdaten. Die Schema- und Freigabefelder ersetzen keine echte fachliche Freigabe. CLI-Inserts sind append-only und nur für Dev/Staging mit `--allow-write --execute` möglich. Der frühere Codex-Adapter hat keinen eigenen Cosmos-Zugriff mehr; seine separate lesende Suchfunktion erfordert ein explizites Azure-Search-Ziel und filtert auf freigegebene Inhalte.

Lesender Azure-Abgleich: ein sichtbares aktiviertes Abonnement, ein Cosmos-NoSQL-Konto, ein sichtbarer Container mit Partition `/project`, kein `/agent_env`. Der Adapter wurde nicht zum Lesen von Dokumenten gegen diesen abweichenden Container gestartet. Drei Foundry-Projekte lieferten Projektendpunkte aus ARM; sechs GET-Prüfungen auf `foundry-toolbox-dev`/`foundry-toolbox-prod-ro` ergaben je „nicht gefunden“. Keine Version veröffentlicht. Damit sind keine passenden persistenten Cloud-Ziele für diesen Auftrag verifiziert.

Env-Check ohne Werte: vorhanden `AZURE_FOUNDRY_API_KEY`, `AZURE_FOUNDRY_ENDPOINT`, `AZURE_FOUNDRY_MODEL`. Fehlend `COSMOS_ENDPOINT`, `COSMOS_DATABASE`, `COSMOS_CONTAINER`, die geprüften `FOUNDRY_DEV_*`-Verbindungen, `FOUNDRY_TOOLBOX_{DEV,PROD_RO}_{URL,TOKEN}`, `ELASTIC_KIBANA_URL`, `ELASTIC_MCP_API_KEY` und `KUSTO_TOKEN_RESOURCE`.

## Patch und 29-Agenten-Struktur

`~\.openclaw\openclaw.self-integrated.patch.json` ist eine **nicht angewendete JSON-Objekt-Delta-Datei**. Die rekursiv in den Live-Bestand eingerechnete Fassung wurde nur im Speicher gegen das installierte OpenClaw-JSON-Schema und das installierte `active-memory`-Manifest validiert. Inhalt: Workspace-Ziel für `shadow-azure-devops`, `active-memory` nur für `shadow-coordinator` mit `model-router-1` und `gpt-6.2-sol` als `modelFallback`, und ein deaktivierter `cosmos-dual-memory`-Stdio-Eintrag mit dem verifizierten Projekt-Interpreter. Kein Secret, keine Remote-URL, kein automatischer Start. Bestehende `shadow1-devops-status` und `shadow1-development-search` bleiben unverändert. `azure-devops`, Dev- und Prod-RO-Toolbox-Aliasse ohne verifizierte Anschlüsse sind bewusst nicht im anwendbaren Delta. Die 7 tatsächlich registrierten Agents bleiben unverändert; kein Self-Spawn und keine neuen Delegationsrechte. Die übrigen 22 für die Zielzahl 29 wurden mangels verifizierter ID-, Rollen- und Workspace-Liste nicht definiert.

## Geprüfte Artefakte

Nicht versionierte Vorarbeiten lassen sich nicht vollständig einem Autor zuschreiben. Identifizierbar in Git ist der frühere Codex-Memory-MCP aus `78b7995d` (`scripts/shadow_memory_mcp.py`, `scripts/requirements-memory-mcp.txt`, spätere Projekt-Codex-Konfiguration ohne aktiven Aufruf des Legacy-Skripts); es wurde kein Zugriff auf private Codex-Transkripte benötigt. Die Tabelle trennt Vorhandensein von Aktivierung.

| Pfad | Status |
| --- | --- |
| `scripts/cosmos_memory_mcp.py`; `foundry/cosmos/cosmos-memory-schema.json`; `tests/test_cosmos_memory_mcp.py` | Übernommen/integriert, offline geprüft, kein Cloud-Sync |
| `scripts/shadow_memory_mcp.py`; `tests/test_platforms_telemetry_and_gcs_sync.py` | Übernommen: Legacy-Cosmos-Fallback entfernt; Suchvertrag getestet |
| `foundry/.env.example`; `foundry/README.md`; `foundry/deploy-foundry-stack.sh`; `foundry/check-azure-foundry-env.ps1`; `foundry/sync-skills-dual.ps1` | Übernommen; Dry-Run/Präsenzprüfung lokal |
| `foundry/toolbox.dev.yaml`; `foundry/toolbox.staging.yaml`; `foundry/toolbox.prod-ro.yaml` | Übernommen/validiert; offline, nicht veröffentlicht |
| `foundry/a2a-agents-manifest.yaml` | Übernommen als deaktivierte Vorlage, nicht gebunden |
| `foundry/openclaw-foundry-a2a.snippet.json5`; `foundry/openclaw-foundry-mcp.snippet.json5`; `foundry/.gitignore` | Vorbestand; unverändert, keine Snippets aktiviert |
| `foundry/skills/{cosmos-memory-state-ops,cosmosdb-dual-memory,foundry-agent-verify-routine,foundry-iq-domain-grounding,foundry-toolbox-lifecycle}/SKILL.md` | Geprüft und in `~\.openclaw\workspaces\shadow-coordinator\skills\<Name>\SKILL.md` übernommen |
| `old\workspaces\shadow-coordinator\skills\{coordinator-memory-protocol,coordinator-progress-and-cards,coordinator-safe-config-ops,coordinator-skill-and-tool-router}\SKILL.md` | Übernommen; Memory-Protokoll auf aktuellen Vertrag angepasst |
| `old\workspaces\shadow-coordinator\skills\{a2a-exposed-setup,github,memory-never-forget,self-improving-agent,skill-vetter,thinking-frameworks}\SKILL.md` | Bereits lokal vorhanden; Verzeichnisinhalte identisch, nicht überschrieben |
| `old\openclaw.shadow-coordinator.20261214_180459.patch.json`; `old\openclaw.json.before-foundry-catalog-20261117` | Altpatch als Referenz inventarisiert; Profilkopie nicht angewendet oder übernommen |
| `~\.openclaw\openclaw.self-integrated.patch.json` | Im Patch enthalten: Workspace, `active-memory` und deaktivierter Cosmos-Connector |
| `state/{deploy-matrix,dev-matrix,prod-health-digest}.json`; `state/schemas/{deploy-matrix,dev-matrix,prod-health-digest}.schema.json`; `scripts/update_git_state.py` | Vorhanden; JSON-Paare validiert, Dateien unverändert |
| `.env.neo4j.example`; `config/openclaw-neo4j-mcp.snippet.json5`; `docker-compose.neo4j.yml`; `scripts/neo4j-backup.sh`; `scripts/neo4j-init-schema.cypher`; `data/cloud_results_backup/vm_spot/remote_sync.cypher` | Vorhanden; nicht angewendet, unverändert, keine Graphoperationen ausgeführt |
| `skills-catalog/` | Im Projekt nicht vorhanden |

## Verifikation

- `.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider tests/test_cosmos_memory_mcp.py tests/test_platforms_telemetry_and_gcs_sync.py`: **25 bestanden**, Exit 0. Unabhängiger `shadow-evidence-reviewer`: **18 Adaptertests**, Exit 0, keine Freigabe zur Cloud-Aktivierung.
- Echter lokaler MCP-Stdio-Handshake mit `initialize`, `tools/list`, Health-Aufruf (ohne Cosmos-/Azure-Env): Exit 0; exakt die drei Read-only-Tools.
- Dev-, Staging- und Prod-RO-Toolbox-Dry-Runs, PowerShell-/YAML-Checks, drei State-Schemata und beide Konfigurationsschemata bestanden. Keine Cloud-Versionen oder Daten geschrieben. Statischer Secret-Scan der Anschlussdateien: keine Treffer in den geprüften Mustern.
- Der nächste Cloud-Schritt benötigt ein **bereits vorhandenes, freigegebenes** NoSQL-Ziel mit `/agent_env`, gültige Data-Plane-Leseberechtigung und die drei Prozessvariablen. Eine Änderung der bestehenden `/project`-Partition oder das Anlegen einer Ersatzressource ist nicht Teil dieses Auftrags.
