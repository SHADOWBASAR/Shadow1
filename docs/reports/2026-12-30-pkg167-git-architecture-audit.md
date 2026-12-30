# PKG167 — Voll-Audit: Git-/Struktur-/Architekturvergleich (2026-12-30)

- **Task:** PKG167-FULL-AUDIT (Collector-Run, shadow-indexer)
- **Worktree:** C:/Users/User/Desktop/Shadow1-openclaw-wt · Branch feat/openclaw-sync · HEAD 0625aec32b465c66bcbb9df7723f041051e42a2e
- **Modus:** strikt read-only für Code/DBs/Services/Git-Refs (kein Commit/Push, keine Source-Edits, keine Credential-/ACL-/Service-Änderung, keine Mainnet-TX, keine Secrets). Einziger Schreibakt: dieser Report unter docs/reports/.
- **Methode:** git-Status/Refs/Reflog/Diffs (lokal, origin, gitlab, azure), statische Code-Verifikation der kanonischen Anker (Cargo.toml, rust_controller, Master-Plan, Kapsel, AST-/Wiring-Index, config/*.json, Registry), E1-SSH-Readbacks VM1/VM2 (nur ersin5-Hosts, read-only).

## 1 Git-Topologie (exakte Commits)

| Ref | Commit | Beziehung |
|---|---|---|
| feat/openclaw-sync (HEAD) | 0625aec32b465c66bcbb9df7723f041051e42a2e | aktiver Schreib-Worktree; identisch auf origin/gitlab/azure feat/openclaw-sync (gepusht) |
| origin/main = gitlab/main = azure/main | 2a3a89a7761a8a665d835f6331652fad0099eedd | enthält HEAD vollständig; 12 Commits vor HEAD, 0 dahinter; letzter Push-Reflog 2026-12-30 04:37:51 +0100 |
| lokal main (Shadow1-main) | 0ab16baa281e94a779c5d07dafffcfbd0cdd3098 | strikter Vorfahr von HEAD; 455 hinter HEAD, 467 hinter origin/main → **stale** |
| feat/movy-01-06-integration | 21d7ac57b5ecb7b8880682d334e8c230a74a3b77 | = integration/pkg163-openclaw-20261230; HEAD + 4 Commits (6a4faa1f, 8c3fc611, abaed15d, Merge 21d7ac57); vollständig in origin/main |
| feat/pkg164-semantic-cpg | 2a3a89a7761a8a665d835f6331652fad0099eedd | = integration/pkg163-main-20261230 = origin/main |
| backup/openclaw-sync-pre162-20261229 / feat/pkg161-162-unified | 56d5a0b3405e8de6d2ace829f735f929f68fa5b6 | Backup vor PKG162 |
| azure-basarers-legacy, gitlab-legacy-antifalse | 33ef0ff5 / 5de42642 / 809f1f9c | Legacy-Remotes, divergent, nicht aktiv |

Die 12 Commits HEAD→origin/main: df336c09, 0b7f0784, d3d1c113, 5dc3cdfc, 33ef0ff5 (alte Azure-/elastic-Linie), 6a4faa1f, 8c3fc611, abaed15d, 21d7ac57 (movy-Integration mit ersin2-Ära), 3325d893 (Merge „integrate movy and openclaw sync into main“), 2b736b31, 2a3a89a7 (CI-Reanchor).

**Diffs:** lokal main→HEAD: 2284 Dateien, +582704/−128796 (pkg157–163). HEAD→origin/main: 21 Dateien, +267/−29 (nur Additionen/Korrekturen, keine Funktionsreduktion). HEAD→feat/movy: 9 Dateien, +87/−21.

**Dirty-State (Writer-Besitz, unangetastet):** 41 modified + 269 untracked; gehört der laufenden PKG-165-10-Track-Wave (u. a. search_planner.rs +320, prover_smt.rs +194, leontief_ucb_loop.py +196/−3, 00-MASTER-INDEX.json +1061/−980, navi_prime.move −64; neue helix_routing.rs, map_elites_archive.py, systemd-Units, pkg165-Tests/Reports). ~250 der untracked Einträge sind Temp-Artefakte (.pkg14x_*/.pkg16x_*/_tmp_*/Logs) plus ein literales %SystemDrive%-Verzeichnis.

## 2 Funktionsabgleich gegen main

**Gegen lokal main (0ab16baa): keine fehlenden Funktionen** — main ist Vorfahr; der Branch führt 455 Commits ausschließlich hinzu.

**Gegen Remote-main (2a3a89a7) — Lücken auf HEAD:**

1. **P1 — Indexer-Defaults alt:** scripts/indexing/index_shadow_to_foundry_iq_and_cosmos.py trägt auf HEAD DEFAULT_SUBSCRIPTION_ID 198c9da7-…/TENANT 10644c50-… (deaktiviert) + decision-record „ersin3“; main hat f0378b3f/fa8d125a (ersin5) + neuen Test test_foundry_iq_cosmos_indexer.py.
2. **P1 — Roter Test auf HEAD:** tests/test_pkg158_execution_contract.py (Zeilen 37/38/84/85/87/88/98) assertet 57.162.26.130/135.222.208.253 als ACTIVE, während scripts/ops/lanpc_graph_mirror_sync.sh:17-18 (beide Bäume identisch) bereits 20.7.147.218/20.84.49.17 enthält → Asserts schlagen fehl. Fix nur auf main (2a3a89a7).
3. **P2 — CI-Pool:** azure-pipelines.yml Default-Pool auf HEAD „Azure Pipelines“ statt „Default“ (Agent shadow-vm2-ersin5-ci läuft E1-live im Pool Default).
4. **Fehlende Dateien auf HEAD:** azure-pipelines-1.yml, azure-pipelines-2.yml (Docker-Build/-Push, trigger:main), elastic/README.md, tests/test_foundry_iq_cosmos_indexer.py.
5. **P3 — Ältere Fassungen:** Clippy-Fixes (graph-projection, context-builder div_ceil), vm_execution_bridge-Test-Hygiene, test_movy_process_supervision, pkg159-Reports, skills.json (+deepbookv3 predict-audit), Cookbook, .aiexclude/.cursorignore/.geminiignore (elastic-Exklusion), test_pkg158_memory_path/test_pkg159_extraction/test_telemetry_resync (Reanchors).

**Keine Funktionsreduktion auf main gegenüber HEAD:** die 29 Deletions sind Alt-Neu-Ersetzungen (IPs/Sub-IDs/Pool).

## 3 Architekturanker — Verifikation (vorhanden / verdrahtet / ausgeführt / reader-belegt)

| Anker | Befund | Zeugen |
|---|---|---|
| F-27: 28 bound local crates | ✅ vorhanden+verdrahtet+reader+E1 | Cargo.toml (27 Members + rust_controller separat); AST-Index bound_in_rust_controller:true = 28 (16 shadow-* + 7 movy_adapter_* + 5 shadow-adapter-*; false: 7 Root/agents); lib.rs:79-89 assert_eq 28; pkg156_prover_activation.rs:332; Reader main.rs:3408/10418/10463/11163; VM1-Unit „F-27 28 crates“ active |
| pub mod monitor; | ✅ | rust_controller/src/lib.rs:21; Test-Guard pkg163_main_helix_closure.rs:374 |
| 10 Movy-Subcommands (VM1) | ✅ E1 ausgeführt | vm_execution_bridge.rs MovySubcommand::ALL [Self;10] + cli_subcommand_tokens; SSH: 4× movy-fuzz@1..4 + 9× op-* + rust-controller + prometheus aktiv |
| VM2 0x ALL Movy (PKG162-R4) | ✅ E1 | SSH: 12 shadow-Units, 0 movy |
| 9 Nonlinear-Solver | 7/9 symbol-+testsicher | search_planner.rs:306–352 (Woodbury-Rang-1, Tropical/Max-Plus, Eisenberg-Noe, Supra-DIIM; Tests 1283–1326); unified_math_prob_core.py:29/30/33/171/646/746 (Woodbury, Eisenberg-Noe, Supra-DIIM, 1-Hodge mit Guards, Gauss-Kopula 2-Witness, Eckhardt-Lee 80-Pkt). „8-Subset-Synergie“ ohne eindeutiges Symbol (P3) |
| 8 Graphen (Kùzu L1/L2/CPG, Neo4j L3, Sophia III, Cognee, Graphnosis, PUMA) | ✅ Code+E1 | §49.5 (Master-Plan:3990+); ladybug_ipc.rs (Kùzu), neo4j_ro.rs, SophiaMissionKey; cognee/graphnosis/puma in 14 Controller-Dateien; VM2 multi-graph-feedback-daemon aktiv; Test-Reader test_worktree_ast_4tables_query.py / test_worktree_to_openclaw_neo4j.py |
| 42 Sui-Pakete / 22 Objects | ✅ exakt | data/knowledge/sui_mainnet_live_registry.json: packages=42, shared_objects=22 (live gezählt); Master-Plan:6724/6790 (Mengen-Trennung) |
| PARALLAX :9002/:9005/:9006 | ✅ E1 | CANONICAL_GRPC_PORT_* + Checkpoint 341905794 im Bridge; VM2 3 Units aktiv |
| Triple-SMT Z3+cvc5+Bitwuzla | ✅ E1 | prover_smt.rs + 11 Dateien; VM2 dual-solver-smt-racer aktiv |
| Kapsel v31.1 @ 0625aec3 | ✅ (dirty, konsistent) | active_pkg PKG-165, source_revision=HEAD; E2=0/E3=0; worktrees-Block hinkt (56d5a0b3, P3) |
| 00-MASTER-INDEX / progress / coordination | ✅ (dirty) | pkg165_t8-Block; 20/20 Doc-Referenzen existieren; current_execution=PKG-165 (PKG-167 offen, P3) |
| implementation_plan#restoration-evidence-contract | ✅ | Zeile 2592 |
| Master-Plan §49.4–§49.6 | ✅ | :3937/:3990/§49.6; Kopf :31 (28/28 Crates, F-27) |
| Aktive Vertrags-Configs ersin5 | ✅ committet | azure-targets.json active_values (f0378b3f/fa8d125a, 20.7.147.218/10.41.1.4, 20.84.49.17/10.40.1.4); system-contracts.json: core_loop=true/full_loop=false |

## 4 VM-Readback (E1, dieses Audits, rc 0/0)

- **VM1 shadow-vm1 (20.7.147.218):** /srv/shadow{build,prod,ref,runs,staging,tools,venvs}; /srv/shadow/prod enthält repo + shadow-env (+ backup-units-20261230T1143Z). 17 shadow-Systemd-Treffer; aktiv/running: movy-fuzz@1..4, op-fuzzone/-replayseed/-test/-tracetx/-staticanalysis/-builddeploy/-exportrepoinfo/-callgraph/-typegraph, rust-controller (F-27), prometheus; otlp-Timer. → **alle 10 Movy-Subcommands live.**
- **VM2 shadow-vm2 (20.84.49.17):** /srv/shadow/prod mit repo, shadow-env, prover_specs. 12 shadow-Treffer, **0 movy**; aktiv: parallax-9002/9005/9006, dual-solver-smt-racer (Z3+cvc5+Bitwuzla), leontief-ucb-loop, multi-graph-feedback-daemon, vm2-static-decompile-loop, prometheus, **ADO-Agent shadow-vm2-ersin5-ci (vsts agent, active running)**; Timer knowdit-rex-ityfuzz/otlp/sui-prover-specs.
- **Delta zur Kapsel:** /srv/shadow/prod/{repo,shadow-env} existieren inzwischen auf beiden VMs — der Kapsel-Gap-Eintrag (T6, Stand 11:33Z) ist überholt/aktualisierungsbedürftig.

## 5 Funde & Prioritäten

| ID | P | Fund (betroffene Bäume) | Aktion |
|---|---|---|---|
| F1 | P1 | Indexer-Defaults auf deaktivierter Subscription/Tenant (nur HEAD; auf main gefixt) | origin/main in Branch mergen, Indexer-Test laufen lassen |
| F2 | P1 | sync_jetson_leontief_cross_node.py defaultet auf gestoppte ersin3-VMs (HEAD **und** main; Kapsel-T6-Gap) | Defaults reanchoren bzw. config-getrieben |
| F3 | P2 | test_pkg158_execution_contract rot auf HEAD (Fix nur main); 7 Testdateien mit alten IP-Refs in beiden Bäumen | Merge + assertiv/historisch klassifizieren |
| F4 | P2 | lokal main 467 hinter origin/main (Protected Reference stale) | Owner: fast-forward |
| F5 | P2 | azure-pipelines.yml Pool-Default „Azure Pipelines“ auf HEAD (Agent läuft in „Default“) | Mit Merge übernehmen |
| F6 | P2 | Config-Historie: alte Sub/IP-Refs in (datierten) Blöcken beider Bäume (azure-targets 14×/19×/26×, environments 7×/12×) | Validator-Test auf active_values erweitern |
| F7 | P3 | Clippy-/Test-Hygiene-Fixes nur auf main (graph-projection, context-builder, bridge) | Mit Merge übernehmen |
| F8 | P3 | Kapsel worktrees.openclaw_active.observed_head=56d5a0b3 veraltet | SSOT-Sync nachziehen |
| F9 | P3 | coordination.json current_execution noch PKG-165; PKG-167 nicht registriert | Beim nächsten Sync eintragen |
| F10 | P3 | 269 untracked (~250 Temp) + %SystemDrive%-Dir; azure-pipelines-1/-2.yml (Boilerplate, trigger:main) DevOps-Registration ungeprüft | .gitignore/Aufräum-Entscheid (Owner); Pipelines verifizieren |
| F11 | P3 | „8-Subset-Synergie“ ohne eindeutiges Symbol (7/9 Solver verifiziert) | Naming/Ort präzisieren |
| F12 | P3 | bicep/shadow-cloud-fabric-hk.* mit ersin2-Referenzen weiterhin getrackt (Kapsel: superseded/dated) | Als superseded markieren oder archivieren |

## 6 E-Level und Grenzen

- **E1 (Zeugen):** eigene SSH-Readbacks VM1/VM2 (rc 0/0, read-only), Git-Ref/Reflog/Diff-Zeugnis, Datei-/Symbol-Zeugnis, Kapsel-/Index-Zeugnis (dirty, PKG-165 T8).
- **E2 = 0, E3 = 0, full_loop_accepted = false** — dieser Audit erhebt **keine** E2/E3-Aussage; es existieren keine Patched-Control-Zeugen in seinem Rahmen. Movy-„Ausführung“-Aussagen sind E1 (Systemd-Units aktiv), nicht E2.
- Grenzen: keine Testausführung (read-only), keine DevOps/GitLab/Sonar-API-Readbacks (nur Datei-/Ref-Zeugnis), Neo4j-RO-MCP lokal derzeit nicht erreichbar (127.0.0.1:17687 refused — LAN-Spiegel-Tunnel), Legacy-Remotes nicht angefasst.

## 7 Empfohlene Reihenfolge

1. origin/main (2a3a89a7) in feat/openclaw-sync mergen/fast-forwarden → deckt F1/F3/F5/F7 und die 4 fehlenden Dateien.
2. F2 (Jetson-Defaults) in beiden Bäumen reanchoren; T6-Abschluss dokumentieren.
3. Owner: lokal main fast-forwarden (F4).
4. F6-Validator-Test (active_values gegen Kapsel-Topologie pinnen).
5. Hygiene F10 (Temp/.gitignore/%SystemDrive%) + Kapsel-/Koordinations-Nachläufe F8/F9; F11/F12 benennen/markieren.

## Anhang — Zeugnis-Kern (gekürzt)

- git rev-parse/for-each-ref/merge-base/rev-list --left-right (HEAD, main, origin|gitlab|azure/main, feat/movy-01-06-integration)
- git diff --name-status/--shortstat/--numstat HEAD origin/main bzw. main HEAD; git log HEAD..origin/main (12)
- git grep nach basar.ersin2 / azure-basarersin2-0756 / ersin3 / alten+neuen VM-IPs (HEAD + origin/main)
- Select-String/Get-Content: implementation_plan.md, 00-MASTER-ARCHITECTURE-PLAN.md, Cargo.toml, lanpc_graph_mirror_sync.sh, sync_jetson_leontief_cross_node.py, vm_execution_bridge.rs (MovySubcommand), unified_math_prob_core.py, search_planner.rs, Kapsel/AST-Index/00-MASTER-INDEX/coordination/progress/config/*.json, data/knowledge/sui_mainnet_live_registry.json
- ssh (BatchMode, ConnectTimeout 8): hostname, ls /srv/shadow{,/prod}, systemctl list-units --no-pager (VM1 20.7.147.218, VM2 20.84.49.17)

*Report: docs/reports/2026-12-30-pkg167-git-architecture-audit.{json,md} · Agent shadow-indexer · 2026-12-30T12:17:15.784Z*
