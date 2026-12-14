# SHADOW auf Microsoft Foundry

| Umgebung | Manifest | Toolbox | Zugriff |
| --- | --- | --- | --- |
| Dev | `toolbox.dev.yaml` | `foundry-toolbox-dev` | Wiki, ADRs, Elastic-Suche und Coordinator über A2A |
| Staging | `toolbox.staging.yaml` | `foundry-toolbox-staging` | Dieselben Tool-Typen mit eigenen Projektverbindungen, Daten und Peer-Credentials |
| Produktion | `toolbox.prod-ro.yaml` | `foundry-toolbox-prod-ro` | Wiki, ADRs und genau `shadow_code_search` über eine eigene Elastic-Verbindung |

## Offline prüfen und rendern

```bash
bash foundry/deploy-foundry-stack.sh dev
bash foundry/deploy-foundry-stack.sh staging --dry-run
bash foundry/deploy-foundry-stack.sh prod --dry-run
bash foundry/deploy-foundry-stack.sh staging --render
```

Der Default ist Dev im Dry Run. Bash und Python 3 genügen. `PYTHON` kann auf den Interpreter des Projekt-Venv zeigen. Dry Run und Render arbeiten offline. Die YAML-Dateien verwenden JSON-Syntax, damit die Shell ohne zusätzliche Bibliotheken das JSON-API-Payload ausgeben kann. `--render` liest die Eingaben aus der Umgebung und gibt das Payload auf stdout aus. `.env.example` enthält Namen und leere Werte. Tokens werden über bestehende Projektverbindungen oder den Laufzeit-Secret-Store eingebunden.

### Toolbox-Version nach Freigabe veröffentlichen

```bash
bash foundry/deploy-foundry-stack.sh staging --apply
```

`--apply` benötigt die profilbezogenen Variablen aus `.env.example`, einschließlich Projekt-Endpunkt und Subscription-UUID. Azure CLI holt mit dem aktiven Login ein Token für Foundry. Das Skript liest vorhandene Versionen, verwendet bei übereinstimmender Definition deren versionierte MCP-URL und erstellt sonst eine Version mit anschließendem Readback. Für Veröffentlichungen pro Toolbox einen Publisher zur Zeit verwenden. Bei einem Fehler nach dem POST gleicht ein erneuter Aufruf zuerst den Versionsbestand ab. Verbindungen, Rollen, Infrastruktur und Agent-Versionen sind Voraussetzungen oder separate Schritte mit eigener Freigabe.

### Voraussetzungen für einen späteren Cloud-Anschluss

1. Pro Umgebung das Zielprojekt, ein vorhandenes Azure-AI-Search-Projekt-Connection-ID und zwei vorhandene semantische Indizes aus Azure-Readback auflösen. Das Manifest veröffentlicht die Instanzen unter `foundry_iq_wiki` und `foundry_iq_security_adrs`. Tool Search wird durch `toolbox_search` aktiviert. [Foundry IQ](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/ai-search), [Toolbox](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/toolbox), [Tool Search](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/tool-search).
2. Pro Umgebung eine vorhandene Remote-MCP-Verbindung auf den Kibana-Endpunkt `/api/agent_builder/mcp` referenzieren. Hinterlege `Authorization: ApiKey …` über die Secret-Eingabe für die Projektverbindung sowie `kbn-xsrf: true`, wenn vom Ziel benötigt. `shadow_code_search` ist die erwartete ID des freigegebenen Elastic-Agent-Builder-Suchtools. Prüfe sie gegen `tools/list`. Beschränke die Produktionsidentität auf die freigegebenen Code-Indizes und lesende Operationen. Die Toolbox erlaubt exakt diese Tool-ID und verlangt in Produktion eine Freigabe. Tool Search kann nur die bereits konfigurierten Tools vermitteln. [Elastic MCP](https://www.elastic.co/docs/explore-analyze/ai-features/agent-builder/mcp-server), [Elastic API-Key](https://www.elastic.co/docs/explore-analyze/ai-features/agent-builder/api-keys), [Foundry Tool-Authentifizierung](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/tool-authentication).
3. Für Dev und Staging das zugelassene HTTPS-OpenClaw-Gateway als eigenes `remote-a2a`-Verbindungsziel je Projekt hinterlegen. Die Verbindung injiziert `Authorization: Bearer …` für den jeweiligen OpenClaw-Peer. Verifiziere `/.well-known/agent-card.json`, A2A 1.0, die darin veröffentlichte JSON-RPC-URL und die passende Agent-Bindung. `openclaw-foundry-a2a.snippet.json5` ist eine deaktivierte Vorlage für einen einzelnen vertrauenswürdigen Peer und erwartet die echte Coordinator-ID. Bei einem gemeinsamen Gateway je Projekt einen eigenen Peer mit eigenem Secret und eine passende Coordinator-Bindung vorsehen. Der OpenClaw-Loopback ist nur lokal erreichbar. Cloud-Aufrufe setzen einen genehmigten HTTPS-Pfad und die erfolgreiche Discovery aus Foundry voraus. [OpenClaw A2A](https://docs.openclaw.ai/channels/a2a), [Foundry A2A](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/agent-to-agent).
4. Für Standard Agent Setup referenzieren die Capability Settings die Azure Cosmos DB for NoSQL, den Blob Storage und die Foundry-IQ-Ressource. Azure erstellt die verwalteten Verbindungen bei der Projektbereitstellung. Prüfe anschließend die Datenbank `enterprise_memory`. Cosmos DB benötigt laut Microsoft ein Account-Throughput-Limit von mindestens 3.000 RU/s. Die aktuelle Dokumentation führt fünf Baseline-Container zu je 1.000 RU/s auf. Provisioned Throughput und Serverless werden unterstützt. Prüfe den Bedarf pro Account inklusive weiterer Projekte und Container. Für die Deployment-Identität sind `Cosmos DB Operator` auf dem Cosmos-Konto und `Storage Blob Data Contributor` auf dem Storage-Konto relevant. Für Projektidentitäten gelten zusätzlich unter anderem `Storage Account Contributor`, granulare Blob- und Search-Rollen sowie `Cosmos DB Built-in Data Contributor` auf `enterprise_memory`. Bestehende Capability Settings und Rollen werden nur gelesen. [Standard Agent Setup und Rollenscopes](https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/standard-agent-setup).
5. Vor einer genehmigten Veröffentlichung vorhandene Versionen mit `GET {project}/toolboxes/{name}/versions?api-version=v1` abgleichen und eine inhaltlich identische Version wiederverwenden. Der dokumentierte POST derselben URL erzeugt eine neue Version. Prüfe deren versionierten MCP-Endpunkt mit `initialize`, `notifications/initialized`, `tools/list` und minimalen Lesefällen. Hänge die Version per vorhandener Remote-Tool-Verbindung über den versionierten MCP-Endpunkt mit `type: mcp` und `project_connection_id` am Foundry-Agenten ein. Nutze die im Zielprojekt genehmigte Entra-Identität und Scope `https://ai.azure.com/.default`. Für Rollback oder erneute Promotion wird die Referenz auf eine vorher verifizierte Version gesetzt. [Versionierung, Einbindung und Readback](https://learn.microsoft.com/en-us/azure/foundry/agents/how-to/tools/toolbox).

## OpenClaw als MCP-Client

`openclaw-foundry-mcp.snippet.json5` enthält drei deaktivierte Einträge. `FOUNDRY_TOOLBOX_DEV_URL` und `FOUNDRY_TOOLBOX_PROD_RO_URL` sind die vollständigen versionierten MCP-URLs, etwa `https://<account>.services.ai.azure.com/api/projects/<project>/toolboxes/<name>/versions/<version>/mcp?api-version=v1`. `ELASTIC_KIBANA_URL` ist die HTTPS-Kibana-Basis ohne abschließenden Schrägstrich. Dazu gehören die Laufzeit-Credentials `FOUNDRY_TOOLBOX_DEV_TOKEN`, `FOUNDRY_TOOLBOX_PROD_RO_TOKEN` und `ELASTIC_MCP_API_KEY`. Die statischen Bearer-Header benötigen ein gültiges Token mit Audience `https://ai.azure.com` und einen Refresh durch den Betreiber oder einen vorhandenen Secret-Provider. Prod delegiert Tool Search nur an die verifizierte Prod-Toolbox; der direkte Elastic-Eintrag hat eine eigene exakte Tool-Allowlist.

Vor Einbindung in ein aktives Profil jeden gewünschten Server einzeln prüfen. Für fehlende Eingaben den jeweiligen Vorlageneintrag außerhalb der aktiven Konfiguration belassen. Staging bleibt an das Staging-Projekt und dessen versioniertes MCP-Ziel gebunden. Falls dafür ein gesondertes OpenClaw-Staging-Profil existiert, übernimmt es das Dev-Template mit eigener URL und eigenem Token. Die unterstützten OpenClaw-Modelle sind `shadow-foundry/gpt-6.2-astra` und `shadow-foundry/model-router`.

## Gemeinsame Memory-Anbindung (keine Provisionierung)

Der lokalen OpenClaw-/Cognee-Schicht ist der bestehende Cosmos-NoSQL-Container nur für kuratierte Zusammenfassungen nachgelagert. `COSMOS_ENDPOINT`, `COSMOS_DATABASE` und `COSMOS_CONTAINER` müssen auf denselben vorhandenen Container zeigen. Der Adapter prüft `/agent_env` anhand der Container-Metadaten und beendet einen Zugriff bei Abweichung. Der oben beschriebene Foundry-Standard-Agent-Setup ist davon getrennt und kein alternatives Ziel dieses Adapters.

- `./foundry/check-azure-foundry-env.ps1` prüft nur Variablennamen und deren Präsenz.
- `./foundry/sync-skills-dual.ps1 -DryRun` zeigt überprüfte Skills und deren lokale Ziele; nur `-Mode Apply` kopiert, ohne vorhandene Dateien zu ersetzen.
- `python scripts/cosmos_memory_mcp.py health` arbeitet offline. MCP-Stdio bietet ausschließlich Leseoperationen. Eine Cloud-Einbindung oder Toolbox-Publikation erfordert passende, separat geprüfte Ressourcen und ist nicht Teil des Skill-Syncs.

Die Skills unter `skills/` aktivieren keine globale Skill-Registrierung.
