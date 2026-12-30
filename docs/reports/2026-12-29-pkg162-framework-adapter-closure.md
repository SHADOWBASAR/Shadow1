# PKG162-FRAMEWORK-ADAPTER-CLOSURE — Movy-CLI-`--object-mapping`-Defekt in `framework_adapters.rs` nativ geschlossen (R4 §6.2-Follow-up)

- **Task-ID:** PKG162-FRAMEWORK-ADAPTER-CLOSURE (Fortsetzung von PKG162-ERSIN5-VM2-FULL-FRAMEWORK-SETUP; setzt die R4 §6.2-Folge-Empfehlung 1:1 um)
- **Datum:** 2026-12-29 | **Agent:** shadow-framework-engineer
- **Claim (eingehalten):** Restfix NUR `rust_controller/src/framework_adapters.rs` + NEU `rust_controller/tests/pkg162_framework_adapter_role_cli.rs` + dieser Report. **KEINE** Edits an main.rs/scheduler.rs/vm_execution_bridge.rs; kein Commit/Push/Deploy. VM2-Nativläufe im exklusiven Cargo-Slot (Single-Writer), Remote-Backup no-clobber.
- **E-Status:** E1-nativ (echte Subprocess-RCs, Logs und log-SHA256 je Run auf VM2 Ersin5). **E2 = 0, E3 = 0, full_loop_accepted = false.**

## 1. Ausgangsbefund (R4 §6.2, unverändert vererbt)

`UnifiedFrameworkController::build_movy_autonomous_cli_args` (vor Fix: Z. 712 ff.) konstruierte `vec!["sui", "fuzz"]` und hängte bei nicht-leeren `object_mappings` `--object-mapping {param}={object}` an die **fuzz**-Argumente — doppelter Verstoß: falscher Subcommand UND falsches Wertformat `param=object` statt des Upstream-Formats `<type>/0x<object_id>` (`SuiTestArgs.object_mapping`, validiert durch `resolve_object_mapping` in `external_frameworks/movy/crates/movy/src/sui/test.rs`, Z. 74/140/199). Ein Rollen-Gate fehlte zusätzlich. Der Defekt war **latent**: alle Live-Caller (nur In-File-Tests sowie `tests/v21_e2_tech_and_loop_regressions.rs` Z. 584/595) rufen mit **leeren** Mappings auf (dann korrekter `-l`/`--objects`-Pfad). Caller-Suche: `git grep build_movy_autonomous_cli_args` = ausschließlich framework_adapters.rs (4 Stellen) + v21 (2 Stellen).

## 2. Fix (R4-API 1:1 übernommen; Zeilenanker nach rustfmt)

| Befund | Fix | Anker (nach rustfmt) |
|---|---|---|
| Mapping-Liste untypisiert `(String, String)` mit Parameternamen-Semantik | Typisierung auf den Bridge-R4-Typ `&[MovyObjectMapping]` übernommen; Signatur sonst unverändert (alle bestehenden Caller übergeben `&[]` und bleiben kompilierbar — nativ per `f05-v21-caller-compat` bewiesen) | Z. 728 (Legacy-Signatur), 814 (typisierte Fn) |
| `--object-mapping` auf `sui fuzz` + `param=object`-Werte | Nicht-leere Mappings schalten auf `movy sui test` und delegieren an `VmExecutionBridge::build_movy_cmd_args(MovySubcommand::SuiTest, …)` — den einzigen R4-validierten Builder, der `--object-mapping <MoveType>/0x<object_id>` mit echtem Typbindungszwang (fail-closed `Err`) emittiert; Legacy-Entry leitet dorthin weiter (`fail closed`-expect) | Early-Return Z. 732–745; neue Fn Z. 810–892; Mapping-Else-Zweig der Legacy entfernt (jetzt reiner `--objects`-Fan-out) |
| Fehlendes Rollen-Gate | Zentraler R4-Chokepoint `movy_subcommand_spawn_decision_for_role` vor dem Argumentbau: VM2 `azure_heavy_verifier` = ZERO ALL Movy blockt **beide** Pfade (SuiFuzz UND SuiTest) mit `[FrameworkAdapterRoleGuard] movy … denied on role=…: <R4-Reason>`; VM1 erlaubt; unbekannt/leer = typisiertes `UnmanagedNode` ohne Verstummen auf einen VM-Vertrag | Match Z. 820–830 (Err-Format Z. 827) |
| `--test-ty`-Bare-Types wären auf `sui test` invalid (Upstream verlangt `<pkg::module::func>:<index>/<type>`) | `test_types` + Mappings → ehrliches fail-closed `Err` statt invalidem Flag | Z. 847–856 |
| `--typed-bug-abort`/Graphql-Flags sind fuzz-only (nicht Teil von `SuiTestArgs`/Bridge-SuiTest-Vertrag) | Delegierte `MovyExecutionOptions` setzen beide bewusst NICHT (Kommentar dokumentiert den Grund) | Z. 872–876 |
| Leerer-Mapping-Fuzz-Pfad | **Byte-identisch unverändert** (inkl. `--objects`-Fan-out, `--test-ty`, `--histories`, Snapshot-Safety-Assert) — Parität nativ per `f02-lib` (161/161), `f04` (45/45), `f05` (14/14) und Test `empty_mappings_keep_fuzz_path_…` | Z. 747–806 |

Imports: `use crate::vm_execution_bridge::{movy_subcommand_spawn_decision_for_role, MovyExecutionOptions, MovyObjectMapping, MovySubcommand, RoleSpawnDecision, VmExecutionBridge};` (Z. 37–41). `Path`/`MovySnapshotStoreConfig`/`Self::DEFAULT_*` waren bereits in Scope.

## 3. Tests

**NEU `rust_controller/tests/pkg162_framework_adapter_role_cli.rs` (SHA256 `d6d2b5e8409f5f7e…`) — 10 Tests, alle reine Builder-/Entscheidungstests (kein Prozess-Spawn, keine VM, kein Env-Mutation; Rollen explizit als String):**

| Test | Deckung |
|---|---|
| `empty_mappings_keep_fuzz_path_and_never_emit_object_mapping` | POSITIV-Parität: leerer-Mapping-Pfad bleibt exakt `sui fuzz` + `--objects`; `--object-mapping` nie auf fuzz |
| `object_mappings_switch_to_sui_test_with_type_slash_object` | POSITIV: Mappings → `sui test`; `--object-mapping <type>/0x<object_id>`; kein `=`; kein `--objects`/`--typed-bug-abort` auf test; `-l`, `--checkpoint`, `-r` vorhanden |
| `legacy_param_name_object_mapping_fails_closed` | NEGATIV: Legacy-Parameternamen (`pool`, ohne `::`) → should-panic fail-closed im untypisierten Entry |
| `typed_builder_rejects_invalid_object_mappings` | NEGATIV: 4 ungültige Bindungen (leerer Typ, Parameternamen, non-`0x`-Id, bare `0x`) → `Err` mit Upstream-Meldung |
| `vm2_zero_all_movy_blocks_fuzz_and_sui_test_paths` | NEGATIV: VM2 blockt beide Pfade; Marker + Rolle + R4-Reason (`ZERO ALL Movy`) |
| `vm1_and_unmanaged_roles_keep_building` | POSITIV: VM1 + None/unknown/leer bauen beide Pfade (UnmanagedNode ohne Default) |
| `typed_gate_is_bound_to_r4_spawn_decision_api` | API-Bindung: typed-Builder errt exakt iff `movy_subcommand_spawn_decision_for_role` = `RoleBlocked` (inkl. Anti-Spoofing `azure_heavy_verifier_v2`) |
| `test_types_are_rejected_on_the_sui_test_mapping_path` | NEGATIV: `--test-ty` + Mappings → fail-closed |
| `local_fork_rpc_is_carried_onto_the_sui_test_path` | POSITIV: :9005-Fork-RPC wird unverändert auf den test-Pfad getragen; keine Graphql-Flags |
| `multiple_mappings_emit_one_flag_each_in_order` | POSITIV: ein `--object-mapping` pro Eintrag, Input-Reihenfolge (Same-Typed-Akkumulation des Upstream-Parsers) |

**In-File (framework_adapters.rs `mod tests`):** +1 Test `test_build_movy_autonomous_cli_args_object_mappings_are_sui_test_only` (Z. 2387 ff.) → lib-Testzähler 160 → **161**.

## 4. Native Validierung auf VM2 (Ersin5) — exklusiver Cargo-Slot

Slot: `CARGO_INCREMENTAL=0 RUSTFLAGS='-C debuginfo=0' --locked -j2`, PATH mit pyarrow-Venv `/srv/shadow/venvs/shadow/bin`, rustc/cargo **1.101.0**; Single-Writer (vor Start `pgrep cargo` leer; nach Ende `NO_CARGO_RUNNING`); je Run persistenter Log + echte RC-Datei + log-sha256(16).

**Basis (Pre-Fix, `framework_adapters.rs` = `8ff3b5f9af64a658…`, Cargo.lock-Anker `f4243c7f…`/`9dc4c7e9…`; native Neuläufe gemäß Coordinator-Vorgabe statt Alt-Erfolge):**

| Run | RC | Dauer | Ergebnis |
|---|---|---|---|
| 01-cargo-check | 0 | 49 s | clean compile (5 Warnungen, unverändert fremd) |
| 02-lib | 0 | 48 s | **160/160** (0.40 s Laufzeit) |
| 03-pkg162_role_spawn_guard | 0 | 18 s | **45/45** (0.09 s) |
| 04-pkg162_ring_resonance | 0 | 0 s | **16/16** |
| 05-pkg162_economic_conservation | 0 | 1 s | **14/14** |
| 06-pkg147_parallax_timeout | 0 | 6 s | **13/13** (5.19 s Laufzeit) |
| 07-pkg30-pyarrow-venv | 0 | 5 s | **46/46** (1.52 s; 0 pyarrow-Fehlerzeilen) — **die R4-§9-Umgebungslücke (2× ModuleNotFoundError pyarrow) ist auf Ersin5 geschlossen** |

**Fix-Phase (`framework_adapters.rs` = `1aca4baa0fdb6a23…`, NEU Test = `d6d2b5e8409f5f7e…`, Cargo.lock unverändert `f4243c7f…`):**

| Run | RC | Dauer | Ergebnis |
|---|---|---|---|
| f01-cargo-check | 0 | 11 s | fix-kompiliert clean |
| f02-lib | 0 | 13 s | **161/161** (neuer In-File-Test grün) |
| f03-pkg162_framework_adapter_role_cli (NEU) | 0 | 18 s | **10/10** — echte Lib-Recompile 17.8 s im Log; alle 10 Tests namentlich grün |
| f04-pkg162_role_spawn_guard (Regression) | 0 | 3 s | **45/45** |
| f05-v21_e2_tech_and_loop_regressions (Caller-Kompat) | 0 | 1 s | **14/14** — Signaturänderung bricht keinen Caller |

Log-SHA256(16): Basis `48950b2a…` (01) … `db8be46d…` (07); Fix `dbb3e270…` (f01) … `9e99dd34…` (f05) — vollständig unter `setup-logs/native-baseline/` und `setup-logs/native-fix/` (inkl. `summary.tsv`, `*.rc`, `*.logsha`, `source-anchor.sha`).

## 5. rustfmt + lokale Vorvalidierung

- `rustfmt --edition 2021` Write + Re-`--check` **clean** auf beiden Dateien (lokal rustfmt 1.10.0-stable; VM2-Komponente 1.12.0-stable installiert).
- Lokal (Windows-Worktree): `cargo check --lib` rc=0 (1 m 01 s) nach Formatierung; voller Compile von Lib UND Test-Target bis zum Linker OK. Der lokale Test-**Link** scheiterte an der Windows-mingw-Umgebung (`ld: cannot find -lsqlite3`) — reine Umgebungs-Lücke (Muster wie R4 §9 pkg30), KEIN Code-Pfad; autoritativ sind die VM2-Nativläufe (Linux-Link grün).

## 6. Ehrliche Grenzen & Follow-ups

1. **Latenter Folgebefund (NICHT gefixt — außerhalb des engen Restfix, nur gemeldet):** `--test-ty` ist auf dem **fuzz**-Pfad kein valides Upstream-Flag (`SuiFuzzArgs`, `sui/env.rs` `FuzzTargetArgs`/`SuiTargetArgs` haben kein `test_ty`; nur `SuiTestArgs`). Der historische Fuzz-Pfad bleibt byte-identisch, d. h. nicht-leere `test_types` auf fuzz wären weiterhin ein CLI-Parse-Fehler. Alle Live-Caller nutzen heute leere `test_types` (bis auf den historischen In-File-Test). Empfehlung an Folge-Owner: fuzz-Pfad-Validierung analog diesem Closure.
2. **Bridge-SuiTest-Arm** emittiert `--typed-bug-abort`, falls `options.typed_bug_abort = true` — `SuiTestArgs` kennt dieses Flag nicht (latent invalid; Bridge-Edits waren für diesen Claim gesperrt → nur gemeldet). Meine delegierten Optionen setzen es bewusst `false` (Z. 872–876).
3. Pin-/Katalog-Drifts (sui 1.69.1 → mainnet-v1.69.2, Revela-Release-Binary vs. Katalog-Quell-Build-Pin, knowdit-Patch-SHA `68691c1a…` vs. Katalog `7d2ba305…`) — dokumentiert im Setup-Report §4.
4. Basisläufe nutzten den warmen Target-Cache des Staging-Bundles (Quell-Anker-SHAs belegen den Stand); die Fix-Phase kompilierte die geänderte Lib **echt neu** (17.8 s Compile im f03-Log).
5. **Kein Produktivstart**: Runbook §6-Gates unverändert; §8-Schritte (Golden-Bundle/Snapshots/Fabric/Produktivstart/Commit) NICHT vorweggenommen. Coordinator-Precheck (Bundle ≠ r2, 4 Drifts + fehlende `tests/test_ersin5_dual_vm_bicep.py`) bleibt maßgeblich; bereinigter Source-Sync nach SSOT-/Source-Freeze erforderlich.

## 7. Verträge

- git status (Worktree) belegt exakt 4 Dateien dieser Aufgabe: `M rust_controller/src/framework_adapters.rs`, `?? rust_controller/tests/pkg162_framework_adapter_role_cli.rs`, `?? scripts/ops/setup_ersin5_vm2_frameworks.sh`, `?? docs/reports/2026-12-29-ersin5-vm2-framework-setup.md` (+ dieser Report). Keine main/scheduler/bridge-Edits, kein Commit/Push/Deploy.
- F-27: `lib.rs` unangetastet (`pub mod monitor;` intakt, 28 Crate-Bindung unverändert); F-28: keine DB-/Graph-Resets, keine Swarm-Kills, 0 Mainnet-TX, keine Credential-/Gateway-/Modell-Änderungen, keine Secrets.
- **VM2 ZERO ALL Movy:** movy nirgends installiert/gebaut/gestartet (Setup-Report §5); der Adapter selbst blockt die VM2-Rolle nun zusätzlich typed (Test `vm2_zero_all_movy_blocks_fuzz_and_sui_test_paths`).

## 8. Dateien & Evidenzpfade

- Repo (Worktree, dirty): `rust_controller/src/framework_adapters.rs` (Restfix), `rust_controller/tests/pkg162_framework_adapter_role_cli.rs` (NEU), dieser Report.
- VM2 `/srv/shadow/staging/pkg162-ersin5-20261229/setup-logs/`: `native-baseline/` (7 Runs), `native-fix/` (5 Runs), `backup/framework_adapters.rs.8ff3b5f9.bak` (Remote-Vorher-Stand, no-clobber), Runner-Skripte (Betriebsartefakte, nicht Repo).

---
*Verfasst von shadow-framework-engineer im exklusiven PKG162-FRAMEWORK-ADAPTER-CLOSURE-Claim. E2=0, E3=0, full_loop_accepted=false; alle RCs/Zeiten/Testzahlen sind echte Subprocess-Messwerte von shadow-vm2 (Ersin5).*