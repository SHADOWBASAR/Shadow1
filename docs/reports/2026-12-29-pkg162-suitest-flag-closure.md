# PKG162-R4-SUITEST-FLAG-CLOSURE — Flag×Subcommand-Verträge nativ gegen den echten Movy-Parser geschlossen

- **Task-ID:** PKG162-R4-SUITEST-FLAG-CLOSURE (enger Folgeauftrag zu PKG162-FRAMEWORK-ADAPTER-CLOSURE; schließt die zwei dort gemeldeten Restrisiken)
- **Datum:** 2026-12-29 | **Agent:** shadow-framework-engineer
- **Claim (eingehalten):** Exklusiv `rust_controller/src/vm_execution_bridge.rs` + `rust_controller/tests/pkg162_framework_adapter_role_cli.rs` (bestehender Test, erweitert) + dieser Report. KEINE anderen Rust-Dateien (insbes. framework_adapters.rs/main.rs/scheduler.rs unangetastet), kein Config/SSOT, kein Commit/Push/Deploy/Produktivstart.
- **E-Status:** E1-nativ (echte Subprocess-RCs auf VM2 Ersin5). **E2 = 0, E3 = 0.** Keine Movy-Produktionsausführung auf VM2 (alle neuen Tests sind pure Builder-/Entscheidungstests).

## 1. Parser-Beweis (vendored Movy, hash-verankert Worktree == VM2-Staging)

| Datei | SHA256 (lokal == VM2 gemessen) | Beweis |
|---|---|---|
| `movy/crates/movy/src/sui/mod.rs` | `34353e456199d26b…` | Dispatcher: Z. 24 `Fuzz(SuiFuzzArgs)`, Z. 27 `Test(SuiTestArgs)` — Subcommand↔Args-Bindung eindeutig |
| `movy/crates/movy/src/sui/test.rs` | `9e3c3d3d790d975d…` | `SuiTestArgs` (Z. 26–81): rpc, trace, graphql_deployment, onchain, target, filters, lcov, machine_output, only_init, **object_mapping (Z. 74)**, **test_ty (Z. 80)** — **KEIN `typed_bug_abort`**; `resolve_test_ty` (Z. 231+) erzwingt `<pkg::module::func>:<index>/<type>` |
| `movy/crates/movy/src/sui/fuzz.rs` | `781726c28388d7e9…` | `SuiFuzzArgs` (Z. 410–480): time_limit, cycle_limit, output, force_removal, graphql(x), onchain, target, filters, **typed_bug_abort (Z. 452)**, oracle-disable, lcov, flash_wrapper, pyth_vaa_prefix — **KEIN `test_ty`** |

**Katalog-Drift-Befund (nur gemeldet, kein SSOT-Zugriff):** `config/frameworks.json` patch_bundle-Pins sind gegenüber dem vendored Baum veraltet (fuzz.rs Pin `c15a52e0…` vs. gemessen `781726c2…`; input.rs Pin `502e2b12…` vs. `9bd270a6…`; movy-Cargo.lock Pin `c6c4b9e0…` vs. `a8e04724…`) — gleiche Drift-Familie wie der knowdit-Patch-SHA (Setup-Report §4.1); Auffrischung empfohlen (SSOT-Owner). Die hier zitierten Parser-Tatsachen gelten für den hash-identischen Baum auf beiden Seiten.

## 2. Befund 1: `--typed-bug-abort` auf `movy sui test` — GEFIXT (bridge)

- **Befund:** Der Bridge-`SuiTest`-Arm (vorher Z. 4430–4432) emittierte `--typed-bug-abort`, falls `options.typed_bug_abort = true` — `SuiTestArgs` kennt das Feld nicht → Upstream-CLI-Parse-Fehler.
- **Caller-Audit (vollständig):** `run_movy_sui_test` (einziger Produktions-SuiTest-Arg-Bauer, Z. 5715 ff.) setzt nur `install_dir` + `disable_dependency_checks` (typed_bug_abort bleibt false) → **latent, kein Produktionspfad betroffen**; `build_movy_fuzzer_args_for_context` setzt für SuiFuzz explizit `false`; `MovyOracleRegistry::append_cli_args` (framework_adapters.rs Z. 1430) hat ausschließlich In-File-Test-Caller; die Python-`typed_abort_arg`-Stellen (scripts/movy_dual_solver_sync_orchestrator.py Z. 3221/4955) zielen auf Fuzz-Kommandos. **Keine Verhaltensänderung für reale Pfade.**
- **Fix:** Dokumentiertes Nicht-Emitting im SuiTest-Arm (Kommentar mit Parser-Ankern + Caller-Audit); der `sui fuzz`-Arm (Z. 4363) behält das Flag unverändert. **Vorher/Nachher:** bridge `eae77c1a…` → `7c090a64…` (Backup no-clobber `setup-logs/backup/vm_execution_bridge.rs.eae77c1a.bak`).
- **In-File-Brücke-Tests:** Keine Assertion pinnte `--typed-bug-abort` auf SuiTest (Z. 12366 gilt SuiFuzz) → keine Testanpassung nötig; `--lib` 161/161 grün bestätigt es nativ.

## 3. Befund 2: `--test-ty` ist kein `SuiFuzzArgs`-Flag — BELEGT GESCHLOSSEN ohne Code-Änderung

- **Parser:** `test_ty` existiert ausschließlich in `SuiTestArgs` (test.rs Z. 80; Strict-Format via `resolve_test_ty`); `SuiFuzzArgs`, `SuiTargetArgs`, `FuzzTargetArgs` und `sui/env.rs` haben kein `test_ty` → `movy sui fuzz` würde es als unexpected argument ablehnen.
- **Emitter-Audit (repo-weit, nur Code):**
  1. **Bridge:** emittiert `--test-ty` NIRGENDS (der Fuzz-Builder dokumentiert bei Z. 4662 explizit: `-f`, `--object-mapping`, `--test-ty` sind entfernt) — nativ gepinnt durch den neuen Matrix-Test.
  2. **framework_adapters.rs Legacy-Fuzz-Pfad (Z. 789–791):** emittiert `--test-ty` nur bei nicht-leeren `test_types` — **kein einziger Produktions-Caller** tut das (alle Live-Caller übergeben leere `test_types`; nur der historische In-File-Test nutzt nicht-leere). Datei war in diesem Claim gesperrt → bewusst unverändert; bleibt als dokumentierter Latenz-Befund für den Folge-Owner (Empfehlung: Validierung analog zum Adapter-Closure).
  3. **Python `scripts/movy_dual_solver_sync_orchestrator.py` (Z. 4748/4774):** emittiert `--test-ty` ausschließlich für `movy sui test` und im korrekten Upstream-Format — Beleg: `tests/test_movy_multi_role_subcommands.py:110` assertiert `--test-ty suilend::tests::test_borrow:0/0x2::sui::SUI`. → **funktional korrekt, KEIN Defekt, kein Eingriff** (genau der Fall „kein blindes Löschen funktionaler Flags“).
- **Schluss:** Kein realer Pfad emittiert ein ungültiges `--test-ty`; der Vertrag wird zusätzlich nativ gepinnt (alle Subcommands, nie `--test-ty`).

## 4. Neue Tests (5; `pkg162_framework_adapter_role_cli.rs` jetzt 15 Tests, `d6d2b5e8…` → `a198e413…`)

| Test | Deckung |
|---|---|
| `bridge_sui_test_args_never_emit_fuzz_only_typed_bug_abort` | NEGATIV: typed_bug_abort=true + SuiTest → kein `--typed-bug-abort`; gültige SuiTest-Oberfläche (-r, --object-mapping) bleibt |
| `bridge_fuzz_keeps_typed_bug_abort_and_never_emits_test_ty` | POSITIV+NEGATIV: Fuzz behält `--typed-bug-abort` (SuiFuzzArgs) und bekommt nie `--test-ty`/`--object-mapping` |
| `bridge_fuzz_drops_sui_test_only_object_mappings` | NEGATIV: sui-test-only `--object-mapping` wird auf Fuzz gedroppt (Astra-P0-Vertrag) |
| `bridge_sui_test_invalid_object_mapping_still_fails_closed` | NEGATIV: fehlende echte Typbindung fail-closed am Bridge-Builder (R4-Vertrag unverändert) |
| `bridge_flag_matrix_matches_vendored_movy_parser` | Matrix: für JEDES Subcommand, das baut: nie `--test-ty`; `--typed-bug-abort` nur auf Fuzz; `--object-mapping` nur auf SuiTest |

VM2-ZERO-ALL-Movy- und VM1-Pfad-Abdeckung bleiben durch die bestehenden Tests der Datei erhalten (`vm2_zero_all_movy_blocks_fuzz_and_sui_test_paths`, `typed_gate_is_bound_to_r4_spawn_decision_api`, `vm1_and_unmanaged_roles_keep_building`).

## 5. Native Validierung (VM2 Ersin5, exklusiver Single-Writer-Slot)

Slot: `CARGO_INCREMENTAL=0 RUSTFLAGS='-C debuginfo=0' --locked -j2`, rustc/cargo 1.101.0, PATH mit pyarrow-Venv; vor Start `pgrep cargo` leer, nach Ende `NO_CARGO_RUNNING`; je Run Log + echte RC + log-sha256(16) unter `setup-logs/native-flagclosure/` (inkl. `source-anchor.sha`). Sequenz 15:14:22Z–15:15:10Z (FLAGCLOSURE_PID 37687).

| Run | RC | Dauer | Ergebnis |
|---|---|---|---|
| c01-cargo-check | 0 | 11 s | fix-kompiliert clean |
| c02-lib | 0 | 14 s | **161/161** (Bridge-In-File-Tests unverändert grün) |
| c03-pkg162_framework_adapter_role_cli | 0 | 17 s | **15/15** — alle 5 neuen Tests namentlich grün |
| c04-pkg162_role_spawn_guard | 0 | 4 s | **45/45** |
| c05-movy_guardrails | 0 | 0 s | **3/3** |
| c06-v21_e2_tech_and_loop_regressions | 0 | 1 s | **14/14** (Caller-Kompatibilität) |
| c07-pkg33_parallax_bcs_and_prover_bridge | 0 | 1 s | **6/6** (weiterer build_movy_cmd_args-Konsument) |

rustfmt: Write + Re-`--check` clean (lokal rustfmt 1.10.0-stable); lokale Vorprüfung `cargo check --lib` rc=0 (20 s).

## 6. Grenzen & Follow-ups

1. fa.rs-Legacy-Fuzz-`--test-ty`-Emission bleibt **dokumentiert-latent** (Datei in diesem Claim gesperrt; kein realer Emitter heute) — Empfehlung an Folge-Owner.
2. movy-Katalog-Pins (frameworks.json) veraltet gegenüber vendored Baum (§1) — SSOT-Auffrischung empfohlen.
3. E2=0/E3=0; kein Produktivstart, Runbook §6-Gates unverändert; keine Movy-Ausführung auf VM2.

## 7. Verträge & Dateien

- Geändert (Worktree, dirty, kein Commit): `rust_controller/src/vm_execution_bridge.rs` (ein Block: SuiTest-Arm), `rust_controller/tests/pkg162_framework_adapter_role_cli.rs` (5 Tests + Imports), NEU dieser Report. Keine anderen Dateien.
- F-27/F-28 unberührt; 0 Mainnet-TX; keine DB-/Graph-Zugriffe; keine Secrets.
- VM2-Evidenz: `setup-logs/native-flagclosure/` (summary.tsv, *.rc, *.logsha, source-anchor.sha), `setup-logs/backup/vm_execution_bridge.rs.eae77c1a.bak`.

---
*Verfasst von shadow-framework-engineer im exklusiven PKG162-R4-SUITEST-FLAG-CLOSURE-Claim. E2=0, E3=0; alle RCs/Zeiten/Testzahlen sind echte Subprocess-Messwerte von shadow-vm2 (Ersin5).*