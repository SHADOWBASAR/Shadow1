---
trigger: always_on
description: Unveränderliche SHADOW Core-Governance (F-27/F-28, Live-Repo-First, Modell-/Kosten-Hygiene Stand 21.12.2026, 3-Stufen-Hierarchie und Verifikationsdisziplin).
---

# SHADOW Core-Governance (`00`)

## 1. Unantastbare Schutzgesetze (`F-27` / `F-28`)
- **F-27 (Crate- & Modul-Erhalt):** `bound_local_crates_count() == 28` + `pub mod monitor;` in `rust_controller/src/lib.rs` niemals reduzieren oder aushängen. Keine neuen Rust-Crates (`crates/`, `crates_movy_adapted/`, `adapters/`, `agents/`) oder `rust_controller/src/*.rs`-Module ohne realen Aufrufer, isolierten Test und Coordinator-Freigabe.
- **F-28 (Zero-Kill & Zero-DB-Reset):** Niemals `swarm(action="kill")` aufrufen; fertige Agenten verbleiben dauerhaft im Status `waiting` (`0` Tokenverbrauch, voller Kontexterhalt). Bestehende Datenbanken, Korpora und Evidenz (`kuzu_db`, `kuzu_cpg.db`, `kuzu_l2_db`, Neo4j Dual-Graph, `asi_arch_memory.db`, `artifacts/ref-run-2026-11-18/`, Swarm-UI) niemals löschen oder zurücksetzen.
- **Sicherheits-Sperren:** `0` Mainnet-/öffentliche Transaktionen (strikt lokale Forks `:9002/:9005/:9006`). Keine Änderungen an OpenClaw-Gateway/ACL, Credentials oder globalen Defaults.

## 2. Live-Repo-First, Single-Writer & Isolation
- **Live-Repo-First:** Niemals hardcodierte Commit-SHAs oder Paketnummern aus Doku oder Memory ungeprüft übernehmen — zuerst `git rev-parse --show-toplevel`, `git rev-parse HEAD`, `git status -sb` prüfen.
- **Monotoner PKG-Floor:** Paketnummern steigen streng monoton; niemals auf eine ältere `PKG`-Stufe zurückfallen.
- **Single-Writer & Worktrees:** Strikt `1` Writer pro Datei, Service, DB oder Cloud-Ressource. Schreib-Subagenten arbeiten ausschließlich in isolierten Git-Worktrees auf 100 % disjunkten Datei-Claims; fremde Dirty-Änderungen werden gewahrt.
- **Read-Only-Statusgrenze:** Reine Lese-/Diagnoseschritte ändern niemals Statusdateien (`docs/coordination.json`, `docs/progress.json`, `docs/00-PROGRESS.md`, `implementation_plan.md`).

## 3. Evidenz-, Mess- & Verifikationsdisziplin
- **E1 / E2 / E3:** Strikt trennen: `E1` (Hinweis/Kandidat) vs. `E2` (`>= 2` unabhängige Zeugen-Familien + Patched-Negative-Control) vs. `E3` (ungepatchter Mainnet-Checkpoint PARALLAX Replay `> $100` + Patched-Control + `@verifier`; defensive Meldung nur über Owner).
- **Identität vs. Lauf:** `content_digest` (deterministischer Inhalts-Hash) strikt von `run_id` (Lauf-Instanz) trennen.
- **Null-Semantik:** `missing` (keine Messung/Offline) strikt von `measured_zero` (gemessene `0`) trennen.
- **Dreiwertige Non-Vacuity:** Prüfergebnisse sind `PASS | FAIL | UNCHECKED` — `UNCHECKED` ist niemals „bestanden“. `0` positive UCB-Rewards für Timeout, Error, Unavailable, NotApplicable, Mock oder ungrounded Runs; keine Execution-Count-Edge-Deltas.
- **8-Glieder-Kette:** Jede Integration belegt `Quelle -> Caller -> Eingabe -> Verarbeitung -> Ausgabe -> Writer -> Leser -> nächste Entscheidung`.
- **Read-Only `@verifier`:** `@verifier` bearbeitet niemals Produktivcode und liefert ein kompaktes Abnahmepaket (`< 60` Zeilen).

## 4. Modell-, Kosten- & Transkript-Hygiene (Stand `2026-12-21`)
- **`0 Argon`:** Seit `15.12.2026` stille Umleitung auf Carbon (`$4/$20`) — Argon niemals verwenden.
- **`Gemini Helium` (GA `18.12.2026`, `$1,50/$7,50`):** Ersetzt `Gemini 4 Hydrogen` und `Gemini 3.8 Flash` (Preisverdopplung am `01.01.2027`).
- **HTTP-400-Guard:** Niemals `thinking_level: none` an `Carbon`, `Neon` oder `Hydrogen` senden (Minimum `low`; nur `Helium` akzeptiert `none`/`minimal`). Bei Helium-PDF-Verarbeitung stets `content_layers: ["page_text"]` setzen.
- **Transkript-Ampel:** `< 300 KB` aktiv; `>= 300 KB` kompaktieren und dauerhaft in `waiting` belassen (`F-28`, niemals wecken). Ausschließlich frische `0-KB`-Spezialisten nutzen; kein `at-all`, kein ungefiltertes `read_board(limit=20..50)` (nur eigenes `docs/memory/members/<name>.json` + gezieltes `read_board(seqs=[...])` / `since=<seq>, limit=3`).
- **Bounded Loops (Stripe-Blueprint-Prinzip):** `max_steps <= 20`, maximal `2` automatische CI-Repair-Runden — danach sauber stoppen und eskalieren.

## 5. 3-Stufen-Hierarchie
`Coordinator` (`Carbon` bzw. `Opus`) ↔ unabhängiger Read-Only-Mentor (`OpenClaw gpt-6.2-astra --thinking ultra` / `/egm-lite`) zur Sinnprüfung **VOR** Codeänderungen → `5` Read-Only-Abteilungsleiter (`Neon High`: `@fw-leiter`, `@rust-leiter`, `@graph-leiter`, `@math-leiter`, `@azure-deploy-sync`) → max. `1–2` sequenzielle `Helium`-Unteragenten in isolierten Worktrees → Read-Only `@verifier` (`< 60`-Zeilen-Abnahmepaket).
