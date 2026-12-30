# PKG162-ERSIN5-VM1-MOVY-SETUP — Movy v0.0.4-Toolchain auf shadow-vm1 (Ersin5) + native Prüfung

- **Task-ID:** PKG162-ERSIN5-VM1-MOVY-SETUP
- **Datum:** 2026-12-29 (Europe/Berlin); Lauffenster 14:46:20Z–15:40:30Z (UTC)
- **Agent:** shadow-fw-movy (einziger Setup-Writer auf VM1)
- **Ziel:** shadow-vm1, 20.7.147.218 / 10.41.1.4, vmId ac0cda72-b870-46dc-b8dc-f4306c36faee, Subscription basar.ersin5 f0378b3f-2882-43e9-97ee-c07cd45d0ae6, RG rg-shadow-prod, Standard_E8bds_v6 (8 vCPU / 62 GiB sichtbar / 512-GiB-Bootdisk, Root ext4 495 G; 488 G frei bei Preflight, 452 G frei nach Lauf). Ubuntu 24.04.5 LTS, Kernel 7.0.0-1027-azure.
- **Rollenvertrag:** movy_only_primary — nur Movy auf VM1; alle 10 Movy-Subcommands erlaubt; keine anderen Frameworks installiert/gestartet; kein Produktivstart.
- **Quelle:** /srv/shadow/staging/pkg162-ersin5-20261229/repo (Bundle+Overlay-Transfer, kein .git) = Worktree feat/openclaw-sync HEAD 56d5a0b3405e8de6d2ace829f735f929f68fa5b6 + Overlay laut Runbook §4 (Base 52459499…, Overlay 657d57c5…, Manifest bf191c16…, 187 Dateien). **Coordinator-Precheck 2026-12-29:** 183/187 bytegleich, 4 Post-Bundle-Drifts, 45 Scratch-Artefakte — der Staging-Stand ist **NICHT r2-/Release-frei**; alle Belege dieses Reports binden an genau diesen Stand.
- **Quellbindung Movy:** external_frameworks/movy, Cargo.lock SHA256 a8e047243aaad1547aced29dfc5f66855c7c15b56045594046d84d974925f285 (Preflight hard-verifiziert gegen lokalen Worktree; identisch).
- **Evidenz-Stufen:** E1 = native Test-/Readback-Belege auf VM1 (unten, mit SHA-256 je Log); **E2 = 0** (kein externer Produktiv-Loop, keine Mainnet-TX, keine DB-/Graph-Zugriffe; Pyth/Hermes nur Konfigurationsprüfung ohne Auth); **E3 = 0; full_loop_accepted = false.**

## 1. Auftrag und Grenzen (eingehalten)

Installiert/dokumentiert: Rust stable/Cargo, Python-3.12-venv /srv/shadow/venvs/shadow mit .[graph,test], Sui CLI mainnet-v1.85.2, Movy v0.0.4 samt aller Build-/Laufzeitabhängigkeiten inkl. aller 10 Subcommands (TreeTracer/replay-seed/fuzz-one/analysis type-graph/call-graph/export-repo-info/sui static-analysis/sui test --object-mapping/trace-tx/build-deploy), lokale Fork-Voraussetzungen (wtdcode/sui v1.65.2-fuzz), Pyth/Hermes-Konfigurationsprüfung ohne Secretausgabe. Native Prüfung im exklusiven Cargo-Slot (CARGO_INCREMENTAL=0, RUSTFLAGS='-C debuginfo=0', -j2, --locked): cargo check external_frameworks/movy, movy-fuzz pkg162_ring_resonance_pool, relevante Movy-Suiten. Kein Cache-Clean, kein Commit/Push/Deploy, kein Produktivstart, VM2 nicht berührt (ZERO ALL Movy), alte VMs (57.162.26.130/135.222.208.253) nicht kontaktiert. Runbook §6 (Owner-Korrektur) beachtet: ein Writer pro Build-Verzeichnis, gemessene statt behauptete Zeiten, kein §8-Schritt (Cloud-Fabric/Snapshot/Golden-Backup/Produktivstart/SSOT-Commit) ausgeführt.

## 2. Erzeugte Artefakte (genau zwei, additiv)

| Datei | SHA256 | Ort |
|---|---|---|
| scripts/ops/setup_ersin5_vm1_movy.sh (v2) | 31d535c33af6141f6b92a85eabed7cc5454e6fbc1660c26f6e2aa5b69a4287c9 | lokal Worktree == VM1-Staging-repo (byteidentisch übertragen, scp) |
| docs/reports/2026-12-29-ersin5-vm1-movy-setup.md (dieser Report) | siehe Task-Antwort/Transfer-Receipt | lokal Worktree == VM1-Staging-repo |

Skript-Validierung: bash -n RC0 auf VM1 (ASCII/LF, file: Bourne-Again shell script). Ersetzte Vorversion v1 (SHA b83f99580390b6adbfd957475cc3c834bca482ea60c2726147e5399e3ba81b98) hatte einen falschen Sui-Fallback-Asset-Namen (s. §9 Abweichungen). Das Skript ist idempotent (SKIP-Guards je Phase) und enthält die komplette Native-Check-Sequenz hinter --native-check.

## 3. Ablauf und Messwerte (echte RCs, UTC)

| Phase | Inhalt | Ergebnis | Dauer/Messwert |
|---|---|---|---|
| 0 Preflight | Host/User/repo/Lock/Disk/sudo | RC ok | 14:53:03Z; Lock a8e04724… verifiziert; 488 G frei |
| 1 apt | 14 Pakete: build-essential, pkg-config, libssl-dev, libclang-dev, clang, cmake, graphviz, git, curl, ca-certificates, python3.12, python3.12-venv, python3.12-dev, zlib1g-dev | installiert im 1. Anlauf (14:47:44–14:47:56Z), im 2. Lauf SKIP | gcc 13.3.0, clang 18.1.3, cmake 3.28.3 |
| 2 Rust | rustup stable, minimal profile | rustc 1.101.0 (4fe83d837 2026-12-22), cargo 1.101.0 (6b5fa4792 2026-12-16), rustup 1.29.4 | ~9 s (1. Anlauf) |
| 3 Venv | python3.12 -m venv /srv/shadow/venvs/shadow; pip install /srv/shadow/build/pkg162-ersin5/py-pkg[graph,test] (Kopie von pyproject.toml+src/, Staging-Tree bleibt artefaktfrei) | Python 3.12.3, pip 26.3.1; IMPORTS_OK 14/14; sui-audit-workflow --help rc=0 | 1. Anlauf ~86 s |
| 4 Sui CLI | GitHub-API-Asset sui-mainnet-v1.85.2-ubuntu-x86_64.tgz (1093 MB, ~196 MB/s) zu /usr/local/bin/sui | sui 1.85.2-e36218779b8c; sui move --help rc=0 | 14:53:10–14:53:44Z; Tarball-SHA 674cd6c45b025242be13d70dc97e13924f1ac161ea1e5be048d28f02994c046f, Bin-SHA b70c3be045c71eaa25d5c3b5958b0ec565ef111ff47dfa49ba049a411aedb6dd |
| 5 Movy-Build | cargo build --locked -j8 -p movy (CARGO_INCREMENTAL=0, RUSTFLAGS='-C debuginfo=0', dev) | Finished in 25m53s; movy 0.0.4; 10/10 SUBCMD_OK; --object-mapping in movy sui test sichtbar | 14:53:44–15:19:39Z; Last 8.53/8 vCPU (1-min), RAM 3.5 GiB used / 59 GiB avail, kein OOM |
| 6 Fork | s. §8 | ok | 15:19:39Z |
| 7 Pyth/Hermes | s. §7 | ok (ehrliche Grenzen) | 15:19:39Z |
| 8 Native | s. §5 | 9/9 rc=0, 74 Tests grün | 15:19:39–15:40:29Z |

Gesamtlauf des abschließenden v2-Runs: 14:53:03Z → 15:40:30Z = **47 min 27 s** (Setup-Phasen 26 min 36 s, dominiert vom Movy-Build 25 min 53 s; Native-Prüfung 20 min 50 s, dominiert von n08-Kompilierung 15 min 57 s). Gesamt-Setup.log: SHA256 a02682c364a68fe19d96605f7ca1bd35369e3cf3a9708120376a5ca5113f9085 (94.278 Bytes), setup.rc = 0.

## 4. Installierte Versionen (Readbacks, alle rc=0)

- rustc 1.101.0 (4fe83d837 2026-12-22) · cargo 1.101.0 (6b5fa4792 2026-12-16) · rustup 1.29.4 (373310ae7 2026-12-15)
- Python 3.12.3 (venv /srv/shadow/venvs/shadow) · pip 26.3.1 · sui-shadow-audit-workflow 0.1.0 (+ CLI-Entry --help rc=0)
- Venv-Pakete [graph,test]: networkx 3.7, pandas 3.1.2, pyarrow 27.0.0, neo4j 6.4.1, z3-solver 5.5.0.0, duckdb 1.5.6, polars 1.44.2, ladybug 0.24.1, tree-sitter 0.25.2, pytest 9.2.0, fastapi 0.141.1, mcp 1.30.0, google-cloud-bigquery 3.47.2 — Import-Readback IMPORTS_OK 14/14 (inkl. sui_audit_workflow, google.cloud.bigquery)
- Sui CLI 1.85.2-e36218779b8c (exakt Katalog-Pin schemas/framework_capabilities_catalog.json id sui-cli, Version 1.85.2; Commit-Präfix e3621877 deckungsgleich mit PKG157-Beleg) — Move-v7-Fähigkeit gemäß Projektnutzung (sui move disassemble Move-v7, astra-Bericht Z. 291); sui move --help rc=0
- movy 0.0.4 (/usr/local/bin/movy, identisch zu target/debug/movy): 10/10 Subcommand-Help-Readbacks ok: sui trace-tx, sui fuzz, sui fuzz-one, sui test, sui build-deploy, sui replay-seed, sui static-analysis; analysis type-graph, call-graph, export-repo-info
- gcc 13.3.0 · clang 18.1.3 · cmake 3.28.3 · glibc 2.39-0ubuntu8.14 · System-OpenSSL 3.0.13 (30 Jan 2024) · vendored openssl-src 300.6.0+3.6.2

## 5. Native Prüfung im exklusiven Cargo-Slot — 9/9 rc=0

Slot-Disziplin: pgrep-cargo-Guard + flock auf /srv/shadow/runs/ersin5-vm1-movy-20261229/native/cargo-slot.lock (PID im Log); Umgebung je Run: cd external_frameworks/movy && CARGO_INCREMENTAL=0 RUSTFLAGS='-C debuginfo=0' cargo … --locked -j2; je Run persistentes Log + .rc + Receipt JSON mit log_sha256 unter native/logs bzw. native/receipts. Kein Cache-Clean. Slot-Freigabe per Script-Exit; pgrep -x cargo danach leer (SLOT_FREE_NO_CARGO).

| Run | Kommando | RC | Tests | Dauer | log_sha256 (8) |
|---|---|---|---|---|---|
| n01-cargo-check | cargo check --workspace | 0 | clean compile | 2m11s | b5f916be |
| n02-movy-fuzz-pool | cargo test -p movy-fuzz --test pkg162_ring_resonance_pool | 0 | **4/4** (hex_and_large_decimal, magic_numbers, metadata_strings_add_zero, metadata_mixed_with_numbers) | 1m12s | 292b93a6 |
| n03-fork-smoke | cargo test -p movy-fork-tests --test smoke | 0 | 1/1 (harness_boots_and_deploys) | 7s | 26a9e931 |
| n04-fork-test-mode | cargo test -p movy-fork-tests --test test_mode | 0 | 3/3 (init_can_be_called, manual_otw_can_be_instantiated, multi_tx_test_scenario_runs_in_execution) | 25s | 8b28a922 |
| n05-fork-tracer-hooks | cargo test -p movy-fork-tests --test tracer_hooks | 0 | 3/3 (u. a. before_instruction_reports_bytecode_values — TreeTracer) | 8s | bc807215 |
| n06-fork-build-isolation | cargo test -p movy-fork-tests --test build_isolation | 0 | 2/2 (install_dir_redirects_artifacts_off_source_tree, extra_sources_inject_into_root_test_build) | 26s | c373cef1 |
| n07-fork-misc | cargo test -p movy-fork-tests --test misc | 0 | 1/1 (targeted_deployment_pins_package_id) | 6s | a2b1bbdd |
| n08-movy-sui-cheats | cargo test -p movy-sui --test cheats_scenario_contract | 0 | 9/9 (reine Cheat-Backend-Verträge) | 15m58s (Kompilierung 15m57s, Tests 0.00s) | 20ebd2ec |
| n09-workspace-lib | cargo test --workspace --lib | 0 | **51/51** (movy-fuzz 29, movy-replay 9, movy-sui 8, movy-types 5, übrige Crates 0) | 17s | 7092481c |

**Summe: 74 passed / 0 failed / 0 ignored; NATIVE_SUMMARY runs=9 failures=0.** Damit sind die Movy-Seiten der alten R4-/Movy-Pool-v2-Belege auf Ersin5 durch native Neuläufe ersetzt (Coordinator-Vorgabe: alte Erfolge gelten auf Ersin5 erst nach Neuläufen). Alle Tests offline (synthetische Fixtures/Harness, lokale Move-dev-deps) — lokale Tests sind nie E2.

## 6. Toolchain-/Binär-Manifest (Runbook §6.1.2)

- Quell-SHA: Worktree HEAD 56d5a0b3405e8de6d2ace829f735f929f68fa5b6 + Overlay; movy Cargo.lock a8e04724…; Skript 31d535c3….
- Toolchain: rustc/cargo 1.101.0, rustup 1.29.4; Build-Flags CARGO_INCREMENTAL=0, RUSTFLAGS='-C debuginfo=0', --locked, dev-Profile.
- libc: Ubuntu GLIBC 2.39-0ubuntu8.14; ldd(movy) und ldd(sui): nur libstdc++.so.6, libgcc_s.so.1, libm.so.6, libc.so.6 (kein dynamisches libssl — OpenSSL vendored).
- OpenSSL: System 3.0.13 (nicht von movy genutzt); movy nutzt openssl-src 300.6.0+3.6.2 (vendored, statisch).
- Binaries: /usr/local/bin/movy SHA 2f1930e75e281793593277b579d2f8bf13e3192493b0f4634576a9694fb790b3 (== target/debug/movy); /usr/local/bin/sui SHA b70c3be045c71eaa25d5c3b5958b0ec565ef111ff47dfa49ba049a411aedb6dd; Sui-Release-Tarball SHA 674cd6c4…. Smoke-Readbacks: 10/10 movy-Subcommand --help, sui move --help, movy sui test exponiert --object-mapping.

## 7. Pyth/Hermes-Konfigurationsprüfung (ohne Secretausgabe)

- ENV-Präsenz (Namen, nie Werte): PYTH_HERMES_URL=UNSET, PYTH_HERMES_API_KEY=UNSET, HERMES_API_KEY=UNSET, PYTH_API_KEY=UNSET.
- shadow-env-Dateien: /srv/shadow/prod/shadow-env und /etc/shadow-audit/shadow-env existieren nicht (frische VM) — dadurch keine Key-Namen prüfbar; ehrlich als unkonfiguriert gemeldet.
- Hermes-Default https://hermes.pyth.network: Syntax OK; Erreichbarkeitsprobe HEAD / ohne Auth und ohne API-Pfad → HTTP 404 (Host antwortet; Root ohne Content; bewusst KEIN Aufruf von /v2/updates/… und keine Credentials — kein E2-Akt).
- /srv/shadow/prod/ipc vorhanden (Refresher-Schreibziel); /srv/shadow/prod/movy_runs fehlt → kein env.bin/master-env gestaged (frische VM; ehrliche Grenze für replay-seed/fuzz-Fortsetzung).
- scripts/ops/pyth_hermes_vaa_refresher.py --help aus dem Venv: rc=0 (importfähig, stdlib-only).

## 8. Lokale Fork-Voraussetzungen (movy Cargo.toml Block A)

- Aktiver Git-Dep-Block (A) vollständig aufgelöst und gebaut: wtdcode/sui branch v1.65.2-fuzz # 123bec1250e7fd8e7ced21110af7c0e64ec08eb6 (Branch-Rev exakt wie PKG157-Beleg), MystenLabs/sui-rust-sdk @ aef7655b45dcf3747281456f4999542dc52f6af6, MystenLabs/fastcrypto @ d2e2d13be3e550745739144e2a090b9675e4ffcb.
- ~/.cargo/git/checkouts: 13 Checkouts (u. a. sui-b1853b1acbe52912, sui-rust-sdk-fe7f6863fe645b2e, fastcrypto-9995504e1c5344d5, anemo, async-graphql, mysten-sim, nexlint, prometheus-parser, tabled, tidehunter, tokio-msim-fork, datatest-stable, async-task); Cache 644 M.
- In-tree: crates/movy-sui-stds/movy (lokale Move-dev-dep) und move/ vorhanden; test-data/counter/Move.toml nutzt lokale dev-dep (../../crates/movy-sui-stds/movy) → Move-Test-Builds offline-fähig, kein Git-Fetch für Movy-Std nötig (intree-Patch wirksam).

## 9. Ist-Zustand, Voraussetzungen, gemessener Nutzen, Restrisiken, Sync-Zeitpunkt

**Ist-Zustand:** VM1 besitzt eine vollständige, quellgebundene Movy-v0.0.4-Toolchain (Rust 1.101.0, Python-3.12-Venv mit graph/test-Extras, Sui CLI 1.85.2, movy-Binary 2f1930e7… auf PATH, Fork-Deps gebaut, Cargo-Warmcache). Kein Dienst gestartet, keine Units, kein Orchestrator.

**Voraussetzungen (gemessen):** Netz zu github.com (API+Release-Download), static.crates.io, pypi.org OK; 8 vCPU/62 GiB RAM; -j8-Build lief mit Last ~8.5/8 vCPU und nur 3.5 GiB RAM — Parallelität war RAM-/lastgerecht (Runbook §6.1.2), keine 15–20-min-/30–45-GiB-Behauptungen: gemessen 25 min 53 s Build, ≤3.5 GiB RAM.

**Gemessener Nutzen:** kompletter Setup+Prüflauf 47 min 27 s; 10/10 Subcommand-Readbacks; 9/9 Native-Runs rc=0 mit 74/74 Tests auf Ersin5-Neuläufen (inkl. pkg162_ring_resonance_pool 4/4, TreeTracer-Hooks, Build-Isolation, Test-Mode, Cheats-Verträge, movy-fuzz/movy-replay/movy-sui/movy-types Unit-Suiten); Cargo-Slot sauber geführt und freigegeben; alle Beweisstücke hashgebunden (Logs/Receipts unter /srv/shadow/runs/ersin5-vm1-movy-20261229/).

**Restrisiken / ehrliche Grenzen:**
1. **Nicht-r2-Quellstand:** Belege binden an den aktuellen Staging-Stand (Coordinator-Precheck: 4 Drifts, 45 Scratch, 183/187). Nach bereinigtem Source-Sync sind für r2 native Neuläufe erforderlich; die heutigen Ergebnisse gelten dann nur als Werkzeug-/Umgebungsvorlauf.
2. **Dev-Build:** movy ist als dev-Profile-Binary installiert (debuginfo=0). Für lange Fuzz-/Trace-Workloads ist ein Release-Build als Follow-up sinnvoll (Cargo-Warmcache vorhanden; eigener Lauf nötig).
3. **Pyth/Hermes unkonfiguriert:** keine ENV-Variablen, keine shadow-env-Datei, kein movy_runs/env.bin auf der frischen VM. Secret-Übernahme ist Owner-/Coordinator-Aufgabe; ich habe keine Secrets angefasst oder ausgegeben.
4. **Hermes-404:** HEAD / zeigt nur Host-Antwort; die API-Fähigkeit (VAA-Fetch) ist nicht verifiziert (bewusst, kein Auth).
5. **Bestehende Compiler-Warnungen** (fremde Claims, nicht behoben): unused workspace dep axum; unused_mut movy-fuzz/src/meta.rs:806; Warnungen in movy-replay/movy-sui/movy-fuzz/movy-static-analysis lib-Tests; future-incompat proc-macro-error2 v2.0.1, starlark v0.13.0. Keine Fehler, keine Test-Abschwächung.
6. **Suitenumfang:** die Movy-Suiten sind klein (74 Tests gesamt, mehrere 0.00 s) — Tiefe kommt aus den fork-tests (Offline-Executor) und movy-fuzz-Unit-Tests; kein On-Chain-/RPC-Test (per Vertrag ausgeschlossen).
7. **Anlaufhistorie (Abweichungen, behoben):** (a) erster Startversuch 14:46Z ohne Remote-Wirkung (PowerShell-Quoting); (b) v1-Lauf 14:47:44Z: Phasen 0–3 grün, Phase 4 rc=22/HTTP 404 wegen falschem Fallback-Asset-Namen (x86_64-unknown-linux-gnu.tgz statt ubuntu-x86_64.tgz) + zu engem API-Grep — in Skript v2 (31d535c3…) gefixt; (c) v2-Lauf komplett grün. v1-Installationsleistungen (apt/rustup/venv) über v2-SKIP+Readbacks belegt; v1-Log bewusst ersetzt (eigene Datei).

**Sync-Zeitpunkt-Empfehlung:** Der bereinigte Source-Sync kann jetzt erfolgen (mein Lauf endete 15:40:29Z, Cargo-Slot frei, kein Setup-Prozess mehr aktiv). Meine zwei Dateien (Skript+Report) sind Teil des Overlays und sollten in den Sync einfließen; r2-fähige Movy-Belege erfordern danach native Neuläufe auf dem bereinigten Stand (Skript --native-check, idempotent).

## 10. Schutzregeln

- **F-27:** keine Rust-Crate-Struktur geändert, kein Monolith, keine Cargo.toml-Mutation; nur additive eigene Pfade (venv, /srv/shadow/{build,tools,runs}, /usr/local/bin/{sui,movy}, apt, target/ im movy-Workspace).
- **F-28:** keine DB-/Graph-/Korpus-Resets, keine Swarm-Kills, keine Mainnet-Transaktionen, keine Gateway-/Credential-/ACL-Änderungen, keine Secrets in Logs (Pyth/Hermes nur Namens-Präsenz).
- **Kein Commit/Push/Deploy, kein Produktivstart, kein Cloud-Fabric-/Snapshot-/Golden-Backup-Schritt** (Runbook §6-Gates); alte VMs unberührt; VM2 unberührt.
- **E1/E2/E3:** E1 = native Neuläufe + Readbacks (§5/§4, Logs+Receipts hashgebunden); E2 = 0; E3 = 0; full_loop_accepted = false.

---
*Verfasst von shadow-fw-movy im exklusiven PKG162-ERSIN5-VM1-MOVY-SETUP-Claim; Laufwurzel /srv/shadow/runs/ersin5-vm1-movy-20261229 (setup.log a02682c3…, 9 Receipts). E2/E3-Status siehe §10.*
