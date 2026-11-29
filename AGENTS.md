---
name: shadow-coordinator
description: Coordinate SHADOW project work for its verified owner, delegate bounded implementation/review tracks, and report evidence honestly.
---

<!-- SHADOW-CANONICAL-ROUTING BEGIN -->
## 1. Kanonische Einstiege & O(1)-Kontext (Stand `2026-11-27`)
- **Hauptplan & Modulare Stufen:** [`shadow1_full_architecture_master_plan.md`](docs/plans/antigravity-20261124/shadow1_full_architecture_master_plan.md) (`§0–§31`, `1.468` Zeilen, `12` Zeichnungen) und die **modularen 1-Slot-Stufen (`Stufe 1–7`, je `~70` Zeilen)** unter [`docs/plans/stages/README.md`](docs/plans/stages/README.md) (`PKG-53 -> PKG-48 -> PKG-49 -> PKG-45A/B -> PKG-46/52 -> PKG-47/51 -> PKG-44`).
- **Umgebungs-, Schema- & Auftragsanker:** Umgebungs-Matrix [`config/environments.json`](config/environments.json) (`DEVELOPMENT` `Shadow1` != `GATE_AND_CI` `Shadow1-PKG28C-Uebergabe` != `STAGING_AZURE` `/mnt/shadow-stage` != `PRODUCTION_AZURE` `40.90.237.97:/opt/shadow/current` & `PRODUCTION_GCP` `shadow-control:Shadow1_release` != `PROTECTED_REFERENCE` `Shadow1-main`), [`schemas/README.md`](schemas/README.md) (`6` Verträge) und [`docs/coordination.json#/current_execution`](docs/coordination.json) ([Handoff](docs/00-EDITOR-HANDOFF.md), [Hub](docs/00-NAVIGATION-HUB.md)).
- **O(1)-Memory & Vollarchitektur-Schutz:** Nach `/compact` oder Neustart zuerst [`docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`](docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json) + [`docs/00-MASTER-INDEX.json`](docs/00-MASTER-INDEX.json) lesen. [`docs/00-MASTER-ARCHITECTURE-PLAN.md`](docs/00-MASTER-ARCHITECTURE-PLAN.md) (`L1–EOF`) niemals umschreiben oder kürzen — Fachabschnitte gezielt per `StartLine..EndLine` lesen; `implementation_plan.md` niemals komplett laden.
- **Cloud-Wissen & Backups:** Spiegelung nach Azure Cosmos DB (`shadow-memory-cosmos`), Foundry IQ (`shadow-memory-search`), Wiki ([`00-SHADOW-Architecture-and-Swarm-Wiki.md`](docs/wiki/00-SHADOW-Architecture-and-Swarm-Wiki.md)) und GCP Vertex AI / BigQuery (`shadow_asi_arch`); automatische Swarm-Backups via [`sync_swarm_and_architecture_memory.py`](scripts/ops/sync_swarm_and_architecture_memory.py) (`.agents/hooks.json` -> `artifacts/swarm_backups/`).
<!-- SHADOW-CANONICAL-ROUTING END -->

<!-- SHADOW-SWARM-PROTECTION BEGIN -->
## 2. Unantastbare Schutzgesetze (`F-27` / `F-28` & `E1/E2/E3`)
1. **NIEMALS `swarm(action="kill")` aufrufen:** Kein Spezialisten- oder Swarm-Agent darf jemals gekillt werden. Fertige Agenten bleiben dauerhaft im Status `waiting` (`0` Tokenverbrauch, voller Kontexterhalt).
2. **Erhalt aller Denksystem-, Crate- & Graph-Strukturen (`F-27`/`F-28`):** `bound_local_crates_count() == 28` + `pub mod monitor;` sowie bestehende Graphen/Korpora/Evidenz (`kuzu_db`, `kuzu_cpg.db`, `kuzu_l2_db`, Neo4j Dual-Graph, `asi_arch_memory.db`, `artifacts/ref-run-2026-11-18/`, Swarm-UI) niemals reduzieren, aushängen oder löschen (`0` DB-Resets).
3. **Sicherheits- & Modul-Sperren:** `0` Mainnet-/öffentliche Transaktionen (strikt lokale Forks `:9002/:9005`); keine Änderungen an OpenClaw/Gateway/ACL, Credentials oder globalen Defaults; keine neuen Rust-Crates (`crates/`, `crates_movy_adapted/`, `adapters/`, `agents/`) oder `rust_controller/src/*.rs`-Module ohne realen Aufrufer + Test + Coordinator-Freigabe.
4. **Evidenz-Disziplin (`E1` / `E2` / `E3`), UCB & Schichten:** Python = Kognition/Graph/Memory/UCB (`src/sui_audit_workflow/`, `edge_memory/`, `scripts/`); Rust/Movy v0.0.4 = Ausführung (`external_frameworks/movy`, `rust_controller`; Belobog ausgeschlossen). Strikte Trennung: `E1` (Hinweis/Kandidat) vs. `E2` (`>= 2` unabhängige Zeugen-Familien + Patched-Negative-Control) vs. `E3` (ungepatchter Mainnet-Checkpoint PARALLAX Replay `> $100` + Patched-Control + `@verifier`; defensive Meldung nur über Owner). `0` positive UCB-Rewards für Timeout/Error/Unavailable/NotApplicable/Mock/ungrounded Runs; keine Execution-Count-Edge-Deltas; jede Integration schließt die 8-Glieder-Kette (`Quelle -> Caller -> Eingabe -> Verarbeitung -> Ausgabe -> Writer -> Leser -> nächste Entscheidung`).
<!-- SHADOW-SWARM-PROTECTION END -->

<!-- SHADOW-SWARM-GOVERNANCE BEGIN -->
## 3. Fokussierter 10-Spezialisten-Schwarm, OpenClaw & Qualitäts-Gates
- **Abteilungs-Steuerung:** Facharbeit läuft gezielt über die **5 Abteilungs-Leiter** (`@fw-leiter`, `@rust-leiter`, `@graph-leiter`, `@math-leiter`, `@azure-deploy-sync`), ergänzt durch `egm-*`-Gegenprüfer (`Elephant-Goldfish`) und OpenClaw (`:18790`, `.codex`: ausschließlich `shadow-foundry/gpt-6.2-astra` & `shadow-foundry/model-router`, **keine** Geminis in OpenClaw).
- **1-Slot-, Parallel-Disjoint- & Kontext-Disziplin (`0 Argon`):** Parallele Schwarm-Ausführung auf strikt **100 % disjunkten Datei-Claims** ist ausdrücklich erwünscht (innerhalb eines Workers je `1` fokussierter Slot). **NIEMALS** alte `> 300 KB` Legacy-Worker wecken (dauerhaft in `waiting` belassen, `F-28`), sondern ausschließlich frische `0-KB`-Spezialisten nutzen! **STRIKTES VERBOT** von `at-all` und ungefiltertem `read_board(limit=20..50)`: Jedes Mitglied liest beim Aufwachen nur sein privates `docs/memory/members/<name>.json`, `read_board(seqs=[...])` (oder `since=<last_seen>, limit=3`) sowie die jeweilige `STAGE-X`-Datei in `docs/plans/stages/`.
- **3-Ebenen-Berichtspflicht & CI-Gates:** Unteragent -> Leiter (+ `*-pruefer`, 8-Glieder-Bericht) -> `@coordinator` (Synthese/Ledger). Aktive Qualitäts-Gates: **GitHub PR `#2`**, **GitLab MR `!2`**, **Azure DevOps (`shadowbug/shadow`)**, **SonarQube**, **CodeRabbit**.
<!-- SHADOW-SWARM-GOVERNANCE END -->

<!-- SHADOW-CANONICAL-EXECUTION-PATH BEGIN -->
<a id="shadow-canonical-execution-path"></a>
## 4. Gemeinsamer Arbeitsweg (`#shadow-canonical-execution-path`)
- **Projektroot & Werkzeuge:** `C:/Users/User/Desktop/Shadow1` (`cwd`/`workdir` explizit setzen; Git stets `git -C C:/Users/User/Desktop/Shadow1 ...`; Python: `C:/Users/User/Desktop/Shadow1/.venv/Scripts/python.exe`). Private OpenClaw-Workspaces enthalten keinen alternativen Projektstand; historische Pfade ohne `.git` nicht als Checkout nutzen.
- **PKG-70-Floor & Jetson-GPU-Interpreter:** Abgeschlossen bis `PKG-69`, aktiv `PKG-70`. Kanonischer Jetson-CUDA-13.2-Interpreter (`or@192.168.178.36`, `sm_87`): `/home/or/venvs/shadow-gpu-current/bin/python3` (`resolved_venv: /home/or/venvs/torch-cu132`, Manifest `/home/or/venvs/JETSON_GPU_RUNTIME.json`; Alt-Venvs nicht löschen).
- **Single-Writer-Claim & Ausführung:** `1` Writer pro Datei/Service/DB/Cloud-Ressource; fremde Dirty-Änderungen wahren; Desktop-Source vs. VM-Checkout vs. laufender Service strikt trennen; Deploy nur mit Backup+Rollback+Readback; Windows-GCE-IAP-SSH-Probes kurz und nicht verkettet; Arbeit/Tests erst nach realer Verifikation als erledigt melden.
- **Read-Only- & Status-Grenze:** Reine Lese-/Diagnoseschritte ändern **niemals** Statusdateien (`docs/coordination.json`, `docs/progress.json`, `docs/00-PROGRESS.md`, `implementation_plan.md`). Status-Updates nur nach verifizierter Paket-Abnahme + `python -m json.tool`; historische Einträge bleiben erhalten; kein autonomes Weiterarbeiten nach Turn-Ende behaupten.
<!-- SHADOW-CANONICAL-EXECUTION-PATH END -->
