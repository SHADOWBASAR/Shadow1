# PKG162-ERSIN5-VM2 — Full Framework Setup auf shadow-vm2 (Ersin5)

- **Task-ID:** PKG162-ERSIN5-VM2-FULL-FRAMEWORK-SETUP (Kontext: PKG162-FRAMEWORK-ADAPTER-CLOSURE)
- **Datum:** 2026-12-29 | **Agent:** shadow-framework-engineer (EINZIGER Setup-Writer auf VM2)
- **Ziel:** shadow-vm2 (azure_heavy_verifier, 20.84.49.17, Sub f0378b3f-2882-43e9-97ee-c07cd45d0ae6, RG rg-shadow-prod, 8 vCPU/64 GiB/512 GiB Boot)
- **Quellstaging:** /srv/shadow/staging/pkg162-ersin5-20261229/repo (Base/Overlay/Manifest-SHA lt. Runbook §4: 52459499…/657d57c5…/bf191c16…, 187 Overlay-Dateien; Coordinator-Precheck: 183/187 lokal bytegleich, Bundle NICHT r2/Release)
- **Evidenz-Stufe:** E1 = lokale Installationen + echte Versions-/Import-Readbacks (dieser Report, setup-logs/). **E2 = 0, E3 = 0, full_loop_accepted = false.** Native Rust-Tests = separater Schritt (Adapter-Closure-Report).

## 1. Setup-Skript (Repo-Deliverable)

| Eigenschaft | Wert |
|---|---|
| Pfad | `scripts/ops/setup_ersin5_vm2_frameworks.sh` (NEU, einziger Repo-Write dieser Aufgabe neben den Reports) |
| SHA256 (lokal == VM2, byte-identisch via scp) | `44578e74f8b3956ae81c17502645041134b568a24b2d36533c2d59e7e26a9b01` |
| `bash -n` | OK (auf VM2 geprüft, BASH_N_OK) |
| Guard | verweigert auf jedem Host != shadow-vm2; verlangt Staging-Repo + Passwordless-sudo |
| Lauf | 2026-12-29T14:47:24Z–14:56:23Z (PID 9098/9100, nohup, Log `setup-logs/setup-frameworks.log`) |
| Ergebnis | 27 Steps rc=0, 1 Step rc=1 (`knowdit-patch-sha` = ehrliche Drift-DETEKTION, s. §4.1 — kein Installationsfehler); Gesamt-RC=1 wegen genau diesem einen protokollierten Drift |
| Idempotenz | bereits erfüllte Steps werden übersprungen (Re-Run sicher) |

## 2. Installiert + dokumentiert (echte Readbacks)

| Framework/Binary | Version (Readback) | Quelle (offiziell/vendored) | Pfad | SHA256(16) |
|---|---|---|---|---|
| Rust stable + Cargo (+ rustfmt) | rustc/cargo **1.101.0**, rustfmt 1.12.0-stable | rustup (sh.rustup.rs, Profil minimal) | `~/.cargo/bin` | `dd881cd289f588ca` |
| Python 3.12 venv `.[graph,test]` | Python 3.12.3; pyarrow **27.0.0**, ladybug **0.24.1**, numpy 2.6.0, scipy 1.18.1, duckdb 1.5.6, polars 1.44.2, tree-sitter **0.25.2**, neo4j 6.4.1, z3-solver 5.5.0.0, pytest 9.2.0 (alle Import-Readbacks rc=0) | pip install -e repo[graph,test] | `/srv/shadow/venvs/shadow` | — |
| .NET 8 SDK | **8.0.428** | dot.net/v1/dotnet-install.sh (channel 8.0) | `/usr/local/bin/dotnet` → `~/.dotnet` | `c74333747814ad5f` |
| Boogie | **3.5.8.0** (boogie /version) | NuGet dotnet tool Boogie --version 3.5.8 (Katalog-Rezept) | `/usr/local/bin/boogie` (DOTNET_ROOT-Wrapper, kein globales Env) | `091d551818ecfc22` |
| Sui CLI (Move-2024) | **sui 1.69.2-33ef98b23370** | offizielles MystenLabs-Release mainnet-v1.69.2 (sui-mainnet-v1.69.2-ubuntu-x86_64.tgz, HTTP 200 verifiziert) | `/usr/local/bin/sui` | `76e370713726668e` |
| sui-prover | **1.5.3** (exakt Katalog-Version) | cargo install --locked --path external_frameworks/sui-prover/crates/sui-prover (vendored Staging-Quelle) | `/usr/local/bin/sui-prover` | `6688c3cbb368bc65` |
| Z3 (CLI) | **4.13.4** (Katalog erlaubt 4.11.2/4.13.4; URL aus scripts/install_frameworks.sh) | GitHub-Release z3-4.13.4-x64-glibc-2.35.zip | `/usr/local/bin/z3` | `e0385660ab6f1314` |
| cvc5 | **1.4.2** [git 282d5e0] | GitHub-Release cvc5-Linux-x86_64-static.zip (Katalog-Pin) | `/usr/local/bin/cvc5` | `6aecddf466552b83` |
| Bitwuzla | **0.11.1** | GitHub-Release Bitwuzla-Linux-x86_64-static.zip (Asset via API ermittelt) | `/usr/local/bin/bitwuzla` | `050b8eaa325a8671` |
| Revela | **revela 1.0.0** (--version) | offizielles Release-Binary v1.0.0 (URL exakt aus scripts/install_frameworks.sh) | `/usr/local/bin/revela` | `e18d8ffa698ccf1d` |
| Skry | Wrapper-Probe rc=0 (usage: main.py …); Pin **382f9cf2…** per rev-parse verifiziert | nowarp/skry recursive-Clone @ Pin, isoliertes Venv | `/usr/local/bin/skry` (SKRY_NO_LLM=1/SKRY_SKIP_LLM=1/SKRY_LLM_MODE=skip) | `36e152a9da564a29` (Wrapper) |
| Knowdit/MoveScanner-Parser | --help: „A static analysis tool based on bytecode for move smart contracts.“ (Package MoveScanner 1.1.3; ethnum 1.5.3 = Katalog-Patchinhalt im vendored Tree vorhanden) | cargo build --release aus external_frameworks/knowdit (Staging, vendored) | `/usr/local/bin/knowdit-parser` | `1f7f36bf0e80a8d2` |
| tree-sitter | 0.25.2 (Venv-Binding) + Skry-Grammatik via recursive Clone | PyPI / nowarp-Submodule | Venv | — |
| PARALLAX/sui-fork-Voraussetzungen | protoc **3.21.12**, clang 18.1.3, cmake 3.28.3, gcc 13.3.0, pkg-config 1.8.1, libssl-dev, llvm-dev, build-essential | Ubuntu 24.04 offizielle Repos | System | — |

Engine-Skripte (Venv py_compile): scripts/knowdit_rex_ityfuzz_graph_engine.py, scripts/revela_onchain_decompiler_bridge.py, scripts/real_dual_solver_smt_racer.py, scripts/ops/run_sui_prover_verified_specs.py, scripts/ops/framework_dependency_matrix.py — **5/5 rc=0**.

## 3. Runtime-Manifest

Vollständige Manifestdatei: `setup-logs/runtime-manifest.tsv` (name|path|sha256(16)|version) + `setup-logs/framework-setup-readback.json` (Steps + Versionen + Non-Goals, maschinenlesbar) + `setup-logs/steps.tsv` + `setup-logs/versions.env`. Kernauszug s. Tabelle §2.

## 4. Ehrliche Abweichungen & Befunde

1. **knowdit-patch-sha rc=1 — Drift-DETEKTION, kein Installationsfehler:** patches/knowdit_smitkg.patch im Staging = SHA256 68691c1a98a591757ced74d2eb9773fdfab2d03b52371deb2a1ff52a650b97ea; lokal (Worktree) byte-gleich (68691c1a…); Katalog-Pin in config/frameworks.json (7d2ba305…) ist damit veraltet gegenüber dem Baum. Build unbeeinflusst (vendored Tree bereits gepatcht, ethnum 1.5.3). Follow-up: Katalog-Pin-Auffrischung (SSOT-Owner).
2. **Sui-CLI-Pin 1.69.1 → mainnet-v1.69.2:** Der Katalog-Pin 1.69.1 hat kein mainnet-Release-Asset (API-verifizierte Tags: mainnet-v1.69.2, testnet-v1.69.1, devnet-v1.69.0). Gewählt: nächstliegendes offizielles Mainnet-Tag 1.69.2 (gleiche 1.69-Linie, W99001–W99011-Lint-Oberfläche stabil). Exakte-Versions-Alternative wäre testnet-v1.69.1 — bewusst nicht gewählt (Testnet-Kanal).
3. **Revela-Installationsart:** Primary = offizielles Release-Binary v1.0.0 (URL aus vorhandenem scripts/install_frameworks.sh); das Katalog-Alternative-Rezept (cargo-Build aus Pin 8332be6f / 1.0.1-alpha) wurde bewusst NICHT angetreten (Binary-Download 200-verifiziert; riesiger Fork-Build vermieden). Katalog-vm_status nannte 1.0.1-alpha — hier installiert: 1.0.0 (offizieller Release).
4. **Boogie in frischen Shells:** NuGet-Shim braucht DOTNET_ROOT; behoben durch /usr/local/bin/boogie-Wrapper (setzt DOTNET_ROOT/PATH pro Aufruf) — keine globale Profil-/Config-Änderung. Readback danach: Boogie program verifier version 3.5.8.0.
5. **rustc/cargo PATH:** nur via ~/.cargo/env (rustup-Standard, interaktive Shells ok); Runner/Nativ-Tests setzen PATH explizit. Spätere produktive Units setzen env wie im Bootstrap-Skript vorgesehen (hier kein Unit-Start).
6. **z3-Doppelbestand:** apt-z3 4.8.12 bleibt auf /usr/bin/z3; /usr/local/bin/z3 = 4.13.4 shadowed im PATH. Beides dokumentiert.
7. **MoveScanner-Standalone bleibt UNINSTALLED:** config/frameworks.json: unresolved_license_blocked (kein kanonisches Repo, Precursor-Lizenz NONE, „No guessed package or URL“). Die 12-Template-Fähigkeit (CAP-01..TIME-12) bleibt in-repo über scripts/knowdit_rex_ityfuzz_graph_engine.py; der kompilierte Rust-Parser (Package „MoveScanner“ 1.1.3, uestc-sec/move) ist als knowdit-parser installiert (Katalog-Parser-Name). azure-targets.json-Offenpunkt bleibt offen (Owner-Entscheidung zur Lizenzfrage erforderlich).
8. **PARALLAX/sui-fork:** nur Voraussetzungen (s. §2); kein Fork-Build, keine :9002/:9005/:9006-Dienste (Katalog: Quelle unresolved; VM2 = ZERO ALL Movy).
9. **ItyFuzz/Certora/ReX:** nicht Auftragsumfang dieser Setup-Aufgabe (Katalog-Status unverändert: ItyFuzz bytecode-Mismatch-Breaker, Certora BLOCKED_BY_MISSING_CERTORA_PROVER, ReX unresolved).
10. **Bundle ≠ r2/Release (Coordinator-Precheck):** Setup lief auf dem verifizierten Overlay-Stand (Quell-Anker: Bundle-SHAs Runbook §4 + native-baseline/source-anchor.sha mit framework_adapters.rs/Cargo.lock-SHAs). Bereinigter Source-Sync nach SSOT-/Source-Freeze bleibt erforderlich, bevor finale Builds/Tests als r2-fähig gelten.

## 5. Verträge eingehalten

- **VM2 ZERO ALL Movy:** movy NICHT installiert, NICHT gebaut, NICHT ausgeführt (Post-Check MOVY_ABSENT_OK, Skript-Step contract-movy-absent rc=0); movy-quellende Abschnitte im Setup bewusst ausgespart.
- **Keine produktiven Units** gestartet, kein systemd, **0 Mainnet-TX**, **0 DB-/Graph-Resets**, **keine Credential-/Gateway-/Modell-/Config-Änderungen**, keine Secrets in Logs; alle Probes sind lokale --version/--help/Import-Checks.
- **F-27/F-28** unberührt (keine Repo-Crate-Änderungen im Setup; kein Swarm-Kill; kein Löschen).

## 6. Erzeugte Dateien

- Repo (Worktree feat/openclaw-sync, dirty, kein Commit/Push): scripts/ops/setup_ersin5_vm2_frameworks.sh (NEU), dieser Report (NEU).
- VM2 (nicht-Repo, Betriebsartefakte unter /srv/shadow/staging/pkg162-ersin5-20261229/setup-logs/): setup-frameworks.log, steps.tsv, versions.env, framework-setup-readback.json, runtime-manifest.tsv, Runner ersin5_run_native_baseline.sh, native-baseline/ (Logs/RCs/Log-SHAs der Nativ-Sequenz).

## 7. Nächste Schritte

1. Native Basis-Sequenz (läuft, PID 28828, exklusiver Cargo-Slot CARGO_INCREMENTAL=0 RUSTFLAGS=-C debuginfo=0 --locked -j2, Venv-PATH für pkg30/pyarrow): cargo check, --lib, pkg162_role_spawn_guard, pkg162_ring_resonance, pkg162_economic_conservation, pkg147_parallax_timeout, pkg30_gate_unblock_and_zero_json_bus.
2. Danach Adapter-Closure (Restfix framework_adapters.rs + NEU rust_controller/tests/pkg162_framework_adapter_role_cli.rs + eigener Report 2026-12-29-pkg162-framework-adapter-closure.md).

---
*Verfasst von shadow-framework-engineer im exklusiven PKG162-ERSIN5-VM2-Setup-Claim. E2=0, E3=0, full_loop_accepted=false; alle Versionsangaben sind echte Readbacks (keine Soll-Werte).*