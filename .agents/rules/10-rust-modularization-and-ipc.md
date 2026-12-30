---
trigger: glob
globs: "rust_controller/**/*.rs, crates/**/*.rs, crates_movy_adapted/**/*.rs, adapters/**/*.rs, Cargo.toml, clippy.toml, .config/nextest.toml"
description: Rust-Strangler-Fig-Modularisierung, SonarQube Tokio-Hygiene, schemars 1.0+ SSOT, cargo-nextest und Zero-JSON-IPC (Arrow IPC v2 + SQLite WAL).
---

# Rust-Modularisierung, Tokio-Hygiene & Zero-JSON-IPC (`10`)

## 1. Strangler-Fig-Zerlegung & Crate-Konsolidierung (`F-27`)
- **Monolith-Grenze:** Jede Datei `> 1.000` LOC (insbesondere `rust_controller/src/{main,vm_execution_bridge,storage_router,invariant_synthesizer,parallax_fork,mission_filter,multi_protocol_aggregator,scheduler,search_space_4d,framework_adapters}.rs`) wird schrittweise per Strangler-Fig-Muster in fokussierte Submodule mit **Zielgröße `250–400` LOC** zerlegt.
- **Rückführung in 28 geschützte Crates:** Duplizierte Domänen-, Graph-, Scheduler-, Validator- und Replay-Logik gehört zurück in die `28` gebundenen Crates (`crates/*`, `crates_movy_adapted/*`, `adapters/*`), ohne deren Anzahl (`bound_local_crates_count() == 28`) oder `pub mod monitor;` zu brechen (`F-27`).
- **Kein Wildwuchs:** Keine neuen Rust-Crates oder `rust_controller/src/*.rs`-Module ohne realen produktiven Aufrufer, isolierten Regressionstest und Coordinator-Freigabe.

## 2. SonarQube Rust/Tokio-Hygiene (`rust:S7487`, `rust:S7493`)
- **Kein blockierendes I/O in `async fn`:** Niemals synchrones `std::fs::*` oder blockierendes `std::process::Command` innerhalb von `async fn` verwenden. Stattdessen strikt `tokio::fs`, `tokio::process::Command`, `tokio::task::spawn_blocking` oder für SQLite einen dedizierten `rusqlite`-OS-Thread mit Channel-Queue nutzen.
- **Explizite Fehlerbehandlung:** Kein stilles `let _ = ...` auf `Result`-Rückgaben; Fehler strukturiert propagieren (`?`) oder explizit mit Kontext loggen/zählen (`missing` vs. `measured_zero`, `UNCHECKED != PASS`).
- **Keine Tautologien & kein Dead-Code-Bypass:** Keine tautologischen Assertions/Branches, keine unmotivierten `#[allow(...)]`-Suppressions ohne begründete Ticket-/Regelreferenz.

## 3. Schema-SSOT (`schemars 1.0+`) & Test-Toolchain
- **JSON Schema Draft `2020-12` als SSOT:** Zentrale IPC-, Evidence-, Prior- und Config-Verträge werden aus Rust-Typen via `schemars 1.0+` deterministisch nach `schemas/` exportiert und per Drift-Test gegen die eingecheckten Schemas verifiziert.
- **Test-Ausführung:**
  - `cargo-nextest` (Process-per-Test + JUnit-Output via `.config/nextest.toml`, `fail-fast = false`) für Unit-/Integrationstests.
  - `cargo test --doc` ergänzend für Doc-Tests (da `nextest` Doc-Tests nicht ausführt).
  - `cargo-machete` zur Erkennung ungenutzter Cargo-Dependencies.
  - Workspace- und Controller-Builds strikt mit `--locked` reproduzierbar halten.

## 4. Zero-JSON-IPC-Vertrag (Arrow IPC v2 + SQLite WAL)
- **Keine Python-Subprozesse aus Rust:** Rust startet im heißen Pfad `0` Python-Subprozesse für Graph-/Memory-Zugriffe.
- **Apache Arrow IPC v2 (`/dev/shm/shadow_ipc/*.arrow` bzw. `$SHADOW_IPC_ROOT`):**
  - Schreiber erstellen immer eine temporäre Datei im selben Mount (`*.arrow.tmp.<pid>.<seq>`), führen `flush`/`sync` aus und veröffentlichen ausschließlich per **atomarem POSIX-`rename()`** — oder über versiegelte `memfd`-Deskriptoren gegen `SIGBUS` bei parallelem Lesen/Überschreiben.
  - Leser validieren Schema, `content_digest` und Non-Vacuity fail-closed vor Übernahme.
- **Safe-Rust SQLite WAL:** Persistente Warteschlangen/State-Übergaben (`ipc_validation_queue`, Receipts) laufen über Safe-Rust `rusqlite` im `WAL`-Modus (`busy_timeout`, `STRICT`-Tabellen, dedizierter Writer-Thread) statt Shell-`sqlite3` oder unatomarer JSON-Dateien.
