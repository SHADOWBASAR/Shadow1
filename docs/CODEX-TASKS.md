# Codex-Aufgabenpakete — Project SHADOW

> Für **Codex Desktop** (lokal, Rust/Python). Jedes Paket ist abgegrenzt, hat eine
> Definition-of-Done und eine „darf nicht anfassen“-Grenze. Codex liest Kontext über den
> read-only `shadow-memory` MCP (`search_plan`, `list_decisions`, `list_progress`).
> **Integration, CI, Cloud, Identitäten und Abnahme bleiben bei Copilot.**
> Regeln: rein defensiv, Zero-Belobog, keine Live-Targets, keine Secrets, feste Seeds.

## Gemeinsame Regeln
- Branch je Paket: `codex/<paket-id>`; kleiner, testbarer PR gegen `main`.
- Vor Start: `search_plan` zum relevanten Master-Abschnitt; Quelle im PR zitieren.
- Keine neuen Netzwerk-/Signing-/Transaktionspfade. Keine `movy ... fuzz` gegen Live-RPC.
- Lokal prüfen: `cargo check --locked` + zugehörige Tests, bevor du pushst.

## CX-1 — Framework-Adapter-Matrix
- **Scope:** `rust_controller/src/framework_adapters.rs`, `vm_execution_bridge.rs`.
- **Ziel:** Je Framework (Movy v0.0.4, sui-prover, cvc5 1.4.2, Z3 5.3.3, Revela v1.0.0,
  MoveScanner, Skry, Knowdit/ReX/ItyFuzz) gepinnte Version, CLI-Vertrag, Timeout- und
  Fehlerverhalten; Fixtures für Erfolg/Fehler/Timeout.
- **DoD:** `cargo test --manifest-path rust_controller/Cargo.toml` grün; jede Capability
  mit Version + Status dokumentiert; fehlende Unterstützung explizit markiert.
- **Nicht anfassen:** Installer-Skripte, Live-Endpoints, CI-YAML.

## CX-2 — Scheduler / UCB1
- **Scope:** `crates/scheduler`, `rust_controller/src/scheduler.rs`, `scheduler_mmode.rs`.
- **Ziel:** UCB1 deterministisch (Seeds), normalisierte Rewards, Initial-Exploration,
  definiertes Timeout-/Fehlerverhalten; Property-Tests für Auswahl/Update/Grenzfälle.
- **DoD:** deterministische Unit-/Property-Tests grün; Reward-Normalisierung dokumentiert.
- **Nicht anfassen:** Cloud-Sync, Storage-Router.

## CX-3 — Mathemodell-Kern
- **Scope:** `crates/property-model`, `rust_controller/src/accumulation_engine.rs`,
  `generated_invariants.rs`.
- **Ziel:** Übergangswahrscheinlichkeiten (Zeilensumme = 1), Kaskaden-Filterung (kein
  Verlust bekannter Positive), Systemzuverlässigkeit (bedingte Ausfälle). Deterministische
  Unit-Tests mit Baselines und Wertebereichs-Checks.
- **DoD:** Tests grün; Annahmen als Code-Doku; Brier/Recall als Testausgabe.
- **Nicht anfassen:** Cloud-Jobs, Telemetrie-Export.

## CX-4 — Graph-Projektion
- **Scope:** `crates/graph-model`, `crates/graph-store`, `crates/graph-projection`.
- **Ziel:** CFG/Dual-Graph-Projektion + Multi-Hop-Abfragen gegen synthetische Fixtures;
  Benchmark statt angenommener „180×“-Zahl.
- **DoD:** `cargo test -p shadow-graph-model -p shadow-graph-store -p shadow-graph-projection`
  grün; gemessene Benchmark-Zahl im PR.
- **Nicht anfassen:** BigQuery-Export, Spanner.

## CX-5 — Evidence/Validator-Schemas
- **Scope:** `crates/evidence-store`, `crates/validators`, `.github/schemas/*.json`.
- **Ziel:** Kandidaten-Artefakte (`candidate-finding`, `validation-result`) gegen Schemas
  validieren; Anti-False-Positive-Gate A/B/D/C als Zustandsmaschine mit Tests.
- **DoD:** Schema-Round-Trip-Tests grün; Gate-Übergänge getestet; Redaction geprüft.
- **Nicht anfassen:** echte Findings, Report-Einreichung.

## CX-6 — Telemetrie-Vertrag
- **Scope:** `scripts/shadow_telemetry.py`, `crates/observability`, `tests/`.
- **Ziel:** Event-Schema (run_id, framework, dauer, fehlerklasse, gate_ergebnis, kosten),
  Redaction (keine Prompts/Secrets), Golden-File-Tests.
- **DoD:** Validierung + Redaction getestet; Golden-Files eingecheckt.
- **Nicht anfassen:** Keys, Cloud-Export-Credentials.
