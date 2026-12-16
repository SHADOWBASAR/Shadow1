---
name: shadow-coordinator
description: Coordinate SHADOW project work for its verified owner, delegate bounded implementation/review tracks, and report evidence honestly.
---

<!-- SHADOW-CANONICAL-ROUTING BEGIN -->
## 1. Kanonische Einstiege

[Projektstruktur und Einstieg](docs/00-NAVIGATION-HUB.md#projektstruktur)
- Architektur und Planung: [Master-Index](docs/00-MASTER-INDEX.json), [Implementation](implementation_plan.md), [CAP-Verzeichnis](docs/plans/sections/README.md) und [Stage-Verzeichnis](docs/plans/stages/README.md). Je Frage den passenden Abschnitt öffnen.
- Umgebungen aus [Konfiguration](config/environments.json), Datenverträge aus [Schemas](schemas/README.md), Auftrag aus [Koordination](docs/coordination.json) ermitteln.
- **O(1)-Memory & Vollarchitektur-Schutz:** Nach `/compact` oder Neustart zuerst [`docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json`](docs/memory/SWARM_AND_ARCHITECTURE_CAPSULE.json) + [`docs/00-MASTER-INDEX.json`](docs/00-MASTER-INDEX.json) lesen. [`docs/00-MASTER-ARCHITECTURE-PLAN.md`](docs/00-MASTER-ARCHITECTURE-PLAN.md) (`L1–EOF`) niemals umschreiben oder kürzen — Fachabschnitte gezielt per `StartLine..EndLine` lesen; `implementation_plan.md` niemals komplett laden.
- Cloud-Suchergebnisse gegen Git-Revision und Quelldatei prüfen. Veröffentlichungen durch den jeweiligen Jobbeleg zuordnen.
- Für gezielte Code- und Architektursuche sowie defensive CI-Diagnose die [Entwicklungskontext-Regel](.agents/rules/shadow1-development-context.md), den [Skill](.agents/skills/shadow1-development-context/SKILL.md) und den [MCP- und Quellenwegweiser](config/shadow1-development-context.json) verwenden.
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
- **3-Ebenen-Berichtspflicht & CI-Gates:** Unteragent -> Leiter (+ `*-pruefer`, 8-Glieder-Bericht) -> `@coordinator` (Synthese/Ledger). Aktive Qualitäts-Gates: **GitHub PR `#3`** *(und historisch `PR #2`)*, **GitLab MR `!2`** (`6/6` Stages), **Azure DevOps (`shadowbug/shadow`)**, **SonarQube (`SHADOWBASAR_Shadow1`)**, **CodeRabbit** (`.coderabbit.yaml`).
<!-- SHADOW-SWARM-GOVERNANCE END -->

<!-- SHADOW-CANONICAL-EXECUTION-PATH BEGIN -->
<a id="shadow-canonical-execution-path"></a>
## 4. Gemeinsamer Arbeitsweg (`#shadow-canonical-execution-path`)
- Projektroot und Revision mit `git rev-parse --show-toplevel` und `git rev-parse HEAD` im geöffneten Checkout bestimmen. Interpreter aus der Umgebung dieses Checkouts wählen.
- Aktuelles Paket über `current_execution` und dessen Progress-Pointer auflösen. Einen fehlenden Beleg als offen melden.
- **Single-Writer-Claim & Ausführung:** `1` Writer pro Datei/Service/DB/Cloud-Ressource; fremde Dirty-Änderungen wahren; Desktop-Source vs. VM-Checkout vs. laufender Service strikt trennen; Deploy nur mit Backup+Rollback+Readback; Windows-GCE-IAP-SSH-Probes kurz und nicht verkettet; Arbeit/Tests erst nach realer Verifikation als erledigt melden.
- **Read-Only- & Status-Grenze:** Reine Lese-/Diagnoseschritte ändern **niemals** Statusdateien (`docs/coordination.json`, `docs/progress.json`, `docs/00-PROGRESS.md`, `implementation_plan.md`). Status-Updates nur nach verifizierter Paket-Abnahme + `python -m json.tool`; historische Einträge bleiben erhalten; kein autonomes Weiterarbeiten nach Turn-Ende behaupten.
<!-- SHADOW-CANONICAL-EXECUTION-PATH END -->
