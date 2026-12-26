# PKG-154 — finaler Source- und Übergabebericht

**Datum:** 2026-12-26 (UTC 02:45)
**Branch:** `feat/openclaw-sync`
**Source-Commit:** `9e9b6c15c28041b55689bad42ac714f238996137`
**Commit-Titel:** `feat(pkg154): unify combinations, component tests, ci/sonar gate and arm fixes`
**Remote-Readback:** `origin/feat/openclaw-sync` zeigt exakt auf denselben SHA.
**Review-Härtungs-Commit:** `d0e5118c7937df939e92ff6f7a57e3d5144d9c24` (22-Dateien-Restfix, remote ebenfalls zurückgelesen).
**Finaler Supervisor-/CI-Fix:** `795f858ac49e917d7dcb47bbca1dac3df581fc7f` (5 Dateien, remote ebenfalls zurückgelesen).
**Finale SSOT-Revision:** `5986d704c755b9b32a6b25c8f1b7b80e3b566103` (remote ebenfalls zurückgelesen).

## Umfang und Umsetzung

Der Commit enthält exakt 29 Allowlist-Dateien (28 geänderte tracked Dateien und den neuen PKG-154-Komponententest). Scratch-/Temp-Artefakte wurden nicht aufgenommen. Die sechs disjunkten Tracks sind integriert:

- CI/Sonar-Preflight ist fail-closed bei fehlender Konfiguration.
- Movy-/Non-Fuzz-Flags, Triple-SMT mit Bitwuzla-Telemetrie und Legacy-`race_smt2`-Kompatibilität sind verdrahtet; Bitwuzla-only erzeugt keine Z3/cvc5-Evidenz, SHM-Witnesses oder E2-Hochstufung.
- Atlas projiziert reale Outcomes ohne stillen Fallback; `NoWitness`, `NO-WITNESS` und `CalibrationOnly` werden auch bei täuschendem E2-/Verified-Feld ausgeschlossen.
- Ladybug-Readback ist read-only und fail-closed; Lock-Retries und `failed_closed_concurrent_writer` werden bis in die finale Summary propagiert.
- Leontief-/Event-Feedback, Rust-Arme und Telemetrie sind mit Regressionstests abgesichert.
- Alle aktiven Revela-`.mv`-Pfade verwenden `--bytecode`; Knowdit-Fallback verlangt exaktes Schema, RFC-3339-Frische sowie erwartete Generations-/Digest-Gleichheit.

## Review-Härtung nach dem Source-Commit

Die nachgelagerte Review hat die tatsächlich installierte CLI geprüft und die Source-Verträge weiter gehärtet:

- VM1 und VM2 liefern mit `revela 1.0.0 --help` ausschließlich `-b/--bytecode <FILES>`; alle aktiven Pfade verwenden daher jetzt `--bytecode`, nicht `--bytecode-file`. Leere und whitespace-only Ausgaben werden in allen Revela-Pfaden abgelehnt.
- Atlas akzeptiert E2/E3 nur aus deklarierten Feldwerten und schließt Kalibrierungs-/Mock-Flags sowie NoWitness aus; JSONL wird mit Outcome-Limit gestreamt.
- Economic-Sentinelwerte bleiben bei `ON MATCH` erhalten, Economic-Fehler bleiben Subfehler ohne Verlust des Dual-Graph-Ergebnisses, und Ladybug-Publikation stoppt bei Schreibsperre ohne Ersatz der letzten vollständigen Generation.
- Seed-Provenienz verwendet ausschließlich explizite Wurzel-/Eintragsmetadaten mit UND-Vorrang für aktuelle Vorkommen; nur `NOT_FOUND` ist `missing`.
- Leontief-Prior-Publisher und Feedback-Attach verwenden eine gemeinsame Writer-Sperre. W11 nutzt `shlex.join` und einen einzigen `Discovery && Normaltest`-Pool-Befehl mit stufensensitiven Supervisor-Ankern und deduplizierter Worker-Zählung; W10 bleibt deklarativ ohne erfundenen PTB-Pfad.
- ProverSmtRunner akzeptiert nur mindestens einen erfolgreichen Revela-Lauf mit nichtleerem stdout; Spawn-, Nicht-Zero-, Leer- und Cap-Fallback-Fälle schlagen fehl.

Die finale unabhängige Review `fa0791e6-48f0-4876-941c-51713144c440` ist **PASS ohne Restblocker**. CodeRabbit auf dem finalen Restfix-Diff meldet **findings=0**. Die finale Gesamtmatrix inklusive Supervisor umfasst **317 passed, 1 skipped**; ProverSmtRunner/Revela jeweils **6/6**, vollständige Rust-Tests **Exit 0** und Static-Decompile **120 passed**. Die letzte Legacy-/Anchor-Review `05f08fb7-e724-4e0a-9532-32eea3d5ed2e` ist ebenfalls **PASS**, CodeRabbit nach dem Legacy-Fix weiterhin **findings=0**.

## Nachweise

| Prüfung | Ergebnis |
|---|---|
| PKG-154-Komponententest inkl. finaler Ladybug-Summary | **29 passed** |
| Fokussierte Atlas-/Revela-Verträge | **45 passed, 1 skipped** |
| Revela-Bridge/Hydration/Matrix | **31 passed** |
| Solver + PKG-153/154 nach Legacy-/Triple-Fix | **41 passed** |
| Vollständige Dual-Solver-/Formal-Suiten | **16 passed** |
| Ladybug-/PKG-154-Regression | **41 passed, 1 skipped** |
| Rust `cargo test --tests --locked --offline -j2` | **Exit 0** |
| Rust `cargo check --tests --locked --offline -j2` | **Exit 0** |
| Capability-Trace-Validator | **Exit 0** |
| `gitops_guard.py check-protection` / `check-staged` | **Exit 0; 28 lokale Crates + `pub mod monitor;`** |
| Sonar Secrets auf dem staged Scope | **0 Befunde, Exit 0** |
| Unabhängige Abschlussreview `01243bb2-eb84-45de-9acf-ac31845c075e` | **PASS, keine Restblocker** |

Die breite lokale CI-Dateiliste wurde zusätzlich ausgeführt: Vier Dateien konnten wegen fehlender Host-Abhängigkeiten (`mcp`, `yaml`, `opentelemetry.sdk`) nicht gesammelt werden. In den übrigen 59 Dateien wurden **598 passed, 20 failed, 8 skipped, 5 deselected, 23 subtests passed** gemeldet. Die vier darunter befindlichen Solver-/Parallelfehler wurden anschließend real behoben und sind in den oben genannten fokussierten Suiten grün; die übrigen Fehler betreffen unveränderte Pfade bzw. fehlende optionale Host-Abhängigkeiten und werden nicht als PKG-154-Abnahme verdeckt. Der PowerShell-Wrapper dieses breiten Laufs maskierte den pytest-Exitcode; daher wird daraus kein grüner Gesamt-Exit abgeleitet.

GitHub CI `51885697616` ist inzwischen **failure** (`666 passed, 12 failed, 9 skipped, 5 deselected`); der Clean Index Gate `51885697623` ist **success**. Ein gezielter Detached-Parent-Vergleich mit `134f2370` über dieselben zwölf CI-Ziele ergab PKG-153B `7 failed, 6 passed` versus PKG-154 `6 failed, 7 passed`; kein neuer Fehler in dieser Vergleichsmenge, und der Leontief-Fehler ist behoben. Die verbleibenden CI-Fehler sind als Basis-/Umgebungs- und Altvertragsprobleme separat offen, nicht als grüne PKG-154-Abnahme.

CodeRabbit wurde zunächst mit einem WebSocket-Abbruch und anschließend mit vollständigem Review ausgeführt. Der finale Restfix-Lauf meldet **findings=0**. Die unabhängige Review `fa0791e6-48f0-4876-941c-51713144c440` bestätigt ebenfalls **PASS ohne Restblocker**.

## Laufzeit- und Evidenzgrenze

- **Kein PKG-154-Deployment** auf VM1, VM2 oder Jetson; keine PKG-154-Prozesshashes oder Reader-Receipts.
- Produktive VM-Belege bleiben PKG-153B zugeordnet und werden nicht auf diesen Source-Commit übertragen.
- **E2=0, E3=0, full_loop_accepted=false**; keine wirtschaftliche Abnahme.
- **0 Mainnet-Transaktionen**, keine DB-/Graph-/Korpus-Resets, keine Gateway-/ACL-/Credential-Änderungen.
- `_blend_jetson_priors_arrow()` blieb unverändert; F-27/F-28 blieben erhalten.

## Nächster kontrollierter Schritt

Ein separater Rollout benötigt Backup/Rollback, Kapazitätscheck, betroffenen Service-Scope sowie Gast-/Prozesshash-/Reader-Readback. Die abgeschlossenen GitHub-Läufe sind `51885697616` (CI failure, Python-Alt-/Umgebungsfehler) und `51885697623` (Clean Index success). Für die finale SSOT-Revision ist `51896633466` mit **679 passed und nur den 12 bereits dokumentierten Alt-/Umgebungsfehlern** abgeschlossen; `51896633326` (Clean Index) ist **success**. Die zuvor neu aufgetretenen Supervisor-, Bitwuzla- und VM2-Fehler sind nicht mehr enthalten. Fehlende lokale Python-Abhängigkeiten und die verbleibenden breiten Altfehler sind separat von der PKG-154-Source-Abnahme zu behandeln.

```mermaid
flowchart LR
  SRC["PKG-154 Source 9e9b6c15"] --> TEST["Fokussierte Tests + Rust + F-27"]
  TEST --> REVIEW["Unabhängige Review PASS"]
  REVIEW --> PUSH["origin/feat/openclaw-sync"]
  PUSH --> CI["Clean Index PASS; CI Python failure dokumentiert"]
  PUSH -.-> DEPLOY["VM-Rollout: separat, noch nicht ausgeführt"]
  DEPLOY -.-> E2["E2/E3 weiterhin 0; kein Full-Loop-Signoff"]
```
