# NATIVE-MOVY-SENTINEL-20261218 — Linux-Inventar

**BLOCKED.** Kein exklusiver Build-Writer-Claim, kein verifizierter getrennter Cache-/Target-Pfad, kein aktueller Linux-Guard-Preimage. Kein Test gestartet; kein GitHub-ENOSPC-Retry, neuer Runner, Cleanup, Commit oder Push.

## Befunde und Exitcodes

- Lokaler git status --short zeigt bereits zahlreiche fremde Änderungen, u.a. external_frameworks/movy/crates/movy/src/sui/fuzz.rs. git log -1: 148df9feba91e9335897158085fac5ffac572390, Exit 0. git show --stat 5cd9c7d9: Guard-Änderung, Exit 0. Test in external_frameworks/movy/crates/movy/src/analysis/export_repo_info.rs:140 vergleicht bei bestehender DB bzw. -wal/-shm Bytes, SHA256, Länge, mtime, readonly und Nachbarn vor/nach Abweisung, vor Package-Walk.
- docs/reports/2026-12-18-z3-ci-budget-fix.md: GitHub-Job 50141540066: 60-MB-Freiraumwarnung, anschließend ENOSPC beim Archivieren vendored z3-sys/libz3_sys-...rlib; Cargo Exit 101, Sentinel nicht ausgeführt. Früherer /tmp/cc*.s-ENOSPC-Beleg: docs/reports/2026-12-17-movy-ci-z3-disk-fix.md. Peak unbekannt; weder 10 noch 40 GiB bewiesen. Größerer Runner-Vorschlag zurückgenommen, Workflow unverändert.
- Azure SSH (BatchMode, StrictHostKeyChecking, ConnectTimeout=6), 2026-12-18 02:30:29 UTC: Gast /opt/shadow/current HEAD 290d4f057411f11803c1e88b485d8aef36b93019, also nicht 5cd9c7d9. df -h: /mnt 295G gesamt, 113G belegt, 167G frei; Root 124G/61G/64G. du -sh /mnt/build_movy samt target: KEINE Ausgabe bei unterdrücktem stderr; Existenz, Cache und Größe nicht belegt. cargo --version: command not found im nichtinteraktiven PATH. ps-Filter durch Shell-Quoting fehlgeschlagen ([r]ustc usw.: command not found), also kein gültiger Aktiv-Build-Check. SSH-Gesamtaufruf Exit 0 durch letzten Teilbefehl; Zwischenfehler ausdrücklich nicht Exit 0. Keine VM-Writes.
- Azure-Bericht docs/reports/2026-12-18-azure-owner-canary.md: historisch rund 170 GiB /mnt frei, aber Azure-Operator besitzt Services/IPC. Secondary nach docs/reports/2026-12-18-gcp-capacity-remediation.md rund 125 GiB frei; exklusiver GCP-Operator und ausstehender Primary-Checksum, kein Cache-/Guard-Beleg. Primary: Vollbuild untersagt. Freier Speicher ist weder exklusiver Scratch noch Peak-Garantie. /mnt/build_movy möglicherweise aktiv/groß: nicht übernehmen oder bereinigen.

## Präzise Anfrage an Azure-VM-Operator

Zuerst selbst nur lesend, mit **separaten Exitcodes**: date -u; git -C /opt/shadow/current rev-parse HEAD; df -h /mnt; du -sh /mnt/build_movy /mnt/build_movy/target und autorisierte Cargo-Cache-Pfade; command -v cargo; cargo --version; pgrep -af 'cargo|rustc|cmake|cc1plus|ninja'. Besitzer, Belegung, aktiven Build, Toolchain und Cachekompatibilität nachweisen. Separaten Source-Checkout mit exakt dem Guard-Test aus 5cd9c7d9 und dessen git status/SHA belegen. Separaten absoluten Target-/TMP-Pfad und dessen Mount, Nichtvorhandensein oder dokumentierten Preimage, exklusiven Writer-Claim und Reserve für aktive Workloads bestätigen. Weder in /opt/shadow/current noch /mnt/build_movy schreiben; kein fremdes Ziel überschreiben. Nur Azure-Operator kann diesen Scratch-Claim/Source-Staging genehmigen. GCP-Operator ist kein impliziter Ersatz.

**Erst danach** mit tatsächlich bestätigten absoluten Pfaden:

    CARGO_TARGET_DIR=/mnt/<exklusiv-bestaetigtes-target> TMPDIR=/mnt/<exklusiv-bestaetigtes-tmp> cargo test --locked --manifest-path /mnt/<bestaetigter-source>/external_frameworks/movy/Cargo.toml -p movy existing_db_or_each_sidecar_fails_before_package_walk_and_preserves_neighbors -- --nocapture

Ein konkreter EXISTIERENDER und freigegebener absoluter Target-Pfad ist noch nicht nachgewiesen; Platzhalter sind keine Ausführungsfreigabe. Start-/Peak-/End-df, Cargo-Exitcode und tatsächliches Sentinel-Resultat protokollieren. Test nicht gestartet, daher kein Test-Exitcode; E1-Reads sind nicht E2, E3=0 und full_loop_accepted=false.
