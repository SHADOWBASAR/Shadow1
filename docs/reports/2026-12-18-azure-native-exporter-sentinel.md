# Azure native Movy exporter sentinel — 2026-12-18

**Task:** `AZURE-NATIVE-MOVY-EXPORTER-SENTINEL-20261218`. **Urteil: BLOCKED vor Testausführung.** Der native, exakt commitgebundene Sentinel-Build erreichte den vendored `z3-sys`-C++-Build und scheiterte dort an fehlendem C++-Header `<format>`; der Test `existing_db_or_each_sidecar_fails_before_package_walk_and_preserves_neighbors` wurde nie gestartet. Kein PASS behauptet, kein GitHub-Job wiederholt, keine Solver-Dependency-/Toolchain-/Cache-Änderung, kein produktiver DB-/Graph-/Corpuszugriff, kein Controller-Restart und kein Commit/Push. Nur dieser Bericht geschrieben.

## Präflight — einzeln gemessene Exitcodes

Azure `shadow-azure-worker`, SSH read-only, `2026-12-18T02:33:55Z`, Gesamt `AZURE_PREFLIGHT_RC=0`; jedes Unterkommando gab eigenen RC:

- `date -u`: RC `0`.
- `git -C /opt/shadow/current rev-parse HEAD`: RC `0`, Gast `290d4f057411f11803c1e88b485d8aef36b93019`, nicht Guard-Commit `5cd9c7d9`.
- `df -h /mnt`: RC `0`, `/dev/sdb1` ext4, 295G total / 113G used / 167G available (41%). `findmnt -T /mnt`: RC `0`, `/dev/sdb1`, `ext4`, `rw,relatime`. Root: 64G frei; SHM: 32G frei.
- `du -sh /mnt/build_movy` und `/mnt/build_movy/target`: jeweils RC `1`, beide Pfade fehlten. Es wurde nichts daraus gelöscht oder übernommen.
- `/home/azureuser/.cargo/bin/cargo --version`: RC `0`, `cargo 1.100.1 (3acc79c0c 2026-11-05)`; nichtinteraktiver PATH wurde nicht vorausgesetzt.
- `ps` auf `cargo|rustc|cmake|cc1plus|ninja|ld|collect2`: RC `0`, **keine** Treffer vor dem eigenen Test. `/home/azureuser/.cargo` und `/mnt/shadow_nvme` waren azureuser-owned. Neue, zuvor nicht vorhandene Scratchbasis und alle Unterpfade mit read-only Python bestätigt: `PATH_GATE_RC=0`, freie Reserve `179135885312` B / 166.83 GiB.

## Gebundene Quelle und Scratch

Der lokale Desktop enthielt fremde Änderungen außerhalb des Scope; `external_frameworks/movy/Cargo.toml`, `Cargo.lock` und `crates/movy/src/analysis/export_repo_info.rs` waren nicht dirty. `git diff --name-only 5cd9c7d9..HEAD` auf genau diesen Pfaden war leer. `git archive 5cd9c7d9 -- external_frameworks/movy` ergab `ARCHIVE_RC=0`, 4,249,600 B, SHA-256 `5750be1f98410a2feea73f16f1bf4e854fc737883f5261f9efb3ccef67967277`, 559 Archiveinträge, `Cargo.lock` vorhanden, `target/`-Einträge 0. Der Commit besitzt 454 getrackte Movy-Dateien.

Neue ausschließliche Azure-Pfade (keine Überschneidung mit `/mnt/build_movy`, Produktion oder Jetson-Scratch):

```text
/mnt/shadow_nvme/movy_export_guard_5cd9c7d9_20261218/
  source/    target/    tmp/    source.tar    cargo_test.log
```

`mkdir` RC `0`, SCP RC `0`, Gastarchiv-SHA gleich, Entpacken/Hash/df `SCRATCH_EXTRACT_RC=0`. Gastquellhash: `Cargo.lock` `a8e047243aaad1547aced29dfc5f66855c7c15b56045594046d84d974925f285`; `export_repo_info.rs` `206fca8627f3fce717848b85c09be943526a942612d36a7d598e43a77a39272f`.

## Nativer Testversuch und Ressourcenbeleg

Der tatsächlich gestartete, isolierte Befehl war:

```text
CARGO_TARGET_DIR=/mnt/shadow_nvme/movy_export_guard_5cd9c7d9_20261218/target
TMPDIR=/mnt/shadow_nvme/movy_export_guard_5cd9c7d9_20261218/tmp
CARGO_BUILD_JOBS=4 CARGO_INCREMENTAL=0
/home/azureuser/.cargo/bin/cargo test --offline --locked \
  --manifest-path /mnt/shadow_nvme/movy_export_guard_5cd9c7d9_20261218/source/external_frameworks/movy/Cargo.toml \
  -p movy existing_db_or_each_sidecar_fails_before_package_walk_and_preserves_neighbors -- --nocapture
```

Start `2026-12-18T02:38:16.411278Z`: 178,889,121,792 B frei, mit konservativer eigener Kill-Schwelle 75,161,927,680 B / 70 GiB. Der Überwachungsprozess maß alle fünf Sekunden und hätte nur die eigene Cargo-Prozessgruppe bei Unterschreitung gestoppt. Der äußere SSH-Wrapper erreichte nach 30 Minuten die Toolzeitgrenze (Completion Code `1`); sein unvollständiger Anfangsauszug ist **kein** Cargo-Testresultat.

Der anschließende Gastreadback um `03:08:56Z` zeigte, dass die eigene Cargo-PID `3723049` weiterlief, aber keine `rustc`-Prozesse mehr. Scratch `target` war 8.8 GiB, tmp 1.9 MiB, `/mnt` 158 GiB frei. Der Log zeigte den tatsächlichen Buildblocker innerhalb des **isolierten** `z3-sys`-Out-Verzeichnisses:

```text
.../z3/src/ast/array_decl_plugin.cpp:20:9: fatal error: format: No such file or directory
#include<format>
gmake ... Error 2
cmake-0.1.58 build script panicked: command did not execute successfully, got exit status: 2
```

Der Testprozess wartete trotz dieses Buildfehlers weiter. Um keine unbestimmte eigene, bereits fehlgeschlagene Scratch-Cargo-Sitzung aktiv zu lassen, wurde **nur PID 3723049**, eindeutig mit dem oben genannten Scratch-Manifest/Target, kontrolliert mit `SIGTERM` beendet; kein fremder Prozess, kein `kill -9`, kein Service/Controller. `OWNED_CARGO_STOP_RC=0`, Gast meldete `CARGO_STOPPED`. Endreadback `03:09:58Z`: `/mnt` 158 GiB frei (44%), Scratch target 9.0 GiB, tmp 8 KiB, keine gemeldeten rustc/cmake-Prozesse. Der genaue Cargo-Exitcode nach SIGTERM ist **nicht verfügbar**; der reale native Build-/Teststatus ist daher **blocked by z3 C++ compilation**, nicht ein Sentinel-Test-Fail/Pass.

Die erste shell-basierte `find`-Inventur hatte Quotingfehler (`find: paths must precede expression`, Unterteil fehlerhaft); daraus wird keine Nichtmutation abgeleitet. Der Ersatz per Python lief `SENTINEL_DB_ENUM_RC=0` und meldete für den gesamten neuen Scratchpfad `count=0`, keine `.sqlite`, `.sqlite3`, `.db`, `-wal` oder `-shm`-Artefakte. Der Sentinel kam somit nicht bis zu einer Scratch-DB-Erzeugung und berührte keine vorhandene DB/Sidecars. Guard-Verweigerung bestehender DB/WAL/SHM ist weiterhin nur Quell-/Fixturevertrag dieses Commits, nicht nativer Azure-Testbeleg.

## Nächster minimaler Fix

Der Blocker ist keine ENOSPC-Rekurrenz: Startreserve ~166.6 GiB, beobachtete Scratchzunahme ~9 GiB, Ende 158 GiB, Schwelle nie erreicht. Der nächste disjunkte Framework-/Toolchain-Owner muss auf einem isolierten Linux-Builder die von vendored `z3-src-416.0.2` benötigte C++-`<format>`-fähige Toolchain feststellen/reparieren oder eine bereits kompatible **unveränderte** Toolchain bereitstellen. Kein Solver-Dependency-Update, kein Cargo-Cache-Cleanup, keine Workflow-Änderung ohne eigenen Claim. Danach denselben commitgebundenen Scratch-Test wiederholen und erst dann Testcount/Cargo-Exit/Sentinel-Nichtmutationsbeleg berichten.

`E1`–`E3` unverändert: kein E2, `E3=0`, `full_loop_accepted=false`; F-27/F-28 und Movy v0.0.4 erhalten.

## GCC-13 / C++20 follow-up — NATIVE-Z3-GCC13-20261218

A new, sole-writer isolated follow-up was performed after the prior scratch Cargo process was confirmed absent (`PREPROBE_RC=0`: no cargo/rustc/cmake process and no systemd jobs). Read-only toolchain facts: `/usr/bin/g++-13 --version` RC0 = 13.4.0; `/usr/include/c++/13/format` exists. The old target/CMakeCache remained untouched. A new UUID-only compile probe under `/mnt/shadow_nvme/z3_format_probe_20261218/eeb8be51-8ba2-4715-8601-496794854ffe` used `/usr/bin/g++-13 -std=c++20`; compile RC0 and executable `FORMAT_PROBE_RC=0` (source SHA `22f7b786...`, exe SHA `a1091b02...`). Thus GCC13 can compile and execute the required `std::format` example.

A fresh Cargo scratch was created without reusing the old target/CMakeCache: `/mnt/shadow_nvme/movy_export_guard_gcc13_20261218/7cbf3b08-d7b7-4333-b94d-2902c8d6e4fb/{source,target,tmp}`. The old source tar was rehashed `5750be1f...`; a first safety assertion rejected only the two expected parent directory entries (`external_frameworks`, `external_frameworks/movy`) before extraction (RC1). It created no source content. Read-only member inspection confirmed no links/traversal; a corrected extraction returned `FRESH_EXTRACT_RC=0`, 559 members, Cargo.lock SHA `a8e04724...`, guard source SHA `206fca86...`, start free space `164651122688` B.

The **single** requested locked/offline Cargo test was started with fresh `CARGO_TARGET_DIR`, fresh `TMPDIR`, `CC=/usr/bin/gcc-13`, `CXX=/usr/bin/g++-13`, 70-GiB minimum free-space gate and 25-minute elapsed gate. Start at `2026-12-18T03:52:46Z`, free `164650930176` B. It did not reach `z3-sys` during the allowed 25 minutes: reconciliation found no fresh `z3-sys/*/out/build/CMakeCache.txt`, therefore **no effective `/usr/bin/g++-13` CMakeCache receipt exists**. Its log ended in regular Sui/Movy dependency compilation; no test binary/result line appeared. The wrapper enforced the elapsed bound and returned `GCC13_SENTINEL_WRAPPER_RC=75`; this is a controlled bounded timeout, not Cargo/test success or an observed compiler failure.

At reconciliation (`04:18:26Z`): no cargo/rustc/cmake process, `/mnt` 146 GiB free; fresh target 7.6 GiB, tmp 8 KiB, source 5.2 MiB. Scratch DB/sidecar inventory empty. The earlier minimal GCC13 probe proves `<format>` support, but the required native Movy sentinel remains **not executed to its test assertion**. Do not retry this same test automatically. The next owner decision is whether a longer explicitly approved isolated time budget or a compatible prebuilt/cache strategy is justified; any such run must again prove fresh CMakeCache compiler selection and preserve the no-DB guard scope.
