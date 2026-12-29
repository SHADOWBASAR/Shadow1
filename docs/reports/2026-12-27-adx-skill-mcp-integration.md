# ADX Skill-/MCP-Integration für SHADOW-Agenten

**Datum:** 2026-12-27  
**Worktree:** `C:/Users/User/Desktop/Shadow1-openclaw-wt` (`feat/openclaw-sync`)  
**Rolle:** `shadow-db-kusto`  
**Status:** lokale Integration abgeschlossen; Live-ADX weiterhin nicht durch diese Read-only-Rolle ausgeführt

## Integrierte Skills

Gelesen und in den Arbeitsablauf übernommen:

- `adx-project-indexing` (bestehender projektspezifischer Workshop-Skill)
- `azure-kusto` (Microsoft, KQL/MCP/CLI)
- `shadow-azure-devops-cli` (SHADOW Mutation Gate)
- `azure-validate` und `azure-deploy` (nur deren Plan-/Validierungsvertrag geprüft)

Der Root-`.azure/deployment-plan.md` gehört zu einem anderen Cosmos-/Search-Vorhaben und wurde **nicht** verändert. Ebenso blieb die bereits fremd veränderte `config/shadow1_capabilities_mcp_skills_registry.json` unverändert.

## Neu im Schreib-Worktree

- Vollständiges getestetes ADX-Paket aus `Shadow1` übernommen:
  - Bicep + Parameter
  - JSON-Schemavertrag
  - Management- und Read-only-KQL
  - Exporter + Live-Requirements
  - acht Tests
  - Live-/Deployment-Bericht vom 2026-12-26
- `.agents/skills/adx-project-indexing/SKILL.md` angelegt.
  - `.agents/skills.json` enthält bereits den Root `.agents/skills`; keine Manifeständerung nötig.
  - Der Skill enthält Target Resolution, Read-only-/Authorized-Actor-Gates, Mutation Gate, Deployment-/Ingestion-Reihenfolge und Readback-Vertrag.
- `.agents/mcp_config.json` angelegt:
  - `azureMcpServer`
  - `npx -y @azure/mcp@latest server start`
  - keine Credentials, Tokens, Keys oder Secrets.
- `.vscode/mcp.json` enthielt bereits dieselbe Azure-MCP-Definition und blieb unverändert.

## Aktuelle Agentenfreigabe

`agents_list()` für `shadow-db-kusto`: `agents=[]`, `allowAny=false`. Es wurde keine Unterdelegation gestartet. Andere Agenten können den neuen Projektskill über ihren eigenen Skill-Loader lesen; ihre eigenen Rollen- und Toolfreigaben bleiben maßgeblich. Eine Gateway-/ACL- oder Credential-Änderung wurde nicht vorgenommen.

Die aktuelle Session löst den Namen `adx-project-indexing` weiterhin zuerst zum privaten Workshop-Skill auf. Der neue projektweite Skill liegt zusätzlich unter `.agents/skills/adx-project-indexing/SKILL.md`; eine etwaige Indexaktualisierung anderer Agenten erfolgt über deren normalen Skill-Loader, nicht durch einen Gateway-Eingriff dieser Rolle.

## Validierung im Schreib-Worktree

- JSON: `.agents/mcp_config.json`, `.agents/skills.json`, Bicep-Parameter und ADX-Schemavertrag erfolgreich geparst.
- Skill-Vertrag: Frontmatter, MCP-Verweis sowie Read-only-/Authorized-Actor-Gates geprüft.
- Tests: **8 passed in 7.80s**, Exit-Code 0.
- Bicep: **bestanden**, `az bicep build --stdout`, Exit-Code 0; kein Deployment.

## Live-Grenze und nächster autorisierte Schritt

Es wurden keine Azure-Ressourcen erzeugt, keine Schema-Managementbefehle ausgeführt, keine Rollen zugewiesen und keine Daten ingestiert. Der letzte Live-Befund vom 2026-12-26 (`clusters=[]`) muss vor einem Deployment erneut geprüft werden.

Ein autorisierte Deployment-Agent benötigt weiterhin die SKU-/Kostenentscheidung des Owners und einen disjunkten Coordinator-Claim. Danach folgt er exakt dem Abschnitt „Authorized execution sequence“ im neuen Projektskill. `QUEUED` gilt erst nach exaktem RunId-Readback über alle sechs Tabellen als `VERIFIED`.

E2=0, E3=0, full_loop_accepted=false.
