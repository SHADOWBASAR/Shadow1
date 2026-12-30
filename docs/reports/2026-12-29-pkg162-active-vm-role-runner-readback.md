# PKG162 — Active-VM Role- & Runner-Reconciliation Readback (2026-12-29)

**Task:** `PKG162-ACTIVE-VM-ROLE-RUNNER-RECONCILIATION` — begrenzter Ist-Laufzeit-Readback, kein Feature/Audit-Restart, keine Service-Mutation.
**Beobachtungsfenster (E1, live SSH):** 2026-12-29 02:49:54–02:54:30 UTC · **Agent:** shadow-gcp-operator (Subagent) · **Geschrieben:** 2026-12-29 ~03:00 MEZ
**Vorarbeit wiederverwendet:** `docs/reports/2026-12-29-current-dual-vm-identity-readback.json` (Identität/IP/Key-Verifikation 02:45:26Z — nicht rekopiert).
**Mutationen: keine** (kein enable/disable/start/restart, kein Kill, keine DB-/Graph-/Corpus-/Priors-Änderung, keine Registrierung, keine Tokens, kein ACL/Gateway). **E2=0, E3=0, `full_loop_accepted=false`, 0 Mainnet.**
**Klassifikationskorrektur (Koordinator, 29.12.):** Der aktive VM2-Vertrag ist **0× ALL Movy** — die produktiven Non-Fuzz-Movy-One-Shots (auch transient/CLEAN_EXIT) sind damit **ROLLENVERLETZUNG**; die frühere Lesart der sanktionierten Non-Fuzz-Fleet gehörte zum ALTEN 7d2d77b1-Profil. Nur Berichtskorrektur mit bestehenden PID/Cgroup-Beweisen; kein neuer SSH-Audit, kein Service-/Token-/Registrationsschritt.

## 1. VM2 shadow-movy-orchestrator — Ist-Zustand (E1)

- **Service:** enabled/active seit 2026-12-28 14:22:02Z, NRestarts=5, **MainPID 3839**, Cgroup `system.slice/shadow-movy-orchestrator.service`.
- **ExecStart (Whitelist):** `/srv/shadow/venvs/shadow/bin/python3 -u /opt/shadow/current/scripts/movy_dual_solver_sync_orchestrator.py --daemon`; User=azureuser; WorkingDirectory=/opt/shadow/current; EnvironmentFile=-/srv/shadow/prod/shadow-env; Restart=always/15s.
- **Prozess/Hashes:** exe `/usr/bin/python3.12` SHA `665275d9…c7091a`; Skript SHA `ff2d57e7…ad20559` (**identisch VM1=VM2**); Produktions-Binary `/usr/local/bin/movy` SHA `2591bf1d…d8ece3` (137 MB, 26.12. 11:42), Backup `movy.bak.39103c34` SHA `39103c34…d3659f`.
- **Rollen-Env (Whitelist, keine Secrets):** `SHADOW_NODE_ROLE=azure_heavy_verifier`, `MOVY_FUZZ_PROCS=0`, `SHADOW_MOVY_ENV_BIN=/srv/shadow/prod/data/movy_runs/suilend/output_latest/env.bin`, `SHADOW_MOVY_LOCAL_TARGET=scallop_protocol`.
- **Status-JSON (02:51:46Z):** Non-Fuzz-Fleet pool=8 (Subcommands analysis/build-deploy/fuzz-one/replay-seed/static-analysis/test; 8 aktive Targets inkl. sui_fuzz_one, sui_test, treetracer_concolic_slot1), rotation_slots=9, **native_fuzz_process_limit=0**; real_dual_solver_smt_racer PID 3841 RUNNING; Budget within (RAM 16,5 %); Zero-Belobog aktiv (Movy v0.0.4 kanonisch) — **Profil des deployten 7d2d77b1 (pkg157), nicht Zielarchitektur**.
- **Effekte:** Neo4j-Bolt-L3-Sync 9328 Knoten/6355 Kanten; Kùzu L2 SKIPPED (Ladybug primär, Legacy-Kùzu read-only, writes_enabled=False, sync_hash `a4c029ca…239fa7`, skry_edges 680); movy_analysis-Quelle: 88 Contracts/676 Functions.
- **Movy-Kinder (Prozessnachweis):** 02:53:26Z PIDs **3481636/3481650** (comm=movy, PPID=3839), 02:53:41Z beide `<defunct>` (Zombie, weiterhin in der Service-Cgroup, exe weg). Journal 02:50:40Z: sui_fuzz_one PID 3467853 (RESTARTED) — vor 02:52:07Z beendet; treetracer last_exit CLEAN_EXIT/0/67,3 s. **Urteil (Klassifikationskorrektur, Koordinator 29.12.):** **ROLLENVERLETZUNG** des aktiven VM2-Vertrags **0× ALL Movy** — die produktiven Non-Fuzz-Movy-One-Shots (auch transient mit CLEAN_EXIT) verletzen den Zielvertrag. Die frühere Lesart (sanktionierte Non-Fuzz-Fleet / kein falscher Prozess) beschrieb das ALTE 7d2d77b1-Profil (pkg157), nicht die Zielarchitektur. Beweise (bestehend, E1): PIDs 3481636/3481650 (02:53:26Z lebend → 02:53:41Z defunct; Cgroup `system.slice/shadow-movy-orchestrator.service`, PPID 3839), sui_fuzz_one PID 3467853 (02:50:40Z, beendet vor 02:52:07Z), Binary `/usr/local/bin/movy` `2591bf1d…d8ece3`. Read-only-Task: nichts gekillt; **Abschaltung der produktiven One-Shots im Cutover** (nach exaktem Fix-Commit, §6). Zombie-Reaping-Verzögerung ≥15 s (Lifecycle-Detail).
- **Befund (Konfig):** Status-`gcp_target_binding` zeigt noch auf retired-historisches GCP-Projekt `cs-poc-…` — alter Zeiger, keine Prozesswirkung belegt.

## 2. Staging-Cargo vs. Produktion (E1)

- **Staging (nicht Produktion):** PID **3411060** `cargo test --locked -p movy-fuzz --test pkg162_ring_resonance_pool -j2`, PPID 3411058, Cgroup `user.slice/user-1000.slice/session-36147.scope` (User-SSH-Session, **nicht** Service-Cgroup), Out-Dir `/srv/shadow/staging/pkg162-unified-20261229/repo/…/target/debug`; lebend über alle Proben (02:49–02:53:41Z, rustc-Kinder aktiv, z. B. sui-sdk-types opt-level=3). Vorlauf PID 3200050 endete 02:39:17Z (Exit nicht beobachtbar, Source-Hashes unverändert).
- **Native-Cargo-Guard („dawn-dune“):** kein Prozess namens dawn/dune (Repo-Grep nur CVE/Corpus-Rauschen). Der laufende Native-Cargo = obiger Staging-Test → **kein Service enable/restart ausgeführt oder befohlen**, bis diese Cargo-Familie beendet ist (Re-Check: `pgrep -af cargo` auf VM2).

## 3. VM1 — erwarteter Zustand pending Fix (E1)

- shadow-rust-controller **disabled/inactive** (PKG161-Quarantäne), shadow-movy-orchestrator **enabled/inactive** (MainPID=0), formal/static inactive, leontief-ucb-loop + prometheus-exporter active, sui-fork-9002/9006 active (127.0.0.1), Timer (cross-node-bridge/ptb-verifier/otlp-acceptance) active. Keine Movy-/Cargo-Prozesse. Load 0,83/8 vCPU, RAM ~8,8/64 GB, Disk: / 19G, /srv/shadow (nvme0n1 512G) 31G.
- Rollen-Env: `SHADOW_NODE_ROLE=azure_primary_multirole`, `MOVY_FUZZ_PROCS=6`. Unit-Gleich plus **VM1-only Drop-in 99-lifecycle.conf** (KillMode=control-group, TimeoutStopSec=30).
- **Deployed Release (beide VMs identisch):** `/opt/shadow/current -> /srv/shadow/staging/pkg157_7d2d77b1/Shadow1`, Commit `7d2d77b1` (pkg157) — **korrigierter Quarantäne-/Rollen-Fix noch NICHT deployed** → Cutover planmäßig blockiert.

## 4. Canonical-Target / Private-IP / Generation / Hash (E1, ohne Priors-Änderung)

- **Canonical-Targets im Prod-Env (beide VMs):** `SHADOW_PRIMARY_HOST=10.41.1.4`, `SHADOW_HEAVY_VERIFIER_HOST=10.40.1.4`, Jetson `or@192.168.178.36`, LAN `ff@192.168.178.61` — neue Private-IPs, keine Legacy-IPs.
- **Cross-Node:** VM1→VM2 `curl http://10.40.1.4:9101/metrics` OK (RAM 10,89 GB); VM2→VM1 `http://10.41.1.4:9101/metrics` OK (RAM 9,03 GB). :9101 bindet 0.0.0.0; :9002/:9006 nur 127.0.0.1 (sui-fork-real); Neo4j 7687/7474 localhost.
- **Generation (identisch VM1=VM2=Jetson):** `generation_id=gen-341905794-4ad89b169657e710`, checkpoint 341905794, snapshot `4ad89b16…f9db8d82`, canonical_generation_bound=true, imported_at 2026-12-29T02:48:19Z.
- **Hashes:** Canonical-Export `canonical_vm_leontief_atlas_priors.arrow` = `f071bbe7…76440f1` **identisch VM1=VM2=Receipt** (kanonischer Prior unverändert). Lane-Dateien (arrow/json/sbf/domain_gap) byte-identisch VM1=VM2=Jetson/shadow_ipc (`2e7488e1…`, `99a2a0bc…`, `073e1574…`, `6415c53f…`). Hinweis: Receipt-Datei (Delivery 2026-12-26T21:03Z) trägt ältere Lane-Hashes (`b6e070cc…` etc.) bei unverändertem Canonical-Export — Lane-Resync 29.12. unter gleicher Generationsidentität; Receipt-Lane-Hashes dadurch stale.
- **Jetson:** shadow-jetson-leontief.timer aktiv (5-Min-Takt, letzter Lauf 03:48:15 CET), Load 0,01.

## 5. Runner (E1 + externe Angaben)

- **GitHub Actions:**Extern (Kimi, unverifiziert): `shadow-azure-heavy-runner` + `shadow-azure-primary` OFFLINE; Sonar-Job (`ci.yml`, `runs-on: [self-hosted, linux, azure-shadow]`) wartet. **E1-negativ auf ALLEN aktiven Hosts:** kein .runner/Runner.Listener/Service auf VM1, VM2, Jetson, noch lokal (Gateway-Host ist 192.168.178.69, **nicht** LAN-PC .61). Namen passen zur Legacy-Azure-Topologie → Offline-Registrierungen liegen legacy-seitig (verbotene Rollback-Ziele). **Reparatur = NEUE REGISTRIUNG als gesonderter Next Step unter Owner-Freigabe + Platform-Integration** (kein existing repair, nicht Teil dieser Remediation); **keine Credentials im Chat.** Queues nicht gelesen (keine Tokens/API). Load: VM1 idle (geeigneter Runner-Host), VM2 gesättigt (8,16/8 vCPU durch Staging-Cargo — reale Compile-Arbeit, kein RAM-Filling).
- **Azure DevOps (E1):** `shadowvm2-ci` (agentId 17, /opt/azp-agent, dev.azure.com/basarersin3, Journal: Jobs 28.12. 17:31–17:32Z Succeeded) und `shadow-vm2-new-ci` (agentId 18, /opt/azp-agent-basarers, dev.azure.com/basarers, „Listening for Jobs“ seit 28.12. 18:45:41Z) beide loaded/active/running auf VM2. Keine Reparatur nötig.

## 6. Konkrete Befehle für den nächsten Ausführungsschritt (NICHT ausgeführt)

**Gate-Reihenfolge (Koordinator 29.12., korrigiert):** VM1-E1-Forschungsbetrieb darf nach korrekt gebautem + source-committedem Quarantäne-/Rollen-Fix + G0 + Backup/Readback starten; GateB sperrt nur E2-Promotion/Neualgebra; **kein E2-vor-E1-Requirement**. Controller/Runtime **erst nach exaktem Fix-Commit**. Richtiger Abschluss: nativer Staging-Cargo auf VM2 bleibt **preserved**; produktive Movy-One-Shots auf VM2 werden **im Cutover abgeschaltet** (0× ALL Movy); **alle 10 Aktivierungs-Commands an VM1**.

**Vor jeder Service-Aktion:**
```
VM2: pgrep -af cargo                                  # nativer Staging-Cargo muss beendet sein (bleibt stets preserved)
beide: git -C /opt/shadow/current log -1 --oneline     # muss den EXAKTEN korrigierten Fix-Commit zeigen (Ist: 7d2d77b1 = pkg157 → noch blockiert)
```

**VM1-E1-Aktivierung — alle 10 Commands an VM1 (nach Gates):**
```
1  sudo systemctl enable --now shadow-rust-controller.service
2  sudo systemctl start shadow-movy-orchestrator.service
3  systemctl is-active shadow-rust-controller shadow-movy-orchestrator
4  systemctl show shadow-movy-orchestrator -p MainPID -p ActiveState -p SubState -p NRestarts --no-pager
5  sha256sum /opt/shadow/current/scripts/movy_dual_solver_sync_orchestrator.py
6  ps -eo pid,ppid,etimes,comm --no-headers | grep -i movy
7  cat /sys/fs/cgroup/system.slice/shadow-movy-orchestrator.service/cgroup.procs
8  curl -s http://127.0.0.1:9101/metrics | head -20
9  journalctl -u shadow-movy-orchestrator -n 20 --no-pager
10 curl -s --max-time 5 http://10.41.1.4:9101/metrics | head -4   # von VM2 aus (Cross-Node-Beweis VM1-Listener)
```

**VM2-Cutover (nach exaktem Fix-Commit; Staging-Cargo bleibt unangetastet):**
```
sudo systemctl stop shadow-movy-orchestrator.service      # produktive Movy-One-Shots AUS (0× ALL Movy)
sudo systemctl disable shadow-movy-orchestrator.service   # kein Boot-Respawn des Altprofils
systemctl is-active shadow-movy-orchestrator; systemctl is-enabled shadow-movy-orchestrator
ps -eo pid,ppid,comm --no-headers | grep -i movy           # muss leer bleiben
journalctl -u shadow-movy-orchestrator -n 10 --no-pager    # sauberer Stop, kein Respawn
# Orthogonal-Frameworks auf VM2 (formal/static/leontief/prometheus/sui-fork/Timer) bleiben unberührt
```

**GitHub-Runner — NEUE REGISTRIUNG als gesonderter Next Step unter Owner-Freigabe + Platform-Integration (kein existing repair, nicht Teil dieser Remediation; Registrierungs-Credentials niemals im Chat):**
```
# auf VM1 (idle): mkdir -p /srv/shadow/gh-runner && cd /srv/shadow/gh-runner
# Runner-Tarball (Owner-pinned) laden + entpacken
./config.sh --url https://github.com/SHADOWBASAR/Shadow1 --token <OWNER_ISSUED> --name shadow-azure-primary-vm1 --labels self-hosted,linux,azure-shadow --unattended
sudo ./svc.sh install && sudo ./svc.sh start
systemctl status actions.runner-SHADOWBASAR-Shadow1-shadow-azure-primary-vm1.service --no-pager
```

**Ops-Hinweise:** ADO-Units brauchen die systemd-Escaped-Form (`vsts.agent.basarersin3.Default.shadowvm2\x2dci.service`); die SSH-Kette dieses Windows-Hosts strippt doppelte UND einfache Anführungszeichen (E1-verifiziert) → remote nur quote-freie Befehle oder Skript via stdin; GCP shadow-control nicht sondiert (außerhalb Task-Scope, retired per `config/gcp-targets.json`).

## 7. Offene Punkte

1. Korrigierter Fix-Commit noch nicht deployt (beide VMs auf 7d2d77b1/pkg157) → VM1-Aktivierung/Cutover planmäßig blockiert.
2. Orchestrator-`gcp_target_binding` zeigt noch auf retired GCP-Projekt (Konfig-Entscheidung separat).
3. Receipt-Lane-Hashes stale gegenüber aktuellen Lane-Dateien (gleiche Generationsidentität; Canonical-Export unverändert).
4. Zombie-Reaping-Lag der Fleet-Kinder (≥15 s) — Lifecycle-Detail für den anstehenden Fix.
5. GitHub-Runner bleiben offline (legacy-seitig); Reparatur = NEUE Registrierung als gesonderter Owner-/Platform-Integration-Schritt mit Labels `self-hosted,linux,azure-shadow` (VM1 empfohlen); keine Credentials im Chat; Sonar-Self-Hosted-Job wartet bis dahin.
6. VM2-Vertragsverletzung (0× ALL Movy): Altprofil-One-Shots laufen read-only dokumentiert bis zum Cutover weiter; Abschaltung im Cutover-Schritt nach exaktem Fix-Commit (§6).

**Details/Belege:** `docs/reports/2026-12-29-pkg162-active-vm-role-runner-readback.json` (strukturiert, alle Hashes/Zeitstempel). **Secrets:** nur Whitelist-Keys gelesen; Secret-Key-Namen gesehen, Werte nie gelesen; keine Secrets in diesem Bericht.
