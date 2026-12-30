# Unabhängige Finalprüfung: Reader-Wiring und UTF-8-Suffix

- Task: `READER-WIRING-UTF8-FINAL-REVIEW-20261217`
- Datum: 2026-12-17 (Europe/Berlin)
- Rolle: `shadow-evidence-reviewer`
- Checkout: `C:/Users/User/Desktop/Shadow1`
- Branch: `feat/movy-01-06-integration`
- geprüfter HEAD: `692329c8250952d315fbf84b8624a608bfb5422c`
- Adapter-Commit: `00e466036cbb2419d41263693529d0ad180babf1` (Ancestor von HEAD)
- Schreibscope dieser Prüfung: ausschließlich dieser neue Bericht; kein Produktivcode-, Test-, VM-, DB-, CI-, Board- oder Commit-Write.

## Gesamturteil

| Paket | Urteil | Kurzgrund |
|---|---|---|
| A — Orchestrator Reader-Wiring | **PASS (lokale E1-Fixtures)** | Reader-Wiring und committed Adapter bestehen die kombinierte Suite; read-only/fail-closed, TOCTOU, Fallback und Generation sind abgedeckt. Fremde Reaping-/Force-/LCOV-Hunks wurden als disjunkte Dirty-Hunks erkannt und nicht editiert. |
| B — `sanitize_debug_stderr_tail` | **BLOCKED** | Funktional korrekt und 2/2 Tests grün, aber der ausschließlich auf den eigenen Hunk begrenzte `rustfmt --check` meldet ein eigenes Formatdelta. Minimaler Formatfix ist vor PASS erforderlich. |

E2=false/0, E3=false/0, `full_loop_accepted=false`. Keine produktive Wirkung, kein Deploy und keine Writer→Reader→Entscheidungswirkung nachgewiesen.

## Baseline, Claims und Preimages

Der Live-Checkout war vor der Prüfung umfangreich fremd-dirty. Im relevanten Scope:

- `M scripts/movy_dual_solver_sync_orchestrator.py`
- `?? tests/test_movy_repo_info_reader_wiring.py`
- `M rust_controller/src/main.rs`

In `docs/00-AGENT-COMMUNICATION.md` fand sich kein Eintrag mit den Task-/Claim-Strings `READER-WIRING`, `MOVY-ADAPTER-READER-WIRING`, `UTF8` oder `AZ-CONTROLLER-UTF8`; maßgeblich waren daher der ausdrücklich disjunkte Requester-Scope und die beiden Autorenberichte.

Git-Preimage-Blobs am geprüften HEAD:

- Orchestrator: `3dc1b6afa1105fb344860f2dfbfd451214812898`
- `rust_controller/src/main.rs`: `39d40fbafc0d1e7e46565c395b63537fe445f646`

Der Reader-Autorenbericht bindet zusätzlich den bereits fremd-dirty Orchestrator-Preimage vor seinem Reader-Hunk an `6842b664bbc5c2f3a324678532f728e5ae7ca160` und erklärt Reaping-/Force-/LCOV-Hunks ausdrücklich als erhalten. Die Live-Diffprüfung bestätigt deren räumliche Trennung: Reader-Änderungen liegen nur bei `select_freshest_graph_sqlite_path` und `sync_movy_graphs_to_neo4j_and_kuzu`; die fremden Hunks liegen u. a. bei Worker-Reaping, Force-Removal und LCOV-Kommandoaufbau. Diese fremden Hunks wurden weder dieser Abnahme zugerechnet noch verändert.

`00e46603` ändert ausschließlich Adapter, Adaptertests und zwei Adapterberichte. Der Commit ist in HEAD enthalten.

## Paket A — Reader-Wiring

### Geprüfte Eigenschaften

- `repo_info.sqlite3` wird nur als dritter Kandidat aufgenommen und vor Auswahl vollständig durch den committed Adapter validiert.
- Auswahl bleibt deterministisch nach `st_mtime_ns`; bei Gleichstand bleibt die bestehende kanonische Reihenfolge bevorzugt.
- Invalides oder partielles Repo-Info fällt auf einen gültigen kanonischen Kandidaten zurück beziehungsweise ergibt `None`.
- Repo-Info wird vor dem eigentlichen Sync erneut geprüft; eine Auswahl→Sync-Korruption wird fail-closed verworfen.
- Repo-Info und kanonische SQLite-Quellen werden per URI `mode=ro` gelesen; fehlende/inkompatible Tabellen führen vor Backend-Publikation zu `SKIPPED`.
- Die Adaptergeneration wird in den Kùzu-Sync-Fingerprint einbezogen; gleiche Dateigröße und mtime bei geänderten ausgewählten Zeilen führen nicht zu einem falschen Skip.
- Der Repo-Info-Pfad benutzt nicht den generischen lockfree-Kùzu-Erfolgsfastpath.
- Fixtures stubben Neo4j und Kùzu; keine produktive DB oder Graphinstanz wurde geöffnet oder beschrieben.
- Der Adapter behauptet ehrlich keine Paketrevision, keinen Checkpoint, kein Finding und keine E2/E3-Evidenz. Bei aktivem WAL kann SQLite eine vorhandene `-shm`-Sidecar-Metadatei verändern; dies ist im committed Adapter dokumentiert und wird nicht als vollständige Dateiimmutabilität behauptet.

### Ausführung

```text
.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider \
  tests/test_movy_repo_info_reader_wiring.py \
  tests/test_movy_repo_info_graph_adapter.py \
  tests/test_movy06_graph_leontief_reader_contract.py \
  tests/test_kg_dualgraph_local_flow.py \
  tests/test_kg_dualgraph_manifest_and_dedup.py

38 passed, 1 skipped in 11.21s
Exitcode 0
```

Der Skip ist die Windows-Symlink-Privileg-Fixture. Die Suite umfasst die neuen Wiring-Tests, den committed Adapter und kompatible bestehende Graph-Fixtures.

`git diff --check -- scripts/movy_dual_solver_sync_orchestrator.py tests/test_movy_repo_info_reader_wiring.py`: Exitcode 0.

### Hashes nach der Ausführung

| Datei | SHA-256 | Git-Blob |
|---|---|---|
| `scripts/movy_dual_solver_sync_orchestrator.py` | `0019710a6a8bed0c7744985040e0d86c91c4b6296ac3101c8542646af5d49b3b` | `58430d914d88e8c65c73a9af835b64f0daea951f` |
| `tests/test_movy_repo_info_reader_wiring.py` | `473173ea21b4768d9db2d112a367fb124488ad89a78528aa3e8e50c2fcbf18b8` | `7d21a11c6a82591119b7ab167e5659c97378addd` |
| `scripts/ops/movy_repo_info_graph_adapter.py` | `0e36415e304d53e6816e737321b822eb078a33d77cbb1179b0ebac76785e8b6a` | `7539896f0ef49fdda6c11584ee74eac75e19bf9e` |

### Urteil A

**PASS für lokale, isolierte Reader-E1-Evidenz.** Nicht belegt sind ein produktiver Writer-Handoff, eine revisions-/checkpointgebundene Generation, produktive Neo4j/Kùzu-Persistenz, VM-Ausführung oder Einfluss auf eine folgende UCB-/Systementscheidung.

## Paket B — UTF-8-Suffix

### Funktionsprüfung

Der alte Ausdruck schnitt einen UTF-8-String an einem beliebigen Byteindex. Der neue Code verschiebt den Startindex bis zur nächsten Character Boundary. Damit bleibt das Suffix höchstens 320 Bytes lang; ASCII, leerer Input, exakt 320 ASCII-Bytes und exakt 320 Multibyte-Bytes bleiben unverändert. Der Grenzfall mit einem `é`, das den alten Byteindex kreuzt, panikt nicht und liefert gültiges UTF-8.

```text
cargo test --manifest-path rust_controller/Cargo.toml \
  --bin shadow-rust-controller sanitize_debug_stderr_tail

2 passed; 0 failed; 21 filtered out
Exitcode 0
```

`git diff --check -- rust_controller/src/main.rs`: Exitcode 0.

SHA-256 nach Test: `rust_controller/src/main.rs` = `d7e3accb5032e46909d7832e68f263a9a4900764a8794395de276f3be40f8316`; Git-Blob `227b6cd5f36813bf3a97321187b883dd719f8dfb`.

### Eigener Formatblocker

Ein kompletter direkter `rustfmt --check rust_controller/src/main.rs` ohne Edition ist als Prüfnachweis ungeeignet und scheiterte an Rust-2015-Parsing der vorhandenen Async-Syntax. Deshalb wurde anschließend nur der eigene Funktions-/Testhunk als synthetischer Input mit `--edition 2021 --check` geprüft. Dieser begrenzte Check lieferte Exitcode 1 und meldete ausschließlich:

1. `assert_eq!(sanitize_debug_stderr_tail(&exact_multibyte), exact_multibyte);` muss in rustfmt-konforme Mehrzeilenform gebracht werden.
2. Der synthetische Wrapper enthält am Hunkende eine überzählige Leerzeile; der finale Hunk soll genau den rustfmt-konformen Abstand zum folgenden Doc-Kommentar behalten.

Minimaler erforderlicher Autorenfix:

```rust
assert_eq!(
    sanitize_debug_stderr_tail(&exact_multibyte),
    exact_multibyte
);
```

Danach denselben hunkbegrenzten rustfmt-Check und die zwei gezielten Tests erneut ausführen. Es ist ausdrücklich **kein** workspace-weites `cargo fmt` und keine Übernahme fremder Formatdeltas erforderlich.

### Urteil B

**BLOCKED bis zum minimalen eigenen Formatfix.** Die Logik und Regressionstests sind funktional PASS; der Blocker betrifft ausschließlich das Format des eigenen neuen Testhunks. Kein VM-/Linux-Readback, kein Deploy und keine beobachtete Controller-Restartwirkung.

## Guard28 und Schutzstatus

- `rust_controller/Cargo.toml`: 28 path-bound lokale Dependencies.
- `rust_controller/src/lib.rs:21`: `pub mod monitor;` vorhanden.
- `rust_controller/src/lib.rs:88`: `assert_eq!(bound_local_crates_count(), 28);` vorhanden.
- Keine Crate-/Modul-, DB-, VM-, Service-, CI-, Board- oder Gateway-Änderung durch diese Prüfung.

## Offene produktive Wirkung

Beide Pakete bleiben lokal geprüft. Für eine höhere Stufe fehlen weiterhin revisiongebundene VM-/Runtime-Ausführung und Wirkungskette. Insbesondere erzeugt das Reader-Paket keine Findings und das UTF-8-Paket belegt noch keinen ausbleibenden produktiven Controller-Restart. Daher: E2=false, E3=false und `full_loop_accepted=false`.
