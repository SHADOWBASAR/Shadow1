# PKG162 — Current-Runtime-Predeploy-Readback (Dual-VM, Jetson, LAN) — 2026-12-29

- **Task-ID:** `PKG162-DUALVM-JETSON-PREDEPLOY-READBACK` · **Agent:** shadow-gcp-operator (Subagent) · **Requester:** shadow-coordinator
- **Beobachtungsfenster (UTC):** 2026-12-29T04:11:15Z–04:13:30Z · **Modus:** strikt READ-ONLY · **Mutationen:** keine
- **Evidenzklasse:** E1 (live SSH/IMDS/HTTP dieser Session); Koordinations-/Progress-Zitate = SSOT-Aufzeichnung. **E2=0, E3=0, full_loop_accepted=false, 0 Mainnet-TX.**
- **R1-R4: NOGO → keine Aktivierung**; laufende Fixes nicht dupliziert. Deploy-Release bleibt `7d2d77b1` (pkg157) auf beiden VMs.

## 1. Repo- & Koordinationskontext (Git first)
- Worktree `feat/openclaw-sync`, HEAD `56d5a0b3` (pre-PKG162-Backup, dirty, `commit_pending=true`) — nicht deployed.
- `current_execution` PKG-162: `IN_PROGRESS_UNIFIED_MERGE_FIXES_AND_FUNCTIONAL_GATES`, `IN_PROGRESS_NOT_ACCEPTED`, state_pointer `docs/progress.json#/pkg162_docs_ssot_2026_12_29` (production_acceptance NOT_GRANTED, unified_merge IN_PROGRESS_VM2_ISOLATED, Tracks math/petri/dcr/ranker IN_PROGRESS).

## 2. Identitäten (IMDS, E1)
| Ziel | IP | IMDS vmId | Match |
|---|---|---|---|
| VM1 shadow-vm1 (eastus2) | 57.162.26.130 | `ce9f9036-9c58-4349-886b-e10112d607f3` | ✅ |
| VM2 shadow-vm2 (eastus) | 135.222.208.253 | `0d5d1922-1b97-4143-ab1c-80a5f1b4bd1f` | ✅ |

RG `rg-shadow-prod`, Sub `198c9da7…`; keine Alt-IPs kontaktiert; SSH IdentitiesOnly+BatchMode; Skripte via stdin (bash -s).

## 3. VM1 (Primary, azure_primary_multirole)
- **Laufend:** neo4j(4675), leontief-ucb-loop(4691), prometheus-exporter(4682,:9101), sui-fork-9002(4676)/9006(4680); Timer ptb-verifier/otlp-acceptance/cross-node-bridge aktiv.
- **Inaktiv (clean gestoppt):** shadow-rust-controller (2026-12-28 21:34:01Z, PKG161-Quarantäne; Unit-Beschreibung veraltet "azure_heavy_verifier"), shadow-movy-orchestrator (17:29:17Z, letzter MainPID 737219; Single-Writer-Warnungen 16:55–17:28Z), formal/static/sui-9005.
- **Movy: 0 Prozesse** (movy_total=0). Cargo: 0. Ports: 9002+9006 (127.0.0.1), 9101 (0.0.0.0); **9005 nicht lauschend** (Profil ohne 9005).
- Release: Head `7d2d77b1…`, dirty=7; SHAs identisch zu VM2 (sui-fork `8cd44c19…`, Venv-Python `665275d9…`, Orchestrator-Skript `ff2d57e7…`, rust-controller `41c6e437…`).
- Live-Feedback 04:13Z: Zyklus 3579, SQLite geschrieben, **aber `arrow_blend=GENERATION_MISMATCH_SKIPPED` + `leontief_ucb1_writer=SKIPPED_LIVE_INPUTS_MISSING`** (lokale Gen `fae5bf26` vs Jetson `4ad89b16`); trigger_generation 180, ptb_enqueue 14 (Revela/Skry).

## 4. VM2 (Secondary, Korrekturvertrag ZERO ALL Movy)
- **Rollenabweichung E1 (präzisiert, s. §12-K1):** produktiver Orchestrator (PID 3839, Python-Skript, selbst KEIN Movy-Binary) führt Movy-Binaries aus. Live-Nachweis 04:19:27Z: PID 3968675, **exe `/usr/local/bin/movy`**, argv **`movy sui static-analysis -r http://127.0.0.1:9002 -c 341905794 --onchains 0x1eab…,0x75b2…,0x2606…,0xdee9 -o …/movy_static_analysis/output_latest`**, cgroup `shadow-movy-orchestrator.service` — **non-fuzz Movy läuft produktiv**. Journal: `movy sui fuzz-one`-Worker `sui_fuzz_one` (PIDs 3872126 @04:02:43Z, 3914614 @04:10:16Z) exit 101 (311/0/14/297, Retry 300s) + 2× WORKER_EXIT exit 0. Das frühere `movy_total=4` war ein reiner `pgrep -f movy`-Substring-Zähler (kein Movy-Nachweis; sui-prover/Skry sind KEINE Movy-Binaries) — zurückgezogen. → Vertrag "ZERO ALL Movy (fuzz UND non-fuzz)" durch ausgeführte Movy-One-Shots (fuzz-one + static-analysis) verletzt; Behebung = R4-Role-Guard-Release (Owner-Execution), hier kein Eingriff.
- **Cargo-Staging (Owner d19164b4):** kein cargo/rustc 04:12Z; `pkg162-unified-20261229` mit ~6 `real_dual_solver_smt_racer.py`-Läufern + Logs/TGZ; `pkg162-fweng-rusttests-20261229` — unangetastet, nicht gekillt.
- Weitere Units: neo4j, formal-worker, static-decompile-loop, leontief-ucb-loop, prometheus, sui-9002/9006, 2 Pipeline-Agenten (shadowvm2-ci online). Ports wie VM1 (9005 zu).
- RSS-Messwerte (keine Quota): Orchestrator ~911 MB, static-decompile ~1,45 GB, tree-sitter-ingest ~1,78 GB, neo4j ~6,2 GB, AZP-Agent ~4,0 GB.
- Live: Feedback 04:12:46Z (azure_heavy_verifier); Orchestrator-Journal rezurrente Single-Writer-Warnung (bis 04:12:07Z).

## 5. Jetson (or@192.168.178.36)
- **Timer:** `shadow-jetson-leontief.timer` (user-unit), LastTrigger 04:10:45Z; **Service letzter Exit = 0 / Result success** (~13 s CPU; regelmäßige erfolgreiche Läufe alle ~5 min).
- **Priors:** live `~/shadow1/data/memory/shadow_ipc/leontief_atlas_priors.{json,sbf,arrow}` (04:10:49Z), **`generation_id gen-341905794-4ad89b169657e710`**, checkpoint_seq 341905794; JSON-SHA `9e994d4e…`, SBF-SHA `bc44570d…`; pkg157-canonical `f071bbe7…` (12-26).
- **VM-Abgleich beider Ziele:** `/srv/shadow/prod/ipc/jetson/leontief_atlas_priors.json` auf VM1 UND VM2 **byte-identisch** (SHA `9e994d4e…`, 265475 B, mtime 04:10:49.818526309Z) — Jetson→beide VMs verifiziert. Lokale Gens: VM1 `fae5bf26…` (stale seit 17:28:58Z), VM2 `dd1b8bf5…` (120s-Takt). peer_vm2-Kopie stale (12-26 14:58Z, `93dd1663…`). **Kein Performance-GO aus PID.**

## 6. LAN (ff@192.168.178.61, Linux, compose `global-openclaw-memory`)
| Container | Status | Ports |
|---|---|---|
| project-graph-1 (Neo4j) | Up 2h (healthy) | 127.0.0.1:17687→7687 |
| local-api-1 | Up 2h | 127.0.0.1:18011→18011 |
| cognee-1 | Up 2h (healthy) | — |
| cognee-graph-1 | Up 2h (healthy) | 7473-7474, 7687 |

Health (präzisiert, s. §12-K2): **Neo4j** (neo4j:5.26-community, 17687→7687 = **Bolt**): verbindlich per Docker-Healthcheck `cypher-shell … RETURN 1` → **healthy** (Log-Exitcodes 0) + **Bolt-TCP 17687 offen**; HTTP 7474 nicht host-publiziert (curl rc=7); das zuvor gemeldete „17687=200“ ist Bolt-Port-HTTP-Antwortverhalten (200, application/json, len 0; reproduzierbar; kein Proxy gesetzt) — kein Health-Claim. **Cognee-API 18011**: spezifische Health-URL **`/health` → 200** (`/`=200, `/docs`=200; `/healthz`,`/api/v1/health`,`/api/health`=404); cognee-1 (cognee/cognee:1.6.13) intern `curl -f http://localhost:8000/health` → healthy. Laptop-Docker ausgelassen; keine Config-/MCP-Änderung.

## 7. Leserspur Writer→Reader→Decision (laufendes System)
**Existiert:** Journal 12-28 21:32–21:33Z auf beiden VMs (Controller las `atlas_eff_prior/sbf_e1_prior/leontief_prior` → `GraphActionLoop`-Boost, `ClosedLoopReceipt … next_decision=ADVANCE_GROUNDED_MISSION`, `IpcValidationQueue Claimed pending job=T1-229`). Live jetzt: Feedback-Daemon schreibt SQLite (VM1 Zyklus 3579), ptb-verifier liest `shadow_ipc_bus.sqlite3` → Receipts, Bridge synct Priors (SHA-verifiziert).
**Fehlt (benannt):** (1) Decision-Bein live — beide rust-Controller seit 12-28 21:34:01Z gestoppt (Quarantäne); (2) **VM1 und VM2** Blend/UCB1-Writer übersprungen (VM1 Zyklus 3579 @04:11:16Z, VM2 Zyklus 1243 @04:09:52Z: `arrow_blend=GENERATION_MISMATCH_SKIPPED`, `leontief_ucb1_writer=SKIPPED_LIVE_INPUTS_MISSING`; s. §12-K3); (3) VM2 Writeback-Hook ohne aktiven Single-Writer; (4) peer_vm2-Priors-Bein stale.

## 8. Snapshots / Backups / Rollback (ohne Neuanlage)
- Azure-Snapshots laut Koordinations-SSOT: 9 succeeded — **unabhängig read-only verifiziert** via `azure-mcp-ro groupResourceList` (RG rg-shadow-prod): `snap-shadow-vm1-os-20261229pre160`, `snap-shadow-vm1-data-v2-20261229pre160`, `snap-shadow-vm2-os-20261229pre160`, `snap-shadow-vm2-data-v2-20261229pre160`, `snap-shadow-vm2-data-v2-full-20261229`, `snap-pkg161-shadow-vm1-os-20261228T233841Z`, `snap-pkg161-shadow-vm2-os-20261228T233841Z`, `snap-pkg161-shadow-vm1-data-20261228T233841Z`, `snap-pkg162-shadow-vm2-data-20261229` — deckungsgleich mit SSOT; keine neuen angelegt.
- On-VM Rollback lesbar (beide VMs): rust-controller (`41c6e437…`), sui-fork-real (`8cd44c19…`), Orchestrator-Skript (`ff2d57e7…`); Backup-Dirs `from_nvme_20261228`, `pkg161-quarantine-suppress-…`, `pkg150_d1_…`, Staging `pkg157_a1_preblend`.

## 9. Rollout-Checkliste VM2 ⇒ VM1 (bereit; Bindung an exakten Source-Commit — **aktuell MISSING**)
> `source_commit_binding = MISSING` — R1-R4 uncommittet (`commit_pending=true`); Worktree-HEAD `56d5a0b3` ist Pre-PKG162-Backup. Erst mit **Code GO**: Commit X + Binär-SHA256(X) festlegen; Main integriert sobald Code GO.
1. **G0:** R1-R4 abgeschlossen/verifiziert; Commit X erstellt; SHA256(X) dokumentiert.
2. **VM2 zuerst:** (a) d19164b4 bestätigt pkg162-unified grün + natives Cargo fertig; (b) Role-Guard im Release verhindert Movy-Spawns (fixt live Verstoß inkl. `sui_fuzz_one`); (c) frische Sicherung (Snapshot os+data + Binär-Backup + SHA; Rollback heute lesbar); (d) Deploy Binär(X), Restart NUR betroffener `shadow-*`-Units; (e) Readback: `:9101/metrics`, Ports 9002/9006/9101 (9005 zu), PIDs/argv, Journal, **movy_total=0 (fuzz+non-fuzz)**, Single-Writer-Warning weg, kein Gen-Mismatch; **kein GO aus bloßem PID**.
3. **VM1 danach:** (a) frische Sicherung; (b) identische Binär(X)-SHA; Restart nur betroffener Units inkl. Movy-Orchestrator + Controller-Dequarantäne per R-Fix-Freigabe; (c) Readback inkl. Movy-Worker, Priors-Blend (Gen-Match VM1↔Jetson), Jetson-Timer weiter exit 0, Decision-Bein live.
4. **Gates je Cutover (separat autorisiert):** F27, F28, 0 Mainnet, E1/E2/E3 ehrlich, 1 Writer/Ressource, keine DB/Corpus/Evidenz-Resets.
5. **Rollback je Schritt:** Snapshot/Binär zurück + Units neu + Readback; Abbruch bei jedem Readback-Fehler.

## 10. SSH-RCs (real)
VM1 **0** (04:12:57Z/04:13:30Z) · VM2 **0** (04:12:57Z/04:13:30Z) · Jetson **0** (04:12:56Z/04:13:29Z) · LAN **0** (04:12:56Z). Erste Läufe 04:11Z: RC=127 ausschließlich CRLF-Endeartefakt des Windows-stdin-Transports (Sektionen vollständig; danach per TrimEnd sauber).

## 11. Guards
F27 ✅ · F28 ✅ (0 Resets/Kills/Swarm) · 0 Mainnet ✅ · keine Alt-IPs ✅ · Laptop-Docker ausgelassen ✅ · keine Config-/MCP-Änderung ✅ · WRITE nur dieser Report (JSON+MD).

*Detailwerte, SHAs und Zitate: siehe `2026-12-29-pkg162-current-runtime-predeploy.json` (gleiche Task-ID).*

## 12. Korrektur nach Coordinator-Review (additiv, Rev. 2, 2026-12-29T04:20:40Z; Nachprobe-RCs: VM2=0 ×2, LAN=0)

**K1 — Movy-Zählung/Definition (§4):** Ursprüngliche Probe offengelegt: `pgrep -c -f movy`/`pgrep -af movy` = argv/comm-Substring — matcht auch den Python-Orchestrator (3839, exe `/usr/bin/python3.12`) und einen `python3 -c …ingest_movy_repo_graph…`-Helper (3968744); `movy_total=4` **zurückgezogen**. Zeitfenster getrennt: 04:11:15Z & 04:18:49Z ps = 1 Python + je 3 `[movy]`-Zombies (3914565/3914586/3914614 bzw. 3952574/3952583/3952594, cgroup Orchestrator-Service); **Live-Fenster 04:19:27Z**: PID 3968675, **exe `/usr/local/bin/movy`**, argv **`movy sui static-analysis -r http://127.0.0.1:9002 -c 341905794 --onchains … -o /srv/shadow/prod/data/movy_runs/movy_static_analysis/output_latest`**, state R. Journalhistorie: `sui_fuzz_one` = `movy sui fuzz-one` (Skript Z. 4021–4026), gestartet PID 3872126 (04:02:43Z) & 3914614 (04:10:16Z), TARGET_OUTCOME exit 101 {311/0/14/297}; 8× `movy sui fuzz --exclude-modules 0x91bf…::string_tools` (Skript Z. 1253–1308); WORKER_EXIT 3914565/3914586 exit 0. Binary: `/usr/local/bin/movy` sha256 `2591bf1d324a625323087c36c43e6da065c66a814e2730eb3edd138c44d8ece3` (137 MB, 12-26 11:42Z) = coordination-integration_readback-Movy-Hash. sui-prover-bin/Skry = KEINE Movy-Binaries. Fazit: Rollenabweichung belegt durch **ausgeführte Movy-One-Shots (fuzz-one UND static-analysis = fuzz + non-fuzz)**; keine Anzahl-Aussage aus grep.

**K2 — LAN HTTP/Bolt (§6):** Original: `curl … http://localhost:17687/` → 200. Nachweis 04:18:48Z: kein Proxy gesetzt; `docker port`: 7687→127.0.0.1:17687 (neo4j:5.26-community); HTTP GET auf 17687 → reproduzierbar `HTTP/1.1 200 OK, content-type: application/json, content-length: 0` = **Bolt-Port-Verhalten, kein Health-Nachweis**; verbindlich: Docker-Healthcheck `cypher-shell … RETURN 1` → healthy (Log 0:0:0:0:0:) + **Bolt-TCP offen**; HTTP 7474 nicht host-publiziert (000, rc=7); Cognee-18011-Health-URL **`/health`=200**; cognee-1 intern `curl -f http://localhost:8000/health` healthy; cognee-graph `RETURN apoc.version()` healthy.

**K3 — VM2 Leontief (§3/§7):** VM2 Zyklus 1243 (04:09:52Z) **ebenfalls** `arrow_blend=GENERATION_MISMATCH_SKIPPED` (blended_rows 0) + `leontief_ucb1_writer=SKIPPED_LIVE_INPUTS_MISSING` (ucb1-Gen `pkg148-cp0-ws00006106`, trigger_generation 189, `ptb_verifier_status=INVALID_REPORT` exit 0, receipts_verified false) — nicht nur VM1.

**Guard:** Nachproben ausschließlich lesend (ps/pgrep//proc/journalctl/grep/curl --noproxy/docker port+inspect); keine Remote-Mutationen, kein Cargo, keine Services, keine Timer; WRITE unverändert nur diese 2 Report-Dateien. Identitäten/Backups/Snapshots/Release-SHAs aus Rev. 1 unverändert gültig (keine Breitwiederholung).
