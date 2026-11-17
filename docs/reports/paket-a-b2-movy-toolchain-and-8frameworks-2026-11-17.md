# Paket A1, A2 & B2 Verifikationsbericht: Movy Sovereign Core, `ethnum` Clean Build, Orchestrator-Schema & 8-Frameworks-Matrix

- **Owner:** `c083ca39-5fc9-40c5-b651-6dd33df915f0`
- **Coordinator (ARGON):** `fde26d1e-10ed-4d0b-9954-264020de7a88`
- **Git HEAD:** `e3134f01706c85967ff6868b6dcd0e2b1181a7df`
- **VM:** `shadow-control` (`shadow-511912`, `europe-west3-a`)

---

## 1. A1: Bidirektionale Movy-Vereinigung (`0` Hashes abweichend), Patchbundle & Live-Lauf

Alle **31** gegen Upstream `5f95c158aae470b9ffd90187a1d8ae4ad9040ae6` (`v0.0.4`) geänderten Movy-Dateien wurden verlustfrei zwischen lokal (`external_frameworks/movy/`) und VM (`/mnt/disks/shadow-data/upstream_frameworks/movy/`) auf bitidentische SHA256-Prüfsummen abgeglichen:

- **Lokal erhaltene/vorwärts übernommene Fixes:** `sui_fuzz.rs` (`edf46835ddc6e309844191256c5231985ac17cad2413859726c1a57491410b97` — atomares `dump_json`, `eval_metrics.cycle = cycle`, `coverage_hits`, `executions_total`, `cycle % 50` Live-Reload, 3 `f6_metrics_tests`; entfernte die 2 geclippten Kommentarzeichen der VM), `input.rs` (`502e2b12393e632588d96e61d22d0f3877b08e7145ecf70fbed9322d78a4f988` inkl. `fuzz_metadata_real_function_selection_and_witness_injection`), `self.flash` + `inject_m1_m8_and_witnesses` in `arg.rs` & `sequence.rs`.
- **VM-seitig erhaltene Fixes:** Zero-Panic-Guards (`arg.rs`, `havoc.rs`, `object_data.rs`, `sequence.rs`, `utils.rs`, `sched.rs`), `meta.rs` Boundary/IPC Magic Pool, `append.rs` Guard-Inversion Coin Split, `sui/fuzz.rs` Zero-Belobog Fast-Restore (`env.bin` + `fuzz_meta.json`), `protocol_config.move` Fix, `ethnum 1.5.3` (`Cargo.lock`), Portabilität durch Entfernen der ungenutzten absoluten VM-Pfad-Reexports `movy_adapter_*` aus `Cargo.toml` / `movy-fuzz/Cargo.toml` / `movy-fuzz/src/lib.rs`.
- **Schlüssel-SHA256 (Lokal == VM):**
  - [Cargo.toml](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy/Cargo.toml): `53e87da9319d471a29cea3e76a6b2b127eff83d40da5b8aa22441931a3022279`
  - [Cargo.lock](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy/Cargo.lock): `c6c4b9e08f8a83815d6650df82905bc624d1557acbb26f8f8a79c4e1e6f33a92`
  - [crates/movy-fuzz/Cargo.toml](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy/crates/movy-fuzz/Cargo.toml): `adaa9a6971140b2ad80851c49b2a741ce84e4684d60b341e3dd10a30144d6eaf`
  - [crates/movy-fuzz/src/lib.rs](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy/crates/movy-fuzz/src/lib.rs): `169925d7d33246c33b3baad8d3e2ed504976d6b0ef9db1a0348f3bb3394321b5`
  - [input.rs](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy/crates/movy-fuzz/src/input.rs): `502e2b12393e632588d96e61d22d0f3877b08e7145ecf70fbed9322d78a4f988`
  - [sui_fuzz.rs](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy/crates/movy-fuzz/src/operations/sui_fuzz.rs): `edf46835ddc6e309844191256c5231985ac17cad2413859726c1a57491410b97`
  - [solver.rs](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy/crates/movy-fuzz/src/solver.rs): `de5805f08d62e5fa179d7d247305183af94889dc7301413288c0e4a00672680a`
  - [executor.rs](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy/crates/movy-fuzz/src/executor.rs): `da5326ba35fa37ab4a39e8e2fb11c80938bbe932ecb51f14170475169983191d`
  - [tracer/fuzz.rs](file:///C:/Users/User/Desktop/Shadow1/external_frameworks/movy/crates/movy-replay/src/tracer/fuzz.rs): `c15a52e0300e0981d55992e16c00517bf5c4b681fa5664e0199e29399fab7a6f`
  - [patches/movy_v13_intree.patch](file:///C:/Users/User/Desktop/Shadow1/patches/movy_v13_intree.patch): `97057af7317361db32556994bb38c728c60d8c19cb1f698cf30612464e1b0891` (`git apply --check` auf `5f95c158` `RC=0`)
  - [config/_movy_patch_bundle.manifest](file:///C:/Users/User/Desktop/Shadow1/config/_movy_patch_bundle.manifest): LF-Digest `a80c6303a2355f8d5b3dd9e336ae8e1b488353d35e1355f960c2c381fafe52a7` (`31` Dateien), in [config/frameworks.json](file:///C:/Users/User/Desktop/Shadow1/config/frameworks.json) verankert.
- **Tests & Installation:**
  - `cargo test --release -p movy-fuzz --lib`: **9 passed, 0 failed**.
  - `cargo test --release -p movy-replay --lib`: **5 passed, 0 failed** (`tracer::fuzz`: **1 passed, 0 failed, 4 filtered out**).
  - Atomar installiert: `/usr/local/bin/movy` == `/mnt/disks/shadow-data/bin/movy` == `target/release/movy` == **`eb7ba3087e68c2ceb7961f08bcdfa79f61379c9770305a11a460c1d899513e7f`** (Backups `movy.bak`, `movy.bak_20261108` gesichert).
  - Isolierter Scallop-Lauf (ohne `-f`, `--cycle-limit 21`): `RC=0`, `eval.json` mit `cycle=20`, `instructions_sum=15408`, `executions_total=68`, `abort_seeds=53`, `7` `eval.jsonl`-Datensätze (`3575 -> 15408`).
- **Pre-Cutover-Hinweis:** Alle 8 laufenden Worker (`1245091..1245177`) laufen noch auf `/usr/local/bin/movy (deleted)` (`35f069fb...`); geordneter Rolling-Restart ohne `-f` nach ARGON-Abstimmung empfohlen.

---

## 2. A2: `ethnum` `E0512` Diagnose, Repro-Fix & Live-Ops Bug #2

- **Root Cause (`rustc 1.100.0` + `ethnum 1.5.2`):** Reproduziert in `/mnt/disks/shadow-data/scratch/ethnum_152_repro`: `ethnum 1.5.2` (welches auch lokal noch in `Cargo.lock` gepinnt war!) nutzt in `src/error.rs:16` `unsafe { mem::transmute(()) }` für `TryFromIntError`. Unter `rustc 1.100.0` (09.11.2026) wuchs `TryFromIntError` von `0 bits` auf `8 bits` $\to$ `error[E0512]`. `ethnum 1.5.3` ersetzt dies sicher durch `u8::try_from(-1i8).unwrap_err()`.
- **Fix & Clean-Build-Beweis:** `ethnum = ">=1.5.3"` im Workspace-Manifest + `crates/movy-fuzz/Cargo.toml` + `Cargo.lock` (`1.5.3`). In isoliertem `/mnt/disks/shadow-data/scratch/movy_clean_target_verify`: `cargo check` `RC=0` (`8.15s`), `cargo build --release --bin movy` `RC=0` (`9m 19s`, SHA256 `6bb36475...`). Scratch-Target (`6.8 GB`) anschließend sofort gelöscht; Root-Disk bei `28G` frei (`89%` belegt).
- **Live-Ops Bug #2 (`compile.rs:107` / `scallop_protocol`):**
  1. `scallop_protocol/Move.lock` (und Nachbar-Deps `../libs/*`, `../test_coin`, `../sui_x_oracle`) trägt `-rw-------` (`0600 User:User`) bzw. `build/ScallopProtocol` `0755 User:User`.
  2. `movy analysis export-repo-info` nutzt `BuildIsolation::default()` ohne `--install-dir`, was als nicht-`User` SSH-Konto in `Permission denied (os error 13)` läuft; außerdem verlangt SQLx für neue SQLite-Dateien `?mode=rwc`.
  3. **Gegenbeweis:** `sudo -u User /usr/local/bin/movy analysis export-repo-info --database-url "sqlite:///tmp/_b2_scallop_user.sqlite3?mode=rwc" --package .../scallop_protocol` lief mit **`RC=0`** (`78 modules, 599 functions, 1280 call edges, 126 structs, 517 metadata rows`).

---

## 3. B2: Orchestrator Seed-Schema-Fix & Vollständige 8-Subcommands- / 8-Frameworks-Matrix

### Orchestrator (`scripts/movy_dual_solver_sync_orchestrator.py`)
- Synchronisiert auf `/mnt/disks/shadow-data/Shadow1/scripts/movy_dual_solver_sync_orchestrator.py` (SHA256 `a55bbbbf142ea9186737a43d2177213a64caa4515ec89b3ef3bcba909f1c1ff5`).
- Behobene Seed-Defekte in `build_movy_smt_seed_payload()`: (1) `#x...` / `#b...` $\to$ `0x...` (`normalize_smt_hex_to_0x_u256`), (2) nicht-leere `MakeMoveVec`-Commands (`sui_fuzz.rs:236`), (3) gültiges `OracleFinding`-Objekt statt `Vec<String>`, (4) `magic_number_pool: {}` (verhindert `MoveAddress::from_str().unwrap()`-Panic in `input.rs:561`), (5) `sys.path`-Registrierung für `edge_memory` + `kuzu_l2_db` Lock-Toleranz, (6) korrekter `/mnt/disks/shadow-data/move_targets/...` + `PARALLAX_RPC`-Abgleich.
- **Beweis:** Seed aus live `solver_racing_metrics.json` erzeugt $\to$ `/usr/local/bin/movy sui replay-seed` liefert **`RC=0` (`Replay status is Success`)**; `sync_movy_graphs_to_neo4j_and_kuzu()` meldet `neo4j_synced: true` (`10533` Nodes), `kuzu_synced: true`.
- **Hinweis systemd-Daemon:** `shadow-movy-orchestrator.service` (PID `1245083`) startet noch `/mnt/disks/shadow-data/movy_dual_solver_sync_orchestrator.py --daemon` (`22b5d1d3...`) ohne den Seed-Fix; Übernahme im Cutover empfohlen.

### Alle 8 Movy CLI-Subcommands (auf `/usr/local/bin/movy` `eb7ba308...`)

| Subcommand | Backend-Modus | Verifizierter Test-Lauf & Ergebnis |
| :--- | :--- | :--- |
| `movy sui fuzz` | `/dev/shm` `env.bin`+`fuzz_meta.json` Fast-Restore (`!force_removal`); opt. `-r` PARALLAX | `RC=0` Scallop (`cycle=20`, `15408` Opcodes, `68` Execs, `53` Aborts, `7` `eval.jsonl` Zeilen) |
| `movy sui test` | Pre-seeded `CachedStore` + MoveVM | `RC=0` Counter (`TestRunReport` v3 JSON: `test_counter_smoke: ok`, `test_increment_typed: InvalidLinkage`) |
| `movy sui fuzz-one --trace` | Pre-seeded `CachedStore` (`<module>::<func>` Selector) | `RC=0` (`counter::counter::increment` -> `ok`) |
| `movy sui replay-seed --trace` | Lokaler `CachedSnapshot` + `TreeTracer` (ohne RPC) | `RC=0` sowohl auf `cetus_clmm/.../crashes/0.json` (`ABORTED` Trace) als auch auf neuem SAT-Seed (`Replay status is Success`) |
| `movy sui static-analysis` | Lokaler Move-Bytecode Analyzer (`--install-dir`) | `RC=0` Counter -> `5` `StaticUncheckedReturn` Findings in `static_analysis.json` |
| `movy analysis export-repo-info` | In-place `BuildIsolation::default()` + SQLx `?mode=rwc` | `RC=0` Counter (`3` Mod.) & Scallop als `sudo -u User` (`78` Mod., `599` Fn.); nicht-`User` `RC=101` (`compile.rs:107` Permission denied) |
| `movy analysis call-graph` | Nativer `.mv`-Reader (`0xA11CEB0B` Header) | `RC=0` auf `defi_mainnet_mv/...__pool.mv` (echtes `.dot`); `RC=101 BAD_MAGIC` auf lokal gebautem `deadc0de`-`.mv` |
| `movy analysis type-graph` | Nativer `.mv`-Reader (`0xA11CEB0B` Header) | `RC=0` auf `defi_mainnet_mv/...__pool.mv` (echtes `.dot`); `RC=101 BAD_MAGIC` auf `deadc0de`-`.mv` |

### Matrix der aktiven Frameworks (Verifiziert auf `shadow-control`)

| Framework | Version / Checkout | Echte CLI & Input | Status / Technischer Verdict | Fehler / Blocker / Evidenz |
| :--- | :--- | :--- | :--- | :--- |
| **Asymptotic `sui-prover` + Boogie** | `sui-prover 1.5.3` (`949d1441...`), `Boogie 3.5.8.0` | `/usr/local/bin/sui-prover` (`BOOGIE_EXE`, `Z3_EXE`, `TMPDIR`); Move-Specs mit `SuiProver` | **VERIFIED_OPERATIONAL** | Beschreibbares Paket mit `MoveStdlib/Sui/Prover` `Verification successful`; `checked_shlw_spec_Check` liefert Gegenbeispiel `n = 1u256`; explizites `Sui` deaktiviert implizites `SuiProver`; `0600 User`-`Move.lock` blockt non-`User` in-place |
| **Certora `cvlm`** | `cvl-move-proto` (`c0984704...`); kein `certoraSuiProver` | `/usr/local/bin/cvlm` (52-Zeilen Python Regex-Skript) | **STUBBED / BLOCKED** | **Kein echter Prover:** zählt nur Regex-Tokens (`assert!`, `ghost`) und druckt `"VERIFIED_SPECS"` auch bei `explicit_cvlm_rules: 0`; `certoraSuiProver` fehlt komplett |
| **Z3 & cvc5 Dual-Solver** | `Z3 4.11.2`, `cvc5 1.4.2` | `z3 -smt2 -T:<s>` / `cvc5 --lang=smt2 --produce-models` auf `.smt2` | **VERIFIED_OPERATIONAL** | Beide `sat` (`RC=0`, `#x` vs `#b`), `unsat` (`RC=0`), `UFNIA`/`try-for` `unknown` (`RC=0`); hartes `cvc5 --tlimit=1000` abortet mit `SIGABRT` (`RC=134`) statt sauberem Timeout |
| **Revela (`revela`)** | `move-decompiler 1.0.1-alpha` (`a4b8b214...`) | `/usr/local/bin/revela -b <module.mv>` | **VERIFIED_ON_MAINNET_MV** | **11/11** Cetus-Mainnet-Module (`acl..utils`) + **8/8** Sui-Bridge-Module `RC=0`; **14/14** lokal gebaute `cetus_clmm`-`.mv` (`deadc0de`) scheitern mit `BAD_MAGIC` (`RC=101`) |
| **MoveScanner** | `MoveScanner_v1.0_12Templates` (`/mnt/disks/shadow-data/bin/move-scanner`) | Python 12-Template Regex-Scanner (`CAP-01..TIME-12`) | **ACTIVE_CUSTOM_REGEX** | `cetus_clmm`: `14` Files, `209` Findings (`36` Rule-8 gefiltert, `gate_a_calibration_only: false`); `suilend_defensive_audit`: `2` Files, `30` Findings (`24` gefiltert, `gate_a_calibration_only: true`) |
| **Skry** | `382f9cf2...` (`/mnt/disks/shadow-data/upstream_frameworks/skry`) | `/usr/local/bin/skry <pkg>` | **DEGRADED_FOR_NON_USER** | `--help` `RC=0`; Ausführung als non-`User` scheitert mit `PermissionError` auf `third-party/sui/external-crates -> /home/User/.move/...` (`0750`) |
| **Knowdit / ReX / ItyFuzz** | `knowdit_rex_ityfuzz_graph_engine.py` (182 Zeilen) | `/usr/local/bin/knowdit` | **STATIC_BRIDGE_ONLY** | Ignoriert CLI-Zielpfad (6 feste `DEFI_OBJECTS`), Neo4j-Step 1 ok, Step 2 `PermissionError` für non-`User` auf `User`-eigenes `/dev/shm/ityfuzz_snapshots/active_4096_slices.json` |
| **PARALLAX (`sui-fork-real`)** | Systemd `:9002` (PID `869`, Epoch `1296`, CP `339738000`) & `:9005` (PID `870`, Epoch `1302`, CP `341905794`) | `sui-fork-real status --json` & HTTP/2 Tonic gRPC | **VERIFIED_LIVE** | Beide Listener aktiv, `status --json` ok, HTTP/2 `SETTINGS`-Handshake (`39` B) ok, HTTP/1.1 korrekt mit `400 Bad Request` abgelehnt |
