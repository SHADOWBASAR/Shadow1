# SHADOW auf Microsoft Foundry

| Profil | Manifest | Toolbox | A2A |
| --- | --- | --- | --- |
| Dev | `toolbox.dev.yaml` | `foundry-toolbox-dev` | OpenClaw Coordinator |
| Staging | `toolbox.staging.yaml` | `foundry-toolbox-staging` | Eigene Projektverbindung zum OpenClaw Coordinator |
| Produktion | `toolbox.prod-ro.yaml` | `foundry-toolbox-prod-ro` | Kein A2A |

## Cloud-Verbindungen

Die sechs Dienste werden über acht bestehende Foundry-Projektverbindungen vom Typ `RemoteTool` eingebunden. Für Foundry IQ benötigt jede Knowledge Base eine eigene Verbindung. Dev und Staging referenzieren zusätzlich je eine bestehende `RemoteA2A`-Verbindung. Alle Profile verwenden explizite Tool-Allowlisten. Prod-ro fordert für jede MCP-Operation eine Freigabe und verwendet eigene Projektverbindungen mit serverseitig auf Lesezugriffe beschränkten Identitäten.

| Dienst | Such- und Lesepfad |
| --- | --- |
| Cosmos DB for NoSQL | Der bestehende Remote-MCP liefert Health, Listen und Einzelabrufe für kuratierte Einträge in `enterprise_memory/shadow_shared_memory`. Die Partition ist `/agent_env`. |
| Foundry IQ | `foundry_iq_wiki`, `foundry_iq_adrs` und `foundry_iq_mermaid_specs` beantworten getrennt Wiki-, ADR- und Mermaid-Fragen mit `knowledge_base_retrieve`. |
| Azure DevOps | Azure Boards, Repos, Pipelines und Wiki in `shadowbug/shadow`. Wiki-Sync wird über Repo/Wiki sowie Pipeline- und Build-Readback geprüft. |
| GitHub | Issues, Pull Requests, Actions und veröffentlichter Code. Für indexierte Worktree-Stände zusammen mit Elasticsearch verwenden. |
| Kusto/ADX | `kusto_query` für lesende KQL-Analyse genehmigter Telemetrie. Der bestehende MCP muss ausschließlich den Query-Pfad mit `request_readonly_hardline=true` verwenden. Die Datenbankidentität benötigt Leserechte. |
| Elasticsearch | `elastic-code-index` referenziert den vorhandenen Kibana Agent Builder unter `/api/agent_builder/mcp`. Dessen Tool `shadow_code_search` liefert hybride Code- und Symbolsuche mit Quellpfad und Revisionsangabe. |

Die Namen in `allowed_tools` sind die Remote-MCP-Tool-IDs. Insbesondere Kusto, Cosmos und Elastic setzen voraus, dass die bestehenden Remote-Server die manifestierten IDs bereitstellen. Vor Veröffentlichung pro Server die IDs, Parameter, Effektgrenzen und effektiven Berechtigungen prüfen. Bei Azure DevOps werden die Remote-Toolnamen verwendet. Bei GitHub liegt ein nicht veröffentlichter Worktree außerhalb der GitHub API und kann nur über eine verifizierte Elastic-Projektion gefunden werden. [Azure DevOps Remote MCP](https://learn.microsoft.com/en-us/azure/devops/mcp-server/remote-mcp-server) · [GitHub MCP](https://github.com/github/github-mcp-server) · [Kusto-Abfrageeigenschaften](https://learn.microsoft.com/en-us/kusto/api/rest/request-properties) · [Elastic Agent Builder MCP](https://www.elastic.co/docs/explore-analyze/ai-features/agent-builder/mcp-server)

Tool Search aktiviert über `toolbox_search` die bedarfsgesteuerte Suche mit `tool_search` und `call_tool`. `defer_loading: true` dokumentiert die Absicht in den lokalen Manifesten. Der Renderer entfernt das Feld aus der Toolbox-Definition. Die Responses API hat dafür ein eigenes Tool-Schema. [Toolbox Tool Search](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/tool-search) · [Responses-Tool-Search](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/tool-search)

Dev und Staging bieten zusätzlich den nativen Code Interpreter im automatisch zugewiesenen Container und `web_search` mit Grounding with Bing Search. Beide erscheinen über Tool Search und sind in Prod-ro ausgeschlossen. Für Bing ausschließlich öffentliche Suchanfragen verwenden. [Toolbox-Tools](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/toolbox) · [Bing-gestützte Toolbox-Websuche](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/web-search)

### Identitäten und Memory

- Cosmos nutzt zwei Entra-Vertrauensgrenzen. Die Foundry-Projektverbindung authentifiziert sich mit `ProjectManagedIdentity` bei der vorhandenen Remote-MCP-Anwendung. `FOUNDRY_<PROFIL>_COSMOS_MCP_AUDIENCE` enthält deren Entra Application ID URI. Der Remote-MCP greift mit seiner vorhandenen Managed Identity auf Cosmos zu und prüft `/agent_env` anhand der Container-Metadaten. Für Prod-ro muss er die Produktionspartition serverseitig begrenzen. Die drei Cosmos-Variablen bezeichnen denselben vorhandenen NoSQL-Speicher. Lokale Cognee-Daten und Graphen bleiben vom Cloud-Routing getrennt.
- Die drei bestehenden IQ-Verbindungen verwenden `ProjectManagedIdentity` mit Audience `https://search.azure.com/`. Die MCP-URLs werden aus dem Suchdienst und den drei Knowledge-Base-Namen gebildet. [Foundry IQ Knowledge Base MCP](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/foundry-iq-connect)
- A2A verwendet pro Dev- oder Staging-Projekt den genehmigten extern erreichbaren HTTPS-Endpunkt aus der jeweiligen Verbindung. Prüfe `/.well-known/agent-card.json`, A2A 1.0, die veröffentlichte JSON-RPC-URL und die Coordinator-Bindung. `openclaw-foundry-a2a.snippet.json5` ist die vorhandene deaktivierte Peer-Vorlage. [Foundry A2A](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/agent-to-agent) · [OpenClaw A2A](https://docs.openclaw.ai/channels/a2a)

## Offline prüfen und rendern

```powershell
./foundry/bind-cloud-connections.ps1 -Profile dev
./foundry/bind-cloud-connections.ps1 -Profile staging -Render
./foundry/bind-cloud-connections.ps1 -Profile prod-ro -RegistrationPlan
```

```bash
bash foundry/deploy-foundry-stack.sh dev
bash foundry/deploy-foundry-stack.sh staging --render
bash foundry/deploy-foundry-stack.sh prod-ro --registration-plan
```

Default ist Dev im Dry Run. Bash und Python 3 genügen. Unter Windows verwendet der PowerShell-Einstieg Git Bash. `PYTHON` kann auf den Interpreter des Projekt-Venv zeigen. `prod` bleibt ein Alias für `prod-ro`. Die YAML-Manifeste verwenden JSON-Syntax. Render schreibt nur das Foundry-Payload auf stdout. Die passenden Prozessvariablen stehen in [`.env.example`](.env.example). Ziel-URLs und Verbindungsnamen sind öffentliche Konfiguration ohne Zugangsdaten.

Der Registrierungsplan gibt die Argumentlisten für Azure Developer CLI (`azd` mit `microsoft.foundry`) als JSON aus. Er enthält eine Vorlage zur Projektauswahl und pro Verbindung die Art, das Ziel und, soweit festgelegt, Identität und Audience. `<approved-auth-type>` ist ein Platzhalter für die am Ziel genehmigte Authentifizierung. Geheimnisse gehören in den vorgesehenen Secret Store bzw. den genehmigten Konfigurationsweg der Projektverbindung. [Foundry Toolbox mit azd](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/toolbox?pivots=azd&view=foundry)

## Bestehende Verbindungen prüfen und versioniert binden

```powershell
./foundry/bind-cloud-connections.ps1 -Profile staging -Readback
./foundry/bind-cloud-connections.ps1 -Profile staging -Apply
```

`-Readback` führt authentifizierte ARM-GETs über Azure CLI aus. Projektendpunkt, ARM-Ressourcen-ID und Subscription müssen dasselbe Ziel benennen. Jede Verbindung muss im angegebenen Projekt existieren und dem manifestierten Ziel und Verbindungstyp entsprechen. Cosmos und Foundry IQ erfordern zusätzlich die passende projektbezogene Managed Identity und Audience. Die Cosmos-Konfiguration muss den bestehenden Account sowie `enterprise_memory/shadow_shared_memory` benennen. Der ARM-Readback allein bestätigt weder den Datenzugriff noch die Tool-Semantik. [Project Connections API](https://learn.microsoft.com/en-us/rest/api/aifoundry/accountmanagement/project-connections/get)

`-Apply` veröffentlicht ausdrücklich eine Toolbox-Version und prüft vorab alle Verbindungen. Das Skript verwendet bei passender Definition eine bestehende Version. Andernfalls erstellt es eine Toolbox-Version und verifiziert sie per GET. Pro Toolbox nur einen Publisher gleichzeitig verwenden. Ein erneuter Lauf nach einem unterbrochenen POST gleicht zuerst die vorhandenen Versionen ab. Die versionierte MCP-URL wird auf stdout geschrieben. [Foundry Toolbox REST-API](https://ai.azure.com/api-reference/toolboxes/create-toolbox-version/)

### Fehlende Managed-Identity-Verbindungen optional registrieren

```powershell
./foundry/bind-cloud-connections.ps1 -Profile staging -Apply -RegisterMissingIdentityConnections
```

Der entsprechende Bash-Schalter lautet `--apply --register-missing-identity-connections`. Das Opt-in erlaubt das Anlegen der vier fehlenden `ProjectManagedIdentity`-Verbindungen für den bereits vorhandenen Cosmos Remote-MCP und die drei vorhandenen Foundry-IQ-Endpunkte. Vorab werden der vollständig gelesene Projektbestand und die Übereinstimmung aller bereits vorhandenen Einträge geprüft. Azure DevOps, GitHub, Kusto, Elasticsearch und A2A müssen bereits verbunden sein. Die Registrierung verwendet `azd ai connection create` mit explizitem Projektendpunkt und ohne `--force`. Das Skript liest jede neu registrierte Verbindung per ARM zurück, bevor es die Toolbox-Version bindet. Ein erneuter Lauf verwendet die verifizierten Einträge. [Verhalten von azd bei vorhandenen Verbindungen](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/debug-hosted-agent#fix-create-failures-for-existing-resources)

### Hosted Agent

Für den vorhandenen Hosted Agent `FOUNDRY_PROJECT_ENDPOINT` auf dessen Projekt, `SHADOW_FOUNDRY_PROFILE` auf das bereitgestellte Profil und `TOOLBOX_ENDPOINT` auf die ausgegebene versionierte MCP-URL setzen. [`hosted_toolbox.py`](hosted_toolbox.py) in den Agent-Build-Kontext aufnehmen und in der vorhandenen Agent-Factory verwenden.

```python
import os

from azure.identity.aio import ManagedIdentityCredential
from hosted_toolbox import hosted_toolbox

credential = ManagedIdentityCredential(client_id=os.environ.get("FOUNDRY_AGENT_INSTANCE_CLIENT_ID"))
toolbox = hosted_toolbox(credential)
# Toolbox an die tools-Liste der vorhandenen Agent-Definition anhängen.
```

Die Agent-Factory verwaltet das Credential im selben Lebenszyklus wie den Agent-Client. Die Bindung prüft vor der SDK-Initialisierung Projekt, Profil und Versionspfad.

Agentenregeln sollen `tool_search` für spezialisierte Fähigkeiten verwenden und mit der freigegebenen Modellzuordnung des jeweiligen Projekts arbeiten. Vor der Agent-Promotion den versionierten MCP-Endpunkt mit `initialize`, `notifications/initialized`, `tools/list` und `tool_search` prüfen. Pro Dienst einen lesenden Aufruf mit dem wirklichen Agent-Kontext verifizieren. Für Prod-ro zusätzlich prüfen, dass Tool Search keine Schreib- oder A2A-Operation auflösen kann. Die zuvor verifizierte versionierte URL dient als Rollback-Ziel. [Hosted-Agent-Quickstart](https://learn.microsoft.com/en-us/azure/foundry/agents/quickstarts/quickstart-toolbox-agent) · [Agent Framework FoundryToolbox](https://learn.microsoft.com/en-us/agent-framework/integrations/by-component/tools/foundry-toolbox)

## OpenClaw als MCP-Client

`openclaw-foundry-mcp.snippet.json5` enthält drei deaktivierte Einträge. `FOUNDRY_TOOLBOX_DEV_URL` und `FOUNDRY_TOOLBOX_PROD_RO_URL` sind die vollständigen versionierten MCP-URLs. `ELASTIC_KIBANA_URL` ist die HTTPS-Kibana-Basis ohne abschließenden Schrägstrich. Dazu gehören die Laufzeit-Credentials `FOUNDRY_TOOLBOX_DEV_TOKEN`, `FOUNDRY_TOOLBOX_PROD_RO_TOKEN` und `ELASTIC_MCP_API_KEY`. Die statischen Bearer-Header benötigen ein gültiges Token mit Audience `https://ai.azure.com` und einen Refresh durch den Betreiber oder einen vorhandenen Secret-Provider. Prod delegiert Tool Search an die verifizierte Prod-Toolbox. Der direkte Elastic-Eintrag hat eine eigene exakte Tool-Allowlist.

Vor Einbindung in ein aktives Profil jeden gewünschten Server einzeln prüfen. Staging bleibt an das Staging-Projekt und dessen versioniertes MCP-Ziel gebunden. Falls dafür ein gesondertes OpenClaw-Staging-Profil existiert, übernimmt es das Dev-Template mit eigener URL und eigenem Token. Die unterstützten OpenClaw-Modelle sind `shadow-foundry/gpt-6.2-astra` und `shadow-foundry/model-router`.

## Lokale Prüfung

- `python -m unittest discover -s foundry -p test_cloud_connections.py -v` prüft die drei Profile, Render- und Registrierungsdaten sowie die Fehlergrenzen mit simulierten Azure-Antworten.
- `python scripts/cosmos_memory_mcp.py health` prüft den lokalen Cosmos-Adapter offline. Sein Stdio-MCP bietet ausschließlich Leseoperationen.
- `./foundry/check-azure-foundry-env.ps1` prüft Variablenpräsenz für den bisherigen Azure-AI-Search-Vertrag. Den neuen Toolbox-Vertrag prüft `bind-cloud-connections.ps1 -Render`.
- `./foundry/sync-skills-dual.ps1 -DryRun` zeigt überprüfte Skills und lokale Ziele. `-Mode Apply` kopiert, ohne vorhandene Dateien zu ersetzen.
