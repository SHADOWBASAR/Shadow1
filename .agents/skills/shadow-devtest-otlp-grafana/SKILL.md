---
name: shadow-devtest-otlp-grafana
description: Safe Azure DevTest Labs (Auto-Shutdown), Direct OTLP ShadowAcceptance_CL ingestion, and Grafana Cloud Free (60s) operations using hardened MCP tools with zero plaintext secrets.
---

# SHADOW DevTest Labs, Direct OTLP & Grafana Cloud Free

## 1. Security & Auth Rules (Rule 20 / 40)
- **Zero plaintext secrets:** Never store API keys, tokens, passwords, or connection strings in chat, repo files, skills, or MCP configs.
- Use environment variables from `/srv/shadow/prod/shadow-env` (`chmod 600`), documented in [`config/shadow_telemetry_env.example`](../../../config/shadow_telemetry_env.example).
- For Azure resources, use the installed **`azureMcpServer`** (Entra ID auth, `--read-only` default, namespace-scoped calls: `monitor`, `grafana`, `applicationinsights`, `keyvault`, `bicepschema`).
- For Grafana Cloud hosted MCP, use the official Antigravity Marketplace plugin (`antigravity-plugins-partners/plugin/grafana-cloud-mcp`).

## 2. Azure DevTest Labs (Disposable E2E Sandbox)
- Template: [`bicep/modules/devtest-lab-sandbox.bicep`](../../../bicep/modules/devtest-lab-sandbox.bicep)
  - Enforces `labVmsShutdown` (`status: 'Enabled'`, UTC daily recurrence default `2100`) and `MaxVmsAllowedPerLab = 2`.
- Validate before any owner-approved provisioning:
  ```powershell
  az bicep build --file bicep/modules/devtest-lab-sandbox.bicep --stdout | Out-Null
  az deployment group what-if --resource-group shadow2222 --template-file bicep/modules/devtest-lab-sandbox.bicep
  ```
- Provision only after explicit owner approval (`az deployment group create ...`).

## 3. Direct OTLP (GA) -> `ShadowAcceptance_CL`
- Bicep table + DCE: [`bicep/telemetry.bicep`](../../../bicep/telemetry.bicep) (`ShadowAcceptance_CL`, `shadow-telemetry-dce`).
- Exporter: [`scripts/monitoring/shadow_otlp_acceptance_exporter.py`](../../../scripts/monitoring/shadow_otlp_acceptance_exporter.py)
  - Strict separation: `HeartbeatAge`, `DataAge`, `ApplyLag` (`null` offline, never `0`).
  - Azure Monitor Pipeline OTLP preview is restricted to non-prod (`direct_otlp_ga` in `prod`).
- Systemd 60s timer templates: `scripts/monitoring/systemd/shadow-otlp-acceptance.{service,timer}`
  - Writes atomic receipt `/srv/shadow/prod/ipc/otlp_acceptance_last.json`; exports live automatically once `SHADOW_OTLP_ENDPOINT` is set in `/srv/shadow/prod/shadow-env`.

## 4. Grafana Cloud Free (`>= 60s` Scrape Guard)
- Scrape config: [`config/grafana_cloud_free_scrape.yaml`](../../../config/grafana_cloud_free_scrape.yaml)
  - Enforces `scrape_interval: 60s` targeting active VM1 (`172.191.172.47:9101`) & VM2 (`20.121.136.17:9101`) *(replaced historical `20.91.202.61` / `48.217.232.252`)*.
  - Uses `${GRAFANA_CLOUD_PROM_URL}`, `${GRAFANA_CLOUD_USER}`, `${GRAFANA_CLOUD_API_KEY}` placeholders only.
  - For full Dual-Azure, DevTest Labs & multi-CI procedures, also read `shadow-azure-ops-devtest-devops-master`.
