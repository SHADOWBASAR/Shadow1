# Worktree-Index-Refresh — 18.12.2026

**Auftrag:** `WORKTREE-INDEX-REFRESH-20261218`. Checkout `Shadow1-PTB-Integration-20261218`, Branch `fix/ptb-runtime-integration-20261218`, HEAD `d9979d170e8c84b62c08a7c408b41bb5d17efd20`; beim Start sauber. Kein Commit/Push, keine VM/DB/Cloud-Operation. `implementation_plan.md#restoration-evidence-contract`, `config/index_allowlist.json`, Indexschema, Generator-CLI und gezielte Regressionen berücksichtigt. Referenz-Run-ID für einen operativen E2E-Fall: nicht gegeben; diese lokale Inventur ist kein Betriebsnachweis.

## Ergebnis und Quellenbindung

Der **vorhandene** Generator `scripts/indexing/build_worktree_ast_and_wiring_index.py` wurde mit `C:\Users\User\Desktop\Shadow1\.venv\Scripts\python.exe scripts/indexing/build_worktree_ast_and_wiring_index.py --no-codex-export` im genannten Worktree ausgeführt (Exit 0). Der Index `docs/memory/WORKTREE_AST_AND_WIRING_INDEX.json` trägt nun `source_revision.commit=d9979d17...` statt `632133f6...`; `worktree_dirty=true` ist **korrekt** für uncommittete Generator-/Test-/Reportänderungen, nicht die Behauptung eines vollständig unveränderten HEAD-Snapshots. Der neue Vollkatalog `out/full_shadow1_symbols_and_schemas.json` enthält 6.831 deduplizierte Symbole und Datei-SHA-256, ist jedoch nicht Git-tracked (`out/` ignoriert). Sein `commit` bindet an HEAD, die Datei-Hashes an den zum Rebuild gelesenen lokalen Zustand. Kein Export ins private gemeinsame `.codex`-Verzeichnis: neuer expliziter `--no-codex-export`-Schalter. Ohne Flag bleibt das bisherige Verhalten bestehen. Keine andere Default-Ausgabe überschrieben.

| Zähler | Vorher | Nachher |
|---|---:|---:|
| Symbolzeilen | 6.175 | 6.835 |
| Call edges | 88 | 89 |
| Dataflows/Schemas | 21 | 21 |
| Blast-radius rows | 13 | 13 |
| lokale Crate-Manifeste | 36 | 35 |
| davon im Controller gebunden | 28 | 28 |
| aktive referenzierte Skripte | 64 | 66 |

Der frühere 36. Eintrag `adapters/belobog/Cargo.toml` ist im aktuellen Worktree **nicht vorhanden**. Nichts wurde dafür rekonstruiert (Zero-Belobog/F-27/F-28). Python-Klassenmethoden werden jetzt per AST als `kind=method` samt Zeile katalogisiert; die Anzahl 6.835 ist **kein** Beleg für alle Symbole aller Sprachen/Verzeichnisse. Rust-Regex, Python-Scanbereiche und handmodellierte Kanten bleiben begrenzt. `source_revision.worktree_dirty` ist repo-weit; die Datei-SHA-256 im Vollkatalog sind genauer für einzeln gelesene Quelldateien.

## Lookup und tatsächlich vorhandene Grenzen

- `--query ContinuousFalsificationLoop --json`: 1 Symboltreffer `crates/validators/src/continuous_falsification_loop.rs:175`, SHA-256 `69cf71db4ba93d0826d9435f533fa1541113cd6fea17ef67882f8dac2a9c949d`; keine zugehörige `call_edges`-Zeile. Konkreter Nutzer in `rust_controller/src/main.rs:419` und Tests in der Crate; die Kante ist bislang **nicht im Index materialisiert**.
- `--query populate_ast_cfg_cpg_from_sources --json`: jetzt Treffer `edge_memory/kuzu_cpg_engine.py:4761` (und interne Methode `:4783`), SHA-256 der Quelldatei `2b8f81a7db153a8fcd0a12792b6f4d10d386f673ec81229f624213997dad2efa`. Reale Quellaufrufer `scripts/movy_dual_solver_sync_orchestrator.py:9359`, `scripts/shadow_movy_l0_l9_engine.py:2612` und `rust_controller/src/storage_router.rs:2010`; diese dynamischen Aufrufe werden **nicht als kanonische Call-edge** behauptet. Keine Kùzu-DB geöffnet.
- PTB-Producer `rust_controller/src/multi_protocol_aggregator.rs:2115` (`synthesize_and_emit_cross_protocol_ptb_seeds`), SHA-256 `bf07724ca62c571549b2a3d834331e756f851bf0303d76fe29d2b9d313a7b6af`; Quell-Caller `rust_controller/src/main.rs:1947,4692`. `--query cross_protocol_ptb --table call_edges --json` liefert 0: Producer/Reader-Verkettung lässt sich aus diesem Kantenkatalog **nicht vollständig** ableiten. Ein Symbol-/Quelltreffer ist keine ausgeführte PTB.
- `--query arrow --table dataflow_and_schemas --json`: drei angezeigte Zeilen, z. B. `arrow_kuzu_cpg_projection` mit Writer `edge_memory/kuzu_cpg_engine.py`, Reader `rust_controller/src/mission_filter.rs` und `scripts/monitoring/shadow_prometheus_exporter.py`; dies sind katalogisierte Vertragspfade, kein Live-Reader-Nachweis. `schemas/framework_capabilities_catalog.json` ist separat vorhanden und wird per bestehendem `query_framework_capabilities_and_schemas`-MCP-Test mit Fixture geprüft; kein Worktree-Vollständigkeitsnachweis für Framework-Capabilities. Keine Messung/Behauptung einer garantierten O(1)- oder <50-ms-Laufzeit.

## Nachprüfung durch Coordinator: Skill-/MCP-Vertrag

Die im Repo getrackte `external_frameworks/sui-prover/skills/sui-prover/SKILL.md` enthielt nur die Textzeile `../../.claude/skills/sui-prover/SKILL.md`; das ist keine Skill-Frontmatter und löste die gemeldete `invalid frontmatter`-Meldung aus. Der bestehende Upstream-Inhalt unter `external_frameworks/sui-prover/.claude/skills/sui-prover/SKILL.md` hat gültige Frontmatter. Der getrackte Einstieg besitzt nun eigene gültige Frontmatter und einen Link auf diese bestehende Quelle; Prover-Ausführung ist dadurch nicht belegt.

`.agents/mcp_config.json` wird durch `.gitignore:56` ausdrücklich ignoriert. Eine kleine lokale sekretfreie stdio-Beschreibung wurde für die Vertrags-Tests im isolierten Worktree erstellt, ist aber **nicht Git-versioniert** und keine aktive Gateway-/Plugin-Konfiguration. Ebenso ist `out/full_shadow1_symbols_and_schemas.json` per `.gitignore:15` lokal; nur der versionierte AST-Index kann zwischen Worktrees geteilt werden. Vor produktiver MCP-Nutzung müssen die tatsächlichen Client-Routen und die Git-Frische separat nachgewiesen werden.

Der historische 36-Manifeste-Sollwert im Index-Test wurde durch eine Prüfung ersetzt, die jedes katalogisierte Manifest als Datei verlangt und das fehlende `adapters/belobog/Cargo.toml` nicht wiederherstellt. Der Schutzcheck bestätigte weiterhin 28 gebundene lokale Crates. Der enge Index-/MCP-/Metadata-Testsatz wurde anschließend mit **21 passed, Exit 0** wiederholt; `git diff --check` Exit 0. Diese Regression ist lokal und kein live durchgehender PTB-/Graph-Reader-Nachweis.

## Verifikation und offene Punkte

`C:\Users\User\Desktop\Shadow1\.venv\Scripts\python.exe -m pytest -q tests/test_worktree_ast_4tables_query.py tests/test_mcp_o1_index_and_devops_tools.py tests/test_worktree_index_refresh_metadata.py`: **Exit 1, 19 passed, 2 failed**. Fehler 1: Alt-Test verlangt `bound_local_crates==36`, aktuell 35 (fehlendes Belobog-Manifest). Fehler 2: `tests/test_mcp_o1_index_and_devops_tools.py::test_mcp_configs_and_skills_manifest_have_no_plaintext_secrets` erwartet `.agents/mcp_config.json`, im neuen sauberen Worktree nicht vorhanden; `.agents` ist ausdrücklich Coordinator-Scope. Beide nicht umgangen. Der isolierte neue Method-/Export-Test ist unter den 19 erfolgreichen Tests. Für die nächste Abnahme: Coordinator entscheidet im eigenen Scope über Registry-Datei; Test-Owner aktualisiert den historischen 36er-Sollwert gegen die belegten 35/28, ohne Belobog neu anzulegen. Danach die genannten Tests erneut ausführen. Producer→Reader→Wirkung und E2/E3 bleiben extern/offen; `E3=0`, `full_loop_accepted=false` werden nicht hochgestuft.
