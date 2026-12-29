---
name: shadow-azure-ops-devtest-devops-master
description: Comprehensive operational manual for Dual-Azure VMs (VM1 172.191.172.47, VM2 20.121.136.17), Jetson Orin (192.168.178.36), LAN-PC (192.168.178.61), Azure MCP (71 tools), Azure DevTest Labs sandboxes (Bicep + auto-shutdown + VM cap), Azure DevOps, GitHub/GitLab/SonarQube CI gates, Direct OTLP ShadowAcceptance_CL, Kusto ADX, and Grafana Cloud Free (60s).
---

# SHADOW Azure Operator, DevTest Labs, DevOps & Observability Master Skill

Use this skill for ALL **Azure resource operations, Azure DevTest Labs disposable sandboxes, Dual-Azure VM deployments/debugging, Jetson/LAN-PC ops, multi-platform CI/CD (GitHub/GitLab/SonarQube/Azure DevOps), Kusto ADX, Direct OTLP, and Grafana Cloud** tasks.

## 1. Active 4-Node Infrastructure & Forbidden Historical Targets (2026-12-27)
| Node | SSH / Endpoint | Azure Metadata / Hardware | Active Role & Key Services |
| :--- | :--- | :--- | :--- |
| **VM1 Primary** | `ssh -n vm1` (`azureuser@172.191.172.47`) | Azure VM `vm2`, RG `shad2333`, Sub `40b755f7-9d78-42f0-aff7-fd39635569ae` | `azure_primary_multirole`: `shadow-rust-controller`, `shadow-prometheus-exporter` (`:9101`), `shadow-leontief-ucb-loop`, `shadow-movy-orchestrator` (`6× movy sui fuzz`), `shadow-formal-worker`, `shadow-static-decompile-loop`, PARALLAX `:9002/:9006` |
| **VM2 Secondary** | `ssh -n vm2` (`azureuser@20.121.136.17`, key `shadowvm2_key.pem`) | `shadowvm2`, 8 vCPU / 64 GiB Ubuntu 24.04 | `azure_heavy_verifier` (`MOVY_FUZZ_PROCS=0`): Triple-SMT (`Z3+cvc5+Bitwuzla`), `sui-prover/Boogie`, `Revela`, `Skry`, `MoveScanner`, `Knowdit`, LadybugDB CPG (`927k+` nodes), PARALLAX `:9002` (CP 341905794) + `:9006` (CP 341905796), `shadow-ptb-verifier.timer`, `shadow-cross-node-bridge` |
| **Jetson Orin Nano** | `ssh -n jetson` (`or@192.168.178.36`) | AArch64 Ampere `sm_87`, CUDA `13.2.86`, `libcusparse-13-2`, **7.31 GiB** unified RAM (cap `<= 5120 MiB`) | `systemctl --user shadow-jetson-leontief.timer` (FP64 Sparse-Leontief worker) |
| **LAN-PC** | `ff@192.168.178.61` (Tailscale `100.94.163.112`) | Windows Host + Docker Desktop | OpenClaw Gateway (`127.0.0.1:18789`), Docker Neo4j L3 (`127.0.0.1:17687`), Cognee (`127.0.0.1:18011`), Antigravity |

- **FORBIDDEN / DEALLOCATED (NEVER target or deploy to):** `192.168.178.41` (old LAN-PC), `20.91.202.61`, `48.217.232.252`, `20.83.33.78`, `40.90.237.97`, `20.55.83.42`, GCP `shadow-511912`.
- **Canonical VM Memory Path:** Always keep live DBs/graphs under **`/srv/shadow/prod/data/memory/`** (prevent split with `/opt/shadow/current/data/memory/`).
- **PowerShell SSH Quoting Trap:** Always pass `ssh -n` and single-token arguments (`--since=2026-12-27T00:00:00Z`, no embedded double quotes that PowerShell strips).

## 2. Azure MCP (`azure-mcp-ro` / `azure-mcp-build`, 71 Tools) & Azure CLI Workflow
- **Read-First Discipline:** Always inspect state with **`azure-mcp-ro`** first (`subscription_list`, `group_list`, `group_resource_list`, `compute`, `monitor`, `kusto`, `cosmos`, `foundry`, `keyvault`, `quota`, `pricing`, `bicepschema`). Use **`azure-mcp-build`** or `az` write commands ONLY with an explicit owner gate and after `what-if` preflight.
- **Active Azure Identity:** `ersin@ersinb2antifalsebounty.onmicrosoft.com` (default account `0783ba1b...` in `az account list`). Never leak tokens, keys, or connection strings.
- **Complement with Installed Azure Skills via `skills_search`:** `azure-compute`, `azure-diagnostics`, `azure-validate`, `azure-kusto`, `azure-quotas`, `azure-resource-lookup`, `azure-compliance`, `microsoft-foundry`, `azure-storage`.

## 3. Azure DevTest Labs — Disposable E2E Sandbox Lifecycle (Rule 40)
Use DevTest Labs to compile/test risky Rust/Movy/Ladybug/Bicep changes in isolation **before** touching production VM1 or VM2!
- **Canonical Template:** [`bicep/modules/devtest-lab-sandbox.bicep`](../../../bicep/modules/devtest-lab-sandbox.bicep)
  - Region: `swedencentral`, Lab: `shadow-devtest-lab`, Premium storage.
  - **Mandatory Cost & Safety Guards (NEVER relax):**
    - `labVmsShutdown`: `status: 'Enabled'`, daily `2100 UTC` auto-shutdown.
    - `MaxVmsAllowedPerLab`: hard cap = `2` VMs.
- **Mandatory Preflight (Read-Only, Run Before Any Owner-Approved Create):**
  ```powershell
  az bicep build --file bicep/modules/devtest-lab-sandbox.bicep --stdout | Out-Null
  az deployment group what-if --resource-group shad2333 --template-file bicep/modules/devtest-lab-sandbox.bicep
  ```
- **Lifecycle Operations (ONLY after explicit Owner approval):**
  ```powershell
  # Provision lab (once)
  az deployment group create --resource-group shad2333 --template-file bicep/modules/devtest-lab-sandbox.bicep
  # Inspect lab VMs & shutdown schedule
  az lab vm list --resource-group shad2333 --lab-name shadow-devtest-lab --output table
  # Tear down disposable sandbox immediately after E2E verification
  az lab vm delete --resource-group shad2333 --lab-name shadow-devtest-lab --name <sandbox-vm>
  ```

## 4. Multi-Platform DevOps, CI/CD & Quality Gates
Always check CI/quality status across ALL active platforms without weakening any gate:
1. **Cross-Platform CI Snapshot:** Call `shadow1-devops-status` MCP (`shadow1_ci_overview`, `shadow1_build_status`, `shadow1_git_context`, `shadow1_model_router_ci`). Always cite exact Branch, Commit SHA, and Run ID.
2. **SonarQube (`sonarqube` MCP `19` tools + `sonar` CLI `1.13.1`):**
   - Quality gate & issues: `get_project_quality_gate_status`, `search_sonar_issues_in_projects`, `search_security_hotspots`, `search_dependency_risks`.
   - Local secrets guard before EVERY commit: `sonar analyze secrets` (0 findings required).
3. **GitHub (`tools.github` + `github-remote` MCP + `gh` CLI `SHADOWBASAR`):**
   - Inspect PRs, Actions workflows, job logs. Note: self-hosted `sonar` runner `[self-hosted, linux, azure-shadow]` must be online before expecting self-hosted jobs to start.
4. **GitLab (`gitlab` Official OpenClaw Plugin-MCP — OAuth Active + `glab` CLI `SHADOWBASAR`):**
   - Check MRs, pipelines, issues. Note: if shared-runner minutes show `ci_quota_exceeded`, report honestly — never mask or fake CI green.
5. **CodeRabbit (`coderabbit` CLI + optional `coderabbit` Remote MCP):**
   - Local check when available; note that free trial under `SHADOWBASAR` expired — report unavailable honestly if rate/plan-limited.
6. **Azure DevOps (`https://dev.azure.com/basarers/shadow` — LIVE 2026-12-27):**
   - **MCP:** `azure-devops` (`@azure-devops/mcp v2.11.1`, **`44` tools**, `--authentication azcli` via active `az login` `basar.ersin2@web.de`, domains: `core`, `repositories`, `pipelines`, `work`, `work-items`, `wiki`, `test-plans`, `search`, `advanced-security`).
   - **CLI:** `az devops` extension configured with defaults `organization=https://dev.azure.com/basarers project=shadow` (`az pipelines list`, `az pipelines runs list`, `az repos list`, `az boards work-item ...`).
   - **Pipeline #1 (`SHADOWBASAR.Shadow1`):** Linked directly via GitHub service connection to `SHADOWBASAR/Shadow1` (`azure-pipelines.yml`). Note: New Azure DevOps orgs start with `0` Microsoft-hosted free parallel jobs (`runnerUnavailable: true` on `Azure Pipelines` pool) until either free parallelism is granted (`https://aka.ms/azpipelines-parallelism-request`) or a self-hosted Linux agent pool is passed via `agentPool`.
   - Legacy orgs `shadowbug`/`shadowfuck` are decommissioned (`HTTP 403`) — NEVER target them.

## 5. Direct OTLP GA, Kusto ADX & Grafana Cloud Free (`>= 60s` Guard)
- **Direct OTLP -> `ShadowAcceptance_CL`:**
  - Infra: `bicep/telemetry.bicep` (`ShadowAcceptance_CL`, `shadow-telemetry-dce`).
  - Exporter: `scripts/monitoring/shadow_otlp_acceptance_exporter.py` + `scripts/monitoring/systemd/shadow-otlp-acceptance.{service,timer}` (atomic receipt `/srv/shadow/prod/ipc/otlp_acceptance_last.json`; strict separation of `HeartbeatAge`, `DataAge`, `ApplyLag`, with `null` offline — NEVER `0`).
  - Secrets strictly via `/srv/shadow/prod/shadow-env` (`chmod 600`), template in `config/shadow_telemetry_env.example`.
- **Kusto / ADX Project Index:** `bicep/adx_project_index.bicep`, `scripts/indexing/index_shadow_to_adx.py`, `config/kusto/adx_project_index_readonly.kql` — query via `azure-mcp-ro` (`kusto`).
- **Grafana Cloud Free (`grafana-cloud` MCP + `config/grafana_cloud_free_scrape.yaml`):**
  - Hard guard: `scrape_interval >= 60s`, scraping active VM1 (`57.162.26.130:9101`) & VM2 (`135.222.208.253:9101`). Placeholders only (`${GRAFANA_CLOUD_PROM_URL}`, `${GRAFANA_CLOUD_USER}`, `${GRAFANA_CLOUD_API_KEY}`).

## 6. Safe VM Deployment & Canary Rollback Checklist (Single-Writer)
1. Confirm exclusive VM/deploy claim and clean Git revision (`git rev-parse HEAD`).
2. Run local regression tests + `python scripts/release/gitops_guard.py check-protection` + `sonar analyze secrets`.
3. Stage release under `/srv/shadow/staging/<pkg_id>_<sha>/` (`PREPARE_OK`), record SHA-256 of existing & new binaries, backup `/opt/shadow/current` symlink target.
4. Cut over atomically (`CUTOVER_OK`), restart ONLY affected systemd units, verify PID/binary SHA-256 match, active listeners (`:9002/:9006/:9101`), `journalctl` errors = 0, and real Writer->Reader->Effect receipt.
5. On ANY failure: restore previous symlink target immediately and report exact exit code & logs.
