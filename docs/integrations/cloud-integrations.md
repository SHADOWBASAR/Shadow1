# SHADOW cloud integrations

The GitHub workflows keep external credentials in Actions secrets and do not run
on pull requests. Missing service configuration is reported as a workflow notice;
it does not silently pretend that an external service ran.

## GitHub Actions settings

In **Settings → Secrets and variables → Actions**, add the following **secrets**:

| Secret | Purpose |
|---|---|
| `SONAR_TOKEN` | SonarCloud analysis token with analysis-only permission |
| `ADO_PAT` | Azure DevOps pipeline trigger; grant only Build Read & execute |
| `GITLAB_PIPELINE_TRIGGER_TOKEN` | Project-specific GitLab pipeline trigger token |
| `SLACK_WEBHOOK_URL` | Slack incoming webhook URL |
| `ELASTICSEARCH_WRITE_API_KEY` | Elastic API key for index creation and document indexing |

Add these **variables**:

| Variable | Value |
|---|---|
| `ELASTICSEARCH_URL` | HTTPS URL of the Elastic Cloud Elasticsearch deployment |
| `ELASTICSEARCH_INDEX` | `shadow1-code` |
| `ADO_ORG_URL` | `https://dev.azure.com/shadowfuck` |
| `ADO_PROJECT` | `shadow` |
| `ADO_PIPELINE_ID` | Numeric ID of the existing Azure pipeline using `azure-pipelines.yml` |
| `GITLAB_API_URL` | `https://gitlab.com/api/v4` |
| `GITLAB_PROJECT_ID` | Numeric ID of the GitLab project containing `.gitlab-ci.yml` |

Create a separate **read-only** Elastic API key for local MCP clients. Give it only
the `read` privilege for `shadow1-code`; do not reuse the writer key. The writer
key needs `create_index`, `view_index_metadata`, `read`, and `write` on that index. Set these
environment variables in the local process manager or OS secret store:

```text
ELASTICSEARCH_URL
ELASTICSEARCH_INDEX=shadow1-code
ELASTICSEARCH_READ_API_KEY
```

The index workflow publishes files from `config/index_allowlist.json`, including
source, documentation, and the explicitly selected Movy framework checkout. It
honors that manifest's exclusions, skips oversized or sensitive-name files,
checks the manifest digest before upload, and redacts common credential formats.
The existing allowlist exclusions (including `external_frameworks/belobog`,
`external_frameworks/deepbookv3`, and
`external_frameworks/sui-lending-protocol`) remain in force. No runtime is
executed by the indexer.

## Local OpenClaw / Antigravity MCP

Run the read-only server from the repository root with the project's Python
environment:

```text
python -m scripts.indexing.elastic_mcp_server
```

Register it as a **workspace-local stdio MCP server** in each client that should
search this index. The process must inherit the three Elastic environment
variables above. Keep the read API key in the local secret store; never commit it
to `.vscode/mcp.json`, OpenClaw configuration, or this repository. Install the
MCP Python SDK in that local environment if it is not already present.

The MCP exposes `search_shadow_project(query, top_k)`. It performs a bounded,
read-only Elasticsearch search over paths, indexed source text, and Python/Rust
symbol metadata. It does not expose arbitrary Elasticsearch queries or writes.

## What this wiring does not provision

These workflows trigger configured services; they do not create an Azure DevOps
organization/project/pipeline, GitLab project, SonarCloud project, Slack app or
webhook, Elastic deployment/API keys, or VM agents. Azure DevOps and GitLab must
already have the repository/pipeline connection and their pipeline IDs must be
set in Actions variables. The Elastic endpoint must be reachable from GitHub
Actions runners and local MCP clients. Azure/GCP VM telemetry still requires
separate agent deployment and cloud-side permissions; no VM or production
resource is modified by these workflows.
