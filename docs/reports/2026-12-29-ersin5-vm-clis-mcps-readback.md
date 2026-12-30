# Ersin5 VM CLI & MCP Readback (Track 1) — 2026-12-29

- **Scope:** Track 1 der Spec `ersin5_vm_clis_mcps_logging_spec.md` — CLIs & MCP-Readiness auf VM1 `20.7.147.218` und VM2 `20.84.49.17` (beide `azureuser`, SSH via `vm2_key.pem` / `shadowvm2_key.pem`).
- **Provenienz:** Worktree `feat/openclaw-sync` @ `56d5a0b3` (+ uncommittete PKG162-Änderungen). Install-Quellen: sonar → offizielles SonarSource-Install-Script (`raw.githubusercontent.com/SonarSource/sonarqube-cli/.../user-scripts/install.sh`, Binaries von `binaries.sonarsource.com`), coderabbit → `https://cli.coderabbit.ai/install.sh`, gh/glab/az → Ubuntu noble Universe bzw. Microsoft-Repo (`aka.ms/InstallAzureCLIDeb`).
- **Guardrails eingehalten:** `/srv/shadow/staging` nicht angefasst, keine Cargo-Builds verändert, 0 Secrets geloggt, F-27/F-28 unverändert, 0 Mainnet-TX.

## 1. Binary-Status (identisch auf VM1 & VM2)

| CLI | Version | Pfad | SHA256 | Exit |
|---|---|---|---|---|
| sonar | 1.15.0 | `/usr/local/bin/sonar` → `~/.local/share/sonarqube-cli/bin/sonar` | `7cebae73d428e0cb6d6370e49d6cfb3be4a38c41fb8d1c5ddb3da1ccf3b3c08a` | `sonar --version` = 0 |
| coderabbit | 1.20261221.1 | `/usr/local/bin/coderabbit` → `~/.local/bin/coderabbit` | `596b9915039e5c9cd3cece00fec6350988a5dbdc9e841fa3ad62a3b571a6aff1` | `coderabbit --version` = 0 |
| gh | 2.45.0 (Ubuntu noble 2.45.0-1ubuntu0.3) | `/usr/bin/gh` | `2fd925d68889746976958342fb749bf102bc7dc8bcba3abfa533a80ad7791673` | 0 |
| glab | 1.36.0 | `/usr/bin/glab` | `da4d26362b602f296eecbef7aae8c64dd70691720f0be0bee5248e4a43393e09` | 0 |
| az | 2.94.1 | `/usr/bin/az` | `732d82c05ee1b264d3f30221fd51bb234cb7a95d863c0b69526b0c95b60df021` | 0 |
| azure-devops ext | 1.0.12 | az extension | — | `az extension list` = azure-devops |
| bicep | 0.50.24 (5c5b830cbb) | `~/.azure/bin/bicep` | — | `az bicep version` = 0 |

Hinweis: `gh` wurde aus Ubuntu Universe installiert (2.45.0); GitHub-apt-Repo (`github-cli.list`) ist ebenfalls eingebunden. Alte Referenz-VMs hatten gh 2.108.0 — kein Funktionsblocker, aber Versionsabweichung.

**DevOps-Defaults (beide VMs):** `az devops configure --list` → `organization = https://dev.azure.com/basarers`, `project = shadow` ✓.

## 2. Sonar — Config & Auth (Ehrlichkeit)

- `.sonar-config.json` (Worktree): `region: "us"`, `organization: shadowbasar`, `projectKey: SHADOWBASAR_Shadow1` ✓.
- `sonar-project.properties` (Worktree): `sonar.host.url=https://sonarqube.us` ✓.
- **Auth-Status VM1 & VM2:** `sonar auth status` → `❌ Not authenticated` (`sonar auth login` erforderlich). `sonar system status`: Token Not Set; MCP (`sonar run mcp`) kann ohne Auth nicht starten.
- **Abweichung von der Spec-Erwartung:** `echo clean | sonar analyze secrets --stdin` liefert auf v1.15.0 **exit 1 „Not authenticated"** — kein Offline-Scan ohne Login. (Der Windows-Hub v1.13.1 ist eingelogged, deshalb funktioniert es dort.) Kein Bypass, kein Token-Kopiert — interaktives `sonar auth login` (Browser/Device-Flow) bleibt Owner-überlassen.
- **SonarQube-Cloud-Logins/Scans laufen weiterhin zentral** (Windows Hub + GitHub Actions `ubuntu-latest`) gegen `https://sonarqube.us`.

## 3. CodeRabbit — Config & Auth

- `.coderabbit.yaml` (Worktree): schema v2, `language de-DE`, profile assertive, auto_review base_branches main/feat.* ✓.
- **Auth-Status VM1 & VM2:** `coderabbit auth status` → User info leer / nicht eingeloggt; `coderabbit auth login` (Login-URL) VM-lokal ausstehend. Kein Bypass. Zentrale Capacity (Hub-CLI, OpenClaw Remote MCP `169` Tools OAuth aktiv, Hosted Verify `97b87cf5-6b2d-4fbb-bb5e-a5ec9d32b563`) bleibt unverändert aktiv.

## 4. GitHub/GitLab/Azure Auth auf den VMs

- `gh auth status`: nicht eingeloggt (beide VMs) — `gh auth login` Device-Flow bei Bedarf Owner-Schritt.
- `glab auth status --hostname gitlab.com`: 401 Unauthorized (nicht eingeloggt, Git-SSH-Protokoll konfiguriert).
- `az account show`: `Please run 'az login'` — erwartbar; `az login --identity` ist Track 2 (Managed Identity).

## 5. MCP-Readiness

- **sui-shadow-audit-local (statisch, Worktree @ 56d5a0b3):** `src/sui_audit_workflow/mcp_server.py` vorhanden (FastMCP). **Aktuell 7 `@mcp.tool`-Funktionen** (`check_schemas`, `validate_artifact_json`, `query_defensive_knowledge`, `sophia_memory_status`, `export_bigquery_graph_ddl`, `get_swarm_bootstrap_and_4d_matrix`, `get_live_verified_bounty_and_framework_graph`) — **Abweichung zu „20/24 Tools"** aus Spec/AGENTS. LAN-Neo4j-URI als `pc_neo4j_bolt = bolt://192.168.178.61:17687` (mcp_server.py:1791) verdrahtet; kein `NEO4J_LAN_URI`-Env-Name im Header. Live-Start von Azure-VMs zum LAN-Neo4j nicht möglich (Netzwerk); Status = statisch geprüft.
- **OpenClaw MCPs (Config-/Runtime-Stand 2026-12-29):** konfiguriert: `sonarqube`, `coderabbit`, `github-mcp`, `azure-devops`, `gitlab`, `azure-mcp-ro`, `azure-mcp-build`, `shadow1-development-search`, `context7`, `sui-shadow-audit-local`, `shadow1-devops-status`, `neo4j-openclaw-ro`. **Live blockiert:** `grafana-cloud` + `klaviyo` (OAuth pending), `neo4j-openclaw-ro` (127.0.0.1:17687 connection refused, Docker aus). `openclaw mcp probe` (live) wurde laut Guardrail „NIEMALS Shell openclaw mcp probe" nicht ausgeführt; Status ist konfigurationsbasiert + Runtime-Meldungen.

## 6. Guardrail-/Test-Nachweise

- `/srv/shadow/staging`: kein Zugriff während aller Schritte (nur `apt`, `curl`, `az`, Symlinks unter `/usr/local/bin` und `~/.local`).
- Secrets: keine Tokens/Keys gedruckt oder übertragen; alle Auth-Checks nur Status-Abfragen.
- E1 (gelesen/verifiziert): Versions-/SHA/Exit-Readbacks oben, Spec + Skill gelesen, Doku-Install-Quellen verifiziert.
- E2 (lokal ausgeführte Funktionstests): Installationen + `--version`/`extension list`/`bicep version`/`devops configure --list` auf beiden VMs (rc=0). `sonar analyze secrets --stdin` = rc=1 (Auth-Gate, siehe §2).
- E3 = 0, `full_loop_accepted = false`; keine Remote-Jobs, Releases oder Deployments ausgelöst.

*Erstellt von shadow-worker-ci-release (OpenClaw), 2026-12-29.*
