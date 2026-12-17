# MOVY-ORCH-CLI-FIX-WRITER-HANDOFF — lokales Ergebnis

Stand 2026-12-17, E1/Entwicklungsprüfung, keine VM-/DB-/Service-Ausführung. HEAD `d54732a48cf3f1f82454485a5ac63bb8245ac591`; kein Commit.

## Patch und Quellenvertrag

Nur `scripts/movy_dual_solver_sync_orchestrator.py::build_extended_movy_role_commands` wurde im zugewiesenen Hunk verändert: lokaler Glob `<Move-Paket>/build/*/bytecode_modules/*.mv`; Call-/Type-Graph verwenden `--modules` und `--output` mit DOT-Ausgaben; Export verwendet `--package <move_targets_dir>/suilend` und `--database-url sqlite://<movy_runs_dir>/movy_analysis/repo_info.sqlite3?mode=rwc`. Alle neuen Pfadargumente sind per `shlex.quote` argv-sicher. Die drei alten `-l`-Aufrufe und `--db` entfallen dort. Der Modulglob entspricht `external_frameworks/movy/crates/movy/src/analysis/mod.rs::glob_modules`, die Flags `analysis/{call_graph,type_graph}.rs`, der Exportvertrag `analysis/export_repo_info.rs`.

Der Rust-Exporter entfernt eine existierende Ziel-DB mitsamt WAL/SHM; er wurde **nicht ausgeführt**. Die ergänzten Tests in `tests/test_movy_live_cli_contract.py` prüfen ausschließlich `shlex.split`-argv, isolierte Zielbenennung, Nicht-Existenz der drei Ziel-Dateien im temporären Fixture und Negativliste kanonischer DB-Namen. Dies ist kein Laufzeit-Sicherheitsguard gegen frei übergebene existierende `movy_runs_dir`-Ziele: vor einer Ausführung ist das Scratch-/Nichtlösch-Gate des Writer-Handoff-Berichts zwingend. Die Tests erstellen keine Move-Paketwurzel und beweisen keine native Kompilation oder lesbare Exporttabellen.

## Hashes und Bewahrung

| Datei | Git-Blob nach Patch | SHA-256 nach Patch |
|---|---|---|
| `scripts/movy_dual_solver_sync_orchestrator.py` | `6842b664bbc5c2f3a324678532f728e5ae7ca160` | `95f2108fce581a156966809a4967423a6a03fc4cd2eb4dbd63691b54738a1545` |
| `tests/test_movy_live_cli_contract.py` (coordinator-eigene vorbestehende untracked RED-Datei, ergänzt) | `cfd9bbdf080146003f655d0ccfab59491cbdb62e` | `d65eca06f37153ecde0a289a27776a5988e3a09ce7ee0821f51ee9ac45e1ccae` |
| `tests/test_movy_process_supervision.py` (read-only) | `406d96805b8c97c2777505150118cc66c2768a02` | `2c32d6f872ca18bb087c1b3246d73dffe9c122d565bcad0ddf410c3ad1135c82` |

Der ursprüngliche Orchestrator-Worktree-Blob `0350e6b50b3e55fbae7951f71d065d75cfd870c5` (SHA-256 `bc89c731ceac28c8a1d9d445267ea12001140138cb76545968d9c5ecdc40ec02`) war vor Edit bestätigt. `git diff` zeigt als neue Codeänderung nur den Modulglob plus drei Dictionary-Werte; sämtliche schon vorhandenen Reaping-/Force-Removal-/LCOV-Hunks blieben erhalten. `git diff --check` Exit 0. Guard28: `scripts/release/gitops_guard.py check-protection` Exit 0 (`expected_bound_local_crates=28`, keine Fehler); `rust_controller/src/lib.rs` enthält weiterhin `pub mod monitor;`.

## Testausgänge

Auf Windows mit `PYTHONDONTWRITEBYTECODE=1`, `.venv/Scripts/python.exe -B`, pytest `-q -p no:cacheprovider`:

- `tests/test_movy_live_cli_contract.py`: **13 passed**, Exit 0 (die vorgegebene RED-Baseline war 3 failed/6 passed; vier neue parametrisierte argv-Fälle kamen hinzu).
- `tests/test_movy_process_supervision.py`: **36 passed**, Exit 0, 178.80 s; Datei nicht editiert.
- `tests/test_movy_multi_role_subcommands.py`: **3 failed, 4 passed**, Exit 1, 2.58 s. Die drei Alt-Assertions erwarten `MOVY_FORCE_REMOVAL=true`, LCOV beim rotierenden On-Chain-Cetus ohne lokales Paket sowie LCOV beim `sui fuzz-one` ohne lokale Paketwurzel. Das widerspricht ausschließlich den vorbestehenden übernommenen Force-Removal-/LCOV-Hunks; nicht den drei CLI-Einträgen. Diese fremde Testdatei ist nicht im Writer-Scope und wurde nicht editiert. Die vorgegebene Gesamt-GREEN-Bedingung ist deshalb **nicht** erfüllt.
- Ein vorheriger kombinierter Multi-Role-/Supervision-Lauf wurde nach 3 Minuten mit Exit 1 beendet und lieferte nur `FFF...`; die separat abgeschlossenen Testläufe oben sind die maßgeblichen Befunde.

## Übergabe und Grenzen

Coordinator muss die drei Legacy-Assertions mit dem bestehenden Dirty-Diff-Custodian gesondert abgleichen, bevor Gesamt-GREEN beansprucht wird. Danach unabhängige Hunk-/Hashprüfung. Native-Linux-Scratch-Gate, binäre Identität, tatsächliche Move-Paketwurzel/`Move.toml`, Reader-Wirkung und ein etwaiger Deploy sind separat nachzuweisen und **nicht** Teil dieses Laufs. Kein E2/E3, `E3=0`, `full_loop_accepted=false`; keine kanonische DB geöffnet oder gelöscht, kein Mainnet-Tx, keine VM geändert.
