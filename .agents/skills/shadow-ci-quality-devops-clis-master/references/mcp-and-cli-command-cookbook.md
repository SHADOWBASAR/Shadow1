# SHADOW CLI & Cloud-MCP Command Cookbook (Verified 2026-12-27)

Companion reference for `shadow-ci-quality-devops-clis-master`. Read via `skills_read(name="shadow-ci-quality-devops-clis-master", relativePath="references/mcp-and-cli-command-cookbook.md")`.

## 1. CodeRabbit CLI (`C:\Users\User\AppData\Local\Programs\coderabbit\coderabbit.exe`)
```powershell
# Check auth & paid plan seat
coderabbit auth status
coderabbit usage
coderabbit doctor

# Structured agent reviews (ALWAYS run `sonar analyze secrets` first!)
coderabbit review --agent --uncommitted
coderabbit review --agent --committed --base main
coderabbit review --agent --dir rust_controller

# Hosted Verify runtime sandbox tests (Paid Plan)
coderabbit verify

# Inspect GitHub PR reviews & config
coderabbit pullrequest 3
coderabbit config --help
```

## 2. SonarQube CLI (`C:\Users\User\AppData\Local\sonarqube-cli\bin\sonar.exe`, v1.13.1)
```powershell
# Zero-Docker local secrets & file analysis
sonar analyze secrets <file1> <file2>
sonar analyze --file <file>
sonar analyze dependency-risks
sonar analyze agentic

# Quality Gate with worst-offender breakdown in 1 call
sonar quality-gate status -p SHADOWBASAR_Shadow1 --branch main --format json
sonar quality-gate status -p SHADOWBASAR_Shadow1 --pull-request <id> --format json

# List open issues & trigger cloud remediation
sonar list issues -p SHADOWBASAR_Shadow1 --branch main
sonar remediate --help
```

## 3. GitHub CLI (`gh` — authenticated as `SHADOWBASAR`)
```powershell
gh auth status
gh pr list --repo SHADOWBASAR/Shadow1 --state open
gh pr checks <pr_number> --repo SHADOWBASAR/Shadow1
gh run list --repo SHADOWBASAR/Shadow1 --limit 10
gh run view <run_id> --repo SHADOWBASAR/Shadow1 --log-failed
```

## 4. Azure DevOps CLI (`az devops` 1.0.12 — DPAPI logged into `basarers/shadow`)
```powershell
# All commands work directly without env vars (use --detect false inside GitHub checkouts)
az devops project list --detect false -o table
az pipelines list --detect false -o table
az pipelines runs list --top 10 --detect false -o table
az pipelines agent list --pool-id 1 --detect false -o table
az repos ref list --repository shadow --detect false -o table

# Run Pipeline #1 (SHADOWBASAR.Shadow1) on VM2 self-hosted Linux agent (Pool Default)
az pipelines run --id 1 --branch main --parameters agentPool=Default --detect false

# Native Entra-ID Bearer REST fallback (zero PAT)
az rest --method get --resource 499b84ac-1321-427f-aa17-267ca6975798 --url "https://dev.azure.com/basarers/shadow/_apis/pipelines?api-version=7.1"
```

## 5. Azure CLI (`az` 2.94.1), `azd` (1.41.0) & DevTest Labs
```powershell
# Preflight DevTest Lab Bicep template (read-only)
az bicep build --file bicep/modules/devtest-lab-sandbox.bicep --stdout | Out-Null
az deployment group what-if --resource-group <rg> --template-file bicep/modules/devtest-lab-sandbox.bicep

# Inspect existing DevTest Lab VMs (after owner-approved provisioning)
az lab vm list --resource-group <rg> --lab-name shadow-devtest-lab -o table

# Multi-tenant awareness (ALWAYS verify active tenant before Azure writes!)
# - basarers Azure DevOps: tenant 7ecf9248-0066-453c-ba60-ddb3b5c1f67b (basar.ersin2@web.de, sub 61167f2b-...)
# - VM1 shad2333:          tenant 5cd29503-39bf-4549-bef4-eef6846a4dbb (ersin@ersinb2antifalsebounty.onmicrosoft.com, sub 40b755f7-...)
az account show --query "{user:user.name,sub:id,tenant:tenantId}" -o table
```

## 6. OpenClaw MCP Quick Reference (`13` Active Servers: `12` Authorized + `1` Pending)
- **Active & Permanently Authenticated (`12/13`, `openclaw mcp doctor` = `ok`):**
  - `coderabbit` (`https://mcp.coderabbit.ai/` — full Paid Plan `SHADOWBASAR` `region: us` suite, OAuth active!)
  - `github-mcp` (`github-mcp-server-2.3.0.exe` via `gh` keyring, `30` tools, `get_me = SHADOWBASAR`) + `tools.github`
  - `azure-devops` (`44` tools, `basarers`, tenant-pinned `7ecf9248-...`)
  - `azure-mcp-ro` & `azure-mcp-build` (`71` tools)
  - `sui-shadow-audit-local` (`20` tools, `SHADOW_MCP_ALLOW_MUTATIONS=0`)
  - `sonarqube` (`19` tools via `sonar.exe run mcp`, plus `sonar` CLI v1.13.1/1.15.0)
  - `shadow1-devops-status` (`4` tools: GitHub/GitLab/Sonar/CodeRabbit/ADO `basarers`)
  - `shadow1-development-search` (`4` tools: Elastic/Foundry IQ/Cosmos/Code)
  - `neo4j-openclaw-ro` (`2` read-only Cypher tools `:17687`)
  - `context7` (`2` docs tools)
  - `gitlab` (official plugin MCP, OAuth active)
- **Only Pending OAuth Tab (`1/13`):**
  - `grafana-cloud` (`https://mcp.grafana.com/mcp` — click *Authorize* in browser or run `openclaw mcp login grafana-cloud`)
