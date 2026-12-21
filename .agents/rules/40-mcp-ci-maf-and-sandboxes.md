---
trigger: model_decision
description: Regeln für gehärtete MCP-Server, 5-Haupt-JSON-Auto-Sync in GitHub Actions, SonarQube 2026, Microsoft Agent Framework 1.26+ und Azure DevTest Labs.
---

# Gehärtete MCP-Server, CI Auto-Sync, MAF `1.26+` & Sandboxes (`40`)

## 1. OWASP-2026-MCP-Härtung
- **Version-Pinning & Least-Privilege:** Jeder MCP-Server wird auf eine feste Version gepinnt; niemals Klartext-Tokens in `.agents/mcp_config.json`, `.vscode/mcp.json` oder Registries ablegen.
- **GitHub MCP (`v2.4.1`):** Standardmäßig `/readonly` + `X-MCP-Tools`-Header auf `3–10` benötigte Tools einschränken.
- **Azure MCP (`v3`, `@azure/mcp`):** Standardmäßig `--read-only` + strikter Namespace-Filter (nur benötigte Services freischalten).
- **Azure DevOps Remote MCP:** Ausschließlich mit granularen OAuth-Scopes (niemals breites `Ado.Mcp.Tools`).
- **Qualitäts- & Code-MCPs:** `Serena LSP` + `Context7` + `SonarQube MCP` (`Sonar way for agentic AI`) für gezielte Symbol-/Doku-/Gate-Prüfungen nutzen.
- **Community-MCPs:** Nur isoliert/containerisiert mit minimalen Rechten betreiben.

## 2. Schleifenfreier Auto-Sync der 5 Haupt-JSONs
Die 5 kanonischen Steuerungs-JSONs:
1. `docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`
2. `docs/memory/COMPONENT_AND_PIPELINE_LEDGER.json`
3. `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json`
4. `docs/coordination.json`
5. `docs/progress.json`

- **Lokale Vorprüfung:** `lefthook` + `check-jsonschema` (Draft `2020-12`) + `python scripts/release/gitops_guard.py check-protection` vor Commit/Push.
- **GitHub Actions Auto-Sync-Regeln:**
  - Commit-Auth ausschließlich über `GITHUB_TOKEN` (kein PAT, um rekursive Workflow-Trigger zu unterbinden).
  - Commit-Nachricht trägt `[skip ci]` + expliziten **Actor-Guard** (`github.actor != 'github-actions[bot]'`).
  - Alle Third-Party-Actions strikt auf **gepinnte 40-char Commit-SHAs** festlegen (keine mutablen `@v4`/`@v5`-Tags).
  - Kein Bypass von SonarQube- oder CodeRabbit-Qualitäts-Gates (`Sonar way for agentic AI`, `.coderabbit.yaml`).

## 3. Microsoft Agent Framework (MAF `1.26+`) & Azure DevTest Labs
- **MAF Python `1.26+`:**
  - Persistente Workflow-Checkpoints über `CosmosCheckpointStore` (mit dem Anti-Hang-Singleton-`CosmosClient` aus Regel `20`) und **OTel-GenAI-Spans** instrumentieren.
  - **Deprecations-Sperre:** Niemals den am `31.12.2026` auslaufenden `MemoryContextProvider` in neuem oder überarbeitetem Code verwenden.
- **Isolierte Test-VMs (Azure DevTest Labs):**
  - Disposable E2E-/Integrationstests laufen in Azure DevTest Labs statt auf Produktions-VMs (`shadow-azure-primary` / `gcp-spot-recovery`).
  - Jede DevTest-Lab-VM erzwingt eine aktive **Auto-Shutdown-Policy** (Kosten- und Leak-Schutz).
