# PKG-162 Current Topology SSOT Reconciliation — 2026-12-29

- **Task-ID:** `PKG162-CURRENT-TOPOLOGY-SSOT-RECONCILIATION`
- **Dispatch:** shadow-coordinator → shadow-indexer (Subagent, Turn-Start 2026-12-29 03:45 GMT+1)
- **Ausgeführt:** Round 1 `2026-12-29T02:52:55Z`; **gezielte Korrektur Round 2** `2026-12-29T03:01:14Z` (Remote-Push R2 verifiziert ~03:03Z)
- **Ergebnis:** **SUCCESS** — Round 1: T1–T8 alle exit 0; Round 2 (Korrektur): T1–T10 alle exit 0; `git diff --check` scoped **0** und full **0** (beide Runden); Schreibzugriffe exakt im exklusiven Umfang; **kein Commit/Push**.

## 1. Auftrag und exklusive Schreibrechte

| Ablage | Dateien |
|---|---|
| LOCAL (Worktree `feat/openclaw-sync` @ `56d5a0b3`) | `config/azure-targets.json`, `config/environments.json`, `docs/openclaw_queue.json`, neu: `docs/reports/2026-12-29-pkg162-current-topology-ssot.md` (dieser Bericht) |
| REMOTE (isoliertes VM2-Staging) | dieselben 2 Configs unter `/srv/shadow/staging/pkg162-unified-20261229/repo/config/` — **nur wenn** die bestehende Semantic-Merge-Provenance erhalten bleibt (beide Runden erfüllt, T6 je Runde PASS vor dem Push) |

Nicht angetastet: Desktop-Shadow1 (main repo, backup branch), `data/`, `tools/`, AST/MASTER-Index, README/MASTER/PLAN, fremd gecaimte Dateien, Remote-Queue. Round 2 änderte **ausschließlich** die gemessenen State-Behauptungen + Vertragsklarstellungen in denselben Dateien (keine anderen Edits/Features).

## 2. LIVE-Evidence (Antwort auf die Owner-Klagen oldVM/key/confusing cards)

Quellen: `docs/reports/2026-12-29-current-dual-vm-identity-readback.json` (observed `2026-12-29T02:45:26.503Z`; `az vm list -d` + SSH `IdentitiesOnly` + IMDS; kein Old-Host kontaktiert) **und** seit Round 2 `docs/reports/2026-12-29-pkg162-active-vm-role-runner-readback.json` (E1-Live-Readback shadow-gcp-operator, observed `2026-12-29T02:49:54Z..02:54:30Z`).

| | VM1 | VM2 |
|---|---|---|
| Name | `shadow-vm1` | `shadow-vm2` |
| vmId | `ce9f9036-9c58-4349-886b-e10112d607f3` | `0d5d1922-1b97-4143-ab1c-80a5f1b4bd1f` |
| Public / Private IP | `57.162.26.130` / `10.41.1.4` | `135.222.208.253` / `10.40.1.4` |
| SSH-Key (authentifiziert, IdentitiesOnly) | `vm2_key.pem` (Key-Name ≠ VM-Name!) | `shadowvm2_key.pem` |
| Subscription / RG / Tenant | `198c9da7-113e-4f0e-a1b1-174e2e3184e2` / `rg-shadow-prod` / `10644c50-0bf6-4ba0-a844-3301e84ac1f6` | |

Old-Hosts `172.191.172.47` (40b755f7) und `20.121.136.17` (61167f2b) sind **nur** Rollback-Originale (F-28, unberührt) und nirgends aktuelles Ziel. Kanonisches ADO: `https://dev.azure.com/basarers/shadow` — E1 Runner-Readback: **beide** Agenten online, `shadow-vm2-new-ci` (id=18, Pool Default, Server `dev.azure.com/basarers/`) und `shadowvm2-ci` (id=17, Pool Default, Server `dev.azure.com/basarersin3/`, Mirror).

## 3. Ausgangsstände (vor Schreibzugriff, SHA-256)

| Datei | Stand | SHA-256 | Größe |
|---|---|---|---|
| LOCAL azure-targets.json | clean @ 56d5a0b3, PKG159-stale | `4a3313b95f3d10a7c73a15c619e96763eaf231504d34cd21a81ec357b71da49f` | 13,089 B |
| LOCAL environments.json | clean @ 56d5a0b3, PKG159-stale | `ecc90e4572af64e891d458b083981a72c45a53a8d39239347df83fe0baa23af4` | 24,366 B |
| LOCAL openclaw_queue.json | clean @ 56d5a0b3, PKG159-stale | `beddf458cd82873398d1c69b66fd156e5f5f33c8282a091ccf33b0a902239d47` | 28,417 B |
| REMOTE azure-targets.json | VM2-Semantic-Merge (uncommitted) | `d867cf15c56ed80f8fe730bf812f780cf2750e3087c729024748dd08db126243` | 22,551 B |
| REMOTE environments.json | VM2-Semantic-Merge (uncommitted) | `d3f599af6b4b9bb9b7d3a7c9f6e9357ea7a3e20c9566b5ff82d63bb41001416f` | 44,428 B |
| REMOTE openclaw_queue.json | **bytidentisch** zur lokalen Queue | `beddf458...` | 28,417 B |

Remote-Staging: Branch `feat/pkg161-162-unified` @ `56d5a0b3405e8de6d2ace829f735f929f68fa5b6`. Vor jedem Schreibzugriff wurden beide Stände komplett gelesen.

## 4. Reconciliation-Basis und Entscheidungen (Round 1)

- **Merge-Basis = Remote-Semantic-Merge** (Superset: 0 lokale-only Keys; lokal PKG159-stale: `current_task` PKG-159, DevOps `basarersin3`, `non_fuzz_movy_enabled=true`).
- Nur Current-Pointer-Fixes zu PKG162 + Rollenvertrag; kein historisches Feld entfernt; jeder ersetzte Wert im `superseded_values_archive` (Round 1) bzw. `correction_round_1_2026_12_29.superseded_values_archive` (Round 2).
- Serialisierung: sortierte Keys (kanonischer Merge-Stil) für azure-targets/environments; Queue in Original-Key-Reihenfolge inkl. byte-exakt erhaltener 3-Leerzeichen-Anomalie beim `pkg160_p0a_p1a2_execution_2026_12_28`-Key.

### 4.1 config/azure-targets.json — Round-1-Fixes (3 Felder)
`azure_devops_org` basarersin3→**basarers** · `non_fuzz_movy_enabled` true→**false** · `openclaw_worktree_head` de3307f6→**56d5a0b3** (Quell-Kandidat, NICHT deployed).
### 4.2 config/environments.json — Round-1-Fixes (2 Felder)
`active_work_order`→**PKG162-CURRENT-TOPOLOGY-SSOT-RECONCILIATION** · `updated_at`.
### 4.3 docs/openclaw_queue.json — Round-1-Fixes (7 Felder)
`current_task`, `active_pkg` PKG-159→**PKG-162**, `source_revision` 046d8fd8→**56d5a0b3**, `updated_at`×3, `active_topology.azure_devops`→**basarers**.
### 4.4 Additive Keys Round 1
`vm_id`/`desired_role`/`measured_state_2026_12_29` je VM (azure-targets, queue active_topology, environments planes), `pkg162_role_contract` auf beiden Produktions-Planes, `identity_readback_2026_12_29`/`role_contract_2026_12_29` in vm_status, Vollvertrag `pkg162_current_topology_ssot_2026_12_29` in allen drei Dateien. 0 Felder entfernt.
### 4.5 Vom Merge-Basis geerbte Änderungen gegenüber lokalem Git-HEAD
azure-targets: 16 neue Keys (u. a. 9 Managed-Disk-Snapshots, `pkg162_merge_provenance`, vnet/peering/private_ip/rollback_origin) u. a. — environments: `active_pkg`→PKG-162, `completed_through_pkg`→PKG-160, `active_execution_order` 34→35 (STAGE-29), Plane-Zusätze — jeweils durch `pkg162_merge_provenance` belegt.

## 5. Rollenvertrag (desired ≠ measured) — **korrigiert per Round 2**

| | VM1 `shadow-vm1` | VM2 `shadow-vm2` |
|---|---|---|
| **desired_role** | `movy_only_primary` (ALL Movy: 10/10 Subcommands, 6 Fuzz-Worker, 100% Warm-RAM Movy 30–45+ GiB, 0 Timer-Kills) | `orthogonal_frameworks_graphs_zero_production_movy` — Klarstellung Round 2: **ZERO ALL Movy (fuzz UND non-fuzz), nicht nur Fuzz** |
| **measured (aktuell, 2026-12-29 E1)** | movy_orchestrator **enabled/inactive, MainPID=0** (Movy pausiert); **keine Movy-Prozesse beobachtet** (E1: no movy/cargo/rustc/dawn/dune); Controller disabled/inactive; formal/static inactive; leontief+prometheus active | movy_orchestrator **enabled/active seit 2026-12-28 14:22:02 UTC, NRestarts=5, MainPID=3839** (Service-Level E1); Controller disabled/inactive; formal/static/leontief/prometheus active |
| **Prozess-Ebene VM2 (E1, Round 2)** | — | **ROLE_MISMATCH_NONFUZZ_MOVY_OBSERVED**: non-fuzz Movy-Kinder des Produktions-Orchestrators **innerhalb dessen Service-Cgroup** beobachtet (02:53:26Z PIDs 3481636, 3481650, comm=movy, PPID=3839; 02:53:41Z beide defunct/Zombies; Journal 02:50:40Z „Started Movy instance for sui_fuzz_one PID 3467853 (RESTARTED)", vor 02:52:07Z beendet; status_json: non_fuzz_fleet pool 8, rotation_slots 9, native_fuzz_process_limit 0, MOVY_FUZZ_PROCS=0; Readback-Verdict: transient sanktionierte non-fuzz Rotationsflotte, kein „movy sui fuzz" argv, kein persistentes/falsches Movy-Produktionsprozess gefunden) |
| **TCP gemessen** | :9002/:9006/:9101 offen, :9005 zu | :9002/:9006/:9101 offen, :9005 zu |

- **Zurücknahme (Round 2):** Die Round-1-Formulierung „zero production Movy execution on VM2" als **gemessener** State ist **UNPROVEN und zurückgenommen** — der Identitäts-Readback belegt Identitäten/Services, **nicht** prozessseitige Movy-Abwesenheit. Beobachtet wurde das Gegenteil (non-fuzz Movy-Kinder) → unter dem korrigierten Vertrag (VM2 = zero ALL Movy) ein **Rollen-Mismatch**, kein akzeptierter State. Enforcement/Aufräumen ist Operator-Aktion; von dieser SSOT-Aufgabe wurde **nichts gekillt oder umkonfiguriert**.
- **VM1-Trennung (Round 2):** „6× RESTART_QUARANTINED HARNESS_CRASH exit 101" ist der **historische 28.12.2026-Befund** (PKG159-DUAL-VM-DEVOPS-PREFLIGHT), geführt im Feld `historical_preflight_2026_12_28` — **nicht** der aktuell gemessene Status (aktuell: MainPID=0, pausiert, keine Movy-Prozesse).
- **Desired-Limits (Round 2):** Desired-Limits (10/10 Subcommands, 6 Worker, Warm-RAM 30–45+ GiB, 0 Timer-Kills; VM2 zero ALL Movy) sind **Design-Ziele**, **keine harte RAM-Abnahme** und kein gemessenes Guarantee (`desired_limits_note`).
- **Measurement-Note:** Service-Namen/Ports beweisen keine Framework-Executions; Identitäts-Readbacks beweisen **keine** prozessseitige Movy-Präsenz/Absenz — Prozess-Aussagen nur per Prozess-Readback.

## 6. Revisionsehrlichkeit (kein Deploy behauptet)

`56d5a0b3405e8de6d2ace829f735f929f68fa5b6` = **Quell-Kandidat** (feat/openclaw-sync, uncommittete PKG162-Änderungen) — **NICHT deployed/live, NICHT final**. Gemessener VM-Stand: `7d2d77b1d9b48b65b4928436d512ad72d6b907bd` auf beiden VMs (E1 Runner-Readback bestätigt; nicht final; korrigierter Quarantäne-/Role-Fix-Commit noch nicht deployed). Desktop: Branch `backup/shadow1-desktop-pre162-20261229` @ `6139c680` (`desktop_head`=`abaed15d` als kanonischer Branch-Zeiger erhalten). E2=0, E3=0, full_loop_accepted=false, mainnet_transactions=0.

## 7. Geschriebene Dateien & Hashes (final nach Round 2)

| Datei | SHA-256 (R2 final) | Größe |
|---|---|---|
| LOCAL `config/azure-targets.json` | `63026f15a86743b7e6ae984a189780f75b9c50fa51b009cb6c742b2f3667ced5` | 44,078 B |
| LOCAL `config/environments.json` | `187400318f30134f71b009d8602ffecdc1b1711c07832f6bb118285b1f67b9dd` | 58,560 B |
| LOCAL `docs/openclaw_queue.json` | `5d9a60f96b767bf9b0b391d7c0524bf7dd23c85be45bf5ae06a95c4ee0d06909` | 46,843 B |
| REMOTE azure-targets.json (R2-Push ~03:03Z) | `63026f15...` (**== lokal, byte-identisch**) | 44,078 B |
| REMOTE environments.json (R2-Push) | `18740031...` (**== lokal, byte-identisch**) | 58,560 B |
| REMOTE openclaw_queue.json | `beddf458...` (bewusst unverändert) | 28,417 B |
| LOCAL Bericht (diese Datei) | siehe Final-Check in §14.4 | — |

Round-1-Zwischenstände (nach R1, vor R2): azure-targets `1583a491...` (33,962 B), environments `bcdda5f2...` (49,916 B), queue `3177990e...` (37,172 B) — als Historie hier dokumentiert; die Ursprungswerte der R2-Korrekturen liegen zusätzlich in-file in `correction_round_1_2026_12_29.superseded_values_archive`.

## 8. Remote-Write VM2-Staging (beide Runden, Bedingung je erfüllt)

1. **Bedingung zuerst geprüft:** T6 (Provenance deep-equal, 12/18 Pfade) PASS **vor** jedem Push (R1 und R2).
2. Push per SCP (`shadowvm2_key.pem`, IdentitiesOnly, BatchMode): R1 SCP exits 0/0; R2 SCP exits 0/0.
3. Remote `sha256sum` == lokale SHA-256 jeweils; Refetch + T8 (R1) / T8R2 (R2): parse ok, keine Duplicate-Keys, Provenance deep-equal, 9 Snapshots intakt, kanonische Pointer korrekt, R2 zusätzlich: ROLE_MISMATCH-Retraction auf VM2 vorhanden — **beide exit 0**.
4. Remote `git status`: `MM config/azure-targets.json`, `MM config/environments.json` (durch Merge-Task gestaged; **kein Commit durch diese Aufgabe**).
5. Restore-Pfad: R0-Originale (`d867cf15...`/`d3f599af...`) und R1-Stände (`1583a491...`/`bcdda5f2...`) liegen lokal im TEMP-Sicherungsordner; Merge-Report (VM2) dokumentiert alle Stage-Hashes.
6. Remote `docs/openclaw_queue.json` **bewusst nicht geschrieben** (außerhalb 2-Config-Remote-Umfang).

## 9. Tests & Exit-Codes — Round 1

| Test | Gegenstand | Exit |
|---|---|---|
| T1 | JSON-Parse + Duplicate-Key + Format (3 Dateien; Queue-pkg160-Anomalie byte-erhalten) | **0** |
| T2 | Instanz-Validierung vs. LIVE-Readback (Identitäts-Checks) | **0** |
| T3 | Pointer-Auflösung + kanonisches ADO + keine Old-Hosts in Current-Pointern | **0** |
| T4 | Rollenvertrag desired vs. measured (R1-Fassung) | **0** |
| T5 | Alle 9 Snapshot-Namen erhalten | **0** |
| T6 | `pkg162_merge_provenance` deep-equal (12/18 Pfade) | **0** |
| T7 | No-Data-Loss (exakte Change-Sets; vs. Git-HEAD 0 entfernt) | **0** |
| T8 | Remote byte-Identität + Provenance nach R1-Push | **0** |
| — | `git diff --check` scoped / full (R1) | **0 / 0** |

Testprozess-Ehrlichkeit R1: Versuch 1 Guard-Exit 2 (Queue-Byte-Roundtrip: 3-Leerzeichen-Anomalie; kein Schreibzugriff), Versuch 2 Exit 1 (Pfadformat-Bug in Verifikationsmengen, vor Schreibzugriff, kein Inhaltseffekt), Versuch 3 exit 0.

## 10. Git-Diff (exakt, kumulativ nach Round 2)

```
539   178  config/azure-targets.json
497   172  config/environments.json
251    10  docs/openclaw_queue.json
```

Das **semantisch exakte** Diff steht in §4/§14 (jedes geänderte Feld mit before/after) sowie in-file in den Archiv-Blöcken; die Queue zeigt ein sauberes zeilengenaues `git diff` (Original-Key-Reihenfolge + Anomalie unverändert). azure-targets/environments sind sortiert serialisiert (kanonischer Merge-Stil) — textuelles Diff enthält Key-Reordering; Reproduktion: `git -C C:/Users/User/Desktop/Shadow1-openclaw-wt diff -- <datei>`.

## 11. Erhaltene Bestände (Nachweis, unverändert durch beide Runden)

- **9 Managed-Disk-Snapshots** (exakte Namensgleichheit): `snap-pkg161-shadow-vm1-os-20261228T233841Z`, `snap-pkg161-shadow-vm1-data-20261228T233841Z`, `snap-pkg161-shadow-vm2-os-20261228T233841Z`, `snap-pkg162-shadow-vm2-data-20261229`, `snap-shadow-vm1-os-20261229pre160`, `snap-shadow-vm1-data-v2-20261229pre160`, `snap-shadow-vm2-os-20261229pre160`, `snap-shadow-vm2-data-v2-20261229pre160`, `snap-shadow-vm2-data-v2-full-20261229` (RG `rg-shadow-prod`, Storage `shadowbackups29`).
- `pkg162_merge_provenance` beider Configs **deep-equal** (Policy + Stage-SHAs intakt).
- Alle historischen Felder: `historical_archive_nodes` (6), Rollback-Originale, `pkg159_ersin3_worktree_sync_2026_12_28`, `runtime_health` (inkl. PKG159-Preflight-Historie), `acceptance`, `isolation_layers`, `legacy_cloud_fabric_hk`, sämtliche Plane-Beschreibungen + `operational_status` (20261228-datiert), Queue-Blöcke `pkg_148_roadmap`/`pkg_149`/`pkg_150`/`pkg157`/`pkg158`/`pkg159_...`/`pkg160_...`, `ast_index`, `protections`, `test_summary`, `blockers`, `next_actions`, `open_todos` — unverändert; Fremdwerte (`azure_devops_legacy_org`, `azure_devops_secondary_mirror_org`, Foundry-Felder, Provenance-Seiten) unverändert.

## 12. Beobachtungen außerhalb meines Schreibumfangs (für den Coordinator)

- `docs/coordination.json` Top-Level-Skalare (`git_head`=`046d8fd8`, `completed_through_pkg`=`PKG-158`) und `docs/progress.json` (`git_head`=`5533a11e`, `completed_through_pkg`=`PKG-153`) sind älter als deren eigene `current_execution` (PKG-162).
- Queue-`status_report_path`/`status_json_path` zeigen noch auf PKG-158-Reports (historisch erhalten).
- E1 Runner-Readback (nicht von mir gefixt, außerhalb Umfang): Orchestrator-Status `gcp_target_binding` zeigt noch auf das retired-historische GCP-Projekt `cs-poc-...` (staler Config-Zeiger, separate Fix-Entscheidung nötig); Zombie-Reaping-Lag ≥15 s der Flotten-Kinder; korrigierter Quarantäne-/Role-Fix-Commit noch auf keinem VM deployed (beide 7d2d77b1/pkg157); GitHub-Runner `shadow-azure-heavy-runner`/`shadow-azure-primary` OFFLINE (Legacy-Hostnamen), Sonar-Self-Hosted-Job wartet.
- **Finaler AST-Rebuild** (`docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json`) bleibt **PENDING** bis **alle** Aufgaben abgeschlossen und die Source frozen ist — von dieser Aufgabe ausdrücklich NICHT ausgeführt.

## 13. Schutzregeln (eingehalten, beide Runden)

Kein Commit/Push; keine Service-Operationen (nur SCP-Dateikopien + read-only SSH/ls/sha256/git-status; **keine** Prozesse gekillt/gestartet, nichts enable/disable); kein Gateway-/Modell-/ACL-/Credential-Zugriff; keine DB-/Graph-/Korpus-Resets; keine Tests geschwächt; AST/MASTER-Index, README/MASTER/PLAN und fremd gecaimte Dateien unangetastet; Desktop-Shadow1 nur gelesen; F-27/F-28 eingehalten; keine Old-Hosts kontaktiert; E1/E2/E3-Strenge gewahrt (E2=0, E3=0, full_loop_accepted=false).

## 14. Gezielte Korrektur Round 2 (Nachdispatch 2026-12-29T03:01:14Z)

### 14.1 Trigger, Evidence, Ruling
- **Trigger:** shadow-coordinator-Korrekturdispatch nach Round 1: „Measured-State ‚0 production Movy' ist NICHT durch Identitäts-Receipt bewiesen; Operator c61 hat produktive VM2-Non-Fuzz-Movy-Kinder unter PPID 3839/Service-Cgroup belegt (PIDs 3481636/3481650, auch fuzz-one 3467853). Neuvertrag VM2=ZERO ALL Movy, nicht nur Fuzz. VM1-‚6× HARNESS_CRASH 101' ist alter 28.12-Befund. Desired-Limits keine harte RAM-Abnahme. Keine anderen Edits."
- **Evidence:** `docs/reports/2026-12-29-pkg162-active-vm-role-runner-readback.json` (E1 = Live-SSH-Readback der Session shadow-gcp-operator; observed 2026-12-29T02:49:54Z..02:54:30Z; `mutations_performed: none`).
- **Ruling (umgesetzt):** (a) gemessene Behauptung „zero production Movy execution on VM2" **zurückgenommen als UNPROVEN**; ersetzt durch service-level E1-State (MainPID=3839) + Prozess-Beobachtung **ROLE_MISMATCH_NONFUZZ_MOVY_OBSERVED** (inkl. Readback-Verdict „transient sanktionierte non-fuzz Rotationsflotte; kein persistentes/falsches Movy-Produktionsprozess gefunden"); (b) Vertrag VM2 = **ZERO ALL Movy** (fuzz UND non-fuzz) — `vm2_desired_zero_all_movy=true`, desired-Note korrigiert; (c) VM1: aktueller pausierter State (MainPID=0, keine Movy-Prozesse) vom **historischen** 28.12-HARNESS_CRASH-Befund getrennt (`historical_preflight_2026_12_28`); (d) `desired_limits_note`: Design-Ziele, keine harte RAM-Abnahme; (e) `measurement_note` erweitert: Identitäts-Readbacks beweisen keine prozessseitige Movy-Präsenz/Absenz.

### 14.2 Exakte Round-2-Änderungen (vor → nach; Originale in-file archiviert)
- azure-targets (8 geänderte Pfade, 16 additive Keys, 0 entfernt): `vm.measured_state_2026_12_29.movy_orchestrator` (alt: „enabled/inactive (movy paused; 0 running… HARNESS_CRASH… 2026-12-28)" → „enabled/inactive, MainPID=0 (movy paused; current 2026-12-29 E1 service state)"; neu: `movy_processes`, `historical_preflight_2026_12_28`, `measured_evidence`); `heavy_verifier_vm.measured_state_2026_12_29.movy_orchestrator` (alt: „…zero production Movy execution on VM2" → MainPID=3839-Service-State; neu: `movy_process_observation_2026_12_29` mit ROLE_MISMATCH/RETRACTION); `heavy_verifier_vm.desired_role_note` („zero production Movy on VM2…" → „ZERO ALL Movy …"); `heavy_verifier_vm.non_fuzz_movy_note` (→ „desired NOT enforced…"); `role_contract.measurement_note` (→ erweitert); + `desired_limits_note`, `vm2_desired_zero_all_movy`, `non_fuzz_movy_observed_vm2_2026_12_29`, `evidence.runner_role_readback`, `evidence.runner_observed_window_utc`, `correction_round_1_2026_12_29` (Vollarchiv) — Block-Kopien (`role_contract.vm1/vm2`) identisch gespiegelt.
- environments (7 geänderte Pfade, 9 additive Keys, 0 entfernt): Plane-`pkg162_role_contract.measured_state` beider Produktions-Planes (identische v2-Objekte), SECONDARY-`desired_role_note` → ZERO ALL Movy, `role_contract_summary.vm1/vm2.measured` + `measurement_note` korrigiert, + `desired_limits_note`, `evidence.runner_*`, `correction_round_1_2026_12_29`, `updated_at`→03:01:14Z.
- queue (10 geänderte Pfade, 10 additive Keys, 0 entfernt): `vm_status.role_contract_2026_12_29.vm1/vm2.measured` + `measurement_note` korrigiert (+`desired_limits_note`), `active_topology.primary/secondary.measured_state_2026_12_29` (v2-Objekte), `role_contract_summary.vm1/vm2.measured`, `updated_at`×3 → 03:01:14Z, + `evidence.runner_*`, `correction_round_1_2026_12_29`. `current_task`/`active_pkg`/`source_revision`/`azure_devops` **unverändert** (enthielten keine der zurückgenommenen Behauptungen).

### 14.3 Round-2-Tests & Exit-Codes
T1 Parse/Dup/Format **0** · T2 Identität unverändert intakt **0** · T3 Pointer + kanonisches ADO + Runner-Readback in allen 3 Dateien referenziert **0** · T4 korrigierter Rollenvertrag (Retraction, ZERO ALL Movy, Historie/Aktuell getrennt, 8 measured_state-Kopien identisch) **0** · T5 9 Snapshots **0** · T6 Provenance deep-equal **0** · T7 No-Data-Loss kumulativ (0 entfernt vs. Remote-Originalen und Git-HEAD) **0** · T10 Retract-Sweep (keine unbelegte gemessene Null-Behauptung außerhalb der Archive; Originale archiviert) **0** · T8R2 Remote byte-Identität + Korrektur + Provenance **0** · `git diff --check` scoped/full **0/0**. — Testprozess-Ehrlichkeit R2: 2 Guard-Abbrüche (Sweep-False-Positives auf historischer Provenance/Plane-Feldern → Allowlist präzisiert; jeweils **vor** Schreibzugriff, kein Inhaltseffekt), 1 Test-Case-Fix (Groß-/Kleinschreibung im Substring), Final-Lauf exit 0.

### 14.4 Final-Stand
Hashes: siehe §7 (R2 final). Remote = lokal byte-identisch (beide Configs). Kein Commit/Push; Remote-Queue unverändert (`beddf458...`). **Finaler AST-Rebuild bleibt PENDING** bis alle Aufgaben abgeschlossen und die Source frozen ist; kein Deploy behauptet (`56d5a0b3` = Quell-Kandidat; VMs messen `7d2d77b1`); E2=0, E3=0, full_loop_accepted=false.
