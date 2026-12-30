# Movy Repo-Info → Python-Graph-Reader: lokales Ergebnis (2026-12-17)

Task `MOVY-ADAPTER-READER-WIRING-20261217`. Basis: Branch `feat/movy-01-06-integration`, HEAD `692329c8250952d315fbf84b8624a608bfb5422c`; Adapter aus `00e46603`. Vorheriger fremd-dirty Orchestrator-Preimage-Git-Blob: `6842b664bbc5c2f3a324678532f728e5ae7ca160`. Die fremden Reaping-/Force-/LCOV-/Worker-Hunks liegen außerhalb des eigenen Reader-Diffs und sind erhalten. Ausschließlich Reader-Hunk in `scripts/movy_dual_solver_sync_orchestrator.py`, neuer Test `tests/test_movy_repo_info_reader_wiring.py` und dieser Bericht geschrieben; kein Commit.

## Ergebnis und Grenzen

- `select_freshest_graph_sqlite_path` behält beide kanonischen Pfade und ergänzt ausschließlich `MOVY_RUNS/movy_analysis/repo_info.sqlite3`. Der neue Kandidat gilt nur nach vollständiger Adapterprüfung (Schema, FK, Index, i32 und Datenreferenzen). Die Wahl erfolgt deterministisch nach `st_mtime_ns`, bei Gleichstand in bestehender kanonischer Reihenfolge vor Repo-Info. Invalides/teilweises Repo-Info fällt auf einen vorhandenen kanonischen Kandidaten zurück oder ergibt `None`.
- `sync_movy_graphs_to_neo4j_and_kuzu` prüft die gewählte Repo-Info vor Publikation erneut und verwendet ausschließlich `GraphFacts.reader_rows()`; kein zweiter default-RW-Open. Die kanonischen SELECTs laufen nun ebenfalls über SQLite-URI `mode=ro`, `query_only=ON`; fehlende Tabellen führen vor Backend-Aktivität zu `SKIPPED` statt teilweiser Graphpublikation. Der Repo-Info-Kùzu-Skip-Fingerprint enthält die geprüfte kanonische Zeilengeneration, sodass gleiche mtime/Dateigröße bei geänderten Zeilen nicht fälschlich skippen. Repo-Info verwendet nicht den generischen Lockfree-Kùzu-Erfolgsfastpath.
- Read-only heißt hier: keine SQLite-DML/DDL und keine Änderung an Haupt-DB-Bytes/-mtime durch Reader. Für aktive WALs liest der Adapter committed WAL-Seiten; SQLite kann dabei eine vorhandene `-shm`-Sidecar-Datei ändern. Ein gleichzeitig aktiver Export oder fehlende Paket-Revision/Checkpoint bleibt **nicht** als produktiv frische Writer-Generation attestiert. Der Scratch-Exporter kann ein vorhandenes Ziel löschen; dieser Reader startet ihn nicht und führt keinen Export aus.
- Tests ersetzen Neo4j-Endpunkt und Kùzu-Subprozess durch lokale Stubs; keine produktive DB, VM, Services oder Board geöffnet/geschrieben. Keine Findings, E2- oder E3-Evidenz wird erzeugt. Vor produktiver Aufnahme sind isolierter Writer-Handoff, Generation/Revision, Graph-Persistenz und nächste UCB-Entscheidung separat nachzuweisen.

## Belege

```text
.venv/Scripts/python.exe -m pytest -q -p no:cacheprovider tests/test_movy_repo_info_reader_wiring.py tests/test_movy_repo_info_graph_adapter.py tests/test_movy06_graph_leontief_reader_contract.py tests/test_kg_dualgraph_local_flow.py tests/test_kg_dualgraph_manifest_and_dedup.py
38 passed, 1 skipped in 13.03s; exit 0
```

Der Skip ist die bereits dokumentierte Windows-Symlink-Privileg-Fixture. Neue Tests prüfen gültige Auswahl/Rows, unveränderte Quelldatei, korruptes Fail-closed, kanonischen Fallback/frischere Generation, Auswahl→Sync-TOCTOU und generationstreuen Kùzu-Skip. `git diff --check -- scripts/movy_dual_solver_sync_orchestrator.py`: exit 0. Guard28 statisch: `rust_controller/src/lib.rs` enthält `pub mod monitor;` (Zeile 21) und den Test `assert_eq!(bound_local_crates_count(), 28)` (Zeilen 87–88); Rust-Dateien/Crates unverändert.

Finaler SHA-256: Orchestrator `0019710a6a8bed0c7744985040e0d86c91c4b6296ac3101c8542646af5d49b3b`; neuer Test `473173ea21b4768d9db2d112a367fb124488ad89a78528aa3e8e50c2fcbf18b8`. Der Kùzu-Test misst ausschließlich zwei Stub-Aufrufe, keine Graph-DB-Operation. E2=0, E3=0, `full_loop_accepted=false`.
