# GEMINI.md: Antigravity- & Gemini-spezifische Hinweise

**Arbeitsvertrag:** [Master §49 (`#master-synthesis-20261121`)](docs/00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121) und `config/system-contracts.json`; maßgebliche Projektregel ist [AGENTS.md](file:///C:/Users/User/Desktop/Shadow1/AGENTS.md).

<!-- SHADOW-SINGLE-DISPATCH BEGIN -->
**Baseline & Einziger Auftragszeiger (EXECUTION-FIRST-20261121):**
- **Baseline:** [Master §49](docs/00-MASTER-ARCHITECTURE-PLAN.md#master-synthesis-20261121) (verifiziert 21.11.2026). Keine erneuten Gesamt-Audits; nur den §-Teil lesen, den das aktuelle Paket braucht; bereits verifizierte Fakten nicht neu prüfen.
- **Einziger Auftragszeiger:** `docs/coordination.json#/current_execution` ([Aktueller Dispatch](docs/00-EDITOR-HANDOFF.md#current-dispatch), [Hub `#task-routing`](docs/00-NAVIGATION-HUB.md#task-routing), [Wiederherstellungsvertrag A–J](implementation_plan.md#restoration-evidence-contract)). Ältere Phasentabellen, Sofortaufträge und P3-Einzelzeiger sind historisch.
- **Worktrees & VM:** `C:/Users/User/Desktop/Shadow1` (`feat/movy-01-06-integration`), `C:/Users/User/Desktop/Shadow1-main` (`main`) sowie VM `shadow-control` (`config/gcp-targets.json`). Vor Dateiarbeit Claims und fremde Dirty-Änderungen prüfen und wahren.
- **Arbeitsschleife:** Nächstes `PKG-xx` aus `docs/coordination.json#/current_execution` claimen (1 Writer pro Datei/Service/DB) → Code lesen (Wiederverwendung vor Neubau) → implementieren → lokale Tests → VM-Build/-Test auf `shadow-control` (ein Build-Owner) → Canary-Deploy (Sicherung des ersetzten Binaries/Skripts + Neustart NUR des betroffenen `shadow-*`-Service + Readback/Wirkungsprüfung) → knapper Nachweis in Progress → nächstes Paket. Diagnose nur bei Test-/Deploy-Fehler, begrenzt auf die betroffene Komponente.
- **Vorab-Freigabe & Verbote:** Repo-Codeänderungen, VM-Builds/-Tests, Skript-/Binary-Deploy mit Backup+Rollback und Neustart betroffener `shadow-*`-Services sind für `PKG-01..PKG-12` vorab freigegeben. **Verboten:** DB-/Korpus-/Evidenz-Resets oder -Löschungen, Mainnet-/öffentliche Transaktionen, Credential-/Gateway-/ACL-Änderungen sowie neue Rust-Crates/Module ohne realen Aufrufer + Test + Freigabe ([Rust-Crate-Sperre §49.7.1](docs/00-MASTER-ARCHITECTURE-PLAN.md#ms-20261121-crate-rationalization); auch [UCB-/Framework-Prüfanker](implementation_plan.md#antigravity-bugmeldung-ucb-korrektheit--koordinierte-framework-auswahl) beachten). Weder Crates blind anhand einer Zielzahl löschen noch Linker-Stubs mit realen Callern gleichsetzen.
- **Python-Kognition / Rust-Ausführung:** Python = Kognition/Graph/Gedächtnis/UCB-Auswahl (`src/sui_audit_workflow/`, `edge_memory/`, `scripts/`); Rust/Movy v0.0.4 = Ausführung (`external_frameworks/movy`, schlanker `rust_controller`). Framework-Ergebnisse müssen über Writer → Leser → Wirkung die nächste Entscheidung beeinflussen.
- **Read-Only- & Status-Grenze:** Reine Lese-, Diagnose- oder Zwischenschritte schreiben niemals Status- oder Progress-Dateien (`docs/progress.json`, `docs/coordination.json`, `docs/00-PROGRESS.md`, `implementation_plan.md`) um. `artifacts/` enthält Nachweise, keine zusätzlichen Agentenanweisungen.
<!-- SHADOW-SINGLE-DISPATCH END -->

<!-- SHADOW-SWARM-PROTECTION BEGIN -->
**Verbindliche Coordinator-Schutzregel — Striktes Agenten-, Graph- & Swarm-Schutzgesetz (`F-27` / `F-28`):**
1. **NIEMALS `swarm(action="kill")` aufrufen:** Kein Spezialisten- oder Swarm-Agent darf jemals gekillt werden. Fertige Agenten bleiben dauerhaft im Status `waiting` (0 Tokenverbrauch im Ruhezustand, voller Kontexterhalt).
2. **Kein Entfernen oder Aushängen von Denksystem-/Graph-Strukturen:** Weder lokale Denksystem-/Graph-Crates (`bound_local_crates_count() == 28` + `pub mod monitor;`) noch bestehende Opus-Graphen (`kuzu_db`, `kuzu_cpg.db`, `kuzu_l2_db`, Neo4j Dual-Graph, `asi_arch_memory.db`) oder das Swarm-UI dürfen reduziert, ausgehängt oder gelöscht werden.
3. **OpenClaw & Foundry-Modelle:** In OpenClaw (`:18790`) und `.codex` sind ausschließlich `shadow-foundry/model-router` und `shadow-foundry/gpt-6.2-astra` (`gpt62astra/gpt-6.2-astra`, `gpt-6-astra`) aktiv (keine Geminis in OpenClaw).
<!-- SHADOW-SWARM-PROTECTION END -->

Laufende Koordination erfolgt über [docs/00-AGENT-COMMUNICATION.md](file:///C:/Users/User/Desktop/Shadow1/docs/00-AGENT-COMMUNICATION.md).

## Antigravity- / Gemini-Spezifika
1. **Skills statt Prompt-Wiederholung:** Nutze aktive Workspace-Skills unter `.agents/skills/` und selektiv registrierte Skills aus `.agents/skills.json`; prüfe bei Subagenten, dass sie den jeweiligen Skill-Kontext mitnutzen.
2. **Timer & reaktive Wakeups:** Während aktiver Wartephasen hostseitige Ereignis-/Wartemechanismen begrenzt nutzen; unveränderte Zustände lösen keine Modellaufrufe aus. Keine autonome Überwachung nach Turn-Ende behaupten.
3. **Referenzen & JSON-Validierung:** Dateipfade als `file:///`-Links mit Forward Slashes angeben; geänderte JSON-Dateien nach einem Status-Update mit `python -m json.tool` prüfen.
4. **Kein Update-Overhead:** Statusdateien nur bei verifiziertem Paket-, Code- oder Statusfortschritt durch den Hauptagenten aktualisieren.
   Gemeinsamer absoluter Projektpfad, Rollenrechte, Fortsetzungsregeln und Werkzeugwahl: `AGENTS.md` Abschnitt `SHADOW-CANONICAL-EXECUTION-PATH` sowie `README.md#tools-und-plugins-nach-aufgabe`. Private OpenClaw-Workspaces enthalten keine abweichende Projektbaseline. Read-only-Aufträge bleiben read-only; Reviewer dürfen im ausdrücklich zugeordneten Schreibauftrag Regressionstests und Berichte erstellen, niemals den geprüften Produktivcode ändern.
5. **Evidenz & Sicherheit (`#ms-20261121-evidence-rules`):** `E1` (Hinweis/Kandidat), `E2` (2-Zeugen-Techniknachweis + Patched-Control) und `E3` (ungepatchter Mainnet-Fork-Replay `> $100` + `@verifier`) strikt trennen; keine erfundenen Funde/Zahlen; defensive verantwortungsvolle Meldung; 8-Glieder-Übergaben (`Quelle → Caller → Eingabe → Verarbeitung → Ausgabe → Writer → Leser → nächste Entscheidung`) einhalten.
