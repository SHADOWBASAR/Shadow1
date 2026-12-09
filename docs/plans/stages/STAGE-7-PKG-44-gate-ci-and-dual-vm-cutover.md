# Stufe 7 (`PKG-44`) — Sauberer Gate-Commit, 5-Stage CI/SonarQube/CodeRabbit-Abnahme & Manifest-Gebundener Dual-VM-Rollout

- **Hauptplan-Anker:** [shadow1_full_architecture_master_plan.md (`§30.2`, `§31.1–31.2`, `L1411–L1468`)](../../../shadow1_full_architecture_master_plan.md#L1411-L1468)
- **Umgebungs-Kette:** `DEVELOPMENT` (`Shadow1`) $\to$ `GATE_AND_CI` (`Shadow1-PKG28C-Uebergabe`) $\to$ `STAGING_AZURE` (`/mnt/shadow-stage`) $\to$ `PRODUCTION_AZURE` (`40.90.237.97:/opt/shadow/current`) & `PRODUCTION_GCP` (`shadow-control:/mnt/disks/shadow-data/Shadow1_release`)
- **Zuständig:** `@azure-deploy-sync` (`Neon High`) $\to$ `@coordinator` (`Carbon`) + `OpenClaw :18790` (`gpt-6.2-astra --thinking ultra`) + `egm-codebase-details`

## 1. Strenge 4-Schritt-Release-Folge (`0` Raw-Tarball-SCP!)
1. **Gate-Worktree & Lokale Vollprüfung (`GATE_AND_CI`):**
   - Überführung der verifizierten Commits aus `Shadow1` nach `C:/Users/User/Desktop/Shadow1-PKG28C-Uebergabe` (`0` Dirty-Files).
   - `gitops_guard.py check-protection` (`28` Crates + `pub mod monitor;`), `check-doc-integrity` & `check-staged` grün.
2. **Multi-Plattform CI, SonarQube & CodeRabbit (`T3`):**
   - Push auf `feat/movy-01-06-integration` $\to$ **GitHub PR `#2`** grün, **GitLab MR `!2`** alle **5 Stages** (inkl. echtem Rust-Build) grün, **`sonar quality-gate status -p SHADOWBASAR_Shadow1 --pull-request 2` $\to$ `[✓ Passed]` (`A/A`, `0` Bugs/Vulnerabilities)**, **CodeRabbit** `0` offene Security/Reliability-Findings.
3. **Staging, Backup & Canary-Cutover auf beiden Cloud-VMs (`Azure 40.90.237.97` & `GCP shadow-control`):**
   - Transfer ausschließlich via `git bundle` + `gitops_guard.py sync-manifest -> verify-sync`.
   - Sicherung der vorherigen Binaries (`/usr/local/bin/{shadow-rust-controller,movy}`), nativer `--release`-Build (ein Build-Owner pro VM), Neustart nur der betroffenen `shadow-*`-Units (`sui-fork-9002`, `sui-fork-9005`, `shadow-rust-controller`, `shadow-movy-orchestrator`, `shadow-prometheus-exporter`).
4. **Prozessgebundener Readback & Lückenlose Dokumentation:**
   - Nachweis `/proc/<pid>/cwd == aktiver Release-Pfad`, `/proc/<pid>/exe` SHA-256 == neues Release-Binary, `:9101` `shadow_kuzu_read_healthy_targets == 12`, `dual_vm_parity_and_cli_suite.py` `exit_code == 0` mit identischem `snapshot_sha256` auf Azure und GCP.
   - 8-Glieder-Nachweis in `docs/00-AGENT-COMMUNICATION.md`, `docs/progress.json`, `docs/coordination.json` sowie Sync nach Cosmos DB (`shadow-memory-cosmos`) & Foundry IQ (`shadow-memory-search`).
